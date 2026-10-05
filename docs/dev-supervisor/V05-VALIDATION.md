---
type: validation
project: MRA Dev Supervisor
scope: V0.5 (ledger dos runs)
status: fechada
updated: 2026-10-05
---

# MRA Dev Supervisor — validação da V0.5

A V0.5 acrescenta o ledger dos runs ([roadmap](ROADMAP.md), fase V0.5) à V0
fechada ([registo da V0](V0-VALIDATION.md)). Este registo junta os factos
verificados antes do merge local em `main`.

## O que entrou

- **O ledger.** Cada run acrescenta uma linha a
  `<git-common-dir>/dev-supervisor/ledger.jsonl`, pela fronteira
  ([modelo de ameaças](THREAT-MODEL.md), §2).
  - Só guarda métricas, nomes e códigos. Um motivo entra pelo código do seu
    início fixo (`CODIGOS_DOS_MOTIVOS`); o texto fica na evidência do run.
  - O id da tarefa e o modelo declarado no stream entram como nomes.
- **Os comandos.** `--ledger` mostra o resumo; `--anotar` regista o desfecho,
  só com os campos do roadmap, sem texto livre.
- **A classe `validacao`.** Os runs que validam o próprio Supervisor, e as
  anotações deles, ficam fora das métricas.
- **A gramática (G10).** Os campos que o ledger lê dos streams têm contrato:
  o modelo, os tokens, o custo de lista e as mensagens de erro.
- **A repetição.** Uma review do Codex sem capacidade repete-se uma vez, e só
  depois de uma falha limpa.
- **O trinco.** Um trinco órfão (de um pid que já não existe) sai com um
  alerta, e o trinco fica aberto durante o run. Se uma falha ao compor a
  linha do ledger acontecer, não muda a decisão do run.

## Reviews

| Ronda | Modelo / esforço | Veredito | Findings |
|---|---|---|---|
| — | autoavaliação contra o roadmap, §11 | — | Antes da r1 (`3427d88`): motivos como códigos, id da tarefa como nome, uma falha do ledger não muda a decisão, trinco aberto durante o run |
| r1 | GPT-6 Sol / high (sessão `01a10d42-1895-79b1-bd03-e41ee2e6da54`) | NOT READY | 4 HIGH, fechados em `de5e82b`; cada teste regressivo falhava em `3427d88`. (1) a nota livre do `--anotar`; (2) o `claude_real` sem forma; (3) o id da tarefa fora da porta dos nomes; (4) a repetição com outros problemas de protocolo na primeira tentativa |
| r2 | GPT-6 Sol / high (sessão `01a10d5f-e4db-7543-94f4-abc0b534db02`) | READY TO MERGE | os quatro HIGH FECHADOS. Um LOW fora do modelo, corrigido em `3170827` com teste: as anotações dos runs de validação ainda entravam nas métricas |

O routing foi Sol em `high`, não em XHigh: uma superfície nova sobre a V0
fechada, de risco médio. A primeira tentativa da r2 falhou com «Selected model
is at capacity» e repetiu-se com o mesmo modelo.

## Fecho

- **HEAD validado:** `3170827` em `feat/dev-supervisor-v05`, integrado em
  `main` neste merge local (`--no-ff`).
- **Testes:** 258 testes da ferramenta OK com `-X dev -W error`, zero avisos,
  nenhum processo órfão, `git diff --check` limpo.
- **Smoke real:** 14/14 (`20261005T185410Z-smoke-feat-dev-supervisor-v05`);
  claude 2.1.289, codex 0.159.3.
- **E2E real:** APPROVE em 2m39s, classe `validacao`
  (`20261005T185451Z-sup-e2e-v05d`), com as refs intactas antes e depois.
- **Ledger real:**
  - `--ledger` e `--anotar` validados no ledger do repositório;
  - `--anotar` recusa uma tarefa inexistente e uma anotação sem desfecho;
  - o resumo conta os 4 runs de validação à parte.
- **Replay:** 30 streams reais do Codex, preservados da validação da V0.
  - 29 íntegros: continuam sem problemas.
  - A falha real por capacidade é a única falha limpa.
- **Evidência:** os 4 smokes e os 4 E2E da validação estão em
  `<git-common-dir>/dev-supervisor/v05-validacao/runs/`, fora das worktrees.
- **Dívida aceite:**
  - Dois runs que acabem no mesmo instante, em worktrees diferentes, podem
    intercalar as suas linhas: no Windows o modo de acrescento não é atómico
    entre processos. O `ler()` salta a linha estragada. Perde-se uma
    métrica, nunca uma decisão.
  - A primeira anotação do ledger real foi escrita antes da r1 e tem um campo
    `nota`, com uma frase do autor da validação e sem dados de clientes.
- **Sem push, sem PR remoto, sem deploy.**
