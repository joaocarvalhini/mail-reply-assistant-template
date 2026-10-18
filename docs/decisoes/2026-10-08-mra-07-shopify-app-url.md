---
title: MRA-07 — passo 3 do wizard: entrada pelo App URL e estado da integração Shopify
type: decision
status: accepted
tags:
  - app
  - shopify
  - wizard
  - security
---

# MRA-07: entrada pelo App URL e painel «Shopify» do wizard

**Data:** 2026-10-08
**Estado:** aceite
**Aprovado por:** owner do projeto MRA, através do gate humano do Dev Supervisor,
com a resposta «APROVO» ao gate da MRA-07 (2026-10-08).
**Âmbito:** MRA-07 — a ligação do lojista ao fluxo Shopify que já existe
(instalação MRA-03, callback MRA-04, webhooks MRA-05, credenciais MRA-06).
**Referência:** `docs/architecture/BETA-ARCHITECTURE.md` §7.3 e §11.1 (passo 3);
`app/README.md` §«Passo 3 do wizard — App URL e estado da Shopify (MRA-07)».

## Decisões aprovadas

O gate da MRA-07 apresentou estas três escolhas com a recomendação APROVAR, e o
owner respondeu «APROVO»:

1. **A entrada pelo App URL é só a rota `/` da SPA**, com `shop` e `hmac` não vazios
   na query. Não há rota de servidor nova. Com uma loja a SPA segue sozinha para a
   rota de instalação; com várias, a escolha é explícita do utilizador (nunca uma
   heurística); sem lojas, pede o convite primeiro. Sem `hmac` não acontece nada.
2. **`GET /api/lojas/:id/integracoes` devolve só `estado`** (`nao_ligado`, `ligado`,
   `desligado`, `reconnect_required`) e, em `ligado` e `reconnect_required`, a
   `shop` canónica e `ligada_em` quando têm a forma válida. Em `desligado` nunca
   mostra a shop. Uma linha ausente ou um estado desconhecido é `nao_ligado`.
   Nunca devolve tokens, `store_credentials`, o metadata em bruto, o lease do
   refresh, `shop_desligada` nem ids de credencial.
3. **A query de instalação reencaminha-se byte a byte**, só para a rota de
   instalação; o id da loja vem só da resposta de `GET /api/lojas`, nunca do URL de
   entrada; o servidor continua a validar tudo (HMAC, frescura, shop canónica,
   membership).

## Limitações factuais

- Um login do Access demorado, ou a espera na escolha de loja, pode ultrapassar a
  janela de 300 s do `timestamp`: a rota de instalação responde 403 e o lojista
  reabre a app a partir da Shopify. Recarregar a página durante a escolha perde a
  query.
- `ligado` quer dizer «instalada, com token guardado», não «token verificado».
- Passos humanos fora do código: «App URL» = `https://app.<dominio>/` e o redirect do
  callback no Partner Dashboard; o smoke de dev store continua gate de rollout.
