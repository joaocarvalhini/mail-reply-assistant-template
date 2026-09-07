---
title: Como acrescentar um fornecedor de correio
type: guide
status: implemented
tags:
  - template
  - providers
---

# Como acrescentar um fornecedor de correio

> **Pergunta que este documento responde:** o que é preciso escrever para isto
> funcionar com Gmail, ou IMAP, em vez do Outlook?

Hoje só existe o adaptador do Microsoft Graph. **Isso é uma decisão, não uma
omissão:** escrever adaptadores para Gmail e IMAP sem uma conta de cada para os
validar produziria código que ninguém correu, e código que ninguém correu numa
integração de email não funciona.

O que existe em vez disso é o contrato, em `nucleo/protocolos.py`, e este
documento — a lista exata do que teria de fornecer, e os dois sítios onde o
IMAP não tem equivalente.

## O contrato

```python
class Correio(Protocol):
    novas(desde) · detalhe(msg, max_body) · historico(msg, quantas, max_chars)
    anexos(msg) · conteudo_anexo(msg, anexo_id)
    criar_rascunho(message_id, corpo_html) · marcar(msg, *categorias)
    detalhe_rascunho(rascunho_id) · por_message_id(message_id, com_link=False)
    mensagens_do_fio(conversation_id, top, com_corpo) · listar_pasta(pasta)
    verificar_ligacao() · consegue_ler_caixa(endereco) · _pedir(metodo, url, **kw)
```

O `_pedir` está na lista apesar do underscore: várias ferramentas offline o
chamam diretamente, e o `ConformidadeDoCorreio` exige-o. É o transporte, e é o
único ponto que um dublê precisa de substituir para o resto se poder emprestar
ao adaptador real — é assim que o `CorreioFalso` funciona.

As duas últimas são as do dia da instalação, e o `verificar.py` corre-as por
essa ordem. **O `verificar_ligacao()` esteve fora do protocolo**, só no
adaptador do Graph: o `ConformidadeDoCorreio` não o exigia, e um adaptador que
o não implementasse passava a suite inteira e só rebentava no `verificar.py`,
no dia em que era preciso.

**Não existe `enviar`.** Nem um stub. Se o seu adaptador acrescentar um, está a
desfazer a propriedade que torna o sistema tolerável para um lojista, e o teste
`ConformidadeDoCorreio` falha.

## O dicionário normalizado

A verdadeira interface não é a classe, é o dicionário que ela produz. O
`eval.py` e o `test_assistente.py` constroem-no à mão, sem passar por adaptador
nenhum. Está tipado em `nucleo/protocolos.Mensagem`:

`id` · `message_id` · `conversation_id` · `assunto` · `de` · `nome` · `para` ·
`cc` · `recebido` · `categorias` · `cabecalhos` · `corpo` · `tem_anexos`

Duas chaves merecem nota:

- **`message_id`** é o Message-ID de RFC 5322, não o identificador interno do
  fornecedor. É a chave primária do registo local. Qualquer fornecedor o tem, e
  o do Graph foi rejeitado de propósito: tem âmbito de pasta e é reatribuído
  quando alguém arruma o email.
- **`recebido`** é uma data ISO comparada como **texto**. O cursor da caixa é um
  destes valores. Devolva sempre o mesmo formato, com o mesmo fuso.

## Passos

1. `correio/gmail.py`, com uma classe que implemente o protocolo.
2. Um `_converter` que produza o dicionário acima. É o coração do adaptador.
3. Levantar `ErroCorreio`, `MensagemNaoEncontrada` (404) e `AcessoNegado` (403)
   de `nucleo/protocolos`. Não invente exceções novas: o código que as apanha já
   existe e distingue-as pelo tipo.
4. Uma linha em `passagem.main()` a escolher a classe.
5. Correr `ConformidadeDoCorreio` — falha se faltar um método.

## Gmail

A API tem equivalentes diretos para quase tudo. `threadId` faz de
`conversation_id`, `users.drafts.create` faz de `criar_rascunho`, e as
**etiquetas** fazem de categorias, que é o mais próximo do modelo do Outlook.

Peça `gmail.readonly` e `gmail.compose`. **Não peça `gmail.send`.**

## IMAP — as duas coisas que não tem

**Não há `createReply`.** O Graph constrói o rascunho já dentro do fio, com os
cabeçalhos certos. Em IMAP tem de o montar à mão: `In-Reply-To` com o
Message-ID do email a que responde, `References` com a cadeia completa, e
`APPEND` para a pasta de rascunhos. Se errar, o rascunho aparece como uma
mensagem solta e o lojista perde o contexto.

**Não há categorias.** O `marcar()` é o sinal de idempotência de todo o sistema:
é assim que um email já processado não volta a ser processado. Em IMAP a
alternativa são as *keywords*, que nem todos os servidores suportam, e que
alguns clientes não mostram. Se o servidor não as suportar, tem de mover a
idempotência para outro sítio — o registo local já tem `ja_processado()` pelo
`message_id`, e pode chegar, mas perde o sinal visível que o lojista lê na
lista de mensagens.

Antes de escrever um adaptador IMAP, decida estas duas. São desenho, não código.

## Um sítio que fica de fora

O `exportar.py` continua a usar `Graph._pedir` diretamente. Precisa de JSON cru
do Graph para o anonimizar à sua maneira, e pô-lo atrás do protocolo obrigava a
inventar um método que existe só para ele e que nenhum outro adaptador saberia
implementar honestamente. É uma ferramenta específica do Outlook e está
documentada como tal.

## Testar sem uma conta

`correio/falso.py` aceita, em cada método, um valor de retorno **ou** uma
exceção, e regista tudo o que foi chamado. É o que permite testar os ramos de
erro tão facilmente como os de sucesso, e é como os testes correm sem rede.

O falso substitui só o transporte — `_token()` e `_pedir()` — e empresta ao
adaptador real tudo o que é classificação de resposta. Se acrescentar ao seu
adaptador um método que os testes usem, verifique que o falso lhe dá o que ele
chama: o `_token()` faltou-lhe durante meses e não se viu, porque o único
método emprestado que o chamava era o `verificar_ligacao()`, e nada o chamava
a ele.

Um adaptador novo deve passar os mesmos testes. E use o `CorreioFalso` como
referência do que os testes esperam: ele existe no pacote, e não no ficheiro de
testes, precisamente para isso.

## Related

- [[README|O template — arquitetura]]
- [[como-acrescentar-uma-plataforma-de-comercio|Como acrescentar uma plataforma de comércio]]
- [[como-acrescentar-uma-loja|Como acrescentar uma loja]]
