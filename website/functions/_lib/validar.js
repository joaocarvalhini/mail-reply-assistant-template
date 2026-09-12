// Validação server-side do intake, independente do browser. É o espelho em
// JavaScript das duas fontes canónicas:
//
//   lead       — website/services/leads.js (CONTACT_FIELDS + qualificação)
//   onboarding — admissao/onboarding.py (validar_respostas) contra o contrato
//                canónico website/content/onboarding.json, o mesmo que o
//                importador Python lê. Não há terceiro contrato.
//
// Nada daqui regista payloads: as mensagens de erro nunca incluem valores do
// corpo do pedido.
import contratoOnboarding from '../../content/onboarding.json' with { type: 'json' };

export class ErroValidacao extends Error {
  constructor(mensagem) {
    super(mensagem);
    this.name = 'ErroValidacao';
  }
}

// ── Lead ────────────────────────────────────────────────────────────────────

const CONTACTO = {
  name: { obrigatorio: true, max: 100 },
  email: { obrigatorio: true, max: 254, padrao: /^\S+@\S+\.\S+$/ },
  website: { obrigatorio: true, max: 200 },
  message: { obrigatorio: false, max: 2000 },
};
// `empresa` é o honeypot: existe no HTML escondido e tem de vir vazio. Quem o
// preenche é um bot — e nada é persistido.
const CHAVES_LEAD = new Set([...Object.keys(CONTACTO), 'qualificacao', 'empresa']);
const MAX_QUALIFICACAO = 50;

export function validarLead(body) {
  if (!body || typeof body !== 'object' || Array.isArray(body))
    throw new ErroValidacao('O pedido não é válido.');
  if (Object.keys(body).some(chave => !CHAVES_LEAD.has(chave)))
    throw new ErroValidacao('O pedido traz campos que não pertencem ao formulário.');

  const lead = {};
  for (const [chave, regra] of Object.entries(CONTACTO)) {
    const bruto = body[chave];
    if (bruto !== undefined && bruto !== null && typeof bruto !== 'string')
      throw new ErroValidacao('O pedido não é válido.');
    const valor = String(bruto ?? '').trim();
    if (regra.obrigatorio && !valor)
      throw new ErroValidacao('Faltam campos obrigatórios.');
    if (valor.length > regra.max)
      throw new ErroValidacao('Um dos campos excede o tamanho permitido.');
    if (regra.padrao && valor && !regra.padrao.test(valor))
      throw new ErroValidacao('O email não é válido.');
    lead[chave] = valor;
  }

  if (body.qualificacao !== undefined && body.qualificacao !== null) {
    if (typeof body.qualificacao !== 'object' || Array.isArray(body.qualificacao))
      throw new ErroValidacao('A qualificação não é válida.');
    const entradas = Object.entries(body.qualificacao);
    if (entradas.length > MAX_QUALIFICACAO)
      throw new ErroValidacao('A qualificação excede o permitido.');
    const qualificacao = {};
    for (const [pergunta, resposta] of entradas) {
      if (typeof resposta !== 'string') throw new ErroValidacao('A qualificação não é válida.');
      const p = pergunta.trim(), r = resposta.trim();
      if (!p || !r) continue;
      if (p.length > 300 || r.length > 2000)
        throw new ErroValidacao('Uma das respostas excede o tamanho permitido.');
      qualificacao[p] = r;
    }
    if (Object.keys(qualificacao).length) lead.qualificacao = qualificacao;
  }

  return { lead, spam: typeof body.empresa === 'string' && body.empresa.trim() !== '' };
}

// ── Onboarding ──────────────────────────────────────────────────────────────
//
// O espelho de validar_respostas (admissao/onboarding.py): chaves fora do
// contrato — é aí que morre um segredo escrito à mão, como ANTHROPIC_API_KEY
// —, tipos errados, escolhas fora das opções e respostas com a condição
// fechada recusam o pedido inteiro. Respostas vazias são retiradas, tal como
// o Python faz. O resultado é exatamente `{contrato, respostas}` — o payload
// que criar_loja.py --importar lê.

const CAMPOS = contratoOnboarding.blocos.flatMap(bloco => bloco.campos ?? []);
const POR_CHAVE = new Map(CAMPOS.map(campo => [campo.chave, campo]));
const MAX_POR_TIPO = { texto: 200, texto_longo: 2000, email: 254, url: 200 };

function escolha(valor, campo) {
  if (typeof valor !== 'string') throw new ErroValidacao(`${campo.chave}: tipo inválido.`);
  const alvo = valor.trim().toLowerCase();
  for (const opcao of campo.escolhas ?? []) {
    if (opcao.trim().toLowerCase() === alvo) return opcao;
  }
  throw new ErroValidacao(`${campo.chave}: valor fora das opções.`);
}

function numero(valor, campo) {
  if (typeof valor === 'boolean') throw new ErroValidacao(`${campo.chave}: esperava um número.`);
  let n;
  if (typeof valor === 'number') n = valor;
  else if (typeof valor === 'string') {
    n = Number(valor.trim().replace(',', '.').replace('€', ''));
    if (!Number.isFinite(n)) throw new ErroValidacao(`${campo.chave}: esperava um número.`);
  } else throw new ErroValidacao(`${campo.chave}: esperava um número.`);
  if (campo.inteiro && n !== Math.trunc(n))
    throw new ErroValidacao(`${campo.chave}: esperava um inteiro.`);
  return n;
}

function texto(valor, campo, max) {
  if (typeof valor !== 'string') throw new ErroValidacao(`${campo.chave}: esperava texto.`);
  const limpo = valor.trim();
  if (limpo.length > max) throw new ErroValidacao(`${campo.chave}: excede o tamanho permitido.`);
  return limpo;
}

function validarValor(chave, campo, valor) {
  switch (campo.tipo) {
    case 'multipla':
      if (!Array.isArray(valor)) throw new ErroValidacao(`${chave}: esperava uma lista.`);
      return valor.map(item => escolha(item, campo));
    case 'escolha':
      return escolha(valor, campo);
    case 'numero':
      return numero(valor, campo);
    case 'texto':
    case 'texto_longo':
      return texto(valor, campo, MAX_POR_TIPO[campo.tipo]);
    case 'email': {
      const limpo = texto(valor, campo, MAX_POR_TIPO.email).toLowerCase();
      if (!limpo.includes('@') || !limpo.includes('.'))
        throw new ErroValidacao(`${chave}: não parece um email.`);
      return limpo;
    }
    case 'url': {
      const limpo = texto(valor, campo, MAX_POR_TIPO.url);
      if (!/^https?:\/\//i.test(limpo)) throw new ErroValidacao(`${chave}: não parece um endereço.`);
      return limpo;
    }
    default:
      throw new ErroValidacao(`${chave}: tipo desconhecido.`);
  }
}

// O mesmo teste de _condicao_ativa no Python e de matchesCondition no site.
function condicaoAtiva(condicao, respostas) {
  const atual = respostas[condicao.campo];
  if (atual === undefined || atual === null) return false;
  const esperado = String(condicao.igual ?? '').trim().toLowerCase();
  const valores = Array.isArray(atual) ? atual : [atual];
  return valores.some(v => String(v).trim().toLowerCase() === esperado);
}

export function validarOnboarding(body) {
  if (!body || typeof body !== 'object' || Array.isArray(body))
    throw new ErroValidacao('O pedido não é válido.');
  if (Object.keys(body).some(chave => !['contrato', 'respostas', 'empresa'].includes(chave)))
    throw new ErroValidacao('O pedido traz campos que não pertencem ao formulário.');
  if (body.contrato !== contratoOnboarding.contrato)
    throw new ErroValidacao('A versão do formulário não é compatível.');
  const respostas = body.respostas;
  if (!respostas || typeof respostas !== 'object' || Array.isArray(respostas))
    throw new ErroValidacao('As respostas não são válidas.');
  if (Object.keys(respostas).some(chave => !POR_CHAVE.has(chave)))
    throw new ErroValidacao('As respostas trazem campos fora do contrato.');

  const limpas = {};
  for (const [chave, valor] of Object.entries(respostas)) {
    if (valor === null || valor === undefined) continue;
    if (typeof valor === 'string' && !valor.trim()) continue;
    if (Array.isArray(valor) && !valor.length) continue;
    limpas[chave] = validarValor(chave, POR_CHAVE.get(chave), valor);
  }
  for (const campo of CAMPOS) {
    if (campo.condicao && campo.chave in limpas && !condicaoAtiva(campo.condicao, limpas))
      throw new ErroValidacao(`${campo.chave}: resposta com a pergunta fechada.`);
  }

  return {
    payload: { contrato: contratoOnboarding.contrato, respostas: limpas },
    spam: typeof body.empresa === 'string' && body.empresa.trim() !== '',
  };
}
