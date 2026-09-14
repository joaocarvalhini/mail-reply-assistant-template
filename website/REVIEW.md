# Revisão e implementação do website — 08/09/2026

Registo histórico da implementação de 08/09/2026. A auditoria visual posterior e a correção de refresh de 09/09/2026 estão em [ART_DIRECTION.md](ART_DIRECTION.md), também como histórico. Para o estado atual, consultar [README.md](README.md), configuração, implementação e testes.

As afirmações abaixo sobre formulário local, ausência de receção online, publicação, capturas e verificações pertencem àquelas rondas. O checkout passou a incluir intake por API e D1; este registo não comprova o estado de um deployment. A evidência então indicada estava em `qa/browser-round-3/final/` e `qa/refresh-fix/`, pastas ignoradas pelo Git, sem garantia de disponibilidade neste checkout.

O âmbito desta entrega é o website comercial da worktree2. A leitura da automação serviu para confirmar afirmações públicas; não substitui uma revisão de segurança completa do backend ou uma comparação integral com outra worktree. Não foram executados processamento de emails, bots, migrações ou deploy.

## Estado encontrado

O repositório contém uma automação Python e um website estático independente. O website anterior já tinha uma identidade relacionada com email, exemplos fictícios, informação expansível e alternativa leve a imagens. A apresentação clara e os vários demonstradores separados não respondiam à nova direção dark nem criavam um percurso contínuo. A hierarquia distribuía a atenção por várias secções e não existia a arquitetura central de modelos comerciais e kits pedida agora.

O PDF de três páginas e a sua fonte `../documentos/mail-reply-assistant/conteudo.json` foram lidos antes da implementação. O website anterior e a referência Dopamine foram abertos no browser e capturados. A screenshot fornecida foi usada como referência de contraste, disciplina de UI e densidade; não como layout para copiar.

## Confirmação factual

| Afirmação pública | Evidência e decisão |
| --- | --- |
| Rascunhos sujeitos a revisão humana | PDF e implementação do fluxo em `../passagem.py` e `../correio/outlook.py`; o site não apresenta envio autónomo |
| Microsoft 365 / Outlook | Integração existente em `../correio/`; outros fornecedores ficam sujeitos a avaliação |
| Consulta de encomendas Shopify | Integração em `../comercio/`; a visualização diz que depende do acesso aos dados |
| Sem reembolsos ou alterações de encomendas | Limites do documento preservados, sem introduzir operações comerciais |
| Dados processados por IA externa e sugestões falíveis | Avisos mantidos junto ao workflow e na FAQ |
| Tokens, histórico, políticas, dados e operações afetam os custos | Fonte do PDF; não foram acrescentadas tarifas ou previsões de faturação |
| 22 horas mensais | Exclusivamente 20 × 22 × 3 ÷ 60, com identificação imediata de exemplo ilustrativo e revisão descontada |
| Modelo comercial | Não decidido pelo website: texto neutro, preços desativados e configurações internas separadas |

### Feedback e alegada aprendizagem

`../medir_deriva.py` compara rascunhos com respostas enviadas. `../aprender.py` agrupa alterações e permite classificação e preparação de perguntas; a documentação inicial do próprio módulo diz explicitamente que não escreve regras.

`compor_pergunta` prepara uma pergunta a partir dos casos escolhidos. O envio exige `--enviar` e `PERGUNTAS_WEBHOOK_URL`. `../nucleo/texto.py:75` suporta o formato JSON `content` exigido por um webhook Discord e texto para outros destinos. Isto comprova envio para um webhook; não comprova um bot a receber respostas do lojista.

Os casos são registados na tabela `processados`, incluindo `revisto_em`. Essa marca é controlo de revisão, não uma nova regra aprendida. `../lacunas.py` descreve confirmação com o lojista e edição humana dos ficheiros de conhecimento. Não foi encontrada uma ligação automática entre uma resposta recebida no Discord e a atualização das regras.

Por isso, não se publicou «a IA aprende automaticamente consigo». A FAQ distingue as ferramentas existentes da atualização humana da base de conhecimento. O acompanhamento comercial continua a depender da proposta.

## Direção e estrutura implementadas

- Hero editorial com escala tipográfica e um envelope de geometria própria. Papel, materiais, iluminação e abertura em Three.js; alternativa SVG com o mesmo pedido.
- Workflow de seis etapas, dirigido pelo scroll em desktop: mensagem, filtro, contexto, análise, rascunho e paragem para revisão. As fontes de contexto aproximam-se do mesmo pedido.
- Âmbar reservado à revisão. A pessoa precisa de abrir o exemplo, editar se necessário e confirmar. Scroll, mudança de etapa ou geração do rascunho não contam como revisão ou envio.
- Integrações e implementação com composições abertas. Explicações longas convertidas em detalhes e FAQ. Custos da API apresentados como entrada → processamento → saída.
- Exemplo de retorno ajustável, com ressalva sempre junto ao resultado. Não existe gráfico de resultados reais ou previsão financeira.
- Modelo comercial, preços, pedidos, apresentação, movimento e 3D separados em módulos.

## Problemas encontrados durante a implementação e corrigidos

| Gravidade | Local | Comportamento e risco | Correção e proteção |
| --- | --- | --- | --- |
| Média | `scenes/hero.js` | A aba atravessava visualmente o papel durante a abertura, prejudicando a leitura | Abertura afastada do papel, inspeção em cerca de 10% da velocidade e capturas intermédias |
| Média | `scenes/hero.js` | Iluminação lavava o contraste do texto na textura | Face impressa independente da iluminação; reavaliação visual desktop |
| Média | `motion/workflow.js` | Reabrir a revisão perdia as alterações feitas no exemplo | Conservar o texto revisto em memória; teste edita, confirma e reabre |
| Média | `main.js` | Atualizar o total da hipótese removia o rótulo de minutos e a indicação de revisão descontada | Atualização conserva número e ressalva; teste do resultado inicial, máximo e reposição |
| Média | `styles/responsive.css` | Em mobile, o papel sobrepunha-se à linha de revisão | Ajuste de altura e posição; teste geométrico exige distância entre papel e linha em sete larguras |
| Baixa | `components/lead-form.js` | A sequência de Tab podia sair do ciclo do diálogo | Ciclo explícito entre os controlos visíveis; teste Tab, Escape e limpeza dos campos |

O cenário sem dados também foi validado: remove o estado «Expedida», apresenta necessidade de verificação e invalida a revisão anterior. Uma alteração posterior no texto invalida a confirmação antes de concluir.

## Verificação

Os testes do browser atuam sobre o build pré-renderizado e não sobre uma fotografia do resultado. Cobrem 320, 375, 390, 768, 1024, 1440 e 1920 px, alternância de estados, revisão, falta de dados, extremos da hipótese de retorno, diálogo, formulário, ficheiro descarregado e ausência de pedidos externos. O HTML sem JavaScript mantém conteúdo e FAQ. A falha forçada do módulo WebGL mantém o SVG utilizável.

Na primeira passagem, verificou-se que o renderizador parava em repouso e fora do ecrã. A segunda passagem, documentada em `ART_DIRECTION.md`, introduz movimento ambiente enquanto o Hero está visível; mantém e testa a pausa fora do ecrã. A versão estreita não pede os módulos Three.js. As capturas foram inspecionadas para composição, margens, legibilidade, sobreposição, contraste e escala; não se tomou o build ou os testes como prova suficiente do design.

Capturas da primeira passagem ficam em `qa/redesign/`; as atuais e os relatórios em `qa/art-final/`, ignorados pelo Git. Os testes unitários são independentes dessas pastas. O PDF público e a fonte original mantêm SHA-256 `1E20C2FFD9073A5C1CC40C144CF5ABBC365117173B396DBC4299912DE350DEF2`.

Limites conhecidos: avaliação em Chrome/Chromium local, sem ensaios em Safari/Firefox ou dispositivos físicos. O formulário prepara um pedido local; não existe receção online. Não se mediram Core Web Vitals em produção. O site não foi publicado e nenhuma condição comercial foi inventada.
