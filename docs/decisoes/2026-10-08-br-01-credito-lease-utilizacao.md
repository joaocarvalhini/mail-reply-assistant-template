---
title: BR-01 — crédito de IA no control plane: GET /v1/lease e POST /v1/utilizacao
type: decision
status: accepted
tags:
  - app
  - credit
  - ledger
  - security
---

# BR-01: lease e reporte de utilização no plano de agente

**Data:** 2026-10-08
**Estado:** aceite
**Aprovado por:** owner do projeto MRA, através do gate humano do Dev Supervisor,
com a resposta «APROVO» ao gate da BR-01 (2026-10-08).
**Âmbito:** BR-01 — o lado do Worker do enforcement de crédito de IA
(`app/src/utilizacao.js`, `app/src/ledger.js`, `app/src/agente-api.js`).
**Referência:** `docs/architecture/BETA-ARCHITECTURE.md` §3.19 («Economia da IA»);
`app/CONTRATO-API.md` §«Lease e reporte de utilização».

## Decisões aprovadas

O gate da BR-01 apresentou estas três escolhas com a recomendação APROVAR, e o
owner respondeu «APROVO»:

1. **Política da lease.** Montante = ¼ do disponível, com teto de 2,00 e mínimo de
   0,10 na moeda comercial (abaixo do mínimo não há lease: `204`); validade de 30
   min; no máximo 2 leases por reportar por loja e uma só viva; o `GET` repetido
   devolve a mesma lease sem a prolongar.
2. **Lease perdida.** Passadas 24 h desde a expiração sem reporte, a lease fecha-se
   cobrando o TOTAL reservado (SETTLE = montante da RESERVE, RELEASE a 0), num batch
   atómico com o audit `credito.lease_perdida`. Um reporte tardio dentro das 24 h
   liquida normalmente; depois é `409` e fica registado (`credito.reporte_tardio`).
   Alternativa não escolhida: devolver tudo sem cobrar.
3. **Contrato.** A resposta do `POST /v1/utilizacao` é só `{ estado }`
   (`liquidada` | `ja_liquidada`); a lease seguinte pede-se por `GET /v1/lease`. Isto
   altera o texto anterior do contrato («e uma lease nova se houver disponível»).

## Garantias implementadas

- A loja é sempre a do AGENT_TOKEN; query e corpo estranhos são `400`; uma lease de
  outra loja ou desconhecida é `404`, indistinguível.
- Uma só lease viva por loja, decidida na própria statement de emissão; reportes
  estritos (chaves fechadas, `store_id` incluído é `400`); o custo comercial nunca
  excede a lease.
- A liquidação é idempotente e recuperável: um SETTLE sem RELEASE completa-se pelo
  `GET` sem reenvio, e pelo reenvio do MESMO reporte; um reporte DIVERGENTE do SETTLE
  gravado é `409`; reenvios concorrentes dão `ja_liquidada`.

## Limitações factuais

- O audit `credito.lease_emitida` escreve-se depois da RESERVE; se falhar, só um
  `GET` seguinte, enquanto a lease vive, o completa. O RELEASE completado pelo `GET`
  sem reenvio não grava `credito.lease_liquidada`. O ledger fica certo em ambos.
- Sem rate limiting (M8). Testado em `node:sqlite`; o smoke em D1 real é gate de rollout.
- O enforcement no runtime Python (reserva local, `custo_maximo`, `sem-orcamento`,
  `reserva_id`) e o `CREDIT` por compra Shopify são tarefas seguintes.
