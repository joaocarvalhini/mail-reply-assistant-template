"""Knowledge Discovery V1 — camada paralela de candidatos a conhecimento.

Decisão: docs/decisoes/2026-09-16-knowledge-discovery-v1.md. Os candidatos
vivem em `estado/<loja>/descoberta.db`, são revistos por humanos, e só depois
(numa macro posterior) podem ser materializados na KB Markdown, que este
pacote nunca toca.

- `candidatos` — o contrato: tipos, estados, dedupe, força de evidência.
- `registo`    — a persistência SQLite por loja.
- `revisao`    — as decisões humanas, sempre com quem e quando.

Sem rede, sem modelo de IA, sem fornecedores: na M1 este pacote é domínio,
persistência e revisão, e mais nada.
"""
