---
title: Ficha de cliente novo
type: guide
status: implemented
tags:
  - template
  - onboarding
  - setup
---

# Ficha de cliente novo

> **Pergunta que este documento responde:** que informação técnica recolher
> de um cliente novo, e como chegar do "sim, quero isto" a um `.env` e um
> `loja.toml` prontos a colar em `lojas/<nome>/`.

Companheira do [[guiao-de-onboarding|Guião de Onboarding]], mas para o outro
momento da conversa. Aquele é sobre o que a loja **diz** — políticas de
devolução, garantia, prazos — e serve para a chamada com o lojista. Este é
sobre o que a loja **usa** — fornecedor de email, Shopify, credenciais — e
serve para antes disso, muitas vezes ainda na conversa de vendas.

## A ficha

Tem uma versão interativa em [`ficha-de-cliente-novo.html`](ficha-de-cliente-novo.html),
com o mesmo par de formas de abrir que o [[guiao-de-onboarding|Guião de
Onboarding]] — publicada em claude.ai, com histórico partilhado entre
máquinas, ou o ficheiro local, offline e por browser. Essa diferença está
explicada em detalhe no outro documento, na secção "A versão para usar ao
vivo"; aqui vale a mesma coisa.

## O que recolhe, e para onde vai

| Secção | Campos | Mapeia para |
|---|---|---|
| Identificação | nome, site, contacto, assinatura, saudação | `[loja]` no `loja.toml` |
| Correio | fornecedor, caixa, outra caixa, tenant/client id do Graph | `MAILBOX`, `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID` |
| Comércio | usa Shopify, domínio, client id | `SHOPIFY_STORE`, `SHOPIFY_CLIENT_ID`, `shopify.app.toml` |
| Modelo e custo | modelo, volume diário | `MODELO`, e uma estimativa de custo mensal |
| Políticas iniciais | prazo de devolução, limiar de urgência, frequência | `[politica]` no `loja.toml` |
| Avançado | categorias do Outlook, webhooks | `[outlook]`, `ALERTA_WEBHOOK_URL`, `PERGUNTAS_WEBHOOK_URL` |

No fim, três ficheiros para copiar ou descarregar: `.env`, `loja.toml`, e —
só se a loja usar Shopify — o fragmento de `shopify.app.toml`. Um campo em
falta não bloqueia nada: sai no ficheiro com um comentário `# por preencher`,
nunca inventado.

## Os dois bloqueios reais, e o workaround que não é oficial

**Fornecedor de email diferente do Outlook.** Hoje só existe o adaptador do
Microsoft Graph — a ficha assinala isto de imediato e explica porquê (ver
[[como-acrescentar-um-fornecedor|Como acrescentar um fornecedor de correio]]).
Não há forma de contornar isto na ficha: é trabalho de desenvolvimento antes
de haver instalação.

**Plataforma de comércio diferente da Shopify.** Mesma situação, ver
[[como-acrescentar-uma-plataforma-de-comercio|o guia equivalente]].

**Loja sem nenhuma plataforma de comércio** é diferente: aqui há um
workaround, não um bloqueio, porque é uma lacuna do código e não uma
integração em falta. `carregar_config()` exige as três variáveis
`SHOPIFY_*` incondicionalmente — mesmo uma loja sem Shopify nenhum precisa
de *alguma coisa* lá para o assistente arrancar. A ficha preenche essas três
com valores de reserva óbvios (`sem-loja-de-comercio...`): uma falha de
autenticação Shopify já é apanhada e absorvida em qualquer email
(`erro-shopify` no registo), e o assistente escala pedidos sobre encomendas
como fazia antes de a integração existir. Não é o comportamento documentado
do projeto — é uma consequência de como `obrigatorio()` está escrito hoje, e
vale a pena, no código, tornar as três variáveis dispensáveis quando não há
plataforma nenhuma, em vez de continuar a depender deste contorno.

## Segredos: só nesta máquina, nunca na base de dados partilhada

A `db` desta plataforma é explícita: nunca guardar segredos nela. A ficha
divide os campos em dois grupos:

- **Sincronizado** (nome, fornecedor, IDs de aplicação, volume, políticas) —
  guardado para reencontrar o cliente noutro dia, em qualquer máquina.
- **Só local** (os três *client secrets*, a chave da Anthropic, os
  webhooks) — nunca saem do `localStorage` deste browser. O destino
  correto para eles não é uma base de dados nenhuma — é o `.env` que a
  própria ficha gera, exatamente como o projeto já trata o `.env`: nunca
  versionado, nunca partilhado, só na máquina que o usa.

Um botão em "Avançado" limpa os segredos guardados neste browser, para
quando a ficha for usada num computador que não é o habitual.

## A estimativa de custo

Usa os dois regimes medidos e documentados no
[README.md](../../README.md#custos) da raiz — cache quente (~0,02 €/email) e
cache fria (~0,12 €/email, o regime normal numa loja de pouco volume) —
sobre o número
de emails a que a equipa **responde** por dia, não os que chegam à caixa: a
triagem descarta automáticos e newsletters antes de custarem nada.

É uma faixa, não uma promessa — medida numa loja, não uma constante do
sistema. Depois de uma semana em produção, `metricas.py` dá o número real
desta loja.

## Related

- [[guiao-de-onboarding|Guião de onboarding de uma loja nova]] — a outra
  metade, sobre políticas
- [[como-acrescentar-uma-loja|Como acrescentar uma loja]]
- [[como-acrescentar-um-fornecedor|Como acrescentar um fornecedor de correio]]
- [[como-acrescentar-uma-plataforma-de-comercio|Como acrescentar uma plataforma de comércio]]
