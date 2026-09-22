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
`descoberta.db` (v4 desde o hardening de 2026-09-22 — ver addendum),
`criar_loja.py --descobrir`, adaptador `ia/anthropic.py`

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

## Addendum — hardening pós-review (2026-09-22)

**Origem:** review independente (Codex) ao KD-4, terminado NOT READY TO
MERGE com 10 findings; correção integral pedida pelo responsável do
projeto. Nenhuma decisão aprovada foi revertida — o addendum regista o que
mudou de facto no comportamento, com evidência. Commits `938687a`…`6659eaf`
na branch `feat/knowledge-discovery-v1`.

1. **Esquema v4 da `descoberta.db`.** Coluna `valor` em `candidatos`
   (migração 3→4). Ancora a identidade estruturada do conhecimento fechado:
   a `dedupe_key` passa a derivar de campo + valor + condições + exceções
   normalizados — sem a frase — quando campo e valor estão preenchidos;
   sem valor, fica a fórmula da afirmação. As chaves pré-v4 não mudam.
2. **Completude mais conservadora.** Passam a contar como páginas falhadas:
   a seleção falhada (homepage ilegível/proibida) e cada página indicada
   pelo lojista recusada pela fronteira ou pelo robots; o truncamento de um
   bloco (`documento_grande`) e a recusa estrutural `excerto_vazio` — ambos
   com achados parciais e uso preservados. Exclusões deliberadas (sem
   relevância, fora do domínio, cap) continuam a não ser falhas.
3. **Validação estrutural completa da saída do modelo**, em Python:
   propriedades de topo desconhecidas recusam a saída; todos os tipos
   fechados (escolha, escala, sim_nao, inteiro, moeda) são validados contra
   o catálogo; um valor inválido é limpo — nunca cobre campo, nunca gera
   conflito válido, nunca suprime pergunta.
4. **Identidade condicional na agregação.** Agrupamento e conflitos fecham
   por (valor, condições, exceções): duas regras com o mesmo valor e
   condições diferentes não se fundem nem se contradizem. A escrita do
   conjunto (candidatos, conflitos, evidências) é uma única transação, com
   `conflito_com` marcado só depois de todos os ids canónicos persistidos.
5. **Guarda billable efetiva (§3.19).** O que a decisão já não autorizava
   passou a estar imposto no código: com fornecedor fora dos dublês, o
   `--descobrir` recusa antes de qualquer chamada; `FORNECEDOR_IA=falso`
   continua disponível. Metering: todas as tentativas contam chamada,
   `.uso` conhecido sobrevive a exceções, e o destino canónico de consumo é
   aberto antes da primeira chamada.
6. **Sementes explícitas com tópicos.** Páginas indicadas e homepage
   derivam tópicos do caminho do URL; a mesma URL com várias origens entra
   uma vez, com metadados fundidos deterministicamente — é dos tópicos que
   sai a fatia do catálogo no prompt.
7. **Bootstrap real.** `--descobrir` arranca do estado produzido pelo
   `--nova` (sem `loja.toml`): configuração mínima do ambiente e da pasta
   de estado, sem Graph/Shopify/Mailbox, regime «ensaio» por omissão.

**Verificação do addendum:** `python -m unittest test_descoberta
test_assistente` — 1232 testes OK (os 1190 anteriores, com dois testes de
comportamento reescritos para o contrato corrigido, mais 42 de regressão
dos findings).

## Addendum — hardening final pós-review (2026-09-22, ronda 2)

**Origem:** segundo review independente (Claude) ao HEAD `87daf32`, que
confirmou os 11 findings anteriores como corrigidos e o contrato KD-4
intacto, e abriu 1 MEDIUM e 2 LOW novos. Correção integral pedida pelo
responsável do projeto; nenhuma decisão aprovada foi revertida e nenhuma
fronteira de rede ou de fornecedor mudou.

1. **Bootstrap sem herança do ambiente global.** No ramo sem `loja.toml`,
   o `--descobrir` deixou de ler `REGIME` e `DB_FILE` do ambiente: uma
   loja sem estrutura operacional nasce sempre em «ensaio» e grava o
   consumo na `assistente.db` canónica do seu próprio estado -- um `.env`
   global partilhado não a pode fazer nascer em produção nem escrever o
   consumo dela na base de outra loja. O caminho normal (com `loja.toml`)
   continua a ler a configuração própria da loja, incluindo `REGIME` e
   `DB_FILE` do ambiente dessa instalação.
2. **Preflight de metering depois da seleção.** A `assistente.db` deixa de
   ser criada quando a seleção não escolhe página nenhuma (site em baixo,
   typo): o preflight corre depois dessa guarda e continua
   obrigatoriamente antes da primeira chamada ao modelo, e o consumo
   continua a gravar-se em `finally` mesmo com a agregação a falhar.
3. **Inteiro canonicalizado.** O tipo «inteiro» aceita apenas ASCII
   (`-?[0-9]+`) e grava a forma canónica (`str(int(...))`): «30» e «030»
   são o mesmo candidato, sem conflito falso e sem ressuscitar uma
   rejeição humana; dígitos Unicode («٣٠») são limpos como qualquer valor
   fora do domínio. Sem limite novo: um inteiro grande é um inteiro.

**Limite conhecido e deliberado (V1):** condições e exceções continuam a
entrar na identidade como texto normalizado. Duas paráfrases
semanticamente equivalentes das mesmas condições geram candidatos
separados; não há matching semântico na V1, de propósito -- preferimos o
erro conservador (um duplicado visível para revisão humana) à fusão
semântica livre por LLM.

**Verificação desta ronda:** `python -m unittest test_descoberta
test_assistente` (458 + 783 testes) e `python -m unittest test_ativacao
test_onboarding` (157 testes) -- 1398 testes OK, com 9 de regressão
novos.
