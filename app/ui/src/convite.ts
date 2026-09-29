// Onde vive o token do convite no browser (BETA-ARCHITECTURE.md §7.1).
//
// O token viaja no FRAGMENTO do link — `/claim#<token>` — e não no caminho.
// Um `/claim/<token>` é enviado ao servidor em cada pedido: chega ao redirect
// do Cloudflare Access (como `redirect_url`), aos logs de pedidos, ao audit do
// Access e ao `Referer` dos subrecursos same-origin, tudo antes de existir
// JavaScript nosso. O fragmento não é enviado em pedido HTTP nenhum.
//
// A garantia é exatamente esta, e não mais do que isto: **o token nunca
// aparece no request target, no pathname, na query string nem no Referer
// enviados ao servidor**. Durante os redirects do login do Access o browser
// pode herdar o fragmento para o URL de `<team>.cloudflareaccess.com` — fica
// no `location.hash` dessa página e no histórico do browser, sem ser enviado.
// É risco residual aceite da beta; não foi observado no smoke de E3
// (2026-09-21).
//
// Não há compatibilidade com o formato antigo: `/claim/<token>` não extrai
// token nenhum. Não existem convites emitidos em produção.

export const ROTA_CONVITE = '/claim';

// A rota do convite é `/claim` exatamente. `/claim/<token>` não é rota de
// convite — cai na lista, e o token que lá viesse nunca é lido.
export function rotaDeConvite(pathname: string): boolean {
  return pathname === ROTA_CONVITE || pathname === `${ROTA_CONVITE}/`;
}

// A forma exata que `gerarTokenClaim()` (app/src/claims.js) produz: 32 bytes
// de CSPRNG em base64url, sem padding — 43 caracteres de [A-Za-z0-9_-]. O
// teste do lado do servidor (`tests/claims.test.js`) afirma a mesma forma, para
// as duas pontas não poderem divergir em silêncio.
const TOKEN_CANONICO = /^[A-Za-z0-9_-]{43}$/;

// O token, só do fragmento e só na forma canónica. A query string nunca é
// origem de token: também ela é enviada ao servidor.
//
// Tira-se exatamente o primeiro `#` e valida-se o que sobra. **Sem
// normalização**: nem `decodeURIComponent`, nem `trim`. Um segredo opaco tem
// uma representação e uma só — aceitar `%61bc` como `abc`, ou aparar espaços,
// era transformar input inválido em token válido e dar ao mesmo convite várias
// formas de viajar. O que não é canónico é convite inválido, e o servidor
// nunca chega a ser chamado.
export function tokenDoConvite(hash: string): string | null {
  if (!hash.startsWith('#')) return null;
  const token = hash.slice(1);
  return TOKEN_CANONICO.test(token) ? token : null;
}
