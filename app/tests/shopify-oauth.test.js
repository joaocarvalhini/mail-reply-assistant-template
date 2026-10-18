// MRA-02 — primitivas do OAuth Shopify: shop, HMAC do callback e state de uso
// único (src/shopify-oauth.js). Sem rede: a D1 é a em memória sobre SQL real.

import assert from 'node:assert/strict';
import test from 'node:test';
import { createHmac } from 'node:crypto';

import { hashDeToken } from '../src/agente.js';
import { registoStatement } from '../src/audit.js';
import { ErroHttp } from '../src/http.js';
import {
  MAX_STATES_VIVOS, NOME_COOKIE_STATE, SCOPE_SHOPIFY, TTL_STATE_MS, apagarCookieState,
  canonicalizarShop, configShopify, consumirState, gerarState, hashDoState, igualdadeConstante,
  iniciarState, lerBindingsDoCookie, lerCookieState, purgarStatesExpirados, urlDeAutorizacao,
  verificarHmacShopify,
} from '../src/shopify-oauth.js';
import { d1Memoria } from './d1-memoria.js';
import { AGORA, CONFIG_SHOPIFY_TESTE, criarLoja, criarUtilizador } from './helpers.js';

// ── a shop ───────────────────────────────────────────────────────────────

test('shop válida: só <handle>.myshopify.com', () => {
  for (const shop of [
    'loja-a.myshopify.com', 'a.myshopify.com', '0loja.myshopify.com', 'a-b-c.myshopify.com',
    `${'a'.repeat(63)}.myshopify.com`,
  ]) {
    assert.equal(canonicalizarShop(shop), shop, shop);
  }
});

test('canonicalização: só as maiúsculas ASCII são dobradas', () => {
  assert.equal(canonicalizarShop('Loja-A.MyShopify.COM'), 'loja-a.myshopify.com');
  assert.equal(canonicalizarShop('LOJA.MYSHOPIFY.COM'), 'loja.myshopify.com');
  // Idempotente: a forma canónica é um ponto fixo.
  const canonica = canonicalizarShop('Loja-A.myshopify.com');
  assert.equal(canonicalizarShop(canonica), canonica);
});

test('shop inválida: formatos ambíguos, URLs, subdomínios e valores não canónicos', () => {
  const invalidas = [
    '', ' ', ' loja.myshopify.com', 'loja.myshopify.com ', 'loja .myshopify.com',
    'loja.myshopify.com\n', 'loja.myshopify.com\u0000', '\tloja.myshopify.com',
    'loja.myshopify.com.', '.myshopify.com', 'myshopify.com',
    'https://loja.myshopify.com', 'http://loja.myshopify.com', '//loja.myshopify.com',
    'loja.myshopify.com/admin', 'loja.myshopify.com/', 'loja.myshopify.com:443',
    'user@loja.myshopify.com', 'loja.myshopify.com?x=1', 'loja.myshopify.com#x',
    'loja.myshopify.com%00', 'loja%2emyshopify.com',
    'a.loja.myshopify.com', 'loja.myshopify.com.evil.com', 'evil.com/loja.myshopify.com',
    'loja.evil.com', 'lojamyshopify.com', 'loja.shopify.com', 'loja.myshopify.co',
    'loja.myshopify.com.br', 'loja.myshopify.org',
    '-loja.myshopify.com', 'loja-.myshopify.com', 'loja_x.myshopify.com', 'loja*.myshopify.com',
    `${'a'.repeat(64)}.myshopify.com`, 'xn--loja.myshopify.com',
    'lojá.myshopify.com', 'Kloja.myshopify.com', // sinal Kelvin: não vira «k»
    'ｌoja.myshopify.com', 'loja.myshopify。com', 'loja​.myshopify.com',
    null, undefined, 123, {}, ['loja.myshopify.com'], true,
  ];
  for (const shop of invalidas) assert.equal(canonicalizarShop(shop), null, JSON.stringify(shop));
});

// ── o HMAC do callback ───────────────────────────────────────────────────

const SEGREDO_SHOPIFY = 'shpss_segredo_de_teste_da_app';
const hmacHex = (segredo, mensagem) => createHmac('sha256', segredo).update(mensagem).digest('hex');

const PARAMETROS = {
  code: 'abc123', host: 'bG9qYS5teXNob3BpZnkuY29tL2FkbWlu', shop: 'loja-a.myshopify.com',
  state: 'estado-x', timestamp: '1700000000',
};
const MENSAGEM = 'code=abc123&host=bG9qYS5teXNob3BpZnkuY29tL2FkbWlu&shop=loja-a.myshopify.com'
  + '&state=estado-x&timestamp=1700000000';

function comHmac(parametros, hmac) {
  const p = new URLSearchParams(parametros);
  p.append('hmac', hmac);
  return p;
}

test('HMAC válido: ordem lexicográfica, sem o hmac, qualquer posição do hmac', async () => {
  const hmac = hmacHex(SEGREDO_SHOPIFY, MENSAGEM);
  assert.equal(await verificarHmacShopify(comHmac(PARAMETROS, hmac), SEGREDO_SHOPIFY), true);
  // A query chega por qualquer ordem, com ou sem «?», e como URL.
  const embaralhada = `hmac=${hmac}&timestamp=1700000000&state=estado-x&shop=loja-a.myshopify.com`
    + '&host=bG9qYS5teXNob3BpZnkuY29tL2FkbWlu&code=abc123';
  assert.equal(await verificarHmacShopify(embaralhada, SEGREDO_SHOPIFY), true);
  assert.equal(await verificarHmacShopify(`?${embaralhada}`, SEGREDO_SHOPIFY), true);
  assert.equal(
    await verificarHmacShopify(new URL(`https://app.exemplo/cb?${embaralhada}`), SEGREDO_SHOPIFY), true,
  );
  // O hex é hex: maiúsculas representam os mesmos bytes.
  assert.equal(await verificarHmacShopify(comHmac(PARAMETROS, hmac.toUpperCase()), SEGREDO_SHOPIFY), true);
});

test('HMAC: `%`, `&` e `=` são escapados na mensagem como a Shopify os escapa', async () => {
  const p = new URLSearchParams({ shop: 'loja-a.myshopify.com', state: 'a%b&c' });
  p.append('k=x', 'v');
  const certa = 'k%3Dx=v&shop=loja-a.myshopify.com&state=a%25b%26c';
  assert.equal(await verificarHmacShopify(comHmac(p, hmacHex(SEGREDO_SHOPIFY, certa)), SEGREDO_SHOPIFY), true);
  // O mesmo HMAC sobre a mensagem SEM escapar não é o contrato.
  const crua = 'k=x=v&shop=loja-a.myshopify.com&state=a%b&c';
  assert.equal(await verificarHmacShopify(comHmac(p, hmacHex(SEGREDO_SHOPIFY, crua)), SEGREDO_SHOPIFY), false);
});

test('HMAC adulterado: parâmetro alterado, acrescentado, removido, hmac alterado, segredo errado', async () => {
  const hmac = hmacHex(SEGREDO_SHOPIFY, MENSAGEM);
  const verificar = (p, segredo = SEGREDO_SHOPIFY) => verificarHmacShopify(p, segredo);

  for (const [chave, valor] of [['code', 'outro'], ['shop', 'loja-b.myshopify.com'],
    ['state', 'estado-y'], ['timestamp', '1700000001'], ['host', 'xxxx']]) {
    assert.equal(await verificar(comHmac({ ...PARAMETROS, [chave]: valor }, hmac)), false, chave);
  }
  assert.equal(await verificar(comHmac({ ...PARAMETROS, extra: '1' }, hmac)), false, 'acrescentado');
  const semCode = { ...PARAMETROS };
  delete semCode.code;
  assert.equal(await verificar(comHmac(semCode, hmac)), false, 'removido');

  const ultimo = hmac.slice(-1) === '0' ? '1' : '0';
  assert.equal(await verificar(comHmac(PARAMETROS, hmac.slice(0, -1) + ultimo)), false, 'hmac alterado');
  assert.equal(await verificar(comHmac(PARAMETROS, hmac), 'outro-segredo'), false, 'segredo errado');
  // O HMAC de uma shop NÃO valida a mesma mensagem com a shop trocada.
  assert.equal(await verificar(comHmac({ ...PARAMETROS, shop: 'loja-b.myshopify.com' }, hmac)), false);
});

test('HMAC ausente, vazio ou malformado: false', async () => {
  const hmac = hmacHex(SEGREDO_SHOPIFY, MENSAGEM);
  assert.equal(await verificarHmacShopify(new URLSearchParams(PARAMETROS), SEGREDO_SHOPIFY), false);
  assert.equal(await verificarHmacShopify('', SEGREDO_SHOPIFY), false);
  assert.equal(await verificarHmacShopify(undefined, SEGREDO_SHOPIFY), false);
  for (const mau of ['', hmac.slice(0, 63), `${hmac}0`, `${hmac.slice(0, 63)}g`, ` ${hmac.slice(1)}`,
    `0x${hmac.slice(2)}`]) {
    assert.equal(await verificarHmacShopify(comHmac(PARAMETROS, mau), SEGREDO_SHOPIFY), false, mau);
  }
});

test('HMAC: hmac repetido ou parâmetro repetido são ambíguos e falham', async () => {
  const hmac = hmacHex(SEGREDO_SHOPIFY, MENSAGEM);
  const duplo = comHmac(PARAMETROS, hmac);
  duplo.append('hmac', hmac);
  assert.equal(await verificarHmacShopify(duplo, SEGREDO_SHOPIFY), false);

  const repetido = comHmac(PARAMETROS, hmac);
  repetido.append('code', 'abc123');
  assert.equal(await verificarHmacShopify(repetido, SEGREDO_SHOPIFY), false);
});

test('HMAC: segredo em falta é erro de configuração, não uma verificação falhada', async () => {
  const p = comHmac(PARAMETROS, hmacHex(SEGREDO_SHOPIFY, MENSAGEM));
  for (const segredo of ['', undefined, null, 42]) {
    await assert.rejects(verificarHmacShopify(p, segredo), TypeError);
  }
});

test('igualdadeConstante: iguais, diferentes, comprimentos e tipos', () => {
  assert.equal(igualdadeConstante('abc', 'abc'), true);
  assert.equal(igualdadeConstante('', ''), true);
  assert.equal(igualdadeConstante('abc', 'abd'), false);
  assert.equal(igualdadeConstante('abc', 'abcd'), false);
  assert.equal(igualdadeConstante('abcd', 'abc'), false);
  assert.equal(igualdadeConstante('abc', ''), false);
  assert.equal(igualdadeConstante('aé', 'ae'), false);
  assert.equal(igualdadeConstante('abc', undefined), false);
  assert.equal(igualdadeConstante(null, null), false);
  assert.equal(igualdadeConstante(1, 1), false);
});

// ── o state ──────────────────────────────────────────────────────────────

const SEGREDO_COOKIE = 'segredo-dedicado-do-cookie-oauth-0123456789';
const BASE = {
  shop: 'loja-a.myshopify.com', storeId: 'loja-a', userId: 'user-1', segredo: SEGREDO_COOKIE,
};
const MENSAGEM_RECUSA = 'Pedido de instalação Shopify inválido ou expirado.';
const MOTIVO_GASTO = 'state_desconhecido_usado_ou_expirado';

async function cenario() {
  const db = d1Memoria();
  await criarLoja(db, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  await criarLoja(db, { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' });
  await criarUtilizador(db, { id: 'user-1', email: 'ana@loja.example' });
  await criarUtilizador(db, { id: 'user-2', email: 'rui@loja.example' });
  return db;
}

const emitir = (db, extra = {}) => iniciarState(db, { ...BASE, agora: AGORA, ...extra });
const consumir = (db, emitido, extra = {}) => consumirState(db, {
  state: emitido.state, cookie: emitido.cookie.valor, ...BASE, agora: AGORA, ...extra,
});
const depois = (ms) => new Date(AGORA.getTime() + ms);
const contar = async (db) => (await db.prepare('SELECT COUNT(*) AS n FROM shopify_oauth_states').first()).n;

// A recusa é sempre a mesma (400, mensagem fixa); o motivo só serve ao log.
async function recusado(promessa, motivo) {
  await assert.rejects(promessa, (erro) => {
    assert.ok(erro instanceof ErroHttp, 'ErroHttp');
    assert.equal(erro.estado, 400);
    assert.equal(erro.message, MENSAGEM_RECUSA);
    if (motivo) assert.equal(erro.motivo, motivo);
    return true;
  });
}

const trocarPrimeiroCaractere = (texto) => `${texto[0] === 'A' ? 'B' : 'A'}${texto.slice(1)}`;
const b64url = (texto) => Buffer.from(texto, 'utf8').toString('base64url');

test('gerarState: 256 bits de CSPRNG, base64url, sem repetições', () => {
  const vistos = new Set();
  for (let i = 0; i < 500; i++) {
    const state = gerarState();
    assert.match(state, /^[A-Za-z0-9_-]{43}$/);
    assert.equal(Buffer.from(state, 'base64url').length, 32);
    vistos.add(state);
  }
  assert.equal(vistos.size, 500);
});

test('hashDoState: SHA-256 hex com domínio próprio, distinto do hash de token', async () => {
  const state = gerarState();
  const hash = await hashDoState(state);
  assert.match(hash, /^[0-9a-f]{64}$/);
  assert.equal(hash, await hashDoState(state));
  assert.notEqual(hash, state);
  assert.notEqual(hash, await hashDeToken(state));
  assert.notEqual(hash, await hashDoState(gerarState()));
});

test('iniciarState: grava só o hash e os bindings, com TTL de 5 minutos', async () => {
  const db = await cenario();
  const emitido = await emitir(db, { shop: 'Loja-A.MyShopify.com' });

  assert.match(emitido.state, /^[A-Za-z0-9_-]{43}$/);
  assert.equal(emitido.expiraEm.toISOString(), depois(TTL_STATE_MS).toISOString());
  assert.equal(TTL_STATE_MS, 5 * 60 * 1000);

  const linhas = db.sqlite.prepare('SELECT * FROM shopify_oauth_states').all();
  assert.equal(linhas.length, 1);
  assert.deepEqual({ ...linhas[0] }, {
    state_hash: await hashDoState(emitido.state),
    shop: 'loja-a.myshopify.com', // canónica
    store_id: 'loja-a',
    user_id: 'user-1',
    criado_em: AGORA.toISOString(),
    expira_em: depois(TTL_STATE_MS).toISOString(),
  });
  // O state em claro nunca chega à D1, em coluna nenhuma.
  for (const valor of Object.values(linhas[0])) assert.ok(!String(valor).includes(emitido.state));
});

test('o cookie do state: nome __Host-, HttpOnly, Secure, SameSite=Lax, Path=/, sem Domain, 5 min', async () => {
  const db = await cenario();
  const { cookie } = await emitir(db);
  assert.equal(cookie.nome, NOME_COOKIE_STATE);
  assert.ok(NOME_COOKIE_STATE.startsWith('__Host-'));
  assert.ok(cookie.setCookie.startsWith(`${NOME_COOKIE_STATE}=${cookie.valor};`));
  const atributos = cookie.setCookie.split('; ').slice(1);
  assert.deepEqual(atributos, ['Max-Age=300', 'Path=/', 'HttpOnly', 'Secure', 'SameSite=Lax']);
  assert.ok(!/domain/i.test(cookie.setCookie));

  const apagar = apagarCookieState();
  assert.ok(apagar.startsWith(`${NOME_COOKIE_STATE}=;`));
  assert.deepEqual(apagar.split('; ').slice(1), ['Max-Age=0', 'Path=/', 'HttpOnly', 'Secure', 'SameSite=Lax']);
});

test('a chave do cookie é derivada: a assinatura não é o HMAC direto do segredo', async () => {
  const db = await cenario();
  const { cookie } = await emitir(db);
  const [payload, assinatura] = cookie.valor.split('.');
  const direto = createHmac('sha256', SEGREDO_COOKIE).update(payload).digest('base64url');
  assert.notEqual(assinatura, direto);
});

test('state válido: consumido uma vez, devolve os bindings e apaga a linha', async () => {
  const db = await cenario();
  const emitido = await emitir(db);
  assert.equal(await contar(db), 1);
  assert.deepEqual(await consumir(db, emitido), {
    shop: 'loja-a.myshopify.com', storeId: 'loja-a', userId: 'user-1',
  });
  assert.equal(await contar(db), 0);
});

test('state reutilizado: a segunda tentativa é recusada', async () => {
  const db = await cenario();
  const emitido = await emitir(db);
  await consumir(db, emitido);
  await recusado(consumir(db, emitido), MOTIVO_GASTO);
  await recusado(consumir(db, emitido, { agora: depois(1000) }), MOTIVO_GASTO);
});

test('callbacks concorrentes com o mesmo state: exatamente um tem sucesso', async () => {
  const db = await cenario();
  const emitido = await emitir(db);
  const resultados = await Promise.allSettled(
    Array.from({ length: 10 }, () => consumir(db, emitido)),
  );
  assert.equal(resultados.filter((r) => r.status === 'fulfilled').length, 1);
  const falhas = resultados.filter((r) => r.status === 'rejected');
  assert.equal(falhas.length, 9);
  for (const { reason } of falhas) {
    assert.ok(reason instanceof ErroHttp);
    assert.equal(reason.estado, 400);
    assert.equal(reason.motivo, MOTIVO_GASTO);
  }
  assert.equal(await contar(db), 0);
});

test('states diferentes não se afetam: cada um é consumido uma vez', async () => {
  const db = await cenario();
  const a = await emitir(db);
  const b = await emitir(db);
  assert.notEqual(a.state, b.state);
  await consumir(db, a);
  await consumir(db, b);
  await recusado(consumir(db, a), MOTIVO_GASTO);
});

test('state expirado: válido até ao último milissegundo, recusado a partir do instante de expiração', async () => {
  const db = await cenario();
  // 1 ms antes do limite: ainda vale.
  const limite = await emitir(db);
  await consumir(db, limite, { agora: depois(TTL_STATE_MS - 1) });
  // No instante exato de expiração: expirado.
  const exato = await emitir(db);
  await recusado(consumir(db, exato, { agora: depois(TTL_STATE_MS) }), 'cookie_expirado');
  // Depois: expirado.
  const tarde = await emitir(db);
  await recusado(consumir(db, tarde, { agora: depois(TTL_STATE_MS + 1) }), 'cookie_expirado');
  await recusado(consumir(db, tarde, { agora: depois(60 * 60 * 1000) }), 'cookie_expirado');
  // Imediatamente a seguir à emissão: vale.
  const logo = await emitir(db);
  await consumir(db, logo, { agora: AGORA });
});

test('relógio anterior à emissão: um cookie com prazo para além do TTL é recusado', async () => {
  const db = await cenario();
  const emitido = await emitir(db);
  await recusado(consumir(db, emitido, { agora: depois(-1000) }), 'cookie_expirado');
});

test('a D1 também impõe a expiração, independentemente do cookie', async () => {
  const db = await cenario();
  const emitido = await emitir(db);
  // A linha expira antes do cookie (p. ex. uma emissão com TTL mais curto).
  db.sqlite.prepare('UPDATE shopify_oauth_states SET expira_em = ?').run(depois(1000).toISOString());
  await recusado(consumir(db, emitido, { agora: depois(2000) }), MOTIVO_GASTO);
  await consumir(db, emitido, { agora: depois(999) });
});

test('state desconhecido: sem linha em D1 é recusado', async () => {
  const db = await cenario();
  const emitido = await emitir(db);
  db.sqlite.prepare('DELETE FROM shopify_oauth_states').run();
  await recusado(consumir(db, emitido), MOTIVO_GASTO);
});

test('state ligado à shop, à loja e ao utilizador: bindings errados falham', async () => {
  const db = await cenario();
  const emitido = await emitir(db);
  await recusado(consumir(db, emitido, { shop: 'loja-b.myshopify.com' }), 'binding_errado');
  await recusado(consumir(db, emitido, { storeId: 'loja-b' }), 'binding_errado');
  await recusado(consumir(db, emitido, { userId: 'user-2' }), 'binding_errado');
  await recusado(consumir(db, emitido, { shop: 'https://loja-a.myshopify.com' }), 'shop_invalida');
  await recusado(consumir(db, emitido, { shop: undefined }), 'shop_invalida');
  await recusado(consumir(db, emitido, { storeId: '' }), 'binding_em_falta');
  await recusado(consumir(db, emitido, { userId: undefined }), 'binding_em_falta');
  // A shop do callback pode vir em maiúsculas: a comparação é canónica.
  await consumir(db, emitido, { shop: 'LOJA-A.myshopify.com' });
});

test('os bindings valem também na D1: uma linha com outra shop, loja ou utilizador não é consumida', async () => {
  for (const [coluna, valor] of [['shop', 'loja-b.myshopify.com'], ['store_id', 'loja-b'],
    ['user_id', 'user-2']]) {
    const db = await cenario();
    const emitido = await emitir(db);
    db.sqlite.prepare(`UPDATE shopify_oauth_states SET ${coluna} = ?`).run(valor);
    await recusado(consumir(db, emitido), MOTIVO_GASTO);
    assert.equal(await contar(db), 1, coluna);
  }
});

test('o state da query tem de ser o nonce do cookie', async () => {
  const db = await cenario();
  const um = await emitir(db);
  const dois = await emitir(db);
  // O state de um fluxo com o cookie de outro.
  await recusado(consumirState(db, {
    state: dois.state, cookie: um.cookie.valor, ...BASE, agora: AGORA,
  }), 'state_diferente_do_cookie');
  // Um state bem formado mas inventado, e um com um carácter trocado.
  await recusado(consumir(db, um, { state: gerarState() }), 'state_diferente_do_cookie');
  await recusado(consumir(db, um, { state: trocarPrimeiroCaractere(um.state) }), 'state_diferente_do_cookie');
  // Nenhum destes gastou os states legítimos.
  await consumir(db, um);
  await consumir(db, dois);
});

test('state ausente ou malformado: falha fechado', async () => {
  const db = await cenario();
  const emitido = await emitir(db);
  for (const state of [undefined, null, '', 'curto', `${emitido.state}x`, emitido.state.slice(1),
    `${emitido.state.slice(0, 42)}=`, 42, {}, [emitido.state]]) {
    await recusado(consumir(db, emitido, { state }), 'state_ausente_ou_invalido');
  }
  await consumir(db, emitido);
});

test('cookie ausente: falha fechado', async () => {
  const db = await cenario();
  const emitido = await emitir(db);
  for (const cookie of [undefined, null, '', 42, {}]) {
    await recusado(consumir(db, emitido, { cookie }), 'cookie_ausente');
  }
  await consumir(db, emitido);
});

test('cookie adulterado: assinatura, payload, truncado, outro segredo, lixo', async () => {
  const db = await cenario();
  const emitido = await emitir(db);
  const [payload, assinatura] = emitido.cookie.valor.split('.');

  const adulterados = [
    `${payload}.${trocarPrimeiroCaractere(assinatura)}`,        // assinatura alterada
    `${trocarPrimeiroCaractere(payload)}.${assinatura}`,        // payload alterado
    `${payload}.${assinatura.slice(0, -1)}`,                    // assinatura truncada
    `${payload}.`, `.${assinatura}`, payload, assinatura,       // partes em falta
    `${payload}.${assinatura}.${assinatura}`,                   // partes a mais
    `${payload}.${assinatura}=`, `${payload}.${assinatura} `,   // fora do alfabeto
    'abc', '.', '..', 'a.b', 'x'.repeat(5000), `${payload}.${'A'.repeat(2000)}`,
  ];
  for (const cookie of adulterados) await recusado(consumir(db, emitido, { cookie }), 'cookie_invalido');

  // O payload com a shop trocada e a assinatura original: é a assinatura que o trava.
  const forjado = JSON.parse(Buffer.from(payload, 'base64url').toString('utf8'));
  forjado.s = 'loja-b.myshopify.com';
  await recusado(consumir(db, emitido, {
    cookie: `${b64url(JSON.stringify(forjado))}.${assinatura}`, shop: 'loja-b.myshopify.com',
  }), 'cookie_invalido');

  // Um cookie assinado com OUTRO segredo (nem a mesma estrutura o salva).
  const alheio = await emitir(db, { segredo: 'outro-segredo-dedicado-0123456789abcdef' });
  await recusado(consumir(db, emitido, { cookie: alheio.cookie.valor, state: alheio.state }), 'cookie_invalido');
  // O cookie legítimo, com o segredo certo, continua a valer.
  await consumir(db, emitido);
});

test('segredo do cookie em falta ou curto é erro de configuração', async () => {
  const db = await cenario();
  const emitido = await emitir(db);
  for (const segredo of [undefined, null, '', 'curto', 'x'.repeat(31), 42]) {
    await assert.rejects(emitir(db, { segredo }), TypeError);
    await assert.rejects(consumir(db, emitido, { segredo }), TypeError);
  }
  assert.equal(await contar(db), 1); // nenhuma das emissões falhadas gravou
});

test('iniciarState recusa shop, loja ou utilizador inválidos sem gravar nada', async () => {
  const db = await cenario();
  for (const extra of [{ shop: 'https://loja-a.myshopify.com' }, { shop: 'evil.com' }, { shop: undefined },
    { storeId: '' }, { storeId: undefined }, { userId: '' }, { userId: undefined }]) {
    await assert.rejects(emitir(db, extra), (erro) => erro instanceof ErroHttp && erro.estado === 400);
  }
  assert.equal(await contar(db), 0);
});

test('iniciarState exige loja e utilizador existentes (FK): sem linha órfã', async () => {
  const db = await cenario();
  await assert.rejects(emitir(db, { storeId: 'loja-inexistente' }));
  await assert.rejects(emitir(db, { userId: 'user-inexistente' }));
  assert.equal(await contar(db), 0);
});

test('as linhas expiradas são purgadas na emissão seguinte e nunca são consumíveis', async () => {
  const db = await cenario();
  const velho = await emitir(db);
  const novo = await emitir(db, { agora: depois(TTL_STATE_MS + 1000) });
  assert.equal(await contar(db), 1);
  await recusado(consumir(db, velho, { agora: depois(TTL_STATE_MS + 1000) }), 'cookie_expirado');
  await consumir(db, novo, { agora: depois(TTL_STATE_MS + 1000) });

  const ultimo = await emitir(db);
  await purgarStatesExpirados(db, depois(TTL_STATE_MS - 1));
  assert.equal(await contar(db), 1);
  await purgarStatesExpirados(db, depois(TTL_STATE_MS));
  assert.equal(await contar(db), 0);
  await recusado(consumir(db, ultimo), MOTIVO_GASTO);
});

test('lerCookieState: extrai o valor do header Cookie; ausente ou repetido é null', () => {
  const nome = NOME_COOKIE_STATE;
  assert.equal(lerCookieState(`${nome}=abc.def`), 'abc.def');
  assert.equal(lerCookieState(`a=1; ${nome}=abc.def; b=2`), 'abc.def');
  assert.equal(lerCookieState(`a=1;${nome}=abc.def`), 'abc.def');
  assert.equal(lerCookieState('a=1; b=2'), null);
  assert.equal(lerCookieState(`x${nome}=abc`), null);
  assert.equal(lerCookieState(`${nome}=`), null);
  assert.equal(lerCookieState(`${nome}=um; ${nome}=dois`), null);
  assert.equal(lerCookieState(''), null);
  assert.equal(lerCookieState(null), null);
  assert.equal(lerCookieState(undefined), null);
});

// ── MRA-03: configuração, URL de autorização e teto de states vivos ──────

test('configShopify: devolve a configuração completa e forte', () => {
  const c = configShopify(CONFIG_SHOPIFY_TESTE);
  assert.deepEqual(c, {
    clientId: CONFIG_SHOPIFY_TESTE.SHOPIFY_CLIENT_ID,
    redirectUri: CONFIG_SHOPIFY_TESTE.SHOPIFY_REDIRECT_URI,
    clientSecret: CONFIG_SHOPIFY_TESTE.SHOPIFY_CLIENT_SECRET,
    segredoState: CONFIG_SHOPIFY_TESTE.SHOPIFY_OAUTH_STATE_SECRET,
  });
});

test('configShopify: var em falta, vazia ou fraca é erro de configuração', () => {
  const lancar = (env) => assert.throws(() => configShopify(env), /Shopify por configurar/);
  for (const chave of Object.keys(CONFIG_SHOPIFY_TESTE)) {
    for (const valor of [undefined, null, '', 42]) {
      lancar({ ...CONFIG_SHOPIFY_TESTE, [chave]: valor });
    }
  }
  lancar(undefined);
  lancar({});
  // Segredo do cookie curto, ou igual ao client secret (nunca o reutiliza).
  lancar({ ...CONFIG_SHOPIFY_TESTE, SHOPIFY_OAUTH_STATE_SECRET: 'x'.repeat(31) });
  const longo = 'segredo-partilhado-com-mais-de-32-caracteres-0123';
  lancar({
    ...CONFIG_SHOPIFY_TESTE, SHOPIFY_CLIENT_SECRET: longo, SHOPIFY_OAUTH_STATE_SECRET: longo,
  });
  // client_id fora do alfabeto; redirect_uri que não é https limpo.
  for (const clientId of ['com espaço', 'a&scope=write_orders', 'a=b', 'a/b']) {
    lancar({ ...CONFIG_SHOPIFY_TESTE, SHOPIFY_CLIENT_ID: clientId });
  }
  for (const redirectUri of ['http://app.exemplo/cb', 'app.exemplo/cb', '/api/shopify/callback',
    'https://app.exemplo/cb#frag', 'https://app.exemplo/cb#', 'https://u:p@app.exemplo/cb',
    'ftp://app.exemplo/cb', 'javascript:alert(1)']) {
    lancar({ ...CONFIG_SHOPIFY_TESTE, SHOPIFY_REDIRECT_URI: redirectUri });
  }
});

test('urlDeAutorizacao: exatamente client_id, scope=read_orders, redirect_uri e state', () => {
  const redirectUri = 'https://app.exemplo/api/shopify/callback?x=1&y=2';
  const state = gerarState();
  const url = new URL(urlDeAutorizacao({
    shop: 'loja-a.myshopify.com', clientId: 'cliente-1', redirectUri, state,
  }));
  assert.equal(url.origin, 'https://loja-a.myshopify.com');
  assert.equal(url.pathname, '/admin/oauth/authorize');
  assert.deepEqual([...url.searchParams.keys()], ['client_id', 'scope', 'redirect_uri', 'state']);
  assert.equal(url.searchParams.get('scope'), 'read_orders');
  assert.equal(SCOPE_SHOPIFY, 'read_orders');
  assert.equal(url.searchParams.get('redirect_uri'), redirectUri);
  assert.equal(url.searchParams.get('state'), state);
  assert.equal(url.searchParams.get('client_id'), 'cliente-1');
  assert.ok(!url.search.includes('grant_options'));
  assert.equal(url.hash, '');
});

test('urlDeAutorizacao: uma shop não canónica é erro de quem chama', () => {
  for (const shop of ['Loja-A.myshopify.com', 'https://loja-a.myshopify.com', 'evil.com', undefined]) {
    assert.throws(() => urlDeAutorizacao({
      shop, clientId: 'c', redirectUri: 'https://app.exemplo/cb', state: gerarState(),
    }), TypeError, String(shop));
  }
});

test('iniciarState com maxVivos: o teto é por loja+utilizador, atómico, e a expiração liberta', async () => {
  const db = await cenario();
  assert.equal(MAX_STATES_VIVOS, 5);
  const limitado = (extra = {}) => emitir(db, { maxVivos: MAX_STATES_VIVOS, ...extra });
  for (let i = 0; i < MAX_STATES_VIVOS; i++) await limitado();
  assert.equal(await contar(db), MAX_STATES_VIVOS);

  await assert.rejects(limitado(), (erro) => erro instanceof ErroHttp && erro.estado === 429);
  assert.equal(await contar(db), MAX_STATES_VIVOS); // o 6.º não gravou nada

  // O teto é de (loja, utilizador): outro utilizador e outra loja não são afetados.
  await limitado({ userId: 'user-2' });
  await limitado({ storeId: 'loja-b' });
  assert.equal(await contar(db), MAX_STATES_VIVOS + 2);

  // Pedidos concorrentes no teto: nenhum passa.
  const corrida = await Promise.allSettled(Array.from({ length: 5 }, () => limitado()));
  assert.ok(corrida.every((r) => r.status === 'rejected' && r.reason.estado === 429));

  // Passado o TTL as linhas deixam de contar e o pedido volta a passar.
  await limitado({ agora: depois(TTL_STATE_MS) });
  assert.equal(await contar(db), 1);
});

test('iniciarState: um maxVivos inválido é erro de programação e não grava', async () => {
  const db = await cenario();
  for (const maxVivos of [0, -1, 1.5, '5', null, NaN, Infinity]) {
    await assert.rejects(emitir(db, { maxVivos }), TypeError, String(maxVivos));
  }
  assert.equal(await contar(db), 0);
});

test('iniciarState sem maxVivos: não há teto', async () => {
  const db = await cenario();
  for (let i = 0; i < MAX_STATES_VIVOS + 3; i++) await emitir(db);
  assert.equal(await contar(db), MAX_STATES_VIVOS + 3);
});

// ── FIX-CP1: o state e o audit da emissão são tudo-ou-nada ───────────────────

const linhasDeAudit = (db) => db.sqlite.prepare('SELECT * FROM audit_log').all();
const auditoriaDeTeste = (db) => (guarda) => registoStatement(db, {
  storeId: 'loja-a', ator: 'user-1', acao: 'shopify.instalacao_iniciada',
  alvo: 'loja-a.myshopify.com', agora: AGORA, ...guarda,
});

test('iniciarState com auditoria: state e audit ficam juntos, e o audit só tem a ação e o alvo', async () => {
  const db = await cenario();
  const emitido = await emitir(db, { maxVivos: MAX_STATES_VIVOS, auditoria: auditoriaDeTeste(db) });
  assert.equal(await contar(db), 1);
  const audit = linhasDeAudit(db);
  assert.equal(audit.length, 1);
  assert.equal(audit[0].acao, 'shopify.instalacao_iniciada');
  assert.equal(audit[0].alvo, 'loja-a.myshopify.com');
  assert.ok(!JSON.stringify(audit).includes(emitido.state));
});

test('iniciarState com auditoria que falha: rejeita, não fica state e não conta para o teto', async () => {
  const db = await cenario();
  const falha = () => ({
    bind() { return this; },
    async run() { throw new Error('falha do audit'); },
  });
  for (let i = 0; i < MAX_STATES_VIVOS + 1; i++) {
    await assert.rejects(
      emitir(db, { maxVivos: MAX_STATES_VIVOS, auditoria: falha }),
      /falha do audit/,
    );
    assert.equal(await contar(db), 0, `tentativa ${i + 1}: ficou state vivo`);
  }
  assert.equal(linhasDeAudit(db).length, 0);

  // As falhas não contaram: o teto continua a ser o de MAX_STATES_VIVOS.
  for (let i = 0; i < MAX_STATES_VIVOS; i++) {
    await emitir(db, { maxVivos: MAX_STATES_VIVOS, auditoria: auditoriaDeTeste(db) });
  }
  assert.equal(await contar(db), MAX_STATES_VIVOS);
  assert.equal(linhasDeAudit(db).length, MAX_STATES_VIVOS);
});

test('iniciarState com auditoria no teto: 429 e nenhum audit novo', async () => {
  const db = await cenario();
  for (let i = 0; i < MAX_STATES_VIVOS; i++) {
    await emitir(db, { maxVivos: MAX_STATES_VIVOS, auditoria: auditoriaDeTeste(db) });
  }
  await assert.rejects(
    emitir(db, { maxVivos: MAX_STATES_VIVOS, auditoria: auditoriaDeTeste(db) }),
    (erro) => erro instanceof ErroHttp && erro.estado === 429,
  );
  assert.equal(await contar(db), MAX_STATES_VIVOS);
  assert.equal(linhasDeAudit(db).length, MAX_STATES_VIVOS);
});

test('iniciarState: uma auditoria que não é função é erro de programação e não grava', async () => {
  const db = await cenario();
  for (const auditoria of ['x', 1, null, {}, true]) {
    await assert.rejects(emitir(db, { auditoria }), TypeError, String(auditoria));
  }
  assert.equal(await contar(db), 0);
  assert.equal(linhasDeAudit(db).length, 0);
});

// ── MRA-04: lerBindingsDoCookie (a loja do fluxo, sem gastar o state) ────────

const lerBindings = (emitido, extra = {}) => lerBindingsDoCookie(emitido.cookie.valor, {
  shop: BASE.shop, userId: BASE.userId, segredo: SEGREDO_COOKIE, agora: AGORA, ...extra,
});

test('lerBindingsDoCookie: devolve a loja do cookie sem tocar em D1 e sem o nonce', async () => {
  const db = await cenario();
  const emitido = await emitir(db);
  const antes = db.sqlite.prepare('SELECT * FROM shopify_oauth_states').all();

  const bindings = await lerBindings(emitido);
  assert.deepEqual(bindings, { shop: 'loja-a.myshopify.com', storeId: 'loja-a', userId: 'user-1' });
  assert.ok(!JSON.stringify(bindings).includes(emitido.state));
  // Pode ler-se as vezes que se quiser: nada foi gasto nem escrito.
  await lerBindings(emitido, { agora: depois(TTL_STATE_MS - 1) });
  assert.deepEqual(db.sqlite.prepare('SELECT * FROM shopify_oauth_states').all(), antes);
  assert.equal(await contar(db), 1);
  // E o consumo continua a ser o único passo que gasta o state.
  await consumir(db, emitido);
  assert.equal(await contar(db), 0);
});

test('lerBindingsDoCookie: a shop do callback pode vir em maiúsculas, a comparação é canónica', async () => {
  const db = await cenario();
  const emitido = await emitir(db);
  const { shop } = await lerBindings(emitido, { shop: 'LOJA-A.myshopify.com' });
  assert.equal(shop, 'loja-a.myshopify.com');
});

test('lerBindingsDoCookie: cookie ausente ou adulterado é a mesma recusa 400', async () => {
  const db = await cenario();
  const emitido = await emitir(db);
  const [payload, assinatura] = emitido.cookie.valor.split('.');
  for (const cookie of [undefined, null, '', 42]) {
    await recusado(lerBindingsDoCookie(cookie, {
      shop: BASE.shop, userId: BASE.userId, segredo: SEGREDO_COOKIE, agora: AGORA,
    }), 'cookie_ausente');
  }
  for (const valor of [`${payload}.${trocarPrimeiroCaractere(assinatura)}`,
    `${trocarPrimeiroCaractere(payload)}.${assinatura}`, payload, 'abc', 'x'.repeat(5000)]) {
    await recusado(lerBindings({ cookie: { valor } }), 'cookie_invalido');
  }
  const alheio = await emitir(db, { segredo: 'outro-segredo-dedicado-0123456789abcdef' });
  await recusado(lerBindings(alheio), 'cookie_invalido');
});

test('lerBindingsDoCookie: expira no instante exato e recusa um prazo acima do TTL', async () => {
  const db = await cenario();
  const emitido = await emitir(db);
  await lerBindings(emitido, { agora: depois(TTL_STATE_MS - 1) });
  await recusado(lerBindings(emitido, { agora: depois(TTL_STATE_MS) }), 'cookie_expirado');
  await recusado(lerBindings(emitido, { agora: depois(TTL_STATE_MS + 1) }), 'cookie_expirado');
  // Um relógio anterior à emissão deixa o prazo para além do TTL.
  await recusado(lerBindings(emitido, { agora: depois(-1000) }), 'cookie_expirado');
});

test('lerBindingsDoCookie: shop ou utilizador diferentes dos do cookie são recusados', async () => {
  const db = await cenario();
  const emitido = await emitir(db);
  await recusado(lerBindings(emitido, { shop: 'loja-b.myshopify.com' }), 'binding_errado');
  await recusado(lerBindings(emitido, { userId: 'user-2' }), 'binding_errado');
  await recusado(lerBindings(emitido, { shop: 'https://loja-a.myshopify.com' }), 'shop_invalida');
  await recusado(lerBindings(emitido, { shop: undefined }), 'shop_invalida');
  await recusado(lerBindings(emitido, { userId: '' }), 'binding_em_falta');
  await recusado(lerBindings(emitido, { userId: undefined }), 'binding_em_falta');
  assert.equal(await contar(db), 1);
});

test('lerBindingsDoCookie: segredo em falta ou curto é erro de configuração', async () => {
  const db = await cenario();
  const emitido = await emitir(db);
  for (const segredo of [undefined, null, '', 'curto', 42]) {
    await assert.rejects(lerBindings(emitido, { segredo }), TypeError);
  }
});

test('o fluxo completo: emitir → header Cookie → callback → cookie apagado', async () => {
  const db = await cenario();
  const emitido = await emitir(db);
  // O browser devolve o cookie no header; o callback lê-o e consome o state.
  const cabecalho = `outra=1; ${emitido.cookie.setCookie.split(';')[0]}`;
  const consumido = await consumirState(db, {
    state: emitido.state, cookie: lerCookieState(cabecalho), ...BASE, agora: depois(30_000),
  });
  assert.equal(consumido.storeId, 'loja-a');
  assert.ok(apagarCookieState().includes('Max-Age=0'));
  await recusado(consumirState(db, {
    state: emitido.state, cookie: lerCookieState(cabecalho), ...BASE, agora: depois(31_000),
  }), MOTIVO_GASTO);
});
