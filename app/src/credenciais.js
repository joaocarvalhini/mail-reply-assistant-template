// A entrega da credencial Shopify ao runtime (GET /v1/credenciais;
// BETA-ARCHITECTURE.md §3.13 «Entrega ao runtime» e §7.3; MRA-06). Só o lado do
// Worker e só o Shopify: a chave `microsoft` do contrato é omitida, porque o
// control plane ainda não guarda nenhuma credencial Microsoft.
//
// O runtime recebe, em curta duração e só em memória do host, o access token
// da loja do AGENT_TOKEN e a sua expiração — `{ "shopify": { "access_token",
// "expires_at" } }`, ou `{}` quando não há nada a entregar. O host nunca vê um
// refresh token nem o client secret: o refresh é feito aqui.
//
// Ordem, fail-closed — cada passo só corre se o anterior passou, e o ciclo todo
// (passos 2 a 6) repete até MAX_TENTATIVAS vezes quando uma guarda perde:
//
//   1. CREDENTIALS_KEKS válido, antes de qualquer leitura (500 genérico);
//   2. a integração shopify da loja: sem linha, `estado` diferente de `ligado`
//      (`desligado`, `reconnect_required`) ou sem shop → `{}`, sem rede e sem
//      audit. Uma resposta `{}` não distingue estes casos: não revela estado;
//   3. a credencial cifrada (id + credential_revision lidos num só SELECT); sem
//      linha → `{}`. Ilegível ou de outra loja (o aad é o store_id) → 500;
//   4. validação fechada do JSON guardado: access_token, scope exatamente
//      `read_orders`, a MESMA shop da integração (canónica) e, se tem
//      `expires_at`, uma data ISO válida e um refresh_token. Desvio → 500;
//   5. a decisão, com o relógio lido NESSE momento (relogio(), não a hora do
//      início do pedido): sem `expires_at` (token não expirável) ou com
//      `expires_at` para lá de agora + MARGEM_REFRESH_MS → entrega, sem rede.
//      Senão, refresh. Um token que este pedido acabou de renovar (ou esperou)
//      só se entrega com `expires_at` para lá de agora + MARGEM_USO_MINIMA_MS: um
//      token que já nasceu quase expirado fica guardado (o refresh antigo já
//      rodou) mas não é entregue, 503;
//   6. a entrega: o audit `shopify.credencial_entregue` é gravado ANTES de se
//      responder, com a guarda da revisão lida; se o audit não se escreve (falha
//      ou guarda perdida) a credencial não é entregue.
//
// A loja é SEMPRE a do AGENT_TOKEN (storeId). Nunca vem do pedido.
//
// O refresh e a regra de concorrência. O refresh token ROTA: a Shopify invalida
// o antigo ao emitir o novo, por isso um segundo uso do mesmo refresh token
// pode falhar. A regra é «no máximo UM refresh efetivo por revisão da
// credencial», sem migration, com um lease em integrations.metadata:
//
//   · o lease é `metadata.refresh_em_curso = { credencial, revisao, dono, ate }`
//     e toma-se com UM só UPDATE condicional (tomarLease): só escreve se a
//     integração continua ligada à mesma shop, a credencial continua a ser a
//     lida (id + revisão) e NÃO existe um lease vivo para essa mesma
//     credencial e revisão. changes = 1 é o vencedor; é a própria escrita que
//     decide, não uma leitura prévia. O COALESCE é obrigatório: sem lease o
//     json_extract dá NULL e, sem ele, NOT NULL nunca seria verdadeiro;
//   · o `dono` é um valor aleatório gerado por pedido (crypto.randomUUID), vive
//     numa variável local e só na coluna metadata: nunca vai para audit, erros,
//     respostas nem logs. Identifica QUEM tomou o lease: depois de `ate`, outro
//     pedido pode tomá-lo, e só o dono vivo pode escrever (ver abaixo);
//   · quem perde espera (INTERVALO_RELEITURA_MS, até ESPERA_MAX_MS) que a
//     credencial, a integração ou a shop mudem — a revisão avança — e volta ao
//     passo 3: entrega a revisão nova, sem segunda chamada de rede e sem erro.
//     Se a espera acaba antes, 503 sem escritas;
//   · o lease acaba sozinho ao fim de LEASE_REFRESH_MS: um Worker que morreu a
//     meio não bloqueia a loja para sempre. É coordenação, não efeito de
//     domínio: um 503 deixa o lease até expirar, com a credencial, o estado e o
//     audit intactos.
//
// Sem sobreposição. O vencedor só chama a Shopify se, pelo relógio lido depois
// de ganhar o lease, faltar MAIS do que MARGEM_CHAMADA_MS até `ate`; senão
// desiste sem rede (503 `lease_curto`). MARGEM_CHAMADA_MS = TIMEOUT_TROCA_MS
// (a chamada, corpo incluído, é abortada ao fim dele) + FOLGA_BATCH_MS (o
// batch). Logo a chamada acaba e o batch corre antes de `ate`, e como
// LEASE_REFRESH_MS > MARGEM_CHAMADA_MS um segundo vencedor — que só toma o lease
// depois de `ate` — nunca coexiste com uma chamada à Shopify em curso do
// primeiro. A garantia assume relógios de Worker razoavelmente sincronizados.
//
// O vencedor faz UMA chamada (renovarToken) e depois UM `db.batch` atómico:
// audit, credencial nova e, POR ÚLTIMO, a remoção do lease. O audit e a
// credencial têm a MESMA guarda (integração ligada com a shop, credencial = a
// lida por id + revisão E o lease continua a ser o deste pedido — dono igual e
// `ate` > relogio() lido depois da rede). A remoção do lease vem depois, porque
// retirá-lo faz a guarda das outras falhar, e só corre se o audit desta
// renovação existir (EXISTS pelo id): sem isso deixava de ser tudo-ou-nada. A
// nova credencial substitui a antiga cifrada (credential_revision + 1, mesmo
// id). Quem perdeu o lease não escreve nada. Uma desinstalação, reinstalação
// (upsert ou DELETE + INSERT) ou revogação concorrente também faz a guarda
// falhar: o batch não escreve nada, nunca pisa a reinstalação nem ressuscita
// uma credencial revogada; o ciclo volta ao passo 3 e entrega o que lá estiver.
//
// Falhas do refresh:
//   · a Shopify recusa o refresh token (401, ou 400 invalid_grant): a ligação
//     está perdida para efeitos práticos. Resposta `{}` (200) e, num só batch
//     guardado (com a mesma guarda do vencedor), o audit
//     `shopify.credencial_indisponivel` (motivo `refresh_recusado`, id derivado
//     da credencial e da revisão) e a integração em ESTADO_RECONNECT. A
//     credencial NÃO se apaga e a integração NÃO se desliga; reconectar é ação
//     do lojista. Se a guarda perdeu (a credencial já avançou de revisão, ou o
//     lease já não é o deste pedido) uma corrida perdida não é uma ligação
//     perdida: espera, relê e entrega o que lá estiver, ou 503. É idempotente
//     porque só uma integração `ligado` chega à rede: da passagem seguinte em
//     diante o passo 2 responde `{}` sem rede e sem audit novo;
//   · rede, timeout, 5xx, redirect, outro 4xx, resposta inválida (scope extra
//     ou em falta, chaves desconhecidas, sem expiração, tamanho): 503 de
//     mensagem fixa, sem efeitos. O runtime salta a passagem e tenta depois.
//   Um token expirado nunca é devolvido.
//
// Este módulo não tem console.*: o access token, o refresh token, o client
// secret e a KEK vivem em variáveis locais e nunca vão para logs, audit,
// erros nem metadata. Os erros da rede são recriados, nunca reutilizados.

import { registoStatement } from './audit.js';
import { credencialStatement, keksDeSegredo, lerCredencialVersionada } from './cifra.js';
import { ErroHttp } from './http.js';
import { SCOPE_SHOPIFY, canonicalizarShop, configShopify } from './shopify-oauth.js';
import { ESTADO_LIGADO } from './shopify-callback.js';
import { TIMEOUT_TROCA_MS, renovarToken } from './shopify-token.js';
import { violouIdDeEntrega } from './shopify-webhooks.js';

// Um token cuja expiração está dentro desta margem é renovado antes de ser
// entregue: o runtime guarda-o em memória durante a passagem e não o renova.
export const MARGEM_REFRESH_MS = 5 * 60 * 1000;
// A vida mínima que um token recém-renovado tem de ter para ser entregue: o
// runtime precisa de tempo para o usar. Abaixo disto guarda-se, não se entrega.
export const MARGEM_USO_MINIMA_MS = 60 * 1000;
// A validade do lease do refresh. Tem de ser MAIOR do que MARGEM_CHAMADA_MS: o
// vencedor só chama a Shopify se faltar mais do que ela até ao fim do lease.
export const LEASE_REFRESH_MS = 30 * 1000;
// O que cabe a um batch depois da chamada, e a margem que o lease tem de ter
// ainda por correr antes de se ir à rede: a chamada (TIMEOUT_TROCA_MS) mais o batch.
export const FOLGA_BATCH_MS = 5 * 1000;
export const MARGEM_CHAMADA_MS = TIMEOUT_TROCA_MS + FOLGA_BATCH_MS;
// Quanto tempo quem perde o lease espera pela revisão nova, e de quanto em quanto.
export const ESPERA_MAX_MS = 8 * 1000;
export const INTERVALO_RELEITURA_MS = 250;
// Voltas do ciclo de leitura/decisão/entrega quando uma guarda perde.
export const MAX_TENTATIVAS = 3;
// A integração cuja ligação à Shopify se perdeu (refresh token recusado): o
// único nome que a BETA-ARCHITECTURE §7.3 documenta para «reconectar».
export const ESTADO_RECONNECT = 'reconnect_required';
export const MENSAGEM_INDISPONIVEL = 'Credenciais temporariamente indisponíveis.';

const PREFIXO_ATOR = 'agente:';
const PREFIXO_ID_INDISPONIVEL = 'shopify-credencial-indisponivel:';

const esperarPadrao = (ms) => new Promise((resolver) => { setTimeout(resolver, ms); });
const textoNaoVazio = (v) => typeof v === 'string' && v.length > 0;
const eObjeto = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

// Falha nossa, não do pedido: Error genérico (500 sem detalhe, a mensagem nunca
// chega à resposta).
const ilegivel = () => new Error('Credencial Shopify ilegível.');

// Falha transitória: 503 de mensagem fixa, CRIADO DE NOVO. Só o motivo (um
// código fixo) viaja em erro.motivo.
function indisponivel(motivo) {
  const falha = new ErroHttp(503, MENSAGEM_INDISPONIVEL);
  falha.motivo = motivo;
  return falha;
}

// ── a base de dados ──────────────────────────────────────────────────────

// A integração shopify da loja está ligada a esta shop. Argumentos: (storeId, shop).
const INTEGRACAO_LIGADA = `store_id = ? AND provider = 'shopify' AND estado = 'ligado'
  AND json_extract(metadata, '$.shop') = ?`;

// A credencial lida é ainda a guardada: o mesmo `id` (um DELETE + INSERT dá
// outro) e o mesmo `credential_revision` (um upsert sobe-o). Argumentos:
// (storeId, id, revisao).
const CREDENCIAL_LIDA = `EXISTS (SELECT 1 FROM store_credentials
  WHERE store_id = ? AND provider = 'shopify' AND id = ? AND credential_revision = ?)`;

// A guarda de tudo o que decide ou escreve a partir de uma revisão lida:
// integração ligada à shop E credencial = a lida.
const guardaDaRevisao = (storeId, shop, lida) => ({
  guarda: `EXISTS (SELECT 1 FROM integrations WHERE ${INTEGRACAO_LIGADA}) AND ${CREDENCIAL_LIDA}`,
  guardaArgs: [storeId, shop, storeId, lida.id, lida.revisao],
});

// O lease é ainda o DESTE pedido e está vivo: o `dono` é o que ele gerou e `ate`
// (uma ISO) ainda não passou. Como coluna de `integrations`, para um UPDATE
// sobre essa linha. Argumentos: (dono, agoraIso).
const DONO_VIVO = `json_extract(metadata, '$.refresh_em_curso.dono') = ?
  AND json_extract(metadata, '$.refresh_em_curso.ate') > ?`;

// A guarda das escritas finais do vencedor do lease: a da revisão lida E o
// lease continua a ser o seu. Quem o perdeu (expirou e outro o tomou) não
// escreve nada. `agoraIso`: o relógio lido depois da rede.
const guardaDoVencedor = (storeId, shop, lida, dono, agoraIso) => {
  const { guarda, guardaArgs } = guardaDaRevisao(storeId, shop, lida);
  return {
    guarda: `${guarda} AND EXISTS (SELECT 1 FROM integrations WHERE ${INTEGRACAO_LIGADA}
      AND ${DONO_VIVO})`,
    guardaArgs: [...guardaArgs, storeId, shop, dono, agoraIso],
  };
};

async function lerIntegracao(db, storeId) {
  return db.prepare(
    `SELECT estado, json_extract(metadata, '$.shop') AS shop
     FROM integrations WHERE store_id = ? AND provider = 'shopify'`,
  ).bind(storeId).first();
}

// A identidade da versão guardada, sem decifrar nada: integração e credencial
// num só SELECT. Serve a quem espera pela revisão nova.
async function lerVersao(db, storeId) {
  return db.prepare(
    `SELECT i.estado AS estado, json_extract(i.metadata, '$.shop') AS shop,
            c.id AS credencial, c.credential_revision AS revisao
     FROM integrations i
     LEFT JOIN store_credentials c ON c.store_id = i.store_id AND c.provider = 'shopify'
     WHERE i.store_id = ? AND i.provider = 'shopify'`,
  ).bind(storeId).first();
}

// ── a credencial guardada ────────────────────────────────────────────────

// Validação fechada do JSON decifrado. `shop` é a da integração. Devolve só o
// que a decisão e a entrega precisam; qualquer desvio é 500 sem valores.
function lerGuardada(valor, shop) {
  let guardada;
  try {
    guardada = JSON.parse(valor);
  } catch {
    throw ilegivel();
  }
  if (!eObjeto(guardada) || !textoNaoVazio(guardada.access_token)
      || guardada.scope !== SCOPE_SHOPIFY
      || canonicalizarShop(shop) !== shop || guardada.shop !== shop) {
    throw ilegivel();
  }
  let expiraEm = null;
  if (guardada.expires_at !== undefined) {
    expiraEm = typeof guardada.expires_at === 'string' ? Date.parse(guardada.expires_at) : NaN;
    // A data tem de ser a ISO canónica que o callback e o refresh gravam, e um
    // token expirável sem refresh token não se pode renovar.
    if (!Number.isFinite(expiraEm) || new Date(expiraEm).toISOString() !== guardada.expires_at
        || !textoNaoVazio(guardada.refresh_token)) {
      throw ilegivel();
    }
  }
  return {
    accessToken: guardada.access_token,
    expiresAt: guardada.expires_at ?? null,
    expiraEm,
    refreshToken: guardada.refresh_token,
  };
}

// ── a entrega ────────────────────────────────────────────────────────────

// O audit da entrega, gravado ANTES da resposta e guardado pela revisão lida:
// uma revisão entretanto revogada, reinstalada ou desligada não é entregue
// (changes = 0). Só nomes, nunca valores: a chave é `credenciais` (a redação do
// audit apagaria uma chave com «token» ou «credential»). Se a escrita lança, o
// erro sobe (500) e nada é entregue.
async function registarEntrega(db, { storeId, tokenId, shop, lida, agora }) {
  const resultado = await registoStatement(db, {
    storeId, ator: `${PREFIXO_ATOR}${tokenId}`, acao: 'shopify.credencial_entregue', alvo: shop,
    depois: { credenciais: ['shopify'], revisao: lida.revisao }, agora,
    ...guardaDaRevisao(storeId, shop, lida),
  }).run();
  return resultado.meta.changes === 1;
}

// ── o refresh ────────────────────────────────────────────────────────────

// O lease, num só UPDATE condicional. changes = 1 → este pedido é o vencedor.
async function tomarLease(db, { storeId, shop, lida, agora }) {
  const ate = new Date(agora.getTime() + LEASE_REFRESH_MS).toISOString();
  const resultado = await db.prepare(
    `UPDATE integrations
     SET metadata = json_set(metadata, '$.refresh_em_curso',
       json_object('credencial', ?, 'revisao', CAST(? AS INTEGER), 'ate', ?))
     WHERE ${INTEGRACAO_LIGADA}
       AND NOT COALESCE(
         json_extract(metadata, '$.refresh_em_curso.credencial') = ?
         AND json_extract(metadata, '$.refresh_em_curso.revisao') = ?
         AND json_extract(metadata, '$.refresh_em_curso.ate') > ?, 0)
       AND ${CREDENCIAL_LIDA}`,
  ).bind(
    lida.id, lida.revisao, ate,
    storeId, shop,
    lida.id, lida.revisao, agora.toISOString(),
    storeId, lida.id, lida.revisao,
  ).run();
  return resultado.meta.changes === 1;
}

// Quem perde o lease espera que a versão guardada mude (credencial ou
// integração) e devolve; o chamador volta a ler. A espera é medida pela soma
// dos intervalos, não pelo relógio: determinística com `esperar` injetado.
async function aguardarVersaoNova(db, { storeId, shop, lida, esperar }) {
  for (let esperado = 0; ; esperado += INTERVALO_RELEITURA_MS) {
    const atual = await lerVersao(db, storeId);
    if (!atual || atual.estado !== ESTADO_LIGADO || atual.shop !== shop
        || atual.credencial !== lida.id || atual.revisao !== lida.revisao) {
      return;
    }
    if (esperado >= ESPERA_MAX_MS) throw indisponivel('refresh_em_curso');
    await esperar(INTERVALO_RELEITURA_MS);
  }
}

// O refresh token foi recusado: audit + integração em ESTADO_RECONNECT, num só
// batch com a guarda da revisão lida. A credencial não se toca. O id do audit
// é derivado da credencial e da revisão: um segundo registo da mesma revisão
// viola a PK e o batch faz rollback. Devolve true se foi gravado agora.
async function marcarLigacaoPerdida(db, { storeId, tokenId, shop, lida, agora }) {
  const { guarda, guardaArgs } = guardaDaRevisao(storeId, shop, lida);
  let resultados;
  try {
    resultados = await db.batch([
      registoStatement(db, {
        id: `${PREFIXO_ID_INDISPONIVEL}${lida.id}:${lida.revisao}`,
        storeId, ator: `${PREFIXO_ATOR}${tokenId}`, acao: 'shopify.credencial_indisponivel',
        alvo: shop, depois: { motivo: 'refresh_recusado' }, agora, guarda, guardaArgs,
      }),
      db.prepare(
        `UPDATE integrations
         SET estado = ?, metadata = json_remove(metadata, '$.refresh_em_curso'), atualizado_em = ?
         WHERE ${INTEGRACAO_LIGADA} AND ${CREDENCIAL_LIDA}`,
      ).bind(ESTADO_RECONNECT, agora.toISOString(), storeId, shop, storeId, lida.id, lida.revisao),
    ]);
  } catch (falha) {
    if (violouIdDeEntrega(falha)) return false; // já registado: nada mais a fazer
    throw falha;
  }
  return resultados[0].meta.changes === 1;
}

// A credencial renovada substitui a antiga num só batch. As três statements
// têm a MESMA guarda (a da revisão lida), avaliada antes de a credencial
// mudar: por isso a credencial é a ÚLTIMA. Com a guarda falsa (desinstalação,
// reinstalação, revogação) nenhuma escreve.
async function gravarRenovada(db, keystore, { storeId, tokenId, shop, lida, novo, agora }) {
  const { guarda, guardaArgs } = guardaDaRevisao(storeId, shop, lida);
  await db.batch([
    registoStatement(db, {
      storeId, ator: `${PREFIXO_ATOR}${tokenId}`, acao: 'shopify.credencial_renovada', alvo: shop,
      depois: { revisao: lida.revisao + 1 }, agora, guarda, guardaArgs,
    }),
    db.prepare(
      `UPDATE integrations SET metadata = json_remove(metadata, '$.refresh_em_curso')
       WHERE ${INTEGRACAO_LIGADA} AND ${CREDENCIAL_LIDA}`,
    ).bind(storeId, shop, storeId, lida.id, lida.revisao),
    await credencialStatement(db, keystore, {
      storeId, provider: 'shopify', valor: JSON.stringify({ ...novo, shop }), agora,
      guarda, guardaArgs,
    }),
  ]);
}

// Um ciclo de refresh. Devolve `{}` quando a ligação se perdeu (a resposta do
// pedido) ou `null` para o chamador voltar a ler e decidir. Lança 503 sem
// escritas em qualquer falha transitória.
async function renovar(env, db, keystore, contexto) {
  const { storeId, shop, lida, guardada, agora, buscar, esperar } = contexto;
  const { clientId, clientSecret } = configShopify(env);

  if (!await tomarLease(db, { storeId, shop, lida, agora })) {
    await aguardarVersaoNova(db, { storeId, shop, lida, esperar });
    return null;
  }

  let novo;
  try {
    novo = await renovarToken({
      shop, clientId, clientSecret, refreshToken: guardada.refreshToken, buscar, agora,
    });
  } catch (falha) {
    if (falha?.motivo === 'refresh_recusado') {
      // Gravado → a resposta é `{}`. Não gravado (guarda perdida ou já
      // registado) → o chamador relê e vê o que mudou.
      return await marcarLigacaoPerdida(db, { ...contexto, shop }) ? {} : null;
    }
    if (falha instanceof ErroHttp && falha.estado === 502) throw indisponivel(falha.motivo);
    throw falha; // TypeError e o resto: falha nossa, 500
  }
  await gravarRenovada(db, keystore, { ...contexto, novo });
  return null;
}

// ── a entrega ao runtime ─────────────────────────────────────────────────

// `env`: o env do Worker. `storeId` e `tokenId` vêm do AGENT_TOKEN
// autenticado; `agora`: o relógio injetado (um Date); `buscar`: o fetch
// injetado do refresh; `esperar`: a espera injetável de quem perde o lease.
// Devolve `{}` ou `{ shopify: { access_token, expires_at } }` (expires_at é
// null num token não expirável).
export async function entregarCredenciais(env, {
  storeId, tokenId, agora, buscar, esperar = esperarPadrao,
}) {
  const db = env.APP_DB;
  // 1. A KEK, antes de qualquer leitura. Em falta ou inválida é falha nossa.
  let keystore;
  try {
    keystore = keksDeSegredo(env.CREDENTIALS_KEKS);
  } catch {
    throw new Error('Configuração por completar.');
  }

  // Este pedido já tentou (ou esperou por) um refresh: nunca faz um segundo.
  let jaRenovou = false;
  for (let tentativa = 0; tentativa < MAX_TENTATIVAS; tentativa += 1) {
    // 2. A integração.
    const integracao = await lerIntegracao(db, storeId);
    if (!integracao || integracao.estado !== ESTADO_LIGADO || !textoNaoVazio(integracao.shop)) {
      return {};
    }
    const { shop } = integracao;

    // 3 e 4. A credencial, decifrada só em memória, e a validação fechada.
    const lida = await lerCredencialVersionada(db, keystore, storeId, 'shopify');
    if (!lida) return {};
    const guardada = lerGuardada(lida.valor, shop);

    // 5. A decisão. Nunca se entrega um token com expires_at <= agora; um
    // token que este pedido já renovou (ou esperou) entrega-se se ainda vale.
    const agoraMs = agora.getTime();
    const vale = guardada.expiraEm === null
      || guardada.expiraEm > agoraMs + MARGEM_REFRESH_MS
      || (jaRenovou && guardada.expiraEm > agoraMs);
    if (vale) {
      // 6. O audit primeiro; só depois se devolve o token.
      if (await registarEntrega(db, { storeId, tokenId, shop, lida, agora })) {
        return { shopify: { access_token: guardada.accessToken, expires_at: guardada.expiresAt } };
      }
      continue; // a revisão lida já não é a guardada: ler outra vez
    }
    if (jaRenovou) throw indisponivel('token_expirado');
    jaRenovou = true;
    const resposta = await renovar(env, db, keystore, {
      storeId, tokenId, shop, lida, guardada, agora, buscar, esperar,
    });
    if (resposta) return resposta;
  }
  throw indisponivel('tentativas_esgotadas');
}
