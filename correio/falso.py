"""Um fornecedor de correio falso, para testar sem rede nem conta.

Camada 3. Vive no pacote e não no ficheiro de testes de propósito: é
parte do que o template entrega. Quem escrever um adaptador novo testa-o
contra os mesmos testes que este passa, e quem escrever código que usa o
Correio não precisa de uma caixa real para o exercitar.

Cada método aceita um valor de retorno *ou* uma excepção, para os ramos
de erro serem tão fáceis de testar como os de sucesso. Tudo o que é
chamado fica em self.chamadas, por ordem.

Alguns métodos são emprestados ao adaptador real (por_message_id,
mensagens_do_fio, consegue_ler_caixa): o que eles fazem é montar um
$filter e classificar a resposta, e é isso mesmo que se quer exercitar.
O que o falso substitui é só o transporte, no _pedir.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from correio.outlook import Graph

if TYPE_CHECKING:  # pragma: no cover - só para os tipos
    from nucleo.config import Config

class CorreioFalso:
    """Dublê de Graph. Cada método aceita uma exceção para levantar em vez do
    resultado normal -- o que chega mais perto de como cada chamada real
    falha (RuntimeError com o código HTTP no texto). self.chamadas regista
    tudo o que foi invocado, na ordem, para os testes verificarem o que
    processar() decidiu chamar.
    """

    # Estático de verdade em Graph; delega em vez de duplicar a conversão.
    _converter = staticmethod(Graph._converter)
    # Emprestados ao adaptador real, como o _converter. O que estes fazem é
    # montar um $filter e classificar a resposta, e é isso mesmo que se quer
    # exercitar; o que o falso substitui é só o transporte, no _pedir.
    consegue_ler_caixa = Graph.consegue_ler_caixa
    por_message_id = Graph.por_message_id
    mensagens_do_fio = Graph.mensagens_do_fio
    listar_pasta = Graph.listar_pasta
    verificar_ligacao = Graph.verificar_ligacao

    def __init__(
        self,
        resultado: Exception | None = None,
        detalhe: Exception | None = None,
        anexos: list[dict] | Exception | None = None,
        conteudo_anexo: bytes | Exception = b"",
        historico: list[dict] | Exception | None = None,
        rascunho_id: str = "AAMk-fake",
        criar_rascunho: Exception | None = None,
        marcar: Exception | None = None,
        detalhe_rascunho: dict | None | Exception = "omisso",
        pedir_respostas: dict[str, dict] | None = None,
        novas: list[dict] | Exception | None = None,
        token: Exception | None = None,
    ) -> None:
        # `resultado`: usado só por verificar_restricao_diaria() via _pedir()
        # -- None simula sucesso (200, a caixa foi lida, o cenário mau).
        self._resultado = resultado
        self._detalhe = detalhe
        self._anexos = anexos if anexos is not None else []
        self._conteudo_anexo = conteudo_anexo
        self._historico = historico if historico is not None else []
        self._rascunho_id = rascunho_id
        self._erro_criar_rascunho = criar_rascunho
        self._erro_marcar = marcar
        # "omisso" (sentinela) em vez de None, porque None é uma resposta
        # válida de detalhe_rascunho() (mensagem apagada).
        self._detalhe_rascunho = detalhe_rascunho
        self._pedir_respostas = pedir_respostas or {}
        self._novas = novas
        self._erro_token = token
        # Só usado para montar URLs em chamadas que o dublê não intercepta
        # diretamente (buscar_email(), resposta_real() em medir_deriva.py) --
        # o conteúdo não importa, _pedir() decide a resposta pelo $filter.
        self.base = "https://graph.example/v1.0/me"
        self.chamadas: list[tuple[object, ...]] = []

    def _token(self) -> str:
        """O outro lado do transporte, a par do _pedir.

        Faltava, e não se via: o único método emprestado que o chama é o
        verificar_ligacao, e esse não era chamado por ninguém. Agora que o
        verificar.py passou a usá-lo em vez de refazer o pedido à mão, um
        falso sem _token dava AttributeError em vez do erro que se quer
        testar. `token` levanta, para o ramo de autenticação falhada ser tão
        fácil de exercitar como os outros.
        """
        self.chamadas.append(("_token",))
        if self._erro_token is not None:
            raise self._erro_token
        return "token-falso"

    def _pedir(self, metodo: str, url: str, **kw: object) -> dict:
        self.chamadas.append(("_pedir", metodo))
        if self._resultado is not None:
            raise self._resultado
        # Deixa configurar respostas diferentes por chave (ex.: um message_id
        # ou conversation_id), procurada dentro do $filter do pedido -- usado
        # por comparar_gravado(), que faz duas procuras diferentes na mesma
        # chamada (por internetMessageId, depois por conversationId).
        filtro = str((kw.get("params") or {}).get("$filter", ""))
        for chave, resposta in self._pedir_respostas.items():
            if chave in filtro:
                return resposta
        return {"value": [{"id": "x"}]}

    def novas(self, desde: str) -> list[dict]:
        """Faltava. Durante meses este dublê não teve novas() nenhum e a
        suite continuou verde -- foi o teste de conformidade que o
        encontrou, e é por isso que ele existe."""
        self.chamadas.append(("novas", desde))
        if isinstance(self._novas, Exception):
            raise self._novas
        return list(self._novas or [])

    def detalhe(self, msg: dict, max_body: int) -> dict:
        self.chamadas.append(("detalhe", msg["message_id"]))
        if isinstance(self._detalhe, Exception):
            raise self._detalhe
        msg.setdefault("corpo", "")
        msg.setdefault("cabecalhos", [])
        return msg

    def anexos(self, msg: dict) -> list[dict]:
        self.chamadas.append(("anexos", msg["message_id"]))
        if isinstance(self._anexos, Exception):
            raise self._anexos
        return list(self._anexos)

    def conteudo_anexo(self, msg: dict, anexo_id: str) -> bytes:
        self.chamadas.append(("conteudo_anexo", anexo_id))
        if isinstance(self._conteudo_anexo, Exception):
            raise self._conteudo_anexo
        return self._conteudo_anexo

    def historico(self, msg: dict, quantas: int, max_chars: int) -> list[dict]:
        self.chamadas.append(("historico", msg["message_id"]))
        if isinstance(self._historico, Exception):
            raise self._historico
        return list(self._historico)

    def criar_rascunho(self, message_id: str, corpo_html: str) -> str:
        self.chamadas.append(("criar_rascunho", message_id, corpo_html))
        if self._erro_criar_rascunho is not None:
            raise self._erro_criar_rascunho
        return self._rascunho_id

    def marcar(self, msg: dict, *categorias: str) -> None:
        # Uma entrada por categoria, para os testes antigos (que esperam
        # ("marcar", id, "Precisa de humano")) continuarem a ler-se bem quando
        # a chamada real leva também o tipo de caso e a urgência.
        for categoria in categorias:
            self.chamadas.append(("marcar", msg["message_id"], categoria))
        if self._erro_marcar is not None:
            raise self._erro_marcar

    def detalhe_rascunho(self, rascunho_id: str) -> dict | None:
        self.chamadas.append(("detalhe_rascunho", rascunho_id))
        if isinstance(self._detalhe_rascunho, Exception):
            raise self._detalhe_rascunho
        if self._detalhe_rascunho == "omisso":
            return None
        return self._detalhe_rascunho


# ─────────────────────────────────────────────────────────────────────────────
# O mesmo dublê, na forma que uma fábrica sabe construir
# ─────────────────────────────────────────────────────────────────────────────

# Onde uma loja de ensaio guarda a caixa de entrada dela. Fica em fixtures/,
# ao lado das imagens que os casos de ensaio já usam, e não em knowledge/ nem
# em prompt/: não é conteúdo que o modelo possa citar, é material de teste.
CAIXA_DE_ENSAIO = "caixa.json"

# O que uma mensagem precisa de ter para atravessar a passagem. Uma caixa de
# ensaio escrita à mão não tem de as escrever todas -- escrever doze chaves
# para exercitar uma é como se perde a vontade de escrever casos.
_OMISSOES: dict[str, object] = {
    "id": "ensaio-1",
    "message_id": "<ensaio-1@ensaio.invalid>",
    "conversation_id": "conversa-de-ensaio-1",
    "assunto": "",
    "de": "cliente@ensaio.invalid",
    "nome": "Cliente de Ensaio",
    "para": [],
    "cc": [],
    "recebido": "2026-01-01T09:00:00Z",
    "categorias": [],
    "cabecalhos": [],
    "corpo": "",
}


def caixa_de_ensaio(cfg: Config) -> list[dict]:
    """As mensagens que esta loja de ensaio tem na caixa. [] se não tiver.

    Vem de um ficheiro da loja e não de um parâmetro: uma fábrica passa `cfg`
    e mais nada, e a caixa tem de ser da loja -- duas lojas de ensaio na mesma
    máquina não podem ver as mesmas mensagens, que é precisamente o que estas
    lojas existem para provar.
    """
    ficheiro = Path(cfg.raiz) / "fixtures" / CAIXA_DE_ENSAIO
    if not ficheiro.is_file():
        return []
    mensagens = json.loads(ficheiro.read_text(encoding="utf-8"))
    return [{**_OMISSOES, **m} for m in mensagens]


class CorreioDeEnsaio(CorreioFalso):
    """O CorreioFalso ligado a uma loja, para as fábricas o poderem servir.

    O CorreioFalso recebe por parâmetro o que há-de devolver, que é o que um
    teste quer. Uma fábrica não tem parâmetros para dar: tem `cfg`. Esta
    classe é a tradução entre as duas coisas, e mais nada -- todo o
    comportamento continua a ser o do dublê, que é o que os testes de
    conformidade já exercitam.

    Não filtra pelo cursor, ao contrário de um adaptador a sério: a caixa de
    ensaio é o que o ficheiro diz, sempre. Quem impede a passagem seguinte de
    repetir trabalho é o ja_processado(), pelo message_id -- e ver isso
    acontecer numa loja de ensaio é melhor do que não ver.
    """

    def __init__(self, cfg: Config) -> None:
        super().__init__(novas=caixa_de_ensaio(cfg))
        self.cfg = cfg

