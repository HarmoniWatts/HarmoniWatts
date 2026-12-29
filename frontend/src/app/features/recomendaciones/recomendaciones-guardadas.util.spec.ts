import { describe, expect, it } from 'vitest';
import type { RecomendacionGuardada } from './recomendaciones-guardadas.util';
import {
  accion,
  conDecision,
  detalleError,
  etiquetaEstado,
  HORAS_DIA,
  hoyColombia,
  mensajeLote,
  motivoRechazo,
  ordenar,
  restricciones,
  resumenAhorro,
  seleccionPendiente,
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

describe('ahorro acumulado (HAR-18)', () => {
  const base = {
    desde: null, hasta: '2026-12-27', ahorro_total_cop: 0, kwh_desplazados: 0, usos_optimizados: 0,
    decisiones: { aceptadas: 0, ajustadas: 0, rechazadas: 0 }, por_mes: [], por_electro: [],
  };

  it('invita a aceptar cuando aún no hay ahorro', () => {
    expect(resumenAhorro(base)).toBe('Acepta una recomendación para empezar a ahorrar');
  });

  it('resume los usos optimizados y los ajustados', () => {
    expect(resumenAhorro({ ...base, usos_optimizados: 1, decisiones: { aceptadas: 1, ajustadas: 0, rechazadas: 2 } }))
      .toBe('1 uso optimizado');
    expect(resumenAhorro({ ...base, usos_optimizados: 3, decisiones: { aceptadas: 2, ajustadas: 1, rechazadas: 0 } }))
      .toBe('3 usos optimizados · 1 con otra hora');
  });
});

describe('aceptar en lote (HAR-37)', () => {
  it('solo envía las pendientes seleccionadas, en el orden de la lista', () => {
    const l = [reco(3), reco(1, { estado: 'aplicada' }), reco(2)];
    expect(seleccionPendiente(l, new Set([2, 1, 3]))).toEqual([3, 2]);
    expect(seleccionPendiente(l, new Set())).toEqual([]);
  });

  it('no envía más de 50', () => {
    const l = Array.from({ length: 60 }, (_, i) => reco(i + 1));
    expect(seleccionPendiente(l, new Set(l.map((r) => r.id_recomendacion)))).toHaveLength(50);
  });

  it('resume el resultado del lote', () => {
    expect(mensajeLote([{ id_recomendacion: 1, success: true }, { id_recomendacion: 2, success: true }]))
      .toBe('2 recomendaciones aceptadas de una vez.');
    expect(mensajeLote([{ id_recomendacion: 1, success: true }, { id_recomendacion: 2, success: false }]))
      .toBe('1 recomendación aceptada; 1 no se pudieron aceptar.');
  });
});

describe('recomendaciones accionables (HAR-34)', () => {
  it('dice qué encender, cuándo, cuánto tiempo y cuánto se ahorra', () => {
    const a = accion(reco(1, { nombre_electro: 'Lavadora', hora_inicio_sugerida: '23:00', hora_fin_sugerida: '01:00' }), '2026-12-27');
    expect(a.titulo).toBe('Lavadora: programa su uso para hoy a las 23:00');
    expect(a.detalle).toBe('Funciona 2 horas, hasta las 01:00, en lugar de tu hora habitual (19:00)');
    expect(a.porque).toMatch(/^Ahorras \$\s?121 en este uso · \$\s?466 al mes si lo haces siempre así$/);
  });

  it('nombra el día cuando no es hoy', () => {
    const r = reco(1, { inicio: '2026-12-28T06:00:00-05:00', hora_inicio_sugerida: '06:00', hora_fin_sugerida: '07:00' });
    expect(accion(r, '2026-12-27').titulo).toBe('Lavadora: programa su uso para mañana a las 06:00');
    expect(accion(r, '2026-12-27').detalle).toContain('1 hora');
    expect(accion({ ...r, inicio: '2026-12-31T06:00:00-05:00' }, '2026-12-27').titulo).toContain('el jueves');
  });

  it('calcula hoy en la zona de Colombia', () => {
    expect(hoyColombia(new Date('2026-12-28T03:00:00Z'))).toBe('2026-12-27');
  });
});
