"""Qual é o fornecedor de IA desta instalação.

Camada 3. O terceiro do mesmo desenho: `correio/` escolhe quem serve o
email, `comercio/` quem serve as encomendas, e isto quem serve o modelo.

A costura existia sem contrato: o `decidir()` já recebia o cliente por
parâmetro -- `cliente: object` -- mas quem o construía escrevia
`anthropic.Anthropic(...)` à mão em quatro sítios, e a forma da API vivia
dentro do motor. Um segundo fornecedor, uma chave por cliente, ou um modelo
diferente por tarefa eram todos alterações ao caminho quente.

Não se chama `modelo/` para não haver duas coisas com o mesmo nome: o
`nucleo/modelo.py` é o motor -- o que se pede ao modelo -- e isto é quem
atende.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - só para os tipos
    from nucleo.config import Config
    from nucleo.protocolos import Modelo


def _anthropic() -> type:
    """Importado aqui dentro, e não no topo, para um fornecedor novo não
    obrigar a carregar o SDK de outro."""
    from ia.anthropic import Anthropic

    return Anthropic


def _falso() -> type:
    """O dublê, pela mesma porta. Ver a nota em correio/__init__.py.

    Não é um segundo fornecedor: não prova que a abstração serve outra API.
    Prova que uma loja corre inteira sem nenhuma.
    """
    from ia.falso import ModeloDeEnsaio

    return ModeloDeEnsaio


# O nome que vai no .env → a função que devolve a classe do adaptador.
# Um fornecedor novo é uma linha aqui.
FORNECEDORES_DE_IA: dict[str, object] = {
    "anthropic": _anthropic,
    "falso": _falso,
}

# Ver correio/__init__.py: a regra é aplicada no arranque, em passagem.py.
DUBLES = frozenset({"falso"})


def criar(cfg: Config) -> Modelo:
    """O adaptador desta instalação, escolhido por `cfg.fornecedor_ia`."""
    carregar = FORNECEDORES_DE_IA.get(cfg.fornecedor_ia)
    if carregar is None:
        conhecidos = ", ".join(sorted(FORNECEDORES_DE_IA))
        sys.exit(
            f"FORNECEDOR_IA={cfg.fornecedor_ia!r} não existe. "
            f"Conhecidos: {conhecidos}."
        )
    return carregar()(cfg)  # type: ignore[operator]
