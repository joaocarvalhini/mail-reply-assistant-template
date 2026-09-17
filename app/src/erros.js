// Registo de códigos de erro sanitizados que a API pode emitir.
//
// Cada código que chega ao browser é curto, estável e sem internals. Quando
// um código pertence a um passo de setup de um provider, TEM de ter entrada
// em `known_errors` do ficheiro de ajuda desse passo — o teste de paridade
// de app/tests/ajuda.test.js falha se faltar (BETA-ARCHITECTURE.md §11.2).
//
// M0: o registo nasce vazio de propósito. Os códigos reais entram com a API
// em M1+, e a entrada aqui é o que obriga a ajuda a existir.
//
// Forma de cada entrada:
//   { codigo: 'microsoft_consentimento_recusado', provider: 'microsoft', step: 'ligar' }
export const ERROS_SANITIZADOS = [];
