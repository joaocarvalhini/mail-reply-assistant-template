// M2-E Pass 1 — `POST /v1/estado` e a projeção `store_runtime_state`, ponta a
// ponta pelo Worker (BETA-ARCHITECTURE.md §3.2, §3.3, §4, §6):
//
//   - a loja é a do AGENT_TOKEN; o corpo nunca a escolhe;
//   - só o documento situacao/1 é aceite, e fail-closed em tudo o resto;
//   - replay é idempotente e um relato atrasado não sobrepõe um mais novo;
//   - a projeção guarda o mínimo — sem caixa, sem ultimo_erro, sem tokens;
//   - o dashboard mostra a realidade reportada, e só ela: sem relato, `null`,
//     mesmo com intenção gravada (desired revision, provisioning job).

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

import { criarWorker } from '../src/worker.js';
import { CHAVES_TOPO } from '../src/estado.js';
import { d1IntakeMemoria, d1Memoria } from './d1-memoria.js';
import {
  AGORA, CONFIG_ACCESS, accessFalso, criarAgentToken, criarHost, criarLoja,
  criarMembership, criarUtilizador, payloadAccess,
} from './helpers.js';

const AGENTE = 'agente.exemplo';
const APP = 'app.exemplo';
const FORMA = JSON.parse(readFileSync(new URL('./situacao-1.json', import.meta.url), 'utf8'));

// Um documento situacao/1 como o situacao.py o produz, para a loja dada.
function situacao(loja, alteracoes = {}) {
  const documento = structuredClone(FORMA);
  documento.loja = loja;
  documento.identificador = loja;
  return { ...documento, ...alteracoes };
}

const minutos = (n) => new Date(AGORA.getTime() + n * 60_000);

async function montar() {
  const access = await accessFalso();
  const env = {
    APP_DB: d1Memoria(),
    INTAKE_DB: d1IntakeMemoria(),
    ACCESS_TEAM_DOMAIN: CONFIG_ACCESS.teamDomain,
    ACCESS_AUD: CONFIG_ACCESS.audience,
    AGENTE_HOSTNAME: AGENTE,
  };
  await criarLoja(env.APP_DB, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  await criarLoja(env.APP_DB, { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' });
  const tokenA = await criarAgentToken(env.APP_DB, { storeId: 'loja-a' });
  const tokenB = await criarAgentToken(env.APP_DB, { storeId: 'loja-b' });
  const hostToken = await criarHost(env.APP_DB, { id: 'host-1', pool: 'beta' });
  await criarUtilizador(env.APP_DB, { id: 'user-1', email: 'ana@loja.example' });
  await criarMembership(env.APP_DB, { userId: 'user-1', storeId: 'loja-a' });

  // Um worker por relógio: o relógio é a costura do tempo (worker.js).
  async function pedir(host, caminho, { metodo = 'GET', bearer, jwt, corpo, texto, agora = AGORA } = {}) {
    const headers = {};
    if (bearer) headers.Authorization = `Bearer ${bearer}`;
    if (jwt) headers['Cf-Access-Jwt-Assertion'] = jwt;
    let body = texto;
    if (corpo !== undefined) {
      headers['Content-Type'] = 'application/json';
      body = JSON.stringify(corpo);
    }
    const worker = criarWorker({ buscarJwks: access.buscar, relogio: () => agora });
    const resposta = await worker.fetch(
      new Request(`https://${host}${caminho}`, { method: metodo, headers, body }), env,
    );
    const bruto = await resposta.text();
    return { estado: resposta.status, texto: bruto, json: bruto ? JSON.parse(bruto) : null };
  }

  const reportar = (bearer, corpo, opcoes = {}) =>
    pedir(AGENTE, '/v1/estado', { metodo: 'POST', bearer, corpo, ...opcoes });

  const projecao = (storeId) => env.APP_DB.prepare(
    'SELECT * FROM store_runtime_state WHERE store_id = ?',
  ).bind(storeId).first();

  const jwt = await access.assinar(payloadAccess({ aud: CONFIG_ACCESS.audience }));
  const wizard = (storeId, agora = AGORA) =>
    pedir(APP, `/api/lojas/${storeId}/wizard/loja`, { jwt, agora });

  return { env, pedir, reportar, projecao, wizard, tokenA, tokenB, hostToken };
}

// ── 3. situacao/1 válido → projeção correta ───────────────────────────────

test('situacao/1 válido é projetado em store_runtime_state, só com o mínimo', async () => {
  const { reportar, projecao, tokenA } = await montar();
  const resposta = await reportar(tokenA, situacao('loja-a', {
    viva: true,
    saude: 'degradada',
    estado: 'erro-graph',
    batimento: { ...FORMA.batimento, ultima_passagem: '2026-09-17T11:57:00Z', falhas_seguidas: 2 },
  }));
  assert.equal(resposta.estado, 200);
  assert.deepEqual(resposta.json, { projecao: 'atualizada' });

  assert.deepEqual({ ...(await projecao('loja-a')) }, {
    store_id: 'loja-a',
    contrato: 'situacao/1',
    situacao_em: '2026-09-17T11:58:00Z',
    reportado_em: AGORA.toISOString(),
    estado: 'erro-graph',
    saude: 'degradada',
    regime: 'ensaio',
    dry_run: 1,
    pausada: 0,
    ultima_passagem: '2026-09-17T11:57:00Z',
  });
});

// ── M2-F — `pausada` é lida do host, e só do host ─────────────────────────

test('pausada do situacao/1 é projetada; sem o campo (host anterior ao M2-F) fica null', async () => {
  const { reportar, projecao, wizard, tokenA } = await montar();
  await reportar(tokenA, situacao('loja-a', { pausada: true }));
  assert.equal((await projecao('loja-a')).pausada, 1);
  assert.equal((await wizard('loja-a')).json.runtime.pausada, true);

  const semCampo = situacao('loja-a', { em: '2026-09-17T11:59:00Z' });
  delete semCampo.pausada;
  assert.equal((await reportar(tokenA, semCampo)).estado, 200);
  assert.equal((await projecao('loja-a')).pausada, null);
  assert.equal((await wizard('loja-a')).json.runtime.pausada, null);
});

test('pausada fora da forma é recusada sem escrever nada', async () => {
  const { reportar, projecao, tokenA } = await montar();
  for (const mau of ['true', 1, null, {}]) {
    const resposta = await reportar(tokenA, situacao('loja-a', { pausada: mau }));
    assert.equal(resposta.estado, 400, JSON.stringify(mau));
  }
  assert.equal(await projecao('loja-a'), null);
});

test('um relato de pausa mais antigo não desfaz um retomar mais novo', async () => {
  const { reportar, projecao, tokenA } = await montar();
  await reportar(tokenA, situacao('loja-a', { em: '2026-09-17T11:59:00Z', pausada: false }));
  const atrasado = await reportar(tokenA, situacao('loja-a', { em: '2026-09-17T11:58:00Z', pausada: true }));
  assert.deepEqual(atrasado.json, { projecao: 'obsoleta' });
  assert.equal((await projecao('loja-a')).pausada, 0);
});

test('uma loja sem base (documento «sem-dados») também reporta', async () => {
  const { reportar, projecao, tokenA } = await montar();
  const documento = situacao('loja-a', { estado: 'sem-dados', nota: 'não há base de dados em x' });
  for (const chave of ['batimento', 'cursor', 'processados', 'ciclo', 'aprendizagem', 'custo']) {
    delete documento[chave];
  }
  assert.equal((await reportar(tokenA, documento)).estado, 200);
  const linha = await projecao('loja-a');
  assert.equal(linha.estado, 'sem-dados');
  assert.equal(linha.ultima_passagem, null);
});

// ── 2. o body não escolhe a loja ──────────────────────────────────────────

test('AGENT_TOKEN A não publica estado da loja B, nem nomeando-a no corpo', async () => {
  const { reportar, projecao, tokenA } = await montar();
  // `loja` do documento a nomear B: valida contra a loja do token e recusa.
  const outraLoja = await reportar(tokenA, situacao('loja-b'));
  assert.equal(outraLoja.estado, 403);
  // `store_id` no corpo não está no situacao/1: recusado, nunca usado.
  for (const extra of [{ store_id: 'loja-b' }, { store_id: 'loja-a' }, { loja_id: 'loja-b' }]) {
    assert.equal((await reportar(tokenA, situacao('loja-a', extra))).estado, 400, JSON.stringify(extra));
  }
  assert.equal(await projecao('loja-a'), null);
  assert.equal(await projecao('loja-b'), null);
});

test('cada token escreve só na sua loja', async () => {
  const { reportar, projecao, tokenA, tokenB } = await montar();
  await reportar(tokenA, situacao('loja-a', { configuracao: { ...FORMA.configuracao, regime: 'producao' } }));
  await reportar(tokenB, situacao('loja-b'));
  assert.equal((await projecao('loja-a')).regime, 'producao');
  assert.equal((await projecao('loja-b')).regime, 'ensaio');
});

test('HOST_TOKEN, token revogado ou inventado não escrevem estado nenhum', async () => {
  const { env, reportar, projecao, hostToken } = await montar();
  const revogado = await criarAgentToken(env.APP_DB, { storeId: 'loja-a', revogado: true });
  assert.equal((await reportar(hostToken, situacao('loja-a'))).estado, 403);
  assert.equal((await reportar(revogado, situacao('loja-a'))).estado, 401);
  assert.equal((await reportar('inventado', situacao('loja-a'))).estado, 401);
  assert.equal((await reportar(undefined, situacao('loja-a'))).estado, 401);
  assert.equal(await projecao('loja-a'), null);
});

// ── 4. versão desconhecida · 5. payload inválido ──────────────────────────

test('versão de situação desconhecida é recusada', async () => {
  const { reportar, projecao, tokenA } = await montar();
  for (const contrato of ['situacao/2', 'situacao/0', 'situacao', '', null, 1]) {
    assert.equal((await reportar(tokenA, situacao('loja-a', { contrato }))).estado, 400, String(contrato));
  }
  const semContrato = situacao('loja-a');
  delete semContrato.contrato;
  assert.equal((await reportar(tokenA, semContrato)).estado, 400);
  assert.equal(await projecao('loja-a'), null);
});

test('payload inválido é recusado sem escrever nada', async () => {
  const { reportar, pedir, projecao, tokenA } = await montar();
  const cfg = FORMA.configuracao;
  const invalidos = {
    'regime desconhecido': { configuracao: { ...cfg, regime: 'autonomo' } },
    'dry_run como texto': { configuracao: { ...cfg, dry_run: 'true' } },
    'sem configuracao': { configuracao: undefined },
    'saude desconhecida': { saude: 'boa' },
    'viva não booleano': { viva: 'sim' },
    'parada incoerente': { viva: false, saude: 'ok' },
    'estado texto livre': { estado: 'Erro no Graph: token expirado' },
    'em fora da forma': { em: '2026-09-17 11:58:00' },
    'em impossível': { em: '2026-13-45T99:99:99Z' },
    'em no futuro': { em: '2026-09-17T12:30:00Z' },
    'loja em falta': { loja: '' },
    'batimento fora da forma': { batimento: [] },
    'ultima_passagem fora da forma': { batimento: { ...FORMA.batimento, ultima_passagem: 'ontem' } },
  };
  for (const [caso, alteracoes] of Object.entries(invalidos)) {
    // `undefined` desaparece no JSON.stringify: «sem configuracao» é mesmo sem a chave.
    assert.equal((await reportar(tokenA, situacao('loja-a', alteracoes))).estado, 400, caso);
  }
  for (const corpo of [null, [], 'situacao/1', 42]) {
    assert.equal((await reportar(tokenA, corpo)).estado, 400, JSON.stringify(corpo));
  }
  // JSON partido e corpo ausente.
  assert.equal((await pedir(AGENTE, '/v1/estado', { metodo: 'POST', bearer: tokenA, texto: '{"contrato":' })).estado, 400);
  assert.equal((await pedir(AGENTE, '/v1/estado', { metodo: 'POST', bearer: tokenA })).estado, 400);
  assert.equal(await projecao('loja-a'), null);
});

test('as chaves aceites são exactamente as do situacao/1 (fixture partilhada com o Python)', () => {
  assert.deepEqual([...CHAVES_TOPO].sort(), [...Object.keys(FORMA), 'nota'].sort());
});

// ── 6. replay idempotente e ordem ─────────────────────────────────────────

test('replay do mesmo relato é idempotente: uma linha, o mesmo conteúdo', async () => {
  const { env, reportar, projecao, tokenA } = await montar();
  const documento = situacao('loja-a');
  const primeira = await reportar(tokenA, documento);
  const antes = await projecao('loja-a');
  const segunda = await reportar(tokenA, documento, { agora: minutos(2) });
  assert.equal(primeira.estado, 200);
  assert.equal(segunda.estado, 200);
  const depois = await projecao('loja-a');
  // O conteúdo reportado é o mesmo; só a «última sincronização» avança.
  assert.deepEqual({ ...depois, reportado_em: null }, { ...antes, reportado_em: null });
  assert.equal(depois.reportado_em, minutos(2).toISOString());
  const { n } = await env.APP_DB.prepare('SELECT COUNT(*) AS n FROM store_runtime_state').first();
  assert.equal(n, 1);
});

test('um relato mais antigo, chegado atrasado, não sobrepõe o mais novo', async () => {
  const { reportar, projecao, tokenA } = await montar();
  await reportar(tokenA, situacao('loja-a', {
    em: '2026-09-17T11:59:00Z', viva: true, saude: 'ok', estado: 'ok',
  }));
  const atrasado = await reportar(tokenA, situacao('loja-a', { em: '2026-09-17T11:50:00Z' }), {
    agora: minutos(1),
  });
  assert.equal(atrasado.estado, 200);
  assert.deepEqual(atrasado.json, { projecao: 'obsoleta' });
  const linha = await projecao('loja-a');
  assert.equal(linha.situacao_em, '2026-09-17T11:59:00Z');
  assert.equal(linha.saude, 'ok');
  assert.equal(linha.reportado_em, AGORA.toISOString());
});

// ── 12. sem segredos nem PII em resposta, projeção ou audit ───────────────

test('caixa, ultimo_erro e tokens não chegam à resposta, à projeção nem ao audit', async () => {
  const { env, reportar, tokenA } = await montar();
  const pareceToken = 'A'.repeat(20) + 'b_c-d'.repeat(10);
  const auditAntes = (await env.APP_DB.prepare('SELECT COUNT(*) AS n FROM audit_log').first()).n;
  const resposta = await reportar(tokenA, situacao('loja-a', {
    configuracao: { ...FORMA.configuracao, caixa: 'segredo-pii@cliente.example' },
    batimento: { ...FORMA.batimento, ultimo_erro: `Graph 401 com ${pareceToken}` },
  }));
  assert.equal(resposta.estado, 200);

  const { results: linhas } = await env.APP_DB.prepare('SELECT * FROM store_runtime_state').all();
  const { results: audit } = await env.APP_DB.prepare('SELECT * FROM audit_log').all();
  for (const texto of [resposta.texto, JSON.stringify(linhas), JSON.stringify(audit)]) {
    for (const proibido of [tokenA, 'segredo-pii@cliente.example', pareceToken, 'Graph 401']) {
      assert.ok(!texto.includes(proibido), `fuga: ${proibido.slice(0, 12)}…`);
    }
  }
  // Um relato de estado não é um evento de audit: nada foi acrescentado.
  assert.equal(audit.length, auditAntes);
});

test('erros do /v1/estado não ecoam o corpo nem o token', async () => {
  const { reportar, tokenA } = await montar();
  const respostas = [
    await reportar(tokenA, situacao('loja-b', { configuracao: { ...FORMA.configuracao, caixa: 'x@pii.example' } })),
    await reportar(tokenA, situacao('loja-a', { contrato: 'situacao/9', store_id: 'loja-b' })),
  ];
  for (const { texto } of respostas) {
    assert.ok(!texto.includes(tokenA));
    assert.ok(!texto.includes('x@pii.example'));
    assert.ok(!texto.includes('loja-b'));
  }
});

// ── 11. o dashboard mostra a realidade reportada, e só ela ────────────────

test('intenção não aparece como runtime antes do relato real', async () => {
  const { env, reportar, wizard, tokenA } = await montar();
  // Intenção máxima, sem relato: desired revision gravada e provisioning job
  // dado como concluído. Nada disto é o host a dizer que a loja existe.
  await env.APP_DB.prepare(
    `INSERT INTO desired_config_revisions (store_id, revision, payload, criado_por, criado_em)
     VALUES ('loja-a', 1, '{"campos":{}}', 'user-1', ?)`,
  ).bind(AGORA.toISOString()).run();
  await env.APP_DB.prepare('UPDATE stores SET desired_revision = 1 WHERE id = ?').bind('loja-a').run();
  await env.APP_DB.prepare(
    `INSERT INTO provisioning_jobs (id, store_id, pool, estado, payload, desired_revision, created_at, finished_at, expires_at)
     VALUES ('job-1', 'loja-a', 'beta', 'succeeded', '{}', 1, ?, ?, ?)`,
  ).bind(AGORA.toISOString(), AGORA.toISOString(), minutos(60 * 24).toISOString()).run();
  await env.APP_DB.prepare(
    `INSERT INTO commands (id, store_id, type, state, created_at, expires_at)
     VALUES ('cmd-1', 'loja-a', 'pausar', 'pending', ?, ?)`,
  ).bind(AGORA.toISOString(), minutos(60).toISOString()).run();

  const antes = await wizard('loja-a');
  assert.equal(antes.estado, 200);
  assert.equal(antes.json.provisionamento.estado, 'succeeded');
  assert.equal(antes.json.runtime, null);

  // O relato real chega — e é ele, e só ele, que aparece.
  await reportar(tokenA, situacao('loja-a', {
    viva: true, saude: 'ok', estado: 'ok',
    batimento: { ...FORMA.batimento, ultima_passagem: '2026-09-17T11:57:00Z' },
  }));
  const depois = await wizard('loja-a', minutos(1));
  assert.deepEqual(depois.json.runtime, {
    online: true,
    ultima_sincronizacao: AGORA.toISOString(),
    situacao_em: '2026-09-17T11:58:00Z',
    ultima_passagem: '2026-09-17T11:57:00Z',
    estado: 'ok',
    saude: 'ok',
    regime: 'ensaio',
    dry_run: true,
    pausada: false,
  });
});

test('sem relato recente a loja deixa de contar como online — o último relato fica visível', async () => {
  const { reportar, wizard, tokenA } = await montar();
  await reportar(tokenA, situacao('loja-a'));
  assert.equal((await wizard('loja-a', minutos(14))).json.runtime.online, true);
  const velho = (await wizard('loja-a', minutos(16))).json.runtime;
  assert.equal(velho.online, false);
  assert.equal(velho.ultima_sincronizacao, AGORA.toISOString());
});

test('o runtime de uma loja nunca aparece na vista de outra', async () => {
  const { reportar, wizard, tokenB } = await montar();
  await reportar(tokenB, situacao('loja-b', { viva: true, saude: 'ok', estado: 'ok' }));
  // user-1 só tem membership em A: A continua sem relato; B é 404.
  assert.equal((await wizard('loja-a')).json.runtime, null);
  assert.equal((await wizard('loja-b')).estado, 404);
});
