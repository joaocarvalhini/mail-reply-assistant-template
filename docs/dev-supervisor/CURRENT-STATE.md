---
type: status
project: MRA Dev Supervisor
updated: 2026-10-05
---

# MRA Dev Supervisor — estado atual

Ponto de retoma entre sessões (diretiva principal de 2026-10-05, §24). As
fontes:

- os factos da validação: os registos da [V0](V0-VALIDATION.md), da
  [V0.5](V05-VALIDATION.md) e da [V1](V1-VALIDATION.md), e o
  [dogfood](DOGFOOD.md);
- as fases: o [roadmap](ROADMAP.md);
- as garantias: o [modelo de ameaças](THREAT-MODEL.md).

## Estado: V0, C1, V0.5 e V1 em `main`; a seguir o dogfood

A V0, o C1, a V0.5 (o ledger) e a V1 (o ciclo de revisão) estão em `main`,
por merges locais, sem push. A missão continua pela ordem da diretiva:

1. o dogfood real pela V1, medido no ledger;
2. a V2, quando os dados do dogfood mostrarem a V1 estável (diretiva, parte
   H);
3. as fases V3 a V6.

## Branches locais (nada foi enviado)

| Branch | O que é |
|---|---|
| `main` | V0 + C1 + V0.5 + V1 + as correções do dogfood (`fix/dev-supervisor-dogfood-1` @ `f5796e5`), e as tarefas do dogfood integradas (T01, T06) |

## Dogfood

As tarefas reais ficam em `<git-common-dir>/dev-supervisor/tarefas/`, local,
fora das worktrees e do histórico. Já lá estão T01 a T07, revalidadas contra
`main` a 2026-10-05; o que cada uma deu está no [registo do
dogfood](DOGFOOD.md). Cada uma corre numa worktree `sup/dog-<id>` a partir de
`main`, vai para o ledger com `--classe` e `--id-tarefa`, e o seu desfecho
anota-se com `--anotar`.

## Próxima ação

Repetir a T03 e a T07 com o Supervisor corrigido. Depois, a T02, a T04 e a
T05, e as tarefas novas T08 e T09 (os defeitos que a T03 encontrou no
`manutencao.py`).
