"""Testes de `descoberta/recolha.py` — o laço de recolha das páginas escolhidas.

Documentam o comportamento atual do módulo, sem rede nem base de dados: o
`buscar` é sempre uma função falsa que devolve `web.Resposta` fabricadas ou
levanta `web.ErroWeb`; a conversão para `Documento` é a real (`texto`), que
não vai à rede.
"""

from __future__ import annotations

import unittest
from unittest import mock

from descoberta import paginas, recolha, texto, web
from descoberta.recolha import CacheDeBusca, Falha, Recolha, recolher


def resposta(url="https://loja.pt/", corpo="<html><head><title>Olá</title></head>"
             "<body><p>Texto da página</p></body></html>", *, sha="abc123",
             obtido_em="2026-01-02T03:04:05Z", codificacao="utf-8"):
    return web.Resposta(
        url_final=url, corpo=corpo.encode(codificacao), sha256=sha, estado=200,
        tipo="text/html", codificacao=codificacao, obtido_em=obtido_em,
        cadeia=(url,))


def pagina(url, origem="descoberta", campo=""):
    return paginas.Pagina(url=url, origem=origem, campo=campo)


def selecao(*paginas_):
    return paginas.Selecao(paginas=tuple(paginas_))


class FalhaTest(unittest.TestCase):
    def test_valores_por_omissao(self):
        f = Falha("https://loja.pt/x", "timeout")
        self.assertEqual((f.url, f.motivo), ("https://loja.pt/x", "timeout"))
        self.assertEqual((f.detalhe, f.campo, f.origem), ("", "", ""))

    def test_e_imutavel(self):
        f = Falha("https://loja.pt/x", "timeout")
        with self.assertRaises(Exception):
            f.motivo = "erro_de_rede"

    def test_igualdade_por_valor(self):
        self.assertEqual(Falha("u", "timeout"), Falha("u", "timeout"))
        self.assertNotEqual(Falha("u", "timeout"), Falha("u", "erro_de_rede"))


class RecolhaTest(unittest.TestCase):
    def test_vazia_por_omissao(self):
        r = Recolha()
        self.assertEqual(r.documentos, ())
        self.assertEqual(r.falhas, ())

    def test_e_imutavel(self):
        with self.assertRaises(Exception):
            Recolha().documentos = (texto.Documento(),)

    def test_exporta_a_api_publica(self):
        self.assertEqual(recolha.__all__, ["Falha", "Recolha", "CacheDeBusca", "recolher"])


class RecolherTest(unittest.TestCase):
    def test_selecao_vazia_nao_chama_o_buscar(self):
        buscar = mock.Mock()
        r = recolher(selecao(), buscar=buscar)
        self.assertEqual(r, Recolha())
        buscar.assert_not_called()

    def test_pede_cada_pagina_com_os_tipos_html(self):
        buscar = mock.Mock(return_value=resposta())
        recolher(selecao(pagina("https://loja.pt/a"), pagina("https://loja.pt/b")),
                 buscar=buscar)
        self.assertEqual(buscar.call_args_list, [
            mock.call("https://loja.pt/a", tipos=web.TIPOS_HTML),
            mock.call("https://loja.pt/b", tipos=web.TIPOS_HTML),
        ])

    def test_pagina_lida_vira_documento_com_proveniencia(self):
        buscar = mock.Mock(return_value=resposta(
            "HTTPS://Loja.PT:443/x#top", sha="deadbeef",
            obtido_em="2026-05-06T07:08:09Z"))
        r = recolher(selecao(pagina("https://loja.pt/x")), buscar=buscar)
        self.assertEqual(r.falhas, ())
        self.assertEqual(len(r.documentos), 1)
        doc = r.documentos[0]
        self.assertIsInstance(doc, texto.Documento)
        self.assertEqual(doc.url, "https://loja.pt/x")
        self.assertEqual(doc.titulo, "Olá")
        self.assertIn("Texto da página", doc.texto)
        self.assertEqual(doc.sha256, "deadbeef")
        self.assertEqual(doc.obtido_em, "2026-05-06T07:08:09Z")

    def test_entrega_a_resposta_ao_texto_da_resposta(self):
        r1 = resposta("https://loja.pt/a")
        doc = texto.Documento(url="u", titulo="t", texto="x")
        with mock.patch.object(recolha.texto, "da_resposta", return_value=doc) as conv:
            r = recolher(selecao(pagina("https://loja.pt/a")),
                         buscar=mock.Mock(return_value=r1))
        conv.assert_called_once_with(r1)
        self.assertEqual(r.documentos, (doc,))

    def test_corpo_vazio_da_documento_vazio_e_nao_falha(self):
        buscar = mock.Mock(return_value=resposta("https://loja.pt/v", corpo=""))
        r = recolher(selecao(pagina("https://loja.pt/v")), buscar=buscar)
        self.assertEqual(r.falhas, ())
        self.assertEqual(r.documentos[0].titulo, "")
        self.assertEqual(r.documentos[0].texto, "")
        self.assertEqual(r.documentos[0].url, "https://loja.pt/v")

    def test_codificacao_inventada_nao_rebenta(self):
        resp = resposta("https://loja.pt/c", corpo="<p>Olá</p>")
        resp = web.Resposta(**{**resp.__dict__, "codificacao": "nao-existe"})
        r = recolher(selecao(pagina("https://loja.pt/c")),
                     buscar=mock.Mock(return_value=resp))
        self.assertEqual(r.falhas, ())
        self.assertIn("Olá", r.documentos[0].texto)

    def test_erro_web_vira_falha_com_a_proveniencia_da_escolha(self):
        erro = web.ErroWeb("timeout", "demorou demasiado", url="https://loja.pt/x")
        buscar = mock.Mock(side_effect=erro)
        r = recolher(selecao(pagina("https://loja.pt/x", "homepage", "contacto")),
                     buscar=buscar)
        self.assertEqual(r.documentos, ())
        self.assertEqual(r.falhas, (Falha(
            "https://loja.pt/x", "timeout", "demorou demasiado",
            "contacto", "homepage"),))

    def test_falha_usa_o_url_da_pagina_e_nao_o_do_erro(self):
        erro = web.ErroWeb("erro_de_rede", "caiu", url="https://outro.pt/")
        r = recolher(selecao(pagina("https://loja.pt/x")),
                     buscar=mock.Mock(side_effect=erro))
        self.assertEqual(r.falhas[0].url, "https://loja.pt/x")

    def test_falha_sem_campo_fica_com_campo_vazio(self):
        erro = web.ErroWeb("status_invalido", "404")
        r = recolher(selecao(pagina("https://loja.pt/x")),
                     buscar=mock.Mock(side_effect=erro))
        self.assertEqual(r.falhas[0].campo, "")
        self.assertEqual(r.falhas[0].origem, "descoberta")

    def test_uma_falha_nao_interrompe_as_outras(self):
        erro = web.ErroWeb("tipo_invalido", "não é html")
        ok_a, ok_c = resposta("https://loja.pt/a"), resposta("https://loja.pt/c")
        buscar = mock.Mock(side_effect=[ok_a, erro, ok_c])
        r = recolher(selecao(pagina("https://loja.pt/a"), pagina("https://loja.pt/b"),
                             pagina("https://loja.pt/c")), buscar=buscar)
        self.assertEqual([d.url for d in r.documentos],
                         ["https://loja.pt/a", "https://loja.pt/c"])
        self.assertEqual([f.url for f in r.falhas], ["https://loja.pt/b"])
        self.assertEqual(buscar.call_count, 3)

    def test_so_falhas_da_zero_documentos(self):
        erro = web.ErroWeb("erro_de_rede", "caiu")
        r = recolher(selecao(pagina("https://loja.pt/a"), pagina("https://loja.pt/b")),
                     buscar=mock.Mock(side_effect=erro))
        self.assertEqual(r.documentos, ())
        self.assertEqual(len(r.falhas), 2)

    def test_mantem_a_ordem_da_selecao(self):
        urls = [f"https://loja.pt/{i}" for i in range(5)]
        buscar = mock.Mock(side_effect=lambda url, **_: resposta(url))
        r = recolher(selecao(*(pagina(u) for u in urls)), buscar=buscar)
        self.assertEqual([d.url for d in r.documentos], urls)

    def test_resultado_usa_tuplos(self):
        r = recolher(selecao(pagina("https://loja.pt/a")),
                     buscar=mock.Mock(return_value=resposta()))
        self.assertIsInstance(r.documentos, tuple)
        self.assertIsInstance(r.falhas, tuple)

    def test_excecao_que_nao_e_erro_web_sobe(self):
        buscar = mock.Mock(side_effect=RuntimeError("bug"))
        with self.assertRaises(RuntimeError):
            recolher(selecao(pagina("https://loja.pt/a")), buscar=buscar)

    def test_buscar_por_omissao_e_a_fronteira_web(self):
        self.assertIs(recolher.__kwdefaults__["buscar"], web.buscar)

    def test_buscar_so_por_palavra_chave(self):
        with self.assertRaises(TypeError):
            recolher(selecao(), mock.Mock())


class CacheDeBuscaTest(unittest.TestCase):
    def test_primeiro_pedido_vai_ao_buscar_com_os_argumentos(self):
        resp = resposta()
        buscar = mock.Mock(return_value=resp)
        cache = CacheDeBusca(buscar)
        r = cache("https://loja.pt/", tipos=web.TIPOS_HTML, extra=1)
        self.assertIs(r, resp)
        buscar.assert_called_once_with(
            "https://loja.pt/", tipos=web.TIPOS_HTML, extra=1)

    def test_segundo_pedido_igual_vem_da_cache(self):
        resp = resposta()
        buscar = mock.Mock(return_value=resp)
        cache = CacheDeBusca(buscar)
        a = cache("https://loja.pt/", tipos=web.TIPOS_HTML)
        b = cache("https://loja.pt/", tipos=web.TIPOS_HTML)
        self.assertIs(a, b)
        self.assertEqual(buscar.call_count, 1)

    def test_escritas_diferentes_do_mesmo_url_partilham_a_entrada(self):
        buscar = mock.Mock(return_value=resposta())
        cache = CacheDeBusca(buscar)
        cache("https://loja.pt", tipos=web.TIPOS_HTML)
        cache("HTTPS://Loja.PT:443/#topo", tipos=web.TIPOS_HTML)
        self.assertEqual(buscar.call_count, 1)

    def test_tipos_sao_normalizados_e_a_ordem_nao_conta(self):
        buscar = mock.Mock(return_value=resposta())
        cache = CacheDeBusca(buscar)
        cache("https://loja.pt/", tipos=("text/html", "application/xhtml+xml"))
        cache("https://loja.pt/", tipos=[" Application/XHTML+xml ", "TEXT/HTML"])
        self.assertEqual(buscar.call_count, 1)

    def test_tipos_diferentes_nao_partilham_a_entrada(self):
        buscar = mock.Mock(return_value=resposta())
        cache = CacheDeBusca(buscar)
        cache("https://loja.pt/", tipos=web.TIPOS_HTML)
        cache("https://loja.pt/", tipos=web.TIPOS_ROBOTS)
        self.assertEqual(buscar.call_count, 2)

    def test_urls_diferentes_nao_partilham_a_entrada(self):
        buscar = mock.Mock(return_value=resposta())
        cache = CacheDeBusca(buscar)
        cache("https://loja.pt/a", tipos=web.TIPOS_HTML)
        cache("https://loja.pt/b", tipos=web.TIPOS_HTML)
        self.assertEqual(buscar.call_count, 2)

    def test_url_sem_forma_canonica_usa_o_proprio_url_como_chave(self):
        buscar = mock.Mock(return_value=resposta())
        cache = CacheDeBusca(buscar)
        cache("mailto:a@loja.pt", tipos=web.TIPOS_HTML)
        cache("mailto:a@loja.pt", tipos=web.TIPOS_HTML)
        cache("mailto:b@loja.pt", tipos=web.TIPOS_HTML)
        self.assertEqual(buscar.call_count, 2)

    def test_erro_web_sobe_como_veio(self):
        erro = web.ErroWeb("timeout", "demorou")
        cache = CacheDeBusca(mock.Mock(side_effect=erro))
        with self.assertRaises(web.ErroWeb) as ctx:
            cache("https://loja.pt/", tipos=web.TIPOS_HTML)
        self.assertIs(ctx.exception, erro)

    def test_erro_nao_fica_memoizado(self):
        resp = resposta()
        buscar = mock.Mock(side_effect=[web.ErroWeb("timeout", "demorou"), resp])
        cache = CacheDeBusca(buscar)
        with self.assertRaises(web.ErroWeb):
            cache("https://loja.pt/", tipos=web.TIPOS_HTML)
        self.assertIs(cache("https://loja.pt/", tipos=web.TIPOS_HTML), resp)
        self.assertEqual(buscar.call_count, 2)

    def test_tipos_e_obrigatorio_e_so_por_palavra_chave(self):
        cache = CacheDeBusca(mock.Mock())
        with self.assertRaises(TypeError):
            cache("https://loja.pt/")
        with self.assertRaises(TypeError):
            cache("https://loja.pt/", web.TIPOS_HTML)

    def test_caches_distintas_nao_partilham_estado(self):
        buscar = mock.Mock(return_value=resposta())
        a, b = CacheDeBusca(buscar), CacheDeBusca(buscar)
        a("https://loja.pt/", tipos=web.TIPOS_HTML)
        b("https://loja.pt/", tipos=web.TIPOS_HTML)
        self.assertEqual(buscar.call_count, 2)

    def test_serve_de_buscar_ao_recolher(self):
        buscar = mock.Mock(return_value=resposta("https://loja.pt/"))
        cache = CacheDeBusca(buscar)
        cache("https://loja.pt", tipos=web.TIPOS_HTML)  # a seleção já a tinha pedido
        r = recolher(selecao(pagina("https://loja.pt/", "homepage")), buscar=cache)
        self.assertEqual(len(r.documentos), 1)
        self.assertEqual(buscar.call_count, 1)


if __name__ == "__main__":
    unittest.main()
