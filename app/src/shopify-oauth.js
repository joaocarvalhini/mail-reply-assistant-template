// Primitivas do OAuth Shopify por authorization code (MRA-02, MRA-03). Puras:
// sem rede, sem rotas e sem tokens Shopify. A rota de instalação (MRA-03,
// worker.js) compõe configShopify, verificarHmacShopify, pedidoDeInstalacaoFresco,
// canonicalizarShop, iniciarState e urlDeAutorizacao; o callback (MRA-04)
// compõe as restantes.
//
// Três peças:
//
//   1. a SHOP — só `<handle>.myshopify.com`, em ASCII, canonicalizada
//      (canonicalizarShop). Nunca um URL, nunca um domínio escrito à mão.
//   2. o HMAC do callback — verificarHmacShopify, SHA-256 hex sobre a query
//      ordenada, com a comparação feita por `crypto.subtle.verify`
//      (tempo constante).
//   3. o STATE — 256 bits de CSPRNG, de uso único e com TTL de 5 minutos:
//        · um COOKIE assinado (HttpOnly, Secure, SameSite=Lax, Path=/, sem
//          Domain) liga o fluxo ao browser que o iniciou e carrega o nonce e os
//          bindings shop/storeId/userId;
//        · a linha em D1 (migration 0007) guarda só o HASH do state e os
//          mesmos bindings, e é o que garante o uso único: o consumo é um
//          DELETE condicional numa só statement, atómico — de callbacks
//          concorrentes com o mesmo state no máximo um tem sucesso.
//      Qualquer falha — cookie ausente, adulterado, expirado, nonce diferente,
//      binding errado, state desconhecido ou já usado — é a mesma recusa
//      (ErroHttp 400, mensagem fixa); a causa fica em `erro.motivo`, só para
//      log do servidor, nunca para a resposta.
//
// O callback (MRA-04, shopify-callback.js) lê a loja do fluxo do cookie ANTES de
// gastar o state (lerBindingsDoCookie, sem D1) e só depois consome (consumirState,
// o único passo que gasta). Fora daqui, no callback: apagar o cookie
// (apagarCookieState) e revalidar a membership do utilizador na loja.

import { ErroHttp } from './http.js';
import { hashDeToken } from './agente.js';

export const TTL_STATE_MS = 5 * 60 * 1000;
// States vivos (por loja e utilizador) que a emissão tolera: o teto que impede
// pedidos repetidos de encherem a tabela. Cada pedido legítimo gasta-se ou
// expira em 5 minutos, por isso 5 simultâneos cobrem retries e separadores.
export const MAX_STATES_VIVOS = 5;
// A janela de frescura do `timestamp` assinado do pedido de instalação: idade
// máxima e avanço máximo face ao relógio do Worker, em segundos, inclusivos.
export const IDADE_MAX_PEDIDO_S = 300;
export const FUTURO_MAX_PEDIDO_S = 60;
// O único scope pedido à Shopify (§7.3). Acesso offline (o omissivo): nenhuma
// opção de acesso online/por utilizador é pedida.
export const SCOPE_SHOPIFY = 'read_orders';
// O prefixo `__Host-` obriga o browser a exigir Secure + Path=/ e sem Domain —
// exatamente os atributos decididos.
export const NOME_COOKIE_STATE = '__Host-mra_shopify_oauth';

// Domain separation: a chave do cookie é derivada (HKDF) com este `info`, e o
// hash do state tem o seu prefixo. Nada aqui reutiliza diretamente a assinatura
// ou o hash de outro protocolo (claims, agent tokens, HMAC da Shopify).
const INFO_CHAVE_COOKIE = 'mra/shopify-oauth/state-cookie/v1';
const PREFIXO_HASH_STATE = 'mra/shopify-oauth/state/v1:';
const MENSAGEM_RECUSA = 'Pedido de instalação Shopify inválido ou expirado.';
const TAMANHO_MIN_SEGREDO = 32;
const MAX_COOKIE = 1024;

const codificar = (texto) => new TextEncoder().encode(texto);

function bytesParaB64url(bytes) {
  return btoa(String.fromCharCode(...bytes))
    .replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

// Estrito: alfabeto base64url sem padding e forma canónica (o re-encode tem de
// dar o mesmo texto). Devolve null para qualquer outra coisa.
function b64urlParaBytes(texto) {
  if (typeof texto !== 'string' || !/^[A-Za-z0-9_-]+$/.test(texto)) return null;
  try {
    const b64 = texto.replace(/-/g, '+').replace(/_/g, '/');
    const bin = atob(b64 + '='.repeat((4 - (b64.length % 4)) % 4));
    const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0));
    return bytesParaB64url(bytes) === texto ? bytes : null;
  } catch {
    return null;
  }
}

// Igualdade em tempo constante para strings: percorre sempre o comprimento do
// maior e acumula as diferenças (o comprimento entra na diferença).
export function igualdadeConstante(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string') return false;
  const ea = codificar(a);
  const eb = codificar(b);
  let diferenca = ea.length ^ eb.length;
  const n = Math.max(ea.length, eb.length);
  for (let i = 0; i < n; i++) diferenca |= (ea[i] ?? 0) ^ (eb[i] ?? 0);
  return diferenca === 0;
}

// ── 1. A shop ────────────────────────────────────────────────────────────

const HOST_SHOP = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.myshopify\.com$/;

// Devolve a shop canónica (`handle.myshopify.com`, minúsculas) ou null.
//
// A única normalização é a das maiúsculas ASCII (um hostname não distingue
// maiúsculas). Não se faz trim, nem se tira esquema, porta, caminho, ponto
// final ou userinfo: tudo isso é um valor ambíguo e é recusado. Só A-Z é
// dobrado, à mão — toLowerCase() sobre Unicode converteria, p. ex., o sinal
// Kelvin (U+212A) em «k» e deixaria passar um handle que não é o escrito.
// Um label a começar por «xn--» (punycode/IDN) também é recusado.
export function canonicalizarShop(valor) {
  if (typeof valor !== 'string' || valor.length === 0 || valor.length > 255) return null;
  const minusculas = valor.replace(/[A-Z]/g, (c) => c.toLowerCase());
  if (!HOST_SHOP.test(minusculas) || minusculas.startsWith('xn--')) return null;
  return minusculas;
}

// ── Configuração e URL de autorização ────────────────────────────────────

const FORMA_CLIENT_ID = /^[A-Za-z0-9_-]+$/;

// A configuração do fluxo, lida do env e validada. Falta ou fraqueza é falha
// nossa, não do pedido: lança um Error genérico (500 sem detalhe, como
// configAccess) — nunca um fallback. SHOPIFY_CLIENT_ID e SHOPIFY_REDIRECT_URI
// são vars públicas; SHOPIFY_CLIENT_SECRET e SHOPIFY_OAUTH_STATE_SECRET são
// Workers Secrets, e o segundo é DEDICADO ao cookie: nunca o client secret.
// O redirect_uri nunca se deriva do pedido; usa-se tal como está configurado.
export function configShopify(env) {
  const {
    SHOPIFY_CLIENT_ID: clientId, SHOPIFY_REDIRECT_URI: redirectUri,
    SHOPIFY_CLIENT_SECRET: clientSecret, SHOPIFY_OAUTH_STATE_SECRET: segredoState,
  } = env ?? {};
  if (typeof clientId !== 'string' || !FORMA_CLIENT_ID.test(clientId)
      || !textoNaoVazio(clientSecret)
      || typeof segredoState !== 'string' || segredoState.length < TAMANHO_MIN_SEGREDO
      || igualdadeConstante(segredoState, clientSecret)
      || !redirectUriValido(redirectUri)) {
    throw new Error('Shopify por configurar.');
  }
  return { clientId, redirectUri, clientSecret, segredoState };
}

function redirectUriValido(valor) {
  if (typeof valor !== 'string') return false;
  let url;
  try {
    url = new URL(valor);
  } catch {
    return false;
  }
  return url.protocol === 'https:' && !url.username && !url.password && !url.hash
    && !valor.includes('#');
}

// O URL de autorização da Shopify. `shop` tem de vir JÁ canónica (um valor
// não canónico é erro de quem chama, não se corrige aqui). Leva exatamente
// client_id, scope, redirect_uri e state — e mais nada.
export function urlDeAutorizacao({ shop, clientId, redirectUri, state }) {
  if (canonicalizarShop(shop) !== shop) throw new TypeError('Shop Shopify não canónica.');
  const query = new URLSearchParams([
    ['client_id', clientId],
    ['scope', SCOPE_SHOPIFY],
    ['redirect_uri', redirectUri],
    ['state', state],
  ]);
  return `https://${shop}/admin/oauth/authorize?${query}`;
}

// ── 2. O HMAC do callback ────────────────────────────────────────────────

const HEX_HMAC = /^[0-9a-fA-F]{64}$/;

function hexParaBytes(hex) {
  const bytes = new Uint8Array(hex.length / 2);
  for (let i = 0; i < bytes.length; i++) bytes[i] = parseInt(hex.slice(2 * i, 2 * i + 2), 16);
  return bytes;
}

// A mensagem assinada pela Shopify: todos os parâmetros menos `hmac`,
// ordenados pela chave, `chave=valor` unidos por `&`. Nas chaves e nos valores
// `%` → `%25` e `&` → `%26`; nas chaves também `=` → `%3D`. Uma chave repetida
// é ambígua (qual dos valores foi assinado?) — devolve null, e o caller recusa.
function mensagemHmac(params) {
  const vistos = new Set();
  const pares = [];
  for (const [chave, valor] of params) {
    if (chave === 'hmac') continue;
    if (vistos.has(chave)) return null;
    vistos.add(chave);
    pares.push([chave, valor]);
  }
  pares.sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
  const valorEscapado = (v) => v.replace(/%/g, '%25').replace(/&/g, '%26');
  const chaveEscapada = (k) => valorEscapado(k).replace(/=/g, '%3D');
  return pares.map(([k, v]) => `${chaveEscapada(k)}=${valorEscapado(v)}`).join('&');
}

// `parametros`: URLSearchParams, URL ou a query string tal como chegou.
// `segredo`: o client secret da app Shopify. Devolve true só se o `hmac` (hex,
// 64 caracteres, único) for o HMAC-SHA256 da mensagem; qualquer outra coisa —
// ausente, repetido, malformado, adulterado, parâmetro repetido — é false. Um
// segredo em falta é erro de configuração, não uma verificação falhada: lança.
export async function verificarHmacShopify(parametros, segredo) {
  if (typeof segredo !== 'string' || segredo.length === 0) {
    throw new TypeError('Segredo Shopify em falta.');
  }
  let params;
  try {
    params = parametros instanceof URL ? parametros.searchParams : new URLSearchParams(parametros);
  } catch {
    return false;
  }
  const fornecidos = params.getAll('hmac');
  if (fornecidos.length !== 1 || !HEX_HMAC.test(fornecidos[0])) return false;
  const mensagem = mensagemHmac(params);
  if (mensagem === null) return false;
  const chave = await crypto.subtle.importKey(
    'raw', codificar(segredo), { name: 'HMAC', hash: 'SHA-256' }, false, ['verify'],
  );
  // subtle.verify compara em tempo constante.
  return crypto.subtle.verify('HMAC', chave, hexParaBytes(fornecidos[0]), codificar(mensagem));
}

const FORMA_TIMESTAMP = /^[1-9][0-9]{0,11}$/;

// Frescura do `timestamp` do pedido de instalação (a chamar DEPOIS de o HMAC
// ser verificado). Tem de ser um inteiro decimal de segundos desde a época —
// só dígitos, sem sinal, espaços nem zeros à esquerda — e estar na janela
// [agora - IDADE_MAX_PEDIDO_S, agora + FUTURO_MAX_PEDIDO_S]. Qualquer outra
// coisa, incluindo um valor ausente, é false. `agora` é obrigatório (um Date).
export function pedidoDeInstalacaoFresco(timestamp, agora) {
  if (typeof timestamp !== 'string' || !FORMA_TIMESTAMP.test(timestamp)) return false;
  const idadeMs = agora.getTime() - Number(timestamp) * 1000;
  return idadeMs <= IDADE_MAX_PEDIDO_S * 1000 && idadeMs >= -FUTURO_MAX_PEDIDO_S * 1000;
}

// ── 3. O state ───────────────────────────────────────────────────────────

const FORMA_STATE = /^[A-Za-z0-9_-]{43}$/; // 32 bytes em base64url sem padding

// 256 bits de CSPRNG, em base64url (43 caracteres).
export function gerarState() {
  return bytesParaB64url(crypto.getRandomValues(new Uint8Array(32)));
}

// O que fica em D1: o hash (SHA-256 hex, com domínio próprio), nunca o state.
export function hashDoState(state) {
  return hashDeToken(PREFIXO_HASH_STATE + state);
}

function recusa(motivo) {
  const erro = new ErroHttp(400, MENSAGEM_RECUSA);
  erro.motivo = motivo;
  return erro;
}

const textoNaoVazio = (v) => typeof v === 'string' && v.length > 0;

// A chave de assinatura do cookie: derivada por HKDF de um segredo DEDICADO
// deste fluxo (≥ 32 caracteres; nunca o client secret da Shopify), com `info`
// próprio. Um segredo fraco ou em falta é erro de configuração: lança.
async function chaveDoCookie(segredo) {
  if (typeof segredo !== 'string' || segredo.length < TAMANHO_MIN_SEGREDO) {
    throw new TypeError('Segredo do cookie de state OAuth em falta ou demasiado curto.');
  }
  const base = await crypto.subtle.importKey('raw', codificar(segredo), 'HKDF', false, ['deriveKey']);
  return crypto.subtle.deriveKey(
    { name: 'HKDF', hash: 'SHA-256', salt: new Uint8Array(0), info: codificar(INFO_CHAVE_COOKIE) },
    base, { name: 'HMAC', hash: 'SHA-256', length: 256 }, false, ['sign', 'verify'],
  );
}

const ATRIBUTOS_COOKIE = 'Path=/; HttpOnly; Secure; SameSite=Lax';

// O valor do cookie: `<payload b64url>.<assinatura b64url>`. O payload liga o
// nonce aos bindings e ao instante de expiração (ms desde a época).
async function assinarCookie(chave, { state, shop, storeId, userId, expiraEmMs }) {
  const payload = bytesParaB64url(codificar(JSON.stringify({
    v: 1, n: state, s: shop, c: storeId, u: userId, e: expiraEmMs,
  })));
  const assinatura = new Uint8Array(await crypto.subtle.sign('HMAC', chave, codificar(payload)));
  return `${payload}.${bytesParaB64url(assinatura)}`;
}

const CHAVES_PAYLOAD = ['c', 'e', 'n', 's', 'u', 'v'];

// Valida a assinatura (tempo constante) e a forma do payload. Devolve o
// payload ou null. A expiração e os bindings são decididos por quem chama.
async function lerCookieAssinado(chave, valor) {
  if (!textoNaoVazio(valor) || valor.length > MAX_COOKIE) return null;
  const partes = valor.split('.');
  if (partes.length !== 2) return null;
  const assinatura = b64urlParaBytes(partes[1]);
  if (!assinatura || assinatura.length !== 32) return null;
  if (!await crypto.subtle.verify('HMAC', chave, assinatura, codificar(partes[0]))) return null;
  const bruto = b64urlParaBytes(partes[0]);
  if (!bruto) return null;
  let payload;
  try {
    payload = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bruto));
  } catch {
    return null;
  }
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) return null;
  if (Object.keys(payload).sort().join() !== CHAVES_PAYLOAD.join()) return null;
  if (payload.v !== 1 || !Number.isSafeInteger(payload.e)
      || typeof payload.n !== 'string' || !FORMA_STATE.test(payload.n)
      || ![payload.s, payload.c, payload.u].every(textoNaoVazio)) return null;
  return payload;
}

// Apaga as linhas expiradas. Corre em cada emissão, por isso a tabela não
// cresce para além dos states vivos; uma linha expirada nunca é consumível.
export async function purgarStatesExpirados(db, agora = new Date()) {
  await db.prepare('DELETE FROM shopify_oauth_states WHERE expira_em <= ?')
    .bind(agora.toISOString()).run();
}

// Emite um state para (shop, storeId, userId): grava o hash em D1 e devolve
// o state EM CLARO (para o parâmetro `state` do redirect para a Shopify) e o
// cookie a enviar ao browser. Quem chama nunca regista o state nem o cookie.
//
//   { state, expiraEm, cookie: { nome, valor, setCookie } }
//
// `segredo`: o segredo dedicado do cookie (ver chaveDoCookie). Uma shop
// inválida é 400; quem emite já autenticou o utilizador e a sua membership.
//
// `maxVivos` (opcional): o teto de states vivos para (storeId, userId). A
// contagem e a inserção são UMA statement (`INSERT … SELECT … WHERE count < ?`),
// por isso pedidos concorrentes não ultrapassam o teto; no teto é 429 e nada é
// gravado. Sem `maxVivos` a emissão não tem limite.
//
// `auditoria` (opcional): uma função `({ guarda, guardaArgs }) => statement` que
// devolve a statement de audit da emissão (registoStatement com essa guarda).
// Com ela, o INSERT do state e o audit são UM só `db.batch` — tudo-ou-nada: o
// audit só grava se a linha do state acabada de inserir existir (no teto não
// grava) e, se o audit falhar, o batch faz rollback e não fica state vivo a
// contar para o teto. Sem ela, o INSERT corre sozinho (`.run()`).
export async function iniciarState(db, {
  shop, storeId, userId, segredo, agora = new Date(), maxVivos, auditoria,
}) {
  const shopCanonica = canonicalizarShop(shop);
  if (!shopCanonica) throw new ErroHttp(400, 'Shop Shopify inválida.');
  if (!textoNaoVazio(storeId) || !textoNaoVazio(userId)) {
    throw new ErroHttp(400, 'Loja ou utilizador em falta.');
  }
  if (maxVivos !== undefined && !(Number.isSafeInteger(maxVivos) && maxVivos > 0)) {
    throw new TypeError('Limite de states vivos inválido.');
  }
  if (auditoria !== undefined && typeof auditoria !== 'function') {
    throw new TypeError('Auditoria da emissão inválida.');
  }
  const chave = await chaveDoCookie(segredo);
  const state = gerarState();
  const expiraEmMs = agora.getTime() + TTL_STATE_MS;
  const expiraEm = new Date(expiraEmMs);
  await purgarStatesExpirados(db, agora);
  const iso = agora.toISOString();
  const hash = await hashDoState(state);
  const valores = [hash, shopCanonica, storeId, userId, iso, expiraEm.toISOString()];
  const insercao = maxVivos === undefined
    ? db.prepare(
      `INSERT INTO shopify_oauth_states (state_hash, shop, store_id, user_id, criado_em, expira_em)
       VALUES (?, ?, ?, ?, ?, ?)`,
    ).bind(...valores)
    : db.prepare(
      `INSERT INTO shopify_oauth_states (state_hash, shop, store_id, user_id, criado_em, expira_em)
       SELECT ?, ?, ?, ?, ?, ?
       WHERE (SELECT COUNT(*) FROM shopify_oauth_states
              WHERE store_id = ? AND user_id = ? AND expira_em > ?) < ?`,
    ).bind(...valores, storeId, userId, iso, maxVivos);
  const { meta } = auditoria === undefined
    ? await insercao.run()
    : (await db.batch([
      insercao,
      auditoria({
        guarda: 'EXISTS (SELECT 1 FROM shopify_oauth_states WHERE state_hash = ?)',
        guardaArgs: [hash],
      }),
    ]))[0];
  if (meta.changes !== 1) {
    throw new ErroHttp(429, 'Demasiados pedidos de instalação Shopify em curso.');
  }
  const valor = await assinarCookie(chave, {
    state, shop: shopCanonica, storeId, userId, expiraEmMs,
  });
  return {
    state,
    expiraEm,
    cookie: {
      nome: NOME_COOKIE_STATE,
      valor,
      setCookie: `${NOME_COOKIE_STATE}=${valor}; Max-Age=${TTL_STATE_MS / 1000}; ${ATRIBUTOS_COOKIE}`,
    },
  };
}

// O Set-Cookie que apaga o cookie — a enviar pelo callback, tenha ou não
// sucesso, com os mesmos atributos com que foi definido.
export function apagarCookieState() {
  return `${NOME_COOKIE_STATE}=; Max-Age=0; ${ATRIBUTOS_COOKIE}`;
}

// Extrai o valor do cookie do state do header `Cookie`. Ausente, ou presente
// mais de uma vez (ambíguo), é null.
export function lerCookieState(cabecalhoCookie) {
  if (typeof cabecalhoCookie !== 'string') return null;
  const valores = cabecalhoCookie.split(';')
    .map((par) => par.trim())
    .filter((par) => par.startsWith(`${NOME_COOKIE_STATE}=`))
    .map((par) => par.slice(NOME_COOKIE_STATE.length + 1));
  return valores.length === 1 && valores[0] !== '' ? valores[0] : null;
}

// Lê, SEM tocar em D1 e sem gastar nada, os bindings do cookie do state para a
// shop e o utilizador da sessão: o callback precisa da loja do fluxo para
// revalidar a membership antes de consumir o state. Mesmas regras de
// consumirState para a assinatura e o prazo (expirado no instante `e`, e um
// prazo para além do TTL nunca foi emitido); lança a mesma recusa 400 (mensagem
// fixa, `erro.motivo` para log). Devolve { shop, storeId, userId } — nunca o
// nonce. A loja que daqui sai é só uma alegação assinada: quem chama revalida a
// membership, e o consumo volta a conferir tudo contra a linha em D1.
export async function lerBindingsDoCookie(cookie, { shop, userId, segredo, agora }) {
  const shopCanonica = canonicalizarShop(shop);
  if (!shopCanonica) throw recusa('shop_invalida');
  if (!textoNaoVazio(userId)) throw recusa('binding_em_falta');
  if (!textoNaoVazio(cookie)) throw recusa('cookie_ausente');

  const chave = await chaveDoCookie(segredo);
  const payload = await lerCookieAssinado(chave, cookie);
  if (!payload) throw recusa('cookie_invalido');

  const agoraMs = agora.getTime();
  if (agoraMs >= payload.e || payload.e - agoraMs > TTL_STATE_MS) throw recusa('cookie_expirado');
  if (payload.s !== shopCanonica || payload.u !== userId) throw recusa('binding_errado');
  return { shop: shopCanonica, storeId: payload.c, userId: payload.u };
}

// Consome o state de forma atómica e fail-closed. Lança ErroHttp 400 (mensagem
// fixa; `erro.motivo` para log) em QUALQUER falha, e devolve os bindings
// confirmados quando — e só quando — tudo bate:
//
//   state     o parâmetro `state` da query do callback
//   cookie    o VALOR do cookie do state (lerCookieState)
//   shop      a shop do callback, já autenticada pelo HMAC
//   storeId / userId   a loja e o utilizador da sessão que chega ao callback
//
// Ordem: cookie assinado e dentro do prazo → bindings do cookie → state da
// query igual ao nonce do cookie (tempo constante) → DELETE atómico em D1 com
// os mesmos bindings e `expira_em > agora`. Só o último passo gasta o state.
export async function consumirState(db, {
  state, cookie, shop, storeId, userId, segredo, agora = new Date(),
}) {
  const shopCanonica = canonicalizarShop(shop);
  if (!shopCanonica) throw recusa('shop_invalida');
  if (!textoNaoVazio(storeId) || !textoNaoVazio(userId)) throw recusa('binding_em_falta');
  if (typeof state !== 'string' || !FORMA_STATE.test(state)) throw recusa('state_ausente_ou_invalido');
  if (!textoNaoVazio(cookie)) throw recusa('cookie_ausente');

  const chave = await chaveDoCookie(segredo);
  const payload = await lerCookieAssinado(chave, cookie);
  if (!payload) throw recusa('cookie_invalido');

  const agoraMs = agora.getTime();
  // Expirado no instante exato `e`; e um prazo para além do TTL nunca foi
  // emitido por iniciarState.
  if (agoraMs >= payload.e || payload.e - agoraMs > TTL_STATE_MS) throw recusa('cookie_expirado');

  if (payload.s !== shopCanonica || payload.c !== storeId || payload.u !== userId) {
    throw recusa('binding_errado');
  }
  if (!igualdadeConstante(state, payload.n)) throw recusa('state_diferente_do_cookie');

  const resultado = await db.prepare(
    `DELETE FROM shopify_oauth_states
     WHERE state_hash = ? AND shop = ? AND store_id = ? AND user_id = ? AND expira_em > ?`,
  ).bind(await hashDoState(state), shopCanonica, storeId, userId, agora.toISOString()).run();
  if (resultado.meta.changes !== 1) throw recusa('state_desconhecido_usado_ou_expirado');
  return { shop: shopCanonica, storeId, userId };
}
