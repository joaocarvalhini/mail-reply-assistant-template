// M2-D — smoke local do lado control plane do primeiro host real.
//
// Compõe, sem Cloudflare nem wrangler, exatamente o que o deploy vai ligar:
//
//   registar-host.mjs (pool beta) ─┐
//   emitir-convite.mjs ────────────┼─ SQL real contra a APP/INTAKE D1 em memória
//                                  │
//   convite → Access → POST /api/claim → loja → wizard → job pending (beta)
//                                  │
//   agente.<hostname do wrangler.toml real>/v1/* → claim → passos →
//   resultado → GET /v1/comandos → POST /v1/estado
//
// Não reaudita os componentes congelados (M2-A/B/E): prova só que a
// composição que o M2-D precisa é alcançável pelo router que a rota publica,
// com os âmbitos de token separados e sem segredos nas respostas.

import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';

import campos from '../content/campos.json' with { type: 'json' };
import situacao from './situacao-1.json' with { type: 'json' };
import { criarWorker } from '../src/worker.js';
import { POOL_PADRAO, VERSAO_PAYLOAD } from '../src/provisioning.js';
import { registarHost } from '../scripts/registar-host.mjs';
import { BASE_APP, BASE_INTAKE, emitirConvite } from '../scripts/emitir-convite.mjs';
import { d1IntakeMemoria, d1Memoria } from './d1-memoria.js';
import { CONFIG_ACCESS, accessFalso, payloadAccess } from './helpers.js';
import { analisarRotas } from './rotas-wrangler.js';
import { wranglerMemoria } from './wrangler-memoria.js';

const TOML = readFileSync(new URL('../wrangler.toml', import.meta.url), 'utf8');
const ONBOARDING_ID = '0b5e7c4a-1d2f-4a3b-9c8d-7e6f5a4b3c2d';
const OPERADOR = { sub: 'user-operador', email: 'ensaio@mailreplyassistant.com' };
// Os passos do provisionador.py (PASSOS), pela ordem do host.
const PASSOS_HOST = ['payload_validado', 'token_env', 'estado_dir', 'lojas_dir', 'bases', 'sincronizar_timer'];

// O hostname do plano de agente tal como o deploy o publica: a var que o
// Worker lê para bifurcar TEM de ser o hostname da rota /v1/*.
function hostnameAgentePublicado() {
  const variavel = /^AGENTE_HOSTNAME = "([^"]+)"$/m.exec(TOML)?.[1];
  const rota = analisarRotas(TOML).find((r) => r.pattern.endsWith('/v1/*'));
  assert.ok(variavel && rota, 'wrangler.toml sem AGENTE_HOSTNAME ou sem rota /v1/*');
  assert.equal(rota.pattern, `${variavel}/v1/*`);
  return variavel;
}

function submissaoCompleta(baseRevision) {
  const entradas = {};
  for (const chave of campos.bloqueantes) {
    const campo = campos.campos.find((c) => c.chave === chave);
    entradas[chave] = {
      valor: campo.escolhas.length ? campo.escolhas[0] : 'resposta do operador',
      estado: 'confirmado',
    };
  }
  return { base_revision: baseRevision, campos: entradas };
}

async function montar() {
  const agente = hostnameAgentePublicado();
  const access = await accessFalso();
  const worker = criarWorker({ buscarJwks: access.buscar });
  const env = {
    APP_DB: d1Memoria(),
    INTAKE_DB: d1IntakeMemoria(),
    ACCESS_TEAM_DOMAIN: CONFIG_ACCESS.teamDomain,
    ACCESS_AUD: CONFIG_ACCESS.audience,
    AGENTE_HOSTNAME: agente,
  };
  await env.INTAKE_DB.prepare('INSERT INTO onboardings (id, created_at, estado, payload) VALUES (?, ?, ?, ?)')
    .bind(ONBOARDING_ID, new Date().toISOString(), 'recebido', JSON.stringify({
      contrato: 2,
      respostas: { 'onb.nome_loja': 'Loja de Ensaio M2-D', 'onb.voz_saudacao': 'Olá' },
    })).run();
  const wrangler = wranglerMemoria({ [BASE_APP]: env.APP_DB, [BASE_INTAKE]: env.INTAKE_DB });

  // Todas as respostas ficam guardadas: no fim, nenhuma pode conter um segredo.
  const respostas = [];
  async function pedir(url, { metodo = 'GET', corpo, bearer, jwt } = {}) {
    const headers = {};
    if (bearer) headers.Authorization = `Bearer ${bearer}`;
    if (jwt) headers['Cf-Access-Jwt-Assertion'] = jwt;
    if (corpo !== undefined) headers['Content-Type'] = 'application/json';
    const resposta = await worker.fetch(new Request(url, {
      method: metodo, headers, body: corpo === undefined ? undefined : JSON.stringify(corpo),
    }), env);
    const texto = await resposta.text();
    respostas.push(texto);
    return {
      estado: resposta.status,
      tipo: resposta.headers.get('Content-Type'),
      corpo: texto ? JSON.parse(texto) : null,
    };
  }
  const app = (caminho, opcoes) => pedir(`https://app.mailreplyassistant.com${caminho}`, opcoes);
  const planoAgente = (caminho, opcoes) => pedir(`https://${agente}${caminho}`, opcoes);
  const jwtOperador = () => access.assinar(payloadAccess({ ...OPERADOR, aud: CONFIG_ACCESS.audience }));
  return { env, wrangler, app, planoAgente, jwtOperador, respostas };
}

const linhaJob = (env, storeId) => env.APP_DB.sqlite.prepare(
  'SELECT id, estado, pool, host_id, attempts, payload, desired_revision FROM provisioning_jobs WHERE store_id = ?',
).get(storeId);

test('M2-D: host beta + convite → fluxo canónico → job de teste → protocolo do host pela rota agente.*', async () => {
  const { env, wrangler, app, planoAgente, jwtOperador, respostas } = await montar();

  // ── Operador: host no pool beta, e um host de outro pool como controlo.
  const host = await registarHost({ nome: 'ensaio-m2d', pool: 'beta', executar: wrangler.executar });
  const outro = await registarHost({
    nome: 'outro-pool', pool: 'ensaio', permitirPoolNovo: true, executar: wrangler.executar,
  });
  assert.equal(host.pool, POOL_PADRAO);

  // ── Operador: o convite. O resto é o produto.
  const convite = await emitirConvite({
    email: OPERADOR.email, onboardingId: ONBOARDING_ID, executar: wrangler.executar,
  });
  const segredosDeArgv = wrangler.argvVistos.flat().join('\n');
  for (const segredo of [host.token, outro.token, convite.token]) {
    assert.ok(!segredosDeArgv.includes(segredo), 'um segredo entrou em argv do wrangler');
  }

  // ── Fluxo canónico no plano da app: Access → claim → loja → wizard → job.
  const jwt = await jwtOperador();
  const claim = await app('/api/claim', { metodo: 'POST', jwt, corpo: { token: convite.token } });
  assert.equal(claim.estado, 200);
  assert.equal(claim.corpo.estado, 'criada');
  assert.equal(claim.corpo.loja.slug, convite.loja.slug);
  const storeId = claim.corpo.loja.id;

  const wizard = await app(`/api/lojas/${storeId}/wizard/loja`, { jwt });
  assert.equal(wizard.estado, 200);
  assert.equal(wizard.corpo.provisionamento, null);
  const fecho = await app(`/api/lojas/${storeId}/wizard/loja`, {
    metodo: 'POST', jwt, corpo: submissaoCompleta(wizard.corpo.revisao_atual),
  });
  assert.equal(fecho.estado, 200);
  assert.equal(fecho.corpo.passo.completo, true);

  // Estado inicial esperado do job de teste: pending, pool beta, sem dono,
  // payload provisionar/3 sem token, e a loja ainda sem AGENT_TOKEN.
  const inicial = linhaJob(env, storeId);
  assert.equal(inicial.estado, 'pending');
  assert.equal(inicial.pool, 'beta');
  assert.equal(inicial.host_id, null);
  assert.equal(inicial.attempts, 0);
  assert.equal(inicial.desired_revision, fecho.corpo.revisao_atual);
  assert.equal(JSON.parse(inicial.payload).versao, VERSAO_PAYLOAD);
  assert.ok(!inicial.payload.includes('token'));
  const tokensDaLoja = () => env.APP_DB.sqlite.prepare(
    'SELECT COUNT(*) AS n FROM agent_tokens WHERE store_id = ? AND revogado_em IS NULL',
  ).get(storeId).n;
  assert.equal(tokensDaLoja(), 0);

  // ── Sem Authorization: 401 JSON em toda a composição, antes de escrever.
  for (const [metodo, caminho] of [
    ['POST', '/v1/provisioning/claim'],
    ['POST', `/v1/provisioning/${inicial.id}/passo`],
    ['POST', `/v1/provisioning/${inicial.id}/resultado`],
    ['POST', '/v1/estado'],
    ['GET', '/v1/comandos'],
    ['POST', '/v1/comandos/cmd-1/resultado'],
  ]) {
    const semAuth = await planoAgente(caminho, { metodo });
    assert.equal(semAuth.estado, 401, caminho);
    assert.match(semAuth.tipo, /^application\/json/);
  }
  assert.deepEqual(linhaJob(env, storeId), inicial);
  assert.equal(env.APP_DB.sqlite.prepare('SELECT COUNT(*) AS n FROM hosts WHERE visto_em IS NOT NULL').get().n, 0);

  // ── Um host de outro pool não vê o job de teste.
  assert.equal((await planoAgente('/v1/provisioning/claim', { metodo: 'POST', bearer: outro.token })).estado, 204);
  assert.equal(linhaJob(env, storeId).estado, 'pending');

  // ── HOST_TOKEN só acede a provisioning: o runtime da loja é 403.
  assert.equal((await planoAgente('/v1/estado', { metodo: 'POST', bearer: host.token, corpo: {} })).estado, 403);
  assert.equal((await planoAgente('/v1/comandos', { bearer: host.token })).estado, 403);

  // ── O host beta reclama o job de teste e recebe o AGENT_TOKEN da loja.
  const entrega = await planoAgente('/v1/provisioning/claim', { metodo: 'POST', bearer: host.token });
  assert.equal(entrega.estado, 200);
  const { job } = entrega.corpo;
  assert.equal(job.id, inicial.id);
  assert.equal(job.payload.slug, convite.loja.slug);
  const agentToken = job.payload.agent_token;
  assert.match(agentToken, /^[A-Za-z0-9_-]{43}$/);
  assert.notEqual(agentToken, host.token);
  const emCurso = linhaJob(env, storeId);
  assert.equal(emCurso.estado, 'running');
  assert.equal(emCurso.host_id, host.id);
  assert.equal(tokensDaLoja(), 1);

  // ── AGENT_TOKEN só acede ao runtime da loja: provisioning é 403.
  assert.equal((await planoAgente('/v1/provisioning/claim', { metodo: 'POST', bearer: agentToken })).estado, 403);
  assert.equal((await planoAgente(`/v1/provisioning/${job.id}/passo`, {
    metodo: 'POST', bearer: agentToken, corpo: { passo: 'token_env', claim_nonce: job.claim_nonce },
  })).estado, 403);

  // ── Passos e resultado, pela ordem do provisionador.py.
  for (const passo of PASSOS_HOST) {
    const resposta = await planoAgente(`/v1/provisioning/${job.id}/passo`, {
      metodo: 'POST', bearer: host.token, corpo: { passo, claim_nonce: job.claim_nonce },
    });
    assert.equal(resposta.estado, 200, passo);
  }
  const resultado = await planoAgente(`/v1/provisioning/${job.id}/resultado`, {
    metodo: 'POST', bearer: host.token, corpo: { estado: 'succeeded', claim_nonce: job.claim_nonce },
  });
  assert.equal(resultado.estado, 200);
  assert.equal(linhaJob(env, storeId).estado, 'succeeded');

  // ── Runtime da loja com o AGENT_TOKEN: comandos e estado.
  assert.equal((await planoAgente('/v1/comandos', { bearer: agentToken })).estado, 204);
  const em = `${new Date().toISOString().slice(0, 19)}Z`;
  const relato = await planoAgente('/v1/estado', {
    metodo: 'POST',
    bearer: agentToken,
    corpo: { ...situacao, loja: convite.loja.slug, identificador: convite.loja.slug, em },
  });
  assert.equal(relato.estado, 200);
  const depois = await app(`/api/lojas/${storeId}/wizard/loja`, { jwt });
  assert.equal(depois.corpo.provisionamento.estado, 'succeeded');
  assert.notEqual(depois.corpo.runtime, null);

  // ── Nenhuma resposta — sucesso ou erro — contém um segredo.
  const tudo = respostas.join('\n');
  for (const [nome, segredo] of [
    ['HOST_TOKEN beta', host.token], ['HOST_TOKEN outro', outro.token], ['convite', convite.token],
  ]) {
    assert.ok(!tudo.includes(segredo), `${nome} numa resposta`);
  }
  // O AGENT_TOKEN aparece numa única resposta: a entrega do claim, que existe
  // para o transportar ao host. Em mais nenhuma.
  assert.equal(respostas.filter((r) => r.includes(agentToken)).length, 1);
});

test('M2-D: o hostname de agente publicado só serve /v1/*; o da app não conhece /v1/*', async () => {
  const { planoAgente, app } = await montar();
  for (const caminho of ['/', '/claim', '/api/lojas', '/index.html', '/v1']) {
    const resposta = await planoAgente(caminho);
    assert.equal(resposta.estado, 404, caminho);
    assert.match(resposta.tipo, /^application\/json/, caminho);
  }
  // E o plano da app não tem /v1/*: 404, sem chegar ao plano de agente.
  assert.equal((await app('/v1/provisioning/claim', { metodo: 'POST' })).estado, 404);
});
