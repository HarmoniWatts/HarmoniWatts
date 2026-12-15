# clients/prediction_client.py
import logging
import time
from datetime import datetime
from urllib.parse import quote

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

CACHE_TTL_S = 10 * 60  # igual que insights-service
_cache: dict[tuple, tuple[float, list[float] | None]] = {}


class PredictionClient:
    def __init__(self, http):
        self.http = http

    async def get_demanda_por_hora(self, no_contrato: str, cod_retail: str) -> list[float] | None:
        """Consumo previsto del hogar (kWh), promedio por hora del día en el horizonte.

        Nunca falla: sin predicción (poca historia, servicio caído) devuelve None y el
        cálculo sigue solo con la tarifa.
        """
        clave = (no_contrato, cod_retail)
        guardada = _cache.get(clave)
        if guardada and time.monotonic() - guardada[0] < CACHE_TTL_S:
            return guardada[1]
        try:
            r = await self.http.get(
                f"{settings.PREDICTION_SERVICE_URL}/api/v1/prediction/contrato/"
                f"{quote(no_contrato, safe='')}/{quote(cod_retail, safe='')}",
                params={"horizonte": settings.HORIZONTE_HORAS, "persistir": False},
            )
            r.raise_for_status()
            demanda = self.por_hora(r.json().get("predicciones", []))
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            logger.warning("Sin predicción de consumo, se usan solo precios: %s", type(exc).__name__)
            demanda = None
        if len(_cache) > 1000:
            _cache.clear()
        _cache[clave] = (time.monotonic(), demanda)
        return demanda

    @staticmethod
    def por_hora(predicciones: list[dict]) -> list[float] | None:
        horas: list[list[float]] = [[] for _ in range(24)]
        for p in predicciones:
            horas[datetime.fromisoformat(p["timestamp"]).hour].append(float(p["consumo_estimado_kwh"]))
        if not all(horas):
            return None
        return [sum(h) / len(h) for h in horas]
