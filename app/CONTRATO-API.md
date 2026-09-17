# Contrato da API — M0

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

## Plano da app (M1+; a fronteira é M0)

`identity(request, { teamDomain, audience })` verifica
`Cf-Access-Jwt-Assertion` (RS256 contra o JWKS do team domain, com `iss`,
`aud` e `exp`). Devolve `{ id, email }`; `espelharPerfil()` mantém o espelho
em `users`. Sem JWT válido: 401. Não há outro caminho de autenticação.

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
| `POST /v1/provisioning/claim` | host | claim atómico e server-side: atribui no máximo um job `pending` do pool do host. O pedido não nomeia loja; o payload do job não nomeia host. |
| `POST /v1/provisioning/<job>/passo` | host | progresso (`passo` nomeado, estados de §5). |
| `POST /v1/provisioning/<job>/resultado` | host | resultado final. |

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

`consumirClaim()`:

| Situação | Resultado |
|---|---|
| primeira apresentação válida | `consumido`, com `consumido_por` gravado |
| mesmo token, mesma identidade | `replay` — o caller redireciona para a loja |
| inexistente · expirado · consumido por outro | 404 idêntico, indistinguível |
| identidade ≠ email convidado | 403 «este convite é para outro endereço», sem revelar qual |

A troca claim → store + membership owner é M1; M0 deixa o estado gravado que
ela precisa.

## Credenciais (§3.13)

Envelope encryption: DEK por loja, `aad = store_id`, KEK versionada no secret
`CREDENTIALS_KEKS` (`{"<versao>": "<base64 32 bytes>"}`; a mais alta é a
atual). Rotação = `reenvelopar()`, sem tocar na credencial. Revogação =
`revogarCredencial()`; a entrega seguinte falha. O browser nunca recebe um
token; o audit regista ação e alvo, nunca valores.

## Ajuda contextual (§11.2)

`app/content/setup/<provider>/<step>.json`, formato `setup-ajuda/1` validado
por `problemasDeAjuda()`. Paridade obrigatória: todo o par de `PARES_SETUP`
tem ficheiro; todo o código de `ERROS_SANITIZADOS` com provider+step tem
entrada em `known_errors`. `last_verified` obrigatório.
