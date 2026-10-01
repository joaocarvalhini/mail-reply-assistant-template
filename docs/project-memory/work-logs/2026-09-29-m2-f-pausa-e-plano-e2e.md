# M2-F — pausar/retomar: implementação, L13 no beta-1 e E2E real — 29/09 a 01/10/2026

Nível 3. Registo do M2-F, da atualização única do `beta-1` (L13) e do E2E real.
Não é fonte de verdade: o comportamento está em `nucleo/pausa.py`,
`sincronizar.py`, `app/src/pausa.js` e `app/ui/src/`; o contrato em
`app/CONTRATO-API.md` §«Pausar e retomar»; o que corre num host em
`docs/template/como-preparar-um-host.md` §O; o desenho em
`docs/architecture/BETA-ARCHITECTURE.md` §5.1.

Branch `feat/m2-f-pause-resume` (base `main @ 86d4081`, código final `12f69b1`).
Proveniência: pedidos humanos das sessões de 29/09 a 01/10/2026.

## CONTEXTO

O `beta-1` passou o GO do M2-D com o runtime do bootstrap (`7bdc652`), sem
`nucleo/pausa.py` nem os executores. Atualizar um host depois do GO é a
lacuna L13 (sem mecanismo suportado). O E2E real do M2-F exigia, por isso,
uma **exceção única** à L13, registada e limitada.

## IMPLEMENTAÇÃO

- Runtime: marca `estado/<slug>/pausada`, executores `pausar`/`retomar` no
  `sincronizar.py`, `situacao/1` com `pausada`; `passagem`, `aquecer`,
  `aprender` e `medir_deriva` saem com 0 enquanto a marca existir.
- Control plane: migration `0006` (`store_runtime_state.pausada INTEGER`,
  nullable, sem default, `CHECK (pausada IN (0,1))`), rotas
  `GET/POST /api/lojas/<id>/comandos`, audit `comando.emitido`/`comando.resultado`.
- UI: bloco «Assistente» na página da loja; «pausada» só pelo que o host
  reportou.
- Artefacto de deploy `deploy/m2-f-beta1-runtime @ 3829e4c`: os 7 ficheiros de
  runtime sobre `7bdc652`, **idênticos** aos de `12f69b1` nesses caminhos;
  nunca se funde (é só o artefacto da L13).

## DECISÕES

- **Exceção L13 para o `beta-1`.** Aprovada por João Carvalho, pedido «GO L13
  beta-1 v5» (01/10/2026): âmbito exclusivo a este host, migration 0006,
  Worker/UI `12f69b1`, runtime `3829e4c350cafefdc173bff91a77acdaf0b0bebd` via
  tar SHA256 `6ddf486908bb03a3afed724ff1675e52583c0180c7dadc97fdf256b13929b41f`
  (7 caminhos) e E2E real pausar/retomar. Não é mecanismo geral nem aprova
  outros hosts.
- **Prova B adiada** (decisão do mesmo pedido): sem `loja.toml`, sem env
  completo e sem units `assistente@` no `beta-1`, nada de fabricar
  configuração.
- **Sem rollback automático depois de servir o Worker M2-F:** só se contém e
  preserva (`96-preservar.ps1`), com decisão humana.

## VALIDAÇÃO

Runbook L13 v5 (fora do Git; SHA256
`6c7919f2ccb716c2ea488138028d5eaf51d709fc96c56bd20d235a036ff976e6`), execução
de 01/10/2026. Antes dela houve **quatro NO-GO pré-ponto** (30/09 a 01/10),
todos corrigidos no procedimento e sem tocar no ponto sem retorno: EOL do tar,
`sha256sum -c` no diretório errado, `sync` do uutils, e `UnitFileState` stale.
O último deixou o host parcialmente quiescido (recuperado com autorização
explícita: só `provisionador.timer` e `sincronizar@loja-aurora-teste.timer`).

No v5 (loja `loja-aurora-teste`, host `beta-1`): preflight, migration 0006
(já aplicada em v4; v5 validou sem reaplicar), Barreira A, ponto sem rollback
marcado **antes** do `wrangler deploy`, Worker M2-F servido (versão
`39eb3242-3ee2-4c05-a7a0-2817e5775565`, deployment
`f3b697fc-c399-4b3f-b4a1-1b91c706f883`; baseline `fb2ad138-49ac-4cd8-b33e-06cd39b435ac`),
runtime M2-F instalado (7 alvos `NEW`), Barreira B, systemd reativado.

E2E real (§9 do runbook), todos PASS:

| Passo | Observado |
|---|---|
| A baseline | tick natural `sincronizar.estado`/`sem_comandos`; `pausada = 0`; 0 comandos abertos; marca `AUSENTE` |
| B–C pausar | clique humano 14:55:06Z; `pending` lido antes do tick; depois `started_at 14:57:02.719Z`, `attempts = 1`, `finished_at 14:57:02.995Z`, `result {"pausada":true}`; audit `comando.emitido` (com ator) e `comando.resultado` |
| D–E | marca `PRESENTE_REGULAR`; journal `sincronizar.confirmado` → `sincronizar.estado`; D1 `pausada = 1`, `situacao_em` 14:57:03Z |
| F UI | «pausado — confirmado pelo servidor da loja» e botão «Retomar o assistente» (reportado pelo humano) |
| G–H retomar | clique humano 15:12:38Z; UI «Pedido de retoma enviado — à espera do servidor da loja»; `succeeded`, `result {"pausada":false}`, audit |
| I–J | marca `AUSENTE`; D1 `pausada = 0` |
| UI final | após atualizar: «O assistente está ativo — confirmado pelo servidor da loja.» e botão «Pausar o assistente» (reportado pelo humano; sem mais cliques) |
| K | tick natural seguinte saudável (`sincronizar.estado`, `projecao=atualizada`, `sincronizar.sem_comandos`), `reportado_em` a avançar, 0 comandos abertos |

Testes finais (worktree da feat): `test_sincronizar` + `PausaDaLoja` 121 OK (2
skips), app 353/353, UI 53/53 + `tsc`, `git diff --check` limpo. Suite maior
(`test_assistente` + `test_projecao_app`, 834): 1 falha,
`SituacaoDaLoja.test_uma_base_mais_antiga_do_que_o_codigo_e_lida_na_mesma`,
**que também falha em `main` @ `bad9f06`**: o teste tem a data fixa
`2026-09-01` e, a 01/10/2026, cai fora da janela de 30 dias da `situacao`.
Não é do M2-F; não foi alterada aqui.

Evidência (fora do Git): `L13-Evidence-Archive/` ao lado das worktrees e, no
host, `/root/m2f-evidencia-*`. Nada disto, nem tars, nem `host-E.txt`, nem
segredos, entra em commits.

## APRENDIZAGENS

Duráveis, já em `como-preparar-um-host.md` §O.1: EOL/CRLF no `git archive`,
diretório corrente do `sha256sum -c`, `sync` do uutils, nomes de template vs
instância no `systemctl show` (systemd 259), enablement por `is-enabled`
(o `show -p UnitFileState` fica stale depois de `--no-reload`), sudo-rs,
migrations idempotentes (estado «já aplicada e validada»).

Processo: o runbook L13 só correu a sério pela primeira vez na execução real;
a bancada simulada tinha mascarado o diretório corrente. Um teste local chegou
a contactar o host real por `ssh` (corrigido com guardas de rede e dito de
imediato). Durante o E2E, uma falha transitória de rede local (`ssh` com
timeout) obrigou a repetir os passos I e K, só de leitura; o host estava
saudável.

## ESTADO FINAL

**IMPLEMENTED / VALIDATED ON BETA-1 / READY TO MERGE.** Migration 0006, Worker/UI
`12f69b1` e runtime `3829e4c` estão no `beta-1`; ponto sem rollback automático
ultrapassado; nada a recuperar.

## PENDENTE REAL

- Prova Linux manual B de bloqueio real de trabalho permanece adiada para a
  primeira loja plenamente configurada.
- L13 geral (atualização de hosts depois do GO) continua aberta; o `beta-1` foi
  exceção única.
- Falha pré-existente de teste dependente de data em `main`
  (`SituacaoDaLoja…lida_na_mesma`).
