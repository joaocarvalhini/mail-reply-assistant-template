"""Testes de `nucleo/uri_sqlite.py` — o URI só de leitura de uma base SQLite.

Documentam o comportamento atual do módulo, sem rede nem base de dados do
projeto. A função só escreve uma string a partir de um `Path`; o teste de
ida-e-volta usa uma pasta e uma base temporárias, apagadas no fim.

A guarda `SqlNumSitioSo` (test_assistente.py) proíbe SQL e `sqlite3.connect`
fora dos módulos dono da base: por isso a ida-e-volta abre a base pelo
`nucleo/registo.py` (`abrir_db`, `abrir_db_para_leitura`, que usa o URI), e
este ficheiro não escreve SQL.
"""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from nucleo import registo
from nucleo.uri_sqlite import uri_so_leitura


class FormaDoUriTest(unittest.TestCase):
    def test_caminho_simples(self):
        self.assertEqual(uri_so_leitura(Path("/dados/loja.db")),
                         "file:/dados/loja.db?mode=ro")

    def test_caminho_relativo(self):
        self.assertEqual(uri_so_leitura(Path("dados") / "loja.db"),
                         "file:dados/loja.db?mode=ro")

    def test_comeca_por_file_e_termina_em_mode_ro(self):
        uri = uri_so_leitura(Path("/x/y.db"))
        self.assertTrue(uri.startswith("file:"))
        self.assertTrue(uri.endswith("?mode=ro"))

    def test_devolve_str(self):
        self.assertIsInstance(uri_so_leitura(Path("/x.db")), str)

    def test_caminho_vazio_vira_ponto(self):
        # `Path("")` é `Path(".")`: o URI aponta para a pasta atual.
        self.assertEqual(uri_so_leitura(Path("")), "file:.?mode=ro")

    def test_dois_pontos_e_barra_ficam_literais(self):
        # `safe='/:'`: a letra de unidade do Windows não é escapada.
        self.assertEqual(uri_so_leitura(Path("C:/dados/loja.db")),
                         "file:C:/dados/loja.db?mode=ro")

    def test_caracteres_nao_reservados_ficam_literais(self):
        self.assertEqual(uri_so_leitura(Path("/a_b-c.d~e/loja123.db")),
                         "file:/a_b-c.d~e/loja123.db?mode=ro")


class EscapeDeCaracteresTest(unittest.TestCase):
    def test_cardinal_e_escapado(self):
        self.assertEqual(uri_so_leitura(Path("/dados/loja #1/x.db")),
                         "file:/dados/loja%20%231/x.db?mode=ro")

    def test_ponto_de_interrogacao_e_escapado(self):
        self.assertEqual(uri_so_leitura(Path("/dados/loja?x.db")),
                         "file:/dados/loja%3Fx.db?mode=ro")

    def test_percentagem_e_escapada(self):
        self.assertEqual(uri_so_leitura(Path("/dados/100%.db")),
                         "file:/dados/100%25.db?mode=ro")

    def test_sequencia_de_escape_no_nome_nao_e_interpretada(self):
        # `%23` escrito no caminho tem de ficar `%2523`, não virar `#`.
        self.assertEqual(uri_so_leitura(Path("/dados/a%23b.db")),
                         "file:/dados/a%2523b.db?mode=ro")

    def test_espaco_e_escapado(self):
        self.assertEqual(uri_so_leitura(Path("/dados/minha loja/x.db")),
                         "file:/dados/minha%20loja/x.db?mode=ro")

    def test_e_comercial_e_igual_sao_escapados(self):
        self.assertEqual(uri_so_leitura(Path("/d/a&b=c.db")),
                         "file:/d/a%26b%3Dc.db?mode=ro")

    def test_nao_ascii_vira_utf8_percentagem(self):
        self.assertEqual(uri_so_leitura(Path("/dados/mãe.db")),
                         "file:/dados/m%C3%A3e.db?mode=ro")

    def test_so_o_sufixo_final_traz_interrogacao_literal(self):
        uri = uri_so_leitura(Path("/a?b#c/x.db"))
        self.assertEqual(uri.count("?"), 1)
        self.assertNotIn("#", uri)


class SeparadoresTest(unittest.TestCase):
    def test_usa_as_posix_com_barras_normais(self):
        # Mesmo com um `Path` montado por partes, o URI não leva `\`.
        uri = uri_so_leitura(Path("dados") / "sub" / "loja.db")
        self.assertNotIn("\\", uri)
        self.assertNotIn("%5C", uri)


class IdaEVoltaRegistoTest(unittest.TestCase):
    """O URI aberto de verdade, pelo `registo.abrir_db_para_leitura`."""

    def _base_com_cursor(self, base: Path, valor: str) -> None:
        con = registo.abrir_db(base)
        try:
            registo.gravar_cursor(con, valor)
            con.commit()
        finally:
            con.close()

    def test_abre_a_base_certa_em_pasta_com_cardinal(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "loja #1" / "x.db"
            self._base_com_cursor(base, "cursor-certo")

            ro = registo.abrir_db_para_leitura(base)
            try:
                self.assertEqual(registo.cursor_atual(ro), "cursor-certo")
            finally:
                ro.close()

    def test_pasta_com_percentagem_e_interrogacao(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "100%" / "a%23b.db"
            self._base_com_cursor(base, "v")

            ro = registo.abrir_db_para_leitura(base)
            try:
                self.assertEqual(registo.cursor_atual(ro), "v")
            finally:
                ro.close()

    def test_conexao_e_so_de_leitura(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "x.db"
            self._base_com_cursor(base, "antes")

            ro = registo.abrir_db_para_leitura(base)
            try:
                with self.assertRaises(sqlite3.OperationalError):
                    registo.gravar_cursor(ro, "depois")
                self.assertEqual(registo.cursor_atual(ro), "antes")
            finally:
                ro.close()


if __name__ == "__main__":
    unittest.main()
