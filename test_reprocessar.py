"""Testes do reprocessar.py: o fluxo do main, sem rede e sem modelo real.

O reprocessar.py corre dezenas de chamadas ao modelo a mando de quem está a
afinar a loja, e até aqui nenhum teste o exercitava: um erro no fluxo só se
via em produção, a gastar chamadas. Aqui o registo é um SQLite temporário
escrito pelo código do projeto (abrir_db, registar), e o correio, o comércio
e o modelo são dublês. A configuração, a criação dos três adaptadores e o
prompt são substituídos em `assistente`, que é por onde o reprocessar.py os
vai buscar; a triagem, o desembrulhar de formulários, o decidir() e a conta
do consumo são os verdadeiros.

Corre com:  python -m unittest test_reprocessar
"""

from __future__ import annotations

import copy
import io
import json
import re
import unittest
from contextlib import closing, ExitStack, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import assistente as a
import reprocessar
from nucleo.config import Config
from nucleo.custo import custo_estimado

CAIXA = "apoio@loja.pt"

# O que o modelo falso responde, e o que a chamada "custou". Números redondos
# para a conta do custo se poder fazer de cabeça: (100*3 + 50*15) / 1e6.
DECISAO = {"acao": "escalar", "motivo": "sem resposta na base", "corpo": "",
           "categoria": "OUTRO"}
USO = {"entrada": 100, "saida": 50, "cache_escrita": 0, "cache_leitura": 0,
       "latencia_ms": 10}

_ABRIR_EXISTENTE = a.abrir_db_existente


def cfg(db: Path) -> Config:
    return Config(
        api_key="x", tenant_id="x", client_id="x", client_secret="x",
        shopify_store="x.myshopify.com", shopify_client_id="x",
        shopify_client_secret="x",
        mailbox=CAIXA, modelo="claude-sonnet-5",
        knowledge_dir=db.parent / "knowledge",
        blocklist=db.parent / "blocklist.txt",
        db=db, max_body=4000, dry_run=True,
        fio_mensagens=8, fio_chars=400, resolver_identidade=True,
        pre_rascunhos=True, registo_compromissos=True,
        respostas_parciais=True, processar_imagens=True,
        empresa="A Loja", assinatura="Equipa",
        cat_rascunho="IA-Rascunhado", cat_humano="Precisa de humano",
        aviso="--- rascunho automático ---",
        outra_caixa_verificacao="",
    )


def msg(n: int, **over: object) -> dict:
    base: dict[str, object] = {
        "id": f"AAMk-{n}",
        "message_id": f"<m{n}@cliente.example>",
        "conversation_id": f"conv-{n}",
        "assunto": f"Dúvida {n}",
        "de": "cliente@cliente.example",
        "nome": "Ana Silva",
        "para": [CAIXA],
        "cc": [],
        "recebido": f"2026-08-06T1{n}:00:00Z",
        "categorias": [],
        "cabecalhos": [],
        "corpo": "Boa tarde, quando chega a minha encomenda?",
    }
    base.update(over)
    return base


class CorreioDeTeste:
    """Implementa o protocolo Correio, com a caixa num dicionário.

    O CorreioFalso do projeto empresta ao Graph o por_message_id e responde
    a um _pedir() cru; aqui interessa o que o reprocessar.py pede a cada
    método, e não o $filter que o adaptador real monta, por isso a caixa é
    um dicionário message_id -> mensagem. `consultas` guarda os message_id
    pedidos, por ordem; `chamadas`, tudo o resto. Se `falhar_na_consulta`
    for um número, a consulta com esse número (a partir de 1) levanta
    `erro`. Não há aqui nenhuma operação de envio, como no protocolo.
    """

    base = "https://correio.example/v1.0/me"

    def __init__(self, caixa: list[dict] | None = None,
                 falhar_na_consulta: int = 0,
                 erro: Exception | None = None) -> None:
        self._caixa = {m["message_id"]: m for m in (caixa or [])}
        self._falhar_na_consulta = falhar_na_consulta
        self._erro = erro or RuntimeError("Graph 500: falha do servidor")
        self.consultas: list[str] = []
        self.chamadas: list[tuple[object, ...]] = []

    def por_message_id(self, message_id: str, com_link: bool = False) -> dict | None:
        self.consultas.append(message_id)
        if len(self.consultas) == self._falhar_na_consulta:
            raise self._erro
        encontrada = self._caixa.get(message_id)
        # Uma cópia: o desembrulhar dos formulários muta a mensagem no lugar.
        return copy.deepcopy(encontrada) if encontrada is not None else None

    def novas(self, desde: str) -> list[dict]:
        self.chamadas.append(("novas", desde))
        return []

    def detalhe(self, msg: dict, max_body: int) -> dict:
        self.chamadas.append(("detalhe", msg["message_id"]))
        msg.setdefault("corpo", "")
        msg.setdefault("cabecalhos", [])
        return msg

    def historico(self, msg: dict, quantas: int, max_chars: int) -> list[dict]:
        self.chamadas.append(("historico", msg["message_id"]))
        return []

    def anexos(self, msg: dict) -> list[dict]:
        self.chamadas.append(("anexos", msg["message_id"]))
        return []

    def conteudo_anexo(self, msg: dict, anexo_id: str) -> bytes:
        self.chamadas.append(("conteudo_anexo", anexo_id))
        return b""

    def criar_rascunho(self, message_id: str, corpo_html: str) -> str:
        self.chamadas.append(("criar_rascunho", message_id))
        return "rascunho-falso"

    def marcar(self, msg: dict, *categorias: str) -> None:
        self.chamadas.append(("marcar", msg["message_id"], categorias))

    def detalhe_rascunho(self, rascunho_id: str) -> dict | None:
        self.chamadas.append(("detalhe_rascunho", rascunho_id))
        return None

    def mensagens_do_fio(self, conversation_id: str, top: int = 25,
                         com_corpo: bool = False) -> list[dict]:
        self.chamadas.append(("mensagens_do_fio", conversation_id))
        return []

    def listar_pasta(self, pasta: str) -> list[dict]:
        self.chamadas.append(("listar_pasta", pasta))
        return []

    def verificar_ligacao(self) -> None:
        self.chamadas.append(("verificar_ligacao",))

    def consegue_ler_caixa(self, endereco: str) -> str:
        self.chamadas.append(("consegue_ler_caixa", endereco))
        return ""

    def _pedir(self, metodo: str, url: str, **kw: object) -> dict:
        self.chamadas.append(("_pedir", metodo))
        return {}


class ComercioDeTeste:
    """Implementa o protocolo Comercio: só leitura, e sem encomenda nenhuma."""

    base = "https://loja.example"

    def __init__(self) -> None:
        self.chamadas: list[tuple[object, ...]] = []

    def por_numero(self, numero: str) -> list[dict]:
        self.chamadas.append(("por_numero", numero))
        return []

    def por_email(self, email: str) -> list[dict]:
        self.chamadas.append(("por_email", email))
        return []

    def encomenda(self, numero: str, email_remetente: str) -> dict | None:
        self.chamadas.append(("encomenda", numero))
        return None

    def data_entrega(self, order_id: int, fulfillment_id: int) -> str | None:
        self.chamadas.append(("data_entrega", order_id))
        return None

    def _obter_token(self) -> str:
        return "token-falso"

    def link_admin(self, encomenda: dict | None) -> str:
        return ""


class ModeloDeTeste:
    """Implementa o protocolo Modelo, com uma decisão fixa em cada chamada."""

    modelo = "claude-sonnet-5"

    def __init__(self, decisao: dict = DECISAO, uso: dict = USO) -> None:
        self._decisao = decisao
        self._uso = uso
        self.pedidos: list[dict] = []

    def responder(self, *, sistema: str = "", texto: str,
                  esquema: dict | None = None, max_tokens: int,
                  imagens: tuple[dict, ...] = (), cachear: bool = True,
                  timeout: float | None = None) -> tuple[str, dict]:
        self.pedidos.append({"sistema": sistema, "texto": texto})
        return json.dumps(self._decisao), dict(self._uso)

    def contar_tokens(self, *, sistema: str, texto: str) -> int:
        return 0


class BuscarEmail(unittest.TestCase):
    def test_devolve_o_que_o_correio_devolve(self) -> None:
        m = msg(1)
        correio = CorreioDeTeste([m])
        self.assertEqual(reprocessar.buscar_email(correio, m["message_id"]), m)
        self.assertEqual(correio.consultas, [m["message_id"]])

    def test_devolve_none_quando_a_mensagem_ja_nao_esta_na_caixa(self) -> None:
        correio = CorreioDeTeste([msg(1)])
        self.assertIsNone(reprocessar.buscar_email(correio, "<apagada@cliente.example>"))
        self.assertEqual(correio.consultas, ["<apagada@cliente.example>"])


class BaseDoMain(unittest.TestCase):
    """O registo temporário e o _correr(); não tem testes próprios."""

    def setUp(self) -> None:
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.db = Path(pasta.name) / "estado" / "assistente.db"
        self.cfg = cfg(self.db)
        # Cria o registo com o código do projeto (o abrir_db faz a pasta e o
        # esquema), para os testes poderem semeá-lo com o registar().
        a.abrir_db(self.db).close()

    # ── o registo ───────────────────────────────────────────────────────

    def _semear(self, *decisoes: tuple[dict, str, str]) -> None:
        """Grava (mensagem, ação, quando) com o registar() verdadeiro.

        O `em` do registo tem a resolução de um segundo e é por ele que o
        decisoes_com_acao() ordena; fixa-se por decisão para a ordem "mais
        recentes primeiro" não depender de quão depressa o teste corre.
        """
        with closing(a.abrir_db(self.db)) as con:
            for mensagem, acao, em in decisoes:
                with mock.patch("nucleo.registo.agora", return_value=em):
                    a.registar(con, mensagem, acao, "motivo antigo", "")

    def _consumo(self) -> list[tuple]:
        """(ferramenta, chamadas, custo, entrada, saida, ...) por ferramenta,
        lidas por uma ligação à parte: o que está na base, não o que o main
        viu. Só conta consumo de ferramenta (origem != "email"), que é o que
        o reprocessar grava."""
        with closing(a.abrir_db_para_leitura(self.db)) as con:
            return a.consumo_por_ferramenta(con)

    # ── o main ──────────────────────────────────────────────────────────

    def _abrir_existente(self, caminho: Path):
        # O main não fecha a ligação: em Windows um ficheiro aberto impede a
        # pasta temporária de ser apagada. Fecha-se aqui, antes disso.
        con = _ABRIR_EXISTENTE(caminho)
        self.addCleanup(con.close)
        return con

    def _correr(self, *argv: str, correio: CorreioDeTeste,
                modelo: ModeloDeTeste | None = None) -> str:
        """Corre reprocessar.main(argv) e devolve o que imprimiu.

        Deixa passar o que o main levantar (SystemExit incluído).
        """
        self.modelo = modelo or ModeloDeTeste()
        self.comercio = ComercioDeTeste()
        self.criar: dict[str, mock.Mock] = {}
        saida = io.StringIO()
        with ExitStack() as pilha:
            pilha.enter_context(mock.patch.object(a, "saida_utf8"))
            pilha.enter_context(mock.patch.object(a, "carregar_config", return_value=self.cfg))
            pilha.enter_context(mock.patch.object(
                a, "abrir_db_existente", side_effect=self._abrir_existente))
            pilha.enter_context(mock.patch.object(a, "construir_prompt", return_value="prompt"))
            for nome, duble in (("criar_correio", correio),
                                ("criar_comercio", self.comercio),
                                ("criar_modelo", self.modelo)):
                self.criar[nome] = pilha.enter_context(
                    mock.patch.object(a, nome, return_value=duble))
            pilha.enter_context(redirect_stdout(saida))
            reprocessar.main(list(argv))
        return saida.getvalue()

    def assertLinhaDeContagem(self, saida: str, quantas: int, chave: str) -> None:
        self.assertRegex(saida, rf"(?m)^\s*{quantas}  {re.escape(chave)}$")


class MainDoReprocessar(BaseDoMain):

    def test_email_desaparecido_conta_e_nao_chama_o_modelo(self) -> None:
        m = msg(1)
        self._semear((m, "escalar", "2026-08-06T10:00:00Z"))
        correio = CorreioDeTeste([])  # a caixa já não tem a mensagem

        saida = self._correr(correio=correio)

        self.assertLinhaDeContagem(saida, 1, "desaparecido")
        self.assertIn("já não está na caixa", saida)
        self.assertEqual(correio.consultas, [m["message_id"]])
        self.assertEqual(self.modelo.pedidos, [])
        self.assertNotIn(("detalhe", m["message_id"]), correio.chamadas)
        # Sem chamadas ao modelo não há nada para gravar no consumo.
        self.assertEqual(self._consumo(), [])

    def test_email_que_a_triagem_salta_conta_e_nao_chama_o_modelo(self) -> None:
        # Do domínio da própria loja: triar() devolve "dominio-proprio".
        m = msg(1, de="colega@loja.pt")
        self._semear((m, "escalar", "2026-08-06T10:00:00Z"))
        correio = CorreioDeTeste([m])

        saida = self._correr(correio=correio)

        self.assertLinhaDeContagem(saida, 1, "saltar")
        self.assertEqual(correio.consultas, [m["message_id"]])
        self.assertEqual(self.modelo.pedidos, [])
        # Saltou antes de ir buscar o detalhe.
        self.assertNotIn(("detalhe", m["message_id"]), correio.chamadas)
        self.assertEqual(self._consumo(), [])

    def test_reprocessada_normalmente_chama_o_modelo_uma_vez(self) -> None:
        m = msg(1)
        self._semear((m, "escalar", "2026-08-06T10:00:00Z"))
        correio = CorreioDeTeste([m])

        saida = self._correr(correio=correio)

        self.assertEqual(len(self.modelo.pedidos), 1)
        self.assertIn(m["assunto"], self.modelo.pedidos[0]["texto"])
        self.assertIn(m["corpo"], self.modelo.pedidos[0]["texto"])
        self.assertLinhaDeContagem(saida, 1, "escalar")
        self.assertIn("1 decisão(ões) 'escalar' · claude-sonnet-5", saida)
        # A decisão nova é a mesma da antiga: não mudou.
        self.assertIn("0/1 mudaram de decisão", saida)
        self.assertEqual(self.comercio.chamadas, [])  # sem número de encomenda
        # O custo da corrida fica no registo, com a ferramenta que o separa
        # do custo de produção.
        [(ferramenta, chamadas, custo, entrada, saida_tokens, *_)] = self._consumo()
        self.assertEqual((ferramenta, chamadas, entrada, saida_tokens),
                         ("reprocessar", 1, 100, 50))
        self.assertGreater(custo, 0)
        self.assertAlmostEqual(
            custo, custo_estimado(self.cfg.fornecedor_ia, self.cfg.modelo, USO))

    def test_decisao_que_mudou_conta_no_desfecho_novo(self) -> None:
        m = msg(1)
        self._semear((m, "escalar", "2026-08-06T10:00:00Z"))
        rascunho = {**DECISAO, "acao": "rascunhar", "corpo": "Olá, vai a caminho."}

        saida = self._correr("--detalhe", correio=CorreioDeTeste([m]),
                             modelo=ModeloDeTeste(rascunho))

        self.assertLinhaDeContagem(saida, 1, "rascunhar")
        self.assertIn("1/1 mudaram de decisão", saida)
        self.assertIn("Olá, vai a caminho.", saida)  # o corpo, por causa do --detalhe

    def test_n_limita_as_mais_recentes(self) -> None:
        antiga, meio, recente = msg(1), msg(2), msg(3)
        self._semear(
            (antiga, "escalar", "2026-08-06T10:00:00Z"),
            (recente, "escalar", "2026-08-06T12:00:00Z"),
            (meio, "escalar", "2026-08-06T11:00:00Z"),
        )
        correio = CorreioDeTeste([antiga, meio, recente])

        saida = self._correr("-n", "1", correio=correio)

        self.assertEqual(correio.consultas, [recente["message_id"]])
        self.assertEqual(len(self.modelo.pedidos), 1)
        self.assertIn("1 decisão(ões) 'escalar'", saida)
        self.assertLinhaDeContagem(saida, 1, "escalar")

    def test_sem_n_reprocessa_todas_das_mais_recentes_para_as_mais_antigas(self) -> None:
        antiga, recente = msg(1), msg(2)
        self._semear(
            (antiga, "escalar", "2026-08-06T10:00:00Z"),
            (recente, "escalar", "2026-08-06T12:00:00Z"),
        )
        correio = CorreioDeTeste([antiga, recente])

        self._correr(correio=correio)

        self.assertEqual(correio.consultas, [recente["message_id"], antiga["message_id"]])
        self.assertEqual(len(self.modelo.pedidos), 2)
        [(_, chamadas, *_)] = self._consumo()  # o consumo da corrida toda
        self.assertEqual(chamadas, 2)

    def test_so_reprocessa_a_acao_pedida(self) -> None:
        escalada, rascunhada = msg(1), msg(2)
        self._semear(
            (escalada, "escalar", "2026-08-06T10:00:00Z"),
            (rascunhada, "rascunhar", "2026-08-06T11:00:00Z"),
        )
        correio = CorreioDeTeste([escalada, rascunhada])

        saida = self._correr("--acao", "rascunhar", correio=correio)

        self.assertEqual(correio.consultas, [rascunhada["message_id"]])
        self.assertIn("1 decisão(ões) 'rascunhar'", saida)

    def test_sem_decisoes_da_acao_pedida_sai_com_a_mensagem(self) -> None:
        self._semear((msg(1), "rascunhar", "2026-08-06T10:00:00Z"))
        correio = CorreioDeTeste([msg(1)])

        with self.assertRaises(SystemExit) as erro:
            self._correr(correio=correio)  # a ação omissa é "escalar"

        self.assertEqual(erro.exception.code, "Nenhuma decisão 'escalar' no registo.")
        # Saiu antes de montar o que custa: nenhum adaptador foi criado.
        for nome, criar in self.criar.items():
            criar.assert_not_called()
        self.assertEqual(correio.consultas, [])
        self.assertEqual(self.modelo.pedidos, [])

    def test_registo_vazio_tambem_sai_com_a_mensagem(self) -> None:
        with self.assertRaises(SystemExit) as erro:
            self._correr("--acao", "saltar", correio=CorreioDeTeste([]))

        self.assertEqual(erro.exception.code, "Nenhuma decisão 'saltar' no registo.")


class ConsumoDeUmaCorridaInterrompida(BaseDoMain):
    """O `finally` do main: o custo das chamadas já pagas não se perde."""

    def test_erro_no_segundo_email_grava_o_custo_do_primeiro_e_propaga(self) -> None:
        recente, antiga = msg(2), msg(1)
        self._semear(
            (antiga, "escalar", "2026-08-06T10:00:00Z"),
            (recente, "escalar", "2026-08-06T12:00:00Z"),
        )
        # A segunda consulta ao correio rebenta: é a que ia buscar o email
        # seguinte depois de o primeiro ter sido pago.
        erro = RuntimeError("Graph 500: falha ao ir buscar o segundo email")
        correio = CorreioDeTeste([antiga, recente], falhar_na_consulta=2, erro=erro)

        with self.assertRaises(RuntimeError) as apanhado:
            self._correr(correio=correio)

        self.assertIs(apanhado.exception, erro)
        self.assertEqual(correio.consultas, [recente["message_id"], antiga["message_id"]])
        self.assertEqual(len(self.modelo.pedidos), 1)
        # O custo da única chamada feita ficou na base, lido por outra ligação.
        [(ferramenta, chamadas, custo, entrada, saida, *_)] = self._consumo()
        self.assertEqual((ferramenta, chamadas, entrada, saida),
                         ("reprocessar", 1, 100, 50))
        self.assertAlmostEqual(
            custo, custo_estimado(self.cfg.fornecedor_ia, self.cfg.modelo, USO))
        self.assertGreater(custo, 0)

    def test_erro_antes_de_qualquer_chamada_nao_grava_consumo(self) -> None:
        self._semear((msg(1), "escalar", "2026-08-06T10:00:00Z"))
        correio = CorreioDeTeste([msg(1)], falhar_na_consulta=1)

        with self.assertRaises(RuntimeError):
            self._correr(correio=correio)

        self.assertEqual(self.modelo.pedidos, [])
        self.assertEqual(self._consumo(), [])


if __name__ == "__main__":
    unittest.main()
