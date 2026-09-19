"""Anthropic — o adaptador de IA que o projeto usa.

Camada 3. Tudo o que é forma da API da Anthropic vive aqui e em mais lado
nenhum: os blocos de sistema com `cache_control`, o `output_config` com o
esquema, o `thinking` desligado, os nomes dos campos de `usage`.

Estava dentro do `nucleo/modelo.py`, que é o motor. Enquanto lá esteve, o
núcleo conhecia um fornecedor pelo nome -- e "escolher o modelo por tarefa",
"trazer a tua própria chave" ou "um segundo fornecedor" eram todos
alterações ao caminho quente.

O que **não** vive aqui: o que se pede ao modelo. O prompt, o esquema e o
texto do email são do motor, e são iguais em qualquer fornecedor.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

import anthropic

if TYPE_CHECKING:  # pragma: no cover - só para os tipos
    from nucleo.config import Config

# Segundos até desistir de uma chamada. Era o mesmo valor repetido em seis
# ficheiros; passa a estar escrito uma vez.
TIMEOUT = 60.0


class Anthropic:
    """Fala com a API da Anthropic e devolve o que o motor pediu.

    O construtor não vai à rede: guarda a chave e o nome do modelo. É o que
    permite instanciá-lo num teste sem dublê nenhum.
    """

    def __init__(self, cfg: Config) -> None:
        self.modelo = cfg.modelo
        self.cliente = anthropic.Anthropic(api_key=cfg.api_key, timeout=TIMEOUT)

    def responder(self, *, sistema: str = "", texto: str,
                  esquema: dict | None = None, max_tokens: int,
                  imagens: tuple[dict, ...] = (), cachear: bool = True,
                  timeout: float | None = None) -> tuple[str, dict]:
        """Uma chamada. Devolve (o texto da resposta, o que ela gastou).

        O `uso` vem com as chaves que o registo grava -- entrada, saida,
        cache_escrita, cache_leitura, latencia_ms -- e não com os nomes da
        Anthropic. Traduzir aqui é o que impede o resto do sistema de ganhar
        `cache_creation_input_tokens` no vocabulário.

        `cachear=False` para instruções curtas que não se repetem entre
        chamadas: marcar para cache um prefixo que ninguém vai reler não
        poupa nada e cria uma entrada a mais. O `esquema=None` é para quem só
        quer texto -- a verificação da chave, por exemplo.
        """
        # As imagens ficam na mensagem do utilizador, nunca no prefixo de
        # sistema: mudam a cada email, ao contrário da base de conhecimento.
        if imagens:
            conteudo: object = [
                {"type": "text", "text": texto},
                *(
                    {"type": "image", "source": {
                        "type": "base64", "media_type": img["media_type"], "data": img["data"],
                    }}
                    for img in imagens
                ),
            ]
        else:
            conteudo = texto
        # O que o pedido tem depende do que foi pedido: um sistema vazio não
        # leva bloco nenhum, e sem esquema pede-se texto e não JSON.
        opcoes: dict = {}
        if sistema:
            bloco: dict = {"type": "text", "text": sistema}
            if cachear:
                # A base de conhecimento é o prefixo de todas as chamadas e
                # não muda durante a passagem: marcá-la para cache paga-se ao
                # segundo uso.
                #
                # ttl="1h" e não o de 5 minutos por omissão: medido sobre os
                # timestamps reais de produção (26-30/08/2026, 171 emails), o
                # intervalo mediano entre emails que chegam ao modelo é de
                # ~15 minutos. Com 5 minutos, só 25% das chamadas apanhavam a
                # cache quente e 75% reescreviam as ~29K tokens do prefixo a
                # 1,25x; com 1 hora, 89% apanham-na e só 11% escrevem, a 2x.
                # A escrita custa o dobro mas acontece 6x menos vezes. Ver
                # docs/case-study/tripat3s/06-engineering/cost-optimization.md
                # para a medição e a aritmética.
                bloco["cache_control"] = {"type": "ephemeral", "ttl": "1h"}
            opcoes["system"] = [bloco]
        if esquema is not None:
            opcoes["output_config"] = {"format": {"type": "json_schema", "schema": esquema}}
        if timeout is not None:
            opcoes["timeout"] = timeout
        # Cronometra-se só a chamada, não a recolha de contexto que a
        # antecede: o que interessa saber é quanto do tempo de uma passagem é
        # o modelo, para se poder decidir se o esquema ou o max_tokens estão a
        # custar tempo.
        t0 = time.monotonic()
        try:
            resposta = self.cliente.messages.create(  # type: ignore[attr-defined]
                model=self.modelo,
                max_tokens=max_tokens,
                thinking={"type": "disabled"},
                messages=[{"role": "user", "content": conteudo}],
                **opcoes,
            )
        except anthropic.APITimeoutError as exc:
            # O nome do timeout desta biblioteca não atravessa a fronteira do
            # adaptador, pela mesma razão dos nomes dos contadores de tokens:
            # quem chama reconhece o TimeoutError da biblioteca padrão, e só
            # esse. Continua a ser uma Exception, que é o que o caminho
            # quente apanha.
            raise TimeoutError(
                f"sem resposta em {timeout if timeout is not None else TIMEOUT}s"
            ) from exc
        # getattr com omissão: os dublês dos testes não constroem um objeto
        # usage, e não vale a pena obrigá-los a isso só para contar tokens.
        u = getattr(resposta, "usage", None)
        uso = {
            "entrada": int(getattr(u, "input_tokens", 0) or 0),
            "saida": int(getattr(u, "output_tokens", 0) or 0),
            "cache_escrita": int(getattr(u, "cache_creation_input_tokens", 0) or 0),
            "cache_leitura": int(getattr(u, "cache_read_input_tokens", 0) or 0),
            "latencia_ms": round((time.monotonic() - t0) * 1000),
        }
        if getattr(resposta, "stop_reason", "") == "max_tokens":
            # A resposta foi cortada pelo teto de tokens. Não é um contador --
            # é uma marca, e fica fora dos quatro de propósito: quem interpreta
            # o texto (a extração da descoberta) precisa de saber que repetir
            # o pedido dá o mesmo corte, e não outra resposta.
            uso["truncado"] = True
        texto_resposta = next(
            (b.text for b in resposta.content if getattr(b, "type", "") == "text"), ""
        )
        return texto_resposta, uso

    def contar_tokens(self, *, sistema: str, texto: str) -> int:
        """Gratuito, e é a única forma de saber o número a sério: a regra de
        três "caracteres a dividir por 4" subestimava em cerca de 40% neste
        prompt."""
        r = self.cliente.messages.count_tokens(  # type: ignore[attr-defined]
            model=self.modelo,
            system=[{"type": "text", "text": sistema}],
            messages=[{"role": "user", "content": texto}],
        )
        return int(r.input_tokens)
