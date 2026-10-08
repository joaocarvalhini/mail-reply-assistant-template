---
type: validation
project: MRA Dev Supervisor
scope: V4 (Context Packs)
status: implementação READY e validada; hipótese de eficácia NÃO DEMONSTRADA (decisão (a) do João, 2026-10-06)
updated: 2026-10-06
---

# MRA Dev Supervisor — validação da V4

A V4 dá ao implementador, além do `AGENTS.md`, um pacote de contexto por
tarefa ([roadmap](ROADMAP.md), fase V4), sobre a V3
([registo](V3-VALIDATION.md)). Este registo junta os factos verificados
antes do merge local em `main`.

## O que entrou

- **O pacote.** Na primeira ronda, a prompt do Claude ganha a secção
  «Contexto do repositório»: o mapa do projeto
  (`docs/project-memory/README.md`) e as fontes do Nível 2 que a skill
  `mra-change-impact` liga aos caminhos que a tarefa nomeia (o `contexto`
  da classificação, a mesma que decide o paralelismo na V2.5; nada da skill
  foi duplicado no Supervisor), mais os testes dirigidos que a skill aponta.
  Entre `<<<` e `>>>`, como dado. O `AGENTS.md` vai sempre inteiro, noutra
  secção. As rondas seguintes retomam a sessão, que já o tem.
- **O que não entra.** `lojas/`, `inbox/`, work logs, `estado/`, `env/` e
  `.env` (sem distinguir maiúsculas), um caminho que passe por um symlink ou
  resolva fora da raiz, um ficheiro não versionado, um nome com cara de
  segredo. O que fica fora fica dito no manifesto, e nada se deriva daí.
- **O orçamento.** 40 000 caracteres no total e 16 000 por fonte, contados
  sobre o pacote inteiro (cabeçalhos, listagens, testes) já redigido: uma
  fonte que não cabe fica só listada; se nem a linha cabe, «sem espaço».
- **O manifesto.** `contexto.json` na evidência (cada fonte e o seu estado,
  o orçamento e o usado), o checkpoint da retoma (montado antes do
  IMPLEMENTING), o campo `contexto` do ledger (fontes, bytes, fora e a
  lista) e a secção «Contexto que o implementador recebeu» na prompt do
  Codex, que diz «falta de contexto» num finding que venha de contexto
  canónico que devia ter ido.
- **O A/B.** `--sem-pacote` / `-SemPacote`, guardado com a tarefa (vai ao
  run, à retoma, ao lote e à repetição `<id>-s`, como o `--complexa`).

## Reviews

| Ronda | Modelo / esforço | Veredito | Findings |
|---|---|---|---|
| r1 | GPT-6 Sol / medium (sessão `01a11208-96e0-7a91-9564-1e619633e96f`) | NOT READY | 1 HIGH (um symlink levava o pacote a ler fora da worktree ou `lojas/`), 3 MEDIUM (o manifesto perdia-se numa retoma durante o Claude; o orçamento só contava o conteúdo; o ledger só levava contagens) → `5e6e14f` |
| r2 | GPT-6 Sol / medium (sessão `01a11212-e472-71f2-8015-32399e544ad9`) | NOT READY | 1 HIGH (`Lojas/` ou `Inbox/` com outra capitalização passavam), 1 MEDIUM («listada» no manifesto sem a linha ter cabido) → `4f57073` |
| r3 | GPT-6 Sol / medium (sessão `01a11219-11b0-7052-9b76-1e6661e67bae`) | NOT READY | 1 HIGH (um ficheiro ignorado ou solto na worktree, p. ex. `.venv/customer.md`, entrava se a skill o nomeasse), 2 MEDIUM (o orçamento contava antes da redação; `--criar --sem-pacote` não chegava ao run) → `82426a2`, `831386e` |
| r4 | GPT-6 Sol / medium (sessão `01a1122b-fbc1-70f1-aed0-cd01ad4a8ad2`) | READY TO MERGE | nenhum |

O routing foi `medium`: a V4 não escreve no Git nem muda os agentes; muda o
que o Claude recebe, e o risco está no que entra (daí as três rondas sobre
o mesmo guardrail: só fontes versionadas do repositório, nunca clientes nem
Nível 3, e o manifesto a dizer exatamente o que foi entregue).

## O A/B

Os cinco textos das tarefas dos lotes da V2.5 (T13, T14-2, T15-2, T17 e
T18), correndo de novo em dois lotes sobre a mesma base: `lote-v4-A` com o
pacote e `lote-v4-B` sem (`--sem-pacote`). A base é a branch descartável
`v4-ab-base` (o código da V4 com os três merges dos lotes revertidos: `main`
já tem os testes que estes textos pedem). Classe `validacao`: ficam fora das
métricas do dogfood. Os tokens de entrada do Claude somam `entrada`,
`cache_criada` e `cache_lida` do ledger.

| tarefa | braço | decisão | rondas | Claude entrada (tokens) | Claude saída | Codex entrada | duração (s) | pacote |
|---|---|---|---|---|---|---|---|---|
| T13 | A | HUMAN | 1 | 953538 | 23460 | 528919 | 334.7 | 1 fontes, 2745 car., 0 fora |
| T13 | B | APPROVE | 1 | 710739 | 25619 | 174745 | 340.9 | — |
| T14-2 | A | APPROVE | 2 | 1069652 | 22155 | 412896 | 361.0 | 3 fontes, 23702 car., 0 fora |
| T14-2 | B | APPROVE | 2 | 1289111 | 22257 | 311336 | 379.8 | — |
| T15-2 | A | APPROVE | 1 | 437502 | 35648 | 341414 | 390.6 | 3 fontes, 23642 car., 0 fora |
| T15-2 | B | APPROVE | 1 | 505329 | 30857 | 394495 | 338.9 | — |
| T17 | A | APPROVE | 1 | 98706 | 5147 | 124820 | 160.8 | 1 fontes, 3074 car., 0 fora |
| T17 | B | APPROVE | 1 | 93308 | 4812 | 287585 | 203.5 | — |
| T18 | A | APPROVE | 1 | 89228 | 6123 | 197996 | 172.9 | 2 fontes, 13511 car., 0 fora |
| T18 | B | APPROVE | 1 | 74778 | 6418 | 133624 | 169.5 | — |

Os pacotes reais: a T13 e a T17 levaram só o mapa (2,7–3,1 kB), porque as
fontes do Nível 2 que o mapa lhes liga (`BETA-ARCHITECTURE.md` com 118 kB,
`CONTRATO-API.md` com 36 kB, `app/README.md` com 17 kB, o runbook de host)
passam o limite por fonte e ficaram só listadas; a T18 levou o mapa e o
`README` da arquitetura (13,5 kB); a T14-2 e a T15-2 levaram o mapa, os
`protocolos.py` e o `README` do template (23,7 kB), com `correio/`,
`comercio/` e `ia/` marcadas «não versionada» por um defeito de barra final
corrigido depois (`ed5aeaa`: o nome normaliza-se).

**Totais (5 pares).** Tokens de entrada do Claude: 2 648 626 com pacote
contra 2 673 265 sem (−1%). Tokens de entrada do Codex: +23% com pacote,
dominados pela T13 (a ronda HUMAN) e pela T17 (variância entre runs, não
o pacote: a prompt do Codex só ganhou a lista das fontes). APPROVE à
primeira: 3/5 com pacote (T13 HUMAN; T14-2 em duas rondas), 4/5 sem
(T14-2 em duas rondas). Findings de «falta de contexto»: 0 nos dois
braços. Regressões: 0. Duração de parede: 1 420 s contra 1 433 s.

**A T13 divergiu.** Com o pacote, o Claude foi acrescentar uma propriedade a
`.agents/skills/mra-control-plane-safety/propriedades.json`, caminho
sensível: HUMAN pelo gate de governação da V0, como deve ser. Sem pacote,
APPROVE à primeira (no lote-01 original tinha levado três rondas). Um caso
não é uma tendência; fica registado.

**Leitura.** O mecanismo está validado (quatro reviews, 478 testes, o
manifesto a dizer o que o Claude recebeu), mas o critério de saída do
roadmap — tokens de entrada −30% em ≥ 10 tarefas, sem descida do APPROVE
à primeira — **não está cumprido**: em cinco pares o pacote é neutro nos
tokens (−1%), e a diferença por tarefa (de −17% a +34%) é da ordem da
variância entre dois runs iguais. A razão provável está no que o pacote
leva: o mapa (2,3 kB) e pouco mais, porque as fontes canónicas grandes não
cabem em 16 000 caracteres por fonte, e o Claude lê-as na mesma. Opções
que o registo deixa ao João: (a) integrar a V4 como está, com o critério em
aberto para a medição da V6 (≈ 20 tarefas, onde o routing da V5 muda a
prompt de qualquer forma); (b) não integrar e seguir para a V5 sem pacote,
com a branch guardada; (c) subir o limite por fonte (p. ex. 48 kB) e medir
outra vez cinco pares (≈ 1 h de runs, mais tokens na primeira ronda, ganho
incerto). A recomendação é (a): o custo do pacote é nulo, a evidência que
ele acrescenta (o manifesto, a lista na prompt do Codex) é o que a V6
precisa para medir, e a decisão de o alargar fica informada por mais
tarefas.

## A decisão do João (2026-10-06)

Opção (a): a V4 integra-se localmente em `main`, **sem** marcar o critério
quantitativo de eficácia como cumprido. Fica registado, nos termos dele:

- implementação da V4: READY, tecnicamente validada;
- hipótese de eficácia: **não demonstrada** nesta amostra;
- A/B real: 5 pares;
- tokens de entrada do Claude: −1% contra a meta de −30%;
- falta de contexto: 0 findings;
- APPROVE à primeira: 3/5 com pacote contra 4/5 sem;
- a T13 com pacote atingiu HUMAN por tocar em `propriedades.json`;
- causa provável a investigar: fontes canónicas maiores do que
  `LIMITE_POR_FONTE` = 16 kB deixam o pacote praticamente reduzido ao mapa.

Não se altera agora o `LIMITE_POR_FONTE` nem se faz nova ronda de A/B antes
da V5: a V5 muda o routing e a prompt, e otimizar a V4 antes disso mediria
e afinaria um regime transitório. A avaliação definitiva dos pacotes é da
V6, no regime final (≈ 20 tarefas reais, comparação controlada; o que medir
está no [roadmap](ROADMAP.md), fase V6). Excerto: «Escolho (a). Integra a
V4 localmente em main, mas NÃO marques o critério quantitativo de eficácia
como cumprido. […] Prossegue para V5.»

## Fecho

- **HEAD validado:** `831386e` (o código em `82426a2`); o A/B correu
  nesse código; o defeito da barra final, visto no A/B, está em `ed5aeaa`
  (um `rstrip("/")`, coberto por teste).
- **Testes:** 478 testes da ferramenta OK com `-X dev -W error` (em duas
  metades, pelo vigia de memória do Claude Code); `git diff --check` limpo.
- **Evidência:** os lotes em `<git-common-dir>/dev-supervisor/lotes/lote-v4-{A,B}/`,
  as tarefas em `tarefas/V4{A,B}-*/`, os `contexto.json` nos runs, e o
  ledger.
- **Dívida aceite:** as regras do pacote são as da skill (manuais, como o
  roadmap aceita); o lote `lote-v4-A` fica RUNNING no registo (o vigia de
  memória do Claude Code matou o processo; as tarefas correram uma a uma
  em foreground, que é o que o A/B precisava, e nunca se integram); as
  worktrees e as branches `sup/V4*` saíram depois de os runs serem
  arquivados em `v4-validacao/runs/`; a branch `v4-ab-base` fica (o código
  da V4 com os três lotes revertidos), descartável.
- **Sem push, sem PR remoto, sem deploy.**
