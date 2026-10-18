// Onde o wizard de uma loja vive no browser: `/lojas/<id>` (MRA-04).
//
// É o destino fixo do 302 do callback Shopify (`caminhoDoWizard`, em
// app/src/shopify-callback.js): o lojista volta da Shopify a este caminho e a
// SPA abre o wizard da loja. O id que sai daqui só escolhe QUE wizard pedir —
// quem decide se o utilizador pode ver essa loja é o servidor, pela membership,
// no GET do próprio wizard. Um id forjado no URL dá o mesmo 404 de uma loja
// inexistente.

const PREFIXO = '/lojas/';

// O id da loja no pathname, ou null. Aceita só `/lojas/<segmento>` (com `/`
// final opcional): nada de caminhos mais fundos, nem do vizinho `/lojas` ou
// `/lojasx/…`. O segmento vem com percent-encoding (encodeURIComponent no
// servidor); um segmento malformado, ou que decodifique para vazio, é null.
export function lojaDaRota(pathname: string): string | null {
  if (!pathname.startsWith(PREFIXO)) return null;
  const resto = pathname.slice(PREFIXO.length);
  const segmento = resto.endsWith('/') ? resto.slice(0, -1) : resto;
  if (segmento === '' || segmento.includes('/')) return null;
  try {
    const id = decodeURIComponent(segmento);
    return id === '' ? null : id;
  } catch {
    return null;
  }
}
