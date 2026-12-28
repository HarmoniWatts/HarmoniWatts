import { test } from 'node:test';
import assert from 'node:assert/strict';
import OptimizationService from '../src/services/optimizationService.js';
import { conAhorroReal } from '../src/controllers/dashboardController.js';
import { fromData } from '../src/models/DashboardSummary.js';

const ACCESO = { idVivienda: '14', authorization: 'Bearer x' };
const resumen = {
  date: '2026-12-14',
  timezone: 'America/Bogota',
  consumptionTodayKwh: 10,
  consumptionVsYesterdayPercent: 0,
  estimatedCostTodayCop: 4000,
  currentTariffSlot: { type: 'VALLE', label: 'Valle', energyPriceCopPerKwh: 400 },
  savingsAccumulatedCop: 777,
  savingsPeriod: { label: 'Este mes', from: '2026-12-01', to: '2026-12-31' },
  nextHighTariffWindow: null,
};

test('con el ahorro de las recomendaciones, el resumen lo usa y dice de dónde sale', () => {
  const s = fromData(conAhorroReal(resumen, { ahorro_total_cop: 920.5 }));
  assert.ok(s.validate());
  assert.equal(s.toJSON().savingsAccumulatedCop, 921);
  assert.equal(s.toJSON().savingsSource, 'recomendaciones');
});

test('sin vivienda o con el servicio caído se mantiene la estimación por tarifa', () => {
  const s = fromData(conAhorroReal(resumen, null)).toJSON();
  assert.equal(s.savingsAccumulatedCop, 777);
  assert.equal(s.savingsSource, 'estimacion_tarifa');
});

test('getAhorro pide el periodo con el token del usuario y tolera fallos', async () => {
  let llamada;
  const ok = new OptimizationService({
    get: async (...args) => ((llamada = args), { data: { ahorro_total_cop: 10 } }),
  });
  assert.deepEqual(await ok.getAhorro(ACCESO, '2026-12-01', '2026-12-31'), { ahorro_total_cop: 10 });
  assert.equal(llamada[0], '/api/v1/optimization/viviendas/14/ahorro');
  assert.deepEqual(llamada[1].params, { desde: '2026-12-01', hasta: '2026-12-31' });
  assert.equal(llamada[1].headers.Authorization, 'Bearer x');

  const caido = new OptimizationService({ get: async () => Promise.reject(new Error('caído')) });
  assert.equal(await caido.getAhorro(ACCESO, '2026-12-01', '2026-12-31'), null);
  assert.equal(await ok.getAhorro(null, '2026-12-01', '2026-12-31'), null);
});
