// Router do plano de agente — `agente.<dominio>` (BETA-ARCHITECTURE.md §3.3,
// §3.7, §6; CONTRATO-API.md §«Plano de agente»).
//
// Este hostname fica FORA do Cloudflare Access: sem browser, sem OTP, sem SPA,
// sem assets. Aqui dentro só existem os caminhos `/v1/*` do contrato,
// autenticados por bearer token, e há dois âmbitos que nunca se misturam:
//
//   host    — HOST_TOKEN (um por host): recebe trabalho de provisionamento do
//             pool do host. Nunca acede a dados de loja nenhuma.
//   agente  — AGENT_TOKEN (um por loja): a loja deriva-se do token, nunca do
//             corpo do pedido.
//
// M2-A entrega a superfície e a autenticação; os handlers concretos são dos
// blocos seguintes (M2-B provisioning, M2-E estado/comandos). Por isso cada
// rota autenticada responde 501 — depois de 401/403, nunca antes: um token
// inválido não aprende sequer se a rota existe.
//
// Caminhos fora da tabela respondem 404 SEM autenticação: a tabela de
// caminhos é pública (está no CONTRATO-API), e não autenticar primeiro evita
// gastar uma ida à base — e um oráculo de timing sobre tokens — em caminhos
// que não existem.

import { erro, ErroHttp } from './http.js';
import { autenticarAgente, autenticarHost, hashDeToken } from './agente.js';

// A tabela fechada de rotas. Um caminho novo entra aqui com o bloco que o
// implementa — nunca "à prova" antes disso.
const ROTAS = [
  { padrao: /^\/v1\/estado$/, metodo: 'POST', ambito: 'agente' },
  { padrao: /^\/v1\/utilizacao$/, metodo: 'POST', ambito: 'agente' },
  { padrao: /^\/v1\/comandos$/, metodo: 'GET', ambito: 'agente' },
  { padrao: /^\/v1\/comandos\/[^/]+\/resultado$/, metodo: 'POST', ambito: 'agente' },
  { padrao: /^\/v1\/credenciais$/, metodo: 'GET', ambito: 'agente' },
  { padrao: /^\/v1\/lease$/, metodo: 'GET', ambito: 'agente' },
  { padrao: /^\/v1\/provisioning\/claim$/, metodo: 'POST', ambito: 'host' },
  { padrao: /^\/v1\/provisioning\/[^/]+\/passo$/, metodo: 'POST', ambito: 'host' },
  { padrao: /^\/v1\/provisioning\/[^/]+\/resultado$/, metodo: 'POST', ambito: 'host' },
];

function rotaDe(pathname, metodo) {
  let caminhoExiste = false;
  for (const rota of ROTAS) {
    if (!rota.padrao.test(pathname)) continue;
    if (rota.metodo === metodo) return rota;
    caminhoExiste = true;
  }
  if (caminhoExiste) throw new ErroHttp(405, 'Método não permitido.');
  return null;
}

function bearerDe(request) {
  const correspondencia = /^Bearer (.+)$/.exec(request.headers.get('Authorization') ?? '');
  return correspondencia ? correspondencia[1].trim() : null;
}

// Uma credencial válida no âmbito errado é 403, não 401: quem a apresenta já
// a possui, logo o 403 não lhe revela nada que ela não saiba — e a operação
// fica muito mais fácil de diagnosticar do que um 401 cego.
async function autenticarNoAmbito(db, request, ambito) {
  try {
    return ambito === 'host'
      ? await autenticarHost(db, request)
      : await autenticarAgente(db, request);
  } catch (falha) {
    if (falha?.estado === 401 && await existeNoOutroAmbito(db, request, ambito)) {
      throw new ErroHttp(403, 'A credencial não pertence a este âmbito.');
    }
    throw falha;
  }
}

async function existeNoOutroAmbito(db, request, ambito) {
  const token = bearerDe(request);
  if (!token) return false;
  const hash = await hashDeToken(token);
  const linha = ambito === 'host'
    ? await db.prepare(
      'SELECT id FROM agent_tokens WHERE token_hash = ? AND revogado_em IS NULL',
    ).bind(hash).first()
    : await db.prepare('SELECT id FROM hosts WHERE token_hash = ?').bind(hash).first();
  return linha !== null;
}

// O Worker chama isto para qualquer pedido que chegue pelo hostname de
// agente. Tudo o que não é um /v1/* do contrato é 404 — sem exceções.
export async function responderPlanoAgente(request, env) {
  const { pathname } = new URL(request.url);
  const rota = pathname.startsWith('/v1/') ? rotaDe(pathname, request.method) : null;
  if (!rota) return erro(404, 'Não encontrado.');
  await autenticarNoAmbito(env.APP_DB, request, rota.ambito);
  // Autenticado e no âmbito certo. Os handlers chegam em M2-B e M2-E.
  return erro(501, 'Não implementado.');
}
