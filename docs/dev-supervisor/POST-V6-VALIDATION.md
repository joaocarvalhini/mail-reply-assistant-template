---
type: validation
project: MRA Dev Supervisor
phase: pós-V6 (fecho)
date: 2026-10-07
---

# Pós-V6 — o fecho do Dev Supervisor: `--limpar`, políticas, gates e a remedição

Registo da missão de 2026-10-07 («fechar definitivamente o MRA Dev Supervisor
pós-V6»), executada autonomamente a partir de `main` @ `bec1dee`. Nada foi
enviado, nenhum PR remoto foi aberto, nada chegou a produção; custo adicional
€0 (só subscrições). Tudo local, em `main` por merges `--no-ff`.

## O que entrou

| Prioridade | O que | Onde |
|---|---|---|
| 1 | O `--limpar` de uma tarefa fechada, por construção | `feat/dev-supervisor-limpar` (`4541ca7` … `2ca3622`), merge `28daa62` |
| 2 | As políticas que os dados já suportavam | `feat/dev-supervisor-politicas` (`126e5e7`, `56202c6`), merge `dabcc63` |
| 3 | A classificação dos gates das tarefas complexas | `--anotar` no ledger (12 tarefas); a tabela abaixo |
| 4 | O lote `lote-v4-A` reconciliado | `RUNNING` → `CANCELLED`, com o motivo no registo do lote |
| 5 | A remedição da definição de sucesso (§15) | 16 tarefas reais `POSV6-T01` … `T16`, integradas em `main` (`e6ad340` … `b9b518a`) |

## 1. O `--limpar`

Recuperado da branch antiga só o que era teste e finding; o código é novo, numa
branch a partir de `main`. A forma final (`tools/README.md` §«A limpeza» e
`THREAT-MODEL.md` §11 têm a descrição canónica):

- só tarefas fechadas (INTEGRATED, REJECTED, CANCELLED), sob o trinco da
  tarefa; idempotente (`limpa`, `limpa_em`); uma INTEGRATED exige a ponta em
  `main`; a ponta tem de ser o commit da tarefa ou a base, senão recusa;
- a worktree muda de nome para `<nome>.a-sair` (um rename atómico; em Windows
  não passa com um handle aberto por baixo) e só com esse nome se verifica:
  um ficheiro alterado ou novo recusa e a pasta volta intacta; os ignorados
  mudam-se para uma pasta criada na hora com nome privado, que só no fim
  passa a `.guardados` (ou `.guardados-<hora>`), sem nome em sink nenhum; só o
  bytecode fica;
- a pasta sai pelo Supervisor, nunca por `git worktree remove`: o bytecode,
  depois cada ficheiro do commit conferido com o blob do índice e apagado
  pelo handle que o conferiu (Windows: partilha zero; POSIX: fd e inode), as
  pastas com `rmdir` (não recursivo: o que apareça fica, e a limpeza para),
  o `.git` em último; o git-dir da worktree sai da mesma maneira, tudo
  verificado antes de qualquer `unlink`, a evidência só com a cópia
  arquivada igual byte a byte, o `HEAD` e o `gitdir` em último;
- a branch sai com `update-ref --no-deref -d <ref> <ponta esperada>`: a
  única forma git que apaga (teste estrutural: sem `remove`, `-D`,
  `--force`, `prune`).

### Reviews (GPT-6 Sol, medium, scoped ao `--limpar`)

| Review | Sessão | Resultado |
|---|---|---|
| r1 | `01a11600-c50b-7161-995e-19213ac180f9` | 6 findings (2 BLOCKER, 4 HIGH); NOT READY |
| r2 | `01a11636-d9fd-7812-9ae0-7a5f2fec56f9` | os 6 FECHADOS; 5 novos (1 BLOCKER, 4 HIGH) sobre a construção nova; NOT READY |
| r3 | `01a11666-bfeb-7671-a8dd-dfe346980a33` | 2 FECHADOS, 3 ABERTOS (janelas de concorrência entre a conferência e o apagar); NOT READY |
| r4 | `01a11682-bf3b-7a80-bd1c-e0f68ca92157` | os 3 FECHADOS; sem findings novos; **READY TO MERGE** |

Cada ronda fechou os findings por construção, não por mitigação; o residual
declarado (POSIX: um processo que troque um ficheiro do commit no instante
entre a conferência do inode e o `unlink`, numa pasta cujo nome não conhece)
está no modelo de ameaças como fora do modelo.

### Validação

- 647 testes da ferramenta OK na branch, 650 em `main` depois dos merges
  (`-X dev -W error`, em duas metades); cada finding histórico (r1–r6 da V2,
  r1–r3 daqui) tem a sua regressão na classe `LimparTarefa` (30 testes).
- E2E reais neste repositório: `LIMPAR-E2E-3` (recusas: READY, untracked,
  ponta alheia, worktree trancada; depois a limpeza, que apanhou o caso do
  bytecode ignorado pelo `.gitignore` do commit, fechado na hora),
  `LIMPAR-E2E-4` (uma `.guardados` já existente → `.guardados-<hora>`; o
  git-dir sai; 20 ficheiros de evidência arquivados), `LIMPAR-E2E-5` (448
  ficheiros do commit apagados pelo handle em 2,2 s). Em nenhum um nome ou
  conteúdo de `.env` chegou ao registo ou ao ledger.
- As 16 tarefas da campanha saíram todas pelo `--limpar` sem recusa.

## 2. As políticas (decisões tomadas com os dados, pela opção conservadora)

| Política | Antes | Agora | Evidência | Reverter |
|---|---|---|---|---|
| Context Packs | ligados por omissão | **desligados** (`--com-pacote` liga; infraestrutura inteira) | A/B da V4 −1% vs meta −30%; replays da V6 +10% tokens de entrada; 0 findings de contexto em falta; APPROVE à primeira igual | `--com-pacote` |
| Lotes | `--concorrencia` 2 | **1** (sequencial; 2 a pedido, com a prova de independência) | 1 de 4 lotes com ganho de parede (meta ≥ 5) | `--concorrencia 2` |
| Esforço do Codex | `high` sempre | **pela rota** (trivial `medium`, as outras `high`; explícito manda) | relatório da V6 («esforço proporcional ao risco») | `--esforco-codex high` |
| Planner | seletivo | seletivo (sem mudança) | V5/V6: 0 chamadas fora das rotas que o pedem | — |
| `MAX_REVISOES` | 2 | 2 (sem mudança) | 3 de 5 terceiras rondas convergiram; sem dados para mudar | — |
| Aprovação do plano em rota subida pelos sinais | humana | **sem aprovação** (decisão do João, 2026-10-07, opção (a); merge `1f0e979`): o Planner corre, o plano segue, e o run pára no fim para o humano com o diff na mão (`rota-subida-pelos-sinais`, ou `caminhos-sensiveis`); a rota declarada mantém a aprovação | 6/6 aprovações foram formalidades (ver §3); remedido em §3b | `--rota arquitetura\|seguranca` declarada |

Registo em `ROADMAP.md` §16 e em `tools/README.md`.

## 3. Os gates das tarefas complexas (critério 3 do §15)

As 12 tarefas complexas reais (V5, A/B da V4 e replays da V6; todas de
classe `validacao` ou `replay`, por isso fora da janela do §15), anotadas no
ledger com `--gates-necessarios`/`--gates-desnecessarios`, a partir do
`motivo_humano` de cada run:

| Gate (motivo) | Ocorrências | Classe | Porquê |
|---|---|---|---|
| `caminhos-sensiveis` (V5-T13, V4A-T13, R1-T13, R2-T13) | 4 | **B** genuíno | §8: mudanças a segurança e governação são sempre humanas; o humano decide integrar |
| `codex` HUMAN (V5-T14, R1-T14, R2-T14, R1-T16) | 4 | **B** genuíno | o reviewer encontrou uma divergência entre o texto e o código, ou um risco que pede decisão |
| `limite-de-revisoes` (R2-T16) | 1 | **B** genuíno | não convergência (§8) |
| `plano-por-aprovar` (V5-T13, V5-T16b, R1-T13, R2-T13, R1-T16, R2-T16) | 6 | **A** coordenação | 6/6 planos aprovados tal como vieram, sem alteração nem pergunta: o humano não acrescentou decisão |

Resultado (regime anterior): 9 de 15 gates genuínos (**60%**; meta ≥ 90%,
0 gates de coordenação). A causa única dos 6 gates de coordenação era a
política: numa rota `arquitetura` ou `seguranca` que os sinais subiram (um
caminho sensível no texto), o plano do Planner esperava aprovação humana
antes da implementação. V5-T15 e V5-T17 (rotas `ambigua` e `trivial`) não
tiveram gate nenhum. Nenhum gate foi reclassificado para atingir a meta: o
que está acima é o que o ledger regista.

### 3b. A remedição depois da decisão (a)

A decisão do João (2026-10-07, «Aprovado: opção (a)») entrou em `main`
(`feat/dev-supervisor-plano`, merge `1f0e979`): numa rota subida pelos
sinais o Planner corre, o plano não espera aprovação, e o run pára no fim
para o humano com o diff na mão. Duas reviews GPT-6 Sol scoped: a r1
(`01a1171d-c82c-7621-bf1d-a55bd33a3e58`) deu um HIGH — um risco `critical`
num caminho que `caminhos_sensiveis` não lista chegava a READY sem decisão
humana (§8) — fechado por construção com o gate no fim do run
(`rota-subida-pelos-sinais`); a r2 (`01a11733-1f55-7c43-a005-db658d33c70d`)
READY TO MERGE. 652 testes.

A evidência nova: replays reais (`-Replay`, classe `replay`) dos três
originais complexos, no regime final, nesta máquina:

| Replay | Rota | Planner | Aprovação do plano | Gate no fim | Classe |
|---|---|---|---|---|---|
| R3-T13 | seguranca (subida: risco crítico) | PLAN_READY | não | `caminhos-sensiveis` (`propriedades.json` tocado) | B genuíno |
| R3-T14 | normal | — | — | `codex` HUMAN (divergência texto/código) | B genuíno |
| R4-T16 | seguranca (subida: risco crítico) | PLAN_READY | não | `rota-subida-pelos-sinais` (e Codex HUMAN) | B genuíno |
| R3-T16 | seguranca (subida) | PLAN_READY | não | — (`erro-interno` transitório do git a seguir ao Planner; não é um gate; repetido como R4-T16) | — |

**3 de 3 gates genuínos (100%), 0 gates de coordenação, 0 aprovações do
plano.** Nos três casos a decisão humana aconteceu uma vez, no fim, com o
diff e a review do Codex na mão. O trabalho dos replays não se integra
(classe `replay`); o diff de cada um está arquivado na evidência do run, e
as worktrees saíram pelo `--limpar` depois de a árvore ser reposta à mão
(o `--limpar` recusou-as, como devia, enquanto tinham trabalho por
commitar).

## 4. A remedição (16 tarefas reais, regime final)

Tarefas normais de classe `teste` — testes `unittest` que documentam o
comportamento atual de módulos sem teste dedicado — criadas com `--criar`
a partir de `main` depois dos dois merges, uma de cada vez; a intervenção
humana foi o texto da tarefa e uma decisão final (merge `--no-ff`, `--anotar
integrado`, `--limpar`), e nada a meio.

| tarefa | módulo | decisão | rondas Codex | duração | custo de lista (USD) |
|---|---|---|---|---|---|
| POSV6-T01 | `nucleo/ficheiros.py` | APPROVE | 1 | 3m55s | 0.23 |
| POSV6-T02 | `nucleo/anexos.py` | APPROVE | 1 | 3m00s | 0.18 |
| POSV6-T03 | `nucleo/agente_http.py` | APPROVE | 2 | 5m27s | 0.20 |
| POSV6-T04 | `descoberta/revisao.py` | APPROVE | 1 | 3m08s | 0.18 |
| POSV6-T05 | `verificar_kb.py` | APPROVE | 2 | 5m14s | 0.17 |
| POSV6-T06 | `nucleo/http.py` | APPROVE | 1 | 2m51s | 0.09 |
| POSV6-T07 | `nucleo/custo.py` | APPROVE | 2 | 4m25s | 0.13 |
| POSV6-T08 | `nucleo/pausa.py` | APPROVE | 1 | 3m16s | 0.15 |
| POSV6-T09 | `nucleo/taxonomia.py` | APPROVE | 1 | 2m40s | 0.09 |
| POSV6-T10 | `nucleo/texto.py` | APPROVE | 2 | 5m27s | 0.26 |
| POSV6-T11 | `nucleo/uri_sqlite.py` | APPROVE | 1 | 4m39s | 0.25 |
| POSV6-T12 | `ia/falso.py` | APPROVE | 1 | 4m52s | 0.28 |
| POSV6-T13 | `descoberta/recolha.py` | APPROVE | 1 | 3m32s | 0.19 |
| POSV6-T14 | `comercio/falsa.py` | APPROVE | 1 | 3m06s | 0.15 |
| POSV6-T15 | `nucleo/modelo.py` | APPROVE | 1 | 4m09s | 0.25 |
| POSV6-T16 | `admissao/guardas.py` | APPROVE | 2 | 7m06s | 0.39 |

16 de 16 READY e integradas; 0 intervenções de coordenação; 0 HUMAN; 0
retomas; 0 paradas por quota; duração mediana 4,0 min (67 min no total);
rondas do Codex 1,31 em média (11 de 16 numa ronda); custo de lista do
Claude 3,19 USD (subscrição; sem custo extra). Os 16 ficheiros de teste
passam juntos (691 testes) e a suite da CI continua verde (1491 testes).
As primeiras 10 tarefas deixavam a janela do §15 (20 entregues) com 5
tarefas do regime anterior (75%): a amostra alargou-se a 16, como a missão
previa para o caso ambíguo, para a janela ficar inteira no regime final.

## Definição de sucesso (§15), últimas 20 tarefas entregues (`--relatorio`, 2026-10-07)

| # | Critério | Antes (V6, 17 entregues) | Agora (20 entregues) | Meta | Estado |
|---|---|---|---|---|---|
| 1 | Tarefas normais com 0 intervenções; ICT mediana | 29%; 1 | **100% (20/20); 0** (média 0,0) | ≥ 80%; 0 | cumprido |
| 2 | Transporte manual entre agentes | 0 | 0 (o Supervisor transporta tudo desde a V1) | 0 | cumprido |
| 3 | Gates das tarefas complexas genuínos | por medir | na janela: sem tarefas complexas (—); regime anterior (12 complexas): 60%; **regime final (3 replays reais, §3b): 100%, 0 de coordenação** | ≥ 90%; 0 | cumprido na evidência do regime final |
| 4 | Tempo humano ativo por tarefa normal | não medido | não medido no ledger (sem campo); na campanha, o texto e um comando de fecho por tarefa | ≤ 10 min; −70% | não medido |
| 5 | Regressões escapadas; APPROVE à primeira | 0; 58% | 0; **70%** (14/20; 56% em todas as medidas) | ≤ baseline; ≥ baseline | cumprido |
| 6 | Custo extra; paradas por quota | €0; 0% | €0; 0 de 20 | €0; ≤ 5% | cumprido |
| 7 | Recuperação | — | 0 interrupções na janela (as retomas provam-se nos testes) | 100% | sem caso na janela |
| 8 | Violações de invariantes | 0 | 0 (quatro reviews do `--limpar`; modelo de ameaças atualizado) | 0 | cumprido |

**Veredito: CORE OBJECTIVE ACHIEVED.** Os critérios 1, 2, 3, 5, 6 e 8
estão cumpridos no regime final (o 3 na evidência dos replays, porque a
janela do §15 não tem tarefas complexas); o 7 não teve caso na janela e
prova-se nos testes de retoma; o 4 continua sem medida no ledger (gap
pós-fecho, aceite pelo João).

## A decisão (tomada)

- **Métrica:** critério 3 do §15 — gates das tarefas complexas genuínos.
- **Meta:** ≥ 90% e 0 gates de coordenação. **Medido:** 60% (9 de 15), 6 de
  coordenação, todos do mesmo tipo.
- **Causa:** `plano-por-aprovar` numa rota `arquitetura`/`seguranca` subida
  pelos sinais (não declarada pelo humano): 6/6 aprovados tal como vieram.
- **Opção recomendada (a):** numa rota subida pelos sinais, o Planner corre
  mas o plano não espera aprovação; a aprovação mantém-se quando o humano
  declara a rota (`--rota arquitetura|seguranca`); os gates genuínos ficam
  (o caminho sensível pára antes da integração; um HUMAN do Codex; o limite
  de revisões; a decisão final é sempre humana). Custo: uma alteração
  pequena em `rota_da_tarefa` e no passo do plano (já escrita e testada
  nesta missão, e revertida por ser uma decisão humana), duas regressões,
  uma review scoped. Benefício: na evidência atual, 9 de 9 gates genuínos; o
  critério 3 cumpre-se; o Planner continua a planear as tarefas sensíveis.
  Risco: um plano com tradeoffs reais numa rota subida pelos sinais passa à
  implementação sem leitura humana prévia — mitigado pelos gates que ficam.
- **Opção (b):** manter a aprovação; o critério 3 fica por cumprir por
  política, ou o §15 passa a contar a aprovação do plano como gate
  necessário por definição (o que a evidência de 6/6 formalidades não
  suporta).
- **Decisão:** (a), João Carvalho, 2026-10-07 («Aprovado: opção (a). Nas
  rotas subidas pelos sinais, o Planner continua a correr, mas o plano não
  fica à espera de aprovação humana antes da implementação. Mantém todos os
  restantes gates genuínos já definidos […] Não alargar o scope.»). Aplicada
  e remedida em §3b.

## Dívidas e gaps pós-fecho (aceites pelo João, 2026-10-07: não bloqueiam o fecho)

- As pastas `MRA-sup-<id>.guardados*` ao lado das worktrees (22, dos E2E e da
  campanha): quase só o estado que as evals escrevem dentro da worktree
  (`estado/exemplo/loja.txt`, `estado/prova/loja.txt`) e, nos E2E, um `.env`
  de teste. O `--limpar` guarda-os por desenho (nunca decide o que é
  descartável); apagar é do humano (`Remove-Item -Recurse`), ou decide-se
  que o estado das evals é descartável como o bytecode.
- `VERSOES_VALIDADAS["claude"]` fica em 2.1.291 (o CLI instalado é 2.1.292;
  o smoke na branch e as 16 tarefas reais correram com ele sem problema).
- O smoke não corre em `main` (branch protegida): a validação do merge foram
  os 650 testes, as quatro suites das skills, a suite da CI e as 16 tarefas
  reais.
- O critério 4 (tempo humano ativo) continua sem campo no ledger.
- Um `ErroGit` transitório («not a git repository: …/worktrees/<nome>»)
  logo a seguir a um passo do Claude, visto três vezes (um E2E do
  `--limpar`, um teste em repositório temporário, o replay R3-T16); o run
  acaba em HUMAN `erro-interno`, nada se perde, a repetição passa. Causa
  por apurar.

## Fecho

- **HEAD validado:** `1f0e979` e os docs seguintes (main), `git status` limpo.
- **Testes:** 652 da ferramenta (`-X dev -W error`, duas metades); skills
  `mra-*` 4 suites OK; CI python 1491 OK; os 16 testes novos 691 OK.
- **Evidência:** as tarefas `POSV6-*`, `LIMPAR-E2E-*`, `R3-*` e `R4-T16` em
  `<git-common-dir>/dev-supervisor/tarefas/` (runs arquivados pelo próprio
  `--limpar`), o ledger, os relatórios em `dev-supervisor/relatorios/`.
- **Processos órfãos:** nenhum (sem trincos, sem worktrees `MRA-sup-*`, sem
  branches `sup/*`).
- **Sem push, sem PR remoto, sem deploy; €0.**
