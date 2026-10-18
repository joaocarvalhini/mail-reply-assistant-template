"""Testes de `nucleo/http.py` — a retentativa partilhada pelos clientes HTTP.

Documentam o comportamento atual do módulo, sem rede nem base de dados: o
pedido é um dublê que devolve `httpx.Response` construídas à mão, e
`time.sleep` é substituído por um mock (os testes não esperam de verdade).
"""

from __future__ import annotations

import unittest
from unittest import mock

import httpx

from nucleo import http
from nucleo.http import _HTTP_TRANSITORIO, _com_retentativa


def _resposta(status: int, **cabecalhos: str) -> httpx.Response:
    return httpx.Response(status, headers={k.replace("_", "-"): v
                                           for k, v in cabecalhos.items()})


def _pedido(*respostas: httpx.Response) -> mock.Mock:
    """Pedido que devolve as respostas por ordem, uma por chamada."""
    return mock.Mock(side_effect=list(respostas))


class CodigosTransitoriosTest(unittest.TestCase):
    def test_conjunto_de_codigos(self):
        self.assertEqual(_HTTP_TRANSITORIO, {429, 500, 502, 503, 504})

    def test_4xx_permanentes_nao_sao_transitorios(self):
        for codigo in (400, 401, 403, 404):
            self.assertNotIn(codigo, _HTTP_TRANSITORIO)


class ComRetentativaTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(http.time, "sleep")
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)

    def _esperas(self) -> list[float]:
        return [c.args[0] for c in self.sleep.call_args_list]

    def test_sucesso_devolve_logo_sem_esperar(self):
        r = _resposta(200)
        pedido = _pedido(r)
        self.assertIs(_com_retentativa(pedido), r)
        self.assertEqual(pedido.call_count, 1)
        self.sleep.assert_not_called()

    def test_4xx_permanente_nao_repete(self):
        for codigo in (400, 401, 403, 404):
            with self.subTest(codigo=codigo):
                self.sleep.reset_mock()
                r = _resposta(codigo)
                pedido = _pedido(r)
                self.assertIs(_com_retentativa(pedido), r)
                self.assertEqual(pedido.call_count, 1)
                self.sleep.assert_not_called()

    def test_transitorio_seguido_de_sucesso(self):
        for codigo in sorted(_HTTP_TRANSITORIO):
            with self.subTest(codigo=codigo):
                self.sleep.reset_mock()
                ok = _resposta(200)
                pedido = _pedido(_resposta(codigo), ok)
                self.assertIs(_com_retentativa(pedido), ok)
                self.assertEqual(pedido.call_count, 2)
                self.assertEqual(self._esperas(), [1.0])

    def test_esgotadas_as_tentativas_devolve_a_ultima_resposta(self):
        ultima = _resposta(503)
        pedido = _pedido(_resposta(500), _resposta(502), ultima)
        self.assertIs(_com_retentativa(pedido), ultima)
        self.assertEqual(pedido.call_count, 3)

    def test_espera_exponencial_sem_esperar_apos_a_ultima(self):
        pedido = _pedido(_resposta(500), _resposta(500), _resposta(500))
        _com_retentativa(pedido)
        self.assertEqual(self._esperas(), [1.0, 2.0])

    def test_numero_de_tentativas_configuravel(self):
        pedido = _pedido(*[_resposta(500) for _ in range(5)])
        r = _com_retentativa(pedido, tentativas=5)
        self.assertEqual(r.status_code, 500)
        self.assertEqual(pedido.call_count, 5)
        self.assertEqual(self._esperas(), [1.0, 2.0, 4.0, 8.0])

    def test_uma_tentativa_nao_repete(self):
        r = _resposta(500)
        pedido = _pedido(r)
        self.assertIs(_com_retentativa(pedido, tentativas=1), r)
        self.assertEqual(pedido.call_count, 1)
        self.sleep.assert_not_called()

    def test_429_com_retry_after_numerico_usa_o_cabecalho(self):
        ok = _resposta(200)
        pedido = _pedido(_resposta(429, retry_after="5"), ok)
        self.assertIs(_com_retentativa(pedido), ok)
        self.assertEqual(self._esperas(), [5.0])

    def test_retry_after_acima_do_limite_devolve_o_429_sem_dormir_nem_repetir(self):
        # Voltar a pedir antes do prazo do servidor só gastava as tentativas, e um
        # valor enorme (milhares de dígitos dá infinito) não pode suspender nem
        # rebentar o sleep.
        for valor in ("61", "120", "9" * 5000):
            limitada = _resposta(429, retry_after=valor)
            pedido = _pedido(limitada, _resposta(200))
            self.assertIs(_com_retentativa(pedido), limitada, valor[:6])
            self.assertEqual(pedido.call_count, 1, valor[:6])
            self.sleep.assert_not_called()

    def test_retry_after_no_limite_espera_o_que_o_servidor_pede(self):
        ok = _resposta(200)
        pedido = _pedido(_resposta(429, retry_after="60"), ok)
        self.assertIs(_com_retentativa(pedido), ok)
        self.assertEqual(self._esperas(), [60.0])

    def test_retry_after_zero_espera_zero(self):
        pedido = _pedido(_resposta(429, retry_after="0"), _resposta(200))
        _com_retentativa(pedido)
        self.assertEqual(self._esperas(), [0.0])

    def test_retry_after_nao_altera_a_espera_exponencial_seguinte(self):
        pedido = _pedido(_resposta(429, retry_after="7"), _resposta(429),
                         _resposta(200))
        _com_retentativa(pedido)
        self.assertEqual(self._esperas(), [7.0, 2.0])

    def test_429_com_retry_after_invalido_cai_na_espera_exponencial(self):
        for valor in ("", "abc", "1.5", "-1"):
            with self.subTest(valor=valor):
                self.sleep.reset_mock()
                pedido = _pedido(_resposta(429, retry_after=valor),
                                 _resposta(200))
                _com_retentativa(pedido)
                self.assertEqual(self._esperas(), [1.0])

    def test_429_sem_retry_after_usa_espera_exponencial(self):
        pedido = _pedido(_resposta(429), _resposta(200))
        _com_retentativa(pedido)
        self.assertEqual(self._esperas(), [1.0])

    def test_retry_after_so_conta_no_429(self):
        for codigo in (500, 502, 503, 504):
            with self.subTest(codigo=codigo):
                self.sleep.reset_mock()
                pedido = _pedido(_resposta(codigo, retry_after="9"),
                                 _resposta(200))
                _com_retentativa(pedido)
                self.assertEqual(self._esperas(), [1.0])

    def test_cabecalho_e_lido_sem_distinguir_maiusculas(self):
        pedido = _pedido(_resposta(429, **{"Retry-After": "4"}),
                         _resposta(200))
        _com_retentativa(pedido)
        self.assertEqual(self._esperas(), [4.0])

    def test_excecao_do_pedido_propaga_sem_repetir(self):
        pedido = mock.Mock(side_effect=httpx.ConnectError("sem rede"))
        with self.assertRaises(httpx.ConnectError):
            _com_retentativa(pedido)
        self.assertEqual(pedido.call_count, 1)
        self.sleep.assert_not_called()

    def test_excecao_numa_repeticao_propaga(self):
        pedido = mock.Mock(side_effect=[_resposta(503),
                                        httpx.ReadTimeout("lento")])
        with self.assertRaises(httpx.ReadTimeout):
            _com_retentativa(pedido)
        self.assertEqual(pedido.call_count, 2)
        self.assertEqual(self._esperas(), [1.0])


if __name__ == "__main__":
    unittest.main()
