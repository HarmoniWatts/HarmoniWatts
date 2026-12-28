# clients/user_client.py
"""
Resuelve el contexto de un contrato con los endpoints internos (entre servicios):

- harmoniwatts-vivienda-api
    GET /api/v1/internal/contratos
    GET /api/v1/internal/contratos/{noContrato}/{codComercializadora}
    GET /api/v1/internal/viviendas
    GET /api/v1/internal/viviendas/{id}/preferencias
- harmoniwatts-electrodomesticos-api
    GET /api/v1/internal/contratos/{noContrato}/{codComercializadora}/electrodomesticos
    GET /api/v1/internal/viviendas/{id}/electrodomesticos/estimacion

Se autentican con la cabecera X-Service-Token (settings.HW_SERVICE_TOKEN), no con el
JWT del usuario, así que también funcionan desde el batch y el consumidor de eventos.
"""
import asyncio
from urllib.parse import quote

from app.clients.http_client import HTTPClient
from app.config import settings
from app.core.exceptions import NotFoundError, UnauthorizedError

SERVICE_TOKEN_HEADER = "X-Service-Token"


def _contrato_path(no_contrato: str, cod_retail: str) -> str:
    return f"{quote(no_contrato, safe='')}/{quote(cod_retail, safe='')}"


class UserClient:
    def __init__(self, http: HTTPClient):
        self.http = http

    def _headers(self) -> dict:
        return {SERVICE_TOKEN_HEADER: settings.HW_SERVICE_TOKEN}

    async def _get_json(self, url: str, not_found: str | None = None):
        r = await self.http.get(url, headers=self._headers())
        if r.status_code == 404 and not_found:
            raise NotFoundError(not_found)
        r.raise_for_status()
        return r.json()

    async def resolver_contexto(self, no_contrato: str, cod_retail: str) -> dict:
        """
        Devuelve:
          {
            "id_cliente": int,
            "id_vivienda": int | None,
            "serie_medidor": str | None,
            "cs_kwh_mes": float | None,
            "electrodomesticos": [...]   # ElectrodomesticoResponse (camelCase)
          }
        """
        path = _contrato_path(no_contrato, cod_retail)
        contrato = await self._get_json(
            f"{settings.VIVIENDA_API_URL}/api/v1/internal/contratos/{path}",
            not_found=f"No existe cliente con contrato {no_contrato}/{cod_retail}",
        )

        electrodomesticos = []
        if contrato.get("idVivienda") is not None:
            electrodomesticos = await self._get_json(
                f"{settings.ELECTRODOMESTICOS_API_URL}/api/v1/internal/contratos/{path}/electrodomesticos",
                not_found=f"No hay vivienda asociada al contrato {no_contrato}/{cod_retail}",
            )

        cs_kwh_mes = contrato.get("csKwhMes")
        return {
            "id_cliente": contrato["idCliente"],
            "id_vivienda": contrato.get("idVivienda"),
            "serie_medidor": None,  # las APIs no exponen la serie del medidor
            "cs_kwh_mes": float(cs_kwh_mes) if cs_kwh_mes is not None else None,
            "electrodomesticos": [e for e in electrodomesticos if e.get("activo", True)],
        }

    async def listar_contratos(self) -> list[dict]:
        """Contratos de clientes activos: [{idCliente, noContrato, codComercializadora, idVivienda}]."""
        return await self._get_json(f"{settings.VIVIENDA_API_URL}/api/v1/internal/contratos")

    # ------------------------------------------------------------------
    # Contexto de una vivienda para las ventanas de oportunidad (HAR-29)
    # ------------------------------------------------------------------
    async def _get_usuario(self, base: str, ruta: str, authorization: str):
        """GET a /api/v1/viviendas{ruta} con el token del usuario: las APIs validan el JWT y la propiedad."""
        r = await self.http.get(f"{base}/api/v1/viviendas{ruta}", headers={"Authorization": authorization})
        if r.status_code in (401, 403):
            raise UnauthorizedError("Sesión inválida o vencida")
        if r.status_code == 404:
            raise NotFoundError("Vivienda no encontrada")
        r.raise_for_status()
        return r.json()

    @staticmethod
    def _buscar(viviendas: list[dict], id_vivienda: int) -> dict:
        vivienda = next((v for v in viviendas if v["id"] == id_vivienda), None)
        if vivienda is None:
            raise NotFoundError("Vivienda no encontrada")
        return vivienda

    async def vivienda_usuario(self, id_vivienda: int, authorization: str) -> dict:
        """La vivienda si es del usuario del token; si no, NotFoundError (no se revela si existe)."""
        return self._buscar(await self._get_usuario(settings.VIVIENDA_API_URL, "", authorization), id_vivienda)

    async def contexto_usuario(self, id_vivienda: int, authorization: str):
        """(vivienda, bloques de confort, electrodomésticos) con el token del usuario.

        Las APIs comprueban que la vivienda sea suya; si no lo es, NotFoundError.
        """
        viviendas, confort, estimacion = await asyncio.gather(
            self._get_usuario(settings.VIVIENDA_API_URL, "", authorization),
            self._get_usuario(settings.VIVIENDA_API_URL, f"/{id_vivienda}/confort", authorization),
            self._get_usuario(
                settings.ELECTRODOMESTICOS_API_URL, f"/{id_vivienda}/electrodomesticos/estimacion", authorization
            ),
        )
        return self._buscar(viviendas, id_vivienda), confort["bloques"], estimacion["electrodomesticos"]

    async def preferencias_usuario(self, id_vivienda: int, authorization: str) -> dict:
        """{idVivienda, balanceAhorroConfort, porDefecto, fechaActualizacion} con el token del usuario."""
        return await self._get_usuario(settings.VIVIENDA_API_URL, f"/{id_vivienda}/preferencias", authorization)

    async def preferencias_interna(self, id_vivienda: int) -> dict:
        """Lo mismo para el cálculo diario (HAR-40)."""
        return await self._get_json(
            f"{settings.VIVIENDA_API_URL}/api/v1/internal/viviendas/{id_vivienda}/preferencias",
            not_found=f"No existe la vivienda {id_vivienda}",
        )

    async def listar_viviendas(self) -> list[dict]:
        """Viviendas con ubicación tarifaria: [{vivienda, bloques}] (cálculo diario)."""
        return await self._get_json(f"{settings.VIVIENDA_API_URL}/api/v1/internal/viviendas")

    async def estimacion_interna(self, id_vivienda: int) -> list[dict]:
        r = await self._get_json(
            f"{settings.ELECTRODOMESTICOS_API_URL}/api/v1/internal/viviendas/{id_vivienda}/electrodomesticos/estimacion",
            not_found=f"No existe la vivienda {id_vivienda}",
        )
        return r["electrodomesticos"]
