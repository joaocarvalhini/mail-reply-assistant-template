---
title: MRA-05 — webhooks Shopify: HMAC no plano de agente, conformidade R5 e desinstalação
type: decision
status: accepted
tags:
  - app
  - shopify
  - webhooks
  - security
  - privacy
---

# MRA-05: webhooks da Shopify (`POST /v1/shopify/webhooks`)

**Data:** 2026-10-08
**Estado:** aceite
**Aprovado por:** owner do projeto MRA, através do gate humano do Dev Supervisor
**Âmbito:** MRA-05 / MRA-05-2 — lado do código do requisito R5 (webhooks de
conformidade) da submissão da app à Shopify, e o lifecycle do `app/uninstalled`.
**Referência:** `docs/architecture/BETA-ARCHITECTURE.md` §7.6 e macro M3;
`docs/decisoes/2026-10-07-mra-02-shopify-oauth-state-d1.md`,
`2026-10-07-mra-03-shopify-instalacao.md` e
`2026-10-07-mra-04-shopify-callback.md` (a unicidade da shop, `0008`). O excerto
fiel da decisão do owner está em §«Registo da decisão».

## Decisão

1. **Verificação.** O contrato dos webhooks difere do da query OAuth: HMAC-SHA256
   do **corpo cru** (bytes exatos, lidos com `lerBytesLimitado` antes de qualquer
   parse) com o `SHOPIFY_CLIENT_SECRET`, em **base64**, no header
   `X-Shopify-Hmac-Sha256`, comparado por `crypto.subtle.verify`. Header ausente,
   malformado, em hex, repetido ou corpo adulterado: `401` de mensagem fixa, sem
   efeitos. Corpo limitado a 256 KiB; `Content-Type` JSON; só `POST`.
2. **Onde vive a rota** — opções comparadas:
   - **A. `POST /v1/shopify/webhooks` no plano de agente** (`agente.<dominio>`),
     com o HMAC no lugar do bearer. O hostname já está fora do Access e a rota
     entra na tabela de `src/agente-api.js` com um âmbito próprio, `shopify`:
     não exige alterar `wrangler.toml` nem configuração remota.
   - **B. Um caminho em `app.<dominio>` com bypass do Access.** Exige uma ação
     remota (política de Access) e abre uma exceção no hostname que protege o
     dashboard.

   **Escolhida: A**, como exceção documentada à regra «só bearer» do plano de
   agente, autenticada exclusivamente pelo HMAC Shopify do corpo cru. O âmbito
   fecha-se nos dois sentidos: o handler dos webhooks nunca lê o `Authorization`;
   as rotas bearer nunca aceitam HMAC; fora de `/v1/*` tudo continua a ser `404`;
   e o hostname da app responde `404` ao caminho. A BETA-ARCHITECTURE §3.7
   descreve o plano de agente como «só bearer»; esta decisão cria a exceção a essa
   frase e não altera a BETA-ARCHITECTURE.
3. **Tópico desconhecido com HMAC válido: `200` sem efeitos.** Razão: a Shopify
   só reenvia perante não-2xx, e um `404` numa subscrição a mais geraria
   reentregas sem valor. O corpo nem é lido como JSON.
4. **Resposta uniforme.** Aos quatro tópicos com HMAC válido a resposta é sempre
   `200` de corpo vazio com `Cache-Control: no-store`, também com a shop
   desconhecida e no replay: o endpoint não revela que lojas existem. Única
   exceção: o `503` da verificação do ponto 6, que só vem depois do HMAC.
5. **Idempotência sem migration.** O `id` da linha de `audit_log` é derivado do
   `X-Shopify-Webhook-Id` (`shopify-webhook:` + SHA-256 com domínio próprio) e o
   audit é a primeira statement do `db.batch` de cada efeito. Um segundo envio
   viola a PK, o batch faz rollback e a resposta é a mesma. Não há tabela nova
   nem migration.
6. **`app/uninstalled` e `shop/redact`.** Ver §«Lifecycle do `app/uninstalled`
   (MRA-05-2)» abaixo. Efeito aplicado do `app/uninstalled`: audit
   `shopify.desinstalada`, `DELETE` da credencial `shopify` da loja
   (`revogacaoStatement`, em `src/cifra.js`) e `integrations.shopify` em
   `desligado` com `metadata = { shop_desligada, desligada_em }`; a shop sai de
   `$.shop`, por isso fica livre para o índice `idx_integrations_shopify_shop` e
   para o callback. Efeito aplicado do `shop/redact`: audit `shopify.shop_redact`
   (`depois = { shop_id }`), a integração com `metadata = '{}'` e a remoção do
   rasto `shop_desligada` desta shop em todas as lojas; a loja é a ligada ou, na
   falta dela, a mais recente que desinstalou.
7. **`metadata.shop_desligada`** pode existir entre o `app/uninstalled` e o
   `shop/redact` (o rasto que permite ao `shop/redact` encontrar a loja).
8. **`customers/data_request` e `customers/redact`.** Nesta fase só registam um
   **pedido pendente** no `audit_log` (`shopify.customers_data_request` /
   `shopify.customers_redact`, alvo = a shop, `depois` com `estado`, `shop_id`,
   `customer_id`, ids de encomendas e `data_request_id` quando existe — números,
   nunca nome, email, telefone, morada nem o payload). Nada é exportado nem
   apagado. **Condição do owner: o tratamento completo de compliance de
   customers/\* (e a apagação no runtime) é BLOCKER OBRIGATÓRIO antes de Beta
   Ready/publicação.**
9. **Primitivas reutilizáveis** (MRA-06 e seguintes): `lerBytesLimitado`
   (`src/http.js`), o `id` opcional de `registoStatement` (`src/audit.js`),
   `revogacaoStatement` e `lerCredencialVersionada` (`src/cifra.js`) e, em
   `src/shopify-webhooks.js`, `verificarHmacWebhook`, `idDeEntrega`,
   `violouIdDeEntrega` e `verificarInstalacaoAtual`.

## Lifecycle do `app/uninstalled` (MRA-05-2)

Factos do desenho implementado.

- **O problema.** O payload do `app/uninstalled` não identifica a instalação e os
  headers `X-Shopify-Triggered-At` e `-Webhook-Id` não são assinados. Um webhook
  de uma instalação anterior, entregue depois de a mesma shop reinstalar (callback
  MRA-04), seria indistinguível do da instalação atual.
- **Opções comparadas.**
  - **(a) Verificar junto da Shopify** com o token que a MRA guarda para a shop.
    Prova a que instalação o evento pertence, sem confiar num header não
    assinado; é idempotente e correto perante replays e entregas fora de ordem;
    custa uma chamada de rede por entrega relevante e depende da disponibilidade
    da Shopify.
  - **(b) Um instante autenticado.** O payload não traz nenhum; o estado guardado
    tem `ligada_em`, mas não há instante assinado do evento para comparar com ele.
    O `X-Shopify-Triggered-At` não é assinado, por isso só poderia ser reforço.
    Não é usado.
  - **(c) Nenhuma outra** foi justificada.
  Escolhida: **(a)**.
- **A verificação.** Com a shop ligada, uma só chamada
  `GET https://<shop canónica>/admin/oauth/access_scopes.json` (fetch injetável,
  `redirect: 'manual'`, sem corpo, timeout de 3 s, cabeçalhos
  `X-Shopify-Access-Token` e `Accept`), com o token decifrado só em memória
  (`CREDENTIALS_KEKS`). `200` → o token atual vale e o webhook é de uma instalação
  anterior: só fica o audit `shopify.desinstalacao_ignorada` (`depois = { motivo }`).
  `401` → a Shopify recusa o token e a instalação atual acabou: o efeito aplica-se.
  Qualquer outra resposta (incl. `403`, `402`, `404`, `423`, `429`, 5xx, 3xx), erro
  de rede ou timeout → `503` «Webhook Shopify por confirmar.», sem escritas e sem
  audit; a Shopify reenvia. O corpo da resposta nunca é lido e o erro de rede
  apanhado nunca é reutilizado (pode trazer o token).
- **Sem prova, sem rede.** Sem credencial guardada, aplica-se sem rede. Token
  expirável já expirado (ou `expires_at` sem data válida): `503` sem rede (não há
  refresh). Credencial ilegível, de outra shop, ou sem `CREDENTIALS_KEKS` válido:
  `500` genérico, sem rede e sem efeitos.
- **Guarda da versão da credencial.** O batch só escreve se a credencial lida
  continua a ser a guardada: o mesmo `id` (um DELETE + INSERT dá outro) e o mesmo
  `credential_revision` (um upsert sobe-o); sem credencial lida, que continue a não
  haver nenhuma. Uma reinstalação entre a verificação e a escrita faz o batch não
  escrever nada. A revogação e o `UPDATE` da integração só correm se o audit desta
  entrega foi gravado.
- **`shop/redact`.** Com a shop ligada aplica-se a mesma verificação
  (`shopify.shop_redact_ignorado` com `200`), de modo que um `shop/redact`
  atrasado também não apaga uma reinstalação. Pelo rasto (a shop já desligada) não
  há instalação atual a proteger: sem rede, e a guarda exige que o rasto ainda
  exista, por isso uma reinstalação entre o `SELECT` e o batch torna-a falsa.
  O `shop/redact` continua a ser o evento final de apagamento, 48 h depois da
  desinstalação; o lifecycle novo não o enfraquece.
- **Não mudou:** a rota, o HMAC, a resposta uniforme `200`, o tópico desconhecido,
  o rasto `shop_desligada`, o registo pendente de `customers/*`, a migration `0008`,
  o `wrangler.toml` e os scopes.

## Consequências e riscos (factuais)

- Os headers `X-Shopify-Topic`, `-Shop-Domain` e `-Webhook-Id` **não são
  cobertos pelo HMAC**. A shop do header tem de ser igual à do corpo assinado
  (`shop_domain`, ou `myshopify_domain` no `app/uninstalled`), senão `400` sem
  efeitos. Um tópico trocado por quem tenha um corpo assinado não é detetável.
- Se a primeira entrega de um webhook-id de `customers/*` encontrou a shop
  desconhecida, não fica marcador: uma reentrega depois de uma religação
  registaria o pedido. A Shopify só reenvia sem 2xx, por isso a janela é estreita.
  No `app/uninstalled` e no `shop/redact` esta janela está fechada pela verificação.
- Consistência eventual da Shopify: se o token ainda responder `200` no instante de
  um uninstall verdadeiro, a entrega fica marcada como ignorada e a integração fica
  `ligado` com o token morto; o `shop/redact` (48 h depois) volta a verificar.
- Falha persistente da verificação (Shopify indisponível para lá das reentregas,
  `402` loja congelada, `404`, `423`, `403`): o `app/uninstalled` ou o
  `shop/redact` não se aplicam e não fica audit da falha, só o `503`. Só `401`
  conta como revogado: um `403` é scope em falta e o token continua válido.
- O `503` é diferente do `200` uniforme e revela que a shop está ligada, mas só a
  quem tem um corpo assinado pela Shopify (a verificação vem depois do HMAC).
- A semântica `200`/`401` de `/admin/oauth/access_scopes.json` só está provada com
  fakes; o comportamento real é a premissa. Há um smoke real como passo humano na
  ativação (`app/README.md`).
- Tokens expiráveis já expirados: sem refresh (fora de âmbito) não há prova, por
  isso `503` sem rede. Hoje o OAuth não pede tokens expiráveis.
- Timeout de 3 s, porque a Shopify dá 5 s à resposta do webhook; uma Shopify lenta
  gera reentregas.
- Um `shop/redact` ignorado (instalação atual válida) não limpa o rasto
  `shop_desligada` noutras lojas nem os dados no runtime. Fica o audit
  `shopify.shop_redact_ignorado` para o processo humano.
- Uma credencial ilegível, sem KEK ou com JSON inválido dá `500` genérico sem
  efeitos, e a Shopify reenvia.
- O rasto `metadata.shop_desligada` guarda o domínio da shop entre a
  desinstalação e o `shop/redact`; o alvo do audit guarda a shop para sempre. É um
  identificador do lojista, não dados de cliente.
- Uma validação estrita do payload recusa com `400` cargas de teste da Shopify CLI
  cujo `shop_domain` não coincida com o header; as entregas reais coincidem.
- A deteção da violação da PK depende da mensagem
  `UNIQUE constraint failed: audit_log.id`, como a `violouShopUnica` da MRA-04 usa
  a do índice da `0008`.
- Um pedido `customers/*` para uma shop desconhecida (nunca ligada, ou já limpa
  pelo `shop/redact`) responde `200` sem registo.

## O gap do runtime e da política de privacidade (factos)

- Os dados de clientes e das lojas vivem nos **hosts** (mailboxes e KBs do runtime
  Python). Esta tarefa não toca no runtime: **nenhum código apaga ou exporta dados
  de clientes** a partir de `customers/*` nem de `shop/redact`.
- O procedimento atual é humano: listar os pedidos pendentes (e os
  `shop_redact_ignorado`) no `audit_log` (a query está em `app/README.md`
  §«Webhooks Shopify»), identificar a loja e o host e tratar os dados à mão, nos
  prazos da Shopify.
- Não existe marcação de «tratado» para os pedidos pendentes.
- **BLOCKER OBRIGATÓRIO** antes de Beta Ready/publicação: o tratamento completo de
  compliance de `customers/*` e a apagação no runtime (condição do owner, ponto 8
  da decisão).
- A política de privacidade (conteúdo do website) e o registo dos webhooks no
  Partner Dashboard são ações humanas, fora desta tarefa.
- Nota factual: a decisão da MRA-04 menciona «refresh (MRA-05)»; a MRA-05 são os
  webhooks e o refresh de tokens fica fora do seu âmbito.

## Passos humanos para ativar

Em `app/README.md` §«Webhooks Shopify (MRA-05)»: confirmar o
`SHOPIFY_CLIENT_SECRET` e o `CREDENTIALS_KEKS`, registar
`https://agente.<dominio>/v1/shopify/webhooks` nos três tópicos de conformidade e
em `app/uninstalled`, o smoke sem HMAC (`401`) e o smoke real da verificação
(`access_scopes.json`: `200` com a instalação atual, `401` depois de desinstalar).
Com a opção A não é preciso bypass do Access.

## Registo da decisão

Estado: aceite. Aprovado por: owner do projeto MRA, através do gate humano do Dev
Supervisor, em 2026-10-08, como resposta ao gate da MRA-05. Âmbito: MRA-05 /
MRA-05-2. Excerto fiel da resposta do owner:

> REJEITO — motivo: rejeito apenas o risco de um app/uninstalled atrasado
> conseguir desligar uma instalação Shopify mais recente.
>
> Aprovo explicitamente as restantes decisões:
> - a rota de webhooks pode ficar em agente.<dominio> como exceção documentada à
>   regra “só bearer”, autenticada exclusivamente pelo HMAC Shopify do corpo cru;
> - tópico desconhecido pode responder 200 sem efeitos;
> - metadata.shop_desligada pode existir entre app/uninstalled e shop/redact;
> - customers/data_request e customers/redact podem, nesta fase, ficar
>   registados como pendentes para tratamento humano, sem PII no audit, desde
>   que o tratamento completo de compliance seja blocker obrigatório antes de
>   Beta Ready/publicação.
>
> Quero corrigir apenas o lifecycle de app/uninstalled:
> - um webhook de uninstall pertencente a uma instalação anterior não pode
>   desligar uma reinstalação posterior da mesma shop;
> - usar a solução mínima e robusta compatível com a arquitetura atual;
> - considerar explicitamente entregas atrasadas e replays;
> - não confiar cegamente num header não autenticado como única garantia;
> - preservar idempotência;
> - não redesenhar os restantes webhooks nem aumentar o scope.
>
> Depois voltar a correr as suites relevantes e Codex High.
>
> Não voltar a pedir aprovação para as quatro decisões acima; ficam
> explicitamente aprovadas nesta resposta.

Aprovadas pelo owner: (1) a rota em `agente.<dominio>` como exceção documentada à
regra «só bearer», autenticada exclusivamente pelo HMAC Shopify do corpo cru;
(2) o tópico desconhecido a responder `200` sem efeitos; (3) `metadata.shop_desligada`
entre `app/uninstalled` e `shop/redact`; (4) `customers/data_request` e
`customers/redact` registados como pendentes para tratamento humano, sem PII no
audit, nesta fase.

Condição do owner: o tratamento completo de compliance de customers/* (e a
apagação no runtime) é BLOCKER OBRIGATÓRIO antes de Beta Ready/publicação.

O owner rejeitou a integração da MRA-05 apenas pelo uninstall atrasado; o
lifecycle novo (§«Lifecycle do `app/uninstalled` (MRA-05-2)») é o desenho
implementado para o corrigir. A decisão final de integração é do gate humano.
