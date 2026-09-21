"""Candidatos a conhecimento: a camada paralela da Knowledge Discovery V1.

Camada 2. Só biblioteca padrão: este pacote não fala com a rede e não conhece
adaptadores nem fornecedores -- na M1 não existe descoberta nenhuma, existe a
infraestrutura segura onde ela vai pousar.

O que é um candidato, e o que não é
-----------------------------------
Um candidato é uma afirmação sobre a operação da loja que **alguém ainda não
reviu**. Vive em `estado/<loja>/descoberta.db` e nunca em
`lojas/<nome>/knowledge/`: a KB ativa, o prompt e a cache não são tocados por
este pacote. Só um candidato revisto por uma pessoa -- com nome e data --
pode, numa macro posterior, ser materializado na KB, e mesmo essa escrita
continua sujeita a commit humano.

Identidade vs. dedupe
---------------------
O `id` é opaco, estável e independente do conteúdo (`kc_<uuid4 hex>`): editar
a afirmação não muda o id, e dois candidatos com o mesmo texto são duas
identidades se entrarem por caminhos diferentes.

A `dedupe_key` não é identidade. Serve só para idempotência: reinserir o
mesmo candidato na mesma loja devolve o que já lá está em vez de criar outro.
Deriva de (loja, tipo, tópico, afirmação, condições, exceções) normalizados
-- sem datas, sem fonte, sem nada volátil -- e **não muda quando a afirmação
é editada**: a chave continua a apontar para o texto que originou o
candidato, e é isso que impede a redescoberta do mesmo trecho de criar um
duplicado de algo que já foi revisto.

Conhecimento estruturado: a chave não é a frase
-----------------------------------------------
Para conhecimento fechado e estruturado -- um candidato com `campo_ficha`
do catálogo **e** `valor` do domínio fechado desse campo -- a chave deriva
dos componentes determinísticos do conteúdo: (loja, tipo, campo, valor,
condições, exceções), sem a afirmação. A frase é a formulação que o modelo
encontrou, não o conhecimento: «As devoluções são aceites até 30 dias» e
«Pode devolver a encomenda num prazo de 30 dias» são o mesmo facto
(`dev.prazo_dias` = 30), e uma paráfrase não pode criar um candidato novo
-- em particular, não pode ressuscitar como `a_rever` aquilo que uma pessoa
já rejeitou. Isto é correspondência por componentes determinísticos, nunca
semântica por modelo: dois valores diferentes, ou duas condições
diferentes, continuam a ser dois candidatos.

Condições e exceções entram na chave porque duas políticas com a mesma frase
e condições diferentes **são conhecimento diferente** («trocas aceites» e
«trocas aceites, exceto em saldos» não podem colidir e o segundo desaparecer
em silêncio). A `orientacao_cliente` fica de fora de propósito: é a
formulação para o cliente da mesma afirmação, e incluí-la tornava a dedupe
instável (uma reformulação de tom criava duplicado) sem distinguir
conhecimento nenhum.

As consequências, deliberadas na V1:

- a mesma dedupe_key reaparece → o candidato existente é devolvido, inalterado;
- a fonte muda → a fonte não entra na chave; a reinserção é ignorada;
- o candidato anterior foi rejeitado → continua rejeitado; a reinserção não
  o ressuscita (ressuscitar é uma decisão humana, feita na revisão);
- o candidato anterior foi editado → a chave ficou com o texto original, e
  reinserir esse texto devolve o candidato já editado.

Estados
-------
    a_rever → aprovado | editado | rejeitado | perguntar

Todo o estado que não `a_rever` nasce de uma decisão humana, e toda a decisão
exige `revisto_por` e `revisto_em` -- ver revisao.py. Não há transições entre
estados revistos na V1: mudar de opinião é criar uma revisão nova sobre um
candidato novo, não reescrever a anterior.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

# O vocabulário aprovado. São constantes em inglês porque é assim que a decisão
# as nomeia e é assim que aparecerão nas ferramentas; os estados são em
# português, como o resto do vocabulário de revisão do projeto.
TIPOS = ("FACT", "POLICY", "PROCEDURE", "ESCALATION_HINT", "QUESTION_FOR_MERCHANT")

ESTADOS = ("a_rever", "aprovado", "editado", "rejeitado", "perguntar")
ESTADO_INICIAL = "a_rever"

FORCAS = ("forte", "moderada", "fraca")

# Os sinais que explicam uma força de evidência. Guardam-se explícitos e não só
# o nível: um nível sem as razões é um número decorativo, e é contra as razões
# que a função forca_de() decide.
SINAIS = (
    "explicita_na_fonte",
    "excerto_direto",
    "fonte_primaria",
    "multiplas_fontes",
    "conflito",
    "inferencia",
    "fonte_alterada",
    "historico_observado",
)

# O id é `kc_` + uuid4 hex: opaco, estável, stdlib. Um id fornecido de fora
# (uma importação futura, por exemplo) tem de obedecer à mesma forma.
_ID = re.compile(r"kc_[0-9a-f]{32}")

# O mesmo teto que o MAX_BODY_CHARS por omissão: uma afirmação de candidato é
# uma frase ou duas sobre a operação, não um documento.
LIMITE_AFIRMACAO = 4000


class ErroCandidato(ValueError):
    """Recusa de domínio: estado impossível, vocabulário fora da lista, texto
    vazio. ValueError como o `estado desconhecido` da ficha -- quem chama
    (CLI, testes) apanha e reporta, nunca é um crash."""


def agora() -> str:
    """O mesmo carimbo do resto do projeto: UTC, segundos, Z."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def novo_id() -> str:
    return "kc_" + uuid.uuid4().hex


def _normalizar(texto: str) -> str:
    """A forma canónica para dedupe: sem acentos, sem caso, espaço único.

    Sem acentos porque "devolução" e "devolucao" são a mesma afirmação
    (o _canonico da ficha faz o mesmo para o sim/nao). O que não entra aqui
    entra na chave e faz dois candidatos do mesmo conhecimento.
    """
    sem_acentos = unicodedata.normalize("NFKD", texto.strip().casefold())
    sem_acentos = "".join(c for c in sem_acentos if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acentos)


def chave_dedupe(loja: str, tipo: str, topico: str, afirmacao: str,
                 condicoes: str = "", excecoes: str = "",
                 campo_ficha: str = "", valor: str = "") -> str:
    """A chave de idempotência. Não é identidade: ver o docstring do módulo.

    A loja entra na chave apesar de cada loja ter a sua própria base: se um
    dia duas bases forem lidas juntas (exportação, frota), a chave continua a
    não colidir entre lojas. Condições e exceções entram porque distinguem
    conhecimento; a orientação ao cliente não entra, porque é formulação e
    não conteúdo -- ver o docstring do módulo.

    Com `campo_ficha` e `valor` preenchidos (conhecimento fechado do
    catálogo), a chave deriva dos componentes determinísticos -- campo,
    valor, condições, exceções -- e não da frase: uma paráfrase do mesmo
    facto é o mesmo candidato, e uma rejeição humana sobrevive-lhe.
    """
    if campo_ficha.strip() and valor.strip():
        corpo = "\x1f".join((loja, tipo, "campo", _normalizar(campo_ficha),
                             _normalizar(valor), _normalizar(condicoes),
                             _normalizar(excecoes)))
    else:
        corpo = "\x1f".join((loja, tipo, _normalizar(topico),
                             _normalizar(afirmacao), _normalizar(condicoes),
                             _normalizar(excecoes)))
    return hashlib.sha256(corpo.encode("utf-8")).hexdigest()


def forca_de(sinais: Iterable[str]) -> str:
    """Sinais explícitos → nível. Determinística, e nunca aprova nada.

    As regras são as da decisão, e são propositalmente duras nos dois lados:
    evidência observada em emails históricos é sempre fraca (foi vista, não foi
    confirmada), e nada com conflito, inferência ou fonte alterada é forte --
    mesmo que esteja explícito na fonte, porque estar escrito numa página não
    resolve a contradição com outra, e uma fonte alterada já não é a fonte que
    foi lida: o excerto não se pode confirmar onde se leu.
    """
    lidos = set(sinais)
    desconhecidos = lidos - set(SINAIS)
    if desconhecidos:
        raise ErroCandidato(
            f"sinais de evidência desconhecidos: {sorted(desconhecidos)}. "
            f"Válidos: {', '.join(SINAIS)}."
        )
    if "historico_observado" in lidos:
        return "fraca"
    if lidos & {"conflito", "inferencia", "fonte_alterada"}:
        return "moderada"
    if {"explicita_na_fonte", "excerto_direto", "fonte_primaria"} <= lidos:
        return "forte"
    if lidos & {"explicita_na_fonte", "excerto_direto", "fonte_primaria",
                "multiplas_fontes"}:
        return "moderada"
    return "fraca"


@dataclass
class Candidato:
    """Um candidato a conhecimento. Dados, e só dados: as regras de quem o pode
    mudar vivem em revisao.py, e a escrita em registo.py.

    `afirmacao_original` nasce igual a `afirmacao` e nunca mais é escrita: é o
    texto que a fonte produziu, preservado quando uma edição humana reescreve
    a afirmação. A V1 guarda original + atual e nada mais -- um histórico de
    versões é o Audit Trail do roadmap, não é desta macro.

    `valor` é o valor fechado do `campo_ficha` quando o candidato responde a
    um campo de tipo fechado (vazio nos restantes): é ele -- com o campo, as
    condições e as exceções -- que ancora a dedupe_key do conhecimento
    estruturado, em vez da frase que o modelo escolheu.
    """

    id: str
    dedupe_key: str
    loja: str
    tipo: str
    afirmacao: str
    estado: str = ESTADO_INICIAL
    categoria: str = ""
    topico: str = ""
    afirmacao_original: str = ""
    orientacao_cliente: str = ""
    condicoes: str = ""
    excecoes: str = ""
    fonte_url: str = ""
    fonte_excerto: str = ""
    fonte_hash: str = ""
    fonte_tipo: str = ""
    forca_evidencia: str = ""
    sinais_evidencia: tuple[str, ...] = ()
    conflito_com: str = ""
    campo_ficha: str = ""
    valor: str = ""
    criado_em: str = ""
    revisto_em: str = ""
    revisto_por: str = ""
    nota_revisao: str = ""
    materializado_em: str = ""


def validar(c: Candidato) -> None:
    """Recusa estados impossíveis antes de qualquer escrita.

    Não é um framework de validação: é a lista curta do que tornaria a base
    mentirosa -- vocabulário fora das listas, afirmação vazia, id fora de
    forma, campos derivados (força, dedupe_key) que não batem com os campos
    canónicos, ou um candidato que se declara em conflito consigo próprio.
    """
    if not _ID.fullmatch(c.id):
        raise ErroCandidato(
            f"id fora de forma: {c.id!r}. O formato é kc_ seguido de 32 "
            "dígitos hexadecimais (uuid4)."
        )
    if not c.loja.strip():
        raise ErroCandidato("candidato sem loja: o isolamento é por loja.")
    if c.tipo not in TIPOS:
        raise ErroCandidato(
            f"tipo desconhecido: {c.tipo!r}. Válidos: {', '.join(TIPOS)}."
        )
    if c.estado not in ESTADOS:
        raise ErroCandidato(
            f"estado desconhecido: {c.estado!r}. Válidos: {', '.join(ESTADOS)}."
        )
    if not c.afirmacao.strip():
        raise ErroCandidato("afirmação vazia: um candidato sem afirmação não é nada.")
    if len(c.afirmacao) > LIMITE_AFIRMACAO:
        raise ErroCandidato(
            f"afirmação com {len(c.afirmacao)} caracteres (limite "
            f"{LIMITE_AFIRMACAO}). Um candidato é uma frase ou duas."
        )
    if c.forca_evidencia not in FORCAS:
        raise ErroCandidato(
            f"força de evidência desconhecida: {c.forca_evidencia!r}. "
            f"Válidas: {', '.join(FORCAS)}."
        )
    # Os campos derivados não se aceitam, verificam-se: a força é a que os
    # sinais dão, e a dedupe_key é a dos campos canónicos. Quem os escreve à
    # mão está a mentir sobre a evidência ou a tentar fugir à idempotência.
    esperada = forca_de(c.sinais_evidencia)  # também recusa sinais fora da lista
    if c.forca_evidencia != esperada:
        raise ErroCandidato(
            f"força '{c.forca_evidencia}' não corresponde aos sinais "
            f"{sorted(c.sinais_evidencia)} (dão '{esperada}'). A força não se "
            "declara, deriva-se."
        )
    # Candidatos editados: a chave foi calculada sobre a afirmação que originou
    # o candidato, não sobre o texto revisto -- é essa a regra da dedupe.
    original = c.afirmacao_original or c.afirmacao
    chave = chave_dedupe(c.loja, c.tipo, c.topico, original,
                         c.condicoes, c.excecoes,
                         campo_ficha=c.campo_ficha, valor=c.valor)
    if c.dedupe_key != chave:
        raise ErroCandidato(
            "dedupe_key não corresponde aos campos canónicos (loja, tipo, "
            "tópico, afirmação original, condições, exceções). A chave não se "
            "declara, deriva-se."
        )
    if c.conflito_com and c.conflito_com == c.id:
        raise ErroCandidato("um candidato não pode estar em conflito consigo próprio.")


def novo(*, loja: str, tipo: str, afirmacao: str, topico: str = "",
         categoria: str = "", orientacao_cliente: str = "", condicoes: str = "",
         excecoes: str = "", fonte_url: str = "", fonte_excerto: str = "",
         fonte_hash: str = "", fonte_tipo: str = "",
         sinais_evidencia: Iterable[str] = (), conflito_com: str = "",
         campo_ficha: str = "", valor: str = "", id: str = "") -> Candidato:
    """Um candidato novo, sempre `a_rever`, com a força derivada dos sinais.

    A força não é um parâmetro: é calculada aqui a partir dos sinais, para
    ninguém gravar um nível que os sinais não justificam. O `id` pode ser
    fornecido (uma importação que queira ids estáveis), mas tem de ter a forma
    de um id deste sistema.
    """
    c = Candidato(
        id=id or novo_id(),
        dedupe_key=chave_dedupe(loja, tipo, topico, afirmacao,
                                condicoes, excecoes,
                                campo_ficha=campo_ficha, valor=valor),
        loja=loja,
        tipo=tipo,
        afirmacao=afirmacao,
        afirmacao_original=afirmacao,
        categoria=categoria,
        topico=topico,
        orientacao_cliente=orientacao_cliente,
        condicoes=condicoes,
        excecoes=excecoes,
        fonte_url=fonte_url,
        fonte_excerto=fonte_excerto,
        fonte_hash=fonte_hash,
        fonte_tipo=fonte_tipo,
        forca_evidencia=forca_de(sinais_evidencia),
        sinais_evidencia=tuple(sorted(set(sinais_evidencia))),
        conflito_com=conflito_com,
        campo_ficha=campo_ficha,
        valor=valor,
        criado_em=agora(),
    )
    validar(c)
    return c
