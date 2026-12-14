# events/consumer.py
class EventConsumer:
    def __init__(self, url: str):
        self.url = url
        self.connection = None

    async def start(self):
        # Escuchar tarifa.publicada, prediccion.generada, preferencias.actualizadas
        import aio_pika

        self.connection = await aio_pika.connect_robust(self.url)
        channel = await self.connection.channel()
        exchange = await channel.declare_exchange(
            "harmoniwatts",
            aio_pika.ExchangeType.TOPIC,
            durable=True,
        )
        queue = await channel.declare_queue("optimization-events", durable=True)
        for routing_key in (
            "tarifa.publicada",
            "prediccion.generada",
            "preferencias.actualizadas",
            "electrodomestico.actualizado",
        ):
            await queue.bind(exchange, routing_key=routing_key)

    async def stop(self):
        if self.connection:
            await self.connection.close()