# tasks/recalculo.py
"""
Cálculo diario de ventanas y recomendaciones, fuera de la petición del usuario: lo usan
POST .../recalcular, el batch diario, el arranque y el consumidor de eventos.
"""
import asyncio
import logging

from app.clients.http_client import HTTPClient
from app.clients.prediction_client import PredictionClient
from app.clients.tariff_client import TariffClient
from app.clients.user_client import UserClient
from app.core.exceptions import NotFoundError
from app.repositories.db import SessionLocal
from app.repositories.mongo_repo import MongoRepo
from app.repositories.optimization_repo import OptimizationRepo
from app.services.recomendaciones_service import RecomendacionesService
from app.services.ventanas_service import VentanasService, ahora_local

logger = logging.getLogger(__name__)


def _servicio(http: HTTPClient, db, mongo: MongoRepo) -> VentanasService:
    return VentanasService(
        UserClient(http), TariffClient(http), PredictionClient(http), OptimizationRepo(db, mongo), mongo
    )


async def recalcular_contrato(no_contrato: str, cod_retail: str) -> dict:
    http, db, mongo = HTTPClient(), SessionLocal(), MongoRepo()
    try:
        servicio = _servicio(http, db, mongo)
        c = await servicio.vivienda_de_contrato(no_contrato, cod_retail)
        ventanas = await servicio.calcular_vivienda(c["vivienda"], c["bloques"])
        recos = await RecomendacionesService(OptimizationRepo(db, mongo), mongo).generar(c["vivienda"])
        return {
            "no_contrato": no_contrato,
            "cod_retail": cod_retail,
            "ventanas": len(ventanas),
            "recomendaciones": len(recos),
        }
    finally:
        db.close()
        await http.close()


async def recalcular_vivienda(id_vivienda: int) -> dict:
    """Una vivienda, tenga o no contrato (p. ej. preferencias.actualizadas, HAR-40)."""
    http, db, mongo = HTTPClient(), SessionLocal(), MongoRepo()
    try:
        c = next((c for c in await UserClient(http).listar_viviendas() if c["vivienda"]["id"] == id_vivienda), None)
        if c is None:
            raise NotFoundError(f"La vivienda {id_vivienda} no tiene ubicación tarifaria")
        ventanas = await _servicio(http, db, mongo).calcular_vivienda(c["vivienda"], c["bloques"])
        recos = await RecomendacionesService(OptimizationRepo(db, mongo), mongo).generar(c["vivienda"])
        return {"id_vivienda": id_vivienda, "ventanas": len(ventanas), "recomendaciones": len(recos)}
    finally:
        db.close()
        await http.close()


async def recalcular_todos() -> dict:
    """Todas las viviendas con ubicación tarifaria. Un fallo en una no detiene el resto."""
    http, mongo = HTTPClient(), MongoRepo()
    ok, errores = 0, []
    try:
        for c in await UserClient(http).listar_viviendas():
            v = c["vivienda"]
            db = SessionLocal()
            try:
                await _servicio(http, db, mongo).calcular_vivienda(v, c["bloques"])
                # También sin contrato: las rutas del usuario trabajan por vivienda
                await RecomendacionesService(OptimizationRepo(db, mongo), mongo).generar(v)
                ok += 1
            except Exception as exc:
                logger.exception("Falló el cálculo de la vivienda %s", v["id"])
                errores.append({"id_vivienda": v["id"], "error": str(exc)})
            finally:
                db.close()
    finally:
        await http.close()
    logger.info("Cálculo diario: %s viviendas OK, %s con error", ok, len(errores))
    return {"ok": ok, "errores": errores}


async def recalcular_si_falta(intentos: int = 15, espera_s: float = 60) -> None:
    """Al arrancar: si el servidor estaba apagado a la hora del batch, el cálculo de hoy se hace ahora.

    Reintenta porque al encender todo a la vez las otras APIs tardan más en estar listas.
    """
    for i in range(1, intentos + 1):
        try:
            db = SessionLocal()
            try:
                if OptimizationRepo(db).hay_ventanas(ahora_local().date()):
                    return
            finally:
                db.close()
            if not (await recalcular_todos())["errores"]:
                return
        except Exception as exc:
            logger.warning("Cálculo pendiente de hoy, intento %s/%s: %s", i, intentos, type(exc).__name__)
        await asyncio.sleep(espera_s)
