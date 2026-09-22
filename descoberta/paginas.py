"""Que páginas ler, e nada sobre o que está escrito nelas.

Camada 2. Esta macro decide **quais** as páginas de uma loja que valem uma
leitura. Não lê o conteúdo de nenhuma, não extrai texto, não faz candidatos e
não fala com modelo nenhum: entrega uma lista curta de URLs já validados, e
a lista das que ficaram de fora com a razão de cada uma.

A rede continua a ser a de `web.py`, e só essa. Aqui gastam-se duas idas:
o `robots.txt` de cada anfitrião e a homepage. As páginas escolhidas **não**
são buscadas -- são escolhidas; quem as ler depois volta a passar pela mesma
fronteira.

Um nível, e não um crawler
--------------------------
    homepage -> `<a href>` -> classificar -> escolher até ao limite

Não se seguem ligações encontradas dentro das páginas secundárias. Não há
fila, não há BFS, não há profundidade. Uma loja tem meia dúzia de páginas de
política e elas estão todas à distância de um clique da entrada; o que uma
segunda volta acrescentaria era sobretudo catálogo.

A política de domínio, por extenso
----------------------------------
É aqui que se decide o que pertence à loja, e é o sítio onde um `endswith()`
ingénuo faria estragos: `shop.loja.pt.evil.com` **acaba** em texto que se
parece com `loja.pt` e não tem nada a ver com a loja.

A política não compara sufixos de texto e não precisa de saber o que é um
Public Suffix -- que é precisamente a dependência que não se traz para uma
beta por causa disto:

1. dois anfitriões são o mesmo sítio quando são **iguais**, em minúsculas,
   sem o ponto final e em ASCII;
2. a raiz e o seu `www.` são o mesmo sítio, e essa é a única equivalência
   automática que existe;
3. um subdomínio **não** é automaticamente de confiança. `shop.loja.pt` só
   entra por uma razão concreta: a homepage indicada pelo lojista ter
   redirecionado para lá, com todos os saltos validados pela fronteira. Aí
   -- e só aí -- o destino final junta-se ao conjunto autorizado, porque foi
   o domínio do próprio lojista que nos mandou para ele;
4. o redirecionamento da homepage para um anfitrião que não é nem
   equivalente nem subdomínio do indicado (uma plataforma, outro domínio)
   **não** alarga nada: a homepage lê-se na mesma, mas as ligações dela
   passam a ser todas de fora, e isso fica registado em vez de acontecer em
   silêncio;
5. um `font.url_*` dado pelo lojista é aceite mesmo noutro anfitrião --
   depois de passar a fronteira -- mas autoriza **só essa página**. Não
   alarga o conjunto para ligação nenhuma. Como não se seguem ligações de
   páginas secundárias, uma página indicada num anfitrião estranho é uma
   ilha, e é para ser uma ilha.

O que a regra 3 custa, dito às claras: um redirecionamento hostil a partir do
domínio do lojista é indistinguível de um legítimo, e alarga o conjunto. Quem
controla o DNS do lojista já controla a homepage; a defesa contra isso não é
esta camada.

Ranking
-------
Determinístico, e sem modelo nenhum pelo meio. A ordem de saída é a ordem de
prioridade:

1. as URLs que o lojista indicou (`font.url_*`), pela ordem da tabela de
   campos -- são conhecimento dado, não adivinhado;
2. a homepage;
3. as ligações descobertas, por pontuação decrescente.

A pontuação de uma ligação descoberta soma, por tópico reconhecido, o peso do
tópico a dobrar quando o termo aparece no caminho do URL e a simples quando
aparece no texto da âncora. Empates desempatam-se pelo URL mais curto e
depois por ordem alfabética -- nunca pela ordem em que os `<a>` aparecem na
página, para que reordenar o menu de uma loja não mude a seleção.

A mesma URL pode chegar por mais do que uma via -- indicada pelo lojista e
também ligada no menu, por exemplo. Entra uma vez só, e os metadados
funde-se de forma determinística (`_fundir()`): a origem de maior
prioridade e o seu campo ficam, os tópicos são a união dos dois lados, a
pontuação é a maior. É desta união que saem os tópicos de cada página, e é
deles que depende a fatia do catálogo de campos que a extração vê: uma
página de devoluções indicada à mão tem de levar os campos de devoluções
para o prompt como levaria se tivesse sido descoberta.

robots.txt
----------
Desce por `web.buscar()`, como qualquer outra página, e é interpretado a
partir do texto que já está em memória. Não há segunda via de rede: a guarda
do pacote proíbe, em todo o lado, o leitor de robots da biblioteca padrão --
que abre ligação própria, sem passar por validação nenhuma -- e o que aqui
está é um leitor de texto e mais nada.

Um `robots.txt` que não se consegue ler -- 404, timeout, tipo errado -- não
bloqueia a descoberta: fica registado em `Selecao.robots` com o motivo, e
segue-se. É uma escolha, e a razão é que a esmagadora maioria das lojas não
tem ficheiro nenhum, e um 404 é indistinguível aqui de um 503 (o `ErroWeb`
traz o motivo, não o código, e fazer parsing da mensagem é proibido). Uma
página que o robots proíbe **não** é escolhida, e a exclusão fica em
`Selecao.recusas` para a agregação poder distinguir «não se pôde ler» de
«não há informação».

O que fica por cobrir, e não se finge que está: a homepage é consultada
contra o robots do anfitrião **indicado**, e a fronteira segue os
redirecionamentos por dentro. Se ela for parar a outro anfitrião, o robots
desse anfitrião não chegou a ser perguntado antes do pedido -- só passa a
valer para as ligações que de lá saírem. Fechar isto exigia a fronteira
parar em cada salto, e isso é decisão do KD-1, não desta macro.

Falhar alto
-----------
Uma lista vazia sem explicação era a pior saída possível: quem a recebesse
não sabia se a loja não tem políticas ou se a homepage está em baixo. Por
isso tudo o que corre mal fica escrito -- `Selecao.falha` para o que
comprometeu a seleção inteira, `Selecao.recusas` para cada URL que ficou de
fora, `Selecao.robots` para o que se conseguiu ou não ler de cada anfitrião.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from html.parser import HTMLParser

from admissao.campos import CAMPOS
from descoberta import web
from descoberta.web import ErroWeb

# A homepage e as páginas que o lojista indica vêm da tabela de campos da
# admissão, que é a fonte única delas. Descobrir os `font.url_*` a partir da
# tabela, e não de uma lista escrita aqui, é o que faz com que acrescentar um
# campo de fonte novo à admissão o traga para a descoberta sem tocar nisto.
CAMPO_HOMEPAGE = "qual.website"
PREFIXO_FONTES = "font.url_"

# Homepage + dez. O limite conta tudo o que sai: as indicadas pelo lojista
# ocupam lugares, como qualquer outra. Passar disto é ler o catálogo.
CAP = 11

# De onde veio cada página escolhida. É o que permite a quem lê a seguir
# tratar de maneira diferente o que o lojista afirmou e o que a máquina
# adivinhou a partir de um menu.
ORIGENS = ("indicada", "homepage", "descoberta")

# O vocabulário fechado das exclusões. Quem consome olha para `motivo`, nunca
# para o texto de `detalhe`, que é para humanos e muda sem aviso.
MOTIVOS = (
    "sem_website",
    "recusada_pela_fronteira",
    "homepage_ilegivel",
    "fora_do_dominio",
    "robots_proibe",
    "sem_relevancia",
    "cap_atingido",
)

# Um texto de âncora inteiro não acrescenta nada à evidência depois da
# primeira linha, e há menus com um parágrafo dentro do `<a>`.
LIMITE_TEXTO = 120

# O agente que a fronteira anuncia, sem a versão: é com este nome que um
# `User-agent:` do robots.txt tem de bater certo. Lido de lá para não haver
# duas verdades sobre quem nós somos.
AGENTE = web.CABECALHOS["User-Agent"].partition("/")[0].lower()


# ─────────────────────────────────────────────────────────────────────────────
# Os tópicos que interessam a quem responde a clientes
# ─────────────────────────────────────────────────────────────────────────────

# Pequena, explícita e comparada por palavra inteira. Quatro línguas porque as
# lojas do produto vendem lá para fora e metade dos sites tem o menu em
# inglês; os termos entram sem acentos porque é assim que são comparados.
#
# O peso ordena o que serve para responder a um cliente à frente do que serve
# para cumprir a lei: a privacidade é reconhecida -- e é útil saber que ali
# está -- mas nunca à frente de uma página de devoluções.
TOPICOS: tuple[tuple[str, int, tuple[str, ...]], ...] = (
    ("envios", 3, (
        "envio", "envios", "entrega", "entregas", "expedicao", "expedicoes",
        "portes", "shipping", "shipment", "shipments", "delivery",
        "deliveries", "livraison", "livraisons", "expedition", "expeditions",
    )),
    ("devolucoes", 3, (
        "devolucao", "devolucoes", "devolver", "devolucion", "devoluciones",
        "return", "returns", "retour", "retours", "renvoi",
    )),
    ("trocas", 3, (
        "troca", "trocas", "exchange", "exchanges", "cambio", "cambios",
        "echange", "echanges",
    )),
    ("reembolsos", 3, (
        "reembolso", "reembolsos", "refund", "refunds", "remboursement",
        "remboursements",
    )),
    ("pagamentos", 3, (
        "pagamento", "pagamentos", "pago", "pagos", "payment", "payments",
        "paiement", "paiements",
    )),
    ("cancelamentos", 3, (
        "cancelamento", "cancelamentos", "cancelar", "cancel",
        "cancellation", "cancellations", "cancelacion", "cancelaciones",
        "annulation", "annulations", "annuler",
    )),
    ("garantia", 3, (
        "garantia", "garantias", "garantie", "garanties", "warranty",
        "warranties", "guarantee",
    )),
    ("ajuda", 3, (
        "faq", "faqs", "perguntas", "frequentes", "duvidas", "ajuda",
        "apoio", "atendimento", "help", "support", "questions", "preguntas",
        "frecuentes", "aide", "assistance",
    )),
    ("contactos", 2, (
        "contacto", "contactos", "contato", "contatos", "contact",
        "contacts", "contactenos", "contactanos",
    )),
    ("termos", 2, (
        "termos", "condicoes", "terms", "conditions", "terminos", "cgv",
        "legal",
    )),
    ("politicas", 1, (
        "politica", "politicas", "policy", "policies", "politique",
        "politiques",
    )),
    ("privacidade", 1, (
        "privacidade", "privacidad", "privacy", "confidentialite", "rgpd",
        "gdpr",
    )),
)

# Um termo no caminho do URL vale o dobro de um termo na âncora: o caminho é
# escrito uma vez por quem fez a loja e descreve a página; a âncora é o que
# coube no menu, e há menus que dizem "Saber mais" para tudo.
PESO_CAMINHO = 2
PESO_ANCORA = 1


# ─────────────────────────────────────────────────────────────────────────────
# O que sai daqui
# ─────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Pagina:
    """Uma página escolhida, e porquê.

    `campo` só está preenchido nas que vieram da ficha. `topicos` e
    `pontuacao` vêm do `relevancia()` sobre o caminho do URL -- nas
    descobertas também sobre as âncoras -- e `texto` só nas descobertas:
    existem para a escolha poder ser explicada a uma pessoa sem se voltar a
    correr nada, e são os tópicos que decidem que fatia do catálogo de
    campos entra no prompt daquela página. A mesma URL com várias origens
    (indicada pelo lojista e ligada na homepage, por exemplo) entra uma vez
    só, com os metadados fundidos -- ver `_fundir()`.
    """

    url: str
    origem: str
    campo: str = ""
    topicos: tuple[str, ...] = ()
    pontuacao: int = 0
    texto: str = ""


@dataclass(frozen=True)
class Recusa:
    """Um URL que não entrou, com o motivo do vocabulário fechado.

    As duas entradas de resumo -- `sem_relevancia` e `cap_atingido` -- vêm
    com `url` vazio: são contagens, não URLs. Registar uma linha por ligação
    ignorada numa homepage com duzentos produtos enterrava as recusas que
    interessam.
    """

    url: str
    motivo: str
    detalhe: str = ""
    campo: str = ""


@dataclass(frozen=True)
class LeituraRobots:
    """O que se conseguiu saber do robots.txt de um anfitrião.

    `lido=False` com `motivo` preenchido é «não se pôde ler», que não é o
    mesmo que «não proíbe nada» -- e é essa diferença que a agregação
    precisa de ver.
    """

    raiz: str
    lido: bool
    motivo: str = ""
    regras: int = 0


@dataclass(frozen=True)
class Selecao:
    """O resultado inteiro: o que entra, o que fica de fora, e o que falhou.

    `falha` é "" quando a seleção correu como devia. Quando não, traz o
    motivo que a comprometeu -- sem website, homepage ilegível, homepage
    proibida pelo robots. As páginas indicadas que ainda assim passaram
    continuam lá dentro: uma falha da homepage não deita fora o que o
    lojista escreveu à mão.
    """

    paginas: tuple[Pagina, ...] = ()
    recusas: tuple[Recusa, ...] = ()
    robots: tuple[LeituraRobots, ...] = ()
    hosts: frozenset[str] = field(default_factory=frozenset)
    falha: str = ""

    def urls(self) -> tuple[str, ...]:
        return tuple(p.url for p in self.paginas)


# ─────────────────────────────────────────────────────────────────────────────
# As sementes: o que a ficha já sabe
# ─────────────────────────────────────────────────────────────────────────────

def campos_de_url() -> tuple[str, ...]:
    """As chaves `font.url_*` da tabela da admissão, pela ordem dela.

    Derivado e não escrito à mão: a ordem da tabela é a ordem por que o
    lojista respondeu, e um campo de fonte novo entra aqui sozinho.
    """
    return tuple(c.chave for c in CAMPOS
                 if c.tipo == "url" and c.chave.startswith(PREFIXO_FONTES))


def chaves() -> tuple[str, ...]:
    """Tudo o que `selecionar()` lê da ficha, para quem a for buscar.

        valores = {c: ficha.valor(c) for c in paginas.chaves()}

    Assim quem chama não precisa de saber quais são -- e não fica com uma
    segunda lista para manter.
    """
    return (CAMPO_HOMEPAGE,) + campos_de_url()


def _texto(valor: object) -> str:
    return "" if valor is None else str(valor).strip()


# ─────────────────────────────────────────────────────────────────────────────
# Política de domínio
# ─────────────────────────────────────────────────────────────────────────────

def equivalentes(anfitriao: str) -> frozenset[str]:
    """O anfitrião e o seu `www.`, e mais nada.

    A única equivalência automática. `loja.pt` e `www.loja.pt` são a mesma
    loja em todo o lado; `shop.loja.pt` não é, e não entra por aqui.
    """
    if not anfitriao:
        return frozenset()
    nu = anfitriao[4:] if anfitriao.startswith("www.") else anfitriao
    if not nu or nu.startswith("."):
        return frozenset()
    return frozenset({nu, "www." + nu})


def subdominio_de(anfitriao: str, raiz: str) -> bool:
    """`anfitriao` está mesmo *dentro* de `raiz`?

    Compara etiquetas, e é o ponto exigido antes da raiz que faz a diferença
    entre uma pergunta e um buraco: sem ele, `shop.loja.pt.evil.com` e
    `xloja.pt` passavam os dois por serem de `loja.pt`.
    """
    if not anfitriao or not raiz:
        return False
    return anfitriao.endswith("." + raiz)


def alargar(autorizados: frozenset[str], destino: str) -> frozenset[str]:
    """O conjunto depois de a homepage ter ido parar a `destino`.

    Só alarga quando o destino é subdomínio de um anfitrião já autorizado --
    o domínio do lojista a mandar-nos para dentro de si próprio. Um destino
    noutro domínio devolve o conjunto tal como estava: a homepage lê-se, as
    ligações dela ficam todas de fora, e vê-se porquê nas recusas.
    """
    if not destino or destino in autorizados:
        return autorizados
    if any(subdominio_de(destino, raiz) for raiz in autorizados):
        return autorizados | equivalentes(destino)
    return autorizados


def do_sitio(url: str, autorizados: Iterable[str]) -> bool:
    """Este URL pertence ao conjunto autorizado? Igualdade, nunca sufixo."""
    anfitriao = web.anfitriao(url)
    return bool(anfitriao) and anfitriao in set(autorizados)


# ─────────────────────────────────────────────────────────────────────────────
# Ligações de uma página
# ─────────────────────────────────────────────────────────────────────────────

class _Ancoras(HTMLParser):
    """Os `<a href>` de um documento, com o texto de cada um.

    Tolerante de propósito: uma âncora por fechar não perde as seguintes, e
    conteúdo dentro de `<script>` não é lido como marcação (é o parser da
    biblioteca padrão que trata disso). O que não se faz é interpretar nada
    além de `href` -- nem `onclick`, nem JSON embutido, nem JS.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.ancoras: list[tuple[str, str]] = []
        self._href: str | None = None
        self._texto: list[str] = []

    def handle_starttag(self, tag: str, atributos: list) -> None:
        if tag.lower() != "a":
            return
        self._fechar()
        href = ""
        for nome, valor in atributos:
            if nome.lower() == "href" and valor:
                href = valor.strip()
        if href:
            self._href = href

    def handle_data(self, dados: str) -> None:
        if self._href is not None:
            self._texto.append(dados)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a":
            self._fechar()

    def _fechar(self) -> None:
        if self._href is not None:
            junto = " ".join("".join(self._texto).split())
            self.ancoras.append((self._href, junto))
        self._href = None
        self._texto = []

    def close(self) -> None:
        super().close()
        self._fechar()


def ligacoes(html: str, base: str) -> tuple[tuple[str, str], ...]:
    """As ligações de `html`, absolutas e canónicas, com o texto da âncora.

    O que não tem anfitrião -- `mailto:`, `tel:`, `javascript:`, uma âncora
    só com `#` -- cai aqui, sem lista de esquemas: o `web.canonico()`
    devolve "" e acabou. O que sobrevive pode continuar a ser um URL péssimo;
    é a fronteira que o recusa, e não esta função.
    """
    if not base or not html:
        return ()
    leitor = _Ancoras()
    leitor.feed(html)
    leitor.close()
    saida: list[tuple[str, str]] = []
    for href, texto in leitor.ancoras:
        if href.startswith("#"):
            continue
        absoluto = web.canonico(web.juntar(base, href))
        if absoluto:
            saida.append((absoluto, texto))
    return tuple(saida)


# ─────────────────────────────────────────────────────────────────────────────
# Relevância
# ─────────────────────────────────────────────────────────────────────────────

def _palavras(texto: str) -> frozenset[str]:
    """As palavras de um texto, sem acentos e sem pontuação.

    Palavra inteira, e não pedaço: `/returns` conta, `/journal/returning`
    não. Perde-se um `/shippinginfo` colado, e isso é preferível a inventar
    relevância a partir de substrings.
    """
    plano = unicodedata.normalize("NFKD", texto.lower())
    plano = "".join(c for c in plano if not unicodedata.combining(c))
    return frozenset("".join(c if c.isalnum() else " " for c in plano).split())


def _caminho(url: str) -> str:
    """O caminho e a query de um URL canónico, sem voltar a analisá-lo."""
    resto = url.partition("://")[2]
    corte = resto.find("/")
    return resto[corte:] if corte >= 0 else "/"


def _raiz(url: str) -> str:
    """`https://loja.pt/a/b?c` -> `https://loja.pt/`."""
    esquema, _, resto = url.partition("://")
    return f"{esquema}://{resto.partition('/')[0]}/"


def relevancia(url: str,
               textos: Iterable[str] = ()) -> tuple[int, tuple[str, ...]]:
    """Quanto vale esta página, e por causa de que tópicos.

    Os tópicos saem pela ordem da tabela e a pontuação não depende da ordem
    em que os textos chegaram: a mesma página com as mesmas âncoras dá
    sempre o mesmo número.
    """
    no_caminho = _palavras(_caminho(url))
    na_ancora = _palavras(" ".join(textos))
    pontuacao = 0
    encontrados: list[str] = []
    for topico, peso, termos in TOPICOS:
        caminho = any(t in no_caminho for t in termos)
        ancora = any(t in na_ancora for t in termos)
        if not (caminho or ancora):
            continue
        encontrados.append(topico)
        pontuacao += peso * (PESO_CAMINHO * caminho + PESO_ANCORA * ancora)
    return pontuacao, tuple(encontrados)


def _melhor_texto(textos: Iterable[str]) -> str:
    """A âncora mais curta, como amostra estável.

    A mais curta e não a primeira: a primeira depende da ordem do documento,
    e a evidência de uma escolha não pode mudar por se ter mexido no menu.
    """
    limpos = [t.strip() for t in textos if t and t.strip()]
    if not limpos:
        return ""
    return min(limpos, key=lambda t: (len(t), t))[:LIMITE_TEXTO]


# A ordem canónica dos tópicos é a da tabela: é ela que ordena a união
# quando duas origens da mesma URL trazem tópicos diferentes.
_ORDEM_TOPICOS = tuple(t for t, _, _ in TOPICOS)

# Indicada à frente da homepage à frente da descoberta: é a prioridade já
# usada para ordenar a saída, aplicada a decidir que origem fica quando a
# mesma URL aparece por duas vias.
_PRIORIDADE = {origem: i for i, origem in enumerate(ORIGENS)}


def _fundir(antiga: Pagina, nova: Pagina) -> Pagina:
    """A mesma URL com duas origens vira uma página só, sem perder metadados.

    Uma URL indicada pelo lojista que também aparece ligada na homepage (ou
    a própria homepage, que o menu pode repetir) entrava uma vez e ficava
    com os metadados de quem chegou primeiro -- e uma indicada chega sem
    âncoras, o que lhe esvaziava os tópicos que a descoberta lhe teria dado
    e, com eles, a fatia do catálogo no prompt da extração. A fusão é
    determinística: a origem e o campo são os de maior prioridade, os
    tópicos são a união pela ordem da tabela, a pontuação é a maior e o
    texto é a amostra mais curta, como em toda a seleção.
    """
    principal, secundaria = sorted(
        (antiga, nova), key=lambda p: _PRIORIDADE[p.origem])
    topicos = tuple(
        t for t in _ORDEM_TOPICOS
        if t in set(principal.topicos) | set(secundaria.topicos))
    return Pagina(
        principal.url, principal.origem,
        principal.campo or secundaria.campo, topicos,
        max(principal.pontuacao, secundaria.pontuacao),
        _melhor_texto((principal.texto, secundaria.texto)))


# ─────────────────────────────────────────────────────────────────────────────
# robots.txt, a partir de texto
# ─────────────────────────────────────────────────────────────────────────────

@lru_cache(maxsize=512)
def _expressao(padrao: str) -> re.Pattern[str]:
    """Um padrão de robots como expressão, com `*` e `$` e mais nada.

    Tudo o resto é escapado: um `.` num caminho é um ponto, e um `+` é um
    mais. Sem isto, um `Disallow: /a.b` proibia `/axb`.
    """
    fim = padrao.endswith("$")
    corpo = padrao[:-1] if fim else padrao
    expressao = ".*".join(re.escape(p) for p in corpo.split("*"))
    return re.compile(expressao + (r"\Z" if fim else ""))


@dataclass(frozen=True)
class Politica:
    """As regras que dizem respeito a este agente, já escolhidas.

    Vazia significa «não proíbe nada»: é o que se tem quando o ficheiro não
    existe, quando não traz grupo nenhum que nos sirva, ou quando o único
    grupo que nos serve diz `Disallow:` sem valor.
    """

    regras: tuple[tuple[bool, str], ...] = ()

    def permite(self, url: str) -> bool:
        """Ganha o padrão mais específico; em empate, ganha o `Allow`.

        É a regra do standard, e é a que evita que um `Disallow: /` genérico
        apague um `Allow: /devolucoes` escrito de propósito a seguir.
        """
        caminho = _caminho(url)
        melhor: tuple[int, bool] | None = None
        for autoriza, padrao in self.regras:
            if not _expressao(padrao).match(caminho):
                continue
            peso = len(padrao)
            if (melhor is None or peso > melhor[0]
                    or (peso == melhor[0] and autoriza)):
                melhor = (peso, autoriza)
        return True if melhor is None else melhor[1]


TUDO_PERMITIDO = Politica()


def ler_robots(texto: str, agente: str = AGENTE) -> Politica:
    """Um `robots.txt` já descarregado, interpretado sem tocar na rede.

    Grupos: `User-agent:` seguidos acumulam-se no mesmo grupo; a primeira
    regra fecha-o. Escolhe-se o grupo que nos nomeia; se nenhum nos nomeia,
    o do `*`; se não houver `*`, não há regras. Um grupo que nos nomeia e
    não traz regras nenhumas **não** cai para o `*`: nomear-nos e não
    proibir nada é uma decisão do site, e é para ser respeitada.

    O que se ignora de propósito: `Crawl-delay`, `Sitemap` e tudo o que não
    seja `Allow`/`Disallow`. Nada disso é desta macro.
    """
    grupos: list[tuple[list[str], list[tuple[bool, str]]]] = []
    ultimo_foi_agente = False
    for linha in texto.splitlines():
        limpa = linha.partition("#")[0].strip()
        if not limpa or ":" not in limpa:
            continue
        campo, _, valor = limpa.partition(":")
        campo = campo.strip().lower()
        valor = valor.strip()
        if campo == "user-agent":
            if not grupos or not ultimo_foi_agente:
                grupos.append(([], []))
            grupos[-1][0].append(valor.lower())
            ultimo_foi_agente = True
        elif campo in ("allow", "disallow"):
            ultimo_foi_agente = False
            # Um `Disallow:` sem valor é «não proíbo nada»: entrar como
            # padrão vazio fazia dele a regra que casa com tudo.
            if grupos and valor:
                grupos[-1][1].append((campo == "allow", valor))

    nossos = [regras for agentes, regras in grupos if agente in agentes]
    if not nossos:
        nossos = [regras for agentes, regras in grupos if "*" in agentes]
    return Politica(tuple(regra for regras in nossos for regra in regras))


# ─────────────────────────────────────────────────────────────────────────────
# A seleção
# ─────────────────────────────────────────────────────────────────────────────

def selecionar(
    valores: Mapping[str, object],
    *,
    buscar: Callable[..., web.Resposta] = web.buscar,
    resolver: Callable[[str], list[str]] = web.resolver_dns,
    cap: int = CAP,
) -> Selecao:
    """As páginas a ler para esta loja, e tudo o que ficou de fora.

    `valores` são os campos utilizáveis da ficha -- ver `chaves()`. O
    `buscar` e o `resolver` são injetáveis para os testes correrem sem rede;
    o que eles substituem é a **resposta** do servidor e do DNS, nunca o
    julgamento: cada URL escolhido passa por `web.validar()` a sério.

    Só a homepage e os `robots.txt` são descarregados. As outras páginas
    saem validadas e por ler.
    """
    recusas: list[Recusa] = []
    leituras: list[LeituraRobots] = []
    politicas: dict[str, Politica] = {}

    def politica_de(url: str) -> Politica:
        raiz = _raiz(url)
        guardada = politicas.get(raiz)
        if guardada is not None:
            return guardada
        try:
            resposta = buscar(raiz + "robots.txt", tipos=web.TIPOS_ROBOTS)
        except ErroWeb as erro:
            politica = TUDO_PERMITIDO
            leituras.append(LeituraRobots(raiz, False, erro.motivo))
        else:
            politica = ler_robots(_texto_da(resposta))
            leituras.append(LeituraRobots(raiz, True, "", len(politica.regras)))
        politicas[raiz] = politica
        return politica

    def passa(url: str, campo: str = "") -> str:
        """O URL validado pela fronteira e permitido pelo robots, ou ""."""
        try:
            validado, _ = web.validar(url, resolver)
        except ErroWeb as erro:
            recusas.append(
                Recusa(url, "recusada_pela_fronteira", erro.motivo, campo))
            return ""
        if not politica_de(validado).permite(validado):
            recusas.append(Recusa(validado, "robots_proibe", "", campo))
            return ""
        return validado

    # ── a homepage, e o conjunto de anfitriões que ela autoriza ──────────
    indicado = _texto(valores.get(CAMPO_HOMEPAGE))
    autorizados = equivalentes(web.anfitriao(indicado))
    homepage: Pagina | None = None
    corpo = ""
    falha = ""

    if not indicado:
        falha = "sem_website"
        recusas.append(Recusa(
            "", "sem_website",
            f"{CAMPO_HOMEPAGE} não está preenchido: sem homepage não há "
            "ligações para descobrir.", CAMPO_HOMEPAGE))
    else:
        alvo = passa(web.canonico(indicado) or indicado, CAMPO_HOMEPAGE)
        if not alvo:
            falha = recusas[-1].motivo
        else:
            try:
                resposta = buscar(alvo, tipos=web.TIPOS_HTML)
            except ErroWeb as erro:
                falha = "homepage_ilegivel"
                recusas.append(Recusa(alvo, "homepage_ilegivel", erro.motivo,
                                      CAMPO_HOMEPAGE))
            else:
                final = web.canonico(resposta.url_final) or resposta.url_final
                anfitriao_final = web.anfitriao(final)
                alargados = alargar(autorizados, anfitriao_final)
                if (autorizados and anfitriao_final
                        and anfitriao_final not in alargados):
                    recusas.append(Recusa(
                        final, "fora_do_dominio", anfitriao_final,
                        CAMPO_HOMEPAGE))
                autorizados = alargados
                corpo = _texto_da(resposta)
                homepage = Pagina(final, "homepage", CAMPO_HOMEPAGE,
                                  relevancia(final)[1])

    # ── as que o lojista indicou: prioridade sobre tudo o resto ──────────
    escolhidas: list[Pagina] = []
    vistos: dict[str, int] = {}

    def acrescentar(pagina: Pagina) -> None:
        indice = vistos.get(pagina.url)
        if indice is None:
            vistos[pagina.url] = len(escolhidas)
            escolhidas.append(pagina)
        else:
            escolhidas[indice] = _fundir(escolhidas[indice], pagina)

    for campo in campos_de_url():
        valor = _texto(valores.get(campo))
        if not valor:
            continue
        alvo = passa(web.canonico(valor) or valor, campo)
        if alvo:
            # Uma indicada não tem âncoras, mas tem o caminho do URL: é dele
            # que saem os tópicos que trazem a fatia do catálogo para o
            # prompt da extração desta página.
            acrescentar(Pagina(alvo, "indicada", campo, relevancia(alvo)[1]))

    if homepage is not None:
        acrescentar(homepage)

    # ── as descobertas na homepage ───────────────────────────────────────
    # Todas as ligações são recolhidas, incluindo as que apontam para
    # páginas já escolhidas: uma indicada que o menu também liga ganha os
    # tópicos das âncoras em vez de os perder.
    candidatas: dict[str, set[str]] = {}
    for url, texto in ligacoes(corpo, homepage.url if homepage else ""):
        candidatas.setdefault(url, set()).add(texto)

    classificadas: list[tuple[int, int, str, tuple[str, ...], str]] = []
    sem_relevancia = 0
    for url, textos in candidatas.items():
        pontuacao, topicos = relevancia(url, textos)
        if pontuacao <= 0:
            sem_relevancia += 1
            continue
        if url in vistos:
            # Já escolhida e validada: funde os metadados da descoberta sem
            # gastar outro lugar no limite nem outra ida à fronteira.
            acrescentar(Pagina(url, "descoberta", "", topicos, pontuacao,
                               _melhor_texto(textos)))
            continue
        if not do_sitio(url, autorizados):
            # Só as relevantes é que se registam uma a uma: uma ligação para
            # uma rede social não é notícia, uma página de devoluções noutro
            # domínio é.
            recusas.append(Recusa(url, "fora_do_dominio", web.anfitriao(url)))
            continue
        classificadas.append(
            (pontuacao, len(url), url, topicos, _melhor_texto(textos)))

    # Pontuação a descer, URL mais curto, e depois alfabético. Nada aqui
    # olha para a ordem dos `<a>` na página.
    classificadas.sort(key=lambda c: (-c[0], c[1], c[2]))

    excedentes = 0
    for pontuacao, _, url, topicos, texto in classificadas:
        if len(escolhidas) >= cap:
            excedentes += 1
            continue
        alvo = passa(url)
        if alvo:
            acrescentar(Pagina(alvo, "descoberta", "", topicos, pontuacao,
                               texto))

    # As indicadas podem, sozinhas, encher um limite apertado. Quando isso
    # acontece corta-se pelo fim, que é a ordem de prioridade ao contrário.
    if len(escolhidas) > cap:
        excedentes += len(escolhidas) - cap
        escolhidas = escolhidas[:cap]

    if sem_relevancia:
        recusas.append(Recusa(
            "", "sem_relevancia",
            f"{sem_relevancia} ligações da homepage não tocam em tópico "
            "nenhum de atendimento."))
    if excedentes:
        recusas.append(Recusa(
            "", "cap_atingido",
            f"{excedentes} páginas relevantes ficaram de fora do limite de "
            f"{cap}."))

    return Selecao(tuple(escolhidas), tuple(recusas), tuple(leituras),
                   frozenset(autorizados), falha)


def _texto_da(resposta: web.Resposta) -> str:
    """O corpo como texto, sem nunca rebentar por causa da codificação.

    O `charset` do cabeçalho é o que o servidor diz, e um servidor pode
    dizer um nome que não existe. A alternativa é sempre UTF-8 com
    substituição: aqui só se procuram `<a href>` e linhas de robots, e um
    caractere trocado não muda nenhum dos dois.

    O `<meta charset>` do documento não é lido de propósito -- seria uma
    segunda verdade sobre a codificação, e a decisão de qual delas ganha não
    pertence a quem escolhe páginas.
    """
    try:
        return resposta.corpo.decode(resposta.codificacao or "utf-8", "replace")
    except LookupError:
        return resposta.corpo.decode("utf-8", "replace")
