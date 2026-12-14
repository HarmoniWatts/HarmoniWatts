import { describe, expect, it } from 'vitest';
import type { BloqueConfort, TipoBloque } from './confort.util';
import { errorBloque, etiquetaDias, etiquetaHoras, FIN_DE_SEMANA, LABORABLES, seCruzan, TODOS_LOS_DIAS } from './confort.util';

const b = (dias: number[], horaInicio: string, horaFin: string, tipo: TipoBloque = 'NO_INTERRUPCION'): BloqueConfort => ({
  tipo,
  dias,
  horaInicio,
  horaFin,
});

describe('preferencias de confort', () => {
  it('detecta cruces el mismo día, tras la medianoche y de domingo a lunes', () => {
    expect(seCruzan(b(LABORABLES, '12:00', '14:00'), b([3], '13:00', '18:00'))).toBe(true);
    expect(seCruzan(b([1], '22:00', '06:00'), b([2], '05:00', '08:00'))).toBe(true);
    expect(seCruzan(b([7], '22:00', '06:00'), b([1], '05:00', '08:00'))).toBe(true);
    expect(seCruzan(b([6], '00:00', '00:00'), b([6], '23:00', '23:30'))).toBe(true);
  });

  it('permite bloques contiguos y en días distintos', () => {
    expect(seCruzan(b(TODOS_LOS_DIAS, '22:00', '06:00'), b(LABORABLES, '06:00', '17:00'))).toBe(false);
    expect(seCruzan(b(LABORABLES, '12:00', '14:00'), b(FIN_DE_SEMANA, '12:00', '14:00'))).toBe(false);
  });

  it('explica por qué un bloque no es válido', () => {
    expect(errorBloque(b([], '08:00', '09:00'), [])).toContain('al menos un día');
    expect(errorBloque(b([1], '08:00', '08:00'), [])).toContain('no pueden ser iguales');
    expect(errorBloque(b([1], '08:00', ''), [])).toContain('Indica la hora');
    expect(errorBloque(b([1], '08:00', '10:00'), [b(LABORABLES, '09:00', '17:00', 'FUERA_CASA')])).toContain(
      'Se cruza con «Fuera de casa», lunes a viernes, 09:00 a 17:00',
    );
    expect(errorBloque(b([6], '00:00', '00:00'), [])).toBeNull();
  });

  it('describe días y horas', () => {
    expect(etiquetaDias(TODOS_LOS_DIAS)).toBe('Todos los días');
    expect(etiquetaDias([3, 1])).toBe('Lun, Mié');
    expect(etiquetaHoras(b([1], '22:00', '06:00'))).toBe('22:00 a 06:00 del día siguiente');
    expect(etiquetaHoras(b([1], '00:00', '00:00'))).toBe('Todo el día');
  });
});
