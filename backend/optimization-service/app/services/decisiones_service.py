import logging
from datetime import datetime, time

from app.core.exceptions import InvalidInputError, NotFoundError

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

    async def aceptar(self, no_contrato, cod_retail, id_recomendacion):
        return await self._decidir(no_contrato, cod_retail, id_recomendacion, "aceptar")

    async def rechazar(self, no_contrato, cod_retail, id_recomendacion, motivo):
        return await self._decidir(
            no_contrato, cod_retail, id_recomendacion, "rechazar", motivo_rechazo=motivo,
        )

    async def ajustar(self, no_contrato, cod_retail, id_recomendacion, hora):
        try:
            hora_ajustada = time.fromisoformat(hora)
        except (TypeError, ValueError):
            raise InvalidInputError(f"Hora inválida: {hora!r}. Formato esperado HH:MM")
        return await self._decidir(
            no_contrato, cod_retail, id_recomendacion, "ajustar", hora_ajustada=hora_ajustada,
        )

    async def aceptar_lote(self, no_contrato, cod_retail, ids):
        results = []
        for id_recomendacion in ids:
            try:
                decision = await self.aceptar(no_contrato, cod_retail, id_recomendacion)
                results.append({"id_recomendacion": id_recomendacion, "success": True, "id_decision": decision.id_decision})
            except Exception as exc:
                results.append({"id_recomendacion": id_recomendacion, "success": False, "error": str(exc)})
        return results

    async def listar(self, no_contrato, cod_retail):
        decisiones = self.pg_repo.listar_decisiones(no_contrato, cod_retail)
        return [
            {
                "id_decision": d.id_decision,
                "id_recomendacion": d.id_recomendacion,
                "decision": d.decision,
                "fecha_decision": d.fecha_decision.isoformat() if d.fecha_decision else None,
                "hora_ajustada": d.hora_ajustada.strftime("%H:%M") if d.hora_ajustada else None,
                "feedback_usuario": d.feedback_usuario,
                "calificacion": d.calificacion,
                "motivo_rechazo": d.motivo_rechazo,
            }
            for d in decisiones
        ]

    async def _decidir(self, no_contrato, cod_retail, id_recomendacion, accion, usuario=None, sesion=None, **campos):
        recomendacion = self.pg_repo.get_recomendacion(id_recomendacion)
        if (
            recomendacion is None
            or recomendacion.no_contrato != no_contrato
            or recomendacion.cod_comercializadora != cod_retail
        ):
            raise NotFoundError(f"Recomendación {id_recomendacion} no encontrada para el contrato")

        # 1) PostgreSQL: estado + decisión en una sola transacción
        d = self.pg_repo.registrar_decision(recomendacion, ESTADO_POR_ACCION[accion], accion, **campos)

        # 2) MongoDB: detalle extendido. La decisión ya está guardada, así que un
        #    fallo aquí se registra en el log pero no rompe la petición.
        try:
            await self.mongo_repo.log_decision_detalle({
                "no_contrato": no_contrato,
                "cod_comercializadora": cod_retail,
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
                {"no_contrato": no_contrato, "cod_retail": cod_retail, "id_recomendacion": id_recomendacion},
            )
        except Exception:
            logger.exception("No se pudo publicar el evento de la decisión %s", d.id_decision)
        return d
