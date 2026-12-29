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

  /**
   * Recomendaciones guardadas hoy para la vivienda, con su id (aceptar / rechazar), en cualquier estado.
   * null si no hay acceso o el servicio falla; [] si el cálculo diario aún no generó ninguna.
   */
  async getRecomendaciones(acceso) {
    if (!acceso?.idVivienda || !acceso?.authorization) return null;
    try {
      const { data } = await this.client.get(`/api/v1/optimization/viviendas/${acceso.idVivienda}/recomendaciones`, {
        headers: { Authorization: acceso.authorization },
      });
      return Array.isArray(data) ? data : null;
    } catch (e) {
      console.error('Recomendaciones no disponibles:', e.message);
      return null;
    }
  }

  /**
   * Ahorro acumulado por las recomendaciones aceptadas o ajustadas entre desde y hasta (HAR-18).
   * null si no hay acceso o el servicio falla.
   */
  async getAhorro(acceso, desde, hasta) {
    if (!acceso?.idVivienda || !acceso?.authorization) return null;
    try {
      const { data } = await this.client.get(`/api/v1/optimization/viviendas/${acceso.idVivienda}/ahorro`, {
        headers: { Authorization: acceso.authorization },
        params: { desde, hasta },
      });
      return typeof data?.ahorro_total_cop === 'number' ? data : null;
    } catch (e) {
      console.error('Ahorro acumulado no disponible:', e.message);
      return null;
    }
  }

  /**
   * Registra la decisión del usuario (accion: 'aceptar' | 'rechazar') en optimization-service.
   * Propaga el error de axios: el controlador traduce su estado HTTP.
   */
  async decidir(acceso, idRecomendacion, accion, motivo) {
    const ruta = `/api/v1/optimization/viviendas/${acceso.idVivienda}/recomendaciones/${idRecomendacion}/${accion}`;
    const { data } = await this.client.post(ruta, null, {
      headers: { Authorization: acceso.authorization },
      params: motivo ? { motivo } : undefined,
    });
    return data;
  }
}

export default OptimizationService;
