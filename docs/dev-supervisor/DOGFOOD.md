---
type: validation
project: MRA Dev Supervisor
scope: dogfood real (V1 em diante)
status: em curso (V1 e V2 fechadas; os lotes da V2.5 integrados)
updated: 2026-10-06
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

## Dogfood da V2

A V2 entrou em `main` a 2026-10-06 ([registo](V2-VALIDATION.md)), sem o
`--limpar` (opção B do João): a limpeza de cada tarefa fechada é manual e
conta como uma intervenção de coordenação, até um `--limpar` revisto entrar.
As tarefas correm com `-Criar` a partir deste checkout, uma de cada vez;
a V2.5 trará os lotes. Candidatas escritas: T11 (o URI SQLite num sítio só,
a dívida da T10) e T12 (as medições que saltam casos em silêncio). Pela
diretiva (§11), só entram tarefas reais com evidência ou já no backlog.

| Tarefa | Classe | Rondas | Revisões | Correções de testes | Intervenções | Notas |
|---|---|---|---|---|---|---|
| T11 URI SQLite num sítio só | bug | 3 | 1 | 1 | 2 | HUMAN genuíno: a regra do `mra-change-impact` para `nucleo/uri_sqlite.py` dizia «só o descoberta/»; a tarefa tornava-a falsa, e `regras.json` é governação (a skill exige um humano). A regra foi atualizada em `main` (`64817c1`, com o teste da skill em `32065a5`) e a tarefa repetiu-se |
| T11-2 (a repetição) | refactor | 1 | 0 | 0 | 1 | APPROVE à primeira em 3m23s; integrada em `98ad72e`. A intervenção é a limpeza manual |
| T12 medições que saltam em silêncio | bug | 1 | 0 | 0 | 1 | APPROVE à primeira em 4m41s; integrada em `12d518f`. A intervenção é a limpeza manual |
| T13 rotas `/api/*` passam pela membership (lote-01, V2.5) | teste | 3 | 1 | 1 | 0 | APPROVE em 10m24s, READY em `sup/T13` e integrada na branch do lote `sup/lote-lote-01` com revalidação; entra em `main` com a V2.5 |
| T14 testes do `reprocessar.py` (lote-01, V2.5) | teste | 1 | 0 | 0 | 2 | HUMAN genuíno: o texto da tarefa dizia que o `finally` imprime o custo; o código grava-o no registo. Repete-se como T14-2 no lote-02, com o texto corrigido |
| T14-2 (a repetição; lote-02) | teste | 2 | 1 | 0 | 0 | APPROVE em 8m15s, READY em `sup/T14-2` e integrada em `sup/lote-lote-02` com revalidação; entra em `main` com a V2.5 |
| T15 testes do `casos_antigos.py` (lote-02) | teste | 1 | 0 | 0 | 2 | HUMAN genuíno, pela mesma razão da T14: o texto dizia «um par por mensagem respondida», o código faz um par por conversa. Repete-se como T15-2 no lote-03, com o texto a pedir «documenta o comportamento atual» |
| T16 rotas `/v1/*` derivam a loja do token (lote-02) | teste | 3 | 2 | 0 | 2 | HUMAN pela paragem antecipada da V1 (P1 que não desciam entre rondas): a prova estrutural pedida é exigente (uma rota montada por partes escapa; corpos genéricos). Rejeitada; a lacuna fica para uma tarefa com âmbito mais estreito |
| T15-2 (a repetição; lote-03) | teste | 1 | 0 | 0 | 0 | APPROVE à primeira em 6m40s, ao mesmo tempo que a T18; integrada em `sup/lote-lote-03` |
| T17 `lerOnboarding` sem testes (lote-03) | teste | 1 | 0 | 0 | 0 | APPROVE à primeira em 2m58s, sozinha (o texto nomeava `app/` inteira); integrada em `sup/lote-lote-03` |
| T18 os detetores de formulários (lote-03) | teste | 1 | 0 | 0 | 0 | APPROVE à primeira em 2m46s, ao mesmo tempo que a T15-2; integrada em `sup/lote-lote-03` @ `0ec1bc9`. O lote: 744 s de parede para 744 s de runs (166 s ganhos nos runs em paralelo, gastos nas três revalidações) |

**Os lotes da V2.5 em `main`** (2026-10-06): `sup/lote-lote-01` (T13),
`-02` (T14-2) e `-03` (T15-2, T17, T18) entraram por merge local, cada um
já revalidado na sua branch; as cinco tarefas estão INTEGRATED.

**No ledger, a 2026-10-06:** 23 runs em 21 tarefas (a V0.5, a V1 e a V2/V2.5),
17 integradas e 4 rejeitadas; APPROVE à primeira em 10 de 21; 1,61 rondas
por run; ICT média 0,94, mediana 1 (a limpeza manual e as repetições das
tarefas cujo texto eu escrevi mal); gates: 5 necessários, 1 desnecessário;
0 regressões escapadas; 4 lotes, um deles com paralelismo real.

## A campanha pós-V6 (2026-10-07)

Dezasseis tarefas normais de classe `teste` (`POSV6-T01` … `T16`: testes
`unittest` que documentam o comportamento atual de módulos sem teste
dedicado), criadas com `-Criar` a partir de `main` no regime final (sem
pacote, Codex pela rota, `--limpar` no fim), uma de cada vez: 16 READY e
integradas, 0 intervenções de coordenação, 0 HUMAN, 11 de 16 APPROVE à
primeira, duração mediana 4,0 min, custo de lista 3,19 USD. A tabela e os
números do §15 estão no [registo do fecho](POST-V6-VALIDATION.md).

## Quota

A 2026-10-05, perto das 21h30, o Codex atingiu o limite de uso da
subscrição, que se repôs às 21h54. O dia somou cinco reviews do próprio
Supervisor e os runs do dogfood. Comprar créditos está fora da diretiva
(€0); as reviews passam a ter o esforço proporcional ao risco (`medium` num
lote pequeno).
