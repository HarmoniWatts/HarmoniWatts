# services/plan_service.py
class PlanService:
    def __init__(self, repo, mongo=None):
        self.repo = repo
        self.mongo = mongo

    async def obtener(self, no_contrato: str, cod_retail: str, fecha: str, token: str):
        if hasattr(self.repo, "listar_ventanas"):
            ventanas = self.repo.listar_ventanas(no_contrato, cod_retail)
        else:
            ventanas = []
        return await self.generar(no_contrato, fecha, token, ventanas)

    async def generar(self, no_contrato: str, fecha: str, token: str, ventanas=None):
        if ventanas is None:
            ventanas = self.repo.listar_ventanas(no_contrato, "")
        plan = []
        ocupadas = set()
        for v in sorted(ventanas, key=lambda x: -x.ahorro_cop):
            if v.hora_inicio in ocupadas:
                continue
            plan.append({
                "id_electrodomestico": v.id_electro,
                "hora_inicio": v.hora_inicio.strftime("%H:%M"),
                "hora_fin": v.hora_fin.strftime("%H:%M"),
            })
            ocupadas.add(v.hora_inicio)
        if hasattr(self.repo, "save_plan"):
            self.repo.save_plan(no_contrato, fecha, plan)
        return {"fecha": fecha, "plan": plan}