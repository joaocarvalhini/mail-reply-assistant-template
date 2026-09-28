// M2-E — transporte de comandos de loja, ponta a ponta pelo Worker
// (BETA-ARCHITECTURE.md §5, decisão «M2-E command delivery semantics»,
// 2026-09-28; CONTRATO-API.md §«Comandos de loja»):
//
//   - command_id é o efeito; claim_nonce (UUID) é a tentativa;
//   - durante a lease o GET reentrega a MESMA tentativa e não a prolonga;
//   - nonce novo só depois de a lease se perder, o sweep a reenfileirar e o
//     recuo passar;
//   - só a tentativa viva fecha o comando; replay idempotente por tentativa;
//   - FIFO, um em voo por loja, cabeça em recuo bloqueia a fila;
//   - a loja é a do AGENT_TOKEN: outra loja é 404/204, nunca dados.
//
// Os comandos são inseridos diretamente: a criação é de M2-F.

import assert from 'node:assert/strict';
import test from 'node:test';

import { criarWorker } from '../src/worker.js';
import { enfileirarComando, varrerComandos } from '../src/comandos.js';
import { redigir } from '../src/segredos.js';
import { aplicarFicheiroEstrito, d1Memoria, ficheiroMigracao } from './d1-memoria.js';
import { AGORA, criarAgentToken, criarHost, criarLoja } from './helpers.js';

const AGENTE = 'agente.exemplo';
const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const minutos = (n) => new Date(AGORA.getTime() + n * 60_000);

// `db` opcional: o teste de upgrade monta a base à mão (schema anterior à
// 0005, linhas legadas, 0005 aplicada em modo estrito) e passa-a aqui.
async function montar({ db: dbDado = null } = {}) {
  const env = { APP_DB: dbDado ?? d1Memoria(), AGENTE_HOSTNAME: AGENTE };
  const db = env.APP_DB;
  if (!dbDado) {
    await criarLoja(db, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
    await criarLoja(db, { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' });
  }
  const tokenA = await criarAgentToken(db, { storeId: 'loja-a' });
  const tokenB = await criarAgentToken(db, { storeId: 'loja-b' });
  const hostToken = await criarHost(db, { id: 'host-1', pool: 'beta' });

  async function pedir(caminho, { metodo = 'GET', bearer = tokenA, corpo, texto, agora = AGORA } = {}) {
    const headers = {};
    if (bearer) headers.Authorization = `Bearer ${bearer}`;
    let body = texto;
    if (corpo !== undefined) {
      headers['Content-Type'] = 'application/json';
      body = JSON.stringify(corpo);
    }
    const worker = criarWorker({ relogio: () => agora });
    const resposta = await worker.fetch(
      new Request(`https://${AGENTE}${caminho}`, { method: metodo, headers, body }), env,
    );
    const bruto = await resposta.text();
    return {
      estado: resposta.status,
      cache: resposta.headers.get('Cache-Control'),
      texto: bruto,
      json: bruto ? JSON.parse(bruto) : null,
    };
  }

  const buscar = (opcoes = {}) => pedir('/v1/comandos', opcoes);
  const responder = (id, corpo, opcoes = {}) =>
    pedir(`/v1/comandos/${id}/resultado`, { metodo: 'POST', corpo, ...opcoes });
  const comando = async (id) => ({
    ...(await db.prepare('SELECT * FROM commands WHERE id = ?').bind(id).first()),
  });
  const audits = async (acao) => (await db.prepare(
    'SELECT * FROM audit_log WHERE acao = ? ORDER BY em',
  ).bind(acao).all()).results;

  // Um comando entra na fila pela primitiva real (enfileirarComando), que
  // lhe dá a `queue_seq`. `criado` = instante do enfileiramento, em minutos
  // relativos a AGORA; `ttl` = expires_at, em minutos a partir de AGORA. A
  // ORDEM DA FILA é a ordem destas chamadas, não o `criado`.
  function inserir({
    id, storeId = 'loja-a', tipo = 'teste', payload = { alvo: 'x' }, criado = 0, ttl = 24 * 60,
  }) {
    return enfileirarComando(db, {
      id, storeId, tipo, payload, expiraEm: minutos(ttl), agora: minutos(criado),
    });
  }

  return { env, db, pedir, buscar, responder, comando, audits, inserir, tokenA, tokenB, hostToken };
}

// A tentativa entregue num 200 (exatamente uma).
function unica(r) {
  assert.equal(r.estado, 200, r.texto);
  assert.equal(r.cache, 'no-store');
  assert.equal(r.json.comandos.length, 1);
  return r.json.comandos[0];
}

const ok = (nonce, extra = {}) => ({ claim_nonce: nonce, estado: 'succeeded', ...extra });

// ── A. entrega → resultado normal ─────────────────────────────────────────

test('A: entrega → resultado — tentativa 1 com UUID, lease de 15 min, fecho com audit', async () => {
  const { buscar, responder, comando, audits, inserir } = await montar();
  await inserir({ id: 'cmd-1', tipo: 'teste', payload: { alvo: 'x' } });

  const t = unica(await buscar());
  assert.deepEqual(Object.keys(t).sort(),
    ['claim_nonce', 'id', 'lease_expira_em', 'payload', 'tentativa', 'tipo']);
  assert.equal(t.id, 'cmd-1');
  assert.equal(t.tipo, 'teste');
  assert.deepEqual(t.payload, { alvo: 'x' });
  assert.equal(t.tentativa, 1);
  assert.match(t.claim_nonce, UUID_V4);
  assert.equal(t.lease_expira_em, minutos(15).toISOString());

  const r = await responder('cmd-1', ok(t.claim_nonce, { resultado: { aplicado: true } }),
    { agora: minutos(1) });
  assert.equal(r.estado, 200);
  assert.deepEqual(r.json, { ok: true, estado: 'succeeded' });

  const linha = await comando('cmd-1');
  assert.equal(linha.state, 'succeeded');
  assert.equal(linha.claim_nonce, t.claim_nonce); // fica gravado no terminal
  assert.equal(linha.result, '{"aplicado":true}');
  assert.equal(linha.finished_at, minutos(1).toISOString());
  assert.equal(linha.expires_at, minutos(24 * 60).toISOString()); // TTL intocado

  const [audit] = await audits('comando.resultado');
  assert.equal(audit.store_id, 'loja-a');
  assert.equal(audit.alvo, 'cmd-1');
  assert.deepEqual(JSON.parse(audit.depois), { estado: 'succeeded', tentativa: 1 });
  // J (parcial): terminal nunca volta a ser entregue.
  const depois = await buscar({ agora: minutos(2) });
  assert.equal(depois.estado, 204);
  assert.equal(depois.cache, 'no-store');
});

// ── B/C. crash antes do efeito · polling repetido → a MESMA tentativa ─────

test('B/C: durante a lease o GET reentrega a MESMA tentativa e não prolonga a lease', async () => {
  const { buscar, comando, inserir } = await montar();
  await inserir({ id: 'cmd-1' });
  const primeira = unica(await buscar());
  // O host morreu antes do efeito (ou perdeu a resposta): volta a perguntar.
  for (const m of [0, 1, 7, 14]) {
    assert.deepEqual(unica(await buscar({ agora: minutos(m) })), primeira, `minuto ${m}`);
  }
  const linha = await comando('cmd-1');
  assert.equal(linha.attempts, 1);
  assert.equal(linha.lease_expires_at, minutos(15).toISOString());
});

// ── D. efeito persistido no host, POST perdido → reenvio seguro ───────────

test('D: POST perdido — com a lease viva, o host reenvia com o MESMO nonce e fecha', async () => {
  const { buscar, responder, comando, inserir } = await montar();
  await inserir({ id: 'cmd-1' });
  const t = unica(await buscar());
  // O POST do resultado nunca chegou. Próximo tick: mesma tentativa…
  const outra = unica(await buscar({ agora: minutos(3) }));
  assert.equal(outra.claim_nonce, t.claim_nonce);
  // …e o resultado persistido no host é enviado com esse nonce.
  const r = await responder('cmd-1', ok(t.claim_nonce, { resultado: { n: 1 } }), { agora: minutos(3) });
  assert.deepEqual(r.json, { ok: true, estado: 'succeeded' });
  assert.equal((await comando('cmd-1')).state, 'succeeded');
});

test('D: POST perdido e lease perdida — a tentativa nova fecha com o resultado persistido', async () => {
  const { buscar, responder, comando, inserir } = await montar();
  await inserir({ id: 'cmd-1' });
  const n1 = unica(await buscar()).claim_nonce;
  const n2 = unica(await buscar({ agora: minutos(21) })).claim_nonce; // lease 15 + recuo 5
  assert.notEqual(n2, n1);
  // O host tem o efeito provado no ledger por command_id: não reexecuta,
  // fecha a tentativa ATUAL com o resultado persistido.
  const r = await responder('cmd-1', ok(n2, { resultado: { n: 1 } }), { agora: minutos(22) });
  assert.deepEqual(r.json, { ok: true, estado: 'succeeded' });
  const linha = await comando('cmd-1');
  assert.equal(linha.claim_nonce, n2);
  assert.equal(linha.attempts, 2);
});

// ── E. POST chegou, 2xx perdido → idempotente ─────────────────────────────

test('E: reentrega do mesmo resultado com o mesmo nonce é 200 idempotente, sem novo audit', async () => {
  const { buscar, responder, audits, inserir } = await montar();
  await inserir({ id: 'cmd-1' });
  const { claim_nonce: nonce } = unica(await buscar());
  const corpo = { claim_nonce: nonce, estado: 'failed', erro: 'recusado', resultado: { b: 2, a: 1 } };
  assert.deepEqual((await responder('cmd-1', corpo)).json, { ok: true, estado: 'failed' });
  // Mesmo resultado, chaves por outra ordem: continua o MESMO resultado.
  const replay = await responder('cmd-1', { ...corpo, resultado: { a: 1, b: 2 } }, { agora: minutos(20) });
  assert.equal(replay.estado, 200);
  assert.deepEqual(replay.json, { ok: true, idempotente: true, estado: 'failed' });
  assert.equal((await audits('comando.resultado')).length, 1);
});

test('mesmo nonce com resultado divergente num terminal é 409 e nada muda', async () => {
  const { buscar, responder, comando, inserir } = await montar();
  await inserir({ id: 'cmd-1' });
  const { claim_nonce: nonce } = unica(await buscar());
  await responder('cmd-1', ok(nonce, { resultado: { v: 1 } }));
  for (const divergente of [
    ok(nonce, { resultado: { v: 2 } }),
    ok(nonce),
    { claim_nonce: nonce, estado: 'failed' },
  ]) {
    assert.equal((await responder('cmd-1', divergente)).estado, 409, JSON.stringify(divergente));
  }
  const linha = await comando('cmd-1');
  assert.equal(linha.state, 'succeeded');
  assert.equal(linha.result, '{"v":1}');
});

// ── F. lease expira → recuo → nonce novo só na tentativa nova ─────────────

test('F: lease perdida → pending com recuo 5 min → só depois nasce o nonce novo', async () => {
  const { buscar, comando, inserir } = await montar();
  await inserir({ id: 'cmd-1' });
  const n1 = unica(await buscar()).claim_nonce;

  // Lease expirada (fim em +15): o sweep reenfileira com recuo contado a
  // partir do FIM DA LEASE, não de quando o sweep correu, e limpa o nonce.
  const emRecuo = await buscar({ agora: minutos(16) });
  assert.equal(emRecuo.estado, 204);
  let linha = await comando('cmd-1');
  assert.equal(linha.state, 'pending');
  assert.equal(linha.claim_nonce, null);
  assert.equal(linha.lease_expires_at, null);
  assert.equal(linha.last_error, 'lease expirou sem resultado');
  assert.equal(linha.available_at, minutos(20).toISOString());
  assert.equal((await buscar({ agora: minutos(19) })).estado, 204);

  const t2 = unica(await buscar({ agora: minutos(21) }));
  assert.match(t2.claim_nonce, UUID_V4);
  assert.notEqual(t2.claim_nonce, n1);
  assert.equal(t2.tentativa, 2);
  assert.equal(t2.lease_expira_em, minutos(36).toISOString());
  linha = await comando('cmd-1');
  assert.equal(linha.last_error, null);

  // Segunda lease perdida (fim em +36): recuo de 15 min, mesmo que o sweep só
  // corra muito depois.
  assert.equal((await buscar({ agora: minutos(45) })).estado, 204);
  assert.equal((await comando('cmd-1')).available_at, minutos(51).toISOString());
  assert.equal((await buscar({ agora: minutos(50) })).estado, 204);
  assert.equal(unica(await buscar({ agora: minutos(51) })).tentativa, 3);
});

// ── G. N1 atrasado quando N2 já existe → 409 ──────────────────────────────

test('G: resultado atrasado do nonce N1 com N2 vivo é 409 e não altera nada', async () => {
  const { buscar, responder, comando, audits, inserir } = await montar();
  await inserir({ id: 'cmd-1' });
  const n1 = unica(await buscar()).claim_nonce;
  const n2 = unica(await buscar({ agora: minutos(21) })).claim_nonce;
  const antes = await comando('cmd-1');

  const atrasado = await responder('cmd-1', ok(n1, { resultado: { x: 1 } }), { agora: minutos(22) });
  assert.equal(atrasado.estado, 409);
  assert.deepEqual(await comando('cmd-1'), antes);
  assert.equal((await audits('comando.resultado')).length, 0);

  // A tentativa viva continua a poder fechar.
  assert.equal((await responder('cmd-1', ok(n2), { agora: minutos(23) })).estado, 200);
});

test('nonce de uma tentativa morta durante o recuo, ou de um comando nunca entregue, é 409', async () => {
  const { buscar, responder, comando, inserir } = await montar();
  await inserir({ id: 'cmd-1' });
  await inserir({ id: 'cmd-2', criado: 1 });
  const n1 = unica(await buscar()).claim_nonce;
  // Lease perdida: o sweep limpa o nonce ANTES da guarda — o POST não fecha.
  assert.equal((await responder('cmd-1', ok(n1), { agora: minutos(16) })).estado, 409);
  assert.equal((await comando('cmd-1')).state, 'pending');
  // cmd-2 está pending e nunca foi entregue: nenhum nonce o fecha.
  assert.equal((await responder('cmd-2', ok(crypto.randomUUID()))).estado, 409);
});

// ── H. dois GET concorrentes → uma única tentativa ────────────────────────

test('H: dois GET concorrentes da mesma loja recebem a MESMA tentativa (attempts = 1)', async () => {
  const { buscar, comando, inserir } = await montar();
  await inserir({ id: 'cmd-1' });
  // As duas execuções entrelaçam-se nos awaits: ambas veem a cabeça pending
  // antes de qualquer UPDATE; só uma transição pending -> running grava.
  const [a, b, c] = await Promise.all([buscar(), buscar(), buscar()]);
  const nonces = new Set([a, b, c].map((r) => unica(r).claim_nonce));
  assert.equal(nonces.size, 1);
  const linha = await comando('cmd-1');
  assert.equal(linha.attempts, 1);
  assert.equal(linha.claim_nonce, [...nonces][0]);
});

// ── I. isolamento por AGENT_TOKEN ─────────────────────────────────────────

test('I: o token da loja B não vê nem fecha comandos da loja A — 404 indistinguível', async () => {
  const { buscar, responder, comando, inserir, tokenB } = await montar();
  await inserir({ id: 'cmd-a' });
  const nonceA = unica(await buscar()).claim_nonce;

  assert.equal((await buscar({ bearer: tokenB })).estado, 204);
  const alheio = await responder('cmd-a', ok(nonceA), { bearer: tokenB });
  const inexistente = await responder('cmd-nenhum', ok(nonceA), { bearer: tokenB });
  assert.equal(alheio.estado, 404);
  assert.deepEqual(alheio.json, inexistente.json);
  assert.equal((await comando('cmd-a')).state, 'running');
});

test('a fila de uma loja não bloqueia nem é bloqueada pela de outra', async () => {
  const { buscar, inserir, tokenB } = await montar();
  await inserir({ id: 'cmd-a' });
  await inserir({ id: 'cmd-b', storeId: 'loja-b', criado: 1 });
  assert.equal(unica(await buscar()).id, 'cmd-a');
  assert.equal(unica(await buscar({ bearer: tokenB })).id, 'cmd-b');
});

test('HOST_TOKEN é 403; token inválido, revogado ou em falta é 401', async () => {
  const { env, pedir, hostToken, inserir, comando } = await montar();
  await inserir({ id: 'cmd-1' });
  const revogado = await criarAgentToken(env.APP_DB, { storeId: 'loja-a', revogado: true });
  for (const caminho of ['/v1/comandos', '/v1/comandos/cmd-1/resultado']) {
    const metodo = caminho.endsWith('resultado') ? 'POST' : 'GET';
    assert.equal((await pedir(caminho, { metodo, bearer: hostToken })).estado, 403, caminho);
    for (const bearer of [revogado, 'inventado', null]) {
      assert.equal((await pedir(caminho, { metodo, bearer })).estado, 401, caminho);
    }
  }
  assert.equal((await comando('cmd-1')).state, 'pending');
});

// ── J. terminal nunca volta a ser entregue ────────────────────────────────

test('J: terminais (succeeded, failed, expired) nunca voltam a ser entregues', async () => {
  const { db, buscar, inserir } = await montar();
  for (const [i, estado] of ['succeeded', 'failed', 'expired'].entries()) {
    await inserir({ id: `cmd-${estado}`, criado: i });
    await db.prepare('UPDATE commands SET state = ? WHERE id = ?').bind(estado, `cmd-${estado}`).run();
  }
  assert.equal((await buscar()).estado, 204);
  await inserir({ id: 'cmd-vivo', criado: 10 });
  assert.equal(unica(await buscar()).id, 'cmd-vivo');
});

// ── FIFO ──────────────────────────────────────────────────────────────────

test('FIFO estrita: um comando em voo, no máximo um devolvido, pela ordem de enfileiramento', async () => {
  const { buscar, responder, inserir } = await montar();
  await inserir({ id: 'cmd-1', criado: 0 });
  await inserir({ id: 'cmd-2', criado: 0 });
  await inserir({ id: 'cmd-3', criado: 0 });

  const ordem = [];
  for (let m = 0; m < 3; m++) {
    const t = unica(await buscar({ agora: minutos(m) }));
    // Enquanto está em voo, é sempre o mesmo que volta.
    assert.equal(unica(await buscar({ agora: minutos(m) })).id, t.id);
    ordem.push(t.id);
    await responder(t.id, ok(t.claim_nonce), { agora: minutos(m) });
  }
  assert.deepEqual(ordem, ['cmd-1', 'cmd-2', 'cmd-3']);
  assert.equal((await buscar({ agora: minutos(3) })).estado, 204);
});

test('FIFO: com o mesmo created_at desempata a ordem de enfileiramento', async () => {
  const { buscar, inserir } = await montar();
  await inserir({ id: 'z-primeiro' });
  await inserir({ id: 'a-segundo' });
  assert.equal(unica(await buscar()).id, 'z-primeiro');
});

test('uma cabeça em recuo bloqueia os comandos seguintes', async () => {
  const { buscar, comando, inserir } = await montar();
  await inserir({ id: 'cmd-1', criado: 0 });
  await inserir({ id: 'cmd-2', criado: 1 });
  unica(await buscar());
  // cmd-1 perde a lease e fica em recuo; cmd-2 está disponível mas é mais novo.
  assert.equal((await buscar({ agora: minutos(16) })).estado, 204);
  assert.equal((await comando('cmd-2')).state, 'pending');
  assert.equal((await comando('cmd-2')).attempts, 0);
  assert.equal(unica(await buscar({ agora: minutos(21) })).id, 'cmd-1');
});

// ── Esgotamento, TTL e audit do sweep ─────────────────────────────────────

test('3 leases perdidas → failed terminal, audit comando.falhado uma só vez', async () => {
  const { db, buscar, comando, audits, inserir } = await montar();
  await inserir({ id: 'cmd-1' });
  await inserir({ id: 'cmd-2', criado: 1 });
  unica(await buscar());                         // tentativa 1, lease até +15
  unica(await buscar({ agora: minutos(21) }));   // tentativa 2, lease até +36
  unica(await buscar({ agora: minutos(51) }));   // tentativa 3, lease até +66
  // A 3.ª lease perdida esgota: failed, sem recuo, sem nonce.
  const seguinte = unica(await buscar({ agora: minutos(67) }));
  assert.equal(seguinte.id, 'cmd-2'); // a fila avança
  const linha = await comando('cmd-1');
  assert.equal(linha.state, 'failed');
  assert.equal(linha.last_error, 'tentativas esgotadas sem resultado');
  assert.equal(linha.claim_nonce, null);
  assert.equal(linha.attempts, 3);

  // Sweeps repetidos não duplicam o audit.
  await varrerComandos(db, minutos(69));
  await varrerComandos(db, minutos(70));
  const falhados = await audits('comando.falhado');
  assert.equal(falhados.length, 1);
  assert.equal(falhados[0].alvo, 'cmd-1');
  assert.equal(falhados[0].ator, 'sweep');
});

test('TTL: pending ou running com o TTL atingido → expired, audit uma só vez, nunca entregue', async () => {
  const { db, buscar, comando, audits, inserir } = await montar();
  await inserir({ id: 'cmd-pendente', ttl: 10 });
  await inserir({ id: 'cmd-em-voo', storeId: 'loja-b', ttl: 10 });
  // cmd-em-voo é entregue (TTL ainda não atingido) e perde a lease depois do TTL.
  await db.prepare(
    `UPDATE commands SET state = 'running', attempts = 1, claim_nonce = ?, lease_expires_at = ?
     WHERE id = 'cmd-em-voo'`,
  ).bind(crypto.randomUUID(), minutos(15).toISOString()).run();

  assert.equal((await buscar({ agora: minutos(11) })).estado, 204);
  assert.equal((await comando('cmd-pendente')).state, 'expired');
  assert.equal((await comando('cmd-em-voo')).state, 'running'); // lease ainda viva

  await varrerComandos(db, minutos(16));
  const emVoo = await comando('cmd-em-voo');
  assert.equal(emVoo.state, 'expired');
  assert.equal(emVoo.claim_nonce, null);
  await varrerComandos(db, minutos(17));
  assert.deepEqual((await audits('comando.expirado')).map((a) => a.alvo).sort(),
    ['cmd-em-voo', 'cmd-pendente']);
});

// ── Forma do pedido ───────────────────────────────────────────────────────

test('GET com query string é 400; o GET não aceita parâmetros que escolham a loja', async () => {
  const { pedir, comando, inserir } = await montar();
  await inserir({ id: 'cmd-1' });
  for (const q of ['?store_id=loja-b', '?x=1', '?loja=loja-a']) {
    assert.equal((await pedir(`/v1/comandos${q}`)).estado, 400, q);
  }
  assert.equal((await comando('cmd-1')).state, 'pending');
});

test('corpo do resultado fora do contrato é 400', async () => {
  const { buscar, responder, pedir, comando, inserir } = await montar();
  await inserir({ id: 'cmd-1' });
  const { claim_nonce: nonce } = unica(await buscar());
  const invalidos = {
    'chave extra': ok(nonce, { store_id: 'loja-a' }),
    'nonce em falta': { estado: 'succeeded' },
    'nonce hex ad hoc': ok('0123456789abcdef0123456789abcdef'),
    'nonce em maiúsculas': ok(nonce.toUpperCase()),
    'nonce com espaços': ok(` ${nonce}`),
    'estado desconhecido': { claim_nonce: nonce, estado: 'ok' },
    'erro com succeeded': ok(nonce, { erro: 'x' }),
    'erro não texto': { claim_nonce: nonce, estado: 'failed', erro: 42 },
    'resultado array': ok(nonce, { resultado: [1] }),
    'resultado null': ok(nonce, { resultado: null }),
    'resultado texto': ok(nonce, { resultado: 'feito' }),
    'resultado > 4 KB': ok(nonce, { resultado: { texto: 'x'.repeat(4096) } }),
  };
  for (const [caso, corpo] of Object.entries(invalidos)) {
    assert.equal((await responder('cmd-1', corpo)).estado, 400, caso);
  }
  for (const corpo of [null, [], 'succeeded']) {
    assert.equal((await responder('cmd-1', corpo)).estado, 400, JSON.stringify(corpo));
  }
  assert.equal((await pedir('/v1/comandos/cmd-1/resultado', { metodo: 'POST', texto: '{"x":' })).estado, 400);
  assert.equal((await pedir('/v1/comandos/cmd-1/resultado', { metodo: 'POST' })).estado, 400);
  assert.equal((await pedir('/v1/comandos/%E0%A4%A/resultado', { metodo: 'POST', corpo: ok(nonce) })).estado, 400);
  assert.equal((await comando('cmd-1')).state, 'running');
});

test('um resultado de 4 KB exatos é aceite; um corpo acima de 16 KB é 413', async () => {
  const { buscar, responder, inserir } = await montar();
  await inserir({ id: 'cmd-1' });
  const { claim_nonce: nonce } = unica(await buscar());
  const enorme = await responder('cmd-1', ok(nonce, { resultado: { t: 'x'.repeat(17 * 1024) } }));
  assert.equal(enorme.estado, 413);
  const exato = { t: 'x'.repeat(4096 - '{"t":""}'.length) };
  assert.equal(JSON.stringify(exato).length, 4096);
  assert.equal((await responder('cmd-1', ok(nonce, { resultado: exato }))).estado, 200);
});

// ── Redação e audit ───────────────────────────────────────────────────────

test('resultado e erro são redigidos antes de persistir; o audit não leva nonce, token nem resultado', async () => {
  const { db, buscar, responder, comando, audits, inserir, tokenA } = await montar();
  await inserir({ id: 'cmd-1' });
  const { claim_nonce: nonce } = unica(await buscar());
  const pareceToken = 'Q'.repeat(43);
  // Enchimento com espaços: não tem a forma de credencial, só testa o corte.
  const erroBruto = `falhou com ${pareceToken} ${'ab '.repeat(300)}`;
  const r = await responder('cmd-1', {
    claim_nonce: nonce,
    estado: 'failed',
    erro: erroBruto,
    resultado: { detalhe: `Bearer${pareceToken}`, access_token: 'curto', aninhado: { lista: [pareceToken] } },
  });
  assert.equal(r.estado, 200);

  const linha = await comando('cmd-1');
  assert.ok(linha.last_error.startsWith('falhou com [redigido] '));
  assert.equal(linha.last_error.length, 500);
  assert.deepEqual(JSON.parse(linha.result), {
    access_token: '[redigido]',
    aninhado: { lista: ['[redigido]'] },
    detalhe: '[redigido]',
  });

  const { results: todos } = await db.prepare('SELECT * FROM audit_log').all();
  const textoAudit = JSON.stringify(todos);
  for (const proibido of [nonce, tokenA, pareceToken, 'detalhe', 'falhou com']) {
    assert.ok(!textoAudit.includes(proibido), `audit com ${proibido.slice(0, 10)}…`);
  }
  assert.deepEqual(JSON.parse((await audits('comando.resultado'))[0].depois),
    { estado: 'failed', tentativa: 1 });

  // A reentrega do MESMO erro bruto continua idempotente (compara o redigido).
  const replay = await responder('cmd-1', {
    claim_nonce: nonce, estado: 'failed', erro: erroBruto,
    resultado: { detalhe: `Bearer${pareceToken}`, access_token: 'curto', aninhado: { lista: [pareceToken] } },
  });
  assert.deepEqual(replay.json, { ok: true, idempotente: true, estado: 'failed' });
});

test('as respostas nunca ecoam o token nem o resultado enviado', async () => {
  const { buscar, responder, inserir, tokenA } = await montar();
  await inserir({ id: 'cmd-1' });
  const { claim_nonce: nonce } = unica(await buscar());
  for (const r of [
    await responder('cmd-1', ok(nonce, { resultado: { segredo_x: 'valor-unico-123' } })),
    await responder('cmd-1', ok(nonce, { resultado: { segredo_x: 'outro-valor-456' } })),
    await responder('cmd-1', ok(nonce, { extra: 'valor-extra-789' })),
  ]) {
    for (const proibido of [tokenA, 'valor-unico-123', 'outro-valor-456', 'valor-extra-789']) {
      assert.ok(!r.texto.includes(proibido));
    }
  }
});

// ── Fix pass 1 — MEDIUM 1: chave JSON «__proto__» ─────────────────────────

test('«__proto__» sobrevive como chave própria na redação, na persistência e no replay', async () => {
  const { buscar, responder, comando, inserir } = await montar();
  await inserir({ id: 'cmd-1' });
  const { claim_nonce: nonce } = unica(await buscar());
  // O corpo chega como texto JSON: JSON.parse cria «__proto__» como própria.
  const corpo = (x) => JSON.parse(
    `{"claim_nonce":"${nonce}","estado":"succeeded","resultado":{"__proto__":{"x":${x}},"a":1}}`,
  );

  assert.equal((await responder('cmd-1', corpo(1))).estado, 200);
  assert.equal((await comando('cmd-1')).result, '{"__proto__":{"x":1},"a":1}');

  // O MESMO resultado (também por outra ordem de chaves) é idempotente…
  const mesmo = await responder('cmd-1', corpo(1));
  assert.deepEqual(mesmo.json, { ok: true, idempotente: true, estado: 'succeeded' });
  const outraOrdem = JSON.parse(
    `{"claim_nonce":"${nonce}","estado":"succeeded","resultado":{"a":1,"__proto__":{"x":1}}}`,
  );
  assert.equal((await responder('cmd-1', outraOrdem)).estado, 200);
  // …e um resultado que só diverge dentro de «__proto__» é 409, sem mutação.
  assert.equal((await responder('cmd-1', corpo(2))).estado, 409);
  assert.equal((await comando('cmd-1')).result, '{"__proto__":{"x":1},"a":1}');
});

test('«__proto__» não polui protótipos: nem Object.prototype nem a cópia redigida', () => {
  const original = JSON.parse('{"__proto__":{"poluido":1,"token":"t"},"lista":[{"__proto__":{"k":2}}]}');
  const copia = redigir(original);
  assert.deepEqual(Object.keys(copia), ['__proto__', 'lista']);
  assert.equal(Object.getPrototypeOf(copia), Object.prototype);
  assert.equal(copia.poluido, undefined);
  assert.equal(({}).poluido, undefined);
  assert.equal(Object.prototype.poluido, undefined);
  // A redação por nome continua a atuar DENTRO de «__proto__».
  assert.equal(JSON.stringify(copia),
    '{"__proto__":{"poluido":1,"token":"[redigido]"},"lista":[{"__proto__":{"k":2}}]}');
});

// ── Fix pass 1 — MEDIUM 2: FIFO por ordem persistida, nunca por rowid ──────

test('FIFO: rowids invertidos (e VACUUM) não mudam a ordem — vence a queue_seq persistida', async () => {
  const { db, buscar, responder, inserir, comando } = await montar();
  await inserir({ id: 'cmd-a' });   // enfileirado primeiro
  await inserir({ id: 'cmd-b' });   // enfileirado depois, mesmo created_at
  // O cenário do reviewer: A com rowid alto, B com rowid baixo.
  db.sqlite.prepare('UPDATE commands SET rowid = 100 WHERE id = ?').run('cmd-a');
  db.sqlite.prepare('UPDATE commands SET rowid = 1 WHERE id = ?').run('cmd-b');
  db.sqlite.exec('VACUUM');
  assert.equal((await comando('cmd-a')).created_at, (await comando('cmd-b')).created_at);
  assert.ok((await comando('cmd-a')).queue_seq < (await comando('cmd-b')).queue_seq);

  const primeiro = unica(await buscar());
  assert.equal(primeiro.id, 'cmd-a');
  await responder('cmd-a', ok(primeiro.claim_nonce));
  assert.equal(unica(await buscar()).id, 'cmd-b');
});

test('FIFO: a seleção e a guarda do claim usam a MESMA ordem (queue_seq, não created_at)', async () => {
  const { buscar, inserir } = await montar();
  // A entra primeiro na fila mas com created_at MAIS NOVO do que B. Se a
  // seleção usasse queue_seq e a guarda created_at (ou vice-versa), a
  // cabeça escolhida seria recusada pela guarda e o GET daria 204.
  await inserir({ id: 'cmd-a', criado: 5 });
  await inserir({ id: 'cmd-b', criado: 0 });
  const t = unica(await buscar({ agora: minutos(6) }));
  assert.equal(t.id, 'cmd-a');
  assert.equal(t.tentativa, 1);
});

test('FIFO: enfileiramentos concorrentes nunca recebem a mesma ordem; o índice único é o backstop', async () => {
  const { db, inserir, tokenB } = await montar();
  const ids = Array.from({ length: 12 }, (_, i) => `cmd-${i}`);
  const linhas = await Promise.all(ids.map((id, i) =>
    inserir({ id, storeId: i % 2 ? 'loja-b' : 'loja-a' })));
  const ordens = linhas.map((l) => l.queue_seq);
  assert.equal(new Set(ordens).size, ids.length);
  assert.ok(ordens.every((n) => Number.isSafeInteger(n) && n > 0));
  // Uma ordem repetida escrita à mão falha alto em vez de empatar a fila.
  await assert.rejects(db.prepare(
    `INSERT INTO commands (id, store_id, type, state, created_at, expires_at, queue_seq)
     VALUES ('dup', 'loja-a', 'teste', 'pending', ?, ?, ?)`,
  ).bind(AGORA.toISOString(), minutos(60).toISOString(), ordens[0]).run(), /UNIQUE/);
  assert.ok(tokenB);
});

test('FIFO: lojas independentes — enfileiramentos intercalados não se bloqueiam', async () => {
  const { buscar, responder, inserir, tokenB } = await montar();
  await inserir({ id: 'a-1' });
  await inserir({ id: 'b-1', storeId: 'loja-b' });
  await inserir({ id: 'a-2' });
  await inserir({ id: 'b-2', storeId: 'loja-b' });
  // A tem a cabeça em voo; B continua a sua fila sem esperar por A.
  const a1 = unica(await buscar());
  const b1 = unica(await buscar({ bearer: tokenB }));
  assert.deepEqual([a1.id, b1.id], ['a-1', 'b-1']);
  await responder('b-1', ok(b1.claim_nonce), { bearer: tokenB });
  assert.equal(unica(await buscar({ bearer: tokenB })).id, 'b-2');
  assert.equal(unica(await buscar()).id, 'a-1'); // A continua na sua cabeça
});

// ── Fix pass 2 — um comando sem queue_seq bloqueia a fila (fail-closed) ───

// Um comando não terminal sem posição na fila, escrito fora de
// enfileirarComando (queue_seq NULL). `ttl` em minutos a partir de AGORA.
function inserirSemOrdem(db, { id, storeId = 'loja-a', state = 'pending', ttl = 30 }) {
  return db.prepare(
    `INSERT INTO commands (id, store_id, type, state, created_at, expires_at)
     VALUES (?, ?, 'teste', ?, ?, ?)`,
  ).bind(id, storeId, state, minutos(-10).toISOString(), minutos(ttl).toISOString()).run();
}

test('um pending sem queue_seq bloqueia a loja: GET 204 e o comando seguinte não é reclamado', async () => {
  const { db, buscar, comando, inserir } = await montar();
  await inserirSemOrdem(db, { id: 'sem-ordem' });
  await inserir({ id: 'seguinte' });

  for (const m of [0, 5, 29]) {
    const r = await buscar({ agora: minutos(m) });
    assert.equal(r.estado, 204, `minuto ${m}`);
    assert.equal(r.cache, 'no-store');
  }
  const seguinte = await comando('seguinte');
  assert.equal(seguinte.state, 'pending');
  assert.equal(seguinte.attempts, 0);
  assert.equal(seguinte.claim_nonce, null);
  // Não se inventa ordem nem se entrega o bloqueador.
  const bloqueador = await comando('sem-ordem');
  assert.equal(bloqueador.state, 'pending');
  assert.equal(bloqueador.queue_seq, null);
  assert.equal(bloqueador.attempts, 0);
});

test('quando o bloqueador expira pelo TTL, o comando seguinte passa a ser entregue', async () => {
  const { buscar, comando, audits, inserir, db } = await montar();
  await inserirSemOrdem(db, { id: 'sem-ordem', ttl: 30 });
  await inserir({ id: 'seguinte' });
  assert.equal((await buscar({ agora: minutos(29) })).estado, 204);

  const t = unica(await buscar({ agora: minutos(30) }));
  assert.equal(t.id, 'seguinte');
  assert.equal(t.tentativa, 1);
  assert.equal((await comando('sem-ordem')).state, 'expired');
  assert.deepEqual((await audits('comando.expirado')).map((a) => a.alvo), ['sem-ordem']);
});

test('um running sem queue_seq também bloqueia e sai pelo fluxo normal (lease perdida → TTL)', async () => {
  const { db, buscar, comando, inserir } = await montar();
  await inserirSemOrdem(db, { id: 'sem-ordem', ttl: 60 });
  await db.prepare(
    `UPDATE commands SET state = 'running', attempts = 1, claim_nonce = ?, lease_expires_at = ?
     WHERE id = 'sem-ordem'`,
  ).bind(crypto.randomUUID(), minutos(15).toISOString()).run();
  await inserir({ id: 'seguinte' });

  // Nem é reentregue (não tem posição) nem deixa passar o seguinte.
  assert.equal((await buscar({ agora: minutos(1) })).estado, 204);
  // Lease perdida: volta a pending, continua sem ordem e continua a bloquear.
  assert.equal((await buscar({ agora: minutos(20) })).estado, 204);
  assert.equal((await comando('sem-ordem')).state, 'pending');
  assert.equal((await comando('seguinte')).attempts, 0);
  // TTL atingido: sai, e a fila avança.
  assert.equal(unica(await buscar({ agora: minutos(60) })).id, 'seguinte');
  assert.equal((await comando('sem-ordem')).state, 'expired');
});

test('um comando sem queue_seq na loja A não bloqueia a loja B', async () => {
  const { db, buscar, inserir, tokenB } = await montar();
  await inserirSemOrdem(db, { id: 'sem-ordem-a' });
  await inserir({ id: 'a-1' });
  await inserir({ id: 'b-1', storeId: 'loja-b' });
  assert.equal((await buscar()).estado, 204);
  assert.equal(unica(await buscar({ bearer: tokenB })).id, 'b-1');
});

test('a guarda do claim também bloqueia: um sem-ordem que aparece depois da seleção impede o claim', async () => {
  // A seleção já escolheu `seguinte` como cabeça; imediatamente antes do
  // UPDATE condicional aparece um sem-ordem na mesma loja. Só a guarda
  // pode travar o claim — se ela não considerasse NULL bloqueante, havia
  // ultrapassagem.
  const base = d1Memoria();
  await criarLoja(base, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  await criarLoja(base, { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' });
  let injetado = false;
  const db = {
    sqlite: base.sqlite,
    batch: (statements) => base.batch(statements),
    prepare(sql) {
      if (!injetado && sql.includes("SET state = 'running', claim_nonce = ?")) {
        injetado = true;
        base.sqlite.prepare(
          `INSERT INTO commands (id, store_id, type, state, created_at, expires_at)
           VALUES ('sem-ordem', 'loja-a', 'teste', 'pending', ?, ?)`,
        ).run(minutos(-10).toISOString(), minutos(30).toISOString());
      }
      return base.prepare(sql);
    },
  };
  const { buscar, comando, inserir } = await montar({ db });
  await inserir({ id: 'seguinte' });

  assert.equal((await buscar()).estado, 204);
  assert.ok(injetado, 'o cenário não chegou à guarda do claim');
  assert.equal((await comando('seguinte')).state, 'pending');
  assert.equal((await comando('seguinte')).attempts, 0);
});

test('concorrência e retries não ultrapassam um sem-ordem', async () => {
  const { db, buscar, comando, inserir } = await montar();
  await inserirSemOrdem(db, { id: 'sem-ordem' });
  await inserir({ id: 'seguinte-1' });
  await inserir({ id: 'seguinte-2' });
  const respostas = await Promise.all(Array.from({ length: 5 }, () => buscar()));
  assert.deepEqual(respostas.map((r) => r.estado), [204, 204, 204, 204, 204]);
  for (let m = 1; m < 30; m += 7) assert.equal((await buscar({ agora: minutos(m) })).estado, 204);
  for (const id of ['seguinte-1', 'seguinte-2']) {
    assert.equal((await comando(id)).attempts, 0, id);
  }
});

// ── Fix pass 1 — MEDIUM 3: running legado com lease NULL ──────────────────

const MIGRACOES_ANTES_0005 = ['0001_schema.sql', '0002_provisioning_retry.sql',
  '0003_claim_nonce.sql', '0004_store_runtime_state.sql'];

// Uma APP D1 no schema anterior à 0005, com linhas legadas, depois
// actualizada com a 0005 em modo ESTRITO (como o wrangler a aplica).
async function baseLegadaActualizada(linhasLegadas) {
  const db = d1Memoria({ migrar: false });
  for (const nome of MIGRACOES_ANTES_0005) aplicarFicheiroEstrito(db.sqlite, ficheiroMigracao(nome));
  await criarLoja(db, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  await criarLoja(db, { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' });
  for (const l of linhasLegadas) {
    await db.prepare(
      `INSERT INTO commands (id, store_id, type, state, attempts, created_at, started_at, expires_at)
       VALUES (?, 'loja-a', 'teste', ?, ?, ?, ?, ?)`,
    ).bind(l.id, l.state, l.attempts ?? 0, minutos(l.criado).toISOString(),
      l.iniciado == null ? null : minutos(l.iniciado).toISOString(),
      minutos(l.ttl ?? 24 * 60).toISOString()).run();
  }
  aplicarFicheiroEstrito(db.sqlite, ficheiroMigracao('0005_command_attempts.sql'));
  return db;
}

test('upgrade: running legado com lease NULL é recuperado pela máquina de estados e a fila avança', async () => {
  const db = await baseLegadaActualizada([
    { id: 'legado', state: 'running', attempts: 1, criado: -61, iniciado: -60 },
    { id: 'seguinte', state: 'pending', criado: -30 },
  ]);
  const { buscar, responder, comando } = await montar({ db });

  const migrado = await comando('legado');
  assert.equal(migrado.state, 'running');
  assert.equal(migrado.lease_expires_at, minutos(-60).toISOString()); // lease terminou no início
  assert.equal(migrado.claim_nonce, null);
  assert.deepEqual([migrado.queue_seq, (await comando('seguinte')).queue_seq], [1, 2]);

  // O primeiro GET: o sweep trata a lease como perdida (recuo de 5 min
  // contado do fim dela, já passado) e a cabeça é reclamada como tentativa 2.
  const t = unica(await buscar());
  assert.equal(t.id, 'legado');
  assert.equal(t.tentativa, 2);
  await responder('legado', ok(t.claim_nonce));
  // A fila não ficou presa: o comando seguinte é entregue.
  assert.equal(unica(await buscar()).id, 'seguinte');
});

test('upgrade: running legado já sem tentativas fecha failed e não bloqueia o seguinte', async () => {
  const db = await baseLegadaActualizada([
    { id: 'legado', state: 'running', attempts: 3, criado: -61, iniciado: -60 },
    { id: 'seguinte', state: 'pending', criado: -30 },
  ]);
  const { buscar, comando, audits } = await montar({ db });
  assert.equal(unica(await buscar()).id, 'seguinte');
  const legado = await comando('legado');
  assert.equal(legado.state, 'failed');
  assert.equal(legado.last_error, 'tentativas esgotadas sem resultado');
  assert.equal((await audits('comando.falhado')).length, 1);
});

test('rede de segurança: um running com lease NULL criado depois da 0005 também não prende a fila', async () => {
  const { db, buscar, comando, inserir } = await montar();
  await inserir({ id: 'cmd-1' });
  await inserir({ id: 'cmd-2' });
  // Uma escrita fora do caminho normal deixa a cabeça running sem lease.
  await db.prepare(
    `UPDATE commands SET state = 'running', attempts = 1, started_at = ?, lease_expires_at = NULL
     WHERE id = 'cmd-1'`,
  ).bind(minutos(-30).toISOString()).run();
  const t = unica(await buscar());
  assert.equal(t.id, 'cmd-1');
  assert.equal(t.tentativa, 2);
  assert.equal((await comando('cmd-1')).lease_expires_at, minutos(15).toISOString());
});
