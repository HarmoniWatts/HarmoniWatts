import asyncio
import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.deps import token_servicio
from app.api.routers import (
    cargas_flexibles,
    decisiones,
    oportunidades,
    periodos_criticos,
    plan,
    recomendaciones,
    viviendas,
)
from app.config import settings
from app.core.exceptions import InvalidInputError, NotFoundError, UnauthorizedError
from app.events.consumer import EventConsumer
from app.tasks.batch_diario import scheduler
from app.tasks.recalculo import recalcular_si_falta

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Las tablas las crea sql/migrate-optimization.sql
    scheduler.start()
    pendiente = asyncio.create_task(recalcular_si_falta())
    consumer = EventConsumer()
    try:
        await consumer.start()
    except Exception:
        # Sin RabbitMQ el servicio sigue funcionando; solo no recalcula por eventos.
        logger.exception("No se pudo iniciar el consumidor de eventos")
    yield
    pendiente.cancel()
    scheduler.shutdown(wait=False)
    await consumer.stop()


app = FastAPI(title="optimization-service", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()],
    # POST: decisiones del usuario sobre sus recomendaciones (aceptar, rechazar, ajustar, lote)
    # PUT: preferencia de balance costo-confort (HAR-40)
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Authorization", "Content-Type"],
)

PREFIJO = "/api/v1/optimization"
app.include_router(viviendas.router, prefix=PREFIJO)
for r in (oportunidades, periodos_criticos, cargas_flexibles, recomendaciones, plan, decisiones):
    app.include_router(r.router, prefix=PREFIJO, dependencies=[Depends(token_servicio)])


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.exception_handler(UnauthorizedError)
async def unauthorized_handler(request: Request, exc: UnauthorizedError):
    return JSONResponse(status_code=401, content={"detail": str(exc)})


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
