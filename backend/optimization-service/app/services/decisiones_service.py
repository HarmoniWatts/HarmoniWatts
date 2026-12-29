import logging
from datetime import datetime
from decimal import Decimal

from app.core.exceptions import InvalidInputError, NotFoundError
from app.domain.alcance import Alcance
from app.services.simulacion_service import leer_hora

logger = logging.getLogger(__name__)

# recomendacion.estado tiene CHECK (estado IN ('pendiente', 'aplicada', 'descartada'))
ESTADO_POR_ACCION = {
    "aceptar": "aplicada",
    "ajustar": "aplicada",
    "rechazar": "descartada",
}
# decisionrecomendacion.decision tiene CHECK (decision IN ('aceptar', 'rechazar', 'ajustar'))
EVENTO_POR_ACCION = {
    "aceptar": "recomendacion.aceptada",
    "ajustar": "recomendacion.ajustada",
    "rechazar": "recomendacion.rechazada",
}


class DecisionesService:
    def __init__(self, pg_repo, mongo_repo, events):
        self.pg_repo = pg_repo
        self.mongo_repo = mongo_repo
        self.events = events

    async def aceptar(self, alcance: Alcance, id_recomendacion):
        return await self._decidir(alcance, id_recomendacion, "aceptar")

    async def rechazar(self, alcance: Alcance, id_recomendacion, motivo):
        return await self._decidir(alcance, id_recomendacion, "rechazar", motivo_rechazo=motivo)

    async def ajustar(self, alcance: Alcance, id_recomendacion, hora, simulacion: dict | None = None):
        """Acepta la recomendación a otra hora (HAR-36).

        simulacion: resultado de SimulacionService para esa hora. Si la hora cae en un bloque de
        confort o pisa otro uso del aparato, no se acepta; si se pudo calcular, se guarda el ahorro
        real por uso a esa hora (es lo que suma el ahorro acumulado, HAR-18).
        """
        hora_ajustada = leer_hora(hora)
        campos = {"hora_ajustada": hora_ajustada}
        if simulacion is not None:
            if not simulacion["valida"]:
                raise InvalidInputError(self._motivo_invalida(hora, simulacion))
            campos["restricciones_aplicadas"] = simulacion["restricciones_aplicadas"]
            if simulacion["calculada"]:
                campos["valor_ajustado_ahorro"] = Decimal(str(simulacion["ahorro_uso_cop"]))
                campos["modelo_usado"] = "simulacion-tarifa"
        return await self._decidir(alcance, id_recomendacion, "ajustar", **campos)

    @staticmethod
    def _motivo_invalida(hora: str, sim: dict) -> str:
        nombres = ["", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
        partes = []
        if sim.get("dias_en_confort"):
            partes.append("cae en tu horario de confort (" + ", ".join(nombres[d] for d in sim["dias_en_confort"]) + ")")
        if sim.get("dias_con_otro_uso"):
            partes.append("se cruza con otro uso del electrodoméstico (" + ", ".join(nombres[d] for d in sim["dias_con_otro_uso"]) + ")")
        return f"No se puede ajustar a las {hora}: " + " y ".join(partes)

    async def aceptar_lote(self, alcance: Alcance, ids):
        results = []
        for id_recomendacion in ids:
            try:
                decision = await self.aceptar(alcance, id_recomendacion)
                results.append({"id_recomendacion": id_recomendacion, "success": True, "id_decision": decision.id_decision})
            except Exception as exc:
                results.append({"id_recomendacion": id_recomendacion, "success": False, "error": str(exc)})
        return results

    async def listar(self, alcance: Alcance):
        """Historial de decisiones, de la más reciente a la más antigua (HAR-41).

        Cada decisión lleva lo que se le propuso al usuario (aparato, día, hora habitual y sugerida,
        ahorro): con eso se ve qué acepta, qué rechaza y a qué horas prefiere mover cada aparato.
        """
        decisiones = self.pg_repo.listar_decisiones(alcance)
        return [self._con_contexto(d) | self._decision_dict(d) for d in decisiones]

    def _con_contexto(self, d) -> dict:
        r = self.pg_repo.get_recomendacion(d.id_recomendacion)
        if r is None:
            return {}
        v = self.pg_repo.get_ventana(r)
        return {
            "id_electro": r.id_electro,
            "nombre_electro": v.nombre_electro if v else None,
            "fecha_propuesta": r.fecha_propuesta.isoformat() if r.fecha_propuesta else None,
            "hora_actual": v.hora_actual.strftime("%H:%M") if v else None,
            "hora_sugerida": r.hora_inicio_sugerida.strftime("%H:%M") if r.hora_inicio_sugerida else None,
            "ahorro_estimado_cop": float(r.ahorro_estimado_eur or 0),
        }

    @staticmethod
    def _decision_dict(d) -> dict:
        return {
            "id_decision": d.id_decision,
            "id_recomendacion": d.id_recomendacion,
            "decision": d.decision,
            "fecha_decision": d.fecha_decision.isoformat() if d.fecha_decision else None,
            "hora_ajustada": d.hora_ajustada.strftime("%H:%M") if d.hora_ajustada else None,
            "feedback_usuario": d.feedback_usuario,
            "calificacion": d.calificacion,
            "motivo_rechazo": d.motivo_rechazo,
            "valor_ajustado_ahorro": float(d.valor_ajustado_ahorro) if d.valor_ajustado_ahorro is not None else None,
            "restricciones_aplicadas": d.restricciones_aplicadas,
        }

    async def _decidir(self, alcance: Alcance, id_recomendacion, accion, usuario=None, sesion=None, **campos):
        recomendacion = self.pg_repo.get_recomendacion(id_recomendacion)
        if recomendacion is None or not alcance.incluye(recomendacion):
            donde = "la vivienda" if alcance.id_vivienda is not None else "el contrato"
            raise NotFoundError(f"Recomendación {id_recomendacion} no encontrada para {donde}")
        # Contrato y vivienda salen de la recomendación: la ruta pudo identificarla por cualquiera de los dos
        clave = {
            "no_contrato": recomendacion.no_contrato,
            "cod_comercializadora": recomendacion.cod_comercializadora,
            "id_vivienda": recomendacion.id_vivienda,
        }

        # 1) PostgreSQL: estado + decisión en una sola transacción
        d = self.pg_repo.registrar_decision(recomendacion, ESTADO_POR_ACCION[accion], accion, **campos)

        # 2) MongoDB: detalle extendido. La decisión ya está guardada, así que un
        #    fallo aquí se registra en el log pero no rompe la petición.
        try:
            await self.mongo_repo.log_decision_detalle(clave | {
                "id_decision": d.id_decision,
                "id_recomendacion": id_recomendacion,
                "decision": accion,
                # BSON no admite datetime.time ni Decimal
                "hora_ajustada": d.hora_ajustada.strftime("%H:%M") if d.hora_ajustada else None,
                "valor_ajustado_ahorro": float(d.valor_ajustado_ahorro) if d.valor_ajustado_ahorro is not None else None,
                "motivo_rechazo": d.motivo_rechazo,
                "alternativas_descartadas": d.alternativas_descartadas,
                "restricciones_aplicadas": d.restricciones_aplicadas,
                "modelo_usado": d.modelo_usado,
                "usuario": usuario,
                "sesion": sesion,
                "creado_en": datetime.utcnow(),
            })
        except Exception:
            logger.exception("No se pudo guardar el detalle de la decisión %s en MongoDB", d.id_decision)

        # 3) Evento (mismo criterio: la decisión ya está confirmada)
        try:
            await self.events.publish(
                EVENTO_POR_ACCION[accion],
                {
                    "no_contrato": clave["no_contrato"],
                    "cod_retail": clave["cod_comercializadora"],
                    "id_vivienda": clave["id_vivienda"],
                    "id_recomendacion": id_recomendacion,
                },
            )
        except Exception:
            logger.exception("No se pudo publicar el evento de la decisión %s", d.id_decision)
        return d
