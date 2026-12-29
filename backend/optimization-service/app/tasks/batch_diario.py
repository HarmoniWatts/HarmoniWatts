from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config import settings
from app.tasks.recalculo import recalcular_todos

scheduler = AsyncIOScheduler(timezone=settings.TZ)


async def batch_diario():
    """Recalcula ventanas y recomendaciones de todos los contratos activos."""
    return await recalcular_todos()


scheduler.add_job(batch_diario, "cron", hour=settings.BATCH_HORA, minute=0)
