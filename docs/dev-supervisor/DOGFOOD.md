---
type: validation
project: MRA Dev Supervisor
scope: dogfood real (V1 em diante)
status: em curso
updated: 2026-10-05
---

# MRA Dev Supervisor — dogfood

Tarefas reais do MRA, levadas pelo Supervisor, uma de cada vez. As métricas
de cada run estão no ledger (`<git-common-dir>/dev-supervisor/ledger.jsonl`,
`--ledger`). Cada tarefa tem o seu texto em
`<git-common-dir>/dev-supervisor/tarefas/` e a sua evidência em
`<git-common-dir>/dev-supervisor/dogfood/runs/`. Aqui fica o que cada tarefa
deu e o que o Supervisor aprendeu com ela.

As intervenções contam-se pela definição do [roadmap](ROADMAP.md), §3. Na V1,
cada tarefa custa pelo menos uma: criar a branch e a worktree, que a V2
automatiza.

## Tarefas

| Tarefa | Classe | Desfecho | Rondas | Intervenções | Notas |
|---|---|---|---|---|---|
| T01 `lacunas._normalizar` | bug | integrado | 2 (REVISE → APPROVE) | 1 | o Codex apanhou as marcas combinantes; o Claude corrigiu na mesma sessão |
| T03 testes do `manutencao.py` | teste | pendente | 2 | 1 | falso HUMAN (achado 2). Os testes revelaram 3 defeitos reais no `manutencao.py`, que deram as tarefas T08 e T09 |
| T06 testes do `alertar` em modo UTF-8 | bug | integrado | 1 | 1 | APPROVE à primeira |
| T07 ligações SQLite por fechar | bug | pendente | 1 | 1 | o Codex atingiu o limite de uso da subscrição (achado 3); a repetir |

## O que o dogfood mudou no Supervisor

Os achados foram corrigidos no ramo `fix/dev-supervisor-dogfood-1`. A review
foi GPT-6 Sol, em `medium`, e deu READY TO MERGE; os seus três findings fora
do modelo ficaram fechados com testes. Na validação, 293 testes, o smoke e o
E2E reais passaram.

1. **O resumo do ledger conta as rondas.** A T01 aprovou depois de uma
   revisão e contava como «APPROVE à primeira». Agora «à primeira» quer
   dizer uma ronda só, e entram as invocações do Codex e as rondas por run.
2. **Uma suite que a tarefa criou volta ao Claude.** Na T03, o ficheiro de
   testes era novo, sem baseline, e uma saída com erro dava HUMAN. É obra da
   tarefa, por isso a falha volta ao Claude, depois de a suite acabar e de a
   saída se ler até ao fim. Ficam humanos:
   - um ficheiro só movido;
   - uma suite que desaparece depois de falhar.
3. **Uma falha do Codex diz porquê.** Na T07, o relatório dizia «saiu com 1
   (sem stderr)». Agora mostra o motivo, e o limite de uso da subscrição tem
   motivo e código próprios.

## Quota

A 2026-10-05, perto das 21h30, o Codex atingiu o limite de uso da
subscrição, que se repôs às 21h54. O dia somou cinco reviews do próprio
Supervisor e os runs do dogfood. Comprar créditos está fora da diretiva
(€0); as reviews passam a ter o esforço proporcional ao risco (`medium` num
lote pequeno).
