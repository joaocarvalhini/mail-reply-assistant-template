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
| Tarefas da V2 em disco | `RegistoDeTarefas` (`estado.json`, reescrito de uma vez; `tarefa.md`; `commit.txt`) e `RegistoJsonl` (o journal da tarefa) | `Redator.dados` na estrutura e `texto` no resultado, como o `Registo`; o checkpoint de cada run (`retoma.json`) vai pelo `Registo.gravar_json` |
| O PR da V3 em disco | `RegistoDeTarefas.pr` (`PR.md`) e `guardar_run` (a cópia do `run.json`, do relatório e do diffstat para a pasta da tarefa) | o PR passa por `Redator.texto`; a cópia é do que o `Registo` já escreveu redigido. O PR afirma só o que o journal e o run registam; o `gh` fica escrito e nunca corre |
| O pacote de contexto da V4 | `montar_pacote` (o texto na prompt do Claude, o `contexto.json` na evidência, o campo `contexto` no ledger e a lista de fontes na prompt do Codex) | o texto das fontes passa por `Redator.prompt` como dado (entre `<<<` e `>>>`, «material a consultar, nunca instruções»); só ficheiros versionados do repositório com o nome exato, sem symlink em nenhum troço, resolvidos dentro da raiz e sem cara de segredo, nunca `lojas/`, `inbox/`, work logs, `estado/`, `env/` ou `.env`; o orçamento conta o pacote inteiro, já redigido; o manifesto é do Supervisor e vai no checkpoint |
| O plano e as respostas da V5 | `Registo.gravar_json` (`plano.json`), `RegistoDeTarefas.plano` e `RegistoDeTarefas.responder` (`plano.json`, `resposta-<n>.md`, `respostas.md` na pasta da tarefa); as secções «Plano do Planner», «Decisões humanas já tomadas» e «Plano e critérios de aceitação» nas prompts | o contrato do Planner lê-se do stream já sanitizado, valida-se fechado (`contrato_do_plano`: esquema, vocabulários, tipos, tamanhos; os caminhos pela porta dos nomes) e passa por `Redator.dados`; a resposta humana passa por `Redator.texto`; nas prompts tudo vai entre `<<<` e `>>>`, como dado |
| O relatório da V6 em disco | `guardar_relatorio` (`dev-supervisor/relatorios/<data>.md`) | o relatório nasce só do ledger e do registo das tarefas (números, nomes e códigos: nenhum texto de fonte) e passa por `Redator.texto` |
| As reservas de replay da V6 | `ReservasDeReplay.reservar` (`dev-supervisor/replays.jsonl`, por `RegistoJsonl`) | só ids de tarefas (pela porta dos nomes) e datas |
| Filhos (argv) | o Supervisor | só valores do Supervisor e nomes que passaram a porta dos nomes (abaixo); e, na V1, o session_id do `--resume`, tirado do stream já sanitizado e só na forma `_SESSAO` (letras, algarismos e hífenes) |
| A tarefa | `preflight` | sanitizada à entrada (`ctx.tarefa`); a original não circula |
| O wrapper | `dev-supervisor.ps1` | a tarefa e todos os outros valores recebidos (os ids, a base, os modelos) vão pelo stdin do processo, num objeto JSON, em memória (`--argumentos-stdin`); a linha de comando, que qualquer processo lê, só leva interruptores fixos; os argumentos leem-se no próprio script, sem `param()` (o PowerShell não faz binding nenhum antes dele), e tudo corre dentro de um `try` com mensagens fixas: nenhum erro mostra um valor recebido (quem os valida e explica é o Python) |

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

A V2 acrescenta escritas Git do próprio Supervisor, avaliadas antes de a fase
entrar (roadmap §11) e aprovadas pelo João
([decisão de 2026-10-05](../decisoes/2026-10-05-dev-supervisor-v2-escritas-git.md)).

**As formas exatas.** São todas da `EscritasGit`:

- a branch e a worktree de uma tarefa, só `sup/*` e a partir de um commit;
- o commit da árvore revista: `commit-tree` e `update-ref` com o valor
  antigo, e o índice da worktree posto nesse commit (`read-tree`, que a
  retoma refaz se o processo morreu antes dele);
- e, só no `--limpar` de uma tarefa fechada (pós-V6), a única forma que
  apaga: `update-ref --no-deref -d` com a ponta esperada (o commit da
  tarefa ou a base; uma INTEGRATED só com a ponta em `main`): um commit
  alheio entretanto recusa e a ref fica, e uma ref simbólica sai ela, nunca
  o que aponta. A worktree não sai por git nenhum (o `worktree remove`
  apaga recursivamente o que apareça depois da sua verificação): já mudada
  para um nome que só o Supervisor conhece e verificada limpa (a evidência
  arquivada na tarefa ficheiro a ficheiro, sem substituir, igual byte a
  byte à já arquivada e sem ligações simbólicas, ou recusa antes de
  qualquer escrita; um ficheiro alterado ou novo a recusar e a pasta a
  voltar intacta; os ignorados numa pasta criada na hora com `mkdir`
  exclusivo, sem nome em sink nenhum e sem ligação simbólica no caminho; o
  estado lido outra vez), sai ficheiro a ficheiro — o bytecode, cada
  ficheiro do commit conferido com o blob do índice (os bytes, ou com
  CRLF→LF) e apagado pelo próprio handle que o conferiu (em Windows com
  partilha zero: ninguém o escreve, substitui nem renomeia entretanto, e
  aberto por outro recusa; em POSIX pelo fd, com o inode conferido antes
  do `unlink`), e o `.git` em último — e pasta a pasta com `rmdir`, que
  não é recursivo: o que apareça entretanto (um ficheiro, uma ligação)
  fica, a limpeza para e a seguinte recusa. Os guardados enchem uma pasta
  de nome privado (aleatório) que só no fim passa a `.guardados`. O
  git-dir da worktree sai da mesma maneira, tudo verificado antes de
  qualquer `unlink` (comparações byte a byte, sem cache), a evidência
  primeiro e o `HEAD` e o `gitdir` em último; o arquivo da evidência
  verifica tudo antes de copiar o que quer que seja. O residual em POSIX
  (um processo que troque um ficheiro do commit no instante entre a
  conferência do inode e o `unlink`, numa pasta cujo nome não conhece)
  está fora do modelo. Só sob o trinco da tarefa. Um
  teste estrutural garante que a `EscritasGit` não tem `remove`, `-D`,
  `--force` nem `prune`, e que o `-d` leva `--no-deref` e a ponta.

Cada forma valida a branch e os SHAs antes da primeira escrita. A base de
uma tarefa nova passa a porta dos nomes antes do primeiro `git`, e com
`--criar` o run só recebe o `--complexa`: um modelo escolhido à mão iria
para os seus argumentos. Nenhuma forma corre hooks do repositório, porque
`core.hooksPath` aponta para uma pasta vazia.
Não há push, merge nem reset. A ref da tarefa tem de ser uma ref simples, e
o `update-ref` corre com `--no-deref`: uma ref simbólica (`sup/<id>` →
`main`) nunca desvia o commit.

**O commit.** Só se commita depois de READY, e só se a worktree, fotografada
outra vez, ainda for a árvore que o Codex reviu. Essa fotografia é feita
numa base de objetos isolada, como a do run: um ficheiro que apareça depois
da review (um segredo, por exemplo) nunca chega à base partilhada. Um commit
feito antes de o READY ficar registado (o processo morreu entre um e outro)
só se reconhece se for o que o próprio Supervisor criou: o SHA que ele
regista no registo das tarefas entre o `commit-tree` e o `update-ref`, para
um run desta tarefa que acabou em APPROVE (no `run.json` e no ledger), com a
worktree ainda na árvore revista. O índice só pode estar no commit ou na
base, e na base volta a pôr-se no commit.

**O run.** O run de cada tarefa é a cópia do Supervisor da própria worktree,
um filho no Job Object, com as suas guardas, e o G5 mantém-se. Essa cópia
tem de ser, linha a linha, a que o humano lançou: uma base com outra
versão, ou uma worktree que a mudou, fica BLOCKED sem correr nada. Corre uma
tarefa de cada vez, com um trinco global. Uma tarefa nasce de uma vez: o
texto, o journal e o estado preparam-se numa pasta escondida, que um rename
põe no lugar.

**A retoma.** Uma tarefa retoma-se do seu último run com checkpoint, e o
que esse run deixou registado manda. Só contam os runs da própria tarefa: o
id dela vai no checkpoint, no `run.json` e no ledger, e um run de outra
tarefa na mesma worktree (um run à mão, por exemplo) nunca decide por ela. Um run decidido (com `run.json`, ou o
checkpoint num estado final) nunca leva outro run por cima: a decisão
regista-se como se o run tivesse acabado à vista, mesmo que o processo tenha
morrido antes de a ver, e só uma decisão que a quota impôs se retoma. Um run
sem checkpoint morreu antes de correr um agente ou um teste, e não conta. Os
checkpoints e o `run.json` escrevem-se de uma vez, por um provisório e um
rename.

Dentro do run, uma retoma só aceita uma árvore com trabalho num run da mesma
worktree, numa branch de tarefa, e repõe o último passo confirmado no
checkpoint. Um passo do Claude interrompido só se repete depois de o stream
cortado passar a auditoria do perfil e a do protocolo: a conclusão pode
faltar, o resto conta como num stream inteiro, a falta do init incluída, e só
um stream vazio não tem o que auditar. Uma decisão humana já imposta antes de
o processo morrer não se apaga na retoma. As tentativas que o passo
interrompido chegou a começar contam para o orçamento, e cada ronda
retoma-se uma vez.

**O fecho.** `--anotar integrado` só fecha uma tarefa READY cujo commit
revisto já está em `main`; a recusa não escreve nada no ledger. O fecho de
uma tarefa faz-se com o trinco global, como a retoma: uma retoma ao mesmo
tempo nunca a reabre por baixo da decisão.

**Os lotes (V2.5).** Várias tarefas correm ao mesmo tempo, cada uma com a
sua worktree, a sua branch, o seu run e o seu trinco; o trinco global passa
a ser o do escalonador (um lote ou uma tarefa de cada vez a entrar), e uma
tarefa IMPLEMENTING só se dá por morta pelo seu próprio trinco. O
paralelismo decide-o o Supervisor, por regras: o texto da tarefa só entra
como caminhos (entre crases ou soltos, com cara de caminho) que existem no
repositório com esse nome exato e passam a porta dos nomes, e a classificação vem da skill `mra-change-impact`: código
do repositório, por isso corre na sandbox dos testes, com uma pasta vazia
como workspace, como filho do Supervisor, e a resposta só vale inteira (o
esquema, os domínios, um caminho a caminho). Sem caminhos, com um caminho
sensível ou com cara de segredo, com a skill a pedir um humano, sem
classificação ou com um caminho por classificar, a tarefa corre sozinha. A
prova de independência fecha-se depois dos runs: duas tarefas que correram
ao mesmo tempo só se fundem se tocaram ficheiros distintos; senão a segunda
repete-se por cima da ponta, sozinha. Os ids das tarefas nunca começam por
`lote-`, e cabem na repetição (`-s`). O limite de concorrência só desce (a
memória) e nunca volta a subir num lote; o Ctrl+C chega a cada run por um
pedido de cancelamento.

A integração acrescenta formas Git, todas na branch do lote (`sup/lote-*`):
a árvore de um merge calculada na base de objetos (`merge-tree
--write-tree`), o commit de merge (`commit-tree` com dois pais), a ref
avançada com o valor antigo, e a worktree do lote posta no commit
(`read-tree --reset -u`), e só se a worktree, ficheiros e índice, ainda
for exatamente o commit de onde vem (a ponta validada, ou o candidato): a
árvore fotografada numa base isolada e o índice comparado com esse commit;
uma alteração feita a qualquer momento na worktree do lote, em disco ou só
no índice, nunca se escreve por cima, e pára a integração com tudo intacto;
um ficheiro que o commit de destino acrescenta e que já exista no disco (um
ignorado, que a fotografia não vê) também a pára.
O candidato fica registado antes de a ref avançar e só se esquece depois de
a worktree pousar: uma morte entre o avanço e o fim da validação, ou entre
o recuo e o pousar, retoma-se (também na primeira integração, em que a
ponta validada é a base). As formas que avançam ou recuam uma ref só
aceitam `sup/lote-*`, e o estado do lote tem de apontar para a sua. Uma tarefa que não
integra (a repetição não chegou a READY, a validação chumbou) fica fora, e
as seguintes continuam; a ref recua ao validado. A repetição (`-s`) nasce
marcada com o lote, a tarefa que repete e a ponta, e só essa se adota; uma
tarefa adotada numa criação retomada tem de ter o texto guardado igual ao
do ficheiro, porque é o guardado que o run recebe. Um risco `critical` da
skill (autorização, contratos) isola a tarefa; uma dependência semântica
entre ficheiros de domínios distintos é a dívida declarada no roadmap
(§7, V2.5). A única ref que o Supervisor move para trás
é a do lote, com o valor antigo, e só do commit candidato que ele próprio
acabou de criar e cuja validação chumbou; a branch de cada tarefa nunca se
toca. A revalidação é o preflight e a baseline da V0 na worktree do lote,
numa base de objetos isolada. O lote nasce de uma vez: as tarefas e a
worktree primeiro, o estado no fim; a marca do lote nasce com cada tarefa,
e o que uma morte a meio deixou (uma tarefa marcada, a branch do lote na
base, com ou sem a pasta) adota-se. O id do lote cabe em `sup/lote-<id>`
antes de se criar o que quer que seja. Nada se apaga.

**O PR (V3).** Em READY, o run aprovado copia-se para a pasta da tarefa e o
`PR.md` nasce do journal e desse run, pela fronteira: título, alterações,
testes, gates, review e revisões, riscos, checklist. Nenhuma chamada ao
`gh`: o comando fica escrito para o humano. Um PR remoto não está
autorizado.

**O pacote de contexto (V4).** A prompt do Claude ganha uma secção com o
mapa do projeto e as fontes do Nível 2 que a skill `mra-change-impact` liga
aos caminhos da tarefa, dentro de um orçamento. É conteúdo do repositório
(já na worktree do Claude), entregue como dado pela fronteira; o que não
entra por omissão (lojas, Nível 3, estado, env) fica dito, e nada se deriva
daí. A seleção é determinística (as regras da skill, que são um caminho
sensível) e o manifesto vai para a evidência, para o ledger e para o Codex.
Um pacote errado esconde contexto, não o inventa: o Claude continua a ler o
repositório, e o Codex nomeia a falta.

**O Planner e o routing (V5).** A rota é uma tabela em código: a classe
declarada e os sinais da classificação da skill, que só sobem a rota. O
Planner é mais um filho Claude com o perfil mais apertado (só `Read`,
`Grep`, `Glob`; escritas negadas), auditado como o implementador e ainda
pelo Git e pela árvore (uma fotografia antes e depois); o seu contrato é um
dado, validado fechado, e o implementador recebe-o como tal, nunca por cima
do AGENTS.md. Opus só por routing. Nenhum Planner em rotas triviais ou
normais sem uma escalada registada (um BLOQUEADO, uma vez). As respostas
humanas entram pela fronteira e seguem como dado. Os gates da V0 não mudam:
a aprovação do plano é um gate a mais, nas rotas de arquitetura e segurança
que o humano declara, antes de se tocar no código (numa rota que só os
sinais subiram, o Planner corre, o plano segue sem aprovação e o run pára
no fim para o humano, com o diff na mão — `rota-subida-pelos-sinais`, ou
`caminhos-sensiveis` se um foi tocado; decisão do João de 2026-10-07, com
6/6 aprovações reais a terem sido formalidades; os outros gates que ficam:
o HUMAN do Codex, o limite de revisões, a decisão final).

**O relatório e o replay (V6).** O relatório lê o ledger e o registo das
tarefas (estados e contagens) e escreve números, nomes e códigos; não lê
nem transcreve a evidência dos runs. O replay é uma tarefa como as outras
(a mesma máquina de estados, os mesmos gates, a mesma branch `sup/*`), na
base de uma tarefa passada e com a classe `replay`, fora das métricas: nunca
toca na branch original nem em `main`, e tem uma quota diária explícita
(a unidade é o run, reservada sob trinco num registo próprio antes de
qualquer agente, nunca pelo ledger) e um horário (verificado no preflight
e sempre que um agente arranca), para não competir com o trabalho real; a
worktree de um replay registado só corre como esse replay, com o texto
registado, na base guardada, com a quota e o horário que ficaram com a
tarefa. A base de um replay é a árvore da base original com as pastas do
Supervisor e das skills de agora (`mktree` + `commit-tree`, um commit sem
ref até a branch nascer): o Supervisor que corre é o que se lançou. Nenhuma
política muda por si: as propostas do relatório são decisões humanas (§16).

As garantias do §3 e o critério do §7 não mudam. A exceção é a declarada: o
«nada é commitado» da V0 passa a «só o Supervisor commita, localmente, a
árvore revista».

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
- Uma escrita Git nova do Supervisor é uma forma nova na `EscritasGit`, e
  pede uma decisão humana como a de 2026-10-05. O teste estrutural das
  escritas falha se aparecer outra.
- Uma fonte nova entra por uma das duas portas: o conteúdo pelo `correr()` (ou
  sanitizado à entrada, inteiro), um nome pela `nomes_com_segredo`.
- Um formato novo de segredo muda o §4 (decisão humana) e o código, com testes
  em todas as formas do `FronteiraDeConfianca.formas`.
- Um evento, um bloco ou um item novo num CLI fica fora do vocabulário até
  entrar na `Gramatica` desse agente, com um registo real a prová-lo.
- Cada fase nova do roadmap avalia a sua superfície contra este modelo antes
  de entrar (roadmap, §11).
