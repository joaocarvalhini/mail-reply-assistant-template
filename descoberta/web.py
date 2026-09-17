"""A fronteira de rede da Knowledge Discovery: o único sítio que abre sockets.

Camada 2, infraestrutura. Este módulo não sabe o que é um candidato, um
tópico ou uma força de evidência -- dá um corpo de bytes e o seu SHA-256 a
quem os peça, e recusa-se a ir buscá-los a sítios onde não devia ir. O
domínio (candidatos, registo, revisao) continua sem rede nenhuma, e é a
guarda `SemRedeSemModelo` em test_descoberta.py que impede o contrário.

Todo o URL é hostil
-------------------
Os URLs vêm de lojistas, de páginas descarregadas e de cabeçalhos `Location`
de servidores que não controlamos. Nenhum deles é instrução para o sistema e
nenhum deles é de confiança: antes de abrir um socket, cada URL -- o
primeiro e **cada salto de redirect** -- passa outra vez por tudo:

1. esquema em {http, https}, e mais nenhum (`file:`, `ftp:`, `data:` fora);
2. sem utilizador nem palavra-passe embutidos no URL;
3. porta web do esquema -- 80 em http, 443 em https -- omitida ou explícita;
4. hostname presente e resolúvel;
5. **todos** os endereços resolvidos são públicos. Se um só não for, o URL é
   recusado -- política conservadora de propósito: um nome que devolve
   93.184.216.34 e 127.0.0.1 está a tentar alguma coisa.

`localhost` não precisa de caso especial: resolve para 127.0.0.1 ou ::1 e cai
na regra 4, que é a regra a sério.

Rebinding de DNS: o que isto garante e o que não garante
--------------------------------------------------------
Validamos o IP por DNS e a seguir pedimos a página **pelo hostname**, que o
httpx volta a resolver. Entre as duas resoluções cabe um servidor de DNS
hostil a trocar a resposta (DNS rebinding). Isto não se resolve validando
melhor antes -- é uma janela entre dois momentos.

A proteção proporcional que aqui está, e que é verdadeira: **depois** de a
ligação estar aberta, `_verificar_par()` lê o endereço do outro extremo do
socket e aborta se não for um dos que validámos. O corpo de uma resposta
vinda de um endereço não validado nunca é lido nem devolvido.

O que fica por resolver, e não se finge que está: o pedido é *enviado* antes
dessa verificação. Um rebinding bem sucedido consegue ainda assim que um GET
chegue a um endereço interno. É risco residual aceite de propósito para uma
beta que corre à mão na máquina do operador, e o que se faz é encolhê-lo:
esse GET só pode bater na porta 80 ou 443 (ver PORTAS), este cliente não
leva nada que valha a pena roubar -- sem cookies, sem autenticação, só GET
-- e `trust_env=False`: um `HTTP_PROXY` no ambiente mandaria a ligação para o
proxy em vez do endereço validado e deitaria fora toda esta validação sem um
único aviso. Fechar a janela por completo exigiria fixar o IP na ligação
(connect ao IP, com SNI e Host do hostname), que o httpx não expõe; não vale
uma dependência nova nem um transporte à mão para uma beta que corre na
máquina do operador.

Uma via de rede, não duas
-------------------------
O `robots.txt` será descarregado por **esta** função, como qualquer outra
página, e só depois entregue ao parser:

    r = web.buscar(url_robots, tipos=web.TIPOS_ROBOTS)
    parser.parse(r.corpo.decode("utf-8", "replace").splitlines())

É **proibido** usar `RobotFileParser.read()` ou equivalente: abre um socket
que não passa por nenhuma das validações acima, e um `robots.txt` servido a
partir de 169.254.169.254 deixaria de ser recusado. A política de robots em
si (quem obedece a quê) é da macro seguinte; a via de rede é desta, e é só
esta.
"""

from __future__ import annotations

import hashlib
import ipaddress
import socket
from collections.abc import Callable, Iterable
from contextlib import closing
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from descoberta.candidatos import agora

# Defaults da beta. Os limites por corrida -- «8 MB e 10 páginas no total» --
# são do orquestrador que ainda não existe: aqui o limite é sempre por pedido.
LIGACAO_S = 5.0
LEITURA_S = 10.0
MAX_REDIRECTS = 5
LIMITE_CORPO = 1024 * 1024  # 1 MB

ESQUEMAS = ("http", "https")

# A porta faz parte do destino, e por isso faz parte da validação. Só a porta
# web de cada esquema é aceite -- omitida ou escrita à mão, dá no mesmo.
#
# Porquê fechar isto numa beta: a janela de rebinding que fica por tapar (ver
# acima) deixa o GET chegar ao destino antes de se poder verificar o par. Se
# esse GET só pode bater em :80 ou :443, o que um rebinding alcança fica
# reduzido às portas web; um `http://interno:6379/` ou `:9200` deixa de ser
# sequer construível. É defesa em profundidade barata, sem transporte à
# medida nem DNS pinning -- não substitui a verificação do par, soma-se-lhe.
#
# Os sites das lojas são sites públicos normais: nenhuma loja do produto usa
# porta não-standard, por isso isto não fecha nada que hoje esteja aberto.
# Se um dia uma precisar, é decisão humana registada, não um default.
PORTAS = {"http": 80, "https": 443}

# 303 incluído: aqui só existe GET, por isso a distinção entre 307/308 e
# 301/302/303 não muda nada -- todos levam a um GET ao destino, e todos
# revalidam tudo antes disso.
REDIRECIONAMENTOS = (301, 302, 303, 307, 308)

# Sugestões para quem chama, não política deste módulo: os tipos aceites são
# sempre decisão do caller, porque uma página e um robots.txt não têm nada em
# comum. O "" aceita uma resposta *sem* cabeçalho Content-Type.
TIPOS_HTML = ("text/html", "application/xhtml+xml")
TIPOS_ROBOTS = ("text/plain", "")

CABECALHOS = {
    "User-Agent": "MailReplyAssistant-KnowledgeDiscovery/1.0",
    "Accept": "*/*",
}

# O vocabulário fechado das falhas. Quem chama decide o que fazer olhando
# para `erro.motivo` -- nunca fazendo parsing da mensagem, que é texto para
# humanos e muda sem aviso.
MOTIVOS = (
    "url_invalido",
    "esquema_nao_permitido",
    "porta_nao_permitida",
    "credenciais_no_url",
    "destino_inseguro",
    "redirect_inseguro",
    "redirects_a_mais",
    "timeout",
    "resposta_grande",
    "status_invalido",
    "tipo_invalido",
    "erro_de_rede",
)


class ErroWeb(RuntimeError):
    """Uma classe só, com um `motivo` do vocabulário fechado acima.

    Uma hierarquia de onze exceções não daria a quem chama nada que o
    `motivo` não dê, e daria onze nomes para importar. O `causa` só é
    preenchido em `redirect_inseguro`: guarda o motivo original -- porque é
    que aquele salto era mau -- que de outra forma se perdia.
    """

    def __init__(self, motivo: str, mensagem: str, *, url: str = "",
                 causa: str = "") -> None:
        if motivo not in MOTIVOS:
            raise ValueError(f"motivo desconhecido: {motivo}")
        super().__init__(mensagem)
        self.motivo = motivo
        self.url = url
        self.causa = causa


@dataclass(frozen=True)
class Resposta:
    """O que se aceitou, e de onde veio de facto.

    `url_final` é o fim da cadeia de redirects, não o que foi pedido: é
    contra ele que a macro seguinte decide se a página ainda pertence ao
    domínio da loja. `cadeia` tem o caminho todo, do pedido ao destino, para
    a evidência poder dizer por onde é que isto passou.
    """

    url_final: str
    corpo: bytes
    sha256: str
    estado: int
    tipo: str
    codificacao: str
    obtido_em: str
    cadeia: tuple[str, ...]


def _erro(motivo: str, mensagem: str, url: str = "") -> ErroWeb:
    return ErroWeb(motivo, mensagem, url=url)


# ---------------------------------------------------------------- endereços

def _desembrulhar(ip: ipaddress.IPv4Address | ipaddress.IPv6Address
                  ) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address]:
    """O endereço e os IPv4 que ele possa ter lá dentro.

    `::ffff:127.0.0.1`, `2002:0a00:0001::` (6to4) e um Teredo carregam um
    IPv4 embutido. Julgar só o invólucro deixava passar exatamente o
    endereço que se queria proibir, por isso o que se julga é o conjunto.
    """
    tudo: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = [ip]
    mapeado = getattr(ip, "ipv4_mapped", None)
    if mapeado is not None:
        tudo.append(mapeado)
    seis_para_quatro = getattr(ip, "sixtofour", None)
    if seis_para_quatro is not None:
        tudo.append(seis_para_quatro)
    teredo = getattr(ip, "teredo", None)
    if teredo is not None:
        tudo.extend(teredo)
    return tudo


def publico(texto: str) -> bool:
    """Este endereço serve para ir buscar uma página na Internet?

    As seis perguntas são explícitas porque nenhuma sozinha chega, e o
    `is_global` no fim também não: 224.0.0.1 é multicast e o Python
    considera-o global, enquanto 100.64.0.1 (CGNAT) não é privado nem
    reservado mas não é global. Só as duas metades juntas fecham a lista.

    Um endereço ilegível é `False`: nesta função a dúvida recusa.
    """
    try:
        ip = ipaddress.ip_address(texto.partition("%")[0])
    except ValueError:
        return False
    for endereco in _desembrulhar(ip):
        if (endereco.is_loopback or endereco.is_private
                or endereco.is_link_local or endereco.is_unspecified
                or endereco.is_multicast or endereco.is_reserved):
            return False
        if not endereco.is_global:
            return False
    return True


def _normalizar(texto: str) -> str:
    """A forma canónica de um endereço, para se poderem comparar.

    O socket devolve `::ffff:93.184.216.34` onde o getaddrinfo devolveu
    `93.184.216.34`; sem desembrulhar, a verificação do par recusava ligações
    perfeitamente válidas.
    """
    try:
        ip = ipaddress.ip_address(texto.partition("%")[0])
    except ValueError:
        return ""
    mapeado = getattr(ip, "ipv4_mapped", None)
    return (mapeado or ip).compressed


def resolver_dns(host: str) -> list[str]:
    """Todos os endereços de um nome, IPv4 e IPv6.

    Injetável em `buscar()` para os testes poderem exercer a decisão sobre
    endereços sem depender do DNS da máquina -- o que se substitui é a
    resposta do DNS, nunca o julgamento que se faz dela.
    """
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror as erro:
        raise _erro("erro_de_rede",
                    f"não foi possível resolver {host}: {erro}") from erro
    return [info[4][0] for info in infos]


# --------------------------------------------------------------------- URLs

def validar(url: str, resolver: Callable[[str], list[str]] = resolver_dns
            ) -> tuple[str, frozenset[str]]:
    """O URL limpo e o conjunto de endereços que ele pode legitimamente ter.

    Devolver os endereços não é detalhe: é com eles que `_verificar_par()`
    confirma, depois, que a ligação foi mesmo parar a um deles.
    """
    if not url or not url.strip():
        raise _erro("url_invalido", "URL vazio.", url)
    try:
        partes = urlsplit(url.strip())
    except ValueError as erro:
        raise _erro("url_invalido", f"URL ilegível: {erro}", url)

    esquema = partes.scheme.lower()
    if esquema not in ESQUEMAS:
        raise _erro(
            "esquema_nao_permitido",
            f"esquema '{esquema or '(nenhum)'}' não permitido: só "
            f"{' e '.join(ESQUEMAS)}.", url)

    try:
        credenciais = partes.username is not None or partes.password is not None
    except ValueError as erro:
        raise _erro("url_invalido", f"netloc ilegível: {erro}", url)
    if credenciais:
        raise _erro(
            "credenciais_no_url",
            "URL com utilizador ou palavra-passe embutidos. A descoberta não "
            "se autentica em lado nenhum.", url)

    try:
        host = partes.hostname
        porta = partes.port
    except ValueError as erro:
        raise _erro("url_invalido", f"hostname ou porta ilegíveis: {erro}", url)
    if not host:
        raise _erro("url_invalido", "URL sem hostname.", url)

    # Porta omitida é a porta do esquema: `https://loja.pt/` e
    # `https://loja.pt:443/` são o mesmo destino e passam os dois.
    esperada = PORTAS[esquema]
    if porta is not None and porta != esperada:
        raise _erro(
            "porta_nao_permitida",
            f"porta {porta} não permitida: em {esquema} a descoberta só vai "
            f"à {esperada}. Serviços internos não vivem nas portas web.", url)

    try:
        host.encode("ascii")
    except UnicodeEncodeError:
        try:
            host = host.encode("idna").decode("ascii")
        except UnicodeError as erro:
            raise _erro("url_invalido", f"hostname inválido: {erro}", url)

    enderecos = resolver(host)
    if not enderecos:
        raise _erro("erro_de_rede", f"{host} não resolveu para endereço nenhum.",
                    url)
    maus = [e for e in enderecos if not publico(e)]
    if maus:
        raise _erro(
            "destino_inseguro",
            f"{host} resolve para {', '.join(maus)}, que não é um destino "
            "público. Basta um endereço mau para o nome inteiro ser recusado.",
            url)

    # O fragmento nunca chega a ser enviado ao servidor: tirá-lo aqui faz com
    # que a url_final e a cadeia digam a verdade sobre o que foi pedido.
    limpo = urlunsplit((esquema, partes.netloc, partes.path, partes.query, ""))
    return limpo, frozenset(_normalizar(e) for e in enderecos)


# ------------------------------------------- primitivas de texto sobre URLs
#
# Vivem aqui, e não no módulo que escolhe as páginas, por uma razão mecânica:
# a guarda `SemRedeSemModelo` reserva o `urllib` para esta fronteira -- e
# reserva-o bem, porque o `urllib.request` abre sockets. Estas três funções
# não abrem nenhum, não resolvem nome nenhum e **não decidem nada**: é texto
# a entrar e texto a sair. Quem julga um URL continua a ser o `validar()`
# acima, e chamar estas não substitui essa passagem.


def juntar(base: str, referencia: str) -> str:
    """O `href` de uma página resolvido contra o URL de onde ela veio.

    Devolve "" quando o resultado não é sequer analisável -- quem chama
    ignora-o, em vez de levar uma exceção por causa de um `<a href>` torto
    numa página que não controla.
    """
    try:
        return urljoin(base, referencia.strip())
    except ValueError:
        return ""


def _host_ascii(host: str | None) -> str:
    """Um hostname comparável: minúsculas, sem o ponto final, em ASCII.

    O ponto final de `loja.pt.` é legítimo em DNS e não distingue destino
    nenhum; deixá-lo dentro fazia de `loja.pt.` um host diferente de
    `loja.pt` na política de domínio de quem escolhe páginas.
    """
    if not host:
        return ""
    limpo = host.strip().rstrip(".").lower()
    if not limpo:
        return ""
    try:
        limpo.encode("ascii")
    except UnicodeEncodeError:
        try:
            limpo = limpo.encode("idna").decode("ascii")
        except UnicodeError:
            return ""
    return limpo


def anfitriao(url: str) -> str:
    """O hostname de um URL, ou "" se não houver um legível.

    Um `mailto:`, um `tel:` e um `javascript:` não têm hostname e saem daqui
    como "": é assim que quem recolhe ligações de uma página os deixa cair
    sem ter de conhecer a lista de esquemas que não interessam.
    """
    try:
        return _host_ascii(urlsplit(url.strip()).hostname)
    except ValueError:
        return ""


def canonico(url: str) -> str:
    """A forma canónica de um URL, para o mesmo destino não entrar duas vezes.

    Esquema e host em minúsculas, host em ASCII e sem o ponto final, porta
    do esquema retirada, fragmento fora, caminho vazio como "/". Nada disto
    muda o destino: `HTTPS://Loja.PT:443/x#top` e `https://loja.pt/x` são o
    mesmo pedido, e sem esta função entravam na seleção como duas páginas.

    O que **não** se retira são as credenciais embutidas. Apagá-las aqui
    transformava um URL que o `validar()` recusa -- e tem de recusar -- num
    URL limpo que ele aceita, em silêncio. Ficam onde estão, para serem
    recusadas onde devem.

    Devolve "" para o que não tem hostname legível; o URL sobrevivente pode
    continuar a ser um URL péssimo (`ftp:`, porta 9200, IP interno), porque a
    decisão sobre isso não é desta função.
    """
    try:
        partes = urlsplit(url.strip())
        host = _host_ascii(partes.hostname)
        porta = partes.port
    except ValueError:
        return ""
    if not host:
        return ""

    esquema = partes.scheme.lower()
    dono = ""
    if partes.username is not None or partes.password is not None:
        dono = partes.netloc.rpartition("@")[0] + "@"
    # Um IPv6 volta ao netloc entre parênteses retos, como veio.
    literal = f"[{host}]" if ":" in host else host
    sufixo = "" if porta is None or porta == PORTAS.get(esquema) else f":{porta}"
    return urlunsplit((esquema, f"{dono}{literal}{sufixo}",
                       partes.path or "/", partes.query, ""))



# ---------------------------------------------------------------- respostas

def _verificar_par(resposta: httpx.Response, permitidos: frozenset[str],
                   url: str) -> None:
    """O outro extremo do socket é mesmo um dos endereços validados?

    A única defesa verdadeira contra rebinding que aqui existe. Quando o
    transporte não expõe o socket -- um transporte injetado nos testes, por
    exemplo -- não há nada a comparar e a função não inventa uma garantia:
    quem injeta um transporte assim tem de saber que desligou esta
    verificação.
    """
    fluxo = resposta.extensions.get("network_stream")
    if fluxo is None:
        return
    info = fluxo.get_extra_info("server_addr")
    if not info:
        return
    par = _normalizar(info[0] if isinstance(info, tuple) else str(info))
    if not par:
        return
    if par not in permitidos:
        raise _erro(
            "destino_inseguro",
            f"a ligação foi parar a {par}, que não estava entre os endereços "
            f"validados ({', '.join(sorted(permitidos))}). Resposta deitada "
            "fora sem ser lida.", url)


def _tipo_e_codificacao(resposta: httpx.Response) -> tuple[str, str]:
    cabecalho = resposta.headers.get("content-type", "")
    tipo, _, resto = cabecalho.partition(";")
    codificacao = ""
    for parametro in resto.split(";"):
        chave, _, valor = parametro.partition("=")
        if chave.strip().lower() == "charset":
            codificacao = valor.strip().strip('"').lower()
    return tipo.strip().lower(), codificacao


def _ler(resposta: httpx.Response, limite: int, url: str) -> bytes:
    """O corpo, abortando assim que passe do limite.

    O `Content-Length` serve para falhar cedo e mais nada: é um número que o
    servidor escreve, pode faltar, pode mentir, e um servidor hostil manda de
    propósito mais do que declarou. Quem impõe o limite é a soma dos pedaços
    que chegaram de facto.
    """
    declarado = resposta.headers.get("content-length", "")
    if declarado.isdigit() and int(declarado) > limite:
        raise _erro(
            "resposta_grande",
            f"Content-Length declara {declarado} bytes (limite {limite}).", url)

    pedacos: list[bytes] = []
    total = 0
    for pedaco in resposta.iter_bytes():
        total += len(pedaco)
        if total > limite:
            raise _erro(
                "resposta_grande",
                f"o corpo passou os {limite} bytes; leitura abortada.", url)
        pedacos.append(pedaco)
    return b"".join(pedacos)


# ----------------------------------------------------------------- a função

def buscar(url: str, *, tipos: Iterable[str],
           limite: int = LIMITE_CORPO,
           max_redirects: int = MAX_REDIRECTS,
           resolver: Callable[[str], list[str]] = resolver_dns,
           transporte: httpx.BaseTransport | None = None) -> Resposta:
    """Vai buscar `url` em segurança, ou explica porque não foi.

    Sem estado entre chamadas: cliente novo, sem cookies guardados, nada
    partilhado. Duas chamadas em paralelo não sabem uma da outra.

    `tipos` são os Content-Type aceites e não têm default de propósito --
    aceitar «o que vier» é uma decisão, e é de quem chama (ver TIPOS_HTML e
    TIPOS_ROBOTS). Um "" na lista aceita uma resposta sem o cabeçalho.

    Política de status, curta para ser previsível: 200 serve; 301/302/303/
    307/308 com `Location` é um salto que revalida tudo; **tudo o resto** --
    outros 2xx, 4xx, 5xx, um 3xx sem `Location` -- é `status_invalido`. Não
    há retentativas: um 503 aqui é o fim do pedido, e é o orquestrador que
    decide se vale a pena voltar mais tarde.

    Falha sempre com `ErroWeb`: os timeouts, as falhas de transporte e o
    `InvalidURL` -- que não desce de `HTTPError` e por isso precisa de ser
    apanhado à parte -- são todos convertidos num `motivo`.
    """
    aceites = frozenset(t.strip().lower() for t in tipos)
    cadeia: list[str] = []
    seguinte = url

    cliente = httpx.Client(
        transport=transporte,
        timeout=httpx.Timeout(LEITURA_S, connect=LIGACAO_S),
        follow_redirects=False,  # os saltos são nossos: ver docstring do módulo
        trust_env=False,         # um HTTP_PROXY do ambiente furava a validação
        headers=CABECALHOS,
    )
    try:
        with cliente:
            for salto in range(max_redirects + 1):
                try:
                    alvo, permitidos = validar(seguinte, resolver)
                except ErroWeb as erro:
                    if salto == 0:
                        raise
                    raise ErroWeb(
                        "redirect_inseguro",
                        f"salto {salto} para {seguinte} recusado: {erro}",
                        url=seguinte, causa=erro.motivo) from erro
                cadeia.append(alvo)

                # Construir e enviar em dois passos, e não com o stream(),
                # para se saber de quem é a culpa quando o httpx recusa um
                # URL: no build é o nosso alvo, no send é o `Location` da
                # resposta -- que o httpx analisa mesmo com os redirects
                # desligados, para preencher o next_request que aqui ninguém
                # usa. O InvalidURL dele não é um HTTPError e escapava.
                try:
                    pedido = cliente.build_request("GET", alvo)
                except httpx.InvalidURL as erro:
                    raise _erro("url_invalido",
                                f"URL que o cliente HTTP recusa: {erro}",
                                alvo) from erro
                try:
                    resposta = cliente.send(pedido, stream=True)
                except httpx.InvalidURL as erro:
                    raise ErroWeb(
                        "redirect_inseguro",
                        f"o Location devolvido por {alvo} não é um URL que se "
                        f"possa sequer analisar: {erro}",
                        url=alvo, causa="url_invalido") from erro

                with closing(resposta):
                    _verificar_par(resposta, permitidos, alvo)

                    if resposta.status_code in REDIRECIONAMENTOS:
                        destino = resposta.headers.get("location", "").strip()
                        if not destino:
                            raise _erro(
                                "status_invalido",
                                f"{resposta.status_code} sem cabeçalho "
                                "Location: redirect para lado nenhum.", alvo)
                        # Relativo é legítimo e comum; o urljoin resolve-o
                        # contra o alvo e o resultado volta a validar-se todo.
                        seguinte = urljoin(alvo, destino)
                        # Um cookie posto num salto não viaja para o seguinte:
                        # não há sessão nenhuma para manter aqui.
                        cliente.cookies.clear()
                        continue

                    if resposta.status_code != 200:
                        raise _erro(
                            "status_invalido",
                            f"status {resposta.status_code}: só 200 é resposta.",
                            alvo)

                    tipo, codificacao = _tipo_e_codificacao(resposta)
                    if tipo not in aceites:
                        raise _erro(
                            "tipo_invalido",
                            f"Content-Type '{tipo or '(ausente)'}' não está "
                            f"entre os aceites ({', '.join(sorted(aceites))}).",
                            alvo)

                    corpo = _ler(resposta, limite, alvo)

                return Resposta(
                    url_final=alvo,
                    corpo=corpo,
                    sha256=hashlib.sha256(corpo).hexdigest(),
                    estado=200,
                    tipo=tipo,
                    codificacao=codificacao,
                    obtido_em=agora(),
                    cadeia=tuple(cadeia),
                )
    except httpx.InvalidURL as erro:
        # Rede de segurança: o InvalidURL não desce de HTTPError, e sair daqui
        # uma exceção do httpx quebrava a promessa da docstring.
        raise _erro("url_invalido", f"URL ilegível para o cliente: {erro}",
                    url) from erro
    except httpx.TimeoutException as erro:
        raise _erro("timeout", f"sem resposta a tempo: {erro}", url) from erro
    except httpx.HTTPError as erro:
        raise _erro("erro_de_rede", f"falha de rede: {erro}", url) from erro

    raise _erro(
        "redirects_a_mais",
        f"mais de {max_redirects} redirects a partir de {url}; cadeia: "
        f"{' -> '.join(cadeia)}", url)
