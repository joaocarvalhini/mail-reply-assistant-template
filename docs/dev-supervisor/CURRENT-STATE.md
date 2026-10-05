---
type: status
project: MRA Dev Supervisor
updated: 2026-10-05
---

# MRA Dev Supervisor — estado atual

Ponto de retoma entre sessões (diretiva principal de 2026-10-05, §24). As
fontes:

- os factos da validação: os registos da [V0](V0-VALIDATION.md) e da
  [V0.5](V05-VALIDATION.md);
- as fases: o [roadmap](ROADMAP.md);
- as garantias: o [modelo de ameaças](THREAT-MODEL.md).

## Estado: V0, C1 e V0.5 em `main`; a seguir a V1 e o dogfood

A V0, o C1 e a V0.5 (o ledger) estão em `main`, por merges locais, sem push.
A missão continua pela ordem da diretiva:

1. a V1 (o ciclo de revisão);
2. o dogfood real, medido no ledger;
3. as fases V2 a V6.

## Branches locais (nada foi enviado)

| Branch | O que é |
|---|---|
| `main` | V0 + C1 + V0.5 (merge de `feat/dev-supervisor-v05` @ `3170827`) |
| `feat/dev-supervisor-v1` | V1 rebaseada sobre a V0.5 e adaptada (`6cb2847`: os códigos dos motivos do ciclo, `como_dado`, a superfície da V1 no modelo de ameaças); 273 testes OK. Falta rebasear sobre `main`, a review GPT-6 Sol, o smoke (com a retoma) e o E2E reais, e o merge |

## Dogfood

As tarefas reais ficam em `<git-common-dir>/dev-supervisor/tarefas/`, local,
fora das worktrees e do histórico. Já lá estão T01 a T06, revalidadas contra
`main` a 2026-10-05. Cada run vai para o ledger com `--classe` e
`--id-tarefa`, e cada desfecho anota-se com `--anotar`.

## Próxima ação

A V1: rebase sobre `main`, suite, review GPT-6 Sol, smoke e E2E reais, merge
local. Depois, o dogfood T01–T06 pela V1.
