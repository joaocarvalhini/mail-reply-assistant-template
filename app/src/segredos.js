// Redação de segredos (BETA-ARCHITECTURE.md §3.13, invariantes).
//
// Nenhum valor classificado como segredo entra em logs, no audit_log, em
// mensagens de erro ou em respostas. O controlo é estrutural: a redação faz-se
// por **nome de chave**, contra uma lista fechada de padrões — a mesma postura
// de admissao/ativacao.py:SEGREDOS. Um valor novo de um fornecedor não precisa
// de ser conhecido aqui; a chave onde viaja é que é reconhecida.
//
// Limitação assumida: uma string solta sem chave não é detetável. Por isso os
// pontos de escrita (audit, erros) recebem objetos tipados, e as credenciais
// nunca saem de src/cifra.js como parte de outro objeto.

const PADROES = [
  /token/i,
  /secret/i,
  /password/i,
  /senha/i,
  /api[-_]?key/i,
  /credential/i,
  /authorization/i,
  /(^|[_-])dek($|[_-])|(^|[_-])kek($|[_-])/i,
  /ciphertext/i,
  /wrapped/i,
  /private[-_]?key/i,
];

export const REDIGIDO = '[redigido]';

export function chaveSecreta(nome) {
  return PADROES.some((p) => p.test(nome));
}

// Devolve uma cópia com os valores das chaves sensíveis substituídos por
// REDIGIDO, em profundidade. Não muta o original.
//
// A cópia é construída com Object.fromEntries, que DEFINE cada chave como
// propriedade própria. Uma atribuição `copia[chave] = v` num `{}` normal
// acionava o setter de `__proto__` — a chave JSON própria "__proto__"
// desaparecia da cópia (e o protótipo da cópia mudava) em vez de ser
// preservada como dado (M2-E fix pass 1).
export function redigir(valor) {
  if (Array.isArray(valor)) return valor.map(redigir);
  if (valor && typeof valor === 'object') {
    return Object.fromEntries(Object.entries(valor)
      .map(([chave, v]) => [chave, chaveSecreta(chave) ? REDIGIDO : redigir(v)]));
  }
  return valor;
}

// Redação pela FORMA, para texto livre vindo de um agente (erro de um
// provisioning job, erro/resultado de um comando de loja). Extraída de
// src/provisioning.js sem mudança de comportamento (M2-E).
//
// Um AGENT_TOKEN/HOST_TOKEN em claro tem sempre esta forma (base64url sem
// padding, 32 bytes → 43 caracteres). O control plane NUNCA conhece o valor
// em claro — só o hash — por isso não pode redigir «a credencial conhecida»;
// redige pela FORMA: QUALQUER sequência de 43+ caracteres do alfabeto
// base64url é tratada como credencial e substituída antes de persistir. Sem
// fronteiras de palavra: um token colado a outro texto (`Bearer<token>`,
// `x<token>`, `<token>x`, dois tokens colados) é um segredo na mesma, e a
// versão com fronteiras deixava esses casos passar (falso negativo provado
// em review). É o mínimo seguro para a propriedade «plaintext nunca em
// D1/dashboard» mesmo quando o host inclui o seu próprio token numa mensagem
// de erro — acidente ou não. Falsos positivos conservadores (uma string
// legítima comprida redigida, ou o texto colado ao token ir atrás) são
// aceitáveis num campo de erro; falso negativo não é.
const SEGREDO_EM_TEXTO = /[A-Za-z0-9_-]{43,}/g;

export function redigirFormaDeCredencial(texto) {
  return texto.replace(SEGREDO_EM_TEXTO, REDIGIDO);
}
