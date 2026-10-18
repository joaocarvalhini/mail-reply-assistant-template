# Contrato da API — M0 e M1

Contrato escrito antes de os workstreams A (dashboard) e B (agentes)
trabalharem em paralelo (BETA-ARCHITECTURE.md §13). O que aqui está é o que os
módulos de `src/` implementam e os testes verificam. A arquitetura canónica
manda; este ficheiro fixa a forma do fio.

## Dois planos, duas fronteiras

| | Plano da app | Plano de agente |
|---|---|---|
| Hostname | `app.<dominio>` | `agente.<dominio>` |
| Fronteira | Cloudflare Access (Everyone + OTP) | nenhuma — só bearer (única exceção: `POST /v1/shopify/webhooks`, só HMAC do corpo; ver §«Webhooks Shopify») |
| Quem chama | browser do lojista | `sincronizar.py`, `provisionador.py` |
| Identidade | `identity(request)` → JWT do Access | `AGENT_TOKEN` / `HOST_TOKEN` |
| Autorização | `memberships` | âmbito derivado do token |

Regras que não se contornam:

- um `store_id` vindo do browser nunca autoriza; toda a leitura e escrita
  resolve por `memberships(user_id, store_id)` — `exigirMembership()`;
- a loja de um pedido de agente deriva-se do token; um `store_id` no corpo só
  serve para validar contra a derivada e rejeitar divergência —
  `validarLojaDeclarada()`;
- o token da loja A nunca alcança a loja B; um `HOST_TOKEN` não acede a dados
  de loja nenhuma;
- erros são códigos curtos e mensagens seguras; internals nunca saem.

## Plano da app

`identity(request, { teamDomain, audience })` verifica
`Cf-Access-Jwt-Assertion` (RS256 contra o JWKS do team domain, com `iss`,
`aud` e `exp`). Devolve `{ id, email }`; `espelharPerfil()` mantém o espelho
em `users`. Sem JWT válido: 401. Não há outro caminho de autenticação.

As rotas de M1, todas atrás do Access e todas resolvidas por membership:

| Endpoint | Contrato |
|---|---|
| `POST /api/claim` | corpo `{ token }` — **no corpo, nunca no caminho nem na query**: um `/claim/<token>` chega a logs, ao redirect do Access, a histórico e a Referer. Consome o claim e cria loja + membership `owner`. Responde `{ estado: criada \| ja_existia \| replay, loja }`. Os casos do claim (abaixo) mantêm-se: 404 indistinguível, 403 sem revelar o endereço. |
| `GET /api/lojas` | `{ lojas: [{ id, slug, nome, estado, papel }] }` — só as do utilizador. Sem membership nenhuma: lista vazia, sem ids alheios. |
| `GET /api/lojas/<store>/wizard/loja` | `{ loja, revisao_atual, passo, por_responder, provisionamento }`. `passo` é **derivado** (§11.1): `{ completo, bloqueantes_em_falta[], criticos_por_confirmar[], campos[] }`. Sem revisão nenhuma, os campos chegam pré-preenchidos pelo onboarding, em estado `indicado`. |
| `POST /api/lojas/<store>/wizard/loja` | corpo `{ base_revision, campos: { <chave>: { valor, estado } } }`. Grava a revisão `base_revision + 1`; base velha → **409**. Quando o passo fecha, cria o provisioning job. Responde `{ revisao_atual, passo, provisionamento }`. |
| `GET /api/lojas/<store>/comandos` | (M2-F) `{ runtime, comandos }`: o `runtime` reportado (o mesmo do wizard, com `pausada`) e os 10 comandos mais recentes da loja. Ver §«Pausar e retomar». |
| `POST /api/lojas/<store>/comandos` | (M2-F) corpo fechado `{ tipo: pausar \| retomar, chave }`. `201 { comando, replay: false }` para um comando novo; `200 { comando, replay: true }` para a mesma `chave`. Ver §«Pausar e retomar». |
| `GET /api/lojas/<store>/shopify/instalar` | (MRA-03) início do OAuth da Shopify. **Navegação de topo, não `fetch`**: responde `302`. Ver §«Instalação Shopify». |
| `GET /api/shopify/callback` | (MRA-04) o regresso da Shopify: troca o `code` no servidor, guarda o token cifrado, associa a shop à loja do fluxo e responde `302` para `/lojas/<store>`. **Sem `<store>` no caminho**: a loja vem do cookie assinado do state e a membership é revalidada. É o `SHOPIFY_REDIRECT_URI`. Ver §«Callback Shopify». |
| `GET /api/lojas/<store>/integracoes` | (MRA-07) o estado **derivado e sanitizado** das integrações da loja: `{ shopify: { estado, shop?, ligada_em? } }`. Só leitura, `Cache-Control: no-store`. Ver §«Estado das integrações». |

Um `store_id` desconhecido e um `store_id` sem membership devolvem o **mesmo
404** — 403 confirmaria que a loja existe. Conclusão do passo, revisão atual e
criação do job são decididas no servidor; o browser não é autoridade sobre
nenhuma delas.

Estados de um campo (vocabulário de `admissao/campos.py`): `desconhecido`,
`indicado`, `confirmado`, `nao_aplicavel`. O passo 1 fecha quando todos os
bloqueantes têm valor utilizável e nenhum campo crítico aplicável está apenas
`indicado` — as regras de `em_falta_bloqueante()` e `criticos_por_confirmar()`,
aplicadas à desired config.

## Plano de agente

Autenticação: `Authorization: Bearer <token>`. A APP D1 guarda só o hash
SHA-256; o valor em claro vive no host.

| Endpoint | Token | Contrato |
|---|---|---|
| `POST /v1/estado` | agente | corpo `situacao/1` (o formato que `situacao.py --json` já produz) + métricas agregadas + projeções. A loja é a do token. **M2-E Pass 1 liga só o `situacao/1`** (abaixo); métricas e projeções ainda não têm formato e são recusadas. |
| `POST /v1/utilizacao` | agente | **(BR-01)** reporte `utilizacao/1` (§«Lease e reporte de utilização»), corpo de chaves fechadas (`store_id` incluído é `400`). Liquida a lease indicada (SETTLE + RELEASE) e responde `200 { "estado": "liquidada" \| "ja_liquidada" }` — a lease seguinte NÃO vem aqui, pede-se por `GET /v1/lease`. `400` reporte inválido, sem corpo ou com query; `404` lease desconhecida ou de outra loja (indistinguíveis); `409` reporte acima da lease, divergente de uma liquidação já registada, ou tardio de uma lease já fechada como perdida. A loja é a do token. `Cache-Control: no-store`. |
| `GET /v1/comandos` | agente | a tentativa em voo da loja do token (FIFO, no máximo uma): reclama a cabeça `pending` → `running` com `claim_nonce` e lease, ou reentrega a mesma tentativa enquanto a lease vive. `204` sem nada a entregar. Ver §«Comandos de loja». |
| `POST /v1/comandos/<id>/resultado` | agente | resultado da tentativa viva (`claim_nonce` obrigatório no corpo); idempotente por tentativa — a reentrega do mesmo resultado com o mesmo nonce confirma sem escrever; nonce stale ou resultado divergente é `409`; outra loja é `404`. Ver §«Comandos de loja». |
| `GET /v1/credenciais` | agente | **(MRA-06, só Shopify)** `{ "shopify": { "access_token", "expires_at" }? }` — `expires_at` é `null` num token não expirável; a chave `microsoft` ainda não existe (omitida) e uma chave ausente significa «sem credencial». `Cache-Control: no-store`, `Pragma: no-cache`, sem `Set-Cookie`. Só material de curta duração, só da loja do token; query ou corpo são `400`. O refresh faz-se no Worker. Cada entrega entra no audit_log — nunca valores. Ver §«Entrega de credenciais (MRA-06)». |
| `GET /v1/lease` | agente | **(BR-01)** lease em vigor da loja do token: `200 { lease_seq, montante_micros, moeda_comercial, expira_em }`, ou `204` sem corpo se não houver crédito utilizável (abaixo do mínimo útil, ou com leases por reportar). Emite uma lease nova se não houver nenhuma em vigor e houver crédito; repetido enquanto a lease vive devolve a MESMA, sem a prolongar. `Cache-Control: no-store`. A loja é a do token: query ou corpo são `400`. `401`/`403`/`405` como as outras rotas de loja. |
| `POST /v1/shopify/webhooks` | **nenhum — HMAC** | (MRA-05, R5) webhooks da Shopify: `customers/data_request`, `customers/redact`, `shop/redact`, `app/uninstalled`. Autenticado SÓ pelo HMAC-SHA256 base64 do corpo cru (`X-Shopify-Hmac-Sha256`); nunca lê o `Authorization`. Responde `200` de corpo vazio, igual para qualquer shop. Ver §«Webhooks Shopify». |
| `POST /v1/provisioning/claim` | host | claim atómico e server-side: atribui no máximo um job `pending` do pool do host. O contrato do corpo é fechado — **ausente ou `{}`**; `null`, array, escalar ou qualquer campo (nomear loja incluído) é `400`. Resposta `200` (abaixo) ou `204` sem trabalho, com `Cache-Control: no-store`. |
| `POST /v1/provisioning/<job>/passo` | host | progresso (`passo` nomeado, alfabeto `[a-z0-9_-]`, **mais `claim_nonce` obrigatório no corpo** — a identidade da tentativa, recebida no claim; em falta é `400`). Só o host dono do job: outro host recebe `404`. A escrita é condicional (`id` + `host_id` + `estado = 'running'` + `claim_nonce` na própria statement): a guarda de ownership e de tentativa é a escrita, não uma leitura prévia. Um nonce de tentativa morta — mesmo do mesmo host — é `409` e nunca altera o passo da tentativa ativa. Id percent-encoded inválido é `400`. |
| `POST /v1/provisioning/<job>/resultado` | host | resultado final (`succeeded`/`failed`, `erro` opcional sem segredos, **mais `claim_nonce` obrigatório no corpo**). Idempotente **por tentativa** (`job_id` + `claim_nonce`): a reentrega do mesmo resultado com o mesmo nonce confirma sem reexecutar; divergente na mesma tentativa é `409`; um nonce de tentativa anterior nunca fecha a tentativa ativa nem é tratado como retry idempotente — é `409`. Mesma escrita condicional do passo: de dois resultados em corrida só um vence. O job terminal **fica com o `claim_nonce` gravado** — é contra ele que a reentrega é reconhecida; o sweep só o limpa quando a tentativa morre sem resultado aceite. O `erro` é truncado a 500 caracteres e qualquer sequência com a FORMA de um token (base64url, **43 ou mais caracteres, sem fronteiras de palavra** — colado a outro texto também é redigido) é redigida **antes** do truncamento — o control plane só conhece o hash, por isso a redação é pela forma, e um host que inclua o seu próprio `AGENT_TOKEN` numa mensagem de erro não o vê em D1 nem no dashboard. |

**`POST /v1/estado` (M2-E Pass 1).** O corpo é o documento `situacao/1` tal
como o `situacao.py --json` o produz — não há envelope nem segundo formato.
Fail-closed, sempre `400` sem escrever nada: corpo ausente ou não-objeto,
`contrato` diferente de `situacao/1`, qualquer chave de topo fora do
documento (`store_id`/`loja_id` incluídos — a loja nunca vem do corpo),
`configuracao.regime` fora de `ensaio|producao`, `dry_run`/`viva` não
booleanos, `saude` fora de `parada|degradada|ok` ou incoerente com `viva`,
`estado` que não seja código curto, `pausada` presente e não booleano (M2-F),
`em` fora da forma `AAAA-MM-DDTHH:MM:SSZ`
ou mais de 5 min no futuro do relógio do control plane. O campo `loja` (o
slug, nome da pasta no host) valida contra a loja do token: divergência é
`403`. A projeção vai para `store_runtime_state` por UPSERT condicional a
`em`: o replay do mesmo documento é idempotente e um documento mais antigo
não sobrepõe um mais novo. Resposta `200 { "projecao": "atualizada" |
"obsoleta" }` — `obsoleta` não é erro, não há nada a reenviar. Só se projeta
saúde, estado da passagem, regime, `dry_run`, `pausada` (M2-F; opcional no
documento — sem ele a projeção fica `null`, desconhecido) e última passagem; `caixa`,
`ultimo_erro`, custos e contagens não saem do host para D1. Um relato não é
evento de audit.

No dashboard, `GET /api/lojas/<store>/wizard/loja` passa a trazer `runtime`:
`{ online, ultima_sincronizacao, situacao_em, ultima_passagem, estado, saude,
regime, dry_run, pausada }`, lido só de `store_runtime_state`, ou `null` enquanto o
host não reportou — mesmo com revisão desired gravada, provisioning job
concluído ou comandos pendentes. `online` é `ultima_sincronizacao` (relógio
do control plane) há menos de 15 minutos.

**Comandos de loja (M2-E).** Decisão «M2-E command delivery semantics»,
aprovada por João Carvalho em 2026-09-28, âmbito comandos de loja / plano de
agente — fecha o gate M2-E dos comandos (BETA-ARCHITECTURE §5, onde estão as
razões). O provisioning mantém a sua semântica sem alteração.

`command_id` é o efeito lógico, para sempre; `claim_nonce` é a tentativa de
entrega — UUID (`crypto.randomUUID()`, o mesmo formato do provisioning).
Constantes: lease **15 min**, **3 tentativas**, recuo **5** e depois **15**
min contado a partir do fim da lease perdida; `resultado` até **4 KB**
serializado; `erro` até **500** caracteres depois da redação.

`GET /v1/comandos` — sem corpo e sem query string (query presente → `400`).
Resposta `200` com `Cache-Control: no-store`:

```json
{ "comandos": [ { "id": "...", "tipo": "...", "payload": { },
                  "claim_nonce": "<uuid>", "lease_expira_em": "<ISO>",
                  "tentativa": 1 } ] }
```

No máximo um elemento na beta: FIFO, **um comando em voo por loja** — a
cabeça é o comando em `pending`/`running` com a menor `queue_seq`, e uma
cabeça em recuo bloqueia os seguintes. A `queue_seq` é a ordem de
ENFILEIRAMENTO, persistida e explícita: atribuída quando o comando entra na
fila (`enfileirarComando`, `MAX + 1` dentro da própria statement do
`INSERT`, com índice único como backstop — criações concorrentes nunca
empatam), e é a mesma ordem na seleção da cabeça e na guarda do claim. O
`rowid` implícito nunca entra na ordem em runtime (não é identidade
contratual e um `VACUUM` pode renumerá-lo). Um comando não terminal sem
`queue_seq` (escrito fora de `enfileirarComando`) não tem posição conhecida
e por isso **não pode ser ultrapassado**: é fail-closed — fica à cabeça da
fila da sua loja, nunca é entregue (não se inventa ordem nem se reordena) e
bloqueia os seguintes dessa loja, na seleção e na guarda do claim, até o
sweep o fechar pelo fluxo normal (TTL, ou esgotamento se estava `running`);
outras lojas não são afetadas. Um
`running` sem lease (linha anterior à migration 0005, ou escrita fora do
caminho normal) é tratado pelo sweep como lease perdida, contada a partir do
início da tentativa: nunca prende a fila. `204` (também `no-store`) quando não há nada a entregar,
incluindo a cabeça em recuo. Reclamar a cabeça é UMA escrita condicional
(`pending → running`, UUID novo, `attempts + 1`, `started_at`,
`lease_expires_at = agora + 15 min`): dois `GET` concorrentes nunca criam duas
tentativas. Com a lease viva, o `GET` reentrega a MESMA tentativa (mesmo
nonce, mesma `lease_expira_em`) e **não prolonga a lease** — uma resposta
perdida não cria tentativas órfãs. A lease perdida é tratada pelo sweep, à
entrada dos dois endpoints: `attempts ≥ 3` → `failed` («tentativas esgotadas
sem resultado»); TTL `expires_at` atingido → `expired`; senão → `pending`,
nonce limpo, `available_at` com o recuo. Só então um `GET` pode criar uma
tentativa nova, com nonce novo. `expires_at` é SÓ o TTL do comando — a lease
tem coluna própria. Terminais nunca voltam a `pending` nem são entregues.

`POST /v1/comandos/<id>/resultado` — corpo fechado:

```json
{ "claim_nonce": "<uuid>", "estado": "succeeded" | "failed",
  "resultado": { }, "erro": "..." }
```

`resultado` e `erro` são opcionais; `erro` só com `failed`. Antes de
persistir, o `resultado` passa pela redação por nome de chave
(`segredos.redigir`) e pela redação pela FORMA de credencial em todo o texto;
o `erro` é redigido pela forma e SÓ depois truncado. A comparação de
idempotência é feita sobre os valores já redigidos, em forma canónica (a ordem
das chaves não conta).

| Resposta | Quando |
|---|---|
| `200 { ok: true, estado }` | a tentativa viva (`id` + loja do token + `running` + `claim_nonce`) foi fechada |
| `200 { ok: true, idempotente: true, estado }` | comando terminal fechado pelo MESMO nonce, com o MESMO resultado — nada é escrito |
| `400` | corpo não-objeto, chave fora do contrato, `claim_nonce` que não seja UUID canónico, `estado` desconhecido, `erro` sem `failed` ou não texto, `resultado` não-objeto ou acima de 4 KB, id mal codificado |
| `404` | comando inexistente ou de outra loja — indistinguíveis |
| `409` | nonce stale; comando `pending`; comando fora de `running` com nonce diferente; tentativa invalidada pelo sweep; terminal com resultado divergente |
| `413` | corpo acima de 16 KB |

Uma falha transitória não se reporta: o host não faz POST, a lease expira e o
retry é do sweep. `failed` é definitivo; repetir é um comando novo.

Audit: o fecho grava `comando.resultado` no MESMO batch da transição (guarda
da transição + `NOT EXISTS`); o sweep grava `comando.falhado` (esgotamento) e
`comando.expirado` (TTL) na mesma unidade da transição, sem duplicados em
sweeps concorrentes. O audit leva só `{ estado, tentativa }` ou o motivo do
sweep — nunca `AGENT_TOKEN`, `HOST_TOKEN`, `claim_nonce`, payload, resultado
nem erro.

**Invariante replay-safe.** O transporte não promete exactly-once para
efeitos arbitrários — entre «o efeito externo aconteceu» e «a prova local foi
persistida» há uma janela inevitável. Só podem ser executados por este
mecanismo comandos com executor replay-safe: idempotente/convergente por
natureza (ex.: «garantir PAUSADO=true») ou protegido por uma guarda de
idempotência específica. Do lado do host (M2-E Pass 2): um efeito provado por
`command_id` nunca é reexecutado por causa de um nonce novo — fecha a
tentativa atual com o resultado persistido; `2xx` → ack; `404`/`409` → a
tentativa fica stale localmente, nunca é reexecutada, e espera-se pela
entrega seguinte.

Implementação do host: `sincronizar.py` (por loja, `sincronizar@<slug>`,
`AGENT_TOKEN` + `AGENTE_URL` do `env/<slug>.env`, nunca o `HOST_TOKEN`) e o
ledger `estado/<slug>/comandos.db` (`nucleo/livro_comandos.py`, separado do
ledger de provisioning). Ordem: executor replay-safe → desfecho persistido
(durável) → `POST` do resultado → ack. Rede, timeout, `429`/`5xx` deixam o
ack pendente — o run seguinte reenvia o MESMO desfecho, sem reexecutar;
`401`/`403` é configuração (fail closed). Um tipo sem executor no host fecha
`failed` sem side effect; uma entrega fora da forma não é registada nem
reportada (a lease expira).

**Pausar e retomar (M2-F).** O primeiro comando de ponta a ponta. Usa o
canal acima tal e qual — sem segunda fila nem segunda máquina de estados.

*Emissão (plano da app).* `POST /api/lojas/<store>/comandos`, atrás do
Access e da membership (sem membership ou loja inexistente: o mesmo `404`).
Corpo fechado `{ "tipo": "pausar" | "retomar", "chave": "<uuid v4>" }` —
qualquer outro campo (`store_id`, `id`, `payload`…), outro tipo ou uma chave
fora da forma canónica (minúsculas) é `400` sem escrever nada. O **id do
comando nunca vem do browser**: é `cmd-` + os primeiros 32 hex de
`sha256(<store_id> "\n" <chave>)`. A mesma chave na mesma loja é o mesmo
comando: `200 { comando, replay: true }` com o estado atual, sem segunda
linha nem segundo audit (também em pedidos concorrentes — a colisão na
PRIMARY KEY desfaz o batch e responde-se com o vencedor); a mesma chave
com o outro tipo é `409`; a mesma chave noutra loja é outro id. Um comando
novo entra pela fila (`statementEnfileirar`, com `queue_seq`), payload `{}`,
TTL de 24 h, no MESMO batch que o audit `comando.emitido` (`ator` = o
utilizador, `depois = { tipo }` — nunca a chave). Qualquer membro da loja
pode pedir. O pedido não é decidido pela projeção: um `pausar` sobre uma loja
já vista como pausada é aceite (no host é um no-op convergente).

*Leitura.* `GET /api/lojas/<store>/comandos` corre o sweep do canal antes
(um pedido cujo TTL passou com o host em baixo aparece `expired`) e devolve
`{ runtime, comandos: [{ id, tipo, estado, tentativas, erro, criado_em,
iniciado_em, terminado_em, expira_em }] }`, do mais novo para o mais antigo.
Nunca sai payload, resultado, `claim_nonce`, lease nem `queue_seq`. O `erro`
é o `last_error` já redigido (host e control plane).

*Estado real.* «A loja está pausada» é SÓ `runtime.pausada`, que vem do
`situacao/1` do host — nunca do pedido nem do resultado do comando. `null`
é um host que não o reporta (anterior ao M2-F). O dashboard mostra o botão
pelo estado real e o pedido à parte, como pedido.

*Efeito (host).* Executores replay-safe no `sincronizar.py`: `pausar`
garante a marca `estado/<slug>/pausada` e `retomar` garante a ausência dela
(`nucleo/pausa.py`, escrita atómica e durável). Payload não vazio → `failed`
(«payload do comando fora da forma»); a marca existir mas não ser ficheiro
→ `retomar` `failed`; erro de disco → falha transitória (sem POST; a lease e
o sweep governam o retry). Resultado `{ "pausada": true | false }`. Pausar
não toca no env da loja, no `loja.toml`, no regime, no `DRY_RUN`, nas bases
nem nos timers; as entradas do trabalho agendado — passagem, aquecer,
perguntas (`--perguntar`) e fecho do ciclo (`--fechar-ciclo`) — saem com 0
depois de carregar a configuração e antes de abrir a base ou a rede; a
`manutencao` (cópia + purga RGPD) continua. Uma passagem já em curso
termina. Na dúvida (a marca não se consegue ler), a loja conta como pausada.

*Sem estado aceite, sem comandos.* O `sincronizar.py` só pede comandos
(`GET /v1/comandos`) numa invocação em que o `POST /v1/estado` foi aceite
(2xx). Rede, `5xx`, `400` (contrato recusado) ou estado local indisponível
adiam os comandos para o timer seguinte. Depois de um efeito executado, o
estado é reportado outra vez na mesma invocação — o dashboard confirma sem
esperar 2 minutos.

*Ordem de deploy.* Migração `0006` → Worker (aceita `pausada`, que é
opcional) → runtime do host. Um host M2-F contra um Worker anterior teria
o `situacao/1` recusado (`400`, chave desconhecida) — e, pela regra acima,
não executaria comandos.

Corpos do plano de agente têm limite de 16 KB **em bytes, aplicado durante a
leitura do stream** — um corpo chunked sem `Content-Length` não contorna o
limite, e um `Content-Length` inválido é `400` (nunca um número estranho
aceite). No plano da app o limite é 512 KB, com a mesma semântica.

A configuração que impede o hostname de agente de servir a SPA/assets (rota
path-qualified, nunca `custom_domain`) é verificada em
`tests/wrangler-agente.test.js` sobre o `wrangler.toml` versionado: uma rota
incompatível futura falha em teste, não em produção. O guard é fail-closed:
a chave `route` SINGULAR — string ou inline table, no topo ou dentro de
`[env.X]`, forma que o wrangler aceita mas o guard não suporta — FALHA o
teste, porque o contrato operacional tem uma única forma canónica (`routes`)
que o guard compreende integralmente. A deteção é estrutural: cabeçalhos
`[...]`/`[[...]]` e chaves (também dentro de inline tables) são lidos como
caminhos de chave TOML — whitespace, segmentos entre aspas e chaves
pontuadas incluídos — e qualquer segmento `route` falha; um segmento
`routes` só é aceite nas formas canónicas `routes = [...]` (chave nua) e
`[[routes]]` exato, que o guard lê e valida. `[env.X.route]`, `[ route ]`,
`"route" =` ou `[[env.X.routes]]` falham todos. E o path só conta como
confinado na forma canónica exata `/v1/*` (casing exato, sem segmentos ambíguos nem
percent-encoding — o que não se prova canónico é violação, sem normalização
silenciosa). A presença de `wrangler.json`/`wrangler.jsonc` — configuração
que o guard não sabe ler — falha igualmente: não pode haver uma migração
silenciosa de formato que deixe o guard cego às rotas.

Resposta do claim (M2-B, M4): o job fica `running` com lease de 30 minutos;
expirada sem resultado, volta a `pending` e conta tentativa. O retry é o de
§5: **bounded, com recuo crescente** — entre tentativas o job fica `pending`
com `available_at` no futuro (5 min depois da 1.ª tentativa, 15 depois da
2.ª) e o claim não o vê antes disso; esgotadas as 3 tentativas, a lease
estourada faz a transição terminal para `failed` (visível, com `last_error`
curto). Uma tentativa nova **recomeça do passo 1**: o claim limpa `passo` e
`last_error` da tentativa morta — e o sweep também limpa `passo` quando o
reenfileira, para o dashboard nunca mostrar o progresso de uma tentativa
morta durante o recuo.

**`expires_at` tem duas semânticas, conforme o estado do job:** num job
`pending` é o TTL absoluto do provisioning job (7 dias a contar da criação);
num job `running` é o fim da lease atual. `available_at` é o recuo entre
tentativas (só em `pending`).

```json
{ "job": { "id": "...", "tipo": "provisionar", "lease_expira_em": "...",
           "claim_nonce": "<uuid desta tentativa>",
           "payload": { "versao": "provisionar/3", "slug": "...", "nome": "...",
                        "desired_revision": 1, "agent_token": "<em claro, uma vez>" } } }
```

**O `claim_nonce` é o identificador oficial da tentativa** (decisão fechada no
hardening M2-A/M2-B). Cada claim vencedor gera um nonce único, devolvido aqui
juntamente com o job e o token. **Não é credencial** — a autenticação continua
a ser exclusivamente o `HOST_TOKEN` — e por isso pode viajar no protocolo
host/control-plane; não aparece no dashboard, em URLs, em logs desnecessários
nem no audit como segredo. O host devolve-o no corpo do POST de passo e do
POST de resultado; o servidor só aceita essas escritas quando `id` +
`estado = 'running'` + `host_id` do autenticado + `claim_nonce` batem todos —
uma mensagem atrasada da tentativa anterior do MESMO host nunca atua sobre a
tentativa nova, e retries HTTP da MESMA tentativa usam o mesmo nonce recebido
no claim. O execution ledger do runtime (§5) é keyed por
(`job_id`, `claim_nonce`), nunca só por `job_id`.

**404/409 encerram a tentativa.** Nos pedidos de passo e de resultado de uma
tentativa que o host conhece (`job_id` + `claim_nonce`): `2xx` é aceite ou
confirmação; `404` ou `409` significam que essa tentativa está morta — o job
voltou a `pending` e foi reclamado por outro host (404), ou o mesmo host
ganhou uma tentativa nova com nonce diferente, ou a tentativa já não
corresponde ao estado atual (409). O host **não** continua a reenviar
indefinidamente: marca localmente `(job_id, claim_nonce)` como tentativa
encerrada/stale, **não** reexecuta essa mesma tentativa, e só volta a
executar o job depois de um claim novo com nonce novo. Enquanto a tentativa
continua viva no control plane, a reentrega do mesmo resultado persistido
com o mesmo nonce é idempotente (até ACK); depois de um 404/409 por perda de
ownership/tentativa não há ACK possível para essa tentativa — finaliza-se
localmente como stale. (O ledger que grava esta marcação é M2-C; aqui fica
congelada a semântica.)

**O `agent_token` é cunhado no claim, não na criação do job (M4).** Cada claim
vencedor gera um token NOVO (CSPRNG), revoga o(s) token(s) ativo(s) anterior(es)
da loja — tudo no mesmo batch tudo-ou-nada: job `running` com lease, revogação,
token novo (só o hash) e o audit da atribuição são UMA unidade, e uma falha em
qualquer uma das quatro escritas (incluindo telemetria/audit) faz rollback da
entrega inteira em vez de deixar um estado a meio. A identidade da entrega é um
`claim_nonce` (UUID) gerado por tentativa e gravado só pelo statement que ganha
a transição `pending -> running`; as escritas de token e o audit exigem
igualdade exata desse nonce — `host_id` não chega, porque dois claims
concorrentes do MESMO host deixam o job running com o mesmo `host_id`. Quem
perde uma corrida de claim — mesmo do mesmo host, mesmo no mesmo milissegundo —
grava zero linhas em todas as statements: não revoga nem cria token nenhum. O
plaintext sai UMA vez, nesta resposta (`Cache-Control: no-store`). **Cada nova
entrega invalida a anterior**: no re-claim do mesmo job (lease perdida), o
token do host anterior deixa de autenticar imediatamente e a loja fica com
exactamente um token ativo. A rotação é por claim/entrega — nunca por request
normal, e não existe bootstrap token nem segundo mecanismo de autenticação. O
plaintext nunca é persistido em D1, nunca entra em payload, audit, log, erro ou
dashboard; a única exposição é esta resposta HTTPS ao host vencedor.

**Risco aceite — resposta de claim perdida (M2-A/B).** Se o claim vence, o
control plane grava a tentativa e o token, mas a resposta se perde antes de
chegar ao host: o retry imediato não recupera a mesma entrega (o job já não
está `pending`), a lease expira, o recuo decorre e o job volta a ser
entregue como tentativa nova — e o token nunca recebido fica revogado
quando a tentativa nova vence. É degradação de disponibilidade/latência (na
prática, ~lease de 30 min + recuo inicial de 5 min até nova entrega,
conforme clocks/sweep; perdas sucessivas podem levar o job a `failed`,
visível e recuperável), **não** é bypass de segurança. O ledger de M2-C não
consegue resolver retroativamente uma resposta de claim nunca recebida;
resolver isto a 100% exigiria um mecanismo de idempotência no próprio
claim, fora do scope atual — fica registado como risco aceite da beta.

O payload persistido do job é `provisionar/3`: só material estrutural
(versão, slug, nome, revisão) — **não existe `agent_token_envelope`**. Jobs
`provisionar/2` pendentes (formato antigo, com envelope cifrado) são
transicionados no claim: o envelope é obsoleto e nem é lido — uma KEK antiga
em falta ou um envelope corrompido não impedem o claim —, o job é persistido
em `provisionar/3` sem material secreto antigo e o host recebe só o token
novo. Um job cujo payload esteja estruturalmente corrompido é marcado
`failed` com um erro seguro e o claim continua ao candidato seguinte: um job
venenoso nunca bloqueia o pool.

Nota de auditoria (decisão M2-B, revista no hardening final): o audit da
**atribuição** vai dentro do batch do claim — é a escrita cuja falha depois do
commit destruiria uma entrega (o host ficava sem a credencial que lhe foi
revogada). O audit do **resultado** também vai DENTRO do batch da transição
terminal: a regra «emissão e resultado entram no audit_log» exige que um
terminal aceite tenha SEMPRE o seu audit, e a versão pós-commit podia deixar
um job terminal sem audit se a telemetria falhasse depois do UPDATE (o retry
idempotente confirmava sem o recriar). A guarda do audit é a mesma da
transição (estado terminal + host + `claim_nonce` + `finished_at` que a
escrita grava) mais um `NOT EXISTS` contra duplicados: uma falha de
telemetria faz rollback da transição inteira — o job fica `running` e o host
reenvia — e nunca há dois audits da mesma aceitação. O `store_id` para o
conteúdo do audit é lido antes do batch (coluna imutável, como no claim); a
autorização continua a ser só a guarda condicional. O retry idempotente não
duplica audit: confirma sem escrever nada.

As transições terminais que o **próprio sistema** produz — o sweep a falhar
um job por esgotamento de tentativas (`provisionamento.job_falhado`) ou a
expirar um job por TTL (`provisionamento.job_expirado`) — gravam o
respetivo audit **no mesmo batch** da transição, com a mesma disciplina:
guarda da transição recém-gravada + `NOT EXISTS` por (ação, alvo). Nunca um
terminal sem audit; retry do sweep ou duas instâncias a varrer ao mesmo
tempo não duplicam.

**Limites da redação.** A redação atua pela FORMA
(`[A-Za-z0-9_-]{43,}`, sem fronteiras de palavra) antes do truncamento. Não
é um redator universal: codificações arbitrárias (base64 com padding, hex,
compressão+base64), um token deliberadamente fragmentado (ex.: cortado com
espaços) ou truncagem feita pelo próprio host antes do envio **não** são
recuperáveis genericamente pelo control plane. A responsabilidade primária
é do host: nunca enviar segredos em `erro`, logs ou telemetria — a redação
do control plane é a rede de segurança, não a autorização.

## Lease e reporte de utilização (§3.19)

Lease emitida pelo control plane (evento `RESERVE` no `usage_ledger`):

```json
{ "lease_seq": 3, "montante_micros": 2000000, "moeda_comercial": "USD", "expira_em": "2026-09-18T02:00:00.000Z" }
```

Reporte do runtime (`POST /v1/utilizacao`), validado por
`validarReporteUtilizacao()`:

```json
{ "tipo": "utilizacao/1",
  "lease_seq": 3,
  "custo_fornecedor_micros": 412000,
  "moeda_fornecedor": "USD",
  "custo_comercial_micros": 412000,
  "tarifa_id": "beta-1-para-1" }
```

Dinheiro é SEMPRE inteiro escalado, nunca float: 1 micro = 10⁻⁶ da unidade
monetária (2.00 USD → `2000000`; 0.412 USD → `412000`).

Resposta: `SETTLE(custo_comercial_micros)` + `RELEASE(resto)` no ledger,
gravados num único batch tudo-ou-nada. A lease seguinte NÃO vem na resposta:
o runtime pede-a por `GET /v1/lease`.
`CUSTO REAL DO FORNECEDOR ≠ CRÉDITO COMERCIAL` — a tarifa beta é 1:1, e isso
é uma tarifa, não uma identidade; as moedas podem divergir (o cliente paga em
EUR, o provider cobra em USD). Liquidação é idempotente: reenviar o mesmo
reporte devolve `ja_liquidada` sem lançar nada; se uma tentativa anterior
gravou o SETTLE e perdeu o RELEASE, o reenvio do MESMO reporte completa o RELEASE
em falta (um reporte divergente é `409`), e o `GET /v1/lease` completa-o sem
reenvio.

### `GET /v1/lease` (BR-01)

A loja é SEMPRE a do `AGENT_TOKEN`; query ou corpo são `400`, nunca ignorados.
`Cache-Control: no-store` em todas as respostas, o `204` incluído.

- **Lease em vigor** = RESERVE ainda por liquidar (sem SETTLE) e não expirada.
  Se existe, é devolvida tal e qual (`200`): o mesmo `lease_seq` e o mesmo
  `expira_em` — um GET repetido não prolonga a validade nem reserva mais.
- **Sem lease em vigor e com crédito**, emite-se uma nova (`RESERVE`) de
  `montante = min(disponível, TETO, max(MÍNIMO, ⌊disponível / DIVISOR⌋))`, a
  expirar daí a `LEASE_VALIDADE_MS`. Com disponível abaixo do mínimo útil, ou
  com `LEASE_MAX_ABERTAS` leases por reportar, é `204`.
- **Uma só lease viva.** A emissão é uma única statement que só insere se a loja
  não tem nenhuma RESERVE por liquidar e não expirada: dois GET concorrentes
  nunca emitem duas leases; o que perde relê e devolve a lease vencedora.
- A moeda é a comercial da loja (a das suas leases e créditos), nunca a de um
  pedido.

| Constante | Valor | Papel |
|---|---|---|
| `LEASE_VALIDADE_MS` | 30 min | validade de uma lease (curta: o crédito não usado volta cedo) |
| `LEASE_FRACAO_DIVISOR` | 4 | a lease é 1/4 do disponível (antes do teto e do mínimo) |
| `LEASE_TETO_MICROS` | 2 000 000 (2,00) | teto absoluto de uma lease |
| `LEASE_MINIMO_MICROS` | 100 000 (0,10) | mínimo útil; abaixo deste disponível → `204` |
| `LEASE_MAX_ABERTAS` | 2 | RESERVE por liquidar (vivas ou expiradas sem reporte) por loja |
| `GRACA_REPORTE_MS` | 24 h | prazo, desde a expiração, em que um reporte tardio ainda liquida |
| `LIMITE_FECHO_POR_PEDIDO` | 10 | leases perdidas fechadas por GET |

### `POST /v1/utilizacao` (BR-01)

O corpo é o `utilizacao/1` acima, de **chaves fechadas**: qualquer chave fora das
seis do exemplo (`store_id` incluído — a loja é a do token) é `400`. Também é
`400`: corpo ausente, JSON inválido ou não-objeto; `lease_seq` que não seja um
inteiro ≥ 1; custos que não sejam inteiros ≥ 0; `moeda_fornecedor` fora de três
maiúsculas ou incoerente com a tarifa (beta: `USD`); `tarifa_id` desconhecida;
qualquer query. A moeda **comercial** nunca vem do reporte: o SETTLE herda-a da
RESERVE, e o custo comercial reportado nunca pode exceder o que a lease reservou.

| Resposta | Quando |
|---|---|
| `200 { "estado": "liquidada" }` | este pedido gravou SETTLE + RELEASE (ou completou o RELEASE em falta) |
| `200 { "estado": "ja_liquidada" }` | a lease já estava liquidada com **este mesmo** reporte (replay, ou corrida em que o outro pedido ganhou) |
| `404` | lease desconhecida **ou de outra loja** — o mesmo texto, nunca revela a existência |
| `409` «O reporte excede a lease reservada.» | `custo_comercial_micros` acima do montante da lease |
| `409` «Reporte divergente de uma liquidação já registada.» | a lease já está liquidada com um reporte diferente |
| `409` «A lease expirou sem reporte e foi liquidada pelo total reservado.» | reporte tardio de uma lease já fechada como perdida (abaixo) |

**Corrida de duas liquidações:** o índice único do SETTLE deixa só uma escrever; a
outra relê o estado final e devolve `ja_liquidada` (ou `409` se o reporte difere).

### A lease perdida (decisão normativa proposta, por aprovar)

Uma lease cuja validade passou sem reporte ficava reservada para sempre. A regra,
sem migration: passado `GRACA_REPORTE_MS` desde a expiração, a lease é **fechada
pelo total reservado** — `SETTLE` com `montante = custo_comercial =` montante da
RESERVE e `motivo = lease-expirada-sem-reporte`, mais `RELEASE` a 0, num único
batch atómico com o audit `credito.lease_perdida`. O consumo real do runtime é
desconhecido, mas nunca excede a lease: cobrar o total nunca perde consumo real
(custo: no máximo o teto, 2,00, por lease perdida). Quem fecha é o `GET /v1/lease`
(até `LIMITE_FECHO_POR_PEDIDO` por pedido) ou o `POST /v1/utilizacao` da própria
lease, por isso o resultado é o mesmo com ou sem GET prévio, e é idempotente.

- **Dentro da graça** (a lease expirou mas ainda não passaram 24 h) um reporte
  tardio liquida normalmente (`200`): o consumo real é cobrado, o resto libertado.
- **Depois da graça** o reporte tardio é `409` e **não reabre** nada: o SETTLE
  pelo total é definitivo, não há novas linhas no ledger, e fica registado (uma só
  vez) o audit `credito.reporte_tardio` com o custo reportado — o consumo nunca é
  descartado em silêncio. Corrigir a cobrança é uma reconciliação por `ADJUSTMENT`
  de um operador (fora do âmbito).

**Audit** (`audit_log`; ação e alvo = `lease_seq`, só micros, nunca tokens nem
custos de fornecedor): `credito.lease_emitida` (`montante_micros`, `expira_em`),
`credito.lease_liquidada` (`custo_comercial_micros`), `credito.lease_perdida`
(`montante_micros`, ator `sweep`) e `credito.reporte_tardio`
(`custo_comercial_micros`). Ids determinísticos com guarda `NOT EXISTS`: nunca se
duplicam em replays; um `204` ou um erro não gravam audit (exceto o tardio).

Fora de âmbito aqui: a reserva local e o enforcement no runtime, o CREDIT por
compra Shopify, e rate limiting (M8 — não há limite de pedidos nestes dois endpoints).

Saldo (nunca guardado, sempre derivado — `saldo()`, em micros da moeda
comercial da loja):

```
atribuido  = Σ CREDIT + Σ ADJUSTMENT
utilizado  = Σ SETTLE(custo_comercial)
reservado  = Σ RESERVE − Σ SETTLE(montante) − Σ RELEASE
disponivel = atribuido − utilizado − reservado
```

O saldo opera SÓ sobre a moeda comercial da loja; `custo_fornecedor_micros`
é informativo e nunca entra na soma. Uma loja tem uma só moeda comercial: um
evento noutra moeda é recusado (409) — EUR + USD nunca são somados.

## Claim de onboarding (§7.1)

`criarClaim()` gera token opaco de 256 bits; na APP D1 fica só o hash. O valor
em claro existe no email do convite e mais lado nenhum. Enquanto não houver
envio de convites no produto, o caller operacional é
`scripts/emitir-convite.mjs` (M2-D): corre o próprio `criarClaim()`, leva ao
wrangler só o SQL com o hash e imprime o link uma vez, depois do INSERT.

**Link do convite: `https://app.<dominio>/claim#<token>`.** O token vive no
fragmento, que o browser não envia em pedido HTTP nenhum; a SPA lê-o de
`location.hash` (`ui/src/convite.ts`), envia-o só no corpo do `POST /api/claim`
e limpa o URL com `history.replaceState`. A garantia é essa e é literal: **o
token nunca aparece no request target, no pathname, na query string nem no
Referer enviados ao servidor**. Durante os redirects do login do Access o
browser pode herdar o fragmento para o URL de `<team>.cloudflareaccess.com` —
fica no `location.hash` dessa página e no histórico, sem ser enviado; é risco
residual aceite da beta, observado no smoke de E3. Não há compatibilidade com
`/claim/<token>`: essa rota não extrai token nenhum.

A SPA aceita **apenas a forma canónica** que `gerarTokenClaim()` produz — 43
caracteres de base64url sem padding, `^[A-Za-z0-9_-]{43}$` — e não normaliza
nada: sem `decodeURIComponent`, sem `trim`. Um segredo opaco tem uma
representação e uma só; percent-encoding, espaços, padding ou comprimento
diferente são convite inválido e nem chegam a `POST /api/claim`.

`consumirClaim()`:

| Situação | Resultado |
|---|---|
| primeira apresentação válida | `consumido`, com `consumido_por` gravado |
| mesmo token, mesma identidade | `replay` — o caller redireciona para a loja |
| inexistente · expirado · consumido por outro | 404 idêntico, indistinguível |
| identidade ≠ email convidado | 403 «este convite é para outro endereço», sem revelar qual |

A troca claim → store + membership owner (`trocarClaimPorLoja()`) grava loja,
membership e ligação do claim num batch tudo-ou-nada, com a mesma guarda nas
três statements: o claim ainda não aponta para loja nenhuma. Reapresentar o
convite devolve a mesma loja; um consumo que morreu antes de a criar é
retomado. O slug sai de `nucleo/config.pasta_a_partir_do_nome()` e é validado
no control plane e outra vez no host (§7.2); dois onboardings do mesmo website
dão duas lojas, com sufixo no slug.

## Desired config e provisionamento (§3.10, §7.2)

Revisões monotónicas por loja. A submissão carrega a revisão que o utilizador
estava a editar; se já não for a atual, é 409 e nada é gravado.
`stores.desired_revision` é recalculado das revisões na mesma transação.

O provisioning job é criado **pelo control plane**, uma só vez, quando o passo
«Loja» fecha. Nunca pelo browser, nunca pelo host. Nasce `pending`, sem
`host_id`, no vocabulário de estados de §5. O payload é `provisionar/3` — só
material estrutural, **sem envelope nem token**: o AGENT_TOKEN é cunhado no
claim (ver §«Plano de agente»), por isso a criação do job não precisa de KEK
e um job pendente lido em fuga não vale nada.

**Recuperação (§11.5).** Um job terminal `failed`/`expired` não condena a
loja: uma conclusão posterior do passo «Loja» cria um job NOVO — `pending`,
sem dono, com a revisão que fechou o passo. O token do ciclo morto **não** é
revogado na criação: a revogação é do claim vencedor do job novo (rotação é
por entrega), por isso a loja nunca fica sem credencial enquanto há trabalho
dela a caminho — e a partir da entrega fica com exactamente um token ativo.
A guarda `WHERE NOT EXISTS` na criação faz duas recuperações concorrentes
produzirem um só job. Um job `pending`, `running` ou `succeeded` bloqueia a
criação — reprovisionar por cima de trabalho vivo ou de uma loja já
provisionada é a ação explícita `reprovisionar` do dashboard (§7.4), não um
efeito do wizard. O audit regista `provisionamento.job_recriado` com o job
recuperado e o motivo, nunca o token.

Nota de revisão (M2-A/B): quando um job falha por **esgotamento** de
tentativas, o token da última tentativa **não** é revogado pelo sweep — a
rotação/revogação é do próximo claim vencedor (o job de recuperação), por
isso a loja pode ficar com esse token ativo até lá. É o comportamento
decidido (rotação é por entrega), não um esquecimento; a janela termina com
a entrega seguinte — o próximo claim vencedor. Não há fecho automático: se
nunca houver recuperação (nenhum job novo reclamado para a loja), o token
continua ativo segundo esta política.

## Instalação Shopify (§7.3, MRA-03)

`GET /api/lojas/<store>/shopify/instalar?<query de instalação>` é a primeira
metade do OAuth authorization-code da Shopify; o callback é a MRA-04 (§«Callback
Shopify»). A rota é
aberta por **navegação de topo** (nunca `fetch`: o destino é um redirect
cross-origin) com a query de instalação que a Shopify assinou —
`hmac`, `shop`, `timestamp`, `host`… — reencaminhada **sem alterações**. Atrás
do Access e da membership, como as restantes rotas de loja; a loja vem do
caminho e só serve para `exigirMembership()`.

Ordem das verificações (cada falha pára tudo; nada é escrito antes do state):

| Estado | Quando |
|---|---|
| `401` | sem JWT do Access válido |
| `404` | sem membership na loja, ou loja inexistente (o mesmo corpo) |
| `500` | configuração Shopify em falta ou fraca — corpo genérico, nunca o que falta |
| `403` | `hmac` ausente, repetido, malformado ou que não bate (também com parâmetro adulterado/repetido); depois, `timestamp` ausente, malformado ou fora da janela de frescura (mensagem fixa própria) |
| `400` | `shop` ausente ou não canónica |
| `429` | o utilizador já tem 5 states vivos nesta loja |
| `302` | state emitido |

O `hmac` é verificado **antes** do `timestamp`, e este antes de ler a `shop`
(`hmac` → `timestamp` → `shop`).

Frescura: o `timestamp` tem de ser um inteiro decimal de segundos desde a época
— só dígitos, sem sinal, espaços nem zeros à esquerda — e estar na janela face
ao relógio do Worker: idade ≤ 300 s e ≤ 60 s no futuro, limites inclusivos
(`IDADE_MAX_PEDIDO_S`, `FUTURO_MAX_PEDIDO_S`). Fora disso, ou ausente ou
malformado, é `403` («Pedido de instalação Shopify expirado ou sem data
válida.»), sem state e sem audit.

A shop tem de ser
`<handle>.myshopify.com` em minúsculas ASCII e **igual** à recebida:
`canonicalizarShop(shop) === shop`. URL, porta, maiúsculas (incluindo
Unicode, como o sinal Kelvin), subdomínios, `xn--` e qualquer outro valor
ambíguo são `400`, sem normalização silenciosa. **Não há caminho manual**: a
shop não vem de nenhum outro lado — nem campo escrito pelo lojista, nem rota
de operação/recuperação sem HMAC. Uma necessidade dessas é uma decisão e uma
rota próprias.

`302`: `Location: https://<shop>/admin/oauth/authorize?` com **exatamente** as
chaves `client_id` (`SHOPIFY_CLIENT_ID`), `scope=read_orders`, `redirect_uri`
(`SHOPIFY_REDIRECT_URI`, tal como configurado — nunca derivado do Host nem de
cabeçalhos) e `state` (256 bits de CSPRNG, o nonce do cookie). Sem
`grant_options[]` nem qualquer outro parâmetro: o acesso é o offline por
omissão. `Set-Cookie` exatamente o de `iniciarState`:
`__Host-mra_shopify_oauth=<valor>; Max-Age=300; Path=/; HttpOnly; Secure;
SameSite=Lax` (sem `Domain`). `Cache-Control: no-store` e `Referrer-Policy:
no-referrer`; corpo vazio.

Estado em D1 (`shopify_oauth_states`, migration 0007): só o **hash** do state
e os bindings (shop, loja, utilizador, criação, expiração a 5 minutos). Cada
pedido emite um state novo. Teto: **5 states vivos por loja+utilizador**
(`MAX_STATES_VIVOS`); o 6.º é `429`, sem gravar nada, até um state ser
consumido ou expirar. A contagem e a inserção são uma só statement.

Audit: `shopify.instalacao_iniciada`, `ator` = utilizador, `alvo` = a shop
canónica, `store_id` = a loja; sem `antes`/`depois`. O state, o cookie e o
hash nunca vão para o audit, para logs nem para respostas de erro. O audit é
escrito na **mesma transação** que o state (um só `db.batch`, com o audit
guardado pela existência da linha do state acabada de inserir): se o audit
falha, não fica state vivo (nem conta para o teto de 5) nem cookie, e a
resposta é o `500` genérico.

Configuração (ver `app/README.md` §«Instalação Shopify»): vars públicas
`SHOPIFY_CLIENT_ID` e `SHOPIFY_REDIRECT_URI`; secrets `SHOPIFY_CLIENT_SECRET`
(HMAC) e `SHOPIFY_OAUTH_STATE_SECRET` (cookie; dedicado, ≥ 32 caracteres e
diferente do client secret). Ordem de deploy: migration `0007` → vars e
secrets → código.

Limitações conhecidas: (a) o pedido assinado é reutilizável dentro da janela de
frescura; o efeito de cada reutilização é limitado pela sessão Access e pela
membership da mesma loja e pelo teto de 5 states vivos por loja+utilizador.
(b) A rota é um `GET` que escreve (state + audit) porque a Shopify navega para
ela com a query assinada.

## Callback Shopify (§7.3, MRA-04)

`GET /api/shopify/callback?<query do callback>` é a segunda metade do OAuth
authorization-code da Shopify. É a **navegação de topo** para onde a Shopify
redireciona o lojista depois do consentimento, e é o `SHOPIFY_REDIRECT_URI`:
**`https://app.<dominio>/api/shopify/callback`** (o caminho é o da tabela de
rotas; a rota nunca lê o `redirect_uri` do pedido). A query traz `code`, `hmac`,
`host`, `shop`, `state` e `timestamp`. Atrás do Access, como as restantes.
Não leva `<store>`: a loja do fluxo sai do cookie assinado do state (o do
`instalar`), e a membership do utilizador nessa loja é revalidada **agora**.

Ordem, fail-closed (cada passo só corre se o anterior passou; **nenhum efeito**
em D1 nem na rede antes do 6 — a única escrita antes é o espelho de perfil do
Access):

| # | Passo | Estado se falha |
|---|---|---|
| 1 | identidade (JWT do Access) | `401` |
| 2 | configuração Shopify e `CREDENTIALS_KEKS` completas e válidas | `500` (corpo genérico, nunca o que falta) |
| 3 | `hmac` presente e válido sobre a query toda; depois `timestamp` dentro da janela de frescura da instalação (300 s / 60 s) | `403` (duas mensagens fixas) |
| 4 | `shop` canónica e igual à recebida; `code` com a forma certa | `400` |
| 5 | cookie do state presente, assinado, no prazo e ligado a esta shop e a este utilizador; membership revalidada; a shop não está ligada a OUTRA loja | `400` / `404` / `409` |
| 6 | `consumirState` (atómico, de uso único) — o **único** passo que gasta o state | `400` |
| 7 | a troca do `code` | `502` |
| 8 | integração + credencial cifrada + audit, num só `db.batch` com a guarda «a shop não é de outra loja» E «o utilizador ainda tem membership nesta loja»; o índice único da `0008` é a autoridade atómica da shop | `404` / `409` |
| 9 | `302` | — |

Os `403`, `400`, `404`, `409` e `502` são JSON de mensagem **fixa**
(`{ ok: false, erro }`); a causa vai só para `erro.motivo`, no servidor, sem
valores. **Qualquer** resposta de erro — de qualquer passo, 401 incluído — leva
`Set-Cookie` a apagar o cookie do state (`Max-Age=0`, os mesmos atributos),
`Cache-Control: no-store` e `Referrer-Policy: no-referrer`.

A troca (passo 7) é **uma** chamada `POST https://<shop canónica>/admin/oauth/access_token`
com `client_id`, `client_secret` e `code` no **corpo** (`application/x-www-form-urlencoded`),
nunca no URL; sem seguir redirects (`redirect: manual`); timeout de 5 s; resposta
limitada a 16 KiB. O `fetch` é uma costura injetada em `criarWorker`
(`buscarShopify`), como `buscarJwks`. A resposta só é aceite se for um objeto
com as chaves `access_token`, `scope`, `expires_in`, `refresh_token` e
`refresh_token_expires_in` (nenhuma outra), com `access_token` string não vazia
e `scope` **exatamente** `read_orders` — sem `read_orders`, ou com qualquer scope
a mais, é falha. Com `expires_in` (inteiro positivo) e `refresh_token` (string
não vazia) é um token expirável; sem nenhum dos campos de expiração é um token
não expirável (§3.13); qualquer combinação intermédia é falha. Todas as falhas
da troca são `502` («Não foi possível concluir a ligação à Shopify.»), com o
state **já gasto**: o lojista repete a instalação.

Valor cifrado (`store_credentials`, `provider = 'shopify'`, envelope encryption
com a KEK de `CREDENTIALS_KEKS`, `aad` = `store_id`): o JSON
`{ access_token, scope, expires_at?, refresh_token?, shop }`. `scope` é sempre
`"read_orders"`; `expires_at` (ISO, o relógio do Worker + `expires_in`) e
`refresh_token` só existem num token expirável; `refresh_token_expires_in` é
validado mas não é guardado. O token **nunca** vai para logs, `audit_log`,
`integrations.metadata`, `commands`, respostas ou mensagens de erro, nem passa
pelo browser.

Associação (`integrations`, `provider = 'shopify'`): estado `ligado` e
`metadata = { shop, scopes: ["read_orders"], ligada_em }`, nunca o token.
`ligado` diz que a app foi instalada e há um token guardado; **não** afirma que
o token foi verificado (a leitura de teste é de outra tarefa).

- **Uma shop, uma loja.** Se a shop já consta da metadata de outra loja, é
  `409` («Esta loja Shopify já está ligada a outra loja.»), sem tocar na
  credencial nem na integração de nenhuma das lojas. A verificação corre de
  leitura no passo 5 (antes de gastar o state e o `code`) e como guarda
  condicional das três escritas do passo 8: são o caminho rápido e limpo. A
  autoridade atómica é o índice único parcial `idx_integrations_shopify_shop`
  (migration `0008`, sobre `json_extract(metadata, '$.shop')` com
  `provider = 'shopify'`), imposto pelo motor a qualquer escritor: a violação
  dentro do `db.batch` faz rollback do batch inteiro (nem integração, nem
  credencial, nem audit de sucesso) e dá o **mesmo** `409` de mensagem fixa e o
  mesmo `shopify.ligacao_falhada`; a mensagem do erro da base de dados não chega
  à resposta. Qualquer outro erro do batch continua `500` genérico.
- **A membership é confirmada dentro da transação.** A troca do passo 7 é uma
  chamada de rede e pode demorar até ao timeout; a membership do passo 5 pode
  ter sido revogada entretanto. Por isso cada uma das três escritas do passo 8
  só grava se o utilizador ainda tiver membership na loja do fluxo. Se o batch
  não escreve (ou o índice dispara), a causa distingue-se por uma leitura
  posterior, **pela ordem**: primeiro a membership. Sem membership é `404`
  («Loja não encontrada.», a mesma mensagem de um não-membro), com o motivo
  `membership_revogada` só em `erro.motivo`, e **não se escreve
  `shopify.ligacao_falhada`** (seria rasto numa loja a que o utilizador já não
  pertence); nada de credencial, integração ou audit fica gravado. Só com
  membership é o `409` da shop de outra loja. Se ambas as causas se verificam,
  ganha o `404`: a um não-membro nem o `409` se revela. O state já está gasto.
- **Reconnect da mesma loja** (mesma shop ou outra): substitui a credencial
  (`credential_revision + 1`), o estado e a metadata, e liberta a shop anterior.

Audit (`audit_log`, `store_id` = a loja, `ator` = o utilizador, `alvo` = a shop
canónica): `shopify.ligada` no sucesso, na mesma transação das escritas;
`shopify.ligacao_falhada` (com `depois = { motivo }`, um código fixo) só depois
de o state ser gasto, e também só se o utilizador ainda tiver membership na
loja. Uma recusa antes do passo 6 não escreve audit. Nunca `code`, `state`,
token, cookie nem `hmac`.

`302`: `Location: /lojas/<store>` — caminho **fixo e relativo** do wizard,
derivado só da loja já validada, sem query nem nada do fluxo; `Set-Cookie` a
apagar o state; `Cache-Control: no-store`; `Referrer-Policy: no-referrer`;
corpo vazio.

Configuração e ordem de deploy: `app/README.md` §«Callback Shopify». A rota
precisa das vars/secrets da instalação **e** do secret `CREDENTIALS_KEKS`; sem
eles responde `500` antes de qualquer efeito.

Limitações conhecidas: (a) se a sessão do Access expirar durante o
consentimento, o login pode demorar mais do que a janela de 300 s do
`timestamp` e o callback é `403`; o lojista repete a instalação. (b) Se a
escrita em D1 falhar depois de uma troca bem-sucedida, o token perde-se (o state
já foi gasto) e o lojista reinstala. (c) A migration `0008` falha de forma
explícita (`UNIQUE constraint failed`, sem criar o índice) se já existirem duas
lojas com a mesma shop, e exige metadata JSON válida nas linhas `shopify`; hoje o
callback é o único escritor e a ordem de deploy é a `0008` antes do código.
Decisão aceite: `docs/decisoes/2026-10-07-mra-04-shopify-callback.md`.

## Estado das integrações (MRA-07)

`GET /api/lojas/<store>/integracoes` alimenta o painel «Shopify» do wizard
(passo 3, §11.1). Identidade do Access e membership como as outras rotas de loja:
`401` sem JWT; `404` sem membership, **igual** ao de uma loja inexistente (a
integração de outra loja nunca se revela). Só `GET`: os outros métodos dão `405`
(`Método não permitido.`). Não escreve nada além do espelho de perfil
(`users.visto_em`). `Cache-Control: no-store`.

`200`:

```json
{ "shopify": { "estado": "ligado", "shop": "loja-x.myshopify.com", "ligada_em": "2026-10-08T10:00:00.000Z" } }
```

| `estado` | quando | campos além de `estado` |
|---|---|---|
| `nao_ligado` | não há integração Shopify na loja, ou o estado gravado não é um dos três abaixo | nenhum |
| `ligado` | o callback (MRA-04) gravou a integração e a credencial | `shop` e `ligada_em`, cada um só se válido |
| `reconnect_required` | o refresh token foi recusado (MRA-06): é preciso reinstalar a app | `shop` e `ligada_em`, cada um só se válido |
| `desligado` | a app foi desinstalada na Shopify (webhook `app/uninstalled`, MRA-05) | nenhum: **a shop não se mostra** |

`ligado` quer dizer «a app foi instalada e há um token guardado»; **não** afirma
que o token foi verificado (a leitura de teste é de outra tarefa). `shop` é a
shop canónica (`<nome>.myshopify.com`, minúsculas) e `ligada_em` um instante ISO
em UTC (`toISOString`); um valor que não tenha esta forma é **omitido**, nunca
devolvido como `null`, vazio ou tal como está. A chave `microsoft` não existe
(o passo 2 é de outra tarefa).

**Nunca se devolve**: tokens (`access_token`, `refresh_token`), nada de
`store_credentials` (ciphertext, `iv`, `wrapped_dek`, ids de credencial,
versões da KEK), o `metadata` em bruto (`scopes`, …), o lease do refresh
(`refresh_em_curso`), `shop_desligada` nem datas internas. A leitura da D1 pede
só `estado`, `$.shop` e `$.ligada_em`.

**A entrada pelo App URL.** Na distribuição pública (§7.3) o lojista parte da
Shopify, que abre o «App URL» da app — `https://app.<dominio>/?shop=…&hmac=…&timestamp=…&host=…` —
no browser dele, atrás do Access. A SPA, ao abrir em `/` com `shop` **e** `hmac`
não vazios, não a trata como navegação normal: pede `GET /api/lojas` e, com uma
só loja, navega (`location.replace`) para
`/api/lojas/<id>/shopify/instalar?<a query original>`; com várias, pergunta «A
que loja ligar esta Shopify?» e só navega depois da escolha; sem lojas, pede um
convite. A query vai **tal e qual, byte a byte** (sem reordenar nem reescrever:
o `hmac` é sobre ela), só nessa navegação — nunca para logs, DOM nem outros
pedidos —, e o `<id>` vem **só** da resposta do servidor. A SPA não valida nada:
`hmac`, frescura, shop canónica e membership continuam a ser da rota de
instalação (§«Instalação Shopify»), que responde `403`/`400`/`404` como sempre.

## Webhooks Shopify (R5, MRA-05)

`POST /v1/shopify/webhooks` no hostname de agente
(**`https://agente.<dominio>/v1/shopify/webhooks`**) recebe os webhooks da
Shopify: os três de conformidade obrigatórios (`customers/data_request`,
`customers/redact`, `shop/redact`) e o `app/uninstalled`. Vive no plano de agente
porque este hostname já está **fora do Access** (a Shopify não tem JWT) e não
exige configuração remota nova. É a única rota do plano de agente sem bearer:
o âmbito `shopify` fecha-se nos dois sentidos — o handler nunca lê o
`Authorization` (um bearer válido sem HMAC é `401`) e as rotas bearer nunca
aceitam HMAC. No hostname da app (`app.<dominio>`) o mesmo caminho é `404`;
fora de `/v1/*` o hostname de agente continua a responder `404`. Só `POST`
(qualquer outro método é `405`).

Autenticação — **diferente da query OAuth**: HMAC-SHA256 do **corpo cru** (os
bytes exatos, antes de qualquer parse) com o `SHOPIFY_CLIENT_SECRET`, em
**base64** (32 bytes, 44 caracteres, forma canónica), no header
`X-Shopify-Hmac-Sha256`; comparação em tempo constante (`crypto.subtle.verify`).
Header ausente, malformado, em hex, repetido (`a, b`) ou corpo adulterado:
`401` de mensagem fixa («Webhook Shopify não verificado.»), sem efeitos.

Headers usados: `X-Shopify-Hmac-Sha256`, `Content-Type` (`application/json`,
parâmetros opcionais, sem distinguir maiúsculas), `X-Shopify-Shop-Domain` (a
shop canónica `<handle>.myshopify.com`, tal como veio), `X-Shopify-Topic` e
`X-Shopify-Webhook-Id` (`[A-Za-z0-9._:-]{1,255}`). Estes três últimos **não
são cobertos pelo HMAC**: a mitigação é a shop do header ter de ser igual à
do corpo assinado (`shop_domain`, ou `myshopify_domain` no `app/uninstalled`);
um tópico trocado por quem tenha um corpo assinado não é detetável.

Ordem, fail-closed — **nenhuma escrita antes do passo 9**:

| # | Passo | Estado se falha |
|---|---|---|
| 1 | `SHOPIFY_CLIENT_SECRET` configurado | `500` (corpo genérico) |
| 2 | `X-Shopify-Hmac-Sha256` presente, único e com a forma certa | `401` |
| 3 | `Content-Type` JSON | `415` («Tipo de conteúdo não suportado.») |
| 4 | corpo lido em bytes, com limite de 256 KiB (também sem `Content-Length`) | `413` / `400` |
| 5 | HMAC verificado sobre os bytes lidos | `401` |
| 6 | `X-Shopify-Shop-Domain` canónico | `400` («Webhook Shopify inválido.») |
| 7 | tópico fora dos quatro: **`200` vazio, sem efeitos** | — |
| 8 | `X-Shopify-Webhook-Id` com forma válida; corpo JSON objeto que nomeia a mesma shop e traz os ids mínimos do tópico | `400` |
| 9 | o efeito do tópico, num só `db.batch` atómico. Em `app/uninstalled` e `shop/redact` com a shop **ligada**, antes do batch, uma só verificação junto da Shopify (§«Lifecycle do `app/uninstalled`») | `200`; `503` («Webhook Shopify por confirmar.») se a verificação não conclui |

Resposta de sucesso, **sempre a mesma**: `200`, corpo vazio,
`Cache-Control: no-store`. É igual para shop conhecida e desconhecida, para um
replay e para um tópico desconhecido: o endpoint não revela que lojas existem.
Única exceção: o `503` da verificação (passo 9), que só ocorre depois do HMAC e
por isso só a quem tem um corpo assinado pela Shopify revela que a shop está
ligada. Os erros são JSON de mensagem fixa (`{ ok: false, erro }`); o corpo, o
HMAC, o token e os ids de clientes nunca vão para logs, mensagens de erro ou
respostas.

### Lifecycle do `app/uninstalled` (MRA-05-2)

O payload do `app/uninstalled` não identifica a instalação, e o
`X-Shopify-Triggered-At` não é assinado (**não é usado**). Para um webhook de uma
instalação anterior não desligar uma reinstalação da mesma shop, com a shop
ligada o handler faz **uma só chamada** `GET https://<shop canónica>/admin/oauth/access_scopes.json`
(fetch injetável, `redirect: 'manual'`, sem corpo, timeout de 3 s, cabeçalhos só
`X-Shopify-Access-Token` e `Accept`) com o token que a MRA guarda para a shop
(cifrado; decifrado só em memória com `CREDENTIALS_KEKS`, nunca em logs, audit,
respostas nem erros):

| Resposta da Shopify | Significado | Efeito |
|---|---|---|
| `200` | o token atual ainda vale: o webhook é de uma instalação anterior | só o audit `shopify.desinstalacao_ignorada` (`depois = { motivo: 'instalacao_atual_valida' }`) / `shopify.shop_redact_ignorado` (`depois = { shop_id, motivo }`); a credencial e a integração ficam como estão; resposta `200` |
| `401` | a Shopify já não aceita o token: a instalação atual acabou | o efeito do tópico (tabela abaixo) |
| qualquer outra (incl. `403`, `402`, `404`, `423`, `429`, 5xx, 3xx), erro de rede ou timeout | sem prova | `503` «Webhook Shopify por confirmar.», **sem escritas** e sem audit; a Shopify reenvia |

Sem credencial guardada não há nada a provar: aplica-se sem rede. Um token
expirável (`expires_at`) já expirado, ou sem data válida, não prova nada e não há
refresh: `503` sem rede. Uma credencial ilegível, de outra shop, ou sem
`CREDENTIALS_KEKS` válido é falha nossa: `500` genérico, sem rede e sem efeitos.
O batch fica guardado pela **versão da credencial lida** (`id` e
`credential_revision`): uma reinstalação entre a verificação e a escrita (upsert,
ou DELETE + INSERT) faz o batch não escrever nada. As escritas a seguir ao audit
só correm se o audit desta entrega existe. O replay do mesmo webhook-id (aplicado
ou ignorado) é tratado pela PK do audit, sem rede. `customers/*`, a shop
desconhecida, o tópico desconhecido e o `shop/redact` pelo rasto não fazem rede.

Tópico desconhecido com HMAC válido: **`200` sem efeitos** (e sem ler o corpo
como JSON). Razão: a Shopify só reenvia perante não-2xx, e um `404` num tópico
que a app acabe por receber (subscrição a mais) geraria reentregas sem valor.

Idempotência por `X-Shopify-Webhook-Id`, **sem tabela nova**: o `id` da linha
de `audit_log` é derivado do webhook-id (`shopify-webhook:` + SHA-256 com
domínio próprio) e o audit é a **primeira** statement do `db.batch`. Um segundo
envio do mesmo id viola a PK do `audit_log`, o batch inteiro faz rollback e a
resposta é a mesma `200` (caminho rápido: uma leitura do id antes do batch).

Efeitos (a loja resolve-se pela shop em `integrations`, `provider = 'shopify'`,
`metadata.shop`; sem loja, `200` sem escrita e sem marcador):

| Tópico | Efeito | Audit (`ator` = `shopify`, `alvo` = a shop) |
|---|---|---|
| `app/uninstalled` | **só se a Shopify recusa (`401`) o token guardado** (com `200` é ignorado): apaga a credencial `shopify` da loja (`revogacaoStatement`); `integrations.shopify` fica `desligado` com `metadata = { shop_desligada, desligada_em }` — a shop sai de `$.shop` e fica livre para o índice `0008` e para outra loja; a credencial `microsoft` não é tocada | `shopify.desinstalada`; ignorado: `shopify.desinstalacao_ignorada` |
| `shop/redact` | com a shop ligada, a mesma verificação (`200` ignora, `401` aplica); aplicado: o mesmo que a desinstalação, mais a limpeza — a integração fica `desligado` com `metadata = '{}'` e o rasto `shop_desligada` desta shop desaparece de todas as lojas. Pelo rasto (a shop já desligada) não há instalação atual a proteger: sem rede, e o batch só escreve se o rasto ainda existe (uma reinstalação entretanto torna a guarda falsa). A loja é a ligada ou a mais recente que desinstalou | `shopify.shop_redact`, `depois = { shop_id }`; ignorado: `shopify.shop_redact_ignorado`, `depois = { shop_id, motivo }` |
| `customers/data_request` | **só regista um pedido pendente** para um humano tratar; nada é exportado | `shopify.customers_data_request`, `depois = { estado: 'pendente', shop_id, customer_id, orders_requested, data_request_id? }` |
| `customers/redact` | **só regista um pedido pendente**; nada é apagado | `shopify.customers_redact`, `depois = { estado: 'pendente', shop_id, customer_id, orders_to_redact }` |

Os ids são inteiros seguros (≥ 0); `orders_requested` / `orders_to_redact`
ausentes dão `[]` e `data_request.id` é opcional. **Nunca** nome, email,
telefone, morada nem o payload entram no audit. Os dados de clientes e de loja
no runtime (mailboxes e KBs nos hosts) **não** são tocados: apagar/exportar é um
processo operacional humano (`app/README.md` §«Webhooks Shopify»). `customers/*`
não têm ainda marcação de «tratado».

Limitações conhecidas: (a) Se a primeira entrega de um webhook-id de
`customers/*` encontrou a shop desconhecida, não fica marcador: uma reentrega
depois de uma religação registaria o pedido. (b) O `audit_log` guarda a shop
(identificador do lojista, não de cliente) como alvo para sempre. (c) A deteção
da violação da PK depende da mensagem `UNIQUE constraint failed: audit_log.id`,
como a do índice da `0008`. (d) Se a Shopify ainda responde `200` ao token no
instante de um uninstall verdadeiro (consistência eventual), a entrega fica
ignorada e a integração `ligado` com o token morto até ao `shop/redact`, que
volta a verificar. (e) Uma falha persistente da verificação (Shopify
indisponível, `402`, `403`, `404`, `423`) impede o efeito e não deixa audit da
falha, só o `503`. (f) A semântica `200`/`401` de `access_scopes.json` só está
provada com fakes; o smoke real é um passo humano (`app/README.md`). (g) Um
`shop/redact` ignorado não limpa o rasto noutras lojas nem os dados no runtime;
fica o audit `shopify.shop_redact_ignorado` para o processo humano. (h) **O
tratamento completo de compliance de `customers/*` (e a apagação no runtime) é
BLOCKER OBRIGATÓRIO antes de Beta Ready/publicação** (condição do owner).
Decisão aceite: `docs/decisoes/2026-10-08-mra-05-shopify-webhooks.md`.

## Entrega de credenciais (MRA-06)

`GET /v1/credenciais` (âmbito `agente`) devolve ao runtime, em curta duração e só
em memória do host, o access token Shopify da loja do `AGENT_TOKEN`. É só o lado do
Worker e só o Shopify: o control plane ainda não guarda credenciais Microsoft, por
isso a chave `microsoft` do contrato da BETA-ARCHITECTURE §3.13 é omitida. **A loja
vem só do token** (`autenticarAgente`): uma query (um `store_id` incluído) ou um
corpo são `400` de mensagem fixa — nunca ignorados em silêncio. Só `GET` (outro
método é `405`, antes de autenticar).

**Qualquer corpo é `400`** («GET /v1/credenciais não tem corpo.», sem efeitos):
JSON, vazio ou só de espaços, `Content-Length` diferente de `0` (inválido
incluído), ou um body stream sem `Content-Length` ou com bytes. Um GET sem corpo
— `Content-Length` ausente ou `0`, sem body (ou um stream de zero bytes com
`Content-Length: 0`) — continua a funcionar. As outras rotas do plano de agente
não mudam.

**Resposta `200`**, sempre `Content-Type: application/json`,
`Cache-Control: no-store`, `Pragma: no-cache` e sem `Set-Cookie`:

```
{ "shopify": { "access_token": "...", "expires_at": "2026-10-08T13:00:00.000Z" } }
{ "shopify": { "access_token": "...", "expires_at": null } }   // token não expirável
{}                                                              // sem credencial utilizável
```

- `expires_at` é uma data ISO UTC, ou **`null` num token não expirável** (o OAuth
  atual não pede tokens expiráveis; a chave existe sempre, por isso o runtime lê
  `expires_at` sem distinguir ausente de `null`). A resposta só leva estas duas
  chaves: o `refresh_token` nunca sai do Worker, nem o `SHOPIFY_CLIENT_SECRET`.
- `{}` (200) quando não há nada a entregar: sem integração Shopify, integração
  `desligado` ou `reconnect_required`, ou sem credencial. É a mesma resposta para
  todos estes casos: não revela estado. Não grava audit.
- Nunca se devolve um token com `expires_at` no passado.

**Ordem, fail-closed:** (1) `CREDENTIALS_KEKS` válido (`500` genérico, antes de
qualquer leitura); (2) a integração shopify da loja e o seu `estado`; (3) a
credencial cifrada (`aad = store_id`: uma linha de outra loja não decifra, `500`);
(4) validação fechada do JSON guardado — `access_token`, `scope` exatamente
`read_orders`, a mesma `shop` canónica da integração e, se há `expires_at`, uma data
ISO válida e um `refresh_token` (desvio: `500` sem valores); (5) a decisão
(abaixo); (6) o audit da entrega, **antes** da resposta. Se o audit não se escreve,
a credencial não é entregue.

**Decisão e margem.** Sem `expires_at`: entrega. Com `expires_at` para lá de
**agora + 5 minutos** (`MARGEM_REFRESH_MS`): entrega, sem rede. Senão (expirado, ou
dentro da margem, inclusive exatamente 5 minutos): refresh. O relógio é **lido de novo** em cada decisão (e depois da rede, para o
token novo): nunca a hora do início do pedido. O token renovado por este pedido
(ou esperado) só se entrega se tiver `expires_at` > **agora + 60 s**
(`MARGEM_USO_MS`); se nasce com menos (uma resposta lenta, ou um `expires_in`
curto), fica **gravado** — o refresh token já rodou e não gravar perdê-lo-ia — mas
não é entregue: `503`. Nunca há um segundo refresh no mesmo pedido.

**Refresh** (`src/shopify-token.js`, `renovarToken`): uma só chamada
`POST https://<shop canónica>/admin/oauth/access_token` pela costura injetável
`buscarShopify`, `Content-Type: application/x-www-form-urlencoded`, corpo com
exatamente `client_id`, `client_secret`, `grant_type=refresh_token` e
`refresh_token` (nunca no URL), `redirect: 'manual'`, timeout de 5 s, resposta
limitada a 16 KiB. A resposta é validada como a da troca do `code`: só as chaves
conhecidas, `access_token` não vazio, `scope` exatamente `read_orders`, e
**expiração e `refresh_token` obrigatórios** (senão falha). O refresh token **rota**:
a credencial nova (`access_token` + `refresh_token` + `expires_at`) substitui a
antiga, cifrada, no mesmo `id` com `credential_revision + 1`, num `db.batch` atómico
(audit `shopify.credencial_renovada`, credencial e, no fim, a remoção do lease)
guardado por **integração ligada à shop E lease deste pedido (dono igual e ainda
vivo) E credencial = a lida (`id` + `credential_revision`)**: uma desinstalação,
reinstalação (upsert ou DELETE + INSERT), revogação ou perda do lease concorrente
faz o batch não escrever nada — nunca pisa uma reinstalação nem ressuscita uma
credencial revogada; o pedido relê e entrega o que lá estiver. `expires_at` do
token novo é calculado com o relógio lido depois da resposta, pelo que a validade
só pode ser sobrestimada pela duração da chamada (≤ 5 s).

**Concorrência: no máximo um refresh efetivo por revisão, sem migration.** Um lease
em `integrations.metadata.refresh_em_curso = { credencial, revisao, ate, dono }` toma-se
com **um só `UPDATE` condicional** (só escreve se a integração está ligada à shop, a
credencial é a lida e não há lease vivo para essa credencial e revisão): `changes = 1`
é o vencedor. O `dono` é um valor aleatório gerado por tomada; nunca sai do Worker
(nem resposta, nem audit, nem erros). O lease vale 30 s (`LEASE_REFRESH_MS`) e acaba
sozinho. Quem perde espera, de 250 ms em 250 ms até 8 s (`ESPERA_MAX_MS`), que a
credencial, a integração ou a shop mudem, relê e entrega a revisão nova **sem segunda
chamada de rede e sem erro**; se a espera acaba antes, `503`. Um `503` do vencedor
deixa o lease até expirar (coordenação, não efeito de domínio): as repetições dentro
dos 30 s não voltam a pedir o refresh à Shopify.

Como um lease expirado pode ser tomado por outro pedido, o vencedor tem duas defesas.
(1) **Margem antes da rede**: só chama a Shopify se, pelo relógio real, faltar mais de
`TIMEOUT_TROCA_MS + MARGEM_BATCH_MS` (5 s + 5 s) até ao fim do seu lease; senão
`503` sem rede e sem efeitos. A chamada acaba por timeout no máximo 5 s depois de
enviada e um segundo vencedor só nasce depois do fim do lease (30 s > 10 s), por isso
duas chamadas à Shopify nunca coexistem e o refresh token só se usa uma vez por
revisão. (2) **Posse nas escritas finais**: o audit, a credencial nova, a remoção do
lease e a marcação `refresh_recusado` exigem que o lease continue a ser o do pedido
(dono igual) e vivo; quem o perdeu a meio não escreve nada. Custo conhecido: se a
pausa entre a resposta da Shopify e o batch ultrapassar a margem do lease, nada se
grava e o refresh token rodado perde-se.

**Falhas do refresh:**

| Situação | Resposta | Efeitos |
|---|---|---|
| a Shopify recusa o refresh token: `401`, ou `400` com `error: "invalid_grant"` | `200 {}` | a integração passa a **`reconnect_required`**; audit `shopify.credencial_indisponivel`, `depois = { motivo: 'refresh_recusado' }`; a credencial **não** se apaga e a integração **não** se desliga; `metadata.shop` mantém-se |
| rede, timeout, `5xx`, redirect, outro `4xx` (incl. `400` sem `invalid_grant`, `403`, `429`), JSON inválido, `scope` extra ou em falta, chaves desconhecidas, sem expiração, resposta acima de 16 KiB | `503` «Credenciais temporariamente indisponíveis.» | nenhum (credencial, estado e audit inalterados; só o lease) |
| o lease do pedido está prestes a expirar antes da chamada (menos de 10 s) | `503` | nenhum, sem rede (só o lease) |
| o refresh funcionou mas o token novo nasce com `expires_at` ≤ agora + 60 s | `503` | a credencial nova **fica gravada** (revisão + 1, audit `credencial_renovada`); não se entrega |
| `SHOPIFY_CLIENT_SECRET` ou a restante configuração Shopify em falta | `500` genérico | nenhum, antes de qualquer escrita |

`reconnect_required` é o nome que a BETA-ARCHITECTURE §7.3 documenta para a
ligação perdida; o código só conhecia `ligado` e `desligado`. É idempotente porque
só uma integração `ligado` chega à rede e ao audit: das passagens seguintes em
diante (cadência de 2 minutos) a resposta é `{}` sem rede e sem audit novo. Reconectar
é ação do lojista: o callback (MRA-04) volta a pôr a integração em `ligado` e
substitui a credencial. Um `401` da Shopify por `SHOPIFY_CLIENT_SECRET` errado
também conta como recusa (por decidir no gate). Uma recusa numa **corrida perdida**
não é uma ligação perdida: se ao reler a credencial já avançou de revisão ou o lease já
não é o do pedido, nada se marca nem se audita, e o pedido entrega o que lá estiver
(ou `503` se não houver nada válido).

**Códigos:** `200` (token, ou `{}`), `400` (query ou qualquer corpo), `401` (token revogado,
desconhecido ou em falta), `403` (HOST_TOKEN), `405` (método), `500` (configuração,
credencial ilegível, audit que falha — corpo genérico «Não foi possível concluir o
pedido.», nunca valores), `503` (indisponibilidade, sem efeitos: o runtime salta a
passagem e tenta mais tarde).

**Audit.** Cada entrega bem sucedida grava `shopify.credencial_entregue`
(`store_id`, `ator = agente:<id do agent token>` — o id, nunca o valor —,
`alvo` = a shop, `depois = { credenciais: ['shopify'], revisao }`), guardada pela
revisão lida: uma revisão entretanto revogada, reinstalada ou desligada não se
entrega. A chave é `credenciais` de propósito (a redação do audit apaga chaves com
«token» ou «credential»). O volume, com cadência de 2 minutos, é cerca de 720
linhas por dia e por loja. Nunca há valores no audit, no `integrations.metadata`,
em erros nem em logs (o módulo não tem `console.*`).

**Gaps conhecidos.** (a) **Não há rate limiting** neste endpoint (fica para o M8).
(b) Se o batch do refresh falha depois de a Shopify ter rodado o refresh token, o
novo token perde-se e o antigo já não vale: a passagem seguinte recebe
`invalid_grant` e a integração fica `reconnect_required` — é inerente à rotação.
(c) O `app/uninstalled` e o `shop/redact` (MRA-05) não renovam o token: com um
token expirável já expirado, a verificação responde `503`. (d) A semântica real do
refresh da Shopify só está provada com fakes; o smoke real é um passo humano.
Desenho e escolhas por decidir no gate:
`docs/decisoes/2026-10-08-mra-06-entrega-credenciais.md` (estado «proposta»).

## Credenciais (§3.13)

Envelope encryption: DEK por registo, `aad` ligado à loja, KEK versionada no
secret `CREDENTIALS_KEKS` (`{"<versao>": "<base64 32 bytes>"}`; a mais alta é a
atual). O provisioning **já não usa** este mecanismo desde o M4 — o AGENT_TOKEN
é cunhado no claim e o payload do job não tem envelope. O secret é exigido pelo
callback Shopify (MRA-04, §«Callback Shopify»): sem ele, ou inválido, o
callback responde `500` antes de qualquer efeito e antes de gastar o state. A
entrega ao runtime (`/v1/credenciais`) e o refresh do Shopify são da MRA-06
(§«Entrega de credenciais (MRA-06)»); a credencial Microsoft continua por fazer. Rotação =
`reenvelopar()`, sem tocar na credencial. Revogação = `revogarCredencial()`, ou
`revogacaoStatement()` quando o DELETE tem de entrar num `db.batch` com guarda
(os webhooks Shopify, §«Webhooks Shopify»); a entrega seguinte falha. O browser nunca recebe um token; o audit regista ação
e alvo, nunca valores.

## Registo de hosts (M2-A)

A migration que cria a unicidade de `hosts.nome` (**0002**) tem de estar
aplicada à APP D1 **antes** do primeiro uso de `scripts/registar-host.mjs` —
o script recusa o registo por preflight quando o índice `idx_hosts_nome` ainda
não está na base. Sem a constraint, um registo repetido não falharia no INSERT
e deixaria um host operacional duplicado.

## Ajuda contextual (§11.2)

`app/content/setup/<provider>/<step>.json`, formato `setup-ajuda/1` validado
por `problemasDeAjuda()`. Paridade obrigatória: todo o par de `PARES_SETUP`
tem ficheiro; todo o código de `ERROS_SANITIZADOS` com provider+step tem
entrada em `known_errors`. `last_verified` obrigatório.
