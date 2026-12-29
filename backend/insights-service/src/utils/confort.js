/**
 * Preferencias de confort (HAR-4). Funciones puras sobre los bloques de la vivienda:
 * [{ tipo, dias: [1..7] (1 = lunes), horaInicio: 'HH:mm', horaFin: 'HH:mm' }].
 * Si horaFin <= horaInicio el bloque cruza la medianoche (00:00–00:00 = todo el día).
 */

export const TIPO_BLOQUE = { NO_INTERRUPCION: 'NO_INTERRUPCION', FUERA_CASA: 'FUERA_CASA' };

const DIA = 24 * 60;
const SEMANA = 7 * DIA;
const mod = (a, n) => ((a % n) + n) % n;
const minutos = (hhmm) => Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3, 5));

/** Minuto de la semana (0 = lunes 00:00) de un momento local. */
export function minutoSemana(diaIso, hora, minuto = 0) {
  return (diaIso - 1) * DIA + hora * 60 + minuto;
}

/** Cada bloque como { tipo, ini, dur } en minutos de la semana, uno por día. */
export function intervalos(bloques) {
  return (bloques ?? []).flatMap((b) => {
    const dur = mod(minutos(b.horaFin) - minutos(b.horaInicio), DIA) || DIA;
    return b.dias.map((d) => ({ tipo: b.tipo, ini: (d - 1) * DIA + minutos(b.horaInicio), dur }));
  });
}

/** ¿[ini, ini + dur) toca algún bloque? La semana es circular. */
export function tocaBloque(ivs, ini, dur) {
  return ivs.some((iv) => mod(ini - iv.ini, SEMANA) < iv.dur || mod(iv.ini - ini, SEMANA) < dur);
}

/**
 * Bloque vigente en el minuto dado: { tipo, minutosRestantes } o null.
 * Los bloques seguidos del mismo tipo cuentan como uno solo.
 */
export function bloqueActivo(ivs, minuto) {
  const en = (t, tipo) => ivs.find((iv) => (!tipo || iv.tipo === tipo) && mod(t - iv.ini, SEMANA) < iv.dur);
  const actual = en(minuto);
  if (!actual) return null;
  let restantes = 0;
  for (let iv = actual; iv && restantes < SEMANA; iv = en(minuto + restantes, actual.tipo)) {
    restantes += iv.dur - mod(minuto + restantes - iv.ini, SEMANA);
  }
  return { tipo: actual.tipo, minutosRestantes: Math.min(restantes, SEMANA) };
}

/** Deja solo las alertas que corresponde mostrar durante el bloque vigente. */
export function filtrarAlertas(alertas, activo) {
  if (activo?.tipo === TIPO_BLOQUE.NO_INTERRUPCION) return [];
  // Fuera de casa no se puede mover ningún consumo, pero uno alto puede ser algo encendido
  if (activo?.tipo === TIPO_BLOQUE.FUERA_CASA) return alertas.filter((a) => !a.type.startsWith('TARIFF_'));
  return alertas;
}
