import test from 'node:test';
import assert from 'node:assert/strict';
import { onRequestGet as listarLeads, onRequest as leadsOutro } from '../functions/api/admin/leads.js';
import { onRequestGet as obterLead } from '../functions/api/admin/leads/[id].js';
import { onRequestGet as listarOnboardings } from '../functions/api/admin/onboardings.js';
import { onRequestGet as obterOnboarding } from '../functions/api/admin/onboardings/[id].js';
import { onRequestGet as ficheiroOnboarding, onRequest as ficheiroOutro } from '../functions/api/admin/onboardings/[id]/ficheiro.js';
import { fakeD1, RESPOSTAS_COMPLETAS } from './fake-d1.js';

const TOKEN = 'token-de-teste';
const url = caminho => `https://site.example${caminho}`;
const pedido = (caminho, token) =>
  new Request(url(caminho), { headers: token ? { Authorization: `Bearer ${token}` } : {} });

function povoar() {
  const DB = fakeD1();
  DB.tabelas.leads.push(
    { id: 'lead-1', created_at: '2025-01-01T10:00:00.000Z', estado: 'novo', payload: JSON.stringify({ name: 'Ana', email: 'ana@loja.example', website: 'https://loja.example', message: 'segredo comercial', qualificacao: { P: 'R' } }) },
    { id: 'lead-2', created_at: '2025-01-02T10:00:00.000Z', estado: 'novo', payload: JSON.stringify({ name: 'Bruno', email: 'bruno@loja.example', website: 'https://outra.example', message: '' }) },
  );
  DB.tabelas.onboardings.push(
    { id: 'onb-1', created_at: '2025-01-03T10:00:00.000Z', estado: 'recebido', payload: JSON.stringify({ contrato: 2, respostas: RESPOSTAS_COMPLETAS }) },
  );
  return DB;
}

test('sem token ou com token errado, tudo fecha', async () => {
  const DB = povoar();
  for (const request of [pedido('/api/admin/leads'), pedido('/api/admin/leads', 'errado'), pedido('/api/admin/leads', 'Bearer ' + TOKEN)]) {
    const response = await listarLeads({ request, env: { DB, ADMIN_TOKEN: TOKEN } });
    assert.equal(response.status, 401);
  }
  // E sem ADMIN_TOKEN configurado, mesmo o token certo não abre.
  const response = await listarLeads({ request: pedido('/api/admin/leads', TOKEN), env: { DB } });
  assert.equal(response.status, 401);
});

test('listar leads devolve o resumo, não o payload pessoal completo', async () => {
  const DB = povoar();
  const response = await listarLeads({ request: pedido('/api/admin/leads', TOKEN), env: { DB, ADMIN_TOKEN: TOKEN } });
  assert.equal(response.status, 200);
  const { leads } = await response.json();
  assert.equal(leads.length, 2);
  assert.equal(leads[0].id, 'lead-2', 'mais recente primeiro');
  assert.deepEqual(Object.keys(leads[0]), ['id', 'created_at', 'estado', 'name', 'email', 'website']);
});

test('obter um lead devolve o payload completo; inexistente dá 404', async () => {
  const DB = povoar();
  const response = await obterLead({ request: pedido('/api/admin/leads/lead-1', TOKEN), env: { DB, ADMIN_TOKEN: TOKEN }, params: { id: 'lead-1' } });
  assert.equal(response.status, 200);
  const lead = await response.json();
  assert.equal(lead.payload.message, 'segredo comercial');
  assert.deepEqual(lead.payload.qualificacao, { P: 'R' });
  const falta = await obterLead({ request: pedido('/api/admin/leads/nao-existe', TOKEN), env: { DB, ADMIN_TOKEN: TOKEN }, params: { id: 'nao-existe' } });
  assert.equal(falta.status, 404);
});

test('listar e obter onboardings, com resumo da loja', async () => {
  const DB = povoar();
  const lista = await (await listarOnboardings({ request: pedido('/api/admin/onboardings', TOKEN), env: { DB, ADMIN_TOKEN: TOKEN } })).json();
  assert.equal(lista.onboardings.length, 1);
  assert.equal(lista.onboardings[0].nome_loja, 'Loja Prova');
  assert.equal(lista.onboardings[0].website, 'https://loja-prova.example');
  const um = await (await obterOnboarding({ request: pedido('/api/admin/onboardings/onb-1', TOKEN), env: { DB, ADMIN_TOKEN: TOKEN }, params: { id: 'onb-1' } })).json();
  assert.equal(um.payload.contrato, 2);
  assert.equal(um.payload.respostas['onb.nome_loja'], 'Loja Prova');
});

test('o ficheiro é o JSON canónico, descarregável e importável', async () => {
  const DB = povoar();
  const response = await ficheiroOnboarding({ request: pedido('/api/admin/onboardings/onb-1/ficheiro', TOKEN), env: { DB, ADMIN_TOKEN: TOKEN }, params: { id: 'onb-1' } });
  assert.equal(response.status, 200);
  assert.match(response.headers.get('Content-Disposition'), /^attachment; filename="onboarding-onb-1\.json"$/);
  const payload = JSON.parse(await response.text());
  assert.deepEqual(payload, { contrato: 2, respostas: RESPOSTAS_COMPLETAS });
  // Sem token, nem o ficheiro.
  const fechado = await ficheiroOnboarding({ request: pedido('/api/admin/onboardings/onb-1/ficheiro'), env: { DB, ADMIN_TOKEN: TOKEN }, params: { id: 'onb-1' } });
  assert.equal(fechado.status, 401);
});

test('métodos que não GET são recusados nos endpoints administrativos', async () => {
  assert.equal(leadsOutro().status, 405);
  assert.equal(ficheiroOutro().status, 405);
});
