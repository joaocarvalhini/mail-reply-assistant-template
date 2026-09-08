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
QUALIFICAÇÃO  →  ONBOARDING OPERACIONAL  →  CONFIGURAÇÃO TÉCNICA
      ↓                    ↓                        ↓
  antes do preço    políticas, voz,           correio, comércio,
                    exceções, exemplos        modelo, canais

         →  GERAÇÃO  →  DRY-RUN  →  GO-LIVE  →  MELHORIA CONTÍNUA
```

Os três primeiros momentos são formulários diferentes, para pessoas diferentes,
em alturas diferentes. Não se juntam: pedir credenciais a quem ainda não
decidiu comprar, ou políticas a quem só quer instalar, é como um formulário
volta vazio.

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
| **Pronto para go-live** | dry-run corrido com o lojista a ler rascunhos, `verificar_kb.py` lido, suite verde, `eval --triagem` limpo | `deploy/enviar.sh` |

Um campo **crítico** é aquele em que uma resposta errada faz o assistente
afirmar uma política falsa a um cliente. Esses têm de estar `confirmado` — com
nome de quem confirmou e data — e não apenas `indicado`.

---

## 1 · Qualificação, antes do preço

```bash
python criar_loja.py --qualificacao
```

Dez perguntas. Envie-as antes de falar de prazo ou de preço; três das respostas
mudam o trabalho todo:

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

## 3 · Enviar o formulário

```bash
python criar_loja.py --formulario --loja a-nova-loja
```

Sai em `entregas/admissao/a-nova-loja/ficha-1a-volta.md`. Envie-o como está, ou
monte-o no Tally a partir de `python criar_loja.py --mapa`.

Diga ao cliente três coisas, que estão escritas no próprio formulário:

- pode responder **não sei** — vai para a segunda volta;
- pode responder **não se aplica** — a pergunta desaparece e não volta;
- pode indicar **a página onde isso já está escrito** — nós lemos e ele confirma.

Não peça a base de conhecimento escrita. Peça respostas.

## 4 · Transcrever para a ficha

As respostas entram na ficha como `indicado`; passam a `confirmado` quando a
pessoa responsável as confirmar, com nome e data. Um campo confirmado sem quem
e quando é considerado inválido — a proveniência não é opcional.

Uma resposta que venha de uma página do site escreve-se com `fonte: website` e
a URL em `referencia`, e fica `indicado` até alguém confirmar. **Não há extração
automática**: a URL serve de fonte e de material para transcrever.

## 5 · Ver o que falta

```bash
python criar_loja.py --validar --loja a-nova-loja
```

Grátis e offline; corra-o as vezes que quiser. Distingue obrigatórios em falta,
inválidos, contradições, opcionais em falta e não aplicáveis, e diz o que está a
reter o `loja.toml`.

Os campos marcados para revisão são os que costumam ter implicações jurídicas.
**A ferramenta não diz o que a lei obriga** e não corrige nada: confirme-os com
o cliente antes do go-live.

## 6 · Pré-visualizar

```bash
python criar_loja.py --preview --loja a-nova-loja --escrever
```

Escreve para `entregas/admissao/a-nova-loja/preview/` a partir de tudo o que
está respondido, mesmo por confirmar. Serve para ler a base como ela vai ficar e
levar ao cliente. **Nunca toca em `lojas/`**, e é por isso que pode usar
respostas ainda não confirmadas.

## 7 · Segunda volta

```bash
python criar_loja.py --seguimento --loja a-nova-loja
```

Só o que **bloqueia** a loja: obrigatórios em falta, respostas inválidas, os dois
lados de cada contradição, e os campos críticos que ainda estão por confirmar.
Tipicamente meia dúzia de perguntas, na redação exata da primeira volta.

As perguntas opcionais que ficaram por fazer não entram: sem resposta, o
assistente escala, que é o comportamento seguro. Pedem-se quando houver espaço,
com `--com-complemento`.

## 8 · Gerar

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
dois são trabalho humano, e é no passo 10.

Correr duas vezes seguidas não escreve nada. Se um ficheiro tiver sido editado à
mão, o gerador recusa reescrevê-lo e diz como o entregar de vez:

```bash
python criar_loja.py --adotar knowledge/politicas.md --loja a-nova-loja
```

## 9 · Configuração técnica, e os acessos

```bash
python criar_loja.py --tecnica --loja a-nova-loja   # o formulário
python criar_loja.py --env     --loja a-nova-loja   # o fragmento, para colar
python criar_loja.py --custo   --loja a-nova-loja   # quanto custa por mês
```

O terceiro momento, e o terceiro formulário: onde está o correio, onde está a
loja online, que modelo serve esta loja, para onde vão os alertas, e qual é a
segunda caixa que prova que o assistente não lê mais nenhuma.

O `--env` imprime o fragmento com os identificadores já preenchidos, e deixa
três linhas por escrever. **Imprime, não escreve**: um ficheiro com credenciais
criado por uma ferramenta que versiona ficheiros é uma questão de tempo até ser
commitado.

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

## 10 · Escrever o que a máquina não escreve

Duas coisas, à mão, e é aqui que vale a pena gastar o tempo:

- **`prompt/exemplos.md`** — os pares email→decisão, a partir de correspondência
  real da loja, anonimizada.
- **`casos.json`** — o banco de ensaio, com casos reais da loja.

O material cru que o cliente enviou vive em `estado/<loja>/exemplos-crus/`, que
nunca é versionado. Só entra em ficheiro versionado depois de anonimizado.

## 11 · Verificar

```bash
python -m unittest test_assistente -q          # sem rede, sem credenciais
python verificar_kb.py                          # contradições na base (1 chamada)
LOJA_DIR=lojas/a-nova-loja python eval.py --triagem   # grátis
python verificar.py --outra-caixa <outra@cliente>     # toca na rede
python assistente.py --dry-run
```

O `--dry-run` corre **dias**, com o lojista a ler os rascunhos. É o passo que
não se pode encurtar.

## 12 · Go-live

```bash
SERVIDOR=root@1.2.3.4 LOJA_DIR=lojas/a-nova-loja deploy/enviar.sh
```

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

- [`como-acrescentar-uma-loja.md`](como-acrescentar-uma-loja.md) — o passo a
  passo técnico da instalação
- [`como-acrescentar-um-fornecedor.md`](como-acrescentar-um-fornecedor.md) — o
  que fazer quando o cliente não usa Outlook
- [`README.md`](README.md) — a arquitetura, e o que é uma loja
