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
// M2-B liga as três rotas de provisioning (claim, passo, resultado). M2-E
// liga `POST /v1/estado` e o transporte de comandos de loja (`GET
// /v1/comandos`, `POST /v1/comandos/<id>/resultado` — decisão «M2-E command
// delivery semantics», 2026-09-28). As restantes rotas de loja continuam a
// responder 501 — depois de autenticar, nunca antes: um token inválido não
// aprende sequer se a rota existe.
//
// Caminhos fora da tabela respondem 404 SEM autenticação: a tabela de
// caminhos é pública (está no CONTRATO-API), e não autenticar primeiro evita
// gastar uma ida à base — e um oráculo de timing sobre tokens — em caminhos
// que não existem.

import { erro, json, decodificarId, lerCorpoLimitado, ErroHttp } from './http.js';
import { autenticarAgente, autenticarHost, hashDeToken } from './agente.js';
import { reclamarJob, registarPasso, registarResultado } from './provisioning.js';
import { registarEstado } from './estado.js';
import { entregarComando, registarResultadoComando } from './comandos.js';

// Corpos do plano de agente são pequenos: um passo, um resultado, um claim
// vazio. 16 KB é folga larga. O limite é aplicado em BYTES durante a leitura
// do stream (lerCorpoLimitado): um corpo chunked sem Content-Length não o
// contorna, e nada acima do limite é materializado.
const LIMITE_CORPO = 16 * 1024;

// Corpo AUSENTE é diferente de JSON `null`: o primeiro é «nada foi enviado»
// (permitido no claim), o segundo é um valor JSON inválido para o contrato
// (400). Um símbolo sentinela distingue os dois — `JSON.parse('null')`
// devolve `null`, que era indistinguível de «sem corpo» (LOW-4).
const CORPO_AUSENTE = Symbol('corpo-ausente');

async function lerJsonOpcional(request) {
  const texto = await lerCorpoLimitado(request, LIMITE_CORPO);
  if (!texto.trim()) return CORPO_AUSENTE;
  try {
    return JSON.parse(texto);
  } catch {
    throw new ErroHttp(400, 'Corpo do pedido inválido.');
  }
}

// POST /v1/provisioning/claim — claim atómico, server-side, no máximo um job
// do pool do host. O pedido NÃO nomeia loja (§7.2) e o contrato do corpo é
// FECHADO: ausente ou `{}`. Um corpo que tente nomear loja é rejeitado — um
// cliente que o envia está enganado e convém saber-se — e qualquer outro
// valor (campos arbitrários, `null`, array, escalar) também: o que não está
// no contrato não é ignorado em silêncio. Sem trabalho, 204: o provisionador
// faz polling e "nada" é o caso normal.
async function claimDeProvisionamento(request, env, autenticacao, _params, agora) {
  const corpo = await lerJsonOpcional(request);
  if (corpo !== CORPO_AUSENTE
      && (corpo === null || typeof corpo !== 'object' || Array.isArray(corpo)
        || Object.keys(corpo).length > 0)) {
    throw new ErroHttp(400, 'O claim não tem corpo — a atribuição é do control plane.');
  }
  const resultado = await reclamarJob(env.APP_DB, {
    hostId: autenticacao.hostId,
    pool: autenticacao.pool,
    agora,
  });
  // 204 também é uma resposta do plano de agente: sem Cache-Control, um
  // intermediário podia cachear «sem trabalho» e atrasar a entrega do job.
  if (!resultado) {
    return new Response(null, { status: 204, headers: { 'Cache-Control': 'no-store' } });
  }
  // A resposta leva o agent token em claro. `json()` marca sempre
  // `Cache-Control: no-store` — esta é a resposta em que isso mais importa.
  return json(resultado);
}

// POST /v1/provisioning/<job>/passo — progresso por passo nomeado. O corpo
// traz o `claim_nonce` recebido no claim: é a identidade da tentativa, sem
// ela a escrita não é sequer tentada (400).
async function passoDeProvisionamento(request, env, autenticacao, [jobId], agora) {
  const corpo = await lerJsonOpcional(request);
  if (typeof corpo?.passo !== 'string') throw new ErroHttp(400, 'Passo em falta.');
  if (typeof corpo?.claim_nonce !== 'string' || !corpo.claim_nonce) {
    throw new ErroHttp(400, 'claim_nonce em falta — a tentativa identifica-se pelo nonce do claim.');
  }
  return json(await registarPasso(env.APP_DB, {
    jobId: decodificarId(jobId),
    hostId: autenticacao.hostId,
    passo: corpo.passo,
    claimNonce: corpo.claim_nonce,
    agora,
  }));
}

// POST /v1/provisioning/<job>/resultado — resultado final, idempotente POR
// TENTATIVA ((job_id, claim_nonce)): a reentrega do mesmo resultado com o
// mesmo nonce confirma sem reexecutar; um nonce de tentativa morta nunca
// fecha a tentativa ativa.
async function resultadoDeProvisionamento(request, env, autenticacao, [jobId], agora) {
  const corpo = await lerJsonOpcional(request);
  if (typeof corpo?.estado !== 'string') throw new ErroHttp(400, 'Resultado em falta.');
  if (typeof corpo?.claim_nonce !== 'string' || !corpo.claim_nonce) {
    throw new ErroHttp(400, 'claim_nonce em falta — a tentativa identifica-se pelo nonce do claim.');
  }
  return json(await registarResultado(env.APP_DB, {
    jobId: decodificarId(jobId),
    hostId: autenticacao.hostId,
    estado: corpo.estado,
    erro: corpo.erro ?? null,
    claimNonce: corpo.claim_nonce,
    agora,
  }));
}

// POST /v1/estado — o documento situacao/1 do host, projetado em
// store_runtime_state (M2-E). A loja é a do AGENT_TOKEN; o `loja` do
// documento só valida contra ela. Sem corpo não há relato: 400.
async function estadoDaLoja(request, env, autenticacao, _params, agora) {
  const corpo = await lerJsonOpcional(request);
  if (corpo === CORPO_AUSENTE) throw new ErroHttp(400, 'O estado tem de ser um documento situacao/1.');
  return json(await registarEstado(env.APP_DB, {
    storeId: autenticacao.storeId,
    documento: corpo,
    agora,
  }));
}

// GET /v1/comandos — a tentativa em voo da loja do token (no máximo uma, FIFO).
// Sem corpo e sem query: a loja e a fila decidem-se só no servidor. Nada a
// entregar — incluindo a cabeça da fila em recuo — é 204.
async function comandosDaLoja(request, env, autenticacao, _params, agora) {
  if (new URL(request.url).search) {
    throw new ErroHttp(400, 'GET /v1/comandos não aceita parâmetros — a loja é a da credencial.');
  }
  if (await lerJsonOpcional(request) !== CORPO_AUSENTE) {
    throw new ErroHttp(400, 'GET /v1/comandos não tem corpo.');
  }
  const tentativa = await entregarComando(env.APP_DB, { storeId: autenticacao.storeId, agora });
  if (!tentativa) {
    return new Response(null, { status: 204, headers: { 'Cache-Control': 'no-store' } });
  }
  return json({ comandos: [tentativa] });
}

// POST /v1/comandos/<id>/resultado — fecha a tentativa viva. Idempotente por
// tentativa (command_id + claim_nonce); nonce morto ou resultado divergente
// é 409; id de outra loja é 404.
async function resultadoDeComando(request, env, autenticacao, [commandId], agora) {
  const corpo = await lerJsonOpcional(request);
  if (corpo === CORPO_AUSENTE) throw new ErroHttp(400, 'Resultado em falta.');
  return json(await registarResultadoComando(env.APP_DB, {
    storeId: autenticacao.storeId,
    commandId: decodificarId(commandId),
    corpo,
    agora,
  }));
}

// A tabela fechada de rotas. Um caminho novo entra aqui com o bloco que o
// implementa — nunca "à prova" antes disso.
const ROTAS = [
  { padrao: /^\/v1\/estado$/, metodo: 'POST', ambito: 'agente', handler: estadoDaLoja },
  { padrao: /^\/v1\/utilizacao$/, metodo: 'POST', ambito: 'agente' },
  { padrao: /^\/v1\/comandos$/, metodo: 'GET', ambito: 'agente', handler: comandosDaLoja },
  { padrao: /^\/v1\/comandos\/([^/]+)\/resultado$/, metodo: 'POST', ambito: 'agente', handler: resultadoDeComando },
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
async function autenticarNoAmbito(db, request, ambito, agora) {
  try {
    return ambito === 'host'
      ? await autenticarHost(db, request, agora)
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
// `agora` vem do relógio do Worker (injetaável nos testes): nada neste plano
// consulta a data do sistema diretamente.
export async function responderPlanoAgente(request, env, agora = new Date()) {
  const { pathname } = new URL(request.url);
  const rota = pathname.startsWith('/v1/') ? rotaDe(pathname, request.method) : null;
  if (!rota) return erro(404, 'Não encontrado.');
  const autenticacao = await autenticarNoAmbito(env.APP_DB, request, rota.ambito, agora);
  if (!rota.handler) return erro(501, 'Não implementado.'); // restantes rotas de loja
  return await rota.handler(request, env, autenticacao, rota.params, agora);
}
