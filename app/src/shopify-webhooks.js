// Webhooks da Shopify (POST /v1/shopify/webhooks; BETA-ARCHITECTURE.md §7.6 e
// macro M3, requisito R5; MRA-05): os três tópicos de conformidade obrigatórios
// (customers/data_request, customers/redact, shop/redact) e o app/uninstalled.
//
// O contrato de autenticação NÃO é o da query OAuth: aqui o HMAC é SHA-256 do
// CORPO CRU (os bytes exatos, antes de qualquer parse) com o client secret, em
// BASE64, no header X-Shopify-Hmac-Sha256. É a única autenticação do endpoint —
// nunca lê o Authorization nem o Access, e as rotas bearer nunca aceitam HMAC.
//
// Ordem, fail-closed — NENHUMA escrita antes do passo 9:
//
//   1. SHOPIFY_CLIENT_SECRET configurado (500 genérico);
//   2. X-Shopify-Hmac-Sha256 presente, único e com a forma de 32 bytes em base64
//      canónico (401 de mensagem fixa);
//   3. Content-Type application/json (415);
//   4. corpo lido em BYTES, com limite (413/400);
//   5. HMAC verificado em tempo constante sobre os bytes lidos (401);
//   6. X-Shopify-Shop-Domain canónico (400);
//   7. tópico desconhecido: 200 vazio, sem efeitos;
//   8. X-Shopify-Webhook-Id com forma válida e corpo JSON objeto que nomeia a
//      MESMA shop do header, com os ids mínimos do tópico (400);
//   9. o efeito do tópico, num só `db.batch` atómico e idempotente. Em
//      app/uninstalled e shop/redact com a shop LIGADA, antes do batch, UMA só
//      verificação junto da Shopify (verificarInstalacaoAtual, MRA-05-2): o
//      payload não identifica a instalação, por isso o evento só se aplica se a
//      Shopify recusar (401) o token que a MRA guarda para a shop; com 200 o
//      evento é de uma instalação anterior e fica só um audit *_ignorad*. Rede
//      em falha, timeout ou qualquer outra resposta: 503, sem escritas, e a
//      Shopify reenvia. O batch fica guardado pela versão da credencial lida
//      (id + credential_revision): uma reinstalação entre a verificação e a
//      escrita faz o batch não escrever nada.
//
// Os headers X-Shopify-Topic, -Shop-Domain e -Webhook-Id NÃO são cobertos pelo
// HMAC. A mitigação possível é a shop do header ter de ser igual à do corpo
// assinado; um tópico trocado por quem tenha um corpo assinado não é detetável.
// O X-Shopify-Triggered-At também não é assinado e NÃO é usado.
//
// Resposta de sucesso: SEMPRE a mesma — 200, corpo vazio. Não distingue shop
// conhecida de desconhecida, replay, nem tópico desconhecido: o endpoint não
// revela que lojas existem.
//
// Idempotência por X-Shopify-Webhook-Id, sem tabela nova: o id do audit_log é
// derivado do webhook-id (idDeEntrega) e o audit é a PRIMEIRA statement do
// batch. Um segundo envio viola a PK do audit_log, o batch inteiro faz rollback
// e a resposta é a mesma 200.
//
// Privacidade: o corpo, o HMAC, os headers e os ids de clientes nunca vão para
// logs nem para mensagens de erro (este módulo não tem console.*); o audit só
// leva ids numéricos mínimos — nunca nome, email, telefone, morada nem o
// payload.

import { registoStatement } from './audit.js';
import { hashDeToken } from './agente.js';
import { keksDeSegredo, lerCredencialVersionada, revogacaoStatement } from './cifra.js';
import { ErroHttp, lerBytesLimitado } from './http.js';
import { canonicalizarShop } from './shopify-oauth.js';

// Os payloads de conformidade são pequenos; a folga cobre listas de encomendas.
export const LIMITE_CORPO = 256 * 1024;

// O par de ESTADO_LIGADO (shopify-callback.js): o lojista desinstalou a app e
// a credencial foi apagada. Vocabulário «ligar / religar / desligar» da
// BETA-ARCHITECTURE.
export const ESTADO_DESLIGADO = 'desligado';

export const ATOR = 'shopify';

const MSG_NAO_VERIFICADO = 'Webhook Shopify não verificado.';
const MSG_INVALIDO = 'Webhook Shopify inválido.';
const MSG_TIPO = 'Tipo de conteúdo não suportado.';
const MSG_POR_CONFIRMAR = 'Webhook Shopify por confirmar.';

// Abaixo dos 5 s que a Shopify dá à resposta do webhook.
export const TIMEOUT_VERIFICACAO_MS = 3000;

const FORMA_HMAC = /^[A-Za-z0-9+/]{43}=$/;
const FORMA_WEBHOOK_ID = /^[A-Za-z0-9._:-]{1,255}$/;
const FORMA_CONTENT_TYPE = /^application\/json\s*(?:;.*)?$/i;
const PREFIXO_ID_ENTREGA = 'mra/shopify-webhook/v1:';

const codificar = (texto) => new TextEncoder().encode(texto);

// ── primitivas reutilizáveis ─────────────────────────────────────────────

// O client secret dos webhooks. Em falta é falha nossa, não do pedido: Error
// genérico (500 sem detalhe), nunca um fallback.
export function segredoDeWebhook(env) {
  const segredo = env?.SHOPIFY_CLIENT_SECRET;
  if (typeof segredo !== 'string' || segredo.length === 0) {
    throw new Error('Shopify por configurar.');
  }
  return segredo;
}

// Estrito: 44 caracteres de base64 com um só `=` (32 bytes) e forma canónica
// (o re-encode dá o mesmo texto). Hex, valores repetidos («a, b») e qualquer
// outra coisa dão null.
function bytesDoHmac(cabecalho) {
  if (typeof cabecalho !== 'string' || !FORMA_HMAC.test(cabecalho)) return null;
  try {
    const bytes = Uint8Array.from(atob(cabecalho), (c) => c.charCodeAt(0));
    return btoa(String.fromCharCode(...bytes)) === cabecalho ? bytes : null;
  } catch {
    return null;
  }
}

export const hmacComForma = (cabecalho) => bytesDoHmac(cabecalho) !== null;

// true só se `cabecalho` for o HMAC-SHA256 base64 dos `bytes` exatos com o
// `segredo`. A comparação é a de crypto.subtle.verify (tempo constante). Um
// cabeçalho malformado é false; um segredo em falta é erro de configuração.
export async function verificarHmacWebhook(bytes, cabecalho, segredo) {
  if (typeof segredo !== 'string' || segredo.length === 0) {
    throw new TypeError('Segredo Shopify em falta.');
  }
  const assinatura = bytesDoHmac(cabecalho);
  if (!assinatura) return false;
  const chave = await crypto.subtle.importKey(
    'raw', codificar(segredo), { name: 'HMAC', hash: 'SHA-256' }, false, ['verify'],
  );
  return crypto.subtle.verify('HMAC', chave, assinatura, bytes);
}

// O id da linha de audit de uma entrega: derivado do webhook-id com domínio
// próprio, de modo a nunca colidir com os UUIDs das outras linhas.
export async function idDeEntrega(webhookId) {
  return `shopify-webhook:${await hashDeToken(PREFIXO_ID_ENTREGA + webhookId)}`;
}

// A violação da PK do audit_log, e só dela (mensagem da D1/SQLite, na própria
// falha ou na `cause`): «UNIQUE constraint failed: audit_log.id».
export function violouIdDeEntrega(falha) {
  return [falha?.message, falha?.cause?.message].some((texto) => {
    const mensagem = String(texto ?? '');
    return /UNIQUE constraint failed/i.test(mensagem) && mensagem.includes('audit_log.id');
  });
}

// ── validação do payload ─────────────────────────────────────────────────

const invalido = () => new ErroHttp(400, MSG_INVALIDO);
const inteiroSeguro = (v) => Number.isSafeInteger(v) && v >= 0;
const eObjeto = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

// Lista de ids de encomendas (ausente = []). Qualquer outra forma é inválida.
function listaDeIds(valor) {
  if (valor === undefined) return [];
  if (!Array.isArray(valor) || !valor.every(inteiroSeguro)) throw invalido();
  return valor;
}

// Só os ids mínimos, como números. Nunca nome, email, telefone, morada nem o
// payload. O corpo tem de nomear a MESMA shop do header (shop_domain, ou
// myshopify_domain no app/uninstalled).
function idsDeConformidade(corpo, shop, campoEncomendas, { pedeData = false } = {}) {
  if (corpo.shop_domain !== shop || !inteiroSeguro(corpo.shop_id)) throw invalido();
  if (!eObjeto(corpo.customer) || !inteiroSeguro(corpo.customer.id)) throw invalido();
  const depois = {
    estado: 'pendente',
    shop_id: corpo.shop_id,
    customer_id: corpo.customer.id,
    [campoEncomendas]: listaDeIds(corpo[campoEncomendas]),
  };
  if (pedeData && corpo.data_request !== undefined && corpo.data_request !== null) {
    if (!eObjeto(corpo.data_request)) throw invalido();
    if (corpo.data_request.id !== undefined) {
      if (!inteiroSeguro(corpo.data_request.id)) throw invalido();
      depois.data_request_id = corpo.data_request.id;
    }
  }
  return depois;
}

// ── a base de dados ──────────────────────────────────────────────────────

const LIGADA = `provider = 'shopify' AND json_extract(metadata, '$.shop') = ?`;
const COM_RASTO = `provider = 'shopify' AND json_extract(metadata, '$.shop_desligada') = ?`;

// A loja que tem a shop LIGADA (o índice 0008 garante no máximo uma).
async function lojaLigada(db, shop) {
  const linha = await db.prepare(`SELECT store_id FROM integrations WHERE ${LIGADA}`)
    .bind(shop).first();
  return linha?.store_id ?? null;
}

// A loja mais recente que desinstalou a shop (rasto `shop_desligada`, que o
// shop/redact e os pedidos de clientes ainda alcançam).
async function lojaComRasto(db, shop) {
  const linha = await db.prepare(
    `SELECT store_id FROM integrations WHERE ${COM_RASTO}
     ORDER BY atualizado_em DESC, store_id LIMIT 1`,
  ).bind(shop).first();
  return linha?.store_id ?? null;
}

// A loja ligada ou, na falta dela, a do rasto.
async function lojaDaShop(db, shop) {
  return (await lojaLigada(db, shop)) ?? lojaComRasto(db, shop);
}

const guardaLigada = (storeId, shop) => ({
  guarda: `EXISTS (SELECT 1 FROM integrations WHERE store_id = ? AND ${LIGADA})`,
  guardaArgs: [storeId, shop],
});

// A credencial shopify lida é ainda a guardada: o mesmo `id` (um DELETE +
// INSERT dá outro) e o mesmo `credential_revision` (um upsert sobe-o). Com
// `null` (não havia credencial) exige que continue a não haver nenhuma.
const guardaCredencial = (storeId, credencial) => (credencial
  ? {
    guarda: `EXISTS (SELECT 1 FROM store_credentials
      WHERE store_id = ? AND provider = 'shopify' AND id = ? AND credential_revision = ?)`,
    guardaArgs: [storeId, credencial.id, credencial.revisao],
  }
  : {
    guarda: `NOT EXISTS (SELECT 1 FROM store_credentials
      WHERE store_id = ? AND provider = 'shopify')`,
    guardaArgs: [storeId],
  });

// O audit desta entrega existe (é a primeira statement do batch, e só grava se
// a sua guarda se verificou): as statements seguintes só escrevem com ele.
const DO_AUDIT = 'EXISTS (SELECT 1 FROM audit_log WHERE id = ?)';

const todas = (...guardas) => ({
  guarda: guardas.map(({ guarda }) => `(${guarda})`).join(' AND '),
  guardaArgs: guardas.flatMap(({ guardaArgs }) => guardaArgs),
});

// Só o rasto, para o shop/redact de uma shop que já não está ligada: uma
// reinstalação entre o SELECT e o batch tira-lhe o rasto e torna a guarda falsa.
const guardaRasto = (storeId, shop) => ({
  guarda: `EXISTS (SELECT 1 FROM integrations WHERE store_id = ? AND ${COM_RASTO})`,
  guardaArgs: [storeId, shop],
});

const guardaComRasto = (storeId, shop) => ({
  guarda: `EXISTS (SELECT 1 FROM integrations WHERE store_id = ?
    AND provider = 'shopify'
    AND (json_extract(metadata, '$.shop') = ? OR json_extract(metadata, '$.shop_desligada') = ?))`,
  guardaArgs: [storeId, shop, shop],
});

// Executa o batch. A violação da PK do audit é o replay: o batch inteiro fez
// rollback e a entrega já tinha sido tratada. Qualquer outro erro sobe (500
// genérico) — a mensagem da base de dados nunca vai para a resposta.
async function gravar(db, statements) {
  try {
    await db.batch(statements);
  } catch (falha) {
    if (!violouIdDeEntrega(falha)) throw falha;
  }
}

// ── a verificação junto da Shopify (MRA-05-2) ────────────────────────────

const porConfirmar = () => new ErroHttp(503, MSG_POR_CONFIRMAR);

// Uma só chamada `GET https://<shop canónica>/admin/oauth/access_scopes.json`
// com o token guardado para a shop: 200 → 'valida' (a instalação atual
// continua válida, logo o webhook é de uma anterior); 401 → 'revogada' (a
// Shopify já não aceita o token). Qualquer outra resposta (um 403 é scope em
// falta, com o token ainda válido), um erro de rede ou o timeout é um
// ErroHttp 503 de mensagem fixa CRIADO DE NOVO: o erro apanhado, que pode
// trazer o token na mensagem, nunca é reutilizado. O corpo nunca é lido. O
// `buscar` é o fetch injetado; o token só viaja no cabeçalho exigido.
export async function verificarInstalacaoAtual({
  shop, accessToken, buscar, timeoutMs = TIMEOUT_VERIFICACAO_MS,
}) {
  if (canonicalizarShop(shop) !== shop) throw new TypeError('Shop Shopify não canónica.');
  if (typeof buscar !== 'function') throw new TypeError('Falta a função de rede da verificação.');

  let resposta;
  try {
    resposta = await buscar(`https://${shop}/admin/oauth/access_scopes.json`, {
      method: 'GET',
      headers: { 'X-Shopify-Access-Token': accessToken, Accept: 'application/json' },
      redirect: 'manual',
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch {
    throw porConfirmar();
  }
  const estado = resposta?.status;
  try { await resposta?.body?.cancel(); } catch { /* o corpo não interessa */ }
  if (estado === 200) return 'valida';
  if (estado === 401) return 'revogada';
  throw porConfirmar();
}

// A instalação guardada da loja, em memória: { estado: 'valida' | 'revogada',
// credencial: { id, revisao } | null }. Sem credencial não há nada a provar
// ('revogada', sem rede). A KEK só é lida aqui, para decifrar; o token vive
// numa variável local e nunca sai desta função. Credencial ilegível ou sem
// KEK é falha nossa (500 genérico); um token expirável já expirado não prova
// nada e não há refresh (503, sem rede).
async function estadoDaInstalacao(db, env, { storeId, shop, agora, buscar }) {
  let keystore;
  try {
    keystore = keksDeSegredo(env.CREDENTIALS_KEKS);
  } catch {
    throw new Error('Configuração por completar.');
  }
  const lida = await lerCredencialVersionada(db, keystore, storeId, 'shopify');
  if (!lida) return { estado: 'revogada', credencial: null };

  let guardada;
  try {
    guardada = JSON.parse(lida.valor);
  } catch {
    throw new Error('Credencial Shopify ilegível.');
  }
  if (!eObjeto(guardada) || typeof guardada.access_token !== 'string'
      || guardada.access_token.length === 0 || guardada.shop !== shop) {
    throw new Error('Credencial Shopify ilegível.');
  }
  if (guardada.expires_at !== undefined) {
    const expira = typeof guardada.expires_at === 'string' ? Date.parse(guardada.expires_at) : NaN;
    if (!(expira > agora.getTime())) throw porConfirmar();
  }
  const estado = await verificarInstalacaoAtual({
    shop, accessToken: guardada.access_token, buscar,
  });
  return { estado, credencial: { id: lida.id, revisao: lida.revisao } };
}

// ── os tópicos ───────────────────────────────────────────────────────────

// app/uninstalled: se a Shopify recusa o token guardado, a instalação atual
// acabou: revoga a credencial shopify da loja e desliga a integração; a shop
// sai de `$.shop` e fica livre para o índice 0008 e para outra loja. O rasto
// `shop_desligada` só serve para o shop/redact ainda encontrar a loja. Se o
// token ainda vale, o webhook é de uma instalação anterior (reinstalada
// entretanto): só fica o audit `shopify.desinstalacao_ignorada`.
async function desinstalar(db, { shop, idEntrega, agora, env, buscar }) {
  const storeId = await lojaLigada(db, shop);
  if (!storeId) return;
  const instalacao = await estadoDaInstalacao(db, env, { storeId, shop, agora, buscar });
  const ligada = guardaLigada(storeId, shop);
  if (instalacao.estado === 'valida') {
    await gravar(db, [
      registoStatement(db, {
        id: idEntrega, storeId, ator: ATOR, acao: 'shopify.desinstalacao_ignorada', alvo: shop,
        depois: { motivo: 'instalacao_atual_valida' }, agora,
        ...todas(ligada, guardaCredencial(storeId, instalacao.credencial)),
      }),
    ]);
    return;
  }
  const iso = agora.toISOString();
  const { guarda, guardaArgs } = todas(ligada, guardaCredencial(storeId, instalacao.credencial));
  await gravar(db, [
    registoStatement(db, {
      id: idEntrega, storeId, ator: ATOR, acao: 'shopify.desinstalada', alvo: shop, agora,
      guarda, guardaArgs,
    }),
    revogacaoStatement(db, {
      storeId, provider: 'shopify', guarda: DO_AUDIT, guardaArgs: [idEntrega],
    }),
    db.prepare(
      `UPDATE integrations
       SET estado = ?, metadata = json_object('shop_desligada', ?, 'desligada_em', ?), atualizado_em = ?
       WHERE store_id = ? AND ${LIGADA} AND ${DO_AUDIT}`,
    ).bind(ESTADO_DESLIGADO, shop, iso, iso, storeId, shop, idEntrega),
  ]);
}

// shop/redact: o mesmo que a desinstalação, mais a limpeza do rasto. A loja é
// a ligada ou a mais recente que desinstalou; os dados da loja no runtime NÃO
// são tocados (processo humano, fora de âmbito). Com a shop ligada aplica-se a
// mesma verificação do app/uninstalled (um shop/redact atrasado não apaga uma
// reinstalação); pelo rasto não há instalação atual a proteger, não há rede, e
// a guarda do rasto falha se uma reinstalação chegar entre o SELECT e o batch.
async function apagarShop(db, { shop, idEntrega, agora, ids, env, buscar }) {
  const ligada = await lojaLigada(db, shop);
  let storeId = ligada;
  let guardas;
  if (ligada) {
    const instalacao = await estadoDaInstalacao(db, env, { storeId, shop, agora, buscar });
    const daLigada = guardaLigada(storeId, shop);
    if (instalacao.estado === 'valida') {
      await gravar(db, [
        registoStatement(db, {
          id: idEntrega, storeId, ator: ATOR, acao: 'shopify.shop_redact_ignorado', alvo: shop,
          depois: { shop_id: ids.shop_id, motivo: 'instalacao_atual_valida' }, agora,
          ...todas(daLigada, guardaCredencial(storeId, instalacao.credencial)),
        }),
      ]);
      return;
    }
    guardas = todas(daLigada, guardaCredencial(storeId, instalacao.credencial));
  } else {
    storeId = await lojaComRasto(db, shop);
    if (!storeId) return;
    guardas = guardaRasto(storeId, shop);
  }
  await gravar(db, [
    registoStatement(db, {
      id: idEntrega, storeId, ator: ATOR, acao: 'shopify.shop_redact', alvo: shop,
      depois: { shop_id: ids.shop_id }, agora, ...guardas,
    }),
    revogacaoStatement(db, {
      storeId, provider: 'shopify', guarda: DO_AUDIT, guardaArgs: [idEntrega],
    }),
    db.prepare(
      `UPDATE integrations SET estado = ?, metadata = '{}', atualizado_em = ?
       WHERE store_id = ? AND provider = 'shopify'
         AND (json_extract(metadata, '$.shop') = ? OR json_extract(metadata, '$.shop_desligada') = ?)
         AND ${DO_AUDIT}`,
    ).bind(ESTADO_DESLIGADO, agora.toISOString(), storeId, shop, shop, idEntrega),
    // O rasto desta shop noutras lojas que também a desinstalaram. Condicional
    // ao audit desta entrega: só corre se o efeito acima foi gravado.
    db.prepare(
      `UPDATE integrations
       SET metadata = json_remove(metadata, '$.shop_desligada', '$.desligada_em')
       WHERE ${COM_RASTO} AND ${DO_AUDIT}`,
    ).bind(shop, idEntrega),
  ]);
}

// customers/data_request e customers/redact: só registam um PEDIDO PENDENTE
// para um humano tratar. Não executam nenhuma apagação nem exportação.
function pedidoDeCliente(acao) {
  return async (db, { shop, idEntrega, agora, ids }) => {
    const storeId = await lojaDaShop(db, shop);
    if (!storeId) return;
    const { guarda, guardaArgs } = guardaComRasto(storeId, shop);
    await gravar(db, [
      registoStatement(db, {
        id: idEntrega, storeId, ator: ATOR, acao, alvo: shop, depois: ids, agora,
        guarda, guardaArgs,
      }),
    ]);
  };
}

const TRATADORES = new Map([
  ['app/uninstalled', {
    ids: (corpo, shop) => {
      if (corpo.myshopify_domain !== shop) throw invalido();
      return {};
    },
    tratar: desinstalar,
  }],
  ['shop/redact', {
    ids: (corpo, shop) => {
      if (corpo.shop_domain !== shop || !inteiroSeguro(corpo.shop_id)) throw invalido();
      return { shop_id: corpo.shop_id };
    },
    tratar: apagarShop,
  }],
  ['customers/data_request', {
    ids: (corpo, shop) => idsDeConformidade(corpo, shop, 'orders_requested', { pedeData: true }),
    tratar: pedidoDeCliente('shopify.customers_data_request'),
  }],
  ['customers/redact', {
    ids: (corpo, shop) => idsDeConformidade(corpo, shop, 'orders_to_redact'),
    tratar: pedidoDeCliente('shopify.customers_redact'),
  }],
]);

export const TOPICOS = Object.freeze([...TRATADORES.keys()]);

// A resposta de sucesso é SEMPRE esta: igual para shop conhecida e desconhecida,
// replay e tópico desconhecido.
const sucesso = () => new Response(null, { status: 200, headers: { 'Cache-Control': 'no-store' } });

// O handler da rota (ver agente-api.js: corre ANTES de qualquer bearer). Erros
// de pedido são ErroHttp de mensagem fixa; tudo o resto sobe e é 500 genérico.
// `buscar`: o fetch injetado da verificação (worker.js); só o usam
// app/uninstalled e shop/redact com a shop ligada.
export async function responderWebhookShopify(request, env, agora = new Date(), buscar) {
  const db = env.APP_DB;

  // 1. Configuração.
  const segredo = segredoDeWebhook(env);

  // 2. O header do HMAC, antes de ler o corpo.
  const cabecalhoHmac = request.headers.get('X-Shopify-Hmac-Sha256');
  if (!hmacComForma(cabecalhoHmac)) throw new ErroHttp(401, MSG_NAO_VERIFICADO);

  // 3. Só JSON.
  if (!FORMA_CONTENT_TYPE.test(request.headers.get('Content-Type') ?? '')) {
    throw new ErroHttp(415, MSG_TIPO);
  }

  // 4 e 5. Os bytes exatos, e o HMAC sobre eles.
  const bytes = await lerBytesLimitado(request, LIMITE_CORPO);
  if (!await verificarHmacWebhook(bytes, cabecalhoHmac, segredo)) {
    throw new ErroHttp(401, MSG_NAO_VERIFICADO);
  }

  // 6. A shop do header, canónica tal como veio.
  const bruta = request.headers.get('X-Shopify-Shop-Domain');
  const shop = canonicalizarShop(bruta);
  if (!shop || shop !== bruta) throw invalido();

  // 7. Tópico desconhecido: nada a fazer, e a resposta é a de sempre.
  const topico = request.headers.get('X-Shopify-Topic');
  const tratador = typeof topico === 'string' && TRATADORES.has(topico) ? TRATADORES.get(topico) : null;
  if (!tratador) return sucesso();

  // 8. Identidade da entrega e payload mínimo.
  const webhookId = request.headers.get('X-Shopify-Webhook-Id');
  if (typeof webhookId !== 'string' || !FORMA_WEBHOOK_ID.test(webhookId)) throw invalido();
  let corpo;
  try {
    corpo = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes));
  } catch {
    throw invalido();
  }
  if (!eObjeto(corpo)) throw invalido();
  const ids = tratador.ids(corpo, shop);

  // 9. Caminho rápido para o replay; a autoridade é a PK do audit (gravar).
  const idEntrega = await idDeEntrega(webhookId);
  const repetida = await db.prepare('SELECT 1 AS repetida FROM audit_log WHERE id = ?')
    .bind(idEntrega).first();
  if (repetida) return sucesso();
  await tratador.tratar(db, { shop, idEntrega, agora, ids, env, buscar });
  return sucesso();
}
