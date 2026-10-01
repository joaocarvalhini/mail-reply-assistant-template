// O que a visão geral mostra sobre a pausa (src/pausa.ts, M2-F).
//
// A regra que isto prova: o estado da loja e o botão disponível vêm SÓ do
// relato do servidor da loja (`runtime.pausada`); o pedido aparece como
// pedido, e um pedido concluído nunca é mostrado como estado real.

import test from 'node:test';
import assert from 'node:assert/strict';

import { ChaveDoPedido, eDefinitivo, fraseDoPedido, vistaDaPausa } from '../src/pausa.ts';
import type { Comando, Runtime } from '../src/api.ts';
import {
  ErroApi, eInstante, idEsperadoDoComando, lerComandos, motivoDeRespostaAmbigua, pedirComando,
} from '../src/api.ts';
// A implementação canónica do servidor: só para a comparar com a do browser.
import { idDoComando as idDoServidor } from '../../src/pausa.js';

function runtime(pausada: boolean | null, ultima = '2026-09-17T12:00:00.000Z'): Runtime {
  return {
    online: true, ultima_sincronizacao: ultima, situacao_em: '2026-09-17T11:59:59Z',
    ultima_passagem: null, estado: 'nunca-correu', saude: 'parada', regime: 'ensaio',
    dry_run: true, pausada,
  };
}

function comando(over: Partial<Comando> = {}): Comando {
  return {
    id: 'cmd-1', tipo: 'pausar', estado: 'pending', tentativas: 0, erro: null,
    criado_em: '2026-09-17T11:58:00.000Z', iniciado_em: null, terminado_em: null,
    expira_em: '2026-09-18T11:58:00.000Z', ...over,
  };
}

test('sem relato do servidor não há estado nem botão', () => {
  const v = vistaDaPausa(null, []);
  assert.equal(v.situacao, 'sem-relato');
  assert.equal(v.acao, null);
});

test('um servidor que não reporta pausa é «desconhecida», nunca «ativa»', () => {
  const v = vistaDaPausa(runtime(null), []);
  assert.equal(v.situacao, 'desconhecida');
  assert.equal(v.acao, null);
});

test('o botão deriva do estado real: ativa → pausar, pausada → retomar', () => {
  assert.equal(vistaDaPausa(runtime(false), []).acao, 'pausar');
  assert.equal(vistaDaPausa(runtime(true), []).acao, 'retomar');
});

test('um pedido a caminho não muda o estado mostrado e esconde o botão', () => {
  for (const estado of ['pending', 'running'] as const) {
    const v = vistaDaPausa(runtime(false), [comando({ estado })]);
    assert.equal(v.situacao, 'ativa', estado);
    assert.equal(v.acao, null);
    assert.equal(v.aguardar, true);
    assert.ok(fraseDoPedido(v));
  }
});

test('pausar concluído com relato ANTERIOR: continua «ativa», à espera do relato', () => {
  const v = vistaDaPausa(runtime(false, '2026-09-17T12:00:00.000Z'), [comando({
    estado: 'succeeded', terminado_em: '2026-09-17T12:00:05.000Z',
  })]);
  assert.equal(v.situacao, 'ativa');
  assert.equal(v.acao, null);
  assert.equal(v.aguardar, true);
  assert.match(fraseDoPedido(v) ?? '', /à espera do relato/);
});

test('pausar concluído e relato posterior: pausada, retomar disponível, sem espera', () => {
  const v = vistaDaPausa(runtime(true, '2026-09-17T12:00:06.000Z'), [comando({
    estado: 'succeeded', terminado_em: '2026-09-17T12:00:05.000Z',
  })]);
  assert.equal(v.situacao, 'pausada');
  assert.equal(v.acao, 'retomar');
  assert.equal(v.aguardar, false);
  assert.equal(fraseDoPedido(v), null);
});

test('falhado ou expirado: o erro aparece e o botão do estado real volta', () => {
  const falhou = vistaDaPausa(runtime(false), [comando({ estado: 'failed', erro: 'disco cheio' })]);
  assert.equal(falhou.acao, 'pausar');
  assert.equal(falhou.aguardar, false);
  assert.match(fraseDoPedido(falhou) ?? '', /falhou: disco cheio/);
  const expirou = vistaDaPausa(runtime(true), [comando({ tipo: 'retomar', estado: 'expired' })]);
  assert.equal(expirou.acao, 'retomar');
  assert.match(fraseDoPedido(expirou) ?? '', /expirou/);
});

test('o pedido mais recente é o que se mostra; sem pedidos não há frase', () => {
  const v = vistaDaPausa(runtime(false), []);
  assert.equal(v.pedido, null);
  assert.equal(v.aguardar, false);
  assert.equal(fraseDoPedido(v), null);
});

test('uma resposta final sem frase: succeeded com o relato já posterior', () => {
  const v = vistaDaPausa(runtime(false, '2026-09-17T12:00:06.000Z'), [comando({
    tipo: 'retomar', estado: 'succeeded', terminado_em: '2026-09-17T12:00:05.000Z',
  })]);
  assert.equal(v.situacao, 'ativa');
  assert.equal(v.acao, 'pausar');
  assert.equal(fraseDoPedido(v), null);
});

test('comando concluído nunca é lido como estado: succeeded + desconhecida não dá botão', () => {
  const v = vistaDaPausa(runtime(null, '2026-09-17T12:00:06.000Z'), [comando({
    estado: 'succeeded', terminado_em: '2026-09-17T12:00:05.000Z',
  })]);
  assert.equal(v.situacao, 'desconhecida');
  assert.equal(v.acao, null);
});

test('a chave por omissão é um UUID v4 aceite pelo control plane', () => {
  const chave = new ChaveDoPedido().para('loja-1', 'pausar');
  assert.match(chave, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
});

test('a chave é da tentativa lógica: a mesma loja e tipo reutilizam-na', () => {
  let n = 0;
  const chaves = new ChaveDoPedido(() => `k${++n}`);
  assert.equal(chaves.para('loja-1', 'pausar'), 'k1');
  assert.equal(chaves.para('loja-1', 'pausar'), 'k1');
  assert.equal(n, 1);
});

test('pausar e retomar (ou outra loja) são tentativas diferentes: nunca partilham chave', () => {
  let n = 0;
  const chaves = new ChaveDoPedido(() => `k${++n}`);
  assert.equal(chaves.para('loja-1', 'pausar'), 'k1');
  assert.equal(chaves.para('loja-1', 'retomar'), 'k2');
  assert.equal(chaves.para('loja-2', 'retomar'), 'k3');
  assert.equal(chaves.para('loja-1', 'retomar'), 'k4');
});

test('eDefinitivo: só um 4xx prova que o pedido não foi aceite', () => {
  for (const estado of [400, 401, 403, 404, 409, 422]) {
    assert.equal(eDefinitivo(new ErroApi(estado, 'x')), true, String(estado));
  }
  for (const estado of [408, 429, 500, 502, 503, 504]) {
    assert.equal(eDefinitivo(new ErroApi(estado, 'x')), false, String(estado));
  }
  for (const falha of [new TypeError('Failed to fetch'), new Error('x'), null, undefined, 'x', {}]) {
    assert.equal(eDefinitivo(falha), false);
  }
});

type Corrupcao = 'criado-invalido' | 'expira-invalido' | 'so-id' | 'id-errado' | 'tipo-errado' | 'sem-replay' | 'replay-string' | 'sem-comando';
type Comportamento = number | 'rede' | Corrupcao;

// Simula o control plane: o id do comando deriva de (loja, chave) e, num 2xx
// ou num 5xx, o comando nasce ANTES de a resposta chegar ao browser. Uma
// `Corrupcao` é um 2xx cujo corpo chega parcial ou incoerente, com o comando
// já gravado.
function servidorSimulado(respostas: Comportamento[]) {
  const corpos: Array<{ tipo: string; chave: string }> = [];
  const comandos = new Map<string, Comando>();
  globalThis.fetch = (async (url: string, init: RequestInit) => {
    const corpo = JSON.parse(String(init.body));
    corpos.push(corpo);
    const loja = decodeURIComponent(url.split('/')[3] ?? '');
    const comportamento = respostas.shift() ?? 201;
    if (comportamento === 'rede') throw new TypeError('Failed to fetch');
    const replay = comandos.has(corpo.chave);
    if (typeof comportamento !== 'number' || comportamento < 400 || comportamento >= 500) {
      if (!replay) {
        comandos.set(corpo.chave, comando({ id: await idEsperadoDoComando(loja, corpo.chave), tipo: corpo.tipo }));
      }
    }
    if (typeof comportamento === 'number' && comportamento >= 400) {
      return new Response(JSON.stringify({ erro: 'falhou' }), { status: comportamento });
    }
    const real = comandos.get(corpo.chave) as Comando;
    const status = typeof comportamento === 'number' ? comportamento : 200;
    const completo = { comando: real, replay };
    const corrompido: Record<Corrupcao, unknown> = {
      'criado-invalido': { comando: { ...real, criado_em: '1' }, replay },
      'expira-invalido': { comando: { ...real, expira_em: '2026-02-30T00:00:00Z' }, replay },
      'so-id': { comando: { id: 'x' } },
      'id-errado': { comando: { ...real, id: 'cmd-00000000000000000000000000000000' }, replay },
      'tipo-errado': { comando: { ...real, tipo: real.tipo === 'pausar' ? 'retomar' : 'pausar' }, replay },
      'sem-replay': { comando: real },
      'replay-string': { comando: real, replay: 'false' },
      'sem-comando': {},
    };
    const conteudo = typeof comportamento === 'number' ? completo : corrompido[comportamento];
    return new Response(JSON.stringify(conteudo), { status });
  }) as typeof fetch;
  return { corpos, comandos };
}

function pedir(chaves: ChaveDoPedido, tipo: 'pausar' | 'retomar' = 'pausar') {
  return chaves.executar('loja-1', tipo, (chave) => pedirComando('loja-1', tipo, chave));
}

test('5xx: o retry usa exatamente a mesma chave e colapsa no mesmo comando', async () => {
  const { corpos, comandos } = servidorSimulado([502, 200]);
  const chaves = new ChaveDoPedido();
  await assert.rejects(pedir(chaves), (e: unknown) => e instanceof ErroApi && e.estado === 502);
  const resposta = await pedir(chaves);
  assert.equal(corpos.length, 2);
  assert.equal(corpos[0].chave, corpos[1].chave);
  assert.equal(resposta.replay, true);
  assert.equal(comandos.size, 1);
});

test('erro de rede: o retry usa a mesma chave', async () => {
  const { corpos, comandos } = servidorSimulado(['rede', 201]);
  const chaves = new ChaveDoPedido();
  await assert.rejects(pedir(chaves), TypeError);
  await pedir(chaves);
  assert.equal(corpos[0].chave, corpos[1].chave);
  assert.equal(comandos.size, 1);
});

test('timeout/abort é ambíguo: o retry usa a mesma chave', async () => {
  servidorSimulado([]);
  const usadas: string[] = [];
  const chaves = new ChaveDoPedido();
  await assert.rejects(chaves.executar('loja-1', 'pausar', async (chave) => {
    usadas.push(chave);
    throw new DOMException('The operation timed out', 'TimeoutError');
  }));
  await chaves.executar('loja-1', 'pausar', async (chave) => { usadas.push(chave); });
  assert.equal(usadas[0], usadas[1]);
});

test('2xx sem comando (proxy, página do Access) é ambíguo: mantém a chave', async () => {
  const { corpos } = servidorSimulado(['sem-comando', 201]);
  const chaves = new ChaveDoPedido();
  await assert.rejects(pedir(chaves), /inesperada/);
  await pedir(chaves);
  assert.equal(corpos[0].chave, corpos[1].chave);
});

test('sucesso: o pedido lógico seguinte tem chave nova e cria outro comando', async () => {
  const { corpos, comandos } = servidorSimulado([201, 201]);
  const chaves = new ChaveDoPedido();
  await pedir(chaves);
  await pedir(chaves);
  assert.notEqual(corpos[0].chave, corpos[1].chave);
  assert.equal(comandos.size, 2);
});

test('um replay que devolve o comando já existente é sucesso: a chave larga-se', async () => {
  // Resposta ambígua e depois replay 200: o clique seguinte é outra intenção,
  // nunca um replay eterno do comando velho.
  const { corpos } = servidorSimulado([503, 200, 201]);
  const chaves = new ChaveDoPedido();
  await assert.rejects(pedir(chaves));
  await pedir(chaves);
  await pedir(chaves);
  assert.equal(corpos[0].chave, corpos[1].chave);
  assert.notEqual(corpos[1].chave, corpos[2].chave);
});

test('4xx definitivo (400, 404, 409): a chave larga-se; o retry é outra tentativa', async () => {
  for (const estado of [400, 404, 409]) {
    const { corpos } = servidorSimulado([estado, 201]);
    const chaves = new ChaveDoPedido();
    await assert.rejects(pedir(chaves), (e: unknown) => e instanceof ErroApi && e.estado === estado);
    await pedir(chaves);
    assert.notEqual(corpos[0].chave, corpos[1].chave, String(estado));
  }
});

test('408 e 429 não são veredicto: mantêm a chave', async () => {
  for (const estado of [408, 429]) {
    const { corpos } = servidorSimulado([estado, 201]);
    const chaves = new ChaveDoPedido();
    await assert.rejects(pedir(chaves));
    await pedir(chaves);
    assert.equal(corpos[0].chave, corpos[1].chave, String(estado));
  }
});

test('pausar ambíguo seguido de retomar: retomar tem a sua própria chave', async () => {
  const { corpos } = servidorSimulado([502, 201, 201]);
  const chaves = new ChaveDoPedido();
  await assert.rejects(pedir(chaves, 'pausar'));
  await pedir(chaves, 'retomar');
  await pedir(chaves, 'pausar');
  assert.notEqual(corpos[0].chave, corpos[1].chave);
  // A tentativa ambígua de pausar foi substituída por outra intenção.
  assert.notEqual(corpos[0].chave, corpos[2].chave);
  assert.deepEqual(corpos.map((c) => c.tipo), ['pausar', 'retomar', 'pausar']);
});

interface Chamada { url: string; init: RequestInit }

function simularFetch(estado: number, corpo: unknown): Chamada[] {
  const chamadas: Chamada[] = [];
  globalThis.fetch = (async (url: string, init: RequestInit) => {
    chamadas.push({ url, init });
    return new Response(JSON.stringify(corpo), { status: estado });
  }) as typeof fetch;
  return chamadas;
}

test('lerComandos: GET na rota da loja, com o id codificado', async () => {
  const chamadas = simularFetch(200, { runtime: null, comandos: [] });
  const visao = await lerComandos('loja/estranha');
  assert.equal(chamadas[0].url, '/api/lojas/loja%2Festranha/comandos');
  assert.equal(chamadas[0].init.method, undefined);
  assert.equal(chamadas[0].init.credentials, 'same-origin');
  assert.deepEqual(visao, { runtime: null, comandos: [] });
});

test('pedirComando: POST só com tipo e chave — nunca id nem loja no corpo', async () => {
  const { corpos } = servidorSimulado([201]);
  const chave = '7f0b6c1e-3a5d-4e2b-9c8a-1d2e3f4a5b6c';
  const resposta = await pedirComando('loja-1', 'retomar', chave);
  assert.deepEqual(corpos, [{ tipo: 'retomar', chave }]);
  assert.equal(resposta.comando.id, await idEsperadoDoComando('loja-1', chave));
});

test('outra loja é 404: o cliente devolve ErroApi com o estado, sem dados', async () => {
  simularFetch(404, { erro: 'Não encontrado.' });
  await assert.rejects(lerComandos('loja-alheia'), (e: unknown) =>
    e instanceof ErroApi && e.estado === 404 && e.message === 'Não encontrado.');
  await assert.rejects(pedirComando('loja-alheia', 'pausar', 'x'), (e: unknown) =>
    e instanceof ErroApi && e.estado === 404);
});

// ── a identidade do comando ──────────────────────────────────────────────

const CHAVE = '7f0b6c1e-3a5d-4e2b-9c8a-1d2e3f4a5b6c';

test('o id esperado é o do servidor: a mesma fórmula, byte a byte', async () => {
  for (const [loja, chave] of [['loja-1', CHAVE], ['loja/estranha ç', CHAVE], ['l', 'k']]) {
    assert.equal(await idEsperadoDoComando(loja as string, chave as string),
      await idDoServidor(loja, chave));
  }
  // Um vetor fixo, calculado à parte (node:crypto): se alguma das duas
  // fórmulas mudar, isto rebenta.
  assert.equal(await idEsperadoDoComando('loja-1', CHAVE), 'cmd-3ac6af94963bad35bb4197628ee26fe3');
  assert.equal(await idDoServidor('loja-1', CHAVE), 'cmd-3ac6af94963bad35bb4197628ee26fe3');
});

test('o id depende da loja e da chave', async () => {
  const base = await idEsperadoDoComando('loja-1', CHAVE);
  assert.notEqual(base, await idEsperadoDoComando('loja-2', CHAVE));
  assert.notEqual(base, await idEsperadoDoComando('loja-1', CHAVE.replace('7f0b', '7f0c')));
});

async function comandoValido(over: Partial<Comando> = {}): Promise<Comando> {
  return comando({ id: await idEsperadoDoComando('loja-1', CHAVE), ...over });
}

test('uma resposta completa e coerente está provada (replay false ou true)', async () => {
  for (const replay of [false, true]) {
    assert.equal(await motivoDeRespostaAmbigua(
      { comando: await comandoValido(), replay }, 'loja-1', 'pausar', CHAVE), null);
  }
  // Também os estados finais e os campos opcionais preenchidos.
  assert.equal(await motivoDeRespostaAmbigua({
    comando: await comandoValido({
      estado: 'failed', tentativas: 3, erro: 'disco cheio',
      iniciado_em: '2026-09-17T12:00:00.000Z', terminado_em: '2026-09-17T12:00:05.000Z',
    }), replay: true,
  }, 'loja-1', 'pausar', CHAVE), null);
});

test('cada prova em falta torna a resposta ambígua', async () => {
  const bom = await comandoValido();
  const casos: Array<[string, unknown]> = [
    ['não é objeto', 'ok'],
    ['null', null],
    ['array', []],
    ['sem comando', { replay: false }],
    ['comando não é objeto', { comando: 'x', replay: false }],
    ['só id', { comando: { id: bom.id }, replay: false }],
    ['id errado', { comando: { ...bom, id: 'x' }, replay: false }],
    ['id de outra chave', { comando: { ...bom, id: await idEsperadoDoComando('loja-1', 'outra') }, replay: false }],
    ['id de outra loja', { comando: { ...bom, id: await idEsperadoDoComando('loja-2', CHAVE) }, replay: false }],
    ['tipo errado', { comando: { ...bom, tipo: 'retomar' }, replay: false }],
    ['sem replay', { comando: bom }],
    ['replay string', { comando: bom, replay: 'false' }],
    ['replay número', { comando: bom, replay: 0 }],
    ['estado desconhecido', { comando: { ...bom, estado: 'done' }, replay: false }],
    ['tentativas negativas', { comando: { ...bom, tentativas: -1 }, replay: false }],
    ['tentativas não inteiras', { comando: { ...bom, tentativas: 1.5 }, replay: false }],
    ['erro número', { comando: { ...bom, erro: 3 }, replay: false }],
    ['criado_em ilegível', { comando: { ...bom, criado_em: 'ontem' }, replay: false }],
    ['criado_em "1"', { comando: { ...bom, criado_em: '1' }, replay: false }],
    ['expira_em impossível', { comando: { ...bom, expira_em: '2026-02-30T00:00:00Z' }, replay: false }],
    ['expira_em em falta', { comando: { ...bom, expira_em: undefined }, replay: false }],
    ['iniciado_em número', { comando: { ...bom, iniciado_em: 5 }, replay: false }],
  ];
  for (const [nome, resposta] of casos) {
    assert.notEqual(await motivoDeRespostaAmbigua(resposta, 'loja-1', 'pausar', CHAVE), null, nome);
  }
});

test('eInstante aceita os instantes ISO 8601 com fuso explícito', () => {
  for (const v of [
    '2026-09-17T12:00:00.000Z',            // o toISOString() do Worker
    '2026-09-17T12:00:00Z',
    '2026-09-17T12:00:00.123456789Z',
    '2026-09-17T12:00:00+01:00',
    '2026-09-17T12:00:00.500-03:30',
    '2024-02-29T23:59:59Z',                // bissexto
    '2000-02-29T00:00:00Z',                // bissexto (400)
    '0001-01-01T00:00:00.000Z',
  ]) {
    assert.equal(eInstante(v), true, v);
  }
});

test('eInstante recusa o que o Date.parse() aceitaria ou normalizaria', () => {
  for (const v of [
    '1', '2026', '2026-01', '2026-01-01', '2026-01-01T12:00', '2026-01-01T12:00:00',
    '2026-02-30T00:00:00Z', '2026-02-29T00:00:00Z', '1900-02-29T00:00:00Z', '2026-04-31T00:00:00Z',
    '2026-00-10T00:00:00Z', '2026-13-01T00:00:00Z', '2026-01-00T00:00:00Z', '2026-01-32T00:00:00Z',
    '2026-01-01T24:00:00Z', '2026-01-01T25:00:00Z', '2026-01-01T12:60:00Z', '2026-01-01T12:00:60Z',
    '2026-01-01T12:00:00+24:00', '2026-01-01T12:00:00+01:60', '2026-01-01T12:00:00+0100',
    '2026-01-01T12:00:00+01', '2026-01-01T12:00:00z', '2026-01-01t12:00:00Z',
    '2026-01-01 12:00:00Z', ' 2026-01-01T12:00:00Z', '2026-01-01T12:00:00Z ', 'x2026-01-01T12:00:00Z',
    '2026-01-01T12:00:00Zx', '2026-01-01T12:00:00.Z', '2026-01-01T12:00:00.1234567890Z', '',
    'Thu, 17 Sep 2026 12:00:00 GMT', '٢٠٢٦-٠١-٠١T١٢:٠٠:٠٠Z',
  ]) {
    assert.equal(eInstante(v), false, JSON.stringify(v));
  }
  for (const v of [null, undefined, 0, 1, 1.5, {}, [], true]) {
    assert.equal(eInstante(v), false, String(v));
  }
});

test('os quatro campos temporais do comando herdam a validação estrita', async () => {
  const bom = await comandoValido();
  for (const campo of ['criado_em', 'expira_em', 'iniciado_em', 'terminado_em']) {
    for (const mau of ['1', '2026-02-30T00:00:00Z', '2026-01-01', 5]) {
      assert.notEqual(await motivoDeRespostaAmbigua(
        { comando: { ...bom, [campo]: mau }, replay: false }, 'loja-1', 'pausar', CHAVE), null, `${campo}=${mau}`);
    }
  }
  // Os opcionais continuam a poder ser null; um ISO com offset é aceite.
  assert.equal(await motivoDeRespostaAmbigua({
    comando: { ...bom, iniciado_em: null, terminado_em: '2026-09-17T12:00:05+01:00' }, replay: false,
  }, 'loja-1', 'pausar', CHAVE), null);
});

test('a prova é contra o pedido enviado: o mesmo comando, para outra loja ou tipo, não serve', async () => {
  const resposta = { comando: await comandoValido(), replay: false };
  assert.notEqual(await motivoDeRespostaAmbigua(resposta, 'loja-2', 'pausar', CHAVE), null);
  assert.notEqual(await motivoDeRespostaAmbigua(resposta, 'loja-1', 'retomar', CHAVE), null);
});

for (const [corrupcao, nome] of [
  ['criado-invalido', '200 completo mas com criado_em "1"'],
  ['expira-invalido', '200 completo mas com expira_em 2026-02-30'],
  ['so-id', '200 só com {comando:{id}}'],
  ['id-errado', '200 com id errado'],
  ['tipo-errado', '200 com tipo errado'],
  ['sem-replay', '200 sem replay'],
  ['replay-string', '200 com replay de tipo errado'],
  ['sem-comando', '200 sem comando'],
] as const) {
  test(`${nome}: ambíguo, a chave mantém-se e o retry colapsa no mesmo comando`, async () => {
    const { corpos, comandos } = servidorSimulado([corrupcao, 200]);
    const chaves = new ChaveDoPedido();
    await assert.rejects(pedir(chaves), (e: unknown) => !(e instanceof ErroApi) && !eDefinitivo(e));
    const resposta = await pedir(chaves);
    assert.equal(corpos[0].chave, corpos[1].chave);
    assert.equal(resposta.replay, true);
    assert.equal(comandos.size, 1);
    // O retry provou-se: agora a chave larga-se.
    await pedir(chaves);
    assert.notEqual(corpos[1].chave, corpos[2].chave);
  });
}

test('cenário principal: comando gravado, 2xx parcial, retry, replay válido, um só command_id', async () => {
  const { corpos, comandos } = servidorSimulado(['so-id', 200]);
  const chaves = new ChaveDoPedido();
  await assert.rejects(pedir(chaves));
  const resposta = await pedir(chaves);
  assert.equal(corpos.length, 2);
  assert.equal(corpos[0].chave, corpos[1].chave);
  assert.equal(comandos.size, 1);
  assert.deepEqual([...comandos.values()].map((c) => c.id), [resposta.comando.id]);
  assert.equal(resposta.comando.id, await idEsperadoDoComando('loja-1', corpos[0].chave));
});

test('2xx completo liberta a chave; um replay válido do mesmo comando também', async () => {
  const { corpos } = servidorSimulado([201, 201]);
  const chaves = new ChaveDoPedido();
  await pedir(chaves);
  await pedir(chaves);
  assert.notEqual(corpos[0].chave, corpos[1].chave);
});

test('outra loja e outro tipo mantêm chaves independentes durante a ambiguidade', () => {
  let n = 0;
  const chaves = new ChaveDoPedido(() => `k${++n}`);
  const pausarA = chaves.para('loja-A', 'pausar');
  assert.equal(chaves.para('loja-A', 'pausar'), pausarA);
  assert.notEqual(chaves.para('loja-B', 'pausar'), pausarA);
  assert.notEqual(chaves.para('loja-A', 'retomar'), pausarA);
});
