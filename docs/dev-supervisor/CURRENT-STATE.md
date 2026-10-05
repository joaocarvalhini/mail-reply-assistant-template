---
type: status
project: MRA Dev Supervisor
updated: 2026-10-05
---

# MRA Dev Supervisor — estado atual

Ponto de retoma entre sessões (diretiva principal de 2026-10-05, §24). Os
factos da validação estão no [registo da V0](V0-VALIDATION.md); as fases, no
[roadmap](ROADMAP.md); as garantias, no [modelo de ameaças](THREAT-MODEL.md).

## Estado: HUMAN BLOCKER

A ronda 3 (autorizada pelo João só para os cinco findings da r7) fechou quatro
deles; a r8 (GPT-6 Sol, XHigh, a única permitida) encontrou um MEDIUM em G10,
na mesma raiz do finding 3 da r7: o `correr()` espera no máximo 10 s pela
thread de leitura e devolve sem ver se ela acabou. Pela regra da r8, sem r9 nem
patches. A análise está em [V0-VALIDATION.md](V0-VALIDATION.md#r8-a-análise-pedida-pela-regra).

## HEAD validado e gates

- **HEAD validado:** `308da43` (ronda 3: `b6b1eee`, `308da43`).
- **Passaram:** suite da ferramenta, 230 testes, também com `-X dev -W error`
  (zero avisos, zero órfãos); smoke real 14/14; E2E real APPROVE (2m59s); refs
  e worktree intactas depois dos dois.
- **Falhou:** r8, NOT READY (1 MEDIUM central).

## Branches locais (nada foi enviado nem integrado)

| Branch | HEAD | O que é |
|---|---|---|
| `main` | `abeb157` | intacta |
| `feat/dev-supervisor` | este commit | a V0 até à ronda 3 |
| `feat/dev-supervisor-v05` | `a31e4ca` | V0.5 reaplicada sobre `308da43` (o wrapper novo com `-Ledger`, `-Classe`, `-IdTarefa`); 242 testes OK. Por fazer na adaptação: pôr na gramática os campos que a V0.5 lê (`usage`, as mensagens de `error` e de `turn.failed`, os tokens do Claude) |
| `feat/dev-supervisor-v1` | `69076fe` | V1, ainda sobre a V0.5 anterior (`0a8c609`) |
| `docs/c1-context-audit` | `5e41627` | C1 promovido, por integrar com o merge da V0 |

As worktrees `sup/e2e-*` (13, a da r8 incluída) são evidência dos E2E; o
script de fecho preserva os runs e remove-as quando a V0 fechar.

## Próxima ação, conforme a decisão

- **Corrigir este finding:** uma thread de leitura ainda viva depois da espera
  é um stream incompleto (problema do protocolo, HUMAN), com um teste que
  atrasa o leitor; suite, smoke, E2E e uma review com o GPT-6 Sol em XHigh.
- **Aceitar como dívida e fechar a V0:** registar a aceitação no modelo de
  ameaças §6 e no registo da V0; depois o fecho (V0-VALIDATION, C1, limpeza,
  merge local sem push) e a V0.5 e a V1.
