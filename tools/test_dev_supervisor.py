"""Testes do MRA Dev Supervisor: sem rede, sem quota, sem tocar no repositório real.

Cada teste cria um repositório git temporário com uma worktree ligada, e os
agentes são o testdata/fake_agent.py. O ambiente dos testes é uma cópia do
atual sem a marca do supervisor: estes testes também correm dentro de um run
(a suite dev-supervisor), e aí a marca está definida.

    python -m unittest discover -s tools
"""

from __future__ import annotations

import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import dev_supervisor as ds  # noqa: E402

FAKE = Path(__file__).resolve().parent / "testdata" / "fake_agent.py"


def git(cwd: Path, *args: str) -> str:
    p = subprocess.run(["git", "-c", "user.name=Teste", "-c", "user.email=teste@exemplo.invalid",
                        "-c", "core.autocrlf=false", *args],
                       cwd=cwd, check=True, capture_output=True, text=True)
    return p.stdout


def apagar(caminho: Path) -> None:
    def tratar(funcao, alvo, _exc) -> None:
        os.chmod(alvo, stat.S_IWRITE)
        funcao(alvo)
    shutil.rmtree(caminho, onexc=tratar)


class Base(unittest.TestCase):
    """Repositório `principal` (branch main) com a worktree `wt` em feat/x."""

    ramo = "feat/x"

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="mra-sup-"))
        self.addCleanup(apagar, self.tmp)
        self.principal = self.tmp / "principal"
        self.principal.mkdir()
        git(self.principal, "init", "-q", "-b", "main")
        (self.principal / "a.py").write_text("x = 1\n", encoding="utf-8")
        (self.principal / ".gitignore").write_text(".env\nenv/\n", encoding="utf-8")
        git(self.principal, "add", "-A")
        git(self.principal, "commit", "-q", "-m", "base")
        self.wt = self.tmp / "wt"
        git(self.principal, "worktree", "add", "-q", "-b", self.ramo, str(self.wt))
        self.registo = self.tmp / "registo.jsonl"
        self.saida = io.StringIO()
        self.env = {k: v for k, v in os.environ.items()
                    if k != ds.MARCA_ATIVO and k not in ds.VARIAVEIS_DE_FATURACAO
                    and not k.startswith("FAKE_")}
        self.env["FAKE_REGISTO"] = str(self.registo)

    def cfg(self, **kw) -> ds.Config:
        opcoes = dict(repo=self.wt, ambiente=self.env, tarefa="Tarefa de teste", saida=self.saida,
                      claude_cmd=[sys.executable, str(FAKE), "claude"],
                      codex_cmd=[sys.executable, str(FAKE), "codex"])
        opcoes.update(kw)
        return ds.Config(**opcoes)

    def invocacoes(self, papel: str | None = None) -> list[dict]:
        if not self.registo.exists():
            return []
        linhas = [json.loads(l) for l in self.registo.read_text(encoding="utf-8").splitlines()]
        return [l for l in linhas if papel is None or l["papel"] == papel]

    def git_dir(self) -> Path:
        return Path(git(self.wt, "rev-parse", "--absolute-git-dir").strip())


class AllowlistDoGit(Base):
    def test_subcomandos_que_escrevem_rebentam_antes_de_correr(self) -> None:
        g = ds.Git(self.wt, self.env)
        for sub in ("push", "commit", "merge", "reset", "checkout", "switch", "stash", "rebase",
                    "branch", "tag", "clean", "restore", "worktree", "config", "fetch", "pull"):
            with self.subTest(sub=sub), self.assertRaises(ds.ErroInterno):
                g(sub)

    def test_add_e_write_tree_so_com_indice_temporario(self) -> None:
        g = ds.Git(self.wt, self.env)
        for sub in ("add", "write-tree"):
            with self.subTest(sub=sub), self.assertRaises(ds.ErroInterno):
                g(sub, "-A") if sub == "add" else g(sub)

    def test_leitura_corre(self) -> None:
        self.assertEqual(ds.Git(self.wt, self.env)("symbolic-ref", "--short", "HEAD").strip(),
                         "feat/x")


class Pecas(unittest.TestCase):
    def test_ramos_protegidos(self) -> None:
        for ramo in ("main", "master", "deploy/m2-f-beta1-runtime"):
            self.assertTrue(ds.ramo_protegido(ramo), ramo)
        for ramo in ("feat/dev-supervisor", "fix/main-menu", "deployar"):
            self.assertFalse(ds.ramo_protegido(ramo), ramo)

    def test_variaveis_de_faturacao_saem_do_ambiente_dos_agentes(self) -> None:
        env, removidas = ds.ambiente_dos_filhos(
            {"PATH": "x", "ANTHROPIC_API_KEY": "a", "CODEX_API_KEY": "b", "OPENAI_BASE_URL": "c"})
        self.assertEqual(sorted(removidas), ["ANTHROPIC_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL"])
        for nome in ds.VARIAVEIS_DE_FATURACAO:
            self.assertNotIn(nome, env)
        self.assertEqual(env[ds.MARCA_ATIVO], "1")

    def test_redator_tira_valores_do_ambiente_e_formatos_de_chave(self) -> None:
        chave = "sk-" + "ant-" + "a1b2c3d4e5" * 3
        redator = ds.Redator({"MEU_TOKEN": "valor-muito-secreto", "PATH": "C:/bin/qualquer"})
        texto = redator(f"token=valor-muito-secreto chave={chave} caminho=C:/bin/qualquer")
        self.assertNotIn("valor-muito-secreto", texto)
        self.assertNotIn(chave, texto)
        self.assertIn("C:/bin/qualquer", texto)


class Preflight(Base):
    def correr(self, **kw) -> int:
        return ds.executar(self.cfg(dry_run=True, **kw))

    def assertAborta(self, codigo: int, texto: str) -> None:
        self.assertEqual(codigo, ds.SAIDA_ABORT, self.saida.getvalue())
        self.assertIn(texto, self.saida.getvalue())
        self.assertEqual(self.invocacoes(), [], "nenhum agente pode ter trabalhado")

    def test_dry_run_numa_worktree_limpa_nao_chama_agentes(self) -> None:
        self.assertEqual(self.correr(), 0, self.saida.getvalue())
        self.assertIn("DRY-RUN", self.saida.getvalue())
        self.assertEqual(self.invocacoes(), [])
        self.assertFalse((self.git_dir() / "dev-supervisor").exists())

    def test_recusa_o_checkout_principal(self) -> None:
        self.assertAborta(self.correr(repo=self.principal), "checkout principal")

    def test_recusa_head_destacado(self) -> None:
        solto = self.tmp / "solto"
        git(self.principal, "worktree", "add", "-q", "--detach", str(solto))
        self.assertAborta(self.correr(repo=solto), "HEAD destacado")

    def test_recusa_branch_de_deploy(self) -> None:
        deploy = self.tmp / "deploy"
        git(self.principal, "worktree", "add", "-q", "-b", "deploy/beta", str(deploy))
        self.assertAborta(self.correr(repo=deploy), "protegida")

    def test_recusa_arvore_suja(self) -> None:
        (self.wt / "novo.txt").write_text("x", encoding="utf-8")
        self.assertAborta(self.correr(), "não está limpa")

    def test_recusa_operacao_a_meio(self) -> None:
        (self.git_dir() / "MERGE_HEAD").write_text("0" * 40, encoding="utf-8")
        self.assertAborta(self.correr(), "MERGE_HEAD")

    def test_recusa_env_na_worktree(self) -> None:
        (self.wt / ".env").write_text("ANTHROPIC_API_KEY=x\n", encoding="utf-8")
        self.assertAborta(self.correr(), ".env")

    def test_recusa_trinco_existente(self) -> None:
        (self.git_dir() / "dev-supervisor.lock").write_text("1", encoding="utf-8")
        self.assertAborta(self.correr(), "outro run")

    def test_recusa_correr_dentro_de_outro_supervisor(self) -> None:
        self.env[ds.MARCA_ATIVO] = "1"
        self.assertAborta(self.correr(), ds.MARCA_ATIVO)

    def test_recusa_claude_fora_da_subscricao(self) -> None:
        self.env["FAKE_CLAUDE"] = "auth-api"
        self.assertAborta(self.correr(), "subscrição")

    def test_recusa_codex_sem_sessao_chatgpt(self) -> None:
        self.env["FAKE_CODEX"] = "login-api"
        self.assertAborta(self.correr(), "ChatGPT")

    def test_chaves_de_api_saem_e_ficam_so_pelo_nome(self) -> None:
        self.env["ANTHROPIC_API_KEY"] = "chave-que-nao-pode-aparecer"
        self.assertEqual(self.correr(), 0, self.saida.getvalue())
        self.assertIn("ANTHROPIC_API_KEY", self.saida.getvalue())
        self.assertNotIn("chave-que-nao-pode-aparecer", self.saida.getvalue())

    def test_modelo_do_claude(self) -> None:
        self.correr()
        self.assertIn("modelo sonnet", self.saida.getvalue())
        self.saida.truncate(0)
        self.correr(complexa=True)
        self.assertIn("modelo opus", self.saida.getvalue())
        self.saida.truncate(0)
        self.correr(complexa=True, modelo_claude="sonnet")
        self.assertIn("modelo sonnet", self.saida.getvalue())

    @unittest.skipUnless(os.name == "nt", "os shims .cmd são do Windows")
    def test_recusa_shim_cmd_sem_exe_real(self) -> None:
        pasta = self.tmp / "bin"
        pasta.mkdir()
        (pasta / "codex.cmd").write_text("@echo off\n", encoding="utf-8")
        with self.assertRaises(ds.Abortar):
            ds.resolver_executavel("codex", None, {"PATH": str(pasta), "PATHEXT": ".EXE;.CMD"})


if __name__ == "__main__":
    unittest.main()
