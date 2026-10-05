---
type: threat-model
project: MRA Dev Supervisor
scope: V0 (uma passagem)
status: active
updated: 2026-10-05
---

# MRA Dev Supervisor — Modelo de ameaças da V0

O Supervisor corre agentes (Claude Code, Codex) e testes sobre uma worktree do
MRA, na máquina do João. Este documento diz o que a V0 protege, de quê, com que
mecanismo e com que limites, e é a referência das reviews: um finding só é
BLOCKER ou HIGH da V0 se violar uma garantia do §3 dentro do §4.

> **Aprovação:** João Carvalho, 2026-10-05, na diretiva principal do Dev
> Supervisor (§6 «Threat model canónico» e §7 «Critério para parar o ciclo de
> hardening»). Âmbito: o que a V0 garante, o que não promete e o critério de
> bloqueio das reviews da V0. Excertos fiéis: «A V0 TEM de garantir: padrões
> de segredo explicitamente suportados não são persistidos nem enviados em
> claro; PEM completos e truncados suportados são redigidos; tokens
> reconhecidos são redigidos; tarefa, prompts e respostas passam pela mesma
> fronteira; Git/worktree não pode ser redirecionado; Claude não tem shell;
> testes correm na sandbox; Codex é read-only; agentes não fazem
> push/merge/deploy; protocolos são fail-closed; processos não ficam órfãos;
> evidência corresponde à árvore revista.» e «Não aceitar findings que exijam
> garantias fora do threat model como BLOCKER da V0, salvo se demonstrarem
> violação de um invariante declarado.» Mudar as garantias ou o critério é
> decisão humana (`docs/dev-supervisor/` é caminho sensível).
>
> **Aprovação da ronda 2 (as construções):** João Carvalho, 2026-10-05, na
> decisão sobre a falha de abstração da r6 (ver
> [V0-VALIDATION.md](V0-VALIDATION.md#falha-de-abstração-r6)). Âmbito: fechar
> as quatro classes por construção, com a contrapartida apresentada na opção
> A («se aparecer num stream uma chave privada cortada a meio, o resto desse
> stream é apagado e o run fica para ti»), e a regra da r7. Excertos fiéis:
> «A.», «Para a opção A, fecha as quatro classes por construção e corre suite
> + smoke + E2E + review r7.» e «Regra para r7: se reaparecer um finding da
> mesma classe, só o podes aceitar como dívida se estiver claramente fora do
> threat model/garantias declaradas da V0 ou não violar um invariante
> central. Se ainda demonstrar uma violação concreta de algo que a V0 promete
> proteger, termina HUMAN BLOCKER; não o ignores apenas por ser "da mesma
> classe".»

## 1. Ativos

- Segredos na máquina: credenciais no ambiente, chaves e tokens em ficheiros.
- Dados de clientes: casos reais, bases de dados, logs, entregas.
- A integridade do repositório: `main`, o histórico, a governação.
- A quota e a faturação: só as subscrições, custo extra 0 €.
- A fiabilidade da decisão: um APPROVE só com evidência íntegra.

## 2. Fronteira de confiança

**Confiável:** o código do Supervisor (`tools/dev_supervisor.py` e o wrapper),
os CLIs instalados (`claude`, `codex`, `git`, `python`) e as decisões humanas
registadas.

**Não confiável** (fontes): a tarefa; o conteúdo do repositório (o
`AGENTS.md`, o diff, os nomes dos ficheiros, o nome da branch); as respostas e
os streams dos agentes; a saída dos testes, do git e dos CLIs (stdout, stderr,
mensagens de erro), também o que fica a meio de um erro, de um timeout ou de um
Ctrl+C.

**Sinks:** o disco (a evidência em `<git-dir>/dev-supervisor/runs/`, os
temporários e, desde a V0.5, o ledger em `<git-dir comum>/dev-supervisor/`), a consola (progresso, relatório, dry-run, ABORT, e tudo o que o
processo escreva no stdout e no stderr) e os filhos (prompts por stdin e argv).

**Invariante:** nada de uma fonte chega a um sink sem passar pela
sanitização canónica, o `Redator`. Não há outro caminho:

| Sink | Único caminho | Como se impõe |
|---|---|---|
| Texto em disco | `Registo.gravar` | `Redator.texto` antes de escrever |
| JSON em disco | `Registo.gravar_json` | `Redator.dados` na estrutura, antes de serializar, e `texto` no resultado |
| Ledger e journal em disco (V0.5, V1) | `RegistoJsonl.acrescentar` (o `Ledger` e o `journal.jsonl` de cada run) | `Redator.dados` na estrutura e `texto` na linha, como o `Registo.gravar_json`. O journal é evidência do run; o ledger, só métricas, nomes e códigos: um motivo entra pelo código do seu início fixo (`codigo_do_motivo`), nunca com o texto de uma fonte; o id da tarefa passa a porta dos nomes, o modelo que o stream declara só entra com a forma de um nome e a anotação humana não tem texto livre |
| Streams em disco | `Registo.fluxo` (`FluxoRedigido`) | cada evento na estrutura, com o estado de uma chave aberta entre eventos; o que não é JSON fica só como marca |
| Consola | `Consola` | `Redator.texto`, e só depois o corte (`limite`) |
| Saída do processo | `SaidaRedigida`, posta no stdout e no stderr pelo `main` antes de tudo | linha a linha, com o estado de uma chave aberta: um traceback, um erro do argparse, um aviso também passam |
| Filhos (stdin) | `Redator.prompt` → `PromptSeguro` | cada parte sanitizada antes do molde, o composto verificado outra vez (se ainda mudar, nada segue); `correr()` recusa qualquer outra entrada. Cada parte é um dado: os `<<<`/`>>>` que traga chegam como `‹‹‹`/`›››` e nunca abrem nem fecham um bloco do molde (um `>>>` de um doctest no diff incluído), e cada campo de um molde que receba texto de uma fonte está dentro de um bloco (`DadosEntreAgentes`) |
| Filhos (argv) | o Supervisor | só valores do Supervisor e nomes que passaram a porta dos nomes (abaixo); e, na V1, o session_id do `--resume`, tirado do stream já sanitizado e só na forma `_SESSAO` (letras, algarismos e hífenes) |
| A tarefa | `preflight` | sanitizada à entrada (`ctx.tarefa`); a original não circula |
| O wrapper | `dev-supervisor.ps1` | a tarefa vai pelo stdin do processo, em memória; os argumentos leem-se no próprio script, sem `param()` (o PowerShell não faz binding nenhum antes dele), e tudo corre dentro de um `try` com mensagens fixas: nenhum erro mostra um valor recebido (quem os valida e explica é o Python) |

**As fontes entram por duas portas, e nada se deriva antes delas:**

- **O conteúdo sanitiza-se à entrada**, inteiro e com o estado do stream: o
  `correr()` só devolve a saída de um filho sanitizada (stdout, stderr e os
  dois juntos), e um stream só chega aos leitores evento a evento, limpo
  (`FluxoRedigido.escrever`). Um valor tirado daí (uma versão, uma falha de
  teste, a cauda de um stderr, um campo de um evento) já sai de texto limpo.
  O stderr de um erro do git sanitiza-se no `Git`. O stdout do git volta em
  bruto porque o Supervisor opera com ele: os nomes passam pela porta dos
  nomes e o diff pela guarda das chaves (`chaves_no_diff`) e pela fronteira
  em cada sink, cortado só depois de sanitizado.
- **Um nome não se sanitiza, recusa-se.** Os caminhos alterados, a branch, o
  caminho da worktree e do git-dir e os modelos usam-se para operar e
  derivam-se (o nome de uma suite, o id do run, os argumentos de um filho), e
  uma derivação podia esconder do Redator um segredo que ele via no original.
  Um nome que o Redator mudaria (`nomes_com_segredo`) pára o run: ABORT no
  preflight, antes dos agentes; HUMAN depois do Claude, antes do diff, do
  stat, dos testes e do Codex.

Um texto só se corta depois de sanitizado (`curto`, `cauda`,
`Consola(limite=…)`), e as mensagens de erro não citam conteúdo do
repositório cortado. O teste `InventarioDeSinks` falha quando aparece uma
escrita fora desta tabela.

A V0.5 acrescenta um sink, o ledger, avaliado antes de a fase entrar como o
roadmap manda (§11): dentro desta fronteira, só com métricas, nomes e códigos
(nunca o texto da tarefa, das respostas dos agentes ou da saída dos
processos, que fica na evidência de cada run). E uma repetição: uma review
do Codex que falhou por falta de capacidade repete-se uma vez, só se o stream
for uma falha limpa (lido até ao fim, a abertura certa, só os eventos de
falha e nada depois deles); qualquer outro problema dá a decisão humana da V0
à primeira, e a repetição é uma review nova, com todas as verificações. As
garantias do §3 e o critério do §7 não mudam.

A V1 acrescenta as rondas, avaliadas antes de a fase entrar (roadmap §11): a
sessão do Claude retoma-se (`--resume`) com as mesmas flags restritas, e o
perfil e o protocolo verificam-se em cada stream (o smoke prova a retoma); os
findings do Codex e as falhas dos testes vão ao Claude, e as respostas dele
ao Codex seguinte, sempre pela fronteira (`Redator.prompt`) e delimitados
como dados, nunca como instruções; cada run tem um journal. Cada ronda tem as
guardas da V0, sobre o diff da tarefa inteira. Uma decisão humana imposta numa
ronda acaba o run nessa ronda (uma correção nunca a apaga), e as paragens e
os tetos dão sempre HUMAN: cada invocação do Codex conta como uma review (três
por tarefa, as repetições incluídas), e o orçamento de relógio é um prazo:
cada invocação (o Claude, cada suite, cada tentativa do Codex) corta o seu
timeout ao que resta quando arranca, e uma repetição só se a espera couber
nele. Os alertas do supervisor no
prompt do Codex só levam nomes e contagens, nunca texto do repositório (um
título de teste, por exemplo). As garantias do §3 e o critério do §7 não
mudam.

## 3. Garantias da V0

| # | Garantia | Mecanismo | Prova |
|---|---|---|---|
| G1 | Os formatos do §4 não são persistidos nem enviados em claro | a fronteira do §2 em todos os sinks e as duas portas de entrada | `CanarioEmTodasAsFontes`, `RegressoesDaR7`, `PortasDeEntrada`, `SaidaDoProcesso`, `FronteiraDeConfianca`, `InventarioDeSinks`, `TarefaPelaFronteira`, `SegredoNasRespostas`, `ChavePemFisicaNoStream`, `RedacaoAntesDeSerializar` |
| G2 | Chaves privadas completas e truncadas são redigidas | decidem só os marcadores (`_sem_chaves`), que nenhum escape muda: nada se decide pela forma do corpo; no diff, `chaves_no_diff` sobre o ficheiro inteiro | `ChavesPelosMarcadores`, `FronteiraDeConfianca`, `ChavesNoDiff`, `EvidenciaCompleta` |
| G3 | Os tokens reconhecidos são redigidos | `PADROES_DE_SEGREDO`, também colados a um escape ou a um `_` | `FronteiraDeConfianca.test_tokens_depois_de_um_escape`, `PortasDeEntrada.test_tokens_colados_a_um_sublinhado` |
| G4 | Tarefa, prompts e respostas passam pela mesma fronteira | `ctx.tarefa`, `Redator.prompt`, `gravar_resposta`, `FluxoRedigido`, `Consola` | `TarefaPelaFronteira`, `test_dry_run_nao_mostra_segredos_da_tarefa` |
| G5 | Git e a worktree não podem ser redirecionados | preflight: worktree ligada desta cópia, seletores git que mudem o alvo abortam e saem do ambiente dos filhos | `Preflight`, `test_seletores_git_nao_chegam_a_nenhum_filho` |
| G6 | O Claude não tem shell | `--tools` só de ficheiros, `dontAsk`, `deny`, `--restricted`; o perfil verifica-se no stream de cada run e no smoke | `FaseClaude`, smoke |
| G7 | Os testes correm na sandbox | `codex sandbox -P :workspace`, sonda de rede e de escrita no git-dir em cada run | `FaseTestes`, smoke |
| G8 | O Codex é read-only | `--sandbox read-only --ignore-user-config`, fotografia da árvore antes e depois | `FaseCodex`, smoke |
| G9 | Os agentes não fazem push, merge nem deploy | sem shell (Claude), read-only (Codex), ambiente sem credenciais, refs verificadas antes e depois | `FaseClaude`, `FaseTestes`, `FaseCodex` |
| G10 | Os protocolos são fail-closed | uma gramática para os dois agentes (`Gramatica`, `Protocolo`; os leitores não têm regras suas): cada evento confere-se em toda a profundidade (`_conferir_claude`, `_conferir_codex`: tipos de evento, subtipos de sistema, os blocos de conteúdo de uma mensagem e os de dentro de um tool_result, tipos de item, e o contrato de cada campo que traz conteúdo ou que o Supervisor lê: o perfil no init, a entrada das ferramentas, os turnos e as negações no result, a sessão onde vier, as saídas dos comandos); o leitor é total: uma exceção ao ler um evento é um problema, nunca uma conclusão que fica de pé; e a decisão só lê um stream cujo leitor acabou: um leitor ainda vivo no fim da espera (que tem limite, contra um hang) deixa o stream incompleto, dá HUMAN e deixa de entregar o que ler a seguir; uma sessão que a sanitização mudou já não prova a identidade e é um problema; uma linha que não seja um evento (vazia incluída) é um problema; a abertura (o init; o thread.started e o turn.started, por esta ordem) vem uma vez, antes de qualquer trabalho; a conclusão (o result; o turn.completed) uma vez e no fim; nenhum evento de falha (turn.failed, error); uma só sessão. No Claude, qualquer problema dá HUMAN sem testes nem Codex; no Codex, a revisão não conta. O smoke diz qual, quando o CLI muda | `GramaticaComum`, `RegressoesDaR7`, `LeitorAtrasado`, `LeitorAtrasadoNoRun`, `test_stream_do_claude_fora_do_protocolo_nunca_aprova`, `test_stream_do_codex_fora_do_protocolo_nunca_aprova`, `SaidaReal`, smoke |
| G11 | Os processos não ficam órfãos | Job Object com o filho criado parado, Ctrl+C guardado até ele estar no job, morte verificada; o wrapper espera pela limpeza do Python | `MorteDosProcessos`, `WrapperPowerShell`, smoke |
| G12 | A evidência corresponde à árvore revista | fotografia (`write-tree`) recolhida, repetida depois dos testes e depois do Codex; refs da branch | `FaseTestes`, `FaseCodex`, `EvidenciaCompleta` |

Uma falha de qualquer garantia num run dá HUMAN (ou ABORT antes de gastar
quota), nunca APPROVE.

## 4. Formatos de segredo suportados

Uma **unidade** é um texto entregue à fronteira; numa estrutura JSON, cada
string, chaves dos objetos incluídas; num stream, cada evento; na saída do
processo, cada linha.

- **Valores do ambiente** com nome de segredo (`KEY`, `TOKEN`, `SECRET`,
  `PASSWORD`, `PASSWD`, `AUTH`, `CREDENTIAL`, `COOKIE`) e 8 caracteres ou mais,
  em claro e em até dois níveis de escape de JSON ou de repr; num valor com
  várias linhas, também cada linha com 8 caracteres ou mais, contados como a
  linha chega (espaços incluídos), onde quer que apareça (num diff ou no Read,
  cada linha leva o seu prefixo).
- **Chaves privadas** com marcadores PEM, PKCS#8, OpenSSH e PGP
  (`-----BEGIN … PRIVATE KEY-----`, `-----BEGIN PGP PRIVATE KEY BLOCK-----`).
  Decidem só os marcadores, seja qual for a forma do corpo:
  - do cabeçalho ao terminador, sai tudo;
  - um cabeçalho sem terminador leva o resto da unidade, e a chave fica
    aberta: nas unidades seguintes sai tudo até ao terminador, e uma unidade
    sem terminador sai inteira;
  - um terminador sem cabeçalho (uma chave lida a meio) leva tudo o que o
    antecede na sua unidade, desde o início ou desde o marcador anterior;
  - no diff: decide o ficheiro inteiro; um ficheiro com uma chave, ou com um
    terminador sem cabeçalho, não sai para o Codex se o Claude lhe acrescentou
    linhas, e as linhas de chave saem redigidas do diff.
- **Tokens:** `sk-ant-…`, `sk-…` (OpenAI), `gh[pousr]_…`, `github_pat_…`,
  `AKIA…` (AWS access key id), `xox[abprs]-…` (Slack) e JWT (`eyJ….eyJ….…`),
  também colados ao fim de um escape (`\n`, `\t`, `\uXXXX`, `\xXX`) ou a um
  `_` (`test_ghp_…`).
- **Nomes** (os caminhos alterados, a branch, o caminho da worktree e do
  git-dir, os modelos): um nome com um dos formatos acima pára o run, antes de
  alguma coisa se derivar dele (§2).
- **Ficheiros sensíveis** (a lista fechada do `tools/README.md`): recusados na
  worktree antes do run e depois da baseline; um que o Claude ou os testes
  deixem impede o Codex.

## 5. Fora do âmbito (a V0 não promete)

- segredos ofuscados: base64 ou URL-encoding de um PEM, letras ASCII em
  `\uXXXX`, marcadores partidos ou alterados (também um marcador partido entre
  duas unidades), conteúdo cifrado;
- base64 sem marcador: o corpo de uma chave sem nenhum marcador na sua unidade
  nem uma chave aberta antes dele no mesmo stream (o stdout e o stderr de um
  filho são streams diferentes);
- esteganografia;
- formatos não listados no §4 (por exemplo: chaves PuTTY em texto, AWS secret
  access keys, tokens de outros fornecedores, palavras-passe em texto livre) e
  formatos futuros; um token colado a uma letra ou a um algarismo
  (`task-…` não é um `sk-…`);
- valores do ambiente com menos de 8 caracteres ou em variáveis de nome
  inócuo, e as linhas com menos de 8 caracteres de um valor com várias linhas;
- a estrutura dos campos livres dos eventos (os que não são blocos de
  conteúdo nem o que o Supervisor lê: `usage`, `tool_use_result`, ids,
  metadados): os seus textos passam pela fronteira, a sua forma não se fecha;
- o que os CLIs guardam por conta própria (as sessões do Claude em `~/.claude`
  recebem o prompt já sanitizado e o que o Claude lê da worktree; o Codex corre
  com `--ephemeral`);
- um atacante com acesso à conta do utilizador.

## 6. Limites aceites (dívida documentada)

- A remoção de credenciais do ambiente dos filhos é por nome.
- A lista de ficheiros sensíveis é fechada; `node_modules/`, `.venv/` e
  `__pycache__/` não se procuram.
- A sandbox dos testes deixa o loopback acessível e deixa ler o disco do
  utilizador; o Codex também lê o disco do utilizador (o prompt não leva
  segredos).
- Durante o run, a base de objetos temporária no `%TEMP%` tem o conteúdo da
  worktree; é apagada no fim (se a remoção falhar, fica lá conteúdo que já
  estava na worktree, na mesma máquina).
- Uma chave por fechar leva tudo até ao terminador: numa unidade, o resto
  dela; numa estrutura, os textos seguintes, chaves dos objetos incluídas;
  num stream, o resto do stream, que perde a forma: o protocolo deixa de se
  cumprir e o run fica para decisão humana (a contrapartida aprovada na ronda
  2). Um terminador sem cabeçalho leva tudo o que o antecede na sua unidade.
  Perde-se evidência, nunca se ganha um segredo. Em `main`, o código do
  produto não tem nenhum marcador de chave privada (`git grep`, 2026-10-05):
  o custo cai em tarefas sobre o próprio Supervisor, cujos testes os têm.
- Um falso positivo da sanitização custa evidência redigida ou uma decisão
  humana, nunca um APPROVE.
- A partir do PowerShell, 23 testes do `test_assistente` saltam (o `sh` não
  está no PATH).

## 7. Critério das reviews da V0

- **BLOCKER ou HIGH:** viola uma garantia do §3 dentro dos formatos do §4.
- **MEDIUM:** só bloqueia se quebrar um invariante central (§2 ou §3).
- **LOW** e a dívida do §6: não bloqueiam.
- Um finding que exija uma garantia do §5 não é BLOCKER da V0, salvo se
  demonstrar a violação de um invariante declarado.
- Depois da refatoração da fronteira, no máximo 2 rondas de correção. Se o
  mesmo tipo de finding voltar, é uma falha de abstração: reporta-se, não se
  remenda caso a caso. Assim foi na r6; a ronda 2 fechou as quatro classes por
  construção (§2, §3).
- Na r7, a review da ronda 2 (regra do João, acima): um finding da mesma
  classe só se aceita como dívida se estiver claramente fora deste modelo ou
  não violar um invariante central; se demonstrar uma violação concreta de
  uma garantia do §3, a V0 termina em HUMAN BLOCKER.

## 8. Manutenção

- Um sink novo passa pela `Consola`, pelo `Registo`, pelo `RegistoJsonl` (o
  ledger e o journal), pelo `Redator.prompt` ou pela `SaidaRedigida`; o
  `InventarioDeSinks` falha se não.
- Um motivo novo de uma decisão do Supervisor ganha um código no vocabulário
  do ledger (`CODIGOS_DOS_MOTIVOS`); o `CodigosDosMotivos` falha se não.
- Uma fonte nova entra por uma das duas portas: o conteúdo pelo `correr()` (ou
  sanitizado à entrada, inteiro), um nome pela `nomes_com_segredo`.
- Um formato novo de segredo muda o §4 (decisão humana) e o código, com testes
  em todas as formas do `FronteiraDeConfianca.formas`.
- Um evento, um bloco ou um item novo num CLI fica fora do vocabulário até
  entrar na `Gramatica` desse agente, com um registo real a prová-lo.
- Cada fase nova do roadmap avalia a sua superfície contra este modelo antes
  de entrar (roadmap, §11).
