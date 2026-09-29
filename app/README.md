# app/ — control plane do Mail Reply Assistant

Dashboard + API + plano de agente, em Workers com Static Assets sobre a APP D1
(BETA-ARCHITECTURE.md §3.6). Irmão de `website/`, que é o site público e não
se migra.

**M0 — Self-Service Foundation** (a fundação, tudo local e testável, sem
deploy):

- `migrations/0001_schema.sql` — schema da APP D1 (stores, memberships,
  claims, hosts, provisioning_jobs, commands, store_credentials, integrations,
  desired_config_revisions, knowledge_versions, audit_log, usage_ledger);
- `src/identity.js` — fronteira de identidade sobre Cloudflare Access;
- `src/autorizacao.js` — autorização por membership;
- `src/agente.js` — auth bearer do plano de agente (agent token / host token);
- `src/cifra.js` — envelope encryption (DEK por loja, KEK versionada,
  `aad = store_id`);
- `src/claims.js` — claim one-time (só hash persistido);
- `src/ledger.js` — usage_ledger append-only, lease e reporte de utilização;
- `src/audit.js` + `src/segredos.js` — audit append-only com redação;
- `src/ajuda.js` + `src/erros.js` — formato versionado da ajuda de setup;
- `content/campos.json` — projeção de `admissao/campos.py` (gerada por
  `python -m admissao.projecao_app`; nunca editada à mão);
- `CONTRATO-API.md` — o contrato entre o dashboard e os agentes.

**M1 — Account + Store Setup**, o vertical slice `convite → Access → claim →
store + membership owner → wizard passo 1 → desired revisão 1 → provisioning
job criado`:

- `src/worker.js` — o Worker de entrada do plano da app, com as quatro rotas
  de M1 (`POST /api/claim`, `GET /api/lojas`, `GET|POST
  /api/lojas/:id/wizard/loja`);
- `src/loja.js` — a troca claim → store + membership owner, e o slug validado
  aqui e outra vez no host (`tests/casos-slug.json` é lido pelos testes dos
  dois lados);
- `src/onboarding.js` — leitura do onboarding na INTAKE D1 e pré-preenchimento
  do passo 1, pelo mapa projetado de `admissao/onboarding.py`;
- `src/wizard.js` — o passo 1 derivado da desired config (bloqueantes
  respondidos, críticos confirmados); nenhum estado de passo é gravado;
- `src/desired.js` — revisões monotónicas da desired config, com conflito em
  revisão base velha;
- `src/provisioning.js` — criação do provisioning job e do agent token, uma só
  vez, pelo control plane;
- `content/onboarding-mapa.json` — projeção do mapa onb.* → ficha (gerada por
  `python -m admissao.projecao_app`; nunca editada à mão);
- `ui/` — o dashboard (React + TypeScript + Vite, §3.5), com package.json e
  lockfile próprios, a compilar para `dist/`. Só as duas superfícies de M1:
  lista de lojas e passo «Loja».

M1 está **CLOSED**: E3 validado em produção a 2026-09-21
(`app.mailreplyassistant.com` + Cloudflare Access + APP D1 real), ver
`docs/project-memory/work-logs/2026-09-21-m1-e3-production-smoke.md`.
`agente.mailreplyassistant.com` é gate de M2 (emenda de 2026-09-29 à linha E3
de `docs/decisoes/2026-09-17-beta-self-service-first.md`).

O secret `CREDENTIALS_KEKS` (§3.13) é **obrigatório desde M1**: é com ele que o
agent token é cifrado dentro do payload do provisioning job. Sem ele a conclusão
do passo «Loja» falha com 500 e nada é gravado — nunca fica um token em claro.

## Testes

```
cd app && npm test          # node --test, sem dependências
cd app/ui && npm ci && npm test        # typecheck (tsc --noEmit) + node --test
cd app/ui && npm run build             # typecheck + build para ../dist
```

Os testes de `ui/` correm TypeScript direto em `node --test` (type stripping,
Node ≥ 22.18), sem framework e sem dependência nova. Vivem em `ui/tests/`, fora
do `include` do `tsconfig.json`, por isso não entram no bundle.

Os testes correm a APP D1 sobre `node:sqlite` em memória através de um
adaptador com a interface do binding D1 (`tests/d1-memoria.js`), por isso as
migrations, o ledger e o isolamento são verificados contra SQL real.

O `node:sqlite` não é a D1. As construções centrais do ledger — `INSERT ...
SELECT ... HAVING`, `INSERT ... RETURNING`, os índices únicos parciais da lease
e o `db.batch()` tudo-ou-nada com `meta.changes` por statement — foram também
exercitadas no motor local oficial da D1 (workerd, via wrangler/miniflare) a
17/09/2026: todas suportadas, com o mesmo comportamento que os testes assumem.
O procedimento, as versões e o resultado estão em
`docs/project-memory/work-logs/2026-09-17-ledger-gates-pre-m1.md`. Correr o
smoke não faz parte do `npm test` — obriga a instalar o wrangler, e a app não
tem dependências; repete-se quando as SQL centrais do ledger mudarem.

## O que NÃO está aqui (macros seguintes)

Passos 2–6 do wizard, `provisionador.py` e `sincronizar.py` (M2), OAuth
Microsoft/Shopify e corretor a servir o runtime (M3), enforcement de crédito no
runtime (M3), replay e publicação (M5). O job de provisionamento é criado, mas
**nada é escrito num host**: quem o executa é M2. Ver ROADMAP.md e
BETA-ARCHITECTURE.md §12.
