#!/usr/bin/env python3
"""Testes do adaptador Shopify em GraphQL Admin API (M3-R1).

O contrato que se prova aqui é o de sempre: o adaptador entrega ao motor o
dict de encomenda com as chaves do REST, e o Protocol Comercio não mudou. O
que muda é o transporte, e por isso quase tudo passa por um
`httpx.MockTransport` que devolve respostas GraphQL pequenas e fixas -- nenhum
teste toca em rede ou em credenciais.

    python -m unittest test_shopify -v
"""

from __future__ import annotations

import contextlib
import io
import json
import re
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock
from urllib.parse import parse_qs
from zoneinfo import ZoneInfo

import httpx

import comercio.shopify as modulo
from comercio import criar as criar_comercio
from comercio.shopify import (
    ErroCredencial,
    ErroShopify,
    Shopify,
    resolver_encomenda,
    resumir_encomenda,
)
from nucleo.config import CREDENCIAL_SHOPIFY_AGENTE, NAO_PEDIDO
from nucleo.protocolos import Comercio

CFG = SimpleNamespace(
    plataforma="shopify",
    shopify_store="a-loja.myshopify.com",
    shopify_client_id="id-falso",
    shopify_client_secret="segredo-falso",
)


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures: um nó do GraphQL, e uma resposta à volta dele
# ─────────────────────────────────────────────────────────────────────────────

def no(**over: object) -> dict:
    """Uma encomenda completa, como o GraphQL a devolve."""
    base: dict[str, object] = {
        "legacyResourceId": "5001",
        "name": "#21910",
        "email": "cliente@cliente.example",
        "phone": "+351 912 345 678",
        "createdAt": "2026-08-10T10:00:00Z",
        "cancelledAt": None,
        "displayFinancialStatus": "PAID",
        "displayFulfillmentStatus": "FULFILLED",
        "currentTotalPriceSet": {"shopMoney": {"amount": "45.90", "currencyCode": "EUR"}},
        "billingAddress": {"firstName": "Marta", "lastName": "Exemplo"},
        "shippingAddress": {"zip": "1234-567", "phone": None},
        "fulfillments": [{
            "legacyResourceId": "9001",
            "displayStatus": "DELIVERED",
            "trackingInfo": [{"number": "RR123", "company": "CTT",
                              "url": "https://ctt.example/RR123"}],
        }],
    }
    base.update(over)
    # `fulfillmentsCount` acompanha a lista, a menos que o teste o fixe.
    if "fulfillmentsCount" not in over and isinstance(base["fulfillments"], list):
        base["fulfillmentsCount"] = contagem(len(base["fulfillments"]))
    return base


def contagem(total: int, precisao: str = "EXACT") -> dict:
    return {"count": total, "precision": precisao}


def expedicao(n: int, estado: str = "IN_TRANSIT") -> dict:
    return {"legacyResourceId": str(9000 + n), "displayStatus": estado,
            "trackingInfo": [{"number": f"RR{n}", "company": "CTT", "url": None}]}


def pagina(nos: list[dict], seguinte: str | None = None) -> dict:
    return {"data": {"orders": {
        "nodes": nos,
        "pageInfo": {"hasNextPage": seguinte is not None, "endCursor": seguinte},
    }}}


FUSO_LISBOA = {"data": {"shop": {"ianaTimezone": "Europe/Lisbon"}}}


def fuso(nome: str) -> dict:
    return {"data": {"shop": {"ianaTimezone": nome}}}


class Loja:
    """A Shopify falsa: responde por ordem, e guarda o que lhe foi pedido."""

    def __init__(self, *respostas: dict | httpx.Response,
                 fuso: dict | httpx.Response | None = None) -> None:
        self.fila = list(respostas)
        self.pedidos: list[dict] = []
        # A consulta do fuso da loja não gasta a fila nem entra em `pedidos`:
        # a quase totalidade dos testes fala de encomendas, não de fusos.
        self.pedidos_fuso: list[dict] = []
        self.fuso = fuso if fuso is not None else FUSO_LISBOA
        self.tokens = 0
        # O cliente real carrega o contexto TLS ao nascer (meio segundo no
        # Windows, por teste); o adaptador nasce já com o transporte falso.
        transporte = httpx.MockTransport(self._responder)
        cliente_real = httpx.Client
        with mock.patch.object(modulo.httpx, "Client",
                               lambda **kw: cliente_real(transport=transporte)):
            self.adaptador = criar_comercio(CFG)

    def _responder(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/admin/oauth/access_token":
            self.tokens += 1
            return httpx.Response(200, json={"access_token": "token-falso"})
        corpo = json.loads(request.content)
        if "ianaTimezone" in corpo["query"]:
            self.pedidos_fuso.append(corpo)
            return (self.fuso if isinstance(self.fuso, httpx.Response)
                    else httpx.Response(200, json=self.fuso))
        self.pedidos.append({
            "url": str(request.url),
            "token": request.headers.get("x-shopify-access-token"),
            "query": corpo["query"],
            "variaveis": corpo["variables"],
        })
        if not self.fila:
            raise AssertionError("pedido a mais à Shopify falsa")
        resposta = self.fila.pop(0)
        return resposta if isinstance(resposta, httpx.Response) else httpx.Response(200, json=resposta)


class Base(unittest.TestCase):
    def setUp(self) -> None:
        # As esperas reais (throttle, 5xx) tornavam a suite lenta; o que se
        # testa é a decisão de esperar e quanto, não o relógio.
        self.sono = mock.patch("time.sleep").start()
        self.addCleanup(mock.patch.stopall)


# ─────────────────────────────────────────────────────────────────────────────
# Encomendas: encontrada, inexistente, antiga
# ─────────────────────────────────────────────────────────────────────────────

class PorNumero(Base):
    def test_encomenda_encontrada_no_formato_que_o_motor_le(self) -> None:
        loja = Loja(pagina([no()]))
        [enc] = loja.adaptador.por_numero("21910")
        self.assertEqual(enc, {
            "id": 5001,
            "name": "#21910",
            "email": "cliente@cliente.example",
            "contact_email": None,
            # 10:00 UTC, no fuso da loja (Lisboa, verão): como o REST o dava.
            "created_at": "2026-08-10T11:00:00+01:00",
            "cancelled_at": None,
            "financial_status": "paid",
            "fulfillment_status": "fulfilled",
            "fulfillments": [{
                "id": 9001,
                "tracking_number": "RR123",
                "tracking_company": "CTT",
                "tracking_url": "https://ctt.example/RR123",
                "shipment_status": "delivered",
            }],
            "customer": {"first_name": "Marta", "last_name": "Exemplo",
                         "phone": "+351 912 345 678"},
            "shipping_address": {"zip": "1234-567", "phone": None},
            "current_total_price": "45.90",
            "currency": "EUR",
        })

    def test_pede_pelo_nome_com_cardinal(self) -> None:
        loja = Loja(pagina([]))
        loja.adaptador.por_numero("21910")
        self.assertEqual(loja.pedidos[0]["variaveis"]["pesquisa"], "name:#21910")

    def test_encomenda_inexistente_devolve_lista_vazia(self) -> None:
        loja = Loja(pagina([]), pagina([]))
        self.assertEqual(loja.adaptador.por_numero("99999"), [])
        self.assertIsNone(loja.adaptador.encomenda("99999", "cliente@cliente.example"))

    def test_so_passa_o_nome_exato(self) -> None:
        """A pesquisa da Shopify aceita parecidos; o número que o cliente
        escreveu não pode acabar numa encomenda com outro número."""
        loja = Loja(pagina([no(name="#219100"), no(name="#21910", legacyResourceId="5002")]))
        nomes = [(e["name"], e["id"]) for e in loja.adaptador.por_numero("21910")]
        self.assertEqual(nomes, [("#21910", 5002)])

    def test_encomenda_com_mais_de_60_dias_quando_o_scope_a_deixa_ver(self) -> None:
        """Com read_all_orders a Shopify devolve-a; o adaptador não põe janela
        nenhuma por cima. Sem o scope, a Shopify devolve lista vazia e o caso
        escala -- é a Shopify que decide, não este código."""
        antiga = no(createdAt="2026-05-01T09:00:00Z")
        loja = Loja(pagina([antiga]))
        [enc] = loja.adaptador.por_numero("21910")
        self.assertEqual(enc["created_at"], "2026-05-01T10:00:00+01:00")
        pesquisa = loja.pedidos[0]["variaveis"]["pesquisa"]
        self.assertNotIn("created_at", pesquisa)
        self.assertNotIn("processed_at", pesquisa)

    def test_encomenda_com_email_exato_devolve_a_encomenda(self) -> None:
        loja = Loja(pagina([no()]), pagina([no()]))
        self.assertEqual(
            loja.adaptador.encomenda("21910", "CLIENTE@cliente.example")["id"], 5001)
        self.assertIsNone(loja.adaptador.encomenda("21910", "outra@pessoa.example"))


class PorEmail(Base):
    def test_devolve_as_encomendas_do_email(self) -> None:
        loja = Loja(pagina([no(), no(name="#21800", legacyResourceId="5000")]))
        nomes = [e["name"] for e in loja.adaptador.por_email("cliente@cliente.example")]
        self.assertEqual(nomes, ["#21910", "#21800"])
        self.assertEqual(loja.pedidos[0]["variaveis"]["pesquisa"],
                         "email:cliente@cliente.example")

    def test_so_passa_o_email_exato(self) -> None:
        """É este resultado que, sozinho, revela a encomenda sem número
        (nível 3): um parecido a mais mostrava a compra de outro cliente."""
        loja = Loja(pagina([
            no(email="cliente@cliente.example.pt", name="#1"),
            no(email="CLIENTE@cliente.example", name="#2", legacyResourceId="2"),
            no(email=None, name="#3", legacyResourceId="3"),
        ]))
        nomes = [e["name"] for e in loja.adaptador.por_email("cliente@cliente.example")]
        self.assertEqual(nomes, ["#2"])

    def test_email_hostil_nao_alarga_a_pesquisa(self) -> None:
        """O remetente escreve o que quiser: aspas e operadores não podem
        sair da pesquisa, e o filtro exato apanha o resto."""
        hostil = 'a@b.pt" OR name:*'
        loja = Loja(pagina([no()]))
        resultado = loja.adaptador.por_email(hostil)
        pesquisa = loja.pedidos[0]["variaveis"]["pesquisa"]
        self.assertEqual(pesquisa, 'email:"a@b.pt\\" OR name:*"')
        self.assertEqual(resultado, [])

    def test_ha_um_teto_de_dez_encomendas(self) -> None:
        nos = [no(name=f"#{n}", legacyResourceId=str(n)) for n in range(1, 11)]
        loja = Loja(pagina(nos, seguinte="c1"))
        self.assertEqual(len(loja.adaptador.por_email("cliente@cliente.example")), 10)
        self.assertEqual(len(loja.pedidos), 1)


# ─────────────────────────────────────────────────────────────────────────────
# Paginação
# ─────────────────────────────────────────────────────────────────────────────

class Paginacao(Base):
    def test_segue_o_cursor_ate_a_ultima_pagina(self) -> None:
        loja = Loja(
            pagina([no(name="#1", legacyResourceId="1")], seguinte="c1"),
            pagina([no(name="#1", legacyResourceId="2")], seguinte="c2"),
            pagina([no(name="#1", legacyResourceId="3")]),
        )
        ids = [e["id"] for e in loja.adaptador.por_numero("1")]
        self.assertEqual(ids, [1, 2, 3])
        self.assertEqual([p["variaveis"]["depois"] for p in loja.pedidos],
                         [None, "c1", "c2"])

    def _paginas_sem_fim(self, quantas: int) -> list[dict]:
        return [pagina([no(name="#1", legacyResourceId=str(n))], seguinte=f"c{n}")
                for n in range(1, quantas + 1)]

    def test_no_teto_de_paginas_com_mais_por_ver_e_erro(self) -> None:
        loja = Loja(*self._paginas_sem_fim(8))
        with mock.patch.object(modulo, "log") as registo, \
                self.assertRaises(ErroShopify) as erro:
            loja.adaptador.por_numero("1")
        self.assertEqual(len(loja.pedidos), modulo._PAGINAS_MAX)
        self.assertIn("truncada", str(erro.exception))
        self.assertEqual(registo.call_args.args[0], "shopify-paginacao-truncada")

    def test_por_email_no_teto_de_paginas_tambem_e_erro(self) -> None:
        # Páginas cheias de outros emails: nada aceite, e mesmo assim há mais.
        outras = [pagina([no(email="outro@x.pt", legacyResourceId=str(n))],
                         seguinte=f"c{n}") for n in range(1, 8)]
        with mock.patch.object(modulo, "log"), self.assertRaises(ErroShopify):
            Loja(*outras).adaptador.por_email("cliente@cliente.example")

    def test_ultima_pagina_do_teto_sem_mais_por_ver_e_sucesso(self) -> None:
        respostas = self._paginas_sem_fim(modulo._PAGINAS_MAX - 1)
        respostas.append(pagina([no(name="#1", legacyResourceId="99")]))
        loja = Loja(*respostas)
        self.assertEqual(len(loja.adaptador.por_numero("1")), modulo._PAGINAS_MAX)

    def test_pagina_seguinte_sem_cursor_e_erro(self) -> None:
        for cursor in (None, "", 7):
            with self.subTest(cursor=cursor):
                resposta = pagina([no()])
                resposta["data"]["orders"]["pageInfo"] = {
                    "hasNextPage": True, "endCursor": cursor}
                with self.assertRaises(ErroShopify):
                    Loja(resposta).adaptador.por_numero("21910")

    def test_endcursor_ausente_com_pagina_seguinte_e_erro(self) -> None:
        resposta = pagina([no()])
        resposta["data"]["orders"]["pageInfo"] = {"hasNextPage": True}
        with self.assertRaises(ErroShopify):
            Loja(resposta).adaptador.por_numero("21910")

    def test_pageinfo_ausente_ou_malformado_nao_e_o_fim_da_pesquisa(self) -> None:
        for descricao, page_info in (
            ("ausente", "__ausente__"), ("null", None), ("lista", []),
            ("texto", "fim"), ("vazio", {}),
            ("sem_hasNextPage", {"endCursor": "c1"}),
            ("hasNextPage_null", {"hasNextPage": None, "endCursor": None}),
            ("hasNextPage_texto", {"hasNextPage": "false", "endCursor": None}),
        ):
            with self.subTest(descricao):
                resposta = pagina([no()])
                if page_info == "__ausente__":
                    del resposta["data"]["orders"]["pageInfo"]
                else:
                    resposta["data"]["orders"]["pageInfo"] = page_info
                with self.assertRaises(ErroShopify):
                    Loja(resposta).adaptador.por_numero("21910")

    def test_o_erro_de_paginacao_nao_leva_o_termo_da_pesquisa(self) -> None:
        email = "cliente.privado@cliente.example"
        loja = Loja(*self._paginas_sem_fim(6))
        with mock.patch.object(modulo, "log") as registo, \
                self.assertRaises(ErroShopify) as erro:
            loja.adaptador.por_email(email)
        registado = repr(registo.call_args_list)
        self.assertNotIn(email, registado)
        self.assertNotIn("cliente.privado", registado)
        self.assertNotIn(email, str(erro.exception))
        self.assertEqual(registo.call_args.kwargs,
                         {"tipo": "email", "paginas": modulo._PAGINAS_MAX})

    def test_paginacao_completa_normal_continua_a_funcionar_por_email(self) -> None:
        loja = Loja(
            pagina([no(name="#1", legacyResourceId="1")], seguinte="c1"),
            pagina([no(name="#2", legacyResourceId="2", email="outro@x.pt")], seguinte="c2"),
            pagina([no(name="#3", legacyResourceId="3")]),
        )
        nomes = [e["name"] for e in loja.adaptador.por_email("cliente@cliente.example")]
        self.assertEqual(nomes, ["#1", "#3"])

    def test_a_pagina_pedida_e_pequena_por_causa_do_custo(self) -> None:
        """A Shopify recusa consultas acima de 1000 pontos de custo pedido, e
        o custo escala com o `first`."""
        loja = Loja(pagina([]))
        loja.adaptador.por_numero("21910")
        self.assertLessEqual(loja.pedidos[0]["variaveis"]["primeiras"], 25)


# ─────────────────────────────────────────────────────────────────────────────
# Falhas: HTTP, erros de topo do GraphQL, dados em falta
# ─────────────────────────────────────────────────────────────────────────────

class ErrosHttp(Base):
    def test_erro_permanente_sai_logo_com_o_estado(self) -> None:
        loja = Loja(httpx.Response(401, text="Invalid API key or access token"))
        with self.assertRaises(ErroShopify) as capturado:
            loja.adaptador.por_numero("21910")
        self.assertEqual(capturado.exception.estado, 401)
        self.assertIn("401", str(capturado.exception))
        self.assertEqual(len(loja.pedidos), 1)
        self.sono.assert_not_called()

    def test_3xx_nao_e_sucesso(self) -> None:
        for estado in (301, 302, 307, 308):
            with self.subTest(estado):
                loja = Loja(httpx.Response(estado, headers={"location": "https://x.example/"}))
                with self.assertRaises(ErroShopify) as erro:
                    loja.adaptador.por_numero("21910")
                self.assertEqual(erro.exception.estado, estado)
                self.assertEqual(len(loja.pedidos), 1)  # e não repete: não é transitório

    def test_3xx_com_corpo_de_encomendas_tambem_nao_e_sucesso(self) -> None:
        corpo = pagina([no()])
        loja = Loja(httpx.Response(302, json=corpo))
        with self.assertRaises(ErroShopify):
            loja.adaptador.por_numero("21910")

    def test_so_o_2xx_e_sucesso(self) -> None:
        loja = Loja(httpx.Response(200, json=pagina([no()])),
                    httpx.Response(204))
        self.assertEqual(len(loja.adaptador.por_numero("21910")), 1)
        with self.assertRaises(ErroShopify):  # 204 sem corpo: não é JSON
            loja.adaptador.por_numero("21910")

    def test_3xx_no_pedido_do_token_tambem_falha(self) -> None:
        loja = Loja(pagina([no()]))
        loja.adaptador.http = httpx.Client(transport=httpx.MockTransport(
            lambda request: httpx.Response(302, headers={"location": "https://x.example/"})))
        with self.assertRaises(RuntimeError) as erro:
            loja.adaptador.por_numero("21910")
        self.assertIn("302", str(erro.exception))

    def test_e_um_runtime_error_como_sempre_foi(self) -> None:
        loja = Loja(httpx.Response(403, text="nao"))
        with self.assertRaises(RuntimeError):
            loja.adaptador.por_email("cliente@cliente.example")

    def test_503_repete_e_sucede(self) -> None:
        loja = Loja(httpx.Response(503), pagina([no()]))
        self.assertEqual(len(loja.adaptador.por_numero("21910")), 1)
        self.assertEqual(len(loja.pedidos), 2)
        self.assertEqual(self.sono.call_count, 1)

    def test_429_esgota_as_tentativas_e_levanta(self) -> None:
        loja = Loja(httpx.Response(429), httpx.Response(429), httpx.Response(429))
        with self.assertRaises(ErroShopify) as capturado:
            loja.adaptador.por_numero("21910")
        self.assertEqual(capturado.exception.estado, 429)

    def test_resposta_que_nao_e_json(self) -> None:
        loja = Loja(httpx.Response(200, text="<html>manutencao</html>"))
        with self.assertRaises(ErroShopify):
            loja.adaptador.por_numero("21910")

    def test_resposta_json_que_nao_e_um_objeto(self) -> None:
        loja = Loja(httpx.Response(200, json=["nao", "sei"]))
        with self.assertRaises(ErroShopify):
            loja.adaptador.por_numero("21910")


class ErrosDeGraphql(Base):
    def test_errors_de_topo_levantam_mesmo_com_data_parcial(self) -> None:
        """Sem aprovação de dados protegidos a Shopify responde 200, com o
        campo a null e um `errors`. Ler o `data` como completo mostrava uma
        encomenda sem os campos que provam a quem pertence."""
        parcial = pagina([no(email=None)])
        parcial["errors"] = [{
            "message": "This app is not approved to access the Order object.",
            "extensions": {"code": "ACCESS_DENIED"},
        }]
        with self.assertRaises(ErroShopify) as capturado:
            Loja(parcial).adaptador.por_email("cliente@cliente.example")
        self.assertEqual(capturado.exception.codigos, ("ACCESS_DENIED",))
        self.assertIn("not approved", str(capturado.exception))

    def test_erro_de_sintaxe_ou_de_custo_levanta(self) -> None:
        loja = Loja({"errors": [{"message": "Query cost is 1250, which exceeds the single query max cost limit (1000).",
                                 "extensions": {"code": "MAX_COST_EXCEEDED"}}]})
        with self.assertRaises(ErroShopify) as capturado:
            loja.adaptador.por_numero("21910")
        self.assertEqual(capturado.exception.codigos, ("MAX_COST_EXCEEDED",))
        self.assertEqual(len(loja.pedidos), 1)

    def test_errors_que_nao_e_uma_lista_tambem_levanta(self) -> None:
        with self.assertRaises(ErroShopify):
            Loja({"errors": "Not Found"}).adaptador.por_numero("21910")

    def test_throttled_espera_o_que_o_balde_diz_e_repete(self) -> None:
        throttled = {
            "errors": [{"message": "Throttled", "extensions": {"code": "THROTTLED"}}],
            "extensions": {"cost": {
                "requestedQueryCost": 300,
                "throttleStatus": {"maximumAvailable": 1000, "currentlyAvailable": 100,
                                   "restoreRate": 50},
            }},
        }
        loja = Loja(throttled, pagina([no()]))
        self.assertEqual(len(loja.adaptador.por_numero("21910")), 1)
        self.assertEqual(len(loja.pedidos), 2)
        self.sono.assert_called_once_with(4.0)  # (300 - 100) / 50

    def test_throttled_sem_metadados_espera_um_segundo(self) -> None:
        throttled = {"errors": [{"message": "Throttled",
                                 "extensions": {"code": "THROTTLED"}}]}
        loja = Loja(throttled, pagina([]))
        loja.adaptador.por_numero("21910")
        self.sono.assert_called_once_with(1.0)

    def test_throttled_tem_um_teto_de_espera(self) -> None:
        throttled = {
            "errors": [{"message": "Throttled", "extensions": {"code": "THROTTLED"}}],
            "extensions": {"cost": {"requestedQueryCost": 1000, "throttleStatus": {
                "currentlyAvailable": 0, "restoreRate": 1}}},
        }
        Loja(throttled, pagina([])).adaptador.por_numero("21910")
        self.sono.assert_called_once_with(modulo._ESPERA_MAXIMA)

    def test_throttled_persistente_acaba_por_levantar(self) -> None:
        throttled = {"errors": [{"message": "Throttled",
                                 "extensions": {"code": "THROTTLED"}}]}
        loja = Loja(*[throttled] * modulo._TENTATIVAS_THROTTLE)
        with self.assertRaises(ErroShopify) as capturado:
            loja.adaptador.por_numero("21910")
        self.assertEqual(capturado.exception.codigos, ("THROTTLED",))
        self.assertEqual(len(loja.pedidos), modulo._TENTATIVAS_THROTTLE)

    def test_guarda_o_custo_da_ultima_resposta(self) -> None:
        resposta = pagina([])
        resposta["extensions"] = {"cost": {"requestedQueryCost": 42, "actualQueryCost": 7}}
        loja = Loja(resposta)
        loja.adaptador.por_numero("21910")
        self.assertEqual(loja.adaptador.ultimo_custo["actualQueryCost"], 7)


class DadosEmFalta(Base):
    ESTRUTURAIS = ("legacyResourceId", "name", "createdAt", "cancelledAt",
                   "displayFulfillmentStatus", "currentTotalPriceSet", "fulfillments")

    def _sem(self, *campos: str, **over: object) -> dict:
        n = no(**over)
        for campo in campos:
            del n[campo]
        return n

    def test_cada_campo_estrutural_em_falta_levanta(self) -> None:
        for campo in self.ESTRUTURAIS:
            with self.subTest(campo):
                with self.assertRaises(ErroShopify):
                    Loja(pagina([self._sem(campo)])).adaptador.por_numero("21910")

    def test_cada_campo_estrutural_a_null_levanta(self) -> None:
        for campo in self.ESTRUTURAIS:
            if campo == "cancelledAt":
                continue  # null é o valor legítimo de "não cancelada"
            with self.subTest(campo):
                with self.assertRaises(ErroShopify):
                    Loja(pagina([no(**{campo: None})])).adaptador.por_numero("21910")

    def test_o_dinheiro_incompleto_levanta(self) -> None:
        for descricao, valor in (
            ("sem_shopMoney", {}),
            ("shopMoney_null", {"shopMoney": None}),
            ("sem_amount", {"shopMoney": {"currencyCode": "EUR"}}),
            ("amount_vazio", {"shopMoney": {"amount": "", "currencyCode": "EUR"}}),
            ("sem_moeda", {"shopMoney": {"amount": "45.90"}}),
        ):
            with self.subTest(descricao):
                with self.assertRaises(ErroShopify):
                    Loja(pagina([no(currentTotalPriceSet=valor)])).adaptador.por_numero("21910")

    def test_payload_parcial_levanta_e_nada_vira_estado_conhecido(self) -> None:
        """Um Order só com id e nome já foi lido como "ainda não expedida"."""
        minima = {"legacyResourceId": "7", "name": "#21910"}
        with self.assertRaises(ErroShopify):
            Loja(pagina([minima])).adaptador.por_numero("21910")
        with self.assertRaises(ErroShopify):
            Loja(pagina([minima])).adaptador.por_email("cliente@cliente.example")

    def test_uma_encomenda_incompleta_estraga_a_pesquisa_toda(self) -> None:
        """Nem a boa é devolvida: uma contagem de candidatos com um a menos
        decidia a identidade (ver o teste do resolver)."""
        with self.assertRaises(ErroShopify):
            Loja(pagina([no(), self._sem("displayFulfillmentStatus", name="#21800",
                                        legacyResourceId="5000")])).adaptador.por_numero("21910")

    def test_o_resolver_nao_decide_com_um_candidato_incompleto(self) -> None:
        incompleta = self._sem("createdAt", name="#21910", legacyResourceId="5002")
        loja = Loja(pagina([no(), incompleta]))
        with self.assertRaises(ErroShopify):
            resolver_encomenda(loja.adaptador, mensagem(), "", "21910")

    def test_datas_que_nao_sao_instantes_levantam(self) -> None:
        for valor in ("2026-08-10", "2026-08-10T10:00:00", "ontem", 20260810, "  "):
            with self.subTest(createdAt=valor):
                with self.assertRaises(ErroShopify):
                    Loja(pagina([no(createdAt=valor)])).adaptador.por_numero("21910")
        with self.assertRaises(ErroShopify):
            Loja(pagina([no(cancelledAt="2026-08-12")])).adaptador.por_numero("21910")

    def test_estado_de_expedicao_que_nao_e_texto_levanta(self) -> None:
        with self.assertRaises(ErroShopify):
            Loja(pagina([no(displayFulfillmentStatus=["FULFILLED"])])).adaptador.por_numero("21910")

    def test_expedicoes_malformadas_levantam(self) -> None:
        for descricao, valor in (("nao_e_lista", {"a": 1}), ("elemento_texto", ["x"]),
                                 ("elemento_null", [None])):
            with self.subTest(descricao):
                with self.assertRaises(ErroShopify):
                    Loja(pagina([no(fulfillments=valor)])).adaptador.por_numero("21910")
        malformada = [{"legacyResourceId": "1", "displayStatus": "DELIVERED",
                       "trackingInfo": "RR123"}]
        with self.assertRaises(ErroShopify):
            Loja(pagina([no(fulfillments=malformada)])).adaptador.por_numero("21910")

    def test_campos_opcionais_legitimos_ficam_a_none(self) -> None:
        opcionais = self._sem("email", "phone", "displayFinancialStatus",
                              "billingAddress", "shippingAddress", cancelledAt=None,
                              displayFulfillmentStatus="UNFULFILLED", fulfillments=[])
        [enc] = Loja(pagina([opcionais])).adaptador.por_numero("21910")
        for campo in ("email", "cancelled_at", "financial_status", "customer",
                      "shipping_address", "contact_email"):
            self.assertIsNone(enc[campo], campo)
        self.assertEqual(enc["fulfillments"], [])
        # Aqui o "por expedir" é um estado que a Shopify disse, não uma omissão.
        self.assertIsNone(enc["fulfillment_status"])
        self.assertEqual(enc["id"], 5001)
        self.assertEqual(enc["current_total_price"], "45.90")

    def test_o_motor_le_a_encomenda_sem_os_campos_opcionais(self) -> None:
        opcionais = self._sem("email", "phone", "displayFinancialStatus",
                              "billingAddress", "shippingAddress",
                              displayFulfillmentStatus="UNFULFILLED", fulfillments=[])
        [enc] = Loja(pagina([opcionais])).adaptador.por_numero("21910")
        resumo = resumir_encomenda(enc)
        self.assertIn("Encomenda #21910", resumo)
        self.assertIn("ainda não expedida", resumo)
        self.assertIn("desconhecido", resumo)

    def test_convidado_sem_morada_de_faturacao_nem_telefone_nao_tem_customer(self) -> None:
        convidado = no(billingAddress=None, phone=None, shippingAddress=None)
        [enc] = Loja(pagina([convidado])).adaptador.por_numero("21910")
        self.assertIsNone(enc["customer"])
        self.assertIsNone(enc["shipping_address"])

    def test_nome_de_expedicao_nunca_faz_de_nome_do_cliente(self) -> None:
        """Num presente a morada de entrega é a de outra pessoa. Sem morada
        de faturação o nome fica vazio e o sinal não dispara -- o lado seguro."""
        presente = no(billingAddress=None,
                      shippingAddress={"firstName": "Rui", "lastName": "Outro",
                                       "zip": "1234-567", "phone": None})
        [enc] = Loja(pagina([presente])).adaptador.por_numero("21910")
        self.assertIsNone((enc["customer"] or {}).get("first_name"))

    def test_encomenda_sem_id_levanta_em_vez_de_ser_saltada(self) -> None:
        with self.assertRaises(ErroShopify):
            Loja(pagina([no(legacyResourceId=None)])).adaptador.por_numero("21910")

    def test_encomenda_sem_nome_levanta(self) -> None:
        with self.assertRaises(ErroShopify):
            Loja(pagina([no(name="")])).adaptador.por_numero("21910")

    def test_data_nula_levanta(self) -> None:
        with self.assertRaises(ErroShopify):
            Loja({"data": None}).adaptador.por_numero("21910")

    def test_orders_sem_lista_levanta(self) -> None:
        with self.assertRaises(ErroShopify):
            Loja({"data": {"orders": None}}).adaptador.por_numero("21910")

    def test_expedicao_sem_id_levanta(self) -> None:
        sem_id = no(fulfillments=[{"displayStatus": "IN_TRANSIT", "trackingInfo": []}])
        with self.assertRaises(ErroShopify):
            Loja(pagina([sem_id])).adaptador.por_numero("21910")


# ─────────────────────────────────────────────────────────────────────────────
# Tradução de estados
# ─────────────────────────────────────────────────────────────────────────────

class Estados(Base):
    def _uma(self, **over: object) -> dict:
        return Loja(pagina([no(**over)])).adaptador.por_numero("21910")[0]

    def test_estado_financeiro(self) -> None:
        for graphql, rest in (("PAID", "paid"), ("PENDING", "pending"),
                              ("REFUNDED", "refunded"),
                              ("PARTIALLY_REFUNDED", "partially_refunded"),
                              ("VOIDED", "voided"), ("AUTHORIZED", "authorized")):
            with self.subTest(graphql):
                self.assertEqual(self._uma(displayFinancialStatus=graphql)["financial_status"], rest)

    def test_estado_de_expedicao_como_o_rest_o_dava(self) -> None:
        for graphql, rest in (("FULFILLED", "fulfilled"), ("PARTIALLY_FULFILLED", "partial"),
                              ("UNFULFILLED", None), ("IN_PROGRESS", None),
                              ("ON_HOLD", None), ("SCHEDULED", None)):
            with self.subTest(graphql):
                self.assertEqual(self._uma(displayFulfillmentStatus=graphql)["fulfillment_status"], rest)

    def test_estado_do_envio_so_passa_o_que_o_rest_dava(self) -> None:
        def envio(estado: str) -> object:
            exp = {"legacyResourceId": "1", "displayStatus": estado, "trackingInfo": []}
            return self._uma(fulfillments=[exp])["fulfillments"][0]["shipment_status"]
        self.assertEqual(envio("OUT_FOR_DELIVERY"), "out_for_delivery")
        self.assertEqual(envio("READY_FOR_PICKUP"), "ready_for_pickup")
        self.assertIsNone(envio("FULFILLED"))
        self.assertIsNone(envio("DELAYED"))
        self.assertIsNone(envio("CANCELED"))

    def test_encomenda_cancelada_mantem_a_data(self) -> None:
        enc = self._uma(cancelledAt="2026-08-12T08:00:00Z")
        self.assertEqual(enc["cancelled_at"], "2026-08-12T09:00:00+01:00")
        self.assertIn("Cancelada em: 2026-08-12", resumir_encomenda(enc))


# ─────────────────────────────────────────────────────────────────────────────
# Data de entrega
# ─────────────────────────────────────────────────────────────────────────────

def entrega(quando: object, encomenda: str = "5001", expedicao: str = "9001") -> dict:
    return {"data": {"fulfillment": {
        "legacyResourceId": expedicao,
        "order": {"legacyResourceId": encomenda},
        "deliveredAt": quando,
    }}}


def encomenda_pedida(**over: object) -> dict:
    """A resposta à consulta de uma só encomenda, com todos os campos."""
    return {"data": {"order": no(**over)}}


class DataDeEntrega(Base):
    def test_devolve_a_data_do_delivered_at(self) -> None:
        loja = Loja(entrega("2026-08-13T14:30:00Z"))
        self.assertEqual(loja.adaptador.data_entrega(5001, 9001), "2026-08-13")

    def test_nao_pede_o_historico_de_eventos(self) -> None:
        """O `deliveredAt` dispensa a ligação de eventos, que teria de se
        percorrer inteira para provar que não há um `DELIVERED` mais adiante."""
        loja = Loja(entrega("2026-08-13T14:30:00Z"))
        loja.adaptador.data_entrega(5001, 9001)
        self.assertIn("deliveredAt", loja.pedidos[0]["query"])
        self.assertNotIn("events", loja.pedidos[0]["query"])
        self.assertNotIn("happenedAt", loja.pedidos[0]["query"])

    def test_a_data_nao_depende_de_quantos_eventos_a_expedicao_tem(self) -> None:
        # O DELIVERED que estava fora dos primeiros 50 eventos já não interessa.
        loja = Loja(entrega("2026-08-13T14:30:00Z"))
        self.assertEqual(loja.adaptador.data_entrega(5001, 9001), "2026-08-13")
        self.assertEqual(len(loja.pedidos), 1)

    def test_pede_a_expedicao_pelo_id_global(self) -> None:
        loja = Loja(entrega("2026-08-13T14:30:00Z"))
        loja.adaptador.data_entrega(5001, 9001)
        self.assertEqual(loja.pedidos[0]["variaveis"], {"id": "gid://shopify/Fulfillment/9001"})

    def test_sem_delivered_at_devolve_none(self) -> None:
        loja = Loja(entrega(None))
        self.assertIsNone(loja.adaptador.data_entrega(5001, 9001))

    def test_expedicao_com_outro_id_devolve_none(self) -> None:
        loja = Loja(entrega("2026-08-13T14:30:00Z", expedicao="9999"))
        self.assertIsNone(loja.adaptador.data_entrega(5001, 9001))

    def test_expedicao_de_outra_encomenda_devolve_none(self) -> None:
        loja = Loja(entrega("2026-08-13T14:30:00Z", encomenda="7777"))
        self.assertIsNone(loja.adaptador.data_entrega(5001, 9001))

    def test_expedicao_inexistente_devolve_none(self) -> None:
        loja = Loja({"data": {"fulfillment": None}})
        self.assertIsNone(loja.adaptador.data_entrega(5001, 9001))

    def test_erro_http_devolve_none_como_sempre(self) -> None:
        loja = Loja(httpx.Response(404, text="nao"))
        with mock.patch.object(modulo, "log"):
            self.assertIsNone(loja.adaptador.data_entrega(5001, 9001))

    def test_erro_de_graphql_devolve_none_e_regista(self) -> None:
        loja = Loja({"errors": [{"message": "Access denied"}]})
        with mock.patch.object(modulo, "log") as registo:
            self.assertIsNone(loja.adaptador.data_entrega(5001, 9001))
        self.assertEqual(registo.call_args.args[0], "erro-data-entrega")

    def test_ids_invalidos_nao_chegam_a_rede(self) -> None:
        loja = Loja()
        self.assertIsNone(loja.adaptador.data_entrega(5001, None))  # type: ignore[arg-type]
        self.assertIsNone(loja.adaptador.data_entrega("x", 9001))  # type: ignore[arg-type]
        self.assertEqual(loja.pedidos, [])

    def test_o_resumo_acrescenta_a_data_e_o_prazo_de_devolucao(self) -> None:
        loja = Loja(pagina([no()]), entrega("2026-08-13T14:30:00Z"))
        [enc] = loja.adaptador.por_numero("21910")
        resumo = resumir_encomenda(enc, loja.adaptador, prazo_dias=14)
        self.assertIn("Entregue em: 2026-08-13", resumo)
        self.assertIn("termina em: 2026-08-27", resumo)


# ─────────────────────────────────────────────────────────────────────────────
# Datas e fusos
# ─────────────────────────────────────────────────────────────────────────────
#
# O REST devolvia os instantes com o offset da loja ("2026-08-10T23:30:00+01:00")
# e quem os lia cortava o dia. O GraphQL devolve UTC ("...Z"). A regra: o dia
# civil é o do fuso da loja (`shop.ianaTimezone`), aplicado por parsing e
# conversão, nunca por corte do texto.

class DatasEFusos(Base):
    def _criada(self, criada: str, zona: str = "Europe/Lisbon") -> str:
        loja = Loja(pagina([no(createdAt=criada)]), fuso=fuso(zona))
        [enc] = loja.adaptador.por_numero("21910")
        return enc["created_at"]

    def test_utc_fica_em_utc(self) -> None:
        self.assertEqual(self._criada("2026-08-10T23:30:00Z", "UTC"),
                         "2026-08-10T23:30:00+00:00")

    def test_offset_positivo_de_verao_muda_o_dia(self) -> None:
        # 23:30 UTC de 10/08 já é 11/08 em Lisboa (WEST, +01:00).
        self.assertEqual(self._criada("2026-08-10T23:30:00Z"),
                         "2026-08-11T00:30:00+01:00")

    def test_offset_positivo_de_inverno_nao_muda_o_dia(self) -> None:
        # Em janeiro Lisboa está em UTC+0: o mesmo instante, o mesmo dia.
        self.assertEqual(self._criada("2026-01-10T23:30:00Z"),
                         "2026-01-10T23:30:00+00:00")

    def test_offset_negativo_recua_o_dia(self) -> None:
        # 02:30 UTC de 11/08 ainda é 10/08 em Nova Iorque (EDT, -04:00).
        self.assertEqual(self._criada("2026-08-11T02:30:00Z", "America/New_York"),
                         "2026-08-10T22:30:00-04:00")

    def test_offset_grande_a_leste(self) -> None:
        self.assertEqual(self._criada("2026-08-10T13:00:00Z", "Pacific/Auckland"),
                         "2026-08-11T01:00:00+12:00")

    def test_junto_a_meia_noite_local(self) -> None:
        # 22:59:59 UTC ainda é 10/08 em Lisboa; um segundo depois já é 11/08.
        self.assertEqual(self._criada("2026-08-10T22:59:59Z"),
                         "2026-08-10T23:59:59+01:00")
        self.assertEqual(self._criada("2026-08-10T23:00:00Z"),
                         "2026-08-11T00:00:00+01:00")

    def test_o_instante_pode_vir_com_outro_offset_que_nao_utc(self) -> None:
        # O mesmo instante que 22:30 UTC.
        self.assertEqual(self._criada("2026-08-11T00:30:00+02:00"),
                         "2026-08-10T23:30:00+01:00")

    def test_o_dia_civil_de_quem_consome_e_o_da_loja_e_nao_o_do_utc(self) -> None:
        """O caso que o corte [:10] errava: 23:30 UTC do dia 10, que na loja
        já é dia 11."""
        loja = Loja(pagina([no(createdAt="2026-08-10T23:30:00Z",
                               cancelledAt="2026-08-12T23:30:00Z")]))
        [enc] = loja.adaptador.por_numero("21910")
        resumo = resumir_encomenda(enc)
        self.assertIn("Feita em: 2026-08-11", resumo)
        self.assertIn("Cancelada em: 2026-08-13", resumo)
        self.assertNotIn("2026-08-10", resumo)

    def test_as_opcoes_mostram_o_dia_da_loja(self) -> None:
        loja = Loja(pagina([
            no(createdAt="2026-08-10T23:30:00Z"),
            no(name="#21800", legacyResourceId="5000", createdAt="2026-07-01T10:00:00Z"),
        ]))
        achado = resolver_encomenda(loja.adaptador, mensagem(), "", None)
        self.assertEqual(achado.opcoes, (("#21910", "2026-08-11"), ("#21800", "2026-07-01")))

    def test_o_fuso_e_pedido_uma_vez_e_so_le_o_nome_iana(self) -> None:
        loja = Loja(pagina([no()]), pagina([no()]))
        loja.adaptador.por_numero("21910")
        loja.adaptador.por_email("cliente@cliente.example")
        self.assertEqual(len(loja.pedidos_fuso), 1)
        self.assertRegex(loja.pedidos_fuso[0]["query"], r"^\s*query\s+\w+\s*\{\s*shop\s*\{\s*ianaTimezone\s*\}\s*\}\s*$")

    # data_entrega ---------------------------------------------------------

    def test_data_de_entrega_no_dia_da_loja(self) -> None:
        # 23:30 UTC de 13/08 é já 14/08 em Lisboa.
        loja = Loja(entrega("2026-08-13T23:30:00Z"))
        self.assertEqual(loja.adaptador.data_entrega(5001, 9001), "2026-08-14")

    def test_data_de_entrega_com_offset_negativo_recua_o_dia(self) -> None:
        loja = Loja(entrega("2026-08-14T02:30:00Z"),
                    fuso=fuso("America/New_York"))
        self.assertEqual(loja.adaptador.data_entrega(5001, 9001), "2026-08-13")

    def test_data_de_entrega_em_utc_e_inverno_fica_igual(self) -> None:
        loja = Loja(entrega("2026-01-13T23:30:00Z"))
        self.assertEqual(loja.adaptador.data_entrega(5001, 9001), "2026-01-13")

    def test_o_prazo_de_devolucao_conta_desde_o_dia_da_loja(self) -> None:
        """Um corte do UTC dava 13/08 e o prazo 27/08; o cliente recebeu-a a
        14/08 (hora local) e o prazo é 28/08."""
        loja = Loja(pagina([no()]), entrega("2026-08-13T23:30:00Z"))
        [enc] = loja.adaptador.por_numero("21910")
        resumo = resumir_encomenda(enc, loja.adaptador, prazo_dias=14)
        self.assertIn("Entregue em: 2026-08-14", resumo)
        self.assertIn("termina em: 2026-08-28", resumo)

    def test_data_de_entrega_ilegivel_nao_e_uma_data(self) -> None:
        for valor in ("2026-08-13T14:30:00", "2026-08-13", "quinta", None, ""):
            with self.subTest(happenedAt=valor):
                loja = Loja(entrega(valor))
                self.assertIsNone(loja.adaptador.data_entrega(5001, 9001))

    # sem fuso -------------------------------------------------------------

    def test_sem_fuso_nao_se_inventa_data(self) -> None:
        for descricao, resposta in (
            ("erro_graphql", {"errors": [{"message": "Access denied"}]}),
            ("erro_http", httpx.Response(403, text="nao")),
            ("sem_shop", {"data": {"shop": None}}),
            ("nome_invalido", fuso("Nao/Existe")),
            ("nome_vazio", fuso("")),
            ("nome_nao_texto", fuso(3)),
        ):
            with self.subTest(descricao):
                loja = Loja(pagina([no(), no(name="#21800", legacyResourceId="5000")]),
                            fuso=resposta)
                with mock.patch.object(modulo, "log") as registo:
                    [a, b] = loja.adaptador.por_email("cliente@cliente.example")
                self.assertIsNone(a["created_at"])
                self.assertIsNone(a["cancelled_at"])
                self.assertEqual(a["id"], 5001)  # o resto da encomenda mantém-se
                self.assertEqual(registo.call_args.args[0], "shopify-fuso-indisponivel")
                resumo = resumir_encomenda(a)
                self.assertNotIn("Feita em", resumo)

    def test_sem_fuso_as_opcoes_nao_trazem_data(self) -> None:
        loja = Loja(pagina([no(), no(name="#21800", legacyResourceId="5000")]),
                    fuso={"errors": [{"message": "x"}]})
        with mock.patch.object(modulo, "log"):
            achado = resolver_encomenda(loja.adaptador, mensagem(), "", None)
        self.assertEqual(achado.opcoes, (("#21910", ""), ("#21800", "")))

    def test_sem_fuso_nao_ha_data_de_entrega_nem_prazo(self) -> None:
        loja = Loja(pagina([no()]), entrega("2026-08-13T14:30:00Z"),
                    fuso={"errors": [{"message": "x"}]})
        with mock.patch.object(modulo, "log"):
            [enc] = loja.adaptador.por_numero("21910")
            resumo = resumir_encomenda(enc, loja.adaptador, prazo_dias=14)
        self.assertNotIn("Entregue em", resumo)
        self.assertNotIn("Prazo de devolução", resumo)
        self.assertIn("Estado do envio: entregue", resumo)

    def test_a_falha_do_fuso_nao_fica_em_cache(self) -> None:
        loja = Loja(pagina([no()]), pagina([no()]), fuso={"errors": [{"message": "x"}]})
        with mock.patch.object(modulo, "log"):
            loja.adaptador.por_numero("21910")
            loja.fuso = FUSO_LISBOA
            [enc] = loja.adaptador.por_numero("21910")
        self.assertEqual(len(loja.pedidos_fuso), 2)
        self.assertEqual(enc["created_at"], "2026-08-10T11:00:00+01:00")

    # a leitura de quem consome --------------------------------------------

    def test_data_civil_le_no_offset_do_proprio_texto(self) -> None:
        for texto, dia in (("2026-08-10T23:30:00+01:00", "2026-08-10"),
                           ("2026-08-10T23:30:00-05:00", "2026-08-10"),
                           ("2026-08-10T00:30:00+01:00", "2026-08-10"),
                           ("2026-08-10T23:30:00Z", "2026-08-10"),
                           ("2026-08-10", "2026-08-10")):
            with self.subTest(texto):
                self.assertEqual(modulo._data_civil(texto), dia)

    def test_data_civil_de_texto_que_nao_e_iso_e_none(self) -> None:
        for texto in (None, "", "  ", "ontem", 20260810, "2026-13-45T00:00:00Z"):
            with self.subTest(texto):
                self.assertIsNone(modulo._data_civil(texto))

    def test_o_resumo_de_texto_que_nao_e_data_omite_a_linha(self) -> None:
        resumo = resumir_encomenda({"name": "#1", "created_at": "lixo-lixo-lixo"})
        self.assertNotIn("Feita em", resumo)


class ResolverComConjuntoTruncado(Base):
    """O resolver nunca decide identidade sobre um conjunto que não provou
    ter percorrido inteiro."""

    def _sem_fim(self, primeira: list[dict]) -> list[dict]:
        respostas = [pagina(primeira, seguinte="c0")]
        respostas += [pagina([no(email="outro@x.pt", name="#9", legacyResourceId=str(n))],
                             seguinte=f"c{n}") for n in range(1, 8)]
        return respostas

    def test_numero_com_uma_correspondencia_e_paginas_por_ver_nao_e_exata(self) -> None:
        loja = Loja(*self._sem_fim([no()]))
        with mock.patch.object(modulo, "log"), self.assertRaises(ErroShopify):
            resolver_encomenda(loja.adaptador, mensagem(), "", "21910")

    def test_email_com_uma_encomenda_e_paginas_por_ver_nao_e_alta(self) -> None:
        """O caso do blocker: a única encomenda do email estava na primeira
        página, e as outras nas seguintes -- "email_da_compra_unico" era falso."""
        loja = Loja(*self._sem_fim([no()]))
        with mock.patch.object(modulo, "log"), self.assertRaises(ErroShopify):
            resolver_encomenda(loja.adaptador, mensagem(), "", None)

    def test_sem_correspondencia_e_paginas_por_ver_tambem_levanta(self) -> None:
        """"Sem encomenda" também é uma conclusão, e também exige o conjunto todo."""
        loja = Loja(*self._sem_fim([no(email="outro@x.pt")]))
        with mock.patch.object(modulo, "log"), self.assertRaises(ErroShopify):
            resolver_encomenda(loja.adaptador, mensagem(), "", None)

    def test_o_teto_de_correspondencias_continua_a_dar_varias_opcoes(self) -> None:
        """Dez correspondências já provam "várias", e isso não depende do que
        vier nas páginas seguintes."""
        nos = [no(name=f"#{n}", legacyResourceId=str(n)) for n in range(1, 11)]
        loja = Loja(pagina(nos, seguinte="c1"))
        achado = resolver_encomenda(loja.adaptador, mensagem(), "", None)
        self.assertEqual(achado.confianca, "nenhuma")
        self.assertEqual(achado.candidatos, 10)

    def test_conjunto_completo_e_unico_continua_a_dar_exata(self) -> None:
        loja = Loja(pagina([no()], seguinte="c1"), pagina([no(email="outro@x.pt",
                                                             name="#9", legacyResourceId="9")]))
        achado = resolver_encomenda(loja.adaptador, mensagem(), "", None)
        self.assertEqual(achado.confianca, "alta")
        self.assertEqual(achado.razoes, ("email_da_compra_unico",))


# ─────────────────────────────────────────────────────────────────────────────
# Fail-closed: cancelamento sem fuso, cursor que não avança, expedições
# incompletas, estado desconhecido
# ─────────────────────────────────────────────────────────────────────────────

FALHAS_DO_FUSO = (
    ("erro_graphql", {"errors": [{"message": "Access denied"}]}),
    ("erro_http", httpx.Response(403, text="nao")),
    ("sem_shop", {"data": {"shop": None}}),
    ("nome_invalido", fuso("Nao/Existe")),
    ("nome_vazio", fuso("")),
    ("nome_nao_texto", fuso(3)),
)


class CancelamentoConhecidoNaoDesaparece(Base):
    def test_nao_cancelada_sem_fuso_continua_nao_cancelada(self) -> None:
        for descricao, falha in FALHAS_DO_FUSO:
            with self.subTest(descricao):
                loja = Loja(pagina([no(cancelledAt=None)]), fuso=falha)
                with mock.patch.object(modulo, "log"):
                    [enc] = loja.adaptador.por_numero("21910")
                self.assertIsNone(enc["cancelled_at"])
                self.assertNotIn("Cancelada", resumir_encomenda(enc))

    def test_cancelada_com_fuso_da_o_dia_civil_da_loja(self) -> None:
        # 23:30 UTC de 12/08 já é 13/08 em Lisboa.
        loja = Loja(pagina([no(cancelledAt="2026-08-12T23:30:00Z")]))
        [enc] = loja.adaptador.por_numero("21910")
        self.assertEqual(enc["cancelled_at"], "2026-08-13T00:30:00+01:00")
        self.assertIn("Cancelada em: 2026-08-13", resumir_encomenda(enc))

    def test_cancelada_sem_fuso_nunca_vira_nao_cancelada(self) -> None:
        """Sem fuso (falha ou nome inválido) não se sabe o dia, e o contrato
        não tem "cancelada, dia desconhecido": levanta em vez de devolver
        cancelled_at=None, que o resto do sistema lê como "não cancelada"."""
        for descricao, falha in FALHAS_DO_FUSO:
            with self.subTest(descricao):
                loja = Loja(pagina([no(cancelledAt="2026-08-12T08:00:00Z")]), fuso=falha)
                with mock.patch.object(modulo, "log"), \
                        self.assertRaises(ErroShopify) as erro:
                    loja.adaptador.por_numero("21910")
                self.assertIn("cancelada", str(erro.exception))

    def test_cancelada_sem_fuso_tambem_levanta_por_email_e_no_resolver(self) -> None:
        falha = {"errors": [{"message": "x"}]}
        cancelada = no(cancelledAt="2026-08-12T08:00:00Z")
        with mock.patch.object(modulo, "log"):
            with self.assertRaises(ErroShopify):
                Loja(pagina([cancelada]), fuso=falha).adaptador.por_email("cliente@cliente.example")
            with self.assertRaises(ErroShopify):
                resolver_encomenda(Loja(pagina([cancelada]), fuso=falha).adaptador,
                                   mensagem(), "", "21910")

    def test_o_resumo_nunca_omite_um_cancelamento_conhecido(self) -> None:
        self.assertIn("Cancelada em: 2026-08-12",
                      resumir_encomenda({"name": "#1", "cancelled_at": "2026-08-12T09:00:00+01:00"}))
        for ilegivel in ("lixo", "  x ", 20260812):
            with self.subTest(ilegivel):
                resumo = resumir_encomenda({"name": "#1", "cancelled_at": ilegivel})
                self.assertIn("Cancelada (data desconhecida)", resumo)
        self.assertNotIn("Cancelada", resumir_encomenda({"name": "#1", "cancelled_at": None}))


class PaginacaoSemAvanco(Base):
    def _nos(self, *ids: int, **over: object) -> list[dict]:
        return [no(name="#1", legacyResourceId=str(i), **over) for i in ids]

    def test_cursor_repetido_com_os_mesmos_dez_ids_levanta(self) -> None:
        """O caso reproduzido: cinco páginas, o mesmo endCursor e os mesmos 10
        ids -- dava 50 entradas repetidas e o `maximo` cheio."""
        pagina_fixa = pagina(self._nos(*range(1, 11)), seguinte="c1")
        loja = Loja(*[pagina_fixa for _ in range(5)])
        with mock.patch.object(modulo, "log"), self.assertRaises(ErroShopify) as erro:
            loja.adaptador.por_numero("1")
        self.assertIn("cursor repetido", str(erro.exception))
        self.assertLessEqual(len(loja.pedidos), 2)

    def test_cursor_igual_ao_que_acabou_de_ser_usado_levanta(self) -> None:
        loja = Loja(pagina(self._nos(1), seguinte="c1"),
                    pagina(self._nos(2), seguinte="c1"))
        with self.assertRaises(ErroShopify):
            loja.adaptador.por_numero("1")

    def test_ciclo_a_b_a_levanta(self) -> None:
        loja = Loja(pagina(self._nos(1, 2), seguinte="cA"),
                    pagina(self._nos(3, 4), seguinte="cB"),
                    pagina(self._nos(5, 6), seguinte="cA"))
        with self.assertRaises(ErroShopify) as erro:
            loja.adaptador.por_numero("1")
        self.assertIn("cursor repetido", str(erro.exception))

    def test_ids_repetidos_com_cursores_novos_nao_avancam(self) -> None:
        mesmas = [pagina(self._nos(1, 2, 3), seguinte=f"c{n}") for n in range(1, 6)]
        loja = Loja(*mesmas)
        with self.assertRaises(ErroShopify) as erro:
            loja.adaptador.por_numero("1")
        self.assertIn("sem encomendas novas", str(erro.exception))
        self.assertEqual(len(loja.pedidos), 2)

    def test_pagina_vazia_com_mais_por_ver_nao_avanca(self) -> None:
        loja = Loja(pagina(self._nos(1), seguinte="c1"), pagina([], seguinte="c2"))
        with self.assertRaises(ErroShopify):
            loja.adaptador.por_numero("1")

    def test_paginas_parcialmente_sobrepostas_contam_cada_encomenda_uma_vez(self) -> None:
        loja = Loja(pagina(self._nos(1, 2), seguinte="c1"),
                    pagina(self._nos(2, 3), seguinte="c2"),
                    pagina(self._nos(3, 4)))
        self.assertEqual([e["id"] for e in loja.adaptador.por_numero("1")], [1, 2, 3, 4])

    def test_duplicados_na_mesma_pagina_contam_uma_vez(self) -> None:
        loja = Loja(pagina(self._nos(1, 1, 2, 2)))
        self.assertEqual([e["id"] for e in loja.adaptador.por_numero("1")], [1, 2])

    def test_duplicados_nao_enchem_o_maximo(self) -> None:
        """15 entradas em bruto, 9 encomendas distintas: abaixo do teto de 10,
        por isso a pesquisa segue até ao fim e não devolve à pressa."""
        loja = Loja(pagina(self._nos(*range(1, 7)), seguinte="c1"),
                    pagina(self._nos(*range(1, 10))))
        ids = [e["id"] for e in loja.adaptador.por_numero("1")]
        self.assertEqual(ids, list(range(1, 10)))
        self.assertEqual(len(loja.pedidos), 2)

    def test_dez_encomendas_distintas_continuam_a_atingir_o_maximo(self) -> None:
        nos = [no(legacyResourceId=str(i), name=f"#{i}") for i in range(1, 11)]
        loja = Loja(pagina(nos, seguinte="c1"))
        self.assertEqual(len(loja.adaptador.por_email("cliente@cliente.example")), 10)

    def test_mesmo_id_com_conteudo_incompativel_levanta(self) -> None:
        loja = Loja(pagina(self._nos(1, 2), seguinte="c1"),
                    pagina(self._nos(2, 3, displayFulfillmentStatus="UNFULFILLED",
                                     fulfillments=[], fulfillmentsCount=contagem(0))))
        with self.assertRaises(ErroShopify) as erro:
            loja.adaptador.por_numero("1")
        self.assertIn("conteúdo diferente", str(erro.exception))

    def test_o_teto_de_paginas_continua_a_ser_defesa_adicional(self) -> None:
        respostas = [pagina(self._nos(n), seguinte=f"c{n}") for n in range(1, 9)]
        loja = Loja(*respostas)
        with mock.patch.object(modulo, "log"), self.assertRaises(ErroShopify):
            loja.adaptador.por_numero("1")
        self.assertEqual(len(loja.pedidos), modulo._PAGINAS_MAX)

    def test_paginacao_normal_continua_funcional(self) -> None:
        loja = Loja(pagina(self._nos(1, 2), seguinte="c1"),
                    pagina(self._nos(3, 4), seguinte="c2"),
                    pagina(self._nos(5)))
        self.assertEqual([e["id"] for e in loja.adaptador.por_numero("1")], [1, 2, 3, 4, 5])
        self.assertEqual([p["variaveis"]["depois"] for p in loja.pedidos], [None, "c1", "c2"])

    def test_o_resolver_nao_decide_com_uma_contagem_falseada(self) -> None:
        # A mesma encomenda em bruto três vezes, com o cursor parado: nem
        # "várias" (contagem inflacionada) nem "única" (conjunto por provar).
        repetida = pagina([no()], seguinte="c1")
        with self.assertRaises(ErroShopify):
            resolver_encomenda(Loja(repetida, repetida, repetida).adaptador,
                               mensagem(), "", None)
        with self.assertRaises(ErroShopify):
            resolver_encomenda(Loja(repetida, repetida, repetida).adaptador,
                               mensagem(), "", "21910")

    def test_o_resolver_com_a_mesma_encomenda_repetida_mas_o_fim_provado(self) -> None:
        """Repetida entre páginas mas com a paginação a acabar bem: é uma só
        encomenda, e é única -- o duplicado não cria pluralidade."""
        loja = Loja(pagina([no()], seguinte="c1"), pagina([no()]))
        achado = resolver_encomenda(loja.adaptador, mensagem(), "", None)
        self.assertEqual(achado.confianca, "alta")
        self.assertEqual(achado.razoes, ("email_da_compra_unico",))


class ExpedicoesCompletas(Base):
    """Completude da lista de expedições: prova-se pedindo `limite + 1`, não
    pela contagem, e os ids são válidos e distintos."""

    def _lista(self, n: int) -> list[dict]:
        return [expedicao(i) for i in range(1, n + 1)]

    def _pagina_com_sonda_cheia(self, n: int = 11, **over: object) -> dict:
        return pagina([no(fulfillments=self._lista(n), **over)])

    # a sonda ---------------------------------------------------------------

    def test_a_consulta_pede_um_a_mais_do_que_o_limite_e_a_contagem(self) -> None:
        self.assertIn(f"fulfillments(first: {modulo._EXPEDICOES_INICIAIS + 1})",
                      modulo._CONSULTA_ENCOMENDAS)
        self.assertIn("fulfillments(first: 11)", modulo._CONSULTA_ENCOMENDAS)
        self.assertIn("fulfillmentsCount { count precision }", modulo._CONSULTA_ENCOMENDAS)
        self.assertIn("fulfillments(first: 251)", modulo._CONSULTA_ENCOMENDA_COMPLETA)

    def test_dez_reais_e_nenhum_undecimo_e_aceite_sem_pedidos_extra(self) -> None:
        loja = Loja(pagina([no(fulfillments=self._lista(10))]))
        [enc] = loja.adaptador.por_numero("21910")
        self.assertEqual(len(enc["fulfillments"]), 10)
        self.assertEqual(len(loja.pedidos), 1)

    def test_undecimo_na_sonda_nao_deixa_aceitar_a_primeira_lista(self) -> None:
        """A contagem da página até bate com a sonda (11), e mesmo assim a
        lista da página não é a que vale: a encomenda pede-se inteira."""
        loja = Loja(self._pagina_com_sonda_cheia(),
                    encomenda_pedida(fulfillments=self._lista(11)))
        [enc] = loja.adaptador.por_numero("21910")
        self.assertEqual(len(loja.pedidos), 2)
        self.assertEqual(loja.pedidos[1]["variaveis"], {"id": "gid://shopify/Order/5001"})
        self.assertEqual([f["id"] for f in enc["fulfillments"]], list(range(9001, 9012)))

    def test_contagem_exata_dez_mas_ha_undecimo_nao_aceita_a_lista_de_dez(self) -> None:
        # Escrita recente ainda fora da contagem: count 10, mas a sonda trouxe 11.
        loja = Loja(self._pagina_com_sonda_cheia(fulfillmentsCount=contagem(10)),
                    encomenda_pedida(fulfillments=self._lista(11),
                                     fulfillmentsCount=contagem(10)))
        with self.assertRaises(ErroShopify) as erro:
            loja.adaptador.por_numero("21910")
        self.assertIn("discordam", str(erro.exception))

    def test_o_undecimo_fulfillment_nao_desaparece_do_resumo(self) -> None:
        onze = self._lista(10) + [expedicao(11, estado="DELIVERED")]
        loja = Loja(
            self._pagina_com_sonda_cheia(),
            encomenda_pedida(fulfillments=onze),
            entrega("2026-08-13T14:30:00Z", expedicao="9011"),
        )
        [enc] = loja.adaptador.por_numero("21910")
        resumo = resumir_encomenda(enc, loja.adaptador, prazo_dias=14)
        self.assertIn("Código de rastreio: RR11", resumo)
        self.assertIn("Entregue em: 2026-08-13", resumo)
        self.assertEqual(loja.pedidos[-1]["variaveis"],
                         {"id": "gid://shopify/Fulfillment/9011"})

    # o limite alargado -----------------------------------------------------

    def test_duzentas_e_cinquenta_com_a_sonda_vazia_sao_aceites(self) -> None:
        loja = Loja(self._pagina_com_sonda_cheia(),
                    encomenda_pedida(fulfillments=self._lista(250)))
        [enc] = loja.adaptador.por_numero("21910")
        self.assertEqual(len(enc["fulfillments"]), 250)
        self.assertIn("first: 251", loja.pedidos[1]["query"])

    def test_limite_maximo_atingido_sem_prova_levanta(self) -> None:
        for descricao, total in (("count_bate_com_a_sonda", 251), ("count_diz_250", 250)):
            with self.subTest(descricao):
                loja = Loja(self._pagina_com_sonda_cheia(),
                            encomenda_pedida(fulfillments=self._lista(251),
                                             fulfillmentsCount=contagem(total)))
                with self.assertRaises(ErroShopify) as erro:
                    loja.adaptador.por_numero("21910")
                self.assertIn("provar", str(erro.exception))

    def test_duzentas_e_cinquenta_com_count_diferente_levanta(self) -> None:
        loja = Loja(self._pagina_com_sonda_cheia(),
                    encomenda_pedida(fulfillments=self._lista(250),
                                     fulfillmentsCount=contagem(251)))
        with self.assertRaises(ErroShopify):
            loja.adaptador.por_numero("21910")

    def test_o_teto_nao_se_cumpre_com_o_count_a_dizer_250(self) -> None:
        """250 devolvidas e count 250 não provam nada se houver a 251.ª: aqui
        a sonda trouxe-a (251 entradas), e a resposta é recusada."""
        loja = Loja(self._pagina_com_sonda_cheia(),
                    encomenda_pedida(fulfillments=self._lista(251),
                                     fulfillmentsCount=contagem(250)))
        with self.assertRaises(ErroShopify):
            loja.adaptador.por_numero("21910")

    # ids -------------------------------------------------------------------

    def test_ids_duplicados_com_count_coincidente_levantam(self) -> None:
        duas = [expedicao(1), expedicao(1)]
        with self.assertRaises(ErroShopify) as erro:
            Loja(pagina([no(fulfillments=duas, fulfillmentsCount=contagem(2))])
                 ).adaptador.por_numero("21910")
        self.assertIn("repetido", str(erro.exception))

    def test_id_invalido_levanta(self) -> None:
        for invalido in (None, "", "abc", 0, "0", -3, "-3", True, "1.5", [], {}):
            with self.subTest(repr(invalido)):
                exp = {**expedicao(1), "legacyResourceId": invalido}
                with self.assertRaises(ErroShopify):
                    Loja(pagina([no(fulfillments=[exp])])).adaptador.por_numero("21910")
        sem_chave = expedicao(1)
        del sem_chave["legacyResourceId"]
        with self.assertRaises(ErroShopify):
            Loja(pagina([no(fulfillments=[sem_chave])])).adaptador.por_numero("21910")

    def test_duplicados_na_sonda_nao_completam_o_limite(self) -> None:
        # 11 entradas, mas só 10 ids distintos: nem a sonda nem a lista valem.
        com_repetida = self._lista(10) + [expedicao(3)]
        loja = Loja(pagina([no(fulfillments=com_repetida, fulfillmentsCount=contagem(11))]),
                    encomenda_pedida(fulfillments=com_repetida, fulfillmentsCount=contagem(11)))
        with self.assertRaises(ErroShopify) as erro:
            loja.adaptador.por_numero("21910")
        self.assertIn("repetido", str(erro.exception))

    def test_duplicados_nao_contam_para_chegar_ao_limite_de_250(self) -> None:
        # 250 entradas e count 250, mas só 200 distintas.
        repetidas = [expedicao(1 + i % 200) for i in range(250)]
        loja = Loja(self._pagina_com_sonda_cheia(),
                    encomenda_pedida(fulfillments=repetidas, fulfillmentsCount=contagem(250)))
        with self.assertRaises(ErroShopify):
            loja.adaptador.por_numero("21910")

    # a contagem como verificação adicional --------------------------------

    def test_contagem_que_nao_e_exata_levanta(self) -> None:
        for precisao in ("AT_LEAST", "", None, "exact"):
            with self.subTest(precisao):
                with self.assertRaises(ErroShopify):
                    Loja(pagina([no(fulfillmentsCount=contagem(1, precisao))])
                         ).adaptador.por_numero("21910")

    def test_contagem_em_falta_ou_malformada_levanta(self) -> None:
        for descricao, valor in (("ausente", "__ausente__"), ("null", None),
                                 ("sem_count", {"precision": "EXACT"}),
                                 ("count_texto", {"count": "1", "precision": "EXACT"}),
                                 ("count_bool", {"count": True, "precision": "EXACT"})):
            with self.subTest(descricao):
                n = no()
                if valor == "__ausente__":
                    del n["fulfillmentsCount"]
                else:
                    n["fulfillmentsCount"] = valor
                with self.assertRaises(ErroShopify):
                    Loja(pagina([n])).adaptador.por_numero("21910")

    def test_contagem_e_lista_discordam_levanta(self) -> None:
        for total in (0, 2):
            with self.subTest(total):
                with self.assertRaises(ErroShopify):
                    Loja(pagina([no(fulfillmentsCount=contagem(total))])
                         ).adaptador.por_numero("21910")

    def test_a_contagem_nao_exata_da_segunda_resposta_levanta(self) -> None:
        loja = Loja(self._pagina_com_sonda_cheia(),
                    encomenda_pedida(fulfillments=self._lista(11),
                                     fulfillmentsCount=contagem(11, "AT_LEAST")))
        with self.assertRaises(ErroShopify):
            loja.adaptador.por_numero("21910")

    def test_falha_do_segundo_pedido_levanta(self) -> None:
        for resposta in ({"errors": [{"message": "Access denied"}]}, httpx.Response(403),
                         {"data": None}):
            with self.subTest(str(resposta)[:30]):
                loja = Loja(self._pagina_com_sonda_cheia(), resposta)
                with self.assertRaises(ErroShopify):
                    loja.adaptador.por_numero("21910")

    def test_so_leitura_e_sem_scope_novo(self) -> None:
        for doc in (modulo._CONSULTA_ENCOMENDAS, modulo._CONSULTA_ENCOMENDA_COMPLETA):
            self.assertRegex(doc, r"^\s*query\b")
            self.assertNotRegex(doc, r"(?i)\bmutation\b")
            for proibido in ("customer", "Customer", "lineItems", "product", "events"):
                self.assertNotIn(proibido, doc)


class IdsDoShopify(Base):
    """`legacyResourceId` é um UnsignedInt64, que o GraphQL serializa como
    texto só de dígitos. Validação estrita, antes de converter: `int()` dava
    9001 a 9001.9 e fazia passar um id que não existe."""

    ACEITES = (("9001", 9001), (9001, 9001), ("1", 1), (1, 1), ("5001", 5001),
               (str(2**64 - 1), 2**64 - 1), (2**64 - 1, 2**64 - 1))
    REJEITADOS = (
        9001.9, "9001.9", 9001.0, "9001.0", True, False, 0, "0", -1, "-1", "", " ",
        " 9001 ", "9001 ", " 9001", "+9001", "9e3", "9E3", "1e3", "0x10", "9_001",
        "9,001", "0900", "00", "9001\n", "\n9001", "abc", "9001abc", "١٢٣", "９００１", "9٠٠١", "9００１",
        None, [], ["9001"], {}, {"id": 9001}, (9001,), b"9001", 2**64, str(2**64),
        "9" * 40, -(2**64), float("nan"), float("inf"),
    )

    @classmethod
    def _em_json(cls) -> list:
        """Os rejeitados que uma resposta JSON consegue transportar."""
        transportaveis = []
        for valor in cls.REJEITADOS:
            try:
                json.dumps(valor, allow_nan=False)
            except (TypeError, ValueError):
                continue
            transportaveis.append(valor)
        return transportaveis

    def test_aceita_so_inteiro_positivo_real_ou_texto_de_digitos(self) -> None:
        for valor, esperado in self.ACEITES:
            with self.subTest(repr(valor)):
                self.assertEqual(modulo._id_shopify(valor), esperado)

    def test_rejeita_tudo_o_resto(self) -> None:
        for valor in self.REJEITADOS:
            with self.subTest(repr(valor)):
                self.assertIsNone(modulo._id_shopify(valor))

    def test_o_dominio_e_o_do_unsigned_int64(self) -> None:
        self.assertEqual(modulo._id_shopify(str(2**64 - 1)), 18446744073709551615)
        self.assertIsNone(modulo._id_shopify(str(2**64)))
        self.assertIsNone(modulo._id_shopify(0))

    def test_texto_enorme_e_rejeitado_sem_levantar_valueerror(self) -> None:
        """O `int()` de um texto com milhares de dígitos levanta ValueError
        (limite de conversão do Python) -- o comprimento vê-se antes."""
        for tamanho in (21, 25, 100, 4300, 4301, 5000, 100_000):
            with self.subTest(tamanho):
                self.assertIsNone(modulo._id_shopify("9" * tamanho))
                self.assertIsNone(modulo._id_shopify("1" + "0" * (tamanho - 1)))
        self.assertIsNone(modulo._id_shopify(10**5000))  # um int real também

    def test_o_comprimento_e_o_do_maximo_do_unsigned_int64(self) -> None:
        maximo = str(2**64 - 1)
        self.assertEqual(len(maximo), modulo._DIGITOS_MAXIMOS)
        self.assertEqual(modulo._id_shopify(maximo), 2**64 - 1)
        self.assertIsNone(modulo._id_shopify(str(2**64)))          # 20 dígitos, acima do máximo
        self.assertIsNone(modulo._id_shopify("1" + "0" * 20))      # 21 dígitos
        self.assertEqual(modulo._id_shopify("9" * 19), 10**19 - 1)  # 19 dígitos: converte
        self.assertEqual(modulo._id_shopify("1" + "0" * 19), 10**19)  # 20 dígitos, abaixo do máximo

    def test_texto_enorme_como_id_de_encomenda_levanta_erroshopify(self) -> None:
        for tamanho in (21, 5000):
            with self.subTest(tamanho):
                with self.assertRaises(ErroShopify) as erro:
                    Loja(pagina([no(legacyResourceId="9" * tamanho)])
                         ).adaptador.por_numero("21910")
                self.assertNotIsInstance(erro.exception, ValueError)
                with self.assertRaises(ErroShopify):
                    Loja(pagina([no(legacyResourceId="9" * tamanho)])
                         ).adaptador.por_email("cliente@cliente.example")

    def test_texto_enorme_como_id_de_expedicao_levanta_erroshopify(self) -> None:
        for tamanho in (21, 5000):
            with self.subTest(tamanho):
                exp = {**expedicao(1), "legacyResourceId": "9" * tamanho}
                with self.assertRaises(ErroShopify) as erro:
                    Loja(pagina([no(fulfillments=[exp])])).adaptador.por_numero("21910")
                self.assertIn("id válido", str(erro.exception))

    def test_texto_enorme_na_segunda_resposta_e_na_entrega(self) -> None:
        onze = [expedicao(i) for i in range(1, 12)]
        com_id_enorme = [{**onze[0], "legacyResourceId": "9" * 5000}, *onze[1:]]
        loja = Loja(pagina([no(fulfillments=onze)]),
                    encomenda_pedida(fulfillments=com_id_enorme))
        with self.assertRaises(ErroShopify):
            loja.adaptador.por_numero("21910")
        resposta = {"data": {"fulfillment": {
            "legacyResourceId": "9" * 5000, "order": {"legacyResourceId": "5001"},
            "deliveredAt": "2026-08-13T14:30:00Z"}}}
        self.assertIsNone(Loja(resposta).adaptador.data_entrega(5001, 9001))

    def test_o_maximo_do_unsigned_int64_e_aceite_de_ponta_a_ponta(self) -> None:
        maximo = str(2**64 - 1)
        [enc] = Loja(pagina([no(legacyResourceId=maximo)])).adaptador.por_numero("21910")
        self.assertEqual(enc["id"], 2**64 - 1)
        with self.assertRaises(ErroShopify):
            Loja(pagina([no(legacyResourceId=str(2**64))])).adaptador.por_numero("21910")

    def test_o_inteiro_permissivo_do_resto_do_modulo_nao_foi_alterado(self) -> None:
        # `_inteiro` continua a ser o de sempre para os argumentos de quem chama.
        self.assertEqual(modulo._inteiro("9001"), 9001)
        self.assertEqual(modulo._inteiro(9001.9), 9001)

    def test_id_de_expedicao_malformado_levanta_na_pagina(self) -> None:
        for valor in self._em_json():
            with self.subTest(repr(valor)):
                exp = {**expedicao(1), "legacyResourceId": valor}
                with self.assertRaises(ErroShopify) as erro:
                    Loja(pagina([no(fulfillments=[exp])])).adaptador.por_numero("21910")
                self.assertIn("id válido", str(erro.exception))

    def test_id_de_expedicao_malformado_levanta_na_segunda_resposta(self) -> None:
        onze = [expedicao(i) for i in range(1, 12)]
        onze[4] = {**onze[4], "legacyResourceId": "9005.9"}
        loja = Loja(pagina([no(fulfillments=[expedicao(i) for i in range(1, 12)])]),
                    encomenda_pedida(fulfillments=onze))
        with self.assertRaises(ErroShopify):
            loja.adaptador.por_numero("21910")

    def test_9001_ponto_9_nao_colide_com_9001(self) -> None:
        """O caso do review: duas expedições, 9001 e 9001.9, e o count a
        bater. Antes vinham como 9001 e 9001 (ou como duas distintas)."""
        exps = [expedicao(1), {**expedicao(2), "legacyResourceId": 9001.9}]
        with self.assertRaises(ErroShopify):
            Loja(pagina([no(fulfillments=exps)])).adaptador.por_numero("21910")
        exps = [expedicao(1), {**expedicao(2), "legacyResourceId": "9001.9"}]
        with self.assertRaises(ErroShopify):
            Loja(pagina([no(fulfillments=exps)])).adaptador.por_numero("21910")

    def test_id_de_encomenda_malformado_levanta(self) -> None:
        for valor in self._em_json():
            with self.subTest(repr(valor)):
                with self.assertRaises(ErroShopify):
                    Loja(pagina([no(legacyResourceId=valor)])).adaptador.por_numero("21910")

    def test_id_malformado_na_pagina_nao_e_curado_pela_segunda_consulta(self) -> None:
        """Um nó da página com id "5001.9" e a sonda cheia não pode virar a
        encomenda 5001 só porque a segunda resposta, essa sim, traz um id bom:
        o id da página já é inválido, e nem se chega a pedir a segunda."""
        onze = [expedicao(i) for i in range(1, 12)]
        for valor in ("5001.9", 5001.9, " 5001", "+5001", True, "05001"):
            with self.subTest(repr(valor)):
                loja = Loja(pagina([no(legacyResourceId=valor, fulfillments=onze)]),
                            encomenda_pedida(fulfillments=onze))
                with self.assertRaises(ErroShopify):
                    loja.adaptador.por_numero("21910")
                self.assertEqual(len(loja.pedidos), 1)

    def test_id_de_encomenda_na_segunda_resposta_tem_de_ser_estrito(self) -> None:
        primeira = pagina([no(fulfillments=[expedicao(i) for i in range(1, 12)])])
        for valor in ("5001.9", 5001.9, True, " 5001", "05001"):
            with self.subTest(repr(valor)):
                segunda = encomenda_pedida(legacyResourceId=valor,
                                           fulfillments=[expedicao(i) for i in range(1, 12)])
                with self.assertRaises(ErroShopify):
                    Loja(primeira, segunda).adaptador.por_numero("21910")

    def test_ids_da_resposta_da_entrega_tambem_sao_estritos(self) -> None:
        for order_id, exp_id in (("5001.9", "9001"), ("5001", "9001.9"),
                                 (5001.0, "9001"), ("5001", True), ("5001", 9001.0),
                                 ("5001", " 9001"), ("+5001", "9001"), ("5001", "9٠٠١"),
                                 ("5001", "09001"), (" 5001", "9001")):
            with self.subTest((order_id, exp_id)):
                resposta = {"data": {"fulfillment": {
                    "legacyResourceId": exp_id, "order": {"legacyResourceId": order_id},
                    "deliveredAt": "2026-08-13T14:30:00Z"}}}
                self.assertIsNone(Loja(resposta).adaptador.data_entrega(5001, 9001))

    def test_ids_validos_continuam_a_dar_a_data_de_entrega(self) -> None:
        for order_id, exp_id in (("5001", "9001"), (5001, 9001)):
            with self.subTest((order_id, exp_id)):
                resposta = {"data": {"fulfillment": {
                    "legacyResourceId": exp_id, "order": {"legacyResourceId": order_id},
                    "deliveredAt": "2026-08-13T14:30:00Z"}}}
                self.assertEqual(Loja(resposta).adaptador.data_entrega(5001, 9001), "2026-08-13")

    def test_ids_repetidos_continuam_a_levantar(self) -> None:
        # 9001 e "9001" são o mesmo id.
        exps = [{**expedicao(1), "legacyResourceId": 9001},
                {**expedicao(2), "legacyResourceId": "9001"}]
        with self.assertRaises(ErroShopify) as erro:
            Loja(pagina([no(fulfillments=exps)])).adaptador.por_numero("21910")
        self.assertIn("repetido", str(erro.exception))


class UmSoInstantaneo(Base):
    """A encomenda final sai de UMA resposta: a segunda consulta é integral e
    nada se copia da primeira para dentro dela."""

    ZONA = ZoneInfo("Europe/Lisbon")

    def _lista(self, n: int) -> list[dict]:
        return [expedicao(i) for i in range(1, n + 1)]

    def _primeira(self, **over: object) -> dict:
        return pagina([no(fulfillments=self._lista(11), fulfillmentsCount=contagem(12),
                          **over)])

    def _resultado(self, primeira: dict, segunda: dict) -> dict:
        [enc] = Loja(primeira, segunda).adaptador.por_numero("21910")
        return enc

    def test_a_segunda_consulta_pede_todos_os_campos_da_primeira(self) -> None:
        def campos(doc: str) -> set[str]:
            return set(re.findall(r"^\s{6}(\w+)", doc, re.M))
        self.assertEqual(campos(modulo._CONSULTA_ENCOMENDAS.split("nodes {")[1]),
                         campos(modulo._CONSULTA_ENCOMENDA_COMPLETA.split("order(id: $id) {")[1]))
        self.assertTrue({"legacyResourceId", "name", "createdAt", "cancelledAt",
                         "displayFulfillmentStatus", "currentTotalPriceSet",
                         "fulfillments", "fulfillmentsCount"} <= campos(
            modulo._CONSULTA_ENCOMENDA_COMPLETA))

    def test_contagem_12_na_primeira_e_11_na_segunda_sai_da_segunda(self) -> None:
        segunda = encomenda_pedida(fulfillments=self._lista(11), fulfillmentsCount=contagem(11))
        enc = self._resultado(self._primeira(), segunda)
        self.assertEqual(len(enc["fulfillments"]), 11)
        self.assertEqual(enc, modulo._encomenda_de(segunda["data"]["order"], self.ZONA, 250))

    def test_o_estado_agregado_da_segunda_e_o_que_vale(self) -> None:
        segunda = encomenda_pedida(displayFulfillmentStatus="FULFILLED",
                                   fulfillments=self._lista(11), fulfillmentsCount=contagem(11))
        enc = self._resultado(self._primeira(displayFulfillmentStatus="PARTIALLY_FULFILLED"),
                              segunda)
        self.assertEqual(enc["fulfillment_status"], "fulfilled")

    def test_preco_cancelamento_e_estados_nao_sao_os_da_primeira(self) -> None:
        primeira = self._primeira(
            email="primeiro@cliente.example", cancelledAt=None,
            displayFinancialStatus="PAID",
            currentTotalPriceSet={"shopMoney": {"amount": "45.90", "currencyCode": "EUR"}},
            billingAddress={"firstName": "Marta", "lastName": "Exemplo"})
        segunda = encomenda_pedida(
            email="segundo@cliente.example", cancelledAt="2026-08-12T08:00:00Z",
            displayFinancialStatus="REFUNDED",
            currentTotalPriceSet={"shopMoney": {"amount": "0.00", "currencyCode": "USD"}},
            billingAddress=None, phone=None, shippingAddress=None,
            fulfillments=self._lista(11), fulfillmentsCount=contagem(11))
        enc = self._resultado(primeira, segunda)
        self.assertEqual(enc["email"], "segundo@cliente.example")
        self.assertEqual(enc["cancelled_at"], "2026-08-12T09:00:00+01:00")
        self.assertEqual(enc["financial_status"], "refunded")
        self.assertEqual((enc["current_total_price"], enc["currency"]), ("0.00", "USD"))
        self.assertIsNone(enc["customer"])
        self.assertIsNone(enc["shipping_address"])
        self.assertEqual(enc, modulo._encomenda_de(segunda["data"]["order"], self.ZONA, 250))

    def test_o_cancelamento_que_desaparece_na_segunda_tambem_e_o_da_segunda(self) -> None:
        enc = self._resultado(
            self._primeira(cancelledAt="2026-08-12T08:00:00Z"),
            encomenda_pedida(cancelledAt=None, fulfillments=self._lista(11),
                             fulfillmentsCount=contagem(11)))
        self.assertIsNone(enc["cancelled_at"])

    def test_race_com_menos_expedicoes_na_segunda_e_um_instantaneo_coerente(self) -> None:
        """Entre as duas consultas a encomenda perdeu expedições: a segunda
        resposta vale inteira (10, com a sua contagem), nunca 12 de uma e o
        resto da outra."""
        segunda = encomenda_pedida(displayFulfillmentStatus="UNFULFILLED",
                                   fulfillments=self._lista(10), fulfillmentsCount=contagem(10))
        enc = self._resultado(self._primeira(), segunda)
        self.assertEqual(len(enc["fulfillments"]), 10)
        self.assertIsNone(enc["fulfillment_status"])
        self.assertEqual(enc, modulo._encomenda_de(segunda["data"]["order"], self.ZONA, 250))

    def test_race_com_contagem_incoerente_na_segunda_levanta(self) -> None:
        segunda = encomenda_pedida(fulfillments=self._lista(11), fulfillmentsCount=contagem(12))
        with self.assertRaises(ErroShopify):
            self._resultado(self._primeira(), segunda)

    def test_segunda_resposta_de_outra_encomenda_levanta(self) -> None:
        for resposta in (encomenda_pedida(legacyResourceId="7777", fulfillments=self._lista(11),
                                          fulfillmentsCount=contagem(11)),
                         encomenda_pedida(legacyResourceId=None),
                         {"data": {"order": None}}, {"data": {"order": []}},
                         {"data": {}}):
            with self.subTest(str(resposta)[:50]):
                with self.assertRaises(ErroShopify):
                    self._resultado(self._primeira(), resposta)

    def test_segunda_resposta_estruturalmente_incompleta_levanta(self) -> None:
        for campo in ("name", "createdAt", "cancelledAt", "displayFulfillmentStatus",
                      "currentTotalPriceSet", "fulfillments", "fulfillmentsCount"):
            with self.subTest(campo):
                segunda = encomenda_pedida(fulfillments=self._lista(11),
                                           fulfillmentsCount=contagem(11))
                del segunda["data"]["order"][campo]
                with self.assertRaises(ErroShopify):
                    self._resultado(self._primeira(), segunda)

    def test_segunda_resposta_com_estado_desconhecido_ou_data_invalida_levanta(self) -> None:
        for over in ({"displayFulfillmentStatus": "FUTURE_STATE"}, {"createdAt": "ontem"}):
            with self.subTest(over):
                segunda = encomenda_pedida(fulfillments=self._lista(11),
                                           fulfillmentsCount=contagem(11), **over)
                with self.assertRaises(ErroShopify):
                    self._resultado(self._primeira(), segunda)

    def test_segunda_resposta_completa_e_coerente_e_aceite(self) -> None:
        segunda = encomenda_pedida(fulfillments=self._lista(12), fulfillmentsCount=contagem(12))
        enc = self._resultado(self._primeira(), segunda)
        self.assertEqual(len(enc["fulfillments"]), 12)
        self.assertEqual(enc["id"], 5001)

    def test_o_dedupe_da_paginacao_ve_o_instantaneo_final(self) -> None:
        """A mesma encomenda em duas páginas, cada uma com a sua segunda
        consulta: o conteúdo final tem de coincidir para contar como uma só."""
        seg = encomenda_pedida(fulfillments=self._lista(11), fulfillmentsCount=contagem(11))
        loja = Loja(
            pagina([no(fulfillments=self._lista(11), fulfillmentsCount=contagem(11))],
                   seguinte="c1"), seg,
            pagina([no(fulfillments=self._lista(11), fulfillmentsCount=contagem(11))]), seg)
        self.assertEqual(len(loja.adaptador.por_numero("21910")), 1)


class EstadoDeExpedicaoDesconhecido(Base):
    def _uma(self, estado: object) -> dict:
        return Loja(pagina([no(displayFulfillmentStatus=estado)])).adaptador.por_numero("21910")[0]

    def test_valor_desconhecido_levanta_em_vez_de_virar_por_expedir(self) -> None:
        for estado in ("FUTURE_STATE", "fulfilled", "Fulfilled", "DELIVERED", " FULFILLED",
                       "UNKNOWN", 3, ["FULFILLED"], {"a": 1}, True):
            with self.subTest(estado):
                with self.assertRaises(ErroShopify) as erro:
                    self._uma(estado)
                self.assertIn("displayFulfillmentStatus", str(erro.exception))

    def test_o_resumo_nunca_diz_por_expedir_por_causa_de_um_estado_desconhecido(self) -> None:
        with self.assertRaises(ErroShopify):
            Loja(pagina([no(displayFulfillmentStatus="FUTURE_STATE")])).adaptador.por_email(
                "cliente@cliente.example")

    def test_todos_os_valores_do_enum_2026_01_sao_aceites(self) -> None:
        esperado = {"FULFILLED": "fulfilled", "PARTIALLY_FULFILLED": "partial",
                    "RESTOCKED": "restocked", "IN_PROGRESS": None, "ON_HOLD": None,
                    "OPEN": None, "PENDING_FULFILLMENT": None, "REQUEST_DECLINED": None,
                    "SCHEDULED": None, "UNFULFILLED": None}
        self.assertEqual(len(esperado), 10)
        for estado, rest in esperado.items():
            with self.subTest(estado):
                self.assertEqual(self._uma(estado)["fulfillment_status"], rest)


# ─────────────────────────────────────────────────────────────────────────────
# Transporte: endpoint, token, leitura apenas
# ─────────────────────────────────────────────────────────────────────────────

class Transporte(Base):
    def test_vai_ao_endpoint_graphql_da_versao_fixada(self) -> None:
        loja = Loja(pagina([]))
        loja.adaptador.por_numero("21910")
        self.assertEqual(
            loja.pedidos[0]["url"],
            f"https://a-loja.myshopify.com/admin/api/{modulo.VERSAO_API}/graphql.json",
        )
        self.assertRegex(modulo.VERSAO_API, r"^\d{4}-\d{2}$")

    def test_envia_o_token_e_pede_um_so_para_varias_consultas(self) -> None:
        loja = Loja(pagina([]), pagina([]))
        loja.adaptador.por_numero("1")
        loja.adaptador.por_email("a@b.pt")
        self.assertEqual({p["token"] for p in loja.pedidos}, {"token-falso"})
        self.assertEqual(loja.tokens, 1)

    def test_o_base_continua_a_ser_a_raiz_da_api_da_loja(self) -> None:
        self.assertEqual(Loja().adaptador.base,
                         f"https://a-loja.myshopify.com/admin/api/{modulo.VERSAO_API}")

    def test_link_admin_nao_mudou(self) -> None:
        self.assertEqual(
            Loja().adaptador.link_admin({"id": 5001}),
            "https://admin.shopify.com/store/a-loja/orders/5001",
        )
        self.assertEqual(Loja().adaptador.link_admin(None), "")


class SoLeitura(Base):
    def test_os_documentos_do_modulo_so_tem_query(self) -> None:
        documentos = [v for n, v in vars(modulo).items()
                      if n.startswith("_CONSULTA") and isinstance(v, str)]
        self.assertEqual(len(documentos), 4)
        for doc in documentos:
            with self.subTest(doc.split("(")[0].strip()):
                self.assertRegex(doc, r"^\s*query\s+\w+")
                self.assertNotRegex(doc, r"(?i)\bmutation\b")
                self.assertNotRegex(doc, r"(?i)\bsubscription\b")

    def test_nenhum_pedido_enviado_e_uma_mutation(self) -> None:
        loja = Loja(pagina([no()]), pagina([no()]), entrega("2026-08-13T14:30:00Z"))
        loja.adaptador.por_numero("21910")
        loja.adaptador.por_email("cliente@cliente.example")
        loja.adaptador.data_entrega(5001, 9001)
        self.assertEqual(len(loja.pedidos), 3)
        for pedido in loja.pedidos:
            self.assertRegex(pedido["query"], r"^\s*query\b")
            self.assertNotRegex(pedido["query"], r"(?i)\bmutation\b")

    def test_so_pede_o_que_o_resto_do_codigo_le(self) -> None:
        """Minimização, e a fronteira dos scopes: sem produtos, sem linhas de
        encomenda, sem o objeto Customer (`read_customers`), sem moradas
        completas."""
        pedido = modulo._CONSULTA_ENCOMENDAS
        for proibido in ("lineItems", "product", "variant", "customer", "Customer",
                         "address1", "address2", "city", "defaultEmailAddress",
                         "defaultPhoneNumber", "transactions", "note"):
            with self.subTest(proibido):
                self.assertNotIn(proibido, pedido)

    def test_o_adaptador_continua_sem_nenhum_metodo_de_escrita(self) -> None:
        publicos = {n for n in dir(Shopify) if not n.startswith("__")}
        escrita = re.compile(r"cancel|refund|update|create|delete|cancelar|alterar|"
                             r"reembolsar|apagar|criar|atualizar")
        self.assertEqual({n for n in publicos if escrita.search(n)}, set())


# ─────────────────────────────────────────────────────────────────────────────
# O contrato com quem consome
# ─────────────────────────────────────────────────────────────────────────────

def mensagem(**over: object) -> dict:
    base = {"de": "cliente@cliente.example", "nome": "Ana Silva",
            "assunto": "Encomenda", "corpo": "Onde está a encomenda #21910?"}
    base.update(over)
    return base


class ContratoComOMotor(Base):
    def test_o_adaptador_cobre_o_protocolo_comercio(self) -> None:
        """Os seis métodos do protocolo, por nome -- a conformidade completa
        (incluindo a ausência de escrita) está no ConformidadeDoComercio."""
        seis = ("por_numero", "por_email", "encomenda", "data_entrega",
                "link_admin", "_obter_token")
        for metodo in seis:
            with self.subTest(metodo):
                self.assertIn(metodo, dir(Comercio))
                self.assertTrue(callable(getattr(Shopify, metodo)))

    def test_numero_e_email_da_compra_e_exata(self) -> None:
        loja = Loja(pagina([no()]))
        achado = resolver_encomenda(loja.adaptador, mensagem(), "", "21910")
        self.assertEqual(achado.confianca, "exata")
        self.assertTrue(achado.pode_revelar)
        self.assertEqual(achado.encomenda["id"], 5001)

    def test_numero_com_outro_email_e_sem_indicios_nao_revela(self) -> None:
        loja = Loja(pagina([no()]))
        achado = resolver_encomenda(
            loja.adaptador, mensagem(de="outra@pessoa.example", nome="Zé"), "", "21910")
        self.assertEqual(achado.confianca, "media")
        self.assertFalse(achado.pode_revelar)

    def test_nome_completo_de_faturacao_da_o_nivel_alto(self) -> None:
        loja = Loja(pagina([no()]))
        achado = resolver_encomenda(
            loja.adaptador,
            mensagem(de="marta.p@outro.pt", nome="Marta Exemplo"), "", "21910")
        self.assertEqual(achado.confianca, "alta")
        self.assertIn("nome_completo_do_remetente", achado.razoes)

    def test_telefone_da_encomenda_no_texto_da_o_nivel_alto(self) -> None:
        loja = Loja(pagina([no()]))
        achado = resolver_encomenda(
            loja.adaptador,
            mensagem(de="outra@pessoa.example", nome="Zé",
                     corpo="Encomenda #21910, o meu número é 912 345 678"),
            "", "21910")
        self.assertEqual(achado.confianca, "alta")
        self.assertIn("telefone_no_texto", achado.razoes)

    def test_sem_numero_um_email_com_uma_encomenda_e_alta(self) -> None:
        loja = Loja(pagina([no()]))
        achado = resolver_encomenda(loja.adaptador, mensagem(), "", None)
        self.assertEqual(achado.confianca, "alta")
        self.assertEqual(achado.razoes, ("email_da_compra_unico",))

    def test_sem_numero_varias_encomendas_dao_opcoes_e_nao_revelam(self) -> None:
        loja = Loja(pagina([no(), no(name="#21800", legacyResourceId="5000",
                                     createdAt="2026-07-01T10:00:00Z")]))
        achado = resolver_encomenda(loja.adaptador, mensagem(), "", None)
        self.assertEqual(achado.confianca, "nenhuma")
        self.assertEqual(achado.opcoes, (("#21910", "2026-08-10"), ("#21800", "2026-07-01")))

    def test_o_resumo_de_uma_encomenda_completa(self) -> None:
        loja = Loja(pagina([no()]))
        [enc] = loja.adaptador.por_numero("21910")
        resumo = resumir_encomenda(enc)
        for esperado in ("Encomenda #21910", "Feita em: 2026-08-10", "Pagamento: pago",
                         "Envio: expedida", "Código de rastreio: RR123",
                         "Transportadora: CTT", "Estado do envio: entregue",
                         "Link de rastreio: https://ctt.example/RR123",
                         "Valor: 45.90 EUR"):
            self.assertIn(esperado, resumo)
        # O que nunca vai para o modelo.
        for segredo in ("cliente@cliente.example", "Marta", "1234-567", "912"):
            self.assertNotIn(segredo, resumo)

    def test_falha_da_shopify_chega_ao_motor_como_excecao(self) -> None:
        """A passagem apanha Exception em volta do resolver e escala."""
        loja = Loja(httpx.Response(500), httpx.Response(500), httpx.Response(500))
        with self.assertRaises(Exception):
            resolver_encomenda(loja.adaptador, mensagem(), "", "21910")


# ─────────────────────────────────────────────────────────────────────────────
# O token vem do control plane (MRA-08)
# ─────────────────────────────────────────────────────────────────────────────
#
# Nenhum destes testes toca na rede: o plano de agente e a Shopify são dois
# hosts de um mesmo MockTransport, e qualquer outro host levanta
# AssertionError. O relógio do módulo (`_agora`) está sob patch.

AGORA = datetime(2026, 10, 8, 12, 0, 0, tzinfo=timezone.utc)
HOST_AGENTE = "agente.exemplo.test"
URL_AGENTE = f"https://{HOST_AGENTE}"
AGENT_TOKEN = "a" * 43
TOKEN_SHOPIFY = "shpat_0123456789abcdef"
OUTRO_TOKEN = "shpat_fedcba9876543210"
# Aparece nos corpos de erro do control plane: se subir para uma mensagem, o
# teste vê-o.
MARCA_DO_CORPO = "CORPO-QUE-NAO-PODE-SUBIR"

CFG_AGENTE = SimpleNamespace(
    plataforma="shopify",
    shopify_store="a-loja.myshopify.com",
    shopify_client_id=NAO_PEDIDO,
    shopify_client_secret=NAO_PEDIDO,
    credencial_shopify=CREDENCIAL_SHOPIFY_AGENTE,
    agente_url=URL_AGENTE,
    agent_token=AGENT_TOKEN,
)


def iso(instante: datetime) -> str:
    return instante.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def credencial(token: str = TOKEN_SHOPIFY,
               expira: datetime | None = AGORA + timedelta(hours=1)) -> dict:
    """A resposta 200 do control plane."""
    return {"shopify": {"access_token": token,
                        "expires_at": None if expira is None else iso(expira)}}


class LojaAgente(Loja):
    """A Shopify falsa e o control plane falso, num transporte só que despacha
    por host. O control plane responde por fila (um valor que seja uma exceção
    é levantado no transporte) e regista o que lhe pedem; a Shopify é a da
    Loja, com os mesmos registos. Qualquer outro host é um erro do teste."""

    def __init__(self, *respostas: dict | httpx.Response,
                 agente: tuple | list = (), cfg: SimpleNamespace = CFG_AGENTE,
                 fuso: dict | httpx.Response | None = None) -> None:
        self.fila = list(respostas)
        self.pedidos: list[dict] = []
        self.pedidos_fuso: list[dict] = []
        self.fuso = fuso if fuso is not None else FUSO_LISBOA
        self.tokens = 0
        self.fila_agente = list(agente)
        self.pedidos_agente: list[dict] = []
        transporte = httpx.MockTransport(self._despachar)
        cliente_real = httpx.Client
        # Com os kwargs: o canal do agente leva a base_url e o Authorization
        # no construtor do cliente, e é isso que se quer ver chegar.
        with mock.patch.object(modulo.httpx, "Client",
                               lambda **kw: cliente_real(transport=transporte, **kw)):
            self.adaptador = criar_comercio(cfg)

    def _despachar(self, request: httpx.Request) -> httpx.Response:
        if request.url.host == HOST_AGENTE:
            self.pedidos_agente.append({
                "url": str(request.url),
                "metodo": request.method,
                "corpo": request.content,
                "autorizacao": request.headers.get("authorization"),
            })
            if not self.fila_agente:
                raise AssertionError("pedido a mais ao control plane falso")
            resposta = self.fila_agente.pop(0)
            if isinstance(resposta, Exception):
                raise resposta
            return (resposta if isinstance(resposta, httpx.Response)
                    else httpx.Response(200, json=resposta))
        if request.url.host == "a-loja.myshopify.com":
            return self._responder(request)
        raise AssertionError(f"host inesperado: {request.url.host}")


class BaseAgente(Base):
    def setUp(self) -> None:
        super().setUp()
        self.relogio = AGORA
        mock.patch.object(modulo, "_agora", lambda: self.relogio).start()

    def loja(self, *shopify: dict | httpx.Response, agente: tuple | list = (),
             zona: bool = True, cfg: SimpleNamespace = CFG_AGENTE) -> LojaAgente:
        """Com o fuso já conhecido por omissão, para os testes contarem só os
        pedidos de que falam."""
        loja = LojaAgente(*shopify, agente=agente, cfg=cfg)
        if zona:
            loja.adaptador._zona = ZoneInfo("Europe/Lisbon")
        return loja


class CredencialDoControlPlane(BaseAgente):
    def test_o_token_vem_do_canal_e_nunca_do_oauth(self) -> None:
        loja = self.loja(pagina([]), agente=[credencial()])
        loja.adaptador.por_numero("21910")
        self.assertEqual({p["token"] for p in loja.pedidos}, {TOKEN_SHOPIFY})
        self.assertEqual(loja.tokens, 0)  # nunca um pedido a /admin/oauth/access_token

    def test_o_pedido_ao_control_plane_e_o_do_contrato(self) -> None:
        """GET /v1/credenciais, sem query nem corpo, em HTTPS, com o Bearer."""
        loja = self.loja(pagina([]), agente=[credencial()])
        loja.adaptador.por_numero("21910")
        self.assertEqual(loja.pedidos_agente, [{
            "url": f"{URL_AGENTE}/v1/credenciais",
            "metodo": "GET",
            "corpo": b"",
            "autorizacao": f"Bearer {AGENT_TOKEN}",
        }])

    def test_o_bearer_e_o_agent_token_da_cfg_da_loja(self) -> None:
        outra = SimpleNamespace(**{**vars(CFG_AGENTE), "agent_token": "b" * 43})
        loja = self.loja(pagina([]), agente=[credencial()], cfg=outra)
        loja.adaptador.por_numero("21910")
        self.assertEqual(loja.pedidos_agente[0]["autorizacao"], "Bearer " + "b" * 43)

    def test_o_canal_e_o_partilhado_com_timeout_curto_e_sem_redirects(self) -> None:
        canal = self.loja().adaptador._canal
        self.assertIsInstance(canal, modulo.agente_http.CanalAgente)
        self.assertEqual(type(canal).TIMEOUT, 10.0)
        self.assertFalse(canal._http.follow_redirects)

    def test_e_reutilizado_entre_consultas(self) -> None:
        loja = self.loja(pagina([]), pagina([]), agente=[credencial()])
        loja.adaptador.por_numero("21910")
        loja.adaptador.por_email("cliente@cliente.example")
        self.assertEqual(len(loja.pedidos_agente), 1)
        self.assertEqual(len(loja.pedidos), 2)
        self.assertEqual({p["token"] for p in loja.pedidos}, {TOKEN_SHOPIFY})

    def test_renova_a_menos_de_2_minutos_do_fim(self) -> None:
        expira = AGORA + timedelta(minutes=10)
        loja = self.loja(pagina([]), pagina([]), pagina([]),
                         agente=[credencial(expira=expira), credencial(OUTRO_TOKEN)])
        loja.adaptador.por_numero("1")
        self.relogio = expira - timedelta(minutes=2, seconds=1)  # ainda fora da margem
        loja.adaptador.por_email("a@b.pt")
        self.assertEqual(len(loja.pedidos_agente), 1)
        self.relogio = expira - timedelta(minutes=2)             # na margem
        loja.adaptador.por_email("a@b.pt")
        self.assertEqual(len(loja.pedidos_agente), 2)
        self.assertEqual([p["token"] for p in loja.pedidos],
                         [TOKEN_SHOPIFY, TOKEN_SHOPIFY, OUTRO_TOKEN])

    def test_um_token_que_chega_dentro_da_margem_usa_se_e_nao_se_reutiliza(self) -> None:
        loja = self.loja(pagina([]), pagina([]),
                         agente=[credencial(expira=AGORA + timedelta(seconds=90)),
                                 credencial(OUTRO_TOKEN)])
        loja.adaptador.por_numero("1")
        loja.adaptador.por_email("a@b.pt")
        self.assertEqual([p["token"] for p in loja.pedidos], [TOKEN_SHOPIFY, OUTRO_TOKEN])
        self.assertEqual(len(loja.pedidos_agente), 2)

    def test_expires_at_null_reutiliza_se_na_invocacao(self) -> None:
        loja = self.loja(pagina([]), pagina([]), agente=[credencial(expira=None)])
        loja.adaptador.por_numero("1")
        self.relogio = AGORA + timedelta(days=400)
        loja.adaptador.por_email("a@b.pt")
        self.assertEqual(len(loja.pedidos_agente), 1)

    def test_503_do_control_plane_repete_e_sucede(self) -> None:
        loja = self.loja(pagina([]), agente=[httpx.Response(503), credencial()])
        loja.adaptador.por_numero("1")
        self.assertEqual(len(loja.pedidos_agente), 2)

    def test_401_da_shopify_com_token_em_cache_pede_um_novo_e_so_um(self) -> None:
        loja = self.loja(pagina([]), httpx.Response(401, text="Invalid"), pagina([]),
                         agente=[credencial(), credencial(OUTRO_TOKEN), credencial("x")])
        loja.adaptador.por_numero("1")
        self.assertEqual(loja.adaptador.por_email("a@b.pt"), [])
        self.assertEqual(len(loja.pedidos_agente), 2)   # +1 GET
        self.assertEqual([p["token"] for p in loja.pedidos],
                         [TOKEN_SHOPIFY, TOKEN_SHOPIFY, OUTRO_TOKEN])  # +1 POST
        # O novo token fica em memória: a consulta seguinte não pergunta.
        loja.fila.append(pagina([]))
        loja.adaptador.por_numero("2")
        self.assertEqual(len(loja.pedidos_agente), 2)

    def test_401_persistente_acaba_em_erro_com_dois_gets_no_total(self) -> None:
        loja = self.loja(pagina([]), httpx.Response(401, text="Invalid"),
                         httpx.Response(401, text="Invalid"),
                         agente=[credencial(), credencial(OUTRO_TOKEN), credencial("x")])
        loja.adaptador.por_numero("1")
        with self.assertRaises(ErroShopify) as erro:
            loja.adaptador.por_email("a@b.pt")
        self.assertEqual(erro.exception.estado, 401)
        self.assertEqual(len(loja.pedidos_agente), 2)
        self.assertEqual(len(loja.pedidos), 3)

    def test_o_token_descartado_depois_de_um_401_tambem_se_redige(self) -> None:
        # P0 do review: a Shopify pode devolver o token ANTIGO no corpo do erro
        # seguinte. O token descartado continua a ser segredo, e curto demais
        # para a redação por forma.
        loja = self.loja(pagina([]), httpx.Response(401, text="Invalid"),
                         httpx.Response(401, text=f"Invalid {TOKEN_SHOPIFY} / {OUTRO_TOKEN}"),
                         agente=[credencial(), credencial(OUTRO_TOKEN)])
        loja.adaptador.por_numero("1")
        with self.assertRaises(ErroShopify) as erro:
            loja.adaptador.por_email("a@b.pt")
        mensagem = str(erro.exception)
        self.assertNotIn(TOKEN_SHOPIFY, mensagem)
        self.assertNotIn(OUTRO_TOKEN, mensagem)
        self.assertIn("[redigido]", mensagem)

    def test_content_length_numerico_gigante_e_resposta_invalida_e_nao_valueerror(self) -> None:
        # P1 do review: int() de milhares de dígitos levanta ValueError.
        for declarado in ("9" * 5000, "9" * 13, "9" * 4301):
            resposta = httpx.Response(200, content=b"{}", headers={"content-length": declarado})
            loja = self.loja(agente=[resposta])
            with self.assertRaises(ErroCredencial) as erro:
                loja.adaptador.por_numero("1")
            self.assertEqual(erro.exception.motivo, "credencial_invalida", declarado[:4])

    def test_token_com_aspas_ou_barras_e_resposta_invalida(self) -> None:
        # P1 do review: um token com caracteres que o JSON escapa não seria
        # encontrado pela redação num corpo de erro. Só se aceita a forma que
        # nunca muda ao ser escrita num JSON.
        for token in ('a"b', "a\\b", "a b", "a/b", "a\nb"):
            loja = self.loja(agente=[credencial(token)])
            with self.assertRaises(ErroCredencial) as erro:
                loja.adaptador.por_numero("1")
            self.assertEqual(erro.exception.motivo, "credencial_invalida", repr(token))

    def test_retry_after_enorme_do_control_plane_e_limitado_e_nao_rebenta(self) -> None:
        # P1 do review: um Retry-After numérico gigante (ou de milhares de dígitos,
        # que dá infinito) suspendia a passagem ou levantava OverflowError.
        # O terceiro é um dígito que `str.isdigit()` aceita e `float()` não (o
        # byte 0xB2 lido como latin-1): tem de ser ignorado, não rebentar.
        for cabecalho in ("9" * 5000, "999999", "\xb2"):
            respostas = [httpx.Response(
                429, headers=[(b"retry-after", cabecalho.encode("latin-1"))])] * 3
            loja = self.loja(agente=respostas)
            with mock.patch("nucleo.http.time.sleep") as dorme:
                with self.assertRaises(ErroCredencial) as erro:
                    loja.adaptador.por_numero("1")
            self.assertEqual(erro.exception.motivo, "credencial_indisponivel", cabecalho[:6])
            for chamada in dorme.call_args_list:
                self.assertLessEqual(chamada.args[0], 60.0)

    def test_token_dentro_da_margem_com_retentativas_pergunta_uma_vez_e_o_401_nao_renova(self) -> None:
        # P2 do review: um token que chega já dentro da margem de expiração voltava
        # a ser pedido em cada retentativa de 5xx, e o 401 final de um token acabado
        # de pedir passava por «da memória» e provocava outro GET e outro POST.
        loja = self.loja(httpx.Response(503), httpx.Response(401, text="Invalid"),
                         agente=[credencial(expira=AGORA + timedelta(seconds=90)),
                                 credencial(OUTRO_TOKEN)])
        with mock.patch("nucleo.http.time.sleep"):
            with self.assertRaises(ErroShopify) as erro:
                loja.adaptador.por_numero("1")
        self.assertEqual(erro.exception.estado, 401)
        self.assertEqual(len(loja.pedidos_agente), 1)
        self.assertEqual({p["token"] for p in loja.pedidos}, {TOKEN_SHOPIFY})

    def test_um_valor_da_shopify_que_e_o_token_nao_chega_ao_erro_nem_ao_log(self) -> None:
        # P1 do review (2 caminhos): a Shopify pode refletir o token num campo que o
        # código interpola numa mensagem -- um estado de expedição inesperado -- ou
        # num fuso inexistente que se regista.
        loja = self.loja(pagina([no(displayFulfillmentStatus=TOKEN_SHOPIFY)]),
                         agente=[credencial()])
        with self.assertRaises(ErroShopify) as erro:
            loja.adaptador.por_numero("21910")
        self.assertNotIn(TOKEN_SHOPIFY, str(erro.exception))
        self.assertNotIn(TOKEN_SHOPIFY, repr(erro.exception.args))

        loja = self.loja(agente=[credencial()], zona=False)
        loja.fuso = fuso(TOKEN_SHOPIFY)
        with mock.patch.object(modulo, "log") as registo:
            self.assertIsNone(loja.adaptador._fuso())
        self.assertTrue(registo.called)
        self.assertNotIn(TOKEN_SHOPIFY, repr(registo.call_args_list))

        # E a data de entrega: um erro com o token no corpo regista-se redigido.
        loja = self.loja(*[httpx.Response(500, text=f"boom {TOKEN_SHOPIFY}")] * 3,
                         agente=[credencial()])
        with mock.patch.object(modulo, "log") as registo, mock.patch("nucleo.http.time.sleep"):
            self.assertIsNone(loja.adaptador.data_entrega(5001, 9001))
        self.assertNotIn(TOKEN_SHOPIFY, repr(registo.call_args_list))

    def test_a_causa_do_erro_nao_conserva_o_corpo_com_o_token(self) -> None:
        # Ronda 4 do review: um JSON inválido com o token no corpo deixava-o no
        # `doc` do JSONDecodeError que é a causa do ErroShopify.
        loja = self.loja(httpx.Response(200, text=f"nao e json {TOKEN_SHOPIFY}"),
                         agente=[credencial()])
        with self.assertRaises(ErroShopify) as erro:
            loja.adaptador.por_numero("1")
        self.assertIsNone(erro.exception.__cause__)
        self.assertIsNone(erro.exception.__context__)
        self.assertNotIn(TOKEN_SHOPIFY, str(erro.exception))

    def test_o_nome_da_encomenda_que_e_o_token_nao_chega_ao_log_da_data_de_entrega(self) -> None:
        # Ronda 4 do review: os outros campos do registo também se redigem.
        loja = self.loja(agente=[credencial()])
        loja.adaptador._tokens_vistos.add(TOKEN_SHOPIFY)
        encomenda = {"id": 5001, "name": TOKEN_SHOPIFY, "fulfillments": [
            {"id": 9001, "shipment_status": "delivered"}]}
        with mock.patch.object(modulo, "log") as registo:
            with mock.patch.object(loja.adaptador, "data_entrega",
                                   side_effect=RuntimeError("rede")):
                modulo.resumir_encomenda(
                    {**encomenda, "fulfillment_status": "fulfilled"}, loja.adaptador)
        self.assertTrue(registo.called, 'o caminho do log tem de ser exercido')
        self.assertNotIn(TOKEN_SHOPIFY, repr(registo.call_args_list))

    def test_os_codigos_do_erro_graphql_so_guardam_a_forma_de_um_codigo(self) -> None:
        # P2 do review: `ErroShopify.codigos` guardava texto livre da resposta.
        # Um token só de maiúsculas tem a forma de um código: o que o control plane
        # entregou nunca entra, e um de 43 caracteres (a forma do AGENT_TOKEN) também não.
        TOKEN_MAIUSCULAS = "SHPATTOKENMAIUSCULAS"
        corpo = {"errors": [
            {"message": "m", "extensions": {"code": TOKEN_MAIUSCULAS}},
            {"message": "m", "extensions": {"code": "A" * 43}},
            {"message": "m", "extensions": {"code": TOKEN_SHOPIFY}},
            {"message": "m", "extensions": {"code": "ACCESS_DENIED"}},
            {"message": "m", "extensions": {"code": "com espaço " + OUTRO_TOKEN}},
        ]}
        loja = self.loja(httpx.Response(200, json=corpo),
                         agente=[credencial(TOKEN_MAIUSCULAS)])
        with self.assertRaises(ErroShopify) as erro:
            loja.adaptador.por_numero("1")
        self.assertEqual(erro.exception.codigos, ("ACCESS_DENIED",))
        self.assertNotIn(TOKEN_MAIUSCULAS, repr(erro.exception.codigos))
        self.assertNotIn(TOKEN_SHOPIFY, repr(erro.exception.codigos))
        self.assertNotIn(OUTRO_TOKEN, repr(erro.exception.codigos))

    def test_401_de_um_token_acabado_de_pedir_nao_renova(self) -> None:
        loja = self.loja(httpx.Response(401, text="Invalid"),
                         agente=[credencial(), credencial(OUTRO_TOKEN)])
        with self.assertRaises(ErroShopify) as erro:
            loja.adaptador.por_numero("1")
        self.assertEqual(erro.exception.estado, 401)
        self.assertEqual(len(loja.pedidos_agente), 1)
        self.assertEqual(len(loja.pedidos), 1)

    def test_401_e_control_plane_que_recusa_na_renovacao_e_credencial_recusada(self) -> None:
        loja = self.loja(pagina([]), httpx.Response(401, text="Invalid"),
                         agente=[credencial(), httpx.Response(403)])
        loja.adaptador.por_numero("1")
        with self.assertRaises(ErroCredencial) as erro:
            loja.adaptador.por_email("a@b.pt")
        self.assertEqual(erro.exception.motivo, "credencial_recusada")
        self.assertEqual(len(loja.pedidos_agente), 2)


def _casos_de_falha() -> list[tuple]:
    """(nome, o que o control plane responde, o motivo, quantos GET). Fresco a
    cada chamada: as exceções e as respostas não se reutilizam."""
    def com(**over: object) -> dict:
        interior = dict(credencial()["shopify"])
        interior.update(over)
        return {"shopify": interior}

    indisponivel, recusada, invalida = (
        ErroCredencial.INDISPONIVEL, ErroCredencial.RECUSADA, ErroCredencial.INVALIDA)
    casos: list[tuple] = [
        ("sem credencial", [{}], indisponivel, 1),
        ("topo sem a chave shopify", [{"outra": 1}], invalida, 1),
        ("chave extra no topo",
         [{**credencial(), "outra": MARCA_DO_CORPO}], invalida, 1),
        ("refresh_token presente", [com(refresh_token=MARCA_DO_CORPO)], invalida, 1),
        ("chave extra em shopify", [com(scope=MARCA_DO_CORPO)], invalida, 1),
        ("sem expires_at",
         [{"shopify": {"access_token": TOKEN_SHOPIFY}}], invalida, 1),
        ("sem access_token",
         [{"shopify": {"expires_at": None}}], invalida, 1),
        ("shopify é texto", [{"shopify": MARCA_DO_CORPO}], invalida, 1),
        ("shopify é null", [{"shopify": None}], invalida, 1),
        ("shopify é lista", [{"shopify": [MARCA_DO_CORPO]}], invalida, 1),
        ("JSON inválido",
         [httpx.Response(200, content=b"isto nao e json " + MARCA_DO_CORPO.encode())],
         invalida, 1),
        ("JSON que é uma lista", [httpx.Response(200, json=[credencial()])], invalida, 1),
        ("JSON que é texto", [httpx.Response(200, content=b'"texto"')], invalida, 1),
        ("JSON null", [httpx.Response(200, content=b"null")], invalida, 1),
        ("bytes que não são UTF-8", [httpx.Response(200, content=b"\xff\xfe\x00")],
         invalida, 1),
        ("aninhamento que rebenta o parser",
         [httpx.Response(200, content=b"[" * 10000)], invalida, 1),
        ("corpo acima de 16 KiB",
         [httpx.Response(200, content=json.dumps(credencial()).encode() + b" " * 20000)],
         invalida, 1),
        ("401", [httpx.Response(401, text=MARCA_DO_CORPO)], recusada, 1),
        ("403", [httpx.Response(403, text=MARCA_DO_CORPO)], recusada, 1),
        ("503 x3", [httpx.Response(503, text=MARCA_DO_CORPO)] * 3, indisponivel, 3),
        ("500 x3", [httpx.Response(500, text=MARCA_DO_CORPO)] * 3, indisponivel, 3),
        ("429 x3", [httpx.Response(429, text=MARCA_DO_CORPO)] * 3, indisponivel, 3),
        ("302", [httpx.Response(302, headers={"location": "https://x.example/"},
                                text=MARCA_DO_CORPO)], indisponivel, 1),
        ("204", [httpx.Response(204)], indisponivel, 1),
        ("404", [httpx.Response(404, text=MARCA_DO_CORPO)], indisponivel, 1),
        ("timeout de ligação", [httpx.ConnectTimeout(MARCA_DO_CORPO)], indisponivel, 1),
        ("erro de ligação", [httpx.ConnectError(MARCA_DO_CORPO)], indisponivel, 1),
    ]
    for valor in ("", " ", "com espaço", "com\ttab", "com\nnova-linha", "çã",
                  "a" * 1025, 123, None, [TOKEN_SHOPIFY], True):
        casos.append((f"access_token {valor!r:.30}", [com(access_token=valor)], invalida, 1))
    for valor in (123, True, [], "2026-10-08T13:00:00", "2026-10-08T14:00:00+01:00",
                  "2026-10-08T11:00:00Z", iso(AGORA), "amanhã", ""):
        casos.append((f"expires_at {valor!r:.30}", [com(expires_at=valor)], invalida, 1))
    return casos


class FalhasDaCredencial(BaseAgente):
    def test_cada_falha_tem_o_seu_motivo_fixo_e_nao_deixa_nada_na_mensagem(self) -> None:
        for nome, fila, motivo, pedidos in _casos_de_falha():
            with self.subTest(nome):
                loja = self.loja(agente=fila, zona=False)
                saida = io.StringIO()
                with contextlib.redirect_stdout(saida):
                    with self.assertRaises(ErroCredencial) as erro:
                        loja.adaptador.por_numero("21910")
                    depois_da_primeira = len(loja.pedidos_agente)
                    with self.assertRaises(ErroCredencial) as segunda:
                        loja.adaptador.por_email("a@b.pt")
                self.assertEqual(erro.exception.motivo, motivo)
                self.assertIn(motivo, str(erro.exception))
                self.assertIsInstance(erro.exception, ErroShopify)
                self.assertIsInstance(erro.exception, RuntimeError)
                # Falha antes de qualquer pedido à Shopify.
                self.assertEqual(loja.pedidos, [])
                self.assertEqual(loja.pedidos_fuso, [])
                self.assertEqual(depois_da_primeira, pedidos)
                # A mesma instância não volta a perguntar ao control plane.
                self.assertEqual(len(loja.pedidos_agente), pedidos)
                self.assertEqual(segunda.exception.motivo, motivo)
                # Nem o token, nem o AGENT_TOKEN, nem o corpo: nem na mensagem
                # nem no que a consulta escreveu no log.
                for texto in (str(erro.exception), repr(erro.exception),
                              str(segunda.exception), saida.getvalue()):
                    for proibido in (TOKEN_SHOPIFY, OUTRO_TOKEN, AGENT_TOKEN,
                                     MARCA_DO_CORPO, "refresh"):
                        self.assertNotIn(proibido, texto)

    def test_a_decisao_da_passagem_e_a_de_uma_shopify_em_baixo(self) -> None:
        """O resolver deixa subir a exceção, e a passagem apanha Exception: o
        mesmo caminho do erro_na_consulta que já existia."""
        loja = self.loja(agente=[httpx.Response(503)] * 3, zona=False)
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(RuntimeError):
                resolver_encomenda(loja.adaptador, mensagem(), "", "21910")

    def test_data_entrega_com_a_credencial_em_baixo_e_none_como_com_a_shopify_em_baixo(self) -> None:
        loja = self.loja(agente=[httpx.Response(403)], zona=False)
        with contextlib.redirect_stdout(io.StringIO()) as saida:
            self.assertIsNone(loja.adaptador.data_entrega(5001, 9001))
        self.assertIn("erro-data-entrega", saida.getvalue())
        self.assertNotIn(AGENT_TOKEN, saida.getvalue())

    def test_o_motivo_e_um_codigo_fixo(self) -> None:
        with self.assertRaises(ValueError):
            ErroCredencial("qualquer coisa com o corpo todo")
        self.assertEqual(str(ErroCredencial("credencial_indisponivel", "HTTP 503")),
                         "Shopify credencial_indisponivel (HTTP 503)")


class Paridade(BaseAgente):
    """O mesmo roteiro de consultas, com as mesmas respostas da Shopify, nos
    dois modos: só o sítio de onde vem o token muda."""

    def _respostas(self) -> list:
        return [pagina([no()]), pagina([no()]), pagina([no()]),
                entrega("2026-08-13T14:30:00Z")]

    def _roteiro(self, adaptador: Shopify) -> dict:
        return {
            "numero": adaptador.por_numero("21910"),
            "email": adaptador.por_email("cliente@cliente.example"),
            "encomenda": adaptador.encomenda("21910", "cliente@cliente.example"),
            "entrega": adaptador.data_entrega(5001, 9001),
            "link": adaptador.link_admin({"id": 5001}),
        }

    def test_os_dois_modos_dao_o_mesmo_com_um_token_valido(self) -> None:
        legado = Loja(*self._respostas())
        agente = LojaAgente(*self._respostas(), agente=[credencial()])
        resultado_legado = self._roteiro(legado.adaptador)
        resultado_agente = self._roteiro(agente.adaptador)
        self.assertEqual(resultado_legado, resultado_agente)
        self.assertEqual(resultado_agente["entrega"], "2026-08-13")
        self.assertEqual(len(resultado_agente["numero"]), 1)

        def sem_token(pedidos: list[dict]) -> list[dict]:
            return [{k: v for k, v in p.items() if k != "token"} for p in pedidos]

        self.assertEqual(sem_token(legado.pedidos), sem_token(agente.pedidos))
        self.assertEqual(legado.pedidos_fuso, agente.pedidos_fuso)
        self.assertEqual({p["token"] for p in legado.pedidos}, {"token-falso"})
        self.assertEqual({p["token"] for p in agente.pedidos}, {TOKEN_SHOPIFY})
        self.assertEqual((legado.tokens, agente.tokens), (1, 0))
        self.assertEqual(len(agente.pedidos_agente), 1)


class ModoLegado(Base):
    """A Tripat3s: client credentials, exatamente como antes."""

    def test_sem_canal_e_sem_credencial_do_control_plane(self) -> None:
        self.assertIsNone(Loja().adaptador._canal)  # CFG não tem o campo

    def test_uma_cfg_explicitamente_legada_tambem_nao_cria_canal(self) -> None:
        cfg = SimpleNamespace(**vars(CFG), credencial_shopify="client_credentials")
        with mock.patch.object(modulo, "_CanalCredencial",
                               side_effect=AssertionError("criou um canal")):
            adaptador = criar_comercio(cfg)
        self.assertIsNone(adaptador._canal)

    def test_o_pedido_do_token_e_o_de_hoje(self) -> None:
        loja = Loja(pagina([]))
        vistos: list[httpx.Request] = []

        def registar(request: httpx.Request) -> httpx.Response:
            vistos.append(request)
            return loja._responder(request)

        loja.adaptador.http = httpx.Client(transport=httpx.MockTransport(registar))
        loja.adaptador.por_numero("21910")
        oauth = vistos[0]
        self.assertEqual((oauth.method, oauth.url.path),
                         ("POST", "/admin/oauth/access_token"))
        self.assertEqual(oauth.url.host, "a-loja.myshopify.com")
        self.assertEqual(
            {k: v[0] for k, v in parse_qs(oauth.content.decode()).items()},
            {"grant_type": "client_credentials", "client_id": "id-falso",
             "client_secret": "segredo-falso"})
        self.assertTrue(all(r.headers["x-shopify-access-token"] == "token-falso"
                            for r in vistos[1:]))
        self.assertEqual(loja.tokens, 1)

    def test_um_401_da_shopify_nao_renova(self) -> None:
        loja = Loja(httpx.Response(401, text="Invalid API key or access token"))
        loja.adaptador._zona = ZoneInfo("Europe/Lisbon")
        with self.assertRaises(ErroShopify) as erro:
            loja.adaptador.por_numero("21910")
        self.assertEqual(erro.exception.estado, 401)
        self.assertEqual(loja.tokens, 1)
        self.assertEqual(len(loja.pedidos), 1)

    def test_a_mensagem_do_erro_fica_como_sempre_foi(self) -> None:
        loja = Loja(httpx.Response(401, text="Invalid API key or access token token-falso"))
        loja.adaptador._zona = ZoneInfo("Europe/Lisbon")
        with self.assertRaises(ErroShopify) as erro:
            loja.adaptador.por_numero("21910")
        self.assertEqual(str(erro.exception),
                         "Shopify graphql 401: Invalid API key or access token token-falso")

    def test_os_erros_de_graphql_cortam_a_200_como_sempre(self) -> None:
        self.assertEqual(modulo._descrever_erros([{"message": "a" * 300}]), "a" * 200)
        self.assertEqual(modulo._descrever_erros("b" * 300), "b" * 200)

    def test_um_modo_desconhecido_nao_arranca(self) -> None:
        cfg = SimpleNamespace(**vars(CFG), credencial_shopify="outro-modo")
        with self.assertRaises(ValueError) as erro:
            criar_comercio(cfg)
        self.assertNotIn("segredo-falso", str(erro.exception))


class SegredosNoModoControlPlane(BaseAgente):
    def test_a_shopify_que_devolve_o_token_no_corpo_nao_o_faz_subir(self) -> None:
        corpos = {
            "401": httpx.Response(401, text=f"Invalid token {TOKEN_SHOPIFY} (x)"),
            "403 com o AGENT_TOKEN": httpx.Response(403, text=f"{AGENT_TOKEN} {TOKEN_SHOPIFY}"),
            "400": httpx.Response(400, text=f"bad {TOKEN_SHOPIFY}"),
            "erros de graphql": httpx.Response(200, json={
                "data": None, "errors": [{"message": f"bad {TOKEN_SHOPIFY}"}]}),
            "erros de graphql em texto": httpx.Response(200, json={
                "data": None, "errors": f"bad {TOKEN_SHOPIFY}"}),
        }
        for nome, resposta in corpos.items():
            with self.subTest(nome):
                loja = self.loja(resposta, agente=[credencial()])
                with self.assertRaises(ErroShopify) as erro:
                    loja.adaptador.por_numero("21910")
                self.assertNotIn(TOKEN_SHOPIFY, str(erro.exception))
                self.assertNotIn(AGENT_TOKEN, str(erro.exception))
                self.assertIn("[redigido]", str(erro.exception))

    def test_500_repetido_com_o_token_no_corpo(self) -> None:
        loja = self.loja(*[httpx.Response(500, text=f"erro {TOKEN_SHOPIFY}")] * 3,
                         agente=[credencial()])
        with self.assertRaises(ErroShopify) as erro:
            loja.adaptador.por_numero("21910")
        self.assertNotIn(TOKEN_SHOPIFY, str(erro.exception))

    def test_a_redacao_e_feita_antes_do_corte(self) -> None:
        """Um token a cavalo do limite de 200 caracteres não pode sobrar em
        bocados: cortar primeiro deixava um prefixo fora do alcance da redação."""
        texto = "x" * 195 + TOKEN_SHOPIFY
        for nome, resposta in (
            ("corpo http", httpx.Response(401, text=texto)),
            ("erros de graphql", httpx.Response(200, json={
                "data": None, "errors": [{"message": texto}]})),
        ):
            with self.subTest(nome):
                loja = self.loja(resposta, agente=[credencial()])
                with self.assertRaises(ErroShopify) as erro:
                    loja.adaptador.por_numero("21910")
                self.assertNotIn("shpat", str(erro.exception))

    def test_repr_e_str_do_adaptador_sem_segredos(self) -> None:
        loja = self.loja(pagina([]), agente=[credencial()])
        loja.adaptador.por_numero("21910")
        for texto in (repr(loja.adaptador), str(loja.adaptador)):
            self.assertNotIn(TOKEN_SHOPIFY, texto)
            self.assertNotIn(AGENT_TOKEN, texto)

    def test_nada_do_que_a_consulta_escreve_tem_os_tokens(self) -> None:
        """O caminho todo, renovação por 401 incluída."""
        loja = self.loja(pagina([]), httpx.Response(401, text=f"Invalid {TOKEN_SHOPIFY}"),
                         pagina([]), agente=[credencial(), credencial(OUTRO_TOKEN)])
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            loja.adaptador.por_numero("1")
            loja.adaptador.por_email("a@b.pt")
        self.assertIn("shopify-token-recusado", saida.getvalue())
        for proibido in (TOKEN_SHOPIFY, OUTRO_TOKEN, AGENT_TOKEN):
            self.assertNotIn(proibido, saida.getvalue())


if __name__ == "__main__":
    unittest.main()
