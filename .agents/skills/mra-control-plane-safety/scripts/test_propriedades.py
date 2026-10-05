"""Testes do propriedades.py (mra-control-plane-safety). Só leem ficheiros.

    python -m unittest discover -s .agents/skills/mra-control-plane-safety/scripts
"""
from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import propriedades as pr  # noqa: E402

RAIZ = pr.RAIZ
PROPS = pr.carregar()


class Propriedades(unittest.TestCase):
    def test_toda_a_evidencia_e_toda_a_fonte_existem(self):
        self.assertEqual(pr.verificar(PROPS), [])

    def test_as_doze_propriedades_do_ambito(self):
        self.assertEqual(len(PROPS), 12)
        self.assertEqual({p["id"] for p in PROPS if p["estado"] == "nao_implementada"},
                         {"revisao-desired-abaixo-da-effective", "revisao-igual-e-noop",
                          "revisao-aplica-uma-vez"})

    def test_ids_do_classificador_existem(self):
        regras = json.loads((RAIZ / ".agents/skills/mra-change-impact/regras.json")
                            .read_text(encoding="utf-8"))["regras"]
        usados = {i for r in regras for i in r.get("propriedades", [])}
        self.assertTrue(usados)
        self.assertEqual(usados - {p["id"] for p in PROPS}, set())

    def test_regras_com_propriedades_chamam_esta_skill(self):
        regras = json.loads((RAIZ / ".agents/skills/mra-change-impact/regras.json")
                            .read_text(encoding="utf-8"))["regras"]
        for r in regras:
            if r.get("propriedades"):
                with self.subTest(padroes=r["padroes"]):
                    self.assertIn("mra-control-plane-safety", r.get("skills", []))


class Deriva(unittest.TestCase):
    """Um nome de teste ou um heading que muda é apanhado."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mra-props-"))
        (self.tmp / "app/tests").mkdir(parents=True)
        (self.tmp / "app/tests/x.test.js").write_text("test('A não lê B', () => {})\n", encoding="utf-8")
        (self.tmp / "test_y.py").write_text(
            "import unittest\nclass C(unittest.TestCase):\n    def test_b(self):\n        pass\n",
            encoding="utf-8")
        (self.tmp / "doc.md").write_text("# Titulo\n## 6. Secção\n", encoding="utf-8")
        self.props = [{"id": "p", "titulo": "t", "estado": "coberta",
                       "fontes": [{"ficheiro": "doc.md", "seccao": "6. Secção"}],
                       "evidencia": [{"ficheiro": "app/tests/x.test.js", "teste": "A não lê B"},
                                     {"ficheiro": "test_y.py", "teste": "test_b"}]}]

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_sem_deriva(self):
        self.assertEqual(pr.verificar(self.props, self.tmp), [])

    def test_teste_renomeado_heading_mudado_e_ficheiro_apagado(self):
        (self.tmp / "app/tests/x.test.js").write_text("test('A não lê B (v2)', () => {})\n", encoding="utf-8")
        (self.tmp / "doc.md").write_text("# Titulo\n## 6. Outra\n", encoding="utf-8")
        (self.tmp / "test_y.py").unlink()
        erros = pr.verificar(self.props, self.tmp)
        self.assertEqual(len(erros), 3, erros)

    def test_substring_de_outro_nome_nao_conta(self):
        (self.tmp / "app/tests/x.test.js").write_text("test('A não lê B nem C', () => {})\n", encoding="utf-8")
        self.assertEqual(len(pr.verificar(self.props, self.tmp)), 1)

    def test_comandos_minimos(self):
        cmds = pr.comandos(self.props, self.tmp)
        self.assertIn({"cwd": "app", "cmd": "node --test tests/x.test.js"}, cmds)
        self.assertIn({"cwd": ".", "cmd": "python -m unittest test_y.C.test_b"}, cmds)


class Cli(unittest.TestCase):
    def correr(self, *args: str) -> tuple[int, str]:
        saida = io.StringIO()
        with redirect_stdout(saida), redirect_stderr(io.StringIO()):
            codigo = pr.main(list(args))
        return codigo, saida.getvalue()

    def test_verificar_lacunas_e_propriedade(self):
        self.assertEqual(self.correr("--verificar")[0], 0)
        codigo, saida = self.correr("--lacunas")
        self.assertEqual(codigo, 0)
        self.assertIn("revisao-aplica-uma-vez", saida)
        codigo, saida = self.correr("--propriedade", "revisao-igual-e-noop")
        self.assertIn("sem teste que a prove", saida)
        self.assertEqual(self.correr("--propriedade", "nao-existe")[0], 2)


if __name__ == "__main__":
    unittest.main()
