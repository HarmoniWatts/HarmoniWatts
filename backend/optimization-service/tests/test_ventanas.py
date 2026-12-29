"""Motor de ventanas: qué hora se elige y por qué se descarta un electrodoméstico."""
from datetime import datetime

from app.domain import ventanas as m

# Valle 23–03, punta 18–21, resto media
PRECIOS = [500.0 if h == 23 or h < 4 else 1000.0 if 18 <= h < 22 else 700.0 for h in range(24)]
TODOS = [1, 2, 3, 4, 5, 6, 7]


def perfil(*usos, kwh=1.0):
    """usos: (día 0–6, hora de inicio, duración)."""
    p = [[0.0] * 24 for _ in range(7)]
    for dia, hora, horas in usos:
        for i in range(horas):
            t = (dia * 24 + hora + i) % 168
            p[t // 24][t % 24] = kwh
    return p


def bloque(inicio, fin, dias=TODOS):
    return {"tipo": "NO_INTERRUPCION", "dias": dias, "horaInicio": inicio, "horaFin": fin}


def test_mueve_de_punta_a_valle_en_el_mismo_dia():
    r = m.calcular(perfil((2, 19, 1)), PRECIOS, set())
    [v] = r.ventanas
    assert (v.sugerida // 24, v.sugerida % 24) == (2, 23)  # entre las horas valle, la más cercana a las 19
    assert v.ahorro == 500
    assert round(r.ahorro_mes, 2) == round(500 * 30.4375 / 7, 2)


def test_el_ciclo_completo_respeta_el_confort_aunque_cruce_la_medianoche():
    bloqueadas = m.horas_bloqueadas([bloque("22:00", "06:00")])
    [v] = m.calcular(perfil((0, 19, 2)), PRECIOS, bloqueadas).ventanas
    assert v.sugerida % 24 == 16  # 2 h en media antes de la punta: las de valle están bloqueadas
    assert not {v.sugerida, v.sugerida + 1} & bloqueadas


def test_bloque_de_domingo_cubre_la_madrugada_del_lunes_y_las_horas_parciales():
    bloqueadas = m.horas_bloqueadas([bloque("22:30", "01:15", [7])])
    assert bloqueadas == {166, 167, 0, 1}
    assert len(m.horas_bloqueadas([bloque("00:00", "00:00", [6])])) == 24


def test_sin_horas_libres_el_motivo_es_el_confort():
    libre_solo_la_habitual = m.horas_bloqueadas([bloque("20:00", "19:00")])
    assert m.calcular(perfil((0, 19, 1)), PRECIOS, libre_solo_la_habitual).motivo == m.CONFORT


def test_sin_ahorro_posible_ya_esta_en_la_mejor_hora():
    assert m.calcular(perfil((0, 23, 1)), PRECIOS, set()).motivo == m.MEJOR_HORA
    assert m.calcular(perfil((0, 19, 1)), [800.0] * 24, set()).motivo == m.MEJOR_HORA


def test_uso_continuo_y_sin_horario():
    assert m.calcular(perfil((0, 0, 168)), PRECIOS, set()).motivo == m.USO_CONTINUO
    assert m.calcular(perfil(), PRECIOS, set()).motivo == m.SIN_HORARIO


def test_la_prediccion_desempata_pero_no_encarece():
    demanda = [1.0] * 24
    demanda[2] = 0.1
    demanda[18] = 0.0  # hora punta con poca demanda: más cara, no se elige
    [v] = m.calcular(perfil((0, 19, 1)), PRECIOS, set(), demanda).ventanas
    assert v.sugerida == 2


def test_dos_usos_el_mismo_dia_no_se_enciman():
    r = m.calcular(perfil((0, 18, 1), (0, 20, 1)), PRECIOS, set())
    assert len({v.sugerida for v in r.ventanas}) == 2


def test_proxima_ventana_y_agrupacion_por_dias():
    ventanas = m.calcular(perfil(*[(d, 19, 1) for d in range(5)]), PRECIOS, set()).ventanas
    [g] = m.agrupar(ventanas)
    assert (g["dias"], g["horaActual"], g["horaInicio"], g["horaFin"]) == ([1, 2, 3, 4, 5], "19:00", "23:00", "00:00")
    # viernes 23:30: la de hoy ya empezó, la siguiente es el lunes
    _, inicio = m.proxima(ventanas, datetime(2026, 12, 18, 23, 30))
    assert inicio == datetime(2026, 12, 21, 23)


def test_simular_cuesta_cada_dia_con_ese_uso_y_marca_confort_y_solapes():
    # Lunes y miércoles a las 19 (1 h); el lunes también a las 21
    p = perfil((0, 19, 1), (2, 19, 1), (0, 21, 1))
    s = m.simular(p, PRECIOS, m.horas_bloqueadas([bloque("02:00", "03:00", [3])]), 19, 23, 2, [1, 2, 3])
    assert s.dias == [1, 3]  # el martes no hay uso a las 19
    assert (s.costo_actual, s.costo_sugerido, s.costo_nuevo) == (1000, 500, 500)
    assert s.dias_confort == [3] and s.dias_solapa == []
    assert round(s.ahorro_mes, 2) == round(500 * 2 * 30.4375 / 7, 2)
    assert m.simular(p, PRECIOS, set(), 19, 23, 21, [1]).dias_solapa == [1]


def test_simular_sin_ese_uso_devuelve_none():
    assert m.simular(perfil((0, 19, 1)), PRECIOS, set(), 8, 23, 2, [1]) is None


def test_periodos_criticos_con_tarifa_por_franjas_solo_marcan_la_punta():
    """HAR-30: valle 500, media 700, punta 1000 (18–22): solo la punta es crítica."""
    from app.services.periodos_service import PeriodosService

    precios = [500.0 if h == 23 or h < 4 else 1000.0 if 18 <= h < 22 else 700.0 for h in range(24)]
    assert PeriodosService().detectar(precios) == [{"hora_inicio": 18, "hora_fin": 22, "precio_promedio": 1000.0}]


def test_periodos_criticos_agrupa_franjas_separadas_y_omite_tarifa_plana():
    from app.services.periodos_service import PeriodosService

    precios = [100.0] * 24
    precios[7] = precios[8] = precios[19] = precios[20] = precios[21] = 900.0
    assert [(p["hora_inicio"], p["hora_fin"]) for p in PeriodosService().detectar(precios)] == [(7, 9), (19, 22)]
    assert PeriodosService().detectar([300.0] * 24) == []


# ---------------------------------------------------------------------------
# HAR-40: balance ahorro/confort
# ---------------------------------------------------------------------------
def test_balance_interpola_entre_confort_y_ahorro():
    assert (m.Balance.de(1).desplazamiento_max, m.Balance.de(1).aprovechamiento_min_pct) == (2, 50.0)
    assert (m.Balance.de(100).desplazamiento_max, m.Balance.de(100).aprovechamiento_min_pct) == (23, 0.0)
    por_defecto = m.Balance.de(None)
    assert por_defecto.valor == 50 and por_defecto.desplazamiento_max == 12 and por_defecto.aprovechamiento_min_pct == 25.3
    assert m.Balance.de(0).valor == 1 and m.Balance.de(500).valor == 100


def test_con_maximo_confort_el_uso_se_mueve_poco():
    """Lunes 19:00 en punta: con máximo ahorro va al valle (23:00); con máximo confort, a las 17:00 (±2 h)."""
    [ahorro] = m.calcular(perfil((0, 19, 1)), PRECIOS, set(), balance=m.Balance.de(100)).ventanas
    [confort] = m.calcular(perfil((0, 19, 1)), PRECIOS, set(), balance=m.Balance.de(1)).ventanas
    assert ahorro.sugerida % 24 == 23 and ahorro.ahorro == 500
    assert confort.sugerida % 24 == 17 and confort.ahorro == 300
    assert abs(confort.sugerida - confort.actual) <= 2


def test_con_maximo_confort_un_ahorro_pequeno_no_se_propone():
    """Cerca solo hay 100 de los 600 posibles (17 %): con confort (≥ 50 %) no se mueve y el motivo es la preferencia."""
    precios = [1000.0] * 24
    precios[20] = 900.0
    precios[3] = 400.0  # la hora más barata del día está lejos
    r = m.calcular(perfil((0, 19, 1)), precios, set(), balance=m.Balance.de(1))
    assert r.ventanas == [] and r.motivo == m.PREFERENCIA
    [v] = m.calcular(perfil((0, 19, 1)), precios, set(), balance=m.Balance.de(100)).ventanas
    assert v.sugerida % 24 == 3


def test_tarifa_casi_plana_tambien_tiene_recomendaciones_con_el_balance_por_defecto():
    """Tarifa real de Cali: 843–861 COP/kWh. Pasar de punta a valle aprovecha casi toda la diferencia del día."""
    precios = [843.0] * 24
    for h in range(18, 22):
        precios[h] = 861.0
    [v] = m.calcular(perfil((0, 19, 1)), precios, set(), balance=m.Balance.de(None)).ventanas
    assert v.ahorro == 18


def test_sin_balance_se_comporta_como_antes():
    r = m.calcular(perfil((0, 19, 1)), PRECIOS, set())
    assert r.ventanas[0].sugerida % 24 == 23
