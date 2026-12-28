"""Ranking, tarifa, seguridad de las rutas y degradación cuando falta la predicción."""
from datetime import date, datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.clients import prediction_client, tariff_client
from app.clients.prediction_client import PredictionClient
from app.clients.tariff_client import TariffClient
from app.clients.user_client import UserClient
from app.config import settings
from app.main import app
from app.services.ventanas_service import VentanasService
from tests.test_ventanas import PRECIOS, perfil

VIVIENDA = {"id": 14, "idZona": 2, "codMercado": "CALI", "estrato": 3,
            "numeroContrato": "C-1", "codComercializadora": "ENERTOTAL"}
AHORA = datetime(2026, 12, 14, 10)


def electro(id, nombre, usos, kwh=1.0, **extra):
    return {"id": id, "nombre": nombre, "tipoCodigo": None, "activo": True, "optimizable": True,
            "horasSemana": sum(u[2] for u in usos), "perfilSemanal": perfil(*usos, kwh=kwh)} | extra


class Tarifa:
    def __init__(self, mes="2026-12"):
        self.tarifa = {"mes": mes, "precios": PRECIOS}

    async def get_tarifa_ubicacion(self, *_):
        return self.tarifa


class SinPrediccion:
    async def get_demanda_por_hora(self, *_):
        return None


@pytest.fixture(autouse=True)
def sin_cache():
    tariff_client._cache.clear()
    prediction_client._cache.clear()


def http(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def rankear(electros, tarifa=None, vivienda=VIVIENDA, balance=None):
    return await VentanasService(None, tarifa or Tarifa(), SinPrediccion()).ranking(
        vivienda, [], electros, AHORA, balance)


async def test_ranking_por_ahorro_mensual_y_no_por_ahorro_de_un_uso():
    r = await rankear([
        electro(1, "Horno", [(0, 19, 1)], kwh=2.0),
        electro(2, "Ducha", [(d, 19, 1) for d in range(7)]),
        electro(3, "Nevera", [(0, 19, 1)], optimizable=False),
        electro(4, "Lavadora", [], horasSemana=0),
        electro(5, "Bomba", [(0, 19, 1)], horasSemana=168),
        electro(6, "Viejo", [(0, 19, 1)], activo=False),
    ])
    assert [(o["posicion"], o["nombre"]) for o in r["oportunidades"]] == [(1, "Ducha"), (2, "Horno")]
    assert {d["nombre"]: d["motivo"] for d in r["descartados"]} == {
        "Nevera": "NO_OPTIMIZABLE", "Lavadora": "SIN_HORARIO", "Bomba": "SIN_HORARIO"}
    assert r["ahorroMensualCop"] == pytest.approx(sum(o["ahorroMensualCop"] for o in r["oportunidades"]), abs=0.01)
    assert r["tarifa"]["vigente"] is True


async def test_cambia_con_la_tarifa():
    e = [electro(1, "Ducha", [(0, 19, 1)])]
    plana = Tarifa("2026-10")
    plana.tarifa["precios"] = [800.0] * 24
    r = await rankear(e, plana)
    assert r["oportunidades"] == [] and r["descartados"][0]["motivo"] == "MEJOR_HORA"
    assert r["tarifa"]["vigente"] is False


async def test_sin_ciudad_no_se_calcula():
    r = await rankear([], vivienda={"id": 1, "estrato": 3})
    assert (r["disponible"], r["motivo"]) == (False, "SIN_UBICACION")


async def test_tarifa_usa_el_ultimo_mes_publicado():
    def handler(req):
        if req.url.path.endswith("calendario"):
            return httpx.Response(200, json={"meses": [{"mes": m, "publicado": m <= 10} for m in range(1, 13)]})
        if req.url.params["fecha"] != "2026-10-01":
            return httpx.Response(404)
        precios = [{"hora": h + 1, "tipo_hora": "MEDIA", "precio": p} for h, p in enumerate(PRECIOS)]
        return httpx.Response(200, json={"precios": precios})

    t = await TariffClient(http(handler)).get_tarifa_ubicacion(2, "CALI", 3, date(2026, 12, 14))
    assert t == {"mes": "2026-10", "precios": PRECIOS}


async def test_prediccion_caida_o_incompleta_no_rompe_el_calculo():
    def caida(req):
        raise httpx.ConnectError("caído")

    assert await PredictionClient(http(caida)).get_demanda_por_hora("1", "X") is None
    una = [{"timestamp": "2026-12-14T10:00:00", "consumo_estimado_kwh": 0.5}]
    parcial = http(lambda _: httpx.Response(200, json={"predicciones": una}))
    assert await PredictionClient(parcial).get_demanda_por_hora("2", "X") is None


def cliente(handler):
    app.dependency_overrides[deps.get_ranking_service] = lambda: VentanasService(
        UserClient(http(handler)), Tarifa(), SinPrediccion())
    return TestClient(app)  # sin «with»: no arranca el batch


@pytest.fixture
def limpiar():
    yield
    app.dependency_overrides.clear()


def apis(req):
    assert req.headers["authorization"] == "Bearer abc"
    if req.url.path.endswith("/preferencias"):
        return httpx.Response(200, json={"idVivienda": 14, "balanceAhorroConfort": 1, "porDefecto": False})
    if req.url.path.endswith("/confort"):
        return httpx.Response(200, json={"bloques": []})
    if req.url.path.endswith("/estimacion"):
        return httpx.Response(200, json={"electrodomesticos": [electro(1, "Ducha", [(0, 19, 1)])]})
    return httpx.Response(200, json=[VIVIENDA])


URL = "/api/v1/optimization/viviendas/{}/oportunidades"
AUTH = {"Authorization": "Bearer abc"}


def test_endpoint_del_usuario(limpiar):
    r = cliente(apis).get(URL.format(14), headers=AUTH)
    assert r.status_code == 200 and r.json()["oportunidades"][0]["nombre"] == "Ducha"


def test_vivienda_ajena_404_y_sin_token_401(limpiar):
    c = cliente(apis)
    assert c.get(URL.format(99), headers=AUTH).status_code == 404
    assert c.get(URL.format(14)).status_code == 401


def test_si_no_se_pueden_leer_los_horarios_de_confort_no_se_recomienda(limpiar):
    def sin_confort(req):
        return httpx.Response(500) if req.url.path.endswith("/confort") else apis(req)

    assert cliente(sin_confort).get(URL.format(14), headers=AUTH).status_code == 502


@pytest.mark.parametrize("esperado,enviado", [("", ""), ("secreto", ""), ("secreto", "otro")])
def test_rutas_por_contrato_exigen_token_de_servicio(monkeypatch, esperado, enviado):
    monkeypatch.setattr(settings, "HW_SERVICE_TOKEN", esperado)
    r = TestClient(app).get("/api/v1/optimization/plan/C-1/ENERTOTAL", headers={"X-Service-Token": enviado})
    assert r.status_code == 401


# --- HAR-40: balance ahorro/confort ----------------------------------------
# Secadora: 2 kWh en punta (18:00) → valle 23:00, 5 h después, mucho ahorro.
# Ducha: 1 kWh a las 04:00 (media) → valle 03:00, 1 h antes, poco ahorro.
BALANCE = [electro(1, "Secadora", [(0, 18, 1)], kwh=2.0), electro(2, "Ducha", [(0, 4, 1)])]


async def test_el_balance_reordena_el_ranking():
    ahorro = await rankear(BALANCE, balance=100)
    confort = await rankear(BALANCE, balance=1)
    assert [o["nombre"] for o in ahorro["oportunidades"]] == ["Secadora", "Ducha"]
    assert [o["nombre"] for o in confort["oportunidades"]] == ["Ducha", "Secadora"]
    assert [o["posicion"] for o in confort["oportunidades"]] == [1, 2]
    assert (ahorro["balanceAhorroConfort"], confort["balanceAhorroConfort"]) == (100, 1)
    assert {o["nombre"]: o["desplazamientoHoras"] for o in confort["oportunidades"]} == {"Secadora": 5, "Ducha": 1}
    assert ahorro["oportunidades"][0]["puntuacion"] == 1.0
    # El balance ordena; el ahorro de cada oportunidad no cambia
    assert ahorro["ahorroMensualCop"] == confort["ahorroMensualCop"]


async def test_sin_balance_se_usa_50():
    r = await rankear(BALANCE)
    assert r["balanceAhorroConfort"] == 50
    assert [o["nombre"] for o in r["oportunidades"]] == ["Secadora", "Ducha"]


def test_endpoint_del_usuario_usa_su_balance(limpiar):
    r = cliente(lambda req: apis(req) if not req.url.path.endswith("/estimacion")
                else httpx.Response(200, json={"electrodomesticos": BALANCE})).get(URL.format(14), headers=AUTH)
    assert r.status_code == 200
    assert r.json()["balanceAhorroConfort"] == 1
    assert [o["nombre"] for o in r.json()["oportunidades"]] == ["Ducha", "Secadora"]


def test_si_no_se_puede_leer_el_balance_se_calcula_con_50(limpiar):
    def sin_balance(req):
        return httpx.Response(500) if req.url.path.endswith("/preferencias") else apis(req)

    r = cliente(sin_balance).get(URL.format(14), headers=AUTH)
    assert r.status_code == 200 and r.json()["balanceAhorroConfort"] == 50


class UserInterno:
    def __init__(self, balance):
        self.balance = balance

    async def estimacion_interna(self, _):
        return BALANCE

    async def preferencias_interna(self, id_vivienda):
        assert id_vivienda == 14
        return {"balanceAhorroConfort": self.balance}


class Repos:
    def __init__(self):
        self.filas, self.log = None, None

    def reemplazar_ventanas_del_dia(self, id_vivienda, fecha, filas):
        self.filas = filas

    async def log_ranking(self, r, vivienda):
        self.log = r


async def test_calculo_diario_guarda_puntuacion_y_balance(monkeypatch):
    from app.services import ventanas_service
    monkeypatch.setattr(ventanas_service, "ahora_local", lambda: AHORA)
    repos = Repos()
    svc = VentanasService(UserInterno(1), Tarifa(), SinPrediccion(), repos, repos)
    filas = await svc.calcular_vivienda(VIVIENDA, [])
    assert [(f.nombre_electro, f.posicion, f.balance_usado) for f in filas] == [("Ducha", 1, 1), ("Secadora", 2, 1)]
    assert filas[0].puntuacion > filas[1].puntuacion
    assert repos.log["balanceAhorroConfort"] == 1
