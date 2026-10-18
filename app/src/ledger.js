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
//   - a exclusividade da lease (uma só viva) e o teto de leases por reportar
//     são guardas opcionais do MESMO HAVING da emissão (exclusiva, maxAbertas):
//     decididas na própria statement, sem janela ler-depois-escrever;
//   - uma lease que expirou sem reporte fecha-se por SETTLE do total + RELEASE
//     a 0 num db.batch() (fecharLeasePerdida), idempotente pelo mesmo índice
//     único do SETTLE;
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
//
// Duas guardas OPCIONAIS, desligadas por omissão (o SQL e os binds são então
// exatamente os de sempre), vivem no mesmo HAVING — logo na mesma statement:
//   - `exclusiva: true`: a loja não tem nenhuma RESERVE por liquidar e ainda
//     válida (expira_em > agora). É o que impede duas leases vivas sob pedidos
//     concorrentes: a segunda emissão insere zero linhas;
//   - `maxAbertas: n`: a loja tem menos de n RESERVE por liquidar (vivas ou
//     expiradas sem reporte), para um runtime que nunca reporta não reservar
//     todo o crédito.
// «Por liquidar» = RESERVE sem SETTLE do mesmo lease_seq.
const SEM_SETTLE = `NOT EXISTS (SELECT 1 FROM usage_ledger s
          WHERE s.store_id = r.store_id AND s.tipo = 'SETTLE' AND s.lease_seq = r.lease_seq)`;

export async function emitirLease(db, {
  storeId, montanteMicros, moedaComercial = MOEDA_COMERCIAL_BETA, expiraEm, ator, agora = new Date(),
  exclusiva = false, maxAbertas = null,
}) {
  validarMicros(montanteMicros);
  if (montanteMicros <= 0) throw new ErroHttp(400, 'Montante tem de ser positivo.');
  if (!moedaComercial) throw new ErroHttp(400, 'A lease exige a moeda comercial.');
  if (maxAbertas !== null && (!Number.isSafeInteger(maxAbertas) || maxAbertas < 1)) {
    throw new ErroHttp(400, 'maxAbertas inválido.');
  }
  if (Date.parse(expiraEm) <= agora.getTime()) {
    throw new ErroHttp(400, 'A lease tem de expirar no futuro.');
  }
  const expiraIso = new Date(expiraEm).toISOString();
  const agoraIso = agora.toISOString();
  let guardasSql = '';
  const guardasArgs = [];
  if (exclusiva) {
    guardasSql += `
        AND NOT EXISTS (SELECT 1 FROM usage_ledger r
          WHERE r.store_id = ? AND r.tipo = 'RESERVE' AND r.expira_em > ? AND ${SEM_SETTLE})`;
    guardasArgs.push(storeId, agoraIso);
  }
  if (maxAbertas !== null) {
    guardasSql += `
        AND (SELECT COUNT(*) FROM usage_ledger r
          WHERE r.store_id = ? AND r.tipo = 'RESERVE' AND ${SEM_SETTLE}) < ?`;
    guardasArgs.push(storeId, maxAbertas);
  }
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
              ELSE 0 END), 0) >= ?${guardasSql}
     RETURNING lease_seq`,
  ).bind(storeId, montanteMicros, moedaComercial, expiraIso, ator, agoraIso,
    storeId, moedaComercial, montanteMicros, ...guardasArgs).first();
  if (!inserida) {
    // Zero linhas: uma guarda reprovou (exclusividade, leases abertas, moeda ou
    // saldo). Uma leitura no caminho de erro distingue as mensagens (todas 409).
    if (exclusiva && await leaseEmVigor(db, { storeId, agora })) {
      throw new ErroHttp(409, 'Já existe uma lease em vigor.');
    }
    if (maxAbertas !== null && await leasesAbertas(db, storeId) >= maxAbertas) {
      throw new ErroHttp(409, 'Há leases por reportar.');
    }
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

// A lease em vigor da loja: a RESERVE ainda por liquidar (sem SETTLE) e não
// expirada. Se houver mais do que uma (só possível sem a opção `exclusiva`),
// a mais antiga. Devolve o contrato do runtime ou null.
export async function leaseEmVigor(db, { storeId, agora = new Date() }) {
  const linha = await db.prepare(
    `SELECT r.lease_seq, r.montante_micros, r.moeda_comercial, r.expira_em
     FROM usage_ledger r
     WHERE r.store_id = ? AND r.tipo = 'RESERVE' AND r.expira_em > ? AND ${SEM_SETTLE}
     ORDER BY r.lease_seq LIMIT 1`,
  ).bind(storeId, agora.toISOString()).first();
  if (!linha) return null;
  return {
    lease_seq: linha.lease_seq, montante_micros: linha.montante_micros,
    moeda_comercial: linha.moeda_comercial, expira_em: linha.expira_em,
  };
}

// Quantas RESERVE da loja estão por liquidar (vivas ou expiradas sem reporte).
async function leasesAbertas(db, storeId) {
  const linha = await db.prepare(
    `SELECT COUNT(*) AS n FROM usage_ledger r
     WHERE r.store_id = ? AND r.tipo = 'RESERVE' AND ${SEM_SETTLE}`,
  ).bind(storeId).first();
  return linha.n;
}

// Fecha uma lease PERDIDA: expirada há mais de uma graça (`corte` = agora −
// graça) e sem SETTLE. A regra é liquidá-la pelo TOTAL reservado — SETTLE de
// montante = custo comercial = montante da RESERVE, com o motivo
// MOTIVO_LEASE_PERDIDA, mais RELEASE a 0 —, porque o consumo real do runtime é
// desconhecido e nunca excede a lease: cobrar o teto nunca perde consumo.
// Tudo-ou-nada num db.batch() com as `extras` do chamador (o audit, atómico
// com o fecho). Idempotente: devolve
//   - 'fechada'      → este chamador escreveu o fecho;
//   - 'nao_perdida'  → sem RESERVE, já liquidada (por reporte ou por outro
//                      fecho), ou ainda dentro da graça: nada foi escrito.
// Corrida com outra liquidação: o índice único do SETTLE recusa o batch; relê
// e, se o SETTLE existe, devolve 'nao_perdida'.
export async function fecharLeasePerdida(db, {
  storeId, leaseSeq, corte, ator, agora = new Date(), extras = [],
}) {
  const reserva = await db.prepare(
    `SELECT montante_micros, moeda_comercial, expira_em FROM usage_ledger
     WHERE store_id = ? AND tipo = 'RESERVE' AND lease_seq = ?`,
  ).bind(storeId, leaseSeq).first();
  if (!reserva) return 'nao_perdida';
  if (await db.prepare(SELECT_SETTLE).bind(storeId, leaseSeq).first()) return 'nao_perdida';
  if (reserva.expira_em > corte.toISOString()) return 'nao_perdida';

  // `extras`: statements do chamador para o mesmo batch, ou uma função que as
  // devolve a partir da RESERVE lida ({ montanteMicros }).
  const adicionais = typeof extras === 'function'
    ? extras({ montanteMicros: reserva.montante_micros }) : extras;
  let resultados;
  try {
    resultados = await db.batch([
      statementLancamento(db, {
        storeId, tipo: 'SETTLE', montanteMicros: reserva.montante_micros,
        moedaComercial: reserva.moeda_comercial, leaseSeq,
        custoComercialMicros: reserva.montante_micros, tarifaId: TARIFA_BETA,
        motivo: MOTIVO_LEASE_PERDIDA, ator, agora,
      }),
      statementLancamento(db, {
        storeId, tipo: 'RELEASE', montanteMicros: 0,
        moedaComercial: reserva.moeda_comercial, leaseSeq, ator, agora,
      }),
      ...adicionais,
    ]);
  } catch (erro) {
    if (await db.prepare(SELECT_SETTLE).bind(storeId, leaseSeq).first()) return 'nao_perdida';
    throw erro;
  }
  // Como em liquidarLease: o par SETTLE + RELEASE grava duas linhas; outra
  // contagem é a guarda de moeda a reprovar sem erro.
  if (resultados[0].meta.changes + resultados[1].meta.changes !== 2) {
    throw new ErroHttp(409, 'Fecho não persistido: ledger com moedas comerciais misturadas.');
  }
  return 'fechada';
}

// Completa os RELEASE em falta: uma lease com SETTLE e sem RELEASE (um crash
// entre os dois, ou um deploy antigo a meio) deixaria o resto reservado para
// sempre se só um reenvio do reporte o recuperasse. O SETTLE já fixou o gasto,
// por isso o RELEASE é determinado -- o montante reservado menos o liquidado --
// e pode completar-se a qualquer momento, sem reporte. No máximo `limite` por
// chamada, por ordem de lease_seq. Idempotente: se outro pedido completou o
// RELEASE primeiro (o índice único recusa o segundo), não é erro. Devolve
// quantos completou.
export async function completarReleasesEmFalta(db, {
  storeId, ator, agora = new Date(), limite = 10,
}) {
  const { results } = await db.prepare(
    `SELECT r.lease_seq, r.montante_micros AS reservado, r.moeda_comercial,
            s.montante_micros AS liquidado
     FROM usage_ledger r
     JOIN usage_ledger s ON s.store_id = r.store_id AND s.tipo = 'SETTLE'
                        AND s.lease_seq = r.lease_seq
     WHERE r.store_id = ? AND r.tipo = 'RESERVE'
       AND NOT EXISTS (SELECT 1 FROM usage_ledger e
         WHERE e.store_id = r.store_id AND e.tipo = 'RELEASE' AND e.lease_seq = r.lease_seq)
     ORDER BY r.lease_seq LIMIT ?`,
  ).bind(storeId, limite).all();
  let completados = 0;
  for (const linha of results) {
    try {
      await lancar(db, {
        storeId, tipo: 'RELEASE', montanteMicros: linha.reservado - linha.liquidado,
        moedaComercial: linha.moeda_comercial, leaseSeq: linha.lease_seq, ator, agora,
      });
      completados += 1;
    } catch (erro) {
      const feito = await db.prepare(
        `SELECT 1 AS ok FROM usage_ledger
         WHERE store_id = ? AND tipo = 'RELEASE' AND lease_seq = ?`,
      ).bind(storeId, linha.lease_seq).first();
      if (!feito) throw erro;
    }
  }
  return completados;
}

// Fecha, por ordem de lease_seq e no máximo `limite` por chamada, as leases
// perdidas da loja (RESERVE sem SETTLE e expirada até ao `corte`).
// `extrasDe(leaseSeq, { montanteMicros })` dá as statements do chamador (audit)
// de cada fecho. Devolve quantas fechou.
export async function fecharLeasesPerdidas(db, {
  storeId, corte, ator, agora = new Date(), limite = 10, extrasDe = () => [],
}) {
  const { results } = await db.prepare(
    `SELECT r.lease_seq FROM usage_ledger r
     WHERE r.store_id = ? AND r.tipo = 'RESERVE' AND r.expira_em <= ? AND ${SEM_SETTLE}
     ORDER BY r.lease_seq LIMIT ?`,
  ).bind(storeId, corte.toISOString(), limite).all();
  let fechadas = 0;
  for (const { lease_seq: leaseSeq } of results) {
    const estado = await fecharLeasePerdida(db, {
      storeId, leaseSeq, corte, ator, agora, extras: (reserva) => extrasDe(leaseSeq, reserva),
    });
    if (estado === 'fechada') fechadas += 1;
  }
  return fechadas;
}

// O reporte de utilização do runtime, versão 1. É o contrato que
// sincronizar.py envia no POST de estado, agregado por lease. Custos em
// micros inteiros: o comercial na moeda comercial da loja, o do fornecedor
// na moeda que o provider cobra.
//
// O contrato é FECHADO: qualquer desvio é 400 — objeto simples, só as chaves de
// CHAVES_REPORTE_UTILIZACAO (`store_id` incluído: a loja nunca vem do reporte),
// lease_seq inteiro >= 1, custos inteiros >= 0, moeda_fornecedor de três
// maiúsculas e tarifa conhecida. Com a tarifa beta a moeda do fornecedor é a
// da tarifa (MOEDA_FORNECEDOR_BETA). A moeda COMERCIAL nunca vem do reporte:
// o SETTLE herda-a sempre da RESERVE.
export const CHAVES_REPORTE_UTILIZACAO = Object.freeze([
  'tipo', 'lease_seq', 'custo_fornecedor_micros', 'moeda_fornecedor',
  'custo_comercial_micros', 'tarifa_id',
]);

export function validarReporteUtilizacao(reporte) {
  if (reporte === null || typeof reporte !== 'object' || Array.isArray(reporte)
      || reporte.tipo !== 'utilizacao/1') {
    throw new ErroHttp(400, 'Reporte de utilização desconhecido.');
  }
  if (Object.keys(reporte).some((chave) => !CHAVES_REPORTE_UTILIZACAO.includes(chave))) {
    throw new ErroHttp(400, 'Reporte de utilização com campos desconhecidos.');
  }
  for (const campo of CHAVES_REPORTE_UTILIZACAO) {
    if (reporte[campo] == null) throw new ErroHttp(400, `Reporte sem ${campo}.`);
  }
  if (!Number.isSafeInteger(reporte.lease_seq) || reporte.lease_seq < 1) {
    throw new ErroHttp(400, 'lease_seq inválido (inteiro >= 1).');
  }
  validarMicros(reporte.custo_fornecedor_micros);
  validarMicros(reporte.custo_comercial_micros);
  if (reporte.custo_fornecedor_micros < 0 || reporte.custo_comercial_micros < 0) {
    throw new ErroHttp(400, 'Os custos do reporte não podem ser negativos.');
  }
  if (typeof reporte.moeda_fornecedor !== 'string' || !/^[A-Z]{3}$/.test(reporte.moeda_fornecedor)) {
    throw new ErroHttp(400, 'moeda_fornecedor inválida (três maiúsculas).');
  }
  if (reporte.tarifa_id !== TARIFA_BETA) throw new ErroHttp(400, 'Tarifa desconhecida.');
  if (reporte.moeda_fornecedor !== MOEDA_FORNECEDOR_BETA) {
    throw new ErroHttp(400, 'A moeda do fornecedor não é coerente com a tarifa.');
  }
  return reporte;
}

// Uma lease que expirou sem reporte e foi liquidada pelo control plane (ver
// fecharLeasePerdida): o `motivo` do SETTLE que a fecha.
export const MOTIVO_LEASE_PERDIDA = 'lease-expirada-sem-reporte';

const SELECT_SETTLE = `SELECT montante_micros, custo_fornecedor_micros, moeda_fornecedor,
         custo_comercial_micros, tarifa_id, motivo FROM usage_ledger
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
    // Completar o RELEASE em falta só vale para o MESMO reporte que gravou o
    // SETTLE: um reporte diferente (outro custo, outra tarifa) não é uma
    // repetição, e nunca se aceita em silêncio.
    if (settle.custo_comercial_micros !== reporte.custo_comercial_micros
        || settle.custo_fornecedor_micros !== reporte.custo_fornecedor_micros
        || settle.moeda_fornecedor !== reporte.moeda_fornecedor
        || settle.tarifa_id !== reporte.tarifa_id) {
      throw new ErroHttp(409, 'Reporte divergente de uma liquidação já registada.');
    }
    try {
      await lancar(db, {
        storeId, tipo: 'RELEASE', montanteMicros: reserva.montante_micros - settle.montante_micros,
        moedaComercial: reserva.moeda_comercial, leaseSeq, ator, agora,
      });
    } catch (erro) {
      // Um reenvio concorrente completou o RELEASE primeiro (o índice único
      // recusa o segundo): a lease está liquidada com o MESMO reporte, e não é
      // um erro. Qualquer outra falha sobe.
      const feito = await db.prepare(
        `SELECT 1 AS ok FROM usage_ledger
         WHERE store_id = ? AND tipo = 'RELEASE' AND lease_seq = ?`,
      ).bind(storeId, leaseSeq).first();
      if (!feito) throw erro;
      return { estado: 'ja_liquidada', settle };
    }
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
