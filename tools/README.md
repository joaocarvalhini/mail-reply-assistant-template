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

Opções: `-ModeloClaude`, `-EsforcoClaude`, `-ModeloCodex`, `-EsforcoCodex`,
`-TimeoutClaude` (segundos). Fora do Windows, ou para as restantes opções:
`python tools/dev_supervisor.py --help`.

O wrapper entrega a tarefa ao Python pelo stdin do processo, em memória e em
UTF-8 (`--tarefa-stdin`): nunca num ficheiro temporário nem como argumento.
Lê os argumentos ele próprio, sem `param()`, dentro de um `try` com mensagens
fixas: nenhum erro, do script ou do PowerShell, mostra um valor recebido. Não
usa um pipe do PowerShell (`$t | & python …`): com ele, o PowerShell matava o
Python ao primeiro Ctrl+C, a meio da limpeza; assim espera por ela.

Modelos por omissão: Claude **Sonnet**, esforço high; Opus só com `-Complexa`
(tarefa classificada explicitamente como complexa) ou `-ModeloClaude opus`.
Codex **gpt-6-sol**, esforço high.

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
