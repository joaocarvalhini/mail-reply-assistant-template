# M1 — E3 production smoke

**Data:** 2026-09-21
**Branch:** `feat/self-service-foundation`
**Estado:** **M1 VALIDATED em ambiente real**

## Âmbito

Smoke real do vertical slice de M1:

`convite → Cloudflare Access → claim → store + membership owner → wizard Loja → desired config → provisioning job`

## Infraestrutura validada

- `app.mailreplyassistant.com` atrás de Cloudflare Access com One-time PIN;
- APP D1 e INTAKE D1 reais, em jurisdição EU;
- `CREDENTIALS_KEKS` configurado como secret;
- `workers.dev` de produção e Preview URLs desativados.

## Resultados

- Access real + JWT real + `identity()` + Worker + APP D1: OK.
- Claim válido criou exatamente uma store e uma membership `owner`.
- Claim apresentado pela identidade errada foi recusado e não foi consumido.
- Utilizador sem membership recebeu 404 ao tentar abrir loja alheia.
- Wizard pré-preenchido pelo onboarding gravou revisões monotónicas.
- Passo Loja concluído criou exatamente 1 provisioning job `pending`.
- Agent token: apenas hash SHA-256 em `agent_tokens`; payload `provisionar/2` contém `agent_token_envelope`, sem token em claro.
- Stale write entre duas abas devolveu HTTP 409 e não duplicou job/token.
- Replay do claim pela mesma identidade voltou à mesma loja; continuaram 1 loja, 1 owner e 1 job.
- Hostname `workers.dev` não serviu a aplicação.

## E3 / milestones

A metade de E3 necessária a M1 está fechada:

- `app.mailreplyassistant.com` + Access + D1 real: **VALIDADO**.

`agente.mailreplyassistant.com` fica para M2, fora do Access e autenticado por bearer token. Não se cria um hostname vazio apenas para fechar M1.

## Conclusão

**M1 — Account + Store Setup: VALIDATED em ambiente real.**

Próximo milestone: **M2 — Provisioning + Runtime Sync**.

Antes de qualquer provisionamento escrever num host real, mantém-se o gate E4: auditoria do host e de `/opt/assistente`.

Este Work Log não faz merge para `main`.

## Fecho (2026-09-29)

- **M1 E3 CLOSED** em 2026-09-29, sem repetir o smoke acima.
- Decisão aprovada por João Carvalho (2026-09-29, âmbito: critério de fecho de
  M1): `app.*` + Access + APP D1 real fecham M1; `agente.*` passa a gate de M2.
  Canónico: emenda na linha E3 de `docs/decisoes/2026-09-17-beta-self-service-first.md`.
- O risco residual do fragmento `#token` herdado no URL do Access **não foi
  observado** neste smoke.
- Fecho canónico: commit `fab0536`.
