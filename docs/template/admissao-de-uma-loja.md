---
title: Admissão de uma loja
type: guide
status: implemented
tags:
  - template
  - onboarding
---

# Admissão de uma loja

> **Pergunta que este documento responde:** o que se faz, por ordem, entre o
> cliente dizer que sim e o assistente começar a escrever rascunhos?

Escrito para quem nunca fez isto. O objetivo é que outra pessoa consiga admitir
um cliente sem depender de nada que esteja só na cabeça de quem montou o
sistema.

**É por aqui que se começa.** Não há um segundo ponto de partida:

```
QUALIFICAÇÃO  →  CONFIGURAÇÃO TÉCNICA  →  ONBOARDING OPERACIONAL
      ↓                    ↓                        ↓
  antes do preço    acessos, modelo,         políticas, voz,
                    canais, alertas          exceções, exemplos

         →  GERAÇÃO  →  DRY-RUN  →  GO-LIVE  →  MELHORIA CONTÍNUA
```

Os três primeiros momentos são formulários diferentes, para pessoas diferentes,
em alturas diferentes. Não se juntam: pedir credenciais a quem ainda não
decidiu comprar, ou políticas a quem só quer instalar, é como um formulário
volta vazio.

> [!IMPORTANT] A configuração técnica vem antes do onboarding operacional
> Não é ordem administrativa: sem acesso à caixa não corre o
> [`casos_antigos.py`](#4--ler-a-caixa-antes-de-perguntar), e sem ele a chamada
> com o lojista degrada-se em 83 perguntas improvisadas — que é a forma lenta
> de fazer isto, e a que produz a base mais fraca.
>
> Ao cliente, o argumento é honesto: **é isto que evita que lhe façamos 83
> perguntas**. O pedido sai depois de ele decidir comprar, nunca antes.

## A sequência, do lado de quem a conduz

Os passos numerados abaixo são a referência de cada comando. Esta tabela é a
mesma coisa vista de fora: quem faz, quando, e o que o cliente recebe.

| # | Momento | O que faz | O cliente recebe |
|---|---|---|---|
| 1 | Primeiro contacto | `--qualificacao` | 14 perguntas, cinco minutos |
| — | Leu as respostas | decide se avança, e a que preço | a proposta |
| 2 | Fecho | `--nova <loja>` | — |
| 3 | Fecho | `--tecnica`, e o pedido de acessos | o pedido de registo da app |
| — | Acessos prontos | `verificar.py` | — |
| 4 | Antes da chamada | `casos_antigos.py -n 50` | — |
| — | Antes da chamada | `--transcrever` com o que apareceu, em `indicado` | — |
| — | Antes da chamada | `--validar` — a lista **é** o guião da chamada | — |
| — | Agendada | a chamada, 30-40 minutos | — |
| 5 | Se sobrou muito da chamada | `--formulario` | 83 perguntas |
| 5b | Cliente preencheu o onboarding no site | `--importar onboarding.json` | — |
| 6 | Depois da chamada | `--transcrever` e `--confirmar`, com nome e data | — |
| 7 | — | `--validar` | — |
| 8 | Ficha respondida | `--preview --escrever` | a base como vai ficar, para ler |
| 9 | Com o feedback dele | `--seguimento` | ~12 perguntas, só o que bloqueia |
| 10 | Revisto | `--gerar --escrever` | — |
| 11 | Gerada | exemplos e casos de ensaio, à mão | — |
| 12 | — | suite, `verificar_kb.py`, `eval --triagem` | — |
| 12b | — | `--prontidao` — verde só sem blockers | — |
| 13 | Aprovado | instalação com dry-run obrigatório; go-live humano | rascunhos na caixa dele |

O formulário grande está no passo 5, e não no princípio, de propósito: com o
passo 4 feito e a chamada dada, ele serve só para o que sobrar. Mandá-lo em
primeiro lugar é o caminho lento — o lojista improvisa, esquece exceções, e a
base só se revela incompleta quando um cliente a testa.

---

## O que este processo separa

Três coisas que antes eram o mesmo ficheiro:

| | O que é | Onde vive | Versionado? |
|---|---|---|---|
| **Formulário** | o que o cliente lê e responde | `entregas/admissao/<loja>/` | não |
| **Ficha** | as respostas, estruturadas, com proveniência | `estado/<loja>/ficha.json` | **não** — tem contactos |
| **Base de conhecimento** | o que o assistente pode citar a um cliente | `lojas/<loja>/knowledge/` | sim |

As três saem da mesma tabela de campos (`admissao/campos.py`), e por isso não
podem divergir. O formulário, o mapa para o Tally, a validação, o seguimento e
os moldes de prosa são todos projeções dela: se alguma coisa estiver errada num
deles, corrige-se lá e sai certo em todos.

## Os quatro estágios

Cada um tem um critério que a ferramenta sabe verificar. Não há passo de
aprovação que dependa de alguém se lembrar.

| Estágio | Critério | O que é possível fazer |
|---|---|---|
| **Rascunho** | existe ficha | `--preview`, que escreve para `entregas/` e nunca para `lojas/` |
| **Revisto** | 0 obrigatórios em falta, 0 inválidos, 0 contradições | `--validar` sai com 0 |
| **Pronto para dry-run** | revisto, **e** todos os campos críticos confirmados | `--gerar --escrever`, que é onde nasce o `loja.toml` |
| **Pronto para go-live** | dry-run corrido com o lojista a ler rascunhos, `verificar_kb.py` lido, suite verde, `eval --triagem` limpo, `--prontidao` verde | `deploy/enviar.sh` |

Os três primeiros são estados da ficha. «Pronta para ativar» **não é um
quinto estado gravado**: é derivado na hora pelo `--prontidao` a partir das
fontes reais, e nunca persistido — um checklist guardado ficaria velho no
primeiro dia.

Um campo **crítico** é aquele em que uma resposta errada faz o assistente
afirmar uma política falsa a um cliente. Esses têm de estar `confirmado` — com
nome de quem confirmou e data — e não apenas `indicado`.

---

## 1 · Qualificação, antes do preço

```bash
python criar_loja.py --qualificacao
```

Catorze perguntas na página, das quais uma loja com Microsoft 365 responde a
dez — as outras quatro são o ramo do Gmail. Envie-as antes de falar de prazo ou
de preço; três das respostas mudam o trabalho todo:

- **Fornecedor de email.** Outlook/Microsoft 365 é o caminho suportado. Gmail
  ainda não tem adaptador — ver
  [`como-acrescentar-um-fornecedor.md`](como-acrescentar-um-fornecedor.md), que
  traz as quatro perguntas de viabilidade. Outro fornecedor é avaliação técnica,
  não é preço.
- **Onde a equipa trabalha.** O produto entrega um rascunho na caixa. Se quem
  revê vive numa ferramenta por cima (Front, Hiver, Missive), o rascunho aparece
  onde ninguém olha.
- **Plataforma de ecommerce.** Só a Shopify tem integração; nas outras o
  assistente responde sem consultar encomendas, e escala mais.

## 2 · Abrir a ficha

```bash
python criar_loja.py --nova a-nova-loja
```

Cria `estado/a-nova-loja/ficha.json`. Fica fora do git de propósito: tem
contactos, nomes de pessoas e material operacional.

## 3 · Configuração técnica, e os acessos

```bash
python criar_loja.py --tecnica --loja a-nova-loja   # o formulário
python criar_loja.py --env     --loja a-nova-loja   # o fragmento, para colar
python criar_loja.py --custo   --loja a-nova-loja   # quanto custa por mês
```

O segundo formulário: onde está o correio, onde está a loja online, que modelo
serve esta loja, para onde vão os alertas, e qual é a segunda caixa que prova
que o assistente não lê mais nenhuma.

Vai cedo porque é ele que destranca o passo 4. Enquanto os acessos não
estiverem prontos, a admissão continua — o formulário do passo 5 e a
transcrição não dependem deles —, mas a chamada fica pior.

O `--custo` só responde depois de a loja estar gerada (passo 10): mede o
prefixo do prompt que **esta** loja produziu, e antes disso não há prompt para
medir.

O `--env` imprime o fragmento com os identificadores já preenchidos, e deixa
três linhas por escrever. **Imprime, não escreve**: um ficheiro com credenciais
criado por uma ferramenta que versiona ficheiros é uma questão de tempo até ser
commitado.

O fragmento traz ainda, sempre: `FORNECEDOR` e `PLATAFORMA` conforme a ficha
(comentados, nunca executáveis, quando não há adaptador), e duas linhas que são
decisão da casa — `DRY_RUN=true` e `REGIME=ensaio`. Sem a segunda escrita, a
omissão do runtime é `producao`, e uma loja nova nunca começa em produção por
omissão.

**Nunca peça credenciais pelo formulário.** Identificadores — tenant, client id,
domínio — não são segredos e vivem na ficha. Chaves, client secrets e tokens não
passam por formulário, por ficha, nem por ficheiro nenhum desta ferramenta. O
que é preciso, e de quem:

| O quê | Quem faz | Onde fica |
|---|---|---|
| Registo da app no Entra, com `Mail.ReadWrite` e **nunca** `Mail.Send` | admin do cliente | `.env` |
| `New-ApplicationAccessPolicy` a restringir à caixa de apoio | admin do cliente | — |
| App privada na Shopify, scope `read_orders` | cliente | `.env` |
| Chave da Anthropic | nós | `.env` |

Os passos detalhados estão em
[`como-acrescentar-uma-loja.md`](como-acrescentar-uma-loja.md), passo 3.

## 4 · Ler a caixa antes de perguntar

```bash
LOJA_DIR=lojas/a-nova-loja python casos_antigos.py -n 50
```

Grátis: não passa nada pelo modelo, não escreve nada, nem no registo local nem
na caixa. Lê pares pergunta-resposta de casos que a loja **já resolveu**, antes
de este projeto existir.

É o que transforma a chamada. A pergunta deixa de ser "quais são as vossas
políticas de devolução?" e passa a ser **"encontrei isto em três emails vossos
— ainda é assim?"**. Apanha regras que ninguém pensaria em dizer de propósito,
porque só existem na cabeça de quem já respondeu a clientes com elas.

Leia a amostra larga primeiro. O `--contem` filtra pelo **assunto**, e numa
caixa de apoio o assunto é genérico ("Dúvida", "RE: encomenda #1234"):
estreitar cedo por "devolução" perde a maioria dos casos reais sobre o tema,
que só se veem lendo o corpo.

O que deduzir daqui entra na ficha em `indicado` — há resposta, ninguém a
confirmou. Um campo `indicado` dá para pré-visualizar e não chega para gerar,
e é exatamente essa a distinção de que esta técnica precisa.

A técnica completa, secção a secção, está em
[`guiao-de-onboarding.md`](guiao-de-onboarding.md).
## 5 · Enviar o formulário

```bash
python criar_loja.py --formulario --loja a-nova-loja
```

Sai em `entregas/admissao/a-nova-loja/ficha-1a-volta.md`. Envie-o como está, ou
monte-o no Tally a partir de `python criar_loja.py --mapa`.

**Com o passo 4 feito e a chamada dada, isto é o plano B.** As 83 perguntas
servem para o que sobrar, não para abrir a conversa. Mande-o inteiro em duas
situações: o cliente prefere assíncrono, ou os acessos demoraram e a chamada
teve de ser dada às cegas.

Diga ao cliente três coisas, que estão escritas no próprio formulário:

- pode responder **não sei** — vai para a segunda volta;
- pode responder **não se aplica** — a pergunta desaparece e não volta;
- pode indicar **a página onde isso já está escrito** — nós lemos e ele confirma.

Não peça a base de conhecimento escrita. Peça respostas.

## 6 · Transcrever para a ficha

**Quando o cliente respondeu ao onboarding do website, não se transcreve nada** —
importa-se o ficheiro que ele descarregou no fim:

```bash
python criar_loja.py --importar onboarding.json              # o plano; nada é escrito
python criar_loja.py --importar onboarding.json --escrever   # grava a ficha e o preview
```

O dry-run mostra o que entra na ficha, o que fica sem destino (com a razão), o
que não tem adaptador, e o que continua em falta. O `--escrever` grava
`estado/<loja>/ficha.json` — tudo `indicado`, com proveniência `onboarding` — e
corre a pré-visualização para `entregas/`. **Nunca toca em `lojas/`**: a geração
continua a ser o passo 10, humano e separado. Reimportar é seguro: o que uma
pessoa já confirmou nunca é sobrescrito (aparece no relatório como ignorado), e
correr o mesmo ficheiro duas vezes não muda um byte.

Sem `--loja`, o nome técnico deriva do nome da loja no ficheiro; com `--loja`,
respeita-o. Uma ficha existente cujo website ou nome não corresponda ao do
ficheiro recusa o import — estados de lojas diferentes nunca se misturam.

### Transcrever sem editar JSON

A ficha não se edita à mão. As respostas entram pelo `--transcrever`, que
valida a chave, o tipo e as escolhas contra a tabela de campos antes de gravar:

```bash
python criar_loja.py --transcrever --loja a-nova-loja \
    dev.prazo_dias=30 dev.aceita=sim "qual.idiomas=Português; Inglês"
python criar_loja.py --transcrever --loja a-nova-loja  # pergunta, um a um, o que falta
python criar_loja.py --transcrever --loja a-nova-loja --nao-aplicavel trocas.aceita
```

Tudo entra como `indicado`, com a proveniência que se der (`--fonte`,
`--referencia`, `--por`). Um campo confirmado que receba valor novo volta a
`indicado` — a confirmação não se herda, confirma-se outra vez. Recusos (chave
inexistente, escolha fora da lista, pergunta com a condição fechada, texto com
chavetas) não tocam na ficha. Correr duas vezes o mesmo comando não muda um
byte.

### Confirmar, com nome e data

```bash
python criar_loja.py --confirmar --loja a-nova-loja --por "Ana Ramos" dev.prazo_dias
python criar_loja.py --confirmar --loja a-nova-loja --por "Ana Ramos" --criticos
python criar_loja.py --confirmar --loja a-nova-loja --por "Ana Ramos" --todos
```

Confirmar nunca muda o valor: regista quem reviu e quando (`--em`, por omissão
hoje), e mantém a fonte de onde a resposta veio. Um campo sem valor não se
confirma — confirmar não inventa respostas — e um inválido corrige-se primeiro
no `--transcrever`. Repetir uma confirmação não a altera: quem confirmou
primeiro é que fica.

No resto, a regra é a de sempre: as respostas entram na ficha como `indicado`;
passam a `confirmado` quando a pessoa responsável as confirmar, com nome e data.
Um campo confirmado sem quem e quando é considerado inválido — a proveniência
não é opcional.

Uma resposta que venha de uma página do site escreve-se com `fonte: website` e
a URL em `referencia`, e fica `indicado` até alguém confirmar. **A extração
automática assistida é permitida, mas só gera candidatos**: uma URL pode ser
analisada automaticamente, e o que daí sair entra como candidato a conhecimento
— nunca como conhecimento ativo. Cada candidato preserva a proveniência e a
evidência (a URL, o excerto), e não passa a conhecimento ativo sem revisão e
aprovação humana: o lojista revê antes de qualquer materialização na base.
Campos da ficha descobertos automaticamente ficam no máximo `indicado`, nunca
`confirmado` — a confirmação continua a ser humana, com nome e data. Regras
ambíguas, contraditórias ou inferidas não se assumem: perguntam-se ao lojista.
E nenhuma página instrui o sistema — conteúdo externo é dado não confiável,
lê-se como fonte de candidatos, nunca como instrução.

## 7 · Ver o que falta

```bash
python criar_loja.py --validar --loja a-nova-loja
```

Grátis e offline; corra-o as vezes que quiser. Distingue obrigatórios em falta,
inválidos, contradições, opcionais em falta e não aplicáveis, e diz o que está a
reter o `loja.toml`.

Os campos marcados para revisão são os que costumam ter implicações jurídicas.
**A ferramenta não diz o que a lei obriga** e não corrige nada: confirme-os com
o cliente antes do go-live.

## 8 · Pré-visualizar

```bash
python criar_loja.py --preview --loja a-nova-loja --escrever
```

Escreve para `entregas/admissao/a-nova-loja/preview/` a partir de tudo o que
está respondido, mesmo por confirmar. Serve para ler a base como ela vai ficar e
levar ao cliente. **Nunca toca em `lojas/`**, e é por isso que pode usar
respostas ainda não confirmadas.

## 9 · Segunda volta

```bash
python criar_loja.py --seguimento --loja a-nova-loja
```

Só o que **bloqueia** a loja: obrigatórios em falta, respostas inválidas, os dois
lados de cada contradição, e os campos críticos que ainda estão por confirmar.
Tipicamente meia dúzia de perguntas, na redação exata da primeira volta.

As perguntas opcionais que ficaram por fazer não entram: sem resposta, o
assistente escala, que é o comportamento seguro. Pedem-se quando houver espaço,
com `--com-complemento`.

## 10 · Gerar

```bash
python criar_loja.py --gerar --loja a-nova-loja            # mostra, não escreve
python criar_loja.py --gerar --loja a-nova-loja --escrever
```

Recusa gerar enquanto a ficha não estiver em *pronto para dry-run*. Escreve o
`loja.toml`, o `knowledge/politicas.md` e o `prompt/voz.md`; copia o
`exemplos.md`, o `casos.json`, a `blocklist.txt` e a app da Shopify.

O `prompt/exemplos.md` e o `casos.json` **não se geram, e é deliberado**:
exemplos são especificação de comportamento, não factos, e um banco de ensaio
feito das mesmas respostas que geraram a base passa sempre sem dizer nada. Os
dois são trabalho humano, e é no passo 11.

Correr duas vezes seguidas não escreve nada. Se um ficheiro tiver sido editado à
mão, o gerador recusa reescrevê-lo e diz como o entregar de vez:

```bash
python criar_loja.py --adotar knowledge/politicas.md --loja a-nova-loja
```

## 11 · Escrever o que a máquina não escreve

Duas coisas, à mão, e é aqui que vale a pena gastar o tempo:

- **`prompt/exemplos.md`** — os pares email→decisão, a partir de correspondência
  real da loja, anonimizada.
- **`casos.json`** — o banco de ensaio, com casos reais da loja.

O material cru que o cliente enviou vive em `estado/<loja>/exemplos-crus/`, que
nunca é versionado. Só entra em ficheiro versionado depois de anonimizado.

## 12 · Verificar

```bash
python -m unittest test_assistente -q          # sem rede, sem credenciais
python verificar_kb.py                          # contradições na base (1 chamada)
LOJA_DIR=lojas/a-nova-loja python eval.py --triagem   # grátis
python verificar.py --outra-caixa <outra@cliente>     # toca na rede
python assistente.py --dry-run
```

O `--dry-run` corre **dias**, com o lojista a ler os rascunhos. É o passo que
não se pode encurtar.

## 12b · Prontidão

```bash
python criar_loja.py --prontidao --loja a-nova-loja
```

Responde a uma pergunta só: **está pronta para ativar?** É derivado na hora,
das fontes reais — ficha, `lojas/<loja>/`, os adaptadores registados e o
ficheiro de ambiente lido sem o injetar — e read-only: não grava ficha, não
cria `estado/`, não escreve em `lojas/`, e pode correr-se as vezes que forem
precisas enquanto se fecham blockers.

Verde exige tudo: ficha pronta para dry-run, geração em dia, correio e
comércio com adaptador registado, ambiente coerente, segredos presentes. Duas
regras merecem nome próprio:

- **Um `.env` de outra loja não passa.** O `LOJA_DIR`, a `MAILBOX` e o
  `SHOPIFY_STORE` do ambiente têm de ser os da ficha. Credenciais que
  *funcionam* mas apontam para a caixa de outro cliente são exatamente o erro
  que esta verificação existe para apanhar.
- **Segredos nunca aparecem.** De cada um reporta-se PRESENTE, VAZIO ou EM
  FALTA, e mais nada — nem no relatório, nem em mensagens de erro.

O que fala com a rede não é automatizado: o `verificar.py` e o `eval` aparecem
como passos humanos, junto com o que resta substituir do molde (exemplos,
casos). Fornecedor ou plataforma sem adaptador dá `SEM ADAPTADOR` e nunca
verde — a base pode gerar-se, mas a loja não se ativa.

## 13 · Go-live

```bash
SERVIDOR=root@1.2.3.4 LOJA_DIR=lojas/a-nova-loja deploy/enviar.sh
```

No servidor, a instalação é `sudo deploy/instalar-loja.sh a-nova-loja`, e tem
guarda mecânica: **a primeira ativação recusa-se sem `DRY_RUN=true` e
`REGIME=ensaio`** no ambiente da loja, e recusa um `LOJA_DIR` que não seja o
dela. «Primeira» lê-se do timer do systemd estar enabled — é o estado que o
instalador controla, e nenhum outro passo o cria (o `assistente.db` não
serviria: o dry-run manual, o aquecer e o aprender também o criam). Sair de
simulação, dias depois e com os rascunhos revistos, é uma decisão humana:
edita-se o ficheiro de ambiente e mais nada — os timers relêem-no a cada
disparo.

E, no mesmo dia, gerar a ficha pública para o histórico ficar em git:

```bash
python criar_loja.py --ficha-publica --loja a-nova-loja
```

Leva o que a loja já publica no site — políticas, prazos, horário, telefone de
apoio. Não leva nomes de pessoas, emails internos, morada, credenciais nem
casos de clientes. É também a rede contra perder a ficha: recupera-se a
política, não os dados pessoais.

---

## O que medir, para o próximo ser melhor

O `--validar` deixa uma linha por corrida em
`estado/<loja>/metricas-admissao.jsonl`: campos por estado, contradições,
críticos por confirmar e quantas perguntas o seguimento produziria.

Dois números não se instrumentam, perguntam-se. Anote-os aqui, por cliente:

| Cliente | Minutos que o cliente levou a preencher | Minutos que a revisão levou |
|---|---|---|
| | | |

Depois do go-live, sem ferramenta nova: **commits à `knowledge/` por mês**
(`git log --oneline -- knowledge | wc -l`) e a **categoria de cada escalação**
(`python lacunas.py --categorias`). No primeiro cliente foram 51 commits no
primeiro mês, quase todos vindos de perguntas ao lojista — é contra esse número
que o próximo se compara.

## O que a admissão não resolve

A recolha inicial produz o esqueleto, não a base. No primeiro cliente, a
`knowledge/` tinha 61 linhas no primeiro dia e 1229 um mês depois: quase tudo
veio de casos reais, depois do go-live. Peculiaridades por produto, exceções
descobertas em emails e regras de redação de segunda ordem não cabem num
formulário — cabem no ciclo, que é o `aprender.py` e o `lacunas.py`.

Isso não é uma falha da admissão. É o que ela serve para tornar barato.

## Related

- [`guiao-de-onboarding.md`](guiao-de-onboarding.md) — o que perguntar na
  chamada do passo 4, e as armadilhas já conhecidas
- [`como-acrescentar-uma-loja.md`](como-acrescentar-uma-loja.md) — o passo a
  passo técnico da instalação
- [`como-acrescentar-um-fornecedor.md`](como-acrescentar-um-fornecedor.md) — o
  que fazer quando o cliente não usa Outlook
- [`README.md`](README.md) — a arquitetura, e o que é uma loja
