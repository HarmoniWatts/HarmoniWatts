from datetime import date

from app.domain.models import Recomendacion


class RecomendacionesService:
    def __init__(self, repo, mongo=None):
        self.repo = repo
        self.mongo = mongo

    async def generar(self, no_contrato: str, cod_retail: str, id_vivienda: int, token: str):
        ventanas = self.repo.listar_ventanas(no_contrato, cod_retail)
        recomendaciones = []
        for v in ventanas:
            recomendacion = Recomendacion(
                no_contrato=no_contrato,
                cod_comercializadora=cod_retail,
                id_vivienda=id_vivienda,
                id_electro=v.id_electro,
                fecha_propuesta=v.fecha_calculo or date.today(),
                hora_inicio_sugerida=v.hora_inicio,
                hora_fin_sugerida=v.hora_fin,
                ahorro_estimado_eur=v.ahorro_cop,
                impacto_confort=1 if v.impacto_confort == "bajo" else 3,
                prioridad=self._prioridad(v),
            )
            self.repo.save(recomendacion)
            recomendaciones.append(recomendacion)
        return recomendaciones

    async def listar(self, no_contrato: str, cod_retail: str, token: str):
        recomendaciones = (
            self.repo.db.query(Recomendacion)
            .filter(Recomendacion.no_contrato == no_contrato)
            .filter(Recomendacion.cod_comercializadora == cod_retail)
            .order_by(Recomendacion.prioridad.asc(), Recomendacion.fecha_propuesta.asc())
            .all()
        )
        return [self._to_dict(r) for r in recomendaciones]

    async def simular(
        self,
        no_contrato: str,
        cod_retail: str,
        id_recomendacion: int,
        hora: str,
        token: str,
    ):
        recomendacion = self.repo.db.get(Recomendacion, id_recomendacion)
        if recomendacion is None:
            return {"valida": False, "error": "Recomendacion no encontrada"}
        if not recomendacion.no_contrato == no_contrato or recomendacion.cod_comercializadora != cod_retail:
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

    def _prioridad(self, ventana):
        # 1 = alta, 2 = media, 3 = baja
        if ventana.ahorro_pct > 30 and ventana.impacto_confort == "bajo":
            return 1
        elif ventana.ahorro_pct > 15:
            return 2
        return 3