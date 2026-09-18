// Onde o token do convite pode e não pode ser lido (src/convite.ts).
//
// Sem framework e sem dependência nova: `node --test` corre o TypeScript
// diretamente (type stripping, Node ≥ 22.18). Fica fora de `src/`, por isso
// não entra no `tsc --noEmit` do build nem no bundle.
//
// O que isto prova é a regra que o fix de 18/09/2026 introduziu: o token sai
// do fragmento e de mais lado nenhum. A prova do lado do browser — o que o
// Cloudflare Access faz ao fragmento durante o login — é do smoke de E3.

import test from 'node:test';
import assert from 'node:assert/strict';

import { rotaDeConvite, tokenDoConvite } from '../src/convite.ts';

test('o token sai do fragmento', () => {
  assert.equal(tokenDoConvite('#abc'), 'abc');
  assert.equal(tokenDoConvite('#a-b_c09'), 'a-b_c09');
});

test('fragmento vazio ou ausente não dá token', () => {
  assert.equal(tokenDoConvite('#'), null);
  assert.equal(tokenDoConvite(''), null);
  assert.equal(tokenDoConvite('#   '), null);
});

test('a query string nunca é origem do token', () => {
  assert.equal(tokenDoConvite('?token=abc'), null);
  assert.equal(tokenDoConvite('?token=abc#'), null);
});

test('fragmento malformado é convite inválido, não exceção', () => {
  assert.equal(tokenDoConvite('#%zz'), null);
});

test('a rota do convite é /claim, e o formato antigo não é rota', () => {
  assert.equal(rotaDeConvite('/claim'), true);
  assert.equal(rotaDeConvite('/claim/'), true);
  assert.equal(rotaDeConvite('/claim/abc'), false);
  assert.equal(rotaDeConvite('/'), false);
  assert.equal(rotaDeConvite('/claims'), false);
});
