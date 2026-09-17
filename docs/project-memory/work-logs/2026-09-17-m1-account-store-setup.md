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

## Gates

`app: npm test` 135 OK (78 → 135) · `app/ui`: `tsc --noEmit` + build OK ·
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
