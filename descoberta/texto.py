"""Do HTML obtido pela fronteira ao texto que a leitura estruturada vai usar.

Camada 3 (KD-3). A seleção escolheu as páginas (KD-2) e a fronteira obteve os
corpos (KD-1); esta camada transforma cada corpo HTML num texto limpo, na
ordem do documento. É a última etapa antes da leitura com modelo, que não é
daqui: este módulo não fala com modelo nenhum, não abre a rede, não executa
nada do que lê e não tenta adivinhar as políticas da loja. HTML bruto entra,
texto sai -- extrair conhecimento desse texto é a macro seguinte.

Determinístico
--------------
A mesma entrada produz sempre a mesma saída, byte a byte. Não há relógio, não
há aleatoriedade, não há estado entre chamadas e não há heurísticas
treinadas: todas as regras estão neste ficheiro e cada uma tem teste.

O que se conserva
-----------------
Tudo o que pode carregar conhecimento da loja, na ordem do documento:
títulos de secção, parágrafos, listas (com marcador `-`, e numeração nas
ordenadas), o conteúdo textual das tabelas (uma linha por `<tr>`, células
separadas por ` | `), FAQs em `<details>` ou `<dl>`, e o texto das ligações.
Cabeçalhos de página, menus e rodapés ficam: esta camada não tenta separar o
conteúdo principal do periférico, porque uma distinção errada apagava
políticas legítimas. Quem precisar dessa separação que a faça a seguir, com
o texto inteiro à frente.

O que se remove
---------------
O que nunca é texto da página: `<script>`, `<style>`, `<noscript>`, `<svg>`,
`<template>` e `<iframe>` desaparecem com o conteúdo todo, comentários e
declarações não chegam a entrar, e a metadata do `<head>` não vaza para o
texto -- o `<title>` é a única peça que sai de lá, no campo próprio.

Ligações
--------
O texto visível da âncora fica sempre. O destino aparece entre parênteses só
quando acrescenta algo que o texto não diz: ligações para **fora** do
anfitrião da página (o `www.` conta como o mesmo sítio, como no KD-2) e
endereços `mailto:`/`tel:`. Uma ligação para dentro do próprio sítio é
navegação -- a página de destino, se interessar, é escolhida e lida pelo
KD-2; enchê-la de URLs só poluía o texto. O destino nunca se repete quando
já está escrito na âncora. Nenhum destino é visitado: resolver o URL é
aritmética de texto (`web.juntar`/`web.canonico`), não um pedido.

Espaços e quebras
-----------------
Entidades são resolvidas pelo parser (`&nbsp;` incluído), espaços e tabs
colapsam dentro de cada linha, nunca há mais do que uma linha vazia seguida,
e elementos inline não colam palavras: quando um chunk de texto começa e o
anterior acaba em carateres alfanuméricos, entra um espaço entre eles
(`<span>Bom</span><span>dia</span>` -> `Bom dia`; já `custos<b>.</b>` fica
`custos.`). `<br>` é uma quebra de linha dentro do bloco; `<pre>` conserva as
quebras do documento. Nada de case folding, nada de normalização de acentos:
o texto editorial sai como entrou.

Limites
-------
Não há limite de saída: o tamanho da entrada já está limitado na fronteira
(1 MB de corpo) e cortar texto aqui destruía informação sem avisar. O parser
é iterativo e a profundidade são contadores de inteiros, por isso um
documento patologicamente aninhado custa memória de contadores, não de pilha.
"""

from __future__ import annotations

from dataclasses import dataclass
from html.parser import HTMLParser

from descoberta import web

__all__ = ["Documento", "html_para_texto", "da_resposta"]


@dataclass(frozen=True)
class Documento:
    """Uma página lida: o título, o texto limpo, e de onde vieram.

    `url` é a forma canónica da URL final que a fronteira devolveu, para a
    proveniência ficar colada ao texto sem se voltar à rede. Fica vazia
    quando quem chama não a tem.

    `sha256` e `obtido_em` são o resto da proveniência: o hash do corpo que
    a fronteira aceitou e quando o obteve. Vêm da `Resposta` via
    `da_resposta()`; quem converte HTML direto (`html_para_texto()`) não os
    tem e ficam vazios. São o que permite à leitura estruturada (KD-4) dizer
    «isto foi lido desta página, deste conteúdo, neste momento» sem guardar
    a página inteira.
    """

    url: str = ""
    titulo: str = ""
    texto: str = ""
    sha256: str = ""
    obtido_em: str = ""


# Etiquetas cujo interior nunca é texto da página: código, estilo, gráficos,
# moldes inertes e fallbacks técnicos. Remove-se o conteúdo todo, não só a
# etiqueta.
_REMOVIDAS = frozenset(
    {"script", "style", "noscript", "svg", "template", "iframe"})

# Etiquetas de bloco: cada uma fecha a linha em curso. As que não estão aqui
# nem em _REMOVIDAS são tratadas como inline e transparentes.
_BLOCO = frozenset({
    "address", "article", "aside", "blockquote", "body", "dd", "details",
    "dialog", "div", "dl", "dt", "fieldset", "figcaption", "figure", "footer",
    "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "legend",
    "main", "nav", "p", "section", "summary",
})

# Marcador interno de quebra de linha (um <br>, ou uma quebra dentro de
# <pre>). Não pode ser "\n" porque um "\n" do documento é só espaço em HTML;
# e nunca chega à saída porque a normalização o consome.
_QUEBRA = "\x00"


def _normalizar(texto: str) -> str:
    """Espaços colapsam dentro de cada linha; linhas vazias desaparecem."""
    partes = [" ".join(p.split()) for p in texto.split(_QUEBRA)]
    return "\n".join(p for p in partes if p)


def _sem_www(anfitriao: str) -> str:
    return anfitriao[4:] if anfitriao.startswith("www.") else anfitriao


class _Extrator(HTMLParser):
    """O texto de um documento, em linhas com espécie e grupo.

    Iterativo e sem recursão: a profundidade são contadores, e um documento
    patologicamente aninhado custa memória de inteiros. As linhas saem na
    ordem do documento; o espaçamento entre elas é decidido no fim, por
    `html_para_texto()`. `grupo` distingue a que lista ou tabela uma linha
    pertence: linhas do mesmo grupo não levam linha vazia entre si.
    """

    def __init__(self, base: str) -> None:
        super().__init__(convert_charrefs=True)
        self._base = base
        self._anfitriao = _sem_www(web.anfitriao(base)) if base else ""
        self.linhas: list[tuple[str, int, str]] = []
        self.titulo: list[str] = []
        self._buffer: list[str] = []
        self._especie = "bloco"          # bloco | item | tabela
        self._grupo = 0                  # 0 = fora de qualquer lista/tabela
        self._grupos = 0                 # quantos grupos já se abriram
        self._saltar = 0                 # profundidade dentro de _REMOVIDAS
        self._no_titulo = False
        self._pre = 0
        self._listas: list[tuple[str, int, int]] = []  # tag, contagem, grupo
        self._celula: list[str] | None = None
        self._fila: list[str] | None = None            # células do <tr> atual
        self._fila_grupo = 0
        self._ligando: tuple[str, int] | None = None   # destino, nº de chunks
        self._prefixo = ""             # marcador do <li> em curso, se houver

    # -- entrada de texto ---------------------------------------------------

    def handle_data(self, dados: str) -> None:
        if self._saltar:
            return
        if self._no_titulo:
            self.titulo.append(dados)
            return
        # Um NUL vindo de fora não pode fazer-se passar por uma quebra nossa.
        dados = dados.replace(_QUEBRA, " ")
        if self._pre:
            dados = dados.replace("\n", _QUEBRA)
        self._acrescentar(dados)

    def _acrescentar(self, dados: str) -> None:
        if not dados:
            return
        destino = self._celula if self._celula is not None else self._buffer
        # Elementos inline não colam palavras: se o chunk começa e o anterior
        # acaba em alfanuméricos, o espaço que faltava entra aqui.
        if (destino and destino[-1]
                and destino[-1][-1].isalnum() and dados[0].isalnum()):
            destino.append(" ")
        destino.append(dados)

    def _fechar_linha(self) -> None:
        if self._celula is not None:
            # Um limite de bloco dentro de uma célula é um espaço: a célula é
            # uma linha só da tabela.
            self._acrescentar(" ")
            return
        prefixo, self._prefixo = self._prefixo, ""
        if not self._buffer:
            return
        texto = _normalizar("".join(self._buffer))
        self._buffer = []
        if texto:
            # O marcador da lista entra depois da normalização: o recuo é
            # estrutura, não é espaço em branco do documento.
            self.linhas.append((self._especie, self._grupo, prefixo + texto))

    # -- etiquetas ----------------------------------------------------------

    def handle_starttag(self, tag: str, atributos: list) -> None:
        tag = tag.lower()
        if self._saltar:
            if tag in _REMOVIDAS:
                self._saltar += 1
            return
        if tag in _REMOVIDAS:
            self._saltar = 1
            return
        if tag == "title":
            self._no_titulo = True
            return
        if tag in ("ul", "ol"):
            self._fechar_linha()
            self._grupos += 1
            self._listas.append((tag, 0, self._grupos))
            self._grupo = self._grupos
            return
        if tag == "li":
            self._fechar_linha()
            self._especie = "item"
            if self._listas:
                lista, n, self._grupo = self._listas[-1]
                n += 1
                self._listas[-1] = (lista, n, self._grupo)
                prefixo = f"{n}." if lista == "ol" else "-"
                recuo = "  " * (len(self._listas) - 1)
            else:
                prefixo, recuo = "-", ""
            self._prefixo = f"{recuo}{prefixo} "
            return
        if tag == "table":
            self._fechar_linha()
            self._grupos += 1
            self._fila_grupo = self._grupos
            return
        if tag == "tr":
            self._fechar_linha()
            self._fila = []
            return
        if tag in ("td", "th"):
            self._fechar_linha()
            self._celula = []
            return
        if tag == "br":
            # Quebra dentro do bloco, não um bloco novo: nada de linha vazia.
            if self._buffer or self._celula is not None:
                self._acrescentar(_QUEBRA)
            return
        if tag == "pre":
            self._fechar_linha()
            self._pre += 1
            return
        if tag == "a":
            self._ligando = (self._destino(atributos), len(self._buffer))
            return
        if tag in _BLOCO:
            self._fechar_linha()

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self._saltar:
            if tag in _REMOVIDAS:
                self._saltar -= 1
            return
        if tag == "title":
            self._no_titulo = False
            return
        if tag in ("ul", "ol"):
            self._fechar_linha()
            if self._listas:
                self._listas.pop()
            self._grupo = self._listas[-1][2] if self._listas else 0
            return
        if tag == "li":
            self._fechar_linha()
            self._especie = "bloco"
            return
        if tag in ("td", "th"):
            self._fechar_celula()
            return
        if tag == "tr":
            self._fechar_fila()
            return
        if tag == "table":
            self._fechar_fila()   # um <tr> por fechar não perde as células
            self._fechar_linha()
            self._grupo = self._listas[-1][2] if self._listas else 0
            return
        if tag == "pre":
            self._fechar_linha()
            self._pre = max(0, self._pre - 1)
            return
        if tag == "a":
            self._fechar_ligacao()
            return
        if tag in _BLOCO:
            self._fechar_linha()

    # -- tabelas e ligações ---------------------------------------------------

    def _fechar_celula(self) -> None:
        if self._celula is None:
            return
        # A célula é uma linha só: até as quebras de <br> viram espaços.
        texto = " ".join("".join(self._celula).replace(_QUEBRA, " ").split())
        self._celula = None
        if self._fila is not None:
            self._fila.append(texto)  # vazia também: a coluna existe

    def _fechar_fila(self) -> None:
        self._fechar_celula()  # uma célula por fechar não se perde
        if self._fila is None:
            return
        fila, self._fila = self._fila, None
        if any(fila):
            self.linhas.append(("tabela", self._fila_grupo, " | ".join(fila)))

    def _destino(self, atributos: list) -> str:
        """O destino a mostrar desta âncora, ou "" quando o texto chega.

        Nada aqui sai da máquina: `web.juntar` e `web.canonico` são
        aritmética de strings sobre URLs, não pedidos.
        """
        href = ""
        for nome, valor in atributos:
            if nome.lower() == "href" and valor:
                href = valor.strip()
                break
        if not href or href.startswith("#"):
            return ""
        esquema, _, resto = href.partition(":")
        if esquema.lower() in ("mailto", "tel"):
            return href if resto else ""  # curtos e absolutos por natureza
        if not self._base:
            return ""  # sem URL da página não há fora/dentro: fica o texto
        absoluto = web.canonico(web.juntar(self._base, href))
        if not absoluto:
            return ""  # javascript:, data: e afins não têm anfitrião
        if _sem_www(web.anfitriao(absoluto)) == self._anfitriao:
            return ""  # ligação para o próprio sítio: é navegação
        return absoluto

    def _fechar_ligacao(self) -> None:
        if self._ligando is None:
            return
        destino, inicio = self._ligando
        self._ligando = None
        if not destino:
            return
        ancora = " ".join("".join(self._buffer[inicio:]).split())
        if destino in ancora:
            return  # o endereço já está escrito no texto visível
        self._acrescentar(f" ({destino})")

    def terminar(self) -> None:
        """Fecha o que o documento deixou aberto: célula, fila, linha."""
        self._fechar_celula()
        self._fechar_fila()
        self._fechar_linha()


def html_para_texto(html: str, url: str = "") -> Documento:
    """O texto limpo de um documento HTML já obtido.

    `url` é a URL final da página (a da `Resposta` da fronteira): serve de
    base para resolver os destinos relativos das ligações e fica no
    `Documento` como proveniência. Sem ela a conversão corre na mesma; os
    destinos relativos é que deixam de poder ser expostos.

    Não levanta exceções por HTML malformado: o parser da biblioteca padrão é
    tolerante, e o que ele não entende como marcação entra como texto -- que é
    o comportamento conservador que se quer aqui.
    """
    base = (web.canonico(url) or url) if url else ""
    documento = Documento(url=base)
    if not html or not html.strip():
        return documento
    leitor = _Extrator(base)
    leitor.feed(html)
    leitor.close()
    leitor.terminar()
    titulo = " ".join("".join(leitor.titulo).split())

    saida: list[str] = []
    anterior: tuple[str, int] = ("", -1)
    for especie, grupo, texto in leitor.linhas:
        atual = (especie, grupo)
        # Linha vazia entre blocos; nunca dentro da mesma lista ou tabela, e
        # nunca mais do que uma seguida.
        if saida and not (especie != "bloco" and atual == anterior):
            saida.append("")
        saida.append(texto)
        anterior = atual
    return Documento(base, titulo, "\n".join(saida))


def da_resposta(resposta: web.Resposta) -> Documento:
    """A página inteira: do corpo que a fronteira aceitou ao texto limpo.

    É aqui que o fluxo se liga: `web.buscar()` -> `da_resposta()` -> texto
    pronto para a leitura da macro seguinte. A descodificação é a mesma regra
    do KD-2: o charset que o servidor declarou, com UTF-8 e substituição como
    rede de segurança -- um nome de codificação inventado não pode rebentar a
    leitura. O hash e o carimbo da fronteira seguem com o texto: a leitura
    estruturada precisa deles para a proveniência e não pode voltar à rede.
    """
    try:
        html = resposta.corpo.decode(resposta.codificacao or "utf-8", "replace")
    except LookupError:
        html = resposta.corpo.decode("utf-8", "replace")
    doc = html_para_texto(html, resposta.url_final)
    return Documento(url=doc.url, titulo=doc.titulo, texto=doc.texto,
                     sha256=resposta.sha256, obtido_em=resposta.obtido_em)
