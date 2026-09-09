"""Texto e utilitários sem dependências do projeto.

O corpo do Outlook chega em HTML e com a conversa inteira colada por baixo;
é aqui que se corta. Camada 1: não importa nada do projeto.
"""

from __future__ import annotations

import html
import json
import re
import sys
from datetime import datetime, timezone
from html.parser import HTMLParser
from io import StringIO

import httpx



def saida_utf8() -> None:
    """O texto é todo em português; a consola do Windows não é UTF-8 por omissão."""
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8", errors="replace")


def agora() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def saudacao() -> str:
    """Regra do lojista, 28/08/2026: "Olá" substitui bom dia/boa tarde/boa
    noite em todas as respostas -- confirmado a partir de edições reais em
    produção (o lojista trocava a saudação por "Olá" nos rascunhos).

    Substitui a regra anterior (08h-13h bom dia, 13h-20h boa tarde, resto boa
    noite), que dependia da hora local da máquina."""
    return "Olá"


LIMITE_DISCORD = 2000


def partir_mensagem(texto: str, limite: int = LIMITE_DISCORD) -> list[str]:
    """Parte um texto em pedaços que cabem numa mensagem.

    Corta em linhas em branco primeiro, depois em linhas, e só parte uma linha
    a meio se ela sozinha não couber. Sem isto, um corte cego a 2000 caracteres
    parte uma frase a meio e a mensagem seguinte começa em "…encomenda".
    """
    if len(texto) <= limite:
        return [texto] if texto else []
    pedacos: list[str] = []
    atual = ""
    for bloco in texto.split("\n\n"):
        for linha in ([bloco] if len(bloco) <= limite else bloco.splitlines()):
            while len(linha) > limite:
                if atual:
                    pedacos.append(atual)
                    atual = ""
                pedacos.append(linha[:limite])
                linha = linha[limite:]
            junto = f"{atual}\n\n{linha}" if atual else linha
            if len(junto) > limite:
                pedacos.append(atual)
                atual = linha
            else:
                atual = junto
    if atual:
        pedacos.append(atual)
    return pedacos


def enviar_webhook(url: str, mensagem: str) -> None:
    """Manda a mensagem para um webhook, partida se for preciso.

    O Discord exige JSON com um campo "content" e recusa um corpo em texto
    cru -- que era o que o alertar.py mandava. Detetar o destino pelo URL
    mantém compatibilidade com qualquer outro recetor que aceite texto.
    """
    if not url:
        return
    discord = "discord.com/api/webhooks" in url or "discordapp.com/api/webhooks" in url
    for pedaco in partir_mensagem(mensagem):
        if discord:
            httpx.post(url, json={"content": pedaco}, timeout=10.0)
        else:
            httpx.post(url, content=pedaco.encode("utf-8"), timeout=10.0)


# Qual a loja que este processo serve. Preenchido uma vez pelo
# carregar_config() e lido por todas as linhas de log a seguir.
#
# É estado de módulo, e isso é uma escolha com prazo. Hoje um processo serve
# uma loja e mais nenhuma -- é o desenho inteiro do template, e o
# _confirmar_dono() existe para o garantir -- por isso a alternativa era
# acrescentar `loja=` a 27 chamadas e contar com que ninguém se esquecesse na
# 28ª. No dia em que um processo servir várias lojas, o parâmetro por chamada
# já existe (ver abaixo) e é ele que passa a valer; esta variável passa a ser
# a omissão de quem não o passa.
_LOJA = ""


def definir_loja(nome: str) -> None:
    """Diz a que loja pertencem as linhas de log deste processo."""
    global _LOJA
    _LOJA = nome


def log(evento: str, **campos: object) -> None:
    """Uma linha por acontecimento, para o journal.

    A loja vai primeiro e sempre, quando é conhecida. Sem ela, dois
    assistentes no mesmo servidor escrevem para o mesmo journal linhas
    indistinguíveis -- e nenhuma pergunta de frota ("que lojas falharam
    ontem?") tem resposta. Retrofitar isto depois obrigava a tocar em todas
    as chamadas, que é a razão de vir agora e não quando fizer falta.

    Uma chamada pode passar `loja=` e sobrepor-se ao valor do processo: é o
    que um processo que sirva várias lojas terá de fazer, por mensagem.
    """
    loja = campos.pop("loja", None) or _LOJA
    if loja:
        campos = {"loja": loja, **campos}
    extra = " ".join(f"{k}={v}" for k, v in campos.items())
    print(f"{agora()} | {evento} | {extra}".rstrip(" |"), flush=True)


# ─────────────────────────────────────────────────────────────────────────────
# Texto: o corpo do Outlook chega em HTML e com a conversa inteira colada
# ─────────────────────────────────────────────────────────────────────────────

_BLOCOS = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "blockquote"}
_FORA = {"script", "style", "head", "title"}


class _Texto(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out = StringIO()
        self._mudo = 0

    def handle_starttag(self, tag: str, attrs: object) -> None:
        if tag in _FORA:
            self._mudo += 1
        elif tag in _BLOCOS:
            self.out.write("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _FORA and self._mudo:
            self._mudo -= 1
        elif tag in _BLOCOS:
            self.out.write("\n")

    def handle_data(self, data: str) -> None:
        if not self._mudo:
            self.out.write(data)


def para_texto(conteudo: str) -> str:
    """Achata o corpo de um email para texto simples."""
    if not conteudo:
        return ""
    if "<" in conteudo and ">" in conteudo:
        p = _Texto()
        try:
            p.feed(conteudo)
            p.close()
            conteudo = p.out.getvalue()
        except Exception:
            conteudo = html.unescape(re.sub(r"<[^>]+>", " ", conteudo))
    conteudo = conteudo.replace("\xa0", " ").replace("\r\n", "\n").replace("\r", "\n")
    conteudo = re.sub(r"[ \t]+$", "", conteudo, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", conteudo).strip()


_CITACAO = (
    re.compile(r"^-{2,}\s*(mensagem original|original message)\s*-{2,}", re.I | re.M),
    re.compile(r"^_{5,}\s*$", re.M),
    re.compile(r"^\s*(de|from)\s*:.*\n\s*(enviad[ao]|sent)\s*:", re.I | re.M),
    # Outlook: "Em 5 de agosto, Loja escreveu:" -- a linha começa por em/on.
    re.compile(r"^\s*(em|on)\b.{0,120}\b(escreveu|wrote)\s*:\s*$", re.I | re.M),
    # Gmail: "Loja <info@loja.pt> escreveu em 10/08/2026 às 19:30:" -- o nome
    # vem primeiro, "escreveu"/"wrote" está no meio da linha. Sem esta regra a
    # citação inteira do Gmail passava, incluindo respostas anteriores da
    # própria loja -- foi assim que apareceu, numa reclamação real de cliente.
    re.compile(r"^.{0,120}<[^<>\s]+@[^<>\s]+>.{0,40}(escreveu|wrote)\b", re.I | re.M),
    # O bodyPreview do Graph vem achatado numa linha só e sem o <email>, por
    # isso nenhum dos padrões acima pega. O que sobra de distintivo é
    # "escreveu em qui., 6/08/2026" -- verbo, preposição, dia da semana
    # abreviado e data. Corta-se no verbo e deixa-se o nome que vem antes: não
    # há forma segura de distinguir "Lara Gonçalves escreveu" de "Por mim tudo
    # bem A Loja escreveu", e comer palavras da mensagem do cliente é pior do
    # que deixar duas palavras de lixo.
    re.compile(r"\b(escreveu|wrote)\s+(em|on)\s+\w{2,4}\.?,?\s*\d", re.I),
)


def cortar_citacao(texto: str) -> str:
    """Deita fora a conversa citada por baixo de uma resposta.

    A citação costuma ser mais longa do que a mensagem nova e não acrescenta
    nada — a pergunta do cliente está no topo. É a maior poupança de tokens da
    passagem toda.
    """
    if not texto:
        return ""
    corte = len(texto)
    for marcador in _CITACAO:
        m = marcador.search(texto)
        if m and m.start() < corte:
            corte = m.start()
    linhas = texto[:corte].split("\n")
    while linhas and linhas[-1].lstrip().startswith(">"):
        linhas.pop()
    return "\n".join(linhas).strip() or texto.strip()


def sem_lixo_apos_assinatura(texto: str, assinatura: str) -> str:
    """Corta texto colado sem espaço a seguir à assinatura de fecho.

    Visto em produção (18/08/2026, primeira instalação): o modelo gerou uma
    vez a assinatura com lixo colado — "<assinatura>ascamentoaao_confirmar" em
    vez de só a assinatura. É um glitch raro de geração, não um bug de
    substituição de código (a assinatura já vai
    literal no prompt, nunca é substituída depois de o modelo responder). É
    só uma rede de segurança: procura a última ocorrência da assinatura e
    corta tudo o que vier a seguir, quando não é só espaço em branco.
    """
    if not texto or not assinatura:
        return texto
    pos = texto.rfind(assinatura)
    if pos == -1:
        return texto
    fim = pos + len(assinatura)
    return texto[:fim] if texto[fim:].strip() else texto


def para_html(texto: str) -> str:
    """Converte o texto do modelo em HTML seguro.

    O modelo devolve texto simples e o HTML é construído aqui. É deliberado: o
    corpo da resposta deriva de um email não confiável, e escapar texto é uma
    linha, enquanto sanitizar HTML de terceiros são cinquenta e nunca fica
    fechado. Uma resposta de apoio de duas a quatro frases não precisa de mais.
    """
    paragrafos = [p.strip() for p in re.split(r"\n\s*\n", texto.strip()) if p.strip()]
    return "".join(
        "<p>" + html.escape(p, quote=False).replace("\n", "<br>") + "</p>"
        for p in paragrafos
    )
