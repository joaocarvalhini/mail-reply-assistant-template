---
type: validation
project: MRA Dev Supervisor
scope: V5 (Selective Planner + Deterministic Routing)
status: VALIDADO (os gates por classificar pelo João)
updated: 2026-10-06
---

# MRA Dev Supervisor — validação da V5

A V5 escolhe o caminho de cada tarefa por uma tabela em código e põe um
Planner (Opus, só leitura) antes do implementador quando a rota o pede
([roadmap](ROADMAP.md), fase V5), sobre a V4 ([registo](V4-VALIDATION.md)).
Este registo junta os factos verificados antes do merge local em `main`.

## O que entrou

- **A tabela de routing.** Em código, determinística: a classe declarada no
  intake (`--rota`/`-Rota`: trivial, normal (omissão), ambigua, arquitetura,
  seguranca; `--complexa` declara ambigua) e os sinais do perfil da tarefa
  (o da V2.5, pela skill `mra-change-impact`), que só sobem a rota: risco
  crítico → seguranca; caminho sensível provável ou humano pedido pela
  skill → arquitetura. A rota efetiva e o porquê ficam no run, no relatório
  e no ledger (`rota`).
- **O Planner.** Opus, só `Read`/`Grep`/`Glob` (as escritas negadas nas
  definições), uma sessão nova com a tarefa, o pacote de contexto da V4 e
  as respostas humanas; auditado como o implementador (perfil, protocolo,
  autenticação) e ainda pelo Git e por uma fotografia da árvore antes e
  depois. O contrato `mra-plano/1` lê-se do último bloco JSON da mensagem
  final e valida-se fechado (chaves exatas no topo e nos objetos aninhados,
  vocabulários, tipos, tamanhos, caminhos pela porta dos nomes; PLAN_READY
  sem decisões por tomar e com plano e critérios). A fase é `PLANNING` no
  journal e no checkpoint; um Planner interrompido repete-se, com a
  auditoria do stream cortado no seu perfil e a árvore intacta.
- **O plano como dado.** Para o implementador (secção «Plano do Planner»,
  entre `<<<` e `>>>`, nunca por cima do AGENTS.md) e para o Codex (secção
  «Plano e critérios de aceitação», a verificar um a um; a tarefa e o
  AGENTS.md mandam sobre os critérios). O implementador é sempre o Sonnet
  (a tabela); Opus só no Planner (`--modelo-claude` fica como exceção
  manual de um run direto).
- **Os gates.** `HUMAN_DECISION_REQUIRED` pára o run com as perguntas do
  Planner; nas rotas arquitetura e seguranca, um `PLAN_READY` espera a
  aprovação humana. `--responder <id> --resposta "…"` leva a resposta à
  tarefa (pela fronteira) e corre o run seguinte com ela como dado;
  `APROVADO` a um plano por aprovar fixa-o (`plano.json` na tarefa) e o
  Planner não volta a correr. Só sobre uma árvore limpa.
- **A escalada.** Na rota normal, um `BLOQUEADO: ambíguo` do implementador
  (requisitos ambíguos; um `BLOQUEADO: decisão` fica humano) escala uma vez
  ao Planner (uma sessão nova com a tarefa e o plano); se voltar a
  bloquear, é humano. Trivial não escala. Nenhum Planner em trivial ou
  normal sem a escalada registada (`planner.escalada` no ledger).

## Reviews

| Ronda | Modelo / esforço | Veredito | Findings |
|---|---|---|---|
| r1 | GPT-6 Sol / medium (sessão `01a112b9-1c96-7292-9664-4acc18574bf4`) | NOT READY | 4 HIGH (a auditoria de um PLANNING interrompido usava o perfil do implementador; os sinais do routing liam-se do texto do motivo e o crítico perdia; PLAN_READY com decisões por tomar passava; `--complexa` escolhia o Opus fora do routing), 1 MEDIUM (objetos aninhados abertos, opções sem limite) → `f0407ca`, `adc9749` |
| r2 | GPT-6 Sol / medium (sessão `01a112d0-6595-7142-b75c-9aa0792129c5`) | NOT READY | 1 HIGH (`--ficheiro-plano` aceitava HUMAN_DECISION_REQUIRED), 1 MEDIUM (a retoma não repunha o modelo do plano), 1 LOW (topo do contrato aberto) → `7ce81cc` |
| r3 | GPT-6 Sol / medium (sessão `01a112e0-4d02-72d0-801b-9633dbe76856`) | NOT READY | 1 HIGH (a prompt do reviewer mandava tratar cada critério não cumprido como P1, sem ressalvar critérios fora da tarefa ou contra a política), 1 LOW (caminhos do contrato sem validação de relativo) → `7158d8e` |
| r4 | GPT-6 Sol / medium (sessão `01a112e6-3864-7bf0-8f30-064ed9f62f2c`) | NOT READY | 2 HIGH (o plano escolhia o Opus para o implementador, fora da tabela; qualquer `BLOQUEADO:` escalava, mesmo uma decisão humana) → `9df8188` |
| r5 | GPT-6 Sol / medium (sessão `01a112f0-407e-7740-af45-af6ee0355576`) | NOT READY | 2 HIGH (a retoma de um PLANNING por escalada não verificava a árvore; «APROVADO? Não…» aprovava) → `4b6a772` |
| r6 | GPT-6 Sol / medium (sessão `01a11308-95b9-7103-a0a4-e7e5ed344342`) | READY TO MERGE | 2 LOW (o dry-run não aplicava o `--complexa` à rota; o README dizia «comece por APROVADO») → `4c3057e` |

O routing foi `medium`: a V5 não escreve no Git; muda quem corre antes do
implementador e o que ele recebe, e o risco está no Planner poder escrever
ou no contrato trazer instruções.

## As tarefas reais

Cinco textos reais, os mais difíceis do dogfood da V2.5 (os que tinham
acabado em HUMAN ou rejeitados, mais um trivial de controlo), correndo de
novo sobre a branch descartável `v5-dogfood-base` (o código da V5 com os
três merges dos lotes revertidos: `main` já tem os testes que pedem),
classe `validacao`, uma de cada vez em foreground. A rota declarada no
intake foi `trivial` para a T17, `ambigua` para a T14, a T15 e a T16, e
`normal` para a T13 (para ver o sinal subir).

| tarefa | run | rota (declarada → efetiva) | Planner | decisão | rondas | Claude entrada | duração (s) | motivo humano |
|---|---|---|---|---|---|---|---|---|
| V5-T17 | 20261006T202152Z | trivial → trivial | — | APPROVE | 1 | 101140 | 195.1 |  |
| V5-T16 | 20261006T202722Z | ambigua → seguranca | rota: PLAN_READY | HUMAN | 0 | 528673 | 382.4 | plano-por-aprovar |
| V5-T16b | 20261006T203820Z | ambigua → seguranca | rota: PLAN_READY | HUMAN | 0 | 461533 | 231.9 | plano-por-aprovar |
| V5-T16b | 20261006T204233Z | ambigua → seguranca | aprovado pelo humano | APPROVE | 1 | 460211 | 312.6 |  |
| V5-T13 | 20261006T204859Z | normal → seguranca | rota: PLAN_READY | HUMAN | 0 | 445764 | 355.0 | plano-por-aprovar |
| V5-T13 | 20261006T205510Z | normal → seguranca | aprovado pelo humano | HUMAN | 1 | 1002657 | 375.7 | caminhos-sensiveis |
| V5-T14 | 20261006T210455Z | ambigua → ambigua | rota: PLAN_READY | HUMAN | 2 | 1426816 | 537.4 | codex |
| V5-T15 | 20261006T211413Z | ambigua → ambigua | rota: PLAN_READY | APPROVE | 1 | 845247 | 425.3 |  |

- **V5-T17 (trivial).** Sem Planner, APPROVE à primeira em 3m15s: o
  mesmo que na V2.5. 0 Planner em rotas triviais ou normais sem escalada.
- **V5-T16b (ambigua → seguranca pelo risco crítico).** Na V2.5 a T16
  foi rejeitada ao fim de três rondas (P1 que não desciam). Com o Planner
  (Opus, 2m58s, 24 turnos: um plano de 12 passos com os estados esperados
  por rota), o plano aprovado pelo humano e o implementador Sonnet, APPROVE
  à primeira em 5m12s. A V5-T16 (o mesmo texto, antes das correções da r4)
  tinha chegado ao mesmo gate de aprovação e foi cancelada para a evidência
  ficar no código final; o seu run do Planner está arquivado.
- **V5-T13 (normal → seguranca pelo risco crítico).** O sinal subiu a rota
  sem a declarar; o plano aprovado; o implementador tocou em
  `propriedades.json` (a tarefa permitia-o), e o gate de caminhos sensíveis
  da V0 ficou: HUMAN, com um REVISE do Codex (um P1 real sobre a deteção de
  rotas novas). O mesmo desfecho da V4 (A) e um gate genuíno de governação.
- **V5-T14 (ambigua).** O texto original afirmava que o `finally` imprime
  o custo (o código grava-o no registo). O Planner planeou à volta (o
  critério 12 verifica o custo gravado), o implementador seguiu-o, e o
  Codex levou a divergência a decisão humana na segunda ronda, com a
  pergunta exata. O mesmo gate genuíno da V2.5, agora com a pergunta
  formulada.
- **V5-T15 (ambigua).** O texto original (que na V2.5 deu HUMAN pela
  afirmação errada «um par por mensagem respondida») passou pelo Planner,
  que fixou «o comportamento atual»: APPROVE à primeira em 7m05s.

**Contra o critério de saída.** Cinco tarefas complexas (quatro, mais a
trivial de controlo). Rondas: nunca piores do que no planeamento manual
(T16: 3 → 1; T15: HUMAN → 1; T14: HUMAN → HUMAN com pergunta; T13: igual).
Gates humanos: 5 (dois planos por aprovar, um caminho sensível, um HUMAN do
Codex, um com o Planner que é a aprovação da T13); a classificação
«necessário/desnecessário» é do João, por `--anotar`, e fica em aberto
neste registo (os dois planos aprovados sem reservas são candidatos a
«desnecessário», o que informa a V6 sobre quando a aprovação do plano
acrescenta valor). 0 Planner em rotas triviais ou normais sem escalada; a
escalada por «BLOQUEADO: ambíguo» não ocorreu em nenhuma tarefa real (está
provada só pelos testes com os agentes falsos). Tokens de entrada do
Claude: o Planner custa 0,4–0,5 M por tarefa (24 turnos de leitura), que a
T16b e a T15 recuperaram em rondas poupadas; a V6 mede isto com mais
tarefas.

## Fecho

- **HEAD validado:** `4c3057e`.
- **Testes:** 538 testes da ferramenta OK com `-X dev -W error` (em duas
  metades); `git diff --check` limpo.
- **Evidência:** as tarefas `V5-*` em `<git-common-dir>/dev-supervisor/tarefas/`,
  os runs arquivados em `v5-validacao/runs/`, e o ledger (`rota`, `planner`).
- **Dívida aceite:** a classe é declarada pelo João no intake (não conta
  como intervenção, como o roadmap aceita); a tabela e os esforços
  recalibram-se na V6 com dados.
- **Sem push, sem PR remoto, sem deploy.**
