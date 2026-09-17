# Ledger M0 — os três gates pré-M1 — 17/09/2026

Nível 3. Registo factual do fecho dos três gates identificados na revisão do
commit `3d7b0d2` («harden M0 ledger invariants»). Não é fonte de verdade,
changelog nem backlog: o estado atual está em `app/src/ledger.js`,
`app/migrations/0001_schema.sql` e `app/tests/ledger.test.js`. Arquitetura:
BETA-ARCHITECTURE.md §3.19.

## Gate 1 — o caminho real de constraint do SETTLE

Coberto por `app/tests/ledger.test.js`, «corrida perdida no SETTLE: o índice
único recusa, relê e reporta ja_liquidada».

Não é um `Promise.all` sobre `tests/d1-memoria.js`: o adaptador não é
reentrante (um `BEGIN`/`COMMIT` partilhado por `batch()`) e um teste desses
mediria o escalonamento do `node:sqlite`, não o comportamento da D1. A
abordagem determinística mínima é interpor a liquidação concorrente na janela
exata — um `db` de teste cujo `batch()` corre uma liquidação vencedora real
antes de delegar no `batch()` verdadeiro. Assim:

- a leitura inicial de `liquidarLease()` não vê SETTLE nenhum;
- entre essa leitura e o batch existe já um SETTLE válido (e o seu RELEASE);
- o batch tenta o segundo SETTLE e perde por `idx_ledger_lease_settle`
  (o teste fixa o erro: `assert.match(String(erroDoBatch), /UNIQUE/)`);
- `liquidarLease()` relê e devolve `estado === 'ja_liquidada'`, com o SETTLE
  que ganhou (900 000 micros, não os 1 200 000 desta tentativa);
- o ledger fecha com exatamente 1 SETTLE e 1 RELEASE, reservado a 0.

## Gate 2 — smoke no motor D1/workerd

O `node:sqlite` dos testes não é a D1. As SQL centrais do patch foram
exercitadas no motor local oficial, sem deploy e sem recursos remotos.

Ambiente (instalado fora do repositório, no scratchpad da sessão — a app
continua sem dependências):

- `wrangler 4.110.0`, `miniflare 4.20260708.1`, `workerd 1.20260708.1`
- `node v24.19.0`, Windows 10

Comandos:

```
wrangler d1 execute d1-smoke --local --persist-to C:/d1smoke \
  --file app/migrations/0001_schema.sql
wrangler d1 execute d1-smoke --local --persist-to C:/d1smoke --file smoke.sql
wrangler d1 execute d1-smoke --local --persist-to C:/d1smoke --command "<SETTLE duplicado>"
node mf-ledger.mjs   # miniflare: binding D1 real a correr o app/src/ledger.js
```

Statements exercitadas e resultado:

| Construção | Resultado |
|---|---|
| Migration `0001_schema.sql` inteira | aplica; as 3 partial unique indexes ficam em `sqlite_master` |
| `INSERT ... SELECT ... HAVING` (lancar) | grava, `meta.changes = 1` |
| O mesmo com a guarda de moeda a reprovar | `success = true`, `meta.changes = 0`, zero linhas, **sem erro** |
| `INSERT ... SELECT ... HAVING ... RETURNING` (emitirLease) | devolve `lease_seq = 1` |
| O mesmo com a guarda de saldo a reprovar | zero linhas → `ErroHttp 409` |
| `idx_ledger_lease_settle` (SETTLE duplicado) | `UNIQUE constraint failed: usage_ledger.store_id, usage_ledger.lease_seq: SQLITE_CONSTRAINT` |
| `db.batch()` SETTLE + RELEASE | liquida; `meta.changes` por statement disponível no array de resultados |
| `db.batch()` com a 2.ª statement a violar a PK | rollback integral: contagem igual antes e depois |
| `saldo()` sobre o motor real | `atribuido 10 000 000 · utilizado 1 200 000 · reservado 0 · disponível 8 800 000` |

Nenhuma construção falhou: **não há blocker de motor para M1**. O ponto que
mais importava confirmar é o `meta.changes` — `lancar()` e a defesa nova do
Gate 3 dependem dele, e a D1 reporta-o por statement, inclusive dentro de
`batch()`.

Duas fricções de ambiente, registadas para quem repetir o smoke:

- o npm 11 bloqueia install scripts por omissão e o binário do workerd nunca
  chega a ser instalado — o wrangler falha com «internal error» opaco. Resolve
  com `npm approve-scripts workerd` antes do install;
- `wrangler d1 execute --local` abre a base pelo caminho de persistência e
  falha com `SQLITE_CANTOPEN` quando esse caminho tem espaços (o perfil deste
  Windows tem). Resolve com `--persist-to` para um caminho sem espaços;
- o `wrangler` mais recente (4.134.0) traz `miniflare 5 …-alpha`, com outra
  forma de opções e o mesmo erro opaco. O smoke correu em 4.110.0, a última
  série com miniflare 4 estável.

## Gate 3 — `batch()` que termina sem erro e sem gravar

O caminho é alcançável. As duas statements do batch são
`INSERT ... SELECT ... HAVING`: quando a guarda de moeda reprova, inserem zero
linhas **sem erro** (confirmado no motor real, Gate 2). Basta o ledger da loja
ter moedas comerciais misturadas — só possível por escrita fora do `lancar()`,
que é exatamente a corrupção contra a qual `saldo()` já se defende — para
`MIN(moeda_comercial)` deixar de ser a moeda da reserva. O batch passava, nada
ficava gravado e `liquidarLease()` devolvia `liquidada` sobre um ledger
intocado: a lease dava-se por fechada sem SETTLE nem RELEASE.

Defesa mínima em `app/src/ledger.js`: somar `meta.changes` dos resultados do
`batch()` e recusar com 409 quando não são exatamente 2. Não há estado a
limpar — o batch é tudo-ou-nada e nada ficou gravado; a lease continua aberta
e o retry volta a tentar depois de a mistura de moedas ser corrigida. Teste:
«batch sem erro mas sem linhas gravadas não passa por liquidação» (falha sem a
defesa, verificado).

## Gates

`app: npm test` 78 OK · `test_assistente` 783 OK · `test_onboarding` +
`test_ativacao` + `test_descoberta` + `test_projecao_app` 260 OK · smoke
D1/workerd 10/10 · `git diff --check` limpo. Sem deploy, sem rede de
produção, sem recursos remotos.

## Pendência

- M1 fica desbloqueada quanto a estes três gates.
- O smoke D1/workerd é manual e não está no CI: o CI corre sem `npm install`
  de propósito (`.github/workflows/testes.yml`) e o workerd traria uma
  dependência binária. Repetir à mão quando as SQL centrais do ledger mudarem.
