import { Router } from 'express';
const router = Router();
import {
  getSummary,
  getConsumptionChart,
  getRecommendations,
  getAppliancesTop,
  getPrediction,
  getAlerts,
  postRecommendationApply,
  postRecommendationDismiss,
} from '../controllers/dashboardController.js';

/**
 * @swagger
 * /dashboard/summary:
 *   get:
 *     summary: Resumen del día (KPIs)
 *     description: Entrega los indicadores de la franja superior del dashboard
 *     tags: [Dashboard]
 *     parameters:
 *       - in: query
 *         name: noContrato
 *         required: true
 *         schema:
 *           type: string
 *         description: Número de contrato de la vivienda con la comercializadora
 *       - in: query
 *         name: codComercializadora
 *         required: true
 *         schema:
 *           type: string
 *         description: Código de la comercializadora (ej. ENERTOTAL)
 *       - in: query
 *         name: date
 *         schema:
 *           type: string
 *           format: date
 *         description: Día a consultar (YYYY-MM-DD)
 *       - in: query
 *         name: timezone
 *         schema:
 *           type: string
 *           default: America/Bogota
 *         description: Zona horaria
 *       - in: query
 *         name: idVivienda
 *         schema:
 *           type: integer
 *         description: >
 *           Con idVivienda y el token del usuario, savingsAccumulatedCop es el ahorro de las
 *           recomendaciones aceptadas o ajustadas este mes (HAR-18, savingsSource = recomendaciones)
 *     responses:
 *       200:
 *         description: KPIs del dashboard
 *         content:
 *           application/json:
 *             schema:
 *               $ref: '#/components/schemas/DashboardSummaryResponse'
 *       400:
 *         description: Parámetros inválidos
 *       503:
 *         description: Servicio no disponible
 */
router.get('/dashboard/summary', getSummary);

/**
 * @swagger
 * /dashboard/consumption-chart:
 *   get:
 *     summary: Gráfico consumo vs predicción
 *     description: Series horarias del día y franjas para el gráfico
 *     tags: [Dashboard]
 *     parameters:
 *       - in: query
 *         name: noContrato
 *         required: true
 *         schema:
 *           type: string
 *         description: Número de contrato de la vivienda con la comercializadora
 *       - in: query
 *         name: codComercializadora
 *         required: true
 *         schema:
 *           type: string
 *         description: Código de la comercializadora (ej. ENERTOTAL)
 *       - in: query
 *         name: date
 *         schema:
 *           type: string
 *           format: date
 *         description: Día a consultar (YYYY-MM-DD)
 *       - in: query
 *         name: timezone
 *         schema:
 *           type: string
 *           default: America/Bogota
 *         description: Zona horaria
 *     responses:
 *       200:
 *         description: Series horarias y franjas
 *         content:
 *           application/json:
 *             schema:
 *               $ref: '#/components/schemas/ConsumptionChartResponse'
 *       400:
 *         description: Parámetros inválidos
 *       503:
 *         description: Servicio no disponible
 */
router.get('/dashboard/consumption-chart', getConsumptionChart);

/**
 * @swagger
 * /dashboard/prediction:
 *   get:
 *     summary: Predicción de consumo vs real y próximos días (HAR-25)
 *     description: >
 *       Predicción del modelo (prediction-service) comparada con el consumo real de los últimos
 *       días, pronóstico horario de los próximos días con rango y nivel de confianza.
 *       Sin historia suficiente responde available=false.
 *     tags: [Dashboard]
 *     parameters:
 *       - in: query
 *         name: noContrato
 *         required: true
 *         schema: { type: string }
 *       - in: query
 *         name: codComercializadora
 *         required: true
 *         schema: { type: string }
 *       - in: query
 *         name: diasPasados
 *         schema: { type: integer, minimum: 0, maximum: 7, default: 7 }
 *       - in: query
 *         name: diasFuturos
 *         schema: { type: integer, minimum: 1, maximum: 7, default: 7 }
 *     responses:
 *       200:
 *         description: Pronóstico y confianza (o available=false si falta historia)
 *       400:
 *         description: Falta el contrato
 *       503:
 *         description: prediction-service no disponible
 */
router.get('/dashboard/prediction', getPrediction);

/**
 * @swagger
 * /dashboard/alerts:
 *   get:
 *     summary: Alertas visuales (HAR-21)
 *     description: >
 *       Franja de alto precio (en punta, o empieza en ≤ 60 / ≤ 180 min) según la tarifa real de la
 *       vivienda, y consumo sobre lo habitual (última hora y acumulado del día vs. promedio de las
 *       4 semanas anteriores; +30 % LOW, +60 % MEDIUM, +100 % HIGH).
 *       Con idVivienda y token respeta los horarios de confort (HAR-4): en «no interrupción» no
 *       devuelve alertas y «fuera de casa» omite las de franja; `comfort` indica el bloque vigente.
 *     tags: [Dashboard]
 *     parameters:
 *       - { in: query, name: noContrato, schema: { type: string } }
 *       - { in: query, name: codComercializadora, schema: { type: string } }
 *       - { in: query, name: idZona, schema: { type: integer } }
 *       - { in: query, name: codMercado, schema: { type: string } }
 *       - { in: query, name: estrato, schema: { type: integer } }
 *       - { in: query, name: idVivienda, schema: { type: integer } }
 *       - in: query
 *         name: at
 *         schema: { type: string, example: '2026-11-22T17:30' }
 *         description: Hora simulada (pruebas / QA). Por defecto, la hora actual.
 *     responses:
 *       200:
 *         description: Alertas ordenadas por severidad
 *       400:
 *         description: Falta el contrato y la ubicación
 */
router.get('/dashboard/alerts', getAlerts);

/**
 * @swagger
 * /dashboard/recommendations:
 *   get:
 *     summary: Recomendaciones según tarifa y horarios de confort (HAR-4)
 *     tags: [Dashboard]
 *     parameters:
 *       - { in: query, name: noContrato, required: true, schema: { type: string } }
 *       - { in: query, name: codComercializadora, required: true, schema: { type: string } }
 *       - { in: query, name: idZona, schema: { type: integer } }
 *       - { in: query, name: codMercado, schema: { type: string } }
 *       - { in: query, name: estrato, schema: { type: integer } }
 *       - { in: query, name: idVivienda, schema: { type: integer } }
 *       - { in: query, name: date, schema: { type: string, format: date } }
 *       - { in: query, name: limit, schema: { type: integer, default: 3, maximum: 10 } }
 *     responses:
 *       200:
 *         description: Recomendaciones que no caen en bloques de confort
 *       400:
 *         description: Falta el contrato
 */
router.get('/dashboard/recommendations', getRecommendations);

router.get('/dashboard/appliances/top', getAppliancesTop);

/**
 * @openapi
 * /api/v1/recommendations/{id}/apply:
 *   post:
 *     tags: [Dashboard]
 *     summary: Acepta una recomendación (HAR-35)
 *     description: >
 *       Con id numérico (recomendación guardada) se registra en optimization-service con el token del
 *       usuario; exige idVivienda. Con id de texto (consejo general) se confirma sin persistir.
 *     parameters:
 *       - { in: path, name: id, required: true, schema: { type: string } }
 *       - { in: query, name: idVivienda, schema: { type: integer } }
 *     responses:
 *       200: { description: "{ ok, id, action, persisted }" }
 *       400: { description: Falta idVivienda o el token (MISSING_VIVIENDA) }
 *       401: { description: Token inválido }
 *       404: { description: La recomendación o la vivienda no son del usuario }
 *       502: { description: optimization-service no disponible }
 */
router.post('/recommendations/:id/apply', postRecommendationApply);

/**
 * @openapi
 * /api/v1/recommendations/{id}/dismiss:
 *   post:
 *     tags: [Dashboard]
 *     summary: Rechaza una recomendación (HAR-35)
 *     parameters:
 *       - { in: path, name: id, required: true, schema: { type: string } }
 *       - { in: query, name: idVivienda, schema: { type: integer } }
 *       - { in: query, name: motivo, schema: { type: string, maxLength: 255 } }
 *     responses:
 *       200: { description: "{ ok, id, action, persisted }" }
 *       400: { description: Falta idVivienda o el token (MISSING_VIVIENDA) }
 *       401: { description: Token inválido }
 *       404: { description: La recomendación o la vivienda no son del usuario }
 *       502: { description: optimization-service no disponible }
 */
router.post('/recommendations/:id/dismiss', postRecommendationDismiss);

export default router;