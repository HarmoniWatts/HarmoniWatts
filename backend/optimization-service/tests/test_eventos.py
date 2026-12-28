"""Consumidor de eventos: qué se recalcula según el evento (HAR-40: preferencias.actualizadas)."""
import json
from contextlib import asynccontextmanager

import pytest

from app.events import consumer


class Mensaje:
    def __init__(self, routing_key: str, cuerpo):
        self.routing_key = routing_key
        self.body = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode()

    @asynccontextmanager
    async def process(self, requeue=False):
        yield


@pytest.fixture
def llamadas(monkeypatch):
    hechas = []

    async def vivienda(id_vivienda):
        hechas.append(("vivienda", id_vivienda))

    async def contrato(no_contrato, cod_retail):
        hechas.append(("contrato", no_contrato, cod_retail))

    async def todos():
        hechas.append(("todos",))

    monkeypatch.setattr(consumer, "recalcular_vivienda", vivienda)
    monkeypatch.setattr(consumer, "recalcular_contrato", contrato)
    monkeypatch.setattr(consumer, "recalcular_todos", todos)
    return hechas


async def test_preferencias_de_una_vivienda_recalcula_solo_esa_aunque_no_tenga_contrato(llamadas):
    evento = {"id_vivienda": 5, "no_contrato": None, "cod_retail": None, "cambio": "balance",
              "balance_ahorro_confort": 80}
    await consumer.EventConsumer("amqp://x")._on_message(Mensaje("preferencias.actualizadas", evento))
    assert llamadas == [("vivienda", 5)]


async def test_evento_por_contrato_y_evento_general(llamadas):
    c = consumer.EventConsumer("amqp://x")
    await c._on_message(Mensaje("electrodomestico.actualizado", {"no_contrato": "1", "cod_retail": "ENERTOTAL"}))
    await c._on_message(Mensaje("tarifa.publicada", {"mes": "2026-12"}))
    await c._on_message(Mensaje("tarifa.publicada", b"no es json"))
    assert llamadas == [("contrato", "1", "ENERTOTAL"), ("todos",)]
