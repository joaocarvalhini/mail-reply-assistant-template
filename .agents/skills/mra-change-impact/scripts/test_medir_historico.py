"""Teste leve do medir_historico.py: corre sobre poucos commits e confirma a
forma do resultado (os números completos estão no README da camada)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import classificar as c  # noqa: E402
import medir_historico as m  # noqa: E402


class Historico(unittest.TestCase):
    def test_forma_e_coerencia(self):
        r = m.medir(c.RAIZ_POR_OMISSAO, "HEAD", 25)
        self.assertEqual(r["commits_vistos"], 25)
        for chave in ("recall_alvo", "recall_porta", "recall_alvo_fora_das_sempre_ligadas"):
            ok, total = r[chave]
            self.assertLessEqual(ok, total)
        self.assertEqual(sum(r["riscos_por_commit"].values()) <= 25, True)

    def test_check_do_teste(self):
        self.assertEqual(m.check_do_teste("test_x.py"), "py:test_x")
        self.assertEqual(m.check_do_teste("app/tests/a.test.js"), "npm:app")
        self.assertEqual(m.check_do_teste("app/ui/tests/a.test.ts"), "npm:app-ui")
        self.assertEqual(m.check_do_teste("tools/test_dev_supervisor.py"), "supervisor")


if __name__ == "__main__":
    unittest.main()
