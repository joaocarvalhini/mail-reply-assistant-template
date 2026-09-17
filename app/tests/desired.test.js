// Desired configuration em revisões (§3.10): monotónica por loja, sem stale
// writes e sem lost update silencioso.

import assert from 'node:assert/strict';
import test from 'node:test';

import { gravarRevisao, revisaoAtual } from '../src/desired.js';
import { d1Memoria } from './d1-memoria.js';
import { AGORA, criarLoja, criarUtilizador } from './helpers.js';

async function cenario() {
  const db = d1Memoria();
  await criarUtilizador(db, { id: 'user-ana', email: 'ana@loja.example' });
  await criarLoja(db, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  await criarLoja(db, { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' });
  return db;
}

const payload = (nome) => ({ campos: { 'neg.nome_comercial': { valor: nome, estado: 'confirmado' } } });

async function gravar(db, { storeId = 'loja-a', baseRevision, nome = 'Loja A' }) {
  return gravarRevisao(db, {
    storeId, baseRevision, payload: payload(nome), ator: 'user-ana', agora: AGORA,
  });
}

async function ponteiro(db, storeId) {
  const { desired_revision: revisao } = await db.prepare(
    'SELECT desired_revision FROM stores WHERE id = ?',
  ).bind(storeId).first();
  return revisao;
}

test('a primeira submissão do passo Loja dá a revisão 1', async () => {
  const db = await cenario();
  assert.equal(await revisaoAtual(db, 'loja-a'), null);
  assert.equal(await ponteiro(db, 'loja-a'), 0);

  const { revision } = await gravar(db, { baseRevision: 0 });
  assert.equal(revision, 1);

  const atual = await revisaoAtual(db, 'loja-a');
  assert.equal(atual.revision, 1);
  assert.equal(atual.criado_por, 'user-ana');
  assert.deepEqual(atual.payload, payload('Loja A'));
  assert.equal(await ponteiro(db, 'loja-a'), 1);
});

test('as revisões são monotónicas e o ponteiro da loja acompanha', async () => {
  const db = await cenario();
  assert.equal((await gravar(db, { baseRevision: 0 })).revision, 1);
  assert.equal((await gravar(db, { baseRevision: 1, nome: 'Outro' })).revision, 2);
  assert.equal((await gravar(db, { baseRevision: 2, nome: 'Terceiro' })).revision, 3);
  assert.equal(await ponteiro(db, 'loja-a'), 3);
  assert.equal((await revisaoAtual(db, 'loja-a')).payload.campos['neg.nome_comercial'].valor, 'Terceiro');
});

// §3.10: a submissão carrega a revisão que o utilizador estava a editar; se já
// não for a atual, é rejeitada com conflito. Dois separadores abertos não se
// sobrepõem em silêncio.
test('revisão base velha é conflito, e não sobrepõe o que lá está', async () => {
  const db = await cenario();
  await gravar(db, { baseRevision: 0 });
  await gravar(db, { baseRevision: 1, nome: 'Do separador A' });

  await assert.rejects(
    gravar(db, { baseRevision: 1, nome: 'Do separador B' }),
    (erro) => {
      assert.equal(erro.estado, 409);
      assert.match(erro.message, /revisão 2/);
      return true;
    },
  );
  assert.equal((await revisaoAtual(db, 'loja-a')).payload.campos['neg.nome_comercial'].valor,
    'Do separador A');
  assert.equal(await ponteiro(db, 'loja-a'), 2);
});

// A outra submissão entra na janela exata entre a leitura do browser e a
// gravação — determinístico de propósito: um Promise.all sobre o adaptador em
// memória mediria o node:sqlite, que não é reentrante, e não a guarda do
// HAVING.
test('submissão que perde a corrida pela mesma base é recusada', async () => {
  const db = await cenario();
  let interferiu = false;
  const dbEmCorrida = {
    ...db,
    async batch(statements) {
      if (!interferiu) {
        interferiu = true;
        assert.equal((await gravar(db, { baseRevision: 0, nome: 'Primeira' })).revision, 1);
      }
      return db.batch(statements);
    },
  };

  await assert.rejects(
    gravarRevisao(dbEmCorrida, {
      storeId: 'loja-a', baseRevision: 0, payload: payload('Segunda'),
      ator: 'user-ana', agora: AGORA,
    }),
    { estado: 409 },
  );
  assert.ok(interferiu);
  assert.equal(await ponteiro(db, 'loja-a'), 1);
  assert.equal((await revisaoAtual(db, 'loja-a')).payload.campos['neg.nome_comercial'].valor, 'Primeira');
  const { n } = await db.prepare(
    'SELECT COUNT(*) AS n FROM desired_config_revisions WHERE store_id = ?',
  ).bind('loja-a').first();
  assert.equal(n, 1);
});

test('repetir a mesma submissão não cria uma revisão nova', async () => {
  const db = await cenario();
  await gravar(db, { baseRevision: 0 });
  await assert.rejects(gravar(db, { baseRevision: 0 }), { estado: 409 });
  const { n } = await db.prepare(
    'SELECT COUNT(*) AS n FROM desired_config_revisions WHERE store_id = ?',
  ).bind('loja-a').first();
  assert.equal(n, 1);
});

test('uma base à frente da atual também é recusada', async () => {
  const db = await cenario();
  await assert.rejects(gravar(db, { baseRevision: 7 }), { estado: 409 });
  await assert.rejects(gravar(db, { baseRevision: -1 }), { estado: 400 });
  await assert.rejects(gravar(db, { baseRevision: 1.5 }), { estado: 400 });
  assert.equal(await revisaoAtual(db, 'loja-a'), null);
});

test('as revisões de uma loja não contam para outra', async () => {
  const db = await cenario();
  await gravar(db, { storeId: 'loja-a', baseRevision: 0 });
  await gravar(db, { storeId: 'loja-a', baseRevision: 1 });
  assert.equal((await gravar(db, { storeId: 'loja-b', baseRevision: 0 })).revision, 1);
  assert.equal(await ponteiro(db, 'loja-a'), 2);
  assert.equal(await ponteiro(db, 'loja-b'), 1);
});

// O ponteiro é recalculado das revisões dentro da mesma transação: nunca fica
// a apontar para uma revisão que não existe nem atrás da última que existe.
test('o ponteiro da loja é sempre a última revisão existente', async () => {
  const db = await cenario();
  for (let base = 0; base < 5; base++) await gravar(db, { baseRevision: base });
  const { results } = await db.prepare(
    `SELECT s.id, s.desired_revision, COALESCE(MAX(r.revision), 0) AS maxima
     FROM stores s LEFT JOIN desired_config_revisions r ON r.store_id = s.id
     GROUP BY s.id`,
  ).bind().all();
  for (const linha of results) assert.equal(linha.desired_revision, linha.maxima, linha.id);
});
