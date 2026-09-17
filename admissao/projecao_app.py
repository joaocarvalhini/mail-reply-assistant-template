"""Projeção de `admissao/campos.py` para o dashboard: `app/content/campos.json`.

O dashboard é mais uma projeção da tabela de campos — não se redefinem campos
em React (BETA-ARCHITECTURE.md §3.9). Este módulo é o único escritor do
ficheiro consumido pela app:

    python -m admissao.projecao_app              # escreve app/content/campos.json
    python -m admissao.projecao_app --verificar  # sai 1 se a projeção estiver velha

A saída é determinística (sem carimbos, chaves ordenadas): a paridade é
byte-a-byte, e o teste é `test_projecao_app.py`. Sem esse teste, a projeção
não entra — é o que impede o drift silencioso entre o domínio Python e o
dashboard.

Só sai o que o dashboard precisa para renderizar e validar: pergunta, tipo,
fase, obrigação, condição, escolhas, exemplo, ajuda, criticidade e bloco.
`destino` e `insercao` são mecânica do gerador e ficam de fora — o dashboard
não gera ficheiros de loja.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from admissao.campos import BLOQUEANTES, CAMPOS

VERSAO = "campos/1"

DESTINO = Path(__file__).resolve().parent.parent / "app" / "content" / "campos.json"


def _condicao(campo) -> dict | None:
    if campo.condicao is None:
        return None
    igual = campo.condicao.igual
    return {
        "campo": campo.condicao.campo,
        "igual": list(igual) if isinstance(igual, tuple) else igual,
        "diferente": campo.condicao.diferente,
    }


def projetar() -> dict:
    return {
        "versao": VERSAO,
        "bloqueantes": list(BLOQUEANTES),
        "campos": [
            {
                "chave": c.chave,
                "seccao": c.seccao,
                "tipo": c.tipo,
                "pergunta": c.pergunta,
                "fase": c.fase,
                "obrigatorio": c.obrigatorio,
                "condicao": _condicao(c),
                "escolhas": list(c.escolhas),
                "exemplo": c.exemplo,
                "ajuda": c.ajuda,
                "critico": c.critico,
                "sensivel": c.sensivel,
                "derivado": c.derivado,
                "bloco": c.bloco,
            }
            for c in CAMPOS
        ],
    }


def render() -> str:
    return json.dumps(projetar(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--verificar", action="store_true",
                        help="compara com o ficheiro existente, sem escrever")
    parser.add_argument("destino", nargs="?", type=Path, default=DESTINO)
    args = parser.parse_args(argv)

    conteudo = render()
    if args.verificar:
        if not args.destino.exists() or args.destino.read_text(encoding="utf-8") != conteudo:
            print(f"{args.destino}: projeção desatualizada — corre "
                  f"`python -m admissao.projecao_app`", file=sys.stderr)
            return 1
        return 0
    args.destino.parent.mkdir(parents=True, exist_ok=True)
    args.destino.write_text(conteudo, encoding="utf-8")
    print(f"{args.destino}: {len(projetar()['campos'])} campos projetados")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
