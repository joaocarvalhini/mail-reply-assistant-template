"""Testes de `nucleo/agente_http.py` — as primitivas neutras do plano de agente.

Documentam o comportamento atual do módulo, sem rede nem base de dados: as
funções de validação, redação e classificação são puras; o `CanalAgente` é
exercitado com `httpx.Client` substituído por um mock, e a espera da
retentativa partilhada (`nucleo/http.py`) também é mockada.
"""

from __future__ import annotations

import unittest
from unittest import mock

import httpx

from nucleo import agente_http
from nucleo.agente_http import (
    CanalAgente,
    ErroTransporte,
    classificar,
    redigir,
    token_valido,
    url_utilizavel,
)

TOKEN = "A" * 43
BASE = "https://agente.exemplo.com"


class ConstantesTests(unittest.TestCase):
    def test_token_chars(self) -> None:
        self.assertEqual(agente_http.TOKEN_CHARS, 43)

    def test_status_config(self) -> None:
        self.assertEqual(agente_http.STATUS_CONFIG,
                         frozenset({400, 401, 403, 405, 413}))

    def test_timeout_do_canal(self) -> None:
        self.assertEqual(CanalAgente.TIMEOUT, 30.0)


class TokenValidoTests(unittest.TestCase):
    def test_token_com_43_caracteres_validos(self) -> None:
        self.assertTrue(token_valido(TOKEN))

    def test_aceita_hifen_e_sublinhado(self) -> None:
        self.assertTrue(token_valido("-_" * 21 + "a"))

    def test_aceita_digitos_e_maiusculas(self) -> None:
        self.assertTrue(token_valido("aZ09" * 10 + "abc"))

    def test_curto_demais(self) -> None:
        self.assertFalse(token_valido("A" * 42))

    def test_longo_demais(self) -> None:
        self.assertFalse(token_valido("A" * 44))

    def test_string_vazia(self) -> None:
        self.assertFalse(token_valido(""))

    def test_carater_fora_do_alfabeto(self) -> None:
        self.assertFalse(token_valido("A" * 42 + "+"))
        self.assertFalse(token_valido("A" * 42 + "="))
        self.assertFalse(token_valido("A" * 42 + " "))

    def test_newline_final_nao_conta(self) -> None:
        self.assertFalse(token_valido("A" * 42 + "\n"))

    def test_nao_string(self) -> None:
        for valor in (None, 123, b"A" * 43, ["A" * 43]):
            with self.subTest(valor=valor):
                self.assertFalse(token_valido(valor))


class UuidTests(unittest.TestCase):
    def test_uuid_valido(self) -> None:
        self.assertIsNotNone(
            agente_http.UUID.fullmatch("123e4567-e89b-12d3-a456-426614174000"))

    def test_aceita_maiusculas(self) -> None:
        self.assertIsNotNone(
            agente_http.UUID.fullmatch("123E4567-E89B-12D3-A456-426614174000"))

    def test_rejeita_formas_invalidas(self) -> None:
        for valor in ("", "123e4567e89b12d3a456426614174000",
                      "123e4567-e89b-12d3-a456-42661417400",
                      "123e4567-e89b-12d3-a456-4266141740000",
                      "../123e4567-e89b-12d3-a456-426614174000",
                      "123e4567-e89b-12d3-a456-42661417400g"):
            with self.subTest(valor=valor):
                self.assertIsNone(agente_http.UUID.fullmatch(valor))


class UrlUtilizavelTests(unittest.TestCase):
    def test_https_simples(self) -> None:
        self.assertEqual(url_utilizavel(BASE), BASE)

    def test_barra_final_e_removida(self) -> None:
        self.assertEqual(url_utilizavel(BASE + "/"), BASE)

    def test_porto_e_preservado(self) -> None:
        self.assertEqual(url_utilizavel("https://agente.exemplo.com:8443"),
                         "https://agente.exemplo.com:8443")

    def test_porto_443_explicito_e_preservado(self) -> None:
        self.assertEqual(url_utilizavel("https://agente.exemplo.com:443/"),
                         "https://agente.exemplo.com:443")

    def test_espacos_em_volta_sao_ignorados(self) -> None:
        self.assertEqual(url_utilizavel("  " + BASE + "\n"), BASE)

    def test_hostname_fica_em_minusculas(self) -> None:
        self.assertEqual(url_utilizavel("https://AGENTE.Exemplo.com"), BASE)

    def test_string_vazia(self) -> None:
        self.assertIsNone(url_utilizavel(""))
        self.assertIsNone(url_utilizavel("   "))

    def test_scheme_diferente_de_https(self) -> None:
        for url in ("http://agente.exemplo.com", "ftp://agente.exemplo.com",
                    "agente.exemplo.com", "//agente.exemplo.com"):
            with self.subTest(url=url):
                self.assertIsNone(url_utilizavel(url))

    def test_sem_hostname(self) -> None:
        self.assertIsNone(url_utilizavel("https://"))
        self.assertIsNone(url_utilizavel("https:///caminho"))

    def test_com_userinfo(self) -> None:
        self.assertIsNone(url_utilizavel("https://user@agente.exemplo.com"))
        self.assertIsNone(url_utilizavel("https://user:pw@agente.exemplo.com"))

    def test_com_query(self) -> None:
        self.assertIsNone(url_utilizavel(BASE + "?a=1"))
        self.assertIsNone(url_utilizavel(BASE + "/?a=1"))

    def test_com_fragment(self) -> None:
        self.assertIsNone(url_utilizavel(BASE + "#x"))

    def test_com_path(self) -> None:
        self.assertIsNone(url_utilizavel(BASE + "/api"))
        self.assertIsNone(url_utilizavel(BASE + "/api/"))

    def test_porto_invalido(self) -> None:
        self.assertIsNone(url_utilizavel("https://agente.exemplo.com:abc"))
        self.assertIsNone(url_utilizavel("https://agente.exemplo.com:99999"))


class RedigirTests(unittest.TestCase):
    def test_token_vira_redigido(self) -> None:
        self.assertEqual(redigir(TOKEN), "[redigido]")

    def test_token_no_meio_do_texto(self) -> None:
        self.assertEqual(redigir(f"Bearer {TOKEN} falhou"),
                         "Bearer [redigido] falhou")

    def test_varios_tokens(self) -> None:
        self.assertEqual(redigir(f"{TOKEN} e {'B' * 50}"),
                         "[redigido] e [redigido]")

    def test_sequencia_mais_longa_e_uma_so_redacao(self) -> None:
        self.assertEqual(redigir("A" * 100), "[redigido]")

    def test_sequencia_curta_nao_e_tocada(self) -> None:
        texto = "A" * 42
        self.assertEqual(redigir(texto), texto)

    def test_uuid_nao_e_redigido(self) -> None:
        uuid = "123e4567-e89b-12d3-a456-426614174000"
        self.assertEqual(redigir(f"job {uuid}"), f"job {uuid}")

    def test_texto_vazio(self) -> None:
        self.assertEqual(redigir(""), "")

    def test_none_e_convertido_com_str(self) -> None:
        self.assertEqual(redigir(None), "None")

    def test_excecao_e_convertida_com_str(self) -> None:
        self.assertEqual(redigir(ValueError(f"x {TOKEN}")), "x [redigido]")

    def test_devolve_sempre_str(self) -> None:
        self.assertIsInstance(redigir(12345), str)
        self.assertEqual(redigir(12345), "12345")


class ClassificarTests(unittest.TestCase):
    def test_2xx_e_confirmado(self) -> None:
        for status in (200, 201, 204, 299):
            with self.subTest(status=status):
                self.assertEqual(classificar(status), "confirmado")

    def test_404_e_409_sao_stale(self) -> None:
        for status in (404, 409):
            with self.subTest(status=status):
                self.assertEqual(classificar(status), "stale")

    def test_config(self) -> None:
        for status in (400, 401, 403, 405, 413):
            with self.subTest(status=status):
                self.assertEqual(classificar(status), "config")

    def test_resto_e_transporte(self) -> None:
        for status in (0, 100, 199, 300, 302, 408, 422, 429, 500, 502, 503, 599):
            with self.subTest(status=status):
                self.assertEqual(classificar(status), "transporte")


class CanalAgenteConstrucaoTests(unittest.TestCase):
    def test_cria_cliente_httpx_com_as_garantias(self) -> None:
        with mock.patch.object(agente_http.httpx, "Client") as cliente:
            canal = CanalAgente(BASE, TOKEN)
        cliente.assert_called_once_with(
            base_url=BASE,
            headers={"Authorization": f"Bearer {TOKEN}"},
            timeout=30.0,
            follow_redirects=False,
        )
        self.assertIs(canal._http, cliente.return_value)

    def test_url_invalida_levanta_valueerror_sem_dizer_o_valor(self) -> None:
        url = "http://segredo.exemplo.com"
        with mock.patch.object(agente_http.httpx, "Client") as cliente:
            with self.assertRaises(ValueError) as ctx:
                CanalAgente(url, TOKEN)
        cliente.assert_not_called()
        self.assertNotIn("segredo", str(ctx.exception))

    def test_url_que_so_difere_na_normalizacao_e_recusada(self) -> None:
        # url_utilizavel("https://h/") devolve "https://h" != entrada.
        for url in (BASE + "/", " " + BASE, "https://AGENTE.exemplo.com"):
            with self.subTest(url=url):
                with mock.patch.object(agente_http.httpx, "Client") as cliente:
                    with self.assertRaises(ValueError):
                        CanalAgente(url, TOKEN)
                cliente.assert_not_called()

    def test_token_fora_da_forma_levanta_valueerror_sem_o_valor(self) -> None:
        mau = "curto-" + "x" * 5
        with mock.patch.object(agente_http.httpx, "Client") as cliente:
            with self.assertRaises(ValueError) as ctx:
                CanalAgente(BASE, mau)
        cliente.assert_not_called()
        self.assertNotIn(mau, str(ctx.exception))

    def test_token_vazio_ou_nulo(self) -> None:
        for token in ("", None):
            with self.subTest(token=token):
                with mock.patch.object(agente_http.httpx, "Client"):
                    with self.assertRaises(ValueError):
                        CanalAgente(BASE, token)  # type: ignore[arg-type]

    def test_fechar_fecha_o_cliente(self) -> None:
        with mock.patch.object(agente_http.httpx, "Client") as cliente:
            canal = CanalAgente(BASE, TOKEN)
            canal.fechar()
        cliente.return_value.close.assert_called_once_with()


class CanalAgentePedidosTests(unittest.TestCase):
    def setUp(self) -> None:
        patcher = mock.patch.object(agente_http.httpx, "Client")
        self.cliente = patcher.start().return_value
        self.addCleanup(patcher.stop)
        sono = mock.patch("nucleo.http.time.sleep")
        self.sono = sono.start()
        self.addCleanup(sono.stop)
        self.canal = CanalAgente(BASE, TOKEN)

    def test_post_envia_corpo_como_json(self) -> None:
        resposta = httpx.Response(200)
        self.cliente.post.return_value = resposta
        corpo = {"a": 1}
        self.assertIs(self.canal.post("/rota", corpo), resposta)
        self.cliente.post.assert_called_once_with("/rota", json=corpo)

    def test_get_chama_o_path(self) -> None:
        resposta = httpx.Response(200)
        self.cliente.get.return_value = resposta
        self.assertIs(self.canal.get("/rota"), resposta)
        self.cliente.get.assert_called_once_with("/rota")

    def test_4xx_nao_transitorio_nao_e_repetido(self) -> None:
        self.cliente.get.return_value = httpx.Response(404)
        self.assertEqual(self.canal.get("/rota").status_code, 404)
        self.assertEqual(self.cliente.get.call_count, 1)
        self.sono.assert_not_called()

    def test_5xx_e_repetido_ate_haver_sucesso(self) -> None:
        self.cliente.get.side_effect = [httpx.Response(503),
                                        httpx.Response(200)]
        self.assertEqual(self.canal.get("/rota").status_code, 200)
        self.assertEqual(self.cliente.get.call_count, 2)
        self.sono.assert_called_once_with(1.0)

    def test_5xx_persistente_devolve_a_ultima_resposta_apos_3_tentativas(self) -> None:
        self.cliente.post.return_value = httpx.Response(500)
        self.assertEqual(self.canal.post("/rota", {}).status_code, 500)
        self.assertEqual(self.cliente.post.call_count, 3)
        self.assertEqual([c.args[0] for c in self.sono.call_args_list],
                         [1.0, 2.0])

    def test_429_respeita_retry_after(self) -> None:
        self.cliente.get.side_effect = [
            httpx.Response(429, headers={"retry-after": "7"}),
            httpx.Response(200),
        ]
        self.assertEqual(self.canal.get("/rota").status_code, 200)
        self.sono.assert_called_once_with(7.0)

    def test_erro_de_rede_vira_erro_transporte(self) -> None:
        original = httpx.ConnectError("sem rede")
        self.cliente.get.side_effect = original
        with self.assertRaises(ErroTransporte) as ctx:
            self.canal.get("/rota")
        self.assertEqual(str(ctx.exception), "sem rede")
        self.assertIs(ctx.exception.__cause__, original)

    def test_timeout_vira_erro_transporte(self) -> None:
        self.cliente.post.side_effect = httpx.ReadTimeout("demorou")
        with self.assertRaises(ErroTransporte):
            self.canal.post("/rota", {})

    def test_erro_transporte_redige_tokens_na_mensagem(self) -> None:
        self.cliente.get.side_effect = httpx.ConnectError(f"falha {TOKEN}")
        with self.assertRaises(ErroTransporte) as ctx:
            self.canal.get("/rota")
        self.assertNotIn(TOKEN, str(ctx.exception))
        self.assertEqual(str(ctx.exception), "falha [redigido]")

    def test_excecao_que_nao_e_do_httpx_propaga_tal_e_qual(self) -> None:
        self.cliente.get.side_effect = RuntimeError("bug")
        with self.assertRaises(RuntimeError):
            self.canal.get("/rota")

    def test_erro_transporte_e_uma_exception(self) -> None:
        self.assertTrue(issubclass(ErroTransporte, Exception))


if __name__ == "__main__":
    unittest.main()
