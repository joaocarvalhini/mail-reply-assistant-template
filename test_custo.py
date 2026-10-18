"""Testes de `nucleo/custo.py` — a estimativa de custo a partir dos tokens.

Documentam o comportamento atual do módulo, sem rede nem base de dados: é
aritmética pura sobre a tabela `PRECOS`. Os casos que dependem de preços
concretos usam a tabela real; os de um fornecedor sem cache ou de um preço
inventado substituem `PRECOS` por um mock.patch.dict.
"""

from __future__ import annotations

import unittest
from unittest import mock

from nucleo import custo
from nucleo.custo import Precos, custo_estimado, precos_de, somar_uso

UM_MILHAO = 1_000_000


class PrecosTest(unittest.TestCase):
    def test_campos_por_ordem(self):
        p = Precos(1.0, 2.0, 3.0, 4.0)
        self.assertEqual(p._fields,
                         ("entrada", "saida", "cache_escrita", "cache_leitura"))
        self.assertEqual((p.entrada, p.saida, p.cache_escrita, p.cache_leitura),
                         (1.0, 2.0, 3.0, 4.0))

    def test_tabela_tem_os_tres_modelos_da_anthropic(self):
        self.assertEqual(set(custo.PRECOS), {
            ("anthropic", "claude-sonnet-5"),
            ("anthropic", "claude-haiku-4-5"),
            ("anthropic", "claude-opus-5"),
        })

    def test_valores_da_tabela(self):
        self.assertEqual(custo.PRECOS[("anthropic", "claude-sonnet-5")],
                         Precos(3.00, 15.00, 2.0, 0.1))
        self.assertEqual(custo.PRECOS[("anthropic", "claude-haiku-4-5")],
                         Precos(1.00, 5.00, 2.0, 0.1))
        self.assertEqual(custo.PRECOS[("anthropic", "claude-opus-5")],
                         Precos(5.00, 25.00, 2.0, 0.1))


class PrecosDeTest(unittest.TestCase):
    def test_alias_conhecido(self):
        self.assertEqual(precos_de("anthropic", "claude-sonnet-5"),
                         custo.PRECOS[("anthropic", "claude-sonnet-5")])

    def test_id_datado_cai_no_alias(self):
        self.assertEqual(precos_de("anthropic", "claude-haiku-4-5-20251001"),
                         custo.PRECOS[("anthropic", "claude-haiku-4-5")])

    def test_id_datado_nos_outros_modelos(self):
        self.assertEqual(precos_de("anthropic", "claude-sonnet-5-20260101"),
                         custo.PRECOS[("anthropic", "claude-sonnet-5")])
        self.assertEqual(precos_de("anthropic", "claude-opus-5-20260101"),
                         custo.PRECOS[("anthropic", "claude-opus-5")])

    def test_modelo_desconhecido_devolve_none(self):
        self.assertIsNone(precos_de("anthropic", "claude-inexistente"))

    def test_outra_versao_nao_cai_no_preco_do_alias(self):
        # "-1" não é um sufixo de data: não pode herdar o preço do opus-5.
        self.assertIsNone(precos_de("anthropic", "claude-opus-5-1"))

    def test_sufixo_que_nao_tem_oito_digitos_nao_e_data(self):
        self.assertIsNone(precos_de("anthropic", "claude-haiku-4-5-2025100"))
        self.assertIsNone(precos_de("anthropic", "claude-haiku-4-5-202510011"))

    def test_data_no_meio_nao_e_cortada(self):
        self.assertIsNone(
            precos_de("anthropic", "claude-haiku-4-5-20251001-beta"))

    def test_data_sobre_modelo_desconhecido_devolve_none(self):
        self.assertIsNone(precos_de("anthropic", "claude-inexistente-20251001"))

    def test_fornecedor_diferente_devolve_none(self):
        self.assertIsNone(precos_de("aws", "claude-sonnet-5"))
        self.assertIsNone(precos_de("aws", "claude-sonnet-5-20260101"))

    def test_entradas_vazias_devolvem_none(self):
        self.assertIsNone(precos_de("", ""))
        self.assertIsNone(precos_de("anthropic", ""))
        self.assertIsNone(precos_de("", "claude-sonnet-5"))

    def test_so_a_data_devolve_none(self):
        self.assertIsNone(precos_de("anthropic", "-20251001"))

    def test_fornecedor_acrescentado_a_tabela_e_encontrado(self):
        p = Precos(7.0, 9.0, 0.0, 0.0)
        with mock.patch.dict(custo.PRECOS, {("outro", "m1"): p}):
            self.assertEqual(precos_de("outro", "m1"), p)
            self.assertEqual(precos_de("outro", "m1-20250101"), p)


class SomarUsoTest(unittest.TestCase):
    def test_devolve_o_mesmo_dicionario(self):
        total = {}
        self.assertIs(somar_uso(total, {"entrada": 1}), total)

    def test_acumulador_vazio_recebe_as_chaves(self):
        total = somar_uso({}, {"entrada": 10, "saida": 5})
        self.assertEqual(total, {"entrada": 10, "saida": 5})

    def test_soma_chaves_existentes(self):
        total = {"entrada": 10, "saida": 5}
        somar_uso(total, {"entrada": 3, "saida": 2})
        self.assertEqual(total, {"entrada": 13, "saida": 7})

    def test_chaves_novas_sao_acrescentadas_e_as_outras_mantidas(self):
        total = {"entrada": 10}
        somar_uso(total, {"cache_leitura": 4, "latencia_ms": 120})
        self.assertEqual(
            total, {"entrada": 10, "cache_leitura": 4, "latencia_ms": 120})

    def test_uso_vazio_nao_altera_o_total(self):
        total = {"entrada": 10}
        somar_uso(total, {})
        self.assertEqual(total, {"entrada": 10})

    def test_nao_altera_o_uso(self):
        uso = {"entrada": 3}
        somar_uso({"entrada": 1}, uso)
        self.assertEqual(uso, {"entrada": 3})

    def test_somas_sucessivas(self):
        total = {}
        for uso in ({"entrada": 1, "latencia_ms": 100},
                    {"entrada": 2, "latencia_ms": 50},
                    {"saida": 7}):
            somar_uso(total, uso)
        self.assertEqual(total, {"entrada": 3, "latencia_ms": 150, "saida": 7})

    def test_latencia_soma_como_as_outras_chaves(self):
        total = somar_uso({"latencia_ms": 10.5}, {"latencia_ms": 4.5})
        self.assertEqual(total["latencia_ms"], 15.0)


class CustoEstimadoTest(unittest.TestCase):
    def test_entrada_de_um_milhao_custa_o_preco_de_entrada(self):
        casos = {
            "claude-sonnet-5": 3.0,
            "claude-haiku-4-5": 1.0,
            "claude-opus-5": 5.0,
        }
        for modelo, esperado in casos.items():
            with self.subTest(modelo=modelo):
                self.assertAlmostEqual(
                    custo_estimado("anthropic", modelo,
                                   {"entrada": UM_MILHAO}), esperado)

    def test_saida_de_um_milhao_custa_o_preco_de_saida(self):
        casos = {
            "claude-sonnet-5": 15.0,
            "claude-haiku-4-5": 5.0,
            "claude-opus-5": 25.0,
        }
        for modelo, esperado in casos.items():
            with self.subTest(modelo=modelo):
                self.assertAlmostEqual(
                    custo_estimado("anthropic", modelo,
                                   {"saida": UM_MILHAO}), esperado)

    def test_cache_escrita_e_multiplo_do_preco_de_entrada(self):
        # sonnet: 3.00 * 2.0
        self.assertAlmostEqual(
            custo_estimado("anthropic", "claude-sonnet-5",
                           {"cache_escrita": UM_MILHAO}), 6.0)

    def test_cache_leitura_e_fracao_do_preco_de_entrada(self):
        # sonnet: 3.00 * 0.1
        self.assertAlmostEqual(
            custo_estimado("anthropic", "claude-sonnet-5",
                           {"cache_leitura": UM_MILHAO}), 0.3)

    def test_soma_dos_quatro_contadores(self):
        uso = {"entrada": 1000, "cache_escrita": 2000,
               "cache_leitura": 3000, "saida": 500}
        # (1000*3 + 2000*3*2 + 3000*3*0.1 + 500*15) / 1e6
        self.assertAlmostEqual(
            custo_estimado("anthropic", "claude-sonnet-5", uso), 0.0234)

    def test_id_datado_usa_o_preco_do_alias(self):
        uso = {"entrada": 1000, "saida": 1000}
        self.assertEqual(
            custo_estimado("anthropic", "claude-haiku-4-5-20251001", uso),
            custo_estimado("anthropic", "claude-haiku-4-5", uso))
        self.assertGreater(
            custo_estimado("anthropic", "claude-haiku-4-5-20251001", uso), 0)

    def test_uso_vazio_custa_zero(self):
        self.assertEqual(
            custo_estimado("anthropic", "claude-sonnet-5", {}), 0.0)

    def test_contadores_a_zero_custam_zero(self):
        uso = {"entrada": 0, "cache_escrita": 0, "cache_leitura": 0, "saida": 0}
        self.assertEqual(
            custo_estimado("anthropic", "claude-sonnet-5", uso), 0.0)

    def test_chaves_em_falta_contam_como_zero(self):
        self.assertAlmostEqual(
            custo_estimado("anthropic", "claude-sonnet-5",
                           {"saida": UM_MILHAO}),
            custo_estimado("anthropic", "claude-sonnet-5",
                           {"entrada": 0, "saida": UM_MILHAO}))

    def test_chaves_desconhecidas_sao_ignoradas(self):
        self.assertEqual(
            custo_estimado("anthropic", "claude-sonnet-5",
                           {"latencia_ms": 1234}), 0.0)
        self.assertAlmostEqual(
            custo_estimado("anthropic", "claude-sonnet-5",
                           {"entrada": UM_MILHAO, "latencia_ms": 1234}), 3.0)

    def test_modelo_desconhecido_custa_zero(self):
        self.assertEqual(
            custo_estimado("anthropic", "claude-inexistente",
                           {"entrada": UM_MILHAO, "saida": UM_MILHAO}), 0.0)

    def test_fornecedor_desconhecido_custa_zero(self):
        self.assertEqual(
            custo_estimado("aws", "claude-sonnet-5",
                           {"entrada": UM_MILHAO, "saida": UM_MILHAO}), 0.0)

    def test_par_desconhecido_com_uso_vazio_custa_zero(self):
        self.assertEqual(custo_estimado("", "", {}), 0.0)

    def test_devolve_float(self):
        self.assertIsInstance(
            custo_estimado("anthropic", "claude-sonnet-5", {"entrada": 10}),
            float)

    def test_fornecedor_sem_cache_nao_cobra_cache(self):
        sem_cache = Precos(2.0, 4.0, 0.0, 0.0)
        uso = {"entrada": UM_MILHAO, "cache_escrita": UM_MILHAO,
               "cache_leitura": UM_MILHAO, "saida": UM_MILHAO}
        with mock.patch.dict(custo.PRECOS, {("outro", "m1"): sem_cache}):
            self.assertAlmostEqual(custo_estimado("outro", "m1", uso), 6.0)

    def test_multiplicadores_de_cache_sao_do_fornecedor(self):
        p = Precos(10.0, 20.0, 1.5, 0.5)
        uso = {"cache_escrita": UM_MILHAO, "cache_leitura": UM_MILHAO}
        with mock.patch.dict(custo.PRECOS, {("outro", "m1"): p}):
            # 10*1.5 + 10*0.5
            self.assertAlmostEqual(custo_estimado("outro", "m1", uso), 20.0)

    def test_nao_altera_o_uso(self):
        uso = {"entrada": 10, "saida": 5}
        custo_estimado("anthropic", "claude-sonnet-5", uso)
        self.assertEqual(uso, {"entrada": 10, "saida": 5})


if __name__ == "__main__":
    unittest.main()
