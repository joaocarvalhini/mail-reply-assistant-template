---
title: Knowledge Discovery / Automated KB Setup V1 — camada paralela de candidatos
type: decision
status: accepted
tags:
  - template
  - onboarding
  - knowledge
---

# Knowledge Discovery / Automated KB Setup V1

**Data:** 2026-09-16
**Estado:** aceite
**Aprovado por:** responsável do projeto, em 2026-09-16

## Decisão

1. A iniciativa **Knowledge Discovery / Automated KB Setup V1** está aprovada.
2. A regra anterior — «não há extração automática» a partir das URLs fornecidas
   pelo lojista — é substituída por: **extração automática assistida pode ser
   usada para gerar candidatos a conhecimento, mas conhecimento descoberto
   nunca fica ativo sem revisão e aprovação humana.**
3. Arquitetura: **Opção A — camada paralela de Knowledge Candidates → revisão
   humana → materialização na KB Markdown atual.** O formato runtime da KB, o
   prompt e a cache permanecem inalterados nesta V1.
4. O desenho continua **provider-agnostic**: a descoberta depende do protocolo
   genérico `Modelo` e não de Anthropic, OpenAI ou outro fornecedor específico.

## Esta aprovação NÃO autoriza

- self-learning;
- publicação automática;
- alteração autónoma da KB;
- aprendizagem automática a partir de respostas históricas;
- aprovação automática de políticas;
- migração da KB atual para um formato estruturado.

## Consequências

- O estado de candidatos (`descoberta.db` ou equivalente) é **estado de
  máquina por loja**, à semelhança do `estado/<loja>/` existente.
- A KB ativa continua em `lojas/<nome>/knowledge/*.md`, inalterada.
- Só candidatos **aprovados por humano** podem ser materializados na KB.
- A materialização continua sujeita a **commit humano**, como qualquer
  alteração à `knowledge/`.
- Lojas atuais não precisam de migração. A loja em produção (Tripat3s) não é
  migrada nem alterada por esta decisão.
- A descoberta a partir de emails históricos é **opt-in por loja**.

## Revisitar quando

- A V1 beta tiver produzido candidatos reais suficientes para medir precisão e
  esforço de revisão;
- Se alguma vez se considerar promover candidatos sem revisão humana — o que
  exigiria uma decisão nova, explícita, que esta não cobre.
