// M2-A — o plano de agente através do Worker, ponta a ponta:
//
//   - bifurcação por hostname: agente.* vai só para /v1/*, app.* nunca o serve;
//   - o hostname de agente não serve SPA, assets nem /api/* — sem superfície
//     de browser;
//   - bearer-only: HOST_TOKEN e AGENT_TOKEN autenticam cada um no seu âmbito
//     e nunca no outro (401 inválido, 403 âmbito errado);
//   - todas as rotas de loja têm handler: `/v1/credenciais` desde a MRA-06,
//     `/v1/lease` e `/v1/utilizacao` desde a BR-01 (nenhuma responde 501).
//
// Isto prova o contrato do Worker. Não prova a configuração da Cloudflare
// (hostname, ausência de Access) — essa prova é do bootstrap de M2-D.

import assert from 'node:assert/strict';
import test from 'node:test';

import { criarWorker } from '../src/worker.js';
import { d1IntakeMemoria, d1Memoria } from './d1-memoria.js';
import {
  CONFIG_ACCESS, accessFalso, criarAgentToken, criarHost, criarLoja,
  keystoreTeste, payloadAccess,
} from './helpers.js';

const AGENTE = 'agente.exemplo';
const APP = 'app.exemplo';

async function montar({ comHostname = true } = {}) {
  const access = await accessFalso();
  const worker = criarWorker({ buscarJwks: access.buscar });
  const env = {
    APP_DB: d1Memoria(),
    INTAKE_DB: d1IntakeMemoria(),
    ACCESS_TEAM_DOMAIN: CONFIG_ACCESS.teamDomain,
    ACCESS_AUD: CONFIG_ACCESS.audience,
    CREDENTIALS_KEKS: JSON.stringify(keystoreTeste([1])),
  };
  if (comHostname) env.AGENTE_HOSTNAME = AGENTE;
  await criarLoja(env.APP_DB, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  const agentToken = await criarAgentToken(env.APP_DB, { storeId: 'loja-a' });
  const hostToken = await criarHost(env.APP_DB, { id: 'host-1', pool: 'beta' });

  async function pedir(host, caminho, { metodo = 'GET', bearer, jwt, corpo } = {}) {
    const headers = {};
    if (bearer) headers['Authorization'] = `Bearer ${bearer}`;
    if (jwt) headers['Cf-Access-Jwt-Assertion'] = jwt;
    let texto;
    if (corpo !== undefined) {
      headers['Content-Type'] = 'application/json';
      texto = JSON.stringify(corpo);
    }
    const resposta = await worker.fetch(
      new Request(`https://${host}${caminho}`, { method: metodo, headers, body: texto }), env,
    );
    return { estado: resposta.status, texto: await resposta.text() };
  }
  return { env, access, pedir, agentToken, hostToken };
}

test('hostname de agente: rotas de host autenticam com HOST_TOKEN', async () => {
  const { pedir, hostToken } = await montar();
  // Claim (M2-B): sem jobs pendentes, 204.
  const claim = await pedir(AGENTE, '/v1/provisioning/claim', { metodo: 'POST', bearer: hostToken });
  assert.equal(claim.estado, 204);
  // Passo/resultado (M2-B): autenticado e com corpo válido (inclui o
  // claim_nonce, obrigatório desde o hardening final), mas o job não
  // existe — 404 indistinguível.
  const passo = await pedir(AGENTE, '/v1/provisioning/job-1/passo', {
    metodo: 'POST', bearer: hostToken, corpo: { passo: 'estado', claim_nonce: 'n-1' },
  });
  assert.equal(passo.estado, 404);
  const resultado = await pedir(AGENTE, '/v1/provisioning/job-1/resultado', {
    metodo: 'POST', bearer: hostToken, corpo: { estado: 'succeeded', claim_nonce: 'n-1' },
  });
  assert.equal(resultado.estado, 404);
  // Sem claim_nonce o pedido nem chega à guarda: 400.
  const semNonce = await pedir(AGENTE, '/v1/provisioning/job-1/passo', {
    metodo: 'POST', bearer: hostToken, corpo: { passo: 'estado' },
  });
  assert.equal(semNonce.estado, 400);
});

test('hostname de agente: rotas de loja autenticam com AGENT_TOKEN (nenhuma responde 501)', async () => {
  const { pedir, agentToken } = await montar();
  // /v1/estado está ligada (M2-E Pass 1): autenticada e sem corpo, 400.
  assert.equal((await pedir(AGENTE, '/v1/estado', { metodo: 'POST', bearer: agentToken })).estado, 400);
  // Comandos ligados (M2-E): fila vazia é 204; resultado sem corpo é 400.
  assert.equal((await pedir(AGENTE, '/v1/comandos', { bearer: agentToken })).estado, 204);
  assert.equal(
    (await pedir(AGENTE, '/v1/comandos/cmd-1/resultado', { metodo: 'POST', bearer: agentToken })).estado,
    400,
  );
  // Credenciais ligadas (MRA-06): sem integração Shopify, `{}` (200) — o
  // comportamento completo está em credenciais.test.js.
  const credenciais = await pedir(AGENTE, '/v1/credenciais', { bearer: agentToken });
  assert.equal(credenciais.estado, 200);
  assert.deepEqual(JSON.parse(credenciais.texto), {});
  // Crédito ligado (BR-01): sem crédito não há lease, 204; o reporte sem corpo é
  // 400. O comportamento completo está em utilizacao.test.js.
  assert.equal((await pedir(AGENTE, '/v1/lease', { bearer: agentToken })).estado, 204);
  assert.equal(
    (await pedir(AGENTE, '/v1/utilizacao', { metodo: 'POST', bearer: agentToken })).estado,
    400,
  );
});

// Isto prova o contrato do Worker: no hostname de agente, o CÓDIGO recusa tudo
// o que está fora de /v1/*. NÃO prova a configuração da Cloudflare (que o
// hostname não possa servir SPA/assets por outra via) — essa prova é a veri-
// ficação executável de wrangler.toml em wrangler-agente.test.js, mais o
// bootstrap de M2-D.
test('o Worker recusa tudo o que está fora de /v1/* no hostname de agente', async () => {
  const { pedir, access, hostToken } = await montar();
  const jwt = await access.assinar(payloadAccess({ aud: CONFIG_ACCESS.audience }));
  // Sem auth, com bearer e até com um JWT do Access válido: fora de /v1/* é
  // sempre 404. Um browser neste hostname não encontra nada.
  for (const caminho of ['/', '/index.html', '/api/lojas', '/assets/app.js']) {
    assert.equal((await pedir(AGENTE, caminho)).estado, 404, caminho);
    assert.equal((await pedir(AGENTE, caminho, { bearer: hostToken })).estado, 404, caminho);
    assert.equal((await pedir(AGENTE, caminho, { jwt })).estado, 404, caminho);
  }
});

test('o plano da app não conhece /v1/*, mesmo com bearer válido', async () => {
  const { pedir, hostToken } = await montar();
  const { estado } = await pedir(APP, '/v1/provisioning/claim', { metodo: 'POST', bearer: hostToken });
  assert.equal(estado, 404);
});

test('uma credencial válida no âmbito errado é 403, nos dois sentidos', async () => {
  const { pedir, agentToken, hostToken } = await montar();
  assert.equal(
    (await pedir(AGENTE, '/v1/provisioning/claim', { metodo: 'POST', bearer: agentToken })).estado,
    403,
  );
  assert.equal(
    (await pedir(AGENTE, '/v1/estado', { metodo: 'POST', bearer: hostToken })).estado,
    403,
  );
});

test('token inválido, revogado ou em falta é 401 em qualquer rota da tabela', async () => {
  const { env, pedir } = await montar();
  const revogado = await criarAgentToken(env.APP_DB, { storeId: 'loja-a', revogado: true });
  for (const bearer of [undefined, 'inventado', revogado]) {
    assert.equal(
      (await pedir(AGENTE, '/v1/provisioning/claim', { metodo: 'POST', bearer })).estado, 401,
    );
    assert.equal(
      (await pedir(AGENTE, '/v1/estado', { metodo: 'POST', bearer })).estado, 401,
    );
  }
  // Um revogado não chega a ser promovido a 403 no outro âmbito: para todos
  // os efeitos deixou de existir.
  assert.equal(
    (await pedir(AGENTE, '/v1/provisioning/claim', { metodo: 'POST', bearer: revogado })).estado,
    401,
  );
});

test('caminho /v1/* fora da tabela é 404 sem exigir bearer', async () => {
  const { pedir } = await montar();
  assert.equal((await pedir(AGENTE, '/v1/nao-existe')).estado, 404);
  assert.equal((await pedir(AGENTE, '/v1/provisioning')).estado, 404);
  assert.equal((await pedir(AGENTE, '/v2/estado')).estado, 404);
});

test('método errado num caminho da tabela é 405', async () => {
  const { pedir, hostToken } = await montar();
  assert.equal(
    (await pedir(AGENTE, '/v1/provisioning/claim', { metodo: 'GET', bearer: hostToken })).estado,
    405,
  );
});

test('o host fica com visto_em atualizado ao autenticar numa rota /v1/*', async () => {
  const { env, pedir, hostToken } = await montar();
  const antes = await env.APP_DB.prepare('SELECT visto_em FROM hosts WHERE id = ?')
    .bind('host-1').first();
  assert.equal(antes.visto_em, null);
  await pedir(AGENTE, '/v1/provisioning/claim', { metodo: 'POST', bearer: hostToken });
  const depois = await env.APP_DB.prepare('SELECT visto_em FROM hosts WHERE id = ?')
    .bind('host-1').first();
  assert.ok(depois.visto_em !== null);
});

test('nenhuma resposta do plano de agente contém o token apresentado', async () => {
  const { pedir, agentToken, hostToken } = await montar();
  const respostas = [
    await pedir(AGENTE, '/v1/provisioning/claim', { metodo: 'POST', bearer: hostToken }),
    await pedir(AGENTE, '/v1/estado', { metodo: 'POST', bearer: agentToken }),
    await pedir(AGENTE, '/v1/estado', { metodo: 'POST', bearer: hostToken }),
    await pedir(AGENTE, '/v1/estado', { metodo: 'POST', bearer: 'inventado' }),
  ];
  for (const { texto } of respostas) {
    assert.ok(!texto.includes(hostToken));
    assert.ok(!texto.includes(agentToken));
    assert.ok(!texto.includes('inventado'));
  }
});

test('sem AGENTE_HOSTNAME no env, a omissão é o hostname de produção', async () => {
  const { pedir, hostToken } = await montar({ comHostname: false });
  // O hostname de produção entra no plano de agente… (204: autenticado, sem
  // jobs — o claim é de M2-B)
  assert.equal(
    (await pedir('agente.mailreplyassistant.com', '/v1/provisioning/claim', {
      metodo: 'POST', bearer: hostToken,
    })).estado,
    204,
  );
  // …e o de teste cai no plano da app, que não conhece /v1/*.
  assert.equal(
    (await pedir(AGENTE, '/v1/provisioning/claim', { metodo: 'POST', bearer: hostToken })).estado,
    404,
  );
});

test('regressão: o plano da app continua igual — JWT do Access manda em /api/*', async () => {
  const { env, access, pedir } = await montar();
  const jwt = await access.assinar(payloadAccess({ aud: CONFIG_ACCESS.audience }));
  assert.equal((await pedir(APP, '/api/lojas', { jwt })).estado, 200);
  assert.equal((await pedir(APP, '/api/lojas')).estado, 401);
  // E o plano da app ignora por completo o bearer do plano de agente.
  assert.equal((await env.APP_DB.prepare('SELECT COUNT(*) AS n FROM hosts').first()).n, 1);
});
