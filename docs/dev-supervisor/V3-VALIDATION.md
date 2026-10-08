---
type: validation
project: MRA Dev Supervisor
scope: V3 (PR Ready)
status: VALIDADO
updated: 2026-10-06
---

# MRA Dev Supervisor — validação da V3

A V3 prepara o PR de cada tarefa a partir do que o Supervisor registou
([roadmap](ROADMAP.md), fase V3), sobre a V2.5 ([registo](V25-VALIDATION.md)).
Nesta missão um PR remoto não está autorizado: o Supervisor escreve o
`PR.md` e o comando `gh`, e nunca o corre. Este registo junta os factos
verificados antes do merge local em `main`.

## O que entrou

- **A evidência fica com a tarefa.** Em READY, o `run.json`, o relatório e o
  diffstat do run aprovado copiam-se para `tarefas/<id>/runs/<run>/`, onde
  sobrevivem à limpeza da worktree (o que o `Registo` já escreveu redigido).
- **O `PR.md`.** Em READY e a pedido (`--pr <id>`, `-Pr`), de uma tarefa READY
  ou INTEGRATED: o título (a primeira linha da tarefa, sem crases nem aspas,
  cortado numa palavra), o que se pediu, o que muda (ficheiros e diffstat),
  os testes corridos pelo Supervisor e o que o reviewer disse deles, as
  decisões nos gates (o journal da tarefa e as imposições do run), a review
  com os findings de cada ronda e as respostas do implementador, os riscos
  residuais (alertas, findings contestados) e a checklist da integração. No
  fim, o comando `gh pr create … --body-file` para o humano. Tudo pela
  fronteira (`RegistoDeTarefas.pr`), e tudo afirma só o que o journal e o
  run registam.
- **O PR de um lote** (`lotes/<id>/PR.md`): a lista das tarefas, integradas
  ou fora, com os seus PR.

## Reviews

| Ronda | Modelo / esforço | Veredito | Findings |
|---|---|---|---|
| r1 | GPT-6 Sol / medium (sessão `01a111c6-791c-7c91-be6f-0a911d11a3b6`) | NOT READY | 3 HIGH (o diffstat copiado era o da ronda 1; um finding contestado dizia «o reviewer aceitou a ronda seguinte» sem o verificar; o PR do lote atribuía revisão e revalidação às tarefas fora), 1 MEDIUM (`$(…)` no título dentro do `gh` sugerido) → `ca3bdb1` |
| r2 | GPT-6 Sol / medium (sessão `01a111d8-9774-7743-a5b6-82f7ecc73616`) | NOT READY | 1 HIGH (o PR do lote afirmava um `PR.md` para cada tarefa, mesmo sem existir, e o do original quando entrou a repetição `<id>-s`), 1 LOW (plicas no caminho) → `120addb` |
| r3 | GPT-6 Sol / medium (sessão `01a111dd-5d06-7971-8c91-54ea0f262673`) | NOT READY | 1 HIGH (a repetição decidia-se por `fallbacks`, registada depois de a `<id>-s` nascer: uma morte entre as duas apontava o PR errado) → `fd1b9cb` |
| r4 | GPT-6 Sol / medium (sessão `01a111e9-5055-7d52-86c7-7c5f7646c97e`) | READY TO MERGE | 1 LOW (o que o reviewer disse dos testes não ia ao `run.json`) → `ecdb590`, `83ebb29` |

O routing foi `medium`: a V3 não escreve no Git nem corre agentes; o único
sink novo é o `PR.md`, pela fronteira. As quatro rondas apertaram o mesmo
guardrail, «o PR afirma só o que está registado»: o diffstat é o da última
ronda (`diffstat_final`), um finding contestado leva a decisão da ronda
seguinte e a final, e o PR do lote só aponta um `PR.md` que exista, o da
repetição quando foi ela que entrou (pelas marcas da própria `<id>-s`). O
título e o caminho no `gh` sugerido vão entre plicas, sem nada que uma shell
expanda.

## Os PR gerados

Os cinco PR das tarefas dos lotes da V2.5 (T13, T14-2, T15-2, T17 e T18),
gerados a pedido a partir da evidência arquivada em
`<git-common-dir>/dev-supervisor/v25-validacao/runs/` (as worktrees já
tinham saído), regenerados depois da r1 (a T13 mostra o diffstat da ronda 3,
a T14-2 o da ronda 2), com as oito secções; os três PR dos lotes READY
(`lotes/{lote-01,lote-02,lote-03}/PR.md`) foram regenerados com o texto
final (o `v25-e2e` não chegou a READY e não tem PR). A edição
humana que faltaria é cosmética (o título cortado em 72 caracteres; a
mensagem final do implementador não entra, só a review); a saída da fase
(≥ 5 PR, ≥ 80% só com edição cosmética) conta-se à medida que os PR forem
abertos pelo João.

## Fecho

- **HEAD validado:** `83ebb29`.
- **Testes:** 467 testes da ferramenta OK com `-X dev -W error`;
  `git diff --check` limpo.
- **Smoke real:** não se repetiu: a V3 não muda o run nem os agentes (o
  último smoke é o da V2.5, 15/15 em `eb13ea1` e `5e9a356`).
- **Evidência:** os cinco `PR.md` em `<git-common-dir>/dev-supervisor/tarefas/<id>/`.
- **Dívida aceite:** o template é fixo (roadmap); a mensagem final do
  implementador fica no relatório do run, não no PR.
- **Sem push, sem PR remoto, sem deploy.**
