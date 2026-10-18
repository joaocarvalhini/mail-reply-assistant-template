---
title: MRA-08 — o runtime Python obtém o token Shopify do control plane
type: decision
status: accepted
tags:
  - runtime
  - shopify
  - credentials
  - security
---

# MRA-08: o runtime lê o token Shopify de `GET /v1/credenciais`

**Data:** 2026-10-08
**Estado:** aceite
**Aprovado por:** owner do projeto MRA, através do gate humano do Dev Supervisor,
com a resposta «APROVO» ao gate da MRA-08 (2026-10-08).
**Âmbito:** MRA-08 — `comercio/shopify.py`, `nucleo/config.py` e `nucleo/http.py`.
**Referência:** `docs/architecture/BETA-ARCHITECTURE.md` §3.13 («Entrega ao
runtime» e invariantes) e §7.3; `docs/decisoes/2026-10-08-mra-06-entrega-credenciais.md`.

## Decisões aprovadas

O gate da MRA-08 apresentou estas três escolhas com a recomendação APROVAR, e o
owner respondeu «APROVO»:

1. **Dois modos de credencial Shopify, escolhidos pelo que o `ENV_FILE` da loja
   tem** (não há variável de modo). Com `SHOPIFY_CLIENT_SECRET` a loja usa client
   credentials (a Tripat3s, cuja app é da mesma organização) e o env não leva
   `AGENT_TOKEN` nem `AGENTE_URL`. Sem `SHOPIFY_CLIENT_SECRET` usa o control plane
   e exige `AGENT_TOKEN` e `AGENTE_URL` válidos. Os dois juntos são ambíguos e o
   arranque é recusado, com uma mensagem que nomeia a regra e nunca um valor.
2. **Política de falha.** Quando o control plane não entrega o token, a consulta à
   Shopify falha com `credencial_indisponivel` (ou `credencial_recusada` /
   `credencial_invalida`) e a passagem trata-o como uma Shopify em baixo, como
   hoje: escala sem dados da encomenda. **Diverge** da frase da BETA-ARCHITECTURE
   §3.13 («a passagem é saltada»); a emenda da §3.13 fica por fazer.
3. **`Retry-After` limitado a 60 s** em `nucleo/http.py` (`_com_retentativa`,
   partilhado com o Graph): acima do limite devolve-se o 429 sem dormir nem
   repetir; só dígitos ASCII contam.

## Contrato do modo control plane

- O token fica só em memória da instância; nunca em disco, `ENV_FILE`, estado,
  ledger, logs, mensagens de erro, repr nem na causa de uma exceção. Redige-se
  todo o token recebido pela instância, também o descartado depois de um 401.
- Resposta validada de forma fechada (só a chave `shopify`, `access_token` com a
  forma `[A-Za-z0-9_.~-]`, `expires_at` ISO UTC ou `null`); `{}` é «sem credencial».
- Reutiliza-se até 2 min antes de expirar. Um 401 da Shopify a um token que vinha da
  memória descarta-o e pede UM novo; o token é escolhido uma vez por pedido,
  antes das retentativas de 429/5xx.
- Os `codigos` de um `ErroShopify` só guardam a forma de um código GraphQL.

## Passos humanos e limitações factuais

- Antes de ativar: confirmar no `ENV_FILE` real da Tripat3s que `SHOPIFY_CLIENT_SECRET`
  não coexiste com `AGENT_TOKEN` ou `AGENTE_URL` (senão o arranque é recusado). Este
  merge é local e não faz deploy.
- Se a Shopify devolver o token da própria loja num campo de dados (por exemplo o
  rastreio), ele chegaria ao resumo da encomenda: defesa em profundidade, achado P2 do
  reviewer, sem correção nesta tarefa.
- Falta o smoke real contra a Shopify; os testes usam transportes falsos.
