import test from 'node:test';
import assert from 'node:assert/strict';
import { onRequestPost, onRequest } from '../functions/api/lead.js';
import { fakeD1, postJson } from './fake-d1.js';

const URL_LEAD = 'https://site.example/api/lead';
const valido = { name: 'Ana', email: 'ana@loja.example', website: 'https://loja.example', message: 'Duas lojas.', empresa: '' };

async function submeter(body, { headers, env } = {}) {
  const DB = env?.DB ?? fakeD1();
  const response = await onRequestPost({ request: postJson(URL_LEAD, body, headers), env: { DB, ...env } });
  return { response, DB };
}

test('lead válido é aceite e persistido com id, created_at e estado inicial', async () => {
  const { response, DB } = await submeter(valido);
  assert.equal(response.status, 202);
  const recibo = await response.json();
  assert.equal(recibo.accepted, true);
  assert.match(recibo.id, /^[0-9a-f-]{36}$/);
  assert.equal(DB.tabelas.leads.length, 1);
  const linha = DB.tabelas.leads[0];
  assert.equal(linha.id, recibo.id);
  assert.equal(linha.estado, 'novo');
  assert.ok(!Number.isNaN(Date.parse(linha.created_at)));
  const payload = JSON.parse(linha.payload);
  assert.deepEqual(payload, {
    name: 'Ana', email: 'ana@loja.example', website: 'https://loja.example', message: 'Duas lojas.',
  });
  // O honeypot e o created_at são do servidor, não do payload do cliente.
  assert.ok(!('empresa' in payload));
});

test('a qualificação viaja e é persistida com o lead', async () => {
  const { response, DB } = await submeter({ ...valido, qualificacao: { 'Onde está a caixa?': 'Outlook' } });
  assert.equal(response.status, 202);
  assert.deepEqual(JSON.parse(DB.tabelas.leads[0].payload).qualificacao, { 'Onde está a caixa?': 'Outlook' });
});

test('lead inválido é recusado e nada é persistido', async () => {
  for (const body of [
    { ...valido, email: 'não-é-email' },
    { ...valido, name: '' },
    { ...valido, website: '' },
    { ...valido, message: 'x'.repeat(2001) },
    { ...valido, email: 42 },
    'não é um objeto',
  ]) {
    const { response, DB } = await submeter(body);
    assert.equal(response.status, 400, JSON.stringify(body).slice(0, 60));
    assert.equal((await response.json()).accepted, false);
    assert.equal(DB.tabelas.leads.length, 0);
  }
});

test('campos indevidos são recusados', async () => {
  const { response, DB } = await submeter({ ...valido, admin: true });
  assert.equal(response.status, 400);
  assert.equal(DB.tabelas.leads.length, 0);
});

test('content-type errado dá 415 e corpo que não é JSON dá 400', async () => {
  let { response } = await submeter(valido, { headers: { 'Content-Type': 'text/plain' } });
  assert.equal(response.status, 415);
  ({ response } = await submeter('isto não é JSON{'));
  assert.equal(response.status, 400);
});

test('payload excessivo dá 413, anunciado ou real', async () => {
  const grande = { ...valido, message: 'x'.repeat(20 * 1024) };
  const { response, DB } = await submeter(grande);
  assert.equal(response.status, 413);
  assert.equal(DB.tabelas.leads.length, 0);
});

test('honeypot preenchido finge sucesso e não persiste nada', async () => {
  const { response, DB } = await submeter({ ...valido, empresa: 'Empresa Fantasma Lda' });
  assert.equal(response.status, 202);
  assert.equal((await response.json()).accepted, true);
  assert.equal(DB.tabelas.leads.length, 0);
});

test('pedido com Origin de outro sítio é recusado', async () => {
  const { response, DB } = await submeter(valido, { headers: { Origin: 'https://evil.example' } });
  assert.equal(response.status, 403);
  assert.equal(DB.tabelas.leads.length, 0);
  // E a resposta não abre CORS para ninguém.
  assert.equal(response.headers.get('Access-Control-Allow-Origin'), null);
});

test('outros métodos são recusados', async () => {
  const response = onRequest();
  assert.equal(response.status, 405);
});
