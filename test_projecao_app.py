"""Paridade das projeções do domínio Python para `app/content/`.

    admissao/campos.py     → app/content/campos.json
    admissao/onboarding.py → app/content/onboarding-mapa.json

O invariante (BETA-ARCHITECTURE.md §3.9): alterar um campo ou uma entrada do
mapa no domínio Python faz falhar este teste se a projeção consumida pelo
dashboard ficar desatualizada. Corre da raiz do repositório, sem rede:

    python -m unittest test_projecao_app -v
"""

from __future__ import annotations

import json
import unittest

from admissao import projecao_app
from admissao import onboarding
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


class ProjecaoOnboarding(unittest.TestCase):
    """O mapa onb.* → ficha, como o control plane o consome (§7.1)."""

    def setUp(self) -> None:
        self.projecao = projecao_app.projetar_onboarding()

    def test_ficheiro_em_dia(self) -> None:
        destino = projecao_app.DESTINO_ONBOARDING
        self.assertTrue(destino.exists(), f"{destino} não existe — gera a projeção")
        self.assertEqual(
            destino.read_text(encoding="utf-8"),
            projecao_app.render_onboarding(),
            "app/content/onboarding-mapa.json ficou velho — corre "
            "`python -m admissao.projecao_app`",
        )

    def test_deterministica(self) -> None:
        self.assertEqual(projecao_app.render_onboarding(), projecao_app.render_onboarding())
        json.loads(projecao_app.render_onboarding())

    def test_cobre_o_mapa_inteiro(self) -> None:
        self.assertEqual(self.projecao["versao"], "onboarding-mapa/1")
        self.assertEqual(set(self.projecao["entradas"]), set(onboarding.MAPA))
        for chave, entrada in self.projecao["entradas"].items():
            origem = onboarding.MAPA[chave]
            self.assertEqual(entrada["categoria"], origem.categoria)
            self.assertEqual(entrada["destinos"], list(origem.destinos))
            self.assertEqual(entrada["consumido_por"], origem.consumido_por)

    def test_cobre_o_contrato_canonico(self) -> None:
        """Um campo onb.* novo no contrato do website sem entrada no mapa falha."""
        contrato = onboarding.carregar_contrato()
        for campo in onboarding.campos_do(contrato):
            self.assertIn(campo["chave"], self.projecao["entradas"])

    def test_categorias_sao_as_tres_congeladas(self) -> None:
        for entrada in self.projecao["entradas"].values():
            self.assertIn(entrada["categoria"], ("direto", "transformado", "sem_destino"))

    def test_destinos_existem_na_tabela_de_campos(self) -> None:
        """Nada do mapa aponta para um campo que a ficha não tem."""
        for chave, entrada in self.projecao["entradas"].items():
            for destino in entrada["destinos"]:
                self.assertIn(destino, POR_CHAVE, f"{chave} aponta para {destino}")
        for destino in self.projecao["da_equipa"]:
            self.assertIn(destino, POR_CHAVE)

    def test_da_equipa_espelha_a_origem(self) -> None:
        self.assertEqual(self.projecao["da_equipa"], dict(onboarding.DA_EQUIPA))
        # esc.frequencia_urgente continua fora de propósito: ninguém a sabe
        # antes de a loja operar, e o wizard tem de a perguntar.
        self.assertNotIn("esc.frequencia_urgente", self.projecao["da_equipa"])
        self.assertEqual(
            self.projecao["nota_frequencia_urgente"], onboarding.NOTA_FREQUENCIA_URGENTE)

    def test_direto_tem_destino_e_sem_destino_nao(self) -> None:
        for chave, entrada in self.projecao["entradas"].items():
            if entrada["categoria"] == "sem_destino":
                self.assertEqual(entrada["destinos"], [], chave)
                self.assertTrue(entrada["nota"], f"{chave}: sem_destino exige nota")
            elif not entrada["consumido_por"]:
                self.assertTrue(entrada["destinos"], chave)


if __name__ == "__main__":
    unittest.main()
