# services/cargas_service.py
from app.config import settings

# Cargas que deben estar siempre encendidas (tipoCodigo de la API de electrodomésticos).
TIPOS_FIJOS = {"nevera", "congelador", "router"}


class CargasService:
    def __init__(self, user, repo):
        self.user = user
        self.repo = repo

    async def listar(self, no_contrato: str, cod_retail: str):
        ctx = await self.user.resolver_contexto(no_contrato, cod_retail)
        electrodomesticos = ctx.get("electrodomesticos", [])
        return [
            {
                "id_electro": e.get("id", e.get("id_electro")),
                "nombre": e.get("nombre"),
                "clasificacion": "optimizable" if e.get("esDesplazable", e.get("es_desplazable", False)) else "fijo",
                "horas_desplazables": self._horas_desplazables(e)
                if e.get("esDesplazable", e.get("es_desplazable", False)) else 0,
            }
            for e in electrodomesticos
        ]

    async def clasificar(self, no_contrato: str, cod_retail: str):
        ctx = await self.user.resolver_contexto(no_contrato, cod_retail)
        resultado = []
        for e in ctx.get("electrodomesticos", []):
            if e.get("tipoCodigo") in TIPOS_FIJOS:
                clasificacion = "fijo"
                horas = 0
            elif e.get("esDesplazable"):
                clasificacion = "optimizable"
                horas = self._horas_desplazables(e)
            else:
                clasificacion = "desconocida"
                horas = None
            resultado.append(
                self.repo.save_clasificacion(
                    no_contrato=no_contrato,
                    cod_comercializadora=cod_retail,
                    id_cliente=ctx.get("id_cliente"),
                    id_vivienda=ctx.get("id_vivienda"),
                    id_electro=e["id"],
                    clasificacion=clasificacion,
                    horas=horas,
                )
            )
        return resultado

    @staticmethod
    def _horas_desplazables(e: dict) -> int:
        # La API de electrodomésticos no tiene este campo: se usa el valor por defecto.
        valor = e.get("horasDesplazables", e.get("horas_desplazables"))
        return int(valor) if valor else settings.HORAS_DESPLAZABLES_DEFAULT
