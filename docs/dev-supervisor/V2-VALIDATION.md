---
type: validation
project: MRA Dev Supervisor
scope: V2 (uma tarefa, um comando)
status: fechada sem o --limpar (opção B, decisão do João de 2026-10-06); dogfood da V2 a seguir
updated: 2026-10-06
---

# MRA Dev Supervisor — validação da V2

A V2 dá a uma tarefa normal um comando só ([roadmap](ROADMAP.md), fase V2),
sobre a V1 ([registo da V1](V1-VALIDATION.md)) e o seu
[dogfood](DOGFOOD.md). As escritas Git do próprio Supervisor foram aprovadas
à entrada da fase ([decisão de 2026-10-05](../decisoes/2026-10-05-dev-supervisor-v2-escritas-git.md)).
Este registo junta os factos verificados antes do merge local em `main`. A
saída da fase pede ainda 10 tarefas reais com ICT mediana 0: é o dogfood da
V2, que se regista no [DOGFOOD.md](DOGFOOD.md).

## O que entrou

- **Os comandos.** `-Criar` (o texto ou um ficheiro, a classe, a base e o
  `-Complexa`), `-Estado`, `-Retomar` e `-Cancelar`; o `--anotar` fecha a
  tarefa. A limpeza de uma tarefa fechada é manual (abaixo).
- **A tarefa.** O Supervisor cria a branch `sup/<id>` e uma worktree
  dedicada a partir de uma base explícita, corre lá a V1 e decide o estado
  (CREATED, IMPLEMENTING, READY, WAITING_HUMAN, BLOCKED, INTERRUPTED, FAILED,
  CANCELLED, INTEGRATED, REJECTED). A tarefa nasce de uma vez (uma pasta
  provisória e um rename), e corre uma de cada vez, com um trinco global.
- **O wrapper.** A linha de comando do Python só leva interruptores fixos;
  os valores (a tarefa, os ids, a base) vão pelo stdin, num objeto JSON.
- **As escritas Git.** Só as da `EscritasGit`, em formas exatas e sem hooks:
  - a branch `sup/*` e a worktree, a partir de um commit;
  - o commit da árvore revista: `commit-tree`, o SHA registado,
    `update-ref --no-deref` com o valor antigo e o `read-tree` do commit;
  - a pedido, a remoção da worktree e da branch de uma tarefa fechada.
- **O commit.** Só depois de um APPROVE, e só da árvore que o Codex reviu,
  fotografada outra vez numa base de objetos isolada. Numa retoma, só o SHA
  que o próprio Supervisor registou se reconhece.
- **O run.** É a cópia do Supervisor da própria worktree, igual linha a
  linha à que o humano lançou, como um filho no Job Object.
- **A retoma.** Cada passo do run deixa um checkpoint, escrito de uma vez, com
  o id da tarefa. A tarefa retoma-se do seu último run com checkpoint, e o
  que esse run registou manda:
  - um passo interrompido retoma-se uma vez por ronda, e conta para o
    orçamento;
  - um passo do Claude só se repete depois de o stream cortado passar a
    auditoria do perfil e a do protocolo;
  - uma decisão nunca leva outro run por cima, mesmo que o processo tenha
    morrido antes de a ver, e só a da quota se retoma;
  - um run de outra tarefa na mesma worktree nunca decide por ela.
- **A limpeza.** Não entrou: nenhuma forma da `EscritasGit` apaga nada
  (um teste estrutural garante-o). O `--limpar` ficou em
  `feat/dev-supervisor-v2-limpar` (ver as reviews).
- **O fecho.** `--anotar integrado` só fecha uma tarefa READY cujo commit
  revisto já está em `main`, com o trinco global.

## Reviews

| Ronda | Modelo / esforço | Veredito | Findings |
|---|---|---|---|
| r1 | GPT-6 Sol / high (sessão `01a10e49-ce86-7ab1-ad30-d9c0b252f3f3`) | NOT READY | 1 BLOCKER, 3 HIGH e 3 MEDIUM, fechados em `b42151c`: (1) o `update-ref` seguia uma ref simbólica `sup/<id>` → `main`; (2) a fotografia de confirmação escrevia na base de objetos partilhada; (3) o run corria a cópia do Supervisor de qualquer base; (4) a auditoria do stream cortado ignorava o protocolo; (5) uma decisão humana imposta antes do crash perdia-se; (6) um commit feito antes do READY ficava por reconciliar; (7) a retoma contava mal as tentativas do Codex |
| r2 | GPT-6 Sol / high (sessão `01a10e5a-4ba7-7f72-9e4b-73ee9c623c74`) | NOT READY | 1, 2, 3 e 7 da r1 FECHADOS. 3 HIGH, 2 MEDIUM e 1 LOW, fechados em `bad85c9`: (1) um stream sem init saltava a auditoria do protocolo; (2) a reconciliação aceitava um commit sem um run APPROVE; (3) com a worktree limpa, a retoma corria um run novo por cima de uma decisão; (4) o índice na base depois de um crash no commit; (5) uma retoma morta antes do checkpoint escondia o run que retomava; (6) `--anotar integrado` a partir de BLOCKED |
| r3 | GPT-6 Sol / high (sessão `01a10e89-65e3-7fd2-b31e-451378402740`) | NOT READY | 5 dos 6 da r2 FECHADOS; o 2 (a prova do commit) ABERTO. 2 HIGH e 3 MEDIUM, fechados em `70fea4e` e `71ca29e`: (1) o wrapper punha o id e a base no argv do Python; (2) o commit reconhecia-se pela mensagem, sem o SHA criado; (3) um run de outra tarefa podia decidir pela tarefa; (4) a criação da tarefa não era atómica; (5) o `--limpar` não via os ignorados |
| r4 | GPT-6 Sol / high (sessão `01a10eb7-4d93-7653-8ae6-52f1be6d99fe`) | NOT READY | 4 dos 5 da r3 FECHADOS (o commit e a identidade do run também); a limpeza ABERTA. 3 HIGH, 1 MEDIUM e 1 LOW, fechados em `87e4be7` com construções que fecham a classe: (1) a base ia para o argv do git antes da porta dos nomes; (2) e (3) a limpeza ainda podia apagar ignorados alheios (um registo no fim do run, o `status` sem `-z`, o `__pycache__`); (4) o `--anotar` sem o trinco global; (5) o `-Complexa` não chegava ao run |
| r5 | GPT-6 Sol / high (sessão `01a10eca-c981-7372-aaf9-b322dea71f60`) | NOT READY | os 5 da r4 FECHADOS; nada fora do `--limpar`. 3 HIGH nele: (1) os ignorados guardados no registo sem passar pela fronteira; (2) a branch de uma tarefa fechada apagada com `-D` sem conferir a ponta; (3) a janela entre o `status` e o `worktree remove --force`. Pela regra fixada antes da r5, a decisão foi do João (06/10, opção A): corrigir e rever só esse diff. Corrigidos em `3656568`: os guardados numa pasta irmã da worktree; a branch só com a ponta no commit registado ou na base; o `remove` sem `--force` |
| r6 | GPT-6 Sol / medium (sessão `01a11089-a851-7152-9022-9d68ac505c4b`), só o diff do `--limpar` | NOT READY | o 1 da r5 FECHADO; 2 HIGH, as duas janelas de concorrência que restam: a ponta da branch lida antes do `-D` (um commit alheio entretanto perdia a ref); um ficheiro ignorado criado depois de os guardados saírem (o `status` do git não o vê, e o `remove` apaga-o). Pela decisão do João, a r6 sem READY leva à opção B: a V2 entra sem o `--limpar`, em `821376a`; o trabalho fica em `feat/dev-supervisor-v2-limpar` @ `3656568` |

O routing foi Sol em `high` em todas as rondas: é a superfície de maior
risco da ferramenta até aqui (as primeiras escritas Git do Supervisor e a
retoma). Cada correção levou testes regressivos, que falhavam no HEAD
anterior. Duas classes voltaram em forma nova de uma ronda para a seguinte
(os valores do humano no argv de um filho; a limpeza dos ignorados) e
fecharam-se com construções, não com remendos: a porta dos nomes à entrada,
e um `--limpar` que nunca apaga um ignorado. A r5 foi fixada à partida como
a última da fase; a r6 foi a decisão do João, só sobre o `--limpar`, com a
opção B como saída. As duas janelas que a r6 aponta fecham-se com formas
novas (`update-ref -d` com o valor antigo; a worktree renomeada antes de
sair), e isso é trabalho à parte, com a sua review.

## Fecho

- **HEAD validado:** `821376a` em `feat/dev-supervisor-v2` (o registo em
  `4c9dadf`), integrado em `main` neste merge local (`--no-ff`).
- **Testes:** 348 testes da ferramenta OK com `-X dev -W error`;
  `git diff --check` limpo; os 135 testes das skills `mra-*` OK em `main`.
- **Smoke real:** 15/15 pelo wrapper no HEAD final
  (`20261006T094051Z-smoke-feat-dev-supervisor-v2`); claude 2.1.291, codex 0.159.3.
- **E2E real:** `V2-E2E-8` pelo wrapper no HEAD final, APPROVE numa ronda
  em 2m25s, READY com o commit `4f31ca8` (a árvore revista, a mensagem sem
  CR); rejeitada com `--anotar` e limpa à mão (opção B). Antes dela, mais
  sete E2E reais ao longo das rondas, todos READY.
- **Morte e retoma reais:**
  - `V2-RETOMA-2`, morto a meio do Claude (checkpoint IMPLEMENTING, a
    worktree ainda limpa): a retoma repetiu o passo a continuar a sessão e
    chegou a READY (`6753ad6`), com 2 invocações do Claude e 1 do Codex;
  - `V2-RETOMA-3`, morto a meio da review (o `codex.exe` vivo): a retoma
    começou nos testes, sem o Claude, e chegou a READY (`4032f34`), com a
    review morta contada (2 invocações do Codex).

  Nos dois, só as raízes morreram por pid; os filhos e os agentes morreram
  pelo Job Object, e os trincos órfãos saíram sozinhos. Journal: CREATED →
  IMPLEMENTING → INTERRUPTED → IMPLEMENTING → READY.
- **Testes de morte em cada estado:** CREATED antes da worktree, PREPARING,
  IMPLEMENTING, TESTING, REVIEWING, REVISING, a decisão por registar, a
  janela do commit (entre o `update-ref` e o `read-tree`, e antes do READY),
  a retoma morta antes do checkpoint e a criação da tarefa a meio.
- **Limpezas manuais:** todas, por decisão (opção B): a V2 não apaga
  worktrees nem branches. O critério de saída «0 limpezas manuais» fica por
  cumprir até um `--limpar` revisto entrar; conta-se no dogfood como uma
  intervenção por tarefa.
- **Evidência:** smokes, E2E e testes de morte em
  `<git-common-dir>/dev-supervisor/v2-validacao/`.
- **Dívida aceite:**
  - a branch é `sup/<id>`, sem o slug do roadmap: o id faz esse papel;
  - o relatório do run filho ainda diz «Nada foi commitado», mesmo quando o
    orquestrador commita depois;
  - as anotações concorrentes no ledger não são atómicas (uma tarefa de
    cada vez torna-o raro).
- **Sem push, sem PR remoto, sem deploy.**
