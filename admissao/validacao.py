"""O estado de cada campo, e a coerência entre campos.

Grátis e offline, de propósito: isto corre vinte vezes durante a semana de
recolha, e uma chamada ao modelo por corrida tornaria isso impossível. O
`verificar_kb.py` responde a outra pergunta — contradições lógicas entre regras
já escritas em prosa — e corre uma vez, depois da geração. Um campo por
responder não produz prosa nenhuma, portanto o `verificar_kb.py` é
estruturalmente incapaz de o ver; é essa a razão de serem duas ferramentas.

O que estas regras **não** fazem
--------------------------------
Não sabem direito. Não comparam garantias com mínimos legais, não corrigem
prazos, não propõem valores. Uma regra jurídica embutida em código fica
desatualizada em silêncio e passa a dar respostas erradas com confiança — que é
exatamente o que toda esta arquitetura existe para evitar.

O que existe em vez disso é `sensivel` na tabela: os campos com implicações
jurídicas produzem uma linha de revisão no relatório, sem afirmar o que a lei
diz. A decisão é de uma pessoa, e a fonte é o cliente ou quem o aconselha.

As regras de coerência olham só para dentro: dois campos da mesma ficha que não
podem ser ambos verdade. Cada uma devolve **uma pergunta para o cliente**, nunca
uma resolução.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from admissao.campos import (
    BLOQUEANTES,
    CAMPOS,
    POR_CHAVE,
    SIM_NAO,
    Campo,
)
from admissao.ficha import Ficha

RESULTADOS = (
    "ok", "em_falta", "opcional_em_falta", "nao_aplicavel", "invalido", "contradicao",
)

# Os que impedem a loja de avançar. Um opcional em falta é informação, não bloqueio.
BLOQUEIA = ("em_falta", "invalido", "contradicao")

_PRAZO_EM_PROSA = re.compile(r"prazo de (\d+) dias")


@dataclass(frozen=True)
class Resultado:
    campo: str
    estado: str
    mensagem: str = ""


@dataclass(frozen=True)
class Contradicao:
    """Duas respostas que não podem ser ambas verdade.

    `pergunta` é o que se pergunta ao cliente. Não há campo para a resposta:
    esta ferramenta não resolve ambiguidades, prepara-as.
    """

    campos: tuple[str, ...]
    descricao: str
    pergunta: str


def _como_texto(valor: object) -> str:
    if isinstance(valor, (list, tuple)):
        return "; ".join(str(v) for v in valor)
    return str(valor)


def _tipo_valido(campo: Campo, valor: object) -> str:
    """Devolve a mensagem de erro, ou "" se o valor serve."""
    texto = _como_texto(valor).strip()
    if not texto:
        return "resposta vazia não é resposta"
    if "{" in texto or "}" in texto:
        # Os fragmentos gerados passam por um str.format() e uma chaveta solta
        # levanta KeyError -- que mata a passagem inteira, não um email. Numa
        # resposta de formulário uma chaveta é sempre engano.
        return "a resposta tem chavetas, que partem o prompt"
    if campo.tipo in ("inteiro", "moeda"):
        limpo = texto.replace(",", ".").replace("€", "").replace("EUR", "").strip()
        try:
            float(limpo)
        except ValueError:
            return f"esperava um número, veio «{texto}»"
    if campo.tipo == "sim_nao" and texto.lower() not in SIM_NAO:
        return f"esperava sim ou não, veio «{texto}»"
    if campo.tipo in ("escolha", "escala") and campo.escolhas:
        if texto.lower() not in tuple(e.lower() for e in campo.escolhas):
            return f"«{texto}» não é uma das opções: " + " · ".join(campo.escolhas)
    if campo.tipo == "email" and ("@" not in texto or "." not in texto):
        return f"«{texto}» não parece um email"
    if campo.tipo == "url" and not texto.lower().startswith(("http://", "https://")):
        return f"«{texto}» não parece um endereço"
    return ""


def erro_de_resposta(campo: Campo, valor: object) -> str:
    """A mesma regra do `avaliar`, para validar um valor **antes** de o gravar.

    Quem escreve na ficha (a transcrição) não pode esperar pelo relatório de
    lacunas para saber que um valor não serve: recusa-o na entrada, com a
    mesma mensagem que o relatório daria.
    """
    return _tipo_valido(campo, valor)


def avaliar(ficha: Ficha) -> dict[str, Resultado]:
    """Um resultado por campo da tabela.

    Os seis resultados são recalculados sempre, e nunca guardados: guardá-los
    era ter dois sítios a dizer a mesma coisa, e um deles a ficar velho.
    """
    valores = ficha.utilizaveis()
    fora: dict[str, Resultado] = {}
    for campo in CAMPOS:
        chave = campo.chave
        if campo.derivado:
            continue
        estado = ficha.estado(chave)

        if campo.condicao is not None and not campo.condicao.ativa(valores):
            if estado in ("indicado", "confirmado"):
                fora[chave] = Resultado(
                    chave, "contradicao",
                    "respondido com a pergunta fechada: " + campo.condicao.para_tally(),
                )
            else:
                fora[chave] = Resultado(chave, "nao_aplicavel",
                                        campo.condicao.para_tally())
            continue

        if estado == "nao_aplicavel":
            fora[chave] = Resultado(chave, "nao_aplicavel", "marcado como não aplicável")
            continue

        if estado == "desconhecido":
            fora[chave] = Resultado(
                chave, "em_falta" if campo.obrigatorio else "opcional_em_falta",
                campo.pergunta,
            )
            continue

        if not ficha.dentro_da_validade(chave):
            fora[chave] = Resultado(chave, "invalido", "a resposta está fora de validade")
            continue

        erro = _tipo_valido(campo, ficha.bruto(chave))
        if erro:
            fora[chave] = Resultado(chave, "invalido", erro)
            continue

        if estado == "confirmado":
            prov = ficha.proveniencia(chave)
            if not prov.get("por") or not prov.get("em"):
                # A proveniência é estrutural e não opcional: sem quem e quando,
                # "confirmado" é só uma palavra, e daqui a três meses ninguém
                # sabe a quem perguntar por que é que a regra é esta.
                fora[chave] = Resultado(
                    chave, "invalido",
                    "confirmado sem dizer quem confirmou e quando",
                )
                continue

        fora[chave] = Resultado(chave, "ok", _como_texto(ficha.bruto(chave)))
    return fora


# ─────────────────────────────────────────────────────────────────────────────
# Coerência entre campos — só para dentro
# ─────────────────────────────────────────────────────────────────────────────

def _prazo_repetido(ficha: Ficha) -> list[Contradicao]:
    """Outro "prazo de N dias" em texto livre, diferente do prazo de devolução.

    A suite tem um teste que percorre todas as lojas e reprova se a base disser
    um prazo diferente do `loja.toml`. Sem esta regra, a falha aparecia a quem
    fizesse o próximo pull, e não a quem escreveu a resposta.
    """
    prazo = ficha.valor("dev.prazo_dias")
    if prazo is None:
        return []
    fora: list[Contradicao] = []
    for chave in ficha.campos:
        if chave == "dev.prazo_dias":
            continue
        valor = ficha.valor(chave)
        if valor is None:
            continue
        for encontrado in _PRAZO_EM_PROSA.findall(_como_texto(valor)):
            if encontrado != str(prazo):
                fora.append(Contradicao(
                    ("dev.prazo_dias", chave),
                    f"o prazo de devolução é {prazo} dias, mas esta resposta "
                    f"escreve «prazo de {encontrado} dias»",
                    "qual dos dois prazos vale para uma devolução?",
                ))
    return fora


def _portes_invertidos(ficha: Ficha) -> list[Contradicao]:
    """A loja paga quando o cliente desiste, e o cliente paga quando a loja erra."""
    desistencia = ficha.valor("dev.portes_desistencia")
    erro_loja = ficha.valor("dev.portes_erro_loja")
    if desistencia == "a loja" and erro_loja == "o cliente":
        return [Contradicao(
            ("dev.portes_desistencia", "dev.portes_erro_loja"),
            "a loja paga os portes quando o cliente desiste, mas o cliente paga "
            "quando o erro é da loja",
            "confirma que é mesmo assim, ou as duas respostas trocaram de sítio?",
        )]
    return []


def _credito_sem_meio_de_reembolso(ficha: Ficha) -> list[Contradicao]:
    """Oferecer crédito primeiro, sem dizer o que acontece se o cliente recusar."""
    if ficha.valor("dev.credito_antes_reembolso") == "sim" and ficha.valor("reemb.meio") is None:
        return [Contradicao(
            ("dev.credito_antes_reembolso", "reemb.meio"),
            "a loja propõe crédito antes do reembolso, mas não está dito por que "
            "meio é feito o reembolso quando o cliente recusa o crédito",
            "quando o cliente não aceita crédito de loja, como é devolvido o dinheiro?",
        )]
    return []


def _sem_devolucoes_mas_com_reembolsos(ficha: Ficha) -> list[Contradicao]:
    if ficha.valor("dev.aceita") == "nao" and ficha.valor("reemb.prazo_dias_uteis") is not None:
        return [Contradicao(
            ("dev.aceita", "reemb.prazo_dias_uteis"),
            "a loja não aceita devoluções, mas tem prazo de reembolso definido",
            "em que situações é que há reembolso, se não há devoluções?",
        )]
    return []


REGRAS = (
    _prazo_repetido,
    _portes_invertidos,
    _credito_sem_meio_de_reembolso,
    _sem_devolucoes_mas_com_reembolsos,
)


def contradicoes(ficha: Ficha) -> list[Contradicao]:
    fora: list[Contradicao] = []
    for regra in REGRAS:
        fora.extend(regra(ficha))
    return fora


def a_rever(ficha: Ficha) -> list[Resultado]:
    """Campos sensíveis com resposta, para revisão humana antes do go-live.

    Não diz o que a lei diz, e não propõe nada. Só faz aparecer o campo na
    lista de quem revê.
    """
    fora: list[Resultado] = []
    for campo in CAMPOS:
        if campo.sensivel and ficha.valor(campo.chave) is not None:
            fora.append(Resultado(
                campo.chave, "ok",
                "confirmar com o cliente antes do go-live",
            ))
    return fora


# ─────────────────────────────────────────────────────────────────────────────
# Os estágios da loja
# ─────────────────────────────────────────────────────────────────────────────

def em_falta_bloqueante(ficha: Ficha) -> list[str]:
    """Os campos sem os quais não se escreve o `loja.toml`.

    Sem `loja.toml` a pasta não é vista pelo `_todas_as_lojas()` da suite, e
    portanto uma admissão a meio não deixa testes vermelhos para quem fizer o
    próximo pull. É uma invariante que já existia; isto usa-a.
    """
    return [c for c in BLOQUEANTES if ficha.valor(c) is None]


def criticos_por_confirmar(ficha: Ficha) -> list[str]:
    """Campos críticos que estão só indicados.

    Um campo crítico é aquele em que uma resposta errada faz o assistente
    afirmar uma política falsa a um cliente. Indicado chega para
    pré-visualizar; para produção, tem de haver alguém que o confirmou.
    """
    valores = ficha.utilizaveis()
    fora: list[str] = []
    for campo in CAMPOS:
        if not campo.critico:
            continue
        if campo.condicao is not None and not campo.condicao.ativa(valores):
            continue
        if ficha.estado(campo.chave) == "indicado":
            fora.append(campo.chave)
    return fora


# Os destinos que a geração transforma em ficheiros de lojas/<nome>/. Ficam de
# fora «ficha», que não sai da ficha, e «.env», que a ferramenta nunca escreve.
DESTINOS_GERADOS = ("loja.toml", "knowledge", "prompt/voz.md", "shopify-app")


def indicados_nos_artefactos(ficha: Ficha) -> list[str]:
    """Campos respondidos mas só `indicado`, cujo valor alimenta os artefactos.

    A produção lê só o confirmado: um valor indicado é omitido do loja.toml,
    da knowledge, da voz ou da app da Shopify sem aviso nenhum. A escrita
    final recusa-se enquanto esta lista não estiver vazia — ou se confirma o
    campo, ou se retira a resposta. A pré-visualização não tem este limite,
    porque não sai de entregas/.
    """
    valores = ficha.utilizaveis()
    fora: list[str] = []
    for campo in CAMPOS:
        if campo.derivado or not campo.destino.startswith(DESTINOS_GERADOS):
            continue
        if campo.condicao is not None and not campo.condicao.ativa(valores):
            continue
        if ficha.estado(campo.chave) == "indicado":
            fora.append(campo.chave)
    return fora


def prontidao(ficha: Ficha) -> tuple[str, list[str]]:
    """O estágio da loja, e o que falta para o seguinte.

    rascunho          existe ficha; dá para pré-visualizar fora de lojas/
    revisto           nada em falta, nada inválido, nada contraditório
    pronto_dry_run    revisto, e todos os campos críticos confirmados
    """
    resultados = avaliar(ficha)
    problemas = [r for r in resultados.values() if r.estado in BLOQUEIA]
    conflitos = contradicoes(ficha)
    motivos: list[str] = []

    if problemas or conflitos:
        if problemas:
            # Nomeados, e não só contados: "1 campo por resolver" obriga a abrir
            # o relatório para saber qual, e a resposta cabe aqui.
            nomes = ", ".join(r.campo for r in problemas[:4])
            resto = "…" if len(problemas) > 4 else ""
            motivos.append(f"{len(problemas)} campos por resolver: {nomes}{resto}")
        if conflitos:
            motivos.append(f"{len(conflitos)} contradições")
        return "rascunho", motivos

    faltam = em_falta_bloqueante(ficha)
    if faltam:
        motivos.append("sem " + ", ".join(faltam) + " não se escreve o loja.toml")
        return "revisto", motivos

    por_confirmar = criticos_por_confirmar(ficha)
    if por_confirmar:
        motivos.append(
            f"{len(por_confirmar)} campos críticos por confirmar: "
            + ", ".join(por_confirmar[:4])
            + ("…" if len(por_confirmar) > 4 else "")
        )
        return "revisto", motivos

    return "pronto_dry_run", []


def por_resolver(ficha: Ficha, complemento: bool = False) -> list[str]:
    """As chaves que a segunda volta deve trazer.

    Por omissão, só o que **bloqueia**: obrigatórios em falta, inválidos, os
    dois lados de cada contradição, e os campos críticos que ainda estão
    apenas indicados e por isso não deixam a loja passar a produção.

    Os campos de complemento entram só com `complemento=True`. Entravam
    sempre, e uma segunda volta de cinquenta perguntas não é uma segunda
    volta: é a primeira outra vez, e volta vazia pela mesma razão. O
    complemento não bloqueia nada -- sem resposta o assistente escala, que é
    o comportamento seguro -- e pede-se quando houver espaço para o pedir.
    """
    resultados = avaliar(ficha)
    chaves = [k for k, r in resultados.items() if r.estado in BLOQUEIA]
    for conflito in contradicoes(ficha):
        chaves.extend(conflito.campos)
    chaves.extend(criticos_por_confirmar(ficha))
    valores = ficha.utilizaveis()
    for campo in CAMPOS:
        if not complemento or campo.fase != "complemento" or not campo.apresentado:
            continue
        if ficha.estado(campo.chave) != "desconhecido":
            continue
        if campo.condicao is not None and not campo.condicao.ativa(valores):
            continue
        chaves.append(campo.chave)
    vistos: list[str] = []
    for chave in chaves:
        if chave not in vistos and chave in POR_CHAVE:
            vistos.append(chave)
    return vistos


def metricas(ficha: Ficha) -> dict[str, int | str]:
    """Uma linha por corrida, para melhorar a admissão do cliente seguinte.

    Sem objetivos numéricos inventados: são só os números que existem. Os dois
    que interessam mais -- quanto tempo o cliente levou e quanto tempo levou a
    revisão -- não se instrumentam, perguntam-se, e ficam no SOP.
    """
    resultados = avaliar(ficha)
    conta: dict[str, int] = {r: 0 for r in RESULTADOS}
    for resultado in resultados.values():
        conta[resultado.estado] += 1
    estagio, _ = prontidao(ficha)
    return {
        "loja": ficha.loja,
        "estagio": estagio,
        "campos": len(resultados),
        **conta,
        "contradicoes": len(contradicoes(ficha)),
        "criticos_por_confirmar": len(criticos_por_confirmar(ficha)),
        "perguntas_no_seguimento": len(por_resolver(ficha)),
        "perguntas_com_complemento": len(por_resolver(ficha, complemento=True)),
    }
