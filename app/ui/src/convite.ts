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
// É risco residual aceite da beta, e o smoke de E3 observa-o.
//
// Não há compatibilidade com o formato antigo: `/claim/<token>` não extrai
// token nenhum. Não existem convites emitidos em produção.

export const ROTA_CONVITE = '/claim';

// A rota do convite é `/claim` exatamente. `/claim/<token>` não é rota de
// convite — cai na lista, e o token que lá viesse nunca é lido.
export function rotaDeConvite(pathname: string): boolean {
  return pathname === ROTA_CONVITE || pathname === `${ROTA_CONVITE}/`;
}

// O token, só do fragmento. A query string nunca é origem de token: também
// ela é enviada ao servidor.
export function tokenDoConvite(hash: string): string | null {
  if (!hash.startsWith('#')) return null;
  const bruto = hash.slice(1);
  if (!bruto) return null;
  let token: string;
  try {
    token = decodeURIComponent(bruto);
  } catch {
    // Fragmento malformado (`%zz`) é convite inválido, não exceção na app.
    return null;
  }
  return token.trim() || null;
}
