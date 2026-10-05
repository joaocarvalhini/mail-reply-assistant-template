---
title: Jev (TypeSafe AI) — tecnologia experimental, avaliada só em shadow ou replay
type: decision
status: accepted
tags:
  - ia
  - evals
  - dev-supervisor
---

# Jev (TypeSafe AI): só em shadow ou replay, até os evals o justificarem

**Data:** 2026-10-05
**Estado:** aceite
**Aprovado por:** João Carvalho, responsável do projeto, em 2026-10-05, na
resposta à auditoria de contexto C1 do Dev Supervisor (lacuna C1-01: o termo
aparecia nos roadmaps sem definição em nenhuma fonte)
**Âmbito:** o que é o «Jev», e em que condições pode entrar no runtime do MRA
e no Dev Supervisor

## Decisão

O Jev é o TypeSafe AI. No MRA está planeado como tecnologia experimental, a
avaliar em shadow ou replay, primeiro como possível camada de decisão rápida
antes do modelo generativo. Os casos a testar são a classificação e a
triagem, a seleção seletiva da Knowledge Base, a seleção seletiva do contexto
Shopify, o model routing, a confiança e a autonomia, e a deteção de casos
determinísticos que possam evitar chamadas generativas.

Só entra no runtime real se os evals ou os replays demonstrarem uma melhoria
mensurável de qualidade, custo, latência e/ou segurança. Não se adota só por
parecer promissor.

No Dev Supervisor avalia-se apenas mais tarde, na V6 (Optimization), em
shadow ou replay, para routing e classificação, e só se existirem dados
suficientes.

## Excerto fiel

> «Jev = TypeSafe AI. No MRA, está planeado como tecnologia experimental para
> avaliar em shadow/replay, primeiro como possível camada de decisão rápida
> antes do modelo generativo. Casos a testar: classificação/triagem, seleção
> seletiva de Knowledge Base, seleção seletiva de contexto Shopify, model
> routing, confidence/autonomia e deteção de casos determinísticos que possam
> evitar chamadas generativas. Só entra no runtime real se evals/replays
> demonstrarem melhoria mensurável de qualidade, custo, latência e/ou
> segurança. Não adotar apenas por parecer promissor. No Dev Supervisor,
> avaliar apenas mais tarde em V6/Optimization, em shadow/replay, para
> routing/classificação se existirem dados suficientes.»
