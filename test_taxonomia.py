"""Testes de `nucleo/taxonomia.py` — as listas fechadas e as etiquetas.

Documentam o comportamento atual do módulo, que é puro: sem rede, sem disco e
sem base de dados, por isso não há mocks nem ficheiros temporários.
"""

from __future__ import annotations

import unittest

from nucleo import taxonomia
from nucleo.taxonomia import (
    CATEGORIAS, ESTADOS_COMPROMISSO, ETIQUETA_URGENTE, ETIQUETAS, REGIMES,
    TIPOS_COMPROMISSO, etiquetas,
)


class ListasFechadasTest(unittest.TestCase):
    def test_regimes(self):
        self.assertEqual(REGIMES, ("ensaio", "producao"))

    def test_tipos_compromisso(self):
        self.assertEqual(
            TIPOS_COMPROMISSO,
            ("substituicao", "reembolso", "envio", "callback", "outro", "nenhum"),
        )

    def test_estados_compromisso(self):
        self.assertEqual(
            ESTADOS_COMPROMISSO,
            ("pendente", "concluido", "cancelado", "desconhecido"),
        )

    def test_categorias_sem_repetidos_e_com_outro(self):
        self.assertEqual(len(CATEGORIAS), 9)
        self.assertEqual(len(set(CATEGORIAS)), len(CATEGORIAS))
        self.assertIn("OUTRO", CATEGORIAS)

    def test_categorias_sao_identificadores_em_maiusculas(self):
        for c in CATEGORIAS:
            with self.subTest(categoria=c):
                self.assertEqual(c, c.upper())
                self.assertNotIn(" ", c)

    def test_listas_sao_tuplos(self):
        for lista in (REGIMES, CATEGORIAS, TIPOS_COMPROMISSO, ESTADOS_COMPROMISSO):
            self.assertIsInstance(lista, tuple)


class EtiquetasDicionarioTest(unittest.TestCase):
    def test_chaves_sao_categorias_conhecidas(self):
        for chave in ETIQUETAS:
            with self.subTest(chave=chave):
                self.assertIn(chave, CATEGORIAS)

    def test_outro_fica_de_fora(self):
        self.assertNotIn("OUTRO", ETIQUETAS)

    def test_todas_as_outras_categorias_tem_etiqueta(self):
        self.assertEqual(set(ETIQUETAS), set(CATEGORIAS) - {"OUTRO"})

    def test_valores_nao_vazios_e_distintos(self):
        valores = list(ETIQUETAS.values())
        self.assertTrue(all(v.strip() for v in valores))
        self.assertEqual(len(set(valores)), len(valores))

    def test_valores_exatos(self):
        self.assertEqual(ETIQUETAS, {
            "ACAO_SOBRE_ENCOMENDA": "Ação na encomenda",
            "COMPROMISSO_ANTERIOR": "Já prometido",
            "JULGAMENTO_HUMANO": "Decisão",
            "CONTEXTO_EM_FALTA": "Falta contexto",
            "DADOS_ENCOMENDA_EM_FALTA": "Falta informação",
            "LACUNA_DE_CONHECIMENTO": "Falta regra",
            "IDENTIDADE_NAO_VERIFICADA": "Identidade",
            "INVENTARIO_INDISPONIVEL": "Stock",
        })

    def test_etiqueta_urgente(self):
        self.assertEqual(ETIQUETA_URGENTE, "Urgente")
        self.assertNotIn(ETIQUETA_URGENTE, ETIQUETAS.values())


class EtiquetasFuncaoTest(unittest.TestCase):
    def test_devolve_tuplo(self):
        self.assertIsInstance(etiquetas("JULGAMENTO_HUMANO", "nao"), tuple)
        self.assertIsInstance(etiquetas("OUTRO", ""), tuple)

    def test_categoria_conhecida_sem_urgencia(self):
        for categoria, nome in ETIQUETAS.items():
            with self.subTest(categoria=categoria):
                self.assertEqual(etiquetas(categoria, "nao"), (nome,))

    def test_categoria_conhecida_com_urgencia(self):
        self.assertEqual(
            etiquetas("COMPROMISSO_ANTERIOR", "sim"),
            ("Já prometido", "Urgente"),
        )

    def test_categoria_vem_antes_da_urgencia(self):
        r = etiquetas("INVENTARIO_INDISPONIVEL", "alto")
        self.assertEqual(r[0], "Stock")
        self.assertEqual(r[-1], ETIQUETA_URGENTE)

    def test_outro_sem_urgencia_e_vazio(self):
        self.assertEqual(etiquetas("OUTRO", "nao"), ())

    def test_outro_com_urgencia_so_tem_urgente(self):
        self.assertEqual(etiquetas("OUTRO", "sim"), ("Urgente",))

    def test_categoria_desconhecida_ou_vazia(self):
        self.assertEqual(etiquetas("INEXISTENTE", "nao"), ())
        self.assertEqual(etiquetas("", "nao"), ())
        self.assertEqual(etiquetas("INEXISTENTE", "sim"), ("Urgente",))

    def test_categoria_nula_nao_rebenta(self):
        self.assertEqual(etiquetas(None, "nao"), ())
        self.assertEqual(etiquetas(None, "sim"), ("Urgente",))

    def test_categoria_distingue_maiusculas(self):
        self.assertEqual(etiquetas("julgamento_humano", "nao"), ())

    def test_valores_de_urgencia_que_contam(self):
        for u in ("sim", "alto", "alta"):
            with self.subTest(urgencia=u):
                self.assertEqual(etiquetas("OUTRO", u), (ETIQUETA_URGENTE,))

    def test_urgencia_ignora_maiusculas_e_espacos(self):
        for u in ("SIM", "Sim", "  sim  ", "ALTO", " Alta\n", "\tAlto"):
            with self.subTest(urgencia=u):
                self.assertEqual(etiquetas("OUTRO", u), (ETIQUETA_URGENTE,))

    def test_valores_de_urgencia_que_nao_contam(self):
        for u in ("", "   ", "nao", "não", "baixo", "baixa", "medio", "médio",
                  "media", "urgente", "true", "1", "sim sim"):
            with self.subTest(urgencia=u):
                self.assertEqual(etiquetas("OUTRO", u), ())

    def test_nunca_repete_urgente(self):
        r = etiquetas("JULGAMENTO_HUMANO", "sim")
        self.assertEqual(r.count(ETIQUETA_URGENTE), 1)

    def test_no_maximo_duas_etiquetas(self):
        for categoria in CATEGORIAS:
            for u in ("sim", "nao"):
                with self.subTest(categoria=categoria, urgencia=u):
                    self.assertLessEqual(len(etiquetas(categoria, u)), 2)

    def test_urgencia_nula_levanta_attributeerror(self):
        # O código não trata None em `urgencia` (chama `.strip()`): documenta-se
        # o comportamento atual, sem o apresentar como contrato desejável.
        with self.assertRaises(AttributeError):
            etiquetas("OUTRO", None)

    def test_nao_altera_o_dicionario(self):
        antes = dict(taxonomia.ETIQUETAS)
        etiquetas("JULGAMENTO_HUMANO", "sim")
        self.assertEqual(taxonomia.ETIQUETAS, antes)


if __name__ == "__main__":
    unittest.main()
