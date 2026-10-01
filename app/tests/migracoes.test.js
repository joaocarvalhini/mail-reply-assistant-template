// Migrations da APP D1: aplicam numa base vazia e a re-aplicação não corrompe
// estado. A re-aplicação é tolerada SÓ pelo runner da suite (o «duplicate
// column name» dos ALTER TABLE é engolido em tests/d1-memoria.js); sob
// execução SQL estrita as migrations NÃO são idempotentes — em produção é o
// registo em d1_migrations que impede a re-aplicação, não o SQL.

import assert from 'node:assert/strict';
import test from 'node:test';
import { DatabaseSync } from 'node:sqlite';
import { basename } from 'node:path';

import {
  aplicarFicheiroEstrito, aplicarMigracoes, d1Memoria, ficheiroMigracao, ficheirosMigracao,
} from './d1-memoria.js';
import { AGORA, criarLoja } from './helpers.js';

const TABELAS = [
  'users', 'stores', 'memberships', 'claims', 'hosts', 'agent_tokens',
  'provisioning_jobs', 'commands', 'store_credentials', 'integrations',
  'desired_config_revisions', 'knowledge_versions', 'audit_log', 'usage_ledger',
  'store_runtime_state',
];

// O wrangler aplica as migrations pela ordem do nome e regista-as pelo nome
// em d1_migrations. Um número repetido (dois `0005_*`) tinha ordem decidida
// pelo sufixo, e um buraco na sequência é o sinal de uma migration perdida
// num merge — nos dois casos a lista remota deixava de ser comparável com o
// repositório no deploy (app/README.md, «Deploy do plano de agente»).
test('M2-D: a numeração das migrations é contígua, única e começa em 0001', () => {
  const nomes = ficheirosMigracao().map((f) => basename(f));
  const numeros = nomes.map((nome) => {
    const correspondencia = /^(\d{4})_[a-z0-9_]+\.sql$/.exec(nome);
    assert.ok(correspondencia, `nome de migration fora da convenção NNNN_nome.sql: ${nome}`);
    return Number(correspondencia[1]);
  });
  assert.deepEqual(numeros, numeros.map((_, i) => i + 1), nomes.join(', '));
  // O conjunto que o M2-D espera na APP D1 real — o freeze do M2-E.
  assert.deepEqual(nomes.slice(0, 5), [
    '0001_schema.sql', '0002_provisioning_retry.sql', '0003_claim_nonce.sql',
    '0004_store_runtime_state.sql', '0005_command_attempts.sql',
  ]);
});

// ── 0006 — a pausa real na projeção (M2-F) ───────────────────────────────

test('a 0006 acrescenta pausada à projeção no upgrade estrito, NULL nas linhas existentes', () => {
  const sqlite = new DatabaseSync(':memory:');
  sqlite.exec('PRAGMA foreign_keys = ON');
  const ficheiros = ficheirosMigracao();
  for (const f of ficheiros.filter((x) => basename(x) < '0006')) aplicarFicheiroEstrito(sqlite, f);
  sqlite.prepare("INSERT INTO stores (id, slug, nome, criado_em) VALUES ('loja-a', 'loja-a', 'A', ?)")
    .run(AGORA.toISOString());
  sqlite.prepare(
    `INSERT INTO store_runtime_state
       (store_id, contrato, situacao_em, reportado_em, estado, saude, regime, dry_run)
     VALUES ('loja-a', 'situacao/1', ?, ?, 'ok', 'ok', 'ensaio', 1)`,
  ).run(AGORA.toISOString(), AGORA.toISOString());
  aplicarFicheiroEstrito(sqlite, ficheiroMigracao('0006_runtime_pausada.sql'));
  const linha = sqlite.prepare('SELECT estado, pausada FROM store_runtime_state').get();
  assert.equal(linha.estado, 'ok');
  // Desconhecido até o host M2-F reportar — nunca «não pausada» por omissão.
  assert.equal(linha.pausada, null);
  assert.throws(() => aplicarFicheiroEstrito(sqlite, ficheiroMigracao('0006_runtime_pausada.sql')),
    /duplicate column name/i);
});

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

// ── MEDIUM-1 — a migration 0002 falha limpa, com semântica ESTRITA ──────────
//
// O runner de produção não engole «duplicate column name»: se a 0002 falhar a
// meio, a reexecução tem de funcionar sem SQL manual. Estes testes aplicam a
// 0002 com aplicarFicheiroEstrito (qualquer erro aborta) sobre bases montadas
// à mão, cenário a cenário.

const M0001 = ficheiroMigracao('0001_schema.sql');
const M0002 = ficheiroMigracao('0002_provisioning_retry.sql');
const M0003 = ficheiroMigracao('0003_claim_nonce.sql');

function baseApenas0001() {
  const sqlite = new DatabaseSync(':memory:');
  aplicarFicheiroEstrito(sqlite, M0001);
  return sqlite;
}

const temColuna = (sqlite, tabela, coluna) =>
  sqlite.prepare(`PRAGMA table_info(${tabela})`).all().some((c) => c.name === coluna);
const temIndice = (sqlite, nome) => sqlite.prepare(
  "SELECT name FROM sqlite_master WHERE type = 'index' AND name = ?",
).get(nome) !== undefined;

test('MEDIUM-1 A: base 0001 normal — o upgrade estrito funciona', () => {
  const sqlite = baseApenas0001();
  aplicarFicheiroEstrito(sqlite, M0002);
  assert.ok(temIndice(sqlite, 'idx_hosts_nome'));
  assert.ok(temColuna(sqlite, 'provisioning_jobs', 'available_at'));
});

test('MEDIUM-1 B: hosts.nome duplicado — a migration falha limpa, sem available_at', () => {
  const sqlite = baseApenas0001();
  const inserir = (id) => sqlite.prepare(
    `INSERT INTO hosts (id, nome, pool, token_hash, criado_em)
     VALUES (?, 'beta-1', 'beta', ?, ?)`,
  ).run(id, `hash-${id}`, AGORA.toISOString());
  inserir('host-1');
  inserir('host-2'); // duplicado, ainda permitido sem o índice

  assert.throws(() => aplicarFicheiroEstrito(sqlite, M0002));
  // O estado ficou exactamente como antes da migration: o índice único é a
  // primeira statement, por isso available_at NUNCA chegou a ser criado.
  assert.ok(!temColuna(sqlite, 'provisioning_jobs', 'available_at'));
  assert.ok(!temIndice(sqlite, 'idx_hosts_nome'));
});

test('MEDIUM-1 C/D: corrigidos os duplicados, a reexecução completa sem SQL manual', () => {
  const sqlite = baseApenas0001();
  const inserir = (id) => sqlite.prepare(
    `INSERT INTO hosts (id, nome, pool, token_hash, criado_em)
     VALUES (?, 'beta-1', 'beta', ?, ?)`,
  ).run(id, `hash-${id}`, AGORA.toISOString());
  inserir('host-1');
  inserir('host-2');
  assert.throws(() => aplicarFicheiroEstrito(sqlite, M0002));

  sqlite.prepare('UPDATE hosts SET nome = ? WHERE id = ?').run('beta-2', 'host-2');
  aplicarFicheiroEstrito(sqlite, M0002); // reexecução: funciona de primeira
  assert.ok(temIndice(sqlite, 'idx_hosts_nome'));
  assert.ok(temColuna(sqlite, 'provisioning_jobs', 'available_at'));
  // E a unicidade fica efectiva daqui em diante.
  assert.throws(() => inserir('host-3'));
});

test('MEDIUM-1 E: base nova — o schema final está completo e correcto', () => {
  const { sqlite } = d1Memoria();
  assert.ok(temIndice(sqlite, 'idx_hosts_nome'));
  assert.ok(temColuna(sqlite, 'provisioning_jobs', 'available_at'));
});

// ── 0003 — claim_nonce: identidade oficial da tentativa de claim ────────────

test('a 0003 acrescenta claim_nonce a provisioning_jobs no upgrade estrito', () => {
  const sqlite = baseApenas0001();
  aplicarFicheiroEstrito(sqlite, M0002);
  aplicarFicheiroEstrito(sqlite, M0003);
  assert.ok(temColuna(sqlite, 'provisioning_jobs', 'claim_nonce'));
});

test('a 0003 NÃO é idempotente sob execução SQL estrita — «duplicate column» na re-aplicação', () => {
  const sqlite = baseApenas0001();
  aplicarFicheiroEstrito(sqlite, M0002);
  aplicarFicheiroEstrito(sqlite, M0003);
  // ALTER TABLE ADD COLUMN não tem IF NOT EXISTS: a re-aplicação manual
  // FALHA. É segura operacionalmente porque o runner real (wrangler) não
  // re-aplica migrations já registadas em d1_migrations — não porque o SQL
  // seja reexecutável. Ordem de deploy obrigatória no runbook do README:
  // migration primeiro, código que referencia claim_nonce depois.
  assert.throws(() => aplicarFicheiroEstrito(sqlite, M0003), /duplicate column name/i);
});

// ── 0004 — store_runtime_state: projeção da realidade reportada (M2-E) ─────

const M0004 = ficheiroMigracao('0004_store_runtime_state.sql');

test('a 0004 cria store_runtime_state no upgrade estrito, e é idempotente sob SQL estrito', () => {
  const sqlite = baseApenas0001();
  aplicarFicheiroEstrito(sqlite, M0002);
  aplicarFicheiroEstrito(sqlite, M0003);
  aplicarFicheiroEstrito(sqlite, M0004);
  assert.ok(temColuna(sqlite, 'store_runtime_state', 'situacao_em'));
  // CREATE TABLE IF NOT EXISTS: ao contrário da 0002/0003, re-aplicar não falha.
  aplicarFicheiroEstrito(sqlite, M0004);
});

test('store_runtime_state guarda só a projeção: sem caixa, erros livres nem tokens', () => {
  const { sqlite } = d1Memoria();
  const colunas = sqlite.prepare('PRAGMA table_info(store_runtime_state)').all().map((c) => c.name);
  assert.deepEqual(colunas.sort(), [
    'contrato', 'dry_run', 'estado', 'pausada', 'regime', 'reportado_em', 'saude',
    'situacao_em', 'store_id', 'ultima_passagem',
  ]);
});

test('store_runtime_state: uma linha por loja, vocabulários fechados, loja tem de existir', async () => {
  const db = d1Memoria();
  await criarLoja(db, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  const inserir = (storeId, { contrato = 'situacao/1', saude = 'ok', regime = 'ensaio', dryRun = 1 } = {}) =>
    db.prepare(
      `INSERT INTO store_runtime_state
         (store_id, contrato, situacao_em, reportado_em, estado, saude, regime, dry_run)
       VALUES (?, ?, ?, ?, 'ok', ?, ?, ?)`,
    ).bind(storeId, contrato, AGORA.toISOString(), AGORA.toISOString(), saude, regime, dryRun).run();
  await inserir('loja-a');
  await assert.rejects(inserir('loja-a'));                        // uma linha por loja
  await db.prepare('DELETE FROM store_runtime_state').run();
  await assert.rejects(inserir('loja-inexistente'));             // FK para stores
  await assert.rejects(inserir('loja-a', { contrato: 'situacao/2' }));
  await assert.rejects(inserir('loja-a', { saude: 'boa' }));
  await assert.rejects(inserir('loja-a', { regime: 'autonomo' }));
  await assert.rejects(inserir('loja-a', { dryRun: 2 }));
  // M2-F: pausada é 0, 1 ou NULL (host sem relato de pausa) — mais nada.
  await inserir('loja-a');
  const pausar = (valor) => db.prepare('UPDATE store_runtime_state SET pausada = ? WHERE store_id = ?')
    .bind(valor, 'loja-a').run();
  await pausar(1);
  await pausar(0);
  await pausar(null);
  await assert.rejects(pausar(2));
});

// ── 0005 — tentativas de entrega de comandos (M2-E command gate) ─────────

const M0005 = ficheiroMigracao('0005_command_attempts.sql');

function baseAte0004() {
  const sqlite = baseApenas0001();
  for (const m of [M0002, M0003, M0004]) aplicarFicheiroEstrito(sqlite, m);
  return sqlite;
}

test('a 0005 acrescenta claim_nonce, lease_expires_at, available_at e queue_seq no upgrade estrito', () => {
  const sqlite = baseAte0004();
  aplicarFicheiroEstrito(sqlite, M0005);
  for (const coluna of ['claim_nonce', 'lease_expires_at', 'available_at', 'queue_seq']) {
    assert.ok(temColuna(sqlite, 'commands', coluna), `falta ${coluna}`);
  }
  assert.ok(temIndice(sqlite, 'idx_commands_fila'));
  assert.ok(temIndice(sqlite, 'idx_commands_queue_seq'));
  const unico = sqlite.prepare("PRAGMA index_list('commands')").all()
    .find((i) => i.name === 'idx_commands_queue_seq');
  assert.equal(unico.unique, 1);
  // expires_at continua lá, com o seu único significado (TTL do comando).
  assert.ok(temColuna(sqlite, 'commands', 'expires_at'));
});

test('a 0005 preserva comandos existentes: sem tentativa nova, com ordem de fila atribuída', () => {
  const sqlite = baseAte0004();
  sqlite.prepare("INSERT INTO stores (id, slug, nome, criado_em) VALUES ('loja-a', 'loja-a', 'A', ?)")
    .run(AGORA.toISOString());
  sqlite.prepare(
    `INSERT INTO commands (id, store_id, type, state, created_at, expires_at)
     VALUES ('cmd-1', 'loja-a', 'teste', 'pending', ?, ?)`,
  ).run(AGORA.toISOString(), AGORA.toISOString());
  aplicarFicheiroEstrito(sqlite, M0005);
  const linha = sqlite.prepare('SELECT * FROM commands WHERE id = ?').get('cmd-1');
  assert.equal(linha.state, 'pending');
  assert.equal(linha.claim_nonce, null);
  assert.equal(linha.lease_expires_at, null);
  assert.equal(linha.available_at, null);
  assert.equal(linha.queue_seq, 1);
});

test('a 0005 atribui às linhas existentes uma ordem de fila total (created_at; desempate só na migração)', () => {
  const sqlite = baseAte0004();
  sqlite.prepare("INSERT INTO stores (id, slug, nome, criado_em) VALUES ('loja-a', 'loja-a', 'A', ?)")
    .run(AGORA.toISOString());
  const inserir = (id, minutosDepois) => sqlite.prepare(
    `INSERT INTO commands (id, store_id, type, state, created_at, expires_at)
     VALUES (?, 'loja-a', 'teste', 'pending', ?, ?)`,
  ).run(id, new Date(AGORA.getTime() + minutosDepois * 60_000).toISOString(), AGORA.toISOString());
  inserir('tarde', 10);
  inserir('cedo', 0);
  inserir('cedo-empate', 0);
  aplicarFicheiroEstrito(sqlite, M0005);
  const ordem = sqlite.prepare('SELECT id, queue_seq FROM commands ORDER BY queue_seq').all()
    .map((l) => [l.id, l.queue_seq]);
  assert.deepEqual(ordem, [['cedo', 1], ['cedo-empate', 2], ['tarde', 3]]);
});

test('a 0005 deixa um running legado recuperável: a lease passa a ter terminado no início da tentativa', () => {
  const sqlite = baseAte0004();
  sqlite.prepare("INSERT INTO stores (id, slug, nome, criado_em) VALUES ('loja-a', 'loja-a', 'A', ?)")
    .run(AGORA.toISOString());
  const inserir = (id, iniciado) => sqlite.prepare(
    `INSERT INTO commands (id, store_id, type, state, attempts, created_at, started_at, expires_at)
     VALUES (?, 'loja-a', 'teste', 'running', 1, ?, ?, ?)`,
  ).run(id, AGORA.toISOString(), iniciado, AGORA.toISOString());
  inserir('com-inicio', '2026-09-17T11:30:00.000Z');
  inserir('sem-inicio', null);
  aplicarFicheiroEstrito(sqlite, M0005);
  const lease = (id) => sqlite.prepare('SELECT lease_expires_at FROM commands WHERE id = ?')
    .get(id).lease_expires_at;
  assert.equal(lease('com-inicio'), '2026-09-17T11:30:00.000Z');
  assert.equal(lease('sem-inicio'), AGORA.toISOString());
  // Nenhum running fica sem lease depois do upgrade.
  assert.equal(sqlite.prepare(
    "SELECT COUNT(*) AS n FROM commands WHERE state = 'running' AND lease_expires_at IS NULL",
  ).get().n, 0);
});

test('a 0005 NÃO é idempotente sob execução SQL estrita — «duplicate column» na re-aplicação', () => {
  const sqlite = baseAte0004();
  aplicarFicheiroEstrito(sqlite, M0005);
  // Como a 0003: segura porque o wrangler não re-aplica migrations registadas.
  assert.throws(() => aplicarFicheiroEstrito(sqlite, M0005), /duplicate column name/i);
});

test('a re-aplicação tolerada da suite mantém o schema (só o runner de testes tolera o duplicado)', () => {
  const { sqlite } = d1Memoria();
  assert.ok(temColuna(sqlite, 'provisioning_jobs', 'claim_nonce'));
  aplicarMigracoes(sqlite); // re-aplicação: «duplicate column name» é tolerado SÓ aqui
  assert.ok(temColuna(sqlite, 'provisioning_jobs', 'claim_nonce'));
});
