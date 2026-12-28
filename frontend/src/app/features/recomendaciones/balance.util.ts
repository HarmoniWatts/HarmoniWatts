/** Balance ahorro/confort de la vivienda (HAR-40): 1 = máximo confort … 100 = máximo ahorro. */
export interface Balance {
  valor: number;
  desplazamientoMaxHoras: number;
  /** % mínimo de la diferencia de precio del día (hora más cara − más barata) que debe aprovechar el cambio. */
  aprovechamientoMinimoPct: number;
}

export interface PreferenciaBalance {
  idVivienda: number;
  /** false: el usuario aún no lo eligió y se usa 50. */
  elegido: boolean;
  balance: Balance;
  recalculado?: boolean;
  recomendaciones?: number | null;
}

/** Misma fórmula que optimization-service (app/domain/ventanas.py, Balance.de), para la vista previa. */
export function efectoBalance(valor: number): Balance {
  const v = Math.max(1, Math.min(100, Math.round(valor)));
  const t = (v - 1) / 99;
  return {
    valor: v,
    desplazamientoMaxHoras: Math.round(2 + t * 21),
    aprovechamientoMinimoPct: Math.round((1 - t) * 50 * 10) / 10,
  };
}

/** Nombre de la posición del deslizador. */
export function etiquetaBalance(valor: number): string {
  if (valor <= 20) return 'Máximo confort';
  if (valor <= 40) return 'Más confort';
  if (valor < 60) return 'Equilibrado';
  if (valor < 80) return 'Más ahorro';
  return 'Máximo ahorro';
}

/** Qué cambia en las recomendaciones con ese balance. */
export function textoBalance(b: Balance): string {
  const horas = b.desplazamientoMaxHoras >= 23 ? 'a cualquier hora del día' : `hasta ${b.desplazamientoMaxHoras} horas antes o después de tu hora habitual`;
  const ahorro =
    b.aprovechamientoMinimoPct > 0
      ? `solo si el cambio aprovecha al menos el ${String(Math.round(b.aprovechamientoMinimoPct))} % de la diferencia de precio del día`
      : 'con cualquier ahorro';
  return `Te propondremos mover tus electrodomésticos ${horas}, ${ahorro}.`;
}
