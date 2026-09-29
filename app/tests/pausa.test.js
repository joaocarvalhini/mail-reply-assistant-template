// M2-F — pausar/retomar de ponta a ponta pelo Worker, pelos dois planos
// (BETA-ARCHITECTURE.md §3.3, §5, §11.5; CONTRATO-API.md §«Pausar e
// retomar»):
//
//   - o lojista pede pelo plano da app (Access + membership): outra loja é
//     404, indistinguível de inexistente;
//   - o id do comando é derivado da loja e da chave do browser: replay da
//     mesma chave = o mesmo comando, sem segunda linha nem segundo audit;
//   - o comando segue pelo canal do M2-E (sem segunda fila): o host da loja
//     recebe-o, o de outra loja não;
//   - o estado «pausada» mostrado vem SÓ do relato do host, nunca do pedido
//     nem do resultado do comando.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

import { criarWorker } from '../src/worker.js';
import { TTL_COMANDO_HORAS, idDoComando } from '../src/pausa.js';
import { d1IntakeMemoria, d1Memoria } from './d1-memoria.js';
import {
  AGORA, CONFIG_ACCESS, accessFalso, criarAgentToken, criarLoja, criarMembership,
  criarUtilizador, payloadAccess,
} from './helpers.js';

const AGENTE = 'agente.exemplo';
const APP = 'app.exemplo';
const FORMA = JSON.parse(readFileSync(new URL('./situacao-1.json', import.meta.url), 'utf8'));
const minutos = (n) => new Date(AGORA.getTime() + n * 60_000);
const chave = () => crypto.randomUUID();

async function montar() {
  const access = await accessFalso();
  const env = {
    APP_DB: d1Memoria(),
    INTAKE_DB: d1IntakeMemoria(),
    ACCESS_TEAM_DOMAIN: CONFIG_ACCESS.teamDomain,
    ACCESS_AUD: CONFIG_ACCESS.audience,
    AGENTE_HOSTNAME: AGENTE,
  };
  const db = env.APP_DB;
  await criarLoja(db, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  await criarLoja(db, { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' });
  const tokenA = await criarAgentToken(db, { storeId: 'loja-a' });
  const tokenB = await criarAgentToken(db, { storeId: 'loja-b' });
  // Ana é da loja A; Rui é da loja B.
  await criarUtilizador(db, { id: 'user-1', email: 'ana@loja.example' });
  await criarUtilizador(db, { id: 'user-2', email: 'rui@loja.example' });
  await criarMembership(db, { userId: 'user-1', storeId: 'loja-a' });
  await criarMembership(db, { userId: 'user-2', storeId: 'loja-b' });
  const jwtAna = await access.assinar(payloadAccess({
    sub: 'user-1', email: 'ana@loja.example', aud: CONFIG_ACCESS.audience,
  }));
  const jwtRui = await access.assinar(payloadAccess({
    sub: 'user-2', email: 'rui@loja.example', aud: CONFIG_ACCESS.audience,
  }));

  async function pedir(host, caminho, { metodo = 'GET', bearer, jwt, corpo, agora = AGORA } = {}) {
    const headers = {};
    if (bearer) headers.Authorization = `Bearer ${bearer}`;
    if (jwt) headers['Cf-Access-Jwt-Assertion'] = jwt;
    let body;
    if (corpo !== undefined) {
      headers['Content-Type'] = 'application/json';
      body = typeof corpo === 'string' ? corpo : JSON.stringify(corpo);
    }
    const worker = criarWorker({ buscarJwks: access.buscar, relogio: () => agora });
    const resposta = await worker.fetch(
      new Request(`https://${host}${caminho}`, { method: metodo, headers, body }), env,
    );
    const bruto = await resposta.text();
    return { estado: resposta.status, texto: bruto, json: bruto ? JSON.parse(bruto) : null };
  }

  // Plano da app — o lojista.
  const pedirComando = (storeId, corpo, { jwt = jwtAna, agora } = {}) =>
    pedir(APP, `/api/lojas/${storeId}/comandos`, { metodo: 'POST', jwt, corpo, agora });
  const verComandos = (storeId, { jwt = jwtAna, agora } = {}) =>
    pedir(APP, `/api/lojas/${storeId}/comandos`, { jwt, agora });

  // Plano de agente — o sincronizar.py da loja.
  const buscar = (bearer = tokenA, agora = AGORA) =>
    pedir(AGENTE, '/v1/comandos', { bearer, agora });
  const responder = (id, corpo, { bearer = tokenA, agora = AGORA } = {}) =>
    pedir(AGENTE, `/v1/comandos/${id}/resultado`, { metodo: 'POST', bearer, corpo, agora });
  const reportar = (pausada, { bearer = tokenA, loja = 'loja-a', em = '2026-09-17T11:58:00Z', agora = AGORA } = {}) =>
    pedir(AGENTE, '/v1/estado', {
      metodo: 'POST', bearer, agora,
      corpo: { ...structuredClone(FORMA), loja, identificador: loja, em, pausada },
    });

  const linhas = async (sql, ...args) => (await db.prepare(sql).bind(...args).all()).results;

  return {
    db, pedir, pedirComando, verComandos, buscar, responder, reportar, linhas,
    tokenA, tokenB, jwtAna, jwtRui,
  };
}

// ── autorização ───────────────────────────────────────────────────────────

test('sem Access é 401; sem membership é 404, igual a loja inexistente — e nada é escrito', async () => {
  const m = await montar();
  const corpo = { tipo: 'pausar', chave: chave() };
  assert.equal((await m.pedir(APP, '/api/lojas/loja-a/comandos', { metodo: 'POST', corpo })).estado, 401);
  assert.equal((await m.pedir(APP, '/api/lojas/loja-a/comandos')).estado, 401);

  const alheia = await m.pedirComando('loja-b', corpo);
  const inexistente = await m.pedirComando('loja-x', corpo);
  assert.equal(alheia.estado, 404);
  assert.deepEqual(alheia.json, inexistente.json);
  assert.equal((await m.verComandos('loja-b')).estado, 404);
  assert.equal((await m.verComandos('loja-x')).estado, 404);

  assert.deepEqual(await m.linhas('SELECT id FROM commands'), []);
  assert.deepEqual(await m.linhas("SELECT id FROM audit_log WHERE acao = 'comando.emitido'"), []);
});

test('o browser não escolhe a loja nem o id: campos a mais são 400', async () => {
  const m = await montar();
  for (const corpo of [
    { tipo: 'pausar', chave: chave(), store_id: 'loja-b' },
    { tipo: 'pausar', chave: chave(), id: 'cmd-escolhido' },
    { tipo: 'pausar', chave: chave(), payload: { x: 1 } },
  ]) {
    const r = await m.pedirComando('loja-a', corpo);
    assert.equal(r.estado, 400, JSON.stringify(corpo));
  }
  assert.deepEqual(await m.linhas('SELECT id FROM commands'), []);
});

test('só pausar e retomar; chave UUID v4 canónica obrigatória', async () => {
  const m = await montar();
  const maus = [
    { tipo: 'desprovisionar', chave: chave() },
    { tipo: 'publicar', chave: chave() },
    { tipo: 'PAUSAR', chave: chave() },
    { tipo: 'pausar' },
    { tipo: 'pausar', chave: 'curta' },
    { tipo: 'pausar', chave: chave().toUpperCase() },
    { tipo: 'pausar', chave: 42 },
  ];
  for (const corpo of maus) {
    assert.equal((await m.pedirComando('loja-a', corpo)).estado, 400, JSON.stringify(corpo));
  }
  assert.equal((await m.pedirComando('loja-a', '[]')).estado, 400);
  assert.equal((await m.pedirComando('loja-a', 'não é json')).estado, 400);
  assert.deepEqual(await m.linhas('SELECT id FROM commands'), []);
});

// ── criação e idempotência ────────────────────────────────────────────────

test('pausar cria UM comando pending pelo canal do M2-E, com audit da emissão', async () => {
  const m = await montar();
  const k = chave();
  const r = await m.pedirComando('loja-a', { tipo: 'pausar', chave: k });
  assert.equal(r.estado, 201, r.texto);
  assert.equal(r.json.replay, false);
  const { comando } = r.json;
  assert.equal(comando.id, await idDoComando('loja-a', k));
  assert.match(comando.id, /^cmd-[0-9a-f]{32}$/);
  assert.equal(comando.tipo, 'pausar');
  assert.equal(comando.estado, 'pending');
  assert.equal(comando.tentativas, 0);
  assert.equal(comando.erro, null);
  assert.equal(comando.expira_em, new Date(AGORA.getTime() + TTL_COMANDO_HORAS * 3_600_000).toISOString());
  // Nada de transporte vai para o browser.
  for (const campo of ['payload', 'resultado', 'result', 'claim_nonce', 'lease_expira_em', 'queue_seq']) {
    assert.ok(!(campo in comando), campo);
  }

  const [linha] = await m.linhas('SELECT * FROM commands');
  assert.equal(linha.store_id, 'loja-a');
  assert.equal(linha.payload, '{}');
  assert.equal(linha.state, 'pending');
  assert.ok(Number.isInteger(linha.queue_seq), 'entrou pela fila (queue_seq)');

  const audits = await m.linhas("SELECT * FROM audit_log WHERE acao = 'comando.emitido'");
  assert.equal(audits.length, 1);
  assert.equal(audits[0].store_id, 'loja-a');
  assert.equal(audits[0].ator, 'user-1');
  assert.equal(audits[0].alvo, comando.id);
  assert.deepEqual(JSON.parse(audits[0].depois), { tipo: 'pausar' });
  assert.ok(!audits[0].depois.includes(k), 'a chave do browser não vai para o audit');
});

test('replay da mesma chave devolve o MESMO comando, sem segunda linha nem segundo audit', async () => {
  const m = await montar();
  const k = chave();
  const primeiro = await m.pedirComando('loja-a', { tipo: 'pausar', chave: k });
  const segundo = await m.pedirComando('loja-a', { tipo: 'pausar', chave: k }, { agora: minutos(1) });
  assert.equal(segundo.estado, 200);
  assert.equal(segundo.json.replay, true);
  assert.equal(segundo.json.comando.id, primeiro.json.comando.id);
  assert.equal((await m.linhas('SELECT id FROM commands')).length, 1);
  assert.equal((await m.linhas("SELECT id FROM audit_log WHERE acao = 'comando.emitido'")).length, 1);

  // A mesma chave para OUTRO pedido é conflito, e não escreve nada.
  const outro = await m.pedirComando('loja-a', { tipo: 'retomar', chave: k });
  assert.equal(outro.estado, 409);
  assert.equal((await m.linhas('SELECT id FROM commands')).length, 1);

  // O replay continua válido depois de o comando fechar: devolve o estado atual.
  const entrega = (await m.buscar()).json.comandos[0];
  await m.responder(entrega.id, { claim_nonce: entrega.claim_nonce, estado: 'succeeded', resultado: { pausada: true } });
  const depois = await m.pedirComando('loja-a', { tipo: 'pausar', chave: k });
  assert.equal(depois.estado, 200);
  assert.equal(depois.json.comando.estado, 'succeeded');
  assert.equal((await m.linhas('SELECT id FROM commands')).length, 1);
});

test('as respostas REAIS do Worker passam a prova de identidade do browser (ui/src/api.ts)', async (t) => {
  // O browser só liberta a chave se a resposta for completa e for a da
  // tentativa enviada. Se a forma do servidor mudar sem a UI, este teste
  // rebenta em vez de a UI rejeitar sucessos verdadeiros para sempre.
  let motivo;
  try {
    ({ motivoDeRespostaAmbigua: motivo } = await import('../ui/src/api.ts'));
  } catch {
    t.skip('este Node não corre TypeScript diretamente (>=22.18)');
    return;
  }
  const m = await montar();
  const k = chave();
  const novo = await m.pedirComando('loja-a', { tipo: 'pausar', chave: k });
  assert.equal(novo.estado, 201);
  assert.equal(await motivo(novo.json, 'loja-a', 'pausar', k), null);

  const replay = await m.pedirComando('loja-a', { tipo: 'pausar', chave: k }, { agora: minutos(1) });
  assert.equal(replay.estado, 200);
  assert.equal(await motivo(replay.json, 'loja-a', 'pausar', k), null);

  const entrega = (await m.buscar()).json.comandos[0];
  await m.responder(entrega.id, { claim_nonce: entrega.claim_nonce, estado: 'succeeded', resultado: { pausada: true } });
  const fechado = await m.pedirComando('loja-a', { tipo: 'pausar', chave: k }, { agora: minutos(2) });
  assert.equal(fechado.json.comando.estado, 'succeeded');
  assert.equal(await motivo(fechado.json, 'loja-a', 'pausar', k), null);

  // E nunca serve para outra loja, outro tipo ou outra chave.
  assert.notEqual(await motivo(novo.json, 'loja-b', 'pausar', k), null);
  assert.notEqual(await motivo(novo.json, 'loja-a', 'retomar', k), null);
  assert.notEqual(await motivo(novo.json, 'loja-a', 'pausar', chave()), null);
});

test('a mesma chave noutra loja é outro comando — uma chave nunca alcança a loja alheia', async () => {
  const m = await montar();
  const k = chave();
  const a = await m.pedirComando('loja-a', { tipo: 'pausar', chave: k });
  const b = await m.pedirComando('loja-b', { tipo: 'retomar', chave: k }, { jwt: m.jwtRui });
  assert.equal(a.estado, 201);
  assert.equal(b.estado, 201);
  assert.notEqual(a.json.comando.id, b.json.comando.id);
  const porLoja = await m.linhas('SELECT store_id, type FROM commands ORDER BY store_id');
  assert.deepEqual(porLoja.map((l) => ({ ...l })), [
    { store_id: 'loja-a', type: 'pausar' }, { store_id: 'loja-b', type: 'retomar' },
  ]);
});

test('dois pedidos concorrentes com a mesma chave dão um só comando', async () => {
  const m = await montar();
  const k = chave();
  const [r1, r2] = await Promise.all([
    m.pedirComando('loja-a', { tipo: 'pausar', chave: k }),
    m.pedirComando('loja-a', { tipo: 'pausar', chave: k }),
  ]);
  assert.deepEqual([r1.estado, r2.estado].sort(), [200, 201]);
  assert.equal(r1.json.comando.id, r2.json.comando.id);
  assert.equal((await m.linhas('SELECT id FROM commands')).length, 1);
  assert.equal((await m.linhas("SELECT id FROM audit_log WHERE acao = 'comando.emitido'")).length, 1);
});

// ── ponta a ponta: dashboard → canal → host → relato → dashboard ─────────

test('pausar e retomar dão a volta completa; a UI só vê «pausada» quando o host a reporta', async () => {
  const m = await montar();
  await m.reportar(false, { em: '2026-09-17T11:58:00Z' });
  let visao = await m.verComandos('loja-a');
  assert.equal(visao.json.runtime.pausada, false);

  // 1. o lojista pede pausar
  const pedido = await m.pedirComando('loja-a', { tipo: 'pausar', chave: chave() });
  const id = pedido.json.comando.id;

  // o host de OUTRA loja não o vê
  assert.equal((await m.buscar(m.tokenB)).estado, 204);

  // 2. o host da loja recebe-o (pending → running)
  const recebido = await m.buscar();
  assert.equal(recebido.estado, 200);
  const [entrega] = recebido.json.comandos;
  assert.equal(entrega.id, id);
  assert.equal(entrega.tipo, 'pausar');
  assert.deepEqual(entrega.payload, {});
  visao = await m.verComandos('loja-a', { agora: minutos(1) });
  assert.equal(visao.json.comandos[0].estado, 'running');
  assert.equal(visao.json.comandos[0].tentativas, 1);
  // Intenção em voo não é realidade: continua não pausada.
  assert.equal(visao.json.runtime.pausada, false);

  // 3. o host aplica e reporta o resultado (running → succeeded)
  const fecho = await m.responder(id, {
    claim_nonce: entrega.claim_nonce, estado: 'succeeded', resultado: { pausada: true },
  }, { agora: minutos(1) });
  assert.equal(fecho.estado, 200, fecho.texto);
  visao = await m.verComandos('loja-a', { agora: minutos(1) });
  assert.equal(visao.json.comandos[0].estado, 'succeeded');
  // Nem o resultado do comando é a fonte: sem relato novo, nada muda.
  assert.equal(visao.json.runtime.pausada, false);

  // 4. o relato real do host — é ele que confirma
  await m.reportar(true, { em: '2026-09-17T12:01:00Z', agora: minutos(1) });
  visao = await m.verComandos('loja-a', { agora: minutos(1) });
  assert.equal(visao.json.runtime.pausada, true);

  // 5. retomar, o mesmo percurso
  const retomar = await m.pedirComando('loja-a', { tipo: 'retomar', chave: chave() }, { agora: minutos(2) });
  assert.equal(retomar.estado, 201);
  const [entrega2] = (await m.buscar(m.tokenA, minutos(2))).json.comandos;
  assert.equal(entrega2.tipo, 'retomar');
  await m.responder(entrega2.id, {
    claim_nonce: entrega2.claim_nonce, estado: 'succeeded', resultado: { pausada: false },
  }, { agora: minutos(2) });
  await m.reportar(false, { em: '2026-09-17T12:02:00Z', agora: minutos(2) });
  visao = await m.verComandos('loja-a', { agora: minutos(2) });
  assert.equal(visao.json.runtime.pausada, false);
  assert.deepEqual(visao.json.comandos.map((c) => [c.tipo, c.estado]), [
    ['retomar', 'succeeded'], ['pausar', 'succeeded'],
  ]);
  // Audits: emissão e resultado de cada um, na loja certa.
  const acoes = await m.linhas(
    "SELECT acao, store_id FROM audit_log WHERE acao LIKE 'comando.%' ORDER BY em, acao",
  );
  assert.deepEqual(acoes.map((a) => `${a.store_id}:${a.acao}`).sort(), [
    'loja-a:comando.emitido', 'loja-a:comando.emitido',
    'loja-a:comando.resultado', 'loja-a:comando.resultado',
  ]);
});

test('FIFO: pausar e retomar pedidos seguidos chegam ao host pela ordem do pedido', async () => {
  const m = await montar();
  await m.pedirComando('loja-a', { tipo: 'pausar', chave: chave() });
  await m.pedirComando('loja-a', { tipo: 'retomar', chave: chave() });
  const [primeiro] = (await m.buscar()).json.comandos;
  assert.equal(primeiro.tipo, 'pausar');
  // Um em voo por loja: o retomar só sai depois de o pausar fechar.
  assert.equal((await m.buscar()).json.comandos[0].id, primeiro.id);
  await m.responder(primeiro.id, { claim_nonce: primeiro.claim_nonce, estado: 'succeeded' });
  const [segundo] = (await m.buscar()).json.comandos;
  assert.equal(segundo.tipo, 'retomar');
});

test('falha reportada pelo host aparece curta e redigida; retry é um pedido novo', async () => {
  const m = await montar();
  const primeiro = await m.pedirComando('loja-a', { tipo: 'pausar', chave: chave() });
  const [entrega] = (await m.buscar()).json.comandos;
  const token = 's'.repeat(43); // a forma de um AGENT_TOKEN (base64url, 43)
  const segredo = `Bearer ${token}`;
  await m.responder(entrega.id, {
    claim_nonce: entrega.claim_nonce, estado: 'failed', erro: `disco cheio ${segredo}`,
  });
  const visao = await m.verComandos('loja-a');
  const [falhado] = visao.json.comandos;
  assert.equal(falhado.id, primeiro.json.comando.id);
  assert.equal(falhado.estado, 'failed');
  assert.ok(falhado.erro.startsWith('disco cheio'));
  assert.ok(!visao.texto.includes(token), 'o erro chega redigido');

  const retry = await m.pedirComando('loja-a', { tipo: 'pausar', chave: chave() });
  assert.equal(retry.estado, 201);
  assert.notEqual(retry.json.comando.id, falhado.id);
  assert.equal((await m.buscar()).json.comandos[0].id, retry.json.comando.id);
});

test('um pedido que o host nunca recebe fica expired e visível — não pending para sempre', async () => {
  const m = await montar();
  await m.pedirComando('loja-a', { tipo: 'pausar', chave: chave() });
  const depois = await m.verComandos('loja-a', { agora: minutos(TTL_COMANDO_HORAS * 60 + 1) });
  assert.equal(depois.json.comandos[0].estado, 'expired');
  assert.ok(depois.json.comandos[0].erro);
  // E o host, quando voltar, não o aplica.
  assert.equal((await m.buscar(m.tokenA, minutos(TTL_COMANDO_HORAS * 60 + 2))).estado, 204);
});

test('a visão geral de uma loja não mostra comandos nem runtime de outra', async () => {
  const m = await montar();
  await m.pedirComando('loja-b', { tipo: 'pausar', chave: chave() }, { jwt: m.jwtRui });
  await m.reportar(true, { bearer: m.tokenB, loja: 'loja-b' });
  const a = await m.verComandos('loja-a');
  assert.equal(a.estado, 200);
  assert.deepEqual(a.json, { runtime: null, comandos: [] });
  const b = await m.verComandos('loja-b', { jwt: m.jwtRui });
  assert.equal(b.json.runtime.pausada, true);
  assert.equal(b.json.comandos.length, 1);
});
