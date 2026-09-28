// M2-B — claim atómico de provisioning jobs, lease, passo e resultado,
// ponta a ponta pelo plano de agente:
//
//   - o claim é server-side e atómico: dois hosts, um job — só um fica com
//     ele, e o pedido nunca nomeia loja;
//   - o pool é do host: um host de outro pool não vê o job;
//   - o AGENT_TOKEN é cunhado na entrega (M4): cada claim vencedor gera um
//     token NOVO, revoga o ativo anterior da loja e entrega o plaintext só
//     na resposta HTTPS — nunca em D1, audit, log ou leitura do dashboard;
//   - a lease expira e o job volta a pending — com recuo crescente — e outro
//     host retoma do passo 1, sem passo nem erro obsoletos;
//   - as tentativas têm limite: esgotadas, o job fica failed e visível;
//   - o resultado final é idempotente: a reentrega não reexecuta nada;
//   - passo e resultado são escritas CONDICIONAIS (id + host + estado): o
//     host antigo não corrompe o job depois de perder a lease, e de dois
//     resultados divergentes só um vence;
//   - jobs provisionar/2 são transicionados no claim, sem KEK antiga; um job
//     com payload estruturalmente inválido falha com erro seguro e NUNCA
//     bloqueia o pool (HIGH-2).
//
// O relógio é injetado (criarWorker({ relogio })) e mutável por cenário: a
// suite NÃO consulta a data do sistema, por isso é determinística em qualquer
// data futura (há uma regressão explícita no fim do ficheiro).

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

import { criarWorker } from '../src/worker.js';
import {
  criarJobDeProvisionamento, jobDeProvisionamento, reclamarJob,
  varrerJobsExpirados, MAX_TENTATIVAS_JOB,
} from '../src/provisioning.js';
import { autenticarAgente, hashDeToken } from '../src/agente.js';
import { d1IntakeMemoria, d1Memoria } from './d1-memoria.js';
import {
  AGORA, CONFIG_ACCESS, accessFalso, criarAgentToken, criarHost, criarLoja,
  pedidoBearer,
} from './helpers.js';

const AGENTE = 'agente.exemplo';
const LOJA = { id: 'loja-a', slug: 'ceramica-do-norte', nome: 'Cerâmica do Norte' };

const MINUTO = 60 * 1000;

async function montar({ agoraInicial = AGORA } = {}) {
  const access = await accessFalso();
  // Relógio do cenário: instante fixo que os testes avançam explicitamente.
  // Sem CREDENTIALS_KEKS no env de propósito: desde o M4 o claim não lê
  // segredo nenhum — o token é cunhado no claim, não decifrado de envelope.
  const cenario = { agora: new Date(agoraInicial) };
  const worker = criarWorker({ buscarJwks: access.buscar, relogio: () => cenario.agora });
  const env = {
    APP_DB: d1Memoria(),
    INTAKE_DB: d1IntakeMemoria(),
    ACCESS_TEAM_DOMAIN: CONFIG_ACCESS.teamDomain,
    ACCESS_AUD: CONFIG_ACCESS.audience,
    AGENTE_HOSTNAME: AGENTE,
  };
  await criarLoja(env.APP_DB, LOJA);
  const hostA = await criarHost(env.APP_DB, { id: 'host-a', pool: 'beta' });
  const hostB = await criarHost(env.APP_DB, { id: 'host-b', pool: 'beta' });
  const hostGama = await criarHost(env.APP_DB, { id: 'host-g', pool: 'gama' });

  async function pedir(caminho, { metodo = 'POST', bearer, corpo, corpoStream } = {}) {
    const headers = {};
    if (bearer) headers['Authorization'] = `Bearer ${bearer}`;
    let body;
    if (corpoStream !== undefined) {
      // Corpo em stream: sem Content-Length (o fetch vai chunked) — é assim
      // que se prova que o limite não depende do cabeçalho.
      headers['Content-Type'] = 'application/json';
      body = corpoStream;
    } else if (corpo !== undefined) {
      headers['Content-Type'] = 'application/json';
      body = JSON.stringify(corpo);
    }
    const resposta = await worker.fetch(
      new Request(`https://${AGENTE}${caminho}`, {
        method: metodo, headers, body: metodo === 'GET' ? undefined : body,
        ...(corpoStream !== undefined ? { duplex: 'half' } : {}),
      }), env,
    );
    return {
      estado: resposta.status,
      texto: await resposta.text(),
      headers: resposta.headers,
    };
  }
  const json = (r) => (r.texto ? JSON.parse(r.texto) : null);
  const avancar = (minutos) => {
    cenario.agora = new Date(cenario.agora.getTime() + minutos * MINUTO);
    return cenario.agora;
  };
  return {
    env, pedir, json, hostA, hostB, hostGama, avancar,
    agora: () => cenario.agora,
  };
}

async function comJob(m, { agora = m.agora(), pool, loja = LOJA } = {}) {
  await criarJobDeProvisionamento(m.env.APP_DB, {
    loja, desiredRevision: 1, ator: 'user-ana', pool: pool ?? 'beta', agora,
  });
}

const leaseDe = (instante) =>
  new Date(instante.getTime() + 30 * MINUTO).toISOString();

test('o claim entrega um job do pool, com o agent token cunhado na entrega', async () => {
  const m = await montar();
  await comJob(m);
  // Antes do claim não existe credencial nenhuma: o token nasce na entrega.
  const antes = await m.env.APP_DB.prepare('SELECT COUNT(*) AS n FROM agent_tokens').bind().first();
  assert.equal(antes.n, 0);

  const r = await m.pedir('/v1/provisioning/claim', { bearer: m.hostA });
  assert.equal(r.estado, 200);
  const { job } = m.json(r);
  assert.equal(job.tipo, 'provisionar');
  assert.equal(job.payload.versao, 'provisionar/3');
  assert.equal(job.payload.slug, 'ceramica-do-norte');
  assert.equal(job.payload.desired_revision, 1);
  assert.match(job.payload.agent_token, /^[A-Za-z0-9_-]{43}$/);
  assert.ok(!r.texto.includes('envelope'));
  // A lease deriva do relógio do cenário, não da data do sistema.
  assert.equal(job.lease_expira_em, leaseDe(AGORA));
  // A identidade da tentativa vem na resposta: um nonce único por claim
  // vencedor (UUID CSPRNG). Não é credencial — mas passo e resultado exigem-no.
  assert.match(
    job.claim_nonce,
    /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/,
  );

  const gravado = await m.env.APP_DB.prepare(
    'SELECT estado, host_id, attempts, started_at, passo, last_error, claim_nonce FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.equal(gravado.estado, 'running');
  assert.equal(gravado.host_id, 'host-a');
  assert.equal(gravado.attempts, 1);
  assert.equal(gravado.started_at, AGORA.toISOString());
  assert.equal(gravado.passo, null);
  assert.equal(gravado.last_error, null);
  assert.equal(gravado.claim_nonce, job.claim_nonce);

  // O token entregue é o que autentica a loja: o hash dele é a ÚNICA coisa
  // que ficou gravada, ligada à loja do job, e é a única linha ativa.
  const linha = await m.env.APP_DB.prepare(
    'SELECT store_id FROM agent_tokens WHERE token_hash = ?',
  ).bind(await hashDeToken(job.payload.agent_token)).first();
  assert.equal(linha.store_id, 'loja-a');
  const ativos = await m.env.APP_DB.prepare(
    'SELECT COUNT(*) AS n FROM agent_tokens WHERE store_id = ? AND revogado_em IS NULL',
  ).bind('loja-a').first();
  assert.equal(ativos.n, 1);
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

test('o contrato do claim é fechado: nomear loja ou campos arbitrários é 400', async () => {
  const m = await montar();
  await comJob(m);
  for (const corpo of [
    { store_id: 'loja-a' }, { loja: 'loja-a' }, { slug: 'ceramica-do-norte' },
    { foo: 'bar' }, { store_id: null },
  ]) {
    const r = await m.pedir('/v1/provisioning/claim', { bearer: m.hostA, corpo });
    assert.equal(r.estado, 400, JSON.stringify(corpo));
  }
  // O corpo vazio e o objeto vazio são os únicos aceites — e entregam o job.
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostA })).estado, 200);
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostA, corpo: {} })).estado, 204);
});

// LOW-4 — distinguir «sem corpo» de JSON `null`: `null`, array e escalar são
// valores JSON fora do contrato e têm de ser 400, não «ausência de corpo».
test('LOW-4: JSON null, array e escalares no claim são 400; ausência de corpo é permitida', async () => {
  const m = await montar();
  await comJob(m);
  for (const corpo of [null, [], 'texto', 42, true]) {
    const r = await m.pedir('/v1/provisioning/claim', { bearer: m.hostA, corpo });
    assert.equal(r.estado, 400, JSON.stringify(corpo));
  }
  // Sem corpo nenhum continua permitido — e o job é entregue.
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostA })).estado, 200);
});

test('sem trabalho, o claim é 204 com Cache-Control: no-store', async () => {
  const m = await montar();
  const r = await m.pedir('/v1/provisioning/claim', { bearer: m.hostA });
  assert.equal(r.estado, 204);
  assert.equal(r.headers.get('Cache-Control'), 'no-store');
});

test('o passo regista progresso; outro host não o falsifica', async () => {
  const m = await montar();
  await comJob(m);
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));

  const r = await m.pedir(`/v1/provisioning/${job.id}/passo`, {
    bearer: m.hostA, corpo: { passo: 'estado', claim_nonce: job.claim_nonce },
  });
  assert.equal(r.estado, 200);
  const gravado = await jobDeProvisionamento(m.env.APP_DB, 'loja-a');
  assert.equal(gravado.passo, 'estado');

  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/passo`, {
      bearer: m.hostB, corpo: { passo: 'bases', claim_nonce: job.claim_nonce },
    })).estado,
    404,
  );
  const depois = await jobDeProvisionamento(m.env.APP_DB, 'loja-a');
  assert.equal(depois.passo, 'estado');
});

test('o passo exige o claim_nonce da tentativa: sem ele é 400, antes de qualquer guarda', async () => {
  const m = await montar();
  await comJob(m);
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));
  for (const corpo of [
    { passo: 'estado' }, // sem nonce
    { passo: 'estado', claim_nonce: 42 }, // tipo errado
    { passo: 'estado', claim_nonce: '' }, // vazio
  ]) {
    assert.equal(
      (await m.pedir(`/v1/provisioning/${job.id}/passo`, { bearer: m.hostA, corpo })).estado,
      400,
      JSON.stringify(corpo),
    );
  }
  // E o nonce errado — com o job running e o host certo — é 409, não escrita.
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/passo`, {
      bearer: m.hostA, corpo: { passo: 'estado', claim_nonce: crypto.randomUUID() },
    })).estado,
    409,
  );
  const intacto = await jobDeProvisionamento(m.env.APP_DB, 'loja-a');
  assert.equal(intacto.passo, null);
});

test('o passo tem alfabeto fechado', async () => {
  const m = await montar();
  await comJob(m);
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));
  for (const passo of ['../etc', 'Com Espaço', 'passo!<script>', '']) {
    assert.equal(
      (await m.pedir(`/v1/provisioning/${job.id}/passo`, {
        bearer: m.hostA, corpo: { passo, claim_nonce: job.claim_nonce },
      })).estado,
      400,
      JSON.stringify(passo),
    );
  }
});

test('id percent-encoded inválido é 400, não 500', async () => {
  const m = await montar();
  await comJob(m);
  for (const caminho of ['/v1/provisioning/%ZZ/passo', '/v1/provisioning/%ZZ/resultado']) {
    const r = await m.pedir(caminho, {
      bearer: m.hostA,
      corpo: caminho.endsWith('passo')
        ? { passo: 'env', claim_nonce: 'n-1' }
        : { estado: 'succeeded', claim_nonce: 'n-1' },
    });
    assert.equal(r.estado, 400, caminho);
    assert.ok(!r.texto.includes('URIError'), caminho);
  }
});

test('o resultado final grava, e a reentrega é idempotente', async () => {
  const m = await montar();
  await comJob(m);
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));

  const r = await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
    bearer: m.hostA, corpo: { estado: 'succeeded', claim_nonce: job.claim_nonce },
  });
  assert.equal(r.estado, 200);
  assert.equal(m.json(r).estado, 'succeeded');
  const final = await m.env.APP_DB.prepare(
    'SELECT estado, finished_at, claim_nonce FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.equal(final.estado, 'succeeded');
  assert.equal(final.finished_at, AGORA.toISOString());
  // O terminal fechado pelo resultado da tentativa GUARDA o nonce: é contra
  // ele que a reentrega idempotente é reconhecida.
  assert.equal(final.claim_nonce, job.claim_nonce);

  // Reentrega idêntica: 200, sem escrever nada.
  const replay = await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
    bearer: m.hostA, corpo: { estado: 'succeeded', claim_nonce: job.claim_nonce },
  });
  assert.equal(replay.estado, 200);
  assert.equal(m.json(replay).idempotente, true);
  const igual = await m.env.APP_DB.prepare(
    'SELECT finished_at FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.equal(igual.finished_at, final.finished_at);

  // Reentrega divergente (mesma tentativa): conflito.
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
      bearer: m.hostA,
      corpo: { estado: 'failed', erro: 'outro desfecho', claim_nonce: job.claim_nonce },
    })).estado,
    409,
  );
  // E um nonce que não é o da tentativa NUNCA é retry idempotente: 409.
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
      bearer: m.hostA, corpo: { estado: 'succeeded', claim_nonce: crypto.randomUUID() },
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
      bearer: m.hostB, corpo: { estado: 'succeeded', claim_nonce: job.claim_nonce },
    })).estado,
    404,
  );
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
      bearer: m.hostA, corpo: { estado: 'concluido', claim_nonce: job.claim_nonce },
    })).estado,
    400,
  );
  // Sem claim_nonce nem chega à guarda: 400.
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
      bearer: m.hostA, corpo: { estado: 'succeeded' },
    })).estado,
    400,
  );
});

// ── H1 — escritas condicionais: o dono pode mudar a meio da corrida ─────────

test('H1: host A valida, a lease expira, host B reclama — A já não escreve nada', async () => {
  const m = await montar();
  await comJob(m);
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/passo`, {
      bearer: m.hostA, corpo: { passo: 'env', claim_nonce: job.claim_nonce },
    })).estado,
    200,
  );

  // A lease estoura sem resultado; o sweep (à entrada do passo de A) devolve
  // o job a pending e regista o porquê.
  m.avancar(31);
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/passo`, {
      bearer: m.hostA, corpo: { passo: 'bases', claim_nonce: job.claim_nonce },
    })).estado,
    404,
  );
  const reenfileirado = await m.env.APP_DB.prepare(
    'SELECT estado, host_id, passo, last_error FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.equal(reenfileirado.estado, 'pending');
  assert.equal(reenfileirado.host_id, null);
  assert.equal(reenfileirado.last_error, 'lease expirou sem resultado');

  // B reclama (depois do recuo) e o job recomeça do passo 1: nada do morto.
  m.avancar(6);
  const deB = await m.pedir('/v1/provisioning/claim', { bearer: m.hostB });
  assert.equal(deB.estado, 200);
  const jobB = m.json(deB).job;
  assert.equal(jobB.id, job.id);
  // Tentativa nova, nonce novo: a identidade da tentativa mudou.
  assert.notEqual(jobB.claim_nonce, job.claim_nonce);

  // A, com o job que validou na mão, tenta escrever: passo e resultado são
  // recusados — a escrita condicional (id + host + running + nonce) é a
  // guarda, e o progresso de B não é corrompido.
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/passo`, {
      bearer: m.hostA, corpo: { passo: 'token', claim_nonce: job.claim_nonce },
    })).estado,
    404,
  );
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
      bearer: m.hostA, corpo: { estado: 'succeeded', claim_nonce: job.claim_nonce },
    })).estado,
    404,
  );
  const intacto = await m.env.APP_DB.prepare(
    'SELECT estado, host_id, passo, attempts FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.deepEqual(
    { estado: intacto.estado, host_id: intacto.host_id, passo: intacto.passo },
    { estado: 'running', host_id: 'host-b', passo: null },
  );

  // E o resultado legítimo do dono atual vence: é o de B que fica gravado.
  const deBResultado = await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
    bearer: m.hostB, corpo: { estado: 'failed', erro: 'falhou no host b', claim_nonce: jobB.claim_nonce },
  });
  assert.equal(deBResultado.estado, 200);
  const final = await m.env.APP_DB.prepare(
    'SELECT estado, last_error FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.deepEqual({ ...final }, { estado: 'failed', last_error: 'falhou no host b' });
});

test('H1: dois resultados divergentes — só um vence, o outro é 409', async () => {
  const m = await montar();
  await comJob(m);
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));

  // O primeiro resultado grava; o segundo, divergente, bate na guarda e
  // recebe 409 — o estado final é o do vencedor.
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
      bearer: m.hostA, corpo: { estado: 'succeeded', claim_nonce: job.claim_nonce },
    })).estado,
    200,
  );
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
      bearer: m.hostA,
      corpo: { estado: 'failed', erro: 'tarde demais', claim_nonce: job.claim_nonce },
    })).estado,
    409,
  );
  const final = await m.env.APP_DB.prepare(
    'SELECT estado, last_error FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.deepEqual({ ...final }, { estado: 'succeeded', last_error: null });
});

// ── M1/M2 — retry bounded com recuo crescente; tentativa nova começa limpa ──

test('M1: a lease expirada volta a pending com recuo crescente, e o limite falha o job', async () => {
  const m = await montar();
  await comJob(m);

  // Tentativa 1 (host A) — lease estoura: recomeço só passado o 1.º recuo.
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));
  // LOW-1: a tentativa morta chega a ter progresso; durante o recuo o
  // dashboard não o pode mostrar — passo limpo, só o last_error explica.
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/passo`, {
      bearer: m.hostA, corpo: { passo: 'env', claim_nonce: job.claim_nonce },
    })).estado,
    200,
  );
  m.avancar(31);
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostB })).estado, 204);
  const depoisDoPrimeiro = await m.env.APP_DB.prepare(
    'SELECT attempts, available_at, estado, passo, last_error, host_id, claim_nonce FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.equal(depoisDoPrimeiro.attempts, 1);
  assert.equal(depoisDoPrimeiro.estado, 'pending');
  assert.equal(depoisDoPrimeiro.passo, null); // LOW-1
  assert.equal(depoisDoPrimeiro.host_id, null);
  // A tentativa morreu sem resultado: o nonce deixa de identificar tentativa
  // válida e é limpo — não pode autorizar escritas contra a próxima.
  assert.equal(depoisDoPrimeiro.claim_nonce, null);
  assert.equal(depoisDoPrimeiro.last_error, 'lease expirou sem resultado');
  // E a leitura do dashboard durante o recuo mostra o mesmo: sem passo morto.
  const visao = await jobDeProvisionamento(m.env.APP_DB, 'loja-a');
  assert.equal(visao.passo, null);
  assert.equal(visao.last_error, 'lease expirou sem resultado');
  assert.equal(
    depoisDoPrimeiro.available_at,
    new Date(AGORA.getTime() + 36 * MINUTO).toISOString(), // 31 + 5 min de recuo
  );

  // Tentativa 2 (host B) — M2: a tentativa nova não mostra passo nem erro da
  // morta; e o recuo seguinte é maior.
  m.avancar(6);
  const deB = await m.pedir('/v1/provisioning/claim', { bearer: m.hostB });
  assert.equal(deB.estado, 200);
  const segunda = await m.env.APP_DB.prepare(
    'SELECT attempts, passo, last_error, host_id FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.deepEqual({ ...segunda }, {
    attempts: 2, passo: null, last_error: null, host_id: 'host-b',
  });
  m.avancar(31);
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostA })).estado, 204);
  const depoisDoSegundo = await m.env.APP_DB.prepare(
    'SELECT attempts, available_at FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.equal(
    depoisDoSegundo.available_at,
    new Date(AGORA.getTime() + (37 + 31 + 15) * MINUTO).toISOString(),
  );

  // Tentativa 3 — esgotado o limite, a lease estourada falha o job: terminal,
  // visível, e nunca mais entregue.
  m.avancar(16);
  const terceira = await m.pedir('/v1/provisioning/claim', { bearer: m.hostA });
  assert.equal(terceira.estado, 200);
  m.avancar(31);
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostB })).estado, 204);
  const falhado = await m.env.APP_DB.prepare(
    `SELECT estado, attempts, last_error, finished_at, host_id
     FROM provisioning_jobs WHERE id = ?`,
  ).bind(job.id).first();
  assert.equal(falhado.estado, 'failed');
  assert.equal(falhado.attempts, 3);
  assert.equal(falhado.last_error, 'tentativas esgotadas sem resultado');
  assert.equal(falhado.finished_at, m.agora().toISOString());
  assert.equal(falhado.host_id, 'host-a'); // o dono da última tentativa fica no histórico
});

test('um job com o TTL esgotado não é entregue — fica expired', async () => {
  const m = await montar();
  // Criado há 8 dias: o TTL de 7 dias já passou no relógio do cenário.
  await comJob(m, { agora: new Date(AGORA.getTime() - 8 * 24 * 60 * MINUTO) });
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostA })).estado, 204);
  const job = await jobDeProvisionamento(m.env.APP_DB, 'loja-a');
  assert.equal(job.estado, 'expired');
});

// ── L3 — o sweep grava o audit terminal na MESMA unidade da transição ──────
//
// Nunca um terminal sem audit (mesmo batch tudo-ou-nada: uma falha de
// telemetria faz rollback da transição) e nunca dois audits da mesma
// transição: retry do sweep, ou duas instâncias a varrer ao mesmo tempo, não
// duplicam — quem perde a corrida grava zero linhas.

// Sobe um job ao limite de tentativas com a lease estourada, para o sweep o
// falhar: três claims com lease estourada entre eles (a linha do tempo M1).
async function jobNoLimite(m) {
  const db = m.env.APP_DB;
  let t = AGORA;
  const r1 = await reclamarJob(db, { hostId: 'host-a', pool: 'beta', agora: t });
  assert.ok(r1);
  t = new Date(t.getTime() + 31 * MINUTO);
  await varrerJobsExpirados(db, t); // lease estourada → pending, recuo 5
  t = new Date(t.getTime() + 6 * MINUTO);
  assert.ok(await reclamarJob(db, { hostId: 'host-a', pool: 'beta', agora: t }));
  t = new Date(t.getTime() + 31 * MINUTO);
  await varrerJobsExpirados(db, t); // → pending, recuo 15
  t = new Date(t.getTime() + 16 * MINUTO);
  assert.ok(await reclamarJob(db, { hostId: 'host-a', pool: 'beta', agora: t }));
  t = new Date(t.getTime() + 31 * MINUTO); // lease da 3.ª estourada
  return { db, jobId: r1.job.id, t };
}

const auditsDoSweep = (db, acao, alvo) => db.prepare(
  'SELECT COUNT(*) AS n FROM audit_log WHERE acao = ? AND alvo = ?',
).bind(acao, alvo).first().then((r) => r.n);

test('L3: esgotamento — terminal e audit são uma unidade; retry do sweep não duplica', async () => {
  const m = await montar();
  await comJob(m);
  const { db, jobId, t } = await jobNoLimite(m);

  await varrerJobsExpirados(db, t);
  const job = await db.prepare(
    'SELECT estado, attempts, last_error, finished_at, claim_nonce FROM provisioning_jobs WHERE id = ?',
  ).bind(jobId).first();
  assert.deepEqual(
    {
      estado: job.estado, attempts: job.attempts, last_error: job.last_error,
      finished_at: job.finished_at, claim_nonce: job.claim_nonce,
    },
    {
      estado: 'failed', attempts: 3, last_error: 'tentativas esgotadas sem resultado',
      finished_at: t.toISOString(), claim_nonce: null,
    },
  );
  assert.equal(await auditsDoSweep(db, 'provisionamento.job_falhado', jobId), 1);

  // Retry do sweep — no mesmo instante e mais tarde — não duplica o audit.
  await varrerJobsExpirados(db, t);
  await varrerJobsExpirados(db, new Date(t.getTime() + 60 * MINUTO));
  assert.equal(await auditsDoSweep(db, 'provisionamento.job_falhado', jobId), 1);
});

test('L3: duas instâncias a varrer ao mesmo tempo — uma só transição, um só audit', async () => {
  const m = await montar();
  await comJob(m);
  const { db, jobId, t } = await jobNoLimite(m);

  // B corre o sweep «dentro» do batch de A: B ganha a transição E o audit; A
  // grava zero linhas — nem transição nem audit. Sem a guarda de transição +
  // NOT EXISTS, o audit de A duplicava o de B (mesmo padrão do HIGH-2).
  let interferiu = false;
  m.env.APP_DB = {
    ...db,
    async batch(statements) {
      if (!interferiu) {
        interferiu = true;
        await varrerJobsExpirados(db, t);
      }
      return db.batch(statements);
    },
  };
  await varrerJobsExpirados(m.env.APP_DB, t);
  assert.ok(interferiu);

  const job = await db.prepare('SELECT estado FROM provisioning_jobs WHERE id = ?')
    .bind(jobId).first();
  assert.equal(job.estado, 'failed');
  assert.equal(await auditsDoSweep(db, 'provisionamento.job_falhado', jobId), 1);
});

test('L3: se o audit do sweep falha, a transição terminal faz rollback — nunca um terminal sem audit', async () => {
  const m = await montar();
  await comJob(m);
  const { db, jobId, t } = await jobNoLimite(m);

  // Sabotagem: o INSERT de audit falha DENTRO do batch do sweep. O rollback
  // tem de repor tudo — o job continua running, sem terminal e sem audit a
  // meio.
  m.env.APP_DB = {
    ...db,
    prepare(sql) {
      const statement = db.prepare(sql);
      if (sql.includes('INSERT INTO audit_log')) {
        return { ...statement, run: async () => { throw new Error('audit em baixo (simulado)'); } };
      }
      return statement;
    },
  };
  await assert.rejects(() => varrerJobsExpirados(m.env.APP_DB, t), /audit em baixo/);
  m.env.APP_DB = db;

  const aindaVivo = await db.prepare(
    'SELECT estado, finished_at FROM provisioning_jobs WHERE id = ?',
  ).bind(jobId).first();
  assert.deepEqual({ ...aindaVivo }, { estado: 'running', finished_at: null });
  assert.equal(await auditsDoSweep(db, 'provisionamento.job_falhado', jobId), 0);

  // Sem a sabotagem, o sweep fecha o job E grava o audit na mesma unidade.
  await varrerJobsExpirados(db, t);
  const final = await db.prepare('SELECT estado FROM provisioning_jobs WHERE id = ?')
    .bind(jobId).first();
  assert.equal(final.estado, 'failed');
  assert.equal(await auditsDoSweep(db, 'provisionamento.job_falhado', jobId), 1);
});

test('L3: TTL esgotado — expired com exatamente um audit; retries e re-sweeps não duplicam', async () => {
  const m = await montar();
  // Criado há 8 dias: o TTL de 7 dias já passou no relógio do cenário.
  await comJob(m, { agora: new Date(AGORA.getTime() - 8 * 24 * 60 * MINUTO) });
  const db = m.env.APP_DB;
  const jobId = (await jobDeProvisionamento(db, 'loja-a')).id;

  await varrerJobsExpirados(db, AGORA);
  const job = await db.prepare('SELECT estado FROM provisioning_jobs WHERE id = ?')
    .bind(jobId).first();
  assert.equal(job.estado, 'expired');
  assert.equal(await auditsDoSweep(db, 'provisionamento.job_expirado', jobId), 1);

  // Retry no mesmo instante e mais tarde: o audit continua UM (o NOT EXISTS
  // fecha a porta a re-auditar o passado). A concorrência entre instâncias
  // está provada no teste intercalado do esgotamento acima.
  await varrerJobsExpirados(db, AGORA);
  await varrerJobsExpirados(db, new Date(AGORA.getTime() + 5 * 24 * 60 * MINUTO));
  assert.equal(await auditsDoSweep(db, 'provisionamento.job_expirado', jobId), 1);
});

// ── M4 — o AGENT_TOKEN é cunhado no claim: cada entrega invalida a anterior ─

const ativosDaLoja = async (m) => (await m.env.APP_DB.prepare(
  'SELECT COUNT(*) AS n FROM agent_tokens WHERE store_id = ? AND revogado_em IS NULL',
).bind('loja-a').first()).n;

test('M4 cenário 1: lease perdida e re-claim — o token A morre, o B é o único ativo', async () => {
  const m = await montar();
  await comJob(m);
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));
  const tokenA = job.payload.agent_token;
  assert.equal((await autenticarAgente(m.env.APP_DB, pedidoBearer(tokenA))).storeId, 'loja-a');

  // Lease estoura; passado o recuo, B reclama o MESMO job. O claim a meio
  // (204) é o que corre o sweep — o recuo conta desse instante.
  m.avancar(31);
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostB })).estado, 204);
  m.avancar(6);
  const deB = await m.pedir('/v1/provisioning/claim', { bearer: m.hostB });
  assert.equal(deB.estado, 200);
  assert.equal(m.json(deB).job.id, job.id);
  const tokenB = m.json(deB).job.payload.agent_token;
  assert.notEqual(tokenB, tokenA);

  // A deixa de autenticar IMEDIATAMENTE; B autentica; UM só ativo.
  await assert.rejects(autenticarAgente(m.env.APP_DB, pedidoBearer(tokenA)), { estado: 401 });
  assert.equal((await autenticarAgente(m.env.APP_DB, pedidoBearer(tokenB))).storeId, 'loja-a');
  assert.equal(await ativosDaLoja(m), 1);
  // Sem órfãos: duas linhas no histórico, uma revogada.
  const total = await m.env.APP_DB.prepare(
    'SELECT COUNT(*) AS n FROM agent_tokens WHERE store_id = ?',
  ).bind('loja-a').first();
  assert.equal(total.n, 2);
});

test('M4 cenário 2: segunda rotação — A e B inválidos, C válido, um só ativo', async () => {
  const m = await montar();
  const hostC = await criarHost(m.env.APP_DB, { id: 'host-c', pool: 'beta' });
  await comJob(m);

  const deA = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));
  const tokenA = deA.job.payload.agent_token;
  m.avancar(31);
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostB })).estado, 204);
  m.avancar(6); // recuo de 5 min contado do sweep
  const deB = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostB }));
  const tokenB = deB.job.payload.agent_token;
  m.avancar(31);
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostA })).estado, 204);
  m.avancar(16); // recuo de 15 min contado do sweep
  const rC = await m.pedir('/v1/provisioning/claim', { bearer: hostC });
  assert.equal(rC.estado, 200);
  const tokenC = m.json(rC).job.payload.agent_token;

  await assert.rejects(autenticarAgente(m.env.APP_DB, pedidoBearer(tokenA)), { estado: 401 });
  await assert.rejects(autenticarAgente(m.env.APP_DB, pedidoBearer(tokenB)), { estado: 401 });
  assert.equal((await autenticarAgente(m.env.APP_DB, pedidoBearer(tokenC))).storeId, 'loja-a');
  assert.equal(await ativosDaLoja(m), 1);
});

test('M4 cenário 3: dois claims concorrentes — um só vence, um só token, sem órfãos', async () => {
  const m = await montar();
  await comJob(m);
  const db = m.env.APP_DB;

  // B reclama «dentro» do batch de A: a base real entrega o job a B primeiro;
  // o batch de A corre a seguir e perde na guarda condicional.
  let interferiu = false;
  let batches = 0;
  m.env.APP_DB = {
    ...db,
    async batch(statements) {
      batches++;
      // O 1.º batch é o sweep; o 2.º é o do claim.
      if (!interferiu && batches === 2) {
        interferiu = true;
        const deB = await reclamarJob(db, { hostId: 'host-b', pool: 'beta', agora: AGORA });
        assert.ok(deB, 'B devia ter ganho o job');
      }
      return db.batch(statements);
    },
  };
  const r = await m.pedir('/v1/provisioning/claim', { bearer: m.hostA });
  assert.ok(interferiu);
  // A perdeu: 204, e nem job nem tokens foram alterados por ele.
  assert.equal(r.estado, 204);
  const job = await jobDeProvisionamento(db, 'loja-a');
  assert.equal(job.estado, 'running');
  assert.equal(job.host_id, 'host-b');
  const tokens = await db.prepare('SELECT token_hash, revogado_em FROM agent_tokens').bind().all();
  assert.equal(tokens.results.length, 1); // só o de B
  assert.equal(tokens.results[0].revogado_em, null);
  const atribuicoes = await db.prepare(
    "SELECT COUNT(*) AS n FROM audit_log WHERE acao = 'provisionamento.job_atribuido'",
  ).bind().first();
  assert.equal(atribuicoes.n, 1); // e só uma atribuição no audit
});

test('M4 cenário 4: falha do batch deixa tudo coerente — sem revogação parcial', async () => {
  const m = await montar();
  await comJob(m);
  const db = m.env.APP_DB;

  // Um claim normal: token A ativo.
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));
  const tokenA = job.payload.agent_token;
  // A lease estoura e o sweep reenfileira (claim de B fica sem trabalho).
  m.avancar(31);
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostB })).estado, 204);
  m.avancar(6);

  // Sabotagem: o INSERT do token novo falha DENTRO do batch — o rollback tem
  // de repor tudo: job pending, token A ativo, nenhum token novo.
  m.env.APP_DB = {
    ...db,
    prepare(sql) {
      const statement = db.prepare(sql);
      if (sql.includes('INSERT INTO agent_tokens')) {
        return { ...statement, run: async () => { throw new Error('falha simulada'); } };
      }
      return statement;
    },
  };
  const r = await m.pedir('/v1/provisioning/claim', { bearer: m.hostB });
  assert.equal(r.estado, 500);
  m.env.APP_DB = db;

  const depois = await db.prepare(
    'SELECT estado, host_id, attempts FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.deepEqual({ ...depois }, { estado: 'pending', host_id: null, attempts: 1 });
  // Token A intacto e é o único; nenhum token novo ficou órfão.
  assert.equal((await autenticarAgente(db, pedidoBearer(tokenA))).storeId, 'loja-a');
  const tokens = await db.prepare('SELECT token_hash, revogado_em FROM agent_tokens').bind().all();
  assert.equal(tokens.results.length, 1);
  assert.equal(tokens.results[0].revogado_em, null);
});

// ── BLOCKER — claims concorrentes do MESMO host ─────────────────────────────
//
// A guarda de entrega é o claim_nonce: dois claims do mesmo host deixam o job
// running com o MESMO host_id, e só o nonce distingue o vencedor. O perdedor
// não pode revogar o token do vencedor nem gravar um token nunca entregue.

test('BLOCKER: dois claims concorrentes do MESMO host — o perdedor não toca nos tokens', async () => {
  const m = await montar();
  await comJob(m);
  const db = m.env.APP_DB;

  // O segundo claim do MESMO host corre «dentro» do batch do primeiro: a base
  // real entrega o job ao segundo; o batch do primeiro corre a seguir e perde
  // a transição — e sem o nonce a guarda antiga (id + running + host_id)
  // deixava o primeiro revogar o token do segundo.
  let interferiu = false;
  let batches = 0;
  let tokenEntregue = null;
  m.env.APP_DB = {
    ...db,
    async batch(statements) {
      batches++;
      // O 1.º batch é o sweep; o 2.º é o do claim.
      if (!interferiu && batches === 2) {
        interferiu = true;
        const segundo = await reclamarJob(db, { hostId: 'host-a', pool: 'beta', agora: AGORA });
        assert.ok(segundo, 'o segundo claim devia ter ganho o job');
        tokenEntregue = segundo.job.payload.agent_token;
      }
      return db.batch(statements);
    },
  };
  const r = await m.pedir('/v1/provisioning/claim', { bearer: m.hostA });
  assert.ok(interferiu);
  assert.equal(r.estado, 204); // o primeiro perdeu — nem resposta de entrega

  // O token ENTREGUE ao segundo claim do mesmo host continua válido: é o
  // único ativo, nenhum órfão ficou gravado, e só uma atribuição foi auditada.
  assert.equal((await autenticarAgente(db, pedidoBearer(tokenEntregue))).storeId, 'loja-a');
  assert.equal(await ativosDaLoja(m), 1);
  const tokens = await db.prepare('SELECT token_hash, revogado_em FROM agent_tokens').bind().all();
  assert.equal(tokens.results.length, 1);
  assert.equal(tokens.results[0].revogado_em, null);
  const atribuicoes = await db.prepare(
    "SELECT COUNT(*) AS n FROM audit_log WHERE acao = 'provisionamento.job_atribuido'",
  ).bind().first();
  assert.equal(atribuicoes.n, 1);
});

test('BLOCKER: três claims concorrentes do MESMO host — uma só entrega, zero órfãos', async () => {
  const m = await montar();
  await comJob(m);
  const db = m.env.APP_DB;

  // Três em voo: o 1.º é o pedido HTTP; dentro do batch dele correm o 2.º e o
  // 3.º. O 2.º ganha; o 3.º e o 1.º perdem.
  let interferiu = false;
  let batches = 0;
  let tokenEntregue = null;
  m.env.APP_DB = {
    ...db,
    async batch(statements) {
      batches++;
      if (!interferiu && batches === 2) {
        interferiu = true;
        const segundo = await reclamarJob(db, { hostId: 'host-a', pool: 'beta', agora: AGORA });
        assert.ok(segundo, 'o 2.º claim devia ter ganho o job');
        tokenEntregue = segundo.job.payload.agent_token;
        const terceiro = await reclamarJob(db, { hostId: 'host-a', pool: 'beta', agora: AGORA });
        assert.equal(terceiro, null); // 3.º perde: já não há nada pending
      }
      return db.batch(statements);
    },
  };
  const r = await m.pedir('/v1/provisioning/claim', { bearer: m.hostA });
  assert.ok(interferiu);
  assert.equal(r.estado, 204);

  assert.equal((await autenticarAgente(db, pedidoBearer(tokenEntregue))).storeId, 'loja-a');
  assert.equal(await ativosDaLoja(m), 1);
  const tokens = await db.prepare('SELECT COUNT(*) AS n FROM agent_tokens').bind().first();
  assert.equal(tokens.n, 1); // zero tokens órfãos
  const atribuicoes = await db.prepare(
    "SELECT COUNT(*) AS n FROM audit_log WHERE acao = 'provisionamento.job_atribuido'",
  ).bind().first();
  assert.equal(atribuicoes.n, 1);
});

test('BLOCKER: retry por timeout do MESMO host não invalida a credencial do primeiro claim', async () => {
  const m = await montar();
  await comJob(m);
  const db = m.env.APP_DB;

  // O primeiro claim está «em voo» (o host não chegou a ver a resposta); o
  // host repete por timeout. Dentro do batch do RETRY corre o primeiro — é
  // ele que ganha e recebe T1; o retry perde e recebe 204. O retry não pode
  // ter revogado T1: é a credencial que o host vai usar.
  let interferiu = false;
  let batches = 0;
  let tokenDoPrimeiro = null;
  m.env.APP_DB = {
    ...db,
    async batch(statements) {
      batches++;
      if (!interferiu && batches === 2) {
        interferiu = true;
        const primeiro = await reclamarJob(db, { hostId: 'host-a', pool: 'beta', agora: AGORA });
        assert.ok(primeiro, 'o primeiro claim devia ter ganho o job');
        tokenDoPrimeiro = primeiro.job.payload.agent_token;
      }
      return db.batch(statements);
    },
  };
  const r = await m.pedir('/v1/provisioning/claim', { bearer: m.hostA });
  assert.ok(interferiu);
  assert.equal(r.estado, 204); // o retry perdeu — e não invalidou nada

  assert.equal((await autenticarAgente(db, pedidoBearer(tokenDoPrimeiro))).storeId, 'loja-a');
  assert.equal(await ativosDaLoja(m), 1);
  const tokens = await db.prepare('SELECT COUNT(*) AS n FROM agent_tokens').bind().first();
  assert.equal(tokens.n, 1);
});

// ── Audit — a atribuição commita com a entrega ou não commita nada ──────────

test('audit: uma falha do INSERT de audit faz rollback da entrega — a credencial anterior sobrevive', async () => {
  const m = await montar();
  await comJob(m);
  const db = m.env.APP_DB;

  // Um claim normal: token A ativo.
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));
  const tokenA = job.payload.agent_token;
  m.avancar(31);
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostB })).estado, 204);
  m.avancar(6);

  // Sabotagem: o audit da atribuição falha DENTRO do batch do claim. Com o
  // audit na mesma unidade tudo-ou-nada, a entrega INTEIRA faz rollback: o
  // job volta a pending, o token A continua ativo, nenhum token novo fica
  // órfão, nenhum audit fica a meio. O host recebe 500 e repete o claim — a
  // loja nunca fica sem credencial válida conhecida por causa de telemetria.
  m.env.APP_DB = {
    ...db,
    prepare(sql) {
      const statement = db.prepare(sql);
      if (sql.includes('INSERT INTO audit_log')) {
        return { ...statement, run: async () => { throw new Error('audit em baixo (simulado)'); } };
      }
      return statement;
    },
  };
  const r = await m.pedir('/v1/provisioning/claim', { bearer: m.hostB });
  assert.equal(r.estado, 500);
  m.env.APP_DB = db;

  const depois = await db.prepare(
    'SELECT estado, host_id, attempts FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.deepEqual({ ...depois }, { estado: 'pending', host_id: null, attempts: 1 });
  assert.equal((await autenticarAgente(db, pedidoBearer(tokenA))).storeId, 'loja-a');
  const tokens = await db.prepare('SELECT token_hash, revogado_em FROM agent_tokens').bind().all();
  assert.equal(tokens.results.length, 1);
  assert.equal(tokens.results[0].revogado_em, null);
  const atribuicoes = await db.prepare(
    "SELECT COUNT(*) AS n FROM audit_log WHERE acao = 'provisionamento.job_atribuido'",
  ).bind().first();
  assert.equal(atribuicoes.n, 1); // só a do primeiro claim; a falhada não ficou

  // E a tentativa seguinte, sem a sabotagem, entrega normalmente.
  const deB = await m.pedir('/v1/provisioning/claim', { bearer: m.hostB });
  assert.equal(deB.estado, 200);
});

// ── LOW — last_error nunca guarda um segredo em claro ───────────────────────

test('LOW: um AGENT_TOKEN incluído no erro do host é redigido — plaintext nunca em D1/dashboard/audit', async () => {
  const m = await montar();
  await comJob(m);
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));
  const token = job.payload.agent_token;

  const r = await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
    bearer: m.hostA,
    corpo: { estado: 'failed', erro: `falhou com credencial ${token} no host`, claim_nonce: job.claim_nonce },
  });
  assert.equal(r.estado, 200);

  // O last_error persistido não contém o token — contém a redação.
  const gravado = await m.env.APP_DB.prepare(
    'SELECT last_error FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.ok(!gravado.last_error.includes(token));
  assert.ok(gravado.last_error.includes('[redigido]'));

  // Nem o dashboard, nem o audit o veem.
  const visao = await jobDeProvisionamento(m.env.APP_DB, 'loja-a');
  assert.ok(!JSON.stringify(visao).includes(token));
  const auditoria = await m.env.APP_DB.prepare('SELECT * FROM audit_log').bind().all();
  assert.ok(!JSON.stringify(auditoria.results).includes(token));

  // E a reentrega do MESMO erro bruto continua idempotente: a comparação é
  // feita sobre o valor já redigido.
  const replay = await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
    bearer: m.hostA,
    corpo: { estado: 'failed', erro: `falhou com credencial ${token} no host`, claim_nonce: job.claim_nonce },
  });
  assert.equal(replay.estado, 200);
  assert.equal(m.json(replay).idempotente, true);
});

// A redação é por FORMA e sem fronteiras de palavra: qualquer sequência
// base64url de 43+ caracteres é redigida ANTES do truncamento. Cada caso
// monta um job novo (o anterior fecha `failed` e abre recuperação) e prova
// que o token não persiste em claro — falsos positivos conservadores (texto
// colado redigido junto) são aceites de propósito.
test('LOW: last_error adversarial — token colado, encapsulado ou a atravessar o limite nunca persiste', async () => {
  const m = await montar();
  // Um token com a forma real, para todos os casos (o valor não precisa de
  // existir na base — a redação é pela forma).
  const token = 'A'.repeat(43);
  const casos = [
    ['sozinho', token],
    ['Bearer colado', `Bearer${token}`],
    ['prefixo colado', `x${token}`],
    ['sufixo colado', `${token}x`],
    ['sufixo com separador base64url', `${token}-bak`],
    ['rótulo colado', `AGENT_TOKEN_${token}`],
    ['dois tokens colados', `${token}${'B'.repeat(43)}`],
    ['percent-encoding antes', `%3D${token}`],
    ['JSON/repr', `{"erro":"falhou ${token} ao gravar"}`],
    // No limite de 500, o corte pode levar parte do próprio marcador — o
    // invariante é o token (e qualquer fragmento dele) nunca persistir.
    ['a atravessar o limite de 500', `${'á'.repeat(495)}${token}`, false],
    ['dentro do limite', `${'á'.repeat(400)}${token}${'á'.repeat(57)}`],
  ];
  for (const [nome, erro, esperaRedigido = true] of casos) {
    await comJob(m);
    const r = await m.pedir('/v1/provisioning/claim', { bearer: m.hostA });
    assert.equal(r.estado, 200, nome);
    const { job } = m.json(r);
    const res = await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
      bearer: m.hostA,
      corpo: { estado: 'failed', erro, claim_nonce: job.claim_nonce },
    });
    assert.equal(res.estado, 200, nome);
    const gravado = await m.env.APP_DB.prepare(
      'SELECT last_error FROM provisioning_jobs WHERE id = ?',
    ).bind(job.id).first();
    assert.ok(!gravado.last_error.includes(token), `${nome}: token persistiu em claro`);
    // Nem um fragmento inicial do token — o corte de 500 não pode salvar um
    // pedaço de credencial.
    assert.ok(
      !gravado.last_error.includes(token.slice(0, 8)),
      `${nome}: fragmento do token persistiu`,
    );
    assert.ok(gravado.last_error.includes('[redigido]') || !esperaRedigido, nome);
    assert.ok(gravado.last_error.length <= 500, nome);
  }
});

// ── M4 transição — jobs provisionar/2 existentes ────────────────────────────

// Insere um job pendente à mão, no formato e instante pedidos — é assim que
// se montam cenários de formato antigo ou de payload corrompido.
async function inserirJobManual(m, { id, payload, criadoEm }) {
  await m.env.APP_DB.prepare(
    `INSERT INTO provisioning_jobs
       (id, store_id, host_id, pool, tipo, estado, payload, desired_revision,
        created_at, expires_at)
     VALUES (?, 'loja-a', NULL, 'beta', 'provisionar', 'pending', ?, 1, ?, ?)`,
  ).bind(
    id, payload, criadoEm.toISOString(),
    new Date(criadoEm.getTime() + 7 * 24 * 60 * MINUTO).toISOString(),
  ).run();
}

test('M4 transição: um job provisionar/2 é reclamado sem KEK antiga e fica em /3', async () => {
  const m = await montar();
  // O env do cenário NÃO tem CREDENTIALS_KEKS — e pior: mete-se lixo no
  // segredo para provar que o claim nem o lê.
  m.env.CREDENTIALS_KEKS = 'lixo que ninguém devia conseguir usar';
  const tokenAntigo = await criarAgentToken(m.env.APP_DB, { storeId: 'loja-a' });
  const payloadV2 = JSON.stringify({
    versao: 'provisionar/2',
    slug: LOJA.slug,
    nome: LOJA.nome,
    desired_revision: 1,
    agent_token_envelope: {
      ciphertext: 'AAAA', iv: 'AAAA', wrapped_dek: 'AAAA', wrapped_dek_iv: 'AAAA',
      kek_version: 1,
    },
  });
  await inserirJobManual(m, { id: 'job-v2', payload: payloadV2, criadoEm: AGORA });

  const r = await m.pedir('/v1/provisioning/claim', { bearer: m.hostA });
  assert.equal(r.estado, 200);
  const { job } = m.json(r);
  assert.equal(job.id, 'job-v2');
  assert.equal(job.payload.versao, 'provisionar/3');
  assert.equal(job.payload.agent_token_envelope, undefined);
  const tokenNovo = job.payload.agent_token;
  assert.notEqual(tokenNovo, tokenAntigo);

  // O job persistido está no formato novo, sem material secreto antigo.
  const gravado = await m.env.APP_DB.prepare(
    'SELECT payload FROM provisioning_jobs WHERE id = ?',
  ).bind('job-v2').first();
  const persistido = JSON.parse(gravado.payload);
  assert.equal(persistido.versao, 'provisionar/3');
  assert.equal(persistido.agent_token_envelope, undefined);
  assert.ok(!gravado.payload.includes('ciphertext'));

  // O token antigo foi revogado na entrega; o novo autentica; um só ativo.
  await assert.rejects(autenticarAgente(m.env.APP_DB, pedidoBearer(tokenAntigo)), { estado: 401 });
  assert.equal((await autenticarAgente(m.env.APP_DB, pedidoBearer(tokenNovo))).storeId, 'loja-a');
  assert.equal(await ativosDaLoja(m), 1);
});

test('M4 transição: um envelope v2 corrompido não impede o claim', async () => {
  const m = await montar();
  m.env.CREDENTIALS_KEKS = '{"1": "kek-que-ja-nao-serve"}';
  const payloadV2 = JSON.stringify({
    versao: 'provisionar/2',
    slug: LOJA.slug,
    nome: LOJA.nome,
    desired_revision: 1,
    agent_token_envelope: { ciphertext: 12345, lixo: true }, // corrompido
  });
  await inserirJobManual(m, { id: 'job-v2-partido', payload: payloadV2, criadoEm: AGORA });

  const r = await m.pedir('/v1/provisioning/claim', { bearer: m.hostA });
  assert.equal(r.estado, 200);
  assert.equal(m.json(r).job.payload.versao, 'provisionar/3');
  assert.match(m.json(r).job.payload.agent_token, /^[A-Za-z0-9_-]{43}$/);
});

// ── HIGH-2 — um job venenoso nunca bloqueia o pool ──────────────────────────

test('HIGH-2: payloads estruturalmente inválidos falham com erro seguro; o saudável passa', async () => {
  const m = await montar();
  const venenos = [
    ['job-json-partido', 'não é json', 'payload não é JSON válido'],
    ['job-nao-objeto', '"texto"', 'payload não é um objeto'],
    ['job-versao-antiga', JSON.stringify({
      versao: 'provisionar/1', slug: 'x', nome: 'x', desired_revision: 1,
    }), 'versão de payload não suportada'],
    ['job-sem-slug', JSON.stringify({
      versao: 'provisionar/3', nome: 'x', desired_revision: 1,
    }), 'payload estruturalmente inválido'],
  ];
  // Venenosos criados ANTES do saudável: sem o HIGH-2, o primeiro candidato
  // bloqueava todos os seguintes para sempre (ou dava 500 a cada poll).
  let criadoEm = new Date(AGORA.getTime() - 10 * MINUTO);
  for (const [id, payload] of venenos) {
    await inserirJobManual(m, { id, payload, criadoEm });
    criadoEm = new Date(criadoEm.getTime() + MINUTO);
  }
  // O saudável é inserido à mão também: a criação pelo wizard estaria
  // bloqueada pela guarda da loja (há jobs pending), e o que está em teste
  // é o POOL, não a criação.
  await inserirJobManual(m, {
    id: 'job-saudavel',
    payload: JSON.stringify({
      versao: 'provisionar/3', slug: LOJA.slug, nome: LOJA.nome, desired_revision: 1,
    }),
    criadoEm,
  });

  const r = await m.pedir('/v1/provisioning/claim', { bearer: m.hostA });
  assert.equal(r.estado, 200); // NUNCA um 500 pelo candidato venenoso
  const entregue = m.json(r).job;
  assert.equal(entregue.id, 'job-saudavel');

  // Os quatro ficam failed, com erro seguro — e o claim seguinte já não os vê.
  for (const [id, , motivo] of venenos) {
    const job = await m.env.APP_DB.prepare(
      'SELECT estado, last_error, finished_at FROM provisioning_jobs WHERE id = ?',
    ).bind(id).first();
    assert.equal(job.estado, 'failed', id);
    assert.equal(job.last_error, motivo, id);
    assert.ok(job.finished_at !== null, id);
  }
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostB })).estado, 204);
  // E o audit regista a falha com o motivo — sem conteúdo do payload.
  const falhas = await m.env.APP_DB.prepare(
    "SELECT depois FROM audit_log WHERE acao = 'provisionamento.job_falhado'",
  ).bind().all();
  assert.equal(falhas.results.length, venenos.length);
});

// ── M3 — o limite do corpo em bytes, sem depender do Content-Length ─────────

test('M3: corpo acima do limite sem Content-Length é 413', async () => {
  const m = await montar();
  await comJob(m);
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));
  const grande = JSON.stringify({ passo: 'a'.repeat(20 * 1024) });
  const r = await m.pedir(`/v1/provisioning/${job.id}/passo`, {
    bearer: m.hostA,
    corpoStream: new ReadableStream({
      start(controlador) {
        controlador.enqueue(new TextEncoder().encode(grande));
        controlador.close();
      },
    }),
  });
  assert.equal(r.estado, 413);
  // E o job não ficou corrompido pelo pedido recusado.
  const intacto = await jobDeProvisionamento(m.env.APP_DB, 'loja-a');
  assert.equal(intacto.passo, null);
});

test('M3: corpo pequeno em stream (sem Content-Length) continua a funcionar', async () => {
  const m = await montar();
  await comJob(m);
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));
  const r = await m.pedir(`/v1/provisioning/${job.id}/passo`, {
    bearer: m.hostA,
    corpoStream: new ReadableStream({
      start(controlador) {
        controlador.enqueue(new TextEncoder().encode(
          JSON.stringify({ passo: 'env', claim_nonce: job.claim_nonce }),
        ));
        controlador.close();
      },
    }),
  });
  assert.equal(r.estado, 200);
});

// ── LOW-2 — cada worker fecha sobre o seu próprio relógio ───────────────────

test('LOW-2: dois workers com relógios diferentes não se contaminam', async () => {
  const m = await montar();
  const relogioX = new Date(AGORA.getTime() + 60 * MINUTO);
  const relogioY = new Date(AGORA.getTime() + 24 * 60 * MINUTO);
  const workerX = criarWorker({ relogio: () => relogioX });
  const workerY = criarWorker({ relogio: () => relogioY });

  const LOJA_B = { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' };
  const LOJA_C = { id: 'loja-c', slug: 'loja-c', nome: 'Loja C' };
  await criarLoja(m.env.APP_DB, LOJA_B);
  await criarLoja(m.env.APP_DB, LOJA_C);
  for (const loja of [LOJA, LOJA_B, LOJA_C]) {
    await criarJobDeProvisionamento(m.env.APP_DB, {
      loja, desiredRevision: 1, ator: 'user-ana', pool: 'beta', agora: AGORA,
    });
  }

  const reclamar = async (worker, bearer) => {
    const resposta = await worker.fetch(
      new Request(`https://${AGENTE}/v1/provisioning/claim`, {
        method: 'POST', headers: { Authorization: `Bearer ${bearer}` },
      }),
      m.env,
    );
    return { estado: resposta.status, corpo: await resposta.json() };
  };

  // Intercalado: X, Y, X outra vez — cada worker continua no SEU relógio, sem
  // estado de módulo partilhado entre instâncias.
  const deX = await reclamar(workerX, m.hostA);
  assert.equal(deX.estado, 200);
  assert.equal(deX.corpo.job.lease_expira_em, leaseDe(relogioX));

  const deY = await reclamar(workerY, m.hostB);
  assert.equal(deY.estado, 200);
  assert.equal(deY.corpo.job.lease_expira_em, leaseDe(relogioY));

  const deXOutra = await reclamar(workerX, m.hostA);
  assert.equal(deXOutra.estado, 200);
  assert.equal(deXOutra.corpo.job.lease_expira_em, leaseDe(relogioX));
});

// ── B1 — regressão: a suite não depende da data do sistema ──────────────────

test('B1: o comportamento deriva só do relógio injetado, em qualquer data', async () => {
  // Cenário com o relógio num futuro longínquo relativamente ao AGORA fixo.
  const futuro = new Date('2031-05-05T00:00:00.000Z');
  const m1 = await montar({ agoraInicial: futuro });
  await comJob(m1);
  const r1 = await m1.pedir('/v1/provisioning/claim', { bearer: m1.hostA });
  assert.equal(r1.estado, 200);
  assert.equal(m1.json(r1).job.lease_expira_em, leaseDe(futuro));

  // E noutro com o relógio no passado: criar e reclamar no mesmo instante
  // funciona igual — nada consulta a data real do sistema.
  const passado = new Date('2020-01-15T08:30:00.000Z');
  const m2 = await montar({ agoraInicial: passado });
  await comJob(m2);
  const r2 = await m2.pedir('/v1/provisioning/claim', { bearer: m2.hostA });
  assert.equal(r2.estado, 200);
  assert.equal(m2.json(r2).job.lease_expira_em, leaseDe(passado));

  // E a expiração por TTL é igualmente relativa ao relógio injetado.
  m2.avancar(8 * 24 * 60);
  assert.equal((await m2.pedir('/v1/provisioning/claim', { bearer: m2.hostB })).estado, 204);
  const expirado = await jobDeProvisionamento(m2.env.APP_DB, 'loja-a');
  assert.equal(expirado.estado, 'expired');
});

test('o agent token não fica no audit, na base nem em leituras do dashboard', async () => {
  const m = await montar();
  await comJob(m);
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));
  await m.pedir(`/v1/provisioning/${job.id}/passo`, {
    bearer: m.hostA, corpo: { passo: 'token', claim_nonce: job.claim_nonce },
  });
  await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
    bearer: m.hostA, corpo: { estado: 'succeeded', claim_nonce: job.claim_nonce },
  });
  const token = job.payload.agent_token;

  const auditoria = await m.env.APP_DB.prepare('SELECT * FROM audit_log').all();
  assert.ok(auditoria.results.length >= 2);
  assert.ok(!JSON.stringify(auditoria.results).includes(token));

  // A leitura do dashboard nunca traz payload, token nem claim_nonce.
  const visao = await jobDeProvisionamento(m.env.APP_DB, 'loja-a');
  assert.ok(!JSON.stringify(visao).includes(token));
  assert.ok(!('payload' in visao));
  assert.ok(!('claim_nonce' in visao));

  // E o plaintext não existe em NENHUMA coluna de texto da APP D1: varre
  // todas as tabelas à procura do valor bruto.
  const { results: tabelas } = await m.env.APP_DB.prepare(
    "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'",
  ).bind().all();
  const encontrado = [];
  for (const { name: tabela } of tabelas) {
    const { results: colunas } = await m.env.APP_DB.prepare(`PRAGMA table_info(${tabela})`).bind().all();
    for (const coluna of colunas) {
      const { n } = await m.env.APP_DB.prepare(
        `SELECT COUNT(*) AS n FROM ${tabela} WHERE CAST(${coluna.name} AS TEXT) LIKE ?`,
      ).bind(`%${token}%`).first();
      if (n > 0) encontrado.push(`${tabela}.${coluna.name}`);
    }
  }
  assert.deepEqual(encontrado, [], `plaintext encontrado em: ${encontrado.join(', ')}`);
});

// ── HIGH — ATTEMPT IDENTITY: o claim_nonce é o identificador da tentativa ───
//
// O cenário do reviewer: o MESMO host ganha a tentativa 1 (nonce N1), a lease
// expira, o MESMO host ganha a tentativa 2 (nonce N2). Mensagens atrasadas de
// N1 nunca podem atuar sobre N2 — e o resultado legítimo de N2 é aceite.

test('HIGH: passo/resultado atrasados da tentativa 1 (mesmo host) nunca atuam sobre a tentativa 2', async () => {
  const m = await montar();
  await comJob(m);

  // Tentativa 1 — host A, nonce N1.
  const deA1 = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA })).job;
  const n1 = deA1.claim_nonce;

  // A lease expira; o sweep reenfileira (nonce limpo) e o MESMO host ganha a
  // tentativa 2 — nonce N2, diferente.
  m.avancar(31);
  assert.equal((await m.pedir('/v1/provisioning/claim', { bearer: m.hostB })).estado, 204);
  m.avancar(6);
  const deA2 = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA })).job;
  const n2 = deA2.claim_nonce;
  assert.equal(deA2.id, deA1.id);
  assert.notEqual(n2, n1);

  // Passo atrasado de N1: rejeitado (409), e não altera o passo de N2.
  assert.equal(
    (await m.pedir(`/v1/provisioning/${deA1.id}/passo`, {
      bearer: m.hostA, corpo: { passo: 'env', claim_nonce: n1 },
    })).estado,
    409,
  );
  let intacto = await m.env.APP_DB.prepare(
    'SELECT estado, passo, claim_nonce, attempts FROM provisioning_jobs WHERE id = ?',
  ).bind(deA1.id).first();
  assert.deepEqual(
    { estado: intacto.estado, passo: intacto.passo, claim_nonce: intacto.claim_nonce },
    { estado: 'running', passo: null, claim_nonce: n2 },
  );

  // O passo de N2 passa normalmente.
  assert.equal(
    (await m.pedir(`/v1/provisioning/${deA1.id}/passo`, {
      bearer: m.hostA, corpo: { passo: 'env', claim_nonce: n2 },
    })).estado,
    200,
  );

  // Resultado succeeded atrasado de N1: rejeitado; N2 continua running.
  assert.equal(
    (await m.pedir(`/v1/provisioning/${deA1.id}/resultado`, {
      bearer: m.hostA, corpo: { estado: 'succeeded', claim_nonce: n1 },
    })).estado,
    409,
  );
  // Resultado failed atrasado de N1: idem.
  assert.equal(
    (await m.pedir(`/v1/provisioning/${deA1.id}/resultado`, {
      bearer: m.hostA, corpo: { estado: 'failed', erro: 'velho', claim_nonce: n1 },
    })).estado,
    409,
  );
  intacto = await m.env.APP_DB.prepare(
    'SELECT estado, passo, claim_nonce FROM provisioning_jobs WHERE id = ?',
  ).bind(deA1.id).first();
  assert.deepEqual(
    { estado: intacto.estado, passo: intacto.passo, claim_nonce: intacto.claim_nonce },
    { estado: 'running', passo: 'env', claim_nonce: n2 },
  );

  // O resultado REAL da tentativa 2 é aceite — é isto que o desenho antigo
  // quebrava (o resultado de N2 recebia 409 depois do de N1 fechar o job).
  const leg = await m.pedir(`/v1/provisioning/${deA1.id}/resultado`, {
    bearer: m.hostA, corpo: { estado: 'failed', erro: 'falhou de verdade', claim_nonce: n2 },
  });
  assert.equal(leg.estado, 200);

  // O terminal fica com o nonce da tentativa que o fechou.
  const final = await m.env.APP_DB.prepare(
    'SELECT estado, last_error, claim_nonce FROM provisioning_jobs WHERE id = ?',
  ).bind(deA1.id).first();
  assert.deepEqual(
    { estado: final.estado, last_error: final.last_error, claim_nonce: final.claim_nonce },
    { estado: 'failed', last_error: 'falhou de verdade', claim_nonce: n2 },
  );

  // Nem o MESMO conteúdo do resultado aceite é idempotente com o nonce velho:
  // idempotência é por (job, nonce), nunca por job.
  assert.equal(
    (await m.pedir(`/v1/provisioning/${deA1.id}/resultado`, {
      bearer: m.hostA, corpo: { estado: 'failed', erro: 'falhou de verdade', claim_nonce: n1 },
    })).estado,
    409,
  );
});

test('HIGH: idempotência por tentativa — mesmo (job, nonce) reenvia; mesmo nonce divergente é conflito', async () => {
  const m = await montar();
  await comJob(m);
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));

  const erroBruto = 'falhou no passo das bases';
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
      bearer: m.hostA, corpo: { estado: 'failed', erro: erroBruto, claim_nonce: job.claim_nonce },
    })).estado,
    200,
  );
  // Retry HTTP da MESMA tentativa, mesmo resultado: idempotente.
  const replay = await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
    bearer: m.hostA, corpo: { estado: 'failed', erro: erroBruto, claim_nonce: job.claim_nonce },
  });
  assert.equal(replay.estado, 200);
  assert.equal(m.json(replay).idempotente, true);
  // Mesma tentativa, resultado diferente: conflito.
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
      bearer: m.hostA, corpo: { estado: 'succeeded', claim_nonce: job.claim_nonce },
    })).estado,
    409,
  );
  assert.equal(
    (await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
      bearer: m.hostA,
      corpo: { estado: 'failed', erro: 'outro erro', claim_nonce: job.claim_nonce },
    })).estado,
    409,
  );
});

// ── HIGH-2 concorrência — um job venenoso falha exatamente uma vez ──────────

test('HIGH-2: dois hosts marcam o mesmo job venenoso no mesmo instante — um só audit terminal', async () => {
  const m = await montar();
  await inserirJobManual(m, {
    id: 'job-venenoso', payload: 'não é json', criadoEm: AGORA,
  });
  const db = m.env.APP_DB;

  // B vê o venenoso «dentro» do batch do marcador de A e marca-o primeiro,
  // no MESMO instante (mesmo finished_at). Sem a guarda de transição real +
  // NOT EXISTS, o audit de A duplicava o de B.
  let interferiu = false;
  let batches = 0;
  m.env.APP_DB = {
    ...db,
    async batch(statements) {
      batches++;
      // O 1.º batch é o sweep; o 2.º é o marcador de job venenoso.
      if (!interferiu && batches === 2) {
        interferiu = true;
        const deB = await reclamarJob(db, { hostId: 'host-b', pool: 'beta', agora: AGORA });
        assert.equal(deB, null); // B marcou o venenoso e não havia mais nada
      }
      return db.batch(statements);
    },
  };
  const r = await m.pedir('/v1/provisioning/claim', { bearer: m.hostA });
  assert.ok(interferiu);
  assert.equal(r.estado, 204); // A perdeu o marcador e não havia mais nada

  const job = await db.prepare(
    'SELECT estado, last_error FROM provisioning_jobs WHERE id = ?',
  ).bind('job-venenoso').first();
  assert.equal(job.estado, 'failed');
  assert.equal(job.last_error, 'payload não é JSON válido');
  // Exatamente UM audit terminal — o do vencedor da corrida.
  const falhas = await db.prepare(
    "SELECT COUNT(*) AS n FROM audit_log WHERE acao = 'provisionamento.job_falhado' AND alvo = ?",
  ).bind('job-venenoso').first();
  assert.equal(falhas.n, 1);
});

// ── Audit do resultado — terminal e audit são uma unidade tudo-ou-nada ──────

test('audit do resultado: se o audit falha, o terminal faz rollback; o retry fecha com exatamente um audit', async () => {
  const m = await montar();
  await comJob(m);
  const db = m.env.APP_DB;
  const { job } = m.json(await m.pedir('/v1/provisioning/claim', { bearer: m.hostA }));

  // Sabotagem: o INSERT de audit falha DENTRO do batch do resultado. O
  // rollback tem de repor tudo: o job continua running e não fica audit a
  // meio — nunca um terminal sem audit da aceitação.
  m.env.APP_DB = {
    ...db,
    prepare(sql) {
      const statement = db.prepare(sql);
      if (sql.includes('INSERT INTO audit_log')) {
        return { ...statement, run: async () => { throw new Error('audit em baixo (simulado)'); } };
      }
      return statement;
    },
  };
  const falhou = await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
    bearer: m.hostA, corpo: { estado: 'succeeded', claim_nonce: job.claim_nonce },
  });
  assert.equal(falhou.estado, 500);
  m.env.APP_DB = db;

  const aindaVivo = await db.prepare(
    'SELECT estado, finished_at FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.deepEqual({ ...aindaVivo }, { estado: 'running', finished_at: null });
  const semAudit = await db.prepare(
    "SELECT COUNT(*) AS n FROM audit_log WHERE acao = 'provisionamento.job_resultado' AND alvo = ?",
  ).bind(job.id).first();
  assert.equal(semAudit.n, 0);

  // O retry (sem sabotagem) fecha o job E grava o audit na mesma unidade.
  const retry = await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
    bearer: m.hostA, corpo: { estado: 'succeeded', claim_nonce: job.claim_nonce },
  });
  assert.equal(retry.estado, 200);
  const final = await db.prepare(
    'SELECT estado FROM provisioning_jobs WHERE id = ?',
  ).bind(job.id).first();
  assert.equal(final.estado, 'succeeded');
  const umAudit = await db.prepare(
    "SELECT COUNT(*) AS n FROM audit_log WHERE acao = 'provisionamento.job_resultado' AND alvo = ?",
  ).bind(job.id).first();
  assert.equal(umAudit.n, 1);

  // E a reentrega idempotente NÃO duplica o audit.
  const idem = await m.pedir(`/v1/provisioning/${job.id}/resultado`, {
    bearer: m.hostA, corpo: { estado: 'succeeded', claim_nonce: job.claim_nonce },
  });
  assert.equal(idem.estado, 200);
  assert.equal(m.json(idem).idempotente, true);
  const continuaUm = await db.prepare(
    "SELECT COUNT(*) AS n FROM audit_log WHERE acao = 'provisionamento.job_resultado' AND alvo = ?",
  ).bind(job.id).first();
  assert.equal(continuaUm.n, 1);
});

// ── M2-C (contrato congelado) — o execution ledger é keyed por tentativa ────

test('M2-C contrato: o execution ledger documentado é keyed por (job_id, claim_nonce)', () => {
  const doc = readFileSync(
    new URL('../../docs/architecture/BETA-ARCHITECTURE.md', import.meta.url),
    'utf8',
  );
  // Uma linha por tentativa de execução, não por job: a identidade da
  // tentativa é o par (command_id, claim_nonce).
  assert.ok(doc.includes('(command_id, claim_nonce)'), 'ledger por tentativa não documentado');
  // Mesmo job + nonce novo = tentativa nova: recomeça do passo 1, sem
  // reutilizar o resultado anterior.
  assert.ok(doc.includes('mesmo command_id + claim_nonce NOVO'));
  assert.ok(doc.includes('recomeçar do passo 1'));
  // Mesmo job + mesmo nonce = não reexecutar, reenviar o resultado persistido.
  assert.ok(doc.includes('mesmo command_id + MESMO claim_nonce outra vez'));
});

// ── Contrato congelado (hardening final M2-A/B) — semântica stale, riscos ───

test('contrato: 404/409 encerram a tentativa; claim perdido e gate M2-E documentados', () => {
  const contrato = readFileSync(new URL('../CONTRATO-API.md', import.meta.url), 'utf8');
  const arquitetura = readFileSync(
    new URL('../../docs/architecture/BETA-ARCHITECTURE.md', import.meta.url),
    'utf8',
  );

  // 404/409 = tentativa morta: marca stale local, não reexecuta, novo nonce =
  // nova execução. Congelado nos DOIS documentos.
  for (const [nome, doc] of [['CONTRATO-API', contrato], ['BETA-ARCHITECTURE', arquitetura]]) {
    assert.ok(doc.includes('404/409 encerram a tentativa'), `${nome}: semântica 404/409 ausente`);
    assert.ok(doc.includes('stale'), `${nome}: marcação stale ausente`);
  }
  // A reentrega idempotente do MESMO (job, nonce) sobrevive até ACK; depois do
  // 404/409 não há ACK possível.
  assert.ok(contrato.includes('não há ACK possível'), 'CONTRATO-API: regra do ACK ausente');

  // Risco aceite: resposta de claim perdida (degradação, não bypass).
  assert.ok(contrato.includes('Risco aceite — resposta de claim perdida'), 'claim perdido não documentado');
  // Limites da redação: o control plane não recupera codificações arbitrárias.
  assert.ok(contrato.includes('Limites da redação'), 'limites da redação não documentados');
  // Gate M2-E dos comandos: fechado pela decisão humana de 2026-09-28, com a
  // exceção à regra «nonce novo → recomeçar do passo 1» limitada a comandos
  // de loja — o provisioning mantém a semântica acima.
  for (const [nome, doc] of [['CONTRATO-API', contrato], ['BETA-ARCHITECTURE', arquitetura]]) {
    assert.ok(doc.includes('M2-E command delivery semantics'), `${nome}: decisão M2-E não registada`);
    assert.ok(doc.includes('2026-09-28') && doc.includes('João Carvalho'), `${nome}: aprovação sem registo`);
    assert.ok(doc.includes('replay-safe'), `${nome}: invariante replay-safe ausente`);
  }
  assert.ok(arquitetura.includes('só para comandos de loja'), 'exceção ao provisioning sem âmbito');
  assert.ok(!arquitetura.includes('Gate M2-E (aberto)'), 'gate M2-E ainda marcado como aberto');
  // Wrangler fail-closed: route singular e wrangler.json/jsonc.
  assert.ok(contrato.includes('wrangler.json'), 'guard wrangler.json/jsonc não documentado');
});
