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


def test_puntuacion_segun_el_balance():
    # balance 100: solo cuenta el ahorro; balance 1: casi solo cuánto se mueve el uso
    assert m.puntuacion(1.0, 23, 100) == 1.0
    assert m.puntuacion(0.2, 0, 100) == 0.2
    assert m.puntuacion(1.0, 5, 1) < m.puntuacion(0.2, 1, 1)
    assert m.puntuacion(1.0, 5, 50) > m.puntuacion(0.2, 1, 50)
    assert m.puntuacion(2.0, -3, 500) == 1.0  # valores fuera de rango se acotan


def test_desplazamiento_promedio_de_los_usos():
    r = m.calcular(perfil((0, 19, 1), (1, 21, 1)), PRECIOS, set())
    assert sorted(abs(v.sugerida - v.actual) for v in r.ventanas) == [2, 4]
    assert r.desplazamiento == 3
