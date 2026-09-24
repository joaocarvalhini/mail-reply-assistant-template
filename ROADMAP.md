---
type: roadmap
project: Mail Reply Assistant
status: active
updated: 2026-09-24
current_stage: "Beta Self-Service-First — arquitetura confirmada, execução a começar"
tags:
  - mail-reply-assistant
  - roadmap
  - product
  - business
  - self-service
---

# Mail Reply Assistant — Roadmap Global

> [!abstract] Visão
> Construir uma das melhores automações de atendimento por email para lojas e-commerce, capaz de reduzir trabalho operacional sem retirar controlo às equipas, adaptar-se à operação de cada loja e evoluir para diferentes fornecedores, plataformas, idiomas e mercados.
>
> O objetivo não é apenas automatizar respostas. É construir um sistema de operações de atendimento por email que consiga crescer com cada loja e, ao mesmo tempo, tornar-se um negócio rentável e escalável.

---

# Estado atual

> [!success] Onde estamos
> A fundação técnica, multi-loja, onboarding V1 e ativação end-to-end já existem.
>
> Existe pelo menos uma implementação real em produção, que está a servir também como fonte de aprendizagem.
>
> O Website V2 chegou a produção.
>
> Estamos agora dentro da macrofase **Go-to-Market / Validação Comercial**.
>
> O Website V3 fechou a Fase 1 — Creative Exploration + Creative Direction (commit `8aa8175`): a decisão criativa é **Personalização Operacional**. A próxima frente do website é a Fase 2 — Protótipo de Direção, ainda não iniciada.
>
> A **arquitetura da beta** está congelada desde 2026-09-16 e foi **emendada para self-service-first em 2026-09-17**. A fonte de verdade é [`docs/architecture/BETA-ARCHITECTURE.md`](docs/architecture/BETA-ARCHITECTURE.md), com registo em [`docs/decisoes/2026-09-16-arquitetura-da-beta.md`](docs/decisoes/2026-09-16-arquitetura-da-beta.md) e em [`docs/decisoes/2026-09-17-beta-self-service-first.md`](docs/decisoes/2026-09-17-beta-self-service-first.md), que a supersede em parte. É esse documento que manda em qualquer tarefa de dashboard, control plane, provisionamento, integrações, credenciais, knowledge, replay, learning loop ou utilização de IA.
>
> **A beta deixou de ser assistida.** O lojista percorre o caminho do convite até modo funcional sem que o operador toque em código, servidor, `.env`, base de dados, PowerShell ou commits por loja. O suporte humano existe para erro e exceção, nunca como passo do caminho normal.
>
> O **âmbito do primeiro lançamento público** foi decidido a 2026-09-24 no [Launch Feature Set V1](docs/decisoes/2026-09-24-launch-feature-set-v1.md): beta pública limitada, com entrada por convite ou lista de espera (não é registo aberto); self-service depois de entrar; Microsoft 365 / Outlook + Shopify. O website representa o produto nesse estado, e cada claim só vai para o site público quando o gate técnico da capacidade fechar com evidência.
>
> A **Knowledge Discovery M1** está concluída **e integrada em `main`** (`403c496`). O blocker administrativo que a macro de Discovery tinha deixou de existir.
>
> O próximo grande teste do produto não é apenas técnico: é conseguir levar um **segundo cliente real** do início ao fim e medir quanto do processo é verdadeiramente repetível.

---

# Fase 0 — Fundação técnica

**Estado: ✅ CONCLUÍDA**

Objetivo: criar uma base suficientemente modular para não construir uma automação diferente do zero para cada cliente.

### Entregue

- [x] Núcleo separado de adaptadores externos.
- [x] Contratos/protocolos entre componentes.
- [x] Triagem.
- [x] Construção de contexto.
- [x] Base de conhecimento/regras.
- [x] Geração de rascunhos.
- [x] Registo e estado.
- [x] Tratamento de anexos.
- [x] Integração Microsoft 365 / Outlook.
- [x] Integração Shopify em leitura.
- [x] Testes automatizados.
- [x] Arquitetura preparada para separar fornecedor de email do núcleo do produto.

### Resultado

Existe um produto técnico reutilizável, e não apenas o projeto específico da primeira loja.

---

# Fase 1 — Multi-loja e isolamento

**Estado: ✅ CONCLUÍDA**

Objetivo: conseguir operar lojas diferentes sem misturar configuração ou estado.

### Entregue

- [x] Configuração por loja.
- [x] Estado separado por loja.
- [x] Operação de várias lojas.
- [x] Isolamento da informação operacional.
- [x] Estrutura que permite continuar a evoluir para uma plataforma mais centralizada.

### Nota

SQLite/configuração por loja continua a ser uma etapa de transição e não necessariamente a arquitetura final de escala.

---

# Fase 2 — Onboarding e ativação repetível

**Estado: ✅ V1 CONCLUÍDA**

Objetivo: transformar uma nova loja numa implementação operacional através de um processo repetível.

### Entregue

- [x] Onboarding V1.
- [x] Formulário estruturado.
- [x] Recolha de políticas e regras.
- [x] Importação do onboarding.
- [x] Ficha/configuração da loja.
- [x] Preview.
- [x] Ativação end-to-end.
- [x] Modo de ensaio antes de produção.
- [x] Validação partilhada browser/backend.
- [x] Hardening de validação.
- [x] Intake público com Cloudflare Pages Functions + D1.

### Ainda pode evoluir

- [ ] Recolha segura de documentos/materiais.
- [ ] Decidir política definitiva para submissões públicas incompletas.

**O onboarding self-service deixou de ser aspiração.** Desde 2026-09-17 é trabalho
datado e atribuído, nas macros M1–M3 da beta: claim do convite, wizard de seis
passos, provisionamento automático da loja no host e integrações ligadas pelo
próprio lojista. A autonomia do cliente durante o onboarding e a experiência das
integrações deixam de estar aqui como «pode evoluir» e passam a ser âmbito da beta
— ver [`BETA-ARCHITECTURE.md`](docs/architecture/BETA-ARCHITECTURE.md), secções 7,
11 e 12.

---

# Fase 3 — Produção real e Learning from Operations

**Estado: 🔄 CONTÍNUA**

Objetivo: aprender com operações reais em vez de desenhar o produto apenas a partir de hipóteses.

## Primeira implementação real

A primeira loja em produção é utilizada como fonte de:

- comportamento real dos clientes;
- padrões de escalação;
- falhas;
- alterações feitas pelos humanos;
- gaps da base de conhecimento;
- consumo de IA;
- eficácia dos rascunhos;
- oportunidades genéricas para melhorar o produto.

### Já resultou em melhorias

- [x] Hardening de respostas/schema.
- [x] Melhor tratamento de seguimentos de casos anteriormente escalados.
- [x] Investigação de compromissos pendentes.
- [x] Análise de falsos escalamentos.
- [x] Identificação de gaps comerciais na KB.
- [x] Métricas reais para começar a avaliar valor do produto.

### Princípio

Melhorias específicas de uma loja só entram no template global quando existe uma **mecânica genérica reutilizável** por outras lojas.

Esta fase nunca desaparece completamente: produção deve continuar a alimentar evolução do produto.

---

# Fase 4 — Go-to-Market e validação comercial

**Estado: 🟡 ATUAL**

Objetivo: aprender a **explicar, vender, implementar e cobrar** o produto tão bem quanto sabemos construí-lo.

Esta macrofase inclui várias frentes.

---

## 4.1 Website e identidade

### Website V2

**Estado: ✅ CONCLUÍDO / PRODUÇÃO**

- [x] Posicionamento melhorado.
- [x] Controlo humano.
- [x] Prova inicial real.
- [x] Implementação explicada.
- [x] Modelo comercial preliminar.
- [x] QA visual/browser.

O V2 revelou uma nova conclusão:

> tecnicamente estava sólido, mas visualmente continuava demasiado próximo da linguagem genérica de websites de IA.

---

## 4.2 Website V3 / Brand System

**Estado: 🟡 EM CURSO**

### Fase 0 — Master Brand/Product Brief

- [x] Brief criado.
- [x] Claims Matrix.
- [x] Problema comercial definido.
- [x] Personalização por loja definida como core.
- [x] IA definida como tecnologia, não categoria.
- [x] Regras anti-AI-slop.
- [x] Roadmap separado de capacidades atuais.

### Fase 1 — Creative Exploration + Creative Direction

**Estado: ✅ CONCLUÍDA**

- [x] Codex Extra High — 3 direções criativas independentes (Avesso, Molde, Passagem).
- [x] Kimi Max — 3 direções criativas independentes (Antes da Resposta, A Ficha, O Balcão).
- [x] Comparação das 6 direções.
- [x] Decisão criativa aprovada: **Personalização Operacional**.
- [x] Creative Direction formalizada em `docs/website-v3/CREATIVE-DIRECTION.md`.

Commit de fecho: `8aa8175` — `docs: define Website V3 creative direction`.

Princípio aprovado:

> A operação específica da loja determina como o sistema prepara o trabalho.

Signature Experience:

> A mesma pergunta. Três operações diferentes.

### Fase 2 — Protótipo de Direção

**Estado: ⏭ PRÓXIMA / ainda não iniciada**

Scope previsto (protótipo limitado para validação visual da direção):

- [ ] Header.
- [ ] Hero.
- [ ] Primeira transição.
- [ ] Início da Signature Experience.
- [ ] Desktop.
- [ ] Mobile.
- [ ] Reduced-motion.
- [ ] Avaliação no browser.

### Depois

- [ ] Brand System / Design Foundation.
- [ ] Problem + Personalization.
- [ ] Product Journey / Motion.
- [ ] Proof + Implementation.
- [ ] Commercial + Security + CTA.
- [ ] AI-Slop Audit.
- [ ] Browser / responsive QA.
- [ ] Deploy Website V3 — só com claims PUBLICATION READY (publication gate do [Launch Feature Set V1](docs/decisoes/2026-09-24-launch-feature-set-v1.md)).

---

## 4.3 Oferta comercial e pricing

**Estado: 🟡 EM DEFINIÇÃO**

Direção atual:

- implementação/configuração inicial;
- mensalidade de operação e acompanhamento;
- possível componente variável de utilização de IA.

### Falta fechar

- [ ] Pricing real.
- [ ] O que está incluído na mensalidade.
- [ ] Política de manutenção.
- [ ] Alterações de âmbito.
- [ ] Trial / primeiros dias de utilização, se fizer sentido.

Não congelar preços antes de termos mais dados de implementações reais.

### Já fechado para a beta

O modelo económico **da beta** está decidido e registado em
[`2026-09-17-beta-self-service-first.md`](docs/decisoes/2026-09-17-beta-self-service-first.md):
entrada e setup gratuitos, sem mensalidade, e o único custo do tester é a
utilização de IA. A MRA fornece a chave; o lojista não gere chave nenhuma. Ao
lojista fala-se de **Utilização de IA · Crédito · Utilizado · Restante**, nunca de
tokens. Isto resolve, para a beta, o «modelo de consumo de IA», os «limites e
alertas» e o «como explicar consumo». **Nenhum preço concreto foi congelado.**

### Cobrança Shopify (R4) — resolvido

> [!success] Mecanismo congelado; já não bloqueia a beta convidada
> A Shopify exige que apps publicadas na App Store usem uma solução de cobrança da
> Shopify. **A beta adota o Shopify Billing**, e o mecanismo preferido está
> congelado: dashboard MRA → «Adicionar utilização» → `appPurchaseOneTimeCreate`
> → `confirmationUrl` da Shopify → aprovação do lojista → `returnUrl` da MRA inicia
> a reconciliação → a MRA confirma autoritativamente `status == ACTIVE` → `CREDIT`
> idempotente no `usage_ledger`, deduplicado pelo `gid` da compra.
>
> **O redirect nunca é prova suficiente de pagamento.** O webhook
> `APP_PURCHASES_ONE_TIME_UPDATE` é a segunda via e converge na mesma operação
> idempotente. `DECLINED` e `EXPIRED` não criam `CREDIT`; reembolso ou correção é
> um `ADJUSTMENT` auditado pelo ledger já definido.
>
> **Separação obrigatória:** o Shopify Billing processa a cobrança ao lojista; a
> MRA é produto, ledger, orçamento e enforcement; o provider de IA é contratado e
> gerido pela MRA. **A Shopify nunca fornece nem financia a IA.**
>
> Por isso **E1 — a exceção de cobrança fora da plataforma — deixa de bloquear
> M9**. A conversa com o Partner Support continua em paralelo, como oportunidade
> futura. Detalhe em [`BETA-ARCHITECTURE.md`](docs/architecture/BETA-ARCHITECTURE.md)
> secção 3.19 e na [decisão de 2026-09-17](docs/decisoes/2026-09-17-beta-self-service-first.md).
>
> **Pós-beta não se congela.** Apenas como direção possível: subscrição para o
> plano mensal e one-time purchase para top-ups adicionais.

### Launch

O pricing do Launch **não está decidido** ([Launch Feature Set V1](docs/decisoes/2026-09-24-launch-feature-set-v1.md), F).
Não há tabela de preços, e o modelo da beta privada não se estende ao Launch nem se
torna promessa pública sem decisão humana posterior. As claims de preço ficam
bloqueadas pelo publication gate.

---

## 4.4 Segundo cliente real

**Estado: ⏭ PRÓXIMO GRANDE GATE**

Objetivo: verificar se o produto é realmente reutilizável fora da primeira loja.

Medir:

- tempo até ativação;
- trabalho manual necessário;
- percentagem do template reutilizada;
- alterações específicas;
- dificuldade das integrações;
- esforço de onboarding;
- esforço de manutenção;
- qualidade inicial;
- consumo/custo;
- problemas que não apareceram na primeira loja.

### Gate

> Não assumir que temos um produto repetível apenas porque funciona muito bem numa loja.

O segundo cliente é uma das validações mais importantes antes de acelerar aquisição.

---

## 4.5 Knowledge Discovery / Automated KB Setup V1

**Estado: 🟡 APROVADA — M0 (governance/decision record) e M1 (fundação de
candidatos + persistência + revisão) concluídas **e integradas em `main`**
(`403c496`); M2 (descoberta a partir do website: seleção KD-2, texto KD-3,
extração KD-4) concluída na branch `feat/knowledge-discovery-v1`, pendente
de integração em `main`**

Objetivo: reduzir o trabalho manual da admissão usando extração automática
assistida para gerar **candidatos a conhecimento**, sem nunca ativar
conhecimento descoberto sem revisão e aprovação humana.

Decisão aprovada pelo responsável do projeto em 2026-09-16, registada em
[`docs/decisoes/2026-09-16-knowledge-discovery-v1.md`](docs/decisoes/2026-09-16-knowledge-discovery-v1.md).

### Arquitetura aprovada (Opção A)

Camada paralela de **Knowledge Candidates** → revisão humana → materialização
na KB Markdown atual (`lojas/<nome>/knowledge/*.md`). O formato runtime da KB,
o prompt e a cache permanecem inalterados nesta V1. O desenho é
provider-agnostic: depende do protocolo genérico `Modelo`, não de Anthropic,
OpenAI ou outro fornecedor específico.

### V1 beta

- [x] M1 — fundação de candidatos: `descoberta/` (domínio, persistência em
      `estado/<loja>/descoberta.db`, revisão humana via
      `criar_loja.py --candidatos/--rever`). Sem rede, sem modelo, sem escrita
      na KB ativa, sem aprovação em massa. **Integrada em `main` (`403c496`),
      com `test_descoberta.py`.**
- [x] Descoberta a partir do website da loja, gerando candidatos com
      proveniência/evidência. **Concluída na branch
      `feat/knowledge-discovery-v1` (KD-2 seleção + KD-3 texto + KD-4
      extração/agregação/corridas/evidências, via `criar_loja.py
      --descobrir`), pendente de integração em `main`. Decisão:
      [`docs/decisoes/2026-09-19-knowledge-discovery-kd4.md`](docs/decisoes/2026-09-19-knowledge-discovery-kd4.md).**
- [ ] Descoberta a partir de emails históricos — apenas **opt-in** por loja.
      **POST-LAUNCH** ([Launch Feature Set V1](docs/decisoes/2026-09-24-launch-feature-set-v1.md), I):
      a descoberta de Launch usa o website e as páginas de políticas da loja.
- [ ] Revisão humana de candidatos antes de qualquer materialização
      (human-in-the-loop obrigatório).
- [ ] Readiness por categoria: candidatos alimentam a leitura de prontidão,
      nunca a KB ativa diretamente.
- [ ] Replay hooks: candidatos aprovados podem ser ensaiados sobre emails
      históricos antes da materialização.

### Explicitamente diferido / fora de âmbito nesta V1

- [ ] Self-learning.
- [ ] Publicação automática na KB.
- [ ] Alteração autónoma da KB.
- [ ] Aprendizagem automática a partir de respostas históricas.
- [ ] Aprovação automática de políticas.
- [ ] Migração da KB atual para um formato estruturado.

Lojas atuais não precisam de migração; a loja em produção não é migrada nem
alterada por esta decisão.

### Emenda de 2026-09-17

A camada de candidatos não muda. O que muda é o mecanismo a jusante dela: a
materialização deixa de ser um commit de developer e passa a ser **publicação por
versão completa imutável com switch atómico de ponteiro**, executada por comando,
com o **lojista** como humano aprovador. `lojas/<loja>/` sai do Git. A exigência de
revisão e aprovação humana mantém-se intacta — muda quem é o humano. Ver
[`BETA-ARCHITECTURE.md`](docs/architecture/BETA-ARCHITECTURE.md) §3.12.

---

# Fase 5 — Public Hardening

**Estado: ⏭ PENDENTE / antes de promoção ampla**

Objetivo: tornar os pontos públicos suficientemente robustos para receber tráfego e submissões não confiáveis.

> [!note] Absorvida pela macro M8
> Esta lista é executada dentro da macro **M8 — Hardening** da beta, ao lado dos controlos que o self-service acrescenta: testes de isolamento por membership (obrigatórios **antes da primeira loja real**, porque o Access passou a `Include: Everyone` + OTP), rate limiting do plano de agente, testes de overspend de crédito, e prova de zero leakage entre lojas. Ver [`BETA-ARCHITECTURE.md`](docs/architecture/BETA-ARCHITECTURE.md) §12.

### Pendências conhecidas

- [ ] Rate limiting.
- [ ] Turnstile / mecanismo anti-bot.
- [ ] Política para requests sem Origin.
- [ ] Proteção contra direct-script spam.
- [ ] Decisão sobre campos obrigatórios no endpoint público.
- [ ] Diferenciar import interno de onboarding vs submissão pública.
- [ ] Privacy / tratamento de dados conforme necessário.
- [ ] Notificações internas de novos leads/onboardings.
- [ ] Rever segurança antes de promoção pública maior.

---

# Fase 6 — Provider Expansion

**Estado: 🔵 PLANEADA**

Objetivo: deixar de ter Microsoft 365 / Outlook como única implementação comprovada de email.

## Nota de âmbito — Shopify GraphQL não é desta fase

A migração do adaptador Shopify de REST para o **GraphQL Admin API** **entra na
beta**, na macro M3, e não nesta fase. A razão é externa: desde 2025-04-01 todas as
apps públicas novas da Shopify têm de ser construídas exclusivamente com o GraphQL
Admin API, e a beta passa a depender de uma app de public distribution.

São três chamadas de rede em `comercio/shopify.py`. O Protocol `Comercio` e os seus
seis métodos não mudam, e a leitura-apenas mantém-se. É o requisito **R1**.

---

## Gmail / Google Workspace

**Gmail não está implementado.** O primeiro passo futuro é o Provider Readiness Assessment.

**POST-LAUNCH** ([Launch Feature Set V1](docs/decisoes/2026-09-24-launch-feature-set-v1.md), C): o primeiro Launch suporta Microsoft 365 / Outlook + Shopify. O Provider Readiness Assessment e a verificação da Google podem arrancar em paralelo, sem bloquear o Launch.

- [ ] Provider Readiness Assessment.

Avaliar:

- contrato atual do adaptador;
- pressupostos escondidos do Microsoft Graph no núcleo;
- operações mínimas necessárias a qualquer provider;
- mapping para Gmail API;
- OAuth;
- threads;
- drafts;
- labels;
- erros;
- rate limits;
- testes de contrato entre providers.

Depois:

- [ ] Gmail Adapter.
- [ ] Testes.
- [ ] E2E.
- [ ] Primeira loja Gmail.

### Princípio

A marca é provider-agnostic mesmo antes de todos os providers estarem implementados.

---

# Fase 7 — Product Intelligence

**Estado: 🔵 ROADMAP**

Objetivo: aumentar qualidade e autonomia de forma controlada.

> [!note] Nota de âmbito
> **Replay e Learning Loop, na sua versão mínima, não são desta fase: são
> must-have da beta convidada** (macros M5 e M6). O que fica aqui é a versão
> madura de cada um — UI analítica, autonomia por categoria configurável,
> calibração de confidence e histórico de diffs. Ver
> [`BETA-ARCHITECTURE.md`](docs/architecture/BETA-ARCHITECTURE.md) §8, §9 e §12.
>
> Com o [Launch Feature Set V1](docs/decisoes/2026-09-24-launch-feature-set-v1.md),
> entram no Launch o comportamento por categoria configurado pelo lojista (B1), o
> replay como gate limitado no passo «Testar» (A) e o ciclo mínimo de correções (D).
> Ficam aqui o envio autónomo por categoria (B2), que exigiria `Mail.Send` e decisão
> nova, e o backfill ou exploração livre do histórico.

## Replay / Simulation

- [ ] Reexecutar alterações sobre emails históricos.
- [ ] Comparar comportamento anterior vs novo.
- [ ] Detetar regressões antes de produção.
- [ ] Usar replay como gate para mudanças importantes.

## Autonomia por categoria

- [ ] Permitir níveis de autonomia diferentes por tipo de pedido.
- [ ] Algumas categorias podem continuar sempre humanas — **entra no Launch** (B1).
- [ ] Outras poderão evoluir para maior autonomia quando existirem dados suficientes.

## Confidence + Escalation

- [ ] Explorar mecanismos de deteção de casos duvidosos.
- [ ] Encaminhar incerteza em vez de inventar.
- [ ] Evitar transformar confidence num número decorativo sem calibração.

## Learning Loop

- [ ] Detetar alterações humanas.
- [ ] Pedir motivo.
- [ ] Extrair possível regra.
- [ ] Propor alteração.
- [ ] Aprovação humana.
- [ ] Regression tests antes de ativar.
- [ ] Nunca alterar regras silenciosamente.

## Audit Trail / Diffs

- [ ] Histórico de alterações.
- [ ] Quem aprovou.
- [ ] Porquê.
- [ ] Antes/depois.
- [ ] Relação com resultados posteriores.

---

# Fase 8 — Runtime Context Optimization

**Estado: 🔵 ROADMAP**

Objetivo: reduzir tokens, latência e custo por email sem reduzir qualidade.

Explorar:

- [ ] KB seletiva por categoria.
- [ ] Histórico seletivo da thread.
- [ ] Dados mínimos da encomenda.
- [ ] Prompt estático compacto.
- [ ] Caching.
- [ ] Contexto carregado apenas quando necessário.
- [ ] Medição custo/qualidade antes e depois.

### Princípio

Aplicar em runtime a mesma filosofia da Project Memory:

> carregar apenas o contexto necessário para a decisão atual.

Só otimizar depois de medir e preservar qualidade.

---

# Fase 9 — Platform / SaaS Maturity

**Estado: 🔵 FUTURO**

> O **control plane da beta** não é esta fase: está aprovado, delimitado e descrito em [`BETA-ARCHITECTURE.md`](docs/architecture/BETA-ARCHITECTURE.md). O que fica aqui é a maturidade de plataforma para lá da beta — billing, planos, admin, observabilidade completa.
>
> **O self-service de credenciais também saiu desta fase**, em 2026-09-17: o gatilho «segredos locais → vault/control plane» disparou, e o corretor de credenciais com envelope encryption é trabalho da beta, na macro M3.
>
> **Medição de utilização e limites também saíram**, mas em parte: metering, ledger de crédito, lease e enforcement são pré-requisito da beta e não são billing. A cobrança da beta também saiu: é processada pela Shopify e reconciliada em `CREDIT` (3.19). O que fica aqui é planos, subscrições, faturas e cobrança automática pela MRA.

Objetivo: passar de várias instalações/configurações geridas tecnicamente para uma plataforma cada vez mais operacional e escalável.

### Evoluções possíveis

- [ ] Versionamento explícito de schema/configuração.
- [ ] Migrations.
- [ ] Gestão central de lojas para lá da beta.
- [ ] Observabilidade completa por loja.
- [ ] Billing, pagamentos e faturação.
- [ ] Gestão de planos.
- [ ] Permissões.
- [ ] Ferramentas de suporte/admin.
- [ ] Evolução do isolamento à medida que escala.
- [ ] Avaliar quando abandonar componentes transitórios como SQLite por loja.

Não construir complexidade SaaS antes de existir necessidade comprovada.

---

# Fase 10 — Escala e internacionalização

**Estado: ⚪ VISÃO**

Objetivo: tornar o produto utilizável em muitas lojas, mercados e operações diferentes.

Possíveis frentes:

- [ ] Mais fornecedores de email.
- [ ] Mais plataformas e-commerce.
- [ ] Mais idiomas.
- [ ] Diferentes mercados.
- [ ] Parceiros/agências.
- [ ] Onboarding cada vez mais autónomo.
- [ ] Biblioteca de integrações.
- [ ] Melhorias de self-service.
- [ ] Equipa/processos para acompanhar clientes.
- [ ] Go-to-market internacional.

---

# Project Memory

**Estado: ✅ FUNDAÇÃO CRIADA / evolução contínua**

Objetivo: evitar que decisões e aprendizagem importante desapareçam entre sessões e agentes.

### Níveis

- documentação estável;
- roadmap/estado;
- Work Logs históricos pesquisáveis.

### Work Logs

Usar para sessões substanciais quando houver:

- descoberta importante;
- decisão;
- alteração relevante;
- verificação;
- pendência.

Não duplicar Git.
Não guardar transcrições extensas.
Não carregar todos os Work Logs por defeito.

---

# Agora / Próximo / Depois

> [!danger] AGORA
> **Beta Self-Service-First — M0 → M1 → M2**, e o **track S** a arrancar em paralelo no mesmo dia.
>
> **M0 · Self-Service Foundation.** Schema da APP D1, `identity()` sobre Access, plano de agente `agente.<dominio>` com auth por bearer, módulo de envelope encryption com versão de chave, projeção de `campos.py` e formato de ajuda com testes de paridade, contrato da lease e do reporte de utilização. Tudo local e testável.
>
> **M1 · Account + Store Setup.** Convite → Access → claim → store + membership → wizard passo 1 → desired revisão 1 → provisioning job criado.
>
> **M2 · Provisioning + Runtime Sync.** `provisionador.py` + `sincronizar.py` + registo de host. Uma loja nova aparece no disco sozinha e reporta estado real; `pausar`/`retomar` dão a volta completa. **É o bottleneck de engenharia** — é o primeiro código que não existe de todo.
>
> **Track S · Distribuição Shopify.** Externo e paralelo, arranca já porque corre em tempo de terceiros: registo da app, política de privacidade, app review e protected customer data nível 2 (R2/R3 — **E2**, a principal dependência externa do track). R4 está resolvido: a beta cobra pelo Shopify Billing. Deixar S para depois de M8 é a forma mais provável de atrasar a beta sem que nenhuma tarefa de engenharia esteja atrasada.
>
> Em paralelo, sem bloquear: Website V3 Fase 2 — Protótipo de Direção. A produção real da primeira loja continua a alimentar aprendizagem do produto.

> [!abstract] Macros da beta — resumo
> O detalhe de cada macro está em [`BETA-ARCHITECTURE.md`](docs/architecture/BETA-ARCHITECTURE.md), secção 12. Aqui fica só a sequência.
>
> | # | Macro | Entrega |
> |---|---|---|
> | M0 | Self-Service Foundation | Contrato escrito e testável, local |
> | M1 | Account + Store Setup | Convite → claim → store → wizard 1 → provisioning job |
> | M2 | Provisioning + Runtime Sync | A loja nasce sozinha no host e reporta estado real |
> | M3 | Self-Service Integrations | Microsoft delegado + Shopify pelo lojista; corretor de credenciais; R1 GraphQL; R5 webhooks; enforcement de crédito |
> | M4 | Teach + Discovery | Configuração aplicada e candidatos com decisão confirmada |
> | M5 | Replay + Safe Publication | «X de Y casos» e publicação por versão imutável, pelo lojista |
> | **S** | **Shopify distribution** (externo) | App pública submetida e aprovada: R2, R3 (R4 resolvido por Shopify Billing) |
> | M6 | Learning Loop | Ciclo fechado até à melhoria confirmada |
> | M7 | Stats + Self-Service Activation | Estatísticas, utilização e crédito, ativação sem operador |
> | M8 | Hardening | Isolamento, rate limiting, overspend, Support Bundle, Public Hardening |
> | M9 | Invited Beta | Lojistas reais a percorrer o caminho sem nós |
>
> **Caminho crítico:** M0 → M1 → M2 → M4 → M5 → M6 → M8 → M9. **M9 depende também de S.**
>
> **Gate acima da numeração:** nenhuma loja da beta faz a sua primeira chamada de IA real sem enforcement de crédito a funcionar.

> [!warning] PRÓXIMOS GRANDES GATES
> **0. Provisionamento e sync reais (M2)**
> Provar o contrato control plane ↔ runtime de ponta a ponta, com uma loja a nascer sozinha no host, antes de construir superfícies por cima dele.
>
> **1. Integrações ligadas pelo lojista (M3)**
> O maior risco técnico, porque depende de terceiros. Arranca cedo em paralelo.
>
> **2. Protótipo de Direção do Website V3**
> Validar visualmente a direção com um protótipo limitado (Header, Hero, primeira transição, início da Signature Experience).
>
> **3. Fecho do Website V3**
> Só depois dessa validação. A publicação segue o publication gate do [Launch Feature Set V1](docs/decisoes/2026-09-24-launch-feature-set-v1.md): cada claim só vai para o site público com o gate da capacidade fechado.
>
> **4. Segundo cliente real**
> Testar reutilização do produto e esforço de onboarding/manutenção. Com self-service, a medida passa a ser quanto do percurso o lojista faz sozinho.
>
> **5. Public Hardening**
> Absorvido por M8. Resolver os riscos conhecidos antes de promoção pública mais agressiva.
>
> **6. Provider Readiness / Gmail**
> Quando existir justificação comercial.

> [!danger] DEPENDÊNCIAS EXTERNAS E DE EXECUÇÃO
> Não são perguntas de arquitetura por responder. São desenho fechado à espera de um terceiro, de uma configuração ou de uma ação humana pontual. **Architecture blockers: nenhum.**
>
> | # | Dependência | Bloqueia |
> |---|---|---|
> | E1 | Shopify R4 — exceção de cobrança fora da plataforma | **nada** — deixou de bloquear M9; a beta cobra pelo Shopify Billing. Continua em paralelo como oportunidade futura |
> | E2 | Shopify R2/R3 — app review e protected customer data nível 2 | **M9** — principal dependência externa do track S |
> | E3 | Hostnames e organização Cloudflare Zero Trust (`app.<dominio>`, `agente.<dominio>`) | M1, M2 |
> | E4 | Host de provisionamento e **auditoria pendente a `/opt/assistente`** | M2 |
> | E5 | Crédito inicial — primeira compra one-time do lojista reconciliada em `CREDIT` | primeira chamada de IA real |
>
> E4 não é formalidade: **a auditoria fecha antes de o provisionador escrever no host.** Provisionar por cima de estado desconhecido é como se perdem dados de clientes.

> [!info] DEPOIS
> Product Intelligence → Runtime Context Optimization → Platform/SaaS Maturity → Escala.

---

# Princípios de priorização

1. Resolver primeiro problemas observados em produção.
2. Não construir features só porque parecem SaaS.
3. Validar com clientes reais antes de aumentar complexidade de plataforma.
4. Separar regras específicas de uma loja de mecanismos genéricos do produto.
5. Medir antes de otimizar.
6. Manter humano no controlo das alterações sensíveis.
7. Preferir mecanismos que funcionem para muitos providers/lojas.
8. Não prometer roadmap como capacidade atual.
9. Proteger qualidade antes de reduzir custo.
10. Construir para escala sem antecipar complexidade desnecessária.

---

# North Star

O sucesso do Mail Reply Assistant não é:

> "quantos emails consegue gerar com IA?"

É aproximar-se de:

> **quanto trabalho de suporte consegue retirar à equipa mantendo qualidade, contexto, controlo e confiança — de forma repetível entre lojas diferentes.**