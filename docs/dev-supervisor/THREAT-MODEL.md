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
temporários), a consola (progresso, relatório, dry-run, ABORT) e os agentes
(prompts por stdin e argv).

**Invariante:** nada de uma fonte chega a um sink sem passar pela
sanitização canónica, o `Redator`. Não há outro caminho:

| Sink | Único caminho | Como se impõe |
|---|---|---|
| Texto em disco | `Registo.gravar` | `Redator.texto` antes de escrever |
| JSON em disco | `Registo.gravar_json` | `Redator.dados` na estrutura, antes de serializar, e `texto` no resultado |
| Streams em disco | `Registo.fluxo` (`FluxoRedigido`) | cada evento na estrutura, com o estado de uma chave aberta entre eventos; o que não é JSON fica só como marca |
| Consola | `Consola` | `Redator.texto`, e só depois o corte (`limite`) |
| Agentes (stdin) | `Redator.prompt` → `PromptSeguro` | cada parte sanitizada antes do molde, o composto verificado outra vez (se ainda mudar, nada segue); `correr()` recusa qualquer outra entrada |
| Agentes (argv) | o Supervisor | só valores do Supervisor; o nome da branch no id do run vai sanitizado |
| A tarefa | `preflight` | sanitizada à entrada (`ctx.tarefa`); a original não circula |
| O wrapper | `dev-supervisor.ps1` | a tarefa vai pelo stdin do processo, em memória; nunca num temporário nem em argv |

Regras transversais:

- **Um valor derivado sai da fonte já sanitizada por inteiro.** Uma falha de
  teste, a cauda de um stderr ou um campo de um evento tiram-se da fonte
  sanitizada com todo o seu contexto (o texto inteiro, o estado do stream),
  nunca de um pedaço sanitizado sozinho: sozinho, um pedaço perde o cabeçalho
  da chave a que pertence. A saída dos testes sanitiza-se antes de se lerem as
  falhas, `Redator.cauda` tira a última linha do texto inteiro sanitizado, e
  os leitores dos streams só veem o evento limpo que o `FluxoRedigido`
  devolve.
- Um texto só se corta depois de sanitizado (`curto`, `cauda`,
  `Consola(limite=…)`), e as mensagens de erro não citam conteúdo do
  repositório cortado.
- O teste `InventarioDeSinks` falha quando aparece uma escrita fora desta
  tabela.

## 3. Garantias da V0

| # | Garantia | Mecanismo | Prova |
|---|---|---|---|
| G1 | Os formatos do §4 não são persistidos nem enviados em claro | a fronteira do §2 em todos os sinks | `FronteiraDeConfianca`, `InventarioDeSinks`, `TarefaPelaFronteira`, `SegredoNasRespostas`, `ChavePemFisicaNoStream`, `RedacaoAntesDeSerializar` |
| G2 | Chaves privadas completas e truncadas são redigidas | `_sem_chaves` (decidem os marcadores, que nenhum escape muda); no diff, `chaves_no_diff` sobre o ficheiro inteiro | `FronteiraDeConfianca`, `ChavesNoDiff`, `EvidenciaCompleta` |
| G3 | Os tokens reconhecidos são redigidos | `PADROES_DE_SEGREDO`, também colados a um escape | `FronteiraDeConfianca.test_tokens_depois_de_um_escape` |
| G4 | Tarefa, prompts e respostas passam pela mesma fronteira | `ctx.tarefa`, `Redator.prompt`, `gravar_resposta`, `FluxoRedigido`, `Consola` | `TarefaPelaFronteira`, `test_dry_run_nao_mostra_segredos_da_tarefa` |
| G5 | Git e a worktree não podem ser redirecionados | preflight: worktree ligada desta cópia, seletores git que mudem o alvo abortam e saem do ambiente dos filhos | `Preflight`, `test_seletores_git_nao_chegam_a_nenhum_filho` |
| G6 | O Claude não tem shell | `--tools` só de ficheiros, `dontAsk`, `deny`, `--restricted`; o perfil verifica-se no stream de cada run e no smoke | `FaseClaude`, smoke |
| G7 | Os testes correm na sandbox | `codex sandbox -P :workspace`, sonda de rede e de escrita no git-dir em cada run | `FaseTestes`, smoke |
| G8 | O Codex é read-only | `--sandbox read-only --ignore-user-config`, fotografia da árvore antes e depois | `FaseCodex`, smoke |
| G9 | Os agentes não fazem push, merge nem deploy | sem shell (Claude), read-only (Codex), ambiente sem credenciais, refs verificadas antes e depois | `FaseClaude`, `FaseTestes`, `FaseCodex` |
| G10 | Os protocolos são fail-closed | `LeitorClaude.problemas` e `LeitorCodex.problemas`, com vocabulário fechado: uma linha que não seja um evento (vazia incluída), um evento fora da forma ou fora do vocabulário (tipos de evento, subtipos de sistema, blocos de conteúdo, tipos de item), uma conclusão em falta, repetida ou com eventos depois dela, sessões misturadas; no Claude, qualquer problema dá HUMAN sem testes nem Codex; o smoke diz qual, quando o CLI muda | `test_stream_do_claude_fora_do_protocolo_nunca_aprova`, `test_stream_do_codex_fora_do_protocolo_nunca_aprova`, `SaidaReal`, smoke |
| G11 | Os processos não ficam órfãos | Job Object com o filho criado parado, Ctrl+C guardado até ele estar no job, morte verificada; o wrapper espera pela limpeza do Python | `MorteDosProcessos`, `WrapperPowerShell`, smoke |
| G12 | A evidência corresponde à árvore revista | fotografia (`write-tree`) recolhida, repetida depois dos testes e depois do Codex; refs da branch | `FaseTestes`, `FaseCodex`, `EvidenciaCompleta` |

Uma falha de qualquer garantia num run dá HUMAN (ou ABORT antes de gastar
quota), nunca APPROVE.

## 4. Formatos de segredo suportados

Uma **unidade** é um texto entregue à fronteira; numa estrutura JSON, cada
string; num stream, cada evento.

- **Valores do ambiente** com nome de segredo (`KEY`, `TOKEN`, `SECRET`,
  `PASSWORD`, `PASSWD`, `AUTH`, `CREDENTIAL`, `COOKIE`) e 8 caracteres ou mais,
  em claro e em até dois níveis de escape de JSON ou de repr.
- **Chaves privadas** com marcadores PEM, PKCS#8, OpenSSH e PGP
  (`-----BEGIN … PRIVATE KEY-----`, `-----BEGIN PGP PRIVATE KEY BLOCK-----`):
  - completas: tudo do cabeçalho ao terminador, seja qual for a forma do corpo
    (quebras reais; `\n` de JSON ou de repr, em qualquer número de níveis;
    prefixos das ferramentas como `N\t`, `caminho:N:`, `+`; JSON citado num
    texto);
  - truncadas: do cabeçalho ao fim da unidade;
  - repartidas por unidades (uma leitura em duas partes, eventos de permeio):
    nas unidades seguintes, tudo até ao terminador; uma unidade seguinte sem
    terminador sai inteira se tiver alguma linha com cara de corpo (16
    caracteres de base64, ou 4 numa linha numerada, como a última linha de um
    corpo lida pelo Read ou pelo `grep -n`), também com as quebras escapadas
    (até três níveis); sem nada disso, fica intacta;
  - lidas a meio (terminador sem cabeçalho): as linhas de corpo antes dele;
  - no diff: decide o ficheiro inteiro; um ficheiro com uma chave, ou com um
    terminador sem cabeçalho, não sai para o Codex se o Claude lhe acrescentou
    linhas, e as linhas de chave saem redigidas do diff.
- **Tokens:** `sk-ant-…`, `sk-…` (OpenAI), `gh[pousr]_…`, `github_pat_…`,
  `AKIA…` (AWS access key id), `xox[abprs]-…` (Slack) e JWT (`eyJ….eyJ….…`),
  também colados ao fim de um escape (`\n`, `\t`, `\uXXXX`, `\xXX`).
- **Ficheiros sensíveis** (a lista fechada do `tools/README.md`): recusados na
  worktree antes do run e depois da baseline; um que o Claude ou os testes
  deixem impede o Codex.

## 5. Fora do âmbito (a V0 não promete)

- segredos ofuscados: base64 ou URL-encoding de um PEM, letras ASCII em
  `\uXXXX`, marcadores partidos ou alterados, conteúdo cifrado;
- base64 sem marcador: uma linha de corpo sozinha, sem cabeçalho nem
  terminador na sua unidade nem num evento anterior do mesmo stream; e, numa
  unidade seguinte a um cabeçalho e sem terminador, uma linha de corpo com
  menos de 16 caracteres e sem número de linha à frente;
- esteganografia;
- formatos não listados no §4 (por exemplo: chaves PuTTY em texto, AWS secret
  access keys, tokens de outros fornecedores, palavras-passe em texto livre) e
  formatos futuros;
- valores do ambiente com menos de 8 caracteres ou em variáveis de nome inócuo;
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
- Uma chave truncada leva o resto da sua unidade: perde-se evidência, nunca
  se ganha um segredo. Um falso positivo da sanitização custa evidência
  redigida ou uma decisão humana, nunca um APPROVE.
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
  remenda caso a caso.

## 8. Manutenção

- Um sink novo passa pela `Consola`, pelo `Registo` ou pelo `Redator.prompt`;
  o `InventarioDeSinks` falha se não.
- Um formato novo de segredo muda o §4 (decisão humana) e o código, com testes
  em todas as formas do `FronteiraDeConfianca.formas`.
- Cada fase nova do roadmap avalia a sua superfície contra este modelo antes
  de entrar (roadmap, §11).
