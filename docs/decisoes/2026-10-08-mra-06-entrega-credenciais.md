---
title: MRA-06 — entrega da credencial Shopify ao runtime: GET /v1/credenciais com refresh
type: decision
status: accepted
tags:
  - app
  - shopify
  - credentials
  - security
---

# MRA-06: entrega da credencial Shopify ao runtime (`GET /v1/credenciais`)

**Data:** 2026-10-08
**Estado:** aceite
**Aprovado por:** owner do projeto MRA, através do gate humano do Dev Supervisor
(2026-10-08), com a resposta «APROVO» ao gate da MRA-06-4.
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
   **Qualquer** corpo é `400` de mensagem fixa, também um vazio ou só de espaços, um
   `Content-Length` diferente de `0` e um body stream sem `Content-Length` ou com
   bytes; sem corpo (`Content-Length` ausente ou `0`) continua a funcionar.
2. **`expires_at` num token não expirável é `null`** (proposta): o runtime lê sempre a
   mesma forma. É coerente com o contrato, que não a define para este caso.
3. **Refresh no Worker.** `renovarToken` (`src/shopify-token.js`) partilha o núcleo
   do POST com `trocarCodigoPorToken` (sem mudar o comportamento desta): corpo
   `client_id`, `client_secret`, `grant_type=refresh_token`, `refresh_token`;
   `redirect: 'manual'`, timeout de 5 s, resposta limitada a 16 KiB, fetch injetável
   (`buscarShopify`). A resposta passa por `validarRespostaDeToken` e **tem de trazer
   expiração e `refresh_token`** (`refresh_sem_expiracao`). O refresh token rota: a
   credencial nova (access + refresh + `expires_at`) substitui a antiga, cifrada, no
   mesmo `id` com `credential_revision + 1`. `renovarToken` recebe o relógio como
   **função** (`relogio()`) e lê-o depois da resposta, para ancorar o `expires_at`.
4. **Margem de refresh: 5 minutos** (`MARGEM_REFRESH_MS`). Com `expires_at` até
   `agora + 5 min`, inclusive, renova-se; para lá disso entrega-se sem rede. O runtime
   guarda o token em memória durante a passagem e não o renova.
5. **A regra de concorrência: no máximo um refresh efetivo por revisão, sem
   migration.** Um lease em `integrations.metadata.refresh_em_curso =
   { credencial, revisao, ate, dono }`, tomado por **um só `UPDATE` condicional**
   (guarda: integração ligada à shop, credencial = a lida por `id` +
   `credential_revision`, e nenhum lease vivo para essa credencial e revisão; o
   `COALESCE` é obrigatório, sem lease o `json_extract` dá `NULL`). `changes = 1` é o
   vencedor. O **`dono`** é um `crypto.randomUUID()` gerado por tomada; nunca é
   devolvido, auditado, posto em erros nem em logs. Validade 30 s
   (`LEASE_REFRESH_MS`); quem perde espera de 250 ms em 250 ms até 8 s
   (`ESPERA_MAX_MS`) que a versão mude, relê e entrega a revisão nova sem rede
   (503 se a espera acaba). O lease acaba sozinho; um 503 do vencedor deixa-o até
   expirar. O ciclo de leitura/decisão/entrega repete até 3 vezes quando uma guarda perde.
6. **Escrita atómica do refresh.** Um `db.batch` com o audit
   `shopify.credencial_renovada`, a credencial nova e, **no fim**, a remoção do lease.
   O audit e a credencial têm a **guarda do vencedor**: integração ligada à shop **e**
   lease do pedido (dono igual e `ate` > `relogio()` lido depois da rede) **e**
   credencial = a lida; a remoção do lease tem a mesma guarda de posse mas com a
   revisão lida + 1, por isso só acontece se a credencial nova foi escrita.
   Desinstalação, reinstalação (upsert ou DELETE + INSERT), revogação ou perda do
   lease fazem o batch não escrever nada: nada é pisado nem ressuscitado, e o pedido
   relê.
7. **Refresh recusado** (`401`, ou `400` com `error: "invalid_grant"`): `200 {}`; num
   batch guardado **pela posse do lease e pela revisão lida**, o audit
   `shopify.credencial_indisponivel` (`depois = { motivo: 'refresh_recusado' }`, `id`
   derivado da credencial e da revisão, de modo que a PK impede o duplicado) e a
   integração em **`reconnect_required`**. A credencial não se apaga e a integração
   não se desliga. Uma recusa numa **corrida perdida** (o lease já não é do pedido, ou
   a revisão avançou) não marca nada: o pedido relê e entrega o que lá estiver (503 se
   não houver nada válido). **Idempotência:** só uma integração `ligado` chega à rede,
   por isso as passagens seguintes respondem `{}` sem rede e sem audit novo. O nome
   `reconnect_required` é o único que a BETA-ARCHITECTURE §7.3 documenta; o código só
   conhecia `ligado` e `desligado`.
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
12. **O relógio e as margens.** O handler do plano de agente recebe `relogio()` (em
    produção `() => new Date()`, nos testes controlável) e passa-o a
    `entregarCredenciais`; o `agora` fixo do início do pedido deixa de decidir a
    entrega. O relógio é lido: em cada volta da decisão, ao tomar o lease, antes da
    rede, depois da rede (`expires_at` do token novo) e antes das escritas finais.
    Constantes (`src/credenciais.js`): `LEASE_REFRESH_MS` = 30 s, `MARGEM_BATCH_MS` =
    5 s, `MARGEM_USO_MS` = 60 s; `TIMEOUT_TROCA_MS` = 5 s (`src/shopify-token.js`).
    - **Margem antes da rede.** O vencedor só chama a Shopify se faltar mais de
      `TIMEOUT_TROCA_MS + MARGEM_BATCH_MS` (10 s) até ao `ate` do seu lease; senão `503`
      sem rede (`lease_curto`). A chamada acaba por `AbortSignal.timeout` no máximo
      5 s depois de enviada; um segundo vencedor só toma o lease depois do `ate`; como
      `LEASE_REFRESH_MS` (30 s) > 10 s, as duas chamadas nunca coexistem. Pressupostos:
      o `AbortSignal.timeout` limita a chamada e a leitura do corpo, a diferença de
      relógio entre instâncias do Worker é menor do que `MARGEM_BATCH_MS`, e a pausa
      entre a verificação e o envio é curta. A rede falsa dos testes ignora o `signal`,
      por isso uma pausa depois da verificação e antes do envio não é simulável em
      teste.
    - **Token renovado.** Só se entrega com `expires_at` > `relogio()` +
      `MARGEM_USO_MS` (60 s, acima do máximo que a ancoragem depois da rede pode
      sobrestimar). Se nasce com menos, **grava-se e não se entrega** (`503`): o
      refresh token já rodou, e não gravar perdê-lo-ia. Não é, portanto, «503 sem
      efeitos».

## O que mudou (MRA-06-4)

A review independente da primeira versão deixou três P1 e um P2 técnicos; esta
versão corrige só esses quatro pontos.

- **P1-a — o lease não tinha dono.** Depois de expirar, outro pedido podia ganhá-lo
  enquanto o primeiro ainda estava ativo, e a escrita final não verificava a posse:
  dois pedidos podiam usar o mesmo refresh token rotativo. Agora o lease tem `dono`
  (aleatório por tomada) e todas as escritas finais do vencedor exigem na guarda SQL
  o lease do pedido, vivo; o vencedor só chama a Shopify com margem suficiente no
  lease (itens 5, 6 e 12); e uma recusa numa corrida perdida não marca a ligação
  como perdida (item 7).
- **P1-b — o relógio do início do pedido.** O mesmo `agora` ancorava o `expires_at` e
  decidia a entrega, pelo que uma resposta lenta com `expires_in` curto podia ser
  entregue já expirada. Agora o relógio é uma função, relida depois da rede, e o
  token renovado exige `MARGEM_USO_MS` de validade (item 12).
- **P2 — o corpo do GET.** O `trim()` aceitava um corpo vazio ou de espaços. Agora
  qualquer corpo é `400` (item 1).
- **P1-c — a prova por mutação.** Não foi executada por quem escreveu o código (sem
  shell); a tabela abaixo é previsão. Os testes novos estão em
  `tests/credenciais.test.js` e `tests/shopify-token.test.js`.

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
- O audit `shopify.credencial_entregue` é gravado ANTES da resposta. Se a escrita do
  audit demorar tanto que o token fique com menos de `MARGEM_USO_MS` de validade, a
  resposta é `503` mas o audit já ficou gravado: um registo de entrega que não
  ocorreu. Janela estreita (exige um audit com a duração da validade que resta);
  a passagem seguinte renova ou entrega normalmente. Achado P2 do reviewer, sem
  correção nesta tarefa.
- Execução: a suite completa e as mutações M1–M19 foram corridas pelo orquestrador
  (secção «Mutações»); o implementador (sem shell) não executou nada.

## Decididas no gate (aprovadas pelo owner em 2026-10-08)

Registo: o gate da MRA-06-4 apresentou estas escolhas com a recomendação APROVAR (o
estado de erro `reconnect_required`; as margens de refresh de 5 min, do lease de 30 s,
da espera máxima de 8 s e de uso de 60 s; a resposta `{}` sem audit; `expires_at: null`
nos tokens não expiráveis; uma linha de audit por entrega sem agregação; a perda do
refresh token rodado numa falha do batch D1 sem mecanismo de recuperação nesta fase; e
a ausência de rate limiting, para o M8), e o owner respondeu «APROVO». A lista
completa e a justificação de cada uma seguem abaixo; o texto que se segue foi escrito
antes da aprovação, como proposta.

Escolhas:

Escolhas que são genuinamente do owner; nenhuma está decidida:

1. O nome do estado de erro, `reconnect_required` (alternativa: introduzir um nome
   próprio, como `erro`).
2. A margem de refresh (5 min), a validade do lease (30 s) e a espera máxima (8 s).
   Nota factual: `ESPERA_MAX_MS` (8 s) é menor do que `TIMEOUT_TROCA_MS +
   MARGEM_BATCH_MS` (10 s), por isso um pedido que perde o lease pode responder `503`
   com o vencedor ainda dentro do prazo. Já era assim; não se alterou.
3. A classificação de recusa: `401` ou `400 invalid_grant` → `reconnect_required`;
   tratar o `401` por segredo errado como transitório exigiria distingui-lo na
   Shopify, o que o protocolo não permite com certeza.
4. O volume do audit de entrega (cerca de 720 linhas por dia e por loja) e se as
   entregas repetidas devem ser agregadas.
5. A perda do refresh token numa falha do batch D1 (inerente à rotação) e se vale um
   mecanismo de recuperação.
6. `expires_at: null` para tokens não expiráveis.
7. Não auditar a resposta `{}`.
8. `MARGEM_USO_MS` (60 s): a validade mínima de um token acabado de renovar para ser
   entregue.
9. `MARGEM_BATCH_MS` (5 s): a folga do batch dentro do lease, e portanto a margem
   mínima de lease antes da rede (10 s).
10. Gravar sem entregar o token que nasce quase expirado (`503`): a alternativa é não o
    gravar, o que perde o refresh token que já rodou.
11. A perda do refresh token rodado quando o lease expira a meio, entre a resposta da
    Shopify e o batch (pausa superior a `MARGEM_BATCH_MS`): nada se grava e a
    passagem seguinte pode acabar em `reconnect_required`. Aceitá-lo ou criar um
    mecanismo de recuperação é do owner.

## Mutações (executadas pelo orquestrador)

Executadas pelo orquestrador a 2026-10-08, sobre a árvore da MRA-06-4, numa cópia
descartável: cada mutação aplicada isoladamente ao código, a suite completa da app
(`npm test`) corrida, e o código restaurado. A base dá 683 testes e 0 falhas; **as 19
mutações (M1–M19) são apanhadas** (uma ou mais falhas cada). A coluna «Teste que a
apanha» continua a ser a leitura dos testes feita por quem escreveu o código; a
execução confirma que cada mutação faz falhar pelo menos um teste, não que o faça
falhar exatamente esse.
Os nomes dos testes são os de `tests/credenciais.test.js`, salvo indicação.

| # | Mutação | Teste que a apanha (previsto) |
|---|---|---|
| M1 | tirar a condição do lease do `UPDATE` (ou tratar `changes = 0` como vencedor) | «N pedidos simultâneos com o token expirado: UM só refresh», o caso ponta a ponta pelo Worker, «um lease vivo de outro pedido bloqueia» |
| M2 | tirar `id` / `credential_revision` da guarda do upsert (`CREDENCIAL_LIDA`) | «reinstalação durante o refresh» (upsert e DELETE + INSERT), «revogação da credencial durante o refresh», «refresh recusado depois de só a revisão da credencial avançou» |
| M3 | tirar a guarda da integração ligada (`INTEGRACAO_LIGADA`) | «integração desligada durante o refresh (credencial ainda lá)» |
| M4 | usar o `store_id` da query em vez de `autenticacao.storeId` | todos os testes de entrega e «isolamento A/B» (a loja deixa de ser a do token) |
| M5 | tirar `estado = 'ligado'` da marcação de erro | «refresh recusado com a integração desligada (credencial ainda lá)» |
| M6 | entregar ignorando o `changes` do audit | «audit da entrega sem efeito (a guarda da revisão perdeu)» |
| M7 | tirar o `dono` da guarda das escritas finais (só «lease vivo») | «um lease alheio vivo tomado durante a chamada», «o pedido parado entre o lease e a rede» |
| M8 | tirar o «vivo» (`ate` > agora) da guarda do lease do pedido | «o lease do próprio pedido expira durante a chamada» |
| M9 | tirar a margem antes da rede (chamar sempre a Shopify) | «o pedido parado entre o lease e a rede», «a margem antes da rede é exata» |
| M10 | marcar `reconnect_required` sem a guarda do lease do pedido | «refresh recusado com o lease de outro dono» |
| M11 | decidir a entrega com o relógio do início do pedido | «a resposta chega 4 s depois, com expires_in 1 / 60» |
| M12 | ancorar o `expires_at` do token novo antes da rede | «renovarToken: expires_at parte do relógio lido DEPOIS da resposta» (`tests/shopify-token.test.js`), «a resposta chega 4 s depois» (o `expires_at` gravado) |
| M13 | o plano de agente passar `() => agora` (o Date do início) em vez do relógio do Worker | «a resposta chega 4 s depois» (pelo Worker: o `expires_at` gravado e a decisão) |
| M14 | tirar a `MARGEM_USO_MS` da decisão do token renovado (`> agora`) | «a resposta chega 4 s depois, com expires_in 60» |
| M15 | voltar ao `trim()` (`lerJsonOpcional`) no corpo do GET | «P2: … corpo vazio», «… corpo só de espaços», «… Content-Length 0 com body de espaços» |
| M16 | aceitar `Content-Length` > 0 no GET | «P2: … Content-Length 5 sem body», «… Content-Length 5 com body», «… Content-Length inválido» |
| M17 | tirar a comparação da versão tentada (`!== tentada`): a margem curta de uso volta a valer para a MESMA revisão depois de um refresh não gravado | «o refresh rodou mas o lease expirou antes do batch — nunca se entrega a credencial antiga» |
| M18 | tirar a releitura do relógio (e a margem de uso) depois do audit da entrega | «o audit da entrega demora mais do que a validade que resta — não se entrega» |
| M19 | depois do audit, verificar só a expiração e não a margem de uso (`<= relogio()` em vez de `<= relogio() + MARGEM_USO_MS`) | «o audit da entrega deixa menos de MARGEM_USO_MS de validade — não se entrega» |
