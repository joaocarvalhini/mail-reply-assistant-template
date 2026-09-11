"""Responder e confirmar a ficha pela linha de comandos, sem editar JSON.

Porque existe
-------------
A ficha tem perto de cento e cinquenta campos e o onboarding preenche só uma
parte. O resto era preenchido a editar `estado/<loja>/ficha.json` à mão — e um
JSON editado à mão aceita qualquer coisa: chaves com gralhas, uma escolha fora
da lista, texto onde devia estar um número, um «Não» com maiúscula e acento
que a condição seguinte já não casa. Cada um desses erros era descoberto
tarde, ou nunca.

O que este módulo faz é dar à ficha a mesma porta de entrada que o formulário
tem: a tabela de campos valida a chave, o tipo e as escolhas; a condição de
cada campo decide se a pergunta está aberta; e a proveniência fica registada
como em qualquer outra resposta.

A separação que não se mistura
------------------------------
Transcrever **indica**; confirmar **confirma**. São dois gestos com nomes e
responsabilidades diferentes, e nenhum faz o trabalho do outro:

    transcrever()   grava o valor como indicado, nunca como confirmado
    confirmar()     não toca no valor: regista quem reviu, e quando
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from admissao import validacao
from admissao.campos import POR_CHAVE, SIM_NAO, Campo
from admissao.ficha import Ficha


class ErroTranscricao(ValueError):
    """Um valor lido da linha de comandos que não serve para o campo."""


# Numa lista, a vírgula é ambígua — há respostas legítimas com vírgulas dentro
# («trocas, devoluções e cancelamentos»). Separa-se por «;» ou por linhas, que
# é como a ficha-exemplo e o relatório de lacunas já as apresentam.
_SEPARADOR_DE_LISTA = re.compile(r"[;\n]+")


def canonizar(campo: Campo, texto: str) -> object:
    """O valor da ficha a partir do que a pessoa escreveu.

    Escolhas, sim/não e números têm forma canónica na ficha: a escolha exata da
    tabela, «sim»/«nao» minúsculos e sem acento, o inteiro sem «,00». Guardar a
    forma que a pessoa escreveu («Você», «NAO») fechava portas de condição sem
    erro nenhum à vista — a pior falha que esta tabela pode ter.
    """
    bruto = texto.strip()
    if not bruto:
        raise ErroTranscricao("resposta vazia não é resposta")
    if campo.tipo == "lista":
        partes = [p.strip() for p in _SEPARADOR_DE_LISTA.split(bruto) if p.strip()]
        if not partes:
            raise ErroTranscricao("resposta vazia não é resposta")
        return partes
    if campo.tipo in ("inteiro", "moeda"):
        limpo = bruto.replace("€", "").replace("EUR", "").replace(",", ".").strip()
        try:
            numero = float(limpo)
        except ValueError:
            raise ErroTranscricao(f"esperava um número, veio «{bruto}»") from None
        return int(numero) if numero == int(numero) else numero
    if campo.tipo in ("escolha", "escala") and campo.escolhas:
        for escolha in campo.escolhas:
            if bruto.lower() == escolha.lower():
                return escolha
        raise ErroTranscricao(
            f"«{bruto}» não é uma das opções: " + " · ".join(campo.escolhas))
    if campo.tipo == "sim_nao":
        sem_acentos = unicodedata.normalize("NFKD", bruto.lower())
        sem_acentos = "".join(c for c in sem_acentos if not unicodedata.combining(c))
        if sem_acentos not in SIM_NAO:
            raise ErroTranscricao(f"esperava sim ou não, veio «{bruto}»")
        return sem_acentos
    if campo.tipo == "email":
        return bruto.lower()
    return bruto


@dataclass(frozen=True)
class Evento:
    """O que aconteceu a um campo: novo, atualizado, inalterado ou recusado."""

    chave: str
    resultado: str
    detalhe: str = ""


def _recusado_se_fechado(campo: Campo, f: Ficha) -> str:
    """A razão pela qual a pergunta não pode ser respondida agora, ou ""."""
    if campo.condicao is not None and not campo.condicao.ativa(f.utilizaveis()):
        return "a pergunta está fechada: " + campo.condicao.para_tally()
    return ""


def transcrever(f: Ficha, pares: list[tuple[str, str]], *,
                por: str = "", fonte: str = "transcricao",
                referencia: str = "", hoje: str = "") -> list[Evento]:
    """Aplica respostas à ficha, uma a uma, e conta o que fez.

    Cada par vê a ficha já com os anteriores: responder à porta de uma condição
    abre a pergunta seguinte no mesmo comando. Nada é confirmado aqui — quem
    transcreve indica; confirmar é outro gesto, com outro nome.
    """
    eventos: list[Evento] = []
    for chave, texto in pares:
        campo = POR_CHAVE.get(chave)
        if campo is None:
            eventos.append(Evento(chave, "recusado", "não existe na tabela de campos"))
            continue
        if campo.derivado:
            eventos.append(Evento(chave, "recusado",
                                  "é calculado de outros campos; não se responde"))
            continue
        fechado = _recusado_se_fechado(campo, f)
        if fechado:
            eventos.append(Evento(chave, "recusado", fechado))
            continue
        try:
            valor = canonizar(campo, texto)
        except ErroTranscricao as erro:
            eventos.append(Evento(chave, "recusado", str(erro)))
            continue
        erro = validacao.erro_de_resposta(campo, valor)
        if erro:
            eventos.append(Evento(chave, "recusado", erro))
            continue
        antes = f.estado(chave)
        if antes in ("indicado", "confirmado") and f.bruto(chave) == valor:
            eventos.append(Evento(chave, "inalterado"))
            continue
        detalhe = ""
        if antes == "confirmado":
            detalhe = ("estava confirmado; o valor novo volta a indicado "
                       "até ser confirmado outra vez")
        elif antes == "nao_aplicavel":
            detalhe = "estava marcado não aplicável; a resposta nova tira-o daí"
        f.responder(chave, valor, estado="indicado", fonte=fonte,
                    referencia=referencia, por=por, em=hoje)
        eventos.append(Evento(
            chave, "novo" if antes == "desconhecido" else "atualizado", detalhe))
    return eventos


def marcar_nao_aplicavel(f: Ficha, chaves: list[str], *,
                         por: str = "", fonte: str = "transcricao",
                         hoje: str = "") -> list[Evento]:
    """Marca campos como não aplicáveis — «nesta loja não se fazem trocas».

    A mesma porta de sempre: o campo existe e não é derivado. Um valor que lá
    estivesse é substituído pela marca; o antes e o depois ficam no histórico.
    """
    eventos: list[Evento] = []
    for chave in chaves:
        campo = POR_CHAVE.get(chave)
        if campo is None:
            eventos.append(Evento(chave, "recusado", "não existe na tabela de campos"))
            continue
        if campo.derivado:
            eventos.append(Evento(chave, "recusado",
                                  "é calculado de outros campos; não se marca"))
            continue
        antes = f.estado(chave)
        if antes == "nao_aplicavel":
            eventos.append(Evento(chave, "inalterado"))
            continue
        detalhe = ""
        if antes == "confirmado":
            detalhe = "estava confirmado; a marca substitui o valor confirmado"
        f.responder(chave, None, estado="nao_aplicavel", fonte=fonte, por=por, em=hoje)
        eventos.append(Evento(
            chave, "novo" if antes == "desconhecido" else "atualizado", detalhe))
    return eventos


@dataclass(frozen=True)
class EventoConfirmacao:
    """confirmado, ja_confirmado ou recusado — com a razão da recusa."""

    chave: str
    resultado: str
    detalhe: str = ""


def confirmar(f: Ficha, chaves: list[str], *, por: str,
              em: str) -> list[EventoConfirmacao]:
    """Passa campos indicados a confirmados. Nunca inventa nem muda valores.

    Confirmar é um gesto sobre o valor que já lá está: «revi isto e respondo
    por ele», com nome e data. Um campo sem valor não se confirma; um valor
    inválido corrige-se primeiro, pelo --transcrever.
    """
    resultados = validacao.avaliar(f)
    eventos: list[EventoConfirmacao] = []
    for chave in chaves:
        campo = POR_CHAVE.get(chave)
        if campo is None:
            eventos.append(EventoConfirmacao(
                chave, "recusado", "não existe na tabela de campos"))
            continue
        if campo.derivado:
            eventos.append(EventoConfirmacao(
                chave, "recusado", "é calculado de outros campos; não se confirma"))
            continue
        estado = f.estado(chave)
        if estado == "confirmado":
            # Repetir uma confirmação não a muda: quem confirmou primeiro e
            # quando é que fica. Um rerun não é uma revisão nova.
            eventos.append(EventoConfirmacao(chave, "ja_confirmado"))
            continue
        if estado == "desconhecido":
            eventos.append(EventoConfirmacao(
                chave, "recusado", "sem valor — confirmar não inventa respostas"))
            continue
        if estado == "nao_aplicavel":
            eventos.append(EventoConfirmacao(
                chave, "recusado",
                "está marcado não aplicável; se afinal se aplica, responda-lhe"))
            continue
        resultado = resultados.get(chave)
        if resultado is not None and resultado.estado != "ok":
            eventos.append(EventoConfirmacao(chave, "recusado", resultado.mensagem))
            continue
        envelope = f.campos[chave]
        f.responder(
            chave, envelope["valor"], estado="confirmado", por=por, em=em,
            fonte=str(envelope.get("fonte", "")),
            referencia=str(envelope.get("referencia", "")),
        )
        eventos.append(EventoConfirmacao(chave, "confirmado"))
    return eventos
