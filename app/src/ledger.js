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
// Dinheiro é inteiro escalado, nunca REAL: 1 micro = 10^-6 da unidade
// monetária (10.00 EUR → 10_000_000 micros; 0.000123 USD → 123 micros).
// Ponto flutuante acumula erro e recusava operações válidas — aqui todas as
// quantias são inteiros e as comparações são exatas.
//
// CUSTO REAL DO FORNECEDOR ≠ CRÉDITO COMERCIAL: cada SETTLE grava
// custo_fornecedor_micros (na moeda do fornecedor), custo_comercial_micros
// (na moeda comercial da loja) e tarifa_id (beta: "beta-1-para-1"). O saldo
// opera SÓ sobre a moeda comercial da loja — custo do fornecedor nunca entra
// na soma, e uma loja tem uma só moeda comercial: lançar um evento noutra
// moeda é recusado. EUR + USD nunca são somados. Conversão/tarifa comercial
// é domínio futuro (M3+); na beta a relação é ~1:1 sem estar embutida na
// estrutura.
//
// A lease é o protocolo de enforcement: o control plane emite (RESERVE), o
// runtime gasta contra a cópia local e reporta, e o control plane liquida
// (SETTLE do real + RELEASE do resto). O enforcement no runtime (reserva
// local, custo_maximo, sem-orcamento) é M3 — não vive aqui.
//
// Concorrência (a D1 não tem transações interativas, mas tem statements
// atómicas e batch tudo-ou-nada):
//   - a emissão é UMA statement: saldo, moeda e lease_seq são decididos no
//     próprio INSERT ... SELECT ... HAVING — não há janela ler-depois-
//     escrever onde duas emissões passem com o mesmo saldo ou o mesmo seq;
//   - a liquidação grava SETTLE + RELEASE num db.batch() atómico; se uma
//     tentativa antiga gravou o SETTLE e perdeu o RELEASE, o retry completa
//     o RELEASE em falta em vez de deixar o remanescente reservado para
//     sempre;
//   - índices únicos parciais (uma RESERVE, um SETTLE e um RELEASE por
//     lease) são o backstop: quem perde uma corrida falha por constraint e
//     relê o estado final.

import { ErroHttp } from './http.js';

export const TIPOS = Object.freeze(['CREDIT', 'RESERVE', 'SETTLE', 'RELEASE', 'ADJUSTMENT']);
export const TARIFA_BETA = 'beta-1-para-1';
export const MICROS_POR_UNIDADE = 1_000_000;
// Beta: a unidade de nucleo/custo.py nos dois lados. São constantes da
// tarifa beta, não da estrutura — cada evento grava a sua moeda.
export const MOEDA_COMERCIAL_BETA = 'USD';
export const MOEDA_FORNECEDOR_BETA = 'USD';

function validarMicros(micros) {
  if (typeof micros !== 'number' || !Number.isSafeInteger(micros)) {
    throw new ErroHttp(400, 'Montante inválido (micros inteiros).');
  }
}

function validarEvento({
  tipo, montanteMicros, moedaComercial, leaseSeq,
  custoFornecedorMicros, moedaFornecedor, custoComercialMicros, tarifaId, motivo,
}) {
  if (!TIPOS.includes(tipo)) throw new ErroHttp(400, 'Tipo de lançamento desconhecido.');
  validarMicros(montanteMicros);
  if (!moedaComercial) throw new ErroHttp(400, 'O evento exige a moeda comercial.');
  if ((tipo === 'CREDIT' || tipo === 'RESERVE') && montanteMicros <= 0) {
    throw new ErroHttp(400, 'Montante tem de ser positivo.');
  }
  if (tipo === 'ADJUSTMENT' && (!motivo || !String(motivo).trim())) {
    throw new ErroHttp(400, 'Um ajuste exige motivo.');
  }
  if (tipo === 'SETTLE') {
    if (leaseSeq == null || custoComercialMicros == null || !tarifaId) {
      throw new ErroHttp(400, 'SETTLE exige lease, custo comercial e tarifa.');
    }
    validarMicros(custoComercialMicros);
    if (custoFornecedorMicros != null) {
      validarMicros(custoFornecedorMicros);
      if (!moedaFornecedor) throw new ErroHttp(400, 'Custo do fornecedor exige a moeda do fornecedor.');
    }
  }
  if ((tipo === 'SETTLE' || tipo === 'RELEASE') && montanteMicros < 0) {
    throw new ErroHttp(400, 'Montante tem de ser não negativo.');
  }
  if ((tipo === 'RESERVE' || tipo === 'RELEASE' || tipo === 'SETTLE') && leaseSeq == null) {
    throw new ErroHttp(400, 'O evento exige uma lease.');
  }
}

// O INSERT de qualquer evento. `seq` é monotónico por loja e calculado na
// própria statement — nunca há update nem delete nesta tabela. A moeda
// comercial da loja fixa-se no primeiro evento e a guarda vive no HAVING:
// um evento noutra moeda comercial insere zero linhas (o saldo nunca pode
// somar moedas diferentes).
function statementLancamento(db, {
  storeId, tipo, montanteMicros, moedaComercial = MOEDA_COMERCIAL_BETA,
  leaseSeq = null, expiraEm = null,
  custoFornecedorMicros = null, moedaFornecedor = null,
  custoComercialMicros = null, tarifaId = null,
  motivo = null, ator, agora = new Date(),
}) {
  validarEvento({
    tipo, montanteMicros, moedaComercial, leaseSeq,
    custoFornecedorMicros, moedaFornecedor, custoComercialMicros, tarifaId, motivo,
  });
  return db.prepare(
    `INSERT INTO usage_ledger
       (store_id, seq, tipo, montante_micros, moeda_comercial, lease_seq, expira_em,
        custo_fornecedor_micros, moeda_fornecedor, custo_comercial_micros,
        tarifa_id, motivo, ator, em)
     SELECT ?, COALESCE(MAX(seq), 0) + 1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
     FROM usage_ledger WHERE store_id = ?
     HAVING COUNT(*) = 0 OR MIN(moeda_comercial) = ?`,
  ).bind(storeId, tipo, montanteMicros, moedaComercial, leaseSeq, expiraEm,
    custoFornecedorMicros, moedaFornecedor, custoComercialMicros,
    tarifaId, motivo, ator, agora.toISOString(), storeId, moedaComercial);
}

// Lança um evento no ledger (valida, insere, verifica a guarda de moeda).
export async function lancar(db, evento) {
  const resultado = await statementLancamento(db, evento).run();
  if (resultado.meta.changes === 0) {
    throw new ErroHttp(409, 'A loja já opera noutra moeda comercial.');
  }
}

// O saldo da loja, reconstruído por soma sobre os eventos — sempre em
// micros inteiros da moeda comercial da loja. Determinístico: a mesma
// sequência de eventos dá sempre o mesmo saldo. Se a base tiver moedas
// comerciais misturadas (só possível por escrita fora do lancar()), falha
// em vez de somar EUR + USD em silêncio.
export async function saldo(db, storeId) {
  const linha = await db.prepare(
    `SELECT
       COUNT(DISTINCT moeda_comercial) AS moedas,
       MIN(moeda_comercial) AS moeda_comercial,
       COALESCE(SUM(CASE WHEN tipo = 'CREDIT' THEN montante_micros
                         WHEN tipo = 'ADJUSTMENT' THEN montante_micros ELSE 0 END), 0) AS atribuido,
       COALESCE(SUM(CASE WHEN tipo = 'SETTLE' THEN custo_comercial_micros ELSE 0 END), 0) AS utilizado,
       COALESCE(SUM(CASE WHEN tipo = 'RESERVE' THEN montante_micros
                         WHEN tipo = 'SETTLE' THEN -montante_micros
                         WHEN tipo = 'RELEASE' THEN -montante_micros ELSE 0 END), 0) AS reservado
     FROM usage_ledger WHERE store_id = ?`,
  ).bind(storeId).first();
  if (linha && linha.moedas > 1) {
    throw new ErroHttp(409, 'Ledger com moedas comerciais misturadas — saldo incalculável.');
  }
  const { atribuido, utilizado, reservado } = linha ?? { atribuido: 0, utilizado: 0, reservado: 0 };
  return {
    atribuido_micros: atribuido,
    utilizado_micros: utilizado,
    reservado_micros: reservado,
    disponivel_micros: atribuido - utilizado - reservado,
    moeda_comercial: linha?.moeda_comercial ?? null,
  };
}

// Emite uma lease (RESERVE): montante e validade. Nunca mais do que o
// disponível — e a decisão é a própria statement: o disponível (soma das
// contribuições), a moeda única e o lease_seq (MAX das RESERVE + 1) são
// calculados dentro do INSERT, por isso duas emissões concorrentes não
// passam as duas nem partilham lease_seq. Devolve o contrato que o runtime
// recebe pelo canal do agente:
// { lease_seq, montante_micros, moeda_comercial, expira_em }.
export async function emitirLease(db, {
  storeId, montanteMicros, moedaComercial = MOEDA_COMERCIAL_BETA, expiraEm, ator, agora = new Date(),
}) {
  validarMicros(montanteMicros);
  if (montanteMicros <= 0) throw new ErroHttp(400, 'Montante tem de ser positivo.');
  if (!moedaComercial) throw new ErroHttp(400, 'A lease exige a moeda comercial.');
  if (Date.parse(expiraEm) <= agora.getTime()) {
    throw new ErroHttp(400, 'A lease tem de expirar no futuro.');
  }
  const expiraIso = new Date(expiraEm).toISOString();
  const inserida = await db.prepare(
    `INSERT INTO usage_ledger
       (store_id, seq, tipo, montante_micros, moeda_comercial, lease_seq, expira_em, ator, em)
     SELECT
       ?,
       COALESCE(MAX(seq), 0) + 1,
       'RESERVE',
       ?,
       ?,
       COALESCE(MAX(CASE WHEN tipo = 'RESERVE' THEN lease_seq END), 0) + 1,
       ?,
       ?,
       ?
     FROM usage_ledger
     WHERE store_id = ?
     HAVING (COUNT(*) = 0 OR MIN(moeda_comercial) = ?)
        AND COALESCE(SUM(CASE
              WHEN tipo IN ('CREDIT', 'ADJUSTMENT') THEN montante_micros
              WHEN tipo = 'RESERVE' THEN -montante_micros
              WHEN tipo = 'SETTLE' THEN montante_micros - COALESCE(custo_comercial_micros, 0)
              WHEN tipo = 'RELEASE' THEN montante_micros
              ELSE 0 END), 0) >= ?
     RETURNING lease_seq`,
  ).bind(storeId, montanteMicros, moedaComercial, expiraIso, ator, agora.toISOString(),
    storeId, moedaComercial, montanteMicros).first();
  if (!inserida) {
    // Zero linhas: a guarda de moeda ou a de saldo reprovou. Uma leitura no
    // caminho de erro distingue as duas mensagens (ambas 409).
    const atual = await saldo(db, storeId);
    if (atual.moeda_comercial !== null && atual.moeda_comercial !== moedaComercial) {
      throw new ErroHttp(409, 'A loja já opera noutra moeda comercial.');
    }
    throw new ErroHttp(409, 'Crédito disponível insuficiente para a lease.');
  }
  return {
    lease_seq: inserida.lease_seq, montante_micros: montanteMicros,
    moeda_comercial: moedaComercial, expira_em: expiraIso,
  };
}

// O reporte de utilização do runtime, versão 1. É o contrato que
// sincronizar.py envia no POST de estado, agregado por lease. Custos em
// micros inteiros: o comercial na moeda comercial da loja, o do fornecedor
// na moeda que o provider cobra.
export function validarReporteUtilizacao(reporte) {
  if (!reporte || reporte.tipo !== 'utilizacao/1') {
    throw new ErroHttp(400, 'Reporte de utilização desconhecido.');
  }
  for (const campo of [
    'lease_seq', 'custo_fornecedor_micros', 'moeda_fornecedor', 'custo_comercial_micros', 'tarifa_id',
  ]) {
    if (reporte[campo] == null) throw new ErroHttp(400, `Reporte sem ${campo}.`);
  }
  validarMicros(reporte.custo_fornecedor_micros);
  validarMicros(reporte.custo_comercial_micros);
  return reporte;
}

const SELECT_SETTLE = `SELECT montante_micros, custo_fornecedor_micros, moeda_fornecedor,
         custo_comercial_micros, tarifa_id FROM usage_ledger
  WHERE store_id = ? AND tipo = 'SETTLE' AND lease_seq = ?`;

// Liquida uma lease contra o reporte real: SETTLE do que foi gasto + RELEASE
// do que sobrou, no mesmo db.batch() — ou grava os dois ou não grava nada.
// Idempotente e recuperável:
//   - lease com SETTLE + RELEASE  → `ja_liquidada`, sem lançar nada;
//   - lease com SETTLE sem RELEASE (crash ou deploy antigo a meio) → o retry
//     completa o RELEASE que falta, medido contra o SETTLE gravado — sem
//     isto o remanescente ficava reservado para sempre;
//   - corrida entre duas liquidações → o índice único de SETTLE faz a que
//     perde falhar; ela relê e reporta `ja_liquidada`.
export async function liquidarLease(db, { storeId, leaseSeq, reporte, ator, agora = new Date() }) {
  validarReporteUtilizacao(reporte);
  if (reporte.lease_seq !== leaseSeq) {
    throw new ErroHttp(400, 'O reporte não corresponde à lease.');
  }
  const reserva = await db.prepare(
    `SELECT montante_micros, moeda_comercial FROM usage_ledger
     WHERE store_id = ? AND tipo = 'RESERVE' AND lease_seq = ?`,
  ).bind(storeId, leaseSeq).first();
  if (!reserva) throw new ErroHttp(404, 'Lease desconhecida.');

  const settle = await db.prepare(SELECT_SETTLE).bind(storeId, leaseSeq).first();
  if (settle) {
    const release = await db.prepare(
      `SELECT montante_micros FROM usage_ledger
       WHERE store_id = ? AND tipo = 'RELEASE' AND lease_seq = ?`,
    ).bind(storeId, leaseSeq).first();
    if (release) return { estado: 'ja_liquidada', settle };
    await lancar(db, {
      storeId, tipo: 'RELEASE', montanteMicros: reserva.montante_micros - settle.montante_micros,
      moedaComercial: reserva.moeda_comercial, leaseSeq, ator, agora,
    });
    return { estado: 'liquidada', settle: { montante_micros: settle.montante_micros } };
  }

  const gasto = reporte.custo_comercial_micros;
  if (gasto < 0 || gasto > reserva.montante_micros) {
    throw new ErroHttp(409, 'O reporte excede a lease reservada.');
  }
  // RELEASE explícito mesmo a zero: a lease fica visivelmente fechada, sem
  // ambiguidade entre «devolveu 0» e «ainda não liquidou».
  let resultados;
  try {
    resultados = await db.batch([
      statementLancamento(db, {
        storeId, tipo: 'SETTLE', montanteMicros: gasto, moedaComercial: reserva.moeda_comercial,
        leaseSeq, custoFornecedorMicros: reporte.custo_fornecedor_micros,
        moedaFornecedor: reporte.moeda_fornecedor, custoComercialMicros: gasto,
        tarifaId: reporte.tarifa_id, ator, agora,
      }),
      statementLancamento(db, {
        storeId, tipo: 'RELEASE', montanteMicros: reserva.montante_micros - gasto,
        moedaComercial: reserva.moeda_comercial, leaseSeq, ator, agora,
      }),
    ]);
  } catch (erro) {
    const gravado = await db.prepare(SELECT_SETTLE).bind(storeId, leaseSeq).first();
    if (gravado) return { estado: 'ja_liquidada', settle: gravado };
    throw erro;
  }
  // Um INSERT ... SELECT ... HAVING não falha quando a guarda de moeda
  // reprova: insere zero linhas e devolve sucesso. Com o ledger da loja em
  // moedas comerciais misturadas — só possível por escrita fora do lancar() —
  // o batch passava sem gravar nada e a liquidação dava-se por feita sobre um
  // ledger intocado. As duas statements gravam uma linha cada: qualquer outra
  // contagem é o par SETTLE + RELEASE que não ficou persistido.
  const gravadas = resultados.reduce((total, r) => total + r.meta.changes, 0);
  if (gravadas !== 2) {
    throw new ErroHttp(409, 'Liquidação não persistida: ledger com moedas comerciais misturadas.');
  }
  return { estado: 'liquidada', settle: { montante_micros: gasto } };
}
