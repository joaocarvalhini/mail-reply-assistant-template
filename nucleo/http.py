"""Retentativa partilhada pelos dois clientes HTTP.

Camada 1: não importa nada do projeto.
"""

from __future__ import annotations

import time
from collections.abc import Callable

import httpx


# Partilhado por Graph._pedir() e Shopify._procurar(). Um 429 ou 5xx é
# transitório -- limite de taxa, o servidor a reiniciar -- e vale a pena
# tentar outra vez. Um 4xx que não seja 429 (token inválido, pedido mal
# formado) é permanente: insistir não resolve, e cada tentativa a mais só
# atrasa o erro real a aparecer.
_HTTP_TRANSITORIO = {429, 500, 502, 503, 504}


_ESPERA_MAXIMA_RETRY_AFTER = 60.0


def _com_retentativa(pedido: Callable[[], httpx.Response], tentativas: int = 3) -> httpx.Response:
    espera = 1.0
    for tentativa in range(tentativas):
        r = pedido()
        ultima = tentativa == tentativas - 1
        if r.status_code not in _HTTP_TRANSITORIO or ultima:
            return r
        # O 429 costuma vir com Retry-After; sem ele, espera exponencial.
        atraso = espera
        cabecalho = r.headers.get("retry-after", "")
        if r.status_code == 429 and cabecalho.isascii() and cabecalho.isdigit():
            # Um Retry-After acima do limite (ou de milhares de dígitos, que dá
            # infinito) não suspende uma passagem nem rebenta o sleep, e voltar a
            # pedir antes do prazo do servidor só gastaria as tentativas: devolve-se
            # o 429 para quem chama decidir.
            atraso = float(cabecalho)
            if atraso > _ESPERA_MAXIMA_RETRY_AFTER:
                return r
        time.sleep(atraso)
        espera *= 2
    return r
