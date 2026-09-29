// O que a visão geral mostra sobre a pausa (src/pausa.ts, M2-F).
//
// A regra que isto prova: o estado da loja e o botão disponível vêm SÓ do
// relato do servidor da loja (`runtime.pausada`); o pedido aparece como
// pedido, e um pedido concluído nunca é mostrado como estado real.

import test from 'node:test';
import assert from 'node:assert/strict';

import { ChaveDoPedido, eDefinitivo, fraseDoPedido, vistaDaPausa } from '../src/pausa.ts';
import type { Comando, Runtime } from '../src/api.ts';
import { ErroApi, lerComandos, pedirComando } from '../src/api.ts';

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

type Comportamento = number | 'rede' | 'sem-comando';

// Simula o control plane: o id do comando deriva da chave e, num 2xx ou num
// 5xx, o comando nasce ANTES de a resposta chegar ao browser.
function servidorSimulado(respostas: Comportamento[]) {
  const corpos: Array<{ tipo: string; chave: string }> = [];
  const comandos = new Map<string, Comando>();
  globalThis.fetch = (async (_url: string, init: RequestInit) => {
    const corpo = JSON.parse(String(init.body));
    corpos.push(corpo);
    const comportamento = respostas.shift() ?? 201;
    if (comportamento === 'rede') throw new TypeError('Failed to fetch');
    if (comportamento === 'sem-comando') return new Response('{}', { status: 200 });
    const replay = comandos.has(corpo.chave);
    if (comportamento < 400 || comportamento >= 500) {
      if (!replay) {
        comandos.set(corpo.chave, comando({ id: `cmd-${comandos.size + 1}`, tipo: corpo.tipo }));
      }
    }
    if (comportamento >= 400) {
      return new Response(JSON.stringify({ erro: 'falhou' }), { status: comportamento });
    }
    return new Response(JSON.stringify({ comando: comandos.get(corpo.chave), replay }), {
      status: comportamento,
    });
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
  const chamadas = simularFetch(201, { comando: comando(), replay: false });
  const chave = '7f0b6c1e-3a5d-4e2b-9c8a-1d2e3f4a5b6c';
  await pedirComando('loja-1', 'retomar', chave);
  assert.equal(chamadas[0].url, '/api/lojas/loja-1/comandos');
  assert.equal(chamadas[0].init.method, 'POST');
  assert.deepEqual(JSON.parse(String(chamadas[0].init.body)), { tipo: 'retomar', chave });
});

test('outra loja é 404: o cliente devolve ErroApi com o estado, sem dados', async () => {
  simularFetch(404, { erro: 'Não encontrado.' });
  await assert.rejects(lerComandos('loja-alheia'), (e: unknown) =>
    e instanceof ErroApi && e.estado === 404 && e.message === 'Não encontrado.');
  await assert.rejects(pedirComando('loja-alheia', 'pausar', 'x'), (e: unknown) =>
    e instanceof ErroApi && e.estado === 404);
});
