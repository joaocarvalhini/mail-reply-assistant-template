---
title: Arquitetura da beta — control plane separado, runtime intacto
type: decision
status: accepted
tags:
  - template
  - architecture
  - beta
  - dashboard
---

# Arquitetura da beta

**Data:** 2026-09-16
**Estado:** aceite
**Aprovado por:** responsável do projeto, em 2026-09-16
**Âmbito:** arquitetura do produto até à beta convidada

> **Parcialmente superseded/emendada em 2026-09-17** por
> [`2026-09-17-beta-self-service-first.md`](2026-09-17-beta-self-service-first.md):
> supersede os pontos 12 e 14 e emenda os pontos 6, 7, 8 e 11. O resto desta
> decisão mantém-se em vigor tal como foi aprovado.

## Decisão

A arquitetura necessária até à beta está aprovada e congelada. A fase de
exploração arquitetural terminou.

O documento canónico é
[`docs/architecture/BETA-ARCHITECTURE.md`](../architecture/BETA-ARCHITECTURE.md).
Este registo não o duplica: nomeia as decisões congeladas e aponta para lá.

## Decisões congeladas

1. **Runtime Python mantém-se.** Sem reescrita em Laravel ou Node, sem
   centralização do estado operacional antes da beta.
2. **Control plane web separado**, em `app.<dominio>`, dono de identidade,
   stores, memberships, comandos, auditoria, métricas agregadas e desired state.
3. **O dashboard exprime intenção; o runtime confirma realidade.** Nada aparece
   como efetivo por ter sido pedido.
4. **Comunicação em pull/outbox-inbox.** Só HTTPS outbound do host. Nenhuma API
   inbound no runtime, nenhuma porta nova. Token de agente por loja, em claro só
   no runtime e em hash no control plane; a loja deriva do token.
5. **Site público separado.** Website V3 continua workstream independente.
6. **Dashboard em React + TypeScript + Vite**, servido por Cloudflare Workers com
   Static Assets, com API Worker e D1. Substitui o «Pages #2» da review anterior:
   Workers é o caminho recomendado pela Cloudflare para projetos novos. O intake
   público existente não migra.
7. **Cloudflare Access para a beta**, isolado atrás de `identity(request)`. A
   autorização pertence à aplicação, não ao Access.
8. **Duas bases D1:** INTAKE (leads, onboardings — já existe) e APP (domínio
   autenticado e multi-tenant). Sem migração dos dados existentes.
9. **`admissao/campos.py` continua a definição única dos campos.** O dashboard
   consome uma projeção gerada, sob teste de paridade obrigatório.
10. **Desired vs effective configuration** explicitamente separadas, com revisões
    monotónicas para impedir stale writes, e com semântica idempotente: revisão
    menor é `STALE` e recusada, revisão igual é `ALREADY_APPLIED` — no-op bem
    sucedido que reporta o estado efetivo — e só revisão maior aplica.
    `ficha.json` não passa para D1.
11. **`estado/<loja>/descoberta.db` é a source of truth dos Knowledge Candidates.**
    A APP D1 é projeção e superfície de controlo. Resolve a ambiguidade que a
    review anterior deixou em aberto.
12. **Segredos nunca entram no control plane.** A APP D1 recebe estado da
    integração, nunca o valor de uma credencial.
13. **Corpos de emails não são replicados para D1.** O detalhe é pedido por
    comando, minimizado, quando a UI o exigir.
14. **Beta assistida antes de self-service.** A intervenção manual em Microsoft,
    Shopify, credenciais e ativação é aceitável e não bloqueia a validação.

## Esta aprovação NÃO autoriza

- envio autónomo generalizado — a ausência de `Mail.Send` mantém-se;
- publicação automática de conhecimento;
- aprovação automática de políticas ou alteração de limiares críticos;
- migração da KB para formato estruturado;
- os non-goals listados na secção 15 do documento canónico.

## Consequências

- A prioridade do roadmap passa a ser o **Beta Vertical Slice**. O `ROADMAP.md`
  aponta para a arquitetura canónica.
- **Replay e learning loop são must-have da beta convidada**, não extras: a
  abertura da beta (M9) depende da conclusão funcional mínima de ambos, embora
  possam correr em paralelo com as restantes macros.
- A decisão de [alojamento híbrido](2026-09-10-alojamento-hibrido.md) mantém-se
  em vigor, sem alteração.
- A decisão de
  [Knowledge Discovery V1](2026-09-16-knowledge-discovery-v1.md) mantém-se em
  vigor; a arquitetura da beta torna explícito que a APP D1 é projeção e não
  segunda autoridade sobre candidatos.
- `feat/knowledge-discovery-v1` continua **por integrar**. A macro de Discovery
  depende do merge.
- Uma frente nova — control plane e dashboard — passa a existir em `app/`, com
  dono próprio e território separado do runtime e do website.

## Revisitar quando

- Um dos gatilhos de migração da secção 14 do documento canónico se manifestar;
- A beta convidada produzir evidência que contradiga uma das decisões acima;
- Um non-goal se tornar um blocker comprovado — o que exige decisão nova,
  explícita, que esta não cobre.
