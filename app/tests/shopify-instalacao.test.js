// MRA-03 — a rota de instalação Shopify (GET /api/lojas/:id/shopify/instalar):
// a primeira metade do OAuth por authorization code. Ponta a ponta pelo Worker,
// sobre a D1 em memória, com o Access falso local (tests/helpers.js). Sem rede:
// o `fetch` global é substituído por um que conta (e lança) — a rota não pode
// chamar nada.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test, { after, before } from 'node:test';
import { fileURLToPath } from 'node:url';

import { responderErro } from '../src/http.js';
import {
  FUTURO_MAX_PEDIDO_S, IDADE_MAX_PEDIDO_S, MAX_STATES_VIVOS, NOME_COOKIE_STATE, TTL_STATE_MS,
  consumirState, hashDoState,
} from '../src/shopify-oauth.js';
import { ROTAS_APP, criarWorker } from '../src/worker.js';
import { d1Memoria } from './d1-memoria.js';
import {
  AGORA, CONFIG_ACCESS, CONFIG_SHOPIFY_TESTE, accessFalso, criarLoja, criarMembership,
  criarUtilizador, payloadAccess, queryInstalacaoAssinada,
} from './helpers.js';

const ANA = { sub: 'user-ana', email: 'ana@loja.example' };
const BRUNO = { sub: 'user-bruno', email: 'bruno@outra.example' };
const LOJA_A = { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' };
const LOJA_B = { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' };
const SHOP = 'loja-x.myshopify.com';
const segundos = (data) => String(Math.floor(data.getTime() / 1000));
const PARAMS = { host: 'bG9qYS14Lm15c2hvcGlmeS5jb20vYWRtaW4', shop: SHOP, timestamp: segundos(AGORA) };
const MENSAGEM_HMAC = 'Pedido de instalação Shopify não verificado.';
const MENSAGEM_FRESCURA = 'Pedido de instalação Shopify expirado ou sem data válida.';

const SET_COOKIE = new RegExp(
  `^${NOME_COOKIE_STATE}=([^;]+); Max-Age=300; Path=/; HttpOnly; Secure; SameSite=Lax$`,
);

// Sem rede: qualquer `fetch` durante a suite é contado e lança.
let chamadasDeFetch = 0;
let fetchOriginal;
before(() => {
  fetchOriginal = globalThis.fetch;
  globalThis.fetch = () => {
    chamadasDeFetch += 1;
    throw new Error('fetch proibido na rota de instalação');
  };
});
after(() => {
  globalThis.fetch = fetchOriginal;
});

async function montar({ config = CONFIG_SHOPIFY_TESTE } = {}) {
  const access = await accessFalso();
  const relogio = { agora: AGORA };
  const worker = criarWorker({ buscarJwks: access.buscar, relogio: () => relogio.agora });
  const env = {
    APP_DB: d1Memoria(),
    ACCESS_TEAM_DOMAIN: CONFIG_ACCESS.teamDomain,
    ACCESS_AUD: CONFIG_ACCESS.audience,
    ...config,
  };
  await criarUtilizador(env.APP_DB, { id: ANA.sub, email: ANA.email });
  await criarUtilizador(env.APP_DB, { id: BRUNO.sub, email: BRUNO.email });
  await criarLoja(env.APP_DB, LOJA_A);
  await criarLoja(env.APP_DB, LOJA_B);
  await criarMembership(env.APP_DB, { userId: ANA.sub, storeId: LOJA_A.id });
  await criarMembership(env.APP_DB, { userId: BRUNO.sub, storeId: LOJA_B.id });

  // O pedido de instalação à loja `loja`, com a query tal como a Shopify a
  // assinou (ou a `query` dada, já adulterada). `token: null` é sem JWT.
  async function instalar({
    loja = LOJA_A.id, params = PARAMS, query, quem = ANA, token, host = 'app.exemplo',
  } = {}) {
    const headers = {};
    const jwt = token === null
      ? null
      : (token ?? await access.assinar(payloadAccess({ ...quem, aud: CONFIG_ACCESS.audience })));
    if (jwt !== null) headers['Cf-Access-Jwt-Assertion'] = jwt;
    const q = query ?? queryInstalacaoAssinada(params);
    const resposta = await worker.fetch(new Request(
      `https://${host}/api/lojas/${encodeURIComponent(loja)}/shopify/instalar?${q}`, { headers },
    ), env);
    const texto = await resposta.text();
    return { resposta, estado: resposta.status, texto };
  }
  return { env, relogio, instalar };
}

const linhasDeState = (env) => env.APP_DB.sqlite.prepare('SELECT * FROM shopify_oauth_states').all();
const linhasDeAudit = (env) => env.APP_DB.sqlite.prepare('SELECT * FROM audit_log').all();

// Nada foi escrito: nem state nem audit.
function nadaEscrito(env, motivo) {
  assert.equal(linhasDeState(env).length, 0, `${motivo}: criou state`);
  assert.equal(linhasDeAudit(env).length, 0, `${motivo}: gravou audit`);
}

const estadoDoLocation = (resposta) => new URL(resposta.headers.get('location'));
const payloadDoCookie = (valor) =>
  JSON.parse(Buffer.from(valor.split('.')[0], 'base64url').toString('utf8'));

test('membership válida e query assinada: 302 para o authorize da shop, com o cookie do state', async () => {
  const m = await montar();
  const { resposta, estado, texto } = await m.instalar();
  assert.equal(estado, 302);
  assert.equal(texto, '');

  const location = estadoDoLocation(resposta);
  assert.equal(location.origin, `https://${SHOP}`);
  assert.equal(location.pathname, '/admin/oauth/authorize');
  assert.ok(resposta.headers.get('location').startsWith(`https://${SHOP}/admin/oauth/authorize?`));

  const setCookie = resposta.headers.get('set-cookie');
  const encontrado = SET_COOKIE.exec(setCookie);
  assert.ok(encontrado, setCookie);
  assert.ok(!/domain/i.test(setCookie));
  assert.equal(resposta.headers.get('cache-control'), 'no-store');
  assert.equal(resposta.headers.get('referrer-policy'), 'no-referrer');

  // O state do redirect é o nonce do cookie; a D1 tem só o hash, ligado à
  // loja, ao utilizador e à shop.
  const state = location.searchParams.get('state');
  const payload = payloadDoCookie(encontrado[1]);
  assert.equal(payload.n, state);
  assert.equal(payload.s, SHOP);
  assert.equal(payload.c, LOJA_A.id);
  assert.equal(payload.u, ANA.sub);

  const linhas = linhasDeState(m.env);
  assert.equal(linhas.length, 1);
  assert.deepEqual({ ...linhas[0] }, {
    state_hash: await hashDoState(state),
    shop: SHOP,
    store_id: LOJA_A.id,
    user_id: ANA.sub,
    criado_em: AGORA.toISOString(),
    expira_em: new Date(AGORA.getTime() + TTL_STATE_MS).toISOString(),
  });
  for (const valor of Object.values(linhas[0])) {
    assert.ok(!String(valor).includes(state), 'o state em claro está na D1');
    assert.ok(!String(valor).includes(encontrado[1]), 'o cookie está na D1');
  }
});

test('o URL de autorização leva exatamente client_id, scope=read_orders, redirect_uri e state', async () => {
  const m = await montar();
  const { resposta } = await m.instalar();
  const { searchParams } = estadoDoLocation(resposta);
  assert.deepEqual(
    [...searchParams.keys()].sort(), ['client_id', 'redirect_uri', 'scope', 'state'],
  );
  assert.equal(searchParams.get('scope'), 'read_orders');
  assert.equal(searchParams.get('client_id'), CONFIG_SHOPIFY_TESTE.SHOPIFY_CLIENT_ID);
  assert.equal(searchParams.get('redirect_uri'), CONFIG_SHOPIFY_TESTE.SHOPIFY_REDIRECT_URI);
  assert.match(searchParams.get('state'), /^[A-Za-z0-9_-]{43}$/);
  assert.ok(!resposta.headers.get('location').includes('grant_options'));
});

test('o redirect_uri vem da configuração, nunca do Host nem de cabeçalhos do pedido', async () => {
  const m = await montar();
  const { resposta } = await m.instalar({ host: 'outro.exemplo' });
  assert.equal(resposta.status, 302);
  assert.equal(
    estadoDoLocation(resposta).searchParams.get('redirect_uri'),
    CONFIG_SHOPIFY_TESTE.SHOPIFY_REDIRECT_URI,
  );
  // A query do pedido não consegue injetar parâmetros no authorize (a query é
  // assinada, e mesmo assinada só `shop` é lida).
  const extra = await m.instalar({
    params: { ...PARAMS, redirect_uri: 'https://evil.example/cb', scope: 'write_orders' },
  });
  const { searchParams } = estadoDoLocation(extra.resposta);
  assert.equal(searchParams.get('redirect_uri'), CONFIG_SHOPIFY_TESTE.SHOPIFY_REDIRECT_URI);
  assert.equal(searchParams.get('scope'), 'read_orders');
});

test('sem identidade, sem membership ou membership de outra loja: recusa e nada é escrito', async () => {
  const m = await montar();
  const semJwt = await m.instalar({ token: null });
  assert.equal(semJwt.estado, 401);

  // O Bruno só é membro da loja B; a loja A e uma inexistente dão o mesmo 404.
  const alheia = await m.instalar({ quem: BRUNO, loja: LOJA_A.id });
  const inexistente = await m.instalar({ quem: BRUNO, loja: 'loja-que-nao-existe' });
  assert.equal(alheia.estado, 404);
  assert.equal(inexistente.estado, 404);
  assert.equal(alheia.texto, inexistente.texto);
  assert.ok(!alheia.texto.includes(LOJA_A.nome));
  assert.equal(alheia.resposta.headers.get('set-cookie'), null);
  assert.equal(alheia.resposta.headers.get('location'), null);

  // A Ana na loja do Bruno.
  const daOutra = await m.instalar({ quem: ANA, loja: LOJA_B.id });
  assert.equal(daOutra.estado, 404);
  nadaEscrito(m.env, 'recusa de identidade/membership');
});

test('shop inválida ou ambígua, com HMAC válido: 400 e nada é escrito', async () => {
  const m = await montar();
  const invalidas = [
    'https://x.myshopify.com', 'x.myshopify.com:443', 'X.myshopify.com', 'X.MYSHOPIFY.COM',
    'Kx.myshopify.com', // sinal Kelvin
    'a.x.myshopify.com', 'x.myshopify.com.evil.com', 'evil.com', 'x.myshopify.com/admin',
    ' x.myshopify.com', 'x.myshopify.com ', 'xn--x.myshopify.com', 'x_y.myshopify.com',
    'user@x.myshopify.com', 'x.myshopify.com.', '',
  ];
  for (const shop of invalidas) {
    const r = await m.instalar({ params: { ...PARAMS, shop } });
    assert.equal(r.estado, 400, JSON.stringify(shop));
    assert.equal(r.resposta.headers.get('set-cookie'), null, JSON.stringify(shop));
  }
  // Sem shop nenhuma (HMAC válido sobre os restantes parâmetros).
  const { shop: _omitida, ...semShop } = PARAMS;
  assert.equal((await m.instalar({ params: semShop })).estado, 400);
  // Shop repetida: o HMAC recusa-a como ambígua antes de a ler.
  const repetida = queryInstalacaoAssinada(PARAMS);
  repetida.append('shop', 'outra.myshopify.com');
  assert.equal((await m.instalar({ query: repetida })).estado, 403);
  nadaEscrito(m.env, 'shop inválida');
});

test('HMAC de instalação ausente, adulterado ou repetido: 403 e nada é escrito', async () => {
  const m = await montar();
  const assinada = queryInstalacaoAssinada(PARAMS);
  const hmac = assinada.get('hmac');
  const casos = {};

  casos.ausente = new URLSearchParams(PARAMS);
  const adulterado = new URLSearchParams(PARAMS);
  adulterado.append('hmac', hmac.slice(0, -1) + (hmac.endsWith('0') ? '1' : '0'));
  casos.adulterado = adulterado;
  const vazio = new URLSearchParams(PARAMS);
  vazio.append('hmac', '');
  casos.vazio = vazio;
  const repetido = queryInstalacaoAssinada(PARAMS);
  repetido.append('hmac', hmac);
  casos.repetido = repetido;
  const alterado = queryInstalacaoAssinada(PARAMS);
  alterado.set('timestamp', String(Number(PARAMS.timestamp) + 1));
  casos.parametro_alterado = alterado;
  const acrescentado = queryInstalacaoAssinada(PARAMS);
  acrescentado.append('extra', '1');
  casos.parametro_acrescentado = acrescentado;
  casos.segredo_errado = queryInstalacaoAssinada(PARAMS, 'outro-client-secret-qualquer');

  for (const [nome, query] of Object.entries(casos)) {
    const r = await m.instalar({ query });
    assert.equal(r.estado, 403, nome);
    assert.equal(r.resposta.headers.get('set-cookie'), null, nome);
    assert.equal(r.resposta.headers.get('location'), null, nome);
  }

  // O HMAC é verificado ANTES da shop: adulterado E shop inválida é 403.
  const duplo = queryInstalacaoAssinada({ ...PARAMS, shop: 'evil.com' });
  duplo.set('hmac', hmac);
  assert.equal((await m.instalar({ query: duplo })).estado, 403);
  nadaEscrito(m.env, 'hmac inválido');

  // Controlo: a query assinada de verdade passa.
  assert.equal((await m.instalar({ query: assinada })).estado, 302);
});

test('configuração em falta, fraca ou reutilizada: 500 genérico, sem valores, nada é escrito', async () => {
  const generico = await responderErro(new Error('qualquer')).json();
  const variantes = Object.keys(CONFIG_SHOPIFY_TESTE).map((chave) => {
    const { [chave]: _removida, ...resto } = CONFIG_SHOPIFY_TESTE;
    return [`sem ${chave}`, resto];
  });
  variantes.push(
    ['segredo do cookie curto', { ...CONFIG_SHOPIFY_TESTE, SHOPIFY_OAUTH_STATE_SECRET: 'curto-demais' }],
    ['segredo do cookie igual ao client secret', {
      ...CONFIG_SHOPIFY_TESTE,
      SHOPIFY_CLIENT_SECRET: CONFIG_SHOPIFY_TESTE.SHOPIFY_OAUTH_STATE_SECRET,
    }],
    ['redirect_uri http', { ...CONFIG_SHOPIFY_TESTE, SHOPIFY_REDIRECT_URI: 'http://app.exemplo/cb' }],
  );
  for (const [nome, config] of variantes) {
    const m = await montar({ config });
    const r = await m.instalar();
    assert.equal(r.estado, 500, nome);
    assert.deepEqual(JSON.parse(r.texto), generico, nome);
    for (const valor of Object.values(CONFIG_SHOPIFY_TESTE)) {
      assert.ok(!r.texto.includes(valor), `${nome}: o corpo revela configuração`);
    }
    assert.equal(r.resposta.headers.get('set-cookie'), null, nome);
    assert.equal(r.resposta.headers.get('location'), null, nome);
    nadaEscrito(m.env, nome);
  }
});

test('a configuração em falta não se sobrepõe à autenticação: sem JWT continua 401', async () => {
  const m = await montar({ config: {} });
  assert.equal((await m.instalar({ token: null })).estado, 401);
  assert.equal((await m.instalar({ quem: BRUNO })).estado, 404);
});

test('o audit_log leva a ação e o alvo, e nunca o state nem o cookie', async () => {
  const m = await montar();
  const { resposta } = await m.instalar();
  const state = estadoDoLocation(resposta).searchParams.get('state');
  const valorCookie = SET_COOKIE.exec(resposta.headers.get('set-cookie'))[1];

  const linhas = linhasDeAudit(m.env);
  assert.equal(linhas.length, 1);
  assert.equal(linhas[0].acao, 'shopify.instalacao_iniciada');
  assert.equal(linhas[0].store_id, LOJA_A.id);
  assert.equal(linhas[0].alvo, SHOP);
  assert.equal(linhas[0].ator, ANA.sub);
  assert.equal(linhas[0].antes, null);
  assert.equal(linhas[0].depois, null);

  const tudo = JSON.stringify(linhas);
  for (const segredo of [state, valorCookie, await hashDoState(state),
    CONFIG_SHOPIFY_TESTE.SHOPIFY_CLIENT_SECRET, CONFIG_SHOPIFY_TESTE.SHOPIFY_OAUTH_STATE_SECRET]) {
    assert.ok(!tudo.includes(segredo), 'o audit_log contém material do fluxo');
  }
});

test('cada pedido emite um state novo; o teto por loja+utilizador é 429 e a expiração liberta', async () => {
  const m = await montar();
  assert.equal(MAX_STATES_VIVOS, 5);
  const estados = new Set();
  for (let i = 0; i < MAX_STATES_VIVOS; i++) {
    const r = await m.instalar();
    assert.equal(r.estado, 302, `pedido ${i + 1}`);
    estados.add(estadoDoLocation(r.resposta).searchParams.get('state'));
  }
  assert.equal(estados.size, MAX_STATES_VIVOS);
  assert.equal(linhasDeState(m.env).length, MAX_STATES_VIVOS);

  const sexto = await m.instalar();
  assert.equal(sexto.estado, 429);
  assert.equal(sexto.resposta.headers.get('set-cookie'), null);
  assert.equal(sexto.resposta.headers.get('location'), null);
  assert.equal(linhasDeState(m.env).length, MAX_STATES_VIVOS);
  assert.equal(linhasDeAudit(m.env).length, MAX_STATES_VIVOS); // a recusa não é audit

  // O teto é do utilizador nesta loja: o Bruno, na loja dele, não é afetado.
  assert.equal((await m.instalar({ quem: BRUNO, loja: LOJA_B.id })).estado, 302);

  // Passado o TTL as linhas deixam de contar.
  m.relogio.agora = new Date(AGORA.getTime() + TTL_STATE_MS);
  const depois = await m.instalar({ params: { ...PARAMS, timestamp: segundos(m.relogio.agora) } });
  assert.equal(depois.estado, 302);
  assert.equal(linhasDeState(m.env).length, 1);
});

test('o audit que falha não deixa state vivo nem conta para o teto: 500 genérico, sem cookie', async () => {
  const generico = await responderErro(new Error('qualquer')).json();
  const m = await montar();
  const base = m.env.APP_DB;
  // O INSERT do audit lança; tudo o resto delega na base real.
  m.env.APP_DB = {
    ...base,
    prepare(sql) {
      if (!sql.includes('INSERT INTO audit_log')) return base.prepare(sql);
      return {
        bind() { return this; },
        async run() { throw new Error('D1_ERROR: audit indisponível'); },
      };
    },
  };

  for (let i = 0; i < MAX_STATES_VIVOS + 1; i++) {
    const r = await m.instalar();
    assert.equal(r.estado, 500, `pedido ${i + 1}`);
    assert.deepEqual(JSON.parse(r.texto), generico, `pedido ${i + 1}`);
    assert.ok(!r.texto.includes('audit'), `pedido ${i + 1}: o corpo revela a causa`);
    assert.equal(r.resposta.headers.get('set-cookie'), null, `pedido ${i + 1}`);
    assert.equal(r.resposta.headers.get('location'), null, `pedido ${i + 1}`);
    nadaEscrito(m.env, `pedido ${i + 1} com o audit a falhar`);
  }

  // Reposta a base: as falhas não contaram para o teto.
  m.env.APP_DB = base;
  for (let i = 0; i < MAX_STATES_VIVOS; i++) {
    assert.equal((await m.instalar()).estado, 302, `instalação ${i + 1}`);
  }
  assert.equal((await m.instalar()).estado, 429);
  assert.equal(linhasDeState(m.env).length, MAX_STATES_VIVOS);
  assert.equal(linhasDeAudit(m.env).length, MAX_STATES_VIVOS);
});

// A mensagem de um 403 (o corpo é JSON; a mensagem vem no corpo).
const corpoContem = (texto, mensagem) => texto.includes(mensagem);

test('frescura: timestamp ausente, malformado, velho ou futuro demais é 403 e nada é escrito', async () => {
  const m = await montar();
  const ts = Number(PARAMS.timestamp);
  const { timestamp: _omitido, ...semTimestamp } = PARAMS;
  const casos = {
    ausente: semTimestamp,
    vazio: { ...PARAMS, timestamp: '' },
    nao_numerico: { ...PARAMS, timestamp: 'abc' },
    expoente: { ...PARAMS, timestamp: '1e9' },
    decimal: { ...PARAMS, timestamp: `${ts}.0` },
    com_espaco: { ...PARAMS, timestamp: ` ${ts}` },
    espaco_final: { ...PARAMS, timestamp: `${ts} ` },
    com_mais: { ...PARAMS, timestamp: `+${ts}` },
    com_menos: { ...PARAMS, timestamp: `-${ts}` },
    zero_a_esquerda: { ...PARAMS, timestamp: `0${ts}` },
    zero: { ...PARAMS, timestamp: '0' },
    velho_1s: { ...PARAMS, timestamp: String(ts - IDADE_MAX_PEDIDO_S - 1) },
    futuro_1s: { ...PARAMS, timestamp: String(ts + FUTURO_MAX_PEDIDO_S + 1) },
  };
  for (const [nome, params] of Object.entries(casos)) {
    const r = await m.instalar({ params });
    assert.equal(r.estado, 403, nome);
    assert.ok(corpoContem(r.texto, MENSAGEM_FRESCURA), `${nome}: ${r.texto}`);
    assert.ok(!corpoContem(r.texto, MENSAGEM_HMAC), nome);
    assert.equal(r.resposta.headers.get('set-cookie'), null, nome);
    assert.equal(r.resposta.headers.get('location'), null, nome);
  }
  nadaEscrito(m.env, 'timestamp recusado');
});

test('frescura: os limites da janela são inclusivos e 1 s para lá é recusado', async () => {
  assert.equal(IDADE_MAX_PEDIDO_S, 300);
  assert.equal(FUTURO_MAX_PEDIDO_S, 60);
  const ts = Number(PARAMS.timestamp);

  const noLimiteDaIdade = await montar();
  const velhoMax = await noLimiteDaIdade.instalar({
    params: { ...PARAMS, timestamp: String(ts - IDADE_MAX_PEDIDO_S) },
  });
  assert.equal(velhoMax.estado, 302);
  assert.equal(linhasDeState(noLimiteDaIdade.env).length, 1);
  assert.equal(linhasDeAudit(noLimiteDaIdade.env).length, 1);

  const noLimiteDoFuturo = await montar();
  const futuroMax = await noLimiteDoFuturo.instalar({
    params: { ...PARAMS, timestamp: String(ts + FUTURO_MAX_PEDIDO_S) },
  });
  assert.equal(futuroMax.estado, 302);
  assert.equal(linhasDeState(noLimiteDoFuturo.env).length, 1);

  const alemDaIdade = await montar();
  const velho = await alemDaIdade.instalar({
    params: { ...PARAMS, timestamp: String(ts - IDADE_MAX_PEDIDO_S - 1) },
  });
  assert.equal(velho.estado, 403);
  assert.ok(corpoContem(velho.texto, MENSAGEM_FRESCURA));
  nadaEscrito(alemDaIdade.env, 'idade acima do limite');

  const alemDoFuturo = await montar();
  const futuro = await alemDoFuturo.instalar({
    params: { ...PARAMS, timestamp: String(ts + FUTURO_MAX_PEDIDO_S + 1) },
  });
  assert.equal(futuro.estado, 403);
  assert.ok(corpoContem(futuro.texto, MENSAGEM_FRESCURA));
  nadaEscrito(alemDoFuturo.env, 'futuro acima do limite');

  // A janela é face ao relógio injetado, não ao tempo real: um pedido que
  // estava no limite deixa de estar quando o relógio avança 1 s.
  const relogio = await montar();
  const pedido = { ...PARAMS, timestamp: String(ts - IDADE_MAX_PEDIDO_S) };
  assert.equal((await relogio.instalar({ params: pedido })).estado, 302);
  relogio.relogio.agora = new Date(AGORA.getTime() + 1000);
  const tarde = await relogio.instalar({ params: pedido });
  assert.equal(tarde.estado, 403);
  assert.equal(linhasDeState(relogio.env).length, 1);
  assert.equal(linhasDeAudit(relogio.env).length, 1);
});

test('frescura: o HMAC é verificado antes de ler o timestamp, e o timestamp antes da shop', async () => {
  const m = await montar();
  const ts = Number(PARAMS.timestamp);
  const adulterar = (query) => {
    const hmac = query.get('hmac');
    query.set('hmac', hmac.slice(0, -1) + (hmac.endsWith('0') ? '1' : '0'));
    return query;
  };
  for (const timestamp of [String(ts - IDADE_MAX_PEDIDO_S - 1), 'abc', '', '-1']) {
    const r = await m.instalar({ query: adulterar(queryInstalacaoAssinada({ ...PARAMS, timestamp })) });
    assert.equal(r.estado, 403, timestamp);
    assert.ok(corpoContem(r.texto, MENSAGEM_HMAC), `${timestamp}: ${r.texto}`);
    assert.ok(!corpoContem(r.texto, MENSAGEM_FRESCURA), timestamp);
  }
  // Sem hmac e com timestamp ausente: continua a ser a recusa do HMAC.
  const { timestamp: _omitido, ...semTimestamp } = PARAMS;
  const semHmac = await m.instalar({ query: new URLSearchParams(semTimestamp) });
  assert.equal(semHmac.estado, 403);
  assert.ok(corpoContem(semHmac.texto, MENSAGEM_HMAC));

  // Assinado, com timestamp velho e shop inválida: a frescura recusa primeiro (403, não 400).
  const velhaEShopInvalida = await m.instalar({
    params: { ...PARAMS, shop: 'evil.com', timestamp: String(ts - IDADE_MAX_PEDIDO_S - 1) },
  });
  assert.equal(velhaEShopInvalida.estado, 403);
  assert.ok(corpoContem(velhaEShopInvalida.texto, MENSAGEM_FRESCURA));
  nadaEscrito(m.env, 'hmac antes do timestamp');
});

test('isolamento: o state emitido para a loja A não é consumível para a loja B', async () => {
  const m = await montar();
  const { resposta } = await m.instalar();
  const state = estadoDoLocation(resposta).searchParams.get('state');
  const cookie = SET_COOKIE.exec(resposta.headers.get('set-cookie'))[1];
  const base = {
    state, cookie, shop: SHOP, userId: ANA.sub, segredo: CONFIG_SHOPIFY_TESTE.SHOPIFY_OAUTH_STATE_SECRET,
    agora: AGORA,
  };

  await assert.rejects(
    consumirState(m.env.APP_DB, { ...base, storeId: LOJA_B.id }),
    (erro) => erro.estado === 400,
  );
  assert.equal(linhasDeState(m.env).length, 1); // a recusa não gastou o state

  // Controlo: com a loja certa é consumido, uma vez.
  assert.deepEqual(await consumirState(m.env.APP_DB, { ...base, storeId: LOJA_A.id }), {
    shop: SHOP, storeId: LOJA_A.id, userId: ANA.sub,
  });
  assert.equal(linhasDeState(m.env).length, 0);
});

test('a rota está na tabela de rotas, uma só vez, e não faz chamadas de rede nem logs', () => {
  assert.equal(
    ROTAS_APP.filter((r) => r.padrao === '/api/lojas/:id/shopify/instalar').length, 1,
  );
  assert.ok(ROTAS_APP.some((r) => r.metodo === 'GET' && r.padrao === '/api/lojas/:id/shopify/instalar'));

  const ler = (relativo) => readFileSync(fileURLToPath(new URL(relativo, import.meta.url)), 'utf8')
    .split(/\r?\n/).map((linha) => linha.replace(/\/\/.*$/, '')).join('\n');
  const oauth = ler('../src/shopify-oauth.js');
  const worker = ler('../src/worker.js');
  const inicio = worker.indexOf('async function getShopifyInstalar');
  const fim = worker.indexOf('const CAMINHOS_APP');
  assert.ok(inicio > 0 && fim > inicio, 'o handler não foi encontrado');
  for (const [nome, codigo] of [['shopify-oauth.js', oauth], ['getShopifyInstalar', worker.slice(inicio, fim)]]) {
    assert.ok(!/\bconsole\s*\./.test(codigo), `${nome}: console.*`);
    assert.ok(!/\bfetch\b/.test(codigo), `${nome}: fetch`);
    assert.ok(!/\bDate\.now\b/.test(codigo), `${nome}: Date.now`);
  }
});

test('nenhum pedido à rota chamou o fetch global', () => {
  assert.equal(chamadasDeFetch, 0);
});
