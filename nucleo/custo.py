"""Estimativa do custo de uma chamada, a partir dos tokens gravados.

Camada 1: não importa nada do projeto. Fica separado do modelo.py de
propósito: o registo.registar() chama isto, e se vivesse ao lado do
decidir() o módulo de armazenamento passava a arrastar a chamada ao Claude
para o seu grafo de imports.
"""

from __future__ import annotations

import re
from typing import NamedTuple


class Precos(NamedTuple):
    """O que um par (fornecedor, modelo) cobra.

    Os dois primeiros são dólares por milhão de tokens. Os dois últimos são
    multiplicadores **sobre o preço de entrada**, e estão aqui e não em
    constantes globais porque a política de cache é do fornecedor: quem
    revende um modelo pode cobrar a escrita e a leitura de cache a outro
    ritmo, ou não ter cache nenhuma. Um multiplicador global assumia que
    todos cobram como a Anthropic, e essa suposição só se descobre errada
    numa fatura.

    Um fornecedor sem cache escreve `cache_escrita=0.0, cache_leitura=0.0` e
    o cálculo sai certo sozinho, porque os contadores desses tokens vêm a
    zero -- ver a nota sobre contagem em `custo_estimado`.
    """

    entrada: float
    saida: float
    cache_escrita: float
    cache_leitura: float

# Dólares por milhão de tokens, por modelo. Os multiplicadores de cache são
# os da tabela de preços da Anthropic: leitura 0,1x do preço de entrada,
# escrita 1,25x com TTL de 5 minutos e 2x com TTL de 1 hora (usamos 1 hora --
# ver a nota em _chamar()).
#
# Isto serve só para estimar o custo no registo local, para se poder comparar
# antes/depois de uma alteração sem esperar pela fatura. Não é faturação: se
# os preços mudarem, este número fica desatualizado em silêncio -- confirmar
# na página de preços da Anthropic antes de tirar conclusões de um valor
# absoluto. As comparações relativas (antes vs. depois) continuam válidas.
#
# O Sonnet 5 esteve a 2,00/10,00 em preço de lançamento até 31/08/2026 e
# passou a 3,00/15,00 a 01/09. A tabela ficou com o preço antigo durante três
# dias e o registo subestimou o custo real em 50% nesse período, exatamente
# como o parágrafo acima avisava que aconteceria. Corrigido a 03/09/2026, com
# as linhas afetadas recalculadas a partir dos tokens gravados.
# A chave é o par (fornecedor, modelo) e não o nome do modelo sozinho. O preço
# é de quem serve: o mesmo "claude-sonnet-5" servido pela Anthropic, pela AWS
# ou pelo Google tem três tabelas diferentes, e no dia em que houver um segundo
# fornecedor uma tabela indexada só pelo nome dava o preço do primeiro sem o
# dizer. É o mesmo par que fica gravado em cada linha do registo.
# Os multiplicadores de cache da Anthropic: leitura 0,1x do preço de entrada,
# escrita 1,25x com TTL de 5 minutos e 2x com TTL de 1 hora. Usamos 1 hora --
# ver a nota em ia/anthropic.py -- e é por isso que a escrita entra a 2,0.
PRECOS = {
    ("anthropic", "claude-sonnet-5"): Precos(3.00, 15.00, 2.0, 0.1),
    ("anthropic", "claude-haiku-4-5"): Precos(1.00, 5.00, 2.0, 0.1),
    ("anthropic", "claude-opus-5"): Precos(5.00, 25.00, 2.0, 0.1),
}

# As chaves acima são os aliases. Uma instalação que fixe a versão exata --
# que é a prática recomendada -- escreve o id datado, "claude-haiku-4-5-
# 20251001", e esse não estava na tabela: o custo dava 0.0, era gravado a
# zero em cada linha do registo, e o metricas.py imprimia "$0.0000 por
# email" sem um aviso. Ninguém repara num zero.
#
# Corta-se só um sufixo de data (-AAAAMMDD) e nada mais. Um prefixo genérico
# faria "claude-opus-5-1" cair no preço do "claude-opus-5", que é outro
# modelo e outro preço -- um número errado é pior do que nenhum.
_DATA_NO_FIM = re.compile(r"-\d{8}$")


def precos_de(fornecedor: str, modelo: str) -> Precos | None:
    """(entrada, saída) por milhão de tokens, ou None se o par não é
    tarifável. O verificar.py usa isto para avisar no dia da instalação."""
    return (PRECOS.get((fornecedor, modelo))
            or PRECOS.get((fornecedor, _DATA_NO_FIM.sub("", modelo))))


def somar_uso(total: dict, uso: dict) -> dict:
    """Soma o gasto de uma chamada ao acumulado. Devolve o mesmo dicionário.

    Vive aqui, ao lado do custo_estimado(), porque é a mesma aritmética e as
    mesmas quatro chaves disjuntas: quem somar dois `uso` de maneira diferente
    quebra a conta do outro lado.

    Uma corrida do eval.py ou do reprocessar.py são dezenas de chamadas, e o
    que interessa gravar é o total da corrida -- não dezenas de linhas iguais.
    O `latencia_ms` soma-se como os outros, e passa a querer dizer o tempo
    total gasto dentro do modelo nessa corrida.
    """
    for chave, valor in uso.items():
        total[chave] = total.get(chave, 0) + valor
    return total


def custo_estimado(fornecedor: str, modelo: str, uso: dict) -> float:
    """Custo em dólares de um email, a partir dos tokens que a API reportou.

    **Os quatro contadores são disjuntos, e é isso que impede dupla
    contagem.** É o contrato que qualquer adaptador de IA tem de cumprir (ver
    `nucleo/protocolos.Modelo`):

        entrada          tokens de entrada que **não** foram lidos da cache
                         nem escritos para ela
        cache_escrita    tokens que entraram para a cache nesta chamada
        cache_leitura    tokens servidos a partir da cache
        saida            tokens gerados

    A entrada total de uma chamada é a soma dos três primeiros, e por isso
    somam-se aqui sem subtrair nada. Um adaptador que reporte `entrada` já a
    incluir os tokens de cache faz esta conta pagar duas vezes os mesmos
    tokens -- tem de os separar antes de devolver o `uso`.

    Devolve 0.0 para um par que não esteja na tabela -- é melhor não mostrar
    custo nenhum do que mostrar um número inventado com o preço do modelo
    errado, ou com o preço que outro fornecedor cobra pelo mesmo modelo.
    """
    precos = precos_de(fornecedor, modelo)
    if not precos:
        return 0.0
    return (
        uso.get("entrada", 0) * precos.entrada
        + uso.get("cache_escrita", 0) * precos.entrada * precos.cache_escrita
        + uso.get("cache_leitura", 0) * precos.entrada * precos.cache_leitura
        + uso.get("saida", 0) * precos.saida
    ) / 1_000_000
