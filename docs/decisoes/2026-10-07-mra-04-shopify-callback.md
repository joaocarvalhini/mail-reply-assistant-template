---
title: MRA-04 — callback Shopify: uma shop, uma loja; reconnect substitui
type: decision
status: accepted
tags:
  - app
  - shopify
  - oauth
  - security
---

# MRA-04: callback do OAuth Shopify (`GET /api/shopify/callback`)

**Data:** 2026-10-07
**Estado:** aceite
**Aprovado por:** owner do projeto MRA, através do gate humano do Dev Supervisor
**Âmbito:** MRA-04 / MRA-04-5 — segunda metade do OAuth Shopify por authorization
code. Nota factual: a aprovação é a resposta ao gate humano da MRA-04-3; a
unicidade garantida na base de dados é implementada na MRA-04-5.
**Referência:** `docs/architecture/BETA-ARCHITECTURE.md` §7.3 («a MRA associa a
shop autenticada à store correta») e §3.13 (credenciais e invariantes).

## Decisão

1. **Uma shop só pode estar associada a uma loja.** Uma `shop` canónica
   (`<handle>.myshopify.com`) não pode constar da metadata de `integrations`
   (`provider = 'shopify'`) de duas lojas ao mesmo tempo.
2. **A unicidade é garantida pela base de dados.** A migration
   `app/migrations/0008_shopify_shop_unica.sql` cria o índice único parcial
   `idx_integrations_shopify_shop` sobre `json_extract(metadata, '$.shop')`
   `WHERE provider = 'shopify'`. É a autoridade atómica: o motor impõe-na a
   qualquer escritor e perante callbacks concorrentes. A verificação da
   aplicação fica como caminho rápido e limpo, em dois sítios: de leitura, antes
   de gastar o state e o `code` (para não trocar o code de uma shop que não pode
   ser ligada), e como guarda condicional das três escritas do mesmo `db.batch`
   (integração, credencial cifrada e audit).
3. **O conflito é `409` e não toca em nada.** Se a shop já está ligada a OUTRA
   loja — seja a pré-verificação, a guarda do batch ou o índice a dizê-lo — o
   callback recusa com a mensagem fixa «Esta loja Shopify já está ligada a outra
   loja.» A pré-verificação recusa antes de gastar o state e não escreve nada
   (nem audit); a guarda do batch e o índice, que só atuam depois do passo 6,
   registam `shopify.ligacao_falhada` com o motivo
   `shop_ligada_a_outra_loja`. A violação do índice dentro do `db.batch` faz
   rollback do batch inteiro (nem integração, nem credencial, nem audit de
   sucesso) e a mensagem do erro da base de dados nunca chega à resposta nem ao
   audit. Qualquer outro erro do batch continua a ser `500` genérico.
4. **O reconnect da mesma loja substitui.** Voltar a ligar a mesma loja — com a
   mesma shop ou com outra — substitui a credencial (`credential_revision + 1`),
   o estado e a metadata de `integrations`. Ligar a mesma loja a OUTRA shop
   liberta a shop anterior, que outra loja pode passar a ligar. O
   `ON CONFLICT(store_id, provider) DO UPDATE` só cobre a chave primária: uma
   shop de outra loja continua a ser um erro de `UNIQUE` e não é engolida.
5. **«ligado» não quer dizer «token verificado».** O estado `ligado` de
   `integrations` diz que o lojista instalou a app e que há um token guardado,
   cifrado. A leitura de teste é de outra tarefa.
6. **Scope: nunca mais do que o pedido.** A resposta da troca tem de devolver
   exatamente `read_orders`; um scope em falta ou a mais falha fechado e nada
   fica guardado. A origem deste scope é a decisão aceite
   `docs/decisoes/2026-09-17-beta-self-service-first.md`; não consta do excerto
   do owner abaixo e esta decisão não lhe atribui aprovação nova.

## Consequências

- O state fica gasto assim que a troca começa: uma troca que falha obriga o
  lojista a repetir a instalação. O `shopify.ligacao_falhada` no audit regista o
  código do motivo, nunca valores. Decisão do owner: «se a troca do code falhar
  depois de consumir o state, o lojista reinstala».
- A migration `0008` não altera nem apaga linhas e é idempotente sob SQL estrito
  (`IF NOT EXISTS`). Se já existirem duas lojas com a mesma shop, falha de forma
  explícita (`UNIQUE constraint failed`) e o índice não é criado; a correção dos
  dados é uma ação humana (`app/README.md` dá a query que lista os duplicados).
  Hoje o callback é o único escritor de linhas `shopify` e ainda não esteve em
  produção. As linhas `shopify` têm de ter metadata JSON válido. Ordem de
  deploy: a `0008` aplicada e confirmada antes do código da MRA-04.
- O índice é parcial: linhas sem `shop` na metadata (NULL) e linhas de outros
  providers ficam fora e não colidem.
- O espelho de perfil que a autenticação comum (`autenticar()`, passo 1)
  escreve antes do passo 6 é aceite pelo owner, «desde que não altere
  credenciais nem state». O callback não escreve mais nada antes do passo 6.
- Se a escrita em D1 falhar depois de uma troca bem-sucedida, o token perde-se
  (o state já foi gasto) e o lojista reinstala.
- `refresh_token_expires_in`, quando a Shopify o devolve, é validado mas não é
  guardado: o valor cifrado segue a forma pedida. O refresh (MRA-05) pode
  precisar dele.

## Registo fiel da aprovação

Aprovado por: owner do projeto MRA, através do gate humano do Dev Supervisor.
Data: 2026-10-07. Âmbito: MRA-04 / MRA-04-4. Resposta ao gate da MRA-04-3,
excerto fiel:

> REJEITO — motivo: rejeito apenas deixar a unicidade da shop dependente da
> aplicação.
>
> Aprovo explicitamente as restantes decisões:
> - uma shop só deve poder estar ligada a uma loja;
> - reconnect da mesma loja pode substituir a credencial e libertar a shop
>   anterior;
> - “ligada” significa instalada com token guardado, não token verificado;
> - se a troca do code falhar depois de consumir o state, o lojista reinstala;
> - aceito a escrita de espelho de perfil feita pela autenticação comum antes do
>   passo 6, desde que não altere credenciais nem state.
>
> Antes do merge quero que a regra “uma shop -> uma loja” fique garantida também
> perante callbacks concorrentes, pela solução mínima e atómica compatível com o
> schema atual. Preferir enforcement na base de dados/constraint ou mecanismo
> equivalente realmente atómico, não apenas check-then-write na aplicação.
>
> Não redesenhar o callback nem aumentar o scope além do necessário para fechar
> esta condição de concorrência.
>
> Depois correr novamente as suites relevantes e Codex High.

Aprovação do gate final da MRA-04-5, com a unicidade já garantida na base de dados: «APROVO» (2026-10-08).
