// Autorização por membership (BETA-ARCHITECTURE.md §6): com o Access em
// Everyone + OTP, estes testes são obrigatórios antes da primeira loja real.
// Loja A ≠ loja B; um store_id vindo do browser nunca autoriza.

import assert from 'node:assert/strict';
import test from 'node:test';

import { exigirMembership, lojasDoUtilizador } from '../src/autorizacao.js';
import { d1Memoria } from './d1-memoria.js';
import { criarLoja, criarMembership, criarUtilizador } from './helpers.js';

async function cenario() {
  const db = d1Memoria();
  await criarUtilizador(db, { id: 'ana', email: 'ana@a.example' });
  await criarUtilizador(db, { id: 'bruno', email: 'bruno@b.example' });
  await criarUtilizador(db, { id: 'carla', email: 'carla@sem-loja.example' });
  await criarLoja(db, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  await criarLoja(db, { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' });
  await criarMembership(db, { userId: 'ana', storeId: 'loja-a' });
  await criarMembership(db, { userId: 'bruno', storeId: 'loja-b' });
  return db;
}

test('membro acede à própria loja', async () => {
  const db = await cenario();
  const m = await exigirMembership(db, 'ana', 'loja-a');
  assert.equal(m.papel, 'owner');
});

test('membro da loja A não acede à loja B — e a negação não confirma existência', async () => {
  const db = await cenario();
  // A negação é 404, indistinguível de «a loja não existe».
  await assert.rejects(exigirMembership(db, 'ana', 'loja-b'), { estado: 404 });
  await assert.rejects(exigirMembership(db, 'ana', 'loja-inventada'), { estado: 404 });
});

test('utilizador autenticado sem membership nenhuma não vê lojas nem ids', async () => {
  const db = await cenario();
  assert.deepEqual(await lojasDoUtilizador(db, 'carla'), []);
  await assert.rejects(exigirMembership(db, 'carla', 'loja-a'), { estado: 404 });
});

test('a lista de lojas nunca inclui lojas alheias', async () => {
  const db = await cenario();
  const daAna = await lojasDoUtilizador(db, 'ana');
  assert.deepEqual(daAna.map((l) => l.id), ['loja-a']);
  const doBruno = await lojasDoUtilizador(db, 'bruno');
  assert.deepEqual(doBruno.map((l) => l.id), ['loja-b']);
});

test('papel member também passa pela membership', async () => {
  const db = await cenario();
  await criarUtilizador(db, { id: 'daniela', email: 'daniela@a.example' });
  await criarMembership(db, { userId: 'daniela', storeId: 'loja-a', papel: 'member' });
  const m = await exigirMembership(db, 'daniela', 'loja-a');
  assert.equal(m.papel, 'member');
  await assert.rejects(exigirMembership(db, 'daniela', 'loja-b'), { estado: 404 });
});
