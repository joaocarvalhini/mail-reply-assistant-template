"""Testes do estado_beta.py (mra-beta-readiness): fixtures pequenas para a
estrutura e um teste de fumo contra as fontes reais.

    python -m unittest discover -s .agents/skills/mra-beta-readiness/scripts
"""
from __future__ import annotations

import io
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import estado_beta as eb  # noqa: E402

ARQ = """# Arquitetura

## 0. Como ler os marcadores de estado

| Marcador | Significado |
|---|---|
| `PLANNED` | por construir |

Estado das frentes a 2026-10-01, verificado linha a linha contra `main` @ `abc1234`:

| Frente | Estado | Onde |
|---|---|---|
| Control plane | `IMPLEMENTED` | `main` (M0, M1) |
| Wizard | `PLANNED` | — |

## 1. Outra coisa

## 12. Macros de execução

| # | Macro | Resultado | Depende de | Workstream |
|---|---|---|---|---|
| **M0** | **Fundação** | x | — | A |
| **M1** | **Conta** | y | M0 | A |

### Caminho crítico

**M0 → M1.**

> **Gate acima da numeração:** nada de IA real sem crédito.

## 13. Fim
"""

ROAD = """---
updated: 2026-10-02
---
# Roadmap

> [!danger] AGORA
> **M0 · Fundação.** já.
> texto

> [!warning] PRÓXIMOS GRANDES GATES
> **0. Primeiro gate**
> texto
>
> **1. Segundo gate**

> [!danger] DEPENDÊNCIAS EXTERNAS E DE EXECUÇÃO
> | # | Dependência | Bloqueia |
> |---|---|---|
> | E1 | Terceiro | **M1** |
"""

HOST = """# Host

## Lacunas e decisões

### Fechadas

| # | Lacuna | Fecho |
|---|---|---|
| L1 | velha | feita |

### Abertas

| # | Lacuna | Impacto | Decisão |
|---|---|---|---|
| R8 | prova ao vivo | x | y |

## Related
"""


class Estrutura(unittest.TestCase):
    def setUp(self):
        self.raiz = Path(tempfile.mkdtemp(prefix="mra-beta-"))
        for rel, texto in ((eb.ARQUITETURA, ARQ), (eb.ROADMAP, ROAD), (eb.HOST, HOST)):
            (self.raiz / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.raiz / rel).write_text(texto, encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.raiz, ignore_errors=True)

    def test_extrai_por_titulo_com_linhas_calculadas(self):
        d = eb.digest(self.raiz)
        a = d["arquitetura"]
        self.assertEqual(a["estado"]["sha"], "abc1234")
        self.assertEqual(a["estado"]["frentes"], {"IMPLEMENTED": ["Control plane"], "PLANNED": ["Wizard"]})
        self.assertEqual(a["caminho_critico"]["texto"], "M0 → M1")
        self.assertEqual([m["id"] for m in a["macros"]["itens"]], ["M0", "M1"])
        self.assertIn("nada de IA real", a["gate"]["texto"])
        linhas = ARQ.splitlines()
        self.assertTrue(linhas[a["caminho_critico"]["linha"] - 1].startswith("**M0"))
        r = d["roadmap"]
        self.assertEqual(r["gates"]["itens"], ["0. Primeiro gate", "1. Segundo gate"])
        self.assertEqual(r["externas"]["itens"][0]["bloqueia"], "M1")
        self.assertEqual(d["host"]["abertas"], [{"id": "R8", "lacuna": "prova ao vivo"}])

    def test_as_linhas_seguem_o_documento(self):
        """Inserir texto antes desloca as refs; nada depende de números fixos."""
        antes = eb.digest(self.raiz)["arquitetura"]["caminho_critico"]["linha"]
        (self.raiz / eb.ARQUITETURA).write_text("nota\n\n\n" + ARQ, encoding="utf-8")
        self.assertEqual(eb.digest(self.raiz)["arquitetura"]["caminho_critico"]["linha"], antes + 3)

    def test_divergencia_e_sinalizada(self):
        d = eb.digest(self.raiz)
        self.assertEqual(len(d["divergencias"]), 1)
        self.assertIn("M0", d["divergencias"][0])

    def test_titulo_em_falta_falha_fechado(self):
        (self.raiz / eb.HOST).write_text(HOST.replace("### Abertas", "### Outras"), encoding="utf-8")
        with self.assertRaises(eb.FonteEmFalta):
            eb.digest(self.raiz)
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            self.assertEqual(eb.main(["--raiz", str(self.raiz)]), 2)
        self.assertIn("fora da estrutura", err.getvalue())

    def test_sem_git_diz_que_a_frescura_esta_por_verificar(self):
        saida = io.StringIO()
        with redirect_stdout(saida):
            self.assertEqual(eb.main(["--raiz", str(self.raiz)]), 0)
        self.assertIn("frescura do §0 por verificar", saida.getvalue())


class FontesReais(unittest.TestCase):
    def test_fumo(self):
        d = eb.digest(eb.RAIZ_POR_OMISSAO)
        a, r = d["arquitetura"], d["roadmap"]
        self.assertIn("IMPLEMENTED", a["estado"]["frentes"])
        self.assertTrue(a["estado"]["sha"])
        self.assertTrue(a["caminho_critico"]["texto"].startswith("M0"))
        self.assertTrue(a["gate"]["texto"])
        self.assertTrue(r["gates"]["itens"])
        self.assertTrue({"E1", "E2"} <= {x["id"] for x in r["externas"]["itens"]})
        self.assertTrue(d["host"]["abertas"])
        self.assertLess(len(eb.texto(d)), 8000)


if __name__ == "__main__":
    unittest.main()
