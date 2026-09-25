# Website V3 — Protótipo de Direção

**Estado:** implementação experimental da Fase 2, para revisão humana; não aprova
um Brand System nem a homepage final.

**Âmbito autorizado:** pedido do utilizador nesta sessão, de 16/09/2026:
«Implementa a Fase 2 — Protótipo de Direção do Website V3». O pedido delimita
Header, Hero, primeira transição, início da Signature Experience, desktop,
mobile e reduced-motion. A intenção normativa mantém-se no
[Master Brief](MASTER-BRAND-PRODUCT-BRIEF.md) e na
[Creative Direction](CREATIVE-DIRECTION.md).

## C1 — Claridade, «O caso por dentro» — 24/09/2026

**Proveniência:** pedido do utilizador (decisor humano) nesta sessão, 24/09/2026: «Implementar o primeiro
protótipo visual da direção: CLARIDADE — C1 «O caso por dentro»», no âmbito das decisões P1 (Claridade
**aprovada para protótipo**, não como identidade final) e P2 (direção verbal para teste) de
[PRODUCT-VISION-WEBSITE.md](../product/PRODUCT-VISION-WEBSITE.md) §P. HEAD inicial: `c273761`. Âmbito:
identidade visual, Hero e «Quando pára». Não altera o R1 nem aprova paleta, fontes ou copy finais.

**Ficheiros:**

- Entrada nova `website/claridade.html` (`/dist/claridade.html`), pré-renderizada pelo build.
- Código em `website/claridade/`: `content.js`, `page.js`, `case.js`, `provenance.js`, `stops.js`,
  `main.js`, `claridade.css`.
- Alterações ao build (`scripts/build.mjs`): acrescentar `claridade` à lista de entradas e pré-renderizar.
- O R1 (`v3.html`, `direction/`) ficou intacto.
- Reutiliza `renderLeadDialog()` e `mountLeadForm()`.
- Fonte nova: Atkinson Hyperlegible Next 2.001. É o subset latino do Google Fonts, sem RFN, com
  `OFL-AtkinsonHyperlegibleNext.txt`.

**Execução (experimental, para revisão):**

- **Composição:**
  - categoria;
  - H1 P2 em duas linhas;
  - subtítulo e CTA na mesma banda;
  - por baixo, um só objeto em largura total: papel do email → janela → papel da resposta.
  - O objeto pousa numa linha magenta full-bleed, com «Tudo até à decisão.» e «‖ Pronto para revisão ·
    Enviar é da sua equipa».
  - Em 1440×900, o caso e a linha cabem no primeiro ecrã.
- **Janela:** um instrumento com bezel mineral e uma caixa de luz rebaixada.
  - Está apagada até o sistema olhar e acende com luz quente vinda de cima à esquerda.
  - A luz cai nas arestas dos papéis que lhe estão voltadas e no «chão» por baixo da linha.
- **Materiais:**
  - lente: vidro claro sobre a luz, com aresta escura e topo aceso;
  - cristal: laje biselada com brilho diagonal e face inferior; o selo «Confirmada · Ana R. · 15 ago.»
    tem um mini-trilho magenta;
  - névoa: grão ≤ 4 %, contorno tracejado e halo difuso, com texto nítido. Só aparece em «Quando pára»;
  - sólido: a linha e o CTA.
- **Magenta:** reservado a `[data-decisao]` (CTA, linha, selo e marca ‖), verificado no DOM.
- **Tipografia:**
  - Atkinson Hyperlegible Next para o sistema. Tem numerais inequívocos em #1042, datas e horas, e é
    mais humana do que Source Sans 3 e Mona Sans, que foram comparadas a 1440×900 (`typography-*.png`).
  - Newsreader para a correspondência.
  - Controlos de revisão: `?voz=mona` e `?titulo=d2`.
- **Motion:** ≤ 2,4 s (medido: 2396 ms), ×0,8 abaixo de 980 px.
  - Estados: `reading → verifying → applying → composing → ready`.
  - Sequência: ler (luz sobre as palavras) → verificar (a caixa acende e a luz passa pelas lâminas) →
    aplicar (o cristal assenta e o selo desenha-se) → calcular → compor (os valores viajam da origem para
    a frase marcada) → parar (a linha acende uma vez).
  - Wheel, tecla, toque, clique ou scroll real interrompem e mostram o estado final. Depois, nada se mexe.
- **«Porque diz isto?»:**
  - cada frase marcada é `role="button"`, com `aria-describedby` para a camada de origem;
  - hover e foco pré-visualizam; clique, toque, Enter e Espaço fixam; Escape limpa;
  - a camada acende as frases que produziu.
- **«Quando pára»:** o mesmo objeto, com dois estados numa tablist.
  - **Identidade:** a encomenda fica em névoa e não se revela nenhum dado. A resposta pede o email e o
    telefone da compra.
  - **Ação na encomenda:** a resposta de retenção diz «se conseguimos». A linha diz «Reembolsar e enviar
    são da sua equipa».
  - Sem JS, os dois estados aparecem em sequência.
- **Mobile:** o mesmo objeto em corte vertical, com estratos contíguos. Entre 980 e 1279 px, as camadas
  passam a chave + fonte sobre o valor.

**Factos usados** (verificados em `main` a 24/09/2026):

- `media` não revela e pede o email e o telefone (`identity-resolution.md`);
- etiquetas «Identidade» e «Ação na encomenda» (`nucleo/taxonomia.py`);
- a resposta de retenção nunca promete o resultado (`escalation.md`);
- o resto vem dos factos do R1.

Não há métricas nem claims de estado-alvo.

**QA executado:**

- `npm.cmd test`: 163/163 (157 existentes + 6 novos em `tests/claridade.test.js`).
- `npm.cmd run build`: 3 entradas pré-renderizadas.
- `node tests/claridade-browser.cjs`: passou.
  - Viewports: os 20 do harness V3, de 320 a 1920 px.
  - Layout: sem overflow; CTA acima da dobra; linha no primeiro ecrã em desktop ≥ 900 px de altura; alvos
    ≥ 44 px.
  - Texto do caso e das duas paragens inteiro, desobstruído e ≥ 12 px.
  - Contraste AA medido no DOM:
    - mínimo 4,67:1 a 1440×900 e 390×844;
    - 4,93:1 com reduced-transparency.
  - Auditoria magenta: todo o magenta está em elementos de decisão.
  - Entrada: sem flash, com 4 estados intermédios e nada a correr em repouso. A interrupção por wheel e
    por clique funciona.
  - Proveniência testada com hover, Tab, Enter, Escape e toque.
  - Tabs por teclado e toque.
  - Reduced-motion nos 20 viewports.
  - Reduced-transparency e forced-colors.
  - Sem JS, com `case.js` bloqueado e em DPR 2.
  - Diálogo com mock 202.
  - Zero erros e zero pedidos externos.
- Peso a 1440×900:
  - 23 recursos, 302 572 bytes descodificados;
  - JavaScript: 83 641 bytes no total, dos quais 34 745 do protótipo;
  - fontes: 165 996 bytes.
- Regressão R1 (`tests/direction-browser.cjs`, 20 viewports) e V2 (`tests/browser.cjs`, 9 viewports):
  passaram.

Evidência local, ignorada pelo Git: `website/qa/claridade-c1/` (`report.json` com `passed: true`,
`hero-*`, `entry-*`, `stops-*`, `provenance-*`, `reduced-*`, `forced-colors-*`, `typography-*`,
`control-d2-*`, `no-javascript.png`, `module-fallback.png`, `hero-dpr-2.png`, `motion-frames.json`),
`qa/claridade-c1-regression-r1/` e `qa/claridade-c1-regression-v2/`.

**Nota de ambiente:** nesta máquina, o Chrome reporta `prefers-reduced-transparency: reduce`
(provavelmente a definição de transparência do Windows).

- O harness revê os materiais com `no-preference` via CDP e verifica o fallback opaco à parte.
- Um revisor nesta máquina pode ver, por defeito, o fallback opaco. Os materiais continuam distintos,
  mas sem a translucidez.

**Autocrítica do implementador, não aprovação:**

- O caso é o produto e não há split.
- A luz tem causa.
- O selo, a identidade provada, a névoa sem dados e a linha «Enviar é da sua equipa» só fazem sentido
  para o MRA.

Riscos:

- A composição «título por cima + objeto por baixo» continua próxima de uma convenção.
- A materialidade é subtil a 1× e pode ler-se como UI limpa em ecrãs de baixa qualidade.
- A Atkinson tem zeros cortados, também em «30 dias».
- A banda do «chão» sob a linha pode ler-se como rodapé.
- Não houve teste de 5 segundos com pessoas, nem Safari, Firefox ou dispositivos físicos.

**READY FOR HUMAN VISUAL REVIEW — C1.**

### C1 — Refinamento final de art direction — 24/09/2026

**Proveniência:** revisão visual humana do C1, comunicada pelo utilizador (decisor humano) nesta sessão
a 24/09/2026.

- Excerto: «A DIREÇÃO ESTÁ APROVADA PARA CONTINUAR. Não quero outra direção. Não quero outro conceito.
  […] Quero agora uma PASSAGEM FINAL DE ART DIRECTION / VISUAL REFINEMENT.»
- Âmbito: refinamento visual do C1, sem mudar conceito, produto, claims nem R1.
- Não é aprovação para produção.
- O registo P1 em [PRODUCT-VISION-WEBSITE.md](../product/PRODUCT-VISION-WEBSITE.md) §P continua a dizer que
  Claridade não substitui a D3 enquanto essa decisão não for registada. **Esta passagem não a regista.**

**Alterações:**

- **CTA:**
  - o do hero é o único sólido enquanto está no ecrã;
  - o do header fica discreto (tinta com um mini-trilho magenta) e passa a sólido quando o do hero sai
    de vista (IntersectionObserver);
  - sai o link «Quando pára» do header; o hero mantém «Quando pára ↓».
- **Centro da janela:** as filas iguais dão lugar a quatro formas de conhecimento.
  - Leitura ○: uma nota sobre a luz.
  - Lente ●: uma só lente com os dados verificados em tamanho ampliado (#1042, 12 set.), com a legenda
    «Shopify · só leitura».
  - Cristal §: pousado por cima da lente, com o selo.
  - Leitura de cálculo =: «12 set. + 30 dias → até 12 out.». Os tokens herdam o material da camada de onde
    vieram (lente e cristal), e o cálculo é «calculado em código».
  - A etiqueta «Por dentro do caso · Exemplo ilustrativo · dados fictícios» está gravada no bezel.
- **Linha e chão:**
  - sem a banda cinzenta por baixo, a página continua no mesmo fundo;
  - a linha tem 6 px, com o brilho da janela onde esta pousa;
  - por baixo, do lado da equipa: «‖ Pronto para revisão · Enviar é da sua equipa» e «Na sua caixa: …».
- **«Tudo até à decisão.»:** em Atkinson bold, pousada na linha sob o email, com «decisão.» no pigmento da
  linha. Comparada com Newsreader itálico e com uma versão mista; a sans venceu por ler como assinatura, não
  como citação.
- **Stack line:** passa a metadado do objeto, por baixo da linha.
- **Copy:** o subtítulo termina em «Quem envia é a sua equipa.». No hero, o link é «Quando pára ↓».
- **Mobile 390×844:**
  - H1 em três linhas, o CTA e o link na mesma linha;
  - o email começa a cerca de 51 % da altura e a lente com #1042 e 12 set. já aparece no primeiro ecrã
    (antes: só o topo do email);
  - os estratos continuam contíguos.
- **«Quando pára»:** não foi redesenhado. Só herdou as formas novas da janela; a ordem causa → decisão foi
  preservada.

**QA executado:**

- `npm.cmd test`: 165/165 (+2 testes: as formas da janela; um CTA por lugar e a stack line com o objeto).
- `npm.cmd run build`: passou.
- `tests/claridade-browser.cjs`: passou nos 20 viewports, com novas asserções:
  - hierarquia do CTA em todos os viewports;
  - produto iniciado no primeiro ecrã mobile e tablet;
  - decisão da equipa visível a partir de 1280×900;
  - lente translúcida por defeito;
  - todos os preenchimentos opacos com reduced-transparency.
- Contraste AA no DOM:
  - 0 falhas;
  - o único texto abaixo de 4,5:1 é «decisão.», com 3,97:1, que é texto grande (28,8 px bold, limite
    3:1).
- JavaScript do protótipo: 39 719 bytes, no limite de 40 kB.
- Zero erros e zero pedidos externos.
- Regressões R1 (20 viewports) e V2 (9 viewports): passaram sobre o build refinado, antes dos dois
  últimos ajustes, que só tocam em `claridade/claridade.css`, um ficheiro que o R1 e o V2 não carregam.

Evidência local:

- `website/qa/claridade-c1/`, incluindo `before-after-hero-1440x900.png` e
  `before-after-hero-390x844.png`;
- o estado anterior, preservado em `website/qa/claridade-c1-before-refinement/`.

**Riscos que ficam:**

- «Título + objeto» continua a ser uma convenção, atenuada pela grelha partilhada e pela linha de marca
  pousada.
- O JS está no limite do orçamento.
- A stack line abaixo da linha pode ler-se como nota de rodapé.
- A composição a 1024–1100 px é mais densa.
- Não houve teste com pessoas, Safari, Firefox ou dispositivos físicos.

**READY FOR FINAL HUMAN VISUAL REVIEW — C1.**

### C1 — VISUALLY APPROVED / FROZEN — 24/09/2026

**Decisão humana:** o utilizador (decisor humano) decidiu nesta sessão, a 24/09/2026:
«C1 · Claridade — «O caso por dentro» VISUALLY APPROVED / FROZEN.»

- **O que fica decidido:**
  - o C1 atual está visualmente aprovado;
  - passa a ser o checkpoint e a base visual da próxima fase da homepage;
  - não há mais refinamento do C1 neste momento.
- **O que não fica decidido:** isto **não** é ainda uma decisão formal de substituição da D3 como direção
  definitiva de toda a Website V3. Essa decisão global continua separada
  ([PRODUCT-VISION-WEBSITE.md](../product/PRODUCT-VISION-WEBSITE.md) §P, P1).
- Não há aprovação para produção.

## Claridade — Homepage, primeira implementação — 24/09/2026

**Proveniência:** o utilizador (decisor humano) aprovou nesta sessão, a 24/09/2026, o plano «Claridade
Homepage Expansion»: arquitetura «Da certeza à decisão» e decisões O1–O7. Excerto: «O plano Claridade
Homepage Expansion está APROVADO para implementação.»

- Base: C1 congelado em `ef13b6e`.
- Não formaliza a D3.
- Não é aprovação para produção.

**Ficheiros:**

- Entrada nova: `website/claridade-home.html` (`/dist/claridade-home.html`).
- Código novo: só `website/claridade/home/` (`page.js`, `main.js`, `home.css`).
- `claridade.html` e `website/claridade/*` do C1 ficam idênticos byte a byte a `ef13b6e`, verificado por
  hash de blob.
- A homepage compõe o markup do C1 sem o alterar: o hero e «Quando pára» saem de `renderClaridade()`, e os
  capítulos entram à volta deles.
- Os módulos do C1 correm tal como estão.

**Sequência:**

1. Hero C1.
2. Antes da resposta: a resposta é a folha de cima, com o trabalho que está por baixo.
3. As regras da sua loja: Fonte → Confirmada → Usada, feito durante a implementação acompanhada.
4. A mesma pergunta, três lojas: muda só o cristal, e a linha aparece na Loja C.
5. Respiro.
6. Quando pára C1, seguido de um convite discreto para a avaliação.
7. Começa em ensaio: a linha tracejada até à decisão da equipa, depois sólida.
8. Começar e CTA final, pousado na linha.

**Claims:**

- Sem 94 %, «9 em 10», descoberta automática, replay, self-service, «beta», versões, autonomia nem
  «contexto reunido».
- A contradição aparece só como «Exemplo · conversa de implementação».
- Verificados em `main` a 24/09/2026:
  - as etiquetas (`nucleo/taxonomia.py`);
  - a guarda da primeira ativação (`DRY_RUN=true` + `REGIME=ensaio`, `deploy/instalar-loja.sh`);
  - em dry-run não se cria rascunho nem etiqueta na caixa (`passagem.py`).

**QA executado:**

- `npm.cmd test`: 171/171 (+6 em `tests/claridade-home.test.js`).
- `tests/claridade-home-browser.cjs`: passou nos 20 viewports.
  - JavaScript próprio: 41 602 bytes, igual no carregamento inicial e no total (alvo ≤ 42 kB e ≤ 55 kB).
  - AA: 0 falhas.
  - Magenta, anti-cards e altura ≤ 1,6 viewports a 390×844, só nos capítulos novos.
  - Troca de loja sem salto de layout.
  - Reduced-motion, reduced-transparency e forced-colors.
  - Sem JS, com o módulo falhado, toque, teclado e diálogo com mock 202.
  - Zero erros e zero pedidos externos.
- Regressões C1 (20 viewports), R1 (20) e V2 (9): passaram.
- Evidência local: `website/qa/claridade-home/`, com `scroll/` para a revisão de scroll completo.

**READY FOR CLARIDADE HOMEPAGE HUMAN VISUAL REVIEW.**

**Micro-pass (pedido do utilizador, 24/09/2026: «UM ÚLTIMO MICRO-PASS com 3 correções concretas»):**

1. **Respiro sem «Falta regra».** A etiqueta existe no produto (`nucleo/taxonomia.py`), mas logo antes de
   «Quando pára» lia-se como um terceiro estado. O teste de claims passa a bloqueá-la na homepage.
2. **«Só lê a caixa de apoio» → «Acesso limitado à caixa de apoio».** Verificado em `main`:
   - a aplicação usa `Mail.ReadWrite` de aplicação, restringida à caixa de apoio pela
     `New-ApplicationAccessPolicy` obrigatória (README);
   - o `verificar.py` reprova se conseguir ler outra caixa, e `verificar_restricao_diaria()` repete a
     verificação;
   - na caixa de apoio lê, cria rascunhos (`createReply`) e põe categorias;
   - não tem `Mail.Send` nem método de envio (`correio/outlook.py`).

   **Divergência registada, não resolvida:** a publication matrix
   ([PRODUCT-VISION-WEBSITE.md](../product/PRODUCT-VISION-WEBSITE.md) §N, N19) mantém a formulação «Só lê a
   caixa de apoio».
3. **Limites do ensaio:** em vez de quatro células num painel de bezel, são graduações gravadas ao longo do
   eixo do instrumento.
   - Desktop: penduradas do trilho, a toda a largura, cada uma com a largura das suas palavras.
   - Mobile: o eixo continua abaixo da linha sólida como uma escala gravada fina.
   - O conteúdo é o mesmo, sem painel nem ícones.

**QA do micro-pass:**

- `npm.cmd test`: 171/171.
- `tests/claridade-home-browser.cjs`: passou nos 20 viewports; JS próprio 41 602 bytes; 0 falhas AA.
- Regressões C1, R1 e V2: passaram.
- C1 e R1: idênticos byte a byte a `ef13b6e`.
- Capturas anteriores em `website/qa/claridade-home-before-micro/`.

**READY FOR CLARIDADE HOMEPAGE FINAL FREEZE REVIEW.**

### Post-freeze factual correction — 24/09/2026

**Decisão humana:** nesta sessão, a 24/09/2026, o utilizador disse: «A homepage está VISUALMENTE APROVADA»
e pediu «UMA correção factual/canónica». A frase «Microsoft 365 / Outlook e Shopify, só em leitura» é
ambígua. Só o Shopify é usado em leitura. Na caixa de apoio, o Outlook lê, cria rascunhos e aplica
etiquetas, e não tem permissão de envio.

É uma exceção deliberada ao C1 frozen: muda só a copy, sem mexer em composição, CSS, motion nem layout.

- **C1** (`website/claridade/content.js`, linha de stack): «Hoje: Microsoft 365 / Outlook na caixa de
  apoio; Shopify só em leitura. Português de Portugal.»
- **FAQ da homepage:** «Microsoft 365 / Outlook na caixa de apoio e Shopify só em leitura. Português de
  Portugal.»
- **R1** (`website/direction/page.js`): tinha a mesma claim e recebeu a mesma correção: «Funciona hoje com
  Microsoft 365 / Outlook na caixa de apoio e Shopify só em leitura.»
- Espaços não separáveis em «só em leitura» evitam quebras estranhas; não houve mudança de altura nem
  overflow.
- **Product Vision:** N19 passa a «Acesso limitado à caixa de apoio» e a linha de stack em K foi
  corrigida. A divergência registada no micro-pass fica resolvida.

**Baseline:** `ef13b6e` deixa de ser a baseline byte a byte do C1 e do R1 apenas para estas duas linhas de
copy. O teste `tests/claridade-home.test.js` só admite essa diferença no C1.

**CLARIDADE HOMEPAGE FROZEN.**

## Claridade — Homepage adaptada ao Launch Feature Set V1 — 24/09/2026

**Proveniência:** pedido do utilizador nesta sessão, a 24/09/2026, depois do registo da decisão
[Launch Feature Set V1](../decisoes/2026-09-24-launch-feature-set-v1.md). Excerto: «Adaptar a Claridade
Homepage para que um lojista perceba, de forma simples, que o Mail Reply Assistant não é apenas um gerador
de rascunhos.» Modo: implementação criativa controlada, sem commit, push, merge nem deploy.

**Regra que muda:** a homepage passa a representar o produto no estado de Launch. As claims novas estão em
source e em preview, e **nenhuma está PUBLICATION READY**. O registo delas é o
[Product Vision §N](../product/PRODUCT-VISION-WEBSITE.md). O Launch Feature Set não se repete aqui: a
decisão é a fonte.

Este registo substitui, para a homepage, a secção «Claims» da primeira implementação e o ponto 2 do
micro-pass («Acesso limitado à caixa de apoio»).

**O que mudou, por capítulo:**

1. **Antes da resposta.**
   - A limitação de stock e de 60 dias saiu da secção e passou para o FAQ.
   - O parágrafo diz agora o trabalho que vem antes: a conversa e o que já foi prometido, de quem é a
     encomenda, só o que o caso precisa da Shopify, e as contas.
2. **As regras da sua loja**, em dois movimentos.
   - **Primeiro movimento.** Mantém-se Fonte → Confirmada → Usada, e a descoberta fica dentro dessa
     gramática:
     - a página da loja;
     - a regra que ela propõe, em névoa, com a frase de onde veio;
     - o cristal confirmado;
     - o caso;
     - «Versão 4, ativa».
   - O conflito passa a ser página contra página.
   - Ao lado do conflito entra o comportamento por categoria (B1): «Também decide o que fica sempre com uma
     pessoa».
   - **Segundo movimento:** correção → «Porque alterou?» → regra proposta → «Confirma, edita ou rejeita».
   - O título passa a uma linha.
3. **A mesma pergunta, três lojas, Respiro e Quando pára:** sem mudança. Os dois primeiros são capítulos
   próprios da homepage; «Quando pára» é o do C1.
4. **Começa em ensaio.**
   - Título: «Veja primeiro o que faria.»
   - No lado tracejado entram duas fases, Testar e Ensaio, e a porta passa a 57 % da largura.
   - O limite da caixa passa a «Trabalha apenas na caixa de apoio configurada» (G; a copy final depende do
     gate de M3).
5. **Começar.**
   - Título: «Configure a loja no próprio produto.»
   - Seis passos (Loja, Email, Shopify, Conhecimento, Testar, Ativar), cada nó com o material do que o passo
     produz.
   - A consequência técnica aparece como uma frase: «A loja fica preparada depois da configuração.»
   - O apoio humano aparece como fallback: «Se precisar, há apoio.»
   - «Entrada por convite ou lista de espera.» fica sob o CTA.
   - O FAQ passa a ter cinco perguntas, sem preços.
6. **Escala:** os títulos dos capítulos da homepage passam à escala de «Quando pára» (até 44 px). O H1 do C1
   fica sozinho no topo.

**O que ficou igual, de propósito:**

- o H1, o CTA e a linha de stack do C1: a linha já descreve o comportamento («na caixa de apoio»), e não uma
  fronteira de permissão;
- o motion, que continua finito e causal;
- o magenta, que continua reservado à decisão humana;
- o orçamento de JS: nada do que é novo é JavaScript.

**QA executado:**

- `npm.cmd test`: 175/175, com os testes de claims reescritos para o Launch.
- `tests/claridade-home-browser.cjs`: passou nos 20 viewports.
  - JS próprio: 41 469 bytes.
  - AA: 0 falhas.
  - Zero erros e zero pedidos externos.
  - A altura ≤ 1,6 viewports a 390×844 passa a medir-se **por movimento** nos capítulos que os têm: «As
    regras» e «Começar», onde o FAQ conta como movimento próprio.
- Regressões:
  - R1 e V2 passaram.
  - C1 passou nos 20 viewports em duas execuções seguidas; uma primeira execução terminou com um timeout
    transitório.
- Alturas (antes → depois): desktop 5632 → 6177 px; mobile 8457 → 10088 px.
- **Micro-pass de copy** (pedido do utilizador depois da revisão visual aprovada): mudaram o ensaio, a
  abertura de «As regras», o sujeito explícito na correção, a linha de categoria sem «chargebacks» e o FAQ
  de plataformas sem «caso a caso». No mobile, o espaço entre o conflito e a linha de categoria passa de
  40 para 20 px, por decisão do utilizador, para o primeiro movimento de «As regras» caber no gate (1342 px).
- Evidência local:
  - `website/qa/claridade-launch/`, com as folhas de scroll;
  - baseline em `website/qa/claridade-launch-before/`.

**READY FOR LAUNCH HOMEPAGE VISUAL REVIEW.**

## Claridade — Direção simplificada, variantes A e B — 25/09/2026

**Proveniência:** pedido do utilizador (decisor humano) nesta sessão, a 25/09/2026. Excertos: «Quero uma nova
ronda de direção para a homepage Claridade com dois objetivos ao mesmo tempo: 1. simplificar o conteúdo e a
leitura da homepage; 2. experimentar uma direção visual mais leve, mais clara e mais memorável.» e «Quero que
explores DUAS DIREÇÕES, sem refazer o site inteiro do zero». Modo: exploração em source e preview, sem commit,
push, merge nem deploy. **Não aprova nenhuma variante nem substitui a homepage.**

**Base:** `15fa8f0`, com alterações por registar em `website/claridade/home/` (uma ronda de art direction da
homepage, de 25/09). Esta ronda não toca `claridade/home/` nem o C1: essas alterações ficam como estavam.

**Ficheiros:**

- Entradas novas, pré-renderizadas: `website/claridade-simples-a.html` e `website/claridade-simples-b.html`.
- Código novo em `website/claridade/simples/`: `page.js` (a página, igual nas duas), `main.js`, `simples.css`
  (estrutura e variante A) e `vidro.css` (só a B, por cima da A).
- `scripts/build.mjs`: as duas entradas.
- Testes: `tests/claridade-simples.test.js` (10 testes) e `tests/claridade-simples-browser.cjs` (harness de
  20 viewports; `MRA_SIMPLES_URL` escolhe a variante). Folhas de comparação: `tests/claridade-simples-sheets.cjs`.

**A mesma página nas duas variantes, em cinco momentos (antes: nove capítulos):**

1. **Hero do C1**, com o caso por dentro igual byte a byte. Só o subtítulo encurta (33 → 22 palavras), a
   partir da variante curta do Product Vision §K: «Encontra a encomenda, confirma que é de quem escreve e aplica
   as regras que a sua loja confirmou. Quem envia é a sua equipa.»
2. **Como funciona** — «Antes de responder, há uma operação inteira.» Três momentos (Lê o caso · Aplica as
   regras da sua loja · Prepara para revisão) sobre uma equação: o caso + a regra que a loja confirmou = a
   resposta. As tabs Loja A/B/C mudam só a regra e a resposta refaz-se; a Loja C pára na linha. É a «mesma
   pergunta, três operações» (Creative Direction §4), agora dentro deste momento.
3. **Quando pára** — «Quando não deve responder, pára — e diz porquê.» Três emails pousados na linha, cada um
   com a etiqueta que a equipa vê (Identidade · Ação na encomenda · Decisão, `nucleo/taxonomia.py`); a causa
   fica do lado da equipa. A névoa só aparece aqui.
4. **Como começa** — «Configure a loja no próprio produto.» Os seis passos num carril, com o teste tracejado e
   a linha sólida em «Ativar»; os quatro limites numa linha; a decisão final e a entrada por convite.
5. **Perguntas frequentes**: seis, curtas.

**Fundido:** «Antes da resposta» → momento 1; «As regras da sua loja» e «A mesma pergunta, três lojas» →
momento 2; «Começa em ensaio» e «Começar» → «Como começa»; o comportamento por categoria (B1) → terceira
paragem de «Quando pára».

**Passou às perguntas:** o conflito entre duas páginas (KD-4) e a correção que se torna regra proposta (L17).

**Cortado:** o Respiro (newsletters sem custo de IA, N22), o convite a meio da página, a versão ativa (L05),
«A loja fica preparada depois da configuração» (N36), «O estado, as regras e as versões ficam no mesmo espaço»
(L13) e a pergunta «Envia emails ou altera encomendas?», que já está nos limites. Nenhuma claim nova: o texto
restante vem da homepage de Launch e do Product Vision §N, sem PUBLICATION READY.

**Variantes:**

- **A** mantém a linguagem atual: o mesmo mineral quente, os mesmos materiais e o magenta só na decisão.
- **B «Ar»:**
  - chão azul-acinzentado claro, pouco saturado (`#eef3f8` → `#dae3eb`), mais claro onde a luz entra;
  - vidro só onde já tinha significado: a janela do caso, a lente dos dados, a névoa (vidro fosco), os
    marcadores da equação e o cabeçalho;
  - um reflexo por peça, na aresta voltada para a luz;
  - a luz que atravessa a janela pousa no chão, do lado da equipa;
  - uma escala gravada sob o carril;
  - o papel continua quente e o magenta igual;
  - com reduced-transparency, tudo passa a opaco, sem blur.

**Divergências registadas, não resolvidas (decisão humana):**

1. A [decisão Launch Feature Set V1](../decisoes/2026-09-24-launch-feature-set-v1.md) («Direção para a
   adaptação da homepage») preserva o Hero e «Quando pára» do C1 congelados. As duas variantes encurtam o
   subtítulo do hero e trocam «Quando pára» por uma composição compacta. Adotar uma delas exige decisão
   registada sobre esses dois pontos.
2. A B usa um chão azul e vidro. O Product Vision (J.3, G.6) afasta as cores dos hosts como cor de marca, e a
   Creative Direction §9 exclui «vidro»; a P1 reabriu paleta e materialidade só no protótipo. Aqui o azul é
   chão, não marca, e o vidro é semântico. A paleta final continua por aprovar.

**QA executado (25/09/2026, sobre o build final):**

- `npm.cmd test`: 185/185 (175 existentes + 10 novos).
- `npm.cmd run build`: 6 entradas pré-renderizadas.
- `tests/claridade-simples-browser.cjs`, variantes A e B: passou nos 20 viewports.
  - Layout: sem overflow; CTA do hero acima da dobra; texto das composições novas inteiro, desobstruído e
    ≥ 12 px; anti-cards; cada composição ≤ 1,6 ecrãs a 390×844 (a maior: «Como funciona», 1335 px).
  - Em repouso nada se mexe; o CTA do cabeçalho fica discreto enquanto o final está no ecrã.
  - AA medido no DOM a 1440×900 e 390×844, também com reduced-transparency: 0 falhas. O mínimo é «decisão.»
    do C1, texto grande: 3,89:1 na A e 3,24:1 na B (limite 3:1; medida pela paragem mais escura).
  - Magenta só em decisões; JavaScript próprio 41 745 bytes (≤ 42 kB); `page.js` nunca pedido; zero erros e zero
    pedidos externos.
  - Lojas por clique, teclado e toque, sem salto de layout; link do hero para «Quando pára»; diálogo com mock
    202.
  - Reduced-motion: estado final logo. Reduced-transparency: preenchimentos opacos, sem blur. Forced-colors
    guardado para revisão.
  - Sem JavaScript, com as três lojas visíveis; módulo falhado com a página final.
- Regressões sobre o mesmo build: homepage atual (`claridade-home-browser.cjs`, 20 viewports), C1 (20), R1
  (20) e V2 (9): passaram.
- Medidas (atual → A e B):
  - altura em desktop: 7240 → 3473 e 3477 px (8 → 3,9 ecrãs a 900 px);
  - altura em mobile: 10 760 → 5935 px (12,7 → 7 ecrãs);
  - palavras visíveis: 1341 → 757;
  - parágrafos de 12 palavras ou mais: 38 → 20.
- Evidência local, ignorada pelo Git:
  - `website/qa/claridade-simples/a/` e `b/` (harness);
  - `screens/` e `compare/`, com as folhas A | B e atual | A | B;
  - `website/qa/claridade-simples-regression-{home,c1,r1,v2}/`.

**Nota de ambiente:** nesta máquina o Chrome reporta `prefers-reduced-transparency: reduce`, e a B aparece por
defeito no fallback opaco (aresta e reflexo mantêm-se). As capturas de revisão emulam `no-preference`.

**Não houve:** teste de cinco segundos com pessoas, Safari, Firefox ou dispositivos físicos.

**READY FOR SIMPLIFIED CLARIDADE DIRECTION REVIEW.**

## R1 — Sistema + Hero, reframe «Produto a trabalhar» — 23/09/2026

**Proveniência:** o utilizador (decisor humano) pediu nesta sessão de 23/09/2026: «IMPLEMENTAR o
primeiro bloco criativo desta nova direção na própria branch: R1 — SISTEMA + HERO». D1–D3 estão
aprovadas e registadas na [Creative Direction §0](CREATIVE-DIRECTION.md). D4 continua pendente, por
isso não há métrica no Hero. D5 não foi necessária: o R1 só usa factos verificados no código. HEAD
inicial: `d77cadd`. A secção A/B/C abaixo do Hero continua por migrar (R3). Só herdou os tokens
neutros e as fontes novas.

**O que mudou:**

- **`v3.html`**
  - Script de pre-paint (`mraCaseBoot`, o mesmo padrão do V2): marca `data-case-motion="pending"` só
    com motion permitido, com timeout de 3 s.
  - Preload das duas fontes.
  - Title e description novos.
- **`direction/page.js`**
  - Header com wordmark provisório, «À medida da loja» e o CTA.
  - Hero com a categoria, o H1 aprovado (D2) e a subheadline do brief.
  - Link «Ver a diferença entre lojas» e a linha «Funciona hoje com Microsoft 365 / Outlook e Shopify,
    só em leitura.».
  - `renderCase()`: «O Caso».
- **`direction/content.js`:** fixture `heroCase`, com dados fictícios e coerentes.
- **`direction/case.js`** (novo): entrada finita. Carregado por import dinâmico em `main.js`; se falhar,
  mostra o estado final.
- **Removidos:** `direction/envelope.js`, a montagem WebGL e a transição dos 8 passos. O V3 deixou de
  descarregar Three.js; o V2 mantém-no.

**«O Caso»:**

- Painel em tinta (o motor) com dois papéis (a correspondência).
- O email da cliente, em Newsreader. O nº de encomenda leva marcador lima; a pergunta, sublinhado
  pontilhado de leitura.
- A lista «O que o sistema verificou»: `○` Pedido · `●` Encomenda #1042 com correspondência exata
  (Shopify, leitura) · `●` entregue a 12 set. · `§` regra da loja (30 dias, portes pela loja) · `=`
  prazo até 12 out. (entrega + regra).
- Um fio de 1 px liga o email aos nós e entra no rascunho.
- O rascunho abre com a primeira linha real por defeito (`--- rascunho automático · rever e apagar esta
  linha ---`). As frases vindas de dados levam lima e `●`; as vindas da regra, magenta e `§`.
- Trilho da equipa: etiqueta «Rascunho preparado» · «Pronto para revisão» · «Enviar» é da sua equipa.
- Legenda: exemplo ilustrativo; na caixa aparecem o rascunho na conversa e uma etiqueta.

**Factos usados**, verificados no código a 23/09/2026:

- Shopify só leitura (`scopes = "read_orders"`), sem artigos.
- Prazo = entrega + `prazo_devolucao_dias`, calculado em Python (`comercio/shopify.py:396-403`).
- Correspondência `exata/alta` antes de revelar dados.
- Na caixa, só `createReply` e categorias; nunca `Mail.Send` (`README.md:219-222`).
- Prefixo do rascunho em `nucleo/config.py:606`.
- Não existe classificação de intenção. O «Pedido» é uma leitura, não uma etiqueta.

**Motion:**

- Uma única entrada, ≤ 2,4 s (×0,8 abaixo de 980 px):
  1. o email é marcado;
  2. o fio desce pelas verificações, pela ordem do trabalho;
  3. a regra encaixa e o prazo resolve;
  4. o rascunho chega e as marcas de origem desenham-se;
  5. «A preparar o caso» passa a «Pronto para revisão».
- Estados: `waiting → reading → context → rule → draft → ready`. Depois fica quieto.
- Em mobile, a entrada dispara quando o Caso entra no ecrã.
- Reduced-motion, sem JS e módulo falhado mostram o estado final completo. Não há salto de layout.

**Sistema D3:**

- **Tokens:** tinta `#121116`, papel `#f6f5f1`, folha `#fffefa`, grafite `#55535c`, lima `#d2f34b` (texto
  `#3f5200`), magenta `#d61f69` (texto pequeno `#a8154f`, sobre tinta `#ff6aa6`).
- **Fontes:**
  - Mona Sans 2.001: build `googlefonts/variable/MonaSans[wdth,wght].ttf` do repositório oficial
    (commit `c4b79dcfa8e7`), só compressão WOFF2. Pela OFL FAQ 2.2.1, mantém o nome reservado «Mona».
    170 704 bytes.
  - Newsreader 1.003: subset latino servido pelo Google Fonts (sem RFN). 132 000 bytes.
  - Licenças: `assets/fonts/OFL-*.txt`.
  - O subset do Google Fonts da Mona Sans foi rejeitado: perde 88 caracteres, features e metadados de
    licença, por isso não é equivalente (OFL FAQ 2.7/2.8).
- **Peso medido:** 21 recursos; 429 407 bytes descodificados; JavaScript 70 015; fontes 302 704. Os
  valores são iguais em desktop e mobile.
  - Desktop: antes cerca de 1,02 MB, com 792 kB de JavaScript. Desce.
  - Mobile: antes 291 kB. Sobe cerca de 138 kB, por causa das fontes.
  - O teto de 250 KB para fontes, estimado no brief, não foi cumprido por causa do RFN.

**QA executado:**

- `npm.cmd test`: 157/157 passaram.
- `npm.cmd run build`: 55 ficheiros, duas entradas pré-renderizadas.
- `node tests/direction-browser.cjs`: passou nos 20 viewports, de 320 a 1920 px, incluindo alturas
  baixas. Sem overflow; CTA acima da dobra; alvos ≥ 44 px.
  - Texto do Caso inteiro, desobstruído e ≥ 12 px, em duas passagens.
  - Sem Three.js; JavaScript < 120 kB.
  - Entrada sem flash, com ≥ 3 estados intermédios e sem animação em repouso.
  - Reduced-motion nos 20 viewports.
  - Módulo `case.js` bloqueado, captura em DPR 2, sem JS, toque, teclado, âncoras, diálogo de avaliação
    com mock 202.
  - Zero erros e zero pedidos externos.
- `node tests/browser.cjs` (regressão do V2): passou nos 9 viewports.
- **Contraste medido no DOM:**
  - 1440×900: 0 falhas AA em 59 nós de texto.
  - 390×844: 0 falhas AA em 58 nós de texto.
  - Mínimo: CTA branco sobre magenta, 4,93:1.

As 157 verificações unitárias não cobrem o V3; a cobertura do V3 está no harness.

Evidência local, ignorada pelo Git: `website/qa/v3-r1/` (`report.json` com `passed: true`,
`hero-*`, `case-*`, `reduced-*`, `entry-*`, `motion-frames.json`, `no-javascript.png`,
`module-fallback.png`, `hero-dpr-2.png`) e `website/qa/v3-r1-regression/`.

**Autocrítica do implementador, não aprovação:** o produto aparece no primeiro ecrã em desktop e em
mobile. A 390×844 veem-se o email e três verificações. As duas vozes tipográficas distinguem-se. A cor
só aparece com significado.

Riscos:

- «Enviar» é ilustrativo, mas pode ser lido como botão.
- O conteúdo A/B/C herdado contrasta com o Hero até R3, e a Loja C ainda diz «contexto reunido» (D5).
- A Mona Sans tem uma associação moderada ao GitHub.

Não houve teste com visitantes, Safari, Firefox ou dispositivos físicos.
**READY FOR HUMAN VISUAL REVIEW — R1.**

## Bloco 2 — Hero e envelope signature — 23/09/2026 (substituído pelo R1)

Rejeitado visualmente pelo utilizador em 23/09/2026. O registo seguinte é histórico. O envelope e o
WebGL descritos já não existem no V3.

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
