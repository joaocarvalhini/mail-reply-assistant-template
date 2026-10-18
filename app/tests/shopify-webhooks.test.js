// MRA-05 — os webhooks da Shopify (POST /v1/shopify/webhooks; R5): os três
// tópicos de conformidade e o app/uninstalled, autenticados SÓ pelo HMAC base64
// do corpo cru, ponta a ponta pelo Worker (hostname de agente), sobre a D1 em
// memória e sem rede: o `fetch` global é substituído por um que conta e lança, e
// o console é espiado (zero chamadas).
//
// MRA-05-2 — o lifecycle do app/uninstalled: a única rede é a verificação do token
// guardado junto da Shopify, e é uma REDE FALSA injetada (`s.rede`): por omissão
// responde 401 (a Shopify recusa o token = a instalação atual acabou), 200 é
// «o token ainda vale» (reinstalação: o webhook é de uma instalação anterior).

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test, { after, before, mock } from 'node:test';
import { fileURLToPath } from 'node:url';

import { registoStatement } from '../src/audit.js';
import {
  guardarCredencial, keksDeSegredo, lerCredencial, revogacaoStatement, revogarCredencial,
} from '../src/cifra.js';
import { ErroHttp, lerBytesLimitado, lerCorpoLimitado } from '../src/http.js';
import {
  ESTADO_DESLIGADO, LIMITE_CORPO, TIMEOUT_VERIFICACAO_MS, TOPICOS, idDeEntrega,
  responderWebhookShopify, verificarHmacWebhook, verificarInstalacaoAtual, violouIdDeEntrega,
} from '../src/shopify-webhooks.js';
import { criarWorker } from '../src/worker.js';
import { d1Memoria } from './d1-memoria.js';
import {
  AGORA, CONFIG_SHOPIFY_TESTE, criarAgentToken, criarLoja, keystoreTeste,
} from './helpers.js';

const LOJA_A = { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' };
const LOJA_B = { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' };
const SHOP_X = 'loja-x.myshopify.com';
const SHOP_Y = 'loja-y.myshopify.com';
const SHOP_Z = 'loja-z.myshopify.com';
const SHOP_DESCONHECIDA = 'desconhecida.myshopify.com';
const SEGREDO = CONFIG_SHOPIFY_TESTE.SHOPIFY_CLIENT_SECRET;
const URL_WEBHOOK = 'https://agente.exemplo/v1/shopify/webhooks';
const SHOP_ID = 954889;
const CLIENTE_ID = 191167;
const ENCOMENDAS = [299938, 280263];
const DATA_REQUEST_ID = 9999;

// Dados de cliente e do lojista que NUNCA podem chegar a uma resposta nem ao audit.
const PII = {
  nome: 'Maria Segredo Pereira',
  email: 'maria.pii@cliente.example',
  telefone: '+351912345678',
  morada: 'Rua Privada 99',
  lojista: 'dono.pii@loja.example',
  nomeLoja: 'Nome Privado da Loja',
};

const MSG_NAO_VERIFICADO = 'Webhook Shopify não verificado.';
const MSG_INVALIDO = 'Webhook Shopify inválido.';
const MSG_TIPO = 'Tipo de conteúdo não suportado.';
const MSG_POR_CONFIRMAR = 'Webhook Shopify por confirmar.';
const MSG_GENERICA = 'Não foi possível concluir o pedido.';

// O token que a MRA guarda para cada loja (e que NUNCA pode sair do cabeçalho
// da verificação) e o valor cifrado, tal como o callback o guarda.
const tokenDe = (storeId) => `shpat_token_secreto_${storeId}`;
const valorDaCredencial = (token, shop, extra = {}) =>
  JSON.stringify({ access_token: token, scope: 'read_orders', shop, ...extra });
const URL_VERIFICACAO = (shop) => `https://${shop}/admin/oauth/access_scopes.json`;

const codificar = (texto) => new TextEncoder().encode(texto);

// Sem rede e sem logs: o fetch global e o console são espiados durante a suite.
let chamadasDeFetchGlobal = 0;
let fetchOriginal;
const espias = [];
before(() => {
  fetchOriginal = globalThis.fetch;
  globalThis.fetch = () => {
    chamadasDeFetchGlobal += 1;
    throw new Error('fetch global proibido nos webhooks');
  };
  for (const metodo of ['log', 'info', 'warn', 'error', 'debug']) {
    espias.push(mock.method(console, metodo, () => {}));
  }
});
after(() => {
  globalThis.fetch = fetchOriginal;
  mock.restoreAll();
});

// ── assinatura ───────────────────────────────────────────────────────────

async function assinarBytes(bytes, segredo = SEGREDO) {
  const chave = await crypto.subtle.importKey(
    'raw', codificar(segredo), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign'],
  );
  return new Uint8Array(await crypto.subtle.sign('HMAC', chave, bytes));
}

const emBase64 = (bytes) => btoa(String.fromCharCode(...bytes));
const emHex = (bytes) => [...bytes].map((b) => b.toString(16).padStart(2, '0')).join('');
const assinar = async (bytes, segredo) => emBase64(await assinarBytes(bytes, segredo));

// ── payloads (a forma real dos webhooks da Shopify) ──────────────────────

const corpoUninstalled = (shop = SHOP_X) => ({
  id: SHOP_ID, name: PII.nomeLoja, email: PII.lojista, domain: 'loja-x.example',
  myshopify_domain: shop,
});
const corpoShopRedact = (shop = SHOP_X) => ({ shop_id: SHOP_ID, shop_domain: shop });
const corpoCliente = (campoEncomendas, shop = SHOP_X, extra = {}) => ({
  shop_id: SHOP_ID,
  shop_domain: shop,
  [campoEncomendas]: ENCOMENDAS,
  customer: {
    id: CLIENTE_ID, email: PII.email, phone: PII.telefone, first_name: PII.nome,
    address1: PII.morada,
  },
  ...extra,
});
const corpoDataRequest = (shop, extra) => corpoCliente('orders_requested', shop, {
  data_request: { id: DATA_REQUEST_ID }, ...extra,
});
const corpoCustomersRedact = (shop, extra) => corpoCliente('orders_to_redact', shop, extra);

// ── montagem ─────────────────────────────────────────────────────────────

async function montar() {
  const relogio = { agora: AGORA };
  // A rede falsa da verificação: regista cada chamada, corre o gancho opcional
  // DURANTE ela (uma reinstalação concorrente) e responde como `responder` mandar
  // (uma Response, null, ou lançando). Por omissão a Shopify recusa o token (401).
  const rede = {
    chamadas: [],
    responder: () => new Response(null, { status: 401 }),
    durante: null,
  };
  const buscarShopify = async (url, init) => {
    rede.chamadas.push({ url, init });
    if (rede.durante) await rede.durante();
    return rede.responder(url, init);
  };
  const responderCom = (estado) => { rede.responder = () => new Response(null, { status: estado }); };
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

  // A integração 'ligado' e a credencial cifrada, como o callback as deixa.
  async function ligar(storeId, shop) {
    await env.APP_DB.prepare(
      `INSERT INTO integrations (store_id, provider, estado, metadata, atualizado_em)
       VALUES (?, 'shopify', 'ligado', ?, ?)`,
    ).bind(
      storeId, JSON.stringify({ shop, scopes: ['read_orders'], ligada_em: AGORA.toISOString() }),
      AGORA.toISOString(),
    ).run();
    await guardarCredencial(env.APP_DB, keystore, {
      storeId, provider: 'shopify', valor: valorDaCredencial(tokenDe(storeId), shop), agora: AGORA,
    });
  }

  // Uma reinstalação (o callback MRA-04): a integração volta a «ligado» com a
  // shop e a credencial é substituída — por omissão o upsert (o id fica,
  // credential_revision + 1); com `apagarAntes` um DELETE + INSERT (id novo,
  // revisão 1). As duas têm de ser vistas pela guarda da versão.
  async function reinstalar(storeId, shop, token, { apagarAntes = false } = {}) {
    await env.APP_DB.prepare(
      `INSERT INTO integrations (store_id, provider, estado, metadata, atualizado_em)
       VALUES (?, 'shopify', 'ligado', ?, ?)
       ON CONFLICT(store_id, provider) DO UPDATE SET
         estado = excluded.estado, metadata = excluded.metadata,
         atualizado_em = excluded.atualizado_em`,
    ).bind(
      storeId, JSON.stringify({ shop, scopes: ['read_orders'], ligada_em: AGORA.toISOString() }),
      AGORA.toISOString(),
    ).run();
    if (apagarAntes) await revogarCredencial(env.APP_DB, storeId, 'shopify');
    await guardarCredencial(env.APP_DB, keystore, {
      storeId, provider: 'shopify', valor: valorDaCredencial(token, shop), agora: AGORA,
    });
  }
  await ligar(LOJA_A.id, SHOP_X);
  await ligar(LOJA_B.id, SHOP_Y);
  await guardarCredencial(env.APP_DB, keystore, {
    storeId: LOJA_A.id, provider: 'microsoft', valor: 'ms_token_secreto_loja_a', agora: AGORA,
  });

  let contador = 0;
  const novoId = () => `webhook-${++contador}`;

  // Um pedido ao webhook. `corpo` (objeto) ou `bytes` (cru) dão o corpo; `hmac`
  // `undefined` assina o corpo, `null` omite o header; `shop`/`topico`/`id` `null`
  // omitem o header; `extras` são pares acrescentados (header repetido).
  async function enviar({
    topico = 'app/uninstalled', shop = SHOP_X, id = novoId(), corpo, bytes: crus, hmac,
    contentType = 'application/json', metodo = 'POST', url = URL_WEBHOOK, bearer, extras = [],
    ambiente = env,
  } = {}) {
    const bytes = crus ?? codificar(JSON.stringify(corpo ?? corpoUninstalled(shop ?? SHOP_X)));
    const headers = new Headers();
    if (contentType !== null) headers.set('Content-Type', contentType);
    if (topico !== null) headers.set('X-Shopify-Topic', topico);
    if (shop !== null) headers.set('X-Shopify-Shop-Domain', shop);
    if (id !== null) headers.set('X-Shopify-Webhook-Id', id);
    const assinatura = hmac === undefined ? await assinar(bytes) : hmac;
    if (assinatura !== null) headers.set('X-Shopify-Hmac-Sha256', assinatura);
    if (bearer) headers.set('Authorization', `Bearer ${bearer}`);
    for (const [chave, valor] of extras) headers.append(chave, valor);
    const init = { method: metodo, headers };
    if (metodo !== 'GET' && metodo !== 'HEAD') init.body = bytes;
    const resposta = await worker.fetch(new Request(url, init), ambiente);
    const texto = await resposta.text();
    return { resposta, estado: resposta.status, texto, assinatura, bytes };
  }

  // O mesmo, com o corpo por tópico.
  const uninstalled = (opcoes = {}) => enviar({ topico: 'app/uninstalled', ...opcoes });
  const shopRedact = (opcoes = {}) => enviar({
    topico: 'shop/redact', corpo: corpoShopRedact(opcoes.shop ?? SHOP_X), ...opcoes,
  });
  const dataRequest = (opcoes = {}) => enviar({
    topico: 'customers/data_request', corpo: corpoDataRequest(opcoes.shop ?? SHOP_X), ...opcoes,
  });
  const customersRedact = (opcoes = {}) => enviar({
    topico: 'customers/redact', corpo: corpoCustomersRedact(opcoes.shop ?? SHOP_X), ...opcoes,
  });

  return {
    env, keystore, relogio, worker, rede, responderCom, reinstalar, enviar, uninstalled, shopRedact,
    dataRequest, customersRedact,
  };
}

// ── leitura da D1 ────────────────────────────────────────────────────────

const linhas = (env, sql, ...args) =>
  env.APP_DB.sqlite.prepare(sql).all(...args).map((linha) => ({ ...linha }));
const audit = (env) => linhas(env, 'SELECT * FROM audit_log ORDER BY em, rowid');
const auditDe = (env, acao) => audit(env).filter((l) => l.acao === acao);
const credenciais = (env) => linhas(env, 'SELECT * FROM store_credentials ORDER BY store_id, provider');
const integracoes = (env) => linhas(env, 'SELECT * FROM integrations ORDER BY store_id');
const integracaoDe = (env, storeId) => linhas(
  env, "SELECT * FROM integrations WHERE store_id = ? AND provider = 'shopify'", storeId,
)[0];
const metadataDe = (env, storeId) => JSON.parse(integracaoDe(env, storeId).metadata);
const credencialDe = (env, keystore, storeId, provider = 'shopify') =>
  lerCredencial(env.APP_DB, keystore, storeId, provider);
// O access_token da credencial shopify guardada (null se não houver).
const tokenGuardado = async (env, keystore, storeId) => {
  const valor = await credencialDe(env, keystore, storeId);
  return valor === null ? null : JSON.parse(valor).access_token;
};
// A linha da credencial shopify (id, credential_revision e ciphertext incluídos).
const linhaCredencial = (env, storeId) => linhas(
  env, "SELECT * FROM store_credentials WHERE store_id = ? AND provider = 'shopify'", storeId,
)[0];

// A base inteira, tabela a tabela.
function fotografia(env) {
  const foto = {};
  const tabelas = env.APP_DB.sqlite.prepare(
    "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name",
  ).all();
  for (const { name } of tabelas) {
    foto[name] = env.APP_DB.sqlite.prepare(`SELECT * FROM "${name}"`).all()
      .map((linha) => JSON.stringify(linha)).sort();
  }
  return foto;
}

// ── asserções comuns ─────────────────────────────────────────────────────

function recusa(r, estado, mensagem) {
  assert.equal(r.estado, estado, r.texto);
  assert.deepEqual(JSON.parse(r.texto), { ok: false, erro: mensagem });
}

function sucesso(r) {
  assert.equal(r.estado, 200, r.texto);
  assert.equal(r.texto, '');
  assert.equal(r.resposta.headers.get('Cache-Control'), 'no-store');
}

// ── 200 vazio, por tópico, com HMAC válido ───────────────────────────────

test('HMAC base64 válido sobre os bytes crus: 200 vazio nos quatro tópicos', async () => {
  const s = await montar();
  sucesso(await s.uninstalled({ shop: SHOP_Y, corpo: corpoUninstalled(SHOP_Y) }));
  sucesso(await s.shopRedact({ shop: SHOP_X }));
  sucesso(await s.dataRequest({ shop: SHOP_X }));
  sucesso(await s.customersRedact({ shop: SHOP_X }));
  assert.equal(TOPICOS.length, 4);
});

test('o Content-Type JSON aceita parâmetros e maiúsculas', async () => {
  const s = await montar();
  sucesso(await s.enviar({
    shop: SHOP_DESCONHECIDA, corpo: corpoUninstalled(SHOP_DESCONHECIDA),
    contentType: 'Application/JSON; charset=utf-8',
  }));
});

// ── recusas: 401, sem efeitos ────────────────────────────────────────────

test('HMAC ausente, adulterado, em hex, de outro segredo, malformado ou repetido: 401 sem efeitos', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  const corpo = corpoUninstalled(SHOP_X);
  const bytes = codificar(JSON.stringify(corpo));
  const valido = await assinar(bytes);
  const adulterado = `${valido[0] === 'A' ? 'B' : 'A'}${valido.slice(1)}`;
  const casos = {
    ausente: { hmac: null },
    adulterado: { hmac: adulterado },
    hex: { hmac: emHex(await assinarBytes(bytes)) },
    outroSegredo: { hmac: await assinar(bytes, 'outro-segredo') },
    malformado: { hmac: 'abc' },
    vazio: { hmac: '' },
    semPadding: { hmac: valido.slice(0, -1) },
    repetido: { hmac: valido, extras: [['X-Shopify-Hmac-Sha256', valido]] },
    repetidoComUmMau: { hmac: valido, extras: [['X-Shopify-Hmac-Sha256', adulterado]] },
  };
  for (const [nome, opcoes] of Object.entries(casos)) {
    const r = await s.enviar({ corpo, ...opcoes });
    recusa(r, 401, MSG_NAO_VERIFICADO);
    assert.deepEqual(fotografia(s.env), antes, nome);
  }
});

test('corpo alterado depois de assinado: 401 sem efeitos', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  const original = codificar(JSON.stringify(corpoUninstalled(SHOP_X)));
  const alterado = codificar(JSON.stringify(corpoUninstalled(SHOP_Y)));
  const r = await s.enviar({ bytes: alterado, hmac: await assinar(original) });
  recusa(r, 401, MSG_NAO_VERIFICADO);
  assert.deepEqual(fotografia(s.env), antes);
});

test('o HMAC cobre os bytes exatos: um BOM acrescentado depois de assinado é 401', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  const original = codificar(JSON.stringify(corpoUninstalled(SHOP_X)));
  const comBom = new Uint8Array([0xef, 0xbb, 0xbf, ...original]);
  recusa(await s.enviar({ bytes: comBom, hmac: await assinar(original) }), 401, MSG_NAO_VERIFICADO);
  assert.deepEqual(fotografia(s.env), antes);
  // E assinado COM o BOM, é o corpo verdadeiro: o JSON é lido (a descodificação tira o BOM).
  sucesso(await s.enviar({ bytes: comBom }));
  assert.equal(auditDe(s.env, 'shopify.desinstalada').length, 1);
});

test('o 401 não depende de o tópico, a shop ou o id serem válidos', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  for (const opcoes of [{ shop: null }, { topico: null }, { id: null }, { shop: 'LIXO' }]) {
    recusa(await s.enviar({ hmac: null, ...opcoes }), 401, MSG_NAO_VERIFICADO);
  }
  assert.deepEqual(fotografia(s.env), antes);
});

// ── recusas: corpo, tipo, método ─────────────────────────────────────────

test('corpo acima do limite: 413, sem efeitos; o limite é inclusivo', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  const gigante = new Uint8Array(LIMITE_CORPO + 1).fill(0x61);
  recusa(await s.enviar({ bytes: gigante }), 413, 'Pedido demasiado grande.');
  assert.deepEqual(fotografia(s.env), antes);
  // No limite exato passa o teto (tópico desconhecido: 200 sem efeitos).
  const nolimite = new Uint8Array(LIMITE_CORPO).fill(0x61);
  sucesso(await s.enviar({ topico: 'orders/create', bytes: nolimite }));
  assert.deepEqual(fotografia(s.env), antes);
});

test('Content-Length declarado acima do limite é 413 e inválido é 400, antes do HMAC', async () => {
  const s = await montar();
  const pedidoFalso = (contentLength) => ({
    url: URL_WEBHOOK,
    method: 'POST',
    headers: new Headers({
      'Content-Type': 'application/json',
      'X-Shopify-Hmac-Sha256': `${'A'.repeat(43)}=`,
      'Content-Length': contentLength,
    }),
    body: null,
  });
  const antes = fotografia(s.env);
  await assert.rejects(
    responderWebhookShopify(pedidoFalso(String(LIMITE_CORPO + 1)), s.env, AGORA),
    (e) => e instanceof ErroHttp && e.estado === 413,
  );
  await assert.rejects(
    responderWebhookShopify(pedidoFalso('abc'), s.env, AGORA),
    (e) => e instanceof ErroHttp && e.estado === 400,
  );
  assert.deepEqual(fotografia(s.env), antes);
});

test('Content-Type que não é JSON, ou em falta: 415, sem efeitos', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  for (const contentType of ['text/plain', 'application/x-www-form-urlencoded', 'application/jsonx', null]) {
    recusa(await s.enviar({ contentType }), 415, MSG_TIPO);
  }
  assert.deepEqual(fotografia(s.env), antes);
});

test('só POST: GET, PUT, DELETE e PATCH são 405, sem efeitos', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  for (const metodo of ['GET', 'PUT', 'DELETE', 'PATCH']) {
    recusa(await s.enviar({ metodo }), 405, 'Método não permitido.');
  }
  assert.deepEqual(fotografia(s.env), antes);
});

test('sem SHOPIFY_CLIENT_SECRET: 500 genérico, sem efeitos', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  const semSegredo = { ...s.env, SHOPIFY_CLIENT_SECRET: undefined };
  const r = await s.enviar({ ambiente: semSegredo });
  recusa(r, 500, 'Não foi possível concluir o pedido.');
  assert.deepEqual(fotografia(s.env), antes);
});

// ── recusas: shop, id e payload (HMAC válido) → 400 ──────────────────────

test('shop em falta, não canónica ou diferente da do corpo: 400, sem efeitos', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  for (const shop of [
    null, 'LOJA-X.myshopify.com', 'https://loja-x.myshopify.com', 'loja x.myshopify.com',
    'loja-x.myshopify.com.evil.example', 'evil.example', 'xn--loja.myshopify.com',
    `${SHOP_X}, ${SHOP_Y}`,
  ]) {
    recusa(await s.enviar({ shop, corpo: corpoUninstalled(SHOP_X) }), 400, MSG_INVALIDO);
  }
  // A shop do header tem de ser a do corpo assinado.
  recusa(await s.uninstalled({ shop: SHOP_Y, corpo: corpoUninstalled(SHOP_X) }), 400, MSG_INVALIDO);
  recusa(await s.shopRedact({ shop: SHOP_Y, corpo: corpoShopRedact(SHOP_X) }), 400, MSG_INVALIDO);
  recusa(await s.dataRequest({ shop: SHOP_Y, corpo: corpoDataRequest(SHOP_X) }), 400, MSG_INVALIDO);
  recusa(await s.customersRedact({ shop: SHOP_Y, corpo: corpoCustomersRedact(SHOP_X) }), 400, MSG_INVALIDO);
  assert.deepEqual(fotografia(s.env), antes);
});

test('webhook-id em falta ou malformado: 400, sem efeitos', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  for (const id of [null, 'com espaço', 'a'.repeat(256), 'a, b']) {
    recusa(await s.uninstalled({ id }), 400, MSG_INVALIDO);
  }
  recusa(
    await s.uninstalled({ id: 'ok-1', extras: [['X-Shopify-Webhook-Id', 'ok-2']] }),
    400, MSG_INVALIDO,
  );
  assert.deepEqual(fotografia(s.env), antes);
});

test('corpo que não é um objeto JSON ou sem os ids mínimos: 400, sem efeitos', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  const cru = (texto) => codificar(texto);
  for (const bytes of [cru('não é json'), cru('[]'), cru('null'), cru('"x"'), cru(''),
    new Uint8Array([0xff, 0xfe, 0xfd])]) {
    recusa(await s.uninstalled({ bytes }), 400, MSG_INVALIDO);
    recusa(await s.dataRequest({ bytes }), 400, MSG_INVALIDO);
  }
  const semCustomer = corpoDataRequest(SHOP_X);
  delete semCustomer.customer;
  const semShopId = corpoShopRedact(SHOP_X);
  delete semShopId.shop_id;
  const casos = [
    ['customers/data_request', semCustomer],
    ['customers/data_request', corpoDataRequest(SHOP_X, { customer: { id: String(CLIENTE_ID) } })],
    ['customers/data_request', corpoDataRequest(SHOP_X, { customer: { id: -1 } })],
    ['customers/data_request', corpoDataRequest(SHOP_X, { customer: { id: 1.5 } })],
    ['customers/data_request', corpoDataRequest(SHOP_X, { customer: { id: 1e20 } })],
    ['customers/data_request', corpoDataRequest(SHOP_X, { orders_requested: ['1'] })],
    ['customers/data_request', corpoDataRequest(SHOP_X, { orders_requested: 7 })],
    ['customers/data_request', corpoDataRequest(SHOP_X, { data_request: { id: 'x' } })],
    ['customers/data_request', corpoDataRequest(SHOP_X, { data_request: 5 })],
    ['customers/data_request', corpoDataRequest(SHOP_X, { shop_id: '1' })],
    ['customers/redact', corpoCustomersRedact(SHOP_X, { orders_to_redact: [null] })],
    ['shop/redact', semShopId],
    ['shop/redact', { shop_id: SHOP_ID }],
    ['app/uninstalled', { id: SHOP_ID }],
    ['app/uninstalled', { myshopify_domain: SHOP_Y }],
  ];
  for (const [topico, corpo] of casos) {
    recusa(await s.enviar({ topico, corpo }), 400, MSG_INVALIDO);
  }
  assert.deepEqual(fotografia(s.env), antes);
});

// ── tópico desconhecido ──────────────────────────────────────────────────

test('tópico desconhecido ou em falta, com HMAC válido: 200 vazio e nenhum efeito', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  for (const topico of ['orders/create', 'app/scopes_update', 'APP/UNINSTALLED', '', null]) {
    sucesso(await s.enviar({ topico, corpo: corpoUninstalled(SHOP_X) }));
  }
  // O corpo nem sequer é lido como JSON.
  sucesso(await s.enviar({ topico: 'orders/create', bytes: codificar('não é json') }));
  assert.deepEqual(fotografia(s.env), antes);
});

// ── a rota: hostname e âmbitos ───────────────────────────────────────────

test('o hostname da app responde 404 ao caminho do webhook, sem efeitos', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  const r = await s.enviar({ url: 'https://app.exemplo/v1/shopify/webhooks' });
  recusa(r, 404, 'Não encontrado.');
  assert.deepEqual(fotografia(s.env), antes);
});

test('no hostname de agente, só o caminho exato; fora de /v1/* continua a ser 404', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  for (const caminho of ['/v1/shopify/webhooks/', '/v1/shopify/outro', '/v1/shopify',
    '/shopify/webhooks', '/api/shopify/webhooks', '/']) {
    recusa(await s.enviar({ url: `https://agente.exemplo${caminho}` }), 404, 'Não encontrado.');
  }
  assert.deepEqual(fotografia(s.env), antes);
});

test('o webhook nunca lê o Authorization: bearer válido sem HMAC é 401; bearer inútil com HMAC é 200', async () => {
  const s = await montar();
  const token = await criarAgentToken(s.env.APP_DB, { storeId: LOJA_A.id });
  const antes = fotografia(s.env);
  recusa(await s.uninstalled({ hmac: null, bearer: token }), 401, MSG_NAO_VERIFICADO);
  recusa(await s.uninstalled({ hmac: 'AAAA', bearer: token }), 401, MSG_NAO_VERIFICADO);
  assert.deepEqual(fotografia(s.env), antes);
  sucesso(await s.enviar({
    shop: SHOP_DESCONHECIDA, corpo: corpoUninstalled(SHOP_DESCONHECIDA), bearer: 'lixo',
  }));
});

test('as rotas bearer continuam a exigir bearer mesmo com um HMAC válido', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  for (const caminho of ['/v1/estado', '/v1/comandos', '/v1/credenciais', '/v1/provisioning/claim']) {
    const r = await s.enviar({ url: `https://agente.exemplo${caminho}` });
    assert.ok([401, 405].includes(r.estado), `${caminho}: ${r.estado}`);
    assert.notEqual(r.estado, 200);
  }
  const estado = await s.enviar({ url: 'https://agente.exemplo/v1/estado' });
  assert.equal(estado.estado, 401, estado.texto);
  assert.deepEqual(fotografia(s.env), antes);
});

// ── app/uninstalled ──────────────────────────────────────────────────────

test('app/uninstalled: credencial shopify apagada, integração desligada, audit único', async () => {
  const s = await montar();
  const antesB = { i: integracaoDe(s.env, LOJA_B.id), c: credenciais(s.env).filter((c) => c.store_id === LOJA_B.id) };
  const ms = credenciais(s.env).find((c) => c.store_id === LOJA_A.id && c.provider === 'microsoft');

  s.relogio.agora = new Date('2026-10-08T09:30:00.000Z');
  sucesso(await s.uninstalled());

  assert.equal(await credencialDe(s.env, s.keystore, LOJA_A.id), null);
  assert.equal(await credencialDe(s.env, s.keystore, LOJA_A.id, 'microsoft'), 'ms_token_secreto_loja_a');
  assert.deepEqual(
    credenciais(s.env).find((c) => c.store_id === LOJA_A.id && c.provider === 'microsoft'), ms,
  );

  const integracao = integracaoDe(s.env, LOJA_A.id);
  assert.equal(integracao.estado, ESTADO_DESLIGADO);
  assert.equal(integracao.estado, 'desligado');
  assert.equal(integracao.atualizado_em, '2026-10-08T09:30:00.000Z');
  assert.deepEqual(JSON.parse(integracao.metadata), {
    shop_desligada: SHOP_X, desligada_em: '2026-10-08T09:30:00.000Z',
  });
  assert.equal(
    linhas(s.env, "SELECT json_extract(metadata, '$.shop') AS shop FROM integrations WHERE store_id = ?",
      LOJA_A.id)[0].shop,
    null,
  );

  const registos = auditDe(s.env, 'shopify.desinstalada');
  assert.equal(registos.length, 1);
  assert.equal(registos[0].store_id, LOJA_A.id);
  assert.equal(registos[0].ator, 'shopify');
  assert.equal(registos[0].alvo, SHOP_X);
  assert.equal(registos[0].antes, null);
  assert.equal(registos[0].depois, null);
  assert.equal(registos[0].em, '2026-10-08T09:30:00.000Z');
  assert.match(registos[0].id, /^shopify-webhook:[0-9a-f]{64}$/);
  assert.equal(audit(s.env).length, 1);

  // A outra loja, intacta.
  assert.deepEqual(integracaoDe(s.env, LOJA_B.id), antesB.i);
  assert.deepEqual(credenciais(s.env).filter((c) => c.store_id === LOJA_B.id), antesB.c);
  assert.equal(await tokenGuardado(s.env, s.keystore, LOJA_B.id), tokenDe(LOJA_B.id));
  assert.equal(s.rede.chamadas.length, 1);
});

test('depois da desinstalação a shop fica livre: outra loja liga-a e a mesma loja pode religar', async () => {
  const s = await montar();
  sucesso(await s.uninstalled());
  // O índice único 0008: antes seria uma violação; agora é livre.
  const nova = JSON.stringify({ shop: SHOP_X, scopes: ['read_orders'] });
  await s.env.APP_DB.prepare(
    "UPDATE integrations SET metadata = ?, estado = 'ligado' WHERE store_id = ? AND provider = 'shopify'",
  ).bind(nova, LOJA_B.id).run();
  assert.equal(metadataDe(s.env, LOJA_B.id).shop, SHOP_X);
  // E a loja A, que tinha desinstalado, volta a ligar-se a outra shop.
  await s.env.APP_DB.prepare(
    "UPDATE integrations SET metadata = ?, estado = 'ligado' WHERE store_id = ? AND provider = 'shopify'",
  ).bind(JSON.stringify({ shop: SHOP_Z }), LOJA_A.id).run();
  assert.equal(metadataDe(s.env, LOJA_A.id).shop, SHOP_Z);
});

test('app/uninstalled: a segunda entrega do mesmo webhook-id não muda nada', async () => {
  const s = await montar();
  sucesso(await s.uninstalled({ id: 'entrega-1' }));
  const depoisDaPrimeira = fotografia(s.env);
  sucesso(await s.uninstalled({ id: 'entrega-1' }));
  assert.deepEqual(fotografia(s.env), depoisDaPrimeira);
  assert.equal(auditDe(s.env, 'shopify.desinstalada').length, 1);
  // Outro id, mesma shop já desligada: nada a desligar, nada a gravar.
  sucesso(await s.uninstalled({ id: 'entrega-2' }));
  assert.deepEqual(fotografia(s.env), depoisDaPrimeira);
});

test('o replay não toca na loja que entretanto ligou a mesma shop', async () => {
  const s = await montar();
  sucesso(await s.uninstalled({ id: 'entrega-1' }));
  await s.env.APP_DB.prepare(
    "UPDATE integrations SET metadata = ?, estado = 'ligado' WHERE store_id = ? AND provider = 'shopify'",
  ).bind(JSON.stringify({ shop: SHOP_X }), LOJA_B.id).run();
  const antes = fotografia(s.env);
  sucesso(await s.uninstalled({ id: 'entrega-1' }));
  assert.deepEqual(fotografia(s.env), antes);
  assert.equal(integracaoDe(s.env, LOJA_B.id).estado, 'ligado');
  assert.equal(await tokenGuardado(s.env, s.keystore, LOJA_B.id), tokenDe(LOJA_B.id));
});

test('a corrida de duas entregas do mesmo id: a violação da PK do audit é o replay', async () => {
  const s = await montar();
  sucesso(await s.uninstalled({ id: 'corrida' }));
  const antes = fotografia(s.env);
  // O caminho rápido «cego»: a segunda entrega passa-o e a PK do audit decide.
  const cego = {
    ...s.env,
    APP_DB: {
      ...s.env.APP_DB,
      prepare(sql) {
        if (sql.includes('FROM audit_log WHERE id = ?') && sql.includes('repetida')) {
          return { bind() { return this; }, async first() { return null; } };
        }
        return s.env.APP_DB.prepare(sql);
      },
    },
  };
  // Para a violação ocorrer a shop tem de voltar a estar ligada à loja A.
  await s.env.APP_DB.prepare(
    "UPDATE integrations SET metadata = ?, estado = 'ligado' WHERE store_id = ? AND provider = 'shopify'",
  ).bind(JSON.stringify({ shop: SHOP_X }), LOJA_A.id).run();
  await guardarCredencial(s.env.APP_DB, s.keystore, {
    storeId: LOJA_A.id, provider: 'shopify',
    valor: valorDaCredencial('novo-token-da-loja-a', SHOP_X), agora: AGORA,
  });
  const comReligacao = fotografia(s.env);
  assert.notDeepEqual(comReligacao, antes);
  sucesso(await s.uninstalled({ id: 'corrida', ambiente: cego }));
  // Rollback do batch inteiro: a ligação nova está como estava.
  assert.deepEqual(fotografia(s.env), comReligacao);
  assert.equal(await tokenGuardado(s.env, s.keystore, LOJA_A.id), 'novo-token-da-loja-a');
  assert.equal(auditDe(s.env, 'shopify.desinstalada').length, 1);
});

test('isolamento A/B: o webhook de uma shop nunca toca na loja de outra', async () => {
  const s = await montar();
  const antesA = {
    i: integracaoDe(s.env, LOJA_A.id),
    c: credenciais(s.env).filter((c) => c.store_id === LOJA_A.id),
  };
  sucesso(await s.uninstalled({ shop: SHOP_Y, corpo: corpoUninstalled(SHOP_Y) }));
  assert.deepEqual(integracaoDe(s.env, LOJA_A.id), antesA.i);
  assert.deepEqual(credenciais(s.env).filter((c) => c.store_id === LOJA_A.id), antesA.c);
  assert.equal(integracaoDe(s.env, LOJA_B.id).estado, 'desligado');
  assert.equal(await credencialDe(s.env, s.keystore, LOJA_B.id), null);
  assert.equal(auditDe(s.env, 'shopify.desinstalada')[0].store_id, LOJA_B.id);
});

test('shop desconhecida: 200 e nenhuma escrita, em todos os tópicos', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  const shop = SHOP_DESCONHECIDA;
  sucesso(await s.uninstalled({ shop, corpo: corpoUninstalled(shop) }));
  sucesso(await s.shopRedact({ shop }));
  sucesso(await s.dataRequest({ shop }));
  sucesso(await s.customersRedact({ shop }));
  assert.deepEqual(fotografia(s.env), antes);
});

// ── shop/redact ──────────────────────────────────────────────────────────

test('shop/redact com a shop ligada: credencial apagada, integração desligada com metadata vazia', async () => {
  const s = await montar();
  const antesB = integracaoDe(s.env, LOJA_B.id);
  sucesso(await s.shopRedact());
  assert.equal(await credencialDe(s.env, s.keystore, LOJA_A.id), null);
  assert.equal(await credencialDe(s.env, s.keystore, LOJA_A.id, 'microsoft'), 'ms_token_secreto_loja_a');
  const integracao = integracaoDe(s.env, LOJA_A.id);
  assert.equal(integracao.estado, 'desligado');
  assert.equal(integracao.metadata, '{}');
  const registos = auditDe(s.env, 'shopify.shop_redact');
  assert.equal(registos.length, 1);
  assert.equal(registos[0].store_id, LOJA_A.id);
  assert.equal(registos[0].alvo, SHOP_X);
  assert.deepEqual(JSON.parse(registos[0].depois), { shop_id: SHOP_ID });
  assert.equal(audit(s.env).length, 1);
  assert.deepEqual(integracaoDe(s.env, LOJA_B.id), antesB);
  assert.equal(await tokenGuardado(s.env, s.keystore, LOJA_B.id), tokenDe(LOJA_B.id));
});

test('shop/redact depois da desinstalação: rasto limpo, metadata vazia, um registo de cada', async () => {
  const s = await montar();
  sucesso(await s.uninstalled({ id: 'u-1' }));
  assert.ok(integracoes(s.env).some((i) => i.metadata.includes('shop_desligada')));
  sucesso(await s.shopRedact({ id: 'r-1' }));
  assert.equal(auditDe(s.env, 'shopify.desinstalada').length, 1);
  assert.equal(auditDe(s.env, 'shopify.shop_redact').length, 1);
  assert.equal(integracaoDe(s.env, LOJA_A.id).metadata, '{}');
  assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'desligado');
  assert.ok(integracoes(s.env).every((i) => !i.metadata.includes('shop_desligada')));
  assert.equal(await credencialDe(s.env, s.keystore, LOJA_A.id), null);
  // O rasto já não existe: um segundo shop/redact (id novo) não tem a quem tocar.
  const antes = fotografia(s.env);
  sucesso(await s.shopRedact({ id: 'r-2' }));
  assert.deepEqual(fotografia(s.env), antes);
});

test('shop/redact: a mesma entrega repetida não duplica', async () => {
  const s = await montar();
  sucesso(await s.shopRedact({ id: 'r-1' }));
  const antes = fotografia(s.env);
  sucesso(await s.shopRedact({ id: 'r-1' }));
  assert.deepEqual(fotografia(s.env), antes);
  assert.equal(auditDe(s.env, 'shopify.shop_redact').length, 1);
});

test('shop/redact limpa o rasto da shop em todas as lojas que a desinstalaram', async () => {
  const s = await montar();
  sucesso(await s.uninstalled({ id: 'u-a' }));
  // A loja B liga a shop X (com o token dessa shop, como o callback faria).
  await s.reinstalar(LOJA_B.id, SHOP_X, 'shpat_token_b_da_shop_x');
  s.relogio.agora = new Date('2026-10-08T10:00:00.000Z');
  sucesso(await s.uninstalled({ id: 'u-b' }));
  assert.equal(metadataDe(s.env, LOJA_A.id).shop_desligada, SHOP_X);
  assert.equal(metadataDe(s.env, LOJA_B.id).shop_desligada, SHOP_X);
  sucesso(await s.shopRedact({ id: 'r-1' }));
  assert.ok(integracoes(s.env).every((i) => !i.metadata.includes('shop_desligada')));
  assert.equal(integracaoDe(s.env, LOJA_A.id).metadata, '{}');
  assert.equal(integracaoDe(s.env, LOJA_B.id).metadata, '{}');
  assert.equal(auditDe(s.env, 'shopify.shop_redact')[0].store_id, LOJA_B.id);
});

// ── MRA-05-2: o lifecycle do app/uninstalled ─────────────────────────────

// O que um token nunca pode ser: parte do URL, de uma resposta, de um header de
// resposta ou do audit.
function semToken(s, respostas, tokens) {
  const visivel = [
    JSON.stringify(audit(s.env)),
    ...respostas.map((r) => `${r.texto} ${JSON.stringify([...r.resposta.headers])}`),
    ...s.rede.chamadas.map((c) => c.url),
  ].join('\n');
  for (const token of tokens) assert.ok(!visivel.includes(token), `vazou: ${token}`);
}

test('uninstall da instalação ATUAL (a Shopify recusa o token): desliga, revoga, liberta a shop', async () => {
  const s = await montar();
  const ms = credenciais(s.env).find((c) => c.store_id === LOJA_A.id && c.provider === 'microsoft');
  const r = await s.uninstalled({ id: 'u-atual' });
  sucesso(r);

  // Uma só chamada, ao URL exato da shop canónica, só com o cabeçalho exigido.
  assert.equal(s.rede.chamadas.length, 1);
  const { url, init } = s.rede.chamadas[0];
  assert.equal(url, URL_VERIFICACAO(SHOP_X));
  assert.equal(init.method, 'GET');
  assert.deepEqual(init.headers, {
    'X-Shopify-Access-Token': tokenDe(LOJA_A.id), Accept: 'application/json',
  });
  assert.equal(init.body, undefined);
  assert.equal(init.redirect, 'manual');
  assert.ok(init.signal instanceof AbortSignal);

  assert.equal(await credencialDe(s.env, s.keystore, LOJA_A.id), null);
  assert.equal(integracaoDe(s.env, LOJA_A.id).estado, ESTADO_DESLIGADO);
  assert.equal(metadataDe(s.env, LOJA_A.id).shop, undefined);
  assert.equal(metadataDe(s.env, LOJA_A.id).shop_desligada, SHOP_X);
  assert.equal(auditDe(s.env, 'shopify.desinstalada').length, 1);
  assert.equal(audit(s.env).length, 1);
  assert.deepEqual(
    credenciais(s.env).find((c) => c.store_id === LOJA_A.id && c.provider === 'microsoft'), ms,
  );
  semToken(s, [r], [tokenDe(LOJA_A.id), tokenDe(LOJA_B.id)]);
});

test('uninstall ATRASADO depois da reinstalação: ignorado; credencial e integração novas intactas', async () => {
  const s = await montar();
  await s.reinstalar(LOJA_A.id, SHOP_X, 'shpat_token_novo_da_loja_a');
  s.responderCom(200); // o token novo ainda vale: o uninstall é de uma instalação anterior
  const credencialAntes = linhaCredencial(s.env, LOJA_A.id);
  const integracaoAntes = integracaoDe(s.env, LOJA_A.id);
  assert.equal(credencialAntes.credential_revision, 2);

  const r = await s.uninstalled({ id: 'u-velho' });
  sucesso(r);
  assert.equal(s.rede.chamadas.length, 1);
  assert.equal(s.rede.chamadas[0].url, URL_VERIFICACAO(SHOP_X));
  // A verificação usa o token NOVO, o único guardado.
  assert.equal(
    s.rede.chamadas[0].init.headers['X-Shopify-Access-Token'], 'shpat_token_novo_da_loja_a',
  );
  assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), credencialAntes);
  assert.deepEqual(integracaoDe(s.env, LOJA_A.id), integracaoAntes);
  assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'ligado');
  assert.equal(metadataDe(s.env, LOJA_A.id).shop, SHOP_X);
  assert.equal(await tokenGuardado(s.env, s.keystore, LOJA_A.id), 'shpat_token_novo_da_loja_a');

  assert.equal(auditDe(s.env, 'shopify.desinstalada').length, 0);
  const ignorados = auditDe(s.env, 'shopify.desinstalacao_ignorada');
  assert.equal(ignorados.length, 1);
  assert.equal(audit(s.env).length, 1);
  assert.equal(ignorados[0].store_id, LOJA_A.id);
  assert.equal(ignorados[0].alvo, SHOP_X);
  assert.match(ignorados[0].id, /^shopify-webhook:[0-9a-f]{64}$/);
  assert.deepEqual(JSON.parse(ignorados[0].depois), { motivo: 'instalacao_atual_valida' });

  // O replay do mesmo webhook-id: nenhuma chamada, nenhum efeito.
  const depois = fotografia(s.env);
  sucesso(await s.uninstalled({ id: 'u-velho' }));
  assert.equal(s.rede.chamadas.length, 1);
  assert.deepEqual(fotografia(s.env), depois);
  semToken(s, [r], ['shpat_token_novo_da_loja_a', tokenDe(LOJA_A.id)]);
});

test('entregas fora de ordem: uninstall antigo, reinstalação, uninstall antigo de novo', async () => {
  const s = await montar();
  // 1. O uninstall legítimo da primeira instalação é aplicado.
  sucesso(await s.uninstalled({ id: 'u-antigo' }));
  assert.equal(s.rede.chamadas.length, 1);
  assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'desligado');
  // 2. A shop é reinstalada (token novo).
  await s.reinstalar(LOJA_A.id, SHOP_X, 'shpat_token_reinstalado');
  s.responderCom(200);
  const instalacaoNova = {
    credencial: linhaCredencial(s.env, LOJA_A.id), integracao: integracaoDe(s.env, LOJA_A.id),
    audit: audit(s.env),
  };
  // 3. O mesmo uninstall chega de novo: replay, sem rede e sem efeitos.
  sucesso(await s.uninstalled({ id: 'u-antigo' }));
  assert.equal(s.rede.chamadas.length, 1);
  // 4. Outro uninstall da instalação anterior (outro webhook-id): a Shopify
  // confirma o token novo, logo é ignorado.
  sucesso(await s.uninstalled({ id: 'u-antigo-2' }));
  assert.equal(s.rede.chamadas.length, 2);
  assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), instalacaoNova.credencial);
  assert.deepEqual(integracaoDe(s.env, LOJA_A.id), instalacaoNova.integracao);
  assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'ligado');
  assert.equal(await tokenGuardado(s.env, s.keystore, LOJA_A.id), 'shpat_token_reinstalado');
  assert.equal(auditDe(s.env, 'shopify.desinstalada').length, 1);
  assert.equal(auditDe(s.env, 'shopify.desinstalacao_ignorada').length, 1);
  assert.equal(audit(s.env).length, instalacaoNova.audit.length + 1);
});

test('replay do uninstall legítimo: idempotente, uma só chamada no total', async () => {
  const s = await montar();
  sucesso(await s.uninstalled({ id: 'u-1' }));
  const depois = fotografia(s.env);
  sucesso(await s.uninstalled({ id: 'u-1' }));
  sucesso(await s.uninstalled({ id: 'u-1' }));
  assert.equal(s.rede.chamadas.length, 1);
  assert.deepEqual(fotografia(s.env), depois);
  // Outro id para uma shop já desligada: nada a verificar, nada a gravar.
  sucesso(await s.uninstalled({ id: 'u-2' }));
  assert.equal(s.rede.chamadas.length, 1);
  assert.deepEqual(fotografia(s.env), depois);
});

// Cada caso devolve o que a rede falsa faz: uma Response, null, ou uma falha.
const falhasDeVerificacao = (token) => ({
  'erro de rede com o token na mensagem': () => { throw new Error(`ligação recusada com ${token}`); },
  'timeout': () => { throw new DOMException('o prazo esgotou', 'TimeoutError'); },
  'abort': () => { throw new DOMException('abortado', 'AbortError'); },
  'resposta nula': () => null,
  '500': () => new Response('erro interno', { status: 500 }),
  '502': () => new Response(null, { status: 502 }),
  '503': () => new Response(null, { status: 503 }),
  '429': () => new Response(null, { status: 429 }),
  '402': () => new Response(null, { status: 402 }),
  '403': () => new Response(null, { status: 403 }),
  '404': () => new Response(null, { status: 404 }),
  '423': () => new Response(null, { status: 423 }),
  '302': () => new Response(null, { status: 302, headers: { Location: 'https://evil.example/' } }),
  '204': () => new Response(null, { status: 204 }),
});

test('falha na verificação do uninstall: 503, sem efeitos, sem vazar o token; a reentrega com 401 aplica', async () => {
  const s = await montar();
  const token = tokenDe(LOJA_A.id);
  const antes = fotografia(s.env);
  const respostas = [];
  let chamadas = 0;
  for (const [nome, responder] of Object.entries(falhasDeVerificacao(token))) {
    s.rede.responder = responder;
    const r = await s.uninstalled({ id: `falha-${chamadas}` });
    respostas.push(r);
    recusa(r, 503, MSG_POR_CONFIRMAR);
    chamadas += 1;
    assert.equal(s.rede.chamadas.length, chamadas, nome);
    assert.deepEqual(fotografia(s.env), antes, nome);
  }
  semToken(s, respostas, [token]);
  // O audit não guarda a falha: só o 503. A Shopify reenvia, e o 401 aplica.
  assert.equal(audit(s.env).length, 0);
  s.responderCom(401);
  sucesso(await s.uninstalled({ id: 'falha-1' })); // a reentrega do caso «timeout»
  assert.equal(s.rede.chamadas.length, chamadas + 1);
  assert.equal(auditDe(s.env, 'shopify.desinstalada').length, 1);
  assert.equal(await credencialDe(s.env, s.keystore, LOJA_A.id), null);
  assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'desligado');
});

test('a falha de rede com o token na mensagem nunca chega ao erro devolvido', async () => {
  const token = tokenDe(LOJA_A.id);
  const direto = await verificarInstalacaoAtual({
    shop: SHOP_X, accessToken: token, buscar: async () => { throw new Error(`falhou ${token}`); },
  }).catch((e) => e);
  assert.ok(direto instanceof ErroHttp);
  assert.equal(direto.estado, 503);
  assert.equal(direto.message, MSG_POR_CONFIRMAR);
  assert.equal(direto.cause, undefined);
  assert.ok(!JSON.stringify(direto, Object.getOwnPropertyNames(direto)).includes(token));
});

test('token expirável já expirado: 503 sem rede e sem efeitos; ainda válido: verifica', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  const expirada = valorDaCredencial(tokenDe(LOJA_A.id), SHOP_X, {
    expires_at: new Date(AGORA.getTime() - 1000).toISOString(), refresh_token: 'shprt_refresh',
  });
  await guardarCredencial(s.env.APP_DB, s.keystore, {
    storeId: LOJA_A.id, provider: 'shopify', valor: expirada, agora: AGORA,
  });
  const comExpirada = fotografia(s.env);
  assert.notDeepEqual(comExpirada, antes);
  recusa(await s.uninstalled({ id: 'u-exp' }), 503, MSG_POR_CONFIRMAR);
  recusa(await s.shopRedact({ id: 'r-exp' }), 503, MSG_POR_CONFIRMAR);
  assert.equal(s.rede.chamadas.length, 0);
  assert.deepEqual(fotografia(s.env), comExpirada);

  // expires_at que não é uma data: também não há prova.
  await guardarCredencial(s.env.APP_DB, s.keystore, {
    storeId: LOJA_A.id, provider: 'shopify',
    valor: valorDaCredencial(tokenDe(LOJA_A.id), SHOP_X, { expires_at: 'amanhã' }), agora: AGORA,
  });
  recusa(await s.uninstalled({ id: 'u-exp-2' }), 503, MSG_POR_CONFIRMAR);
  assert.equal(s.rede.chamadas.length, 0);

  // Ainda por expirar: é verificado como qualquer outro.
  await guardarCredencial(s.env.APP_DB, s.keystore, {
    storeId: LOJA_A.id, provider: 'shopify',
    valor: valorDaCredencial(tokenDe(LOJA_A.id), SHOP_X, {
      expires_at: new Date(AGORA.getTime() + 3600_000).toISOString(), refresh_token: 'shprt_refresh',
    }),
    agora: AGORA,
  });
  sucesso(await s.uninstalled({ id: 'u-exp-3' }));
  assert.equal(s.rede.chamadas.length, 1);
  assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'desligado');
});

test('sem KEK, ou com credencial ilegível: 500 genérico, sem rede e sem efeitos', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  for (const topico of ['uninstalled', 'shopRedact']) {
    const semKek = { ...s.env, CREDENTIALS_KEKS: undefined };
    recusa(await s[topico]({ id: `sem-kek-${topico}`, ambiente: semKek }), 500, MSG_GENERICA);
    const kekMa = { ...s.env, CREDENTIALS_KEKS: 'não é json' };
    recusa(await s[topico]({ id: `kek-ma-${topico}`, ambiente: kekMa }), 500, MSG_GENERICA);
  }
  assert.equal(s.rede.chamadas.length, 0);
  assert.deepEqual(fotografia(s.env), antes);

  // Valor que não é JSON, sem access_token, ou de outra shop.
  for (const valor of ['shpat_cru_sem_json', JSON.stringify({ scope: 'read_orders', shop: SHOP_X }),
    JSON.stringify({ access_token: '', shop: SHOP_X }), JSON.stringify([]),
    valorDaCredencial('shpat_de_outra_shop', SHOP_Y)]) {
    await guardarCredencial(s.env.APP_DB, s.keystore, {
      storeId: LOJA_A.id, provider: 'shopify', valor, agora: AGORA,
    });
    const comValor = fotografia(s.env);
    recusa(await s.uninstalled({ id: `ilegivel-${valor.length}` }), 500, MSG_GENERICA);
    recusa(await s.shopRedact({ id: `ilegivel-r-${valor.length}` }), 500, MSG_GENERICA);
    assert.equal(s.rede.chamadas.length, 0);
    assert.deepEqual(fotografia(s.env), comValor);
  }
});

test('integração ligada sem credencial: não há token a provar, o uninstall aplica-se sem rede', async () => {
  const s = await montar();
  await revogarCredencial(s.env.APP_DB, LOJA_A.id, 'shopify');
  sucesso(await s.uninstalled({ id: 'u-sem-credencial' }));
  assert.equal(s.rede.chamadas.length, 0);
  assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'desligado');
  assert.equal(auditDe(s.env, 'shopify.desinstalada').length, 1);
});

test('reinstalação concorrente durante a verificação: o batch não escreve nada (upsert e DELETE + INSERT)', async () => {
  for (const apagarAntes of [false, true]) {
    for (const topico of ['uninstalled', 'shopRedact']) {
      const s = await montar();
      const base = audit(s.env).length;
      // A Shopify responde 401 ao token ANTIGO, mas a reinstalação grava-se
      // enquanto a chamada está em curso.
      s.rede.durante = () => s.reinstalar(LOJA_A.id, SHOP_X, 'shpat_token_da_corrida', { apagarAntes });
      sucesso(await s[topico]({ id: `corrida-${topico}` }));
      assert.equal(s.rede.chamadas.length, 1);
      assert.equal(s.rede.chamadas[0].init.headers['X-Shopify-Access-Token'], tokenDe(LOJA_A.id));

      const nota = `${topico} apagarAntes=${apagarAntes}`;
      assert.equal(await tokenGuardado(s.env, s.keystore, LOJA_A.id), 'shpat_token_da_corrida', nota);
      assert.equal(linhaCredencial(s.env, LOJA_A.id).credential_revision, apagarAntes ? 1 : 2, nota);
      assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'ligado', nota);
      assert.equal(metadataDe(s.env, LOJA_A.id).shop, SHOP_X, nota);
      assert.equal(audit(s.env).length, base, nota);
      // E o replay desta entrega, já com o token novo e 200, ignora-a.
      s.rede.durante = null;
      s.responderCom(200);
      sucesso(await s[topico]({ id: `corrida-${topico}` }));
      assert.equal(await tokenGuardado(s.env, s.keystore, LOJA_A.id), 'shpat_token_da_corrida', nota);
      assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'ligado', nota);
    }
  }
});

test('reinstalação concorrente durante uma verificação que responde 200: o audit ignorado não se escreve', async () => {
  for (const apagarAntes of [false, true]) {
    for (const topico of ['uninstalled', 'shopRedact']) {
      const s = await montar();
      const base = audit(s.env).length;
      // A Shopify diz que o token lido ainda vale (200), mas a credencial é
      // substituída enquanto a chamada está em curso: o audit de «ignorado» não
      // pode ser escrito para a instalação nova, nem gastar o webhook-id.
      s.responderCom(200);
      s.rede.durante = () => s.reinstalar(LOJA_A.id, SHOP_X, 'shpat_token_da_corrida', { apagarAntes });
      sucesso(await s[topico]({ id: `corrida200-${topico}` }));
      const nota = `${topico} apagarAntes=${apagarAntes}`;
      assert.equal(s.rede.chamadas.length, 1, nota);
      assert.equal(audit(s.env).length, base, nota);
      assert.equal(await tokenGuardado(s.env, s.keystore, LOJA_A.id), 'shpat_token_da_corrida', nota);
      assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'ligado', nota);
      // O webhook-id não foi gasto: a reentrega (já com o token novo) fica
      // registada como ignorada, sem tocar na instalação.
      s.rede.durante = null;
      sucesso(await s[topico]({ id: `corrida200-${topico}` }));
      assert.equal(audit(s.env).length, base + 1, nota);
      assert.equal(await tokenGuardado(s.env, s.keystore, LOJA_A.id), 'shpat_token_da_corrida', nota);
      assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'ligado', nota);
    }
  }
});

test('zero chamadas à rede: shop desconhecida, customers/*, tópico desconhecido e replay', async () => {
  const s = await montar();
  const shop = SHOP_DESCONHECIDA;
  sucesso(await s.uninstalled({ shop, corpo: corpoUninstalled(shop) }));
  sucesso(await s.shopRedact({ shop }));
  sucesso(await s.dataRequest({ shop }));
  sucesso(await s.customersRedact({ shop }));
  // customers/* com a shop ligada.
  sucesso(await s.dataRequest({ id: 'dr-ligada' }));
  sucesso(await s.customersRedact({ id: 'cr-ligada' }));
  // Tópico desconhecido, mesmo com a shop ligada e um corpo de uninstall.
  sucesso(await s.enviar({ topico: 'orders/create', corpo: corpoUninstalled(SHOP_X) }));
  assert.equal(s.rede.chamadas.length, 0);
  // Replay: uma chamada na primeira entrega, nenhuma nas seguintes.
  sucesso(await s.uninstalled({ id: 'u-1' }));
  sucesso(await s.uninstalled({ id: 'u-1' }));
  assert.equal(s.rede.chamadas.length, 1);
  // Pelo rasto, o shop/redact também não faz rede.
  sucesso(await s.shopRedact({ id: 'r-rasto' }));
  assert.equal(s.rede.chamadas.length, 1);
  assert.equal(auditDe(s.env, 'shopify.shop_redact').length, 1);
});

test('só uma chamada por entrega relevante, a cada tópico com a shop ligada', async () => {
  const s = await montar();
  s.responderCom(200);
  sucesso(await s.uninstalled({ id: 'u-1' }));
  sucesso(await s.shopRedact({ id: 'r-1' }));
  assert.equal(s.rede.chamadas.length, 2);
  assert.deepEqual(s.rede.chamadas.map((c) => c.url), [URL_VERIFICACAO(SHOP_X), URL_VERIFICACAO(SHOP_X)]);
});

// ── MRA-05-2: shop/redact ────────────────────────────────────────────────

test('shop/redact com a shop ligada e a Shopify a recusar o token: como antes, com uma chamada', async () => {
  const s = await montar();
  sucesso(await s.shopRedact({ id: 'r-401' }));
  assert.equal(s.rede.chamadas.length, 1);
  assert.equal(s.rede.chamadas[0].url, URL_VERIFICACAO(SHOP_X));
  assert.equal(await credencialDe(s.env, s.keystore, LOJA_A.id), null);
  assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'desligado');
  assert.equal(integracaoDe(s.env, LOJA_A.id).metadata, '{}');
  assert.equal(auditDe(s.env, 'shopify.shop_redact').length, 1);
  assert.equal(audit(s.env).length, 1);
});

test('shop/redact ATRASADO com a instalação nova válida (200): só o audit shop_redact_ignorado', async () => {
  const s = await montar();
  await s.reinstalar(LOJA_A.id, SHOP_X, 'shpat_token_novo_da_loja_a');
  s.responderCom(200);
  const credencialAntes = linhaCredencial(s.env, LOJA_A.id);
  const integracaoAntes = integracaoDe(s.env, LOJA_A.id);
  const r = await s.shopRedact({ id: 'r-velho' });
  sucesso(r);
  assert.equal(s.rede.chamadas.length, 1);
  assert.deepEqual(linhaCredencial(s.env, LOJA_A.id), credencialAntes);
  assert.deepEqual(integracaoDe(s.env, LOJA_A.id), integracaoAntes);
  assert.equal(auditDe(s.env, 'shopify.shop_redact').length, 0);
  const ignorados = auditDe(s.env, 'shopify.shop_redact_ignorado');
  assert.equal(ignorados.length, 1);
  assert.equal(audit(s.env).length, 1);
  assert.equal(ignorados[0].store_id, LOJA_A.id);
  assert.equal(ignorados[0].alvo, SHOP_X);
  assert.deepEqual(JSON.parse(ignorados[0].depois), {
    shop_id: SHOP_ID, motivo: 'instalacao_atual_valida',
  });
  // Replay: sem chamada e sem efeitos.
  const depois = fotografia(s.env);
  sucesso(await s.shopRedact({ id: 'r-velho' }));
  assert.equal(s.rede.chamadas.length, 1);
  assert.deepEqual(fotografia(s.env), depois);
  semToken(s, [r], ['shpat_token_novo_da_loja_a']);
});

test('shop/redact depois do uninstall (rasto): sem rede, como antes', async () => {
  const s = await montar();
  sucesso(await s.uninstalled({ id: 'u-1' }));
  assert.equal(s.rede.chamadas.length, 1);
  s.responderCom(500); // nunca é consultada
  sucesso(await s.shopRedact({ id: 'r-1' }));
  assert.equal(s.rede.chamadas.length, 1);
  assert.equal(auditDe(s.env, 'shopify.shop_redact').length, 1);
  assert.equal(integracaoDe(s.env, LOJA_A.id).metadata, '{}');
});

test('shop/redact pelo rasto: uma reinstalação entre o SELECT e o batch não é apagada', async () => {
  for (const apagarAntes of [false, true]) {
    const s = await montar();
    sucesso(await s.uninstalled({ id: 'u-1' }));
    const base = audit(s.env).length;
    // O batch embrulhado reinstala a shop no último instante antes de delegar.
    const reinstalaNoBatch = {
      ...s.env,
      APP_DB: {
        ...s.env.APP_DB,
        async batch(statements) {
          await s.reinstalar(LOJA_A.id, SHOP_X, 'shpat_token_do_ultimo_instante', { apagarAntes });
          return s.env.APP_DB.batch(statements);
        },
      },
    };
    sucesso(await s.shopRedact({ id: 'r-rasto', ambiente: reinstalaNoBatch }));
    assert.equal(s.rede.chamadas.length, 1);
    assert.equal(integracaoDe(s.env, LOJA_A.id).estado, 'ligado');
    assert.equal(metadataDe(s.env, LOJA_A.id).shop, SHOP_X);
    assert.equal(await tokenGuardado(s.env, s.keystore, LOJA_A.id), 'shpat_token_do_ultimo_instante');
    assert.equal(auditDe(s.env, 'shopify.shop_redact').length, 0);
    assert.equal(audit(s.env).length, base);
  }
});

test('shop/redact com a shop ligada e a verificação em falha: 503 sem efeitos; a reentrega aplica', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  s.rede.responder = () => { throw new Error(`falhou ${tokenDe(LOJA_A.id)}`); };
  const r = await s.shopRedact({ id: 'r-falha' });
  recusa(r, 503, MSG_POR_CONFIRMAR);
  assert.deepEqual(fotografia(s.env), antes);
  semToken(s, [r], [tokenDe(LOJA_A.id)]);
  s.responderCom(401);
  sucesso(await s.shopRedact({ id: 'r-falha' }));
  assert.equal(auditDe(s.env, 'shopify.shop_redact').length, 1);
  assert.equal(await credencialDe(s.env, s.keystore, LOJA_A.id), null);
});

// ── MRA-05-2: a primitiva de verificação ─────────────────────────────────

test('verificarInstalacaoAtual: 200 é válida, 401 é revogada, o resto é 503; o corpo nunca é lido', async () => {
  const chamadas = [];
  const com = (resposta) => async (url, init) => { chamadas.push({ url, init }); return resposta(); };
  const verificar = (buscar, extra = {}) => verificarInstalacaoAtual({
    shop: SHOP_X, accessToken: 'shpat_x', buscar, ...extra,
  });
  assert.equal(await verificar(com(() => new Response('{}', { status: 200 }))), 'valida');
  assert.equal(await verificar(com(() => new Response(null, { status: 401 }))), 'revogada');
  for (const estado of [400, 402, 403, 404, 423, 429, 500, 503, 302]) {
    await assert.rejects(
      verificar(com(() => new Response(null, { status: estado }))),
      (e) => e instanceof ErroHttp && e.estado === 503 && e.message === MSG_POR_CONFIRMAR,
      String(estado),
    );
  }
  // O corpo não é lido: é cancelado, e um cancel que falha não muda o resultado.
  let cancelado = 0;
  const comCorpo = (estado) => ({
    status: estado,
    body: { cancel: async () => { cancelado += 1; }, getReader: () => { throw new Error('lido'); } },
    text: () => { throw new Error('lido'); },
    json: () => { throw new Error('lido'); },
  });
  assert.equal(await verificar(com(() => comCorpo(200))), 'valida');
  assert.equal(await verificar(com(() => comCorpo(401))), 'revogada');
  assert.equal(cancelado, 2);
  const cancelFalha = { status: 401, body: { cancel: () => { throw new Error('boom'); } } };
  assert.equal(await verificar(com(() => cancelFalha)), 'revogada');

  // O timeout injetado vai no signal; o omisso é o curto de produção.
  assert.ok(TIMEOUT_VERIFICACAO_MS < 5000);
  assert.ok(chamadas.every((c) => c.init.signal instanceof AbortSignal));
  assert.ok(chamadas.every((c) => c.url === URL_VERIFICACAO(SHOP_X)));
  const comTimeout = await verificar(async (url, { signal }) => {
    // O timer do AbortSignal não segura o event loop: este segura-o até ao abort.
    const seguro = setTimeout(() => {}, 5000);
    try {
      await new Promise((resolver, rejeitar) => {
        signal.addEventListener('abort', () => rejeitar(signal.reason));
      });
    } finally {
      clearTimeout(seguro);
    }
  }, { timeoutMs: 5 }).catch((e) => e);
  assert.ok(comTimeout instanceof ErroHttp);
  assert.equal(comTimeout.estado, 503);

  // Erros de quem chama (não do pedido): TypeError.
  await assert.rejects(
    verificarInstalacaoAtual({ shop: 'LOJA-X.myshopify.com', accessToken: 't', buscar: async () => null }),
    TypeError,
  );
  await assert.rejects(
    verificarInstalacaoAtual({ shop: 'evil.example', accessToken: 't', buscar: async () => null }),
    TypeError,
  );
  await assert.rejects(verificarInstalacaoAtual({ shop: SHOP_X, accessToken: 't' }), TypeError);
});

// ── customers/* ──────────────────────────────────────────────────────────

test('customers/data_request: um registo pendente só com ids, sem tocar na integração', async () => {
  const s = await montar();
  const integracoesAntes = integracoes(s.env);
  const credenciaisAntes = credenciais(s.env);
  sucesso(await s.dataRequest());
  const registos = auditDe(s.env, 'shopify.customers_data_request');
  assert.equal(registos.length, 1);
  assert.equal(registos[0].store_id, LOJA_A.id);
  assert.equal(registos[0].ator, 'shopify');
  assert.equal(registos[0].alvo, SHOP_X);
  assert.deepEqual(JSON.parse(registos[0].depois), {
    estado: 'pendente', shop_id: SHOP_ID, customer_id: CLIENTE_ID,
    orders_requested: ENCOMENDAS, data_request_id: DATA_REQUEST_ID,
  });
  assert.equal(audit(s.env).length, 1);
  assert.deepEqual(integracoes(s.env), integracoesAntes);
  assert.deepEqual(credenciais(s.env), credenciaisAntes);
});

test('customers/redact: um registo pendente só com ids, sem tocar na integração', async () => {
  const s = await montar();
  const integracoesAntes = integracoes(s.env);
  const credenciaisAntes = credenciais(s.env);
  sucesso(await s.customersRedact());
  const registos = auditDe(s.env, 'shopify.customers_redact');
  assert.equal(registos.length, 1);
  assert.equal(registos[0].alvo, SHOP_X);
  assert.deepEqual(JSON.parse(registos[0].depois), {
    estado: 'pendente', shop_id: SHOP_ID, customer_id: CLIENTE_ID, orders_to_redact: ENCOMENDAS,
  });
  assert.deepEqual(integracoes(s.env), integracoesAntes);
  assert.deepEqual(credenciais(s.env), credenciaisAntes);
});

test('customers/*: encomendas e data_request ausentes dão lista vazia e nenhum id extra', async () => {
  const s = await montar();
  const semOpcionais = corpoDataRequest(SHOP_X);
  delete semOpcionais.orders_requested;
  delete semOpcionais.data_request;
  sucesso(await s.enviar({ topico: 'customers/data_request', corpo: semOpcionais }));
  assert.deepEqual(JSON.parse(auditDe(s.env, 'shopify.customers_data_request')[0].depois), {
    estado: 'pendente', shop_id: SHOP_ID, customer_id: CLIENTE_ID, orders_requested: [],
  });
  const semEncomendas = corpoCustomersRedact(SHOP_X);
  delete semEncomendas.orders_to_redact;
  sucesso(await s.enviar({ topico: 'customers/redact', corpo: semEncomendas }));
  assert.deepEqual(JSON.parse(auditDe(s.env, 'shopify.customers_redact')[0].depois), {
    estado: 'pendente', shop_id: SHOP_ID, customer_id: CLIENTE_ID, orders_to_redact: [],
  });
});

test('customers/*: o replay do mesmo webhook-id não duplica; outro id é outro pedido', async () => {
  const s = await montar();
  sucesso(await s.dataRequest({ id: 'dr-1' }));
  sucesso(await s.customersRedact({ id: 'cr-1' }));
  const antes = fotografia(s.env);
  sucesso(await s.dataRequest({ id: 'dr-1' }));
  sucesso(await s.customersRedact({ id: 'cr-1' }));
  assert.deepEqual(fotografia(s.env), antes);
  sucesso(await s.dataRequest({ id: 'dr-2' }));
  assert.equal(auditDe(s.env, 'shopify.customers_data_request').length, 2);
  assert.equal(auditDe(s.env, 'shopify.customers_redact').length, 1);
});

test('o mesmo webhook-id em tópicos diferentes não produz dois efeitos', async () => {
  const s = await montar();
  sucesso(await s.dataRequest({ id: 'partilhado' }));
  const antes = fotografia(s.env);
  sucesso(await s.customersRedact({ id: 'partilhado' }));
  assert.deepEqual(fotografia(s.env), antes);
});

test('customers/*: shop desconhecida é 200 sem escrita; uma loja que desinstalou ainda regista', async () => {
  const s = await montar();
  const antes = fotografia(s.env);
  sucesso(await s.dataRequest({ shop: SHOP_DESCONHECIDA }));
  sucesso(await s.customersRedact({ shop: SHOP_DESCONHECIDA }));
  assert.deepEqual(fotografia(s.env), antes);

  sucesso(await s.uninstalled({ id: 'u-1' }));
  sucesso(await s.dataRequest({ id: 'dr-1' }));
  const registos = auditDe(s.env, 'shopify.customers_data_request');
  assert.equal(registos.length, 1);
  assert.equal(registos[0].store_id, LOJA_A.id);
});

// ── privacidade ──────────────────────────────────────────────────────────

test('as respostas a shop conhecida e desconhecida são idênticas', async () => {
  const s = await montar();
  for (const [topico, corpo] of [
    ['customers/data_request', (shop) => corpoDataRequest(shop)],
    ['customers/redact', (shop) => corpoCustomersRedact(shop)],
    ['shop/redact', (shop) => corpoShopRedact(shop)],
    ['app/uninstalled', (shop) => corpoUninstalled(shop)],
  ]) {
    const conhecida = await s.enviar({ topico, shop: SHOP_Y, corpo: corpo(SHOP_Y) });
    const desconhecida = await s.enviar({
      topico, shop: SHOP_DESCONHECIDA, corpo: corpo(SHOP_DESCONHECIDA),
    });
    assert.equal(conhecida.estado, desconhecida.estado, topico);
    assert.equal(conhecida.texto, desconhecida.texto, topico);
    assert.deepEqual(
      [...conhecida.resposta.headers].sort(), [...desconhecida.resposta.headers].sort(), topico,
    );
    // A repetição da conhecida (replay) também é igual.
    const repetida = await s.enviar({ topico, shop: SHOP_Y, corpo: corpo(SHOP_Y), id: 'fixo' });
    const outra = await s.enviar({ topico, shop: SHOP_Y, corpo: corpo(SHOP_Y), id: 'fixo' });
    assert.deepEqual([...repetida.resposta.headers].sort(), [...outra.resposta.headers].sort());
    assert.equal(repetida.texto, outra.texto);
  }
});

test('nenhuma resposta nem linha do audit contém o corpo, o HMAC ou dados do cliente', async () => {
  const s = await montar();
  const enviados = [];
  const guardar = async (promessa) => {
    const r = await promessa;
    enviados.push(r);
    return r;
  };
  await guardar(s.dataRequest({ id: 'p-1' }));
  await guardar(s.customersRedact({ id: 'p-2' }));
  await guardar(s.shopRedact({ id: 'p-3' }));
  await guardar(s.uninstalled({ id: 'p-4', shop: SHOP_Y, corpo: corpoUninstalled(SHOP_Y) }));
  // E as recusas, que são as respostas que mais facilmente ecoariam algo.
  await guardar(s.dataRequest({ id: 'p-5', hmac: `${'B'.repeat(43)}=` }));
  await guardar(s.dataRequest({ id: 'p-6', corpo: { ...corpoDataRequest(SHOP_X), customer: { id: 'x', email: PII.email } } }));
  await guardar(s.enviar({ topico: 'customers/redact', bytes: codificar(`{"email":"${PII.email}"`) }));

  const proibidos = [
    ...Object.values(PII), SEGREDO, 'shpat_token', 'ms_token',
    ...enviados.map((r) => r.assinatura).filter(Boolean),
    ...enviados.map((r) => new TextDecoder().decode(r.bytes)),
  ];
  const visivel = [
    JSON.stringify(audit(s.env)),
    ...enviados.map((r) => `${r.texto} ${JSON.stringify([...r.resposta.headers])}`),
  ].join('\n');
  for (const proibido of proibidos) {
    assert.ok(!visivel.includes(proibido), `vazou: ${proibido.slice(0, 24)}`);
  }
  // O audit tem exatamente as ações esperadas, e nada de payload.
  assert.deepEqual(
    audit(s.env).map((l) => l.acao).sort(),
    ['shopify.customers_data_request', 'shopify.customers_redact', 'shopify.desinstalada',
      'shopify.shop_redact'],
  );
});

// ── primitivas reutilizáveis ─────────────────────────────────────────────

test('lerBytesLimitado devolve os bytes exatos (BOM e UTF-8 inválido incluídos)', async () => {
  const exatos = new Uint8Array([0xef, 0xbb, 0xbf, 0x7b, 0xff, 0xfe, 0x7d]);
  const pedido = (corpo) => ({
    headers: new Headers(),
    body: new ReadableStream({
      start(c) {
        c.enqueue(corpo.slice(0, 3));
        c.enqueue(corpo.slice(3));
        c.close();
      },
    }),
  });
  const bytes = await lerBytesLimitado(pedido(exatos), 64);
  assert.ok(bytes instanceof Uint8Array);
  assert.deepEqual([...bytes], [...exatos]);
  assert.deepEqual([...await lerBytesLimitado({ headers: new Headers(), body: null }, 8)], []);
  await assert.rejects(
    lerBytesLimitado(pedido(exatos), 6),
    (e) => e instanceof ErroHttp && e.estado === 413,
  );
  // lerCorpoLimitado mantém o comportamento: texto descodificado, BOM tirado.
  assert.equal(await lerCorpoLimitado(pedido(new Uint8Array([0xef, 0xbb, 0xbf, 0x7b, 0x7d])), 64), '{}');
  assert.equal(await lerCorpoLimitado({ headers: new Headers(), body: null }, 8), '');
});

test('registoStatement aceita um id fixo e, sem ele, gera um novo', async () => {
  const { APP_DB: db } = (await montar()).env;
  await registoStatement(db, { id: 'id-fixo', ator: 'teste', acao: 'a.b', agora: AGORA }).run();
  await registoStatement(db, { ator: 'teste', acao: 'a.c', agora: AGORA }).run();
  const ids = db.sqlite.prepare('SELECT id FROM audit_log ORDER BY rowid').all().map((l) => l.id);
  assert.equal(ids[0], 'id-fixo');
  assert.notEqual(ids[1], 'id-fixo');
  assert.match(ids[1], /^[0-9a-f-]{36}$/);
  await assert.rejects(
    registoStatement(db, { id: 'id-fixo', ator: 'teste', acao: 'a.d', agora: AGORA }).run(),
    (falha) => violouIdDeEntrega(falha),
  );
  // Com guarda falsa não grava, mesmo com um id novo.
  const { meta } = await registoStatement(db, {
    id: 'outro', ator: 'teste', acao: 'a.e', agora: AGORA, guarda: '1 = 0',
  }).run();
  assert.equal(meta.changes, 0);
});

test('revogacaoStatement: com a guarda falsa não apaga nada; sem guarda ou com ela verdadeira apaga', async () => {
  const s = await montar();
  const falsa = await revogacaoStatement(s.env.APP_DB, {
    storeId: LOJA_A.id, provider: 'shopify', guarda: '1 = 0',
  }).run();
  assert.equal(falsa.meta.changes, 0);
  assert.equal(await tokenGuardado(s.env, s.keystore, LOJA_A.id), tokenDe(LOJA_A.id));
  const comArgs = await revogacaoStatement(s.env.APP_DB, {
    storeId: LOJA_A.id, provider: 'shopify', guarda: '? = ?', guardaArgs: [1, 2],
  }).run();
  assert.equal(comArgs.meta.changes, 0);
  const verdadeira = await revogacaoStatement(s.env.APP_DB, {
    storeId: LOJA_A.id, provider: 'shopify', guarda: '? = ?', guardaArgs: [1, 1],
  }).run();
  assert.equal(verdadeira.meta.changes, 1);
  assert.equal(await credencialDe(s.env, s.keystore, LOJA_A.id), null);
  assert.equal(await credencialDe(s.env, s.keystore, LOJA_A.id, 'microsoft'), 'ms_token_secreto_loja_a');
  const semGuarda = await revogacaoStatement(s.env.APP_DB, {
    storeId: LOJA_B.id, provider: 'shopify',
  }).run();
  assert.equal(semGuarda.meta.changes, 1);
});

test('verificarHmacWebhook: base64 canónico em tempo constante; o resto é false', async () => {
  const bytes = codificar('{"a":1}');
  const valido = await assinar(bytes);
  assert.equal(await verificarHmacWebhook(bytes, valido, SEGREDO), true);
  assert.equal(await verificarHmacWebhook(codificar('{"a":2}'), valido, SEGREDO), false);
  assert.equal(await verificarHmacWebhook(bytes, valido, 'outro'), false);
  assert.equal(await verificarHmacWebhook(bytes, emHex(await assinarBytes(bytes)), SEGREDO), false);
  assert.equal(await verificarHmacWebhook(bytes, `${valido}, ${valido}`, SEGREDO), false);
  assert.equal(await verificarHmacWebhook(bytes, null, SEGREDO), false);
  assert.equal(await verificarHmacWebhook(bytes, undefined, SEGREDO), false);
  await assert.rejects(verificarHmacWebhook(bytes, valido, ''), TypeError);
  await assert.rejects(verificarHmacWebhook(bytes, valido, undefined), TypeError);
});

test('idDeEntrega é determinístico, com domínio próprio, e não contém o webhook-id', async () => {
  const a = await idDeEntrega('abc-123');
  assert.equal(a, await idDeEntrega('abc-123'));
  assert.notEqual(a, await idDeEntrega('abc-124'));
  assert.match(a, /^shopify-webhook:[0-9a-f]{64}$/);
  assert.ok(!a.includes('abc-123'));
});

test('violouIdDeEntrega reconhece só a PK do audit_log (na falha ou na cause)', () => {
  assert.equal(violouIdDeEntrega(new Error('UNIQUE constraint failed: audit_log.id')), true);
  assert.equal(violouIdDeEntrega(new Error('D1_ERROR', {
    cause: new Error('UNIQUE constraint failed: audit_log.id: SQLITE_CONSTRAINT'),
  })), true);
  assert.equal(violouIdDeEntrega(
    new Error("UNIQUE constraint failed: index 'idx_integrations_shopify_shop'"),
  ), false);
  assert.equal(violouIdDeEntrega(new Error('UNIQUE constraint failed: stores.slug')), false);
  assert.equal(violouIdDeEntrega(new Error('database is locked')), false);
  assert.equal(violouIdDeEntrega(null), false);
  assert.equal(violouIdDeEntrega(undefined), false);
});

// ── o módulo, os documentos e a rede ─────────────────────────────────────

const ler = (relativo) => readFileSync(fileURLToPath(new URL(relativo, import.meta.url)), 'utf8');
const semComentarios = (texto) => texto.split(/\r?\n/)
  .map((linha) => linha.replace(/\/\/.*$/, '')).join('\n');

test('o módulo dos webhooks não tem console, fetch global nem Date.now', () => {
  const codigo = semComentarios(ler('../src/shopify-webhooks.js'));
  assert.ok(!/\bconsole\s*\./.test(codigo), 'console.*');
  assert.ok(!/\bfetch\b/.test(codigo), 'fetch');
  assert.ok(!/\bDate\.now\b/.test(codigo), 'Date.now');
});

test('CONTRATO-API e README documentam a rota, os headers, os passos humanos e o gap', () => {
  const contrato = ler('../CONTRATO-API.md');
  const readme = ler('../README.md');
  for (const [nome, doc] of [['CONTRATO-API.md', contrato], ['README.md', readme]]) {
    assert.ok(doc.includes('/v1/shopify/webhooks'), `${nome}: rota`);
    assert.ok(doc.includes('X-Shopify-Hmac-Sha256'), `${nome}: header do HMAC`);
    assert.ok(doc.includes('customers/data_request'), `${nome}: customers/data_request`);
    assert.ok(doc.includes('shop/redact'), `${nome}: shop/redact`);
  }
  for (const termo of ['shopify.desinstalada', 'shopify.shop_redact',
    'shopify.customers_data_request', 'shopify.customers_redact', 'X-Shopify-Webhook-Id',
    'revogacaoStatement']) {
    assert.ok(contrato.includes(termo), `CONTRATO-API.md: ${termo}`);
  }
  assert.ok(readme.includes('Partner Dashboard'), 'README: passo humano no Partner Dashboard');
  assert.ok(readme.includes('bypass'), 'README: bypass do Access');
});

test('CONTRATO-API e README descrevem a verificação, o 503, as ações *_ignorad*, o smoke e o blocker', () => {
  const contrato = ler('../CONTRATO-API.md');
  const readme = ler('../README.md');
  for (const [nome, doc] of [['CONTRATO-API.md', contrato], ['README.md', readme]]) {
    assert.ok(doc.includes('/admin/oauth/access_scopes.json'), `${nome}: URL da verificação`);
    assert.ok(doc.includes('Webhook Shopify por confirmar.'), `${nome}: 503`);
    assert.ok(doc.includes('BLOCKER OBRIGATÓRIO'), `${nome}: blocker de compliance`);
    assert.ok(doc.includes('shopify.desinstalacao_ignorada'), `${nome}: uninstall ignorado`);
    assert.ok(doc.includes('shopify.shop_redact_ignorado'), `${nome}: redact ignorado`);
    assert.ok(doc.includes('CREDENTIALS_KEKS'), `${nome}: KEK`);
    assert.ok(!doc.includes('desligaria a ligação nova'), `${nome}: o risco já não existe`);
  }
  assert.ok(contrato.includes('Decisão aceite:'), 'CONTRATO-API.md: decisão aceite');
  assert.ok(readme.includes('(aceite)'), 'README: decisão aceite');
  assert.ok(/smoke/i.test(readme), 'README: smoke real da verificação');
  // A frase já existe, fora dos webhooks, no texto do claim perdido (M2-A/B, 2 vezes em
  // CONTRATO-API.md): esta tarefa não pode acrescentar nenhuma.
  assert.equal((contrato.match(/risco aceite/gi) ?? []).length, 2);
  assert.equal((readme.match(/risco aceite/gi) ?? []).length, 0);
});

test('a decisão está aceite, com o excerto fiel do owner, o blocker e sem «risco aceite»', () => {
  const decisao = ler('../../docs/decisoes/2026-10-08-mra-05-shopify-webhooks.md');
  assert.match(decisao, /^status: accepted\s*$/m);
  assert.match(decisao, /^\*\*Estado:\*\* aceite/m);
  assert.match(
    decisao,
    /^\*\*Aprovado por:\*\* owner do projeto MRA, através do gate humano do Dev Supervisor/m,
  );
  assert.match(decisao, /^\*\*Data:\*\* 2026-10-08/m);
  assert.ok(decisao.includes('MRA-05 / MRA-05-2'), 'âmbito');
  assert.ok(
    decisao.includes('REJEITO — motivo: rejeito apenas o risco de um app/uninstalled atrasado'),
    'excerto fiel',
  );
  assert.ok(decisao.includes('BLOCKER OBRIGATÓRIO'), 'blocker de compliance');
  assert.ok(decisao.includes('o tratamento completo de compliance'), 'condição do owner');
  assert.ok(!/risco aceite/i.test(decisao), 'a decisão não pode dizer «risco aceite»');
  assert.ok(!decisao.includes('desligaria a ligação nova'), 'o risco do uninstall atrasado saiu');
  assert.ok(decisao.includes('shopify.desinstalacao_ignorada'));
  assert.ok(decisao.includes('/admin/oauth/access_scopes.json'));
});

test('nenhum pedido aos webhooks chamou o fetch global, e o console ficou calado', () => {
  assert.equal(chamadasDeFetchGlobal, 0);
  for (const espia of espias) assert.equal(espia.mock.callCount(), 0);
});
