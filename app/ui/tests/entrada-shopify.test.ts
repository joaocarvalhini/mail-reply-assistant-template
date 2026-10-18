// A entrada pelo «App URL» da Shopify (src/entrada-shopify.ts, MRA-07).
//
// O que isto prova: a SPA só aciona com `/` + shop + hmac; o URL de instalação
// leva a query ORIGINAL byte a byte; o id da loja vem SÓ da lista do servidor;
// 0/1/várias lojas decidem como o enunciado manda; e a query nunca é refletida
// em texto nem em logs. Sem framework: `node --test` corre o TypeScript direto.

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

import {
  MENSAGEM_SEM_LOJAS, TITULO_ESCOLHA, decidirEntrada, queryDeInstalacao, urlDeInstalacao,
} from '../src/entrada-shopify.ts';
import type { Loja } from '../src/api.ts';

const QUERY = 'embedded=1&hmac=abc123def456&host=bG9qYS14&shop=loja-x.myshopify.com&timestamp=1789000000';
const loja = (id: string, nome = `Loja ${id}`): Loja => ({ id, slug: id, nome, estado: 'ativa' });
const ler = (relativo: string) => readFileSync(new URL(relativo, import.meta.url), 'utf8');
const semComentarios = (texto: string) =>
  texto.split(/\r?\n/).map((linha) => linha.replace(/\/\/.*$/, '')).join('\n');

// ── detetar a query de instalação ────────────────────────────────────────

test('«/» com shop e hmac devolve a query crua, sem o «?» e sem mexer em nada', () => {
  assert.equal(queryDeInstalacao('/', `?${QUERY}`), QUERY);
});

test('sem hmac não aciona nada (mesmo com shop)', () => {
  assert.equal(queryDeInstalacao('/', '?shop=loja-x.myshopify.com&timestamp=1'), null);
  assert.equal(queryDeInstalacao('/', '?shop=loja-x.myshopify.com&hmac='), null);
});

test('sem shop, ou com shop vazia, não aciona nada', () => {
  assert.equal(queryDeInstalacao('/', '?hmac=abc&timestamp=1'), null);
  assert.equal(queryDeInstalacao('/', '?hmac=abc&shop='), null);
  assert.equal(queryDeInstalacao('/', '?shop&hmac'), null);
});

test('só no pathname «/»: o wizard, o claim e a lista não são a entrada', () => {
  for (const caminho of ['/lojas/loja-a', '/claim', '/lojas', '/x', '', '//', '/index.html']) {
    assert.equal(queryDeInstalacao(caminho, `?${QUERY}`), null, caminho);
  }
});

test('sem query, ou sem «?», não aciona nada', () => {
  assert.equal(queryDeInstalacao('/', ''), null);
  assert.equal(queryDeInstalacao('/', '?'), null);
  assert.equal(queryDeInstalacao('/', QUERY), null);
});

// ── o URL de instalação: a query sai byte a byte ─────────────────────────

test('o URL de instalação termina exatamente na query original', () => {
  const casos = [
    QUERY,
    // ordem trocada, nunca reordenada
    'timestamp=1&shop=loja-x.myshopify.com&hmac=ff&host=h',
    // percent-encoding, «+», «=» e maiúsculas/minúsculas do escape
    'host=a%2Bb%3D%3D&hmac=ff&shop=loja-x.myshopify.com&x=a+b&y=%2f%2F',
    // parâmetros repetidos e chaves extra
    'shop=loja-x.myshopify.com&hmac=ff&a=1&a=2&a=1&extra[]=1&extra[]=2',
    // parâmetro sem valor e valor vazio
    'shop=loja-x.myshopify.com&hmac=ff&vazio=&sem',
  ];
  for (const query of casos) {
    const url = urlDeInstalacao('loja-a', query);
    assert.equal(url, `/api/lojas/loja-a/shopify/instalar?${query}`);
    assert.ok(url.endsWith(`?${query}`), query);
    // E o caminho todo: detetar → construir não altera nada.
    const detetada = queryDeInstalacao('/', `?${query}`);
    assert.equal(detetada, query);
    assert.equal(urlDeInstalacao('loja-a', detetada as string), url);
  }
});

test('o id da loja vai codificado no caminho', () => {
  const url = urlDeInstalacao('loja a/b?c#d', QUERY);
  assert.equal(url, `/api/lojas/${encodeURIComponent('loja a/b?c#d')}/shopify/instalar?${QUERY}`);
  assert.ok(url.startsWith('/api/lojas/loja%20a%2Fb%3Fc%23d/shopify/instalar?'));
});

// ── 0 / 1 / várias lojas ─────────────────────────────────────────────────

test('sem lojas: pede o convite, sem URL', () => {
  const decisao = decidirEntrada([], QUERY);
  assert.deepEqual(decisao, { tipo: 'sem-lojas' });
  assert.match(MENSAGEM_SEM_LOJAS, /convite/);
});

test('exatamente uma loja: redireciona para a instalação dessa loja, com a query original', () => {
  const decisao = decidirEntrada([loja('loja-a')], QUERY);
  assert.deepEqual(decisao, {
    tipo: 'redirecionar', url: `/api/lojas/loja-a/shopify/instalar?${QUERY}`,
  });
});

test('várias lojas: pergunta, e a decisão não leva URL nem query', () => {
  const decisao = decidirEntrada([loja('loja-a', 'A'), loja('loja-b', 'B')], QUERY);
  assert.deepEqual(decisao, {
    tipo: 'escolher',
    lojas: [{ id: 'loja-a', nome: 'A' }, { id: 'loja-b', nome: 'B' }],
  });
  assert.ok(!JSON.stringify(decisao).includes('hmac'));
  assert.ok(!JSON.stringify(decisao).includes('instalar'));
  assert.equal(TITULO_ESCOLHA, 'A que loja ligar esta Shopify?');
});

test('a decisão «escolher» só deixa passar o id e o nome (nada de slug, papel ou revisões)', () => {
  const rica: Loja = { ...loja('loja-a', 'A'), papel: 'owner', desired_revision: 3, effective_revision: 2 };
  const decisao = decidirEntrada([rica, loja('loja-b', 'B')], QUERY);
  assert.equal(decisao.tipo, 'escolher');
  if (decisao.tipo === 'escolher') {
    for (const entrada of decisao.lojas) assert.deepEqual(Object.keys(entrada), ['id', 'nome']);
  }
});

// ── o id vem do servidor, nunca da query ─────────────────────────────────

test('o id usado é o de /api/lojas, mesmo que a query traga store_id, loja ou id', () => {
  const forjada = `${QUERY}&store_id=loja-forjada&loja=loja-forjada&id=loja-forjada&storeId=loja-forjada`;
  const decisao = decidirEntrada([loja('loja-a')], forjada);
  assert.equal(decisao.tipo, 'redirecionar');
  if (decisao.tipo === 'redirecionar') {
    assert.ok(decisao.url.startsWith('/api/lojas/loja-a/shopify/instalar?'), decisao.url);
    // O único «loja-forjada» está na query reencaminhada, nunca no caminho.
    const [caminho] = decisao.url.split('?');
    assert.ok(!(caminho as string).includes('loja-forjada'));
    assert.ok(!decisao.url.includes('/api/lojas/loja-forjada'));
    assert.ok(decisao.url.endsWith(`?${forjada}`));
  }
});

test('com várias lojas, uma loja forjada na query não aparece entre as escolhas', () => {
  const forjada = `${QUERY}&store_id=loja-forjada`;
  const decisao = decidirEntrada([loja('loja-a'), loja('loja-b')], forjada);
  assert.equal(decisao.tipo, 'escolher');
  assert.ok(!JSON.stringify(decisao).includes('loja-forjada'));
  // E o URL que sai da escolha usa o id da lista.
  if (decisao.tipo === 'escolher') {
    const escolhida = decisao.lojas[1];
    assert.ok(escolhida);
    const url = urlDeInstalacao((escolhida as { id: string }).id, forjada);
    assert.ok(url.startsWith('/api/lojas/loja-b/shopify/instalar?'));
  }
});

test('sem lojas no servidor, uma loja na query não cria destino nenhum', () => {
  const decisao = decidirEntrada([], `${QUERY}&store_id=loja-forjada`);
  assert.deepEqual(decisao, { tipo: 'sem-lojas' });
});

// ── a query não se reflete ───────────────────────────────────────────────

test('um marcador único na query não aparece nas decisões de texto nem nas constantes', () => {
  const marcador = 'MARCADOR_UNICO_9f8e7d6c';
  const query = `${QUERY}&${marcador}=1&x=${marcador}`;
  const semLojas = JSON.stringify(decidirEntrada([], query));
  const escolher = JSON.stringify(decidirEntrada([loja('loja-a'), loja('loja-b')], query));
  for (const texto of [semLojas, escolher, MENSAGEM_SEM_LOJAS, TITULO_ESCOLHA]) {
    assert.ok(!texto.includes(marcador), texto);
    assert.ok(!texto.includes('myshopify'), texto);
    assert.ok(!texto.includes('hmac'), texto);
  }
  // O único sítio onde a query sai é o URL do redirecionamento.
  const unica = decidirEntrada([loja('loja-a')], query);
  assert.ok(JSON.stringify(unica).includes(marcador));
  assert.equal(Object.keys(unica).sort().join(), 'tipo,url');
});

// ── o código ─────────────────────────────────────────────────────────────

test('os ficheiros da entrada não escrevem em logs e só navegam para o URL de instalação', () => {
  const puro = semComentarios(ler('../src/entrada-shopify.ts'));
  const componente = semComentarios(ler('../src/EntradaShopify.tsx'));
  for (const [nome, codigo] of [['entrada-shopify.ts', puro], ['EntradaShopify.tsx', componente]]) {
    assert.ok(!/\bconsole\s*\./.test(codigo), `${nome}: console.*`);
    assert.ok(!/localStorage|sessionStorage|document\.cookie/.test(codigo), `${nome}: armazenamento`);
  }
  // O módulo puro não toca no DOM nem na rede.
  assert.ok(!/\b(window|document|fetch|location)\b/.test(puro));

  // Todas as navegações do componente são para o URL construído por
  // urlDeInstalacao (ou o `url` que decidirEntrada devolve).
  const navegacoes = [...componente.matchAll(/location\.(replace|assign|href)\b[^;\n]*/g)].map((m) => m[0]);
  assert.ok(navegacoes.length >= 2, 'o componente devia navegar para a instalação');
  for (const navegacao of navegacoes) {
    assert.match(navegacao, /^location\.replace\((proxima\.url|urlDeInstalacao\(loja\.id, query\))\)/, navegacao);
  }
  // A query não é renderizada: nunca é texto de JSX (`>{query}<`) nem atributo
  // de elemento DOM; só vai para urlDeInstalacao.
  assert.ok(!/>\s*\{[^}]*\bquery\b[^}]*\}\s*</.test(componente));
  // O histórico é limpo antes do primeiro pedido.
  assert.ok(componente.indexOf('replaceState') < componente.indexOf('listarLojas()'));
});

test('o index.html tem o referrer no-referrer antes de qualquer script', () => {
  const html = ler('../index.html');
  const meta = html.search(/<meta\s+name="referrer"\s+content="no-referrer"/);
  const script = html.indexOf('<script');
  assert.ok(meta > 0, 'meta referrer em falta');
  assert.ok(script > meta, 'o meta referrer tem de vir antes do primeiro <script');
});

test('o App só aciona a entrada pelo detetor, e antes do resto do encaminhamento', () => {
  const app = semComentarios(ler('../src/App.tsx'));
  assert.match(app, /queryDeInstalacao\(window\.location\.pathname, window\.location\.search\)/);
  assert.ok(app.indexOf('queryDeInstalacao(') < app.indexOf('useState<string | null>(() => lojaDaRota'));
  assert.ok(app.indexOf('<EntradaShopify') < app.indexOf('<WizardLoja'));
});
