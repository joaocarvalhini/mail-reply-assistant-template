# Creative Direction — Website V3

**Produto:** Mail Reply Assistant

**Estado:** direção oficial; Fase 1 — Creative Exploration encerrada.

**Fonte de verdade:** [Master Brand / Product Brief](MASTER-BRAND-PRODUCT-BRIEF.md), que mantém autoridade sobre produto, estratégia e limites de comunicação.

**Aprovação e proveniência:** decisão do utilizador, decisor humano nesta sessão, comunicada em 15/09/2026 no pedido de fecho da Fase 1, pontos 1–21. Excerto do ponto 2: «o núcleo da identidade do Website V3 será PERSONALIZAÇÃO OPERACIONAL»; formulação conceptual aprovada: «A operação da loja, codificada e posta a trabalhar.» O âmbito é a direção criativa do Website V3. Este documento formaliza essa decisão; não acrescenta aprovação de capacidades ou roadmap.

**Leitura:** as orientações abaixo são decisões criativas; exemplos identificados são conceptuais; questões abertas permanecem para fases seguintes. As referências ao produto e à prova seguem o Master Brief, sem constituírem nova verificação técnica ou medição. As oportunidades aí abertas ficam decididas apenas no âmbito explicitado aqui.

## 0. Reframe «Produto a trabalhar» — 23/09/2026

**Proveniência:** decisões do utilizador, decisor humano, na sessão de 23/09/2026, depois de rejeitar
visualmente o Bloco 2 (`d77cadd`: «demasiado seco», «editorial/institucional», «não parece um produto
tecnológico»). Âmbito: direção visual e narrativa do Website V3. Não altera produto, claims nem roadmap
do Master Brief.

- **D1 — aprovado:** «produto antes da metáfora; envelope 3D sai do Hero e do V3; papel/correspondência +
  motor tecnológico; nova arquitetura narrativa».
- **D2 — aprovado, opção A:** «Respostas por email, preparadas com os dados e as regras da sua loja.»,
  com a categoria «Atendimento ao cliente para lojas online».
- **D3 — aprovado:** paleta «Tinta de Processo» (papel/tinta; lima para dados encontrados; magenta para
  regras da loja e CTA) e Mona Sans + Newsreader.
- **D4 — pendente:** a métrica 137/182 não entra no Hero. No código, «enviado tal e qual» significa
  semelhança ≥ 90 % (`medir_deriva.py:91, 222`), e o site V2 diz «sem qualquer alteração». A formulação
  pública está por decidir.
- **D5 — por decidir antes de R3/R4:**
  - desde 01/09/2026 não chega resumo de contexto à pessoa na escalação
    (`docs/case-study/tripat3s/05-reliability/escalation.md`), por isso «com contexto reunido»
    (Master Brief §6.1 e §20A, §6 abaixo) diverge do código;
  - o prompt fixa «você» (`nucleo/prompt.py:341`), apesar de o Master Brief §3 listar «tratamento
    (você/tu)» como configurável.

**Esta secção substitui**, no seu âmbito:

- §5: o envelope deixa de ser protagonista. Passa a ativo secundário: um marcador 2D de correspondência.
- §9: deixa de haver base clara com um único acento. Passa a haver papel/tinta, com a tinta como
  superfície do motor, e duas cores semânticas: lima para dado encontrado, magenta para regra da loja e
  ação principal.
- §10: a tipografia passa a Mona Sans para produto, sistema e títulos (condensada para dados), e
  Newsreader para correspondência.
- §12: a sequência passa a ser Hero (o que é, o que faz, produto a trabalhar) → custo do trabalho antes
  da resposta → registo de prova → personalização (A/B/C) → controlo → implementação →
  integrações/limites/FAQ → CTA.
- §13: o Hero abre pela categoria. «A sua loja já tem uma forma própria de responder.» passa a título da
  personalização.

A ideia-mãe da §1 mantém-se como o «porquê é diferente».

A execução visual continua sujeita a revisão humana. O R1 (Sistema + Hero) está registado em
[DIRECTION-PROTOTYPE.md](DIRECTION-PROTOTYPE.md). R2–R5 não estão implementados.

## 1. Uma ideia-mãe

**Personalização Operacional é a única identidade principal.**

> A operação específica da loja determina como o sistema prepara o trabalho.

Cada loja já tem uma forma própria de atender: políticas, prazos, devoluções, garantias, tom, integrações, exceções, limites, decisões humanas e conhecimento acumulado. O Mail Reply Assistant transforma essa operação numa configuração capaz de fazer a primeira passagem dos emails. **A automação adapta-se à loja.**

Esta relação deve organizar copy, demonstração, composição e movimento. O visitante deve perceber que mudar as regras da loja muda a preparação do caso. Personalização não pode ficar reduzida a tom de voz nem aparecer como funcionalidade secundária.

«Molde», «A Ficha» e «Personalização Operacional» são designações internas/conceptuais. Não são nomes públicos aprovados. A categoria mantém-se: sistema de operações de atendimento por email para lojas e-commerce. A IA permanece dentro do motor.

## 2. Herança criativa e funções delimitadas

**Histórico comunicado pelo decisor:** Codex e Kimi trabalharam independentemente, sem verem as propostas um do outro. Codex propôs Avesso, Molde e Passagem; Kimi propôs Antes da Resposta, A Ficha e O Balcão. A convergência foi considerada evidência criativa forte pela decisão humana; não constitui prova de desempenho do produto.

| Território | Contributos | Função no V3 |
| --- | --- | --- |
| Trabalho invisível | Avesso / Antes da Resposta | Explicar o problema e o esforço anterior à resposta. |
| Personalização Operacional | Molde / A Ficha | Determinar a identidade principal e demonstrar configuração por loja. |
| Entrega e controlo humano | Passagem / O Balcão, parcialmente | Usar a clareza de Passagem para explicar o trabalho entregue à equipa. |

O Balcão fica limitado a uma possível analogia verbal/humana pontual. Não estabelece cenário, objetos ou linguagem visual próprios.

Não combinar estéticas de arquivo, balcão, viagem da carta, molde e dashboard. Cada contributo serve a mesma ideia-mãe; não cria um universo paralelo numa nova secção.

## 3. Problema: antes de responder

Preservar duas direções fortes de copy, sem congelar headlines:

> Antes de responder, há uma operação inteira.

> A resposta demora 30 segundos. Chegar até ela é que demora.

A narrativa torna concreto o percurso:

**email → compreender intenção → histórico → encomenda → política → exceções → decisão → resposta.**

Mostrar o esforço de reunir informação, confirmar regras e decidir, incluindo interrupções e dependência da memória da equipa. O produto comprime este trabalho repetitivo ao fazer a primeira passagem; a equipa continua a rever e decidir conforme o caso.

Os «30 segundos» são uma formulação narrativa, nunca uma medição de poupança. Não acrescentar estatísticas de tempo perdido nem promessas de impacto em vendas ou retenção. Avesso / Antes da Resposta explica este problema, sem impor um longo percurso cinematográfico ao website.

## 4. Signature Experience: a mesma pergunta

**Princípio aprovado:** «A mesma pergunta. Três operações diferentes.» Esta é a principal experiência demonstrativa da personalização.

Entrada conceptual comum: **«Posso devolver este artigo?»**

| Operação ilustrativa | Regras relevantes | Preparação resultante |
| --- | --- | --- |
| Loja A | 30 dias; portes pagos pela loja | Rascunho preparado de acordo com essas condições. |
| Loja B | 14 dias; portes pagos pelo cliente | Rascunho diferente, refletindo essas regras. |
| Loja C | Artigo personalizado; intervenção humana | Caso preparado para decisão da equipa. |

Estas políticas são exemplos conceptuais, não regras universais, dados de clientes ou conteúdo final aprovado. A fase seguinte escolhe casos coerentes para a demonstração.

A experiência deve permitir relacionar **entrada constante, regra diferente e preparação diferente**. Uma mudança de operação precisa de produzir uma diferença compreensível no trabalho preparado, incluindo quando o resultado é pedir decisão humana. Mudar apenas cores, nomes ou saudação falha o objetivo.

O visitante deve conseguir explicar qual regra mudou e como isso alterou o resultado. O formato de interação permanece aberto; não representar a experiência como um configurador self-service disponível no produto.

## 5. Envelope/carta 3D: um caso em preparação

O envelope/carta continua a ser um ativo importante e potencial assinatura da marca. Representa um caso real a ser processado segundo a operação da loja; as demonstrações podem usar conteúdo ilustrativo claramente identificado.

Pode receber estados ou carimbos, revelar contexto, transportar informação, mudar de preparação e parar antes de uma decisão humana. A transformação central é **email recebido → trabalho preparado**.

Vocabulário visual possível: RECEBIDO, ENCOMENDA IDENTIFICADA, POLÍTICA APLICÁVEL, CONTEXTO REUNIDO, RASCUNHO PREPARADO, DECISÃO DA EQUIPA. São conceitos visuais, não funcionalidades adicionais, indicadores de um painel existente ou etapas obrigatórias em todos os casos. Só mostrar estados sustentados pelo exemplo.

O envelope tem de contribuir para compreender a operação. Não o reduzir a decoração, escultura futurista ou espetáculo. A sua presença no Hero depende dessa função. Geometria, iluminação, posição, percurso e comportamento final ficam abertos; não herdam automaticamente a solução do V2.

## 6. Entrega e controlo: a pessoa continua

Usar a clareza de Passagem: **O QUE CHEGOU / O QUE A EQUIPA RECEBE**.

Exemplo conceptual do que chegou: «Olá, a encomenda #1042 já foi enviada?»

Num caso com dados disponíveis, a equipa recebe o pedido identificado, encomenda localizada, estado relevante, histórico, política aplicável e rascunho preparado. Num caso que exige intervenção, recebe a necessidade de decisão identificada, contexto já reunido e resposta de retenção preparada, quando aplicável.

O benefício a tornar evidente é: **a pessoa não começa o trabalho do zero**. O caso claro chega pronto para revisão; o caso sensível chega preparado para decisão. A intervenção humana é uma parte deliberada da operação, com a mesma dignidade visual do rascunho preparado.

Respeitar a comunicação aprovada no Master Brief: hoje o sistema prepara rascunhos e a equipa revê e envia. Não representar envio autónomo, nem transformar a limitação atual numa promessa eterna. Preservar os princípios duradouros: «A equipa mantém o controlo» e «As regras não mudam sem aprovação humana».

## 7. Implementação: compreender e codificar a loja

> **Site de Launch — 24/09/2026.** Para a homepage de Launch, a
> [decisão Launch Feature Set V1](../decisoes/2026-09-24-launch-feature-set-v1.md) substitui esta secção em
> três pontos:
>
> - o percurso é do lojista, no próprio produto (Loja, Email, Shopify, Conhecimento, Testar, Ativar), e a
>   implementação acompanhada deixa de ser a experiência apresentada;
> - o conhecimento vem das páginas da loja, proposto e depois confirmado. Ler emails já resolvidos é serviço
>   de hoje, e a descoberta a partir de emails históricos é POST-LAUNCH;
> - o teste antes de ativar e as versões do conhecimento passam a claims de Launch, sujeitas a gate.
>
> Mantém-se: uma regra indicada não parece confirmada, a confirmação tem responsável e data, e nada de
> arquivo burocrático nem de dashboard fictício.

Preservar o contributo de A Ficha para tornar visível o trabalho real de configuração. Uma **Ficha da Loja / Operação** pode funcionar como artefacto editorial/conceptual, com políticas, voz, exceções, integrações, limites, regras, proveniência, confirmação humana, ensaio e estado.

A narrativa segue o processo descrito no Master Brief: compreender emails reais já resolvidos, identificar regras e respetivas fontes, confirmar com uma pessoa, configurar, integrar, ensaiar e decidir a entrada em produção. Uma regra indicada não deve parecer confirmada; a confirmação tem responsável e data.

A leitura pretendida é: «estão a compreender e codificar a operação da minha loja». Tornar perceptível esse trabalho ajuda a justificar implementação inicial, mensalidade e acompanhamento. Os valores pertencem à proposta após avaliação; a componente variável continua por definir.

A ficha não deve parecer arquivo burocrático, dashboard fictício ou editor disponível ao cliente. Proveniência e ensaio não autorizam prometer audit trail pesquisável, replay ou outras capacidades de roadmap. O artefacto explica a implementação acompanhada e não simula onboarding self-service.

## 8. Prova: registo operacional

Apresentar as duas métricas aprovadas como **registo, nota de operação, relatório ou entrada de acompanhamento**. O conteúdo e o contexto devem poder ser lidos em conjunto:

- **137 de 182 rascunhos analisados foram enviados pela equipa sem alterações (~75%).** Medição a **03/09/2026**, sobre casos comparáveis.
- **94% das 216 escalações analisadas chegaram à equipa com uma resposta preparada.** Medição a **01/09/2026**.

**Contexto obrigatório junto da prova:** resultados iniciais de uma única loja real de e-commerce; manter as datas e amostras de cada medição. Estes resultados não garantem desempenho nem replicação noutras lojas. Não inventar um intervalo de medição adicional.

Manter anonimato por defeito; identificar o cliente exige autorização explícita. As métricas de banco de ensaio técnico não passam para a homepage.

A linguagem visual deve dar peso à observação documentada, com leitura clara do que foi analisado. Evitar números soltos, três cards gigantes em cyan ou aparência de painel em tempo real. A prova demonstra uma operação acompanhada, sem prometer resultados universais.

## 9. Identidade visual: direção congelada

A base é **predominantemente clara**, com superfícies inspiradas em papel/mineral, tinta/grafite escura de elevado contraste e materialidade subtil. Um único acento funcional da marca serve estado ou ação; a cor não funciona como decoração nem como único portador de significado.

A profundidade nasce da composição, oclusão, relevo e sombra física. A materialidade deve apoiar leitura, organização e presença do caso. Evitar envelhecimento burocrático ou luxo artificial. A marca deve parecer precisa, humana e ligada ao comércio contemporâneo.

Não usar glow gratuito, gradientes AI, vidro ou partículas. Dark pode aparecer pontualmente com função narrativa ou de foco; não é a identidade principal. A distribuição exata entre claro e escuro continua aberta.

Não selecionar hexadecimais nem uma paleta final. O Brand System fará esses testes. A direção afasta-se do V2 dark/AI; cores, materiais e composição anteriores não ficam preservados por inércia.

## 10. Tipografia e símbolo

**Tipografia — direção a testar posteriormente:** combinar precisão operacional, humanidade, documentação e comércio contemporâneo. Explorar sans/grotesca extremamente legível para estrutura, estados e operação; serif editorial cuidadosamente usada para voz humana, correspondência ou narrativa. Usar numerais tabulares em métricas/identificadores e mono apenas quando tecnicamente justificada.

A hierarquia deve facilitar leitura de pedido, regra e preparação. Evitar o aspeto de terminal, dashboard devtool, revista de moda ou instituição governamental. Nenhuma família tipográfica está congelada.

**Logo/símbolo — território aprovado:** correspondência + estrutura/configuração + estado + abertura humana. Reconsiderar o logo atual e o favicon, sem executar a solução final nesta fase.

Princípios possíveis para exploração posterior: encaixe com abertura deliberada; folha/carta com estrutura; marca/carimbo; correspondência que muda de estado. O símbolo deve funcionar a uma cor e como favicon.

Excluir envelope outline genérico, chatbot, spark, estrela AI, cérebro, robô, checkmark genérico e seta de envio. Nenhum destes princípios possíveis é já uma proposta de desenho escolhida.

## 11. Motion: transformação legível

O movimento representa mudança, transformação, contexto reunido, regra aplicada, estado, entrega ou decisão. Cada transição deve permitir perceber **o que mudou e porquê**. O prazer da carta a sair ou deslocar-se pode regressar, confinado às zonas em que explica o produto.

Uma regra aplicada deve ter consequência visível; uma entrega deve clarificar o trabalho disponível; uma paragem deve tornar legível a decisão que pertence à equipa. Não atravessar copy nem esconder informação para servir uma animação.

Excluir movimento ambiental gratuito: partículas, flutuação, looping decorativo, rotação automática, texto a escrever-se como «AI thinking» e linhas luminosas a viajar sem informação.

Mobile e reduced-motion precisam de equivalentes completos: pedido, regras relevantes, diferenças de preparação e controlo humano continuam compreensíveis sem depender de animação. No protótipo, verificar estados intermédios e legibilidade, além dos estados inicial e final. Timing, percurso e mecanismo de interação permanecem abertos.

## 12. Homepage: sequência narrativa preliminar

Congelar a lógica aproximada, sem fixar layout ou extensão:

1. **Hero:** produto, Personalização Operacional e CTA.
2. **Problema:** trabalho invisível antes da resposta.
3. **Primeira passagem:** trabalho que o sistema prepara antes da equipa.
4. **Personalização:** mesma pergunta, três operações.
5. **Controlo:** o que chegou / o que a equipa recebe; caso claro e decisão humana.
6. **Implementação:** operação compreendida, confirmada e configurada.
7. **Prova:** registo operacional real, contextualizado.
8. **CTA:** avaliação da loja.

Esta sequência não obriga a oito grandes secções. Na fase de protótipo, avaliar o que necessita de presença na homepage e o que pertence a páginas secundárias. Não regressar por defeito a uma homepage interminável.

## 13. Hero e conversão

O Hero deve explicar suficientemente o produto em cerca de dez segundos: para quem existe, o que prepara, como se adapta à operação da loja e qual o próximo passo. Deve mostrar operação, transmitir personalização e distinguir-se de automação genérica. A IA não domina a área inicialmente visível.

O CTA tem acesso imediato. Evitar a composição genérica copy-left / AI-object-right; usar o envelope quando a sua função for compreensível. Nenhuma headline ou geometria está escolhida.

Direções de copy ainda abertas: «A sua loja já tem uma forma própria de responder.» e «A operação da sua loja, posta a trabalhar.»

O CTA principal continua ligado à **avaliação da loja**, com «Avaliar a minha loja» como direção atual a testar. «Começar a ficha da minha loja» permanece uma hipótese de formulação, dependente de testar clareza para novos visitantes e risco de parecer onboarding ou criar expectativa de self-service. Não está congelada.

## 14. Exclusões e teste anti-Frankenstein

Ficam rejeitados como identidade total: scrollytelling cinematográfico longo de Antes da Resposta; loja física/balcão; helpdesk UI; AI agent; dashboard-first; arquivo burocrático literal; Digital Mailroom literal; envelope como espetáculo sem produto. Contributos conceptuais só continuam quando servem as funções delimitadas na secção 2.

Antes de qualquer protótipo, perguntar:

> Existe uma ideia-mãe clara que explica todas as decisões visuais?

A resposta deve continuar a ser: **«A operação específica da loja determina como o sistema prepara o trabalho.»**

Se uma nova secção exige outra metáfora para funcionar, questionar a sua existência. A revisão deve confirmar que personalização governa a experiência, o problema permanece narrativa, Passagem explica entrega/controlo e O Balcão não se tornou identidade. O envelope continua importante e a direção cromática permanece direcional. Não há uma quarta direção.

## 15. Questões abertas e próxima fase

Continuam abertos: headline e copy finais; paleta exata e hexadecimais; fontes; logo/favicon finais; geometria do Hero; distribuição exata light/dark; layout; arquitetura homepage/páginas, navegação e número final de páginas; comportamento final do envelope; timing final de motion. Estas escolhas pertencem às fases seguintes, incluindo os testes do Brand System.

**Próxima fase: Protótipo de Direção.** Âmbito limitado a Header, Hero, primeira transição e início da Signature Experience de personalização. Ainda não implementar a homepage inteira.

O objetivo é validar no browser identidade, linguagem visual, legibilidade, envelope, motion, originalidade, sensação premium e ausência de AI slop, em desktop e mobile, incluindo reduced-motion. A decisão seguinte será humana, sobre algo visível e interativo, com o teste anti-Frankenstein aplicado.

O fecho desta fase é documental. Não inclui novos conceitos, alternativas, mockups, HTML/CSS/JS ou implementação do protótipo. Os limites de claims, produto e roadmap do Master Brief continuam a aplicar-se a toda a execução futura.
