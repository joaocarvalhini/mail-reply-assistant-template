// MRA-07 — o estado da integração Shopify (GET /api/lojas/:id/integracoes;
// src/integracoes.js), ponta a ponta pelo Worker, sobre a D1 em memória e com o
// Access falso local (tests/helpers.js). Sem rede: o `fetch` global é
// substituído por um que conta (e lança) e o console é espiado (zero chamadas).
//
// O que isto prova: a resposta é DERIVADA e sanitizada (nenhum token,
// ciphertext, metadata em bruto, lease do refresh, shop_desligada nem id de
// credencial), a loja vem do caminho e passa pela membership (404 sem ela,
// isolamento A/B), e a rota só lê.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test, { after, before, mock } from 'node:test';
import { fileURLToPath } from 'node:url';

import { guardarCredencial, keksDeSegredo } from '../src/cifra.js';
import { ROTAS_APP, criarWorker } from '../src/worker.js';
import { d1Memoria } from './d1-memoria.js';
import {
  AGORA, CONFIG_ACCESS, accessFalso, criarLoja, criarMembership, criarUtilizador,
  keystoreTeste, payloadAccess,
} from './helpers.js';

const ANA = { sub: 'user-ana', email: 'ana@loja.example' };
const BRUNO = { sub: 'user-bruno', email: 'bruno@outra.example' };
const CARLA = { sub: 'user-carla', email: 'carla@duas.example' };
const LOJA_A = { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' };
const LOJA_B = { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' };
const SHOP_X = 'loja-x.myshopify.com';
const SHOP_Y = 'loja-y.myshopify.com';
const SHOP_DESLIGADA = 'desligada-secreta.myshopify.com';
const PADRAO = '/api/lojas/:id/integracoes';
const LIGADA_EM = AGORA.toISOString();

const ACCESS_A = 'shpat_acesso_secreto_loja_a_0123456789';
const REFRESH_A = 'shprt_refresh_secreto_loja_a_9876543210';
const DONO = 'DONO_SECRETO_do_lease_0a1b2c3d4e5f';

// Sem rede e sem logs.
let chamadasDeFetch = 0;
let fetchOriginal;
const espias = [];
before(() => {
  fetchOriginal = globalThis.fetch;
  globalThis.fetch = () => {
    chamadasDeFetch += 1;
    throw new Error('fetch global proibido na leitura das integrações');
  };
  for (const metodo of ['log', 'info', 'warn', 'error', 'debug']) {
    espias.push(mock.method(console, metodo, () => {}));
  }
});
after(() => {
  globalThis.fetch = fetchOriginal;
  mock.restoreAll();
});

// O par de chaves do Access falso é caro de gerar: um só para a suite.
const accessCompartilhado = accessFalso();

async function montar() {
  const access = await accessCompartilhado;
  const worker = criarWorker({ buscarJwks: access.buscar, relogio: () => AGORA });
  const mapaKek = keystoreTeste([1]);
  const env = {
    APP_DB: d1Memoria(),
    ACCESS_TEAM_DOMAIN: CONFIG_ACCESS.teamDomain,
    ACCESS_AUD: CONFIG_ACCESS.audience,
    CREDENTIALS_KEKS: JSON.stringify(mapaKek),
  };
  const keystore = keksDeSegredo(JSON.stringify(mapaKek));
  for (const u of [ANA, BRUNO, CARLA]) {
    await criarUtilizador(env.APP_DB, { id: u.sub, email: u.email });
  }
  await criarLoja(env.APP_DB, LOJA_A);
  await criarLoja(env.APP_DB, LOJA_B);
  await criarMembership(env.APP_DB, { userId: ANA.sub, storeId: LOJA_A.id });
  await criarMembership(env.APP_DB, { userId: BRUNO.sub, storeId: LOJA_B.id });
  await criarMembership(env.APP_DB, { userId: CARLA.sub, storeId: LOJA_A.id });
  await criarMembership(env.APP_DB, { userId: CARLA.sub, storeId: LOJA_B.id });

  // `token: null` é o pedido sem JWT.
  async function pedir(storeId, { metodo = 'GET', quem = ANA, token } = {}) {
    const headers = {};
    const jwt = token === null
      ? null
      : (token ?? await access.assinar(payloadAccess({ ...quem, aud: CONFIG_ACCESS.audience })));
    if (jwt !== null) headers['Cf-Access-Jwt-Assertion'] = jwt;
    if (metodo !== 'GET') headers['Content-Type'] = 'application/json';
    const resposta = await worker.fetch(new Request(
      `https://app.exemplo/api/lojas/${encodeURIComponent(storeId)}/integracoes`,
      { method: metodo, headers, body: metodo === 'GET' ? undefined : '{}' },
    ), env);
    const texto = await resposta.text();
    return { resposta, estado: resposta.status, texto, corpo: JSON.parse(texto) };
  }

  // O que o callback (MRA-04), os webhooks (MRA-05) e o refresh (MRA-06) deixam:
  // a linha da integração, com o estado e o metadata dados (um objeto, ou um
  // texto cru para os casos de metadata estragado). Chamado outra vez substitui.
  async function semear(storeId, estado, metadata) {
    await env.APP_DB.prepare(
      `INSERT INTO integrations (store_id, provider, estado, metadata, atualizado_em)
       VALUES (?, 'shopify', ?, ?, ?)
       ON CONFLICT(store_id, provider) DO UPDATE SET
         estado = excluded.estado, metadata = excluded.metadata,
         atualizado_em = excluded.atualizado_em`,
    ).bind(
      storeId, estado, typeof metadata === 'string' ? metadata : JSON.stringify(metadata),
      AGORA.toISOString(),
    ).run();
  }

  // A credencial cifrada da loja, e a linha tal como a D1 a guarda.
  async function semearCredencial(storeId, shop, { access: a = ACCESS_A, refresh = REFRESH_A } = {}) {
    await guardarCredencial(env.APP_DB, keystore, {
      storeId,
      provider: 'shopify',
      valor: JSON.stringify({ access_token: a, refresh_token: refresh, scope: 'read_orders', shop }),
      agora: AGORA,
    });
    return env.APP_DB.sqlite.prepare(
      'SELECT id, ciphertext, iv, wrapped_dek, wrapped_dek_iv FROM store_credentials WHERE store_id = ?',
    ).get(storeId);
  }

  return { env, pedir, semear, semearCredencial };
}

const metadataLigada = (shop = SHOP_X, extra = {}) => ({
  shop, scopes: ['read_orders'], ligada_em: LIGADA_EM, ...extra,
});

// Todas as tabelas da APP D1, menos a única coluna que o espelho de perfil de
// qualquer pedido autenticado atualiza (`users.visto_em`).
function fotografia(env) {
  const foto = {};
  const tabelas = env.APP_DB.sqlite.prepare(
    "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name",
  ).all();
  for (const { name } of tabelas) {
    const colunas = env.APP_DB.sqlite.prepare(`PRAGMA table_info("${name}")`).all()
      .map((c) => c.name).filter((c) => !(name === 'users' && c === 'visto_em'));
    const lista = colunas.map((c) => `"${c}"`).join(', ');
    foto[name] = env.APP_DB.sqlite.prepare(`SELECT ${lista} FROM "${name}"`).all()
      .map((linha) => JSON.stringify(linha)).sort();
  }
  return foto;
}

const lerFonte = (relativo) => readFileSync(fileURLToPath(new URL(relativo, import.meta.url)), 'utf8');
const semComentarios = (texto) => texto.split(/\r?\n/).map((linha) => linha.replace(/\/\/.*$/, '')).join('\n');

// ── os estados ───────────────────────────────────────────────────────────

test('sem linha de integração: nao_ligado', async () => {
  const m = await montar();
  const r = await m.pedir(LOJA_A.id);
  assert.equal(r.estado, 200);
  assert.deepEqual(r.corpo, { shopify: { estado: 'nao_ligado' } });
});

test('ligado: a shop e a data da ligação, e mais nada', async () => {
  const m = await montar();
  await m.semear(LOJA_A.id, 'ligado', metadataLigada());
  const r = await m.pedir(LOJA_A.id);
  assert.equal(r.estado, 200);
  assert.deepEqual(r.corpo, { shopify: { estado: 'ligado', shop: SHOP_X, ligada_em: LIGADA_EM } });
});

test('reconnect_required: a shop e a data, para o painel pedir a reinstalação', async () => {
  const m = await montar();
  await m.semear(LOJA_A.id, 'reconnect_required', metadataLigada());
  const r = await m.pedir(LOJA_A.id);
  assert.equal(r.estado, 200);
  assert.deepEqual(r.corpo, {
    shopify: { estado: 'reconnect_required', shop: SHOP_X, ligada_em: LIGADA_EM },
  });
});

test('desligado: nunca mostra a shop nem datas, qualquer que seja o metadata', async () => {
  const m = await montar();
  const metadatas = [
    { shop_desligada: SHOP_DESLIGADA, desligada_em: LIGADA_EM },
    {},
    '{}',
    { shop: SHOP_DESLIGADA, ligada_em: LIGADA_EM, shop_desligada: SHOP_DESLIGADA },
  ];
  for (const metadata of metadatas) {
    await m.semear(LOJA_A.id, 'desligado', metadata);
    const r = await m.pedir(LOJA_A.id);
    assert.equal(r.estado, 200);
    assert.deepEqual(r.corpo, { shopify: { estado: 'desligado' } }, JSON.stringify(metadata));
    assert.ok(!r.texto.includes(SHOP_DESLIGADA), JSON.stringify(metadata));
  }
});

test('um estado que o código não grava é nao_ligado', async () => {
  const m = await montar();
  for (const estado of ['pendente', 'LIGADO', 'ligado ', '', 'revogado']) {
    await m.semear(LOJA_A.id, estado, metadataLigada());
    const r = await m.pedir(LOJA_A.id);
    assert.equal(r.estado, 200, JSON.stringify(estado));
    assert.deepEqual(r.corpo, { shopify: { estado: 'nao_ligado' } }, JSON.stringify(estado));
  }
});

test('uma integração de outro provider não conta como Shopify', async () => {
  const m = await montar();
  await m.env.APP_DB.prepare(
    `INSERT INTO integrations (store_id, provider, estado, metadata, atualizado_em)
     VALUES (?, 'microsoft', 'ligado', ?, ?)`,
  ).bind(LOJA_A.id, JSON.stringify(metadataLigada(SHOP_X)), AGORA.toISOString()).run();
  const r = await m.pedir(LOJA_A.id);
  assert.deepEqual(r.corpo, { shopify: { estado: 'nao_ligado' } });
  assert.ok(!('microsoft' in r.corpo));
  assert.ok(!r.texto.includes(SHOP_X));
});

test('shop não canónica ou data inválida: omitidas, nunca null nem lixo', async () => {
  const m = await montar();
  const mal = [
    'Loja-X.myshopify.com', 'evil.com', 'loja-x.myshopify.com.evil.com', 'https://loja-x.myshopify.com',
    '', 123, null, ['loja-x.myshopify.com'], { shop: SHOP_X },
  ];
  for (const shop of mal) {
    await m.semear(LOJA_A.id, 'ligado', { shop, ligada_em: LIGADA_EM });
    const r = await m.pedir(LOJA_A.id);
    assert.deepEqual(
      r.corpo, { shopify: { estado: 'ligado', ligada_em: LIGADA_EM } }, JSON.stringify(shop),
    );
  }
  const datasMas = [
    'ontem', '2026-09-17', '2026-09-17T12:00:00Z', '2026-09-17T12:00:00.000+01:00',
    '2026-02-30T12:00:00.000Z', ' 2026-09-17T12:00:00.000Z', '', 0, null, { a: 1 },
  ];
  for (const ligadaEm of datasMas) {
    await m.semear(LOJA_A.id, 'reconnect_required', { shop: SHOP_X, ligada_em: ligadaEm });
    const r = await m.pedir(LOJA_A.id);
    assert.deepEqual(
      r.corpo, { shopify: { estado: 'reconnect_required', shop: SHOP_X } }, JSON.stringify(ligadaEm),
    );
  }
});

// (O índice único da 0008 impede metadata que nem seja JSON nas linhas shopify;
// aqui ficam os JSON válidos que não são um objeto com shop.)
test('metadata sem objeto utilizável: o estado mantém-se, sem shop nem data (e não é 500)', async () => {
  const m = await montar();
  for (const metadata of ['{}', '[1,2]', 'null', '"texto"', '42']) {
    await m.semear(LOJA_A.id, 'ligado', metadata);
    const r = await m.pedir(LOJA_A.id);
    assert.equal(r.estado, 200, JSON.stringify(metadata));
    assert.deepEqual(r.corpo, { shopify: { estado: 'ligado' } }, JSON.stringify(metadata));
  }
});

test('Cache-Control no-store e JSON; o corpo só tem a chave shopify', async () => {
  const m = await montar();
  await m.semear(LOJA_A.id, 'ligado', metadataLigada());
  const r = await m.pedir(LOJA_A.id);
  assert.equal(r.resposta.headers.get('cache-control'), 'no-store');
  assert.match(r.resposta.headers.get('content-type'), /^application\/json/);
  assert.deepEqual(Object.keys(r.corpo), ['shopify']);
  const sem = await m.pedir(LOJA_A.id, { token: null });
  assert.equal(sem.resposta.headers.get('cache-control'), 'no-store');
});

// ── nenhum segredo na resposta ───────────────────────────────────────────

test('a resposta inteira não leva nenhum segredo semeado, em ligado, reconnect_required e desligado', async () => {
  for (const estado of ['ligado', 'reconnect_required', 'desligado']) {
    const m = await montar();
    const credencial = await m.semearCredencial(LOJA_A.id, SHOP_X);
    await m.semear(LOJA_A.id, estado, {
      shop: estado === 'desligado' ? SHOP_DESLIGADA : SHOP_X,
      scopes: ['read_orders', 'write_orders_SEGREDO'],
      ligada_em: LIGADA_EM,
      shop_desligada: SHOP_DESLIGADA,
      desligada_em: LIGADA_EM,
      refresh_em_curso: {
        credencial: credencial.id, revisao: 1, ate: LIGADA_EM, dono: DONO,
      },
    });

    const r = await m.pedir(LOJA_A.id);
    assert.equal(r.estado, 200, estado);
    assert.equal(r.corpo.shopify.estado, estado);

    const segredos = [
      ACCESS_A, REFRESH_A, DONO, 'write_orders_SEGREDO',
      credencial.id, credencial.ciphertext, credencial.iv,
      credencial.wrapped_dek, credencial.wrapped_dek_iv,
      'refresh_em_curso', 'shop_desligada', 'desligada_em', 'scopes', 'access_token',
      'refresh_token', 'ciphertext', 'wrapped_dek', 'credential', 'kek', 'metadata',
    ];
    for (const segredo of segredos) {
      assert.ok(segredo.length > 0);
      assert.ok(!r.texto.includes(segredo), `${estado}: a resposta revela «${segredo}»`);
    }
    // E o desligado também não mostra a shop que a desinstalação guardou.
    if (estado === 'desligado') assert.ok(!r.texto.includes(SHOP_DESLIGADA));
    // As chaves são só as do contrato.
    assert.deepEqual(
      Object.keys(r.corpo.shopify).filter((c) => !['estado', 'shop', 'ligada_em'].includes(c)), [],
    );
  }
});

test('a fonte só lê estado, $.shop e $.ligada_em: nada de credenciais nem do metadata inteiro', () => {
  const codigo = semComentarios(lerFonte('../src/integracoes.js'));
  assert.ok(!/store_credentials/.test(codigo), 'lê store_credentials');
  assert.ok(!/SELECT\s+\*/i.test(codigo), 'SELECT *');
  assert.ok(!/refresh_em_curso|shop_desligada|scopes|ciphertext|wrapped_dek/.test(codigo));
  assert.ok(!/\bconsole\s*\./.test(codigo), 'console.*');
  const extraidos = [...codigo.matchAll(/json_extract\(metadata,\s*'([^']*)'\)/g)].map((m) => m[1]);
  assert.deepEqual([...new Set(extraidos)].sort(), ['$.ligada_em', '$.shop']);
  // O metadata não sai da base senão por esses json_extract (e o json_valid que os guarda).
  assert.equal(
    (codigo.match(/\bmetadata\b/g) ?? []).length,
    (codigo.match(/json_(?:valid|extract)\(metadata\b/g) ?? []).length,
  );
});

// ── identidade, membership, isolamento ───────────────────────────────────

test('sem JWT do Access: 401, mesmo numa loja com integração', async () => {
  const m = await montar();
  await m.semear(LOJA_A.id, 'ligado', metadataLigada());
  const r = await m.pedir(LOJA_A.id, { token: null });
  assert.equal(r.estado, 401);
  assert.ok(!r.texto.includes(SHOP_X));
  assert.ok(!('shopify' in r.corpo));
});

test('sem membership: 404 igual ao de uma loja inexistente, sem revelar a integração', async () => {
  const m = await montar();
  await m.semear(LOJA_A.id, 'ligado', metadataLigada(SHOP_X));
  await m.semearCredencial(LOJA_A.id, SHOP_X);

  const alheia = await m.pedir(LOJA_A.id, { quem: BRUNO });
  const inexistente = await m.pedir('loja-que-nao-existe', { quem: BRUNO });
  assert.equal(alheia.estado, 404);
  assert.equal(inexistente.estado, 404);
  assert.equal(alheia.texto, inexistente.texto);
  assert.ok(!('shopify' in alheia.corpo));
  for (const valor of [SHOP_X, LOJA_A.nome, ACCESS_A, 'ligado']) {
    assert.ok(!alheia.texto.includes(valor), `o 404 revela «${valor}»`);
  }
});

test('isolamento: cada utilizador só vê a integração da sua loja; a loja vem do caminho', async () => {
  const m = await montar();
  await m.semear(LOJA_A.id, 'ligado', metadataLigada(SHOP_X));
  await m.semear(LOJA_B.id, 'reconnect_required', metadataLigada(SHOP_Y));

  const anaEmA = await m.pedir(LOJA_A.id, { quem: ANA });
  assert.deepEqual(anaEmA.corpo, { shopify: { estado: 'ligado', shop: SHOP_X, ligada_em: LIGADA_EM } });
  assert.ok(!anaEmA.texto.includes(SHOP_Y));

  const brunoEmB = await m.pedir(LOJA_B.id, { quem: BRUNO });
  assert.deepEqual(brunoEmB.corpo, {
    shopify: { estado: 'reconnect_required', shop: SHOP_Y, ligada_em: LIGADA_EM },
  });
  assert.ok(!brunoEmB.texto.includes(SHOP_X));

  const anaEmB = await m.pedir(LOJA_B.id, { quem: ANA });
  assert.equal(anaEmB.estado, 404);
  assert.ok(!anaEmB.texto.includes(SHOP_Y));
  assert.ok(!anaEmB.texto.includes('reconnect_required'));

  const brunoEmA = await m.pedir(LOJA_A.id, { quem: BRUNO });
  assert.equal(brunoEmA.estado, 404);
  assert.ok(!brunoEmA.texto.includes(SHOP_X));

  // A Carla tem as duas lojas: o que vê depende só do caminho.
  const carlaEmA = await m.pedir(LOJA_A.id, { quem: CARLA });
  const carlaEmB = await m.pedir(LOJA_B.id, { quem: CARLA });
  assert.deepEqual(carlaEmA.corpo.shopify, { estado: 'ligado', shop: SHOP_X, ligada_em: LIGADA_EM });
  assert.deepEqual(
    carlaEmB.corpo.shopify, { estado: 'reconnect_required', shop: SHOP_Y, ligada_em: LIGADA_EM },
  );
});

test('uma loja sem integração não herda a de outra: nao_ligado', async () => {
  const m = await montar();
  await m.semear(LOJA_A.id, 'ligado', metadataLigada(SHOP_X));
  const r = await m.pedir(LOJA_B.id, { quem: BRUNO });
  assert.deepEqual(r.corpo, { shopify: { estado: 'nao_ligado' } });
});

// ── só GET, só leitura ───────────────────────────────────────────────────

test('POST, PUT, PATCH e DELETE: 405, sem escrever na D1', async () => {
  const m = await montar();
  await m.semear(LOJA_A.id, 'ligado', metadataLigada());
  const antes = fotografia(m.env);
  for (const metodo of ['POST', 'PUT', 'PATCH', 'DELETE']) {
    const r = await m.pedir(LOJA_A.id, { metodo });
    assert.equal(r.estado, 405, metodo);
    assert.equal(r.corpo.erro, 'Método não permitido.', metodo);
    assert.ok(!r.texto.includes(SHOP_X), metodo);
  }
  assert.deepEqual(fotografia(m.env), antes);
});

test('o GET não escreve nada além de users.visto_em', async () => {
  const m = await montar();
  await m.semear(LOJA_A.id, 'ligado', metadataLigada());
  await m.semearCredencial(LOJA_A.id, SHOP_X);
  const antes = fotografia(m.env);
  assert.equal((await m.pedir(LOJA_A.id)).estado, 200);
  assert.equal((await m.pedir(LOJA_A.id, { quem: BRUNO })).estado, 404);
  assert.deepEqual(fotografia(m.env), antes);
});

test('a rota está na tabela de rotas, uma só vez e só com GET', () => {
  const entradas = ROTAS_APP.filter((r) => r.padrao === PADRAO);
  assert.deepEqual(entradas.map((r) => r.metodo), ['GET']);
  assert.equal(ROTAS_APP.filter((r) => r.padrao.includes('integracoes')).length, 1);
});

test('nenhum pedido chamou o fetch global nem o console', () => {
  assert.equal(chamadasDeFetch, 0);
  for (const espia of espias) assert.equal(espia.mock.callCount(), 0);
});

// ── documentação ─────────────────────────────────────────────────────────

test('o contrato e o README documentam o endpoint, os estados e o App URL', () => {
  const contrato = lerFonte('../CONTRATO-API.md');
  for (const texto of [
    '/api/lojas/<store>/integracoes', 'nao_ligado', 'ligado', 'desligado', 'reconnect_required',
    'no-store',
  ]) {
    assert.ok(contrato.includes(texto), `CONTRATO-API.md sem «${texto}»`);
  }
  const readme = lerFonte('../README.md');
  for (const texto of ['App URL', 'Partner Dashboard', '/api/shopify/callback', 'MRA-07']) {
    assert.ok(readme.includes(texto), `README.md sem «${texto}»`);
  }
});
