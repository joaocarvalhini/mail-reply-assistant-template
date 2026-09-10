"""Qual é o fornecedor de correio desta instalação.

Camada 3. Existe uma função e uma constante: quem precisa de um adaptador
chama `criar(cfg)` e não importa nenhum adaptador pelo nome.

Porque não é um `import` direto: o contrato em `nucleo/protocolos.py`
dizia que trocar de fornecedor era "uma linha em passagem.main()", mas
havia sete sítios a fazer `Graph(cfg)` à mão. A costura estava desenhada
e não estava ligada -- e uma costura que ninguém usa não é uma costura,
é uma intenção.

Escrever um adaptador novo continua a ser o trabalho descrito em
`docs/template/como-acrescentar-um-fornecedor.md`. O que muda é o fim:
uma entrada neste dicionário, e `FORNECEDOR=<nome>` no .env.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - só para os tipos
    from nucleo.config import Config
    from nucleo.protocolos import Correio


def _outlook() -> type:
    """Importado aqui dentro, e não no topo, para um fornecedor novo não
    obrigar a carregar o msal de outro."""
    from correio.outlook import Graph

    return Graph


def _falso() -> type:
    """O dublê, pela mesma porta que os adaptadores a sério.

    Está no dicionário e não escondido nos testes porque é assim que uma loja
    de ensaio se põe a correr: `FORNECEDOR=falso` no ambiente dela, e a
    passagem inteira corre sem rede, sem caixa e sem custo.
    """
    from correio.falso import CorreioDeEnsaio

    return CorreioDeEnsaio


# O nome que vai no .env → a função que devolve a classe do adaptador.
# Um fornecedor novo é uma linha aqui.
FORNECEDORES: dict[str, object] = {
    "outlook": _outlook,
    "falso": _falso,
}

# Quais destes nomes não falam com ninguém. Uma instalação que os escolha tem
# de estar em simulação -- ver confirmar_costuras() em passagem.py, que é onde
# a regra é aplicada, no arranque e antes de haver custo nenhum.
DUBLES = frozenset({"falso"})


def criar(cfg: Config) -> Correio:
    """O adaptador desta instalação, escolhido por `cfg.fornecedor`.

    Falha com uma mensagem em vez de um KeyError: quem escreve um nome
    errado no .env está a instalar, e a lista de nomes válidos é o que
    lhe falta ver nesse momento.
    """
    carregar = FORNECEDORES.get(cfg.fornecedor)
    if carregar is None:
        conhecidos = ", ".join(sorted(FORNECEDORES))
        sys.exit(
            f"FORNECEDOR={cfg.fornecedor!r} não existe. Conhecidos: {conhecidos}.\n"
            "Para acrescentar outro, ver docs/template/como-acrescentar-um-fornecedor.md"
        )
    return carregar()(cfg)  # type: ignore[operator]
