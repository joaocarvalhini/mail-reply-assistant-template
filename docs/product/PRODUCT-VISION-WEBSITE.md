# Visão de produto para o website — Mail Reply Assistant

> **Estado: DRAFT · HUMAN DECISIONS RECORDED — P1–P6**
>
> Documento estratégico de trabalho, criado a pedido do utilizador na sessão de 23/09/2026. As decisões
> humanas P1–P5 foram registadas a 24/09/2026 (secção P), e a P6 (Launch Feature Set V1) na mesma data.
> Distinguem-se dois níveis:
>
> - **APROVADO PARA PROTÓTIPO:** pode ser explorado no protótipo experimental C1. Não é identidade final.
> - **APROVADO PARA PRODUÇÃO:** pode ir para o site público. Desde a P6, é o estado **PUBLICATION READY**
>   da Publication Matrix (secção N). **Nada neste documento tem hoje este nível**, exceto os claims
>   marcados SIM, que já eram publicáveis.
>
> **Claridade está aprovada para protótipo, não como identidade final.** O documento não altera o Master
> Brief, a Creative Direction, a arquitetura da beta nem o roadmap. A P6 tem registo de decisão próprio,
> que os emenda no seu âmbito.

| | |
|---|---|
| **Data** | 2026-09-23 · decisões registadas a 2026-09-24 |
| **Base factual** | Código, decisões e arquitetura em `main @ bb8faf7`. Protótipo R1 em `feat/website-v3-direction-prototype @ 7caadba`. Pesquisa externa a 23/09/2026 (secção S). |
| **Marcadores** | **FACTO** verificado, com referência · **INFERÊNCIA** · **PROPOSTA** deste documento · **DECISÃO** aprovada, com proveniência · **HISTÓRICO** |
| **Estados** | **A** disponível em operação · **A-op** disponível só como ferramenta ou serviço do operador · **T-beta** aprovado e planeado até à beta convidada · **T-road** direção de roadmap, sem data, fora da beta · **I** ideia não comprometida · **N** interno / infraestrutura |

T-beta e T-road são as duas metades do TARGET. T-beta tem decisão registada, macro e caminho crítico
(`docs/architecture/BETA-ARCHITECTURE.md`, em `main`). T-road é direção escrita no `ROADMAP.md` ou no
Master Brief §6.2, sem data e explicitamente fora da beta.

---

## 0. Resumo

1. **O produto não é «uma IA que prepara respostas».** Transforma a forma como a loja trabalha em
   conhecimento explícito, confirmado e testado, e usa-o para preparar cada email até ao ponto em que só
   falta a decisão humana. O rascunho é a última camada.
2. **Definição proposta:** «O Mail Reply Assistant aprende como a sua loja trabalha e prepara cada email
   de apoio até ao ponto em que só falta a decisão da sua equipa.» Hoje publica-se com «aplica as regras
   que a sua loja confirmou» em vez de «aprende».
3. **Categoria explícita no C1:** «Atendimento por email para lojas online». **Headline a testar:** «Cada
   email de cliente, preparado como a sua loja o trataria.» **Linha de marca a testar:** «Tudo até à
   decisão.» «Atendimento preparado» fica como conceito secundário, não congelado (P2).
4. **Seis pilares:** Conhece a loja · Conhece cada caso · Sabe quando parar · Prepara, a equipa decide ·
   Melhora com prova · A loja conduz.
5. **O site atual subvende** o conhecimento com origem e confirmação, a identidade provada em código, as
   paragens com causa, a memória de compromissos, a melhoria governada e o self-service.
6. **Frutiger Aero** vale pelos princípios: otimismo humanista, legibilidade, translucidez que mostra o
   mecanismo, luz que revela, material = estado. É tóxico nos símbolos (céu, água, bolhas, brilho) e nas
   cores: o azul e o verde do Aero são as cores do Outlook e da Shopify, os dois hosts do produto.
7. **Territórios:** Claridade · Limiar · Ficha Viva. **Claridade: aprovada para protótipo (P1).**
8. **Porquê:** o produto já tem uma gramática de certeza categórica em todas as camadas (desconhecido →
   indicado → confirmado; nenhuma / media / alta / exata; proposto → publicado). Claridade torna-a visível.
   A estética passa a ser consequência do modelo de dados.
9. **Hero: «O caso por dentro».** Um email de cliente com uma janela translúcida: as camadas que o sistema
   verificou entram em foco, a resposta forma-se, e o caso pára numa linha sólida, que é a decisão da equipa.
   O hero usa só papel, lente, cristal e sólido; a névoa aparece no estado «Quando pára».
10. **A matar no R1:** o split hero, o motor como caixa preta, a lima, os autocolantes rodados, «Enviar» com
    aspeto de botão e o uppercase técnico.
11. **Decisões humanas P1–P6 registadas a 24/09/2026** (secção P):
    - P1: Claridade aprovada para o protótipo C1;
    - P2: direção verbal aprovada para teste;
    - P3: produto-alvo self-service;
    - P4: ciclo de melhoria na narrativa-alvo;
    - P5: manter o nome;
    - P6: Launch Feature Set V1 — o website representa o produto no estado de Launch, e cada claim só vai
      para o site público quando o gate da capacidade fecha (secção N).

---

## 1. Divergências encontradas (factos, sem resolução)

| # | Divergência | Evidência | Consequência para o website |
|---|---|---|---|
| 1 | Este branch está 34 commits atrás de `main`. A arquitetura da beta, as decisões de 16–19/09 e a KD-4 só existem em `main`. | merge-base `cd2955f` | A verdade do produto lê-se em `main`. Os docs do website (14–15/09) não incorporam a decisão self-service-first. |
| 2 | O Master Brief (14/09) fixa «CTA = avaliação», «não vende self-service», «não usar beta». A decisão de 17/09 torna a beta **self-service-first, por convite**: setup gratuito, custo = utilização de IA, crédito comprado via Shopify Billing. | Brief §8, §9, §20C; `docs/decisoes/2026-09-17-beta-self-service-first.md` | Hoje não há contradição, porque a beta é por convite. O que o site-alvo vende ficou decidido em **P3** (self-service); a divergência entre documentos continua por resolver no Master Brief. **24/09/2026 (P6):** o Master Brief passa a apontar para a decisão Launch Feature Set V1. |
| 3 | `ROADMAP.md` §4.5 diz que a KD-4 está «pendente de integração em `main`», mas `main` = `feat/knowledge-discovery-v1` = `bb8faf7`. O §4.2 diz que o Protótipo de Direção «ainda não foi iniciado»; o R1 existe, não integrado. | `git log` | O roadmap está desatualizado. Não é corrigido aqui. |
| 4 | A descoberta a partir do website (KD-4) está construída e testada em `main`, mas **não corre com um modelo real** até haver enforcement de crédito. | Decisão KD-4, addendum de 22/09, ponto 5 | Construído ≠ disponível. Não é publicável. |
| 5 | Runtime Context Optimization: o candidato do inbox diz que não entra no roadmap; o `ROADMAP.md` (Fase 8) e o Brief §6.2 listam-no como visão. | inbox; `ROADMAP.md` | Tratado como **N**. Sem papel no site. |
| 6 | D4 pendente: no código, «enviado sem alterações» significa semelhança ≥ 90 %; o V2 diz «sem qualquer alteração». | Creative Direction §0; `medir_deriva.py` | O 137/182 fica fora de claims novos até D4. |
| 7 | D5 pendente: desde 01/09 não chega resumo de contexto à pessoa na escalação. O «você/tu» é fixo no prompt. | Creative Direction §0 | Nas escalações, não dizer «contexto reunido». Dizer «etiquetas + resposta para o cliente não ficar à espera». |
| 8 | Isolamento da caixa: hoje, permissões de aplicação + política no tenant; no alvo, OAuth delegado, cujo alcance pode exceder a caixa endereçada. | BETA §3.18, «regra de honestidade» | A formulação pública muda no estado-alvo (ver N19). Direção decidida a 24/09/2026 (P6, G): N38. |
| 9 | «Knowledge Copilot» não tem definição em `main`: só aparece de passagem numa emenda não integrada. «CustomerContext» não existe no repositório. | `git grep` em todos os refs | Classificados como **I**. |
| 10 | O control plane (M0–M2) existe só em branches não integrados, com um smoke de produção do M1 registado a 21/09. | `git log main..feat/self-service-foundation` | Self-service é T-beta em execução, não A. |

---

## A. O produto final

### A.1 Se tudo o que está aprovado estivesse feito

O lojista liga a caixa de apoio e a loja Shopify. Antes de escrever uma única resposta, o sistema lê a
loja: as páginas de políticas do site e, se o lojista autorizar, respostas que a equipa já deu. Não
transforma nada disso em regra. Propõe candidatos, cada um com a página ou o excerto de onde veio, assinala
contradições e transforma lacunas em perguntas. O lojista confirma, corrige ou rejeita.

A partir daí, cada email é preparado com o fio da conversa, o que a loja já prometeu, a encomenda (só se o
código provar que é de quem escreve), os prazos calculados em código e as regras confirmadas. Quando pode,
escreve a resposta. Quando não deve, pára, diz porquê e deixa escrita uma resposta para o cliente não ficar
à espera. Nunca envia e nunca altera uma encomenda.

Cada correção da equipa gera a pergunta «porque alterou?». A resposta torna-se uma regra candidata, ensaiada
contra casos reais antes de o lojista a publicar como nova versão, com autor, data e possibilidade de voltar
atrás. O lojista vê o que está ativo, o que está pendente, quanto usa e o que mudou.

**Em síntese:** um sistema que transforma a forma como a loja trabalha em conhecimento explícito,
confirmado e testado, e o usa para preparar cada email até ao ponto em que só falta a decisão humana.

### A.2 Definição (PROPOSTA)

- **Site, estado-alvo:** «O Mail Reply Assistant aprende como a sua loja trabalha e prepara cada email de
  apoio até ao ponto em que só falta a decisão da sua equipa.»
- **Site, publicável hoje:** «O Mail Reply Assistant aplica as regras que a sua loja confirmou e prepara
  cada email de apoio até ao ponto em que só falta a decisão da sua equipa.»
- **Site de Launch (P6):** «aprende» não é claim de Launch aprovada (N2). A linguagem de Launch descreve o
  mecanismo — propõe, a loja confirma, passa a usar — e nunca diz «aprende sozinho».
- **Roadmap:** «Sistema de conhecimento operacional para o atendimento por email de lojas online: descobre,
  confirma e testa as regras reais da loja; aplica-as a cada caso com o contexto do cliente e da encomenda;
  prepara o trabalho até à decisão humana; e só muda por alterações que a loja aprova e que foram provadas
  contra casos reais.»

### A.3 O que não é

- **Não é um gerador de texto.** O texto é a última camada.
- **Não é um agente autónomo.** Não tem permissão para enviar nem para alterar encomendas (FACTO).
- **Não é um helpdesk.** Trabalha na caixa onde a equipa já está.
- **Não é uma ferramenta de «voz da marca».** A secção «Voz» tem 14 campos num catálogo de cerca de 150; o
  resto é operação: entregas, devoluções, portes por motivo, garantias, exceções, escalação e proibições
  (INFERÊNCIA por contagem de `admissao/campos.py`; confirmar com `criar_loja.py --contagem`).
- **Não aprende sozinho.** Nada muda sem uma pessoa (FACTO de desenho; DECISÃO do Brief §4).

### A.4 Categoria

| Candidato | Veredicto |
|---|---|
| AI email writer | Vende a última camada, que é o problema desta sessão. |
| Customer support copilot | Jargão de IA; pressupõe um helpdesk. |
| Support automation | Promete autonomia; o produto vende preparação com decisão humana. |
| Operational support system / customer operations engine | Corretos, mas abstratos; soam a ERP. |
| Support intelligence layer | Jargão que ninguém procura. |
| **Atendimento preparado** (conceito secundário) | Usa o verbo real do produto e diz o que chega. Mas, sozinho, não explica a categoria a quem não conhece o produto (P2). |
| **Atendimento por email para lojas online** (categoria explícita no C1) | Diz em primeiro contacto o canal e o mercado. Não põe a IA na categoria (DECISÃO 3 do Brief). |

Decisão P2 (24/09/2026), **aprovada para teste**:

- **Categoria explícita no C1:** «Atendimento por email para lojas online.»
- **«Atendimento preparado»:** não é usado sozinho como categoria principal no primeiro contacto. Pode
  sobreviver como conceito secundário, nome de secção ou linguagem de marca, ou ser eliminado se não
  acrescentar clareza. **Não está congelado.**
- **Categoria interna:** «Sistema de conhecimento operacional e preparação de casos.»
- **Linha de marca (a testar):** «Tudo até à decisão.» A frase aguenta também o futuro: se um dia existir
  envio automático por categoria, permiti-lo continua a ser uma decisão humana.

**Nome (P5, decidido a 24/09/2026):** manter «Mail Reply Assistant», pelo menos até depois da beta. Não se
abre agora um projeto de naming. A categoria e o posicionamento podem crescer para lá do nome, mas não se
misturam na mesma fase novo produto, nova homepage, nova identidade visual e novo nome.

---

## B. Job to be done

> «Quando os emails de clientes se acumulam e cada um me obriga a procurar a encomenda, a política e o que
> já prometemos, quero que esse trabalho chegue feito e verificável, para que a minha equipa só gaste tempo
> a decidir e a enviar — sem arriscar dizer a um cliente algo que a loja não faz.»

| Dimensão | Job | Como é servido |
|---|---|---|
| Funcional | Responder depressa e certo; não perder emails; aplicar as regras sempre da mesma forma; nunca mostrar dados a quem não deve; cumprir o que se prometeu | Triagem, contexto, identidade provada em código, regras confirmadas, compromissos (A) |
| Emocional | Manter o controlo; não temer que a IA envergonhe a loja; alívio ao abrir a caixa de manhã | Sem envio, paragem na dúvida, ensaio antes de produção (A) |
| Social | A loja parece consistente; a equipa não depende da memória de uma pessoa | Regras explícitas com responsável (A) |
| Adoção | Pôr a funcionar sem técnico e ver o que vai fazer antes de o deixar trabalhar | Modo de ensaio (A); wizard e replay (T-beta) |
| Melhoria | Corrigir uma vez e não voltar a corrigir, sem escrever regras | Ciclo acompanhado (A-op); ciclo no produto (T-beta) |

**Contrata-se** para tirar o trabalho que vem antes da resposta. **Despede-se** se inventar políticas,
mostrar dados errados ou criar mais verificação do que poupa. Este último é exatamente a «precisão» do
banco de ensaio: «baixa dá trabalho a mais à equipa» (`eval.py`).

**O momento do produto é a manhã:** a caixa abre com as respostas preparadas e os casos sensíveis
etiquetados. É a âncora emocional da direção recomendada.

---

## C. Mapa AVAILABLE / TARGET / IDEA / INTERNAL

> **Launch (P6).** A classificação LAUNCH / POST-LAUNCH / INTERNAL, com as capacidades L01–L21 e os seus
> gates, é a da decisão [Launch Feature Set V1](../decisoes/2026-09-24-launch-feature-set-v1.md). Os
> estados abaixo continuam a dizer onde cada capacidade está hoje e em que plano está; onde a decisão mudou
> o alvo, a linha diz-o.

### C.1 Conhecer a loja

| Capacidade | Estado | Evidência |
|---|---|---|
| Catálogo estruturado da operação (cerca de 150 campos: entregas, devoluções, portes por motivo, garantias, pagamentos, descontos, exceções, escalação, proibições, voz, etiquetas) | A-op | `admissao/campos.py` |
| Estados por resposta: `desconhecido → indicado → confirmado` (ou `nao_aplicavel`). Um campo crítico só vai para produção confirmado, com nome e data | A-op | `admissao/campos.py` (`ESTADOS`, `ESTADO_DE_PRODUCAO`) |
| Ler emails que a equipa já resolveu antes de perguntar, sem IA («encontrei isto em três emails vossos — ainda é assim?») | A-op | `casos_antigos.py`; admissão §4 |
| Contradições na ficha (`--validar`) e na base (`verificar_kb.py`) | A-op | `criar_loja.py`, `verificar_kb.py` |
| Base de conhecimento com proveniência e data em cada regra, incluindo correções explícitas | A | case study, `knowledge-base.md` |
| Descoberta a partir do website: seleção de páginas, extração com evidência (URL, sha256, excerto), agregação, conflitos determinísticos, perguntas geradas pelo catálogo | T-beta: construída em `main`, inativa com modelo real até M3; revisão pelo lojista em M4 | `descoberta/`; decisão KD-4 |
| Descoberta a partir de emails históricos, opt-in, sempre como candidatos | POST-LAUNCH (P6, I); aprovada, por construir | decisão KD V1; `ROADMAP.md` §4.5 |
| Revisão de candidatos: aprovar · editar · rejeitar · perguntar | A-op (CLI) / T-beta (dashboard) | `descoberta/candidatos.py` |
| Readiness por categoria | T-beta (por fazer) | `ROADMAP.md` §4.5 |
| Prontidão da loja, derivada e nunca gravada | A-op / T-beta (gates do wizard) | `--prontidao`; BETA §10.3 |
| Conhecimento publicado por versão imutável, com autor e rollback como nova versão | T-beta (M5) | BETA §3.12 |

### C.2 Aprender com a operação real

| Capacidade | Estado | Evidência |
|---|---|---|
| Comparar o rascunho com o que a equipa enviou | A-op | `medir_deriva.py` |
| Agrupar edições e distinguir **lacuna** (falta a regra) de **saliência** (a regra existe mas não foi aplicada, e a correção é *menos* texto); compor a pergunta ao lojista | A-op | `aprender.py` |
| Fila de lacunas por frequência | A-op | `lacunas.py` |
| «Uma edição não é uma regra»: nada vira regra sem confirmação humana | A (princípio no código) | `aprender.py`, `lacunas.py` |
| Ciclo no produto: correção → porquê → candidato → aprovação → proposta → replay → publicação pelo lojista → melhoria confirmada | T-beta (M6) | BETA §8 |
| «Ensinar o assistente»: texto livre interpretado para campo estruturado ou candidato tipado, nunca colado no prompt | T-beta | BETA §3.17 |
| «Knowledge Copilot» como produto com nome | I (os componentes são T-beta) | menção de passagem num branch não integrado |
| Diffs e relação com resultados posteriores | T-road (Fase 7) | `ROADMAP.md` |

### C.3 Conhecer o caso

| Capacidade | Estado | Evidência |
|---|---|---|
| Fio da conversa: 8 mensagens × 800 caracteres, citação cortada, quem falou | A | `nucleo/config.py:576-581` |
| Registo de compromissos por conversa; só os pendentes entram; nunca datas inventadas | A | case study, `escalation.md` |
| Encomenda Shopify em leitura: pagamento, expedição, rastreio, data real de entrega | A (janela de 60 dias; sem stock) | `comercio/shopify.py` |
| Identidade decidida em código: `exata`/`alta` revelam, `media`/`nenhuma` não; sinais: telefone, código postal, nome completo | A | `comercio/shopify.py:211-229` |
| Prazo de devolução calculado em código, não pelo modelo | A | case study, `decision-making.md` |
| Fotografias (até 4, até 5 MB); formulários do site; respostas parciais com o resto assinalado | A | case study, `capabilities.md` |
| Stock; encomendas com mais de 60 dias | ❌ hoje (scopes); I | idem |
| «CustomerContext» como objeto | I | não existe |

### C.4 Personalização operacional

| Capacidade | Estado |
|---|---|
| Configuração por loja: prazos, portes por motivo, exceções, temas que vão sempre a uma pessoa, proibições, voz | A (via implementação) |
| A mesma pergunta produz uma preparação diferente em lojas diferentes | A (consequência); a demonstração A/B/C é ilustrativa |
| Autonomia diferente por loja | Escada de regimes (A-op/T-beta). Comportamento por categoria configurado pelo lojista (uma categoria vai sempre para uma pessoa) é LAUNCH (P6, B1, L16); envio sem revisão é POST-LAUNCH (B2) |

### C.5 Replay, simulação e rollout seguro

| Capacidade | Estado | Evidência |
|---|---|---|
| Reprocessar decisões passadas com o código de hoje, sem escrever | A-op | `reprocessar.py` |
| Banco de ensaio assimétrico: basta um «cliente perdido» para reprovar; mede recall e precisão | A-op | `eval.py` |
| Modo de ensaio obrigatório na primeira ativação | A (guarda mecânica) | `deploy/instalar-loja.sh` |
| Escada ensaio seco → ensaio com rascunhos → produção, com gates derivados | A-op / T-beta (M7) | BETA §10 |
| Replay como gate: «X de Y casos passariam a ser tratados corretamente» | T-beta (M5); LAUNCH como gate limitado no passo «Testar» (P6, A, L10) | BETA §9 |
| Replay com UI analítica; backfill ou exploração livre de todo o histórico | T-road; POST-LAUNCH (P6, A) | Fase 7 |

### C.6 Autonomia progressiva

| Capacidade | Estado |
|---|---|
| Escada de regimes | A-op / T-beta |
| Envio sem revisão em categorias aprovadas | POST-LAUNCH (P6, B2). Exigiria `Mail.Send`, cuja ausência se mantém: só com decisão nova (BETA §10.1, §16) |
| Confidence calibrada | T-road, com aviso explícito contra o «número decorativo» |
| «Full autopilot» | Não existe como direção |

### C.7 Saber parar

| Capacidade | Estado | Evidência |
|---|---|---|
| Assimetria da dúvida: entre rascunhar e escalar, escala; entre escalar e ignorar, escala | A | prompt |
| Nove causas fechadas, escolhidas como «o que teria de mudar para este email deixar de precisar de uma pessoa» | A | `nucleo/taxonomia.py` |
| Etiquetas que dizem o que fazer sem abrir («Ação na encomenda», «Já prometido», «Decisão», «Falta regra», «Identidade»; «Urgente» só quando é mesmo urgente) | A | `nucleo/taxonomia.py` |
| Resposta para o cliente não ficar à espera em 94 % das 216 escalações analisadas | A (01/09/2026) | Brief §7 |
| Nunca prometer o resultado («vamos verificar **se conseguimos**») | A | guardrail #9 |
| Não escrever quando falta conhecimento, identidade ou correspondência | A | `escalation.md` |
| Crédito esgotado: não toca na caixa e retoma onde parou | T-beta | BETA §3.19 |

### C.8 Controlo humano e segurança

| Capacidade | Estado |
|---|---|
| Sem permissão de envio, verificado | A (`verificar.py`) / T-beta (claim `scp` verificada em cada passagem) |
| Shopify só em leitura; o protocolo não tem métodos de escrita | A |
| 22 guardrails em quatro níveis, sete deles nascidos de incidentes com data | A |
| Isolamento por loja | A |
| Credenciais cifradas no control plane; o host só recebe tokens de curta duração | T-beta (N) |
| Auditoria append-only; UI de diffs | T-beta; a UI é T-road |

### C.9 Self-service

| Capacidade | Estado |
|---|---|
| Convite → claim → wizard de seis passos (Loja, Email, Shopify, Conhecimento, Testar, Ativar) | T-beta (M1 em branch não integrado) |
| Integrações ligadas pelo próprio lojista | T-beta (M3; depende da aprovação da Shopify, E2) |
| «Pendente → Aplicada»: o dashboard mostra a intenção e só o runtime confirma a realidade | T-beta |
| Ajuda contextual versionada; Support Bundle | T-beta |
| Setup Copilot («Botões executam. O Copilot explica.») | POST-LAUNCH (P6, H) |
| Utilização de IA e crédito (Utilizado · Restante) | T-beta |
| Equipa, notificações, registo aberto | T-road; POST-LAUNCH (P6). O Launch é por convite ou lista de espera (E) |

### C.10 Integrações

| | Hoje | Alvo |
|---|---|---|
| Microsoft 365 / Outlook | A (montado pelo operador) | T-beta, OAuth delegado pelo lojista |
| Shopify | A (leitura, REST) | T-beta (app pública, GraphQL; E2 externa) |
| Formulários do site | A | — |
| Gmail / Workspace | ❌ | POST-LAUNCH (P6, C; Fase 6). O Provider Readiness pode arrancar em paralelo, sem bloquear o Launch |
| WooCommerce, PrestaShop, Magento | ❌ | T-road («avaliado caso a caso») |
| Outros idiomas | ❌ (só PT-PT) | T-road |
| Helpdesks sobre a caixa | ❌ (o rascunho aparece onde ninguém olha) | não planeado |

### C.11 Interno (N): não vender como funcionalidade

Control plane e APP D1; agentes pull; comandos idempotentes; desired/effective; envelope encryption; lease
e ledger de crédito; provisionamento; abstração de fornecedores (`Correio`, `Comercio`, `Modelo`); medição
(`consumo`, `nucleo/custo.py`); cache de prompt; KB seletiva; SQLite por loja; `frota.py`.

**Regra (PROPOSTA):** vende-se a consequência honesta, nunca o mecanismo. «Configuração, estado e acessos
isolados por loja» pode ir para o site; «arquitetura pull outbound-only» não.

---

## D. Seis pilares

A proveniência («mostrar o trabalho») não é um pilar. É a assinatura transversal (J, L).

| Pilar | Problema | Capacidade | Resultado | Porque um LLM genérico não chega | Estado | Onde vive |
|---|---|---|---|---|---|---|
| **Pilar 1 · Conhece a loja** | As regras vivem na cabeça das pessoas e em páginas desatualizadas; as exceções só aparecem com um cliente à espera | Operação explícita; cada regra com fonte, responsável e data; exceções por motivo; indicado ≠ confirmado. Alvo: descoberta, contradições que viram perguntas, versões | A mesma pergunta é tratada como *esta* loja a trataria | Sabe «políticas habituais», que é exatamente o que o guardrail #1 proíbe; não distingue indicado de confirmado | A / T-beta | Hero (a regra e a sua confirmação) + home |
| **Pilar 2 · Conhece cada caso** | Cada email obriga a procurar encomenda, histórico e promessas | Fio, compromissos, identidade provada em código, prazos calculados, fotos, formulários | O contexto chega reunido, sem dados de outra pessoa | Não prova a titularidade e erra datas (visto em produção a 21/08) | A | Hero + home (vista explodida) |
| **Pilar 3 · Sabe quando parar** | O medo de a IA inventar uma política ou prometer o que ninguém decidiu | Assimetria da dúvida, nove causas, etiquetas, resposta para o cliente não ficar à espera | Os casos sensíveis chegam preparados para decidir; escalar ≠ despachar | Tende a responder sempre; não tem taxonomia de causa | A | Home, com uma sugestão no hero (a linha) |
| **Pilar 4 · Prepara; a equipa decide** | Autonomia sem limites é risco comercial | Sem envio, só leitura, ensaio obrigatório, regras só mudam com aprovação | O pior caso é um rascunho que ninguém envia; é seguro começar | Num agente, o limite é o prompt; aqui é a arquitetura | A | Hero (linha sólida) + home |
| **Pilar 5 · Melhora com prova** | As correções perdem-se, ou a IA «aprende» de forma opaca | Correções → perguntas → regras confirmadas. Alvo: replay «X de Y», versões, rollback | Melhora com a operação real, sem nada mudar em silêncio | Fine-tuning ou memória opacos; sem prova antes de ativar | A-op / T-beta | Home |
| **Pilar 6 · A loja conduz** | Depender para sempre do fornecedor não escala e deixa o lojista às cegas | Wizard, integrações, revisão do conhecimento, ensaio, ativação, utilização, versões, ajuda humana quando algo falha | Autonomia de gestão (não de envio) | — (não é diferença de IA; é de produto) | T-beta | Home («Começar») + página secundária |

Facto interno que sustenta o Pilar 5 (não publicado, ver N26): na primeira loja, a base de conhecimento passou de
61 linhas no primeiro dia para 1229 um mês depois, «quase tudo veio de casos reais» (admissão, «O que a
admissão não resolve»).

---

## E. Diferenciação

| Alternativa | O que faz bem | O que lhe falta para este trabalho | Posição do MRA |
|---|---|---|---|
| ChatGPT ligado ao email | Escreve bem e depressa | Não conhece as regras confirmadas, não prova identidade, falha em aritmética de datas e não tem paragem estruturada | O código decide os factos, o modelo julga dentro de limites, a pessoa decide as ações |
| AI writer / «brand voice» | Imita o tom | A voz é cerca de 1/10 da configuração; o erro caro é de política, não de estilo | «Não é o tom. É a operação.» |
| Macros | Consistentes e baratas | Não vão buscar a encomenda nem escolhem a regra; a exceção fica de fora | Aplica a regra certa ao caso concreto, com dados verificados |
| Helpdesk com autocomplete | Organiza e sugere | Obriga a mudar de ferramenta; a sugestão não traz o porquê | Trabalha na caixa atual; cada frase tem origem |
| «AI agent» genérico | Promete resolver sozinho | Mede o sucesso em casos fechados sem pessoas (é o discurso dominante da categoria, segundo a pesquisa de 23/09) e deixa o risco com o lojista | Mede o que chega preparado e o que pára bem |
| Sistema autónomo que executa ações | Faz o passo final | Tem poderes irreversíveis | Compreender um cancelamento ≠ cancelar; preparar a resposta sobre um reembolso ≠ emitir o reembolso |

**Posição (PROPOSTA):** «Os outros começam pela resposta. O Mail Reply Assistant começa pela operação da
loja — e termina onde começa a decisão.»

**Sobre «Não ensinamos uma IA a soar como a sua loja. Construímos um sistema que aprende como a sua loja
trabalha.»** A ideia está certa e é verdadeira no código. Como headline falha: tem 20 palavras, abre pela
negativa, põe «IA» na frente, fala de «nós» e usa «aprende», que hoje ainda é mediado pelo operador.
Alternativas para títulos de secção:

- «Não é o tom. É a operação.» (recomendada, na secção de conhecimento);
- «Soar como a sua loja é fácil. Trabalhar como ela, não.»;
- «Não imita a sua loja. Segue as regras dela.» (publicável hoje).

---

## F. O que o website atual subvende

| O que existe ou está aprovado | O que o R1 mostra | Efeito |
|---|---|---|
| Regras com origem, responsável e data | «§ Regra da loja: 30 dias», sem origem | A regra parece um campo de formulário, não trabalho confirmado |
| Identidade provada em código | «correspondência exata», numa linha | O mecanismo de segurança mais forte passa por detalhe |
| Paragem com causa e resposta preparada | Só na Loja C, abaixo da dobra | O produto parece responder a tudo |
| Memória de compromissos | Ausente | Perde-se «a loja não se esquece do que prometeu» |
| Melhoria a partir das correções | Ausente | O produto parece estático |
| Ensaio, banco assimétrico, replay-alvo | Ausente | Não se percebe porque é seguro começar |
| Descoberta da loja e self-service (alvo) | Ausente | Parece exigir um projeto à medida para sempre |
| Controlo humano por arquitetura | «só em leitura», em letra pequena | Lê-se como limitação |
| Volume (triagem grátis, etiquetas, paragens) | Um único caso feliz | Não transmite a quantidade de trabalho resolvido |

**O que mais muda a perceção quando bem explicado:**

1. A identidade é provada em código antes de o modelo ver a encomenda (A).
2. As regras têm origem e responsável; no alvo, são descobertas na própria loja e as contradições viram
   perguntas (A/T).
3. As paragens têm causa e dizem o que faltava (A).
4. As alterações são ensaiadas contra casos reais antes de publicar, com versões (T).
5. As correções viram perguntas e as perguntas viram regras, sem nada mudar em silêncio (A-op/T).
6. A loja não se esquece do que prometeu (A).

---

## G. Investigação: Frutiger Aero

### G.1 O que foi (FACTO externo)

- **Nome:** cunhado por Sofi Xian, do Consumer Aesthetics Research Institute (CARI), por volta de 2017–2018
  (as fontes divergem). Junta o tipo Frutiger ao Windows Aero.
- **Período:** cerca de 2004–2013, no design corporativo de tecnologia, na UI e na Web 2.0 («Web 2.0 gloss»).
- **Precursores e sistemas:**
  - o iMac G3 (1998), cuja caixa translúcida tornava o computador acessível, porque se via o interior;
  - o Aqua (apresentado em 2000; Jobs: «quando o vias, querias lambê-lo»);
  - o Windows Aero (Vista 2006, Windows 7 2009), um backronym de *Authentic, Energetic, Reflective, Open*,
    com Segoe UI, inspirada na Frutiger.
- **O tipo Frutiger:** desenhado a partir de 1968 («Roissy») para a sinalética do aeroporto Charles de
  Gaulle, lançado em 1976. É humanista e legível à distância e em ângulo, com «a clareza de uma seta».
- **Motivos visuais:** céus, água, relva, bolhas, peixes, auroras, bokeh, brilho, reflexos e vidro, sempre
  com otimismo tecnológico e harmonia com a natureza. A intenção era tornar a tecnologia acolhedora para
  quem não é técnico.

### G.2 Porque desapareceu

O Metro (2010–2012), o iOS 7 (2013) e o Material Design (2014) trouxeram o flat. As metáforas físicas
deixaram de ser necessárias («as pessoas já estavam confortáveis a tocar em vidro», Jony Ive). Também
pesaram o desempenho, a independência de resolução, o design responsivo e o facto de o brilho envelhecer
depressa.

### G.3 Porque regressa (2023–2026)

- nostalgia da Geração Z (ciclo de 20 anos);
- reação ao minimalismo estéril;
- eco-otimismo;
- reação ao boom da IA («o futuro que nos prometeram»);
- o Liquid Glass (WWDC 2025) voltou a tornar o vidro mainstream.

**Críticas:** a imagem gerada por IA no estilo «estraga a aura» e cria uma «narrativa histórica falsa».
Muito do revival é maximalismo atulhado, não o original, que era «detalhado mas limpo».

### G.4 Princípios, não símbolos

| Princípio a reinterpretar | Símbolo a evitar |
|---|---|
| Otimismo humanista: a tecnologia avançada torna-se acolhedora para não-especialistas | Céu, nuvens, relva, aurora |
| Translucidez que mostra o mecanismo (iMac G3: «porquê esconder como funciona?»; Nothing: «a lógica interna tornada visual») | Vidro em todos os cartões; glassmorphism |
| Luz que revela (Fluent, 2017: «a luz chama a atenção e ilumina a informação»; *Reveal*) | Lens flare, bokeh, orbs |
| Legibilidade como ética (a Frutiger era sinalética: ler depressa, sob stress) | Usar Frutiger ou Segoe como retro |
| Profundidade material para dar hierarquia | Reflexos de chão, bevel, botões de gel |
| Tactilidade que responde | Brilho em tudo |
| Tecnologia e natureza em harmonia, como calma e ar | Água, bolhas e peixes literais; arco-íris |

### G.5 Reinterpretação boa vs barata

**Boa:** princípio em vez de símbolo; contenção (poucos materiais, sempre com função); legibilidade
garantida (o Liquid Glass teve de aumentar a opacidade depois das críticas e oferece «reduzir
transparência»); nada que um designer de 2008 reconheça como seu.

**Barata:** motivos literais, brilho uniforme, imagens de IA, maximalismo, vidro sobre fundos com
movimento, e assumir o rótulo «Aero».

### G.6 Três lições laterais

1. **O azul e o verde do Aero são as cores dos hosts do MRA** (Outlook e Shopify). Copiá-los faria o
   produto parecer um plugin.
2. **O Material Design (2014) fundou-se na metáfora «papel e tinta».** A linguagem atual do R1 não é
   proprietária.
3. **O Liquid Glass tornou o vidro numa assinatura da Apple.** Vidro decorativo em 2026 lê-se como imitação.

### G.7 A hipótese «Operational Aero», mapeamento a mapeamento

| Mapeamento proposto | Veredicto |
|---|---|
| TRANSPARÊNCIA = CONTEXTO | **Ajustar:** transparência = *trabalho visível e rastreável* (proveniência), não «contexto» em geral. |
| CLAREZA = CONFIANÇA | **Manter**, trocando «confiança» por **certeza verificada**, com as categorias reais (indicado/confirmado, `exata`/`alta`…). Nunca percentagens: o produto não as tem e o roadmap alerta contra o «número decorativo». |
| DIFUSÃO = INCERTEZA | **Manter com uma regra:** o difuso aplica-se ao contentor (grão, tinta, contorno), nunca ao texto. |
| FLUIDEZ = TRANSFORMAÇÃO | **Reduzir:** a fluidez fica só nos momentos causais. Verbos ópticos em vez de água: focar, assentar, compor, parar. |
| MATERIALIDADE = ESTADO | **Manter.** É o núcleo. Acrescentar: *a decisão humana é o único material sólido.* |

**Conclusão:** os princípios servem o MRA com rigor. O produto é tecnologia complexa para não-especialistas,
precisa de mostrar o trabalho e tem estados de certeza reais. Os símbolos e as cores não servem. O rótulo
«Aero» fica como linhagem de investigação e nunca deve ser percetível pelo visitante.

---

## H. Três territórios

| | **T1 · CLARIDADE** | **T2 · LIMIAR** | **T3 · FICHA VIVA** |
|---|---|---|---|
| **Ideia** | «A operação a ficar nítida.» O sistema mostra o trabalho com o grau de certeza à vista; só a decisão humana é sólida | «Tudo até à decisão.» A marca é a fronteira entre o que o sistema prepara e o que a pessoa decide | «A sua loja, escrita.» A operação como documento vivo: anotado, citado, versionado e assinado |
| **Relação com o produto** | A gramática de certeza categórica do produto passa a ser a gramática visual | Permissões, assimetria da dúvida, causas de paragem | Base de conhecimento com proveniência, candidatos, versões |
| **Primeiros 5 s** | Título explícito; email reconhecível; camadas a ficar nítidas com a origem; resposta pronta; linha «Enviar é da sua equipa» | Uma linha atravessa o ecrã: por cima, trabalho denso; por baixo, calma e uma decisão | Uma página de regras com margens de proveniência; o email abre-a na cláusula que se aplica |
| **Hero** | «O caso por dentro» (K) | Vários emails descem pelo campo superior; resolvem-se ou param na linha com a etiqueta da causa | A ficha em grande; a cláusula destaca-se; a resposta cita-a |
| **Sistema visual** | Fundo mineral luminoso; cinco materiais; luz causal; profundidade | Grelha suíça em duas zonas; a linha como estrutura | Editorial-técnico; margens, notas, números de versão, selos |
| **Cor** | Neutros minerais, luz quente de manhã, pigmento magenta só para decisões humanas | Monocromático; uma cor abaixo da linha | Papel e tinta; um acento |
| **Tipografia** | Humanista para o sistema; serifa para a correspondência | Grotesca rigorosa num só registo | Serifa editorial dominante; sans nas notas |
| **Materialidade** | Névoa / lente / cristal / papel / sólido | Plana; a matéria é a linha | Papel, carimbo, anotação |
| **Motion** | Focar, assentar, compor, parar; depois silêncio | Queda e paragem, tensão e libertação | Escrever, sublinhar, versionar |
| **Assinatura** | A janela translúcida do caso e o limiar magenta | A linha com abertura | O selo de confirmação e a numeração de versões |
| **Mobile** | O mesmo objeto na vertical, em estratos (corte transversal) | A linha como dobra | Uma página com notas em linha |
| **Risco** | Execução: materiais mal feitos parecem baratos; desempenho; legibilidade | Abstrato e frio; comunica controlo mas não inteligência; o conhecimento fica sem casa | Editorial e institucional, o registo rejeitado a 23/09; estático |
| **Risco de tendência** | Médio (revival Aero, Liquid Glass) | Baixo | Baixo |
| **Envelhecimento** | Baixo-médio, se a translucidez for sempre semântica e discreta | Baixo | Baixo |
| **Difícil de confundir** | Sim: o conteúdo das camadas (identidade provada, regra assinada, prazo calculado, etiqueta de causa) e a regra «cor = decisão humana» não existem noutro produto | Médio: há muitas linhas; a semântica é própria | Médio: parece um produto de documentação |
| **Porque pode falhar** | Se os materiais forem lidos como «estilo vidro», se a paleta ficar fria ou se a animação virar espetáculo | Se for lido como diagrama e não como produto | Porque vende arquivo, não tecnologia |

**Eliminação.**

1. **Ficha Viva sai primeiro.** Repete o registo «editorial/institucional» que motivou esta sessão, e
   papel + tinta é a metáfora do Material de 2014. Além disso, congela num documento um conhecimento que o
   produto quer vivo.
2. **Limiar sai a seguir.** Tem a melhor ideia estrutural, mas sozinho não transmite tecnologia,
   profundidade nem vida, e deixa o «conhece a loja» sem casa.
3. **Claridade fica** e absorve a linha sem criar um Frankenstein: a linha é o ponto em que a luz (o que o
   sistema prepara) encontra a matéria (o que a pessoa decide). É a mesma ideia-mãe.

---

## I. Recomendação: Claridade

**Estado (P1, 24/09/2026): APROVADA PARA PROTÓTIPO**, não para produção nem como identidade final.

- A D3 fica reaberta **apenas no âmbito do protótipo C1**. O C1 pode experimentar nova paleta, tipografia
  e materialidade.
- O R1 @ `7caadba` continua intacto como fallback e não pode ser apagado.
- Só depois da revisão visual humana do C1 se decide se Claridade substitui a D3.
- O Frutiger Aero continua a ser **linhagem de investigação, não estilo a copiar**. A Claridade deriva dos
  princípios: tecnologia humanista, legibilidade, luz que revela, materialidade, profundidade, otimismo e
  mecanismo visível. Não se reintroduzem água, céu, bolhas, brilho à 2008, Windows Aero literal nem vidro
  decorativo. A estética continua a nascer do modelo do produto.

**Porque vence:**

- **Nasce do produto, não de uma moda.** Os estados de certeza já existem no modelo de dados: ficha,
  candidatos, identidade, configuração, versões.
- **Cumpre os seis requisitos do hero com um só objeto.**
- **Transforma «The Case» em vez de o descartar.**
- **Faz do controlo humano a parte mais viva da página:** a cor da marca pertence à decisão humana.
- **Responde literalmente a «tecnologia que devolve clareza à operação».**
- **Envelhece como a ótica e o desenho industrial, não como a moda de UI.**

**O que se perde:** a continuidade barata com o papel/tinta do R1 e a disciplina austera do Limiar. As duas
perdas são aceitáveis.

**Ideia-mãe (PROPOSTA, evolução da DECISÃO de 15/09; aprovada para protótipo em P1, não substitui ainda
a Creative Direction):**

> A operação da loja determina como o sistema prepara o trabalho — e o sistema mostra esse trabalho com
> clareza, até ao ponto em que a decisão é da equipa.

Forma curta: **«O sistema mostra o trabalho. A equipa decide.»**

**Teste anti-Frankenstein.** Cada decisão visual responde a esta ideia: os materiais mostram certeza, a luz
mostra atenção causal e a cor mostra decisão humana. A «Mesma pergunta, três operações» (DECISÃO de 15/09)
mantém-se: a regra muda e o mesmo objeto re-resolve-se.

---

## J. Claridade: o sistema

### J.1 Princípios

1. **Mostrar o trabalho.** Tudo o que o sistema prepara é visível e rastreável. A transparência mostra o
   mecanismo; não decora.
2. **A certeza tem aspeto.** Há três graus visuais (difuso, nítido, sólido), mapeados para estados reais.
   Nunca percentagens.
3. **A decisão é matéria.** Só o que é humano ou irreversível é sólido e tem cor. O sistema é luz.
4. **A luz revela e depois cala-se.** A luz marca a atenção do sistema num momento causal e depois há silêncio.
5. **A legibilidade vem primeiro.** Contraste AA sempre; texto nunca sobre blur ativo.
6. **Otimismo sem nostalgia.** Luminoso, arejado e humano; nada de céu, água, bolhas ou brilho.
7. **Densidade controlada.** Lê-se à superfície em 5 segundos e há profundidade disponível para quem a procura.

### J.2 Materiais (skeuomorfismo semântico)

| Material | Significa | Estados reais que representa | Tratamento | Nunca |
|---|---|---|---|---|
| **Papel** | Palavras humanas | Email recebido; resposta preparada | Opaco e quente; serifa | UI do sistema |
| **Lente** | Dado verificado pelo sistema | Encomenda `exata`/`alta`, entrega, fio lido | Transparente; contorno nítido de 1 px; aresta de luz; ● | Dados por provar |
| **Cristal** | Conhecimento confirmado por uma pessoa | Campo `confirmado`, candidato `aprovado`, versão publicada | Translúcido e frio; uma aresta facetada; selo «Confirmada · nome · data · fonte» | Regras só indicadas |
| **Névoa** | Existe, mas não pode ser usado | `indicado`, `a_rever`, conflito, identidade `media`, proposta por publicar | Fosco + grão ≤ 4 %; contorno suave; texto sempre legível | Esconder texto |
| **Sólido** | Decisão humana; o irreversível | Enviar, reembolsar, cancelar, aprovar, publicar, ativar; o CTA | Opaco, pigmento magenta, com peso | Estados do sistema |
| *(recuo)* | Filtrado sem custo | Newsletters e automáticos | Esmorece e sai do percurso | — |

Os materiais são sempre a codificação secundária: há sempre uma etiqueta e um glifo (acessibilidade).

**Ensino progressivo (decisão de 24/09/2026).** O sistema completo tem cinco materiais, mas o hero não os
ensina todos ao mesmo tempo:

- no caso principal (o caminho feliz), só **papel, lente, cristal e sólido**;
- a **névoa** só ganha protagonismo no estado secundário **«Quando pára»**: identidade não confirmada, regra
  em falta, conflito, informação ainda não utilizável.

O visitante aprende a gramática aos poucos, sem perceber que lhe estão a ensinar um design system.

### J.3 Paleta (OPEN FOR PROTOTYPE: hipóteses a testar no C1; valores a medir)

| Token | Hex | Papel |
|---|---|---|
| Claridade | `#F2F4F2` | Fundo: mineral frio e luminoso; não é bege |
| Pérola | `#FAFBFA` | Superfícies claras |
| Papel | `#FFFDF9` | Só para correspondência |
| Névoa | `#E4E8E5` + grão | Incerteza |
| Calcite | `#D2D8D4` | Linhas e contornos |
| Grafite | `#4B534F` | Texto secundário (≈ 7:1 sobre Claridade) |
| Tinta | `#101513` | Texto principal |
| Luz de manhã | `#FFE9C4`, só como luz e a ≤ 60 % | A atenção do sistema a passar; nunca texto nem botão |
| **Decisão** | `#D61F69`; texto pequeno `#A8154F` | **A única cor sólida:** decisão humana, CTA, linha, selo de confirmação. Branco sobre `#D61F69` = 4,93:1 (medido no R1). Sobre Claridade ≈ 4,5:1: só texto grande ou gráficos |

**Regras:** nenhuma cor de host como cor de marca (azul Outlook, verde Shopify); nada de roxo de IA, teal de
fintech ou neon. O magenta sobrevive do R1, mas com um papel novo: deixa de significar «regra» e passa a
significar **«decisão humana»**; as regras confirmadas por pessoas herdam-no no selo. A lima sai.

A paleta final **não está aprovada** (P1). Os valores acima são o ponto de partida do C1. O que se mantém
aprovado em conceito é a regra «magenta reservado à decisão humana».

### J.4 Tipografia (OPEN FOR PROTOTYPE)

**Nenhuma fonte está aprovada.** A decisão é visual e toma-se sobre o C1, não sobre o histórico. O creative
director do C1 pode testar:

- **Atkinson Hyperlegible Next** (2025, Braille Institute, 7 pesos + itálicos, variável, OFL). Hipótese
  interessante: linhagem de legibilidade como a Frutiger e glifos inequívocos (1/l/I, 0/O), o que casa com
  um produto que não pode confundir um número de encomenda, uma data ou uma identidade. Risco: parecer
  institucional, sobretudo em display.
- **Source Sans 3**, humanista discreta.
- **Mona Sans** (R1), como controlo.
- **Outra humanista claramente superior** que se encontre.

**Voz do sistema** (estados, dados, UI, títulos): uma humanista, a escolher no C1.

**Voz humana** (email do cliente e resposta): uma serifa. A **Newsreader** pode continuar se funcionar, mas
não é sagrada.
- **Regras:** frases em minúsculas, sem uppercase técnico; numerais tabulares em datas e números de
  encomenda; monoespaçada só para cadeias literais do produto; nada de Frutiger/Segoe/Myriad «retro».

### J.5 Luz

Uma única fonte de luz, vinda de cima à esquerda. O fundo tem um gradiente vertical quase impercetível (a
manhã). A luz quente passa sobre o que o sistema está a ler ou verificar e desaparece. As arestas nítidas
levam um brilho de 1 px: é o que resta do «gloss» do Aqua, com significado de *verificado*.

### J.6 Motion

| Verbo | Quando | Tratamento | Duração |
|---|---|---|---|
| Ler | O sistema lê o pedido | Luz quente sobre as palavras; aparecem as marcas ○ ● | 200–300 ms |
| Verificar | Um dado fica provado | A camada passa de apagada a nítida e ganha aresta de luz (no hero). Em «Quando pára», o que não se prova fica em névoa (sempre no contentor, nunca no texto) | 180–240 ms |
| Aplicar | Entra uma regra confirmada | O cristal assenta (mola, ≤ 2 px de excesso) e o selo desenha-se | 220–300 ms |
| Calcular | O código calcula o prazo | O resultado aparece nítido, com «=»; sem contador a rolar | 150 ms |
| Compor | A resposta forma-se | As frases chegam das camadas de origem por trajetos curtos e ficam marcadas | 300–500 ms |
| Parar | O caso chega à decisão | Assenta na linha sem ressalto; a linha acende uma vez | 200 ms |
| Recuar | Algo é filtrado | Esmorece e sai | 200 ms |
| Silêncio | Depois | Nada se mexe | — |

**Regras gerais:**

- o hero dura ≤ 2,4 s (×0,8 em mobile) e só anima uma vez;
- é interrompível (scroll ou clique levam logo ao estado final);
- há consistência espacial: as coisas voltam por onde vieram;
- nunca se usa fade + translateY como linguagem principal.

**Acessibilidade e degradação:**

- `prefers-reduced-motion` mostra o estado final, com um «ver passo a passo» opcional e sem animação;
- `prefers-reduced-transparency` mostra preenchimentos opacos com contorno;
- `forced-colors` mostra os contornos;
- sem `backdrop-filter` sobre texto e sem blur animado em áreas grandes.

### J.7 Gramática de interação

- **«Porque diz isto?»** Passar o cursor, focar ou tocar numa frase marcada acende a camada de origem (e
  vice-versa). Leitores de ecrã via `aria-describedby`, como no R1.
- **«E se…?»** As variantes causais (outra loja, outro caso) usam o mesmo objeto: a regra ou o dado muda e o
  caso re-resolve-se. A composição inteira nunca é trocada.
- **«Porque parou?»** A etiqueta na linha abre a causa numa frase e diz o que a resolveria (por exemplo,
  «Falta regra → a pergunta vem para si»).
- **Paridade:** teclado e toque, nada que dependa só de hover, alvos ≥ 44 px.
- **Nada clicável a fingir:** o que é demonstração não pode parecer botão (a lição do «Enviar» do R1).

### J.8 Como evitar nostalgia literal

**Proibido:** céu, nuvens, água, bolhas, peixes, relva, aurora, lens flare, bokeh, botões de gel, reflexos,
arco-íris, orbs, cartões de vidro genéricos, tipos retro e cores de host.

**Teste:** se um designer de 2008 reconhecer o estilo como seu, é literal demais. Se removermos a
translucidez, o significado tem de sobreviver no grão, no contorno e no preenchimento.

### J.9 Como envelhecer bem

A direção assenta em ótica física (foco, opacidade, solidez) e em semântica do produto, não em efeitos da
moda. Usa poucos materiais e poucos tokens. O que marca uma época (a translucidez) é sempre discreto e
reversível para opaco sem perder significado.

---

## K. Hero recomendado: «O caso por dentro»

**Tese.** O hero é um só objeto: um email de cliente com uma **janela translúcida** para o interior. Lá
dentro vê-se o que o sistema verificou, a regra que aplicou (e quem a confirmou), a resposta pronta e a
linha onde o sistema pára. Não há texto à esquerda com objeto à direita.

**Primeiros 5 segundos (ordem de leitura → requisito cumprido):**

1. o título → atendimento para lojas online;
2. um email de cliente reconhecível → pedidos reais;
3. as camadas nítidas com a sua fonte → compreende o contexto e aplica as regras da loja;
4. a resposta com marcas de origem → prepara o trabalho;
5. a linha magenta «Enviar é da sua equipa» → controlo humano.

**Conteúdo para o C1** (P2, aprovado para teste; a D2 fica aberta só para comparação no protótipo):

- **Categoria explícita:** «Atendimento por email para lojas online».
- **Título a testar:** **«Cada email de cliente, preparado como a sua loja o trataria.»** Testa-se ao lado
  do título D2 do R1.
  - Versão para quando a descoberta e a aprendizagem estiverem ativas: «Aprende como a sua loja trabalha.
    Prepara cada email até à sua decisão.» Não é publicável hoje (N2).
- **Subtítulo:** «Lê o pedido, encontra a encomenda e confirma que é de quem escreve, aplica as regras que a
  sua loja confirmou e prepara a resposta. Quando o caso pede uma decisão — um reembolso, uma exceção —,
  pára: a decisão é da sua equipa.»
  - O subtítulo comunica a capacidade real e evita a leitura de que o produto «confirma» encomendas
    operacionalmente. O código encontra a encomenda, prova que corresponde a quem escreve e **só então** os
    dados são usados (`comercio/shopify.py`, `pode_revelar`).
  - Variante mais curta a testar: «Encontra a encomenda, confirma que é de quem escreve e aplica as regras
    da sua loja. Prepara a resposta; a decisão é sua.»
- **Linha de marca a testar:** «Tudo até à decisão.», junto à linha de decisão.
- **CTA:** hoje «Avaliar a minha loja» (reutiliza `renderLeadDialog()`/`mountLeadForm()`). No alvo, é o CTA
  de entrada self-service (P3), só quando os gates estiverem cumpridos. Link secundário: «Ver um caso por
  dentro ↓».
- Linha de stack: «Hoje: Microsoft 365 / Outlook na caixa de apoio; Shopify só em leitura. Português de
  Portugal.» (correção factual de 24/09/2026: só o Shopify é usado em leitura; ver N19)
- Fixture (dados fictícios e coerentes; reutiliza a do R1):
  - Marta S. pergunta: «Posso devolver este casaco?»;
  - camadas: ○ pedido · ● encomenda #1042, correspondência exata com quem escreve (só então os dados
    entram) · ● entregue a 12 set. · § regra «30 dias ·
    portes pela loja — Confirmada · Ana R. · 15 ago. · página "Trocas e devoluções"» · = prazo até 12 out.
    (entrega + 30);
  - resposta com as marcas ● e §;
  - linha «Pronto para revisão · Enviar é da sua equipa» e a legenda «Tudo até à decisão.».

**Desktop (1440×900):**

```
 Mail Reply Assistant                                Como funciona   [ Avaliar a minha loja ]

 Atendimento por email para lojas online
 Cada email de cliente, preparado
 como a sua loja o trataria.
 Lê o pedido, encontra a encomenda e confirma que é de quem escreve… pára: a decisão é sua.
 [ Avaliar a minha loja ]   Ver um caso por dentro ↓

 ┌────────────────────┬──────────────────────────────────────────┬─────────────────────┐
 │ PAPEL              │ JANELA (lente ● + cristal §)             │ PAPEL               │
 │ Marta S. · 20 set. │ ○ Pedido     devolver um artigo          │ Olá Marta, pode     │
 │ Recebi a #1042 …   │ ● Encomenda  #1042 · é de quem escreve   │ devolver o casaco   │
 │ Posso devolver     │ ● Entrega    12 set.            Shopify  │ até 12 de out. ●,   │
 │ este casaco?       │ § Regra      30 dias · portes pela loja  │ e os portes ficam   │
 │                    │              Confirmada · Ana R. · 15 ago│ por nossa conta §.  │
 │                    │ = Prazo      até 12 out. (entrega + 30)  │                     │
 └────────────────────┴──────────────────────────────────────────┴─────────────────────┘
 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━  sólido, magenta
 Tudo até à decisão.                                   Pronto para revisão · Enviar é da sua equipa
```

O texto ocupa uma coluna; o caso ocupa toda a largura por baixo. Não há imagem ao lado do título.

**Mobile (390×844):** é o mesmo objeto na vertical (papel → janela em estratos → papel → linha). No
primeiro ecrã veem-se o título, o CTA e o topo do email. A sequência dispara quando o caso entra no ecrã.
Os estratos são bandas finas e translúcidas que se sobrepõem, e não cartões empilhados.

**Sequência (≤ 2,4 s):**

| Tempo | O que acontece |
|---|---|
| 0–300 ms | A janela está vazia e apagada (o sistema ainda não olhou). Não é névoa: a névoa fica reservada a «Quando pára» |
| 250–600 ms | Ler |
| 500–1500 ms | As camadas acendem-se por ordem: lente nítida para os dados, cristal a assentar com o selo para a regra. A janela ganha claridade. É o momento de marca: *o caso fica claro* |
| 1500–2100 ms | Compor |
| 2100–2400 ms | Parar na linha |
| Depois | Silêncio |

**Degradação:**

- reduced-motion, sem JS e falha do módulo mostram o estado final completo pré-renderizado, sem salto de layout;
- o toque e o teclado permitem explorar a proveniência;
- não há WebGL.

**Materiais no hero:** só papel, lente, cristal e sólido (J.2, ensino progressivo).

**O que o hero deliberadamente não mostra** (fica para a homepage): névoa e paragens detalhadas (logo abaixo,
em «Quando pára»), descoberta, aprendizagem, replay, self-service e volume.

**Relação com «The Case».** Sobrevive, transformado:

- deixa de ser um painel ao lado do texto;
- o motor deixa de ser uma caixa preta e passa a ser uma janela;
- a regra ganha origem e responsável;
- tudo termina na linha da decisão.

---

## L. Assinatura de marca

1. **O Limiar:** a linha sólida magenta onde o caso pousa e pára, com «Tudo até à decisão.». É a base do
   símbolo a explorar: «carta pousada na linha», dentro do território de logo aprovado (correspondência +
   estrutura + estado + abertura humana).
2. **A janela:** o objeto «caso» com a sua zona translúcida. É a assinatura de forma.
3. **As marcas de origem** (○ lido · ● dado · § regra · = cálculo · ‖ decisão · ? por confirmar): um sistema
   tipográfico público, evolução do R1.
4. **O selo de confirmação:** «Confirmada · Ana R. · 15 ago.».

**Teste:** tapa-se o nome. Um objeto com uma janela translúcida, camadas marcadas e uma linha magenta
continua a ser reconhecível como Mail Reply Assistant.

---

## M. Narrativa da homepage (estado-alvo)

Arco: curiosidade → compreensão → profundidade → diferenciação → segurança → prova → confiança → adoção →
conversão. O mesmo objeto atravessa a página toda.

| # | Movimento | O visitante descobre | Batida visual | Estado | Hoje (publicável) |
|---|---|---|---|---|---|
| I | **O caso por dentro** (hero) | O que é e quem decide | Janela a clarear; linha | A | Igual |
| II | **Tudo o que vem antes da resposta** | Que o contexto é profundo: fio, compromissos, escada de identidade (só `exata`/`alta` revelam), prazo calculado, fotos, formulários | **Vista explodida** do mesmo objeto (as camadas separam-se com legendas) | A | Igual |
| III | **A mesma pergunta. Três operações.** | Que a loja manda | O cristal da regra muda e o caso re-resolve-se, incluindo passar para decisão humana | A (ilustrativo) | Igual |
| IV | **Não é o tom. É a operação.** De onde vêm as regras | Que o sistema lê a própria loja; que as contradições viram perguntas («o site diz 14 dias; três respostas vossas dizem 30 — qual vale?»); névoa → cristal com selo | Candidatos em névoa, evidência anexada, confirmação | T-beta | Implementação acompanhada: lemos as páginas e as respostas já dadas; cada regra é confirmada consigo, com nome e data |
| V | **Até à decisão** | Que sabe parar e porquê; que não tem poderes irreversíveis; que começa em ensaio | Identidade por provar (a encomenda fica em névoa e nada é revelado); reembolso («Ação na encomenda»); falta de regra (a pergunta vem para si). Prova: 94 % | A | Igual |
| VI | **Melhora com prova** (P4: faz parte da narrativa do produto final) | Que as correções viram regras, testadas antes de entrar | Correção → porquê → candidato → conflito/verificação → replay («X de Y casos», ilustrativo) → confirmação/publicação → versão nova (e voltar atrás) | T-beta | Só o processo acompanhado que existe (N13): as correções da equipa geram perguntas e o que a loja confirmar entra nas regras. Nunca «aprende automaticamente» nem «autoaperfeiçoa-se». 137/182 só depois de D4 |
| VII | **Começar** (P3: o alvo é self-service) | Que pode começar sozinho, com segurança, e pedir ajuda quando precisar | Seis passos: criar e configurar a loja → ligar integrações → confirmar conhecimento → testar → ativar → acompanhar e melhorar; apoio humano quando algo falha. CTA; FAQ; limites | T-beta | Beta por convite, com mais proximidade da equipa; implementação acompanhada; CTA «Avaliar a minha loja» até os gates self-service estarem cumpridos |

> **Launch (P6).** A adaptação desta narrativa segue a
> [decisão Launch Feature Set V1](../decisoes/2026-09-24-launch-feature-set-v1.md) («Direção para a adaptação
> da homepage»). Em IV, o exemplo de contradição passa a página vs página (I); em VI, o ciclo é a versão
> mínima assistida (D, L17), e o teste antes de ativar não promete análise do histórico (A); em VII, o CTA
> mantém-se «Avaliar a minha loja» e a entrada é por convite ou lista de espera (E). A coluna «Hoje
> (publicável)» descreve a homepage de `f373a05`.

A homepage não precisa de mais secções. Integrações, segurança detalhada e preços vão para páginas
secundárias quando existirem.

---

## N. Publication matrix

**Regra (P6, [Launch Feature Set V1](../decisoes/2026-09-24-launch-feature-set-v1.md)).** O website
representa o produto no estado de Launch. Uma claim pode existir no source e em previews antes de a
capacidade estar pronta; o site público só a contém quando estiver **PUBLICATION READY**, isto é, quando o
gate da capacidade (L01–L21 na decisão) fechou com evidência registada. O texto final aprovado de uma claim
é **LAUNCH COPY READY**. As linhas NUNCA não entram em estado nenhum.

Na coluna «Publicação»: **SIM** = PUBLICATION READY (herdado: já era publicável antes da P6) ·
**LAUNCH · Lxx** = claim de Launch, bloqueada até ao gate da capacidade Lxx; até ter copy aprovada, o
texto-alvo é direção · **LAUNCH · INTERNAL** = consequência de infraestrutura, com o gate da tabela INTERNAL
da decisão · **POST-LAUNCH** = só como limite («hoje não», «ainda não»), nunca como capacidade ·
**NUNCA**.

| # | Texto-alvo | Estado | Publicação | Condição de ativação / formulação de hoje |
|---|---|---|---|---|
| 1 | «Cada email de cliente, preparado como a sua loja o trataria.» | A (factualmente) | NÃO por agora: aprovado **para teste** no C1 (P2) | Produção depende da revisão humana do C1 (comparação com D2) |
| 2 | «Aprende como a sua loja trabalha.» | T-beta | NÃO sem decisão | Não é claim de Launch aprovada: lê-se como aprendizagem automática. Só com aprovação humana explícita da copy, e nunca «aprende sozinho» (P6, D). A linguagem de Launch descreve o mecanismo (N11, N13). Hoje: «aplica as regras que a sua loja confirmou» |
| 3 | «Só usa os dados de uma encomenda depois de confirmar que é de quem escreve.» | A | SIM | — |
| 4 | «Não se esquece do que a loja já prometeu nesta conversa.» | A | SIM | Formular como «regista os compromissos da conversa» |
| 5 | «Calcula prazos a partir da data real de entrega.» | A | SIM, com ressalva | Só quando a transportadora reporta a entrega à Shopify (guião de onboarding §1) |
| 6 | «Quando não deve responder, pára — e diz porquê.» | A | SIM | — |
| 7 | «94 % das escalações analisadas chegaram com a resposta ao cliente já escrita.» | A | SIM, com contexto | Uma loja, 216 escalações, 01/09/2026, sem garantia |
| 8 | «137 de 182 rascunhos enviados sem alterações.» | A (métrica) | NÃO | Formulação de D4 |
| 9 | «Cada regra tem origem, responsável e data.» | A (implementação) | SIM | Como trabalho de implementação; no alvo, o responsável é o lojista |
| 10 | «Lemos os emails que a sua equipa já resolveu antes de lhe fazer perguntas.» | A-op | SIM hoje (como serviço) · fora do Launch | Descreve implementação acompanhada, que o Launch não vende (E). A versão produto, descoberta a partir de emails históricos, é POST-LAUNCH (I) |
| 11 | «Encontra informação nas páginas relevantes da sua loja e propõe regras, cada uma com a página de onde veio.» | T-beta | LAUNCH · L06 | Linguagem das quatro etapas (decisão, «Regras de linguagem de Launch»). Nunca «encontra sozinho», «aprende» nem «percebe a sua loja» |
| 12 | «Quando duas páginas se contradizem, pergunta-lhe qual vale.» | T-beta | LAUNCH · L06 | Conflito determinístico da KD-4. A versão «o site diz uma coisa, as respostas da equipa outra» depende da descoberta a partir de emails históricos: POST-LAUNCH (I). Hoje: «durante a implementação, confirmamos consigo as contradições que encontrarmos» |
| 13 | «As correções da sua equipa viram perguntas; o que confirmar passa a regra.» | A-op / T-beta | SIM hoje, só como processo acompanhado (P4) · LAUNCH · L17 | No Launch, o ciclo mínimo no produto (D): correção → pergunta → candidato tipado → confirmação do lojista → publicação pelo pipeline normal. Nunca «aprende sozinho», «aprende automaticamente» nem «autoaperfeiçoa-se» |
| 14 | «Antes de ativar, teste como trataria casos da sua loja.» | T-beta | LAUNCH · L10 | Replay como gate limitado no passo «Testar» (A). Claim simples, sem prometer análise ilimitada do histórico |
| 15 | «O conhecimento tem versões: sabe o que está ativo, quem aprovou, e pode voltar atrás.» | T-beta | LAUNCH · L05 | — |
| 16 | «Configure a sua loja sozinho, com ajuda humana quando precisar.» | T-beta (produto-alvo, P3) | LAUNCH · L08 | E também L15 (E2). A entrada é por convite ou lista de espera, e o CTA mantém-se «Avaliar a minha loja» (E); o apoio humano é fallback, nunca proposta de valor. Hoje: «Por convite. Implementação acompanhada.» |
| 17 | «Começa em modo de ensaio: vê o que faria antes de fazer seja o que for.» | A | SIM | — |
| 18 | «Não tem permissão para enviar email. Não altera encomendas.» | A | SIM | Como implementação atual; não é uma promessa eterna (Brief §4) |
| 19 | «Acesso limitado à caixa de apoio.» | A (configuração atual) | SIM hoje · não canónica para o Launch (G) | O acesso é restrito à caixa de apoio por política (`New-ApplicationAccessPolicy`); dentro dela lê, cria rascunhos e aplica etiquetas; não tem permissão de envio. Não dizer «só lê» (correção de 24/09/2026, decisão do utilizador). No Launch, o OAuth delegado pode ter outra superfície de autorização conforme o tenant: ver N38 (G) |
| 20 | «Configuração, estado e acessos isolados por loja.» | A | SIM | — |
| 21 | «Veja quanto está a usar.» | T-beta | LAUNCH · L18 | Nunca com preços: as claims de preço ficam bloqueadas até decisão (F; Brief §8) |
| 22 | «Filtra newsletters e automáticos sem custo de IA.» | A | SIM | — |
| 23 | «Envio automático em categorias aprovadas.» | T-road | POST-LAUNCH (B2) | Exigiria `Mail.Send`: só com decisão nova. Não desenhar a home à volta disto. O comportamento por categoria de Launch é a N32 |
| 24 | «Gmail / outras plataformas / outros idiomas.» | T-road | POST-LAUNCH (C) | Gmail não aparece como suportado no Launch. Formulação factual, sem datas nem integrações futuras: «Ainda não. Nesta versão, Microsoft 365 / Outlook e Shopify.» Nunca «avaliado caso a caso», que sugere implementação artesanal |
| 25 | «Aprende sozinho» · «não inventa» · «nunca falha» · «resolve X % sozinho» | — | **NUNCA** | Contrários ao desenho e ao Brief §5 e §20C |
| 26 | «Na primeira loja, a base passou de 61 para 1229 linhas no primeiro mês.» | FACTO interno | NÃO (P4: fora da comunicação pública) | Pode ler-se como esforço pedido ao lojista |
| 27 | «Cerca de nove em cada dez perguntas da configuração são sobre como a loja trabalha, não sobre como escreve.» | FACTO (contagem) | SIM, depois de confirmar | `criar_loja.py --contagem` |
| 28 | «Encontra a encomenda e confirma que é de quem escreve; só então usa os dados.» | A | SIM (formulação do subtítulo do C1) | Não dizer «confirma a encomenda», que sugere uma ação operacional |
| 29 | «Tudo até à decisão.» | Linha de marca | Teste no C1 (P2) | Produção depende da revisão do C1 |
| 30 | «Atendimento preparado» | Conceito de marca | Não como categoria principal (P2) | Categoria explícita: «Atendimento por email para lojas online» |
| 31 | «Nenhuma regra é usada sem a sua confirmação.» | A-op / T-beta | LAUNCH · L07 | — |
| 32 | «Decida que tipos de pedido vão sempre para uma pessoa.» | A (via implementação) | LAUNCH · L16 | Comportamento, nunca envio (B1) |
| 33 | «Ligue a caixa de apoio com a sua conta Microsoft.» | T-beta | LAUNCH · L14 | — |
| 34 | «Instala-se a partir da Shopify, em leitura.» | T-beta (E2 externa) | LAUNCH · L15 | — |
| 35 | «Veja o que está ativo, o que está pendente e o que mudou.» | T-beta | LAUNCH · L13 | — |
| 36 | «A loja fica preparada depois da configuração.» | N (consequência do provisionamento) | LAUNCH · INTERNAL | M2 ponta a ponta + E4 fechado. Nunca nomear o mecanismo |
| 37 | «Se algo falhar, ajudamos, já com o diagnóstico feito.» | T-beta | LAUNCH · L19 | Apoio como fallback, nunca como proposta de valor |
| 38 | «Trabalha apenas na caixa de apoio configurada.», ou formulação equivalente tecnicamente exata | T-beta | LAUNCH · L14 | Direção aprovada (G). Copy final no gate de M3, depois de verificados os cenários Microsoft reais; o FAQ pode explicar o alcance da autorização (BETA §3.18) |

Source e previews podem conter as linhas LAUNCH. O site público só contém linhas PUBLICATION READY: hoje,
as SIM (P6).

**Registo de passagens de estado** (data · linha · novo estado · quem aprovou · evidência). Sem entradas a
2026-09-24: nenhuma claim de Launch tem ainda copy final aprovada nem gate fechado.

---

## O. R1: manter / evoluir / matar

**Manter:**

- o produto presente no primeiro ecrã;
- motion finito, causal e depois quieto (≤ 2,4 s);
- estado final pré-renderizado para sem JS, reduced-motion e falha do módulo;
- as marcas de proveniência (● § =) na resposta, que passam a ser a assinatura;
- as duas vozes (correspondência vs sistema);
- fixtures honestas (prefixo real do rascunho, «correspondência exata», prazo calculado);
- a «Mesma pergunta, três operações»;
- o harness de 20 viewports, AA medido, sem Three.js e sem pedidos externos;
- a legenda «Na sua caixa aparecem o rascunho e uma etiqueta».

**Evoluir:**

- **«O Caso»** passa a «O caso por dentro»: largura total, janela, materiais, origem da regra e linha.
- **Headline e categoria (D2):** a nova direção verbal é testada contra a D2 no C1 (P2). A D2 fica aberta só
  para esse teste comparativo.
- **Magenta:** deixa de significar «regra + CTA» e passa a significar **decisão humana** (inclui o selo das
  regras confirmadas).
- **Papel/tinta** passa a fundo mineral e luz; a tinta fica só para texto.
- **Tipografia:** OPEN FOR PROTOTYPE (J.4). Humanistas contra a Mona Sans; a Newsreader pode continuar na
  correspondência se funcionar.
- **A/B/C:** das tabs com três composições para um só objeto que re-resolve.

**Matar:**

- o split hero;
- o painel escuro do motor: é uma caixa preta, o contrário de mostrar o trabalho;
- a lima: dois acentos a competir, marcador de tendência 2023–25, vizinho do verde Shopify;
- os autocolantes e as folhas rodadas no A/B/C (skeuomorfismo sem estado);
- «Enviar» com aspeto de tecla ou botão;
- as micro-etiquetas em uppercase («O QUE O SISTEMA VERIFICOU», «A / REGRA APLICÁVEL»).

---

## P. Decisões humanas — HUMAN DECISIONS RECORDED (P1–P6)

**Proveniência:** decisões do utilizador (decisor humano) nesta sessão, registadas a 24/09/2026, depois da
revisão humana deste documento. Âmbito: direção do website e do protótipo C1. As P1–P5 não alteram o Master
Brief, a Creative Direction, o roadmap nem a arquitetura. A P6 tem registo próprio em `docs/decisoes/`, que
os emenda no seu âmbito.

| # | Decisão registada | Nível |
|---|---|---|
| **P1 · Claridade** | Claridade é a direção aprovada para o próximo protótipo experimental. A D3 fica reaberta **apenas no âmbito do C1**, que pode experimentar nova paleta, tipografia e materialidade. O R1 @ `7caadba` continua intacto como fallback. Só depois da revisão visual humana do C1 se decide se a nova direção substitui a D3. **Não** ficam aprovadas a paleta final nem as fontes finais; a D3 não foi substituída; o R1 não pode ser apagado. | APROVADO PARA PROTÓTIPO |
| **P2 · Direção verbal** | Aprovado testar. Categoria explícita no C1: «Atendimento por email para lojas online». Headline a testar: «Cada email de cliente, preparado como a sua loja o trataria.» Linha de marca a testar: «Tudo até à decisão.» «Atendimento preparado» **não** é usado sozinho como categoria principal no primeiro contacto: pode ficar como conceito secundário, nome de secção ou linguagem de marca, ou desaparecer se não acrescentar clareza (não congelado). A D2 fica aberta só para teste comparativo. Ajuste de copy: o subtítulo diz que o produto encontra a encomenda e confirma, em código, que é de quem escreve, antes de usar os dados (K). | APROVADO PARA TESTE NO PROTÓTIPO |
| **P3 · Produto final** | O produto-alvo é **self-service**, com onboarding guiado e apoio humano quando necessário: o lojista cria e configura a loja, liga as integrações, confirma o conhecimento, testa, ativa, acompanha, melhora a operação e pede ajuda quando precisa. A implementação acompanhada atual é uma fase de transição da beta, não a identidade final. Beta e produção atual: por convite, com mais proximidade da equipa; o CTA público pode continuar «Avaliar a minha loja» até os gates self-service estarem concluídos. O alvo **não** é claim publicável hoje (N16). | DIREÇÃO DE PRODUTO (alvo); não publicável |
| **P4 · Melhoria** | O ciclo de melhoria faz parte da narrativa do produto final e é representado na homepage-alvo: correção → porquê → candidato → conflito/verificação → replay → confirmação/publicação → versão nova. No site público de hoje só se comunica o processo acompanhado que existe; nunca que cada correção aprende automaticamente, nem que o produto se autoaperfeiçoa. O facto interno 61 → 1229 linhas fica fora da comunicação pública (N13, N26). | NARRATIVA-ALVO; publicação limitada ao processo acompanhado |
| **P5 · Nome** | Manter «Mail Reply Assistant» pelo menos até depois da beta. Não se abre agora um projeto de naming. Não se misturam na mesma fase novo produto, nova homepage, nova identidade visual e novo nome. | DECIDIDO |
| **P6 · Launch Feature Set V1** | O website representa o produto no estado de Launch, e não um snapshot do código de hoje; não é licença para inventar funcionalidades. Launch = beta pública limitada, por convite ou lista de espera; self-service depois de entrar; CTA «Avaliar a minha loja». SOURCE/PREVIEW ≠ PUBLICATION: cada claim passa por LAUNCH COPY READY → PUBLICATION READY (secção N). A classificação LAUNCH / POST-LAUNCH / INTERNAL, os gates e as decisões A–J estão em [`docs/decisoes/2026-09-24-launch-feature-set-v1.md`](../decisoes/2026-09-24-launch-feature-set-v1.md), a fonte canónica. Precisa a P3 (o CTA mantém-se no Launch) e a P4 (no Launch, o ciclo mínimo assistido existe no produto, L17). Substitui a regra «a produção só publica as linhas marcadas SIM». | DECIDIDO |

**Nada acima está APROVADO PARA PRODUÇÃO** (PUBLICATION READY) além do que já era publicável (linhas SIM
da secção N).

**Mantém-se aprovado em conceito** (para o protótipo):

- Claridade e «O caso por dentro»;
- o produto como um único objeto em largura total, sem split hero;
- a proveniência ○ ● § = ‖ ?;
- a linha (limiar) da decisão;
- o magenta reservado à decisão humana;
- motion causal e finito, com silêncio depois;
- a interação «Porque diz isto?»;
- o estado «Quando pára» logo abaixo do hero;
- o R1 intacto e o C1 como entrada separada;
- o estado-alvo separado dos claims publicáveis.

**Continuam pendentes e fora desta passagem:**

- D4 (formulação do 137/182) e D5 (contexto na escalação; você/tu);
- as 10 divergências da secção 1: nenhuma foi corrigida aqui. A P6 dá direção às divergências 2 e 8.

---

## Q. Primeiro protótipo (o menor âmbito que prova a direção)

**Nome:** C1 — Claridade: «O caso por dentro».

**Inclui:**

1. Tokens de material, luz e cor (a regra «cor = decisão humana»).
2. Hero completo: header mínimo, categoria explícita («Atendimento por email para lojas online»), título e
   subtítulo de P2/K, CTA com o diálogo existente e o objeto «caso» com janela, quatro camadas, resposta
   marcada e linha de decisão. O hero usa **só papel, lente, cristal e sólido**: sem névoa no caminho feliz.
   O título D2 do R1 fica disponível para comparação.
3. Interação de proveniência (cursor, foco, toque, teclado).
4. Logo abaixo do hero, o mesmo objeto no estado **«Quando pára»**: identidade não provada (a camada da
   encomenda fica em névoa, nada é revelado, pede-se confirmação) e reembolso («Ação na encomenda»). É aqui,
   e só aqui, que a **névoa** ganha protagonismo (identidade não confirmada, regra em falta, conflito,
   informação ainda não utilizável). Prova a gramática difuso/sólido de forma progressiva.
5. Desktop; mobile em estratos; reduced-motion; reduced-transparency; forced-colors; sem JS; falha do módulo.
6. Tipografia **OPEN FOR PROTOTYPE**: vozes de sistema comutáveis por parâmetro, só para revisão. Candidatas:
   Atkinson Hyperlegible Next, Source Sans 3, Mona Sans (controlo) ou outra humanista claramente superior.
   A voz humana é uma serifa, com a Newsreader como hipótese não sagrada.

**OPEN para o C1** (decide-se por revisão visual humana, não por histórico):

- paleta final;
- tipografia (sistema e correspondência);
- tratamento exato dos materiais e da luz;
- título contra D2;
- sobrevivência ou não de «Atendimento preparado»;
- a linha de marca «Tudo até à decisão.»;
- se Claridade substitui a D3.

**Não inclui:** migração do A/B/C, secções de conhecimento e aprendizagem, logo, copy final e deploy.

**Ficheiros:** uma entrada nova (`website/claridade.html` + `website/claridade/`), acrescentada à lista de
entradas do build. Harness adaptado de `website/tests/direction-browser.cjs`. **O R1 (`v3.html`,
`direction/`) fica intacto.**

**Orçamentos:** JavaScript do protótipo ≤ 40 kB sem minificação, zero WebGL, zero pedidos externos, sem
`backdrop-filter` sobre texto, contraste AA medido no DOM.

**QA:** os 20 viewports do harness; ≥ 3 estados intermédios; nada a mexer em repouso; capturas mínimas a
1440×900 e 390×844.

**Revisão humana:**

- teste de 5 segundos com 3–5 pessoas sem contexto: o que é? para quem? quem envia? o que acontece quando
  não sabe?;
- teste anti-Frankenstein;
- lista anti-slop;
- «tapa o nome: é o MRA?».

**Estado final:** READY FOR HUMAN VISUAL REVIEW.

---

## R. Autocrítica

| # | Pergunta | Resposta honesta |
|---|---|---|
| 1 | Com outro nome, seria o site de outra startup de IA? | O sistema de materiais podia ser copiado; o conteúdo não (identidade provada, regra assinada, prazo calculado, etiquetas de causa, cor = decisão). Por isso o conteúdo real do produto é obrigatório no hero. |
| 2 | A identidade nasce do produto ou do styling? | Do produto: os estados de certeza são o modelo de dados, a linha é a fronteira de permissões e as marcas são a arquitetura do contexto. |
| 3 | Mostramos tecnologia ou símbolos de tecnologia? | Mecanismos reais; zero circuitos, terminais ou orbs. |
| 4 | O Frutiger Aero é reinterpretado ou imitado? | Reinterpretado: princípios sim, símbolos e cores não. Até rejeitamos as cores Aero por serem as dos hosts. |
| 5 | Sem vidro nem cor, o conceito sobrevive? | Sim: «mostrar o trabalho; a certeza tem aspeto; a decisão é sólida» funciona em impressão monocromática, com grão, contorno e preenchimento. |
| 6 | Cada material tem significado? | Sim, cinco materiais mapeados para estados reais. Foi cortado o sexto que eu tinha considerado (uma iridescência para «verificado»): era decoração. |
| 7 | Percebe-se que aprende *como a loja trabalha*? | No hero só em parte (a regra com a sua origem e confirmação); o movimento IV completa. Risco residual: a leitura em 5 segundos pode continuar a ser «responde emails» → validar no teste de 5 segundos. |
| 8 | Percebe-se que o rascunho é a última camada? | Sim: a resposta sai da janela das camadas. |
| 9 | Percebe-se que sabe quando não decidir? | No hero, pela linha; o movimento V mostra-o por completo. O protótipo inclui «Quando pára» por isso. |
| 10 | O controlo humano parece vantagem? | Sim: é a única cor sólida da marca. |
| 11 | É mesmo diferente ou um split disfarçado? | Não é split. Há um risco próximo: «título por cima + produto por baixo» também é convenção. Mitigação: o produto é um objeto no espaço, não um screenshot, e a linha liga a composição toda. |
| 12 | O mobile mantém a ideia? | Sim, se os estratos forem bandas translúcidas de um só objeto; falha se virarem cartões. É um critério explícito de QA. |
| 13 | Envelhece sem a moda Aero? | Sim, se a translucidez se mantiver semântica e reversível. É o maior risco de execução. |
| 14 | Há algo que só faça sentido para o MRA? | O selo «Confirmada · nome · data», as etiquetas de causa na linha e a escada de identidade. |
| 15 | É claro para quem não conhece o produto? | O título e o email carregam a leitura; os materiais são reforço, não requisito. |

**Preocupações residuais:**

- a qualidade de execução dos materiais (é onde isto pode parecer barato);
- «Atendimento preparado» não explica a categoria sozinho. Por isso o C1 usa «Atendimento por email para
  lojas online» como categoria explícita (P2), e a profundidade tem de vir da demonstração;
- a paleta pode ficar fria (a luz quente e o magenta têm de a compensar no protótipo);
- o risco de tendência do vidro.

---

## S. Fontes

**Internas** (`main @ bb8faf7`, exceto quando indicado):

- `AGENTS.md`; `docs/project-memory/README.md`, `ROADMAP.md`; `ROADMAP.md` (raiz);
- `docs/architecture/BETA-ARCHITECTURE.md` §1, §3.2, §3.10–3.19, §7–§11, §15–§16;
- `docs/decisoes/2026-09-16-arquitetura-da-beta.md`, `2026-09-16-knowledge-discovery-v1.md`,
  `2026-09-17-beta-self-service-first.md`, `2026-09-19-knowledge-discovery-kd4.md`;
- `docs/project-memory/inbox/runtime-context-optimization.md` (candidato não aprovado);
- `docs/website-v3/MASTER-BRAND-PRODUCT-BRIEF.md`, `CREATIVE-DIRECTION.md`, `DIRECTION-PROTOTYPE.md` (este
  branch);
- `docs/template/admissao-de-uma-loja.md`, `guiao-de-onboarding.md`;
- `docs/case-study/tripat3s/` (capabilities, problem-and-solution, decision-making, guardrails,
  knowledge-base, escalation, identity-resolution, limitations, future-architecture);
- código: `admissao/campos.py`, `descoberta/`, `nucleo/taxonomia.py`, `nucleo/config.py`,
  `comercio/shopify.py`, `aprender.py`, `medir_deriva.py`, `reprocessar.py`, `casos_antigos.py`,
  `lacunas.py`, `eval.py`;
- R1: `website/direction/*`, `website/qa/v3-r1/*.png` (local); V2: `website/content/product.js`.

**Externas** (consultadas a 23/09/2026):

- Frutiger Aero — https://en.wikipedia.org/wiki/Frutiger_Aero · https://cari.institute/aesthetics/frutiger-aero
- Crítica ao revival — https://forum.frutigeraeroarchive.org/viewtopic.php?t=2572 · https://www.kittl.com/blogs/frutiger-aero-aesthetic-stl/
- Windows Aero — https://en.wikipedia.org/wiki/Windows_Aero · Aqua — https://en.wikipedia.org/wiki/Aqua_(user_interface)
- Tipo Frutiger — https://en.wikipedia.org/wiki/Frutiger_(typeface)
- iMac G3 — https://en.wikipedia.org/wiki/IMac_G3
- iOS 7 e o fim do skeuomorfismo — https://www.imore.com/ios/ios-7/jony-ive-killed-skeuomorphic-design-with-ios-7-ten-years-ago-and-he-was-right-to · https://en.wikipedia.org/wiki/Flat_design
- Material Design — https://en.wikipedia.org/wiki/Material_Design
- Fluent Design — https://handwiki.org/wiki/Fluent_Design_System
- Liquid Glass — https://en.wikipedia.org/wiki/Liquid_Glass · https://css-tricks.com/getting-clarity-on-apples-liquid-glass/
- Designing Fluid Interfaces (WWDC18) — https://developer.apple.com/videos/play/wwdc2018/803/
- Nothing — https://en.wikipedia.org/wiki/Nothing_(company) · Oxide / Pentagram — https://www.pentagram.com/work/oxide
- Granola (proveniência humano/IA) — https://docs.granola.ai/help-center/taking-notes/ai-enhanced-notes
- Family (fluidez) — https://benji.org/family-values
- Atkinson Hyperlegible Next — https://www.brailleinstitute.org/freefont/
- Discurso da categoria (observação, não análise competitiva) — https://fin.ai/learn/best-ai-agents-shopify · https://www.eesel.ai/blog/best-ai-for-shopify-customer-support

**O que foi reinterpretado, e como:**

- a translucidez do iMac, do Aero e da Nothing → **janela que mostra o trabalho**;
- o Reveal do Fluent → **luz causal**;
- a sinalética da Frutiger → **legibilidade inequívoca e etiquetas como orientação da equipa**;
- a cor por origem da Granola → **proveniência operacional** (fonte, confirmação, cálculo, causa de paragem);
- as fluid interfaces e a Family → **motion interrompível, com consistência espacial**;
- a Oxide → **o sistema visual deriva da mecânica do produto**.
