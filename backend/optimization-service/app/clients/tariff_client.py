# clients/tariff_client.py
from urllib.parse import quote

from app.config import settings


class TariffClient:
    def __init__(self, http):
        self.http = http

    async def get_precios_dia(
        self,
        no_contrato: str,
        cod_retail: str,
        fecha: str | None = None,
        consumo_mensual_kwh: float | None = None,
    ) -> list[float | None]:
        """
        GET /api/v1/tariff/active/daily-bands/contrato/{no_contrato}/{cod_comercializadora}

        Devuelve 24 precios (COP/kWh) indexados por hora del día: el índice 0 es
        00:00-01:00. Las horas sin precio quedan en None.
        """
        params = {}
        if fecha:
            params["fecha"] = fecha
        if consumo_mensual_kwh is not None:
            params["consumo_mensual_kwh"] = consumo_mensual_kwh

        r = await self.http.get(
            f"{settings.TARIFF_SERVICE_URL}/api/v1/tariff/active/daily-bands/contrato/"
            f"{quote(no_contrato, safe='')}/{quote(cod_retail, safe='')}",
            params=params,
        )
        r.raise_for_status()
        return self.a_lista_horaria(r.json())

    @staticmethod
    def a_lista_horaria(data: dict) -> list[float | None]:
        # En tariff-service "hora" va de 1 a 24 (1 = 00:00-01:00).
        precios: list[float | None] = [None] * 24
        for item in data.get("precios", []):
            hora = item.get("hora")
            precio = item.get("precio")
            if isinstance(hora, int) and 1 <= hora <= 24 and precio is not None:
                precios[hora - 1] = float(precio)
        return precios
