---
type: roadmap
project: MRA Dev Supervisor
status: active
updated: 2026-10-04
current_stage: "Fecho da V0; a seguir V0.5, com C1 em paralelo"
---

# MRA Dev Supervisor — Roadmap

Roadmap da ferramenta interna de desenvolvimento do Mail Reply Assistant. Não é
o roadmap do produto ([`ROADMAP.md`](../../ROADMAP.md)) e não o substitui: os
dois não se misturam.

> **Estado deste documento:** canónico e normativo para o Dev Supervisor desde
> 2026-10-04. Mudar a visão, os princípios, a ordem das fases ou os gates
> humanos exige nova aprovação humana registada aqui, pela política do
> [`AGENTS.md`](../../AGENTS.md). No próprio Supervisor, `docs/dev-supervisor/`
> é caminho sensível: um diff que lhe toque é sempre decisão humana.
>
> **Aprovação:** João Carvalho, 2026-10-04, no pedido de fecho da V0, sobre a
> proposta que pediu a 2026-10-03. Âmbito: este roadmap; o roadmap do produto
> não muda. Excerto fiel: «Considera **aprovada** a arquitetura geral do
> roadmap.» A mesma decisão fixa a ordem canónica das fases (§12), o princípio
> central (§1) e a North Star (§3), e pede dois esclarecimentos, incorporados
> nesta versão: o C1 é orientado por lacunas (§7) e a governação fica
> protegida antes de aumentar a autonomia (§5).

As fases são **gates de capacidade, não datas**. Uma fase só avança quando cumpre
os seus critérios de saída. Os dados de uso podem justificar reordenar, fundir
ou cortar fases, sempre com decisão humana registada (§16); mudar a visão, os
princípios ou os gates humanos exige nova aprovação.

---

## 1. Visão

Princípio central, aprovado a 2026-10-04:

> O Dev Supervisor existe para minimizar o trabalho manual do João na
> construção do MRA e acelerar concretamente o desenvolvimento, mantendo ou
> aumentando qualidade, segurança e controlo.

Hoje:

```
João → ChatGPT → Claude → João → ChatGPT → Codex → João → Claude → …
```

Destino:

```
João define o objetivo
  → Supervisor coordena Planner / Implementer / testes / Reviewer
  → João intervém só em decisões genuinamente humanas
  → resultado pronto para integração
```

Numa tarefa normal: **um input inicial e uma decisão final**. Numa tarefa
complexa: o objetivo, os gates de decisão genuína e a decisão final.

## 2. Princípios

1. **O Supervisor é código determinístico**, não um LLM. Máquina de estados,
   limites, Git, testes, sandbox, evidência, quotas, retries, timeouts, trincos,
   gates e decisão de parar ou escalar são código. Os LLMs aconselham, planeiam,
   implementam ou reveem, sem controlo da orquestração.
2. **Quatro papéis, não mais:** Planner, Implementer, Reviewer e Supervisor (§4).
   Nada de swarm, votação, «agentes CEO/QA/PM» nem debate entre agentes.
3. **Fail-closed.** Na dúvida, HUMAN. O Supervisor só agrava decisões, nunca as
   alivia, e nunca inventa sucesso.
4. **A solução menor que elimina trabalho humano real.** Cada camada tem de
   provar, com dados, que reduz intervenções sem piorar os guardrails (§3).
5. **Medir desde o primeiro uso real** (V0.5), não só numa fase tardia.
6. **Os invariantes de segurança da V0 nunca regridem.** Cada superfície nova é
   avaliada antes de entrar (§11).
7. **Só as subscrições já pagas.** Nenhuma API paga sem decisão humana futura.
8. **Nada de irreversível sem gate humano.** Merge, deploy, push e publicação
   ficam humanos; não se automatizam só para poupar um clique.
9. **O MRA primeiro.** Nada de generalização, cloud ou SaaS antes de o valor
   estar provado no MRA.

## 3. North Star e guardrails

**North Star: Intervenções de Coordenação por Tarefa Entregue com sucesso (ICT)**
— *Coordination Interventions per Successfully Delivered Task*.

- **Tarefa entregue:** chegou a READY e o João integrou-a sem reescrever código.
  Edições cosméticas e a mensagem de commit não contam como reescrita.
- **Intervenção de coordenação:** qualquer ação humana entre o input inicial e a
  decisão final que não seja uma decisão genuína. Por exemplo: copiar ou colar
  output, transportar findings, reescrever uma prompt, relançar, escolher
  modelo, criar uma branch ou worktree, fazer um commit intermédio, limpar um
  trinco, corrigir o ambiente ou colar contexto que devia estar no repo.
- **Gate de decisão** (produto, arquitetura, segurança, âmbito, não convergência)
  conta à parte (GDT, gates por tarefa). No fecho, o João classifica cada gate
  como *necessário* ou *desnecessário*. Um gate desnecessário é um **falso
  HUMAN**.

O objetivo é ICT → 0. Os gates genuinamente humanos contam-se à parte: são
legítimos e não se eliminam artificialmente. A ICT nunca melhora à custa dos
guardrails:

| Guardrail | Regra |
|---|---|
| Regressões escapadas | Defeitos atribuídos à tarefa e descobertos depois da integração (janela de 14 dias). Não podem subir face à baseline do V0.5; P0 escapados = 0 |
| Qualidade à primeira | Taxa de APPROVE à primeira e rondas médias por tarefa: não pioram quando uma camada entra |
| Falsos HUMAN | Percentagem de gates desnecessários: tem de descer |
| Lead time | Mediana de intake → READY: não cresce sem justificação |
| Quota | Tokens Claude + Codex e invocações por tarefa; custo extra = 0 € |
| Fiabilidade | Taxa de FAILED, BLOCKED e INTERRUPTED não recuperados |

## 4. Arquitetura alvo

```
            intake (texto + classe opcional)
                        │
             ┌──────────▼───────────┐
             │ SUPERVISOR (código)  │  estados · journal · limites · Git
             │                      │  sandbox · testes · evidência · ledger
             └──┬──────┬──────┬─────┘  routing · gates · trincos · redação
                │      │      │
     ┌──────────▼┐ ┌───▼────────┐ ┌▼────────────┐
     │ Planner   │ │Implementer │ │ Reviewer    │
     │ Opus,     │ │ Sonnet;    │ │ Codex,      │
     │ só leitura│ │ só ficheiros│ │ read-only,  │
     │ e seletivo│ │ sem shell  │ │ sessão nova │
     └───────────┘ └────────────┘ └─────────────┘
       contrato JSON   diff na árvore   contrato JSON
       PLAN_READY |                     APPROVE | REVISE |
       HUMAN_DECISION_REQUIRED          HUMAN
```

- **Planner** (normalmente Opus): só em tarefas que o justificam (V5). Lê o
  repositório, mas nunca edita. Devolve um contrato validado: problema, contexto
  usado, opções, tradeoffs, recomendação, riscos, decisões humanas necessárias,
  plano, critérios de aceitação, âmbito provável, implementador recomendado e
  nível de review.
- **Implementer** (normalmente Sonnet): edita ficheiros a partir de uma tarefa ou
  plano suficientemente definidos e responde a findings objetivos. Não controla
  testes, Git, merge nem deploy.
- **Reviewer** (Codex, independente): revê a implementação e a evidência, procura
  regressões e bypasses e devolve um contrato estruturado. Não modifica a
  implementação.
- **Supervisor:** coordena os outros três, escolhe o caminho, mantém os
  invariantes, impede loops e controla os gates.

**Máquina de estados alvo** (V1 introduz o núcleo; V2 completa-a):

```
CREATED → PREPARING → [PLANNING] → IMPLEMENTING → TESTING → REVIEWING → READY
                                         ▲            │          │
                                         │  falhas de │          │ REVISE
                                         │  testes    │          │ (dentro do
                                         └────────────┴── REVISING  orçamento)
READY → INTEGRATED | REJECTED                (decisão humana)

De qualquer estado ativo:
  → WAITING_HUMAN  (decisão necessária; retoma com a resposta)
  → BLOCKED        (precondição externa: quota, autenticação, baseline,
                    sandbox, trinco; retoma quando a condição se resolve)
  → FAILED         (erro ou orçamento esgotado sem resultado útil; terminal)
  → CANCELLED      (pedido humano; terminal)
  → INTERRUPTED    (o processo morreu; detetado no arranque e retomado
                    no último passo confirmado no journal)
```

**Estado persistente:** cada tarefa tem um journal append-only, escrito antes de
cada transição. O ledger de métricas fica no git-dir comum (V0.5) e sobrevive à
remoção das worktrees. A evidência de cada run fica, como na V0, no git-dir da
worktree.

## 5. Estado atual — V0

Factos verificados no fecho da V0, 2026-10-04, e na refatoração da fronteira
de confiança, 2026-10-05. O registo da validação final (commit, versões dos
CLIs, testes, smoke, E2E, review e dívida) está em
[`V0-VALIDATION.md`](V0-VALIDATION.md), que é a baseline do V0.5. O modelo de
ameaças da V0 (garantias, formatos suportados, o que fica fora, critério das
reviews) está em [`THREAT-MODEL.md`](THREAT-MODEL.md).

**Implementado** (`tools/dev_supervisor.py`, só biblioteca padrão; `tools/dev-supervisor.ps1`;
`tools/test_dev_supervisor.py` com agentes falsos; [`tools/README.md`](../../tools/README.md)):

- Uma passagem: preflight → baseline → Claude (1×) → guardas → testes → Codex
  read-only (1×) → APPROVE / REVISE / HUMAN → relatório. Saídas 0, 10, 20, 30
  (ABORT) e 130 (cancelado). Nada é commitado nem enviado.
- **Preflight fail-closed.** Só corre numa worktree ligada do MRA (a que contém
  esta cópia de `tools/`), numa branch que não seja protegida, com a árvore
  limpa e sem operação git a meio. Recusa ficheiros sensíveis (versionados,
  novos e ignorados), seletores git que redirecionem a worktree, a recursão
  (`MRA_DEV_SUPERVISOR_ATIVO`), uma autenticação que não seja das subscrições e
  uma sandbox que não isole (sonda de rede e de escrita no git-dir em cada run).
  A baseline tem de estar verde e não pode deixar ficheiros sensíveis.
- **Claude:** `-p --restricted --permission-mode dontAsk`, só `Read, Grep, Glob,
  Edit, Write`, sem MCP e sem shell. O `AGENTS.md` vai injetado na prompt. Cada
  run confirma esse perfil no stream do Claude (init e ferramentas usadas), e o
  stream é fail-closed como o do Codex (linhas, forma e tipos dos eventos, um
  init e um result, ordem, sessão); um desvio dá HUMAN, mesmo sem smoke, e o
  run pára antes dos testes e do Codex.
- **Testes:** uma allowlist fechada (a da CI mais suites por gatilho), corrida
  pelo Supervisor dentro de `codex sandbox -P :workspace`. A deteção de
  alterações ao estado depois dos testes resulta em HUMAN.
- **Codex:** `exec --sandbox read-only --ignore-user-config`, sem plugins nem
  MCP. Esquema de revisão validado localmente. Um stream fora do protocolo, uma
  revisão incoerente, um diff truncado, um binário ou um caminho sensível
  resultam em HUMAN. As fotografias da árvore escrevem numa base de objetos
  temporária; só a que passou a guarda de segredos chega à base partilhada,
  onde o Codex a lê.
- **Governação protegida** antes de qualquer aumento de autonomia: um diff que
  toque em `AGENTS.md`, `CLAUDE.md`, no mapa (`docs/project-memory/README.md`),
  no `ROADMAP.md` do produto, neste roadmap ou noutro ficheiro de
  `docs/dev-supervisor/`, nas iniciativas aprovadas, em `docs/decisoes/`, na
  CI, no deploy, em migrations, dependências, configuração de agentes ou em
  `tools/` resulta em HUMAN, mesmo com APPROVE. O mapa entrou por ser o núcleo
  do Nível 1 que todos os agentes carregam: escolha de implementação no fecho,
  já que a decisão pede «pelo menos» os roadmaps (§16).
- **Ambiente dos filhos sem credenciais.** As variáveis de faturação, com nome de
  credencial, de configuração git e da sessão-mãe são removidas.
- **Fronteira de confiança única.** Tudo o que vai para disco, consola ou
  agentes passa pelo mesmo `Redator` (a tarefa à entrada, os prompts parte a
  parte e compostos, as respostas, os streams, os erros, o dry-run); o
  wrapper entrega a tarefa por stdin, sem ficheiro temporário.
- **Processos:** Job Object com o filho criado suspenso. A morte da árvore de
  processos é verificada; o smoke prova-a com os executáveis reais (um neto
  deixado na sandbox dos testes morre com o job). Timeouts: Claude 30 min,
  Codex 15 min, cada suite 15 min.
- **Evidência** em `<git-dir da worktree>/dev-supervisor/runs/<id>/`. O
  `session_id` do Claude fica no `run.json`.
- **Modelos:** Sonnet/high por omissão, Opus com `-Complexa`; Codex
  gpt-6-sol/high. Decisão de João, 2026-10-02.

**Dados reais (4 E2E completos, 02–03/10, todos APPROVE):** foram todas
tarefas sintéticas e triviais (acrescentar 1–2 testes a `test_assistente.py`).
Duração total entre 2m04s e 5m07s. Claude entre 11 s e 1m42s. Baseline entre
43 s e 107 s, dominada pela suite `python`. Codex com cerca de 57k tokens de
entrada para um diff de 5 linhas. Não existe nenhum dado de REVISE, de HUMAN
nem de trabalho real. O E2E do fecho está em `V0-VALIDATION.md`.

**Lacunas observadas** (alimentam V0.5 e V1):

| Lacuna | Evidência | Onde se resolve |
|---|---|---|
| A evidência desaparece com `git worktree remove`; não há métricas duráveis | `Registo` grava no git-dir da worktree | V0.5 (ledger) |
| Trinco órfão depois de um crash exige limpeza manual | E2E de 02/10 morto por OOM na baseline deixou `dev-supervisor.lock` | V0.5 (deteção por pid) / V1 (journal) |
| Suites por gatilho e `test_X.py` não têm baseline: qualquer falha dá HUMAN, não REVISE | `analisar_testes` | V0.5, se os dados mostrarem falsos HUMAN |
| Um REVISE obriga a limpar a árvore e a relançar à mão (o preflight exige árvore limpa) | `preflight` | V1 |
| O Codex corre mesmo com falhas novas nos testes | `fluxo` | V1 |
| A baseline repete-se a cada run | `baseline` | V1 (uma vez por tarefa) |
| Não há leitura de quota restante; só há tokens por invocação | Eventos `result` (Claude) e `turn.completed` (Codex) | V0.5 regista tokens; um limite atingido resulta em BLOCKED |

## 6. Porquê esta ordem

Mudanças face à estrutura de partida (V0 → V9), por velocidade real de
desenvolvimento do MRA:

| Original | Aqui | Porquê |
|---|---|---|
| V0, V0.5 | V0, V0.5 | Mantidas. O V0.5 ganha o ledger: sem ele, os dados perdem-se com as worktrees e nenhum critério de saída das fases seguintes é verificável |
| V1 Context Core | **C1 Context Audit** (em paralelo com o V0.5) + **V4 Context Packs** | A migração de contexto é trabalho documental, independente do código do Supervisor e já decidida: arranca com o V0.5. O mecanismo seletivo precisa das fontes migradas e de dados sobre que lacunas causam REVISE/HUMAN, por isso vem depois do loop |
| V2 Auto-Revision | **V1** | É o maior transporte manual que ainda resta (Claude ↔ Codex). Entra aqui o journal mínimo e a retoma, porque um loop sem estado persistente não é recuperável |
| V5 Lifecycle | **V2** | Antecipada. Depois do loop, as intervenções restantes numa tarefa normal são de setup e fecho (worktree, commit, trinco, retoma): determinísticas e sem risco de LLM |
| V6 PR Ready | **V3** | Antecipada. Só depende de V2, é barata e poupa um passo em todas as tarefas |
| V3 Planner + V4 Routing | **V5** (fundidas) | A decisão central do routing (Planner ou não, Opus ou Sonnet) não existe sem Planner. Antes dele, o routing é só a flag `-Complexa`, que já existe |
| V7 Evals | **Medição contínua desde V0.5** + **V6 Optimization** | Medir no fim deixava todas as fases anteriores sem prova. O V6 fica com o replay e a recalibração |
| V8 Remote, V9 Generalização | **V7, V8** (condicionais) | Mantidas, mas só com gatilho mensurável |

**Lacuna principal da proposta original:** não existia mecanismo de medição
antes da V7, e a V0 perde a evidência quando a worktree é removida.

**Segunda lacuna:** a V0 não deixa o Claude correr testes, por isso cada falha
de teste custa uma ronda completa. O V1 manda as falhas diretamente ao Claude,
sem gastar Codex. Dar ao Claude um runner sandboxed fica adiado até haver dados
(§16).

**Automatizar o problema certo:** o V0.5 confirma se o REVISE é frequente. Se
os dados mostrarem que o custo dominante é outro (falsos HUMAN, contexto em
falta, setup), a ordem V1 → V2 → V3 → V4 pode reordenar-se por esse dado, com
decisão humana registada.

## 7. Fases

### V0 — Safe Supervisor

- **Problema:** o transporte manual de uma passagem Claude → testes → Codex, e o
  risco de agentes com shell, rede ou credenciais.
- **Valor:** uma passagem completa sem copy/paste, com evidência. É a base de
  segurança de tudo o resto.
- **Antes:** o João escreve a prompt, acompanha o Claude, corre os testes, cola o
  diff no Codex e interpreta.
- **Depois:** `.\tools\dev-supervisor.ps1 "tarefa"` numa worktree dedicada devolve
  um relatório com a decisão.
- **Scope:** o que está implementado (§5).
- **Fora de scope:** loop, commits, criação de worktrees, Planner, routing e
  contexto seletivo.
- **Dependências:** nenhuma.
- **Componentes:** `tools/dev_supervisor.py`, `dev-supervisor.ps1`,
  `test_dev_supervisor.py`, `testdata/`.
- **Human gates:** criar a worktree; tudo depois da decisão; relançar depois de
  REVISE; todos os HUMAN.
- **Guardrails:** os invariantes do §11.
- **Entrada:** —
- **Saída:** a suite da ferramenta verde; smoke real PASS no HEAD final com as
  versões de CLI de `VERSOES_VALIDADAS`; E2E real APPROVE no HEAD final; review
  Codex independente de `main...HEAD` com READY TO MERGE (sem P0/P1 abertos);
  merge local em `main` aprovado pelo João; registo em `V0-VALIDATION.md`.
- **Métricas:** duração e tokens por run (já disponíveis no `run.json` e nos
  streams).
- **Riscos:** a atualização automática do CLI muda o sentido de flags (mitigado
  pelo alerta e pelo smoke); OOM durante a baseline.
- **Dívida aceitável:** a remoção de credenciais é por nome; a proteção da
  governação é uma lista fechada de caminhos; a procura de ficheiros sensíveis
  salta `node_modules/`, `.venv/` e `__pycache__/`; a sandbox deixa o loopback
  acessível e deixa ler o disco do utilizador; o Codex lê o disco do
  utilizador; 23 testes saltam a partir do PowerShell.
- **Desbloqueia:** V0.5.

### V0.5 — Measured Dogfood (dogfood medido)

- **Problema:** não há dados de trabalho real. Construir V1+ agora era desenhar
  por hipótese.
- **Valor:** a próxima camada é escolhida pelos dados, e as tarefas reais já
  deixam de exigir transporte numa passagem.
- **Antes:** o Supervisor só correu em E2E sintéticos.
- **Depois:** tarefas reais pequenas e médias do MRA passam pelo Supervisor.
  Cada run deixa uma linha no ledger e o João anota o desfecho numa linha.
- **Scope:**
  1. **Ledger durável:** uma linha JSON por run, previsto em
     `<git-common-dir>/dev-supervisor/ledger.jsonl` (o local fixa-se à entrada
     da fase). Fica fora da árvore, redigido e sobrevive a
     `git worktree remove`. Campos: id, branch, classe
     declarada, modelos e esforço, duração por fase, tokens do Claude e do Codex,
     decisão, imposições e findings por severidade.
  2. **Anotação do desfecho** num comando curto: integrado, rejeitado ou com
     retrabalho; intervenções de coordenação; gates necessários ou falsos;
     contexto colado à mão; defeitos descobertos depois.
  3. **Correções pequenas de fricção,** só as que os dados pedirem. Candidatas
     já observadas: deteção de trinco órfão por pid; baseline sob pedido para
     as suites por gatilho, se os falsos HUMAN aparecerem.
- **Fora de scope:** loop, novos agentes, novos estados, dashboard e qualquer
  camada nova.
- **Dependências:** V0 integrada.
- **Componentes:** ledger e comando de anotação, mais as correções pontuais.
- **Human gates:** escolher as tarefas; anotar; tudo o que já era humano na V0.
- **Guardrails:** sem dados de clientes nem segredos no ledger; nenhuma tarefa de
  produção ou deploy; tarefas em `tools/` continuam HUMAN por desenho.
- **Entrada:** saída da V0.
- **Saída:**
  - ≥ 10 tarefas reais concluídas, de ≥ 3 classes (teste, bug localizado,
    feature pequena, refactor, docs), ≥ 2 delas com mais de um módulo;
  - 100% com linha no ledger e anotação;
  - 0 violações de invariantes;
  - 0 APPROVE com P0/P1 descobertos depois e por resolver;
  - cada erro interno com causa conhecida (corrigido ou registado como dívida);
  - baselines medidas para a ICT e os guardrails;
  - lista de fricção ordenada por intervenções;
  - decisão registada sobre a fase seguinte.

  Se 3 semanas de uso não chegarem a 10 tarefas, a fase fecha com ≥ 6 e a
  amostra é declarada pequena.
- **Métricas:** distribuição das decisões, ICT, GDT, falsos HUMAN, taxa de
  REVISE e natureza dos findings, duração por fase, tokens, contexto colado.
- **Riscos:** amostra enviesada para tarefas fáceis (mitigação: mínimo por
  classe); anotações esquecidas.
- **Dívida aceitável:** anotação manual; ledger sem interface.
- **Desbloqueia:** V1 (ou a reordenação que os dados mostrarem); dá dados ao C1 e
  ao V4.

### C1 — Context Audit (migração de contexto)

Trilha documental que arranca em paralelo com o V0.5. Não toca no runtime do
Supervisor.

- **Problema:** contexto durável (decisões, porquês, restrições) pode viver só
  em conversas, sobretudo do ChatGPT. Agentes e Supervisor não o veem, o João
  transporta-o à mão e as fontes podem contradizer-se.
- **Valor:** menos contexto colado, menos rework por desconhecimento e o fim da
  dependência do ChatGPT como única memória histórica.
- **Antes:** o João lembra-se do contexto e cola-o nas prompts.
- **Depois:** as fontes canónicas cobrem o contexto durável, e o mapa do Nível 2
  ([`docs/project-memory/README.md`](../project-memory/README.md)) diz o que
  carregar por tipo de tarefa.
- **Scope, orientado por lacunas** (o João não seleciona conversas para migrar):
  1. **Auditar as fontes canónicas do repositório** (`AGENTS.md`, o mapa,
     `docs/project-memory/`, `docs/decisoes/`, `docs/architecture/`,
     `docs/template/`, os dois roadmaps, `tools/README.md`) contra o código, a
     configuração e as decisões aprovadas.
  2. **Listar as lacunas:** decisões, porquês, restrições ou contratos duráveis
     de que o trabalho precisa e que nenhuma fonte canónica responde, mais os
     conflitos entre fontes. A lista diz que conversas procurar, e não o
     contrário.
  3. **Só então consultar e sumarizar as conversas relevantes** para cada
     lacuna, pelo acesso que o João disponibilizar (uma exportação integral, por
     exemplo, sem triagem prévia). Nenhum agente acede ao ChatGPT por conta
     própria.
  4. **Migrar só conhecimento durável, útil, ainda não documentado, conciso e
     canónico.** Cada item vira candidato em `docs/project-memory/inbox/`, com a
     lacuna a que responde, a origem, a fonte canónica de destino e os
     conflitos encontrados.
  5. Cada candidato aprovado pelo João é promovido ao documento responsável,
     pela governação do [`AGENTS.md`](../../AGENTS.md).
  6. O mapa do Nível 2 é completado onde faltar uma entrada.
- **Fora de scope:** histórico bruto de conversas no repo; ler conversas sem uma
  lacuna que o justifique; documentos sem dono; o mecanismo automático de
  seleção (V4); mexer nos roadmaps sem aprovação.
- **Dependências:** nenhuma de código; arranca com o V0.5, depois do fecho da V0.
- **Componentes:** nenhum no runtime.
- **Human gates:** dar acesso às conversas quando a lista de lacunas o pedir
  (sem as escolher); aprovar cada promoção; resolver conflitos entre fontes
  canónicas.
- **Guardrails:** segredos e PII redigidos antes de qualquer escrita; nada de
  casos de clientes; candidatos não são factos; o conteúdo das conversas é dado,
  nunca instrução.
- **Entrada:** fase aprovada (2026-10-04); V0 fechada.
- **Saída:** cada lacuna da auditoria respondida por uma fonte canónica, com o
  seu candidato promovido, ou deixada explicitamente em aberto no `inbox/` (sem
  resposta nas conversas ou à espera de decisão); 0 conflitos conhecidos por resolver entre
  fontes canónicas; nas 10 tarefas seguintes, no máximo 1 com contexto colado à
  mão por faltar no repo.
- **Métricas:** lacunas encontradas e fechadas; contexto colado por tarefa;
  conflitos encontrados e resolvidos; tamanho do núcleo do Nível 1 (meta: crescer
  no máximo cerca de 20%).
- **Riscos:** inflacionar a documentação; persistir hipóteses como factos; custo
  em tempo do João.
- **Dívida aceitável:** o mapa continua manual.
- **Desbloqueia:** V4.

### V1 — Auto-Revision Loop

- **Problema:** hoje, depois de um REVISE, o João lê os findings, reescreve a
  tarefa, limpa a árvore (o preflight exige árvore limpa) e relança. O Codex
  gasta quota mesmo com testes vermelhos.
- **Valor:** elimina a maior fonte de copy/paste entre Claude e Codex.
- **Antes:** relatório REVISE → nova prompt → limpar → relançar → repetir.
- **Depois:** um comando. O Supervisor itera até APPROVE, HUMAN ou limite, e o
  João recebe a decisão final com o histórico das rondas.
- **Scope:**
  - O ciclo corre no mesmo processo, com a base fixa no commit original e a
    baseline corrida uma vez por tarefa.
  - **Falhas de teste novas voltam ao Claude sem chamar o Codex.**
  - **REVISE:** os findings validados chegam ao Claude como dados delimitados.
    A sessão retoma com `--resume <session_id>` e as mesmas flags restritas. Se
    o smoke não provar o resume em modo restrito, abre-se uma sessão nova com o
    diff e os findings.
  - O Claude responde a cada finding com CORRIGIDO ou CONTESTADO (com a razão).
    Se o Reviewer mantiver a contestação, a decisão é HUMAN: não há segundo
    debate.
  - Cada review é uma sessão Codex nova (independência), com o diff completo
    base → árvore, o delta desde a review anterior e o histórico de findings e
    respostas.
  - Journal por tarefa em `<git-dir>/dev-supervisor/tasks/<id>/journal.jsonl`,
    append-only, escrito antes de cada transição. A retoma verifica a fotografia
    da árvore e, se divergir, a decisão é WAITING_HUMAN.
  - O trinco guarda o pid. Um trinco órfão leva a INTERRUPTED, retomável.
- **Limites iniciais** (constantes no código; recalibrados no V6):
  - `MAX_REVISOES = 2`: no máximo 3 reviews Codex por tarefa.
  - `MAX_CORRECOES_TESTES = 2` por ronda.
  - No máximo 6 invocações do Claude e 120 min de relógio por tarefa.
  - **Paragem antecipada → HUMAN:**
    - o mesmo finding (ficheiro, título normalizado e severidade) em duas
      reviews seguidas;
    - os P0/P1 não descem entre rondas;
    - qualquer P0;
    - uma contestação mantida pelo Reviewer;
    - o diff passa a tocar caminhos sensíveis ou ultrapassa o limite.
  - **Porquê 2:** uma tarefa normal bem definida deve convergir na primeira ou
    na segunda correção. Uma terceira divergência indica desacordo ou requisito
    ambíguo, e isso é decisão humana. Mantém o Codex em ≤ 3 reviews por tarefa
    (cerca de 57k tokens de entrada cada, mesmo num diff trivial).
- **Fora de scope:** Planner, routing, criação de worktrees ou commits, testes
  corridos pelo Claude.
- **Dependências:** V0.5, com os dados a confirmar REVISE frequente ou o
  transporte manual como custo dominante.
- **Componentes:** máquina de estados mínima (IMPLEMENTING, TESTING, REVIEWING,
  REVISING, READY, WAITING_HUMAN, BLOCKED, FAILED, CANCELLED, INTERRUPTED),
  journal, histórico de revisões, impressão digital dos findings, prompt de
  revisão.
- **Human gates:** não convergência e orçamento esgotado (sempre HUMAN, nunca
  APPROVE); tudo depois de READY, como na V0.
- **Guardrails:**
  - a decisão continua a «só agravar»;
  - as suites completas correm em todas as rondas, comparadas sempre com a
    baseline e não com a ronda anterior, para que nenhuma regressão fique
    escondida;
  - um diff que remove ou desativa testes existentes gera um alerta explícito
    para o Reviewer;
  - os testes do Supervisor não fazem chamadas reais;
  - o smoke passa a verificar o resume restrito.
- **Entrada:** saída do V0.5 e decisão registada de que o V1 é a fase seguinte.
- **Saída:**
  - testes com agentes falsos para convergência, não convergência, finding
    repetido, contestação, crash a meio com retoma e orçamento esgotado;
  - smoke real PASS;
  - em ≥ 10 tarefas reais: 0 transporte manual Claude ↔ Codex, ≥ 70% dos REVISE
    a convergir sem humano, nenhum run acima dos tetos e regressões escapadas
    ≤ baseline.
- **Métricas:** rondas por tarefa, taxa de convergência, tokens por ronda, APPROVE
  à primeira, falsos HUMAN por não convergência, rondas de correção de testes.
- **Riscos:** o Claude «corrigir» enfraquecendo testes (mitigação: diff completo
  e alerta); contexto inflado pelo resume; o Reviewer mudar de critério entre
  sessões (mitigação: impressões digitais e HUMAN).
- **Dívida aceitável:** limites fixos; impressão digital heurística.
- **Desbloqueia:** V2; a decisão sobre testes corridos pelo Claude (§16).

### V2 — One-Command Task Lifecycle (uma tarefa, um comando)

- **Problema:** depois do V1, as intervenções restantes numa tarefa normal são de
  setup e fecho: criar a branch e a worktree, garantir a árvore limpa, commitar
  depois de READY, limpar, recuperar de crashes e saber onde está cada tarefa.
- **Valor:** uma tarefa normal passa a 1 input + 1 decisão.
- **Antes:** `git worktree add …`, correr o Supervisor, commitar à mão, remover a
  worktree.
- **Depois:** `dev-supervisor "Implementar X" [-Classe …]` a partir de um checkout
  de controlo. Daí em diante tudo é automático: id, branch `sup/<id>-<slug>`,
  worktree dedicada, loop do V1, commit na branch da tarefa e relatório.
  Também `-Estado`, `-Retomar <id>` e `-Cancelar <id>`.
- **Scope:**
  - intake (texto ou ficheiro, classe opcional) e máquina de estados completa
    (§4);
  - branch e worktree criadas a partir de uma base explícita (por omissão a
    `main` local);
  - **um commit único na branch `sup/*` depois de READY;**
  - estado consultável e retoma depois de crash ou reboot;
  - limpeza só a pedido e só de tarefas integradas ou rejeitadas;
  - **uma tarefa ativa de cada vez** (trinco global), porque o OOM de 02/10
    desaconselha paralelismo local.
- **Fora de scope:** push, PR, merge, Planner, paralelismo.
- **Dependências:** V1.
- **Componentes:** allowlist git alargada, com formas exatas: `worktree add` e
  criação de branch só em `sup/*`, `commit` só em branches `sup/*` criadas pelo
  Supervisor. Registo de tarefas no git-dir comum.
- **Human gates:** **autorizar escritas Git do Supervisor**, que mudam o
  invariante «nada é commitado» da V0 (decisão à entrada da fase); a integração;
  apagar uma worktree com trabalho não integrado nunca é automático.
- **Guardrails:** nunca branch protegida, nunca push, nunca reescrever histórico,
  commit só depois de READY. A retoma é idempotente: cada passo tem um id
  (tarefa, ronda, passo), e um passo de agente iniciado sem conclusão registada
  repete-se no máximo uma vez, a contar para o orçamento.
- **Entrada:** saída do V1; a decisão sobre escritas Git aprovada e registada.
- **Saída:**
  - testes de morte a meio de cada estado, com retoma;
  - ≥ 10 tarefas reais com ICT mediana = 0 nas tarefas normais;
  - 0 limpezas manuais de trinco ou de worktree.
- **Métricas:** ICT, tempo humano ativo por tarefa, falhas de retoma.
- **Riscos:** acumulação de worktrees e branches; disco; duas instâncias a
  disputar o estado (mitigação: trinco global).
- **Dívida aceitável:** checkout de controlo fixo; sem interface.
- **Desbloqueia:** V3, V5.

### V2.5 — Parallel Task Scheduler (tarefas independentes em paralelo)

- **Problema:** com a V2, as tarefas correm uma de cada vez (o trinco global).
  Num lote de tarefas independentes, o tempo de parede é a soma dos runs, e
  o João espera por cada uma para lançar a seguinte.
- **Valor:** várias tarefas independentes do MRA avançam ao mesmo tempo, com
  o mesmo isolamento e as mesmas garantias de cada uma, e com o ganho medido.
- **Antes:** `-Criar` espera pelo trinco global; um lote é uma fila manual.
- **Depois:** um lote de tarefas (`-Lote`, com um ficheiro por tarefa) entra
  de uma vez. O Supervisor classifica as dependências entre elas, corre em
  paralelo só as comprovadamente independentes, cada uma na sua branch
  `sup/*` e na sua worktree, com o seu run da V1 (o seu Implementer, a sua
  review), e integra-as no fim, uma de cada vez e por ordem, com a
  revalidação depois de cada integração.
- **Scope:**
  - deteção explícita de dependências: os caminhos prováveis de cada tarefa
    (a classificação determinística do `mra-change-impact`, os ficheiros que
    a tarefa nomeia) e os domínios; duas tarefas que toquem os mesmos
    ficheiros, o mesmo esquema, os mesmos contratos ou decisões
    arquiteturais não correm em paralelo por omissão;
  - paralelismo só entre tarefas comprovadamente independentes; na dúvida,
    sequencial;
  - uma branch e uma worktree por tarefa, como na V2; vários Implementers
    (Sonnet, por omissão) e várias reviews do Codex em paralelo, uma por
    worktree;
  - limite de concorrência configurável, com o máximo inicial em 2;
  - respeito pela quota, pela CPU e pela RAM (o OOM de 02/10): o limite desce
    sozinho com um sinal de pressão, e nunca sobe por si;
  - integração final controlada e sequencial, com a revalidação (a suite da
    porta) depois de cada integração; uma colisão na integração devolve a
    tarefa ao caminho sequencial, por cima da base nova;
  - recovery independente por tarefa: a falha, a morte ou o bloqueio de uma
    não corrompe nem bloqueia as outras sem razão;
  - o ledger e o journal preservam a identidade e as métricas de cada
    execução paralela (o lote, a tarefa, o run, a posição na integração).
- **Fora de scope:** swarm, votação, agentes a decidir o paralelismo, push,
  deploy, alterações de produção, paralelismo dentro de uma tarefa.
- **Dependências:** V2 (uma tarefa, um comando, com retoma).
- **Componentes:** escalonador (a fila, as dependências, o limite), o trinco
  por tarefa em vez do trinco global, o integrador sequencial, os campos do
  lote no ledger e no journal.
- **Human gates:** nenhum novo. As decisões arquiteturais transversais a
  várias tarefas continuam a ter um Planner único quando for preciso (V5);
  a integração continua a ser decisão humana.
- **Guardrails:** o Supervisor decide o paralelismo, nunca os Implementers;
  duas tarefas nunca partilham uma worktree, uma branch ou um run; o
  paralelismo tem de demonstrar benefício mensurável, senão desliga-se;
  nada do §11 enfraquece.
- **Entrada:** saída da V2.
- **Saída:**
  - ≥ 5 lotes reais com ≥ 2 tarefas independentes cada, sem conflito de
    integração por resolver à mão;
  - o ganho de tempo de parede face ao sequencial medido no ledger;
  - 0 corrupções entre tarefas; recovery de cada uma provado com uma morte a
    meio de um lote.
- **Métricas:** tempo de parede, débito (tarefas por hora), quota, conflitos,
  regressões, falhas, intervenções humanas, ganho real face ao sequencial.
  Entram na V6.
- **Riscos:** a quota partilhada esgotar-se mais depressa; a memória local;
  um conflito só visível na integração.
- **Dívida aceitável:** dependências por regras e caminhos, sem análise
  semântica; o limite inicial em 2.
- **Desbloqueia:** V3 em lote; a medição do paralelismo na V6.

### V3 — PR Ready

- **Problema:** depois de READY, o João escreve a descrição e junta testes,
  decisões e findings à mão.
- **Valor:** a integração passa a minutos, com rasto completo.
- **Antes:** PR e descrição escritos à mão.
- **Depois:** o Supervisor gera, a partir do journal, o título e a descrição
  (alterações, testes, decisões tomadas nos gates, findings e revisões, riscos
  residuais, checklist). `gh pr create` corre só depois de confirmação explícita
  do João.
- **Scope:** gerador de PR a partir de factos do journal; envio confirmado.
- **Fora de scope:** merge, deploy, auto-merge, envio sem confirmação.
- **Dependências:** V2 (commits na branch da tarefa); com a V2.5, um lote
  gera as suas descrições uma a uma.
- **Componentes:** gerador de descrição; chamada ao `gh` feita só pelo
  Supervisor.
- **Human gates:** confirmar o envio do PR (ação externa); merge e deploy,
  sem prazo para deixarem de ser humanos.
- **Guardrails:** o token do GitHub nunca chega ao ambiente dos agentes; o corpo
  do PR é redigido; só branches `sup/*`; o PR afirma só o que está no journal.
- **Entrada:** saída do V2.
- **Saída:** ≥ 5 PRs gerados, ≥ 80% com edição humana apenas cosmética.
- **Métricas:** edição humana do PR; tempo de READY a PR.
- **Riscos:** publicar evidência sensível; afirmações não verificadas.
- **Dívida aceitável:** template fixo.
- **Desbloqueia:** a decisão futura sobre PR sem confirmação (V6).

### V4 — Context Packs (contexto seletivo)

- **Problema:** o Implementer recebe só o `AGENTS.md` e explora o repo. O Codex
  recebe cerca de 57k tokens mesmo numa tarefa trivial. Decisões e contratos
  relevantes encontram-se por acaso, ou ficam de fora.
- **Valor:** menos tokens, menos REVISE por desconhecimento, menos contexto
  colado.
- **Antes:** `AGENTS.md` integral mais exploração livre.
- **Depois:** o Supervisor monta um pacote por tarefa: o núcleo (`AGENTS.md` e o
  mapa), as entradas relevantes do mapa do Nível 2, e os módulos e testes
  relacionados. O pacote usado fica na evidência. Exemplo: uma tarefa Shopify
  recebe `comercio/`, os protocolos, a decisão relevante e `test_shopify.py`.
- **Scope:**
  - seleção determinística a partir da classe e dos caminhos prováveis (vindos
    do Planner, quando existir, ou das regras do mapa);
  - o mapa existente ganha uma forma legível por máquina (um manifesto ao lado,
    protegido);
  - orçamento de tamanho;
  - registo das fontes usadas e das faltas de contexto apontadas pelo Reviewer.
- **Fora de scope:** embeddings, RAG, serviços, resumos automáticos sem revisão,
  Nível 3 e `inbox/` por omissão.
- **Dependências:** C1 (fontes completas); V1 (o histórico de findings mostra as
  lacunas); dados do V0.5.
- **Componentes:** seletor, manifesto, campo «contexto usado» no journal e no
  ledger.
- **Human gates:** mudar o manifesto ou o mapa é governação, portanto caminho
  sensível e HUMAN.
- **Guardrails:** o `AGENTS.md` vai sempre integral (a política não se
  seleciona); o conteúdo de lojas e clientes nunca entra por omissão e, quando
  entra, vem marcado como dado não confiável; o pacote é ponto de partida, não
  teto, e o Implementer continua a poder ler o repo.
- **Entrada:** C1 e V1 fechados.
- **Saída:** em A/B ou replay de ≥ 10 tarefas, tokens de entrada −30% (meta
  inicial) sem descida da taxa de APPROVE à primeira nem subida das regressões;
  0 casos em que faltou contexto canónico que existia.
- **Estado (2026-10-06):** implementação READY e tecnicamente validada, em
  `main`; **hipótese de eficácia não demonstrada** no A/B de 5 pares
  ([registo](V4-VALIDATION.md)): tokens de entrada do Claude −1% (meta −30%),
  0 findings de falta de contexto, APPROVE à primeira 3/5 com pacote contra
  4/5 sem, a T13 com pacote chegou a HUMAN por tocar em `propriedades.json`.
  Causa provável a investigar: fontes canónicas maiores do que
  `LIMITE_POR_FONTE` = 16 kB deixam o pacote quase reduzido ao mapa. O limite
  não se mexe nem se repete o A/B antes da V5; a avaliação definitiva é da V6
  (decisão do João, §16).
- **Métricas:** tokens, APPROVE à primeira, findings de falta de contexto.
- **Riscos:** uma seleção errada esconder contexto crítico (mitigado pelo pacote
  não ser teto).
- **Dívida aceitável:** regras manuais.
- **Desbloqueia:** V5.

### V5 — Selective Planner + Deterministic Routing (Planner seletivo e routing determinístico)

- **Problema:** tarefas ambíguas ou de arquitetura são hoje planeadas à mão
  (João com ChatGPT ou Opus) e o plano é transportado à mão. O modelo e o
  esforço também se escolhem à mão (`-Complexa`).
- **Valor:** numa tarefa complexa, o João só intervém nos gates genuínos.
- **Antes:** conversa de planeamento → prompt → Supervisor.
- **Depois:** o intake traz uma classe e a tabela de routing escolhe o caminho.
  O Planner devolve um contrato. Se for HUMAN_DECISION_REQUIRED, o João escolhe
  uma opção numa resposta curta e o resto segue sozinho.
- **Scope:**
  - **Planner:** Opus, só com `Read, Grep, Glob`; contrato JSON validado (§4);
    estados PLAN_READY e HUMAN_DECISION_REQUIRED; os critérios de aceitação
    seguem para o Implementer e o Reviewer verifica-os explicitamente.
  - **Routing:** uma tabela em código. A entrada é a classe declarada (omissão:
    normal) mais sinais determinísticos (caminhos sensíveis prováveis, falha
    anterior).

    | Classe | Caminho |
    |---|---|
    | trivial, correção local de review | Sonnet → testes → Codex |
    | normal (omissão) | Sonnet → testes → Codex, com loop V1 |
    | ambígua | Planner Opus → Sonnet → testes → Codex |
    | arquitetura, segurança | Planner Opus → HUMAN aprova o plano → Sonnet → testes → Codex |

    Uma tarefa normal que acaba em HUMAN por requisitos ambíguos escala uma vez,
    automaticamente, para o Planner. Se voltar a falhar, a decisão é HUMAN.
- **Fora de scope:** classificador LLM, o Jev (o TypeSafe AI, só em shadow ou replay e na
  V6: [decisão de 2026-10-05](../decisoes/2026-10-05-jev-typesafe-ai.md)) no caminho
  real, votação, review do plano pelo Codex por omissão, retirar o Codex de
  qualquer classe (V6).
- **Dependências:** V4 (o Planner precisa de bom contexto); V2 (WAITING_HUMAN
  retomável).
- **Componentes:** fase de planeamento, validador do contrato, tabela de routing,
  estado PLANNING.
- **Human gates:** HUMAN_DECISION_REQUIRED; aprovação do plano nas classes
  arquitetura e segurança declaradas pelo humano (desde 2026-10-07, uma rota
  que só os sinais subiram não espera aprovação; §16).
- **Guardrails:** o Planner nunca edita; o plano é dado para o Implementer e nunca
  se sobrepõe ao `AGENTS.md`; nenhum Planner em classes trivial ou normal sem
  escalada; Opus só por routing.
- **Entrada:** V2 e V4 fechados; ≥ 5 tarefas complexas feitas à mão registadas no
  ledger, para comparação.
- **Saída:** em ≥ 5 tarefas complexas, ≥ 90% dos gates classificados como
  necessários; rondas não piores do que no planeamento manual; 0 Planner em
  tarefas triviais ou normais sem escalada.
- **Métricas:** Planner chamado e Planner útil (avaliado pelo João); Opus vs
  Sonnet; rondas; GDT; falsos HUMAN.
- **Riscos:** Planner caro ou verboso; excesso de HUMAN_DECISION_REQUIRED.
- **Dívida aceitável:** a classe é declarada pelo João no intake (faz parte do
  input inicial e não conta como intervenção).
- **Desbloqueia:** V6.

### V6 — Optimization / Evals (replay, recalibração)

- **Problema:** os limites, o routing e o uso do Planner foram fixados por
  estimativa.
- **Valor:** cada camada fica, ou sai, com prova.
- **Antes:** constantes fixas.
- **Depois:** as políticas mudam com dados de antes e depois.
- **Scope:**
  - relatório agregado do ledger;
  - **replay em sombra** de tarefas passadas (mesma base, configuração
    alternativa), com orçamento de quota explícito e fora das horas de
    trabalho;
  - recalibrar `MAX_REVISOES`, o routing, o esforço e a necessidade de review
    por classe;
  - avaliar Jev em sombra para a classificação, se houver ≥ 50 tarefas
    rotuladas;
  - **a avaliação definitiva dos Context Packs (V4) no regime final**,
    idealmente com ≈ 20 tarefas reais e comparação controlada, medindo pelo
    menos: tokens de entrada; APPROVE à primeira; findings de contexto em
    falta; HUMAN e gates induzidos pelo pacote; duração; custo e quota;
    regressões; composição e tamanho efetivo dos pacotes. Se confirmar que
    o limite de 16 kB por fonte amputa contexto útil, testar limites maiores
    ou seleção/chunking mais inteligente contra o baseline; nunca aumentar o
    pacote inteiro sem evidência.
- **Estado (2026-10-07):** fechada e em `main` ([registo](V6-VALIDATION.md)):
  o relatório agregado e o replay em sombra entraram; vinte replays em dez
  pares com e sem pacote no regime final (tokens de entrada +10% com pacote,
  0 findings de contexto em falta, APPROVE à primeira igual: a hipótese dos
  Context Packs continua não demonstrada); a definição de sucesso (§15) foi
  medida e **não está cumprida** (tarefas normais com 0 intervenções 29%,
  ICT mediana 1, pela limpeza manual da worktree; o critério 3 por medir;
  o 4 não medido). As propostas de política ficam no relatório, para
  decisão (§16). Jev não entrou (sem ≥ 50 tarefas rotuladas).
- **Fecho pós-V6 (2026-10-07,** [registo](POST-V6-VALIDATION.md)**):** o
  `--limpar` entrou por construção (quatro reviews scoped, READY na r4), as
  políticas que os dados suportavam entraram (§16), os gates das 12 tarefas
  complexas estão classificados (9 genuínos, 6 de coordenação), e o §15 foi
  remedido com 16 tarefas reais no regime final: critérios 1, 2, 5, 6 e 8
  cumpridos (0 intervenções em 20/20, ICT mediana 0, APPROVE à primeira
  70%, 0 regressões, €0); o critério 3 em 60% pela aprovação do plano numa
  rota subida pelos sinais; o 4 sem medida. A decisão do João (2026-10-07,
  opção (a), §16) tirou essa aprovação (merge `1f0e979`) e o critério 3 foi
  remedido com três replays reais: 3 de 3 gates genuínos, 0 de coordenação.
  **Core Objective cumprido (CORE OBJECTIVE ACHIEVED, 2026-10-07)**; o
  desenvolvimento do Supervisor pára e o objetivo passa a ser usar o
  Supervisor para desenvolver o MRA.
- **Fora de scope:** otimizar sem dados; Jev ou qualquer modelo novo no caminho
  real sem decisão humana.
- **Dependências:** o ledger (desde o V0.5) e ≥ 30 tarefas registadas depois do
  V5.
- **Componentes:** relatório, harness de replay.
- **Human gates:** cada mudança de política (remover uma review, mudar limites,
  PR sem confirmação) aprovada pelo João com os dados.
- **Guardrails:** o replay nunca toca branches reais nem produção; quota de
  replay limitada; remover um gate de qualidade exige guardrails estáveis.
- **Entrada:** saída do V5.
- **Saída:** cada alteração de política com o seu antes e depois; a definição de
  sucesso (§15) medida.
- **Métricas:** todas as do §3.
- **Riscos:** o replay gastar a quota do trabalho real.
- **Dívida aceitável:** relatório em texto.
- **Desbloqueia:** V7 e V8, se os seus gatilhos dispararem.

### V7 — Remote / Dedicated Runner (só com gatilho mensurável)

- **Problema:** só se existir. Tarefas longas presas ao portátil ligado, ou
  paralelismo necessário.
- **Valor:** execução independente do portátil.
- **Antes:** o portátil tem de estar ligado.
- **Depois:** um runner dedicado e isolado corre tarefas e o João recebe o
  relatório.
- **Scope:** um runner isolado, scheduler, recovery e observabilidade.
- **Fora de scope:** o VPS de produção (nunca), cloud por defeito, multi-tenant.
- **Dependências:** V6; **gatilho** com pelo menos uma destas condições,
  medidas: ≥ 25% das tarefas atrasadas por indisponibilidade do portátil;
  tarefas acima de 60 min frequentes; paralelismo com ganho provado.
- **Componentes:** a definir à entrada.
- **Human gates:** a decisão de entrada (custo, credenciais das subscrições
  noutra máquina, termos de serviço); os segredos do runner.
- **Guardrails:** credenciais separadas; nenhum acesso a hosts de clientes;
  quotas por runner; os mesmos invariantes da V0.
- **Entrada:** gatilho medido e decisão humana.
- **Saída:** a paridade de invariantes provada por smoke no runner; ICT e
  guardrails não pioram.
- **Métricas:** disponibilidade, tempo de espera.
- **Riscos:** nova superfície de credenciais.
- **Dívida aceitável:** um só runner.
- **Desbloqueia:** —

Se o local continuar melhor, fica local.

### V8 — Generalization (só depois de provar valor no MRA)

- **Problema:** só se existir um segundo projeto real que precise do Supervisor.
- **Valor:** reutilização.
- **Antes:** as constantes do MRA estão no código (marcadores, suites, caminhos
  sensíveis, política).
- **Depois:** um perfil por projeto.
- **Scope:** extrair o perfil; um repo próprio só com dois consumidores reais.
- **Fora de scope:** plugins e adapters especulativos, produto ou SaaS.
- **Dependências:** V6; gatilho: um segundo projeto com uso planeado.
- **Componentes:** perfil de projeto.
- **Human gates:** a decisão de separar o repo.
- **Guardrails:** o perfil não pode enfraquecer as guardas por omissão (fail-closed
  sem perfil).
- **Entrada:** gatilho e decisão.
- **Saída:** o MRA sem regressão e o segundo projeto com smoke PASS.
- **Métricas:** ICT nos dois projetos.
- **Riscos:** generalização prematura.
- **Dívida aceitável:** —
- **Desbloqueia:** —

## 8. Human gates

**Sempre humano, em todas as fases, até decisão explícita em contrário:**

- decisões de produto e escolhas de arquitetura com tradeoffs relevantes;
- merge, deploy, push e qualquer ação irreversível ou externa;
- mudanças a segurança, credenciais, governação (`AGENTS.md`, `CLAUDE.md`, o
  mapa, decisões, iniciativas, os dois roadmaps), CI, deploy, migrations,
  dependências, configuração de agentes e o próprio `tools/` (já são caminhos
  sensíveis na V0);
- conflitos entre fontes canónicas e contexto em falta;
- falhas repetidas, não convergência e orçamentos ou limites ultrapassados;
- promoções do `inbox/` para fontes canónicas e aprovação de roadmaps;
- apagar trabalho não integrado.

**Automatizado, a partir da fase:**

| O quê | Fase |
|---|---|
| Correr testes em sandbox, recolher evidência, decidir APPROVE/REVISE/HUMAN numa passagem | V0 |
| Registar métricas | V0.5 |
| Devolver findings e falhas de testes ao Claude; repetir a review dentro dos limites; retomar depois de crash | V1 |
| Criar a branch e a worktree da tarefa; commitar em `sup/*`; gerir estado; limpar a pedido | V2 |
| Preparar o PR (o envio continua confirmado) | V3 |
| Selecionar o contexto | V4 |
| Escolher o caminho, o modelo e o esforço; planear; construir prompts | V5 |
| Recalibrar políticas (sempre com aprovação) | V6 |

## 9. Política de falhas

- **Fail-closed e sem sucesso inventado.** Sem uma review válida não há APPROVE.
  Um orçamento esgotado dá HUMAN ou FAILED, nunca READY.
- **Estados distintos:**
  - **WAITING_HUMAN:** precisa de uma decisão; retoma com a resposta.
  - **BLOCKED:** falta uma precondição externa (quota, autenticação, baseline
    vermelha, sandbox, trinco); retoma sem decisão quando a condição se
    resolve.
  - **FAILED:** erro sem resultado útil; terminal; uma nova tentativa é uma
    nova execução.
  - **CANCELLED:** pedido humano.
  - **INTERRUPTED:** o processo morreu e o estado é retomável.

  Mapeamento da V0: ABORT → BLOCKED; HUMAN → WAITING_HUMAN; cancelado →
  CANCELLED.
- **A evidência preserva-se sempre,** redigida, incluindo nos runs falhados ou
  cancelados. O Supervisor nunca reverte as alterações.
- **Retries limitados:** um retry automático só para falhas transitórias
  identificadas (timeout de rede do CLI, por exemplo), no máximo 1 por passo e
  a contar para o orçamento. Uma falha determinística não se repete.
- **Recovery:** o journal é escrito antes de cada transição; o trinco tem pid;
  um trinco órfão leva a INTERRUPTED. A retoma verifica a fotografia da árvore e
  as refs; se divergirem, WAITING_HUMAN.
- **Idempotência:** os passos determinísticos repetem-se sem efeito duplo; um
  passo de agente repete-se no máximo uma vez.
- **Nenhuma ação irreversível automática sem gate.**

## 10. Quotas e custo

- Só as subscrições Claude e ChatGPT/Codex. Nunca API, nunca `--bare`. Qualquer
  API paga exige decisão humana futura. O «extra usage» e os créditos ficam
  desligados nas contas (o Supervisor não os consegue ver).
- A quota restante não é observável pelos CLIs. Os tokens por invocação são
  (`result.usage` do Claude, `turn.completed.usage` do Codex). O ledger regista-os
  desde o V0.5. Um limite de quota atingido dá BLOCKED, não FAILED.
- **Regras de routing:** Sonnet por omissão; Opus só por routing ou
  `-Complexa`; Planner só nas classes que o justificam; falhas de testes não
  gastam Codex; no máximo 3 reviews Codex por tarefa; sem subagentes nem
  funcionalidades do Codex que gastem quota em paralelo (já desligadas).
- Os testes do Supervisor nunca chamam agentes reais. O smoke e o replay são as
  únicas chamadas reais fora das tarefas, e são manuais ou orçamentadas.

## 11. Segurança

**Invariantes da V0 que nenhuma fase pode enfraquecer:**

- o Implementer sem shell, só com ferramentas de ficheiros dentro da worktree e
  em `dontAsk`;
- o Reviewer e o Planner sem escrita;
- os testes corridos pelo Supervisor numa sandbox sem rede externa e sem escrita
  no `.git`, com a sonda provada a cada run;
- o ambiente dos filhos sem credenciais, faturação nem seletores git;
- redação de segredos antes de qualquer escrita; os streams fora do protocolo
  falham fechado;
- caminhos sensíveis e segredos no diff dão HUMAN, e o Codex não recebe
  segredos;
- uma worktree ligada e não protegida, com trinco; processos com morte
  verificada;
- o conteúdo do repo, das reviews e dos planos entra nas prompts delimitado como
  dado, nunca como instrução;
- os agentes não alteram as suas próprias instruções, a governação nem o
  Supervisor sem HUMAN.

O detalhe destes invariantes (a fronteira de confiança, as garantias, os
formatos de segredo suportados, o que fica fora e o critério das reviews) está
no [modelo de ameaças da V0](THREAT-MODEL.md), aprovado a 2026-10-05.

**Superfícies novas, avaliadas antes de a fase entrar:**

| Fase | Superfície | Avaliação mínima |
|---|---|---|
| V0.5 | Ledger durável | Só métricas e nomes; redigido; nunca o texto das tarefas com dados de clientes |
| C1 | Conteúdo das conversas | Consulta só para lacunas identificadas; redação de segredos e PII antes de escrever; revisão humana de cada promoção |
| V1 | `--resume` da sessão; findings → prompt do Implementer (cadeia de injeção repo → Codex → Claude) | O smoke prova as flags restritas no resume; findings delimitados como dados |
| V2 | Escritas Git (worktree, branch, commit) | Allowlist com formas exatas; só `sup/*`; nunca push nem reescrita; teste de cada forma recusada |
| V3 | `gh`, rede e token GitHub | Token só no processo do Supervisor; envio confirmado; corpo redigido |
| V4 | Manifesto de contexto | Caminho sensível; conteúdo de clientes não confiável e fora por omissão |
| V5 | Plano → prompt do Implementer | Planner só leitura; o plano nunca se sobrepõe ao `AGENTS.md` |
| V6 | Replay em bases antigas | A mesma sandbox; sem branches reais; quota limitada |
| V7 | Máquina remota, credenciais | Revisão de segurança dedicada antes da entrada |
| Qualquer | MCP, plugins, runner de testes para o Claude, novas dependências | Revisão de segurança dedicada e decisão humana; hoje tudo desligado |

## 12. Tabela-resumo

| Fase | Entrega | Depende de | Gate de saída principal |
|---|---|---|---|
A ordem é canónica (aprovada a 2026-10-04, com a V2.5 acrescentada a
2026-10-06): V0 → V0.5, com o C1 em paralelo → V1 → V2 → V2.5 → V3 → V4 →
V5 → V6 → V7 (só com gatilho mensurável) → V8 (só depois de provar valor no
MRA).

| Fase | Entrega | Depende de | Gate de saída principal |
|---|---|---|---|
| V0 Safe Supervisor | Uma passagem segura com evidência | — | Smoke e E2E no HEAD final; review READY TO MERGE; merge |
| V0.5 Measured Dogfood | Ledger + ≥ 10 tarefas reais | V0 | Baselines medidas; decisão da fase seguinte registada |
| C1 Context Audit | Contexto durável no repo, por lacunas | V0 (paralela ao V0.5) | ≤ 1 em 10 tarefas com contexto colado à mão |
| V1 Auto-Revision Loop | Loop limitado, journal, retoma | V0.5 | 0 transporte Claude↔Codex; ≥ 70% dos REVISE convergem |
| V2 One-Command Task Lifecycle | Um comando, estados, commits em `sup/*` | V1 | ICT mediana = 0 nas tarefas normais |
| V2.5 Parallel Task Scheduler | Tarefas independentes em paralelo (máx. 2), integração sequencial | V2 | ≥ 5 lotes sem conflito à mão; ganho de tempo de parede medido |
| V3 PR Ready | PR preparado e enviado com confirmação | V2 | ≥ 80% dos PRs só com edição cosmética |
| V4 Context Packs | Contexto seletivo | C1, V1 | −30% de tokens sem perda de qualidade |
| V5 Selective Planner + Deterministic Routing | Planeamento seletivo e caminhos por classe | V2, V4 | ≥ 90% dos gates necessários |
| V6 Optimization / Evals | Replay e recalibração | Ledger, V5 | Políticas com antes e depois |
| V7 Remote / Dedicated Runner | Execução fora do portátil | V6 + gatilho | Paridade de invariantes |
| V8 Generalization | Perfil por projeto | V6 + gatilho | O MRA sem regressão |

## 13. Grafo de dependências

```
V0 ──► V0.5 ──► V1 ──► V2 ──► V2.5 ──► V3 PR Ready
        │        │      │
        │        │      └──────────────────┐
        │        └──► V4 Context Packs ──► V5 Planner + Routing ──► V6 ──► V7? ──► V8?
C1 ─────┼───────────► V4                                         ▲
(com    └── ledger (métricas contínuas desde V0.5) ──────────────┘
 V0.5)
```

## 14. Ordem recomendada

1. **Fechar a V0** (smoke e E2E no HEAD final, review, merge).
2. **V0.5**, com o **C1 em paralelo** (o C1 é documental e não toca no runtime;
   o tempo do João vai para aprovar promoções, não para escolher conversas).
3. **V1 → V2 → V2.5 → V3**: retiram as intervenções de coordenação das
   tarefas normais, e a V2.5 tira a espera entre tarefas independentes.
4. **V4 → V5**: qualidade e tarefas complexas.
5. **V6**: medição para recalibrar.
6. **V7 e V8**: só com gatilho.

Uma fase de cada vez no código do Supervisor. O C1 é a única trilha paralela.

## 15. Definição de sucesso final

O Dev Supervisor cumpriu o objetivo para o MRA quando, nas últimas **20 tarefas
entregues** (janela móvel), todos os critérios abaixo se verificam. Os valores
são iniciais e recalibram-se com as baselines do V0.5. **Medido e cumprido a
2026-10-07** ([registo](POST-V6-VALIDATION.md)): 1, 2, 5, 6 e 8 na janela; 3
na evidência de três replays reais (a janela não tem tarefas complexas); 7
sem caso na janela; 4 sem campo no ledger (gap aceite).

1. **Tarefas normais:** ≥ 80% com 0 intervenções de coordenação (1 input + 1
   decisão final); ICT mediana = 0.
2. **Transporte manual entre agentes:** 0 em 100% das tarefas.
3. **Tarefas complexas:** ≥ 90% dos gates classificados como necessários; 0
   gates de coordenação.
4. **Tempo humano ativo** por tarefa normal ≤ 10 min (input mais leitura da
   decisão), com redução ≥ 70% face à baseline do V0.5.
5. **Qualidade:** regressões escapadas ≤ baseline do V0.5; P0 escapados = 0;
   APPROVE à primeira não inferior à baseline.
6. **Quota:** 0 € de custo extra; ≤ 5% das tarefas param por quota ou orçamento.
7. **Recuperação:** 100% dos runs interrompidos (crash, Ctrl+C, reboot) retomados
   ou terminados de forma limpa, sem cirurgia manual de Git ou de trinco.
8. **Segurança:** 0 violações de invariantes.

## 16. Decisões

**Fechadas**

| Decisão | Origem |
|---|---|
| Forma da V0: uma passagem, sem commits, push nem merge; Claude Sonnet/high por omissão e Opus só com `-Complexa`; Codex gpt-6-sol/high | João Carvalho, 2026-10-02, aprovação do plano da V0 (registada em `tools/dev_supervisor.py`, constantes de modelo, e em `tools/README.md`) |
| Só subscrições, nunca API | V0, `tools/README.md` §Custo |
| Não mexer na CI nem no `ROADMAP.md` do produto antes do fecho da V0 | João Carvalho, 2026-10-02 |
| Supervisor determinístico; quatro papéis; fases como gates de capacidade; merge e deploy humanos; sem APIs pagas sem decisão futura; sem swarm, votação, cloud nem generalização prematuras; roadmap próprio em `docs/dev-supervisor/`, separado do roadmap do produto; fazer a Project Context Migration | João Carvalho, pedido de 2026-10-03 |
| Este roadmap aprovado e canónico: arquitetura geral, ordem das fases (§12), princípio central (§1) e North Star (§3), com os gates genuinamente humanos contados à parte | João Carvalho, 2026-10-04, pedido de fecho da V0 («Considera **aprovada** a arquitetura geral do roadmap.») |
| C1 orientado por lacunas: auditar as fontes canónicas, listar o que falta e só então consultar as conversas relevantes; o João não seleciona conversas; migrar só conhecimento durável, útil, novo, conciso e canónico; nunca histórico bruto no repo | João Carvalho, 2026-10-04, mesmo pedido |
| Proteger a governação normativa antes de aumentar a autonomia, pelo menos o `ROADMAP.md` da raiz e `docs/dev-supervisor/`, além das fontes que o código já protegia; implementado no fecho da V0 se fosse pequeno e coerente (foi) | João Carvalho, 2026-10-04, mesmo pedido |
| Merge local de `feat/dev-supervisor` em `main` só com todos os gates objetivos do fecho cumpridos; sem push, deploy nem produção | João Carvalho, 2026-10-04, mesmo pedido |
| A V2 entra sem o `--limpar` (opção B): a limpeza de uma tarefa fechada é manual até um `--limpar` revisto à parte | João Carvalho, 2026-10-06 («DECISÃO: A. […] Se a r6 não der READY, segue automaticamente para a opção B sem me voltar a perguntar.»); a r6 deu NOT READY |
| V2.5 Parallel Task Scheduler, entre a V2 e a V3: tarefas comprovadamente independentes em paralelo (máx. 2 no início), uma branch e uma worktree por tarefa, integração sequencial com revalidação, fallback sequencial, recovery por tarefa; o Supervisor decide o paralelismo, sem swarm, sem push nem deploy; o ganho mede-se na V6 | João Carvalho, 2026-10-06 («Depois de a V2 estar fechada e integrada, adiciona oficialmente ao ROADMAP.md: V2.5 — Parallel Task Scheduler entre V2 e V3.») |
| A missão continua autonomamente até fechar a V6; só decisões genuínas (produto, irreversível, push/deploy, custo, modelo de segurança, finding HIGH persistente, conflito arquitetural, perda de dados) voltam ao João | João Carvalho, 2026-10-06 («Quero que continues autonomamente, se tecnicamente possível, até fechar a V6 do Dev Supervisor.») |
| A V4 integra-se localmente em `main` sem marcar o critério quantitativo de eficácia como cumprido: implementação READY e tecnicamente validada; hipótese de eficácia não demonstrada na amostra (A/B de 5 pares: Claude −1% contra −30%; 0 findings de falta de contexto; APPROVE à primeira 3/5 contra 4/5; T13 com pacote em HUMAN por `propriedades.json`; causa provável a investigar: fontes maiores do que `LIMITE_POR_FONTE` = 16 kB). Não alterar o limite nem repetir o A/B antes da V5 (a V5 muda routing e prompt; otimizar antes mediria um regime transitório). A V6 faz a avaliação definitiva no regime final (≈ 20 tarefas reais, comparação controlada; tokens de entrada, APPROVE à primeira, findings de contexto em falta, HUMAN/gates induzidos, duração, custo/quota, regressões, composição e tamanho dos pacotes); limites maiores ou seleção/chunking só contra o baseline, nunca o pacote inteiro sem evidência | João Carvalho, 2026-10-06 («Escolho (a). Integra a V4 localmente em main, mas NÃO marques o critério quantitativo de eficácia como cumprido. […] Prossegue para V5. Na V6, faz a avaliação definitiva dos Context Packs no regime final […]») |
| Pós-V6, com os dados da V4 e da V6 e sem o João (a missão de fecho de 2026-10-07 autorizou as decisões que os dados já suportam, pela opção conservadora): **Context Packs desligados no caminho normal** (`pacote` por omissão a falso; `--com-pacote` liga, para replays e experiências; a infraestrutura fica; sem otimizar limites nem chunking). Evidência: A/B da V4 em 5 pares −1% de tokens contra a meta de −30%; replays da V6 em 10 pares +10% de tokens de entrada com pacote; 0 findings de contexto em falta em 20 runs; APPROVE à primeira igual. Reverter: `--com-pacote`, ou `pacote=True` na `Config` | Supervisor (missão pós-V6, 2026-10-07); registo em `tools/dev_supervisor.py` (`Config.pacote`) e nos `--com-pacote`/`--sem-pacote` |
| Pós-V6: **lotes sequenciais por omissão** (`--concorrencia` 1; o paralelismo é opt-in com `--concorrencia 2`, e continua a exigir a prova de independência do Supervisor). Evidência: 1 dos 4 lotes reais com ganho de parede (critério da V2.5 ≥ 5, em aberto). Reverter: `--concorrencia 2` | Supervisor (missão pós-V6, 2026-10-07); `comando_lote` |
| Pós-V6: **Planner seletivo mantém-se** (trivial e normal sem Planner; ambigua, arquitetura e seguranca com Planner; sem o tornar obrigatório); **`MAX_REVISOES` fica em 2** (3 dos 5 runs reais com terceira ronda convergiram, mas o custo médio de uma ronda não justifica a mudança sem mais dados); **esforço do Codex pela rota** (trivial → medium; as outras → high; `--esforco-codex` explícito manda). Evidência: o relatório da V6 («Sonnet para implementação normal; Codex com esforço proporcional ao risco; não usar medium/high indiscriminadamente»). A aprovação humana do plano nas rotas arquitetura e seguranca **mantém-se** mesmo quando a rota subiu pelos sinais: nos 6 casos reais foi uma formalidade (6/6 aprovados tal como vieram), mas tirar um gate humano não é a opção conservadora e fica para o João (ver `POST-V6-VALIDATION.md`) | Supervisor (missão pós-V6, 2026-10-07); `ESFORCO_CODEX_POR_ROTA`, `Config.esforco_codex_pela_rota` |
| Numa rota `arquitetura`/`seguranca` subida pelos sinais, o Planner continua a correr mas o plano não espera aprovação humana antes da implementação; a aprovação mantém-se quando o humano declara a rota; ficam todos os restantes gates genuínos (caminhos sensíveis antes da integração, HUMAN, decisões de produto/arquitetura/risco — a rota subida pelos sinais pára no fim do run, com o diff na mão, mesmo sem tocar num caminho listado —, decisão final humana, guardrails). Evidência: 6/6 aprovações reais foram formalidades (POST-V6-VALIDATION.md §3) | João Carvalho, 2026-10-07 («Aprovado: opção (a). Nas rotas subidas pelos sinais, o Planner continua a correr, mas o plano não fica à espera de aprovação humana antes da implementação. Mantém todos os restantes gates genuínos já definidos […] Não alargar o scope.») |

**Adiadas** (decididas à entrada da fase indicada, com dados)

| Decisão | Quando |
|---|---|
| Escritas Git do Supervisor (worktree, branch, commit em `sup/*`) | Entrada do V2 |
| Runner sandboxed para o Claude correr testes | Depois do V1, se as rondas de correção de testes forem uma parte relevante das rondas |
| Envio de PR sem confirmação | V6 |
| Retirar a review Codex de alguma classe; review do plano pelo Codex | V6 |
| Jev em sombra ou replay para classificação | V6, com ≥ 50 tarefas rotuladas |
| Runner remoto | V7, com gatilho |
| Repo próprio e perfis por projeto | V8, com gatilho |
| Merge ou deploy automáticos | Fora deste roadmap |

**Humanas em falta:** nenhuma para este roadmap (a da aprovação do plano
foi tomada a 2026-10-07; o Core Objective está cumprido). As adiadas
decidem-se à
entrada da fase respetiva; dentro do C1, o acesso às conversas pede-se quando a
lista de lacunas o exigir.

## 17. O que não fazer

- Não transformar isto em swarm, votação ou debate entre agentes, nem em papéis
  «CEO/CTO/QA/PM».
- Não dar a um LLM o controlo de invariantes, Git, testes ou gates.
- Não automatizar merge, deploy ou push só porque é possível.
- Não construir camadas sem dados do V0.5 que as justifiquem.
- Não ir para cloud, microserviços, SaaS ou uma framework genérica antes do
  gatilho.
- Não despejar conversas no repo nem persistir hipóteses como factos.
- Não otimizar a ICT à custa das regressões, dos falsos HUMAN ou da quota.
- Não chamar agentes reais nos testes do Supervisor.
