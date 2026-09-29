// Visão geral · o assistente: pausar e retomar (M2-F, FIRST VERTICAL SLICE,
// BETA-ARCHITECTURE.md §11.5).
//
// O que se mostra vem de `src/pausa.ts`: o estado da loja é o que o servidor
// dela reportou, e o botão disponível deriva só dele. O pedido aparece à
// parte, como pedido. Enquanto um pedido não tem resposta final visível, a
// vista volta a ler o control plane de poucos em poucos segundos.

import { useCallback, useEffect, useRef, useState } from 'react';
import { lerComandos, pedirComando, type TipoComando, type VisaoComandos } from './api';
import { ChaveDoPedido, fraseDoPedido, vistaDaPausa } from './pausa';

const INTERVALO_MS = 5_000;

const SITUACOES = {
  'sem-relato': 'O servidor da loja ainda não reportou o seu estado.',
  desconhecida: 'O servidor da loja ainda não reporta se está pausado.',
  ativa: 'O assistente está ativo — confirmado pelo servidor da loja.',
  pausada: 'O assistente está pausado — confirmado pelo servidor da loja. Nenhuma passagem corre até retomar.',
} as const;

export function EstadoDoAssistente({ storeId }: { storeId: string }) {
  const [dados, setDados] = useState<VisaoComandos | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [aEnviar, setAEnviar] = useState(false);
  // Um retry depois de uma resposta ambígua (rede, timeout, 5xx) reutiliza a
  // chave, e o control plane devolve o mesmo comando (src/pausa.ts).
  const chaves = useRef(new ChaveDoPedido());

  const carregar = useCallback(async () => {
    try {
      setDados(await lerComandos(storeId));
    } catch (falha) {
      setErro((falha as Error).message);
    }
  }, [storeId]);

  useEffect(() => { void carregar(); }, [carregar]);

  const vista = dados ? vistaDaPausa(dados.runtime, dados.comandos) : null;
  const aguardar = vista?.aguardar ?? false;
  useEffect(() => {
    if (!aguardar) return undefined;
    const relogio = setInterval(() => { void carregar(); }, INTERVALO_MS);
    return () => clearInterval(relogio);
  }, [aguardar, carregar]);

  if (!vista) return erro ? <p className="erro">{erro}</p> : null;

  const pedir = async (tipo: TipoComando) => {
    setErro(null);
    setAEnviar(true);
    try {
      await chaves.current.executar(storeId, tipo, (chave) => pedirComando(storeId, tipo, chave));
    } catch (falha) {
      setErro((falha as Error).message);
    } finally {
      setAEnviar(false);
      await carregar();
    }
  };

  const frase = fraseDoPedido(vista);
  const { acao } = vista;
  const runtime = dados?.runtime ?? null;

  return (
    <section className="assistente" aria-labelledby="titulo-assistente">
      <h2 id="titulo-assistente">Assistente</h2>
      <p className={vista.situacao === 'ativa' ? 'estado feito' : 'estado por-fazer'}>
        {SITUACOES[vista.situacao]}
        {runtime && !runtime.online ? ' Sem relato recente: um pedido fica à espera do servidor.' : null}
      </p>
      {frase ? <p className="pedido" role="status">{frase}</p> : null}
      {erro ? <p className="erro">{erro}</p> : null}
      {acao ? (
        <button type="button" className="acao" disabled={aEnviar} onClick={() => { void pedir(acao); }}>
          {aEnviar ? 'A enviar…' : acao === 'pausar' ? 'Pausar o assistente' : 'Retomar o assistente'}
        </button>
      ) : null}
    </section>
  );
}
