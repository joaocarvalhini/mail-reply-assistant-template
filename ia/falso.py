"""Um fornecedor de IA falso, para correr uma loja sem rede, sem chave e sem
custo.

Camada 3. É o terceiro dublê do mesmo desenho: `correio/falso.py` substitui
quem serve o email, `comercio/falsa.py` quem serve as encomendas, e isto quem
serve o modelo. Vive no pacote e não no ficheiro de testes pela mesma razão
que os outros dois: é parte do que o template entrega.

**Não é um segundo fornecedor.** Não prova que a abstração serve outra API --
isso só se prova com uma API a sério. O que isto permite é pôr uma loja de
ensaio a correr a passagem inteira -- triagem, decisão, registo -- no CI e
numa máquina sem credenciais nenhumas, que é a única forma de provar que duas
lojas não se misturam sem gastar um cêntimo nem falar com ninguém.

Decide sempre **escalar**, e isso é uma decisão de segurança e não preguiça:
um dublê nunca pode produzir texto que se pareça com uma resposta a um
cliente. Escalar com o corpo vazio é o que o próprio sistema faz na dúvida, e
é o único resultado que não tem como ser confundido com trabalho a sério.

Os tokens que reporta são derivados do tamanho do pedido, e não zero: com
zeros, uma corrida de ensaio não exercitava a gravação de consumo nem a
aritmética do custo. O custo sai a 0,00 na mesma, e por si só -- o par
("falso", modelo) não está na tabela de preços do nucleo/custo.py, que é
exatamente o que deve acontecer a um fornecedor que não fatura nada.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - só para os tipos
    from nucleo.config import Config

# O que fica no `motivo` de cada decisão. Aparece no registo e no log de quem
# correr uma loja de ensaio, e diz porque é que a loja escala tudo.
MOTIVO = "adaptador de ensaio: nenhum modelo foi consultado"

# Três caracteres por token. É a mesma aproximação que o verificar.py e o
# criar_loja.py usam quando não podem contar a sério, e está aqui para os
# números de uma loja de ensaio serem da mesma ordem dos de uma loja real.
CARACTERES_POR_TOKEN = 3


def _vazio(propriedade: dict) -> object:
    """O valor neutro do tipo que o esquema pede.

    A resposta é construída a partir do esquema recebido e não de uma
    constante, para este dublê servir qualquer chamada do projeto -- o núcleo,
    a classificação do aprender.py, a composição das perguntas -- sem ter de
    conhecer nenhuma delas pelo nome.
    """
    tipo = propriedade.get("type")
    if tipo == "array":
        return []
    if tipo == "object":
        return {}
    if tipo in ("integer", "number"):
        return 0
    if tipo == "boolean":
        return False
    return ""


class ModeloDeEnsaio:
    """Dublê de um fornecedor de IA. Não há rede, e não há decisão nenhuma.

    O `cfg` é opcional para um teste o poder construir sem montar uma Config
    inteira; a fábrica passa-o sempre.
    """

    def __init__(self, cfg: Config | None = None) -> None:
        self.modelo = getattr(cfg, "modelo", "modelo-de-ensaio")
        self.chamadas: list[tuple[object, ...]] = []

    def responder(self, *, sistema: str = "", texto: str,
                  esquema: dict | None = None, max_tokens: int,
                  imagens: tuple[dict, ...] = (), cachear: bool = True,
                  timeout: float | None = None) -> tuple[str, dict]:
        self.chamadas.append(("responder", len(sistema), len(texto), bool(esquema)))

        if esquema is None:
            resposta = "ok"
        else:
            dados = {chave: _vazio(prop)
                     for chave, prop in esquema.get("properties", {}).items()}
            # As duas chaves que o motor lê sempre. O corpo fica vazio de
            # propósito: um caso escalado sem texto é o que o sistema faz
            # quando não sabe, e é o que este dublê sabe.
            if "acao" in dados:
                dados["acao"] = "escalar"
            if "motivo" in dados:
                dados["motivo"] = MOTIVO
            resposta = json.dumps(dados, ensure_ascii=False)

        # Os quatro contadores são disjuntos, como manda o contrato Modelo: a
        # entrada não conta o que veio da cache. Com `cachear`, o prefixo
        # conta como leitura; sem ele, entra tudo pela entrada. Escrita de
        # cache é sempre zero -- um dublê não tem cache para escrever.
        prefixo = len(sistema) // CARACTERES_POR_TOKEN
        pedido = len(texto) // CARACTERES_POR_TOKEN
        cacheado = bool(sistema) and cachear
        uso = {
            "entrada": pedido if cacheado else pedido + prefixo,
            "saida": len(resposta) // CARACTERES_POR_TOKEN,
            "cache_escrita": 0,
            "cache_leitura": prefixo if cacheado else 0,
            # Zero, e não um número inventado: não houve chamada nenhuma, e
            # uma latência falsa entraria nas medianas do metricas.py como se
            # fosse tempo real.
            "latencia_ms": 0,
        }
        return resposta, uso

    def contar_tokens(self, *, sistema: str, texto: str) -> int:
        """A mesma aproximação, para o verificar.py poder correr numa loja de
        ensaio sem a chamada gratuita que só a API a sério oferece."""
        self.chamadas.append(("contar_tokens", len(sistema), len(texto)))
        return (len(sistema) + len(texto)) // CARACTERES_POR_TOKEN
