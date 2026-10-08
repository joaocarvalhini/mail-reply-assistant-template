# MRA Dev Supervisor (V1)

Ferramenta interna de desenvolvimento: tira o transporte manual entre Claude
Code, testes, Git e Codex. Não é produto e nunca chega a um servidor (o
`deploy/enviar.sh` envia uma allowlist que não inclui `tools/`).

Fases, princípios e gates: o [roadmap do Dev Supervisor](../docs/dev-supervisor/ROADMAP.md),
canónico. O que a V0 garante e não promete, e a fronteira de confiança por
onde passa tudo o que vai para disco, consola e agentes:
[THREAT-MODEL.md](../docs/dev-supervisor/THREAT-MODEL.md). A validação de
fecho da V0, baseline do V0.5:
[V0-VALIDATION.md](../docs/dev-supervisor/V0-VALIDATION.md).

Em rondas (V1), dentro de limites:

```
preflight → testes de baseline (1×) → Claude Code → guardas → testes
          → falhas novas? → de volta ao Claude, sem gastar o Codex
          → Codex read-only → APPROVE (fim) / HUMAN (fim)
          → REVISE → os findings voltam ao Claude → testes → Codex …
          → relatório, journal e ledger
```

Nada é commitado, enviado, integrado ou publicado. As alterações do Claude
ficam na árvore de trabalho e a decisão de integrar é sempre humana.

## Uso

A partir de uma **worktree dedicada** do Mail Reply Assistant, numa branch de
trabalho e com a árvore limpa. O supervisor supervisiona sempre a worktree
onde esta cópia de `tools/` vive:

```powershell
.\tools\dev-supervisor.ps1 "Descrição da tarefa"
.\tools\dev-supervisor.ps1 -FicheiroTarefa .\tarefa.md
.\tools\dev-supervisor.ps1 "Descrição da tarefa" -DryRun     # preflight e comandos, sem agentes nem testes
.\tools\dev-supervisor.ps1 "Descrição da tarefa" -Complexa   # Claude com Opus
.\tools\dev-supervisor.ps1 -Smoke                            # depois de atualizar um CLI
```

Opções: `-ModeloClaude`, `-EsforcoClaude`, `-ModeloCodex`, `-EsforcoCodex`
(por omissão pela rota desde a decisão pós-V6: `medium` numa tarefa trivial,
`high` nas outras), `-TimeoutClaude` (segundos), `-ComPacote` (o pacote de
contexto da V4, desligado por omissão desde a mesma decisão). Fora do
Windows, ou para as restantes opções: `python tools/dev_supervisor.py --help`.

O wrapper entrega a tarefa e as opções ao Python pelo stdin do processo,
num objeto JSON, em memória e em UTF-8 (`--argumentos-stdin`): nunca num
ficheiro temporário nem na linha de comando, que só leva interruptores
fixos.
Lê os argumentos ele próprio, sem `param()`, dentro de um `try` com mensagens
fixas: nenhum erro, do script ou do PowerShell, mostra um valor recebido. Não
usa um pipe do PowerShell (`$t | & python …`): com ele, o PowerShell matava o
Python ao primeiro Ctrl+C, a meio da limpeza; assim espera por ela.

Modelos por omissão: Claude **Sonnet**, esforço high; Opus só por routing
(V5: o Planner das rotas `ambigua`, `arquitetura` e `seguranca`; o
implementador é sempre o Sonnet; `-Complexa` declara a rota `ambigua`) ou, num run direto, com `-ModeloClaude opus`. Codex **gpt-6-sol**,
esforço high.

| Saída | Significado |
|---|---|
| 0 | APPROVE: o reviewer aprovou e o supervisor não impôs nada |
| 10 | REVISE: já não acaba um run (V1): os findings e as falhas novas voltam ao Claude, e o que não convergir é HUMAN |
| 20 | HUMAN: decisão humana necessária (ver o relatório) |
| 30 | ABORT: o preflight ou a baseline falharam; nenhum agente correu |
| 130 | Cancelado (Ctrl+C); as alterações ficam onde estão |

APPROVE é a opinião do reviewer mais as guardas, não uma autorização de merge.

## O ciclo (V1)

Uma tarefa corre em rondas, no mesmo processo, sobre a mesma base e com a
baseline corrida uma vez. Cada ronda tem as guardas, os testes e a review da
V0, sobre o diff da tarefa inteira (base → árvore):

- **Falhas novas nos testes** voltam ao Claude com os nomes e o fim dos logs
  (já sanitizados), sem chamar o Codex; no máximo 2 correções por ronda. Se
  persistirem, a decisão é humana.
- **REVISE:** os findings validados voltam ao Claude como dados delimitados,
  numerados (`F1 [P2] ficheiro:linha — título: detalhe`), na mesma sessão
  (`--resume`, com as mesmas flags restritas: o perfil e o protocolo
  verificam-se outra vez no stream, e o smoke prova a retoma). O Claude
  responde a cada um com `F<n>: CORRIGIDO` ou `F<n>: CONTESTADO — razão`.
- **Cada review é uma sessão nova do Codex**, com o diff inteiro, o histórico
  das reviews anteriores (findings e respostas) e as duas árvores para ver o
  que mudou. Um diff que tira ou desativa testes que já existiam leva um
  alerta explícito.
- **Limites** (roadmap V1, constantes no código): 2 revisões (3 reviews), 2
  correções de testes por ronda, 6 invocações do Claude e 120 min por tarefa.
- **Paragem antecipada, sempre HUMAN:** um P0; o mesmo finding (ficheiro,
  título normalizado e severidade) em duas reviews seguidas; um finding
  contestado que o reviewer mantém (não há segunda discussão); os P0/P1 que
  não descem entre rondas; qualquer limite.
- **Journal** em `<run>/journal.jsonl`, só acrescentado e pela fronteira: os
  estados do roadmap (PREPARING, IMPLEMENTING, TESTING, REVIEWING, REVISING,
  READY, WAITING_HUMAN, BLOCKED, FAILED, CANCELLED), escritos antes de cada
  transição. A retoma de um run interrompido é do V2.

O relatório e o `run.json` trazem as rondas; o ledger, as rondas, as revisões
e as invocações e os tokens somados.

## Uma tarefa, um comando (V2)

A partir de um checkout do projeto (o de `main`, por exemplo):

```powershell
.\tools\dev-supervisor.ps1 -Criar "Descrição" [-Classe bug] [-IdTarefa T12] [-Base main] [-Complexa]
.\tools\dev-supervisor.ps1 -Estado
.\tools\dev-supervisor.ps1 -Retomar T12     # CREATED, INTERRUPTED ou BLOCKED
.\tools\dev-supervisor.ps1 -Cancelar T12    # uma tarefa que não esteja a correr
```

O Supervisor:

1. cria a branch `sup/<id>` a partir da base;
2. cria uma worktree dedicada ao lado do checkout principal (`MRA-sup-<id>`);
3. corre lá a V1, com a cópia do Supervisor dessa worktree e as mesmas
   guardas;
4. decide o estado da tarefa (roadmap §4).

Os estados:

- **READY:** o Codex deu APPROVE. A branch da tarefa ganha um commit único e
  local, exatamente da árvore que o Codex reviu (`commit-tree` e
  `update-ref`, sem hooks). Se a worktree mudou depois da review, nada se
  commita e a tarefa fica WAITING_HUMAN.
- **WAITING_HUMAN:** é preciso uma decisão humana.
- **BLOCKED:** falta uma precondição externa (a quota da subscrição, a
  baseline, a autenticação, a sandbox, um trinco). Retoma-se com `-Retomar`.
- **INTERRUPTED:** o processo morreu. A operação seguinte deteta-o, e
  `-Retomar` retoma o run no último passo confirmado (ver «A retoma»).
- **FAILED** e **CANCELLED**.

Com `-Criar`, das escolhas do run só vale o `-Complexa` (o Claude com Opus),
que fica guardado com a tarefa e vale também nas retomas.

A integração é tua:

1. `git merge --no-ff sup/<id>`;
2. `--anotar <id> --desfecho integrado`, que fecha a tarefa (INTEGRATED) se
   ela estiver READY e o commit revisto já estiver em `main`; senão, recusa
   sem escrever nada. Com `--desfecho rejeitado`, a tarefa fica REJECTED.

Corre uma tarefa de cada vez, com um trinco global no git-dir comum. O
estado, o texto e o journal de cada tarefa ficam em
`<git-dir comum>/dev-supervisor/tarefas/<id>/`.

**A limpeza (`-Limpar`).** Depois de anotar o desfecho de uma tarefa
(`-Anotar`), ou de a cancelar, o `--limpar <id>` tira a worktree e a branch
sem perder nada:

```powershell
.\tools\dev-supervisor.ps1 -Limpar T12
```

A ordem fecha as duas janelas que a sexta review da V2 tinha apontado: a
worktree muda primeiro de nome para `MRA-sup-<id>.a-sair` (um rename
atómico; uma pasta em uso não se deixa mover e a limpeza recusa), e só com
esse nome, que nenhum agente nem editor conhece, se verifica e sai — a
evidência dos runs copia-se para `tarefas/<id>/runs/`; um ficheiro alterado
ou novo recusa, e a pasta volta ao nome antigo intacta; os ignorados (um
`.env`, uma base, um log) mudam-se para uma pasta que o Supervisor cria na
hora (`MRA-sup-<id>.guardados`, ou `.guardados-<hora>` se essa já existir:
nunca entra numa pasta que já existia, e nada se substitui), com o mesmo
caminho relativo, sem nenhum nome na consola nem no registo; só o bytecode
do Python fica para trás; depois a pasta sai pelo próprio Supervisor, não
pelo `git worktree remove` (que apaga recursivamente o que tenha aparecido
depois da sua verificação): o bytecode, cada ficheiro do commit conferido
com o blob do índice mesmo antes de sair, as pastas com `rmdir`, que não é
recursivo, e o `.git` em último — o que apareça entretanto fica, a limpeza
para com a pasta em `.a-sair` (ainda uma worktree ligada, só com o que não
estava no commit), e a seguinte recusa até olhares: tira o que é teu e
apaga a pasta, ou muda-lhe o nome de volta e repõe os ficheiros do commit
com `git checkout -- .` e volta a limpar. O registo da worktree no git-dir
comum (`worktrees/<nome>/`) sai da mesma maneira, ficheiro a ficheiro, e a
evidência dos runs só com a cópia arquivada na tarefa igual byte a byte
(o que apareça depois do arquivo fica, e a limpeza seguinte arquiva-o). A
branch sai com `git update-ref --no-deref -d`
com a ponta esperada (o commit da tarefa, ou a base): um commit alheio por
cima recusa e a ref fica; uma tarefa INTEGRATED exige a ponta em `main`. Só
tarefas fechadas (INTEGRATED, REJECTED, CANCELLED), com o trinco da tarefa
na mão; idempotente (a tarefa fica marcada `limpa`); o ledger e o registo
não se tocam. O que fica para ti: o que a limpeza recusou, e a pasta
`.guardados` quando existe.

## Um lote de tarefas em paralelo (V2.5)

```powershell
.\tools\dev-supervisor.ps1 -Lote .\tarefas [-IdLote L01] [-Concorrencia 2] [-Base main] [-Classe bug]
# por omissão -Concorrencia 1 (sequencial, decisão pós-V6); 2 só a pedido
```

A pasta tem um ficheiro `.md` por tarefa; o nome do ficheiro é o id da
tarefa. O Supervisor:

1. cria cada tarefa como na V2 (a branch `sup/<id>`, a worktree, o estado)
   e a branch do lote, `sup/lote-<id>`, com a sua worktree
   (`MRA-sup-lote-<id>`);
2. decide o que pode correr ao mesmo tempo. O perfil de cada tarefa são os
   caminhos que o texto nomeia (entre crases, ou soltos com cara de caminho)
   e que existem no repositório com esse nome exato, e os domínios que a skill `mra-change-impact` lhes
   dá (a skill corre na sandbox dos testes, numa pasta vazia). Duas tarefas
   não correm juntas se tocam o mesmo caminho ou o mesmo domínio. Uma
   tarefa corre sozinha se não nomeia caminhos, nomeia um caminho sensível
   ou com cara de segredo, a skill pede um humano, a classificação falta ou
   deixa um caminho por classificar, ou se a skill lhe dá risco `critical`
   (autorização, contratos). Na dúvida, sequencial. As dependências ficam
   declaradas no estado do lote e na consola. Os ids das tarefas têm até 61
   caracteres e nunca começam por `lote-`; o do lote tem até 59;
3. corre as tarefas, até `-Concorrencia` de cada vez (1 ou 2 nesta fase),
   cada uma com o seu run, a sua branch e a sua retoma, com a consola
   prefixada por tarefa. Com menos de 2 GB de memória livre, o lote passa a
   uma tarefa de cada vez e não volta a subir. Um Ctrl+C pára os runs a
   correr (ficam CANCELLED) e o lote. Uma tarefa que acabe em HUMAN, BLOCKED
   ou FAILED não trava as outras;
4. integra as READY, por ordem, uma de cada vez, na branch do lote: por
   fast-forward se a tarefa assenta na ponta, senão por um commit de merge
   calculado na base de objetos (`merge-tree`). Depois de cada uma, revalida
   (o preflight e a baseline da V0 na worktree do lote, mais as suites dos
   ficheiros que a tarefa mudou). Se a validação chumba, a branch do lote
   recua ao último commit validado e o lote espera um humano; a branch da
   tarefa fica intacta. Um conflito de merge cai para o sequencial: a mesma
   tarefa repete-se com o sufixo `-s`, a partir da ponta, sozinha. O mesmo
   acontece a uma tarefa que correu ao mesmo tempo que outra e tocou nos
   mesmos ficheiros, mesmo que o merge fosse limpo: trabalho em paralelo só
   se funde quando os ficheiros foram distintos. Uma tarefa que não integra
   (a repetição não chegou a READY, a validação chumbou) fica fora, para
   ti, e as seguintes continuam. A worktree do lote nunca se escreve por
   cima de alterações que lá estejam, em disco ou só no índice, a qualquer
   momento;
5. acaba READY (a branch do lote pronta para `git merge --no-ff
   sup/lote-<id>`, e cada tarefa anota-se com `--anotar`), BLOCKED (uma
   tarefa ainda se retoma: o mesmo `-Lote` com o mesmo `-IdLote` retoma-a e
   integra-a) ou WAITING_HUMAN.

O ledger ganha uma linha por lote (tipo `lote`): o tempo de parede, o
equivalente sequencial (a soma dos runs), as tarefas, as integradas, os
conflitos declarados e os fallbacks; cada run leva o id do lote. É daí que
a V6 mede o ganho do paralelismo.

## O PR pronto (V3)

Quando uma tarefa chega a READY, o Supervisor guarda a evidência do run
aprovado na pasta da tarefa (`<git-dir comum>/dev-supervisor/tarefas/<id>/runs/<run>/`:
o `run.json`, o relatório e os diffstats de todas as rondas), onde sobrevive à limpeza da
worktree, e escreve o `PR.md` da tarefa ao lado: o título (a primeira linha
da tarefa, sem nada que uma shell expanda), o que se pediu, o que muda (os
ficheiros e o diffstat da última ronda, a que o reviewer aprovou), os testes
que o Supervisor correu e o que o reviewer disse deles, as decisões nos gates
(o journal), a review com os findings de cada ronda e as respostas do
implementador, os riscos residuais (os alertas, os findings contestados e o
que a ronda seguinte lhes disse) e a
checklist da integração. Um lote tem o seu `PR.md` em `lotes/<id>/`, com a
lista das tarefas, integradas ou fora, e o PR de cada uma quando existe (o da
repetição `<id>-s`, se foi ela que entrou). Tudo afirma só o que o journal e o
run registam.

```powershell
.\tools\dev-supervisor.ps1 -Pr T12      # gera outra vez, de uma tarefa READY ou INTEGRATED
```

O envio é teu: o comando `gh pr create … --body-file` fica escrito no fim do
`PR.md`, e o Supervisor nunca o corre (um PR remoto não está autorizado).

## O pacote de contexto (V4)

**Desligado por omissão desde a decisão pós-V6** (A/B da V4 −1% de tokens
contra a meta de −30%; replays da V6 +10% de tokens de entrada com pacote; 0
findings de contexto em falta; APPROVE à primeira igual): liga-se com
`-ComPacote`, para replays e experiências, e a infraestrutura fica inteira.
Com ele, além do `AGENTS.md` (sempre inteiro, noutra secção da prompt), o
Claude recebe na primeira ronda um pacote montado pelo Supervisor: o mapa do
projeto (`docs/project-memory/README.md`) e as fontes do Nível 2 que a skill
`mra-change-impact` liga aos caminhos que a tarefa nomeia (o `contexto` da
classificação, a mesma que decide o paralelismo dos lotes), mais os testes
dirigidos que a skill aponta. O pacote tem um orçamento (40 000 caracteres
no total, cabeçalhos e listagens incluídos; 16 000 por fonte): uma fonte que
não cabe fica só listada, uma pasta fica nomeada, uma que passe por um
symlink, não esteja versionada ou tenha cara de segredo não se lê (só
ficheiros reais e versionados do repositório), o orçamento conta o texto já
redigido, e o conteúdo de `lojas/`, do `inbox/` e dos work logs nunca entra
(fica dito que ficou fora). É um ponto de partida, não um teto: o Claude
continua a ler o repositório. O manifesto do pacote fica na evidência
(`contexto.json`: cada fonte e o seu estado — incluída, listada, pasta,
fora, em falta, symlink, ilegível ou sem espaço —, o orçamento e o usado), no
checkpoint da retoma, no ledger (`contexto`: fontes, bytes, fora e a lista)
e na prompt do Codex, que sabe o
que o implementador recebeu e diz «falta de contexto» num finding que venha
de contexto canónico que devia ter ido.

```powershell
.\tools\dev-supervisor.ps1 -Tarefa "..." -ComPacote   # com pacote (a omissão é sem)
.\tools\dev-supervisor.ps1 -Criar "..." -ComPacote     # fica com a tarefa (retomas, lotes, repetições)
```

As rondas seguintes retomam a sessão do Claude, que já tem o pacote; uma
retoma (V2) lê o manifesto do checkpoint. O mapa e as regras da skill são
caminhos sensíveis: mudá-los é governação e dá HUMAN.

## O routing e o Planner (V5)

A rota de uma tarefa decide-se por uma tabela em código, determinística, a
partir da classe declarada no intake (`-Rota trivial|normal|ambigua|arquitetura|seguranca`;
por omissão `normal`) e dos sinais da classificação da skill
`mra-change-impact` sobre os caminhos que o texto nomeia, que só sobem a
rota, nunca a descem: um caminho sensível provável ou um humano pedido pela
skill sobem a `arquitetura`; um risco crítico sobe a `seguranca`.

| Rota | Caminho |
|---|---|
| trivial | Sonnet → testes → Codex; um BLOQUEADO é logo humano |
| normal (omissão) | Sonnet → testes → Codex, com o ciclo da V1; um «BLOQUEADO: ambíguo» (requisitos ambíguos) escala uma vez ao Planner, e se voltar a bloquear é humano; um «BLOQUEADO: decisão» é logo humano |
| ambigua | Planner → Sonnet → testes → Codex |
| arquitetura, seguranca | Planner → o humano aprova o plano (só se declarou a rota; subida pelos sinais, o plano segue sem aprovação e o run pára no fim, com o diff na mão — decisão de 2026-10-07) → Sonnet → testes → Codex |

O Planner é o Opus, só com `Read`, `Grep` e `Glob` (as escritas negadas nas
definições e fora do `--tools`), numa sessão nova, com a tarefa, o pacote de
contexto e as respostas humanas já dadas; o run audita-o como ao
implementador (perfil, protocolo, autenticação) e ainda verifica que não
tocou no Git nem na árvore. A mensagem final acaba num bloco JSON com o
contrato `mra-plano/1` (problema, contexto usado, opções, recomendação,
riscos, decisões humanas, plano, critérios de aceitação, âmbito,
implementador, nível de review), validado fechado; um plano fora do
contrato é decisão humana. `PLAN_READY` segue para o implementador, que
recebe o plano como dado (nunca por cima do AGENTS.md), e o Codex recebe
os critérios de aceitação para os verificar um a um.
`HUMAN_DECISION_REQUIRED` pára o run com as perguntas do Planner no
relatório. A recomendação do plano para o implementador (`implementador`)
fica registada para a V6; o implementador é sempre o Sonnet. A fase fica no journal (`PLANNING`), no checkpoint (um Planner
interrompido repete-se) e na evidência (`plano.json`, `plano.md`,
`claude-*-planner.*`); o ledger leva `rota` e `planner`.

```powershell
.\tools\dev-supervisor.ps1 -Criar "..." -Rota ambigua          # a rota fica com a tarefa
.\tools\dev-supervisor.ps1 -Responder T21 -Resposta "Na raiz."  # responde e o run continua
.\tools\dev-supervisor.ps1 -Responder T22 -Resposta "APROVADO"  # aprova o plano por aprovar
```

`-Responder` serve uma tarefa WAITING_HUMAN cuja worktree está limpa (uma
pergunta do Planner, um plano por aprovar): a resposta fica com a tarefa
(`resposta-<n>.md`, `respostas.md`, pela fronteira) e vai ao run seguinte
como dado. A um plano por aprovar, uma resposta cuja primeira linha seja só
`APROVADO` (o resto nas linhas seguintes) fixa o plano do run na tarefa
(`plano.json`), e o Planner não volta a correr; qualquer outra resposta
(«APROVADO, mas…», «APROVADO? Não…») volta a planear com ela. Um BLOQUEADO do
implementador que deixou alterações na árvore continua a ser decisão manual.

## O relatório e o replay (V6)

```powershell
.\tools\dev-supervisor.ps1 -Relatorio [-Janela 20]        # o relatório agregado do ledger
.\tools\dev-supervisor.ps1 -Replay T15 -QuotaReplay 5 [-SemPacote | -ComPacote] [-Rota normal -RotaDeclarada] [-Agora]
```

O relatório mede a definição de sucesso do roadmap (§15) sobre a janela das
últimas tarefas entregues (anotadas com `-Anotar`), as métricas do §3 em
todas as tarefas medidas, e cada camada contra os seus dados: os pacotes da
V4 (com e sem, composição), os lotes da V2.5 (parede contra sequencial, o
ganho), as rotas e o Planner da V5 (Planner fora do routing, subidas de rota,
o implementador fora do Sonnet), os replays contra os originais, e no fim as
propostas de política (`MAX_REVISOES`, o routing por classe, o esforço do
Codex) com os números à frente, que só se aplicam com uma decisão registada
(roadmap §16). Só números, nomes e códigos: nenhum texto de nenhuma fonte.
Fica também em `<git-dir comum>/dev-supervisor/relatorios/<data>.md`, pela
fronteira. Os runs de validação e os replays ficam fora das métricas.

O replay corre em sombra uma tarefa passada: a base original (o commit em
que a tarefa correu, que tem de existir) com as pastas `tools/`, `.agents/` e
`.claude/` de agora por cima (um commit filho da base, sem ref até a branch
nascer: é o regime final que se mede, e o Supervisor que corre é o que se
lançou), o mesmo texto, outra configuração (sem ou com pacote, outra rota),
numa tarefa nova `R<n>-<id>` de classe `replay` na branch `sup/R<n>-<id>` —
a tarefa original e a sua branch não se tocam, `main` também não, e a
limpeza é manual como a de qualquer tarefa. Precisa de uma quota explícita
(`-QuotaReplay N`: runs de replay por dia; cada run reserva a sua unidade
em `<git-dir comum>/dev-supervisor/replays.jsonl`, sob trinco, antes de
qualquer agente, e uma retoma ou uma repetição gastam outra) e corre fora
das horas de trabalho (09–18h), ou com `-Agora`; a quota e o horário ficam
com a tarefa (os da linha de comando de um run não contam), verificam-se
outra vez no run e numa retoma, e o horário volta a verificar-se sempre
que um agente arranca. A worktree de um replay só corre como esse replay,
com o texto registado, na base guardada. O relatório põe cada replay ao
lado do original.

## Guardas

O preflight falha fechado (saída 30) quando:

- a raiz não tem os marcadores do Mail Reply Assistant, ou é o checkout
  principal e não uma worktree ligada;
- a branch é `main`, `master` ou `deploy/*`, ou o HEAD está destacado;
- a árvore não está limpa, há um merge/rebase/cherry-pick a meio, ou outro run
  tem o trinco da worktree (um trinco cujo processo já não existe, deixado por
  um run que morreu, sai sozinho com um alerta; um que não se prove órfão,
  com um pid vivo ou ilegível, ou que outro run ainda tenha aberto, continua
  a abortar);
- há ficheiros sensíveis na worktree, versionados, novos ou ignorados, a
  qualquer profundidade (menos dentro de `node_modules/`, `.venv/` e
  `__pycache__/`): `.env`, `.env.*` (menos `.env.example`), `.dev.vars`,
  `frota.toml`, chaves privadas, bases de dados, casos reais de clientes,
  `env/`, `logs/`, `backups/`, `entregas/`, `eval/`, `.wrangler/` (a lista do
  próprio `.gitignore`); nomes e pastas comparam-se sem distinguir maiúsculas
  (`.ENV` é o `.env` no Windows), tal como os caminhos protegidos do diff;
- o `claude` não está na subscrição claude.ai ou o `codex` não tem sessão ChatGPT;
- a sandbox dos testes não isola (ver abaixo), a baseline não está verde ou
  deixou ficheiros sensíveis (em `estado/`, por exemplo, que o Claude leria);
- o supervisor é lançado de dentro de outro run.

Durante o run:

- **Ambiente dos filhos** (Claude, Codex, testes): o de quem chamou, menos as
  variáveis de faturação, tudo com nome de credencial (KEY, TOKEN, SECRET,
  PASSWORD, AUTH, CREDENTIAL, COOKIE), `GIT_ASKPASS`/`SSH_ASKPASS`/`GIT_SSH*`,
  a configuração git por ambiente, os seletores de repositório do git
  (`GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE`, `GIT_COMMON_DIR`,
  `GIT_OBJECT_DIRECTORY`, `GIT_ALTERNATE_OBJECT_DIRECTORIES`,
  `GIT_NAMESPACE`) e a sessão do agente que lançou o supervisor
  (`CLAUDECODE`, `CLAUDE_CODE_*`, `ORCA_*`). Os nomes removidos ficam no
  `run.json`. Se esses seletores apontarem para outro repositório, árvore ou
  índice, o preflight aborta; e a worktree que o git resolve tem de ser a que
  contém esta cópia de `tools/dev_supervisor.py`, ligada ao seu git-dir.
- **Claude** corre com `-p --restricted --permission-mode dontAsk`, só com
  `Read, Grep, Glob, Edit, Write` e sem MCP. Pode ler, procurar e escrever
  dentro da worktree (`Edit(./**)`); não tem shell (Bash): nem Git, nem
  interpretadores, nem testes, nem qualquer outro processo. Mesmo o git de
  leitura ficou de fora: `git diff` corre o `diff.external`, um textconv ou o
  fsmonitor configurados, e `--output` escreve onde quiser. Na V0 o Claude
  edita e o supervisor executa; a branch e o commit de base chegam-lhe na
  prompt. `--restricted` ignora as definições e os hooks do utilizador
  e do projeto e não carrega o `CLAUDE.md`: o supervisor põe o `AGENTS.md`
  dentro da prompt. Cada run confirma o perfil no stream (o CLI atualiza-se
  sozinho e uma flag ignorada não dá erro): o init com `apiKeySource`,
  `dontAsk`, sem servidores MCP e só aquelas ferramentas, declaradas e usadas.
  O stream é fail-closed, com a mesma gramática do Codex (`Gramatica`,
  `Protocolo`): cada evento confere-se em toda a profundidade (o tipo, o
  subtipo de sistema, os blocos de conteúdo de uma mensagem e os de dentro
  de um tool_result, com os campos que trazem conteúdo e o tipo deles); uma
  linha que não é um evento (vazia incluída), um init ou um result que falte
  ou se repita, trabalho antes do init, qualquer evento depois do result ou
  duas sessões tiram-lhe a confiança. Qualquer desvio, do perfil ou do
  protocolo, é decisão humana, e o run pára aí: o diff fica na evidência, mas
  nem os testes nem o Codex correm. Um CLI novo com um evento novo apanha-se
  no `-Smoke`.
- **Testes**: só uma lista fechada (a da CI, mais suites ligadas aos caminhos
  alterados), corrida pelo supervisor dentro de `codex sandbox -P :workspace`
  (sandbox do Windows, local, sem quota): sem rede externa, sem escrita no
  `.git`, escrita só na pasta da suite e no `%TEMP%`. Antes de cada run, uma
  sonda prova o isolamento e aborta se ele falhar. A baseline tem de estar
  verde; depois, qualquer falha numa suite com baseline é nova (REVISE) e uma
  falha numa suite sem baseline é decisão humana, salvo se a própria tarefa
  criou o ficheiro de testes: aí, uma falha ou uma saída com erro é obra
  dela e também volta ao Claude.
- **Depois dos testes**: se mexeram na árvore, no HEAD, na branch ou na ref
  remota, o run pára com HUMAN e o Codex não corre.
- **Codex** corre com `exec --sandbox read-only --ignore-user-config`, sem
  plugins, apps, browser nem computer use. Recebe a tarefa, os testes, os
  alertas e o diff inteiro (sem deteção de renames, para que a origem de um
  rename também conte, e sem diff externo nem textconv), mais a fotografia
  exata da árvore para a ler com git. O prompt passa pela fronteira: cada
  parte sanitizada antes de entrar no molde, e o prompt composto verificado
  outra vez. Um segredo nas linhas acrescentadas já impediu o Codex, e o que
  reste com essa cara (linhas versionadas do diff, a mensagem do Claude, a
  tarefa) vai como `<redigido>`. Uma linha acrescentada dentro de uma chave
  privada conta como segredo mesmo com o cabeçalho fora do hunk: a guarda
  decide sobre o diff com o ficheiro inteiro de contexto (corpo acrescentado
  a uma chave versionada, terminador que a fecha, cabeçalho removido com o
  corpo a ficar, terminador sem cabeçalho).
  A resposta é lida do stream em memória e só vai para disco sanitizada. O
  stream falha fechado, com a gramática do Claude: uma linha que não é um
  evento JSON (vazia incluída), um evento fora da forma ou um tipo de evento
  ou de item fora da lista, a abertura (`thread.started` e `turn.started`,
  por esta ordem) em falta, repetida ou trocada, um `turn.failed` ou um
  `error`, um turno sem exatamente um `turn.completed` ou um evento depois
  dele, ou duas sessões tiram a aprovação (HUMAN), mesmo com uma revisão
  APPROVE válida. Uma única falha repete-se sozinha: o modelo do Codex sem
  capacidade («Selected model is at capacity», a falha transitória que os
  dados mostram), uma vez, ao fim de 60 s; as duas invocações contam no
  ledger, e qualquer outra falha continua humana à primeira. O relatório
  diz o motivo de uma falha (do stderr ou, sem ele, da mensagem de erro do
  stream); o limite de uso da subscrição tem um motivo próprio, também no
  ledger.
- **Decisão HUMAN forçada** quando o Claude falha, expira, mexe no Git, sai
  do perfil ou do protocolo, não altera nada ou diz `BLOQUEADO:`; quando o
  diff toca em governação
  (`AGENTS.md`, `CLAUDE.md`, o mapa `docs/project-memory/README.md`, o
  `ROADMAP.md` do produto, as iniciativas aprovadas, `docs/decisoes/` e
  `docs/dev-supervisor/`), CI, deploy, migrations, dependências, configuração
  de agentes ou no próprio `tools/`; quando há algo com cara de segredo (o
  Codex não corre); quando o diff tem binários (o Codex também não corre: o
  conteúdo não passa pela guarda de segredos) ou vai truncado; e quando a
  revisão é inválida ou incoerente (APPROVE com razões humanas ou findings
  P0/P1, REVISE sem findings, HUMAN sem razões, campos vazios).
- **Timeouts**: Claude 30 min, Codex 15 min, cada suite 15 min. Expirar ou
  Ctrl+C mata a árvore de processos, dentro da sandbox incluída, e só voltam
  depois de verificado que o filho e os descendentes morreram (em Windows,
  um Job Object conta-os: o filho nasce parado, entra no job e só então
  arranca, por isso nenhum neto nasce fora dele; um descendente que
  sobreviva é erro interno, HUMAN). Um Ctrl+C entre o arranque do filho e a
  sua entrada no job fica guardado e só se levanta com o filho no job, que o
  mata; se a entrada falhar, o filho morre ainda parado antes de o erro
  seguir.
  O que um filho deixe em segundo plano ao sair morre também.

## Ledger (V0.5)

Cada run deixa uma linha em `<git-dir comum>/dev-supervisor/ledger.jsonl`,
fora das worktrees (sobrevive a `git worktree remove`): a decisão, a duração
de cada fase, os modelos, os tokens de cada agente, os findings por
severidade, as imposições e o motivo de uma decisão humana, estes como
códigos (`claude-falhou`, `caminhos-sensiveis`, `codex`…; o texto fica na
evidência do run). Só métricas, nomes e códigos, nunca o texto da tarefa nem
o de outra fonte (as respostas dos agentes, a saída dos processos), e pela
mesma fronteira que o resto. O id de uma tarefa (`-IdTarefa`) é um nome: até
64 letras, algarismos, pontos, hífenes ou sublinhados.

```powershell
.\tools\dev-supervisor.ps1 "Descrição" -Classe bug -IdTarefa T12   # agrupa os runs de uma tarefa
.\tools\dev-supervisor.ps1 -Ledger                                  # o resumo das métricas
python tools\dev_supervisor.py --anotar T12 --desfecho integrado --intervencoes 0
```

A anotação diz o que só um humano sabe: o desfecho (integrado, rejeitado,
retrabalho), as intervenções de coordenação entre o input e a decisão final,
os gates necessários e desnecessários, o contexto colado à mão e os defeitos
descobertos depois. É daí que saem as métricas do roadmap (§3): a ICT, os
falsos HUMAN e as regressões escapadas. Vale a anotação mais recente de cada
tarefa. Um run que valida o próprio Supervisor (o E2E de uma versão nova)
leva `-Classe validacao` e fica fora das métricas, contado à parte.

## Custo

Só as subscrições já autenticadas, nunca API:

- `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_BASE_URL`,
  `CLAUDE_CODE_USE_BEDROCK/VERTEX/FOUNDRY`, `OPENAI_API_KEY`, `CODEX_API_KEY` e
  `OPENAI_BASE_URL` saem do ambiente dos agentes (o relatório diz quais, pelo
  nome). Em `-p`, o Claude usaria a `ANTHROPIC_API_KEY` se ela lá estivesse.
- `claude auth status` tem de dizer `claude.ai`/`firstParty` e
  `codex login status` tem de dizer `ChatGPT`; senão, ABORT.
- `--ignore-user-config` impede que um fornecedor configurado no
  `config.toml` do Codex entre no run. A sandbox dos testes não chama modelo.
- Nunca `--bare` (obriga o Claude a usar chave de API).

O que a ferramenta não consegue ver: o «extra usage» da conta Claude e os
créditos da conta ChatGPT transformam excesso de quota em custo. Confirmar
nas definições das contas que estão desligados.

## Evidência

Cada run grava em `<git-dir da worktree>/dev-supervisor/runs/<id>/` (fora da
árvore de trabalho: não aparece no `git status` e desaparece com
`git worktree remove`): `report.md`, `run.json`, a tarefa e as prompts, o
stream do Claude, `diff.patch`, os logs dos testes, a revisão do Codex.

Tudo o que vai para disco, para a consola (o dry-run e a saída do próprio
processo incluídos) ou para um filho passa por uma fronteira única, o
`Redator` (a tabela está no
[modelo de ameaças](../docs/dev-supervisor/THREAT-MODEL.md), §2): cada sink
só escreve pela `Consola`, pelo `Registo`, pelo `Redator.prompt` ou pela
`SaidaRedigida` (o stdout e o stderr do processo: um traceback ou um erro do
argparse também saem sanitizados). As fontes entram por duas portas, e nada
se deriva antes delas: o conteúdo sanitiza-se à entrada (a tarefa, as
respostas, e a saída de qualquer filho, que o `correr()` só devolve
sanitizada); um nome (um caminho alterado, a branch, a worktree, um modelo)
com cara de segredo não se redige, recusa-se, e o run pára antes de alguma
coisa se derivar dele. Numa chave privada decidem só os marcadores, que
nenhum escape muda, seja qual for a forma do corpo: do cabeçalho ao
terminador sai tudo; sem terminador, sai o resto do texto e, num stream ou
numa estrutura, tudo o que vier até ao terminador; um terminador sem
cabeçalho leva tudo o que o antecede. Uma chave que nunca fecha leva o resto
do stream, que perde a forma, e o run fica para decisão humana. Nos streams
só ficam eventos JSON (o resto é uma marca `linha_invalida` sem o texto). O
JSON (`claude-result.json`, `codex-review.json`,
`run.json`, os eventos e a revisão dentro do evento do Codex) é sanitizado na
estrutura, texto a texto, antes de ser serializado. O `diff.patch` e o diff
do Codex saem sem as linhas das chaves privadas, versionadas incluídas, e,
nos ficheiros com chaves, sem o texto de "função" que o git põe no `@@`
(pode ser uma linha do corpo).

A fotografia da árvore (`git add -A` contra um índice temporário e
`git write-tree`) não é só leitura: escreve blobs e árvores como objetos
soltos, sem referência. Num run vão para uma base de objetos temporária no
`%TEMP%` (com a partilhada como alternate), apagada no fim; só a fotografia
que passou a guarda de segredos é copiada para a base partilhada do
repositório, para o Codex a ler. Um segredo que o Claude ou os testes deixem
na árvore não fica lá depois de a worktree ser apagada. Não mexe em HEAD,
refs nem no índice real; o `git gc` acaba por apagar os objetos promovidos.

## Testes da ferramenta

```bash
python -m unittest discover -s tools
```

Sem rede e sem quota: agentes e sandbox falsos (`testdata/fake_agent.py`) e
repositórios git temporários. O `-Smoke` é o complemento com os CLIs reais:
uma chamada a cada agente para provar as flags; que o Claude arranca pela
subscrição (`apiKeySource` `none`), em `dontAsk` e sem servidores MCP, com o
stream dentro do protocolo (um tipo de evento novo apanha-se aqui, antes dos
runs); as suas permissões (Write permitido; só as ferramentas de ficheiros, e
nenhum comando corre); a sandbox dos testes (sem rede, sem escrita no
git-dir, e um neto deixado em segundo plano morre com o job) e a do Codex
(escrita recusada, stream dentro do protocolo).

## Limites da V0

O que a sanitização não promete (segredos ofuscados, base64 sem marcador,
formatos não listados) e a dívida aceite estão no
[modelo de ameaças](../docs/dev-supervisor/THREAT-MODEL.md), §5 e §6.

- Uma passagem só; o ciclo REVISE → Claude → Codex é a V1 do roadmap
  (Auto-Revision Loop), com limites de ciclos e gate humano (o `session_id`
  do Claude já fica no `run.json` para o retomar com `--resume`).
- O Claude não corre testes: escreve-os, e o supervisor corre-os na sandbox.
  Um runner sandboxed para o próprio Claude é decisão adiada para depois da
  V1, só se os dados o justificarem (roadmap, §16).
- A sandbox dos testes é a do Codex para Windows (0.159.3, modo elevated):
  deixa o loopback acessível (serviços locais) e deixa os testes lerem os
  ficheiros do utilizador e escreverem no `%TEMP%`; o que os testes deixem em
  ficheiros ignorados não sensíveis não é detetado.
- A remoção de credenciais do ambiente é por nome, e a lista de ficheiros
  sensíveis é fechada; dentro de `node_modules/`, `.venv/` e `__pycache__/`
  não se procura (os pacotes trazem chaves de teste e certificados). O
  reviewer Codex consegue ler o disco do utilizador, como em qualquer uso do
  Codex.
- A partir do PowerShell, 23 testes do `test_assistente` saltam (o `sh` não
  está no PATH), com ou sem sandbox; alterações em `deploy/` já são decisão
  humana.
- Os hooks do utilizador no Claude não foram auditados; o `--restricted`
  desliga-os nos runs.
