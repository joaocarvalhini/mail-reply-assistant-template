// O estado da integração Shopify de uma loja (GET /api/lojas/:id/integracoes;
// BETA-ARCHITECTURE.md §7.3 e §11.1, passo 3, MRA-07): o que o painel do wizard
// mostra e a ação que se segue. É uma leitura DERIVADA e sanitizada — nunca uma
// linha da base devolvida tal como está.
//
// A D1 só é lida por três colunas: `estado`, `$.shop` e `$.ligada_em` do
// metadata. Nunca se lê store_credentials (tokens, ciphertext, ids de
// credencial) nem o metadata inteiro (scopes, `refresh_em_curso` — o lease do
// refresh —, `shop_desligada`). O que se devolve em cada estado:
//
//   nao_ligado          { estado }                 sem linha, ou estado que o código não grava
//   ligado              { estado, shop?, ligada_em? }
//   reconnect_required  { estado, shop?, ligada_em? }  o refresh token foi recusado
//   desligado           { estado }                 a app foi desinstalada: a shop deixa de se mostrar
//
// `shop` e `ligada_em` só entram quando têm a forma válida (a shop canónica, o
// instante ISO canónico) e nunca como undefined/null: um metadata estragado dá
// um estado sem eles, não uma resposta com lixo. `ligado` quer dizer «a app foi
// instalada e há um token guardado», não «o token foi verificado».

import { canonicalizarShop } from './shopify-oauth.js';
import { ESTADO_LIGADO } from './shopify-callback.js';
import { ESTADO_RECONNECT } from './credenciais.js';
import { ESTADO_DESLIGADO } from './shopify-webhooks.js';

export const ESTADO_NAO_LIGADO = 'nao_ligado';

// `json_valid` guarda o json_extract, por defesa: um metadata que não seja JSON
// daria erro de SQL (500) em vez de um estado sem shop. (O índice da migration
// 0008 já o impede nas linhas shopify.)
const LER_SHOPIFY = `SELECT estado,
       CASE WHEN json_valid(metadata) THEN json_extract(metadata, '$.shop') END AS shop,
       CASE WHEN json_valid(metadata) THEN json_extract(metadata, '$.ligada_em') END AS ligada_em
     FROM integrations WHERE store_id = ? AND provider = 'shopify'`;

function eInstanteCanonico(valor) {
  if (typeof valor !== 'string') return false;
  const ms = Date.parse(valor);
  return !Number.isNaN(ms) && new Date(ms).toISOString() === valor;
}

export async function estadoDaShopify(db, storeId) {
  const linha = await db.prepare(LER_SHOPIFY).bind(storeId).first();
  if (!linha) return { estado: ESTADO_NAO_LIGADO };
  if (linha.estado === ESTADO_DESLIGADO) return { estado: ESTADO_DESLIGADO };
  if (linha.estado !== ESTADO_LIGADO && linha.estado !== ESTADO_RECONNECT) {
    return { estado: ESTADO_NAO_LIGADO };
  }
  const resposta = { estado: linha.estado };
  if (typeof linha.shop === 'string' && canonicalizarShop(linha.shop) === linha.shop) {
    resposta.shop = linha.shop;
  }
  if (eInstanteCanonico(linha.ligada_em)) resposta.ligada_em = linha.ligada_em;
  return resposta;
}
