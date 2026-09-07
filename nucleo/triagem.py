"""Triagem determinística — o que nunca chega a custar uma chamada ao modelo.

Camada 2. É a camada mais barata do sistema e a que mais poupa: um email
que não passa daqui não gasta um único token.

Os formulários web são a parte específica de cada loja. Hoje são dois, com
duas formas diferentes de corpo (rotulado e campo-valor), e é por isso que
os *dados* saem para a configuração mas o *código* de cada forma fica aqui.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

from nucleo.texto import cortar_citacao, para_texto

if TYPE_CHECKING:
    from nucleo.config import Config

# ─────────────────────────────────────────────────────────────────────────────
# Triagem determinística — o que nunca chega a custar uma chamada ao modelo
# ─────────────────────────────────────────────────────────────────────────────

_ROBOS = (
    "noreply", "no-reply", "no_reply", "donotreply", "do-not-reply", "notifications",
    "notification", "mailer-daemon", "mailerdaemon", "postmaster", "bounce", "bounces",
    "automated", "newsletter",
)
_CAB_MASSA = (
    "list-unsubscribe", "list-id", "x-auto-response-suppress", "x-campaign-id",
    "feedback-id",
)
_PRECEDENCE = {"bulk", "list", "junk", "auto_reply"}

DOMINIOS_BASE = (
    "shopify.com", "stripe.com", "paypal.com", "mailchimp.com", "sendgrid.net",
    "klaviyo.com", "facebookmail.com", "google.com", "linkedin.com", "ctt.pt",
    "dhl.com", "ups.com", "dpd.com",
)

# O formulário de contacto do site reencaminha por mailer@shopify.com — um
# cliente real disfarçado de notificação da plataforma. Sem esta exceção, o
# bloqueio de shopify.com acima apaga essas mensagens por completo (visto ao
# vivo na caixa: 3 casos reais num só dia, incluindo um cliente a queixar-se
# de já não ter tido resposta). O replyTo do Shopify já aponta para o email
# real do cliente, por isso um rascunho normal chega à pessoa certa.
#
# O assunto vem às vezes em inglês ("New customer message on..."), não só em
# português -- 4 casos reais descartados como "dominio-bloqueado:shopify.com"
# entre 29/08 e 01/09/2026, todos por o assunto não bater com o padrão só em
# português. É o que o lojista via como "às vezes o assistente não responde
# ao formulário do site". Ficou por confirmar o formato exato do CORPO destas
# mensagens em inglês (os filtros do Graph nesta caixa não devolveram um
# exemplo real) -- ver a nota em desembrulhar_formulario_contacto().
_PADRAO_FORMULARIO_CONTACTO = re.compile(
    r"^(nova mensagem de cliente|new customer message)\b", re.I
)


def eh_formulario_contacto(msg: dict) -> bool:
    local, _, dominio = msg["de"].partition("@")
    return (
        local == "mailer" and dominio == "shopify.com"
        and bool(_PADRAO_FORMULARIO_CONTACTO.match(msg["assunto"]))
    )


# O formulário de devolução do site (quando a base de conhecimento da loja o
# indica como o passo padrão para iniciar uma devolução) reencaminha por
# noreply@formspree.io -- um pedido de devolução real disfarçado de
# notificação automática. Sem esta exceção, "noreply" apanha-o em _ROBOS e
# o Formspree ainda carimba list-unsubscribe por cima (ver
# triar_cabecalhos()); as duas juntas descartavam toda e qualquer submissão
# deste formulário desde sempre (visto em produção, 22/08/2026). O Reply-To
# do Formspree já aponta para o email real do cliente, tal como o do
# Shopify, por isso um rascunho normal chega à pessoa certa.
_PADRAO_FORMULARIO_DEVOLUCAO = re.compile(r"^new (form )?submission (on|from)\b", re.I)


def eh_formulario_devolucao(msg: dict) -> bool:
    local, _, dominio = msg["de"].partition("@")
    return (
        local == "noreply" and dominio == "formspree.io"
        and bool(_PADRAO_FORMULARIO_DEVOLUCAO.match(msg["assunto"]))
    )


_CAMPOS_FORMULARIO_DEVOLUCAO = (
    ("telefone", "Telefone"),
    ("produto", "Produto"),
    ("motivo_principal", "Motivo principal"),
    ("onde_erro", "Onde ocorreu o problema"),
    ("descricao", "Descrição"),
    ("detalhe_motivo", "Detalhe"),
)


def desembrulhar_formulario_devolucao(msg: dict) -> bool:
    """Troca remetente/nome/corpo pelos dados reais de uma submissão do
    formulário de devolução do site, que o Formspree reencaminha como
    noreply@formspree.io.

    O corpo chega como uma lista plana de "campo\\nvalor" por cada campo do
    formulário (numero_pedido, email, nome, telefone, produto,
    motivo_principal, onde_erro, descricao, detalhe_motivo, foto_N com o
    nome do ficheiro) -- separados por linha em branco. Refaz-se num texto
    corrido, na ordem em que interessa ao modelo, não na ordem em que o
    Formspree os reencaminha. As fotos em si chegam como anexos normais do
    email, já apanhadas por processar_imagens() -- os campos "foto_N" aqui
    são só o nome do ficheiro, sem uso.
    """
    campos: dict[str, str] = {}
    for bloco in msg["corpo"].split("\n\n"):
        chave, _, valor = bloco.strip().partition("\n")
        if chave.strip() and valor.strip():
            campos[chave.strip().lower()] = valor.strip()
    email = campos.get("email", "")
    if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", email):
        return False
    linhas = []
    if campos.get("numero_pedido"):
        linhas.append(f"Número do pedido: {campos['numero_pedido']}")
    for chave, rotulo in _CAMPOS_FORMULARIO_DEVOLUCAO:
        if campos.get(chave):
            linhas.append(f"{rotulo}: {campos[chave]}")
    if not linhas:
        return False
    msg["de"] = email
    if campos.get("nome"):
        msg["nome"] = campos["nome"]
    msg["corpo"] = "\n".join(linhas)
    return True


def desembrulhar_formularios(msg: dict) -> tuple[bool, bool, str | None]:
    """Reconhece e desembrulha um email vindo de um formulário do site --
    contacto (via Shopify) ou devolução (via Formspree) -- mutando `msg` no
    lugar quando reconhece. Só faz sentido chamar depois de graph.detalhe(),
    porque os dois formulários só se confirmam com o corpo em mãos.

    Devolve (veio_do_formulario_contacto, veio_do_formulario_devolucao, motivo).
    Os dois primeiros vêm calculados a partir do remetente ANTES de o
    desembrulhar substituir msg["de"] pelo email real do cliente -- é o que
    triar_cabecalhos() precisa para aplicar as exceções de feedback-id e
    list-unsubscribe (ver a docstring de triar_cabecalhos()). `motivo` só vem
    preenchido quando o remetente tinha a cara de um formulário mas o corpo
    não bateu certo: aí os dois flags voltam a False, porque a mensagem já vai
    ser descartada antes de chegar a triar_cabecalhos().
    """
    veio_do_formulario_contacto = msg["de"] == "mailer@shopify.com"
    if veio_do_formulario_contacto and not desembrulhar_formulario_contacto(msg):
        return False, False, "formulario-contacto-nao-reconhecido"
    veio_do_formulario_devolucao = eh_formulario_devolucao(msg)
    if veio_do_formulario_devolucao and not desembrulhar_formulario_devolucao(msg):
        return False, False, "formulario-devolucao-nao-reconhecido"
    return veio_do_formulario_contacto, veio_do_formulario_devolucao, None


def carregar_blocklist(caminho: Path) -> frozenset[str]:
    dominios = set(DOMINIOS_BASE)
    if caminho.exists():
        for linha in caminho.read_text(encoding="utf-8").splitlines():
            entrada = linha.split("#", 1)[0].strip().lower().lstrip("@")
            if entrada:
                dominios.add(entrada)
    return frozenset(dominios)


def triar(msg: dict, cfg: Config, bloqueados: frozenset[str]) -> str | None:
    """Devolve o motivo para descartar, ou None se merece uma chamada ao modelo."""
    if cfg.cat_rascunho in msg["categorias"] or cfg.cat_humano in msg["categorias"]:
        return "ja-processado"

    remetente = msg["de"]
    if not remetente:
        return "sem-remetente"
    if remetente == cfg.mailbox:
        return "a-propria-caixa"
    # Anti-ciclo: um email do nosso domínio é um colega, um reencaminhamento ou
    # o nosso próprio rascunho a voltar. Nunca é um cliente.
    dominio = remetente.partition("@")[2]
    if dominio == cfg.dominio:
        return "dominio-proprio"

    local = remetente.partition("@")[0]
    for padrao in _ROBOS:
        # Exceção: o formulário de devolução do site é reencaminhado pelo
        # Formspree como noreply@formspree.io -- teria "noreply" apanhado
        # aqui sem nunca ter sido de facto ruído. desembrulhar_formulario_
        # devolucao() confirma a sério depois de ir buscar o corpo.
        if padrao in local and not eh_formulario_devolucao(msg):
            return f"remetente-automatico:{padrao}"

    if dominio in bloqueados or any(dominio.endswith("." + b) for b in bloqueados):
        # Exceção: o formulário de contacto da loja parece ruído do Shopify
        # (mailer@shopify.com) mas não é. desembrulhar_formulario_contacto()
        # confirma a sério depois de ir buscar o corpo; aqui só se evita
        # bloquear às cegas quem tem cara de ser isto.
        if not eh_formulario_contacto(msg):
            return f"dominio-bloqueado:{dominio}"

    destinatarios = msg["para"] + msg["cc"]
    if destinatarios and cfg.mailbox not in destinatarios:
        return "nao-endereçado"
    return None


def triar_cabecalhos(msg: dict, veio_do_formulario_contacto: bool = False,
                      veio_do_formulario_devolucao: bool = False) -> str | None:
    """Regras que só se podem aplicar depois de ir buscar o detalhe.

    Os dois `veio_do_formulario_*` têm de vir do chamador, calculados *antes*
    de desembrulhar_formulario_contacto()/desembrulhar_formulario_devolucao()
    substituírem msg["de"] pelo email real do cliente -- a esta altura msg já
    não tem "mailer@shopify.com" nem "noreply@formspree.io" para se poder
    detetar aqui dentro.
    """
    cabecalhos = {k.lower(): v for k, v in msg["cabecalhos"]}
    for nome in _CAB_MASSA:
        # feedback-id: a Shopify carimba este cabeçalho em todo o correio que
        # reencaminha, incluindo o formulário de contacto -- aqui não é sinal
        # de bulk mail, é só a plataforma. Sem esta exceção, um cliente real
        # do formulário era descartado em silêncio, sem sequer ficar marcado
        # para revisão humana (visto em produção, 20/08/2026). As outras
        # marcas de bulk mail continuam a aplicar-se ao formulário na mesma:
        # só esta é conhecida por dar falso positivo.
        if nome == "feedback-id" and veio_do_formulario_contacto:
            continue
        # list-unsubscribe: o Formspree carimba isto em tudo o que envia,
        # incluindo as submissões do formulário de devolução do site -- que
        # são pedidos de devolução reais, não bulk mail (visto em produção,
        # 22/08/2026: todas as submissões deste formulário, o passo padrão
        # da própria knowledge base para iniciar uma devolução, estavam a
        # ser descartadas desde sempre).
        if nome == "list-unsubscribe" and veio_do_formulario_devolucao:
            continue
        if nome in cabecalhos:
            return f"cabecalho-massa:{nome}"
    if cabecalhos.get("precedence", "").strip().lower() in _PRECEDENCE:
        return "precedence-massa"
    if re.match(r"^\s*auto-", cabecalhos.get("auto-submitted", ""), re.I):
        return "auto-submitted"
    if not msg["corpo"].strip():
        return "corpo-vazio"
    return None


def desembrulhar_formulario_contacto(msg: dict) -> bool:
    """Troca remetente/nome/corpo pelos dados reais de um envio do formulário
    de contacto da loja, que o Shopify reencaminha como mailer@shopify.com.

    Só é chamada depois de triar() já ter deixado passar por
    _PADRAO_FORMULARIO_CONTACTO (ver ali) — aqui confirma-se a sério, com o
    corpo em mãos, e devolve-se False se o formato não bater certo. Nunca se
    finge que se percebeu algo que pode não ser isto: passar um
    "mailer@shopify.com" sem corrigir seria pior do que tê-lo bloqueado.

    Aceita "E-mail:"/"Corpo:" (visto em produção) e "Email:"/"Message:" (a
    tentativa razoável para a versão inglesa do mesmo formulário -- ainda por
    confirmar contra um caso real, ver a nota em _PADRAO_FORMULARIO_CONTACTO).
    Se nenhum dos dois bater, devolve-se False como sempre: continua a ser
    preferível descartar a inventar um corpo que pode estar errado.
    """
    corpo = msg["corpo"]
    if "formulário de contacto" not in corpo.lower() and "contact form" not in corpo.lower():
        return False
    m_email = re.search(r"E-?mail:\s*([^\s@]+@[^\s@]+\.[^\s@]+)", corpo, re.I)
    # O formulário tem um campo "Website" opcional a seguir ao corpo (visto
    # sempre vazio nos casos reais) — corta-se aqui para não ficar pendurado
    # no fim do texto que vai para o modelo.
    m_corpo = re.search(r"(?:Corpo|Message):\s*(.+?)(?:\n\s*Website:|\Z)", corpo, re.I | re.S)
    if not m_email or not m_corpo or not m_corpo.group(1).strip():
        return False
    m_nome = re.search(r"Name:\s*(.+)", corpo, re.I)
    msg["de"] = m_email.group(1).strip().lower()
    if m_nome:
        msg["nome"] = m_nome.group(1).strip()
    msg["corpo"] = m_corpo.group(1).strip()
    return True
