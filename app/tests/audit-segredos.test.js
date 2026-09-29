// Audit e segredos: o audit regista ação e alvo, nunca valores; os erros ao
// browser nunca trazem internals. (§3.13 invariantes, §3.16)

import assert from 'node:assert/strict';
import test from 'node:test';

import { registar } from '../src/audit.js';
import { guardarCredencial, keksDeSegredo, lerCredencial } from '../src/cifra.js';
import { ErroHttp, responderErro } from '../src/http.js';
import { REDIGIDO, redigir } from '../src/segredos.js';
import { d1Memoria } from './d1-memoria.js';
import { AGORA, criarLoja, keystoreTeste } from './helpers.js';

const SEGREDO = 'refresh-token-super-secreto-da-loja-xyz';

test('redigir substitui valores de chaves sensíveis, em profundidade', () => {
  const entrada = {
    provider: 'microsoft',
    access_token: SEGREDO,
    nested: { refresh_token: SEGREDO, lista: [{ client_secret: SEGREDO }] },
    conta: 'apoio@loja.example',
  };
  const saida = redigir(entrada);
  assert.equal(saida.access_token, REDIGIDO);
  assert.equal(saida.nested.refresh_token, REDIGIDO);
  assert.equal(saida.nested.lista[0].client_secret, REDIGIDO);
  assert.equal(saida.provider, 'microsoft');
  assert.equal(saida.conta, 'apoio@loja.example');
  // não muta o original
  assert.equal(entrada.access_token, SEGREDO);
  // nada do segredo na serialização
  assert.ok(!JSON.stringify(saida).includes(SEGREDO));
});

test('audit nunca grava o valor de uma credencial', async () => {
  const db = d1Memoria();
  await criarLoja(db, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  await registar(db, {
    storeId: 'loja-a', ator: 'user-1', acao: 'ligar_integracao', alvo: 'microsoft',
    antes: null,
    depois: { estado: 'ligado', refresh_token: SEGREDO, conta: 'apoio@loja.example' },
    agora: AGORA,
  });
  const linha = await db.prepare('SELECT * FROM audit_log').bind().first();
  assert.ok(!JSON.stringify(linha).includes(SEGREDO));
  assert.ok(linha.depois.includes(REDIGIDO));
  assert.ok(linha.depois.includes('ligado'));
});

test('entrega de credencial ao runtime: audit com metadata, nunca valores', async () => {
  const db = d1Memoria();
  await criarLoja(db, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  const keystore = keksDeSegredo(JSON.stringify(keystoreTeste([1])));
  await guardarCredencial(db, keystore, { storeId: 'loja-a', provider: 'microsoft', valor: SEGREDO });
  // O caminho autorizado lê o valor para entregar ao agente…
  const valor = await lerCredencial(db, keystore, 'loja-a', 'microsoft');
  assert.equal(valor, SEGREDO);
  // …e o audit regista a entrega SEM o valor.
  await registar(db, {
    storeId: 'loja-a', ator: 'agent-token-1', acao: 'entrega_credencial',
    alvo: 'microsoft', depois: { expires_at: '2026-09-17T13:00:00Z' }, agora: AGORA,
  });
  const { results } = await db.prepare('SELECT * FROM audit_log').bind().all();
  for (const linha of results) assert.ok(!JSON.stringify(linha).includes(SEGREDO));
});

test('erros ao browser não trazem internals nem segredos', async () => {
  const interna = await responderErro(new Error(`falha com ${SEGREDO} em SQL xyz`)).text();
  assert.ok(!interna.includes(SEGREDO));
  assert.ok(!interna.includes('SQL'));
  const controlada = await responderErro(new ErroHttp(403, 'Sem acesso a esta loja.')).json();
  assert.equal(controlada.erro, 'Sem acesso a esta loja.');
});

test('audit é append-only por desenho: não há função de update nem delete', async () => {
  const modulo = await import('../src/audit.js');
  for (const nome of Object.keys(modulo)) {
    assert.ok(!/apagar|delete|update|remover/i.test(nome), `exportação suspeita: ${nome}`);
  }
});
