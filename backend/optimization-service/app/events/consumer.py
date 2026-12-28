# events/consumer.py
import json
import logging

import aio_pika

from app.config import settings
from app.tasks.recalculo import recalcular_contrato, recalcular_todos, recalcular_vivienda

logger = logging.getLogger(__name__)

ROUTING_KEYS = (
    "tarifa.publicada",
    "prediccion.generada",
    "preferencias.actualizadas",
    "electrodomestico.actualizado",
)


class EventConsumer:
    """
    Escucha los eventos que invalidan las ventanas calculadas y recalcula:
    - si el evento trae id_vivienda (preferencias.actualizadas de vivienda-api), solo esa vivienda,
      aunque no tenga contrato;
    - si trae no_contrato y cod_retail (o cod_comercializadora), solo ese contrato;
    - si no (p. ej. tarifa.publicada para toda una comercializadora), todos los contratos.
    """

    def __init__(self, url: str | None = None):
        self.url = url or settings.RABBITMQ_URL
        self.connection = None

    async def start(self):
        if not self.url:
            logger.info("Sin RABBITMQ_URL: no se escuchan eventos")
            return
        self.connection = await aio_pika.connect_robust(self.url)
        channel = await self.connection.channel()
        await channel.set_qos(prefetch_count=1)
        exchange = await channel.declare_exchange(
            settings.RABBITMQ_EXCHANGE, aio_pika.ExchangeType.TOPIC, durable=True,
        )
        queue = await channel.declare_queue("optimization-events", durable=True)
        for routing_key in ROUTING_KEYS:
            await queue.bind(exchange, routing_key=routing_key)
        await queue.consume(self._on_message)
        logger.info("Consumidor de eventos escuchando %s", ", ".join(ROUTING_KEYS))

    async def _on_message(self, message: aio_pika.abc.AbstractIncomingMessage):
        # requeue=False: un mensaje que falla no se reintenta en bucle.
        async with message.process(requeue=False):
            try:
                payload = json.loads(message.body or b"{}")
            except ValueError:
                logger.warning("Evento %s con cuerpo no JSON: descartado", message.routing_key)
                return
            id_vivienda = payload.get("id_vivienda")
            no_contrato = payload.get("no_contrato")
            cod_retail = payload.get("cod_retail") or payload.get("cod_comercializadora")
            try:
                if isinstance(id_vivienda, int) and id_vivienda > 0:
                    await recalcular_vivienda(id_vivienda)
                elif no_contrato and cod_retail:
                    await recalcular_contrato(no_contrato, cod_retail)
                else:
                    await recalcular_todos()
            except Exception:
                logger.exception("Falló el recálculo por el evento %s", message.routing_key)

    async def stop(self):
        if self.connection:
            await self.connection.close()
