"""Todos os testes das skills MRA num só comando, a partir da raiz:

    python .agents/skills/test_skills_mra.py

Carrega os `scripts/test_*.py` de cada `.agents/skills/mra-*` (as pastas têm
hífen, não são pacotes, por isso o discover não desce sozinho) e verifica as
cópias geradas para o Claude Code e a política de invocação.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import gerar_copias_claude as g  # noqa: E402


def _modulos_de_teste() -> list:
    modulos = []
    for skill in sorted(AQUI.glob("mra-*/scripts")):
        for f in sorted(skill.glob("test_*.py")):
            nome = f"_skills_mra_{skill.parent.name.replace('-', '_')}_{f.stem}"
            spec = importlib.util.spec_from_file_location(nome, f)
            mod = importlib.util.module_from_spec(spec)
            sys.modules[nome] = mod
            spec.loader.exec_module(mod)
            modulos.append(mod)
    return modulos


class Camada(unittest.TestCase):
    def test_copias_do_claude_iguais_a_fonte(self):
        self.assertEqual(g.diferencas(), [], "correr: python .agents/skills/gerar_copias_claude.py")

    def test_copia_tem_o_corpo_e_o_frontmatter_canonico(self):
        for s in g.skills():
            with self.subTest(skill=s.name):
                fonte_fm, fonte_corpo = g.dividir((s / "SKILL.md").read_text(encoding="utf-8"))
                copia_fm, copia_corpo = g.dividir(g.copia(s))
                self.assertEqual(copia_corpo, fonte_corpo)
                self.assertTrue(set(fonte_fm) <= set(copia_fm))
                self.assertTrue(any(l.startswith("# GERADO") for l in copia_fm))

    def test_frontmatter_portatil_e_explicito(self):
        """O SKILL.md canónico fica no standard (name, description) e o nome
        coincide com a pasta; nesta V1 todas as skills MRA são explicit-only
        nos dois agentes."""
        for s in g.skills():
            with self.subTest(skill=s.name):
                fm, _ = g.dividir((s / "SKILL.md").read_text(encoding="utf-8"))
                chaves = {l.split(":", 1)[0] for l in fm if ":" in l}
                self.assertTrue(chaves <= {"name", "description", "license", "compatibility",
                                           "metadata", "allowed-tools"}, chaves)
                self.assertIn(f"name: {s.name}", fm)
                descricao = next(l for l in fm if l.startswith("description:"))
                self.assertLessEqual(len(descricao), 1024)
                valor = descricao.split(":", 1)[1].strip()
                # escalar YAML simples: «: » ou « #» partiriam o parsing
                self.assertNotIn(": ", valor)
                self.assertNotIn(" #", valor)
                self.assertFalse(valor.startswith(("'", '"', "[", "{", "&", "*", "!", "|", ">")))
                claude = json.loads((s / "agents" / "claude.json").read_text(encoding="utf-8"))
                self.assertIs(claude.get("disable-model-invocation"), True)
                openai = (s / "agents" / "openai.yaml").read_text(encoding="utf-8")
                self.assertIn("allow_implicit_invocation: false", openai)


def load_tests(loader: unittest.TestLoader, testes, padrao):
    suite = unittest.TestSuite()
    suite.addTests(loader.loadTestsFromTestCase(Camada))
    for mod in _modulos_de_teste():
        suite.addTests(loader.loadTestsFromModule(mod))
    return suite


if __name__ == "__main__":
    unittest.main()
