import logging
from datetime import datetime, timezone

from motor.motor_asyncio import AsyncIOMotorClient

from app.config import settings

logger = logging.getLogger(__name__)


class MongoRepo:
    def __init__(self):
        self.client = AsyncIOMotorClient(settings.MONGO_URL, serverSelectionTimeoutMS=3000)
        self.db = self.client[settings.MONGO_DB]

    async def log_ranking(self, ranking: dict, vivienda: dict):
        """Histórico del cálculo diario. Es auxiliar: si MongoDB falla solo queda en el log."""
        try:
            await self.db.ventanas_calculadas.insert_one({
                **ranking,
                "no_contrato": vivienda.get("numeroContrato"),
                "cod_comercializadora": vivienda.get("codComercializadora"),
                "fecha_calculo": ranking["generadoEn"][:10],
                "generado_en": datetime.now(timezone.utc),
            })
        except Exception:
            logger.exception("No se pudo guardar el histórico de ventanas en MongoDB")

    async def log_decision_detalle(self, payload: dict):
        await self.db.detalle_decisiones.insert_one(payload)
