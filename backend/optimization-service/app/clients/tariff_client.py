# clients/tariff_client.py
import time
from datetime import date
from urllib.parse import quote

from app.config import settings


CACHE_TTL_S = 30 * 60  # tarifa publicada: igual que insights-service
# La estimada (mes aún sin publicar) o la falta de tarifa se guardan poco: cuando la
# comercializadora publica el mes, sus precios deben reemplazar la estimación enseguida.
CACHE_TTL_ESTIMADA_S = 5 * 60
_cache: dict[tuple, tuple[float, dict | None]] = {}


class TariffClient:
    def __init__(self, http):
        self.http = http

    async def get_tarifa_ubicacion(self, id_zona: int, cod_mercado: str, estrato: int, fecha: date) -> dict | None:
        """{mes: 'YYYY-MM', precios: [24], estimada: bool} de la ubicación de la vivienda, o None si no hay.

        Si el mes aún no está publicado usa el último publicado, como el resto de la aplicación.
        """
        clave = (id_zona, cod_mercado, estrato, fecha)
        guardada = _cache.get(clave)
        if guardada and time.monotonic() - guardada[0] < self._ttl(guardada[1]):
            return guardada[1]
        params = {"id_zona": id_zona, "cod_mercado": cod_mercado, "estrato": estrato}
        tarifa = await self._tarifa(params, fecha) or await self._ultima_publicada(params, fecha.year)
        if len(_cache) > 1000:
            _cache.clear()
        _cache[clave] = (time.monotonic(), tarifa)
        return tarifa

    @staticmethod
    def _ttl(tarifa: dict | None) -> int:
        return CACHE_TTL_S if tarifa and not tarifa["estimada"] else CACHE_TTL_ESTIMADA_S

    async def _tarifa(self, params: dict, fecha: date) -> dict | None:
        data = await self._get_o_none("tarifa", params | {"fecha": fecha.isoformat()})
        precios = self.a_lista_horaria(data or {})
        if None in precios:
            return None
        return {"mes": fecha.strftime("%Y-%m"), "precios": precios, "estimada": bool(data.get("es_estimado"))}

    async def _ultima_publicada(self, params: dict, anio: int) -> dict | None:
        for a in (anio, anio - 1):
            cal = await self._get_o_none("calendario", params | {"anio": a}) or {}
            meses = [m["mes"] for m in cal.get("meses", []) if m.get("publicado")]
            if meses:
                return await self._tarifa(params, date(a, max(meses), 1))
        return None

    async def _get_o_none(self, recurso: str, params: dict) -> dict | None:
        r = await self.http.get(f"{settings.TARIFF_SERVICE_URL}/api/v1/tariff/ubicacion/{recurso}", params=params)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()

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
