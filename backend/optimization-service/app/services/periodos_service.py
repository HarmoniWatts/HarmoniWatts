# services/periodos_service.py
from app.config import settings


class PeriodosService:
    def __init__(self, user=None, tariff=None, repo=None, mongo=None):
        self.user = user
        self.tariff = tariff
        self.repo = repo
        self.mongo = mongo

    async def detectar(self, no_contrato: str, cod_retail: str, fecha: str, token: str, id_cliente: int | None = None):
        precios = await self.tariff.get_precios_horarios(no_contrato, cod_retail, fecha, token)
        umbral = self._calcular_umbral(precios)
        periodos = []
        values = precios.get("precios", precios) if isinstance(precios, dict) else precios
        for hora, item in enumerate(values):
            precio = float(item.get("precio", item.get("valor", item))) if isinstance(item, dict) else float(item)
            if precio >= umbral:
                periodos.append({"hora": hora, "precio": precio})
        return self._agrupar(periodos)

    async def listar(self, no_contrato: str, cod_retail: str, token: str):
        periodos = await self.detectar(no_contrato, cod_retail, __import__("datetime").date.today().isoformat(), token)
        return periodos

    def _calcular_umbral(self, precios):
        values = precios.get("precios", precios) if isinstance(precios, dict) else precios
        numeric = [
            float(item.get("precio", item.get("valor", 0))) if isinstance(item, dict) else float(item)
            for item in values
        ]
        if not numeric:
            return 0.0
        return sorted(numeric)[max(0, int(len(numeric) * 0.8) - 1)]

    def _agrupar(self, periodos):
        if not periodos:
            return []
        result = []
        inicio = fin = periodos[0]["hora"]
        precios = [periodos[0]["precio"]]
        for periodo in periodos[1:]:
            if periodo["hora"] == fin + 1:
                fin = periodo["hora"]
                precios.append(periodo["precio"])
            else:
                result.append({"hora_inicio": inicio, "hora_fin": fin + 1, "precio_promedio": sum(precios) / len(precios)})
                inicio = fin = periodo["hora"]
                precios = [periodo["precio"]]
        result.append({"hora_inicio": inicio, "hora_fin": fin + 1, "precio_promedio": sum(precios) / len(precios)})
        return result