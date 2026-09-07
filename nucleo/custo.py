"""Estimativa do custo de uma chamada, a partir dos tokens gravados.

Camada 1: não importa nada do projeto. Fica separado do modelo.py de
propósito: o registo.registar() chama isto, e se vivesse ao lado do
decidir() o módulo de armazenamento passava a arrastar a chamada ao Claude
para o seu grafo de imports.
"""

from __future__ import annotations

import re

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
PRECOS = {
    "claude-sonnet-5": (3.00, 15.00),
    "claude-haiku-4-5": (1.00, 5.00),
    "claude-opus-5": (5.00, 25.00),
}
_MULT_CACHE_ESCRITA_1H = 2.0
_MULT_CACHE_LEITURA = 0.1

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


def precos_de(modelo: str) -> tuple[float, float] | None:
    """(entrada, saída) por milhão de tokens, ou None se o modelo não é
    tarifável. O verificar.py usa isto para avisar no dia da instalação."""
    return PRECOS.get(modelo) or PRECOS.get(_DATA_NO_FIM.sub("", modelo))


def custo_estimado(modelo: str, uso: dict) -> float:
    """Custo em dólares de um email, a partir dos tokens que a API reportou.

    Devolve 0.0 para um modelo que não esteja na tabela -- é melhor não
    mostrar custo nenhum do que mostrar um número inventado com o preço do
    modelo errado.
    """
    precos = precos_de(modelo)
    if not precos:
        return 0.0
    entrada, saida = precos
    return (
        uso.get("entrada", 0) * entrada
        + uso.get("cache_escrita", 0) * entrada * _MULT_CACHE_ESCRITA_1H
        + uso.get("cache_leitura", 0) * entrada * _MULT_CACHE_LEITURA
        + uso.get("saida", 0) * saida
    ) / 1_000_000
