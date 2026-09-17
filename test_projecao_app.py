"""Paridade da projeção `admissao/campos.py` → `app/content/campos.json`.

O invariante (BETA-ARCHITECTURE.md §3.9): alterar um campo no domínio Python
faz falhar este teste se a projeção consumida pelo dashboard ficar
desatualizada. Corre da raiz do repositório, sem rede:

    python -m unittest test_projecao_app -v
"""

from __future__ import annotations

import json
import unittest

from admissao import projecao_app
from admissao.campos import BLOQUEANTES, CAMPOS, FASES, POR_CHAVE, TIPOS


class ProjecaoApp(unittest.TestCase):
    def test_ficheiro_em_dia(self) -> None:
        destino = projecao_app.DESTINO
        self.assertTrue(destino.exists(), f"{destino} não existe — gera a projeção")
        self.assertEqual(
            destino.read_text(encoding="utf-8"),
            projecao_app.render(),
            "app/content/campos.json ficou velho — corre `python -m admissao.projecao_app`",
        )

    def test_verificar_deteta_divergencia(self) -> None:
        self.assertEqual(projecao_app.main(["--verificar"]), 0)

    def test_deterministica(self) -> None:
        self.assertEqual(projecao_app.render(), projecao_app.render())
        json.loads(projecao_app.render())  # JSON válido

    def test_contrato_da_projecao(self) -> None:
        projecao = projecao_app.projetar()
        self.assertEqual(projecao["versao"], "campos/1")
        self.assertEqual(len(projecao["campos"]), len(CAMPOS))
        self.assertEqual(projecao["bloqueantes"], list(BLOQUEANTES))
        for entrada in projecao["campos"]:
            self.assertIn(entrada["tipo"], TIPOS)
            self.assertIn(entrada["fase"], FASES)
            self.assertIn(entrada["chave"], POR_CHAVE)
            if entrada["condicao"] is not None:
                # A condição aponta sempre para um campo que existe.
                self.assertIn(entrada["condicao"]["campo"], POR_CHAVE)
        for chave in BLOQUEANTES:
            self.assertIn(chave, POR_CHAVE)


if __name__ == "__main__":
    unittest.main()
