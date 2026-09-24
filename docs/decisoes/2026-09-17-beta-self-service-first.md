---
title: Beta self-service-first — provisionamento automático, credenciais no control plane, KB fora do Git
type: decision
status: accepted
supersedes_partially: 2026-09-16-arquitetura-da-beta.md
tags:
  - template
  - architecture
  - beta
  - self-service
  - credentials
  - knowledge
---

# Beta self-service-first

**Data:** 2026-09-17
**Estado:** aceite
**Aprovado por:** responsável do projeto, em 2026-09-17
**Âmbito:** arquitetura do produto até à beta convidada
**Relação com decisões anteriores:** continuação de
[`2026-09-16-arquitetura-da-beta.md`](2026-09-16-arquitetura-da-beta.md), que
**supersede em parte** — pontos 12 e 14 — e **emenda** nos pontos 6, 7, 8 e 11.
A decisão de 2026-09-16 não é reescrita nem anulada: tudo o que não está listado
aqui continua em vigor tal como foi aprovado.

> **Emenda de 2026-09-17, aprovada pelo responsável do projeto na mesma data.**
> Âmbito restrito a três pontos do track S, sem reabrir arquitetura: (1) a
> instalação Shopify parte da superfície Shopify e a identidade da loja vem do
> OAuth, nunca de um domínio escrito à mão; (2) o mecanismo de cobrança da beta
> passa a estar congelado — compra one-time na Shopify reconciliada num `CREDIT`
> idempotente; (3) E1 deixa de bloquear M9 e E2 passa a principal dependência
> externa do track S. Tudo o resto desta decisão fica como foi aprovado.

> **Parcialmente superseded em 2026-09-24** por
> [`2026-09-24-launch-feature-set-v1.md`](2026-09-24-launch-feature-set-v1.md): o
> Setup Copilot V1 deixa de ser superfície de antes da beta e passa a POST-LAUNCH; o
> desenho aprovado mantém-se. O resto desta decisão continua em vigor.

## Contexto

A arquitetura da beta foi aprovada em 2026-09-16 como **beta assistida**: a
intervenção manual em registo Microsoft, ligação Shopify, credenciais, criação da
loja no host e ativação era aceitável e não bloqueava a validação.

A decisão de produto mudou: **a primeira beta é self-service-first.** O lojista
percorre o caminho do convite até modo funcional sem que o operador toque em
código, servidor, `.env`, base de dados, PowerShell ou commits por loja.

Antes de tocar nos documentos canónicos foi feita uma review técnica contra o
código real, com o estado verificado em `main` @ `403c496`. A review confirmou que
o happy path self-service é alcançável **sem reescrever nada do que está
congelado**, e identificou exatamente onde a arquitetura aprovada era incompatível
com o objetivo.

## Decisão

1. **Self-service-first com human fallback** substitui a beta assistida. O teste
   de conformidade é operacional: se um passo do wizard precisa de nós para
   avançar, não é happy path. Um passo que falha e mostra um erro acionável
   continua a ser happy path; um passo que fica à espera de nós não é.
2. **Provisionamento automático de lojas** por um agente de host,
   `provisionador.py`, distinto do `sincronizar.py` (que é por loja), autenticado
   por `HOST_TOKEN`, com claim atómico server-side. Um host nunca escolhe uma loja;
   uma loja nunca nomeia um host.
3. **A ponte entre o intake e a conta passa a ser o claim**, não a importação
   manual. `criar_loja.py --importar` sai do caminho normal e passa a ferramenta
   de operação e recuperação.
4. **Microsoft passa a delegated OAuth** (authorization code + `offline_access`),
   com a distinção **permission-level reach vs application-level pinning**
   documentada como regra de honestidade normativa.
5. **Shopify passa a uma app única de public distribution**, com o adaptador
   migrado para **GraphQL Admin API** como pré-requisito. A instalação parte da
   superfície Shopify e a shop é a que o OAuth autentica — **o lojista nunca
   escreve o domínio `myshopify.com`** no fluxo normal (emenda de 2026-09-17).
6. **As credenciais OAuth passam a viver no control plane**, cifradas com envelope
   encryption; o host recebe apenas access tokens de curta duração, em memória.
7. **`lojas/<loja>/` sai do Git.** A publicação de conhecimento passa a ser por
   **versão completa imutável com switch atómico de ponteiro `ATUAL`**, executada
   por comando, com o **lojista** como humano aprovador.
8. **A beta tem um modelo económico explícito**: MRA fornece a IA, com metering
   sobre o que já é medido, ledger de crédito append-only, lease, reserva local
   atómica e enforcement. A origem do evento `CREDIT` fica congelada na emenda de
   2026-09-17: compra one-time na Shopify, confirmada autoritativamente pela MRA.
9. **Nenhum architecture blocker subsiste.** O que resta são dependências externas
   e de execução, nomeadas e distintas de perguntas de desenho por responder.

O documento canónico é
[`docs/architecture/BETA-ARCHITECTURE.md`](../architecture/BETA-ARCHITECTURE.md),
atualizado na mesma alteração que este registo. Este registo não o duplica: nomeia
as decisões e aponta para lá.

## Razões objetivas

Cada mudança é forçada por uma contradição verificada, não por preferência.

| # | Decisão anterior | Contradição objetiva | Substituição |
|---|---|---|---|
| A | «beta assistida, não self-service» (ponto 14) | A decisão de produto mudou | Self-service-first com human fallback |
| B | «a APP D1 nunca recebe o valor de uma credencial» (ponto 12) | Um callback OAuth entrega o token ao Worker, **por definição**. Não há forma de o contornar | APP D1 guarda ciphertext com envelope encryption; o valor em claro nunca volta ao browser nem é escrito em disco no host |
| C | Microsoft com permissões de aplicação | O único mecanismo que impede `Mail.ReadWrite` de aplicação de ler todas as caixas do inquilino é um `New-ApplicationAccessPolicy` corrido em PowerShell no tenant do cliente, fora do produto. Não existe caminho self-service para esse passo | Delegated authorization code + `offline_access`, com alcance restrito por construção |
| D | Shopify com `client_credentials` | Esse grant só funciona quando a app e a loja pertencem à mesma organização Shopify — o caso da primeira loja, nunca o de um lojista novo. Custom distribution resolve o grant mas é **uma app por loja**, O(n) | Authorization code grant numa **app única de public distribution**, com listagem restrita a link direto |
| D2 | Adaptador Shopify em REST | Regra oficial: desde 2025-04-01 todas as apps públicas novas têm de ser construídas exclusivamente com o GraphQL Admin API | Migrar as três chamadas de rede de `comercio/shopify.py`. Deixa de ser dívida diferida e passa a pré-requisito |
| E | «KB ativa em Git, com commit humano» | `deploy/enviar.sh` envia `git archive`: publicar conhecimento de uma loja é um commit e um deploy do produto. Mantém um developer no caminho crítico de cada publicação de cada loja, e faz a KB do cliente A viajar no mesmo artefacto que o código | `lojas/<loja>/` sai do Git; publicação por versão completa imutável com switch atómico de ponteiro |
| F | «importação manual `criar_loja.py --importar`» como ponte (ponto 8) | É intervenção operacional no happy path | Claim + wizard geram a desired config; o provisionador aplica-a pelo mesmo pipeline autorizado |
| G | Gatilho «segredos locais → vault quando self-service entrar no âmbito» | O gatilho disparou | Corretor de credenciais, agora |

Três afirmações da primeira versão da review estavam erradas ou excessivas e foram
corrigidas antes desta aprovação, o que vale a pena registar para ninguém as
repropor como se fossem novidade:

- custom distribution **não** era self-service: é O(n) apps criadas por nós;
- `os.replace` ficheiro a ficheiro **não** é atomicidade do conjunto;
- uma sonda negativa contra *uma* segunda caixa **não** prova que as restantes
  sejam inalcançáveis.

## O que muda

| Área | Antes | Agora |
|---|---|---|
| Registo Microsoft e consentimento | nosso | do lojista, por OAuth delegado |
| Ligação Shopify | nossa | do lojista, instalando a app pública a partir da superfície Shopify; a shop vem autenticada pelo OAuth |
| Credenciais | no `.env` do host, configuradas por nós | no control plane, cifradas; o host recebe access tokens de curta duração |
| Criação da loja no host | nossa | `provisionador.py`, automática |
| Ponte intake → conta | `criar_loja.py --importar` | claim one-time ligado ao email convidado |
| Publicação de conhecimento | commit humano de um developer + deploy | comando `publicar`, ato humano **do lojista**, execução determinística |
| Ativação | pedida no dashboard, executada por nós | pedida e executada com gates derivados de estado real |
| Autenticação da beta | Access como lista de convidados | Access `Include: Everyone` + OTP, como verificador de identidade |
| Plano de agente | implícito | `agente.<dominio>`, separado do dashboard, sem Access, só bearer |
| Adaptador Shopify | REST Admin API | GraphQL Admin API |
| Utilização de IA | medida, sem consequência | medida, com crédito, lease e enforcement |
| Vocabulário de regimes no documento | `human` / `simulation` / `draft` | `ensaio` / `producao` + `DRY_RUN`, que é o que o runtime tem |

## O que permanece

Confirmado contra o código; nada disto se toca:

- o runtime Python e a sua divisão em camadas: `passagem.py`, `nucleo/*`,
  `correio/*`, `comercio/*`, `ia/*`;
- `nucleo/protocolos.py` — `Correio`, `Comercio`, `Modelo`. A mudança de
  autenticação **não** altera a superfície dos protocolos;
- control plane separado, React + TypeScript + Vite, Workers com Static Assets,
  APP D1 distinta da INTAKE D1;
- **comunicação só outbound do host**; nenhuma API inbound, nenhuma porta nova.
  Os dois agentes são *pull*;
- a tabela `commands`, os estados `pending → running → succeeded | failed |
  expired`, e o execution ledger local;
- desired vs effective, com `desired_revision` e a semântica `STALE` /
  `ALREADY_APPLIED` / aplicar;
- `admissao/campos.py` como definição canónica dos campos, com projeção sob teste
  de paridade obrigatório;
- `estado/<loja>/descoberta.db` como source of truth dos Knowledge Candidates;
- `estado/<loja>/assistente.db` como estado operacional por loja;
- `admissao/gerar.py` como único escritor dos artefactos da loja, com todas as
  guardas e o sha256 de posse;
- `admissao/ativacao.py` derivado e read-only, como motor dos gates;
- replay como gate, learning loop, minimização de PII, corpos de email fora da D1;
- **a ausência de `Mail.Send`** e o **Shopify apenas em leitura**;
- isolamento por loja, e a exigência de testes de isolamento;
- `frota.py` como ferramenta de operação, fora do produto.

A decisão de [alojamento híbrido](2026-09-10-alojamento-hibrido.md) mantém-se em
vigor, sem alteração. A decisão de
[Knowledge Discovery V1](2026-09-16-knowledge-discovery-v1.md) mantém-se em vigor;
o que muda não é a camada de candidatos, é o mecanismo de publicação a jusante
dela.

## Modelo económico da beta

| | Beta privada |
|---|---|
| Dimensão | menos de 3 lojas, cerca de 1–2 semanas, por convite |
| Entrada e setup | gratuitos |
| Mensalidade | nenhuma |
| Único custo do tester | a utilização de IA necessária para a automação funcionar |
| Chaves de IA | da MRA; o lojista não fornece nem gere chave nenhuma |
| BYOK | fora do happy path |

**Nenhum preço, quantidade ou limiar comercial é congelado por esta decisão.**

Mecanismo aprovado:

- **medição** reutiliza o que já existe — a tabela `consumo` e `nucleo/custo.py`.
  Duas adições mínimas: uma coluna `reserva_id` e a garantia de que
  `registar_consumo()` é chamado sempre que há gasto;
- **crédito** vive na APP D1, num `usage_ledger` **append-only** com eventos
  `CREDIT`, `RESERVE`, `SETTLE`, `RELEASE` e `ADJUSTMENT`. O saldo reconstrói-se
  por soma, nunca por um campo guardado;
- **origem do `CREDIT`** (emenda de 2026-09-17), mecanismo preferido e congelado
  para a beta: dashboard MRA → «Adicionar utilização» → `appPurchaseOneTimeCreate`
  → `confirmationUrl` da Shopify → aprovação do lojista → `returnUrl` da MRA
  inicia a reconciliação → a MRA confirma autoritativamente `status == ACTIVE`
  → `CREDIT` idempotente, deduplicado pelo `gid` da compra → o runtime pode
  consumir. **O redirect nunca é prova suficiente de pagamento.** O webhook
  `APP_PURCHASES_ONE_TIME_UPDATE` é a segunda via e converge na **mesma** operação
  idempotente. `DECLINED` e `EXPIRED` **não** criam `CREDIT`. Reembolso ou
  correção é um `ADJUSTMENT` auditado pelo ledger já definido — sem domínio
  financeiro novo. O lançamento por operador fica como fallback auditado;
- **enforcement** em dois níveis: lease emitida pelo control plane, reserva local
  atómica no runtime sob `BEGIN IMMEDIATE`, com teto verdadeiro e devolução do
  excesso. Sem lease, não há chamada paga;
- **crédito esgotado** produz `sem-orcamento`: não escreve em `processados`, não
  avança o cursor, não toca na caixa do lojista, não dispara o alerta de avaria da
  API, e põe a saúde em `degradada` com estado `usage_budget_exhausted`. A
  recuperação é lançar `CREDIT` — sem passo manual no host.

> **CUSTO REAL DO FORNECEDOR ≠ CRÉDITO/UTILIZAÇÃO COMERCIAL DA LOJA.** Na beta a
> tarifa é 1:1, e isso é uma tarifa, não uma identidade. Cada liquidação grava
> `custo_fornecedor`, `custo_comercial` e `tarifa_id`.

Ao lojista fala-se de **Utilização de IA · Crédito · Utilizado · Restante**. Nunca
«tokens» na vista principal.

**A MRA não constrói um domínio financeiro.** A separação é obrigatória:

| Quem | Faz |
|---|---|
| **Shopify Billing** | Processa a cobrança ao lojista |
| **MRA** | Produto, ledger, orçamento e enforcement |
| **Anthropic / OpenAI / outro** | Provider de IA, contratado e gerido pela MRA |

**A Shopify nunca fornece nem financia a IA.** Metering, crédito e enforcement são
controlo operacional e são **obrigatórios antes de clientes reais**. Planos,
subscrições, faturas e cobrança automática pela MRA continuam fora da beta.

**Pós-beta: o billing final não se congela.** Fica registada apenas como direção
possível — subscrição para o plano mensal e one-time purchase para top-ups
adicionais. Não se implementa nem se desenha agora.

## Target Shopify

**Congelado, e não depende de nenhuma resposta da Shopify:** uma app única de
public distribution, O(1), instalada e autorizada pelo próprio lojista, com o
adaptador em GraphQL Admin API e token offline expirável com refresh no control
plane.

| # | Requisito | Dono |
|---|---|---|
| R1 | Adaptador em GraphQL Admin API (três chamadas; o Protocol `Comercio` não muda) | **nosso** |
| R2 | App review da Shopify | externo |
| R3 | Aprovação de protected customer data nível 2 | externo |
| R4 | Modelo de cobrança — **resolvido** pela emenda de 2026-09-17: Shopify Billing, compra one-time reconciliada em `CREDIT` | **nosso** |
| R5 | Webhooks de conformidade e política de privacidade publicada | **nosso** |
| R6 | Autenticação por OAuth antes de qualquer outro passo | já é o desenho |

Scopes: `read_orders`, e mais nada.

**Veículo por fase:** app de custom distribution **apenas** em lojas nossas e de
desenvolvimento, para construir e testar R1 e R5 antes da submissão; app de public
distribution para a beta convidada. O fluxo OAuth, os scopes, o callback, a cifra
e o corretor são idênticos nos dois — só muda o par de credenciais da app e quem
pode instalar.

> **Regra:** nenhum lojista da beta é onboarded numa app de custom distribution.
> Se a aprovação não chegar a tempo, a beta espera, ou corre sem Shopify. O
> fallback morre no dia em que a app pública for instalável por uma loja fora da
> nossa organização.

**Uma mudança de modelo de cobrança não contamina a arquitetura.** O ledger de
crédito é lógica de produto e recebe crédito por eventos `CREDIT`. Na beta a
origem é a compra one-time na Shopify, confirmada pela MRA; amanhã pode ser uma
subscrição. Muda a origem de um evento, e mais nada. É isto que impede a Shopify
de ditar o modelo comercial do MRA.

## Credenciais

> **O control plane é a autoridade de credenciais. O host recebe material de curta
> duração e não escreve credenciais de cliente em disco.**

- envelope encryption: DEK por loja, `aad = store_id`, KEK versionada nos Workers
  Secrets. Uma linha copiada da loja A para a loja B **não desencripta**;
- o refresh é feito pelo control plane, com o client secret da plataforma — há um
  **único escritor**, e portanto não há split-brain sobre qual é o token atual;
- entrega ao runtime por `GET /v1/credenciais` no plano de agente, com a loja
  derivada do token e `Cache-Control: no-store`;
- valores nunca entram em logs, no `audit_log`, em `commands.payload` nem no
  contexto do Copilot — cada um com um teste que falha se entrarem;
- revogar é apagar o ciphertext: passa a ser instantâneo e central;
- **perder a KEK obriga a religar as integrações.** Consequência aceite e
  documentada.

`ENV_FILE` continua a existir e continua a isolar lojas; passa a ter apenas
configuração operacional e o agent token, e deixa de ter `GRAPH_CLIENT_SECRET`,
`SHOPIFY_CLIENT_SECRET` e `ANTHROPIC_API_KEY`. A chave de IA passa a ser da
plataforma, num ficheiro de ambiente do host injetado pelas units.

### Isolamento de caixa — a regra de honestidade

Aprovada como norma de produto, não apenas como nota técnica:

> **Application-level pinning não é tenant-level permission isolation.** O produto
> não pode afirmar «a aplicação não consegue ler mais nenhuma caixa» quando o que
> é verdade é «a aplicação nunca pede mais nenhuma caixa».

Consequências: a escolha de scope é a alavanca de isolamento e é self-service
(`Mail.ReadWrite` sem `.Shared` sempre que a caixa for a da conta ligada); a claim
`scp` é verificada em cada passagem, com hard stop; a sonda de segunda caixa
deixa de ser prova de isolamento e passa a detetor de regressão do pinning, com
resultado «não aplicável» quando não puder significar nada. O fallback empresarial
com RBAC do Exchange fica disponível **a pedido**, assistido, nunca no happy path.

## Publicação da KB

> **HUMAN APPROVAL ≠ MANUAL OPERATOR EXECUTION.** A decisão de publicar continua
> humana. O humano passa a ser o lojista. A execução passa a ser determinística,
> sem developer.

- `lojas/<loja>/` sai do Git; Git mantém o molde `lojas/exemplo` e a fixture
  `lojas/prova`;
- publicação por **versão completa imutável** em `lojas/<loja>/versoes/<N>/`, com
  `MANIFESTO.json` (sha256 por ficheiro, autor, carimbo, candidatos incluídos), e
  **um único** `os.replace` do ponteiro `ATUAL`;
- as guardas do gerador correm sobre a versão completa **em staging**, antes do
  switch. Isto fortalece `provar_prompt`, que passa a montar o prompt real a
  partir da versão exata que vai entrar em produção;
- crash antes do switch → versão antiga ativa; crash depois → versão nova
  completa. Sem lock, porque a publicação nunca mexe na versão ativa;
- rollback é **publicação nova auditada** a partir do snapshot, nunca um recuo do
  ponteiro;
- o SoT do conhecimento ativo passa a ser a versão resolvida por `ATUAL` no host;
  a APP D1 `knowledge_versions` é o arquivo append-only do histórico e a fonte do
  rollback;
- o sha256 de posse e o estado `editado` continuam a impedir que uma edição manual
  seja apagada.

Continua proibido: `crawler → KB ativa`, `IA → auto publish`,
`texto livre → prompt`.

## Self-service

O percurso aprovado, de ponta a ponta:

```
convite → Access (OTP) → claim one-time → store + membership owner
  → wizard 1 Loja → desired rev.1 → provisioning job → provisionador.py
  → wizard 2 Email (OAuth delegado) → wizard 3 Shopify (app pública)
  → wizard 4 Conhecimento → wizard 5 Testar (replay) → Publicar
  → wizard 6 Ativar → ensaio seco → produção
```

Durante este percurso: **zero SSH, zero PowerShell, zero edição de `.env`, zero
edição de base de dados, zero commits, zero criação manual de loja, zero cópia
manual de segredos.**

Superfícies novas aprovadas: **wizard de seis passos** com estado sempre derivado
e nunca gravado como flag; **ajuda contextual versionada** com teste de paridade e
`last_verified` obrigatório; **Setup Copilot V1**, camada de explicação sem write
tools, com contexto por lista fechada e ações apenas por id validado; **Support
Bundle** com lista de campos fechada, sem segredos e sem PII desnecessária.

**Ativação self-service** usa os regimes reais — `ensaio` / `producao` mais
`DRY_RUN` — numa escada de quatro estados, com gates derivados de estado real.

**Recuperação sem editar a base à mão é requisito, não aspiração.**

### Esta aprovação NÃO autoriza

- envio autónomo generalizado — a ausência de `Mail.Send` mantém-se, e passa a ser
  verificada em runtime pela claim `scp`;
- publicação automática de conhecimento — nenhuma publicação é automática, mesmo
  com gate verde;
- aprovação automática de políticas ou alteração de limiares críticos;
- migração da KB para formato estruturado;
- BYOK, planos, subscrições, faturação própria da MRA ou registo aberto — a
  compra one-time na Shopify reconciliada em `CREDIT` é o **único** mecanismo de
  cobrança autorizado na beta;
- congelar preços, quantidades ou limiares comerciais;
- escrever no host de provisionamento antes de a auditoria a `/opt/assistente`
  fechar (E4);
- os non-goals listados na secção 15 do documento canónico.

## Opções rejeitadas

Com o motivo, para ninguém as repropor.

| Rejeitada | Motivo |
|---|---|
| Permissões de aplicação Microsoft como happy path | O scoping obriga a PowerShell no tenant do cliente. Fica como **fallback empresarial, a pedido** |
| Shopify custom distribution como veículo da beta | Uma app por lojista, O(n). Fica como **veículo de desenvolvimento e piloto** |
| Refresh token entregue e guardado no host | Rotação replicada em dois sítios; raio de explosão durável num host comprometido |
| Git como SoT da KB por loja | Põe um developer no caminho crítico de cada publicação de cada loja |
| Publicação com `os.replace` ficheiro a ficheiro e lock | Não é atomicidade do conjunto e não sobrevive a crash |
| Sonda de segunda caixa como prova de isolamento de permissões | Prova apenas uma caixa; não diz nada sobre as restantes |
| Consultar o control plane antes de cada chamada de IA | Tornaria o runtime lento e frágil, e tiraria autonomia a um desenho outbound e oneshot |
| `ver saldo → chamar → descontar` | Duas chamadas simultâneas gastariam o mesmo saldo |
| Guardar `saldo` como campo | Estado mutável sem história; o ledger append-only reconstrói por soma |
| Pôr o Access à frente do plano de agente | Um agente não tem browser e não faz OTP; partiria os dois agentes |
| Adiar o track S para depois de M8 | É a forma mais provável de atrasar a beta sem que nenhuma tarefa de engenharia esteja atrasada |

## Dependências externas

**Architecture blockers: nenhum.** Todas as perguntas de desenho estão respondidas.
O que resta são dependências externas e de execução — desenho fechado à espera de
um terceiro, de uma configuração ou de uma ação humana pontual.

| # | Dependência | Bloqueia | Natureza |
|---|---|---|---|
| E1 | Shopify R4 — exceção de cobrança fora da plataforma | **nada** | Externa + comercial. **Deixou de bloquear M9** (emenda de 2026-09-17): a beta cobra pelo Shopify Billing. A conversa com o Partner Support continua em paralelo, como oportunidade futura |
| E2 | Shopify R2/R3 — app review e protected customer data nível 2 | **M9** | Externa. **Principal dependência externa do track S**; corre em tempo de terceiros, arranca já |
| E3 | Hostnames e organização Cloudflare Zero Trust (`app.<dominio>`, `agente.<dominio>`) | M1, M2 | Execução; só o responsável do projeto decide |
| E4 | Host de provisionamento e auditoria pendente a `/opt/assistente` | M2 | Execução. **A auditoria fecha antes de o provisionador escrever no host** |
| E5 | Crédito inicial — primeira compra one-time do lojista reconciliada em `CREDIT` | primeira chamada de IA real | Self-service na dashboard (emenda de 2026-09-17); lançamento por operador como fallback auditado |

## Consequências

- O `ROADMAP.md` passa a **Beta Self-Service-First**, com o caminho crítico
  `M0 → M1 → M2 → M4 → M5 → M6 → M8 → M9` e o **track S** a correr em paralelo
  desde o início;
- **M2 é o bottleneck de engenharia** — é o primeiro código que não existe de todo;
- **M3 é o de maior risco técnico**, por depender de terceiros, e deve arrancar
  cedo em paralelo mesmo não estando no caminho crítico;
- a migração do adaptador Shopify para GraphQL entra na beta (M3) e sai do âmbito
  da Fase 6;
- o self-service de credenciais sai da Fase 9 e entra na beta;
- dois gatilhos de migração da secção 14 do documento canónico ficam marcados como
  **disparados**: «segredos locais → vault/control plane» e «beta assistida →
  onboarding self-service»;
- surge um gatilho novo, «crédito lançado à mão → cobrança integrada», **já
  disparado e resolvido** pela emenda de 2026-09-17;
- a decisão de 2026-09-16 recebe uma linha de superseded parcial, e mais nada.

## Revisitar quando

- A app pública Shopify for aprovada — remove o fallback de custom distribution no
  mesmo dia;
- E1 for respondida, em qualquer sentido: a arquitetura não muda, e a beta já não
  espera por ela, mas a economia pós-beta pode mudar;
- A auditoria a `/opt/assistente` fechar — desbloqueia M2 e o provisionamento real;
- O primeiro tenant real exigir admin consent de uma forma que o wizard não
  resolva;
- A beta convidada produzir evidência que contradiga uma das decisões acima;
- Um dos gatilhos de migração da secção 14 do documento canónico se manifestar;
- Um non-goal se tornar um blocker comprovado — o que exige decisão nova,
  explícita, que esta não cobre.
