// BR-01 — GET /v1/lease e POST /v1/utilizacao através do Worker (d1-memoria,
// sem rede): a lease emitida sobre o ledger, a uma só viva, a liquidação
// idempotente, a regra da lease perdida e a coerência do ledger.
//
// A concorrência prova-se de forma DETERMINÍSTICA: o pedido rival entra na
// janela exata (antes do INSERT da RESERVE, ou antes do batch da liquidação),
// em vez de depender do escalonamento de um Promise.all sobre um adaptador que
// não é a D1. O Promise.all fica como teste adicional, não como prova.

import assert from 'node:assert/strict';
import test from 'node:test';

import { responderPlanoAgente } from '../src/agente-api.js';
import { ErroHttp } from '../src/http.js';
import {
  MICROS_POR_UNIDADE, MOTIVO_LEASE_PERDIDA, TARIFA_BETA, emitirLease, lancar, saldo,
} from '../src/ledger.js';
import {
  GRACA_REPORTE_MS, LEASE_FRACAO_DIVISOR, LEASE_MAX_ABERTAS, LEASE_MINIMO_MICROS,
  LEASE_TETO_MICROS, LEASE_VALIDADE_MS, LIMITE_FECHO_POR_PEDIDO,
  MENSAGEM_LEASE_PERDIDA, MENSAGEM_REPORTE_DIVERGENTE, montanteDaLease,
} from '../src/utilizacao.js';
import { criarWorker } from '../src/worker.js';
import { d1Memoria } from './d1-memoria.js';
import { AGORA, criarAgentToken, criarHost, criarLoja } from './helpers.js';

const M = MICROS_POR_UNIDADE;
const MIN = 60 * 1000;
const HORA = 60 * MIN;
const LOJA_A = { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' };
const LOJA_B = { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' };
// Depois da validade (30 min) e da graça (24 h) da lease emitida em AGORA.
const DEPOIS_DA_GRACA = LEASE_VALIDADE_MS + GRACA_REPORTE_MS + MIN;

const iso = (ms) => new Date(AGORA.getTime() + ms).toISOString();

function reporte(leaseSeq, comercial, extra = {}) {
  return {
    tipo: 'utilizacao/1', lease_seq: leaseSeq,
    custo_fornecedor_micros: comercial, moeda_fornecedor: 'USD',
    custo_comercial_micros: comercial, tarifa_id: TARIFA_BETA, ...extra,
  };
}

// ── montagem ─────────────────────────────────────────────────────────────

async function montar() {
  const relogio = { agora: AGORA };
  const worker = criarWorker({ relogio: () => relogio.agora });
  const env = { APP_DB: d1Memoria(), AGENTE_HOSTNAME: 'agente.exemplo' };
  await criarLoja(env.APP_DB, LOJA_A);
  await criarLoja(env.APP_DB, LOJA_B);
  const tokenA = await criarAgentToken(env.APP_DB, { storeId: LOJA_A.id });
  const tokenB = await criarAgentToken(env.APP_DB, { storeId: LOJA_B.id });
  const tokenRevogado = await criarAgentToken(env.APP_DB, { storeId: LOJA_A.id, revogado: true });
  const tokenHost = await criarHost(env.APP_DB, { id: 'host-1', pool: 'beta' });
  const tokenIdDe = (storeId) => env.APP_DB.sqlite.prepare(
    'SELECT id FROM agent_tokens WHERE store_id = ? AND revogado_em IS NULL',
  ).get(storeId).id;
  const vistos = []; // o texto de todas as respostas, para a prova de «nada sensível»

  async function pedir(opcoes = {}) {
    const {
      metodo = 'GET', caminho = '/v1/lease', query = '', corpo, textoCorpo, ambiente = env,
    } = opcoes;
    const bearer = Object.hasOwn(opcoes, 'bearer') ? opcoes.bearer : tokenA;
    const headers = new Headers();
    if (bearer) headers.set('Authorization', `Bearer ${bearer}`);
    let body;
    if (textoCorpo !== undefined) body = textoCorpo;
    else if (corpo !== undefined) body = JSON.stringify(corpo);
    if (body !== undefined) headers.set('Content-Type', 'application/json');
    const resposta = await worker.fetch(
      new Request(`https://agente.exemplo${caminho}${query}`, { method: metodo, headers, body }), ambiente,
    );
    const texto = await resposta.text();
    vistos.push(texto);
    let json = null;
    try { json = JSON.parse(texto); } catch { /* sem corpo */ }
    return { resposta, estado: resposta.status, texto, corpo: json };
  }

  const reportar = (corpo, opcoes = {}) => pedir({
    metodo: 'POST', caminho: '/v1/utilizacao', corpo, ...opcoes,
  });
  const creditar = (storeId, micros, moeda = 'USD') => lancar(env.APP_DB, {
    storeId, tipo: 'CREDIT', montanteMicros: micros, moedaComercial: moeda, ator: 'operador', agora: AGORA,
  });
  // O relógio do Worker, em deslocamento desde AGORA.
  const avancar = (ms) => { relogio.agora = new Date(AGORA.getTime() + ms); };
  const linhas = (sql, ...args) => env.APP_DB.sqlite.prepare(sql).all(...args).map((l) => ({ ...l }));
  const ledger = (storeId = LOJA_A.id) => linhas(
    'SELECT * FROM usage_ledger WHERE store_id = ? ORDER BY seq', storeId,
  );
  const doTipo = (tipo, storeId = LOJA_A.id) => ledger(storeId).filter((e) => e.tipo === tipo);
  const audits = (acao) => linhas(
    acao ? 'SELECT * FROM audit_log WHERE acao = ? ORDER BY em, rowid'
      : "SELECT * FROM audit_log WHERE acao LIKE 'credito.%' ORDER BY em, rowid",
    ...(acao ? [acao] : []),
  );
  return {
    env, pedir, reportar, creditar, avancar, ledger, doTipo, audits, linhas, vistos,
    tokenA, tokenB, tokenRevogado, tokenHost, tokenIdDe,
  };
}

// 200 de uma lease: exatamente as quatro chaves, nunca em cache.
function lease200(r, esperado) {
  assert.equal(r.estado, 200, r.texto);
  assert.deepEqual(r.corpo, esperado);
  assert.equal(r.resposta.headers.get('Cache-Control'), 'no-store');
  assert.match(r.resposta.headers.get('Content-Type'), /^application\/json/);
}

function erro(r, estado, mensagem) {
  assert.equal(r.estado, estado, r.texto);
  assert.deepEqual(Object.keys(r.corpo).sort(), ['erro', 'ok']);
  assert.equal(r.corpo.ok, false);
  if (mensagem) assert.equal(r.corpo.erro, mensagem);
  assert.equal(r.resposta.headers.get('Cache-Control'), 'no-store');
}

// O saldo reconstruído por soma manual sobre os eventos tem de bater com saldo();
// o disponível nunca é negativo e, por lease liquidada, RESERVE = SETTLE + RELEASE.
async function verificarCoerencia(s, storeId = LOJA_A.id, { tudoLiquidado = false } = {}) {
  let atribuido = 0; let utilizado = 0; let reservado = 0;
  const porLease = new Map();
  for (const e of s.ledger(storeId)) {
    if (e.tipo === 'CREDIT' || e.tipo === 'ADJUSTMENT') atribuido += e.montante_micros;
    if (e.tipo === 'RESERVE') reservado += e.montante_micros;
    if (e.tipo === 'SETTLE') { utilizado += e.custo_comercial_micros; reservado -= e.montante_micros; }
    if (e.tipo === 'RELEASE') reservado -= e.montante_micros;
    if (e.lease_seq !== null) {
      porLease.set(e.lease_seq, { ...porLease.get(e.lease_seq), [e.tipo]: e.montante_micros });
    }
  }
  const real = await saldo(s.env.APP_DB, storeId);
  assert.deepEqual(real, {
    atribuido_micros: atribuido, utilizado_micros: utilizado, reservado_micros: reservado,
    disponivel_micros: atribuido - utilizado - reservado, moeda_comercial: real.moeda_comercial,
  });
  assert.ok(real.disponivel_micros >= 0, 'disponível negativo');
  assert.ok(real.reservado_micros >= 0, 'reservado negativo');
  for (const [seq, eventos] of porLease) {
    if (eventos.SETTLE !== undefined || eventos.RELEASE !== undefined) {
      assert.equal(eventos.RESERVE, (eventos.SETTLE ?? 0) + (eventos.RELEASE ?? 0), `lease ${seq}`);
    }
  }
  if (tudoLiquidado) assert.equal(real.reservado_micros, 0);
}

// ── a política do montante ───────────────────────────────────────────────

test('montanteDaLease: fração, teto e mínimo, sempre inteiros e nunca acima do disponível', () => {
  assert.equal(LEASE_FRACAO_DIVISOR, 4);
  assert.equal(LEASE_TETO_MICROS, 2_000_000);
  assert.equal(LEASE_MINIMO_MICROS, 100_000);
  for (const [disponivel, esperado] of [
    [100 * M, 2_000_000], // teto
    [8 * M, 2_000_000], // exatamente o teto
    [7_999_999, 1_999_999], // fração arredondada para baixo, abaixo do teto
    [4 * M, 1 * M],
    [1 * M, 250_000],
    [400_000, 100_000], // fração == mínimo
    [399_999, 100_000], // fração abaixo do mínimo sobe ao mínimo
    [300_000, 100_000],
    [100_000, 100_000], // mínimo == disponível
    [99_999, null], // abaixo do mínimo útil
    [50_000, null],
    [0, null],
    [-5, null],
    [1.5, null],
    [NaN, null],
  ]) {
    assert.equal(montanteDaLease(disponivel), esperado, String(disponivel));
    if (esperado !== null) assert.ok(esperado <= disponivel);
  }
});

for (const [credito, esperado] of [
  [100 * M, 2_000_000], [1 * M, 250_000], [300_000, 100_000], [100_000, 100_000],
]) {
  test(`GET /v1/lease com crédito de ${credito} micros emite ${esperado}`, async () => {
    const s = await montar();
    await s.creditar(LOJA_A.id, credito);
    const r = await s.pedir();
    lease200(r, {
      lease_seq: 1, montante_micros: esperado, moeda_comercial: 'USD', expira_em: iso(LEASE_VALIDADE_MS),
    });
    assert.equal(s.doTipo('RESERVE')[0].montante_micros, esperado);
    await verificarCoerencia(s);
  });
}

// ── GET /v1/lease ────────────────────────────────────────────────────────

test('GET /v1/lease sem crédito é 204, sem corpo, no-store e sem escrever nada', async () => {
  const s = await montar();
  const r = await s.pedir();
  assert.equal(r.estado, 204);
  assert.equal(r.texto, '');
  assert.equal(r.resposta.headers.get('Cache-Control'), 'no-store');
  assert.equal(s.ledger().length, 0);
  assert.equal(s.audits().length, 0);
});

test('GET /v1/lease com crédito abaixo do mínimo útil é 204', async () => {
  const s = await montar();
  await s.creditar(LOJA_A.id, 50_000);
  const r = await s.pedir();
  assert.equal(r.estado, 204);
  assert.equal(r.texto, '');
  assert.equal(r.resposta.headers.get('Cache-Control'), 'no-store');
  assert.deepEqual(s.doTipo('RESERVE'), []);
});

test('GET /v1/lease emite uma lease nova (ledger e audit) com a validade definida', async () => {
  const s = await montar();
  await s.creditar(LOJA_A.id, 1 * M);
  const r = await s.pedir();
  lease200(r, {
    lease_seq: 1, montante_micros: 250_000, moeda_comercial: 'USD', expira_em: iso(LEASE_VALIDADE_MS),
  });
  const [reserva] = s.doTipo('RESERVE');
  assert.equal(reserva.lease_seq, 1);
  assert.equal(reserva.expira_em, iso(LEASE_VALIDADE_MS));
  assert.equal(reserva.ator, `agente:${s.tokenIdDe(LOJA_A.id)}`);
  const [registo, ...resto] = s.audits('credito.lease_emitida');
  assert.equal(resto.length, 0);
  assert.equal(registo.store_id, LOJA_A.id);
  assert.equal(registo.alvo, '1');
  assert.deepEqual(JSON.parse(registo.depois), { montante_micros: 250_000, expira_em: iso(LEASE_VALIDADE_MS) });
  await verificarCoerencia(s);
});

test('GET repetido enquanto a lease vive devolve a MESMA lease, sem prolongar nem reservar mais', async () => {
  const s = await montar();
  await s.creditar(LOJA_A.id, 10 * M);
  const primeira = await s.pedir();
  s.avancar(10 * MIN);
  const segunda = await s.pedir();
  s.avancar(LEASE_VALIDADE_MS - 1);
  const terceira = await s.pedir(); // um milissegundo antes de expirar
  assert.equal(primeira.estado, 200);
  assert.deepEqual(segunda.corpo, primeira.corpo);
  assert.deepEqual(terceira.corpo, primeira.corpo);
  assert.equal(segunda.corpo.expira_em, iso(LEASE_VALIDADE_MS)); // não prolonga
  assert.equal(s.doTipo('RESERVE').length, 1);
  assert.equal(s.audits('credito.lease_emitida').length, 1);
});

test('corrida determinística: o GET rival que entra antes do INSERT da RESERVE ganha e ambos devolvem a mesma lease', async () => {
  const s = await montar();
  await s.creditar(LOJA_A.id, 10 * M);
  const base = s.env.APP_DB;
  let rival = null;
  const dbEmCorrida = {
    ...base,
    prepare(sql) {
      const statement = base.prepare(sql);
      if (!sql.includes("'RESERVE',")) return statement; // só o INSERT da emissão
      return {
        bind(...args) {
          statement.bind(...args);
          return {
            async first() {
              if (rival === null) rival = await s.pedir(); // o rival corre primeiro, a sério
              return statement.first();
            },
          };
        },
      };
    },
  };
  const nossa = await s.pedir({ ambiente: { ...s.env, APP_DB: dbEmCorrida } });
  assert.notEqual(rival, null);
  assert.equal(rival.estado, 200);
  assert.equal(nossa.estado, 200);
  assert.deepEqual(nossa.corpo, rival.corpo);
  assert.equal(nossa.corpo.lease_seq, 1);
  assert.equal(s.doTipo('RESERVE').length, 1); // a nossa emissão não gravou nada
  assert.equal(s.audits('credito.lease_emitida').length, 1);
  await verificarCoerencia(s);
});

test('cinco GET concorrentes: uma só lease viva', async () => {
  const s = await montar();
  await s.creditar(LOJA_A.id, 10 * M);
  const respostas = await Promise.all(Array.from({ length: 5 }, () => s.pedir()));
  for (const r of respostas) assert.equal(r.estado, 200, r.texto);
  assert.equal(new Set(respostas.map((r) => r.corpo.lease_seq)).size, 1);
  assert.equal(s.doTipo('RESERVE').length, 1);
  assert.equal(s.audits('credito.lease_emitida').length, 1);
  await verificarCoerencia(s);
});

test('a moeda comercial da lease é a da loja', async () => {
  const s = await montar();
  await s.creditar(LOJA_A.id, 4 * M, 'EUR');
  lease200(await s.pedir(), {
    lease_seq: 1, montante_micros: 1 * M, moeda_comercial: 'EUR', expira_em: iso(LEASE_VALIDADE_MS),
  });
  assert.equal(s.doTipo('RESERVE')[0].moeda_comercial, 'EUR');
});

test('GET /v1/lease: a loja nunca vem do pedido — query é 400 e não escreve', async () => {
  const s = await montar();
  await s.creditar(LOJA_A.id, 10 * M);
  for (const query of ['?store_id=loja-b', '?loja=loja-b', '?x=1']) {
    erro(await s.pedir({ query }), 400);
  }
  assert.deepEqual(s.doTipo('RESERVE'), []);
  assert.equal(s.audits().length, 0);
});

const fluxoDe = (texto) => new ReadableStream({
  start(controlador) {
    if (texto.length > 0) controlador.enqueue(new TextEncoder().encode(texto));
    controlador.close();
  },
});

for (const [nome, pedido] of [
  ['corpo JSON', { corpo: JSON.stringify({ store_id: 'loja-b' }) }],
  ['corpo vazio (stream sem Content-Length)', { corpo: '' }],
  ['corpo só de espaços', { corpo: '   ' }],
  ['Content-Length 5 sem body', { cl: '5' }],
  ['Content-Length 0 com bytes', { cl: '0', corpo: 'x' }],
]) {
  test(`GET /v1/lease com ${nome} é 400 de mensagem fixa, sem escrever nada`, async () => {
    const s = await montar();
    await s.creditar(LOJA_A.id, 10 * M);
    // A Request do Node não admite corpo num GET: um pedido mínimo com o mesmo contrato.
    const headers = new Headers({ Authorization: `Bearer ${s.tokenA}` });
    if (pedido.cl !== undefined) headers.set('Content-Length', pedido.cl);
    const request = {
      url: 'https://agente.exemplo/v1/lease', method: 'GET', headers,
      body: pedido.corpo === undefined ? null : fluxoDe(pedido.corpo),
    };
    await assert.rejects(
      responderPlanoAgente(request, s.env, AGORA),
      (e) => e instanceof ErroHttp && e.estado === 400 && e.message === 'GET /v1/lease não tem corpo.',
    );
    assert.deepEqual(s.doTipo('RESERVE'), []);
  });
}

test('isolamento A/B: o token de A nunca recebe nem toca a lease de B', async () => {
  const s = await montar();
  await s.creditar(LOJA_A.id, 1 * M);
  await s.creditar(LOJA_B.id, 2 * M);
  const a = await s.pedir();
  const b = await s.pedir({ bearer: s.tokenB });
  lease200(a, { lease_seq: 1, montante_micros: 250_000, moeda_comercial: 'USD', expira_em: iso(LEASE_VALIDADE_MS) });
  lease200(b, { lease_seq: 1, montante_micros: 500_000, moeda_comercial: 'USD', expira_em: iso(LEASE_VALIDADE_MS) });
  assert.equal(s.doTipo('RESERVE', LOJA_A.id)[0].montante_micros, 250_000);
  assert.equal(s.doTipo('RESERVE', LOJA_B.id)[0].montante_micros, 500_000);
  // Repetir devolve cada uma a sua.
  assert.equal((await s.pedir()).corpo.montante_micros, 250_000);
  assert.equal((await s.pedir({ bearer: s.tokenB })).corpo.montante_micros, 500_000);
  // Uma loja sem crédito não recebe a lease de outra.
  const s2 = await montar();
  await s2.creditar(LOJA_B.id, 10 * M);
  await s2.pedir({ bearer: s2.tokenB });
  assert.equal((await s2.pedir()).estado, 204);
  assert.deepEqual(s2.doTipo('RESERVE', LOJA_A.id), []);
});

for (const [metodo, caminho, corpo] of [
  ['GET', '/v1/lease', undefined],
  ['POST', '/v1/utilizacao', reporte(1, 100)],
]) {
  test(`${metodo} ${caminho}: HOST_TOKEN é 403, inválido/revogado/em falta é 401`, async () => {
    const s = await montar();
    await s.creditar(LOJA_A.id, 10 * M);
    const base = { metodo, caminho, corpo };
    erro(await s.pedir({ ...base, bearer: s.tokenHost }), 403);
    erro(await s.pedir({ ...base, bearer: 'token-que-nao-existe' }), 401);
    erro(await s.pedir({ ...base, bearer: s.tokenRevogado }), 401);
    erro(await s.pedir({ ...base, bearer: undefined }), 401);
    assert.equal(s.ledger().length, 1); // só o CREDIT
  });
}

test('métodos errados são 405', async () => {
  const s = await montar();
  erro(await s.pedir({ metodo: 'POST', caminho: '/v1/lease', corpo: {} }), 405);
  erro(await s.pedir({ metodo: 'GET', caminho: '/v1/utilizacao' }), 405);
});

// ── leases expiradas e a regra da lease perdida ──────────────────────────

test('lease expirada dentro da graça: o GET emite uma nova e a antiga continua por reportar', async () => {
  const s = await montar();
  await s.creditar(LOJA_A.id, 10 * M);
  const primeira = await s.pedir();
  s.avancar(LEASE_VALIDADE_MS + MIN);
  const segunda = await s.pedir();
  assert.equal(segunda.estado, 200);
  assert.equal(segunda.corpo.lease_seq, primeira.corpo.lease_seq + 1);
  assert.equal(s.doTipo('RESERVE').length, 2);
  assert.deepEqual(s.doTipo('SETTLE'), []); // a antiga não foi tocada
  assert.deepEqual(s.audits('credito.lease_perdida'), []);
});

test(`com ${LEASE_MAX_ABERTAS} leases por reportar o GET é 204 e não emite`, async () => {
  const s = await montar();
  await s.creditar(LOJA_A.id, 10 * M);
  await s.pedir(); // lease 1
  s.avancar(LEASE_VALIDADE_MS + MIN);
  await s.pedir(); // lease 2
  s.avancar(2 * (LEASE_VALIDADE_MS + MIN));
  assert.equal(LEASE_MAX_ABERTAS, 2);
  const r = await s.pedir();
  assert.equal(r.estado, 204);
  assert.equal(r.texto, '');
  assert.equal(s.doTipo('RESERVE').length, 2);
  // Reportar uma delas liberta a emissão.
  assert.equal((await s.reportar(reporte(1, 100_000))).estado, 200);
  const nova = await s.pedir();
  assert.equal(nova.estado, 200);
  assert.equal(nova.corpo.lease_seq, 3);
  await verificarCoerencia(s);
});

test('passada a graça o GET fecha a lease perdida pelo total reservado, uma só vez, com audit', async () => {
  const s = await montar();
  await s.creditar(LOJA_A.id, 10 * M);
  const perdida = await s.pedir(); // 2_000_000, expira às +30 min
  assert.equal(perdida.corpo.montante_micros, 2_000_000);
  s.avancar(DEPOIS_DA_GRACA);
  const nova = await s.pedir();
  assert.equal(nova.estado, 200);
  assert.equal(nova.corpo.lease_seq, 2);

  const [settle] = s.doTipo('SETTLE');
  assert.equal(settle.lease_seq, 1);
  assert.equal(settle.montante_micros, 2_000_000);
  assert.equal(settle.custo_comercial_micros, 2_000_000);
  assert.equal(settle.custo_fornecedor_micros, null);
  assert.equal(settle.motivo, MOTIVO_LEASE_PERDIDA);
  assert.equal(settle.tarifa_id, TARIFA_BETA);
  assert.equal(s.doTipo('RELEASE').length, 1);
  assert.equal(s.doTipo('RELEASE')[0].montante_micros, 0);

  const [registo, ...resto] = s.audits('credito.lease_perdida');
  assert.equal(resto.length, 0);
  assert.equal(registo.alvo, '1');
  assert.equal(registo.ator, 'sweep');
  assert.deepEqual(JSON.parse(registo.depois), { montante_micros: 2_000_000 });

  // Mais pedidos não fecham nem auditam outra vez.
  await s.pedir();
  await s.pedir();
  assert.equal(s.doTipo('SETTLE').length, 1);
  assert.equal(s.audits('credito.lease_perdida').length, 1);
  const real = await saldo(s.env.APP_DB, LOJA_A.id);
  assert.equal(real.utilizado_micros, 2_000_000);
  assert.equal(real.reservado_micros, 2_000_000); // só a lease 2, viva
  await verificarCoerencia(s);
});

test('o fecho de leases perdidas por pedido tem limite', async () => {
  const s = await montar();
  const total = LIMITE_FECHO_POR_PEDIDO + 2;
  await s.creditar(LOJA_A.id, 1000 * M);
  // Leases expiradas sem reporte, emitidas diretamente no ledger (a emissão por
  // GET nunca passa de LEASE_MAX_ABERTAS).
  for (let i = 0; i < total; i += 1) {
    await emitirLease(s.env.APP_DB, {
      storeId: LOJA_A.id, montanteMicros: 100_000, expiraEm: iso(MIN), ator: 'teste', agora: AGORA,
    });
  }
  s.avancar(DEPOIS_DA_GRACA);
  await s.pedir();
  assert.equal(s.doTipo('SETTLE').length, LIMITE_FECHO_POR_PEDIDO);
  assert.equal(s.audits('credito.lease_perdida').length, LIMITE_FECHO_POR_PEDIDO);
  await s.pedir();
  assert.equal(s.doTipo('SETTLE').length, total);
  assert.equal(s.audits('credito.lease_perdida').length, total);
  await verificarCoerencia(s);
});

// ── POST /v1/utilizacao ──────────────────────────────────────────────────

async function comLease(credito = 1 * M, moeda = 'USD') {
  const s = await montar();
  await s.creditar(LOJA_A.id, credito, moeda);
  const emitida = await s.pedir();
  assert.equal(emitida.estado, 200, emitida.texto);
  return { s, lease: emitida.corpo };
}

test('POST com reporte válido liquida: SETTLE + RELEASE somam o montante e a resposta não traz lease', async () => {
  const { s, lease } = await comLease(); // 250_000
  const r = await s.reportar(reporte(lease.lease_seq, 100_000));
  assert.equal(r.estado, 200, r.texto);
  assert.deepEqual(r.corpo, { estado: 'liquidada' });
  assert.equal(r.resposta.headers.get('Cache-Control'), 'no-store');

  const [reserva] = s.doTipo('RESERVE');
  const [settle] = s.doTipo('SETTLE');
  const [release] = s.doTipo('RELEASE');
  assert.equal(settle.montante_micros, 100_000);
  assert.equal(settle.custo_comercial_micros, 100_000);
  assert.equal(settle.custo_fornecedor_micros, 100_000);
  assert.equal(settle.moeda_fornecedor, 'USD');
  assert.equal(settle.motivo, null);
  assert.equal(release.montante_micros, 150_000);
  assert.equal(settle.montante_micros + release.montante_micros, reserva.montante_micros);
  const real = await saldo(s.env.APP_DB, LOJA_A.id);
  assert.equal(real.utilizado_micros, 100_000);
  assert.equal(real.reservado_micros, 0);
  assert.equal(real.disponivel_micros, 900_000);

  const [registo, ...resto] = s.audits('credito.lease_liquidada');
  assert.equal(resto.length, 0);
  assert.equal(registo.alvo, '1');
  assert.deepEqual(JSON.parse(registo.depois), { custo_comercial_micros: 100_000 });
  assert.match(registo.ator, /^agente:/);
  await verificarCoerencia(s, LOJA_A.id, { tudoLiquidado: true });
});

test('a lease seguinte não vem no POST: o runtime pede-a por GET', async () => {
  const { s, lease } = await comLease(10 * M);
  const r = await s.reportar(reporte(lease.lease_seq, 0));
  assert.deepEqual(r.corpo, { estado: 'liquidada' });
  assert.equal(s.doTipo('RESERVE').length, 1);
  const seguinte = await s.pedir();
  assert.equal(seguinte.corpo.lease_seq, 2);
});

test('a moeda comercial do SETTLE é a da RESERVE, não a do reporte', async () => {
  const { s, lease } = await comLease(4 * M, 'EUR'); // 1_000_000 EUR
  const r = await s.reportar(reporte(lease.lease_seq, 400_000)); // fornecedor em USD
  assert.deepEqual(r.corpo, { estado: 'liquidada' });
  const [settle] = s.doTipo('SETTLE');
  assert.equal(settle.moeda_comercial, 'EUR');
  assert.equal(settle.moeda_fornecedor, 'USD');
  assert.equal(settle.custo_comercial_micros, 400_000);
  await verificarCoerencia(s, LOJA_A.id, { tudoLiquidado: true });
});

test('replay idempotente: ja_liquidada, sem novas linhas nem novo audit', async () => {
  const { s, lease } = await comLease();
  const corpo = reporte(lease.lease_seq, 100_000);
  await s.reportar(corpo);
  const antes = s.ledger();
  const replay = await s.reportar(corpo);
  assert.equal(replay.estado, 200, replay.texto);
  assert.deepEqual(replay.corpo, { estado: 'ja_liquidada' });
  assert.deepEqual(s.ledger(), antes);
  assert.equal(s.audits('credito.lease_liquidada').length, 1);
  assert.deepEqual((await s.reportar(corpo)).corpo, { estado: 'ja_liquidada' });
});

test('replay divergente de uma liquidação registada é 409 e não escreve', async () => {
  const { s, lease } = await comLease();
  await s.reportar(reporte(lease.lease_seq, 100_000));
  const antes = s.ledger();
  for (const diferente of [
    reporte(lease.lease_seq, 120_000),
    reporte(lease.lease_seq, 100_000, { custo_fornecedor_micros: 90_000 }),
  ]) {
    erro(await s.reportar(diferente), 409, MENSAGEM_REPORTE_DIVERGENTE);
  }
  assert.deepEqual(s.ledger(), antes);
});

test('corrida de duas liquidações: só uma escreve, a outra relê e devolve ja_liquidada', async () => {
  const { s, lease } = await comLease();
  const corpo = reporte(lease.lease_seq, 100_000);
  const base = s.env.APP_DB;
  let rival = null;
  const dbEmCorrida = {
    ...base,
    async batch(statements) {
      if (rival === null) rival = await s.reportar(corpo); // o rival liquida primeiro, a sério
      return base.batch(statements); // este perde por constraint
    },
  };
  const nossa = await s.reportar(corpo, { ambiente: { ...s.env, APP_DB: dbEmCorrida } });
  assert.deepEqual(rival.corpo, { estado: 'liquidada' });
  assert.equal(nossa.estado, 200, nossa.texto);
  assert.deepEqual(nossa.corpo, { estado: 'ja_liquidada' });
  assert.equal(s.doTipo('SETTLE').length, 1);
  assert.equal(s.doTipo('RELEASE').length, 1);
  assert.equal(s.audits('credito.lease_liquidada').length, 1);
  await verificarCoerencia(s, LOJA_A.id, { tudoLiquidado: true });
});

test('um reporte que excede a lease é 409 e não escreve', async () => {
  const { s, lease } = await comLease(); // 250_000
  const antes = s.ledger();
  erro(await s.reportar(reporte(lease.lease_seq, 250_001)), 409, 'O reporte excede a lease reservada.');
  assert.deepEqual(s.ledger(), antes);
  assert.deepEqual(s.audits('credito.lease_liquidada'), []);
  // O limite exato é aceite: o custo nunca excede o que a lease reservou.
  assert.deepEqual((await s.reportar(reporte(lease.lease_seq, 250_000))).corpo, { estado: 'liquidada' });
  assert.equal(s.doTipo('RELEASE')[0].montante_micros, 0);
});

test('lease de outra loja e lease desconhecida são 404 indistinguíveis, sem tocar nos ledgers', async () => {
  const s = await montar();
  await s.creditar(LOJA_A.id, 1 * M);
  await s.creditar(LOJA_B.id, 1 * M);
  await s.pedir(); // lease 1 da loja A; a B não tem nenhuma
  const antesA = s.ledger(LOJA_A.id);
  const antesB = s.ledger(LOJA_B.id);
  const deOutraLoja = await s.reportar(reporte(1, 100_000), { bearer: s.tokenB });
  const desconhecida = await s.reportar(reporte(99, 100_000), { bearer: s.tokenB });
  erro(deOutraLoja, 404);
  erro(desconhecida, 404);
  assert.equal(deOutraLoja.texto, desconhecida.texto); // nunca revela a existência
  assert.deepEqual(s.ledger(LOJA_A.id), antesA);
  assert.deepEqual(s.ledger(LOJA_B.id), antesB);
  assert.deepEqual(s.audits(), s.audits('credito.lease_emitida')); // nada além da emissão de A
  // E a lease de A continua liquidável por A.
  assert.deepEqual((await s.reportar(reporte(1, 100_000))).corpo, { estado: 'liquidada' });
});

test('reportes inválidos são 400 e não escrevem nada', async () => {
  const { s, lease } = await comLease();
  const seq = lease.lease_seq;
  const antes = s.ledger();
  const invalidos = [
    reporte(seq, 100_000, { store_id: LOJA_B.id }),
    reporte(seq, 100_000, { loja: LOJA_A.id }),
    reporte(seq, 100_000, { extra: 1 }),
    reporte(seq, 100_000, { moeda_comercial: 'USD' }), // a moeda comercial nunca vem do reporte
    reporte(seq, 100_000, { moeda_fornecedor: 'EUR' }), // incoerente com a tarifa beta
    reporte(seq, 100_000, { moeda_fornecedor: 'usd' }),
    reporte(seq, 100_000, { tarifa_id: 'outra' }),
    reporte(seq, 100_000, { tipo: 'utilizacao/2' }),
    reporte(0, 100_000),
    reporte(-1, 100_000),
    reporte(1.5, 100_000),
    reporte('1', 100_000),
    reporte(seq, -1),
    reporte(seq, 1.5),
    reporte(seq, '100'),
    reporte(seq, 100_000, { custo_fornecedor_micros: -5 }),
    { tipo: 'utilizacao/1', lease_seq: seq },
    [reporte(seq, 100_000)],
    null,
    'texto',
    7,
  ];
  for (const mau of invalidos) {
    erro(await s.reportar(mau), 400);
  }
  erro(await s.pedir({ metodo: 'POST', caminho: '/v1/utilizacao' }), 400); // sem corpo
  erro(await s.pedir({ metodo: 'POST', caminho: '/v1/utilizacao', textoCorpo: '{' }), 400);
  erro(await s.reportar(reporte(seq, 100_000), { query: '?store_id=loja-b' }), 400);
  erro(await s.reportar(reporte(seq, 100_000), { query: '?x=1' }), 400);
  assert.deepEqual(s.ledger(), antes);
  assert.deepEqual(s.audits('credito.lease_liquidada'), []);
});

test('um SETTLE gravado sem RELEASE é completado pelo POST e o reservado volta a 0', async () => {
  const { s, lease } = await comLease(); // 250_000
  // A tentativa antiga que morreu a meio: SETTLE gravado, RELEASE perdido.
  await lancar(s.env.APP_DB, {
    storeId: LOJA_A.id, tipo: 'SETTLE', montanteMicros: 100_000, leaseSeq: lease.lease_seq,
    custoFornecedorMicros: 100_000, moedaFornecedor: 'USD', custoComercialMicros: 100_000,
    tarifaId: TARIFA_BETA, ator: 'deploy-antigo', agora: AGORA,
  });
  assert.equal((await saldo(s.env.APP_DB, LOJA_A.id)).reservado_micros, 150_000);

  const r = await s.reportar(reporte(lease.lease_seq, 100_000));
  assert.deepEqual(r.corpo, { estado: 'liquidada' });
  assert.equal(s.doTipo('RELEASE')[0].montante_micros, 150_000);
  assert.equal((await saldo(s.env.APP_DB, LOJA_A.id)).reservado_micros, 0);
  assert.equal(s.audits('credito.lease_liquidada').length, 1);
  assert.deepEqual((await s.reportar(reporte(lease.lease_seq, 100_000))).corpo, { estado: 'ja_liquidada' });
  await verificarCoerencia(s, LOJA_A.id, { tudoLiquidado: true });
});

// ── o reporte tardio ─────────────────────────────────────────────────────

test('reporte tardio DENTRO da graça liquida normalmente', async () => {
  const { s, lease } = await comLease(10 * M); // 2_000_000
  s.avancar(LEASE_VALIDADE_MS + GRACA_REPORTE_MS - MIN); // expirada, ainda na graça
  const r = await s.reportar(reporte(lease.lease_seq, 750_000));
  assert.equal(r.estado, 200, r.texto);
  assert.deepEqual(r.corpo, { estado: 'liquidada' });
  assert.equal(s.doTipo('SETTLE')[0].custo_comercial_micros, 750_000);
  assert.equal(s.doTipo('SETTLE')[0].motivo, null);
  assert.equal(s.doTipo('RELEASE')[0].montante_micros, 1_250_000);
  assert.deepEqual(s.audits('credito.lease_perdida'), []);
  assert.deepEqual(s.audits('credito.reporte_tardio'), []);
  await verificarCoerencia(s, LOJA_A.id, { tudoLiquidado: true });
});

test('reporte tardio DEPOIS da graça sem GET prévio: 409, lease fechada pelo total, audit uma só vez', async () => {
  const { s, lease } = await comLease(10 * M); // 2_000_000
  s.avancar(DEPOIS_DA_GRACA);
  const r = await s.reportar(reporte(lease.lease_seq, 750_000));
  erro(r, 409, MENSAGEM_LEASE_PERDIDA);
  const [settle] = s.doTipo('SETTLE');
  assert.equal(settle.montante_micros, 2_000_000);
  assert.equal(settle.custo_comercial_micros, 2_000_000); // o consumo real fica coberto pelo total
  assert.equal(settle.motivo, MOTIVO_LEASE_PERDIDA);
  assert.equal(s.doTipo('RELEASE')[0].montante_micros, 0);
  assert.equal(s.audits('credito.lease_perdida').length, 1);

  const [tardio, ...resto] = s.audits('credito.reporte_tardio');
  assert.equal(resto.length, 0);
  assert.equal(tardio.alvo, '1');
  assert.deepEqual(JSON.parse(tardio.depois), { custo_comercial_micros: 750_000 });

  // Replays (iguais ou diferentes): o mesmo 409, sem reabrir e sem mais audit.
  const antes = s.ledger();
  erro(await s.reportar(reporte(lease.lease_seq, 750_000)), 409, MENSAGEM_LEASE_PERDIDA);
  erro(await s.reportar(reporte(lease.lease_seq, 10)), 409, MENSAGEM_LEASE_PERDIDA);
  assert.deepEqual(s.ledger(), antes);
  assert.equal(s.audits('credito.reporte_tardio').length, 1);
  assert.equal(s.audits('credito.lease_perdida').length, 1);
  await verificarCoerencia(s, LOJA_A.id, { tudoLiquidado: true });
});

test('reporte tardio depois de o GET ter fechado a lease: 409, sem novas linhas', async () => {
  const { s, lease } = await comLease(10 * M);
  s.avancar(DEPOIS_DA_GRACA);
  assert.equal((await s.pedir()).corpo.lease_seq, 2); // o GET fecha a 1 e emite a 2
  const antes = s.ledger();
  erro(await s.reportar(reporte(lease.lease_seq, 750_000)), 409, MENSAGEM_LEASE_PERDIDA);
  assert.deepEqual(s.ledger(), antes);
  assert.equal(s.audits('credito.lease_perdida').length, 1);
  assert.equal(s.audits('credito.reporte_tardio').length, 1);
});

// ── coerência do ledger, audit e nada sensível ───────────────────────────

test('depois de uma sequência mista de GET/POST/expiração o ledger reconstrói-se e fecha a 0', async () => {
  const s = await montar();
  await s.creditar(LOJA_A.id, 10 * M);
  await verificarCoerencia(s);

  assert.equal((await s.pedir()).corpo.lease_seq, 1);
  assert.deepEqual((await s.reportar(reporte(1, 500_000))).corpo, { estado: 'liquidada' });
  assert.equal((await s.pedir()).corpo.lease_seq, 2);
  await verificarCoerencia(s);

  s.avancar(LEASE_VALIDADE_MS + MIN);
  assert.equal((await s.pedir()).corpo.lease_seq, 3); // a 2 expirou sem reporte
  s.avancar(2 * (LEASE_VALIDADE_MS + MIN));
  assert.equal((await s.pedir()).estado, 204); // 2 e 3 por reportar
  await verificarCoerencia(s);

  // A lease 2 passa a graça: perdida. A 3 ainda está na graça.
  s.avancar(LEASE_VALIDADE_MS + GRACA_REPORTE_MS + MIN);
  const quarta = await s.pedir();
  assert.equal(quarta.corpo.lease_seq, 4);
  assert.equal(s.doTipo('SETTLE').find((e) => e.lease_seq === 2).motivo, MOTIVO_LEASE_PERDIDA);
  assert.equal(s.doTipo('SETTLE').find((e) => e.lease_seq === 3), undefined);

  assert.deepEqual((await s.reportar(reporte(3, 100_000))).corpo, { estado: 'liquidada' }); // tardio na graça
  assert.deepEqual((await s.reportar(reporte(4, 0))).corpo, { estado: 'liquidada' });
  erro(await s.reportar(reporte(2, 50_000)), 409, MENSAGEM_LEASE_PERDIDA);
  await verificarCoerencia(s, LOJA_A.id, { tudoLiquidado: true });

  const real = await saldo(s.env.APP_DB, LOJA_A.id);
  assert.equal(real.utilizado_micros, 500_000 + 2_000_000 + 100_000 + 0);
  assert.equal(real.reservado_micros, 0);
  assert.equal(real.disponivel_micros, 10 * M - 2_600_000);
});

test('os audits de crédito: alvo = lease_seq, só as chaves previstas, nunca duplicados', async () => {
  const s = await montar();
  await s.creditar(LOJA_A.id, 10 * M);
  await s.pedir();
  await s.pedir();
  await s.reportar(reporte(1, 100_000));
  await s.reportar(reporte(1, 100_000));
  s.avancar(DEPOIS_DA_GRACA);
  await s.pedir(); // lease 2 (a 1 já estava liquidada)
  s.avancar(2 * DEPOIS_DA_GRACA);
  await s.reportar(reporte(2, 10)); // 2 perdida: 409 tardio
  await s.reportar(reporte(2, 10));

  const chaves = {
    'credito.lease_emitida': ['expira_em', 'montante_micros'],
    'credito.lease_liquidada': ['custo_comercial_micros'],
    'credito.lease_perdida': ['montante_micros'],
    'credito.reporte_tardio': ['custo_comercial_micros'],
  };
  const registos = s.audits();
  const porAcao = {};
  for (const r of registos) {
    assert.ok(Object.hasOwn(chaves, r.acao), r.acao);
    assert.equal(r.store_id, LOJA_A.id);
    assert.match(r.alvo, /^\d+$/);
    assert.deepEqual(Object.keys(JSON.parse(r.depois)).sort(), chaves[r.acao], r.acao);
    assert.equal(r.antes, null);
    porAcao[`${r.acao}:${r.alvo}`] = (porAcao[`${r.acao}:${r.alvo}`] ?? 0) + 1;
  }
  for (const [chave, n] of Object.entries(porAcao)) assert.equal(n, 1, chave);
  assert.deepEqual(Object.keys(porAcao).sort(), [
    'credito.lease_emitida:1', 'credito.lease_emitida:2', 'credito.lease_liquidada:1',
    'credito.lease_perdida:2', 'credito.reporte_tardio:2',
  ]);
});

test('sem audit para 204 nem para erros (exceto o reporte tardio)', async () => {
  const s = await montar();
  await s.pedir(); // 204: sem crédito
  await s.reportar(reporte(1, 100)); // 404
  await s.reportar(reporte(1, 100, { store_id: 'x' })); // 400
  await s.pedir({ query: '?a=1' }); // 400
  await s.pedir({ bearer: 'invalido' }); // 401
  await s.pedir({ bearer: s.tokenHost }); // 403
  assert.equal(s.audits().length, 0);
  assert.equal(s.linhas('SELECT * FROM audit_log').length, 0);
  assert.equal(s.ledger().length, 0);
});

test('nada sensível nas respostas, nos erros nem no audit', async () => {
  const s = await montar();
  await s.creditar(LOJA_A.id, 10 * M);
  await s.creditar(LOJA_B.id, 10 * M);
  await s.pedir();
  await s.pedir({ bearer: s.tokenB });
  await s.reportar(reporte(1, 100_000));
  await s.reportar(reporte(1, 100_000));
  await s.reportar(reporte(1, 5_000_000)); // divergente
  await s.reportar(reporte(7, 1)); // 404
  await s.reportar(reporte(1, 1, { store_id: LOJA_B.id })); // 400
  await s.pedir({ query: '?store_id=loja-b' }); // 400
  await s.pedir({ bearer: s.tokenHost }); // 403
  await s.pedir({ bearer: 'invalido' }); // 401
  s.avancar(DEPOIS_DA_GRACA);
  await s.pedir(); // lease 2
  await s.reportar(reporte(2, 1));
  s.avancar(2 * DEPOIS_DA_GRACA);
  await s.pedir(); // lease 3
  s.avancar(4 * DEPOIS_DA_GRACA);
  erro(await s.reportar(reporte(3, 1)), 409, MENSAGEM_LEASE_PERDIDA); // reporte tardio

  const segredos = [
    s.tokenA, s.tokenB, s.tokenRevogado, s.tokenHost, s.tokenIdDe(LOJA_A.id), s.tokenIdDe(LOJA_B.id),
  ];
  for (const texto of s.vistos) {
    for (const segredo of segredos) assert.ok(!texto.includes(segredo), 'segredo numa resposta');
    assert.ok(!texto.includes('loja-'), `id de loja numa resposta: ${texto}`);
    assert.ok(!texto.includes('Bearer'), texto);
  }
  // Os erros têm sempre a forma { ok, erro }.
  for (const texto of s.vistos.filter((t) => t.includes('"ok":false'))) {
    assert.deepEqual(Object.keys(JSON.parse(texto)).sort(), ['erro', 'ok']);
  }
  // O audit tem o id do token do agente como ator, mas nunca o token nem a hash.
  const tudo = JSON.stringify(s.linhas('SELECT * FROM audit_log'));
  for (const segredo of [s.tokenA, s.tokenB, s.tokenHost]) assert.ok(!tudo.includes(segredo));
  assert.ok(!/token_hash/.test(tudo));
});

test('o GET completa um SETTLE sem RELEASE de uma lease que o runtime nunca voltou a reportar', async () => {
  const { s, lease } = await comLease(10 * M);
  await lancar(s.env.APP_DB, {
    storeId: LOJA_A.id, tipo: 'SETTLE', montanteMicros: 100_000, leaseSeq: lease.lease_seq,
    custoFornecedorMicros: 100_000, moedaFornecedor: 'USD', custoComercialMicros: 100_000,
    tarifaId: 'beta-1-para-1', ator: 'cp', agora: AGORA,
  });
  assert.equal((await saldo(s.env.APP_DB, LOJA_A.id)).reservado_micros, lease.montante_micros - 100_000);
  const nova = await s.pedir();
  // O RELEASE em falta completou-se sem reenvio: do que estava reservado só resta
  // a lease nova que o mesmo GET emitiu.
  assert.equal(s.doTipo('RELEASE').filter((r) => r.lease_seq === lease.lease_seq).length, 1);
  assert.equal(nova.corpo.lease_seq, lease.lease_seq + 1);
  assert.equal((await saldo(s.env.APP_DB, LOJA_A.id)).reservado_micros, nova.corpo.montante_micros);
});
