---
type: validation
project: MRA Dev Supervisor
scope: dogfood real (V1 em diante)
status: em curso (fase da V1 fechada)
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

Dez tarefas reais, todas integradas em `main` a 2026-10-05.

| Tarefa | Classe | Rondas | Revisões | Correções de testes | Intervenções | Notas |
|---|---|---|---|---|---|---|
| T01 `lacunas._normalizar` | bug | 2 | 1 | 0 | 1 | o Codex apanhou as marcas combinantes; o Claude corrigiu na mesma sessão |
| T02 acessor só de leitura do livro (L12) | feature | 1 | 0 | 0 | 1 | |
| T03 testes do `manutencao.py` | teste | 3 | 1 | 1 | 3 | a 1.ª tentativa deu um falso HUMAN (achado 2). Na 2.ª, a guarda `SqlNumSitioSo` apanhou os testes e o Claude reescreveu-os. Os testes revelaram 3 defeitos reais, que deram a T08 e a T09 |
| T04 camadas do `nucleo/` | docs | 1 | 0 | 0 | 1 | |
| T05 §7.2 timers e units (L5) | docs | 1 | 0 | 0 | 1 | |
| T06 testes do `alertar` em modo UTF-8 | bug | 1 | 0 | 0 | 1 | |
| T07 ligações SQLite por fechar | bug | 1 | 0 | 0 | 3 | a 1.ª tentativa parou no limite de uso do Codex (achado 3). Com `-X dev`, os avisos «unclosed database» foram de 42 para 0 |
| T08 URIs SQLite do `nucleo/registo.py` | bug | 1 | 0 | 0 | 1 | o Claude encontrou o mesmo defeito noutros três módulos: T10 |
| T09 `--simular` e `--manter 0` | bug | 3 | 1 | 1 | 1 | |
| T10 URIs SQLite no `descoberta/` e no `livro` | bug | 2 | 0 | 1 | 1 | um helper (`nucleo/uri_sqlite.py`), porque o `descoberta/` não pode importar `urllib`. Fica como dívida pequena: o mesmo escape existe em cinco sítios |

**No ledger:**

- 12 runs em 10 tarefas, as 10 integradas, e 0 regressões escapadas até
  agora.
- Rondas: 5 de 10 tarefas aprovadas à primeira; 1,58 rondas por run, com
  3 revisões e 4 correções de testes no total.
- Duração mediana: 3m58s.
- ICT: média 1,4, mediana 1. É a branch e a worktree que a V1 deixa à mão,
  e é por isso que a V2 vem a seguir.
- Gates: 1 necessário (a quota) e 1 desnecessário (o falso HUMAN da T03, já
  corrigido).
- Quota: 15 invocações do Codex nos 12 runs.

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
