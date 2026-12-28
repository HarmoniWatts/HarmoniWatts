import { test } from 'node:test';
import assert from 'node:assert/strict';
import OptimizationService from '../src/services/optimizationService.js';
import RecommendationsService from '../src/services/recommendationsService.js';
import DashboardController from '../src/controllers/dashboardController.js';
import { desdeRecomendaciones } from '../src/utils/recomendaciones.js';

const ACCESO = { idVivienda: '14', authorization: 'Bearer x' };
const guardada = (id, estado = 'pendiente') => ({
  id_recomendacion: id,
  estado,
  nombre_electro: 'Calentador',
  hora_inicio_sugerida: '23:00',
  hora_actual: '19:00',
  inicio: '2026-12-15T23:00:00-05:00',
  ahorro_mensual_cop: 466.2,
  prioridad: 1,
});
const ranking = {
  disponible: true,
  descartados: [],
  oportunidades: [
    {
      posicion: 1,
      idElectro: 13,
      nombre: 'Calentador',
      ahorroMensualCop: 466.2,
      proxima: { inicio: '2026-12-15T23:00:00-05:00', horaActual: '19:00', horaInicio: '23:00' },
    },
  ],
};

/** Cliente falso: /recomendaciones devuelve `recs`, /oportunidades el ranking. */
const cliente = (recs) =>
  new OptimizationService({
    get: async (url) => ({ data: url.endsWith('/recomendaciones') ? recs : ranking }),
  });
const pedir = (optimization) =>
  new RecommendationsService(null, { getBloques: async () => ({ bloques: [] }) }, optimization).getRecommendations(
    null,
    ACCESO,
    RecommendationsService.desde(null, '2026-12-14T14:20'),
    true
  );

test('desdeRecomendaciones deja solo las pendientes, con el id guardado', () => {
  const items = desdeRecomendaciones([guardada(7), guardada(8, 'aplicada'), guardada(9, 'descartada')]);
  assert.equal(items.length, 1);
  assert.equal(items[0].id, '7');
  assert.equal(items[0].title, 'Calentador: mejor a las 23:00');
  assert.match(items[0].body, /19:00/);
  assert.equal(items[0].suggestedStart, '2026-12-15T23:00:00-05:00');
  assert.equal(items[0].estimatedSavingsCop, 466.2);
});

test('el dashboard prefiere las recomendaciones guardadas al ranking', async () => {
  const items = await pedir(cliente([guardada(7)]));
  assert.deepEqual(
    items.map((i) => i.id),
    ['7']
  );
});

test('si todas las de hoy ya se decidieron no vuelven a aparecer', async () => {
  assert.deepEqual(await pedir(cliente([guardada(7, 'aplicada')])), []);
});

test('sin recomendaciones guardadas se usa el ranking', async () => {
  const [item] = await pedir(cliente([]));
  assert.equal(item.id, 'reco-ventana-13');
});

/** Respuesta express falsa. */
const respuesta = () => {
  const res = { statusCode: null, body: null };
  res.status = (s) => ((res.statusCode = s), res);
  res.json = (b) => ((res.body = b), res);
  return res;
};
const peticion = (id, query = { idVivienda: '14' }, authorization = 'Bearer x') => ({
  params: { id },
  query,
  headers: authorization ? { authorization } : {},
});
const servicioFalso = (error = null) => {
  const llamadas = [];
  return {
    llamadas,
    decidir: async (...args) => {
      llamadas.push(args);
      if (error) throw error;
      return {};
    },
  };
};
const errorHttp = (status) => Object.assign(new Error(`HTTP ${status}`), { response: { status, data: { detail: 'x' } } });

test('un consejo general (id con texto) se confirma sin persistir', async () => {
  const servicio = servicioFalso();
  const res = respuesta();
  await DashboardController.decidir(peticion('reco-lavado-valle', {}), res, 'apply', servicio);
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.persisted, false);
  assert.equal(servicio.llamadas.length, 0);
});

test('aceptar una guardada exige idVivienda y token', async () => {
  for (const req of [peticion('7', {}), peticion('7', { idVivienda: '14' }, null)]) {
    const res = respuesta();
    await DashboardController.decidir(req, res, 'apply', servicioFalso());
    assert.equal(res.statusCode, 400);
    assert.equal(res.body.code, 'MISSING_VIVIENDA');
  }
});

test('aceptar y rechazar se reenvían a optimization-service', async () => {
  const servicio = servicioFalso();
  let res = respuesta();
  await DashboardController.decidir(peticion('7'), res, 'apply', servicio);
  assert.equal(res.statusCode, 200);
  assert.equal(res.body.persisted, true);

  res = respuesta();
  await DashboardController.decidir(peticion('7', { idVivienda: '14', motivo: 'x'.repeat(300) }), res, 'dismiss', servicio);
  assert.equal(res.statusCode, 200);
  assert.deepEqual(servicio.llamadas[0], [ACCESO, '7', 'aceptar', undefined]);
  const [, , accion, motivo] = servicio.llamadas[1];
  assert.equal(accion, 'rechazar');
  assert.equal(motivo.length, 255);
});

test('los errores del servicio se traducen: 401/404/422 pasan, el resto es 502', async () => {
  for (const [status, esperado] of [
    [401, 401],
    [404, 404],
    [422, 422],
    [500, 502],
  ]) {
    const res = respuesta();
    await DashboardController.decidir(peticion('7'), res, 'apply', servicioFalso(errorHttp(status)));
    assert.equal(res.statusCode, esperado);
  }
  const res = respuesta();
  await DashboardController.decidir(peticion('7'), res, 'apply', servicioFalso(new Error('timeout')));
  assert.equal(res.statusCode, 502);
  assert.equal(res.body.code, 'DEPENDENCY_ERROR');
});

test('OptimizationService.decidir llama a la ruta del usuario con su token', async () => {
  let llamada;
  const servicio = new OptimizationService({ post: async (...args) => ((llamada = args), { data: { ok: 1 } }) });
  await servicio.decidir(ACCESO, '7', 'rechazar', 'no me sirve');
  assert.equal(llamada[0], '/api/v1/optimization/viviendas/14/recomendaciones/7/rechazar');
  assert.equal(llamada[2].headers.Authorization, 'Bearer x');
  assert.deepEqual(llamada[2].params, { motivo: 'no me sirve' });
});
