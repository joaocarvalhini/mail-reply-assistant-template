"""Qual é a plataforma de comércio desta instalação.

Camada 3. Espelha o `correio/__init__.py`, e é espelho de propósito: as
duas costuras têm o mesmo desenho, e quem aprendeu uma sabe a outra.

Porque não é um `import` direto: o contrato em `nucleo/protocolos.py`
descreve o que uma plataforma nova (WooCommerce, PrestaShop) teria de
fornecer, mas havia quatro sítios a fazer `Shopify(cfg)` à mão. Uma
plataforma nova obrigava a tocar na raiz de composição, no verificar, no
reprocessar e no medir_deriva -- e uma costura que ninguém usa não é uma
costura, é uma intenção.

Escrever um adaptador novo é o trabalho descrito em
`docs/template/como-acrescentar-uma-plataforma-de-comercio.md`. O que muda
é o fim: uma entrada neste dicionário, e `PLATAFORMA=<nome>` no .env.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - só para os tipos
    from nucleo.config import Config
    from nucleo.protocolos import Comercio


def _shopify() -> type:
    """Importado aqui dentro, e não no topo, para uma plataforma nova não
    obrigar a carregar as dependências de outra."""
    from comercio.shopify import Shopify

    return Shopify


def _falsa() -> type:
    """O dublê, pela mesma porta. Ver a nota em correio/__init__.py."""
    from comercio.falsa import ComercioDeEnsaio

    return ComercioDeEnsaio


# O nome que vai no .env → a função que devolve a classe do adaptador.
# Uma plataforma nova é uma linha aqui.
PLATAFORMAS: dict[str, object] = {
    "shopify": _shopify,
    "falsa": _falsa,
}

# Ver correio/__init__.py: a regra é aplicada no arranque, em passagem.py.
DUBLES = frozenset({"falsa"})


def criar(cfg: Config) -> Comercio:
    """O adaptador desta instalação, escolhido por `cfg.plataforma`.

    Falha com uma mensagem em vez de um KeyError: quem escreve um nome
    errado no .env está a instalar, e a lista de nomes válidos é o que
    lhe falta ver nesse momento.
    """
    carregar = PLATAFORMAS.get(cfg.plataforma)
    if carregar is None:
        conhecidas = ", ".join(sorted(PLATAFORMAS))
        sys.exit(
            f"PLATAFORMA={cfg.plataforma!r} não existe. Conhecidas: {conhecidas}.\n"
            "Para acrescentar outra, ver "
            "docs/template/como-acrescentar-uma-plataforma-de-comercio.md"
        )
    return carregar()(cfg)  # type: ignore[operator]
