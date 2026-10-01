# Contrato da API — M0 e M1

Contrato escrito antes de os workstreams A (dashboard) e B (agentes)
trabalharem em paralelo (BETA-ARCHITECTURE.md §13). O que aqui está é o que os
módulos de `src/` implementam e os testes verificam. A arquitetura canónica
manda; este ficheiro fixa a forma do fio.

## Dois planos, duas fronteiras

| | Plano da app | Plano de agente |
|---|---|---|
| Hostname | `app.<dominio>` | `agente.<dominio>` |
| Fronteira | Cloudflare Access (Everyone + OTP) | nenhuma — só bearer |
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
| `POST /v1/utilizacao` | agente | reporte `utilizacao/1` (abaixo). Responde às leases pendentes com SETTLE + RELEASE. |
| `GET /v1/comandos` | agente | a tentativa em voo da loja do token (FIFO, no máximo uma): reclama a cabeça `pending` → `running` com `claim_nonce` e lease, ou reentrega a mesma tentativa enquanto a lease vive. `204` sem nada a entregar. Ver §«Comandos de loja». |
| `POST /v1/comandos/<id>/resultado` | agente | resultado da tentativa viva (`claim_nonce` obrigatório no corpo); idempotente por tentativa — a reentrega do mesmo resultado com o mesmo nonce confirma sem escrever; nonce stale ou resultado divergente é `409`; outra loja é `404`. Ver §«Comandos de loja». |
| `GET /v1/credenciais` | agente | `{ "microsoft": { "access_token", "expires_at" }?, "shopify": {...}? }`, `Cache-Control: no-store`. Só material de curta duração, só da loja do token. Cada entrega entra no audit_log — nunca valores. |
| `GET /v1/lease` | agente | lease em vigor da loja do token: `{ lease_seq, montante_micros, moeda_comercial, expira_em }`, ou `204` se não houver crédito disponível. |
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
gravados num único batch tudo-ou-nada, e uma lease nova se houver disponível.
`CUSTO REAL DO FORNECEDOR ≠ CRÉDITO COMERCIAL` — a tarifa beta é 1:1, e isso
é uma tarifa, não uma identidade; as moedas podem divergir (o cliente paga em
EUR, o provider cobra em USD). Liquidação é idempotente: reenviar o mesmo
reporte devolve `ja_liquidada` sem lançar nada; se uma tentativa anterior
gravou o SETTLE e perdeu o RELEASE, o reenvio completa o RELEASE em falta.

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

## Credenciais (§3.13)

Envelope encryption: DEK por registo, `aad` ligado à loja, KEK versionada no
secret `CREDENTIALS_KEKS` (`{"<versao>": "<base64 32 bytes>"}`; a mais alta é a
atual). O provisioning **já não usa** este mecanismo desde o M4 — o AGENT_TOKEN
é cunhado no claim e o payload do job não tem envelope; o secret passa a ser
exigido quando as credenciais dos lojistas chegarem (M3), e sem ele é essa
escrita que falha com 500, antes de qualquer persistência. Rotação =
`reenvelopar()`, sem tocar na credencial. Revogação = `revogarCredencial()`; a
entrega seguinte falha. O browser nunca recebe um token; o audit regista ação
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
