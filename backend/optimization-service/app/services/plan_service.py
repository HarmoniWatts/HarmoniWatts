# services/plan_service.py
from datetime import date

from app.core.exceptions import InvalidInputError


class PlanService:
    def __init__(self, repo, mongo=None):
        self.repo = repo
        self.mongo = mongo

    async def obtener(self, no_contrato: str, cod_retail: str, fecha: str):
        try:
            dia = date.fromisoformat(fecha)
        except ValueError:
            raise InvalidInputError(f"Fecha inválida: {fecha!r}. Formato esperado YYYY-MM-DD") from None
        plan = [
            {
                "id_electrodomestico": v.id_electro,
                "hora_inicio": v.hora_inicio.strftime("%H:%M"),
                "hora_fin": v.hora_fin.strftime("%H:%M"),
            }
            for v in self.repo.listar_ventanas(no_contrato, cod_retail, fecha=dia)
        ]
        self.repo.save_plan(no_contrato, cod_retail, dia, plan)
        return {"fecha": fecha, "plan": plan}
