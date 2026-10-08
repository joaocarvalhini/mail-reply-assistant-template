---
title: Dev Supervisor V2 — o Supervisor gere a branch, a worktree e o commit local da tarefa
type: decision
status: accepted
tags:
  - dev-supervisor
  - git
---

# Dev Supervisor V2: escritas Git do próprio Supervisor, só locais e só em `sup/*`

**Data:** 2026-10-05
**Estado:** aceite
**Aprovado por:** João Carvalho, responsável do projeto, em 2026-10-05, na
diretiva principal do Dev Supervisor (mensagem de 2026-10-05, partes H e P).
**Âmbito:** o gate humano de entrada da V2 ([roadmap do Supervisor](../dev-supervisor/ROADMAP.md),
fase V2, «Human gates»): autorizar as escritas Git do Supervisor, que mudam o
invariante «nada é commitado» da V0.

## Decisão

Na V2, o próprio Supervisor:

- cria, a partir de uma base explícita (por omissão a `main` local), a
  branch da tarefa (só `sup/*`) e a sua worktree;
- depois de READY, faz um commit único e local nessa branch, e só da árvore
  que o Codex reviu;
- guarda o estado de cada tarefa e retoma-a depois de um crash.

Fica fora:

- push, PR remoto, merge e deploy;
- branches protegidas e reescrita de histórico;
- apagar uma worktree com trabalho não integrado sem pedido humano.

A integração em `main` continua a ser a decisão final, fora do Supervisor.

## Excerto fiel

Parte H (V2 One-Command Task Lifecycle):

> O Supervisor passa a gerir:
>
> - task ID;
> - branch;
> - worktree;
> - locks;
> - context;
> - implementação;
> - testes;
> - review;
> - revisions;
> - commits locais;
> - recovery;
> - summary.
>
> […]
>
> Crash/restart deve ser recuperável.
>
> Stale locks devem ter recovery seguro.
>
> Não push/deploy.
>
> Validar com tarefas reais.

Parte P (Autonomia Git):

> Autorizado:
>
> - branches locais;
> - worktrees;
> - commits locais;
> - rebases locais;
> - merges locais quando gates passam;
> - limpeza de worktrees descartáveis comprovadas.
>
> Não autorizado:
>
> - push;
> - force push;
> - PR remoto;
> - deploy;
> - alteração de produção;
> - destruição de trabalho não relacionado.

## Rever quando

- o Supervisor precisar de uma escrita Git fora destas formas (push, PR, merge);
- uma tarefa precisar de uma base que não seja um commit local.
