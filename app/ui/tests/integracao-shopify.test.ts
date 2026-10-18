// O que o painel «Shopify» do wizard mostra por estado (src/integracao-shopify.ts,
// MRA-07): o estado vem do servidor e aqui só se traduz em frase, nota e ação.
// Nenhum texto pede a shop nem constrói um URL.

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

import { NOTA_TOKEN_NAO_VERIFICADO, vistaDaShopify } from '../src/integracao-shopify.ts';
import type { IntegracaoShopify } from '../src/api.ts';

const SHOP = 'loja-x.myshopify.com';
const LIGADA_EM = '2026-10-08T10:00:00.000Z';
const ler = (relativo: string) => readFileSync(new URL(relativo, import.meta.url), 'utf8');

test('nao_ligado: instrução para instalar a app a partir da Shopify, sem ligação feita', () => {
  const v = vistaDaShopify({ estado: 'nao_ligado' });
  assert.equal(v.ligado, false);
  assert.equal(v.frase, 'A Shopify ainda não está ligada a esta loja.');
  assert.equal(v.nota, null);
  assert.equal(v.desde, null);
  assert.match(v.acao ?? '', /Shopify/);
  assert.match(v.acao ?? '', /instale a app/);
});

test('ligado: «Ligado a <shop>», com a data e a nota de que o token não foi verificado', () => {
  const v = vistaDaShopify({ estado: 'ligado', shop: SHOP, ligada_em: LIGADA_EM });
  assert.equal(v.ligado, true);
  assert.equal(v.frase, `Ligado a ${SHOP}.`);
  assert.equal(v.desde, LIGADA_EM);
  assert.equal(v.acao, null);
  assert.equal(v.nota, NOTA_TOKEN_NAO_VERIFICADO);
  assert.match(v.nota ?? '', /token ainda não foi verificado/);
});

test('ligado sem shop ou sem data: frase genérica, sem inventar nada', () => {
  const v = vistaDaShopify({ estado: 'ligado' });
  assert.equal(v.ligado, true);
  assert.equal(v.frase, 'Ligado à Shopify.');
  assert.equal(v.desde, null);
  assert.ok(v.nota);
  assert.ok(!v.frase.includes('undefined'));
});

test('reconnect_required: a ligação perdeu-se e pede para reinstalar a app a partir da Shopify', () => {
  const v = vistaDaShopify({ estado: 'reconnect_required', shop: SHOP, ligada_em: LIGADA_EM });
  assert.equal(v.ligado, false);
  assert.match(v.frase, /perdeu-se/);
  assert.ok(v.frase.includes(`(${SHOP})`));
  assert.match(v.acao ?? '', /instale a app/);
  assert.match(v.acao ?? '', /outra vez/);
  assert.equal(v.nota, null);
  assert.equal(v.desde, null);
  // Sem shop, sem parênteses vazios.
  const semShop = vistaDaShopify({ estado: 'reconnect_required' });
  assert.ok(!semShop.frase.includes('('));
  assert.ok(!semShop.frase.includes('undefined'));
});

test('desligado: a app foi desinstalada; pede para instalar outra vez a partir da Shopify', () => {
  const v = vistaDaShopify({ estado: 'desligado' });
  assert.equal(v.ligado, false);
  assert.equal(v.frase, 'A app foi desinstalada na Shopify e a ligação foi desfeita.');
  assert.match(v.acao ?? '', /outra vez/);
  assert.equal(v.nota, null);
  assert.equal(v.desde, null);
  // Mesmo que (por engano) chegue uma shop, o desligado não a mostra.
  const comShop = vistaDaShopify({ estado: 'desligado', shop: SHOP, ligada_em: LIGADA_EM });
  assert.ok(!JSON.stringify(comShop).includes(SHOP));
  assert.equal(comShop.desde, null);
});

test('um valor fora do contrato é tratado como não ligado', () => {
  const fora = { estado: 'qualquer-coisa', shop: SHOP } as unknown as IntegracaoShopify;
  const v = vistaDaShopify(fora);
  assert.deepEqual(v, vistaDaShopify({ estado: 'nao_ligado' }));
  assert.ok(!JSON.stringify(v).includes(SHOP));
});

test('só o ligado é «ligado»; só o ligado leva a nota e a data', () => {
  const estados = ['nao_ligado', 'ligado', 'desligado', 'reconnect_required'] as const;
  for (const estado of estados) {
    const v = vistaDaShopify({ estado, shop: SHOP, ligada_em: LIGADA_EM });
    assert.equal(v.ligado, estado === 'ligado', estado);
    assert.equal(v.nota !== null, estado === 'ligado', estado);
    assert.equal(v.desde !== null, estado === 'ligado', estado);
    assert.equal(v.acao === null, estado === 'ligado', estado);
  }
});

test('nenhum texto constrói URLs nem aponta para uma shop que não veio do servidor', () => {
  for (const estado of ['nao_ligado', 'desligado', 'reconnect_required'] as const) {
    const v = vistaDaShopify({ estado });
    const texto = JSON.stringify(v);
    assert.ok(!/myshopify/i.test(texto), estado);
    assert.ok(!/https?:/i.test(texto), estado);
    assert.ok(!/<|>/.test(texto), estado);
  }
  const fonte = ler('../src/integracao-shopify.ts');
  assert.ok(!/myshopify|https?:\/\//i.test(fonte.split(/\r?\n/).filter((l) => !l.trim().startsWith('//')).join('\n')));
});

test('o painel lê o estado do servidor e não tem campo de texto, shop escrita nem estado guardado', () => {
  const painel = ler('../src/PainelShopify.tsx').split(/\r?\n/).filter((l) => !l.trim().startsWith('//')).join('\n');
  assert.match(painel, /lerIntegracoes\(storeId\)/);
  assert.ok(!/<input|<textarea|<select/i.test(painel), 'campo de entrada no painel');
  assert.ok(!/myshopify/i.test(painel));
  assert.ok(!/localStorage|sessionStorage/.test(painel));
  assert.ok(!/\bconsole\s*\./.test(painel));
  assert.ok(!/location\.(replace|assign|href)/.test(painel), 'o painel não navega');

  // O wizard monta o painel e o estado é relido a cada montagem (o regresso do
  // callback em /lojas/<id> monta o wizard de novo).
  const wizard = ler('../src/WizardLoja.tsx');
  assert.match(wizard, /<PainelShopify storeId=\{storeId\} \/>/);
  assert.match(ler('../src/api.ts'), /\/api\/lojas\/\$\{encodeURIComponent\(storeId\)\}\/integracoes/);
});
