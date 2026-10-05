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

## Estado: V0, C1, V0.5, V1 e dogfood da V1 em `main`; a seguir a V2

A V0, o C1, a V0.5 (o ledger), a V1 (o ciclo de revisão) e as correções do
dogfood estão em `main`, por merges locais, sem push. O dogfood da V1 tem 10
tarefas reais integradas ([registo](DOGFOOD.md)). A V1 está estável, que é a
condição da diretiva (parte H) para a V2.

1. a V2 (uma tarefa, um comando): o Supervisor gere a branch, a worktree, o
   estado, a retoma e o commit local. A autorização do João é a parte H da
   diretiva, registada à entrada da fase;
2. as fases V3 a V6, com mais tarefas reais medidas no ledger.

## Branches locais (nada foi enviado)

| Branch | O que é |
|---|---|
| `main` | V0 + C1 + V0.5 + V1 + as correções do dogfood (`fix/dev-supervisor-dogfood-1` @ `f5796e5`), e as 10 tarefas do dogfood integradas |

## Dogfood

As tarefas reais ficam em `<git-common-dir>/dev-supervisor/tarefas/`, local,
fora das worktrees e do histórico. Já lá estão T01 a T07, revalidadas contra
`main` a 2026-10-05; o que cada uma deu está no [registo do
dogfood](DOGFOOD.md). Cada uma corre numa worktree `sup/dog-<id>` a partir de
`main`, vai para o ledger com `--classe` e `--id-tarefa`, e o seu desfecho
anota-se com `--anotar`.

## Próxima ação

Entrar na V2: registar a decisão das escritas Git e implementar o orquestrador
por cima da V1, numa branch `feat/dev-supervisor-v2`.
