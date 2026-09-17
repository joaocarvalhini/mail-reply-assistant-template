"""Projeções do domínio Python para o dashboard, em `app/content/`.

O dashboard é mais uma projeção do domínio — não se redefinem campos em React
(BETA-ARCHITECTURE.md §3.9). Este módulo é o único escritor dos ficheiros
consumidos pela app:

    app/content/campos.json           a tabela de `admissao/campos.py`
    app/content/onboarding-mapa.json  o mapa onb.* → ficha de `admissao/onboarding.py`

    python -m admissao.projecao_app              # escreve as duas projeções
    python -m admissao.projecao_app --verificar  # sai 1 se alguma estiver velha

A saída é determinística (sem carimbos, chaves ordenadas): a paridade é
byte-a-byte, e o teste é `test_projecao_app.py`. Sem esse teste, a projeção
não entra — é o que impede o drift silencioso entre o domínio Python e o
dashboard.

Da tabela de campos só sai o que o dashboard precisa para renderizar e validar:
pergunta, tipo, fase, obrigação, condição, escolhas, exemplo, ajuda,
criticidade e bloco. `destino` e `insercao` são mecânica do gerador e ficam de
fora — o dashboard não gera ficheiros de loja.

O mapa do onboarding existe por causa do passo 1 do wizard (§7.1): o convite
carrega o `onboarding_id` e o passo chega pré-preenchido com as respostas já
dadas. Quem pré-preenche é o control plane, em JS, e o mapa não podia ser
reescrito à mão lá — seria a segunda definição da mesma coisa, a divergir em
silêncio. Só as entradas `direto` levam valor para o dashboard: `transformado`
depende de funções Python que não se projetam, e `sem_destino` não tem para
onde ir. Nenhuma das duas é adivinhada — é a mesma regra do módulo de origem.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from admissao.campos import BLOQUEANTES, CAMPOS
from admissao.onboarding import DA_EQUIPA, MAPA, NOTA_FREQUENCIA_URGENTE

VERSAO = "campos/1"
VERSAO_ONBOARDING = "onboarding-mapa/1"

_CONTENT = Path(__file__).resolve().parent.parent / "app" / "content"
DESTINO = _CONTENT / "campos.json"
DESTINO_ONBOARDING = _CONTENT / "onboarding-mapa.json"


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


def projetar_onboarding() -> dict:
    """O mapa onb.* → ficha, tal como o control plane o consome.

    `categoria` é a sentença do módulo de origem, inalterada. O dashboard
    aplica só `direto`; `transformado` e `sem_destino` saem na projeção para o
    consumidor saber que a resposta existe e que ninguém a inventou, não para
    a mapear. `consumido_por` marca a resposta que entra na ficha pela
    transformação de outra — nunca se aplica sozinha.
    """
    return {
        "versao": VERSAO_ONBOARDING,
        "da_equipa": dict(sorted(DA_EQUIPA.items())),
        "nota_frequencia_urgente": NOTA_FREQUENCIA_URGENTE,
        "entradas": {
            chave: {
                "categoria": entrada.categoria,
                "destinos": list(entrada.destinos),
                "consumido_por": entrada.consumido_por,
                "nota": entrada.nota,
            }
            for chave, entrada in sorted(MAPA.items())
        },
    }


def _render(dados: dict) -> str:
    return json.dumps(dados, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def render() -> str:
    return _render(projetar())


def render_onboarding() -> str:
    return _render(projetar_onboarding())


# Cada projeção: destino, conteúdo e a linha que se imprime depois de escrever.
def _projecoes() -> list[tuple[Path, str, str]]:
    campos = projetar()
    onboarding = projetar_onboarding()
    return [
        (DESTINO, _render(campos), f"{len(campos['campos'])} campos projetados"),
        (DESTINO_ONBOARDING, _render(onboarding),
         f"{len(onboarding['entradas'])} entradas de onboarding projetadas"),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--verificar", action="store_true",
                        help="compara com os ficheiros existentes, sem escrever")
    args = parser.parse_args(argv)

    if args.verificar:
        # Todas as projeções são verificadas, e não só a primeira a falhar: uma
        # mensagem por ficheiro velho poupa uma segunda volta.
        velhas = [
            destino for destino, conteudo, _ in _projecoes()
            if not destino.exists() or destino.read_text(encoding="utf-8") != conteudo
        ]
        for destino in velhas:
            print(f"{destino}: projeção desatualizada — corre "
                  f"`python -m admissao.projecao_app`", file=sys.stderr)
        return 1 if velhas else 0

    for destino, conteudo, resumo in _projecoes():
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(conteudo, encoding="utf-8")
        print(f"{destino}: {resumo}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
