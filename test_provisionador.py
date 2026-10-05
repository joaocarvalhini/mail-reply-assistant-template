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


def _bootstrap_que_falha(limite: int):
    """Um `sqlite3.connect` cuja ligação levanta OperationalError no
    `limite`-ésimo statement — um crash a meio do bootstrap inicial do
    ledger. O `connect` verdadeiro é capturado ANTES do patch para a fábrica
    não recursar. (`mock` é importado mais abaixo no ficheiro; na execução
    dos testes já existe.)"""
    real = sqlite3.connect

    class Falhante(sqlite3.Connection):
        def __init__(self, *a: object, **k: object) -> None:
            super().__init__(*a, **k)
            self._feitos = 0

        def execute(self, sql: str, *a: object, **k: object):  # noqa: ANN202
            self._feitos += 1
            if self._feitos == limite:
                raise sqlite3.OperationalError("crash simulado no bootstrap")
            return super().execute(sql, *a, **k)

    return mock.patch.object(
        sqlite3, "connect", lambda c, **k: real(c, factory=Falhante, **k))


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

    # ── abrir_para_leitura ──────────────────────────────────────────────

    def test_leitura_de_base_inexistente_nao_cria_nada(self) -> None:
        inexistente = self.raiz / "outra" / "provisionador.db"
        with self.assertRaises(livro.ErroLivro):
            livro.abrir_para_leitura(inexistente)
        self.assertFalse(inexistente.exists())
        self.assertFalse(inexistente.parent.exists())

    def test_leitura_le_a_base_do_abrir(self) -> None:
        self.tentativa()
        self.con.close()
        ro = livro.abrir_para_leitura(self.caminho)
        self.addCleanup(ro.close)
        lida = livro.obter(ro, JOB, NONCE_1)
        self.assertIsNotNone(lida)
        self.assertEqual(lida.estado, "running")  # type: ignore[union-attr]
        pendente = livro.tentativa_pendente(ro)
        self.assertEqual(pendente.chave, (JOB, NONCE_1))  # type: ignore[union-attr]

    def test_leitura_nao_escreve(self) -> None:
        self.con.close()
        antes = self.caminho.read_bytes()
        ro = livro.abrir_para_leitura(self.caminho)
        self.addCleanup(ro.close)
        with self.assertRaises(sqlite3.OperationalError):
            ro.execute(
                "INSERT INTO tentativas (job_id, claim_nonce, loja, estado, "
                "criado_em, atualizado_em) "
                "VALUES (?, ?, 'loja-x', 'running', 'x', 'x')",
                (JOB, NONCE_1))
        with self.assertRaises(sqlite3.OperationalError):
            ro.execute("UPDATE meta SET valor='99' WHERE chave='esquema'")
        ro.close()
        self.assertEqual(self.caminho.read_bytes(), antes)

    def test_leitura_recusa_estrutura_que_nao_e_nossa(self) -> None:
        self.con.close()
        estranha = self.raiz / "estranha.db"
        con = sqlite3.connect(estranha)
        con.execute("CREATE TABLE outra (id INTEGER)")
        con.commit()
        con.close()
        antes = estranha.read_bytes()
        with self.assertRaises(livro.ErroLivro):
            livro.abrir_para_leitura(estranha)
        self.assertEqual(estranha.read_bytes(), antes)

    def test_leitura_recusa_ficheiro_que_nao_e_sqlite(self) -> None:
        self.con.close()
        self.caminho.write_bytes(b"isto nao e sqlite")
        with self.assertRaises(livro.ErroLivro):
            livro.abrir_para_leitura(self.caminho)
        self.assertEqual(self.caminho.read_bytes(), b"isto nao e sqlite")

    def test_leitura_recusa_meta_sem_versao_do_esquema(self) -> None:
        self.con.execute("DELETE FROM meta WHERE chave='esquema'")
        self.con.commit()
        self.con.close()
        with self.assertRaises(livro.ErroLivro):
            livro.abrir_para_leitura(self.caminho)

    def test_leitura_recusa_base_vazia(self) -> None:
        """Sem tabelas o `abrir()` inicializava; para quem só lê não há nada
        para ler, e a base continua vazia."""
        self.con.close()
        vazia = self.raiz / "vazia.db"
        sqlite3.connect(vazia).close()
        self.assertTrue(vazia.is_file())
        antes = vazia.read_bytes()
        with self.assertRaises(livro.ErroLivro):
            livro.abrir_para_leitura(vazia)
        self.assertEqual(vazia.read_bytes(), antes)

    def test_bootstrap_inicial_e_tudo_ou_nada(self) -> None:
        """HIGH 2 — um crash depois de qualquer statement do bootstrap não
        publica schema parcial: ou a base nasce completa (tabelas + versão),
        ou não nasce nada, e a abertura seguinte inicializa de raiz SEM
        reparação manual. Statements: 1 PRAGMA, 2 BEGIN, 3–5 CREATEs, 6
        INSERT da versão."""
        self.con.close()
        self.caminho.unlink()
        for limite in (1, 2, 3, 4, 5, 6):
            with self.subTest(limite=limite):
                with _bootstrap_que_falha(limite):
                    with self.assertRaises(sqlite3.OperationalError):
                        livro.abrir(self.caminho)
                if self.caminho.is_file():
                    ro = sqlite3.connect(
                        f"file:{self.caminho.as_posix()}?mode=ro", uri=True)
                    try:
                        parciais = ro.execute(
                            "SELECT name FROM sqlite_master "
                            "WHERE type='table'").fetchall()
                    finally:
                        ro.close()
                    self.assertEqual(parciais, [])
                con = livro.abrir(self.caminho)
                try:
                    self.assertEqual(
                        con.execute("SELECT valor FROM meta "
                                    "WHERE chave='esquema'").fetchone(),
                        ("1",))
                    tabelas = {l[0] for l in con.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'")}
                    self.assertEqual(tabelas, {"meta", "tentativas", "passos"})
                finally:
                    con.close()
                self.caminho.unlink()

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


class LivroCaminhoComCaracteresDeUri(unittest.TestCase):
    """Uma pasta como `.host #1`: num URI, o `#` e o `?` fecham o caminho e o
    `%` abre uma sequência de escape.

    O pré-exame read-only de uma base que já existe monta um URI com o
    caminho. Sem o caminho escrito (percent-encoding), o SQLite abria outro
    ficheiro, que com `mode=ro` não existe. O `?` não é um nome de pasta
    válido no Windows, por isso só entra nos sistemas onde o é.
    """

    NOMES = (".host #1", ".host 100%41") + (
        (".host ?1",) if os.name != "nt" else ())

    def setUp(self) -> None:
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name)

    def test_reabrir_uma_base_que_existe_le_o_pre_exame_certo(self) -> None:
        for nome in self.NOMES:
            with self.subTest(pasta=nome):
                caminho = self.raiz / nome / "provisionador.db"
                con = livro.abrir(caminho)
                livro.registar_tentativa(con, JOB, NONCE_1, "loja-x", None)
                con.close()

                # Existe: passa pelo pré-exame read-only em vez de criar.
                con = livro.abrir(caminho)
                self.addCleanup(con.close)
                gravada = livro.obter(con, JOB, NONCE_1)
                self.assertIsNotNone(gravada)

    def test_recusa_continua_a_ver_a_base_certa(self) -> None:
        """A versão mais nova só se recusa se o pré-exame ler *esta* base."""
        for nome in self.NOMES:
            with self.subTest(pasta=nome):
                caminho = self.raiz / nome / "provisionador.db"
                con = livro.abrir(caminho)
                con.execute("UPDATE meta SET valor='99' WHERE chave='esquema'")
                con.commit()
                con.close()
                antes = caminho.read_bytes()

                with self.assertRaises(livro.ErroLivro):
                    livro.abrir(caminho)
                self.assertEqual(caminho.read_bytes(), antes)

    def test_estrutura_que_nao_e_nossa_continua_a_ser_recusada(self) -> None:
        for nome in self.NOMES:
            with self.subTest(pasta=nome):
                caminho = self.raiz / nome / "estranha.db"
                caminho.parent.mkdir(parents=True)
                con = sqlite3.connect(caminho)
                con.execute("CREATE TABLE outra (id INTEGER)")
                con.commit()
                con.close()

                with self.assertRaises(livro.ErroLivro):
                    livro.abrir(caminho)

    def test_leitura_abre_a_base_certa(self) -> None:
        for nome in self.NOMES:
            with self.subTest(pasta=nome):
                caminho = self.raiz / nome / "provisionador.db"
                con = livro.abrir(caminho)
                livro.registar_tentativa(con, JOB, NONCE_1, "loja-x", None)
                con.close()

                ro = livro.abrir_para_leitura(caminho)
                self.addCleanup(ro.close)
                self.assertIsNotNone(livro.obter(ro, JOB, NONCE_1))


# ─────────────────────────────────────────────────────────────────────────────
# J.2 — validação e redação
# ─────────────────────────────────────────────────────────────────────────────

import provisionador  # noqa: E402

TOKEN_FALSO = "a" * 43  # forma válida; valor inventado
HOST_TOKEN_FALSO = "h" * 43
# A origin do plano de agente que o harness dá ao provisionador — a mesma que
# o env/.host.env dos testes de Main declara.
AGENTE_URL_FALSA = "https://agente.exemplo.com"


def claim_valido(**over: object) -> dict:
    job: dict = {
        "id": JOB,
        "tipo": "provisionar",
        "lease_expira_em": "2026-09-20T10:30:00.000Z",
        "claim_nonce": NONCE_1,
        "payload": {
            "versao": "provisionar/3",
            "slug": "loja-x",
            "nome": "Loja X",
            "desired_revision": 0,
            "agent_token": TOKEN_FALSO,
        },
    }
    # Os overrides de topo entram no job; os de payload aninham com "__".
    for chave, valor in over.items():
        if chave.startswith("payload__"):
            job["payload"][chave[9:]] = valor
        else:
            job[chave] = valor
    return {"job": job}


class Validacao(unittest.TestCase):
    """J.2 — identidade (classe A), payload (classe B), redação, config."""

    def test_claim_valido_passa(self) -> None:
        job_id, nonce, lease, payload = provisionador.validar_identidade(
            claim_valido())
        self.assertEqual((job_id, nonce), (JOB, NONCE_1))
        self.assertTrue(lease)
        self.assertIsNone(provisionador.validar_payload(payload))

    def test_classe_a_estrutura(self) -> None:
        for mau in (
            None, "x", [], {}, {"job": None}, {"job": "x"},
            claim_valido(id=None), claim_valido(id="nao-e-uuid"),
            claim_valido(tipo="desprovisionar"),
            claim_valido(claim_nonce=None), claim_valido(claim_nonce="x"),
            claim_valido(lease_expira_em=None),
            claim_valido(lease_expira_em="ontem"),
            claim_valido(payload=None),
            claim_valido(payload__versao="provisionar/2"),
            claim_valido(payload__slug=""), claim_valido(payload__slug=".."),
            claim_valido(payload__slug="Loja X"),
            claim_valido(payload__slug="x" * 33),
        ):
            with self.subTest(mau=mau):
                with self.assertRaises(provisionador.ClaimInvalido):
                    provisionador.validar_identidade(mau)

    def test_classe_a_nunca_revela_valores(self) -> None:
        try:
            provisionador.validar_identidade(
                claim_valido(payload__slug="segredo-" + TOKEN_FALSO))
        except provisionador.ClaimInvalido as erro:
            self.assertNotIn(TOKEN_FALSO, str(erro))
            self.assertIn("slug", str(erro))

    def test_classe_b_payload(self) -> None:
        payload = claim_valido()["job"]["payload"]
        for campo, mau in (
            ("nome", ""), ("nome", "  "), ("nome", None), ("nome", 7),
            ("desired_revision", -1), ("desired_revision", True),
            ("desired_revision", "0"), ("desired_revision", None),
            ("agent_token", "curto"), ("agent_token", "a" * 44),
            ("agent_token", "a" * 42 + "!"), ("agent_token", None),
        ):
            with self.subTest(campo=campo, mau=mau):
                alterado = {**payload, campo: mau}
                causa = provisionador.validar_payload(alterado)
                self.assertIsNotNone(causa)
                assert causa is not None
                self.assertIn(campo, causa)
                # A causa nomeia o campo, nunca o valor.
                if isinstance(mau, str) and len(mau) >= 8:
                    self.assertNotIn(mau, causa)

    def test_redigir_apanha_formas_de_token(self) -> None:
        self.assertEqual(
            provisionador.redigir(f"o token {TOKEN_FALSO} veio no claim"),
            "o token [redigido] veio no claim")
        self.assertEqual(
            provisionador.redigir(f"{HOST_TOKEN_FALSO}"), "[redigido]")
        # 44+ também é segredo; 42 e UUIDs (36) não são apanhados.
        self.assertEqual(provisionador.redigir("x" * 44), "[redigido]")
        self.assertEqual(provisionador.redigir("curto-42"), "curto-42")
        self.assertEqual(provisionador.redigir(JOB), JOB)

    def test_agente_url_fail_closed(self) -> None:
        for mau in (
            "", "agente.exemplo.com", "http://agente.exemplo.com",
            "https://", "https://user:pass@agente.exemplo.com",
            "https://agente.exemplo.com?x=1",
            "https://agente.exemplo.com#f",
            "https://agente.exemplo.com/v1",
            "https://agente.exemplo.com:abc",
            "https://agente.exemplo.com:99999",
        ):
            with self.subTest(mau=mau):
                self.assertIsNone(provisionador._url_utilizavel(mau))

    def test_agente_url_valida(self) -> None:
        self.assertEqual(provisionador._url_utilizavel(
            "https://agente.exemplo.com"), "https://agente.exemplo.com")
        self.assertEqual(provisionador._url_utilizavel(
            "https://agente.exemplo.com/"), "https://agente.exemplo.com")
        self.assertEqual(provisionador._url_utilizavel(
            "https://agente.exemplo.com:8443"),
            "https://agente.exemplo.com:8443")

    def test_config_host(self) -> None:
        with TemporaryDirectory() as d:
            caminho = Path(d) / ".host.env"
            cfg, causa = provisionador.carregar_config_host(caminho)
            self.assertIsNone(cfg)
            self.assertIn("falta", causa)

            caminho.write_text("AGENTE_URL=https://agente.exemplo.com\n",
                               encoding="utf-8")
            cfg, causa = provisionador.carregar_config_host(caminho)
            self.assertIsNone(cfg)
            self.assertIn("HOST_TOKEN", causa)

            caminho.write_text(
                f"HOST_TOKEN={HOST_TOKEN_FALSO}\nAGENTE_URL=\n",
                encoding="utf-8")
            cfg, causa = provisionador.carregar_config_host(caminho)
            self.assertIsNone(cfg)
            self.assertIn("AGENTE_URL", causa)

            caminho.write_text(
                f"HOST_TOKEN={HOST_TOKEN_FALSO}\n"
                "AGENTE_URL=http://agente.exemplo.com\n", encoding="utf-8")
            cfg, causa = provisionador.carregar_config_host(caminho)
            self.assertIsNone(cfg)
            self.assertIn("AGENTE_URL", causa)
            # A causa nunca traz valores.
            self.assertNotIn(HOST_TOKEN_FALSO, causa)

            caminho.write_text(
                f"HOST_TOKEN={HOST_TOKEN_FALSO}\n"
                "AGENTE_URL=https://agente.exemplo.com\n", encoding="utf-8")
            cfg, causa = provisionador.carregar_config_host(caminho)
            self.assertEqual(causa, "")
            self.assertIsNotNone(cfg)
            assert cfg is not None
            self.assertEqual(cfg.base_url, "https://agente.exemplo.com")
            self.assertEqual(cfg.host_token, HOST_TOKEN_FALSO)

    def test_tls_nunca_desligado(self) -> None:
        """Asserção estática: nenhum caminho do provisionador desativa a
        verificação TLS — os testes usam transporte falso, não verify=False."""
        fonte = (Path(__file__).parent / "provisionador.py").read_text(
            encoding="utf-8")
        self.assertNotIn("verify=False", fonte)
        self.assertNotIn("verify = False", fonte)

    def test_env_do_host_ilegivel_ou_nao_utf8_e_config_invalida(self) -> None:
        """MEDIUM 5 — bytes inválidos ou erro de leitura no .host.env são
        configuração inválida (causa sanitizada, sem conteúdo), não um
        traceback: quem chama devolve exit 2 com zero requests."""
        with TemporaryDirectory() as d:
            caminho = Path(d) / ".host.env"
            caminho.write_bytes(b"HOST_TOKEN=\xff\xfe nao e utf-8\n")
            cfg, causa = provisionador.carregar_config_host(caminho)
            self.assertIsNone(cfg)
            self.assertIn("ilegível", causa)
            self.assertNotIn("HOST_TOKEN=\\xff", causa)
            # Erro de leitura (permissões, disco): a mesma política.
            with mock.patch.object(provisionador, "ler_ambiente",
                                   side_effect=OSError("io simulado")):
                cfg, causa = provisionador.carregar_config_host(caminho)
            self.assertIsNone(cfg)
            self.assertIn("ilegível", causa)
            self.assertNotIn("io simulado", causa)  # o TIPO, nunca o detalhe

    def test_claim_200_com_bytes_invalidos_e_malformado(self) -> None:
        """LOW 6 — um 200 cujo corpo falha a descodificação (UnicodeDecode-
        Error, não só JSONDecodeError) é um claim estruturalmente inválido:
        (200, None), e o chamador aplica a classe A — zero token, zero
        ledger, zero side effects, zero POST de resultado."""
        cfg = provisionador.ConfigHost(
            base_url="https://agente.exemplo.com", host_token=HOST_TOKEN_FALSO)
        cliente = provisionador.ClienteAgente(cfg)
        try:
            resposta = mock.Mock()
            resposta.status_code = 200
            resposta.json.side_effect = UnicodeDecodeError(
                "utf-8", b"\xff", 0, 1, "byte invalido")
            with mock.patch.object(cliente, "_post", return_value=resposta):
                self.assertEqual(cliente.claim(), (200, None))
            # E o caso já coberto continua: JSON malformado.
            resposta.json.side_effect = json.JSONDecodeError("x", "doc", 0)
            with mock.patch.object(cliente, "_post", return_value=resposta):
                self.assertEqual(cliente.claim(), (200, None))
        finally:
            cliente.fechar()


# ─────────────────────────────────────────────────────────────────────────────
# J.3 — captura atómica, passos locais e o runner de duas fases
# ─────────────────────────────────────────────────────────────────────────────

from unittest import mock  # noqa: E402

import json  # noqa: E402
import shutil  # noqa: E402
import stat  # noqa: E402

from admissao import ficha as ficha_admissao  # noqa: E402
from admissao import gerar, moldes  # noqa: E402
from nucleo import config as nucleo_config  # noqa: E402
from nucleo import ficheiros as nucleo_ficheiros  # noqa: E402

REPO = Path(__file__).resolve().parent
LEASE = "2026-09-20T10:30:00.000Z"
TOKEN_NOVO = "b" * 43


def _stat_falso(modo: int, uid: int = 0) -> os.stat_result:
    return os.stat_result((modo, 0, 0, 1, uid, 0, 0, 0, 0, 0))


def _lstat_integro(caminho: object) -> os.stat_result:
    """A cadeia perfeita do helper: ficheiro regular root 0755, pais
    diretórios root 0755. O helper não existe no Windows de dev, por isso o
    harness corre o pre-check real contra estes metadados."""
    if Path(str(caminho)).name == "ativar-sincronizar":
        return _stat_falso(stat.S_IFREG | 0o755)
    return _stat_falso(stat.S_IFDIR | 0o755)


class _Resp:
    def __init__(self, status_code: int, dados: object = None) -> None:
        self.status_code = status_code
        self.dados = dados


class ClienteFalso:
    """O dublê do cliente HTTP: regista chamadas, devolve o que estiver
    programado para aquela chave (default 200 nos passos/resultados), levanta
    exceções programadas. As chaves são ("passo", nome), ("resultado",
    estado) e ("claim", "") — o claim sem programa levanta AssertionError,
    porque um claim inesperado é exatamente o que vários testes proíbem."""

    def __init__(self) -> None:
        self.chamadas: list[tuple] = []
        self._filas: dict[tuple, list] = {}

    def programar(self, metodo: str, chave: str, *respostas: object) -> None:
        self._filas[(metodo, chave)] = list(respostas)

    def _pedir(self, metodo: str, chave: str, args: tuple) -> _Resp:
        self.chamadas.append((metodo, chave, args))
        fila = self._filas.get((metodo, chave))
        if fila:
            item = fila.pop(0)
            if isinstance(item, BaseException):
                raise item
            assert isinstance(item, _Resp)
            return item
        return _Resp(200)

    def claim(self) -> tuple[int, object]:
        self.chamadas.append(("claim", "", ()))
        fila = self._filas.get(("claim", ""))
        if not fila:
            raise AssertionError("claim chamado sem estar programado")
        item = fila.pop(0)
        if isinstance(item, BaseException):
            raise item
        assert isinstance(item, _Resp)
        return item.status_code, item.dados

    def passo(self, job_id: str, nome: str, nonce: str) -> _Resp:
        return self._pedir("passo", nome, (job_id, nome, nonce))

    def resultado(self, job_id: str, estado: str, erro: object,
                  nonce: str) -> _Resp:
        return self._pedir("resultado", estado, (job_id, estado, erro, nonce))

    def fechar(self) -> None:
        pass


class BaseHost(unittest.TestCase):
    """O harness: cwd numa TemporaryDirectory (o provisionador usa paths
    relativos), o molde apontado ao `lojas/exemplo` real do repo, o ledger em
    `estado/.host/` do cwd, e o log substituído por um Mock que regista."""

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        anterior = os.getcwd()
        os.chdir(self.tmp.name)
        self.addCleanup(os.chdir, anterior)
        molde = mock.patch.object(gerar, "MOLDE", REPO / "lojas" / "exemplo")
        self.addCleanup(molde.stop)
        molde.start()
        self.logs = mock.patch.object(
            provisionador, "log", autospec=True).start()
        # O helper privilegiado não existe no Windows de dev: o pre-check
        # real corre contra metadados íntegros falsos, e o sudo é um Mock —
        # nenhum teste toca em systemd ou sudo reais.
        mock.patch.object(provisionador, "_lstat", _lstat_integro).start()
        self.sudo = mock.patch.object(provisionador, "_sudo_ativar").start()
        self.addCleanup(mock.patch.stopall)
        self.con = livro.abrir(livro.caminho_padrao())
        self.addCleanup(self.con.close)
        self.cliente = ClienteFalso()

    def adotar(self, nonce: str = NONCE_1, slug: str = "loja-x",
               token: str = TOKEN_FALSO) -> livro.Tentativa:
        claim = claim_valido(claim_nonce=nonce, payload__slug=slug,
                             payload__agent_token=token)
        payload = claim["job"]["payload"]
        return provisionador._adotar_claim(
            self.con, JOB, nonce, LEASE, payload, AGENTE_URL_FALSA)

    def correr(self, t: livro.Tentativa) -> str:
        return provisionador.executar_ou_retomar(self.con, t, self.cliente)

    def posts_de_passo(self) -> list[str]:
        return [c[1] for c in self.cliente.chamadas if c[0] == "passo"]

    def texto_de_logs(self) -> str:
        return " ".join(str(c) for c in self.logs.call_args_list)


class Captura(BaseHost):
    """J.3 — a captura do AGENT_TOKEN e as suas janelas de crash (W0–W6)."""

    def test_captura_acontece_antes_do_insert(self) -> None:
        ordem: list[str] = []
        captura_real = provisionador.capturar_token
        insert_real = livro.registar_tentativa

        def captura(*a: object) -> None:
            ordem.append("captura")
            captura_real(*a)

        def insert(*a: object) -> livro.Tentativa:
            ordem.append("insert")
            return insert_real(*a)

        with mock.patch.object(provisionador, "capturar_token", captura), \
                mock.patch.object(provisionador.livro, "registar_tentativa",
                                  insert):
            self.adotar()
        self.assertEqual(ordem, ["captura", "insert"])

    def test_falha_na_escrita_deixa_env_anterior_intacto(self) -> None:
        """W1 — crash a meio da captura: o ficheiro anterior fica byte a byte
        igual, o temp é removido, e o ledger fica vazio."""
        Path("env").mkdir()
        alvo = Path("env/loja-x.env")
        alvo.write_bytes(b"ANTERIOR=1\n")
        with mock.patch.object(provisionador.os, "replace",
                               side_effect=OSError("disco cheio simulado")):
            with self.assertRaises(OSError):
                self.adotar()
        self.assertEqual(alvo.read_bytes(), b"ANTERIOR=1\n")
        self.assertEqual(list(Path("env").glob("*.tmp-*")), [])
        self.assertIsNone(livro.obter(self.con, JOB, NONCE_1))

    def test_temp_orfao_nunca_e_apagado_e_a_captura_converge(self) -> None:
        """HIGH 2 — um path cujo nome «parece» um temp nosso mas sem prova de
        posse NUNCA é apagado nem truncado: prefere-se o órfão no disco. O
        temp novo nasce de mkstemp (exclusivo, imprevisível) e a captura
        converge na mesma."""
        Path("env").mkdir()
        orfao = Path("env/.loja-x.env.tmp-99999")
        orfao.write_bytes(b"notas humanas com um nome azarado")
        self.adotar()
        self.assertEqual(orfao.read_bytes(),
                         b"notas humanas com um nome azarado")
        self.assertIn(f"AGENT_TOKEN={TOKEN_FALSO}",
                      Path("env/loja-x.env").read_text(encoding="utf-8"))
        self.assertNotIn(TOKEN_FALSO.encode(), orfao.read_bytes())

    def _caminhos_de_temp(self) -> list[Path]:
        return list(Path("env").glob("*.tmp-*"))

    @unittest.skipIf(os.name == "nt", "symlink exige privilégio no Windows")
    def test_symlink_preexistente_nunca_e_escrito_nem_segue(self) -> None:
        """HIGH 1 — um symlink com nome de temp nunca é seguido: o mkstemp
        escolhe outro nome e o alvo do symlink fica byte a byte igual."""
        Path("env").mkdir()
        alvo_humano = Path("env/notas-humanas.txt")
        alvo_humano.write_bytes(b"conteudo humano")
        Path("env/.loja-x.env.tmp-link").symlink_to(
            alvo_humano.name)
        self.adotar()
        self.assertEqual(alvo_humano.read_bytes(), b"conteudo humano")
        self.assertTrue(Path("env/.loja-x.env.tmp-link").is_symlink())
        self.assertIn(f"AGENT_TOKEN={TOKEN_FALSO}",
                      Path("env/loja-x.env").read_text(encoding="utf-8"))

    def test_hardlink_preexistente_nao_recebe_o_token(self) -> None:
        """HIGH 1 — um hardlink com nome de temp aponta para um inode humano:
        esse inode nunca pode receber o AGENT_TOKEN."""
        Path("env").mkdir()
        humano = Path("env/registo-humano.txt")
        humano.write_bytes(b"historico humano")
        link = Path("env/.loja-x.env.tmp-12345")
        try:
            os.link(humano, link)
        except OSError:
            self.skipTest("filesystem sem hardlinks")
        self.adotar()
        self.assertEqual(humano.read_bytes(), b"historico humano")
        self.assertEqual(link.read_bytes(), b"historico humano")
        self.assertNotIn(TOKEN_FALSO.encode(), link.read_bytes())

    def test_falha_ao_garantir_permissoes_aborta_a_escrita(self) -> None:
        """HIGH 1/MEDIUM — em POSIX, não conseguir garantir o modo do temp
        aborta a captura: sem env novo, sem tentativa no ledger, e o temp
        removido é só o que esta invocação criou."""
        with mock.patch("nucleo.ficheiros._permissoes_garantidas",
                        return_value=True), \
                mock.patch.object(os, "chmod",
                                  side_effect=PermissionError("simulado")):
            with self.assertRaises(PermissionError):
                self.adotar()
        self.assertFalse(Path("env/loja-x.env").exists())
        self.assertEqual(self._caminhos_de_temp(), [])
        self.assertIsNone(livro.obter(self.con, JOB, NONCE_1))

    def test_fsync_do_diretorio_falhado_aborta_a_captura(self) -> None:
        """HIGH 4 — em POSIX uma falha real do fsync do diretório (a garantia
        de durabilidade do rename) NÃO é engolida: a captura propaga, não
        nasce tentativa no ledger, nenhum passo corre, e o token não aparece
        na exceção nem nos logs. O fsync alvo é o PÓS-rename: `env/` também é
        sincronizado pela criação durável do diretório, antes da escrita."""
        real = nucleo_ficheiros._fsync_diretorio
        chamadas = {"n": 0}

        def fsync_falso(pasta: Path) -> None:
            if Path(str(pasta)) == Path("env"):
                chamadas["n"] += 1
                if chamadas["n"] == 2:
                    # A 1.ª é a da criação durável do diretório; a 2.ª é a
                    # que confirma o rename do env — é essa que falha.
                    raise OSError("fsync do diretorio falhou (simulado)")
            real(pasta)

        with mock.patch("nucleo.ficheiros._fsync_diretorio", fsync_falso):
            with self.assertRaises(OSError) as ctx:
                self.adotar()
        self.assertIsNone(livro.obter(self.con, JOB, NONCE_1))
        self.assertNotIn(TOKEN_FALSO, str(ctx.exception))
        self.assertNotIn(TOKEN_FALSO, self.texto_de_logs())
        # E o retry sem a falha converge.
        self.adotar()
        self.assertIn(f"AGENT_TOKEN={TOKEN_FALSO}",
                      Path("env/loja-x.env").read_text(encoding="utf-8"))

    def test_merge_impoe_as_quatro_chaves_e_preserva_o_resto(self) -> None:
        Path("env").mkdir()
        Path("env/loja-x.env").write_text(
            "# nota do operador\nAGENT_TOKEN=velho\nexport DRY_RUN=false\n"
            "OUTRA_CHAVE=fica\nREGIME=producao\n", encoding="utf-8")
        self.adotar()
        linhas = Path("env/loja-x.env").read_text(encoding="utf-8").splitlines()
        self.assertEqual(linhas[:5], [
            "LOJA_DIR=lojas/loja-x",
            "REGIME=ensaio",
            "DRY_RUN=true",
            f"AGENT_TOKEN={TOKEN_FALSO}",
            f"AGENTE_URL={AGENTE_URL_FALSA}",
        ])
        self.assertIn("# nota do operador", linhas)
        self.assertIn("OUTRA_CHAVE=fica", linhas)
        # Nenhuma chave nossa fica duplicada — nem a variante `export`.
        for chave in provisionador.CHAVES_ENV:
            self.assertEqual(
                sum(1 for l in linhas if l.split("=", 1)[0] == chave), 1)
        self.assertNotIn("export DRY_RUN=false", linhas)

    def test_captura_repetida_e_noop(self) -> None:
        self.adotar()
        with mock.patch.object(provisionador, "_escrever_atomico") as escrita:
            provisionador.capturar_token("loja-x", TOKEN_FALSO,
                                         AGENTE_URL_FALSA)
        escrita.assert_not_called()

    @unittest.skipIf(os.name == "nt", "chmod POSIX não se aplica no Windows")
    def test_env_final_fica_600(self) -> None:
        self.adotar()
        self.assertEqual(
            Path("env/loja-x.env").stat().st_mode & 0o777, 0o600)

    def test_crash_entre_captura_e_insert_converge_no_claim_seguinte(self) -> None:
        """W2/W5 — a captura aconteceu mas o INSERT não: o ledger fica vazio,
        o env fica com T1; o claim seguinte (N2, token novo) sobrescreve por
        merge e nasce normalmente."""
        with mock.patch.object(provisionador.livro, "registar_tentativa",
                               side_effect=sqlite3.OperationalError("io")):
            with self.assertRaises(provisionador.LedgerIndisponivel):
                self.adotar()
        self.assertIsNone(livro.obter(self.con, JOB, NONCE_1))
        self.assertIn(f"AGENT_TOKEN={TOKEN_FALSO}",
                      Path("env/loja-x.env").read_text(encoding="utf-8"))
        t2 = self.adotar(NONCE_2, token=TOKEN_NOVO)
        self.assertEqual(t2.claim_nonce, NONCE_2)
        texto = Path("env/loja-x.env").read_text(encoding="utf-8")
        self.assertIn(f"AGENT_TOKEN={TOKEN_NOVO}", texto)
        self.assertNotIn(f"AGENT_TOKEN={TOKEN_FALSO}", texto)


class PassosLocais(BaseHost):
    """J.3 — cada side effect: idempotência e classificação das falhas."""

    def test_token_env_e_noop_depois_da_captura(self) -> None:
        self.adotar()
        antes = Path("env/loja-x.env").read_bytes()
        provisionador._passo_token_env("loja-x")
        self.assertEqual(Path("env/loja-x.env").read_bytes(), antes)

    def test_token_env_reconcilia_um_env_incompleto(self) -> None:
        self.adotar()
        Path("env/loja-x.env").write_text(
            f"AGENT_TOKEN={TOKEN_FALSO}\nEXTRA=sim\n"
            f"AGENTE_URL={AGENTE_URL_FALSA}\n", encoding="utf-8")
        provisionador._passo_token_env("loja-x")
        texto = Path("env/loja-x.env").read_text(encoding="utf-8")
        self.assertIn("LOJA_DIR=lojas/loja-x", texto)
        self.assertIn("REGIME=ensaio", texto)
        self.assertIn("EXTRA=sim", texto)
        # A reconciliação repõe a ordem canónica: as chaves nossas no topo.
        self.assertEqual(texto.splitlines()[4],
                         f"AGENTE_URL={AGENTE_URL_FALSA}")

    def test_token_env_sem_agente_url_valida_e_deterministico_e_mudo(self) -> None:
        """M2-E Pass 2 — a captura escreve o token e a AGENTE_URL juntos; um
        env com o token mas sem uma AGENTE_URL válida não é a captura, e o
        passo não inventa a origin: falha determinística, sem o valor na
        causa."""
        Path("env").mkdir()
        for conteudo in (f"AGENT_TOKEN={TOKEN_FALSO}\n",
                         f"AGENT_TOKEN={TOKEN_FALSO}\n"
                         "AGENTE_URL=http://inseguro.exemplo.com/caminho\n"):
            with self.subTest(conteudo=conteudo.splitlines()[-1][:12]):
                Path("env/loja-x.env").write_text(conteudo, encoding="utf-8")
                with self.assertRaises(provisionador.FalhaDeterministica) as ctx:
                    provisionador._passo_token_env("loja-x")
                self.assertIn("AGENTE_URL", str(ctx.exception))
                self.assertNotIn("inseguro", str(ctx.exception))
                self.assertNotIn(TOKEN_FALSO, str(ctx.exception))

    def test_token_env_sem_ficheiro_e_deterministico(self) -> None:
        with self.assertRaises(provisionador.FalhaDeterministica):
            provisionador._passo_token_env("loja-x")

    def test_token_env_sem_token_valido_e_deterministico_e_mudo(self) -> None:
        Path("env").mkdir()
        Path("env/loja-x.env").write_text("AGENT_TOKEN=curto\n",
                                          encoding="utf-8")
        with self.assertRaises(provisionador.FalhaDeterministica) as ctx:
            provisionador._passo_token_env("loja-x")
        self.assertNotIn("curto", str(ctx.exception))

    def test_estado_dir_cria_e_e_idempotente(self) -> None:
        provisionador._passo_estado_dir("loja-x")
        marca = Path("estado/loja-x/loja.txt")
        self.assertEqual(marca.read_text(encoding="utf-8").strip(),
                         "lojas/loja-x")
        provisionador._passo_estado_dir("loja-x")  # rerun: sem erro

    def test_estado_dir_com_dono_divergente_e_deterministico(self) -> None:
        provisionador._passo_estado_dir("loja-x")
        Path("estado/loja-x/loja.txt").write_bytes(b"lojas/outra\n")
        with self.assertRaises(provisionador.FalhaDeterministica):
            provisionador._passo_estado_dir("loja-x")
        # Fail-closed não toca na marca: a divergência fica intacta para um
        # humano resolver.
        self.assertEqual(Path("estado/loja-x/loja.txt").read_bytes(),
                         b"lojas/outra\n")


class MarcaDeDono(BaseHost):
    """HIGH 4 (rev 3) + HIGH 2 (rev 4) — o loja.txt é publicado atomicamente
    e a leitura exige igualdade EXATA com o dono: ausente publica-se (com
    licença de escrita), exato confirma-se, tudo o resto é fail-closed sem
    tocar no ficheiro — prefixos são ambíguos e nunca prova de posse."""

    MARCA = Path("estado/loja-x/loja.txt")

    def test_crash_antes_da_publicacao_converge(self) -> None:
        """A escrita atómica falha antes do rename: sem marca, sem efeitos,
        e o retry publica-a inteira."""
        with mock.patch.object(nucleo_config, "escrever_atomico",
                               side_effect=OSError("disco cheio simulado")):
            with self.assertRaises(provisionador.FalhaTransitoria):
                provisionador._passo_estado_dir("loja-x")
        self.assertFalse(self.MARCA.exists())
        provisionador._passo_estado_dir("loja-x")
        self.assertEqual(self.MARCA.read_bytes(), b"lojas/loja-x\n")

    def test_crash_durante_a_escrita_deixa_so_temp_orfao(self) -> None:
        """Um temp órfão de uma publicação interrompida NUNCA é apagado nem
        lido como marca — e o retry publica a marca inteira ao lado dele."""
        Path("estado/loja-x").mkdir(parents=True)
        orfao = Path("estado/loja-x/.loja.txt.tmp-99999")
        orfao.write_bytes(b"lojas/loj")  # metade de uma publicação antiga
        provisionador._passo_estado_dir("loja-x")
        self.assertEqual(orfao.read_bytes(), b"lojas/loj")
        self.assertEqual(self.MARCA.read_bytes(), b"lojas/loja-x\n")

    def test_replace_publicado_sem_fsync_e_reprovado_no_retry(self) -> None:
        """Rename da marca feito, fsync do diretório falhado: a marca ficou
        visível mas a durabilidade não está provada. O passo aborta; no retry
        a marca é nossa, e mesmo assim o ficheiro e a pasta são sincronizados
        antes de o passo se confirmar."""
        real = nucleo_ficheiros._fsync_diretorio
        chamadas = {"n": 0}

        def fsync_falso(pasta: Path) -> None:
            if Path(str(pasta)) == Path("estado/loja-x"):
                chamadas["n"] += 1
                if chamadas["n"] == 2:
                    # A 1.ª é a da criação durável do diretório; a 2.ª é a
                    # que confirma o rename do loja.txt — é essa que falha.
                    raise OSError("fsync do diretorio falhou (simulado)")
            real(pasta)

        with mock.patch("nucleo.ficheiros._fsync_diretorio", fsync_falso):
            with self.assertRaises(provisionador.FalhaTransitoria):
                provisionador._passo_estado_dir("loja-x")
        self.assertEqual(self.MARCA.read_bytes(), b"lojas/loja-x\n")

        # Retry com a sincronização a falhar: marca nossa e correta, mas sem
        # durabilidade provada o passo NÃO se confirma.
        with mock.patch.object(nucleo_config, "sincronizar_ficheiro",
                               side_effect=OSError("fsync ainda falha")):
            with self.assertRaises(provisionador.FalhaTransitoria):
                provisionador._passo_estado_dir("loja-x")

        # Retry são: a sincronização é efetiva (chamada contada, fsync real
        # dentro) e o passo completa.
        sincronizados: list[Path] = []
        real_sync = nucleo_config.sincronizar_ficheiro

        def sync_contada(caminho: Path) -> None:
            sincronizados.append(caminho)
            real_sync(caminho)

        with mock.patch.object(nucleo_config, "sincronizar_ficheiro",
                               sync_contada):
            provisionador._passo_estado_dir("loja-x")
        self.assertIn(self.MARCA, sincronizados)

    def test_marca_vazia_e_fail_closed_e_intocada(self) -> None:
        """HIGH 2 (rev 4) — marca vazia: não é prova inequívoca de posse
        (pode ser resíduo de crash ou corrupção externa). Fail-closed, sem
        tocar no ficheiro — estados ambíguos exigem intervenção humana."""
        Path("estado/loja-x").mkdir(parents=True)
        self.MARCA.write_bytes(b"")
        with self.assertRaises(provisionador.FalhaDeterministica):
            provisionador._passo_estado_dir("loja-x")
        self.assertEqual(self.MARCA.read_bytes(), b"")

    def test_prefixo_do_nosso_dono_e_fail_closed_e_intocado(self) -> None:
        """HIGH 2 (rev 4) — um prefixo do nosso caminho NÃO é reinterpretado
        como publicação truncada nossa: com a escrita atómica, o ficheiro
        canónico nunca fica parcial; e um prefixo pode ser a marca COMPLETA
        de outro dono (`lojas/loja-x` é prefixo de `lojas/loja-x/loja-x`).
        Sem prova inequívoca, fail-closed e intocado."""
        Path("estado/loja-x").mkdir(parents=True)
        self.MARCA.write_bytes(b"lojas/loj")
        with self.assertRaises(provisionador.FalhaDeterministica):
            provisionador._passo_estado_dir("loja-x")
        self.assertEqual(self.MARCA.read_bytes(), b"lojas/loj")

    def test_prefixo_alheio_superstring_ou_ilegivel_e_fail_closed(self) -> None:
        """Um prefixo de OUTRO caminho, uma superstring da nossa marca, ou
        bytes que não lemos: fail-closed, ficheiro intocado."""
        for residuo in (b"outra/loj", b"lojas/loja-x/loja-x",
                        b"\xff\xfe nao e texto"):
            with self.subTest(residuo=residuo):
                Path("estado/loja-x").mkdir(parents=True, exist_ok=True)
                self.MARCA.write_bytes(residuo)
                with self.assertRaises(provisionador.FalhaDeterministica):
                    provisionador._passo_estado_dir("loja-x")
                self.assertEqual(self.MARCA.read_bytes(), residuo)
                self.MARCA.unlink()

    def test_dono_que_e_prefixo_de_outro_dono_nao_e_roubado(self) -> None:
        """HIGH 2 (rev 4) — o contraexemplo do reviewer: o owner A
        (`lojas/loja-x`) publica primeiro em `estado/loja-x`; o owner B
        (`lojas/loja-x/loja-x` — MESMO nome de pasta, e a marca de A é
        prefixo da de B) tenta reclamar a pasta. Fail-closed, com a marca
        de A byte a byte intacta — em criar=True e em criar=False."""
        nucleo_config.pasta_de_estado(Path("lojas/loja-x"), criar=True)
        antes = self.MARCA.read_bytes()
        self.assertEqual(antes, b"lojas/loja-x\n")
        raiz_b = Path("lojas/loja-x/loja-x")
        self.assertEqual(raiz_b.name, "loja-x")  # mesma pasta de estado
        with self.assertRaises(SystemExit):
            nucleo_config.pasta_de_estado(raiz_b, criar=True)
        self.assertEqual(self.MARCA.read_bytes(), antes)
        # E numa leitura de observação (criar=False) B também não é aceite.
        with self.assertRaises(SystemExit):
            nucleo_config.pasta_de_estado(raiz_b, criar=False)
        self.assertEqual(self.MARCA.read_bytes(), antes)
        # O simétrico: se B publicar primeiro, A não a reinterpreta.
        self.MARCA.write_bytes(b"lojas/loja-x/loja-x\n")
        with self.assertRaises(SystemExit):
            nucleo_config.pasta_de_estado(Path("lojas/loja-x"), criar=True)
        self.assertEqual(self.MARCA.read_bytes(), b"lojas/loja-x/loja-x\n")

    def test_dono_correto_confirmado_sem_reescrita(self) -> None:
        """A marca nossa e íntegra não é reescrita: só sincronizada."""
        provisionador._passo_estado_dir("loja-x")
        with mock.patch.object(nucleo_config, "escrever_atomico") as escrita:
            provisionador._passo_estado_dir("loja-x")
        escrita.assert_not_called()

    def test_lojas_dir_cria_o_esqueleto_sem_operar_a_loja(self) -> None:
        provisionador._passo_lojas_dir("loja-x")
        self.assertTrue(Path("lojas/loja-x/knowledge/politicas.md").is_file())
        self.assertTrue(Path("lojas/loja-x/prompt/voz.md").is_file())
        # Fase 1 honesta: sem BLOQUEANTES, o loja.toml fica retido.
        self.assertFalse(Path("lojas/loja-x/loja.toml").exists())
        ficha_json = Path("estado/loja-x/ficha.json")
        self.assertTrue(ficha_json.is_file())

    def test_lojas_dir_rerun_nao_toca_em_nada(self) -> None:
        provisionador._passo_lojas_dir("loja-x")
        antes = {str(p): p.read_bytes()
                 for p in sorted(Path("lojas").rglob("*")) if p.is_file()}
        provisionador._passo_lojas_dir("loja-x")
        depois = {str(p): p.read_bytes()
                  for p in sorted(Path("lojas").rglob("*")) if p.is_file()}
        self.assertEqual(antes, depois)

    def _replace_que_falha_no(self, nome: str):
        """Um os.replace que levanta OSError quando o alvo é `nome` — um
        crash exatamente na publicação daquele ficheiro."""
        real = os.replace

        def falso(src: object, dst: object) -> None:
            if Path(str(dst)).name == nome:
                raise OSError(f"crash simulado na publicacao de {nome}")
            real(src, dst)

        return mock.patch.object(os, "replace", falso)

    def test_crash_no_politicas_nao_publica_parcial_e_o_rerun_converge(self) -> None:
        """HIGH 1A — um crash a meio do passo nunca deixa um politicas.md
        truncado que o rerun reteria como «edição humana» (sha desconhecido):
        ou o ficheiro não existe, ou está íntegro. O temp órfão é varrido à
        entrada e o rerun converge para os bytes canónicos."""
        with self._replace_que_falha_no("politicas.md"):
            with self.assertRaises(provisionador.FalhaTransitoria):
                provisionador._passo_lojas_dir("loja-x")
        alvo = Path("lojas/loja-x/knowledge/politicas.md")
        self.assertFalse(alvo.exists())
        # Um órfão com nome de temp mas sem prova de posse NUNCA é apagado
        # nem truncado (HIGH 2) — e não impede a convergência do rerun.
        Path("lojas/loja-x/knowledge").mkdir(parents=True, exist_ok=True)
        orfao = Path("lojas/loja-x/knowledge/.politicas.md.tmp-99999")
        orfao.write_bytes(b"notas humanas com um nome azarado")
        provisionador._passo_lojas_dir("loja-x")
        self.assertEqual(orfao.read_bytes(),
                         b"notas humanas com um nome azarado")
        esperado = moldes.base_de_conhecimento(
            ficha_admissao.carregar("loja-x").confirmados()).encode("utf-8")
        self.assertEqual(alvo.read_bytes(), esperado)
        # E o rerun seguinte é um no-op byte a byte — convergido.
        provisionador._passo_lojas_dir("loja-x")
        self.assertEqual(alvo.read_bytes(), esperado)

    def test_crash_na_ficha_nao_publica_json_parcial(self) -> None:
        """HIGH 1B — crash exatamente na publicação da ficha.json: nunca fica
        um JSON parcial no disco; o rerun converge para a ficha íntegra."""
        with self._replace_que_falha_no("ficha.json"):
            with self.assertRaises(provisionador.FalhaTransitoria):
                provisionador._passo_lojas_dir("loja-x")
        alvo = Path("estado/loja-x/ficha.json")
        if alvo.exists():
            json.loads(alvo.read_text(encoding="utf-8"))  # nunca parcial
        provisionador._passo_lojas_dir("loja-x")
        dados = json.loads(alvo.read_text(encoding="utf-8"))
        self.assertEqual(dados["loja"], "loja-x")
        self.assertIn("gerados", dados)

    def test_ficha_corrompida_por_fora_e_falha_deterministica(self) -> None:
        """HIGH 1B — o simétrico: um ficheiro parcial que NÃO foi o
        provisionador a escrever (edição/corrupção externa) não é
        sobrescrito nem confirmado: falha determinística, sem ACK."""
        Path("estado/loja-x").mkdir(parents=True)
        Path("estado/loja-x/ficha.json").write_bytes(b"{isto nao e json")
        with self.assertRaises(provisionador.FalhaDeterministica):
            provisionador._passo_lojas_dir("loja-x")
        self.assertEqual(Path("estado/loja-x/ficha.json").read_bytes(),
                         b"{isto nao e json")

    def test_edicao_humana_real_continua_protegida(self) -> None:
        """HIGH 1C — uma edição humana genuína (ficheiro completo, sha
        desconhecido) NUNCA é sobrescrita pelo rerun."""
        provisionador._passo_lojas_dir("loja-x")
        politicas = Path("lojas/loja-x/knowledge/politicas.md")
        edicao = politicas.read_bytes() + b"\nNota humana: prazo alargado.\n"
        politicas.write_bytes(edicao)
        provisionador._passo_lojas_dir("loja-x")
        self.assertEqual(politicas.read_bytes(), edicao)

    def test_adotar_sobrevive_ao_rerun_e_a_evolucao_do_render(self) -> None:
        """HIGH 1 (rev 3) — a adoção é definitiva: sha removido + path em
        `adotados`, persistido na ficha. Um rerun que encontra o ficheiro
        adotado byte a byte igual ao render NÃO reconcilia o sha (não
        confunde adoção com crash de proveniência), e a evolução seguinte do
        conteúdo renderizado deixa o ficheiro adotado intacto."""
        # 1/2. Gerar e persistir.
        provisionador._passo_lojas_dir("loja-x")
        politicas = Path("lojas/loja-x/knowledge/politicas.md")
        original = politicas.read_bytes()
        # 3. --adotar (o mesmo par de chamadas que criar_loja.py faz).
        f = ficha_admissao.carregar("loja-x")
        self.assertTrue(gerar.adotar(f, "knowledge/politicas.md"))
        ficha_admissao.gravar(f, origem="adotar")
        # 4. Reabrir a ficha do disco (restart lógico): a marca sobrevive.
        relida = ficha_admissao.carregar("loja-x")
        self.assertIn("knowledge/politicas.md", relida.adotados)
        self.assertNotIn("knowledge/politicas.md", relida.gerados)
        # 5. Rerun sem edição: bytes iguais ao render, sha ausente — mas o
        # path está em `adotados`, logo NÃO há reconciliação.
        provisionador._passo_lojas_dir("loja-x")
        depois = ficha_admissao.carregar("loja-x")
        self.assertNotIn("knowledge/politicas.md", depois.gerados)
        self.assertEqual(politicas.read_bytes(), original)
        # 6/7. O render evolui: o ficheiro adotado permanece intocado.
        depois.campos["envio.prazo_muda_em_pico"] = {"valor": "sim",
                                                     "estado": "confirmado"}
        ficha_admissao.gravar(depois)
        provisionador._passo_lojas_dir("loja-x")
        render_novo = moldes.base_de_conhecimento(
            ficha_admissao.carregar("loja-x").confirmados()).encode("utf-8")
        self.assertNotEqual(render_novo, original)  # o render mudou mesmo
        self.assertEqual(politicas.read_bytes(), original)  # adotado intacto
        final = ficha_admissao.carregar("loja-x")
        self.assertNotIn("knowledge/politicas.md", final.gerados)
        # E os outros ficheiros gerados evoluíram normalmente: a adoção de um
        # não retém os restantes.
        self.assertIn("prompt/voz.md", final.gerados)

    def test_adotar_so_marca_o_que_estava_a_ser_gerado(self) -> None:
        """Adotar um ficheiro que o gerador não conhece é no-op: nem marca
        `adotados`, nem reporta sucesso."""
        provisionador._passo_lojas_dir("loja-x")
        f = ficha_admissao.carregar("loja-x")
        self.assertFalse(gerar.adotar(f, "knowledge/nao-existe.md"))
        self.assertEqual(f.adotados, [])
        # E adotar duas vezes não duplica a marca.
        self.assertTrue(gerar.adotar(f, "knowledge/politicas.md"))
        self.assertFalse(gerar.adotar(f, "knowledge/politicas.md"))
        self.assertEqual(f.adotados, ["knowledge/politicas.md"])

    def test_ficheiro_adotado_apagado_nao_e_recriado(self) -> None:
        """HIGH 1 (rev 4) — a adoção aplica-se ao PATH, não aos bytes:
        gerar → gravar → adotar → reabrir a ficha → o humano APAGA o
        ficheiro → rerun. O gerador não o recria como «novo», o path não
        reaparece em `gerados` e continua em `adotados`."""
        provisionador._passo_lojas_dir("loja-x")
        f = ficha_admissao.carregar("loja-x")
        self.assertTrue(gerar.adotar(f, "knowledge/politicas.md"))
        ficha_admissao.gravar(f, origem="adotar")
        # Restart lógico: ficha relida do disco.
        relida = ficha_admissao.carregar("loja-x")
        self.assertIn("knowledge/politicas.md", relida.adotados)
        politicas = Path("lojas/loja-x/knowledge/politicas.md")
        politicas.unlink()
        provisionador._passo_lojas_dir("loja-x")
        self.assertFalse(politicas.exists())  # continua apagado
        depois = ficha_admissao.carregar("loja-x")
        self.assertNotIn("knowledge/politicas.md", depois.gerados)
        self.assertIn("knowledge/politicas.md", depois.adotados)
        # E mesmo com o render a evoluir, o path ausente não é recriado.
        depois.campos["envio.prazo_muda_em_pico"] = {"valor": "sim",
                                                     "estado": "confirmado"}
        ficha_admissao.gravar(depois)
        provisionador._passo_lojas_dir("loja-x")
        self.assertFalse(politicas.exists())

    def test_ficheiro_adotado_editado_permanece_humano(self) -> None:
        """HIGH 1 (rev 4) — adotar → editar à mão → rerun: os bytes humanos
        ficam intocados e o path não volta a `gerados`."""
        provisionador._passo_lojas_dir("loja-x")
        f = ficha_admissao.carregar("loja-x")
        self.assertTrue(gerar.adotar(f, "knowledge/politicas.md"))
        ficha_admissao.gravar(f, origem="adotar")
        politicas = Path("lojas/loja-x/knowledge/politicas.md")
        politicas.write_bytes(b"inteiramente escrito a mao\n")
        provisionador._passo_lojas_dir("loja-x")
        self.assertEqual(politicas.read_bytes(), b"inteiramente escrito a mao\n")
        depois = ficha_admissao.carregar("loja-x")
        self.assertNotIn("knowledge/politicas.md", depois.gerados)

    def test_path_em_gerados_e_adotados_e_estado_invalido_fail_closed(self) -> None:
        """HIGH 1 (rev 4) — proveniência contraditória (path nos dois
        conjuntos) não é reparada em silêncio: a gravação recusa persisti-la,
        a leitura de uma ficha corrompida por fora falha, o passo é
        determinístico e NADA é escrito nesse path."""
        provisionador._passo_lojas_dir("loja-x")
        politicas = Path("lojas/loja-x/knowledge/politicas.md")
        antes = politicas.read_bytes()
        f = ficha_admissao.carregar("loja-x")
        f.adotados.append("knowledge/politicas.md")  # já está em gerados
        with self.assertRaises(ValueError):
            ficha_admissao.gravar(f)  # gravação recusa o estado contraditório
        # Corrupção externa: o JSON contraditório chega ao disco por fora.
        alvo = Path("estado/loja-x/ficha.json")
        dados = json.loads(alvo.read_text(encoding="utf-8"))
        dados["adotados"] = ["knowledge/politicas.md"]
        alvo.write_text(json.dumps(dados), encoding="utf-8")
        with self.assertRaises(ValueError):
            ficha_admissao.carregar("loja-x")
        with self.assertRaises(provisionador.FalhaDeterministica):
            provisionador._passo_lojas_dir("loja-x")
        self.assertEqual(politicas.read_bytes(), antes)  # intocado

    def test_crash_nas_fixtures_nao_publica_pasta_parcial(self) -> None:
        """HIGH 1A — a cópia das fixtures também é tudo-ou-nada: um crash a
        meio não publica uma pasta truncada que o rerun tomaria por completa
        («já existe»). O temp é removido e o rerun copia tudo."""
        molde = REPO / "lojas" / "exemplo" / "fixtures"
        if not molde.is_dir():
            self.skipTest("o molde deste checkout nao tem fixtures")

        def copytree_falso(src: object, dst: object, *a: object, **k: object) -> None:
            # O dst JÁ existe (mkdtemp): um crash depois de copiar metade.
            (Path(str(dst)) / "parcial.bin").write_bytes(b"metade")
            raise OSError("crash simulado a meio da copia")

        with mock.patch.object(shutil, "copytree", copytree_falso):
            with self.assertRaises(provisionador.FalhaTransitoria):
                provisionador._passo_lojas_dir("loja-x")
        self.assertFalse(Path("lojas/loja-x/fixtures").exists())
        self.assertEqual(list(Path("lojas/loja-x").glob(".fixtures.tmp-*")), [])
        provisionador._passo_lojas_dir("loja-x")
        destino = Path("lojas/loja-x/fixtures")
        for f in molde.rglob("*"):
            if f.is_file():
                self.assertEqual(
                    (destino / f.relative_to(molde)).read_bytes(),
                    f.read_bytes())
        self.assertEqual(
            list(Path("lojas/loja-x").rglob("*.tmp-*")), [])

    def test_ficheiros_humanos_com_nome_de_temp_sobrevivem(self) -> None:
        """HIGH 2 — paths com nome «de temp» mas sem prova de posse sobrevivem
        ao passo: um ficheiro humano e até uma pasta `.fixtures.tmp-*` humana
        nunca são removidos. O copytree novo usa um mkdtemp exclusivo, por
        isso a pasta humana também não colide com a instalação."""
        Path("lojas/loja-x/knowledge").mkdir(parents=True)
        notas = Path("lojas/loja-x/knowledge/.notes.tmp-123")
        notas.write_bytes(b"notas humanas")
        pasta_humana = Path("lojas/loja-x/.fixtures.tmp-123")
        pasta_humana.mkdir()
        (pasta_humana / "rascunho.txt").write_bytes(b"rascunho humano")
        provisionador._passo_lojas_dir("loja-x")
        self.assertEqual(notas.read_bytes(), b"notas humanas")
        self.assertEqual((pasta_humana / "rascunho.txt").read_bytes(),
                         b"rascunho humano")
        self.assertTrue(Path("lojas/loja-x/fixtures").is_dir())

    def test_falha_de_durabilidade_das_fixtures_nao_publica_nem_confirma(self) -> None:
        """HIGH 4 — uma falha no fsync da árvore (durabilidade ANTES do
        rename) aborta o passo: o destino final não aparece, o temp nosso é
        removido, e o retry converge."""
        molde = REPO / "lojas" / "exemplo" / "fixtures"
        if not molde.is_dir():
            self.skipTest("o molde deste checkout nao tem fixtures")
        with mock.patch.object(gerar, "sincronizar_arvore",
                               side_effect=OSError("fsync falhou")):
            with self.assertRaises(provisionador.FalhaTransitoria):
                provisionador._passo_lojas_dir("loja-x")
        self.assertFalse(Path("lojas/loja-x/fixtures").exists())
        self.assertEqual(list(Path("lojas/loja-x").glob(".fixtures.tmp-*")),
                         [])
        provisionador._passo_lojas_dir("loja-x")
        self.assertTrue(Path("lojas/loja-x/fixtures").is_dir())

    def test_falha_no_fsync_do_pai_depois_do_rename_nao_confirma(self) -> None:
        """HIGH 4 — a árvore foi publicada mas a durabilidade do rename não
        está confirmada: o passo falha (sem confirmação) e o retry reconhece
        a árvore completa e converge."""
        molde = REPO / "lojas" / "exemplo" / "fixtures"
        if not molde.is_dir():
            self.skipTest("o molde deste checkout nao tem fixtures")
        real = gerar._fsync_diretorio

        def fsync_falso(pasta: Path) -> None:
            if Path(str(pasta)) == Path("lojas/loja-x"):
                raise OSError("fsync do diretorio pai falhou (simulado)")
            real(pasta)

        with mock.patch.object(gerar, "_fsync_diretorio", fsync_falso):
            with self.assertRaises(provisionador.FalhaTransitoria):
                provisionador._passo_lojas_dir("loja-x")
        destino = Path("lojas/loja-x/fixtures")
        self.assertTrue(destino.is_dir())  # publicada, mas NÃO confirmada
        provisionador._passo_lojas_dir("loja-x")  # retry converge
        for f in molde.rglob("*"):
            if f.is_file():
                self.assertEqual(
                    (destino / f.relative_to(molde)).read_bytes(),
                    f.read_bytes())

    def test_fsync_do_pai_de_estado_dir_falhado_aborta_e_retry_converge(self) -> None:
        """HIGH 3 (rev 3) — criar estado/loja-x e fazer-lhe fsync não chega:
        a entrada que o liga à árvore vive no PAI. Falha injetada no fsync de
        `estado/` → o passo aborta antes da marca de dono; no retry, com o
        diretório JÁ existente, a cadeia é sincronizada outra vez antes de o
        passo poder confirmar-se."""
        real = nucleo_ficheiros._fsync_diretorio
        falhar = {"ativo": True}
        chamadas: list[Path] = []

        def fsync_falso(pasta: Path) -> None:
            chamadas.append(pasta)
            if falhar["ativo"] and Path(str(pasta)) == Path("estado"):
                raise OSError("fsync do pai falhou (simulado)")
            real(pasta)

        with mock.patch("nucleo.ficheiros._fsync_diretorio", fsync_falso):
            with self.assertRaises(provisionador.FalhaTransitoria):
                provisionador._passo_estado_dir("loja-x")
        self.assertTrue(Path("estado/loja-x").is_dir())  # criado…
        # …mas não confirmado: a marca de dono nunca chegou a ser publicada.
        self.assertFalse(Path("estado/loja-x/loja.txt").exists())
        # Retry com a falha ativa: o diretório existe e MESMO ASSIM o fsync
        # do pai é exigido outra vez — e ao falhar, sem sucesso.
        with mock.patch("nucleo.ficheiros._fsync_diretorio", fsync_falso):
            with self.assertRaises(provisionador.FalhaTransitoria):
                provisionador._passo_estado_dir("loja-x")
        falhar["ativo"] = False
        with mock.patch("nucleo.ficheiros._fsync_diretorio", fsync_falso):
            provisionador._passo_estado_dir("loja-x")
        marca = Path("estado/loja-x/loja.txt")
        self.assertEqual(marca.read_text(encoding="utf-8").strip(),
                         "lojas/loja-x")
        # O fsync do pai foi tentado em todas as invocações (criação e
        # retries), não só na primeira.
        self.assertGreaterEqual(chamadas.count(Path("estado")), 3)

    def test_fsync_do_pai_de_lojas_dir_falhado_aborta_e_retry_converge(self) -> None:
        """HIGH 3 (rev 3) — a mesma regra para lojas/loja-x/knowledge: sem o
        fsync do pai, a entrada do diretório novo pode evaporar num ciclo de
        energia. Falha injetada no fsync de `lojas/loja-x` → passo aborta
        (ficheiro nunca publicado); retries re-sincronizam e convergem."""
        real = nucleo_ficheiros._fsync_diretorio
        falhar = {"ativo": True}

        def fsync_falso(pasta: Path) -> None:
            if falhar["ativo"] and Path(str(pasta)) == Path("lojas/loja-x"):
                raise OSError("fsync do pai falhou (simulado)")
            real(pasta)

        alvo = Path("lojas/loja-x/knowledge/politicas.md")
        with mock.patch("nucleo.ficheiros._fsync_diretorio", fsync_falso):
            with self.assertRaises(provisionador.FalhaTransitoria):
                provisionador._passo_lojas_dir("loja-x")
        self.assertFalse(alvo.exists())  # abortou antes de publicar
        self.assertTrue(Path("lojas/loja-x/knowledge").is_dir())
        # Retry com a falha ativa: os diretórios já existem e o fsync do pai
        # continua a ser exigido — falha outra vez, sem confirmar nada.
        with mock.patch("nucleo.ficheiros._fsync_diretorio", fsync_falso):
            with self.assertRaises(provisionador.FalhaTransitoria):
                provisionador._passo_lojas_dir("loja-x")
        self.assertFalse(alvo.exists())
        falhar["ativo"] = False
        provisionador._passo_lojas_dir("loja-x")
        self.assertTrue(alvo.is_file())
        esperado = moldes.base_de_conhecimento(
            ficha_admissao.carregar("loja-x").confirmados()).encode("utf-8")
        self.assertEqual(alvo.read_bytes(), esperado)

    @unittest.skipIf(os.name == "nt", "modos POSIX não se aplicam no Windows")
    def test_reescrita_preserva_o_modo_existente(self) -> None:
        """MEDIUM — o temp+replace cria inode novo; a política definida é
        preservar o modo do ficheiro existente numa reescrita gerada."""
        provisionador._passo_lojas_dir("loja-x")
        politicas = Path("lojas/loja-x/knowledge/politicas.md")
        os.chmod(politicas, 0o640)
        antes = politicas.read_bytes()
        f = ficha_admissao.carregar("loja-x")
        f.campos["envio.prazo_muda_em_pico"] = {"valor": "sim",
                                                "estado": "confirmado"}
        ficha_admissao.gravar(f)
        provisionador._passo_lojas_dir("loja-x")
        self.assertEqual(politicas.stat().st_mode & 0o777, 0o640)
        self.assertNotEqual(politicas.read_bytes(), antes)

    @unittest.skipIf(os.name == "nt", "modos POSIX não se aplicam no Windows")
    def test_ficheiro_novo_nasce_644_e_a_ficha_tambem(self) -> None:
        """MEDIUM — o contrato anterior do write_bytes sob umask comum:
        ficheiros normais da admissão (e a ficha) nascem legíveis (0o644);
        só o env do token é 0o600."""
        provisionador._passo_lojas_dir("loja-x")
        self.assertEqual(
            Path("lojas/loja-x/knowledge/politicas.md").stat().st_mode
            & 0o777, 0o644)
        self.assertEqual(
            Path("estado/loja-x/ficha.json").stat().st_mode & 0o777, 0o644)

    def test_lojas_dir_recusa_o_proprio_molde(self) -> None:
        """A guarda `confirmar_fora_do_exemplo` protege `lojas/exemplo` mesmo
        quando o payload traz o slug "exemplo" (válido para o slug_valido)."""
        with self.assertRaises(provisionador.FalhaDeterministica):
            provisionador._passo_lojas_dir("exemplo")

    def test_bases_cria_as_duas_e_e_idempotente(self) -> None:
        provisionador._passo_estado_dir("loja-x")
        provisionador._passo_bases("loja-x")
        self.assertTrue(Path("estado/loja-x/assistente.db").is_file())
        self.assertTrue(Path("estado/loja-x/descoberta.db").is_file())
        provisionador._passo_bases("loja-x")  # rerun: sem erro

    def test_bases_corrompidas_sao_deterministicas(self) -> None:
        provisionador._passo_estado_dir("loja-x")
        provisionador._passo_bases("loja-x")
        Path("estado/loja-x/descoberta.db").write_bytes(b"lixo")
        with self.assertRaises(provisionador.FalhaDeterministica):
            provisionador._passo_bases("loja-x")

    def test_bases_com_erro_de_disco_sao_transitorias(self) -> None:
        provisionador._passo_estado_dir("loja-x")
        with mock.patch.object(provisionador.nucleo_registo, "abrir_db",
                               side_effect=sqlite3.OperationalError("io")):
            with self.assertRaises(provisionador.FalhaTransitoria):
                provisionador._passo_bases("loja-x")


class MarcaDeDonoByteExata(BaseHost):
    """HIGH (rev 5) — a marca PRESENTE só é válida se os bytes lidos forem
    EXATAMENTE um de dois: o canónico (`lojas/loja-x\\n`, o único que se
    escreve) ou o legado CRLF (`lojas/loja-x\\r\\n`, o que o write_text antigo
    produzia em Windows — decisão humana de 2026-09-28). Nenhum strip,
    nenhuma normalização: qualquer outra sequência é fail-closed, e nenhuma
    marca existente é reescrita."""

    MARCA = Path("estado/loja-x/loja.txt")
    CANONICA = b"lojas/loja-x\n"
    LEGADO_CRLF = b"lojas/loja-x\r\n"
    DIVERGENTES = (
        b" lojas/loja-x\n",      # espaço à cabeça (reprodução do reviewer)
        b"lojas/loja-x \n",      # espaço no fim
        b"lojas/loja-x\n ",      # espaço depois da nova linha
        b"lojas/loja-x\n\n",     # nova linha a mais
        b"\nlojas/loja-x\n",     # nova linha à cabeça
        b"lojas/loja-x",         # nova linha em falta
        b"\tlojas/loja-x\n",     # TAB à cabeça
        b"lojas/loja-x\t\n",     # TAB no fim
        b"lojas/loja-x\r",       # CR sozinho
        b"lojas/loja-x\n\r",     # LF CR (ordem trocada)
        b" lojas/loja-x\r\n",    # legado CRLF com espaço à cabeça
        b"lojas/loja-x \r\n",    # legado CRLF com espaço no fim
        b"lojas/loja-x\r\n\r\n", # legado CRLF com linha a mais
        b"lojas/loja-x\r\r\n",   # CR a mais antes do CRLF
    )

    def test_lf_e_legado_crlf_sao_aceites_e_ficam_intocados(self) -> None:
        """Os dois formatos permitidos passam em criar=True, criar=False e
        pelo provisionador, sem escrita: o CRLF legado NÃO é convertido em
        LF, fica byte a byte como estava."""
        Path("estado/loja-x").mkdir(parents=True)
        raiz = Path("lojas/loja-x")
        for aceite in (self.CANONICA, self.LEGADO_CRLF):
            with self.subTest(aceite=aceite):
                self.MARCA.write_bytes(aceite)
                with mock.patch.object(nucleo_config,
                                       "escrever_atomico") as escrita:
                    self.assertEqual(
                        nucleo_config.pasta_de_estado(raiz, criar=True),
                        nucleo_config.ESTADO / "loja-x")
                    self.assertEqual(
                        nucleo_config.pasta_de_estado(raiz, criar=False),
                        nucleo_config.ESTADO / "loja-x")
                    provisionador._passo_estado_dir("loja-x")
                escrita.assert_not_called()
                self.assertEqual(self.MARCA.read_bytes(), aceite)

    def test_legado_crlf_de_outro_dono_nao_e_aceite(self) -> None:
        """A exceção CRLF é do NOSSO dono: o CRLF de outro caminho com a
        mesma pasta de estado continua fail-closed e intocado."""
        Path("estado/loja-x").mkdir(parents=True)
        alheio = b"lojas/loja-x/loja-x\r\n"
        self.MARCA.write_bytes(alheio)
        for criar in (True, False):
            with self.subTest(criar=criar):
                with self.assertRaises(SystemExit):
                    nucleo_config.pasta_de_estado(Path("lojas/loja-x"),
                                                  criar=criar)
                self.assertEqual(self.MARCA.read_bytes(), alheio)

    def test_bytes_divergentes_sao_fail_closed_e_intocados(self) -> None:
        raiz = Path("lojas/loja-x")
        Path("estado/loja-x").mkdir(parents=True)
        for divergente in self.DIVERGENTES:
            with self.subTest(divergente=divergente):
                self.MARCA.write_bytes(divergente)
                with mock.patch.object(nucleo_config,
                                       "escrever_atomico") as escrita:
                    with self.assertRaises(SystemExit):
                        nucleo_config.pasta_de_estado(raiz, criar=True)
                    with self.assertRaises(SystemExit):
                        nucleo_config.pasta_de_estado(raiz, criar=False)
                    with self.assertRaises(provisionador.FalhaDeterministica):
                        provisionador._passo_estado_dir("loja-x")
                escrita.assert_not_called()
                self.assertEqual(self.MARCA.read_bytes(), divergente)

    def test_reproducao_do_reviewer_outra_loja_dir_nao_rouba(self) -> None:
        """` lojas/loja-x` publica primeiro (bytes ` lojas/loja-x\\n`) e tem a
        mesma pasta de estado que `lojas/loja-x`. Com o strip antigo os dois
        donos ficavam iguais e o segundo era aceite; agora é fail-closed em
        criar=True e criar=False, e o simétrico também."""
        primeiro = Path(" lojas/loja-x")
        segundo = Path("lojas/loja-x")
        self.assertEqual(primeiro.name, segundo.name)  # mesma pasta de estado
        nucleo_config.pasta_de_estado(primeiro, criar=True)
        antes = self.MARCA.read_bytes()
        self.assertEqual(antes, b" lojas/loja-x\n")
        for criar in (True, False):
            with self.subTest(criar=criar):
                with self.assertRaises(SystemExit):
                    nucleo_config.pasta_de_estado(segundo, criar=criar)
                self.assertEqual(self.MARCA.read_bytes(), antes)
        # O mesmo com o dono alheio no formato legado CRLF.
        self.MARCA.write_bytes(b" lojas/loja-x\r\n")
        for criar in (True, False):
            with self.subTest(legado=criar):
                with self.assertRaises(SystemExit):
                    nucleo_config.pasta_de_estado(segundo, criar=criar)
                self.assertEqual(self.MARCA.read_bytes(), b" lojas/loja-x\r\n")
        # O simétrico: nem o LF nem o CRLF de `lojas/loja-x` são aceites
        # pelo outro.
        for marca in (self.CANONICA, self.LEGADO_CRLF):
            self.MARCA.write_bytes(marca)
            for criar in (True, False):
                with self.subTest(simetrico=marca, criar=criar):
                    with self.assertRaises(SystemExit):
                        nucleo_config.pasta_de_estado(primeiro, criar=criar)
                    self.assertEqual(self.MARCA.read_bytes(), marca)

    def test_marca_ausente_com_criar_publica_os_bytes_canonicos(self) -> None:
        nucleo_config.pasta_de_estado(Path("lojas/loja-x"), criar=True)
        self.assertEqual(self.MARCA.read_bytes(), self.CANONICA)

    def test_marca_ausente_sem_criar_nao_escreve(self) -> None:
        Path("estado/loja-x").mkdir(parents=True)
        with mock.patch.object(nucleo_config, "escrever_atomico") as escrita:
            nucleo_config.pasta_de_estado(Path("lojas/loja-x"), criar=False)
        escrita.assert_not_called()
        self.assertFalse(self.MARCA.exists())


class Runner(BaseHost):
    """J.3/J.5.2–6 — o runner de duas fases, restart e reentrega."""

    def test_happy_path_completo(self) -> None:
        t = self.adotar()
        self.assertEqual(self.correr(t), "concluida")
        self.assertEqual(self.posts_de_passo(), list(provisionador.PASSOS))
        metodo, chave, args = self.cliente.chamadas[-1]
        self.assertEqual((metodo, chave), ("resultado", "succeeded"))
        self.assertEqual(args, (JOB, "succeeded", None, NONCE_1))
        final = livro.obter(self.con, JOB, NONCE_1)
        assert final is not None
        self.assertEqual(final.estado, "succeeded")
        self.assertIsNotNone(final.ack_em)
        for p in livro.passos_da_tentativa(self.con, final):
            self.assertIsNotNone(p.ack_em, p.passo)
        # O disco corresponde: env, esqueleto e bases.
        self.assertIn(f"AGENT_TOKEN={TOKEN_FALSO}",
                      Path("env/loja-x.env").read_text(encoding="utf-8"))
        self.assertTrue(Path("lojas/loja-x/knowledge/politicas.md").is_file())
        self.assertTrue(Path("estado/loja-x/assistente.db").is_file())
        self.assertTrue(Path("estado/loja-x/descoberta.db").is_file())
        self.assertNotIn(TOKEN_FALSO, self.texto_de_logs())

    def test_crash_no_side_effect_nao_confirma_o_passo_e_o_rerun_converge(self) -> None:
        """HIGH 1 — side effect → feito_em: um crash DENTRO do side effect não
        marca nada no ledger (sem feito_em, sem ACK), e a invocação seguinte
        reexecuta o passo convergindo para os bytes canónicos."""
        t = self.adotar()
        real = os.replace

        def replace_falso(src: object, dst: object) -> None:
            if Path(str(dst)).name == "politicas.md":
                raise OSError("crash simulado dentro do passo")
            real(src, dst)

        with mock.patch.object(os, "replace", replace_falso):
            self.assertEqual(self.correr(t), "falha_local")
        self.assertIsNone(livro.passo(self.con, t, "lojas_dir"))
        final = livro.obter(self.con, JOB, NONCE_1)
        assert final is not None
        self.assertEqual(final.estado, "running")  # a tentativa continua viva
        self.assertEqual(self.correr(final), "concluida")
        esperado = moldes.base_de_conhecimento(
            ficha_admissao.carregar("loja-x").confirmados()).encode("utf-8")
        self.assertEqual(
            Path("lojas/loja-x/knowledge/politicas.md").read_bytes(), esperado)

    def test_proveniencia_reconciliada_apos_crash_entre_replace_e_ficha(self) -> None:
        """HIGH 3 — crash depois do os.replace do politicas.md e antes do
        gravar da ficha: no retry os bytes já coincidem com o render, o sha é
        reconciliado para ficha.gerados, o passo confirma-se, e uma evolução
        posterior do conteúdo gerado é aplicada como gerada — enquanto uma
        edição humana verdadeira continua protegida."""
        t = self.adotar()
        real_nucleo = nucleo_ficheiros._fsync_diretorio
        chamadas = {"n": 0}

        def fsync_falso(pasta: Path) -> None:
            if Path(str(pasta)).name == "knowledge":
                chamadas["n"] += 1
                if chamadas["n"] == 2:
                    # A 1.ª é a da criação durável do diretório (antes da
                    # escrita); a 2.ª é a que confirma o rename do
                    # politicas.md — é aí que o processo «morre».
                    raise OSError("crash depois do replace (simulado)")
            real_nucleo(pasta)

        with mock.patch("nucleo.ficheiros._fsync_diretorio", fsync_falso):
            self.assertEqual(self.correr(t), "falha_local")
        # Sem feito_em/ACK, sem ficha gravada — mas os bytes ficaram no disco.
        self.assertIsNone(livro.passo(self.con, t, "lojas_dir"))
        self.assertFalse(Path("estado/loja-x/ficha.json").exists())
        canonico = moldes.base_de_conhecimento(
            ficha_admissao.carregar("loja-x").confirmados()).encode("utf-8")
        politicas = Path("lojas/loja-x/knowledge/politicas.md")
        self.assertEqual(politicas.read_bytes(), canonico)

        # Restart REAL (LOW da revisão 3): fecha-se a ligação, reabre-se o
        # ledger do disco e relê-se a ficha e os ficheiros — nada sobrevive
        # em memória entre as duas «invocações».
        self.con.close()
        self.con = livro.abrir(livro.caminho_padrao())
        self.addCleanup(self.con.close)
        fresco = livro.obter(self.con, JOB, NONCE_1)
        assert fresco is not None
        self.assertEqual(self.correr(fresco), "concluida")
        f = ficha_admissao.carregar("loja-x")  # relida do disco
        self.assertEqual(f.gerados.get("knowledge/politicas.md"),
                         gerar._sha(canonico.decode("utf-8")))
        self.assertEqual(politicas.read_bytes(), canonico)  # relido do disco

        # A evolução do conteúdo gerado é aplicada como gerada (não retida).
        # Este campo liga uma linha condicional do molde: o render muda.
        f.campos["envio.prazo_muda_em_pico"] = {"valor": "sim",
                                                "estado": "confirmado"}
        ficha_admissao.gravar(f)
        provisionador._passo_lojas_dir("loja-x")
        v2 = moldes.base_de_conhecimento(
            ficha_admissao.carregar("loja-x").confirmados()).encode("utf-8")
        self.assertNotEqual(v2, canonico)
        self.assertEqual(politicas.read_bytes(), v2)

        # E uma edição humana verdadeira continua intocável.
        edicao = politicas.read_bytes() + b"\nNota humana.\n"
        politicas.write_bytes(edicao)
        provisionador._passo_lojas_dir("loja-x")
        self.assertEqual(politicas.read_bytes(), edicao)

    def test_retry_apos_fsync_falhado_resincroniza_o_ficheiro(self) -> None:
        """HIGH 2 (rev 3) — replace publicado mas fsync do pai falhado: no
        retry o ficheiro está «inalterado», e a presença dos bytes certos NÃO
        é prova de durabilidade. O caminho «inalterado» executa a
        sincronização (ficheiro + diretório) antes de o passo se confirmar;
        enquanto o fsync falhar, não há feito_em."""
        t = self.adotar()
        real_nucleo = nucleo_ficheiros._fsync_diretorio
        chamadas = {"n": 0}

        def fsync_falso(pasta: Path) -> None:
            if Path(str(pasta)).name == "knowledge":
                chamadas["n"] += 1
                if chamadas["n"] == 2:
                    raise OSError("fsync do pai falhou (simulado)")
            real_nucleo(pasta)

        with mock.patch("nucleo.ficheiros._fsync_diretorio", fsync_falso):
            self.assertEqual(self.correr(t), "falha_local")
        politicas = Path("lojas/loja-x/knowledge/politicas.md")
        self.assertTrue(politicas.is_file())  # publicado, NÃO confirmado
        self.assertIsNone(livro.passo(self.con, t, "lojas_dir"))

        # Retry com a falha ainda ativa: o caminho «inalterado» volta a
        # exigir a sincronização e o passo NÃO se confirma sem ela.
        def fsync_sempre_falso(pasta: Path) -> None:
            if Path(str(pasta)).name == "knowledge":
                raise OSError("fsync do pai ainda falha (simulado)")
            real_nucleo(pasta)

        with mock.patch("nucleo.ficheiros._fsync_diretorio",
                        fsync_sempre_falso):
            fresco = livro.obter(self.con, JOB, NONCE_1)
            assert fresco is not None
            self.assertEqual(self.correr(fresco), "falha_local")
        self.assertIsNone(livro.passo(self.con, t, "lojas_dir"))

        # Retry são: a sincronização é EFETIVA (chamada contada, com o fsync
        # real dentro) e o passo confirma-se — sem efeitos duplicados.
        sincronizados: list[Path] = []
        real_sync = gerar.sincronizar_ficheiro

        def sync_contada(caminho: Path) -> None:
            sincronizados.append(caminho)
            real_sync(caminho)

        with mock.patch.object(gerar, "sincronizar_ficheiro", sync_contada):
            fresco = livro.obter(self.con, JOB, NONCE_1)
            assert fresco is not None
            self.assertEqual(self.correr(fresco), "concluida")
        self.assertIn(politicas, sincronizados)
        esperado = moldes.base_de_conhecimento(
            ficha_admissao.carregar("loja-x").confirmados()).encode("utf-8")
        self.assertEqual(politicas.read_bytes(), esperado)

    def test_retry_com_fixtures_publicadas_resincroniza_antes_de_confirmar(
            self) -> None:
        """HIGH 2 (rev 3) — rename das fixtures publicado mas fsync do pai
        falhado: no retry a pasta «já existe», e isso não é prova de
        durabilidade. O retry sincroniza a árvore e o pai antes de confirmar;
        enquanto o fsync falhar, não há feito_em."""
        molde = REPO / "lojas" / "exemplo" / "fixtures"
        if not molde.is_dir():
            self.skipTest("o molde deste checkout nao tem fixtures")
        destino = Path("lojas/loja-x")
        real = gerar._fsync_diretorio
        falhar = {"ativo": True}

        def fsync_falso(pasta: Path) -> None:
            if falhar["ativo"] and Path(str(pasta)) == destino:
                raise OSError("fsync do pai falhou (simulado)")
            real(pasta)

        t = self.adotar()
        with mock.patch.object(gerar, "_fsync_diretorio", fsync_falso):
            self.assertEqual(self.correr(t), "falha_local")
        self.assertTrue((destino / "fixtures").is_dir())  # publicada…
        self.assertIsNone(livro.passo(self.con, t, "lojas_dir"))  # …não confirmada

        # Retry com a falha ativa: a pasta existe, mas o fsync é exigido
        # outra vez — e ao falhar, o passo não se confirma.
        with mock.patch.object(gerar, "_fsync_diretorio", fsync_falso):
            fresco = livro.obter(self.con, JOB, NONCE_1)
            assert fresco is not None
            self.assertEqual(self.correr(fresco), "falha_local")
        self.assertIsNone(livro.passo(self.con, t, "lojas_dir"))

        # Retry são: a árvore existente e o pai são sincronizados (chamadas
        # contadas, fsync real dentro) e o passo confirma-se.
        falhar["ativo"] = False
        arvores: list[Path] = []
        pais: list[Path] = []
        real_arvore = gerar.sincronizar_arvore

        def arvore_contada(pasta: Path) -> None:
            arvores.append(pasta)
            real_arvore(pasta)

        def fsync_contado(pasta: Path) -> None:
            pais.append(pasta)
            real(pasta)

        with mock.patch.object(gerar, "sincronizar_arvore", arvore_contada), \
                mock.patch.object(gerar, "_fsync_diretorio", fsync_contado):
            fresco = livro.obter(self.con, JOB, NONCE_1)
            assert fresco is not None
            self.assertEqual(self.correr(fresco), "concluida")
        self.assertIn(destino / "fixtures", arvores)
        self.assertIn(destino, pais)
        for f in molde.rglob("*"):
            if f.is_file():
                self.assertEqual(
                    (destino / "fixtures" / f.relative_to(molde)).read_bytes(),
                    f.read_bytes())

    def _contadores(self) -> dict[str, mock.Mock]:
        """Os side effects reais, embrulhados em mocks que contam."""
        embrulho = {
            nome: mock.Mock(wraps=fn) for nome, fn in
            provisionador._SIDE_EFFECTS.items()
        }
        mock.patch.dict(provisionador._SIDE_EFFECTS, embrulho).start()
        return embrulho

    def test_restart_depois_do_insert_so_reenvia_posts(self) -> None:
        """J.5.2/3 — crash INSERT→POST payload_validado: o restart reenvia só
        os POSTs derivados do ledger, sem o payload original em lado nenhum."""
        contadores = self._contadores()
        t = self.adotar()
        self.cliente.programar("passo", "payload_validado",
                               provisionador.ErroTransporte("timeout"))
        self.assertEqual(self.correr(t), "transporte")
        self.assertEqual(self.posts_de_passo(), ["payload_validado"])
        # Restart: nova invocação, cliente são. Os POSTs dos dois runs
        # concatenam-se: o payload_validado falhado e a sequência completa.
        fresco = livro.obter(self.con, JOB, NONCE_1)
        assert fresco is not None
        self.assertEqual(self.correr(fresco), "concluida")
        self.assertEqual(self.posts_de_passo(),
                         ["payload_validado"] + list(provisionador.PASSOS))
        for nome, m in contadores.items():
            self.assertEqual(m.call_count, 1, nome)

    def test_feito_sem_ack_nunca_reexecuta_o_side_effect(self) -> None:
        """J.5.4 — feito_em sem ack_em: só se reenvia o POST, em qualquer
        número de restarts."""
        contadores = self._contadores()
        t = self.adotar()
        self.cliente.programar("passo", "estado_dir",
                               provisionador.ErroTransporte("rede em baixo"),
                               provisionador.ErroTransporte("ainda em baixo"))
        self.assertEqual(self.correr(t), "transporte")
        for esperado in ("transporte", "concluida"):
            fresco = livro.obter(self.con, JOB, NONCE_1)
            assert fresco is not None
            self.assertEqual(self.correr(fresco), esperado)
        for nome, m in contadores.items():
            self.assertEqual(m.call_count, 1, nome)
        # O POST de estado_dir foi reenviado em cada invocação até confirmar.
        self.assertEqual(
            len([c for c in self.cliente.chamadas
                 if c[0] == "passo" and c[1] == "estado_dir"]), 3)

    def test_crash_na_janela_side_effect_feito_converge(self) -> None:
        """J.5.5 — o efeito aconteceu mas o feito_em não ficou gravado: a
        reexecução reconcilia e o estado final do disco é o de uma corrida
        limpa."""
        contadores = self._contadores()
        t = self.adotar()
        marcar_real = livro.marcar_passo_feito
        armado = {"ativo": True}

        def marcar_que_falha(con, tentativa, nome):  # noqa: ANN001
            if armado["ativo"] and nome == "estado_dir":
                armado["ativo"] = False
                raise sqlite3.OperationalError("crash simulado")
            return marcar_real(con, tentativa, nome)

        with mock.patch.object(provisionador.livro, "marcar_passo_feito",
                               marcar_que_falha):
            with self.assertRaises(provisionador.LedgerIndisponivel):
                self.correr(t)
        # O efeito ficou no disco; o ledger não sabe. O restart converge.
        self.assertTrue(Path("estado/loja-x/loja.txt").is_file())
        fresco = livro.obter(self.con, JOB, NONCE_1)
        assert fresco is not None
        self.assertEqual(self.correr(fresco), "concluida")
        self.assertEqual(contadores["estado_dir"].call_count, 2)
        esperado = provisionador._merge_env(
            "loja-x", TOKEN_FALSO, "", AGENTE_URL_FALSA).encode("utf-8")
        self.assertEqual(Path("env/loja-x.env").read_bytes(), esperado)
        self.assertTrue(Path("lojas/loja-x/knowledge/politicas.md").is_file())

    def test_dump_do_ledger_nao_contem_segredos_nem_payload(self) -> None:
        """J.5.6 — nem o token nem o nome da loja (parte do payload) aparecem
        em nenhuma tabela do ledger: a ausência é estrutural."""
        t = self.adotar()
        self.correr(t)
        dump = "\n".join(
            repr(linha)
            for tabela in ("tentativas", "passos", "meta")
            for linha in self.con.execute(f"SELECT * FROM {tabela}"))
        self.assertNotIn(TOKEN_FALSO, dump)
        self.assertNotIn("Loja X", dump)
        self.assertNotIn(HOST_TOKEN_FALSO, dump)

    def test_classificar(self) -> None:
        c = provisionador._classificar
        for s in (200, 201, 204, 299):
            self.assertEqual(c(s), "confirmado")
        for s in (404, 409):
            self.assertEqual(c(s), "stale")
        for s in (400, 401, 403, 405, 413):
            self.assertEqual(c(s), "config")
        for s in (429, 500, 502, 503):
            self.assertEqual(c(s), "transporte")

    def test_404_e_409_no_passo_matan_a_tentativa(self) -> None:
        for status in (404, 409):
            with self.subTest(status=status):
                t = self.adotar(nonce=NONCE_1 if status == 404 else NONCE_2)
                self.cliente.programar("passo", "payload_validado",
                                       _Resp(status))
                self.assertEqual(self.correr(t), "stale")
                morta = livro.obter(self.con, JOB, t.claim_nonce)
                assert morta is not None
                self.assertEqual(morta.estado, "stale")
                # Zero POSTs de resultado, zero reenvios desta tentativa.
                self.assertFalse(
                    [c for c in self.cliente.chamadas if c[0] == "resultado"])
                self.assertIsNone(livro.tentativa_pendente(self.con))
                self.cliente.chamadas.clear()

    def test_404_e_409_no_resultado_matan_a_tentativa(self) -> None:
        for status in (404, 409):
            with self.subTest(status=status):
                t = self.adotar(nonce=NONCE_1 if status == 404 else NONCE_2)
                self.cliente.programar("resultado", "succeeded", _Resp(status))
                self.assertEqual(self.correr(t), "stale")
                morta = livro.obter(self.con, JOB, t.claim_nonce)
                assert morta is not None
                self.assertEqual(morta.estado, "stale")
                self.assertIsNone(livro.tentativa_pendente(self.con))
                self.cliente.chamadas.clear()

    def test_401_e_403_mantem_a_tentativa_pendente_e_retomavel(self) -> None:
        """Clarificação 3 — 401/403 são configuração do host, NÃO o fim da
        tentativa: o ledger fica intacto, nada se reexecuta indevidamente, e
        depois de corrigida a credencial a MESMA tentativa conclui."""
        for status in (401, 403):
            with self.subTest(status=status):
                contadores = self._contadores()
                t = self.adotar(nonce=NONCE_1 if status == 401 else NONCE_2)
                self.cliente.programar("passo", "payload_validado",
                                       _Resp(status))
                self.assertEqual(self.correr(t), "config")
                viva = livro.obter(self.con, JOB, t.claim_nonce)
                assert viva is not None
                self.assertEqual(viva.estado, "running")
                self.assertIsNotNone(
                    livro.tentativa_pendente(self.con))
                # Credencial corrigida: retoma e conclui sem reexecutar nada.
                fresco = livro.obter(self.con, JOB, t.claim_nonce)
                assert fresco is not None
                self.assertEqual(self.correr(fresco), "concluida")
                for nome, m in contadores.items():
                    self.assertEqual(m.call_count, 1, nome)
                self.assertNotIn(HOST_TOKEN_FALSO, self.texto_de_logs())
                self.cliente.chamadas.clear()

    def test_resultado_e_reenviado_byte_a_byte(self) -> None:
        """Mesma tentativa, ACK perdido: o reenvio é idempotente e igual."""
        t = self.adotar()
        self.cliente.programar("resultado", "succeeded",
                               provisionador.ErroTransporte("sem resposta"))
        self.assertEqual(self.correr(t), "transporte")
        fresco = livro.obter(self.con, JOB, NONCE_1)
        assert fresco is not None
        self.assertEqual(fresco.estado, "succeeded")
        self.assertIsNone(fresco.ack_em)
        # Restart: reenvia o MESMO resultado persistido, sem reexecutar.
        contadores = self._contadores()
        self.assertEqual(self.correr(fresco), "concluida")
        for nome, m in contadores.items():
            self.assertEqual(m.call_count, 0, nome)
        resultado_posts = [c for c in self.cliente.chamadas
                           if c[0] == "resultado"]
        self.assertEqual(len(resultado_posts), 2)
        self.assertEqual(resultado_posts[0], resultado_posts[1])

    def test_falha_deterministica_persiste_failed_e_reporta(self) -> None:
        """A guarda do molde dispara no slug "exemplo": resultado failed
        persistido ANTES do POST, erro curto sem segredos, ACK fecha."""
        t = self.adotar(slug="exemplo")
        self.assertEqual(self.correr(t), "concluida")
        final = livro.obter(self.con, JOB, NONCE_1)
        assert final is not None
        self.assertEqual(final.estado, "failed")
        self.assertIsNotNone(final.ack_em)
        assert final.erro is not None
        self.assertLessEqual(len(final.erro), 500)
        self.assertNotIn(TOKEN_FALSO, final.erro)
        metodo, chave, args = self.cliente.chamadas[-1]
        self.assertEqual((metodo, chave), ("resultado", "failed"))
        self.assertEqual(args[2], final.erro)
        # Os passos posteriores nunca correram.
        self.assertEqual(self.posts_de_passo()[-1], "estado_dir")

    def test_orcamento_de_falhas_transitorias_e_bounded(self) -> None:
        """Falha transitória persistente com ledger saudável: uma por tick,
        contador persistido; ao atingir MAX_FALHAS_LOCAIS → failed + POST."""
        t = self.adotar()
        mock.patch.dict(provisionador._SIDE_EFFECTS, {
            "bases": mock.Mock(
                side_effect=provisionador.FalhaTransitoria("disco cheio")),
        }).start()
        for tick in range(1, provisionador.MAX_FALHAS_LOCAIS):
            fresco = livro.obter(self.con, JOB, NONCE_1)
            assert fresco is not None
            self.assertEqual(self.correr(fresco), "falha_local")
            gravada = livro.obter(self.con, JOB, NONCE_1)
            assert gravada is not None
            self.assertEqual(gravada.falhas, tick)
            self.assertEqual(gravada.estado, "running")
        fresco = livro.obter(self.con, JOB, NONCE_1)
        assert fresco is not None
        self.assertEqual(self.correr(fresco), "concluida")
        final = livro.obter(self.con, JOB, NONCE_1)
        assert final is not None
        self.assertEqual(final.estado, "failed")
        self.assertEqual(final.erro, "disco cheio")
        self.assertIsNotNone(final.ack_em)


class Main(BaseHost):
    """J.4 + J.5.7–10/16–18 + clarificações 3/4 — a invocação completa:
    config, flock, fail-closed do ledger, resume-first, claim, saídas."""

    def escrever_host_env(self, token: str = HOST_TOKEN_FALSO,
                          url: str = "https://agente.exemplo.com") -> None:
        Path("env").mkdir(exist_ok=True)
        Path("env/.host.env").write_text(
            f"HOST_TOKEN={token}\nAGENTE_URL={url}\n", encoding="utf-8")

    def preparar_cliente(self) -> mock.Mock:
        return mock.patch.object(
            provisionador, "ClienteAgente", return_value=self.cliente).start()

    def main(self) -> int:
        return provisionador.main([])

    def eventos(self) -> list[str]:
        return [c.args[0] for c in self.logs.call_args_list]

    # ── config e flock ──────────────────────────────────────────────────

    def test_config_invalida_exit_2_e_zero_requests(self) -> None:
        self.escrever_host_env(url="http://inseguro.exemplo.com")
        fabrica = self.preparar_cliente()
        self.assertEqual(self.main(), 2)
        fabrica.assert_not_called()
        self.assertIn("provisionador.config_invalida", self.eventos())
        self.assertNotIn(HOST_TOKEN_FALSO, self.texto_de_logs())

    def test_host_env_com_bytes_invalidos_exit_2_e_zero_requests(self) -> None:
        """MEDIUM 5 — .host.env não-UTF-8: a mesma política de configuração
        inválida — log sanitizado, exit 2, zero HTTP, zero ledger."""
        Path("env").mkdir(exist_ok=True)
        Path("env/.host.env").write_bytes(b"HOST_TOKEN=\xff\xfe\n")
        fabrica = self.preparar_cliente()
        self.assertEqual(self.main(), 2)
        fabrica.assert_not_called()
        self.assertIn("provisionador.config_invalida", self.eventos())

    def test_flock_ocupado_sai_limpo_sem_pedidos(self) -> None:
        self.escrever_host_env()
        fabrica = self.preparar_cliente()
        lock = provisionador._adquirir_flock()
        assert lock is not None
        try:
            self.assertEqual(self.main(), 0)
        finally:
            lock.close()
        self.assertIn("provisionador.ocupado", self.eventos())
        fabrica.assert_not_called()

    # ── ledger indisponível: fail closed (J.5.8/9) ──────────────────────

    def test_ledger_corrompido_fail_closed_sem_claim(self) -> None:
        self.escrever_host_env()
        fabrica = self.preparar_cliente()
        self.con.close()
        livro.caminho_padrao().write_bytes(b"isto nao e sqlite")
        self.assertEqual(self.main(), 1)
        self.assertIn("provisionador.ledger_indisponivel", self.eventos())
        fabrica.assert_not_called()

    def test_ledger_reparado_retoma_a_pendente(self) -> None:
        """J.5.9 — o armazenamento voltou: abre-se o ledger existente e
        reconcilia-se a tentativa pendente, sem claim novo."""
        self.escrever_host_env()
        self.preparar_cliente()
        self.adotar()
        abrir_real = livro.abrir
        falhado = {"sim": True}

        def abrir_as_vezes(caminho):  # noqa: ANN001
            if falhado["sim"]:
                falhado["sim"] = False
                raise livro.ErroLivro("disco em manutenção simulada")
            return abrir_real(caminho)

        with mock.patch.object(provisionador.livro, "abrir",
                               abrir_as_vezes):
            self.assertEqual(self.main(), 1)
        self.assertIn("provisionador.ledger_indisponivel", self.eventos())
        self.assertEqual(self.main(), 0)
        final = livro.obter(self.con, JOB, NONCE_1)
        assert final is not None
        self.assertEqual(final.estado, "succeeded")
        self.assertIsNotNone(final.ack_em)
        self.assertFalse([c for c in self.cliente.chamadas if c[0] == "claim"])

    # ── claim ───────────────────────────────────────────────────────────

    def test_204_sem_trabalho(self) -> None:
        self.escrever_host_env()
        self.preparar_cliente()
        self.cliente.programar("claim", "", _Resp(204))
        self.assertEqual(self.main(), 0)
        self.assertIn("provisionador.sem_trabalho", self.eventos())
        self.assertIsNone(livro.tentativa_pendente(self.con))
        self.assertFalse(Path("env/loja-x.env").exists())

    def test_happy_path_via_main(self) -> None:
        self.escrever_host_env()
        self.preparar_cliente()
        self.cliente.programar("claim", "", _Resp(200, claim_valido()))
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.posts_de_passo(), list(provisionador.PASSOS))
        final = livro.obter(self.con, JOB, NONCE_1)
        assert final is not None
        self.assertIsNotNone(final.ack_em)
        self.assertNotIn(TOKEN_FALSO, self.texto_de_logs())
        self.assertNotIn(HOST_TOKEN_FALSO, self.texto_de_logs())

    def test_main_materializa_agente_url_no_env_da_loja_sem_host_token(self) -> None:
        """M2-E Pass 2 — a origin validada do env do host chega ao env da
        loja pela captura do claim, e é tudo o que de lá vem: o HOST_TOKEN
        (nem o valor, nem a chave) nunca entra no env/<slug>.env."""
        self.escrever_host_env(url="https://agente.exemplo.com/")
        self.preparar_cliente()
        self.cliente.programar("claim", "", _Resp(200, claim_valido()))
        self.assertEqual(self.main(), 0)
        texto = Path("env/loja-x.env").read_text(encoding="utf-8")
        # A forma normalizada pela validação — nunca o texto cru do .host.env.
        self.assertIn("AGENTE_URL=https://agente.exemplo.com\n", texto)
        self.assertEqual(texto.count("AGENTE_URL="), 1)
        self.assertNotIn(HOST_TOKEN_FALSO, texto)
        self.assertNotIn("HOST_TOKEN", texto)
        self.assertNotIn(HOST_TOKEN_FALSO, self.texto_de_logs())

    def test_resume_first_nao_faz_claim(self) -> None:
        self.escrever_host_env()
        self.preparar_cliente()
        self.adotar()  # tentativa pendente local: o claim nem é chamado
        self.assertEqual(self.main(), 0)
        self.assertFalse([c for c in self.cliente.chamadas if c[0] == "claim"])
        final = livro.obter(self.con, JOB, NONCE_1)
        assert final is not None
        self.assertEqual(final.estado, "succeeded")

    def test_claim_4xx_config_exit_2(self) -> None:
        self.escrever_host_env()
        self.preparar_cliente()
        for status in (400, 401, 403, 405, 413):
            with self.subTest(status=status):
                self.cliente.programar("claim", "", _Resp(status))
                self.assertEqual(self.main(), 2)
                self.assertIsNone(livro.tentativa_pendente(self.con))
        self.assertNotIn(HOST_TOKEN_FALSO, self.texto_de_logs())

    def test_claim_5xx_e_erro_de_rede_exit_1(self) -> None:
        self.escrever_host_env()
        self.preparar_cliente()
        self.cliente.programar("claim", "", _Resp(500))
        self.assertEqual(self.main(), 1)
        self.cliente.programar("claim", "",
                               provisionador.ErroTransporte("timeout"))
        self.assertEqual(self.main(), 1)
        self.assertIsNone(livro.tentativa_pendente(self.con))

    # ── clarificação 4 — claim malformado vs payload inválido ───────────

    def test_claim_malformado_zero_efeitos(self) -> None:
        """Clarificação 4A: identidade inválida → ZERO captura, ZERO ledger,
        ZERO POST de resultado; log sanitizado; exit 1."""
        self.escrever_host_env()
        self.preparar_cliente()
        for mau in (None, {"job": {"id": "não-uuid"}},
                    claim_valido(claim_nonce=None),
                    claim_valido(payload__slug="NÃO É SLUG")):
            with self.subTest(mau=mau):
                self.cliente.programar("claim", "", _Resp(200, mau))
                self.assertEqual(self.main(), 1)
                self.assertFalse(Path("env/loja-x.env").exists())
                self.assertEqual(self.con.execute(
                    "SELECT COUNT(*) FROM tentativas").fetchone()[0], 0)
                self.assertFalse(
                    [c for c in self.cliente.chamadas if c[0] == "resultado"])
        self.assertIn("provisionador.claim_invalido", self.eventos())
        self.assertNotIn(TOKEN_FALSO, self.texto_de_logs())

    def test_payload_invalido_nasce_failed_e_reporta(self) -> None:
        """Clarificação 4B: identidade válida, payload inválido → a tentativa
        nasce failed (sem captura, sem passos) e o resultado é entregue."""
        self.escrever_host_env()
        self.preparar_cliente()
        self.cliente.programar("claim", "",
                               _Resp(200, claim_valido(
                                   payload__agent_token="curto")))
        self.assertEqual(self.main(), 0)
        final = livro.obter(self.con, JOB, NONCE_1)
        assert final is not None
        self.assertEqual(final.estado, "failed")
        self.assertEqual(final.erro, "payload inválido: agent_token")
        self.assertIsNotNone(final.ack_em)
        self.assertFalse(Path("env/loja-x.env").exists())
        metodo, chave, args = self.cliente.chamadas[-1]
        self.assertEqual((metodo, chave), ("resultado", "failed"))
        self.assertEqual(args, (JOB, "failed", "payload inválido: agent_token",
                                NONCE_1))

    # ── clarificação 3 — 401/403 não são terminais ──────────────────────

    def test_401_no_passo_exit_2_e_retoma_depois_de_corrigir(self) -> None:
        self.escrever_host_env()
        self.preparar_cliente()
        self.cliente.programar("claim", "", _Resp(200, claim_valido()))
        self.cliente.programar("passo", "payload_validado", _Resp(401))
        self.assertEqual(self.main(), 2)
        viva = livro.obter(self.con, JOB, NONCE_1)
        assert viva is not None
        self.assertEqual(viva.estado, "running")
        # Credencial corrigida (mesmo host, nova leitura do env): a MESMA
        # tentativa retoma e conclui, sem reexecutar side effects.
        self.assertEqual(self.main(), 0)
        final = livro.obter(self.con, JOB, NONCE_1)
        assert final is not None
        self.assertEqual(final.estado, "succeeded")
        self.assertNotIn(HOST_TOKEN_FALSO, self.texto_de_logs())

    # ── J.5.7/10 — bounded retry exige ledger saudável ──────────────────

    def test_falha_a_registar_falha_aborta_sem_politica_alternativa(self) -> None:
        self.escrever_host_env()
        self.preparar_cliente()
        self.adotar()
        mock.patch.dict(provisionador._SIDE_EFFECTS, {
            "token_env": mock.Mock(
                side_effect=provisionador.FalhaTransitoria("disco lento")),
        }).start()
        with mock.patch.object(
                provisionador.livro, "registar_falha",
                side_effect=sqlite3.OperationalError("ledger io")):
            self.assertEqual(self.main(), 1)
        eventos = self.eventos()
        self.assertIn("provisionador.ledger_indisponivel", eventos)
        # J.5.10: nenhuma mensagem finge retry bounded sem contador persistido.
        self.assertNotIn("provisionador.falha_local", eventos)
        gravada = livro.obter(self.con, JOB, NONCE_1)
        assert gravada is not None
        self.assertEqual(gravada.falhas, 0)
        self.assertEqual(gravada.estado, "running")

    # ── J.5.16/17/18 — orçamento e lease perdida, via main ──────────────

    def test_orcamento_esgotado_termina_em_failed_visivel(self) -> None:
        self.escrever_host_env()
        self.preparar_cliente()
        self.adotar()
        mock.patch.dict(provisionador._SIDE_EFFECTS, {
            "bases": mock.Mock(
                side_effect=provisionador.FalhaTransitoria("sem espaço")),
        }).start()
        for _ in range(provisionador.MAX_FALHAS_LOCAIS - 1):
            self.assertEqual(self.main(), 1)  # um incremento por invocação
        self.assertEqual(self.main(), 0)      # orçamento esgotado → failed
        final = livro.obter(self.con, JOB, NONCE_1)
        assert final is not None
        self.assertEqual(final.estado, "failed")
        self.assertEqual(final.falhas, provisionador.MAX_FALHAS_LOCAIS)
        self.assertIsNotNone(final.ack_em)

    def test_lease_perdida_a_meio_de_falhas_converge_para_stale(self) -> None:
        self.escrever_host_env()
        self.preparar_cliente()
        self.adotar()
        falhar = mock.Mock(
            side_effect=provisionador.FalhaTransitoria("nfs lento"))
        mock.patch.dict(provisionador._SIDE_EFFECTS, {"bases": falhar}).start()
        self.assertEqual(self.main(), 1)  # falhas = 1
        falhar.side_effect = None
        falhar.return_value = None
        # Entretanto a lease expirou e outro host ganhou: 404 no passo.
        self.cliente.programar("passo", "bases", _Resp(404))
        self.assertEqual(self.main(), 0)
        morta = livro.obter(self.con, JOB, NONCE_1)
        assert morta is not None
        self.assertEqual(morta.estado, "stale")
        self.assertIsNone(livro.tentativa_pendente(self.con))


class HelperPrivilegiado(BaseHost):
    """J.5.11–15 — o pre-check lstat + cadeia antes de qualquer sudo; e
    J.5.19 — o conteúdo das units novas."""

    def _mapa_integro(self) -> dict[str, object]:
        mapa: dict[str, object] = {}
        for i, comp in enumerate(provisionador._cadeia_helper()):
            modo = (stat.S_IFREG if i == 0 else stat.S_IFDIR) | 0o755
            mapa[str(comp)] = _stat_falso(modo)
        return mapa

    def _correr_com(self, mapa: dict[str, object]) -> None:
        def lstat_falso(caminho: object) -> os.stat_result:
            entrada = mapa[str(caminho)]
            if isinstance(entrada, BaseException):
                raise entrada
            assert isinstance(entrada, os.stat_result)
            return entrada
        mock.patch.object(provisionador, "_lstat", lstat_falso).start()
        provisionador._passo_sincronizar_timer("loja-x")

    def test_helper_integro_invoca_sudo_apenas_com_o_slug(self) -> None:
        """J.5.12 — cadeia íntegra: o passo corre e o sudo recebe apenas o
        slug, nunca paths nem segredos (argv é visível em `ps`)."""
        self._correr_com(self._mapa_integro())
        self.sudo.assert_called_once_with("loja-x")

    def test_helper_symlink_e_recusado_sem_sudo(self) -> None:
        """J.5.11 — um symlink no lugar do helper: FalhaDeterministica e o
        sudo NUNCA é invocado."""
        mapa = self._mapa_integro()
        helper = str(provisionador.HELPER_SINCRONIZAR)
        mapa[helper] = _stat_falso(stat.S_IFLNK | 0o777)
        with self.assertRaises(provisionador.FalhaDeterministica):
            self._correr_com(mapa)
        self.sudo.assert_not_called()

    def test_cadeia_escrita_por_group_e_recusada_sem_sudo(self) -> None:
        """J.5.13 — um elemento da cadeia writable por group/other."""
        mapa = self._mapa_integro()
        pai = str(provisionador.HELPER_SINCRONIZAR.parent)
        mapa[pai] = _stat_falso(stat.S_IFDIR | 0o775)
        with self.assertRaises(provisionador.FalhaDeterministica):
            self._correr_com(mapa)
        self.sudo.assert_not_called()

    def test_helper_sem_dono_root_e_recusado_sem_sudo(self) -> None:
        """J.5.14 — st_uid != 0."""
        mapa = self._mapa_integro()
        helper = str(provisionador.HELPER_SINCRONIZAR)
        mapa[helper] = _stat_falso(stat.S_IFREG | 0o755, uid=1000)
        with self.assertRaises(provisionador.FalhaDeterministica):
            self._correr_com(mapa)
        self.sudo.assert_not_called()

    def test_helper_escrito_por_outros_e_recusado_sem_sudo(self) -> None:
        """J.5.15 — o próprio helper writable por group/other."""
        mapa = self._mapa_integro()
        helper = str(provisionador.HELPER_SINCRONIZAR)
        mapa[helper] = _stat_falso(stat.S_IFREG | 0o766)
        with self.assertRaises(provisionador.FalhaDeterministica):
            self._correr_com(mapa)
        self.sudo.assert_not_called()

    def test_helper_ausente_e_transitorio_sem_sudo(self) -> None:
        """O bootstrap pode ainda não ter instalado o helper: transitório e
        bounded, não uma condenação da tentativa."""
        mapa = self._mapa_integro()
        mapa[str(provisionador.HELPER_SINCRONIZAR)] = FileNotFoundError()
        with self.assertRaises(provisionador.FalhaTransitoria):
            self._correr_com(mapa)
        self.sudo.assert_not_called()

    def test_sudo_que_falha_e_transitorio(self) -> None:
        """sudoers por configurar ou systemctl a falhar: transitório."""
        self.sudo.side_effect = provisionador.subprocess.CalledProcessError(
            1, "sudo")
        with self.assertRaises(provisionador.FalhaTransitoria):
            self._correr_com(self._mapa_integro())
        self.sudo.assert_called_once_with("loja-x")

    def test_units_novas_tem_o_conteudo_criticado(self) -> None:
        """J.5.19 — asserções de conteúdo sobre as units e o helper."""
        servico = (REPO / "deploy" / "sincronizar@.service").read_text(
            encoding="utf-8")
        self.assertIn("ConditionPathExists=/opt/assistente/sincronizar.py",
                      servico)
        self.assertNotIn("[Install]", servico.splitlines())
        timer = (REPO / "deploy" / "sincronizar@.timer").read_text(
            encoding="utf-8")
        self.assertIn("Unit=sincronizar@%i.service", timer)
        prov = (REPO / "deploy" / "provisionador.service").read_text(
            encoding="utf-8")
        # A exceção deliberada: o sudo do passo precisa de setuid. As
        # diretivas (não os comentários que a documentam) é que mandam.
        diretivas = [l for l in prov.splitlines() if not l.startswith("#")]
        self.assertNotIn("NoNewPrivileges=true", diretivas)
        self.assertNotIn("RestrictSUIDSGID=true", diretivas)
        self.assertIn("Type=oneshot", diretivas)
        helper = (REPO / "deploy" / "ativar-sincronizar.sh").read_text(
            encoding="utf-8")
        self.assertIn("set -eu", helper)
        self.assertIn('/bin/systemctl enable --now "sincronizar@${1}.timer"',
                      helper)
        # O helper só executa uma coisa — nenhum outro comando externo.
        comandos = [l for l in helper.splitlines()
                    if l.strip() and not l.startswith("#")]
        self.assertEqual(sum(l.count("systemctl") for l in comandos), 1)

    def test_helper_nao_depende_do_path(self) -> None:
        """HIGH 3 — a fronteira privilegiada não pode depender do PATH:
        interpretador por caminho absoluto, systemctl por caminho absoluto, e
        nenhum outro comando externo (o resto são builtins do bash). Um PATH
        com um bash/systemctl falsos nunca é consultado. O smoke real do
        binário corre em Linux no M2-D; aqui a asserção é estática porque o
        helper não existe no Windows de dev."""
        helper = (REPO / "deploy" / "ativar-sincronizar.sh").read_text(
            encoding="utf-8")
        linhas = helper.splitlines()
        self.assertEqual(linhas[0], "#!/bin/bash")
        self.assertNotIn("/usr/bin/env", linhas[0])
        executaveis = [l for l in linhas
                       if l.strip() and not l.strip().startswith("#")]
        for linha in executaveis:
            # Nenhuma invocação nua de comandos externos: o único comando
            # não-builtin do helper é o systemctl, sempre absoluto.
            if "systemctl" in linha:
                self.assertIn("/bin/systemctl", linha)
            self.assertNotRegex(linha, r"(^|[|;&(]\s*|`\s*)(curl|wget|bash|sh|sudo|systemd-run)\b")



# ─────────────────────────────────────────────────────────────────────────────
# M2-E Pass 2 — o canal HTTP partilhado, visto pelo provisionador
# ─────────────────────────────────────────────────────────────────────────────

import httpx  # noqa: E402

from nucleo import agente_http  # noqa: E402


class CanalPartilhado(unittest.TestCase):
    """O refactor que partilha as primitivas com o sincronizador não pode
    mudar nada ao provisioning: as mesmas regras, os mesmos objetos, o mesmo
    fio — o bearer HOST_TOKEN, só para a origin validada, sem redirects."""

    def test_as_regras_do_provisionador_sao_as_partilhadas(self) -> None:
        """Uma regra, uma cópia: o provisionador usa exatamente os objetos
        de nucleo/agente_http.py (sem cópia local que possa divergir)."""
        self.assertIs(provisionador.redigir, agente_http.redigir)
        self.assertIs(provisionador.ErroTransporte, agente_http.ErroTransporte)
        self.assertIs(provisionador._classificar, agente_http.classificar)
        self.assertIs(provisionador._url_utilizavel, agente_http.url_utilizavel)
        self.assertIs(provisionador._TOKEN_FORMA, agente_http.TOKEN_FORMA)
        self.assertIs(provisionador._UUID, agente_http.UUID)
        self.assertEqual(provisionador._STATUS_CONFIG,
                         frozenset({400, 401, 403, 405, 413}))

    def test_o_provisionador_nao_constroi_cliente_http_proprio(self) -> None:
        fonte = (REPO / "provisionador.py").read_text(encoding="utf-8")
        self.assertNotIn("httpx.Client(", fonte)
        self.assertNotIn("_com_retentativa", fonte)
        partilhado = (REPO / "nucleo" / "agente_http.py").read_text(
            encoding="utf-8")
        self.assertNotIn("verify=False", partilhado)
        self.assertNotIn("verify = False", partilhado)
        self.assertNotIn("follow_redirects=True", partilhado)

    def _cliente_com_transporte(self, tratar) -> provisionador.ClienteAgente:  # noqa: ANN001
        """Um ClienteAgente real cujo httpx.Client usa um MockTransport —
        tudo o resto (headers, base_url, timeout, redirects) é o de produção."""
        real = httpx.Client

        def fabrica(**kw: object) -> httpx.Client:
            kw["transport"] = httpx.MockTransport(tratar)
            self.kw = kw
            return real(**kw)

        with mock.patch.object(agente_http.httpx, "Client", fabrica):
            cfg = provisionador.ConfigHost(
                base_url=AGENTE_URL_FALSA, host_token=HOST_TOKEN_FALSO)
            cliente = provisionador.ClienteAgente(cfg)
        self.addCleanup(cliente.fechar)
        return cliente

    def test_o_fio_do_provisioning_nao_mudou(self) -> None:
        vistos: list[httpx.Request] = []

        def tratar(pedido: httpx.Request) -> httpx.Response:
            vistos.append(pedido)
            return httpx.Response(204)

        cliente = self._cliente_com_transporte(tratar)
        self.assertEqual(cliente.claim(), (204, None))
        r = cliente.passo(JOB, "token_env", NONCE_1)
        self.assertEqual(r.status_code, 204)
        pedido = vistos[0]
        self.assertEqual(pedido.method, "POST")
        self.assertEqual(str(pedido.url),
                         "https://agente.exemplo.com/v1/provisioning/claim")
        self.assertEqual(pedido.headers["authorization"],
                         f"Bearer {HOST_TOKEN_FALSO}")
        self.assertEqual(json.loads(vistos[1].content),
                         {"passo": "token_env", "claim_nonce": NONCE_1})
        self.assertEqual(self.kw["timeout"], 30.0)
        self.assertIs(self.kw["follow_redirects"], False)
        self.assertNotIn("verify", self.kw)  # o default do httpx: verifica

    def test_um_redirect_nao_leva_o_bearer_a_outra_origin(self) -> None:
        vistos: list[httpx.Request] = []

        def tratar(pedido: httpx.Request) -> httpx.Response:
            vistos.append(pedido)
            return httpx.Response(
                307, headers={"Location": "https://atacante.exemplo.net/x"})

        cliente = self._cliente_com_transporte(tratar)
        status, dados = cliente.claim()
        self.assertEqual((status, dados), (307, None))
        self.assertEqual(len(vistos), 1)  # nenhum pedido à outra origin

    def test_erro_de_rede_vira_erro_transporte_redigido(self) -> None:
        def tratar(pedido: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError(f"falhou com {HOST_TOKEN_FALSO}")

        cliente = self._cliente_com_transporte(tratar)
        with self.assertRaises(provisionador.ErroTransporte) as ctx:
            cliente.claim()
        self.assertNotIn(HOST_TOKEN_FALSO, str(ctx.exception))
        self.assertIn("[redigido]", str(ctx.exception))

    def test_o_canal_recusa_origin_ou_token_por_validar_sem_os_mostrar(self) -> None:
        for base, token in (
            ("http://agente.exemplo.com", HOST_TOKEN_FALSO),
            ("https://agente.exemplo.com/v1", HOST_TOKEN_FALSO),
            ("https://agente.exemplo.com/", HOST_TOKEN_FALSO),  # não normalizada
            (AGENTE_URL_FALSA, "curto"),
            (AGENTE_URL_FALSA, HOST_TOKEN_FALSO + "x"),
        ):
            with self.subTest(base=base, token=len(token)):
                with self.assertRaises(ValueError) as ctx:
                    agente_http.CanalAgente(base, token)
                self.assertNotIn(token, str(ctx.exception))
                self.assertNotIn(base, str(ctx.exception))


if __name__ == "__main__":
    unittest.main()