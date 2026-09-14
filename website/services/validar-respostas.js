// Validação das respostas onb.* contra o contrato canónico
// (content/onboarding.json), partilhada pelos dois consumidores JavaScript:
// o browser (services/onboarding.js valida antes do POST) e a Function
// (functions/_lib/validar.js valida no POST). Não há terceira cópia das
// regras — o importador Python (admissao/onboarding.py) lê o mesmo contrato.
//
// As mensagens são curtas e escritas para o utilizador: a API devolve-as nos
// 400 de campo e o browser mostra-as junto ao campo. Nunca incluem a chave
// interna (onb.*), valores submetidos nem detalhes de implementação.

export const MAX_POR_TIPO = { texto: 200, texto_longo: 2000, email: 254, url: 200 };

const MENSAGENS = {
  obrigatorio: campo =>
    campo.tipo === 'multipla' ? 'Selecione pelo menos uma opção.'
    : campo.tipo === 'escolha' ? 'Escolha uma opção.'
    : 'Preencha este campo.',
  lista: () => 'Escolha uma das opções apresentadas.',
  opcoes: () => 'Escolha uma das opções apresentadas.',
  numero: () => 'Introduza um número.',
  inteiro: () => 'Introduza um número inteiro.',
  tipo: () => 'O valor deste campo tem de ser texto.',
  tamanho: (campo, limite) => `A resposta excede o tamanho permitido (máximo de ${limite} caracteres).`,
  email: () => 'Introduza um endereço de email válido.',
  url: () => 'Introduza um endereço válido, por exemplo https://exemplo.pt.',
  condicao: () => 'Esta resposta já não se aplica às opções escolhidas.',
};

const falha = (chave, regra, campo, limite) => ({ chave, regra, mensagem: MENSAGENS[regra](campo, limite) });

export function camposDoContrato(contrato) {
  return (contrato?.blocos ?? []).flatMap(bloco => bloco.campos ?? []);
}

// O mesmo teste de _condicao_ativa no Python (admissao/onboarding.py) e de
// matchesCondition no site (services/onboarding.js).
export function condicaoAtiva(condicao, respostas) {
  const atual = respostas[condicao.campo];
  if (atual === undefined || atual === null) return false;
  const esperado = String(condicao.igual ?? '').trim().toLowerCase();
  const valores = Array.isArray(atual) ? atual : [atual];
  return valores.some(v => String(v).trim().toLowerCase() === esperado);
}

// Cada validador devolve { valor } (canonizado, tal como o servidor guarda)
// ou { erro }. As regras nasceram do espelho que a Function corria inline e
// mantêm-se alinhadas com o importador Python (admissao/onboarding.py).
function escolha(valor, campo) {
  if (typeof valor !== 'string') return { erro: falha(campo.chave, 'opcoes', campo) };
  const alvo = valor.trim().toLowerCase();
  for (const opcao of campo.escolhas ?? []) {
    if (opcao.trim().toLowerCase() === alvo) return { valor: opcao };
  }
  return { erro: falha(campo.chave, 'opcoes', campo) };
}

// A gramática partilhada com admissao/onboarding.py (_numero): um número como
// uma pessoa o escreve no formulário — € opcional antes ou depois, vírgula ou
// ponto decimal. Number() sozinho aceitaria "€"→0, "0x10"→16, "1e5" e
// Infinity; nada disso é uma resposta do formulário.
const NUMERO_FORMATO = /^-?([0-9]+([.,][0-9]*)?|[.,][0-9]+)$/;

function numero(valor, campo) {
  let n;
  if (typeof valor === 'boolean') return { erro: falha(campo.chave, 'numero', campo) };
  if (typeof valor === 'number') n = valor;
  else if (typeof valor === 'string') {
    const limpo = valor.trim().replace(/^€\s*/, '').replace(/\s*€$/, '');
    if (!NUMERO_FORMATO.test(limpo)) return { erro: falha(campo.chave, 'numero', campo) };
    n = Number(limpo.replace(',', '.'));
  } else return { erro: falha(campo.chave, 'numero', campo) };
  if (!Number.isFinite(n)) return { erro: falha(campo.chave, 'numero', campo) };
  if (campo.inteiro && n !== Math.trunc(n)) return { erro: falha(campo.chave, 'inteiro', campo) };
  return { valor: n };
}

function texto(valor, campo, max) {
  if (typeof valor !== 'string') return { erro: falha(campo.chave, 'tipo', campo) };
  const limpo = valor.trim();
  if (limpo.length > max) return { erro: falha(campo.chave, 'tamanho', campo, max) };
  return { valor: limpo };
}

function validarValor(campo, valor) {
  switch (campo.tipo) {
    case 'multipla': {
      if (!Array.isArray(valor)) return { erro: falha(campo.chave, 'lista', campo) };
      const canonizadas = [];
      for (const item of valor) {
        const r = escolha(item, campo);
        if (r.erro) return r;
        canonizadas.push(r.valor);
      }
      return { valor: canonizadas };
    }
    case 'escolha':
      return escolha(valor, campo);
    case 'numero':
      return numero(valor, campo);
    case 'texto':
    case 'texto_longo':
      return texto(valor, campo, MAX_POR_TIPO[campo.tipo]);
    case 'email': {
      const r = texto(valor, campo, MAX_POR_TIPO.email);
      if (r.erro) return r;
      const limpo = r.valor.toLowerCase();
      if (!limpo.includes('@') || !limpo.includes('.')) return { erro: falha(campo.chave, 'email', campo) };
      return { valor: limpo };
    }
    case 'url': {
      const r = texto(valor, campo, MAX_POR_TIPO.url);
      if (r.erro) return r;
      if (!/^https?:\/\//i.test(r.valor)) return { erro: falha(campo.chave, 'url', campo) };
      return r;
    }
    default:
      return { erro: falha(campo.chave, 'opcoes', campo) };
  }
}

// Valida o mapa de respostas contra o contrato e devolve SEMPRE as duas
// coisas: os valores limpos/canonizados e a lista de erros por campo
// ({chave, regra, mensagem}). Chaves fora do contrato são ignoradas aqui —
// quem as recusa é o envelope (a Function, antes de chamar isto).
//
// Comportamento partilhado (browser e servidor): respostas vazias são
// retiradas ("", [], null); valores de tipo errado, escolhas fora das
// opções, emails/URLs mal formados e respostas com a condição fechada são
// erros. Com `exigirObrigatorios` (só o browser — o servidor mantém a
// tolerância do importador, que regista omissões em vez de recusar), um
// obrigatório ativo sem resposta válida também é erro.
export function analisarRespostas(respostas, contrato, { exigirObrigatorios = false } = {}) {
  const campos = camposDoContrato(contrato);
  const porChave = new Map(campos.map(campo => [campo.chave, campo]));
  const limpas = {};
  const erros = [];
  for (const [chave, valor] of Object.entries(respostas ?? {})) {
    const campo = porChave.get(chave);
    if (!campo) continue;
    if (valor === null || valor === undefined) continue;
    if (typeof valor === 'string' && !valor.trim()) continue;
    if (Array.isArray(valor) && !valor.length) continue;
    const r = validarValor(campo, valor);
    if (r.erro) erros.push(r.erro);
    else limpas[chave] = r.valor;
  }
  for (const campo of campos) {
    if (campo.condicao && campo.chave in limpas && !condicaoAtiva(campo.condicao, limpas))
      erros.push(falha(campo.chave, 'condicao', campo));
  }
  if (exigirObrigatorios) {
    for (const campo of campos) {
      if (!campo.obrigatorio) continue;
      if (campo.chave in limpas) continue;
      if (erros.some(erro => erro.chave === campo.chave)) continue;
      if (campo.condicao && !condicaoAtiva(campo.condicao, limpas)) continue;
      erros.push(falha(campo.chave, 'obrigatorio', campo));
    }
  }
  return { limpas, erros };
}
