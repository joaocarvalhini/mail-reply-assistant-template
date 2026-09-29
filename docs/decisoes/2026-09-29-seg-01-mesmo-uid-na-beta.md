---
title: SEG-01 — o HOST_TOKEN e o runtime das lojas partilham o UID na beta
type: decision
status: accepted
tags:
  - template
  - security
  - beta
  - m2
---

# SEG-01 — mesmo UID para o host e as lojas, aceite para a beta

**Data:** 2026-09-29
**Estado:** aceite
**Aprovado por:** João Carvalho, responsável do projeto, em 2026-09-29
**Âmbito:** só a beta (ensaio M2-D e hosts da beta convidada)
**Gate:** G0 / C0 do runbook
[`como-preparar-um-host.md`](../template/como-preparar-um-host.md) (secção M.1)

## Decisão

Opção **(a)** da secção M.1: aceitar, para a beta, que `env/.host.env` (com o
`HOST_TOKEN`) e o runtime `sincronizar@` corram com o mesmo UID
`assistente`. Registo fiel da aprovação, dada na sessão de 2026-09-29:

> aceitar para a beta que `.host.env` e o runtime `sincronizar@` partilhem o
> UID `assistente`.
> Âmbito: beta apenas; risco residual conhecido e aceite; separar UIDs fica
> como hardening pós-beta, salvo nova evidência que o torne blocker.

## Risco residual aceite

O boundary está descrito na secção M.1 do runbook: o ficheiro é 600 e do
`assistente`, e o `provisionador.service`, o `sincronizar@.service` e as units
da Fase 2 correm todos como `assistente`. Qualquer processo de runtime de uma
loja consegue abrir o `env/.host.env` (e o env de outra loja). O que separa os
segredos é disciplina de código (`ENV_FILE`, `carregar_config_host`), não o
SO. Um runtime comprometido, ou com um bug de leitura de ficheiros, obtém o
`HOST_TOKEN`, que reclama jobs do pool e recebe os `AGENT_TOKEN` das lojas
novas.

O `WARN seg01` do `verificar_host.py pre` continua a aparecer enquanto isto
valer; é o aviso esperado, e não bloqueia o preflight.

## O que fica para depois

Separar o acesso ao segredo do host (opção **(b)**: UID próprio para o
provisionador, ou credencial entregue ao serviço pelo systemd) é hardening
pós-beta, **não bloqueante**, a menos que apareça evidência nova que o torne
blocker. Não está desenhado nem aprovado aqui.
