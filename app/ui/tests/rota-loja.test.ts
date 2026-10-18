// Onde o wizard de uma loja abre (src/rota-loja.ts): `/lojas/<id>`, o destino
// fixo do 302 do callback Shopify. Sem framework: `node --test` corre o
// TypeScript diretamente (type stripping), como em convite.test.ts.

import test from 'node:test';
import assert from 'node:assert/strict';

import { lojaDaRota } from '../src/rota-loja.ts';

test('/lojas/<id> abre a loja, com ou sem barra final', () => {
  assert.equal(lojaDaRota('/lojas/loja-a'), 'loja-a');
  assert.equal(lojaDaRota('/lojas/loja-a/'), 'loja-a');
  assert.equal(lojaDaRota('/lojas/0b3e8c2a-1f4d-4c1e-9a77-5d1f2c3b4a5e'), '0b3e8c2a-1f4d-4c1e-9a77-5d1f2c3b4a5e');
});

test('o segmento vem com percent-encoding e decodifica para o id', () => {
  // É o que `caminhoDoWizard` produz com encodeURIComponent.
  assert.equal(lojaDaRota(`/lojas/${encodeURIComponent('loja a/b')}`), 'loja a/b');
  assert.equal(lojaDaRota('/lojas/loja%2Da'), 'loja-a');
  assert.equal(lojaDaRota('/lojas/%C3%A7'), 'ç');
});

test('sem id, vazio ou só barras: não é uma loja', () => {
  assert.equal(lojaDaRota('/lojas/'), null);
  assert.equal(lojaDaRota('/lojas//'), null);
  assert.equal(lojaDaRota('/lojas'), null);
  assert.equal(lojaDaRota('/'), null);
  assert.equal(lojaDaRota(''), null);
});

test('percent-encoding malformado é null, não exceção', () => {
  assert.equal(lojaDaRota('/lojas/%zz'), null);
  assert.equal(lojaDaRota('/lojas/%'), null);
  assert.equal(lojaDaRota('/lojas/%E0%A4%A'), null);
});

test('caminhos vizinhos não abrem loja nenhuma', () => {
  assert.equal(lojaDaRota('/lojas/loja-a/wizard'), null);
  assert.equal(lojaDaRota('/lojas/loja-a/comandos'), null);
  assert.equal(lojaDaRota('/lojasx/loja-a'), null);
  assert.equal(lojaDaRota('/x/lojas/loja-a'), null);
  assert.equal(lojaDaRota('lojas/loja-a'), null);
  assert.equal(lojaDaRota('/claim'), null);
  assert.equal(lojaDaRota('/api/lojas/loja-a'), null);
});
