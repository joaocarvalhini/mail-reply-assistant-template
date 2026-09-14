# Runtime Context Optimization / Selective KB Loading

Estatuto: candidato não aprovado.
Capturado em: 2026-09-14
Origem: brainstorming em conversa ChatGPT com o utilizador; não há referência durável à mensagem original disponível no repositório. Captura explicitamente pedida pelo utilizador em 2026-09-14, sem aprovação da iniciativa.
Âmbito: produto Mail Reply Assistant.

## Proposta

Reduzir tokens e custo de API por email em produção carregando apenas o contexto
mínimo necessário para cada caso. A poupança é uma hipótese a validar, não um
resultado comprovado.

## Contexto

Explorar KB seletiva por categoria, histórico seletivo da thread, dados Shopify
mínimos, prompt estático compacto com caching quando aplicável e controlo do
output. Antes de implementar, validar com benchmark em emails reais, comparando
tokens/email, custo, qualidade, escalamentos e erros.

Não implementar esta iniciativa agora. Este registo preserva a ideia para
pesquisa futura; não estabelece uma decisão, prioridade ou entrada no roadmap.
