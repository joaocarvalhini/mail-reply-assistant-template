---
type: validation
project: MRA Dev Supervisor
scope: V1 (ciclo de revisão)
status: fechada
updated: 2026-10-05
---

# MRA Dev Supervisor — validação da V1

A V1 põe a tarefa em rondas ([roadmap](ROADMAP.md), fase V1), sobre a V0 e a
V0.5 ([registo da V0](V0-VALIDATION.md), [registo da V0.5](V05-VALIDATION.md)).
Este registo junta os factos verificados antes do merge local em `main`.

## O que entrou

- **O ciclo.** Uma tarefa corre em rondas. Cada ronda tem as guardas, os
  testes e a review da V0, sobre o diff da tarefa inteira.
  - Uma falha nova nos testes volta ao Claude sem gastar o Codex.
  - Um REVISE volta ao Claude com os findings, numerados, como dados; o Claude
    responde a cada um (CORRIGIDO ou CONTESTADO).
- **A retoma.** A sessão do Claude retoma-se com `--resume` e as mesmas flags
  restritas. O perfil e o protocolo verificam-se em cada stream, e o smoke
  prova a retoma.
- **Os limites do roadmap.** 2 revisões, 2 correções de testes por ronda,
  6 invocações do Claude, 3 invocações do Codex (as repetições por falta de
  capacidade contam) e 120 min. O orçamento de relógio corta o timeout de
  cada passo.
- **As paragens antecipadas, todas HUMAN:**
  - um P0;
  - o mesmo finding em duas reviews seguidas;
  - um finding contestado que o reviewer mantém;
  - P0/P1 que não descem entre rondas;
  - qualquer limite;
  - uma decisão humana imposta numa ronda, que acaba o run nessa ronda.
- **Os dados entre agentes.** São dados, por construção:
  - o `Redator.prompt` neutraliza os delimitadores de cada parte;
  - cada campo de um molde que receba texto de uma fonte está dentro de um
    bloco (`DadosEntreAgentes`);
  - os alertas do supervisor só levam nomes e contagens.
- **O journal e o ledger.** Cada run tem um journal com os estados do roadmap.
  O ledger leva as rondas, as revisões, as correções de testes e os tokens
  somados; os motivos novos do ciclo têm código no vocabulário fechado.

## Reviews

| Ronda | Modelo / esforço | Veredito | Findings |
|---|---|---|---|
| r1 | GPT-6 Sol / high (sessão `01a10d77-22fd-7d12-a6f0-4dcecd9da751`) | NOT READY | 2 HIGH e 2 MEDIUM, fechados em `2fb83ea`. (1) um HUMAN numa ronda apagava-se numa correção; (2) os títulos dos testes tirados nos alertas do prompt do Codex; (3) o relógio não contava no fim; (4) o smoke retomava uma sessão fora do protocolo |
| r2 | GPT-6 Sol / high (sessão `01a10d87-0883-77c2-b2d3-6455de34eae3`) | NOT READY | os quatro da r1 FECHADOS. 2 HIGH da mesma classe (texto de uma fonte fora de um bloco de dados, ou a fechá-lo, no prompt do Codex) e 2 MEDIUM (três invocações do Codex excedidas com as repetições; o relógio entre rondas). Fechados em `94102db`; a classe, por construção |
| r3 | GPT-6 Sol / high (sessão `01a10d9a-09b9-7fe3-8709-1df6cccbdbd6`) | READY TO MERGE | a construção aguentou, sem recorrência da classe. 2 MEDIUM que não bloqueiam, corrigidos em `84cb31d`, com testes: o tempo restante tomado uma vez por ronda; o `.only` não reconhecido |

O routing foi Sol em `high`, como na V0.5: o ciclo é de risco alto, mas a
r1 em `high` encontrou os findings reais. Cada correção levou testes
regressivos, que falhavam no HEAD anterior. Não houve r4: as correções da r3
são locais, falham para o lado seguro (um timeout dá HUMAN) e repetiram-se
suite, smoke e E2E no HEAD final.

## Fecho

- **HEAD validado:** `84cb31d` em `feat/dev-supervisor-v1`, integrado em
  `main` neste merge local (`--no-ff`).
- **Testes:** 286 testes da ferramenta OK com `-X dev -W error`, zero
  avisos, nenhum processo órfão, `git diff --check` limpo.
- **Smoke real:** 15/15 (`20261005T200112Z-smoke-feat-dev-supervisor-v1`),
  com a retoma restrita da sessão; claude 2.1.289, codex 0.159.3.
- **E2E real:** APPROVE em 2m36s, uma ronda, classe `validacao`
  (`20261005T200157Z-sup-e2e-v1d`). As refs ficaram intactas e o journal
  correu PREPARING → IMPLEMENTING → TESTING → REVIEWING → READY.
- **O ciclo com agentes reais:** os E2E aprovaram à primeira. A correção
  REVISE → ronda seguinte, as paragens e os tetos provam-se com agentes
  falsos (`CicloDeRevisao`); com agentes reais, o dogfood a seguir mede-os.
- **Evidência:** 4 smokes e 4 E2E em
  `<git-common-dir>/dev-supervisor/v1-validacao/runs/`.
- **Dívida aceite:**
  - a impressão digital de um finding (ficheiro, título normalizado,
    severidade) é heurística: um título reescrito escapa-lhe, e o limite de
    revisões apanha o resto;
  - a retoma de um run interrompido é do V2.
- **Sem push, sem PR remoto, sem deploy.**
