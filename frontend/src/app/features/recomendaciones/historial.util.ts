import type { TipoDecision } from './recomendaciones-guardadas.util';

/** Una decisión del usuario con lo que se le propuso (GET …/decisiones, HAR-41). */
export interface DecisionHistorial {
  id_decision: number;
  id_recomendacion: number;
  decision: TipoDecision;
  fecha_decision: string | null;
  hora_ajustada: string | null;
  motivo_rechazo: string | null;
  valor_ajustado_ahorro: number | null;
  id_electro?: number;
  nombre_electro?: string | null;
  fecha_propuesta?: string | null;
  hora_actual?: string | null;
  hora_sugerida?: string | null;
  ahorro_estimado_cop?: number;
}

/** Lo que las decisiones dicen de cada electrodoméstico. */
export interface PreferenciaAprendida {
  idElectro: number;
  nombre: string;
  decisiones: number;
  aceptadas: number;
  rechazadas: number;
  /** Hora que más elige cuando cambia la sugerida, si lo ha hecho. */
  horaPreferida: string | null;
  /** Motivo de rechazo más frecuente. */
  motivoFrecuente: string | null;
}

export const DECISION_LABEL: Record<TipoDecision, string> = {
  aceptar: 'Aceptada',
  ajustar: 'Aceptada con otra hora',
  rechazar: 'Rechazada',
};

/** Texto de la decisión: 'Aceptada a las 22:00', 'Rechazada: no estoy en casa'… */
export function textoDecision(d: DecisionHistorial): string {
  if (d.decision === 'ajustar' && d.hora_ajustada) return `Aceptada a las ${d.hora_ajustada}`;
  if (d.decision === 'rechazar' && d.motivo_rechazo) return `Rechazada: ${d.motivo_rechazo}`;
  return DECISION_LABEL[d.decision];
}

/** '27 dic., 15:00' en hora de Colombia. El backend guarda la fecha en UTC sin zona. */
export function fechaDecision(iso: string | null): string {
  if (!iso) return '';
  const conZona = /([zZ]|[+-]\d{2}:?\d{2})$/.test(iso) ? iso : `${iso}Z`;
  const t = new Date(conZona);
  if (Number.isNaN(t.getTime())) return '';
  return new Intl.DateTimeFormat('es-CO', {
    day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'America/Bogota',
  }).format(t);
}

/** Ahorro que sumó la decisión: el simulado si se ajustó, el estimado si se aceptó, 0 si se rechazó. */
export function ahorroDecision(d: DecisionHistorial): number {
  if (d.decision === 'rechazar') return 0;
  if (d.decision === 'ajustar' && d.valor_ajustado_ahorro != null) return d.valor_ajustado_ahorro;
  return d.ahorro_estimado_cop ?? 0;
}

function masFrecuente(valores: string[]): string | null {
  const cuenta = new Map<string, number>();
  for (const v of valores) cuenta.set(v, (cuenta.get(v) ?? 0) + 1);
  let mejor: string | null = null;
  let n = 0;
  for (const [v, c] of cuenta) {
    if (c > n) {
      mejor = v;
      n = c;
    }
  }
  return mejor;
}

/** Resume por electrodoméstico lo que acepta, lo que rechaza y a qué hora prefiere usarlo. */
export function preferencias(historial: DecisionHistorial[]): PreferenciaAprendida[] {
  const grupos = new Map<number, DecisionHistorial[]>();
  for (const d of historial) {
    if (d.id_electro == null) continue;
    grupos.set(d.id_electro, [...(grupos.get(d.id_electro) ?? []), d]);
  }
  return [...grupos.entries()]
    .map(([idElectro, ds]) => ({
      idElectro,
      nombre: ds.find((d) => d.nombre_electro)?.nombre_electro ?? 'Electrodoméstico',
      decisiones: ds.length,
      aceptadas: ds.filter((d) => d.decision !== 'rechazar').length,
      rechazadas: ds.filter((d) => d.decision === 'rechazar').length,
      horaPreferida: masFrecuente(ds.filter((d) => d.decision === 'ajustar' && d.hora_ajustada).map((d) => d.hora_ajustada!)),
      motivoFrecuente: masFrecuente(ds.filter((d) => d.motivo_rechazo).map((d) => d.motivo_rechazo!)),
    }))
    .sort((a, b) => b.decisiones - a.decisiones || a.idElectro - b.idElectro);
}

/** 'Aceptas 3 de 4 · prefieres las 22:00 · suele no servirte: no estoy en casa' */
export function textoPreferencia(p: PreferenciaAprendida): string {
  const partes = [`Aceptas ${p.aceptadas} de ${p.decisiones}`];
  if (p.horaPreferida) partes.push(`prefieres las ${p.horaPreferida}`);
  if (p.motivoFrecuente) partes.push(`cuando rechazas: «${p.motivoFrecuente}»`);
  return partes.join(' · ');
}
