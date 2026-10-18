"""Testes do docs_sync.py. Repositórios Git temporários (um por classe, reposto em
cada teste); nunca o repositório real, a rede, o ramo real nem worktrees reais.

    python -m unittest test_docs_sync

Amostras de chaves e tokens montadas por componentes (sem literais com forma real).
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import docs_sync as ds

H = "-" * 5
FORA = {"push", "fetch", "pull", "merge", "rebase", "cherry-pick", "reset", "clean",
        "clone", "remote"}

def chave(marca: str = "BEGIN", tipo: str = "RSA ") -> str:
    return f"{H}{marca} {tipo}PRIVATE KEY{H}"

TOKENS = {
    "anthropic": "sk" + "-ant-" + "Ab1" * 10, "openai": "sk" + "-proj-" + "Ab1" * 10,
    "github": "gh" + "p_" + "Ab1" * 10, "github_pat": "github" + "_pat_" + "Ab1" * 10,
    "aws": "AK" + "IA" + "ABCDEFGH12345678", "slack": "xox" + "b-" + "1234567890-abcdef",
    "shopify": "shp" + "at_" + "0123456789abcdef" * 2, "google": "AI" + "za" + "Ab1" * 12,
    "gitlab": "gl" + "pat-" + "Ab1" * 10}
JWT = "ey" + "Jhbgci0iJIUzI1NiJ9" + "." + "eyJzdWIiOiIxMjM0NTY3" + "." + "abcdefghij"
SEGREDO = TOKENS["anthropic"]
TRAILER = "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"

def regras(texto: str | bytes, caminho: str = "x.md") -> list[str]:
    return ds.analisar(caminho, texto if isinstance(texto, bytes) else texto.encode("utf-8"))

class TestFiltro(unittest.TestCase):
    def test_chave_privada_positivos(self):
        corpo = "\n".join(["A" * 64] * 3)
        amostras = {"completa": f"{chave()}\n{corpo}\n{chave('END')}", "truncada": f"{chave()}\n{corpo}",
                    "so rodape": chave("END"), "ec": chave(tipo="EC "), "openssh": chave(tipo="OPENSSH "),
                    "cifrada": chave(tipo="ENCRYPTED "), "pgp": f"{H}BEGIN PGP PRIVATE KEY BLOCK{H}",
                    "generica": chave(tipo=""), "so corpo": "MII" + "A" * 80}
        for nome, texto in amostras.items():
            with self.subTest(nome):
                self.assertIn("chave-privada", regras(texto))

    def test_chave_privada_negativos(self):
        for texto in ("Uma chave privada nunca entra no repositório.", f"{H} separador {H}",
                      "BEGIN RSA PRIVATE KEY sem hífenes", f"{H}BEGIN CERTIFICATE{H}"):
            with self.subTest(texto):
                self.assertEqual(regras(texto), [])

    def test_tokens(self):
        for nome, tok in TOKENS.items():
            with self.subTest(nome):
                self.assertIn("token", regras(f"valor {tok} fim"))
        for texto in ("prefixo sk- sem corpo", "task-" + "a" * 30, "gh" + "p_ curto"):
            with self.subTest(texto):
                self.assertEqual(regras(texto), [])

    def test_jwt_bearer_url_atribuicao(self):
        casos = {"jwt": JWT, "bearer": "Authorization: Bearer " + "abcd1234" * 3,
                 "url-credenciais": "postgres://user:" + "pa55w0rd" + "@db.example.org/x",
                 "atribuicao-segredo": "api_key = " + "A1b2C3d4" * 3}
        for regra, texto in casos.items():
            with self.subTest(regra):
                self.assertIn(regra, regras(texto))
        for texto in ("Authorization: Bearer <TOKEN>", "password = <valor>", "token: curto",
                      "https://exemplo.pt/caminho", "chave: " + "x" * 5):
            with self.subTest(texto):
                self.assertEqual(regras(texto), [])

    def test_atribuicao_de_segredo_aceita_qualquer_valor_longo(self):
        for texto in ('api_key = "' + "p@ss!w0rd#2024$%" + '"', "SECRET_KEY=" + "x" * 16,
                      '"token": "' + "ç!" * 8 + '"', "senha: " + "a" * 16, "My-Password:" + "9" * 40,
                      "token" + "a" * 41 + "=" + "v" * 20, 'token: "' + "x" * 16 + '"',  # nome longo; aspas
                      'token="abcdefgh\\"ijklmnop"', "token='abcdefgh\\'ijklmnop'"):  # aspa escapada no valor
            self.assertIn("atribuicao-segredo", regras(texto), texto)
        for texto in ("senha: " + "a" * 15, "token: " + " ".join(["abcdefgh"] * 6), 'token: "' + "x" * 15 + '"',
                      "chave:\n" + "a" * 40, "tokens são úteis"):
            self.assertEqual(regras(texto), [], texto)

    def test_dados_pessoais(self):
        casos = {"email": ["joana@empresa.pt"], "telefone": ["+351 913 777 001", "913 777 001"],
                 "ip": ["10.1.2.3", "ligar a 8.8.8.8"],
                 "caminho-utilizador": ["C:" + chr(92) + "Users" + chr(92) + "joao", "/home/joao/x"],
                 "marcador-cliente": ["CONFI" + "DENCIAL", "DADOS-DE-" + "CLIENTE"]}
        for regra, textos in casos.items():
            for texto in textos:
                with self.subTest(texto):
                    self.assertIn(regra, regras(texto))
        for texto in ("a@example.com", "a@mail.example.org", "a@dominio.invalid", "+00 000 000 000",
                      "192.0.2.1", "127.0.0.1", "999.1.1.1", "0.0.0.0", "versão 1.2.3"):
            with self.subTest(texto):
                self.assertEqual(regras(texto), [])

    def test_conteudo_invalido(self):
        self.assertEqual(regras(b"\xff\xfe"), ["utf8"])
        self.assertEqual(regras(b"a\0b"), ["nulo"])
        self.assertEqual(regras(b"a" * (ds.LIMITE_BYTES + 1)), ["tamanho"])
        inicio = time.perf_counter()  # custo linear: 1 MB de 'a' (limite generoso; esperado: abaixo de 1 s)
        self.assertEqual(regras(b"a" * ds.LIMITE_BYTES), [])
        self.assertLess(time.perf_counter() - inicio, 5.0)

    def test_excecoes_so_por_lista_e_nunca_para_chaves(self):
        with mock.patch.dict(ds.EXCECOES, {("x.md", "email"): "motivo", ("x.md", "chave-privada"): "m"}):
            self.assertEqual(regras("joana@empresa.pt"), [])
            self.assertIn("email", regras("joana@empresa.pt", "outro.md"))
            self.assertIn("chave-privada", regras(chave()))
        with self.assertRaises(ds.Recusa):  # nunca por linha de comando
            ds._parser().parse_args(["--excecao", "x.md:email"])

    def test_redigir(self):
        saida = ds.redigir(f"erro com {SEGREDO} e joana@empresa.pt e {chave()}")
        self.assertNotIn(SEGREDO, saida)
        self.assertNotIn("joana", saida)
        self.assertIn("<redigido>", saida)

class TestAllowlist(unittest.TestCase):
    def test_invalida(self):
        texto = "# comentário\n\ndocs/a.md\n  docs/b/c.md  \nROADMAP.md\n"  # a válida
        self.assertEqual(ds.carregar_allowlist(texto.encode()), ["docs/a.md", "docs/b/c.md", "ROADMAP.md"])
        mau = ["../x.md", "/abs.md", "docs/*.md", "docs/", "docs", "a.txt", "a.py", "docs/a?.md",
               "docs/project-memory/inbox/x.md", "docs/project-memory/work-logs/x.md", "lojas/x/y.md",
               "docs/case-study/x/README.md", ".agents/skills/x.md", ".claude/x.md", "deploy/x.md",
               "estado/x.md", "env/x.md", "logs/x.md", "backups/x.md", "a/./b.md", "a//b.md",
               "a\\b.md", "C:x.md", ".env.md", "docs/chatgpt-study/ESTADO-DO-MRA.md", "docs/a.md\0"]
        for c in mau:
            with self.subTest(c), self.assertRaises(ds.Recusa):
                ds.carregar_allowlist((c + "\n").encode())
        with self.assertRaises(ds.Recusa):
            ds.carregar_allowlist(b"docs/a.md\ndocs/a.md\n")
        with self.assertRaises(ds.Recusa):
            ds.carregar_allowlist(b"\xff")

    def test_comentarios_de_exclusao_e_guia_com_dados_do_teste(self):
        guia = "docs/template/sincronizar-docs-para-estudo.md"
        texto = f"# cabeçalho\n#   docs/dev-supervisor/THREAT-MODEL.md (excluído)\nAGENTS.md\n\n{guia}\n"
        self.assertEqual(ds.carregar_allowlist(texto.encode()), ["AGENTS.md", guia])
        self.assertFalse(ds.negado(guia))
        self.assertTrue(ds.negado(ds.ESTADO_MD))
        self.assertEqual(regras("A regra de chave privada é construída por componentes.", guia), [])

class Base(unittest.TestCase):
    """Repo temporário por classe: snapshot herdado → docs + allowlist → merge --no-ff;
    worktree `docs/chatgpt-study` criada do snapshot. `setUp` repõe tudo ao estado inicial."""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(tmp.cleanup)
        cls.tmp = Path(tmp.name)
        vazio = cls.tmp / "gitconfig-vazio"
        vazio.write_text("")
        env = mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": str(vazio), "GIT_CONFIG_NOSYSTEM": "1"})
        env.start()
        cls.addClassCleanup(env.stop)
        for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            os.environ.pop(k, None)
        cls.repo, cls.wt, cls.comum = cls.tmp / "repo", cls.tmp / "estudo", cls.tmp / "repo" / ".git"
        cls.repo.mkdir()
        cls.g("init", "-q", "-b", "main")
        cls.config()
        cls.escrever({"codigo.py": "print('herdado')\n", "legado.txt": "herdado\n"})
        cls.snap = cls.commit("snapshot")
        cls.g("worktree", "add", "-q", "-b", ds.RAMO, str(cls.wt), cls.snap)
        patch = mock.patch.object(ds, "SNAPSHOT_INICIAL", cls.snap)
        patch.start()
        cls.addClassCleanup(patch.stop)
        cls.docs = cls.publicar({"docs/a.md": "# A\nconteúdo\n", "docs/b.md": "# B\n",
                                 "docs/extra.md": "# extra\n", "docs/case-study/x.md": "# cliente\n",
                                 "docs/project-memory/inbox/y.md": "# inbox\n"},
                                ["docs/a.md", "docs/b.md"])
        cls.g("checkout", "-q", "-b", "feat")
        cls.escrever({"feat.txt": "f\n"})
        cls.commit("feat")
        cls.g("checkout", "-q", "main")
        cls.g("merge", "--no-ff", "-q", "-m", "Merge feat: exemplo", "feat")
        cls.fonte = cls.g("rev-parse", "main")
        cls._gitdir = Path(cls.g("rev-parse", "--absolute-git-dir", cwd=cls.wt))

    @classmethod
    def config(cls) -> None:
        for k, v in (("user.name", "Teste"), ("user.email", "teste@example.com"), ("core.autocrlf", "false")):
            cls.g("config", k, v)

    def setUp(self):
        gd = self.gitdir()
        for n in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", ds.MARCADOR):
            (gd / n).unlink(missing_ok=True)
        for d in (gd / "rebase-merge", gd / "rebase-apply", self.comum / "docs-sync"):
            shutil.rmtree(d, ignore_errors=True)
        (self.comum / "hooks" / "pre-commit").unlink(missing_ok=True)
        self.g("checkout", "-q", "-f", "-B", ds.RAMO, self.snap, cwd=self.wt)
        self.g("clean", "-fdxq", cwd=self.wt)
        self.g("checkout", "-q", "-f", "main")
        self.g("reset", "-q", "--hard", self.fonte)
        self.g("clean", "-fdq")
        manter = {"refs/heads/main", "refs/heads/feat", "refs/heads/" + ds.RAMO}
        for ref in self.g("for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes").split():
            if ref not in manter:
                self.g("update-ref", "-d", ref)
        self.config()

    @classmethod
    def g(cls, *args: str, cwd: Path | None = None) -> str:
        r = subprocess.run(["git", *args], cwd=cwd or cls.repo, capture_output=True, text=True,
                           encoding="utf-8", check=True)
        return r.stdout.strip()

    @classmethod
    def escrever(cls, ficheiros: dict[str, str | bytes]) -> None:
        for c, d in ficheiros.items():
            alvo = cls.repo / c
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.write_bytes(d if isinstance(d, bytes) else d.encode("utf-8"))

    @classmethod
    def commit(cls, msg: str) -> str:
        cls.g("add", "-A")
        cls.g("commit", "-q", "-m", msg)
        return cls.g("rev-parse", "HEAD")

    @classmethod
    def publicar(cls, ficheiros: dict[str, str | bytes], allow: list[str]) -> str:
        cls.escrever({**ficheiros, ds.ALLOWLIST: "# teste\n" + "\n".join(allow) + "\n"})
        return cls.commit("docs")

    def cli(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ds.main(["--repo", str(self.repo), *args])
        return code, out.getvalue(), err.getvalue()

    def plano(self, ref: str = "main", head: str | None = None):
        return ds.construir_plano(self.repo, ref, None, head)

    def head(self) -> str:
        return self.g("rev-parse", "HEAD", cwd=self.wt)

    def gitdir(self) -> Path:
        return self._gitdir

    def instantaneo(self):
        ficheiros = sorted(str(p.relative_to(self.wt)) for p in self.wt.rglob("*")
                           if ".git" not in p.parts and p.is_file())
        return self.head(), self.g("status", "--porcelain", cwd=self.wt), ficheiros

    def log(self) -> list[dict]:
        ficheiro = self.comum / "docs-sync" / "log.jsonl"
        return [json.loads(ln) for ln in ficheiro.read_text(encoding="utf-8").splitlines()]

    def manifesto(self) -> dict:
        return json.loads((self.wt / ds.MANIFESTO).read_text(encoding="utf-8"))

    def falha_a_meio(self):  # `permitidos` vazio: falha depois de escrever, com o marcador
        p = self.plano()
        p.permitidos = set()
        with self.assertRaises(ds.Falha):
            ds.aplicar(p)

    def aplicar_com_deriva(self, mexe) -> str:  # muda o destino antes da última reconfirmação
        p, original = self.plano(), ds._reconfirmar

        def deriva(plano, caminhos, escrito):
            if escrito:
                mexe()
            return original(plano, caminhos, escrito)

        with mock.patch.object(ds, "_reconfirmar", deriva), self.assertRaises(ds.Recusa) as cm:
            ds.aplicar(p)
        return cm.exception.regra

class TestFonte(Base):
    def test_fonte_invalida_ou_fora_da_main(self):
        self.g("checkout", "-q", "-b", "outra")
        self.escrever({"x.txt": "x"})
        fora = self.commit("fora da main")
        self.g("checkout", "-q", "main")
        for ref, regra in ((fora, "fonte-fora-da-main"), ("../x", "fonte-invalida"), ("outra", "fonte-invalida"),
                           ("--help", "fonte-invalida"), ("0" * 40, "fonte-inexistente")):
            with self.subTest(ref), self.assertRaises(ds.Recusa) as cm:
                ds.resolver_fonte(self.repo, ref)
            self.assertEqual(cm.exception.regra, regra)
        self.assertEqual(self.cli("--fonte", fora)[0], 3)

    def test_resolve_para_sha_completo_e_le_do_objeto_git_e_nao_da_arvore_de_trabalho(self):
        self.assertEqual(ds.resolver_fonte(self.repo, "main"), self.fonte)
        self.assertEqual(ds.resolver_fonte(self.repo, self.docs[:8]), self.docs)
        self.escrever({"docs/a.md": "# A\nsem commit " + SEGREDO + "\n"})
        p = self.plano()
        self.assertEqual(p.conteudo["docs/a.md"], "# A\nconteúdo\n".encode("utf-8"))
        self.assertEqual(self.plano(self.docs).fonte, self.docs)

    def test_symlink_e_em_falta_na_fonte(self):
        oid = subprocess.run(["git", "hash-object", "-w", "--stdin"], cwd=self.repo, input="docs/a.md",
                             capture_output=True, text=True, check=True).stdout.strip()
        self.g("update-index", "--add", "--cacheinfo", f"120000,{oid},docs/link.md")
        self.escrever({ds.ALLOWLIST: "docs/a.md\ndocs/link.md\ndocs/nao-existe.md\n"})
        self.g("add", ds.ALLOWLIST)
        self.g("commit", "-q", "-m", "ligação")
        self.assertEqual(self.plano().bloqueios, [("docs/link.md", "nao-ficheiro-normal"),
                                                  ("docs/nao-existe.md", "em-falta")])
        self.assertEqual(self.cli("--aplicar")[0], 2)

class TestDestino(Base):
    def recusa(self, regra: str, **kw):
        with self.assertRaises(ds.Erro) as cm:
            ds.construir_plano(self.repo, "main", kw.get("worktree"), kw.get("head"))
        self.assertEqual(cm.exception.regra, regra)

    def test_recusas(self):
        self.assertEqual(self.plano().wt.resolve(), self.wt.resolve())  # o destino válido
        self.assertEqual(self.plano(head=self.head()[:10]).head, self.head())
        self.recusa("head-inesperado", head="deadbeef")
        self.recusa("worktree-diferente-do-ramo", worktree=str(self.tmp))
        (self.wt / "sujo.txt").write_text("x")
        self.recusa("destino-sujo")
        self.assertEqual(self.cli("--aplicar")[0], 3)

    def test_operacao_a_meio(self):
        for nome in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD"):
            (self.gitdir() / nome).write_text(self.snap + "\n")
            self.recusa("operacao-a-meio")
            (self.gitdir() / nome).unlink()
        (self.gitdir() / "rebase-merge").mkdir()
        self.recusa("operacao-a-meio")

    def test_sem_ramo_ou_noutro_ramo(self):
        self.g("checkout", "-q", "--detach", cwd=self.wt)
        self.recusa("destino-ausente")
        self.g("checkout", "-q", "-b", "outro", cwd=self.wt)
        self.recusa("destino-ausente")

    def test_snapshot_e_identidade(self):
        with mock.patch.object(ds, "SNAPSHOT_INICIAL", self.fonte):
            self.recusa("snapshot-nao-e-antecessor")
        self.g("config", "--unset", "user.name")
        self.recusa("identidade-em-falta")

    def test_manifesto_anterior_malformado(self):
        (self.wt / "docs" / "chatgpt-study").mkdir(parents=True)
        (self.wt / ds.MANIFESTO).write_text("{}")
        self.g("add", "-A", cwd=self.wt)
        self.g("commit", "-q", "-m", "manifesto mau", cwd=self.wt)
        self.recusa("manifesto-malformado")

    def test_symlink_no_destino(self):
        (self.wt / "docs").mkdir()
        try:
            os.symlink(self.tmp, self.wt / "docs" / "chatgpt-study", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("sem permissão para symlinks")
        self.g("add", "-A", cwd=self.wt)
        self.g("commit", "-q", "-m", "ligação", cwd=self.wt)
        self.recusa("destino-com-ligacao")

class TestSincronizacao(Base):
    def test_dry_run_e_a_omissao_e_nao_escreve(self):
        antes = self.instantaneo()
        code, out, _ = self.cli()
        self.assertEqual(code, 0)
        self.assertEqual(self.instantaneo(), antes)
        self.assertFalse((self.comum / "docs-sync").exists())
        self.assertFalse((self.gitdir() / ds.MARCADOR).exists())
        for esperado in ("dry-run", self.fonte, "novos: 2", "commit previsto: docs(estudo): sincronizar",
                         "candidato: docs/extra.md", "origin/main local: ausente"):
            self.assertIn(esperado, out)
        self.assertNotIn("case-study/x.md", out)
        self.assertNotIn("inbox/y.md", out)

    def test_aplicar_commit_estado_e_idempotencia(self):
        hook = self.comum / "hooks" / "pre-commit"  # se os hooks corressem, o commit falhava
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        self.g("update-ref", "refs/remotes/origin/" + ds.RAMO, self.snap)
        antes = self.head()
        code, out, _ = self.cli("--aplicar", "--head-esperado", antes)
        self.assertEqual(code, 0, out)
        self.assertIn(f'git -C "{self.plano().wt}" push origin {ds.RAMO}', out)
        self.assertIn("aprovação humana explícita", out)
        self.assertIn("1 commit(s) à frente de origin/", out)
        novo = self.head()
        self.assertEqual(self.g("rev-parse", "HEAD^", cwd=self.wt), antes)
        msg = self.g("log", "-1", "--format=%B", cwd=self.wt)
        for parte in (f"docs(estudo): sincronizar documentação de {self.fonte[:7]}", f"Fonte: {self.fonte}"):
            self.assertIn(parte, msg)
        self.assertEqual(ds.TRAILER, TRAILER)
        self.assertEqual(msg.splitlines()[-1], TRAILER)
        self.assertEqual(set(self.g("diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD", cwd=self.wt).split()),
                         {"docs/a.md", "docs/b.md", ds.ESTADO_MD, ds.MANIFESTO})
        m = self.manifesto()
        self.assertEqual(m["fonte"], self.fonte)
        self.assertEqual(m["head_antes"], antes)
        self.assertEqual(m["estado"], "sincronizado")
        self.assertEqual(m["allowlist_sha256"], hashlib.sha256((self.repo / ds.ALLOWLIST).read_bytes()).hexdigest())
        self.assertEqual({f["caminho"]: f["sha256"] for f in m["ficheiros"]},
                         {c: hashlib.sha256((self.repo / c).read_bytes()).hexdigest() for c in ("docs/a.md", "docs/b.md")})
        self.assertEqual(m["integracoes_recentes"][0], {"sha": self.fonte, "assunto": "Merge feat: exemplo"})
        self.assertRegex(m["data_utc"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        estado = (self.wt / ds.ESTADO_MD).read_text(encoding="utf-8")
        for frase in ("não verifica testes, deploy nem estado de produção",
                      "conteúdo do ramo fora do manifesto é herdado e não corresponde necessariamente ao commit fonte",
                      self.fonte, "Merge feat: exemplo"):
            self.assertIn(frase, estado)
        # O estado não contém o SHA do próprio commit; o commit identifica-se pelo Git e pelo log.
        self.assertNotIn(novo, estado + json.dumps(m))
        self.assertNotIn("head_depois", m)
        self.assertEqual(self.g("log", "-1", "--format=%H", "--", ds.MANIFESTO, cwd=self.wt), novo)
        self.assertIn(novo, out)
        self.assertEqual(self.log()[0]["head_depois"], novo)
        self.assertEqual((self.wt / "codigo.py").read_text(), "print('herdado')\n")
        self.assertFalse((self.wt / "docs" / "extra.md").exists())
        code, out, _ = self.cli("--aplicar")
        self.assertEqual((code, self.head()), (0, novo))
        self.assertIn("sem alterações", out)
        self.assertEqual(self.g("status", "--porcelain", cwd=self.wt), "")
        self.assertEqual([e["resultado"] for e in self.log()], ["sincronizado", "sem alterações"])

    def test_alterado_igual_e_remocao_de_quem_saiu_da_allowlist(self):
        self.assertEqual(self.cli("--aplicar")[0], 0)
        self.escrever({"docs/a.md": "# A\nnovo\n", "codigo.py": "print('main')\n"})
        self.publicar({}, ["docs/a.md"])
        p = self.plano()
        self.assertEqual((p.alterados, p.iguais, p.removidos, p.novos), (["docs/a.md"], [], ["docs/b.md"], []))
        self.assertEqual(self.cli("--aplicar")[0], 0)
        self.assertFalse((self.wt / "docs" / "b.md").exists())
        self.assertEqual((self.wt / "docs" / "a.md").read_text(encoding="utf-8"), "# A\nnovo\n")
        self.assertEqual(self.manifesto()["removidos"], ["docs/b.md"])
        self.assertIn("D\tdocs/b.md", self.g("show", "--name-status", "--format=", "HEAD", cwd=self.wt))
        self.assertEqual((self.wt / "codigo.py").read_text(), "print('herdado')\n")
        self.assertTrue((self.wt / "legado.txt").exists())
        self.assertEqual(self.cli("--aplicar")[0], 0)
        self.assertEqual(self.g("rev-list", "--count", "HEAD", cwd=self.wt), "3")

    def test_bloqueio_tudo_ou_nada(self):
        self.publicar({"docs/seg.md": f"# S\n{SEGREDO}\n", "docs/b.md": "# B\ncontacto joana@empresa.pt\n"},
                      ["docs/a.md", "docs/b.md", "docs/seg.md"])
        antes = self.instantaneo()
        for modo in ("--dry-run", "--aplicar"):
            code, out, _ = self.cli(modo)
            self.assertEqual(code, 2)
            self.assertIn("BLOQUEADO: docs/seg.md [token]", out)
            self.assertIn("BLOQUEADO: docs/b.md [email]", out)
            self.assertNotIn(SEGREDO, out)
            self.assertNotIn("joana", out)
            self.assertEqual(self.instantaneo(), antes)
        self.assertFalse((self.gitdir() / ds.MARCADOR).exists())
        linha = self.log()[-1]
        self.assertEqual((linha["codigo"], linha["resultado"]), (2, "bloqueado"))
        self.assertEqual(linha["bloqueios"], [{"caminho": "docs/b.md", "regra": "email"},
                                              {"caminho": "docs/seg.md", "regra": "token"}])
        self.assertNotIn(SEGREDO, (self.comum / "docs-sync" / "log.jsonl").read_text(encoding="utf-8"))
        self.assertEqual(len(self.log()), 1)  # o dry-run não escreve no log

    def test_ficheiros_de_estado_passam_pelo_filtro_tambem_no_dry_run(self):
        self.g("checkout", "-q", "-b", "f2")
        self.escrever({"f2.txt": "x"})
        self.commit("f2")
        self.g("checkout", "-q", "main")
        self.g("merge", "--no-ff", "-q", "-m", "Merge z: contacto joana@empresa.pt", "f2")
        antes = self.instantaneo()
        for modo in ("--dry-run", "--aplicar"):  # o dry-run devolve o código que o --aplicar devolveria
            with self.subTest(modo):
                code, out, _ = self.cli(modo)
                self.assertEqual(code, 2)
                self.assertIn(f"BLOQUEADO: {ds.ESTADO_MD} [email]", out)
                self.assertIn(f"BLOQUEADO: {ds.MANIFESTO} [email]", out)
                self.assertNotIn("joana", out)
                self.assertEqual(self.instantaneo(), antes)

    def test_reconfirma_head_e_worktree_antes_de_escrever(self):
        p = self.plano()
        self.g("commit", "--allow-empty", "-q", "-m", "mudou depois do plano", cwd=self.wt)
        antes = self.instantaneo()
        with self.assertRaises(ds.Recusa) as cm:
            ds.aplicar(p)
        self.assertEqual(cm.exception.regra, "head-mudou")
        self.assertEqual(self.instantaneo(), antes)
        p = self.plano()
        (self.wt / "sujo.txt").write_text("x")
        with self.assertRaises(ds.Recusa) as cm:
            ds.aplicar(p)
        self.assertEqual(cm.exception.regra, "destino-sujo")
        self.assertFalse((self.wt / "docs").exists() or (self.gitdir() / ds.MARCADOR).exists())

    def test_reconfirma_imediatamente_antes_do_commit(self):
        movido = lambda: self.g("update-ref", "refs/heads/" + ds.RAMO, self.fonte)  # noqa: E731
        estranho = lambda: (self.wt / "intruso.txt").write_text("x")  # noqa: E731
        adulterado = lambda: (self.wt / "docs" / "a.md").write_bytes(b"outro\n") and self.g(  # noqa: E731
            "add", "docs/a.md", cwd=self.wt)  # conteúdo diferente do analisado, já no índice
        divergente = lambda: (self.wt / "docs" / "a.md").write_bytes(b"outro\n")  # noqa: E731  (não no índice)
        for mexe, regra, head in ((movido, "head-mudou", self.fonte), (estranho, "destino-sujo", self.snap),
                                  (adulterado, "indice-alterado", self.snap), (divergente, "indice-alterado", self.snap)):
            with self.subTest(regra):
                self.setUp()
                self.assertEqual(self.aplicar_com_deriva(mexe), regra)
                self.assertEqual(self.head(), head)  # o módulo não chegou a commitar
                self.assertTrue((self.gitdir() / ds.MARCADOR).exists())

    def test_reconfirma_o_modo_da_entrada_do_indice(self):
        def modo(m: str):  # mesmo blob, outro modo, entre o `git add` e o commit
            return lambda: self.g("update-index", "--cacheinfo",
                                  f"{m},{self.g('rev-parse', ':docs/a.md', cwd=self.wt)},docs/a.md", cwd=self.wt)

        for m in ("120000", "100755"):
            with self.subTest(m):
                self.setUp()
                self.assertEqual(self.aplicar_com_deriva(modo(m)), "indice-alterado")
                self.assertEqual(self.head(), self.snap)  # nenhum commit
                self.assertTrue((self.gitdir() / ds.MARCADOR).exists())

    def test_ambiente_dos_subprocessos_git_sem_lazy_fetch(self):
        sujo = {"GIT_DIR": "x", "GIT_NO_LAZY_FETCH": "0", "GIT_TERMINAL_PROMPT": "1", "GIT_ASKPASS": "pergunta"}
        with mock.patch.dict(os.environ, sujo):
            env = ds._ambiente()
            with mock.patch.object(ds.subprocess, "run", wraps=subprocess.run) as run:
                ds._git(self.repo, "rev-parse", "HEAD")
        self.assertEqual((env["GIT_NO_LAZY_FETCH"], env["GIT_TERMINAL_PROMPT"], env["GIT_ASKPASS"]), ("1", "0", ""))
        self.assertNotIn("GIT_DIR", env)
        self.assertEqual(run.call_args.kwargs["env"], env)  # o que o subprocesso recebe

    def test_objeto_em_falta_falha_fechada(self):
        with self.assertRaises(ds.Falha) as cm:
            ds._git(self.repo, "cat-file", "blob", "1" * 40)
        self.assertEqual(cm.exception.codigo, 4)

    def test_diff_check_falha_fechada_no_dry_run_no_aplicar_e_no_indice(self):
        self.publicar({"docs/a.md": "# A  \n"}, ["docs/a.md", "docs/b.md"])  # espaço no fim da linha
        antes = self.instantaneo()
        for modo in ("--dry-run", "--aplicar"):  # falha antes de escrever: nada a recuperar
            code, out, _ = self.cli(modo)
            self.assertEqual((code, "diff-check" in out), (4, True))
            self.assertEqual(self.instantaneo(), antes)
        self.assertFalse((self.gitdir() / ds.MARCADOR).exists())
        self.setUp()  # conteúdo bom: agora só o `diff --check` do índice falha
        original = ds._espacos_ok
        with mock.patch.object(ds, "_espacos_ok", lambda cwd, *a: "--cached" not in a and original(cwd, *a)):
            self.assertEqual(self.cli("--aplicar")[0], 4)
        self.assertTrue((self.gitdir() / ds.MARCADOR).exists())
        self.assertEqual(self.cli("--recuperar")[0], 0)

    def test_verificacoes_com_refs_locais(self):
        self.g("update-ref", "refs/remotes/origin/main", self.snap)
        self.assertIn(f"aviso: {self.snap[:12]} difere da fonte", self.cli()[1])
        self.g("update-ref", "refs/remotes/origin/main", self.fonte)
        self.assertIn("origin/main local: igual à fonte", self.cli()[1])
        self.g("update-ref", "refs/remotes/origin/" + ds.RAMO, self.fonte)  # difere em caminhos não permitidos
        antes = self.instantaneo()
        for modo in ("--dry-run", "--aplicar"):
            code, out, _ = self.cli(modo)
            self.assertEqual((code, "diff-origem-fora-da-allowlist" in out), (4, True))
            self.assertEqual(self.instantaneo(), antes)

    def test_marcador_pendente_e_recuperar(self):
        antes = self.instantaneo()
        self.falha_a_meio()
        marcador = self.gitdir() / ds.MARCADOR
        self.assertTrue(marcador.exists())
        self.assertTrue((self.wt / "docs" / "a.md").exists())
        (self.wt / "meu.txt").write_text("do utilizador")
        for modo in ("--aplicar", "--dry-run"):
            self.assertEqual(self.cli(modo)[0], 5)
        code, out, _ = self.cli("--recuperar")
        self.assertEqual(code, 0, out)
        self.assertFalse(marcador.exists())
        self.assertEqual(self.head(), antes[0])
        self.assertEqual(self.g("status", "--porcelain", cwd=self.wt), "?? meu.txt")
        self.assertEqual(self.cli("--recuperar")[1].strip(), "nada a recuperar")
        (self.wt / "meu.txt").unlink()
        self.assertEqual(self.instantaneo(), antes)

    def test_recuperar_recusa_se_o_head_mudou(self):
        self.falha_a_meio()
        self.g("commit", "--allow-empty", "-q", "-m", "outro commit", cwd=self.wt)
        novo = self.head()
        code, out, _ = self.cli("--recuperar")
        self.assertEqual(code, 3)
        self.assertIn("head-mudou-desde-o-marcador", out)
        self.assertEqual(self.head(), novo)
        self.assertTrue((self.gitdir() / ds.MARCADOR).exists())  # nada foi reposto

    def test_recuperar_restaura_alterados_e_marcador_ilegivel(self):
        self.assertEqual(self.cli("--aplicar")[0], 0)
        self.publicar({"docs/a.md": "# A\nv2\n"}, ["docs/a.md", "docs/b.md"])
        self.falha_a_meio()
        self.assertEqual((self.wt / "docs" / "a.md").read_text(encoding="utf-8"), "# A\nv2\n")
        self.assertEqual(self.cli("--recuperar")[0], 0)
        self.assertEqual((self.wt / "docs" / "a.md").read_text(encoding="utf-8"), "# A\nconteúdo\n")
        self.assertEqual(self.g("status", "--porcelain", cwd=self.wt), "")
        marcador = self.gitdir() / ds.MARCADOR
        for conteudo in ("isto não é json", json.dumps({"caminhos": ["docs/a.md"]}),
                         json.dumps({"head": self.head(), "caminhos": ["../fora.md", "codigo.py"]})):
            marcador.write_text(conteudo)
            self.assertEqual(self.cli("--recuperar")[0], 5)
            self.assertTrue(marcador.exists())

    def test_codigos_de_saida(self):
        self.assertEqual(self.cli("--bogus")[0], 3)
        self.assertEqual(self.cli("--aplicar", "--recuperar")[0], 3)
        with mock.patch.object(ds, "integracoes_recentes", side_effect=ds.Falha("simulada")):
            self.assertEqual(self.cli("--aplicar")[0], 4)
            self.assertEqual(self.cli("--dry-run")[0], 4)
        with mock.patch.object(ds, "integracoes_recentes", side_effect=RuntimeError("detalhe-interno")):
            code, out, _ = self.cli("--aplicar")
        self.assertEqual(code, 4)
        self.assertNotIn("detalhe-interno", out)
        self.assertIn("RuntimeError", out)

    def test_silencioso_devolve_sempre_0(self):
        code, out, err = self.cli("--aplicar", "--head-esperado", "deadbeef", "--silencioso")
        self.assertEqual((code, out), (0, ""))
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertIn("recusado", err)
        self.assertEqual(self.log()[-1]["codigo"], 3)
        self.assertEqual(self.cli("--aplicar", "--silencioso")[0], 0)

    def test_silencioso_com_argumentos_invalidos_regista_no_log(self):
        for args, modo in ((("--bogus", "--silencioso"), "dry-run"),
                           (("--aplicar", "--recuperar", "--silencioso"), "aplicar")):
            code, out, err = self.cli(*args)
            self.assertEqual((code, out), (0, ""))
            self.assertIn("recusado", err)
            ultimo = self.log()[-1]
            self.assertEqual((ultimo["codigo"], ultimo["erro"], ultimo["modo"]), (3, "argumentos", modo))
        self.assertEqual((len(self.log()), self.head()), (2, self.snap))
        with mock.patch.object(ds, "__file__", str(self.repo / "docs_sync.py")), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(ds.main(["--repo", "--silencioso"]), 0)  # --repo sem valor: log no repo por omissão
        self.assertEqual((len(self.log()), self.log()[-1]["erro"]), (3, "argumentos"))

    def test_trinco_exclusivo(self):
        with ds._trinco(self.comum):
            with self.assertRaises(ds.Recusa), ds._trinco(self.comum):
                pass
            self.assertEqual(self.cli("--aplicar")[0], 3)
        with ds._trinco(self.comum):
            pass

    def test_nunca_push_fetch_merge_rebase(self):
        visto: list[list[str]] = []
        original = ds._correr

        def espia(argv, cwd):
            visto.append(argv)
            return original(argv, cwd)

        with mock.patch.object(ds, "_correr", espia):
            for args in (("--dry-run",), ("--aplicar",), ("--aplicar",)):
                self.assertEqual(self.cli(*args)[0], 0)
            self.publicar({"docs/a.md": "# A\nv3\n"}, ["docs/a.md", "docs/b.md"])
            self.falha_a_meio()
            self.assertEqual(self.cli("--recuperar")[0], 0)
        subs = {a[a.index("--no-optional-locks") + 1] for a in visto}
        self.assertGreater(len(visto), 20)
        self.assertLessEqual(subs, ds.SUBCOMANDOS)
        self.assertFalse(subs & FORA)
        self.assertFalse(FORA & ds.SUBCOMANDOS)
        self.assertTrue(all(any(x.startswith("core.hooksPath=") for x in a) for a in visto))
        with self.assertRaises(ds.Falha):
            ds._git(self.repo, "push", "origin")
        self.assertTrue(all(a[0] == "git" for a in visto))

if __name__ == "__main__":
    unittest.main()
