# events/publisher.py
import json
import aio_pika

class EventPublisher:
    def __init__(self, url: str = None):
        from app.config import settings

        self.url = url or settings.RABBITMQ_URL

    async def publish(self, routing_key: str, payload: dict):
        connection = await aio_pika.connect_robust(self.url)
        async with connection:
            channel = await connection.channel()
            await channel.default_exchange.publish(
                aio_pika.Message(body=json.dumps(payload).encode()),
                routing_key=routing_key,
            )