// Fronteira de identidade (BETA-ARCHITECTURE.md §3.7).
//
// identity(request) é o ÚNICO sítio da aplicação que sabe que o Cloudflare
// Access existe. A política é `Include: Everyone` + OTP: o Access prova a
// posse de um endereço de email, e nada mais — autorização é membership
// (src/autorizacao.js), nunca o Access.
//
// A prova é o JWT de Cf-Access-Jwt-Assertion (RS256), verificado contra as
// chaves públicas do team domain, com validação de issuer, audience e
// expiração. Confiar só no header de email seria falsificável se a origem
// ficasse exposta por engano; o JWT não.
//
// Trocar o Access por outro IdP é alterar este ficheiro e mais nada.

import { ErroHttp } from './http.js';

function b64urlParaBytes(segmento) {
  const b64 = segmento.replace(/-/g, '+').replace(/_/g, '/');
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return bytes;
}

function b64urlParaJson(segmento) {
  try {
    return JSON.parse(new TextDecoder().decode(b64urlParaBytes(segmento)));
  } catch {
    throw new ErroHttp(401, 'Token de identidade inválido.');
  }
}

// Busca as chaves públicas do Access. Injecionável nos testes; em produção
// lê o endpoint de certs do team domain. O Worker pode fazer cache deste
// resultado — as chaves rodam devagar e uma falha de rede aqui é um 401.
async function buscarJwks(teamDomain) {
  const resposta = await fetch(`https://${teamDomain}.cloudflareaccess.com/cdn-cgi/access/certs`);
  if (!resposta.ok) throw new ErroHttp(401, 'Não foi possível verificar a identidade.');
  return resposta.json();
}

async function verificarJwt(token, { teamDomain, audience, buscar = buscarJwks, agora = new Date() }) {
  const partes = token.split('.');
  if (partes.length !== 3) throw new ErroHttp(401, 'Token de identidade inválido.');
  const cabecalho = b64urlParaJson(partes[0]);
  const payload = b64urlParaJson(partes[1]);
  if (cabecalho.alg !== 'RS256' || !cabecalho.kid) {
    throw new ErroHttp(401, 'Token de identidade inválido.');
  }
  const { keys } = await buscar(teamDomain);
  const jwk = (keys ?? []).find((k) => k.kid === cabecalho.kid && k.kty === 'RSA');
  if (!jwk) throw new ErroHttp(401, 'Token de identidade inválido.');
  const chave = await crypto.subtle.importKey(
    'jwk', jwk, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['verify'],
  );
  const assinaturaOk = await crypto.subtle.verify(
    'RSASSA-PKCS1-v1_5', chave,
    b64urlParaBytes(partes[2]),
    new TextEncoder().encode(`${partes[0]}.${partes[1]}`),
  );
  if (!assinaturaOk) throw new ErroHttp(401, 'Token de identidade inválido.');

  const emissor = `https://${teamDomain}.cloudflareaccess.com`;
  const audiences = Array.isArray(payload.aud) ? payload.aud : [payload.aud];
  if (payload.iss !== emissor
      || !audiences.includes(audience)
      || typeof payload.exp !== 'number'
      || payload.exp * 1000 <= agora.getTime()
      || !payload.sub
      || typeof payload.email !== 'string'
      || !payload.email.includes('@')) {
    throw new ErroHttp(401, 'Token de identidade inválido.');
  }
  return { id: payload.sub, email: payload.email.toLowerCase() };
}

// identity(request): devolve o utilizador do domínio a partir do que o
// Access garantiu. Sem JWT válido não há identidade — 401, sem fallback.
//
// config: { teamDomain, audience } — o domínio da organização Zero Trust e o
// AUD tag da aplicação Access à frente de app.<dominio>. `buscar` e `agora`
// existem para os testes.
export async function identity(request, config) {
  const token = request.headers.get('Cf-Access-Jwt-Assertion');
  if (!token) throw new ErroHttp(401, 'Autenticação em falta.');
  return verificarJwt(token, config);
}

// Espelho de perfil na APP D1 (§4: Identity): o Access é a fonte de verdade;
// a tabela users existe para as memberships terem a quem apontar. Idempotente
// — corre a cada pedido autenticado.
export async function espelharPerfil(db, identidade, agora = new Date()) {
  const iso = agora.toISOString();
  await db.prepare(
    `INSERT INTO users (id, email, nome, criado_em, visto_em)
     VALUES (?, ?, NULL, ?, ?)
     ON CONFLICT(id) DO UPDATE SET email = excluded.email, visto_em = excluded.visto_em`,
  ).bind(identidade.id, identidade.email, iso, iso).run();
  return db.prepare('SELECT id, email, nome FROM users WHERE id = ?').bind(identidade.id).first();
}
