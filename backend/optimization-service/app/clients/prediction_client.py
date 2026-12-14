# clients/prediction_client.py
from app.config import settings


class PredictionClient:
    def __init__(self, http):
        self.http = http

    async def get_prediccion(self, no_contrato: str, cod_retail: str, horizonte: int, token: str):
        r = await self.http.get(
            f"{settings.PREDICTION_SERVICE_URL}/api/v1/prediction/contrato/{no_contrato}/{cod_retail}",
            params={"horizonte": horizonte},
            headers={"Authorization": f"Bearer {token}"},
        )
        r.raise_for_status()
        return r.json()