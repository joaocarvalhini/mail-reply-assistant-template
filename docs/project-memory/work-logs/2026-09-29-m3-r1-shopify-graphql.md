# M3-R1 — adaptador Shopify em GraphQL, e auditoria do Track S — 29/09/2026

Nível 3. Registo factual da migração REST → GraphQL do `comercio/shopify.py`
(branch `feat/m3-shopify-graphql`, a partir de `main` @ `86d4081`) e da auditoria
read-only do Track S que se lhe seguiu. Não é fonte de verdade: o comportamento
está em `comercio/shopify.py` e `test_shopify.py`; a intenção normativa em
`docs/architecture/BETA-ARCHITECTURE.md` (3.1, 7.3, 7.6). Proveniência: pedido
humano da sessão de 29/09/2026 («fechar isoladamente o requisito R1 e parar para
Codex review»). Nada aqui foi aprovado como decisão; ver «Por decidir».

## O que mudou

| Antes (REST) | Depois (GraphQL) |
|---|---|
| `GET orders.json?name=#N&status=any` | `orders(query: "name:#N", reverse: true)`, pág. de 10, teto 50 |
| `GET orders.json?email=E&limit=10` | `orders(query: "email:E", reverse: true)`, teto 10 |
| `GET orders/{id}/fulfillments/{id}/events.json` | `fulfillment(id:) { order, deliveredAt }` (ver «Segundo re-review») |
| `POST /admin/oauth/access_token` | **igual** — o endpoint OAuth não é o Admin API |

Consumidores (todos inalterados): `passagem.py` (`resolver_encomenda`,
`encomenda`, `resumir_encomenda`, `link_admin`), `verificar.py`
(`_obter_token`, `encomenda("0", …)`), `medir_deriva.py`, `reprocessar.py`. O
Protocol `Comercio`, os seis métodos e o dict com as chaves do REST não mudam.
Scope necessário: `read_orders` (o mesmo de antes; `fulfillment` e `events`
aceitam-no). Só `query` — nenhuma `mutation`, e há um teste que o prova.

## Divergências deliberadas

- **`Order.customer` não é pedido.** O objeto Customer é coberto por
  `read_customers` na documentação (`access-scopes`), que a beta não declara
  (7.3). `customer.first_name/last_name` vêm de `billingAddress` (quem pagou;
  não da morada de entrega, que num presente é outra pessoa) e `customer.phone`
  de `Order.phone`. Sem morada de faturação o nome fica vazio e o sinal
  `nome_completo_do_remetente` não dispara: falha para o lado seguro.
- **`contact_email` passa a `None`.** O GraphQL não tem `contactEmail`; o
  equivalente (`customer.defaultEmailAddress`) exige `read_customers`. Uma
  encomenda cujo `contact_email` diferia do `email` deixa de casar por esse
  segundo endereço: mais escalamentos, nunca menos.
- **Filtros exatos por cima da pesquisa.** `name == "#N"` e `email` igual (sem
  diferenciar maiúsculas) aplicam-se ao resultado: a pesquisa da Shopify é
  aproximada, e o `por_email` sozinho decide o nível 3 (revela).
- Menos dados do que o REST: sem objeto `customer` inteiro nem moradas
  completas; só nome de faturação, telefone da encomenda, código postal e
  telefone de expedição.

## Não verificado contra uma loja real

Sem credenciais nesta sessão; a documentação oficial não fecha estes pontos.
Correr `verificar.py` e comparar REST vs GraphQL numa loja de desenvolvimento
antes de confiar:

1. sintaxe `name:#N` e exatidão (o filtro pós-pesquisa protege, mas uma
   pesquisa que não encontre nada escala em silêncio);
2. `orders` sem filtro inclui encomendas arquivadas e canceladas (o REST pedia
   `status=any`; a documentação da query não diz o que é omitido);
3. `billingAddress` nomeia o mesmo que `customer.first_name/last_name` nas
   encomendas reais (taxa de `nome_completo_do_remetente` antes/depois);
4. forma real do erro sem aprovação de dados protegidos (o adaptador falha
   fechado em qualquer `errors` de topo);
5. `requestedQueryCost` real da consulta (`ultimo_custo`); o limite por
   consulta é 1000.

## Correções do Codex re-review (29/09/2026, mesma branch)

Veredicto do Codex sobre `ed03698`: BLOCKED, três blockers. O pedido humano
delimitou-os e proibiu tocar em scopes, `read_customers`, OAuth e Protocol.

- **Paginação (fail-closed).** `_procurar` só devolve quando a Shopify disse
  `hasNextPage: false` ou quando já tem `maximo` correspondências (>1, o que
  chega ao resolver para concluir «vários» e não depende do resto). Teto de
  páginas com mais por ver, `pageInfo` ausente/malformado, `hasNextPage` que não
  é booleano, ou `endCursor` ausente/vazio → `ErroShopify`. O warning
  `shopify-paginacao-truncada` regista só `tipo` (numero|email) e `paginas`,
  nunca o termo (pode ser o email do cliente).
- **Forma do nó.** Estruturais (falta ⇒ `ErroShopify`): `legacyResourceId`,
  `name`, `createdAt` (ISO 8601 com offset), a chave `cancelledAt` (o valor null
  é «não cancelada»), `displayFulfillmentStatus`,
  `currentTotalPriceSet.shopMoney.{amount,currencyCode}`, `fulfillments` (lista;
  vazia é legítima). Opcionais → None: `email`, `phone`,
  `displayFinancialStatus`, `billingAddress`, `shippingAddress`. Um Order só com
  id e nome já se lia como «ainda não expedida».
- **Datas.** O REST devolvia instantes com o offset da loja e os consumidores
  cortavam o dia; o GraphQL (`DateTime`) devolve UTC. Regra: o dia civil é o do
  fuso da loja, `shop { ianaTimezone }` (consulta própria, pedida uma vez por
  instância), aplicado por parsing + `astimezone` — `created_at`, `cancelled_at`
  e `data_entrega` saem no offset da loja; os consumidores leem o dia com
  `fromisoformat`, sem cortar texto. Sem fuso (consulta falha, nome IANA
  desconhecido) **não se inventa um**: as datas ficam None, as linhas «Feita
  em»/«Cancelada em» e a data e o prazo de devolução não se escrevem, e as
  opções de escolha vão sem data (só o número). Regista-se
  `shopify-fuso-indisponivel`; a falha não fica em cache.
- **HTTP.** Sucesso só em 2xx (também no pedido do token); 3xx → `ErroShopify`.

Por confirmar em loja real: (a) que `shop { ianaTimezone }` é legível só com
`read_orders` — a página do objeto Shop não indica scope; se não for, o efeito é
degradar para «sem datas», não falhar; (b) que o REST dava mesmo o offset da loja
(é o comportamento documentado da Shopify, não foi medido aqui). `zoneinfo`
precisa da base IANA do sistema (Linux: `tzdata`; Windows: pacote `tzdata`); sem
ela o resultado é o mesmo, sem datas.

## Segundo re-review do Codex (29/09/2026, mesma branch)

Veredicto sobre `0f81de9`: BLOCKED. Fecha-se só o que ele apontou.

- **Cancelamento conhecido não desaparece.** `cancelledAt` preenchido com o
  fuso da loja indisponível ou inválido levanta `ErroShopify` (o contrato não
  tem «cancelada, dia desconhecido», e `cancelled_at=None` lê-se «não
  cancelada»). `cancelledAt` null continua «não cancelada», com ou sem fuso.
  `resumir_encomenda` nunca omite um cancelamento: sem dia legível escreve
  «Cancelada (data desconhecida)».
- **Paginação que avança.** Guarda os cursores já usados (e o inicial) e recusa
  um `endCursor` repetido (mesmo cursor, ciclo A→B→A); recusa também uma página
  com `hasNextPage` e nenhuma encomenda nova. Deduplica por `legacyResourceId`:
  um duplicado igual conta uma vez (não enche o `maximo`, não cria pluralidade
  falsa); o mesmo id com conteúdo diferente levanta. O teto de páginas fica
  como defesa adicional.
- **Expedições.** `Order.fulfillments` é uma *lista* (2026-01), não uma
  ligação: só aceita `first`, que trunca, e não tem cursor -- não se pagina.
  *(Este mecanismo, baseado só em `fulfillmentsCount`, foi substituído no
  terceiro re-review, abaixo.)*
  Precisam da lista inteira: `resumir_encomenda` (rastreio, transportadora,
  estado, link) e, por cada expedição `delivered`, `data_entrega`.
- **`data_entrega` por `deliveredAt`.** Elimina a ligação de eventos (que teria
  de se percorrer inteira para provar que não há um `DELIVERED` mais adiante);
  ninguém mais consome eventos. `Fulfillment.deliveredAt` é `DateTime` anulável
  («The date that this fulfillment was delivered»); null ⇒ sem data, sem prazo
  (lado seguro). Converte-se para o dia da loja como antes.
- **Estado desconhecido.** `displayFulfillmentStatus` tem de ser um dos 10
  valores de `OrderDisplayFulfillmentStatus` (2026-01); qualquer outro levanta em
  vez de virar «ainda não expedida». Mapeamento REST inalterado (fulfilled,
  partial, restocked; os restantes conhecidos → None).

Por confirmar em dev store (fora do âmbito do patch): que `deliveredAt` vem
preenchido quando o REST tinha um evento `delivered` (a documentação só o descreve
numa frase; se vier null a linha da data e o prazo deixam de sair -- falha
segura, mas há perda face ao REST); que `fulfillmentsCount` e `first: 251` são
aceites com `read_orders` e cabem no custo (1000 pontos); e que a lista sem
`first` não seria de facto completa (a documentação não o diz, por isso não se
depende disso).

## Terceiro re-review do Codex (29/09/2026, mesma branch)

Veredicto sobre `669704a`: BLOCKED, só a completude/coerência das expedições.

- **Completude não depende do count.** `count == len(lista)` não prova nada (a
  Shopify avisa que uma escrita recente pode não estar numa contagem EXACT, e
  a lista pode trazer ids repetidos). A prova é a sonda `limite + 1`: a página
  pede `fulfillments(first: 11)` para aceitar até 10; se voltam ≤ 10, o 11.º não
  existe nesse instantâneo; se volta 11, houve truncagem. Só a semântica de
  «Truncate the array result to this size» é assumida.
- **Segundo pedido, integral, e mesma regra.** Com a sonda cheia, a encomenda
  pede-se sozinha (`order(id:)`, mesmos campos, `fulfillments(first: 251)`):
  aceita-se até 250; 251 devolvidas ⇒ sem prova ⇒ `ErroShopify` (não se aceita
  250 só porque o count diz 250). Se a API recusar o 251 (custo, limite), falha
  igualmente fechado: caso raro, sem dados parciais.
- **Ids.** Todo `legacyResourceId` vindo do payload (expedição, encomenda,
  segunda resposta, resposta da entrega) passa por `_id_shopify`: UnsignedInt64
  estrito, isto é, int real (sem bool) ou texto só de dígitos ASCII, forma
  canónica (sem sinal, espaços, ponto, expoente nem zeros à esquerda), entre 1 e
  2**64-1, validado antes de converter (`int(9001.9)` dava 9001). Os ids das
  expedições são distintos; repetidos ⇒ erro, e nunca
  contam para completar um limite. Uma expedição sem id, antes tolerada,
  passa a levantar.
- **`fulfillmentsCount` fica como verificação adicional:** tem de ser EXACT e
  igual ao número de expedições lidas, senão levanta (discordância = erro).
- **Um só instantâneo.** A encomenda final sai *apenas* da segunda resposta,
  validada por inteiro em `_encomenda_de` (id, nome, datas, cancelamento,
  estado, preço, expedições, contagem) e confirmada como a mesma Order (id).
  Nada se copia da primeira para dentro dela. Race entre as duas consultas:
  ganha a segunda, se for coerente por si (mesmo com menos expedições);
  incoerente ⇒ erro; nunca um híbrido.

Sem alterações: `deliveredAt` (sem events), fuso, `name:#N`, `status=any`,
scopes. A `fulfillmentsCount` e o `first: 251` continuam por confirmar em dev
store (custo ≤ 1000 pontos; se falhar, o caso das >10 expedições escala).

## Track S — auditoria read-only (documentação oficial, 29/09/2026)

**Facto do repo vs. requisito externo atual.**

Satisfeito (repo): R1 em código, pendente de review e merge; só leitura;
scopes mínimos (`read_orders`); `embedded = false`; sem `use_legacy_install_flow`.

Falta tecnicamente (repo; tudo M3, nada iniciado nesta frente):
- OAuth por authorization code + callback com `state` e HMAC. Hoje só existe o
  `client_credentials`, que a Shopify limita a apps e lojas da mesma organização.
- Tokens offline **expiráveis** (1 h, refresh de 90 dias): obrigatórios para apps
  públicas em pedidos ao GraphQL Admin API a partir de 01/01/2027. O corretor de
  credenciais (3.13) já os prevê; o adaptador ainda não renova.
- Webhooks de conformidade (`customers/data_request`, `customers/redact`,
  `shop/redact`) com verificação HMAC (401 se inválido) — obrigatórios a
  qualquer app pública, mesmo sem guardar dados pessoais; falta o endpoint e as
  `compliance_topics`. Falta também definir que dados de encomenda o registo por
  loja retém (`confianca_encomenda`, `dossie_*` gerados pelo modelo) e como se
  respondem os pedidos por cliente.
- Política de privacidade publicada (não existe no repo) — R5.
- `shopify.app.toml` de referência é o de uma app por loja: `client_id`,
  `application_url` e `redirect_urls` vazios, sem subscrições de conformidade.
- Versão da API `2026-01` (adaptador) vs `2026-07` (manifesto): alinhar; uma
  submissão com API a menos de 90 dias de ser descontinuada não é aceite.
- R4 (Billing, `appPurchaseOneTimeCreate`) e o resto de M3 fora desta frente.

Administrativo / externo (humano):
- Conta e organização Partner; criar a app com distribuição pública; declarar
  os scopes no Partner Dashboard.
- **Protected Customer Data:** o código lê email, telefone, nome e código
  postal de encomendas — campos de **nível 2** (nome, morada, email, telefone).
  A Shopify classifica encomendas e expedições como dados de cliente. Numa app
  pública exige revisão nos dois níveis (custom apps têm-nos sempre; lojas de
  desenvolvimento dispensam a revisão). Pede-se em API access requests →
  Protected customer data → motivos por campo → formulário «Data protection
  details» → submissão. Requisitos: nível 1 (mínimo necessário, transparência,
  finalidade, retenção, cifra em repouso e em trânsito, acordos de privacidade
  com o lojista) e nível 2 (backups cifrados, teste separado de produção, DLP,
  acesso restrito do staff, palavras-passe fortes, registo de acessos, resposta a
  incidentes). As páginas consultadas não tratam do envio destes dados a um
  modelo de IA de terceiros; o formulário terá de declarar a Anthropic como
  subprocessador.
- **`read_all_orders`:** não declarado; é scope que exige aprovação da Shopify
  (Partner Dashboard → API access → Access requests → justificar; declarar antes
  de aprovado dá erro de validação). Sem ele só há os últimos 60 dias (numa loja
  medida, ≈ 1 caso em 10 fora da janela). A 7.3 fixa `read_orders` e nada mais,
  por isso pedi-lo é decisão humana, não deste trabalho; **não bloqueia**
  começar a revisão.
- Ecrã de submissão: screencast do onboarding, instruções de teste e credenciais
  válidas, texto da listagem.
- Tempo de revisão da Shopify (terceiro; as páginas consultadas não dão prazos).
- Confirmar no Partner Dashboard o veículo «listagem por link direto» que a 7.6
  assume: as páginas consultadas descrevem só três modelos (público na App Store,
  custom, Admin descontinuado) e não descrevem distribuição pública sem listagem.

Blockers para **começar** a revisão: OAuth por authorization code + tokens
expiráveis, endpoints de conformidade, política de privacidade e app pública
criada com `client_id` real; a decisão sobre o que se retém por cliente. Não
bloqueiam começar o pedido de PCD nem a conta Partner, que são passos humanos
independentes do código.

Fontes (todas shopify.dev): `docs/api/admin-graphql/2026-01/objects/{Order,Customer,Fulfillment,FulfillmentEvent}`,
`.../queries/{orders,fulfillment}`, `docs/api/usage/{access-scopes,rate-limits}`,
`docs/apps/launch/{protected-customer-data,distribution}`,
`docs/apps/launch/shopify-app-store/app-store-requirements`,
`docs/apps/build/privacy-law-compliance`,
`docs/apps/build/authentication-authorization/access-tokens/offline-access-tokens`,
changelog «Starting April 2025, new public apps submitted to Shopify app store
must use GraphQL». A regra é para apps públicas **submetidas à App Store**;
apps «unlisted» existentes ficaram isentas (staff, 24/03/2025), as novas não.

## Por decidir (não aprovado)

- Se `contact_email`/`customer` justificam declarar `read_customers` (o pedido
  desta frente proibia-o) — depende de a comparação em loja real mostrar perda.
- Se se pede `read_all_orders` para a beta.
- Se 7.3 («os campos de identidade usados vêm no payload da encomenda») e 7.6
  («três chamadas») devem ser corrigidas: no GraphQL há quatro documentos (encomendas, expedições, entrega, fuso) e a
  identidade vem de faturação e telefone da encomenda, não do objeto `customer`.
