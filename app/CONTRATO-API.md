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
| `POST /v1/estado` | agente | corpo `situacao/1` (o formato que `situacao.py --json` já produz) + métricas agregadas + projeções. A loja é a do token. |
| `POST /v1/utilizacao` | agente | reporte `utilizacao/1` (abaixo). Responde às leases pendentes com SETTLE + RELEASE. |
| `GET /v1/comandos` | agente | comandos `pending` da loja do token, não expirados. Marca `running` com prazo. |
| `POST /v1/comandos/<id>/resultado` | agente | resultado do comando; idempotente — reentrega do mesmo resultado não reexecuta (o execution ledger é do runtime, §5). |
| `GET /v1/credenciais` | agente | `{ "microsoft": { "access_token", "expires_at" }?, "shopify": {...}? }`, `Cache-Control: no-store`. Só material de curta duração, só da loja do token. Cada entrega entra no audit_log — nunca valores. |
| `GET /v1/lease` | agente | lease em vigor da loja do token: `{ lease_seq, montante_micros, moeda_comercial, expira_em }`, ou `204` se não houver crédito disponível. |
| `POST /v1/provisioning/claim` | host | claim atómico e server-side: atribui no máximo um job `pending` do pool do host. O contrato do corpo é fechado — **ausente ou `{}`**; `null`, array, escalar ou qualquer campo (nomear loja incluído) é `400`. Resposta `200` (abaixo) ou `204` sem trabalho, com `Cache-Control: no-store`. |
| `POST /v1/provisioning/<job>/passo` | host | progresso (`passo` nomeado, alfabeto `[a-z0-9_-]`). Só o host dono do job: outro host recebe `404`. A escrita é condicional (`id` + `host_id` + `estado = 'running'` na própria statement): a guarda de ownership é a escrita, não uma leitura prévia. Id percent-encoded inválido é `400`. |
| `POST /v1/provisioning/<job>/resultado` | host | resultado final (`succeeded`/`failed`, `erro` opcional sem segredos). Idempotente: a reentrega do mesmo resultado confirma sem reexecutar; divergente é `409`. Mesma escrita condicional do passo: de dois resultados em corrida só um vence. O `erro` é truncado a 500 caracteres e qualquer sequência com a FORMA de um token (base64url, 43 caracteres) é redigida antes de persistir — o control plane só conhece o hash, por isso a redação é pela forma, e um host que inclua o seu próprio `AGENT_TOKEN` numa mensagem de erro não o vê em D1 nem no dashboard. |

Corpos do plano de agente têm limite de 16 KB **em bytes, aplicado durante a
leitura do stream** — um corpo chunked sem `Content-Length` não contorna o
limite, e um `Content-Length` inválido é `400` (nunca um número estranho
aceite). No plano da app o limite é 512 KB, com a mesma semântica.

A configuração que impede o hostname de agente de servir a SPA/assets (rota
path-qualified, nunca `custom_domain`) é verificada em
`tests/wrangler-agente.test.js` sobre o `wrangler.toml` versionado: uma rota
incompatível futura falha em teste, não em produção.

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
           "payload": { "versao": "provisionar/3", "slug": "...", "nome": "...",
                        "desired_revision": 1, "agent_token": "<em claro, uma vez>" } } }
```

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

O payload persistido do job é `provisionar/3`: só material estrutural
(versão, slug, nome, revisão) — **não existe `agent_token_envelope`**. Jobs
`provisionar/2` pendentes (formato antigo, com envelope cifrado) são
transicionados no claim: o envelope é obsoleto e nem é lido — uma KEK antiga
em falta ou um envelope corrompido não impedem o claim —, o job é persistido
em `provisionar/3` sem material secreto antigo e o host recebe só o token
novo. Um job cujo payload esteja estruturalmente corrompido é marcado
`failed` com um erro seguro e o claim continua ao candidato seguinte: um job
venenoso nunca bloqueia o pool.

Nota de auditoria (decisão M2-B): o audit da **atribuição** vai dentro do
batch do claim — é a única escrita cuja falha depois do commit destruiria uma
entrega (o host ficava sem a credencial que lhe foi revogada). O audit do
**resultado** final fica depois do commit de propósito: aí uma falha de
telemetria devolve `500`, o host reenvia o resultado e a reentrega é
confirmada na via idempotente — nenhuma credencial fica em risco, e incluir o
INSERT no batch exigiria uma subquery para o `store_id` sem ganho de
segurança.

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
em claro existe no email do convite e mais lado nenhum.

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
