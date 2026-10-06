"""Testes do propriedades.py (mra-control-plane-safety). Só leem ficheiros.

    python -m unittest discover -s .agents/skills/mra-control-plane-safety/scripts
"""
from __future__ import annotations

import io
import json
import shlex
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
REGRAS = json.loads((RAIZ / ".agents/skills/mra-change-impact/regras.json").read_text(encoding="utf-8"))["regras"]


class Inventario(unittest.TestCase):
    def test_toda_a_evidencia_e_toda_a_fonte_existem(self):
        self.assertEqual(pr.verificar(PROPS), [])

    def test_as_doze_propriedades_e_as_tres_por_implementar(self):
        self.assertEqual(len(PROPS), 12)
        self.assertEqual({p["id"] for p in PROPS if p["estado"] == "nao_implementada"},
                         {"revisao-desired-abaixo-da-effective", "revisao-igual-e-noop",
                          "revisao-aplica-uma-vez"})

    def test_nenhum_titulo_promete_universalidade(self):
        """O inventário fala do que foi exercitado, não de «cada pedido»."""
        for p in PROPS:
            with self.subTest(p=p["id"]):
                texto = (p["titulo"] + " " + p.get("alcance", "")).casefold()
                for palavra in ("em cada pedido", "garantid", "sempre", "nunca alcança"):
                    self.assertNotIn(palavra, texto)

    def test_parciais_dizem_o_que_fica_de_fora(self):
        for p in PROPS:
            if p["estado"] != "evidencia_local":
                with self.subTest(p=p["id"]):
                    self.assertTrue(p.get("fora_do_alcance"))

    def test_ids_do_classificador_existem_e_chamam_esta_skill(self):
        usados = {i for r in REGRAS for i in r.get("propriedades", [])}
        self.assertTrue(usados)
        self.assertEqual(usados - {p["id"] for p in PROPS}, set())
        for r in REGRAS:
            if r.get("propriedades"):
                with self.subTest(padroes=r["padroes"]):
                    self.assertIn("mra-control-plane-safety", r.get("skills", []))


class Esquema(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mra-props-"))
        self.base = json.loads(pr.DADOS.read_text(encoding="utf-8"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def carregar_com(self, mudar) -> None:
        dados = json.loads(json.dumps(self.base))
        mudar(dados)
        f = self.tmp / "p.json"
        f.write_text(json.dumps(dados), encoding="utf-8")
        pr.carregar(f)

    def test_recusas(self):
        casos = {
            "estado antigo": lambda d: d["propriedades"][0].update(estado="coberta"),
            "tipo desconhecido": lambda d: d["propriedades"][0]["evidencia"][0].update(tipo="e2e"),
            "parcial sem alcance": lambda d: d["propriedades"][0].update(alcance=""),
            "nao_implementada com evidência": lambda d: d["propriedades"][-1]["evidencia"].append(
                d["propriedades"][0]["evidencia"][0]),
            "local com gate aberto": lambda d: d["propriedades"][0].update(estado="evidencia_local"),
            "vocabulário divergente": lambda d: d["estados"].pop("evidencia_local"),
        }
        for nome, mudar in casos.items():
            with self.subTest(nome), self.assertRaises(pr.EsquemaInvalido):
                self.carregar_com(mudar)


class Deriva(unittest.TestCase):
    """Um nome de teste ou um heading que muda é apanhado."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mra-props-"))
        (self.tmp / "app/tests").mkdir(parents=True)
        (self.tmp / "app/tests/x.test.js").write_text("test('A não lê B', () => {})\n", encoding="utf-8")
        (self.tmp / "test_y.py").write_text(
            "import unittest\nclass C(unittest.TestCase):\n    def test_b(self):\n        pass\n",
            encoding="utf-8")
        (self.tmp / "doc.md").write_text("# Titulo\n## 6. Secção\n### Abertas\n", encoding="utf-8")
        self.props = [{"id": "p", "titulo": "t", "estado": "evidencia_parcial", "alcance": "x",
                       "fontes": [{"ficheiro": "doc.md", "seccao": "6. Secção"}],
                       "gate_ao_vivo": {"id": "R8", "estado": "aberto",
                                        "fonte": {"ficheiro": "doc.md", "seccao": "Abertas"}},
                       "evidencia": [{"ficheiro": "app/tests/x.test.js", "tipo": "rota", "teste": "A não lê B"},
                                     {"ficheiro": "test_y.py", "tipo": "processo", "teste": "test_b"}]}]

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_sem_deriva(self):
        self.assertEqual(pr.verificar(self.props, self.tmp), [])

    def test_teste_renomeado_headings_mudados_e_ficheiro_apagado(self):
        (self.tmp / "app/tests/x.test.js").write_text("test('A não lê B (v2)', () => {})\n", encoding="utf-8")
        (self.tmp / "doc.md").write_text("# Titulo\n## 6. Outra\n", encoding="utf-8")
        (self.tmp / "test_y.py").unlink()
        self.assertEqual(len(pr.verificar(self.props, self.tmp)), 4)  # teste, ficheiro, secção, gate

    def test_substring_de_outro_nome_nao_conta(self):
        (self.tmp / "app/tests/x.test.js").write_text("test('A não lê B nem C', () => {})\n", encoding="utf-8")
        self.assertEqual(len(pr.verificar(self.props, self.tmp)), 1)

    def test_comandos_estruturados(self):
        cmds = pr.comandos(self.props, self.tmp)
        self.assertIn({"argv": ["node", "--test", "tests/x.test.js"], "cwd": "app",
                       "humano": "node --test tests/x.test.js"}, cmds)
        self.assertIn(["python", "-m", "unittest", "test_y.C.test_b"], [c["argv"] for c in cmds])

    def test_humano_com_quoting(self):
        for nome in ("a b.test.js", "a&b;c.test.js", "a'b\".test.js"):
            with self.subTest(nome=nome):
                c = pr._comando(["node", "--test", f"tests/{nome}"], "app")
                self.assertEqual(shlex.split(c["humano"]), c["argv"])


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
        self.assertIn("R8 aberto", saida)
        codigo, saida = self.correr("--propriedade", "revisao-igual-e-noop")
        self.assertIn("sem evidência", saida)
        self.assertIn("não garantia", saida)
        self.assertEqual(self.correr("--propriedade", "nao-existe")[0], 2)


if __name__ == "__main__":
    unittest.main()
