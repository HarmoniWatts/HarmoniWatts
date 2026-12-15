# tasks/recalculo.py
"""
Recálculo de ventanas de oportunidad y recomendaciones de un contrato, fuera de una
petición HTTP: lo usan el endpoint POST .../recalcular, el batch diario y el consumidor
de eventos. Cada contrato abre y cierra su propia sesión de PostgreSQL.
"""
import logging

from app.clients.http_client import HTTPClient
from app.clients.prediction_client import PredictionClient
from app.clients.tariff_client import TariffClient
from app.clients.user_client import UserClient
from app.repositories.db import SessionLocal
from app.repositories.mongo_repo import MongoRepo
from app.repositories.optimization_repo import OptimizationRepo
from app.services.recomendaciones_service import RecomendacionesService
from app.services.ventanas_service import VentanasService

logger = logging.getLogger(__name__)


async def recalcular_contrato(
    no_contrato: str,
    cod_retail: str,
    *,
    http: HTTPClient | None = None,
    mongo: MongoRepo | None = None,
) -> dict:
    propio_http = http is None
    http = http or HTTPClient()
    mongo = mongo or MongoRepo()
    db = SessionLocal()
    try:
        repo = OptimizationRepo(db, mongo)
        ventanas_service = VentanasService(
            UserClient(http), TariffClient(http), PredictionClient(http), repo, mongo,
        )
        ventanas = await ventanas_service.calcular(no_contrato, cod_retail)
        recomendaciones = await RecomendacionesService(repo, mongo).generar(no_contrato, cod_retail)
        return {
            "no_contrato": no_contrato,
            "cod_retail": cod_retail,
            "ventanas": len(ventanas),
            "recomendaciones": len(recomendaciones),
        }
    finally:
        db.close()
        if propio_http:
            await http.close()


async def recalcular_todos() -> dict:
    """Recalcula todos los contratos activos. Un fallo en un contrato no detiene el resto."""
    http = HTTPClient()
    mongo = MongoRepo()
    ok, errores = 0, []
    try:
        contratos = await UserClient(http).listar_contratos()
        for c in contratos:
            no_contrato, cod_retail = c["noContrato"], c["codComercializadora"]
            try:
                await recalcular_contrato(no_contrato, cod_retail, http=http, mongo=mongo)
                ok += 1
            except Exception as exc:
                logger.exception("Falló el recálculo de %s/%s", no_contrato, cod_retail)
                errores.append({"no_contrato": no_contrato, "cod_retail": cod_retail, "error": str(exc)})
    finally:
        await http.close()
    logger.info("Recálculo completo: %s contratos OK, %s con error", ok, len(errores))
    return {"ok": ok, "errores": errores}
