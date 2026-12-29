import axios from 'axios';
import config from '../config/index.js';

/**
 * Horarios de confort de la vivienda (HAR-4), guardados en vivienda-api.
 * Se reenvía el token del usuario: vivienda-api comprueba que la vivienda sea suya.
 */
class ComfortService {
  constructor(client = axios.create({ baseURL: config.viviendaServiceUrl, timeout: 5000 })) {
    this.client = client;
  }

  /**
   * Nunca falla: si no se pueden leer, se sigue sin bloques para no ocultar alertas.
   * @param acceso { idVivienda, authorization } | null
   * @returns { bloques, estado: 'OK' | 'SKIPPED' | 'ERROR' }
   */
  async getBloques(acceso) {
    if (!acceso?.idVivienda || !acceso?.authorization) return { bloques: [], estado: 'SKIPPED' };
    try {
      const { data } = await this.client.get(`/api/v1/viviendas/${acceso.idVivienda}/confort`, {
        headers: { Authorization: acceso.authorization },
      });
      return { bloques: data?.bloques ?? [], estado: 'OK' };
    } catch (e) {
      console.error('Confort: preferencias no disponibles:', e.message);
      return { bloques: [], estado: 'ERROR' };
    }
  }
}

export default ComfortService;
