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

// Um erro do servidor que prova que o pedido NÃO foi aceite: 4xx (fechado no
// contrato: 400 corpo/tipo/chave, 404 loja, 409 chave de outro pedido), menos
// 408 e 429, que são «tente mais tarde», não um veredicto. Tudo o resto — rede,
// timeout, 5xx, resposta ilegível — é AMBÍGUO: o Worker pode ter gravado o
// comando antes de a resposta se perder.
export function eDefinitivo(falha: unknown): boolean {
  const estado = (falha as { estado?: unknown } | null)?.estado;
  return typeof estado === 'number' && estado >= 400 && estado < 500
    && estado !== 408 && estado !== 429;
}

// A chave de idempotência do pedido em curso. Uma chave por TENTATIVA LÓGICA
// (loja + tipo): enquanto o resultado for ambíguo, o retry reutiliza-a e o
// control plane — que deriva o id do comando de (loja, chave) — devolve o
// mesmo comando em vez de criar um segundo. Só um desfecho definitivo a
// larga: sucesso (também um replay, que devolve o comando já existente) ou um
// 4xx que prova que nada foi aceite. Mudar de loja ou de tipo é outra intenção.
export class ChaveDoPedido {
  private emCurso: { loja: string; tipo: TipoComando; chave: string } | null = null;
  private readonly gerar: () => string;

  // Sem parameter properties: o `node --test` só remove tipos.
  constructor(gerar: () => string = () => crypto.randomUUID()) {
    this.gerar = gerar;
  }

  para(loja: string, tipo: TipoComando): string {
    if (this.emCurso?.loja !== loja || this.emCurso.tipo !== tipo) {
      this.emCurso = { loja, tipo, chave: this.gerar() };
    }
    return this.emCurso.chave;
  }

  // Corre `enviar` com a chave da tentativa e decide o que fazer com ela.
  async executar<T>(loja: string, tipo: TipoComando, enviar: (chave: string) => Promise<T>): Promise<T> {
    const chave = this.para(loja, tipo);
    try {
      const resposta = await enviar(chave);
      this.emCurso = null;
      return resposta;
    } catch (falha) {
      if (eDefinitivo(falha)) this.emCurso = null;
      throw falha;
    }
  }
}
