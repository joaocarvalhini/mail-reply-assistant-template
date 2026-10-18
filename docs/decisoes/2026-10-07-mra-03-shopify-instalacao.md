---
title: MRA-03 — a rota de instalação Shopify: frescura obrigatória e GET com efeitos limitados
type: decision
status: accepted
tags:
  - app
  - shopify
  - oauth
  - security
---

# MRA-03: rota de instalação Shopify (`GET /api/lojas/:id/shopify/instalar`)

**Data:** 2026-10-07
**Estado:** aceite
**Aprovado por:** owner do projeto MRA, através dos gates humanos do Dev Supervisor
**Âmbito:** MRA-03 / MRA-03-2 / início do OAuth Shopify por authorization code
**Referência:** resposta do owner ao gate da MRA-03 (rejeição parcial) e
aprovação do gate final da MRA-03-2, ambas em 2026-10-07.

## Decisões

1. **Frescura do `timestamp` obrigatória.** Uma query de instalação Shopify
   assinada não pode ser reapresentada indefinidamente: o `timestamp` é
   verificado (depois do HMAC, antes de ler a shop) numa janela curta. A
   MRA-03-2 implementa-o (300 s de idade máxima, 60 s de avanço máximo).
2. **GET com efeitos limitados — aceite.** `GET /api/lojas/:id/shopify/instalar`
   pode criar o state OAuth e registar audit, desde que mantenha Access +
   membership + HMAC, o teto de states vivos e nenhuma ação irreversível.
3. **Sem redesenho.** A rota e o scope não mudam para eliminar o risco (2).

## Registo fiel

Excerto da resposta do owner ao gate da MRA-03 (2026-10-07):

> REJEITO — motivo: rejeito apenas a aceitação do risco (1), ou seja, permitir
> reapresentação indefinida de uma query Shopify assinada sem verificar a
> frescura do timestamp. Quero que essa verificação seja implementada nesta
> tarefa antes do merge.
>
> Não rejeito a rota GET nem o risco (2). Aceito explicitamente que
> GET /api/lojas/:id/shopify/instalar tenha os efeitos limitados de criar o
> OAuth state e registar audit, mantendo Access + membership + HMAC, limite de
> states vivos e sem ações irreversíveis.
>
> Não redesenhar a rota nem aumentar o scope apenas para eliminar o risco (2).

Aprovação do gate final da MRA-03-2, já com a frescura implementada: «APROVO»
(2026-10-07).

## Limitações que ficam

O pedido assinado é reutilizável dentro da janela de frescura; o efeito de cada
reutilização é limitado por sessão Access, membership da mesma loja e pelo teto
de states vivos. A rota não funciona (500) até `SHOPIFY_CLIENT_ID`,
`SHOPIFY_REDIRECT_URI`, `SHOPIFY_CLIENT_SECRET` e `SHOPIFY_OAUTH_STATE_SECRET`
estarem configurados (ver `app/README.md`).
