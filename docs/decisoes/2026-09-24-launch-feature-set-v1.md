---
title: Launch Feature Set V1 — âmbito do primeiro lançamento público e regra de publicação do website
type: decision
status: accepted
supersedes_partially: 2026-09-17-beta-self-service-first.md
tags:
  - product
  - launch
  - website
  - claims
  - self-service
---

# Launch Feature Set V1

**Data:** 2026-09-24
**Estado:** aceite
**Aprovado por:** responsável do projeto, em 2026-09-24. A análise «Launch Feature
Set V1» da mesma data foi aprovada como base; as decisões A–J abaixo são as
decisões finais, com excertos fiéis.
**Âmbito:** o que o produto tem no primeiro lançamento público (o **Launch**), como
se classifica cada capacidade, e quando uma claim pode ir para o website público.
**Relação com decisões anteriores:** mantém a arquitetura da beta
([`2026-09-16-arquitetura-da-beta.md`](2026-09-16-arquitetura-da-beta.md),
[`2026-09-17-beta-self-service-first.md`](2026-09-17-beta-self-service-first.md)) e
as decisões de Knowledge Discovery
([V1](2026-09-16-knowledge-discovery-v1.md), [KD-4](2026-09-19-knowledge-discovery-kd4.md)).
**Supersede em parte** a de 2026-09-17 num único ponto: o Setup Copilot V1 deixa de
ser superfície de antes da beta (H). Tudo o resto dessas decisões continua em vigor
tal como foi aprovado.

Este registo é a **fonte canónica** do Launch Feature Set V1. Os outros documentos
apontam para aqui e não o duplicam.

## Contexto

Até aqui, o website só publicava o que o código de hoje faz: «a produção só publica
as linhas marcadas SIM» (Product Vision §N). A decisão de produto mudou. A homepage
representa o **produto no estado de lançamento**: uma capacidade ainda em
implementação pode ser representada se for obrigatória para o Launch e se o site só
for publicado depois de o gate dela fechar.

> O site não é um snapshot do código de hoje — e também não é licença para inventar
> funcionalidades.

## Decisão

1. **O website representa o produto no estado de Launch.** Source e previews podem
   conter claims de capacidades ainda em implementação. **SOURCE/PREVIEW ≠
   PUBLICATION:** nenhuma claim vai para o site público antes de o gate técnico da
   capacidade fechar com evidência (secção «Publication gate»).
2. **O Launch é uma beta pública limitada**, alargada por convite ou lista de
   espera (E).
3. **O Launch Feature Set V1** é a classificação abaixo: cada capacidade é LAUNCH,
   POST-LAUNCH ou INTERNAL, e cada capacidade LAUNCH tem o gate mínimo que tem de
   fechar antes de a sua claim ser publicada. Uma capacidade que não esteja na lista
   LAUNCH não entra no Launch por omissão: precisa de decisão.
4. **As decisões A–J** fecham os pontos que a análise deixou para decisão humana.

## Decisões A–J

### A · Replay / Simulation — LAUNCH, com âmbito limitado

> «replay/teste como gate antes da ativação e publicação de conhecimento, integrado
> no passo "Testar".» Não é requisito de Launch «uma experiência avançada de
> backfill/exploração livre de todo o histórico de emails». «Não prometer análise
> ilimitada de histórico.»

Coincide com o gate já aprovado (BETA §9; §11.1, passo 5; M5). A claim pública é
simples: o lojista consegue testar como o sistema trataria casos antes de ativar.

### B · Autonomia por categoria — B1 LAUNCH, B2 POST-LAUNCH

> «O lojista pode configurar comportamento por categoria, por exemplo: determinada
> categoria vai sempre para uma pessoa; outra pode seguir o fluxo normal de
> preparação.» «NÃO introduzir Mail.Send. NÃO introduzir envio autónomo por
> categoria. NÃO alterar a decisão de segurança de que o produto não envia emails.»
> «A autonomia de Launch é sobre encaminhamento/comportamento, não sobre auto-send.»

- B1 é configuração do que o assistente faz (BETA §3.17, C), não um regime: a escada
  de regimes (BETA §10.1) não muda e nenhuma categoria ganha envio.
- Hoje existe o campo da loja «Que situações quer que passem sempre por uma pessoa»
  (`esc.temas_sempre_humano`), preenchido na implementação e aplicado através do
  conhecimento. No Launch, é o lojista que configura, como qualquer configuração
  (BETA §3.10).
- B2 exigiria `Mail.Send`. Só com decisão nova e explícita.

### C · Gmail — POST-LAUNCH

> «O primeiro Launch público suporta: Microsoft 365 / Outlook + Shopify.» «Podemos
> iniciar Provider Readiness / verificação Google em paralelo, mas Gmail NÃO bloqueia
> o Launch e NÃO aparece como suportado na homepage de Launch.»

### D · Feedback → Knowledge Candidate — LAUNCH, versão mínima assistida

> «correção humana → pergunta/explicação → candidato tipado → confirmação do lojista
> → publicação através do pipeline normal de conhecimento.» «Nunca: "aprende
> sozinho". Nunca: alteração humana → prompt ativo automaticamente.» A capacidade
> «reduz progressivamente a necessidade de intervenção nossa na manutenção da loja».

Coincide com o ciclo mínimo congelado (BETA §8; M6). O pipeline normal é o da BETA
§3.12, §8 e §9: proposta → «Testar» → publicação pelo lojista.

### E · O que é o Launch

> «Launch = beta pública limitada / alargada por convite ou lista de espera. Não é
> ainda registo aberto irrestrito.» «Depois de entrar: a experiência deve ser tão
> self-service quanto o produto permitir. A entrada limitada NÃO transforma o produto
> num serviço de consultoria.» «CTA mantém: "Avaliar a minha loja". Não mudar ainda
> para "Começar".»

- A beta privada do M9 (BETA §3.19: menos de 3 lojas, por convite) continua a ser a
  validação com os primeiros lojistas reais, e a evidência dela alimenta os gates
  desta decisão. Esta decisão não fixa datas.
- A entrada por convite ou lista de espera controla quem entra e quando. Não é uma
  etapa de implementação: depois de entrar, o percurso é do lojista (BETA §1, §7), e
  o apoio humano é fallback.

### F · Pricing — por decidir

> «Pricing final ainda não está decidido.» «Não criar price table. Não inventar
> preços. Não transformar setup gratuito / utilização de IA atual numa promessa
> permanente sem decisão humana posterior.» «As claims de preço ficam bloqueadas por
> publication gate.»

O modelo económico da BETA §3.19 é o da beta privada e não se estende ao Launch sem
decisão. A utilização de IA e o crédito, como capacidade (vista, compra,
enforcement), são LAUNCH; o preço não.

### G · Claim da caixa de apoio

> «"Acesso limitado à caixa de apoio" não deve ser tratada como canónica para
> Launch, porque o modelo OAuth delegado pode ter uma superfície de autorização
> diferente conforme o tenant.» «A direção de copy deve passar a falar do
> COMPORTAMENTO do produto, não afirmar uma fronteira de permissão que não seja
> universal.» Direção aprovada: «Trabalha apenas na caixa de apoio configurada.»,
> «ou formulação equivalente tecnicamente exata». «A copy final fica condicionada ao
> gate de M3 e à verificação real dos cenários Microsoft.» «No FAQ poderá existir
> explicação adicional se necessária.»

Aplica a regra de honestidade da BETA §3.18: o comportamento (application-level
pinning) é verificado; o alcance da autorização depende do tenant e da conta ligada.
«Acesso limitado à caixa de apoio» continua exato para a instalação atual, montada
com permissões de aplicação e `New-ApplicationAccessPolicy` (Product Vision N19), mas
não é claim de Launch.

### H · Setup Copilot V1 — POST-LAUNCH

> «POST-LAUNCH. Não aumentar o caminho crítico por causa disto.»

O desenho aprovado (BETA §11.3) mantém-se para quando for construído. A ajuda
contextual (§11.2) e o Support Bundle (§11.4) continuam no Launch. Resolve uma
inconsistência da BETA §11: a tabela de superfícies punha o Copilot «Antes da beta»,
e a lista MUST HAVE não o incluía.

### I · Descoberta a partir de emails históricos — POST-LAUNCH

> «Knowledge Discovery no Launch usa as fontes web/políticas previstas.» «quando a
> homepage for adaptada: não usar "site vs respostas da equipa" como exemplo de
> conflito se essa segunda fonte depender desta funcionalidade. Preferir conflito
> real suportado pelo Launch: página vs página.»

A decisão KD V1 (opt-in por loja) mantém-se como desenho, fora do Launch. O conflito
suportado no Launch é o determinístico da KD-4: o mesmo campo com valores diferentes,
cada um com a sua evidência.

### J · Strategic refinement interrompido

> «Não executar como passagem separada.» Absorver na adaptação Launch da homepage:
> «limitação stock / 60 dias → FAQ; "Começa em ensaio" / "Veja primeiro o que faria";
> preservar Hero; preservar CTA; preservar ritmo Claridade; reduzir apenas
> redundância real.»

## Launch Feature Set V1

Estado a 2026-09-24, verificado em `main` e nos branches indicados. **A** em
operação · **A-op** ferramenta ou serviço do operador · **construído** existe e não
está ativo · **por fazer** aprovado, sem código · **externo** depende de terceiros.

### LAUNCH

| # | Capacidade no Launch | Estado a 2026-09-24 | Gate mínimo para PUBLICATION READY |
|---|---|---|---|
| L01 | Preparação automática de respostas: triagem, rascunho na conversa, etiquetas | A: runtime em `main`, uma loja em produção | Verificada ponta a ponta numa loja que entrou pelo percurso de Launch, com enforcement de crédito (BETA §3.19) |
| L02 | Contexto da conversa e compromissos anteriores: fio, compromissos pendentes, fotos, formulários | A | Sem regressão no percurso de Launch |
| L03 | Shopify por caso, só leitura, dados mínimos (`read_orders`, 60 dias, sem stock) | A em REST, com app própria; GraphQL (R1) por fazer | R1 + R5 + app pública aprovada (E2) |
| L04 | Identidade provada antes de usar dados privados | A | Testes de identidade sobre o payload GraphQL; banco de ensaio sem regressão |
| L05 | Conhecimento por loja, publicado por versão, com voltar atrás | A, gerido pelo operador; versões por fazer (M5) | M5: publicação por versão imutável pelo lojista; rollback como publicação nova (BETA §3.12) |
| L06 | Knowledge Discovery a partir do website e das páginas de políticas da loja | Construída em `main` (KD-2/3/4); recusa correr com modelo real sem enforcement de crédito | M3 (enforcement) + M4 (revisão no dashboard) + M5 (materialização) + precisão e esforço de revisão medidos em lojas reais (KD V1, «revisitar quando») |
| L07 | Confirmação humana do conhecimento: aprovar · editar · rejeitar · perguntar | A-op (linha de comandos); dashboard por fazer (M4) | M4: decisão do lojista no dashboard, confirmada pelo runtime, com auditoria |
| L08 | Onboarding self-service: entrada → wizard de seis passos (Loja, Email, Shopify, Conhecimento, Testar, Ativar) | M1 validado em ambiente real a 21/09 (`feat/self-service-foundation`, não integrado); M2 em curso; passos 2–6 por fazer | Um lojista real completa o wizard sem operador (critério do M9, BETA §12) |
| L09 | Ensaio antes de trabalhar na caixa, e ativação pelo lojista | A: guarda mecânica na primeira ativação; ativação self-service por fazer (M7) | M7: ativação com gates derivados de estado real, incluindo a alteração ao `ativacao.py` (BETA §10.3) |
| L10 | Replay como gate limitado, no passo «Testar» (A) | A-op (`reprocessar.py`, `eval.py`); gate no produto por fazer (M5) | M5: «Testar» corre sobre a materialização proposta, antes de ativar e antes de publicar, e mostra o resumo ao lojista |
| L11 | Saber quando parar: causas fechadas, etiquetas, resposta para o cliente não ficar à espera | A | Sem regressão |
| L12 | Sem ações irreversíveis: sem `Mail.Send`; Shopify sem métodos de escrita | A | M3: a claim `scp` verificada em cada passagem no modelo delegado (BETA §3.18) |
| L13 | Gestão pelo lojista: configuração (Pendente → Aplicada), ensinar (BETA §3.17), conhecimento e versões, estado da operação, estatísticas mínimas | Dashboard mínimo do M1; o resto por fazer (M4, M5, M7) | M4 · M5 · M7, cada parte na sua macro |
| L14 | Microsoft 365 / Outlook, ligado pelo lojista | A com permissões de aplicação, montadas pelo operador; OAuth delegado por fazer (M3) | M3: OAuth delegado num tenant externo real, incluindo admin consent; regra de honestidade da BETA §3.18 visível; claim da caixa conforme G |
| L15 | Shopify, instalado pelo lojista | Externo: app pública por aprovar (track S); hoje, app própria em lojas nossas | E2 aprovado; instalação por uma loja fora da nossa organização |
| L16 | Comportamento por categoria (B1) | A como campo da loja preenchido na implementação (`esc.temas_sempre_humano`); configuração pelo lojista por fazer | Configuração do lojista aplicada e confirmada pelo runtime; testes que provam que um caso dessa categoria vai sempre para uma pessoa |
| L17 | Correção → Knowledge Candidate, versão mínima assistida (D) | A-op (`medir_deriva.py`, `aprender.py`, `lacunas.py`); ciclo no produto por fazer (M6) | M6: correção → pergunta → candidato tipado → confirmação do lojista → publicação pelo pipeline normal, verificado numa loja real |
| L18 | Utilização de IA e crédito: vista, compra, enforcement | Medição A; ledger em branch (M0); enforcement e compra por fazer (M3, M7) | Sem autorização de gasto não há chamada paga (BETA §3.19); compra na Shopify reconciliada em `CREDIT` (E5). **Claims de preço bloqueadas (F)** |
| L19 | Ajuda e apoio: ajuda contextual, Support Bundle, recuperação sem SQL; apoio humano como fallback | Formato da ajuda em branch (M0); o resto por fazer | Teste de paridade da ajuda; bundle sem segredos; recuperação pela UI (BETA §11.2, §11.4, §11.5) |
| L20 | Triagem sem custo de IA: newsletters e correio automático | A | Sem regressão |
| L21 | Segurança e isolamento por loja — requisito interno | A (isolamento por loja); cifra e auditoria em branch (M0); corretor de credenciais por fazer (M3) | M8: testes de isolamento e de zero fuga entre lojas |

### POST-LAUNCH

Gmail / Google Workspace (C) · envio autónomo e autonomia por categoria B2 (B) ·
Setup Copilot V1 (H) · descoberta a partir de emails históricos (I) · backfill ou
exploração livre de todo o histórico (A) · registo aberto · gestão de equipa · BYOK ·
outros fornecedores de email e outras plataformas de comércio · outros idiomas ·
stock · encomendas com mais de 60 dias · funcionalidades avançadas que o primeiro
Launch não exige. Os restantes itens «AFTER BETA» da BETA §11 que esta decisão não
reclassifica (UI de diffs, notificações, billing integrado, admin multi-cliente)
continuam fora do Launch, salvo decisão posterior.

### INTERNAL

Control plane e APP D1 · agentes de host (provisionamento e sincronização) ·
identidade de host e claim · corretor de credenciais e cifra · comandos idempotentes ·
desired/effective · lease, reserva e ledger de crédito · medição · Cloudflare ·
SQLite por loja · cache de prompt · abstração de fornecedores.

Não se vendem pelo nome. Quando a consequência importa ao lojista, publica-se a
consequência, com o gate da capacidade de que depende:

| Consequência (Product Vision §N) | Depende de | Gate |
|---|---|---|
| N36 — a loja fica preparada depois da configuração | provisionamento automático | M2 ponta a ponta (a loja nasce sozinha no host e reporta estado real) + E4 fechado |
| N35 — o lojista vê o que está pendente e o que já está aplicado | desired/effective | M4 (L13) |
| N20 — configuração, estado e acessos isolados por loja | isolamento, cifra, corretor | Já publicável; no Launch, M3 + M8 (L21) |

## Regras de linguagem de Launch

**Knowledge Discovery: quatro etapas que não se misturam.** Os exemplos da última
coluna são direção; o registo das claims é o Product Vision §N (N11, N12, N31).

| Etapa | O que é | Exemplo, quando PUBLICATION READY |
|---|---|---|
| Descobrir fontes | Seleção de páginas a partir da homepage e das páginas indicadas pelo lojista, com robots e fronteira de rede (KD-2) | «Parte do site da sua loja: trocas, envios, pagamentos.» |
| Extrair candidatos | Uma página por chamada; evidência com URL, sha256 e excerto literal; conflitos determinísticos; perguntas do catálogo, nunca do modelo; nenhum candidato nasce aprovado (KD-4) | «Propõe regras, cada uma com a página de onde veio. Quando duas páginas se contradizem, pergunta-lhe qual vale.» |
| Confirmar | O lojista aprova, edita, rejeita ou pergunta; o runtime confirma | «Nenhuma regra é usada sem a sua confirmação.» |
| Usar em runtime | Materialização proposta → «Testar» → publicação por versão; o runtime lê a versão ativa | «O que confirmar passa a valer a partir dessa versão.» |

Nunca: «aprende sozinho», «lê qualquer coisa», «percebe a sua loja
automaticamente», «configura-se sozinho». Continuam proibidos `crawler → KB ativa`,
`IA → publicação automática` e `texto livre → prompt` (BETA §3.12).

**Self-service: cinco coisas diferentes.** Configuração (o wizard) · provisionamento
(consequência, INTERNAL) · operação diária (o runtime) · gestão do conhecimento
(candidatos, versões, ensinar) · apoio humano (fallback, nunca proposta de valor). A
entrada por convite ou lista de espera controla quem entra; não se descreve como
implementação feita por nós.

**Correções.** Uma correção gera uma pergunta e, no máximo, um candidato. Nada entra
em uso sem confirmação do lojista e sem o pipeline normal de publicação. Nunca uma
alteração humana vai diretamente para o prompt ativo.

## Publication gate

> **Regra.** Uma claim de Launch pode existir no source e em previews antes de a
> capacidade estar pronta. O site público só contém a claim depois de o gate técnico
> da capacidade fechar com evidência. As claims NUNCA (Product Vision N25) não entram
> em estado nenhum.

| Estado | Significa | Quem marca |
|---|---|---|
| **LAUNCH COPY READY** | O texto final da claim está aprovado e ligado a uma capacidade desta decisão e ao seu gate. É o estado de que a claim precisa para entrar na versão do site que vai ser publicada; em source e previews podem existir rascunhos antes disso | Responsável do projeto |
| **PUBLICATION READY** | O gate mínimo da capacidade fechou, com evidência registada: teste em `main`, verificação ponta a ponta com loja real, aprovação externa (Shopify, Microsoft) ou medição. Só então a claim pode ir para o site público | Responsável do projeto, sobre a evidência. Nunca se infere de «o código existe»: construído ≠ disponível |

- **Registo.** A Publication Matrix do
  [Product Vision §N](../product/PRODUCT-VISION-WEBSITE.md) é o registo canónico das
  claims: cada linha tem a capacidade (L01–L21), o estado de publicação e, quando
  muda de estado, a data, quem aprovou e a evidência.
- **Publicar** uma versão do site exige que todas as claims presentes estejam
  PUBLICATION READY. Se o gate de uma claim não fechar a tempo, a claim sai dessa
  versão ou a publicação espera.
- As claims que já eram publicáveis antes desta decisão (linhas SIM da matriz) contam
  como PUBLICATION READY enquanto a capacidade não regredir no percurso de Launch,
  exceto a N19 (G).
- **Mecanismo técnico** — registo legível por máquina e verificação no build de
  publicação — não faz parte desta decisão; pode ser proposto como trabalho separado.

## Direção para a adaptação da homepage

Base aprovada; a copy final passa por LAUNCH COPY READY.

- **Preserva-se:** o Hero e «Quando pára» do C1, congelados; o CTA «Avaliar a minha
  loja»; o ritmo Claridade. Nenhum capítulo novo sem necessidade, e nenhuma grelha
  de funcionalidades: uma capacidade só entra se mudar o que o visitante percebe num
  caso, e aparece como consequência dentro de um objeto (caso, regra, linha), nunca
  como cartão. Infraestrutura só como frase de consequência.
- **As regras da sua loja:** entra a descoberta (L06) com as quatro etapas; o exemplo
  de conflito passa a página vs página (I); as versões entram numa linha (L05);
  ensinar numa frase (L13). O ciclo de correções (L17) entra primeiro como segundo
  movimento deste capítulo, e só ganha capítulo próprio se não couber sem densidade.
- **Começa em ensaio:** «Veja primeiro o que faria» (J); a escada real e o «Testar»
  (L09, L10), sem prometer análise do histórico.
- **Começar:** os passos do wizard (L08); a loja preparada como consequência; a gestão
  pelo lojista (L13); o apoio como fallback (L19); a entrada por convite ou lista de
  espera (E).
- **Limites e FAQ:** stock e 60 dias passam para o FAQ (J); a claim da caixa segue G;
  Gmail não aparece como suportado (C); nenhuma claim de preço (F).
- **Comportamento por categoria (L16), PROPOSTA:** cabe na demonstração «A mesma
  pergunta, três lojas», onde a Loja C já mostra uma situação que vai para uma
  pessoa, ou numa linha em «Começar». Decide-se na adaptação.

## O que permanece

- A ausência de `Mail.Send` e o Shopify só em leitura (BETA §16): o produto não envia
  emails nem altera encomendas.
- Nenhuma publicação de conhecimento é automática; o humano que aprova é o lojista
  (BETA §3.12, §8).
- Nenhum candidato nasce aprovado; as perguntas ao lojista vêm do catálogo (KD-4).
- O caminho crítico, as macros e o track S da BETA §12, com o M9 como validação com
  lojistas reais. O único ajuste é tirar o Setup Copilot V1 do caminho do Launch.
- O modelo económico da BETA §3.19, só para a beta privada.
- As decisões P1–P5 do Product Vision; E precisa a P3 (o CTA mantém-se no Launch) e D
  precisa a P4 (no Launch, o ciclo mínimo existe no produto).

## Documentos atualizados nesta alteração

| Documento | O que muda |
|---|---|
| [Product Vision](../product/PRODUCT-VISION-WEBSITE.md) | P6; §N passa a registo de claims com os dois estados; §C, §M, §A.2 e §1 apontam para aqui onde o alvo mudou |
| [BETA-ARCHITECTURE](../architecture/BETA-ARCHITECTURE.md) | Registo desta decisão; notas em §3.18 (G), §3.19 (F), §9 (A), §10.1 (B), §11 e §11.3 (B1, H) e §12 (Copilot fora do caminho) |
| [ROADMAP](../../ROADMAP.md) | Estado atual; §4.2 (publicação), §4.3 (F), §4.5 (I), Fase 6 (C), Fase 7 (A, B, D), próximos gates (publicação) |
| [Master Brief](../website-v3/MASTER-BRAND-PRODUCT-BRIEF.md) | Emenda no topo, com ponteiros em §6 e §20 |
| [`2026-09-17-beta-self-service-first.md`](2026-09-17-beta-self-service-first.md) | Linha de supersede parcial (H) |

**Revistos só na adaptação da homepage.** Descrevem a homepage de `f373a05`, anterior
a esta decisão, e não se reescrevem em silêncio:

- `docs/website-v3/DIRECTION-PROTOTYPE.md`, registo da homepage: as regras «feito
  durante a implementação acompanhada», a lista de claims excluídas (descoberta
  automática, replay, self-service, «beta», versões, autonomia) e a contradição como
  «Exemplo · conversa de implementação»;
- `docs/website-v3/CREATIVE-DIRECTION.md` §4, §7 e §13: «não representar… um
  configurador self-service», «não simula onboarding self-service», replay como
  roadmap;
- `website/tests/claridade-home.test.js`: exige «Acesso limitado à caixa de apoio»,
  «Por convite. Implementação acompanhada.» e «Durante a implementação, reunimos…», e
  proíbe «self-service», «replay» e «versões».

**Não alterado:** `docs/project-memory/ROADMAP.md`. Só lista iniciativas, e pela regra
do próprio ficheiro as decisões aceites não são iniciativas automaticamente; as
decisões da beta também não constam lá.

## Pontos que esta decisão não resolve

- **Pricing** e qualquer claim de custo (F).
- **Copy final da caixa** (G), no gate de M3. A BETA §3.18 descreve o ecrã de
  consentimento e o dashboard com «o assistente só lê a caixa X», formulação que o
  website deixou de usar a 24/09 porque o assistente também cria rascunhos e aplica
  etiquetas: a rever em M3.
- **O corpus e o critério de «correto» do «Testar»** numa loja nova, sem histórico
  anotado (M5).
- **Como se implementa o B1**: configuração por categoria no runtime ou extensão do
  campo atual. Fica para o desenho da macro que o construir.
- A palavra «beta» na copy pública (o Master Brief §8 continua a desaconselhá-la) e a
  listagem visível na Shopify App Store (non-goal da BETA §15; a listagem por link
  direto da BETA §7.6 é compatível com a entrada por convite ou lista de espera).

## Revisitar quando

- O pricing for decidido;
- M3 verificar os cenários Microsoft reais, o que fecha a copy de G;
- A Shopify aprovar ou recusar a app pública (E2);
- A descoberta tiver precisão e esforço de revisão medidos em lojas reais;
- O M9 produzir evidência que contradiga uma capacidade LAUNCH;
- Houver sinal comercial para Gmail (C);
- Alguém propuser B2: exige decisão nova e explícita sobre `Mail.Send`, que esta não
  cobre.
