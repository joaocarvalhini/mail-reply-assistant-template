// Wizard de instalação, passo 1 «Loja» (BETA-ARCHITECTURE.md §11.1).
//
// **Nenhum estado do passo é gravado como flag.** O estado é sempre derivado
// da desired config da loja contra a tabela de campos projetada. O que a
// `stores.wizard_ultimo_passo_visto` guarda é onde o browser ia — UX, sem
// autoridade nenhuma sobre conclusão.
//
// Fonte de verdade do passo 1: desired config + `admissao/campos.py`
// (bloqueantes), pela projeção `app/content/campos.json`. As duas regras de
// conclusão são as do domínio Python, aplicadas aos mesmos dados:
//
//   bloqueantes respondidos   admissao/validacao.em_falta_bloqueante(): todo
//                             o BLOQUEANTES tem valor utilizável;
//   críticos confirmados      admissao/validacao.criticos_por_confirmar():
//                             nenhum campo crítico APLICÁVEL está apenas
//                             `indicado`. Indicado chega para pré-visualizar;
//                             para produção tem de haver alguém que confirmou.
//
// Um campo crítico ainda `desconhecido` não bloqueia o passo — é o que a
// função Python faz, e não se inventa aqui uma regra mais apertada: o que
// falta responder é trabalho do passo 4, não deste.
//
// M1 implementa só o passo 1. Os passos 2–6 têm fontes de verdade que ainda
// não existem (integrações, replay, ativação) e não se simulam.

import campos from '../content/campos.json' with { type: 'json' };
import { ErroHttp } from './http.js';

export const VERSAO_CAMPOS = campos.versao;
export const PASSO_LOJA = 1;

// admissao/campos.py: ESTADOS e ESTADOS_UTILIZAVEIS. Só `indicado` e
// `confirmado` produzem output; `desconhecido` continua desconhecido.
export const ESTADOS = Object.freeze(['desconhecido', 'indicado', 'confirmado', 'nao_aplicavel']);
export const ESTADOS_UTILIZAVEIS = Object.freeze(['indicado', 'confirmado']);
export const ESTADO_DE_PRODUCAO = 'confirmado';

const POR_CHAVE = new Map(campos.campos.map((c) => [c.chave, c]));

export const campoDe = (chave) => POR_CHAVE.get(chave) ?? null;

function valorUtilizavel(entrada) {
  if (!entrada || !ESTADOS_UTILIZAVEIS.includes(entrada.estado)) return undefined;
  const { valor } = entrada;
  if (valor === undefined || valor === null || valor === '') return undefined;
  return valor;
}

// Os valores utilizáveis da desired config, como `Ficha.utilizaveis()`.
export function utilizaveis(payload) {
  const fora = {};
  for (const [chave, entrada] of Object.entries(payload?.campos ?? {})) {
    const valor = valorUtilizavel(entrada);
    if (valor !== undefined) fora[chave] = valor;
  }
  return fora;
}

// admissao/campos.Condicao.ativa(): verdadeira quando a pergunta deve ser
// feita. Uma porta por responder deixa o campo condicional inativo — não se
// pergunta pelas ilhas antes de saber se a loja envia para as ilhas.
//
// Os dez campos que servem de porta são todos `sim_nao` ou `escolha`; um valor
// que não seja escalar não ativa nada, em vez de ser convertido a texto por
// regras que os dois lados não partilham.
export function condicaoAtiva(condicao, valores) {
  if (!condicao) return true;
  const atual = valores[condicao.campo];
  if (atual === undefined || atual === null) return false;
  if (typeof atual === 'object') return false;
  const texto = String(atual).trim().toLowerCase();
  if (condicao.igual !== null && condicao.igual !== undefined) {
    const esperados = Array.isArray(condicao.igual) ? condicao.igual : [condicao.igual];
    return esperados.map((e) => String(e).toLowerCase()).includes(texto);
  }
  if (condicao.diferente !== null && condicao.diferente !== undefined) {
    return texto !== String(condicao.diferente).toLowerCase();
  }
  return true;
}

export const campoAplicavel = (campo, valores) => condicaoAtiva(campo.condicao, valores);

// admissao/validacao.em_falta_bloqueante().
export function bloqueantesEmFalta(payload) {
  const valores = utilizaveis(payload);
  return campos.bloqueantes.filter((chave) => valores[chave] === undefined);
}

// admissao/validacao.criticos_por_confirmar(): críticos aplicáveis que estão
// só indicados.
export function criticosPorConfirmar(payload) {
  const valores = utilizaveis(payload);
  const estados = payload?.campos ?? {};
  return campos.campos
    .filter((c) => c.critico
      && campoAplicavel(c, valores)
      && estados[c.chave]?.estado === 'indicado')
    .map((c) => c.chave);
}

// O conjunto que o passo 1 apresenta: os bloqueantes, mais os críticos que
// estão por confirmar. É exatamente o que é preciso para o passo fechar —
// derivado, nunca uma lista escrita à mão.
export function campoDoPasso1(payload) {
  const chaves = new Set([...campos.bloqueantes, ...criticosPorConfirmar(payload)]);
  return campos.campos.filter((c) => chaves.has(c.chave));
}

// O estado do passo, para a UI responder às três perguntas de §11.1: onde
// estou, o que falta, o que faço agora.
export function estadoDoPasso1(payload) {
  const emFalta = bloqueantesEmFalta(payload);
  const porConfirmar = criticosPorConfirmar(payload);
  return {
    passo: PASSO_LOJA,
    versao_campos: VERSAO_CAMPOS,
    completo: emFalta.length === 0 && porConfirmar.length === 0,
    bloqueantes_em_falta: emFalta,
    criticos_por_confirmar: porConfirmar,
    campos: campoDoPasso1(payload).map((c) => ({
      ...c, valor: payload?.campos?.[c.chave]?.valor ?? null,
      estado: payload?.campos?.[c.chave]?.estado ?? 'desconhecido',
      fonte: payload?.campos?.[c.chave]?.fonte ?? null,
    })),
  };
}

// Valida a submissão do browser antes de ela virar revisão. O dashboard não
// inventa campos: uma chave fora da tabela projetada é recusada, e um estado
// fora do vocabulário também.
export function validarPayload(payload) {
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
    throw new ErroHttp(400, 'Configuração inválida.');
  }
  const entradas = payload.campos;
  if (!entradas || typeof entradas !== 'object' || Array.isArray(entradas)) {
    throw new ErroHttp(400, 'Configuração inválida.');
  }
  const limpo = {};
  for (const [chave, entrada] of Object.entries(entradas)) {
    const campo = POR_CHAVE.get(chave);
    if (!campo) throw new ErroHttp(400, `Campo desconhecido: ${chave}.`);
    if (campo.derivado) throw new ErroHttp(400, `Campo derivado não se responde: ${chave}.`);
    if (!entrada || typeof entrada !== 'object' || Array.isArray(entrada)) {
      throw new ErroHttp(400, `Resposta inválida em ${chave}.`);
    }
    if (!ESTADOS.includes(entrada.estado)) {
      throw new ErroHttp(400, `Estado inválido em ${chave}.`);
    }
    if (campo.escolhas.length > 0 && ESTADOS_UTILIZAVEIS.includes(entrada.estado)) {
      const valores = Array.isArray(entrada.valor) ? entrada.valor : [entrada.valor];
      for (const valor of valores) {
        if (!campo.escolhas.includes(valor)) {
          throw new ErroHttp(400, `Resposta fora das escolhas em ${chave}.`);
        }
      }
    }
    limpo[chave] = {
      valor: entrada.valor ?? null,
      estado: entrada.estado,
      fonte: typeof entrada.fonte === 'string' ? entrada.fonte : null,
    };
  }
  return { campos: limpo };
}
