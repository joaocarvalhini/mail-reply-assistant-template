# Piloto Project Memory — 14/09/2026

Nível 3. Registo factual de uma validação pontual; não é fonte de verdade,
changelog nem backlog. O estado atual está no [README](../README.md), no
[ROADMAP](../ROADMAP.md) e no código.

## Objetivo

Verificar, em sessões novas e sem indicação humana de ficheiros, se a Project
Memory é descoberta sozinha e se produz recuperação seletiva em vez de leitura
exaustiva.

## Metodologia

Mesmo guião nos três agentes: identificar o produto; dizer onde alterar
motor/triagem, fornecedor de email, website, decisão e prioridades; confirmar o
roadmap aprovado; verificar se Gmail está implementado ou só documentado; e
explicitar o tratamento de divergências, regras de loja e Work Logs. Cada sessão
auditou o próprio contexto no fim. Codex correu ainda um baseline no `main`,
onde `AGENTS.md` não existia.

## Resultados

| Agente | Configuração | Veredicto | Contexto documental |
|---|---|---|---|
| Codex | GPT-6 Astra, reasoning High, Default | PASS | ~1–1,5K tokens (estimado) |
| Kimi | K3-256K, thinking High, Plan | PASS | ~100 linhas / ~4–5 KB (estimado) |
| Claude | Opus 5, High, Plan | PASS | 4944 bytes (medido) |

Os três descobriram `AGENTS.md` automaticamente — Claude também `CLAUDE.md` — e
leram integralmente apenas `AGENTS.md`, o README e o ROADMAP. O resto saiu de
verificações dirigidas: os três confirmaram no código que Gmail não tem
adaptador. Nenhum abriu Nível 3, Work Logs, case studies ou Tripat3s.

## Benchmark A/B (apenas Codex)

Baseline sem Project Memory: FAIL. Abriu o `README.md` integral, a saída truncou
e o roadmap aprovado não pôde ser confirmado.

| Medida | Baseline | Com Project Memory | Diferença |
|---|---|---|---|
| Contexto total (`/status`) | 33,6K / 258K | 25,8K / 258K | −23,2% |
| Contexto documental (estimado) | ~9K | ~1–1,5K | −83% a −89% |

## Limitações da medição

- Uma execução por agente, sem repetições nem variação do guião.
- A/B só em Codex; Kimi e Claude não têm baseline comparável.
- Contexto documental estimado em Codex e Kimi; só Claude mediu bytes.
- Em Claude, o harness auto-injetou ~2,5K tokens do workspace-pai e do
  `MEMORY.md`: externo à Project Memory e fora desta medição.
- O smoke test informal de Kimi em Low não conta como piloto.
- As percentagens são resultado deste piloto, não garantia geral.

## Conclusão

Os três agentes oficiais passaram; descoberta automática e recuperação seletiva
funcionaram nas três implementações. O A/B do Codex sugere redução relevante de
contexto. Nenhuma evidência aqui justifica aumentar o núcleo.

## Pendência imediata

- Após revisão final, integrar `feat/project-memory` em `main` e fazer um smoke
  test de descoberta pós-merge.
- Não aumentar o núcleo sem nova evidência.
