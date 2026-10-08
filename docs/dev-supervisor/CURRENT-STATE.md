---
type: status
project: MRA Dev Supervisor
updated: 2026-10-07
---

# MRA Dev Supervisor — estado atual

Ponto de retoma entre sessões. A missão de fecho pós-V6 (diretiva do João de
2026-10-07) terminou; o que resta é uma decisão do João. As fontes:

- os factos da validação: os registos da [V0](V0-VALIDATION.md), da
  [V0.5](V05-VALIDATION.md), da [V1](V1-VALIDATION.md), da
  [V2](V2-VALIDATION.md), da [V2.5](V25-VALIDATION.md), da
  [V3](V3-VALIDATION.md), da [V4](V4-VALIDATION.md), da
  [V5](V5-VALIDATION.md), da [V6](V6-VALIDATION.md) e do
  [fecho pós-V6](POST-V6-VALIDATION.md), e o [dogfood](DOGFOOD.md);
- as fases: o [roadmap](ROADMAP.md);
- as garantias: o [modelo de ameaças](THREAT-MODEL.md).

## Estado: CORE OBJECTIVE ACHIEVED — V0 → V6 e o fecho pós-V6 em `main`

O `--limpar` de uma tarefa fechada está em `main` (merge `28daa62`), por
construção e com quatro reviews GPT-6 Sol scoped (READY na r4); as
políticas pós-V6 também (merge `dabcc63`): Context Packs desligados por
omissão, lotes sequenciais por omissão, esforço do Codex pela rota, Planner
seletivo e `MAX_REVISOES` sem mudança. Os gates das 12 tarefas complexas
reais estão classificados no ledger (9 genuínos, 6 de coordenação, todos a
aprovação do plano numa rota subida pelos sinais). A definição de sucesso
(§15) foi remedida com 16 tarefas reais no regime final, integradas em
`main` (`e6ad340` … `b9b518a`): **tarefas normais com 0 intervenções 100%
(20/20), ICT mediana 0, APPROVE à primeira 70%, 0 regressões, 0 paradas por
quota, €0**. A decisão do João (2026-10-07, opção (a)) tirou a aprovação do
plano numa rota subida pelos sinais (merge `1f0e979`; o run pára no fim
para o humano, com o diff na mão) e o critério 3 foi remedido com três
replays reais: **3 de 3 gates genuínos, 0 de coordenação**. O critério 4
(tempo humano ativo) continua sem medida no ledger (gap aceite). O
[registo](POST-V6-VALIDATION.md) tem os números, as reviews e a decisão.
**O desenvolvimento do Dev Supervisor pára aqui; o objetivo passa a ser usar
o Supervisor para desenvolver o MRA principal.**

## Branches locais (nada foi enviado)

| Branch | O que é |
|---|---|
| `main` | V0 … V6, o fecho pós-V6 (`--limpar`, políticas), os dogfoods, a campanha `POSV6-*` e a camada de skills `mra-*` |
| `feat/dev-supervisor-limpar`, `feat/dev-supervisor-politicas`, `feat/dev-supervisor-plano` | as branches do fecho, já em `main` (ficam como evidência das reviews) |
| `v4-ab-base`, `v5-dogfood-base` | as bases descartáveis do A/B da V4 e do dogfood da V5; nunca se integram |
| `feat/dev-supervisor-v2-limpar` | o `--limpar` antigo (seis reviews na V2); substituído pelo novo, não se integra |

## Como usar o Supervisor a partir daqui

1. `.\tools\dev-supervisor.ps1 -Criar "<tarefa>" -IdTarefa T<n> -Classe <classe>`
   a partir deste checkout (`main-integration`), uma tarefa de cada vez; o
   run leva-a a READY (ou pára em HUMAN com o motivo).
2. A decisão final é tua: `git merge --no-ff sup/T<n>` (ou rejeitar), depois
   `-Anotar T<n> -Desfecho integrado|rejeitado -Intervencoes <n>` e
   `-Limpar T<n>` (a worktree e a branch saem sem perder nada; o que a
   limpeza recusar fica para ti, e a pasta `.guardados` quando existe).
3. `-Relatorio` mede a definição de sucesso (§15) sobre as últimas 20
   tarefas entregues; `-Replay` repete uma tarefa noutra configuração.
4. Rotas `arquitetura`/`seguranca`: declaradas por ti (`-Rota`), o Planner
   corre e o plano espera `-Responder … APROVADO`; subidas pelos sinais, o
   Planner corre, o plano segue e o run pára no fim com o diff na mão
   (`rota-subida-pelos-sinais`); um caminho sensível tocado pára sempre
   antes da integração.

## Próxima ação

Nenhuma no Supervisor: o desenvolvimento pára (decisão do João,
2026-10-07). As dívidas e gaps pós-fecho estão no
[registo](POST-V6-VALIDATION.md) (as pastas `.guardados` históricas, a
versão validada do Claude, o tempo humano ativo sem campo, o `ErroGit`
transitório). O próximo objetivo é usar o Supervisor para desenvolver o MRA
principal, pelo fluxo acima.

## Nota operacional

O vigia de memória do Claude Code mata tarefas em background quando a RAM
fica curta. Os runs reais e as suites correm em foreground, uma tarefa de
cada vez (≤ 10 min por comando), ou com
`CLAUDE_CODE_DISABLE_BG_SHELL_PRESSURE_REAP=1` no arranque do Claude Code.
