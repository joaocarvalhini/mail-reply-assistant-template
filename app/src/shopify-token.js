// A troca do `code` do OAuth Shopify por um access token (MRA-04, §7.3) e o
// refresh desse token (MRA-06, renovarToken). Corre só no servidor: a troca
// DEPOIS de o state ser consumido (shopify-callback.js), o refresh quando o
// runtime pede a credencial (credenciais.js); o token nunca passa pelo browser.
//
// Uma só chamada, `POST https://<shop canónica>/admin/oauth/access_token`, com
// client_id, client_secret e code (ou grant_type e refresh_token) no CORPO
// (nunca no URL), sem seguir
// redirects, com timeout curto e limite de tamanho da resposta. O `fetch` é
// uma costura injetada (`buscar`): nada aqui toca no `fetch` global, e os
// testes nunca saem para a rede.
//
// A resposta é validada de forma fechada: só as chaves conhecidas, um
// access_token não vazio, e o scope devolvido tem de ser exatamente
// `read_orders` — nunca se aceita mais do que o pedido (§7.3). Qualquer outra
// forma é falha. As falhas são sempre a mesma ErroHttp 502 de mensagem fixa; a
// causa vai só em `erro.motivo` (um código fixo, nunca valores: nem o token, nem
// o code, nem o corpo da resposta).

import { ErroHttp, lerCorpoLimitado } from './http.js';
import { SCOPE_SHOPIFY, canonicalizarShop } from './shopify-oauth.js';

export const TIMEOUT_TROCA_MS = 5000;
export const MAX_RESPOSTA_TOKEN = 16 * 1024;

const MENSAGEM_FALHA = 'Não foi possível concluir a ligação à Shopify.';
const MAX_TOKEN = 4096;
// Teto sensato para uma validade em segundos (10 anos): mantém a data derivada
// válida e recusa valores absurdos.
const MAX_VALIDADE_S = 10 * 365 * 24 * 3600;
const CHAVES_RESPOSTA = new Set([
  'access_token', 'scope', 'expires_in', 'refresh_token', 'refresh_token_expires_in',
]);

function falha(motivo) {
  const erro = new ErroHttp(502, MENSAGEM_FALHA);
  erro.motivo = motivo;
  return erro;
}

const textoAte = (v) => typeof v === 'string' && v.length > 0 && v.length <= MAX_TOKEN;
const segundosValidos = (v) => Number.isSafeInteger(v) && v > 0 && v <= MAX_VALIDADE_S;

// Valida o corpo JSON já lido da resposta da Shopify. Devolve
// { access_token, scope: 'read_orders', expires_at?, refresh_token? } — o que é
// guardado cifrado — ou lança falha(). `agora` (um Date) ancora o `expires_at`.
// Sem campos de expiração é um token não expirável (§3.13).
export function validarRespostaDeToken(corpo, agora) {
  if (!corpo || typeof corpo !== 'object' || Array.isArray(corpo)
      || Object.getPrototypeOf(corpo) !== Object.prototype) {
    throw falha('resposta_nao_objeto');
  }
  if (Object.keys(corpo).some((chave) => !CHAVES_RESPOSTA.has(chave))) {
    throw falha('resposta_chaves_desconhecidas');
  }
  if (!textoAte(corpo.access_token)) throw falha('sem_access_token');

  if (typeof corpo.scope !== 'string') throw falha('scope_ausente');
  const scopes = corpo.scope.split(',');
  if (!scopes.includes(SCOPE_SHOPIFY)) throw falha('scope_sem_read_orders');
  if (scopes.length !== 1) throw falha('scope_extra');

  const resultado = { access_token: corpo.access_token, scope: SCOPE_SHOPIFY };
  const expira = ['expires_in', 'refresh_token', 'refresh_token_expires_in']
    .some((chave) => Object.hasOwn(corpo, chave));
  if (expira) {
    if (!segundosValidos(corpo.expires_in)) throw falha('expiracao_invalida');
    if (!textoAte(corpo.refresh_token)) throw falha('refresh_token_invalido');
    if (Object.hasOwn(corpo, 'refresh_token_expires_in')
        && !segundosValidos(corpo.refresh_token_expires_in)) {
      throw falha('expiracao_invalida');
    }
    resultado.expires_at = new Date(agora.getTime() + corpo.expires_in * 1000).toISOString();
    resultado.refresh_token = corpo.refresh_token;
  }
  return resultado;
}

// O núcleo comum à troca do code e ao refresh: um só POST form-urlencoded ao
// endpoint de token da shop, sem seguir redirects e com timeout. Devolve a
// Response tal como veio (a classificação de não-ok é de quem chama); rede e
// timeout são falha(). O erro apanhado nunca é reutilizado.
async function pedirToken({ shop, corpo, buscar, timeoutMs }) {
  if (canonicalizarShop(shop) !== shop) throw new TypeError('Shop Shopify não canónica.');
  if (typeof buscar !== 'function') throw new TypeError('Falta a função de rede da troca.');
  try {
    return await buscar(`https://${shop}/admin/oauth/access_token`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded', Accept: 'application/json' },
      body: new URLSearchParams(corpo),
      redirect: 'manual',
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch (erro) {
    throw falha(erro?.name === 'TimeoutError' || erro?.name === 'AbortError'
      ? 'troca_timeout' : 'troca_rede');
  }
}

// Lê o corpo de uma resposta ok com o limite de tamanho e faz o parse do JSON.
async function lerJsonDaResposta(resposta) {
  let texto;
  try {
    texto = await lerCorpoLimitado(resposta, MAX_RESPOSTA_TOKEN);
  } catch (erro) {
    try { await resposta.body?.cancel(); } catch { /* o corpo já está perdido */ }
    throw falha(erro?.name === 'TimeoutError' || erro?.name === 'AbortError'
      ? 'troca_timeout' : 'resposta_ilegivel_ou_grande');
  }
  try {
    return JSON.parse(texto);
  } catch {
    throw falha('resposta_json_invalido');
  }
}

// A troca. `shop` tem de vir JÁ canónica (erro de quem chama, não do pedido);
// `buscar` é o fetch injetado: (url, init) → Response. Devolve o resultado de
// validarRespostaDeToken; lança falha() em qualquer outra coisa.
export async function trocarCodigoPorToken({
  shop, clientId, clientSecret, code, buscar, agora, timeoutMs = TIMEOUT_TROCA_MS,
}) {
  const resposta = await pedirToken({
    shop,
    corpo: [['client_id', clientId], ['client_secret', clientSecret], ['code', code]],
    buscar,
    timeoutMs,
  });
  // Um redirect (3xx, ou opaqueredirect) não é ok: nunca se segue.
  if (!resposta || resposta.ok !== true) throw falha('troca_http');
  return validarRespostaDeToken(await lerJsonDaResposta(resposta), agora);
}

// A classificação de uma resposta NÃO ok ao refresh. Só duas coisas são «a
// Shopify recusou este refresh token»: um 401, ou um 400 cujo corpo JSON (lido
// com o mesmo limite) diz `error: "invalid_grant"`. Todo o resto — outros 4xx,
// 5xx, 3xx, opaqueredirect, um 400 ilegível — é troca_http: indisponibilidade
// ou erro nosso, não perda da ligação. O corpo nunca vai para o motivo.
async function falhaDoRefresh(resposta) {
  const cancelar = async () => {
    try { await resposta?.body?.cancel(); } catch { /* o corpo não interessa */ }
  };
  const estado = resposta?.status;
  if (estado === 401) {
    await cancelar();
    return falha('refresh_recusado');
  }
  if (estado === 400) {
    let corpo;
    try {
      corpo = JSON.parse(await lerCorpoLimitado(resposta, MAX_RESPOSTA_TOKEN));
    } catch {
      await cancelar();
      return falha('troca_http');
    }
    return corpo !== null && typeof corpo === 'object' && corpo.error === 'invalid_grant'
      ? falha('refresh_recusado') : falha('troca_http');
  }
  await cancelar();
  return falha('troca_http');
}

// O refresh (MRA-06): `POST https://<shop>/admin/oauth/access_token` com
// grant_type=refresh_token, client_id, client_secret e refresh_token no CORPO.
// O refresh token ROTA: a resposta traz um novo, e o antigo deixa de valer. Por
// isso a resposta tem de trazer expiração e refresh_token (senão
// `refresh_sem_expiracao`: um token que não expira não é resposta a um refresh),
// além de tudo o que validarRespostaDeToken exige (scope exatamente read_orders,
// só as chaves conhecidas). Devolve { access_token, scope, expires_at,
// refresh_token }. `refresh_recusado` é a única falha que significa «a ligação
// perdeu-se»; qualquer outra falha() é transitória ou nossa.
//
// `relogio` é uma função que devolve um Date (não um Date fixo): é lida DEPOIS
// da resposta, para que o `expires_at` do token novo parta da hora a que ele
// chegou e não da hora a que o pedido começou. Assim a validade só pode ser
// sobrestimada pela duração da chamada (≤ timeoutMs), nunca por segundos de
// atraso que o fetch tenha tido.
export async function renovarToken({
  shop, clientId, clientSecret, refreshToken, buscar, relogio, timeoutMs = TIMEOUT_TROCA_MS,
}) {
  if (!textoAte(refreshToken)) throw new TypeError('Refresh token Shopify inválido.');
  if (typeof relogio !== 'function') throw new TypeError('Falta o relógio do refresh.');
  const resposta = await pedirToken({
    shop,
    corpo: [
      ['client_id', clientId], ['client_secret', clientSecret],
      ['grant_type', 'refresh_token'], ['refresh_token', refreshToken],
    ],
    buscar,
    timeoutMs,
  });
  if (!resposta || resposta.ok !== true) throw await falhaDoRefresh(resposta);
  const corpo = await lerJsonDaResposta(resposta);
  const novo = validarRespostaDeToken(corpo, relogio());
  if (novo.expires_at === undefined || novo.refresh_token === undefined) {
    throw falha('refresh_sem_expiracao');
  }
  return novo;
}
