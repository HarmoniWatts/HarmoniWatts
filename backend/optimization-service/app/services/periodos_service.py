# services/periodos_service.py
from datetime import date


class PeriodosService:
    def __init__(self, user=None, tariff=None, repo=None, mongo=None):
        self.user = user
        self.tariff = tariff
        self.repo = repo
        self.mongo = mongo

    def detectar(self, precios: list[float | None]):
        """precios: 24 valores indexados por hora del día (None = sin precio)."""
        umbral = self._calcular_umbral(precios)
        periodos = [
            {"hora": hora, "precio": precio}
            for hora, precio in enumerate(precios)
            if precio is not None and precio >= umbral
        ]
        return self._agrupar(periodos)

    async def listar(self, no_contrato: str, cod_retail: str):
        ctx = await self.user.resolver_contexto(no_contrato, cod_retail)
        precios = await self.tariff.get_precios_dia(
            no_contrato, cod_retail, date.today().isoformat(), ctx.get("cs_kwh_mes")
        )
        return self.detectar(precios)

    def _calcular_umbral(self, precios: list[float | None]) -> float:
        numeric = [p for p in precios if p is not None]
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
