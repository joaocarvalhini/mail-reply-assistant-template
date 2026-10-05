# Project Memory

Mail Reply Assistant: lê emails de lojas online, tria e prepara rascunhos
para revisão humana; não envia. Esta memória partilha contexto de desenvolvimento
entre Claude/Kimi/Codex para reduzir reconstrução e tokens. `lojas/<loja>/knowledge/`
contém conhecimento de atendimento da loja, não memória do produto.

Markdown + Git bastam; Obsidian é visualização humana opcional. Autoridade e
governação: [AGENTS.md](../../AGENTS.md). Este mapa completa o Nível 1.
No Nível 2, escolher só a entrada relevante:

| Tarefa | Recuperar |
|---|---|
| Motor/triagem | [Arquitetura](../template/README.md), módulo e testes |
| Onboarding/loja | [Admissão](../template/admissao-de-uma-loja.md) |
| Email/comércio/IA | [Protocolos](../../nucleo/protocolos.py), fábrica e adaptador em `correio/`, `comercio/`, `ia/` na raiz |
| Website | [Guia](../../website/README.md), implementação e testes |
| Deploy/frota | [Operação](../template/como-acrescentar-uma-loja.md), decisão relevante |
| Dashboard/control plane | [Arquitetura da beta](../architecture/BETA-ARCHITECTURE.md), [contrato da API](../../app/CONTRATO-API.md), [guia](../../app/README.md) e testes |
| Provisionamento/hosts | [Runbook de host](../template/como-preparar-um-host.md), `provisionador.py`, `sincronizar.py` e testes |
| Knowledge Discovery | [Decisão V1](../decisoes/2026-09-16-knowledge-discovery-v1.md), [KD4](../decisoes/2026-09-19-knowledge-discovery-kd4.md), `descoberta/` e testes |
| Prioridades | [ROADMAP.md](ROADMAP.md) |
| Dev Supervisor (`tools/`) | [Roadmap do Dev Supervisor](../dev-supervisor/ROADMAP.md) (canónico), [guia](../../tools/README.md) e testes |
| M4–M8 / Track S (tooling externo) | [Padrões externos](EXTERNAL-PATTERNS-AND-TOOLING.md), orientação não aprovada |
| Decisão | [Decisões](../decisoes/) |
| Regressão | Código/testes atuais; lessons existentes ou histórico só se necessário |
| Trabalho anterior | Pesquisa dirigida em `work-logs/`, quando existir |
| Ideia anterior / brainstorming | Pesquisa dirigida em `inbox/`, quando existir; candidatos não aprovados |

`inbox/` é uma zona não canónica de Nível 3, nunca carregada por defeito.
Nível 3 inclui também Work Logs, case studies, auditorias/propostas antigas, decisões
substituídas e Git; nunca por defeito. Histórico não prova estado atual.
