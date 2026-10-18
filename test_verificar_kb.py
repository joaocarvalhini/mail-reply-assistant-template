"""Testes de `verificar_kb.py` — a deteção de contradições na base.

Documentam o comportamento atual do módulo, sem rede nem base de dados: o
adaptador de IA é um dublê, e as funções de `assistente` que o módulo usa
(`carregar_config`, `documentos_de`, `carregar_base`, `criar_modelo`,
`registar_consumo_se_houver_base`, `saida_utf8`) são substituídas por mocks.
"""

from __future__ import annotations

import contextlib
import io
import json
import unittest
from types import SimpleNamespace
from unittest import mock

import verificar_kb

USO = object()


def _achado(documentos: str = "a.md > X e b.md > Y",
            descricao: str = "dizem coisas diferentes",
            gravidade: str = "alta") -> dict:
    return {"documentos": documentos, "descricao": descricao,
            "gravidade": gravidade}


class _Cliente:
    """Dublê do adaptador de IA: guarda os pedidos e devolve `texto`."""

    def __init__(self, texto: str | None) -> None:
        self.texto = texto
        self.pedidos: list[dict] = []

    def responder(self, **kwargs):
        self.pedidos.append(kwargs)
        return self.texto, USO


def _cliente_com(contradicoes: list[dict]) -> _Cliente:
    return _Cliente(json.dumps({"contradicoes": contradicoes}))


class _Base(unittest.TestCase):
    def _patch(self, alvo, nome: str, **kwargs) -> mock.MagicMock:
        patcher = mock.patch.object(alvo, nome, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()


class EsquemaTests(unittest.TestCase):
    def test_raiz_exige_a_lista_de_contradicoes(self) -> None:
        esquema = verificar_kb.ESQUEMA_CONTRADICOES
        self.assertEqual(esquema["required"], ["contradicoes"])
        self.assertFalse(esquema["additionalProperties"])
        self.assertEqual(esquema["properties"]["contradicoes"]["type"], "array")

    def test_cada_contradicao_exige_os_tres_campos(self) -> None:
        item = verificar_kb.ESQUEMA_CONTRADICOES["properties"]["contradicoes"]["items"]
        self.assertEqual(item["required"], ["documentos", "descricao", "gravidade"])
        self.assertEqual(set(item["properties"]), set(item["required"]))
        self.assertFalse(item["additionalProperties"])

    def test_gravidade_so_aceita_baixa_media_alta(self) -> None:
        item = verificar_kb.ESQUEMA_CONTRADICOES["properties"]["contradicoes"]["items"]
        self.assertEqual(item["properties"]["gravidade"]["enum"],
                         ["baixa", "media", "alta"])

    def test_instrucao_pede_lista_vazia_quando_nada_se_encontra(self) -> None:
        self.assertIn("lista vazia", verificar_kb.INSTRUCAO)


class AnalisarBaseTests(_Base):
    def setUp(self) -> None:
        self.registar = self._patch(verificar_kb.a,
                                    "registar_consumo_se_houver_base")
        self.cfg = SimpleNamespace(db="caminho-da-base")

    def test_sem_contradicoes_devolve_lista_vazia(self) -> None:
        self.assertEqual(
            verificar_kb.analisar_base(_cliente_com([]), self.cfg, "# base"), [])

    def test_contradicoes_chegam_tal_e_qual(self) -> None:
        achados = [_achado(), _achado(gravidade="baixa")]
        self.assertEqual(
            verificar_kb.analisar_base(_cliente_com(achados), self.cfg, "# base"),
            achados)

    def test_resposta_vazia_ou_nula_conta_como_sem_contradicoes(self) -> None:
        for texto in ("", None):
            with self.subTest(texto=texto):
                cliente = _Cliente(texto)
                self.assertEqual(
                    verificar_kb.analisar_base(cliente, self.cfg, "# base"), [])

    def test_objeto_sem_a_chave_devolve_lista_vazia(self) -> None:
        self.assertEqual(
            verificar_kb.analisar_base(_Cliente("{}"), self.cfg, "# base"), [])

    def test_json_invalido_propaga_o_erro(self) -> None:
        with self.assertRaises(json.JSONDecodeError):
            verificar_kb.analisar_base(_Cliente("isto não é json"), self.cfg, "# base")

    def test_pedido_leva_a_base_inteira_com_cabecalho(self) -> None:
        cliente = _cliente_com([])
        verificar_kb.analisar_base(cliente, self.cfg, "REGRA-ESPECIFICA")
        self.assertEqual(len(cliente.pedidos), 1)
        self.assertEqual(cliente.pedidos[0]["texto"],
                         "# BASE DE CONHECIMENTO\n\nREGRA-ESPECIFICA")

    def test_pedido_usa_a_instrucao_o_esquema_e_os_limites_esperados(self) -> None:
        cliente = _cliente_com([])
        verificar_kb.analisar_base(cliente, self.cfg, "# base")
        pedido = cliente.pedidos[0]
        self.assertEqual(pedido["sistema"], verificar_kb.INSTRUCAO)
        self.assertIs(pedido["esquema"], verificar_kb.ESQUEMA_CONTRADICOES)
        self.assertEqual(pedido["max_tokens"], 4096)
        self.assertIs(pedido["cachear"], False)
        self.assertEqual(pedido["timeout"], 120.0)

    def test_regista_o_consumo_com_o_uso_devolvido(self) -> None:
        verificar_kb.analisar_base(_cliente_com([]), self.cfg, "# base")
        self.registar.assert_called_once_with(
            "caminho-da-base", "verificar_kb", self.cfg, USO)

    def test_regista_o_consumo_mesmo_sem_texto(self) -> None:
        verificar_kb.analisar_base(_Cliente(None), self.cfg, "# base")
        self.registar.assert_called_once()

    def test_erro_do_cliente_propaga_e_nao_regista(self) -> None:
        cliente = mock.Mock()
        cliente.responder.side_effect = RuntimeError("rede em baixo")
        with self.assertRaises(RuntimeError):
            verificar_kb.analisar_base(cliente, self.cfg, "# base")
        self.registar.assert_not_called()


class MainTests(_Base):
    def setUp(self) -> None:
        self.cfg = SimpleNamespace(db="base", knowledge_dir="knowledge")
        self.saida_utf8 = self._patch(verificar_kb.a, "saida_utf8")
        self.carregar_config = self._patch(verificar_kb.a, "carregar_config",
                                           return_value=self.cfg)
        self.documentos_de = self._patch(verificar_kb.a, "documentos_de",
                                         return_value=["doc"])
        self.carregar_base = self._patch(verificar_kb.a, "carregar_base",
                                         return_value="# base")
        self.criar_modelo = self._patch(verificar_kb.a, "criar_modelo")
        self.analisar = self._patch(verificar_kb, "analisar_base",
                                    return_value=[])

    def _correr(self, argv=None) -> tuple[int, str]:
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            codigo = verificar_kb.main(argv)
        return codigo, saida.getvalue()

    def test_monta_a_base_a_partir_da_pasta_de_conhecimento(self) -> None:
        self._correr([])
        self.saida_utf8.assert_called_once_with()
        self.carregar_config.assert_called_once_with(True)
        self.documentos_de.assert_called_once_with("knowledge")
        self.carregar_base.assert_called_once_with(["doc"])
        self.criar_modelo.assert_called_once_with(self.cfg)
        self.analisar.assert_called_once_with(
            self.criar_modelo.return_value, self.cfg, "# base")

    def test_base_vazia_termina_sem_chamar_o_modelo(self) -> None:
        for base in ("", "   \n\t"):
            with self.subTest(base=repr(base)):
                self.carregar_base.return_value = base
                with self.assertRaises(SystemExit) as ctx:
                    self._correr([])
                self.assertIn("Base de conhecimento vazia", str(ctx.exception.code))
                self.criar_modelo.assert_not_called()
                self.analisar.assert_not_called()

    def test_sem_contradicoes_di_lo_e_devolve_zero(self) -> None:
        codigo, saida = self._correr([])
        self.assertEqual(codigo, 0)
        self.assertIn("Nenhuma contradição encontrada.", saida)

    def test_argumento_desconhecido_sai_com_erro_do_argparse(self) -> None:
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                self._correr(["--nao-existe"])
        self.assertEqual(ctx.exception.code, 2)
        self.carregar_config.assert_not_called()

    def test_lista_contagem_gravidade_documentos_e_descricao(self) -> None:
        self.analisar.return_value = [_achado("x.md > A e y.md > B",
                                              "respostas diferentes", "media")]
        codigo, saida = self._correr([])
        self.assertEqual(codigo, 0)
        self.assertIn("1 possível(eis) contradição(ões)", saida)
        self.assertIn("[MEDIA ] x.md > A e y.md > B", saida)
        self.assertIn("          respostas diferentes", saida)
        self.assertNotIn("Nenhuma contradição", saida)

    def test_termina_com_a_sugestao_para_leitura_humana(self) -> None:
        self.analisar.return_value = [_achado()]
        _, saida = self._correr([])
        self.assertIn("Sugestão para leitura humana", saida)
        self.assertIn("confirmar com o lojista", saida)

    def test_ordena_da_mais_grave_para_a_menos_grave(self) -> None:
        self.analisar.return_value = [
            _achado("d-baixa", gravidade="baixa"),
            _achado("d-alta", gravidade="alta"),
            _achado("d-media", gravidade="media"),
        ]
        _, saida = self._correr([])
        posicoes = [saida.index(d) for d in ("d-alta", "d-media", "d-baixa")]
        self.assertEqual(posicoes, sorted(posicoes))

    def test_gravidade_desconhecida_ou_em_falta_vai_para_o_fim(self) -> None:
        self.analisar.return_value = [
            {"documentos": "d-sem-gravidade", "descricao": "s"},
            {"documentos": "d-estranha", "descricao": "e", "gravidade": "critica"},
            _achado("d-baixa", gravidade="baixa"),
        ]
        _, saida = self._correr([])
        self.assertLess(saida.index("d-baixa"), saida.index("d-sem-gravidade"))
        self.assertLess(saida.index("d-baixa"), saida.index("d-estranha"))
        # a ordem relativa dos que empatam mantém-se
        self.assertLess(saida.index("d-sem-gravidade"), saida.index("d-estranha"))

    def test_campos_em_falta_usam_valores_por_omissao(self) -> None:
        self.analisar.return_value = [{}]
        codigo, saida = self._correr([])
        self.assertEqual(codigo, 0)
        self.assertIn("[?     ] ?", saida)

    def test_gravidade_desconhecida_aparece_em_maiusculas(self) -> None:
        self.analisar.return_value = [_achado(gravidade="critica")]
        _, saida = self._correr([])
        self.assertIn("[CRITICA] a.md > X e b.md > Y", saida)


if __name__ == "__main__":
    unittest.main()
