// Criação do provisioning job pelo control plane (§7.2, §5). M1 cria o job e
// mais nada: quem o executa é o `provisionador.py`, e isso é M2.

import assert from 'node:assert/strict';
import test from 'node:test';

import { autenticarAgente, hashDeToken } from '../src/agente.js';
import {
  POOL_PADRAO, TIPO_PROVISIONAR, TTL_JOB_DIAS, VERSAO_PAYLOAD,
  criarJobDeProvisionamento, jobDeProvisionamento,
} from '../src/provisioning.js';
import { d1Memoria } from './d1-memoria.js';
import { AGORA, criarLoja, criarUtilizador, pedidoBearer } from './helpers.js';

const LOJA = { id: 'loja-a', slug: 'ceramica-do-norte', nome: 'Cerâmica do Norte' };

async function cenario() {
  const db = d1Memoria();
  await criarUtilizador(db, { id: 'user-ana', email: 'ana@loja.example' });
  await criarLoja(db, LOJA);
  return db;
}

const criar = (db) => criarJobDeProvisionamento(db, {
  loja: LOJA, desiredRevision: 1, ator: 'user-ana', agora: AGORA,
});

async function payloadDoJob(db) {
  const { payload } = await db.prepare(
    'SELECT payload FROM provisioning_jobs WHERE store_id = ?',
  ).bind(LOJA.id).first();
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
  const payload = await payloadDoJob(db);
  assert.ok(!('host' in payload) && !('host_id' in payload));
});

test('o payload traz o material de arranque da loja, incluindo o agent token', async () => {
  const db = await cenario();
  await criar(db);
  const payload = await payloadDoJob(db);

  assert.equal(payload.versao, VERSAO_PAYLOAD);
  assert.equal(payload.slug, LOJA.slug);
  assert.equal(payload.nome, LOJA.nome);
  assert.equal(payload.desired_revision, 1);
  assert.equal(typeof payload.agent_token, 'string');
  assert.ok(payload.agent_token.length >= 40); // 256 bits em base64url
});

// O control plane é dono do hash; o valor em claro sai uma vez, no payload.
test('na base fica só o hash do agent token, e ele autentica a loja certa', async () => {
  const db = await cenario();
  await criar(db);
  const { agent_token: token } = await payloadDoJob(db);

  const linha = await db.prepare('SELECT * FROM agent_tokens WHERE store_id = ?')
    .bind(LOJA.id).first();
  assert.equal(linha.token_hash, await hashDeToken(token));
  assert.notEqual(linha.token_hash, token);
  assert.equal(linha.revogado_em, null);

  const autenticacao = await autenticarAgente(db, pedidoBearer(token));
  assert.deepEqual(
    { tipo: autenticacao.tipo, storeId: autenticacao.storeId },
    { tipo: 'agente', storeId: LOJA.id },
  );
});

test('o job é criado uma só vez, e o token não se multiplica', async () => {
  const db = await cenario();
  const primeira = await criar(db);
  const segunda = await criar(db);

  assert.equal(primeira.estado, 'criado');
  assert.equal(segunda.estado, 'ja_existia');
  assert.equal(segunda.job.id, primeira.job.id);
  const jobs = await db.prepare('SELECT COUNT(*) AS n FROM provisioning_jobs').bind().first();
  assert.equal(jobs.n, 1);
  const tokens = await db.prepare('SELECT COUNT(*) AS n FROM agent_tokens').bind().first();
  assert.equal(tokens.n, 1);
});

// A guarda vive na statement, não numa leitura anterior: quem chega dentro da
// janela grava zero linhas em vez de criar um segundo job.
test('conclusão que perde a corrida não cria um segundo job nem um segundo token', async () => {
  const db = await cenario();
  let interferiu = false;
  const dbEmCorrida = {
    ...db,
    async batch(statements) {
      if (!interferiu) {
        interferiu = true;
        assert.equal((await criar(db)).estado, 'criado');
      }
      return db.batch(statements);
    },
  };

  const perdedora = await criarJobDeProvisionamento(dbEmCorrida, {
    loja: LOJA, desiredRevision: 1, ator: 'user-ana', agora: AGORA,
  });
  assert.ok(interferiu);
  assert.equal(perdedora.estado, 'ja_existia');
  const jobs = await db.prepare('SELECT COUNT(*) AS n FROM provisioning_jobs').bind().first();
  assert.equal(jobs.n, 1);
  const tokens = await db.prepare('SELECT COUNT(*) AS n FROM agent_tokens').bind().first();
  assert.equal(tokens.n, 1);
});

test('a criação do job entra no audit, sem o token', async () => {
  const db = await cenario();
  const { job } = await criar(db);
  const { agent_token: token } = await payloadDoJob(db);

  const linha = await db.prepare(
    "SELECT * FROM audit_log WHERE acao = 'provisionamento.job_criado'",
  ).bind().first();
  assert.equal(linha.store_id, LOJA.id);
  assert.equal(linha.alvo, job.id);
  assert.ok(!linha.depois.includes(token));
  const { n } = await db.prepare(
    'SELECT COUNT(*) AS n FROM audit_log WHERE depois LIKE ?',
  ).bind(`%${token}%`).first();
  assert.equal(n, 0);
});

test('sem passo concluído não há job: a loja não tem nada agendado', async () => {
  const db = await cenario();
  assert.equal(await jobDeProvisionamento(db, LOJA.id), null);
});
