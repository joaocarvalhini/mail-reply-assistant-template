---
title: MRA-06 — entrega da credencial Shopify ao runtime: GET /v1/credenciais com refresh
type: decision
status: proposed
tags:
  - app
  - shopify
  - credentials
  - security
---

# MRA-06: entrega da credencial Shopify ao runtime (`GET /v1/credenciais`)

**Data:** 2026-10-08
**Estado:** proposta — nenhum humano a aprovou; a decisão de integração é do gate
humano do Dev Supervisor.
**Âmbito:** MRA-06 — o lado do Worker da «Entrega ao runtime» (BETA-ARCHITECTURE
§3.13 e §7.3), só para o Shopify. Fora de âmbito: o runtime Python
(`comercio/shopify.py`), a credencial Microsoft, rate limiting (M8), a UI do
dashboard, o compliance de `customers/*`, `wrangler.toml`, configuração remota,
produção, scopes e migrations.
**Referência:** `docs/architecture/BETA-ARCHITECTURE.md` §3.13 («Entrega ao
runtime» e invariantes) e §7.3;
`docs/decisoes/2026-10-07-mra-04-shopify-callback.md` (a credencial guardada);
`docs/decisoes/2026-10-08-mra-05-shopify-webhooks.md` (o lifecycle e a guarda por
`id` + `credential_revision`, reutilizada aqui).

## Desenho

1. **Rota.** `GET /v1/credenciais`, âmbito `agente` (`src/agente-api.js`, handler
   `credenciaisDaLoja`; lógica em `src/credenciais.js`). A loja é a do `AGENT_TOKEN`;
   query e corpo são `400`. Resposta `{ "shopify": { "access_token", "expires_at" } }`
   ou `{}`, com `Cache-Control: no-store`, `Pragma: no-cache` e sem `Set-Cookie`. A
   chave `microsoft` é omitida (não existe credencial Microsoft no control plane).
2. **`expires_at` num token não expirável é `null`** (proposta): o runtime lê sempre a
   mesma forma. É coerente com o contrato, que não a define para este caso.
3. **Refresh no Worker.** `renovarToken` (`src/shopify-token.js`) partilha o núcleo
   do POST com `trocarCodigoPorToken` (sem mudar o comportamento desta): corpo
   `client_id`, `client_secret`, `grant_type=refresh_token`, `refresh_token`;
   `redirect: 'manual'`, timeout de 5 s, resposta limitada a 16 KiB, fetch injetável
   (`buscarShopify`). A resposta passa por `validarRespostaDeToken` e **tem de trazer
   expiração e `refresh_token`** (`refresh_sem_expiracao`). O refresh token rota: a
   credencial nova (access + refresh + `expires_at`) substitui a antiga, cifrada, no
   mesmo `id` com `credential_revision + 1`.
4. **Margem de refresh: 5 minutos** (`MARGEM_REFRESH_MS`). Com `expires_at` até
   `agora + 5 min`, inclusive, renova-se; para lá disso entrega-se sem rede. O runtime
   guarda o token em memória durante a passagem e não o renova.
5. **A regra de concorrência: no máximo um refresh efetivo por revisão, sem
   migration.** Um lease em `integrations.metadata.refresh_em_curso =
   { credencial, revisao, ate }`, tomado por **um só `UPDATE` condicional** (guarda:
   integração ligada à shop, credencial = a lida por `id` + `credential_revision`, e
   nenhum lease vivo para essa credencial e revisão; o `COALESCE` é obrigatório, sem
   lease o `json_extract` dá `NULL`). `changes = 1` é o vencedor. Validade 30 s
   (`LEASE_REFRESH_MS`); quem perde espera de 250 ms em 250 ms até 8 s
   (`ESPERA_MAX_MS`) que a versão mude, relê e entrega a revisão nova sem rede
   (503 se a espera acaba). O lease acaba sozinho; um 503 do vencedor deixa-o até
   expirar. O ciclo de leitura/decisão/entrega repete até 3 vezes quando uma guarda perde.
6. **Escrita atómica do refresh.** Um `db.batch` com o audit
   `shopify.credencial_renovada`, a remoção do lease e a credencial nova (por último),
   **todos com a mesma guarda**: integração ligada à shop **e** credencial = a lida.
   Desinstalação, reinstalação (upsert ou DELETE + INSERT) ou revogação concorrente
   fazem o batch não escrever nada: nada é pisado nem ressuscitado, e o pedido relê.
7. **Refresh recusado** (`401`, ou `400` com `error: "invalid_grant"`): `200 {}`; num
   batch guardado, o audit `shopify.credencial_indisponivel` (`depois = { motivo:
   'refresh_recusado' }`, `id` derivado da credencial e da revisão, de modo que a PK
   impede o duplicado) e a integração em **`reconnect_required`**. A credencial não
   se apaga e a integração não se desliga. **Idempotência:** só uma integração
   `ligado` chega à rede, por isso as passagens seguintes respondem `{}` sem rede e
   sem audit novo. O nome `reconnect_required` é o único que a BETA-ARCHITECTURE §7.3
   documenta; o código só conhecia `ligado` e `desligado`.
8. **Outras falhas** (rede, timeout, `5xx`, redirect, outro `4xx`, resposta inválida,
   scope extra ou em falta, sem expiração, resposta grande): `503` «Credenciais
   temporariamente indisponíveis.», sem efeitos sobre a credencial, o estado e o
   audit. Nunca se devolve um token expirado.
9. **Audit fail-closed.** `shopify.credencial_entregue` (`store_id`, `ator =
   agente:<id do token>`, `alvo` = shop, `depois = { credenciais: ['shopify'],
   revisao }`) é gravado **antes** da resposta, guardado pela revisão lida. Se a
   escrita lança → `500` genérico; se a guarda perdeu (`changes = 0`) → o ciclo
   relê, e esgotado → `503`. `{}` não grava audit. Nunca valores.
10. **Segredos.** O access token só vai na resposta `200`; o `refresh_token`, o
    `SHOPIFY_CLIENT_SECRET` e a KEK não saem do Worker; o módulo não tem `console.*`;
    os erros da rede são recriados, nunca reutilizados.
11. **Sem migration.** Só `integrations.metadata`, `store_credentials` e `audit_log`.
    Sem alteração a `wrangler.toml`.

## Alternativas consideradas para a concorrência

- **A. Lease em `integrations.metadata` com um `UPDATE` condicional** (escolhida):
  mesma disciplina de guardas da MRA-05-2, sem migration, liberta-se por expiração,
  um refresh por revisão.
- **B. Só optimistic locking no batch final, sem lease.** Não impede que N pedidos
  chamem a Shopify com o mesmo refresh token: o segundo uso pode falhar (rotação) e
  marcaria a ligação como perdida sem razão. Rejeitada.
- **C. Tabela de locks nova.** Exigiria migration, que a tarefa proíbe.

## Consequências e riscos (factuais)

- Se a Shopify roda o refresh token e o batch D1 falha ou perde a guarda, o token novo
  perde-se e o antigo já não vale: a passagem seguinte recebe `invalid_grant` e a
  integração fica `reconnect_required`. É inerente à rotação.
- Um `401` por `SHOPIFY_CLIENT_SECRET` errado ou rodado conta como recusa e marcaria
  as integrações em massa como `reconnect_required`. Só `401` e `400 invalid_grant`
  contam; qualquer outro `4xx` dá `503` sem efeitos.
- A escrita do lease mexe em `integrations.metadata` antes da rede. Num `503`
  transitório o lease fica até expirar (30 s): é coordenação, não efeito de domínio.
- O audit de entrega, com cadência de 2 minutos, são cerca de 720 linhas por dia e por
  loja. A arquitetura exige-o.
- **Não há rate limiting** em `/v1/credenciais` (gap do M8).
- O `app/uninstalled` e o `shop/redact` (MRA-05-2) não renovam o token: com um token
  expirável expirado (por exemplo uma integração `reconnect_required`), a verificação
  responde `503` e a Shopify reenvia. Não foi alterado.
- A semântica real do refresh da Shopify (`invalid_grant`, rotação) só está provada
  com fakes; o smoke real é um passo humano. Hoje o OAuth não pede tokens expiráveis,
  por isso o refresh só se exerce quando a Shopify os emitir.
- A D1 em memória dos testes tem uma só ligação e não é reentrante para batches: as
  corridas dos testes usam um portão na rede falsa e a espera injetada.
- Estes testes e esta decisão foram escritos sem possibilidade de os executar; as
  suites e as mutações são do Supervisor e do reviewer.

## Por decidir no gate

Escolhas que são genuinamente do owner; nenhuma está decidida:

1. O nome do estado de erro, `reconnect_required` (alternativa: introduzir um nome
   próprio, como `erro`).
2. A margem de refresh (5 min), a validade do lease (30 s) e a espera máxima (8 s).
3. A classificação de recusa: `401` ou `400 invalid_grant` → `reconnect_required`;
   tratar o `401` por segredo errado como transitório exigiria distingui-lo na
   Shopify, o que o protocolo não permite com certeza.
4. O volume do audit de entrega (cerca de 720 linhas por dia e por loja) e se as
   entregas repetidas devem ser agregadas.
5. A perda do refresh token numa falha do batch D1 (inerente à rotação) e se vale um
   mecanismo de recuperação.
6. `expires_at: null` para tokens não expiráveis.
7. Não auditar a resposta `{}`.

## Mutações previstas (para o Supervisor ou o reviewer)

Cada uma deve fazer falhar pelo menos um teste de `tests/credenciais.test.js`. **Não
foram executadas** por quem escreveu o código (sem shell nesta execução); a coluna
«teste que a deve apanhar» é a leitura dos testes, a confirmar.

| # | Mutação | Teste que a deve apanhar |
|---|---|---|
| M1 | tirar a condição do lease do `UPDATE` (ou tratar `changes = 0` como vencedor) | «N pedidos simultâneos com o token expirado: UM só refresh», o caso ponta a ponta pelo Worker, «um lease vivo de outro pedido bloqueia» |
| M2 | tirar `id` / `credential_revision` da guarda do upsert (`CREDENCIAL_LIDA`) | «reinstalação durante o refresh» (upsert e DELETE + INSERT), «revogação da credencial durante o refresh» |
| M3 | tirar a guarda da integração ligada (`INTEGRACAO_LIGADA`) | «integração desligada durante o refresh (credencial ainda lá)» |
| M4 | usar o `store_id` da query em vez de `autenticacao.storeId` | todos os testes de entrega e «isolamento A/B» (a loja deixa de ser a do token) |
| M5 | tirar `estado = 'ligado'` da marcação de erro | «refresh recusado com a integração desligada (credencial ainda lá)» |
| M6 | entregar ignorando o `changes` do audit | «audit da entrega sem efeito (a guarda da revisão perdeu)» |
