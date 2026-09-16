---
title: Arquitetura da Beta — Mail Reply Assistant
type: architecture
status: approved
approved_by: responsável do projeto
approved_on: 2026-09-16
baseline: main @ cd2955f
tags:
  - architecture
  - beta
  - control-plane
  - dashboard
---

# Arquitetura da Beta

**Fonte de verdade arquitetural** para tudo o que é preciso construir até à beta
convidada. Aprovada em 2026-09-16. Substitui a Architecture Review exploratória:
a fase de exploração terminou.

Quem receber uma tarefa de Dashboard, Knowledge Discovery, runtime, control
plane, onboarding, integrações, replay ou learning loop lê **este** documento
antes de desenhar seja o que for. As decisões da secção 3 estão congeladas e não
se reabrem sem uma contradição técnica objetiva que as torne impossíveis — e
nesse caso a contradição é reportada, não resolvida em silêncio.

Registo de decisão: [`docs/decisoes/2026-09-16-arquitetura-da-beta.md`](../decisoes/2026-09-16-arquitetura-da-beta.md).

---

## 0. Como ler os marcadores de estado

Nenhuma linha deste documento descreve o futuro no presente.

| Marcador | Significado |
|---|---|
| `IMPLEMENTED` | Está em `main` e a correr. Pode ser usado hoje. |
| `IMPLEMENTED — NOT MERGED` | Existe numa branch, com testes, mas **não** está em `main`. Não contar com isto como se estivesse. |
| `PLANNED` | Aprovado, por construir. Não existe código. |
| `DEFERRED` | Deliberadamente fora do âmbito da beta. |

Estado das frentes à data de aprovação:

| Frente | Estado | Onde |
|---|---|---|
| Runtime Python (passagem, núcleo, correio, comércio, IA) | `IMPLEMENTED` | `main` |
| Multi-loja, isolamento, `ENV_FILE` por loja | `IMPLEMENTED` | `main` |
| Onboarding V1, ficha, geração, ativação, preview | `IMPLEMENTED` | `main` |
| Intake público (leads + onboardings, Pages Functions + D1) | `IMPLEMENTED` | `main`, `website/` |
| Métricas, situação, frota, deriva, aprender, reprocessar, eval | `IMPLEMENTED` | `main` |
| Knowledge Discovery V1 — fundação de candidatos (`descoberta/`) | `IMPLEMENTED — NOT MERGED` | `feat/knowledge-discovery-v1` @ `19ff656` |
| Control plane / dashboard / APP D1 | `PLANNED` | — |
| Agente de sincronização (`sincronizar.py`) | `PLANNED` | — |
| Descoberta real a partir de fontes (extração) | `PLANNED` | — |
| Materialização de candidatos na KB | `PLANNED` | — |
| Website V3 | em curso, workstream independente | `docs/website-v3/` |

> **Knowledge Discovery não está integrada.** A branch `feat/knowledge-discovery-v1`
> traz `descoberta/candidatos.py`, `descoberta/registo.py`, `descoberta/revisao.py`
> e `test_descoberta.py`. Até haver merge, qualquer tarefa que dependa disto
> declara a dependência em vez de assumir que o módulo existe.

---

## 1. O que a beta tem de provar

A arquitetura otimiza para conseguir percorrer este caminho de ponta a ponta com
lojas reais, e não para parecer uma plataforma SaaS:

```
site público → lead → onboarding → conta → dashboard da loja → configuração →
integrações → ensinar o assistente → knowledge discovery → revisão de conhecimento →
replay → modo seguro de ativação → emails reais → drafts/escalamentos →
correções do lojista → knowledge candidates → melhoria → estatísticas
```

É uma **beta assistida**. Não é self-service. A secção 7 diz exatamente onde a
nossa intervenção manual continua a ser aceitável.

---

## 2. Diagrama

```mermaid
flowchart TB
    subgraph publico["Público / anónimo"]
        SITE["Site público<br/>Pages + Functions<br/>IMPLEMENTED"]
        D1I[("INTAKE D1<br/>leads, onboardings<br/>IMPLEMENTED")]
        SITE --> D1I
    end

    subgraph cp["Control plane — app.dominio · PLANNED"]
        ACC["Cloudflare Access<br/>identidade"]
        UI["Dashboard<br/>React + TS + Vite<br/>Workers Static Assets"]
        API["API Worker"]
        D1A[("APP D1<br/>stores, memberships, commands,<br/>projections, audit, metrics")]
        ACC --> UI --> API --> D1A
    end

    subgraph host["Host do runtime — por loja · IMPLEMENTED"]
        SYNC["sincronizar.py<br/>PLANNED"]
        RT["passagem.py + nucleo/*<br/>correio/ comercio/ ia/"]
        ADB[("assistente.db")]
        DDB[("descoberta.db<br/>NOT MERGED")]
        KB["lojas/loja/<br/>loja.toml · knowledge/ · prompt/"]
        FICHA[("estado/loja/ficha.json")]
        ENV["(.env — segredos<br/>nunca saem daqui)"]
        RT --- ADB
        RT --- DDB
        RT --- KB
        RT --- FICHA
        RT --- ENV
        SYNC --- RT
    end

    MAIL["Fornecedor de email<br/>Microsoft Graph"]
    SHOP["Shopify — leitura"]
    AI["Fornecedor de IA"]

    RT --> MAIL
    RT --> SHOP
    RT --> AI

    SYNC -->|"HTTPS outbound:<br/>POST estado/projeções<br/>GET comandos<br/>POST resultado"| API
    D1I -.->|"importação manual<br/>criar_loja.py --importar"| FICHA
```

O control plane **nunca** liga ao host. Não há porta nova aberta no runtime.

---

## 3. Decisões congeladas

### 3.1 Runtime — fica como está

O runtime Python mantém-se. Preservados sem alteração: `passagem.py`, `nucleo/*`,
`nucleo/protocolos.py`, `correio/*`, `comercio/*`, `ia/*`, SQLite por loja,
timers/oneshot, guardrails existentes, ausência de `Mail.Send`, Shopify apenas em
leitura, isolamento por loja via `ENV_FILE`.

Não se reescreve em Laravel nem em Node. Não se transforma o núcleo num framework
web. Não se migra estado operacional para uma base central antes da beta.

### 3.2 Control plane separado

Aplicação web nova em `app.<dominio>`, separada do runtime. Responsável por:
identidade, users, stores, memberships, UI, comandos, auditoria, métricas
agregadas, desired state e projections do runtime.

O runtime continua responsável pela execução operacional real.

> **Regra fundadora:** o dashboard exprime **intenção**; o runtime confirma
> **realidade**. Nada é mostrado como efetivo só porque foi pedido.

Exemplo: o dashboard pede «pausar» → comando → o runtime pausa mesmo → o runtime
reporta → o dashboard mostra «Pausada». Entre o pedido e o relato, o estado
visível é «a pausar», nunca «pausada».

Este princípio já existe no repositório e é a razão de `admissao/ativacao.py` ser
derivado e read-only: *«um `ativacao.json` seria uma segunda fonte de verdade, e
ficava velho no primeiro dia.»* O control plane herda essa regra.

### 3.3 Comunicação control plane ↔ runtime — PULL / OUTBOX-INBOX

`PLANNED`. Nenhuma API inbound no host para a beta. Nada de FastAPI no runtime.

Um agente — nome proposto `sincronizar.py` — corre periodicamente no host,
por systemd timer, ao lado dos timers que já existem, e faz apenas HTTPS
**outbound**:

1. `POST` estado, métricas e projections;
2. `GET` comandos pendentes;
3. `POST` resultado de cada comando.

O payload de estado reutiliza o contrato que já existe: `situacao.py --json`,
versionado como `situacao/1`. Não se inventa um segundo formato de estado.

**Token de agente.** Um por loja. Valor em claro apenas no runtime (no `.env`, com
os restantes segredos); no control plane guarda-se só o hash. A loja é **derivada
do token**. Um `loja_id` vindo do corpo do pedido nunca é usado para autorização —
serve, quando muito, para validar contra a loja derivada e rejeitar em caso de
divergência.

**Vocabulário de comandos** (fechado; os nomes finais podem ajustar-se na
implementação, o padrão não):

`descobrir` · `materializar_proposta` · `replay` · `publicar` · `verificar` ·
`pausar` · `retomar` · `aplicar_configuracao` · `decidir_candidato` ·
`pedir_ativacao`

`materializar_proposta` e `publicar` são comandos **distintos**, pela razão de
3.12: o primeiro produz a working copy que o `replay` consome, o segundo escreve
na KB ativa e só é emitido por ato humano depois de o gate passar.

Enquanto uma tabela de comandos em D1 chegar, não entram Cloudflare Queues,
Redis nem Durable Objects.

> O `frota.py` atual — SSH da agência para os hosts — continua a existir como
> ferramenta de operação. Não é o control plane e não se confunde com ele: a
> direção é oposta, e o dashboard não passa a depender de SSH.

### 3.4 Site público — separado

O site público mantém-se separado, em Pages + Functions, com a sua própria D1 de
intake. Website V3 continua um workstream independente. O marketing não bloqueia
a arquitetura do produto, e o produto não obriga a homepage a usar React.

### 3.5 Dashboard — aplicação, não documento

Stack aprovado: **React + TypeScript + Vite**.

Podem ser usados quando fizerem falta: Tailwind, shadcn/ui, TanStack Query, Zod,
React Hook Form.

Evitar: Redux sem necessidade; framework SSR complexo sem necessidade; um
backend-for-frontend duplicado; abstrações SaaS antecipadas.

### 3.6 Deploy do dashboard — Workers com Static Assets

O dashboard vive em Cloudflare: frontend estático React + API server-side + D1.

**Workers com Static Assets**, não Pages. A review anterior tinha registado
«Pages #2»; a documentação atual da Cloudflare recomenda Workers para projetos
novos, e é para lá que vai a evolução de funcionalidades. O requisito
arquitetural — *app separado + frontend React + API Cloudflare + D1* — é o que
está congelado; o veículo é o recomendado hoje.

O intake público existente **não** migra. Está a funcionar em Pages Functions e
não há razão para lhe mexer.

Localização proposta no repositório: `app/`, irmão de `website/`.

### 3.7 Autenticação da beta — Cloudflare Access, atrás de uma fronteira

Para a beta convidada usa-se **Cloudflare Access**. Não se constroem passwords,
password reset nem sessões próprias antes de o produto estar validado.

A autenticação fica isolada atrás de uma fronteira mínima — uma função
`identity(request)` que devolve um utilizador do domínio a partir do que o Access
garantiu. Nenhum outro sítio da aplicação sabe que o Access existe.

**A autorização não pertence ao Cloudflare Access.** A APP D1 continua dona de
stores, memberships e roles. Trocar o Access por Clerk, Better Auth ou outra
solução tem de ser uma alteração à implementação de `identity()` e a mais nada.

### 3.8 D1 — duas bases, dois domínios

| Base | Conteúdo | Porquê |
|---|---|---|
| **INTAKE D1** (existe) | `leads`, `onboardings` | Domínio público e anónimo |
| **APP D1** (`PLANNED`) | users/profile, stores, memberships, agent_tokens, commands, command_results, audit, metrics, projections, desired config | Domínio autenticado e multi-tenant |

Não se migram os leads e onboardings existentes. A ponte entre as duas continua a
ser a importação manual que já existe (`criar_loja.py --importar`), e continua a
ser assistida na beta.

### 3.9 Modelo de domínio — `admissao/campos.py` continua único

`admissao/campos.py` é a definição canónica dos campos de admissão e configuração.
O próprio módulo já diz que o formulário, o mapa do Tally, a validação, o relatório
de lacunas e os moldes de prosa são **projeções** dessa tabela.

O dashboard passa a ser mais uma projeção. **Não se redefinem campos em React.**

- Gerador `PLANNED`, a partir de `admissao/campos.py`;
- saída proposta: `app/content/campos.json`;
- **invariante:** alterar um campo no domínio Python faz falhar um teste de
  paridade se a projeção consumida pelo dashboard ficar desatualizada.

Sem esse teste, a projeção não entra.

### 3.10 Configuração — desired vs effective

`ficha.json` **não** se move para D1 como fonte de verdade. O risco a evitar é
dupla verdade silenciosa.

| | Onde vive | Quem escreve |
|---|---|---|
| **Desired configuration** | APP D1, em revisões | o lojista, pelo dashboard |
| **Effective configuration** | `estado/<loja>/ficha.json` + `lojas/<loja>/` | o pipeline do runtime |

O pipeline existente continua responsável por validação, geração, guardas e
aplicação real — `admissao/validacao.py`, `admissao/gerar.py`, `admissao/guardas.py`.
O dashboard não escreve ficheiros de loja.

**Fluxo:**

```
dashboard propõe  →  control plane grava revisão desired (N)
                  →  comando aplicar_configuracao(desired_revision=N)
                  →  runtime aplica pelo pipeline autorizado
                  →  runtime reporta effective_revision=N + hashes
                  →  dashboard mostra "Aplicada"
```

**Revisões, para não haver stale writes:**

- `desired_revision` é um inteiro monotónico por loja, na APP D1;
- uma submissão do dashboard carrega a revisão que o utilizador estava a editar;
  se já não for a atual, é rejeitada com conflito — dois separadores abertos não
  se sobrepõem em silêncio;
- o comando carrega `desired_revision`;
- o runtime compara `desired_revision` com a `effective_revision` que já aplicou e
  resolve sempre por uma destas tres saidas, sem ambiguidade:

| Comparação | Resultado | Comportamento |
|---|---|---|
| `desired_revision < effective_revision` | `STALE` | recusa. É um comando antigo ou fora de ordem; não aplica nada. |
| `desired_revision == effective_revision` | `ALREADY_APPLIED` | **sucesso idempotente / no-op**. Não volta a aplicar; reporta a `effective_revision` e os hashes/estado efetivo atuais. |
| `desired_revision > effective_revision` | aplicar | segue o pipeline autorizado normalmente. |

- o `id` do comando continua a ser a proteção **primária** contra reexecução. A
  revisão é proteção **adicional** contra ordem incorreta, retries, intents
  antigos e resultados perdidos;
- por isso um resultado HTTP perdido depois de a configuração já ter sido
  aplicada não pode transformar-se em erro visível ao lojista: a reentrega cai em
  `ALREADY_APPLIED` e devolve o estado efetivo real;
- o runtime reporta `effective_revision` e os sha256 dos ficheiros gerados, que o
  `admissao/gerar.py` já calcula e guarda na ficha;
- estado visível no dashboard:
  `effective_revision == desired_revision` → **Aplicada**;
  `effective_revision < desired_revision` → **Pendente**, com o comando à vista;
  comando falhado → **Não aplicada**, com o motivo.

Até este contrato estar provado em produção, a ficha e os ficheiros da loja são a
configuração efetiva, e a D1 não finge que uma alteração está ativa.

### 3.11 Knowledge Candidates — uma fonte de verdade, e é a `descoberta.db`

Resolve a ambiguidade que sobrou da review anterior.

> **`estado/<loja>/descoberta.db` é a source of truth dos Knowledge Candidates.**
> A APP D1 tem uma **projeção e superfície de controlo**, e mais nada.

Isto não é novo: a decisão de 2026-09-16 sobre Knowledge Discovery V1 já diz que o
estado de candidatos é *estado de máquina por loja*, e que `descoberta.db`
pertence a `descoberta/registo.py`.

**Fluxo:**

```
runtime cria candidato  →  sincroniza projeção para APP D1
                        →  lojista aprova / edita / rejeita / pergunta
                        →  comando decidir_candidato
                        →  descoberta.db grava a decisão (com revisto_por e revisto_em)
                        →  runtime sincroniza estado efetivo
                        →  dashboard atualiza
```

A aprovação visual no dashboard **não** altera a verdade operacional. Enquanto o
runtime não confirmar, o candidato aparece como decisão pendente.

Não se escreve uma segunda implementação do domínio de candidatos em JavaScript.
O vocabulário — tipos `FACT`, `POLICY`, `PROCEDURE`, `ESCALATION_HINT`,
`QUESTION_FOR_MERCHANT`; estados `a_rever → aprovado | editado | rejeitado |
perguntar`; `dedupe_key` — é o de `descoberta/candidatos.py` e o dashboard
limita-se a mostrá-lo.

### 3.12 Conhecimento ativo

A KB ativa continua em `lojas/<loja>/knowledge/*.md`, em Git, com commit humano.

**Não existe crawler → produção.** O fluxo único e congelado é:

```
fonte → candidato → revisão/aprovação humana
      → materialização PROPOSTA (working copy, não ativa)
      → replay e gates sobre a proposta
      → se passar: publicação / materialização EFETIVA, por commit humano
      → conhecimento ativo
```

Dois conceitos distintos, e o documento nunca os confunde:

| | O que é | Onde vive | Efeito |
|---|---|---|---|
| **Proposed materialization** | render temporário do candidato aprovado, usado como entrada do replay | working copy / representação não ativa, fora da `knowledge/` publicada | **nenhum**. Nunca está ativa, nunca afeta drafts reais |
| **Publication / active materialization** | escrita final em `lojas/<loja>/knowledge/*.md` + commit humano | Git, KB ativa | passa a conhecimento ativo |

**Nenhum replay precisa de alterar primeiro a KB ativa.** O replay corre sempre
contra a materialização proposta; só depois de os gates passarem é que existe
publicação, e a publicação continua a exigir commit humano (`PLANNED`), como
qualquer alteração à `knowledge/`.

Aprovar um candidato **não** publica. Aprovar produz a proposta; publicar é um
segundo ato humano, depois do replay.

### 3.13 Segredos

Credenciais reais de email, Shopify e IA continuam fora do control plane. Vivem no
`.env` do host, por instalação, com `ENV_FILE` a garantir que duas lojas no mesmo
host não partilham ficheiro.

**A APP D1 nunca recebe o valor de uma credencial.** Recebe apenas estado:

`configurado` · `em falta` · `válido` · `erro` · `última verificação`

O `verificar.py` já produz exatamente este tipo de resultado, incluindo a
confirmação de que a aplicação não alcança outras caixas do inquilino.

A beta continua com configuração assistida de segredos. Self-service de credenciais
não bloqueia a primeira beta, mas o dashboard é desenhado para o poder receber
depois: o estado já lá está, falta só a escrita.

### 3.14 Emails e PII

Corpos de emails **não** são replicados para a D1 para construir o dashboard.

Factos do runtime, para não haver enganos:

- os corpos dos emails recebidos **não** são guardados localmente — o
  `reprocessar.py` vai buscá-los à caixa pelo `internetMessageId`;
- o que `assistente.db.processados.corpo` guarda é o **rascunho que a IA escreveu**,
  para a medição de deriva;
- a caixa do fornecedor de email é a fonte de verdade dos emails.

A APP D1 recebe o mínimo: identificadores seguros, categoria, ação, motivo,
resultado, timestamps e métricas.

**Quando a UI precisar de detalhe**, o detalhe não é pré-copiado: é pedido. Um
comando devolve, para um caso específico e num resultado de comando de vida curta,
o excerto minimizado necessário à decisão que está a ser tomada — por exemplo o
diff entre o rascunho e o que o lojista enviou, que é o que o
`medir_deriva.py --comparar-gravado` já sabe calcular. A D1 não se torna um arquivo
de emails por conveniência de UI.

### 3.15 Estatísticas

Usam-se os dados que o runtime já tem: `metricas.py`, a tabela `consumo` e a tabela
`processados`.

A APP D1 recebe agregados suficientes para a UI — analisados, drafts, escalados,
alterações do lojista, custo, tokens, latência — e não eventos em bruto.

Nenhum pipeline de analytics antes da beta.

### 3.16 Auditoria

A APP D1 tem um registo **append-only** das ações importantes do dashboard:
alteração de configuração desejada, decisão sobre candidato, comandos emitidos,
mudança de regime, pedidos de ativação.

Cada linha: loja, ator, ação, alvo, quando, e before/after quando fizer sentido.

Sem UI avançada de diffs nesta fase.

### 3.17 Ensinar o assistente

Funcionalidade central da beta. Três coisas semanticamente distintas, que nunca se
misturam numa prompt gigante:

| | O quê | Onde acaba |
|---|---|---|
| **A. Como responder** | tom, comprimento, tratamento, emojis, voz | campo estruturado → `prompt/voz.md` |
| **B. O que é verdade na loja** | factos, políticas, procedimentos, exceções | Knowledge Candidate tipado → KB |
| **C. O que o assistente pode fazer** | regime, permissões, autonomia | configuração, com gates |

> **Texto livre do lojista é INPUT, não é conhecimento ativo.**

Tem de ser interpretado para um campo estruturado ou para um Knowledge Candidate
tipado antes de tocar seja no que for. Nunca é concatenado à prompt.

---

## 4. Sources of truth

Onde há duas cópias, só uma manda. Esta tabela é o árbitro.

> Tudo o que a tabela nomeia como APP D1 — e a projeção `app/content/campos.json` — é `PLANNED`. Os nomes de tabelas e ficheiros são propostas; o que está congelado é **quem manda em quê**.

| Objeto | Source of truth | Projeção / cache | Quem escreve na SoT | Como sincroniza |
|---|---|---|---|---|
| Schema/modelo de campos | `admissao/campos.py` | `app/content/campos.json` | humano, por commit | gerada no build, com teste de paridade |
| Lead | INTAKE D1 `leads` | — | Function pública `/api/lead` | não sincroniza |
| Onboarding original | INTAKE D1 `onboardings` | — | Function pública `/api/onboarding` | importação manual assistida |
| Identity | Cloudflare Access | APP D1, espelho de perfil | o IdP | por pedido, via `identity(request)` |
| Store | APP D1 `stores` | pasta da loja no host | control plane | ligadas pelo token de agente |
| Membership | APP D1 `memberships` | — | control plane | — |
| Desired configuration | APP D1, revisões | — | dashboard (lojista) | vai por comando |
| Effective configuration | `estado/<loja>/ficha.json` | APP D1 `effective_config` | pipeline de `admissao/` | `POST` do agente |
| Generated store config | `lojas/<loja>/` (`loja.toml`, `knowledge/`, `prompt/`) | hashes na APP D1 | `admissao/gerar.py` + commit humano | só hashes |
| KB ativa | `lojas/<loja>/knowledge/*.md` (Git) | índice read-only na APP D1 | publicação por commit humano, depois do gate (3.12) | `POST` do agente |
| Knowledge Candidates | `estado/<loja>/descoberta.db` | APP D1 `knowledge_candidates` | `descoberta/registo.py` | projeção sobe; decisões descem por comando |
| Secrets | `.env` do host (`ENV_FILE`) | **nenhuma** | humano / operação | nunca sincroniza valores |
| Integration status | runtime (`verificar.py`) | APP D1 `integration_status` | runtime | `POST` do agente, só estado |
| Automation status (regime) | runtime (`REGIME`, config) | APP D1 `store_runtime_state` | runtime | `POST` do agente; alterações por comando |
| Email bodies (recebidos) | caixa do fornecedor | **nenhuma** | fornecedor | nunca sincroniza |
| Draft bodies | `assistente.db.processados.corpo` | **nenhuma** por omissão | runtime | só a pedido, por comando, minimizado |
| Operational email state | `assistente.db` (`processados`, `compromissos`) | APP D1 `case_summaries` | runtime | `POST` do agente, minimizado |
| Replay corpus | caixa + `assistente.db` + `lojas/<loja>/casos.json` | **nenhuma** | runtime | nunca sincroniza |
| Replay summary | execução no runtime | APP D1 `replay_runs` | runtime | `POST` do agente, agregados |
| Metrics | `assistente.db` (`consumo`, `processados`) | APP D1 `metrics_daily` | runtime | `POST` do agente, agregados |
| Audit | APP D1 `audit_log` | — | API do control plane | append-only, local |
| Commands | APP D1 `commands` | livro local de ids executados | control plane cria; runtime reporta resultado | pull pelo agente |

Três notas para evitar leituras erradas:

- **Commands**: a APP D1 é dona da existência do comando. O livro local do runtime
  existe só para idempotência — «já executei este id?» — e não é autoridade sobre
  nada.
- **Effective configuration**: a APP D1 guarda uma cópia para a UI poder mostrar o
  que está a correr. Essa cópia nunca é lida pelo runtime.
- **A ficha e os ficheiros da loja não são duas verdades.** A
  `estado/<loja>/ficha.json` é o **registo** da configuração efetiva: guarda os
  valores confirmados e o sha256 de cada ficheiro tal como o gerador o escreveu.
  `lojas/<loja>/` são os **artefactos** que o runtime lê em execução. Divergirem é
  um erro detetável, e o `admissao/gerar.py` já recusa escrever por cima de um
  ficheiro que não bate com nenhum dos dois — é assim que uma edição manual à KB
  não é apagada por um gerador.

---

## 5. Contrato de comandos

`PLANNED`. Não se implementa nesta sessão; congela-se o padrão.

**Campos mínimos:**

| Campo | Notas |
|---|---|
| `id` | opaco, é a chave de idempotência |
| `store` | derivada do token na entrega, nunca do corpo |
| `type` | vocabulário fechado (3.3) |
| `payload` | JSON validado contra o tipo |
| `created_at` | |
| `state` | `pending` → `running` → `succeeded` \| `failed` \| `expired` |
| `attempts` | |
| `last_error` | mensagem curta, sem segredos e sem PII |
| `started_at`, `finished_at` | |
| `desired_revision` | quando aplicável (3.10) |
| `expires_at` | |

**Regras:**

- **Idempotentes.** Reentregar um comando devolve o resultado anterior; não
  executa outra vez. Reentrega nunca produz erro por já ter sido aplicada.
  Guardar só os ids não chega para isso — é preciso guardar o **resultado**.
  Congela-se por isso um **execution ledger** local no runtime, uma linha por
  `command_id`, com no mínimo:

| Campo | Notas |
|---|---|
| `command_id` | chave primária do ledger |
| `status` | `running` \| `succeeded` \| `failed` |
| `finished_at` | |
| `result_summary` e/ou `result_ref` | suficiente para **reenviar** o resultado sem reexecutar |

  Sem PII e sem segredos — o ledger guarda o mínimo necessário para reenviar,
  não o material de trabalho.

  Semântica:

```
command_id nunca visto
  → executar
  → persistir o resultado no ledger local ANTES de confirmar ao control plane
  → POST do resultado

mesmo command_id outra vez
  → NÃO executar
  → reenviar o resultado já persistido
```

  A ordem «persistir antes de confirmar» é o que cobre o caso em que a execução
  terminou mas o POST do resultado se perdeu: na reentrega o comando já está no
  ledger, não volta a correr, e o resultado real é reenviado.

  A **APP D1 continua source of truth** da existência e do estado do comando. O
  ledger local é apenas mecanismo de execução e idempotência do runtime, não uma
  segunda autoridade sobre comandos.
- **Bounded.** Todo o comando tem um limite de trabalho e de tempo. Um `replay`
  sobre «tudo» é um comando com âmbito explícito, não um convite.
- **Auditáveis.** Emissão e resultado entram no `audit_log`.
- **Polling.** O agente corre por timer. Um comando entregue fica `running` com um
  prazo; se o prazo passar sem resultado, volta a `pending` e conta uma tentativa.
- **Retry.** Falha transitória volta a `pending` com recuo crescente até ao limite
  de tentativas; depois fica `failed` e visível.
- **Expiry.** Passado `expires_at` fica `expired` e não é entregue. Um comando de
  configuração expirado não pode reaparecer meses depois e aplicar uma intenção
  antiga — a guarda da `desired_revision` é a segunda rede.
- **Duplicados.** Mesmo `id` → nunca duas execuções. Comandos de configuração
  também são protegidos pela ordem das revisões, com a semântica de 3.10:
  `<` → `STALE` (recusa), `==` → `ALREADY_APPLIED` (no-op bem sucedido, reporta o
  estado efetivo), `>` → aplica.

---

## 6. Multi-tenancy e autorização

Congelado:

- o isolamento por loja continua fundamental, no runtime e no control plane;
- **toda** a autorização do dashboard passa por membership;
- um `store_id` vindo do browser nunca é fonte de autorização — decide-se sempre
  pela membership do utilizador autenticado;
- a loja do runtime é resolvida **a partir do token do agente**;
- o token da loja A nunca alcança a loja B;
- testes de isolamento são obrigatórios, não opcionais: um pedido de A a dados de B
  devolve negação, e o teste existe antes de a funcionalidade ser dada como pronta.

Sem RBAC de empresa. Para a beta, `owner` e `member` chegam. Um papel novo exige
necessidade provada, não antecipada.

O runtime já tem um precedente disto: o `verificar.py` confirma que a aplicação
**não** consegue ler mais nenhuma caixa do inquilino. O control plane herda a
mesma postura — o teste que interessa é o que prova que o acesso indevido falha.

---

## 7. Beta assistida vs self-service

| | Beta assistida (agora) | Self-service (depois) |
|---|---|---|
| Registo Microsoft / consentimento | nosso | do lojista |
| Ligação Shopify | nossa | do lojista |
| Credenciais | nossas, no host | do lojista, por fluxo próprio |
| Criação da loja no host | nossa | automática |
| Ativação (ensaio → produção) | pedida no dashboard, executada por nós | com gates automáticos |
| Troubleshooting | nosso | suporte + diagnóstico próprio |

O que a beta assistida **não** impede de testar — e é exatamente isto que queremos
validar: dashboard, ensinar o assistente, Knowledge Discovery, candidatos, replay,
drafts, correções, estatísticas e o learning loop.

Nenhuma funcionalidade de self-service atrasa a validação principal.

---

## 8. Learning loop da beta

Versão mínima congelada:

```
draft preparado
  → lojista altera antes de enviar
  → sistema deteta divergência          (medir_deriva.py)
  → agrupa/identifica padrão            (aprender.py)
  → pergunta "porque alteraste?"        (aprender.py --perguntar)
  → explicação do lojista
  → Knowledge Candidate tipado          (descoberta/)
  → revisão / aprovação humana          (dashboard)
  → materialização PROPOSTA             (working copy, não ativa — 3.12)
  → replay e gates sobre a proposta     (reprocessar.py, eval.py)
  → publicação, se passar               (commit humano)
  → melhoria confirmada
```

A ordem é a de 3.12 e não se inverte: aprovação produz proposta, o replay corre
sobre a proposta, e só um gate verde abre a publicação.

Reutiliza-se o que existe. Não se escreve um segundo motor de aprendizagem.

**A beta pode automatizar:** deteção, agrupamento, proposta de candidato, execução
de replay, checks.

**A beta não automatiza:** aprovar política, **publicar** conhecimento — nenhuma
publicação é automática, mesmo com gate verde —, alterar limiares críticos,
aplicar texto livre diretamente à KB. Todos exigem
decisão humana registada.

---

## 9. Replay

Importante para a beta, e começa simples. Sem UI analítica.

O que temos de conseguir mostrar:

> «Com esta alteração, X dos Y casos históricos passariam a ser tratados
> corretamente.»

- Corpus e execução ficam no runtime — `reprocessar.py`, `eval.py`, `medir_deriva.py`
  já fazem o trabalho;
- a APP D1 recebe o resumo: contagens, deltas, o que melhorou e o que piorou;
- corpos históricos não sobem ao control plane.

Replay é um **gate** antes de **publicar** conhecimento que altere comportamento,
não um relatório para arquivar.

O replay corre sempre sobre a **materialização proposta** (3.12) — working copy,
nunca ativa. Não altera a KB ativa, não afeta drafts reais e não requer publicação
prévia. Gate verde autoriza a publicação; não a executa.

---

## 10. Autonomia por categoria

Não bloqueia o primeiro vertical slice.

A arquitetura deixa espaço explícito para autonomia por categoria — `human`,
`simulation`, `draft`, e mais tarde níveis superiores — mas a beta implementa o
mínimo que a beta assistida precisa.

**Esta arquitetura não autoriza envio autónomo generalizado.** A ausência de
`Mail.Send` mantém-se.

---

## 11. Dashboard V1

Doze superfícies, não doze páginas. O agrupamento proposto é o da coluna «Ecrã».

| # | Superfície | Ecrã | Prioridade |
|---|---|---|---|
| 1 | Login | Access | **Vertical slice** |
| 2 | Lista/seletor de lojas | Lojas | **Vertical slice** |
| 3 | Visão geral | Loja · Visão geral | **Vertical slice** |
| 4 | Prontidão / configuração | Loja · Configuração | Antes da beta |
| 10 | Integrações / estado | Loja · Configuração | Antes da beta |
| 5 | Ensinar o assistente | Loja · Ensinar | Antes da beta |
| 6 | Knowledge Candidates | Loja · Conhecimento | Antes da beta |
| 7 | Conhecimento atual | Loja · Conhecimento | Antes da beta |
| 8 | Casos / correções | Loja · Casos | Antes da beta |
| 9 | Replay / resultados sobre a proposta, e publicação humana | Loja · Casos | Antes da beta |
| 11 | Automação / ativação | Loja · Visão geral | Antes da beta |
| 12 | Estatísticas mínimas | Loja · Visão geral | Antes da beta |

**MUST HAVE — FIRST VERTICAL SLICE**

Login, lista de lojas e uma visão geral que mostre estado **real** vindo do runtime,
mais um comando que dê a volta completa (`pausar`/`retomar`). É a prova de que o
contrato da secção 3.3 funciona. Sem isto, tudo o resto é desenho.

**MUST HAVE — BEFORE INVITED BETA**

Configuração com desired/effective visível · integrações com estado · ensinar ·
candidatos com decisão · conhecimento atual em leitura · casos e correções ·
replay com resumo sobre a materialização proposta · publicação humana depois do
gate · ativação pedida pelo dashboard · estatísticas mínimas · auditoria a gravar.

**AFTER BETA**

Self-service de credenciais · UI de diffs · autonomia por categoria configurável ·
billing · admin multi-cliente · notificações · gestão de equipa.

---

## 12. Macros de execução

Orientadas a resultado visível. O **caminho crítico** está assinalado com 🔴.

| # | Macro | Resultado visível | Depende de | Workstream | Blocker real | Não entra |
|---|---|---|---|---|---|---|
| **M0** | **Foundation** 🔴 | Contrato escrito e testável: schema da APP D1, `identity()`, esqueleto Worker + Vite, projeção de `campos.py` com teste de paridade | — | A + B | — (constrói-se e testa-se local: Worker local, APP D1 de desenvolvimento, React/Vite) | UI real, sync real |
| **M1** | **First visible dashboard** 🔴 | Login por Access, lista de lojas, visão geral de uma loja com dados ainda semeados à mão | M0 | A | conta Cloudflare com Access **e** o hostname `app.<dominio>` decidido e configurado no Access | comandos, escrita |
| **M2** | **Runtime sync** 🔴 | `sincronizar.py` a correr por timer; a visão geral mostra estado **real**; `pausar`/`retomar` dão a volta completa | M1 | B | token de agente por loja | configuração, candidatos |
| **M3** | **Teach / knowledge** 🔴 | O lojista altera configuração no dashboard e vê **Pendente → Aplicada**; conhecimento atual em leitura | M2, M0 | A + B | — | edição livre da KB |
| **M4** | **Discovery** 🔴 | Candidatos reais visíveis; aprovar/editar/rejeitar/perguntar com confirmação do runtime | M2, **merge de `feat/knowledge-discovery-v1`** | C + A | merge por fazer | materialização automática |
| **M5** | **Replay** 🔴 | «X de Y casos passariam a ser tratados corretamente», a partir do dashboard | M2 | B + A | — | UI analítica |
| **M6** | **Learning loop** 🔴 | **Ciclo mínimo completo demonstrável:** correção humana → explicação → candidato → aprovação → materialização proposta → replay → publicação humana se passar → melhoria confirmada | M4, M5, M3 | B + C | — | aprovação ou publicação automática |
| **M7** | **Stats / activation** 🔴 | Estatísticas mínimas; pedido de ativação e mudança de regime pelo dashboard | M2 | A + B | — | billing, alertas |
| **M8** | **Hardening** 🔴 | Testes de isolamento a passar; rate limiting; auditoria revista; Public Hardening da Fase 5 | M3, M4, M7 | E | — | pentest externo |
| **M9** | **Invited beta** 🔴 | Lojistas reais a usar o dashboard | M8, **M5**, **M6** | todos | segundo cliente real | self-service |

**Caminho crítico:** M0 → M1 → M2 → M3 → M4 → M7 → M8 → M9, com **M5 e M6 no
caminho crítico** por M9 depender deles.

M5 e M6 **não são opcionais**. A secção 1 e o Dashboard V1 exigem que a beta
convidada consiga percorrer o ciclo inteiro — `correção humana → explicação →
candidato → aprovação → materialização proposta → replay → publicação humana →
melhoria confirmada` (3.12, 8, 9). Sem replay e sem learning loop essa validação
não acontece e a beta não tem o que provar. M9 depende da **conclusão funcional
mínima** de M5 e M6 — replay a correr sobre uma proposta e a fechar o ciclo até à
publicação humana — não da versão completa de cada um. A publicação continua a
ser um ato humano: M6 fecha o ciclo, não o automatiza.

Isto **não serializa** trabalho independente: M5 arranca assim que M2 fechar e
M6 assim que M3, M4 e M5 fecharem, ambos em paralelo com M7 e M8. Só a abertura
da beta espera por eles. M6 depende também de M3 porque o ciclo termina numa
publicação confirmada e visível no dashboard.

M4 tem um blocker administrativo, não técnico — a branch está pronta e por integrar.

O hostname `app.<dominio>` e a configuração real do Cloudflare Access são
necessários para deploy e login reais (M1), não para a Foundation: M0 constrói-se
e testa-se localmente.

Website V3 corre em paralelo do princípio ao fim e não bloqueia nenhuma macro.

---

## 13. Workstreams paralelos

| | Workstream | Território | Toca em |
|---|---|---|---|
| **A** | Dashboard | `app/` (frontend, Worker, schema da APP D1) | só `app/` |
| **B** | Runtime ↔ control plane | `sincronizar.py`, leitores em `situacao.py` / `metricas.py` | raiz do runtime |
| **C** | Knowledge Discovery | `descoberta/`, `test_descoberta.py` | `descoberta/` |
| **D** | Website V3 | `website/`, `docs/website-v3/` | só `website/` |
| **E** | Hardening | testes de isolamento, `website/functions/`, revisão | transversal, em janela própria |

**Pontos reais de serialização** — só estes:

1. **O contrato da API** (M0) é escrito antes de A e B trabalharem em paralelo.
   Enquanto não existir, os dois estão a adivinhar um do outro.
2. **A projeção de `campos.py`** (M0): o gerador e o teste de paridade são de B;
   o consumo é de A. O ficheiro gerado é território de B.
3. **O merge de `feat/knowledge-discovery-v1`** antecede M4 para C e A.
4. **O schema da APP D1** tem um dono — A. B propõe colunas, não as cria.
5. **`ROADMAP.md` e `docs/decisoes/`** são pontos de contenção clássicos. Quem lá
   escreve fá-lo numa alteração pequena e isolada.

Fora disto, A, B, C, D e E trabalham em worktrees separados sem colisão.

---

## 14. Gatilhos de migração futura

Não se migra por calendário. Migra-se quando o sintoma aparecer.

| Migração | Gatilho real |
|---|---|
| SQLite → Postgres | Contenção de escrita observada, ou uma pergunta de produto que exija consulta entre lojas e que a agregação de projeções já não responda |
| Tabela `commands` → fila real | Latência de comando a incomodar por causa do intervalo de polling, ou volume que torne a varredura da tabela cara |
| Cloudflare Access → auth de produto | O primeiro lojista que tenha de convidar um colega sozinho; ou a beta deixar de ser por convite |
| Runtime por loja → multi-tenant | Custo por loja parado a dominar a economia unitária, ou o esforço de operação por loja a crescer mais depressa que o número de lojas |
| Segredos locais → vault/control plane | Self-service de credenciais entrar no âmbito; ou rotação manual a tornar-se recorrente |
| Beta assistida → onboarding self-service | Os passos manuais estarem estáveis, documentados e repetidos sem surpresa em três lojas seguidas |

Nenhum destes é um número inventado. Cada um é um sintoma que se reconhece quando
acontece.

A decisão de [alojamento híbrido](../decisoes/2026-09-10-alojamento-hibrido.md)
continua em vigor e traz os seus próprios gatilhos de revisitação.

---

## 15. Non-goals antes da beta

Salvo blocker comprovado, nada disto se constrói:

Laravel rewrite · Node rewrite do runtime · centralização do runtime · Postgres ·
microservices · Kubernetes · Redis · WebSockets/real-time · billing sofisticado ·
Gmail · multi-idioma completo · dashboard admin de empresa · editor livre da KB ·
auto-publicação irrestrita · auto-send generalizado · RAG/vector DB por moda ·
analytics sofisticado.

Um non-goal só sai desta lista com uma decisão registada em `docs/decisoes/`.

---

## 16. O que não deve ser redesenhado

Lista curta, para quem chega com vontade de melhorar:

- o runtime Python e a sua divisão em camadas;
- `admissao/campos.py` como única definição de campos;
- o pipeline de geração, com guardas e sha256 de posse dos ficheiros;
- o vocabulário e os estados dos Knowledge Candidates;
- a KB em Markdown, com commit humano;
- a direção da comunicação: só outbound do host;
- a separação desired/effective;
- a ausência de `Mail.Send` e o Shopify em leitura.

Encontrar um problema real em qualquer destes pontos é motivo para o **reportar**,
não para o corrigir por iniciativa própria.
