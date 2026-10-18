#!/usr/bin/env python3
"""Testes do crédito de IA no runtime (BR-02, 1 de 2).

Cobre `nucleo/credito.py` (micros, teto, reserva atómica, contrato do fio),
as primitivas da cópia local da lease em `nucleo/registo.py` (migração
aditiva incluída) e a fase de crédito do sincronizador. Sem rede, sem host
real, com relógio injetável: o canal é o CanalFalso do test_sincronizar.

    python -m unittest test_credito -v

Cada guarda tem pelo menos um teste que falharia sem ela (as mutações são
corridas pelo orquestrador): arredondamento por excesso, atomicidade da
reserva, validade da lease, validação fechada da resposta, não repetir
404/409 em laço, paridade do modo inativo.
"""

from __future__ import annotations

import inspect
import json
import random
import sqlite3
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

import httpx

import sincronizar
import test_sincronizar as ts
from nucleo import agente_http, credito, registo
from nucleo.custo import PRECOS, custo_estimado

T0 = datetime(2026, 10, 8, 12, 0, 0, tzinfo=timezone.utc)
MIN = timedelta(minutes=1)
EXPIRA = T0 + 30 * MIN

CFG = SimpleNamespace(fornecedor_ia="anthropic", modelo="claude-sonnet-5",
                      regime="ensaio")
CFG_DESCONHECIDO = SimpleNamespace(fornecedor_ia="outro", modelo="modelo-x",
                                   regime="ensaio")
# Sonnet: 1000 * 3,00 + 100 * 15,00 = 4500 micros por chamada.
USO = {"entrada": 1000, "saida": 100}
POR_CHAMADA = 4500


def lease_json(seq: int = 1, montante: int = 500_000,
               expira: datetime | None = None) -> dict:
    return {"lease_seq": seq, "montante_micros": montante,
            "moeda_comercial": "USD", "expira_em": credito.iso(expira or EXPIRA)}


def corpo(seq: int, micros: int) -> dict:
    """O reporte utilizacao/1 escrito À MÃO: se o contrato mudar, falha."""
    return {"tipo": "utilizacao/1", "lease_seq": seq,
            "custo_fornecedor_micros": micros, "moeda_fornecedor": "USD",
            "custo_comercial_micros": micros, "tarifa_id": "beta-1-para-1"}


# ─────────────────────────────────────────────────────────────────────────────
# Micros
# ─────────────────────────────────────────────────────────────────────────────


class Micros(unittest.TestCase):

    def test_arredonda_sempre_por_excesso(self) -> None:
        for dolares, esperado in ((0.412, 412_000), (1e-7, 1), (0.0000011, 2),
                                  (0.0, 0), (0.1, 100_000), (0.2, 200_000),
                                  (2, 2_000_000), (0.0045, 4500)):
            with self.subTest(dolares=dolares):
                self.assertEqual(credito.dolares_para_micros(dolares), esperado)

    def test_recusa_negativo_nao_finito_e_bool(self) -> None:
        for mau in (-0.1, -1, float("nan"), float("inf"), float("-inf"),
                    True, False, "1.0", None):
            with self.subTest(mau=mau):
                with self.assertRaises(ValueError):
                    credito.dolares_para_micros(mau)

    def test_soma_em_inteiros_e_nao_em_float(self) -> None:
        # 0.1 + 0.2 em float é 0.30000000000000004, e o teto da soma daria
        # 300001: somam-se micros inteiros linha a linha.
        linhas = [("anthropic", "claude-sonnet-5", 0.1),
                  ("anthropic", "claude-sonnet-5", 0.2)]
        self.assertEqual(credito.medir_lease(linhas), 300_000)
        self.assertEqual(credito.medir_lease([]), 0)

    def test_par_nao_tarifavel_falha_fechado_nunca_zero(self) -> None:
        self.assertIsNone(credito.custo_maximo_micros(CFG_DESCONHECIDO, 1000, 100))
        self.assertIsNone(credito.custo_real_micros("outro", "modelo-x", USO))
        self.assertIsNone(credito.medir_lease([("outro", "modelo-x", 0.0)]))
        self.assertIsNone(credito.medir_lease([("anthropic", "claude-sonnet-5", None)]))
        self.assertIsNone(credito.medir_lease([("anthropic", "claude-sonnet-5", 0.1),
                                               ("outro", "modelo-x", 0.0)]))

    def test_id_datado_do_haiku_e_tarifavel(self) -> None:
        cfg = SimpleNamespace(fornecedor_ia="anthropic",
                              modelo="claude-haiku-4-5-20251001")
        # 1000 * 1,00 * 2 + 100 * 5,00 = 2500, mais 1 de folga.
        self.assertEqual(credito.custo_maximo_micros(cfg, 1000, 100), 2501)

    def test_custo_maximo_do_sonnet(self) -> None:
        # cache_escrita 2,0 é o pior caso: 6 micros por token de entrada.
        self.assertEqual(credito.custo_maximo_micros(CFG, 1000, 100), 7501)

    def test_cache_escrita_e_o_pior_caso_da_entrada(self) -> None:
        opus = SimpleNamespace(fornecedor_ia="anthropic", modelo="claude-opus-5")
        # 1000 * 5,00 * 2,0 = 10000 (e não 5000), mais 1.
        self.assertEqual(credito.custo_maximo_micros(opus, 1000, 0), 10_001)
        self.assertEqual(credito.custo_maximo_micros(opus, 0, 0), 1)

    def test_tokens_invalidos_sao_erro_de_programacao(self) -> None:
        for mau in (-1, True, 1.5, "10", None):
            with self.subTest(mau=mau):
                with self.assertRaises(ValueError):
                    credito.custo_maximo_micros(CFG, mau, 10)
                with self.assertRaises(ValueError):
                    credito.custo_maximo_micros(CFG, 10, mau)

    def test_propriedade_o_teto_nunca_fica_abaixo_do_custo_real(self) -> None:
        rnd = random.Random(20261008)
        for fornecedor, modelo in PRECOS:
            cfg = SimpleNamespace(fornecedor_ia=fornecedor, modelo=modelo)
            for _ in range(300):
                total = rnd.randint(0, 250_000)
                escrita = rnd.randint(0, total)
                leitura = rnd.randint(0, total - escrita)
                uso = {"entrada": total - escrita - leitura,
                       "cache_escrita": escrita, "cache_leitura": leitura,
                       "saida": rnd.randint(0, 64_000)}
                teto = credito.custo_maximo_micros(cfg, total, uso["saida"])
                real = custo_estimado(fornecedor, modelo, uso)
                with self.subTest(modelo=modelo, uso=uso):
                    self.assertGreaterEqual(teto, credito.dolares_para_micros(real))
                    self.assertGreaterEqual(teto, real * 1_000_000)
                    self.assertGreaterEqual(
                        teto, credito.custo_real_micros(fornecedor, modelo, uso))

    def test_a_reportar_limita_ao_montante(self) -> None:
        self.assertEqual(credito.a_reportar(1000, 5000), 1000)
        self.assertEqual(credito.a_reportar(9000, 5000), 5000)
        self.assertEqual(credito.a_reportar(None, 5000), 5000)
        self.assertEqual(credito.a_reportar(0, 5000), 0)

    def test_iso_exige_fuso_e_tem_a_forma_do_control_plane(self) -> None:
        self.assertEqual(credito.iso(T0), "2026-10-08T12:00:00.000Z")
        self.assertEqual(credito.iso(T0.replace(microsecond=123_999)),
                         "2026-10-08T12:00:00.123Z")
        with self.assertRaises(ValueError):
            credito.iso(datetime(2026, 10, 8, 12, 0, 0))
        mais_um = datetime(2026, 10, 8, 13, 0, 0, tzinfo=timezone(timedelta(hours=1)))
        self.assertEqual(credito.iso(mais_um), "2026-10-08T12:00:00.000Z")


class ModoCredito(unittest.TestCase):

    def test_ausente_e_inativo(self) -> None:
        self.assertEqual(credito.modo_credito({}), (False, ""))
        self.assertEqual(credito.modo_credito({"AGENT_TOKEN": "x"}), (False, ""))

    def test_so_o_valor_exato_ativo_liga(self) -> None:
        self.assertEqual(credito.modo_credito({"CREDITO_IA": "ativo"}), (True, ""))
        for valor in ("", "1", "sim", "ATIVO", " ativo", "true", "inativo", None):
            with self.subTest(valor=valor):
                modo, causa = credito.modo_credito({"CREDITO_IA": valor})
                self.assertIsNone(modo)
                self.assertEqual(causa, "CREDITO_IA fora da forma")

    def test_nunca_numa_loja_em_client_credentials(self) -> None:
        modo, causa = credito.modo_credito(
            {"CREDITO_IA": "ativo", "SHOPIFY_CLIENT_SECRET": "segredo-xyz"})
        self.assertIsNone(modo)
        self.assertEqual(causa, "CREDITO_IA numa loja em client credentials")
        self.assertNotIn("segredo-xyz", causa)

    def test_loja_estilo_tripat3s_fica_fora(self) -> None:
        self.assertEqual(
            credito.modo_credito({"SHOPIFY_CLIENT_SECRET": "segredo-xyz"}),
            (False, ""))


class ContratoDoFio(unittest.TestCase):

    def test_lease_valida(self) -> None:
        dados = lease_json()
        self.assertEqual(credito.validar_lease(dados, T0), dados)

    def test_limites_da_validade(self) -> None:
        limite = T0 + timedelta(hours=2)
        credito.validar_lease(lease_json(expira=limite), T0)
        for mau in (limite + timedelta(milliseconds=1), T0, T0 - MIN):
            with self.subTest(expira=credito.iso(mau)):
                with self.assertRaises(credito.LeaseInvalida) as cm:
                    credito.validar_lease(lease_json(expira=mau), T0)
                self.assertEqual(cm.exception.causa, "expira_em")

    def test_limites_do_montante(self) -> None:
        credito.validar_lease(lease_json(montante=1), T0)
        credito.validar_lease(lease_json(montante=2_000_000), T0)
        for mau in (0, -1, 2_000_001, 10 ** 15, True, 1.0, "100", None):
            with self.subTest(montante=mau):
                dados = lease_json()
                dados["montante_micros"] = mau
                with self.assertRaises(credito.LeaseInvalida) as cm:
                    credito.validar_lease(dados, T0)
                self.assertEqual(cm.exception.causa, "montante_micros")

    def test_a_causa_nao_leva_o_valor(self) -> None:
        dados = lease_json()
        dados["moeda_comercial"] = "valor-secreto-xyz"
        with self.assertRaises(credito.LeaseInvalida) as cm:
            credito.validar_lease(dados, T0)
        self.assertNotIn("valor-secreto-xyz", str(cm.exception))
        self.assertNotIn("valor-secreto-xyz", repr(cm.exception))

    def test_relogio_sem_fuso_e_erro(self) -> None:
        with self.assertRaises(ValueError):
            credito.validar_lease(lease_json(), datetime(2026, 10, 8, 12, 0, 0))

    def test_corpo_de_utilizacao_tem_exatamente_seis_chaves(self) -> None:
        self.assertEqual(credito.corpo_utilizacao(3, 412_000), corpo(3, 412_000))
        self.assertEqual(len(credito.corpo_utilizacao(3, 0)), 6)
        for lease, micros in ((0.5, 1), (1, -1), (True, 1), (1, True), (1, 1.5)):
            with self.subTest(lease=lease, micros=micros):
                with self.assertRaises(ValueError):
                    credito.corpo_utilizacao(lease, micros)

    def test_resposta_de_utilizacao_e_fechada(self) -> None:
        for bom in ({"estado": "liquidada"}, {"estado": "ja_liquidada"}):
            self.assertTrue(credito.resposta_utilizacao_valida(bom))
        for mau in ({}, {"estado": "outra"}, {"estado": "liquidada", "x": 1},
                    {"ok": True, "estado": "liquidada"}, [], None, "liquidada",
                    {"estado": None}):
            with self.subTest(mau=mau):
                self.assertFalse(credito.resposta_utilizacao_valida(mau))

    def test_deve_reportar(self) -> None:
        base = {"estado": "ativa", "expira_em": credito.iso(EXPIRA),
                "gasto_micros": 0, "montante_micros": 1000, "renovar": 0}
        self.assertFalse(credito.deve_reportar(base, T0))
        self.assertTrue(credito.deve_reportar(base, EXPIRA))
        self.assertTrue(credito.deve_reportar({**base, "gasto_micros": 1000}, T0))
        self.assertTrue(credito.deve_reportar({**base, "renovar": 1}, T0))
        self.assertTrue(credito.deve_reportar({**base, "estado": "a_reportar"}, T0))
        for fechado in ("reportada", "nao_reportavel"):
            self.assertFalse(credito.deve_reportar(
                {**base, "estado": fechado, "renovar": 1}, EXPIRA))


# ─────────────────────────────────────────────────────────────────────────────
# A cópia local da lease: reservar, liquidar, libertar
# ─────────────────────────────────────────────────────────────────────────────


class BaseDb(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.caminho = Path(self.tmp.name) / "assistente.db"
        self.con = registo.abrir_db(self.caminho)
        self.addCleanup(self.con.close)

    def semear(self, seq: int = 1, montante: int = 100_000,
               expira: datetime = EXPIRA) -> None:
        self.assertTrue(registo.guardar_lease_local(
            self.con, seq, montante, "USD", credito.iso(expira), credito.iso(T0)))

    def lease(self, seq: int = 1) -> dict:
        linha = self.con.execute(
            f"SELECT {', '.join(registo.COLUNAS_LEASE)} FROM lease_local "
            "WHERE lease_seq = ?", (seq,)).fetchone()
        return dict(zip(registo.COLUNAS_LEASE, linha))


class Reservas(BaseDb):

    def test_dentro_do_orcamento_passa(self) -> None:
        self.semear()
        r = credito.reservar(self.con, 30_000, agora=T0)
        self.assertEqual(r, credito.Reserva(reserva_id=1, teto_micros=30_000))
        self.assertEqual(self.lease()["em_voo_micros"], 30_000)

    def test_resposta_de_reporte_com_estado_nao_textual_e_invalida_sem_excecao(self) -> None:
        # P2 do review: uma lista ou um objeto em `estado` levantava TypeError
        # ao consultar o frozenset.
        for estado in ([], {}, [1], None, 1, True, {"a": 1}):
            self.assertFalse(
                credito.resposta_utilizacao_valida({"estado": estado}), repr(estado))
        self.assertTrue(credito.resposta_utilizacao_valida({"estado": "liquidada"}))

    def test_migracao_concorrente_da_coluna_reserva_id_nao_falha(self) -> None:
        # P2 do review: dois processos a abrir a mesma base antiga viam ambos a
        # coluna em falta, e o segundo ALTER dava `duplicate column name`. O
        # proxy faz o PRAGMA mentir uma vez (a coluna parece ausente) numa base
        # que já a tem: o ALTER duplicado tem de ser tolerado.
        import sqlite3

        class Mentirosa:
            def __init__(self, real: sqlite3.Connection) -> None:
                self._real = real
                self.mentiu = False

            def __getattr__(self, nome: str):
                return getattr(self._real, nome)

            def execute(self, sql: str, *args):
                cur = self._real.execute(sql, *args)
                if sql.strip().startswith("PRAGMA table_info(consumo)") and not self.mentiu:
                    self.mentiu = True
                    linhas = [l for l in cur.fetchall() if l[1] != "reserva_id"]
                    return iter(linhas)
                return cur

        caminho = Path(self.tmp.name) / "corrida.db"
        registo.abrir_db(caminho).close()  # já migrada, com reserva_id
        verdadeira = sqlite3.connect
        proxies: list[Mentirosa] = []

        def ligar(*a, **k):
            m = Mentirosa(verdadeira(*a, **k))
            proxies.append(m)
            return m

        with mock.patch.object(registo.sqlite3, "connect", ligar):
            con = registo.abrir_db(caminho)  # não pode levantar
        self.assertTrue(proxies[0].mentiu)
        colunas = {l[1] for l in con.execute("PRAGMA table_info(consumo)")}
        self.assertIn("reserva_id", colunas)
        con.close()

    def test_duas_reservas_do_mesmo_tamanho_tem_identidade_propria(self) -> None:
        # P1 do review: sem identidade por reserva, liquidar DUAS vezes a primeira
        # consumia o em_voo da segunda (o total chegava), e a liquidação legítima
        # da segunda falhava depois.
        self.semear()
        a = credito.reservar(self.con, 30_000, agora=T0)
        b = credito.reservar(self.con, 30_000, agora=T0)
        self.assertEqual(a, b, "iguais pelo contrato (lease + teto)...")
        self.assertNotEqual(a.id_local, b.id_local, "...mas distintas pela identidade local")
        credito.liquidar(self.con, a, 10_000)
        with self.assertRaises(credito.ErroCredito) as cm:
            credito.liquidar(self.con, a, 10_000)
        self.assertEqual(str(cm.exception), "reserva-desconhecida")
        with self.assertRaises(credito.ErroCredito):
            credito.libertar(self.con, a)
        # A segunda continua em voo e liquida-se normalmente.
        self.assertEqual(self.lease()["em_voo_micros"], 30_000)
        credito.liquidar(self.con, b, 5_000)
        estado = self.lease()
        self.assertEqual((estado["em_voo_micros"], estado["gasto_micros"]), (0, 15_000))

    def test_uma_reserva_sem_identidade_ou_forjada_nao_liquida_nada(self) -> None:
        self.semear()
        real = credito.reservar(self.con, 30_000, agora=T0)
        for forjada in (credito.Reserva(reserva_id=1, teto_micros=30_000),
                        credito.Reserva(reserva_id=1, teto_micros=30_000, id_local=999),
                        credito.Reserva(reserva_id=1, teto_micros=29_999, id_local=real.id_local)):
            with self.assertRaises(credito.ErroCredito):
                credito.liquidar(self.con, forjada, 1)
            with self.assertRaises(credito.ErroCredito):
                credito.libertar(self.con, forjada)
        self.assertEqual(self.lease()["em_voo_micros"], 30_000)
        credito.libertar(self.con, real)
        self.assertEqual(self.lease()["em_voo_micros"], 0)

    def test_o_orcamento_exato_passa_e_um_micro_a_mais_nao(self) -> None:
        self.semear()
        self.assertIsInstance(credito.reservar(self.con, 100_000, agora=T0),
                              credito.Reserva)
        self.assertEqual(credito.reservar(self.con, 1, agora=T0),
                         credito.Recusa("sem-orcamento"))

    def test_acima_do_orcamento_nao_e_marca_renovar(self) -> None:
        self.semear()
        self.assertEqual(credito.reservar(self.con, 100_001, agora=T0),
                         credito.Recusa("sem-orcamento"))
        estado = self.lease()
        self.assertEqual((estado["em_voo_micros"], estado["renovar"]), (0, 1))

    def test_lease_expirada_nao(self) -> None:
        self.semear()
        for agora in (EXPIRA, EXPIRA + MIN):
            with self.subTest(agora=credito.iso(agora)):
                self.assertEqual(credito.reservar(self.con, 1000, agora=agora),
                                 credito.Recusa("lease-expirada"))
        # um instante antes da expiração ainda serve.
        self.assertIsInstance(
            credito.reservar(self.con, 1000, agora=EXPIRA - timedelta(milliseconds=1)),
            credito.Reserva)
        self.assertEqual(self.lease()["em_voo_micros"], 1000)

    def test_sem_lease_nao(self) -> None:
        self.assertEqual(credito.reservar(self.con, 1000, agora=T0),
                         credito.Recusa("sem-lease"))

    def test_lease_a_reportar_ou_fechada_nao_serve(self) -> None:
        self.semear()
        self.assertTrue(registo.congelar_reporte(
            self.con, 1, credito.iso(T0), lambda linhas: 0))
        self.assertEqual(credito.reservar(self.con, 1000, agora=T0),
                         credito.Recusa("sem-lease"))

    def test_nao_tarifavel_e_teto_invalido(self) -> None:
        self.semear()
        self.assertEqual(credito.reservar(self.con, None, agora=T0),
                         credito.Recusa("nao-tarifavel"))
        for mau in (0, -5, True, 1.5, "10"):
            with self.subTest(teto=mau):
                with self.assertRaises(ValueError):
                    credito.reservar(self.con, mau, agora=T0)
        self.assertEqual(self.lease()["em_voo_micros"], 0)

    def test_os_motivos_sao_so_os_quatro(self) -> None:
        self.assertEqual(credito.MOTIVOS, ("sem-lease", "lease-expirada",
                                           "sem-orcamento", "nao-tarifavel"))

    def test_duas_reservas_que_juntas_excedem_so_a_primeira_passa(self) -> None:
        self.semear()
        primeira = credito.reservar(self.con, 60_000, agora=T0)
        segunda = credito.reservar(self.con, 60_000, agora=T0)
        self.assertIsInstance(primeira, credito.Reserva)
        self.assertEqual(segunda, credito.Recusa("sem-orcamento"))
        self.assertEqual(self.lease()["em_voo_micros"], 60_000)

    def test_libertar_devolve_o_orcamento(self) -> None:
        self.semear()
        r = credito.reservar(self.con, 60_000, agora=T0)
        credito.libertar(self.con, r)
        estado = self.lease()
        self.assertEqual((estado["em_voo_micros"], estado["gasto_micros"]), (0, 0))
        self.assertIsInstance(credito.reservar(self.con, 100_000, agora=T0),
                              credito.Reserva)

    def test_liquidar_abaixo_do_reservado_devolve_a_folga(self) -> None:
        self.semear()
        r = credito.reservar(self.con, 60_000, agora=T0)
        credito.liquidar(self.con, r, 10_000)
        estado = self.lease()
        self.assertEqual((estado["em_voo_micros"], estado["gasto_micros"]),
                         (0, 10_000))
        self.assertIsInstance(credito.reservar(self.con, 90_000, agora=T0),
                              credito.Reserva)
        self.assertEqual(credito.reservar(self.con, 1, agora=T0),
                         credito.Recusa("sem-orcamento"))

    def test_custo_real_acima_do_reservado_fica_registado_e_fecha_o_orcamento(self) -> None:
        self.semear()
        r = credito.reservar(self.con, 30_000, agora=T0)
        credito.liquidar(self.con, r, 120_000)
        estado = self.lease()
        self.assertEqual((estado["em_voo_micros"], estado["gasto_micros"]),
                         (0, 120_000))
        self.assertEqual(credito.reservar(self.con, 1, agora=T0),
                         credito.Recusa("sem-orcamento"))

    def test_uma_reserva_liquida_se_ou_liberta_se_uma_so_vez(self) -> None:
        self.semear()
        r = credito.reservar(self.con, 30_000, agora=T0)
        credito.liquidar(self.con, r, 1000)
        for operacao in (lambda: credito.liquidar(self.con, r, 1000),
                         lambda: credito.libertar(self.con, r)):
            with self.assertRaises(credito.ErroCredito) as cm:
                operacao()
            self.assertEqual(str(cm.exception), "reserva-desconhecida")
        self.assertEqual(self.lease()["gasto_micros"], 1000)

    def test_liquidar_com_custo_invalido_e_erro_de_programacao(self) -> None:
        self.semear()
        r = credito.reservar(self.con, 30_000, agora=T0)
        for mau in (-1, True, 1.5, None):
            with self.subTest(custo=mau):
                with self.assertRaises(ValueError):
                    credito.liquidar(self.con, r, mau)
        self.assertEqual(self.lease()["em_voo_micros"], 30_000)

    def test_a_reserva_e_a_lease_seq(self) -> None:
        self.semear(seq=42)
        r = credito.reservar(self.con, 1000, agora=T0)
        self.assertEqual(r.reserva_id, 42)

    def test_oito_threads_nunca_excedem_a_lease(self) -> None:
        self.semear(montante=100_000)
        barreira = threading.Barrier(8)
        resultados: list = []
        erros: list[str] = []

        def tentar() -> None:
            con = sqlite3.connect(self.caminho, timeout=30)
            try:
                barreira.wait(timeout=30)
                resultados.append(credito.reservar(con, 30_000, agora=T0))
            except BaseException as e:  # noqa: BLE001 — o teste regista tudo
                erros.append(repr(e))
            finally:
                con.close()

        fios = [threading.Thread(target=tentar) for _ in range(8)]
        for fio in fios:
            fio.start()
        for fio in fios:
            fio.join(timeout=60)
        self.assertEqual(erros, [])
        passaram = [r for r in resultados if isinstance(r, credito.Reserva)]
        self.assertEqual(len(resultados), 8)
        self.assertEqual(len(passaram), 3)
        self.assertEqual(self.lease()["em_voo_micros"], 90_000)

    def test_base_ocupada_levanta_erro_e_nada_muda(self) -> None:
        self.semear()
        a = sqlite3.connect(self.caminho)
        b = sqlite3.connect(self.caminho)
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        a.execute("BEGIN IMMEDIATE")
        b.execute("PRAGMA busy_timeout = 50")
        with self.assertRaises(credito.ErroCredito):
            credito.reservar(b, 1000, agora=T0)
        self.assertFalse(b.in_transaction)
        a.rollback()
        self.assertEqual(self.lease()["em_voo_micros"], 0)
        self.assertIsInstance(credito.reservar(b, 1000, agora=T0), credito.Reserva)

    def test_transacao_aberta_na_ligacao_e_recusada(self) -> None:
        self.semear()
        self.con.execute("INSERT INTO meta (chave, valor) VALUES ('t', 'v')")
        with self.assertRaises(credito.ErroCredito):
            credito.reservar(self.con, 1000, agora=T0)
        self.con.rollback()
        self.assertEqual(self.lease()["em_voo_micros"], 0)

    def test_a_guarda_e_uma_escrita_condicional_numa_transacao_imediata(self) -> None:
        """Fio de alerta: ler-depois-escrever deixaria duas reservas passarem."""
        fonte = inspect.getsource(registo.reservar_na_lease)
        self.assertIn("montante_micros - gasto_micros - em_voo_micros >=", fonte)
        self.assertIn("_imediata(con)", fonte)
        self.assertIn("expira_em > ?", fonte)
        self.assertIn("BEGIN IMMEDIATE", inspect.getsource(registo._imediata))


class PrimitivasDaLease(BaseDb):

    def test_uma_so_lease_viva_e_seq_monotono(self) -> None:
        self.semear(seq=5)
        # Há uma viva: nenhuma outra entra, mesmo com seq maior.
        self.assertFalse(registo.guardar_lease_local(
            self.con, 6, 1000, "USD", credito.iso(EXPIRA), credito.iso(T0)))
        self.assertTrue(registo.congelar_reporte(
            self.con, 5, credito.iso(T0), lambda linhas: 0))
        # a_reportar ainda é viva.
        self.assertFalse(registo.guardar_lease_local(
            self.con, 6, 1000, "USD", credito.iso(EXPIRA), credito.iso(T0)))
        self.assertTrue(registo.fechar_lease_local(
            self.con, 5, "reportada", "liquidada", credito.iso(T0)))
        for seq in (5, 4, 1):
            with self.subTest(seq=seq):
                self.assertFalse(registo.guardar_lease_local(
                    self.con, seq, 1000, "USD", credito.iso(EXPIRA), credito.iso(T0)))
        self.assertTrue(registo.guardar_lease_local(
            self.con, 6, 1000, "USD", credito.iso(EXPIRA), credito.iso(T0)))
        self.assertEqual(registo.lease_local_viva(self.con)["lease_seq"], 6)

    def test_congelar_espera_pelas_reservas_em_voo_dentro_da_margem(self) -> None:
        self.semear()
        credito.reservar(self.con, 1000, agora=T0)
        corte_antes = credito.iso(EXPIRA - MIN)
        corte_depois = credito.iso(EXPIRA + MIN)
        self.assertFalse(registo.congelar_reporte(
            self.con, 1, corte_antes, lambda linhas: 7))
        self.assertEqual(self.lease()["estado"], "ativa")
        self.assertTrue(registo.congelar_reporte(
            self.con, 1, corte_depois, lambda linhas: 7))
        estado = self.lease()
        self.assertEqual((estado["estado"], estado["reportado_micros"]),
                         ("a_reportar", 7))
        # congelado é congelado: uma segunda vez não muda o valor.
        self.assertFalse(registo.congelar_reporte(
            self.con, 1, corte_depois, lambda linhas: 99))
        self.assertEqual(self.lease()["reportado_micros"], 7)

    def test_congelar_mede_o_consumo_da_lease_e_so_dela(self) -> None:
        self.semear(seq=2)
        registo.registar_consumo(self.con, "passagem", CFG, USO, reserva_id=2)
        registo.registar_consumo(self.con, "passagem", CFG, USO, reserva_id=2)
        registo.registar_consumo(self.con, "passagem", CFG, USO, reserva_id=3)
        registo.registar_consumo(self.con, "aquecer", CFG, USO)
        vistas: list = []

        def medir(linhas: list) -> int:
            vistas.extend(linhas)
            return credito.medir_lease(linhas)

        self.assertTrue(registo.congelar_reporte(
            self.con, 2, credito.iso(T0), medir))
        self.assertEqual(len(vistas), 2)
        self.assertEqual(self.lease(2)["reportado_micros"], 2 * POR_CHAMADA)

    def test_fechar_so_a_partir_de_a_reportar(self) -> None:
        self.semear()
        self.assertFalse(registo.fechar_lease_local(
            self.con, 1, "reportada", "liquidada", credito.iso(T0)))
        with self.assertRaises(ValueError):
            registo.fechar_lease_local(self.con, 1, "ativa", "x", credito.iso(T0))
        with self.assertRaises(ValueError):
            registo.fechar_lease_local(self.con, 1, "a_reportar", "x", credito.iso(T0))
        self.assertEqual(self.lease()["estado"], "ativa")

    def test_uma_excecao_dentro_da_transacao_desfaz_tudo(self) -> None:
        self.semear()

        def rebenta(linhas: list) -> int:
            raise RuntimeError("falhou")

        with self.assertRaises(RuntimeError):
            registo.congelar_reporte(self.con, 1, credito.iso(T0), rebenta)
        self.assertFalse(self.con.in_transaction)
        self.assertEqual(self.lease()["estado"], "ativa")


# ─────────────────────────────────────────────────────────────────────────────
# Migração aditiva e consumo
# ─────────────────────────────────────────────────────────────────────────────

CONSUMO_ANTIGO = """
CREATE TABLE consumo (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    em                TEXT NOT NULL,
    ferramenta        TEXT NOT NULL,
    fornecedor_modelo TEXT,
    modelo            TEXT,
    entrada           INTEGER,
    saida             INTEGER,
    cache_escrita     INTEGER,
    cache_leitura     INTEGER,
    chamadas          INTEGER,
    latencia_ms       INTEGER,
    custo_estimado    REAL,
    regime            TEXT
);
"""
COLUNAS_ANTIGAS = ("id, em, ferramenta, fornecedor_modelo, modelo, entrada, "
                   "saida, cache_escrita, cache_leitura, chamadas, latencia_ms, "
                   "custo_estimado, regime")


class Migracao(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.caminho = Path(self.tmp.name) / "estado" / "assistente.db"
        self.caminho.parent.mkdir()

    def criar_antiga(self) -> None:
        con = sqlite3.connect(self.caminho)
        con.executescript(CONSUMO_ANTIGO)
        con.executemany(
            "INSERT INTO consumo (em, ferramenta, fornecedor_modelo, modelo, "
            "entrada, saida, cache_escrita, cache_leitura, chamadas, "
            "latencia_ms, custo_estimado, regime) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [("2026-09-01T10:00:00Z", "aquecer", "anthropic", "claude-sonnet-5",
              100, 10, 0, 0, 1, 5, 0.00045, "ensaio"),
             ("2026-09-02T10:00:00Z", "eval", "anthropic", "claude-sonnet-5",
              200, 20, 50, 10, 2, 7, 0.0009, "ensaio")])
        con.commit()
        con.close()

    def linhas_antigas(self, con: sqlite3.Connection) -> list:
        return con.execute(
            f"SELECT {COLUNAS_ANTIGAS} FROM consumo ORDER BY id").fetchall()

    def test_base_antiga_migra_sem_perder_nada(self) -> None:
        self.criar_antiga()
        leitura = registo.abrir_db_para_leitura(self.caminho)
        antes = self.linhas_antigas(leitura)
        por_ferramenta = registo.consumo_por_ferramenta(leitura)
        leitura.close()
        self.assertEqual(len(antes), 2)

        con = registo.abrir_db(self.caminho)
        self.addCleanup(con.close)
        colunas = {linha[1] for linha in con.execute("PRAGMA table_info(consumo)")}
        self.assertIn("reserva_id", colunas)
        tabelas = {linha[0] for linha in con.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
        self.assertIn("lease_local", tabelas)
        self.assertEqual(self.linhas_antigas(con), antes)
        self.assertEqual(
            con.execute("SELECT reserva_id FROM consumo").fetchall(),
            [(None,), (None,)])
        self.assertEqual(registo.consumo_por_ferramenta(con), por_ferramenta)

    def test_base_migrada_reabre_se_igual(self) -> None:
        self.criar_antiga()
        registo.abrir_db(self.caminho).close()

        def instantaneo() -> tuple:
            con = sqlite3.connect(self.caminho)
            try:
                return (
                    sorted(con.execute(
                        "SELECT type, name, sql FROM sqlite_master").fetchall(),
                        key=lambda linha: (linha[0], linha[1])),
                    con.execute("SELECT * FROM consumo ORDER BY id").fetchall(),
                    con.execute("SELECT * FROM lease_local").fetchall(),
                )
            finally:
                con.close()

        primeiro = instantaneo()
        registo.abrir_db(self.caminho).close()
        self.assertEqual(instantaneo(), primeiro)

    def test_base_nova_tem_as_duas_adicoes(self) -> None:
        con = registo.abrir_db(self.caminho)
        self.addCleanup(con.close)
        self.assertIn("reserva_id", {
            linha[1] for linha in con.execute("PRAGMA table_info(consumo)")})
        self.assertEqual(
            [linha[1] for linha in con.execute("PRAGMA table_info(lease_local)")],
            list(registo.COLUNAS_LEASE))

    def test_registar_consumo_com_e_sem_reserva(self) -> None:
        con = registo.abrir_db(self.caminho)
        self.addCleanup(con.close)
        registo.registar_consumo(con, "aquecer", CFG, USO)
        registo.registar_consumo(con, "passagem", CFG, USO, reserva_id=7,
                                 origem="email")
        self.assertEqual(
            con.execute("SELECT ferramenta, origem, reserva_id FROM consumo "
                        "ORDER BY id").fetchall(),
            [("aquecer", "ferramenta", None), ("passagem", "email", 7)])

    def test_registar_consumo_se_houver_base_continua_sem_reserva(self) -> None:
        registo.abrir_db(self.caminho).close()
        self.assertTrue(registo.registar_consumo_se_houver_base(
            self.caminho, "eval", CFG, USO))
        con = sqlite3.connect(self.caminho)
        try:
            self.assertEqual(
                con.execute("SELECT reserva_id FROM consumo").fetchall(),
                [(None,)])
        finally:
            con.close()


# ─────────────────────────────────────────────────────────────────────────────
# O sincronizador — a fase de crédito
# ─────────────────────────────────────────────────────────────────────────────


class BaseCredito(ts.BaseLoja):
    """Uma loja provisionada no modo de crédito, com a assistente.db criada
    (como depois de a passagem ter corrido) e o relógio da fase fixo."""

    def setUp(self) -> None:
        super().setUp()
        with open("env/loja-x.env", "a", encoding="utf-8") as f:
            f.write("CREDITO_IA=ativo\n")
        self.agora = T0
        mock.patch.object(sincronizar, "_agora",
                          side_effect=lambda: self.agora).start()
        self.caminho_db = Path("estado/loja-x/assistente.db")
        registo.abrir_db(self.caminho_db).close()

    # ── utilitários ──────────────────────────────────────────────────────

    def consultar(self, sql: str, *args: object) -> list:
        con = sqlite3.connect(self.caminho_db)
        try:
            return con.execute(sql, args).fetchall()
        finally:
            con.close()

    def com_base(self):  # noqa: ANN201
        con = registo.abrir_db(self.caminho_db)
        self.addCleanup(con.close)
        return con

    def semear(self, seq: int = 1, montante: int = 500_000,
               expira: datetime = EXPIRA) -> None:
        con = self.com_base()
        self.assertTrue(registo.guardar_lease_local(
            con, seq, montante, "USD", credito.iso(expira), credito.iso(T0)))
        con.close()

    def gastar(self, seq: int, vezes: int = 1, cfg: object = CFG) -> None:
        con = self.com_base()
        for _ in range(vezes):
            registo.registar_consumo(con, "passagem", cfg, USO, reserva_id=seq)
        con.close()

    def estado_da(self, seq: int) -> str:
        return self.consultar(
            "SELECT estado FROM lease_local WHERE lease_seq = ?", seq)[0][0]

    def linha_da(self, seq: int) -> tuple:
        return self.consultar(
            "SELECT estado, reportado_micros, motivo, gasto_micros, "
            "em_voo_micros, renovar FROM lease_local WHERE lease_seq = ?",
            seq)[0]

    def leases(self) -> list:
        return self.consultar("SELECT lease_seq FROM lease_local ORDER BY 1")

    def pedidos_de(self, caminho: str) -> list:
        return [c for m, p, c in self.canal.pedidos if p == caminho]

    def liquidada(self) -> httpx.Response:
        return httpx.Response(200, json={"estado": "liquidada"})

    def lease_expirada_com_consumo(self, seq: int = 3, vezes: int = 2,
                                   montante: int = 500_000) -> None:
        self.semear(seq, montante)
        self.gastar(seq, vezes)
        self.agora = EXPIRA + MIN


class PedirLease(BaseCredito):

    def test_sem_lease_pede_e_grava(self) -> None:
        self.canal.programar("GET", "/v1/lease", httpx.Response(200, json=lease_json()))
        self.assertEqual(self.main(), 0)
        self.assertEqual([(m, p) for m, p, _ in self.canal.pedidos], [
            ("POST", "/v1/estado"), ("GET", "/v1/comandos"), ("GET", "/v1/lease")])
        self.assertEqual(
            self.consultar("SELECT lease_seq, montante_micros, moeda, expira_em, "
                           "estado FROM lease_local"),
            [(1, 500_000, "USD", credito.iso(EXPIRA), "ativa")])
        self.assertIn("sincronizar.credito_lease", self.eventos())

    def test_204_nao_grava_e_regista_sem_credito(self) -> None:
        self.canal.programar("GET", "/v1/lease", httpx.Response(204))
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.leases(), [])
        self.assertIn("sincronizar.credito_sem_credito", self.eventos())

    def test_resposta_invalida_e_recusada_sem_efeitos(self) -> None:
        base = lease_json()

        def sem(chave: str) -> dict:
            return {k: v for k, v in base.items() if k != chave}

        variantes = {
            "chave a mais": {**base, "extra": 1},
            "sem lease_seq": sem("lease_seq"),
            "sem montante": sem("montante_micros"),
            "sem moeda": sem("moeda_comercial"),
            "sem expira_em": sem("expira_em"),
            "seq bool": {**base, "lease_seq": True},
            "seq zero": {**base, "lease_seq": 0},
            "seq float": {**base, "lease_seq": 1.0},
            "seq acima do inteiro seguro": {**base, "lease_seq": 2 ** 53},
            "montante float": {**base, "montante_micros": 500_000.0},
            "montante bool": {**base, "montante_micros": True},
            "montante zero": {**base, "montante_micros": 0},
            "montante negativo": {**base, "montante_micros": -1},
            "montante absurdo": {**base, "montante_micros": 2_000_001},
            "moeda EUR": {**base, "moeda_comercial": "EUR"},
            "moeda minuscula": {**base, "moeda_comercial": "usd"},
            "data sem ms": {**base, "expira_em": "2026-10-08T12:30:00Z"},
            "data fora da forma": {**base, "expira_em": "amanha"},
            "data com offset": {**base, "expira_em": "2026-10-08T12:30:00.000+00:00"},
            "data inexistente": {**base, "expira_em": "2026-13-45T12:30:00.000Z"},
            "data no passado": {**base, "expira_em": credito.iso(T0 - MIN)},
            "data igual a agora": {**base, "expira_em": credito.iso(T0)},
            "data a mais de 2 h": {
                **base, "expira_em": credito.iso(T0 + timedelta(hours=2, seconds=1))},
            "data nao e texto": {**base, "expira_em": 1760000000},
        }
        respostas = {nome: httpx.Response(200, json=dados)
                     for nome, dados in variantes.items()}
        respostas["lista"] = httpx.Response(200, json=[base])
        respostas["json invalido"] = httpx.Response(200, content=b"nao-e-json")
        respostas["bytes invalidos"] = httpx.Response(200, content=b"\xff\xfe\x00")
        for nome, resposta in respostas.items():
            with self.subTest(variante=nome):
                self.canal.programar("GET", "/v1/lease", resposta)
                self.assertEqual(self.main(), 1)
                self.assertEqual(self.leases(), [])
        self.assertIn("sincronizar.credito_lease_invalida", self.eventos())

    def test_lease_viva_nao_expirada_nao_pede_nem_reporta(self) -> None:
        self.semear()
        self.gastar(1)
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.pedidos_de("/v1/lease"), [])
        self.assertEqual(self.pedidos_de("/v1/utilizacao"), [])
        self.assertEqual(self.estado_da(1), "ativa")

    def test_lease_com_seq_nao_monotono_e_recusada(self) -> None:
        self.semear(seq=5)
        self.agora = EXPIRA + MIN
        self.canal.programar("POST", "/v1/utilizacao", self.liquidada())
        self.canal.programar("GET", "/v1/lease", httpx.Response(
            200, json=lease_json(seq=5, expira=self.agora + 30 * MIN)))
        self.assertEqual(self.main(), 1)
        self.assertEqual(self.estado_da(5), "reportada")
        self.assertEqual(self.leases(), [(5,)])
        self.assertIn("sincronizar.credito_lease_recusada_localmente", self.eventos())

    def test_erros_de_pedido_da_lease(self) -> None:
        casos = ((httpx.Response(401), 2), (httpx.Response(403), 2),
                 (httpx.Response(400), 2), (httpx.Response(503), 1),
                 (agente_http.ErroTransporte("rede"), 1))
        for resposta, saida in casos:
            with self.subTest(resposta=repr(resposta)):
                self.canal.programar("GET", "/v1/lease", resposta)
                self.assertEqual(self.main(), saida)
                self.assertEqual(self.leases(), [])


class ReportarLease(BaseCredito):

    def test_lease_expirada_com_consumo_reporta_o_corpo_exato(self) -> None:
        self.lease_expirada_com_consumo(seq=3, vezes=2)
        self.canal.programar("POST", "/v1/utilizacao", self.liquidada())
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.pedidos_de("/v1/utilizacao"),
                         [corpo(3, 2 * POR_CHAMADA)])
        self.assertEqual(self.estado_da(3), "reportada")
        self.assertEqual(len(self.pedidos_de("/v1/lease")), 1)
        self.assertEqual(
            self.consultar("SELECT COUNT(*) FROM consumo WHERE reserva_id = 3"),
            [(2,)])
        self.assertIn("sincronizar.credito_reportado", self.eventos())

    def test_liquidada_e_ja_liquidada_fecham_a_lease(self) -> None:
        for seq, estado in ((1, "liquidada"), (2, "ja_liquidada")):
            with self.subTest(estado=estado):
                self.lease_expirada_com_consumo(seq=seq, vezes=1)
                self.canal.programar("POST", "/v1/utilizacao", httpx.Response(
                    200, json={"estado": estado}))
                self.assertEqual(self.main(), 0)
                self.assertEqual(self.linha_da(seq)[:3],
                                 ("reportada", POR_CHAMADA, estado))
                self.agora = T0  # a seguinte começa de novo no relógio base

    def _recusado(self, status: int, motivo: str) -> None:
        self.lease_expirada_com_consumo(seq=7, vezes=1)
        self.canal.programar("POST", "/v1/utilizacao",
                             httpx.Response(status, json={"erro": "x"}))
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.linha_da(7)[0], "nao_reportavel")
        self.assertEqual(self.linha_da(7)[2], motivo)
        self.assertEqual(
            self.consultar("SELECT COUNT(*) FROM consumo WHERE reserva_id = 7"),
            [(1,)])
        self.assertEqual(len(self.pedidos_de("/v1/utilizacao")), 1)
        # Nunca em laço: as invocações seguintes não voltam a reportar.
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.main(), 0)
        self.assertEqual(len(self.pedidos_de("/v1/utilizacao")), 1)
        self.assertEqual(self.linha_da(7)[0], "nao_reportavel")
        self.assertIn("sincronizar.credito_nao_reportavel", self.eventos())

    def test_409_passa_a_nao_reportavel_e_nao_se_repete(self) -> None:
        self._recusado(409, "reporte-recusado")

    def test_404_passa_a_nao_reportavel_e_nao_se_repete(self) -> None:
        self._recusado(404, "lease-desconhecida")

    def test_rede_e_5xx_deixam_a_reportar_e_reenviam_o_mesmo_corpo(self) -> None:
        falhas = (agente_http.ErroTransporte("rede em baixo"),
                  httpx.Response(503), httpx.Response(500))
        for i, falha in enumerate(falhas):
            seq = 10 + i
            with self.subTest(falha=repr(falha)):
                self.lease_expirada_com_consumo(seq=seq, vezes=1)
                antes_post = len(self.pedidos_de("/v1/utilizacao"))
                antes_get = len(self.pedidos_de("/v1/lease"))
                self.canal.programar("POST", "/v1/utilizacao", falha)
                self.assertEqual(self.main(), 1)
                self.assertEqual(self.estado_da(seq), "a_reportar")
                # Sem fechar a anterior não se pede outra lease.
                self.assertEqual(len(self.pedidos_de("/v1/lease")), antes_get)
                # Consumo que chega depois do congelamento não muda o reporte.
                self.gastar(seq, 1)
                self.canal.programar("POST", "/v1/utilizacao", httpx.Response(
                    200, json={"estado": "ja_liquidada"}))
                self.assertEqual(self.main(), 0)
                self.assertEqual(self.pedidos_de("/v1/utilizacao")[antes_post:],
                                 [corpo(seq, POR_CHAMADA), corpo(seq, POR_CHAMADA)])
                self.assertEqual(self.estado_da(seq), "reportada")
                self.agora = T0

    def test_200_invalido_nao_fecha(self) -> None:
        invalidas = (
            httpx.Response(200, json={"estado": "outra"}),
            httpx.Response(200, json={"estado": "liquidada", "extra": 1}),
            httpx.Response(200, json={}),
            httpx.Response(200, json=["liquidada"]),
            httpx.Response(200, content=b"nao-e-json"),
            httpx.Response(204),
            httpx.Response(201, json={"estado": "liquidada"}),
        )
        for i, resposta in enumerate(invalidas):
            seq = 20 + i
            with self.subTest(i=i):
                self.lease_expirada_com_consumo(seq=seq, vezes=1)
                antes_get = len(self.pedidos_de("/v1/lease"))
                self.canal.programar("POST", "/v1/utilizacao", resposta)
                self.assertEqual(self.main(), 1)
                self.assertEqual(self.estado_da(seq), "a_reportar")
                self.assertEqual(len(self.pedidos_de("/v1/lease")), antes_get)
                # Fecha-se para o caso seguinte começar sem lease viva.
                self.canal.programar("POST", "/v1/utilizacao", self.liquidada())
                self.assertEqual(self.main(), 0)
                self.agora = T0

    def test_401_e_403_sao_exit_2_sem_pedir_lease(self) -> None:
        for i, status in enumerate((401, 403)):
            seq = 30 + i
            with self.subTest(status=status):
                self.lease_expirada_com_consumo(seq=seq, vezes=1)
                antes_get = len(self.pedidos_de("/v1/lease"))
                self.canal.programar("POST", "/v1/utilizacao", httpx.Response(status))
                self.assertEqual(self.main(), 2)
                self.assertEqual(self.estado_da(seq), "a_reportar")
                self.assertEqual(len(self.pedidos_de("/v1/lease")), antes_get)
                self.canal.programar("POST", "/v1/utilizacao", self.liquidada())
                self.assertEqual(self.main(), 0)
                self.agora = T0

    def test_outro_4xx_e_config_e_reenvia_na_invocacao_seguinte(self) -> None:
        self.lease_expirada_com_consumo(seq=1, vezes=1)
        self.canal.programar("POST", "/v1/utilizacao", httpx.Response(400))
        self.assertEqual(self.main(), 2)
        self.assertEqual(self.estado_da(1), "a_reportar")
        self.canal.programar("POST", "/v1/utilizacao", self.liquidada())
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.pedidos_de("/v1/utilizacao"),
                         [corpo(1, POR_CHAMADA)] * 2)

    def test_em_voo_dentro_da_margem_espera_e_fora_reporta(self) -> None:
        self.semear(seq=1)
        con = self.com_base()
        self.assertIsInstance(credito.reservar(con, 1000, agora=T0), credito.Reserva)
        con.close()
        self.agora = EXPIRA + 5 * MIN
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.pedidos_de("/v1/utilizacao"), [])
        self.assertEqual(self.pedidos_de("/v1/lease"), [])
        self.assertEqual(self.estado_da(1), "ativa")
        self.assertIn("sincronizar.credito_reporte_em_espera", self.eventos())
        self.agora = EXPIRA + 16 * MIN
        self.canal.programar("POST", "/v1/utilizacao", self.liquidada())
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.pedidos_de("/v1/utilizacao"), [corpo(1, 0)])
        self.assertEqual(self.estado_da(1), "reportada")

    def test_lease_expirada_sem_consumo_reporta_zero(self) -> None:
        self.semear(seq=4)
        self.agora = EXPIRA + MIN
        self.canal.programar("POST", "/v1/utilizacao", self.liquidada())
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.pedidos_de("/v1/utilizacao"), [corpo(4, 0)])

    def test_lease_esgotada_reporta_antes_de_expirar(self) -> None:
        self.semear(seq=1, montante=2 * POR_CHAMADA)
        con = self.com_base()
        for _ in range(2):
            r = credito.reservar(con, POR_CHAMADA, agora=T0)
            self.assertIsInstance(r, credito.Reserva)
            registo.registar_consumo(con, "passagem", CFG, USO,
                                     reserva_id=r.reserva_id)
            credito.liquidar(con, r, POR_CHAMADA)
        con.close()
        self.canal.programar("POST", "/v1/utilizacao", self.liquidada())
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.pedidos_de("/v1/utilizacao"),
                         [corpo(1, 2 * POR_CHAMADA)])

    def test_lease_marcada_para_renovar_reporta(self) -> None:
        self.semear(seq=1, montante=10_000)
        con = self.com_base()
        self.assertEqual(credito.reservar(con, 20_000, agora=T0),
                         credito.Recusa("sem-orcamento"))
        con.close()
        self.canal.programar("POST", "/v1/utilizacao", self.liquidada())
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.pedidos_de("/v1/utilizacao"), [corpo(1, 0)])
        self.assertEqual(self.estado_da(1), "reportada")

    def test_consumo_acima_do_montante_reporta_o_montante(self) -> None:
        self.lease_expirada_com_consumo(seq=1, vezes=2, montante=5000)
        self.canal.programar("POST", "/v1/utilizacao", self.liquidada())
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.pedidos_de("/v1/utilizacao"), [corpo(1, 5000)])
        # O consumo medido fica todo.
        self.assertEqual(
            self.consultar("SELECT COUNT(*) FROM consumo WHERE reserva_id = 1"),
            [(2,)])
        self.assertIn("sincronizar.credito_reporte_no_teto", self.eventos())

    def test_consumo_nao_tarifavel_reporta_o_montante(self) -> None:
        self.semear(seq=1, montante=5000)
        self.gastar(1, 1, cfg=CFG_DESCONHECIDO)
        self.agora = EXPIRA + MIN
        self.canal.programar("POST", "/v1/utilizacao", self.liquidada())
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.pedidos_de("/v1/utilizacao"), [corpo(1, 5000)])

    def test_no_maximo_um_post_e_um_get_por_invocacao(self) -> None:
        self.lease_expirada_com_consumo(seq=1, vezes=1)
        nova = self.agora + 30 * MIN
        self.canal.programar("POST", "/v1/utilizacao", self.liquidada(),
                             self.liquidada())
        self.canal.programar("GET", "/v1/lease",
                             httpx.Response(200, json=lease_json(2, expira=nova)),
                             httpx.Response(200, json=lease_json(3, expira=nova)))
        self.assertEqual(self.main(), 0)
        self.assertEqual(len(self.pedidos_de("/v1/utilizacao")), 1)
        self.assertEqual(len(self.pedidos_de("/v1/lease")), 1)
        self.assertEqual(self.leases(), [(1,), (2,)])
        self.assertEqual((self.estado_da(1), self.estado_da(2)),
                         ("reportada", "ativa"))

    def test_a_fase_corre_depois_de_estado_e_comandos(self) -> None:
        self.lease_expirada_com_consumo(seq=1, vezes=1)
        self.canal.programar("POST", "/v1/utilizacao", self.liquidada())
        self.main()
        self.assertEqual([(m, p) for m, p, _ in self.canal.pedidos], [
            ("POST", "/v1/estado"), ("GET", "/v1/comandos"),
            ("POST", "/v1/utilizacao"), ("GET", "/v1/lease")])

    def test_estado_com_auth_falhada_nao_corre_a_fase(self) -> None:
        self.lease_expirada_com_consumo(seq=1, vezes=1)
        self.canal.programar("POST", "/v1/estado", httpx.Response(401))
        self.assertEqual(self.main(), 2)
        self.assertEqual(self.pedidos_de("/v1/utilizacao"), [])
        self.assertEqual(self.pedidos_de("/v1/lease"), [])


class SemBase(BaseCredito):

    def test_modo_ativo_sem_base_nao_pede_nada_nem_cria_a_base(self) -> None:
        self.caminho_db.unlink()
        self.assertEqual(self.main(), 0)
        self.assertEqual([(m, p) for m, p, _ in self.canal.pedidos], [
            ("POST", "/v1/estado"), ("GET", "/v1/comandos")])
        self.assertFalse(self.caminho_db.exists())
        self.assertIn("sincronizar.credito_sem_base", self.eventos())

    def test_base_ilegivel_e_local_e_nao_pede_nada(self) -> None:
        with mock.patch.object(registo, "abrir_db",
                               side_effect=sqlite3.DatabaseError("corrompida")):
            self.assertEqual(sincronizar.sincronizar_credito(
                sincronizar.carregar_config_loja()[0], self.canal), "local")
        self.assertEqual(self.pedidos_de("/v1/lease"), [])
        self.assertIn("sincronizar.credito_local_indisponivel", self.eventos())


class Paridade(ts.BaseLoja):
    """Sem o modo de crédito, o sincronizador faz exatamente o que fazia."""

    def test_sem_credito_os_pedidos_sao_os_de_sempre_e_a_base_nao_muda(self) -> None:
        caminho = Path("estado/loja-x/assistente.db")
        registo.abrir_db(caminho).close()
        antes = caminho.read_bytes()
        with mock.patch.object(sincronizar, "sincronizar_credito") as fase:
            self.assertEqual(self.main(), 0)
        fase.assert_not_called()
        self.assertEqual([(m, p) for m, p, _ in self.canal.pedidos], [
            ("POST", "/v1/estado"), ("GET", "/v1/comandos")])
        self.assertEqual(caminho.read_bytes(), antes)

    def test_sem_credito_e_sem_base_nada_e_criado(self) -> None:
        self.assertEqual(self.main(), 0)
        self.assertFalse(Path("estado/loja-x/assistente.db").exists())
        self.assertEqual([(m, p) for m, p, _ in self.canal.pedidos], [
            ("POST", "/v1/estado"), ("GET", "/v1/comandos")])

    def test_a_config_sem_a_chave_fica_fora_do_modo(self) -> None:
        cfg, causa = sincronizar.carregar_config_loja()
        self.assertEqual(causa, "")
        self.assertIs(cfg.credito, False)

    def test_env_estilo_tripat3s_fica_fora(self) -> None:
        with open("env/loja-x.env", "a", encoding="utf-8") as f:
            f.write("SHOPIFY_CLIENT_SECRET=segredo-da-loja-xyz\n")
        cfg, causa = sincronizar.carregar_config_loja()
        self.assertEqual(causa, "")
        self.assertIs(cfg.credito, False)
        with mock.patch.object(sincronizar, "_sincronizar", return_value=0), \
                mock.patch.object(sincronizar, "sincronizar_credito") as fase:
            self.assertEqual(self.main(), 0)
        fase.assert_not_called()

    def test_o_repr_da_config_continua_sem_token(self) -> None:
        cfg, _ = sincronizar.carregar_config_loja()
        self.assertNotIn(ts.AGENT_TOKEN_FALSO, repr(cfg))


class ConfigDoCredito(ts.BaseLoja):

    def setUp(self) -> None:
        super().setUp()
        self.base = Path("env/loja-x.env").read_text(encoding="utf-8")

    def escrever(self, extra: str) -> None:
        Path("env/loja-x.env").write_text(self.base + extra, encoding="utf-8")

    def test_ativo_liga_o_modo(self) -> None:
        self.escrever("CREDITO_IA=ativo\n")
        cfg, causa = sincronizar.carregar_config_loja()
        self.assertEqual(causa, "")
        self.assertIs(cfg.credito, True)

    def test_valor_ambiguo_e_config_invalida_sem_pedidos_e_sem_o_valor(self) -> None:
        for linha in ("CREDITO_IA=valor-secreto-xyz\n", "CREDITO_IA=\n",
                      "CREDITO_IA=1\n", "CREDITO_IA=sim\n", "CREDITO_IA=ATIVO\n",
                      "CREDITO_IA=true\n", "CREDITO_IA\n"):
            with self.subTest(linha=linha):
                self.escrever(linha)
                self.assertEqual(self.main(), 2)
                self.assertEqual(self.canal.pedidos, [])
        self.logs.assert_called_with(
            "sincronizar.config_invalida", causa="CREDITO_IA fora da forma")
        self.assertNotIn("valor-secreto-xyz", self.texto_de_logs())

    def test_credito_junto_de_client_credentials_e_config_invalida(self) -> None:
        self.escrever("CREDITO_IA=ativo\nSHOPIFY_CLIENT_SECRET=segredo-da-loja-xyz\n")
        self.assertEqual(self.main(), 2)
        self.assertEqual(self.canal.pedidos, [])
        self.logs.assert_called_with(
            "sincronizar.config_invalida",
            causa="CREDITO_IA numa loja em client credentials")
        self.assertNotIn("segredo-da-loja-xyz", self.texto_de_logs())


class SegurancaDoCredito(BaseCredito):

    def test_token_e_valores_nunca_em_logs_nem_na_lease_local(self) -> None:
        self.lease_expirada_com_consumo(seq=1, vezes=2, montante=1_234_567)
        self.canal.programar("POST", "/v1/utilizacao", agente_http.ErroTransporte(
            f"rede {ts.AGENT_TOKEN_FALSO} Authorization: Bearer "
            f"{ts.AGENT_TOKEN_FALSO}"))
        self.assertEqual(self.main(), 1)
        self.canal.programar("POST", "/v1/utilizacao", httpx.Response(409))
        self.assertEqual(self.main(), 0)
        logs = self.texto_de_logs()
        self.assertNotIn(ts.AGENT_TOKEN_FALSO, logs)
        self.assertNotIn(f"Bearer {ts.AGENT_TOKEN_FALSO[:8]}", logs)
        self.assertNotIn("1234567", logs)            # o montante
        self.assertNotIn(str(2 * POR_CHAMADA), logs)  # o custo reportado
        dump = repr(self.consultar("SELECT * FROM lease_local")) + repr(
            self.consultar("SELECT * FROM consumo"))
        self.assertNotIn(ts.AGENT_TOKEN_FALSO, dump)
        self.assertIn("sincronizar.transporte", self.eventos())

    def test_o_token_so_vai_no_header_do_canal(self) -> None:
        corpos = json.dumps(self.canal.pedidos)
        self.assertNotIn(ts.AGENT_TOKEN_FALSO, corpos)
        self.lease_expirada_com_consumo(seq=1, vezes=1)
        self.canal.programar("POST", "/v1/utilizacao", self.liquidada())
        self.main()
        self.assertNotIn(ts.AGENT_TOKEN_FALSO, json.dumps(self.canal.pedidos))

    def test_o_modulo_nao_escreve_sql_nem_abre_a_base(self) -> None:
        raiz = Path(__file__).parent
        for nome in ("nucleo/credito.py", "sincronizar.py"):
            fonte = (raiz / nome).read_text(encoding="utf-8")
            for palavra in ("SELECT ", "INSERT ", "UPDATE ", "DELETE ",
                            "CREATE TABLE", "ALTER TABLE", "VACUUM",
                            "sqlite3.connect"):
                with self.subTest(ficheiro=nome, palavra=palavra):
                    self.assertNotIn(palavra, fonte)

    def test_credito_so_importa_custo_e_registo(self) -> None:
        import ast
        raiz = Path(__file__).parent
        arvore = ast.parse((raiz / "nucleo" / "credito.py").read_text(
            encoding="utf-8"))
        do_projeto = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.ImportFrom) and no.module:
                if no.module.partition(".")[0] == "nucleo":
                    do_projeto.add(no.module)
                    if no.module == "nucleo":
                        do_projeto |= {f"nucleo.{a.name}" for a in no.names}
            elif isinstance(no, ast.Import):
                for a in no.names:
                    if a.name.partition(".")[0] == "nucleo":
                        do_projeto.add(a.name)
        self.assertEqual(do_projeto - {"nucleo"},
                         {"nucleo.registo", "nucleo.custo"})


if __name__ == "__main__":
    unittest.main()
