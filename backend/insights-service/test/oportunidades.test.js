import { test } from 'node:test';
import assert from 'node:assert/strict';
import OptimizationService from '../src/services/optimizationService.js';
import RecommendationsService from '../src/services/recommendationsService.js';

const ACCESO = { idVivienda: '14', authorization: 'Bearer x' };
const oportunidad = {
  posicion: 1,
  idElectro: 13,
  nombre: 'Calentador',
  ahorroMensualCop: 466.2,
  proxima: { inicio: '2026-12-15T23:00:00-05:00', horaActual: '19:00', horaInicio: '23:00' },
};
const responde = (data) => new OptimizationService({ get: async () => ({ data }) });
const servicio = (optimization) =>
  new RecommendationsService(null, { getBloques: async () => ({ bloques: [] }) }, optimization);
const pedir = (optimization, enActual = true) =>
  servicio(optimization).getRecommendations(null, ACCESO, RecommendationsService.desde(null, '2026-12-14T14:20'), enActual);

test('las ventanas calculadas se muestran con su ahorro mensual', async () => {
  const [item, ...resto] = await pedir(responde({ disponible: true, oportunidades: [oportunidad], descartados: [] }));
  assert.equal(resto.length, 0);
  assert.equal(item.id, 'reco-ventana-13');
  assert.equal(item.suggestedStart, '2026-12-15T23:00:00-05:00');
  assert.equal(item.estimatedSavingsCop, 466.2);
});

test('si ningún aparato tiene ahorro no se inventan recomendaciones', async () => {
  const datos = { disponible: true, oportunidades: [], descartados: [{ idElectro: 1, motivo: 'CONFORT' }] };
  assert.deepEqual(await pedir(responde(datos)), []);
});

test('sin servicio, sin aparatos o en otra fecha: consejos generales y sin cifras de ahorro', async () => {
  const caido = new OptimizationService({ get: async () => Promise.reject(new Error('caído')) });
  const vacio = responde({ disponible: true, oportunidades: [], descartados: [] });
  const conDatos = responde({ disponible: true, oportunidades: [oportunidad], descartados: [] });
  for (const items of [await pedir(caido), await pedir(vacio), await pedir(conDatos, false)]) {
    assert.equal(items[0].id, 'reco-lavado-valle');
    assert.ok(items.every((i) => i.estimatedSavingsCop === undefined));
  }
});

test('sin token no se consulta', async () => {
  const svc = new OptimizationService({ get: async () => assert.fail('no debe llamar') });
  assert.equal(await svc.getOportunidades({ idVivienda: '14' }), null);
});
