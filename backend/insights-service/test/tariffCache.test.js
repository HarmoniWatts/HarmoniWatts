import test from 'node:test';
import assert from 'node:assert/strict';
import TariffService from '../src/services/tariffService.js';

const ubicacion = { idZona: 2, codMercado: 'CALI', estrato: 3 };
const precios = (p) => Array.from({ length: 24 }, (_, h) => ({ hora: h + 1, tipo_hora: 'MEDIA', precio: p }));

test('la tarifa estimada dura 5 min en caché y la publicada la reemplaza', async (t) => {
  let ahora = 1_000_000;
  t.mock.method(Date, 'now', () => ahora);
  const servicio = new TariffService();
  let publicada = false;
  servicio.client = {
    get: async () => ({ data: { precios: precios(publicada ? 930 : 850), es_estimado: !publicada } }),
  };

  assert.equal((await servicio.getPreciosVigentes(ubicacion, '2026-12-27'))[0].precio, 850);
  publicada = true;
  ahora += 4 * 60 * 1000;
  assert.equal((await servicio.getPreciosVigentes(ubicacion, '2026-12-27'))[0].precio, 850);
  ahora += 2 * 60 * 1000;
  assert.equal((await servicio.getPreciosVigentes(ubicacion, '2026-12-27'))[0].precio, 930);

  publicada = false;
  ahora += 20 * 60 * 1000;
  assert.equal((await servicio.getPreciosVigentes(ubicacion, '2026-12-27'))[0].precio, 930);
});
