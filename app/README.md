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
- `src/utilizacao.js` — `GET /v1/lease` e `POST /v1/utilizacao` (BR-01): a
  política da lease, a liquidação idempotente e a regra da lease perdida, sobre
  `ledger.js`;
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
tem envelope, por isso a criação do job não precisa de KEK. O secret é exigido
pelo callback Shopify (MRA-04, abaixo): sem ele, ou inválido, o callback
responde 500 antes de qualquer persistência e antes de gastar o state.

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

A 0007 (`shopify_oauth_states`, MRA-02) é `CREATE TABLE IF NOT EXISTS`:
idempotente mesmo sob execução estrita. Guarda só o hash do state OAuth da
Shopify e os bindings (shop, loja, utilizador, criação, expiração) para o
consumo atómico de uso único. As primitivas estão em `src/shopify-oauth.js`
(shop `*.myshopify.com`, HMAC do callback, state + cookie assinado). A rota de
instalação (MRA-03, abaixo) é a primeira a usar a tabela: o código dela
referencia `shopify_oauth_states` em cada pedido, por isso a 0007 tem de estar
aplicada antes do deploy desse código (migration primeiro, código depois); o
callback (MRA-04, abaixo) consome-o. O comentário da própria migration («nenhuma rota usa esta
tabela ainda») ficou desatualizado — as migrations não se editam; vale este
parágrafo. Decisão: `docs/decisoes/2026-10-07-mra-02-shopify-oauth-state-d1.md`.

A 0008 (`idx_integrations_shopify_shop`, MRA-04) é `CREATE UNIQUE INDEX IF NOT
EXISTS` parcial sobre `json_extract(metadata, '$.shop')` com
`provider = 'shopify'`: idempotente mesmo sob execução estrita e sem alterar
linhas. Garante na base de dados que uma shop só está ligada a uma loja, também
perante callbacks concorrentes; a guarda do callback fica como caminho rápido.
Se já existirem duas lojas com a mesma shop, a 0008 **falha de forma explícita**
(`UNIQUE constraint failed`) e o índice não é criado; a correção dos dados é uma
ação humana. Antes de aplicar, listar os duplicados (deve devolver zero linhas):
`SELECT json_extract(metadata,'$.shop') AS shop, COUNT(*) FROM integrations WHERE provider='shopify' GROUP BY shop HAVING COUNT(*) > 1`.
As linhas `shopify` têm de ter metadata JSON válido. Ordem: 0008 aplicada e
confirmada → código da MRA-04. Decisão:
`docs/decisoes/2026-10-07-mra-04-shopify-callback.md`.

## Instalação Shopify — início do OAuth (MRA-03)

`GET /api/lojas/:id/shopify/instalar` (`src/worker.js`, `src/shopify-oauth.js`)
é a primeira metade do OAuth authorization-code da Shopify (BETA-ARCHITECTURE
§7.3): valida a shop, emite o state e responde `302` para
`https://<shop>/admin/oauth/authorize` com o `Set-Cookie` do state. Não troca
código, não guarda tokens e não faz chamadas de rede; o callback é a MRA-04
(§«Callback Shopify», abaixo). O contrato do fio está em `CONTRATO-API.md` §«Instalação Shopify».

**Configuração.** Falta de qualquer valor, segredo do cookie com menos de 32
caracteres ou igual ao client secret, ou `SHOPIFY_REDIRECT_URI` que não seja um
URL `https` sem credenciais nem fragmento, dá `500` genérico (fail-closed, sem
fallback e sem dizer o que falta). Até um humano a configurar, a rota responde
500 — é o comportamento pretendido.

| Nome | Tipo | Para quê |
|---|---|---|
| `SHOPIFY_CLIENT_ID` | var pública (`[vars]`) | o `client_id` do authorize; `[A-Za-z0-9_-]+` |
| `SHOPIFY_REDIRECT_URI` | var pública (`[vars]`) | o `redirect_uri` do authorize, usado tal como está; tem de ser o URL do callback registado na app Shopify. **Nunca derivado do Host nem de cabeçalhos do pedido** |
| `SHOPIFY_CLIENT_SECRET` | Workers Secret | verifica o `hmac` do pedido de instalação e o do callback (MRA-04) e vai no corpo da troca do `code`. **Nunca assina o cookie** |
| `SHOPIFY_OAUTH_STATE_SECRET` | Workers Secret **dedicado** | chave (HKDF) do cookie do state; ≥ 32 caracteres aleatórios e **diferente** do client secret |

Esta tarefa NÃO altera o `wrangler.toml` nem nenhuma configuração remota: as
duas vars acrescentam-se ao `[vars]` e os dois secrets criam-se
(`wrangler secret put SHOPIFY_CLIENT_SECRET`, `wrangler secret put
SHOPIFY_OAUTH_STATE_SECRET`; valores só pelo stdin do wrangler, nunca no
repositório) numa ação humana de deploy. Gerar o segredo do cookie com, p. ex.,
`openssl rand -base64 48`.

**Ordem de deploy:** 1. migration `0007` aplicada à APP D1 e confirmada
(`SELECT name FROM d1_migrations`) → 2. vars e secrets acima configurados →
3. deploy do código. Com o código antes da 0007, cada pedido válido falha com
500 ao gravar o state; sem a configuração, falha com 500 antes de gravar.

**Sem caminho manual.** A shop só vem da query de um pedido de instalação
assinado pela Shopify (`hmac` verificado antes de ler qualquer outro
parâmetro). Não há campo para o lojista escrever o domínio, nem rota de
operação/recuperação que use uma shop sem HMAC: se essa necessidade
surgir, é uma decisão e uma rota próprias, nunca um modo silencioso desta.

**Frescura.** Depois do `hmac`, o `timestamp` da query tem de ser um inteiro
decimal de segundos desde a época (só dígitos, sem sinal, espaços nem zeros à
esquerda) e estar na janela face ao relógio do Worker: no máximo 300 s de idade
e no máximo 60 s no futuro, limites inclusivos. Ausente, malformado ou fora da
janela dá `403` com mensagem fixa, sem state nem audit.

**Limite de abuso.** No máximo 5 states vivos (`MAX_STATES_VIVOS`) por par
loja+utilizador; o 6.º pedido é `429` sem gravar nada, até um state ser
consumido ou expirar (TTL 5 minutos). A contagem e a inserção são uma só
statement, por isso pedidos concorrentes não ultrapassam o teto. A tabela já é
purgada das linhas expiradas em cada emissão.

**Limitações conhecidas.** (a) O pedido assinado é reutilizável dentro da
janela de frescura; o efeito de cada reutilização é limitado pela sessão Access
e pela membership da mesma loja e pelo teto de states vivos. (b) A rota é um
`GET` que escreve (state + audit) porque a Shopify navega para ela com a query
assinada.

## Callback Shopify — fim do OAuth (MRA-04)

`GET /api/shopify/callback` (`src/worker.js`, `src/shopify-callback.js`,
`src/shopify-token.js`) é a segunda metade do fluxo (BETA-ARCHITECTURE §7.3):
prova o pedido (Access, `hmac`, `timestamp`, shop, cookie do state, membership
revalidada), gasta o state, troca o `code` por um token **no servidor**, guarda-o
cifrado (`store_credentials`, §3.13), associa a shop à loja do fluxo
(`integrations`, estado `ligado`) e responde `302` para `/lojas/<id>`, o wizard
da loja. O token nunca passa pelo browser. O contrato do fio — a ordem, os
estados, a forma do valor cifrado, o reconnect e a shop duplicada — está em
`CONTRATO-API.md` §«Callback Shopify»; a decisão aceite, em
`docs/decisoes/2026-10-07-mra-04-shopify-callback.md`.

**O `SHOPIFY_REDIRECT_URI` é `https://app.<dominio>/api/shopify/callback`** e tem
de ser exatamente o URL de redirecionamento registado na app Shopify: a rota não
lê o `redirect_uri` do pedido.

**Configuração.** A mesma da instalação (`SHOPIFY_CLIENT_ID`,
`SHOPIFY_REDIRECT_URI`, `SHOPIFY_CLIENT_SECRET`, `SHOPIFY_OAUTH_STATE_SECRET`) **mais** o
secret `CREDENTIALS_KEKS` (`wrangler secret put CREDENTIALS_KEKS`, valor só pelo
stdin do wrangler; JSON `{"<versao>": "<base64 de 32 bytes>"}`). Em falta ou
inválidos, a rota responde `500` genérico, sem efeitos: nem o state é gasto, nem
há chamada à Shopify. Esta tarefa NÃO altera o `wrangler.toml` nem nenhuma
configuração remota: é uma ação humana de deploy.

**Ordem de deploy:** 1. migrations até à `0008` aplicadas à APP D1 e confirmadas
(a tabela `integrations` e `store_credentials` vêm da `0001`; o state, da `0007`;
o índice único da shop, da `0008`)
→ 2. vars `SHOPIFY_*` e secrets `SHOPIFY_CLIENT_SECRET`,
`SHOPIFY_OAUTH_STATE_SECRET` e `CREDENTIALS_KEKS` configurados → 3. o URL
`https://app.<dominio>/api/shopify/callback` registado como redirect da app
Shopify → 4. deploy do código (Worker **e** SPA: o `302` aterra em `/lojas/<id>`,
que a SPA abre como wizard dessa loja). A migration nova da MRA-04 é a `0008`.

**Comportamentos a conhecer.** Uma troca que falha deixa o state gasto: o lojista
repete a instalação. Uma shop só pode estar ligada a uma loja (`409` à segunda).
Reconnect da mesma loja substitui a credencial (`credential_revision + 1`); o
`409` é garantido pelo índice único da `0008`, não só pela aplicação. Se a
sessão do Access expirar durante o consentimento, o callback pode chegar fora da
janela de 300 s e ser `403`. A entrega ao runtime e o refresh são da MRA-06 (ver
§«Entrega de credenciais ao runtime»). Ficam por fazer: desligar/religar pela UI e
a leitura de teste.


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

## Passo 3 do wizard — App URL e estado da Shopify (MRA-07)

Liga o lojista ao fluxo Shopify que já existe (instalação MRA-03, callback
MRA-04, webhooks MRA-05, credenciais MRA-06). O contrato do fio está em
`CONTRATO-API.md` §«Estado das integrações».

**Passo humano no Partner Dashboard** (nada disto é feito por código, e esta
tarefa não toca no `wrangler.toml` nem em configuração remota): na app Shopify,

1. «App URL» = `https://app.<dominio>/` (a raiz, sem caminho nem query);
2. URL de redirecionamento permitido = `https://app.<dominio>/api/shopify/callback`,
   exatamente o `SHOPIFY_REDIRECT_URI` (§«Callback Shopify»).

**O fluxo ponta a ponta.** O lojista parte da Shopify (a app instalada ou a
instalar), que abre o App URL no browser dele — atrás do Cloudflare Access — com a
query assinada (`shop`, `hmac`, `timestamp`, `host`, …). A shop **nunca** é
digitada. Depois:

1. a SPA, em `/` com `shop` e `hmac` não vazios, limpa o URL (`replaceState`),
   pede `GET /api/lojas` e: com **uma** loja, navega (`location.replace`, para o
   `hmac` não ficar no histórico) para
   `/api/lojas/<id>/shopify/instalar?<a query original>`; com **várias**, mostra
   «A que loja ligar esta Shopify?» e só navega depois da escolha explícita; **sem
   lojas**, diz que é preciso primeiro um convite (abrir o link do convite e depois
   reabrir a app a partir da Shopify). Sem `hmac` não acontece nada;
2. a rota de instalação valida tudo (identidade, membership, `hmac`, frescura,
   shop canónica) e responde `302` para o authorize da Shopify;
3. a Shopify devolve o lojista ao callback, que troca o `code`, guarda o token
   cifrado e responde `302` para `/lojas/<id>`;
4. o wizard dessa loja monta o painel «Shopify», que lê
   `GET /api/lojas/<id>/integracoes` e mostra o estado: `nao_ligado` (instalar a
   app a partir da Shopify), `ligado` («Ligado a <shop>», com a nota de que o token
   ainda não foi verificado), `reconnect_required` e `desligado` (reinstalar a app
   a partir da Shopify). O estado vem sempre do servidor: não há flag local, campo
   para a shop nem botão que construa um URL `myshopify`.

**O que a SPA faz com a query de instalação.** Reencaminha-a **tal e qual, byte a
byte** (sem reordenar nem reescrever) só nessa navegação; não a valida, não a
mostra, não a regista e não a envia em nenhum outro pedido. O `<id>` da loja vem
**só** da resposta de `GET /api/lojas`, nunca do URL de entrada. O
`index.html` leva `<meta name="referrer" content="no-referrer">` para a query não
seguir no `Referer` dos assets nem dos pedidos `/api`.

**Decisões normativas desta tarefa** (pendentes de registo pelo orquestrador; não
há ficheiro novo em `docs/decisoes`):

- a entrada pelo App URL é exclusivamente a rota `/` com `shop` **e** `hmac` na
  query, tratada na SPA; não há rota de servidor nova para o App URL;
- `GET /api/lojas/<id>/integracoes` devolve só `estado` e, em `ligado` e
  `reconnect_required`, a `shop` canónica e `ligada_em` quando válidas; em
  `desligado` nunca mostra a shop; um estado desconhecido ou a ausência de linha
  são `nao_ligado`;
- com várias lojas a escolha é explícita do utilizador, nunca uma heurística.

**Riscos que ficam.** (a) A query de instalação chega ao edge no primeiro pedido e
ao `redirect_url` do login do Access: é inevitável; a SPA só garante que não vai
para `Referer`, histórico, DOM, logs nem outros pedidos. (b) Um login do Access
demorado, ou a espera no seletor de várias lojas, pode ultrapassar a janela de 300 s
do `timestamp`: a rota de instalação responde `403` (JSON) e o lojista reabre a app
a partir da Shopify. (c) Recarregar a página durante a escolha perde a query (já foi
retirada do URL): o lojista reabre a app a partir da Shopify. (d) `ligado` não
prova que o token funciona; a leitura de teste é de outra tarefa.

## Webhooks Shopify (MRA-05)

`POST /v1/shopify/webhooks` (`src/shopify-webhooks.js`, ligado em
`src/agente-api.js`) é o lado do código do requisito R5 da submissão da app à
Shopify (BETA-ARCHITECTURE §7.6, macro M3): trata `customers/data_request`,
`customers/redact`, `shop/redact` e `app/uninstalled`. Autentica **só** pelo HMAC
do corpo cru (SHA-256, **base64**, header `X-Shopify-Hmac-Sha256`) com o
`SHOPIFY_CLIENT_SECRET`; o contrato do fio — ordem, estados, idempotência por
`X-Shopify-Webhook-Id`, efeitos por tópico — está em `CONTRATO-API.md`
§«Webhooks Shopify»; a decisão (aceite), em
`docs/decisoes/2026-10-08-mra-05-shopify-webhooks.md`.

**Lifecycle do `app/uninstalled` (MRA-05-2).** O payload não identifica a
instalação e o `X-Shopify-Triggered-At` não é assinado (não é usado). Por isso,
com a shop ligada, o `app/uninstalled` e o `shop/redact` fazem **uma chamada de
saída** `GET https://<shop>/admin/oauth/access_scopes.json` com o token guardado
(decifrado em memória; **exige `CREDENTIALS_KEKS`**; timeout de 3 s): `200` = o
token atual vale, o webhook é de uma instalação anterior e fica só o audit
`shopify.desinstalacao_ignorada` / `shopify.shop_redact_ignorado`; `401` = a
instalação atual acabou e o efeito aplica-se; qualquer outra resposta, erro de
rede ou timeout dá `503` «Webhook Shopify por confirmar.» sem escritas, e a Shopify
reenvia. Os redacts ignorados veem-se na query do processo humano abaixo: o
`shop/redact` ignorado não limpa o rasto noutras lojas nem os dados no runtime.

**Onde vive.** No hostname de agente, que já está fora do Access: **não é preciso
bypass do Access** nem alterar o `wrangler.toml` nem a configuração remota. A
alternativa (um caminho em `app.<dominio>` com bypass do Access) exigiria uma
ação remota e abriria uma exceção no hostname protegido; não foi a escolhida.

**Passos humanos para ativar** (esta tarefa não os executa):

1. Confirmar que o secret `SHOPIFY_CLIENT_SECRET` está configurado no Worker (é o
   mesmo do OAuth; sem ele a rota responde `500` antes de qualquer efeito).
2. Registar `https://agente.mailreplyassistant.com/v1/shopify/webhooks` na
   configuração da app Shopify (Partner Dashboard ou `shopify.app.toml`) para os
   três tópicos de conformidade — `customers/data_request`, `customers/redact`,
   `shop/redact` — e para `app/uninstalled`.
3. Smoke, sem segredo: `POST` sem HMAC deve dar `401` JSON
   (`{"ok":false,"erro":"Webhook Shopify não verificado."}`) e nada na base.
4. Confirmar que o secret `CREDENTIALS_KEKS` está configurado (a verificação do
   `app/uninstalled` e do `shop/redact` decifra o token guardado; sem ele, com a
   shop ligada, a rota responde `500` sem efeitos).
5. Smoke real da verificação, na ativação, numa loja de desenvolvimento: confirmar
   que `GET /admin/oauth/access_scopes.json` responde `200` com o token da
   instalação atual e `401` depois de a app ser desinstalada. Só está provado com
   fakes nos testes; é a premissa do lifecycle.
6. Política de privacidade: continua a ser uma ação humana (conteúdo do
   website), fora desta tarefa.

Cargas de teste da Shopify CLI (`shopify app webhook trigger`) cujo `shop_domain`
não coincida com o header `X-Shopify-Shop-Domain` são recusadas com `400`; as
entregas reais coincidem.

**Gap operacional de `customers/*` e `shop/redact`.** Estes webhooks **só
registam**: `customers/data_request` e `customers/redact` gravam um pedido
pendente no `audit_log` (ações `shopify.customers_data_request` /
`shopify.customers_redact`, alvo = a shop, `depois` só com ids numéricos) e o
`shop/redact` desliga a ligação e apaga a credencial. **Nada é exportado nem
apagado** nas mailboxes e KBs, que vivem nos hosts (runtime Python): não existe
ainda código que o faça, e não há marcação de «tratado». Hoje é um processo
operacional humano: listar os pedidos pendentes, identificar a loja e o host a
partir do `store_id`, e exportar ou apagar à mão os dados do cliente nesse
host, dentro dos prazos da Shopify (consultar a documentação vigente). Os
pedidos pendentes listam-se na APP D1:

```sql
SELECT id, em, store_id, acao, alvo, depois
FROM audit_log
WHERE acao IN ('shopify.customers_data_request', 'shopify.customers_redact',
               'shopify.shop_redact_ignorado')
ORDER BY em;
```

**Blocker obrigatório (condição do owner).** O tratamento completo de compliance
de `customers/*` (e a apagação no runtime) é **BLOCKER OBRIGATÓRIO** antes de
Beta Ready/publicação: o registo pendente no `audit_log` é só o estado desta fase.

Um pedido que chegou com a shop já **desconhecida** (nunca ligada, ou o rasto
já limpo por um `shop/redact`) responde `200` mas **não deixa registo**: o
endpoint não revela que lojas existem. Ficam por fazer, noutras tarefas: o
apagar/exportar no runtime e a marcação de «tratado».

## Entrega de credenciais ao runtime (MRA-06)

`GET /v1/credenciais` (`src/credenciais.js`, ligado em `src/agente-api.js`) entrega
ao runtime, em curta duração e só em memória do host, o access token Shopify da
loja do `AGENT_TOKEN`. O contrato do fio — forma, códigos, refresh, concorrência,
audit — está em `CONTRATO-API.md` §«Entrega de credenciais (MRA-06)»; o desenho,
em `docs/decisoes/2026-10-08-mra-06-entrega-credenciais.md` (proposta, por
aprovar). É só o lado do Worker e só o Shopify: a chave `microsoft` do contrato é
omitida. O consumo no runtime Python (`comercio/shopify.py`) é uma tarefa futura.

**O que o runtime pode esperar.**

| Resposta | Significado | O que o runtime faz |
|---|---|---|
| `200 { "shopify": { "access_token", "expires_at" } }` | token válido; `expires_at` é uma data ISO, ou `null` num token não expirável | usa-o nesta passagem, só em memória; nunca o grava em disco, logs nem estado |
| `200 {}` | sem credencial Shopify utilizável: integração inexistente, desligada, ou `reconnect_required` (o refresh token foi recusado) | salta a passagem do Shopify; não é um erro e não revela qual dos casos |
| `503` «Credenciais temporariamente indisponíveis.» | a Shopify ou o refresh falharam agora, sem efeitos | salta a passagem e tenta na seguinte |
| `500` | falha de configuração nossa (KEK, credencial ilegível) | salta a passagem; corrigir é do operador |
| `400` / `401` / `403` / `405` | pedido com query ou corpo (a loja nunca vem do pedido); token inválido; HOST_TOKEN; método ≠ GET | corrigir o cliente |

O refresh é feito pelo Worker: o runtime nunca recebe um refresh token nem o
`SHOPIFY_CLIENT_SECRET`. Um token expirável a menos de 5 minutos de expirar é
renovado antes de ser entregue, e nunca se devolve um token expirado. O refresh
token **rota**: dois pedidos simultâneos não fazem dois refreshes (um lease em
`integrations.metadata.refresh_em_curso`, de 30 s; quem perde espera até 8 s pela
credencial nova e entrega-a sem rede). A resposta é sempre `Cache-Control:
no-store` e `Pragma: no-cache`. Cada entrega bem sucedida grava
`shopify.credencial_entregue` no `audit_log` (loja, id do agent token, nomes das
credenciais — nunca valores); `{}` não grava audit. Com cadência de 2 minutos são
cerca de 720 linhas por dia e por loja (volume por decidir no gate).

Quando a Shopify recusa o refresh token (`401`, ou `400 invalid_grant`), a ligação
perdeu-se: a resposta é `200 {}`, a integração passa a `reconnect_required` e fica
um audit `shopify.credencial_indisponivel`; a credencial **não** se apaga nem a
integração se desliga. Reconectar é ação do lojista (o callback volta a pôr a
integração em `ligado`). As passagens seguintes dão `{}` sem rede e sem novo audit.

**Ordem de deploy: sem migration.** O desenho usa só tabelas e colunas que já
existem (`integrations.metadata`, `store_credentials`, `audit_log`); não há
migration nova, nem alteração ao `wrangler.toml`. Exige `CREDENTIALS_KEKS` e a
configuração Shopify já existente (`SHOPIFY_CLIENT_ID`, `SHOPIFY_CLIENT_SECRET`,
`SHOPIFY_REDIRECT_URI`, `SHOPIFY_OAUTH_STATE_SECRET`): sem eles a rota responde
`500` genérico. O código pode ser implantado a qualquer momento depois das
migrations até à `0008`; hoje o OAuth não pede tokens expiráveis, por isso o
refresh só se exerce quando a Shopify os emitir.

**Gaps conhecidos.** Não há rate limiting neste endpoint (fica para o M8). O
`app/uninstalled` e o `shop/redact` não renovam o token: com um token expirável já
expirado (por exemplo numa integração `reconnect_required`) a verificação da MRA-05
responde `503` e a Shopify reenvia. A semântica real do refresh da Shopify
(`invalid_grant`, rotação) só está provada com fakes; o smoke real é um passo humano
na ativação.

## Crédito de IA no plano de agente (BR-01)

`GET /v1/lease` e `POST /v1/utilizacao` (`src/utilizacao.js`, ligados em
`src/agente-api.js`, sobre as primitivas de `src/ledger.js`) são o lado do Worker
do enforcement de crédito do gate «acima da numeração» (BETA-ARCHITECTURE.md §3.19
e §12). O contrato do fio — formas, códigos, constantes, idempotência, lease
perdida, audit — está em `CONTRATO-API.md` §«Lease e reporte de utilização». É só
o Worker: a reserva local e o `custo_maximo` no runtime Python são a tarefa
seguinte, e o CREDIT por compra Shopify também não é daqui. A loja é sempre a do
`AGENT_TOKEN`.

**O que o runtime pode esperar.**

| Resposta | Significado | O que o runtime faz |
|---|---|---|
| `GET /v1/lease` `200 { lease_seq, montante_micros, moeda_comercial, expira_em }` | a lease em vigor (a mesma enquanto vive; não se prolonga) | gasta contra a cópia local; reporta antes de `expira_em` e pede a seguinte por GET |
| `GET /v1/lease` `204` | sem crédito utilizável (abaixo do mínimo, ou 2 leases por reportar) | não faz chamadas de IA nesta passagem |
| `POST /v1/utilizacao` `200 { estado: 'liquidada' }` / `'ja_liquidada'` | liquidada (SETTLE + RELEASE) ou já o estava com o mesmo reporte | repetir o mesmo reporte é seguro; pede a lease seguinte por GET |
| `POST /v1/utilizacao` `404` | lease desconhecida ou de outra loja | descarta o reporte (não é recuperável) |
| `POST /v1/utilizacao` `409` | excede a lease, diverge de uma liquidação registada, ou chegou depois de a lease ter sido fechada como perdida | não repetir; é um erro do runtime (ou uma lease perdida, já cobrada pelo total) |
| `400` / `401` / `403` / `405` | reporte inválido, query/corpo indevidos; token inválido; HOST_TOKEN; método errado | corrigir o cliente |

**Política do montante e da validade** (constantes nomeadas em `src/utilizacao.js`).
`montante = min(disponível, 2,00, max(0,10, ⌊disponível / 4⌋))`; abaixo de 0,10
disponíveis não há lease (`204`). Uma *fração* do disponível, com um teto absoluto
e um mínimo útil, para uma loja não reservar o crédito todo de uma vez: com 100,00
a lease é 2,00 (teto), com 1,00 é 0,25, com 0,30 é 0,10. A validade é de 30 min
(`LEASE_VALIDADE_MS`): curta para o crédito não usado voltar cedo, longa para
cobrir folgadamente uma sincronização de ~2 min. Os valores são escolhas do
Planner para a beta (proposta a rever com dados reais), não decisões de produto
aprovadas.

**Uma só lease viva, sem migration.** A emissão (`emitirLease`) ganhou duas
guardas opcionais no HAVING da mesma statement: `exclusiva` (a loja não tem nenhuma
RESERVE sem SETTLE e não expirada) e `maxAbertas` (menos de `LEASE_MAX_ABERTAS = 2`
RESERVE sem SETTLE). Como a decisão é a própria statement, dois GET concorrentes
não emitem duas leases: o que perde relê e devolve a lease vencedora. Os índices
únicos continuam a ser o backstop. `LEASE_MAX_ABERTAS` limita o que um runtime que
nunca reporta pode reservar (no máximo 2 × 2,00 até a graça acabar).

**A lease perdida — decisão normativa PROPOSTA, por aprovar** (a registar pelo
orquestrador; não está em `docs/decisoes`). Uma lease que expirou sem reporte é
fechada, passadas 24 h (`GRACA_REPORTE_MS`), por SETTLE do **total reservado**
(motivo `lease-expirada-sem-reporte`) + RELEASE a 0, num batch atómico com o audit.
Justificação: o consumo real é desconhecido mas nunca excede a lease, por isso
cobrar o total nunca perde consumo real; o custo é limitado ao teto (2,00) por
lease perdida. Dentro da graça um reporte tardio liquida normalmente; depois dela é
`409`, sem reabrir, e fica o audit `credito.reporte_tardio` (o consumo reportado não
se descarta em silêncio). Alternativas não escolhidas: SETTLE a 0 (o crédito volta
mas o consumo real de um runtime que gastou fica por cobrar) e prazo infinito (o
crédito fica reservado para sempre). Se o produto preferir outra regra, é uma
decisão de produto (HUMAN_DECISION_REQUIRED) e não um ajuste de código.

**Sem migration nem alteração ao `wrangler.toml`.** Só tabelas já existentes
(`usage_ledger`, `audit_log`). O código pode ser implantado a qualquer momento
depois das migrations até à `0008`.

**Compatibilidade.** `validarReporteUtilizacao` passou a ser estrita (chaves
fechadas, tipos exatos, moeda coerente com a tarifa beta): o contrato do runtime
Python (`sincronizar.py`) tem de enviar exatamente as seis chaves de
`utilizacao/1`. O audit de emissão e de liquidação é escrito depois da escrita no
ledger, com id determinístico e guarda `NOT EXISTS`, e é completado nos caminhos
idempotentes (GET que devolve a lease existente, POST `ja_liquidada`): uma falha
entre as duas escritas deixa o audit atrasado até ao pedido seguinte, nunca
duplicado.

**Gaps conhecidos.**

- Não há rate limiting nestes dois endpoints (M8).
- Não há reconciliação de uma lease perdida cobrada a mais por `ADJUSTMENT`
  (fora do âmbito; operador).
- A SQL central do ledger mudou (subqueries correlacionadas no HAVING de
  `emitirLease`). O `node:sqlite` dos testes não é a D1: o smoke no motor local da D1 (workerd,
  parágrafo «O `node:sqlite` não é a D1», acima) tem de se repetir antes do
  deploy, como aquele parágrafo já prevê quando as SQL centrais mudam. Não foi
  repetido nesta tarefa.
- Uma lease devolvida a poucos segundos de expirar não é substituída antes de
  expirar: o runtime deve reportar e voltar a pedir (com 30 min de validade e ~2
  min de sincronização a janela é curta).
- Um SETTLE sem RELEASE (só possível por um crash entre os dois ou um deploy
  antigo) completa-se sozinho: o `GET /v1/lease` corre `completarReleasesEmFalta`
  (o RELEASE é determinado, reservado menos liquidado) sem esperar por um reenvio
  do reporte; o reenvio do MESMO reporte também o completa, e um reporte
  DIVERGENTE do SETTLE gravado é 409. Dois reenvios concorrentes não dão erro.
- O audit `credito.lease_emitida` escreve-se depois da RESERVE: se essa escrita
  falhar e nenhum GET/POST voltar a tocar na lease enquanto vive, o audit pode
  ficar por escrever (o ledger está certo; só um `GET` seguinte enquanto a lease
  vive o completa, o `POST` não). Do mesmo modo, o RELEASE que o `GET` completa
  sem reenvio (SETTLE sem RELEASE) não grava `credito.lease_liquidada`. Achados
  P2 do reviewer, sem correção atómica nesta tarefa.
- O runtime Python (reserva local, `custo_maximo`, `sem-orcamento`, `reserva_id`)
  é a tarefa seguinte; o CREDIT por compra Shopify também.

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
#   → 0001_schema.sql … 0008_shopify_shop_unica.sql, por esta ordem e só estas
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

**Já integrado: o OAuth Shopify.** A instalação
(`GET /api/lojas/:id/shopify/instalar`), o callback (`GET /api/shopify/callback`,
com o token cifrado em `store_credentials`) e os webhooks
(`POST /v1/shopify/webhooks`); ver as secções «Instalação Shopify», «Callback
Shopify» e «Webhooks Shopify» acima.

**Continua pendente:** passos 2–6 do wizard, `provisionador.py` e
`sincronizar.py` (M2); OAuth Microsoft; o consumo das credenciais no runtime
Python (`comercio/shopify.py`) e a entrega da credencial Microsoft (a entrega e o
refresh do token Shopify estão no Worker desde a MRA-06) (M3); rate limiting de
`/v1/credenciais` (M8); enforcement de crédito no runtime (M3);
replay e publicação (M5). O job de provisionamento é criado, mas **nada é
escrito num host**: quem o executa é M2. Ver ROADMAP.md e
BETA-ARCHITECTURE.md §12.
