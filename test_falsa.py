"""Testes de `comercio/falsa.py` — a plataforma de comércio falsa.

Documentam o comportamento atual do módulo, sem rede nem base de dados: o
dublê não faz nenhuma chamada, e a única função que toca no disco
(`encomendas_de_ensaio`) lê de uma pasta temporária.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from comercio import falsa
from comercio.falsa import (
    ENCOMENDAS_DE_ENSAIO, ComercioDeEnsaio, ShopifyFalsa, encomendas_de_ensaio,
)


def _cfg(raiz) -> SimpleNamespace:
    return SimpleNamespace(raiz=str(raiz))


class _ComPastaTemporaria(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.cfg = _cfg(self.raiz)

    def _gravar(self, conteudo: str) -> Path:
        pasta = self.raiz / "fixtures"
        pasta.mkdir(exist_ok=True)
        ficheiro = pasta / ENCOMENDAS_DE_ENSAIO
        ficheiro.write_text(conteudo, encoding="utf-8")
        return ficheiro


class LinkAdminTest(unittest.TestCase):
    def test_monta_o_link_com_o_id(self):
        loja = ShopifyFalsa()
        self.assertEqual(
            loja.link_admin({"id": 123}),
            "https://loja-falsa.invalid/admin/orders/123",
        )

    def test_sem_encomenda_ou_sem_id_devolve_string_vazia(self):
        loja = ShopifyFalsa()
        self.assertEqual(loja.link_admin(None), "")
        self.assertEqual(loja.link_admin({}), "")
        self.assertEqual(loja.link_admin({"id": None}), "")
        self.assertEqual(loja.link_admin({"id": 0}), "")
        self.assertEqual(loja.link_admin({"id": ""}), "")

    def test_regista_a_chamada_com_a_encomenda(self):
        loja = ShopifyFalsa()
        enc = {"id": 7}
        loja.link_admin(enc)
        loja.link_admin(None)
        self.assertEqual(loja.chamadas, [("link_admin", enc), ("link_admin", None)])

    def test_nao_levanta_mesmo_com_rebenta(self):
        loja = ShopifyFalsa(rebenta=True)
        self.assertEqual(loja.link_admin({"id": 1}), "https://loja-falsa.invalid/admin/orders/1")


class BaseTest(unittest.TestCase):
    def test_base_usa_tld_reservado(self):
        loja = ShopifyFalsa()
        self.assertEqual(loja.base, "https://loja-falsa.invalid/admin/api/2026-07")
        self.assertIn(".invalid/", loja.base)

    def test_chamadas_comeca_vazio_e_nao_e_partilhado(self):
        a, b = ShopifyFalsa(), ShopifyFalsa()
        a.link_admin(None)
        self.assertEqual(len(a.chamadas), 1)
        self.assertEqual(b.chamadas, [])


class ObterTokenTest(unittest.TestCase):
    def test_devolve_token_falso(self):
        loja = ShopifyFalsa()
        self.assertEqual(loja._obter_token(), "token-falso")
        self.assertEqual(loja.chamadas, [("_obter_token",)])

    def test_levanta_com_rebenta_e_regista_a_chamada(self):
        loja = ShopifyFalsa(rebenta=True)
        with self.assertRaisesRegex(RuntimeError, "Shopify 500"):
            loja._obter_token()
        self.assertEqual(loja.chamadas, [("_obter_token",)])


class PorNumeroEPorEmailTest(unittest.TestCase):
    def test_devolve_as_encomendas_configuradas(self):
        a, b = {"name": "#1"}, {"name": "#2"}
        loja = ShopifyFalsa(por_numero=[a], por_email=[a, b])
        self.assertEqual(loja.por_numero("1"), [a])
        self.assertEqual(loja.por_email("x@y.pt"), [a, b])

    def test_sem_configuracao_devolve_lista_vazia(self):
        loja = ShopifyFalsa()
        self.assertEqual(loja.por_numero("1"), [])
        self.assertEqual(loja.por_email("x@y.pt"), [])

    def test_none_equivale_a_lista_vazia(self):
        loja = ShopifyFalsa(por_numero=None, por_email=None)
        self.assertEqual(loja.por_numero(None), [])
        self.assertEqual(loja.por_email(None), [])

    def test_devolve_copia_e_nao_a_lista_interna(self):
        loja = ShopifyFalsa(por_numero=[{"name": "#1"}], por_email=[{"name": "#1"}])
        loja.por_numero("1").append({"name": "intruso"})
        loja.por_email("x").append({"name": "intruso"})
        self.assertEqual(loja.por_numero("1"), [{"name": "#1"}])
        self.assertEqual(loja.por_email("x"), [{"name": "#1"}])

    def test_regista_as_chamadas_por_ordem(self):
        loja = ShopifyFalsa()
        loja.por_numero("1001")
        loja.por_email("a@b.pt")
        loja.por_numero(None)
        self.assertEqual(
            loja.chamadas,
            [("numero", "1001"), ("email", "a@b.pt"), ("numero", None)],
        )

    def test_rebenta_levanta_e_regista(self):
        loja = ShopifyFalsa(por_numero=[{"name": "#1"}], rebenta=True)
        with self.assertRaisesRegex(RuntimeError, "Shopify 500"):
            loja.por_numero("1")
        with self.assertRaisesRegex(RuntimeError, "Shopify 500"):
            loja.por_email("a@b.pt")
        self.assertEqual(loja.chamadas, [("numero", "1"), ("email", "a@b.pt")])


class EncomendaTest(unittest.TestCase):
    def test_devolve_a_encomenda_cujo_email_coincide(self):
        a = {"name": "#1", "email": "outra@x.pt"}
        b = {"name": "#2", "email": "cliente@x.pt"}
        loja = ShopifyFalsa(por_numero=[a, b])
        self.assertIs(loja.encomenda("2", "cliente@x.pt"), b)

    def test_compara_sem_maiusculas_nem_espacos(self):
        enc = {"name": "#1", "email": "Cliente@X.pt"}
        loja = ShopifyFalsa(por_numero=[enc])
        self.assertIs(loja.encomenda("1", "  cliente@x.PT "), enc)

    def test_aceita_contact_email(self):
        enc = {"name": "#1", "email": "", "contact_email": "contacto@x.pt"}
        loja = ShopifyFalsa(por_numero=[enc])
        self.assertIs(loja.encomenda("1", "contacto@x.pt"), enc)

    def test_devolve_a_primeira_que_coincide(self):
        a = {"name": "#1", "email": "c@x.pt"}
        b = {"name": "#2", "email": "c@x.pt"}
        loja = ShopifyFalsa(por_numero=[a, b])
        self.assertIs(loja.encomenda("1", "c@x.pt"), a)

    def test_sem_coincidencia_devolve_none(self):
        loja = ShopifyFalsa(por_numero=[{"name": "#1", "email": "a@x.pt"}])
        self.assertIsNone(loja.encomenda("1", "b@x.pt"))

    def test_sem_encomendas_devolve_none(self):
        self.assertIsNone(ShopifyFalsa().encomenda("1", "a@x.pt"))

    def test_email_remetente_vazio_ou_nulo_nao_coincide(self):
        enc = {"name": "#1", "email": "", "contact_email": None}
        loja = ShopifyFalsa(por_numero=[enc])
        self.assertIsNone(loja.encomenda("1", ""))
        self.assertIsNone(loja.encomenda("1", None))

    def test_encomenda_sem_campos_de_email_nao_rebenta(self):
        loja = ShopifyFalsa(por_numero=[{"name": "#1"}])
        self.assertIsNone(loja.encomenda("1", "a@x.pt"))

    def test_ignora_o_numero_pedido(self):
        # Documenta o atual: o filtro é só pelo email, sobre `por_numero`.
        enc = {"name": "#1", "email": "a@x.pt"}
        loja = ShopifyFalsa(por_numero=[enc])
        self.assertIs(loja.encomenda("999", "a@x.pt"), enc)

    def test_nao_usa_a_lista_por_email(self):
        enc = {"name": "#1", "email": "a@x.pt"}
        loja = ShopifyFalsa(por_email=[enc])
        self.assertIsNone(loja.encomenda("1", "a@x.pt"))

    def test_regista_a_chamada(self):
        loja = ShopifyFalsa()
        loja.encomenda("1", "a@x.pt")
        self.assertEqual(loja.chamadas, [("encomenda", "1", "a@x.pt")])

    def test_rebenta_levanta_e_regista(self):
        loja = ShopifyFalsa(rebenta=True)
        with self.assertRaisesRegex(RuntimeError, "Shopify 500"):
            loja.encomenda("1", "a@x.pt")
        self.assertEqual(loja.chamadas, [("encomenda", "1", "a@x.pt")])


class DataEntregaTest(unittest.TestCase):
    def test_devolve_o_valor_configurado(self):
        loja = ShopifyFalsa(data_entrega="2026-01-05")
        self.assertEqual(loja.data_entrega(1, 2), "2026-01-05")

    def test_por_omissao_devolve_none(self):
        self.assertIsNone(ShopifyFalsa().data_entrega(1, 2))

    def test_regista_a_chamada(self):
        loja = ShopifyFalsa()
        loja.data_entrega(10, None)
        self.assertEqual(loja.chamadas, [("data_entrega", 10, None)])

    def test_rebenta_levanta_e_regista(self):
        loja = ShopifyFalsa(data_entrega="x", rebenta=True)
        with self.assertRaisesRegex(RuntimeError, "Shopify 500"):
            loja.data_entrega(1, 2)
        self.assertEqual(loja.chamadas, [("data_entrega", 1, 2)])


class ChamadasTest(unittest.TestCase):
    def test_todas_as_chamadas_ficam_por_ordem(self):
        loja = ShopifyFalsa()
        loja._obter_token()
        loja.por_numero("1")
        loja.por_email("a@x.pt")
        loja.encomenda("1", "a@x.pt")
        loja.data_entrega(1, 2)
        loja.link_admin(None)
        self.assertEqual(
            [c[0] for c in loja.chamadas],
            ["_obter_token", "numero", "email", "encomenda", "data_entrega", "link_admin"],
        )


class EncomendasDeEnsaioTest(_ComPastaTemporaria):
    def test_constante_do_nome_do_ficheiro(self):
        self.assertEqual(ENCOMENDAS_DE_ENSAIO, "encomendas.json")

    def test_sem_pasta_fixtures_devolve_lista_vazia(self):
        self.assertEqual(encomendas_de_ensaio(self.cfg), [])

    def test_pasta_sem_ficheiro_devolve_lista_vazia(self):
        (self.raiz / "fixtures").mkdir()
        self.assertEqual(encomendas_de_ensaio(self.cfg), [])

    def test_ficheiro_e_diretoria_com_o_mesmo_nome_devolve_lista_vazia(self):
        (self.raiz / "fixtures" / ENCOMENDAS_DE_ENSAIO).mkdir(parents=True)
        self.assertEqual(encomendas_de_ensaio(self.cfg), [])

    def test_le_as_encomendas_do_json(self):
        encomendas = [
            {"name": "#1001", "email": "a@x.pt", "financial_status": "paid",
             "line_items": [{"title": "Camisola"}]},
            {"name": "#1002"},
        ]
        self._gravar(json.dumps(encomendas))
        self.assertEqual(encomendas_de_ensaio(self.cfg), encomendas)

    def test_lista_json_vazia_devolve_lista_vazia(self):
        self._gravar("[]")
        self.assertEqual(encomendas_de_ensaio(self.cfg), [])

    def test_le_em_utf8(self):
        encomendas = [{"name": "#1", "nota": "Entrega à porta — João"}]
        self._gravar(json.dumps(encomendas, ensure_ascii=False))
        self.assertEqual(encomendas_de_ensaio(self.cfg), encomendas)

    def test_raiz_pode_ser_um_path(self):
        self._gravar('[{"name": "#1"}]')
        cfg = SimpleNamespace(raiz=self.raiz)
        self.assertEqual(encomendas_de_ensaio(cfg), [{"name": "#1"}])

    def test_json_invalido_levanta_erro(self):
        # Documenta o atual: o erro de parse não é apanhado.
        self._gravar("{isto não é json")
        with self.assertRaises(json.JSONDecodeError):
            encomendas_de_ensaio(self.cfg)


class ComercioDeEnsaioTest(_ComPastaTemporaria):
    def test_e_uma_shopify_falsa_e_guarda_a_cfg(self):
        loja = ComercioDeEnsaio(self.cfg)
        self.assertIsInstance(loja, ShopifyFalsa)
        self.assertIs(loja.cfg, self.cfg)

    def test_sem_fixtures_nao_conhece_encomendas(self):
        loja = ComercioDeEnsaio(self.cfg)
        self.assertEqual(loja.por_numero("1"), [])
        self.assertEqual(loja.por_email("a@x.pt"), [])
        self.assertIsNone(loja.encomenda("1", "a@x.pt"))

    def test_mesmas_encomendas_para_numero_e_email(self):
        encomendas = [{"name": "#1", "email": "a@x.pt"}, {"name": "#2", "email": "b@x.pt"}]
        self._gravar(json.dumps(encomendas))
        loja = ComercioDeEnsaio(self.cfg)
        self.assertEqual(loja.por_numero("qualquer"), encomendas)
        self.assertEqual(loja.por_email("qualquer"), encomendas)

    def test_encomenda_filtra_pelo_email(self):
        self._gravar(json.dumps([
            {"name": "#1", "email": "a@x.pt"},
            {"name": "#2", "email": "b@x.pt"},
        ]))
        loja = ComercioDeEnsaio(self.cfg)
        self.assertEqual(loja.encomenda("2", "B@x.pt")["name"], "#2")
        self.assertIsNone(loja.encomenda("2", "c@x.pt"))

    def test_herda_o_registo_de_chamadas_e_os_defaults(self):
        loja = ComercioDeEnsaio(self.cfg)
        self.assertEqual(loja.chamadas, [])
        self.assertEqual(loja._obter_token(), "token-falso")
        self.assertIsNone(loja.data_entrega(1, 2))
        self.assertEqual(loja.link_admin({"id": 5}), "https://loja-falsa.invalid/admin/orders/5")

    def test_nao_rebenta_por_omissao(self):
        loja = ComercioDeEnsaio(self.cfg)
        self.assertEqual(loja.por_numero("1"), [])

    def test_le_o_ficheiro_na_construcao(self):
        self._gravar('[{"name": "#1"}]')
        loja = ComercioDeEnsaio(self.cfg)
        self._gravar('[{"name": "#2"}]')
        self.assertEqual(loja.por_numero("x"), [{"name": "#1"}])


class ModuloTest(unittest.TestCase):
    def test_exporta_as_classes_e_funcoes_publicas(self):
        for nome in ("ShopifyFalsa", "ComercioDeEnsaio", "encomendas_de_ensaio"):
            with self.subTest(nome=nome):
                self.assertTrue(hasattr(falsa, nome))


if __name__ == "__main__":
    unittest.main()
