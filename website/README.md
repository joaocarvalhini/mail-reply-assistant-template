# Mail Reply Assistant — website comercial

## Protótipo de Direção V3 — reframe R1

O protótipo visual está em **`v3.html`** (`/dist/v3.html` no build), separado da homepage atual.

**R1 (Sistema + Hero, 23/09/2026):**

- Header e Hero com o sistema «Tinta de Processo»: papel/tinta, lima para dados encontrados, magenta
  para regras da loja e CTA.
- Fontes Mona Sans + Newsreader.
- «O Caso»: um email de cliente preparado com os dados da encomenda e as regras da loja, até à revisão
  da equipa.
- A demonstração «A mesma pergunta. Três operações diferentes» continua abaixo e ainda não foi migrada.

As decisões D1–D3 estão em `docs/website-v3/CREATIVE-DIRECTION.md` §0. A execução visual continua por
rever por uma pessoa. A descrição do V2 nas secções seguintes refere-se a `index.html`.

Código em `direction/` (`page.js`, `content.js`, `case.js`, `main.js`, `prototype.css`), com HTML
pré-renderizado pelo build existente. O V3 não usa Three.js. Reutiliza o formulário/controlador de
avaliação existente. Os exemplos são fictícios. Não muda Pages Functions, D1, onboarding nem APIs.

QA do protótipo: `node tests/direction-browser.cjs`, com as mesmas variáveis
`MRA_PLAYWRIGHT_PATH` / `MRA_BROWSER_PATH` / `MRA_CDP_URL` do harness existente.
`MRA_DIRECTION_URL` permite mudar o URL do protótipo; `MRA_QA_OUTPUT` escolhe a
pasta de evidência. Por defeito usa `/dist/v3.html` e `qa/v3-direction/`.

Âmbito, opções experimentais, validação e limites:
[DIRECTION-PROTOTYPE.md](../docs/website-v3/DIRECTION-PROTOTYPE.md).

## Protótipo C1 — Claridade

Entrada experimental separada: **`claridade.html`** (`/dist/claridade.html` no build). Código em
`claridade/`. Aprovada para protótipo (P1 em `docs/product/PRODUCT-VISION-WEBSITE.md`), não como
identidade final. O R1 (`v3.html`, `direction/`) mantém-se intacto.

QA: `node tests/claridade-browser.cjs` (variáveis `MRA_PLAYWRIGHT_PATH`, `MRA_BROWSER_PATH`,
`MRA_CLARIDADE_URL`, `MRA_QA_OUTPUT`; evidência por defeito em `qa/claridade-c1/`). Registo em
[DIRECTION-PROTOTYPE.md](../docs/website-v3/DIRECTION-PROTOTYPE.md).

## Homepage Claridade

Primeira homepage completa na linguagem Claridade: **`claridade-home.html`** (`/dist/claridade-home.html`).
Código novo só em `claridade/home/`; reutiliza o C1 congelado (`ef13b6e`) sem o alterar.
QA: `node tests/claridade-home-browser.cjs` (`MRA_CLARIDADE_HOME_URL`, `MRA_QA_OUTPUT`; evidência por
defeito em `qa/claridade-home/`).

Representa o produto no estado de Launch
([decisão](../docs/decisoes/2026-09-24-launch-feature-set-v1.md)). As claims de Launch existem em source e
em preview, mas não vão para o site público antes de estarem PUBLICATION READY
([Product Vision §N](../docs/product/PRODUCT-VISION-WEBSITE.md)). O `dist/` inclui esta página: não se
publica antes disso.

### Direção simplificada — variantes A e B

Exploração de 25/09/2026, para revisão humana: a mesma homepage em cinco momentos (hero, como funciona,
quando pára, como começa, perguntas), em duas variantes comparáveis. **`claridade-simples-a.html`** mantém a
linguagem atual; **`claridade-simples-b.html`** junta o material «Ar» (azul-acinzentado, vidro, lente). Código
só em `claridade/simples/` (`page.js` é o mesmo nas duas; `vidro.css` só na B). Não altera `claridade/home/`
nem o C1. As claims são as da homepage de Launch, sem nenhuma PUBLICATION READY.

QA: `node tests/claridade-simples-browser.cjs` (`MRA_SIMPLES_URL` escolhe a variante, A por defeito;
evidência em `qa/claridade-simples/a|b/`). Capturas e folhas de comparação A | B e atual | A | B:
`node tests/claridade-simples-sheets.cjs` (em `qa/claridade-simples/screens/` e `compare/`). Registo em
[DIRECTION-PROTOTYPE.md](../docs/website-v3/DIRECTION-PROTOTYPE.md).

## Website atual (V2)

Website independente em HTML, CSS e módulos JavaScript. O redesenho mantém a stack existente e acrescenta uma cena Three.js. A automação Python, as bases de dados e o deploy do produto não são utilizados pelo website.

## Executar e gerar

A partir da raiz do repositório:

```sh
python -m http.server 4173 --bind 127.0.0.1 --directory website
```

Abrir `http://127.0.0.1:4173`. Os módulos precisam de HTTP; não abrir com `file://`. Servir exclusivamente `website`, porque a raiz da automação pode conter configuração privada.

O build necessita de Node.js 22 ou posterior, sem instalação de pacotes:

```sh
cd website
npm test
npm run build
```

Em alternativa: `node --test "tests/*.test.js"` e `node scripts/build.mjs`. O build gera `dist/`, com HTML pré-renderizado e uma lista explícita de assets públicos. Não copia os scripts de QA, documentação interna ou ficheiros da automação. Substitui exclusivamente a pasta gerada `website/dist`; rejeita um destino que seja uma ligação. Para visualizar o build no servidor acima, abrir `http://127.0.0.1:4173/dist/`.

O build não publica o site e não configura alojamento.

## Direção artística

Um pedido atravessa o processo: envelope, mensagem, contexto, rascunho e revisão humana. A paleta usa obsidiana `#090e13`, superfícies `#121d25` / `#1e303c`, azul glacial `#8bddf2`, papel marfim e acento humano `#edb08a`. Manrope nos títulos; Arial no corpo.

O Hero tem uma headline curta e um envelope com dobras curvas, relevos e reflexos. O texto é HTML projetado sobre o papel 3D, partilhando a composição do workflow. No primeiro scroll, o papel começa a sair do envelope e desvanece dentro do hero; as dobras mantêm-se opacas. O workflow retoma a mesma mensagem conceptual.

A camada WebGL e a projeção HTML têm clipping nativo ao território do hero. Em cada frame, a saída usa os limites projetados dos objetos visíveis e a posição real da secção seguinte: o fade percorre 160 px de aproximação e termina com 24 px de margem, antes da subida adicional de saída. O scroll inverso usa a mesma geometria. Em desktops até 830 px de altura, a cena usa escala 0,82 e offset vertical de −28 px, conservando espaço para os controlos Email / Rascunho.

O workflow usa um índice horizontal e uma única mensagem central. Mensagens secundárias desviam-se; histórico, políticas e encomenda convergem; o processamento atua sobre o papel; o rascunho estabiliza. A revisão desloca a mensagem e introduz uma área quente de intervenção explícita. Mobile tem etapas manuais, fontes compactas e revisão abaixo do papel.

A atmosfera segue trajetórias de dados, as headlines usam máscaras e o CTA termina com um desenho do envelope. O ritmo alterna demonstração e secções mais calmas. Não foram criadas funcionalidades, dashboards ou métricas comerciais. Auditoria e iterações em `ART_DIRECTION.md`.

A screenshot fornecida e o [Dopamine Studio](https://www.dopaminestudio.io/) orientam contraste, foco, material e ritmo. A geometria, os SVG e a composição são próprios.

## Arquitetura e edição

| Onde | Responsabilidade |
| --- | --- |
| `content/product.js` | Hero, para quem é, problema, controlo humano, resultados iniciais, implementação, exemplos, integrações, segurança, FAQ, hipótese de retorno e caminho do PDF |
| `content/commercial.js` | Modelo comercial (implementação, mensalidade, utilização), texto das fases e clientes fundadores |
| `content/pricing.js` | Visibilidade dos preços e lista de kits |
| `content/lead.js` | Modo e textos do pedido de avaliação |
| `components/page.js` | Composição e ordem da página |
| `components/header.js`, `hero.js`, `workflow.js` | Navegação, envelope vetorial e representação da sequência |
| `components/message.js` | Superfície comum da mensagem conceptual no Hero e workflow |
| `components/scenery.js` | Camadas de atmosfera, percursos e documentos de contexto do Hero |
| `components/sections.js` | Secções secundárias e respetiva microcopy |
| `components/dialogs.js`, `lead-form.js` | Janelas acessíveis, formulário e ações locais |
| `components/pricing.js`, `shared.js` | Renderização de kits, ícones e escape de texto |
| `motion/workflow.js` | Progressão do scroll, etapas manuais, cenário sem encomenda e revisão |
| `motion/art-direction.js` | Partículas com trajetórias, máscaras tipográficas, pausas e resposta ao cursor |
| `scenes/hero.js` | Geometria curva, iluminação, projeção HTML, percurso e ciclo de vida WebGL |
| `services/leads.js` | Validação do pedido de avaliação e envio para `/api/lead` |
| `functions/` | Pages Functions do intake: submissões públicas e consulta administrativa |
| `migrations/`, `wrangler.toml` | Esquema D1 e configuração do projeto Pages (sem segredos) |
| `styles/tokens.css` | Paleta, tipos, escalas, espaçamento, raios, motion e camadas |
| `styles/base.css`, `workflow.css`, `responsive.css` | Composição, estados e adaptação de ecrã |
| `styles/art-direction.css` | Composição refinada, materiais, luz, transições e microinterações |
| `main.js` | Inicialização, carregamento condicionado do 3D e calculadora |
| `scripts/build.mjs` | Build estático com pré-renderização |
| `tests/` | Testes unitários e de browser |

O conteúdo da mensagem vem de `product.demo`. O SVG utiliza também `heroEmailLines` e `heroDraftLines`; o 3D e o workflow partilham `messageSurface()`. Rótulos e microcopy de apresentação continuam junto aos respetivos componentes. Os dados são fictícios.

Ficheiros existentes alterados: `index.html`, `styles.css`, `app.js`, `.gitignore` e este `README.md`. Foram criados `main.js`, `package.json`, `REVIEW.md` e os módulos em `components/`, `content/`, `motion/`, `scenes/`, `services/`, `styles/`, `scripts/` e `tests/`, além de `vendor/`. O PDF, a fonte e a respetiva licença foram mantidos. `app.js` é apenas uma entrada de compatibilidade para `main.js`.

## Modelo comercial e futuros kits

A configuração atual é `confirmed: false`, `model: null` e `pricing.enabled: false`. Não publica preços, subscrições ou uma escolha entre modelos internos.

A homepage apresenta publicamente a *forma* do modelo — implementação única, mensalidade recorrente e possível componente variável de utilização da IA — com os valores sempre remetidos para a proposta. Os resultados iniciais publicados (137 de 182 rascunhos enviados sem alteração; 94% das escalações com resposta preparada) são de uma única loja real, datados de agosto/setembro de 2026, e aparecem sempre com essa ressalva.

Depois de decidir os termos, selecionar em `commercial.model` um destes valores e definir `confirmed: true`:

- `implementation_plus_optional_maintenance`
- `implementation_plus_subscription`

Os textos aplicáveis estão em `commercial.models`. Rever esses textos à luz dos serviços efetivamente acordados. Para publicar preços, preencher `pricing.kits` e ativar `pricing.enabled`. A secção só aparece quando o modelo está confirmado e existem kits.

Cada kit aceita `id` único, `name`, `description`, `setup`, `recurring`, `features`, `limits`, `maintenance`, `api`, `featured` e `customPriceLabel`. `recurring` contém `amount` e `cadence`. Um preço `null` significa «Sob proposta»; zero só é mostrado se for explicitamente configurado. Para adicionar kits, acrescentar objetos à mesma lista; a interface adapta-se a um ou vários. Não há exemplos com valores comerciais preenchidos.

## Pedido de avaliação

O formulário valida os dados no browser e envia-os para `POST /api/lead`, que volta a validar no servidor e guarda no D1. O sucesso só é mostrado depois da confirmação real do servidor; um erro deixa os dados intactos para nova tentativa. Não usa cookies, armazenamento local, analytics ou email. Ver «Intake da beta pública» abaixo.

## Intake da beta pública

O intake corre em Cloudflare Pages Functions (`functions/`), na mesma origem do site, com persistência em D1. Os payloads pessoais nunca são escritos em logs.

| Rota | Método | Acesso |
| --- | --- | --- |
| `/api/lead` | POST | público (honeypot + mesma origem) |
| `/api/onboarding` | POST | público (honeypot + mesma origem) |
| `/api/admin/leads` · `/api/admin/leads/<id>` | GET | `Authorization: Bearer $ADMIN_TOKEN` |
| `/api/admin/onboardings` · `/api/admin/onboardings/<id>` | GET | idem |
| `/api/admin/onboardings/<id>/ficheiro` | GET | idem; devolve o JSON importável |

**Setup local.**


```sh
cd website
npm run build
printf 'ADMIN_TOKEN=um-token-local\n' > .dev.vars   # nunca versionado
npx wrangler d1 migrations apply mail-reply-assistant-intake --local
npx wrangler pages dev dist
```

O `wrangler` corre por `npx`, sem dependência nova no projeto. Sem D1 local, o site estático continua a funcionar com `python -m http.server` como antes — só os envios falham.

**Variáveis e secrets.**


- `ADMIN_TOKEN` — secret server-side das rotas `/api/admin/*`. Produção: `npx wrangler pages secret put ADMIN_TOKEN`. Local: `.dev.vars`. Nunca no frontend nem no Git.
- `wrangler.toml` — tem o `database_id` do D1 (não é segredo); substituir o placeholder depois de `npx wrangler d1 create mail-reply-assistant-intake`.

**Consultar submissões.**


```sh
curl -H "Authorization: Bearer $ADMIN_TOKEN" https://<site>/api/admin/leads
curl -H "Authorization: Bearer $ADMIN_TOKEN" https://<site>/api/admin/leads/<id>
curl -H "Authorization: Bearer $ADMIN_TOKEN" https://<site>/api/admin/onboardings
curl -H "Authorization: Bearer $ADMIN_TOKEN" https://<site>/api/admin/onboardings/<id>
```

**Do onboarding à loja (revisão humana).**


```sh
curl -H "Authorization: Bearer $ADMIN_TOKEN" \
  https://<site>/api/admin/onboardings/<id>/ficheiro -o onboarding.json
python criar_loja.py --importar onboarding.json            # dry-run, revê o plano
python criar_loja.py --importar onboarding.json --escrever # aplica à ficha
```

A criação da loja continua humana e separada (`--gerar`); a API só lê.

**Deploy (quando autorizado).**


```sh
npx wrangler d1 create mail-reply-assistant-intake   # anotar o database_id no wrangler.toml
npx wrangler d1 migrations apply mail-reply-assistant-intake --remote
npx wrangler pages secret put ADMIN_TOKEN
npx wrangler pages deploy dist
```


## Factos preservados

Fonte principal: `../documentos/mail-reply-assistant/conteudo.json` e o PDF «Funcionamento e custos», que mantém uma cópia em `assets/documents/mail-reply-assistant.pdf`. O PDF não foi alterado neste redesenho.

Microsoft 365 / Outlook e consulta de encomendas Shopify são as ligações implementadas. Outras plataformas exigem avaliação e podem implicar desenvolvimento e orçamento adicionais. O site mantém as limitações sobre envio, reembolsos, encomendas, erros e processamento por um fornecedor externo de IA.

O exemplo 20 × 22 × 3 = 22 horas/mês é identificado como ilustrativo, líquido do tempo de revisão. A calculadora apenas adapta essa hipótese. Não prevê resultados reais ou poupança monetária. Cache, operações adicionais e análises sem rascunho podem afetar os custos; não foram introduzidas tarifas.

A análise do feedback confirmou ferramentas de comparação e perguntas, incluindo envio por webhook compatível com Discord. Não confirmou um bot que receba respostas e atualize as regras. A base de conhecimento precisa de confirmação e atualização humana. Ver `REVIEW.md`.

## Responsive, acessibilidade e performance

Abaixo de 900 px, o envelope usa SVG interativo e não descarrega Three.js. O workflow passa a etapas manuais em ecrãs estreitos, alturas inferiores a 780 px ou com `prefers-reduced-motion`. Não impõe cinco ecrãs de scroll a um telemóvel. A versão desktop usa uma secção sticky, sem impedir a navegação por botões.

Existem landmarks, ligação para saltar conteúdo, focus visível, labels, estados anunciados, diálogo nativo com ciclo de foco e Escape, e revisão explicitamente confirmada. Alterar o texto invalida a confirmação; mudar para o cenário sem dados limpa a revisão anterior. Fazer scroll nunca aprova ou envia.

O 3D é carregado por import dinâmico, apenas quando relevante. DPR limitado a 1,5 e reduzido a 1 quando o tempo médio de frame aumenta. O renderizador tem movimento ambiente limitado a cerca de 60 desenhos/s, com 3.444 triângulos e 14 draw calls no Hero. A renderização para ao entregar o papel ao workflow, fora do percurso ou com a página oculta. Mapa de ambiente, geometrias, superfície HTML, listeners e renderizador são libertados ao desmontar. Sem WebGL ou se o módulo falhar, a alternativa SVG continua utilizável.

O carregamento considera todo o percurso até à entrega do papel, incluindo a zona em que o envelope original já saiu do ecrã. Ao atualizar a página ou regressar pelo histórico, acompanha a posição de scroll restaurada pelo browser. Mudanças de tamanho, movimento reduzido e saída da página invalidam inicializações pendentes quando necessário, evitando montar uma cena de um estado anterior.

No desktop, o arranque escolhe a apresentação antes da primeira pintura. O SVG provisório fica oculto enquanto o 3D se prepara. O primeiro desenho WebGL aquece os materiais de forma invisível; depois, o próprio objeto entra de baixo e da direita, com uma pequena rotação e desaceleração ao longo de cerca de 900 ms. O scroll continua disponível durante a entrada. Mobile, movimento reduzido e HTML sem JavaScript apresentam logo o SVG. Uma falha ou cinco segundos de carregamento com a página visível ativam a alternativa; um módulo que chegue depois não volta a substituir o objeto.

Os dois campos de dados usam Canvas 2D, sem biblioteca adicional: 48 elementos por campo em desktop e 18 em mobile, com atualização aproximada de 30 Hz. Pausam fora do ecrã e a revisão humana estabiliza o campo do workflow. Abaixo de 900 px, a atmosfera, os estados de email e os documentos continuam presentes, sem descarregar Three.js. O modo de movimento reduzido tem uma composição estática utilizável. O build conserva conteúdo legível sem JavaScript.

## Dependências e licenças

- **Mantida da primeira passagem:** Three.js **0.180.0**, módulos minificados alojados em `vendor/`, licença MIT em `vendor/LICENSE-Three.txt`. Sem CDN em runtime.
- **Novas dependências nesta passagem: nenhuma.** Atmosfera, trajetórias, máscaras e interações usam APIs do browser e CSS.
- **Mantida:** fonte Manrope variável local, com licença em `assets/fonts/`.
- **V3:**
  - Mona Sans 2.001: ficheiro original, só compressão WOFF2, para manter o nome reservado «Mona».
  - Newsreader 1.003: subset latino.
  - Ambas OFL-1.1, locais em `assets/fonts/`, com as licenças `OFL-MonaSans.txt` e `OFL-Newsreader.txt`.
  - Não há pedidos externos.
- Build e testes unitários usam apenas Node.js. Não foi introduzido React, Next.js, Tailwind, GSAP ou outro framework na stack estática.
- QA opcional usa Playwright, instalado pelo ambiente de teste. A execução desta entrega usou 1.62.1 e Chrome. O produto não depende de Playwright.

## Reproduzir a validação visual

Com o build gerado e o servidor a correr, disponibilizar Playwright e Chromium no ambiente de desenvolvimento e executar:

```sh
node tests/browser.cjs
node tests/hero-boundary.cjs
node tests/hero-entry.cjs
node tests/refresh.cjs
node tests/performance.cjs
```

`MRA_CDP_URL` permite usar um Chrome já aberto com depuração local. O teste fecha os contextos que criou e desliga a ligação, mantendo esse browser aberto. `MRA_QA_OUTPUT` escolhe a pasta de evidência.

`MRA_SITE_URL` permite mudar o endereço (por defeito `http://127.0.0.1:4173/dist/`). `MRA_PLAYWRIGHT_PATH` e `MRA_BROWSER_PATH` são alternativas opcionais para instalações já existentes; nenhum caminho de uma máquina está codificado no teste. Uma instalação local de `playwright` e respetivo Chromium dispensa ambas.

O teste cobre 320×780, 375×812, 390×844, 768×1024, 1024×900, 1366×768, 1440×1000, 1536×736 e 1920×1080; estados do workflow; edição e confirmação; cenário sem dados; calculadora; download; teclado; âncoras; abertura de `#onboarding`; movimento ambiente e pausas; entrega conceptual do papel; ausência de pedidos externos; movimento reduzido; perda real do contexto WebGL; falha do módulo; HTML sem JS e PDF. O lead usa mocks 202/500: os 500 esperados são identificados pelo pedido exato e os erros HTTP inesperados continuam a falhar. Pedidos a APIs sem mock são bloqueados. Guarda capturas e relatório em `qa/art-final/`, ignorado pelo Git. Aguarda as entradas finitas antes das capturas, sem desligar a animação ambiente. Os testes unitários não leem capturas ou ficheiros privados da instalação.

`hero-boundary.cjs` cobre os cinco desktops acima, com passos de 8 px em ambos os sentidos até ao fim do hero e os pontos exatos 451, 523 e 584 px. Compara o alpha real do framebuffer WebGL e a projeção HTML com o limite da secção seguinte, verifica fade gradual e reversível, espaço para os controlos, CTA, refresh, saltos de scroll e movimento reduzido. Guarda capturas intermédias e todas as amostras em `qa/hero-boundary/`. O movimento ambiente continua ativo durante as duas passagens.

`refresh.cjs` reproduz atualizações no topo e a meio da transição, com carregamento normal e JavaScript atrasado. Verifica posição e dimensão do papel, uma única cena 3D, chegada ao workflow, regresso ao topo, alterações de viewport e movimento reduzido. Inclui 1024, 1440 e 1920 px em desktop, 768, 390 e 375 px em modo manual, e guarda a evidência em `qa/refresh-fix/final/`. Aguarda a restauração nativa do scroll, que pode terminar depois do evento `load`.

`hero-entry.cjs` verifica os primeiros frames, o estado anterior ao carregamento dos módulos, a entrada e o refresh com cache. Guarda poses intermédias e capturas em `qa/hero-entry/final/`, incluindo 1536 × 736 px com DPR 1,25, correspondente à escala da captura fornecida. Verifica que o SVG não aparece antes do 3D, que a carta percorre posições intermédias e que falhas, carregamento bloqueado, mobile e movimento reduzido conservam uma apresentação utilizável.

`performance.cjs` mede frames, long tasks, recursos e contadores WebGL em 1440, 1920 e 390 px. Distingue callbacks do browser dos desenhos WebGL. Os números deste parágrafo e do seguinte pertencem à ronda de 08/09/2026, registada em [ART_DIRECTION.md](ART_DIRECTION.md); não foram medidos novamente nesta reconciliação documental. Nessa ronda, o carregamento local sem compressão foi cerca de 1,02 MB em desktop e 285 KB em mobile; JavaScript correspondeu a 789 KB / 54 KB. O PDF só é descarregado quando aberto.

As amostras de 1440 px e mobile tiveram p95 de 7 ms entre callbacks. Uma amostra de 1920 px registou p95 de 28 ms e duas pausas superiores a 50 ms; a repetição isolada de cinco segundos regressou a 7 ms e cerca de 60 desenhos WebGL/s. A inicialização mais longa foi 1,14 s. Isto é evidência local variável, não uma garantia de FPS ou de desempenho em redes móveis. Para a apresentação atual durante a inicialização, ver a descrição do arranque desktop acima.

Limites da validação: Chromium/Chrome local, sem ensaio em dispositivos físicos, Safari ou Firefox. Não equivale a certificação de acessibilidade nem a medição de desempenho em redes móveis. Os testes de browser correm contra o build estático, sem as Functions do intake.

## Registo histórico da auditoria e refinamento de 08/09/2026

A lista e as pastas abaixo pertencem àquela ronda, anterior ao intake por API e D1. Não são um inventário do checkout atual nem evidência de validação repetida. As pastas de QA são locais e podem não estar disponíveis.

Criado: `components/message.js`.

Alterados: `components/workflow.js`, `components/sections.js`, `content/product.js` (headline), `scenes/hero.js`, `motion/workflow.js`, `motion/art-direction.js`, `styles.css`, `styles/tokens.css`, `styles/workflow.css`, `styles/art-direction.css`, `tests/browser.cjs`, `tests/performance.cjs` e documentação. `dist/` foi regenerado.

Evidência em `qa/browser-round-3/`, ignorada pelo Git e excluída do build: estado inicial, três passagens de inspeção, percurso completo nas seis larguras principais e testes em sete larguras.

O PDF, o backend, as integrações e a configuração comercial foram preservados. Nenhuma dependência nova.
