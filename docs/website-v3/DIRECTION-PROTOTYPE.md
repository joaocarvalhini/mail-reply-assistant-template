# Website V3 — Protótipo de Direção

**Estado:** implementação experimental da Fase 2, para revisão humana; não aprova
um Brand System nem a homepage final.

**Âmbito autorizado:** pedido do utilizador nesta sessão, de 16/09/2026:
«Implementa a Fase 2 — Protótipo de Direção do Website V3». O pedido delimita
Header, Hero, primeira transição, início da Signature Experience, desktop,
mobile e reduced-motion. A intenção normativa mantém-se no
[Master Brief](MASTER-BRAND-PRODUCT-BRIEF.md) e na
[Creative Direction](CREATIVE-DIRECTION.md).

## Bloco 2 — Hero e envelope signature — 23/09/2026

**Âmbito e proveniência:** pedido do utilizador, decisor humano nesta sessão,
de 23/09/2026: «IMPLEMENTAÇÃO — WEBSITE V3 / BLOCO 2», «A direção está aprovada»
e «Este bloco termina no Hero/Header/envelope». Baseline técnica obrigatória:
`0a9da245dd4a4039489a9953f0d17de6fd15e1df`, branch
`feat/website-v3-direction-prototype`, sem upstream e com working tree inicial
limpa. A aprovação anterior refere-se à direção e ao Bloco 1; esta execução
do Bloco 2 requer revisão visual humana. Os registos de setembro abaixo
descrevem as rondas anteriores, não a composição atual do Hero.

**Implementação atual:** headline preservada. A subheadline foi substituída
literalmente pela indicada no pedido:

> O Mail Reply Assistant lê a caixa de apoio, reúne o contexto de cada pedido e aplica as regras da sua loja. Prepara o trabalho como rascunho — e é a sua equipa que revê, decide e envia.

A explicação está centrada sob a headline. O caso ocupa a faixa seguinte, com
mais largura para o envelope; o CTA «Avaliar a minha loja» acompanha o trabalho
entregue à equipa. Abaixo de 900 px, o CTA aparece imediatamente após a
explicação. Só um destes dois posicionamentos do CTA do Hero fica visível e
focável em cada breakpoint. O CTA do Header continua disponível.

O 3D lê os tokens CSS `--envelope-body: #9a9d90` e
`--envelope-fold: #c3c6b8`, também usados pelo fallback. São tokens de execução,
não um Brand System aprovado. O slip usa papel com acento terracota e menor
peso visual. A carta concentra-se em contexto/resposta preparada; a regra
permanece no slip, evitando linhas parcialmente tapadas pelas abas. O carimbo
«POR REVER» tem espaço próprio. O fallback adapta largura e tipografia sem
encolher continuamente o objeto. A entrada 3D dura 420 ms; a extração por scroll
mantém-se curta, sem loop em repouso.

O Header é sticky, com fundo opaco de papel e uma linha de separação após
8 px de scroll. A altura medida alimenta o afastamento das âncoras e do foco.
Não acrescenta navegação, blur ou vidro. A demonstração das três operações,
o controlador do formulário, contratos e endpoint mantêm-se inalterados.

**QA executado neste bloco:** `npm.cmd test` passou (157/157),
`npm.cmd run build` passou (51 ficheiros, duas entradas pré-renderizadas),
e `node website/tests/direction-browser.cjs` passou no build local em
`http://127.0.0.1:4173/dist/v3.html`. Browser plugin indisponível; usado Playwright
com Chrome headless já instalado, sem novas dependências.

- Desktop: 1920×1080, 1600×900, 1440×900, 1280×900, 1100×900, 1024×900,
  900×900; alturas baixas: 1920×720, 1440×650, 1024×720 e 900×720.
- Tablet/mobile: 899×900, 800×900, 768×1024, 620×900, 390×844, 375×812,
  360×800, 320×780 e 390×650.
- As 20 dimensões passaram também em reduced-motion: estado estático completo,
  sem animações ativas e sem download de Three.js. Abaixo de 900 px, o modo
  normal também não descarrega Three.js.
- Verificados overflow, carta/carimbo/regra desobstruídos no fallback, targets
  de Header/Hero ≥44 px, sticky, âncoras, hover, foco visível, abertura por
  teclado dos dois posicionamentos de CTA, Escape e restituição de foco.
  Mantidos os testes A/B/C, resize, entrada e scroll intermédio/inverso,
  falha do módulo, perda real do contexto WebGL, toque e HTML sem JavaScript.
- Formulário existente: submissão mock 202, sem lead real. Zero erros
  inesperados e zero pedidos externos registados no harness.
- WebGL: **266 triângulos, 10 draw calls**; DPR 1 no contexto principal e
  **1,5 num contexto de dispositivo DPR 2**. Contadores estáveis em repouso.
  O harness passou a impor os limites de 300 triângulos / 12 draw calls.

Evidência local fora do repositório: `%TEMP%/mra-block2/final-5/report.json`
(`passed: true`), `hero-1440x900.png`, `hero-390x844.png`,
`fallback-390x844.png`, `focus-*`, `reduced-*`, `hero-dpr-1.5.png` e
`motion-frames.json`. A pasta `baseline/` conserva a ronda anterior à edição;
as pastas intermédias conservam iterações e falhas de QA. O teste aguarda que
o scroll nativo de foco termine antes de ativar outra âncora suave, e mede
repouso antes das screenshots que podem provocar resize do renderer.

**Autocrítica do implementador, não aprovação:** envelope dominante, CTA ligado
ao trabalho entregue, composição intencional e identidade preservada. Não
foram introduzidos padrões genéricos AI/SaaS. Mobile mantém a subheadline,
a carta simplificada, a regra e o carimbo legíveis. Avaliação visual direta
incluiu obrigatoriamente 1440×900 e 390×844, além dos limites responsivos.

**Limites e estado:** Chrome com viewports emulados; não testado em dispositivos
físicos, Safari/Firefox ou rede móvel. A hierarquia visual continua sujeita a
revisão humana. Sem alterações ao V2, backend, D1 ou Functions; sem merge,
push, deploy ou avanço ao Bloco 3.
**READY FOR VISUAL REVIEW — BLOCK 2.**

## Abrir e reproduzir

Na raiz do repositório, servir apenas a pasta pública:

```sh
python -m http.server 4173 --bind 127.0.0.1 --directory website
```

Comandos dentro de `website/`:

```sh
npm test
npm run build
node tests/direction-browser.cjs
```

No PowerShell com scripts desativados, usar `npm.cmd`. Abrir
`http://127.0.0.1:4173/dist/v3.html`. A versão fonte está em `/v3.html`;
o build acrescenta pré-renderização. `index.html` continua a homepage existente.
O protótipo tem `noindex, nofollow` e termina depois de estabelecer a demonstração.

O teste usa Playwright instalado no ambiente de desenvolvimento, sem dependência
nova do produto. Aceita `MRA_PLAYWRIGHT_PATH`, `MRA_BROWSER_PATH`, `MRA_CDP_URL`,
`MRA_DIRECTION_URL` e `MRA_QA_OUTPUT`. O browser usa mocks para submissões: não
envia leads reais. O servidor estático não executa Functions/D1.

## Opções de execução em teste

Estas escolhas são propostas materializadas, não decisões finais de marca:

- **Composição:** headline transversal, seguida de pedido → caso em preparação
  → trabalho entregue. Na ronda de profundidade, o envelope sobe entre a descrição
  e o CTA e atravessa o limite da superfície mineral. A operação governa a
  composição, sem objeto lateral independente da explicação do produto.
- **Material:** papel claro, superfícies minerais, grafite e terracota como único
  acento funcional. Manrope local para estrutura e títulos; Georgia para
  correspondência. Paleta, fontes e proporções continuam experimentais.
- **Header:** nome tipográfico e um delimitador provisório, uma ligação à
  demonstração e «Avaliar a minha loja». Não constitui proposta de logo final.
- **Envelope:** geometria procedural nova sobre Three.js local; carta revela
  preparação, com entrada finita e extração curta ligada ao scroll. Uma segunda
  folha e uma regra aplicada dão presença ao caso. Não atravessa secções nem copy.
  A informação essencial também existe em HTML.
- **Transição:** percurso curto de email a preparação numa folha contínua;
  a entrega à equipa destaca-se da sequência. Sem secção sticky longa.
- **Personalização:** a entrada fica constante; Loja A tem 30 dias e portes pela
  loja; Loja B tem 14 dias e portes pelo cliente; Loja C exige decisão humana
  para o artigo personalizado. Mudam regras, contexto, excerto e próximo passo.
  A condição incluída fica junto ao cabeçalho em A; B destaca o custo a comunicar
  numa folha inferior; C abre uma folha de análise humana e reorganiza o espaço
  disponível para a resposta de retenção. Todas as regras são fictícias.
- **Controlo:** A/B entregam um rascunho para revisão; C entrega contexto e uma
  resposta de retenção, deixando a devolução por decidir. Não há envio autónomo.
- **Mobile:** ordem vertical pedido → envelope → preparação, regras compactas
  sobre o documento de resposta e seleção por toque. A composição vertical
  estende-se até 620 px; as diferenças materiais entre A/B/C mantêm-se.
  Não descarrega Three.js
  abaixo de 900 px. Não depende de hover, arrasto ou scroll horizontal.
- **Reduced-motion:** envelope HTML/CSS estático, sem Three.js, e mudança imediata
  de operação com todo o conteúdo disponível. Falha do 3D mantém o mesmo fallback.
- **Conversão:** reutiliza `renderLeadDialog()` e `mountLeadForm()`; mesmo contrato
  de qualificação e endpoint. A única alteração ao build é incluir e pré-renderizar
  o protótipo. Nenhuma alteração às Functions, D1, onboarding ou contratos API.

## Verificação executada — 16/09/2026

Na retoma após o limite de utilização, o relatório mais recente em
`qa/v3-direction/report.json` continha apenas quatro viewports e não tinha
`passed: true`. A repetição reproduziu uma falha de espaçamento a 768 px:
o envelope HTML/CSS ficava a cerca de 1,7 px da legenda. A única correção visual
da retoma subiu esse envelope 12 px no intervalo de 481–800 px, preservando a
composição. As verificações abaixo foram repetidas sobre o build corrigido;
a evidência final está em `qa/v3-direction-final/` e `qa/v3-regression-final/`.

- `npm.cmd test`: **157/157 testes passaram**.
- `npm.cmd run build`: passou, com as duas entradas pré-renderizadas e lista
  explícita de assets. QA, documentação e perfis de browser ficam fora do build.
- `node tests/direction-browser.cjs`: browser real Chrome/Chromium headless,
  com screenshots e asserções em **1920×1080, 1440×900, 1440×650, 1024×900,
  768×1024, 390×844, 375×812 e 320×780**.
- Verificados: CTA visível no primeiro viewport; scroll; ausência de overflow;
  três lojas e entrada constante; teclado e foco; formulário existente; entrada,
  poses intermédias, scroll inverso e paragem do envelope; resize desktop/mobile;
  reduced-motion inicial e ativado durante a sessão; falha do módulo; perda real
  do contexto WebGL; HTML do build sem JavaScript.
- Inspeção complementar de hover, foco e navegação nas oito dimensões;
  os limites de 481 e 800 px confirmaram também o afastamento da legenda
  após a correção em tablet. Script e resultado locais em
  `qa/v3-direction-final/interaction-review.cjs` e `interaction-review.json`.
- `node tests/browser.cjs`: harness existente passou nos seus nove viewports,
  incluindo workflow, revisão, cenário sem dados, calculadora, âncoras,
  avaliação com mocks 202/500, abertura de onboarding, PDF e fallbacks.
- Ambas as rondas de browser terminaram sem erros inesperados nem pedidos
  externos. A inspeção visual levou a corrigir espaços nas quebras mobile,
  ícones do formulário, iluminação/sombra e distância da legenda ao envelope.
- Contadores WebGL do protótipo: **222 triângulos, 9 draw calls por desenho** nas
  amostras desktop, DPR medido 1 e limitado a 1,5. Entrada limitada a 60 desenhos/s;
  não há renderização contínua em repouso. O teste verifica a paragem. Estes
  contadores não incluem uma medição de GPU num dispositivo físico.
- Recursos medidos no browser local, sem compressão: cerca de **994 kB em
  desktop** (789 kB de JavaScript) e **266 kB abaixo de 900 px** (62 kB de
  JavaScript). Não é uma medição de velocidade em rede móvel.

## Evidência visual local

Screenshots e relatórios são artefactos locais, ignorados pelo Git:

- `website/qa/v3-direction-final/report.json`: ronda final completa, com
  `passed: true`, oito viewports e contadores. Os nomes abaixo referem-se a
  esta pasta; `website/qa/v3-direction/` conserva a evidência anterior.
- `hero-1440x900.png`, `hero-1440x650.png`, `hero-390x844.png`: primeiro viewport.
- `full-1440x900.png`, `full-390x844.png`: composição completa do recorte.
- `transition-*.png`, `signature-*.png`, `store-a-*.png`, `store-b-*.png`,
  `store-c-*.png`: narrativa e diferenças operacionais.
- `entry-*.png`, `scroll-*.png`, `store-change-middle.png`, `motion-frames.json`:
  entrada e estados intermédios reais.
- `reduced-*.png`, `module-fallback.png`, `context-loss.png`, `no-javascript.png`:
  alternativas ao movimento e ao WebGL.
- `keyboard-*.png`, `evaluation-*.png`, `touch-decision.png`: foco, formulário
  existente e seleção por toque.
- `hover-*.png`, `focus-*.png`, `boundary-481.png`, `boundary-800.png`:
  inspeção complementar e limites do ajuste em tablet.
- `website/qa/v3-regression-final/report.json`: regressão da homepage atual,
  com `passed: true` nos nove viewports do harness existente.

## Autocrítica e decisões que ficam abertas

**Avaliação do agente, não aprovação humana:** a mesma ideia-mãe explica Hero,
transição e demonstração. O envelope transporta um caso; a seleção muda o trabalho
preparado, incluindo a passagem para decisão humana. O tratamento editorial é
coerente entre secções, e mobile reorganiza o conteúdo. A hipótese de distinção
visual é agora reviewável no browser; ainda não foi validada com lojistas.

Pontos para revisão humana:

- A combinação de serif editorial, papel e regras consegue ser suficientemente
  própria e memorável? A clareza foi privilegiada; a assinatura ainda pode pedir
  mais caráter no Brand System.
- A escala do envelope e a intensidade contida do movimento são as certas?
  A microtipografia na carta é secundária à explicação HTML, sobretudo em mobile.
- O Hero explica o benefício em dez segundos? Não houve teste com visitantes.
- Headline, copy final, fontes, paleta, logo/favicon, navegação e arquitetura de
  páginas continuam abertos. Não foram antecipadas secções futuras.

**Limites:** QA em Chrome/Chromium local, com viewports emulados. Não houve teste
em dispositivos físicos, Safari ou Firefox, nem medição em rede móvel. Sem JS,
o build mostra o primeiro exemplo; trocar de loja e abrir a avaliação requer JS.
O intake foi verificado com mocks no browser e pelos testes existentes, sem
submissões reais nem integração D1 local nesta fase.

## Visual Depth & Signature Pass — 16/09/2026

**Autorização e âmbito:** pedido do utilizador nesta sessão, de 16/09/2026:
«executa uma única ronda focada de: VISUAL DEPTH & SIGNATURE PASS» e
«A Creative Direction foi APROVADA». A aprovação refere-se à direção conceptual;
esta execução visual fica para revisão humana. Não reabre o Master Brief,
a Creative Direction, o modelo de controlo ou a arquitetura. Sem ImageGen.

**Estado recuperado:** branch `feat/website-v3-direction-prototype`, sem upstream,
working tree limpo e HEAD `c5a1e88203891092514643359d4cb2b0f23bcb9b`,
`feat(website): prototype V3 creative direction`. Diff vazio contra essa base.
O browser confirmou o protótipo antes da edição; a evidência anterior ficou
intacta. O servidor estático local foi iniciado apenas para servir `website/`.

**Execução:** skills `build-web-apps:frontend-app-builder` e
`build-web-apps:frontend-testing-debugging`, subordinadas ao brief, direção e
pedido humano. Browser plugin indisponível; Playwright com Chrome local.

### Comparação visual e ajustes executados

| Aspeto da base | Alteração observada no browser |
| --- | --- |
| Envelope pequeno, contido numa faixa | Escala maior, carta acima do limite mineral, segunda folha, regra aplicada e carimbo de revisão. |
| Dependência da serif itálica | Títulos em sans; serif reservada à pergunta e à correspondência. Labels e texto secundário maiores. |
| Superfícies quase coplanares | Folhas sobrepostas, pequenas rotações, sombras de contacto e fundos minerais distintos. |
| Processo como lista editorial | Sequência numerada numa folha partilhada; preparação entregue à equipa em grafite. |
| A/B/C com a mesma silhueta | A inclui a condição junto ao cabeçalho; B destaca o custo sob o rascunho; C abre uma folha humana e reserva-lhe espaço. |
| Mudança de loja principalmente textual | Entrada finita de regra, documento e consequência, entre 300 e 420 ms; estado final permanece quieto. |
| Mobile mais plano | Mantém sobreposição e consequências materiais, com análise humana acima da resposta em C. |

Headline, descrição principal, CTAs e regras fictícias foram preservados.
As adições de copy são estados e anotações operacionais do mesmo exemplo;
não acrescentam capacidades, integrações ou claims. Header mantém o nome e
delimitador provisórios. Não há proposta de logo ou Brand System final.

A sequência implementação → screenshots → crítica → ajuste → screenshots
foi executada. Corrigidos overflow do suporte WebGL vazio em mobile, proximidade
da legenda a 320 px, sobreposição sobre texto, e composição demasiado apertada
a 481 px. A primeira transição com oito superfícies separadas foi simplificada
para uma folha contínua após a revisão anti-slop.

### Verificação desta ronda

- `npm.cmd test`: **157/157 passaram**; `npm.cmd run build`: passou.
- `node website/tests/direction-browser.cjs`: **passou** nos oito viewports
  originais, incluindo 1440×900, 1440×650 e 390×844. Cobertura preservada e
  acrescentada a verificação de que as folhas aplicadas não tapam o rascunho.
- `node website/tests/browser.cjs`: **passou** nos nove viewports existentes,
  incluindo formulário com mocks, onboarding, PDF, workflow e fallbacks.
- Identidade, conteúdo renderizado, ausência de overlay de erro, teclado, toque,
  foco, âncoras, estados A/B/C, entrada constante e estados intermédios verificados.
- Reduced-motion inicial e alterado em sessão; resize; falha de módulo; perda
  real de contexto WebGL; HTML pré-renderizado sem JS: passaram.
- **266 triângulos e 10 draw calls**, contra 222 e 9 na base; DPR limitado a 1,5.
  Cleanup preservado, nova textura incluída no descarte, sem renderização em
  repouso no teste final. Three.js continua sem download abaixo de 900 px e
  com reduced-motion. Não há novos recursos externos ou dependências.
- Recursos locais sem compressão: **1 019 222 bytes desktop / 290 518 mobile**;
  JavaScript: **792 179 / 63 475 bytes**. O aumento é aproximadamente 25 kB
  face à base. Não constitui medição de GPU física ou velocidade móvel.
- Uma execução simultânea dos dois browsers falhou a asserção de repouso;
  não foi reproduzida no diagnóstico isolado nem na ronda final sequencial.
  A causa ambiental é uma hipótese, não um facto estabelecido. A asserção
  original foi mantida. Diagnóstico e falha estão guardados com a evidência.

### Evidência e revisão humana

Artefactos locais, gitignored, sem substituir as pastas da base:

- `website/qa/v3-depth-baseline/`: browser antes das alterações.
- `website/qa/v3-depth-iteration-1/`, `v3-depth-critique-1/`,
  `v3-depth-iteration-2/` e `v3-depth-iteration-3/`: iteração e correções.
- `website/qa/v3-depth-final/report.json`: ronda V3 final completa.
- `website/qa/v3-depth-final/interaction-review.json`: inspeção complementar
  de 1366×768, 1440×1000, 1536×736 e limites 481/800/899/900 px; inclui hover,
  foco, seleção rápida e screenshots completos das três lojas em desktop/mobile.
- Na mesma pasta: `hero-1440x900.png`, `hero-1440x650.png`, `hero-390x844.png`,
  `store-{a,b,c}-1440x900.png`, `signature-complete-{a,b,c}-{1440,390}.png`,
  `reduced-*`, `module-fallback.png`, `context-loss.png`, `no-javascript.png`
  e amostras de entrada/scroll/transição.
- `website/qa/v3-depth-regression-final/report.json`: regressão da homepage.

**Autocrítica do agente:** mais dimensional e menos editorial do que a base;
o momento mais próprio é o caso com uma regra fisicamente aplicada e a abertura
de análise humana em C. Sem glow, gradientes tech, orbs, glass, bento, dashboard
ou loops decorativos. As superfícies representam pedido, regra e trabalho.
A densidade aumentou; a avaliação humana deve confirmar se o contraste entre
A e B já se percebe tão depressa quanto C e se as inclinações mantêm a sobriedade.

Continuam abertos headline/naming, logo/favicon, fontes, cores finais e homepage.
Mantêm-se os limites de QA: Chrome local emulado, sem Safari/Firefox/dispositivo
físico, sem leads reais; sem JS a leitura conserva o primeiro exemplo.
**Esta ronda não declara aprovação humana do design.**
