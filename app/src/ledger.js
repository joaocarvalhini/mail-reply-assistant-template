// Fundação do crédito de IA (BETA-ARCHITECTURE.md §3.19).
//
// O usage_ledger é append-only: nada de `saldo = 10`. O saldo reconstrói-se
// por soma sobre os eventos, nunca por um campo guardado:
//
//   atribuido  = Σ CREDIT + Σ ADJUSTMENT
//   utilizado  = Σ SETTLE(custo_comercial)
//   reservado  = Σ RESERVE − Σ SETTLE(montante) − Σ RELEASE
//   disponivel = atribuido − utilizado − reservado
//
// Unidade: a mesma de nucleo/custo.py (dólares), com a moeda explícita em
// cada linha. CUSTO REAL DO FORNECEDOR ≠ CRÉDITO COMERCIAL: cada SETTLE grava
// custo_fornecedor, custo_comercial e tarifa_id (beta: "beta-1-para-1").
//
// A lease é o protocolo de enforcement: o control plane emite (RESERVE), o
// runtime gasta contra a cópia local e reporta, e o control plane liquida
// (SETTLE do real + RELEASE do resto). O enforcement no runtime (reserva
// local, custo_maximo, sem-orcamento) é M3 — não vive aqui.
//
// Limitação conhecida de M0: a sequência ler-saldo → inserir RESERVE não é
// transacional (a D1 não tem transações interativas). Na beta, com um único
// operador a lançar crédito e uma sincronização por loja, a janela é
// aceitável; o endurecimento é trabalho de M8 (overspend tests).

import { ErroHttp } from './http.js';

export const TIPOS = Object.freeze(['CREDIT', 'RESERVE', 'SETTLE', 'RELEASE', 'ADJUSTMENT']);
export const TARIFA_BETA = 'beta-1-para-1';
export const MOEDA = 'USD'; // a unidade de nucleo/custo.py

function validarMontante(montante) {
  if (typeof montante !== 'number' || !Number.isFinite(montante)) {
    throw new ErroHttp(400, 'Montante inválido.');
  }
}

// Lança um evento no ledger. `seq` é monotónico por loja e calculado no
// próprio INSERT — nunca há update nem delete nesta tabela.
export async function lancar(db, {
  storeId, tipo, montante, leaseSeq = null, expiraEm = null,
  custoFornecedor = null, custoComercial = null, tarifaId = null,
  motivo = null, ator, agora = new Date(),
}) {
  if (!TIPOS.includes(tipo)) throw new ErroHttp(400, 'Tipo de lançamento desconhecido.');
  validarMontante(montante);
  if ((tipo === 'CREDIT' || tipo === 'RESERVE') && montante <= 0) {
    throw new ErroHttp(400, 'Montante tem de ser positivo.');
  }
  if (tipo === 'ADJUSTMENT' && (!motivo || !String(motivo).trim())) {
    throw new ErroHttp(400, 'Um ajuste exige motivo.');
  }
  if (tipo === 'SETTLE') {
    if (leaseSeq == null || custoComercial == null || !tarifaId) {
      throw new ErroHttp(400, 'SETTLE exige lease, custo comercial e tarifa.');
    }
    validarMontante(custoComercial);
    if (custoFornecedor != null) validarMontante(custoFornecedor);
  }
  if ((tipo === 'SETTLE' || tipo === 'RELEASE') && montante < 0) {
    throw new ErroHttp(400, 'Montante tem de ser não negativo.');
  }
  if ((tipo === 'RESERVE' || tipo === 'RELEASE' || tipo === 'SETTLE') && leaseSeq == null) {
    throw new ErroHttp(400, 'O evento exige uma lease.');
  }

  const iso = agora.toISOString();
  await db.prepare(
    `INSERT INTO usage_ledger
       (store_id, seq, tipo, montante, moeda, lease_seq, expira_em,
        custo_fornecedor, custo_comercial, tarifa_id, motivo, ator, em)
     SELECT ?, COALESCE(MAX(seq), 0) + 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
     FROM usage_ledger WHERE store_id = ?`,
  ).bind(storeId, tipo, montante, MOEDA, leaseSeq, expiraEm,
    custoFornecedor, custoComercial, tarifaId, motivo, ator, iso, storeId).run();
}

// O saldo da loja, reconstruído por soma sobre os eventos. Determinístico:
// a mesma sequência de eventos dá sempre o mesmo saldo.
export async function saldo(db, storeId) {
  const linha = await db.prepare(
    `SELECT
       COALESCE(SUM(CASE WHEN tipo = 'CREDIT' THEN montante
                         WHEN tipo = 'ADJUSTMENT' THEN montante ELSE 0 END), 0) AS atribuido,
       COALESCE(SUM(CASE WHEN tipo = 'SETTLE' THEN custo_comercial ELSE 0 END), 0) AS utilizado,
       COALESCE(SUM(CASE WHEN tipo = 'RESERVE' THEN montante
                         WHEN tipo = 'SETTLE' THEN -montante
                         WHEN tipo = 'RELEASE' THEN -montante ELSE 0 END), 0) AS reservado
     FROM usage_ledger WHERE store_id = ?`,
  ).bind(storeId).first();
  const { atribuido, utilizado, reservado } = linha ?? { atribuido: 0, utilizado: 0, reservado: 0 };
  return { atribuido, utilizado, reservado, disponivel: atribuido - utilizado - reservado, moeda: MOEDA };
}

// Emite uma lease (RESERVE): montante e validade. Nunca mais do que o
// disponível. Devolve o contrato que o runtime recebe pelo canal do agente:
// { lease_seq, montante, moeda, expira_em }.
export async function emitirLease(db, { storeId, montante, expiraEm, ator, agora = new Date() }) {
  validarMontante(montante);
  if (montante <= 0) throw new ErroHttp(400, 'Montante tem de ser positivo.');
  if (Date.parse(expiraEm) <= agora.getTime()) {
    throw new ErroHttp(400, 'A lease tem de expirar no futuro.');
  }
  const atual = await saldo(db, storeId);
  if (atual.disponivel < montante) {
    throw new ErroHttp(409, 'Crédito disponível insuficiente para a lease.');
  }
  const ultima = await db.prepare(
    `SELECT COALESCE(MAX(lease_seq), 0) AS ultima FROM usage_ledger
     WHERE store_id = ? AND tipo = 'RESERVE'`,
  ).bind(storeId).first();
  const leaseSeq = ultima.ultima + 1;
  await lancar(db, {
    storeId, tipo: 'RESERVE', montante, leaseSeq,
    expiraEm: new Date(expiraEm).toISOString(), ator, agora,
  });
  return { lease_seq: leaseSeq, montante, moeda: MOEDA, expira_em: new Date(expiraEm).toISOString() };
}

// O reporte de utilização do runtime, versão 1. É o contrato que
// sincronizar.py envia no POST de estado, agregado por lease.
export function validarReporteUtilizacao(reporte) {
  if (!reporte || reporte.tipo !== 'utilizacao/1') {
    throw new ErroHttp(400, 'Reporte de utilização desconhecido.');
  }
  for (const campo of ['lease_seq', 'custo_fornecedor', 'custo_comercial', 'tarifa_id']) {
    if (reporte[campo] == null) throw new ErroHttp(400, `Reporte sem ${campo}.`);
  }
  validarMontante(reporte.custo_fornecedor);
  validarMontante(reporte.custo_comercial);
  return reporte;
}

// Liquida uma lease contra o reporte real: SETTLE do que foi gasto + RELEASE
// do que sobrou. Idempotente — uma lease já liquidada devolve o estado
// anterior sem lançar nada (o reporte pode ser reenviado pelo agente).
export async function liquidarLease(db, { storeId, leaseSeq, reporte, ator, agora = new Date() }) {
  validarReporteUtilizacao(reporte);
  if (reporte.lease_seq !== leaseSeq) {
    throw new ErroHttp(400, 'O reporte não corresponde à lease.');
  }
  const reserva = await db.prepare(
    `SELECT montante FROM usage_ledger
     WHERE store_id = ? AND tipo = 'RESERVE' AND lease_seq = ?`,
  ).bind(storeId, leaseSeq).first();
  if (!reserva) throw new ErroHttp(404, 'Lease desconhecida.');

  const liquidacao = await db.prepare(
    `SELECT montante, custo_fornecedor, custo_comercial, tarifa_id FROM usage_ledger
     WHERE store_id = ? AND tipo = 'SETTLE' AND lease_seq = ?`,
  ).bind(storeId, leaseSeq).first();
  if (liquidacao) return { estado: 'ja_liquidada', settle: liquidacao };

  const gasto = reporte.custo_comercial;
  if (gasto < 0 || gasto > reserva.montante) {
    throw new ErroHttp(409, 'O reporte excede a lease reservada.');
  }
  await lancar(db, {
    storeId, tipo: 'SETTLE', montante: gasto, leaseSeq,
    custoFornecedor: reporte.custo_fornecedor, custoComercial: gasto,
    tarifaId: reporte.tarifa_id, ator, agora,
  });
  // RELEASE explícito mesmo a zero: a lease fica visivelmente fechada, sem
  // ambiguidade entre «devolveu 0» e «ainda não liquidou».
  await lancar(db, {
    storeId, tipo: 'RELEASE', montante: reserva.montante - gasto, leaseSeq, ator, agora,
  });
  return { estado: 'liquidada', settle: { montante: gasto } };
}
