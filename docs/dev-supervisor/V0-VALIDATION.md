---
type: validation
project: MRA Dev Supervisor
phase: V0
status: bloqueada — HUMAN BLOCKER na r8, à espera de decisão humana
updated: 2026-10-05
---

# MRA Dev Supervisor — Validação de fecho da V0

Registo factual da validação da V0 e, quando fechar, baseline do V0.5. O que a
V0 garante, e o que não promete, está no [modelo de ameaças](THREAT-MODEL.md);
as fases e os gates, no [roadmap](ROADMAP.md) canónico.

**Estado: bloqueada (HUMAN BLOCKER).** A r6 foi uma falha de abstração; o
João aprovou a ronda 2 por construção e a regra da r7. A r7 fechou duas das
quatro classes (derivação em bruto e chaves privadas); a ronda 3, autorizada
pelo João só para os cinco findings da r7, fechou quatro deles. A r8 (GPT-6
Sol, XHigh) encontrou um MEDIUM em G10, na mesma raiz do finding 3 da r7: pela
regra da r8, sem r9 nem patches, a V0 termina em HUMAN BLOCKER (ver «r8»,
abaixo). O fecho (commit validado, smoke e E2E no HEAD final, veredito da
review independente, merge local em `main`) acrescenta-se a este registo no
próprio merge.

## Critério de fecho

O do roadmap (V0, «Saída») e o do modelo de ameaças (§7): suite da ferramenta
verde; smoke real PASS e E2E real APPROVE no HEAD final, com as versões de
`VERSOES_VALIDADAS`; review Codex independente de `main...HEAD` com o modelo
de ameaças explícito e veredito READY TO MERGE (0 BLOCKER e 0 HIGH dentro do
modelo, nenhum MEDIUM que quebre um invariante central); no máximo duas rondas
de correção depois da refatoração da fronteira de confiança.

## Rondas de review independentes

| Ronda | Data | Veredito | O que trouxe |
|---|---|---|---|
| r1–r3 | 02–04/10 | NOT READY | redação depois de serializar; corpo de chave fora do hunk; Ctrl+C entre o `Popen` e o job |
| r4 | 05/10 | NOT READY | JSON citado num texto; prompt do Codex sem interpretar JSON; `-Tarefa` num temporário; dry-run sem redação; linha inválida no stream do Claude só como alerta |
| — | 05/10 | — | refatoração: fronteira de confiança única (`b985280`) e modelo de ameaças (`cad66cf`) |
| r5 | 05/10 | NOT READY | valores derivados de pedaços em bruto (cauda de stderr, nome de uma falha de teste); última linha curta de uma chave repartida; linhas vazias e tipos desconhecidos aceites nos dois protocolos. Os cinco findings da r4 ficaram fechados (o 1 e o 5 só no caso original) |
| r6 | 05/10 | NOT READY | review da ronda 1 de 2 (`d222868`, `c79c115`: derivar só da fonte sanitizada por inteiro; vocabulário fechado nos dois protocolos). Voltaram os quatro tipos da r5: um nome de suite derivado do nome de um ficheiro alterado, em bruto (G1, BLOCKER); o corpo de uma chave numa forma fora das heurísticas, numa continuação (`Resultado: {"texto": "AQID…"}`) e antes de um terminador sem cabeçalho (G2, BLOCKER); o erro de leitura de `--ficheiro-tarefa` impresso num traceback, fora da Consola (G1, HIGH); blocos aninhados e campos fora da forma aceites no Claude, e sessões misturadas (`thread.started` repetido) aceites no Codex (G10, dois MEDIUM bloqueantes). Só o finding 5 da r5 (o link) ficou fechado |

| — | 05/10 | — | decisão do João: ronda 2 por construção (opção A) e a regra da r7 |
| r7 | 05/10 | NOT READY | review da ronda 2 (`a875d94`, `899ff17`), a última. Fechadas: a derivação de nomes (r6 #1) e os corpos de chave (r6 #2). Abertas: o wrapper de PowerShell mostra um token num erro de drive (G1, HIGH); as linhas de um valor do ambiente com espaços nas pontas ficam em claro (G1, HIGH); uma exceção no leitor deixa aprovar um stream malformado, sessões que a sanitização iguala passam por uma, campos lidos fora da forma (G10, três MEDIUM bloqueantes) |

| — | 05/10 | — | decisão do João: ronda 3, só os cinco findings da r7; r8 só com o GPT-6 Sol em XHigh; um MEDIUM central na r8 termina em HUMAN BLOCKER |
| r8 | 05/10 | NOT READY | review da ronda 3 (`b6b1eee`, `308da43`), GPT-6 Sol / XHigh. Fechados os findings 1, 2, 4 e 5 da r7. Aberto o 3: o `correr()` espera no máximo 10 s pela thread de leitura e devolve sem ver se ela acabou; uma linha depois da conclusão que leve mais do que isso a processar fica fora da decisão, e a fase do Codex pode aprovar (G10, MEDIUM central) |

A r5 correu duas vezes: a primeira morreu com «Selected model is at
capacity» (transitório, como já tinha acontecido na r4). A r6 morreu assim
cinco vezes com o `gpt-6-sol` e correu com o `gpt-6-astra` (xhigh, o mesmo
prompt e o mesmo modelo de ameaças).

## Falha de abstração (r6)

Os cinco findings da r6 reproduzem-se contra `c79c115` (verificado à parte,
antes desta entrada). Cada tipo volta pela mesma razão: a garantia é cumprida
por uma lista de casos, e cada review encontra o caso seguinte.

| Tipo (r5 → r6) | Porque volta | Construção que fecha a classe |
|---|---|---|
| Derivação em bruto (G1) | a regra de derivação depende de cada sítio que deriva um valor a lembrar-se dela | sanitizar à entrada de cada fonte não confiável (git, nomes de ficheiros, CLIs, testes); um nome ou caminho que o Redator mude não se usa: é HUMAN |
| Corpo de chave fora dos marcadores (G2) | a continuação e o terminador sem cabeçalho dependem de reconhecer a forma do corpo, e há sempre outra forma | decidem só os marcadores: de uma chave aberta até ao terminador sai tudo, em todas as unidades; um terminador sem cabeçalho leva tudo o que o antecede na sua unidade. Sem heurísticas de corpo. Custo: uma chave truncada num stream leva o resto do stream e o run fica HUMAN (o protocolo deixa de se ler); o código do produto em `main` não tem nenhum marcador PEM |
| Protocolo (G10) | dois leitores escritos à mão, cada um com as suas verificações, só ao primeiro nível | uma gramática para os dois (`Protocolo`: abertura, trabalho, conclusão, falhas, sessão) e a forma e o vocabulário verificados em toda a profundidade do evento |
| Sinks fora da fronteira (G1) | o inventário AST vê chamadas, não a saída automática de uma exceção | um ponto de entrada guardado: a tarefa lê-se dentro da proteção do `executar`, e um `excepthook` passa qualquer exceção pela Consola; um teste do CLI inteiro com um token em cada argumento |

As quatro construções entraram em `a875d94` (código e testes) e `899ff17`
(modelo de ameaças), na ronda 2 aprovada pelo João.

## r7: a regra do João

A regra (2026-10-05): um finding da mesma classe só se aceita como dívida se
estiver claramente fora do modelo ou não violar um invariante central; se
demonstrar uma violação concreta de algo que a V0 promete proteger, a V0
termina em HUMAN BLOCKER.

| Finding da r7 | Classe | Violação concreta | Verificado à parte |
|---|---|---|---|
| 1. `GetUnresolvedProviderPathFromPSPath` lança com o valor recebido (um drive chamado `ghp_…`), e o PowerShell mostra-o | saída fora da fronteira (r6 #3) | G1: um token do §4 na consola, contra «o wrapper nunca mostra um valor recebido» | — |
| 2. `len(linha.strip()) >= 8` deixa a linha ` shortpw ` (9 caracteres) de um valor com várias linhas | formas de um valor do ambiente (mecanismo novo da ronda 2) | G1: o §4 diz «8 caracteres ou mais», sem tirar os espaços | — |
| 3. `{"type": "turn.completed", "thread_id": []}` rebenta o leitor depois de contar a conclusão; o `correr()` não propaga a exceção e a fase do Codex dá APPROVE | protocolo (r5 #4, r6 #5) | G10: APPROVE com um stream que o leitor não conseguiu ler | sim: `problemas=[]`, revisão APPROVE |
| 4. Duas sessões com ids com cara de token ficam as duas `<redigido>` e passam por uma | protocolo | G10: «uma só sessão» | — |
| 5. `permission_denials: "Bash"` e `aggregated_output: 42` passam a gramática | protocolo (r6 #4) | G10: um campo que o Supervisor lê fora da forma | — |

Os findings 1 e 3 demonstram violações concretas de garantias da V0 (G1 e
G10): pela regra, HUMAN BLOCKER. Nada entrou em `main`.

Verificações em `899ff17`: suite da ferramenta 221 testes OK com
`-X dev -W error`; smoke real 14/14 (`20261005T151440Z-smoke-feat-dev-supervisor`);
E2E real APPROVE em 3m19s (`20261005T151532Z-sup-e2e-r7`); os 46 streams reais
gravados (23 do Claude, 23 do Codex) passam a gramática nova, menos o da falha
real por capacidade do modelo, que a gramática rejeita como deve. A r7 correu
com o `gpt-6-astra` (xhigh); a primeira tentativa parou no limite de uso do
Codex e correu outra vez depois da reposição.

## Verificações registadas até aqui

- Os casos novos da fronteira falham contra o redator de `e2303f1`: das 21
  formas de codificação do `FronteiraDeConfianca`, o redator anterior deixava
  passar 16; o da refatoração, nenhuma.
- Todos os streams reais gravados nos smokes e E2E de 02–05/10 (22 do Claude,
  22 do Codex) cumprem os protocolos com vocabulário fechado; o único problema
  é o do run de 05/10 em que o modelo do Codex estava «at capacity»
  (`turn.failed`), já decisão humana antes.
- Os CLIs reais (claude 2.1.289, codex 0.159.3) não emitem linhas vazias no
  stream: tratá-las como inválidas não cria falsos HUMAN.

## r8: a análise pedida pela regra

- **Finding:** `correr()` junta cada thread de leitura com
  `thread.join(timeout=ESPERA_DA_MORTE)` (10 s) e devolve sem verificar se ela
  terminou; quem chama (`fase_codex`, `correr_claude`) decide com o que o
  leitor viu até ali. Se as linhas depois do `turn.completed` levarem mais de
  10 s a processar, `leitor.problemas` ainda está vazio e uma revisão APPROVE
  conta. O reviewer reproduziu-o com um leitor atrasado 11 s.
- **Garantia violada:** G10 (os protocolos são fail-closed; a conclusão é o
  último evento) e, com ela, «um APPROVE só com evidência íntegra».
- **Nova classe ou recorrência:** recorrência da raiz do finding 3 da r7: o
  destino da thread de leitura não entra na decisão. Na r7 a thread morria
  com uma exceção sem ninguém ver; na r8 ainda está a trabalhar sem ninguém
  ver. A ronda 3 fechou o primeiro caminho (o leitor é total), não o segundo.
- **Porque escapou à ronda 3:** a correção do finding 3 ficou, como a ronda
  pedia, no sítio que o finding apontava (o leitor); a espera limitada no
  `correr()` é um mecanismo do G11 (não pendurar o supervisor num neto que
  segure os pipes) e não foi vista como parte do caminho da decisão; os testes
  usam leitores rápidos, e o caso só aparece com uma linha que leve mais de
  10 s a processar.

Verificações em `308da43`: suite da ferramenta 230 testes OK, também com
`-X dev -W error` (zero avisos); nenhum processo órfão depois da suite;
`git diff --check` limpo; smoke real 14/14
(`20261005T163446Z-smoke-feat-dev-supervisor`); E2E real APPROVE em 2m59s
(`20261005T163535Z-sup-e2e-r8`); refs e worktree da feature iguais antes e
depois do smoke e do E2E; os 46 streams reais gravados passam a gramática,
menos o da falha real por capacidade. Cada um dos cinco findings da r7 tem um
teste regressivo que falha contra `899ff17` (23 falhas) e passa em `308da43`.
