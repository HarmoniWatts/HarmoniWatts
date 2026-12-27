from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.config import settings
from app.domain.alcance import Alcance
from app.domain.models import Recomendacion
from app.services.ventanas_service import ahora_local


class RecomendacionesService:
    def __init__(self, repo, mongo=None):
        self.repo = repo
        self.mongo = mongo

    async def generar(self, vivienda: dict):
        """
        Convierte las ventanas de hoy de la vivienda en recomendaciones. Reemplaza las
        pendientes del día para no duplicarlas al recalcular. El contrato es opcional:
        las rutas del usuario trabajan por vivienda.
        """
        id_vivienda = vivienda["id"]
        hoy = ahora_local().date()
        decididos = self.repo.electros_decididos(id_vivienda, hoy)
        ventanas = [v for v in self.repo.listar_ventanas_vivienda(id_vivienda, hoy) if v.id_electro not in decididos]
        self.repo.delete_recomendaciones_pendientes(id_vivienda, hoy)
        recomendaciones = []
        for v in ventanas:
            recomendacion = Recomendacion(
                no_contrato=vivienda.get("numeroContrato"),
                cod_comercializadora=vivienda.get("codComercializadora"),
                id_vivienda=id_vivienda,
                id_electro=v.id_electro,
                fecha_propuesta=v.fecha_calculo,
                hora_inicio_sugerida=v.hora_inicio,
                hora_fin_sugerida=v.hora_fin,
                ahorro_estimado_eur=v.ahorro_cop,
                impacto_confort=1,
                prioridad=min(v.posicion, 5),
            )
            self.repo.save(recomendacion)
            recomendaciones.append(recomendacion)
        return recomendaciones

    async def listar(self, no_contrato: str, cod_retail: str):
        recomendaciones = (
            self.repo.db.query(Recomendacion)
            .filter(Recomendacion.no_contrato == no_contrato)
            .filter(Recomendacion.cod_comercializadora == cod_retail)
            .order_by(Recomendacion.prioridad.asc(), Recomendacion.fecha_propuesta.asc())
            .all()
        )
        return [self._to_dict(r) for r in recomendaciones]

    async def listar_vivienda(self, id_vivienda: int, fecha: date | None = None, estado: str | None = None):
        """Recomendaciones del día de la vivienda, con su id para aceptar, rechazar o ajustar."""
        fecha = fecha or ahora_local().date()
        filas = self.repo.listar_recomendaciones_vivienda(id_vivienda, fecha, estado)
        return [self._to_dict_usuario(r, v, d) for r, v, d in filas]

    async def simular(self, alcance: Alcance, id_recomendacion: int, hora: str):
        recomendacion = self.repo.get_recomendacion(id_recomendacion)
        if recomendacion is None:
            return {"valida": False, "error": "Recomendacion no encontrada"}
        if not alcance.incluye(recomendacion):
            return {"valida": False, "error": "Recomendacion no pertenece al contrato"}
        try:
            hour = int(hora.split(":")[0])
            valida = 0 <= hour <= 23
        except (AttributeError, ValueError):
            valida = False
        return {
            "valida": valida,
            "hora": hora,
            "ahorro_estimado_eur": float(recomendacion.ahorro_estimado_eur or 0),
            "restricciones_aplicadas": [] if valida else ["hora_fuera_rango"],
        }

    @staticmethod
    def _to_dict(recomendacion: Recomendacion):
        return {
            "id_recomendacion": recomendacion.id_recomendacion,
            "id_vivienda": recomendacion.id_vivienda,
            "id_electro": recomendacion.id_electro,
            "fecha_propuesta": recomendacion.fecha_propuesta.isoformat(),
            "hora_inicio_sugerida": recomendacion.hora_inicio_sugerida.strftime("%H:%M"),
            "hora_fin_sugerida": recomendacion.hora_fin_sugerida.strftime("%H:%M"),
            "ahorro_estimado_eur": float(recomendacion.ahorro_estimado_eur or 0),
            "impacto_confort": recomendacion.impacto_confort,
            "prioridad": recomendacion.prioridad,
            "estado": recomendacion.estado,
        }

    @classmethod
    def _to_dict_usuario(cls, r: Recomendacion, ventana, decision) -> dict:
        inicio = datetime.combine(r.fecha_propuesta, r.hora_inicio_sugerida, tzinfo=ZoneInfo(settings.TZ))
        return cls._to_dict(r) | {
            "inicio": inicio.isoformat(),
            "nombre_electro": ventana.nombre_electro if ventana else None,
            "hora_actual": ventana.hora_actual.strftime("%H:%M") if ventana else None,
            "ahorro_mensual_cop": float(ventana.ahorro_mensual_cop or 0) if ventana else None,
            "ahorro_pct": float(ventana.ahorro_pct or 0) if ventana else None,
            "decision": None if decision is None else {
                "decision": decision.decision,
                "fecha_decision": decision.fecha_decision.isoformat() if decision.fecha_decision else None,
                "hora_ajustada": decision.hora_ajustada.strftime("%H:%M") if decision.hora_ajustada else None,
                "motivo_rechazo": decision.motivo_rechazo,
            },
        }
