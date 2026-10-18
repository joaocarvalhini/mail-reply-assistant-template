#!/usr/bin/env python3
"""Testes do crédito de IA no runtime (BR-02 e BR-03c).

Cobre `nucleo/credito.py` (micros, teto, reserva atómica, contrato do fio),
as primitivas da cópia local da lease em `nucleo/registo.py` (migração
aditiva incluída), a fase de crédito do sincronizador e o enforcement na
passagem (BR-03c: reservar -> chamar -> liquidar/libertar, `sem-orcamento`).
Sem rede, sem host real, com relógio injetável: o canal é o CanalFalso do
test_sincronizar e o modelo é um dublê.

    python -m unittest test_credito -v

Cada guarda tem pelo menos um teste que falharia sem ela (as mutações são
corridas pelo orquestrador): arredondamento por excesso, atomicidade da
reserva, validade da lease, validação fechada da resposta, não repetir
404/409 em laço, paridade do modo inativo; e, na passagem, reservar antes de
chamar, não chamar sem reserva, o cursor recuado, a atomicidade
consumo+liquidação, libertar na falha, a estimativa conservadora.
"""

from __future__ import annotations

import inspect
import json
import os
import random
import re
import sqlite3
import threading
import unittest
from collections import Counter
from contextlib import ExitStack, nullcontext
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

import httpx

import nucleo.config
import passagem
import sincronizar
import situacao
import test_sincronizar as ts
from comercio.falsa import ShopifyFalsa
from ia.falso import ModeloDeEnsaio
from nucleo import agente_http, credito, registo
from nucleo.config import carregar_config
from nucleo.custo import PRECOS, custo_estimado
from nucleo.modelo import MAX_TOKENS, decidir
# Só funções, classes auxiliares e constantes: importar um TestCase de lá
# voltaria a correr os testes dele aqui.
from test_assistente import (
    BLOQUEADOS,
    ClienteFalso,
    ErroDaApi,
    GraphFalso,
    cfg as cfg_loja,
    encomenda_falsa,
    msg as msg_loja,
)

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
        # Com uma reserva ainda em voo o gasto é desconhecido: reporta-se o
        # montante da lease (o pior caso), nunca menos do medido.
        self.assertEqual((estado["estado"], estado["reportado_micros"]),
                         ("a_reportar", 100_000))
        # congelado é congelado: uma segunda vez não muda o valor.
        self.assertFalse(registo.congelar_reporte(
            self.con, 1, corte_depois, lambda linhas: 99))
        self.assertEqual(self.lease()["reportado_micros"], 100_000)

    def test_congelar_sem_reserva_em_voo_reporta_o_medido(self) -> None:
        self.semear()
        self.assertTrue(registo.congelar_reporte(
            self.con, 1, credito.iso(EXPIRA + MIN), lambda linhas: 7))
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
        # Uma reserva órfã ainda em voo: o gasto é desconhecido, reporta-se o
        # montante da lease e não zero.
        self.assertEqual(self.pedidos_de("/v1/utilizacao"), [corpo(1, 500_000)])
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


# ─────────────────────────────────────────────────────────────────────────────
# A passagem com o crédito ativo (BR-03c)
# ─────────────────────────────────────────────────────────────────────────────

CURSOR0 = "2026-01-01T00:00:00Z"
ESCALAR = {"acao": "escalar", "motivo": "x", "corpo": "", "categoria": "OUTRO"}
# Sonnet: 1000 * 3,00 + 100 * 15,00 = 4500 micros (POR_CHAMADA).
USO_DO_MODELO = {"entrada": 1000, "saida": 100, "cache_escrita": 0,
                 "cache_leitura": 0, "latencia_ms": 12}


class ClienteContado:
    """Dublê do modelo: regista os kwargs de cada chamada e reporta um `uso`
    configurável (um dicionário, ou uma função do número da chamada).

    `durante` corre DENTRO da chamada (depois de a registar), `erro` levanta
    em vez de responder e `texto` devolve o texto em bruto (uma resposta
    ilegível, por exemplo)."""

    modelo = "claude-sonnet-5"

    def __init__(self, resposta: dict | None = None, uso=USO_DO_MODELO, *,
                 texto: str | None = None, erro: Exception | None = None,
                 durante=None) -> None:
        self.pedidos: list[dict] = []
        self._resposta = ESCALAR if resposta is None else resposta
        self._uso = uso
        self._texto = texto
        self._erro = erro
        self._durante = durante

    def responder(self, **kwargs: object) -> tuple[str, dict]:
        self.pedidos.append(kwargs)
        if self._durante is not None:
            self._durante()
        if self._erro is not None:
            raise self._erro
        texto = self._texto if self._texto is not None else json.dumps(self._resposta)
        uso = self._uso(len(self.pedidos)) if callable(self._uso) else self._uso
        return texto, dict(uso)


class ClienteUmTokenPorByte(ClienteContado):
    """O pior caso de um tokenizador: cada byte enviado é um token, e tudo
    entra como escrita de cache (o multiplicador mais caro). As imagens contam
    TOKENS_POR_IMAGEM. Guarda os bytes de TEXTO enviados."""

    def __init__(self) -> None:
        super().__init__()
        self.bytes_de_texto: list[int] = []

    def responder(self, **kwargs: object) -> tuple[str, dict]:
        self.pedidos.append(kwargs)
        texto = len(kwargs["sistema"].encode("utf-8")) + len(kwargs["texto"].encode("utf-8"))
        texto += max(len(json.dumps(kwargs["esquema"]).encode("utf-8")),
                     len(json.dumps(kwargs["esquema"], ensure_ascii=False).encode("utf-8")))
        self.bytes_de_texto.append(texto)
        total = texto + len(kwargs["imagens"]) * credito.TOKENS_POR_IMAGEM
        uso = {"entrada": 0, "cache_escrita": total, "cache_leitura": 0,
               "saida": kwargs["max_tokens"], "latencia_ms": 1}
        return json.dumps(ESCALAR), uso


class BasePassagem(BaseDb):
    """Uma base com a lease por semear, uma Config com o crédito ativo e o
    processar() ligado a dublês. O relógio do crédito é SEMPRE injetado (T0)."""

    def setUp(self) -> None:
        super().setUp()
        self.graph = GraphFalso()
        self.shopify = ShopifyFalsa()
        registo.gravar_cursor(self.con, CURSOR0)
        self._sondas = 0
        self._seq = 1

    # ── a lease ──────────────────────────────────────────────────────────

    def semear(self, seq: int = 1, montante: int = 2_000_000,
               expira: datetime = EXPIRA) -> None:
        super().semear(seq, montante, expira)
        self._seq = seq

    def renovar(self, montante: int = 2_000_000, expira: datetime = EXPIRA) -> int:
        """Fecha a lease viva (sem nada em voo) e guarda a seguinte."""
        viva = registo.lease_local_viva(self.con)
        if viva is not None:
            self.assertTrue(registo.congelar_reporte(
                self.con, viva["lease_seq"], credito.iso(T0), lambda linhas: 0))
            self.assertTrue(registo.fechar_lease_local(
                self.con, viva["lease_seq"], "reportada", "liquidada", credito.iso(T0)))
        self._seq += 1
        self.assertTrue(registo.guardar_lease_local(
            self.con, self._seq, montante, "USD", credito.iso(expira), credito.iso(T0)))
        return self._seq

    # ── a passagem ───────────────────────────────────────────────────────

    def cfg(self, **over: object):
        return cfg_loja(**{"credito_ia": True, "db": self.caminho, **over})

    def correr(self, m: dict, cliente, cfg=None, *, relogio=None, con=None,
               graph=None, shopify=None, conta=None) -> str:
        return passagem.processar(
            m, cfg or self.cfg(), graph or self.graph, shopify or self.shopify,
            con or self.con, cliente, "prompt", BLOQUEADOS,
            relogio=relogio or (lambda: T0), conta=conta)

    def main(self, graph, cliente, cfg=None, relogio=T0) -> int:
        cfg = cfg or self.cfg()
        agora = relogio if callable(relogio) else (lambda: relogio)
        with mock.patch.object(passagem, "carregar_config", lambda *a, **k: cfg), \
                mock.patch.object(passagem, "criar_correio", lambda c: graph), \
                mock.patch.object(passagem, "criar_comercio", lambda c: ShopifyFalsa()), \
                mock.patch.object(passagem, "criar_modelo", lambda c: cliente), \
                mock.patch.object(passagem, "construir_prompt", lambda c: "prompt"), \
                mock.patch.object(passagem, "_agora_utc", agora):
            return passagem.main([])

    def sondar_teto(self, m: dict | None = None, **over: object) -> int:
        """O teto que a passagem reserva para este email, lido de uma base à
        parte (nada do que se passa aqui toca na base do teste)."""
        self._sondas += 1
        con = registo.abrir_db(Path(self.tmp.name) / f"sonda-{self._sondas}.db")
        try:
            self.assertTrue(registo.guardar_lease_local(
                con, 1, 2_000_000, "USD", credito.iso(EXPIRA), credito.iso(T0)))
            self.correr(m or msg_loja(message_id="<sonda@x>"), ClienteContado(),
                        self.cfg(**over), con=con, graph=GraphFalso())
            return con.execute("SELECT teto_micros FROM reserva_local").fetchone()[0]
        finally:
            con.close()

    # ── o que ficou na base ──────────────────────────────────────────────

    def consumos(self) -> list:
        return self.con.execute(
            "SELECT ferramenta, origem, reserva_id, chamadas FROM consumo "
            "ORDER BY id").fetchall()

    def reservas(self) -> list:
        return self.con.execute(
            "SELECT id, lease_seq, teto_micros, estado FROM reserva_local "
            "ORDER BY id").fetchall()

    def processados(self) -> list:
        return [l[0] for l in self.con.execute(
            "SELECT message_id FROM processados ORDER BY message_id").fetchall()]

    def estado_da_lease(self, seq: int | None = None) -> tuple:
        lease = self.lease(seq or self._seq)
        return lease["em_voo_micros"], lease["gasto_micros"]


class EstimativaDeTokens(unittest.TestCase):

    def test_conta_bytes_utf8_a_margem_e_as_imagens(self) -> None:
        base = credito.MARGEM_TOKENS_ENTRADA
        self.assertEqual(credito.tokens_entrada_maximos([], 0), base)
        self.assertEqual(credito.tokens_entrada_maximos(["abc"], 0), base + 3)
        # "é" ocupa dois bytes, o emoji quatro: conta-se em bytes e não em letras.
        self.assertEqual(credito.tokens_entrada_maximos(["é", "😀"], 0), base + 6)
        self.assertEqual(credito.tokens_entrada_maximos([], 3),
                         base + 3 * credito.TOKENS_POR_IMAGEM)

    def test_entradas_invalidas_sao_erro_de_programacao(self) -> None:
        for textos, imagens in (([None], 0), ([b"x"], 0), ([1], 0), (["x"], -1),
                                (["x"], True), (["x"], 1.5), (["x"], "1")):
            with self.subTest(textos=textos, imagens=imagens):
                with self.assertRaises(ValueError):
                    credito.tokens_entrada_maximos(textos, imagens)

    def test_a_idade_da_orfa_e_menor_que_a_margem_do_reporte(self) -> None:
        self.assertLess(credito.IDADE_RESERVA_ORFA, credito.MARGEM_EM_VOO)
        self.assertGreater(credito.IDADE_RESERVA_ORFA, timedelta(minutes=2))

    def test_uma_so_chamada_por_reserva(self) -> None:
        cliente = ClienteContado()
        uma = passagem._UmaChamada(cliente)
        uma.responder(texto="a")
        self.assertTrue(uma.chamou)
        self.assertEqual(uma.gasto, USO_DO_MODELO)
        with self.assertRaises(RuntimeError):
            uma.responder(texto="b")
        self.assertEqual(len(cliente.pedidos), 1)


class PrimitivasDeConsumoNaLease(BasePassagem):
    """liquidar_com_consumo / liquidar_pelo_teto / recuperar_reservas_orfas."""

    def reservar(self, teto: int = 100_000, quando: datetime = T0):
        if registo.lease_local_viva(self.con) is None:
            self.semear(montante=500_000)
        r = credito.reservar(self.con, teto, agora=quando)
        self.assertIsInstance(r, credito.Reserva)
        return r

    def liquidar(self, r, custo: int = POR_CHAMADA) -> None:
        credito.liquidar_com_consumo(
            self.con, r, custo, ferramenta=credito.FERRAMENTA_DECISAO, cfg=CFG,
            uso=USO, chamadas=1)

    def insere_e_rebenta(self):
        original = registo._inserir_consumo

        def rebenta(*a, **k):
            original(*a, **k)
            raise sqlite3.OperationalError("disk I/O error")

        return mock.patch.object(registo, "_inserir_consumo", rebenta)

    def test_liquida_e_grava_o_consumo_com_a_reserva_id(self) -> None:
        r = self.reservar()
        self.liquidar(r)
        self.assertEqual(self.consumos(), [("email.decisao", "email", 1, 1)])
        self.assertEqual(self.reservas(), [(1, 1, 100_000, "liquidada")])
        self.assertEqual(self.estado_da_lease(), (0, POR_CHAMADA))

    def test_liquidar_duas_vezes_nao_duplica_o_consumo_nem_o_gasto(self) -> None:
        r = self.reservar()
        self.liquidar(r)
        with self.assertRaises(credito.ErroCredito) as cm:
            self.liquidar(r)
        self.assertEqual(str(cm.exception), "reserva-desconhecida")
        with self.assertRaises(credito.ErroCredito):
            credito.libertar(self.con, r)
        self.assertEqual(len(self.consumos()), 1)
        self.assertEqual(self.estado_da_lease(), (0, POR_CHAMADA))

    def test_uma_excecao_depois_do_consumo_desfaz_tudo(self) -> None:
        # O crash a meio: a linha de consumo foi escrita e a transação rebenta
        # antes do commit. Nem consumo órfão, nem a reserva fechada sem o
        # consumo, nem a lease mexida.
        r = self.reservar()
        with self.insere_e_rebenta():
            with self.assertRaises(credito.ErroCredito):
                self.liquidar(r)
        self.assertFalse(self.con.in_transaction)
        self.assertEqual(self.consumos(), [])
        self.assertEqual(self.reservas(), [(1, 1, 100_000, "em_voo")])
        self.assertEqual(self.estado_da_lease(), (100_000, 0))

    def test_a_reserva_presa_fecha_se_pelo_teto_depois_da_idade(self) -> None:
        r = self.reservar()
        with self.insere_e_rebenta():
            with self.assertRaises(credito.ErroCredito):
                self.liquidar(r)
        # Uma reserva de 9 minutos pode ser de uma chamada ainda a decorrer.
        self.assertEqual(credito.recuperar_reservas_orfas(self.con, CFG, T0 + 9 * MIN), 0)
        self.assertEqual(self.reservas()[0][3], "em_voo")
        self.assertEqual(credito.recuperar_reservas_orfas(self.con, CFG, T0 + 11 * MIN), 1)
        self.assertEqual(self.reservas()[0][3], "liquidada")
        self.assertEqual(self.consumos(), [(credito.FERRAMENTA_ORFA, "email", 1, 0)])
        # O gasto da lease e o medido são o TETO: nunca se subestima.
        self.assertEqual(self.estado_da_lease(), (0, 100_000))
        self.assertEqual(
            credito.medir_lease(registo.custos_da_lease(self.con, 1)), 100_000)
        # Idempotente: repetir não duplica nada.
        self.assertEqual(credito.recuperar_reservas_orfas(self.con, CFG, T0 + 30 * MIN), 0)
        self.assertEqual(len(self.consumos()), 1)
        self.assertEqual(self.estado_da_lease(), (0, 100_000))

    def test_so_as_velhas_e_so_as_que_estao_em_voo(self) -> None:
        velha = self.reservar(40_000, T0)
        nova = self.reservar(30_000, T0 + 8 * MIN)
        liquidada = self.reservar(20_000, T0)
        self.liquidar(liquidada, 1000)
        limite = credito.iso(T0 + 11 * MIN - credito.IDADE_RESERVA_ORFA)
        self.assertEqual(registo.reservas_em_voo_antes(self.con, limite),
                         [(velha.id_local, 1, 40_000)])
        self.assertEqual(credito.recuperar_reservas_orfas(self.con, CFG, T0 + 11 * MIN), 1)
        self.assertEqual(
            [e for _, _, _, e in self.reservas()], ["liquidada", "em_voo", "liquidada"])
        self.assertEqual(nova.teto_micros, 30_000)

    def test_a_lease_sem_a_reserva_em_voo_levanta_e_desfaz_a_reserva(self) -> None:
        r = self.reservar()
        self.con.execute("UPDATE lease_local SET em_voo_micros = 0")
        self.con.commit()
        with self.assertRaises(credito.ErroCredito):
            self.liquidar(r)
        self.assertEqual(self.reservas()[0][3], "em_voo")
        self.assertEqual(self.consumos(), [])

    def test_validacoes_sao_erros_de_programacao_e_nao_escrevem(self) -> None:
        r = self.reservar()
        casos = (
            dict(custo_real=-1), dict(custo_real=True), dict(custo_real=1.5),
            dict(ferramenta=""), dict(ferramenta=None), dict(chamadas=-1),
            dict(chamadas=True), dict(uso=[1]), dict(custo_dolares=-0.5),
            dict(custo_dolares=float("nan")),
        )
        for mau in casos:
            args = dict(custo_real=1, ferramenta="email.decisao", uso={}, chamadas=1)
            args.update(mau)
            with self.subTest(mau=mau):
                with self.assertRaises(ValueError):
                    credito.liquidar_com_consumo(
                        self.con, r, args.pop("custo_real"), cfg=CFG, **args)
        self.assertEqual(self.consumos(), [])
        self.assertEqual(self.reservas()[0][3], "em_voo")

    def test_liquidar_pelo_teto_grava_o_teto_como_custo(self) -> None:
        r = self.reservar(7501)
        credito.liquidar_pelo_teto(self.con, r, ferramenta=credito.FERRAMENTA_SEM_USO,
                                   cfg=CFG, chamadas=1)
        self.assertEqual(self.estado_da_lease(), (0, 7501))
        self.assertEqual(
            credito.medir_lease(registo.custos_da_lease(self.con, 1)), 7501)

    def test_base_ocupada_nao_recupera_nada_e_levanta(self) -> None:
        self.reservar()
        outra = sqlite3.connect(self.caminho)
        self.addCleanup(outra.close)
        outra.execute("BEGIN IMMEDIATE")
        self.con.execute("PRAGMA busy_timeout = 50")
        with self.assertRaises(credito.ErroCredito):
            credito.recuperar_reservas_orfas(self.con, CFG, T0 + 11 * MIN)
        outra.rollback()
        self.assertEqual(self.reservas()[0][3], "em_voo")


class PassagemModoInativo(BasePassagem):
    """Sem o modo de crédito a passagem faz exatamente o que fazia: as mesmas
    linhas, as mesmas chamadas, e nada de lease nem de reserva."""

    CONFIGS = (
        ("omissao", {}),
        ("client credentials", {"shopify_client_secret": "segredo-da-loja-xyz",
                                "shopify_client_id": "id-da-loja"}),
    )

    def armar(self):
        """Qualquer toque no crédito rebenta o teste."""
        pilha = []
        for nome in ("reservar", "recuperar_reservas_orfas", "liquidar",
                     "libertar", "liquidar_com_consumo", "liquidar_pelo_teto"):
            pilha.append(mock.patch.object(
                credito, nome, side_effect=AssertionError(f"credito.{nome} chamado")))
        return pilha

    def com_tudo_armado(self):
        pilha = ExitStack()
        for remendo in self.armar():
            pilha.enter_context(remendo)
        return pilha

    @staticmethod
    def sem_data(texto: str) -> str:
        return re.sub(r"Data e hora atuais: .*\n", "", texto)

    def snapshot_da_lease(self) -> tuple:
        return (self.con.execute("SELECT * FROM lease_local").fetchall(),
                self.con.execute("SELECT * FROM reserva_local").fetchall())

    def test_processar_igual_ao_de_sempre_mesmo_com_uma_lease_sem_orcamento(self) -> None:
        self.semear(montante=1)  # uma lease que recusaria qualquer chamada
        for nome, extra in self.CONFIGS:
            with self.subTest(config=nome):
                self.con.execute("DELETE FROM processados")
                self.con.execute("DELETE FROM consumo")
                self.con.commit()
                antes = self.snapshot_da_lease()
                cfg = self.cfg(credito_ia=False, **extra)
                m = msg_loja()
                cliente = ClienteContado()
                with self.com_tudo_armado():
                    resultado = passagem.processar(
                        m, cfg, self.graph, self.shopify, self.con, cliente,
                        "prompt", BLOQUEADOS)
                referencia = ClienteContado()
                decidir(referencia, cfg, "prompt", msg_loja(), "", "", "", "", (), "")
                self.assertEqual(resultado, "escalado")
                self.assertEqual(len(cliente.pedidos), 1)
                self.assertEqual(
                    [{**p, "texto": self.sem_data(p["texto"])} for p in cliente.pedidos],
                    [{**p, "texto": self.sem_data(p["texto"])} for p in referencia.pedidos])
                self.assertEqual(self.processados(), [m["message_id"]])
                self.assertEqual(self.consumos(), [])
                self.assertEqual(self.snapshot_da_lease(), antes)

    def test_resposta_ilegivel_grava_o_consumo_de_sempre_sem_reserva_id(self) -> None:
        for nome, extra in self.CONFIGS:
            with self.subTest(config=nome):
                self.con.execute("DELETE FROM consumo")
                self.con.commit()
                cfg = self.cfg(credito_ia=False, **extra)
                with self.com_tudo_armado():
                    resultado = self.correr(msg_loja(), ClienteContado(texto="{trunc"), cfg)
                self.assertEqual(resultado, "falhado")
                self.assertEqual(
                    self.con.execute("SELECT ferramenta, origem, reserva_id, chamadas "
                                     "FROM consumo").fetchall(),
                    [("email.resposta-ilegivel", "email", None, 1)])
                self.assertEqual(self.processados(), [])

    def test_uma_falha_do_modelo_continua_a_ser_falhado(self) -> None:
        with self.com_tudo_armado():
            resultado = self.correr(msg_loja(), ClienteFalso({}, rebenta=True),
                                    self.cfg(credito_ia=False))
        self.assertEqual(resultado, "falhado")
        self.assertEqual((self.consumos(), self.processados()), ([], []))

    def test_main_igual_ao_de_sempre_e_sem_meta_de_credito(self) -> None:
        self.semear(montante=1)
        antes = self.snapshot_da_lease()
        graph = GraphFalso(novas=[msg_loja()])
        with self.com_tudo_armado(), mock.patch.object(passagem, "log") as log:
            self.assertEqual(self.main(graph, ClienteContado(),
                                       self.cfg(credito_ia=False)), 0)
        self.assertEqual(self.processados(), ["<abc@mail.gmail.com>"])
        self.assertEqual(registo.batimento(self.con)["estado"], "ok")
        self.assertEqual(registo.credito_retido(self.con),
                         {"retidas": 0, "retidas_seguidas": 0,
                          "ultimo_motivo": "", "retido_em": ""})
        self.assertEqual(registo.ler_meta(self.con, "credito-retidas"), "")
        self.assertEqual(self.snapshot_da_lease(), antes)
        eventos = [c.args[0] for c in log.call_args_list]
        self.assertFalse([e for e in eventos if e.startswith("credito")
                          or e == "erro-credito"], eventos)

    def test_main_chama_o_processar_sem_argumentos_novos(self) -> None:
        # Os dublês de processar() dos testes antigos aceitam o que a passagem
        # sempre passou: sem o modo, nada de `conta` nem de `relogio`.
        chamadas = []

        def espia(*args, **kwargs):
            chamadas.append((args, kwargs))
            return "saltado"

        with mock.patch.object(passagem, "processar", espia):
            self.main(GraphFalso(novas=[msg_loja()]), ClienteContado(),
                      self.cfg(credito_ia=False))
        self.assertEqual(len(chamadas), 1)
        self.assertEqual(chamadas[0][1], {})
        self.assertEqual(len(chamadas[0][0]), 8)

    def test_a_configuracao_por_omissao_nao_liga_o_credito(self) -> None:
        self.assertIs(cfg_loja().credito_ia, False)


class PassagemComOrcamento(BasePassagem):

    def test_reserva_antes_de_chamar_e_liquida_com_o_consumo(self) -> None:
        self.semear()
        vistas = []
        cliente = ClienteContado(durante=lambda: vistas.append(self.reservas()))
        conta = passagem._ContaDoCredito()
        self.assertEqual(self.correr(msg_loja(), cliente, conta=conta), "escalado")
        self.assertEqual(len(cliente.pedidos), 1)
        # No instante da chamada a reserva já existia, em voo e com o teto.
        [(_, _, teto, _)] = vistas[0]
        self.assertEqual(vistas[0], [(1, 1, teto, "em_voo")])
        self.assertEqual(self.reservas(), [(1, 1, teto, "liquidada")])
        self.assertEqual(self.consumos(), [("email.decisao", "email", 1, 1)])
        self.assertEqual(self.estado_da_lease(), (0, POR_CHAMADA))
        self.assertGreater(teto, POR_CHAMADA)
        # O teto cobre a saída inteira (MAX_TOKENS a 15 micros) e a entrada.
        self.assertGreater(teto, MAX_TOKENS * 15)
        self.assertEqual(credito.medir_lease(registo.custos_da_lease(self.con, 1)),
                         POR_CHAMADA)
        self.assertEqual((conta.reservas, conta.motivos), (1, []))
        self.assertEqual(len(self.processados()), 1)

    def test_a_folga_volta_a_lease(self) -> None:
        self.semear(montante=2_000_000)
        self.correr(msg_loja(), ClienteContado())
        self.assertIsInstance(
            credito.reservar(self.con, 2_000_000 - POR_CHAMADA, agora=T0),
            credito.Reserva)

    def test_o_custo_da_decisao_nao_conta_duas_vezes_nos_emails(self) -> None:
        self.semear()
        self.correr(msg_loja(), ClienteContado())
        custo = registo.custo_dos_emails(self.con)
        self.assertEqual(custo["emails"], 1)
        self.assertAlmostEqual(custo["custo"], POR_CHAMADA / 1_000_000)
        self.assertEqual(custo["chamadas"], 1)
        self.assertEqual(registo.consumo_de_email(self.con)["chamadas"], 0)

    def test_custo_real_acima_do_teto_fica_registado_e_fecha_o_orcamento(self) -> None:
        self.semear(montante=1_300_000)
        uso = {"entrada": 430_000, "saida": 0}  # 1 290 000 micros
        real = credito.custo_real_micros("anthropic", "claude-sonnet-5", uso)
        self.assertEqual(self.correr(msg_loja(), ClienteContado(uso=uso)), "escalado")
        [(_, _, teto, estado)] = self.reservas()
        self.assertEqual(estado, "liquidada")
        self.assertGreater(real, teto)
        self.assertEqual(self.estado_da_lease(), (0, real))
        self.assertEqual(credito.medir_lease(registo.custos_da_lease(self.con, 1)), real)
        # O orçamento ficou fechado: o email seguinte é retido.
        outro = ClienteContado()
        self.assertEqual(self.correr(msg_loja(message_id="<2@x>"), outro), "sem-orcamento")
        self.assertEqual(outro.pedidos, [])

    def test_sem_uso_reportado_assume_o_teto(self) -> None:
        self.semear()
        cliente = ClienteFalso(ESCALAR)  # devolve uso {}: não mediu nada
        self.assertEqual(self.correr(msg_loja(), cliente), "escalado")
        [(_, _, teto, estado)] = self.reservas()
        self.assertEqual(estado, "liquidada")
        self.assertEqual(self.estado_da_lease(), (0, teto))
        self.assertEqual(self.consumos(), [("email.decisao", "email", 1, 1)])
        self.assertEqual(credito.medir_lease(registo.custos_da_lease(self.con, 1)), teto)

    def test_dry_run_e_regime_nao_mudam_o_enforcement(self) -> None:
        combinacoes = ((True, "ensaio"), (False, "producao"),
                       (True, "producao"), (False, "ensaio"))
        # Sem lease: retido, também em dry_run e em ensaio.
        for dry, regime in combinacoes:
            with self.subTest(sem_lease=True, dry_run=dry, regime=regime):
                retido = ClienteContado()
                self.assertEqual(
                    self.correr(msg_loja(message_id=f"<sem-{dry}-{regime}@x>"), retido,
                                self.cfg(dry_run=dry, regime=regime)),
                    "sem-orcamento")
                self.assertEqual(retido.pedidos, [])
        self.assertEqual(self.consumos(), [])
        # Com lease: gasta crédito, e o regime fica na linha de consumo.
        self.semear()
        for i, (dry, regime) in enumerate(combinacoes, start=1):
            with self.subTest(sem_lease=False, dry_run=dry, regime=regime):
                cliente = ClienteContado()
                self.assertEqual(
                    self.correr(msg_loja(message_id=f"<com-{dry}-{regime}@x>"), cliente,
                                self.cfg(dry_run=dry, regime=regime)),
                    "escalado")
                self.assertEqual(len(cliente.pedidos), 1)
                self.assertEqual(self.estado_da_lease(), (0, i * POR_CHAMADA))
                self.assertEqual(
                    self.con.execute("SELECT regime FROM consumo ORDER BY id DESC "
                                     "LIMIT 1").fetchone()[0], regime)
        self.assertEqual(len(self.consumos()), len(combinacoes))


class PassagemSemOrcamento(BasePassagem):
    """Sem reserva não há chamada, e o email não se perde."""

    def retido(self, motivo: str, *, cfg=None, relogio=None, remendo=None):
        """Corre o email e prova tudo o que tem de ser verdade quando é retido."""
        m = msg_loja()
        cliente = ClienteContado()
        graph = GraphFalso()
        with mock.patch.object(passagem, "log") as log, (remendo or nullcontext()):
            resultado = self.correr(m, cliente, cfg or self.cfg(dry_run=False),
                                    relogio=relogio, graph=graph)
        self.assertEqual(resultado, "sem-orcamento")
        self.assertEqual(cliente.pedidos, [], "uma chamada saiu sem reserva")
        self.assertEqual(self.processados(), [])
        self.assertEqual(self.consumos(), [])
        self.assertEqual(self.reservas(), [])
        self.assertEqual(
            [c for c in graph.chamadas if c[0] in ("criar_rascunho", "marcar")], [])
        # O cursor não passa por cima do email retido.
        self.assertEqual(registo.cursor_seguro(CURSOR0, [(m["recebido"], resultado)]),
                         CURSOR0)
        self.assertEqual(registo.cursor_atual(self.con), CURSOR0)
        # O motivo é visível, é um código, e não há valores no log.
        log.assert_any_call("credito-retido", email=m["message_id"][:40], motivo=motivo)
        for chamada in log.call_args_list:
            if chamada.args[0] in ("credito-retido", "erro-credito"):
                self.assertTrue(all(isinstance(v, str) for v in chamada.kwargs.values()),
                                chamada)
        return m

    def processa_agora_uma_so_vez(self, m: dict) -> None:
        cliente = ClienteContado()
        graph = GraphFalso()
        self.assertEqual(self.correr(m, cliente, self.cfg(dry_run=False), graph=graph),
                         "escalado")
        self.assertEqual(len(cliente.pedidos), 1)
        self.assertEqual(self.processados(), [m["message_id"]])
        self.assertIn(("marcar", m["message_id"], "Precisa de humano"), graph.chamadas)
        self.assertEqual(self.correr(m, cliente, self.cfg(dry_run=False)), "repetido")
        self.assertEqual(len(cliente.pedidos), 1)
        self.assertEqual(self.processados(), [m["message_id"]])

    def test_sem_lease(self) -> None:
        m = self.retido("sem-lease")
        self.semear()
        self.processa_agora_uma_so_vez(m)

    def test_lease_expirada(self) -> None:
        self.semear()
        m = self.retido("lease-expirada", relogio=lambda: EXPIRA + MIN)
        self.renovar()
        self.processa_agora_uma_so_vez(m)

    def test_sem_orcamento(self) -> None:
        teto = self.sondar_teto()
        self.semear(montante=teto - 1)
        m = self.retido("sem-orcamento")
        # A lease fica marcada para o sincronizador a renovar.
        self.assertEqual(self.lease()["renovar"], 1)
        self.renovar()
        self.processa_agora_uma_so_vez(m)

    def test_nao_tarifavel(self) -> None:
        self.semear()
        m = self.retido("nao-tarifavel", cfg=self.cfg(dry_run=False, modelo="modelo-x"))
        self.assertEqual(self.estado_da_lease(), (0, 0))
        self.processa_agora_uma_so_vez(m)

    def test_reserva_indisponivel(self) -> None:
        self.semear()
        remendo = mock.patch.object(credito, "reservar",
                                    side_effect=credito.ErroCredito("base ocupada"))
        m = self.retido(credito.MOTIVO_INDISPONIVEL, remendo=remendo)
        self.processa_agora_uma_so_vez(m)

    def test_o_motivo_vai_para_a_conta_da_passagem(self) -> None:
        conta = passagem._ContaDoCredito()
        self.assertEqual(self.correr(msg_loja(), ClienteContado(), conta=conta),
                         "sem-orcamento")
        self.assertEqual((conta.reservas, conta.motivos), (0, ["sem-lease"]))

    def test_o_cursor_recua_quando_uma_retida_fica_antes_de_uma_processada(self) -> None:
        self.semear()
        e1 = msg_loja(id="AAMk-1", message_id="<m1@x>", recebido="2026-08-06T10:01:00Z")
        e2 = msg_loja(id="AAMk-2", message_id="<m2@x>", recebido="2026-08-06T10:02:00Z")
        # Relógio: órfãs (T0), e1 com a lease já expirada, e2 dentro da validade.
        relogios = iter([T0, EXPIRA + MIN, T0])
        cliente = ClienteContado()
        with mock.patch.object(passagem, "log") as log:
            self.assertEqual(
                self.main(GraphFalso(novas=[e1, e2]), cliente,
                          relogio=lambda: next(relogios)), 0)
        self.assertEqual(self.processados(), ["<m2@x>"])
        self.assertEqual(len(cliente.pedidos), 1)
        # O registar() do e2 avançou o cursor para lá do e1: tem de ter recuado.
        self.assertEqual(registo.cursor_atual(self.con), CURSOR0)
        self.assertIn("cursor-recuado", [c.args[0] for c in log.call_args_list])
        # Na passagem seguinte o e1 é processado e o e2 não se repete.
        outro = ClienteContado()
        self.assertEqual(self.main(GraphFalso(novas=[e1, e2]), outro), 0)
        self.assertEqual(len(outro.pedidos), 1)
        self.assertEqual(self.processados(), ["<m1@x>", "<m2@x>"])
        # O e2 repetido não avança o cursor (só o registar() o faz).
        self.assertEqual(registo.cursor_atual(self.con), e1["recebido"])

    def test_cursor_seguro_para_em_sem_orcamento(self) -> None:
        resultados = [("2026-08-06T10:01:00Z", "rascunhado"),
                      ("2026-08-06T10:02:00Z", "sem-orcamento"),
                      ("2026-08-06T10:03:00Z", "escalado")]
        self.assertEqual(registo.cursor_seguro(CURSOR0, resultados), "2026-08-06T10:01:00Z")
        self.assertEqual(registo.cursor_seguro(CURSOR0, resultados[1:]), CURSOR0)
        self.assertEqual(registo.RESULTADOS_POR_TRATAR, ("falhado", "sem-orcamento"))
        # E o «falhado» de sempre continua a parar o cursor.
        self.assertEqual(
            registo.cursor_seguro(CURSOR0, [("2026-08-06T10:01:00Z", "falhado"),
                                            ("2026-08-06T10:02:00Z", "escalado")]),
            CURSOR0)

    def test_varios_emails_o_orcamento_esgota_se_a_meio(self) -> None:
        emails = [msg_loja(id=f"AAMk-{i}", message_id=f"<m{i}@x>", assunto=f"Pedido {i}",
                           recebido=f"2026-08-06T10:0{i}:00Z") for i in (1, 2, 3)]
        teto = self.sondar_teto(msg_loja(assunto="Pedido 1"))
        # Cada chamada custa ~3/4 do teto: cabem duas, a terceira já não.
        uso = {"entrada": teto // 4, "saida": 0}
        real = credito.custo_real_micros("anthropic", "claude-sonnet-5", uso)
        self.assertLess(real, teto)
        self.assertGreater(2 * real, teto)
        self.semear(montante=2 * teto)
        cliente = ClienteContado(uso=uso)
        graph = GraphFalso(novas=emails)
        self.assertEqual(self.main(graph, cliente), 0)
        self.assertEqual(self.processados(), ["<m1@x>", "<m2@x>"])
        self.assertEqual(len(cliente.pedidos), 2)
        self.assertEqual(registo.cursor_atual(self.con), emails[1]["recebido"])
        self.assertEqual(registo.credito_retido(self.con)["retidas"], 1)
        # Lease nova: só o terceiro é processado, e cada email uma só vez.
        self.renovar(montante=2 * teto)
        self.assertEqual(self.main(graph, cliente), 0)
        self.assertEqual(self.processados(), ["<m1@x>", "<m2@x>", "<m3@x>"])
        self.assertEqual(len(cliente.pedidos), 3)
        for i in (1, 2, 3):
            self.assertEqual(
                sum(f"Assunto: Pedido {i}" in p["texto"] for p in cliente.pedidos), 1)
        self.assertEqual(self.main(graph, cliente), 0)
        self.assertEqual(len(cliente.pedidos), 3)
        self.assertEqual(registo.cursor_atual(self.con), emails[2]["recebido"])
        self.assertEqual(
            Counter(l[0] for l in self.con.execute(
                "SELECT message_id FROM processados")).most_common(1)[0][1], 1)
        # Três chamadas pagas, uma por email, cada uma com a sua linha de consumo.
        self.assertEqual(
            [c for c in self.consumos() if c[0] == "email.decisao"],
            [("email.decisao", "email", 1, 1)] * 2 + [("email.decisao", "email", 2, 1)])


class CursorComInstantesIguais(unittest.TestCase):
    """P1 do review: o Graph pede `gt cursor`; um email retido que partilha o
    instante com um já tratado desaparecia se o cursor ficasse nesse instante."""

    def test_o_retido_com_o_mesmo_instante_de_um_tratado_nao_desaparece(self) -> None:
        inicial = "2026-10-09T10:00:00Z"
        seguro = registo.cursor_seguro(inicial, [
            ("2026-10-09T10:01:00Z", "escalado"),
            ("2026-10-09T10:01:00Z", "sem-orcamento"),
        ])
        self.assertLess(seguro, "2026-10-09T10:01:00Z")
        self.assertGreaterEqual(seguro, inicial)

    def test_nunca_recua_para_antes_do_cursor_inicial(self) -> None:
        inicial = "2026-10-09T10:01:00Z"
        seguro = registo.cursor_seguro(inicial, [("2026-10-09T10:01:00Z", "sem-orcamento")])
        self.assertEqual(seguro, inicial)

    def test_instantes_distintos_continuam_como_antes(self) -> None:
        seguro = registo.cursor_seguro("2026-10-09T10:00:00Z", [
            ("2026-10-09T10:01:00Z", "rascunhado"),
            ("2026-10-09T10:02:00Z", "sem-orcamento"),
        ])
        self.assertEqual(seguro, "2026-10-09T10:01:00Z")


class PassagemGastoDesconhecido(BasePassagem):
    """P1 do review: uma falha DEPOIS de a chamada sair, sem prova de que o
    fornecedor não a processou, não liberta o crédito."""

    def test_ligacao_cortada_depois_do_envio_cobra_o_teto(self) -> None:
        self.semear()
        for excecao in (ConnectionResetError("cortada"), OSError("leitura"),
                        RuntimeError("desconhecida")):
            def falha(cliente, *a, _e=excecao, **k):
                raise _e
            cliente = ClienteContado()
            original = cliente.responder

            def responder_e_falhar(*a, _e=excecao, **k):
                raise _e
            cliente.responder = responder_e_falhar
            self.assertEqual(self.correr(msg_loja(), cliente), "falhado")
        estados = [e for _, _, _, e in self.reservas()]
        self.assertEqual(estados, ["liquidada"] * 3, "gasto desconhecido: pelo teto")
        self.assertEqual([c[0] for c in self.consumos()], ["email.sem-uso"] * 3)

    def test_recusa_do_fornecedor_ou_falha_de_ligacao_liberta(self) -> None:
        self.semear()

        class ConnectError(Exception):
            pass

        for excecao in (ConnectError("recusada"), ErroDaApi("529")):
            cliente = ClienteContado()

            def responder_e_falhar(*a, _e=excecao, **k):
                raise _e
            cliente.responder = responder_e_falhar
            self.assertEqual(self.correr(msg_loja(), cliente), "falhado")
        self.assertEqual({e for _, _, _, e in self.reservas()}, {"libertada"})
        self.assertEqual(self.consumos(), [])


class PassagemFalhas(BasePassagem):

    def test_falha_antes_do_gasto_liberta_a_reserva(self) -> None:
        self.semear()
        cliente = ClienteFalso(ESCALAR, rebenta=True)
        self.assertEqual(self.correr(msg_loja(), cliente), "falhado")
        [(_, _, _, estado)] = self.reservas()
        self.assertEqual(estado, "libertada")
        self.assertEqual(self.estado_da_lease(), (0, 0))
        self.assertEqual((self.consumos(), self.processados()), ([], []))

    def test_falha_antes_de_a_chamada_sair_tambem_liberta(self) -> None:
        self.semear()
        cliente = ClienteContado()
        with mock.patch.object(passagem, "decidir", side_effect=ValueError("antes")):
            self.assertEqual(self.correr(msg_loja(), cliente), "falhado")
        self.assertEqual(cliente.pedidos, [])
        self.assertEqual(self.reservas()[0][3], "libertada")
        self.assertEqual(self.estado_da_lease(), (0, 0))
        self.assertEqual(self.consumos(), [])

    def test_resposta_ilegivel_grava_o_consumo_pago_e_liquida(self) -> None:
        self.semear()
        with mock.patch.object(passagem, "registar_consumo",
                               side_effect=AssertionError("registar_consumo antigo")):
            resultado = self.correr(msg_loja(), ClienteContado(texto="{truncado"))
        self.assertEqual(resultado, "falhado")
        self.assertEqual(self.consumos(), [("email.resposta-ilegivel", "email", 1, 1)])
        self.assertEqual(self.reservas()[0][3], "liquidada")
        self.assertEqual(self.estado_da_lease(), (0, POR_CHAMADA))
        # O email não ficou marcado: a passagem seguinte tenta-o.
        self.assertEqual(self.processados(), [])

    def test_timeout_dentro_da_chamada_liquida_pelo_teto(self) -> None:
        self.semear()
        cliente = ClienteContado(erro=TimeoutError("sem resposta em 60s"))
        self.assertEqual(self.correr(msg_loja(), cliente), "falhado")
        [(_, _, teto, estado)] = self.reservas()
        self.assertEqual(estado, "liquidada")
        self.assertEqual(self.consumos(), [(credito.FERRAMENTA_SEM_USO, "email", 1, 1)])
        self.assertEqual(self.estado_da_lease(), (0, teto))
        self.assertEqual(credito.medir_lease(registo.custos_da_lease(self.con, 1)), teto)
        self.assertEqual(self.processados(), [])

    def test_falha_depois_de_a_chamada_devolver_liquida_pelo_real(self) -> None:
        self.semear()
        cliente = ClienteContado(texto=json.dumps({"sem": "acao"}))
        self.assertEqual(self.correr(msg_loja(), cliente), "falhado")
        self.assertEqual(self.consumos(), [(credito.FERRAMENTA_FALHA_PAGA, "email", 1, 1)])
        self.assertEqual(self.reservas()[0][3], "liquidada")
        self.assertEqual(self.estado_da_lease(), (0, POR_CHAMADA))

    def test_um_erro_ao_fechar_nao_deita_fora_a_decisao_paga(self) -> None:
        # A decisão já foi paga: perdê-la era pagar duas vezes pelo email.
        self.semear()
        original = registo._inserir_consumo

        def rebenta(*a, **k):
            original(*a, **k)
            raise sqlite3.OperationalError("disk I/O error")

        with mock.patch.object(registo, "_inserir_consumo", rebenta), \
                mock.patch.object(passagem, "log") as log:
            self.assertEqual(self.correr(msg_loja(), ClienteContado()), "escalado")
        self.assertEqual(self.consumos(), [])
        self.assertEqual(self.reservas()[0][3], "em_voo")
        self.assertEqual(len(self.processados()), 1)
        log.assert_any_call("erro-credito", fase="liquidar", causa="ErroCredito")
        # A reserva presa fecha-se pelo teto na recuperação das órfãs.
        self.assertEqual(
            credito.recuperar_reservas_orfas(self.con, CFG, T0 + 11 * MIN), 1)
        self.assertEqual(self.estado_da_lease()[0], 0)

    def test_a_base_ocupada_ao_libertar_fica_no_log_e_a_reserva_em_voo(self) -> None:
        self.semear()
        with mock.patch.object(credito, "libertar",
                               side_effect=credito.ErroCredito("libertação indisponível")), \
                mock.patch.object(passagem, "log") as log:
            self.assertEqual(
                self.correr(msg_loja(), ClienteFalso(ESCALAR, rebenta=True)), "falhado")
        log.assert_any_call("erro-credito", fase="libertar", causa="ErroCredito")
        self.assertEqual(self.reservas()[0][3], "em_voo")

    def test_duas_ligacoes_sobre_a_mesma_lease_nunca_excedem_o_orcamento(self) -> None:
        teto = self.sondar_teto()
        montante = teto + teto // 2  # cobre uma chamada e meia
        self.semear(montante=montante)
        dentro, liberta = threading.Event(), threading.Event()
        primeiro = ClienteContado(
            durante=lambda: (dentro.set(), liberta.wait(30)))
        segundo = ClienteContado()
        resultados: dict[str, str] = {}
        erros: list[str] = []

        def tentar(nome: str, mensagem: dict, cliente: ClienteContado) -> None:
            con = sqlite3.connect(self.caminho, timeout=30)
            try:
                resultados[nome] = self.correr(mensagem, cliente, con=con)
            except BaseException as e:  # noqa: BLE001 — o teste regista tudo
                erros.append(repr(e))
            finally:
                con.close()

        a = threading.Thread(target=tentar, args=(
            "a", msg_loja(message_id="<a@x>"), primeiro))
        b = threading.Thread(target=tentar, args=(
            "b", msg_loja(message_id="<b@x>"), segundo))
        a.start()
        try:
            self.assertTrue(dentro.wait(30), "a primeira chamada nunca começou")
            b.start()
            b.join(60)
        finally:
            liberta.set()
            a.join(60)
        self.assertEqual(erros, [])
        self.assertEqual(resultados, {"a": "escalado", "b": "sem-orcamento"})
        self.assertEqual(len(primeiro.pedidos) + len(segundo.pedidos), 1)
        em_voo, gasto = self.estado_da_lease()
        self.assertEqual(em_voo, 0)
        self.assertLessEqual(gasto, montante)
        self.assertEqual(self.processados(), ["<a@x>"])


class EstimativaConservadoraNaPassagem(BasePassagem):
    """A propriedade: a estimativa nunca fica abaixo do que foi enviado e o
    teto nunca fica abaixo do custo real."""

    def casos(self):
        longo = "Olá, preciso de ajuda com a encomenda 21910, por favor. " * 120
        fio = [{"de": "cliente@cliente.example", "em": "2026-08-01 10:00",
                "texto": "Boa tarde, sabe quando envia? " * 40} for _ in range(8)]
        anexos = [{"id": f"a{i}", "contentType": "image/png", "size": 100,
                   "@odata.type": "#microsoft.graph.fileAttachment", "isInline": False}
                  for i in range(3)]
        yield "simples", msg_loja(), {}
        yield "unicode e emoji", msg_loja(
            assunto="Devolução — açúcar ñ ü 😀",
            corpo=("Olá 😀🎉 você é ótimo! " * 150) + "愛" * 400), {}
        yield "corpo longo", msg_loja(corpo=longo), {}
        yield "fio longo e encomenda", msg_loja(
            corpo="Onde está a minha encomenda 21910?"), {
                "graph": GraphFalso(historico=fio),
                "shopify": ShopifyFalsa(por_numero=[encomenda_falsa()])}
        yield "compromissos", msg_loja(), {"compromisso": "39,90€ prometidos " * 30}
        for n in (1, 2, 3):
            yield f"{n} imagem(ns)", msg_loja(tem_anexos=True), {
                "graph": GraphFalso(anexos=anexos[:n], conteudo_anexo=b"x" * 100)}

    def _correr_caso(self, nome: str, m: dict, extra: dict, cliente) -> None:
        self.renovar()
        # Um email novo por caso: o mesmo message_id voltava como «repetido».
        m["message_id"] = f"<caso-{self._seq}@x>"
        if extra.get("compromisso"):
            registo.gravar_compromisso(self.con, "conv-1", "reembolso",
                                       extra["compromisso"], "pendente", "")
        estimativas: list[tuple[int, int]] = []
        original = credito.tokens_entrada_maximos

        def espiar(textos, imagens):
            r = original(textos, imagens)
            estimativas.append((r, imagens))
            return r

        antes = len(self.reservas())
        with mock.patch.object(credito, "tokens_entrada_maximos", espiar):
            self.correr(m, cliente, graph=extra.get("graph"), shopify=extra.get("shopify"))
        self.assertEqual(len(estimativas), 1, nome)
        self.assertEqual(len(self.reservas()), antes + 1, nome)
        estimado, imagens = estimativas[0]
        teto = self.reservas()[-1][2]
        real = self.estado_da_lease()[1]
        if isinstance(cliente, ClienteUmTokenPorByte):
            self.assertGreaterEqual(
                estimado, cliente.bytes_de_texto[0] + imagens * credito.TOKENS_POR_IMAGEM,
                nome)
        self.assertGreaterEqual(teto, real, nome)
        self.assertGreater(real, 0, nome)

    def test_a_estimativa_nunca_e_inferior_ao_enviado_com_um_token_por_byte(self) -> None:
        for nome, m, extra in self.casos():
            with self.subTest(caso=nome):
                self._correr_caso(nome, m, extra, ClienteUmTokenPorByte())

    def test_o_teto_nunca_e_inferior_ao_custo_do_modelo_de_ensaio(self) -> None:
        for nome, m, extra in self.casos():
            with self.subTest(caso=nome):
                self._correr_caso(nome, m, extra, ModeloDeEnsaio(self.cfg()))

    def test_o_que_a_estimativa_leva_e_o_que_o_decidir_envia(self) -> None:
        # Todas as peças variáveis do pedido estão na estimativa: se uma
        # deixasse de ir, este email (com todas) ficava subestimado.
        self.semear()
        graph = GraphFalso(
            historico=[{"de": "c@c.example", "em": "2026-08-01 10:00", "texto": "FIO"}],
            anexos=[{"id": "a1", "contentType": "image/png", "size": 100,
                     "@odata.type": "#microsoft.graph.fileAttachment",
                     "isInline": False}],
            conteudo_anexo=b"x")
        registo.gravar_compromisso(self.con, "conv-1", "reembolso", "COMPROMISSO",
                                   "pendente", "")
        vistos: list[tuple] = []
        original = credito.tokens_entrada_maximos

        def espiar(textos, imagens):
            vistos.append((tuple(textos), imagens))
            return original(textos, imagens)

        with mock.patch.object(credito, "tokens_entrada_maximos", espiar):
            self.correr(msg_loja(tem_anexos=True, corpo="Encomenda 21910, ajuda."),
                        ClienteContado(), graph=graph,
                        shopify=ShopifyFalsa(por_numero=[encomenda_falsa()]))
        [(textos, imagens)] = vistos
        junto = "\n".join(textos)
        for peca in ("prompt", "Ana Silva", "cliente@cliente.example",
                     "Dúvida sobre uma encomenda", "Encomenda 21910, ajuda.",
                     "FIO", "COMPROMISSO", "#21910", '"acao"'):
            self.assertIn(peca, junto)
        self.assertEqual(imagens, 1)


class AlertaEVisibilidade(BasePassagem):

    def test_so_retidas_nao_alertam_nem_mexem_no_contador(self) -> None:
        registo.gravar_meta(self.con, "falhas_seguidas", "3")
        # Não levanta SystemExit, apesar de o contador já estar em 3.
        self.assertEqual(self.main(GraphFalso(novas=[msg_loja()]), ClienteContado()), 0)
        self.assertEqual(registo.ler_meta(self.con, "falhas_seguidas"), "3")
        self.assertTrue(passagem.deve_alertar(3), "o alerta existe: a guarda é o ramo")

    def test_a_falta_persistente_fica_visivel(self) -> None:
        graph = GraphFalso(novas=[msg_loja()])
        for _ in range(2):
            self.assertEqual(self.main(graph, ClienteContado()), 0)
        retido = registo.credito_retido(self.con)
        self.assertEqual((retido["retidas"], retido["retidas_seguidas"],
                          retido["ultimo_motivo"]), (1, 2, "sem-lease"))
        self.assertNotEqual(retido["retido_em"], "")
        b = registo.batimento(self.con)
        self.assertEqual(b["estado"], "usage_budget_exhausted")
        self.assertIn("1 mensagem(ns) retidas sem crédito de IA: sem-lease", b["ultimo_erro"])
        self.assertEqual(b["falhas_seguidas"], 0)
        self.assertEqual(situacao.saude(True, b["estado"], b["falhas_seguidas"]), "degradada")
        # O estado maus está no vocabulário que a frota repete.
        import frota
        self.assertIn("usage_budget_exhausted", situacao.ESTADOS_MAUS)
        self.assertEqual(frota.ESTADOS_MAUS, situacao.ESTADOS_MAUS)

        # Uma passagem com lease repõe os contadores e a saúde.
        self.semear()
        self.assertEqual(self.main(graph, ClienteContado()), 0)
        retido = registo.credito_retido(self.con)
        self.assertEqual((retido["retidas"], retido["retidas_seguidas"]), (0, 0))
        self.assertEqual(retido["ultimo_motivo"], "sem-lease")
        b = registo.batimento(self.con)
        self.assertEqual(b["estado"], "ok")
        self.assertEqual(situacao.saude(True, b["estado"], b["falhas_seguidas"]), "ok")

    def test_uma_passagem_sem_reservas_nem_retidas_nao_mexe_nos_contadores(self) -> None:
        self.main(GraphFalso(novas=[msg_loja()]), ClienteContado())
        self.assertEqual(registo.credito_retido(self.con)["retidas_seguidas"], 1)
        # Só uma newsletter: a triagem descarta-a antes do crédito.
        self.assertEqual(self.main(GraphFalso(novas=[msg_loja(de="newsletter@x.com")]),
                                   ClienteContado()), 0)
        self.assertEqual(registo.credito_retido(self.con)["retidas_seguidas"], 1)
        self.assertEqual(registo.batimento(self.con)["estado"], "ok")

    def test_as_falhas_do_modelo_continuam_a_contar_e_a_alertar(self) -> None:
        self.semear()
        graph = GraphFalso(novas=[msg_loja()])
        cliente = ClienteFalso({}, rebenta=True)
        for esperado in ("1", "2"):
            self.assertEqual(self.main(graph, cliente), 0)
            self.assertEqual(registo.ler_meta(self.con, "falhas_seguidas"), esperado)
        self.assertEqual(registo.batimento(self.con)["estado"], "falhas")
        with self.assertRaises(SystemExit):
            self.main(graph, cliente)
        # E nenhuma reserva ficou presa por causa delas.
        self.assertEqual({e for _, _, _, e in self.reservas()}, {"libertada"})
        self.assertEqual(self.estado_da_lease(), (0, 0))

    def test_retidas_e_falhadas_na_mesma_passagem_contam_como_falha(self) -> None:
        teto = self.sondar_teto(msg_loja(assunto="Pedido 1"))
        self.semear(montante=teto + teto // 2)
        e1 = msg_loja(id="A1", message_id="<m1@x>", assunto="Pedido 1",
                      recebido="2026-08-06T10:01:00Z")
        e2 = msg_loja(id="A2", message_id="<m2@x>", assunto="Pedido 2",
                      recebido="2026-08-06T10:02:00Z")
        # O primeiro expira dentro da chamada e fica pelo teto (esgotando a
        # lease); o segundo já não cabe e fica retido. A falha manda: estado
        # «falhas» e o contador de falhas sobe -- a retida não o esconde.
        cliente = ClienteContado(erro=TimeoutError("sem resposta"))
        self.assertEqual(self.main(GraphFalso(novas=[e1, e2]), cliente), 0)
        self.assertEqual(len(cliente.pedidos), 1)
        self.assertEqual(registo.batimento(self.con)["estado"], "falhas")
        self.assertEqual(registo.ler_meta(self.con, "falhas_seguidas"), "1")
        self.assertEqual(registo.credito_retido(self.con)["retidas_seguidas"], 1)
        self.assertEqual(registo.cursor_atual(self.con), CURSOR0)

    def test_os_logs_do_credito_so_levam_codigos(self) -> None:
        graph = GraphFalso(novas=[msg_loja()])
        with mock.patch.object(passagem, "log") as log:
            self.main(graph, ClienteContado())
        retidos = [c for c in log.call_args_list if c.args[0] == "credito-retido"]
        self.assertEqual(len(retidos), 1)
        self.assertEqual(set(retidos[0].kwargs), {"email", "motivo"})
        self.assertEqual(retidos[0].kwargs["motivo"], "sem-lease")
        passagens = [c for c in log.call_args_list if c.args[0] == "passagem"]
        self.assertEqual(passagens[0].kwargs["sem-orcamento"], 1)

    def test_as_orfas_sao_recuperadas_no_inicio_da_passagem(self) -> None:
        self.semear(montante=500_000)
        credito.reservar(self.con, 50_000, agora=T0 - 11 * MIN)
        with mock.patch.object(passagem, "log") as log:
            self.assertEqual(self.main(GraphFalso(novas=[]), ClienteContado()), 0)
        log.assert_any_call("credito-orfas", n=1)
        self.assertEqual(self.estado_da_lease(), (0, 50_000))
        self.assertEqual(self.consumos(), [(credito.FERRAMENTA_ORFA, "email", 1, 0)])

    def test_uma_falha_a_recuperar_as_orfas_nao_derruba_a_passagem(self) -> None:
        self.semear()
        with mock.patch.object(credito, "recuperar_reservas_orfas",
                               side_effect=credito.ErroCredito("base ocupada")), \
                mock.patch.object(passagem, "log") as log:
            self.assertEqual(self.main(GraphFalso(novas=[msg_loja()]),
                                       ClienteContado()), 0)
        log.assert_any_call("erro-credito", fase="orfas", causa="ErroCredito")
        self.assertEqual(len(self.processados()), 1)


class MetaDoCredito(BasePassagem):

    def test_gravar_e_ler(self) -> None:
        self.assertEqual(registo.credito_retido(self.con),
                         {"retidas": 0, "retidas_seguidas": 0,
                          "ultimo_motivo": "", "retido_em": ""})
        registo.gravar_credito_retido(self.con, 2, 5, "sem-orcamento")
        lido = registo.credito_retido(self.con)
        self.assertEqual((lido["retidas"], lido["retidas_seguidas"],
                          lido["ultimo_motivo"]), (2, 5, "sem-orcamento"))
        self.assertNotEqual(lido["retido_em"], "")
        # Sem motivo, o último motivo e a hora ficam como estavam.
        registo.gravar_credito_retido(self.con, 0, 0)
        depois = registo.credito_retido(self.con)
        self.assertEqual((depois["retidas"], depois["retidas_seguidas"]), (0, 0))
        self.assertEqual((depois["ultimo_motivo"], depois["retido_em"]),
                         (lido["ultimo_motivo"], lido["retido_em"]))

    def test_o_batimento_nao_ganha_chaves(self) -> None:
        self.assertEqual(set(registo.batimento(self.con)), {
            "ultima_passagem", "estado", "ultima_decisao", "ultimo_erro",
            "ultimo_erro_em", "falhas_seguidas"})

    def test_consumo_de_email_ignora_a_decisao_e_conta_o_resto(self) -> None:
        registo.registar_consumo(self.con, registo.FERRAMENTA_DECISAO, CFG, USO,
                                 origem="email", reserva_id=1)
        self.assertEqual(registo.consumo_de_email(self.con)["chamadas"], 0)
        self.assertEqual(registo.consumo_de_email(self.con)["custo"], 0.0)
        registo.registar_consumo(self.con, "email.resposta-ilegivel", CFG, USO,
                                 origem="email", reserva_id=1)
        pago = registo.consumo_de_email(self.con)
        self.assertEqual(pago["chamadas"], 1)
        self.assertAlmostEqual(pago["custo"], POR_CHAMADA / 1_000_000)


class ConfigDoCreditoNaConfig(unittest.TestCase):
    """Config.credito_ia: a regra é UMA, a do credito.modo_credito."""

    BASE = ("ANTHROPIC_API_KEY=x\nGRAPH_TENANT_ID=x\nGRAPH_CLIENT_ID=x\n"
            "GRAPH_CLIENT_SECRET=x\nSHOPIFY_STORE=x\nMAILBOX=apoio@loja.example\n"
            "LOJA_DIR=lojas/exemplo\n")
    CONTROL_PLANE = f"AGENT_TOKEN={ts.AGENT_TOKEN_FALSO}\nAGENTE_URL={ts.URL}\n"
    CLIENT_CREDENTIALS = "SHOPIFY_CLIENT_ID=x\nSHOPIFY_CLIENT_SECRET=segredo-da-loja-xyz\n"

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        nucleo.config._INJETADAS.clear()
        self.addCleanup(nucleo.config._INJETADAS.clear)

    def carregar(self, extra: str, base: str | None = None):
        ficheiro = Path(self.tmp.name) / "loja.env"
        ficheiro.write_text(
            (self.BASE + (self.CONTROL_PLANE if base is None else base)) + extra,
            encoding="utf-8")
        with mock.patch.dict(os.environ, {"ENV_FILE": str(ficheiro)}, clear=True):
            return carregar_config(None, so_leitura=True)

    def test_sem_env_file_o_credito_no_ambiente_do_processo_pára_o_arranque(self) -> None:
        # P1 do review: sem ENV_FILE o sincronizador não tem onde ler o modo, e o
        # processo não pode ligar o crédito sozinho. Com TODO o resto do ambiente
        # válido, só a regra do crédito pode ser a causa do arranque parado.
        ambiente = dict(
            linha.split("=", 1) for linha in (self.BASE + self.CONTROL_PLANE).splitlines()
            if "=" in linha)
        with mock.patch.dict(os.environ, ambiente, clear=True):
            self.assertIs(carregar_config(None, so_leitura=True).credito_ia, False)
        with mock.patch.dict(os.environ, {**ambiente, "CREDITO_IA": "ativo"}, clear=True):
            with self.assertRaises(SystemExit) as erro:
                carregar_config(None, so_leitura=True)
        self.assertIn("CREDITO_IA fora do ENV_FILE", str(erro.exception))

    def test_ativo_liga_o_modo(self) -> None:
        self.assertIs(self.carregar("CREDITO_IA=ativo\n").credito_ia, True)

    def test_sem_a_chave_fica_desligado(self) -> None:
        self.assertIs(self.carregar("").credito_ia, False)

    def test_a_tripat3s_client_credentials_sem_a_chave_fica_desligada(self) -> None:
        cfg = self.carregar("", base=self.CLIENT_CREDENTIALS)
        self.assertIs(cfg.credito_ia, False)

    def test_junto_de_client_credentials_pára_o_arranque_sem_o_segredo(self) -> None:
        with self.assertRaises(SystemExit) as erro:
            self.carregar("CREDITO_IA=ativo\n", base=self.CLIENT_CREDENTIALS)
        mensagem = str(erro.exception)
        self.assertIn("CREDITO_IA numa loja em client credentials", mensagem)
        self.assertIn("Regra:", mensagem)
        self.assertNotIn("segredo-da-loja-xyz", mensagem)

    def test_valores_ambiguos_param_o_arranque_com_a_regra_e_sem_o_valor(self) -> None:
        for linha in ("CREDITO_IA=valor-secreto-xyz\n", "CREDITO_IA=\n", "CREDITO_IA=1\n",
                      "CREDITO_IA=ATIVO\n", "CREDITO_IA=sim\n", "CREDITO_IA\n"):
            with self.subTest(linha=linha):
                with self.assertRaises(SystemExit) as erro:
                    self.carregar(linha)
                mensagem = str(erro.exception)
                self.assertIn("CREDITO_IA fora da forma", mensagem)
                self.assertIn("CREDITO_IA=ativo", mensagem)
                self.assertNotIn("valor-secreto-xyz", mensagem)
                self.assertNotIn("ATIVO", mensagem)

    def test_a_regra_e_a_do_modo_credito_e_nao_outra(self) -> None:
        with mock.patch.object(credito, "modo_credito", return_value=(False, "")) as regra:
            self.assertIs(self.carregar("CREDITO_IA=ativo\n").credito_ia, False)
        regra.assert_called_once()
        self.assertEqual(set(regra.call_args.args[0]), {"CREDITO_IA"})

    def test_o_ambiente_do_processo_nao_liga_o_credito(self) -> None:
        # P1 do review: o sincronizador só lê o ENV_FILE, e a decisão aprovada
        # ativa o crédito aí. O ambiente do processo não o liga.
        ficheiro = Path(self.tmp.name) / "loja.env"
        ficheiro.write_text(self.BASE + self.CONTROL_PLANE, encoding="utf-8")
        for valor in ("ativo", "1", "qualquer"):
            with mock.patch.dict(os.environ, {"ENV_FILE": str(ficheiro),
                                              "CREDITO_IA": valor}, clear=True):
                self.assertIs(carregar_config(None, so_leitura=True).credito_ia, False, valor)
