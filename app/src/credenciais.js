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
//   5. a decisão, com o relógio lido de novo em cada volta (relogio(), nunca a
//      hora do início do pedido): sem `expires_at` (token não expirável) ou com
//      `expires_at` para lá de agora + MARGEM_REFRESH_MS → entrega, sem rede.
//      Senão, refresh. Um token que ESTE pedido acabou de renovar (ou esperou)
//      só se entrega com `expires_at` para lá de agora + MARGEM_USO_MS: um token
//      que nasce quase expirado fica gravado (o refresh token já rodou) mas não
//      é entregue (503);
//   6. a entrega: o audit `shopify.credencial_entregue` é gravado ANTES de se
//      responder, com a guarda da revisão lida; se o audit não se escreve (falha
//      ou guarda perdida) a credencial não é entregue.
//
// A loja é SEMPRE a do AGENT_TOKEN (storeId). Nunca vem do pedido.
//
// O relógio. `relogio` é uma função que devolve um Date (em produção
// () => new Date(), nos testes controlável). É lido: ao decidir a entrega (cada
// volta), ao tomar o lease, antes da rede (a margem do lease), DEPOIS da rede
// (para ancorar o `expires_at` do token novo, em renovarToken) e antes das
// escritas finais (as guardas «lease vivo» e os timestamps). Nada aqui mede o
// tempo pelo início do pedido: uma resposta lenta nunca é entregue com a hora
// antiga.
//
// O refresh e a regra de concorrência. O refresh token ROTA: a Shopify invalida
// o antigo ao emitir o novo, por isso um segundo uso do mesmo refresh token
// pode falhar. A regra é «no máximo UM refresh efetivo por revisão da
// credencial», sem migration, com um lease em integrations.metadata:
//
//   · o lease é `metadata.refresh_em_curso = { credencial, revisao, ate, dono }`
//     e toma-se com UM só UPDATE condicional (tomarLease): só escreve se a
//     integração continua ligada à mesma shop, a credencial continua a ser a
//     lida (id + revisão) e NÃO existe um lease vivo para essa mesma
//     credencial e revisão. changes = 1 é o vencedor; é a própria escrita que
//     decide, não uma leitura prévia. O COALESCE é obrigatório: sem lease o
//     json_extract dá NULL e, sem ele, NOT NULL nunca seria verdadeiro. O
//     `dono` é um valor aleatório (crypto.randomUUID) gerado por tomada: nunca
//     sai do módulo — nem na resposta, nem no audit, nem em erros;
//   · quem perde espera (INTERVALO_RELEITURA_MS, até ESPERA_MAX_MS) que a
//     credencial, a integração ou a shop mudem — a revisão avança — e volta ao
//     passo 3: entrega a revisão nova, sem segunda chamada de rede e sem erro.
//     Se a espera acaba antes, 503 sem escritas;
//   · o lease acaba sozinho ao fim de LEASE_REFRESH_MS: um Worker que morreu a
//     meio não bloqueia a loja para sempre. É coordenação, não efeito de
//     domínio: um 503 deixa o lease até expirar, com a credencial, o estado e o
//     audit intactos.
//
// Um lease que expira pode ser tomado por outro pedido. Por isso o lease tem
// DONO e há duas defesas, ambas necessárias:
//
//   · a margem antes da rede. O vencedor só chama a Shopify se, pelo relógio
//     REAL, ainda faltar mais de TIMEOUT_TROCA_MS + MARGEM_BATCH_MS até ao `ate`
//     do seu lease (senão 503 sem rede e sem efeitos). A chamada acaba, por
//     AbortSignal.timeout, no máximo TIMEOUT_TROCA_MS depois de enviada, e o
//     batch cabe na MARGEM_BATCH_MS que sobra; um segundo vencedor só nasce
//     depois do `ate`. Como LEASE_REFRESH_MS > TIMEOUT_TROCA_MS +
//     MARGEM_BATCH_MS, dois vencedores nunca têm uma chamada à Shopify em curso
//     ao mesmo tempo, e o refresh token rotativo é usado no máximo uma vez por
//     revisão. Pressupostos: a diferença de relógio entre instâncias do Worker
//     é menor do que MARGEM_BATCH_MS e a paragem entre a verificação e o envio
//     é curta;
//   · a posse nas escritas finais. TODAS as escritas do vencedor (audit da
//     renovação, credencial nova, remoção do lease e a marcação
//     refresh_recusado) exigem na guarda SQL que o lease continua a ser o SEU
//     (dono igual) e vivo (`ate` > relogio()). Quem perdeu o lease a meio não
//     escreve nada: nunca grava por cima de uma revisão de outro pedido.
//     Custo conhecido: se a pausa entre a resposta da Shopify e o batch passar
//     a MARGEM_BATCH_MS, o lease expira, nada se grava e o refresh token que já
//     rodou perde-se (a passagem seguinte pode acabar em ESTADO_RECONNECT).
//
// O vencedor faz UMA chamada (renovarToken) e depois UM `db.batch` atómico —
// audit, a credencial nova e, por último, a remoção do lease. O audit e a
// credencial têm a guarda do vencedor (integração ligada com a shop E lease do
// pedido E credencial = a lida, por id + revisão); a remoção do lease só
// acontece se a credencial nova foi escrita (guarda: a revisão lida + 1). A
// nova credencial substitui a antiga cifrada (credential_revision + 1, mesmo
// id). Uma desinstalação, reinstalação (upsert ou DELETE + INSERT) ou
// revogação concorrente faz a guarda falhar: o batch não escreve nada, nunca
// pisa a reinstalação nem ressuscita uma credencial revogada; o ciclo volta ao
// passo 3 e entrega o que lá estiver.
//
// Falhas do refresh:
//   · a Shopify recusa o refresh token (401, ou 400 invalid_grant): a ligação
//     está perdida para efeitos práticos. Resposta `{}` (200) e, num só batch
//     guardado, o audit `shopify.credencial_indisponivel` (motivo
//     `refresh_recusado`, id derivado da credencial e da revisão) e a
//     integração em ESTADO_RECONNECT. A credencial NÃO se apaga e a integração
//     NÃO se desliga; reconectar é ação do lojista. É idempotente porque só
//     uma integração `ligado` chega à rede: da passagem seguinte em diante o
//     passo 2 responde `{}` sem rede e sem audit novo. Uma corrida perdida NÃO
//     é uma ligação perdida: se ao reler a credencial já avançou de revisão ou
//     o lease já não é o deste pedido, nada se marca (a guarda da marcação
//     exige o lease do pedido e a revisão lida) e o pedido relê e entrega o
//     que lá estiver;
//   · rede, timeout, 5xx, redirect, outro 4xx, resposta inválida (scope extra
//     ou em falta, chaves desconhecidas, sem expiração, tamanho): 503 de
//     mensagem fixa, sem efeitos. O runtime salta a passagem e tenta depois.
//   · um token renovado que nasce com menos de MARGEM_USO_MS de validade (a
//     resposta chegou tarde, ou o expires_in é curto): fica gravado, porque o
//     refresh token já rodou e não gravar perdê-lo-ia, mas não se entrega: 503.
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
// A validade do lease do refresh. Invariante (testada): LEASE_REFRESH_MS >
// TIMEOUT_TROCA_MS + MARGEM_BATCH_MS. O vencedor só chama a Shopify se ainda
// faltar mais do que essa soma até ao fim do lease; a chamada acaba, por abort,
// no máximo TIMEOUT_TROCA_MS depois; um segundo vencedor só toma o lease depois
// do fim dele. Logo as duas chamadas nunca coexistem.
export const LEASE_REFRESH_MS = 30 * 1000;
// A folga que o batch final tem depois da chamada, dentro do lease.
export const MARGEM_BATCH_MS = 5 * 1000;
// A validade mínima de um token acabado de renovar (ou esperado) para ser
// entregue. Acima do timeout da troca (5 s), que é o máximo que o expires_at
// ancorado depois da rede pode sobrestimar.
export const MARGEM_USO_MS = 60 * 1000;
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

// O lease é o DESTE pedido (dono igual) e ainda vivo (`ate` no futuro). As
// datas são ISO canónicas: a comparação de texto é a cronológica. Argumentos:
// (dono, agoraIso).
const LEASE_DO_PEDIDO = `json_extract(metadata, '$.refresh_em_curso.dono') = ?
  AND json_extract(metadata, '$.refresh_em_curso.ate') > ?`;

// A guarda de TODAS as escritas finais do vencedor do refresh: integração
// ligada à shop E lease do pedido (dono + vivo, pelo relógio `agora`) E
// credencial = a lida. Quem perdeu o lease não escreve nada.
const guardaDoVencedor = (storeId, shop, lida, lease, agora) => ({
  guarda: `EXISTS (SELECT 1 FROM integrations WHERE ${INTEGRACAO_LIGADA} AND ${LEASE_DO_PEDIDO})
    AND ${CREDENCIAL_LIDA}`,
  guardaArgs: [storeId, shop, lease.dono, agora.toISOString(), storeId, lida.id, lida.revisao],
});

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

// O lease, num só UPDATE condicional. changes = 1 → este pedido é o vencedor e
// recebe { dono, ateMs } (o dono, único por tomada, só serve as guardas das
// escritas finais); senão null.
async function tomarLease(db, { storeId, shop, lida, agora }) {
  const ateMs = agora.getTime() + LEASE_REFRESH_MS;
  const ate = new Date(ateMs).toISOString();
  const dono = crypto.randomUUID();
  const resultado = await db.prepare(
    `UPDATE integrations
     SET metadata = json_set(metadata, '$.refresh_em_curso',
       json_object('credencial', ?, 'revisao', CAST(? AS INTEGER), 'ate', ?, 'dono', ?))
     WHERE ${INTEGRACAO_LIGADA}
       AND NOT COALESCE(
         json_extract(metadata, '$.refresh_em_curso.credencial') = ?
         AND json_extract(metadata, '$.refresh_em_curso.revisao') = ?
         AND json_extract(metadata, '$.refresh_em_curso.ate') > ?, 0)
       AND ${CREDENCIAL_LIDA}`,
  ).bind(
    lida.id, lida.revisao, ate, dono,
    storeId, shop,
    lida.id, lida.revisao, agora.toISOString(),
    storeId, lida.id, lida.revisao,
  ).run();
  return resultado.meta.changes === 1 ? { dono, ateMs } : null;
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
// batch com a guarda do vencedor (lease do pedido, vivo, e revisão lida). A
// credencial não se toca. Uma corrida perdida (o lease já não é deste pedido,
// ou a revisão avançou) não é uma ligação perdida: nada se escreve, devolve
// false e o chamador relê. O id do audit é derivado da credencial e da revisão:
// um segundo registo da mesma revisão viola a PK e o batch faz rollback.
// Devolve true se foi gravado agora.
async function marcarLigacaoPerdida(db, { storeId, tokenId, shop, lida, lease, agora }) {
  const { guarda, guardaArgs } = guardaDoVencedor(storeId, shop, lida, lease, agora);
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
         WHERE ${INTEGRACAO_LIGADA} AND ${LEASE_DO_PEDIDO} AND ${CREDENCIAL_LIDA}`,
      ).bind(
        ESTADO_RECONNECT, agora.toISOString(), storeId, shop, lease.dono, agora.toISOString(),
        storeId, lida.id, lida.revisao,
      ),
    ]);
  } catch (falha) {
    if (violouIdDeEntrega(falha)) return false; // já registado: nada mais a fazer
    throw falha;
  }
  return resultados[0].meta.changes === 1;
}

// A credencial renovada substitui a antiga num só batch. O audit e a credencial
// têm a MESMA guarda (a do vencedor: lease do pedido, vivo, e revisão lida),
// avaliada antes de a credencial mudar: por isso o audit vai antes dela. A
// remoção do lease vai no FIM e só acontece se a credencial nova foi escrita
// (guarda: a revisão lida + 1), ainda com o lease do pedido. Com a guarda falsa
// (desinstalação, reinstalação, revogação, lease perdido ou expirado) nenhuma
// escreve.
async function gravarRenovada(db, keystore, { storeId, tokenId, shop, lida, lease, novo, agora }) {
  const { guarda, guardaArgs } = guardaDoVencedor(storeId, shop, lida, lease, agora);
  await db.batch([
    registoStatement(db, {
      storeId, ator: `${PREFIXO_ATOR}${tokenId}`, acao: 'shopify.credencial_renovada', alvo: shop,
      depois: { revisao: lida.revisao + 1 }, agora, guarda, guardaArgs,
    }),
    await credencialStatement(db, keystore, {
      storeId, provider: 'shopify', valor: JSON.stringify({ ...novo, shop }), agora,
      guarda, guardaArgs,
    }),
    db.prepare(
      `UPDATE integrations SET metadata = json_remove(metadata, '$.refresh_em_curso')
       WHERE ${INTEGRACAO_LIGADA} AND ${LEASE_DO_PEDIDO} AND ${CREDENCIAL_LIDA}`,
    ).bind(
      storeId, shop, lease.dono, agora.toISOString(), storeId, lida.id, lida.revisao + 1,
    ),
  ]);
}

// Um ciclo de refresh. Devolve `{}` quando a ligação se perdeu (a resposta do
// pedido) ou `null` para o chamador voltar a ler e decidir. Lança 503 sem
// escritas em qualquer falha transitória.
async function renovar(env, db, keystore, contexto) {
  const { storeId, shop, lida, guardada, relogio, buscar, esperar } = contexto;
  const { clientId, clientSecret } = configShopify(env);

  const lease = await tomarLease(db, { storeId, shop, lida, agora: relogio() });
  if (!lease) {
    await aguardarVersaoNova(db, { storeId, shop, lida, esperar });
    return null;
  }

  // A margem antes da rede, pelo relógio REAL: com um lease prestes a expirar
  // (o pedido foi atrasado entre tomá-lo e aqui) não se chama a Shopify, porque
  // outro pedido podia ganhá-lo e usar o mesmo refresh token. Sem rede, sem
  // escritas: o lease fica até expirar.
  if (lease.ateMs - relogio().getTime() <= TIMEOUT_TROCA_MS + MARGEM_BATCH_MS) {
    throw indisponivel('lease_curto');
  }

  let novo;
  try {
    novo = await renovarToken({
      shop, clientId, clientSecret, refreshToken: guardada.refreshToken, buscar, relogio,
    });
  } catch (falha) {
    if (falha?.motivo === 'refresh_recusado') {
      // Gravado → a resposta é `{}`. Não gravado (lease perdido, revisão
      // avançada, guarda perdida ou já registado) → o chamador relê e vê o que
      // mudou.
      return await marcarLigacaoPerdida(db, { ...contexto, shop, lease, agora: relogio() })
        ? {} : null;
    }
    if (falha instanceof ErroHttp && falha.estado === 502) throw indisponivel(falha.motivo);
    throw falha; // TypeError e o resto: falha nossa, 500
  }
  await gravarRenovada(db, keystore, { ...contexto, lease, novo, agora: relogio() });
  return null;
}

// ── a entrega ao runtime ─────────────────────────────────────────────────

// `env`: o env do Worker. `storeId` e `tokenId` vêm do AGENT_TOKEN
// autenticado; `relogio`: o relógio injetado (uma função que devolve um Date,
// lida de novo a cada decisão); `buscar`: o fetch injetado do refresh;
// `esperar`: a espera injetável de quem perde o lease. Devolve `{}` ou
// `{ shopify: { access_token, expires_at } }` (expires_at é null num token não
// expirável).
export async function entregarCredenciais(env, {
  storeId, tokenId, relogio, buscar, esperar = esperarPadrao,
}) {
  if (typeof relogio !== 'function') throw new TypeError('Falta o relógio da entrega.');
  const db = env.APP_DB;
  // 1. A KEK, antes de qualquer leitura. Em falta ou inválida é falha nossa.
  let keystore;
  try {
    keystore = keksDeSegredo(env.CREDENTIALS_KEKS);
  } catch {
    throw new Error('Configuração por completar.');
  }

  // Este pedido já tentou (ou esperou por) um refresh: nunca faz um segundo.
  // `tentada` é a versão (id + revisão) que ele tentou renovar: só uma versão
  // DIFERENTE (a que o refresh ou outro pedido gravou) tem a margem de uso mais
  // curta. A mesma versão, depois de um refresh que não se gravou (lease
  // perdido, p.ex.), pode já estar invalidada pela rotação: nunca se entrega.
  let jaRenovou = false;
  let tentada = null;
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

    // 5. A decisão, com o relógio lido AGORA (depois de qualquer espera ou
    // rede de uma volta anterior). Nunca se entrega um token com expires_at <=
    // agora; um token que este pedido já renovou (ou esperou) só se entrega
    // com pelo menos MARGEM_USO_MS de validade.
    const agora = relogio();
    const agoraMs = agora.getTime();
    const vale = guardada.expiraEm === null
      || guardada.expiraEm > agoraMs + MARGEM_REFRESH_MS
      || (jaRenovou && `${lida.id}:${lida.revisao}` !== tentada
        && guardada.expiraEm > agoraMs + MARGEM_USO_MS);
    if (vale) {
      // 6. O audit primeiro; só depois se devolve o token.
      if (await registarEntrega(db, { storeId, tokenId, shop, lida, agora })) {
        // O audit é uma escrita: pode ter demorado. Relê-se o relógio e nunca se
        // devolve um token que expirou, nem com menos de MARGEM_USO_MS de validade
        // (o runtime não o conseguiria usar a tempo).
        if (guardada.expiraEm !== null
            && guardada.expiraEm <= relogio().getTime() + MARGEM_USO_MS) {
          throw indisponivel('expirou_durante_o_audit');
        }
        return { shopify: { access_token: guardada.accessToken, expires_at: guardada.expiresAt } };
      }
      continue; // a revisão lida já não é a guardada: ler outra vez
    }
    if (jaRenovou) throw indisponivel('token_expirado');
    jaRenovou = true;
    tentada = `${lida.id}:${lida.revisao}`;
    const resposta = await renovar(env, db, keystore, {
      storeId, tokenId, shop, lida, guardada, relogio, buscar, esperar,
    });
    if (resposta) return resposta;
  }
  throw indisponivel('tentativas_esgotadas');
}
