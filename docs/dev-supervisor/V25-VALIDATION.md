---
type: validation
project: MRA Dev Supervisor
scope: V2.5 (Parallel Task Scheduler)
status: fechada; dogfood em lotes a continuar na V3
updated: 2026-10-06
---

# MRA Dev Supervisor — validação da V2.5

A V2.5 corre um lote de tarefas independentes em paralelo ([roadmap](ROADMAP.md),
fase V2.5, acrescentada por decisão do João a 2026-10-06), sobre a V2
([registo da V2](V2-VALIDATION.md)). Este registo junta os factos verificados
antes do merge local em `main`.

## O que entrou

- **O comando.** `-Lote <pasta>` (um `.md` por tarefa), `-IdLote`,
  `-Concorrencia` (1 ou 2 nesta fase), `-Base`, `-Classe`, `-Complexa`. Os
  valores vão pelo stdin, como os da V2.
- **A decisão do paralelismo.** É do Supervisor, por regras. O perfil de uma
  tarefa são os caminhos que o texto nomeia entre crases, que existem com
  esse nome exato e passam a porta dos nomes, e os domínios que a skill
  `mra-change-impact` lhes dá, corrida na sandbox dos testes com uma pasta
  vazia como workspace, e lida como dado, só na forma inteira. Duas tarefas
  não correm juntas se partilham um caminho ou um domínio; uma corre sozinha
  se não nomeia caminhos, nomeia uma pasta inteira, um caminho sensível ou
  com cara de segredo, se a skill pede um humano, ou se a classificação
  falta ou deixa um caminho por classificar. Na dúvida, sequencial. As
  dependências ficam declaradas no estado do lote.
- **O escalonador.** Até 2 tarefas de cada vez, em fios, cada uma com o seu
  run, a sua branch, a sua worktree, o seu trinco e a sua retoma; a consola
  prefixada por tarefa. Com menos de 2 GB de memória livre, o lote passa a
  uma tarefa de cada vez e não volta a subir. O Ctrl+C chega aos runs por um
  pedido de cancelamento. Uma tarefa que acaba em HUMAN, BLOCKED ou FAILED
  não trava as outras; o mesmo `-Lote` com o mesmo `-IdLote` retoma.
- **A integração.** Sequencial, na branch `sup/lote-<id>`: fast-forward se a
  tarefa assenta na ponta, senão um commit de merge calculado na base de
  objetos (`merge-tree --write-tree`); depois de cada uma, o preflight e a
  baseline da V0 na worktree do lote, mais as suites dos ficheiros mudados.
  O candidato fica registado antes de a ref avançar (uma morte entre o
  avanço e o fim da validação retoma-se); uma validação vermelha recua a ref
  ao último validado, a única ref que o Supervisor move para trás; um
  conflito de merge, ou duas tarefas que correram juntas e tocaram os mesmos
  ficheiros, caem para o sequencial (a tarefa repete-se com `-s` por cima da
  ponta, sozinha). A worktree do lote nunca se escreve por cima de
  alterações. O merge da branch do lote em `main` é humano.
- **O ledger.** Cada run leva o id do lote; cada lote uma linha com o tempo
  de parede, o equivalente sequencial, as integradas, os conflitos e os
  fallbacks; os appends levam um trinco (dois runs acabam ao mesmo tempo).

## Reviews

| Ronda | Modelo / esforço | Veredito | Findings |
|---|---|---|---|
| r1 | GPT-6 Sol / high (sessão `01a110ca-b8cb-7301-980b-a79322d1920a`) | NOT READY | 1 BLOCKER, 9 HIGH e 1 MEDIUM, fechados em `f4c4a30` com testes: a ref avançava antes da validação; o lote nascia antes das tarefas; `lote-` nos ids; a skill fora da sandbox; os caminhos sem a porta dos nomes; a independência só pelo texto; um `{}` da skill contava; o `read-tree` por cima de alterações; a memória só adiava; o `-s` não cabia; o Ctrl+C não chegava aos fios |
| r2 | GPT-6 Sol / high (sessão `01a110f3-6539-7411-8840-3f48ceaa93d3`) | NOT READY | 8 dos 11 da r1 FECHADOS; 1 BLOCKER e 5 HIGH, fechados em `0671d25` com testes: na primeira integração a ponta ainda era None e o candidato não se retomava; a criação não adotava a branch nem a tarefa criada antes da marca; a limpeza da worktree só se via uma vez; os contratos entre domínios; o id do lote fora da branch; uma repetição falhada travava as seguintes |
| r3 | GPT-6 Sol / high (sessão `01a1111e-6441-7d22-b778-87ae20f0ee82`) | NOT READY | os 6 da r2 FECHADOS; 5 HIGH, fechados em `b083e71` com testes: a morte entre o recuo da ref e o pousar; o `-s` adotado sem proveniência; o texto da tarefa adotada; o índice fora da fotografia; `avancar_ref` para qualquer `sup/*` |
| r4 | GPT-6 Sol / high (sessão `01a11136-2a38-7712-9396-2edcbc81561d`) | NOT READY | os 5 da r3 FECHADOS; 3 HIGH mecânicos, fechados em `eb13ea1` com testes: um caminho só contava entre crases; um ficheiro ignorado que uma tarefa deixa de ignorar era escrito por cima; o texto guardado (redigido) comparado com o cru |
| r5 | GPT-6 Sol / medium (sessão `01a1119a-6100-7dd0-8484-b84f0065c92e`), só o diff da r4 | NOT READY | o 3.º da r4 FECHADO; os outros dois ABERTOS em forma mais estreita: um caminho que começa por ponto (`.agents/…`) ficava fora do perfil; o destino de um *rename* ficava fora da verificação ao pousar. Fechados em `637fb28` com testes, sem r6: são refinamentos de duas linhas de construções revistas quatro vezes, e a fase tinha a r5 como última por regra fixada à partida |

## Lotes reais

| Lote | Tarefas | Como correram | Integração | Notas |
|---|---|---|---|---|
| `lote-01` | T13 (rotas `/api/*` e a membership), T14 (testes do `reprocessar.py`) | em sequência: T13 nomeava `.agents/…` (sensível); T14 nomeava `Correio`, que no Windows casava com `correio/` | T13 READY e integrada em `sup/lote-lote-01` @ `3a5354a`, revalidada; T14 WAITING_HUMAN (o texto da tarefa descrevia mal o código: o custo grava-se, não se imprime) | 1050 s de parede para 973 s de runs; os dois achados levaram ao nome exato dos caminhos e à T14-2 |
| `lote-02` | T14-2, T15 (testes do `casos_antigos.py`), T16 (rotas `/v1/*` e o token) | em sequência: a skill na sandbox falhava ainda sem o `safe.directory` (T14-2 e T15 «sem classificação»); T16 nomeava a pasta `app/tests/` inteira | T14-2 READY (2 rondas) e integrada em `sup/lote-lote-02` @ `860be95`, revalidada; T15 WAITING_HUMAN (o texto da tarefa, outra vez); T16 WAITING_HUMAN (P1 que não desciam) | 1722 s de parede para 1652 s de runs; levou ao `safe.directory` da sandbox e ao rótulo «nomeia uma pasta inteira» |
| `lote-03` | T15-2, T17 (`lerOnboarding`), T18 (os detetores de formulários) | T15-2 e T18 ao mesmo tempo (domínios distintos: ferramentas/email vs triagem); T17 sozinha (o texto nomeava a pasta `app/` inteira) | as três READY à primeira e integradas em `sup/lote-lote-03` @ `0ec1bc9`, cada uma revalidada; 0 conflitos, 0 fallbacks | 744 s de parede para 744 s de runs: os runs em paralelo pouparam 166 s (a T18 inteira), as três revalidações sequenciais gastaram-nos; o ledger passa a separar as fases (runs, integração) |
| `v25-e2e` | duas cópias da tarefa E2E (`nucleo/taxonomia.py`), classe `validacao`, na `b083e71` | em sequência (o mesmo caminho) | a primeira READY e integrada; a segunda conflitua com a ponta, repete-se (`-s`) por cima dela e a repetição acaba HUMAN «sem alterações» (o ficheiro já lá estava): fica fora, o lote READY com 1 | o conflito, a repetição e o «fora» exercitados com agentes reais |

## O que ficou provado, e o que não

- O paralelismo real aconteceu uma vez em quatro lotes (T15-2 e T18, no
  `lote-03`): nos outros, as regras isolaram as tarefas por boas razões (um
  caminho sensível, uma pasta inteira, a skill sem `safe.directory` na
  sandbox, duas cópias da mesma tarefa). O ganho medido foi de 166 s nos
  runs, gastos pelas revalidações sequenciais: o lote demorou o mesmo que o
  sequencial. A saída da fase pede ≥ 5 lotes com ≥ 2 tarefas independentes e
  um ganho medido: fica por cumprir, e mede-se nos lotes do dogfood das
  fases seguintes (a V6 agrega).
- Zero conflitos de integração por resolver à mão; zero corrupções entre
  tarefas; zero limpezas de trinco.
- A limpeza das worktrees e das branches continua manual (a V2 entrou sem
  `--limpar`).

## Fecho

- **HEAD validado:** `637fb28` em `feat/dev-supervisor-v2.5`, integrado em
  `main` neste merge local (`--no-ff`).
- **Testes:** 423 testes da ferramenta OK com `-X dev -W error`;
  `git diff --check` limpo; os 135 testes das skills `mra-*` OK em `main`.
- **Smoke real:** 15/15 pelo wrapper no HEAD final; claude 2.1.291, codex
  0.159.3.
- **Testes de morte:** a criação do lote a meio, a morte entre o avanço da ref
  e a validação, uma tarefa bloqueada retomada pelo mesmo lote (com o run
  falso). Não houve morte real a meio de um lote: a retoma de um lote
  provou-se com o run falso (a tarefa bloqueada, a morte entre o avanço da
  ref e a validação, entre o recuo e o pousar, a criação a meio).
- **Evidência:** `<git-common-dir>/dev-supervisor/v25-validacao/` (os runs
  das tarefas e das integrações, a consola de cada lote).
- **Dívida aceite:**
  - as dependências vêm dos caminhos do texto e dos domínios da skill, sem
    análise semântica; a prova fecha-se depois, pelos ficheiros tocados;
  - o limite de concorrência fica em 2 até a V6 ter dados;
  - a medição do ganho face ao sequencial depende da máquina: com menos de
    2 GB livres, o lote corre uma tarefa de cada vez.
- **Sem push, sem PR remoto, sem deploy.**
