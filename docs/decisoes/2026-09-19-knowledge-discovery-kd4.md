---
title: Knowledge Discovery V1 — KD-4, extração estruturada com modelo
type: decision
status: accepted
tags:
  - knowledge
  - descoberta
  - extracao
---

# Knowledge Discovery V1 — KD-4: extração estruturada

**Data:** 2026-09-19
**Estado:** aceite
**Aprovado por:** responsável do projeto — plano aprovado na sessão de
planeamento de 2026-09-18; as cinco correções abaixo são condição da
aprovação registada em 2026-09-19
**Âmbito:** pacote `descoberta/` (recolha, extração, agregação), esquema v3 da
`descoberta.db`, `criar_loja.py --descobrir`, adaptador `ia/anthropic.py`

## Contexto

A KD-1 entregou a fundação de candidatos e a revisão humana; a KD-2 a
seleção de páginas e a fronteira de rede; a KD-3 a limpeza de HTML em texto.
A KD-4 é o último passo do fio: ler as páginas escolhidas **com o modelo** e
gravar o resultado como candidatos `a_rever` com evidência auditável.

## Decisões do plano (2026-09-18)

1. **Esquema v3 da `descoberta.db`**: duas tabelas novas — `corridas` (os
   metadados e contadores de uma execução de extração) e `evidencias` (uma
   linha por observação que sustenta um candidato, com URL, sha256,
   `obtido_em` e excerto). Migração 2→3 incluída.
2. **QUESTION_FOR_MERCHANT por template**: as perguntas ao lojista nascem do
   texto `Campo.pergunta` do catálogo da admissão — nunca de texto gerado
   pelo modelo. A agregação decide *se existe* lacuna; o catálogo decide
   *como se pergunta*.
3. **A recolha faz parte da KD-4**: `descoberta/recolha.py` converte a
   seleção em documentos e falhas, com cache de busca partilhada para não
   repetir a seleção.
4. **O modelo da extração é o da loja**: reutiliza `cfg.fornecedor_ia` /
   `cfg.modelo`; não há configuração de modelo paralela para a descoberta.

## Correções obrigatórias da aprovação (2026-09-19)

1. **Metering sem ledger paralelo.** As corridas guardam exatamente as
   quatro colunas disjuntas do protocolo `Modelo`: `input_tokens`,
   `output_tokens`, `cache_write_tokens`, `cache_read_tokens`. Nenhum cálculo
   ou ledger de custo paralelo ao registo de consumo existente
   (`nucleo/registo.py`, ferramenta `descoberta.extrair`). O consumo das
   chamadas **falhadas** também se grava — saíram da conta na mesma.
2. **Unidade de chamada.** Nunca duas páginas no mesmo prompt; uma página
   normal = uma chamada; se uma página precisar de chunking, cada pedaço
   pode originar uma chamada e todos os pedaços mantêm URL/hash/proveniência
   da mesma página (`parte`/`partes` no `Achado`).
3. **Documento vazio é falha conservadora.** Uma página sem texto utilizável
   falha com motivo `documento_vazio`, conta em `paginas_falhadas`, impede a
   corrida de ficar completa e, por consequência, impede perguntas ao
   lojista. Nunca é «processada com 0 achados».
4. **Cobertura de campo determinística.** Não basta o achado declarar
   `campo`: um achado cujo valor obrigatório para o tipo do campo foi
   rejeitado/limpo na validação não cobre o campo e não suprime a pergunta.
   A regra (`agregacao.cobre_campo`): tipo fechado exige `valor` presente;
   `vaga` nunca cobre; tipo textual cobre pela afirmação.
5. **IDs canónicos após dedupe.** `evidencias.candidato_id` e `conflito_com`
   usam sempre o ID realmente persistido (devolvido por `inserir()` ou
   encontrado por `por_dedupe()`), nunca um ID pré-alocado que o
   `ON CONFLICT DO NOTHING` tenha descartado. Coberto por testes de segunda
   corrida e de conflito.

## Decisões de implementação

Tomadas durante a execução, dentro dos limites do plano:

- **`ia/anthropic.py`**: `APITimeoutError` passa a chegar à extração como
  `TimeoutError` (builtin), e `stop_reason == "max_tokens"` marca
  `uso["truncado"] = True`. Os chamadores existentes apanham `Exception` e
  leem só as quatro chaves de tokens, logo a alteração é inócua para eles.
- **Excerto vazio é recusado** (`excerto_vazio`): a cadeia de evidência não
  aceita excertos vazios, logo um achado sem prova literal não é auditável.
- **Tipo uniforme `FACT`**: todo o candidato extraído nasce `FACT`; a
  categoria é a secção do catálogo do campo (quando há campo).
- **Conflitos determinísticos**: mesmo campo + tipo fechado + valores
  normalizados diferentes ⇒ conflito, com `conflito_com` em anel entre os
  candidatos do conjunto; um candidato pré-existente nunca é reescrito — o
  conflito fica registado só na cara nova.

## O que continua a não estar autorizado

Tudo o que a decisão de 2026-09-16 já não autorizava, e ademais: nenhum
candidato nasce aprovado; as perguntas ao lojista só nascem de corrida
**completa** (zero páginas falhadas); o `--descobrir` não corre contra loja
beta convidada sem enforcement de crédito (§3.19 da arquitetura da beta) —
testes locais só com `FORNECEDOR_IA=falso`.

## Verificação

`python -m unittest test_descoberta test_assistente` — 1190 testes OK,
incluindo o fio inteiro do `--descobrir` sem rede nem credenciais, injeção
de prompt e reentrância.
