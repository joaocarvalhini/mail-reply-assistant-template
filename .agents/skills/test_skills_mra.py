"""Todos os testes das skills MRA num só comando, a partir da raiz:

    python .agents/skills/test_skills_mra.py

Carrega os `scripts/test_*.py` de cada `.agents/skills/mra-*` (as pastas têm
hífen, não são pacotes, por isso o discover não desce sozinho) e verifica as
cópias geradas para o Claude Code e a política de invocação.
"""
from __future__ import annotations

import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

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
    """O gerador num repositório temporário: fronteira do destino, validação
    antes de escrever, escrita determinística, órfãos e reposição a meio."""

    SKILL = "---\nname: {n}\ndescription: Faz uma coisa.\n---\n\n# Corpo\n\ntexto\n"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mra-gerador-"))
        self.raiz = self.tmp / "repo"
        self.fonte = self.raiz / ".agents" / "skills"
        self.destino = self.raiz / ".claude" / "skills"
        self.fonte.mkdir(parents=True)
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
        return g.gerar(self.fonte, self.destino, self.raiz)

    def diferencas(self):
        return g.diferencas(self.fonte, self.destino, self.raiz)

    def estado(self) -> dict[str, bytes]:
        if not self.destino.exists():
            return {}
        return {f.relative_to(self.destino).as_posix(): f.read_bytes()
                for f in self.destino.rglob("*") if f.is_file()}

    # -- geração normal ------------------------------------------------------

    def test_destino_novo_gera_lf_utf8_e_e_idempotente(self):
        self.skill("mra-dois", "---\r\nname: mra-dois\r\ndescription: Ç.\r\n---\r\ncorpo\r\n")
        plano, feito = self.gerar()
        self.assertEqual(plano.erros, [])
        self.assertEqual(len(feito), 2)
        dados = (self.destino / "mra-dois" / "SKILL.md").read_bytes()
        self.assertNotIn(b"\r", dados)
        self.assertIn("Ç".encode("utf-8"), dados)
        self.assertEqual(self.gerar()[1], [])
        self.assertEqual(self.diferencas(), [])

    def test_destino_existente_valido_com_skills_nao_geridas(self):
        (self.destino / "outra-skill").mkdir(parents=True)
        (self.destino / "outra-skill" / "SKILL.md").write_text("minha", encoding="utf-8")
        plano, feito = self.gerar()
        self.assertEqual(plano.erros, [])
        self.assertEqual((self.destino / "outra-skill" / "SKILL.md").read_text(encoding="utf-8"), "minha")

    # -- H1: fronteira do destino ---------------------------------------------

    def assertNadaEscrito(self, alvo_externo: Path):
        plano, feito = self.gerar()
        self.assertTrue(plano.erros)
        self.assertEqual(feito, [])
        self.assertEqual(list(alvo_externo.rglob("*")), [])
        self.assertTrue(self.diferencas())

    def test_claude_skills_symlink_e_recusado(self):
        externo = self.tmp / "externo"
        externo.mkdir()
        (self.raiz / ".claude").mkdir()
        os.symlink(externo, self.destino, target_is_directory=True)
        self.assertNadaEscrito(externo)

    def test_ancestral_claude_symlink_e_recusado(self):
        externo = self.tmp / "externo"
        (externo / "skills").mkdir(parents=True)
        os.symlink(externo, self.raiz / ".claude", target_is_directory=True)
        self.assertNadaEscrito(externo / "skills")

    @unittest.skipUnless(os.name == "nt", "junctions NTFS só existem em Windows")
    def test_claude_skills_junction_e_recusada(self):
        import subprocess
        externo = self.tmp / "externo"
        externo.mkdir()
        (self.raiz / ".claude").mkdir()
        subprocess.run(["cmd", "/c", "mklink", "/J", str(self.destino), str(externo)],
                       check=True, capture_output=True)
        self.assertFalse(self.destino.is_symlink())  # não é symlink: é uma junction
        self.assertNadaEscrito(externo)
        os.rmdir(self.destino)  # remove a junction, não o alvo

    def test_destino_que_nao_e_o_esperado_e_recusado(self):
        for destino in (self.tmp / "fora" / ".claude" / "skills", self.raiz / ".claude" / "outra",
                        self.raiz / ".claude" / "skills" / ".." / ".." / ".." / "fora"):
            with self.subTest(destino=destino):
                plano, feito = g.gerar(self.fonte, destino, self.raiz)
                self.assertTrue(plano.erros)
                self.assertEqual(feito, [])
        self.assertFalse((self.tmp / "fora").exists())

    def test_claude_ficheiro_em_vez_de_pasta(self):
        (self.raiz / ".claude").write_text("x", encoding="utf-8")
        plano, feito = self.gerar()
        self.assertTrue(plano.erros)

    def test_e_ligacao(self):
        alvo = self.tmp / "alvo"
        alvo.mkdir()
        os.symlink(alvo, self.tmp / "ligacao", target_is_directory=True)
        self.assertTrue(g.e_ligacao(self.tmp / "ligacao"))
        self.assertFalse(g.e_ligacao(alvo))
        self.assertFalse(g.e_ligacao(self.tmp / "nao-existe"))

    # -- órfãos e fontes inválidas ----------------------------------------------

    def test_orfao_gerado_e_removido_e_detetado_antes(self):
        self.gerar()
        shutil.rmtree(self.fonte / "mra-um")
        self.skill("mra-renomeada")
        self.assertIn("mra-um: cópia órfã (a fonte foi removida ou renomeada)", self.diferencas())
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
        (com_extra / "SKILL.md").write_text(f"---\n{g.MARCA}mra-extra/SKILL.md por x.\n---\n", encoding="utf-8")
        (com_extra / "notas.txt").write_text("meu", encoding="utf-8")
        plano, feito = self.gerar()
        self.assertEqual(len(plano.erros), 2)
        self.assertEqual(feito, [])
        self.assertTrue((manual / "SKILL.md").is_file() and (com_extra / "notas.txt").is_file())
        self.assertFalse((self.destino / "mra-um").exists())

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

    def test_subpasta_destino_symlink_e_recusada(self):
        alvo = self.tmp / "alvo"
        alvo.mkdir()
        self.destino.mkdir(parents=True)
        os.symlink(alvo, self.destino / "mra-um", target_is_directory=True)
        plano, feito = self.gerar()
        self.assertTrue(plano.erros)
        self.assertEqual(list(alvo.iterdir()), [])

    # -- M3: falha a meio --------------------------------------------------------

    def preparar_conjunto(self) -> dict[str, bytes]:
        """Um estado gerido existente: duas cópias antigas e um órfão gerado."""
        self.skill("mra-dois")
        self.skill("mra-velha")
        self.gerar()
        for n in ("mra-um", "mra-dois"):
            (self.fonte / n / "SKILL.md").write_bytes(self.SKILL.format(n=n).replace("texto", "novo").encode())
        shutil.rmtree(self.fonte / "mra-velha")
        return self.estado()

    def test_falha_depois_da_primeira_publicacao_repoe_tudo(self):
        antes = self.preparar_conjunto()
        real, chamadas = g._escrever_atomico, []

        def falha_na_segunda(f, dados):
            chamadas.append(f)
            if len(chamadas) == 2:
                raise OSError("disco cheio (injetado)")
            real(f, dados)
        with mock.patch.object(g, "_escrever_atomico", falha_na_segunda):
            with self.assertRaises(g.FalhaDeGeracao) as ctx:
                self.gerar()
        self.assertEqual(ctx.exception.por_repor, [])
        self.assertEqual(self.estado(), antes)  # nem conjunto misto, nem órfão perdido
        plano, feito = self.gerar()  # nova execução repara deterministicamente
        self.assertEqual(plano.erros, [])
        self.assertEqual(self.diferencas(), [])

    def test_falha_ao_remover_orfao_repoe_as_escritas(self):
        antes = self.preparar_conjunto()
        real_unlink = Path.unlink

        def unlink(self_, *a, **k):
            if self_.name == "SKILL.md" and self_.parent.name == "mra-velha":
                raise PermissionError("bloqueado (injetado)")
            return real_unlink(self_, *a, **k)
        with mock.patch.object(Path, "unlink", unlink):
            with self.assertRaises(g.FalhaDeGeracao):
                self.gerar()
        self.assertEqual(self.estado(), antes)

    def test_reposicao_que_falha_e_fatal_e_detetavel_e_reparavel(self):
        self.preparar_conjunto()
        real, chamadas = g._escrever_atomico, []

        def falha_tudo_depois_da_primeira(f, dados):
            chamadas.append(f)
            if len(chamadas) >= 2:
                raise OSError("I/O (injetado)")
            real(f, dados)
        with mock.patch.object(g, "_escrever_atomico", falha_tudo_depois_da_primeira):
            with self.assertRaises(g.FalhaDeGeracao) as ctx:
                self.gerar()
        self.assertTrue(ctx.exception.por_repor)
        # a primeira cópia publicada é exatamente a que fica por repor, e é nomeada
        self.assertIn(chamadas[0].parent.name, " ".join(ctx.exception.por_repor))
        self.assertTrue(self.diferencas())  # --verificar vê o estado residual
        plano, feito = self.gerar()
        self.assertEqual(plano.erros, [])
        self.assertEqual(self.diferencas(), [])

    def test_main_devolve_2_em_falha_fatal(self):
        with mock.patch.object(g, "gerar", side_effect=g.FalhaDeGeracao("x", ["a"])):
            err = io.StringIO()
            with redirect_stderr(err), redirect_stdout(io.StringIO()):
                self.assertEqual(g.main([]), 2)
        self.assertIn("ERRO FATAL", err.getvalue())


def load_tests(loader: unittest.TestLoader, testes, padrao):
    suite = unittest.TestSuite()
    suite.addTests(loader.loadTestsFromTestCase(Camada))
    suite.addTests(loader.loadTestsFromTestCase(Gerador))
    for mod in _modulos_de_teste():
        suite.addTests(loader.loadTestsFromModule(mod))
    return suite


if __name__ == "__main__":
    unittest.main()
