import { describe, expect, it } from 'vitest';
import type { PeriodoCritico } from './periodos.util';
import { barras, enFranja, franjaActual, horaColombia, textoFranja, textoSobrecosto } from './periodos.util';

const punta: PeriodoCritico = { horaInicio: '18:00', horaFin: '22:00', horas: 4, precioPromedio: 1000, sobrePromedioPct: 41.2 };
const noche: PeriodoCritico = { horaInicio: '23:00', horaFin: '01:00', horas: 2, precioPromedio: 900, sobrePromedioPct: 20 };

describe('períodos críticos (HAR-30)', () => {
  it('sabe si una hora cae en la franja, también cruzando la medianoche', () => {
    expect(enFranja(punta, 18)).toBe(true);
    expect(enFranja(punta, 21)).toBe(true);
    expect(enFranja(punta, 22)).toBe(false);
    expect(enFranja(noche, 0)).toBe(true);
    expect(enFranja(noche, 1)).toBe(false);
    expect(franjaActual([punta, noche], 19)).toBe(punta);
    expect(franjaActual([punta], 10)).toBeNull();
  });

  it('marca las barras críticas', () => {
    const precios = Array.from({ length: 24 }, (_, h) => (h >= 18 && h < 22 ? 1000 : 500));
    const b = barras(precios, [punta]);
    expect(b.filter((x) => x.critica).map((x) => x.hora)).toEqual([18, 19, 20, 21]);
    expect(b[18]!.pct).toBe(100);
    expect(b[0]!.pct).toBe(15);
    expect(barras(Array(24).fill(700), [])[0]!.pct).toBe(60);
  });

  it('describe la franja', () => {
    expect(textoFranja(punta)).toBe('De 18:00 a 22:00 (4 horas)');
    expect(textoSobrecosto(punta)).toBe('41 % más cara que el promedio del día');
  });

  it('usa la hora de Colombia', () => {
    expect(horaColombia(new Date('2026-12-28T00:30:00Z'))).toBe(19);
  });
});
