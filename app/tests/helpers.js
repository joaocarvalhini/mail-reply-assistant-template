// Utilitários partilhados pelos testes M0: dados mínimos de loja/utilizador,
// tokens de agente e host, e um JWT RS256 assinado por uma chave local que
// faz de Cloudflare Access.

import { createHmac } from 'node:crypto';

import { hashDeToken } from '../src/agente.js';

const b64url = (bytes) => btoa(String.fromCharCode(...bytes))
  .replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');

export const AGORA = new Date('2026-09-17T12:00:00.000Z');

export async function criarUtilizador(db, { id, email }) {
  await db.prepare('INSERT INTO users (id, email, criado_em, visto_em) VALUES (?, ?, ?, ?)')
    .bind(id, email, AGORA.toISOString(), AGORA.toISOString()).run();
}

export async function criarLoja(db, { id, slug, nome }) {
  await db.prepare('INSERT INTO stores (id, slug, nome, criado_em) VALUES (?, ?, ?, ?)')
    .bind(id, slug, nome, AGORA.toISOString()).run();
}

export async function criarMembership(db, { userId, storeId, papel = 'owner' }) {
  await db.prepare('INSERT INTO memberships (user_id, store_id, papel, criado_em) VALUES (?, ?, ?, ?)')
    .bind(userId, storeId, papel, AGORA.toISOString()).run();
}

// Cria um agent token e devolve o valor EM CLARO para o pedido de teste —
// como o provisioning o entregaria ao host. Na base fica só o hash.
export async function criarAgentToken(db, { storeId, revogado = false }) {
  const token = `agent-${crypto.randomUUID()}-${crypto.randomUUID()}`;
  await db.prepare(
    'INSERT INTO agent_tokens (id, store_id, token_hash, criado_em, revogado_em) VALUES (?, ?, ?, ?, ?)',
  ).bind(crypto.randomUUID(), storeId, await hashDeToken(token), AGORA.toISOString(),
    revogado ? AGORA.toISOString() : null).run();
  return token;
}

export async function criarHost(db, { id, pool = 'pool-a' }) {
  const token = `host-${crypto.randomUUID()}-${crypto.randomUUID()}`;
  await db.prepare('INSERT INTO hosts (id, nome, pool, token_hash, criado_em) VALUES (?, ?, ?, ?, ?)')
    .bind(id, id, pool, await hashDeToken(token), AGORA.toISOString()).run();
  return token;
}

export function pedidoBearer(token, url = 'https://agente.exemplo/v1/estado') {
  return new Request(url, { headers: { Authorization: `Bearer ${token}` } });
}

// Um par RSA local e a função que assina JWTs como o Access faria. O JWKS
// injecionado em identity() expõe só a chave pública.
export async function accessFalso() {
  const par = await crypto.subtle.generateKey(
    { name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' },
    true, ['sign', 'verify'],
  );
  const jwk = await crypto.subtle.exportKey('jwk', par.publicKey);
  jwk.kid = 'chave-de-teste';
  jwk.alg = 'RS256';
  jwk.use = 'sig';
  const buscar = async () => ({ keys: [jwk] });

  async function assinar(payload, { kid = 'chave-de-teste', chave = par.privateKey } = {}) {
    const enc = new TextEncoder();
    const cabecalho = b64url(enc.encode(JSON.stringify({ alg: 'RS256', kid, typ: 'JWT' })));
    const corpo = b64url(enc.encode(JSON.stringify(payload)));
    const assinatura = new Uint8Array(
      await crypto.subtle.sign('RSASSA-PKCS1-v1_5', chave, enc.encode(`${cabecalho}.${corpo}`)),
    );
    return `${cabecalho}.${corpo}.${b64url(assinatura)}`;
  }

  return { buscar, assinar };
}

// Payload típico do JWT do Access para uma identidade válida.
export function payloadAccess({ sub = 'user-1', email = 'ana@loja.example', aud = 'aud-da-app', minutos = 5 } = {}) {
  const agora = Math.floor(Date.now() / 1000);
  return {
    sub, email, aud: [aud],
    iss: 'https://equipa.cloudflareaccess.com',
    iat: agora, exp: agora + minutos * 60,
  };
}

export const CONFIG_ACCESS = { teamDomain: 'equipa', audience: 'aud-da-app' };

export function pedidoAccess(jwt) {
  return new Request('https://app.exemplo/api/lojas', {
    headers: jwt ? { 'Cf-Access-Jwt-Assertion': jwt } : {},
  });
}

// A configuração Shopify de teste (MRA-03): duas vars públicas e dois secrets,
// o do cookie dedicado e diferente do client secret.
export const CONFIG_SHOPIFY_TESTE = {
  SHOPIFY_CLIENT_ID: 'cliente-shopify-de-teste',
  SHOPIFY_REDIRECT_URI: 'https://app.exemplo/api/shopify/callback',
  SHOPIFY_CLIENT_SECRET: 'shpss_segredo_de_teste_da_app',
  SHOPIFY_OAUTH_STATE_SECRET: 'segredo-dedicado-do-cookie-oauth-0123456789',
};

// A query de um pedido de instalação como a Shopify a assina: `hmac` é o
// HMAC-SHA256 hex da mensagem (parâmetros por ordem de chave, `k=v` unidos por
// `&`, sem escapes — os valores dos testes não têm `%`, `&` nem `=`).
export function queryInstalacaoAssinada(params, segredo = CONFIG_SHOPIFY_TESTE.SHOPIFY_CLIENT_SECRET) {
  const mensagem = Object.entries(params)
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
    .map(([k, v]) => `${k}=${v}`).join('&');
  const query = new URLSearchParams(params);
  query.append('hmac', createHmac('sha256', segredo).update(mensagem).digest('hex'));
  return query;
}

// Um keystore de teste com uma ou duas versões.
export function keystoreTeste(versoes = [1]) {
  const mapa = {};
  for (const v of versoes) {
    mapa[v] = btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(32))));
  }
  return mapa;
}
