import { etiquetaDias } from '../confort/confort.util';
import { DIAS_LARGOS } from '../electrodomesticos/gestion/estimacion.util';

/** El mismo cambio de hora en uno o varios días (1 = lunes … 7 = domingo). */
export interface VentanaSemanal {
  dias: number[];
  horaActual: string;
  horaInicio: string;
  horaFin: string;
  duracionHoras: number;
  ahorroUsoCop: number;
}

export interface Oportunidad {
  posicion: number;
  idElectro: number;
  nombre: string;
  tipoCodigo: string | null;
  ahorroMensualCop: number;
  ahorroPct: number;
  costoMensualCop: number;
  proxima: {
    /** ISO con zona horaria de Colombia. */
    inicio: string;
    horaActual: string;
    horaInicio: string;
    horaFin: string;
    duracionHoras: number;
    ahorroCop: number;
  };
  ventanas: VentanaSemanal[];
}

export type MotivoDescarte = 'NO_OPTIMIZABLE' | 'SIN_HORARIO' | 'USO_CONTINUO' | 'CONFORT' | 'MEJOR_HORA' | 'PREFERENCIA';

export interface RankingOportunidades {
  idVivienda: number;
  generadoEn: string;
  disponible: boolean;
  motivo: 'SIN_UBICACION' | 'SIN_TARIFA' | null;
  /**
   * mes 'YYYY-MM'; vigente = false si es el último publicado y no el actual;
   * estimada = true si el mes aún no está publicado y los precios son una estimación.
   */
  tarifa: { mes: string; vigente: boolean; estimada?: boolean; precioMin: number; precioMax: number } | null;
  prediccionUsada: boolean;
  horariosConfort: number;
  ahorroMensualCop: number;
  oportunidades: Oportunidad[];
  descartados: { idElectro: number; nombre: string; motivo: MotivoDescarte }[];
}

export const MOTIVO_LABEL: Record<MotivoDescarte, string> = {
  MEJOR_HORA: 'Ya lo usas a la mejor hora',
  CONFORT: 'Las horas más baratas se cruzan con tus horarios de confort',
  PREFERENCIA: 'Con tu preferencia de confort, moverlo no compensa',
  SIN_HORARIO: 'Falta registrar su horario de uso',
  NO_OPTIMIZABLE: 'De uso fijo: no está marcado como optimizable',
  USO_CONTINUO: 'Funciona todo el día',
};

const MESES = [
  'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
  'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
];

/** '2026-10' → 'octubre de 2026' */
export function etiquetaMes(mes: string): string {
  const [anio, m] = mes.split('-');
  return `${MESES[Number(m) - 1]} de ${anio}`;
}

/** Día de la próxima ventana respecto al cálculo: 'Hoy', 'Mañana' o 'El jueves'. */
export function etiquetaCuando(inicio: string, generadoEn: string): string {
  const dia = (iso: string) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`);
  const dif = Math.round((dia(inicio) - dia(generadoEn)) / 86_400_000);
  if (dif === 0) return 'Hoy';
  if (dif === 1) return 'Mañana';
  return `El ${DIAS_LARGOS[(new Date(dia(inicio)).getUTCDay() + 6) % 7]!.toLowerCase()}`;
}

export function etiquetaVentana(v: VentanaSemanal): string {
  return `${etiquetaDias(v.dias)}: de ${v.horaInicio} a ${v.horaFin}, en vez de las ${v.horaActual}`;
}

export function cop(valor: number): string {
  return new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP', maximumFractionDigits: 0 }).format(valor);
}
