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
// MRA-03 acrescenta a primeira metade do OAuth da Shopify (§7.3):
//
//   GET  /api/lojas/:id/shopify/instalar  302 para o authorize da Shopify + state
//
// MRA-04 acrescenta a segunda metade (o regresso da Shopify, sem :id — a loja
// vem do cookie assinado do state e é revalidada por membership):
//
//   GET  /api/shopify/callback            troca o code, guarda o token cifrado, 302 para o wizard
//
// MRA-07 acrescenta a leitura do estado das integrações: GET /api/lojas/:id/integracoes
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
import { registoStatement } from './audit.js';
import {
  MAX_STATES_VIVOS, canonicalizarShop, configShopify, iniciarState, pedidoDeInstalacaoFresco,
  urlDeAutorizacao, verificarHmacShopify,
} from './shopify-oauth.js';
import { concluirLigacaoShopify, respostaDeFalhaDoCallback } from './shopify-callback.js';
import { estadoDaShopify } from './integracoes.js';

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

// GET /api/lojas/:id/integracoes — o estado DERIVADO das integrações da loja
// (hoje só a Shopify; ver integracoes.js). Só campos sanitizados: nada de
// tokens, credenciais nem metadata em bruto. A loja é a do caminho, resolvida
// por membership.
async function getIntegracoes(request, env, storeId, buscarJwks) {
  await lojaAutorizada(request, env, storeId, buscarJwks);
  return json({ shopify: await estadoDaShopify(env.APP_DB, storeId) });
}

// GET /api/shopify/callback — a segunda metade do OAuth da Shopify (§7.3,
// MRA-04); a ordem e as garantias estão em shopify-callback.js. Qualquer falha,
// da identidade em diante, apaga o cookie do state e responde com uma mensagem
// fixa. O caminho é o do SHOPIFY_REDIRECT_URI documentado: a rota não lê o
// redirect_uri do pedido.
async function getShopifyCallback(request, env, agora, buscarJwks, buscarShopify) {
  try {
    const identidade = await autenticar(request, env, buscarJwks);
    return await concluirLigacaoShopify(env, {
      params: new URL(request.url).searchParams,
      cabecalhoCookie: request.headers.get('Cookie'),
      identidade,
      agora,
      buscar: buscarShopify,
    });
  } catch (falha) {
    return respostaDeFalhaDoCallback(falha);
  }
}

// GET /api/lojas/:id/shopify/instalar — a primeira metade do OAuth da Shopify
// (§7.3, MRA-03). Chega por NAVEGAÇÃO DE TOPO com a query de instalação que a
// Shopify assinou, reencaminhada sem alterações; responde 302 para
// https://<shop>/admin/oauth/authorize com o Set-Cookie do state.
//
// Ordem (cada passo só corre se o anterior passou; nada é escrito antes do 6):
//   1. identidade + membership da loja do caminho (401 / 404);
//   2. configuração Shopify completa e forte (500 genérico, sem fallback);
//   3. `hmac` da query presente e válido (403) — sem ele nada mais é lido;
//   4. `timestamp` assinado dentro da janela de frescura (403);
//   5. shop canónica e igual à recebida (400);
//   6. state novo e audit num só batch (tudo-ou-nada: se o audit falha não fica
//      state vivo), com o teto de states vivos (429);
//   7. 302.
// Não há caminho manual: a shop nunca vem de outro sítio que não a query
// assinada. O state e o cookie nunca vão para logs, audit nem erros.
async function getShopifyInstalar(request, env, storeId, agora, buscarJwks) {
  const { identidade } = await lojaAutorizada(request, env, storeId, buscarJwks);
  const { clientId, redirectUri, clientSecret, segredoState } = configShopify(env);
  const params = new URL(request.url).searchParams;
  if (!params.has('hmac') || !await verificarHmacShopify(params, clientSecret)) {
    throw new ErroHttp(403, 'Pedido de instalação Shopify não verificado.');
  }
  if (!pedidoDeInstalacaoFresco(params.get('timestamp'), agora)) {
    throw new ErroHttp(403, 'Pedido de instalação Shopify expirado ou sem data válida.');
  }
  const bruta = params.get('shop');
  const shop = canonicalizarShop(bruta);
  if (!shop || shop !== bruta) throw new ErroHttp(400, 'Shop Shopify inválida.');

  const emitido = await iniciarState(env.APP_DB, {
    shop, storeId, userId: identidade.id, segredo: segredoState, agora, maxVivos: MAX_STATES_VIVOS,
    auditoria: (guarda) => registoStatement(env.APP_DB, {
      storeId, ator: identidade.id, acao: 'shopify.instalacao_iniciada', alvo: shop, agora, ...guarda,
    }),
  });
  return new Response(null, {
    status: 302,
    headers: {
      Location: urlDeAutorizacao({ shop, clientId, redirectUri, state: emitido.state }),
      'Set-Cookie': emitido.cookie.setCookie,
      'Cache-Control': 'no-store',
      'Referrer-Policy': 'no-referrer',
    },
  });
}

// A tabela de rotas do plano da app: a ÚNICA fonte do despacho em `fetch`. Cada
// caminho diz que métodos aceita e o que corre; `:id` é o segmento do store_id.
// `ROTAS_APP` (abaixo) expõe daqui o método e o padrão, para os testes
// enumerarem as rotas a partir do código em vez de uma lista escrita à mão.
// Uma rota nova entra aqui e em mais lado nenhum.
const CAMINHOS_APP = [
  {
    padrao: '/api/claim',
    metodos: { POST: ({ request, env, buscarJwks }) => postClaim(request, env, buscarJwks) },
  },
  {
    padrao: '/api/lojas',
    metodos: { GET: ({ request, env, buscarJwks }) => getLojas(request, env, buscarJwks) },
  },
  {
    padrao: '/api/lojas/:id/wizard/loja',
    metodos: {
      GET: ({ request, env, storeId, agora, buscarJwks }) =>
        getWizardLoja(request, env, storeId, agora, buscarJwks),
      POST: ({ request, env, storeId, agora, buscarJwks }) =>
        postWizardLoja(request, env, storeId, agora, buscarJwks),
    },
  },
  {
    padrao: '/api/lojas/:id/comandos',
    metodos: {
      GET: ({ request, env, storeId, agora, buscarJwks }) =>
        getComandos(request, env, storeId, agora, buscarJwks),
      POST: ({ request, env, storeId, agora, buscarJwks }) =>
        postComandos(request, env, storeId, agora, buscarJwks),
    },
  },
  {
    padrao: '/api/lojas/:id/integracoes',
    metodos: {
      GET: ({ request, env, storeId, buscarJwks }) =>
        getIntegracoes(request, env, storeId, buscarJwks),
    },
  },
  {
    padrao: '/api/lojas/:id/shopify/instalar',
    metodos: {
      GET: ({ request, env, storeId, agora, buscarJwks }) =>
        getShopifyInstalar(request, env, storeId, agora, buscarJwks),
    },
  },
  {
    padrao: '/api/shopify/callback',
    metodos: {
      GET: ({ request, env, agora, buscarJwks, buscarShopify }) =>
        getShopifyCallback(request, env, agora, buscarJwks, buscarShopify),
    },
  },
].map((caminho) => ({
  ...caminho,
  loja: caminho.padrao.includes(':id'),
  // Os padrões só têm letras, '/' e `:id`: `:id` vira um segmento não vazio.
  regex: new RegExp(`^${caminho.padrao.replace(':id', '([^/]+)')}$`),
}));

// As rotas da app, uma entrada por método e padrão — o que o despacho serve.
export const ROTAS_APP = Object.freeze(CAMINHOS_APP.flatMap(({ padrao, metodos }) =>
  Object.keys(metodos).map((metodo) => Object.freeze({ metodo, padrao }))));

// O hostname do plano de agente (§3.7). Var pública — não é segredo — com a
// omissão a apontar para produção; os testes sobrepõem-na no env.
function hostnameAgente(env) {
  return env.AGENTE_HOSTNAME ?? 'agente.mailreplyassistant.com';
}

// `buscarShopify` é a costura de rede da Shopify (a troca do code no callback, a
// verificação do app/uninstalled nos webhooks e o refresh do token em
// GET /v1/credenciais): em produção é o fetch; nos testes é um falso que regista
// o que lhe pedem.
export function criarWorker({ buscarJwks, relogio, buscarShopify } = {}) {
  const buscarJwksLocal = buscarJwks ?? null;
  const relogioLocal = relogio ?? (() => new Date());
  const buscarShopifyLocal = buscarShopify ?? ((url, init) => fetch(url, init));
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
          // `relogioLocal` (a função) e não só `agora`: o refresh relê a hora depois da rede.
          return await responderPlanoAgente(request, env, agora, buscarShopifyLocal, relogioLocal);
        }
        for (const caminho of CAMINHOS_APP) {
          const encontrado = caminho.regex.exec(pathname);
          if (!encontrado) continue;
          const tratar = Object.hasOwn(caminho.metodos, metodo) ? caminho.metodos[metodo] : null;
          if (!caminho.loja) {
            // Fora das lojas, um método que não existe é um caminho que não existe.
            if (!tratar) break;
            return await tratar({
              request, env, agora, buscarJwks: buscarJwksLocal, buscarShopify: buscarShopifyLocal,
            });
          }
          const storeId = decodificarId(encontrado[1]);
          if (!tratar) return erro(405, 'Método não permitido.');
          return await tratar({
            request, env, storeId, agora, buscarJwks: buscarJwksLocal, buscarShopify: buscarShopifyLocal,
          });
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
