"""Todos os testes das skills MRA num só comando, a partir da raiz:

    python .agents/skills/test_skills_mra.py

Carrega os `scripts/test_*.py` de cada `.agents/skills/mra-*` (as pastas têm
hífen, não são pacotes, por isso o discover não desce sozinho) e verifica as
cópias geradas para o Claude Code e a política de invocação.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
import tempfile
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


    def test_conjunto_da_v1(self):
        self.assertEqual([s.name for s in g.skills()],
                         ["mra-change-impact", "mra-control-plane-safety", "mra-email-evals"])


class Gerador(unittest.TestCase):
    """O gerador em pastas temporárias: valida antes de escrever, escreve de
    forma atómica e determinística, e só remove órfãos que são seus."""

    SKILL = "---\nname: {n}\ndescription: Faz uma coisa.\n---\n\n# Corpo\n\ntexto\n"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mra-gerador-"))
        self.fonte, self.destino = self.tmp / "fonte", self.tmp / "destino"
        self.fonte.mkdir()
        self.skill("mra-um")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def skill(self, nome: str, texto: str | None = None, claude: dict | None = None) -> Path:
        d = self.fonte / nome
        (d / "agents").mkdir(parents=True, exist_ok=True)
        (d / "SKILL.md").write_bytes((texto or self.SKILL.format(n=nome)).encode("utf-8"))
        (d / "agents" / "claude.json").write_text(json.dumps(claude or {"disable-model-invocation": True}),
                                                  encoding="utf-8")
        return d

    def gerar(self):
        return g.gerar(self.fonte, self.destino)

    def test_gera_lf_utf8_e_e_idempotente(self):
        self.skill("mra-dois", "---\r\nname: mra-dois\r\ndescription: Ç.\r\n---\r\ncorpo\r\n")
        plano, feito = self.gerar()
        self.assertEqual(plano.erros, [])
        self.assertEqual(len(feito), 2)
        dados = (self.destino / "mra-dois" / "SKILL.md").read_bytes()
        self.assertNotIn(b"\r", dados)
        self.assertIn("Ç".encode("utf-8"), dados)
        self.assertEqual(self.gerar()[1], [])
        self.assertEqual(g.diferencas(self.fonte, self.destino), [])
        self.assertEqual([p.name for p in (self.destino / "mra-um").iterdir()], ["SKILL.md"])

    def test_orfao_gerado_e_removido_e_detetado_antes(self):
        self.gerar()
        shutil.rmtree(self.fonte / "mra-um")
        self.skill("mra-renomeada")
        self.assertIn("mra-um: cópia órfã (a fonte foi removida ou renomeada)",
                      g.diferencas(self.fonte, self.destino))
        plano, feito = self.gerar()
        self.assertEqual(plano.erros, [])
        self.assertFalse((self.destino / "mra-um").exists())
        self.assertTrue((self.destino / "mra-renomeada" / "SKILL.md").is_file())

    def test_orfao_manual_nunca_e_removido_e_nada_se_escreve(self):
        manual = self.destino / "mra-manual"
        manual.mkdir(parents=True)
        (manual / "SKILL.md").write_text("---\nname: mra-manual\n---\nfeito à mão\n", encoding="utf-8")
        com_extra = self.destino / "mra-extra"
        com_extra.mkdir()
        (com_extra / "SKILL.md").write_text(
            f"---\n{g.MARCA}mra-extra/SKILL.md por x.\n---\n", encoding="utf-8")
        (com_extra / "notas.txt").write_text("meu", encoding="utf-8")
        plano, feito = self.gerar()
        self.assertEqual(len(plano.erros), 2)
        self.assertEqual(feito, [])
        self.assertTrue((manual / "SKILL.md").is_file() and (com_extra / "notas.txt").is_file())
        self.assertFalse((self.destino / "mra-um").exists())  # nada foi escrito

    def test_fonte_invalida_bloqueia_tudo(self):
        casos = {
            "sem frontmatter": ("mra-x", "sem frontmatter\n", None),
            "frontmatter aberto": ("mra-x", "---\nname: mra-x\n", None),
            "name diferente da pasta": ("mra-x", self.SKILL.format(n="mra-y"), None),
            "chave repetida": ("mra-x", None, {"name": "outro"}),
            "claude.json não é objeto": ("mra-x", None, ["a"]),
        }
        for nome, (pasta, texto, claude) in casos.items():
            with self.subTest(nome):
                shutil.rmtree(self.destino, ignore_errors=True)
                d = self.skill(pasta, texto, claude)
                if claude is not None and not isinstance(claude, dict):
                    (d / "agents" / "claude.json").write_text(json.dumps(claude), encoding="utf-8")
                plano, feito = self.gerar()
                self.assertTrue(plano.erros)
                self.assertEqual(feito, [])
                self.assertFalse(self.destino.exists())
                shutil.rmtree(d)

    def test_destino_symlink_e_recusado(self):
        alvo = self.tmp / "alvo"
        alvo.mkdir()
        self.destino.mkdir()
        os.symlink(alvo, self.destino / "mra-um", target_is_directory=True)
        plano, feito = self.gerar()
        self.assertTrue(plano.erros)
        self.assertEqual(list(alvo.iterdir()), [])


def load_tests(loader: unittest.TestLoader, testes, padrao):
    suite = unittest.TestSuite()
    suite.addTests(loader.loadTestsFromTestCase(Camada))
    suite.addTests(loader.loadTestsFromTestCase(Gerador))
    for mod in _modulos_de_teste():
        suite.addTests(loader.loadTestsFromModule(mod))
    return suite


if __name__ == "__main__":
    unittest.main()
