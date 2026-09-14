"""A ponte do onboarding do website para a ficha de admissão.

O formulário pós-venda do site termina num ficheiro JSON descarregado pelo
próprio cliente — `{contrato: 2, respostas: {"onb.*": ...}}`. Até aqui esse
ficheiro era transcrito à mão para a ficha; este módulo é a ponte que elimina
a transcrição:

    onboarding.json → validar o contrato → mapear onb.* → plano → ficha

O contrato canónico é `website/content/onboarding.json` — o mesmo ficheiro
que o website serve. Não há terceiro contrato: o teste de paridade compara o
MAPA abaixo com esse JSON, e um campo `onb.*` novo sem entrada no MAPA falha
os testes.

O que este módulo **não** faz
-----------------------------
Não escreve em `lojas/` — a geração da loja continua humana, pelo pipeline de
sempre (`--gerar`). Não lê o `.env` nem importa o `assistente`. Não infere:
um valor sem correspondência segura na tabela de campos é reportado como
SEM DESTINO, nunca mapeado por palpite. E não deixa entrar segredos: o
formulário não os pede, e uma chave fora do contrato — `ANTHROPIC_API_KEY`
incluída — faz recusar o ficheiro inteiro antes de qualquer escrita.

Rerun
-----
Aplicar um import sobre uma ficha existente obedece a três regras, na ordem:
`confirmado` por uma pessoa nunca é sobrescrito (fica no relatório como
ignorado); `indicado` — por exemplo de um import anterior — é atualizado
pela nova submissão e continua `indicado`; o que está desconhecido é
preenchido. Correr duas vezes o mesmo ficheiro não muda byte nenhum.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from admissao import validacao
from admissao.campos import pasta_a_partir_do_nome
from admissao.ficha import Ficha, de_ficheiro
from nucleo.config import ESTADO, confirmar_slug

# O contrato canónico, tal como o website o serve. Relativo à raiz do
# repositório, como tudo o resto nesta ferramenta.
CONTRATO = Path("website/content/onboarding.json")


class ErroOnboarding(ValueError):
    """O ficheiro não é um onboarding válido. Nada foi escrito."""


# ─────────────────────────────────────────────────────────────────────────────
# O MAPA — todo o onb.* tem aqui a sua sentença
# ─────────────────────────────────────────────────────────────────────────────
#
# Três categorias, e nunca uma quarta:
#
#   direto        o valor entra na(s) ficha(s) tal como vem;
#   transformado  entra depois de uma função explícita abaixo;
#   sem_destino   ninguém o inventa: é reportado com a razão, e fica para a
#                 equipa ou para a segunda volta.
#
# `consumido_por` marca o campo cujo valor entra na ficha pela transformação
# de outro (onb.idiomas_outro entra em qual.idiomas via onb.idiomas) — sem
# isto o mesmo valor era escrito duas vezes.


@dataclass(frozen=True)
class Entrada:
    categoria: str  # "direto" | "transformado" | "sem_destino"
    destinos: tuple[str, ...] = ()
    nota: str = ""
    consumido_por: str = ""


MAPA: dict[str, Entrada] = {
    # Bloco A — a loja
    "onb.nome_loja": Entrada("direto", ("neg.nome_comercial", "qual.nome_loja")),
    "onb.website": Entrada("direto", ("qual.website",)),
    "onb.mercado": Entrada(
        "sem_destino",
        nota="a tabela de admissão não regista mercado; fica neste relatório "
             "para a equipa, e não na ficha",
    ),
    "onb.idiomas": Entrada("transformado", ("qual.idiomas",)),
    "onb.idiomas_outro": Entrada(
        "transformado", ("qual.idiomas",), consumido_por="onb.idiomas"),
    "onb.contacto_nome": Entrada("direto", ("neg.responsavel",)),
    "onb.contacto_email": Entrada("direto", ("neg.email_responsavel",)),
    # Bloco B — operação e email
    "onb.caixa_apoio": Entrada("direto", ("qual.caixa_apoio",)),
    "onb.fornecedor_email": Entrada("transformado", ("qual.fornecedor_email",)),
    "onb.fornecedor_email_outro": Entrada("direto", ("qual.outro_fornecedor",)),
    "onb.plataforma": Entrada("direto", ("qual.plataforma",)),
    "onb.plataforma_outra": Entrada(
        "sem_destino",
        nota="a tabela não tem campo para a plataforma em texto livre "
             "(qual.plataforma chega a «Outra»); a equipa regista-a na "
             "avaliação técnica",
    ),
    "onb.shopify_dominio": Entrada("direto", ("tec.shopify_dominio",)),
    # Bloco C — como responder
    "onb.voz_saudacao": Entrada("direto", ("voz.saudacao",)),
    "onb.voz_assinatura": Entrada("direto", ("voz.assinatura",)),
    "onb.voz_tratamento": Entrada("transformado", ("voz.tratamento",)),
    "onb.voz_tom": Entrada(
        "sem_destino",
        nota="o tom interno são três eixos de 1 a 5 (voz.eixo_*); nenhuma "
             "correspondência de «Direto/Equilibrado/Caloroso» para números é "
             "segura — afina-se na revisão, com a equipa",
    ),
    "onb.voz_evitar": Entrada("transformado", ("voz.proibidas",)),
    # Bloco D — quando intervir uma pessoa
    "onb.esc_limiar_eur": Entrada("direto", ("esc.limiar_urgencia_eur",)),
    "onb.esc_temas_extra": Entrada("transformado", ("esc.temas_sempre_humano",)),
    "onb.esc_email": Entrada("direto", ("esc.quem_recebe",)),
    "onb.esc_nunca_prometer": Entrada("transformado", ("proib.nunca_prometer",)),
    # Bloco E — políticas essenciais
    "onb.pol_entrega": Entrada("direto", ("envio.prazo_continente",)),
    "onb.pol_portes": Entrada("direto", ("envio.custo_portes",)),
    "onb.pol_devolucao_dias": Entrada("transformado", ("dev.prazo_dias",)),
    "onb.pol_devolucao_portes": Entrada(
        "transformado",
        ("dev.portes_desistencia", "dev.portes_danificado",
         "dev.portes_artigo_errado", "dev.portes_erro_loja"),
    ),
    "onb.pol_reembolso": Entrada(
        "sem_destino",
        nota="o reembolso na ficha é tipado (reemb.prazo_dias_uteis, "
             "reemb.meio); texto livre não se reparte por palpite — fica "
             "para a segunda volta",
    ),
    "onb.pol_garantia": Entrada(
        "sem_destino",
        nota="a garantia na ficha é tipada (gar.duracao_meses, gar.cobre, "
             "gar.como_acionar, ...); texto livre não se reparte por "
             "palpite — fica para a segunda volta",
    ),
    # Bloco F — fontes e materiais
    "onb.font_url_politicas": Entrada(
        # A pergunta cobre os três: "políticas da loja (envios, devoluções,
        # termos)". O mesmo URL serve os três campos.
        "direto", ("font.url_envio", "font.url_devolucoes", "font.url_termos")),
    "onb.font_url_faq": Entrada("direto", ("font.url_faq",)),
    "onb.font_materiais": Entrada("direto", ("font.documentos",)),
}

# Os únicos valores que o import preenche sem virem do cliente. São decisões
# da operação deste serviço, e a proveniência diz isso mesmo — nunca são
# marcados como resposta do cliente.
DA_EQUIPA: dict[str, str] = {
    "corr.categoria_rascunho": "IA-Rascunhado",
    "corr.categoria_humano": "Precisa de humano",
}

# esc.frequencia_urgente NÃO está aqui, de propósito: ninguém a sabe antes de
# a loja operar. Fica em falta, com a nota no relatório, até ser calibrada
# com o histórico/operação da loja ou decidida por revisão humana.
NOTA_FREQUENCIA_URGENTE = (
    "não vem do onboarding nem é inventado — calibra-se com o histórico e a "
    "operação da loja, ou por revisão humana"
)

# Os adaptadores que existem a sério (correio/__init__.py, comercio/__init__.py
# — os dublês "falso"/"falsa" não contam). Outra escolha não bloqueia o
# import: fica registada na ficha e é reportada como SEM ADAPTADOR, e nenhum
# fragmento de configuração executável é emitido como se o adaptador existisse.
CORREIO_COM_ADAPTADOR = "Microsoft 365 / Outlook"
COMERCIO_COM_ADAPTADOR = "Shopify"


# ─────────────────────────────────────────────────────────────────────────────
# Leitura e validação do payload, contra o contrato canónico
# ─────────────────────────────────────────────────────────────────────────────

def carregar_contrato(caminho: Path = CONTRATO) -> dict:
    """O contrato canónico. É o ficheiro do website — não há outro."""
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ErroOnboarding(f"não encontrei o contrato canónico em {caminho}") from None
    except json.JSONDecodeError as erro:
        raise ErroOnboarding(f"o contrato canónico {caminho} não é JSON válido: {erro}") from None
    if not isinstance(dados, dict) or not isinstance(dados.get("blocos"), list):
        raise ErroOnboarding(f"o contrato canónico {caminho} não tem «blocos»")
    return dados


def campos_do(contrato: dict) -> list[dict]:
    """Os campos do contrato, pela ordem em que o formulário os mostra."""
    return [campo for bloco in contrato["blocos"] for campo in bloco.get("campos", [])]


# A gramática partilhada com services/validar-respostas.js: um número como uma
# pessoa o escreve no formulário — € opcional antes ou depois, vírgula ou ponto
# decimal. float()/Number() sozinhos aceitariam "0x10", "1e5", "inf" e "nan";
# nada disso é uma resposta do formulário, e "inf"/"nan" faziam o int() abaixo
# explodir com OverflowError/ValueError fora do ErroOnboarding.
_NUMERO_FORMATO = re.compile(r"-?[0-9]+([.,][0-9]*)?|-?[.,][0-9]+")


def _numero(valor: object, campo: dict) -> int | float:
    """O formulário entrega números como texto (FormData); um JSON escrito à
    mão pode trazer o número já tipado. Ambos servem; o resto é recusado."""
    if isinstance(valor, bool):
        raise ErroOnboarding(f"{campo['chave']}: esperava um número, veio {valor!r}")
    if isinstance(valor, (int, float)):
        # Um int Python arbitrariamente grande (ex.: JSON com literal inteiro de
        # centenas de dígitos) faz float() lançar OverflowError, não ValueError.
        try:
            numero = float(valor)
        except OverflowError:
            raise ErroOnboarding(f"{campo['chave']}: esperava um número, veio {valor!r}") from None
    elif isinstance(valor, str):
        limpo = valor.strip()
        limpo = re.sub(r"^€\s*", "", limpo)
        limpo = re.sub(r"\s*€$", "", limpo)
        if not _NUMERO_FORMATO.fullmatch(limpo):
            raise ErroOnboarding(
                f"{campo['chave']}: esperava um número, veio «{valor}»")
        numero = float(limpo.replace(",", "."))
    else:
        raise ErroOnboarding(f"{campo['chave']}: esperava um número, veio {valor!r}")
    if not math.isfinite(numero):
        raise ErroOnboarding(f"{campo['chave']}: esperava um número, veio {valor!r}")
    if campo.get("inteiro") and numero != int(numero):
        raise ErroOnboarding(f"{campo['chave']}: esperava um inteiro, veio {numero}")
    return int(numero) if numero == int(numero) else numero


def _escolha(valor: object, campo: dict) -> str:
    """Uma escolha é canonizada para a forma exata do contrato."""
    if not isinstance(valor, str):
        raise ErroOnboarding(f"{campo['chave']}: esperava texto, veio {valor!r}")
    for opcao in campo.get("escolhas", []):
        if opcao.strip().lower() == valor.strip().lower():
            return opcao
    raise ErroOnboarding(
        f"{campo['chave']}: «{valor}» não é uma das opções: "
        + " · ".join(campo.get("escolhas", [])))


def _condicao_ativa(condicao: dict, respostas: dict[str, object]) -> bool:
    """O mesmo teste que services/onboarding.js faz no browser."""
    atual = respostas.get(condicao["campo"])
    if atual is None:
        return False
    esperado = str(condicao.get("igual", "")).strip().lower()
    valores = atual if isinstance(atual, list) else [atual]
    return any(str(v).strip().lower() == esperado for v in valores)


def validar_respostas(respostas: object, contrato: dict) -> dict[str, object]:
    """Valida o mapa de respostas contra o contrato. Devolve só o que respondeu.

    Recusa — e nada é escrito: chaves fora do contrato (é aí que um segredo
    escrito à mão morre), valores do tipo errado, escolhas fora das opções, e
    respostas a perguntas cuja condição está fechada (o formulário nunca as
    emite; só aparecem num ficheiro adulterado).

    Uma resposta vazia ("", [], espaços) não é resposta: é retirada, e o
    campo fica para o EM FALTA do relatório.
    """
    if not isinstance(respostas, dict):
        raise ErroOnboarding("«respostas» não é um objeto de chave → valor")
    conhecidos = {campo["chave"]: campo for campo in campos_do(contrato)}
    desconhecidas = sorted(k for k in respostas if k not in conhecidos)
    if desconhecidas:
        raise ErroOnboarding(
            "chaves fora do contrato v" + str(contrato["contrato"]) + ": "
            + ", ".join(desconhecidas)
            + ". O ficheiro foi adulterado à mão? Nada foi importado.")

    limpas: dict[str, object] = {}
    for chave, valor in respostas.items():
        campo = conhecidos[chave]
        tipo = campo.get("tipo")
        if valor is None or (isinstance(valor, str) and not valor.strip()) or valor == []:
            continue
        if tipo == "multipla":
            if not isinstance(valor, list):
                raise ErroOnboarding(f"{chave}: esperava uma lista, veio {valor!r}")
            limpas[chave] = [_escolha(v, campo) for v in valor]
        elif tipo == "escolha":
            limpas[chave] = _escolha(valor, campo)
        elif tipo == "numero":
            limpas[chave] = _numero(valor, campo)
        elif tipo in ("texto", "texto_longo"):
            if not isinstance(valor, str):
                raise ErroOnboarding(f"{chave}: esperava texto, veio {valor!r}")
            limpas[chave] = valor.strip()
        elif tipo == "email":
            texto = str(valor).strip().lower()
            if "@" not in texto or "." not in texto:
                raise ErroOnboarding(f"{chave}: «{valor}» não parece um email")
            limpas[chave] = texto
        elif tipo == "url":
            texto = str(valor).strip()
            if not texto.lower().startswith(("http://", "https://")):
                raise ErroOnboarding(f"{chave}: «{valor}» não parece um endereço")
            limpas[chave] = texto
        else:
            raise ErroOnboarding(f"{chave}: tipo «{tipo}» que este importador não lê")

    for chave, campo in conhecidos.items():
        condicao = campo.get("condicao")
        if condicao and chave in limpas and not _condicao_ativa(condicao, limpas):
            raise ErroOnboarding(
                f"{chave} veio respondido com a pergunta fechada "
                f"({condicao['campo']} = {condicao['igual']}). O formulário "
                "nunca emite isto — o ficheiro foi adulterado?")
    return limpas


def carregar_payload(caminho: Path, contrato: dict | None = None) -> dict[str, object]:
    """Lê o ficheiro do cliente e valida-o. Levanta ErroOnboarding."""
    contrato = contrato if contrato is not None else carregar_contrato()
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ErroOnboarding(f"não encontrei {caminho}") from None
    except json.JSONDecodeError as erro:
        raise ErroOnboarding(f"{caminho} não é JSON válido: {erro}") from None
    if not isinstance(dados, dict) or "contrato" not in dados:
        raise ErroOnboarding(f"{caminho} não é um ficheiro de onboarding (falta «contrato»)")
    if dados["contrato"] != contrato["contrato"]:
        raise ErroOnboarding(
            f"{caminho} é do contrato {dados['contrato']!r} e este importador lê o "
            f"contrato {contrato['contrato']} (o de {CONTRATO}). Nada foi importado.")
    return validar_respostas(dados.get("respostas"), contrato)


# ─────────────────────────────────────────────────────────────────────────────
# O plano: o que o import quer escrever, e o que deliberadamente não escreve
# ─────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Proposta:
    """Um campo da ficha que o import quer preencher, e de onde veio."""
    chave: str
    valor: object
    origem: str          # "cliente" | "equipa"
    de: str = ""         # a chave onb.* de onde o valor veio
    nota: str = ""


@dataclass
class Plano:
    propostas: list[Proposta] = field(default_factory=list)
    sem_destino: list[tuple[str, object, str]] = field(default_factory=list)
    sem_adaptador: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    def propor(self, chave: str, valor: object, de: str,
               origem: str = "cliente", nota: str = "") -> None:
        self.propostas.append(Proposta(chave, valor, origem, de, nota))


_IDIOMAS = {"PT": "Português", "EN": "Inglês", "ES": "Espanhol", "FR": "Francês"}


def _dividir_lista(texto: str) -> list[str]:
    """Texto livre → lista, pela convenção da tabela: «; » ou uma por linha."""
    return [p.strip() for p in re.split(r"[;\n]+", texto) if p.strip()]


def _t_idiomas(de: str, valor: object, respostas: dict[str, object], plano: Plano) -> None:
    """PT/EN/ES/FR passam a nomes; «Outro» é substituído pelo texto livre."""
    idiomas = [_IDIOMAS[v] for v in valor if v != "Outro"]  # type: ignore[index]
    if "Outro" in valor:
        outro = respostas.get("onb.idiomas_outro")
        if outro:
            idiomas.extend(_dividir_lista(str(outro)))
        else:
            plano.avisos.append(
                "onb.idiomas inclui «Outro» mas «Que outros idiomas» veio vazio: "
                "ficam só os idiomas escolhidos.")
    if idiomas:
        plano.propor("qual.idiomas", idiomas, de,
                     nota="códigos normalizados; «Outro» substituído pelo texto livre")


def _t_fornecedor(de: str, valor: object, _r: dict[str, object], plano: Plano) -> None:
    """O formulário diz «Gmail / Google Workspace»; a ficha diz «ou»."""
    canonico = {"Microsoft 365 / Outlook": "Microsoft 365 / Outlook",
                "Gmail / Google Workspace": "Gmail ou Google Workspace",
                "Outro": "Outro"}[str(valor)]
    plano.propor("qual.fornecedor_email", canonico, de)


def _t_tratamento(de: str, valor: object, _r: dict[str, object], plano: Plano) -> None:
    plano.propor("voz.tratamento", str(valor).strip().lower(), de)


def _t_lista(chave_ficha: str):
    def aplicar(de: str, valor: object, _r: dict[str, object], plano: Plano) -> None:
        itens = _dividir_lista(str(valor))
        if itens:
            plano.propor(chave_ficha, itens, de,
                         nota="texto livre dividido em lista («;» ou linhas)")
    return aplicar


def _t_dias_devolucao(de: str, valor: object, _r: dict[str, object], plano: Plano) -> None:
    """O prazo e o portão: quem responde a um prazo de devolução tem devoluções."""
    plano.propor("dev.prazo_dias", valor, de)
    plano.propor("dev.aceita", "sim", de,
                 nota="derivada: quem tem prazo de devolução aceita devoluções; "
                      "sem ela a ficha marcava o prazo como contradição")


def _t_portes_devolucao(de: str, valor: object, _r: dict[str, object], plano: Plano) -> None:
    """Uma resposta, quatro motivos. «Depende do motivo» não decide nenhum."""
    quem = {"O cliente paga": "o cliente", "A loja paga": "a loja"}.get(str(valor))
    if quem is None:
        plano.sem_destino.append((
            de, valor,
            "«Depende do motivo» não decide nenhum dos quatro motivos da ficha "
            "(dev.portes_*); ficam para a segunda volta"))
        return
    for destino in MAPA[de].destinos:
        plano.propor(destino, quem, de, nota="uma resposta aplicada aos quatro motivos")


_TRANSFORMACOES = {
    "onb.idiomas": _t_idiomas,
    "onb.fornecedor_email": _t_fornecedor,
    "onb.voz_tratamento": _t_tratamento,
    "onb.voz_evitar": _t_lista("voz.proibidas"),
    "onb.esc_temas_extra": _t_lista("esc.temas_sempre_humano"),
    "onb.esc_nunca_prometer": _t_lista("proib.nunca_prometer"),
    "onb.pol_devolucao_dias": _t_dias_devolucao,
    "onb.pol_devolucao_portes": _t_portes_devolucao,
}


def planear(respostas: dict[str, object], contrato: dict | None = None) -> Plano:
    """O que este onboarding quer ver na ficha, antes de tocar nela."""
    contrato = contrato if contrato is not None else carregar_contrato()
    plano = Plano()
    for campo in campos_do(contrato):
        chave = campo["chave"]
        entrada = MAPA[chave]  # a paridade é testada; KeyError aqui é um bug nosso
        if entrada.consumido_por:
            continue
        valor = respostas.get(chave)
        if entrada.categoria == "sem_destino":
            if valor is not None:
                plano.sem_destino.append((chave, valor, entrada.nota))
            continue
        if valor is None:
            continue
        transformacao = _TRANSFORMACOES.get(chave)
        if transformacao:
            transformacao(chave, valor, respostas, plano)
        else:
            for destino in entrada.destinos:
                plano.propor(destino, valor, chave)

    for destino, valor in DA_EQUIPA.items():
        plano.propor(destino, valor, "", origem="equipa",
                     nota="configuração da equipa, não resposta do cliente")

    _adapters(plano)
    return plano


def _adapters(plano: Plano) -> None:
    """Fornecedor/plataforma sem adaptador: regista-se, reporta-se, e nenhum
    fragmento de configuração executável é emitido como se existisse."""
    propostas = {p.chave: p for p in plano.propostas}
    fornecedor = propostas.get("qual.fornecedor_email")
    if fornecedor and fornecedor.valor != CORREIO_COM_ADAPTADOR:
        qual = propostas.get("qual.outro_fornecedor")
        detalhe = f" ({qual.valor})" if qual else ""
        plano.sem_adaptador.append(
            f"correio «{fornecedor.valor}»{detalhe}: não existe adaptador de "
            f"correio para este fornecedor (existe Microsoft 365 / Outlook). "
            "A escolha fica na ficha; nenhuma configuração executável é emitida.")
    plataforma = propostas.get("qual.plataforma")
    if plataforma and plataforma.valor != COMERCIO_COM_ADAPTADOR:
        plano.sem_adaptador.append(
            f"comércio «{plataforma.valor}»: não existe adaptador para esta "
            "plataforma (existe Shopify). A escolha fica na ficha; nenhuma "
            "configuração executável é emitida.")


# ─────────────────────────────────────────────────────────────────────────────
# Slug e colisões
# ─────────────────────────────────────────────────────────────────────────────

def derivar_slug(respostas: dict[str, object]) -> str:
    """Sem --loja, o nome da loja dá a pasta — pela mesma função de sempre."""
    nome = respostas.get("onb.nome_loja")
    if not nome:
        raise ErroOnboarding(
            "o ficheiro não traz onb.nome_loja; sem ele não há como derivar o "
            "nome técnico da loja. Indique --loja <nome>.")
    return confirmar_slug(
        pasta_a_partir_do_nome(str(nome)), "nome da loja derivado de onb.nome_loja")


def _site_normalizado(url: object) -> str:
    texto = re.sub(r"^https?://", "", str(url).strip().lower()).rstrip("/")
    return texto[4:] if texto.startswith("www.") else texto


def confirmar_identidade(f: Ficha, respostas: dict[str, object]) -> None:
    """Uma ficha existente de outra loja recusa o import. Estados não se misturam."""
    site_f, site_n = f.valor("qual.website"), respostas.get("onb.website")
    if site_f and site_n and _site_normalizado(site_f) != _site_normalizado(site_n):
        raise ErroOnboarding(
            f"a ficha de «{f.loja}» pertence a {site_f}, e este onboarding é de "
            f"{site_n}. Recusado: estados de lojas diferentes nunca se misturam. "
            "Se é mesmo a mesma loja, corrija o website na ficha à mão.")
    nome_f, nome_n = f.valor("neg.nome_comercial"), respostas.get("onb.nome_loja")
    if not site_f and nome_f and nome_n and str(nome_f).strip().lower() != str(nome_n).strip().lower():
        raise ErroOnboarding(
            f"a ficha de «{f.loja}» pertence a «{nome_f}», e este onboarding é de "
            f"«{nome_n}». Recusado: estados de lojas diferentes nunca se misturam.")


# ─────────────────────────────────────────────────────────────────────────────
# Aplicar o plano a uma ficha — as regras do rerun
# ─────────────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Aplicacao:
    proposta: Proposta
    resultado: str  # novo | atualizado | inalterado | preservado_confirmado | preservado_nao_aplicavel
    valor_atual: object = None


def aplicar(f: Ficha, plano: Plano, referencia: str,
            hoje: str | None = None) -> list[Aplicacao]:
    """Aplica o plano à ficha em memória. Quem chama decide se grava.

    confirmado    → nunca sobrescrever; fica no relatório
    nao_aplicavel → marca humana; também não se sobrescreve
    indicado      → a nova submissão atualiza; o estado continua indicado
    desconhecido  → preencher
    """
    hoje = hoje or date.today().isoformat()
    fora: list[Aplicacao] = []
    for proposta in plano.propostas:
        chave = proposta.chave
        estado = f.estado(chave)
        if estado == "confirmado":
            fora.append(Aplicacao(proposta, "preservado_confirmado", f.bruto(chave)))
            continue
        if estado == "nao_aplicavel":
            fora.append(Aplicacao(proposta, "preservado_nao_aplicavel", None))
            continue
        if estado == "indicado" and f.bruto(chave) == proposta.valor:
            fora.append(Aplicacao(proposta, "inalterado", proposta.valor))
            continue
        fonte = "onboarding" if proposta.origem == "cliente" else "configuracao da equipa"
        f.responder(chave, proposta.valor, estado="indicado",
                    fonte=fonte, referencia=referencia, em=hoje)
        fora.append(Aplicacao(
            proposta, "novo" if estado == "desconhecido" else "atualizado"))
    return fora


# ─────────────────────────────────────────────────────────────────────────────
# O relatório
# ─────────────────────────────────────────────────────────────────────────────

_MARCAS = {
    "novo": "[ novo       ]",
    "atualizado": "[ atualizado ]",
    "inalterado": "[ inalterado ]",
}


def _mostrar(valor: object, limite: int = 72) -> str:
    texto = ("; ".join(str(v) for v in valor)
             if isinstance(valor, (list, tuple)) else str(valor))
    texto = " ".join(texto.split())
    return texto if len(texto) <= limite else texto[: limite - 1] + "…"


def relatorio(nome: str, referencia: str, plano: Plano,
              aplicacoes: list[Aplicacao], f: Ficha) -> str:
    """O plano em linguagem humana, com o estágio e o que falta."""
    linhas = [
        "",
        f"IMPORTAR ONBOARDING — loja «{nome}»",
        f"Ficheiro: {referencia} · {len(plano.propostas)} campos propostos",
        "",
        "IMPORTADO DO CLIENTE",
        "",
    ]
    clientes = [a for a in aplicacoes if a.proposta.origem == "cliente"
                and not a.resultado.startswith("preservado")]
    for a in clientes:
        p = a.proposta
        linha = f"  {_MARCAS[a.resultado]} {p.de} → {p.chave} · {_mostrar(p.valor)}"
        if a.resultado == "atualizado":
            linha += " (substitui o indicado anterior)"
        if p.nota:
            linha += f" — {p.nota}"
        linhas.append(linha)
    if not clientes:
        linhas.append("  (nenhum)")

    linhas.extend(["", "CONFIGURAÇÃO/OMISSÃO DA EQUIPA", ""])
    for a in aplicacoes:
        if a.proposta.origem != "equipa" or a.resultado.startswith("preservado"):
            continue
        linhas.append(f"  {_MARCAS[a.resultado]} {a.proposta.chave} = "
                      f"{_mostrar(a.proposta.valor)} — {a.proposta.nota}")

    if plano.sem_destino:
        linhas.extend(["", "SEM DESTINO", ""])
        for chave, valor, motivo in plano.sem_destino:
            linhas.append(f"  {chave} = {_mostrar(valor)}")
            linhas.append(f"           {motivo}")

    if plano.sem_adaptador:
        linhas.extend(["", "SEM ADAPTADOR", ""])
        for aviso in plano.sem_adaptador:
            linhas.append(f"  {aviso}")

    if plano.avisos:
        linhas.extend(["", "AVISOS", ""])
        for aviso in plano.avisos:
            linhas.append(f"  {aviso}")

    preservados = [a for a in aplicacoes if a.resultado.startswith("preservado")]
    if preservados:
        linhas.extend(["", "IGNORADO POR JÁ ESTAR CONFIRMADO", ""])
        for a in preservados:
            p = a.proposta
            if a.resultado == "preservado_confirmado":
                prov = f.proveniencia(p.chave)
                quem = f" (por {prov.get('por')}, em {prov.get('em')})" if prov.get("por") else ""
                linhas.append(f"  {p.chave}: confirmado como {_mostrar(a.valor_atual)}{quem}"
                              f" — o onboarding trazia {_mostrar(p.valor)}")
            else:
                linhas.append(f"  {p.chave}: marcado não aplicável por uma pessoa"
                              f" — o onboarding trazia {_mostrar(p.valor)}")

    resultados = validacao.avaliar(f)
    em_falta = [r for r in resultados.values() if r.estado == "em_falta"]
    invalidos = [r for r in resultados.values() if r.estado == "invalido"]
    opcionais = sum(1 for r in resultados.values() if r.estado == "opcional_em_falta")
    conflitos = validacao.contradicoes(f)
    linhas.extend(["", f"EM FALTA ({len(em_falta)} obrigatórios"
                       + (f", {len(invalidos)} inválidos" if invalidos else "")
                       + f", {opcionais} opcionais)", ""])
    for r in em_falta:
        linhas.append(f"  [ FALTA] {r.campo}"
                      + (f" — {NOTA_FREQUENCIA_URGENTE}"
                         if r.campo == "esc.frequencia_urgente" else ""))
    for r in invalidos:
        linhas.append(f"  [INVAL.] {r.campo} — {r.mensagem}")
    for conflito in conflitos:
        linhas.append(f"  [CONFL.] " + " ↔ ".join(conflito.campos)
                      + f" — {conflito.descricao}")

    estagio, motivos = validacao.prontidao(f)
    nomes = {
        "rascunho": "RASCUNHO — dá para pré-visualizar, não para gerar",
        "revisto": "REVISTO — nada em falta nem contraditório",
        "pronto_dry_run": "PRONTO PARA DRY-RUN — pode gerar e instalar",
    }
    linhas.extend(["", f"ESTÁGIO: {nomes[estagio]}"])
    for motivo in motivos:
        linhas.append(f"  falta: {motivo}")
    if estagio != "pronto_dry_run":
        linhas.append("")
        linhas.append("A geração da loja continua humana e separada. Para fechar o que falta:")
        linhas.append(f"  python criar_loja.py --seguimento --loja {nome}")
    linhas.append("")
    return "\n".join(linhas)


def ficha_existente(nome: str) -> Ficha | None:
    """A ficha em disco, sem criar pasta nenhuma — o dry-run não escreve."""
    alvo = ESTADO / nome / "ficha.json"
    if not alvo.is_file():
        return None
    return de_ficheiro(alvo, nome)
