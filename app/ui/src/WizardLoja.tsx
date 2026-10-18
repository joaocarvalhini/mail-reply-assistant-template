// Passo 1 do wizard — «Loja» (BETA-ARCHITECTURE.md §11.1).
//
// A UI responde às três perguntas do passo: onde estou (o passo vem derivado
// do servidor), o que falta (blockers concretos, também do servidor) e o que
// faço agora (uma ação, repetível). Nada de conclusão calculada aqui: o
// `completo` e as listas de blockers são resposta do control plane.
//
// Cada campo pré-preenchido chega `indicado` e tem de ser CONFIRMADO por uma
// pessoa — é a regra do domínio, e é o que fecha o passo.

import { useEffect, useState } from 'react';
import {
  ErroApi, lerWizardLoja, submeterWizardLoja,
  type CampoDoPasso, type EstadoCampo, type Wizard,
} from './api';
import { EstadoDoAssistente } from './EstadoDoAssistente';
import { PainelShopify } from './PainelShopify';

type Respostas = Record<string, { valor: unknown; estado: EstadoCampo }>;

function respostasIniciais(dados: Wizard): Respostas {
  const fora: Respostas = {};
  for (const campo of dados.passo.campos) {
    fora[campo.chave] = { valor: campo.valor ?? '', estado: campo.estado };
  }
  return fora;
}

function Campo({ campo, resposta, aoMudar }: {
  campo: CampoDoPasso;
  resposta: { valor: unknown; estado: EstadoCampo };
  aoMudar: (valor: unknown, estado: EstadoCampo) => void;
}) {
  const id = `campo-${campo.chave}`;
  const texto = resposta.valor == null ? '' : String(resposta.valor);
  // Responder é confirmar: quem escreve no dashboard é a pessoa que confirma.
  const responder = (valor: string) => aoMudar(valor, valor.trim() ? 'confirmado' : 'desconhecido');

  return (
    <div className="campo">
      <label htmlFor={id}>
        {campo.pergunta}
        {campo.critico ? <span className="marca" title="Uma resposta errada faz o assistente afirmar uma política falsa">crítico</span> : null}
      </label>
      {campo.ajuda ? <p className="ajuda">{campo.ajuda}</p> : null}
      {campo.escolhas.length > 0 ? (
        <select id={id} value={texto} onChange={(evento) => responder(evento.target.value)}>
          <option value="">—</option>
          {campo.escolhas.map((escolha) => (
            <option key={escolha} value={escolha}>{escolha}</option>
          ))}
        </select>
      ) : (
        <input
          id={id}
          type={campo.tipo === 'inteiro' || campo.tipo === 'moeda' ? 'number' : 'text'}
          value={texto}
          placeholder={campo.exemplo}
          onChange={(evento) => responder(evento.target.value)}
        />
      )}
      {resposta.estado === 'indicado' ? (
        <p className="por-confirmar">
          Veio do formulário de onboarding{campo.fonte === 'configuracao da equipa' ? ' (configuração da equipa)' : ''}.
          {' '}
          <button type="button" onClick={() => aoMudar(resposta.valor, 'confirmado')}>
            Confirmar
          </button>
        </p>
      ) : null}
    </div>
  );
}

export function WizardLoja({ storeId, aoVoltar }: { storeId: string; aoVoltar: () => void }) {
  const [dados, setDados] = useState<Wizard | null>(null);
  const [respostas, setRespostas] = useState<Respostas>({});
  const [erro, setErro] = useState<string | null>(null);
  const [aGravar, setAGravar] = useState(false);

  useEffect(() => {
    let vivo = true;
    lerWizardLoja(storeId)
      .then((wizard) => {
        if (!vivo) return;
        setDados(wizard);
        setRespostas(respostasIniciais(wizard));
      })
      .catch((falha: ErroApi) => vivo && setErro(falha.message));
    return () => { vivo = false; };
  }, [storeId]);

  if (erro && !dados) return <p className="erro">{erro}</p>;
  if (!dados) return <p>A carregar…</p>;

  const submeter = async (evento: React.FormEvent) => {
    evento.preventDefault();
    setErro(null);
    setAGravar(true);
    try {
      const resultado = await submeterWizardLoja(storeId, dados.revisao_atual, respostas);
      setDados({ ...dados, ...resultado });
    } catch (falha) {
      const apiErro = falha as ErroApi;
      setErro(apiErro.message);
      // Conflito de revisão: outra submissão passou à frente. Recarregar é a
      // ação determinística — não se sobrepõe o que lá está.
      if (apiErro.estado === 409) {
        const fresco = await lerWizardLoja(storeId);
        setDados(fresco);
        setRespostas(respostasIniciais(fresco));
      }
    } finally {
      setAGravar(false);
    }
  };

  const { passo, provisionamento, runtime } = dados;

  return (
    <section>
      <p><button type="button" className="ligacao" onClick={aoVoltar}>← Lojas</button></p>
      <h1>{dados.loja.nome}</h1>
      <p className="subtitulo">
        Passo {passo.passo} de 6 · Loja · revisão {dados.revisao_atual}
      </p>

      <p className={passo.completo ? 'estado feito' : 'estado por-fazer'}>
        {passo.completo
          ? 'Passo concluído.'
          : `Faltam ${passo.bloqueantes_em_falta.length} respostas e ${passo.criticos_por_confirmar.length} confirmações.`}
      </p>

      {provisionamento ? (
        <p className="estado feito">
          Instalação agendada em {new Date(provisionamento.created_at).toLocaleString('pt-PT')}
          {' '}(estado: {provisionamento.estado}).
        </p>
      ) : null}

      {/* Só o que o servidor da loja reportou. Sem relato, diz-se isso — um
          job concluído ou uma revisão gravada são intenção, não realidade. */}
      {runtime ? (
        <p className={runtime.online && runtime.saude === 'ok' ? 'estado feito' : 'estado por-fazer'}>
          Servidor da loja: {runtime.online ? 'a reportar' : 'sem relato recente'}
          {' '}· saúde {runtime.saude} · {runtime.regime}{runtime.dry_run ? ' (sem escrever na caixa)' : ''}
          {' '}· último relato {new Date(runtime.ultima_sincronizacao).toLocaleString('pt-PT')}.
        </p>
      ) : (
        <p className="estado por-fazer">O servidor da loja ainda não reportou o seu estado.</p>
      )}

      <EstadoDoAssistente storeId={storeId} />
      <PainelShopify storeId={storeId} />

      {dados.por_responder.length > 0 ? (
        <details className="por-responder">
          <summary>{dados.por_responder.length} respostas do onboarding que têm de ser reescritas aqui</summary>
          <ul>
            {dados.por_responder.map((entrada) => (
              <li key={entrada.chave}><code>{entrada.chave}</code> — {entrada.motivo}</li>
            ))}
          </ul>
        </details>
      ) : null}

      {erro ? <p className="erro">{erro}</p> : null}

      <form onSubmit={submeter}>
        {passo.campos.map((campo) => (
          <Campo
            key={campo.chave}
            campo={campo}
            resposta={respostas[campo.chave] ?? { valor: '', estado: 'desconhecido' }}
            aoMudar={(valor, estado) => setRespostas((atual) => ({ ...atual, [campo.chave]: { valor, estado } }))}
          />
        ))}
        <button type="submit" disabled={aGravar}>
          {aGravar ? 'A gravar…' : 'Guardar'}
        </button>
      </form>
    </section>
  );
}
