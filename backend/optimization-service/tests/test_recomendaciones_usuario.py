"""Rutas del usuario sobre sus recomendaciones: listar, decidir, lote, historial, simulación (HAR-36),
ahorro acumulado (HAR-18), propiedad y CORS."""
from datetime import date, datetime, time
from decimal import Decimal
from types import SimpleNamespace

import httpx
import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from app.api import deps
from app.config import settings
from app.domain.alcance import Alcance
from app.main import app
from app.clients.tariff_client import TariffClient
from app.clients.user_client import UserClient
from app.services.ahorro_service import AhorroService
from app.services.decisiones_service import DecisionesService
from app.services.recomendaciones_service import RecomendacionesService
from app.services.simulacion_service import SimulacionService

HOY = date(2026, 12, 14)
AUTH = {"Authorization": "Bearer abc"}
BASE = "/api/v1/optimization/viviendas"


def reco(id, id_vivienda=14, contrato=("C-1", "ENERTOTAL"), electro=1, estado="pendiente"):
    return SimpleNamespace(
        id_recomendacion=id, id_vivienda=id_vivienda, no_contrato=contrato[0], cod_comercializadora=contrato[1],
        id_electro=electro, fecha_propuesta=HOY, hora_inicio_sugerida=time(23), hora_fin_sugerida=time(0),
        ahorro_estimado_eur=Decimal("120.50"), impacto_confort=1, prioridad=1, estado=estado,
    )


def ventana(electro=1, posicion=1):
    return SimpleNamespace(
        id_electro=electro, nombre_electro="Calentador", hora_actual=time(19), hora_inicio=time(23),
        hora_fin=time(0), fecha_calculo=HOY, ahorro_cop=Decimal("15.30"), ahorro_mensual_cop=Decimal("466.20"),
        ahorro_pct=Decimal("31.5"), posicion=posicion, dias_semana=[1, 2], kwh_estimado=Decimal("1.0"),
    )


# Valle 23–03 (500), punta 18–21 (1000), resto 700. Confort: lunes 21:00–22:00.
PRECIOS = [500.0 if h == 23 or h < 4 else 1000.0 if 18 <= h < 22 else 700.0 for h in range(24)]
BLOQUES = [{"tipo": "NO_INTERRUPCION", "dias": [1], "horaInicio": "21:00", "horaFin": "22:00"}]


def perfil(*usos):
    """usos: (día 1–7, hora, horas) con 1 kWh por hora."""
    p = [[0.0] * 24 for _ in range(7)]
    for dia, hora, horas in usos:
        for i in range(horas):
            p[dia - 1][hora + i] = 1.0
    return p


ELECTROS = [
    {"id": 1, "activo": True, "perfilSemanal": perfil((1, 19, 1), (2, 19, 1), (1, 8, 1))},
    {"id": 2, "activo": True, "perfilSemanal": perfil((1, 19, 2))},
]


class Repo:
    """Lo mínimo de OptimizationRepo, en memoria."""

    def __init__(self, *recos, ventanas=()):
        self.recos = {r.id_recomendacion: r for r in recos}
        self.decisiones = {}
        self.ventanas = list(ventanas)
        self.borradas = []

    def get_recomendacion(self, id_recomendacion):
        return self.recos.get(id_recomendacion)

    def registrar_decision(self, r, estado, decision, **campos):
        r.estado = estado
        d = SimpleNamespace(
            id_decision=100 + r.id_recomendacion, id_recomendacion=r.id_recomendacion, decision=decision,
            fecha_decision=datetime(2026, 12, 14, 15), hora_ajustada=campos.get("hora_ajustada"),
            motivo_rechazo=campos.get("motivo_rechazo"), valor_ajustado_ahorro=campos.get("valor_ajustado_ahorro"),
            feedback_usuario=None, calificacion=None, alternativas_descartadas=None,
            restricciones_aplicadas=campos.get("restricciones_aplicadas"), modelo_usado=campos.get("modelo_usado"),
        )
        self.decisiones[r.id_recomendacion] = d
        return d

    def listar_decisiones(self, alcance):
        return [d for i, d in self.decisiones.items() if alcance.incluye(self.recos[i])]

    def get_ventana(self, r):
        return ventana(r.id_electro)

    def decisiones_del_periodo(self, alcance, desde, hasta):
        return [
            (d, self.recos[i], ventana(self.recos[i].id_electro))
            for i, d in self.decisiones.items()
            if alcance.incluye(self.recos[i])
        ]

    def listar_recomendaciones_vivienda(self, id_vivienda, fecha, estado=None):
        return [
            (r, ventana(r.id_electro), self.decisiones.get(r.id_recomendacion))
            for r in self.recos.values()
            if r.id_vivienda == id_vivienda and (estado is None or r.estado == estado)
        ]

    # Generación
    def electros_decididos(self, id_vivienda, fecha):
        return {r.id_electro for r in self.recos.values() if r.id_vivienda == id_vivienda and r.estado != "pendiente"}

    def listar_ventanas_vivienda(self, id_vivienda, fecha):
        return self.ventanas

    def delete_recomendaciones_pendientes(self, id_vivienda, fecha):
        self.borradas.append(id_vivienda)

    def save(self, entity):
        return entity


class Registro:
    """Hace de MongoRepo y de EventPublisher."""

    def __init__(self):
        self.logs, self.eventos = [], []

    async def log_decision_detalle(self, payload):
        self.logs.append(payload)

    async def publish(self, routing_key, payload):
        self.eventos.append((routing_key, payload))


def vivienda_api(req):
    """vivienda-api, electrodomesticos-api y tariff-service. El usuario «abc» tiene solo la vivienda 14."""
    ruta = req.url.path
    if ruta.startswith("/api/v1/tariff/ubicacion/tarifa"):
        return httpx.Response(200, json={"precios": [{"hora": h + 1, "precio": p} for h, p in enumerate(PRECIOS)]})
    vivienda = {"id": 14, "idZona": 1, "codMercado": "MER", "estrato": 3}
    if ruta.startswith("/api/v1/internal/"):
        if ruta == "/api/v1/internal/viviendas":
            return httpx.Response(200, json=[{"vivienda": vivienda, "bloques": BLOQUES}])
        return httpx.Response(200, json={"electrodomesticos": ELECTROS})
    if req.headers.get("authorization") != "Bearer abc":
        return httpx.Response(401)
    if ruta.endswith("/confort"):
        return httpx.Response(200, json={"bloques": BLOQUES})
    if ruta.endswith("/estimacion"):
        return httpx.Response(200, json={"electrodomesticos": ELECTROS})
    return httpx.Response(200, json=[vivienda])


@pytest.fixture
def entorno():
    repo, registro = Repo(reco(1), reco(2, electro=2), reco(3, id_vivienda=20, contrato=("C-9", "OTRA"))), Registro()
    app.dependency_overrides[deps.get_http_client] = lambda: httpx.AsyncClient(
        transport=httpx.MockTransport(vivienda_api))
    app.dependency_overrides[deps.get_decisiones_service] = lambda: DecisionesService(repo, registro, registro)
    app.dependency_overrides[deps.get_recomendaciones_service] = lambda: RecomendacionesService(repo)
    app.dependency_overrides[deps.get_simulacion_service] = lambda http=Depends(deps.get_http_client): (
        SimulacionService(repo, UserClient(http), TariffClient(http)))
    app.dependency_overrides[deps.get_ahorro_service] = lambda: AhorroService(repo)
    yield TestClient(app), repo, registro
    app.dependency_overrides.clear()


def test_lista_las_recomendaciones_de_la_vivienda_con_su_id(entorno):
    c, *_ = entorno
    r = c.get(f"{BASE}/14/recomendaciones", headers=AUTH)
    assert r.status_code == 200
    primera = r.json()[0]
    assert [x["id_recomendacion"] for x in r.json()] == [1, 2]
    assert primera["nombre_electro"] == "Calentador" and primera["hora_actual"] == "19:00"
    assert primera["ahorro_mensual_cop"] == 466.2 and primera["decision"] is None
    assert primera["inicio"] == "2026-12-14T23:00:00-05:00"


def test_sin_token_401_y_vivienda_ajena_404(entorno):
    c, *_ = entorno
    assert c.get(f"{BASE}/14/recomendaciones").status_code == 401
    assert c.get(f"{BASE}/14/recomendaciones", headers={"Authorization": "Bearer otro"}).status_code == 401
    assert c.get(f"{BASE}/20/recomendaciones", headers=AUTH).status_code == 404
    assert c.post(f"{BASE}/20/recomendaciones/3/aceptar", headers=AUTH).status_code == 404


def test_aceptar_guarda_la_decision_y_publica_con_la_vivienda_y_el_contrato(entorno):
    c, repo, registro = entorno
    r = c.post(f"{BASE}/14/recomendaciones/1/aceptar", headers=AUTH)
    assert r.status_code == 200 and r.json()["decision"] == "aceptar"
    assert repo.recos[1].estado == "aplicada"
    assert registro.eventos == [("recomendacion.aceptada", {
        "no_contrato": "C-1", "cod_retail": "ENERTOTAL", "id_vivienda": 14, "id_recomendacion": 1})]
    assert registro.logs[0]["id_vivienda"] == 14 and registro.logs[0]["no_contrato"] == "C-1"


def test_no_se_decide_sobre_una_recomendacion_de_otra_vivienda(entorno):
    c, repo, _ = entorno
    r = c.post(f"{BASE}/14/recomendaciones/3/aceptar", headers=AUTH)
    assert r.status_code == 404 and repo.recos[3].estado == "pendiente"


def test_rechazar_con_motivo_y_ajustar_con_hora(entorno):
    c, repo, _ = entorno
    r = c.post(f"{BASE}/14/recomendaciones/1/rechazar", params={"motivo": "Estoy fuera"}, headers=AUTH)
    assert r.status_code == 200 and repo.recos[1].estado == "descartada"
    assert repo.decisiones[1].motivo_rechazo == "Estoy fuera"
    assert c.post(f"{BASE}/14/recomendaciones/2/ajustar", params={"hora": "25:00"}, headers=AUTH).status_code == 422
    r = c.post(f"{BASE}/14/recomendaciones/2/ajustar", params={"hora": "22:30"}, headers=AUTH)
    assert r.status_code == 200 and repo.decisiones[2].hora_ajustada == time(22, 30)


def test_lote_informa_cada_recomendacion(entorno):
    c, *_ = entorno
    r = c.post(f"{BASE}/14/recomendaciones/lote/aceptar", json=[1, 3, 999], headers=AUTH)
    assert r.status_code == 200
    assert [(x["id_recomendacion"], x["success"]) for x in r.json()] == [(1, True), (3, False), (999, False)]
    assert c.post(f"{BASE}/14/recomendaciones/lote/aceptar", json=[], headers=AUTH).status_code == 422


def test_historial_y_simulacion_de_la_vivienda(entorno):
    c, *_ = entorno
    c.post(f"{BASE}/14/recomendaciones/2/ajustar", params={"hora": "22:00"}, headers=AUTH)
    hist = c.get(f"{BASE}/14/decisiones", headers=AUTH).json()
    assert [(d["id_recomendacion"], d["decision"], d["hora_ajustada"]) for d in hist] == [(2, "ajustar", "22:00")]
    assert hist[0]["valor_ajustado_ahorro"] == 800  # 19–21 en punta (2000) → 22–24 (700 + 500)
    lista = c.get(f"{BASE}/14/recomendaciones", params={"estado": "aplicada"}, headers=AUTH).json()
    assert [x["id_recomendacion"] for x in lista] == [2] and lista[0]["decision"]["hora_ajustada"] == "22:00"


def test_historial_lleva_lo_que_se_propuso_al_usuario(entorno):
    """HAR-41: aparato, hora habitual, sugerida y ahorro de cada decisión, para aprender sus preferencias."""
    c, *_ = entorno
    c.post(f"{BASE}/14/recomendaciones/1/rechazar", params={"motivo": "No estoy en casa"}, headers=AUTH)
    d = c.get(f"{BASE}/14/decisiones", headers=AUTH).json()[0]
    assert d["decision"] == "rechazar" and d["motivo_rechazo"] == "No estoy en casa"
    assert d["id_electro"] == 1 and d["nombre_electro"] == "Calentador"
    assert (d["hora_actual"], d["hora_sugerida"]) == ("19:00", "23:00")
    assert d["fecha_propuesta"] == "2026-12-14" and d["ahorro_estimado_cop"] == 120.5


def test_periodos_criticos_de_la_vivienda(entorno):
    """HAR-30: con PRECIOS la punta 18–22 (1000) es el 20 % más caro del día."""
    c, *_ = entorno
    r = c.get(f"{BASE}/14/periodos-criticos", headers=AUTH)
    assert r.status_code == 200
    body = r.json()
    assert body["disponible"] is True and body["tarifa"]["precioMax"] == 1000
    assert [(p["horaInicio"], p["horaFin"], p["horas"]) for p in body["periodos"]] == [("18:00", "22:00", 4)]
    assert body["periodos"][0]["precioPromedio"] == 1000 and body["periodos"][0]["sobrePromedioPct"] > 0
    assert len(body["precios"]) == 24


def test_periodos_criticos_piden_token_y_vivienda_propia(entorno):
    c, *_ = entorno
    assert c.get(f"{BASE}/14/periodos-criticos").status_code == 401
    assert c.get(f"{BASE}/99/periodos-criticos", headers=AUTH).status_code == 404


def test_cors_permite_post_desde_el_frontend(entorno):
    c, *_ = entorno
    r = c.options(f"{BASE}/14/recomendaciones/1/aceptar", headers={
        "Origin": settings.CORS_ORIGINS.split(",")[0].strip(),
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type",
    })
    assert r.status_code == 200 and "POST" in r.headers["access-control-allow-methods"]


def test_las_rutas_por_contrato_siguen_funcionando_con_token_de_servicio(entorno, monkeypatch):
    c, repo, _ = entorno
    monkeypatch.setattr(settings, "HW_SERVICE_TOKEN", "secreto")
    r = c.post("/api/v1/optimization/recomendaciones/C-1/ENERTOTAL/1/aceptar", headers={"X-Service-Token": "secreto"})
    assert r.status_code == 200 and repo.recos[1].estado == "aplicada"
    r = c.post("/api/v1/optimization/recomendaciones/C-1/ENERTOTAL/3/aceptar", headers={"X-Service-Token": "secreto"})
    assert r.status_code == 404


async def test_se_generan_recomendaciones_aunque_la_vivienda_no_tenga_contrato():
    repo = Repo(reco(1, id_vivienda=7, electro=1, estado="aplicada"), ventanas=[ventana(1), ventana(2, posicion=2)])
    nuevas = await RecomendacionesService(repo).generar({"id": 7})
    assert [(r.id_electro, r.no_contrato, r.id_vivienda) for r in nuevas] == [(2, None, 7)]  # el 1 ya se decidió
    assert repo.borradas == [7]


def test_alcance():
    r = reco(1)
    assert Alcance.vivienda(14).incluye(r) and not Alcance.vivienda(15).incluye(r)
    assert Alcance.contrato("C-1", "ENERTOTAL").incluye(r) and not Alcance.contrato("C-1", "OTRA").incluye(r)


def test_simulacion_calcula_el_costo_real_a_la_hora_elegida(entorno):
    c, *_ = entorno
    sim = c.get(f"{BASE}/14/recomendaciones/1/simulacion", params={"hora": "04:00"}, headers=AUTH).json()
    assert sim["calculada"] is True and sim["valida"] is True and sim["restricciones_aplicadas"] == []
    assert sim["dias"] == [1, 2] and sim["hora_actual"] == "19:00" and sim["hora_sugerida"] == "23:00"
    assert (sim["costo_actual_cop"], sim["costo_sugerido_cop"], sim["costo_simulado_cop"]) == (1000, 500, 700)
    assert sim["ahorro_uso_cop"] == 300 and sim["diferencia_vs_sugerida_cop"] == 200
    assert sim["ahorro_mensual_cop"] == round(300 * 2 * 30.4375 / 7, 2)
    assert sim["kwh_uso"] == 1 and sim["duracion_horas"] == 1


def test_simulacion_detecta_confort_y_otro_uso(entorno):
    c, *_ = entorno
    sim = c.get(f"{BASE}/14/recomendaciones/1/simulacion", params={"hora": "21:00"}, headers=AUTH).json()
    assert sim["valida"] is False and sim["dias_en_confort"] == [1]
    assert sim["restricciones_aplicadas"] == ["CONFORT", "SIN_AHORRO"]
    sim = c.get(f"{BASE}/14/recomendaciones/1/simulacion", params={"hora": "08:00"}, headers=AUTH).json()
    assert sim["valida"] is False and sim["dias_con_otro_uso"] == [1]  # el lunes ya se usa a las 8
    assert "SOLAPA_USO" in sim["restricciones_aplicadas"]
    assert c.get(f"{BASE}/14/recomendaciones/1/simulacion", params={"hora": "7:00"}, headers=AUTH).status_code == 422
    assert c.get(f"{BASE}/14/recomendaciones/3/simulacion", params={"hora": "04:00"}, headers=AUTH).status_code == 404


def test_ajustar_rechaza_horas_en_confort_y_guarda_el_ahorro_real(entorno):
    c, repo, _ = entorno
    r = c.post(f"{BASE}/14/recomendaciones/1/ajustar", params={"hora": "21:00"}, headers=AUTH)
    assert r.status_code == 422 and "confort (lunes)" in r.json()["detail"]
    assert repo.recos[1].estado == "pendiente"
    r = c.post(f"{BASE}/14/recomendaciones/1/ajustar", params={"hora": "04:00"}, headers=AUTH)
    assert r.status_code == 200
    d = repo.decisiones[1]
    assert d.valor_ajustado_ahorro == Decimal("300.0") and d.restricciones_aplicadas == []


def test_ahorro_acumulado_suma_aceptadas_y_ajustadas(entorno):
    c, *_ = entorno
    c.post(f"{BASE}/14/recomendaciones/1/aceptar", headers=AUTH)
    c.post(f"{BASE}/14/recomendaciones/2/ajustar", params={"hora": "22:00"}, headers=AUTH)
    a = c.get(f"{BASE}/14/ahorro", headers=AUTH).json()
    assert a["ahorro_total_cop"] == 920.5  # 120.50 de la recomendación + 800 simulados del ajuste
    assert a["usos_optimizados"] == 2 and a["kwh_desplazados"] == 2.0
    assert a["decisiones"] == {"aceptadas": 1, "ajustadas": 1, "rechazadas": 0}
    assert a["por_mes"] == [{"mes": "2026-12", "ahorro_cop": 920.5, "usos": 2}]
    assert [e["id_electro"] for e in a["por_electro"]] == [2, 1]
    assert c.get(f"{BASE}/20/ahorro", headers=AUTH).status_code == 404


def test_ahorro_y_simulacion_por_contrato_con_token_de_servicio(entorno, monkeypatch):
    c, *_ = entorno
    monkeypatch.setattr(settings, "HW_SERVICE_TOKEN", "secreto")
    h = {"X-Service-Token": "secreto"}
    sim = c.get("/api/v1/optimization/recomendaciones/C-1/ENERTOTAL/1/simulacion", params={"hora": "04:00"},
                headers=h).json()
    assert sim["calculada"] is True and sim["ahorro_uso_cop"] == 300
    c.post("/api/v1/optimization/recomendaciones/C-1/ENERTOTAL/1/rechazar", headers=h)
    a = c.get("/api/v1/optimization/decisiones/C-1/ENERTOTAL/ahorro", headers=h).json()
    assert a["ahorro_total_cop"] == 0 and a["decisiones"]["rechazadas"] == 1


async def test_sin_ventana_la_simulacion_no_inventa_cifras():
    repo = Repo(reco(1))
    repo.get_ventana = lambda r: None
    sim = await SimulacionService(repo, None, None).simular(Alcance.vivienda(14), 1, "04:00")
    assert sim["calculada"] is False and sim["valida"] is True and sim["restricciones_aplicadas"] == ["SIN_USO"]
