// MRA-06 — a entrega da credencial Shopify ao runtime (GET /v1/credenciais;
// src/credenciais.js), ponta a ponta pelo Worker (hostname de agente) e, nos
// testes de corrida, chamando entregarCredenciais diretamente com a espera
// injetada. Sobre a D1 em memória e SEM rede: o `fetch` global é substituído por
// um que conta e lança, o console é espiado (zero chamadas) e a Shopify é uma
// REDE FALSA injetada (`s.rede`, a costura buscarShopify do Worker).
//
// A D1 em memória tem uma só ligação e não é reentrante para batches: nas
// corridas, a rede falsa só responde depois de os perdedores estarem à espera
// (um portão), e o único batch em voo é o do vencedor.

import assert from 'node:assert/strict';
import test, { after, before, mock } from 'node:test';

import {
  ESPERA_MAX_MS, INTERVALO_RELEITURA_MS, LEASE_REFRESH_MS, MARGEM_BATCH_MS, MARGEM_REFRESH_MS,
  MARGEM_USO_MS, MENSAGEM_INDISPONIVEL, entregarCredenciais,
} from '../src/credenciais.js';
import { TIMEOUT_TROCA_MS } from '../src/shopify-token.js';
import {
  ErroCifra, guardarCredencial, keksDeSegredo, lerCredencial, revogarCredencial,
} from '../src/cifra.js';
import { ErroHttp } from '../src/http.js';
import { responderPlanoAgente } from '../src/agente-api.js';
import { criarWorker } from '../src/worker.js';
import { d1Memoria } from './d1-memoria.js';
import {
  AGORA, CONFIG_SHOPIFY_TESTE, criarAgentToken, criarHost, criarLoja, keystoreTeste,
} from './helpers.js';

const LOJA_A = { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' };
const LOJA_B = { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' };
const SHOP_X = 'loja-x.myshopify.com';
const SHOP_Y = 'loja-y.myshopify.com';
const URL_CREDENCIAIS = 'https://agente.exemplo/v1/credenciais';
const URL_REFRESH = `https://${SHOP_X}/admin/oauth/access_token`;
const MSG_GENERICA = 'Não foi possível concluir o pedido.';

// Os segredos que NUNCA podem sair da resposta 200 (os que não são o access
// token entregue), do audit, do metadata, de erros nem do console.
const ACCESS_ANTIGO = 'shpat_acesso_antigo_loja_a_0123456789';
const REFRESH_ANTIGO = 'shprt_refresh_antigo_loja_a_9876543210';
const ACCESS_NOVO = 'shpat_acesso_NOVO_renovado_abcdef';
const REFRESH_NOVO = 'shprt_refresh_NOVO_rodado_fedcba';
const ACCESS_B = 'shpat_acesso_loja_b_1122334455';
const REFRESH_B = 'shprt_refresh_loja_b_5544332211';
const ACCESS_REINSTALADO = 'shpat_acesso_REINSTALADO_a1b2c3';
const REFRESH_REINSTALADO = 'shprt_refresh_REINSTALADO_c3b2a1';

const MIN = 60 * 1000;
const HORA = 60 * MIN;
const emIso = (ms, base = AGORA) => new Date(base.getTime() + ms).toISOString();
const tick = (ms) => new Promise((resolver) => { setTimeout(resolver, ms); });

// Sem rede e sem logs: o fetch global e o console são espiados durante a suite.
let chamadasDeFetchGlobal = 0;
let fetchOriginal;
const espias = [];
before(() => {
  fetchOriginal = globalThis.fetch;
  globalThis.fetch = () => {
    chamadasDeFetchGlobal += 1;
    throw new Error('fetch global proibido nas credenciais');
  };
  for (const metodo of ['log', 'info', 'warn', 'error', 'debug']) {
    espias.push(mock.method(console, metodo, () => {}));
  }
});
after(() => {
  globalThis.fetch = fetchOriginal;
  mock.restoreAll();
});

// ── respostas da Shopify ─────────────────────────────────────────────────

const resposta = (corpo, init) => new Response(
  typeof corpo === 'string' ? corpo : JSON.stringify(corpo), init,
);
const refreshOk = (extra = {}) => resposta({
  access_token: ACCESS_NOVO, scope: 'read_orders', expires_in: 3600, refresh_token: REFRESH_NOVO,
  ...extra,
});
const recusado401 = () => resposta({ error: 'invalid_client' }, { status: 401 });
const recusado400 = () => resposta({ error: 'invalid_grant' }, { status: 400 });

// ── montagem ─────────────────────────────────────────────────────────────

async function montar() {
  const relogio = { agora: AGORA };
  // A rede falsa do refresh: regista cada chamada, corre o gancho opcional
  // DURANTE ela (uma desinstalação ou reinstalação concorrente) e responde como
  // `responder` mandar (uma Response, ou lançando).
  const rede = { chamadas: [], responder: () => refreshOk(), durante: null };
  const buscarShopify = async (url, init) => {
    rede.chamadas.push({ url, init });
    if (rede.durante) await rede.durante();
    return rede.responder(url, init);
  };
  const worker = criarWorker({ relogio: () => relogio.agora, buscarShopify });
  const mapaKek = keystoreTeste([1]);
  const env = {
    APP_DB: d1Memoria(),
    AGENTE_HOSTNAME: 'agente.exemplo',
    CREDENTIALS_KEKS: JSON.stringify(mapaKek),
    ...CONFIG_SHOPIFY_TESTE,
  };
  const keystore = keksDeSegredo(JSON.stringify(mapaKek));
  await criarLoja(env.APP_DB, LOJA_A);
  await criarLoja(env.APP_DB, LOJA_B);
  const tokenA = await criarAgentToken(env.APP_DB, { storeId: LOJA_A.id });
  const tokenB = await criarAgentToken(env.APP_DB, { storeId: LOJA_B.id });
  const tokenRevogado = await criarAgentToken(env.APP_DB, { storeId: LOJA_A.id, revogado: true });
  const tokenHost = await criarHost(env.APP_DB, { id: 'host-1', pool: 'beta' });
  const tokenIdDe = (storeId) => env.APP_DB.sqlite.prepare(
    'SELECT id FROM agent_tokens WHERE store_id = ? AND revogado_em IS NULL',
  ).get(storeId).id;

  // O que o callback (MRA-04) deixa: a integração (por omissão `ligado`) e a
  // credencial cifrada. Sem `expiraEm` o token não expira (sem expires_at nem
  // refresh_token). Chamado outra vez é uma RE-INSTALAÇÃO: a integração é
  // substituída (upsert) e a credencial também (credential_revision + 1, mesmo
  // id); com `apagarAntes` é um DELETE + INSERT (id novo, revisão 1).
  async function ligar(storeId, shop, {
    access = ACCESS_ANTIGO, refresh = REFRESH_ANTIGO, expiraEm, estado = 'ligado',
    apagarAntes = false, semCredencial = false, valor,
  } = {}) {
    const metadata = estado === 'desligado'
      ? { shop_desligada: shop, desligada_em: AGORA.toISOString() }
      : { shop, scopes: ['read_orders'], ligada_em: AGORA.toISOString() };
    await env.APP_DB.prepare(
      `INSERT INTO integrations (store_id, provider, estado, metadata, atualizado_em)
       VALUES (?, 'shopify', ?, ?, ?)
       ON CONFLICT(store_id, provider) DO UPDATE SET
         estado = excluded.estado, metadata = excluded.metadata,
         atualizado_em = excluded.atualizado_em`,
    ).bind(storeId, estado, JSON.stringify(metadata), AGORA.toISOString()).run();
    if (apagarAntes) await revogarCredencial(env.APP_DB, storeId, 'shopify');
    if (semCredencial) return;
    await guardarCredencial(env.APP_DB, keystore, {
      storeId,
      provider: 'shopify',
      valor: valor ?? JSON.stringify({
        access_token: access, scope: 'read_orders', shop,
        ...(expiraEm ? { expires_at: expiraEm, refresh_token: refresh } : {}),
      }),
      agora: AGORA,
    });
  }

  // GET /v1/credenciais (ou outro método/caminho) pelo Worker. `bearer`
  // explicitamente `undefined` omite o Authorization.
  async function pedir(opcoes = {}) {
    const {
      metodo = 'GET', caminho = '/v1/credenciais', ambiente = env,
    } = opcoes;
    const bearer = Object.hasOwn(opcoes, 'bearer') ? opcoes.bearer : tokenA;
    const headers = new Headers();
    if (bearer) headers.set('Authorization', `Bearer ${bearer}`);
    const r = await worker.fetch(
      new Request(`https://agente.exemplo${caminho}`, { method: metodo, headers }), ambiente,
    );
    const texto = await r.text();
    let corpo = null;
    try { corpo = JSON.parse(texto); } catch { /* sem JSON */ }
    return { resposta: r, estado: r.status, texto, corpo };
  }

  // A entrega chamada diretamente, com a espera injetada (as corridas). O
  // relógio é uma função (por omissão o controlável `relogio.agora`); `ambiente`
  // troca o env (por exemplo com um gancho na D1).
  const chamar = ({
    storeId = LOJA_A.id, relogio: fonte = () => relogio.agora, esperar, ambiente = env,
  } = {}) =>
    entregarCredenciais(ambiente, {
      storeId, tokenId: tokenIdDe(storeId), relogio: fonte, buscar: buscarShopify, esperar,
    });

  // Um portão para as corridas: a rede só responde quando N-1 pedidos já estão
  // à espera do lease (ou ao fim de 300 ms). Devolve o `esperar` de cada pedido.
  function portao(n) {
    let perdedores = 0;
    let abrir;
    const aberto = new Promise((resolver) => { abrir = resolver; });
    rede.durante = () => Promise.race([aberto, tick(300)]);
    return {
      perdedores: () => perdedores,
      esperarDeUmPedido() {
        let contou = false;
        return async () => {
          if (!contou) {
            contou = true;
            perdedores += 1;
            if (perdedores >= n - 1) abrir();
          }
          await tick(20);
        };
      },
    };
  }

  const segredos = [
    ACCESS_ANTIGO, REFRESH_ANTIGO, ACCESS_NOVO, REFRESH_NOVO, ACCESS_B, REFRESH_B,
    ACCESS_REINSTALADO, REFRESH_REINSTALADO, CONFIG_SHOPIFY_TESTE.SHOPIFY_CLIENT_SECRET,
    CONFIG_SHOPIFY_TESTE.SHOPIFY_OAUTH_STATE_SECRET, ...Object.values(mapaKek),
  ];
  return {
    env, keystore, mapaKek, relogio, worker, rede, ligar, pedir, chamar, portao, tokenA, tokenB,
    tokenRevogado, tokenHost, tokenIdDe, segredos,
  };
}

// ── leitura da D1 ────────────────────────────────────────────────────────

const linhas = (env, sql, ...args) =>
  env.APP_DB.sqlite.prepare(sql).all(...args).map((linha) => ({ ...linha }));
const auditoria = (env) => linhas(env, 'SELECT * FROM audit_log ORDER BY em, rowid');
const auditDe = (env, acao) => auditoria(env).filter((l) => l.acao === acao);
const integracaoDe = (env, storeId) => {
  const linha = linhas(
    env, "SELECT * FROM integrations WHERE store_id = ? AND provider = 'shopify'", storeId,
  )[0];
  return linha ? { ...linha, metadata: JSON.parse(linha.metadata) } : null;
};
const linhaCredencial = (env, storeId) => linhas(
  env, "SELECT * FROM store_credentials WHERE store_id = ? AND provider = 'shopify'", storeId,
)[0] ?? null;
const decifrada = async (s, storeId) => {
  const valor = await lerCredencial(s.env.APP_DB, s.keystore, storeId, 'shopify');
  return valor === null ? null : JSON.parse(valor);
};

// ── asserções comuns ─────────────────────────────────────────────────────

// 200 JSON de credenciais: nunca em cache, sem cookies.
function resposta200(r, corpo) {
  assert.equal(r.estado, 200, r.texto);
  assert.deepEqual(r.corpo, corpo);
  assert.equal(r.resposta.headers.get('Cache-Control'), 'no-store');
  assert.equal(r.resposta.headers.get('Pragma'), 'no-cache');
  assert.equal(r.resposta.headers.get('Set-Cookie'), null);
  assert.match(r.resposta.headers.get('Content-Type'), /^application\/json/);
}

function erroGenerico(r) {
  assert.equal(r.estado, 500, r.texto);
  assert.deepEqual(r.corpo, { ok: false, erro: MSG_GENERICA });
  assert.equal(r.resposta.headers.get('Cache-Control'), 'no-store');
}

function indisponivel(r) {
  assert.equal(r.estado, 503, r.texto);
  assert.deepEqual(r.corpo, { ok: false, erro: MENSAGEM_INDISPONIVEL });
  assert.equal(r.resposta.headers.get('Cache-Control'), 'no-store');
}

const eIndisponivel = (erro) => {
  assert.ok(erro instanceof ErroHttp);
  assert.equal(erro.estado, 503);
  assert.equal(erro.message, MENSAGEM_INDISPONIVEL);
  return true;
};

// Nenhum segredo na base (audit e metadata) nem em nada do que se mostra.
function semSegredos(s, ...visiveis) {
  const tudo = JSON.stringify([
    auditoria(s.env), linhas(s.env, 'SELECT * FROM integrations'), ...visiveis,
  ]);
  for (const segredo of s.segredos) {
    assert.ok(!tudo.includes(segredo), `segredo visível: ${segredo.slice(0, 12)}…`);
  }
}

// Uma credencial expirável há muito (precisa de refresh).
const expirada = () => ({ expiraEm: emIso(-HORA) });

// ── a entrega sem refresh ────────────────────────────────────────────────

test('token não expirável: entrega com expires_at null, sem rede, e audita só nomes', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X);
  const antes = linhaCredencial(s.env, LOJA_A.id);

  const r = await s.pedir();
  resposta200(r, { shopify: { access_token: ACCESS_ANTIGO, expires_at: null } });
  assert.equal(s.rede.chamadas.length, 0);
  assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), antes, 'a credencial não foi tocada');

  const entregas = auditDe(s.env, 'shopify.credencial_entregue');
  assert.equal(entregas.length, 1);
  assert.equal(auditoria(s.env).length, 1);
  assert.equal(entregas[0].store_id, LOJA_A.id);
  assert.equal(entregas[0].ator, `agente:${s.tokenIdDe(LOJA_A.id)}`);
  assert.equal(entregas[0].alvo, SHOP_X);
  assert.deepEqual(JSON.parse(entregas[0].depois), { credenciais: ['shopify'], revisao: 1 });
  assert.equal(entregas[0].antes, null);
  // O valor entregue nunca está no audit nem no metadata; o token do agente também não.
  assert.ok(!JSON.stringify(auditoria(s.env)).includes(s.tokenA));
  semSegredos(s);
});

test('token expirável ainda válido (fora da margem): entrega sem rede nem escrita na credencial', async () => {
  const s = await montar();
  const expiraEm = emIso(MARGEM_REFRESH_MS + 1000);
  await s.ligar(LOJA_A.id, SHOP_X, { expiraEm });
  const antes = linhaCredencial(s.env, LOJA_A.id);

  resposta200(await s.pedir(), { shopify: { access_token: ACCESS_ANTIGO, expires_at: expiraEm } });
  resposta200(await s.pedir(), { shopify: { access_token: ACCESS_ANTIGO, expires_at: expiraEm } });
  assert.equal(s.rede.chamadas.length, 0);
  assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), antes);
  assert.equal(auditDe(s.env, 'shopify.credencial_entregue').length, 2);
  assert.equal(auditDe(s.env, 'shopify.credencial_renovada').length, 0);
  // A resposta nunca leva o refresh_token.
  assert.ok(!JSON.stringify((await s.pedir()).corpo).includes(REFRESH_ANTIGO));
});

test('a margem é de 5 minutos: exatamente na margem renova, um segundo para lá não', async () => {
  assert.equal(MARGEM_REFRESH_MS, 5 * 60 * 1000);
  const naMargem = await montar();
  await naMargem.ligar(LOJA_A.id, SHOP_X, { expiraEm: emIso(MARGEM_REFRESH_MS) });
  resposta200(await naMargem.pedir(), {
    shopify: { access_token: ACCESS_NOVO, expires_at: emIso(HORA) },
  });
  assert.equal(naMargem.rede.chamadas.length, 1);

  const alem = await montar();
  await alem.ligar(LOJA_A.id, SHOP_X, { expiraEm: emIso(MARGEM_REFRESH_MS + 1) });
  resposta200(await alem.pedir(), {
    shopify: { access_token: ACCESS_ANTIGO, expires_at: emIso(MARGEM_REFRESH_MS + 1) },
  });
  assert.equal(alem.rede.chamadas.length, 0);
});

// ── o refresh ────────────────────────────────────────────────────────────

for (const [nome, expiraEm] of [
  ['expirado há uma hora', emIso(-HORA)],
  ['expirado neste instante', emIso(0)],
  ['dentro da margem (4 minutos)', emIso(4 * MIN)],
]) {
  test(`token ${nome}: um refresh, credencial nova cifrada (revisão +1) e entrega do novo`, async () => {
    const s = await montar();
    await s.ligar(LOJA_A.id, SHOP_X, { expiraEm });
    const antes = linhaCredencial(s.env, LOJA_A.id);
    assert.equal(antes.credential_revision, 1);

    const r = await s.pedir();
    resposta200(r, { shopify: { access_token: ACCESS_NOVO, expires_at: emIso(HORA) } });
    // O refresh token nunca sai do Worker: nem o antigo nem o novo.
    assert.ok(!r.texto.includes(REFRESH_NOVO) && !r.texto.includes(REFRESH_ANTIGO));
    assert.deepEqual(Object.keys(r.corpo.shopify).sort(), ['access_token', 'expires_at']);

    // UMA só chamada, ao URL exato da shop canónica, com o corpo certo.
    assert.equal(s.rede.chamadas.length, 1);
    const [{ url, init }] = s.rede.chamadas;
    assert.equal(url, URL_REFRESH);
    assert.ok(!url.includes('?') && !url.includes(REFRESH_ANTIGO));
    assert.equal(init.method, 'POST');
    assert.equal(init.redirect, 'manual');
    assert.ok(init.signal instanceof AbortSignal);
    assert.equal(init.headers['Content-Type'], 'application/x-www-form-urlencoded');
    assert.ok(init.body instanceof URLSearchParams);
    assert.deepEqual([...init.body.entries()], [
      ['client_id', CONFIG_SHOPIFY_TESTE.SHOPIFY_CLIENT_ID],
      ['client_secret', CONFIG_SHOPIFY_TESTE.SHOPIFY_CLIENT_SECRET],
      ['grant_type', 'refresh_token'],
      ['refresh_token', REFRESH_ANTIGO],
    ]);

    // A credencial nova substitui a antiga: mesmo id, revisão 2, outro ciphertext.
    const depois = linhaCredencial(s.env, LOJA_A.id);
    assert.equal(depois.id, antes.id);
    assert.equal(depois.credential_revision, 2);
    assert.notEqual(depois.ciphertext, antes.ciphertext);
    assert.deepEqual(await decifrada(s, LOJA_A.id), {
      access_token: ACCESS_NOVO,
      scope: 'read_orders',
      expires_at: emIso(HORA),
      refresh_token: REFRESH_NOVO,
      shop: SHOP_X,
    });
    // O lease acabou com o refresh; a integração continua ligada.
    const integracao = integracaoDe(s.env, LOJA_A.id);
    assert.equal(integracao.estado, 'ligado');
    assert.equal(integracao.metadata.shop, SHOP_X);
    assert.ok(!Object.hasOwn(integracao.metadata, 'refresh_em_curso'));

    // Os audits: a renovação e a entrega (da revisão nova), só com nomes.
    const renovada = auditDe(s.env, 'shopify.credencial_renovada');
    const entregue = auditDe(s.env, 'shopify.credencial_entregue');
    assert.equal(renovada.length, 1);
    assert.equal(entregue.length, 1);
    assert.equal(renovada[0].ator, `agente:${s.tokenIdDe(LOJA_A.id)}`);
    assert.equal(renovada[0].alvo, SHOP_X);
    assert.deepEqual(JSON.parse(renovada[0].depois), { revisao: 2 });
    assert.deepEqual(JSON.parse(entregue[0].depois), { credenciais: ['shopify'], revisao: 2 });
    semSegredos(s);

    // A passagem seguinte já encontra o token novo: nem rede, nem novo refresh.
    resposta200(await s.pedir(), { shopify: { access_token: ACCESS_NOVO, expires_at: emIso(HORA) } });
    assert.equal(s.rede.chamadas.length, 1);
    assert.equal(linhaCredencial(s.env, LOJA_A.id).credential_revision, 2);
    assert.equal(auditDe(s.env, 'shopify.credencial_entregue').length, 2);
  });
}

test('um token renovado com validade curta (dentro da margem) entrega-se, sem segundo refresh', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  s.rede.responder = () => refreshOk({ expires_in: 120 });
  resposta200(await s.pedir(), { shopify: { access_token: ACCESS_NOVO, expires_at: emIso(120_000) } });
  assert.equal(s.rede.chamadas.length, 1);
  assert.equal(linhaCredencial(s.env, LOJA_A.id).credential_revision, 2);
});

// ── isolamento, autenticação e forma do pedido ───────────────────────────

test('isolamento A/B: cada token só recebe a credencial da sua loja', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, { access: ACCESS_ANTIGO });
  await s.ligar(LOJA_B.id, SHOP_Y, { access: ACCESS_B, refresh: REFRESH_B, expiraEm: emIso(2 * HORA) });

  resposta200(await s.pedir({ bearer: s.tokenA }), {
    shopify: { access_token: ACCESS_ANTIGO, expires_at: null },
  });
  resposta200(await s.pedir({ bearer: s.tokenB }), {
    shopify: { access_token: ACCESS_B, expires_at: emIso(2 * HORA) },
  });
  assert.deepEqual(
    auditDe(s.env, 'shopify.credencial_entregue').map((l) => [l.store_id, l.alvo]).sort(),
    [[LOJA_A.id, SHOP_X], [LOJA_B.id, SHOP_Y]],
  );
  // O token de uma loja sem Shopify ligada recebe `{}`: nunca a de outra.
  await criarLoja(s.env.APP_DB, { id: 'loja-c', slug: 'loja-c', nome: 'Loja C' });
  const tokenC = await criarAgentToken(s.env.APP_DB, { storeId: 'loja-c' });
  resposta200(await s.pedir({ bearer: tokenC }), {});
});

test('uma credencial da A copiada para a B não decifra: 500 genérico, sem valores', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, { access: ACCESS_ANTIGO });
  await s.ligar(LOJA_B.id, SHOP_Y, { access: ACCESS_B });
  const deA = linhaCredencial(s.env, LOJA_A.id);
  s.env.APP_DB.sqlite.prepare(
    `UPDATE store_credentials SET ciphertext = ?, iv = ?, wrapped_dek = ?, wrapped_dek_iv = ?,
       kek_version = ? WHERE store_id = ? AND provider = 'shopify'`,
  ).run(deA.ciphertext, deA.iv, deA.wrapped_dek, deA.wrapped_dek_iv, deA.kek_version, LOJA_B.id);

  // O aad é o store_id: com o da B a credencial da A não se decifra.
  await assert.rejects(
    lerCredencial(s.env.APP_DB, s.keystore, LOJA_B.id, 'shopify'), ErroCifra,
  );
  const r = await s.pedir({ bearer: s.tokenB });
  erroGenerico(r);
  assert.ok(!r.texto.includes(ACCESS_ANTIGO) && !r.texto.includes(ACCESS_B));
  assert.equal(auditDe(s.env, 'shopify.credencial_entregue').length, 0);
  assert.equal(s.rede.chamadas.length, 0);
  // A da A continua a servir a A.
  resposta200(await s.pedir({ bearer: s.tokenA }), {
    shopify: { access_token: ACCESS_ANTIGO, expires_at: null },
  });
  semSegredos(s, r.texto);
});

test('token revogado, desconhecido, em falta ou de host: recusado como nas outras rotas', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X);
  for (const bearer of [s.tokenRevogado, 'inventado', undefined]) {
    const r = await s.pedir({ bearer });
    assert.equal(r.estado, 401, r.texto);
    assert.equal(r.resposta.headers.get('Cache-Control'), 'no-store');
    assert.ok(!r.texto.includes(ACCESS_ANTIGO));
  }
  const host = await s.pedir({ bearer: s.tokenHost });
  assert.equal(host.estado, 403, host.texto);
  assert.equal(auditoria(s.env).length, 0);
  assert.equal(s.rede.chamadas.length, 0);
});

test('só GET: qualquer outro método é 405, sem efeitos', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X);
  for (const metodo of ['POST', 'PUT', 'PATCH', 'DELETE']) {
    const r = await s.pedir({ metodo });
    assert.equal(r.estado, 405, metodo);
  }
  assert.equal(auditoria(s.env).length, 0);
});

test('a loja nunca vem do pedido: query com store_id é 400 e não toca em nada', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, { access: ACCESS_ANTIGO });
  await s.ligar(LOJA_B.id, SHOP_Y, { access: ACCESS_B });
  for (const query of ['?store_id=loja-b', '?loja=loja-b', '?x=1', '?store_id=loja-a']) {
    const r = await s.pedir({ caminho: `/v1/credenciais${query}`, bearer: s.tokenA });
    assert.equal(r.estado, 400, query);
    assert.equal(r.resposta.headers.get('Cache-Control'), 'no-store');
    assert.ok(!r.texto.includes(ACCESS_ANTIGO) && !r.texto.includes(ACCESS_B), query);
  }
  assert.equal(auditoria(s.env).length, 0);
  assert.equal(s.rede.chamadas.length, 0);
});

test('um GET com corpo é 400 e não toca em nada', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X);
  // A Request do Node não admite corpo num GET: um pedido mínimo com o mesmo contrato.
  const pedido = {
    url: URL_CREDENCIAIS,
    method: 'GET',
    headers: new Headers({ Authorization: `Bearer ${s.tokenA}` }),
    body: new Response(JSON.stringify({ store_id: LOJA_B.id })).body,
  };
  await assert.rejects(
    responderPlanoAgente(pedido, s.env, AGORA, async () => { throw new Error('sem rede'); }),
    (erro) => erro instanceof ErroHttp && erro.estado === 400,
  );
  assert.equal(auditoria(s.env).length, 0);
});

// ── sem nada a entregar: {} ──────────────────────────────────────────────

test('sem integração, desligada, reconnect_required ou sem credencial: {} sem rede nem audit', async () => {
  const casos = [
    ['sem integração', async () => {}],
    ['sem integração mas com credencial órfã', async (s) => {
      await guardarCredencial(s.env.APP_DB, s.keystore, {
        storeId: LOJA_A.id, provider: 'shopify', agora: AGORA,
        valor: JSON.stringify({ access_token: ACCESS_ANTIGO, scope: 'read_orders', shop: SHOP_X }),
      });
    }],
    ['desligada, sem credencial', (s) => s.ligar(LOJA_A.id, SHOP_X, { estado: 'desligado', semCredencial: true })],
    ['desligada, com credencial', (s) => s.ligar(LOJA_A.id, SHOP_X, { estado: 'desligado' })],
    ['reconnect_required, com credencial', (s) => s.ligar(LOJA_A.id, SHOP_X, {
      estado: 'reconnect_required', ...expirada(),
    })],
    ['ligado, sem credencial', (s) => s.ligar(LOJA_A.id, SHOP_X, { semCredencial: true })],
  ];
  for (const [nome, preparar] of casos) {
    const s = await montar();
    await preparar(s);
    const antes = linhaCredencial(s.env, LOJA_A.id);
    const r = await s.pedir();
    resposta200(r, {});
    assert.ok(!r.texto.includes(ACCESS_ANTIGO), nome);
    assert.equal(s.rede.chamadas.length, 0, nome);
    assert.equal(auditoria(s.env).length, 0, nome);
    assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), antes, nome);
  }
});

test('a Microsoft nunca aparece: uma credencial microsoft não é entregue', async () => {
  const s = await montar();
  await guardarCredencial(s.env.APP_DB, s.keystore, {
    storeId: LOJA_A.id, provider: 'microsoft', valor: 'ms_token_secreto_da_loja_a', agora: AGORA,
  });
  const r = await s.pedir();
  resposta200(r, {});
  assert.ok(!r.texto.includes('ms_token'));
  await s.ligar(LOJA_A.id, SHOP_X);
  const com = await s.pedir();
  assert.deepEqual(Object.keys(com.corpo), ['shopify']);
  assert.ok(!com.texto.includes('ms_token'));
});

// ── configuração e credencial ilegível: fail-closed ──────────────────────

test('KEK em falta, inválida ou errada: 500 genérico sem valores e sem rede', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  const outraKek = JSON.stringify(keystoreTeste([1]));
  const casos = [
    undefined, '', 'isto-nao-e-json', 'null', '{}', '{"1":"curto"}', '{"x":"AAAA"}', outraKek,
  ];
  for (const CREDENTIALS_KEKS of casos) {
    const r = await s.pedir({ ambiente: { ...s.env, CREDENTIALS_KEKS } });
    erroGenerico(r);
    for (const kek of [s.env.CREDENTIALS_KEKS, outraKek, ...Object.values(s.mapaKek)]) {
      assert.ok(!r.texto.includes(kek));
    }
    assert.ok(!r.texto.includes(ACCESS_ANTIGO) && !r.texto.includes(REFRESH_ANTIGO));
  }
  assert.equal(s.rede.chamadas.length, 0);
  assert.equal(auditoria(s.env).length, 0);
  assert.equal(linhaCredencial(s.env, LOJA_A.id).credential_revision, 1);
  // Sem KEK nem uma loja sem Shopify obtém `{}`: a configuração falha primeiro.
  erroGenerico(await s.pedir({ bearer: s.tokenB, ambiente: { ...s.env, CREDENTIALS_KEKS: undefined } }));
});

test('SHOPIFY_CLIENT_SECRET em falta com um refresh por fazer: 500 genérico, sem rede nem efeitos', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  const antes = linhaCredencial(s.env, LOJA_A.id);
  const r = await s.pedir({ ambiente: { ...s.env, SHOPIFY_CLIENT_SECRET: undefined } });
  erroGenerico(r);
  assert.equal(s.rede.chamadas.length, 0);
  assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), antes);
  assert.equal(auditoria(s.env).length, 0);
  assert.ok(!Object.hasOwn(integracaoDe(s.env, LOJA_A.id).metadata, 'refresh_em_curso'));
});

test('credencial ilegível ou malformada: 500 genérico, nada entregue, sem rede', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X);
  const base = { access_token: ACCESS_ANTIGO, scope: 'read_orders', shop: SHOP_X };
  const comValidade = { ...base, expires_at: emIso(2 * HORA), refresh_token: REFRESH_ANTIGO };
  const casos = [
    ['texto', 'isto não é json'],
    ['array', JSON.stringify([base])],
    ['null', 'null'],
    ['sem access_token', JSON.stringify({ ...base, access_token: undefined })],
    ['access_token vazio', JSON.stringify({ ...base, access_token: '' })],
    ['access_token não texto', JSON.stringify({ ...base, access_token: 42 })],
    ['scope em falta', JSON.stringify({ ...base, scope: undefined })],
    ['scope extra', JSON.stringify({ ...base, scope: 'read_orders,write_orders' })],
    ['scope errado', JSON.stringify({ ...base, scope: 'write_orders' })],
    ['shop de outra loja', JSON.stringify({ ...base, shop: SHOP_Y })],
    ['shop em falta', JSON.stringify({ ...base, shop: undefined })],
    ['expires_at não texto', JSON.stringify({ ...comValidade, expires_at: 1790000000 })],
    ['expires_at inválido', JSON.stringify({ ...comValidade, expires_at: 'amanhã' })],
    ['expires_at não canónico', JSON.stringify({ ...comValidade, expires_at: '2026-09-17' })],
    ['expires_at sem refresh_token', JSON.stringify({ ...comValidade, refresh_token: undefined })],
    ['expires_at com refresh_token vazio', JSON.stringify({ ...comValidade, refresh_token: '' })],
  ];
  for (const [nome, valor] of casos) {
    await guardarCredencial(s.env.APP_DB, s.keystore, {
      storeId: LOJA_A.id, provider: 'shopify', valor, agora: AGORA,
    });
    const r = await s.pedir();
    erroGenerico(r);
    assert.ok(!r.texto.includes(ACCESS_ANTIGO) && !r.texto.includes(REFRESH_ANTIGO), nome);
  }
  assert.equal(s.rede.chamadas.length, 0);
  assert.equal(auditoria(s.env).length, 0);
  semSegredos(s);
});

// ── concorrência: no máximo um refresh efetivo por revisão ───────────────

const N = 5;

test('N pedidos simultâneos com o token expirado: UM só refresh, todos recebem o novo', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  const antes = linhaCredencial(s.env, LOJA_A.id);
  const p = s.portao(N);

  const resultados = await Promise.all(Array.from({ length: N }, () =>
    s.chamar({ esperar: p.esperarDeUmPedido() })));

  const esperado = { shopify: { access_token: ACCESS_NOVO, expires_at: emIso(HORA) } };
  assert.deepEqual(resultados, Array.from({ length: N }, () => esperado));
  assert.equal(s.rede.chamadas.length, 1, 'uma só chamada de rede');
  assert.equal(p.perdedores(), N - 1, 'todos os outros perderam o lease e esperaram');

  const depois = linhaCredencial(s.env, LOJA_A.id);
  assert.equal(depois.id, antes.id);
  assert.equal(depois.credential_revision, 2, 'a revisão sobe exatamente 1');
  assert.equal((await decifrada(s, LOJA_A.id)).refresh_token, REFRESH_NOVO);
  assert.equal(auditDe(s.env, 'shopify.credencial_renovada').length, 1);
  assert.equal(auditDe(s.env, 'shopify.credencial_entregue').length, N);
  assert.equal(auditDe(s.env, 'shopify.credencial_indisponivel').length, 0);
  assert.ok(!Object.hasOwn(integracaoDe(s.env, LOJA_A.id).metadata, 'refresh_em_curso'));
  semSegredos(s);
});

test('N pedidos simultâneos, ponta a ponta pelo Worker: um refresh, 200 para todos', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  // A espera dos perdedores é a real (250 ms): a rede só responde ao fim de 150 ms.
  s.rede.durante = () => tick(150);

  const respostas = await Promise.all(Array.from({ length: N }, () => s.pedir()));

  for (const r of respostas) {
    resposta200(r, { shopify: { access_token: ACCESS_NOVO, expires_at: emIso(HORA) } });
    assert.ok(!r.texto.includes(REFRESH_NOVO) && !r.texto.includes(REFRESH_ANTIGO));
  }
  assert.equal(s.rede.chamadas.length, 1);
  assert.equal(linhaCredencial(s.env, LOJA_A.id).credential_revision, 2);
  assert.equal(auditDe(s.env, 'shopify.credencial_renovada').length, 1);
  assert.equal(auditDe(s.env, 'shopify.credencial_entregue').length, N);
});

test('N pedidos simultâneos com a Shopify a recusar: uma chamada, todos {}, um só audit', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  const antes = linhaCredencial(s.env, LOJA_A.id);
  s.rede.responder = recusado400;
  const p = s.portao(N);

  const resultados = await Promise.all(Array.from({ length: N }, () =>
    s.chamar({ esperar: p.esperarDeUmPedido() })));

  assert.deepEqual(resultados, Array.from({ length: N }, () => ({})));
  assert.equal(s.rede.chamadas.length, 1);
  assert.equal(p.perdedores(), N - 1);
  assert.equal(auditDe(s.env, 'shopify.credencial_indisponivel').length, 1);
  assert.equal(auditDe(s.env, 'shopify.credencial_entregue').length, 0);
  assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'reconnect_required');
  assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), antes, 'a credencial fica intacta');
  semSegredos(s);
});

test('um lease vivo de outro pedido bloqueia: espera até ao limite e responde 503, sem efeitos', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  const credencial = linhaCredencial(s.env, LOJA_A.id);
  const lease = (revisao, ate) => s.env.APP_DB.sqlite.prepare(
    `UPDATE integrations SET metadata = json_set(metadata, '$.refresh_em_curso',
       json_object('credencial', ?, 'revisao', ?, 'ate', ?)) WHERE store_id = ?`,
  ).run(credencial.id, revisao, ate, LOJA_A.id);
  lease(1, emIso(LEASE_REFRESH_MS));

  let esperas = 0;
  await assert.rejects(s.chamar({ esperar: async () => { esperas += 1; await tick(1); } }), eIndisponivel);
  assert.equal(esperas, ESPERA_MAX_MS / INTERVALO_RELEITURA_MS);
  assert.equal(s.rede.chamadas.length, 0);
  assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), credencial);
  assert.equal(auditoria(s.env).length, 0);
  assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'ligado');

  // O lease expirado (relógio para lá do `ate`) deixa de bloquear: novo vencedor.
  const depois = new Date(AGORA.getTime() + LEASE_REFRESH_MS + 1000);
  assert.deepEqual(await s.chamar({ relogio: () => depois, esperar: async () => { await tick(1); } }), {
    shopify: { access_token: ACCESS_NOVO, expires_at: emIso(HORA, depois) },
  });
  assert.equal(s.rede.chamadas.length, 1);
  assert.equal(linhaCredencial(s.env, LOJA_A.id).credential_revision, 2);
});

test('um lease de OUTRA revisão da credencial não bloqueia', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  const credencial = linhaCredencial(s.env, LOJA_A.id);
  s.env.APP_DB.sqlite.prepare(
    `UPDATE integrations SET metadata = json_set(metadata, '$.refresh_em_curso',
       json_object('credencial', ?, 'revisao', 0, 'ate', ?)) WHERE store_id = ?`,
  ).run(credencial.id, emIso(LEASE_REFRESH_MS), LOJA_A.id);
  resposta200(await s.pedir(), { shopify: { access_token: ACCESS_NOVO, expires_at: emIso(HORA) } });
  assert.equal(s.rede.chamadas.length, 1);
});

// ── desinstalação e reinstalação durante o refresh ───────────────────────

// A desinstalação (MRA-05): a credencial é apagada e a integração fica
// `desligado`, com o metadata substituído.
async function desinstalar(s) {
  await revogarCredencial(s.env.APP_DB, LOJA_A.id, 'shopify');
  s.env.APP_DB.sqlite.prepare(
    `UPDATE integrations SET estado = 'desligado',
       metadata = json_object('shop_desligada', ?, 'desligada_em', ?) WHERE store_id = ?`,
  ).run(SHOP_X, AGORA.toISOString(), LOJA_A.id);
}

test('desinstalação durante o refresh: {} e a credencial NÃO é ressuscitada', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  s.rede.durante = () => desinstalar(s);

  const r = await s.pedir();
  resposta200(r, {});
  assert.equal(s.rede.chamadas.length, 1);
  assert.equal(linhaCredencial(s.env, LOJA_A.id), null, 'sem credencial ressuscitada');
  const integracao = integracaoDe(s.env, LOJA_A.id);
  assert.equal(integracao.estado, 'desligado');
  assert.deepEqual(Object.keys(integracao.metadata).sort(), ['desligada_em', 'shop_desligada']);
  assert.equal(auditoria(s.env).length, 0, 'nem renovação nem entrega');
  semSegredos(s, r.texto);
});

test('revogação da credencial durante o refresh (integração ainda ligada): sem ressuscitar', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  s.rede.durante = () => revogarCredencial(s.env.APP_DB, LOJA_A.id, 'shopify');

  resposta200(await s.pedir(), {});
  assert.equal(linhaCredencial(s.env, LOJA_A.id), null);
  assert.equal(auditoria(s.env).length, 0);
});

test('integração desligada durante o refresh (credencial ainda lá): nada é pisado', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  const antes = linhaCredencial(s.env, LOJA_A.id);
  s.rede.durante = async () => {
    s.env.APP_DB.sqlite.prepare("UPDATE integrations SET estado = 'desligado' WHERE store_id = ?")
      .run(LOJA_A.id);
  };

  resposta200(await s.pedir(), {});
  assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), antes, 'a credencial não foi substituída');
  assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'desligado');
  assert.equal(auditoria(s.env).length, 0);
});

for (const [nome, apagarAntes, revisaoEsperada] of [
  ['por upsert (mesmo id, revisão +1)', false, 2],
  ['por DELETE + INSERT (id novo, revisão 1)', true, 1],
]) {
  test(`reinstalação durante o refresh ${nome}: entrega a reinstalada, sem pisar nem revisão extra`, async () => {
    const s = await montar();
    await s.ligar(LOJA_A.id, SHOP_X, expirada());
    const original = linhaCredencial(s.env, LOJA_A.id);
    const reinstalacao = { access: ACCESS_REINSTALADO, refresh: REFRESH_REINSTALADO, expiraEm: emIso(2 * HORA), apagarAntes };
    s.rede.durante = () => s.ligar(LOJA_A.id, SHOP_X, reinstalacao);

    const r = await s.pedir();
    resposta200(r, { shopify: { access_token: ACCESS_REINSTALADO, expires_at: emIso(2 * HORA) } });
    assert.equal(s.rede.chamadas.length, 1);

    const depois = linhaCredencial(s.env, LOJA_A.id);
    assert.equal(depois.credential_revision, revisaoEsperada, 'sem revisão a mais');
    assert.equal(depois.id === original.id, !apagarAntes);
    const guardada = await decifrada(s, LOJA_A.id);
    assert.equal(guardada.access_token, ACCESS_REINSTALADO);
    assert.equal(guardada.refresh_token, REFRESH_REINSTALADO);
    // O token renovado (agora morto) nunca chegou à base nem ao audit.
    assert.equal(auditDe(s.env, 'shopify.credencial_renovada').length, 0);
    assert.deepEqual(
      auditDe(s.env, 'shopify.credencial_entregue').map((l) => JSON.parse(l.depois)),
      [{ credenciais: ['shopify'], revisao: revisaoEsperada }],
    );
    assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'ligado');
    semSegredos(s);
  });
}

test('refresh recusado durante uma desinstalação: não marca nem audita', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  s.rede.responder = recusado401;
  s.rede.durante = () => desinstalar(s);

  resposta200(await s.pedir(), {});
  assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'desligado');
  assert.equal(linhaCredencial(s.env, LOJA_A.id), null);
  assert.equal(auditoria(s.env).length, 0);
});

test('refresh recusado com a integração desligada (credencial ainda lá): fica desligada', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  const antes = linhaCredencial(s.env, LOJA_A.id);
  s.rede.responder = recusado401;
  s.rede.durante = async () => {
    s.env.APP_DB.sqlite.prepare("UPDATE integrations SET estado = 'desligado' WHERE store_id = ?")
      .run(LOJA_A.id);
  };

  resposta200(await s.pedir(), {});
  assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'desligado');
  assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), antes);
  assert.equal(auditoria(s.env).length, 0);
});

// ── refresh recusado: a ligação perdeu-se ────────────────────────────────

for (const [nome, recusa] of [['401', recusado401], ['400 invalid_grant', recusado400]]) {
  test(`refresh recusado (${nome}): {} (200), credencial intacta, reconnect_required, um só audit`, async () => {
    const s = await montar();
    await s.ligar(LOJA_A.id, SHOP_X, expirada());
    const antes = linhaCredencial(s.env, LOJA_A.id);
    s.rede.responder = recusa;

    const r = await s.pedir();
    resposta200(r, {});
    assert.equal(s.rede.chamadas.length, 1);
    assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), antes, 'byte-idêntica, nunca apagada');
    const integracao = integracaoDe(s.env, LOJA_A.id);
    assert.equal(integracao.estado, 'reconnect_required');
    assert.equal(integracao.metadata.shop, SHOP_X);
    assert.ok(!Object.hasOwn(integracao.metadata, 'refresh_em_curso'));

    const indisponiveis = auditDe(s.env, 'shopify.credencial_indisponivel');
    assert.equal(indisponiveis.length, 1);
    assert.equal(indisponiveis[0].store_id, LOJA_A.id);
    assert.equal(indisponiveis[0].ator, `agente:${s.tokenIdDe(LOJA_A.id)}`);
    assert.equal(indisponiveis[0].alvo, SHOP_X);
    assert.deepEqual(JSON.parse(indisponiveis[0].depois), { motivo: 'refresh_recusado' });
    assert.equal(auditoria(s.env).length, 1);

    // Idempotente: as passagens seguintes não vão à rede nem enchem o audit.
    resposta200(await s.pedir(), {});
    resposta200(await s.pedir(), {});
    assert.equal(s.rede.chamadas.length, 1);
    assert.equal(auditoria(s.env).length, 1);
    assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'reconnect_required');
    assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), antes);
    semSegredos(s, r.texto);

    // Reconectar é ação do lojista: o callback volta a ligar e a entrega retoma.
    s.rede.responder = () => refreshOk();
    await s.ligar(LOJA_A.id, SHOP_X, {
      access: ACCESS_REINSTALADO, refresh: REFRESH_REINSTALADO, expiraEm: emIso(2 * HORA),
    });
    resposta200(await s.pedir(), {
      shopify: { access_token: ACCESS_REINSTALADO, expires_at: emIso(2 * HORA) },
    });
    assert.equal(s.rede.chamadas.length, 1);
  });
}

// ── falhas transitórias: 503 sem efeitos ─────────────────────────────────

const demasiado = 'x'.repeat(16 * 1024 + 1);
const FALHAS_TRANSITORIAS = [
  ['timeout', () => { throw Object.assign(new Error('o pedido demorou: shprt_segredo'), { name: 'TimeoutError' }); }],
  ['erro de rede', () => { throw new TypeError(`fetch failed ${REFRESH_ANTIGO}`); }],
  ['HTTP 500', () => resposta('boom', { status: 500 })],
  ['HTTP 503', () => resposta('', { status: 503 })],
  ['HTTP 429', () => resposta('', { status: 429 })],
  ['HTTP 403', () => resposta('', { status: 403 })],
  ['HTTP 404', () => resposta('', { status: 404 })],
  ['400 de outro erro', () => resposta({ error: 'invalid_request' }, { status: 400 })],
  ['400 sem JSON', () => resposta('isto não é json', { status: 400 })],
  ['redirect 302', () => new Response(null, { status: 302, headers: { Location: 'https://evil.example/' } })],
  ['scope extra', () => refreshOk({ scope: 'read_orders,write_orders' })],
  ['scope em falta', () => resposta({
    access_token: ACCESS_NOVO, expires_in: 3600, refresh_token: REFRESH_NOVO,
  })],
  ['scope errado', () => refreshOk({ scope: 'write_orders' })],
  ['chaves desconhecidas', () => refreshOk({ associated_user: { id: 1 } })],
  ['JSON inválido', () => resposta('isto não é json')],
  ['forma inválida', () => resposta([ACCESS_NOVO])],
  ['sem expiração', () => resposta({ access_token: ACCESS_NOVO, scope: 'read_orders' })],
  ['sem refresh_token', () => resposta({
    access_token: ACCESS_NOVO, scope: 'read_orders', expires_in: 3600,
  })],
  ['expiração inválida', () => refreshOk({ expires_in: 'amanhã' })],
  ['resposta acima de 16 KiB', () => refreshOk({ lixo: demasiado })],
];

test('rede, timeout, 5xx, redirect, outros 4xx e respostas inválidas: 503 de mensagem fixa, sem efeitos', async () => {
  for (const [nome, comportamento] of FALHAS_TRANSITORIAS) {
    const s = await montar();
    await s.ligar(LOJA_A.id, SHOP_X, expirada());
    const antes = linhaCredencial(s.env, LOJA_A.id);
    s.rede.responder = comportamento;

    const r = await s.pedir();
    indisponivel(r);
    assert.equal(s.rede.chamadas.length, 1, nome);
    assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), antes, nome);
    assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'ligado', nome);
    assert.equal(integracaoDe(s.env, LOJA_A.id).metadata.shop, SHOP_X, nome);
    assert.equal(auditoria(s.env).length, 0, nome);
    for (const segredo of [...s.segredos, 'shprt_segredo']) {
      assert.ok(!r.texto.includes(segredo), `${nome}: ${segredo.slice(0, 12)}`);
    }
    semSegredos(s, r.texto);

    // Uma repetição dentro do lease não volta a pedir o refresh à Shopify.
    await assert.rejects(s.chamar({ esperar: async () => { await tick(1); } }), eIndisponivel);
    assert.equal(s.rede.chamadas.length, 1, `${nome}: sem segunda chamada`);
  }
});

test('nunca se devolve um token expirado: sem entrega perante um refresh falhado', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  s.rede.responder = () => resposta('', { status: 502 });
  const r = await s.pedir();
  indisponivel(r);
  assert.ok(!r.texto.includes(ACCESS_ANTIGO));
  assert.equal(auditDe(s.env, 'shopify.credencial_entregue').length, 0);
});

// ── audit: fail-closed ───────────────────────────────────────────────────

const gatilho = (s, acao, efeito) => s.env.APP_DB.sqlite.exec(
  `CREATE TRIGGER audit_de_teste BEFORE INSERT ON audit_log
   WHEN NEW.acao = '${acao}' BEGIN SELECT RAISE(${efeito}); END`,
);

test('audit da entrega que falha (erro): 500 genérico e nenhuma credencial entregue', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X);
  gatilho(s, 'shopify.credencial_entregue', "ABORT, 'audit indisponivel'");

  const r = await s.pedir();
  erroGenerico(r);
  assert.ok(!r.texto.includes(ACCESS_ANTIGO));
  assert.equal(auditoria(s.env).length, 0);
  semSegredos(s, r.texto);
});

test('audit da entrega sem efeito (a guarda da revisão perdeu): nada é entregue', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X);
  // RAISE(IGNORE) salta a linha sem erro: o INSERT guardado dá changes = 0.
  gatilho(s, 'shopify.credencial_entregue', 'IGNORE');

  const r = await s.pedir();
  indisponivel(r);
  assert.ok(!r.texto.includes(ACCESS_ANTIGO));
  assert.equal(auditoria(s.env).length, 0);
});

test('audit da renovação que falha: o batch faz rollback, 500 genérico e nada é entregue', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  const antes = linhaCredencial(s.env, LOJA_A.id);
  gatilho(s, 'shopify.credencial_renovada', "ABORT, 'audit indisponivel'");

  const r = await s.pedir();
  erroGenerico(r);
  assert.ok(!r.texto.includes(ACCESS_NOVO));
  // Tudo-ou-nada: nem a credencial nova, nem o audit. O refresh token antigo já
  // rodou na Shopify (o risco inerente à rotação, documentado).
  assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), antes);
  assert.equal(auditoria(s.env).length, 0);
  assert.equal(s.rede.chamadas.length, 1);
  semSegredos(s, r.texto);
});

// ── a posse do lease e o relógio real (MRA-06-4) ─────────────────────────

const DONO_ALHEIO = 'dono-de-outro-pedido';
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

// Um lease vivo que não é de quem chama (outro dono), escrito diretamente.
const leaseDeOutro = (s, credencial) => s.env.APP_DB.sqlite.prepare(
  `UPDATE integrations SET metadata = json_set(metadata, '$.refresh_em_curso',
     json_object('credencial', ?, 'revisao', ?, 'ate', ?, 'dono', ?)) WHERE store_id = ?`,
).run(credencial.id, credencial.credential_revision, emIso(LEASE_REFRESH_MS), DONO_ALHEIO, LOJA_A.id);

// Embrulha a D1 de um env para correr `await gancho()` UMA vez, logo depois do
// run() do UPDATE que toma o lease (o que escreve '$.refresh_em_curso'): simula
// o pedido parado entre tomar o lease e chamar a Shopify. O gancho corre fora de
// qualquer batch, por isso um segundo pedido pode correr inteiro dentro dele.
function comGancho(env, gancho) {
  const db = env.APP_DB;
  let usado = false;
  return {
    ...env,
    APP_DB: {
      ...db,
      prepare(sql) {
        const statement = db.prepare(sql);
        if (usado || !sql.includes("json_set(metadata, '$.refresh_em_curso'")) return statement;
        const run = statement.run.bind(statement);
        statement.run = async () => {
          const resultado = await run();
          if (!usado) {
            usado = true;
            await gancho();
          }
          return resultado;
        };
        return statement;
      },
    },
  };
}

// Uma Shopify que ROTA os refresh tokens: guarda o conjunto dos válidos, consome
// o que lhe enviam e emite um par novo (o primeiro é ACCESS_NOVO / REFRESH_NOVO).
// Um refresh token já usado ou desconhecido é 400 invalid_grant.
function shopifyRotativa(s) {
  const validos = new Set([REFRESH_ANTIGO]);
  let emitidos = 0;
  s.rede.responder = (url, init) => {
    if (!validos.delete(init.body.get('refresh_token'))) return recusado400();
    emitidos += 1;
    const refresh = emitidos === 1 ? REFRESH_NOVO : `${REFRESH_NOVO}_${emitidos}`;
    const access = emitidos === 1 ? ACCESS_NOVO : `${ACCESS_NOVO}_${emitidos}`;
    validos.add(refresh);
    return refreshOk({ access_token: access, refresh_token: refresh });
  };
  return { validos };
}

const esperarPouco = async () => { await tick(1); };

test('o lease do refresh tem dono: um UUID por tomada, com o formato {credencial, revisao, ate, dono}', async () => {
  const donos = [];
  for (let i = 0; i < 2; i += 1) {
    const s = await montar();
    await s.ligar(LOJA_A.id, SHOP_X, expirada());
    const credencial = linhaCredencial(s.env, LOJA_A.id);
    let lease;
    s.rede.durante = async () => { lease = integracaoDe(s.env, LOJA_A.id).metadata.refresh_em_curso; };

    const r = await s.pedir();
    resposta200(r, { shopify: { access_token: ACCESS_NOVO, expires_at: emIso(HORA) } });
    assert.deepEqual(Object.keys(lease).sort(), ['ate', 'credencial', 'dono', 'revisao']);
    assert.equal(lease.credencial, credencial.id);
    assert.equal(lease.revisao, 1);
    assert.equal(lease.ate, emIso(LEASE_REFRESH_MS));
    assert.match(lease.dono, UUID);
    donos.push(lease.dono);

    // O dono nunca sai: nem na resposta, nem no audit, nem no metadata final.
    assert.ok(!r.texto.includes(lease.dono));
    assert.ok(!JSON.stringify(auditoria(s.env)).includes(lease.dono));
    assert.ok(!JSON.stringify(linhas(s.env, 'SELECT * FROM integrations')).includes(lease.dono));
    assert.ok(!Object.hasOwn(integracaoDe(s.env, LOJA_A.id).metadata, 'refresh_em_curso'));
  }
  assert.notEqual(donos[0], donos[1], 'um dono novo por tomada');
});

test('entregarCredenciais sem relogio (função): erro de quem chama, sem leituras nem rede', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  for (const relogio of [undefined, null, AGORA, 42]) {
    await assert.rejects(
      entregarCredenciais(s.env, {
        storeId: LOJA_A.id, tokenId: s.tokenIdDe(LOJA_A.id), relogio, buscar: async () => resposta({}),
      }),
      TypeError,
    );
  }
  assert.equal(s.rede.chamadas.length, 0);
  assert.equal(auditoria(s.env).length, 0);
});

test('P1-a: o pedido parado entre o lease e a rede, com o lease expirado tomado por outro: não chama a Shopify nem escreve', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  const shopify = shopifyRotativa(s);
  const depois = new Date(AGORA.getTime() + LEASE_REFRESH_MS + 1000);
  let resultadoB;
  // O pedido A pára logo depois de tomar o lease; no gancho o lease expira e o
  // pedido B corre inteiro (toma o lease expirado, chama a Shopify, grava).
  const ambiente = comGancho(s.env, async () => {
    s.relogio.agora = depois;
    resultadoB = await s.chamar({ esperar: esperarPouco });
  });

  await assert.rejects(s.chamar({ ambiente, esperar: esperarPouco }), eIndisponivel);

  assert.deepEqual(resultadoB, { shopify: { access_token: ACCESS_NOVO, expires_at: emIso(HORA, depois) } });
  // No máximo UMA chamada com o mesmo refresh token (a do B); o A não foi à rede.
  assert.equal(s.rede.chamadas.length, 1);
  assert.equal(s.rede.chamadas[0].init.body.get('refresh_token'), REFRESH_ANTIGO);
  // A credencial guardada é a do B, e é um refresh token que a Shopify ainda aceita.
  const guardada = await decifrada(s, LOJA_A.id);
  assert.equal(linhaCredencial(s.env, LOJA_A.id).credential_revision, 2);
  assert.equal(guardada.refresh_token, REFRESH_NOVO);
  assert.ok(shopify.validos.has(guardada.refresh_token), 'nunca um token já invalidado');
  // A corrida perdida não é uma ligação perdida.
  assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'ligado');
  assert.equal(auditDe(s.env, 'shopify.credencial_indisponivel').length, 0);
  assert.equal(auditDe(s.env, 'shopify.credencial_renovada').length, 1);
  assert.equal(auditDe(s.env, 'shopify.credencial_entregue').length, 1);
  assert.ok(!Object.hasOwn(integracaoDe(s.env, LOJA_A.id).metadata, 'refresh_em_curso'));
  semSegredos(s);
});

test('P1-a: a margem antes da rede é exata — TIMEOUT_TROCA_MS + MARGEM_BATCH_MS não chega, mais 1 ms chega', async () => {
  assert.ok(LEASE_REFRESH_MS > TIMEOUT_TROCA_MS + MARGEM_BATCH_MS);
  assert.equal(TIMEOUT_TROCA_MS, 5000);
  assert.equal(MARGEM_BATCH_MS, 5000);
  for (const [folga, chamadas] of [[0, 0], [1, 1]]) {
    const s = await montar();
    await s.ligar(LOJA_A.id, SHOP_X, expirada());
    const antes = linhaCredencial(s.env, LOJA_A.id);
    // Depois de tomar o lease, o relógio avança até restar `restante` no lease.
    const restante = TIMEOUT_TROCA_MS + MARGEM_BATCH_MS + folga;
    const agoraDepois = new Date(AGORA.getTime() + LEASE_REFRESH_MS - restante);
    const ambiente = comGancho(s.env, async () => { s.relogio.agora = agoraDepois; });

    const entrega = s.chamar({ ambiente, esperar: esperarPouco });
    if (chamadas === 0) {
      await assert.rejects(entrega, eIndisponivel);
      assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), antes, 'sem efeitos');
      assert.equal(auditoria(s.env).length, 0);
      assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'ligado');
    } else {
      assert.deepEqual(await entrega, {
        shopify: { access_token: ACCESS_NOVO, expires_at: emIso(HORA, agoraDepois) },
      });
    }
    assert.equal(s.rede.chamadas.length, chamadas, `folga ${folga}`);
  }
});

test('P1-a: um lease alheio vivo tomado durante a chamada — a resposta da Shopify não se grava e o lease alheio fica', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  const antes = linhaCredencial(s.env, LOJA_A.id);
  s.rede.durante = async () => { leaseDeOutro(s, antes); };

  const r = await s.pedir();
  indisponivel(r);
  assert.equal(s.rede.chamadas.length, 1);
  assert.ok(!r.texto.includes(ACCESS_NOVO));
  assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), antes, 'a credencial não foi escrita');
  assert.equal(auditoria(s.env).length, 0, 'nem renovação nem entrega');
  const integracao = integracaoDe(s.env, LOJA_A.id);
  assert.equal(integracao.estado, 'ligado');
  assert.equal(integracao.metadata.refresh_em_curso.dono, DONO_ALHEIO, 'o lease alheio não foi removido');
  semSegredos(s, r.texto);
});

test('P1-a: o lease do próprio pedido expira durante a chamada — nada se escreve', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  const antes = linhaCredencial(s.env, LOJA_A.id);
  s.rede.durante = async () => {
    s.relogio.agora = new Date(AGORA.getTime() + LEASE_REFRESH_MS + 1000);
  };

  const r = await s.pedir();
  indisponivel(r);
  assert.equal(s.rede.chamadas.length, 1);
  assert.ok(!r.texto.includes(ACCESS_NOVO));
  assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), antes);
  assert.equal(auditoria(s.env).length, 0);
  assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'ligado');
  semSegredos(s, r.texto);
});

test('P1 (checkpoint): o refresh rodou mas o lease expirou antes do batch — nunca se entrega a credencial antiga', async () => {
  const s = await montar();
  // O token antigo ainda vale 2 min (dentro da janela de refresh de 5 min e acima da
  // margem de uso de 60 s), e a Shopify roda o refresh token.
  await s.ligar(LOJA_A.id, SHOP_X, { expiraEm: emIso(2 * MIN) });
  const antes = linhaCredencial(s.env, LOJA_A.id);
  s.rede.responder = () => refreshOk({ expires_in: 3600 });
  s.rede.durante = async () => {
    s.relogio.agora = new Date(AGORA.getTime() + LEASE_REFRESH_MS + 1000);
  };

  const r = await s.pedir();
  indisponivel(r);
  assert.equal(s.rede.chamadas.length, 1);
  assert.ok(!r.texto.includes(ACCESS_ANTIGO), 'a credencial antiga pode estar invalidada pela rotação');
  assert.ok(!r.texto.includes(ACCESS_NOVO));
  assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), antes, 'o batch não escreveu');
  assert.equal(auditDe(s.env, 'shopify.credencial_entregue').length, 0);
  semSegredos(s, r.texto);
});

test('P1 (checkpoint): o audit da entrega demora mais do que a validade que resta — não se entrega', async () => {
  const s = await montar();
  // Válido por 6 min (acima da margem de refresh de 5 min): entrega sem rede...
  await s.ligar(LOJA_A.id, SHOP_X, { expiraEm: emIso(6 * MIN) });
  // ...mas a escrita do audit demora 10 min (o relógio avança durante o run()).
  const prepare = s.env.APP_DB.prepare.bind(s.env.APP_DB);
  s.env.APP_DB.prepare = (sql) => {
    const st = prepare(sql);
    if (!sql.includes('INSERT INTO audit_log')) return st;
    const bind = st.bind.bind(st);
    st.bind = (...a) => {
      const b = bind(...a);
      const run = b.run.bind(b);
      b.run = async (...x) => {
        const res = await run(...x);
        if (a.includes('shopify.credencial_entregue')) {
          s.relogio.agora = new Date(AGORA.getTime() + 10 * MIN);
        }
        return res;
      };
      return b;
    };
    return st;
  };

  const r = await s.pedir();
  indisponivel(r);
  assert.equal(s.rede.chamadas.length, 0);
  assert.ok(!r.texto.includes(ACCESS_ANTIGO), 'nunca um token que expirou durante o audit');
  semSegredos(s, r.texto);
});

test('P1 (checkpoint): o audit da entrega deixa menos de MARGEM_USO_MS de validade — não se entrega', async () => {
  const s = await montar();
  // Válido por 6 min (acima da margem de refresh de 5 min): entrega sem rede...
  await s.ligar(LOJA_A.id, SHOP_X, { expiraEm: emIso(6 * MIN) });
  // ...mas a escrita do audit demora 5 min 30 s: sobram 30 s, positivos mas abaixo da margem de uso.
  const prepare = s.env.APP_DB.prepare.bind(s.env.APP_DB);
  s.env.APP_DB.prepare = (sql) => {
    const st = prepare(sql);
    if (!sql.includes('INSERT INTO audit_log')) return st;
    const bind = st.bind.bind(st);
    st.bind = (...a) => {
      const b = bind(...a);
      const run = b.run.bind(b);
      b.run = async (...x) => {
        const res = await run(...x);
        if (a.includes('shopify.credencial_entregue')) {
          s.relogio.agora = new Date(AGORA.getTime() + 5 * MIN + 30 * 1000);
        }
        return res;
      };
      return b;
    };
    return st;
  };

  const r = await s.pedir();
  indisponivel(r);
  assert.equal(s.rede.chamadas.length, 0);
  assert.ok(!r.texto.includes(ACCESS_ANTIGO), 'nunca um token com menos de MARGEM_USO_MS depois do audit');
  semSegredos(s, r.texto);
});

test('P1-a: refresh recusado com o lease de outro dono — não marca reconnect_required nem audita', async () => {
  const s = await montar();
  await s.ligar(LOJA_A.id, SHOP_X, expirada());
  const antes = linhaCredencial(s.env, LOJA_A.id);
  s.rede.responder = recusado400;
  s.rede.durante = async () => { leaseDeOutro(s, antes); };

  indisponivel(await s.pedir());
  assert.equal(s.rede.chamadas.length, 1);
  assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'ligado', 'uma corrida perdida não é uma ligação perdida');
  assert.equal(integracaoDe(s.env, LOJA_A.id).metadata.refresh_em_curso.dono, DONO_ALHEIO);
  assert.equal(auditoria(s.env).length, 0);
  assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), antes);
});

for (const [nome, avancar] of [
  ['a integração foi reinstalada (revisão +1, lease removido)', (s) => s.ligar(LOJA_A.id, SHOP_X, {
    access: ACCESS_REINSTALADO, refresh: REFRESH_REINSTALADO, expiraEm: emIso(2 * HORA),
  })],
  ['só a revisão da credencial avançou (o lease ainda é do pedido)', (s) => guardarCredencial(
    s.env.APP_DB, s.keystore, {
      storeId: LOJA_A.id,
      provider: 'shopify',
      valor: JSON.stringify({
        access_token: ACCESS_REINSTALADO, scope: 'read_orders', shop: SHOP_X,
        expires_at: emIso(2 * HORA), refresh_token: REFRESH_REINSTALADO,
      }),
      agora: AGORA,
    },
  )],
]) {
  test(`P1-a: refresh recusado depois de ${nome} — relê e entrega a revisão válida, sem reconnect`, async () => {
    const s = await montar();
    await s.ligar(LOJA_A.id, SHOP_X, expirada());
    s.rede.responder = recusado400;
    s.rede.durante = () => avancar(s);

    const r = await s.pedir();
    resposta200(r, { shopify: { access_token: ACCESS_REINSTALADO, expires_at: emIso(2 * HORA) } });
    assert.equal(s.rede.chamadas.length, 1);
    assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'ligado');
    assert.equal(auditDe(s.env, 'shopify.credencial_indisponivel').length, 0);
    assert.equal(auditDe(s.env, 'shopify.credencial_renovada').length, 0);
    assert.deepEqual(
      auditDe(s.env, 'shopify.credencial_entregue').map((l) => JSON.parse(l.depois)),
      [{ credenciais: ['shopify'], revisao: 2 }],
    );
    assert.equal(linhaCredencial(s.env, LOJA_A.id).credential_revision, 2);
    // O access token entregue é o único segredo que pode estar na resposta.
    semSegredos(s, r.texto.replaceAll(ACCESS_REINSTALADO, ''));
  });
}

// ── o relógio relido depois da rede (P1-b) ───────────────────────────────

for (const [expiresIn, entregue] of [[1, false], [60, false], [61, true], [3600, true]]) {
  test(`P1-b: a resposta chega 4 s depois, com expires_in ${expiresIn}: ${entregue ? 'entrega-se' : '503, gravado e não entregue'}`, async () => {
    const s = await montar();
    await s.ligar(LOJA_A.id, SHOP_X, expirada());
    s.rede.responder = () => refreshOk({ expires_in: expiresIn });
    // O fetch demora: o relógio avança durante a chamada.
    s.rede.durante = async () => { s.relogio.agora = new Date(AGORA.getTime() + 4000); };
    const expiraEm = emIso(4000 + expiresIn * 1000);
    assert.equal(MARGEM_USO_MS, 60 * 1000);

    const r = await s.pedir();
    assert.equal(s.rede.chamadas.length, 1);
    // O expires_at do token novo parte da hora a que a resposta chegou.
    const depois = await decifrada(s, LOJA_A.id);
    assert.equal(depois.expires_at, expiraEm);
    assert.equal(depois.access_token, ACCESS_NOVO, 'o refresh token já rodou: a credencial fica gravada');
    assert.equal(linhaCredencial(s.env, LOJA_A.id).credential_revision, 2);
    assert.equal(auditDe(s.env, 'shopify.credencial_renovada').length, 1);
    if (entregue) {
      resposta200(r, { shopify: { access_token: ACCESS_NOVO, expires_at: expiraEm } });
      assert.equal(auditDe(s.env, 'shopify.credencial_entregue').length, 1);
    } else {
      indisponivel(r);
      assert.ok(!r.texto.includes(ACCESS_NOVO), 'nunca um token expirado ou quase');
      assert.equal(auditDe(s.env, 'shopify.credencial_entregue').length, 0);
    }
    assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'ligado');
    // Quando se entrega, o access token entregue é o único segredo na resposta.
    semSegredos(s, r.texto.replaceAll(ACCESS_NOVO, ''));
  });
}

// ── GET /v1/credenciais não tem corpo (P2) ───────────────────────────────

const MSG_SEM_CORPO = 'GET /v1/credenciais não tem corpo.';
const fluxoDe = (texto) => new ReadableStream({
  start(controlador) {
    if (texto.length > 0) controlador.enqueue(new TextEncoder().encode(texto));
    controlador.close();
  },
});
// A Request do Node não admite corpo num GET: um pedido mínimo com o mesmo contrato.
const pedidoMinimo = (s, { cl, corpo }) => {
  const headers = new Headers({ Authorization: `Bearer ${s.tokenA}` });
  if (cl !== undefined) headers.set('Content-Length', cl);
  return {
    url: URL_CREDENCIAIS,
    method: 'GET',
    headers,
    body: corpo === undefined ? null : fluxoDe(corpo),
  };
};
const semRede = async () => { throw new Error('sem rede'); };

for (const [nome, pedido] of [
  ['corpo JSON', { corpo: JSON.stringify({ store_id: LOJA_B.id }) }],
  ['corpo vazio (stream sem bytes, sem Content-Length)', { corpo: '' }],
  ['corpo só de espaços', { corpo: '  \n\t ' }],
  ['Content-Length 5 sem body', { cl: '5' }],
  ['Content-Length 5 com body', { cl: '5', corpo: '12345' }],
  ['Content-Length 0 com bytes no body', { cl: '0', corpo: 'x' }],
  ['Content-Length 0 com body de espaços', { cl: '0', corpo: '   ' }],
  ['Content-Length inválido', { cl: 'abc' }],
  ['Content-Length 00', { cl: '00' }],
]) {
  test(`P2: GET /v1/credenciais com ${nome} é 400 de mensagem fixa, sem audit nem rede`, async () => {
    const s = await montar();
    await s.ligar(LOJA_A.id, SHOP_X);
    await assert.rejects(
      responderPlanoAgente(pedidoMinimo(s, pedido), s.env, AGORA, semRede, () => AGORA),
      (erro) => erro instanceof ErroHttp && erro.estado === 400 && erro.message === MSG_SEM_CORPO,
    );
    assert.equal(auditoria(s.env).length, 0);
    assert.equal(s.rede.chamadas.length, 0);
  });
}

for (const [nome, pedido] of [
  ['sem Content-Length e sem body', {}],
  ['Content-Length 0 e sem body', { cl: '0' }],
  ['Content-Length 0 e um stream vazio', { cl: '0', corpo: '' }],
]) {
  test(`P2: GET /v1/credenciais ${nome} continua a funcionar`, async () => {
    const s = await montar();
    await s.ligar(LOJA_A.id, SHOP_X);
    const r = await responderPlanoAgente(pedidoMinimo(s, pedido), s.env, AGORA, semRede, () => AGORA);
    assert.equal(r.status, 200);
    assert.deepEqual(await r.json(), { shopify: { access_token: ACCESS_ANTIGO, expires_at: null } });
    assert.equal(auditDe(s.env, 'shopify.credencial_entregue').length, 1);
  });
}

// ── tudo junto: nada de sensível em logs ─────────────────────────────────

test('nenhum valor sensível em logs: o console e o fetch global nunca foram usados', () => {
  for (const espia of espias) assert.equal(espia.mock.callCount(), 0);
  assert.equal(chamadasDeFetchGlobal, 0);
});
