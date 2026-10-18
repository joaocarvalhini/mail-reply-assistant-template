// MRA-04 — o callback do OAuth Shopify (GET /api/shopify/callback): a segunda
// metade do fluxo, ponta a ponta pelo Worker, a partir da rota de instalação
// real (MRA-03), sobre a D1 em memória e com o Access falso local
// (tests/helpers.js). Sem rede: o `fetch` global é substituído por um que conta
// e lança, e a troca do code usa o fetch INJETADO (`buscarShopify`), um falso
// que regista o que lhe pedem e só aceita o URL da troca.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test, { after, before } from 'node:test';
import { fileURLToPath } from 'node:url';

import { ErroCifra, guardarCredencial, keksDeSegredo, lerCredencial } from '../src/cifra.js';
import { responderErro } from '../src/http.js';
import { concluirLigacaoShopify } from '../src/shopify-callback.js';
import {
  NOME_COOKIE_STATE, TTL_STATE_MS, apagarCookieState, hashDoState,
} from '../src/shopify-oauth.js';
import { ROTAS_APP, criarWorker } from '../src/worker.js';
import { d1Memoria } from './d1-memoria.js';
import {
  AGORA, CONFIG_ACCESS, CONFIG_SHOPIFY_TESTE, accessFalso, criarLoja, criarMembership,
  criarUtilizador, keystoreTeste, payloadAccess, queryInstalacaoAssinada,
} from './helpers.js';

const ANA = { sub: 'user-ana', email: 'ana@loja.example' };
const BRUNO = { sub: 'user-bruno', email: 'bruno@outra.example' };
const LOJA_A = { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' };
const LOJA_B = { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' };
const SHOP = 'loja-x.myshopify.com';
const OUTRA_SHOP = 'loja-y.myshopify.com';
const HOST = 'bG9qYS14Lm15c2hvcGlmeS5jb20vYWRtaW4';
const CODE = 'codigo-de-uso-unico-abc123';
const TOKEN = 'shpat_token_secreto_0123456789abcdef';
const REFRESH = 'shprt_refresh_secreto_9876543210';
const CAMINHO_CALLBACK = '/api/shopify/callback';
const URL_TROCA = `https://${SHOP}/admin/oauth/access_token`;

const MSG_HMAC = 'Retorno da Shopify não verificado.';
const MSG_FRESCURA = 'Retorno da Shopify expirado ou sem data válida.';
const MSG_SHOP = 'Shop Shopify inválida.';
const MSG_CODE = 'Retorno da Shopify inválido.';
const MSG_RECUSA_STATE = 'Pedido de instalação Shopify inválido ou expirado.';
const MSG_MEMBERSHIP = 'Loja não encontrada.';
const MSG_TROCA = 'Não foi possível concluir a ligação à Shopify.';
const MSG_CONFLITO = 'Esta loja Shopify já está ligada a outra loja.';

const segundos = (data) => String(Math.floor(data.getTime() / 1000));
const SET_COOKIE = new RegExp(
  `^${NOME_COOKIE_STATE}=([^;]+); Max-Age=300; Path=/; HttpOnly; Secure; SameSite=Lax$`,
);

// Sem rede: qualquer `fetch` global durante a suite é contado e lança.
let chamadasDeFetchGlobal = 0;
let fetchOriginal;
before(() => {
  fetchOriginal = globalThis.fetch;
  globalThis.fetch = () => {
    chamadasDeFetchGlobal += 1;
    throw new Error('fetch global proibido no callback');
  };
});
after(() => {
  globalThis.fetch = fetchOriginal;
});

// O par de chaves do Access falso é caro de gerar: um só para a suite.
const accessCompartilhado = accessFalso();

const respostaJson = (corpo, init) => new Response(JSON.stringify(corpo), init);
const respostaDeToken = (extra = {}) => respostaJson({
  access_token: TOKEN, scope: 'read_orders', ...extra,
});

async function montar({ config = {} } = {}) {
  const access = await accessCompartilhado;
  const relogio = { agora: AGORA };
  const mapaKek = keystoreTeste([1]);

  // A troca do code: o falso regista (url, init) e só aceita um URL da troca de
  // uma shop — qualquer outro URL falha o fluxo, e o teste com ele.
  const troca = { chamadas: [], comportamento: async () => respostaDeToken() };
  const buscarShopify = async (url, init) => {
    troca.chamadas.push({ url, init });
    if (!/^https:\/\/[a-z0-9-]+\.myshopify\.com\/admin\/oauth\/access_token$/.test(url)) {
      throw new Error('fetch para um URL inesperado');
    }
    return troca.comportamento(url, init);
  };

  const worker = criarWorker({
    buscarJwks: access.buscar, relogio: () => relogio.agora, buscarShopify,
  });
  const env = {
    APP_DB: d1Memoria(),
    ACCESS_TEAM_DOMAIN: CONFIG_ACCESS.teamDomain,
    ACCESS_AUD: CONFIG_ACCESS.audience,
    CREDENTIALS_KEKS: JSON.stringify(mapaKek),
    ...CONFIG_SHOPIFY_TESTE,
    ...config,
  };
  const keystore = keksDeSegredo(JSON.stringify(mapaKek));
  await criarUtilizador(env.APP_DB, { id: ANA.sub, email: ANA.email });
  await criarUtilizador(env.APP_DB, { id: BRUNO.sub, email: BRUNO.email });
  await criarLoja(env.APP_DB, LOJA_A);
  await criarLoja(env.APP_DB, LOJA_B);
  await criarMembership(env.APP_DB, { userId: ANA.sub, storeId: LOJA_A.id });
  await criarMembership(env.APP_DB, { userId: BRUNO.sub, storeId: LOJA_B.id });

  const jwt = (quem) => access.assinar(payloadAccess({ ...quem, aud: CONFIG_ACCESS.audience }));

  // A instalação REAL (MRA-03): devolve o state (do Location) e o cookie (do
  // Set-Cookie), tal como o browser os guardaria.
  async function instalar({ loja = LOJA_A.id, quem = ANA, shop = SHOP } = {}) {
    const query = queryInstalacaoAssinada({ host: HOST, shop, timestamp: segundos(relogio.agora) });
    const resposta = await worker.fetch(new Request(
      `https://app.exemplo/api/lojas/${encodeURIComponent(loja)}/shopify/instalar?${query}`,
      { headers: { 'Cf-Access-Jwt-Assertion': await jwt(quem) } },
    ), env);
    assert.equal(resposta.status, 302, 'a instalação falhou');
    return {
      state: new URL(resposta.headers.get('location')).searchParams.get('state'),
      cookie: SET_COOKIE.exec(resposta.headers.get('set-cookie'))[1],
    };
  }

  // A query do callback tal como a Shopify a assinaria; `mods` sobrepõe campos
  // (um valor `undefined` retira o campo) ANTES de assinar.
  function assinada(fluxo, mods = {}, segredo) {
    const campos = {
      code: CODE, host: HOST, shop: SHOP, state: fluxo.state, timestamp: segundos(relogio.agora),
      ...mods,
    };
    for (const [chave, valor] of Object.entries(campos)) if (valor === undefined) delete campos[chave];
    return queryInstalacaoAssinada(campos, segredo);
  }

  // O callback. `cookie: null` é sem header Cookie; `token: null` é sem JWT.
  async function callback(fluxo, {
    quem = ANA, cookie = fluxo.cookie, token, query, mods, metodo = 'GET',
  } = {}) {
    const q = query ?? assinada(fluxo, mods);
    const headers = {};
    const jwtDoPedido = token === null ? null : (token ?? await jwt(quem));
    if (jwtDoPedido !== null) headers['Cf-Access-Jwt-Assertion'] = jwtDoPedido;
    if (cookie !== null) headers.Cookie = `outra=1; ${NOME_COOKIE_STATE}=${cookie}`;
    const resposta = await worker.fetch(new Request(
      `https://app.exemplo${CAMINHO_CALLBACK}?${q}`, { method: metodo, headers },
    ), env);
    const texto = await resposta.text();
    return { resposta, estado: resposta.status, texto, query: q };
  }

  // Instalação + callback.
  async function ligar(opcoes = {}) {
    const fluxo = await instalar(opcoes);
    const r = await callback(fluxo, { quem: opcoes.quem, mods: { shop: opcoes.shop ?? SHOP } });
    return { fluxo, ...r };
  }

  const tokenSera = (valor, extra = {}) => {
    troca.comportamento = async () => respostaDeToken({ access_token: valor, ...extra });
  };

  return { env, relogio, troca, keystore, instalar, callback, ligar, assinada, tokenSera };
}

// ── leitura da D1 ────────────────────────────────────────────────────────

const linhas = (env, sql, ...args) =>
  env.APP_DB.sqlite.prepare(sql).all(...args).map((linha) => ({ ...linha }));
const credenciais = (env) => linhas(env, 'SELECT * FROM store_credentials ORDER BY store_id');
const integracoes = (env) => linhas(env, 'SELECT * FROM integrations ORDER BY store_id');
const estados = (env) => linhas(env, 'SELECT * FROM shopify_oauth_states');
const audit = (env) => linhas(env, 'SELECT * FROM audit_log ORDER BY em, rowid');
const auditDe = (env, acao) => audit(env).filter((l) => l.acao === acao);

// A base inteira, tabela a tabela, à exceção de `users.visto_em`: a única
// escrita que um pedido autenticado faz antes de qualquer rota (o espelho de
// perfil do autenticar()).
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

// ── asserções comuns ─────────────────────────────────────────────────────

// O cookie apagado, a política de referrer e o corpo JSON de mensagem fixa.
function recusaSanitizada(r, estado, mensagem) {
  assert.equal(r.estado, estado, r.texto);
  assert.deepEqual(JSON.parse(r.texto), { ok: false, erro: mensagem });
  assert.equal(r.resposta.headers.get('set-cookie'), apagarCookieState());
  assert.equal(r.resposta.headers.get('referrer-policy'), 'no-referrer');
  assert.equal(r.resposta.headers.get('cache-control'), 'no-store');
  assert.equal(r.resposta.headers.get('location'), null);
}

const comoLida = async (m, loja, provider = 'shopify') => {
  const valor = await lerCredencial(m.env.APP_DB, m.keystore, loja, provider);
  return valor === null ? null : JSON.parse(valor);
};

// ── caminho feliz ────────────────────────────────────────────────────────

test('caminho feliz: install → callback guarda o token cifrado, associa a shop e volta ao wizard', async () => {
  const m = await montar();
  const fluxo = await m.instalar();
  assert.equal(estados(m.env).length, 1);

  const r = await m.callback(fluxo);
  assert.equal(r.estado, 302);
  assert.equal(r.texto, '');
  const location = r.resposta.headers.get('location');
  assert.equal(location, '/lojas/loja-a');
  assert.ok(!location.includes('?') && !location.includes(fluxo.state) && !location.includes(CODE));
  assert.equal(r.resposta.headers.get('set-cookie'), apagarCookieState());
  assert.match(r.resposta.headers.get('set-cookie'), /Max-Age=0/);
  assert.equal(r.resposta.headers.get('cache-control'), 'no-store');
  assert.equal(r.resposta.headers.get('referrer-policy'), 'no-referrer');

  // O state foi consumido.
  assert.equal(estados(m.env).length, 0);

  // A troca: UMA chamada, ao URL exato, sem query, com o corpo certo.
  assert.deepEqual(m.troca.chamadas.map((c) => c.url), [URL_TROCA]);
  const { init } = m.troca.chamadas[0];
  assert.equal(init.method, 'POST');
  assert.equal(init.redirect, 'manual');
  assert.ok(init.signal instanceof AbortSignal);
  assert.deepEqual([...init.body.entries()], [
    ['client_id', CONFIG_SHOPIFY_TESTE.SHOPIFY_CLIENT_ID],
    ['client_secret', CONFIG_SHOPIFY_TESTE.SHOPIFY_CLIENT_SECRET],
    ['code', CODE],
  ]);

  // A credencial: cifrada, só decifrável com a KEK e a loja certas.
  const guardadas = credenciais(m.env);
  assert.equal(guardadas.length, 1);
  assert.equal(guardadas[0].store_id, LOJA_A.id);
  assert.equal(guardadas[0].provider, 'shopify');
  assert.equal(guardadas[0].credential_revision, 1);
  assert.deepEqual(await comoLida(m, LOJA_A.id), {
    access_token: TOKEN, scope: 'read_orders', shop: SHOP,
  });
  for (const [coluna, valor] of Object.entries(guardadas[0])) {
    assert.ok(!String(valor).includes(TOKEN), `plaintext em ${coluna}`);
  }

  // A integração: «ligado» (não afirma que o token foi verificado) e metadata
  // sem o token.
  const integracao = integracoes(m.env);
  assert.equal(integracao.length, 1);
  assert.equal(integracao[0].store_id, LOJA_A.id);
  assert.equal(integracao[0].provider, 'shopify');
  assert.equal(integracao[0].estado, 'ligado');
  assert.equal(integracao[0].atualizado_em, AGORA.toISOString());
  assert.deepEqual(JSON.parse(integracao[0].metadata), {
    shop: SHOP, scopes: ['read_orders'], ligada_em: AGORA.toISOString(),
  });

  // O audit: a ligação, no nome do utilizador, com a shop como alvo.
  const ligadas = auditDe(m.env, 'shopify.ligada');
  assert.equal(ligadas.length, 1);
  assert.equal(ligadas[0].store_id, LOJA_A.id);
  assert.equal(ligadas[0].ator, ANA.sub);
  assert.equal(ligadas[0].alvo, SHOP);
  assert.equal(ligadas[0].antes, null);
  assert.equal(ligadas[0].depois, null);
  assert.equal(auditDe(m.env, 'shopify.ligacao_falhada').length, 0);
  assert.equal(chamadasDeFetchGlobal, 0);
});

test('a resposta com expiração guarda também expires_at e refresh_token, cifrados', async () => {
  const m = await montar();
  m.troca.comportamento = async () => respostaDeToken({
    expires_in: 3600, refresh_token: REFRESH, refresh_token_expires_in: 86400,
  });
  const { estado } = await m.ligar();
  assert.equal(estado, 302);
  assert.deepEqual(await comoLida(m, LOJA_A.id), {
    access_token: TOKEN,
    scope: 'read_orders',
    expires_at: new Date(AGORA.getTime() + 3600_000).toISOString(),
    refresh_token: REFRESH,
    shop: SHOP,
  });
  for (const [coluna, valor] of Object.entries(credenciais(m.env)[0])) {
    assert.ok(!String(valor).includes(REFRESH), `refresh token em claro em ${coluna}`);
  }
  assert.ok(!integracoes(m.env)[0].metadata.includes(REFRESH));
});

test('só a shop assinada conta: parâmetros extra assinados não mudam o URL nem o corpo da troca', async () => {
  const m = await montar();
  const fluxo = await m.instalar();
  const r = await m.callback(fluxo, {
    mods: { redirect_uri: 'https://evil.example/cb', scope: 'write_orders', shop_alvo: 'evil.com' },
  });
  assert.equal(r.estado, 302);
  assert.deepEqual(m.troca.chamadas.map((c) => c.url), [URL_TROCA]);
  assert.deepEqual([...m.troca.chamadas[0].init.body.keys()], ['client_id', 'client_secret', 'code']);
  assert.equal((await comoLida(m, LOJA_A.id)).scope, 'read_orders');
});

// ── replay e concorrência ────────────────────────────────────────────────

test('replay do mesmo callback: recusado, sem segunda chamada de rede nem segunda escrita', async () => {
  const m = await montar();
  const fluxo = await m.instalar();
  assert.equal((await m.callback(fluxo)).estado, 302);
  const depoisDoPrimeiro = fotografia(m.env);

  const replay = await m.callback(fluxo);
  recusaSanitizada(replay, 400, MSG_RECUSA_STATE);
  assert.equal(m.troca.chamadas.length, 1);
  assert.deepEqual(fotografia(m.env), depoisDoPrimeiro);
  assert.equal(credenciais(m.env)[0].credential_revision, 1);
});

test('callbacks concorrentes com o mesmo state: no máximo um grava', async () => {
  const m = await montar();
  const fluxo = await m.instalar();
  const resultados = await Promise.all(Array.from({ length: 5 }, () => m.callback(fluxo)));
  const estadosHttp = resultados.map((r) => r.estado).sort();
  assert.deepEqual(estadosHttp, [302, 400, 400, 400, 400]);
  assert.equal(m.troca.chamadas.length, 1);
  assert.equal(credenciais(m.env).length, 1);
  assert.equal(credenciais(m.env)[0].credential_revision, 1);
  assert.equal(auditDe(m.env, 'shopify.ligada').length, 1);
  assert.equal(estados(m.env).length, 0);
});

// ── recusas antes do passo 6: sem rede, sem credencial, sem escrita ──────

const tsAtual = (m) => Number(segundos(m.relogio.agora));
const viraUltimoCaractere = (texto) => `${texto.slice(0, -1)}${texto.endsWith('0') ? '1' : '0'}`;
const trocarPrimeiro = (texto) => `${texto[0] === 'A' ? 'B' : 'A'}${texto.slice(1)}`;

// [nome, estado, mensagem, preparar(m, fluxo) → opções do callback]
const RECUSAS_ANTES_DO_CONSUMO = [
  ['hmac ausente', 403, MSG_HMAC, (m, f) => {
    const q = m.assinada(f);
    q.delete('hmac');
    return { query: q };
  }],
  ['hmac adulterado', 403, MSG_HMAC, (m, f) => {
    const q = m.assinada(f);
    q.set('hmac', viraUltimoCaractere(q.get('hmac')));
    return { query: q };
  }],
  ['hmac vazio', 403, MSG_HMAC, (m, f) => {
    const q = m.assinada(f);
    q.set('hmac', '');
    return { query: q };
  }],
  ['hmac repetido', 403, MSG_HMAC, (m, f) => {
    const q = m.assinada(f);
    q.append('hmac', q.get('hmac'));
    return { query: q };
  }],
  ['assinado com outro segredo', 403, MSG_HMAC, (m, f) => ({
    query: m.assinada(f, {}, 'outro-client-secret-qualquer'),
  })],
  ['parâmetro alterado depois de assinar', 403, MSG_HMAC, (m, f) => {
    const q = m.assinada(f);
    q.set('code', 'outro-code');
    return { query: q };
  }],
  ['parâmetro acrescentado depois de assinar', 403, MSG_HMAC, (m, f) => {
    const q = m.assinada(f);
    q.append('extra', '1');
    return { query: q };
  }],
  ['parâmetro repetido', 403, MSG_HMAC, (m, f) => {
    const q = m.assinada(f);
    q.append('state', f.state);
    return { query: q };
  }],
  ['timestamp ausente', 403, MSG_FRESCURA, () => ({ mods: { timestamp: undefined } })],
  ['timestamp malformado', 403, MSG_FRESCURA, () => ({ mods: { timestamp: '12abc' } })],
  ['timestamp velho', 403, MSG_FRESCURA, (m) => ({ mods: { timestamp: String(tsAtual(m) - 301) } })],
  ['timestamp futuro', 403, MSG_FRESCURA, (m) => ({ mods: { timestamp: String(tsAtual(m) + 61) } })],
  ['shop ausente', 400, MSG_SHOP, () => ({ mods: { shop: undefined } })],
  ['shop inválida', 400, MSG_SHOP, () => ({ mods: { shop: 'evil.com' } })],
  ['shop como URL', 400, MSG_SHOP, () => ({ mods: { shop: `https://${SHOP}` } })],
  ['shop com subdomínio', 400, MSG_SHOP, () => ({ mods: { shop: `a.${SHOP}` } })],
  ['shop em maiúsculas', 400, MSG_SHOP, () => ({ mods: { shop: SHOP.toUpperCase() } })],
  ['shop diferente da do state', 400, MSG_RECUSA_STATE, () => ({ mods: { shop: OUTRA_SHOP } })],
  ['code ausente', 400, MSG_CODE, () => ({ mods: { code: undefined } })],
  ['code vazio', 400, MSG_CODE, () => ({ mods: { code: '' } })],
  ['code com espaço', 400, MSG_CODE, () => ({ mods: { code: 'abc def' } })],
  ['code demasiado longo', 400, MSG_CODE, () => ({ mods: { code: 'a'.repeat(513) } })],
  ['cookie ausente', 400, MSG_RECUSA_STATE, () => ({ cookie: null })],
  ['cookie adulterado', 400, MSG_RECUSA_STATE, (m, f) => ({ cookie: trocarPrimeiro(f.cookie) })],
  ['cookie truncado', 400, MSG_RECUSA_STATE, (m, f) => ({ cookie: f.cookie.slice(0, 40) })],
  ['cookie expirado', 400, MSG_RECUSA_STATE, (m) => {
    // No instante exato de expiração do cookie; o pedido continua fresco.
    m.relogio.agora = new Date(AGORA.getTime() + TTL_STATE_MS);
    return {};
  }],
  ['cookie de outro utilizador', 400, MSG_RECUSA_STATE, async (m) => ({
    cookie: (await m.instalar({ loja: LOJA_B.id, quem: BRUNO })).cookie,
  })],
  ['cookie de outra loja e utilizador com o state da Ana', 400, MSG_RECUSA_STATE, async (m, f) => {
    const doBruno = await m.instalar({ loja: LOJA_B.id, quem: BRUNO });
    return { cookie: doBruno.cookie, mods: { state: f.state } };
  }],
  ['state de outro fluxo', 400, MSG_RECUSA_STATE, async (m) => {
    const doBruno = await m.instalar({ loja: LOJA_B.id, quem: BRUNO });
    return { mods: { state: doBruno.state } };
  }],
  ['state ausente', 400, MSG_RECUSA_STATE, () => ({ mods: { state: undefined } })],
];

for (const [nome, estado, mensagem, preparar] of RECUSAS_ANTES_DO_CONSUMO) {
  test(`recusa antes de gastar o state — ${nome}: sem rede, sem credencial, sem escrita`, async () => {
    const m = await montar();
    const fluxo = await m.instalar();
    const opcoes = await preparar(m, fluxo);
    const antes = fotografia(m.env);

    const r = await m.callback(fluxo, opcoes);
    recusaSanitizada(r, estado, mensagem);
    assert.equal(m.troca.chamadas.length, 0, 'houve chamada de rede');
    assert.equal(credenciais(m.env).length, 0);
    assert.equal(integracoes(m.env).length, 0);
    assert.deepEqual(fotografia(m.env), antes, 'escreveu na D1');
    assert.ok(estados(m.env).length >= 1, 'a linha do state não está intacta');
    assert.equal(auditDe(m.env, 'shopify.ligacao_falhada').length, 0);
    assert.equal(auditDe(m.env, 'shopify.ligada').length, 0);
  });
}

test('membership revogada entre a instalação e o callback: 404, sem rede, sem credencial', async () => {
  const m = await montar();
  const fluxo = await m.instalar();
  m.env.APP_DB.sqlite.prepare('DELETE FROM memberships WHERE user_id = ? AND store_id = ?')
    .run(ANA.sub, LOJA_A.id);
  const antes = fotografia(m.env);

  const r = await m.callback(fluxo);
  recusaSanitizada(r, 404, MSG_MEMBERSHIP);
  assert.equal(m.troca.chamadas.length, 0);
  assert.equal(credenciais(m.env).length, 0);
  assert.equal(integracoes(m.env).length, 0);
  assert.deepEqual(fotografia(m.env), antes);
  assert.equal(estados(m.env).length, 1); // o state não foi gasto
});

test('sem JWT do Access: 401, cookie apagado, nada é escrito nem pedido', async () => {
  const m = await montar();
  const fluxo = await m.instalar();
  const antes = fotografia(m.env);
  const r = await m.callback(fluxo, { token: null });
  recusaSanitizada(r, 401, 'Autenticação em falta.');
  assert.equal(m.troca.chamadas.length, 0);
  assert.deepEqual(fotografia(m.env), antes);
});

test('só GET: outro método no mesmo caminho não existe', async () => {
  const m = await montar();
  const fluxo = await m.instalar();
  const r = await m.callback(fluxo, { metodo: 'POST' });
  assert.equal(r.estado, 404);
  assert.equal(m.troca.chamadas.length, 0);
});

// ── configuração e KEK ───────────────────────────────────────────────────

test('configuração Shopify em falta ou fraca: 500 genérico, sem rede, sem gastar o state', async () => {
  const generico = await responderErro(new Error('qualquer')).json();
  const variantes = Object.keys(CONFIG_SHOPIFY_TESTE).map((chave) => [`sem ${chave}`, { [chave]: undefined }]);
  variantes.push(
    ['segredo do cookie curto', { SHOPIFY_OAUTH_STATE_SECRET: 'curto-demais' }],
    ['redirect_uri http', { SHOPIFY_REDIRECT_URI: 'http://app.exemplo/cb' }],
  );
  for (const [nome, alteracao] of variantes) {
    const m = await montar();
    const fluxo = await m.instalar();
    Object.assign(m.env, alteracao);
    const antes = fotografia(m.env);
    const r = await m.callback(fluxo);
    recusaSanitizada(r, 500, generico.erro);
    for (const valor of Object.values(CONFIG_SHOPIFY_TESTE)) {
      assert.ok(!r.texto.includes(valor), `${nome}: o corpo revela configuração`);
    }
    assert.equal(m.troca.chamadas.length, 0, nome);
    assert.deepEqual(fotografia(m.env), antes, nome);
    assert.equal(estados(m.env).length, 1, nome);
  }
});

test('KEK em falta ou inválida: 500 genérico, sem rede, state não consumido, cookie apagado', async () => {
  const generico = await responderErro(new Error('qualquer')).json();
  const kekCurta = JSON.stringify({ 1: btoa('curta') });
  const variantes = [
    ['sem CREDENTIALS_KEKS', undefined],
    ['vazio', ''],
    ['JSON inválido', '{isto não é json'],
    ['objeto vazio', '{}'],
    ['null', 'null'],
    ['KEK de tamanho errado', kekCurta],
    ['KEK que não é base64', JSON.stringify({ 1: '***' })],
    ['versão inválida', JSON.stringify({ zero: keystoreTeste([1])[1] })],
  ];
  for (const [nome, valor] of variantes) {
    const m = await montar();
    const fluxo = await m.instalar();
    m.env.CREDENTIALS_KEKS = valor;
    const antes = fotografia(m.env);
    const r = await m.callback(fluxo);
    recusaSanitizada(r, 500, generico.erro);
    assert.ok(!r.texto.includes('Keystore'), `${nome}: mensagem do keystore`);
    assert.equal(m.troca.chamadas.length, 0, nome);
    assert.equal(credenciais(m.env).length, 0, nome);
    assert.deepEqual(fotografia(m.env), antes, nome);
    assert.equal(estados(m.env).length, 1, nome); // o state não foi gasto
  }
});

// ── falhas da troca: o state já está gasto ───────────────────────────────

const FALHAS_DA_TROCA = [
  ['HTTP 400', () => respostaJson({ error: 'invalid_request' }, { status: 400 }), 'troca_http'],
  ['HTTP 500', () => new Response('boom', { status: 500 }), 'troca_http'],
  ['JSON inválido', () => new Response('isto não é json'), 'resposta_json_invalido'],
  ['sem access_token', () => respostaJson({ scope: 'read_orders' }), 'sem_access_token'],
  ['access_token vazio', () => respostaJson({ access_token: '', scope: 'read_orders' }), 'sem_access_token'],
  ['scope sem read_orders', () => respostaJson({ access_token: TOKEN, scope: 'write_orders' }), 'scope_sem_read_orders'],
  ['scope com extra', () => respostaJson({ access_token: TOKEN, scope: 'read_orders,write_orders' }), 'scope_extra'],
  ['redirect', () => new Response(null, { status: 302, headers: { Location: 'https://evil.example/' } }), 'troca_http'],
  ['resposta enorme', () => respostaJson({
    access_token: TOKEN, scope: 'read_orders', lixo: 'x'.repeat(20 * 1024),
  }), 'resposta_ilegivel_ou_grande'],
  ['timeout', () => { throw Object.assign(new Error('timeout'), { name: 'TimeoutError' }); }, 'troca_timeout'],
  ['erro de rede', () => { throw new TypeError('fetch failed'); }, 'troca_rede'],
  ['expiração malformada', () => respostaDeToken({ expires_in: 'amanhã', refresh_token: REFRESH }), 'expiracao_invalida'],
  ['campo desconhecido', () => respostaDeToken({ associated_user: { id: 1 } }), 'resposta_chaves_desconhecidas'],
];

for (const [nome, comportamento, motivo] of FALHAS_DA_TROCA) {
  test(`troca falha (${nome}): falha fechada, nada guardado, state gasto, cookie apagado`, async () => {
    const m = await montar();
    m.troca.comportamento = async () => comportamento();
    const fluxo = await m.instalar();

    const r = await m.callback(fluxo);
    recusaSanitizada(r, 502, MSG_TROCA);
    assert.equal(m.troca.chamadas.length, 1);
    assert.equal(credenciais(m.env).length, 0);
    assert.equal(integracoes(m.env).length, 0);
    assert.equal(estados(m.env).length, 0, 'o state devia estar gasto');
    for (const segredo of [TOKEN, REFRESH, CODE, fluxo.state, fluxo.cookie]) {
      assert.ok(!r.texto.includes(segredo));
    }

    // O audit: a falha, com o código do motivo e mais nada.
    const falhas = auditDe(m.env, 'shopify.ligacao_falhada');
    assert.equal(falhas.length, 1);
    assert.equal(falhas[0].store_id, LOJA_A.id);
    assert.equal(falhas[0].ator, ANA.sub);
    assert.equal(falhas[0].alvo, SHOP);
    assert.deepEqual(JSON.parse(falhas[0].depois), { motivo });
    assert.equal(auditDe(m.env, 'shopify.ligada').length, 0);

    // Gasto é gasto: repetir o callback é recusado, sem nova chamada de rede.
    m.troca.comportamento = async () => respostaDeToken();
    recusaSanitizada(await m.callback(fluxo), 400, MSG_RECUSA_STATE);
    assert.equal(m.troca.chamadas.length, 1);
    assert.equal(credenciais(m.env).length, 0);
  });
}

test('a troca que falha não toca na credencial anterior da loja', async () => {
  const m = await montar();
  m.tokenSera('token-anterior-da-loja');
  assert.equal((await m.ligar()).estado, 302);
  const antes = { cred: credenciais(m.env), integ: integracoes(m.env) };

  m.troca.comportamento = async () => respostaJson({ access_token: TOKEN, scope: 'read_orders,write_orders' });
  recusaSanitizada((await m.ligar()), 502, MSG_TROCA);
  assert.deepEqual(credenciais(m.env), antes.cred);
  assert.deepEqual(integracoes(m.env), antes.integ);
  assert.equal((await comoLida(m, LOJA_A.id)).access_token, 'token-anterior-da-loja');
});

// ── isolamento: uma shop, uma loja ───────────────────────────────────────

test('shop já ligada a outra loja: 409 pela pré-verificação, sem rede e sem gastar o state', async () => {
  const m = await montar();
  m.tokenSera('token-da-loja-a');
  assert.equal((await m.ligar({ shop: OUTRA_SHOP })).estado, 302); // A → loja-y
  m.tokenSera('token-da-loja-b');
  assert.equal((await m.ligar({ loja: LOJA_B.id, quem: BRUNO, shop: SHOP })).estado, 302); // B → loja-x
  const chamadasAntes = m.troca.chamadas.length;

  // A Ana tenta ligar a loja A à loja-x, que é da B.
  const fluxo = await m.instalar({ shop: SHOP });
  const antes = fotografia(m.env);
  const r = await m.callback(fluxo);
  recusaSanitizada(r, 409, MSG_CONFLITO);
  assert.equal(m.troca.chamadas.length, chamadasAntes);
  assert.deepEqual(fotografia(m.env), antes, 'a recusa escreveu na D1');
  assert.equal(estados(m.env).length, 1);
  assert.equal((await comoLida(m, LOJA_A.id)).shop, OUTRA_SHOP);
  assert.equal((await comoLida(m, LOJA_B.id)).shop, SHOP);
  assert.equal((await comoLida(m, LOJA_B.id)).access_token, 'token-da-loja-b');
});

test('shop ligada a outra loja DURANTE a troca: 409 pela guarda do batch, sem escrita nenhuma', async () => {
  const m = await montar();
  m.tokenSera('token-da-loja-a');
  assert.equal((await m.ligar({ shop: OUTRA_SHOP })).estado, 302); // A → loja-y
  const anteriorDeA = {
    cred: credenciais(m.env).filter((c) => c.store_id === LOJA_A.id),
    integ: integracoes(m.env).filter((i) => i.store_id === LOJA_A.id),
  };
  const ligadasAntes = auditDe(m.env, 'shopify.ligada').length;

  const fluxo = await m.instalar({ shop: SHOP });
  // A corrida: enquanto a troca está em curso, a loja B liga-se à loja-x.
  m.troca.comportamento = async () => {
    await m.env.APP_DB.prepare(
      `INSERT INTO integrations (store_id, provider, estado, metadata, atualizado_em)
       VALUES (?, 'shopify', 'ligado', ?, ?)`,
    ).bind(LOJA_B.id, JSON.stringify({ shop: SHOP, scopes: ['read_orders'], ligada_em: 'x' }),
      AGORA.toISOString()).run();
    await guardarCredencial(m.env.APP_DB, m.keystore, {
      storeId: LOJA_B.id, provider: 'shopify',
      valor: JSON.stringify({ access_token: 'token-concorrente-da-b', scope: 'read_orders', shop: SHOP }),
    });
    return respostaDeToken();
  };
  const chamadasAntes = m.troca.chamadas.length;

  const r = await m.callback(fluxo);
  recusaSanitizada(r, 409, MSG_CONFLITO);
  assert.equal(m.troca.chamadas.length, chamadasAntes + 1);

  // A loja A: credencial e integração anteriores, byte a byte iguais.
  assert.deepEqual(credenciais(m.env).filter((c) => c.store_id === LOJA_A.id), anteriorDeA.cred);
  assert.deepEqual(integracoes(m.env).filter((i) => i.store_id === LOJA_A.id), anteriorDeA.integ);
  assert.equal((await comoLida(m, LOJA_A.id)).shop, OUTRA_SHOP);
  // A loja B: a ligação concorrente intacta.
  assert.equal((await comoLida(m, LOJA_B.id)).access_token, 'token-concorrente-da-b');
  assert.equal(JSON.parse(integracoes(m.env).find((i) => i.store_id === LOJA_B.id).metadata).shop, SHOP);
  // Nenhum «ligada» novo; a falha ficou registada, com o state já gasto.
  assert.equal(auditDe(m.env, 'shopify.ligada').length, ligadasAntes);
  const falhas = auditDe(m.env, 'shopify.ligacao_falhada');
  assert.equal(falhas.length, 1);
  assert.deepEqual(JSON.parse(falhas[0].depois), { motivo: 'shop_ligada_a_outra_loja' });
  assert.equal(estados(m.env).length, 0);
  assert.ok(!JSON.stringify(audit(m.env)).includes('token-'));
});

test('duas lojas, a mesma shop, callbacks concorrentes: exatamente um 302 e um 409, sem rasto da perdedora', async () => {
  const m = await montar();
  m.tokenSera('token-do-fluxo');
  const fluxoA = await m.instalar({ loja: LOJA_A.id, quem: ANA, shop: SHOP });
  const fluxoB = await m.instalar({ loja: LOJA_B.id, quem: BRUNO, shop: SHOP });

  // A D1 serializa os batches; o adaptador em memória não é reentrante (um
  // segundo BEGIN a meio de outro batch), como assume o ledger.test.js. A fila
  // dá-lhe a ordem da D1, sem tocar no adaptador.
  const base = m.env.APP_DB;
  let fila = Promise.resolve();
  m.env.APP_DB = {
    ...base,
    batch(statements) {
      const vez = fila.then(() => base.batch(statements));
      fila = vez.catch(() => {});
      return vez;
    },
  };

  // Barreira na troca: nenhuma das duas escreve antes de ambas terem passado a
  // pré-verificação e gasto o seu state.
  let chegadas = 0;
  let soltar;
  const porta = new Promise((resolver) => { soltar = resolver; });
  m.troca.comportamento = async () => {
    chegadas += 1;
    if (chegadas === 2) soltar();
    await porta;
    return respostaDeToken();
  };

  const [ra, rb] = await Promise.all([
    m.callback(fluxoA, { quem: ANA }),
    m.callback(fluxoB, { quem: BRUNO }),
  ]);
  assert.deepEqual([ra.estado, rb.estado].sort(), [302, 409]);
  assert.equal(m.troca.chamadas.length, 2, 'as duas passaram a pré-verificação');
  const [vencedora, perdedora, rPerdedora] = ra.estado === 302
    ? [LOJA_A.id, LOJA_B.id, rb] : [LOJA_B.id, LOJA_A.id, ra];
  recusaSanitizada(rPerdedora, 409, MSG_CONFLITO);

  // Só a vencedora deixa rasto.
  assert.deepEqual(integracoes(m.env).map((i) => i.store_id), [vencedora]);
  assert.equal(JSON.parse(integracoes(m.env)[0].metadata).shop, SHOP);
  assert.deepEqual(credenciais(m.env).map((c) => c.store_id), [vencedora]);
  assert.equal((await comoLida(m, vencedora)).shop, SHOP);
  assert.equal(await lerCredencial(m.env.APP_DB, m.keystore, perdedora, 'shopify'), null);
  const ligadas = auditDe(m.env, 'shopify.ligada');
  assert.deepEqual(ligadas.map((l) => l.store_id), [vencedora]);
  const falhas = auditDe(m.env, 'shopify.ligacao_falhada');
  assert.deepEqual(falhas.map((l) => l.store_id), [perdedora]);
  assert.deepEqual(JSON.parse(falhas[0].depois), { motivo: 'shop_ligada_a_outra_loja' });
  assert.equal(estados(m.env).length, 0);
});

// O índice único da 0008 é a autoridade: quando a guarda não filtra, a violação
// dentro do batch é o MESMO 409 e o batch inteiro faz rollback. Nunca expõe o
// erro da base de dados.
const ERROS_UNIQUE_DA_SHOP = [
  ['na própria mensagem', () => new Error(
    "D1_ERROR: UNIQUE constraint failed: index 'idx_integrations_shopify_shop': SQLITE_CONSTRAINT",
  )],
  ['na cause', () => new Error('D1_ERROR: Failed query', {
    cause: new Error(
      "UNIQUE constraint failed: index 'idx_integrations_shopify_shop': SQLITE_CONSTRAINT",
    ),
  })],
];

for (const [onde, criarErro] of ERROS_UNIQUE_DA_SHOP) {
  test(`a violação do índice da shop (${onde}) dá o 409 fixo, apaga o cookie e não mostra o erro`, async () => {
    const m = await montar();
    const fluxo = await m.instalar({ shop: SHOP });
    m.env.APP_DB = { ...m.env.APP_DB, async batch() { throw criarErro(); } };

    const r = await m.callback(fluxo);
    recusaSanitizada(r, 409, MSG_CONFLITO);
    for (const proibido of ['UNIQUE', 'SQLITE', 'constraint', 'idx_integrations_shopify_shop', 'D1_ERROR']) {
      assert.ok(!r.texto.includes(proibido), `a resposta mostra ${proibido}`);
    }
    assert.equal(credenciais(m.env).length, 0);
    assert.equal(integracoes(m.env).length, 0);
    assert.equal(auditDe(m.env, 'shopify.ligada').length, 0);
    const falhas = auditDe(m.env, 'shopify.ligacao_falhada');
    assert.equal(falhas.length, 1);
    assert.deepEqual(JSON.parse(falhas[0].depois), { motivo: 'shop_ligada_a_outra_loja' });
    assert.ok(!JSON.stringify(audit(m.env)).includes('UNIQUE'));
    assert.equal(estados(m.env).length, 0);
  });
}

test('um UNIQUE de outra tabela ou índice não é o conflito da shop: 500 genérico, cookie apagado', async () => {
  const m = await montar();
  const fluxo = await m.instalar({ shop: SHOP });
  m.env.APP_DB = {
    ...m.env.APP_DB,
    async batch() { throw new Error('D1_ERROR: UNIQUE constraint failed: audit_log.id: SQLITE_CONSTRAINT'); },
  };

  const r = await m.callback(fluxo);
  recusaSanitizada(r, 500, 'Não foi possível concluir o pedido.');
  assert.ok(!r.texto.includes('UNIQUE') && !r.texto.includes('audit_log'));
  assert.equal(auditDe(m.env, 'shopify.ligada').length, 0);
  assert.equal(credenciais(m.env).length, 0);
});

// O índice REAL, com a pré-verificação e as três guardas desligadas por
// reescrita do SQL: o que sobra é só o motor da base de dados.
const CASOS_INDICE_SEM_GUARDA = [
  ['A sem ligação anterior (INSERT)', null],
  ['A ligada a OUTRA_SHOP (DO UPDATE)', OUTRA_SHOP],
];

for (const [nome, shopAnteriorDeA] of CASOS_INDICE_SEM_GUARDA) {
  test(`o índice único recusa com a guarda contornada — ${nome}: 409 fixo, nada de A muda, B intacta`, async () => {
    const m = await montar();
    m.tokenSera('token-da-loja-b');
    assert.equal((await m.ligar({ loja: LOJA_B.id, quem: BRUNO, shop: SHOP })).estado, 302); // B → loja-x
    if (shopAnteriorDeA) {
      m.tokenSera('token-da-loja-a');
      assert.equal((await m.ligar({ shop: shopAnteriorDeA })).estado, 302);
    }
    const fluxo = await m.instalar({ shop: SHOP }); // A tenta a loja-x, que é da B
    const antes = { cred: credenciais(m.env), integ: integracoes(m.env) };
    const ligadasAntes = auditDe(m.env, 'shopify.ligada').length;

    const base = m.env.APP_DB;
    let trocas = 0;
    let erroDoBatch = null;
    m.env.APP_DB = {
      ...base,
      prepare(sql) {
        const sem = sql.replace(
          "WHERE provider = 'shopify' AND store_id <> ?",
          "WHERE 0 AND provider = 'shopify' AND store_id <> ?",
        );
        if (sem !== sql) trocas += 1;
        return base.prepare(sem);
      },
      async batch(statements) {
        try {
          return await base.batch(statements);
        } catch (falha) {
          erroDoBatch = falha;
          throw falha;
        }
      },
    };

    m.tokenSera('token-que-nao-fica');
    const r = await m.callback(fluxo);
    assert.equal(trocas, 4, 'pré-verificação + três guardas');
    assert.match(String(erroDoBatch?.message), /UNIQUE constraint failed: index 'idx_integrations_shopify_shop'/);
    recusaSanitizada(r, 409, MSG_CONFLITO);
    for (const proibido of ['UNIQUE', 'SQLITE', 'constraint', 'idx_integrations_shopify_shop']) {
      assert.ok(!r.texto.includes(proibido), `a resposta mostra ${proibido}`);
    }

    // Rollback do batch inteiro: A e B byte a byte iguais, nenhum «ligada» novo.
    assert.deepEqual(credenciais(m.env), antes.cred);
    assert.deepEqual(integracoes(m.env), antes.integ);
    assert.equal((await comoLida(m, LOJA_B.id)).access_token, 'token-da-loja-b');
    assert.equal(auditDe(m.env, 'shopify.ligada').length, ligadasAntes);
    const falhas = auditDe(m.env, 'shopify.ligacao_falhada');
    assert.equal(falhas.length, 1);
    assert.deepEqual(JSON.parse(falhas[0].depois), { motivo: 'shop_ligada_a_outra_loja' });
    assert.equal(estados(m.env).length, 0);
  });
}

// ── membership revogada DURANTE a troca (FIX-CP1) ────────────────────────
//
// A membership é lida antes da troca de rede (passo 5) e a rede é assíncrona:
// a guarda do batch tem de a confirmar outra vez, dentro da transação.

const revogarMembership = (env, userId = ANA.sub, storeId = LOJA_A.id) => {
  env.APP_DB.sqlite.prepare('DELETE FROM memberships WHERE user_id = ? AND store_id = ?')
    .run(userId, storeId);
};

// O que a membership revogada tem de deixar para trás: nada. `auditAntes` é o
// audit de antes do callback (a instalação inclusive).
function semRastoDaLigacao(m, r, fluxo, auditAntes) {
  recusaSanitizada(r, 404, MSG_MEMBERSHIP);
  assert.equal(estados(m.env).length, 0, 'o state devia estar gasto');
  assert.deepEqual(audit(m.env), auditAntes, 'o callback deixou audit');
  assert.equal(auditDe(m.env, 'shopify.ligacao_falhada').length, 0);
  const visivel = JSON.stringify([r.texto, audit(m.env), credenciais(m.env), integracoes(m.env)]);
  for (const segredo of [TOKEN, CODE, fluxo.state, fluxo.cookie]) {
    assert.ok(!visivel.includes(segredo), 'um segredo ficou na resposta, no audit ou na base');
  }
}

test('membership revogada DURANTE a troca: 404, nada gravado, state gasto, cookie apagado', async () => {
  const m = await montar();
  const fluxo = await m.instalar();
  const auditAntes = audit(m.env);
  m.troca.comportamento = async () => {
    revogarMembership(m.env);
    return respostaDeToken();
  };

  const r = await m.callback(fluxo);
  assert.equal(m.troca.chamadas.length, 1);
  assert.equal(credenciais(m.env).length, 0);
  assert.equal(integracoes(m.env).length, 0);
  semRastoDaLigacao(m, r, fluxo, auditAntes);
  assert.equal(r.resposta.headers.get('location'), null);

  // Gasto é gasto: repetir o callback é recusado, sem nova chamada de rede.
  recusaSanitizada(await m.callback(fluxo), 404, MSG_MEMBERSHIP);
  assert.equal(m.troca.chamadas.length, 1);
});

test('membership revogada no último instante antes do batch: 404, nada gravado', async () => {
  const m = await montar();
  const fluxo = await m.instalar();
  const auditAntes = audit(m.env);
  const base = m.env.APP_DB;
  m.env.APP_DB = {
    ...base,
    async batch(statements) {
      revogarMembership(m.env);
      return base.batch(statements);
    },
  };

  const r = await m.callback(fluxo);
  assert.equal(m.troca.chamadas.length, 1);
  assert.equal(credenciais(m.env).length, 0);
  assert.equal(integracoes(m.env).length, 0);
  semRastoDaLigacao(m, r, fluxo, auditAntes);
});

test('a membership revogada é 404 com o motivo membership_revogada só em erro.motivo', async () => {
  const m = await montar();
  const fluxo = await m.instalar();
  const params = m.assinada(fluxo);
  await assert.rejects(
    concluirLigacaoShopify(m.env, {
      params,
      cabecalhoCookie: `${NOME_COOKIE_STATE}=${fluxo.cookie}`,
      identidade: { id: ANA.sub },
      agora: m.relogio.agora,
      buscar: async () => {
        revogarMembership(m.env);
        return respostaDeToken();
      },
    }),
    (erro) => {
      assert.equal(erro.estado, 404);
      assert.equal(erro.message, MSG_MEMBERSHIP);
      assert.equal(erro.motivo, 'membership_revogada');
      return true;
    },
  );
  assert.equal(credenciais(m.env).length, 0);
});

test('reconnect com a membership revogada durante a troca: a ligação anterior fica byte a byte igual', async () => {
  const m = await montar();
  m.tokenSera('token-anterior');
  assert.equal((await m.ligar({ shop: OUTRA_SHOP })).estado, 302);
  const antes = { cred: credenciais(m.env), integ: integracoes(m.env) };

  const fluxo = await m.instalar({ shop: SHOP });
  const auditAntes = audit(m.env);
  m.troca.comportamento = async () => {
    revogarMembership(m.env);
    return respostaDeToken();
  };
  const r = await m.callback(fluxo);

  semRastoDaLigacao(m, r, fluxo, auditAntes);
  assert.deepEqual(credenciais(m.env), antes.cred);
  assert.deepEqual(integracoes(m.env), antes.integ);
  assert.equal((await comoLida(m, LOJA_A.id)).access_token, 'token-anterior');
  assert.equal(auditDe(m.env, 'shopify.ligada').length, 1);
});

test('shop tomada pela loja B E membership da A revogada durante a troca: ganha o 404, sem audit de falha', async () => {
  const m = await montar();
  const fluxo = await m.instalar({ shop: SHOP });
  const auditAntes = audit(m.env);
  m.troca.comportamento = async () => {
    await m.env.APP_DB.prepare(
      `INSERT INTO integrations (store_id, provider, estado, metadata, atualizado_em)
       VALUES (?, 'shopify', 'ligado', ?, ?)`,
    ).bind(LOJA_B.id, JSON.stringify({ shop: SHOP, scopes: ['read_orders'], ligada_em: 'x' }),
      AGORA.toISOString()).run();
    revogarMembership(m.env);
    return respostaDeToken();
  };

  const r = await m.callback(fluxo);
  recusaSanitizada(r, 404, MSG_MEMBERSHIP);
  assert.deepEqual(audit(m.env), auditAntes, 'a ordem decidida: sem audit de falha');
  assert.deepEqual(integracoes(m.env).map((i) => i.store_id), [LOJA_B.id]);
  assert.equal(credenciais(m.env).length, 0);
  assert.equal(estados(m.env).length, 0);
  assert.ok(!r.texto.includes('outra loja'), 'a resposta revela que a shop é de outra loja');
});

test('isolamento A/B: revogar a Ana em A durante a troca não toca na loja B, e o Bruno liga a seguir', async () => {
  const m = await montar();
  m.tokenSera('token-da-loja-b');
  assert.equal((await m.ligar({ loja: LOJA_B.id, quem: BRUNO, shop: OUTRA_SHOP })).estado, 302);
  const deB = {
    cred: credenciais(m.env).filter((c) => c.store_id === LOJA_B.id),
    integ: integracoes(m.env).filter((i) => i.store_id === LOJA_B.id),
  };

  const fluxo = await m.instalar({ shop: SHOP });
  const auditAntes = audit(m.env);
  m.troca.comportamento = async () => {
    revogarMembership(m.env);
    return respostaDeToken();
  };
  const r = await m.callback(fluxo);
  semRastoDaLigacao(m, r, fluxo, auditAntes);
  assert.deepEqual(credenciais(m.env), deB.cred);
  assert.deepEqual(integracoes(m.env), deB.integ);
  assert.equal(await lerCredencial(m.env.APP_DB, m.keystore, LOJA_A.id, 'shopify'), null);

  // O Bruno conclui o seu fluxo na loja B.
  m.tokenSera('token-novo-da-loja-b');
  assert.equal((await m.ligar({ loja: LOJA_B.id, quem: BRUNO, shop: OUTRA_SHOP })).estado, 302);
  assert.equal((await comoLida(m, LOJA_B.id)).access_token, 'token-novo-da-loja-b');
  assert.equal(await lerCredencial(m.env.APP_DB, m.keystore, LOJA_A.id, 'shopify'), null);
});

// ── reconnect ────────────────────────────────────────────────────────────

test('reconnect da mesma loja: substitui a credencial e a metadata, sobe credential_revision e liberta a shop', async () => {
  const m = await montar();

  m.tokenSera('token-1');
  assert.equal((await m.ligar({ shop: SHOP })).estado, 302);
  assert.equal(credenciais(m.env)[0].credential_revision, 1);

  // Mesma loja, mesma shop: a credencial é substituída.
  m.tokenSera('token-2');
  assert.equal((await m.ligar({ shop: SHOP })).estado, 302);
  assert.equal(credenciais(m.env).length, 1);
  assert.equal(credenciais(m.env)[0].credential_revision, 2);
  assert.equal((await comoLida(m, LOJA_A.id)).access_token, 'token-2');
  assert.equal(integracoes(m.env).length, 1);

  // Mesma loja, OUTRA shop, mais tarde: credencial e metadata substituídas.
  m.relogio.agora = new Date(AGORA.getTime() + 10_000);
  m.tokenSera('token-3');
  assert.equal((await m.ligar({ shop: OUTRA_SHOP })).estado, 302);
  assert.equal(credenciais(m.env).length, 1);
  assert.equal(credenciais(m.env)[0].credential_revision, 3);
  assert.deepEqual(await comoLida(m, LOJA_A.id), {
    access_token: 'token-3', scope: 'read_orders', shop: OUTRA_SHOP,
  });
  assert.equal(integracoes(m.env).length, 1);
  assert.equal(integracoes(m.env)[0].estado, 'ligado');
  assert.deepEqual(JSON.parse(integracoes(m.env)[0].metadata), {
    shop: OUTRA_SHOP, scopes: ['read_orders'], ligada_em: m.relogio.agora.toISOString(),
  });
  assert.equal(auditDe(m.env, 'shopify.ligada').length, 3);

  // A shop anterior ficou livre: a loja B pode ligá-la agora.
  m.tokenSera('token-da-b');
  assert.equal((await m.ligar({ loja: LOJA_B.id, quem: BRUNO, shop: SHOP })).estado, 302);
  assert.equal(credenciais(m.env).length, 2);
  assert.equal((await comoLida(m, LOJA_B.id)).shop, SHOP);
  assert.equal((await comoLida(m, LOJA_A.id)).shop, OUTRA_SHOP);

  // E a loja A já não pode tomar a shop da B.
  m.tokenSera('token-4');
  recusaSanitizada(await m.ligar({ shop: SHOP }), 409, MSG_CONFLITO);
  assert.equal((await comoLida(m, LOJA_A.id)).access_token, 'token-3');
});

test('isolamento A/B: a credencial da loja A não se decifra com o store_id da B nem com outra KEK', async () => {
  const m = await montar();
  assert.equal((await m.ligar({ shop: SHOP })).estado, 302);
  assert.equal(await lerCredencial(m.env.APP_DB, m.keystore, LOJA_B.id, 'shopify'), null);

  // O ataque: copiar a linha da loja A para a loja B.
  await m.env.APP_DB.prepare(
    `INSERT INTO store_credentials
       (id, store_id, provider, ciphertext, iv, wrapped_dek, wrapped_dek_iv,
        kek_version, credential_revision, criado_em, atualizado_em)
     SELECT 'copia', ?, provider, ciphertext, iv, wrapped_dek, wrapped_dek_iv,
            kek_version, credential_revision, criado_em, atualizado_em
     FROM store_credentials WHERE store_id = ?`,
  ).bind(LOJA_B.id, LOJA_A.id).run();
  await assert.rejects(lerCredencial(m.env.APP_DB, m.keystore, LOJA_B.id, 'shopify'), ErroCifra);
  assert.equal((await comoLida(m, LOJA_A.id)).access_token, TOKEN);

  const outraKek = keksDeSegredo(JSON.stringify(keystoreTeste([1])));
  await assert.rejects(lerCredencial(m.env.APP_DB, outraKek, LOJA_A.id, 'shopify'), ErroCifra);
});

// ── nenhum segredo sai do fluxo ──────────────────────────────────────────

test('token, code, state, hmac, cookie e segredos não aparecem em audit, metadata, respostas nem consola', async () => {
  const capturado = [];
  const consolaOriginal = {};
  for (const nivel of ['log', 'info', 'warn', 'error', 'debug', 'trace']) {
    consolaOriginal[nivel] = console[nivel];
    console[nivel] = (...args) => capturado.push(args);
  }
  try {
    const m = await montar();
    m.troca.comportamento = async () => respostaDeToken({
      expires_in: 3600, refresh_token: REFRESH,
    });
    const respostas = [];
    const segredos = [TOKEN, REFRESH, CODE, CONFIG_SHOPIFY_TESTE.SHOPIFY_CLIENT_SECRET,
      CONFIG_SHOPIFY_TESTE.SHOPIFY_OAUTH_STATE_SECRET];

    // Sucesso (loja A).
    const fluxoA = await m.instalar();
    const sucesso = await m.callback(fluxoA);
    assert.equal(sucesso.estado, 302);
    respostas.push(sucesso);
    segredos.push(fluxoA.state, fluxoA.cookie, sucesso.query.get('hmac'), await hashDoState(fluxoA.state));

    // Falha da troca (loja B), recusa de hmac e replay.
    m.troca.comportamento = async () => respostaJson({ access_token: TOKEN, scope: 'read_orders,write_orders' });
    const fluxoB = await m.instalar({ loja: LOJA_B.id, quem: BRUNO, shop: OUTRA_SHOP });
    const falhada = await m.callback(fluxoB, { quem: BRUNO, mods: { shop: OUTRA_SHOP } });
    assert.equal(falhada.estado, 502);
    respostas.push(falhada);
    segredos.push(fluxoB.state, fluxoB.cookie, falhada.query.get('hmac'));
    const adulterada = m.assinada(fluxoB, { shop: OUTRA_SHOP });
    adulterada.set('hmac', viraUltimoCaractere(adulterada.get('hmac')));
    respostas.push(await m.callback(fluxoB, { quem: BRUNO, query: adulterada }));
    respostas.push(await m.callback(fluxoA));

    for (const r of respostas) {
      const cabecalhos = [...r.resposta.headers.entries()]
        .filter(([nome]) => nome !== 'set-cookie');
      const visivel = JSON.stringify([r.texto, cabecalhos]);
      for (const segredo of segredos) {
        assert.ok(!visivel.includes(segredo), 'um segredo saiu numa resposta');
      }
      const cookie = r.resposta.headers.get('set-cookie');
      assert.ok(cookie === null || cookie === apagarCookieState());
    }
    const guardado = JSON.stringify([audit(m.env), integracoes(m.env)]);
    for (const segredo of segredos) {
      assert.ok(!guardado.includes(segredo), 'um segredo ficou no audit_log ou na metadata');
    }
    // Nem o token está em claro em nenhuma coluna das credenciais.
    for (const credencial of credenciais(m.env)) {
      for (const valor of Object.values(credencial)) {
        assert.ok(!String(valor).includes(TOKEN) && !String(valor).includes(REFRESH));
      }
    }
  } finally {
    Object.assign(console, consolaOriginal);
  }
  assert.deepEqual(capturado, [], 'o callback escreveu na consola');
});

// ── a rota, o contrato e os módulos ──────────────────────────────────────

test('a rota está na tabela, uma só vez, e o caminho é o do SHOPIFY_REDIRECT_URI', () => {
  assert.equal(ROTAS_APP.filter((r) => r.padrao === CAMINHO_CALLBACK).length, 1);
  assert.ok(ROTAS_APP.some((r) => r.metodo === 'GET' && r.padrao === CAMINHO_CALLBACK));
  assert.ok(!ROTAS_APP.some((r) => r.padrao === CAMINHO_CALLBACK && r.metodo !== 'GET'));
  assert.ok(!CAMINHO_CALLBACK.includes(':id'), 'o callback não tem :id: a loja vem do cookie');
  assert.equal(new URL(CONFIG_SHOPIFY_TESTE.SHOPIFY_REDIRECT_URI).pathname, CAMINHO_CALLBACK);
});

test('CONTRATO-API e README documentam o redirect, a forma do valor, os erros e o deploy', () => {
  const ler = (relativo) => readFileSync(fileURLToPath(new URL(relativo, import.meta.url)), 'utf8');
  for (const [nome, doc] of [['CONTRATO-API.md', ler('../CONTRATO-API.md')], ['README.md', ler('../README.md')]]) {
    assert.ok(doc.includes('https://app.<dominio>/api/shopify/callback'), `${nome}: redirect URL`);
    assert.ok(doc.includes('CREDENTIALS_KEKS'), `${nome}: CREDENTIALS_KEKS`);
    assert.ok(doc.includes('/api/shopify/callback'), `${nome}: rota`);
  }
  const contrato = ler('../CONTRATO-API.md');
  for (const termo of ['access_token', 'refresh_token', 'expires_at', 'credential_revision',
    'shopify.ligada', 'shopify.ligacao_falhada', 'read_orders', '409', '502']) {
    assert.ok(contrato.includes(termo), `CONTRATO-API.md: ${termo}`);
  }
});

test('os módulos do callback não têm console, fetch global nem Date.now', () => {
  const ler = (relativo) => readFileSync(fileURLToPath(new URL(relativo, import.meta.url)), 'utf8')
    .split(/\r?\n/).map((linha) => linha.replace(/\/\/.*$/, '')).join('\n');
  const worker = ler('../src/worker.js');
  const inicio = worker.indexOf('async function getShopifyCallback');
  const fim = worker.indexOf('async function getShopifyInstalar');
  assert.ok(inicio > 0 && fim > inicio, 'o handler do callback não foi encontrado');
  for (const [nome, codigo] of [
    ['shopify-callback.js', ler('../src/shopify-callback.js')],
    ['shopify-token.js', ler('../src/shopify-token.js')],
    ['shopify-oauth.js', ler('../src/shopify-oauth.js')],
    ['getShopifyCallback', worker.slice(inicio, fim)],
  ]) {
    assert.ok(!/\bconsole\s*\./.test(codigo), `${nome}: console.*`);
    assert.ok(!/\bfetch\b/.test(codigo), `${nome}: fetch`);
    assert.ok(!/\bDate\.now\b/.test(codigo), `${nome}: Date.now`);
  }
});

test('nenhum pedido ao callback chamou o fetch global', () => {
  assert.equal(chamadasDeFetchGlobal, 0);
});
