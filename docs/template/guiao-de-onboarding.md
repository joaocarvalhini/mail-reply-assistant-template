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
> que ordem, e que armadilhas antecipar — para a chamada de descoberta render
> em 30-40 minutos o que antes eram dias.

**Isto é um playbook de entrevista, não uma fonte da base de conhecimento.**
A ordem, a técnica e as armadilhas aqui descritas são para conduzir a
conversa; o que sair dela vai para a ficha estruturada da loja, e é o
`criar_loja.py` que a transforma em ficheiros. Não há um segundo caminho de
uma chamada para o `politicas.md` — houve, e ter dois donos do mesmo output
é como duas versões da mesma política acabam a coexistir sem ninguém dar por
isso.

A cadeia inteira está em [[admissao-de-uma-loja|Admissão de uma loja]]. Este
documento é o que fazer no meio dela, quando se está ao telefone com o
lojista.

> [!NOTE] A versão interativa foi aposentada
> Houve um `guiao-de-onboarding.html` e uma `ficha-de-cliente-novo.html`, com
> estado guardado por loja e um botão que gerava o `politicas.md` e o
> `loja.toml`. O que eles faziam passou para o `criar_loja.py`, que tem a
> mesma definição de campos que a validação e o formulário usam — os HTML
> tinham a sua própria, e duas definições dos mesmos campos divergem sempre.
> As perguntas técnicas que só existiam na ficha HTML vivem hoje na fase
> `tecnica` da tabela de campos: `criar_loja.py --tecnica`.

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

A partir do que encontrar, preencha a ficha da loja com o que conseguir
deduzir, em `indicado` — que é o estado para "há resposta, ainda ninguém a
confirmou". Um campo `indicado` dá para pré-visualizar a base
(`criar_loja.py --preview`) e não chega para a escrever a sério: é
exatamente a distinção que esta técnica precisa.
Na chamada, a pergunta deixa de ser "quais são as vossas políticas de
devolução?" e passa a ser **"encontrei isto em três emails vossos — ainda é
assim?"** — mais rápido para os dois, e apanha regras que ninguém pensaria em
dizer de propósito, porque só existem na cabeça de quem já respondeu a
clientes com elas.

> [!IMPORTANT] Precisa das credenciais primeiro
> O `casos_antigos.py` lê a caixa a sério — só corre com o Graph a funcionar.
> É por isso que a configuração técnica vem **antes** desta chamada na cadeia
> de admissão, e não depois: ver
> [[admissao-de-uma-loja#3--configuração-técnica-e-os-acessos|o passo 3]].
>
> Se os acessos não chegarem a tempo, a chamada dá-se na mesma — mas então
> mande o formulário grande primeiro, porque vai ter de perguntar em vez de
> confirmar.

## Antes da chamada

- [ ] Ficha aberta: `criar_loja.py --nova <loja>`
- [ ] Acessos pedidos e prontos: `criar_loja.py --tecnica`, e `verificar.py`
      a passar (passo 3 da admissão)
- [ ] `casos_antigos.py -n 50` corrido, e o que apareceu transcrito para a
      ficha em `indicado`
- [ ] `criar_loja.py --validar --loja <loja>` — a lista do que está em falta
      **é** o guião da chamada
- [ ] Formulário grande **só** se os acessos falharam ou o cliente o pediu:
      `criar_loja.py --formulario --loja <loja>`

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

Cada resposta confirmada na chamada passa na ficha de `indicado` a
`confirmado`, **com o nome de quem confirmou e a data**. Não é disciplina: um
campo confirmado sem os dois é inválido na validação, e a loja não passa a
"pronta para dry-run" enquanto os campos críticos não estiverem confirmados.
É o que lhe permite saber, meses depois, quais regras precisam de
reconfirmação quando uma política muda e quais continuam sólidas.

```bash
python criar_loja.py --validar --loja a-nova-loja        # grátis, o que falta
python criar_loja.py --seguimento --loja a-nova-loja     # só as perguntas em aberto
python criar_loja.py --gerar --loja a-nova-loja --escrever
LOJA_DIR=lojas/a-nova-loja python verificar_kb.py        # contradições, 1 chamada
LOJA_DIR=lojas/a-nova-loja python eval.py --triagem      # grátis
```

O que a chamada apurar e não couber num campo — as peculiaridades de produto,
as exceções que só aparecem com casos reais — escreve-se à mão por baixo do
que foi gerado, com a marca de proveniência de sempre. O gerador não toca num
ficheiro que tenha sido editado à mão.

## Related

- [[admissao-de-uma-loja|Admissão de uma loja]] — a cadeia inteira, do sim do
  cliente ao go-live. É por aí que se começa
- [[como-acrescentar-uma-loja|Como acrescentar uma loja]] — o caminho manual
  da instalação
- [[ficha-de-cliente-novo|Ficha de cliente novo]] — a outra metade, sobre a
  configuração técnica em vez das políticas
- [[README|O template — arquitetura]]
