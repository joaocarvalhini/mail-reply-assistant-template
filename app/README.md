# app/ — control plane do Mail Reply Assistant

Dashboard + API + plano de agente, em Workers com Static Assets sobre a APP D1
(BETA-ARCHITECTURE.md §3.6). Irmão de `website/`, que é o site público e não
se migra.

**M0 — Self-Service Foundation** (a fundação, tudo local e testável, sem
deploy):

- `migrations/0001_schema.sql` — schema da APP D1 (stores, memberships,
  claims, hosts, provisioning_jobs, commands, store_credentials, integrations,
  desired_config_revisions, knowledge_versions, audit_log, usage_ledger);
- `migrations/0002_provisioning_retry.sql` — unicidade operacional de
  `hosts.nome` e recuo entre tentativas (`available_at`);
- `migrations/0003_claim_nonce.sql` — `claim_nonce`: identidade única por
  entrega de claim (as escritas de token exigem igualdade exata do nonce);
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
- `src/provisioning.js` — criação do provisioning job, uma só vez, pelo
  control plane; o AGENT_TOKEN é cunhado no claim (M4), nunca na criação; cada
  entrega de claim é identificada por um `claim_nonce` único (migration 0003) —
  é o identificador oficial da tentativa: as escritas de token e o audit da
  atribuição exigem igualdade exata desse nonce (dois claims concorrentes do
  MESMO host não se invalidam), e o passo e o resultado também o exigem (uma
  mensagem atrasada de uma tentativa anterior nunca atua sobre a tentativa
  nova);
- `content/onboarding-mapa.json` — projeção do mapa onb.* → ficha (gerada por
  `python -m admissao.projecao_app`; nunca editada à mão);
- `ui/` — o dashboard (React + TypeScript + Vite, §3.5), com package.json e
  lockfile próprios, a compilar para `dist/`. Só as duas superfícies de M1:
  lista de lojas e passo «Loja».

M1 está **code complete**; o elo do Access só fica provado com o Cloudflare
Zero Trust configurado (E3), que é ação humana externa.

**M2-E Pass 1 — estado real reportado** (control plane; o `sincronizar.py`
do host é o Pass 2, depois do freeze de M2-C):

- `migrations/0004_store_runtime_state.sql` — a projeção da realidade que o
  host reporta (uma linha por loja; só saúde, estado da passagem, regime,
  dry_run, última passagem e os dois relógios);
- `src/estado.js` — `POST /v1/estado`: valida o `situacao/1` (fail-closed,
  chaves fechadas, paridade com o Python por `tests/situacao-1.json`), deriva
  a loja do AGENT_TOKEN e grava por UPSERT condicional à ordem; e a leitura
  `runtime` que o dashboard mostra — `null` enquanto não houver relato.

O secret `CREDENTIALS_KEKS` (§3.13) deixou de ser usado pelo provisioning no
M4: o AGENT_TOKEN é cunhado no claim e o payload do job (`provisionar/3`) não
tem envelope, por isso a criação do job não precisa de KEK. O secret passa a
ser exigido quando as credenciais dos lojistas chegarem (M3) — sem ele é essa
escrita que falha com 500, antes de qualquer persistência.

## Follow-ups técnicos conhecidos

- **Relógio do plano da app (LOW-3):** o plano de agente e o provisioning já
  não consultam a data do sistema — o `relogio` é costura injetada do Worker
  (`criarWorker({ relogio })`, uma instância por worker, sem estado de módulo).
  O plano da app ainda pode cair em `new Date()` global (p. ex. o omissão de
  `agora` em `identity()`/`espelharPerfil()`): não bloqueia M2-A/B e fica
  registado para quando esse plano for endurecido.

## Migrations e recuperação operacional (APP D1)

As migrations vivem em `migrations/` e aplicam-se pelo wrangler, que regista
as aplicadas em `d1_migrations`. A 0002 tem uma propriedade importante: a
única statement que pode falhar por dados existentes (o índice único
`idx_hosts_nome`) corre PRIMEIRO — se falhar, a base fica exatamente como
estava e a reexecução completa depois de corrigidos os duplicados, sem SQL
manual (prova: `tests/migracoes.test.js`, MEDIUM-1 B/C/D).

Uma base que sofreu uma execução PARCIAL da versão antiga da 0002 (a que
corria o `ALTER TABLE` antes do índice) não tem essa garantia — fica com
`available_at` criado mas a migration por registar, e a reexecução morre em
«duplicate column name». A recuperação é MANUAL e só acontece antes da
aplicação futura à D1 real (nunca foi aplicada):

1. **Inspecionar o estado**, sem escrever nada:
   `SELECT name FROM sqlite_master WHERE type = 'index' AND name = 'idx_hosts_nome';`
   `PRAGMA table_info(provisioning_jobs);` — ver se `available_at` existe;
   `SELECT * FROM d1_migrations;` — ver se a 0002 ficou registada.
2. **Identificar o estado parcial**: `idx_hosts_nome` ausente +
   `available_at` presente + 0002 por registar = execução parcial antiga.
3. **Resolver hosts duplicados** antes de mais nada — é a única falha de
   dados possível: listar os nomes repetidos
   (`SELECT nome, COUNT(*) FROM hosts GROUP BY nome HAVING COUNT(*) > 1;`)
   e renomear/rever os hosts operacionais afetados.
4. **Recuperar de forma segura**: apagar a coluna parcial
   (`ALTER TABLE provisioning_jobs DROP COLUMN available_at;` — SQLite ≥ 3.35)
   e reexecutar a migration completa; o wrangler regista-a em
   `d1_migrations` só depois de todas as statements passarem.
5. **Verificar o resultado**: índice presente, coluna presente, migration
   registada, e `INSERT` de nome duplicado recusado.

A 0003 (`claim_nonce`) não tem dados que a possam fazer falhar — é um
`ALTER TABLE ADD COLUMN` simples. **Não é idempotente sob execução SQL
estrita**: reexecutada manualmente falha com «duplicate column name» (o
SQLite não tem `ADD COLUMN IF NOT EXISTS`). É segura operacionalmente porque
o wrangler não re-aplica migrations já registadas em `d1_migrations`; só o
runner de migrations dos testes tolera esse erro exato, para a re-aplicação
da suite não falhar. Não contar com «idempotente na re-aplicação manual».

**Ordem operacional de deploy (0003 e seguintes):**

1. aplicar as migrations necessárias à APP D1;
2. confirmar o schema (`PRAGMA table_info(provisioning_jobs);` — a coluna
   `claim_nonce` tem de lá estar);
3. só depois fazer deploy do código que referencia `claim_nonce`.

Se o código subir antes da 0003, **o provisioning quebra**: o claim, o passo
e o resultado referenciam a coluna em todas as statements de escrita.

A 0004 (`store_runtime_state`, M2-E) é `CREATE TABLE IF NOT EXISTS`:
idempotente mesmo sob execução estrita. Mesma ordem: se o código de M2-E
subir antes dela, `POST /v1/estado` e a vista da loja no dashboard falham
(a tabela não existe) — aplicar a migration primeiro.

A 0006 (`store_runtime_state.pausada`, M2-F) é um `ALTER TABLE ADD COLUMN`
simples, como a 0003: sem dados que a façam falhar, não idempotente sob
execução estrita. As linhas existentes ficam `NULL` (desconhecido) até ao
relato seguinte de um host M2-F. Mesma ordem: 0006 → Worker → runtime do
host (CONTRATO-API §«Pausar e retomar», «Ordem de deploy»).



```
cd app && npm test          # node --test, sem dependências
cd app && npm run test:calendario    # a suite com a data do sistema fixa (B1:
                                     # prova que nenhum teste depende do calendário)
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

## Deploy do plano de agente (M2-D)

O lado control plane do primeiro host real. Nada disto corre no `npm test`:
são comandos para o operador, em `app/`, com o wrangler autenticado na conta
certa. O runbook do host é
[`docs/template/como-preparar-um-host.md`](../docs/template/como-preparar-um-host.md)
(precondições C2–C7 e gate G2).

**Rota.** O `wrangler.toml` publica
`agente.mailreplyassistant.com/v1/*` como rota de zona path-qualified
(`zone_name = "mailreplyassistant.com"`), ao lado do custom domain da app —
nunca `custom_domain` para o hostname de agente (`tests/wrangler-agente.test.js`
recusa-o). O `wrangler deploy` avisa que a rota «will attempt to serve Assets
on a configured path»: é o aviso genérico de uma rota com path num Worker com
Static Assets, e não se aplica — `run_worker_first` inclui `/v1/*`, por isso
esses pedidos vão sempre primeiro ao Worker.

**O que depende da conta Cloudflare** (não versionado, não inventado aqui):

- o **registo DNS proxied** de `agente` na zona. Uma rota de zona não cria
  DNS: sem registo o hostname não resolve. No painel: *DNS → Records → Add
  record*, tipo `AAAA`, nome `agente`, conteúdo `100::`, **Proxied** (o
  endereço é o descartável da documentação da Cloudflare para hostnames só
  servidos por Workers — o pedido nunca chega a origem nenhuma);
- **nenhuma aplicação Access** pode cobrir `agente.mailreplyassistant.com`
  (nem por wildcard `*.mailreplyassistant.com`): o plano de agente é só
  bearer (§3.7). Confirmar em *Zero Trust → Access → Applications*;
- a conta em que o wrangler está autenticado tem de ser a dona da zona e das
  duas D1 (`npx.cmd wrangler whoami` no PowerShell).

**Sequência** (a ordem importa: migrations antes do código, §«Ordem
operacional de deploy» acima):

```powershell
# Executar na mesma sessão PowerShell 5.1, a partir de app/. Parar perante qualquer falha.
function Confirmar-CodigoSaida { if ($LASTEXITCODE -ne 0) { throw "Comando falhou (exit $LASTEXITCODE)." } }

# 0. Conta certa e ponto de restauro da APP D1 (anotar o bookmark).
npx.cmd wrangler whoami
Confirmar-CodigoSaida
npx.cmd wrangler d1 time-travel info mail-reply-assistant-app
Confirmar-CodigoSaida

# 1. Migrations: listar as pendentes, aplicar, verificar.
npx.cmd wrangler d1 migrations list mail-reply-assistant-app --remote
Confirmar-CodigoSaida
# Conferir a conta, a APP D1 e a lista antes da primeira escrita remota.
npx.cmd wrangler d1 migrations apply mail-reply-assistant-app --remote
Confirmar-CodigoSaida
npx.cmd wrangler d1 migrations list mail-reply-assistant-app --remote   # → «No migrations to apply»
Confirmar-CodigoSaida
npx.cmd wrangler d1 execute mail-reply-assistant-app --remote --command "SELECT name FROM d1_migrations ORDER BY id"
Confirmar-CodigoSaida
#   → 0001_schema.sql … 0006_runtime_pausada.sql, por esta ordem e só estas
npx.cmd wrangler d1 execute mail-reply-assistant-app --remote --command "PRAGMA table_info(commands)"
Confirmar-CodigoSaida
#   → inclui claim_nonce, lease_expires_at, available_at e queue_seq (0005)

# 2. DNS proxied de `agente` e verificação do Access — painel (ver acima).

# 3. Build do dashboard e deploy do Worker (rota incluída).
Push-Location ui
try {
  npm.cmd ci
  Confirmar-CodigoSaida
  npm.cmd run build
  Confirmar-CodigoSaida
} finally { Pop-Location }
npx.cmd wrangler deploy --dry-run        # só local: confere bindings e rotas
Confirmar-CodigoSaida
npx.cmd wrangler deploy
Confirmar-CodigoSaida
npx.cmd wrangler deployments list
Confirmar-CodigoSaida

# 4. Smoke da rota (G2): sem credencial, 401 JSON antes de qualquer escrita.
curl.exe -sS -o NUL -w '%{http_code} %{content_type}\n' -X POST https://agente.mailreplyassistant.com/v1/provisioning/claim
Confirmar-CodigoSaida
#   → 401 application/json. HTML ou 200 = rota errada (SPA no hostname de agente).
curl.exe -sS -o NUL -w '%{http_code} %{content_type}\n' https://agente.mailreplyassistant.com/
Confirmar-CodigoSaida
#   → nunca 200 HTML: fora de /v1/* o hostname não tem Worker nem assets.

# 5. Registo do host no pool beta (C5). O HOST_TOKEN sai UMA vez, no fim.
$NomeHostM2D = 'beta-1'  # substituir pelo nome real, validado pelo script
node scripts/registar-host.mjs --nome $NomeHostM2D --pool beta --remote
Confirmar-CodigoSaida
npx.cmd wrangler d1 execute mail-reply-assistant-app --remote --command "SELECT id, nome, pool, visto_em FROM hosts WHERE nome = '$NomeHostM2D'"
Confirmar-CodigoSaida
```

O `registar-host.mjs` recusa correr sem `idx_hosts_nome` (0002) e recusa um
pool onde o control plane não cria jobs (só `beta`, o `POOL_PADRAO`) sem
`--permitir-pool-novo` — uma gralha no pool era um host registado que nunca
recebe trabalho. Nome repetido falha no INSERT e não imprime token. Se o
wrangler falhar DEPOIS de o INSERT chegar à base, a linha fica sem token
conhecido: apaga-se à mão (runbook, L7) antes de repetir.

**Loja e job de teste (C7).** Pelo fluxo canónico do produto — sem SQL
ad-hoc em `provisioning_jobs`, sem endpoint admin e sem contornar o Access:

1. **Onboarding de teste** na INTAKE, pelo formulário público do website
   (`POST /api/onboarding`), com um nome de loja inequivocamente de ensaio.
   A resposta traz o `id`; também se lê em `GET /api/admin/onboardings`
   (`website/README.md`).
2. **Convite** — o único passo operacional, porque `criarClaim()` não tem
   outro caller:

   ```powershell
   $EmailOperador = 'operador@exemplo.pt'  # substituir pelo email usado no Access
   $OnboardingId = '00000000-0000-4000-8000-000000000000'  # substituir pelo id da INTAKE
   node scripts/emitir-convite.mjs --email $EmailOperador --onboarding $OnboardingId --remote
   Confirmar-CodigoSaida
   ```

   Corre o `criarClaim()` canónico e leva ao wrangler só o SQL com o hash.
   Antes de escrever, recusa (leitura apenas): um onboarding sem
   `onb.nome_loja` ou com um nome que não dá slug; um onboarding que já deu
   loja; convites pendentes do mesmo onboarding — dois links usados davam
   duas lojas e dois jobs no pool (C6). `--substituir-pendentes` expira os
   pendentes e emite o novo num batch D1. O próprio INSERT confirma que o
   onboarding ainda está elegível, mesmo se o preflight ficou desatualizado. O link
   `https://app.mailreplyassistant.com/claim#<token>` é impresso **uma vez**,
   depois do INSERT confirmado: abre-se logo no browser, não se copia.
3. **Claim no browser:** abrir o link → Access (OTP para esse email) → a loja
   nasce com o operador como `owner`.
4. **Wizard, passo «Loja»:** confirmar os campos críticos e submeter. Quando
   o passo fecha, o Worker cria o job — `pending`, pool `beta`, sem
   `host_id`, payload `provisionar/3` sem token. Verificar (C6/C7):

   ```powershell
   npx.cmd wrangler d1 execute mail-reply-assistant-app --remote --command "SELECT id, store_id, estado, pool, host_id, attempts, created_at FROM provisioning_jobs WHERE pool = 'beta' AND estado IN ('pending','running')"
   Confirmar-CodigoSaida
   #   → uma única linha: a do job de teste, pending, host_id NULL, attempts 0
   ```

O `tests/m2d-control-plane.test.js` prova esta composição ponta a ponta em
memória: os dois scripts contra D1 com SQL real, o fluxo canónico pelo
Worker e o protocolo do host no hostname lido do `wrangler.toml`.

## O que NÃO está aqui (macros seguintes)

Passos 2–6 do wizard, `provisionador.py` e `sincronizar.py` (M2), OAuth
Microsoft/Shopify e corretor a servir o runtime (M3), enforcement de crédito no
runtime (M3), replay e publicação (M5). O job de provisionamento é criado, mas
**nada é escrito num host**: quem o executa é M2. Ver ROADMAP.md e
BETA-ARCHITECTURE.md §12.
