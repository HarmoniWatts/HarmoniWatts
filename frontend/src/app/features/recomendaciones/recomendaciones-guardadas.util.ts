/** Recomendaciones guardadas del día de una vivienda (optimization-service, HAR-35). */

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
