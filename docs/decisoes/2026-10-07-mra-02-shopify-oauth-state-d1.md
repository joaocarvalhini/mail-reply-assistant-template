---
title: MRA-02 — o state do OAuth Shopify persiste em D1 para consumo atómico de uso único
type: decision
status: accepted
tags:
  - app
  - shopify
  - oauth
  - security
  - d1
---

# MRA-02: persistência D1 mínima do state do OAuth Shopify

**Data:** 2026-10-07
**Estado:** aceite
**Aprovado por:** owner do projeto MRA, através do gate humano do Dev Supervisor
**Âmbito:** MRA-02 / Shopify authorization-code OAuth / persistência D1 do state
**Referência:** resposta humana 3 do Dev Supervisor à MRA-02, registada em
2026-10-07 **antes** do run que implementa a migration; precedida pelo gate
HUMAN da MRA-02 após review Codex High (resposta 2).

## Decisão

Aprovada a migration D1 mínima `007_shopify_oauth_states.sql` — no repositório,
`app/migrations/0007_shopify_oauth_states.sql`, porque a convenção
`NNNN_nome.sql` (quatro dígitos, numeração contígua) é imposta por
`app/tests/migracoes.test.js`; o conteúdo é o aprovado.

Esta decisão **substitui** a decisão anterior da mesma tarefa de dispensar o
armazenamento server-side do state (cookie assinado sozinho, resposta 1).

**Motivo:** um cookie assinado sozinho não consegue garantir consumo único
perante a reapresentação de uma cópia ou callbacks concorrentes. O requisito de
single-use é garantido por consumo atómico em D1.

## Contrato aprovado

- OAuth Shopify por authorization code; validação estrita de `*.myshopify.com`;
  verificação do HMAC Shopify em tempo constante; cookie seguro a ligar o fluxo
  ao browser;
- state aleatório (CSPRNG, ≥ 256 bits); em D1 só o **hash**, nunca o state em
  claro; dados mínimos: `state_hash`, shop canónica, `store_id`, `user_id`,
  criado em, expira em;
- consumo atómico: um state válido só é consumido uma vez; de callbacks
  concorrentes com o mesmo state no máximo um tem sucesso; state usado,
  desconhecido, expirado ou com binding errado falha fechado; TTL máximo de
  5 minutos;
- sem tokens Shopify, sem rotas de instalação/callback, sem alargar scopes,
  sem chamadas de rede nesta tarefa.

## Registo fiel da aprovação

Excerto da resposta humana 3 do Dev Supervisor (2026-10-07):

> Eu, owner do projeto MRA, aprovo explicitamente, em 2026-10-07 e ANTES desta
> nova execução de implementação, a criação da migration D1 mínima
> 007_shopify_oauth_states.sql.
>
> Esta não é uma proposta nem uma aprovação condicionada. É a autorização
> arquitetural para criar a tabela necessária ao OAuth state da Shopify.
>
> Âmbito desta aprovação: MRA-02; Shopify authorization-code OAuth; persistência
> D1 mínima do state; armazenamento apenas do hash do state e bindings mínimos;
> consumo atómico single-use; TTL máximo de 5 minutos; sem armazenamento de
> tokens; sem novas rotas; sem alteração de scopes.
>
> Aprovo igualmente que esta decisão substitua a decisão anterior de tentar
> evitar armazenamento server-side para o state.
>
> Motivo: um cookie assinado sozinho não consegue garantir consumo único
> perante reapresentação de uma cópia ou callbacks concorrentes. O requisito de
> single-use deve ser garantido por consumo atómico em D1.

## Implementação (MRA-02)

`app/src/shopify-oauth.js`: `canonicalizarShop`, `verificarHmacShopify`,
`iniciarState` / `consumirState` (consumo = `DELETE` condicional numa só
statement), cookie `__Host-mra_shopify_oauth` (HttpOnly, Secure, SameSite=Lax,
Path=/, sem Domain, 5 min) assinado com chave derivada por HKDF de um segredo
dedicado. Testes: `app/tests/shopify-oauth.test.js`, `app/tests/migracoes.test.js`.

## O que fica para a MRA-03 / MRA-04

Provisionar o segredo dedicado do cookie (não o client secret da Shopify) como
Workers Secret, emitir o state na rota de instalação, e no callback: verificar
o HMAC, consumir o state, apagar o cookie e revalidar a membership.
