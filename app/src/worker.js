// O Worker de entrada do plano da app — `app.<dominio>` (BETA-ARCHITECTURE.md
// §3.6, §3.7, §6) — e, desde M2-A, também do plano de agente —
// `agente.<dominio>`, que partilha este Worker mas é outra superfície:
// sem Access, sem SPA, só bearer e só `/v1/*` (ver agente-api.js).
//
// M1 entrega o vertical slice do Account + Store Setup e mais nada:
//
//   POST /api/claim                       convite → store + membership owner
//   GET  /api/lojas                       as lojas do utilizador (só as dele)
//   GET  /api/lojas/:id/wizard/loja       passo 1, derivado, pré-preenchido
//   POST /api/lojas/:id/wizard/loja       desired revisão N+1 (+ provisioning)
//
// M2-F acrescenta o primeiro comando de ponta a ponta:
//
//   GET  /api/lojas/:id/comandos          estado real (runtime) + comandos
//   POST /api/lojas/:id/comandos          pedir `pausar` / `retomar`
//
// Regras que não se contornam aqui:
//
//   - a identidade do plano da app vem SÓ do JWT do Access, por `identity()`.
//     Sem JWT válido é 401 e não há segundo caminho de autenticação;
//   - o plano de agente é o inverso: SÓ bearer, e um JWT do Access não vale
//     nada lá — os dois planos nunca partilham credenciais;
//   - um `store_id` do browser nunca autoriza: toda a rota de loja passa por
//     `exigirMembership()`, que devolve 404 a quem não tem membership — 403
//     confirmaria que a loja existe;
//   - o browser não decide conclusão de passo, revisão atual nem criação de
//     provisioning job. Decide-se tudo deste lado.
//
// O token do claim vai no CORPO, nunca no caminho nem na query: um
// `/claim/<token>` chega a logs de servidor, ao redirect do Access, a histórico
// de browser e a Referer. O link do convite é `/claim#<token>` — o fragmento
// não é enviado em pedido HTTP nenhum — e a SPA envia-o por POST.

import { erro, json, responderErro, decodificarId, lerCorpoLimitado, ErroHttp } from './http.js';
import { identity, espelharPerfil } from './identity.js';
import { exigirMembership, lojasDoUtilizador } from './autorizacao.js';
import { consumirClaim } from './claims.js';
import { trocarClaimPorLoja } from './loja.js';
import { lerOnboarding, nomeDaLoja, preencherDeOnboarding } from './onboarding.js';
import { estadoDoPasso1, validarPayload } from './wizard.js';
import { gravarRevisao, revisaoAtual } from './desired.js';
import { criarJobDeProvisionamento, jobDeProvisionamento } from './provisioning.js';
import { responderPlanoAgente } from './agente-api.js';
import { estadoReportado } from './estado.js';
import { comandosRecentes, emitirComando } from './pausa.js';

const LIMITE_CORPO = 512 * 1024; // a desired config de uma loja cabe aqui com folga

// O limite aplica-se em BYTES durante a leitura do stream (src/http.js): um
// corpo sem Content-Length (chunked) não o contorna, e nada acima do limite é
// materializado.
async function lerJson(request) {
  const texto = await lerCorpoLimitado(request, LIMITE_CORPO);
  try {
    return JSON.parse(texto);
  } catch {
    throw new ErroHttp(400, 'Corpo do pedido inválido.');
  }
}

// `buscarJwks` é a única costura injetável de rede: em produção o identity()
// vai ao endpoint de certs do team domain; nos testes recebe o JWKS do Access
// falso. `relogio` é a costura do tempo: em produção é a data do sistema; nos
// testes é um instante fixo, para a suite ser determinística em qualquer data.
// Fora daqui nada nesta app sabe que o Cloudflare Access existe.
//
// Cada `criarWorker()` devolve uma instância que FECHA sobre as suas próprias
// costuras — sem estado de módulo mutável: dois workers com relógios
// diferentes podem coexistir e ser intercalados sem se contaminarem (LOW-2).
function configAccess(env, buscarJwks) {
  const { ACCESS_TEAM_DOMAIN: teamDomain, ACCESS_AUD: audience } = env;
  // Falta de configuração é falha nossa, não do pedido: sai como 500 genérico,
  // sem dizer ao browser o que falta.
  if (!teamDomain || !audience) throw new Error('Access por configurar.');
  return buscarJwks
    ? { teamDomain, audience, buscar: buscarJwks }
    : { teamDomain, audience };
}

// Toda a rota autenticada começa aqui: JWT do Access → identidade → espelho de
// perfil (§4). O espelho é idempotente e corre a cada pedido.
async function autenticar(request, env, buscarJwks) {
  const identidade = await identity(request, configAccess(env, buscarJwks));
  await espelharPerfil(env.APP_DB, identidade);
  return identidade;
}

// POST /api/claim — a troca do convite. O claim é one-time e atómico; a loja
// nasce do mesmo consumo (§7.1).
async function postClaim(request, env, buscarJwks) {
  const identidade = await autenticar(request, env, buscarJwks);
  const { token } = await lerJson(request);
  if (typeof token !== 'string' || !token.trim()) {
    throw new ErroHttp(400, 'Convite em falta.');
  }
  const resultado = await consumirClaim(env.APP_DB, token.trim(), { identidade });

  // O nome da loja é a resposta do onboarding que o convite carrega. Resolvê-lo
  // depois do consumo é deliberado: se a INTAKE não responder, o convite fica
  // consumido mas sem loja, e a reapresentação do mesmo link (replay da mesma
  // identidade) retoma a criação em vez de queimar o convite.
  const onboarding = await lerOnboarding(env.INTAKE_DB, resultado.claim.onboarding_id);
  const troca = await trocarClaimPorLoja(env.APP_DB, {
    resultadoClaim: resultado, identidade, nome: nomeDaLoja(onboarding),
  });
  return json({
    estado: resultado.estado === 'replay' ? 'replay' : troca.estado,
    loja: troca.loja,
  });
}

// GET /api/lojas — só as lojas do utilizador. Quem não tem nenhuma recebe uma
// lista vazia: não vê ids alheios nem confirma que existem.
async function getLojas(request, env, buscarJwks) {
  const identidade = await autenticar(request, env, buscarJwks);
  return json({ lojas: await lojasDoUtilizador(env.APP_DB, identidade.id) });
}

// A loja de uma rota, resolvida SEMPRE por membership.
async function lojaAutorizada(request, env, storeId, buscarJwks) {
  const identidade = await autenticar(request, env, buscarJwks);
  await exigirMembership(env.APP_DB, identidade.id, storeId);
  const loja = await env.APP_DB.prepare(
    'SELECT id, slug, nome, estado, desired_revision, effective_revision FROM stores WHERE id = ?',
  ).bind(storeId).first();
  if (!loja) throw new ErroHttp(404, 'Loja não encontrada.');
  return { identidade, loja };
}

// O claim que deu origem à loja — é dele que vem o onboarding a pré-preencher.
async function onboardingDaLoja(env, storeId) {
  const claim = await env.APP_DB.prepare(
    'SELECT onboarding_id FROM claims WHERE store_id = ?',
  ).bind(storeId).first();
  return lerOnboarding(env.INTAKE_DB, claim?.onboarding_id);
}

// GET /api/lojas/:id/wizard/loja — o passo 1.
//
// Sem revisão nenhuma, o passo nasce pré-preenchido com as respostas do
// onboarding; com revisão, mostra o que está gravado. Em ambos os casos o
// estado do passo é DERIVADO — nunca uma flag lida da base.
//
// `runtime` é SÓ a projeção reportada pelo host (store_runtime_state, M2-E):
// `null` enquanto o host não reportou — mesmo com revisão desired gravada ou
// provisioning job concluído. Intenção nunca é mostrada como realidade (§3.2).
async function getWizardLoja(request, env, storeId, agora, buscarJwks) {
  const { loja } = await lojaAutorizada(request, env, storeId, buscarJwks);
  const revisao = await revisaoAtual(env.APP_DB, storeId);
  let payload = revisao?.payload ?? null;
  let porResponder = [];
  if (!payload) {
    const preenchimento = preencherDeOnboarding(await onboardingDaLoja(env, storeId));
    payload = { campos: preenchimento.campos };
    porResponder = preenchimento.por_responder;
  }
  return json({
    loja,
    revisao_atual: revisao?.revision ?? 0,
    passo: estadoDoPasso1(payload),
    por_responder: porResponder,
    provisionamento: await jobDeProvisionamento(env.APP_DB, storeId),
    runtime: await estadoReportado(env.APP_DB, storeId, agora),
  });
}

// POST /api/lojas/:id/wizard/loja — grava a revisão seguinte e, quando o passo
// fecha, agenda o provisionamento. O browser manda a revisão que estava a
// editar; se já não for a atual, é conflito (§3.10).
async function postWizardLoja(request, env, storeId, agora, buscarJwks) {
  const { identidade, loja } = await lojaAutorizada(request, env, storeId, buscarJwks);
  const corpo = await lerJson(request);
  const payload = validarPayload(corpo);
  const base = corpo.base_revision;
  if (!Number.isSafeInteger(base) || base < 0) {
    throw new ErroHttp(400, 'Revisão base em falta.');
  }
  const { revision } = await gravarRevisao(env.APP_DB, {
    storeId, baseRevision: base, payload, ator: identidade.id, agora,
  });

  const passo = estadoDoPasso1(payload);
  // A criação é sempre delegada à função, que é a dona da regra: job vivo
  // (pending/running/succeeded) devolve o que existe — idempotência do
  // wizard — e job terminal (failed/expired) abre o ciclo de recuperação
  // (§11.5). O agent token não nasce aqui: é cunhado no claim (M4).
  let provisionamento = await jobDeProvisionamento(env.APP_DB, storeId);
  if (passo.completo) {
    const criacao = await criarJobDeProvisionamento(env.APP_DB, {
      loja, desiredRevision: revision, ator: identidade.id, agora,
    });
    provisionamento = criacao.job;
  }
  return json({ revisao_atual: revision, passo, provisionamento });
}

// GET /api/lojas/:id/comandos — a visão geral do assistente: o estado REAL
// que o host reportou (`runtime`, com `pausada`) e os comandos recentes. O
// browser decide o que mostrar pelo `runtime`, nunca pelo último pedido.
async function getComandos(request, env, storeId, agora, buscarJwks) {
  await lojaAutorizada(request, env, storeId, buscarJwks);
  return json({
    runtime: await estadoReportado(env.APP_DB, storeId, agora),
    comandos: await comandosRecentes(env.APP_DB, { storeId, agora }),
  });
}

// POST /api/lojas/:id/comandos — `{ tipo: pausar | retomar, chave }`. 201
// para um comando novo; 200 para o replay da mesma chave.
async function postComandos(request, env, storeId, agora, buscarJwks) {
  const { identidade } = await lojaAutorizada(request, env, storeId, buscarJwks);
  const corpo = await lerJson(request);
  const { comando, replay } = await emitirComando(env.APP_DB, {
    storeId, ator: identidade.id, corpo, agora,
  });
  return json({ comando, replay }, { estado: replay ? 200 : 201 });
}

const ROTA_WIZARD = /^\/api\/lojas\/([^/]+)\/wizard\/loja$/;
const ROTA_COMANDOS = /^\/api\/lojas\/([^/]+)\/comandos$/;

// O hostname do plano de agente (§3.7). Var pública — não é segredo — com a
// omissão a apontar para produção; os testes sobrepõem-na no env.
function hostnameAgente(env) {
  return env.AGENTE_HOSTNAME ?? 'agente.mailreplyassistant.com';
}

export function criarWorker({ buscarJwks, relogio } = {}) {
  const buscarJwksLocal = buscarJwks ?? null;
  const relogioLocal = relogio ?? (() => new Date());
  return {
    async fetch(request, env) {
      const url = new URL(request.url);
      const { pathname } = url;
      const metodo = request.method;
      const agora = relogioLocal();
      try {
        // Bifurcação por hostname (M2-A): tudo o que chega por agente.* vai para
        // o plano de agente e mais nada — nem Access, nem /api/*, nem SPA.
        if (url.hostname === hostnameAgente(env)) {
          return await responderPlanoAgente(request, env, agora);
        }
        if (pathname === '/api/claim' && metodo === 'POST') {
          return await postClaim(request, env, buscarJwksLocal);
        }
        if (pathname === '/api/lojas' && metodo === 'GET') {
          return await getLojas(request, env, buscarJwksLocal);
        }
        const wizard = ROTA_WIZARD.exec(pathname);
        if (wizard) {
          const storeId = decodificarId(wizard[1]);
          if (metodo === 'GET') return await getWizardLoja(request, env, storeId, agora, buscarJwksLocal);
          if (metodo === 'POST') {
            return await postWizardLoja(request, env, storeId, agora, buscarJwksLocal);
          }
          return erro(405, 'Método não permitido.');
        }
        const comandos = ROTA_COMANDOS.exec(pathname);
        if (comandos) {
          const storeId = decodificarId(comandos[1]);
          if (metodo === 'GET') return await getComandos(request, env, storeId, agora, buscarJwksLocal);
          if (metodo === 'POST') return await postComandos(request, env, storeId, agora, buscarJwksLocal);
          return erro(405, 'Método não permitido.');
        }
        return erro(404, 'Não encontrado.');
      } catch (falha) {
        return responderErro(falha);
      }
    },
  };
}

// O Worker que o wrangler serve: a instância de omissão, com o relógio do
// sistema e o JWKS real do Access. Os testes usam criarWorker() para obter
// instâncias com as suas próprias costuras.
export default criarWorker();
