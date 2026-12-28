/** Recomendaciones guardadas del día de una vivienda (optimization-service, HAR-35). */
import { cop, etiquetaCuando } from './oportunidades.util';

export type EstadoRecomendacion = 'pendiente' | 'aplicada' | 'descartada';
export type TipoDecision = 'aceptar' | 'rechazar' | 'ajustar';

export interface DecisionRecomendacion {
  decision: TipoDecision;
  fecha_decision: string | null;
  hora_ajustada: string | null;
  motivo_rechazo: string | null;
}

export interface RecomendacionGuardada {
  id_recomendacion: number;
  id_vivienda: number;
  id_electro: number;
  fecha_propuesta: string;
  /** ISO con la zona horaria de Colombia. */
  inicio: string;
  hora_inicio_sugerida: string;
  hora_fin_sugerida: string;
  /** Ahorro de un uso a la hora sugerida, en COP (el nombre viene del esquema heredado). */
  ahorro_estimado_eur: number;
  impacto_confort: number | null;
  prioridad: number | null;
  estado: EstadoRecomendacion;
  nombre_electro: string | null;
  hora_actual: string | null;
  ahorro_mensual_cop: number | null;
  ahorro_pct: number | null;
  decision: DecisionRecomendacion | null;
}

/** Fecha de hoy en Colombia, 'YYYY-MM-DD'. */
export function hoyColombia(ahora: Date = new Date()): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Bogota' }).format(ahora);
}

/** Qué hacer, cuándo y por qué, en frases cortas (HAR-34). */
export interface AccionRecomendada {
  /** 'Lavadora: programa su uso para hoy a las 23:00' */
  titulo: string;
  /** 'Funciona 1 hora, hasta las 00:00, en lugar de tu hora habitual (19:00)' */
  detalle: string;
  /** 'Ahorras $120 en este uso · $466 al mes si lo haces siempre así' */
  porque: string;
}

function horas(desde: string, hasta: string): number {
  const m = (h: string) => Number(h.slice(0, 2)) * 60 + Number(h.slice(3, 5));
  return Math.round((((m(hasta) - m(desde)) % 1440) + 1440) % 1440 / 60) || 24;
}

export function accion(r: RecomendacionGuardada, hoy: string = hoyColombia()): AccionRecomendada {
  const nombre = (r.nombre_electro ?? 'Electrodoméstico').trim();
  const cuando = etiquetaCuando(r.inicio, `${hoy}T00:00:00`);
  const dia = cuando === 'Hoy' || cuando === 'Mañana' ? cuando.toLowerCase() : cuando.replace(/^El /, 'el ');
  const dur = horas(r.hora_inicio_sugerida, r.hora_fin_sugerida);
  const detalle =
    `Funciona ${dur === 1 ? '1 hora' : `${dur} horas`}, hasta las ${r.hora_fin_sugerida}` +
    (r.hora_actual ? `, en lugar de tu hora habitual (${r.hora_actual})` : '');
  const partes = [`Ahorras ${cop(r.ahorro_estimado_eur)} en este uso`];
  if (r.ahorro_mensual_cop) partes.push(`${cop(r.ahorro_mensual_cop)} al mes si lo haces siempre así`);
  return { titulo: `${nombre}: programa su uso para ${dia} a las ${r.hora_inicio_sugerida}`, detalle, porque: partes.join(' · ') };
}

/** Motivos frecuentes de rechazo; el usuario también puede escribir el suyo. */
export const MOTIVOS_RECHAZO = [
  'No estoy en casa a esa hora',
  'Esa hora me genera ruido o molestias',
  'Prefiero mantener mi horario habitual',
] as const;

export const ESTADO_LABEL: Record<EstadoRecomendacion, string> = {
  pendiente: 'Pendiente',
  aplicada: 'Aceptada',
  descartada: 'Rechazada',
};

/** Etiqueta del estado teniendo en cuenta si se aceptó a otra hora. */
export function etiquetaEstado(r: RecomendacionGuardada): string {
  if (r.decision?.decision === 'ajustar' && r.decision.hora_ajustada) {
    return `Aceptada a las ${r.decision.hora_ajustada}`;
  }
  return ESTADO_LABEL[r.estado];
}

/** Pendientes primero (por prioridad), luego las ya decididas. */
export function ordenar(lista: RecomendacionGuardada[]): RecomendacionGuardada[] {
  const peso = (r: RecomendacionGuardada) => (r.estado === 'pendiente' ? 0 : 1);
  return [...lista].sort(
    (a, b) => peso(a) - peso(b) || (a.prioridad ?? 99) - (b.prioridad ?? 99) || a.id_recomendacion - b.id_recomendacion,
  );
}

/** Reemplaza una recomendación tras decidirla, sin volver a pedir la lista. */
export function conDecision(
  lista: RecomendacionGuardada[],
  id: number,
  estado: EstadoRecomendacion,
  decision: DecisionRecomendacion,
): RecomendacionGuardada[] {
  return lista.map((r) => (r.id_recomendacion === id ? { ...r, estado, decision } : r));
}

/** Motivo final del rechazo: el escrito por el usuario o el elegido de la lista; vacío = sin motivo. */
export function motivoRechazo(elegido: string, otro: string): string | null {
  const texto = (elegido === 'otro' ? otro : elegido).trim();
  return texto ? texto.slice(0, 255) : null;
}

/** Resultado de POST …/lote/aceptar: uno por recomendación (HAR-37). */
export interface ResultadoLote {
  id_recomendacion: number;
  success: boolean;
  id_decision?: number;
  error?: string;
}

/** Ids pendientes seleccionados, en el orden de la lista (máx. 50, como el backend). */
export function seleccionPendiente(lista: RecomendacionGuardada[], seleccion: ReadonlySet<number>): number[] {
  return lista
    .filter((r) => r.estado === 'pendiente' && seleccion.has(r.id_recomendacion))
    .map((r) => r.id_recomendacion)
    .slice(0, 50);
}

/** Texto del resultado del lote para el usuario. */
export function mensajeLote(resultados: ResultadoLote[]): string {
  const ok = resultados.filter((r) => r.success).length;
  const fallidas = resultados.length - ok;
  const aceptadas = `${ok} ${ok === 1 ? 'recomendación aceptada' : 'recomendaciones aceptadas'}`;
  return fallidas ? `${aceptadas}; ${fallidas} no se pudieron aceptar.` : `${aceptadas} de una vez.`;
}

/** GET …/ahorro: ahorro acumulado por las recomendaciones aceptadas o ajustadas (HAR-18). */
export interface AhorroAcumulado {
  desde: string | null;
  hasta: string;
  ahorro_total_cop: number;
  kwh_desplazados: number;
  usos_optimizados: number;
  decisiones: { aceptadas: number; ajustadas: number; rechazadas: number };
  por_mes: { mes: string; ahorro_cop: number; usos: number }[];
  por_electro: { id_electro: number; nombre_electro: string | null; ahorro_cop: number; usos: number }[];
}

/** '3 usos optimizados · 2 aceptadas, 1 con otra hora' */
export function resumenAhorro(a: AhorroAcumulado): string {
  const n = a.usos_optimizados;
  if (n === 0) return 'Acepta una recomendación para empezar a ahorrar';
  const partes = [`${n} ${n === 1 ? 'uso optimizado' : 'usos optimizados'}`];
  if (a.decisiones.ajustadas) {
    partes.push(`${a.decisiones.ajustadas} con otra hora`);
  }
  return partes.join(' · ');
}

/** Resultado de GET …/simulacion?hora=HH:MM (HAR-36). */
export interface SimulacionAjuste {
  id_recomendacion: number;
  hora: string;
  hora_sugerida: string;
  hora_actual: string | null;
  /** false si falta la tarifa o el uso habitual: la hora se acepta sin recalcular el ahorro. */
  calculada: boolean;
  /** false si la hora cae en un horario de confort o pisa otro uso del aparato. */
  valida: boolean;
  restricciones_aplicadas: string[];
  dias?: number[];
  dias_en_confort?: number[];
  dias_con_otro_uso?: number[];
  costo_actual_cop?: number;
  costo_sugerido_cop?: number;
  costo_simulado_cop?: number;
  ahorro_uso_cop?: number;
  ahorro_mensual_cop?: number;
  diferencia_vs_sugerida_cop?: number;
}

/** Horas en punto del día: '00:00' … '23:00'. */
export const HORAS_DIA = Array.from({ length: 24 }, (_, h) => `${String(h).padStart(2, '0')}:00`);

export const RESTRICCION_LABEL: Record<string, string> = {
  CONFORT: 'Cae en uno de tus horarios de confort',
  SOLAPA_USO: 'Se cruza con otro uso del mismo electrodoméstico',
  SIN_AHORRO: 'A esa hora no ahorras frente a tu horario habitual',
  SIN_UBICACION: 'Falta la ubicación de la vivienda para calcular la tarifa',
  SIN_TARIFA: 'No hay tarifa publicada para calcular el ahorro',
  SIN_USO: 'No se encontró el uso habitual para comparar',
};

/** Frases para el usuario de las restricciones de la simulación. */
export function restricciones(sim: SimulacionAjuste): string[] {
  return sim.restricciones_aplicadas.map((r) => RESTRICCION_LABEL[r] ?? r);
}

/** Mensaje de error del backend ({detail}) o uno por defecto. */
export function detalleError(err: unknown, porDefecto: string): string {
  const detail = (err as { error?: { detail?: unknown } } | null)?.error?.detail;
  return typeof detail === 'string' && detail.trim() ? detail : porDefecto;
}
