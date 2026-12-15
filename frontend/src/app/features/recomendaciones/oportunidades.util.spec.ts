import { describe, expect, it } from 'vitest';
import { etiquetaCuando, etiquetaMes, etiquetaVentana } from './oportunidades.util';

describe('ventanas de oportunidad', () => {
  it('sitúa la próxima ventana respecto al momento del cálculo', () => {
    const lunes = '2026-12-14T22:30:00-05:00';
    expect(etiquetaCuando('2026-12-14T23:00:00-05:00', lunes)).toBe('Hoy');
    expect(etiquetaCuando('2026-12-15T00:00:00-05:00', lunes)).toBe('Mañana');
    expect(etiquetaCuando('2026-12-20T03:00:00-05:00', lunes)).toBe('El domingo');
  });

  it('describe el mes de la tarifa y el cambio de hora', () => {
    expect(etiquetaMes('2026-10')).toBe('octubre de 2026');
    expect(
      etiquetaVentana({
        dias: [1, 2, 3, 4, 5],
        horaActual: '19:00',
        horaInicio: '23:00',
        horaFin: '00:00',
        duracionHoras: 1,
        ahorroUsoCop: 20,
      }),
    ).toBe('Lunes a viernes: de 23:00 a 00:00, en vez de las 19:00');
  });
});
