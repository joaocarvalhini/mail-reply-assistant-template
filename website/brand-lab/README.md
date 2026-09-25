# Brand lab — símbolo-objeto do Mail Reply Assistant

Exploração interna, ronda 1 (25/09/2026), no branch `feat/brand-symbol-exploration`.
**Nada aqui está aprovado.** Não entra no site: o build (`scripts/build.mjs`) copia uma lista explícita de
pastas e esta não está nela, e a página tem `noindex, nofollow`. Não altera a homepage nem as variantes
Claridade.

## Abrir

Na raiz do repositório, servir só a pasta pública e abrir `/brand-lab/`:

```sh
python -m http.server 4173 --bind 127.0.0.1 --directory website
```

`http://127.0.0.1:4173/brand-lab/` — os módulos precisam de HTTP (não abrir com `file://`). Sem dependências
nem pedidos externos; a fonte é a Atkinson Hyperlegible Next local, em `assets/fonts/`.

## O que está aqui

Quatro direções, todas com a mesma gramática: o sistema é luz (vidro, contorno) e a decisão humana é matéria
(o único sólido e a única cor, sempre dentro de `[data-decisao]`).

| | Direção | Relação com a decisão |
|---|---|---|
| A | Lente e marco | Repouso: a lente pousa na linha |
| B | Lente de perfil e ponto focal | Convergência: tudo converge num ponto |
| C | Disco com a última parte sólida | A última parte é da equipa (substitui «Contenção», que falhou) |
| D | Lâmina de vidro e lâmina magenta | Passagem: o ‖ do produto |

Para cada uma: objeto grande com quatro estados (normal, foco/confirmado, incerteza, decisão/paragem),
128 · 64 · 32 · 16 px com o raster de 16 e 32 ampliado, app icon claro e escuro, favicon num separador,
monocromático, fundos claros, lockup com o nome, header e hero simplificados, movimento (evento → reação →
estado final → silêncio) e autocrítica. Depois: comparação lado a lado, tabela de critérios, recomendação e
as formas eliminadas nas rondas de sketches.

## Ficheiros

| Ficheiro | Papel |
|---|---|
| `symbols.js` | A única geometria: sinais, favicons com grelha própria, app icons, objetos e heroes |
| `content.js` | Textos: teses, estados, gramática de movimento, autocrítica, notas e recomendação |
| `lab.js`, `lab.css`, `index.html` | O laboratório (estados e movimento por CSS, finitos) |
| `export-icons.mjs`, `icons/` | Os ícones exportados (`node brand-lab/export-icons.mjs`, a partir de `website/`) |

## Testes

A partir de `website/`:

```sh
node --test tests/brand-lab.test.js
node tests/brand-lab-browser.cjs
```

O primeiro verifica a geometria: SVG bem formados e autónomos, magenta só na decisão, monocromático sem
magenta, favicons com grelha própria, ícones exportados iguais à geometria e o laboratório fora do build. O
segundo usa Playwright (as mesmas variáveis dos outros harnesses: `MRA_PLAYWRIGHT_PATH`, `MRA_BROWSER_PATH`,
`MRA_QA_OUTPUT`; `MRA_BRAND_LAB_URL` muda o endereço) e guarda capturas e `report.json` em
`qa/brand-lab/`, ignorado pelo Git.

Nesta máquina o Chrome reporta `prefers-reduced-transparency: reduce`: o harness emula `no-preference` para
rever o vidro e verifica o fallback opaco à parte. Quem abrir o laboratório aqui pode ver o vidro opaco por
defeito.

## Ronda 2 — uma só família A×B (`round-2/`)

Depois da revisão humana da ronda 1 (C e D descartadas; A e B com as partes mais promissoras), a ronda 2 junta a
lente de perfil da B à linha da decisão da A numa só espécie, em três relações: **1 · Pousada** (a lente assenta
no rail), **2 · Até ao marco** (a lente pára a um espaço exato do degrau magenta; o foco acaba na face dele) e
**3 · Diante do limiar** (meia lente diante de um limiar vertical). A lente foca a luz sobre a face do elemento
humano; o magenta nunca está dentro da lente.

Abrir `/brand-lab/round-2/`. Ficheiros: `round-2/symbols.js` (geometria, incluindo o perfil da lente),
`content.js`, `r2.js`, `r2.css` (por cima de `../lab.css`), `index.html`, `export-icons.mjs` e `icons/`.
Testes (a partir de `website/`): `node --test tests/brand-lab-r2.test.js` e `node tests/brand-lab-r2-browser.cjs`
(capturas em `qa/brand-lab-r2/`). A ronda 1 continua igual; só ganhou uma ligação para a ronda 2.
