import { test } from 'node:test';
import assert from 'node:assert/strict';
import AlertsService from '../src/services/alertsService.js';
import ComfortService from '../src/services/comfortService.js';
import RecommendationsService from '../src/services/recommendationsService.js';
import { accesoVivienda } from '../src/controllers/dashboardController.js';
import { bloqueActivo, filtrarAlertas, intervalos, minutoSemana, tocaBloque } from '../src/utils/confort.js';

const TODOS = [1, 2, 3, 4, 5, 6, 7];
const LABORABLES = [1, 2, 3, 4, 5];
const bloque = (tipo, dias, horaInicio, horaFin) => ({ tipo, dias, horaInicio, horaFin });
const dormir = bloque('NO_INTERRUPCION', TODOS, '22:00', '06:00');
const trabajo = bloque('FUERA_CASA', LABORABLES, '08:00', '20:00');
const en = (bloques, dia, hora, minuto = 0) => bloqueActivo(intervalos(bloques), minutoSemana(dia, hora, minuto));

// Valle 23–03, punta 18–21, resto media (hora 0–23), como la tarifa real de ENERTOTAL
const precios = Array.from({ length: 24 }, (_, h) => ({
  hora: h + 1,
  tipo_hora: h === 23 || h < 4 ? 'VALLE' : h >= 18 && h < 22 ? 'PICO' : 'MEDIA',
  precio: h === 23 || h < 4 ? 500 : h >= 18 && h < 22 ? 1000 : 700,
}));
const tarifa = { getPreciosVigentes: async () => precios };
const confort = (bloques) => ({ getBloques: async () => ({ bloques, estado: 'OK' }) });
const UBICACION = { idZona: 2, codMercado: 'CALI', estrato: 3 };

test('bloque que cruza la medianoche, también de domingo a lunes; el fin no se incluye', () => {
  assert.deepEqual(en([dormir], 3, 23, 30), { tipo: 'NO_INTERRUPCION', minutosRestantes: 390 });
  assert.deepEqual(en([{ ...dormir, dias: [7] }], 1, 5, 59), { tipo: 'NO_INTERRUPCION', minutosRestantes: 1 });
  assert.equal(en([dormir], 3, 6, 0), null);
  assert.equal(en([], 3, 6, 0), null);
});

test('bloques seguidos del mismo tipo se unen; todo el día dura 24 h y toda la semana no se cuelga', () => {
  const finde = bloque('FUERA_CASA', [6, 7], '00:00', '00:00');
  assert.equal(en([finde], 6, 0).minutosRestantes, 48 * 60);
  assert.equal(en([{ ...finde, dias: TODOS }], 2, 10).minutosRestantes, 7 * 24 * 60);
});

test('tocaBloque detecta cruces parciales y permite los contiguos', () => {
  const ivs = intervalos([dormir]);
  assert.equal(tocaBloque(ivs, minutoSemana(2, 21), 120), true);
  assert.equal(tocaBloque(ivs, minutoSemana(2, 20), 120), false);
  assert.equal(tocaBloque(ivs, minutoSemana(2, 6), 60), false);
});

test('no interrupción silencia todo; fuera de casa conserva el consumo alto', () => {
  const alertas = [{ type: 'TARIFF_PEAK' }, { type: 'TARIFF_PEAK_SOON' }, { type: 'CONSUMPTION_DAY' }];
  assert.deepEqual(filtrarAlertas(alertas, { tipo: 'NO_INTERRUPCION' }), []);
  assert.deepEqual(filtrarAlertas(alertas, { tipo: 'FUERA_CASA' }), [{ type: 'CONSUMPTION_DAY' }]);
  assert.equal(filtrarAlertas(alertas, null).length, 3);
});

test('alertas: en pausa durante el bloque y de vuelta al terminar', async () => {
  const cena = bloque('NO_INTERRUPCION', TODOS, '18:00', '20:00');
  const svc = new AlertsService(null, tarifa, confort([cena]));
  const pausa = await svc.getAlerts(null, UBICACION, 'America/Bogota', '2026-12-14T19:00');
  assert.deepEqual(pausa.alerts, []);
  assert.deepEqual(pausa.comfort, { type: 'NO_INTERRUPCION', until: '2026-12-14T20:00' });
  const despues = await svc.getAlerts(null, UBICACION, 'America/Bogota', '2026-12-14T20:00');
  assert.equal(despues.alerts[0].type, 'TARIFF_PEAK');
  assert.equal(despues.comfort, null);
});

const lavadora = async (bloques, at) => {
  const svc = new RecommendationsService(tarifa, confort(bloques));
  const items = await svc.getRecommendations(UBICACION, null, RecommendationsService.desde(null, at));
  return { items, inicio: items.find((i) => i.id === 'reco-lavado-valle')?.suggestedStart };
};

test('lavadora: en valle sin preferencias; con horario de sueño, la más barata fuera del bloque', async () => {
  // 2026-12-14 es lunes
  assert.equal((await lavadora([], '2026-12-14T14:20')).inicio, '2026-12-14T23:00:00-05:00');
  assert.equal((await lavadora([dormir], '2026-12-14T14:20')).inicio, '2026-12-14T15:00:00-05:00');
  // Fuera de casa hasta las 20:00 y punta hasta las 22:00: queda la mañana siguiente
  assert.equal((await lavadora([dormir, trabajo], '2026-12-14T14:20')).inicio, '2026-12-15T06:00:00-05:00');
});

test('sin ninguna hora libre no hay recomendaciones', async () => {
  const { items } = await lavadora([bloque('FUERA_CASA', TODOS, '00:00', '00:00')], '2026-12-14T14:20');
  assert.deepEqual(items, []);
});

test('la punta recomendada solo incluye horas en que el usuario puede actuar', async () => {
  const { items } = await lavadora([trabajo], '2026-12-14T14:20');
  assert.match(items.find((i) => i.id === 'reco-termo-media').body, /entre las 20:00 y las 22:00\./);
});

test('confort no disponible: no bloquea las alertas; sin token no se consulta', async () => {
  const falla = new ComfortService({ get: async () => Promise.reject(new Error('caído')) });
  assert.deepEqual(await falla.getBloques({ idVivienda: '1', authorization: 'Bearer x' }), { bloques: [], estado: 'ERROR' });
  assert.equal((await falla.getBloques(null)).estado, 'SKIPPED');
  assert.equal(accesoVivienda({ query: { idVivienda: '1' }, headers: {} }), null);
  assert.equal(accesoVivienda({ query: { idVivienda: '../x' }, headers: { authorization: 'Bearer x' } }), null);
});
