# clients/prediction_client.py
import logging

from app.config import settings

logger = logging.getLogger(__name__)


class PredictionClient:
    def __init__(self, http):
        self.http = http

    async def get_consumo_horario(
        self,
        no_contrato: str,
        cod_retail: str,
        horizonte: int,
        id_cliente: int | None = None,
    ) -> list[float]:
        """
        GET /api/v1/prediction/contrato/{no_contrato}/{cod_retail}

        Devuelve el consumo estimado (kWh) de cada hora del horizonte. Si
        prediction-service no puede predecir (404 por historia insuficiente,
        503 modelo no cargado) devuelve [] y la optimización sigue solo con precios.
        """
        params = {"horizonte": horizonte, "persistir": False}
        if id_cliente is not None:
            params["id_cliente"] = id_cliente

        r = await self.http.get(
            f"{settings.PREDICTION_SERVICE_URL}/api/v1/prediction/contrato/{no_contrato}/{cod_retail}",
            params=params,
        )
        if r.status_code in (404, 503):
            logger.warning(
                "Sin predicción para %s/%s (HTTP %s): se usan solo precios",
                no_contrato, cod_retail, r.status_code,
            )
            return []
        r.raise_for_status()
        return [
            float(p.get("consumo_estimado_kwh") or 0.0)
            for p in r.json().get("predicciones", [])
        ]
