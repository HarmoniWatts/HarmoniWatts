from datetime import datetime

from motor.motor_asyncio import AsyncIOMotorClient

from app.config import settings


class MongoRepo:
    def __init__(self):
        self.client = AsyncIOMotorClient(settings.MONGO_URL)
        self.db = self.client[settings.MONGO_DB]

    async def log_ventanas(
        self,
        *,
        no_contrato,
        cod_comercializadora,
        id_cliente=None,
        serie_medidor=None,
        id_vivienda=None,
        fecha,
        ventanas,
        descartadas,
        balance_usado,
        modelo_usado,
    ):
        await self.db.ventanas_calculadas.insert_one({
            "no_contrato": no_contrato,
            "cod_comercializadora": cod_comercializadora,
            "id_cliente": id_cliente,
            "serie_medidor": serie_medidor,
            "id_vivienda": id_vivienda,
            "fecha_calculo": fecha,
            "balance_usado": balance_usado,
            "modelo_usado": modelo_usado,
            "ventanas": ventanas,
            "descartadas": descartadas,
            "generado_en": datetime.utcnow(),
        })

    async def log_decision_detalle(self, payload: dict):
        await self.db.detalle_decisiones.insert_one(payload)