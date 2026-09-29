// Autenticação do plano de agente — agente.<dominio> (BETA-ARCHITECTURE.md
// §3.3, §3.7, §6).
//
// Este hostname fica FORA do Cloudflare Access: um agente não tem browser e
// não faz OTP. A autenticação é só bearer, e há dois âmbitos que nunca se
// misturam:
//
//   AGENT_TOKEN (um por loja)  → resolve a loja do pedido. A loja deriva-se
//     do token, nunca do corpo. Um `store_id` vindo no pedido serve, quando
//     muito, para validar contra a loja derivada e rejeitar divergências.
//   HOST_TOKEN (um por host)   → dá acesso a receber trabalho de
//     provisionamento do pool do host. Não dá acesso a dados de loja nenhuma.
//
// Em ambos, a APP D1 guarda só o hash SHA-256 do token; o valor em claro vive
// no host (env/<loja>.env ou o ficheiro de ambiente do host).

import { ErroHttp } from './http.js';

// Um token opaco de 256 bits, gerado com CSPRNG e nunca derivado de um id.
// Serve os tokens de agente que o control plane emite no provisionamento: o
// valor em claro sai uma única vez, no payload do job, e na base fica o hash.
export function gerarTokenOpaco() {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  return btoa(String.fromCharCode(...bytes))
    .replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

export async function hashDeToken(token) {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(token));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

function extrairBearer(request) {
  const cabecalho = request.headers.get('Authorization') ?? '';
  const correspondencia = /^Bearer (.+)$/.exec(cabecalho);
  if (!correspondencia) throw new ErroHttp(401, 'Credencial de agente em falta.');
  return correspondencia[1].trim();
}

// Autentica um pedido de sincronizar.py. Devolve { tipo, storeId, tokenId }.
// O token da loja A nunca alcança a loja B: a loja vem da linha do token.
export async function autenticarAgente(db, request) {
  const hash = await hashDeToken(extrairBearer(request));
  const linha = await db.prepare(
    `SELECT id, store_id FROM agent_tokens
     WHERE token_hash = ? AND revogado_em IS NULL`,
  ).bind(hash).first();
  if (!linha) throw new ErroHttp(401, 'Credencial de agente inválida.');
  return { tipo: 'agente', storeId: linha.store_id, tokenId: linha.id };
}

// Autentica um pedido de provisionador.py. Devolve { tipo, hostId, pool }.
// Regista visto_em — é como o control plane sabe que o host está vivo.
export async function autenticarHost(db, request, agora = new Date()) {
  const hash = await hashDeToken(extrairBearer(request));
  const linha = await db.prepare(
    'SELECT id, pool FROM hosts WHERE token_hash = ?',
  ).bind(hash).first();
  if (!linha) throw new ErroHttp(401, 'Credencial de host inválida.');
  await db.prepare('UPDATE hosts SET visto_em = ? WHERE id = ?')
    .bind(agora.toISOString(), linha.id).run();
  return { tipo: 'host', hostId: linha.id, pool: linha.pool };
}

// Guarda anti-confusão de âmbito: um corpo que nomeie uma loja diferente da
// derivada do token é rejeitado. Um host nunca nomeia uma loja; uma loja
// nunca nomeia um host.
export function validarLojaDeclarada(autenticacao, lojaDeclarada) {
  if (autenticacao.tipo !== 'agente') {
    throw new ErroHttp(403, 'Este âmbito não acede a lojas.');
  }
  if (lojaDeclarada != null && lojaDeclarada !== autenticacao.storeId) {
    throw new ErroHttp(403, 'A loja declarada não corresponde à credencial.');
  }
  return autenticacao.storeId;
}
