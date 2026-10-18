// Usage ledger (§3.19): append-only, saldo reconstruído por soma, lease e
// liquidação. Sem Stripe, sem enforcement de runtime — isso é M3.
//
// Tudo em micros inteiros (1 micro = 10^-6 da unidade monetária): não há
// comparações aproximadas porque não há floats para aproximar.

import assert from 'node:assert/strict';
import test from 'node:test';

import {
  CHAVES_REPORTE_UTILIZACAO, MICROS_POR_UNIDADE, MOEDA_COMERCIAL_BETA, MOEDA_FORNECEDOR_BETA,
  MOTIVO_LEASE_PERDIDA, TARIFA_BETA,
  completarReleasesEmFalta, emitirLease, fecharLeasePerdida, fecharLeasesPerdidas, lancar,
  leaseEmVigor, liquidarLease,
  saldo, validarReporteUtilizacao,
} from '../src/ledger.js';
import { d1Memoria } from './d1-memoria.js';
import { AGORA, criarLoja } from './helpers.js';

const M = MICROS_POR_UNIDADE;
const FUTURO = new Date(AGORA.getTime() + 4 * 60 * 60 * 1000).toISOString(); // horas, não dias

function reporte(leaseSeq, comercial, { fornecedor = comercial, moedaFornecedor = MOEDA_FORNECEDOR_BETA } = {}) {
  return {
    tipo: 'utilizacao/1', lease_seq: leaseSeq,
    custo_fornecedor_micros: fornecedor, moeda_fornecedor: moedaFornecedor,
    custo_comercial_micros: comercial, tarifa_id: TARIFA_BETA,
  };
}

async function cenario() {
  const db = d1Memoria();
  await criarLoja(db, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  await criarLoja(db, { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' });
  return db;
}

async function creditar(db, storeId, micros, moeda = MOEDA_COMERCIAL_BETA) {
  await lancar(db, {
    storeId, tipo: 'CREDIT', montanteMicros: micros, moedaComercial: moeda, ator: 'operador', agora: AGORA,
  });
}

async function contagens(db, storeId) {
  const { results } = await db.prepare(
    'SELECT tipo, COUNT(*) AS n FROM usage_ledger WHERE store_id = ? GROUP BY tipo',
  ).bind(storeId).all();
  return Object.fromEntries(results.map((r) => [r.tipo, r.n]));
}

test('ciclo completo: CREDIT → RESERVE → SETTLE + RELEASE, saldo por soma', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  let s = await saldo(db, 'loja-a');
  assert.deepEqual(s, {
    atribuido_micros: 10 * M, utilizado_micros: 0, reservado_micros: 0,
    disponivel_micros: 10 * M, moeda_comercial: MOEDA_COMERCIAL_BETA,
  });

  const lease = await emitirLease(db, {
    storeId: 'loja-a', montanteMicros: 3 * M, expiraEm: FUTURO, ator: 'control-plane', agora: AGORA,
  });
  assert.equal(lease.lease_seq, 1);
  assert.equal(lease.montante_micros, 3 * M);
  assert.equal(lease.moeda_comercial, MOEDA_COMERCIAL_BETA);
  s = await saldo(db, 'loja-a');
  assert.equal(s.reservado_micros, 3 * M);
  assert.equal(s.disponivel_micros, 7 * M);

  const liquidacao = await liquidarLease(db, {
    storeId: 'loja-a', leaseSeq: 1, reporte: reporte(1, 1_200_000), ator: 'control-plane', agora: AGORA,
  });
  assert.equal(liquidacao.estado, 'liquidada');
  assert.equal(liquidacao.settle.montante_micros, 1_200_000);

  s = await saldo(db, 'loja-a');
  assert.equal(s.atribuido_micros, 10 * M);
  assert.equal(s.utilizado_micros, 1_200_000);
  assert.equal(s.reservado_micros, 0); // 3M − 1.2M (SETTLE) − 1.8M (RELEASE)
  assert.equal(s.disponivel_micros, 8_800_000);
});

test('a reconstrução é determinística e independente da ordem dos eventos', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  await emitirLease(db, { storeId: 'loja-a', montanteMicros: 3 * M, expiraEm: FUTURO, ator: 'cp', agora: AGORA });
  await liquidarLease(db, {
    storeId: 'loja-a', leaseSeq: 1, reporte: reporte(1, 1_200_000), ator: 'cp', agora: AGORA,
  });
  await lancar(db, {
    storeId: 'loja-a', tipo: 'ADJUSTMENT', montanteMicros: -500_000,
    motivo: 'correção manual', ator: 'op', agora: AGORA,
  });
  const esperado = await saldo(db, 'loja-a');

  // Reconstrução noutra base a partir do ledger gravado, por soma pura.
  const { results } = await db.prepare('SELECT * FROM usage_ledger WHERE store_id = ? ORDER BY seq')
    .bind('loja-a').all();
  let atribuido = 0; let utilizado = 0; let reservado = 0;
  for (const e of results) {
    if (e.tipo === 'CREDIT' || e.tipo === 'ADJUSTMENT') atribuido += e.montante_micros;
    if (e.tipo === 'SETTLE') { utilizado += e.custo_comercial_micros; reservado -= e.montante_micros; }
    if (e.tipo === 'RESERVE') reservado += e.montante_micros;
    if (e.tipo === 'RELEASE') reservado -= e.montante_micros;
  }
  assert.equal(atribuido, esperado.atribuido_micros);
  assert.equal(utilizado, esperado.utilizado_micros);
  assert.equal(reservado, esperado.reservado_micros);
  assert.equal(atribuido - utilizado - reservado, esperado.disponivel_micros);
});

test('seq é monotónica por loja e o ledger é append-only por desenho', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 5 * M);
  await creditar(db, 'loja-a', 5 * M);
  await creditar(db, 'loja-b', 1 * M);
  const { results } = await db.prepare('SELECT store_id, seq FROM usage_ledger ORDER BY store_id, seq')
    .bind().all();
  assert.deepEqual(results.map((r) => [r.store_id, r.seq]), [
    ['loja-a', 1], ['loja-a', 2], ['loja-b', 1],
  ]);
});

test('lease nunca excede o disponível', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 2 * M);
  await assert.rejects(
    emitirLease(db, { storeId: 'loja-a', montanteMicros: 3 * M, expiraEm: FUTURO, ator: 'cp', agora: AGORA }),
    { estado: 409 },
  );
  const s = await saldo(db, 'loja-a');
  assert.equal(s.reservado_micros, 0);
  assert.equal(s.disponivel_micros, 2 * M);
});

// H1 — a emissão é uma única statement: saldo, moeda e lease_seq decididos
// dentro do INSERT. Nem overspend nem lease_seq duplicado sob rajada.
test('emissões concorrentes nunca excedem o disponível nem repetem lease_seq', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 5 * M);
  const emissoes = await Promise.allSettled(
    Array.from({ length: 5 }, () => emitirLease(db, {
      storeId: 'loja-a', montanteMicros: 2 * M, expiraEm: FUTURO, ator: 'cp', agora: AGORA,
    })),
  );
  const emitidas = emissoes.filter((e) => e.status === 'fulfilled').map((e) => e.value);
  const recusadas = emissoes.filter((e) => e.status === 'rejected');
  assert.equal(emitidas.length, 2); // 2 × 2M cabem em 5M; a terceira já não
  assert.equal(recusadas.length, 3);
  for (const r of recusadas) assert.equal(r.reason.estado, 409);
  assert.deepEqual(emitidas.map((l) => l.lease_seq).sort(), [1, 2]);
  const s = await saldo(db, 'loja-a');
  assert.equal(s.reservado_micros, 4 * M);
  assert.equal(s.disponivel_micros, 1 * M);
});

test('rajada de leases que cabem: lease_seq é uma sequência sem buracos nem duplicados', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 100 * M);
  const leases = await Promise.all(
    Array.from({ length: 10 }, () => emitirLease(db, {
      storeId: 'loja-a', montanteMicros: 1 * M, expiraEm: FUTURO, ator: 'cp', agora: AGORA,
    })),
  );
  assert.deepEqual(leases.map((l) => l.lease_seq).sort((a, b) => a - b), [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
  const duplicadas = await db.prepare(
    `SELECT COUNT(*) AS n FROM (
       SELECT lease_seq FROM usage_ledger
       WHERE store_id = 'loja-a' AND tipo = 'RESERVE' GROUP BY lease_seq HAVING COUNT(*) > 1)`,
  ).bind().first();
  assert.equal(duplicadas.n, 0);
});

test('a lease exige validade futura e montante positivo', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 2 * M);
  await assert.rejects(
    emitirLease(db, { storeId: 'loja-a', montanteMicros: 1 * M, expiraEm: AGORA.toISOString(), ator: 'cp', agora: AGORA }),
    { estado: 400 },
  );
  await assert.rejects(
    emitirLease(db, { storeId: 'loja-a', montanteMicros: 0, expiraEm: FUTURO, ator: 'cp', agora: AGORA }),
    { estado: 400 },
  );
});

test('liquidação é idempotente: reporte reenviado não lança duas vezes', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  await emitirLease(db, { storeId: 'loja-a', montanteMicros: 3 * M, expiraEm: FUTURO, ator: 'cp', agora: AGORA });
  const r = reporte(1, 1_200_000);
  await liquidarLease(db, { storeId: 'loja-a', leaseSeq: 1, reporte: r, ator: 'cp', agora: AGORA });
  const segunda = await liquidarLease(db, { storeId: 'loja-a', leaseSeq: 1, reporte: r, ator: 'cp', agora: AGORA });
  assert.equal(segunda.estado, 'ja_liquidada');
  assert.equal(segunda.settle.montante_micros, 1_200_000);
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 1, RESERVE: 1, SETTLE: 1, RELEASE: 1 });
});

// H2 — crash ou deploy antigo que gravou o SETTLE mas perdeu o RELEASE: o
// retry tem de fechar a lease, não devolver `ja_liquidada` com o restante
// reservado para sempre.
test('retry parcial: SETTLE sem RELEASE é completado, não dado por liquidado', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  await emitirLease(db, { storeId: 'loja-a', montanteMicros: 3 * M, expiraEm: FUTURO, ator: 'cp', agora: AGORA });
  // Simula a tentativa que morreu a meio: SETTLE gravado, RELEASE perdido.
  await lancar(db, {
    storeId: 'loja-a', tipo: 'SETTLE', montanteMicros: 1_200_000, leaseSeq: 1,
    custoFornecedorMicros: 1_000_000, moedaFornecedor: MOEDA_FORNECEDOR_BETA,
    custoComercialMicros: 1_200_000, tarifaId: TARIFA_BETA, ator: 'cp', agora: AGORA,
  });

  const retomada = await liquidarLease(db, {
    storeId: 'loja-a', leaseSeq: 1, reporte: reporte(1, 1_200_000, { fornecedor: 1_000_000 }), ator: 'cp', agora: AGORA,
  });
  assert.equal(retomada.estado, 'liquidada');
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 1, RESERVE: 1, SETTLE: 1, RELEASE: 1 });
  const s = await saldo(db, 'loja-a');
  assert.equal(s.reservado_micros, 0); // nada fica reservado fantasma
  assert.equal(s.disponivel_micros, 8_800_000);

  // E depois de recuperada, um novo reenvio é o ja_liquidada do costume.
  const terceira = await liquidarLease(db, {
    storeId: 'loja-a', leaseSeq: 1, reporte: reporte(1, 1_200_000, { fornecedor: 1_000_000 }), ator: 'cp', agora: AGORA,
  });
  assert.equal(terceira.estado, 'ja_liquidada');
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 1, RESERVE: 1, SETTLE: 1, RELEASE: 1 });
});

test('retry parcial com um reporte DIVERGENTE do SETTLE gravado é 409 e não completa o RELEASE', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  await emitirLease(db, { storeId: 'loja-a', montanteMicros: 250_000, expiraEm: FUTURO, ator: 'cp', agora: AGORA });
  await lancar(db, {
    storeId: 'loja-a', tipo: 'SETTLE', montanteMicros: 100_000, leaseSeq: 1,
    custoFornecedorMicros: 100_000, moedaFornecedor: MOEDA_FORNECEDOR_BETA,
    custoComercialMicros: 100_000, tarifaId: TARIFA_BETA, ator: 'cp', agora: AGORA,
  });
  const antes = await contagens(db, 'loja-a');
  // Um custo acima da lease, um menor e outro custo do fornecedor: nenhum é a
  // repetição do reporte que gravou o SETTLE (a moeda e a tarifa fora da tarifa beta
  // já são recusadas pelo validador, antes de chegar aqui).
  const divergentes = [
    reporte(1, 250_001),
    reporte(1, 50_000),
    reporte(1, 100_000, { fornecedor: 90_000 }),
  ];
  for (const r of divergentes) {
    await assert.rejects(
      liquidarLease(db, { storeId: 'loja-a', leaseSeq: 1, reporte: r, ator: 'cp', agora: AGORA }),
      (erro) => erro.estado === 409,
    );
    assert.deepEqual(await contagens(db, 'loja-a'), antes, 'o ledger fica como estava');
  }
  // O reporte certo continua a completar o RELEASE.
  const certo = await liquidarLease(db, {
    storeId: 'loja-a', leaseSeq: 1, reporte: reporte(1, 100_000), ator: 'cp', agora: AGORA,
  });
  assert.equal(certo.estado, 'liquidada');
  assert.equal((await saldo(db, 'loja-a')).reservado_micros, 0);
});

test('completarReleasesEmFalta: um SETTLE sem RELEASE completa-se sem reenvio, uma só vez', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  await emitirLease(db, { storeId: 'loja-a', montanteMicros: 250_000, expiraEm: FUTURO, ator: 'cp', agora: AGORA });
  await lancar(db, {
    storeId: 'loja-a', tipo: 'SETTLE', montanteMicros: 100_000, leaseSeq: 1,
    custoFornecedorMicros: 100_000, moedaFornecedor: MOEDA_FORNECEDOR_BETA,
    custoComercialMicros: 100_000, tarifaId: TARIFA_BETA, ator: 'cp', agora: AGORA,
  });
  assert.equal((await saldo(db, 'loja-a')).reservado_micros, 150_000, 'o resto está reservado');

  assert.equal(await completarReleasesEmFalta(db, { storeId: 'loja-a', ator: 'sweep', agora: AGORA }), 1);
  const s = await saldo(db, 'loja-a');
  assert.equal(s.reservado_micros, 0);
  assert.equal(s.disponivel_micros, 9_900_000);
  // Repetido: nada a completar, nada duplicado.
  assert.equal(await completarReleasesEmFalta(db, { storeId: 'loja-a', ator: 'sweep', agora: AGORA }), 0);
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 1, RESERVE: 1, SETTLE: 1, RELEASE: 1 });
  // E outra loja nunca é tocada.
  assert.equal(await completarReleasesEmFalta(db, { storeId: 'loja-b', ator: 'sweep', agora: AGORA }), 0);
});

test('dois reenvios concorrentes da recuperação: o que perde relê e devolve ja_liquidada, não 500', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  await emitirLease(db, { storeId: 'loja-a', montanteMicros: 250_000, expiraEm: FUTURO, ator: 'cp', agora: AGORA });
  await lancar(db, {
    storeId: 'loja-a', tipo: 'SETTLE', montanteMicros: 100_000, leaseSeq: 1,
    custoFornecedorMicros: 100_000, moedaFornecedor: MOEDA_FORNECEDOR_BETA,
    custoComercialMicros: 100_000, tarifaId: TARIFA_BETA, ator: 'cp', agora: AGORA,
  });
  // O concorrente completa o RELEASE exatamente antes do nosso INSERT: o hook
  // grava-o por fora no instante em que o nosso INSERT do RELEASE vai correr.
  const prepare = db.prepare.bind(db);
  let disparado = false;
  db.prepare = (sql) => {
    const st = prepare(sql);
    if (!sql.includes('INSERT INTO usage_ledger')) return st;
    const bind = st.bind.bind(st);
    st.bind = (...a) => {
      const b = bind(...a);
      const run = b.run.bind(b);
      b.run = async (...x) => {
        if (!disparado && a.includes('RELEASE')) {
          disparado = true;
          db.sqlite.prepare(
            `INSERT INTO usage_ledger (store_id, seq, tipo, montante_micros, moeda_comercial, lease_seq, ator, em)
             VALUES ('loja-a', 9000, 'RELEASE', 150000, 'USD', 1, 'concorrente', ?)`,
          ).run(AGORA.toISOString());
        }
        return run(...x);
      };
      return b;
    };
    return st;
  };
  const r = await liquidarLease(db, {
    storeId: 'loja-a', leaseSeq: 1, reporte: reporte(1, 100_000), ator: 'cp', agora: AGORA,
  });
  assert.equal(r.estado, 'ja_liquidada');
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 1, RESERVE: 1, SETTLE: 1, RELEASE: 1 });
  assert.equal((await saldo(db, 'loja-a')).reservado_micros, 0);
});

// H2 — SETTLE + RELEASE são um batch tudo-ou-nada: se o par não puder ser
// gravado inteiro, o ledger fica exatamente como estava e o retry funciona.
test('liquidação que falha a meio não grava nada e o retry liquida', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  await emitirLease(db, { storeId: 'loja-a', montanteMicros: 3 * M, expiraEm: FUTURO, ator: 'cp', agora: AGORA });
  const dbFalhante = {
    ...db,
    async batch() { throw new Error('D1 indisponível a meio do batch'); },
  };
  await assert.rejects(
    liquidarLease(dbFalhante, {
      storeId: 'loja-a', leaseSeq: 1, reporte: reporte(1, 1_200_000), ator: 'cp', agora: AGORA,
    }),
  );
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 1, RESERVE: 1 });
  const s = await saldo(db, 'loja-a');
  assert.equal(s.reservado_micros, 3 * M);

  const retomada = await liquidarLease(db, {
    storeId: 'loja-a', leaseSeq: 1, reporte: reporte(1, 1_200_000), ator: 'cp', agora: AGORA,
  });
  assert.equal(retomada.estado, 'liquidada');
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 1, RESERVE: 1, SETTLE: 1, RELEASE: 1 });
});

test('o batch do adaptador é tudo-ou-nada: falha na segunda statement faz rollback da primeira', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  await assert.rejects(db.batch([
    db.prepare(
      `INSERT INTO usage_ledger (store_id, seq, tipo, montante_micros, moeda_comercial, ator, em)
       VALUES ('loja-a', 2, 'ADJUSTMENT', 1, 'USD', 'op', ?)`,
    ).bind(AGORA.toISOString()),
    db.prepare(
      `INSERT INTO usage_ledger (store_id, seq, tipo, montante_micros, moeda_comercial, ator, em)
       VALUES ('loja-a', 1, 'ADJUSTMENT', 1, 'USD', 'op', ?)`,
    ).bind(AGORA.toISOString()), // seq 1 já existe: viola a PRIMARY KEY
  ]));
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 1 });
});

test('SETTLE acima do reservado é recusado', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  await emitirLease(db, { storeId: 'loja-a', montanteMicros: 3 * M, expiraEm: FUTURO, ator: 'cp', agora: AGORA });
  await assert.rejects(
    liquidarLease(db, {
      storeId: 'loja-a', leaseSeq: 1, reporte: reporte(1, 5 * M), ator: 'cp', agora: AGORA,
    }),
    { estado: 409 },
  );
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 1, RESERVE: 1 });
});

test('ADJUSTMENT exige motivo', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  await assert.rejects(
    lancar(db, { storeId: 'loja-a', tipo: 'ADJUSTMENT', montanteMicros: -1 * M, ator: 'op', agora: AGORA }),
    { estado: 400 },
  );
  await lancar(db, {
    storeId: 'loja-a', tipo: 'ADJUSTMENT', montanteMicros: -1 * M,
    motivo: 'crédito lançado a mais', ator: 'op', agora: AGORA,
  });
  const s = await saldo(db, 'loja-a');
  assert.equal(s.atribuido_micros, 9 * M);
});

test('isolamento: os eventos da loja A não contam para a loja B', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  await emitirLease(db, { storeId: 'loja-a', montanteMicros: 4 * M, expiraEm: FUTURO, ator: 'cp', agora: AGORA });
  const b = await saldo(db, 'loja-b');
  assert.deepEqual(b, {
    atribuido_micros: 0, utilizado_micros: 0, reservado_micros: 0,
    disponivel_micros: 0, moeda_comercial: null,
  });
  // E a loja B não liquida leases da loja A.
  await assert.rejects(
    liquidarLease(db, {
      storeId: 'loja-b', leaseSeq: 1, reporte: reporte(1, 1 * M), ator: 'cp', agora: AGORA,
    }),
    { estado: 404 },
  );
});

test('o reporte tem contrato: tipo, lease, custos em micros e tarifa', async () => {
  assert.throws(() => validarReporteUtilizacao({ tipo: 'utilizacao/0' }), { estado: 400 });
  assert.throws(
    () => validarReporteUtilizacao({
      tipo: 'utilizacao/1', lease_seq: 1, custo_comercial_micros: 1 * M, tarifa_id: TARIFA_BETA,
    }),
    { estado: 400 }, // falta custo_fornecedor_micros e moeda_fornecedor
  );
  // Floats não passam: o contrato é micros inteiros.
  assert.throws(() => validarReporteUtilizacao(reporte(1, 1.2)), { estado: 400 });
  assert.throws(() => validarReporteUtilizacao(reporte(1, 1 * M, { fornecedor: 0.5 })), { estado: 400 });
  const ok = validarReporteUtilizacao(reporte(1, 1_200_000, { fornecedor: 1_000_000 }));
  assert.equal(ok.lease_seq, 1);
});

test('SETTLE grava custo comercial e custo do fornecedor separados, cada um na sua moeda', async () => {
  const db = await cenario();
  // Loja comercial em EUR, fornecedor a cobrar em USD — as moedas divergem.
  await creditar(db, 'loja-a', 10 * M, 'EUR');
  await emitirLease(db, {
    storeId: 'loja-a', montanteMicros: 3 * M, moedaComercial: 'EUR', expiraEm: FUTURO, ator: 'cp', agora: AGORA,
  });
  await liquidarLease(db, {
    storeId: 'loja-a', leaseSeq: 1, ator: 'cp', agora: AGORA,
    reporte: reporte(1, 1_200_000, { fornecedor: 1_000_000, moedaFornecedor: 'USD' }),
  });
  const settle = await db.prepare("SELECT * FROM usage_ledger WHERE tipo = 'SETTLE'").bind().first();
  assert.equal(settle.custo_fornecedor_micros, 1_000_000);
  assert.equal(settle.moeda_fornecedor, 'USD');
  assert.equal(settle.custo_comercial_micros, 1_200_000);
  assert.equal(settle.moeda_comercial, 'EUR');
  assert.equal(settle.tarifa_id, TARIFA_BETA);
});

test('o custo do fornecedor nunca entra no saldo — só o comercial', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  await emitirLease(db, { storeId: 'loja-a', montanteMicros: 3 * M, expiraEm: FUTURO, ator: 'cp', agora: AGORA });
  await liquidarLease(db, {
    storeId: 'loja-a', leaseSeq: 1, ator: 'cp', agora: AGORA,
    reporte: reporte(1, 1_200_000, { fornecedor: 700_000 }), // fornecedor ≠ comercial
  });
  const s = await saldo(db, 'loja-a');
  assert.equal(s.utilizado_micros, 1_200_000); // comercial, não os 700 mil do fornecedor
  assert.equal(s.disponivel_micros, 8_800_000);
});

// H3 — inteiros escalados: 0.30 − 0.10 é exatamente 0.20, e a lease de 0.20
// passa. Em REAL, 0.30 − 0.10 = 0.19999… e a lease válida era recusada.
test('aritmética exata: 0.30 − 0.10 deixa exatamente 0.20 disponíveis', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 300_000); // 0.30
  await emitirLease(db, { storeId: 'loja-a', montanteMicros: 300_000, expiraEm: FUTURO, ator: 'cp', agora: AGORA });
  await liquidarLease(db, {
    storeId: 'loja-a', leaseSeq: 1, reporte: reporte(1, 100_000), ator: 'cp', agora: AGORA,
  });
  const s = await saldo(db, 'loja-a');
  assert.equal(s.disponivel_micros, 200_000); // exato, sem epsilon
  const lease = await emitirLease(db, {
    storeId: 'loja-a', montanteMicros: 200_000, expiraEm: FUTURO, ator: 'cp', agora: AGORA,
  });
  assert.equal(lease.lease_seq, 2);
  assert.equal((await saldo(db, 'loja-a')).disponivel_micros, 0);
});

// H3 — uma loja tem uma só moeda comercial, e EUR + USD nunca são somados.
test('moeda comercial misturada é recusada no lançamento e na emissão', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M); // fixa USD
  await assert.rejects(creditar(db, 'loja-a', 5 * M, 'EUR'), { estado: 409 });
  await assert.rejects(
    emitirLease(db, {
      storeId: 'loja-a', montanteMicros: 1 * M, moedaComercial: 'EUR', expiraEm: FUTURO, ator: 'cp', agora: AGORA,
    }),
    { estado: 409 },
  );
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 1 });
});

test('saldo sobre moedas misturadas falha em vez de somar EUR + USD', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  // Escrita fora do lancar() (migração manual corrompida, por exemplo).
  await db.prepare(
    `INSERT INTO usage_ledger (store_id, seq, tipo, montante_micros, moeda_comercial, ator, em)
     VALUES ('loja-a', 2, 'CREDIT', 5000000, 'EUR', 'op', ?)`,
  ).bind(AGORA.toISOString()).run();
  await assert.rejects(saldo(db, 'loja-a'), { estado: 409 });
});

// H2 — o caminho real de constraint do SETTLE. A leitura inicial não vê
// liquidação nenhuma; entre essa leitura e o batch, outra liquidação válida
// ganha a corrida; o índice único parcial faz esta perder. Determinístico de
// propósito: a interferência entra na janela exata em vez de depender do
// escalonamento de um Promise.all sobre um adaptador que não é reentrante —
// isso mediria o node:sqlite, não o comportamento da D1.
test('corrida perdida no SETTLE: o índice único recusa, relê e reporta ja_liquidada', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  await emitirLease(db, { storeId: 'loja-a', montanteMicros: 3 * M, expiraEm: FUTURO, ator: 'cp', agora: AGORA });

  let interferiu = false;
  let erroDoBatch = null;
  const dbEmCorrida = {
    ...db,
    async batch(statements) {
      if (!interferiu) {
        interferiu = true;
        const vencedora = await liquidarLease(db, {
          storeId: 'loja-a', leaseSeq: 1, reporte: reporte(1, 900_000), ator: 'cp-rival', agora: AGORA,
        });
        assert.equal(vencedora.estado, 'liquidada');
      }
      try {
        return await db.batch(statements);
      } catch (erro) {
        erroDoBatch = erro; // guardado para provar que foi o índice único a recusar
        throw erro;
      }
    },
  };

  const perdedora = await liquidarLease(dbEmCorrida, {
    storeId: 'loja-a', leaseSeq: 1, reporte: reporte(1, 1_200_000), ator: 'cp', agora: AGORA,
  });
  assert.ok(interferiu);
  assert.match(String(erroDoBatch), /UNIQUE/); // perdeu por constraint, não por outra via
  assert.equal(perdedora.estado, 'ja_liquidada');
  assert.equal(perdedora.settle.custo_comercial_micros, 900_000); // o SETTLE que ganhou, não o desta
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 1, RESERVE: 1, SETTLE: 1, RELEASE: 1 });
  const s = await saldo(db, 'loja-a');
  assert.equal(s.utilizado_micros, 900_000);
  assert.equal(s.reservado_micros, 0);
  assert.equal(s.disponivel_micros, 9_100_000);
});

// As statements do par SETTLE + RELEASE são INSERT ... SELECT ... HAVING: a
// guarda de moeda reprova inserindo zero linhas, sem erro. O batch termina
// com sucesso e nada fica gravado — sem a contagem de changes, a liquidação
// dava-se por feita sobre um ledger intocado.
test('batch sem erro mas sem linhas gravadas não passa por liquidação', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M); // fixa USD
  await emitirLease(db, { storeId: 'loja-a', montanteMicros: 3 * M, expiraEm: FUTURO, ator: 'cp', agora: AGORA });
  // Escrita fora do lancar() (migração manual corrompida): o ledger da loja
  // passa a ter moedas misturadas e MIN(moeda_comercial) deixa de ser a moeda
  // da reserva, por isso o HAVING das duas statements reprova.
  await db.prepare(
    `INSERT INTO usage_ledger (store_id, seq, tipo, montante_micros, moeda_comercial, ator, em)
     VALUES ('loja-a', 3, 'CREDIT', 1000000, 'EUR', 'op', ?)`,
  ).bind(AGORA.toISOString()).run();

  await assert.rejects(
    liquidarLease(db, {
      storeId: 'loja-a', leaseSeq: 1, reporte: reporte(1, 1_200_000), ator: 'cp', agora: AGORA,
    }),
    { estado: 409 },
  );
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 2, RESERVE: 1 });
});

// ── BR-01: validador estrito, lease exclusiva, leases abertas, lease perdida ──

const HORA = 60 * 60 * 1000;
const depois = (ms) => new Date(AGORA.getTime() + ms);
const linhasDe = (db, sql, ...args) => db.sqlite.prepare(sql).all(...args).map((l) => ({ ...l }));

test('o reporte é estrito: chaves fechadas, tipos exatos e moeda coerente com a tarifa', () => {
  const ok = reporte(1, 100_000);
  assert.deepEqual(validarReporteUtilizacao(ok), ok);
  assert.deepEqual([...CHAVES_REPORTE_UTILIZACAO].sort(), Object.keys(ok).sort());
  const invalidos = [
    { ...ok, extra: 1 },
    { ...ok, store_id: 'loja-b' },
    { ...ok, lease_seq: 0 },
    { ...ok, lease_seq: -1 },
    { ...ok, lease_seq: 1.5 },
    { ...ok, lease_seq: '1' },
    { ...ok, custo_comercial_micros: -1 },
    { ...ok, custo_fornecedor_micros: -1 },
    { ...ok, custo_comercial_micros: '5' },
    { ...ok, moeda_fornecedor: 'usd' },
    { ...ok, moeda_fornecedor: 'US' },
    { ...ok, moeda_fornecedor: 'EUR' }, // incoerente com a tarifa beta
    { ...ok, tarifa_id: 'outra-tarifa' },
    [ok], null, 'texto', 7,
  ];
  for (const mau of invalidos) {
    assert.throws(() => validarReporteUtilizacao(mau), { estado: 400 }, JSON.stringify(mau));
  }
});

test('emitirLease exclusiva: com uma lease viva a segunda emissão não grava nada', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  const base = {
    storeId: 'loja-a', montanteMicros: 1 * M, expiraEm: FUTURO, ator: 'cp', agora: AGORA, exclusiva: true,
  };
  const primeira = await emitirLease(db, base);
  assert.equal(primeira.lease_seq, 1);
  await assert.rejects(emitirLease(db, base), (e) => e.estado === 409 && /em vigor/.test(e.message));
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 1, RESERVE: 1 });

  // Uma lease liquidada deixa de bloquear...
  await liquidarLease(db, {
    storeId: 'loja-a', leaseSeq: 1, reporte: reporte(1, 100_000), ator: 'cp', agora: AGORA,
  });
  const segunda = await emitirLease(db, base);
  assert.equal(segunda.lease_seq, 2);
  // ...e uma expirada sem reporte também (a lease 2 expira às +4 h).
  const terceira = await emitirLease(db, {
    ...base, agora: depois(5 * HORA), expiraEm: depois(6 * HORA),
  });
  assert.equal(terceira.lease_seq, 3);
});

test('emitirLease exclusiva é decidida na statement: o rival que entra antes do INSERT ganha', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  const base = {
    storeId: 'loja-a', montanteMicros: 1 * M, expiraEm: FUTURO, ator: 'cp', agora: AGORA, exclusiva: true,
  };
  let interferiu = false;
  const dbEmCorrida = {
    ...db,
    prepare(sql) {
      const statement = db.prepare(sql);
      if (!sql.includes("'RESERVE',")) return statement;
      return {
        bind: (...args) => {
          statement.bind(...args);
          return {
            async first() {
              if (!interferiu) {
                interferiu = true;
                await emitirLease(db, { ...base, ator: 'rival' });
              }
              return statement.first();
            },
          };
        },
      };
    },
  };
  await assert.rejects(emitirLease(dbEmCorrida, base), (e) => e.estado === 409);
  assert.ok(interferiu);
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 1, RESERVE: 1 });
});

test('emitirLease maxAbertas: não passa de n RESERVE por liquidar', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  const base = {
    storeId: 'loja-a', montanteMicros: 1 * M, expiraEm: FUTURO, ator: 'cp', agora: AGORA, maxAbertas: 2,
  };
  await emitirLease(db, base);
  await emitirLease(db, base);
  await assert.rejects(emitirLease(db, base), (e) => e.estado === 409 && /por reportar/.test(e.message));
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 1, RESERVE: 2 });
  await liquidarLease(db, {
    storeId: 'loja-a', leaseSeq: 1, reporte: reporte(1, 0), ator: 'cp', agora: AGORA,
  });
  assert.equal((await emitirLease(db, base)).lease_seq, 3);
  await assert.rejects(emitirLease(db, { ...base, maxAbertas: 0 }), { estado: 400 });
});

test('leaseEmVigor: RESERVE por liquidar e não expirada, só da loja pedida', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  assert.equal(await leaseEmVigor(db, { storeId: 'loja-a', agora: AGORA }), null);
  const lease = await emitirLease(db, {
    storeId: 'loja-a', montanteMicros: 3 * M, expiraEm: FUTURO, ator: 'cp', agora: AGORA,
  });
  assert.deepEqual(await leaseEmVigor(db, { storeId: 'loja-a', agora: AGORA }), lease);
  assert.equal(await leaseEmVigor(db, { storeId: 'loja-b', agora: AGORA }), null);
  assert.equal(await leaseEmVigor(db, { storeId: 'loja-a', agora: depois(5 * HORA) }), null); // expirou
  await liquidarLease(db, {
    storeId: 'loja-a', leaseSeq: 1, reporte: reporte(1, 1 * M), ator: 'cp', agora: AGORA,
  });
  assert.equal(await leaseEmVigor(db, { storeId: 'loja-a', agora: AGORA }), null); // liquidada
});

async function leaseExpirada(db, { montante = 3 * M } = {}) {
  await creditar(db, 'loja-a', 10 * M);
  return emitirLease(db, {
    storeId: 'loja-a', montanteMicros: montante, expiraEm: depois(1 * HORA), ator: 'cp', agora: AGORA,
  });
}

test('fecharLeasePerdida: só depois do corte, pelo total reservado, uma só vez', async () => {
  const db = await cenario();
  await leaseExpirada(db);
  const fechar = (corte, extras) => fecharLeasePerdida(db, {
    storeId: 'loja-a', leaseSeq: 1, corte, ator: 'sweep', agora: depois(30 * HORA), extras,
  });
  // Dentro da graça (a lease expira às +1 h, o corte é às +30 min): intocada.
  assert.equal(await fechar(depois(30 * 60 * 1000)), 'nao_perdida');
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 1, RESERVE: 1 });

  let recebido = null;
  const estado = await fechar(depois(2 * HORA), (reserva) => {
    recebido = reserva;
    return [db.prepare(
      'INSERT INTO audit_log (id, store_id, ator, acao, alvo, em) VALUES (?, ?, ?, ?, ?, ?)',
    ).bind('a-1', 'loja-a', 'sweep', 'teste.fecho', '1', AGORA.toISOString())];
  });
  assert.equal(estado, 'fechada');
  assert.deepEqual(recebido, { montanteMicros: 3 * M });
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 1, RESERVE: 1, SETTLE: 1, RELEASE: 1 });
  const [settle] = linhasDe(db, "SELECT * FROM usage_ledger WHERE tipo = 'SETTLE'");
  assert.equal(settle.montante_micros, 3 * M);
  assert.equal(settle.custo_comercial_micros, 3 * M);
  assert.equal(settle.custo_fornecedor_micros, null);
  assert.equal(settle.motivo, MOTIVO_LEASE_PERDIDA);
  assert.equal(settle.tarifa_id, TARIFA_BETA);
  assert.equal(settle.moeda_comercial, MOEDA_COMERCIAL_BETA);
  const [release] = linhasDe(db, "SELECT * FROM usage_ledger WHERE tipo = 'RELEASE'");
  assert.equal(release.montante_micros, 0);
  assert.equal(linhasDe(db, 'SELECT * FROM audit_log').length, 1); // o extra foi no mesmo batch
  const s = await saldo(db, 'loja-a');
  assert.equal(s.utilizado_micros, 3 * M);
  assert.equal(s.reservado_micros, 0);
  assert.equal(s.disponivel_micros, 7 * M);

  // Repetida: nada a fechar, nada escrito (nem o extra).
  assert.equal(await fechar(depois(2 * HORA), () => [db.prepare('SELECT 1').bind()]), 'nao_perdida');
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 1, RESERVE: 1, SETTLE: 1, RELEASE: 1 });
  assert.equal(
    await fecharLeasePerdida(db, {
      storeId: 'loja-a', leaseSeq: 99, corte: depois(2 * HORA), ator: 'sweep', agora: AGORA,
    }),
    'nao_perdida', // sem RESERVE
  );
});

test('fecharLeasePerdida perde a corrida para uma liquidação: relê, não escreve, não duplica', async () => {
  const db = await cenario();
  await leaseExpirada(db);
  let interferiu = false;
  let erroDoBatch = null;
  const dbEmCorrida = {
    ...db,
    async batch(statements) {
      if (!interferiu) {
        interferiu = true;
        await liquidarLease(db, {
          storeId: 'loja-a', leaseSeq: 1, reporte: reporte(1, 900_000), ator: 'rival', agora: AGORA,
        });
      }
      try {
        return await db.batch(statements);
      } catch (erro) {
        erroDoBatch = erro;
        throw erro;
      }
    },
  };
  const estado = await fecharLeasePerdida(dbEmCorrida, {
    storeId: 'loja-a', leaseSeq: 1, corte: depois(2 * HORA), ator: 'sweep', agora: depois(30 * HORA),
    extras: [db.prepare(
      'INSERT INTO audit_log (id, store_id, ator, acao, alvo, em) VALUES (?, ?, ?, ?, ?, ?)',
    ).bind('a-1', 'loja-a', 'sweep', 'teste.fecho', '1', AGORA.toISOString())],
  });
  assert.equal(estado, 'nao_perdida');
  assert.match(String(erroDoBatch), /UNIQUE/);
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 1, RESERVE: 1, SETTLE: 1, RELEASE: 1 });
  assert.equal(linhasDe(db, 'SELECT * FROM audit_log').length, 0); // o rollback levou o extra
  const [settle] = linhasDe(db, "SELECT * FROM usage_ledger WHERE tipo = 'SETTLE'");
  assert.equal(settle.custo_comercial_micros, 900_000);
  assert.equal(settle.motivo, null);
  assert.equal((await saldo(db, 'loja-a')).reservado_micros, 0);
});

test('fecharLeasePerdida sobre moedas misturadas não dá o fecho por feito', async () => {
  const db = await cenario();
  await leaseExpirada(db);
  await db.prepare(
    `INSERT INTO usage_ledger (store_id, seq, tipo, montante_micros, moeda_comercial, ator, em)
     VALUES ('loja-a', 3, 'CREDIT', 1000000, 'EUR', 'op', ?)`,
  ).bind(AGORA.toISOString()).run();
  await assert.rejects(
    fecharLeasePerdida(db, {
      storeId: 'loja-a', leaseSeq: 1, corte: depois(2 * HORA), ator: 'sweep', agora: depois(30 * HORA),
    }),
    { estado: 409 },
  );
  assert.deepEqual(await contagens(db, 'loja-a'), { CREDIT: 2, RESERVE: 1 });
});

test('fecharLeasesPerdidas: por ordem, com limite por chamada, só as expiradas até ao corte', async () => {
  const db = await cenario();
  await creditar(db, 'loja-a', 10 * M);
  for (const horas of [1, 1, 1, 100]) { // a quarta expira muito depois do corte
    await emitirLease(db, {
      storeId: 'loja-a', montanteMicros: 1 * M, expiraEm: depois(horas * HORA), ator: 'cp', agora: AGORA,
    });
  }
  const varrer = (limite) => fecharLeasesPerdidas(db, {
    storeId: 'loja-a', corte: depois(2 * HORA), ator: 'sweep', agora: depois(30 * HORA), limite,
  });
  assert.equal(await varrer(2), 2);
  assert.deepEqual(
    linhasDe(db, "SELECT lease_seq FROM usage_ledger WHERE tipo = 'SETTLE' ORDER BY lease_seq")
      .map((l) => l.lease_seq),
    [1, 2],
  );
  assert.equal(await varrer(2), 1);
  assert.equal(await varrer(2), 0);
  const s = await saldo(db, 'loja-a');
  assert.equal(s.utilizado_micros, 3 * M);
  assert.equal(s.reservado_micros, 1 * M); // só a quarta continua reservada
});
