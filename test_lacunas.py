#!/usr/bin/env python3
"""Testes de `lacunas._normalizar`, a chave que agrupa temas de lacunas.

Só unittest; sem rede e sem base de dados.

    python -m unittest test_lacunas -v
"""

from __future__ import annotations

import unittest

from lacunas import _normalizar


class NormalizarTema(unittest.TestCase):
    def test_mesmo_tema_com_caixa_espacos_e_pontuacao_diferentes(self):
        variantes = [
            "devolução troca",
            "Devolução Troca",
            "  devolução   troca  ",
            "devolução,troca",
            "Devolução / Troca!",
            "(devolução) [troca]?",
            "«devolução»: \"troca\".",
        ]
        for v in variantes:
            with self.subTest(v=v):
                self.assertEqual(_normalizar(v), "devolução troca")

    def test_exemplos_do_defeito(self):
        self.assertEqual(_normalizar("prazo/entrega"), "entrega")
        self.assertEqual(_normalizar("prazo/entrega"),
                         _normalizar("prazo de entrega"))
        self.assertEqual(_normalizar("devolução,troca"), "devolução troca")
        self.assertEqual(_normalizar("devolução,troca"),
                         _normalizar("devolução troca"))

    def test_pontuacao_entre_palavras_separa_as(self):
        for p in ['/', ',', ';', ':', '.', '(', ')', '[', ']', '!', '?',
                  '«', '»', '"']:
            with self.subTest(p=p):
                self.assertEqual(_normalizar(f"troca{p}garantia"),
                                 "troca garantia")

    def test_pontuacao_com_espacos_nao_deixa_espacos_a_mais(self):
        self.assertEqual(_normalizar("troca , garantia ; envio"),
                         "troca garantia envio")

    def test_hifen_dentro_da_palavra_junta(self):
        self.assertEqual(_normalizar("e-mail"), "email")
        self.assertEqual(_normalizar("e-mail"), _normalizar("email"))
        self.assertEqual(_normalizar("guarda-chuva"), "guardachuva")

    def test_apostrofo_dentro_da_palavra_junta(self):
        self.assertEqual(_normalizar("d'água"), "dágua")

    def test_palavras_vazias_saem_e_as_outras_ficam_por_ordem(self):
        self.assertEqual(_normalizar("O prazo de entrega para os Açores"),
                         "entrega açores")
        self.assertEqual(_normalizar("troca e devolução sobre garantia"),
                         "troca devolução garantia")
        self.assertEqual(_normalizar("garantia troca devolução"),
                         "garantia troca devolução")
        self.assertEqual(_normalizar("de da do com informação"), "")

    def test_marcas_combinantes_nao_separam_palavras(self):
        # forma decomposta: "informação" = "informac" + cedilha + "a" + til + "o"
        decomposto = "informação de entrega"
        self.assertEqual(_normalizar(decomposto), "entrega")
        self.assertEqual(_normalizar("devolução"), "devolucao")

    def test_simbolos_que_nao_sao_pontuacao_saem_sem_separar(self):
        self.assertEqual(_normalizar("troca$garantia"), "trocagarantia")

    def test_sublinhado_continua_a_juntar(self):
        self.assertEqual(_normalizar("troca_garantia"), "troca_garantia")

    def test_none_e_vazio_dao_vazio(self):
        self.assertEqual(_normalizar(None), "")
        self.assertEqual(_normalizar(""), "")


if __name__ == "__main__":
    unittest.main()
