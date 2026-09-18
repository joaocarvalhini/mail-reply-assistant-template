# M1 — Account + Store Setup — 17/09/2026

Nível 3. Registo factual da implementação do vertical slice de M1. Não é fonte
de verdade nem backlog: o estado atual está em `app/src/`, `app/ui/`,
`app/tests/` e `app/CONTRATO-API.md`. Arquitetura: BETA-ARCHITECTURE.md §12
(macro), §7.1 (claim), §11.1 (wizard), §3.10 (desired), §7.2 (provisionamento).

## Cadeia implementada

`convite → Access → claim → store + membership owner → wizard passo 1 →
desired revisão 1 → provisioning job criado`, toda observável na APP D1. Nada
escreve num host: o `provisionador.py` que consome o job é M2.

## Três decisões de implementação que os documentos não fixavam

**1. A INTAKE D1 passa a ter binding de leitura na app.** §3.8 e §7.1 dizem que
o convite carrega o `onboarding_id` e que o passo 1 chega pré-preenchido com as
respostas do onboarding, mantendo as duas bases separadas. Para resolver o id
em respostas alguém tem de ler a INTAKE, e o convite carrega o id e não as
respostas — logo é o control plane, no momento do wizard. Entra como segundo
`[[d1_databases]]` em `app/wrangler.toml`, só de leitura por convenção; quem
escreve `onboardings` continua a ser o website. A alternativa — copiar as
respostas para dentro do claim na emissão do convite — exigia coluna nova e
contrariava «o convite carrega o `onboarding_id`».

**2. O mapa onb.\* → ficha sai por projeção, não reescrito em JS.** O mapa vive
em `admissao/onboarding.py` (MAPA, DA_EQUIPA) e o control plane é JS. Seguiu-se
o precedente de `campos.json`: `app/content/onboarding-mapa.json`, escrito por
`admissao/projecao_app.py`, com teste de paridade em `test_projecao_app.py` que
falha se um `onb.*` novo do contrato do website não tiver entrada. **Só as
entradas `direto` pré-preenchem.** As `transformado` dependem de funções Python
que não se projetam e as `sem_destino` não têm destino — das duas sai a lista
`por_responder`, com a razão, que o lojista responde no wizard. É a regra do
módulo de origem: nada é mapeado por palpite. Consequência concreta:
`dev.prazo_dias` (transformado) e `esc.frequencia_urgente` (deliberadamente
fora do mapa) são sempre respondidos no passo 1, mesmo com onboarding completo.

**3. O Worker fica em `src/worker.js`; React + TS + Vite é o dashboard.** §3.5
congela React + TypeScript + Vite para o **dashboard**, e o frontend usa-o, em
`app/ui/` com package.json e lockfile próprios, a compilar para `app/dist/`. O
Worker fica em JS como o resto de `app/src/`, para o pacote do backend continuar
sem dependências e com os testes a correr direto em `node --test`, sem build.
Diverge do comentário `main = "src/worker.ts"` que `wrangler.toml` trazia de M0
— um apontamento de plano, não uma decisão registada. Decisão do responsável do
projeto nesta sessão, depois de a alternativa (tudo em vanilla) ter sido posta:
não se substitui uma decisão arquitetural aprovada para manter zero dependências.

## Conclusão do passo 1, derivada

Sem flag nenhuma. O `completo` é `em_falta_bloqueante()` vazio **e**
`criticos_por_confirmar()` vazio, aplicados à desired config contra
`content/campos.json`. Um crítico ainda `desconhecido` não bloqueia o passo 1 —
é o que a função Python faz, e não se apertou a regra aqui; responder o resto é
trabalho do passo 4. O pré-preenchimento entra `indicado`, como
`admissao/onboarding.aplicar()` faz, e por isso não fecha o passo sozinho:
confirmar continua a ser ato de uma pessoa.

`stores.wizard_ultimo_passo_visto` continua por escrever: com um passo só, não
há progresso visual que guardar, e a coluna nunca teve autoridade.

## Concorrência — nas statements, não em JavaScript

Sem schema novo. Quatro guardas, todas dentro de batches tudo-ou-nada:

| Invariante | Mecanismo |
|---|---|
| Loja, membership e ligação do claim, ou nada | 3 statements com a mesma guarda `WHERE EXISTS (claim com store_id NULL)` |
| Uma loja por convite | o claim é one-time; quem chega tarde grava zero linhas e relê |
| Revisão sem lost update | `INSERT ... SELECT MAX+1 ... HAVING MAX = base` |
| Um provisioning job por loja | 2 statements com `WHERE NOT EXISTS (job da loja)` |

Colisão de slug (dois onboardings do mesmo website) resolve-se por sufixo, com
o UNIQUE da coluna como backstop e retoma no candidato seguinte.

## Smoke D1/workerd

As SQL novas não existiam no smoke de `2026-09-17-ledger-gates-pre-m1.md`.
Corridas no motor oficial (wrangler 4.110.0 · miniflare 4.20260708.1 · workerd
1.20260708.1), com os módulos reais contra dois bindings D1: **10/10**.
Confirmado que `INSERT ... SELECT ... WHERE EXISTS`, `... WHERE NOT EXISTS` e
`UPDATE ... SET x = (SELECT ...)` funcionam, e que a guarda que reprova insere
zero linhas **sem erro** — é disso que dependem as quatro guardas acima.

O encaminhamento de `wrangler.toml` foi provado em `wrangler dev --local`:
`/` e `/claim/<token>` servem a SPA, `/api/lojas` sem JWT dá 401 do Worker e
`/api/desconhecido` dá 404 — o `run_worker_first` para `/api/*` impede o
fallback de SPA de engolir a API.

## R1 — o agent token deixou de ser persistido em claro (18/09/2026)

Uma revisão focada, posterior ao fecho de M1 como CODE COMPLETE, encontrou um
furo: `provisioning_jobs.payload` guardava o `agent_token` em claro. Isso
contradizia a invariante escrita no cabeçalho de `migrations/0001_schema.sql`
(«Nada neste esquema guarda um segredo em claro»), e vinha de ter seguido §7.2
à letra («entregue uma vez no payload do job») sem reconciliar as duas frases.

Decisão do responsável do projeto: manter a responsabilidade de §7.2 — o token
continua gerado em M1, pelo control plane — e cifrá-lo com o mecanismo que já
existia em M0 (`src/cifra.js`, §3.13), sem criar criptografia nova e sem mover
a geração para M2.

O payload passou a `provisionar/2`: `agent_token` deu lugar a
`agent_token_envelope` (ciphertext, iv, wrapped_dek, wrapped_dek_iv,
kek_version). AAD = `agent-token:<store_id>` — a convenção de §3.13 é ligar o
AAD à loja, e o prefixo de propósito acrescenta que o envelope de uma
credencial da mesma loja também não pode ser trocado por este. A `kek_version`
viaja no envelope, por isso rodar a KEK não invalida jobs por reclamar.

A cifra acontece **antes** do `db.batch()`: KEK em falta ou falha de cifra
lançam sem nada persistido, e o batch continua a ser o par `[1,1]` / `[0,0]`
que a revisão tinha provado. `decifrarAgentToken(keystore, storeId, payload)`
fica no mesmo módulo, para o formato ter um dono só — é a costura que M2 usa no
momento autorizado da entrega, e não abre endpoint nenhum.

**Consequência operacional:** `CREDENTIALS_KEKS` passa a ser secret exigido em
M1, e não em M3. Sem ele, a conclusão do passo «Loja» falha com 500 e não grava
nada. Corrigido em `wrangler.toml` e em `CONTRATO-API.md`.

Testes: 7 novos em `tests/provisioning.test.js`, incluindo uma varredura de
todas as colunas de todas as tabelas à procura do token em claro **depois** de
gravado (não do objeto antes do INSERT), a rejeição de KEK errada, de loja
errada e de ciphertext adulterado, e a prova de que nenhuma credencial órfã
nasce quando a cifra falha.

Nota de motor: os testes correm em Node. Como a cifra passou a estar no caminho
quente do Worker, o mesmo par de chamadas de Web Crypto (`importKey('raw')` +
AES-GCM com `additionalData`) foi corrido **dentro do workerd**: round-trip
correto, e AAD de outra loja e KEK errada falham como devem. O SQL não mudou —
as mesmas duas statements com `WHERE NOT EXISTS` — por isso o smoke de SQL não
foi repetido.

## R2 — o token do convite saiu do URL (18/09/2026)

Uma segunda revisão, ao preparar E3, encontrou uma contradição entre o
comentário de `src/worker.js` («no corpo, nunca no caminho») e o router da SPA,
que lia o token de `location.pathname`. O link `/claim/<token>` fazia o token
viajar em pedido HTTP **antes** de existir JavaScript nosso, e duas vezes: a
primeira leva-o ao redirect do Access como `redirect_url`, e ambas o deixam nos
logs de pedidos, no audit do Access, no histórico do browser e no `Referer` dos
subrecursos same-origin.

O formato do convite passou a `/claim#<token>` (decisão do responsável do
projeto, 18/09/2026). O fragmento não é enviado em pedido HTTP nenhum. A
extração vive em `ui/src/convite.ts`, é pura e está coberta por
`ui/tests/convite.test.ts`: fragmento vazio, ausente, malformado e query string
não dão token, e `/claim/<token>` deixou de ser rota — sem compatibilidade com
o formato antigo, porque não há convites emitidos em produção.

A garantia documentada é literal e não mais do que isto: **o token nunca
aparece no request target, pathname, query string ou Referer enviados ao
servidor**. Durante os redirects do login do Access o browser pode herdar o
fragmento para o URL de `<team>.cloudflareaccess.com`, onde fica em
`location.hash` e no histórico sem ser enviado — risco residual aceite da beta,
a observar no smoke de E3.

Na mesma ronda, e pela mesma fronteira: `workers_dev = false` e
`preview_urls = false` em `wrangler.toml`. Um `*.workers.dev` seria a mesma app
sem o Access à frente, e os assets estáticos não passam pelo Worker. Fica
explícito que a proteção é uma aplicação Access self-hosted em `app.<dominio>`
e **não** uma política ao nível do Worker — essa protegeria todos os hostnames
deste Worker e impediria o `agente.<dominio>` sem Access de §3.7.

A linha do smoke acima («`/` e `/claim/<token>` servem a SPA») fica como está:
é o registo do que foi corrido a 17/09, não o formato em vigor.

Testes: `app` 142 OK (inalterados — nenhum tocava no caminho da SPA), `app/ui`
5 novos em `node --test` sobre TypeScript, sem dependência nova.

## Gates

`app: npm test` 142 OK (78 → 135 → 142 com R1) · `app/ui`: `tsc --noEmit` + build OK ·
`test_assistente` 783 OK · `test_projecao_app` + `test_onboarding` +
`test_ativacao` 169 OK · `test_descoberta` 99 OK · `projecao_app --verificar`
0 · `eval.py --triagem` 7/7 e 5/5, 0 clientes perdidos · smoke D1/workerd 10/10
· `git diff --check` limpo.

## Pendência

- **E3 bloqueia o fecho de M1.** O elo do Access está provado contra um Access
  falso local (par RSA de teste), não contra o Cloudflare Zero Trust. Enquanto
  `app.<dominio>` e `agente.<dominio>` não estiverem configurados, e os
  `ACCESS_TEAM_DOMAIN`/`ACCESS_AUD` de `wrangler.toml` forem placeholders, M1
  fica `CODE COMPLETE`, não `CLOSED`.
- O `database_id` da APP D1 continua placeholder — criar com
  `wrangler d1 create` antes de qualquer deploy.
- O smoke D1/workerd continua manual e fora do CI, pela razão já registada no
  work log anterior.
