// M3 — o limite do corpo HTTP em BYTES, aplicado durante a leitura do
// stream (src/http.js): Content-Length ausente não é ilimitado, inválido é
// 400, e um corpo chunked acima do limite é cortado antes de materializar
// tudo. L1 — id percent-encoded inválido é 400, não 500.

import assert from 'node:assert/strict';
import test from 'node:test';

import { decodificarId, lerCorpoLimitado, ErroHttp } from '../src/http.js';

const LIMITE = 16;

const pedido = ({ contentLength, texto }) => ({
  headers: new Headers(contentLength === undefined ? {} : { 'Content-Length': contentLength }),
  body: texto === undefined
    ? null
    : new ReadableStream({
      start(c) {
        c.enqueue(new TextEncoder().encode(texto));
        c.close();
      },
    }),
});

test('Content-Length inválido é 400', async () => {
  for (const mau of ['abc', '-5', '12.5', '1e3']) {
    await assert.rejects(
      lerCorpoLimitado(pedido({ contentLength: mau, texto: 'x' }), LIMITE),
      (erro) => erro instanceof ErroHttp && erro.estado === 400,
      mau,
    );
  }
});

test('Content-Length declarado acima do limite é 413 sem ler o corpo', async () => {
  // body: null — se a função tentar ler, o teste falha por outro motivo.
  await assert.rejects(
    lerCorpoLimitado(pedido({ contentLength: String(LIMITE + 1) }), LIMITE),
    (erro) => erro instanceof ErroHttp && erro.estado === 413,
  );
});

test('sem Content-Length, um corpo acima do limite é 413 na mesma', async () => {
  await assert.rejects(
    lerCorpoLimitado(pedido({ texto: 'a'.repeat(LIMITE + 1) }), LIMITE),
    (erro) => erro instanceof ErroHttp && erro.estado === 413,
  );
});

test('sem Content-Length, um corpo dentro do limite passa', async () => {
  assert.equal(
    await lerCorpoLimitado(pedido({ texto: '{"passo":"env"}' }), LIMITE),
    '{"passo":"env"}',
  );
});

test('Content-Length coerente e corpo pequeno passa', async () => {
  assert.equal(
    await lerCorpoLimitado(pedido({ contentLength: '4', texto: 'abcd' }), LIMITE),
    'abcd',
  );
});

test('o limite conta BYTES, não caracteres', async () => {
  // 8 caracteres multibyte (>1 byte cada): cabe em 8 caracteres, não em 8 bytes.
  await assert.rejects(
    lerCorpoLimitado(pedido({ texto: 'á'.repeat(8) }), 8),
    (erro) => erro instanceof ErroHttp && erro.estado === 413,
  );
});

test('id percent-encoded inválido é 400; o válido decodifica', () => {
  assert.throws(() => decodificarId('%ZZ'), (erro) => erro instanceof ErroHttp && erro.estado === 400);
  assert.throws(() => decodificarId('%'), (erro) => erro instanceof ErroHttp && erro.estado === 400);
  assert.equal(decodificarId('loja%2Da'), 'loja-a');
  assert.equal(decodificarId('job-1'), 'job-1');
});
