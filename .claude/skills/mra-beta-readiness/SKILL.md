---
# GERADO a partir de .agents/skills/mra-beta-readiness/SKILL.md por .agents/skills/gerar_copias_claude.py.
# Não editar: editar a fonte e voltar a gerar.
name: mra-beta-readiness
description: Responde «qual é o próximo trabalho com maior impacto para fechar uma beta segura e utilizável do Mail Reply Assistant» a partir do estado real (BETA-ARCHITECTURE, ROADMAP, runbook de host, Git), separando bloqueadores de facto, candidatos propostos e o que não fazer agora. Só por invocação explícita; não é para tarefas de código.
disable-model-invocation: true
context: fork
agent: Explore
background: false
---

# MRA — prontidão da beta

Evita trabalho útil mas fora do caminho crítico. Responde curto, com evidência,
e sabe dizer «boa ideia, mas não agora». Não decide prioridades: a ordem é
decisão humana (`docs/project-memory/ROADMAP.md`). O resultado é uma proposta.

## Quando usar

- Pedido explícito: o que fazer a seguir para a beta, se uma ideia é para
  agora, se um workstream está no caminho crítico.

## Quando não usar

- Durante uma tarefa de código: o âmbito já está decidido.
- Brainstorming ou ideias futuras: `inbox/` e padrões externos não são roadmap.

## Workflow

1. Correr `python .agents/skills/mra-beta-readiness/scripts/estado_beta.py`.
   O digest traz cada facto com `ficheiro:linha`. Abrir só as secções citadas,
   e só quando o digest não chegar.
2. Frescura: o §0 diz contra que SHA foi verificado. Se o digest mostra commits
   em caminhos da beta desde então, ler esses commits (`git show --stat`)
   antes de dar uma frente como PLANNED ou IMPLEMENTED.
3. Divergências entre fontes (`DIVERGÊNCIA`, ou outras que se vejam):
   reportá-las com as duas referências. Não resolver. O código e os testes em
   `main` dizem o que existe; as decisões aprovadas dizem a intenção.
4. Branches com worktree são trabalho em curso: não propor duplicá-lo.
5. Escolher candidatos só no caminho crítico, ou num gate que o bloqueia
   (dependências externas, lacunas abertas do host, o gate do crédito).
   Ideias fora disso vão para «Não agora», com o porquê.

## Formato da resposta

```
Bloqueadores da beta (facto, com ficheiro:linha)
Candidatos ao próximo trabalho (proposta, não aprovada) — no máximo 3, por ordem
Porquê agora (o que desbloqueia no caminho crítico)
Dependências (externas, humanas, de outros workstreams)
Evidência (refs do digest, commits, testes)
Não agora (ideias boas fora do caminho crítico, e porquê)
Divergências encontradas (sem resolução)
```

Marcar cada linha como facto, inferência ou proposta. Sem relatório longo.
