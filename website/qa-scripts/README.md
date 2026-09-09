# Scripts de QA visual

Ferramentas de inspeção do site num browser real. Não correm no `npm test`: são
para uma pessoa correr e **olhar para o resultado**, que é o que as skills em
`.agents/skills/` exigem antes de dar trabalho visual por terminado.

## A separação que esta pasta faz

| | O que é | Versionado? |
|---|---|---|
| `website/qa-scripts/` | os scripts | **sim** |
| `website/qa/` | screenshots, relatórios, perfis de browser, artefactos | **não** — está no `.gitignore` |

Todos os scripts escrevem para `website/qa/`. Nunca escrevem para esta pasta.

## Como correr

```sh
node website/qa-scripts/inspect.cjs
```

A partir da raiz do repositório: nove dos scripts escrevem para caminhos
relativos a ela. Precisa de um servidor de pré-visualização a servir o site em
`http://127.0.0.1:4173`.

## Variáveis de ambiente

| Variável | Para quê | Omissão |
|---|---|---|
| `MRA_PLAYWRIGHT_PATH` | onde está o módulo do Playwright, quando não está instalado no projeto | `playwright` |
| `MRA_BROWSER_PATH` | o executável do Chromium a usar | o que o Playwright trouxer |
| `MRA_PREVIEW_URL` | a origem a inspecionar — **só o `inspect.cjs` a lê** | `http://127.0.0.1:4173` |
| `MRA_ART_PASS` | o número da passagem, que dá o nome à pasta de saída | `1` |

O Playwright não é dependência do projeto de propósito: o `package.json` do site
não tem dependências nenhumas, e estes scripts são ferramenta de quem trabalha
no site, não parte da build.

## Os scripts

| Script | O que inspeciona |
|---|---|
| `inspect.cjs` | passagem geral com asserções, desktop e mobile |
| `art-pass.cjs` | captura multi-viewport por passagem, com erros de consola |
| `art-audit.cjs` | auditoria de arte, com relatório em JSON |
| `art-debug.cjs` | estados isolados durante uma alteração |
| `arrival.cjs` | a transição da hero para o workflow, quadro a quadro |
| `final-hero.cjs` | a hero em sete larguras, com asserção de overflow |
| `overflow.cjs` | scroll horizontal indevido |
| `dark-inspect.cjs` | o tema escuro |
| `motion-inspect.cjs` | animação abrandada para ~10% de 60 Hz, para apanhar estados intermédios |
| `visual-final.cjs` | composição final, âncoras e animação a 10% via CDP |
| `reference.cjs` | comparação com uma referência externa de direção de arte |

> [!NOTE] O `reference.cjs` navega para um site de terceiros
> Vai a `https://www.dopaminestudio.io/` para capturar referência visual. É a
> única coisa nesta pasta que sai da máquina.
