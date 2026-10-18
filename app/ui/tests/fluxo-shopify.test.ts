// O fluxo ponta a ponta do passo 3 (MRA-07), sem rede e sem browser: a lógica
// pura da SPA contra o Worker REAL (app/src/worker.js) sobre a D1 em memória e
// o Access falso local. Percorre
//
//   App URL (/?shop&hmac…) → GET /api/lojas → instalar (302) → callback (302
//   /lojas/<id>) → GET /api/lojas/<id>/integracoes → o texto do painel
//
// A SPA só encaminha (entrada-shopify.ts); quem valida o HMAC, a frescura, a shop
// e a membership é o servidor. A Shopify é uma rede falsa que só aceita a troca
// do code. Importa o Worker e os helpers de app/ como pausa.test.ts importa
// src/pausa.js: precisa de node:sqlite (engines >= 22.18).

import test from 'node:test';
import assert from 'node:assert/strict';

import { decidirEntrada, queryDeInstalacao } from '../src/entrada-shopify.ts';
import { vistaDaShopify } from '../src/integracao-shopify.ts';
import { lojaDaRota } from '../src/rota-loja.ts';
import { NOME_COOKIE_STATE } from '../../src/shopify-oauth.js';
import { criarWorker } from '../../src/worker.js';
import { d1Memoria } from '../../tests/d1-memoria.js';
import {
  AGORA, CONFIG_ACCESS, CONFIG_SHOPIFY_TESTE, accessFalso, criarLoja, criarMembership,
  criarUtilizador, keystoreTeste, payloadAccess, queryInstalacaoAssinada,
} from '../../tests/helpers.js';

const ANA = { sub: 'user-ana', email: 'ana@loja.example' };
const BRUNO = { sub: 'user-bruno', email: 'bruno@outra.example' };
const LOJA_A = { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' };
const LOJA_B = { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' };
const SHOP = 'loja-x.myshopify.com';
const HOST = 'bG9qYS14Lm15c2hvcGlmeS5jb20vYWRtaW4';
const CODE = 'codigo-de-uso-unico-abc123';
const TOKEN = 'shpat_token_secreto_do_fluxo_0123456789';
const URL_TROCA = `https://${SHOP}/admin/oauth/access_token`;
const segundos = (data: Date) => String(Math.floor(data.getTime() / 1000));

async function montar() {
  const access = await accessFalso();
  const trocas: string[] = [];
  // A Shopify falsa: só aceita a troca do code da shop do fluxo.
  const buscarShopify = async (url: string) => {
    trocas.push(url);
    if (url !== URL_TROCA) throw new Error('pedido inesperado à Shopify');
    return new Response(JSON.stringify({ access_token: TOKEN, scope: 'read_orders' }));
  };
  const worker = criarWorker({
    buscarJwks: access.buscar, relogio: () => AGORA, buscarShopify,
  });
  const env = {
    APP_DB: d1Memoria(),
    ACCESS_TEAM_DOMAIN: CONFIG_ACCESS.teamDomain,
    ACCESS_AUD: CONFIG_ACCESS.audience,
    CREDENTIALS_KEKS: JSON.stringify(keystoreTeste([1])),
    ...CONFIG_SHOPIFY_TESTE,
  };
  await criarUtilizador(env.APP_DB, { id: ANA.sub, email: ANA.email });
  await criarUtilizador(env.APP_DB, { id: BRUNO.sub, email: BRUNO.email });
  await criarLoja(env.APP_DB, LOJA_A);
  await criarLoja(env.APP_DB, LOJA_B);
  await criarMembership(env.APP_DB, { userId: ANA.sub, storeId: LOJA_A.id });

  // Um pedido do browser do utilizador `quem`: caminho com query, tal como a SPA
  // o faria. `cookie` é o par `nome=valor` guardado do Set-Cookie do state.
  async function pedir(caminho: string, { quem = ANA, cookie }: { quem?: typeof ANA; cookie?: string } = {}) {
    const headers: Record<string, string> = {
      'Cf-Access-Jwt-Assertion': await access.assinar(payloadAccess({ ...quem, aud: CONFIG_ACCESS.audience })),
    };
    if (cookie) headers.Cookie = cookie;
    const resposta = await worker.fetch(new Request(`https://app.exemplo${caminho}`, { headers }), env);
    const texto = await resposta.text();
    return { resposta, estado: resposta.status, texto, corpo: texto ? JSON.parse(texto) : null };
  }
  return { env, trocas, pedir };
}

// O que a Shopify abre no browser do lojista: o App URL com a query assinada.
function appUrl() {
  const query = String(queryInstalacaoAssinada({ host: HOST, shop: SHOP, timestamp: segundos(AGORA) }));
  return { pathname: '/', search: `?${query}`, query };
}

test('App URL → lojas → instalar → callback → integrações → painel, de ponta a ponta', async () => {
  const m = await montar();

  // Antes de instalar, o painel diz que não está ligada.
  const antes = await m.pedir(`/api/lojas/${LOJA_A.id}/integracoes`);
  assert.deepEqual(antes.corpo, { shopify: { estado: 'nao_ligado' } });
  assert.match(vistaDaShopify(antes.corpo.shopify).frase, /ainda não está ligada/);

  // 1. A SPA deteta a entrada e guarda a query crua.
  const { pathname, search, query } = appUrl();
  const entrada = queryDeInstalacao(pathname, search);
  assert.equal(entrada, query);

  // 2. As lojas vêm do servidor; com uma só, a decisão é redirecionar.
  const lojas = await m.pedir('/api/lojas');
  assert.equal(lojas.estado, 200);
  const decisao = decidirEntrada(lojas.corpo.lojas, entrada as string);
  assert.equal(decisao.tipo, 'redirecionar');
  if (decisao.tipo !== 'redirecionar') return;
  assert.equal(decisao.url, `/api/lojas/${LOJA_A.id}/shopify/instalar?${query}`);

  // 3. A navegação de topo para o URL: o servidor valida e responde 302.
  const instalacao = await m.pedir(decisao.url);
  assert.equal(instalacao.estado, 302);
  const location = new URL(instalacao.resposta.headers.get('location') as string);
  assert.equal(location.origin, `https://${SHOP}`);
  assert.equal(location.pathname, '/admin/oauth/authorize');
  const state = location.searchParams.get('state') as string;
  const cookie = (instalacao.resposta.headers.get('set-cookie') as string).split(';')[0] as string;
  assert.ok(cookie.startsWith(`${NOME_COOKIE_STATE}=`));

  // 4. A Shopify devolve o lojista ao callback, com a query assinada e o state.
  const retorno = String(queryInstalacaoAssinada({
    code: CODE, host: HOST, shop: SHOP, state, timestamp: segundos(AGORA),
  }));
  const callback = await m.pedir(`/api/shopify/callback?${retorno}`, { cookie });
  assert.equal(callback.estado, 302);
  const destino = callback.resposta.headers.get('location') as string;
  assert.equal(destino, `/lojas/${LOJA_A.id}`);
  assert.equal(lojaDaRota(destino), LOJA_A.id);
  assert.deepEqual(m.trocas, [URL_TROCA]);

  // 5. O wizard dessa loja lê o estado atualizado, sem o token.
  const depois = await m.pedir(`/api/lojas/${lojaDaRota(destino)}/integracoes`);
  assert.equal(depois.estado, 200);
  assert.deepEqual(depois.corpo, {
    shopify: { estado: 'ligado', shop: SHOP, ligada_em: AGORA.toISOString() },
  });
  assert.ok(!depois.texto.includes(TOKEN));

  // 6. E o painel diz-o, com a nota de que o token ainda não foi verificado.
  const vista = vistaDaShopify(depois.corpo.shopify);
  assert.equal(vista.frase, `Ligado a ${SHOP}.`);
  assert.equal(vista.ligado, true);
  assert.match(vista.nota ?? '', /token ainda não foi verificado/);
});

test('várias lojas: só a escolha explícita dá o URL, e o id é o da loja escolhida', async () => {
  const m = await montar();
  await criarMembership(m.env.APP_DB, { userId: ANA.sub, storeId: LOJA_B.id });
  const { search, query } = appUrl();

  const lojas = await m.pedir('/api/lojas');
  const decisao = decidirEntrada(lojas.corpo.lojas, queryDeInstalacao('/', search) as string);
  assert.equal(decisao.tipo, 'escolher');
  if (decisao.tipo !== 'escolher') return;
  assert.deepEqual(decisao.lojas.map((l) => l.id).sort(), [LOJA_A.id, LOJA_B.id]);

  // O utilizador escolhe a loja B: a instalação segue com o id da escolha.
  const escolhida = decisao.lojas.find((l) => l.id === LOJA_B.id) as { id: string };
  const instalacao = await m.pedir(`/api/lojas/${encodeURIComponent(escolhida.id)}/shopify/instalar?${query}`);
  assert.equal(instalacao.estado, 302);
});

test('sem lojas: a decisão é pedir o convite, e o servidor não tem nada a instalar', async () => {
  const m = await montar();
  const { search } = appUrl();
  const lojas = await m.pedir('/api/lojas', { quem: BRUNO });
  assert.deepEqual(lojas.corpo.lojas, []);
  assert.deepEqual(decidirEntrada(lojas.corpo.lojas, queryDeInstalacao('/', search) as string), {
    tipo: 'sem-lojas',
  });
});

test('o servidor continua a validar: uma query adulterada reencaminhada tal e qual é recusada', async () => {
  const m = await montar();
  const { query } = appUrl();
  // A SPA reencaminharia isto sem olhar; o hmac não bate com a shop alterada.
  const adulterada = query.replace(SHOP, 'outra-loja.myshopify.com');
  assert.notEqual(adulterada, query);
  const entrada = queryDeInstalacao('/', `?${adulterada}`) as string;
  const decisao = decidirEntrada([{ ...LOJA_A, estado: 'ativa' }], entrada);
  assert.equal(decisao.tipo, 'redirecionar');
  if (decisao.tipo !== 'redirecionar') return;
  const instalacao = await m.pedir(decisao.url);
  assert.equal(instalacao.estado, 403);
  assert.equal(instalacao.resposta.headers.get('location'), null);
  assert.equal(instalacao.resposta.headers.get('set-cookie'), null);

  // E uma loja que não é do utilizador, forjada na query, não muda o destino:
  // a SPA usa o id da lista, e o servidor nega a membership a quem tente outra.
  const forjada = `${query}&store_id=${LOJA_B.id}`;
  const outra = decidirEntrada([{ ...LOJA_A, estado: 'ativa' }], forjada);
  assert.equal(outra.tipo === 'redirecionar' && outra.url.startsWith(`/api/lojas/${LOJA_A.id}/`), true);
  const alheia = await m.pedir(`/api/lojas/${LOJA_B.id}/shopify/instalar?${query}`);
  assert.equal(alheia.estado, 404);
});
