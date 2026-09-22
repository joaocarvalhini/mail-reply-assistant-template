// Criação do provisioning job pelo control plane (§7.2, §5). M1 cria o job e
// mais nada: quem o executa é o `provisionador.py`, e isso é M2.
//
// O agent token nunca é persistido em claro: na `agent_tokens` fica o hash e
// no payload do job fica o envelope cifrado de §3.13. Os testes abaixo não se
// contentam com inspecionar o objeto antes do INSERT — procuram o valor bruto
// na base depois de gravada.

import assert from 'node:assert/strict';
import test from 'node:test';

import { autenticarAgente, hashDeToken } from '../src/agente.js';
import { ErroCifra, keksDeSegredo } from '../src/cifra.js';
import {
  POOL_PADRAO, TIPO_PROVISIONAR, TTL_JOB_DIAS, VERSAO_PAYLOAD,
  criarJobDeProvisionamento, decifrarAgentToken, jobDeProvisionamento,
} from '../src/provisioning.js';
import { d1Memoria } from './d1-memoria.js';
import { AGORA, criarLoja, criarUtilizador, keystoreTeste, pedidoBearer } from './helpers.js';

const LOJA = { id: 'loja-a', slug: 'ceramica-do-norte', nome: 'Cerâmica do Norte' };
const OUTRA = { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' };

const keystoreDe = (versoes = [1]) => keksDeSegredo(JSON.stringify(keystoreTeste(versoes)));

async function cenario() {
  const db = d1Memoria();
  await criarUtilizador(db, { id: 'user-ana', email: 'ana@loja.example' });
  await criarLoja(db, LOJA);
  await criarLoja(db, OUTRA);
  return db;
}

const criar = (db, { keystore = keystoreDe(), loja = LOJA } = {}) =>
  criarJobDeProvisionamento(db, {
    loja, desiredRevision: 1, ator: 'user-ana', keystore, agora: AGORA,
  });

// Sempre lido da BASE, nunca do objeto que foi para o INSERT. Com histórico
// de recuperações, é o payload do job MAIS RECENTE.
async function payloadGravado(db, storeId = LOJA.id) {
  const { payload } = await db.prepare(
    'SELECT payload FROM provisioning_jobs WHERE store_id = ? ORDER BY rowid DESC LIMIT 1',
  ).bind(storeId).first();
  return JSON.parse(payload);
}

test('o passo Loja concluído cria o job, no vocabulário de estados de §5', async () => {
  const db = await cenario();
  const { estado, job } = await criar(db);

  assert.equal(estado, 'criado');
  assert.equal(job.store_id, LOJA.id);
  assert.equal(job.tipo, TIPO_PROVISIONAR);
  assert.equal(job.estado, 'pending');
  assert.equal(job.pool, POOL_PADRAO);
  assert.equal(job.desired_revision, 1);
  assert.equal(job.passo, null);
  assert.equal(
    Date.parse(job.expires_at) - Date.parse(job.created_at),
    TTL_JOB_DIAS * 24 * 60 * 60 * 1000,
  );
});

// §7.2: um host nunca nomeia uma loja; uma loja nunca nomeia um host.
test('o job nasce sem host: quem o reclama é o host, do seu pool', async () => {
  const db = await cenario();
  const { job } = await criar(db);
  assert.equal(job.host_id, null);
  const payload = await payloadGravado(db);
  assert.ok(!('host' in payload) && !('host_id' in payload));
});

test('o payload traz o material de arranque da loja, com a credencial em envelope', async () => {
  const db = await cenario();
  await criar(db);
  const payload = await payloadGravado(db);

  assert.equal(payload.versao, VERSAO_PAYLOAD);
  assert.equal(payload.slug, LOJA.slug);
  assert.equal(payload.nome, LOJA.nome);
  assert.equal(payload.desired_revision, 1);
  // O campo com o valor em claro deixou de existir.
  assert.equal(payload.agent_token, undefined);
  const envelope = payload.agent_token_envelope;
  for (const campo of ['ciphertext', 'iv', 'wrapped_dek', 'wrapped_dek_iv']) {
    assert.equal(typeof envelope[campo], 'string', campo);
    assert.ok(envelope[campo].length > 0, campo);
  }
  assert.equal(envelope.kek_version, 1);
});

// ── O token bruto não existe em lado nenhum da base ─────────────────────────

test('o token em claro não aparece em nenhuma coluna da APP D1', async () => {
  const db = await cenario();
  const keystore = keystoreDe();
  await criar(db, { keystore });
  const token = await decifrarAgentToken(keystore, LOJA.id, await payloadGravado(db));
  assert.ok(token.length >= 40); // 256 bits em base64url

  // Varre TODAS as colunas de texto de TODAS as tabelas, já gravadas.
  const { results: tabelas } = await db.prepare(
    "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'",
  ).bind().all();
  const encontrado = [];
  for (const { name: tabela } of tabelas) {
    const { results: colunas } = await db.prepare(`PRAGMA table_info(${tabela})`).bind().all();
    for (const coluna of colunas) {
      const { n } = await db.prepare(
        `SELECT COUNT(*) AS n FROM ${tabela} WHERE CAST(${coluna.name} AS TEXT) LIKE ?`,
      ).bind(`%${token}%`).first();
      if (n > 0) encontrado.push(`${tabela}.${coluna.name}`);
    }
  }
  assert.deepEqual(encontrado, [], `token em claro encontrado em: ${encontrado.join(', ')}`);
});

test('o hash continua em agent_tokens, e é o do token cifrado no payload', async () => {
  const db = await cenario();
  const keystore = keystoreDe();
  await criar(db, { keystore });
  const token = await decifrarAgentToken(keystore, LOJA.id, await payloadGravado(db));

  const linha = await db.prepare('SELECT * FROM agent_tokens WHERE store_id = ?')
    .bind(LOJA.id).first();
  assert.equal(linha.token_hash, await hashDeToken(token));
  assert.notEqual(linha.token_hash, token);
  assert.equal(linha.revogado_em, null);

  // E é esse token que autentica a loja certa no plano de agente.
  const autenticacao = await autenticarAgente(db, pedidoBearer(token));
  assert.deepEqual(
    { tipo: autenticacao.tipo, storeId: autenticacao.storeId },
    { tipo: 'agente', storeId: LOJA.id },
  );
});

test('o job devolvido ao dashboard não traz o payload', async () => {
  const db = await cenario();
  const { job } = await criar(db);
  assert.equal(job.payload, undefined);
  assert.deepEqual(
    Object.keys(job).sort(),
    ['created_at', 'desired_revision', 'estado', 'expires_at', 'host_id', 'id', 'last_error',
      'passo', 'pool', 'store_id', 'tipo'],
  );
});

// ── Propriedades do envelope ────────────────────────────────────────────────

test('o envelope só decifra com a KEK certa e para a loja certa', async () => {
  const db = await cenario();
  const keystore = keystoreDe();
  await criar(db, { keystore });
  const payload = await payloadGravado(db);

  // KEK de outra plataforma.
  await assert.rejects(decifrarAgentToken(keystoreDe(), LOJA.id, payload), ErroCifra);
  // Envelope transplantado para outra loja: o AAD é `agent-token:<store_id>`.
  await assert.rejects(decifrarAgentToken(keystore, OUTRA.id, payload), ErroCifra);
  // Ciphertext adulterado.
  const adulterado = {
    ...payload,
    agent_token_envelope: { ...payload.agent_token_envelope, ciphertext: 'AAAA' },
  };
  await assert.rejects(decifrarAgentToken(keystore, LOJA.id, adulterado), ErroCifra);
});

test('cada loja tem a sua DEK: dois jobs não partilham envelope', async () => {
  const db = await cenario();
  const keystore = keystoreDe();
  await criar(db, { keystore });
  await criar(db, { keystore, loja: OUTRA });

  const a = (await payloadGravado(db, LOJA.id)).agent_token_envelope;
  const b = (await payloadGravado(db, OUTRA.id)).agent_token_envelope;
  assert.notEqual(a.ciphertext, b.ciphertext);
  assert.notEqual(a.wrapped_dek, b.wrapped_dek);
  assert.notEqual(
    await decifrarAgentToken(keystore, LOJA.id, await payloadGravado(db, LOJA.id)),
    await decifrarAgentToken(keystore, OUTRA.id, await payloadGravado(db, OUTRA.id)),
  );
});

test('a kek_version viaja no envelope: rodar a KEK não invalida jobs antigos', async () => {
  const db = await cenario();
  const mapa = keystoreTeste([1]);
  await criar(db, { keystore: keksDeSegredo(JSON.stringify(mapa)) });
  const payload = await payloadGravado(db);
  assert.equal(payload.agent_token_envelope.kek_version, 1);

  // Keystore com a versão 2 acrescentada: a 1 continua lá, o job continua legível.
  const rodado = keksDeSegredo(JSON.stringify({ ...mapa, ...keystoreTeste([2]) }));
  assert.equal(rodado.versaoAtual, 2);
  const token = await decifrarAgentToken(rodado, LOJA.id, payload);
  const linha = await db.prepare('SELECT token_hash FROM agent_tokens WHERE store_id = ?')
    .bind(LOJA.id).first();
  assert.equal(linha.token_hash, await hashDeToken(token));
});

// ── Falhas de cifra: nada persistido ────────────────────────────────────────

test('sem keystore não há job, não há token e não há plaintext', async () => {
  const db = await cenario();
  // Direto, sem o helper: o default dele mascararia o keystore em falta.
  for (const keystore of [undefined, null, { keks: new Map(), versaoAtual: 0 }]) {
    await assert.rejects(criarJobDeProvisionamento(db, {
      loja: LOJA, desiredRevision: 1, ator: 'user-ana', keystore, agora: AGORA,
    }), { estado: 500 });
  }
  const jobs = await db.prepare('SELECT COUNT(*) AS n FROM provisioning_jobs').bind().first();
  const tokens = await db.prepare('SELECT COUNT(*) AS n FROM agent_tokens').bind().first();
  assert.equal(jobs.n, 0);
  assert.equal(tokens.n, 0);
});

test('keystore inválido é recusado antes de qualquer escrita', async () => {
  const db = await cenario();
  assert.throws(() => keksDeSegredo('{"1": "curta-demais"}'), { estado: 500 });
  assert.throws(() => keksDeSegredo('não é json'), { estado: 500 });
  assert.throws(() => keksDeSegredo('{}'), { estado: 500 });

  // Uma KEK que existe mas não é a versão atual: a cifra falha e nada fica.
  const partido = { keks: new Map([[1, new Uint8Array(32)]]), versaoAtual: 7 };
  await assert.rejects(criar(db, { keystore: partido }), { estado: 500 });
  const jobs = await db.prepare('SELECT COUNT(*) AS n FROM provisioning_jobs').bind().first();
  assert.equal(jobs.n, 0);
});

// ── Criação única, inalterada ───────────────────────────────────────────────

test('o job é criado uma só vez, e o token não se multiplica', async () => {
  const db = await cenario();
  const keystore = keystoreDe();
  const primeira = await criar(db, { keystore });
  const segunda = await criar(db, { keystore });

  assert.equal(primeira.estado, 'criado');
  assert.equal(segunda.estado, 'ja_existia');
  assert.equal(segunda.job.id, primeira.job.id);
  const jobs = await db.prepare('SELECT COUNT(*) AS n FROM provisioning_jobs').bind().first();
  assert.equal(jobs.n, 1);
  const tokens = await db.prepare('SELECT COUNT(*) AS n FROM agent_tokens').bind().first();
  assert.equal(tokens.n, 1);
  // E o envelope continua a ser o da primeira: nenhuma credencial órfã nova.
  const token = await decifrarAgentToken(keystore, LOJA.id, await payloadGravado(db));
  const linha = await db.prepare('SELECT token_hash FROM agent_tokens WHERE store_id = ?')
    .bind(LOJA.id).first();
  assert.equal(linha.token_hash, await hashDeToken(token));
});

// A guarda vive na statement, não numa leitura anterior: quem chega dentro da
// janela grava zero linhas em vez de criar um segundo job.
test('conclusão que perde a corrida não cria um segundo job nem um segundo token', async () => {
  const db = await cenario();
  const keystore = keystoreDe();
  let interferiu = false;
  const dbEmCorrida = {
    ...db,
    async batch(statements) {
      if (!interferiu) {
        interferiu = true;
        assert.equal((await criar(db, { keystore })).estado, 'criado');
      }
      return db.batch(statements);
    },
  };

  const perdedora = await criarJobDeProvisionamento(dbEmCorrida, {
    loja: LOJA, desiredRevision: 1, ator: 'user-ana', keystore, agora: AGORA,
  });
  assert.ok(interferiu);
  assert.equal(perdedora.estado, 'ja_existia');
  const jobs = await db.prepare('SELECT COUNT(*) AS n FROM provisioning_jobs').bind().first();
  assert.equal(jobs.n, 1);
  const tokens = await db.prepare('SELECT COUNT(*) AS n FROM agent_tokens').bind().first();
  assert.equal(tokens.n, 1);
});

test('a criação do job entra no audit, sem o token e sem o envelope', async () => {
  const db = await cenario();
  const keystore = keystoreDe();
  const { job } = await criar(db, { keystore });
  const payload = await payloadGravado(db);
  const token = await decifrarAgentToken(keystore, LOJA.id, payload);

  const linha = await db.prepare(
    "SELECT * FROM audit_log WHERE acao = 'provisionamento.job_criado'",
  ).bind().first();
  assert.equal(linha.store_id, LOJA.id);
  assert.equal(linha.alvo, job.id);
  assert.ok(!linha.depois.includes(token));
  assert.ok(!linha.depois.includes(payload.agent_token_envelope.ciphertext));
});

test('sem passo concluído não há job: a loja não tem nada agendado', async () => {
  const db = await cenario();
  assert.equal(await jobDeProvisionamento(db, LOJA.id), null);
});

// ── B2 — recuperação: um job terminal não condena a loja (§11.5) ────────────
//
// Uma conclusão posterior do passo «Loja» cria um job NOVO, com token NOVO e
// o anterior revogado no mesmo batch. Um job vivo (pending/running/succeeded)
// continua a bloquear — reprovisionar por cima disso é ação explícita do
// dashboard, não efeito do wizard.

// Põe o job da loja num estado terminal, como o ciclo de vida real faria.
async function terminarJob(db, estado) {
  await db.prepare(
    'UPDATE provisioning_jobs SET estado = ?, finished_at = ? WHERE store_id = ?',
  ).bind(estado, AGORA.toISOString(), LOJA.id).run();
}

test('um job failed volta a provisioning por uma conclusão posterior do wizard', async () => {
  const db = await cenario();
  const keystore = keystoreDe();
  const { job: primeiro } = await criar(db, { keystore });
  const tokenAntigo = await decifrarAgentToken(keystore, LOJA.id, await payloadGravado(db));
  await terminarJob(db, 'failed');

  const { estado, job: recuperado } = await criarJobDeProvisionamento(db, {
    loja: LOJA, desiredRevision: 2, ator: 'user-ana', keystore, agora: AGORA,
  });
  assert.equal(estado, 'criado');
  assert.notEqual(recuperado.id, primeiro.id);
  assert.equal(recuperado.estado, 'pending');
  assert.equal(recuperado.desired_revision, 2);
  // «O job da loja» passa a ser o mais recente.
  assert.equal((await jobDeProvisionamento(db, LOJA.id)).id, recuperado.id);

  // Token novo e antigo revogado: UM só ativo por loja, e o antigo já não
  // autentica — não fica um token de um ciclo morto a valer.
  const tokenNovo = await decifrarAgentToken(keystore, LOJA.id, await payloadGravado(db));
  assert.notEqual(tokenNovo, tokenAntigo);
  const tokens = await db.prepare(
    `SELECT token_hash, revogado_em FROM agent_tokens WHERE store_id = ?
     ORDER BY criado_em, rowid`,
  ).bind(LOJA.id).all();
  assert.equal(tokens.results.length, 2);
  assert.equal(tokens.results.filter((t) => t.revogado_em === null).length, 1);
  assert.equal(tokens.results[0].revogado_em, AGORA.toISOString());
  assert.equal(tokens.results[1].token_hash, await hashDeToken(tokenNovo));
  await assert.rejects(autenticarAgente(db, pedidoBearer(tokenAntigo)), { estado: 401 });
  const autenticacao = await autenticarAgente(db, pedidoBearer(tokenNovo));
  assert.equal(autenticacao.storeId, LOJA.id);

  // O audit regista a recuperação — sem token nem envelope.
  const linha = await db.prepare(
    "SELECT * FROM audit_log WHERE acao = 'provisionamento.job_recriado'",
  ).bind().first();
  assert.equal(linha.store_id, LOJA.id);
  assert.equal(linha.alvo, recuperado.id);
  const depois = JSON.parse(linha.depois);
  assert.equal(depois.recupera_job, primeiro.id);
  assert.equal(depois.motivo, 'failed');
  assert.ok(!linha.depois.includes(tokenNovo));
  const envelopeNovo = (await payloadGravado(db)).agent_token_envelope;
  assert.ok(!linha.depois.includes(envelopeNovo.ciphertext));
});

test('um job expired recupera da mesma forma', async () => {
  const db = await cenario();
  const keystore = keystoreDe();
  const { job: primeiro } = await criar(db, { keystore });
  await terminarJob(db, 'expired');

  const { estado, job: recuperado } = await criarJobDeProvisionamento(db, {
    loja: LOJA, desiredRevision: 2, ator: 'user-ana', keystore, agora: AGORA,
  });
  assert.equal(estado, 'criado');
  assert.notEqual(recuperado.id, primeiro.id);
  const ativos = await db.prepare(
    'SELECT COUNT(*) AS n FROM agent_tokens WHERE store_id = ? AND revogado_em IS NULL',
  ).bind(LOJA.id).first();
  assert.equal(ativos.n, 1);
  const linha = await db.prepare(
    "SELECT depois FROM audit_log WHERE acao = 'provisionamento.job_recriado'",
  ).bind().first();
  assert.equal(JSON.parse(linha.depois).motivo, 'expired');
});

test('um job succeeded NÃO é recriado pelo wizard — rotação é ação explícita', async () => {
  const db = await cenario();
  const keystore = keystoreDe();
  const { job: primeiro } = await criar(db, { keystore });
  await terminarJob(db, 'succeeded');

  const { estado, job } = await criar(db, { keystore });
  assert.equal(estado, 'ja_existia');
  assert.equal(job.id, primeiro.id);
  const jobs = await db.prepare('SELECT COUNT(*) AS n FROM provisioning_jobs').bind().first();
  assert.equal(jobs.n, 1);
  const ativos = await db.prepare(
    'SELECT COUNT(*) AS n FROM agent_tokens WHERE store_id = ? AND revogado_em IS NULL',
  ).bind(LOJA.id).first();
  assert.equal(ativos.n, 1);
  // E o token da loja viva continua a autenticar.
  const token = await decifrarAgentToken(keystore, LOJA.id, await payloadGravado(db));
  assert.equal((await autenticarAgente(db, pedidoBearer(token))).storeId, LOJA.id);
});

test('duas recuperações concorrentes não duplicam jobs nem tokens', async () => {
  const db = await cenario();
  const keystore = keystoreDe();
  await criar(db, { keystore });
  await terminarJob(db, 'failed');

  // A segunda conclusão corre «dentro» do batch da primeira: perde a corrida
  // na guarda e fica com o job da primeira.
  let interferiu = false;
  const dbEmCorrida = {
    ...db,
    async batch(statements) {
      if (!interferiu) {
        interferiu = true;
        assert.equal((await criarJobDeProvisionamento(db, {
          loja: LOJA, desiredRevision: 2, ator: 'user-ana', keystore, agora: AGORA,
        })).estado, 'criado');
      }
      return db.batch(statements);
    },
  };
  const perdedora = await criarJobDeProvisionamento(dbEmCorrida, {
    loja: LOJA, desiredRevision: 2, ator: 'user-ana', keystore, agora: AGORA,
  });
  assert.ok(interferiu);
  assert.equal(perdedora.estado, 'ja_existia');

  // Um job morto + um vivo; dois tokens, um só ativo.
  const jobs = await db.prepare(
    'SELECT estado, COUNT(*) AS n FROM provisioning_jobs GROUP BY estado ORDER BY estado',
  ).bind().all();
  assert.deepEqual(jobs.results.map((r) => ({ ...r })), [
    { estado: 'failed', n: 1 }, { estado: 'pending', n: 1 },
  ]);
  const tokens = await db.prepare('SELECT COUNT(*) AS n FROM agent_tokens').bind().first();
  assert.equal(tokens.n, 2);
  const ativos = await db.prepare(
    'SELECT COUNT(*) AS n FROM agent_tokens WHERE revogado_em IS NULL',
  ).bind().first();
  assert.equal(ativos.n, 1);
});
