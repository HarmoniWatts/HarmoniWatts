import logging

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.routers import oportunidades, periodos_criticos, cargas_flexibles, recomendaciones, plan, decisiones
from app.core.exceptions import InvalidInputError, NotFoundError
from app.events.consumer import EventConsumer
from app.tasks.batch_diario import scheduler
from app.repositories.db import engine
from app.domain.models import Base, ClasificacionCarga, PeriodoCritico, PlanHorario, VentanaOportunidad

logger = logging.getLogger(__name__)

app = FastAPI(title="optimization-service", version="1.0.0")

app.include_router(oportunidades.router, prefix="/api/v1/optimization")
app.include_router(periodos_criticos.router, prefix="/api/v1/optimization")
app.include_router(cargas_flexibles.router, prefix="/api/v1/optimization")
app.include_router(recomendaciones.router, prefix="/api/v1/optimization")
app.include_router(plan.router, prefix="/api/v1/optimization")
app.include_router(decisiones.router, prefix="/api/v1/optimization")


@app.exception_handler(NotFoundError)
async def not_found_handler(request: Request, exc: NotFoundError):
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(InvalidInputError)
async def invalid_input_handler(request: Request, exc: InvalidInputError):
    return JSONResponse(status_code=422, content={"detail": str(exc)})


@app.exception_handler(httpx.HTTPStatusError)
async def upstream_error_handler(request: Request, exc: httpx.HTTPStatusError):
    # Fallo de un servicio externo (incluido un 401 por X-Service-Token mal configurado,
    # que es un error de este servicio, no del cliente): 502.
    status = exc.response.status_code
    return JSONResponse(
        status_code=502,
        content={"detail": f"Error del servicio externo {exc.request.url.host}: HTTP {status}"},
    )


@app.exception_handler(httpx.RequestError)
async def upstream_unreachable_handler(request: Request, exc: httpx.RequestError):
    return JSONResponse(
        status_code=502,
        content={"detail": f"Servicio externo no disponible: {exc.request.url.host}"},
    )


# Solo las tablas propias del servicio: cliente, vivienda, electrodomestico,
# preferenciaconfort, recomendacion y decisionrecomendacion las crean los scripts SQL.
TABLAS_PROPIAS = [
    VentanaOportunidad.__table__,
    PeriodoCritico.__table__,
    ClasificacionCarga.__table__,
    PlanHorario.__table__,
]

event_consumer = EventConsumer()


@app.on_event("startup")
async def startup():
    Base.metadata.create_all(bind=engine, tables=TABLAS_PROPIAS)
    scheduler.start()
    try:
        await event_consumer.start()
    except Exception:
        # Sin RabbitMQ el servicio sigue funcionando; solo no recalcula por eventos.
        logger.exception("No se pudo iniciar el consumidor de eventos")


@app.on_event("shutdown")
async def shutdown():
    scheduler.shutdown()
    await event_consumer.stop()
