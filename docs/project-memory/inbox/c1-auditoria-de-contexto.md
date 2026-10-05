# C1 — auditoria de contexto: lacunas e conflitos das fontes canónicas

Estatuto: candidatos não aprovados (um por secção).
Capturado em: 2026-10-05
Origem: auditoria C1 do Dev Supervisor (roadmap do Dev Supervisor, C1),
orientada por lacunas, feita contra o código e o Git de `main` @ `abeb157`;
pedido explícito do João na diretiva principal de 2026-10-05 (§10).
Âmbito: fontes canónicas do repositório.

Fontes auditadas: `AGENTS.md`, `CLAUDE.md`, o mapa
(`docs/project-memory/README.md`), as iniciativas
(`docs/project-memory/ROADMAP.md`), `ROADMAP.md`,
`docs/dev-supervisor/ROADMAP.md`, `docs/decisoes/` (7),
`docs/architecture/BETA-ARCHITECTURE.md`, `docs/template/` (6),
`tools/README.md`, `README.md` e `app/README.md`.

Sem lacuna, verificado: arquitetura do motor e da beta; produto; Shopify;
Knowledge Discovery; segurança; infraestrutura de hosts (as lacunas L1–L13 dos
work logs já estão no runbook de host); regras de agentes; modelos (o do
produto, `claude-sonnet-5`, igual no `README.md` e em `nucleo/config.py`; os
dos agentes de desenvolvimento no roadmap do Dev Supervisor); evals; autonomia;
links internos das fontes canónicas. A arquitetura do motor em
`docs/template/README.md` não tem os módulos do runtime M2 de `nucleo/`: é
derivável do código e segue como tarefa normal, não como candidato.

Nenhuma destas lacunas pede conversas do ChatGPT, salvo a C1-01.

---

## C1-01 — «Jev» sem definição

**Lacuna:** o roadmap do Dev Supervisor usa «Jev» na V5 («Fora de scope: …
Jev no caminho real»), na V6 («avaliar Jev em sombra para a classificação») e
no §16 (decisão adiada «Jev em sombra ou replay para classificação»), e nenhuma
fonte do repositório diz o que é.

**Destino canónico:** uma linha no roadmap do Dev Supervisor (onde o termo é
usado).

**Precisa de:** o João (ou a conversa onde o Jev foi discutido) dizer o que é:
um modelo, um classificador, uma ferramenta.

---

## C1-02 — o estado do roadmap do produto parou a 2026-09-17

**Lacuna/conflito:** `ROADMAP.md` diz `updated: 2026-09-17` e
`current_stage: "Beta Self-Service-First — arquitetura confirmada, execução a
começar"`, e o «Estado atual» não menciona nada de M0 em diante. O Git de
`main` mostra M2-D fechado e integrado (`86d4081`, 2026-09-29), M2-F
(pausar/retomar) integrado (`009779f`, 2026-10-01) depois do E2E real no
`beta-1`, e M3-R1 (Shopify GraphQL) integrado (`f44cf42`, 2026-10-01).

**Destino canónico:** `ROADMAP.md`, «Estado atual» e front matter.

**Proposta:** atualizar o estado com estes factos, com os commits e as datas,
sem mexer em prioridades nem fases.

**Precisa de:** aprovação do João (o roadmap do produto é normativo).

---

## C1-03 — a tabela de estado do `BETA-ARCHITECTURE.md` §0 está atrás de `main`

**Conflito:** a tabela «Estado das frentes a 2026-09-17» marca `PLANNED` o
control plane / dashboard / APP D1, o claim e o wizard, o `sincronizar.py` e o
`provisionador.py`; o código está em `main` (`app/`, `sincronizar.py`,
`provisionador.py`, `nucleo/livro.py`, `nucleo/pausa.py`) e correu num host
real (M2-D, M2-F). Só a linha do M3-R1 foi atualizada.

**Destino canónico:** `docs/architecture/BETA-ARCHITECTURE.md` §0.

**Proposta:** passar a `IMPLEMENTED`, com o commit, cada frente que esteja em
`main` e a correr, e deixar `PLANNED` o que ainda não existe (corretor de
credenciais, publicação de conhecimento, metering e enforcement, ajuda e
Copilot, extração e materialização), verificando linha a linha contra o
código.

**Precisa de:** confirmação do João: o documento é a fonte de verdade da beta
e algumas linhas pedem juízo (o que conta como «a correr»).

---

## C1-05 — o mapa do Nível 2 não tem as frentes da beta

**Lacuna:** a tabela do mapa não tem entrada para três áreas com trabalho
regular: o dashboard e control plane (`app/`, com `app/README.md` e
`app/CONTRATO-API.md`), os agentes de host (`provisionador.py`,
`sincronizar.py`, `nucleo/livro*.py`, `nucleo/pausa.py`, com o runbook
`docs/template/como-preparar-um-host.md`) e a Knowledge Discovery
(`descoberta/`, com as decisões de 2026-09-16 e KD4). Um agente que comece aí
não sabe o que carregar.

**Destino canónico:** `docs/project-memory/README.md` (o mapa).

**Proposta:** três linhas novas na tabela, no formato das existentes:

| Tarefa | Recuperar |
|---|---|
| Dashboard / control plane (`app/`) | [Arquitetura da beta](../architecture/BETA-ARCHITECTURE.md), [contrato da API](../../app/CONTRATO-API.md), [guia](../../app/README.md) e testes |
| Hosts, provisionamento, sincronização | [Runbook de host](../template/como-preparar-um-host.md), `provisionador.py`, `sincronizar.py`, testes |
| Knowledge Discovery (`descoberta/`) | [Decisões KD](../decisoes/2026-09-16-knowledge-discovery-v1.md), `descoberta/` e `test_descoberta.py` |

**Precisa de:** aprovação do João (o mapa é o núcleo do Nível 1).
