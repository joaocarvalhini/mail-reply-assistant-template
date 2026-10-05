---
type: status
project: MRA Dev Supervisor
updated: 2026-10-05
---

# MRA Dev Supervisor — estado atual

Ponto de retoma entre sessões (diretiva principal de 2026-10-05, §24). Os
factos da validação estão no [registo da V0](V0-VALIDATION.md); as fases, no
[roadmap](ROADMAP.md); as garantias, no [modelo de ameaças](THREAT-MODEL.md).

## Estado: HUMAN DECISION REQUIRED

A V0 está bloqueada por uma **falha de abstração** (r6): voltaram os quatro
tipos de finding da r5. Pela diretiva (§7) e pelo modelo de ameaças (§7),
pára-se e reporta-se; a decisão é do João. O diagnóstico e as construções
propostas estão em [V0-VALIDATION.md](V0-VALIDATION.md#falha-de-abstração-r6).

## Fase e gates

- **Fase:** V0, hardening. Uma das duas rondas de correção depois da
  refatoração da fronteira já foi gasta (`d222868`, `c79c115`).
- **Passaram em `c79c115`:** suite da ferramenta (200 testes, sem warnings);
  smoke real 14/14; E2E real APPROVE. **Falhou:** review independente r6,
  NOT READY (2 BLOCKER, 1 HIGH, 2 MEDIUM bloqueantes).
- **Reviews independentes:** seis, todas NOT READY (r1–r6).

## Branches locais (nada foi enviado)

| Branch | HEAD | O que é |
|---|---|---|
| `main` | `abeb157` | intacta; a V0 ainda não entrou |
| `feat/dev-supervisor` | este commit | a V0, validada até à r6 |
| `feat/dev-supervisor-gramatica` | `63b2b54` | candidata do G10 (uma gramática para os dois streams), por validar |
| `feat/dev-supervisor-v05` | `a0680cd` | V0.5: ledger e resumo (211 testes); por rever |
| `feat/dev-supervisor-v1` | `b1f902a` | V1: ciclo de revisão (222 testes); por rever |
| `docs/c1-context-audit` | `7c73498` | candidatos do C1 em `docs/project-memory/inbox/` |

As worktrees `sup/e2e-*` (11) são evidência dos E2E; saem no fecho da V0.

## Próxima ação, conforme a decisão

- **Ronda 2 por construção (a recomendada):** aplicar as quatro construções
  do registo da V0 sobre `feat/dev-supervisor` (a candidata do G10 já está
  feita), suite, smoke e E2E reais, review r7 com o mesmo modelo de ameaças.
  READY TO MERGE → fecho da V0 (`fecho_v0`: evidência, worktrees `sup/e2e-*`,
  merge local sem push). Depois, rebase e review do V0.5, dogfood, V1.
- **Fechar a V0 com os cinco findings como dívida aceite:** registar a
  aceitação (quem, data, âmbito) no modelo de ameaças §6 e no registo da V0, e
  seguir para o fecho.
- **C1:** com as respostas do João, aplicar o que for aprovado nas fontes
  canónicas e tirar os candidatos do inbox na mesma alteração.
