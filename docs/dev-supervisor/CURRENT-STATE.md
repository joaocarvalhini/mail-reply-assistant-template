---
type: status
project: MRA Dev Supervisor
updated: 2026-10-05
---

# MRA Dev Supervisor — estado atual

Ponto de retoma entre sessões (diretiva principal de 2026-10-05, §24). Os
factos da validação estão no [registo da V0](V0-VALIDATION.md); as fases, no
[roadmap](ROADMAP.md); as garantias, no [modelo de ameaças](THREAT-MODEL.md).

## Estado: V0 fechada; a seguir o C1, a V0.5 e a V1

A V0 está em `main` (merge local, sem push). A missão continua pela ordem da
diretiva: integrar o C1, a V0.5 (ledger), a V1 (revisão automática) e o
dogfood real.

## Branches locais (nada foi enviado)

| Branch | O que é |
|---|---|
| `main` | com a V0 (merge de `feat/dev-supervisor` @ `2a7a2c5`) |
| `docs/c1-context-audit` | C1 promovido; a integrar já, com a linha do Jev no roadmap do Supervisor |
| `feat/dev-supervisor-v05` | V0.5 sobre a V0 final, adaptada (os campos que o ledger lê na gramática); 248 testes OK com `-X dev -W error`; falta a review e o merge |
| `feat/dev-supervisor-v1` | V1, ainda sobre a V0.5 anterior: rebase e adaptação depois do merge da V0.5 |

## Próxima ação

Integrar o C1 em `main`; depois a V0.5 (rebase sobre `main`, suite, ledger
real, review GPT-6 Sol, merge local).
