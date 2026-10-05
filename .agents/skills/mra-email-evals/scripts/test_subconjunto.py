"""Testes do subconjunto.py (mra-email-evals). Sem rede nem chaves: só a
triagem do eval.py, sobre as lojas fictícias do repositório.

    python -m unittest discover -s .agents/skills/mra-email-evals/scripts
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import subconjunto as s  # noqa: E402

RAIZ = s.RAIZ


def casos(loja: str) -> list[dict]:
    return json.loads((RAIZ / "lojas" / loja / "casos.json").read_text(encoding="utf-8"))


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


class Corrida(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mra-evals-teste-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def correr(self, *args: str) -> tuple[int, str]:
        saida = io.StringIO()
        with redirect_stdout(saida), redirect_stderr(io.StringIO()):
            codigo = s.main([*args, "--saida", str(self.tmp / "sub")])
        return codigo, saida.getvalue()

    def test_todos_os_casos_contam_o_mesmo_que_o_eval_direto(self):
        """O número de chamadas pagas é o que o eval.py --triagem diz sobre o
        banco inteiro: o script não reimplementa a triagem."""
        for loja in ("exemplo", "prova"):
            with self.subTest(loja=loja):
                codigo, saida = self.correr("--loja", loja, "--json")
                self.assertEqual(codigo, 0, saida)
                r = json.loads(saida)
                p = subprocess.run([sys.executable, "eval.py", "--triagem"], cwd=RAIZ,
                                   env={**os.environ, "LOJA_DIR": f"lojas/{loja}",
                                        "PYTHONIOENCODING": "utf-8"},
                                   capture_output=True, text=True, encoding="utf-8")
                direto = re.search(r"(\d+) casos passaram a triagem", p.stdout)
                self.assertEqual(r["chamadas_pagas"], int(direto[1]) if direto else 0)
                self.assertEqual(len(r["selecionados"]), len(casos(loja)))

    def test_subconjunto_copia_so_as_fixtures_citadas(self):
        codigo, saida = self.correr("--loja", "exemplo", "--com-campo", "imagens", "--json")
        self.assertEqual(codigo, 0, saida)
        r = json.loads(saida)
        citadas = {i for c in casos("exemplo") if c.get("imagens") for i in c["imagens"]}
        self.assertEqual({p.name for p in (self.tmp / "sub" / "fixtures").iterdir()}, citadas)
        self.assertEqual(r["chamadas_pagas"], 1)

    def test_caso_de_triagem_nao_custa_nada(self):
        codigo, saida = self.correr("--loja", "prova", "--ids", "remetente-automatico", "--json")
        self.assertEqual(codigo, 0, saida)
        r = json.loads(saida)
        self.assertEqual(r["chamadas_pagas"], 0)
        self.assertEqual(r["triagem"]["pass"], ["remetente-automatico"])

    def test_nunca_imprime_o_conteudo_dos_emails(self):
        _, saida = self.correr("--loja", "exemplo")
        for c in casos("exemplo"):
            corpo = c["email"].get("body", "")
            for frase in (corpo[:40], c["email"].get("subject", "")):
                if len(frase) >= 12:
                    self.assertNotIn(frase, saida)

    def test_recusa_gravar_dentro_do_repositorio(self):
        saida = io.StringIO()
        with redirect_stdout(saida), redirect_stderr(io.StringIO()):
            codigo = s.main(["--loja", "prova", "--saida", str(RAIZ / "lojas" / "prova" / "sub")])
        self.assertEqual(codigo, 2)
        self.assertFalse((RAIZ / "lojas" / "prova" / "sub").exists())

    def test_ids_inexistentes_e_filtro_vazio_sao_erro(self):
        self.assertEqual(self.correr("--loja", "prova", "--ids", "nao-existe")[0], 2)
        self.assertEqual(self.correr("--loja", "prova", "--categoria", "NENHUMA")[0], 2)
        self.assertFalse((self.tmp / "sub").exists())

    def test_loja_dir_absoluto_e_recusado(self):
        with self.assertRaises(SystemExit):
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                s.main(["--loja", "prova", "--loja-dir", str(RAIZ / "lojas" / "prova")])


if __name__ == "__main__":
    unittest.main()
