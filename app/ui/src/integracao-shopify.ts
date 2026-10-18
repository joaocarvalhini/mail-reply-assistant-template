// O que o painel «Shopify» do wizard mostra (passo 3, BETA-ARCHITECTURE.md
// §11.1, MRA-07): o texto e a ação seguinte para cada estado que o servidor
// deriva (`GET /api/lojas/<id>/integracoes`).
//
// O estado vem sempre do servidor; aqui só se traduz em palavras. Nenhum texto
// pede nem constrói a shop: a ligação começa sempre na Shopify (a app é
// instalada a partir de lá e abre o «App URL»), e a única shop que se mostra é
// a que o servidor devolveu. `ligado` NÃO diz que o token foi verificado — a
// leitura de teste é de outra tarefa, e a nota di-lo.

import type { IntegracaoShopify } from './api';

export interface VistaDaShopify {
  ligado: boolean;
  frase: string;
  nota: string | null;
  acao: string | null;
  desde: string | null;
}

const INSTALAR_DA_SHOPIFY =
  'Na administração da sua loja Shopify, abra Apps e instale a app Mail Reply Assistant. Quando terminar, volte a esta página.';
const REINSTALAR_DA_SHOPIFY =
  'Na administração da sua loja Shopify, abra Apps e instale a app Mail Reply Assistant outra vez. Quando terminar, volte a esta página.';

export const NOTA_TOKEN_NAO_VERIFICADO =
  'O token ainda não foi verificado: a leitura de teste chega numa fase seguinte.';

export function vistaDaShopify(integracao: IntegracaoShopify): VistaDaShopify {
  const { shop, ligada_em: ligadaEm } = integracao;
  switch (integracao.estado) {
    case 'ligado':
      return {
        ligado: true,
        frase: shop ? `Ligado a ${shop}.` : 'Ligado à Shopify.',
        nota: NOTA_TOKEN_NAO_VERIFICADO,
        acao: null,
        desde: ligadaEm ?? null,
      };
    case 'reconnect_required':
      return {
        ligado: false,
        frase: `A ligação à Shopify perdeu-se${shop ? ` (${shop})` : ''} e é preciso voltar a ligá-la.`,
        nota: null,
        acao: REINSTALAR_DA_SHOPIFY,
        desde: null,
      };
    case 'desligado':
      return {
        ligado: false,
        frase: 'A app foi desinstalada na Shopify e a ligação foi desfeita.',
        nota: null,
        acao: REINSTALAR_DA_SHOPIFY,
        desde: null,
      };
    default:
      // `nao_ligado` e qualquer valor fora do contrato: tratados como não ligado.
      return {
        ligado: false,
        frase: 'A Shopify ainda não está ligada a esta loja.',
        nota: null,
        acao: INSTALAR_DA_SHOPIFY,
        desde: null,
      };
  }
}
