// O callback do OAuth Shopify (GET /api/shopify/callback; BETA-ARCHITECTURE.md
// §7.3, MRA-04): prova que o pedido é legítimo, troca o `code` por um token no
// servidor, guarda-o cifrado (§3.13), associa a shop autenticada à loja do fluxo
// e devolve o lojista ao wizard. O token nunca passa pelo browser, por logs, pelo
// audit_log, pelo integrations.metadata nem por qualquer resposta ou erro.
//
// Ordem, fail-closed — cada passo só corre se o anterior passou, e NADA é
// escrito nem pedido à rede antes do 6 (a única escrita antes é o espelho de
// perfil do autenticar(), o passo 1 comum a todas as rotas):
//
//   1. identidade (Access) — em worker.js, antes de aqui chegar (401);
//   2. configuração Shopify e KEK das credenciais (500 genérico);
//   3. `hmac` presente e válido sobre a query toda (403) e `timestamp` fresco,
//      na mesma janela da instalação (403);
//   4. shop canónica e igual à recebida (400); `code` com forma válida (400);
//   5. cookie do state presente, assinado e dentro do prazo, ligado a esta shop
//      e a este utilizador — dele sai a loja do fluxo (400); a membership é
//      REVALIDADA agora (404); e a shop não pode já estar ligada a OUTRA loja
//      (409, só leitura — caminho rápido; a autoridade é o índice do passo 8);
//   6. consumirState — atómico, de uso único; o ÚNICO passo que gasta o state;
//   7. troca do code (shopify-token.js; 502);
//   8. um `db.batch` atómico: integração + credencial cifrada + audit, todos com
//      a MESMA guarda: «a shop não está ligada a outra loja» E «o utilizador
//      ainda tem membership nesta loja». A troca de rede do passo 7 é assíncrona
//      e pode demorar até ao timeout: a membership lida no passo 5 pode ter sido
//      revogada entretanto, por isso é confirmada outra vez DENTRO da transação.
//      A ligação concorrente de outra loja a ganhar a corrida, ou a membership
//      revogada, não deixam rasto. A autoridade atómica da shop é o índice único
//      da migration 0008: se uma concorrente passar a guarda, a violação do
//      índice faz rollback do batch inteiro.
//      Se o batch não escreve (ou o índice dispara), a causa distingue-se por uma
//      leitura posterior, e a ORDEM é esta: primeiro a membership. Sem membership
//      é 404 com a mesma mensagem fixa de exigirMembership (motivo
//      `membership_revogada` só em erro.motivo) e NÃO se escreve audit nenhum —
//      a um não-membro nem o 409 se revela (autorizacao.js), e uma linha de audit
//      seria rasto numa loja a que já não pertence. Só com membership é o 409 da
//      shop de outra loja, com o audit da falha. Se ambas as causas se
//      verificam, ganha o 404.
//   9. 302 para o wizard da loja.
//
// Qualquer falha — de qualquer passo — apaga o cookie do state e responde com um
// erro de mensagem FIXA (respostaDeFalhaDoCallback); a causa vai só em
// `erro.motivo`, para o log do servidor, sem valores.
//
// Depois do passo 6 o state está gasto: uma falha da troca ou da escrita obriga
// o lojista a repetir a instalação. É deliberado — o `code` é de uso único e o
// state nunca se devolve.

import { credencialStatement, keksDeSegredo } from './cifra.js';
import { exigirMembership } from './autorizacao.js';
import { registar, registoStatement } from './audit.js';
import { ErroHttp, responderErro } from './http.js';
import {
  SCOPE_SHOPIFY, apagarCookieState, canonicalizarShop, configShopify, consumirState,
  lerBindingsDoCookie, lerCookieState, pedidoDeInstalacaoFresco, verificarHmacShopify,
} from './shopify-oauth.js';
import { trocarCodigoPorToken } from './shopify-token.js';

// O estado «ligado» diz que o lojista instalou a app e que há um token guardado.
// NÃO afirma que o token foi verificado: a leitura de teste é de outra tarefa.
export const ESTADO_LIGADO = 'ligado';

// A forma do `code` que a Shopify devolve; vai para o corpo da troca, nunca para
// URLs, logs ou audit.
const FORMA_CODE = /^[A-Za-z0-9._~-]{1,512}$/;

// O wizard da loja: caminho FIXO e relativo, derivado só do storeId já validado.
// Nunca de parâmetros do pedido, e sem query.
export function caminhoDoWizard(storeId) {
  return `/lojas/${encodeURIComponent(storeId)}`;
}

function recusa(estado, mensagem, motivo) {
  const erro = new ErroHttp(estado, mensagem);
  erro.motivo = motivo;
  return erro;
}

// Falha nossa, não do pedido: 500 genérico (responderErro não mostra a mensagem).
function erroDeConfiguracao(motivo) {
  const erro = new Error('Configuração por completar.');
  erro.motivo = motivo;
  return erro;
}

// A resposta de erro do callback: o JSON sanitizado de sempre e, em TODOS os
// casos, o cookie do state apagado.
export function respostaDeFalhaDoCallback(falha) {
  const resposta = responderErro(falha);
  resposta.headers.set('Set-Cookie', apagarCookieState());
  resposta.headers.set('Referrer-Policy', 'no-referrer');
  return resposta;
}

// O índice único parcial da migration 0008 (app/migrations/0008_shopify_shop_unica.sql):
// a autoridade atómica de «uma shop → uma loja», imposta pelo motor a qualquer
// escritor.
export const INDICE_SHOP_UNICA = 'idx_integrations_shopify_shop';

// A violação desse índice, e só dela: a mensagem do erro da D1/SQLite (na
// própria falha ou na `cause`) é «UNIQUE constraint failed: index '<nome>'». Outro
// erro — mesmo de UNIQUE, noutra tabela ou índice — não é este conflito.
export function violouShopUnica(falha) {
  return [falha?.message, falha?.cause?.message].some((texto) => {
    const mensagem = String(texto ?? '');
    return /UNIQUE constraint failed/i.test(mensagem) && mensagem.includes(INDICE_SHOP_UNICA);
  });
}

// A guarda do passo 8 (e da pré-verificação do 5): nenhuma OUTRA loja tem esta
// shop ligada. Uma shop só pode estar associada a uma loja. É o caminho rápido e
// limpo; o índice único (INDICE_SHOP_UNICA) é a autoridade.
const SHOP_DE_OUTRA_LOJA = `FROM integrations
       WHERE provider = 'shopify' AND store_id <> ? AND json_extract(metadata, '$.shop') = ?`;
const GUARDA_SHOP_LIVRE = `NOT EXISTS (SELECT 1 ${SHOP_DE_OUTRA_LOJA})`;

// A membership do utilizador na loja do fluxo: revalidada dentro de cada
// statement do passo 8 (a do passo 5 pode ter sido revogada durante a troca) e
// relida para distinguir a causa de uma falha do batch. Argumentos: (userId, storeId).
const MEMBERSHIP_DO_FLUXO = 'FROM memberships WHERE user_id = ? AND store_id = ?';
const GUARDA_MEMBERSHIP = `EXISTS (SELECT 1 ${MEMBERSHIP_DO_FLUXO})`;

// A guarda das três statements do passo 8. Argumentos, pela ordem dos `?`:
// (storeId, shop, userId, storeId).
const GUARDA_DO_BATCH = `${GUARDA_SHOP_LIVRE} AND ${GUARDA_MEMBERSHIP}`;

// `env`: o env do Worker; `params`: a query do pedido (URLSearchParams);
// `cabecalhoCookie`: o header Cookie; `identidade`: já autenticada (passo 1);
// `agora`: o relógio injetado; `buscar`: o fetch injetado da troca.
export async function concluirLigacaoShopify(env, {
  params, cabecalhoCookie, identidade, agora, buscar,
}) {
  const db = env.APP_DB;

  // 2. Configuração e KEK. Em falta ou inválida é erro nosso — 500 genérico,
  // antes de qualquer efeito e antes de o state ser gasto.
  const { clientId, clientSecret, segredoState } = configShopify(env);
  let keystore;
  try {
    keystore = keksDeSegredo(env.CREDENTIALS_KEKS);
  } catch {
    throw erroDeConfiguracao('kek_em_falta_ou_invalida');
  }

  // 3. O hmac antes de tudo o resto, depois a frescura.
  if (!params.has('hmac') || !await verificarHmacShopify(params, clientSecret)) {
    throw recusa(403, 'Retorno da Shopify não verificado.', 'hmac_invalido');
  }
  if (!pedidoDeInstalacaoFresco(params.get('timestamp'), agora)) {
    throw recusa(403, 'Retorno da Shopify expirado ou sem data válida.', 'timestamp_invalido');
  }

  // 4. A shop é a que a Shopify assinou; o code só tem de ter a forma certa.
  const bruta = params.get('shop');
  const shop = canonicalizarShop(bruta);
  if (!shop || shop !== bruta) throw recusa(400, 'Shop Shopify inválida.', 'shop_invalida');
  const code = params.get('code');
  if (typeof code !== 'string' || !FORMA_CODE.test(code)) {
    throw recusa(400, 'Retorno da Shopify inválido.', 'code_invalido');
  }

  // 5. A loja vem do cookie assinado (sem gastar o state) e a membership é
  // revalidada agora; um store_id nunca autoriza só por constar do cookie.
  const cookie = lerCookieState(cabecalhoCookie);
  const { storeId, userId } = await lerBindingsDoCookie(cookie, {
    shop, userId: identidade.id, segredo: segredoState, agora,
  });
  await exigirMembership(db, userId, storeId);
  // Pré-verificação só de leitura: não gastar o state nem o code de uma shop que
  // já é de outra loja. A guarda do passo 8 continua a ser a autoridade.
  const ocupada = await db.prepare(`SELECT 1 AS ocupada ${SHOP_DE_OUTRA_LOJA} LIMIT 1`)
    .bind(storeId, shop).first();
  if (ocupada) {
    throw recusa(409, 'Esta loja Shopify já está ligada a outra loja.', 'shop_ligada_a_outra_loja');
  }

  // 6. O único passo que gasta o state.
  await consumirState(db, {
    state: params.get('state'), cookie, shop, storeId, userId, segredo: segredoState, agora,
  });

  // 7. A troca. Uma falha fica no audit, só com o código do motivo.
  let token;
  try {
    token = await trocarCodigoPorToken({ shop, clientId, clientSecret, code, buscar, agora });
  } catch (falha) {
    await registarFalha(db, { storeId, userId, shop, agora, motivo: falha?.motivo });
    throw falha;
  }

  // 8. Integração + credencial + audit, atómicos e com a mesma guarda (shop
  // livre E membership ainda existente): ou ficam os três, ou nenhum. Reconnect
  // da mesma loja (mesma shop ou outra) substitui a integração e a credencial
  // (credential_revision + 1) e liberta a shop anterior.
  const iso = agora.toISOString();
  const guardaArgs = [storeId, shop, userId, storeId];
  const statements = [
    db.prepare(
      `INSERT INTO integrations (store_id, provider, estado, metadata, atualizado_em)
       SELECT ?, 'shopify', ?, ?, ?
       WHERE ${GUARDA_DO_BATCH}
       ON CONFLICT(store_id, provider) DO UPDATE SET
         estado = excluded.estado,
         metadata = excluded.metadata,
         atualizado_em = excluded.atualizado_em`,
    ).bind(
      storeId, ESTADO_LIGADO, JSON.stringify({ shop, scopes: [SCOPE_SHOPIFY], ligada_em: iso }), iso,
      ...guardaArgs,
    ),
    await credencialStatement(db, keystore, {
      storeId,
      provider: 'shopify',
      valor: JSON.stringify({ ...token, shop }),
      agora,
      guarda: GUARDA_DO_BATCH,
      guardaArgs,
    }),
    registoStatement(db, {
      storeId, ator: userId, acao: 'shopify.ligada', alvo: shop, agora,
      guarda: GUARDA_DO_BATCH, guardaArgs,
    }),
  ];
  // Só a violação do índice da shop é o conflito «shop de outra loja» (o batch
  // já fez rollback inteiro); qualquer outro erro sobe como está (500 genérico)
  // e a mensagem da base de dados nunca vai para a resposta nem para o audit.
  let integracao;
  let credencial;
  try {
    [integracao, credencial] = await db.batch(statements);
  } catch (falha) {
    if (!violouShopUnica(falha)) throw falha;
  }
  if (integracao?.meta.changes !== 1 || credencial?.meta.changes !== 1) {
    // A ordem: a membership primeiro (ver o cabeçalho, passo 8). O batch já não
    // escreveu nada, por isso esta leitura só decide a resposta; sem membership
    // não há audit (registarFalha também está guardada por ela).
    const membro = await db.prepare(`SELECT 1 AS membro ${MEMBERSHIP_DO_FLUXO} LIMIT 1`)
      .bind(userId, storeId).first();
    if (!membro) throw recusa(404, 'Loja não encontrada.', 'membership_revogada');
    await registarFalha(db, {
      storeId, userId, shop, agora, motivo: 'shop_ligada_a_outra_loja',
    });
    throw recusa(409, 'Esta loja Shopify já está ligada a outra loja.', 'shop_ligada_a_outra_loja');
  }

  // 9. De volta ao wizard, sem nada do fluxo no URL.
  return new Response(null, {
    status: 302,
    headers: {
      Location: caminhoDoWizard(storeId),
      'Set-Cookie': apagarCookieState(),
      'Cache-Control': 'no-store',
      'Referrer-Policy': 'no-referrer',
    },
  });
}

// O audit da falha: ação e alvo, e o código do motivo — nunca code, state,
// token, cookie nem hmac. Uma falha do próprio audit não esconde a causa
// original: a resposta continua a ser a recusa sanitizada. O INSERT é guardado
// pela membership: com a membership revogada não fica audit da falha (seria
// rasto numa loja a que o utilizador já não pertence) e o motivo vai só para
// erro.motivo, no log do servidor.
async function registarFalha(db, { storeId, userId, shop, agora, motivo }) {
  try {
    await registar(db, {
      storeId, ator: userId, acao: 'shopify.ligacao_falhada', alvo: shop,
      depois: { motivo: motivo ?? 'desconhecido' }, agora,
      guarda: GUARDA_MEMBERSHIP, guardaArgs: [userId, storeId],
    });
  } catch {
    // sem rasto: não há onde registar o registo
  }
}
