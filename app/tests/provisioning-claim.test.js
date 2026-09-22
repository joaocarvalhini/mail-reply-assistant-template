// M2-B — claim atómico de provisioning jobs, lease, passo e resultado,
// ponta a ponta pelo plano de agente:
//
//   - o claim é server-side e atómico: dois hosts, um job — só um fica com
//     ele, e o pedido nunca nomeia loja;
//   - o pool é do host: um host de outro pool não vê o job;
//   - o agent token é decifrado só na entrega e não fica em audit nem em
//     leituras do dashboard;
//   - a lease expira e o job volta a pending — outro host retoma;
//   - o resultado final é idempotente: a reentrega não reexecuta nada.

import assert from 'node:assert/strict';
import test from 'node:test';

import { criarWorker } from '../src/worker.js';
import { criarJobDeProvisionamento, jobDeProvisionamento } from '../src/provisioning.js';
import { keksDeSegredo } from '../src/cifra.js';
import { d1IntakeMemoria, d1Memoria } from './d1-memoria.js';
import {
  AGORA, CONFIG_ACCESS, accessFalso, criarHost, criarLoja, keystoreTeste,
} from './helpers.js';

const AGENTE = 'agente.exemplo';
const LOJA = { id: 'loja-a', slug: 'ceramica-do-norte', nome: 'Cerâmica do Norte' };

async function montar() {
  const access = await accessFalso();
  const worker = criarWorker({ buscarJwks: access.buscar });
  // Um só conjunto de KEKs por cenário: o claim decifra com o segredo do env;
  // o job de teste tem de ser cifrado com as mesmas chaves.
  const segredoKeks = JSON.stringify(keystoreTeste([1]));
  const env = {
    APP_DB: d1Memoria(),
    INTAKE_DB: d1IntakeMemoria(),
    ACCESS_TEAM_DOMAIN: CONFIG_ACCESS.teamDomain,
    ACCESS_AUD: CONFIG_ACCESS.audience,
    CREDENTIALS_KEKS: segredoKeks,
    AGENTE_HOSTNAME: AGENTE,
  };
  await criarLoja(env.APP_DB, LOJA);
  const hostA = await criarHost(env.APP_DB, { id: 'host-a', pool: 'beta' });
  const hostB = await criarHost(env.APP_DB, { id: 'host-b', pool: 'beta' });
  const hostGama = await criarHost(env.APP_DB, { id: 'host-g', pool: 'gama' });

  async function pedir(caminho, { metodo = 'POST', bearer, corpo } = {}) {
    const headers = {};
    if (bearer) headers['Authorization'] = `Bearer ${bearer}`;
    let texto = '';
    if (corpo !== undefined) {
      headers['Content-Type'] = 'application/json';
      texto = JSON.stringify(corpo);
    }
    const resposta = await worker.fetch(
      new Request(`https://${AGENTE}${caminho}`, {
        method: metodo, headers, body: metodo === 'GET' ? undefined : texto || undefined,
      }), env,
    );
    return { estado: resposta.status, texto: await resposta.text() };
  }
  const json = (r) => (r.texto ? JSON.parse(r.texto) : null);
  return { env, pedir, json, hostA, hostB, hostGama, segredoKeks };
}

async function comJob(m, { agora = AGORA, pool } = {}) {
  await criarJobDeProvisionamento(m.env.APP_DB, {
    loja: LOJA, desiredRevision: 1, ator: 'user-ana',
    keystore: keksDeSegredo(m.segredoKeks), pool: pool ?? 'beta', agora,
  });
}

test('o claim entrega um job do pool, com o agent token em claro e sem envelope', async () => {
  const m = await montar();
  await comJob(m);
  const r = await m.pedir('/v1/provisioning/claim', { bearer: m.hostA });
  assert.equal(r.estado, 200);
  const { job } = m.json(r);
  assert.equal(job.tipo, 'provisionar');
  assert.equal(job.payload.versao, 'provisionar/2');
  assert.equal(job.payload.slug, 'ceramica-do-norte');
  assert.equal(job.payload.desired_revision, 1);
  assert.match(job.payload.agent_token, /^[A-Za-z0-9_-]{43}$/);
  assert.ok(!r.texto.includes('envelope'));
  assert.ok(Date.parse(job.lease_expira_em) > Date.now());

  const gravado = await m.env.APP_DB.prepare(
    'SELECT estado, host_id, attempts, started_at FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.equal(gravado.estado, 'running');
  assert.equal(gravado.host_id, 'host-a');
  assert.equal(gravado.attempts, 1);
  assert.ok(gravado.started_at);

  // O token entregue é o que autentica a loja: o hash dele está em
  // agent_tokens, ligado à loja do job.
  const { hashDeToken } = await import('../src/agente.js');
  const linha = await m.env.APP_DB.prepare(
    'SELECT store_id FROM agent_tokens WHERE token_hash = ?',
  ).bind(await hashDeToken(job.payload.agent_token)).first();
  assert.equal(linha.store_id, 'loja-a');
});

test('dois hosts no mesmo pool: um fica com o job, o outro recebe 204', async () => {
  const m = await montar();
  await comJob(m);
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostA })).estado, 200);
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostB })).estado, 204);
  // E o primeiro host também não acumula: um claim = no máximo um job, e o
  // job já tem dono.
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostA })).estado, 204);
});

test('um host de outro pool não vê o job', async () => {
  const m = await montar();
  await comJob(m);
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostGama })).estado, 204);
  const job = await jobDeProvisionamento(m.env.APP_DB, 'loja-a');
  assert.equal(job.estado, 'pending');
  assert.equal(job.host_id, null);
});

test('o claim que nomeia loja é rejeitado', async () => {
  const m = await montar();
  await comJob(m);
  for (const corpo of [{ store_id: 'loja-a' }, { loja: 'loja-a' }, { slug: 'ceramica-do-norte' }]) {
    const r = await m.pedir('/v1/provisioning/claim', { bearer: m.hostA, corpo });
    assert.equal(r.estado, 400, JSON.stringify(corpo));
  }
});

test('sem trabalho, o claim é 204', async () => {
  const m = await montar();
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostA })).estado, 204);
});

test('o passo regista progresso; outro host não o falsifica', async () => {
  const m = await montar();
  await comJob(m);
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));

  const r = await m.pedir(`/v1/provisioning/${job.id}/passo`, {
    bearer: m.hostA, corpo: { passo: 'estado' },
  });
  assert.equal(r.estado, 200);
  const gravado = await jobDeProvisionamento(m.env.APP_DB, 'loja-a');
  assert.equal(gravado.passo, 'estado');

  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/passo`, {
      bearer: m.hostB, corpo: { passo: 'bases' },
    })).estado,
    404,
  );
  const depois = await jobDeProvisionamento(m.env.APP_DB, 'loja-a');
  assert.equal(depois.passo, 'estado');
});

test('o passo tem alfabeto fechado', async () => {
  const m = await montar();
  await comJob(m);
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));
  for (const passo of ['../etc', 'Com Espaço', 'passo!<script>', '']) {
    assert.equal(
      (await m.pedir(`/v1/provisioning/${job.id}/passo`, { bearer: m.hostA, corpo: { passo } }))
        .estado,
      400,
      JSON.stringify(passo),
    );
  }
});

test('o resultado final grava, e a reentrega é idempotente', async () => {
  const m = await montar();
  await comJob(m);
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));

  const r = await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
    bearer: m.hostA, corpo: { estado: 'succeeded' },
  });
  assert.equal(r.estado, 200);
  assert.equal(m.json(r).estado, 'succeeded');
  const final = await m.env.APP_DB.prepare(
    'SELECT estado, finished_at FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.equal(final.estado, 'succeeded');
  assert.ok(final.finished_at);

  // Reentrega idêntica: 200, sem escrever nada.
  const replay = await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
    bearer: m.hostA, corpo: { estado: 'succeeded' },
  });
  assert.equal(replay.estado, 200);
  assert.equal(m.json(replay).idempotente, true);
  const igual = await m.env.APP_DB.prepare(
    'SELECT finished_at FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.equal(igual.finished_at, final.finished_at);

  // Reentrega divergente: conflito.
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
      bearer: m.hostA, corpo: { estado: 'failed', erro: 'outro desfecho' },
    })).estado,
    409,
  );
});

test('o resultado de outro host é 404; estado fora do vocabulário é 400', async () => {
  const m = await montar();
  await comJob(m);
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
      bearer: m.hostB, corpo: { estado: 'succeeded' },
    })).estado,
    404,
  );
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
      bearer: m.hostA, corpo: { estado: 'concluido' },
    })).estado,
    400,
  );
});

test('a lease expira e outro host retoma o job do princípio', async () => {
  const m = await montar();
  await comJob(m);
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));
  await m.pedir(`/v1/provisioning/${job.id}/passo`, { bearer: m.hostA, corpo: { passo: 'env' } });

  // A lease estoura sem resultado.
  await m.env.APP_DB.prepare(
    "UPDATE provisioning_jobs SET expires_at = '2026-09-17T12:00:00.000Z' WHERE id = ?",
  ).bind(job.id).run();

  // O host antigo já não manda no job: o sweep corre à entrada e o job
  // deixou de ter dono.
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/passo`, {
      bearer: m.hostA, corpo: { passo: 'bases' },
    })).estado,
    404,
  );

  // Outro host reclama o mesmo job, que conta a segunda tentativa.
  const r = await m.pedir('/v1/provisioning/claim', { bearer: m.hostB });
  assert.equal(r.estado, 200);
  assert.equal(m.json(r).job.id, job.id);
  const gravado = await m.env.APP_DB.prepare(
    'SELECT estado, host_id, attempts, last_error FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.equal(gravado.host_id, 'host-b');
  assert.equal(gravado.attempts, 2);
  assert.equal(gravado.last_error, 'lease expirou sem resultado');
});

test('um job com o TTL esgotado não é entregue — fica expired', async () => {
  const m = await montar();
  await comJob(m, { agora: new Date('2026-09-10T12:00:00.000Z') }); // há 7+ dias
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostA })).estado, 204);
  const job = await jobDeProvisionamento(m.env.APP_DB, 'loja-a');
  assert.equal(job.estado, 'expired');
});

test('o agent token não fica no audit nem em nenhuma leitura do dashboard', async () => {
  const m = await montar();
  await comJob(m);
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));
  await m.pedir(`/v1/provisioning/${job.id}/passo`, { bearer: m.hostA, corpo: { passo: 'token' } });
  await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
    bearer: m.hostA, corpo: { estado: 'succeeded' },
  });
  const token = job.payload.agent_token;

  const auditoria = await m.env.APP_DB.prepare('SELECT * FROM audit_log').all();
  assert.ok(auditoria.results.length >= 2);
  assert.ok(!JSON.stringify(auditoria.results).includes(token));

  // A leitura do dashboard nunca traz payload nem token.
  const visao = await jobDeProvisionamento(m.env.APP_DB, 'loja-a');
  assert.ok(!JSON.stringify(visao).includes(token));
  assert.ok(!('payload' in visao));
});
