#!/usr/bin/env python3
"""Testes do provisionador e do seu ledger local (`nucleo/livro.py`).

Sem dependências novas: unittest, TemporaryDirectory e dublês injetados,
como o resto da suite. Nenhum teste toca em rede, systemd ou sudo reais.

    python -m unittest test_provisionador -v
"""

from __future__ import annotations

import os
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from nucleo import livro

JOB = "11111111-1111-4111-8111-111111111111"
NONCE_1 = "22222222-2222-4222-8222-222222222222"
NONCE_2 = "33333333-3333-4333-8333-333333333333"


class Livro(unittest.TestCase):
    """J.1 — o ledger: criação, chave, estados, duas fases, orçamento."""

    def setUp(self) -> None:
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)
        self.caminho = self.raiz / ".host" / "provisionador.db"
        # LIFO: TODAS as ligações fecham antes de o Windows tentar apagar os
        # ficheiros no cleanup — uma ligação viva tranca o ficheiro.
        self.con = self._abrir()

    def _abrir(self) -> sqlite3.Connection:
        con = livro.abrir(self.caminho)
        self.addCleanup(con.close)
        return con

    def reabrir(self) -> None:
        self.con.close()
        self.con = self._abrir()

    def tentativa(self, job: str = JOB, nonce: str = NONCE_1,
                  loja: str = "loja-x") -> livro.Tentativa:
        return livro.registar_tentativa(self.con, job, nonce, loja, None)

    # ── criação e schema ────────────────────────────────────────────────

    def test_cria_a_base_e_o_schema(self) -> None:
        self.assertTrue(self.caminho.is_file())
        tabelas = {l[0] for l in self.con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertEqual(tabelas, {"meta", "tentativas", "passos"})
        versao = self.con.execute(
            "SELECT valor FROM meta WHERE chave='esquema'").fetchone()
        self.assertEqual(versao, ("1",))

    @unittest.skipIf(os.name == "nt", "chmod POSIX não se aplica no Windows")
    def test_permissoes_do_ficheiro_e_da_pasta(self) -> None:
        self.assertEqual(self.caminho.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.caminho.parent.stat().st_mode & 0o777, 0o700)

    def test_reabrir_e_noop_idempotente(self) -> None:
        self.reabrir()
        self.assertEqual(livro.tentativa_pendente(self.con), None)

    def test_recusa_estrutura_que_nao_e_nossa(self) -> None:
        self.con.close()
        estranha = self.raiz / "estranha.db"
        con = sqlite3.connect(estranha)
        con.execute("CREATE TABLE outra (id INTEGER)")
        con.commit()
        con.close()
        with self.assertRaises(livro.ErroLivro):
            livro.abrir(estranha)

    def test_recusa_versao_mais_nova(self) -> None:
        self.con.execute(
            "UPDATE meta SET valor='99' WHERE chave='esquema'")
        self.con.commit()
        self.con.close()
        with self.assertRaises(livro.ErroLivro):
            livro.abrir(self.caminho)

    def test_ficheiro_corrompido_nao_e_tocado(self) -> None:
        self.con.close()
        self.caminho.write_bytes(b"isto nao e sqlite")
        with self.assertRaises(livro.ErroLivro):
            livro.abrir(self.caminho)
        self.assertEqual(self.caminho.read_bytes(), b"isto nao e sqlite")

    def test_sem_coluna_para_segredos(self) -> None:
        for tabela in ("tentativas", "passos"):
            colunas = {l[1] for l in self.con.execute(
                f"PRAGMA table_info({tabela})")}
            for coluna in colunas:
                self.assertNotIn("token", coluna)
                self.assertNotIn("payload", coluna)

    # ── nascimento da tentativa (transação única) ───────────────────────

    def test_insert_traz_payload_validado_com_feito(self) -> None:
        t = self.tentativa()
        self.assertEqual(t.estado, "running")
        self.assertEqual(t.falhas, 0)
        p = livro.passo(self.con, t, livro.PASSO_PAYLOAD_VALIDADO)
        self.assertIsNotNone(p)
        assert p is not None
        self.assertTrue(p.feito_em)
        self.assertIsNone(p.ack_em)

    def test_insert_duplicado_e_recusado(self) -> None:
        self.tentativa()
        with self.assertRaises(sqlite3.IntegrityError):
            livro.registar_tentativa(self.con, JOB, NONCE_1, "loja-x", None)

    def test_insert_e_passo_sao_atomicos(self) -> None:
        """J.5.1 — uma falha injetada a meio não deixa metade."""
        class ConQueFalha(sqlite3.Connection):
            def execute(self, sql, parameters=()):  # noqa: ANN001
                if "INSERT INTO passos" in sql:
                    raise sqlite3.OperationalError("disco cheio simulado")
                return super().execute(sql, parameters)

        con = sqlite3.connect(self.caminho, factory=ConQueFalha)
        self.addCleanup(con.close)
        with self.assertRaises(sqlite3.OperationalError):
            livro.registar_tentativa(con, JOB, NONCE_1, "loja-x", None)
        self.assertIsNone(livro.obter(self.con, JOB, NONCE_1))
        self.assertEqual(
            self.con.execute("SELECT COUNT(*) FROM passos").fetchone()[0], 0)

    def test_fk_recusa_passo_sem_tentativa(self) -> None:
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute(
                "INSERT INTO passos (job_id, claim_nonce, passo, feito_em) "
                "VALUES ('sem-job', 'sem-nonce', 'x', 'agora')")

    # ── stale defensiva: só o MESMO job_id ──────────────────────────────

    def test_nonce_novo_mata_as_running_do_mesmo_job(self) -> None:
        n1 = self.tentativa(JOB, NONCE_1)
        livro.registar_tentativa(self.con, JOB, NONCE_2, "loja-x", None)
        morta = livro.obter(self.con, JOB, NONCE_1)
        self.assertEqual(morta.estado, "stale")  # type: ignore[union-attr]
        self.assertIsNotNone(morta.terminado_em)  # type: ignore[union-attr]
        self.assertEqual(livro.tentativa_pendente(self.con).claim_nonce,  # type: ignore[union-attr]
                         NONCE_2)
        self.assertEqual(livro.obter(self.con, JOB, NONCE_2).estado, "running")  # type: ignore[union-attr]
        del n1

    def test_stale_defensiva_nao_toca_em_outro_job_da_mesma_loja(self) -> None:
        """Clarificação 1: a defesa é por job_id, nunca por loja — sem
        confirmação do servidor, o host não declara morta a tentativa de
        outro job."""
        outro_job = "44444444-4444-4444-8444-444444444444"
        self.tentativa(outro_job, NONCE_1)
        livro.registar_tentativa(self.con, JOB, NONCE_2, "loja-x", None)
        vizinha = livro.obter(self.con, outro_job, NONCE_1)
        self.assertEqual(vizinha.estado, "running")  # type: ignore[union-attr]

    def test_stale_defensiva_nao_toca_em_terminadas(self) -> None:
        n1 = self.tentativa(JOB, NONCE_1)
        livro.persistir_resultado(self.con, n1, "failed", "x")
        livro.registar_tentativa(self.con, JOB, NONCE_2, "loja-x", None)
        morta = livro.obter(self.con, JOB, NONCE_1)
        self.assertEqual(morta.estado, "failed")  # type: ignore[union-attr]

    # ── máquina de estados ──────────────────────────────────────────────

    def test_resultado_so_de_running(self) -> None:
        t = self.tentativa()
        livro.persistir_resultado(self.con, t, "succeeded")
        gravada = livro.obter(self.con, JOB, NONCE_1)
        self.assertEqual(gravada.estado, "succeeded")  # type: ignore[union-attr]
        self.assertIsNotNone(gravada.terminado_em)  # type: ignore[union-attr]
        self.assertIsNone(gravada.ack_em)  # type: ignore[union-attr]
        with self.assertRaises(livro.ErroLivro):
            livro.persistir_resultado(self.con, t, "failed", "tarde demais")

    def test_resultado_desconhecido_e_recusado(self) -> None:
        t = self.tentativa()
        with self.assertRaises(livro.ErroLivro):
            livro.persistir_resultado(self.con, t, "mais ou menos")

    def test_stale_e_unidirecional(self) -> None:
        t = self.tentativa()
        livro.marcar_stale(self.con, t)
        self.assertEqual(livro.obter(self.con, JOB, NONCE_1).estado, "stale")  # type: ignore[union-attr]
        # Marcar outra vez é no-op; reabrir não acontece.
        livro.marcar_stale(self.con, t)
        self.assertEqual(livro.obter(self.con, JOB, NONCE_1).estado, "stale")  # type: ignore[union-attr]

    def test_stale_depois_do_resultado_persistido(self) -> None:
        """O 404/409 pode chegar no POST do resultado: o estado decidido
        morre na mesma, e o que estava decidido fica no histórico."""
        t = self.tentativa()
        livro.persistir_resultado(self.con, t, "failed", "disco cheio")
        livro.marcar_stale(self.con, t)
        morta = livro.obter(self.con, JOB, NONCE_1)
        self.assertEqual(morta.estado, "stale")  # type: ignore[union-attr]
        self.assertEqual(morta.erro, "disco cheio")  # type: ignore[union-attr]

    def test_ack_fecha_a_tentativa_e_stale_ja_nao_pega(self) -> None:
        t = self.tentativa()
        livro.persistir_resultado(self.con, t, "succeeded")
        livro.marcar_ack(self.con, t)
        livro.marcar_stale(self.con, t)  # chegou tarde: não reabre nada
        final = livro.obter(self.con, JOB, NONCE_1)
        self.assertEqual(final.estado, "succeeded")  # type: ignore[union-attr]
        self.assertIsNotNone(final.ack_em)  # type: ignore[union-attr]
        self.assertIsNone(livro.tentativa_pendente(self.con))

    # ── pendente derivado ───────────────────────────────────────────────

    def test_pendente_e_derivado_nao_guardado(self) -> None:
        self.assertIsNone(livro.tentativa_pendente(self.con))
        t = self.tentativa()
        self.assertEqual(livro.tentativa_pendente(self.con).chave, t.chave)  # type: ignore[union-attr]
        livro.marcar_stale(self.con, t)
        self.assertIsNone(livro.tentativa_pendente(self.con))

    def test_pendente_inclui_resultado_por_confirmar(self) -> None:
        t = self.tentativa()
        livro.persistir_resultado(self.con, t, "succeeded")
        pendente = livro.tentativa_pendente(self.con)
        self.assertEqual(pendente.chave, t.chave)  # type: ignore[union-attr]

    # ── as duas fases de um passo ───────────────────────────────────────

    def test_passo_desconhecido_nao_tem_linha(self) -> None:
        t = self.tentativa()
        self.assertIsNone(livro.passo(self.con, t, "token_env"))

    def test_feito_e_ack_sao_momentos_separados(self) -> None:
        t = self.tentativa()
        livro.marcar_passo_feito(self.con, t, "token_env")
        p = livro.passo(self.con, t, "token_env")
        self.assertTrue(p.feito_em)  # type: ignore[union-attr]
        self.assertIsNone(p.ack_em)  # type: ignore[union-attr]
        livro.marcar_passo_ack(self.con, t, "token_env")
        p = livro.passo(self.con, t, "token_env")
        self.assertTrue(p.ack_em)  # type: ignore[union-attr]

    # ── orçamento de falhas ─────────────────────────────────────────────

    def test_registar_falha_persiste_e_sobrevive_ao_restart(self) -> None:
        t = self.tentativa()
        self.assertEqual(livro.registar_falha(self.con, t, "erro 1"), 1)
        self.assertEqual(livro.registar_falha(self.con, t, "erro 2"), 2)
        self.reabrir()
        gravada = livro.obter(self.con, JOB, NONCE_1)
        self.assertEqual(gravada.falhas, 2)  # type: ignore[union-attr]
        self.assertEqual(gravada.ultimo_erro, "erro 2")  # type: ignore[union-attr]


if __name__ == "__main__":
    unittest.main()
