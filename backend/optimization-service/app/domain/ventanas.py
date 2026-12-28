"""Motor de ventanas de oportunidad (HAR-29). Funciones puras, sin red ni base de datos.

La semana es circular: hora 0 = lunes 00:00 … hora 167 = domingo 23:00.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta

HORAS_SEMANA = 168
MIN_SEMANA = HORAS_SEMANA * 60
DIAS_POR_MES = 30.4375  # igual que electrodomesticos-api
AHORRO_MINIMO_MES = 1.0  # COP; por debajo no es una oportunidad

# Por qué un electrodoméstico no tiene oportunidad
NO_OPTIMIZABLE = "NO_OPTIMIZABLE"
SIN_HORARIO = "SIN_HORARIO"
USO_CONTINUO = "USO_CONTINUO"
CONFORT = "CONFORT"
MEJOR_HORA = "MEJOR_HORA"
PREFERENCIA = "PREFERENCIA"  # el balance ahorro/confort del usuario no deja moverlo (HAR-40)

# Balance ahorro/confort (preferenciaconfort.balance_ahorro_confort): 1 = máximo confort, 100 = máximo ahorro
BALANCE_MIN, BALANCE_MAX, BALANCE_DEFECTO = 1, 100, 50
DESPLAZAMIENTO_MIN_H = 2  # con máximo confort, el uso se mueve como mucho 2 h
APROVECHAMIENTO_MIN_PCT_CONFORT = 50.0  # y solo si aprovecha al menos la mitad de la diferencia de precio del día


@dataclass(frozen=True)
class Balance:
    """Cuánto se puede alejar un uso de su hora habitual y cuánto debe ahorrar para proponerlo (HAR-40).

    El ahorro mínimo es relativo a la diferencia entre la hora más cara y la más barata del día, no
    al costo del uso: en tarifas reales esa diferencia puede ser de pocos pesos (p. ej. ~2 % en Cali)
    y un mínimo en % del costo dejaba sin recomendaciones a casi cualquier balance.
    """

    valor: int
    desplazamiento_max: int  # horas, 2–23
    aprovechamiento_min_pct: float  # % de (precio máx − precio mín) × kWh del uso, 0–50

    @classmethod
    def de(cls, valor: int | None) -> "Balance":
        """Interpola entre máximo confort (1: ±2 h y ≥ 50 %) y máximo ahorro (100: todo el día, cualquier ahorro)."""
        v = BALANCE_DEFECTO if valor is None else max(BALANCE_MIN, min(BALANCE_MAX, int(valor)))
        t = (v - BALANCE_MIN) / (BALANCE_MAX - BALANCE_MIN)
        return cls(
            valor=v,
            desplazamiento_max=round(DESPLAZAMIENTO_MIN_H + t * (23 - DESPLAZAMIENTO_MIN_H)),
            aprovechamiento_min_pct=round((1 - t) * APROVECHAMIENTO_MIN_PCT_CONFORT, 1),
        )

    def permite(self, inicio: int, actual: int, ahorro: float, ahorro_posible: float) -> bool:
        """ahorro_posible: kWh del uso × (precio máximo − precio mínimo del día)."""
        if abs(inicio - actual) > self.desplazamiento_max:
            return False
        return ahorro > 1e-6 and ahorro >= ahorro_posible * self.aprovechamiento_min_pct / 100 - 1e-9

    def to_dict(self) -> dict:
        return {
            "valor": self.valor,
            "desplazamientoMaxHoras": self.desplazamiento_max,
            "aprovechamientoMinimoPct": self.aprovechamiento_min_pct,
        }


@dataclass
class Ventana:
    """Un uso semanal (p. ej. «lunes 19:00, 2 h») y la hora a la que conviene moverlo."""

    actual: int
    sugerida: int
    duracion: int
    kwh: float
    costo_actual: float
    costo_sugerido: float

    @property
    def ahorro(self) -> float:
        return self.costo_actual - self.costo_sugerido


@dataclass
class Resultado:
    ventanas: list[Ventana] = field(default_factory=list)
    motivo: str | None = None
    costo_semana: float = 0.0

    @property
    def ahorro_mes(self) -> float:
        return sum(v.ahorro for v in self.ventanas) * DIAS_POR_MES / 7

    @property
    def costo_mes(self) -> float:
        return self.costo_semana * DIAS_POR_MES / 7


def _minutos(hhmm: str) -> int:
    return int(hhmm[:2]) * 60 + int(hhmm[3:5])


def horas_bloqueadas(bloques: list[dict]) -> set[int]:
    """Horas de la semana tocadas por algún bloque de confort (HAR-4), aunque sea en parte."""
    out: set[int] = set()
    for b in bloques or []:
        ini = _minutos(b["horaInicio"])
        dur = (_minutos(b["horaFin"]) - ini) % 1440 or 1440  # fin <= inicio: cruza la medianoche
        for dia in b["dias"]:
            desde = (dia - 1) * 1440 + ini
            out.update((m % MIN_SEMANA) // 60 for m in range(desde // 60 * 60, desde + dur, 60))
    return out


def sesiones(semana: list[float]) -> list[tuple[int, list[float]]]:
    """Usos seguidos de la semana: [(hora de inicio, kWh de cada hora)]."""
    if all(k > 0 for k in semana):
        return [(0, list(semana))]
    out = []
    for h in range(HORAS_SEMANA):
        if semana[h] > 0 and semana[h - 1] <= 0:
            usos, t = [], h
            while semana[t % HORAS_SEMANA] > 0:
                usos.append(semana[t % HORAS_SEMANA])
                t += 1
            out.append((h, usos))
    return out


def _horas(inicio: int, duracion: int) -> set[int]:
    return {(inicio + i) % HORAS_SEMANA for i in range(duracion)}


def _costo(inicio: int, kwh: list[float], precios: list[float]) -> float:
    return sum(k * precios[(inicio + i) % 24] for i, k in enumerate(kwh))


def calcular(
    perfil: list[list[float]],
    precios: list[float],
    bloqueadas: set[int],
    demanda: list[float] | None = None,
    balance: Balance | None = None,
) -> Resultado:
    """Mejor hora de cada uso de un electrodoméstico desplazable.

    perfil: kWh por [día 0–6][hora 0–23]. precios: COP/kWh de las 24 horas.
    demanda: consumo previsto del hogar por hora del día; desempata entre horas de igual costo.
    Cada uso empieza en su mismo día y el ciclo completo queda fuera de los bloques de confort.
    balance: preferencia ahorro/confort del usuario (HAR-40); None = sin límite (máximo ahorro).
    """
    semana = [k for dia in perfil for k in dia]
    usos = sesiones(semana)
    costo_semana = sum(k * precios[h % 24] for h, k in enumerate(semana))
    if not usos:
        return Resultado(motivo=SIN_HORARIO)
    if any(len(k) >= 24 for _, k in usos):
        return Resultado(motivo=USO_CONTINUO, costo_semana=costo_semana)

    demanda = demanda or [0.0] * 24
    diferencia_dia = max(precios) - min(precios)
    ocupadas = {h for h, k in enumerate(semana) if k > 0}
    ventanas, frenado_por_confort, frenado_por_balance = [], False, False
    for actual, kwh in usos:
        n = len(kwh)
        costo_actual = _costo(actual, kwh, precios)
        ocupadas -= _horas(actual, n)
        dia = actual // 24 * 24
        mejor = None
        for inicio in range(dia, dia + 24):
            horas = _horas(inicio, n)
            if horas & ocupadas:
                continue
            costo = _costo(inicio, kwh, precios)
            if horas & bloqueadas:
                frenado_por_confort |= costo < costo_actual - 1e-6
                continue
            if balance is not None and not balance.permite(
                inicio, actual, costo_actual - costo, sum(kwh) * diferencia_dia
            ):
                frenado_por_balance |= costo < costo_actual - 1e-6
                continue
            # 1) menor costo, 2) menor demanda prevista del hogar, 3) lo más cerca de la hora habitual
            clave = (round(costo, 6), round(sum(demanda[h % 24] for h in horas), 6), abs(inicio - actual))
            if mejor is None or clave < mejor[0]:
                mejor = (clave, inicio, costo)
        if mejor and mejor[2] < costo_actual - 1e-6:
            ventanas.append(Ventana(actual, mejor[1], n, sum(kwh), costo_actual, mejor[2]))
            ocupadas |= _horas(mejor[1], n)
        else:
            ocupadas |= _horas(actual, n)

    res = Resultado(ventanas, costo_semana=costo_semana)
    if res.ahorro_mes < AHORRO_MINIMO_MES:
        res.ventanas = []
        res.motivo = CONFORT if frenado_por_confort else PREFERENCIA if frenado_por_balance else MEJOR_HORA
    return res


@dataclass
class Simulacion:
    """Un uso habitual movido a la hora que elige el usuario (HAR-36). Costos promedio por uso."""

    dias: list[int]  # 1 = lunes … 7 = domingo: días con ese uso a esa hora habitual
    duracion: int
    kwh: float
    costo_actual: float
    costo_sugerido: float
    costo_nuevo: float
    dias_confort: list[int]
    dias_solapa: list[int]

    @property
    def ahorro_uso(self) -> float:
        return self.costo_actual - self.costo_nuevo

    @property
    def ahorro_mes(self) -> float:
        return self.ahorro_uso * len(self.dias) * DIAS_POR_MES / 7


def simular(
    perfil: list[list[float]],
    precios: list[float],
    bloqueadas: set[int],
    actual: int,
    sugerida: int,
    nueva: int,
    dias: list[int],
) -> Simulacion | None:
    """Cuesta el uso que empieza a la hora `actual` (0–23) en cada día de `dias` si empezara a `nueva`.

    Mismas reglas que calcular(): el uso empieza el mismo día, el ciclo completo cuenta para el
    confort y no puede pisar otro uso del mismo aparato. None si ese uso ya no está en el perfil.
    """
    semana = [k for dia in perfil for k in dia]
    usos = {inicio: kwh for inicio, kwh in sesiones(semana) if len(kwh) < 24}
    ocupadas = {h for h, k in enumerate(semana) if k > 0}
    encontrados, actuales, sugeridos, nuevos, confort, solapa = [], [], [], [], [], []
    for d in sorted(set(dias)):
        base = (d - 1) * 24
        kwh = usos.get(base + actual)
        if not kwh:
            continue
        n = len(kwh)
        horas = _horas(base + nueva, n)
        if horas & bloqueadas:
            confort.append(d)
        if horas & (ocupadas - _horas(base + actual, n)):
            solapa.append(d)
        encontrados.append((d, kwh))
        actuales.append(_costo(base + actual, kwh, precios))
        sugeridos.append(_costo(base + sugerida, kwh, precios))
        nuevos.append(_costo(base + nueva, kwh, precios))
    if not encontrados:
        return None
    usos_n = len(encontrados)
    return Simulacion(
        dias=[d for d, _ in encontrados],
        duracion=max(len(k) for _, k in encontrados),
        kwh=sum(sum(k) for _, k in encontrados) / usos_n,
        costo_actual=sum(actuales) / usos_n,
        costo_sugerido=sum(sugeridos) / usos_n,
        costo_nuevo=sum(nuevos) / usos_n,
        dias_confort=confort,
        dias_solapa=solapa,
    )


def proxima(ventanas: list[Ventana], ahora: datetime) -> tuple[Ventana, datetime]:
    """La primera ventana que empieza a partir de ahora."""
    lunes = (ahora - timedelta(days=ahora.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)

    def inicio(v: Ventana) -> datetime:
        t = lunes + timedelta(hours=v.sugerida)
        return t if t >= ahora else t + timedelta(days=7)

    v = min(ventanas, key=inicio)
    return v, inicio(v)


def agrupar(ventanas: list[Ventana]) -> list[dict]:
    """Une los días que comparten el mismo cambio de hora."""
    grupos: dict[tuple, list[Ventana]] = {}
    for v in ventanas:
        grupos.setdefault((v.actual % 24, v.sugerida % 24, v.duracion), []).append(v)
    return [
        {
            "dias": sorted({v.actual // 24 + 1 for v in vs}),
            "horaActual": hh(actual),
            "horaInicio": hh(sugerida),
            "horaFin": hh(sugerida + dur),
            "duracionHoras": dur,
            "ahorroUsoCop": round(sum(v.ahorro for v in vs) / len(vs), 2),
        }
        for (actual, sugerida, dur), vs in sorted(grupos.items(), key=lambda g: (-len(g[1]), g[1][0].actual))
    ]


def hh(hora: int) -> str:
    return f"{hora % 24:02d}:00"
