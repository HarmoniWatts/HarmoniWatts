/** Períodos críticos de hoy de la vivienda (GET …/periodos-criticos, HAR-30). */
export interface PeriodoCritico {
  horaInicio: string;
  horaFin: string;
  horas: number;
  precioPromedio: number;
  sobrePromedioPct: number;
}

export interface PeriodosCriticos {
  idVivienda: number;
  fecha: string;
  disponible: boolean;
  motivo: 'SIN_UBICACION' | 'SIN_TARIFA' | null;
  tarifa: {
    mes: string;
    vigente: boolean;
    estimada?: boolean;
    precioMin: number;
    precioMax: number;
    precioPromedio: number;
  } | null;
  precios?: number[];
  periodos: PeriodoCritico[];
}

/** Hora 0–23 de una franja: '18:00' → 18. */
function hora(hhmm: string): number {
  return Number(hhmm.slice(0, 2));
}

/** ¿La hora h (0–23) cae en la franja? Las franjas pueden cruzar la medianoche. */
export function enFranja(p: PeriodoCritico, h: number): boolean {
  const ini = hora(p.horaInicio);
  return ((h - ini + 24) % 24) < p.horas;
}

/** Franja crítica en curso a la hora h, si la hay. */
export function franjaActual(periodos: PeriodoCritico[], h: number): PeriodoCritico | null {
  return periodos.find((p) => enFranja(p, h)) ?? null;
}

/** Hora actual en Colombia (0–23). */
export function horaColombia(ahora: Date = new Date()): number {
  return Number(new Intl.DateTimeFormat('en-GB', { hour: '2-digit', hour12: false, timeZone: 'America/Bogota' }).format(ahora)) % 24;
}

/**
 * Barra de 24 horas: altura entre el precio mínimo (15 %) y el máximo (100 %) del día, y si es crítica.
 * Se escala sobre el rango del día porque en tarifas reales la diferencia puede ser de pocos pesos.
 */
export function barras(precios: number[], periodos: PeriodoCritico[]): { hora: number; pct: number; critica: boolean; precio: number }[] {
  const min = Math.min(...precios);
  const rango = Math.max(...precios) - min;
  return precios.map((precio, h) => ({
    hora: h,
    precio,
    pct: rango > 0 ? Math.round(15 + ((precio - min) / rango) * 85) : 60,
    critica: periodos.some((p) => enFranja(p, h)),
  }));
}

/** 'Evita usar electrodomésticos de 18:00 a 22:00 (4 h)' */
export function textoFranja(p: PeriodoCritico): string {
  return `De ${p.horaInicio} a ${p.horaFin} (${p.horas} ${p.horas === 1 ? 'hora' : 'horas'})`;
}

/** '41 % más cara que el promedio del día' */
export function textoSobrecosto(p: PeriodoCritico): string {
  return `${Math.round(p.sobrePromedioPct)} % más cara que el promedio del día`;
}
