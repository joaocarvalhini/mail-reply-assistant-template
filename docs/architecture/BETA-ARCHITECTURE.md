---
title: Arquitetura da Beta — Mail Reply Assistant
type: architecture
status: approved
approved_by: responsável do projeto
approved_on: 2026-09-16
amended_on: 2026-09-17
baseline: main @ 403c496
tags:
  - architecture
  - beta
  - control-plane
  - dashboard
  - self-service
---

# Arquitetura da Beta

**Fonte de verdade arquitetural** para tudo o que é preciso construir até à beta
convidada. Aprovada em 2026-09-16 e **emendada em 2026-09-17** para
**self-service-first**. Substitui a Architecture Review exploratória: a fase de
exploração terminou.

Quem receber uma tarefa de Dashboard, Knowledge Discovery, runtime, control
plane, onboarding, provisionamento, integrações, credenciais, publicação de
conhecimento, utilização de IA, replay ou learning loop lê **este** documento
antes de desenhar seja o que for. As decisões da secção 3 estão congeladas e não
se reabrem sem uma contradição técnica objetiva que as torne impossíveis — e
nesse caso a contradição é reportada, não resolvida em silêncio.

Registos de decisão:

- [`docs/decisoes/2026-09-16-arquitetura-da-beta.md`](../decisoes/2026-09-16-arquitetura-da-beta.md) — a arquitetura base;
- [`docs/decisoes/2026-09-17-beta-self-service-first.md`](../decisoes/2026-09-17-beta-self-service-first.md) — a emenda self-service-first, que a supersede em parte.

---

## 0. Como ler os marcadores de estado

Nenhuma linha deste documento descreve o futuro no presente.

| Marcador | Significado |
|---|---|
| `IMPLEMENTED` | Está em `main` e a correr. Pode ser usado hoje. |
| `PLANNED` | Aprovado, por construir. Não existe código. |
| `EXTERNAL` | Aprovado, mas depende de um terceiro. Não se resolve com engenharia. |
| `DEFERRED` | Deliberadamente fora do âmbito da beta. |

Estado das frentes a 2026-10-05, verificado linha a linha contra `main` @ `abeb157` (uma frente só implementada em parte está partida em duas linhas):

| Frente | Estado | Onde |
|---|---|---|
| Runtime Python (passagem, núcleo, correio, comércio, IA) | `IMPLEMENTED` | `main` |
| Multi-loja, isolamento, `ENV_FILE` por loja | `IMPLEMENTED` | `main` |
| Onboarding V1, ficha, geração, ativação, preview | `IMPLEMENTED` | `main` |
| Intake público (leads + onboardings, Pages Functions + D1) | `IMPLEMENTED` | `main`, `website/` |
| Métricas, situação, frota, deriva, aprender, reprocessar, eval | `IMPLEMENTED` | `main` |
| Medição de consumo e custo por loja (`consumo`, `nucleo/custo.py`) | `IMPLEMENTED` | `main` |
| Knowledge Discovery V1 — fundação de candidatos (`descoberta/`) | `IMPLEMENTED` | `main` @ `403c496` |
| Control plane / dashboard / APP D1 (`app/`) | `IMPLEMENTED` | `main` @ `86d4081` (M0, M1, M2-E) e `009779f` (M2-F); em produção desde o M1-E3, a 2026-09-21 |
| Claim de onboarding e passo 1 do wizard («Loja») | `IMPLEMENTED` | `main` @ `86d4081`; validado em produção no M1-E3 |
| Passo 3 do wizard («Shopify»: entrada pelo App URL e estado da integração) | `IMPLEMENTED` | `main` @ `8dcedb6` (MRA-07); smoke de dev store por correr |
| Passos seguintes do wizard (Email, Conhecimento, Testar, Ativar) | `PLANNED` | — |
| Agente de sincronização, por loja (`sincronizar.py`) | `IMPLEMENTED` | `main` @ `86d4081` (M2-E); validado no host `beta-1` no E2E do M2-F, a 2026-10-01 |
| Agente de provisionamento, por host (`provisionador.py`) | `IMPLEMENTED` | `main` @ `86d4081` (M2-C, fechado num host real no M2-D) |
| Envelope encryption das credenciais (`app/src/cifra.js`) | `IMPLEMENTED` | `main` @ `86d4081` (M0); guarda o token Shopify desde o callback da MRA-04 |
| Corretor de credenciais por OAuth — Shopify (instalação, callback, webhooks de conformidade e `app/uninstalled`, `GET /v1/credenciais` com refresh) | `IMPLEMENTED` | `main` @ `0f055e5` (MRA-02/03/04), `3920ab4` (MRA-05), `fa2dba6` (MRA-06); smoke de dev store por correr. Tratamento completo de `customers/*` (apagar/exportar no runtime): **blocker obrigatório de Beta Ready** (decisão do owner, 2026-10-08) |
| Corretor de credenciais por OAuth — Microsoft | `PLANNED` | — |
| Runtime lê o token Shopify do control plane (loja self-service; a Tripat3s mantém client credentials) | `IMPLEMENTED` | `main` @ `8852c37` (MRA-08) |
| Publicação de conhecimento por versão imutável | `PLANNED` | — |
| Ledger de crédito append-only, lease e liquidação (`app/src/ledger.js`) | `IMPLEMENTED` | `main` @ `86d4081` (M0) |
| Lease e reporte de utilização no plano de agente (`GET /v1/lease`, `POST /v1/utilizacao`) | `IMPLEMENTED` | `main` @ `e4210e3` (BR-01); smoke em D1 real por correr |
| Enforcement de utilização no runtime (reserva local, custo máximo, sem orçamento) | `PLANNED` | — (BR-02). **Sem isto nenhuma loja da beta faz a primeira chamada de IA real** |
| Adaptador Shopify em GraphQL Admin API (M3-R1) | `IMPLEMENTED` | `main` @ `f44cf42`; smokes de dev store por correr (gates de rollout, não do merge) |
| Ajuda contextual, Setup Copilot, Support Bundle | `PLANNED` | — |
| Descoberta real a partir de fontes (extração) | `PLANNED` | — |
| Materialização de candidatos na KB | `PLANNED` | — |
| App Shopify de public distribution (app review, PCD nível 2) | `EXTERNAL` | track S, secção 7.6 |
| Website V3 | em curso, workstream independente | `docs/website-v3/` |

> **Knowledge Discovery está integrada.** O merge de `feat/knowledge-discovery-v1`
> está em `main` (`403c496`), com `descoberta/candidatos.py`, `descoberta/registo.py`,
> `descoberta/revisao.py` e `test_descoberta.py`. O blocker administrativo que a
> macro de Discovery tinha deixou de existir.

---

## 1. O que a beta tem de provar

A arquitetura otimiza para conseguir percorrer este caminho de ponta a ponta com
lojas reais, **sem que o operador toque em código, servidor, `.env`, base de
dados, PowerShell ou commits por loja**:

```
convite → Access (OTP) → claim → store + membership
  → wizard 1 · Loja         → desired config rev.1 → provisioning job
  → provisionador.py        → estado/ lojas/ env/ bases/ token/ sincronizar@
  → wizard 2 · Email        → OAuth delegado Microsoft → caixa validada
  → wizard 3 · Shopify      → instalação a partir da Shopify → OAuth → shop associada
  → wizard 4 · Conhecimento → ensinar + discovery → candidatos → aprovação do lojista
  → wizard 5 · Testar       → materialização proposta → replay → gates
  → Publicar                → runtime aplica atomicamente → versão + sha256 + autor
  → wizard 6 · Ativar       → gates verdes → ensaio seco → produção
  → emails reais → drafts/escalamentos → correções do lojista
  → candidatos → replay → publicação → melhoria confirmada → estatísticas
```

### Self-service-first, com human fallback

> **SELF-SERVICE HAPPY PATH** — do link de convite até modo funcional, sem que o
> operador toque em código, servidor, `.env`, base de dados, PowerShell ou
> commits por loja.
>
> **HUMAN FALLBACK** — suporte humano quando há erro, exceção ou caso não
> suportado. Nunca é o caminho normal, e nunca é pré-requisito de um passo do
> wizard.

O teste de conformidade é operacional, não retórico: **se um passo do wizard
precisa de nós para avançar, não é happy path.** Um passo que falha e mostra um
erro acionável continua a ser happy path; um passo que fica à espera de nós não é.

Isto substitui a «beta assistida» aprovada em 2026-09-16. A secção 7 diz
exatamente o que é happy path, o que é fallback, e o que ainda não é
operacionalmente autónomo.

---

## 2. Diagrama

```mermaid
flowchart TB
    subgraph publico["Público / anónimo"]
        SITE["Site público<br/>Pages + Functions<br/>IMPLEMENTED"]
        D1I[("INTAKE D1<br/>leads, onboardings<br/>IMPLEMENTED")]
        SITE --> D1I
    end

    subgraph cp["Control plane · PLANNED"]
        ACC["Cloudflare Access<br/>Everyone + OTP<br/>verificação de identidade"]
        UI["Dashboard + wizard<br/>React + TS + Vite<br/>app.dominio"]
        API["API Worker"]
        AG["Plano de agente<br/>agente.dominio<br/>sem Access, só bearer"]
        BRK["Corretor de credenciais<br/>envelope encryption<br/>KEK em Workers Secrets"]
        D1A[("APP D1<br/>stores, memberships, claims, hosts,<br/>provisioning_jobs, commands, store_credentials,<br/>knowledge_versions, usage_ledger, audit")]
        ACC --> UI --> API --> D1A
        AG --> D1A
        BRK --> D1A
    end

    subgraph host["Host · runtime IMPLEMENTED, agentes PLANNED"]
        PROV["provisionador.py<br/>um por host"]
        SYNC["sincronizar.py<br/>um por loja"]
        RT["passagem.py + nucleo/*<br/>correio/ comercio/ ia/"]
        ADB[("assistente.db<br/>consumo · lease local")]
        DDB[("descoberta.db")]
        KB["lojas/loja/<br/>ATUAL + versoes/N/<br/>fora do Git"]
        FICHA[("estado/loja/ficha.json")]
        ENV["(env/loja.env — configuração operacional<br/>+ agent token; sem segredos de cliente)"]
        RT --- ADB
        RT --- DDB
        RT --- KB
        RT --- FICHA
        RT --- ENV
        SYNC --- RT
        PROV --- KB
        PROV --- FICHA
        PROV --- ENV
    end

    MAIL["Microsoft Graph<br/>delegado, sem Mail.Send"]
    SHOP["Shopify<br/>app pública, leitura"]
    AI["Fornecedor de IA<br/>chave da plataforma"]

    RT --> MAIL
    RT --> SHOP
    RT --> AI

    SYNC -->|"HTTPS outbound:<br/>POST estado/projeções/utilização<br/>GET comandos · credenciais · lease<br/>POST resultado"| AG
    PROV -->|"HTTPS outbound:<br/>POST claim de job<br/>POST passo e resultado"| AG
    D1I -.->|"convite + claim one-time,<br/>ligado ao email convidado"| API
```

O control plane **nunca** liga ao host. Não há porta nova aberta no runtime. Os
dois agentes são *pull*, e a direção da comunicação continua a ser só outbound.

---

## 3. Decisões congeladas

### 3.1 Runtime — fica como está

O runtime Python mantém-se. Preservados sem alteração: `passagem.py`, `nucleo/*`,
`nucleo/protocolos.py`, `correio/*`, `comercio/*`, `ia/*`, SQLite por loja,
timers/oneshot, guardrails existentes, ausência de `Mail.Send`, Shopify apenas em
leitura, isolamento por loja via `ENV_FILE`.

Não se reescreve em Laravel nem em Node. Não se transforma o núcleo num framework
web. Não se migra estado operacional para uma base central antes da beta.

**Uma exceção delimitada, e é um pré-requisito externo, não uma melhoria.** O
adaptador `comercio/shopify.py` migra do REST Admin API para o **GraphQL Admin
API**: a regra oficial da Shopify é que, desde 1 de abril de 2025, todas as apps
públicas novas têm de ser construídas exclusivamente com o GraphQL Admin API.
Como a beta passa a depender de uma app de public distribution (7.6), isto deixa
de ser dívida diferida e passa a requisito R1, em M3.

São três chamadas de rede. **O Protocol `Comercio` e os seus seis métodos não
mudam**, e a leitura-apenas mantém-se — é troca de transporte dentro do
adaptador, não alteração de contrato.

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

**Dois agentes, com âmbitos diferentes e tokens diferentes.**

| Agente | Âmbito | Autentica com | Existe para |
|---|---|---|---|
| `sincronizar.py` | **por loja** | `AGENT_TOKEN` (um por loja) | Estado, comandos, credenciais e lease de uma loja que já existe |
| `provisionador.py` | **por host** | `HOST_TOKEN` (um por host) | Criar lojas que ainda não existem no disco (7.2) |

A separação não é estética: quando um provisioning job aparece, a loja ainda não
tem pasta, `ENV_FILE`, token, base nem timers — não há nada que possa correr «por
loja».

`sincronizar.py` corre periodicamente no host, por systemd timer, ao lado dos
timers que já existem, e faz apenas HTTPS **outbound**:

1. `POST` estado, métricas, projections e utilização de IA;
2. `GET` comandos pendentes, credenciais de curta duração (3.13) e lease de
   crédito (3.19);
3. `POST` resultado de cada comando.

`provisionador.py` corre por timer ao nível do host e faz igualmente só HTTPS
outbound: pede um job pelo endpoint de `claim`, executa os passos idempotentes e
reporta progresso e resultado. **O host nunca escolhe a loja** — a atribuição é
atómica e server-side.

Ambos falam com o **plano de agente**, `agente.<dominio>`, separado do dashboard
(3.7).

O payload de estado reutiliza o contrato que já existe: `situacao.py --json`,
versionado como `situacao/1`. Não se inventa um segundo formato de estado.

**Token de agente.** Um por loja. Valor em claro apenas no runtime (em
`env/<loja>.env`); no control plane guarda-se só o hash. A loja é **derivada do
token**. Um `loja_id` vindo do corpo do pedido nunca é usado para autorização —
serve, quando muito, para validar contra a loja derivada e rejeitar em caso de
divergência.

**`HOST_TOKEN`.** Um por host, independente dos tokens de loja, valor em claro só
no host e **hash** na APP D1, na tabela `hosts` (id, nome, pool, token_hash,
criado_em, visto_em, versao). É rotável. O `HOST_TOKEN` não dá acesso aos dados de
nenhuma loja: dá acesso a receber trabalho de provisionamento. Um host nunca nomeia
uma loja; uma loja nunca nomeia um host.

**Vocabulário de comandos** (fechado; os nomes finais podem ajustar-se na
implementação, o padrão não):

`descobrir` · `materializar_proposta` · `replay` · `publicar(versao)` ·
`verificar` · `pausar` · `retomar` · `aplicar_configuracao` ·
`decidir_candidato` · `pedir_ativacao` · `provisionar` · `desprovisionar`

`provisionar` e `desprovisionar` são executados pelo **provisionador**, não pelo
sincronizador, e são os únicos que existem antes de a loja existir.
`publicar` carrega a versão a publicar (3.12).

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

**A política é `Include: Everyone` com One-time PIN.** Com self-service, o Access
deixa de ser uma lista manual de emails autorizados e passa a ser apenas o
**verificador de posse de um endereço de email**. É isso que torna possível um
lojista convidado entrar sozinho, sem que alguém o acrescente a uma lista.

> **`Risk:` isto retira ao Access qualquer papel de autorização.** É intencional,
> e a consequência é concreta: **os testes de isolamento por membership passam a
> ser obrigatórios antes da primeira loja real**, não depois. Quem entra pelo
> Access prova que tem um email; quem vê uma loja prova-o pela membership.

**O plano de agente fica fora do Access.** `agente.<dominio>` é um hostname
separado de `app.<dominio>`, sem aplicação Access, sem superfície de browser, e
autenticado apenas por bearer token (`AGENT_TOKEN` ou `HOST_TOKEN`). Um agente não
tem browser e não faz OTP; pôr o Access à frente dele partiria os dois agentes.

**Facto de plataforma, registado por ser um teto real:** o plano gratuito do
Cloudflare Zero Trust cobre **50 utilizadores**; acima disso novos utilizadores
são bloqueados. A beta convidada não o atinge, mas é um limite comercial que passa
a estar nomeado (7.5, G4).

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

Não se migram os leads e onboardings existentes.

**A ponte entre as duas deixa de ser a importação manual.** `criar_loja.py
--importar` sai do caminho normal e passa a ser ferramenta de operação e
recuperação. A ponte passa a ser o **claim** (7.1): o convite carrega o
`onboarding_id`, o lojista consome-o uma única vez, e o passo 1 do wizard chega
pré-preenchido com as respostas do onboarding, mapeadas por `admissao/campos.py`.
As duas bases continuam separadas e a INTAKE continua a não ser migrada.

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

**O que muda com o self-service: a desired configuration passa a alimentar também
o provisionamento.** A revisão 1, produzida pelo passo 1 do wizard, é o que dá
origem ao provisioning job que cria a loja no host (7.2). O mecanismo é o mesmo —
o control plane exprime intenção, o runtime aplica pelo pipeline autorizado e
reporta a realidade. Não há um segundo caminho de configuração para lojas novas.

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

### 3.12 Conhecimento ativo — publicação por versão imutável

> **HUMAN APPROVAL ≠ MANUAL OPERATOR EXECUTION.**
> A decisão de publicar continua a ser humana. O humano passa a ser **o lojista**.
> A execução passa a ser determinística, sem developer.

**Git deixa de ser a source of truth da KB.** Hoje `lojas/` é versionado e chega
ao host por `deploy/enviar.sh`, que envia conteúdo de `git archive`: publicar
conhecimento de uma loja é literalmente um commit e um deploy do produto. Isso é
incompatível com self-service, e é mau isolamento — a KB do cliente A viaja no
mesmo artefacto que o código do produto.

`lojas/<loja>/` **sai do Git**. Git mantém o molde (`lojas/exemplo`) e a fixture
(`lojas/prova`). Os artefactos de cada loja passam a ser estado da máquina,
escritos pelo runtime sob comando.

Isto **não** enfraquece nenhuma das guardas que tornam o gerador seguro, e é por
isso que a decisão é viável: `admissao/gerar.py` continua o único escritor;
`confirmar_chavetas`, `confirmar_prazo`, `confirmar_fim`, `confirmar_lf`,
`confirmar_fora_do_exemplo`, `confirmar_knowledge_plana` e `provar_prompt`
continuam a correr antes de qualquer escrita; e o sha256 de posse em
`ficha.gerados` continua a impedir que uma edição manual seja apagada
(`estado == "editado"` → recusa).

**Não existe crawler → produção.** O fluxo único e congelado é:

```
fonte → candidato → revisão/aprovação humana do lojista
      → materialização PROPOSTA (working copy, não ativa)
      → replay e gates sobre a proposta
      → se passar: o lojista carrega em Publicar
      → comando publicar(versao) → versão completa imutável → switch atómico
      → conhecimento ativo
```

Dois conceitos distintos, e o documento nunca os confunde:

| | O que é | Onde vive | Efeito |
|---|---|---|---|
| **Proposed materialization** | render temporário do candidato aprovado, usado como entrada do replay | working copy / representação não ativa, fora da versão publicada | **nenhum**. Nunca está ativa, nunca afeta drafts reais |
| **Publication / active materialization** | versão completa escrita em `lojas/<loja>/versoes/<N>/` + switch do ponteiro `ATUAL` | host, KB ativa | passa a conhecimento ativo |

**Nenhum replay precisa de alterar primeiro a KB ativa.** O replay corre sempre
contra a materialização proposta; só depois de os gates passarem é que existe
publicação. Aprovar um candidato **não** publica: aprovar produz a proposta,
publicar é um segundo ato humano, do lojista, depois do replay.

#### Atomicidade — ficheiro a ficheiro não é atomicidade

`os.replace` ficheiro a ficheiro **não é atomicidade do conjunto**. Uma
interrupção a meio deixa a `knowledge/` da versão nova ao lado de um `loja.toml`
da versão antiga, e um lock só reduz a janela — não a fecha, e não sobrevive a um
crash. Está explicitamente **rejeitado**.

O mecanismo congelado é **versão completa imutável + um único switch de ponteiro**.

```
lojas/
  exemplo/                       ← molde, em Git, intocável
  <loja>/                        ← fora do Git
    ATUAL                        ← ponteiro: uma linha, o número da versão ativa
    versoes/
      0007/                      ← imutável depois de publicada
      0008/
        loja.toml
        knowledge/*.md
        prompt/voz.md
        prompt/exemplos.md
        casos.json
        blocklist.txt
        fixtures/
        MANIFESTO.json           ← versao, sha256 por ficheiro, publicado_por,
                                   publicado_em, candidatos[], versao_anterior
```

Sequência de `publicar`:

```
1. staging   → render completo de TODA a versão para versoes/<N+1>/, sem tocar no ponteiro
2. guardas   → confirmar_chavetas, confirmar_prazo, confirmar_fim, confirmar_lf,
               confirmar_fora_do_exemplo, confirmar_knowledge_plana, provar_prompt
               — sobre a versão completa em staging
3. manifesto → MANIFESTO.json escrito por último, com o sha256 de cada ficheiro
4. switch    → escreve o número em ATUAL.tmp e faz os.replace(ATUAL.tmp, ATUAL)
               UM único rename. É este o momento da publicação.
5. reporta   → effective_knowledge_version + sha256 ao control plane
```

| Propriedade | Como fica garantida |
|---|---|
| Conteúdo de uma versão é imutável | Depois do switch, `versoes/<N>/` nunca é reescrita. Republicar cria `<N+1>` |
| Um único switch atómico | `os.replace` sobre um ficheiro no mesmo volume é um `rename`, não uma escrita |
| O runtime nunca observa versão parcial | Resolve `ATUAL` **uma vez** no arranque do processo e trabalha dentro dessa versão até sair. Como as versões são imutáveis, uma passagem iniciada antes do switch continua coerente até ao fim |
| Crash antes do switch | `ATUAL` intocado → versão antiga ativa. O staging incompleto é lixo identificável (sem `MANIFESTO.json`) e é limpo na tentativa seguinte |
| Crash depois do switch | A versão nova estava completa **antes** do switch → ativa e coerente |
| Rollback | `publicar(a_partir_de=M)` rematerializa o conteúdo de M como versão **N+1**, com manifesto novo, autor e carimbo. Publicação nova e auditada; nunca se recua o ponteiro |
| Retenção | Guardar as últimas K versões (K=10) e nunca apagar uma versão mais nova do que a passagem mais longa em curso |
| Conflito | `desired_revision` menor → `STALE`, recusa; igual → `ALREADY_APPLIED`, no-op bem sucedido (3.10) |
| Edição concorrente | O estado `editado` do gerador recusa escrever por cima do que não reconhece |

**Não há lock.** Deixou de ser preciso: a publicação nunca mexe na versão ativa.
Ausência de `ATUAL` significa «a loja ainda não publicou» — comportamento
explícito, não um caminho inexistente.

#### Quem manda no conhecimento ativo

| | |
|---|---|
| SoT do conhecimento **ativo** | A versão resolvida pelo ponteiro `ATUAL`, no host |
| Arquivo imutável do histórico e fonte do rollback | APP D1 `knowledge_versions` (append-only: `store_id`, `versao`, sha256 por ficheiro, `publicado_por`, `publicado_em`, `candidatos[]`, snapshot) |
| Molde | `lojas/exemplo`, em Git, protegido por `confirmar_fora_do_exemplo`. O conhecimento da loja nunca lá entra |
| Backup / recovery | Cada publicação sobe o snapshot para a APP D1. Um host perdido reconstrói-se a partir da última versão, por um provisioning job |

Um arquivo append-only não fica velho: é história, não estado.

**`Risk:`** os snapshots de KB na APP D1 são texto de políticas da loja — não são
segredos nem PII de clientes finais. Ainda assim ficam sujeitos a membership e
entram no `audit_log`.

Continua proibido: `crawler → KB ativa` · `IA → auto publish` ·
`texto livre → prompt` (3.17).

### 3.13 Credenciais — corretor no control plane

Substitui a regra anterior «a APP D1 nunca recebe o valor de uma credencial».
Essa regra é incompatível com um callback OAuth que aterra num Worker: o token
chega ao control plane por definição. Não há forma de o contornar; há forma de o
tornar seguro.

> **O control plane é a autoridade de credenciais. O host recebe material de
> curta duração e não escreve credenciais de cliente em disco.**

Porquê esta e não «entregar o refresh token ao host»:

1. o canal de entrega (agent token + endpoint) tem de existir de qualquer forma;
2. um host comprometido rende, no máximo, um access token de uma hora de **uma**
   loja, em vez de acesso durável à caixa e à loja;
3. refresh tokens rodam a cada uso — com uma única cópia não há split-brain sobre
   qual é o token atual, que é a falha clássica deste desenho;
4. revogar passa a ser instantâneo e central;
5. provisionar um host novo não copia segredo nenhum.

Encaixa no modelo de processo que já existe: `passagem.py` é `oneshot`, arranca,
faz uma passagem e morre. Segurar credenciais só em memória é o comportamento
natural, não uma imposição.

#### Cifra — envelope encryption

```
DEK         = AES-256-GCM, uma por loja, gerada com crypto.getRandomValues
ciphertext  = AES-GCM(DEK, credencial, iv,  aad = store_id)
wrapped_dek = AES-GCM(KEK_v, DEK,      iv2, aad = store_id)
KEK         = Workers Secret / Secrets Store, versionada (kek_version na linha)
```

O `aad = store_id` é um controlo concreto: uma linha copiada da loja A para a
loja B **não desencripta**. Rotação de KEK é re-wrap dos DEKs, sem tocar nas
credenciais dos lojistas.

A D1 cifra tudo em repouso com chaves geridas pela Cloudflare — isso protege o
disco, não a linha: quem tiver acesso de API à base lê o conteúdo. A cifra ao
nível da aplicação não é redundante: é a única que separa «acesso à base» de
«acesso às credenciais dos clientes».

#### Entrega ao runtime

```
GET https://agente.<dominio>/v1/credenciais      Authorization: Bearer <AGENT_TOKEN>
  → loja derivada do token, nunca do corpo
  → { "microsoft": { "access_token": "...", "expires_at": "..." },
      "shopify":   { "access_token": "...", "expires_at": "..." } }
  → Cache-Control: no-store
```

- o Worker faz o refresh Microsoft com o client secret **da plataforma**, que
  nunca sai dos Workers Secrets;
- Shopify com tokens offline expiráveis segue o mesmo padrão; com token não
  expirável entrega-se o token — **só para memória**, nunca para `ENV_FILE`,
  nunca para log;
- indisponibilidade do control plane → a passagem é saltada e reporta
  `credencial_indisponivel`. Com cadência de dois minutos custa duas ou três
  passagens. É a contrapartida aceite deste desenho;
- cada entrega entra no `audit_log`: loja, id do agent token, quando, que
  credenciais. **Nunca valores.**

#### Invariantes

| Invariante | Como fica satisfeito |
|---|---|
| O browser nunca recebe um token depois do callback | O callback troca o `code` server-side; a resposta ao browser é um redirect para o wizard |
| Tokens fora de URLs finais | `response_mode=query` só no callback; redirect imediato sem parâmetros |
| Fora de logs | Lista fechada de segredos, como `admissao/ativacao.py:SEGREDOS` já faz; teste que falha se um valor aparecer numa mensagem de erro |
| Fora do `audit_log` | O audit grava ação e alvo, nunca payload de credencial |
| Fora de `commands.payload` | Comandos referem `credential_id`, nunca valor |
| Fora do Copilot | O construtor de contexto não tem acesso à tabela de credenciais, e há teste (11) |
| Isolamento A/B | `aad = store_id` + loja derivada do token + testes de isolamento obrigatórios |
| Rotação / reconnect | Um único escritor; reconnect substitui o ciphertext e incrementa `credential_revision` |
| Recuperação do runtime | Nada a recuperar: o host não guarda credenciais |
| Loja nova | O provisionamento não transporta segredos de cliente |
| Revogação | Apagar o ciphertext; a próxima entrega falha |
| Backup / recovery | Recuperam-se os ciphertexts (backup da D1) e as KEKs (Workers Secrets). **Perder a KEK obriga a religar as integrações** — consequência aceite e documentada |

#### O que muda no `ENV_FILE`

`ENV_FILE` continua a existir e continua a isolar lojas. Muda o conteúdo: passa a
ter configuração operacional (`LOJA_DIR`, `MAILBOX`, `SHOPIFY_STORE`,
`FORNECEDOR`, `PLATAFORMA`, `MODELO`, `OUTRA_CAIXA_VERIFICACAO`, `REGIME`,
`DRY_RUN`) e o agent token, e deixa de ter `GRAPH_CLIENT_SECRET`,
`SHOPIFY_CLIENT_SECRET` e `ANTHROPIC_API_KEY`.

A chave de IA passa a ser **da plataforma**, num ficheiro de ambiente do host
injetado pelas units (`EnvironmentFile=`), aproveitando a precedência já
documentada — process env ganha ao env file. O lojista não fornece nem gere chave
nenhuma; BYOK fica fora do happy path.

O estado da integração continua a vir do runtime, inalterado face à decisão
anterior: `configurado` · `em falta` · `válido` · `erro` · `última verificação`,
produzidos pelo `verificar.py`.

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

**As métricas deixam de ser só leitura.** A utilização de IA medida em `consumo`
passa a alimentar uma decisão operacional: o ledger de crédito, a lease e o
enforcement de 3.19. O que era um relatório passa a ser o input de um limite. A
regra de agregados mantém-se — o que sobe é utilização agregada e liquidação, não
eventos em bruto.

### 3.16 Auditoria

A APP D1 tem um registo **append-only** das ações importantes do dashboard:
alteração de configuração desejada, decisão sobre candidato, comandos emitidos,
mudança de regime, pedidos de ativação, publicações de conhecimento, ligação e
desconexão de integrações, entregas de credenciais, provisionamento e
desprovisionamento, e lançamentos de crédito.

Cada linha: loja, ator, ação, alvo, quando, e before/after quando fizer sentido.
Nunca o valor de uma credencial.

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

### 3.18 Isolamento de caixa — alcance de permissões vs endereçamento da aplicação

Dois conceitos que não são o mesmo e nunca devem ser apresentados como se fossem.
Este texto é normativo: governa o que o produto pode afirmar ao lojista.

#### A. Permission-level reach — o que o token pode tecnicamente alcançar

Determinado pela Microsoft, não por nós:

| Scopes concedidos | Alcance real do token |
|---|---|
| `Mail.ReadWrite` | **Só a caixa do próprio utilizador que consentiu** |
| `Mail.ReadWrite.Shared` | Caixas partilhadas e pastas delegadas que aquela identidade consegue abrir — **todas**, não só a que configurámos |

**Uma sonda negativa contra UMA segunda caixa não prova nada sobre as restantes.**
Se a identidade que consentiu tiver acesso total a cinco caixas partilhadas, o
token alcança as cinco. É um facto do modelo de permissões delegadas e não é
contornável do lado do produto.

#### B. Application-level pinning — o que o MRA endereça

Determinado por nós, e testável:

- o adaptador tem um único `base = {GRAPH}/users/{cfg.mailbox}` e todas as
  operações do caminho quente penduram-se nele;
- **invariante testado:** nenhuma chamada sai do prefixo `/users/{MAILBOX}`, com
  uma única exceção explícita e nomeada — `consegue_ler_caixa`, que existe
  precisamente para sondar fora;
- **asserção de arranque:** a claim `scp` do access token tem de conter
  exatamente o conjunto esperado, e nada que comece por `Mail.Send`. Scope a mais
  → `sys.exit`, tratado como falha de segurança.

#### A regra de honestidade

> **Application-level pinning não é tenant-level permission isolation.** O produto
> não pode afirmar «a aplicação não consegue ler mais nenhuma caixa» quando o que
> é verdade é «a aplicação nunca pede mais nenhuma caixa».

O ecrã de consentimento e o dashboard dizem as duas coisas: *o assistente só lê a
caixa X*, e *a autorização que deste alcança as caixas a que esta conta tem acesso*.

#### A escolha de scope é a alavanca de isolamento

| Preferência | Configuração | Efeito |
|---|---|---|
| **Preferido** | Conta dedicada cujo mailbox **é** a caixa de apoio, ligada com `Mail.ReadWrite` e **sem** `.Shared` | Permission-level reach = exatamente uma caixa, pelo modelo da própria Microsoft. A ≈ B, sem PowerShell e sem admin de Exchange |
| **Aceitável** | Caixa partilhada, ligada com `Mail.ReadWrite.Shared` | A > B, e o produto diz isso. O wizard recomenda — sem impor — ligar com uma conta cujo acesso esteja limitado à caixa de apoio |

O wizard pergunta isto no passo «Email» **antes** do consentimento, porque a
resposta decide os scopes e decide o alcance. Nunca se pedem os dois «por
segurança»: escala-se para `.Shared` apenas quando um `403` na sonda o obriga.

#### Fallback empresarial — isolamento imposto pela Microsoft

Para um cliente que exija enforcement do lado da Microsoft: permissões de
**aplicação** (`Mail.ReadWrite`) + **RBAC for Applications in Exchange Online**,
com `New-ServicePrincipal` e `New-ManagementRoleAssignment` restritos por
Management Scope ou Administrative Unit à caixa de apoio, e **sem** o grant
equivalente no Entra — que a união dos dois anularia o scoping.

É PowerShell, é feito pelo administrador do cliente, e é **assistido por nós**.
Disponível a pedido, nunca o default, e nunca no happy path.

#### `OUTRA_CAIXA_VERIFICACAO` — significado corrigido

**`Risk:`** no modelo delegado a sonda atual regride. Num SME a conta que liga é
frequentemente a do dono, que **tem** acesso a `financeiro@`; a sonda devolveria
`lido` e a passagem mataria o processo com um alerta de segurança falso.

A sonda deixa de ser apresentada como prova de isolamento e passa a ser
**detetor de regressão do pinning**, com dois checks distintos:

| Check | Quando corre | Falha |
|---|---|---|
| `correio.scopes` | sempre, em todas as passagens | **hard stop**. É a garantia que vale em qualquer configuração |
| `correio.restricao` | só quando a caixa-sonda foi **provada inacessível** no momento de ligar | **hard stop**, como hoje |

Quando a caixa-sonda é acessível à identidade ligada, o check reporta
explicitamente *«não aplicável — a conta ligada tem acesso a esta caixa»*. Um
check verde que não significa nada é pior do que check nenhum.

A validação no momento de ligar mantém-se: o control plane corre a sonda uma vez
contra a caixa candidata e, se devolver `lido`, o wizard pede outra. Se o lojista
não tiver nenhuma caixa inacessível para oferecer, `correio.restricao` fica
permanentemente «não aplicável» — e isso fica registado na store, visível, não
escondido.

**A ausência de `Mail.Send` mantém-se, e fortalece-se:** passa a ser verificável
em runtime pela claim `scp`, em vez de assumida.

### 3.19 Economia da IA — utilização, crédito e enforcement

#### Modelo comercial da beta

| | Beta privada |
|---|---|
| Dimensão | menos de 3 lojas, cerca de 1–2 semanas, por convite |
| Entrada e setup | Gratuitos |
| Mensalidade | Nenhuma |
| Único custo do tester | A utilização de IA necessária para a automação funcionar |
| Chaves de IA | Da MRA. O lojista não fornece nem gere chave nenhuma |
| BYOK | Fora do happy path |

**Vocabulário ao lojista.** Nunca «tokens». Usar: **Utilização de IA · Crédito ·
Utilizado · Restante**. Tokens, fornecedor e modelo existem como detalhe técnico,
fora da vista principal.

Direção pós-beta, que é direção e não preço: taxa inicial de ativação +
mensalidade com alguma utilização incluída + utilização extra acima do incluído.
**Nenhum preço nem quantidade se congela aqui.**

**O billing pós-beta não se congela.** Fica registada apenas como direção
possível: subscrição para o plano mensal e one-time purchase para top-ups
adicionais. Não se implementa nem se desenha agora.

#### Sources of truth da utilização

| Objeto | Source of truth | Notas |
|---|---|---|
| Custo real do fornecedor | Fatura do fornecedor, fora do produto | Mensal e agregada; não é atribuível a uma loja pela fatura |
| Utilização medida, por chamada | **`estado/<loja>/assistente.db`, tabela `consumo`** | Já existe, por loja, com `regime` e `origem` |
| Tabela de preços | **`nucleo/custo.py PRECOS`**, por par (fornecedor, modelo) | Código, com commit humano |
| Custo estimado por chamada | Derivado — `custo.custo_estimado()` | Já gravado em `consumo.custo_estimado` |
| Crédito comercial (atribuído / usado / reservado / disponível) | **APP D1 `usage_ledger`**, append-only | Novo |
| Lease operacional em vigor | APP D1 emite; o runtime tem a **cópia operacional** | A cópia nunca é autoridade |
| Chave de IA da plataforma | Ficheiro de ambiente do host (3.13) | Nunca na APP D1, nunca no browser |
| Estado visível (normal / alta / quase / esgotado) | Derivado do ledger + último reporte | Não se grava como flag |

> **CUSTO REAL DO FORNECEDOR ≠ CRÉDITO/UTILIZAÇÃO COMERCIAL DA LOJA.**
> Na beta a tarifa é 1:1, e isso é uma *tarifa*, não uma identidade. Cada evento
> de liquidação grava `custo_fornecedor`, `custo_comercial` e `tarifa_id`
> (beta: `"beta-1-para-1"`). Margem, utilização incluída ou preço próprio no
> futuro mudam o cálculo, nunca a história.

Unidade do ledger: a mesma de `custo.py`, com a moeda apresentada explicitamente.
Converter no ledger criaria uma segunda verdade cambial sem necessidade.

#### Metering — reutiliza o que existe

O projeto já mede tudo o que é preciso. **Não se constrói medição nova.** A
tabela `consumo` já tem loja (é por loja), fornecedor e modelo, os quatro
contadores disjuntos de tokens (`entrada`, `saida`, `cache_escrita`,
`cache_leitura`), custo estimado, timestamp, origem, ferramenta, regime, chamadas
e latência.

Duas adições mínimas, e mais nada:

1. coluna `reserva_id` em `consumo`, para ligar cada chamada à reserva que a
   cobriu — migração aditiva, o padrão que `nucleo/registo.py` já usa;
2. `registar_consumo()` passa a ser chamado **sempre** que há gasto. Já é quase
   verdade: o caminho `RespostaIlegivel` já grava o que foi pago, que é
   precisamente o caso difícil.

**Autoridade única por coisa:** a medição é do runtime; o preço é do código; o
crédito é da APP D1. Nenhum dos três recalcula o do outro.

#### Atribuição de consumo por loja — billable por defeito

Qualquer operação associada a uma loja que invoque um modelo de IA tem o
respetivo consumo atribuído a essa loja e contabilizado no seu `usage_ledger`,
salvo quando a operação estiver explicitamente marcada como **non-billable**.
Não há chamadas de IA «de graça» por omissão: billable é o defeito, a exceção é
explícita.

Cobre, sem lista ser fechada:

- geração de respostas a emails;
- classificação/análise com IA;
- criação ou edição de conhecimento a partir de texto livre do lojista;
- interpretação de feedback/correções humanas;
- geração de Knowledge Candidates;
- replay/simulação que invoque modelos;
- outras operações de Knowledge Operations / Knowledge Copilot que façam
  chamadas a modelos.

Três casos, três tratamentos distintos:

| Caso | Efeito |
|---|---|
| Operação sem chamada a IA | Não consome crédito. A triagem determinística já é gratuita e assim continua |
| Operação com chamada a IA **billable** | `RESERVE → chamada ao modelo → SETTLE` pelo consumo real, atribuído à loja |
| Operação interna, de suporte ou diagnóstico, explicitamente **non-billable** | Mede-se o custo real na mesma (a tabela `consumo` não distingue), mas não se desconta do crédito da loja — a liquidação fica do lado da MRA |

Em caso de falha ou cancelamento: `RESERVE → RELEASE`, pelo ledger já definido
— sem semântica nova.

O que o lojista vê não muda (vocabulário acima): **Utilização de IA · Crédito ·
Utilizado · Restante**. Não é preciso expor tokens por chamada; o detalhe
técnico (tokens, fornecedor, modelo, custo por chamada) fica registado com
precisão em `consumo`, fora da vista principal.

#### `usage_ledger` — append-only

Nada de `saldo = 10`.

| Evento | Significado | Quem escreve |
|---|---|---|
| `CREDIT` | Crédito atribuído à loja | Control plane, ao confirmar autoritativamente uma compra Shopify `ACTIVE` (ver abaixo). O lançamento por operador fica como fallback auditado |
| `RESERVE` | Lease emitida ao runtime: montante e validade | Control plane, ao emitir |
| `SETTLE` | Utilização real reportada e liquidada contra uma lease | Control plane, ao receber o reporte |
| `RELEASE` | Devolução do que a lease reservou e não foi gasto | Control plane |
| `ADJUSTMENT` | Correção humana, com motivo obrigatório | Control plane, auditado |

Linha: `store_id`, `seq` (monotónica por loja), `tipo`, `montante`, `lease_seq`,
`custo_fornecedor`, `custo_comercial`, `tarifa_id`, `motivo`, `ator`, `em`.

Reconstrução por soma sobre os eventos — nunca por um campo guardado:

```
atribuido  = Σ CREDIT + Σ ADJUSTMENT(+)
utilizado  = Σ SETTLE(custo_comercial)
reservado  = Σ RESERVE − Σ SETTLE(montante) − Σ RELEASE
disponivel = atribuido − utilizado − reservado
```

#### Origem do `CREDIT` — compra one-time na Shopify

Mecanismo **preferido e congelado** para a beta:

```
Dashboard MRA · "Adicionar utilização"
  → appPurchaseOneTimeCreate (Admin GraphQL)
  → confirmationUrl da Shopify → o lojista aprova na Shopify
  → returnUrl da MRA inicia a reconciliação
  → a MRA confirma autoritativamente, contra a Shopify, que o purchase
    status == ACTIVE
  → CREDIT idempotente no usage_ledger, deduplicado pelo gid da compra
  → o runtime pode consumir o crédito
```

> **O redirect/`returnUrl` nunca é prova suficiente de pagamento.** É apenas um
> gatilho de reconciliação. A prova é o estado da compra confirmado pela MRA
> junto da Shopify.

A confirmação pode também chegar por webhook `APP_PURCHASES_ONE_TIME_UPDATE`.
As duas vias são válidas e **convergem na mesma operação idempotente**,
deduplicada pelo `gid` da compra: qualquer que seja a que chegue primeiro, o
resultado é um e um só `CREDIT`.

| Estado da compra | Efeito no ledger |
|---|---|
| `ACTIVE` | `CREDIT` idempotente, chave de deduplicação = `gid` da compra |
| `DECLINED` | **Nenhum `CREDIT`** |
| `EXPIRED` | **Nenhum `CREDIT`** |

Reembolso ou correção na beta é um `ADJUSTMENT` auditado, com motivo obrigatório,
pelo ledger já definido acima. **Não se inventa um domínio financeiro novo.**

#### Separação de responsabilidades

| Quem | Faz |
|---|---|
| **Shopify Billing** | Processa a cobrança ao lojista |
| **MRA** | Produto, `usage_ledger`, orçamento e enforcement |
| **Anthropic / OpenAI / outro** | Provider de IA, contratado e gerido pela MRA |

> **A Shopify nunca fornece nem financia a IA.** Cobra ao lojista; a chave, o
> custo do fornecedor e o enforcement são da MRA.

O lançamento de `CREDIT` por operador continua a existir como fallback auditado —
para um tester sem Shopify, ou para destravar uma reconciliação presa. Não é o
caminho normal, e não está no caminho de nenhum passo do wizard.

#### Lease e reserva local — o protocolo de enforcement

`ver saldo → chamar → descontar` está errado, porque duas chamadas simultâneas
gastam o mesmo saldo. E chamar o control plane antes de **cada** chamada de IA
tornaria o runtime lento e frágil, num produto cujo modelo inteiro é outbound e
oneshot.

**Dois níveis: lease do control plane, reserva local atómica.**

```
CONTROL PLANE (autoridade do crédito)
   emite LEASE(lease_seq, montante, expira_em)   ← RESERVE no ledger
        ↓ entregue no mesmo canal autenticado do agente (3.13)
RUNTIME (autoridade da execução)
   lease local em assistente.db; cada chamada reserva contra ela, atomicamente
        ↓ sincronizar.py reporta utilização real
CONTROL PLANE
   SETTLE(real) + RELEASE(resto) + emite lease nova se houver crédito
```

Por chamada, dentro do runtime:

```
BEGIN IMMEDIATE                       ← o lock de escrita do SQLite é o ponto de série
  teto = custo_maximo(fornecedor, modelo, entrada_estimada, MAX_TOKENS)
  se lease.disponivel < teto:  ROLLBACK → "sem-orcamento"
  lease.disponivel -= teto
  grava reserva (reserva_id, teto, em)
COMMIT
  → chamada ao fornecedor
BEGIN IMMEDIATE
  real = custo.custo_estimado(fornecedor, modelo, uso)
  lease.disponivel += (teto − real)                  ← devolve o excesso
  registar_consumo(..., reserva_id=reserva_id)
  fecha a reserva
COMMIT
```

`custo_maximo()` é um **teto verdadeiro**, não uma estimativa otimista: usa o
multiplicador de cache mais caro da tabela de preços sobre a entrada estimada,
mais `MAX_TOKENS` de saída ao preço de saída. Reserva a mais e devolve o excesso
— o erro cai sempre para o lado seguro. A entrada estima-se localmente, sem ida à
rede.

| Requisito | Como fica satisfeito |
|---|---|
| Limite superior duro | O teto duro é a lease. Sem lease, não há chamada paga |
| Concorrência segura | Um único ponto de série — `BEGIN IMMEDIATE` sobre a linha da lease. Cobre `passagem.py` a competir com `aquecer.py`, `aprender.py`, `medir_deriva.py` e `eval.py`, que partilham a base da loja |
| Funciona com oneshots | A reserva vive na base, não no processo. Um oneshot que morre não leva a reserva consigo |
| Control plane indisponível | O gasto fica limitado à lease em vigor. Esgotada, o runtime para de gastar — nunca ilimitado |
| O runtime não inventa crédito | Uma lease só nasce no control plane. Sem lease entregue, `disponivel = 0` |
| Isolamento por loja | Base por loja + lease entregue no token daquela loja |
| Auditável | `consumo` (por chamada) + `usage_ledger` (comercial), ligados por `lease_seq` e `reserva_id` |
| Reconciliação | No arranque de cada passagem, reservas abertas há mais de N minutos sem linha de `consumo` correspondente são libertadas. Cobre o crash entre reservar e liquidar |

**Dimensionamento da lease** — regra, não número: cobre o consumo esperado entre
duas sincronizações bem sucedidas, com folga, e nunca mais do que o disponível.
Expira em horas, não dias. A lease é *também* o limitador de exposição a uma
falha de sincronização.

#### Comportamento a crédito esgotado — `usage_budget_exhausted`

O runtime já tem o mecanismo certo: uma falha técnica não é uma decisão, o email
fica por marcar para a passagem seguinte, e o cursor seguro recua para antes da
primeira mensagem não tratada. É exatamente a semântica que queremos com crédito
a zero.

Congelado, quando `disponivel < teto`:

| | |
|---|---|
| Resultado da mensagem | `sem-orcamento` — **estado novo, distinto de `falhado`** |
| `processados` | Não escreve. O email não é dado por tratado |
| Cursor | Não avança. O cursor seguro passa a parar em qualquer resultado não terminal, não só em `falhado` |
| Caixa do lojista | **Não se toca.** Sem rascunho, sem categoria, sem resposta inventada |
| Alerta de falha do modelo | **Não dispara.** A contagem de falhas seguidas ignora `sem-orcamento`: não é avaria da API, e o alerta atual daria um diagnóstico errado |
| Saúde | `degradada`, com estado **`usage_budget_exhausted`**. O runtime está vivo e saudável; só não pode gastar |
| Continua a funcionar | Sincronização, Microsoft, Shopify, triagem (determinística e gratuita), dashboard, métricas, e adicionar crédito |
| Aviso | Pelo canal que já existe (`ALERTA_WEBHOOK_URL`) e no dashboard, com o número de emails à espera |

**Recuperação determinística:** como o cursor não avançou, basta lançar `CREDIT`
no control plane. A lease seguinte chega na sincronização, e a passagem seguinte
retoma exatamente onde parou, drenando o atraso ao ritmo do lote. Não há passo
manual, não há reprocessamento a pedido, não há edição de base de dados.

#### Visibilidade no dashboard

| Bloco | Conteúdo |
|---|---|
| Períodos | **Hoje · Últimos 7 dias · Período da beta/mês** |
| Crédito | **Total · Utilizado · Restante** |
| Trabalho | **Emails processados · Custo médio por email** |
| Estado | `normal` · `utilização alta` · `quase esgotado` · `esgotado` |

Os estados derivam do ledger e do último reporte. **Os limiares comerciais não se
congelam agora** — são parâmetros, não arquitetura. O detalhe técnico (tokens de
entrada/saída/cache, fornecedor, modelo, custo por chamada) existe, mas fora da
vista principal.

Tudo isto sai de agregados que o runtime já sabe produzir. Sem pipeline de
analytics.

> **Gate absoluto, acima da numeração das macros:** nenhuma loja da beta faz a sua
> primeira chamada de IA real sem enforcement a funcionar. O ledger, a lease e a
> reserva local são pré-requisito da beta convidada.

---

## 4. Sources of truth

Onde há duas cópias, só uma manda. Esta tabela é o árbitro.

> **O que é `PLANNED` nesta tabela:** tudo o que ela nomeia como APP D1; as projeções
> `app/content/campos.json` e `app/content/setup/`; os dois agentes; o corretor de
> credenciais; `env/<loja>.env` como substituto do `.env` atual; e o layout
> `lojas/<loja>/ATUAL` + `versoes/<N>/`. **Hoje `lojas/` ainda está em Git e as
> credenciais ainda estão no `.env` do host** — a tabela descreve quem passa a
> mandar em quê, não o que já está a correr.
>
> Os nomes de tabelas e ficheiros são propostas; o que está congelado é **quem manda
> em quê**.

| Objeto | Source of truth | Projeção / cache | Quem escreve na SoT | Como sincroniza |
|---|---|---|---|---|
| Schema/modelo de campos | `admissao/campos.py` | `app/content/campos.json` | humano, por commit | gerada no build, com teste de paridade |
| Lead | INTAKE D1 `leads` | — | Function pública `/api/lead` | não sincroniza |
| Onboarding original | INTAKE D1 `onboardings` | — | Function pública `/api/onboarding` | não sincroniza; a ponte é o **claim** (7.1) |
| Convite / claim | APP D1 `claims` (só o hash) | — | control plane, ao convidar | consumido uma única vez pelo lojista |
| Identity | Cloudflare Access | APP D1, espelho de perfil | o IdP | por pedido, via `identity(request)` |
| Store | APP D1 `stores` | pasta da loja no host | control plane | ligadas pelo token de agente |
| Host de runtime | APP D1 `hosts` (nome, pool, `token_hash`) | — | control plane | visto pelo `HOST_TOKEN` a cada polling |
| Provisioning job | APP D1 `provisioning_jobs` | livro local de ids executados | control plane cria; o host reporta | `claim` atómico pelo provisionador (7.2) |
| Existência real da loja no disco | host (`estado/<loja>/loja.txt`, `lojas/<loja>/`) | APP D1 `store_runtime_state` | provisionador | `POST` do agente |
| Membership | APP D1 `memberships` | — | control plane | — |
| Desired configuration | APP D1, revisões | — | dashboard (lojista) | vai por comando |
| Effective configuration | `estado/<loja>/ficha.json` | APP D1 `effective_config` | pipeline de `admissao/` | `POST` do agente |
| Artefactos gerados da loja | `lojas/<loja>/versoes/<N>/` no host, fora do Git | hashes e manifesto na APP D1 | `admissao/gerar.py`, sob comando | só hashes e manifesto |
| Conhecimento ativo | **versão resolvida por `lojas/<loja>/ATUAL`, no host** (fora do Git) | índice read-only na APP D1 | comando `publicar`, por ato humano do lojista depois do gate (3.12) | `POST` do agente: versão efetiva + sha256 |
| Histórico de publicações | APP D1 `knowledge_versions`, append-only (versão, sha256, autor, candidatos, snapshot) | — | control plane, ao receber o resultado | é também a fonte do rollback |
| Molde e fixture da KB | `lojas/exemplo`, `lojas/prova` (Git) | — | humano, por commit | não sincroniza |
| Knowledge Candidates | `estado/<loja>/descoberta.db` | APP D1 `knowledge_candidates` | `descoberta/registo.py` | projeção sobe; decisões descem por comando |
| Credencial OAuth do lojista (Microsoft, Shopify) | **APP D1 `store_credentials`** — ciphertext, `iv`, `wrapped_dek`, `kek_version` | **nenhuma** | callback OAuth no control plane | entregue ao host como access token de vida curta, só em memória (3.13) |
| Secrets da plataforma (Entra secret, Shopify secret, KEK) | **Workers Secrets / Secrets Store** | **nenhuma** | humano / operação | nunca saem do Worker |
| Chave de IA da plataforma | ficheiro de ambiente **do host**, injetado pelas units | **nenhuma** | humano / operação | nunca sincroniza |
| Configuração operacional da loja | `env/<loja>.env` no host (`ENV_FILE`) | — | provisionador | escrita por comando; **sem segredos de cliente** |
| Agent token (por loja) | valor em claro só em `env/<loja>.env`; **hash** na APP D1 | — | control plane gera o par | entregue uma vez, no provisioning job |
| Host token | valor em claro só no host; **hash** na APP D1 `hosts` | — | humano, no bootstrap do host | nunca sincroniza |
| Integration status | runtime (`verificar.py`) | APP D1 `integration_status` | runtime | `POST` do agente, só estado |
| Automation status (regime) | runtime (`REGIME`, config) | APP D1 `store_runtime_state` | runtime | `POST` do agente; alterações por comando |
| Email bodies (recebidos) | caixa do fornecedor | **nenhuma** | fornecedor | nunca sincroniza |
| Draft bodies | `assistente.db.processados.corpo` | **nenhuma** por omissão | runtime | só a pedido, por comando, minimizado |
| Operational email state | `assistente.db` (`processados`, `compromissos`) | APP D1 `case_summaries` | runtime | `POST` do agente, minimizado |
| Replay corpus | caixa + `assistente.db` + `lojas/<loja>/casos.json` | **nenhuma** | runtime | nunca sincroniza |
| Replay summary | execução no runtime | APP D1 `replay_runs` | runtime | `POST` do agente, agregados |
| Metrics | `assistente.db` (`consumo`, `processados`) | APP D1 `metrics_daily` | runtime | `POST` do agente, agregados |
| Utilização de IA medida, por chamada | `assistente.db` `consumo` | agregados na APP D1 | runtime | `POST` do agente, agregados |
| Tabela de preços de IA | `nucleo/custo.py` `PRECOS` | — | humano, por commit | não sincroniza |
| Crédito comercial | **APP D1 `usage_ledger`**, append-only | estado derivado na UI | control plane | — |
| Lease de crédito em vigor | APP D1 emite (`RESERVE`) | **cópia operacional** em `assistente.db` | control plane | entregue no canal do agente; a cópia nunca é autoridade |
| Conteúdo de ajuda do setup | `app/content/setup/<provider>/<step>.json` (Git) | — | humano, por commit | gerado no build, com teste de paridade |
| Audit | APP D1 `audit_log` | — | API do control plane | append-only, local |
| Commands | APP D1 `commands` | livro local de ids executados | control plane cria; runtime reporta resultado | pull pelo agente |

Três notas para evitar leituras erradas:

- **Commands**: a APP D1 é dona da existência do comando. O livro local do runtime
  existe só para idempotência — «já executei este id?» — e não é autoridade sobre
  nada.
- **Effective configuration**: a APP D1 guarda uma cópia para a UI poder mostrar o
  que está a correr. Essa cópia nunca é lida pelo runtime.
- **Credenciais**: a APP D1 é dona do material durável (o refresh token cifrado); o
  host é dono da execução e só vê material de curta duração, em memória. Há um
  único escritor de credenciais, e é o control plane.
- **Crédito e utilização**: a medição é do runtime, o preço é do código e o crédito
  é da APP D1. Nenhum dos três recalcula o do outro (3.19).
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
  Congela-se por isso um **execution ledger** local no runtime, **uma linha
  por tentativa de execução**, identificada por `(command_id, claim_nonce)` —
  NÃO apenas por `command_id`. O `claim_nonce` é o identificador oficial da
  tentativa, gerado pelo control plane em cada claim vencedor e devolvido ao
  host na resposta do claim (7.2; para provisioning jobs é o `claim_nonce` da
  APP D1). Cada linha tem no mínimo:

| Campo | Notas |
|---|---|
| `command_id` | o id do comando/job |
| `claim_nonce` | a tentativa — **a chave primária do ledger é o par `(command_id, claim_nonce)`** |
| `status` | `running` \| `succeeded` \| `failed` |
| `finished_at` | |
| `result_summary` e/ou `result_ref` | suficiente para **reenviar** o resultado sem reexecutar |

  Sem PII e sem segredos — o ledger guarda o mínimo necessário para reenviar,
  não o material de trabalho.

  Semântica (por TENTATIVA, não por job):

```
(command_id, claim_nonce) nunca visto
  → executar
  → persistir o resultado no ledger local ANTES de confirmar ao control plane
  → POST do resultado (com o claim_nonce da tentativa)

mesmo command_id + MESMO claim_nonce outra vez
  → NÃO executar
  → reenviar o resultado já persistido

mesmo command_id + claim_nonce NOVO
  → é uma NOVA tentativa (lease perdida, re-claim)
  → recomeçar do passo 1
  → NÃO reutilizar o resultado da tentativa anterior
```

  A ordem «persistir antes de confirmar» é o que cobre o caso em que a execução
  terminou mas o POST do resultado se perdeu: na reentrega a tentativa já está
  no ledger, não volta a correr, e o resultado real é reenviado. E a chave por
  tentativa é o que cobre o caso simétrico: uma mensagem atrasada da tentativa
  anterior — mesmo do mesmo host — não é retry idempotente da tentativa nova;
  o control plane rejeita-a (a guarda do resultado exige o `claim_nonce` da
  tentativa ativa) e o runtime não a confunde com trabalho seu.

  **404/409 encerram a tentativa.** Nos pedidos de passo/resultado de uma
  tentativa conhecida: `2xx` = aceite/confirmação; `404` ou `409` = a
  tentativa está morta — o job voltou a `pending` e outro host o reclamou,
  ou o mesmo host ganhou tentativa nova com nonce diferente, ou a tentativa
  já não corresponde ao estado atual. O host marca `(command_id,
  claim_nonce)` como stale no ledger local, **não** reenvia indefinidamente e
  **não** reexecuta essa tentativa; nova execução só após novo claim com
  nonce novo. A reentrega do MESMO resultado persistido com o MESMO nonce
  continua válida enquanto a tentativa vive (até ACK); depois de 404/409 por
  perda de ownership/tentativa não há ACK possível — a tentativa finaliza
  localmente como stale.

  A **APP D1 continua source of truth** da existência e do estado do comando. O
  ledger local é apenas mecanismo de execução e idempotência do runtime, não uma
  segunda autoridade sobre comandos.
- **Bounded.** Todo o comando tem um limite de trabalho e de tempo. Um `replay`
  sobre «tudo» é um comando com âmbito explícito, não um convite.
- **Auditáveis.** Emissão e resultado entram no `audit_log`. As transições
  terminais que o próprio sistema produz — o sweep a falhar um job por
  esgotamento de tentativas ou a expirar um job por TTL — gravam o
  respetivo audit na MESMA unidade tudo-ou-nada da transição: nunca um
  terminal sem audit, nunca dois audits da mesma transição.
- **Um só vocabulário.** Os provisioning jobs (7.2) e todos os processos longos
  usam estes mesmos estados e estes mesmos campos. Não se inventa uma máquina de
  estados por processo.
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

**Decisão «M2-E command delivery semantics» (gate M2-E dos comandos
FECHADO).** Aprovada por João Carvalho em 2026-09-28. Âmbito: comandos de
loja, no plano de agente (`GET /v1/comandos`, `POST
/v1/comandos/<id>/resultado`). Não altera o provisioning (7.2), que mantém a
semântica acima integralmente. Forma do fio: CONTRATO-API §«Comandos de loja».

- **`command_id` ≠ `claim_nonce`.** O `command_id` é a identidade permanente
  do efeito lógico. O `claim_nonce` é a identidade de uma TENTATIVA de
  entrega: um UUID, no mesmo formato do `claim_nonce` do provisioning
  (`crypto.randomUUID()`) — não há segundo formato de nonce.
- **O nonce nasce só na transição `pending → running`.** Durante a lease, o
  `GET` reentrega a MESMA tentativa — mesmo `command_id`, mesmo
  `claim_nonce`, mesma `lease_expira_em` — e o polling não prolonga a lease.
  Um nonce novo só nasce quando a tentativa anterior perdeu a lease, o sweep
  fez a transição e o comando volta a ser reclamado.
- **Idempotência local, por `command_id`.** Um efeito já PROVADO como
  executado nunca volta a ser executado só porque apareceu um nonce novo: o
  host fecha a tentativa atual com o resultado persistido. **Exceção
  explícita, só para comandos de loja**, à regra desta secção «mesmo
  `command_id` + `claim_nonce` NOVO → recomeçar do passo 1, NÃO reutilizar o
  resultado da tentativa anterior»: essa regra existe porque uma tentativa de
  provisioning traz material próprio (o token cunhado no claim); uma entrega
  de comando não traz nada que seja da tentativa.
- **Idempotência no control plane, por tentativa viva.** Só `(command_id,
  claim_nonce)` da tentativa viva fecha o comando. A reentrega do mesmo
  resultado com o mesmo nonce é confirmada sem escrever; um resultado de um
  nonce stale é `409` e não altera estado nenhum.
- **FIFO, um comando em voo por loja.** O comando enfileirado primeiro
  bloqueia os seguintes, também durante o recuo — um comando mais novo nunca
  ultrapassa um mais antigo. A ordem é uma sequência de enfileiramento
  persistida e explícita (`commands.queue_seq`), atribuída atomicamente na
  entrada da fila; nunca o `rowid` implícito.
- **Lease de 15 minutos, 3 tentativas, recuo de 5 e depois 15 minutos**,
  contado a partir do fim da lease perdida. Esgotadas as tentativas → `failed`
  (visível); TTL (`expires_at`, que é só o TTL do comando e nunca a lease)
  atingido → `expired`. Terminais nunca voltam a `pending`.
- **Invariante replay-safe.** O transporte NÃO promete exactly-once para
  efeitos arbitrários: há uma janela inevitável entre «o efeito externo
  aconteceu» e «a prova local de conclusão foi persistida». Por isso só podem
  ser executados por este mecanismo comandos cujo executor seja replay-safe —
  idempotente/convergente por natureza (ex.: «garantir PAUSADO=true») ou
  protegido por uma guarda de idempotência específica (ex.: a
  `desired_revision` de 3.10). A semântica de cada comando é das macros que o
  criam (`pausar`/`retomar` são M2-F).

O ledger local do host para comandos (por loja, keyed por `command_id` para o
efeito e por `(command_id, claim_nonce)` para a tentativa) é M2-E Pass 2,
depois do freeze de M2-C: `estado/<loja>/comandos.db`
(`nucleo/livro_comandos.py`), escrito pelo `sincronizar.py`, separado do
ledger de provisioning do host. Os únicos executores existentes são `pausar`
e `retomar` (M2-F, abaixo); um tipo sem executor fecha `failed` sem side
effect.

### 5.1 Pausar e retomar (M2-F)

Implementado em `feat/m2-f-pause-resume` (ainda não em `main`) e **validado
ponta a ponta no `beta-1` a 2026-10-01** (E2E real, loja `loja-aurora-teste`).

- **Comando.** O dashboard emite `pausar`/`retomar` por `POST
  /api/lojas/<id>/comandos` (chave de idempotência; audit `comando.emitido`
  com o ator). O ciclo observado no D1 real foi `pending` → `running` →
  `succeeded` (`attempts = 1`, `started_at`/`finished_at`, `result` =
  `{"pausada":true}` ou `{"pausada":false}`; audit `comando.resultado`).
- **Marca.** O estado no host é uma marca,
  `estado/<slug>/pausada` (conteúdo `pausada\n`), escrita e removida só pelos
  executores do `sincronizar@`. `retomar` só remove um ficheiro regular.
  Pausar não corre `systemctl`, não toca em `env/`, `loja.toml`, bases nem
  timers.
- **Relato.** O `situacao/1` traz `pausada`; o runtime reporta logo a seguir a
  aplicar (journal `sincronizar.confirmado` → `sincronizar.estado`) e o D1
  guarda `store_runtime_state.pausada` (`NULL` = host anterior ao M2-F,
  `0`/`1`). Só esse relato é a realidade (regra fundadora de 3.2).
- **UI.** O botão e o estado «pausado — confirmado pelo servidor da loja» vêm
  do relato, nunca do pedido; depois de pedir, a UI mostra «à espera do
  servidor da loja» até o relato chegar.
- **Trabalho agendado.** `passagem`, `aquecer`, `aprender` e `medir_deriva`
  saem com 0 enquanto a marca existir (testes automatizados).
- **Fail-closed e recuperação.** Falha ou incerteza: o procedimento L13 só
  contém caminho para **parar** (`96-preservar.ps1`, tudo quiescido, estado
  preservado) e nunca para trás. Esse caminho foi testado em bancada e **não
  foi exercido** num host real (o E2E não falhou).
- **Ponto sem rollback automático.** Depois de servir o Worker M2-F não há
  rollback automático do Worker nem do runtime; a migration 0006 não se
  reverte (coluna `pausada`, nullable, sem default).
- **Limites reais.** O `beta-1` é uma loja «0 · Configurada» (só
  `provisionador` e `sincronizar@`; `estado = nunca-correu`): a marca foi
  provada escrita, reportada e removida, **não** provada a bloquear trabalho
  real. «Prova Linux manual B de bloqueio real de trabalho permanece adiada
  para a primeira loja plenamente configurada.» Atualizar um host depois do
  GO continua sem mecanismo suportado (L13, em
  `docs/template/como-preparar-um-host.md`): o `beta-1` foi atualizado uma
  vez, por exceção explícita.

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

A isto o self-service acrescenta duas regras, e nenhuma é opcional:

- a loja do host é resolvida a partir do `AGENT_TOKEN`; o trabalho de
  provisionamento é atribuído pelo control plane ao portador do `HOST_TOKEN`, que
  **nunca escolhe** a loja. O payload do job não contém host; o pedido do host não
  contém loja;
- com o Access em `Include: Everyone` + OTP (3.7), a autorização passa a estar
  inteiramente na membership. **Os testes de isolamento passam a ser obrigatórios
  antes da primeira loja real**, não depois.

O runtime já tem um precedente da postura certa: o `verificar.py` prova aquilo que
consegue provar sobre o alcance da aplicação, e 3.18 é explícito sobre o que essa
prova cobre e o que não cobre. O control plane herda a mesma postura — o teste que
interessa é o que prova que o acesso indevido falha.

---

## 7. Self-service-first — claim, provisionamento e fallback

Substitui a secção «Beta assistida vs self-service» da versão de 2026-09-16.

### 7.1 Claim — a ponte entre o intake e a conta

As duas D1 continuam separadas e a INTAKE não é migrada. A ponte deixa de ser a
importação manual (`criar_loja.py --importar`) e passa a ser o **claim**.

```
INTAKE D1 (onboardings)  →  operador emite convite  →  claim token opaco
                                                    →  link por email ao lojista
browser novo → Cloudflare Access (OTP) → /claim#<token>
             → cria user (espelho de perfil) + store + membership owner
             → wizard passo 1 → desired config revisão 1 → provisioning job
```

O convite carrega o `onboarding_id`, e o passo 1 do wizard chega pré-preenchido
com as respostas já dadas, mapeadas por `admissao/campos.py`.

**Contrato do claim token:**

| Propriedade | Regra |
|---|---|
| Forma | opaco, ≥128 bits de entropia, gerado com CSPRNG. Nunca derivado de email ou id |
| Armazenamento | só o hash na APP D1. O valor em claro existe no email e mais lado nenhum |
| Transporte | no FRAGMENTO do link (`/claim#<token>`), nunca no caminho nem na query: o fragmento não é enviado em pedido HTTP nenhum. A SPA lê-o de `location.hash` e envia-o só no corpo do `POST /api/claim`. Nunca aparece em request target, pathname, query string ou Referer enviados ao servidor. Decisão de 18/09/2026 (responsável do projeto) |
| Uso | one-time. Consumido numa transação que troca `pendente → consumido` e grava quem consumiu |
| Expiração | 14 dias. Expirado é indistinguível de inexistente na resposta |
| Ligação ao email | o claim grava o email convidado; ao ser consumido, compara com a identidade do Access. Divergência → recusa com «este convite é para outro endereço», sem revelar qual |

**Casos tratados, explicitamente:**

| Caso | Comportamento |
|---|---|
| Replay do claim | Segunda apresentação do mesmo token → `410 Gone`. Se a identidade for a mesma que o consumiu, redireciona para a loja em vez de erro |
| Enumeração | Token inválido, expirado e consumido devolvem a mesma resposta e o mesmo tempo. Rate limit por IP e por identidade |
| Dois browsers | A transação de consumo é atómica (`UPDATE ... WHERE estado='pendente'`); o segundo perde e cai no caso «replay» |
| Onboarding duplicado | Dois onboardings do mesmo website → dois convites → duas lojas. A deduplicação é decisão humana no momento de convidar, não automática |
| Conta já existente | O Access devolve a mesma identidade; cria-se membership nova na loja nova. Não se cria user duplicado |
| Loja já provisionada | O claim recusa: uma store só aceita o primeiro claim. Convidar mais pessoas é `memberships`, não claim |

**Autorização.** Um `store_id` vindo do browser nunca autoriza. Toda a leitura e
escrita resolve por `memberships(user_id, store_id)`. Um utilizador autenticado
sem membership nenhuma vê uma página que diz que não tem lojas — não vê lista,
não vê ids, não confirma existência.

### 7.2 Provisionamento automático — `provisionador.py`

Um agente **por host**, distinto do `sincronizar.py`, que é **por loja**. A razão
é concreta: quando um provisioning job aparece, a loja ainda não tem pasta,
`ENV_FILE`, token, base nem timers — não há nada que possa correr «por loja».

```
systemd: provisionador.timer  (host-level)
  → POST  https://agente.<dominio>/v1/provisioning/claim     (Bearer <HOST_TOKEN>)
        ← job + agent_token (uma vez) + claim_nonce (identidade da tentativa)
  → executa os passos, idempotentes, um a um
  → POST  https://agente.<dominio>/v1/provisioning/<job>/passo       (progresso + claim_nonce)
  → POST  https://agente.<dominio>/v1/provisioning/<job>/resultado   (resultado + claim_nonce)
```

O `claim_nonce` identifica a tentativa: sem ele o passo e o resultado são
recusados, e uma mensagem atrasada de uma tentativa anterior — mesmo do mesmo
host — nunca atua sobre a tentativa nova. O execution ledger do host (secção
5) é keyed por `(job_id, claim_nonce)`: mesmo nonce, reenvia o resultado
persistido; nonce novo, recomeça do passo 1. Um `404` ou `409` no passo ou no
resultado encerra a tentativa (semântica completa em 5): o host marca
`(job_id, claim_nonce)` como stale localmente, não reexecuta essa tentativa e
só volta ao job depois de um claim novo com nonce novo.

Só HTTPS outbound. Nenhuma porta nova. O control plane continua sem conseguir
ligar ao host.

| Questão | Resposta congelada |
|---|---|
| Quem cria provisioning jobs | O control plane, quando o lojista conclui o passo «Loja» do wizard. Nunca o host, nunca o browser |
| Como um host descobre jobs novos | Polling por timer no endpoint `claim`. Não há push |
| Como escolhe que jobs lhe pertencem | **Não escolhe.** O `claim` é atómico e server-side: a APP D1 atribui no máximo um job pendente do *pool* do host e devolve-o com uma *lease*. Um host nunca nomeia uma loja; uma loja nunca nomeia um host |
| Como autentica o host | `HOST_TOKEN`, um por host, valor em claro só no host e **hash** na APP D1 (`hosts`: id, nome, pool, token_hash, criado_em, visto_em, versao). Rotável. Independente dos tokens de loja |
| Identificador e pasta segura da loja | `nucleo.config.confirmar_slug()` valida o slug no control plane **e** outra vez no host; `confirmar_nome_utilizavel()` já rejeita `.` e `..`. Reutilizado, não reescrito |
| `estado/<loja>/` | `nucleo.config.pasta_de_estado(criar=True)` — já escreve a marca de dono `loja.txt` e recusa se o dono divergir |
| `lojas/<loja>/` | `admissao/gerar.py` a partir do molde `lojas/exemplo`, com as guardas todas. Não há cópia manual |
| Bases de dados | `nucleo.registo.abrir_db()` e `descoberta.registo.abrir_db()`, chamados explicitamente no provisionamento para a falha aparecer aqui e não às 04:30 |
| Agent token | Gerado pelo **control plane**, que é dono do hash; entregue uma vez no payload do job; escrito pelo provisionador em `env/<loja>.env`. Rotação = job novo |
| Timers e units | **Fase 1 (provisionamento):** só `sincronizar@<loja>.timer`, com `systemctl enable --now`, através do helper `deploy/ativar-sincronizar.sh`: root-owned, instalado em `/usr/local/libexec/mail-reply-assistant/ativar-sincronizar` pelo bootstrap humano do host (`deploy/preparar-host.sh`), com uma regra `sudoers` fixa (NOPASSWD, só esse ficheiro) e recebendo apenas o slug. Antes do `sudo`, o provisionador verifica por `lstat` o helper e a cadeia até `/usr`. As units `sincronizar@` já estão instaladas pelo bootstrap; o provisionador não copia units. **Fase 2 (ativação):** `deploy/instalar-loja.sh <loja>`, comando de operador corrido como root depois das integrações (ver abaixo) |
| `ENV_FILE` operacional | Escrito pelo provisionador, modo 600, dono `assistente`. **Sem segredos de cliente** (3.13) |
| Estado do provisionamento | O vocabulário de comandos da secção 5, mais um `passo` nomeado. Sem máquina de estados nova |
| Retries idempotentes | Cada passo é idempotente por construção. Reexecutar do passo 1 é seguro |
| Recuperar de provisionamento parcial | A lease expira → job volta a `pending` → o mesmo host ou outro recomeça do passo 1 |
| Abandonar com segurança | Job `desprovisionar`: desativa e remove units, apaga `env/<loja>.env`, **move** `estado/<loja>/` e `lojas/<loja>/` para `estado/.abandonadas/<loja>-<ts>/`. Nunca apaga. **Recusa se `assistente.db.processados` tiver alguma linha** — houve emails reais, a decisão passa a ser humana |

**Duas fases, e porquê.** `deploy/instalar-loja.sh` corre o `verificar.py` antes
de ativar timers e exige `DRY_RUN=true`, `REGIME=ensaio` e `LOJA_DIR` coerente.
No momento do provisionamento as integrações ainda não estão ligadas, logo o
`verificar.py` falharia.

```
Fase 1 — PROVISIONAR  (job do provisionador)
  slug → estado/ → ficha → lojas/ → env → bases → token
  → instala e ativa APENAS sincronizar@<loja>.timer
  → a loja passa a existir e a reportar estado, com timers de trabalho desligados

Fase 2 — ATIVAR       (comando, secção 10, depois das integrações e dos gates)
  → deploy/instalar-loja.sh <loja>   (gate existente: verificar.py + DRY_RUN + REGIME)
  → ativa assistente@, aquecer@, perguntas@, ciclo@, manutencao@
```

`sincronizar.py` não precisa de credenciais de cliente, por isso pode arrancar na
Fase 1. É isso que dá ao dashboard estado real de uma loja que ainda não está ativa.

**Sources of truth do provisionamento:**

| Objeto | Source of truth | Projeção |
|---|---|---|
| Existência do provisioning job e o seu estado | APP D1 `provisioning_jobs` | — |
| Execução e idempotência | ledger local no host (o mesmo da secção 5), keyed por `(job_id, claim_nonce)` — uma linha por tentativa | — |
| Existência real da loja no disco | host (`estado/<loja>/loja.txt`, `lojas/<loja>/`) | APP D1 `store_runtime_state` |
| Registo de hosts | APP D1 `hosts` | — |

### 7.3 Integrações ligadas pelo lojista

**Microsoft — delegated OAuth, e não permissões de aplicação.** O modelo anterior
(`client_credentials` + `Mail.ReadWrite` de aplicação) só fica seguro depois de um
`New-ApplicationAccessPolicy` corrido em PowerShell no tenant do cliente, fora do
produto. Não existe caminho self-service para esse passo.

```
[Ligar Microsoft 365]
  → authorization code grant, app multi-tenant nossa
      scope = openid profile email offline_access Mail.ReadWrite[.Shared]
      redirect_uri = https://app.<dominio>/oauth/ms/callback
  → o lojista autentica-se e consente
  → callback: valida state, troca code por tokens no backend
  → id_token dá a conta ligada; sonda-se a caixa declarada
  → refresh token guardado cifrado (3.13); metadata visível: conta, caixa, scopes, expires_at
  → estado "ligado", pendente de verificação do runtime
```

Scopes mínimos, sem `User.Read` e **sem `Mail.Send` em nenhuma variante**. A
escolha entre `Mail.ReadWrite` e `Mail.ReadWrite.Shared` é a alavanca de
isolamento e está congelada em 3.18. O endereçamento `/users/{MAILBOX}` do
adaptador já é o correto e não muda.

O **refresh é feito pelo control plane**, com o client secret da plataforma; o
host nunca vê um refresh token. Revogação do lado do cliente produz
`reconnect_required`, que é um estado normal do produto e não uma falha.

**Admin consent.** `Mail.ReadWrite` delegado não exige admin consent por
classificação, mas a política de consentimento do tenant decide, e o default
atual dos tenants restringe o consentimento de utilizador a permissões de baixo
impacto — que `Mail.ReadWrite` não é. **Contar com admin consent numa fatia
significativa dos tenants.** Isso não quebra o self-service: num SME quem liga a
caixa é quase sempre o próprio administrador, e o consentimento é uma caixa a
marcar no ecrã da Microsoft, no browser dele. O que quebra self-service é
PowerShell, e é isso que este modelo elimina. A UI trata o caso com dois
caminhos — «sou administrador» (redirect para o endpoint de admin consent) e
«pedir a um administrador» (link para enviar internamente).

**Shopify — public distribution, uma app para todos os lojistas.** O
`client_credentials` atual só funciona quando a app e a loja pertencem à mesma
organização Shopify, que é o caso da primeira loja e nunca será o de um lojista
novo. Custom distribution resolveria o grant, mas é **uma app por loja** — O(n)
por cliente, incompatível com o objetivo.

```
[Instalar a app MRA]
  → o lojista parte da listagem / superfície Shopify e instala a app
  → a Shopify inicia o OAuth: /admin/oauth/authorize?client_id=…&scope=read_orders&…
  → callback: valida state, valida HMAC-SHA256 em tempo constante
  → a identidade da loja vem assinada pela Shopify no callback — nunca de texto
    escrito pelo lojista
  → troca code por token; confirma que o scope devolvido cobre o pedido
  → a MRA associa a shop autenticada à store correta
  → guarda cifrado (3.13); teste automático de leitura
  → "ligado" → o onboarding continua na dashboard MRA
```

> **O domínio `*.myshopify.com` nunca é introduzido manualmente pelo lojista no
> fluxo normal.** A shop é a que a Shopify autenticou e entregou no callback. O
> passo 3 do wizard (11.1) encaminha para a superfície Shopify e, no regresso,
> mostra o estado derivado da associação; não é um campo de texto. Escrever um
> domínio à mão fica como ferramenta de operação e recuperação, fora do caminho
> do lojista.

Scopes: `read_orders`, e mais nada. Sem `read_all_orders`, sem `read_products`,
sem `read_customers` — os campos de identidade usados vêm no payload da encomenda.
Leitura apenas, mantida pelo Protocol `Comercio` e pelo teste que proíbe métodos
de escrita.

### 7.4 Happy path vs human fallback

| | Self-service happy path | Human fallback |
|---|---|---|
| Criação da conta | Convite + Access (OTP) + claim, pelo lojista | Reemissão de convite pelo operador |
| Criação da loja no host | `provisionador.py`, automático | `reprovisionar` / `desprovisionar` pelo dashboard |
| Configuração da loja | Wizard sobre `admissao/campos.py` | Apoio na interpretação de um campo |
| Microsoft | OAuth delegado, consentimento do lojista | Admin consent pedido internamente; RBAC do Exchange para quem exigir enforcement da Microsoft (3.18) |
| Shopify | Instalação da app pública pelo lojista, a partir da superfície Shopify | Contingência «sem adaptador de comércio», nomeada e não construída |
| Credenciais | Corretor de credenciais, sem intervenção | Religar guiado, a partir do erro sanitizado |
| Conhecimento | Discovery + aprovação e publicação pelo lojista | Revisão conjunta de candidatos |
| Ativação | Pedida e executada com gates derivados de estado real | Leitura do blocker nomeado, com o lojista |
| Crédito de IA | «Adicionar utilização» → compra one-time na Shopify → `CREDIT` reconciliado; enforcement automático a partir do ledger (3.19) | Lançamento de `CREDIT` pelo operador, auditado (3.19) |
| Diagnóstico | Support Bundle gerado pelo lojista | Suporte humano a partir do bundle |

**Nada nesta coluna da direita é pré-requisito de um passo do wizard.**

### 7.5 Gaps que subsistem

| # | Gap | Natureza | Como desaparece |
|---|---|---|---|
| G2 | Bootstrap do host: `HOST_TOKEN`, entrada `sudoers`, ficheiro de ambiente da plataforma | Uma vez **por servidor**, não por loja | Imagem de host pré-preparada |
| G3 | Emissão do convite (claim) | Deliberado: a beta é por convite | Registo aberto, fora da beta |
| G4 | Teto de 50 utilizadores no plano gratuito do Cloudflare Zero Trust | Limite comercial, não técnico | Plano pago, ou o gatilho «Access → auth de produto» da secção 14 |

Nenhum destes está no happy path do lojista: G3 acontece antes do convite, G2 é do
servidor, e G4 é um teto que a beta convidada não atinge.

### 7.6 Dependências externas e track S

A distinção importa, e o documento não a dilui:

> **Architecture blocker** é uma pergunta de desenho por responder. **External /
> execution dependency** é um desenho fechado à espera de um terceiro, de uma
> configuração ou de uma ação humana pontual.

**Architecture blockers: nenhum.**

| # | Dependência externa / de execução | Bloqueia | Natureza |
|---|---|---|---|
| **E1** | **Shopify R4** — exceção de cobrança fora da plataforma | **nada** | Externa + comercial. **Deixou de bloquear M9:** a beta cobra pelo Shopify Billing (3.19). A conversa com o Partner Support continua em paralelo, como oportunidade futura |
| **E2** | **Shopify R2/R3** — app review e protected customer data nível 2 | **M9** | Externa. **É a principal dependência externa do track S.** Corre em tempo de terceiros; arranca no início |
| **E3** | **Hostnames e organização Cloudflare Zero Trust** (`app.<dominio>`, `agente.<dominio>`) | M1, M2 | Execução. Só o responsável do projeto decide |
| **E4** | **Host de provisionamento e auditoria a `/opt/assistente`** | M2 | Execução. **A auditoria fecha antes de o provisionador escrever no host** — provisionar por cima de estado desconhecido é como se perdem dados de clientes |
| **E5** | **Crédito inicial** — a primeira compra one-time do lojista reconciliada em `CREDIT` (3.19) | primeira chamada de IA real | Self-service na dashboard. O lançamento por operador fica como fallback auditado |

**Requisitos da distribuição pública Shopify:**

| # | Requisito | Onde entra |
|---|---|---|
| R1 | Adaptador em **GraphQL Admin API** — três chamadas a migrar em `comercio/shopify.py`; o Protocol `Comercio` não muda | nosso, M3 |
| R2 | App review da Shopify | externo, track S |
| R3 | Aprovação de protected customer data nível 2 | externo, track S |
| R4 | Modelo de cobrança — **resolvido**: Shopify Billing, compra one-time reconciliada em `CREDIT` (3.19) | nosso, M3 |
| R5 | Webhooks de conformidade e política de privacidade publicada | nosso, M3 |
| R6 | Autenticação por OAuth antes de qualquer outro passo | já é o desenho |

**Veículo por fase:**

| Fase | Veículo Shopify | Quem instala |
|---|---|---|
| M0 – M8, desenvolvimento e piloto | App de **custom distribution** nossa, em lojas nossas e de desenvolvimento | Nós. Não é o caminho do lojista |
| M9, beta convidada | App de **public distribution** aprovada, listagem por link direto | O lojista, sozinho |

O fluxo OAuth, os scopes, o tratamento do callback, a cifra e o corretor de
credenciais são **idênticos** nos dois veículos — só muda `client_id`/`client_secret`
e quem pode instalar. Por isso o track S arranca cedo e não serializa nada.

> **Regra:** nenhum lojista da beta é onboarded numa app de custom distribution.
> Se a aprovação não chegar a tempo, a beta espera, ou corre sem Shopify. O
> trigger de remoção do fallback é o dia em que a app pública for instalável por
> uma loja fora da nossa organização.

**Contingência «sem Shopify»**, nomeada e **não construída**: a ficha já suporta
«sem adaptador» de comércio e as categorias de escalamento por dados de encomenda
em falta já existem. Faltaria apenas um provider `nenhuma` no registo de
`comercio/`. Fica como contingência, não como trabalho planeado.

### 7.7 Declaração honesta sobre o E2E

O percurso da secção 1 é **arquitetonicamente autónomo**: nenhum passo exige
código, servidor, `.env`, base de dados, PowerShell ou commit da nossa parte.

**Não é operacionalmente autónomo enquanto E2 não estiver resolvido**, porque até
lá a instalação da app Shopify por um lojista independente não é possível. O
documento afirma as duas coisas, e não vende a primeira como se fosse a segunda.
E1 saiu desta frase: a beta cobra pelo Shopify Billing.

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
  → revisão / aprovação humana          (dashboard, pelo lojista)
  → materialização PROPOSTA             (working copy, não ativa — 3.12)
  → replay e gates sobre a proposta     (reprocessar.py, eval.py)
  → publicação, se passar               (comando publicar, ato do lojista — 3.12)
  → melhoria confirmada
```

A ordem é a de 3.12 e não se inverte: aprovação produz proposta, o replay corre
sobre a proposta, e só um gate verde abre a publicação.

Reutiliza-se o que existe. Não se escreve um segundo motor de aprendizagem.

**A beta pode automatizar:** deteção, agrupamento, proposta de candidato, execução
de replay, checks.

**A beta não automatiza:** aprovar política, **publicar** conhecimento — nenhuma
publicação é automática, mesmo com gate verde —, alterar limiares críticos,
aplicar texto livre diretamente à KB. Todos exigem decisão humana registada. O que
mudou face à versão anterior não é a exigência de um humano: é **quem** é esse
humano. Passa a ser o lojista, e deixa de ser o operador.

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
nunca ativa. Não altera a versão publicada, não afeta drafts reais e não requer
publicação prévia. Gate verde autoriza a publicação; não a executa.

---

## 10. Regimes, autonomia e ativação self-service

### 10.1 Regimes reais

O runtime tem `REGIMES = ("ensaio", "producao")` mais `DRY_RUN` como eixo
independente. **Não existem `human`, `simulation` nem `draft`** — a versão
anterior deste documento usava um vocabulário que o código não tem, e isso fica
corrigido.

| Estado | `DRY_RUN` | `REGIME` | O que acontece |
|---|---|---|---|
| **0 · Configurada** | — | — | Timers de trabalho desligados; só `sincronizar@` corre |
| **1 · Ensaio seco** | `true` | `ensaio` | Lê a caixa, tria, decide, **não escreve nada na caixa**. É o primeiro regime permitido |
| **2 · Ensaio com rascunhos** | `false` | `ensaio` | Cria rascunhos reais e categoriza. Segundo ato humano |
| **3 · Produção** | `false` | `producao` | Mesmas capacidades; as métricas passam a contar como operação normal |

`Mail.Send` está ausente em todos. **Esta arquitetura não autoriza envio autónomo
generalizado.**

O estado 1 é exatamente o que `deploy/instalar-loja.sh` já exige na primeira
ativação, e o que `admissao/ativacao.py` já impõe como blocker. Não se inventa
regime nenhum.

A arquitetura deixa espaço explícito para **autonomia por categoria** mais tarde,
mas a beta implementa apenas a escada acima.

### 10.2 Ativação pedida e executada sem operador

```
lojista pede ativação
  → comando pedir_ativacao
  → o runtime corre admissao.ativacao.avaliar_loja(f) + verificar.py
  → blockers vazios  →  deploy/instalar-loja.sh <loja>  (sudoers)
  → reporta o estado efetivo real
  → o dashboard confirma
```

Transições 1→2 e 2→3: comando executado pelo provisionador, que reescreve
`DRY_RUN`/`REGIME` em `env/<loja>.env`. **Sem reinício de daemon** — todas as
units são `oneshot` e cada passagem relê o ficheiro. É uma propriedade do desenho
atual que vale a pena registar.

### 10.3 Gates, derivados de estado real

| Gate | Fonte |
|---|---|
| Ficha completa e confirmada | `admissao/validacao.prontidao(f) == "pronto_dry_run"` |
| Artefactos gerados e coerentes | `ficha.gerados` vs disco, via `gerar` |
| Integrações válidas e recentes | `verificar.py` — ids `correio.*`, `comercio.*`, `ia.credencial` |
| Caixa certa, ambiente certo | Coerência `MAILBOX`/`SHOPIFY_STORE`/ficha |
| Segunda caixa provada inacessível | Sonda validada no momento de ligar (3.18) |
| Triagem passa | `eval.py --triagem` |
| Conhecimento publicado | `knowledge_versions` tem ≥1 versão |
| Crédito disponível | `usage_ledger` com `disponivel > 0` (3.19) |

**`Gap:` alteração necessária ao `ativacao.py`.** Hoje declara a verificação de
rede como MANUAL, de propósito — *«a verificação real fala com a rede e não é
automatizada»*. Para ativação self-service, `avaliar_loja()` tem de aceitar como
entrada o **último resultado do `verificar.py`** (documento `verificacao/1` com
carimbo temporal) e transformar o passo MANUAL num gate com evidência e prazo de
validade. Continua a não correr o `verificar.py` — continua a não falar com a rede.

Erro mostra razões concretas: os `blockers` já são frases acionáveis, e o
`_proximo_passo` já mapeia o primeiro blocker para a ação seguinte. A UI mostra a
ação, não o comando de shell.

---

## 11. Dashboard V1

Superfícies, não páginas. O agrupamento proposto é o da coluna «Ecrã».

| # | Superfície | Ecrã | Prioridade |
|---|---|---|---|
| 1 | Login (Access) e claim do convite | Access · Claim | **Vertical slice** |
| 2 | Lista/seletor de lojas | Lojas | **Vertical slice** |
| 3 | Visão geral | Loja · Visão geral | **Vertical slice** |
| 4 | **Wizard de instalação — 6 passos** | Loja · Instalação | Antes da beta |
| 5 | Prontidão / configuração | Loja · Configuração | Antes da beta |
| 6 | Integrações: ligar, religar, desligar, estado | Loja · Configuração | Antes da beta |
| 7 | Ensinar o assistente | Loja · Ensinar | Antes da beta |
| 8 | Knowledge Candidates | Loja · Conhecimento | Antes da beta |
| 9 | Conhecimento atual e versões publicadas | Loja · Conhecimento | Antes da beta |
| 10 | Casos / correções | Loja · Casos | Antes da beta |
| 11 | Replay sobre a proposta, e **publicação pelo lojista** | Loja · Casos | Antes da beta |
| 12 | Automação / ativação | Loja · Visão geral | Antes da beta |
| 13 | Estatísticas mínimas | Loja · Visão geral | Antes da beta |
| 14 | **Utilização de IA e crédito** | Loja · Visão geral | Antes da beta |
| 15 | **Ajuda contextual versionada** | transversal ao wizard | Antes da beta |
| 16 | **Setup Copilot V1** | transversal ao wizard | Antes da beta |
| 17 | **Support Bundle** | Loja · Ajuda | Antes da beta |

### 11.1 Wizard — seis passos, nenhum estado gravado como flag

Cada passo tem source of truth real. **O estado de um passo é sempre derivado.**
Só se guarda `wizard_ultimo_passo_visto`, para UX, sem autoridade nenhuma.

| # | Passo | Source of truth | `completed` quando |
|---|---|---|---|
| 1 | **Loja** | APP D1 desired config + `admissao/campos.py` (bloqueantes) | Campos bloqueantes respondidos e críticos confirmados |
| 2 | **Email** | `integrations.microsoft` + `correio.autenticacao`, `correio.ligacao`, `correio.caixa`, `correio.scopes` | Consentimento dado, caixa lida, scopes corretos |
| 3 | **Shopify** | `integrations.shopify` + `comercio.token`, `comercio.leitura` | Instalado, token válido, consulta responde |
| 4 | **Conhecimento** | `admissao/validacao.prontidao(f)` + `ficha.gerados` + `knowledge_versions` | ≥1 versão publicada |
| 5 | **Testar** | `replay_runs` + `eval.py --triagem` | Última execução passou |
| 6 | **Ativar** | `admissao/ativacao.avaliar_loja()` + regime efetivo reportado | Regime efetivo ≥ ensaio seco |

Para cada passo a UI responde sempre às três perguntas: **onde estou** (passo
derivado), **o que falta** (blockers concretos), **o que faço agora** (ação
determinística, um botão). Todo o passo tem uma ação repetível e idempotente, e
mostra a última verificação com carimbo temporal e o código de erro sanitizado.

### 11.2 Ajuda contextual — conteúdo versionado, fora do produto determinístico

```
app/content/setup/<provider>/<step>.json
  { provider, step, title, instructions[], official_links[],
    assets[], known_errors: { <codigo_sanitizado>: { explicacao, recovery[] } },
    last_verified }
```

- **Teste de paridade obrigatório**, no mesmo espírito do que já protege
  `admissao/campos.py` → `app/content/campos.json`: todo o código de erro
  sanitizado que a API pode emitir tem de ter entrada em `known_errors`, e todo o
  par `(provider, step)` do wizard tem de ter ficheiro. Sem esse teste, o conteúdo
  não entra;
- `last_verified` é obrigatório: instruções sobre ecrãs da Microsoft e da Shopify
  envelhecem, e um passo com data velha é sinalizado para revisão em vez de ficar
  a mentir em silêncio;
- **produto determinístico** (o que executa) e **conteúdo de ajuda** (o que
  explica) nunca se misturam: nenhuma decisão do produto lê este conteúdo.

### 11.3 Setup Copilot V1 — camada de explicação, nunca autoridade operacional

**Recebe** (lista fechada, construída campo a campo): passo atual do wizard,
provider, estado das integrações, código de erro sanitizado, readiness derivada,
conteúdo de ajuda correspondente, documentação interna segura, e metadata não
sensível da loja.

**Nunca recebe:** access tokens, refresh tokens, API keys, client secrets,
passwords, nem qualquer valor classificado como segredo.

**Controlo estrutural, não promessa:** o construtor de contexto é uma função única
que serializa um tipo fechado; há teste que falha se alguma consulta à tabela de
credenciais aparecer no caminho de código do Copilot, e outro que valida o payload
contra um schema estrito antes de sair.

**V1 não faz:** sem write tools, não executa OAuth, não altera configuração, não
publica KB, não ativa. Aponta ações determinísticas **por id**; a UI valida cada
id contra uma lista fechada e ignora o que não reconhecer — uma ação alucinada ou
injetada não renderiza botão nenhum.

Texto vindo do lojista, do website da loja ou de emails é **dados, não
instruções**: entra em blocos delimitados e marcados, e o system prompt declara
que nada lá dentro altera regras. O contexto constrói-se a partir do `store_id`
derivado da membership, nunca de um id vindo do browser.

> **Botões executam. O Copilot explica.**

### 11.4 Support Bundle — o human fallback começa com diagnóstico

Gerado pelo lojista com um botão, anexado ao pedido de ajuda, `bundle_id` no
`audit_log`. Lista de campos fechada:

```
bundle_id, gerado_em, app_version, runtime_version
store:        { id, nome, slug }
setup:        { passo_atual, passos: [ {passo, estado, desde} ] }
integracoes:  { microsoft: {estado, scopes, expires_at, ultima_verificacao},
                shopify:   {estado, shop, scopes, ultima_verificacao} }
runtime:      { online, ultima_sincronizacao, ultima_passagem, saude, regime, dry_run }
provisioning: { estado, passo, tentativas }
readiness:    { pronta, blockers[] }
utilizacao:   { credito_total, utilizado, restante, estado }
erros:        [ {codigo_sanitizado, quando, contagem} ]
comandos:     [ {id, tipo, estado, tentativas, finished_at} ]
```

Sem segredos, sem tokens, sem passwords, sem corpos de email, sem PII
desnecessária. O objetivo é começar um pedido de suporte com diagnóstico em vez
de screenshots.

### 11.5 Recuperação sem editar a base à mão

Requisito, não aspiração: cada job e cada comando tem `retry` na UI; cada store
tem `reprovisionar`, `religar` e `desprovisionar`. **Se uma recuperação só for
possível com SQL manual, o desenho está incompleto.**

Todos os processos longos usam o mesmo vocabulário de estados da secção 5 —
`pending → running → succeeded | failed | expired`, com `attempts`, `last_error`
curto e sem segredos, e `expires_at`. Não se inventa máquina de estados nova para
cada processo. Nenhuma plataforma de observabilidade: `audit_log`, estados de
comando e o `situacao/1` que já existe chegam.

**MUST HAVE — FIRST VERTICAL SLICE**

Login, claim, lista de lojas e uma visão geral que mostre estado **real** vindo do
runtime, mais um comando que dê a volta completa (`pausar`/`retomar`). É a prova
de que o contrato da secção 3.3 funciona. Sem isto, tudo o resto é desenho.

**MUST HAVE — BEFORE INVITED BETA**

Wizard completo · integrações ligadas pelo lojista · configuração com
desired/effective visível · ensinar · candidatos com decisão · conhecimento e
versões · casos e correções · replay com resumo sobre a materialização proposta ·
publicação pelo lojista · ativação self-service · estatísticas mínimas ·
utilização e crédito · ajuda contextual · Support Bundle · auditoria a gravar.

**AFTER BETA**

BYOK · UI de diffs · autonomia por categoria configurável · billing integrado ·
admin multi-cliente · notificações · gestão de equipa · registo aberto.

---

## 12. Macros de execução

Orientadas a resultado visível de ponta a ponta.

| # | Macro | Resultado visível E2E | Depende de | Workstream |
|---|---|---|---|---|
| **M0** | **Self-Service Foundation** | Schema da APP D1 (stores, memberships, claims, hosts, provisioning_jobs, commands, store_credentials, integrations, knowledge_versions, usage_ledger, audit) · `identity()` sobre Access · plano de agente `agente.<dominio>` com auth por bearer · módulo de envelope encryption com versão de chave · projeção de `campos.py` com teste de paridade · formato de ajuda com teste de paridade · contrato da lease e do reporte de utilização. Tudo local e testável | — | A + B |
| **M1** | **Account + Store Setup** | Convite → Access → claim → store + membership → wizard passo 1 → desired revisão 1 → provisioning job criado | M0 | A |
| **M2** | **Provisioning + Runtime Sync** | `provisionador.py` + `sincronizar.py` + registo de host. Uma loja nova aparece no disco sozinha e reporta estado real; `pausar`/`retomar` dão a volta completa | M1 | B + A |
| **M3** | **Self-Service Integrations** | Microsoft delegado e Shopify ligados pelo lojista; corretor de credenciais a servir o runtime; `verificar.py` a alimentar o wizard; religar e desligar a funcionar. **Inclui R1 (adaptador Shopify em GraphQL), R5 (webhooks de conformidade + política de privacidade), o check `correio.scopes`, e a reserva local, `custo_maximo()`, `reserva_id`, `sem-orcamento` e reconciliação de 3.19** | M2 (o lado Worker arranca com M0) | A + B |
| **M4** | **Teach + Discovery** | Configuração editada no dashboard com Pendente → Aplicada; candidatos reais com decisão confirmada pelo runtime | M2 | A + C |
| **M5** | **Replay + Safe Publication** | «X de Y casos», materialização proposta, botão Publicar do lojista. **Publicação por versão completa imutável com switch atómico de ponteiro (3.12)**, manifesto com sha256, rollback como publicação nova | M4 | B + A |
| **S** | **Shopify distribution track** (externo, paralelo) | App de public distribution submetida e aprovada: **R2 app review e R3 protected customer data nível 2** — a dependência externa que resta. R4 está resolvido por Shopify Billing (3.19). Entrega: app instalável por qualquer lojista, listagem por link direto | M0 para arrancar; R1/R5 de M3 para submeter | externo + A |
| **M6** | **Learning Loop** | Ciclo fechado: correção → explicação → candidato → aprovação → proposta → replay → publicação do lojista → melhoria confirmada | M5 | B + C |
| **M7** | **Stats + Self-Service Activation** | Estatísticas mínimas; dashboard de utilização e crédito; ativação pedida e executada sem operador, com gates derivados de estado real | M3 | A + B |
| **M8** | **Hardening** | Testes de isolamento a passar; rate limiting; audit revisto; controlos de ameaça; Support Bundle; guardrails do Copilot; testes de overspend e de zero leakage entre lojas; Public Hardening da Fase 5 | M3, M5, M7 | E |
| **M9** | **Invited Beta** | Lojistas reais a percorrer o caminho da secção 1 sem nós | M8, M6, **S** | todos |

### Dependências e paralelismo

```
M0 ─┬─ M1 ── M2 ─┬─ M3 ─┬─ M7 ─┐
    │            │      │      ├─ M8 ── M9
    │            └─ M4 ─┴─ M5 ── M6 ─────┤
    ├─ (Copilot e conteúdo de ajuda, em paralelo desde M0)
    └─ S · Shopify distribution ─────────┘   (externo; submete depois de R1+R5 em M3)
```

- **M3 e M4 correm em paralelo** assim que M2 fechar: territórios diferentes
  (integrações vs conhecimento), sem ficheiros partilhados;
- o trabalho de Worker de M3 (cifra, callbacks) arranca **durante M2**, porque só
  depende de M0;
- **M7 arranca com M3** — os gates de ativação precisam de integrações válidas,
  não de replay;
- **M5 e M6 continuam must-have de M9**;
- Website V3 continua independente e não bloqueia nada.

### Caminho crítico

**M0 → M1 → M2 → M4 → M5 → M6 → M8 → M9.**

**M2 é o bottleneck de engenharia:** é o primeiro código que não existe de todo —
não há agente, não há host id, não há HTTP outbound para control plane nenhum — e
tudo a jusante depende do canal que ele abre.

**S pode ser o poste mais alto, e não é engenharia.** App review e aprovação de
protected customer data correm em tempo de terceiros. Arranca em M0 — registo da
app e política de privacidade — e submete-se assim que R1 e R5 fecharem em M3. A
conversa sobre a exceção de cobrança (E1) corre em paralelo como oportunidade
futura e já não é um poste do caminho crítico. Deixar S para depois de M8 é a
forma mais provável de atrasar a beta sem que nenhuma tarefa de engenharia esteja
atrasada.

**M3 é o de maior risco técnico**, porque depende de terceiros: registo Entra
multi-tenant, comportamento real do consentimento no tenant do primeiro lojista, e
a migração do adaptador para GraphQL. Deve arrancar cedo em paralelo, mesmo não
estando no caminho crítico — descobrir em M7 que um tenant real exige admin
consent é tarde.

**R1 (GraphQL) não é refactor cosmético e também não é grande:** o Protocol
`Comercio` tem seis métodos e só três tocam a rede. Faz-se em M3, contra a app de
desenvolvimento, e não em M9 sob pressão da submissão.

> **Gate acima da numeração:** nenhuma loja da beta faz a sua primeira chamada de
> IA real sem enforcement de crédito a funcionar (3.19). É pré-requisito de M9
> pela via de M3, não trabalho de M7.

---

## 13. Workstreams paralelos

| | Workstream | Território | Toca em |
|---|---|---|---|
| **A** | Dashboard e control plane | `app/` (frontend, Worker, schema da APP D1) | só `app/` |
| **B** | Runtime ↔ control plane | `sincronizar.py`, `provisionador.py`, leitores em `situacao.py` / `metricas.py` | raiz do runtime |
| **C** | Knowledge Discovery | `descoberta/`, `test_descoberta.py` | `descoberta/` |
| **D** | Website V3 | `website/`, `docs/website-v3/` | só `website/` |
| **E** | Hardening | testes de isolamento, `website/functions/`, revisão | transversal, em janela própria |
| **S** | Distribuição Shopify | Partner Dashboard, app review, protected customer data | externo ao código |

**Pontos reais de serialização** — só estes:

1. **O contrato da API** (M0) é escrito antes de A e B trabalharem em paralelo.
   Enquanto não existir, os dois estão a adivinhar um do outro.
2. **A projeção de `campos.py`** (M0): o gerador e o teste de paridade são de B;
   o consumo é de A. O ficheiro gerado é território de B.
3. **O schema da APP D1** tem um dono — A. B propõe colunas, não as cria.
4. **`ROADMAP.md` e `docs/decisoes/`** são pontos de contenção clássicos. Quem lá
   escreve fá-lo numa alteração pequena e isolada.
5. **O módulo de cifra e o formato das linhas de credencial** (M0) são escritos
   antes de M3; A e B dependem os dois dele.

Fora disto, A, B, C, D, E e S trabalham em worktrees separados sem colisão.

---

## 14. Gatilhos de migração futura

Não se migra por calendário. Migra-se quando o sintoma aparecer.

| Migração | Gatilho real | Estado |
|---|---|---|
| Segredos locais → vault/control plane | Self-service de credenciais entrar no âmbito; ou rotação manual a tornar-se recorrente | **DISPARADO em 2026-09-17.** Resolvido pelo corretor de credenciais (3.13) |
| Beta assistida → onboarding self-service | Os passos manuais estarem estáveis, documentados e repetidos sem surpresa | **DISPARADO em 2026-09-17** por decisão de produto, não por sintoma. Resolvido pela secção 7 |
| SQLite → Postgres | Contenção de escrita observada, ou uma pergunta de produto que exija consulta entre lojas e que a agregação de projeções já não responda | por disparar |
| Tabela `commands` → fila real | Latência de comando a incomodar por causa do intervalo de polling, ou volume que torne a varredura da tabela cara | por disparar |
| Cloudflare Access → auth de produto | O primeiro lojista que tenha de convidar um colega sozinho; a beta deixar de ser por convite; ou o teto de 50 lugares do plano gratuito (7.5, G4) | por disparar |
| Runtime por loja → multi-tenant | Custo por loja parado a dominar a economia unitária, ou o esforço de operação por loja a crescer mais depressa que o número de lojas | por disparar |
| Crédito lançado à mão → cobrança integrada | Mais testers do que uma operação financeira ocasional aguenta, ou a beta deixar de ser gratuita (3.19) | **DISPARADO em 2026-09-17.** Resolvido pela compra one-time na Shopify reconciliada em `CREDIT` (3.19); o lançamento à mão fica como fallback auditado |

Nenhum destes é um número inventado. Cada um é um sintoma que se reconhece quando
acontece.

A decisão de [alojamento híbrido](../decisoes/2026-09-10-alojamento-hibrido.md)
continua em vigor e traz os seus próprios gatilhos de revisitação.

---

## 15. Non-goals antes da beta

Salvo blocker comprovado, nada disto se constrói:

Laravel rewrite · Node rewrite do runtime · centralização do runtime · Postgres ·
microservices · Kubernetes · Redis · WebSockets/real-time · **billing sofisticado** ·
BYOK · Gmail · multi-idioma completo · dashboard admin de empresa · editor livre da
KB · auto-publicação irrestrita · auto-send generalizado · RAG/vector DB por moda ·
analytics sofisticado · registo aberto · listagem visível na Shopify App Store ·
app móvel · multi-region.

> **Metering, crédito e enforcement não são billing sofisticado, e são
> obrigatórios antes de clientes reais.** Medir utilização, manter um ledger de
> crédito append-only e impedir gasto acima do crédito disponível (3.19) é
> controlo operacional, não faturação. A cobrança ao lojista na beta é processada
> pela **Shopify**; a MRA reconcilia a compra confirmada num `CREDIT` idempotente
> e não constrói domínio financeiro próprio. O que fica de fora é planos,
> subscrições, faturas, impostos e cobrança automática pela MRA.

Um non-goal só sai desta lista com uma decisão registada em `docs/decisoes/`.

---

## 16. O que não deve ser redesenhado

Lista curta, para quem chega com vontade de melhorar:

- o runtime Python e a sua divisão em camadas;
- `nucleo/protocolos.py` — `Correio`, `Comercio`, `Modelo` — cuja superfície não
  muda com a mudança de autenticação;
- `admissao/campos.py` como única definição de campos;
- o pipeline de geração, com guardas e sha256 de posse dos ficheiros;
- o vocabulário e os estados dos Knowledge Candidates;
- **a KB em Markdown, com aprovação humana do lojista e execução determinística**
  — versão completa imutável e switch atómico de ponteiro (3.12);
- a direção da comunicação: só outbound do host, nos dois agentes;
- a separação desired/effective, com `STALE` / `ALREADY_APPLIED`;
- a medição de consumo em `consumo` e a tabela de preços em `nucleo/custo.py`;
- a ausência de `Mail.Send` e o Shopify em leitura.

Encontrar um problema real em qualquer destes pontos é motivo para o **reportar**,
não para o corrigir por iniciativa própria.
