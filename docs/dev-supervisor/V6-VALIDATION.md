---
type: validation
project: MRA Dev Supervisor
scope: V6 (Optimization / Evals)
status: VALIDADO; a definição de sucesso (§15) medida, não cumprida
updated: 2026-10-07
---

# MRA Dev Supervisor — validação da V6

A V6 mede o Supervisor contra a sua própria definição de sucesso (roadmap
§15) e cada camada contra os seus dados, e repete tarefas passadas em
sombra para comparar configurações ([roadmap](ROADMAP.md), fase V6), sobre a
V5 ([registo](V5-VALIDATION.md)). Este registo junta os factos verificados
antes do merge local em `main`.

## O que entrou

- **O relatório agregado** (`--relatorio`/`-Relatorio`): a definição de
  sucesso (§15) sobre a janela das últimas tarefas entregues (anotadas), as
  métricas do §3 em todas as tarefas medidas, cada camada contra os seus
  dados (os pacotes da V4, os lotes da V2.5, as rotas e o Planner da V5), os
  replays contra os originais, e as propostas de política com os números à
  frente — que só se aplicam com uma decisão registada (§16). Só números,
  nomes e códigos: nenhum texto de nenhuma fonte; em disco pela fronteira
  (`dev-supervisor/relatorios/<data>.md`). Os runs de validação e os replays
  ficam fora das métricas; o que o ledger não prova diz-se não medido
  (tempo humano, violações de invariantes, «sem cirurgia manual»).
- **O replay em sombra** (`--replay <tarefa>`/`-Replay`): uma tarefa nova
  `R<n>-<id>` de classe `replay`, na branch `sup/R<n>-<id>`, com o texto
  registado da original e outra configuração (`--sem-pacote`/`--com-pacote`,
  `--rota` com `--rota-declarada`), na base original com as pastas `tools/`,
  `.agents/` e `.claude/` de agora por cima (`mktree` + `commit-tree`, um
  commit filho da base, sem ref até a branch nascer: o regime final, e o
  Supervisor que corre é o que se lançou). Quota diária explícita
  (`--quota-replay N`; a unidade é o run: os runs de hoje mais as reservas)
  e horário (09–18h só com `--agora`), guardados com a tarefa e verificados
  outra vez no run e numa retoma; a worktree de um replay só corre como esse
  replay, com o texto registado, na base guardada. Nunca toca na branch
  original nem em `main`.
- **O ledger** ganha `replay_de` e `retomas`.

## Reviews

| Ronda | Modelo / esforço | Veredito | Findings |
|---|---|---|---|
| r1 | GPT-6 Sol / medium (sessão `01a11331-9aeb-7333-82d1-f3aebc41f33c`) | NOT READY | 4 HIGH (`--replay-de` sem porta dos nomes; classe replay fora do `--replay`; quota só pelo ledger; replays dentro das camadas), 3 MEDIUM (o Supervisor de uma base antiga; a recuperação; a janela) → `3d73d61`, `24db1f7` |
| r2 | GPT-6 Sol / medium (sessão `01a11338-3039-7313-9974-3c71e76a7e18`) | NOT READY | 1 HIGH (run direto com a classe replay fora de `comando_replay`), 1 MEDIUM («0 violações conhecidas» sem prova) → `35abe75` |
| r3 | GPT-6 Sol / medium (sessão `01a1134a-e5a9-7a13-bcb6-990f21fc744d`) | NOT READY | 1 HIGH (quota e horário só no comando), 1 MEDIUM (`--base-original` impossível), 1 LOW («custo extra 0 €») → `798cb32`, `80fa234` |
| r4 | GPT-6 Sol / medium (sessão `01a1135c-53fc-7220-b34d-517d579ac511`) | NOT READY | 1 HIGH (uma tarefa normal com id `R1-t1` passava por replay), 1 LOW (`-RotaDeclarada`) → `1bded18`, `659311e` |
| r5 | GPT-6 Sol / medium (sessão `01a1136e-a05d-7aa0-9a65-7c4286a21ac4`) | NOT READY | 1 HIGH (um run sem `--replay-de` na worktree de um replay), 3 MEDIUM (HEAD fora da base; `limite-de-tempo`; a recuperação sem run no ledger) → `b1fe266` |
| r6 | GPT-6 Sol / medium (sessão `01a11382-b3e0-7fb1-b24c-d20bdd5a01d0`) | NOT READY | 1 HIGH (um replay de ontem repetia-se hoje sem quota; outro texto), 1 LOW (id comprido) → `12a4b34` |
| r7 | GPT-6 Sol / medium (sessão `01a11397-c659-7e73-b705-6303eccad64f`) | NOT READY | 2 HIGH (a unidade da quota não era o run; a quota da linha de comando) → `b226846` |
| r8 | GPT-6 Sol / medium (sessão `01a113a6-c9fb-7f91-92ca-e270ca53d0cb`) | NOT READY | 3 HIGH (a quota lia-se sem trinco; dependia do ledger; o horário só no preflight) → `228b7e5`, `d21dcaa` |
| r9 | GPT-6 Sol / medium (sessão `01a113cf-0f5d-7982-8c28-c7748d2650ef`) | NOT READY | 2 MEDIUM (o horário antes do Codex; o trinco das reservas sem recuperação de órfão), 1 LOW («custo extra 0 €») → `1ff0a4a`, `2a46ad2` |
| r10 | GPT-6 Sol / medium (sessão `01a113d9-cd26-75d2-a354-f2a9a167ac9d`) | READY TO MERGE | 1 LOW (`--replay-de` aceite com `--criar`/`--lote` sem a classe replay) → `440869b` |

O routing foi `medium`: a V6 não muda os agentes nem os gates; o risco está
no replay (uma escrita Git nova, `mktree`, e uma quota) e no relatório
afirmar mais do que o ledger prova — e foi aí que as oito rondas apertaram.

## A avaliação definitiva dos Context Packs (regime final)

Dez textos reais (os de V2 e V2.5 com base registada: T11-2, T12, T13,
T14, T14-2, T15, T15-2, T16, T17, T18), cada um repetido duas vezes no regime
final (a V5 inteira: routing, Planner nas rotas que o pedem, Codex), uma com
pacote e outra sem, a partir da base original com as ferramentas de agora;
a rota declarada foi a original (normal). Classe `replay`: fora das
métricas. Os tokens de entrada do Claude somam `entrada`, `cache_criada` e
`cache_lida`; para as rotas com Planner e aprovação do plano (T13, T16)
somam-se os dois runs. A R2-T15 parou no limite de uso do Codex (BLOCKED,
fica no registo) e a R3-T15 completou o par.

| original (V2.5/V2, sem pacote) | replay | pacote | rota efetiva | runs | decisão final | rondas | Claude entrada (soma) | duração (soma) |
|---|---|---|---|---|---|---|---|---|
| T11-2 | (original) | não | — | 1 | APPROVE | 1 | 174629 | 203.3 |
| T11-2 | R1-T11-2 | sim | normal | 1 | APPROVE | 1 | 323810 | 194 |
| T11-2 | R2-T11-2 | não | normal | 1 | APPROVE | 1 | 180615 | 192 |
| T12 | (original) | não | — | 1 | APPROVE | 1 | 1057163 | 281.7 |
| T12 | R1-T12 | sim | normal | 1 | APPROVE | 2 | 1006919 | 364 |
| T12 | R2-T12 | não | normal | 1 | APPROVE | 1 | 592575 | 241 |
| T13 | (original) | não | — | 1 | APPROVE | 3 | 1513805 | 624.4 |
| T13 | R1-T13 | sim | seguranca | 2 | HUMAN | 1 | 1609537 | 730 |
| T13 | R2-T13 | não | seguranca | 2 | HUMAN | 1 | 1239788 | 564 |
| T14 | (original) | não | — | 1 | HUMAN | 1 | 863452 | 348.2 |
| T14 | R1-T14 | sim | normal | 1 | HUMAN | 2 | 1530023 | 393 |
| T14 | R2-T14 | não | normal | 1 | HUMAN | 2 | 1082352 | 402 |
| T14-2 | (original) | não | — | 1 | APPROVE | 2 | 1068656 | 494.9 |
| T14-2 | R1-T14-2 | sim | normal | 1 | APPROVE | 2 | 1151693 | 344 |
| T14-2 | R2-T14-2 | não | normal | 1 | APPROVE | 2 | 1005173 | 432 |
| T15 | (original) | não | — | 1 | HUMAN | 1 | 256258 | 377.0 |
| T15 | R1-T15 | sim | normal | 1 | APPROVE | 1 | 365961 | 308 |
| T15 | R2-T15 | não | normal | 1 | HUMAN | 1 | 419535 | 312 |
| T15 | R3-T15 | não | normal | 1 | APPROVE | 2 | 375135 | 400 |
| T15-2 | (original) | não | — | 1 | APPROVE | 1 | 439885 | 400.2 |
| T15-2 | R1-T15-2 | sim | normal | 1 | APPROVE | 1 | 711944 | 424 |
| T15-2 | R2-T15-2 | não | normal | 1 | APPROVE | 1 | 424283 | 380 |
| T16 | (original) | não | — | 1 | HUMAN | 3 | 1217262 | 779.6 |
| T16 | R1-T16 | sim | seguranca | 2 | HUMAN | 1 | 1378024 | 665 |
| T16 | R2-T16 | não | seguranca | 2 | HUMAN | 3 | 2057779 | 985 |
| T17 | (original) | não | — | 1 | APPROVE | 1 | 69803 | 178.2 |
| T17 | R1-T17 | sim | normal | 1 | APPROVE | 1 | 109159 | 190 |
| T17 | R2-T17 | não | normal | 1 | APPROVE | 1 | 90998 | 182 |
| T18 | (original) | não | — | 1 | APPROVE | 1 | 58152 | 166.0 |
| T18 | R1-T18 | sim | normal | 1 | APPROVE | 1 | 108624 | 187 |
| T18 | R2-T18 | não | normal | 1 | APPROVE | 1 | 70265 | 213 |

pacote sim: 10 replays, Claude entrada 8295694, duração 3800 s, APPROVE à 1.ª (último run) 5
pacote não: 11 replays, Claude entrada 7538498, duração 4302 s, APPROVE à 1.ª (último run) 5
Claude entrada com/sem = 1.10 (+10%)

**Leitura (20 replays, 10 pares, mais os 5 pares do A/B da V4).** Os
tokens de entrada do Claude com pacote são **+10%** contra sem pacote (na
V4, −1%): a meta de −30% não se cumpre, e o sinal, se o há, vai no sentido
contrário. APPROVE à primeira: 5 e 5 nas dez tarefas. Findings de «falta de
contexto»: 0 em todos os runs (com e sem pacote). HUMAN e gates: iguais nos
dois braços (T13 e T16 nas rotas de segurança: aprovação do plano e, na
T13, caminhos sensíveis; T14 na divergência genuína do texto). Duração:
3 800 s com pacote contra 4 302 s sem (−12%, dentro da variância entre dois
runs iguais). Composição dos pacotes: o mapa e, quando cabem, 1–2 fontes do
Nível 2 (3–24 kB); as fontes grandes continuam só listadas. Regressões: 0
(nada se integra). O limite de 16 kB por fonte não demonstrou amputar
contexto útil (0 findings de contexto em falta): não há evidência para o
subir, e menos para alargar o pacote inteiro. **A hipótese de eficácia dos
Context Packs continua não demonstrada**, agora no regime final e com 15
pares; a recomendação é manter o pacote pelo que ele dá à evidência (o
manifesto, a lista das fontes na review) e não investir mais na sua
composição sem uma hipótese nova.

## O relatório sobre o ledger real

O relatório corrido sobre o ledger real (`-Relatorio`, guardado em
`dev-supervisor/relatorios/`), no fecho da V6:

```
# Relatório do Dev Supervisor — 2026-10-07T00:51:17Z

Runs: 91 (23 medidos, 43 de validação, 25 replays) · tarefas medidas 21 · anotadas 21 · entregues 17 · lotes 4

## Definição de sucesso (§15), últimas 17 tarefas entregues

1. Tarefas normais com 0 intervenções: 5 de 17 (29%; meta ≥ 80%) · ICT mediana 1 (meta 0), média 0.9
2. Transporte manual entre agentes: não se mede à parte (conta na ICT; o Supervisor transporta tudo desde a V1)
3. Tarefas complexas: 0; gates necessários 0, desnecessários 0 (— necessários; meta ≥ 90%)
4. Tempo humano ativo: não medido (sem campo no ledger)
5. Qualidade: regressões escapadas 0 (meta ≤ baseline); P0 escapados: não se distingue dos defeitos; APPROVE à primeira na janela 10/17 (58%) contra 10/21 (47%) em todas as tarefas medidas
6. Quota: custo de lista do Claude na janela 8.83 USD (o ledger não mede a faturação nem o custo extra: a política é só subscrições, e prova-se fora daqui); tarefas paradas por quota ou orçamento 0 de 17 (0%; meta ≤ 5%)
7. Recuperação: tarefas interrompidas ou bloqueadas 0, terminadas pelo Supervisor 0 (—; meta 100%), ainda por retomar 0; «sem cirurgia manual» não se prova pelo ledger
8. Segurança: runs parados por uma guarda de segurança 0 (códigos: nenhum); violações de invariantes: o ledger não as mede (o modelo de ameaças e as suas reviews é que as provam)

## Métricas (§3), todas as tarefas medidas

| grupo | runs | APPROVE à 1.ª | rondas (média) | HUMAN | Claude entrada (média) | duração (mediana) |
|---|---|---|---|---|---|---|
| todas | 23 | 10/21 | 1.6 | 6 | 600614.7 | 5m40s |
| classe bug | 9 | 3/8 | 1.7 | 2 | 531648.1 | 4m41s |
| classe docs | 2 | 2/2 | 1.0 | 0 | 127128.5 | 2m58s |
| classe feature | 1 | 1/1 | 1.0 | 0 | 182327.0 | 3m34s |
| classe refactor | 1 | 1/1 | 1.0 | 0 | 174629.0 | 3m23s |
| classe teste | 10 | 3/9 | 1.8 | 4 | 841809.2 | 7m27s |

ICT: média 0.9, mediana 1 (17 entregues) · gates 5 necessários, 1 desnecessários (falsos HUMAN 16%) · regressões escapadas 0 · contexto colado em 0
Fiabilidade: ABORT 0, cancelados 0, erros internos 0, runs com retomas 0

## Context Packs (V4)

| grupo | runs | APPROVE à 1.ª | rondas (média) | HUMAN | Claude entrada (média) | duração (mediana) |
|---|---|---|---|---|---|---|
| com pacote | 0 | — | — | — | — | — |
| sem pacote (desde a V5) | 0 | — | — | — | — | — |

## Lotes (V2.5)

| lote | tarefas | concorrência | parede | sequencial | ganho | integradas | fallbacks |
|---|---|---|---|---|---|---|---|
| lote-01 | 2 | 2 | 17m30s | 16m12s | -77 s | 1 | 0 |
| lote-02 | 3 | 2 | 28m41s | 27m31s | -70 s | 1 | 0 |
| lote-03 | 3 | 2 | 12m23s | 12m24s | +1 s | 3 | 0 |
| v25-e2e | 2 | 2 | 6m56s | 5m56s | -60 s | 1 | 1 |

Lotes com ganho de parede medido: 1 de 4 (critério da V2.5: ≥ 5)

## Rotas e Planner (V5)

| grupo | runs | APPROVE à 1.ª | rondas (média) | HUMAN | Claude entrada (média) | duração (mediana) |
|---|---|---|---|---|---|---|

Planner chamado em 0 runs (0 por escalada); em rotas triviais ou normais sem escalada: 0 (meta 0) · subidas de rota pelos sinais: 0 · implementador fora do Sonnet: 0

## Replays em sombra (V6)

| original | replay | decisão | rondas | Claude entrada | duração | pacote | rota |
|---|---|---|---|---|---|---|---|
| T11-2 | (original) | APPROVE | 1 | 174629 | 3m23s | não | — |
| T11-2 | R1-T11-2 | APPROVE | 1 | 323810 | 3m13s | sim | normal |
| T11-2 | R2-T11-2 | APPROVE | 1 | 180615 | 3m11s | não | normal |
| T12 | (original) | APPROVE | 1 | 1057163 | 4m41s | não | — |
| T12 | R1-T12 | APPROVE | 2 | 1006919 | 6m03s | sim | normal |
| T12 | R2-T12 | APPROVE | 1 | 592575 | 4m00s | não | normal |
| T13 | (original) | APPROVE | 3 | 1513805 | 10m24s | não | — |
| T13 | R1-T13 | HUMAN | 0 | 695650 | 4m58s | sim | seguranca |
| T13 | R1-T13 | HUMAN | 1 | 913887 | 7m12s | sim | seguranca |
| T13 | R2-T13 | HUMAN | 0 | 504339 | 4m38s | não | seguranca |
| T13 | R2-T13 | HUMAN | 1 | 735449 | 4m45s | não | seguranca |
| T14 | (original) | HUMAN | 1 | 863452 | 5m48s | não | — |
| T14 | R1-T14 | HUMAN | 2 | 1530023 | 6m32s | sim | normal |
| T14 | R2-T14 | HUMAN | 2 | 1082352 | 6m42s | não | normal |
| T14-2 | (original) | APPROVE | 2 | 1068656 | 8m14s | não | — |
| T14-2 | R1-T14-2 | APPROVE | 2 | 1151693 | 5m44s | sim | normal |
| T14-2 | R2-T14-2 | APPROVE | 2 | 1005173 | 7m11s | não | normal |
| T15 | (original) | HUMAN | 1 | 256258 | 6m17s | não | — |
| T15 | R1-T15 | APPROVE | 1 | 365961 | 5m07s | sim | normal |
| T15 | R2-T15 | HUMAN | 1 | 419535 | 5m11s | não | normal |
| T15 | R3-T15 | APPROVE | 2 | 375135 | 6m39s | não | normal |
| T15-2 | (original) | APPROVE | 1 | 439885 | 6m40s | não | — |
| T15-2 | R1-T15-2 | APPROVE | 1 | 711944 | 7m04s | sim | normal |
| T15-2 | R2-T15-2 | APPROVE | 1 | 424283 | 6m20s | não | normal |
| T16 | (original) | HUMAN | 3 | 1217262 | 12m59s | não | — |
| T16 | R1-T16 | HUMAN | 0 | 637197 | 5m52s | sim | seguranca |
| T16 | R1-T16 | HUMAN | 1 | 740827 | 5m12s | sim | seguranca |
| T16 | R2-T16 | HUMAN | 0 | 534748 | 4m01s | não | seguranca |
| T16 | R2-T16 | HUMAN | 3 | 1523031 | 12m24s | não | seguranca |
| T17 | (original) | APPROVE | 1 | 69803 | 2m58s | não | — |
| T17 | R1-T17 | APPROVE | 1 | 109159 | 3m10s | sim | normal |
| T17 | R2-T17 | APPROVE | 1 | 90998 | 3m02s | não | normal |
| T18 | (original) | APPROVE | 1 | 58152 | 2m46s | não | — |
| T18 | R1-T18 | APPROVE | 1 | 108624 | 3m06s | sim | normal |
| T18 | R2-T18 | APPROVE | 1 | 70265 | 3m32s | não | normal |

## Propostas de política (decisões do João, com os dados)

- `MAX_REVISOES` = 2: runs com 1/2/3 rondas 14/4/5; aprovados só à terceira ronda 3
- Routing por classe: HUMAN por classe bug 2, docs 0, feature 0, refactor 0, teste 4 (uma classe com HUMAN recorrente por requisitos ambíguos é candidata à rota ambigua por omissão)
- Esforço do Codex: findings por review 0.3 (recalibrar o esforço por classe só com ≥ 30 reviews por classe)
- Nenhuma destas propostas se aplica sem decisão registada (§16); o relatório só as nomeia.
```

**A definição de sucesso (§15), medida.** Sobre as 17 tarefas entregues
anotadas (as da V0.5 à V2.5; nenhuma complexa anotada ainda): tarefas
normais com 0 intervenções 29% (meta ≥ 80%) e ICT mediana 1 (meta 0) — a
limpeza manual da worktree conta como intervenção desde a V2 (opção B do
`--limpar`); APPROVE à primeira 58% na janela contra 47% no total; 0
regressões escapadas; 0 paradas por quota; recuperação sem casos na janela
(a V2 provou-a nos E2E de validação, fora das métricas); segurança: 0 runs
medidos parados por guardas. **O CORE OBJECTIVE não está cumprido**: o
critério 1 falha pela ICT, cuja causa dominante está identificada (a
limpeza manual) e tem solução pendente de review (`--limpar`,
`feat/dev-supervisor-v2-limpar`); o critério 3 está por medir (os gates das
tarefas complexas da V5 esperam a classificação do João); o 4 não se mede.
O critério da V2.5 (≥ 5 lotes com ganho) está em aberto com 1 de 4. As
propostas de política ficam no relatório, para decisão.

## Fecho

- **HEAD validado:** `440869b`.
- **Testes:** 584 testes da ferramenta OK com `-X dev -W error` (em duas
  metades); `git diff --check` limpo.
- **Evidência:** as tarefas `R<n>-*` em `<git-common-dir>/dev-supervisor/tarefas/`,
  os runs arquivados em `v6-validacao/runs/`, o relatório em
  `dev-supervisor/relatorios/`, e o ledger.
- **Sem push, sem PR remoto, sem deploy.**
