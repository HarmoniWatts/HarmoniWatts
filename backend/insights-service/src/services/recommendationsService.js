import pkg from 'moment-timezone';
import { defaultTimezone, tariffBands } from '../config/index.js';
import { porHora } from '../utils/alertas.js';
import { intervalos, minutoSemana } from '../utils/confort.js';
import { desdeOportunidades, desdeRecomendaciones, recomendaciones } from '../utils/recomendaciones.js';

const { tz } = pkg;

/** Franjas de referencia con el mismo formato que precios[] de tariff-service. */
const PRECIOS_REFERENCIA = tariffBands.flatMap((b) =>
  Array.from({ length: b.endHour - b.startHour }, (_, i) => ({
    hora: b.startHour + i + 1,
    tipo_hora: b.type === 'PUNTA' ? 'PICO' : b.type,
    precio: b.price,
  })),
);

/** Recomendaciones con la tarifa de la vivienda y sus horarios de confort (HAR-4). */
class RecommendationsService {
  constructor(tariffService, comfortService, optimizationService = null) {
    this.tariffService = tariffService;
    this.comfortService = comfortService;
    this.optimizationService = optimizationService;
  }

  /**
   * @param desde    momento inicial de la ventana de 24 h (moment en la zona horaria)
   * @param enActual si se consulta el momento actual: solo entonces aplican las ventanas calculadas
   */
  async getRecommendations(ubicacion, acceso, desde, enActual = false) {
    if (enActual) {
      // Guardadas (con id para decidir). Si hoy ya hay, se muestran solo las pendientes: las ya
      // decididas no vuelven a aparecer aunque el ranking las siga calculando.
      const guardadas = await this.optimizationService?.getRecomendaciones?.(acceso);
      if (guardadas?.length) return desdeRecomendaciones(guardadas);
    }
    const oportunidades = enActual ? await this.optimizationService?.getOportunidades(acceso) : null;
    if (oportunidades) return desdeOportunidades(oportunidades);

    const [{ bloques }, precios] = await Promise.all([
      this.comfortService.getBloques(acceso),
      ubicacion
        ? this.tariffService.getPreciosVigentes(ubicacion, desde.format('YYYY-MM-DD')).catch((e) => {
            console.error('Recomendaciones: tarifa no disponible:', e.message);
            return null;
          })
        : null,
    ]);
    const { tipos, valor } = porHora(precios ?? PRECIOS_REFERENCIA);
    // Se empieza en la siguiente hora en punto (o en la actual si ya está en punto)
    const inicio = desde.clone().startOf('hour');
    if (desde.isAfter(inicio)) inicio.add(1, 'hour');
    const horas = Array.from({ length: 24 }, (_, i) => {
      const t = inicio.clone().add(i, 'hours');
      const hora = t.hour();
      return {
        hora,
        minutoSemana: minutoSemana(t.isoWeekday(), hora),
        tipo: tipos[hora],
        precio: valor[hora],
        iso: t.format(),
      };
    });
    return recomendaciones(horas, intervalos(bloques));
  }

  static esActual(date, at, timezone = defaultTimezone) {
    return !at && (!date || date === tz(timezone).format('YYYY-MM-DD'));
  }

  /** Ventana: ahora si se consulta hoy (o sin fecha); si no, desde las 00:00 de ese día. */
  static desde(date, at, timezone = defaultTimezone) {
    const ahora = at ? tz(at, timezone) : tz(timezone);
    return !date || date === ahora.format('YYYY-MM-DD') ? ahora : tz(date, timezone).startOf('day');
  }
}

export default RecommendationsService;
