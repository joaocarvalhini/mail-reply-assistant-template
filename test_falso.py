"""Testes de `ia/falso.py` — o fornecedor de IA falso.

Documentam o comportamento atual do módulo, sem rede nem base de dados: o
dublê não faz nenhuma chamada, por isso não há nada a substituir por mocks.

As chamadas a `responder` passam por `_pedir`, que as faz com `**kwargs`. A
guarda `NenhumaChamadaPerdida` (test_assistente.py) procura, por AST, ficheiros
que chamem `responder(texto=...)` sem gravar consumo; aqui o dublê não gasta
nada, e uma chamada com `**kwargs` não tem `texto=`/`sistema=` literais.
"""

from __future__ import annotations

import json
import unittest
from types import SimpleNamespace

from ia import falso
from ia.falso import (
    CARACTERES_POR_TOKEN, MOTIVO, ModeloDeEnsaio, _vazio,
)


def _pedir(modelo: ModeloDeEnsaio, **kwargs):
    return modelo.responder(**kwargs)


class VazioTest(unittest.TestCase):
    def test_valor_neutro_por_tipo(self):
        casos = [
            ("array", []),
            ("object", {}),
            ("integer", 0),
            ("number", 0),
            ("boolean", False),
            ("string", ""),
        ]
        for tipo, esperado in casos:
            with self.subTest(tipo=tipo):
                self.assertEqual(_vazio({"type": tipo}), esperado)

    def test_booleano_nao_e_inteiro_zero(self):
        self.assertIs(_vazio({"type": "boolean"}), False)

    def test_sem_tipo_ou_tipo_desconhecido_devolve_string_vazia(self):
        self.assertEqual(_vazio({}), "")
        self.assertEqual(_vazio({"type": "null"}), "")
        self.assertEqual(_vazio({"type": None}), "")


class ConstrucaoTest(unittest.TestCase):
    def test_sem_cfg_usa_modelo_de_ensaio(self):
        modelo = ModeloDeEnsaio()
        self.assertEqual(modelo.modelo, "modelo-de-ensaio")
        self.assertEqual(modelo.chamadas, [])

    def test_cfg_none_explicito(self):
        self.assertEqual(ModeloDeEnsaio(None).modelo, "modelo-de-ensaio")

    def test_usa_modelo_da_cfg(self):
        cfg = SimpleNamespace(modelo="outro-modelo")
        self.assertEqual(ModeloDeEnsaio(cfg).modelo, "outro-modelo")

    def test_cfg_sem_atributo_modelo_usa_o_valor_por_omissao(self):
        self.assertEqual(ModeloDeEnsaio(SimpleNamespace()).modelo, "modelo-de-ensaio")

    def test_chamadas_nao_e_partilhada_entre_instancias(self):
        a, b = ModeloDeEnsaio(), ModeloDeEnsaio()
        _pedir(a, texto="x", max_tokens=1)
        self.assertEqual(len(a.chamadas), 1)
        self.assertEqual(b.chamadas, [])


class ResponderSemEsquemaTest(unittest.TestCase):
    def test_resposta_e_ok(self):
        resposta, _ = _pedir(ModeloDeEnsaio(), texto="olá", max_tokens=10)
        self.assertEqual(resposta, "ok")

    def test_esquema_vazio_segue_o_ramo_do_esquema_mas_regista_false(self):
        # `{}` não é None: devolve JSON, mas `bool({})` é False.
        modelo = ModeloDeEnsaio()
        resposta, _ = _pedir(modelo, texto="abc", esquema={}, max_tokens=10)
        self.assertEqual(json.loads(resposta), {})
        self.assertEqual(modelo.chamadas, [("responder", 0, 3, False)])

    def test_regista_a_chamada(self):
        modelo = ModeloDeEnsaio()
        _pedir(modelo, sistema="abcd", texto="xyz", max_tokens=10)
        self.assertEqual(modelo.chamadas, [("responder", 4, 3, False)])

    def test_argumentos_sao_so_por_nome(self):
        with self.assertRaises(TypeError):
            ModeloDeEnsaio().responder("sistema", "texto", max_tokens=10)

    def test_texto_e_max_tokens_sao_obrigatorios(self):
        modelo = ModeloDeEnsaio()
        with self.assertRaises(TypeError):
            _pedir(modelo, max_tokens=10)
        with self.assertRaises(TypeError):
            _pedir(modelo, texto="x")

    def test_aceita_parametros_ignorados(self):
        resposta, _ = _pedir(
            ModeloDeEnsaio(), texto="x", max_tokens=1,
            imagens=({"a": 1},), timeout=3.5,
        )
        self.assertEqual(resposta, "ok")


class ResponderComEsquemaTest(unittest.TestCase):
    def test_constroi_valores_neutros_a_partir_do_esquema(self):
        esquema = {"properties": {
            "corpo": {"type": "string"},
            "itens": {"type": "array"},
            "dados": {"type": "object"},
            "n": {"type": "integer"},
            "preco": {"type": "number"},
            "ok": {"type": "boolean"},
            "livre": {},
        }}
        resposta, _ = _pedir(
            ModeloDeEnsaio(), texto="x", esquema=esquema, max_tokens=10,
        )
        self.assertEqual(json.loads(resposta), {
            "corpo": "", "itens": [], "dados": {}, "n": 0, "preco": 0,
            "ok": False, "livre": "",
        })

    def test_acao_e_motivo_sao_fixados(self):
        esquema = {"properties": {
            "acao": {"type": "string"},
            "motivo": {"type": "string"},
            "corpo": {"type": "string"},
        }}
        resposta, _ = _pedir(
            ModeloDeEnsaio(), texto="x", esquema=esquema, max_tokens=10,
        )
        dados = json.loads(resposta)
        self.assertEqual(dados["acao"], "escalar")
        self.assertEqual(dados["motivo"], MOTIVO)
        self.assertEqual(dados["corpo"], "")

    def test_acao_e_motivo_sobrepoem_o_tipo_do_esquema(self):
        esquema = {"properties": {
            "acao": {"type": "integer"},
            "motivo": {"type": "array"},
        }}
        resposta, _ = _pedir(
            ModeloDeEnsaio(), texto="x", esquema=esquema, max_tokens=10,
        )
        self.assertEqual(
            json.loads(resposta), {"acao": "escalar", "motivo": MOTIVO},
        )

    def test_so_acao_ou_so_motivo(self):
        modelo = ModeloDeEnsaio()
        r1, _ = _pedir(
            modelo, texto="x", esquema={"properties": {"acao": {}}}, max_tokens=1)
        r2, _ = _pedir(
            modelo, texto="x", esquema={"properties": {"motivo": {}}}, max_tokens=1)
        self.assertEqual(json.loads(r1), {"acao": "escalar"})
        self.assertEqual(json.loads(r2), {"motivo": MOTIVO})

    def test_nao_acrescenta_chaves_que_o_esquema_nao_pede(self):
        esquema = {"properties": {"corpo": {"type": "string"}}}
        resposta, _ = _pedir(
            ModeloDeEnsaio(), texto="x", esquema=esquema, max_tokens=10,
        )
        self.assertEqual(json.loads(resposta), {"corpo": ""})

    def test_esquema_sem_properties_devolve_objeto_vazio(self):
        resposta, _ = _pedir(
            ModeloDeEnsaio(), texto="x", esquema={"type": "object"}, max_tokens=10,
        )
        self.assertEqual(resposta, "{}")

    def test_nao_escapa_caracteres_nao_ascii(self):
        esquema = {"properties": {"ação": {"type": "string"}}}
        resposta, _ = _pedir(
            ModeloDeEnsaio(), texto="x", esquema=esquema, max_tokens=10,
        )
        self.assertIn("ação", resposta)

    def test_regista_que_houve_esquema(self):
        modelo = ModeloDeEnsaio()
        _pedir(
            modelo, sistema="ab", texto="xyz", max_tokens=10,
            esquema={"properties": {"corpo": {"type": "string"}}},
        )
        self.assertEqual(modelo.chamadas, [("responder", 2, 3, True)])

    def test_nao_altera_o_esquema_recebido(self):
        esquema = {"properties": {"acao": {"type": "string"}}}
        copia = json.loads(json.dumps(esquema))
        _pedir(ModeloDeEnsaio(), texto="x", esquema=esquema, max_tokens=10)
        self.assertEqual(esquema, copia)


class UsoTest(unittest.TestCase):
    def test_com_cache_o_prefixo_conta_como_leitura(self):
        # sistema: 6 caracteres → 2 tokens; texto: 9 → 3 tokens.
        _, uso = _pedir(
            ModeloDeEnsaio(), sistema="abcdef", texto="x" * 9,
            max_tokens=10, cachear=True,
        )
        self.assertEqual(uso, {
            "entrada": 3, "saida": 0, "cache_escrita": 0,
            "cache_leitura": 2, "latencia_ms": 0,
        })

    def test_cachear_e_verdadeiro_por_omissao(self):
        _, uso = _pedir(
            ModeloDeEnsaio(), sistema="abcdef", texto="x" * 9, max_tokens=10,
        )
        self.assertEqual(uso["cache_leitura"], 2)
        self.assertEqual(uso["entrada"], 3)

    def test_sem_cache_tudo_entra_pela_entrada(self):
        _, uso = _pedir(
            ModeloDeEnsaio(), sistema="abcdef", texto="x" * 9,
            max_tokens=10, cachear=False,
        )
        self.assertEqual(uso["entrada"], 5)
        self.assertEqual(uso["cache_leitura"], 0)

    def test_sem_sistema_nao_ha_leitura_de_cache(self):
        for cachear in (True, False):
            with self.subTest(cachear=cachear):
                _, uso = _pedir(
                    ModeloDeEnsaio(), texto="x" * 9, max_tokens=10,
                    cachear=cachear,
                )
                self.assertEqual(uso["entrada"], 3)
                self.assertEqual(uso["cache_leitura"], 0)

    def test_escrita_de_cache_e_latencia_sao_sempre_zero(self):
        _, uso = _pedir(
            ModeloDeEnsaio(), sistema="a" * 300, texto="b" * 300, max_tokens=10,
        )
        self.assertEqual(uso["cache_escrita"], 0)
        self.assertEqual(uso["latencia_ms"], 0)

    def test_divisao_inteira_arredonda_para_baixo(self):
        _, uso = _pedir(
            ModeloDeEnsaio(), sistema="ab", texto="xy", max_tokens=10,
            cachear=False,
        )
        self.assertEqual(uso["entrada"], 0)
        self.assertEqual(uso["cache_leitura"], 0)

    def test_entradas_vazias_dao_zero(self):
        resposta, uso = _pedir(ModeloDeEnsaio(), texto="", max_tokens=1)
        self.assertEqual(resposta, "ok")
        self.assertEqual(uso, {
            "entrada": 0, "saida": 0, "cache_escrita": 0,
            "cache_leitura": 0, "latencia_ms": 0,
        })

    def test_saida_deriva_do_tamanho_da_resposta(self):
        esquema = {"properties": {
            "acao": {"type": "string"},
            "motivo": {"type": "string"},
            "corpo": {"type": "string"},
        }}
        resposta, uso = _pedir(
            ModeloDeEnsaio(), texto="x", esquema=esquema, max_tokens=10,
        )
        self.assertGreater(len(resposta), CARACTERES_POR_TOKEN)
        self.assertEqual(uso["saida"], len(resposta) // CARACTERES_POR_TOKEN)

    def test_tokens_nao_dependem_de_max_tokens(self):
        modelo = ModeloDeEnsaio()
        _, uso1 = _pedir(modelo, texto="x" * 30, max_tokens=1)
        _, uso2 = _pedir(modelo, texto="x" * 30, max_tokens=4096)
        self.assertEqual(uso1, uso2)

    def test_constante_de_caracteres_por_token(self):
        self.assertEqual(CARACTERES_POR_TOKEN, 3)


class ContarTokensTest(unittest.TestCase):
    def test_soma_sistema_e_texto_a_dividir_por_tres(self):
        self.assertEqual(
            ModeloDeEnsaio().contar_tokens(sistema="abc", texto="x" * 7), 3,
        )

    def test_vazio_da_zero(self):
        self.assertEqual(ModeloDeEnsaio().contar_tokens(sistema="", texto=""), 0)

    def test_abaixo_de_um_token_da_zero(self):
        self.assertEqual(ModeloDeEnsaio().contar_tokens(sistema="a", texto="b"), 0)

    def test_regista_a_chamada(self):
        modelo = ModeloDeEnsaio()
        modelo.contar_tokens(sistema="abc", texto="xy")
        self.assertEqual(modelo.chamadas, [("contar_tokens", 3, 2)])

    def test_argumentos_sao_so_por_nome(self):
        with self.assertRaises(TypeError):
            ModeloDeEnsaio().contar_tokens("a", "b")

    def test_chamadas_acumulam_por_ordem(self):
        modelo = ModeloDeEnsaio()
        _pedir(modelo, texto="x", max_tokens=1)
        modelo.contar_tokens(sistema="", texto="yy")
        self.assertEqual(
            modelo.chamadas,
            [("responder", 0, 1, False), ("contar_tokens", 0, 2)],
        )


class ConstantesTest(unittest.TestCase):
    def test_motivo_identifica_o_adaptador_de_ensaio(self):
        self.assertEqual(
            falso.MOTIVO, "adaptador de ensaio: nenhum modelo foi consultado",
        )


if __name__ == "__main__":
    unittest.main()
