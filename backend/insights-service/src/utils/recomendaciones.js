import { tocaBloque } from './confort.js';

/** Duración supuesta de un ciclo de lavado, en horas. */
const HORAS_LAVADO = 2;
const hh = (h) => `${String(h % 24).padStart(2, '0')}:00`;

/** Tramos de horas seguidas como texto: «entre las 18:00 y las 21:00». */
function tramos(horas) {
  const out = [];
  for (const h of [...horas].sort((a, b) => a - b)) {
    const ult = out.at(-1);
    if (ult && ult[1] === h) ult[1] = h + 1;
    else out.push([h, h + 1]);
  }
  return out.map(([a, b]) => `entre las ${hh(a)} y las ${hh(b)}`).join(' o ');
}

/**
 * Recomendaciones que respetan los horarios de confort (HAR-4).
 *
 * @param horas próximas 24 horas en orden: [{ hora: 0–23, minutoSemana, tipo, precio, iso }]
 * @param ivs   intervalos de confort (ver confort.js)
 */
export function recomendaciones(horas, ivs) {
  const out = [];
  const precios = horas.map((h) => h.precio).filter((p) => p != null);
  const hayDiferencia = precios.length > 0 && Math.max(...precios) > Math.min(...precios);

  // 1) Lavadora: el inicio más barato con todo el ciclo fuera de los bloques y de la punta
  let mejor = null;
  for (let i = 0; hayDiferencia && i + HORAS_LAVADO <= horas.length; i++) {
    const ciclo = horas.slice(i, i + HORAS_LAVADO);
    if (ciclo.some((h) => h.precio == null || h.tipo === 'PICO')) continue;
    if (tocaBloque(ivs, ciclo[0].minutoSemana, HORAS_LAVADO * 60)) continue;
    const costo = ciclo.reduce((a, h) => a + h.precio, 0);
    if (!mejor || costo < mejor.costo - 1e-6) mejor = { costo, inicio: ciclo[0] };
  }
  if (mejor) {
    const { inicio } = mejor;
    out.push({
      id: 'reco-lavado-valle',
      title: `Programa la lavadora a las ${hh(inicio.hora)}`,
      body: ivs.length
        ? 'Es la hora más económica de las próximas 24 horas que respeta tus horarios de confort.'
        : 'Es la hora más económica de las próximas 24 horas.',
      suggestedStart: inicio.iso,
      estimatedSavingsCop: 1200,
      priority: 1,
    });
  }

  // 2) y 3) Evitar la punta: solo en las horas de punta en que el usuario puede actuar
  const punta = horas.filter((h) => h.tipo === 'PICO' && !tocaBloque(ivs, h.minutoSemana, 60)).map((h) => h.hora);
  if (punta.length) {
    out.push(
      {
        id: 'reco-termo-media',
        title: 'Calienta agua fuera de Punta',
        body: `Evita el calentamiento eléctrico ${tramos(punta)}.`,
        estimatedSavingsCop: 800,
        priority: 2,
      },
      {
        id: 'reco-ac-setpoint',
        title: 'Sube 1 °C el setpoint del aire',
        body: `Cada grado reduce notablemente el consumo ${tramos(punta)}.`,
        estimatedSavingsCop: 600,
        priority: 3,
      },
    );
  }
  return out;
}
