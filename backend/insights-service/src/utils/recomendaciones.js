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
 * Recomendaciones guardadas en optimization-service (HAR-34): solo las pendientes. El id es el
 * id_recomendacion, así Aplicar / Ignorar quedan registrados (HAR-35, HAR-41).
 */
export function desdeRecomendaciones(recomendaciones) {
  return recomendaciones
    .filter((r) => r.estado === 'pendiente')
    .map((r) => ({
      id: String(r.id_recomendacion),
      title: `${r.nombre_electro ?? 'Electrodoméstico'}: mejor a las ${r.hora_inicio_sugerida}`,
      body: r.hora_actual
        ? `Pagas menos que a las ${r.hora_actual}, tu hora habitual, y respeta tus horarios de confort.`
        : 'Pagas menos que a tu hora habitual y respeta tus horarios de confort.',
      suggestedStart: r.inicio,
      estimatedSavingsCop: r.ahorro_mensual_cop ?? undefined,
      priority: r.prioridad,
    }));
}

/** Ventanas de oportunidad de optimization-service como recomendaciones, ya en orden de ahorro (HAR-29). */
export function desdeOportunidades(oportunidades) {
  return oportunidades.map(({ idElectro, nombre, posicion, ahorroMensualCop, proxima }) => ({
    id: `reco-ventana-${idElectro}`,
    title: `${nombre}: mejor a las ${proxima.horaInicio}`,
    body: `Pagas menos que a las ${proxima.horaActual}, tu hora habitual, y respeta tus horarios de confort.`,
    suggestedStart: proxima.inicio,
    estimatedSavingsCop: ahorroMensualCop,
    priority: posicion,
  }));
}

/**
 * Consejos generales para cuando no hay ventanas calculadas. No llevan ahorro porque sin los
 * electrodomésticos de la vivienda no se puede estimar.
 *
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
        priority: 2,
      },
      {
        id: 'reco-ac-setpoint',
        title: 'Sube 1 °C el setpoint del aire',
        body: `Cada grado reduce notablemente el consumo ${tramos(punta)}.`,
        priority: 3,
      },
    );
  }
  return out;
}
