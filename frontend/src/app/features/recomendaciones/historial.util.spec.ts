import { describe, expect, it } from 'vitest';
import type { DecisionHistorial } from './historial.util';
import { ahorroDecision, fechaDecision, preferencias, textoDecision, textoPreferencia } from './historial.util';

function d(id: number, extra: Partial<DecisionHistorial>): DecisionHistorial {
  return {
    id_decision: id, id_recomendacion: id, decision: 'aceptar', fecha_decision: '2026-12-27T15:00:00',
    hora_ajustada: null, motivo_rechazo: null, valor_ajustado_ahorro: null, id_electro: 1,
    nombre_electro: 'Lavadora', hora_actual: '19:00', hora_sugerida: '23:00', ahorro_estimado_cop: 100,
    ...extra,
  };
}

describe('historial de decisiones (HAR-41)', () => {
  it('describe cada decisión', () => {
    expect(textoDecision(d(1, {}))).toBe('Aceptada');
    expect(textoDecision(d(1, { decision: 'ajustar', hora_ajustada: '22:00' }))).toBe('Aceptada a las 22:00');
    expect(textoDecision(d(1, { decision: 'rechazar', motivo_rechazo: 'ruido' }))).toBe('Rechazada: ruido');
    expect(textoDecision(d(1, { decision: 'rechazar' }))).toBe('Rechazada');
  });

  it('muestra la fecha UTC del backend en hora de Colombia', () => {
    expect(fechaDecision('2026-12-27T20:00:00')).toMatch(/27.*dic.*15:00/);
    expect(fechaDecision('2026-12-27T20:00:00+00:00')).toMatch(/15:00/);
    expect(fechaDecision(null)).toBe('');
  });

  it('cuenta el ahorro según la decisión', () => {
    expect(ahorroDecision(d(1, {}))).toBe(100);
    expect(ahorroDecision(d(1, { decision: 'ajustar', valor_ajustado_ahorro: 80 }))).toBe(80);
    expect(ahorroDecision(d(1, { decision: 'rechazar' }))).toBe(0);
  });

  it('aprende las preferencias por electrodoméstico', () => {
    const p = preferencias([
      d(1, { decision: 'ajustar', hora_ajustada: '22:00' }),
      d(2, { decision: 'ajustar', hora_ajustada: '22:00' }),
      d(3, { decision: 'ajustar', hora_ajustada: '01:00' }),
      d(4, { decision: 'rechazar', motivo_rechazo: 'ruido' }),
      d(5, { id_electro: 2, nombre_electro: 'Secadora' }),
      d(6, { id_electro: undefined }),
    ]);
    expect(p.map((x) => x.nombre)).toEqual(['Lavadora', 'Secadora']);
    expect(p[0]).toMatchObject({ decisiones: 4, aceptadas: 3, rechazadas: 1, horaPreferida: '22:00', motivoFrecuente: 'ruido' });
    expect(textoPreferencia(p[0]!)).toBe('Aceptas 3 de 4 · prefieres las 22:00 · cuando rechazas: «ruido»');
    expect(textoPreferencia(p[1]!)).toBe('Aceptas 1 de 1');
  });
});
