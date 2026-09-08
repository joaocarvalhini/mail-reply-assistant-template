---
title: Guião de onboarding de uma loja nova
type: guide
status: implemented
tags:
  - template
  - onboarding
  - knowledge-base
---

# Guião de onboarding de uma loja nova

> **Pergunta que este documento responde:** o que perguntar ao lojista, por
> que ordem, e que armadilhas antecipar — para o passo 6 do
> [[como-acrescentar-uma-loja|guia de instalação]] deixar de ser "conte com
> dias" e passar a ser uma chamada de 30-40 minutos.

Este guião não substitui o
[`politicas.md.template`](../../lojas/exemplo/knowledge/politicas.md.template)
— dá-lhe uma ordem, uma técnica de entrevista, e as armadilhas que já
custaram tempo a descobrir em produção, para as antecipar em vez de as
encontrar depois.

## A versão para usar ao vivo

Este documento tem uma versão interativa em [`guiao-de-onboarding.html`](guiao-de-onboarding.html)
— checklist com checkboxes, campos que crescem enquanto escreve, e um botão
que gera o rascunho de `politicas.md` no fim, pronto a colar.

Há duas formas de a abrir, e não são equivalentes:

- **Publicada em claude.ai** — é a versão a usar nas chamadas a sério.
  Guarda o histórico de cada loja numa base de dados partilhada: fecha a
  aba, volta amanhã, o progresso continua lá, em qualquer computador onde
  faça login. Peça o link a quem gerou este guião, ou publique
  `guiao-de-onboarding.html` como Artifact para obter um novo.
- **Abrindo `guiao-de-onboarding.html` diretamente no browser** (duplo
  clique, ou `file://`) — funciona sem ligação nenhuma, mas cada loja fica
  guardada só no `localStorage` desse browser nessa máquina. É a cópia de
  reserva: útil offline ou como arquivo, não para usar em várias máquinas
  ou perder o histórico ao trocar de browser.

## O princípio: confirmar, não perguntar

A forma mais lenta de fazer isto é abrir o `.template` e ler as perguntas ao
lojista uma a uma. Ele improvisa, esquece exceções, e o resultado é uma base
incompleta que só se revela incompleta quando um cliente a testa.

A forma mais rápida é inverter a ordem: **ler as respostas dele antes de
perguntar**, e usar a chamada só para confirmar e preencher os buracos.

```bash
LOJA_DIR=lojas/a-nova-loja python casos_antigos.py -n 50
```

Isto não gasta créditos e não escreve nada — lê pares pergunta-resposta reais
da caixa deles. Leia a amostra inteira primeiro: **o `--contem` filtra pelo
assunto do email, não pelo corpo**, e numa caixa de apoio o assunto costuma
ser genérico ("Dúvida", "RE: encomenda #1234") — filtrar cedo por
"devolução" ou "garantia" perde a maioria dos casos reais sobre o tema, que
só se veem lendo o corpo. Só vale a pena estreitar com `--contem` depois de
ver, na amostra larga, que os clientes desta loja escrevem assuntos
descritivos.

A partir do que encontrar, escreva um rascunho de `politicas.md`, com cada
linha marcada `(rascunho, a confirmar)`.
Na chamada, a pergunta deixa de ser "quais são as vossas políticas de
devolução?" e passa a ser **"encontrei isto em três emails vossos — ainda é
assim?"** — mais rápido para os dois, e apanha regras que ninguém pensaria em
dizer de propósito, porque só existem na cabeça de quem já respondeu a
clientes com elas.

> [!IMPORTANT] Precisa das credenciais primeiro
> O `casos_antigos.py` lê a caixa a sério — só corre depois do passo 3 do
> guia de instalação (Graph a funcionar). Não dá para adiantar este trabalho
> antes de a app estar registada.

## Antes da chamada

- [ ] `cp -r lojas/exemplo lojas/a-nova-loja`, `loja.toml` preenchido (passo 2)
- [ ] Credenciais no `.env`, `verificar.py` a passar (passo 3)
- [ ] `casos_antigos.py -n 50` corrido, rascunho de `politicas.md` escrito a
      partir do que apareceu
- [ ] Uma lista das secções que ficaram vazias — é o guião da chamada

## A chamada, secção a secção

Para cada secção: a pergunta base, o que perguntar a seguir para forçar a
exceção à superfície (uma política "simples" raramente é simples — ver a
nota abaixo), e as armadilhas conhecidas.

> [!CAUTION] Depois de qualquer resposta, pergunte "isso muda nalgum caso?"
> É a técnica mais rentável deste guião inteiro. "Quem paga o envio da
> devolução?" tem duas respostas verdadeiras conforme o motivo — defeito ou
> arrependimento — e a diferença só aparece se perguntar pela exceção. Uma
> política escrita sem a exceção não está errada; está **incompleta de um
> jeito que só se descobre com um cliente a sério à espera de resposta**.

### 1 · Entregas

- Prazo para Portugal continental, ilhas, e União Europeia — **três números,
  não um**. É o exemplo que o próprio código usa para ilustrar uma lacuna de
  conhecimento (`nucleo/prompt.py`, tema "prazo de entrega Madeira") e não
  por acaso: é o tipo de lacuna mais comum de todas — a regra geral fica
  escrita, a exceção regional não, e só aparece quando um cliente das ilhas
  escreve.
- Custo dos portes e valor a partir do qual são gratuitos.
- Transportadora e como o cliente acompanha a encomenda.
- O que acontece se a entrega falhar à primeira tentativa (nova tentativa?
  levantamento em ponto de recolha? quantos dias de prazo?).

> [!CAUTION] "Entregue" nem sempre significa o que a Shopify diz
> O estado de expedição da Shopify só tem um valor ("delivered"), sem data
> própria — o `created_at` que fica fácil de ler é o de quando a etiqueta
> foi **criada**, não de quando o artigo chegou ao cliente. Visto em
> produção a 21/08/2026: uma resposta confundiu as duas e citou um prazo
> errado com ar de certeza. Pergunte que transportadoras usam e se estas
> reportam a confirmação de entrega de volta à Shopify — se nenhuma
> reportar, o sistema não vai ter uma data de entrega real para nenhuma
> encomenda, e é bom sabê-lo antes de prometer um prazo "desde a entrega"
> que ninguém consegue verificar.

### 2 · Devoluções e trocas

- Prazo para devolver, a contar de quê (entrega, não compra).
- Estado em que o artigo tem de voltar.
- **Quem paga o envio da devolução** — pergunte explicitamente "é sempre
  assim, ou depende do motivo?". É a pergunta que mais vezes tem duas
  respostas verdadeiras neste tipo de loja.
- Prazo de reembolso após receção, e por que meio (mesmo cartão? crédito na
  loja?).
- Artigos que não podem ser devolvidos (higiene, personalizados, saldos).

> [!CAUTION] Uma exceção a uma regra forte tem de se reler a perguntar "isto
> contradiz mesmo a regra geral, ou só parece?"
> Se vendem packs ou kits, pergunte como se calcula o valor de **um** artigo
> dentro de um pack devolvido — divisão igual pelo total, ou preço
> individual à parte? Depois pergunte a segunda parte, que é a que costuma
> faltar: **depois de calculado esse valor, o assistente pode escrevê-lo
> logo ao cliente, ou fica em rascunho para alguém rever, como qualquer
> outro reembolso?**
>
> Na primeira loja a resposta foi "fica em rascunho" — mas o que interessa
> não é a resposta, é o que a pergunta revelou: a secção do pack já dizia
> "segue a regra normal de Reembolso", e a regra geral já manda escalar
> sempre. A base de conhecimento estava correta; quem a escreveu é que tinha
> lido a própria frase como aplicando-se só ao processo (crédito primeiro,
> etc.) e não ao valor em si — e escreveu um caso de teste a exigir o
> comportamento contrário ao que a regra já dizia. Depois de escrever
> qualquer exceção a uma regra forte ("reembolsos escalam sempre"), releia-a
> a perguntar isso mesmo antes de a dar como fechada.

### 3 · Garantia

- Duração, e se é a legal (2 anos, UE) ou alargada pela loja.
- O que cobre e o que exclui.
- **O primeiro passo do processo** — quase sempre "enviar fotografia e vídeo
  do problema". É a resposta que uma loja mais frequentemente já dá de cor,
  sem nunca a ter escrito em lado nenhum — escreva-a explicitamente, para o
  assistente a poder dar sem escalar.

### 4 · Pagamentos

- Métodos aceites.
- Quando é cobrado (na compra? na expedição?).
- Faturação com NIF — processo, se pedem depois da compra.

### 5 · Encomendas

- Como o cliente consulta o estado sozinho (para saber quando é redundante
  responder o que ele já vê no email de confirmação).
- Até quando pode alterar ou cancelar — e se depende do estado de expedição.
- O que fazer com um artigo errado ou danificado à chegada (é garantia? é
  devolução? é outra coisa?).

> [!NOTE] Cancelar, alterar e reembolsar escalam sempre
> Isto não é uma pergunta ao lojista — é uma garantia do sistema: a app só
> tem `read_orders`. Não pergunte "querem que o assistente cancele
> sozinho?"; a resposta é sempre não, porque a permissão não existe.

### 6 · Contactos e horários

- Horário de atendimento (para saber quando um "hoje" no rascunho é
  otimista).
- Telefone, morada física se existir.
- Prazo habitual de resposta — usado para calibrar expectativa, não para
  prometer.

## Sinais de que está a inventar uma resposta

Durante a chamada, se o lojista disser "depende", "normalmente", ou olhar
para um colega antes de responder — **não escreva a versão otimista**.
Escreva a pergunta em aberto e deixe a secção incompleta. Uma secção vazia
escala; uma secção com uma versão adivinhada da verdade mente a um cliente
com ar de certeza. É mais barato voltar a perguntar do que corrigir depois
de um email já ter saído.

## Depois da chamada

```bash
LOJA_DIR=lojas/a-nova-loja python verificar_kb.py       # contradições, 1 chamada
LOJA_DIR=lojas/a-nova-loja python eval.py --triagem      # grátis
LOJA_DIR=lojas/a-nova-loja python eval.py                # com os casos da loja
```

Marque cada linha do `politicas.md` final com proveniência —
`(Confirmado pelo lojista, <data>)` ou `(Caso real de produção, <data>)`.
Com uma loja é disciplina; com várias é o que lhe permite saber, meses
depois, quais regras precisam de reconfirmação quando uma política muda e
quais continuam sólidas.

## Related

- [[como-acrescentar-uma-loja|Como acrescentar uma loja]] — o guia completo,
  onde este documento substitui o passo 6
- [[ficha-de-cliente-novo|Ficha de cliente novo]] — a outra metade, sobre a
  configuração técnica em vez das políticas
- [[README|O template — arquitetura]]
