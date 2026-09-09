"""O contrato que um fornecedor de correio tem de cumprir.

Camada 0: não importa nada do projeto. É aqui que se olha para saber o que
um adaptador novo (Gmail, IMAP) teria de fornecer -- e o que não precisa
de fornecer, que é tão importante.

**Não existe aqui nenhuma operação de envio.** A aplicação nunca pediu a
permissão Mail.Send ao Microsoft Graph, e é essa ausência que torna o
sistema tolerável para um lojista: o pior resultado possível de qualquer
falha é um rascunho errado que uma pessoa lê e apaga. Um método enviar(),
mesmo um que levantasse NotImplementedError, apareceria em qualquer
autocompletar e convidava alguém a implementá-lo. A ausência é a garantia.
"""

from __future__ import annotations

from typing import Any, Protocol, TypedDict


class Mensagem(TypedDict, total=False):
    """O dicionário normalizado que o adaptador produz.

    É este dicionário, e não a classe do adaptador, que é a verdadeira
    interface: o eval.py e o test_assistente.py constroem-no à mão, sem
    passar por adaptador nenhum. Fica dicionário e não dataclass por isso,
    e porque o desembrulhar dos formulários web muta o "de" e o "nome" no
    lugar, por contrato.

    total=False porque o "tem_anexos" nem sempre vem: usar sempre .get().
    """

    id: str
    message_id: str
    conversation_id: str
    assunto: str
    de: str
    nome: str
    para: list[str]
    cc: list[str]
    recebido: str
    categorias: list[str]
    cabecalhos: list[tuple[str, str]]
    corpo: str
    tem_anexos: bool
    link: str


class ErroCorreio(RuntimeError):
    """Herda de RuntimeError de propósito.

    O código já apanhava RuntimeError em quatro sítios e os testes já
    injetavam RuntimeError("Graph 500") em doze. Herdar mantém tudo isso
    válido, e permitiu introduzir as excepções num passo e remover a
    leitura do estado por dentro do texto noutro.

    O `estado` é um int para ninguém voltar a fazer "403" in str(exc).
    """

    def __init__(self, estado: int, detalhe: str = "") -> None:
        self.estado = estado
        super().__init__(f"Graph {estado}: {detalhe}"[:220])


class MensagemNaoEncontrada(ErroCorreio):
    """404. Acontece em condições normais: alguém apagou ou arrumou o email
    entre a listagem e o pedido do detalhe."""


class AcessoNegado(ErroCorreio):
    """403. Numa sonda a outra caixa, é a resposta que se quer."""


class Correio(Protocol):
    """As operações que o núcleo precisa de um fornecedor de correio.

    Um adaptador para Gmail implementa isto e mais nada muda. Para IMAP há
    duas coisas sem equivalente direto, e estão documentadas em
    docs/template: não há createReply (o rascunho tem de ser construído
    com os cabeçalhos In-Reply-To e References à mão) e não há categorias
    (o marcar() teria de assentar noutra coisa, por exemplo palavras-chave
    IMAP, que nem todos os servidores suportam).
    """

    base: str

    # ── o caminho quente, uma passagem ────────────────────────────────
    def novas(self, desde: str) -> list[Mensagem]: ...
    def detalhe(self, msg: Mensagem, max_body: int) -> Mensagem: ...
    def historico(self, msg: Mensagem, quantas: int, max_chars: int) -> list[dict]: ...
    def anexos(self, msg: Mensagem) -> list[dict]: ...
    def conteudo_anexo(self, msg: Mensagem, anexo_id: str) -> bytes: ...
    def criar_rascunho(self, message_id: str, corpo_html: str) -> str: ...
    def marcar(self, msg: Mensagem, *categorias: str) -> None: ...

    # ── ferramentas e diagnóstico ─────────────────────────────────────
    def detalhe_rascunho(self, rascunho_id: str) -> dict | None: ...
    def por_message_id(self, message_id: str, com_link: bool = False) -> Mensagem | None: ...
    def mensagens_do_fio(self, conversation_id: str, top: int = 25,
                         com_corpo: bool = False) -> list[Mensagem]: ...
    def listar_pasta(self, pasta: str) -> list[Mensagem]: ...
    # As duas do dia da instalação, que o verificar.py corre por esta ordem:
    # a ligação funciona, e -- o ponto crítico -- mais nenhuma caixa se lê.
    # Estava só no adaptador do Graph e fora do protocolo, e por isso o
    # ConformidadeDoCorreio não a exigia a um adaptador novo: um Gmail que a
    # não implementasse passava os testes todos e rebentava no verificar.py.
    def verificar_ligacao(self) -> None: ...
    def consegue_ler_caixa(self, endereco: str) -> str: ...
    def _pedir(self, metodo: str, url: str, **kw: Any) -> Any: ...


class Modelo(Protocol):
    """O que o núcleo precisa de um fornecedor de IA.

    Dois métodos: `responder()`, que é o caminho quente, e `contar_tokens()`,
    que a instalação usa uma vez. É deliberadamente pequeno, e o que fica de
    fora é o que interessa: o prompt, o esquema e o texto do email não estão
    aqui porque são iguais em qualquer fornecedor -- são o que se pede, e
    quem pede é o motor.

    O que está aqui é o que muda de fornecedor para fornecedor: como se
    marca um prefixo para cache, como se pede JSON com um esquema, como se
    mandam imagens, e como se chamam os campos que contam os tokens. Um
    adaptador novo traduz isso e mais nada.

    `responder()` devolve **(texto, uso)**: o texto cru da resposta, para o
    motor o interpretar, e o que a chamada gastou, com as chaves que o
    registo grava -- entrada, saida, cache_escrita, cache_leitura,
    latencia_ms. Traduzir os nomes dentro do adaptador é o que impede o
    resto do sistema de ganhar `cache_creation_input_tokens` no vocabulário.

    **Os quatro contadores de tokens são disjuntos**, e um adaptador novo
    tem de os separar antes de os devolver:

        entrada          entrada que **não** passou pela cache
        cache_escrita    o que entrou para a cache nesta chamada
        cache_leitura    o que foi servido a partir da cache
        saida            o que o modelo gerou

    A entrada total é `entrada + cache_escrita + cache_leitura`, e é assim
    que o `nucleo/custo.py` a soma. Um adaptador que devolva `entrada` já a
    incluir os tokens de cache faz o custo pagar duas vezes os mesmos
    tokens, e ninguém dá por isso -- o número continua plausível.

    Não há aqui nenhuma noção de conversa nem de histórico: cada email é uma
    chamada independente, e o contexto do fio vai no texto.
    """

    modelo: str

    def responder(self, *, sistema: str = "", texto: str,
                  esquema: dict | None = None, max_tokens: int,
                  imagens: tuple[dict, ...] = (), cachear: bool = True,
                  timeout: float | None = None) -> tuple[str, dict]: ...

    def contar_tokens(self, *, sistema: str, texto: str) -> int:
        """Quantos tokens é este pedido, antes de o fazer.

        Está no contrato porque a instalação precisa dele: um prompt abaixo
        do mínimo cacheável faz cada email pagar o prefixo inteiro, e o
        verificar.py avisa disso no dia da instalação.

        **Um adaptador tem de o implementar.** Este corpo não levanta nada:
        um adaptador que não traga o método falha com AttributeError na
        chamada, e um que herde deste Protocol sem o escrever devolve None
        em silêncio -- que é pior, porque o número segue para quem o
        comparar. Quem chama trata a falha na mesma (a chamada vai à rede e
        pode não ter), mas trata-a como falha, não como zero.
        """


class Comercio(Protocol):
    """As operações que o núcleo precisa da plataforma de comércio.

    Existe pela mesma razão que o Correio: dizer o que um adaptador novo
    (WooCommerce, PrestaShop) teria de fornecer. É deliberadamente pequeno
    -- o resolver_encomenda() faz todo o trabalho de decisão em cima das
    quatro chamadas de leitura, e é código genérico que não muda com a
    plataforma.

    **Só leitura, e é essa a garantia que interessa.** Não há aqui cancelar,
    alterar nem reembolsar: a app da Shopify declara `read_orders` e mais
    nada, e esses pedidos escalam sempre para uma pessoa. Um método de
    escrita neste protocolo desfazia isso, e o ConformidadeDoComercio falha
    se aparecer um.

    O que **não** está aqui, de propósito: a resolução de identidade por
    níveis de confiança. Essa é a peça que impede mostrar a encomenda de uma
    pessoa a outra, e vive em código genérico (resolver_encomenda) e não em
    cada adaptador -- um adaptador novo não pode enganar-se nela porque não
    lhe toca.

    As encomendas viajam como dict cru da plataforma. É o formato que o
    resumir_encomenda() e o _sinais_de_identidade() leem, e um adaptador
    novo tem de o produzir com as mesmas chaves: `name`, `email`,
    `contact_email`, `created_at`, `financial_status`, `fulfillment_status`,
    `total_price`, `currency`, `shipping_address`, `line_items`,
    `fulfillments`. Um campo em falta não rebenta -- o prompt está escrito
    para não adivinhar o que não vem.
    """

    base: str

    def por_numero(self, numero: str) -> list[dict]: ...
    def por_email(self, email: str) -> list[dict]: ...
    def encomenda(self, numero: str, email_remetente: str) -> dict | None: ...
    def data_entrega(self, order_id: int, fulfillment_id: int) -> str | None: ...
    def _obter_token(self) -> str: ...

    def link_admin(self, encomenda: dict | None) -> str:
        """O endereço desta encomenda no painel da plataforma. "" se não há.

        Está no protocolo porque o formato é da plataforma e mais de ninguém:
        o admin da Shopify vive em `admin.shopify.com/store/<loja>/orders/<id>`
        e o do WooCommerce em `<site>/wp-admin/post.php?post=<id>`. Enquanto
        isto foi uma função do módulo da Shopify chamada pela raiz de
        composição, uma plataforma nova resolvia a encomenda corretamente e a
        seguir escrevia um link da Shopify para ela -- um endereço que abre e
        mostra a página errada, ou nada.

        Só vai para o registo local, lido pelo dossie.py, e nunca para o
        rascunho: o rascunho de um caso escalado é a resposta ao cliente e
        nada à volta. Um adaptador que não tenha painel devolve "".
        """
