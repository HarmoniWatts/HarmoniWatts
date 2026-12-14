# clients/user_client.py
from app.clients.http_client import HTTPClient
from app.config import settings

class UserClient:
    def __init__(self, http: HTTPClient):
        self.http = http

    async def resolver_contexto(self, no_contrato: str, cod_retail: str, token: str) -> dict:
        """
        Devuelve:
          {
            "id_cliente": int,
            "id_vivienda": int,
            "serie_medidor": str | None,
            "electrodomesticos": [...]
          }
        """
        r = await self.http.get(
            f"{settings.USER_SERVICE_URL}/api/v1/clientes/por-contrato/{no_contrato}/{cod_retail}",
            headers={"Authorization": f"Bearer {token}"},
        )
        r.raise_for_status()
        return r.json()

    async def get_balance_ahorro_confort(self, no_contrato: str, cod_retail: str, token: str) -> int:
        r = await self.http.get(
            f"{settings.USER_SERVICE_URL}/api/v1/preferencias-confort/por-contrato/{no_contrato}/{cod_retail}",
            headers={"Authorization": f"Bearer {token}"},
        )
        if r.status_code == 404:
            return settings.BALANCE_AHORRO_CONFORT_DEFAULT
        r.raise_for_status()
        return r.json().get("balance_ahorro_confort", settings.BALANCE_AHORRO_CONFORT_DEFAULT)