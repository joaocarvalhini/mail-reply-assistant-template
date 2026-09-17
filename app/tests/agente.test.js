// Plano de agente: bearer token, âmbito derivado do token, nunca do corpo.
// O token da loja A nunca alcança a loja B; um HOST_TOKEN não acede a dados
// de loja; um AGENT_TOKEN não recebe trabalho de provisionamento.

import assert from 'node:assert/strict';
import test from 'node:test';

import { autenticarAgente, autenticarHost, validarLojaDeclarada } from '../src/agente.js';
import { d1Memoria } from './d1-memoria.js';
import { criarAgentToken, criarHost, criarLoja, pedidoBearer } from './helpers.js';

async function cenario() {
  const db = d1Memoria();
  await criarLoja(db, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  await criarLoja(db, { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' });
  const tokenA = await criarAgentToken(db, { storeId: 'loja-a' });
  const tokenB = await criarAgentToken(db, { storeId: 'loja-b' });
  const hostToken = await criarHost(db, { id: 'host-1', pool: 'pool-a' });
  return { db, tokenA, tokenB, hostToken };
}

test('a loja deriva-se do token', async () => {
  const { db, tokenA } = await cenario();
  const auth = await autenticarAgente(db, pedidoBearer(tokenA));
  assert.equal(auth.tipo, 'agente');
  assert.equal(auth.storeId, 'loja-a');
});

test('o token da loja A não acede à loja B, mesmo nomeando-a no corpo', async () => {
  const { db, tokenA } = await cenario();
  const auth = await autenticarAgente(db, pedidoBearer(tokenA));
  assert.throws(() => validarLojaDeclarada(auth, 'loja-b'), { estado: 403 });
  assert.equal(validarLojaDeclarada(auth, 'loja-a'), 'loja-a');
  assert.equal(validarLojaDeclarada(auth, null), 'loja-a'); // sem declaração: a do token
});

test('um HOST_TOKEN não é um AGENT_TOKEN', async () => {
  const { db, hostToken } = await cenario();
  await assert.rejects(autenticarAgente(db, pedidoBearer(hostToken)), { estado: 401 });
});

test('um AGENT_TOKEN não é um HOST_TOKEN', async () => {
  const { db, tokenA } = await cenario();
  await assert.rejects(autenticarHost(db, pedidoBearer(tokenA)), { estado: 401 });
});

test('um host nunca nomeia uma loja', async () => {
  const { db, hostToken } = await cenario();
  const auth = await autenticarHost(db, pedidoBearer(hostToken));
  assert.equal(auth.tipo, 'host');
  assert.equal(auth.pool, 'pool-a');
  assert.throws(() => validarLojaDeclarada(auth, 'loja-a'), { estado: 403 });
});

test('token revogado é rejeitado', async () => {
  const { db } = await cenario();
  const revogado = await criarAgentToken(db, { storeId: 'loja-a', revogado: true });
  await assert.rejects(autenticarAgente(db, pedidoBearer(revogado)), { estado: 401 });
});

test('token desconhecido ou em falta é rejeitado', async () => {
  const { db } = await cenario();
  await assert.rejects(autenticarAgente(db, pedidoBearer('inventado')), { estado: 401 });
  await assert.rejects(
    autenticarAgente(db, new Request('https://agente.exemplo/v1/estado')),
    { estado: 401 },
  );
});

test('o host fica com visto_em atualizado a cada autenticação', async () => {
  const { db, hostToken } = await cenario();
  const agora = new Date('2026-09-17T15:00:00Z');
  await autenticarHost(db, pedidoBearer(hostToken), agora);
  const host = await db.prepare('SELECT visto_em FROM hosts WHERE id = ?').bind('host-1').first();
  assert.equal(host.visto_em, agora.toISOString());
});
