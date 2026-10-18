---
title: BR-02 — crédito de IA no runtime (1/2): módulo, cópia local da lease e protocolo no sincronizador
type: decision
status: accepted
tags:
  - runtime
  - credit
  - security
---

# BR-02: o crédito de IA no runtime Python (sem bloquear ainda a passagem)

**Data:** 2026-10-09
**Estado:** aceite
**Aprovado por:** owner do projeto MRA, através do gate humano do Dev Supervisor,
com a resposta «APROVO» ao gate da BR-02 (2026-10-09).
**Âmbito:** BR-02 — `nucleo/credito.py`, `nucleo/registo.py`, `sincronizar.py`.
**Referência:** `docs/architecture/BETA-ARCHITECTURE.md` §3.19;
`docs/decisoes/2026-10-08-br-01-credito-lease-utilizacao.md`.

## Decisões aprovadas

O gate da BR-02 apresentou estas quatro escolhas com a recomendação APROVAR, e o
owner respondeu «APROVO»:

1. **Ativação.** O crédito só está ativo com `CREDITO_IA=ativo` no `ENV_FILE` da loja
   e nunca numa loja com `SHOPIFY_CLIENT_SECRET`. A Tripat3s fica fora e igual a hoje;
   qualquer outro valor falha fechado.
2. **Identidade.** `consumo.reserva_id` = `lease_seq` (a reserva da arquitetura).
   Cada chamada ao modelo tem uma reserva individual local (`reserva_local`), para
   uma reserva não se poder liquidar nem libertar duas vezes.
3. **Reporte.** O custo reportado é a soma em micros inteiros, sempre por excesso, do
   `consumo` medido da lease, nunca acima do montante dela; se algum consumo não é
   tarifável reporta-se o montante total; o reporte espera até 15 min por reservas
   em voo e depois congela o valor; `404`/`409` marcam a lease «não reportável»,
   preservando o consumo medido, sem repetir em laço.
4. **Lease recebida.** Montante entre 1 e 2,00, moeda USD e validade no máximo 2 h;
   o resto é recusado.

## Limitações factuais

- Nada bloqueia ainda uma chamada de IA (BR-03). `CREDITO_IA` só deve ser ativado
  depois da BR-03.
- As primitivas fecham a reserva e gravam o consumo em commits separados; a BR-03
  tem de os juntar na passagem (a arquitetura prevê a mesma transação).
- Testado com um control plane falso; o smoke real é gate de rollout.
