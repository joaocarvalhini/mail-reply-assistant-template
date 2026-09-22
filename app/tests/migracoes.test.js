// Migrations da APP D1: aplicam numa base vazia, são idempotentes, e a
// re-aplicação não corrompe estado.

import assert from 'node:assert/strict';
import test from 'node:test';

import { aplicarMigracoes, d1Memoria } from './d1-memoria.js';
import { AGORA, criarLoja } from './helpers.js';

const TABELAS = [
  'users', 'stores', 'memberships', 'claims', 'hosts', 'agent_tokens',
  'provisioning_jobs', 'commands', 'store_credentials', 'integrations',
  'desired_config_revisions', 'knowledge_versions', 'audit_log', 'usage_ledger',
];

test('aplicam numa base vazia e criam todos os domínios M0', async () => {
  const { sqlite } = d1Memoria();
  const nomes = sqlite.prepare("SELECT name FROM sqlite_master WHERE type = 'table'").all()
    .map((r) => r.name);
  for (const tabela of TABELAS) assert.ok(nomes.includes(tabela), `falta ${tabela}`);
});

test('re-aplicação é idempotente e não corrompe estado', async () => {
  const db = d1Memoria();
  await criarLoja(db, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  aplicarMigracoes(db.sqlite); // segunda passagem
  aplicarMigracoes(db.sqlite); // terceira, por via das dúvidas
  const loja = await db.prepare('SELECT id, nome FROM stores WHERE id = ?').bind('loja-a').first();
  assert.equal(loja.nome, 'Loja A');
});

test('usage_ledger é por loja com seq monotónica e vocabulário fechado', async () => {
  const db = d1Memoria();
  await criarLoja(db, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  await db.prepare(
    `INSERT INTO usage_ledger (store_id, seq, tipo, montante_micros, moeda_comercial, ator, em)
     VALUES ('loja-a', 1, 'CREDIT', 10000000, 'USD', 'operador', ?)`,
  ).bind(AGORA.toISOString()).run();
  // tipo fora do vocabulário é recusado pela CHECK constraint
  await assert.rejects(
    db.prepare(
      `INSERT INTO usage_ledger (store_id, seq, tipo, montante_micros, moeda_comercial, ator, em)
       VALUES ('loja-a', 2, 'SAQUE', 1000000, 'USD', 'operador', ?)`,
    ).bind(AGORA.toISOString()).run(),
  );
});

test('uma lease tem uma só RESERVE, um só SETTLE e um só RELEASE', async () => {
  const db = d1Memoria();
  await criarLoja(db, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  let seq = 0;
  const inserir = (tipo) => db.prepare(
    `INSERT INTO usage_ledger (store_id, seq, tipo, montante_micros, moeda_comercial, lease_seq, ator, em)
     VALUES ('loja-a', ?, ?, 1000000, 'USD', 7, 'cp', ?)`,
  ).bind(++seq, tipo, AGORA.toISOString()).run();
  for (const tipo of ['RESERVE', 'SETTLE', 'RELEASE']) {
    await inserir(tipo);
    // O segundo evento do mesmo tipo para a mesma lease é recusado pelo
    // índice único parcial — o backstop das corridas de emissão/liquidação.
    await assert.rejects(inserir(tipo));
  }
});

test('claims e tokens guardam hash, nunca o valor', async () => {
  const { sqlite } = d1Memoria();
  const colunas = (t) => sqlite.prepare(`PRAGMA table_info(${t})`).all().map((c) => c.name);
  assert.ok(colunas('claims').includes('token_hash'));
  assert.ok(!colunas('claims').includes('token'));
  assert.ok(colunas('agent_tokens').includes('token_hash'));
  assert.ok(!colunas('agent_tokens').includes('token'));
  assert.ok(colunas('hosts').includes('token_hash'));
});

test('store_credentials não tem coluna de valor em claro', async () => {
  const { sqlite } = d1Memoria();
  const colunas = sqlite.prepare('PRAGMA table_info(store_credentials)').all().map((c) => c.name);
  for (const proibida of ['valor', 'token', 'refresh_token', 'access_token', 'secret']) {
    assert.ok(!colunas.includes(proibida), `coluna proibida: ${proibida}`);
  }
  for (const exigida of ['ciphertext', 'iv', 'wrapped_dek', 'wrapped_dek_iv', 'kek_version']) {
    assert.ok(colunas.includes(exigida), `falta ${exigida}`);
  }
});

test('comandos e provisioning jobs partilham o vocabulário de estados', async () => {
  const db = d1Memoria();
  await criarLoja(db, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  await db.prepare(
    `INSERT INTO commands (id, store_id, type, state, created_at, expires_at)
     VALUES ('cmd-1', 'loja-a', 'pausar', 'pending', ?, ?)`,
  ).bind(AGORA.toISOString(), AGORA.toISOString()).run();
  await assert.rejects(
    db.prepare(
      `INSERT INTO commands (id, store_id, type, state, created_at, expires_at)
       VALUES ('cmd-2', 'loja-a', 'pausar', 'a_meio', ?, ?)`,
    ).bind(AGORA.toISOString(), AGORA.toISOString()).run(),
  );
});

test('o nome de um host é único: o registo repetido falha no INSERT', async () => {
  const db = d1Memoria();
  const inserir = (id) => db.prepare(
    `INSERT INTO hosts (id, nome, pool, token_hash, criado_em)
     VALUES (?, 'beta-1', 'beta', ?, ?)`,
  ).bind(id, `hash-${id}`, AGORA.toISOString()).run();
  await inserir('host-1');
  // O segundo registo para o mesmo nome é recusado pelo índice único — é o
  // que impede hosts operacionais duplicados (scripts/registar-host.mjs só
  // imprime o token quando o INSERT é confirmado).
  await assert.rejects(inserir('host-2'));
});

test('provisioning jobs têm o recuo entre tentativas, distinto do TTL', async () => {
  const { sqlite } = d1Memoria();
  const colunas = sqlite.prepare('PRAGMA table_info(provisioning_jobs)').all()
    .map((c) => c.name);
  assert.ok(colunas.includes('available_at'));
});
