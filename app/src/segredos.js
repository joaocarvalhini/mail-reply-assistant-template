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
export function redigir(valor) {
  if (Array.isArray(valor)) return valor.map(redigir);
  if (valor && typeof valor === 'object') {
    const copia = {};
    for (const [chave, v] of Object.entries(valor)) {
      copia[chave] = chaveSecreta(chave) ? REDIGIDO : redigir(v);
    }
    return copia;
  }
  return valor;
}
