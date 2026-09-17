// Usage ledger (§3.19): append-only, saldo reconstruído por soma, lease e
// liquidação. Sem Stripe, sem enforcement de runtime — isso é M3.

import assert from 'node:assert/strict';
import test from 'node:test';

import {
  MOEDA, TARIFA_BETA, emitirLease, lancar, liquidarLease, saldo, validarReporteUtilizacao,
} from '../src/ledger.js';
import { d1Memoria } from './d1-memoria.js';
import { AGORA, criarLoja } from './helpers.js';

const quase = (a, b) => Math.abs(a - b) < 1e-9;
const FUTURO = new Date(AGORA.getTime() + 4 * 60 * 60 * 1000).toISOString(); // horas, não dias

async function cenario() {
  const db = d1Memoria();
  await criarLoja(db, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  await criarLoja(db, { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' });
  return db;
}

test('ciclo completo: CREDIT → RESERVE → SETTLE + RELEASE, saldo por soma', async () => {
  const db = await cenario();
  await lancar(db, { storeId: 'loja-a', tipo: 'CREDIT', montante: 10, ator: 'operador', agora: AGORA });
  let s = await saldo(db, 'loja-a');
  assert.ok(quase(s.atribuido, 10) && quase(s.disponivel, 10) && quase(s.reservado, 0));
  assert.equal(s.moeda, MOEDA);

  const lease = await emitirLease(db, {
    storeId: 'loja-a', montante: 3, expiraEm: FUTURO, ator: 'control-plane', agora: AGORA,
  });
  assert.equal(lease.lease_seq, 1);
  assert.equal(lease.moeda, MOEDA);
  s = await saldo(db, 'loja-a');
  assert.ok(quase(s.reservado, 3) && quase(s.disponivel, 7));

  const reporte = {
    tipo: 'utilizacao/1', lease_seq: 1,
    custo_fornecedor: 1.2, custo_comercial: 1.2, tarifa_id: TARIFA_BETA,
  };
  const liquidacao = await liquidarLease(db, {
    storeId: 'loja-a', leaseSeq: 1, reporte, ator: 'control-plane', agora: AGORA,
  });
  assert.equal(liquidacao.estado, 'liquidada');

  s = await saldo(db, 'loja-a');
  assert.ok(quase(s.atribuido, 10));
  assert.ok(quase(s.utilizado, 1.2));
  assert.ok(quase(s.reservado, 0));      // 3 − 1.2 (SETTLE) − 1.8 (RELEASE)
  assert.ok(quase(s.disponivel, 8.8));
});

test('a reconstrução é determinística e independente da ordem dos eventos', async () => {
  const db = await cenario();
  await lancar(db, { storeId: 'loja-a', tipo: 'CREDIT', montante: 10, ator: 'op', agora: AGORA });
  await emitirLease(db, { storeId: 'loja-a', montante: 3, expiraEm: FUTURO, ator: 'cp', agora: AGORA });
  await liquidarLease(db, {
    storeId: 'loja-a', leaseSeq: 1, ator: 'cp', agora: AGORA,
    reporte: { tipo: 'utilizacao/1', lease_seq: 1, custo_fornecedor: 1.2, custo_comercial: 1.2, tarifa_id: TARIFA_BETA },
  });
  await lancar(db, {
    storeId: 'loja-a', tipo: 'ADJUSTMENT', montante: -0.5, motivo: 'correção manual', ator: 'op', agora: AGORA,
  });
  const esperado = await saldo(db, 'loja-a');

  // Reconstrução noutra base a partir do ledger gravado, por soma pura.
  const { results } = await db.prepare('SELECT * FROM usage_ledger WHERE store_id = ? ORDER BY seq')
    .bind('loja-a').all();
  let atribuido = 0; let utilizado = 0; let reservado = 0;
  for (const e of results) {
    if (e.tipo === 'CREDIT' || e.tipo === 'ADJUSTMENT') atribuido += e.montante;
    if (e.tipo === 'SETTLE') { utilizado += e.custo_comercial; reservado -= e.montante; }
    if (e.tipo === 'RESERVE') reservado += e.montante;
    if (e.tipo === 'RELEASE') reservado -= e.montante;
  }
  assert.ok(quase(atribuido, esperado.atribuido));
  assert.ok(quase(utilizado, esperado.utilizado));
  assert.ok(quase(reservado, esperado.reservado));
  assert.ok(quase(atribuido - utilizado - reservado, esperado.disponivel));
});

test('seq é monotónica por loja e o ledger é append-only por desenho', async () => {
  const db = await cenario();
  await lancar(db, { storeId: 'loja-a', tipo: 'CREDIT', montante: 5, ator: 'op', agora: AGORA });
  await lancar(db, { storeId: 'loja-a', tipo: 'CREDIT', montante: 5, ator: 'op', agora: AGORA });
  await lancar(db, { storeId: 'loja-b', tipo: 'CREDIT', montante: 1, ator: 'op', agora: AGORA });
  const { results } = await db.prepare('SELECT store_id, seq FROM usage_ledger ORDER BY store_id, seq')
    .bind().all();
  assert.deepEqual(results.map((r) => [r.store_id, r.seq]), [
    ['loja-a', 1], ['loja-a', 2], ['loja-b', 1],
  ]);
});

test('lease nunca excede o disponível', async () => {
  const db = await cenario();
  await lancar(db, { storeId: 'loja-a', tipo: 'CREDIT', montante: 2, ator: 'op', agora: AGORA });
  await assert.rejects(
    emitirLease(db, { storeId: 'loja-a', montante: 3, expiraEm: FUTURO, ator: 'cp', agora: AGORA }),
    { estado: 409 },
  );
  const s = await saldo(db, 'loja-a');
  assert.ok(quase(s.reservado, 0) && quase(s.disponivel, 2));
});

test('liquidação é idempotente: reporte reenviado não lança duas vezes', async () => {
  const db = await cenario();
  await lancar(db, { storeId: 'loja-a', tipo: 'CREDIT', montante: 10, ator: 'op', agora: AGORA });
  await emitirLease(db, { storeId: 'loja-a', montante: 3, expiraEm: FUTURO, ator: 'cp', agora: AGORA });
  const reporte = {
    tipo: 'utilizacao/1', lease_seq: 1,
    custo_fornecedor: 1.2, custo_comercial: 1.2, tarifa_id: TARIFA_BETA,
  };
  await liquidarLease(db, { storeId: 'loja-a', leaseSeq: 1, reporte, ator: 'cp', agora: AGORA });
  const segunda = await liquidarLease(db, { storeId: 'loja-a', leaseSeq: 1, reporte, ator: 'cp', agora: AGORA });
  assert.equal(segunda.estado, 'ja_liquidada');
  const { results } = await db.prepare(
    "SELECT tipo, COUNT(*) AS n FROM usage_ledger WHERE store_id = 'loja-a' GROUP BY tipo",
  ).bind().all();
  const contagens = Object.fromEntries(results.map((r) => [r.tipo, r.n]));
  assert.deepEqual(contagens, { CREDIT: 1, RESERVE: 1, SETTLE: 1, RELEASE: 1 });
});

test('SETTLE acima do reservado é recusado', async () => {
  const db = await cenario();
  await lancar(db, { storeId: 'loja-a', tipo: 'CREDIT', montante: 10, ator: 'op', agora: AGORA });
  await emitirLease(db, { storeId: 'loja-a', montante: 3, expiraEm: FUTURO, ator: 'cp', agora: AGORA });
  await assert.rejects(
    liquidarLease(db, {
      storeId: 'loja-a', leaseSeq: 1, ator: 'cp', agora: AGORA,
      reporte: { tipo: 'utilizacao/1', lease_seq: 1, custo_fornecedor: 5, custo_comercial: 5, tarifa_id: TARIFA_BETA },
    }),
    { estado: 409 },
  );
});

test('ADJUSTMENT exige motivo', async () => {
  const db = await cenario();
  await lancar(db, { storeId: 'loja-a', tipo: 'CREDIT', montante: 10, ator: 'op', agora: AGORA });
  await assert.rejects(
    lancar(db, { storeId: 'loja-a', tipo: 'ADJUSTMENT', montante: -1, ator: 'op', agora: AGORA }),
    { estado: 400 },
  );
  await lancar(db, {
    storeId: 'loja-a', tipo: 'ADJUSTMENT', montante: -1, motivo: 'crédito lançado a mais', ator: 'op', agora: AGORA,
  });
  const s = await saldo(db, 'loja-a');
  assert.ok(quase(s.atribuido, 9));
});

test('isolamento: os eventos da loja A não contam para a loja B', async () => {
  const db = await cenario();
  await lancar(db, { storeId: 'loja-a', tipo: 'CREDIT', montante: 10, ator: 'op', agora: AGORA });
  await emitirLease(db, { storeId: 'loja-a', montante: 4, expiraEm: FUTURO, ator: 'cp', agora: AGORA });
  const b = await saldo(db, 'loja-b');
  assert.ok(quase(b.atribuido, 0) && quase(b.utilizado, 0) && quase(b.reservado, 0) && quase(b.disponivel, 0));
  // E a loja B não liquida leases da loja A.
  await assert.rejects(
    liquidarLease(db, {
      storeId: 'loja-b', leaseSeq: 1, ator: 'cp', agora: AGORA,
      reporte: { tipo: 'utilizacao/1', lease_seq: 1, custo_fornecedor: 1, custo_comercial: 1, tarifa_id: TARIFA_BETA },
    }),
    { estado: 404 },
  );
});

test('o reporte tem contrato: tipo, lease, custos e tarifa', async () => {
  assert.throws(() => validarReporteUtilizacao({ tipo: 'utilizacao/0' }), { estado: 400 });
  assert.throws(
    () => validarReporteUtilizacao({ tipo: 'utilizacao/1', lease_seq: 1, custo_comercial: 1, tarifa_id: TARIFA_BETA }),
    { estado: 400 },
  );
  const ok = validarReporteUtilizacao({
    tipo: 'utilizacao/1', lease_seq: 1, custo_fornecedor: 1, custo_comercial: 1, tarifa_id: TARIFA_BETA,
  });
  assert.equal(ok.lease_seq, 1);
});

test('SETTLE grava custo_fornecedor, custo_comercial e tarifa_id', async () => {
  const db = await cenario();
  await lancar(db, { storeId: 'loja-a', tipo: 'CREDIT', montante: 10, ator: 'op', agora: AGORA });
  await emitirLease(db, { storeId: 'loja-a', montante: 3, expiraEm: FUTURO, ator: 'cp', agora: AGORA });
  await liquidarLease(db, {
    storeId: 'loja-a', leaseSeq: 1, ator: 'cp', agora: AGORA,
    reporte: { tipo: 'utilizacao/1', lease_seq: 1, custo_fornecedor: 1.0, custo_comercial: 1.2, tarifa_id: TARIFA_BETA },
  });
  const settle = await db.prepare("SELECT * FROM usage_ledger WHERE tipo = 'SETTLE'").bind().first();
  assert.equal(settle.custo_fornecedor, 1.0);
  assert.equal(settle.custo_comercial, 1.2);
  assert.equal(settle.tarifa_id, TARIFA_BETA);
  assert.equal(settle.moeda, MOEDA);
});
