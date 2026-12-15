"""La tarifa estimada se usa solo cuando el mes no está publicado, y siempre va marcada."""

from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.models.postgres.periodo_tarifario import PeriodoTarifario
from app.repositories.postgres.tarifa_repository import TarifaRepository
from app.services.active.ubicacion_service import UbicacionTarifaService

PUBLICADA = SimpleNamespace(id_periodo_tarifario=1, mes=11, estado='PUBLICADA', numero_version=1,
                            fecha_publicacion=date(2026, 11, 1))
ESTIMADA = SimpleNamespace(id_periodo_tarifario=2, mes=12, estado='BORRADOR', numero_version=1,
                           fecha_publicacion=None)


def servicio(publicado=None, estimado=None, periodos=()):
    repo = MagicMock()
    repo.get_periodo_vigente.return_value = publicado
    repo.get_periodo_estimado.side_effect = lambda _id, f: estimado if estimado and f.month == estimado.mes else None
    repo.get_componentes_by_periodo.return_value = []
    db = MagicMock()
    db.query.return_value.filter.return_value.all.return_value = list(periodos)
    s = UbicacionTarifaService(db=db, repo=repo, selector=MagicMock())
    s._get_ciudad = lambda *a: {'cod_mercado': 'CALI'}
    s._seleccionar_tarifa = lambda *a: ({}, SimpleNamespace(id_tarifa=4, codigo_tarifa='CALI_N1_1_B_ENERTOTAL'))
    s._precios_24 = lambda _id: ([{'hora': 1, 'precio': 842.7}, {'hora': 19, 'precio': 861.2}], {'valor': 852.92})
    return s


def test_ubicacion_usa_la_publicada_si_existe():
    r = servicio(PUBLICADA, ESTIMADA).obtener_tarifa(2, 'CALI', 3, date(2026, 12, 13))
    assert r['periodo'] is PUBLICADA
    assert r['es_estimado'] is False


def test_ubicacion_usa_la_estimada_si_no_hay_publicada():
    r = servicio(None, ESTIMADA).obtener_tarifa(2, 'CALI', 3, date(2026, 12, 13))
    assert r['periodo'] is ESTIMADA
    assert r['es_estimado'] is True


def test_ubicacion_sin_ninguna_tarifa():
    assert servicio().obtener_tarifa(2, 'CALI', 3, date(2026, 12, 13)) is None


def test_calendario_distingue_publicado_estimado_y_vacio():
    cal = servicio(None, ESTIMADA, [PUBLICADA, ESTIMADA]).obtener_calendario(2, 'CALI', 3, 2026)
    meses = {m['mes']: m for m in cal['meses']}
    assert (meses[11]['publicado'], meses[11]['estimado']) == (True, False)
    assert (meses[12]['publicado'], meses[12]['estimado']) == (False, True)
    assert meses[12]['precio_min'] == 842.7
    assert meses[10] == {'mes': 10, 'publicado': False, 'versiones': 0}


@pytest.mark.parametrize('maxima, esperada', [(None, 1), (1, 2), (4, 5)])
def test_siguiente_version_cuenta_todas_las_versiones(maxima, esperada):
    db = MagicMock()
    db.query.return_value.filter_by.return_value.scalar.return_value = maxima
    assert TarifaRepository(db)._siguiente_version(4, 2026, 12) == esperada


def test_la_oficial_reemplaza_a_la_estimada_con_la_version_siguiente():
    """Antes la oficial entraba como v1 y chocaba con la v1 de la estimada."""
    estimada = PeriodoTarifario(estado='BORRADOR', numero_version=1)
    repo = TarifaRepository(MagicMock())
    repo.get_by_codigo = lambda _c: SimpleNamespace(id_tarifa=4, codigo_tarifa='CALI_N1_1_B_ENERTOTAL')
    repo._resolver_id_configuracion = lambda *a: None
    repo.get_periodo = lambda *a, **k: None
    repo._get_periodo_estimado = lambda *a: estimada
    repo._siguiente_version = lambda *a: 2
    creados = []
    repo.crear_periodo = lambda d: creados.append(d) or SimpleNamespace(id_periodo_tarifario=9, anio=2026, mes=12)

    r = repo.upsert_tarifa_completa({
        'tarifa': {'codigo_tarifa': 'CALI_N1_1_B_ENERTOTAL', 'cod_comercializadora': 'ENERTOTAL',
                   'cod_mercado': 'CALI', 'cod_nivel': 'N1_1'},
        'periodo': {'anio': 2026, 'mes': 12, 'fecha_inicio': date(2026, 12, 1), 'estado': 'PUBLICADA'},
    })

    assert estimada.estado == 'SUPERADA'
    assert creados[0]['numero_version'] == 2
    assert r['version'] == 2
