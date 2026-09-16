---
type: roadmap
project: Mail Reply Assistant
status: active
updated: 2026-09-16
current_stage: "Beta Vertical Slice — arquitetura congelada, execução a começar"
tags:
  - mail-reply-assistant
  - roadmap
  - product
  - business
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
> A **arquitetura da beta** está congelada desde 2026-09-16. A fonte de verdade é [`docs/architecture/BETA-ARCHITECTURE.md`](docs/architecture/BETA-ARCHITECTURE.md), com registo em [`docs/decisoes/2026-09-16-arquitetura-da-beta.md`](docs/decisoes/2026-09-16-arquitetura-da-beta.md). É esse documento que manda em qualquer tarefa de dashboard, control plane, runtime sync, knowledge, replay ou learning loop.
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

- [ ] Melhor autonomia do cliente durante onboarding.
- [ ] Recolha segura de documentos/materiais.
- [ ] Melhor experiência para integrações.
- [ ] Onboarding progressivamente mais self-service.
- [ ] Decidir política definitiva para submissões públicas incompletas.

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
- [ ] Deploy Website V3.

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
- [ ] Modelo de consumo de IA.
- [ ] Limites/alertas.
- [ ] Como explicar consumo sem obrigar o cliente a perceber tokens.
- [ ] Trial / primeiros dias de utilização, se fizer sentido.

Não congelar preços antes de termos mais dados de implementações reais.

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
candidatos + persistência + revisão) concluídas; M2 não iniciada**

Objetivo: reduzir o trabalho manual da admissão usando extração automática
assistida para gerar **candidatos a conhecimento**, sem nunca ativar
conhecimento descoberto sem revisão e aprovação humana.

Decisão aprovada pelo responsável do projeto em 2026-09-16, registada em
[`docs/decisoes/2026-09-16-knowledge-discovery-v1.md`](decisoes/2026-09-16-knowledge-discovery-v1.md).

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
      na KB ativa, sem aprovação em massa.
- [ ] Descoberta a partir do website da loja, gerando candidatos com
      proveniência/evidência.
- [ ] Descoberta a partir de emails históricos — apenas **opt-in** por loja.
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

---

# Fase 5 — Public Hardening

**Estado: ⏭ PENDENTE / antes de promoção ampla**

Objetivo: tornar os pontos públicos suficientemente robustos para receber tráfego e submissões não confiáveis.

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

## Gmail / Google Workspace

**Gmail não está implementado.** O primeiro passo futuro é o Provider Readiness Assessment.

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

## Replay / Simulation

- [ ] Reexecutar alterações sobre emails históricos.
- [ ] Comparar comportamento anterior vs novo.
- [ ] Detetar regressões antes de produção.
- [ ] Usar replay como gate para mudanças importantes.

## Autonomia por categoria

- [ ] Permitir níveis de autonomia diferentes por tipo de pedido.
- [ ] Algumas categorias podem continuar sempre humanas.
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

Objetivo: passar de várias instalações/configurações geridas tecnicamente para uma plataforma cada vez mais operacional e escalável.

### Evoluções possíveis

- [ ] Versionamento explícito de schema/configuração.
- [ ] Migrations.
- [ ] Control plane.
- [ ] Gestão central de lojas.
- [ ] Observabilidade por loja.
- [ ] Medição de utilização por cliente.
- [ ] Limites e alertas.
- [ ] Billing.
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
> **Beta Vertical Slice** — ver [`BETA-ARCHITECTURE.md`](docs/architecture/BETA-ARCHITECTURE.md), secção 12.
>
> Foundation → First visible dashboard → Runtime sync: login, lista de lojas e uma visão geral com estado real vindo do runtime, mais um comando que dê a volta completa. É a prova de que o contrato control plane ↔ runtime funciona.
>
> Em paralelo, sem bloquear: Website V3 Fase 2 — Protótipo de Direção. A produção real da primeira loja continua a alimentar aprendizagem do produto.

> [!warning] PRÓXIMOS GRANDES GATES
> **0. Beta Vertical Slice**
> Provar o contrato control plane ↔ runtime de ponta a ponta antes de construir superfícies de dashboard por cima dele.
>
> **1. Protótipo de Direção do Website V3**
> Validar visualmente a direção com um protótipo limitado (Header, Hero, primeira transição, início da Signature Experience).
>
> **2. Fecho do Website V3**
> Só depois dessa validação.
>
> **3. Segundo cliente real**
> Testar reutilização do produto e esforço de onboarding/manutenção.
>
> **4. Public Hardening**
> Resolver os riscos conhecidos antes de promoção pública mais agressiva.
>
> **5. Provider Readiness / Gmail**
> Quando existir justificação comercial.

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