"""HAR-40: guardar el balance ahorro/confort y recalcular las recomendaciones de hoy."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.main import app
from app.services.preferencia_service import PreferenciaService


class Repo:
    def __init__(self, balance=None):
        self.balance = balance

    def get_balance(self, id_vivienda):
        return self.balance

    def guardar_balance(self, id_vivienda, balance):
        self.balance = balance


class Ventanas:
    def __init__(self, falla=False):
        self.calculadas = []
        self.falla = falla
        self.user = SimpleNamespace(contexto_usuario=self._contexto)

    async def _contexto(self, id_vivienda, authorization):
        if self.falla:
            raise RuntimeError("vivienda-api caída")
        return {"id": id_vivienda}, [], []

    async def calcular_vivienda(self, vivienda, bloques, electros):
        self.calculadas.append(vivienda["id"])
        return []


class Recos:
    async def generar(self, vivienda):
        return [object(), object()]


def test_sin_elegir_usa_50():
    out = PreferenciaService(Repo(), Ventanas(), Recos()).obtener(14)
    assert out == {"idVivienda": 14, "elegido": False,
                   "balance": {"valor": 50, "desplazamientoMaxHoras": 12, "aprovechamientoMinimoPct": 25.3}}


@pytest.mark.asyncio
async def test_guardar_recalcula_las_recomendaciones_de_hoy():
    repo, ventanas = Repo(), Ventanas()
    out = await PreferenciaService(repo, ventanas, Recos()).guardar(14, 90, "Bearer abc")
    assert repo.balance == 90 and ventanas.calculadas == [14]
    assert out["elegido"] and out["balance"]["valor"] == 90 and out["recalculado"] and out["recomendaciones"] == 2


@pytest.mark.asyncio
async def test_si_el_recalculo_falla_la_preferencia_queda_guardada():
    repo = Repo()
    out = await PreferenciaService(repo, Ventanas(falla=True), Recos()).guardar(14, 10, "Bearer abc")
    assert repo.balance == 10 and out["recalculado"] is False


@pytest.fixture
def cliente():
    repo = Repo(30)

    async def propia(id_vivienda: int = 14):
        return id_vivienda

    app.dependency_overrides[deps.vivienda_del_usuario] = propia
    app.dependency_overrides[deps.get_preferencia_service] = lambda: PreferenciaService(repo, Ventanas(), Recos())
    yield TestClient(app), repo
    app.dependency_overrides.clear()


def test_rutas_get_y_put(cliente):
    c, repo = cliente
    auth = {"Authorization": "Bearer abc"}
    assert c.get("/api/v1/optimization/viviendas/14/preferencia", headers=auth).json()["balance"]["valor"] == 30
    r = c.put("/api/v1/optimization/viviendas/14/preferencia", json={"balance": 75}, headers=auth)
    assert r.status_code == 200 and repo.balance == 75 and r.json()["recalculado"] is True
    assert c.put("/api/v1/optimization/viviendas/14/preferencia", json={"balance": 0}, headers=auth).status_code == 422
    assert c.put("/api/v1/optimization/viviendas/14/preferencia", json={"balance": 101}, headers=auth).status_code == 422


def test_cors_permite_put_desde_el_frontend():
    """El navegador envía un preflight OPTIONS antes del PUT /preferencia."""
    from fastapi.testclient import TestClient

    from app.main import app

    r = TestClient(app).options(
        "/api/v1/optimization/viviendas/1/preferencia",
        headers={"Origin": "http://localhost:4200", "Access-Control-Request-Method": "PUT"},
    )
    assert r.status_code == 200
    assert "PUT" in r.headers["access-control-allow-methods"]
