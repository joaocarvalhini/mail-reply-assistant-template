// MRA-04 — a troca do code por um token (src/shopify-token.js) e a validação da
// resposta. Sem rede: o fetch é um falso injetado, e o global é substituído por
// um que conta e lança.

import assert from 'node:assert/strict';
import test, { after, before } from 'node:test';

import { ErroHttp } from '../src/http.js';
import {
  MAX_RESPOSTA_TOKEN, TIMEOUT_TROCA_MS, renovarToken, trocarCodigoPorToken, validarRespostaDeToken,
} from '../src/shopify-token.js';
import { AGORA } from './helpers.js';

const SHOP = 'loja-x.myshopify.com';
const URL_TROCA = `https://${SHOP}/admin/oauth/access_token`;
const MENSAGEM = 'Não foi possível concluir a ligação à Shopify.';
const TOKEN = 'shpat_token_secreto_0123456789abcdef';
const REFRESH = 'shprt_refresh_secreto_9876543210';
const CODE = 'codigo-de-uso-unico-abc123';
const CLIENT_SECRET = 'shpss_segredo_de_teste_da_app';

let chamadasDeFetchGlobal = 0;
let fetchOriginal;
before(() => {
  fetchOriginal = globalThis.fetch;
  globalThis.fetch = () => {
    chamadasDeFetchGlobal += 1;
    throw new Error('fetch global proibido');
  };
});
after(() => {
  globalThis.fetch = fetchOriginal;
});

// A falha é sempre a mesma: 502, mensagem fixa; o motivo é um código fixo.
function recusa(motivo) {
  return (erro) => {
    assert.ok(erro instanceof ErroHttp, 'ErroHttp');
    assert.equal(erro.estado, 502);
    assert.equal(erro.message, MENSAGEM);
    assert.equal(erro.motivo, motivo);
    for (const segredo of [TOKEN, REFRESH, CODE, CLIENT_SECRET]) {
      assert.ok(!erro.message.includes(segredo) && !erro.motivo.includes(segredo));
    }
    return true;
  };
}

// ── validarRespostaDeToken ───────────────────────────────────────────────

test('resposta válida sem expiração: token não expirável, scope normalizado', () => {
  assert.deepEqual(
    validarRespostaDeToken({ access_token: TOKEN, scope: 'read_orders' }, AGORA),
    { access_token: TOKEN, scope: 'read_orders' },
  );
});

test('resposta válida com expiração: expires_at ISO e refresh_token', () => {
  const resultado = validarRespostaDeToken({
    access_token: TOKEN, scope: 'read_orders', expires_in: 3600,
    refresh_token: REFRESH, refresh_token_expires_in: 7200,
  }, AGORA);
  assert.deepEqual(resultado, {
    access_token: TOKEN,
    scope: 'read_orders',
    expires_at: new Date(AGORA.getTime() + 3600 * 1000).toISOString(),
    refresh_token: REFRESH,
  });
  // refresh_token_expires_in é opcional.
  assert.equal(validarRespostaDeToken({
    access_token: TOKEN, scope: 'read_orders', expires_in: 60, refresh_token: REFRESH,
  }, AGORA).refresh_token, REFRESH);
});

test('o corpo tem de ser um objeto simples', () => {
  for (const corpo of [null, undefined, 'texto', 42, true, [], [{ access_token: TOKEN }]]) {
    assert.throws(() => validarRespostaDeToken(corpo, AGORA), recusa('resposta_nao_objeto'));
  }
});

test('só as chaves conhecidas: qualquer campo novo falha fechado', () => {
  for (const extra of [{ associated_user: {} }, { foo: 1 }, { access_token_x: 'a' }, { scopes: 'read_orders' }]) {
    assert.throws(
      () => validarRespostaDeToken({ access_token: TOKEN, scope: 'read_orders', ...extra }, AGORA),
      recusa('resposta_chaves_desconhecidas'),
    );
  }
  // «__proto__» como chave própria (JSON.parse cria-a) também é desconhecida.
  assert.throws(
    () => validarRespostaDeToken(JSON.parse('{"__proto__":{"x":1},"access_token":"a","scope":"read_orders"}'), AGORA),
    recusa('resposta_chaves_desconhecidas'),
  );
});

test('access_token: string não vazia e até 4096 caracteres', () => {
  for (const access_token of [undefined, null, '', 42, {}, [TOKEN], 'a'.repeat(4097)]) {
    assert.throws(
      () => validarRespostaDeToken({ access_token, scope: 'read_orders' }, AGORA),
      recusa('sem_access_token'),
    );
  }
  assert.equal(
    validarRespostaDeToken({ access_token: 'a'.repeat(4096), scope: 'read_orders' }, AGORA)
      .access_token.length, 4096,
  );
});

test('scope: tem de conter read_orders e não pode conter mais nada', () => {
  const com = (scope) => () => validarRespostaDeToken({ access_token: TOKEN, scope }, AGORA);
  assert.throws(com(undefined), recusa('scope_ausente'));
  assert.throws(com(null), recusa('scope_ausente'));
  assert.throws(com(['read_orders']), recusa('scope_ausente'));
  for (const scope of ['', 'write_orders', 'read_products', 'read_all_orders', 'READ_ORDERS',
    ' read_orders', 'read_orders ', 'read_order', 'write_orders,read_products']) {
    assert.throws(com(scope), recusa('scope_sem_read_orders'), JSON.stringify(scope));
  }
  for (const scope of ['read_orders,write_orders', 'write_orders,read_orders', 'read_orders,',
    ',read_orders', 'read_orders,read_orders', 'read_orders, write_orders', 'read_orders,read_all_orders']) {
    assert.throws(com(scope), recusa('scope_extra'), JSON.stringify(scope));
  }
});

test('expiração: expires_in e refresh_token vêm juntos, com valores válidos', () => {
  const base = { access_token: TOKEN, scope: 'read_orders' };
  const com = (extra) => () => validarRespostaDeToken({ ...base, ...extra }, AGORA);
  // expires_in sem refresh_token, e refresh_token sem expires_in.
  assert.throws(com({ expires_in: 3600 }), recusa('refresh_token_invalido'));
  assert.throws(com({ refresh_token: REFRESH }), recusa('expiracao_invalida'));
  assert.throws(com({ refresh_token_expires_in: 100 }), recusa('expiracao_invalida'));
  for (const expires_in of [0, -1, 1.5, '3600', null, NaN, Infinity, 3600 * 24 * 365 * 11]) {
    assert.throws(
      com({ expires_in, refresh_token: REFRESH }), recusa('expiracao_invalida'), String(expires_in),
    );
  }
  for (const refresh_token of ['', null, 42, 'a'.repeat(4097)]) {
    assert.throws(com({ expires_in: 60, refresh_token }), recusa('refresh_token_invalido'));
  }
  for (const refresh_token_expires_in of [0, -5, 2.5, '60', null]) {
    assert.throws(
      com({ expires_in: 60, refresh_token: REFRESH, refresh_token_expires_in }),
      recusa('expiracao_invalida'),
    );
  }
});

// ── trocarCodigoPorToken ─────────────────────────────────────────────────

const resposta = (corpo, init) => new Response(
  typeof corpo === 'string' ? corpo : JSON.stringify(corpo), init,
);

function trocar(buscar, extra = {}) {
  return trocarCodigoPorToken({
    shop: SHOP, clientId: 'cliente-1', clientSecret: CLIENT_SECRET, code: CODE, buscar, agora: AGORA,
    ...extra,
  });
}

test('uma só chamada, ao URL exato, com o corpo certo e sem seguir redirects', async () => {
  const chamadas = [];
  const buscar = async (url, init) => {
    chamadas.push({ url, init });
    return resposta({ access_token: TOKEN, scope: 'read_orders' });
  };
  assert.deepEqual(await trocar(buscar), { access_token: TOKEN, scope: 'read_orders' });

  assert.equal(chamadas.length, 1);
  const [{ url, init }] = chamadas;
  assert.equal(url, URL_TROCA);
  assert.ok(!url.includes('?') && !url.includes(CODE) && !url.includes(CLIENT_SECRET));
  assert.equal(init.method, 'POST');
  assert.equal(init.redirect, 'manual');
  assert.ok(init.signal instanceof AbortSignal);
  assert.equal(init.headers['Content-Type'], 'application/x-www-form-urlencoded');
  assert.ok(init.body instanceof URLSearchParams);
  assert.deepEqual([...init.body.entries()], [
    ['client_id', 'cliente-1'], ['client_secret', CLIENT_SECRET], ['code', CODE],
  ]);
  assert.equal(chamadasDeFetchGlobal, 0);
});

test('o timeout por omissão é curto e o limite de resposta é 16 KiB', () => {
  assert.equal(TIMEOUT_TROCA_MS, 5000);
  assert.equal(MAX_RESPOSTA_TOKEN, 16 * 1024);
});

test('a resposta com expiração devolve expires_at e refresh_token', async () => {
  const buscar = async () => resposta({
    access_token: TOKEN, scope: 'read_orders', expires_in: 3600, refresh_token: REFRESH,
    refresh_token_expires_in: 86400,
  });
  const token = await trocar(buscar);
  assert.equal(token.expires_at, new Date(AGORA.getTime() + 3600_000).toISOString());
  assert.equal(token.refresh_token, REFRESH);
});

test('uma shop não canónica é erro de quem chama: nada é pedido', async () => {
  let chamadas = 0;
  const buscar = async () => { chamadas += 1; return resposta({}); };
  for (const shop of ['Loja-X.myshopify.com', 'https://loja-x.myshopify.com', 'evil.com', undefined]) {
    await assert.rejects(trocar(buscar, { shop }), TypeError);
  }
  await assert.rejects(trocar(undefined), TypeError);
  assert.equal(chamadas, 0);
});

test('falhas da troca: HTTP, JSON, forma, scope, redirect, tamanho — todas fechadas', async () => {
  const casos = [
    ['HTTP 400', () => resposta({ error: 'invalid_request' }, { status: 400 }), 'troca_http'],
    ['HTTP 401', () => resposta('', { status: 401 }), 'troca_http'],
    ['HTTP 500', () => resposta('boom', { status: 500 }), 'troca_http'],
    ['redirect 302', () => new Response(null, { status: 302, headers: { Location: 'https://evil.example/' } }), 'troca_http'],
    ['redirect 307', () => new Response(null, { status: 307, headers: { Location: URL_TROCA } }), 'troca_http'],
    ['sem resposta', () => undefined, 'troca_http'],
    ['JSON inválido', () => resposta('isto não é json'), 'resposta_json_invalido'],
    ['corpo vazio', () => resposta(''), 'resposta_json_invalido'],
    ['sem access_token', () => resposta({ scope: 'read_orders' }), 'sem_access_token'],
    ['scope sem read_orders', () => resposta({ access_token: TOKEN, scope: 'write_orders' }), 'scope_sem_read_orders'],
    ['scope com extra', () => resposta({ access_token: TOKEN, scope: 'read_orders,write_orders' }), 'scope_extra'],
    ['expiração malformada', () => resposta({
      access_token: TOKEN, scope: 'read_orders', expires_in: 'amanhã', refresh_token: REFRESH,
    }), 'expiracao_invalida'],
    ['resposta enorme', () => resposta(JSON.stringify({
      access_token: TOKEN, scope: 'read_orders', lixo: 'x'.repeat(MAX_RESPOSTA_TOKEN),
    })), 'resposta_ilegivel_ou_grande'],
    ['rede', () => { throw new TypeError('fetch failed'); }, 'troca_rede'],
  ];
  for (const [nome, comportamento, motivo] of casos) {
    let chamadas = 0;
    const buscar = async () => { chamadas += 1; return comportamento(); };
    await assert.rejects(trocar(buscar), recusa(motivo), nome);
    assert.equal(chamadas, 1, nome); // nunca há segunda tentativa
  }
});

test('timeout: um fetch que nunca responde falha ao fim de timeoutMs', async () => {
  // O timer do AbortSignal.timeout não segura o processo: este segura-o.
  const vivo = setTimeout(() => {}, 5000);
  try {
    const buscar = (url, init) => new Promise((resolver, rejeitar) => {
      init.signal.addEventListener('abort', () => rejeitar(init.signal.reason));
    });
    const inicio = Date.now();
    await assert.rejects(trocar(buscar, { timeoutMs: 20 }), recusa('troca_timeout'));
    assert.ok(Date.now() - inicio < 4000, 'o timeout não foi respeitado');
  } finally {
    clearTimeout(vivo);
  }
});

test('o corpo enorme não é materializado: a leitura corta ao limite', async () => {
  let lidos = 0;
  const corpo = new ReadableStream({
    pull(controlador) {
      lidos += 1;
      controlador.enqueue(new Uint8Array(4096).fill(120));
      if (lidos > 1000) controlador.close();
    },
  });
  const buscar = async () => new Response(corpo, { status: 200 });
  await assert.rejects(trocar(buscar), recusa('resposta_ilegivel_ou_grande'));
  assert.ok(lidos < 100, `leu ${lidos} pedaços de um corpo ilimitado`);
});

// ── renovarToken (MRA-06) ────────────────────────────────────────────────

const REFRESH_NOVO = 'shprt_refresh_novo_1122334455';
const corpoRefresh = (extra = {}) => ({
  access_token: TOKEN, scope: 'read_orders', expires_in: 3600, refresh_token: REFRESH_NOVO, ...extra,
});

function renovar(buscar, extra = {}) {
  return renovarToken({
    shop: SHOP, clientId: 'cliente-1', clientSecret: CLIENT_SECRET, refreshToken: REFRESH,
    buscar, relogio: () => AGORA, ...extra,
  });
}

test('renovarToken: uma só chamada, ao URL exato, com o corpo certo e nada no URL', async () => {
  const chamadas = [];
  const buscar = async (url, init) => {
    chamadas.push({ url, init });
    return resposta(corpoRefresh());
  };
  assert.deepEqual(await renovar(buscar), {
    access_token: TOKEN,
    scope: 'read_orders',
    expires_at: new Date(AGORA.getTime() + 3600_000).toISOString(),
    refresh_token: REFRESH_NOVO,
  });

  assert.equal(chamadas.length, 1);
  const [{ url, init }] = chamadas;
  assert.equal(url, URL_TROCA);
  assert.ok(!url.includes('?') && !url.includes(REFRESH) && !url.includes(CLIENT_SECRET));
  assert.equal(init.method, 'POST');
  assert.equal(init.redirect, 'manual');
  assert.ok(init.signal instanceof AbortSignal);
  assert.equal(init.headers['Content-Type'], 'application/x-www-form-urlencoded');
  assert.ok(init.body instanceof URLSearchParams);
  assert.deepEqual([...init.body.entries()], [
    ['client_id', 'cliente-1'], ['client_secret', CLIENT_SECRET],
    ['grant_type', 'refresh_token'], ['refresh_token', REFRESH],
  ]);
  assert.equal(chamadasDeFetchGlobal, 0);
});

test('renovarToken: 401 e 400 invalid_grant são refresh_recusado', async () => {
  const casos = [
    ['401 sem corpo', () => resposta('', { status: 401 })],
    ['401 com corpo', () => resposta({ error: 'invalid_client' }, { status: 401 })],
    ['400 invalid_grant', () => resposta({ error: 'invalid_grant' }, { status: 400 })],
    ['400 invalid_grant com descrição', () => resposta({
      error: 'invalid_grant', error_description: 'The refresh token is invalid.',
    }, { status: 400 })],
  ];
  for (const [nome, comportamento] of casos) {
    let chamadas = 0;
    const buscar = async () => { chamadas += 1; return comportamento(); };
    await assert.rejects(renovar(buscar), recusa('refresh_recusado'), nome);
    assert.equal(chamadas, 1, nome);
  }
});

test('renovarToken: todo o resto que não é ok é troca_http (ou rede e timeout)', async () => {
  const casos = [
    ['400 de outro erro', () => resposta({ error: 'invalid_request' }, { status: 400 })],
    ['400 invalid_client', () => resposta({ error: 'invalid_client' }, { status: 400 })],
    ['400 sem JSON', () => resposta('isto não é json', { status: 400 })],
    ['400 vazio', () => resposta('', { status: 400 })],
    ['400 com JSON não objeto', () => resposta('null', { status: 400 })],
    ['400 enorme', () => resposta(JSON.stringify({
      error: 'invalid_grant', lixo: 'x'.repeat(MAX_RESPOSTA_TOKEN),
    }), { status: 400 })],
    ['403', () => resposta('', { status: 403 })],
    ['404', () => resposta('', { status: 404 })],
    ['429', () => resposta('', { status: 429 })],
    ['500', () => resposta('boom', { status: 500 })],
    ['503', () => resposta('', { status: 503 })],
    ['redirect 302', () => new Response(null, { status: 302, headers: { Location: 'https://evil.example/' } })],
    ['sem resposta', () => undefined],
  ];
  for (const [nome, comportamento] of casos) {
    let chamadas = 0;
    const buscar = async () => { chamadas += 1; return comportamento(); };
    await assert.rejects(renovar(buscar), recusa('troca_http'), nome);
    assert.equal(chamadas, 1, nome);
  }
  await assert.rejects(
    renovar(async () => { throw new TypeError('fetch failed'); }), recusa('troca_rede'),
  );
});

test('renovarToken: timeout de um fetch que nunca responde', async () => {
  const vivo = setTimeout(() => {}, 5000);
  try {
    const buscar = (url, init) => new Promise((resolver, rejeitar) => {
      init.signal.addEventListener('abort', () => rejeitar(init.signal.reason));
    });
    await assert.rejects(renovar(buscar, { timeoutMs: 20 }), recusa('troca_timeout'));
  } finally {
    clearTimeout(vivo);
  }
});

test('renovarToken: resposta sem expiração ou sem refresh_token é refresh_sem_expiracao', async () => {
  const buscar = async () => resposta({ access_token: TOKEN, scope: 'read_orders' });
  await assert.rejects(renovar(buscar), recusa('refresh_sem_expiracao'));
});

test('renovarToken: a resposta é validada como na troca (scope, chaves, forma, tamanho)', async () => {
  const casos = [
    ['scope extra', corpoRefresh({ scope: 'read_orders,write_orders' }), 'scope_extra'],
    ['scope em falta', (() => { const { scope, ...resto } = corpoRefresh(); return resto; })(), 'scope_ausente'],
    ['scope errado', corpoRefresh({ scope: 'write_orders' }), 'scope_sem_read_orders'],
    ['chave desconhecida', corpoRefresh({ associated_user: {} }), 'resposta_chaves_desconhecidas'],
    ['sem access_token', corpoRefresh({ access_token: '' }), 'sem_access_token'],
    ['expiração inválida', corpoRefresh({ expires_in: 'amanhã' }), 'expiracao_invalida'],
    ['refresh_token inválido', corpoRefresh({ refresh_token: '' }), 'refresh_token_invalido'],
    ['não objeto', [corpoRefresh()], 'resposta_nao_objeto'],
  ];
  for (const [nome, corpo, motivo] of casos) {
    await assert.rejects(renovar(async () => resposta(corpo)), recusa(motivo), nome);
  }
  await assert.rejects(renovar(async () => resposta('isto não é json')), recusa('resposta_json_invalido'));
  await assert.rejects(
    renovar(async () => resposta(JSON.stringify(corpoRefresh({ lixo: 'x'.repeat(MAX_RESPOSTA_TOKEN) })))),
    recusa('resposta_ilegivel_ou_grande'),
  );
});

test('renovarToken: argumentos inválidos são erro de quem chama e não tocam na rede', async () => {
  let chamadas = 0;
  const buscar = async () => { chamadas += 1; return resposta(corpoRefresh()); };
  for (const refreshToken of [undefined, null, '', 42, {}, 'a'.repeat(4097)]) {
    await assert.rejects(renovar(buscar, { refreshToken }), TypeError, String(refreshToken));
  }
  for (const shop of ['Loja-X.myshopify.com', 'https://loja-x.myshopify.com', 'evil.com', undefined]) {
    await assert.rejects(renovar(buscar, { shop }), TypeError);
  }
  await assert.rejects(renovar(undefined), TypeError);
  assert.equal(chamadas, 0);
});

test('renovarToken: expires_at parte do relógio lido DEPOIS da resposta', async () => {
  let agora = AGORA;
  let leituras = 0;
  const relogio = () => { leituras += 1; return agora; };
  // A resposta demora 4 s: o relógio avança durante a chamada.
  const buscar = async () => {
    agora = new Date(AGORA.getTime() + 4000);
    return resposta(corpoRefresh({ expires_in: 1 }));
  };
  const novo = await renovar(buscar, { relogio });
  assert.equal(novo.expires_at, new Date(AGORA.getTime() + 4000 + 1000).toISOString());
  assert.equal(leituras, 1, 'o relógio é lido uma só vez, depois da resposta');
});

test('renovarToken: o relógio em falta ou que não é uma função é erro de quem chama, sem rede', async () => {
  let chamadas = 0;
  const buscar = async () => { chamadas += 1; return resposta(corpoRefresh()); };
  for (const relogio of [undefined, null, AGORA, AGORA.toISOString(), 42, {}]) {
    await assert.rejects(renovar(buscar, { relogio }), TypeError, String(relogio));
  }
  assert.equal(chamadas, 0);
});

test('nenhuma troca tocou no fetch global', () => {
  assert.equal(chamadasDeFetchGlobal, 0);
});
