import { DIAS_CORTOS } from '../electrodomesticos/gestion/estimacion.util';

export type TipoBloque = 'NO_INTERRUPCION' | 'FUERA_CASA';

/** Mismo horario repetido en uno o varios días (1 = lunes … 7 = domingo). */
export interface BloqueConfort {
  tipo: TipoBloque;
  dias: number[];
  /** 'HH:mm' */
  horaInicio: string;
  /** 'HH:mm'; menor que horaInicio = termina al día siguiente; 00:00 a 00:00 = todo el día. */
  horaFin: string;
}

export const LABORABLES = [1, 2, 3, 4, 5];
export const FIN_DE_SEMANA = [6, 7];
export const TODOS_LOS_DIAS = [...LABORABLES, ...FIN_DE_SEMANA];

export const TIPO_LABEL: Record<TipoBloque, string> = {
  NO_INTERRUPCION: 'No interrupción',
  FUERA_CASA: 'Fuera de casa',
};

const DIA = 24 * 60;
const SEMANA = 7 * DIA;
const mod = (a: number, n: number) => ((a % n) + n) % n;
const minutos = (hhmm: string) => Number(hhmm.slice(0, 2)) * 60 + Number(hhmm.slice(3, 5));

export function mismosDias(a: number[], b: number[]): boolean {
  return a.length === b.length && a.every((d) => b.includes(d));
}

export function esTodoElDia(b: Pick<BloqueConfort, 'horaInicio' | 'horaFin'>): boolean {
  return b.horaInicio === '00:00' && b.horaFin === '00:00';
}

export function etiquetaDias(dias: number[]): string {
  if (mismosDias(dias, TODOS_LOS_DIAS)) return 'Todos los días';
  if (mismosDias(dias, LABORABLES)) return 'Lunes a viernes';
  if (mismosDias(dias, FIN_DE_SEMANA)) return 'Sábado y domingo';
  return [...dias].sort((a, b) => a - b).map((d) => DIAS_CORTOS[d - 1]).join(', ');
}

export function etiquetaHoras(b: Pick<BloqueConfort, 'horaInicio' | 'horaFin'>): string {
  if (esTodoElDia(b)) return 'Todo el día';
  return `${b.horaInicio} a ${b.horaFin}${b.horaFin < b.horaInicio ? ' del día siguiente' : ''}`;
}

/** ¿Coinciden en algún momento de la semana? (misma regla que vivienda-api) */
export function seCruzan(a: BloqueConfort, b: BloqueConfort): boolean {
  const dur = (x: BloqueConfort) => mod(minutos(x.horaFin) - minutos(x.horaInicio), DIA) || DIA;
  const ini = (x: BloqueConfort, d: number) => (d - 1) * DIA + minutos(x.horaInicio);
  return a.dias.some((da) =>
    b.dias.some(
      (db) => mod(ini(b, db) - ini(a, da), SEMANA) < dur(a) || mod(ini(a, da) - ini(b, db), SEMANA) < dur(b),
    ),
  );
}

/** Motivo por el que el bloque no se puede guardar junto a los demás, o null si es válido. */
export function errorBloque(nuevo: BloqueConfort, otros: BloqueConfort[]): string | null {
  if (!nuevo.dias.length) return 'Elige al menos un día.';
  if (!nuevo.horaInicio || !nuevo.horaFin) return 'Indica la hora de inicio y la de fin.';
  if (nuevo.horaInicio === nuevo.horaFin && !esTodoElDia(nuevo)) {
    return 'La hora de inicio y la de fin no pueden ser iguales.';
  }
  const cruce = otros.find((o) => seCruzan(nuevo, o));
  return cruce
    ? `Se cruza con «${TIPO_LABEL[cruce.tipo]}», ${etiquetaDias(cruce.dias).toLowerCase()}, ${etiquetaHoras(cruce).toLowerCase()}. Cambia los días o las horas.`
    : null;
}
