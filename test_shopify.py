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

import json
import re
import unittest
from types import SimpleNamespace
from unittest import mock

import httpx

import comercio.shopify as modulo
from comercio import criar as criar_comercio
from comercio.shopify import (
    ErroShopify,
    Shopify,
    resolver_encomenda,
    resumir_encomenda,
)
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
    return base


def pagina(nos: list[dict], seguinte: str | None = None) -> dict:
    return {"data": {"orders": {
        "nodes": nos,
        "pageInfo": {"hasNextPage": seguinte is not None, "endCursor": seguinte},
    }}}


class Loja:
    """A Shopify falsa: responde por ordem, e guarda o que lhe foi pedido."""

    def __init__(self, *respostas: dict | httpx.Response) -> None:
        self.fila = list(respostas)
        self.pedidos: list[dict] = []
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
            "created_at": "2026-08-10T10:00:00Z",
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
        self.assertEqual(enc["created_at"], "2026-05-01T09:00:00Z")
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

    def test_para_no_teto_de_paginas_e_regista_o_truncamento(self) -> None:
        respostas = [pagina([no(name="#1", legacyResourceId=str(n))], seguinte=f"c{n}")
                     for n in range(1, 9)]
        loja = Loja(*respostas)
        with mock.patch.object(modulo, "log") as registo:
            encontradas = loja.adaptador.por_numero("1")
        self.assertEqual(len(loja.pedidos), modulo._PAGINAS_MAX)
        self.assertEqual(len(encontradas), modulo._PAGINAS_MAX)
        self.assertEqual(registo.call_args.args[0], "shopify-paginacao-truncada")

    def test_pagina_seguinte_sem_cursor_e_erro(self) -> None:
        resposta = pagina([no()])
        resposta["data"]["orders"]["pageInfo"] = {"hasNextPage": True, "endCursor": None}
        with self.assertRaises(ErroShopify):
            Loja(resposta).adaptador.por_numero("21910")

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
    def test_payload_parcial_deixa_os_campos_a_none(self) -> None:
        minima = {"legacyResourceId": "7", "name": "#21910"}
        [enc] = Loja(pagina([minima])).adaptador.por_numero("21910")
        self.assertEqual(enc["id"], 7)
        for campo in ("email", "created_at", "cancelled_at", "financial_status",
                      "fulfillment_status", "customer", "shipping_address",
                      "current_total_price", "currency", "contact_email"):
            self.assertIsNone(enc[campo], campo)
        self.assertEqual(enc["fulfillments"], [])

    def test_o_motor_nao_rebenta_com_o_payload_parcial(self) -> None:
        minima = {"legacyResourceId": "7", "name": "#21910"}
        [enc] = Loja(pagina([minima])).adaptador.por_numero("21910")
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

    def test_expedicao_sem_id_nao_impede_o_resto(self) -> None:
        sem_id = no(fulfillments=[{"displayStatus": "IN_TRANSIT", "trackingInfo": []}])
        [enc] = Loja(pagina([sem_id])).adaptador.por_numero("21910")
        [exp] = enc["fulfillments"]
        self.assertIsNone(exp["id"])
        self.assertIsNone(exp["tracking_number"])
        self.assertEqual(exp["shipment_status"], "in_transit")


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
        self.assertEqual(enc["cancelled_at"], "2026-08-12T08:00:00Z")
        self.assertIn("Cancelada em: 2026-08-12", resumir_encomenda(enc))


# ─────────────────────────────────────────────────────────────────────────────
# Data de entrega
# ─────────────────────────────────────────────────────────────────────────────

def eventos(*estados: tuple[str, str], encomenda: str = "5001") -> dict:
    return {"data": {"fulfillment": {
        "legacyResourceId": "9001",
        "order": {"legacyResourceId": encomenda},
        "events": {"nodes": [{"status": s, "happenedAt": d} for s, d in estados]},
    }}}


class DataDeEntrega(Base):
    def test_devolve_a_data_do_evento_delivered(self) -> None:
        loja = Loja(eventos(("IN_TRANSIT", "2026-08-11T09:00:00Z"),
                            ("DELIVERED", "2026-08-13T14:30:00Z")))
        self.assertEqual(loja.adaptador.data_entrega(5001, 9001), "2026-08-13")

    def test_pede_a_expedicao_pelo_id_global(self) -> None:
        loja = Loja(eventos(("DELIVERED", "2026-08-13T14:30:00Z")))
        loja.adaptador.data_entrega(5001, 9001)
        self.assertEqual(loja.pedidos[0]["variaveis"], {"id": "gid://shopify/Fulfillment/9001"})

    def test_sem_evento_delivered_devolve_none(self) -> None:
        loja = Loja(eventos(("IN_TRANSIT", "2026-08-11T09:00:00Z")))
        self.assertIsNone(loja.adaptador.data_entrega(5001, 9001))

    def test_expedicao_de_outra_encomenda_devolve_none(self) -> None:
        loja = Loja(eventos(("DELIVERED", "2026-08-13T14:30:00Z"), encomenda="7777"))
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
        loja = Loja(pagina([no()]), eventos(("DELIVERED", "2026-08-13T14:30:00Z")))
        [enc] = loja.adaptador.por_numero("21910")
        resumo = resumir_encomenda(enc, loja.adaptador, prazo_dias=14)
        self.assertIn("Entregue em: 2026-08-13", resumo)
        self.assertIn("termina em: 2026-08-27", resumo)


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
        self.assertEqual(len(documentos), 2)
        for doc in documentos:
            with self.subTest(doc.split("(")[0].strip()):
                self.assertRegex(doc, r"^\s*query\s+\w+")
                self.assertNotRegex(doc, r"(?i)\bmutation\b")
                self.assertNotRegex(doc, r"(?i)\bsubscription\b")

    def test_nenhum_pedido_enviado_e_uma_mutation(self) -> None:
        loja = Loja(pagina([no()]), pagina([no()]), eventos(("DELIVERED", "2026-08-13T14:30:00Z")))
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


if __name__ == "__main__":
    unittest.main()
