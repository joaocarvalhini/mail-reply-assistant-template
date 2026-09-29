// Onde o token do convite pode e não pode ser lido (src/convite.ts).
//
// Sem framework e sem dependência nova: `node --test` corre o TypeScript
// diretamente (type stripping, Node ≥ 22.18). Fica fora de `src/`, por isso
// não entra no `tsc --noEmit` do build nem no bundle.
//
// O que isto prova é a regra que o fix de 18/09/2026 introduziu: o token sai
// do fragmento, na forma canónica, e de mais lado nenhum. O que o Cloudflare
// Access faz ao fragmento durante o login fica fora destes testes: é risco
// residual aceite da beta, não observado no smoke de E3 (2026-09-21).

import test from 'node:test';
import assert from 'node:assert/strict';

import { rotaDeConvite, tokenDoConvite } from '../src/convite.ts';

// A forma que `gerarTokenClaim()` produz: 43 caracteres de base64url. Os dois
// exemplos são válidos e distintos; o resto do ficheiro são recusas.
const TOKEN = 'U95sSJmN19CCJ180b3818tW2aSfpYvxUWiUz9m14nmU';
const TOKEN_EXTREMOS = '-_' + 'A'.repeat(41);

test('o token canónico sai do fragmento', () => {
  assert.equal(tokenDoConvite('#' + TOKEN), TOKEN);
  assert.equal(tokenDoConvite('#' + TOKEN_EXTREMOS), TOKEN_EXTREMOS);
});

test('fragmento vazio ou ausente não dá token', () => {
  assert.equal(tokenDoConvite('#'), null);
  assert.equal(tokenDoConvite(''), null);
  assert.equal(tokenDoConvite('#   '), null);
});

test('a query string nunca é origem do token', () => {
  assert.equal(tokenDoConvite('?token=' + TOKEN), null);
  assert.equal(tokenDoConvite('?token=' + TOKEN + '#'), null);
});

test('o comprimento é exato: 43 caracteres', () => {
  assert.equal(tokenDoConvite('#' + TOKEN.slice(0, 42)), null);
  assert.equal(tokenDoConvite('#' + TOKEN + 'x'), null);
  assert.equal(tokenDoConvite('#' + 'A'.repeat(4096)), null);
});

test('não há segunda representação do mesmo token', () => {
  // Percent-encoding, encoding duplo e padding de base64 são outra forma de
  // escrever o mesmo segredo: recusados, não normalizados.
  assert.equal(tokenDoConvite('#%55' + TOKEN.slice(1)), null);
  assert.equal(tokenDoConvite('#%2555' + TOKEN.slice(1)), null);
  assert.equal(tokenDoConvite('#' + TOKEN.slice(0, 42) + '='), null);
  assert.equal(tokenDoConvite('#' + TOKEN.slice(0, 41) + '+/'), null);
});

test('espaços, segundo cardinal e query dentro do fragmento são recusados', () => {
  assert.equal(tokenDoConvite('# ' + TOKEN), null);
  assert.equal(tokenDoConvite('#' + TOKEN + ' '), null);
  assert.equal(tokenDoConvite('#' + TOKEN + '%20'), null);
  assert.equal(tokenDoConvite('##' + TOKEN), null);
  assert.equal(tokenDoConvite('#' + TOKEN + '?x=1'), null);
});

test('fragmento malformado é convite inválido, não exceção', () => {
  assert.equal(tokenDoConvite('#%zz'), null);
  assert.equal(tokenDoConvite('#%'), null);
});

test('a rota do convite é /claim, e o formato antigo não é rota', () => {
  assert.equal(rotaDeConvite('/claim'), true);
  assert.equal(rotaDeConvite('/claim/'), true);
  assert.equal(rotaDeConvite('/claim/abc'), false);
  assert.equal(rotaDeConvite('/'), false);
  assert.equal(rotaDeConvite('/claims'), false);
});
