// Crédito de IA no plano de agente: `GET /v1/lease` e `POST /v1/utilizacao`
// (BETA-ARCHITECTURE.md §3.19; BR-01). É o lado do Worker, sobre as primitivas
// de ledger.js; o enforcement no runtime (reserva local, custo_maximo,
// sem-orcamento) é a tarefa seguinte e não vive aqui.
//
// A loja é SEMPRE a do AGENT_TOKEN (storeId); nunca vem do pedido.
//
// A POLÍTICA DA LEASE (constantes abaixo, todas inteiras):
//   montante = min(disponível, LEASE_TETO_MICROS,
//                  max(LEASE_MINIMO_MICROS, floor(disponível / LEASE_FRACAO_DIVISOR)))
//   — uma FRAÇÃO do disponível com teto absoluto e mínimo útil, para uma loja
//   não reservar todo o crédito de uma vez; abaixo do mínimo não há lease (204).
//   A validade é curta (LEASE_VALIDADE_MS): o crédito não usado volta cedo.
//
// UMA SÓ LEASE VIVA. A emissão é uma statement que só insere se a loja não tem
// nenhuma RESERVE por liquidar e não expirada (emitirLease, `exclusiva`): dois
// GET concorrentes nunca emitem duas leases; o que perde relê e devolve a
// lease vencedora. O GET repetido enquanto a lease vive devolve a MESMA lease e
// não a prolonga. LEASE_MAX_ABERTAS limita as RESERVE por liquidar (vivas ou
// expiradas sem reporte): um runtime que nunca reporta não esgota o crédito.
//
// A LEASE PERDIDA (decisão normativa proposta, por aprovar). Uma lease que
// expirou e não foi reportada fica reservada; para não o ficar para sempre,
// passada a graça GRACA_REPORTE_MS desde a expiração é liquidada pelo TOTAL
// reservado (SETTLE = custo comercial = montante da RESERVE, RELEASE a 0, motivo
// MOTIVO_LEASE_PERDIDA), num batch atómico com o audit `credito.lease_perdida`.
// O consumo real do runtime é desconhecido mas nunca excede a lease, por isso
// cobrar o total nunca perde consumo. Quem fecha é o GET (até
// LIMITE_FECHO_POR_PEDIDO por pedido) ou o POST da própria lease. Dentro da
// graça um reporte tardio liquida normalmente; depois dela é 409 («sem
// reabrir»), e fica um audit `credito.reporte_tardio`.
//
// Audit: só ação e alvo (= lease_seq), `depois` com micros e nada mais; ids
// determinísticos `<acao>:<loja>:<lease_seq>` com guarda NOT EXISTS, por isso o
// audit é escrito depois da escrita no ledger e completado nos caminhos
// idempotentes (nunca duplicado). Sem tokens, sem store_id na resposta e sem
// console.*.

import { registoStatement } from './audit.js';
import { ErroHttp } from './http.js';
import {
  MOTIVO_LEASE_PERDIDA, completarReleasesEmFalta, emitirLease, fecharLeasePerdida,
  fecharLeasesPerdidas,
  leaseEmVigor, liquidarLease, saldo, validarReporteUtilizacao,
} from './ledger.js';

// Validade de uma lease: 30 min. Curta para o crédito não usado voltar cedo;
// longa para cobrir folgadamente a cadência de sincronização do runtime (~2 min).
export const LEASE_VALIDADE_MS = 30 * 60 * 1000;
// A lease é 1/4 do disponível (antes do teto e do mínimo): uma loja não reserva
// o crédito todo de uma vez.
export const LEASE_FRACAO_DIVISOR = 4;
// Teto absoluto de uma lease: 2,00 na moeda comercial (em micros).
export const LEASE_TETO_MICROS = 2_000_000;
// Mínimo útil: 0,10. Abaixo deste disponível não se emite lease (204).
export const LEASE_MINIMO_MICROS = 100_000;
// No máximo estas RESERVE por liquidar por loja (vivas ou expiradas sem reporte).
export const LEASE_MAX_ABERTAS = 2;
// Quanto tempo depois de expirar uma lease sem reporte ainda aceita o reporte
// (24 h); passado este prazo é fechada pelo total reservado.
export const GRACA_REPORTE_MS = 24 * 60 * 60 * 1000;
// Leases perdidas fechadas por pedido GET (o trabalho de um pedido é limitado).
export const LIMITE_FECHO_POR_PEDIDO = 10;

const PREFIXO_ATOR = 'agente:';
const ATOR_SWEEP = 'sweep';

export const MENSAGEM_LEASE_PERDIDA =
  'A lease expirou sem reporte e foi liquidada pelo total reservado.';
export const MENSAGEM_REPORTE_DIVERGENTE = 'Reporte divergente de uma liquidação já registada.';

// O montante da próxima lease para um disponível (micros inteiros), ou null se
// não houver crédito para o mínimo útil. Função pura.
export function montanteDaLease(disponivel) {
  if (!Number.isSafeInteger(disponivel) || disponivel < LEASE_MINIMO_MICROS) return null;
  return Math.min(
    disponivel,
    LEASE_TETO_MICROS,
    Math.max(LEASE_MINIMO_MICROS, Math.floor(disponivel / LEASE_FRACAO_DIVISOR)),
  );
}

// ── audit idempotente ────────────────────────────────────────────────────

const FACTO_RESERVE = `EXISTS (SELECT 1 FROM usage_ledger
  WHERE store_id = ? AND tipo = 'RESERVE' AND lease_seq = ?)`;
const FACTO_SETTLE_NORMAL = `EXISTS (SELECT 1 FROM usage_ledger
  WHERE store_id = ? AND tipo = 'SETTLE' AND lease_seq = ? AND motivo IS NULL)`;
const FACTO_SETTLE_PERDIDA = `EXISTS (SELECT 1 FROM usage_ledger
  WHERE store_id = ? AND tipo = 'SETTLE' AND lease_seq = ? AND motivo = ?)`;

// A statement de audit de uma ação sobre uma lease: id determinístico, alvo =
// lease_seq e uma guarda que só grava se o registo ainda não existe E o facto
// do ledger que a justifica existe. Serve num batch (extras) ou a correr só.
function auditoria(db, { acao, storeId, leaseSeq, ator, depois, agora, facto, factoArgs }) {
  const id = `${acao}:${storeId}:${leaseSeq}`;
  return registoStatement(db, {
    id, storeId, ator, acao, alvo: String(leaseSeq), depois, agora,
    guarda: `NOT EXISTS (SELECT 1 FROM audit_log WHERE id = ?) AND ${facto}`,
    guardaArgs: [id, ...factoArgs],
  });
}

async function auditarUmaVez(db, campos) {
  await auditoria(db, campos).run();
}

const auditLeaseEmitida = ({ storeId, tokenId, lease, agora }) => ({
  acao: 'credito.lease_emitida', storeId, leaseSeq: lease.lease_seq,
  ator: `${PREFIXO_ATOR}${tokenId}`,
  depois: { montante_micros: lease.montante_micros, expira_em: lease.expira_em }, agora,
  facto: FACTO_RESERVE, factoArgs: [storeId, lease.lease_seq],
});

const auditLeaseLiquidada = ({ storeId, tokenId, leaseSeq, custoComercialMicros, agora }) => ({
  acao: 'credito.lease_liquidada', storeId, leaseSeq,
  ator: `${PREFIXO_ATOR}${tokenId}`,
  depois: { custo_comercial_micros: custoComercialMicros }, agora,
  facto: FACTO_SETTLE_NORMAL, factoArgs: [storeId, leaseSeq],
});

const auditLeasePerdida = ({ storeId, leaseSeq, montanteMicros, agora }) => ({
  acao: 'credito.lease_perdida', storeId, leaseSeq, ator: ATOR_SWEEP,
  depois: { montante_micros: montanteMicros }, agora,
  facto: FACTO_SETTLE_PERDIDA, factoArgs: [storeId, leaseSeq, MOTIVO_LEASE_PERDIDA],
});

const auditReporteTardio = ({ storeId, tokenId, leaseSeq, custoComercialMicros, agora }) => ({
  acao: 'credito.reporte_tardio', storeId, leaseSeq,
  ator: `${PREFIXO_ATOR}${tokenId}`,
  depois: { custo_comercial_micros: custoComercialMicros }, agora,
  facto: FACTO_SETTLE_PERDIDA, factoArgs: [storeId, leaseSeq, MOTIVO_LEASE_PERDIDA],
});

const corteDaGraca = (agora) => new Date(agora.getTime() - GRACA_REPORTE_MS);

// ── GET /v1/lease ────────────────────────────────────────────────────────

// Devolve a lease em vigor da loja `{ lease_seq, montante_micros,
// moeda_comercial, expira_em }`, emitindo uma nova se não houver e houver
// crédito; null (→ 204) se não há crédito utilizável ou há leases por reportar.
export async function entregarLease(db, { storeId, tokenId, agora }) {
  // 1. As leases perdidas fecham-se primeiro: libertam as «abertas» e devolvem
  // o que o runtime nunca reportou (pelo total) ao ledger, de forma explícita.
  await fecharLeasesPerdidas(db, {
    storeId, corte: corteDaGraca(agora), ator: ATOR_SWEEP, agora, limite: LIMITE_FECHO_POR_PEDIDO,
    extrasDe: (leaseSeq, { montanteMicros }) => [
      auditoria(db, auditLeasePerdida({ storeId, leaseSeq, montanteMicros, agora })),
    ],
  });

  // 1b. Um SETTLE sem RELEASE (crash entre os dois) completa-se aqui, sem
  // esperar por um reenvio do reporte que talvez nunca venha.
  await completarReleasesEmFalta(db, { storeId, ator: ATOR_SWEEP, agora, limite: LIMITE_FECHO_POR_PEDIDO });

  // 2. A lease em vigor devolve-se tal e qual (idempotente, não prolonga) e
  // completa o audit de emissão se uma tentativa anterior o perdeu.
  const devolver = async (lease) => {
    await auditarUmaVez(db, auditLeaseEmitida({ storeId, tokenId, lease, agora }));
    return lease;
  };
  const vigente = await leaseEmVigor(db, { storeId, agora });
  if (vigente) return devolver(vigente);

  // 3. Sem lease em vigor: emite-se se o crédito chega ao mínimo útil.
  const atual = await saldo(db, storeId);
  const montante = atual.moeda_comercial === null ? null : montanteDaLease(atual.disponivel_micros);
  if (montante === null) return null;

  let emitida;
  try {
    emitida = await emitirLease(db, {
      storeId, montanteMicros: montante, moedaComercial: atual.moeda_comercial,
      expiraEm: new Date(agora.getTime() + LEASE_VALIDADE_MS), exclusiva: true,
      maxAbertas: LEASE_MAX_ABERTAS, ator: `${PREFIXO_ATOR}${tokenId}`, agora,
    });
  } catch (falha) {
    // Uma guarda reprovou. Se uma emissão rival ganhou a corrida, a lease dela
    // é a nossa resposta; senão (leases por reportar, crédito que entretanto
    // desapareceu) não há lease a entregar.
    if (!(falha instanceof ErroHttp) || falha.estado !== 409) throw falha;
    const rival = await leaseEmVigor(db, { storeId, agora });
    return rival ? devolver(rival) : null;
  }
  return devolver(emitida);
}

// ── POST /v1/utilizacao ──────────────────────────────────────────────────

const mesmoReporte = (settle, reporte) => settle.custo_comercial_micros === reporte.custo_comercial_micros
  && settle.custo_fornecedor_micros === reporte.custo_fornecedor_micros
  && settle.moeda_fornecedor === reporte.moeda_fornecedor
  && settle.tarifa_id === reporte.tarifa_id;

// Liquida a lease indicada pelo reporte (SETTLE + RELEASE). Devolve
// `{ estado: 'liquidada' | 'ja_liquidada' }`; a lease seguinte NÃO vem aqui (o
// runtime pede-a por GET). Erros: 400 reporte inválido; 404 lease desconhecida
// ou de outra loja (indistinguíveis); 409 reporte acima da lease, divergente de
// uma liquidação registada, ou tardio de uma lease já fechada como perdida.
export async function registarUtilizacao(db, { storeId, tokenId, reporte, agora }) {
  validarReporteUtilizacao(reporte);
  const leaseSeq = reporte.lease_seq;

  // Uma lease perdida (passada a graça) fecha-se antes: o reporte tardio nunca
  // a reabre, e o resultado é o mesmo com ou sem GET prévio.
  await fecharLeasePerdida(db, {
    storeId, leaseSeq, corte: corteDaGraca(agora), ator: ATOR_SWEEP, agora,
    extras: ({ montanteMicros }) => [
      auditoria(db, auditLeasePerdida({ storeId, leaseSeq, montanteMicros, agora })),
    ],
  });

  const resultado = await liquidarLease(db, {
    storeId, leaseSeq, reporte, ator: `${PREFIXO_ATOR}${tokenId}`, agora,
  });

  if (resultado.estado === 'liquidada') {
    await auditarUmaVez(db, auditLeaseLiquidada({
      storeId, tokenId, leaseSeq, custoComercialMicros: resultado.settle.montante_micros, agora,
    }));
    return { estado: 'liquidada' };
  }

  const { settle } = resultado;
  if (settle.motivo === MOTIVO_LEASE_PERDIDA) {
    // O consumo real não se perde em silêncio: fica registado (uma vez).
    await auditarUmaVez(db, auditReporteTardio({
      storeId, tokenId, leaseSeq, custoComercialMicros: reporte.custo_comercial_micros, agora,
    }));
    throw new ErroHttp(409, MENSAGEM_LEASE_PERDIDA);
  }
  if (!mesmoReporte(settle, reporte)) throw new ErroHttp(409, MENSAGEM_REPORTE_DIVERGENTE);
  await auditarUmaVez(db, auditLeaseLiquidada({
    storeId, tokenId, leaseSeq, custoComercialMicros: settle.custo_comercial_micros, agora,
  }));
  return { estado: 'ja_liquidada' };
}
