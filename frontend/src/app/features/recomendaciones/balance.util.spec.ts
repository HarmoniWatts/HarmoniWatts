import { describe, expect, it } from 'vitest';
import { efectoBalance, etiquetaBalance, textoBalance } from './balance.util';

describe('balance ahorro/confort (HAR-40)', () => {
  it('replica la fórmula del backend', () => {
    expect(efectoBalance(1)).toEqual({ valor: 1, desplazamientoMaxHoras: 2, aprovechamientoMinimoPct: 50 });
    expect(efectoBalance(50)).toEqual({ valor: 50, desplazamientoMaxHoras: 12, aprovechamientoMinimoPct: 25.3 });
    expect(efectoBalance(100)).toEqual({ valor: 100, desplazamientoMaxHoras: 23, aprovechamientoMinimoPct: 0 });
    expect(efectoBalance(0).valor).toBe(1);
  });

  it('nombra la posición del deslizador', () => {
    expect(etiquetaBalance(1)).toBe('Máximo confort');
    expect(etiquetaBalance(50)).toBe('Equilibrado');
    expect(etiquetaBalance(100)).toBe('Máximo ahorro');
  });

  it('explica el efecto en las recomendaciones', () => {
    expect(textoBalance(efectoBalance(1))).toBe(
      'Te propondremos mover tus electrodomésticos hasta 2 horas antes o después de tu hora habitual, solo si el cambio aprovecha al menos el 50 % de la diferencia de precio del día.',
    );
    expect(textoBalance(efectoBalance(100))).toBe('Te propondremos mover tus electrodomésticos a cualquier hora del día, con cualquier ahorro.');
    expect(textoBalance(efectoBalance(50))).toContain('25 %');
  });
});
