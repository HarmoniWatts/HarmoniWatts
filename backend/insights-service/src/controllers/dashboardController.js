import { fromData } from '../models/DashboardSummary.js';
import { fromData as _fromData } from '../models/ConsumptionChart.js';
import { defaultTimezone } from '../config/index.js';
import { getDateInTimezone, formatDate } from '../utils/dateUtils.js';

// Inicializar servicios
import ConsumptionService from '../services/consumptionService.js';
import PredictionService from '../services/predictionService.js';
import InsightsService from '../services/insightsService.js';
import TariffService from '../services/tariffService.js';
import AlertsService from '../services/alertsService.js';
import ComfortService from '../services/comfortService.js';
import OptimizationService from '../services/optimizationService.js';
import RecommendationsService from '../services/recommendationsService.js';

const consumptionService = new ConsumptionService();
const predictionService = new PredictionService();

const insightsService = new InsightsService(consumptionService, predictionService);
const tariffService = new TariffService();
const comfortService = new ComfortService();
const alertsService = new AlertsService(consumptionService, tariffService, comfortService);
const optimizationService = new OptimizationService();
const recommendationsService = new RecommendationsService(tariffService, comfortService, optimizationService);

/** Vivienda + token del usuario para leer sus horarios de confort (HAR-4), o null. */
export function accesoVivienda(req) {
  const idVivienda = /^\d{1,18}$/.test(String(req.query?.idVivienda ?? '')) ? String(req.query.idVivienda) : null;
  const authorization = req.headers?.authorization;
  return idVivienda && authorization ? { idVivienda, authorization } : null;
}

/** Hora simulada `at` ('YYYY-MM-DDTHH:mm', pruebas / QA) o null. */
function horaSimulada(query) {
  return typeof query.at === 'string' && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(query.at) ? query.at : null;
}

/** Ubicación tarifaria de la vivienda (idZona, codMercado, estrato) o null si falta algún dato. */
export function ubicacionDesdeQuery(query) {
  const idZona = parseInt(String(query?.idZona ?? ''), 10);
  const codMercado = String(query?.codMercado ?? '').trim();
  const estrato = parseInt(String(query?.estrato ?? ''), 10);
  if (!Number.isFinite(idZona) || !codMercado || !Number.isFinite(estrato)) return null;
  return { idZona, codMercado, estrato };
}

/**
 * Los consumos se identifican por número de contrato + comercializadora
 * (query params noContrato y codComercializadora).
 */
const MISSING_CONTRACT = {
  error: 'Bad Request',
  message: 'noContrato and codComercializadora are required',
  code: 'MISSING_CONTRACT',
};

export function contratoDesdeQuery(query) {
  const noContrato = String(query?.noContrato ?? '').trim();
  const codComercializadora = String(query?.codComercializadora ?? '').trim().toUpperCase();
  if (!noContrato || !codComercializadora) return null;
  return { noContrato, codComercializadora };
}

/**
 * Ahorro del periodo del resumen (HAR-18). Con la vivienda, el de las recomendaciones aceptadas o
 * ajustadas (optimization-service); sin ella o si el servicio falla, la estimación por tarifa.
 */
export function conAhorroReal(summaryData, ahorro) {
  if (!ahorro) return { ...summaryData, savingsSource: 'estimacion_tarifa' };
  return {
    ...summaryData,
    savingsAccumulatedCop: Math.round(ahorro.ahorro_total_cop),
    savingsSource: 'recomendaciones',
  };
}

class DashboardController {
  /**
   * GET /api/v1/dashboard/summary
   * Obtiene KPIs del día y próxima franja horaria de alta tarifa
   */
  static async getSummary(req, res) {
    try {
      const { date } = req.query;
      const timezone = req.query.timezone || defaultTimezone;
      
      const contrato = contratoDesdeQuery(req.query);
      if (!contrato) {
        return res.status(400).json(MISSING_CONTRACT);
      }

      // Obtener datos del servicio
      const summaryData = await insightsService.getDashboardSummary(
        contrato,
        date,
        timezone
      );
      
      const acceso = accesoVivienda(req);
      const { from, to } = summaryData.savingsPeriod;
      const ahorro = acceso ? await optimizationService.getAhorro(acceso, from, to) : null;

      // Crear y validar modelo
      const summary = fromData(conAhorroReal(summaryData, ahorro));
      summary.validate();
      
      // Responder con el modelo
      res.status(200).json(summary.toJSON());
      
    } catch (error) {
      DashboardController.handleError(error, res);
    }
  };

  /**
   * GET /api/v1/dashboard/consumption-chart
   * Obtiene series horarias y franjas para el gráfico
   */
  static async getConsumptionChart(req, res) {
    try {
      const { date } = req.query;
      const timezone = req.query.timezone || defaultTimezone;
      
      const contrato = contratoDesdeQuery(req.query);
      if (!contrato) {
        return res.status(400).json(MISSING_CONTRACT);
      }

      // Obtener datos del servicio
      const chartData = await insightsService.getConsumptionChart(
        contrato,
        date,
        timezone
      );
      
      // Crear y validar modelo
      const chart = _fromData(chartData);
      chart.validate();
      
      // Responder con el modelo
      res.status(200).json(chart.toJSON());
      
    } catch (error) {
      DashboardController.handleError(error, res);
    }
  }

  /**
   * GET /api/v1/dashboard/recommendations
   * Lista corta de recomendaciones según la tarifa y los horarios de confort de la vivienda (HAR-4).
   * Con electrodomésticos registrados son sus ventanas de oportunidad y su ahorro mensual (HAR-29).
   */
  static async getRecommendations(req, res) {
    try {
      const { date, limit } = req.query;
      const timezone = req.query.timezone || defaultTimezone;
      const contrato = contratoDesdeQuery(req.query);
      if (!contrato) {
        return res.status(400).json(MISSING_CONTRACT);
      }
      const lim = Math.min(10, Math.max(1, parseInt(String(limit ?? '3'), 10) || 3));
      const desde = RecommendationsService.desde(date, horaSimulada(req.query), timezone);
      const todas = await recommendationsService.getRecommendations(
        ubicacionDesdeQuery(req.query),
        accesoVivienda(req),
        desde,
        RecommendationsService.esActual(date, horaSimulada(req.query), timezone)
      );
      const dateStr = formatDate(desde, timezone);
      const items = todas.slice(0, lim);
      res.status(200).json({ date: dateStr, items });
    } catch (error) {
      DashboardController.handleError(error, res);
    }
  }

  /**
   * GET /api/v1/dashboard/appliances/top
   * Top electrodomésticos (mock estable; el consumo real viene del servicio de consumo).
   */
  static async getAppliancesTop(req, res) {
    try {
      const { date, limit } = req.query;
      const timezone = req.query.timezone || defaultTimezone;
      const contrato = contratoDesdeQuery(req.query);
      if (!contrato) {
        return res.status(400).json(MISSING_CONTRACT);
      }
      const targetDate = getDateInTimezone(date, timezone);
      const lim = Math.min(10, Math.max(1, parseInt(String(limit ?? '5'), 10) || 5));
      const dateStr = formatDate(targetDate, timezone);
      const items = [
        { id: 'appliance-heater-01', name: 'Calentador', category: 'WATER_HEATER', sharePercent: 92, consumptionKwh: 4.2 },
        { id: 'appliance-washer-01', name: 'Lavadora', category: 'WASHER', sharePercent: 76, consumptionKwh: 3.5 },
        { id: 'appliance-ac-01', name: 'Aire acondicionado', category: 'HVAC', sharePercent: 64, consumptionKwh: 2.9 },
        { id: 'appliance-fridge-01', name: 'Nevera', category: 'FRIDGE', sharePercent: 48, consumptionKwh: 1.8 },
        { id: 'appliance-lights-01', name: 'Iluminación', category: 'LIGHT', sharePercent: 32, consumptionKwh: 1.1 },
      ].slice(0, lim);
      res.status(200).json({ date: dateStr, metric: 'SHARE_OF_DAY', items });
    } catch (error) {
      DashboardController.handleError(error, res);
    }
  }

  /** POST /api/v1/recommendations/:id/apply?idVivienda= — acepta la recomendación (HAR-35). */
  static async postRecommendationApply(req, res) {
    return DashboardController.decidir(req, res, 'apply');
  }

  /** POST /api/v1/recommendations/:id/dismiss?idVivienda=&motivo= — la rechaza (HAR-35). */
  static async postRecommendationDismiss(req, res) {
    return DashboardController.decidir(req, res, 'dismiss');
  }

  /**
   * Las recomendaciones guardadas (id numérico) se registran en optimization-service con el token
   * del usuario, que comprueba que la vivienda sea suya. Los consejos generales y las ventanas sin
   * guardar (id con texto) no tienen nada que registrar: se confirman sin persistir.
   */
  static async decidir(req, res, action, servicio = optimizationService) {
    const id = String(req.params.id ?? '');
    if (!/^\d{1,18}$/.test(id)) {
      return res.status(200).json({ ok: true, id, action, persisted: false });
    }
    const acceso = accesoVivienda(req);
    if (!acceso) {
      return res.status(400).json({
        error: 'Bad Request',
        message: 'idVivienda (query) and the Authorization header are required',
        code: 'MISSING_VIVIENDA',
      });
    }
    const motivo = typeof req.query?.motivo === 'string' ? req.query.motivo.slice(0, 255) : undefined;
    try {
      await servicio.decidir(acceso, id, action === 'apply' ? 'aceptar' : 'rechazar', motivo);
      return res.status(200).json({ ok: true, id, action, persisted: true });
    } catch (e) {
      const status = e.response?.status;
      if ([401, 404, 422].includes(status)) {
        return res.status(status).json(e.response.data ?? { error: 'Error' });
      }
      console.error('No se pudo registrar la decisión:', e.message);
      return res.status(502).json({
        error: 'Bad Gateway',
        message: 'optimization-service no pudo registrar la decisión',
        code: 'DEPENDENCY_ERROR',
      });
    }
  }

  /**
   * Manejo centralizado de errores
   */
  /**
   * GET /api/v1/dashboard/prediction (HAR-25)
   * Predicción del modelo vs consumo real de los últimos días, próximos días y confianza.
   */
  static async getPrediction(req, res) {
    try {
      const contrato = contratoDesdeQuery(req.query);
      if (!contrato) {
        return res.status(400).json(MISSING_CONTRACT);
      }
      const dias = (v, def) => Math.min(7, Math.max(0, parseInt(String(v ?? def), 10) || def));
      const data = await insightsService.getPrediction(contrato, {
        diasPasados: dias(req.query.diasPasados, 7),
        diasFuturos: Math.max(1, dias(req.query.diasFuturos, 7)),
      });
      res.status(200).json(data);
    } catch (error) {
      console.error('Prediction Error:', error.message);
      res.status(503).json({
        error: 'Service Unavailable',
        message: 'El servicio de predicción no está disponible',
        code: 'PREDICTION_UNAVAILABLE',
      });
    }
  }

  /**
   * GET /api/v1/dashboard/alerts (HAR-21)
   * Alertas de franja de alto precio (requiere ubicación) y de consumo sobre lo habitual
   * (requiere contrato), con severidad LOW / MEDIUM / HIGH.
   */
  static async getAlerts(req, res) {
    try {
      const contrato = contratoDesdeQuery(req.query);
      const ubicacion = ubicacionDesdeQuery(req.query);
      if (!contrato && !ubicacion) {
        return res.status(400).json({
          error: 'Bad Request',
          message: 'Se requiere el contrato (noContrato, codComercializadora) o la ubicación (idZona, codMercado, estrato)',
          code: 'MISSING_PARAMS',
        });
      }
      const data = await alertsService.getAlerts(contrato, ubicacion, req.query.timezone || defaultTimezone, horaSimulada(req.query), accesoVivienda(req));
      res.status(200).json(data);
    } catch (error) {
      DashboardController.handleError(error, res);
    }
  }

  static handleError(error, res) {
    console.error('DashboardController Error:', error);
    
    // Errores de validación de modelo
    if (error.message.includes('Missing required field') || 
        error.message.includes('must have')) {
      return res.status(500).json({
        error: 'Internal Server Error',
        message: 'Data validation failed',
        details: error.message,
        code: 'VALIDATION_ERROR'
      });
    }
    
    // Errores de servicios externos
    if (error.message.includes('unavailable')) {
      return res.status(503).json({
        error: 'Service Unavailable',
        message: 'One or more dependent services are unavailable',
        code: 'DEPENDENCY_ERROR'
      });
    }
    
    // Error genérico
    res.status(500).json({
      error: 'Internal Server Error',
      message: error.message,
      code: 'INTERNAL_ERROR'
    });
  }
}

export default DashboardController;

// Export nombrado (funciones individuales)
export const {
  getSummary,
  getConsumptionChart,
  getRecommendations,
  getAppliancesTop,
  getPrediction,
  getAlerts,
  postRecommendationApply,
  postRecommendationDismiss,
} = DashboardController;