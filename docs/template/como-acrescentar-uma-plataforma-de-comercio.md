---
title: Como acrescentar uma plataforma de comércio
type: guide
status: implemented
tags:
  - template
  - providers
---

# Como acrescentar uma plataforma de comércio

> **Pergunta que este documento responde:** o que é preciso escrever para isto
> funcionar com WooCommerce, ou PrestaShop, em vez da Shopify?

O adaptador real disponível é o da Shopify, e `PLATAFORMA=shopify` é a omissão.
`falsa` é um dublê de ensaio, não uma integração com outra plataforma.
**Isso é uma decisão, não uma omissão**,
pela mesma razão que só existe um adaptador de correio: escrever um adaptador
sem uma loja de cada plataforma para o validar produz código que ninguém
correu, e numa integração que decide o que se diz a um cliente sobre a
encomenda dele, código que ninguém correu não funciona.

O que existe em vez disso é o contrato, em `nucleo/protocolos.py`, e este
documento.

## O contrato

```python
class Comercio(Protocol):
    base: str

    def por_numero(self, numero: str) -> list[dict]: ...
    def por_email(self, email: str) -> list[dict]: ...
    def encomenda(self, numero: str, email_remetente: str) -> dict | None: ...
    def data_entrega(self, order_id: int, fulfillment_id: int) -> str | None: ...
    def _obter_token(self) -> str: ...
    def link_admin(self, encomenda: dict | None) -> str: ...
```

Resumo do contrato em [`nucleo/protocolos.py`](../../nucleo/protocolos.py):
seis métodos e o atributo `base`. O trabalho de decisão está em código
genérico, por cima destas chamadas.

`link_admin()` constrói o endereço da encomenda no painel da plataforma;
devolve `""` quando não há encomenda ou painel. O link vai para o registo
local consultado pelo dossiê, nunca para o rascunho do cliente. O formato
pertence ao adaptador, para outra plataforma não produzir links da Shopify.

**Não existe nenhuma operação de escrita.** Nem cancelar, nem alterar, nem
reembolsar. A app da Shopify declara `read_orders` e mais nada; esses pedidos
escalam sempre para uma pessoa, e é a ausência da permissão que o garante — não
uma regra no código que alguém possa contornar. O teste
`ConformidadeDoComercio` falha se aparecer no protocolo um método cujo nome
sugira escrita.

## O que **não** tem de implementar, e é o mais importante

A decisão de revelar ou não os dados de uma encomenda **não é sua**. Vive em
`comercio/shopify.resolver_encomenda()`, que é código genérico e não parte do
adaptador:

| Nível | Situação | Confiança | Revela? |
|---|---|---|---|
| 1 | Número, e o email da compra é o do remetente | `exata` | Sim |
| 2 | Número, outro email, mas nome/telefone/código postal batem | `alta` | Sim |
| 3 | Sem número, e o email do remetente tem exatamente uma encomenda | `alta` | Sim |
| 4 | Só o número, sem mais nada a ligar as duas pontas | `media` | **Não** |
| 5 | Vários candidatos | `nenhuma` | **Não** |

Um adaptador novo não se pode enganar nisto porque não lhe toca. O que lhe cabe
é devolver as encomendas; quem decide o que delas se mostra é o núcleo.

> [!CAUTION] O nível 4 é o que separa isto de um sistema descuidado
> Um número de encomenda não é segredo: aparece em emails reencaminhados, em
> capturas de ecrã, na etiqueta da caixa. Há uma encomenda plausível e mesmo
> assim não se diz nada. Se o seu adaptador "ajudar" devolvendo só a
> correspondência mais provável em vez de todas as candidatas, destrói este
> nível sem que nada o assinale.
>
> **Devolva sempre todos os resultados.** É o `resolver_encomenda()` que conta
> quantos são, e é o número deles que distingue o nível 3 do nível 5.

## O dicionário da encomenda

Como no correio, a verdadeira interface não é a classe: é o dict cru que ela
devolve. O `resumir_encomenda()` e o `_sinais_de_identidade()` leem estas
chaves, com os nomes da Shopify:

`name` · `email` · `contact_email` · `created_at` · `financial_status` ·
`fulfillment_status` · `total_price` · `currency` · `shipping_address` ·
`line_items` · `fulfillments` · `customer`

Um adaptador de outra plataforma traduz para estes nomes. Um campo em falta não
rebenta nada — o prompt está escrito para não adivinhar o que não vem, e o
`resumir_encomenda()` cai no número e no link.

## Passos

1. `comercio/woocommerce.py`, com uma classe que implemente o protocolo.
2. Um `_converter` que produza o dict acima. É o coração do adaptador.
3. Uma entrada em `PLATAFORMAS`, em `comercio/__init__.py`, e
   `PLATAFORMA=<nome>` no `.env`. Nenhum outro ficheiro nomeia o adaptador:
   quem precisa de um chama `comercio.criar(cfg)`.
4. Correr `ConformidadeDoComercio` — falha se faltar um método.

## As duas coisas que provavelmente não têm equivalente

**A janela de 60 dias é da Shopify, não do sistema.** O `read_orders` sozinho
só dá acesso aos últimos 60 dias, e uma encomenda mais antiga simplesmente não
é encontrada — o caso escala. Noutra plataforma esse limite pode não existir, e
aí a categoria `DADOS_ENCOMENDA_EM_FALTA` fica muito mais rara. Não assuma o
contrário sem medir.

**A data de entrega raramente está onde parece.** Na Shopify o `fulfillment` só
tem um estado (`delivered`), sem data própria: o `created_at` é quando a
etiqueta foi criada, não quando chegou ao cliente. Por isso existe o
`data_entrega()`, que vai ao histórico de eventos da transportadora. Foi um bug
a sério, visto em produção a 21/08/2026: uma resposta confundiu a data da
encomenda com a de entrega e citou um prazo errado com ar de certeza. Confirme
onde é que a sua plataforma guarda a data real antes de a mapear.

## Testar sem uma loja

`comercio/falsa.py` aceita, em cada método, um valor de retorno **ou** levanta,
e regista tudo o que foi chamado. É o que permite testar os ramos de erro tão
facilmente como os de sucesso, e é como os testes correm sem rede.

Um adaptador novo deve passar os mesmos testes. Use a `ShopifyFalsa` como
referência do que os testes esperam — ela vive no pacote, e não no ficheiro de
testes, precisamente para isso.

## Related

- [[README|O template — arquitetura]]
- [[como-acrescentar-um-fornecedor|Como acrescentar um fornecedor de correio]]
- [[como-acrescentar-uma-loja|Como acrescentar uma loja]]
