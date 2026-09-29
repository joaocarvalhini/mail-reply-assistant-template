// O que a visão geral mostra sobre a pausa (M2-F), derivado — nunca uma flag
// gravada nem otimista (BETA-ARCHITECTURE.md §3.2, §11.5).
//
// Duas fontes, que nunca se confundem:
//
//   - `runtime.pausada` — o que o SERVIDOR DA LOJA reportou ter no disco. É a
//     única resposta a «a loja está pausada?» e é a única coisa que decide
//     que botão aparece;
//   - o último comando — o estado do PEDIDO (a caminho, falhou, expirou).
//     Nunca diz que a loja está pausada: um `pausar` concluído com o relato
//     ainda antigo mostra «a aguardar o relato», não «pausada».
//
// Sem React, para se testar com `node --test` (tests/pausa.test.ts).

import type { Comando, Runtime, TipoComando } from './api';

export type SituacaoDaPausa = 'sem-relato' | 'desconhecida' | 'ativa' | 'pausada';

export interface VistaDaPausa {
  situacao: SituacaoDaPausa;
  // A ação disponível, pelo estado REAL; null enquanto não há estado real
  // ou enquanto se aguarda um pedido (FIFO: não se empilham pedidos).
  acao: TipoComando | null;
  pedido: Comando | null;
  // Um pedido ainda não tem resposta final visível: vale a pena voltar a ler.
  aguardar: boolean;
}

const EM_VOO = new Set(['pending', 'running']);

export function vistaDaPausa(runtime: Runtime | null, comandos: Comando[]): VistaDaPausa {
  const pedido = comandos[0] ?? null;
  const situacao: SituacaoDaPausa = runtime === null
    ? 'sem-relato'
    : runtime.pausada === null ? 'desconhecida' : runtime.pausada ? 'pausada' : 'ativa';

  const emVoo = pedido !== null && EM_VOO.has(pedido.estado);
  // Concluído no servidor, mas o relato que temos é anterior ao fim do
  // comando: a confirmação do estado real ainda não chegou.
  const relatoPorChegar = pedido !== null && pedido.estado === 'succeeded'
    && runtime !== null && pedido.terminado_em !== null
    && Date.parse(runtime.ultima_sincronizacao) < Date.parse(pedido.terminado_em);

  const aguardar = emVoo || relatoPorChegar;
  let acao: TipoComando | null = null;
  if (!aguardar && situacao === 'ativa') acao = 'pausar';
  if (!aguardar && situacao === 'pausada') acao = 'retomar';

  return { situacao, acao, pedido, aguardar };
}

const NOMES: Record<TipoComando, string> = { pausar: 'pausa', retomar: 'retoma' };

// Uma frase sobre o último pedido, ou null quando não há nada a dizer.
export function fraseDoPedido(vista: VistaDaPausa): string | null {
  const { pedido } = vista;
  if (!pedido) return null;
  const nome = NOMES[pedido.tipo];
  switch (pedido.estado) {
    case 'pending':
      return `Pedido de ${nome} enviado — à espera do servidor da loja.`;
    case 'running':
      return `O servidor da loja está a aplicar o pedido de ${nome}.`;
    case 'succeeded':
      return vista.aguardar
        ? `Pedido de ${nome} aplicado — à espera do relato do servidor da loja.`
        : null;
    case 'failed':
      return `O pedido de ${nome} falhou${pedido.erro ? `: ${pedido.erro}` : ''}. Pode pedir outra vez.`;
    case 'expired':
      return `O pedido de ${nome} expirou sem chegar ao servidor da loja. Pode pedir outra vez.`;
    default:
      return null;
  }
}

// A chave de idempotência do pedido em curso. Uma chave por INTENÇÃO: um
// retry do mesmo pedido (a resposta perdeu-se na rede) reutiliza-a, e o
// control plane devolve o mesmo comando em vez de criar um segundo. Muda
// quando o pedido é resolvido (o servidor respondeu) ou muda o tipo.
export class ChaveDoPedido {
  private emCurso: { tipo: TipoComando; chave: string } | null = null;
  private readonly gerar: () => string;

  // Sem parameter properties: o `node --test` só remove tipos.
  constructor(gerar: () => string = () => crypto.randomUUID()) {
    this.gerar = gerar;
  }

  para(tipo: TipoComando): string {
    if (this.emCurso?.tipo !== tipo) this.emCurso = { tipo, chave: this.gerar() };
    return this.emCurso.chave;
  }

  // O servidor respondeu (sucesso ou 4xx/5xx): a intenção está resolvida.
  resolver(): void {
    this.emCurso = null;
  }
}
