# clients/tariff_client.py
from app.config import settings


class TariffClient:
    def __init__(self, http):
        self.http = http

    async def get_tarifa_horaria(self, id_cliente: int, fecha: str, token: str):
        r = await self.http.get(
            f"{settings.TARIFF_SERVICE_URL}/api/v1/tariff/precios/horarios",
            params={"id_cliente": id_cliente, "fecha": fecha},
            headers={"Authorization": f"Bearer {token}"},
        )
        r.raise_for_status()
        return r.json()

    async def get_precios_horarios(
        self, no_contrato: str, cod_retail: str, fecha: str, token: str
    ):
        r = await self.http.get(
            f"{settings.TARIFF_SERVICE_URL}/api/v1/tariff/precios/horarios",
            params={
                "no_contrato": no_contrato,
                "cod_retail": cod_retail,
                "fecha": fecha,
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        r.raise_for_status()
        return r.json()