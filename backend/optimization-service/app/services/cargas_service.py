# services/cargas_service.py
class CargasService:
    def __init__(self, user, repo):
        self.user = user
        self.repo = repo

    async def listar(self, no_contrato: str, cod_retail: str, token: str):
        ctx = await self.user.resolver_contexto(no_contrato, cod_retail, token)
        electrodomesticos = ctx.get("electrodomesticos", [])
        return [
            {
                "id_electro": e.get("id", e.get("id_electro")),
                "nombre": e.get("nombre"),
                "clasificacion": "optimizable" if e.get("esDesplazable", e.get("es_desplazable", False)) else "fijo",
                "horas_desplazables": e.get("horasDesplazables", e.get("horas_desplazables", 0)),
            }
            for e in electrodomesticos
        ]

    async def clasificar(self, id_vivienda: int, token: str):
        electrodomesticos = await self.user.get_electrodomesticos(id_vivienda, token)
        for e in electrodomesticos:
            if e["tipoCodigo"] in {"nevera", "congelador", "router"}:
                clasificacion = "fijo"
                horas = 0
            elif e.get("esDesplazable"):
                clasificacion = "optimizable"
                horas = self._horas_desplazables(e)
            else:
                clasificacion = "desconocida"
                horas = None
            self.repo.save_clasificacion(id_vivienda, e["id"], clasificacion, horas)