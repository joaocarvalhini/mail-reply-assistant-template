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
import { analisarRespostas } from '../../services/validar-respostas.js';

export class ErroValidacao extends Error {
  constructor(mensagem, campo = null) {
    super(mensagem);
    this.name = 'ErroValidacao';
    // Só erros de campo (regras objetivas do contrato) trazem `campo`: é o
    // que permite ao browser ancorar o 400 no campo certo. Erros de envelope
    // (versão do contrato, chaves desconhecidas) ficam sem ele.
    this.campo = campo;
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
// As regras por campo vivem em services/validar-respostas.js, partilhadas com
// o browser — é o mesmo módulo que valida antes do POST, para que frontend e
// backend nunca divirjam. Aqui ficam só as verificações de envelope: chaves
// fora do contrato — é aí que morre um segredo escrito à mão, como
// ANTHROPIC_API_KEY — e a versão do contrato. Um erro de campo recusa o
// pedido inteiro e viaja com a chave em `campo`, para o browser o mostrar
// junto ao campo; a mensagem é a do módulo partilhado, já segura para o
// utilizador. Respostas vazias são retiradas, tal como o Python faz. O
// resultado é exatamente `{contrato, respostas}` — o payload que
// criar_loja.py --importar lê.

const POR_CHAVE = new Map(
  contratoOnboarding.blocos.flatMap(bloco => bloco.campos ?? []).map(campo => [campo.chave, campo]));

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

  const { limpas, erros } = analisarRespostas(respostas, contratoOnboarding);
  if (erros.length) throw new ErroValidacao(erros[0].mensagem, erros[0].chave);

  return {
    payload: { contrato: contratoOnboarding.contrato, respostas: limpas },
    spam: typeof body.empresa === 'string' && body.empresa.trim() !== '',
  };
}
