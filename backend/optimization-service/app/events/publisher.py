# events/publisher.py
import json

import aio_pika

from app.config import settings


class EventPublisher:
    def __init__(self, url: str | None = None, exchange: str | None = None):
        self.url = url or settings.RABBITMQ_URL
        self.exchange_name = exchange or settings.RABBITMQ_EXCHANGE

    async def publish(self, routing_key: str, payload: dict):
        if not self.url:
            return
        # Mismo exchange topic que declara EventConsumer; el default exchange
        # enrutaría por nombre de cola y el mensaje se perdería.
        connection = await aio_pika.connect_robust(self.url)
        async with connection:
            channel = await connection.channel()
            exchange = await channel.declare_exchange(
                self.exchange_name, aio_pika.ExchangeType.TOPIC, durable=True,
            )
            await exchange.publish(
                aio_pika.Message(
                    body=json.dumps(payload, default=str).encode(),
                    content_type="application/json",
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                ),
                routing_key=routing_key,
            )
