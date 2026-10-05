"""Testes do subconjunto.py (mra-email-evals). Sem rede nem chaves: só a
triagem do eval.py, sobre as lojas fictícias do repositório, e entradas
adversariais em pastas temporárias.

    python -m unittest discover -s .agents/skills/mra-email-evals/scripts
"""
from __future__ import annotations

import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import subconjunto as s  # noqa: E402

RAIZ = s.RAIZ


def casos(loja: str) -> list[dict]:
    return json.loads((RAIZ / "lojas" / loja / "casos.json").read_text(encoding="utf-8"))


def correr(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        codigo = s.main(list(args))
    return codigo, out.getvalue(), err.getvalue()


class Temp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mra-evals-teste-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class Filtros(unittest.TestCase):
    CASOS = [
        {"id": "a", "expect": "escalar", "expect_categoria": "ACAO_SOBRE_ENCOMENDA"},
        {"id": "b", "expect": "rascunhar", "compromissos": "x"},
        {"id": "c", "expect": "saltar", "imagens": ["f.png"]},
        {"id": "d", "expect": "escalar", "imagens": []},
    ]

    def test_sem_filtros_e_tudo(self):
        self.assertEqual(len(s.filtrar(self.CASOS)), 4)

    def test_e_entre_filtros_ou_dentro(self):
        ids = lambda r: [c["id"] for c in r]  # noqa: E731
        self.assertEqual(ids(s.filtrar(self.CASOS, expect=["escalar", "saltar"])), ["a", "c", "d"])
        self.assertEqual(ids(s.filtrar(self.CASOS, expect=["escalar"], categorias=["ACAO_SOBRE_ENCOMENDA"])), ["a"])
        self.assertEqual(ids(s.filtrar(self.CASOS, com_campo=["compromissos", "imagens"])), ["b", "c"])
        self.assertEqual(ids(s.filtrar(self.CASOS, ids={"b", "d"})), ["b", "d"])


class NomesDeFixture(unittest.TestCase):
    def test_recusados(self):
        for nome in ("../x.png", "a/../../x.png", "a/../b.png", "/etc/passwd", "C:\\x.png", "C:/x.png",
                     "\\\\servidor\\x.png", "a\\b.png", "", ".", "./a.png", "a//b.png", ".oculto",
                     None, 3, ["a.png"]):
            with self.subTest(nome=nome), self.assertRaises(s.Recusa):
                s.fixture_relativa(nome)

    def test_aceites(self):
        self.assertEqual(s.fixture_relativa("rachadura-visivel.png").as_posix(), "rachadura-visivel.png")
        self.assertEqual(s.fixture_relativa("sub/a_b.1.png").as_posix(), "sub/a_b.1.png")


class OrigemDasFixtures(Temp):
    def setUp(self):
        super().setUp()
        self.fx = self.tmp / "banco" / "fixtures"
        (self.fx / "sub").mkdir(parents=True)
        (self.fx / "ok.png").write_bytes(b"png")
        (self.fx / "sub" / "ok.png").write_bytes(b"png2")
        self.fora = self.tmp / "segredo.txt"
        self.fora.write_text("x")

    def validar(self, *imagens):
        return s.validar_fixtures([{"id": "c", "imagens": list(imagens)}], self.fx)

    def test_nome_normal_e_aninhado(self):
        r = self.validar("ok.png", "sub/ok.png")
        self.assertEqual({p.as_posix() for p in r}, {"ok.png", "sub/ok.png"})

    def test_traversal_e_absoluto(self):
        for nome in ("../segredo.txt", "sub/../../segredo.txt", str(self.fora)):
            with self.subTest(nome=nome), self.assertRaises(s.Recusa):
                self.validar(nome)

    def test_inexistente_e_pasta(self):
        with self.assertRaises(s.Recusa):
            self.validar("nao.png")
        with self.assertRaises(s.Recusa):
            self.validar("sub")

    def test_symlink_de_ficheiro_para_fora(self):
        os.symlink(self.fora, self.fx / "link.png")
        with self.assertRaises(s.Recusa):
            self.validar("link.png")

    def test_symlink_de_pasta_intermedia(self):
        os.symlink(self.tmp, self.fx / "atalho", target_is_directory=True)
        with self.assertRaises(s.Recusa):
            self.validar("atalho/segredo.txt")

    def test_pasta_de_fixtures_symlink(self):
        ligada = self.tmp / "banco2"
        ligada.mkdir()
        os.symlink(self.fx, ligada / "fixtures", target_is_directory=True)
        with self.assertRaises(s.Recusa):
            s.validar_fixtures([{"id": "c", "imagens": ["ok.png"]}], ligada / "fixtures")

    def test_imagens_que_nao_sao_lista(self):
        with self.assertRaises(s.Recusa):
            s.validar_fixtures([{"id": "c", "imagens": "ok.png"}], self.fx)


class PastaDeSaida(Temp):
    def test_nova_fora_do_repo_e_criada(self):
        p = s.pasta_de_saida(self.tmp / "nova", "prova")
        self.assertTrue(p.is_dir())

    def test_existente_e_recusada(self):
        (self.tmp / "existe").mkdir()
        (self.tmp / "ficheiro").write_text("x")
        for alvo in (self.tmp / "existe", self.tmp / "ficheiro", self.tmp):
            with self.subTest(alvo=alvo), self.assertRaises(s.Recusa):
                s.pasta_de_saida(alvo, "prova")

    def test_symlink_existente_e_recusado(self):
        os.symlink(self.tmp / "alvo-inexistente", self.tmp / "ligacao", target_is_directory=True)
        with self.assertRaises(s.Recusa):
            s.pasta_de_saida(self.tmp / "ligacao", "prova")

    def test_dentro_do_repo_ou_pai_inexistente(self):
        for alvo in (RAIZ / "lojas" / "prova" / "sub-teste", self.tmp / "nao" / "existe"):
            with self.subTest(alvo=alvo), self.assertRaises(s.Recusa):
                s.pasta_de_saida(alvo, "prova")
        self.assertFalse((RAIZ / "lojas" / "prova" / "sub-teste").exists())

    def test_gravar_nunca_substitui(self):
        d = s.pasta_de_saida(self.tmp / "nova", "prova")
        (d / "casos.json").write_text("[]")
        with self.assertRaises(s.Recusa):
            s.gravar([{"id": "a"}], {}, d)
        self.assertEqual((d / "casos.json").read_text(), "[]")


class BancoDaLoja(Temp):
    def test_contrato(self):
        loja = RAIZ / "lojas" / "prova"
        externo = self.tmp / "real.json"
        self.assertEqual(s.origem_do_banco(None, loja, False)[1], "loja")
        self.assertEqual(s.origem_do_banco(loja / "casos.json", loja, False)[1], "loja")
        self.assertEqual(s.origem_do_banco(externo, loja, True)[1], "externo")
        for args in ((externo, loja, False),                               # externo sem confirmação
                     (RAIZ / "lojas" / "exemplo" / "casos.json", loja, True),  # banco de outra loja
                     (loja / "casos.json", loja, True),                   # «externo» que é da loja
                     (None, loja, True)):                                 # flag sem --casos
            with self.subTest(args=args), self.assertRaises(s.Recusa):
                s.origem_do_banco(*args)

    def test_banco_externo_ponta_a_ponta(self):
        externo = self.tmp / "banco" / "real.json"
        externo.parent.mkdir()
        shutil.copyfile(RAIZ / "lojas" / "prova" / "casos.json", externo)
        codigo, _, err = correr("--loja", "prova", "--casos", str(externo), "--saida", str(self.tmp / "s1"))
        self.assertEqual(codigo, 2)
        self.assertIn("--banco-externo", err)
        codigo, out, _ = correr("--loja", "prova", "--casos", str(externo), "--banco-externo",
                                "--saida", str(self.tmp / "s2"), "--json")
        self.assertEqual(codigo, 0, out)
        self.assertEqual(json.loads(out)["banco"]["origem"], "casos_externos")

    def test_loja_dir_absoluto_traversal_ou_sem_loja(self):
        for extra in (["--loja-dir", str(RAIZ / "lojas" / "prova")], ["--loja-dir", "lojas/../lojas/prova"],
                      ["--loja-dir", "docs"], ["--loja-dir", "lojas"]):
            with self.subTest(extra=extra):
                self.assertEqual(correr("--loja", "prova", *extra)[0], 2)


class LojaDir(unittest.TestCase):
    """H3: o LOJA_DIR é relativo, sem unidade de nenhuma forma."""

    def test_recusados(self):
        for texto in ("C:foo", "c:foo", "C:\\foo", "C:/foo", "C:", "\\\\srv\\partilha\\x", "//srv/partilha/x",
                      "/abs/lojas/prova", "\\lojas\\prova", "lojas\\prova", "lojas/../exemplo", "lojas/./prova",
                      "../lojas/prova", "lojas//prova", "lojas/prova:stream", "", "/", None):
            with self.subTest(texto=texto), self.assertRaises(s.Recusa):
                s.loja_relativa(texto)

    def test_aceites_e_normalizados(self):
        self.assertEqual(s.loja_relativa("lojas/prova"), "lojas/prova")
        self.assertEqual(s.loja_relativa("lojas/prova/"), "lojas/prova")

    def test_containment_resolvido_em_lojas(self):
        tmp = Path(tempfile.mkdtemp(prefix="mra-lojadir-"))
        try:
            raiz = tmp / "repo"
            (raiz / "lojas" / "a").mkdir(parents=True)
            (raiz / "lojas" / "a" / "loja.toml").write_text('[loja]\nid = "a-id"\n', encoding="utf-8")
            fora = tmp / "fora"
            fora.mkdir()
            (fora / "loja.toml").write_text("[loja]\n", encoding="utf-8")
            os.symlink(fora, raiz / "lojas" / "ligada", target_is_directory=True)
            (raiz / "lojas" / "partida").mkdir()
            (raiz / "lojas" / "partida" / "loja.toml").write_text("isto não é toml = = =", encoding="utf-8")
            with mock.patch.object(s, "RAIZ", raiz):
                self.assertEqual(s.identidade_da_loja("lojas/a")[1], "a-id")
                for rel in ("lojas/ligada", "lojas/partida", "lojas/nao-existe", "lojas"):
                    with self.subTest(rel=rel), self.assertRaises(s.Recusa):
                        s.identidade_da_loja(rel)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class IdentidadeDaLoja(Temp):
    """M2: --loja e --loja-dir nunca se contradizem em silêncio."""

    def json(self, *args: str) -> tuple[int, dict | None]:
        codigo, out, _ = correr(*args, "--ids", "corpo-vazio", "--saida", str(self.tmp / "s"), "--json")
        shutil.rmtree(self.tmp / "s", ignore_errors=True)
        return codigo, (json.loads(out) if codigo != 2 else None)

    def test_coerentes(self):
        for args in (("--loja", "prova", "--loja-dir", "lojas/prova"),
                     ("--loja", "prova-ceramica", "--loja-dir", "lojas/prova"),  # id canónico
                     ("--loja-dir", "lojas/prova/"),                              # normalização
                     ("--loja", "prova")):
            with self.subTest(args=args):
                codigo, r = self.json(*args)
                self.assertEqual(codigo, 0)
                self.assertEqual(r["loja"], {"id": "prova-ceramica", "pasta": "lojas/prova"})

    def test_molde_sem_id_usa_o_nome_da_pasta(self):
        codigo, r = self.json("--loja-dir", "lojas/exemplo")
        self.assertEqual(codigo, 0)
        self.assertEqual(r["loja"]["id"], "exemplo")

    def test_divergentes_ou_nenhum(self):
        for args in (("--loja", "prova", "--loja-dir", "lojas/exemplo"),
                     ("--loja", "exemplo", "--loja-dir", "lojas/prova"),
                     ("--loja", "outra", "--loja-dir", "lojas/prova"),
                     ()):
            with self.subTest(args=args):
                self.assertEqual(self.json(*args)[0], 2)


class LeituraDaTriagem(unittest.TestCase):
    IDS = ["a", "b", "c"]

    def saida(self, linhas_casos, corretos, adiados=None, perdidos=0):
        l = ["", "3 caso(s) · só triagem · x.json · caixa m@x", ""] + linhas_casos + ["", corretos]
        if adiados:
            l.append(f"{adiados} casos passaram a triagem (não avaliados nesta etapa)")
        l.append("CLIENTES PERDIDOS:      1  ->  a" if perdidos else "clientes perdidos:      0")
        return "\n".join(l) + "\n"

    def test_verde(self):
        out = self.saida(["PASS  a    esperado=saltar", "PASS  b    x", "----  c    x"], "2/2 casos corretos", 1)
        r = s.ler_triagem(out, 0, self.IDS)
        self.assertEqual(r["estado"], "verde", r["erro_de_execucao"])
        self.assertEqual(r["ao_modelo"], ["c"])

    def test_reprovada_com_codigo_1(self):
        out = self.saida(["FALHA  a  x", "PASS  b  x", "----  c  x"], "1/2 casos corretos", 1)
        self.assertEqual(s.ler_triagem(out, 1, self.IDS)["estado"], "reprovada")

    def erro(self, linhas, corretos, adiados=None):
        r = s.ler_triagem(self.saida(linhas, corretos, adiados), 1, self.IDS)
        self.assertEqual(r["estado"], "erro_de_execucao")
        return r

    def test_erro_tecnico_nunca_e_reprovacao(self):
        """H2: um ERRO (sem veredito) deixa o conjunto sem veredito, mesmo com
        resumos coerentes e o código 1 que o eval.py dá."""
        r = self.erro(["ERRO  a  x", "PASS  b  x", "PASS  c  x"], "2/2 casos corretos")  # ERRO único, PASS + ERRO
        self.assertEqual(r["erro"], ["a"])
        self.assertIn("sem veredito técnico", r["erro_de_execucao"])
        r = self.erro(["ERRO  a  x", "FALHA  b  x", "----  c  x"], "0/1 casos corretos", 1)  # FAIL + ERRO
        self.assertEqual((r["erro"], r["falha"]), (["a"], ["b"]))
        r = self.erro(["ERRO  a  x", "ERRO  b  x", "ERRO  c  x"], "0/0 casos corretos")  # múltiplos ERRO
        self.assertEqual(r["erro"], ["a", "b", "c"])

    def test_erro_com_codigo_0_e_incoerente(self):
        out = self.saida(["ERRO  a  x", "PASS  b  x", "PASS  c  x"], "2/2 casos corretos")
        self.assertIn("código 0", s.ler_triagem(out, 0, self.IDS)["erro_de_execucao"])

    def test_erro_parcial(self):
        r = self.erro(["ERRO  a  x", "PASS  b  x"], "1/1 casos corretos")
        self.assertIn("sem resultado", r["erro_de_execucao"])

    def test_incoerencias_sao_erro_de_execucao(self):
        completo = ["PASS  a  x", "PASS  b  x", "----  c  x"]
        casos = {
            "caso em falta": (self.saida(completo[:2], "2/2 casos corretos"), 0),
            "duplicado": (self.saida(completo + ["PASS  a  x"], "3/3 casos corretos", 1), 0),
            "id a mais": (self.saida(completo + ["PASS  z  x"], "3/3 casos corretos", 1), 0),
            "código 0 com falha": (self.saida(["FALHA  a  x", "PASS  b  x", "----  c  x"], "1/2 casos corretos", 1), 0),
            "código 1 sem falha": (self.saida(completo, "2/2 casos corretos", 1), 1),
            "código 2": (self.saida(completo, "2/2 casos corretos", 1), 2),
            "sem resumo": ("\n".join(["3 caso(s) · só triagem · x", *completo]), 0),
            "resumo incoerente": (self.saida(completo, "3/3 casos corretos", 1), 0),
            "vazio": ("", 0),
        }
        for nome, (out, codigo) in casos.items():
            with self.subTest(nome):
                self.assertEqual(s.ler_triagem(out, codigo, self.IDS)["estado"], "erro_de_execucao")

    def test_falha_de_execucao_real_reprova(self):
        """Um eval.py que rebenta (LOJA_DIR inexistente) dá código 2, nunca verde."""
        tmp = Path(tempfile.mkdtemp(prefix="mra-evals-teste-"))
        try:
            f = tmp / "casos.json"
            f.write_text(json.dumps(casos("prova")[:1]), encoding="utf-8")
            r = s.triagem(f, "lojas/nao-existe", [casos("prova")[0]["id"]])
            self.assertEqual(r["estado"], "erro_de_execucao")
            self.assertNotEqual(r["codigo"], 0)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class FronteiraFisicaDasLojas(unittest.TestCase):
    """H3/M2: casos_da_loja só para lojas fisicamente em <repo>/lojas, sem
    aliases do sistema de ficheiros em lojas/, na loja, no loja.toml ou no
    banco. Num repositório temporário (RAIZ trocado), nunca no real."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mra-fronteira-"))
        self.raiz = self.tmp / "repo"
        self.lojas = self.raiz / "lojas"
        self.externo = self.tmp / "externo"
        for base in (self.lojas, self.externo):
            (base / "real").mkdir(parents=True)
            (base / "real" / "loja.toml").write_text('[loja]\nid = "real-id"\n', encoding="utf-8")
            (base / "real" / "casos.json").write_text("[]", encoding="utf-8")
        (self.lojas / "semid").mkdir()
        (self.lojas / "semid" / "loja.toml").write_text('[loja]\nnome = "x"\n', encoding="utf-8")
        self.patch = mock.patch.object(s, "RAIZ", self.raiz)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_lojas_normal_e_loja_normal(self):
        self.assertEqual(s.identidade_da_loja("lojas/real")[1], "real-id")       # [loja] id explícito
        pasta, ident = s.identidade_da_loja("lojas/semid")
        self.assertEqual(ident, "semid")                                         # nome lexical da pasta
        banco, tipo = s.origem_do_banco(None, pasta, False)
        self.assertEqual(tipo, "loja")

    def trocar_lojas_por_symlink(self):
        shutil.rmtree(self.lojas)
        os.symlink(self.externo, self.lojas, target_is_directory=True)

    def test_lojas_symlink_para_fora_e_recusado_sem_ler_nem_escrever(self):
        self.trocar_lojas_por_symlink()
        with self.assertRaises(s.Recusa):
            s.identidade_da_loja("lojas/real")
        saida = self.tmp / "saida"
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err), \
                mock.patch("tomllib.loads", side_effect=AssertionError("leu o loja.toml externo")):
            codigo = s.main(["--loja-dir", "lojas/real", "--saida", str(saida)])
        self.assertEqual(codigo, 2)
        self.assertIn("symlink", err.getvalue())
        self.assertFalse(saida.exists())
        self.assertEqual(sorted(x.name for x in (self.externo / "real").iterdir()), ["casos.json", "loja.toml"])

    @unittest.skipUnless(os.name == "nt", "junctions NTFS só existem em Windows")
    def test_lojas_junction_e_recusada(self):
        shutil.rmtree(self.lojas)
        subprocess.run(["cmd", "/c", "mklink", "/J", str(self.lojas), str(self.externo)],
                       check=True, capture_output=True)
        try:
            self.assertFalse(self.lojas.is_symlink())  # não é symlink: é uma junction
            self.assertTrue(s.e_ligacao(self.lojas))
            with self.assertRaises(s.Recusa):
                s.identidade_da_loja("lojas/real")
        finally:
            os.rmdir(self.lojas)  # remove a junction, não o alvo

    def test_alias_de_loja_e_recusado(self):
        """lojas/alias -> lojas/real: o runtime chamar-lhe-ia «alias», a resolução
        «real»; a V1 não aceita aliases."""
        os.symlink(self.lojas / "real", self.lojas / "alias", target_is_directory=True)
        os.symlink(self.externo / "real", self.lojas / "fora", target_is_directory=True)
        for rel in ("lojas/alias", "lojas/fora"):
            with self.subTest(rel=rel), self.assertRaises(s.Recusa):
                s.identidade_da_loja(rel)

    def test_loja_toml_e_banco_symlink_sao_recusados(self):
        ficha = self.lojas / "semid" / "loja.toml"
        ficha.unlink()
        os.symlink(self.externo / "real" / "loja.toml", ficha)
        with self.assertRaises(s.Recusa):
            s.identidade_da_loja("lojas/semid")
        pasta = self.lojas / "real"
        (pasta / "casos.json").unlink()
        os.symlink(self.externo / "real" / "casos.json", pasta / "casos.json")
        for casos in (None, pasta / "casos.json"):
            with self.subTest(casos=casos), self.assertRaises(s.Recusa):
                s.origem_do_banco(casos, pasta, False)

    def test_lojas_ausente_ou_ficheiro(self):
        shutil.rmtree(self.lojas)
        with self.assertRaises(s.Recusa):
            s.identidade_da_loja("lojas/real")
        self.lojas.write_text("x", encoding="utf-8")
        with self.assertRaises(s.Recusa):
            s.identidade_da_loja("lojas/real")

    def test_loja_dir_tem_de_comecar_em_lojas(self):
        for rel in ("outra/real", "lojas"):
            with self.subTest(rel=rel), self.assertRaises(s.Recusa):
                s.identidade_da_loja(rel)


class FimDeLinha(unittest.TestCase):
    """LOW: a validação é integral (fullmatch); um \\n final já não passa."""

    def test_loja_dir(self):
        for texto in ("lojas/prova\n", "\nlojas/prova", "lojas/prova\r", "lojas/prova\r\n", "lojas/pro\nva"):
            with self.subTest(texto=texto), self.assertRaises(s.Recusa):
                s.loja_relativa(texto)
        self.assertEqual(s.loja_relativa("lojas/prova"), "lojas/prova")

    def test_formatos(self):
        for rx, bom in ((s._SEGMENTO, "prova"), (s._LOJA, "prova"), (s._ID, "caso-1")):
            for sufixo in ("\n", "\r", "\r\n"):
                with self.subTest(rx=rx.pattern, sufixo=sufixo):
                    self.assertIsNone(rx.fullmatch(bom + sufixo))
                    self.assertIsNone(rx.fullmatch(sufixo + bom))
            self.assertIsNotNone(rx.fullmatch(bom))

    def test_loja_e_fixture_com_newline(self):
        self.assertEqual(correr("--loja", "prova\n")[0], 2)
        with self.assertRaises(s.Recusa):
            s.fixture_relativa("a.png\n")


class Comandos(unittest.TestCase):
    def test_argv_estruturado_e_humano_com_quoting(self):
        for caminho in ("/tmp/a b/casos.json", "/tmp/a&b;c/casos.json", "/tmp/a'b\"c/casos.json",
                        "/tmp/$(rm -rf x)/casos.json", "C:\\Users\\A B\\casos.json"):
            with self.subTest(caminho=caminho):
                c = s.comando(["python", "eval.py", "--casos", caminho], env={"LOJA_DIR": "lojas/a b"})
                self.assertEqual(c["argv"][-1], caminho)
                partes = shlex.split(c["humano"])
                self.assertEqual(partes[0], "LOJA_DIR=lojas/a b")
                self.assertEqual(partes[1:], c["argv"])


class Corrida(Temp):
    def run_(self, *args: str) -> tuple[int, str]:
        codigo, out, _ = correr(*args, "--saida", str(self.tmp / "sub"))
        return codigo, out

    def test_todos_os_casos_contam_o_mesmo_que_o_eval_direto(self):
        """As chamadas lógicas previstas são o que o eval.py --triagem diz
        sobre o banco inteiro: o script não reimplementa a triagem."""
        for loja in ("exemplo", "prova"):
            with self.subTest(loja=loja):
                shutil.rmtree(self.tmp / "sub", ignore_errors=True)
                codigo, saida = self.run_("--loja", loja, "--json")
                self.assertEqual(codigo, 0, saida)
                r = json.loads(saida)
                p = subprocess.run([sys.executable, "eval.py", "--triagem"], cwd=RAIZ,
                                   env={**os.environ, "LOJA_DIR": f"lojas/{loja}", "PYTHONIOENCODING": "utf-8"},
                                   capture_output=True, text=True, encoding="utf-8")
                direto = re.search(r"(\d+) casos passaram a triagem", p.stdout)
                self.assertEqual(r["chamadas_logicas_previstas"], int(direto[1]) if direto else 0)
                self.assertEqual(r["banco"]["origem"], "casos_da_loja")
                self.assertIn("retries", r["nota"])

    def test_subconjunto_copia_so_as_fixtures_citadas(self):
        codigo, saida = self.run_("--loja", "exemplo", "--com-campo", "imagens", "--json")
        self.assertEqual(codigo, 0, saida)
        citadas = {i for c in casos("exemplo") if c.get("imagens") for i in c["imagens"]}
        self.assertEqual({p.name for p in (self.tmp / "sub" / "fixtures").iterdir()}, citadas)
        self.assertEqual(json.loads(saida)["chamadas_logicas_previstas"], 1)

    def test_caso_de_triagem_nao_chega_ao_modelo(self):
        codigo, saida = self.run_("--loja", "prova", "--ids", "remetente-automatico", "--json")
        self.assertEqual(codigo, 0, saida)
        r = json.loads(saida)
        self.assertEqual(r["chamadas_logicas_previstas"], 0)
        self.assertEqual(r["triagem"]["pass"], ["remetente-automatico"])

    def test_nunca_imprime_o_conteudo_dos_emails(self):
        _, saida = self.run_("--loja", "exemplo")
        for c in casos("exemplo"):
            for frase in (c["email"].get("body", "")[:40], c["email"].get("subject", "")):
                if len(frase) >= 12:
                    self.assertNotIn(frase, saida)

    def test_ids_inexistentes_e_filtro_vazio_sao_erro_sem_escrever(self):
        self.assertEqual(self.run_("--loja", "prova", "--ids", "nao-existe")[0], 2)
        self.assertEqual(self.run_("--loja", "prova", "--categoria", "NENHUMA")[0], 2)
        self.assertFalse((self.tmp / "sub").exists())

    def test_saida_existente_nao_e_tocada(self):
        (self.tmp / "sub").mkdir()
        (self.tmp / "sub" / "meu.txt").write_text("meu")
        self.assertEqual(self.run_("--loja", "prova")[0], 2)
        self.assertEqual(sorted(p.name for p in (self.tmp / "sub").iterdir()), ["meu.txt"])


if __name__ == "__main__":
    unittest.main()
