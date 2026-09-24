# Master Brand / Product Brief — Website V3

**Produto:** Mail Reply Assistant
**Estado:** fonte de verdade partilhada para todas as fases do Website V3
**Âmbito:** estratégia, narrativa, marca e limites de comunicação. Não define design, layout, tipografia nem arquitetura final de páginas.

> **Emenda de 2026-09-24 — [Launch Feature Set V1](../decisoes/2026-09-24-launch-feature-set-v1.md)**, aprovada pelo responsável do projeto na mesma data. O website de lançamento representa o produto no estado de Launch, e cada claim só é publicada quando o gate técnico da capacidade fecha, com evidência (LAUNCH COPY READY → PUBLICATION READY). Para esse site, a matriz de claims canónica é a do [Product Vision §N](../product/PRODUCT-VISION-WEBSITE.md). Muda, neste brief:
>
> - **§6.2 e §20C:** onboarding self-service, gestão da loja e do conhecimento pelo lojista (estado, pendentes, utilização), o ciclo que propõe alterações para aprovação (versão mínima) e o teste antes de ativar deixam de ser «nunca vender»: passam a claims de Launch, sujeitas a gate. Continuam fora: Gmail e outros fornecedores de email, outras plataformas, multi-idioma, envio autónomo e editor livre da KB;
> - **§8 e §9:** a entrada é por convite ou lista de espera, e o CTA mantém-se «Avaliar a minha loja». Depois de entrar, a experiência é tão self-service quanto o produto permitir, e o site de Launch não descreve a fase inicial como implementações acompanhadas. Preços continuam proibidos; o pricing está por decidir;
> - **§6.1 e §20A:** «acesso restrito à caixa de apoio» não é canónico para o Launch. A claim descreve o comportamento («Trabalha apenas na caixa de apoio configurada»), com copy final no gate de M3;
> - **§21, pontos 6, 7 e 9:** a separação entre presente e roadmap passa a fazer-se pelo publication gate; a matriz do Launch é a do Product Vision §N; o CTA de avaliação mantém-se.
>
> Tudo o resto deste brief continua em vigor.

## 0. Como usar este documento

Este brief existe para que agentes independentes (Codex, Kimi, Claude, Framer ou outros) criem propostas diferentes **sem interpretarem de forma diferente** o produto, o problema, a audiência, os limites de comunicação e a personalidade da marca.

Convenções usadas ao longo do documento:

- **FACTO** — verificado no código ou na documentação técnica do repositório.
- **DECISÃO** — orientação estratégica congelada neste brief; não reabrir sem aprovação humana.
- **ABERTO** — deliberadamente não decidido; pertence à Creative Exploration.

O website atual (V2) é fonte de factos sobre o produto, **não** referência estética. Ver secção 15.

---

## 1. O que é o produto

**DECISÃO.** O Mail Reply Assistant é um **sistema de operações de atendimento por email para lojas e-commerce**.

Ele faz a primeira passagem da caixa de entrada:

1. filtra o que não precisa de atenção (newsletters, automáticos, notificações);
2. interpreta o pedido do cliente;
3. reúne contexto — o fio da conversa, compromissos anteriores, dados da encomenda quando disponíveis;
4. consulta as regras e o conhecimento confirmados da loja;
5. prepara uma resposta quando é seguro;
6. ou prepara e encaminha o caso para uma pessoa quando exige intervenção humana.

**A IA é uma tecnologia dentro do motor. Não é a categoria da marca.** O produto não é "um chatbot", "um bot de IA", "um AI agent", "uma automação para Outlook" nem "uma ferramenta que escreve emails". O valor não está em gerar texto — está em executar o trabalho de contexto que precede cada resposta.

A configuração por loja é parte central do produto (secção 3): sem ela, o produto seria apenas mais um gerador de respostas genéricas.

**Visão de longo prazo:** ser a automação de atendimento por email para e-commerce independente do fornecedor de email e adaptável a qualquer loja. A comunicação pública, porém, só apresenta como comprovado o que existe hoje (secção 6).

---

## 2. O problema que resolvemos

**DECISÃO — tese central.** À medida que uma loja online cresce, o suporte ao cliente cresce com ela. Lojas pequenas e médias acumulam:

- emails por responder e respostas demoradas;
- as mesmas perguntas repetidas todos os dias;
- procura constante de encomendas, políticas e conversas anteriores;
- conhecimento operacional dependente da memória de pessoas específicas;
- respostas inconsistentes entre pessoas e entre dias;
- horas de pessoas valiosas gastas dentro da caixa de email.

Uma resposta final pode demorar segundos a escrever. O que consome tempo é o trabalho invisível antes dela:

> ler → perceber a intenção → consultar o histórico → procurar a encomenda → confirmar a política → verificar exceções → decidir → escrever → rever.

Ideia de mensagem a preservar (sem obrigar a uso literal): **"A resposta demora 30 segundos. Chegar até ela é que demora."**

O custo do suporte inclui interromper outro trabalho, procurar informação, recordar regras, verificar exceções e decidir — não apenas escrever.

Quando o suporte fica para trás, o risco é comercial: pode aumentar o risco de perda de confiança, oportunidades de venda perdidas, clientes que não regressam ou avaliações negativas. **Comunicamos estas consequências como risco/potencial, nunca como causalidade medida ou resultado garantido. Não inventamos percentagens nem estatísticas que não existam.**

O problema não é "responder emails demora tempo". É: **prestar um bom atendimento exige contexto, consistência e atenção — e esse trabalho cresce juntamente com a loja.**

---

## 3. Personalização por loja é o core do produto

**DECISÃO.** Esta tese nunca pode aparecer como feature secundária:

> Cada loja tem uma operação diferente. A automação deve adaptar-se à loja — não obrigar a loja a adaptar-se à automação.

**FACTO.** A implementação por loja configura, entre outros: políticas de entrega, portes, devoluções (prazos e quem paga), reembolsos, garantias, exceções, saudação, assinatura, tratamento (você/tu), tom, expressões a evitar, temas que vão sempre para uma pessoa, limiar de urgência, coisas que a loja nunca promete, integrações e tolerância ao risco. O formulário de onboarding do próprio website está organizado exatamente por estes blocos.

**FACTO.** O processo de admissão reflete esta tese: leitura de emails reais já resolvidos antes de perguntar seja o que for, ficha de operação com proveniência (cada regra fica "indicada" até ser confirmada por uma pessoa, com nome e data), modo de ensaio antes de produção, go-live decidido por humanos.

A marca não deve transmitir "liga a caixa e a IA começa a responder como todas as outras". Deve transmitir algo próximo de: **"configuramos uma automação à volta da forma como a sua loja realmente trabalha."**

Ideias conceptuais a preservar (a expressão final pertence à fase criativa):

- "A sua loja não responde como todas as outras. A automação também não devia."
- "Automatizamos o trabalho repetitivo. Adaptamos o resto à sua loja."

A personalização também sustenta o modelo comercial: implementação inicial, configuração específica, acompanhamento e mensalidade existem porque há trabalho real de compreender e codificar cada operação.

---

## 4. Automação + controlo humano

**DECISÃO.** Não vendemos "autonomia máxima". Vendemos **menos trabalho manual sem abdicar do controlo**.

**FACTO.** Hoje a aplicação cria rascunhos na caixa da loja; a equipa revê e envia. Os temas definidos pela loja como sensíveis são encaminhados para pessoas. A aplicação não possui a permissão técnica de envio (`Mail.Send` nunca foi pedida) — não é uma regra contornável, é uma permissão que não existe.

Mensagens duradouras:

- **"A equipa mantém o controlo."**
- **"As regras não mudam sem aprovação humana."**

Cuidados de formulação:

- Não transformar "nunca envia" numa promessa eterna — o roadmap pode permitir autonomia aprovada por categoria no futuro.
- Não dizer "não aprende" — o princípio duradouro é o da aprovação humana, que continua válido se existir um ciclo que proponha alterações para aprovação.

O controlo humano é uma **vantagem comercial**, não um disclaimer: reduz risco, mantém a responsabilidade onde deve estar, permite introduzir automação progressivamente e torna seguro começar.

---

## 5. Consistência operacional

**DECISÃO.** Valor complementar ao ganho de tempo: a automação aplica de forma consistente as regras e o conhecimento confirmados da loja.

Formulações adequadas:

- menos dependência de ter todas as políticas na cabeça de alguém;
- as mesmas regras disponíveis ao preparar cada resposta;
- menos variação causada por pesquisa manual ou memória individual;
- contexto reunido de forma consistente, em todos os casos.

Formulações proibidas: "elimina erros", "garante respostas corretas", "nunca falha", "não inventa".

---

## 6. Presente vs. visão — não misturar

> Para o site de Launch: ver a emenda de 2026-09-24 no topo deste documento.

**DECISÃO.** Toda a comunicação distingue o que está comprovado hoje do que é visão. A compatibilidade atual **não** define o limite conceptual do produto: não somos "uma ferramenta para Outlook" nem "uma app Shopify" — são as integrações comprovadas de hoje, dentro de uma visão provider-agnostic.

### 6.1 Comprovado hoje (FACTO)

- **Email:** Microsoft 365 / Outlook via Microsoft Graph (OAuth, acesso restrito à caixa de apoio por política de aplicação).
- **Rascunhos, não envio:** cria rascunhos de resposta; a equipa revê e envia. Sem permissão de envio.
- **E-commerce:** Shopify em leitura (estados de pagamento/expedição, rastreio, data de entrega, prazo de devolução calculado). Resolução de identidade do cliente em código, com níveis de confiança — dados de encomenda só são revelados com correspondência forte.
- **Língua:** atendimento em português europeu (PT-PT).
- **Triagem:** regras determinísticas descartam newsletters e correio automático antes de qualquer chamada de IA.
- **Contexto:** lê o fio da conversa e regista compromissos anteriores.
- **Conhecimento da loja:** base de conhecimento, políticas, voz e regras configuradas por loja.
- **Escalação:** categorias definidas encaminham para pessoas, com contexto reunido e resposta de retenção preparada.
- **Onboarding estruturado:** análise de emails reais, ficha confirmada por humanos, verificação da base de conhecimento.
- **Modo de ensaio:** a primeira ativação é mecanicamente impedida de entrar em produção sem período de ensaio.
- **Isolamento por loja:** uma instalação, uma base de dados e um agendamento por loja.
- **Guardrails:** 22 controlos documentados em quatro níveis (prompt, esquema, código, infraestrutura).

### 6.2 Visão / roadmap — nunca vender como presente

- Gmail / Google Workspace e outros fornecedores de email;
- WooCommerce, PrestaShop, Magento e outras plataformas de comércio;
- suporte multi-idioma;
- autonomia por categoria (envio sem revisão em categorias aprovadas);
- painel de operação / dashboards (custo, latência, qualidade);
- editor self-service da base de conhecimento;
- arquitetura central multi-inquilino e faturação por utilização;
- learning loop que proponha alterações para aprovação humana;
- onboarding self-service.

**VISION / ROADMAP — NÃO IMPLEMENTADO / NÃO PROMETER.** Os itens seguintes não foram encontrados como capacidades implementadas no repositório. Foram aprovados pelo dono do produto como visão estratégica/roadmap — não são FACTO técnico do repositório e não entram na secção "Podemos dizer agora":

- **Replay / Simulation:** testar alterações sobre emails históricos antes de colocá-las em produção;
- **Confidence + Escalation:** explorar mecanismos para reconhecer casos duvidosos/estranhos e encaminhá-los para uma pessoa, sem apresentar hoje um "confidence score" como capacidade;
- **Audit trail / diffs:** histórico pesquisável das alterações relevantes, decisões e diferenças;
- **Runtime Context Optimization / Selective KB Loading:** reduzir custo/tokens carregando apenas o contexto necessário para cada caso (por exemplo KB seletiva por categoria, histórico seletivo da thread, dados mínimos da plataforma e caching apropriado).

O Website V3 pode ser concebido de forma a não bloquear estas evoluções — incluindo os itens de visão acima (em particular: a marca não deve precisar de reposicionamento quando Gmail chegar). Não as pode prometer.

---

## 7. Prova real

**DECISÃO.** A prova pública principal são duas métricas simples, já documentadas, de uma operação real:

- **137 de 182 rascunhos analisados foram enviados sem alterações (~75%).** Medido a 03/09/2026 sobre casos comparáveis.
- **94% das escalações analisadas chegaram à equipa com uma resposta já preparada.** Medido a 01/09/2026 sobre 216 escalações.

Contexto obrigatório sempre que estas métricas aparecem em comunicação pública: **resultados iniciais, de uma única loja real de e-commerce**, num período específico de medição (manter período/data e dimensão/amostra quando relevantes); **não são garantia de desempenho noutras lojas.**

**DECISÃO — anonimato por defeito.** Não assumimos autorização para identificar o cliente em comunicação pública. Por defeito usa-se "uma loja real de e-commerce" ou equivalente. O nome da loja só pode ser publicado com autorização explícita do cliente. Internamente, a proveniência (tripat3s, em produção desde 26/08/2026) continua clara nas fontes e na documentação técnica.

Reservados à documentação técnica/case study (não usar como claims de homepage): 91% recall, 91% precision, "0 clientes perdidos" — são métricas de um banco de ensaio sintético (23 casos delicados), não de produção.

A prova deve parecer operacional, concreta, verificável e sóbria. O objetivo é mostrar que **isto já saiu do conceito e correu numa operação real** — não impressionar com números.

---

## 8. Modelo comercial atual

**DECISÃO — direção geral:**

1. preço inicial de implementação/configuração;
2. mensalidade recorrente de operação e acompanhamento;
3. possível componente variável ligada à utilização de IA — **ainda não fechada**.

A implementação inicial justifica-se por trabalho real: compreender a operação, confirmar regras, configurar, integrar, testar em ensaio e validar. Valores concretos aparecem apenas em proposta, após avaliação.

Proibido inventar ou assumir: valores, desconto de fundador, preço vitalício, número artificial de vagas, pacotes/limites de tokens. Não usar "beta" como posicionamento. A fase inicial pode ser descrita como **um número limitado de implementações acompanhadas, com proximidade a quem constrói o produto**.

---

## 9. Objetivo comercial do website

**DECISÃO.** O site deve fazer um potencial cliente pensar rapidamente:

> "Isto tira trabalho da minha caixa sem eu perder o controlo."

Nos primeiros segundos deve perceber: qual é o problema; o que o produto faz; para quem é; porque não é uma automação genérica; porque a personalização importa; porque é seguro experimentar; qual é o próximo passo.

**CTA principal: avaliação da loja/operação.** O website gera e qualifica leads para uma implementação acompanhada — não vende checkout nem self-service neste estágio.

A homepage não precisa de explicar cada detalhe técnico. Deve criar compreensão, criar desejo, estabelecer confiança, provar que existe substância e conduzir ao próximo passo.

---

## 10. Personalidade da marca

**DECISÃO.**

A marca é: operacional, precisa, inteligente sem se exibir, humana, segura, premium sem luxo artificial, moderna, confiável, específica de e-commerce, construída por pessoas que percebem processos reais, configurável, cuidadosa, eficiente.

A marca não é: hype, futurismo gratuito, "AI magic", autonomia irresponsável, startup genérica, template de landing page, hacker/cyberpunk, chatbot divertido, empresa gigante fictícia, agência genérica de automações.

A tecnologia deve parecer **infraestrutura invisível ao serviço da operação**.

---

## 11. Anti-"AI slop" — não negociável

**DECISÃO.** O Website V3 foge deliberadamente da estética genérica de sites de IA. Não usar como linguagem dominante:

- orbs luminosos, partículas sem significado, "agent sparkles";
- gradientes roxo/azul genéricos, glow excessivo, glass cards infinitos;
- circuitos/fios futuristas decorativos;
- dashboards falsos sem função;
- dezenas de pills/badges; grelha repetida de 3 cards em todas as secções;
- slogans grandiosos sem informação; "AI-powered" como argumento principal;
- excesso de uppercase técnico;
- animações que só existem para impressionar;
- copy enorme à esquerda + objeto AI genérico à direita, só porque é padrão;
- qualquer estética que pudesse ser aplicada sem alterações a outra startup de IA.

Critério de existência para qualquer elemento: se não explica, demonstra, orienta ou reforça a identidade — questiona-se se deve existir.

---

## 12. Ativo visual: o envelope/carta 3D

**FACTO + DECISÃO.** O website atual inclui um envelope com carta em 3D, de geometria totalmente procedural (Three.js local, sem modelo importado, ~3.4k triângulos, fallback SVG em mobile). É considerado **um ativo de marca promissor e deve ser explorado na fase criativa** — pode tornar-se uma assinatura visual da marca.

Direções a explorar (sem fixar implementação): email a entrar; carta a sair; percurso; triagem; carimbos/estados; routing; resposta preparada; entrega a uma pessoa; transformação ao longo do fluxo.

O ativo **não** obriga a preservar composição, posição, iluminação, animação, contexto visual, relação com a copy ou comportamento de scroll atuais. "Digital Mailroom" é uma possibilidade criativa, não uma direção decidida. O envelope pode ser reinterpretado radicalmente.

Também registado como **ABERTO**: o icon/logo atual deve ser reconsiderado; o favicon deve ser reconsiderado; header/navigation atuais devem ser reconsiderados. Ambição: uma identidade reconhecível mesmo sem o nome visível.

---

## 13. Princípios de motion

**DECISÃO.**

Motion deve: explicar; demonstrar; revelar relação causa→efeito; responder à interação do visitante; ter comportamento físico e intencional; reforçar o produto; respeitar `prefers-reduced-motion`; funcionar sem prejudicar mobile.

Motion não deve: atravessar copy sem propósito; esconder conteúdo; existir como espectáculo; cansar a página; comprometer acessibilidade ou legibilidade; transformar o site numa demo técnica.

Nota histórica: a animação do V2 em que a carta saía do envelope e acompanhava parte do percurso é considerada uma **ideia interessante perdida** — não é obrigatório restaurá-la literalmente, mas a Creative Exploration deve decidir se existe uma forma melhor e mais segura de recuperar essa narrativa de percurso.

---

## 14. Referências — princípios, não cópia

Inspiramo-nos em qualidades, nunca em superfície:

- **Clay** — metáfora visual própria; a experiência demonstra o produto;
- **Linear** — disciplina, hierarquia, produto como protagonista;
- **Stripe** — categoria forte, prova, confiança;
- **Mercury** — tarefas concretas e linguagem de negócio;
- **Framer** — interação e apresentação visual.

Não copiar layouts, identidade, paletas, headlines, componentes ou animações. O objetivo é algo reconhecível como Mail Reply Assistant. Estas referências são critérios de qualidade, não uma direção estética obrigatória.

---

## 15. Como tratar o Website V2

**DECISÃO.** O V2 é fonte de **factos** sobre produto, funcionalidades, integrações, claims, formulários e onboarding. As suas **decisões visuais** são apenas uma solução anterior, aberta a substituição.

Não assumir como preservados: layout, hero, estrutura de secções, estilo dark/glow, navegação, tipografia, arquitetura da homepage, composição "copy à esquerda + 3D à direita", fundo escuro, padrões de cards/labels/grids/microcopy.

A pergunta do V3 não é "como melhorar o V2". É: **qual seria a melhor identidade e experiência digital para este produto se definíssemos a marca hoje, sabendo tudo o que aprendemos?** Nada sobrevive por inércia — só por justificação objetiva.

---

## 16. Princípios de copy

Copy deve: falar de problemas concretos; mostrar consequências; usar linguagem de negócio normal; explicar antes de impressionar; ser específica; transmitir confiança; ser curta quando pode ser curta; mostrar o trabalho invisível que o produto remove; explicar a personalização de forma concreta.

Evitar: jargão de IA; "revolutionize", "unlock", "transform your workflow"; buzzwords que não correspondem ao produto ("agentic", "confidence score"); frases que podiam pertencer a qualquer SaaS; claims absolutos ("não inventa"); promessas não medidas; "potenciar equipas"; entusiasmo artificial.

O produto deve soar competente — nunca desesperado por impressionar.

---

## 17. Oportunidades registadas para a Creative Exploration

Não são decisões; são matéria estratégica a explorar.

**Demonstração de personalização.** Mostrar que a mesma pergunta exige comportamentos diferentes em lojas diferentes. Exemplo conceptual: "Posso devolver este artigo?" → Loja A: 30 dias, portes pagos pela loja. Loja B: 14 dias, portes pagos pelo cliente. Loja C: produto personalizado, encaminhar para a equipa. Mensagem: *"A mesma pergunta. Três operações diferentes."* Isto pode demonstrar personalização melhor do que qualquer lista de features.

**Narrativa do problema (sequência reorganizável):** a loja cresce → a caixa cresce com ela → responder bem exige mais do que escrever → o trabalho de contexto repete-se todos os dias → o Mail Reply Assistant faz essa primeira passagem → cada loja é configurada de forma diferente → a equipa mantém o controlo → resultados reais demonstram potencial → a implementação transforma regras e operação numa automação específica.

---

## 18. Arquitetura do website — questão aberta

**ABERTO.** Não assumir que o V3 é uma única homepage longa. A fase criativa deve avaliar homepage única vs. site de produto com páginas (produto, implementação, resultados/case study, segurança, preços quando definidos), pesando clareza, conversão e complexidade. Nenhuma arquitetura está fechada neste brief.

---

## 19. Grelha de avaliação de propostas criativas

Escala 1–5 por critério. **1 = fraco/incompatível** (falha o critério ou contradiz o brief); **3 = aceitável** (cumpre sem distinguir); **5 = excelente/distintivo** (cumpre de forma memorável e própria). Pontuação máxima: 80.

| # | Critério |
|---|---|
| 1 | Explica o produto em ~10 segundos |
| 2 | Vende primeiro o problema/resultado, não a IA |
| 3 | Comunica personalização por loja |
| 4 | Diferencia-se de sites AI/SaaS genéricos |
| 5 | Usa motion com significado |
| 6 | Aproveita ou supera o ativo do envelope 3D |
| 7 | Parece profissional/premium |
| 8 | Transmite segurança e operação real |
| 9 | Memorável sem ser gimmick |
| 10 | Funciona em desktop e mobile |
| 11 | Implementável no stack atual (site estático HTML/CSS/JS + Three.js local, Cloudflare Pages/Functions/D1) |
| 12 | Não compromete onboarding/API/Cloudflare existentes |
| 13 | Suporta evolução futura (Gmail/outros providers) sem reposicionamento da marca |
| 14 | Conduz claramente à avaliação da loja |
| 15 | Demonstra que existe produto real por trás do marketing |
| 16 | Reconhecível como Mail Reply Assistant sem depender do logo |

---

## 20. Claims matrix

> Para o site de Launch, a matriz canónica é a do [Product Vision §N](../product/PRODUCT-VISION-WEBSITE.md) (emenda de 2026-09-24 no topo deste documento).

### A. Podemos dizer agora

- Liga-se à caixa de apoio em **Microsoft 365 / Outlook** (via Microsoft Graph, acesso restrito à caixa de apoio).
- **Prepara rascunhos** de resposta; a equipa revê e envia.
- Consulta **encomendas Shopify em leitura** (estado, rastreio, entrega, prazos de devolução).
- Atende em **português europeu**.
- Cada loja é **configurada individualmente**: políticas, devoluções, voz, tom, regras de escalação, integrações.
- **Filtra** newsletters e correio automático antes de qualquer processamento de IA.
- **Encaminha** para uma pessoa os temas definidos pela loja — com contexto reunido e resposta de retenção preparada.
- **Modo de ensaio** antes de produção; go-live decidido pela equipa.
- Hoje, a aplicação **não tem permissão técnica para enviar email**.
- A implementação inclui **análise de emails reais** da loja e confirmação humana das regras.
- As duas métricas da secção 7 — sempre com o contexto obrigatório.

### B. Precisa de contexto / ressalva

- "137 de 182 (~75%)" e "94%" — só com: resultados iniciais, uma loja real de e-commerce (anónima por defeito; nome só com autorização explícita do cliente), período de medição, sem garantia de replicação.
- "Poupa tempo" — qualitativo; estimativas de horas são ilustrativas, nunca medidas por cliente.
- "Seguro" / "controlado" — explicar com controlos concretos (rascunhos, ensaio, escalação, permissões), não como adjectivo vazio.
- "A equipa mantém o controlo" — verdadeiro hoje; formular como princípio de produto, não como garantia arquitetural eterna.
- "As regras não mudam sem aprovação humana" — princípio duradouro; não o estender a "não aprende".
- "Outras plataformas/fornecedores" — apenas como limite factual ("Ainda não. Nesta versão, Microsoft 365 / Outlook e Shopify."), nunca como compatibilidade existente nem como "avaliado caso a caso", que sugere implementação artesanal (emenda de 2026-09-24).
- 91% recall/precision e "0 clientes perdidos" — apenas em documentação técnica, identificados como métricas de banco de ensaio.

### C. Não podemos dizer ainda

- Gmail / Google Workspace ou qualquer outro fornecedor de email.
- WooCommerce, PrestaShop, Magento ou outra plataforma de comércio.
- Suporte multi-idioma.
- Envio autónomo de email; autonomia por categoria.
- "Aprende sozinho" / melhoria automática sem humanos.
- Dashboards, painel de operação, editor self-service.
- "Elimina erros", "garante respostas corretas", "nunca falha", "não inventa".
- Estatísticas de retenção, vendas recuperadas ou avaliações.
- Preços, descontos, vagas limitadas artificiais, pacotes de tokens.
- "Beta", self-service, checkout.
- Qualquer garantia de desempenho noutras lojas.

---

## 21. Decisões congeladas

1. O problema comercial central: o trabalho de contexto do suporte cresce com a loja.
2. A definição do produto: sistema de operações de atendimento por email para e-commerce.
3. IA como tecnologia, nunca como categoria da marca.
4. Personalização por loja como core do produto e do modelo comercial.
5. Controlo humano como benefício, com formulações duradouras.
6. Separação rigorosa entre presente comprovado e roadmap.
7. Claims permitidos (matriz da secção 20).
8. Prova pública aprovada: as duas métricas, com contexto obrigatório.
9. Direção comercial: implementação + mensalidade (+ variável por definir); CTA = avaliação da loja.
10. Personalidade da marca (secção 10).
11. Rejeição consciente de AI slop (secção 11).
12. Envelope/carta 3D como ativo a explorar na fase criativa.
13. Compatibilidade atual não define o limite futuro da marca.

## 22. Questões deliberadamente abertas para a Creative Exploration

Estas perguntas não bloqueiam o brief — são precisamente o que a fase seguinte deve explorar:

- direção final do logo; favicon;
- light / dark / híbrido;
- tipografia;
- direção final do hero;
- metáfora visual vencedora ("Digital Mailroom" ou outra);
- papel final do envelope 3D e comportamento preciso da animação da carta;
- localização e tratamento das métricas;
- arquitetura final: homepage única vs. páginas secundárias;
- naming público da categoria;
- grau de editorial vs. software/product UI;
- navegação final;
- quanto mostrar do produto real;
- como demonstrar a personalização;
- como representar o controlo humano sem parecer limitação.

---

*Fontes principais: `website/content/product.js`, `website/content/commercial.js`, `website/content/onboarding.json`, `website/README.md`, `website/REVIEW.md`, `website/scenes/hero.js`, `correio/outlook.py`, `comercio/shopify.py`, `docs/template/admissao-de-uma-loja.md`, `docs/case-study/tripat3s/` (capabilities, escalation, evaluation, limitations, roadmap).*
