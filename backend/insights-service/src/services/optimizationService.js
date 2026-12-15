import axios from 'axios';
import config from '../config/index.js';

/**
 * Ranking de ventanas de oportunidad de la vivienda (HAR-29), calculado por optimization-service.
 * Se reenvía el token del usuario: así se comprueba que la vivienda sea suya.
 */
class OptimizationService {
  // La primera predicción del día puede tardar; luego queda en caché
  constructor(client = axios.create({ baseURL: config.optimizationServiceUrl, timeout: 20000 })) {
    this.client = client;
  }

  /** null si no hay acceso, el servicio falla o no puede calcular (sin ciudad, tarifa ni aparatos). */
  async getOportunidades(acceso) {
    if (!acceso?.idVivienda || !acceso?.authorization) return null;
    try {
      const { data } = await this.client.get(`/api/v1/optimization/viviendas/${acceso.idVivienda}/oportunidades`, {
        headers: { Authorization: acceso.authorization },
      });
      const sinAparatos = !data?.oportunidades?.length && !data?.descartados?.length;
      return data?.disponible && !sinAparatos ? data.oportunidades : null;
    } catch (e) {
      console.error('Oportunidades no disponibles:', e.message);
      return null;
    }
  }
}

export default OptimizationService;
