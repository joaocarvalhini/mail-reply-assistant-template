// A entrada pelo «App URL» da Shopify (BETA-ARCHITECTURE.md §7.3 e §11.1,
// passo 3, MRA-07).
//
// O lojista parte da superfície Shopify, que abre `https://app.<dominio>/?shop=…
// &hmac=…&timestamp=…&host=…` no browser dele. A shop NUNCA é digitada. A SPA só
// encaminha: leva o utilizador autenticado para a rota de instalação da SUA loja
// (`/api/lojas/<id>/shopify/instalar`), com a query reencaminhada TAL E QUAL —
// byte a byte, sem reordenar, descodificar nem reescrever, porque o `hmac` é
// sobre ela. Quem valida tudo (hmac, frescura, shop canónica, membership) é o
// servidor; nada aqui decide segurança.
//
// Duas regras que este módulo fixa:
//   - o id da loja que vai no URL vem SÓ da resposta do servidor (`/api/lojas`),
//     nunca do URL de entrada;
//   - a query nunca é refletida: nenhuma decisão a devolve, exceto o `url` do
//     redirecionamento, e nada aqui escreve em logs.
//
// Módulo puro, sem DOM: corre em `node --test` (type stripping), por isso só
// importa tipos.

import type { Loja } from './api';

export const TITULO_ESCOLHA = 'A que loja ligar esta Shopify?';

export const MENSAGEM_SEM_LOJAS =
  'Esta conta ainda não tem nenhuma loja. Precisa primeiro de um convite: abra o link do convite que recebeu por email e depois volte a abrir a app a partir da Shopify.';

// A query de instalação, crua e sem o `?`, ou null. Só no pathname `/` e só
// quando `shop` e `hmac` existem e não são vazios; sem `hmac` não se aciona nada.
export function queryDeInstalacao(pathname: string, search: string): string | null {
  if (pathname !== '/' || !search.startsWith('?')) return null;
  const crua = search.slice(1);
  const parametros = new URLSearchParams(crua);
  if (!parametros.get('shop') || !parametros.get('hmac')) return null;
  return crua;
}

// O URL da rota de instalação da loja `storeId`: o id codificado e a query
// exatamente como chegou.
export function urlDeInstalacao(storeId: string, query: string): string {
  return `/api/lojas/${encodeURIComponent(storeId)}/shopify/instalar?${query}`;
}

export type DecisaoDeEntrada =
  | { tipo: 'sem-lojas' }
  | { tipo: 'redirecionar'; url: string }
  | { tipo: 'escolher'; lojas: { id: string; nome: string }[] };

// O que fazer com as lojas que o SERVIDOR devolveu: nenhuma → pedir o convite;
// uma → seguir; várias → perguntar (a escolha é do utilizador, e só então se
// constrói o URL). A decisão `escolher` não leva a query.
export function decidirEntrada(lojas: readonly Loja[], query: string): DecisaoDeEntrada {
  const [primeira, ...resto] = lojas;
  if (!primeira) return { tipo: 'sem-lojas' };
  if (resto.length === 0) return { tipo: 'redirecionar', url: urlDeInstalacao(primeira.id, query) };
  return { tipo: 'escolher', lojas: lojas.map(({ id, nome }) => ({ id, nome })) };
}
