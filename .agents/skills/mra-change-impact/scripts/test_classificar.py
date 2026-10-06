"""Testes do classificar.py (mra-change-impact).

Correm sem rede, contra o repositório real (regras, mapa do Nível 2, grafo de
imports e o próprio Dev Supervisor, importado só para leitura) e contra
repositórios Git temporários para a recolha do diff.

    python -m unittest discover -s .agents/skills/mra-change-impact/scripts
"""
from __future__ import annotations

import json
import os
import random
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import classificar as c  # noqa: E402

RAIZ = c.RAIZ_POR_OMISSAO
REGRAS = c.carregar_regras()
SUP = c.carregar_supervisor(RAIZ)
GRAFO = c.Grafo(RAIZ)


def classificar(*caminhos: str, diff: str | None = None, sup=SUP, regras=REGRAS) -> dict:
    return c.classificar(list(caminhos), RAIZ, regras, diff=diff, sup=sup, grafo=GRAFO)


def ids(r: dict) -> set[str]:
    return {ch["id"] for ch in r["checks"]["alvo"]}


def argvs(r: dict) -> list[list[str]]:
    return [ch["argv"] for ch in r["checks"]["alvo"]]


class Padroes(unittest.TestCase):
    def test_globs(self):
        casos = [
            ("docs/**", "docs/a/b.md", True),
            ("**/*.md", "README.md", True),
            ("**/*.md", "a/b/c.md", True),
            ("app/src/*.js", "app/src/x/y.js", False),
            ("lojas/*/prompt/**", "lojas/prova/prompt/voz.md", True),
            ("deploy/provisionador.*", "deploy/provisionador.timer", True),
            ("app/{src,scripts}/**", "app/scripts/x.mjs", True),
            ("AGENTS.md", "agents.md", True),  # casefold, como o Supervisor
        ]
        for padrao, caminho, esperado in casos:
            with self.subTest(padrao=padrao, caminho=caminho):
                self.assertEqual(bool(c.padrao_para_regex(padrao).match(caminho.casefold())), esperado)


class Discriminacao(unittest.TestCase):
    """O classificador separa trabalho simples de trabalho crítico."""

    def test_so_docs_e_low_sem_eval_nem_humano(self):
        r = classificar("docs/template/como-acrescentar-uma-loja.md")
        self.assertEqual(r["risco"], "low")
        self.assertFalse(r["humano"])
        self.assertEqual(r["eval"]["nivel"], "nenhuma")

    def test_website_visual_e_low_e_pede_a_skill_visual(self):
        r = classificar("website/styles.css")
        self.assertEqual(r["risco"], "low")
        self.assertIn("browser-visual-qa", r["skills"])
        self.assertIn("npm:website", ids(r))

    def test_backend_do_website_com_dados_pessoais_e_high(self):
        r = classificar("website/functions/api/lead.js")
        self.assertEqual(r["risco"], "high")
        self.assertIn("dados-pessoais", r["dominios"])

    def test_modelo_pede_eval_paga_obrigatoria_em_todas_as_lojas(self):
        r = classificar("nucleo/modelo.py")
        self.assertEqual(r["risco"], "high")
        self.assertEqual(r["eval"]["nivel"], "pago_obrigatorio")
        self.assertEqual(r["eval"]["lojas"], c.lojas_do_repo(RAIZ))
        self.assertIn("mra-email-evals", r["skills"])
        # a escada começa pela triagem grátis
        self.assertTrue({"eval-triagem:exemplo", "eval-triagem:prova"} <= ids(r))

    def test_kb_de_uma_loja_so_avalia_essa_loja(self):
        r = classificar("lojas/prova/knowledge/devolucoes.md")
        self.assertEqual(r["eval"]["nivel"], "pago_obrigatorio")
        self.assertEqual(r["eval"]["lojas"], ["prova"])
        self.assertNotIn("eval-triagem:exemplo", ids(r))
        self.assertNotEqual(r["risco"], "low")  # *.md de loja nunca fica low

    def test_molde_exemplo_e_high(self):
        r = classificar("lojas/exemplo/knowledge/faq.md")
        self.assertEqual(r["risco"], "high")
        self.assertIn("py:test_assistente", ids(r))

    def test_triagem_so_precisa_de_eval_gratis(self):
        r = classificar("nucleo/triagem.py")
        self.assertEqual(r["eval"]["nivel"], "triagem")
        self.assertFalse(any("pago" in ch["etiquetas"] for ch in r["checks"]["alvo"]))

    def test_passagem_diz_que_o_eval_nao_e_informativo(self):
        r = classificar("passagem.py")
        self.assertEqual(r["eval"]["nivel"], "nao_informativo")
        self.assertIn("py:test_assistente", ids(r))

    def test_shopify_e_high_com_pergunta_explicita(self):
        r = classificar("comercio/shopify.py")
        self.assertEqual(r["risco"], "high")
        self.assertIn("py:test_shopify", ids(r))
        perguntas = [e for e in r["eval"]["itens"] if e["nivel"] == "pago_condicional"]
        self.assertTrue(perguntas and all(e.get("pergunta") for e in perguntas))

    def test_autorizacao_e_critical_com_propriedades(self):
        r = classificar("app/src/autorizacao.js")
        self.assertEqual(r["risco"], "critical")
        self.assertIn("mra-control-plane-safety", r["skills"])
        self.assertIn("membership-fail-closed", r["propriedades"])
        node = [ch for ch in r["checks"]["alvo"] if ch["id"] == "node:app"]
        self.assertEqual(len(node), 1)  # um só `node --test` por pacote
        self.assertEqual(node[0]["argv"][:2], ["node", "--test"])
        self.assertIn("tests/autorizacao.test.js", node[0]["argv"])

    def test_migration_e_critical_e_humana(self):
        r = classificar("app/migrations/0007_nova.sql")
        self.assertEqual(r["risco"], "critical")
        self.assertTrue(r["humano"])
        self.assertIn("npm:app", ids(r))

    def test_subpacotes_trazem_as_suites_que_o_supervisor_nao_seleciona(self):
        r = classificar("nucleo/agente_http.py")
        self.assertIn("py:test_sincronizar", ids(r))
        self.assertIn("py:test_provisionador", ids(r))
        r = classificar("admissao/campos.py")
        self.assertTrue({"py:test_projecao_app", "py:test_onboarding", "py:test_ativacao"} <= ids(r))

    def test_literal_de_caminho_traz_o_teste_que_le_o_ficheiro(self):
        r = classificar("app/content/campos.json")
        self.assertIn("py:test_projecao_app", ids(r))
        # o app lê a pasta inteira (ajuda.test.js): a regra pede o npm test do
        # app, que absorve o `node --test tests/campos.test.js` do literal
        self.assertIn("npm:app", ids(r))
        self.assertNotIn("node:app", ids(r))
        r = classificar("admissao/projecao_app.py")
        self.assertIn("py:test_projecao_app", ids(r))

    def test_uri_sqlite_segue_o_descoberta_que_o_usa(self):
        # está em nucleo/, mas o único consumidor é o descoberta/ e a base
        # abre-se só para leitura: não herda o risco do runtime de email
        r = classificar("nucleo/uri_sqlite.py")
        self.assertEqual(r["nao_classificados"], [])
        self.assertEqual(r["risco"], "medium")
        self.assertFalse(r["humano"])
        self.assertEqual(r["dominios"], ["knowledge-discovery"])
        self.assertIn("Knowledge Discovery", r["contexto"])
        self.assertEqual(r["eval"]["nivel"], "nenhuma")
        # os testes das pastas com `#` e `%` chegam pelo grafo de imports
        self.assertIn("py:test_descoberta", ids(r))

    def test_desconhecido_sobe_para_medium_e_pede_revisao(self):
        r = classificar("pasta-nova/coisa.xyz")
        self.assertEqual(r["nao_classificados"], ["pasta-nova/coisa.xyz"])
        self.assertEqual(r["risco"], "medium")
        self.assertTrue(any(m.startswith("nao_classificado") for m in r["motivos"]))

    def test_segredo_e_critical(self):
        r = classificar(".env")
        self.assertEqual(r["risco"], "critical")
        self.assertTrue(r["humano"])

    def test_teste_alterado_corre_a_si_proprio(self):
        r = classificar("test_lacunas.py")
        self.assertIn("py:test_lacunas", ids(r))

    def test_checks_do_mais_barato_ao_mais_caro(self):
        r = classificar("nucleo/agente_http.py", "nucleo/triagem.py")
        tempos = [ch["tempo_s"] for ch in r["checks"]["alvo"] if "pago" not in ch["etiquetas"]]
        self.assertEqual(tempos, sorted(tempos))

    def test_nem_tudo_e_high(self):
        """Em todos os ficheiros versionados, há de tudo: o classificador
        discrimina, não sobe tudo."""
        riscos = {}
        for f in c._ficheiros(RAIZ):
            r = c.classificar([f], RAIZ, REGRAS, sup=SUP, grafo=GRAFO)
            riscos[r["risco"]] = riscos.get(r["risco"], 0) + 1
        self.assertTrue(set(riscos) == set(c.RISCOS), riscos)
        self.assertGreater(riscos["low"] + riscos["medium"], riscos["high"] + riscos["critical"] // 2)


class Agregacao(unittest.TestCase):
    def test_a_ordem_das_regras_nao_muda_o_resultado(self):
        amostra = ["lojas/exemplo/knowledge/faq.md", "app/src/worker.js", "docs/README.md",
                   "nucleo/prompt.py", "website/styles.css", "sincronizar.py", "pasta/x.bin",
                   "lojas/prova/loja.toml", "tools/dev_supervisor.py", "comercio/shopify.py"]
        esperado = json.dumps(classificar(*amostra), sort_keys=True)
        rnd = random.Random(1234)
        for _ in range(5):
            baralhadas = REGRAS[:]
            rnd.shuffle(baralhadas)
            r = c.classificar(amostra, RAIZ, baralhadas, sup=SUP, grafo=GRAFO)
            self.assertEqual(json.dumps(r, sort_keys=True), esperado)

    def test_um_caminho_soma_todas_as_regras(self):
        # casa com «**/*.md» (low), «lojas/**» (medium) e «lojas/*/knowledge/**»
        r = classificar("lojas/prova/knowledge/devolucoes.md")
        self.assertTrue({"docs", "loja", "kb"} <= set(r["dominios"]))
        self.assertEqual(r["risco"], "medium")

    def test_risco_e_o_maximo_de_varios_caminhos(self):
        r = classificar("docs/README.md", "app/src/identity.js")
        self.assertEqual(r["risco"], "critical")


class Supervisor(unittest.TestCase):
    """O contrato com o Dev Supervisor (import read-only)."""

    def test_o_import_respeita_o_contrato(self):
        self.assertIsNotNone(SUP, "tools/dev_supervisor.py deixou de importar ou mudou de símbolos")

    def test_porta_e_a_selecao_real_do_supervisor(self):
        from types import SimpleNamespace
        for caminhos in (["website/styles.css"], ["sincronizar.py"], ["tools/dev_supervisor.py"],
                         ["app/ui/src/App.tsx"], ["docs/README.md"]):
            ctx = SimpleNamespace(suites=SUP.suites_do_repositorio("python"),
                                  cfg=SimpleNamespace(suites=None), raiz=RAIZ)
            esperado = [s.nome for s in SUP.selecionar_suites(ctx, caminhos)]
            r = classificar(*caminhos)
            self.assertEqual([s["nome"] for s in r["checks"]["porta"]], esperado)

    def test_alvo_cobre_as_suites_condicionais_do_supervisor(self):
        """O que o Supervisor só corre por gatilho ou por módulo também aparece
        nos checks dirigidos (alvo ∪ porta ⊇ seleção, sem depender da porta)."""
        equivalentes = {"website": {"npm:website", "node:website"}, "app-ui": {"npm:app-ui"},
                        "dev-supervisor": {"supervisor"}}
        for caminhos in (["website/styles.css"], ["website/services/leads.js"], ["sincronizar.py"],
                         ["provisionador.py"], ["tools/dev_supervisor.py"], ["app/ui/src/App.tsx"],
                         ["lacunas.py"], ["test_onboarding.py"]):
            r = classificar(*caminhos)
            for s in r["checks"]["porta"]:
                if s["nome"] in ("python", "eval-exemplo", "eval-prova", "app"):
                    continue  # sempre ligadas: a porta corre-as de qualquer forma
                aceites = equivalentes.get(s["nome"], {f"py:{s['nome']}"})
                with self.subTest(caminhos=caminhos, suite=s["nome"]):
                    self.assertTrue(aceites & ids(r), f"{s['nome']} em falta no alvo")

    def test_todo_o_caminho_sensivel_e_high_e_humano(self):
        amostra = list(SUP.CAMINHOS_SENSIVEIS) + [p + "x.md" for p in SUP.PASTAS_SENSIVEIS] \
            + ["app/migrations/0009.sql", "app/package.json"]
        for caminho in amostra:
            with self.subTest(caminho=caminho):
                r = classificar(caminho)
                self.assertIn(r["risco"], ("high", "critical"))
                self.assertTrue(r["humano"])

    def test_supervisor_que_rebenta_em_uso_falha_fechado(self):
        class Partido:
            def caminhos_sensiveis(self, ficheiros):
                raise RuntimeError("interno mudou")
        r = classificar("docs/README.md", sup=Partido())
        self.assertEqual(r["risco"], "high")
        self.assertTrue(r["humano"])
        self.assertIsNone(r["checks"]["porta"])
        self.assertTrue(any("falhou em uso" in m for m in r["motivos"]))

    def test_sem_supervisor_falha_fechado(self):
        r = classificar("docs/README.md", sup=None)
        self.assertEqual(r["risco"], "high")
        self.assertTrue(r["humano"])
        self.assertIsNone(r["checks"]["porta"])
        self.assertTrue(any(m.startswith("governanca_desconhecida") for m in r["motivos"]))


class ContratoDoSupervisor(unittest.TestCase):
    """O import do Supervisor é validado antes de se confiar nele."""

    BOM = """
import re
from dataclasses import dataclass, field
CI_PYTHON = ("test_a",)
CAMINHOS_SENSIVEIS = ("AGENTS.md",)
PASTAS_SENSIVEIS = ("tools/",)
@dataclass
class Suite:
    nome: str
    argv: list
    pasta: str = "."
    env: dict = field(default_factory=dict)
    gatilho: str | None = None
def suites_do_repositorio(python):
    return [Suite("python", [python, "-m", "unittest", "test_a"])]
def selecionar_suites(ctx, ficheiros):
    return [s for s in ctx.suites if s.gatilho is None]
def caminhos_sensiveis(ficheiros):
    return [f for f in ficheiros if f in CAMINHOS_SENSIVEIS]
def caminho_sensivel(caminho):
    return caminho == ".env"
def testes_retirados(diff):
    return []
"""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mra-sup-"))
        (self.tmp / "tools").mkdir()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def com(self, codigo: str):
        (self.tmp / "tools" / "dev_supervisor.py").write_text(codigo, encoding="utf-8")
        c._SUPERVISOR.pop(self.tmp.resolve(), None)
        return c.supervisor(self.tmp)

    def test_o_real_cumpre_o_contrato(self):
        mod, motivo = c.supervisor(RAIZ)
        self.assertIsNotNone(mod, motivo)

    def test_falso_conforme_passa(self):
        mod, motivo = self.com(self.BOM)
        self.assertIsNotNone(mod, motivo)

    def test_desvios_falham_fechado_com_motivo(self):
        casos = {
            "função em falta": self.BOM.replace("def testes_retirados(diff):", "def outra(diff):"),
            "parâmetro renomeado": self.BOM.replace("def selecionar_suites(ctx, ficheiros):",
                                                    "def selecionar_suites(contexto, ficheiros):"),
            "constante em falta": self.BOM.replace('PASTAS_SENSIVEIS = ("tools/",)', ""),
            "semântica mudada": self.BOM.replace('return caminho == ".env"', "return False"),
            "suite fora do formato": self.BOM.replace('[python, "-m", "unittest", "test_a"]', '"python"'),
            "import rebenta": self.BOM + "\nraise RuntimeError('boom')\n",
            "sintaxe": "def (:\n",
        }
        for nome, codigo in casos.items():
            with self.subTest(nome):
                mod, motivo = self.com(codigo)
                self.assertIsNone(mod)
                self.assertTrue(motivo)

    def test_ficheiro_em_falta(self):
        mod, motivo = c.supervisor(self.tmp)
        self.assertIsNone(mod)
        self.assertIn("não existe", motivo)

    def test_contrato_quebrado_chega_ao_resultado(self):
        mod, motivo = self.com(self.BOM.replace('return caminho == ".env"', "return False"))
        r = c.classificar(["docs/README.md"], RAIZ, REGRAS, sup=mod, motivo_sup=motivo, grafo=GRAFO)
        self.assertEqual(r["risco"], "high")
        self.assertTrue(any("contrato quebrado" in m for m in r["motivos"]))


class ComandosEstruturados(unittest.TestCase):
    def test_todo_o_check_tem_argv_e_humano_coerentes(self):
        r = classificar("nucleo/modelo.py", "app/src/autorizacao.js", "website/styles.css", "tools/x.py")
        for ch in r["checks"]["alvo"] + r["checks"]["porta"]:
            with self.subTest(ch=ch.get("id", ch.get("nome"))):
                self.assertIsInstance(ch["argv"], list)
                partes = shlex.split(ch["humano"])
                env = [f"{k}={v}" for k, v in ch.get("env", {}).items()]
                self.assertEqual(partes, env + ch["argv"])

    def test_nomes_com_caracteres_de_shell(self):
        for nome in ("a b.test.js", "a&b.test.js", "a;b.test.js", "a'b.test.js", 'a"b.test.js', "a$(x).test.js"):
            with self.subTest(nome=nome):
                ch = c.check_de_teste(f"app/tests/{nome}")
                self.assertEqual(ch["argv"], ["node", "--test", f"tests/{nome}"])
                self.assertEqual(shlex.split(ch["humano"]), ch["argv"])

    def test_nomes_que_nao_sao_modulos_ou_lojas_sao_recusados(self):
        for mau in ("test_a b.py", "test_a;rm.py", "teste.py"):
            with self.subTest(mau=mau), self.assertRaises(ValueError):
                c.check_de_teste(mau)
        for loja in ("a b", "../x", "A;B"):
            with self.subTest(loja=loja), self.assertRaises(ValueError):
                c.check_nomeado(f"eval-triagem:{loja}")


class Fontes(unittest.TestCase):
    """As referências da tabela de regras existem no repositório."""

    def test_rotulos_de_contexto_existem_no_mapa(self):
        mapa = c.mapa_do_nivel2(RAIZ)
        for r in REGRAS:
            for rotulo in r.get("contexto", []):
                with self.subTest(rotulo=rotulo):
                    self.assertIn(rotulo, mapa)

    def test_fontes_do_mapa_usadas_existem(self):
        mapa = c.mapa_do_nivel2(RAIZ)
        usados = {rotulo for r in REGRAS for rotulo in r.get("contexto", [])}
        for rotulo in sorted(usados):
            for f in mapa.get(rotulo, []):
                with self.subTest(rotulo=rotulo, fonte=f):
                    self.assertTrue((RAIZ / f).exists(), f)

    def test_skills_referidas_existem(self):
        for r in REGRAS:
            for s in r.get("skills", []):
                with self.subTest(skill=s):
                    self.assertTrue((RAIZ / ".agents" / "skills" / s / "SKILL.md").is_file())

    def test_checks_referidos_sao_conhecidos(self):
        for r in REGRAS:
            for id_ in r.get("checks", []):
                with self.subTest(check=id_):
                    ch = c.check_nomeado(id_)
                    if id_.startswith("teste:"):
                        self.assertTrue((RAIZ / id_.split(":", 1)[1]).is_file())
                    self.assertTrue(ch["argv"])

    def test_todos_os_ficheiros_versionados_tem_regra(self):
        sem = [f for f in c._ficheiros(RAIZ) if not c.regras_que_casam(REGRAS, f)]
        self.assertEqual(sem, [])


class Oraculo(unittest.TestCase):
    def test_expect_alterado_e_testes_retirados(self):
        diff = "\n".join([
            "diff --git a/lojas/prova/casos.json b/lojas/prova/casos.json",
            "--- a/lojas/prova/casos.json",
            "+++ b/lojas/prova/casos.json",
            "@@ -1,1 +1,1 @@",
            '-    "expect": "escalar",',
            '+    "expect": "rascunhar",',
            "diff --git a/test_lacunas.py b/test_lacunas.py",
            "--- a/test_lacunas.py",
            "+++ b/test_lacunas.py",
            "@@ -1,2 +0,0 @@",
            "-    def test_algo(self):",
            "-        pass",
        ])
        r = classificar("lojas/prova/casos.json", "test_lacunas.py", diff=diff)
        self.assertEqual(r["risco"], "high")
        self.assertTrue(any("expect" in m for m in r["oraculo_alterado"]))
        self.assertTrue(any("tira testes" in m for m in r["oraculo_alterado"]))

    def test_diff_ilegivel_falha_fechado_com_humano(self):
        """M1: o testes_retirados do Supervisor rebenta num patch fora do
        formato; o resultado fica em governanca_desconhecida, high e HUMAN."""
        diff = "\n".join(["diff --git a/x.py b/x.py", "@@ -1,5 +1,5 @@", "-a", ""])
        r = classificar("test_lacunas.py", diff=diff)
        self.assertEqual(r["risco"], "high")
        self.assertTrue(r["humano"])
        self.assertIsNone(r["checks"]["porta"])
        self.assertTrue(any(m.startswith("governanca_desconhecida") and "falhou em uso" in m
                            for m in r["motivos"]))
        self.assertTrue(any("por verificar" in m for m in r["oraculo_alterado"]))

    def test_testes_retirados_falso_que_rebenta(self):
        class Falso:
            def __getattr__(self, nome):
                return getattr(SUP, nome)

            def testes_retirados(self, diff):
                raise RuntimeError("API mudou")
        r = classificar("docs/README.md", diff="", sup=Falso())
        self.assertEqual((r["risco"], r["humano"], r["checks"]["porta"]), ("high", True, None))
        self.assertTrue(any(m.startswith("governanca_desconhecida") for m in r["motivos"]))

    def test_caminho_sensivel_so_aceita_bool_real(self):
        """M1: um retorno não booleano nunca é lido como «não sensível»."""
        class Falso:
            def __init__(self, valor):
                self.valor = valor

            def __getattr__(self, nome):
                return getattr(SUP, nome)

            def caminho_sensivel(self, caminho):
                return self.valor
        for valor, aceite in ((True, True), (False, True), ("false", False), ("true", False), (0, False),
                              (1, False), (None, False), (object(), False)):
            with self.subTest(valor=valor):
                r = classificar("docs/README.md", sup=Falso(valor))
                governanca = any(m.startswith("governanca_desconhecida") for m in r["motivos"])
                if aceite:
                    self.assertFalse(governanca)
                    self.assertIsNotNone(r["checks"]["porta"])
                    self.assertEqual(r["risco"], "critical" if valor else "low")
                else:
                    self.assertTrue(governanca)
                    self.assertEqual((r["risco"], r["humano"], r["checks"]["porta"]), ("high", True, None))
                    self.assertTrue(any("não bool" in m for m in r["motivos"]))

    def test_suites_da_porta_fora_do_formato(self):
        class Falso:
            def __getattr__(self, nome):
                return getattr(SUP, nome)

            def selecionar_suites(self, ctx, ficheiros):
                return [SimpleNamespace(nome="x", argv="python -m unittest", pasta=".", env={})]
        r = classificar("docs/README.md", sup=Falso())
        self.assertEqual((r["risco"], r["humano"], r["checks"]["porta"]), ("high", True, None))
        self.assertTrue(any("suite fora do formato" in m for m in r["motivos"]))

    def test_valores_fora_do_contrato_em_uso(self):
        class Falso:
            def __init__(self, campo, valor):
                self.campo, self.valor = campo, valor

            def __getattr__(self, nome):
                return getattr(SUP, nome)

            def caminhos_sensiveis(self, ficheiros):
                return self.valor if self.campo == "sensiveis" else SUP.caminhos_sensiveis(ficheiros)

            def testes_retirados(self, diff):
                return self.valor if self.campo == "retirados" else SUP.testes_retirados(diff)
        for campo, valor in (("sensiveis", ["outro.py"]), ("sensiveis", None), ("sensiveis", [1]),
                             ("retirados", "texto"), ("retirados", [1])):
            with self.subTest(campo=campo, valor=valor):
                r = classificar("docs/README.md", diff="", sup=Falso(campo, valor))
                self.assertEqual((r["risco"], r["humano"]), ("high", True))
                self.assertTrue(any(m.startswith("governanca_desconhecida") for m in r["motivos"]))

    def test_sem_diff_nao_avalia(self):
        self.assertIsNone(classificar("lojas/prova/casos.json")["oraculo_alterado"])


class Recolha(unittest.TestCase):
    """--base: diff contra o merge-base, renames nos dois lados, não versionados."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        self.git = lambda *a: subprocess.run(["git", *a], cwd=self.repo, check=True,
                                             capture_output=True, env=env)
        self.git("init", "-q", "-b", "main")
        self.git("config", "core.autocrlf", "false")
        (self.repo / "a.py").write_text("x = 1\n" * 20)
        (self.repo / "b.py").write_text("y = 2\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "base")

    def tearDown(self):
        self.tmp.cleanup()

    def test_rename_apagado_e_novo(self):
        self.git("checkout", "-q", "-b", "feat")
        self.git("mv", "a.py", "renomeado.py")
        self.git("rm", "-q", "b.py")
        self.git("commit", "-q", "-m", "mudanca")
        (self.repo / "novo.txt").write_text("n\n")
        caminhos, mb, diff = c.alteracoes(self.repo, "main")
        self.assertEqual(set(caminhos), {"a.py", "renomeado.py", "b.py", "novo.txt"})
        self.assertTrue(mb)
        self.assertIn("b.py", diff)

    def test_ref_inexistente_e_erro_claro(self):
        with self.assertRaises(RuntimeError):
            c.alteracoes(self.repo, "nao-existe")


class Cli(unittest.TestCase):
    def test_texto_e_json(self):
        script = AQUI / "classificar.py"
        p = subprocess.run([sys.executable, str(script), "--texto", "--caminhos", "docs/README.md"],
                           capture_output=True, text=True, encoding="utf-8", cwd=RAIZ)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(p.stdout.startswith("risco LOW"))
        p = subprocess.run([sys.executable, str(script), "--caminhos", "docs/README.md"],
                           capture_output=True, text=True, encoding="utf-8", cwd=RAIZ)
        self.assertEqual(json.loads(p.stdout)["esquema"], "mra-impacto/1")


if __name__ == "__main__":
    unittest.main()
