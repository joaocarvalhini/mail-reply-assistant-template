---
type: validation
project: MRA Dev Supervisor
phase: V0
status: em validação
updated: 2026-10-05
---

# MRA Dev Supervisor — Validação de fecho da V0

Registo factual da validação da V0 e, quando fechar, baseline do V0.5. O que a
V0 garante, e o que não promete, está no [modelo de ameaças](THREAT-MODEL.md);
as fases e os gates, no [roadmap](ROADMAP.md) canónico.

**Estado: em validação.** O fecho (commit validado, smoke e E2E no HEAD final,
veredito da review independente, merge local em `main`) acrescenta-se a este
registo no próprio merge.

## Critério de fecho

O do roadmap (V0, «Saída») e o do modelo de ameaças (§7): suite da ferramenta
verde; smoke real PASS e E2E real APPROVE no HEAD final, com as versões de
`VERSOES_VALIDADAS`; review Codex independente de `main...HEAD` com o modelo
de ameaças explícito e veredito READY TO MERGE (0 BLOCKER e 0 HIGH dentro do
modelo, nenhum MEDIUM que quebre um invariante central); no máximo duas rondas
de correção depois da refatoração da fronteira de confiança.

## Rondas de review independentes

| Ronda | Data | Veredito | O que trouxe |
|---|---|---|---|
| r1–r3 | 02–04/10 | NOT READY | redação depois de serializar; corpo de chave fora do hunk; Ctrl+C entre o `Popen` e o job |
| r4 | 05/10 | NOT READY | JSON citado num texto; prompt do Codex sem interpretar JSON; `-Tarefa` num temporário; dry-run sem redação; linha inválida no stream do Claude só como alerta |
| — | 05/10 | — | refatoração: fronteira de confiança única (`b985280`) e modelo de ameaças (`cad66cf`) |
| r5 | 05/10 | NOT READY | valores derivados de pedaços em bruto (cauda de stderr, nome de uma falha de teste); última linha curta de uma chave repartida; linhas vazias e tipos desconhecidos aceites nos dois protocolos. Os cinco findings da r4 ficaram fechados (o 1 e o 5 só no caso original) |
| r6 | 05/10 | em curso | ronda 1 de 2 depois da refatoração: derivar só da fonte sanitizada por inteiro; vocabulário fechado nos dois protocolos; unidade de continuação com cara de corpo sai inteira |

A r5 correu duas vezes: a primeira morreu com «Selected model is at
capacity» (transitório, como já tinha acontecido na r4).

## Verificações registadas até aqui

- Os casos novos da fronteira falham contra o redator de `e2303f1`: das 21
  formas de codificação do `FronteiraDeConfianca`, o redator anterior deixava
  passar 16; o da refatoração, nenhuma.
- Todos os streams reais gravados nos smokes e E2E de 02–05/10 (22 do Claude,
  22 do Codex) cumprem os protocolos com vocabulário fechado; o único problema
  é o do run de 05/10 em que o modelo do Codex estava «at capacity»
  (`turn.failed`), já decisão humana antes.
- Os CLIs reais (claude 2.1.289, codex 0.159.3) não emitem linhas vazias no
  stream: tratá-las como inválidas não cria falsos HUMAN.
