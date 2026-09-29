// O vertical slice do M1, ponta a ponta pelo Worker:
//
//   convite → Access → claim → store + membership owner → wizard Loja
//   pré-preenchido → submissão → desired revisão 1 → provisioning job criado
//
// Tudo observável na D1/control plane. Nada é provisionado num host: isso é M2.
//
// O JWT é assinado por um Access falso local (tests/helpers.js). Isto prova o
// contrato do Worker, NÃO prova o Cloudflare Access real — essa prova exige o
// Zero Trust configurado (E3) e é feita fora dos testes.

import assert from 'node:assert/strict';
import test from 'node:test';

import campos from '../content/campos.json' with { type: 'json' };
import { criarWorker } from '../src/worker.js';
import { criarClaim } from '../src/claims.js';
import { d1IntakeMemoria, d1Memoria } from './d1-memoria.js';
import {
  CONFIG_ACCESS, accessFalso, criarLoja, criarMembership, criarUtilizador,
  keystoreTeste, payloadAccess,
} from './helpers.js';

const ONBOARDING = {
  contrato: 2,
  respostas: {
    'onb.nome_loja': 'Cerâmica do Norte',
    'onb.website': 'https://ceramica.example',
    'onb.contacto_email': 'ana@loja.example',
    'onb.voz_saudacao': 'Olá',
    'onb.voz_assinatura': 'Equipa da Cerâmica',
    'onb.esc_limiar_eur': 150,
    'onb.pol_devolucao_dias': '14 dias',
  },
};

const ANA = { sub: 'user-ana', email: 'ana@loja.example' };
const BRUNO = { sub: 'user-bruno', email: 'bruno@outra.example' };

async function montar() {
  const access = await accessFalso();
  const worker = criarWorker({ buscarJwks: access.buscar });
  const env = {
    APP_DB: d1Memoria(),
    INTAKE_DB: d1IntakeMemoria(),
    ACCESS_TEAM_DOMAIN: CONFIG_ACCESS.teamDomain,
    ACCESS_AUD: CONFIG_ACCESS.audience,
    CREDENTIALS_KEKS: JSON.stringify(keystoreTeste([1])),
  };
  await env.INTAKE_DB.prepare(
    'INSERT INTO onboardings (id, created_at, estado, payload) VALUES (?, ?, ?, ?)',
  ).bind('onb-1', '2026-09-01T00:00:00.000Z', 'recebido', JSON.stringify(ONBOARDING)).run();

  async function jwt(quem) {
    return access.assinar(payloadAccess({ ...quem, aud: CONFIG_ACCESS.audience }));
  }
  async function pedir(caminho, { metodo = 'GET', corpo, quem = ANA, token } = {}) {
    const headers = {};
    // `token: null` é o pedido sem cabeçalho nenhum — distinto de «não passei token».
    const autorizacao = token === null ? null : (token ?? await jwt(quem));
    if (autorizacao !== null) headers['Cf-Access-Jwt-Assertion'] = autorizacao;
    if (corpo !== undefined) headers['Content-Type'] = 'application/json';
    const resposta = await worker.fetch(new Request(`https://app.exemplo${caminho}`, {
      method: metodo, headers, body: corpo === undefined ? undefined : JSON.stringify(corpo),
    }), env);
    return { estado: resposta.status, corpo: await resposta.json() };
  }
  return { env, pedir, jwt };
}

async function convidar(env, { email = ANA.email, onboardingId = 'onb-1' } = {}) {
  const { token } = await criarClaim(env.APP_DB, { emailConvidado: email, onboardingId });
  return token;
}

// Uma submissão que fecha o passo: todos os bloqueantes confirmados.
function submissaoCompleta(baseRevision) {
  const entradas = {};
  for (const chave of campos.bloqueantes) {
    const campo = campos.campos.find((c) => c.chave === chave);
    entradas[chave] = {
      valor: campo.escolhas.length ? campo.escolhas[0] : 'resposta do lojista',
      estado: 'confirmado',
    };
  }
  return { base_revision: baseRevision, campos: entradas };
}

test('vertical slice: convite → claim → loja → wizard → revisão 1 → provisioning job', async () => {
  const { env, pedir } = await montar();
  const token = await convidar(env);

  // 1. Sem lojas nenhumas.
  const vazio = await pedir('/api/lojas');
  assert.equal(vazio.estado, 200);
  assert.deepEqual(vazio.corpo.lojas, []);

  // 2. Claim → store + membership owner.
  const claim = await pedir('/api/claim', { metodo: 'POST', corpo: { token } });
  assert.equal(claim.estado, 200);
  assert.equal(claim.corpo.estado, 'criada');
  assert.equal(claim.corpo.loja.slug, 'ceramica-do-norte');
  const storeId = claim.corpo.loja.id;

  const lojas = await pedir('/api/lojas');
  assert.equal(lojas.corpo.lojas.length, 1);
  assert.equal(lojas.corpo.lojas[0].papel, 'owner');

  // 3. Wizard passo 1, pré-preenchido pelo onboarding e ainda por fechar.
  const wizard = await pedir(`/api/lojas/${storeId}/wizard/loja`);
  assert.equal(wizard.estado, 200);
  assert.equal(wizard.corpo.revisao_atual, 0);
  assert.equal(wizard.corpo.passo.passo, 1);
  assert.equal(wizard.corpo.passo.completo, false);
  assert.equal(wizard.corpo.provisionamento, null);
  const preenchido = wizard.corpo.passo.campos.find((c) => c.chave === 'voz.saudacao');
  assert.equal(preenchido.valor, 'Olá');
  assert.equal(preenchido.estado, 'indicado');
  assert.equal(preenchido.fonte, 'onboarding');
  assert.ok(wizard.corpo.por_responder.some((p) => p.chave === 'onb.pol_devolucao_dias'));

  // 4. Submissão incompleta: grava revisão, não agenda nada.
  const parcial = await pedir(`/api/lojas/${storeId}/wizard/loja`, {
    metodo: 'POST',
    corpo: { base_revision: 0, campos: { 'voz.saudacao': { valor: 'Olá', estado: 'confirmado' } } },
  });
  assert.equal(parcial.estado, 200);
  assert.equal(parcial.corpo.revisao_atual, 1);
  assert.equal(parcial.corpo.passo.completo, false);
  assert.equal(parcial.corpo.provisionamento, null);

  // 5. Submissão completa: revisão 2 e provisioning job criado.
  const completa = await pedir(`/api/lojas/${storeId}/wizard/loja`, {
    metodo: 'POST', corpo: submissaoCompleta(1),
  });
  assert.equal(completa.estado, 200);
  assert.equal(completa.corpo.revisao_atual, 2);
  assert.equal(completa.corpo.passo.completo, true);
  assert.equal(completa.corpo.provisionamento.estado, 'pending');
  assert.equal(completa.corpo.provisionamento.desired_revision, 2);
  assert.equal(completa.corpo.provisionamento.host_id, null);

  // 6. Tudo observável na D1, e nada fora dela.
  const revisoes = await env.APP_DB.prepare(
    'SELECT COUNT(*) AS n FROM desired_config_revisions WHERE store_id = ?',
  ).bind(storeId).first();
  assert.equal(revisoes.n, 2);
  const jobs = await env.APP_DB.prepare(
    "SELECT COUNT(*) AS n FROM provisioning_jobs WHERE estado = 'pending'",
  ).bind().first();
  assert.equal(jobs.n, 1);
});

test('o passo que já fechou não agenda um segundo provisionamento', async () => {
  const { env, pedir } = await montar();
  const token = await convidar(env);
  const { corpo: { loja } } = await pedir('/api/claim', { metodo: 'POST', corpo: { token } });

  const primeira = await pedir(`/api/lojas/${loja.id}/wizard/loja`, {
    metodo: 'POST', corpo: submissaoCompleta(0),
  });
  const segunda = await pedir(`/api/lojas/${loja.id}/wizard/loja`, {
    metodo: 'POST', corpo: submissaoCompleta(1),
  });
  assert.equal(segunda.estado, 200);
  assert.equal(segunda.corpo.revisao_atual, 2);
  assert.equal(segunda.corpo.provisionamento.id, primeira.corpo.provisionamento.id);
  const { n } = await env.APP_DB.prepare('SELECT COUNT(*) AS n FROM provisioning_jobs').bind().first();
  assert.equal(n, 1);
});

test('submissão com revisão base velha é 409 e não grava', async () => {
  const { env, pedir } = await montar();
  const token = await convidar(env);
  const { corpo: { loja } } = await pedir('/api/claim', { metodo: 'POST', corpo: { token } });
  await pedir(`/api/lojas/${loja.id}/wizard/loja`, { metodo: 'POST', corpo: submissaoCompleta(0) });

  const velha = await pedir(`/api/lojas/${loja.id}/wizard/loja`, {
    metodo: 'POST', corpo: submissaoCompleta(0),
  });
  assert.equal(velha.estado, 409);
  const { n } = await env.APP_DB.prepare(
    'SELECT COUNT(*) AS n FROM desired_config_revisions',
  ).bind().first();
  assert.equal(n, 1);
});

// ── Identidade e autorização ────────────────────────────────────────────────

test('sem JWT do Access não há identidade: 401 em todas as rotas', async () => {
  const { pedir } = await montar();
  for (const [caminho, metodo] of [
    ['/api/lojas', 'GET'],
    ['/api/claim', 'POST'],
    ['/api/lojas/seja-qual-for/wizard/loja', 'GET'],
    ['/api/lojas/seja-qual-for/wizard/loja', 'POST'],
  ]) {
    const resposta = await pedir(caminho, { metodo, corpo: metodo === 'POST' ? {} : undefined, token: null });
    assert.equal(resposta.estado, 401, `${metodo} ${caminho}`);
  }
});

test('um JWT que o Access não assinou é 401', async () => {
  const { pedir } = await montar();
  const outro = await accessFalso(); // outra chave, o mesmo formato
  const forjado = await outro.assinar(payloadAccess({ ...ANA, aud: CONFIG_ACCESS.audience }));
  assert.equal((await pedir('/api/lojas', { token: forjado })).estado, 401);
});

test('um JWT expirado é 401', async () => {
  const { pedir, jwt } = await montar();
  const expirado = await jwt({ ...ANA, minutos: -5 });
  assert.equal((await pedir('/api/lojas', { token: expirado })).estado, 401);
});

// §6: um store_id vindo do browser nunca autoriza.
test('store_id arbitrário não dá acesso, e não confirma que a loja existe', async () => {
  const { env, pedir } = await montar();
  const token = await convidar(env);
  const { corpo: { loja } } = await pedir('/api/claim', { metodo: 'POST', corpo: { token } });

  const alheia = await pedir(`/api/lojas/${loja.id}/wizard/loja`, { quem: BRUNO });
  const inventada = await pedir('/api/lojas/loja-que-nao-existe/wizard/loja', { quem: BRUNO });
  assert.equal(alheia.estado, 404); // 403 confirmaria que a loja existe
  assert.equal(inventada.estado, 404);
  assert.deepEqual(alheia.corpo, inventada.corpo);

  // E também não escreve.
  const escrita = await pedir(`/api/lojas/${loja.id}/wizard/loja`, {
    metodo: 'POST', corpo: submissaoCompleta(0), quem: BRUNO,
  });
  assert.equal(escrita.estado, 404);
  const { n } = await env.APP_DB.prepare(
    'SELECT COUNT(*) AS n FROM desired_config_revisions',
  ).bind().first();
  assert.equal(n, 0);
});

test('um utilizador sem membership não enumera lojas nem ids', async () => {
  const { env, pedir } = await montar();
  await criarUtilizador(env.APP_DB, { id: 'user-carla', email: 'carla@x.example' });
  await criarLoja(env.APP_DB, { id: 'loja-alheia', slug: 'loja-alheia', nome: 'Alheia' });
  await criarMembership(env.APP_DB, { userId: 'user-carla', storeId: 'loja-alheia' });

  const resposta = await pedir('/api/lojas', { quem: BRUNO });
  assert.equal(resposta.estado, 200);
  assert.deepEqual(resposta.corpo.lojas, []);
  assert.ok(!JSON.stringify(resposta.corpo).includes('loja-alheia'));
});

// ── Claim pelo Worker ───────────────────────────────────────────────────────

test('claim inexistente, expirado e alheio dão a mesma resposta', async () => {
  const { env, pedir } = await montar();
  const respostas = [];
  respostas.push(await pedir('/api/claim', { metodo: 'POST', corpo: { token: 'nunca-existiu' } }));

  const expirado = await criarClaim(env.APP_DB, {
    emailConvidado: ANA.email, onboardingId: 'onb-1',
    agora: new Date(Date.now() - 20 * 24 * 60 * 60 * 1000),
  });
  respostas.push(await pedir('/api/claim', { metodo: 'POST', corpo: { token: expirado.token } }));

  const alheio = await convidar(env);
  await pedir('/api/claim', { metodo: 'POST', corpo: { token: alheio } });
  respostas.push(await pedir('/api/claim', { metodo: 'POST', corpo: { token: alheio }, quem: BRUNO }));

  for (const resposta of respostas) assert.equal(resposta.estado, 404);
  assert.equal(new Set(respostas.map((r) => JSON.stringify(r.corpo))).size, 1);
});

test('convite para outro endereço é 403 e não revela o endereço', async () => {
  const { env, pedir } = await montar();
  const token = await convidar(env, { email: ANA.email });
  const resposta = await pedir('/api/claim', { metodo: 'POST', corpo: { token }, quem: BRUNO });
  assert.equal(resposta.estado, 403);
  assert.ok(!JSON.stringify(resposta.corpo).includes(ANA.email));
});

test('reapresentar o convite devolve a mesma loja, sem criar outra', async () => {
  const { env, pedir } = await montar();
  const token = await convidar(env);
  const primeira = await pedir('/api/claim', { metodo: 'POST', corpo: { token } });
  const segunda = await pedir('/api/claim', { metodo: 'POST', corpo: { token } });

  assert.equal(segunda.estado, 200);
  assert.equal(segunda.corpo.estado, 'replay');
  assert.equal(segunda.corpo.loja.id, primeira.corpo.loja.id);
  const { n } = await env.APP_DB.prepare('SELECT COUNT(*) AS n FROM stores').bind().first();
  assert.equal(n, 1);
});

test('convite sem onboarding utilizável não cria loja e não queima o convite', async () => {
  const { env, pedir } = await montar();
  const { token } = await criarClaim(env.APP_DB, {
    emailConvidado: ANA.email, onboardingId: 'onb-que-nao-existe',
  });
  const falhada = await pedir('/api/claim', { metodo: 'POST', corpo: { token } });
  assert.equal(falhada.estado, 409);
  assert.equal((await env.APP_DB.prepare('SELECT COUNT(*) AS n FROM stores').bind().first()).n, 0);

  // Corrigido o onboarding, a reapresentação do mesmo link retoma.
  await env.INTAKE_DB.prepare(
    'INSERT INTO onboardings (id, created_at, estado, payload) VALUES (?, ?, ?, ?)',
  ).bind('onb-que-nao-existe', '2026-09-01T00:00:00.000Z', 'recebido', JSON.stringify(ONBOARDING)).run();
  const retomada = await pedir('/api/claim', { metodo: 'POST', corpo: { token } });
  assert.equal(retomada.estado, 200);
  assert.equal(retomada.corpo.loja.slug, 'ceramica-do-norte');
});

// ── Superfície ──────────────────────────────────────────────────────────────

test('a superfície do plano da app é só a de M1', async () => {
  const { pedir } = await montar();
  assert.equal((await pedir('/api/desconhecido')).estado, 404);
  assert.equal((await pedir('/api/lojas', { metodo: 'DELETE' })).estado, 404);
  assert.equal((await pedir('/api/lojas/x/wizard/loja', { metodo: 'DELETE' })).estado, 405);
  // Os passos 2–6 do wizard não existem: as fontes de verdade deles são M2+.
  assert.equal((await pedir('/api/lojas/x/wizard/email')).estado, 404);
});

test('corpo inválido é 400, sem internals na resposta', async () => {
  const { env, pedir } = await montar();
  const token = await convidar(env);
  const { corpo: { loja } } = await pedir('/api/claim', { metodo: 'POST', corpo: { token } });

  const semBase = await pedir(`/api/lojas/${loja.id}/wizard/loja`, {
    metodo: 'POST', corpo: { campos: {} },
  });
  assert.equal(semBase.estado, 400);
  const campoInventado = await pedir(`/api/lojas/${loja.id}/wizard/loja`, {
    metodo: 'POST', corpo: { base_revision: 0, campos: { 'nao.existe': { valor: 'x', estado: 'confirmado' } } },
  });
  assert.equal(campoInventado.estado, 400);
  assert.equal((await pedir('/api/claim', { metodo: 'POST', corpo: { token: '' } })).estado, 400);
});
