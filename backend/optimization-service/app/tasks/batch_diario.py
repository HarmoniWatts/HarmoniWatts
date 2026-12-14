from apscheduler.schedulers.asyncio import AsyncIOScheduler
from app.config import settings

scheduler = AsyncIOScheduler(timezone=settings.TZ)

async def batch_diario():
    # El recálculo completo requiere contratos y viviendas disponibles en user-service.
    # Este batch queda preparado para registrar su ejecución sin bloquear el servicio.
    return {"estado": "pendiente_contexto"}

scheduler.add_job(batch_diario, "cron", hour=settings.BATCH_HORA, minute=0)