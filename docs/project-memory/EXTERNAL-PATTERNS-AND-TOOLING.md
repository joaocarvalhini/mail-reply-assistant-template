# External Patterns & Tooling Candidates

Nível 2, orientação de roadmap. **Não é iniciativa aprovada nem implementação
aprovada:** nada aqui promove ferramentas a dependências nem altera o
[ROADMAP.md](ROADMAP.md) aprovado. Registado a pedido explícito do utilizador em
30/09/2026, a partir de pesquisa externa recente (não transcrita; projetos e
licenças devem ser reverificados antes de qualquer adoção).

Legenda: **orientação** (regra de trabalho), **candidato** (ferramenta a avaliar),
**ideia** (a avaliar). Nenhum item é decisão de adoção.

## Princípio

Acelerar e elevar a qualidade reaproveitando padrões maduros, sem tornar o runtime
um conjunto pesado de frameworks. **Adotar primeiro padrões e aprendizagens;
incorporar ferramentas/código só quando o ROI for claro e a licença/complexidade
aceitáveis.** O diferencial do MRA fica em: qualidade da KB, contexto
ecommerce/Shopify, decisões e classificação, autonomia gradual, segurança, replay,
aprendizagem controlada, experiência self-service. Não reinventar crawlers,
frameworks de eval ou standards de observabilidade se existirem soluções maduras.

## M4 — Knowledge Discovery / Teach

- **Orientação** — pipeline em camadas: URL → fetch → extração determinística
  barata → fallback JS/browser só se necessário → conteúdo canónico → extração
  estruturada → Knowledge Candidates → conflitos/validação → aprovação/publicação.
- **Orientação** — determinística antes de LLM sempre que possível (menos tokens,
  custo e alucinação; mais reprodutibilidade).
- **Orientação** — provenance mínima em todo o conhecimento extraído: URL/fonte,
  evidência, tipo/categoria, revisão, confiança quando aplicável.
- **Orientação** — Discovery não olha só para o website: emails históricos →
  perguntas/categorias recorrentes → gaps da KB → Knowledge Candidates (descobrir
  o que os clientes realmente perguntam e a KB não cobre).
- **Candidato** — Trafilatura para texto/metadata antes de parsing próprio complexo.
- **Ideia** — padrões do Crawl4AI como inspiração (clean/fit markdown, extração por
  schema, CSS/XPath quando bastar, fallback browser, reutilização de schemas em
  sites repetitivos). **Não** decidido como dependência do produto.

## M5 — Replay / Evals

- **Candidato** — Promptfoo como harness **interno** de dev/evals em vez de
  construir todo o replay de raiz (históricos, comparação de versões, assertions,
  caching, CI, modelos/prompts, red-team mais tarde). O domínio continua nosso.
- **Ideia** — assertions MRA: categoria correta; escala/não escala; não inventa
  política; não promete reembolso indevido; usa a regra correta da KB; contém
  factos necessários; sem conteúdo proibido.
- **Orientação** — dois conjuntos separados: *Golden suite* (casos estáveis e
  críticos, nunca podem regredir) e *Production failures* (casos reais de
  erros/feedback, crescem com o tempo).
- **Candidato** — Ragas só para métricas específicas de retrieval/RAG quando útil;
  nunca como juiz absoluto da qualidade.

## M6 — Learning Loop / Knowledge Copilot

- **Orientação** — padrão preferido: feedback humano → identificar alteração →
  classificar causa → criar replay/eval case → Knowledge Candidate quando aplicável
  → detetar conflitos → testar histórico → aprovação/publicação → monitorização.
  Inspirado em padrões observados no Langfuse, sem compromisso de o adotar.
- **Orientação** — nunca aprender cegamente de cada alteração do lojista. Causas a
  capturar: falta de conhecimento; regra errada; classificação errada; contexto
  Shopify insuficiente; retrieval/contexto errado; tom; julgamento puramente
  humano; outro. Quando fizer sentido, pedir ao lojista uma razão curta.
  Objetivo: dados de aprendizagem úteis, não apenas diffs de texto.

## M7 — Observabilidade

- **Orientação** — antes de taxonomia própria, avaliar alinhamento com as
  OpenTelemetry GenAI Semantic Conventions; adotar primeiro o modelo/convenções,
  não um stack pesado.
- **Ideia** — conceitos mínimos: provider, model, operation, input_tokens,
  output_tokens, latency, store_id, category, escalated, knowledge_revision,
  replay/version, resultado/erro.

## M8 — Hardening

- **Orientação (segurança LLM)** — tratar como não confiável: emails de clientes,
  websites crawleados, documentos externos, conteúdo de integrações. Conteúdo
  externo nunca vira system instruction diretamente; usar schemas, validação,
  provenance e isolamento instruções/dados. **Candidatos:** OWASP GenAI/LLM
  guidance; Promptfoo Red Team como tooling interno.
- **Orientação (foreground vs background)** — processar email de cliente é
  FOREGROUND crítico; Discovery, replay, learning e embeddings/análises pesadas são
  BACKGROUND. Um job grande nunca deve prejudicar a resposta a email real. Jobs
  longos: lease, heartbeat, timeout, stale recovery, idempotência quando aplicável;
  nunca ficar eternamente «processing» após crash.

## Track S — Shopify

- **Orientação** — preferir sempre documentação e templates **oficiais** a
  implementações de terceiros.
- **Orientação** — acompanhar cedo: auth/distribuição pública; expiring offline
  access tokens; Protected Customer Data; minimização de dados; compliance/privacy
  webhooks; `read_all_orders`; requisitos de review/distribuição. Pode ser pequeno
  em engenharia mas longo em calendário (dependências externas/aprovações), logo
  deve avançar cedo, em paralelo.

## Licenças e dependências

Não é aconselhamento jurídico.

- MIT / Apache 2.0: normalmente adequados para estudo/reutilização, respeitando
  notices/licença.
- AGPL / ELv2 / licenças modificadas / código enterprise-only: sobretudo inspiração
  arquitetural; não incorporar código sem revisão específica.
- Mesmo com licença permissiva: não copiar grandes blocos; adaptar ao domínio MRA;
  fixar versões; verificar dependências/CVEs; justificar qualquer dependência nova
  no runtime.

Referências atualmente relevantes: Trafilatura, Crawl4AI, Promptfoo, Ragas,
Langfuse, OpenTelemetry GenAI, OWASP GenAI, Chatwoot/Captain, templates e docs
oficiais da Shopify. Com maior cautela de licenciamento: Firecrawl, Dify, Phoenix.

## Regra para agentes futuros (Claude/Kimi/Codex)

Ao começar M4, M5, M6, M7, M8 ou Track S:

1. consultar esta nota;
2. verificar se já há padrão/tooling externo identificado que evite reinventar
   infraestrutura;
3. avaliar ROI antes de implementar de raiz;
4. preferir integração pequena e isolada;
5. não introduzir framework pesado sem benefício concreto;
6. manter fronteiras/protocolos MRA;
7. em dúvida de licença, não copiar código até revisão.

Adotar uma ferramenta ou alterar prioridades continua a exigir aprovação humana
explícita e registável (ver [AGENTS.md](../../AGENTS.md)).
