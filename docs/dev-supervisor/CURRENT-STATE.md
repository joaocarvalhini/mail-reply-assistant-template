---
type: status
project: MRA Dev Supervisor
updated: 2026-10-05
---

# MRA Dev Supervisor — estado atual

Ponto de retoma entre sessões (diretiva principal de 2026-10-05, §24). Os
factos da validação estão no [registo da V0](V0-VALIDATION.md); as fases, no
[roadmap](ROADMAP.md); as garantias, no [modelo de ameaças](THREAT-MODEL.md).

## Estado: HUMAN BLOCKER

A V0 está bloqueada pela regra da r7 (João, 2026-10-05): a review da ronda 2,
a última, trouxe findings das classes «saída fora da fronteira» e «protocolo»
com violações concretas de garantias da V0 (G1 e G10). As outras duas classes
(derivação em bruto e chaves privadas) ficaram fechadas. Os cinco findings e
a aplicação da regra estão em
[V0-VALIDATION.md](V0-VALIDATION.md#r7-a-regra-do-joão).

## Fase e gates

- **Fase:** V0, hardening. As duas rondas de correção depois da refatoração
  da fronteira estão gastas.
- **Passaram em `899ff17`:** suite da ferramenta (221 testes, `-X dev -W error`);
  smoke real 14/14; E2E real APPROVE (3m19s); os 46 streams reais gravados
  passam a gramática. **Falhou:** review r7, NOT READY (2 HIGH, 3 MEDIUM
  bloqueantes).

## Branches locais (nada foi enviado nem integrado)

| Branch | HEAD | O que é |
|---|---|---|
| `main` | `abeb157` | intacta |
| `feat/dev-supervisor` | este commit | a V0, com a ronda 2 (`a875d94`, `899ff17`) |
| `feat/dev-supervisor-v05` | `0a8c609` | V0.5 (ledger, repetição por falta de capacidade), rebaseada sobre `899ff17`; 232 testes OK |
| `feat/dev-supervisor-v1` | `69076fe` | V1 (ciclo de revisão), rebaseada sobre a V0.5; 244 testes OK |
| `docs/c1-context-audit` | `5e41627` | C1 promovido (Jev, estado do roadmap, §0 da beta, mapa); falta a linha do Jev no roadmap do Supervisor, que só existe em `main` depois do merge da V0 |

As worktrees `sup/e2e-*` (12) são evidência dos E2E; o script de fecho
preserva os runs e remove-as quando a V0 fechar.

## Próxima ação, conforme a decisão

- **Fechar a V0 com os cinco como dívida e corrigi-los na V0.5 (recomendada):**
  registar a aceitação no modelo de ameaças §6 e no registo da V0, fechar a V0
  (evidência, worktrees `sup/e2e-*`, merge local sem push), integrar o C1;
  depois corrigir os cinco por construção na V0.5, antes de qualquer dogfood,
  e rever a V0.5 (a review passa a cobrir só o diff novo).
- **Uma ronda 3 só para estes cinco:** corrigir, suite, smoke, E2E, review r8
  com o mesmo modelo de ameaças, e a regra que o João der para a r8.
