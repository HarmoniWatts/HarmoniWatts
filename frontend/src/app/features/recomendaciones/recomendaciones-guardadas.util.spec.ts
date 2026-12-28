import { describe, expect, it } from 'vitest';
import type { RecomendacionGuardada } from './recomendaciones-guardadas.util';
import {
  conDecision,
  detalleError,
  etiquetaEstado,
  HORAS_DIA,
  motivoRechazo,
  ordenar,
  restricciones,
} from './recomendaciones-guardadas.util';

function reco(id: number, extra: Partial<RecomendacionGuardada> = {}): RecomendacionGuardada {
  return {
    id_recomendacion: id,
    id_vivienda: 14,
    id_electro: id,
    fecha_propuesta: '2026-12-27',
    inicio: '2026-12-27T23:00:00-05:00',
    hora_inicio_sugerida: '23:00',
    hora_fin_sugerida: '00:00',
    ahorro_estimado_eur: 120.5,
    impacto_confort: 1,
    prioridad: id,
    estado: 'pendiente',
    nombre_electro: 'Lavadora',
    hora_actual: '19:00',
    ahorro_mensual_cop: 466,
    ahorro_pct: 31.5,
    decision: null,
    ...extra,
  };
}

describe('recomendaciones guardadas (HAR-35)', () => {
  it('ordena primero las pendientes y por prioridad', () => {
    const l = ordenar([reco(1, { estado: 'aplicada' }), reco(3), reco(2)]);
    expect(l.map((r) => r.id_recomendacion)).toEqual([2, 3, 1]);
  });

  it('marca la decisión sin tocar las demás', () => {
    const d = { decision: 'rechazar' as const, fecha_decision: null, hora_ajustada: null, motivo_rechazo: 'x' };
    const l = conDecision([reco(1), reco(2)], 2, 'descartada', d);
    expect(l[0]!.estado).toBe('pendiente');
    expect(l[1]!.estado).toBe('descartada');
    expect(l[1]!.decision?.motivo_rechazo).toBe('x');
  });

  it('etiqueta el estado, con la hora si se ajustó', () => {
    expect(etiquetaEstado(reco(1))).toBe('Pendiente');
    expect(etiquetaEstado(reco(1, { estado: 'descartada' }))).toBe('Rechazada');
    expect(
      etiquetaEstado(
        reco(1, {
          estado: 'aplicada',
          decision: { decision: 'ajustar', fecha_decision: null, hora_ajustada: '22:00', motivo_rechazo: null },
        }),
      ),
    ).toBe('Aceptada a las 22:00');
  });

  it('el motivo de rechazo es opcional y se recorta', () => {
    expect(motivoRechazo('', '')).toBeNull();
    expect(motivoRechazo('No estoy en casa a esa hora', '')).toBe('No estoy en casa a esa hora');
    expect(motivoRechazo('otro', '  ruido  ')).toBe('ruido');
    expect(motivoRechazo('otro', '   ')).toBeNull();
    expect(motivoRechazo('otro', 'a'.repeat(300))).toHaveLength(255);
  });
});

describe('ajuste de hora (HAR-36)', () => {
  it('traduce las restricciones de la simulación', () => {
    const sim = {
      id_recomendacion: 1, hora: '21:00', hora_sugerida: '23:00', hora_actual: '19:00',
      calculada: true, valida: false, restricciones_aplicadas: ['CONFORT', 'NUEVA'],
    };
    expect(restricciones(sim)).toEqual(['Cae en uno de tus horarios de confort', 'NUEVA']);
  });

  it('usa el detail del backend o el mensaje por defecto', () => {
    expect(detalleError({ error: { detail: 'No se puede ajustar a las 21:00' } }, 'x')).toBe('No se puede ajustar a las 21:00');
    expect(detalleError({ error: {} }, 'x')).toBe('x');
    expect(detalleError(null, 'x')).toBe('x');
  });

  it('ofrece las 24 horas en punto', () => {
    expect(HORAS_DIA).toHaveLength(24);
    expect(HORAS_DIA[0]).toBe('00:00');
    expect(HORAS_DIA[23]).toBe('23:00');
  });
});
