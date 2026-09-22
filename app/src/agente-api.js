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
// M2-B liga as três rotas de provisioning (claim, passo, resultado). As rotas
// de loja continuam a responder 501 até M2-E — depois de autenticar, nunca
// antes: um token inválido não aprende sequer se a rota existe.
//
// Caminhos fora da tabela respondem 404 SEM autenticação: a tabela de
// caminhos é pública (está no CONTRATO-API), e não autenticar primeiro evita
// gastar uma ida à base — e um oráculo de timing sobre tokens — em caminhos
// que não existem.

import { erro, json, ErroHttp } from './http.js';
import { autenticarAgente, autenticarHost, hashDeToken } from './agente.js';
import { reclamarJob, registarPasso, registarResultado } from './provisioning.js';
import { keksDeSegredo } from './cifra.js';

// Corpos do plano de agente são pequenos: um passo, um resultado, um claim
// vazio. 16 KB é folga larga.
const LIMITE_CORPO = 16 * 1024;

// O Content-Length nem sempre vem materializado (bodies string em undici,
// chunked em produção) — o limite aplica-se ao cabeçalho E ao corpo lido.
async function lerJsonOpcional(request) {
  const tamanho = Number(request.headers.get('Content-Length') ?? 0);
  if (tamanho > LIMITE_CORPO) throw new ErroHttp(413, 'Pedido demasiado grande.');
  const texto = await request.text();
  if (!texto.trim()) return null;
  if (texto.length > LIMITE_CORPO) throw new ErroHttp(413, 'Pedido demasiado grande.');
  try {
    return JSON.parse(texto);
  } catch {
    throw new ErroHttp(400, 'Corpo do pedido inválido.');
  }
}

// POST /v1/provisioning/claim — claim atómico, server-side, no máximo um job
// do pool do host. O pedido NÃO nomeia loja (§7.2): um corpo que a nomeie é
// rejeitado, não ignorado — um cliente que a envia está enganado e convém
// saber-se. Sem trabalho, 204: o provisionador faz polling e "nada" é o caso
// normal.
async function claimDeProvisionamento(request, env, autenticacao) {
  const corpo = await lerJsonOpcional(request);
  if (corpo && (corpo.store_id != null || corpo.loja != null || corpo.slug != null)) {
    throw new ErroHttp(400, 'O claim não nomeia loja — a atribuição é do control plane.');
  }
  const resultado = await reclamarJob(env.APP_DB, {
    hostId: autenticacao.hostId,
    pool: autenticacao.pool,
    keystore: keksDeSegredo(env.CREDENTIALS_KEKS),
  });
  if (!resultado) return new Response(null, { status: 204 });
  // A resposta leva o agent token em claro. `json()` marca sempre
  // `Cache-Control: no-store` — esta é a resposta em que isso mais importa.
  return json(resultado);
}

// POST /v1/provisioning/<job>/passo — progresso por passo nomeado.
async function passoDeProvisionamento(request, env, autenticacao, [jobId]) {
  const corpo = await lerJsonOpcional(request);
  if (typeof corpo?.passo !== 'string') throw new ErroHttp(400, 'Passo em falta.');
  return json(await registarPasso(env.APP_DB, {
    jobId: decodeURIComponent(jobId), hostId: autenticacao.hostId, passo: corpo.passo,
  }));
}

// POST /v1/provisioning/<job>/resultado — resultado final, idempotente.
async function resultadoDeProvisionamento(request, env, autenticacao, [jobId]) {
  const corpo = await lerJsonOpcional(request);
  if (typeof corpo?.estado !== 'string') throw new ErroHttp(400, 'Resultado em falta.');
  return json(await registarResultado(env.APP_DB, {
    jobId: decodeURIComponent(jobId),
    hostId: autenticacao.hostId,
    estado: corpo.estado,
    erro: corpo.erro ?? null,
  }));
}

// A tabela fechada de rotas. Um caminho novo entra aqui com o bloco que o
// implementa — nunca "à prova" antes disso.
const ROTAS = [
  { padrao: /^\/v1\/estado$/, metodo: 'POST', ambito: 'agente' },
  { padrao: /^\/v1\/utilizacao$/, metodo: 'POST', ambito: 'agente' },
  { padrao: /^\/v1\/comandos$/, metodo: 'GET', ambito: 'agente' },
  { padrao: /^\/v1\/comandos\/([^/]+)\/resultado$/, metodo: 'POST', ambito: 'agente' },
  { padrao: /^\/v1\/credenciais$/, metodo: 'GET', ambito: 'agente' },
  { padrao: /^\/v1\/lease$/, metodo: 'GET', ambito: 'agente' },
  { padrao: /^\/v1\/provisioning\/claim$/, metodo: 'POST', ambito: 'host', handler: claimDeProvisionamento },
  { padrao: /^\/v1\/provisioning\/([^/]+)\/passo$/, metodo: 'POST', ambito: 'host', handler: passoDeProvisionamento },
  { padrao: /^\/v1\/provisioning\/([^/]+)\/resultado$/, metodo: 'POST', ambito: 'host', handler: resultadoDeProvisionamento },
];

function rotaDe(pathname, metodo) {
  let caminhoExiste = false;
  for (const rota of ROTAS) {
    const correspondencia = rota.padrao.exec(pathname);
    if (!correspondencia) continue;
    if (rota.metodo === metodo) return { ...rota, params: correspondencia.slice(1) };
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
  const autenticacao = await autenticarNoAmbito(env.APP_DB, request, rota.ambito);
  if (!rota.handler) return erro(501, 'Não implementado.'); // rotas de loja: M2-E
  return await rota.handler(request, env, autenticacao, rota.params);
}
