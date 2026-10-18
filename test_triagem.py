#!/usr/bin/env python3
"""Testes das fronteiras dos detetores de formulários em nucleo/triagem.py.

eh_formulario_contacto() e eh_formulario_devolucao() decidem se um email é um
reenvio do formulário de contacto do Shopify (mailer@shopify.com) ou do
formulário de devolução do Formspree (noreply@formspree.io). São eles que
impedem que um pedido real seja descartado como bulk mail (produção,
22/08/2026), por isso o que se prova aqui é onde passa a fronteira: remetente
exato, assunto no início e nada mais. Testa-se o comportamento atual, sem o
mudar. Sem rede, sem ficheiros.

    python -m unittest test_triagem -v
"""

from __future__ import annotations

import unittest

from nucleo.triagem import eh_formulario_contacto, eh_formulario_devolucao

REMETENTE_CONTACTO = "mailer@shopify.com"
REMETENTE_DEVOLUCAO = "noreply@formspree.io"

ASSUNTOS_CONTACTO = (
    "Nova mensagem de cliente",
    "New customer message",
    "Nova mensagem de cliente em Loja Exemplo",
    "New customer message on Loja Exemplo",
)
ASSUNTOS_DEVOLUCAO = (
    "New submission on Loja Exemplo",
    "New form submission from Loja Exemplo",
    "New submission from Loja Exemplo",
)


def mensagem(de: str, assunto: str) -> dict:
    return {"de": de, "assunto": assunto}


class DetetorContacto(unittest.TestCase):
    def test_assuntos_documentados_com_o_remetente_exato(self) -> None:
        for assunto in ASSUNTOS_CONTACTO:
            with self.subTest(assunto=assunto):
                self.assertTrue(
                    eh_formulario_contacto(mensagem(REMETENTE_CONTACTO, assunto))
                )

    def test_assunto_ignora_maiusculas(self) -> None:
        for assunto in ("NOVA MENSAGEM DE CLIENTE", "new Customer Message"):
            with self.subTest(assunto=assunto):
                self.assertTrue(
                    eh_formulario_contacto(mensagem(REMETENTE_CONTACTO, assunto))
                )

    def test_remetente_diferente_nao_conta(self) -> None:
        for de in (
            "mailer@shopify.com.example",
            "mailer@outro.com",
            "mailer@sub.shopify.com",
            "noreply@shopify.com",
            "mailer2@shopify.com",
            "xmailer@shopify.com",
            "shopify.com",
            "mailer",
            "",
        ):
            with self.subTest(de=de):
                self.assertFalse(
                    eh_formulario_contacto(mensagem(de, "New customer message"))
                )
                self.assertFalse(
                    eh_formulario_contacto(mensagem(de, "Nova mensagem de cliente"))
                )

    def test_remetente_com_maiusculas_nao_conta_hoje(self) -> None:
        # O detetor compara o remetente tal como vem, sem normalizar; quem
        # chama (correio/outlook.py) já o passa para minúsculas.
        for de in ("Mailer@shopify.com", "mailer@Shopify.com", "MAILER@SHOPIFY.COM"):
            with self.subTest(de=de):
                self.assertFalse(
                    eh_formulario_contacto(mensagem(de, "New customer message"))
                )

    def test_assunto_com_outro_prefixo_nao_conta(self) -> None:
        for assunto in (
            "Nova mensagem",
            "Nova mensagem do cliente",
            "New customer messages",
            "New customer",
            "Customer message",
            "Order confirmation",
            "New submission on Loja Exemplo",
        ):
            with self.subTest(assunto=assunto):
                self.assertFalse(
                    eh_formulario_contacto(mensagem(REMETENTE_CONTACTO, assunto))
                )

    def test_padrao_a_meio_do_assunto_nao_conta(self) -> None:
        for assunto in (
            "Re: Nova mensagem de cliente",
            "Fwd: New customer message",
            "[Loja] New customer message",
            " New customer message",
        ):
            with self.subTest(assunto=assunto):
                self.assertFalse(
                    eh_formulario_contacto(mensagem(REMETENTE_CONTACTO, assunto))
                )

    def test_assunto_vazio_nao_conta(self) -> None:
        for assunto in ("", "   "):
            with self.subTest(assunto=assunto):
                self.assertFalse(
                    eh_formulario_contacto(mensagem(REMETENTE_CONTACTO, assunto))
                )


class DetetorDevolucao(unittest.TestCase):
    def test_assuntos_documentados_com_o_remetente_exato(self) -> None:
        for assunto in ASSUNTOS_DEVOLUCAO:
            with self.subTest(assunto=assunto):
                self.assertTrue(
                    eh_formulario_devolucao(mensagem(REMETENTE_DEVOLUCAO, assunto))
                )

    def test_assunto_ignora_maiusculas(self) -> None:
        for assunto in ("NEW SUBMISSION ON Loja", "new Form Submission From Loja"):
            with self.subTest(assunto=assunto):
                self.assertTrue(
                    eh_formulario_devolucao(mensagem(REMETENTE_DEVOLUCAO, assunto))
                )

    def test_remetente_diferente_nao_conta(self) -> None:
        for de in (
            "noreply@formspree.io.example",
            "noreply@outro.com",
            "noreply@sub.formspree.io",
            "no-reply@formspree.io",
            "noreply2@formspree.io",
            "xnoreply@formspree.io",
            "formspree.io",
            "noreply",
            "",
        ):
            with self.subTest(de=de):
                self.assertFalse(
                    eh_formulario_devolucao(mensagem(de, "New submission on Loja"))
                )
                self.assertFalse(
                    eh_formulario_devolucao(mensagem(de, "New form submission from Loja"))
                )

    def test_remetente_com_maiusculas_nao_conta_hoje(self) -> None:
        # Tal como no contacto: sem normalização aqui, a minúscula vem do
        # correio/outlook.py.
        for de in ("NoReply@formspree.io", "noreply@Formspree.io", "NOREPLY@FORMSPREE.IO"):
            with self.subTest(de=de):
                self.assertFalse(
                    eh_formulario_devolucao(mensagem(de, "New submission on Loja"))
                )

    def test_assunto_com_outro_prefixo_nao_conta(self) -> None:
        for assunto in (
            "New submission",
            "New submission at Loja",
            "New form submission",
            "New forms submission on Loja",
            "New  submission on Loja",
            "New submissions on Loja",
            "New submissionon Loja",
            "Submission on Loja",
            "Nova mensagem de cliente",
        ):
            with self.subTest(assunto=assunto):
                self.assertFalse(
                    eh_formulario_devolucao(mensagem(REMETENTE_DEVOLUCAO, assunto))
                )

    def test_padrao_a_meio_do_assunto_nao_conta(self) -> None:
        for assunto in (
            "Re: New submission on Loja",
            "Fwd: New form submission from Loja",
            "[Loja] New submission on Loja",
            " New submission on Loja",
        ):
            with self.subTest(assunto=assunto):
                self.assertFalse(
                    eh_formulario_devolucao(mensagem(REMETENTE_DEVOLUCAO, assunto))
                )

    def test_assunto_vazio_nao_conta(self) -> None:
        for assunto in ("", "   "):
            with self.subTest(assunto=assunto):
                self.assertFalse(
                    eh_formulario_devolucao(mensagem(REMETENTE_DEVOLUCAO, assunto))
                )


class IndependenciaDosDetetores(unittest.TestCase):
    def test_contacto_nunca_e_devolucao(self) -> None:
        for assunto in ASSUNTOS_CONTACTO:
            with self.subTest(assunto=assunto):
                msg = mensagem(REMETENTE_CONTACTO, assunto)
                self.assertTrue(eh_formulario_contacto(msg))
                self.assertFalse(eh_formulario_devolucao(msg))

    def test_devolucao_nunca_e_contacto(self) -> None:
        for assunto in ASSUNTOS_DEVOLUCAO:
            with self.subTest(assunto=assunto):
                msg = mensagem(REMETENTE_DEVOLUCAO, assunto)
                self.assertTrue(eh_formulario_devolucao(msg))
                self.assertFalse(eh_formulario_contacto(msg))

    def test_remetente_de_um_com_assunto_do_outro_nao_conta_para_nenhum(self) -> None:
        cruzados = (
            mensagem(REMETENTE_CONTACTO, ASSUNTOS_DEVOLUCAO[0]),
            mensagem(REMETENTE_DEVOLUCAO, ASSUNTOS_CONTACTO[0]),
            mensagem(REMETENTE_DEVOLUCAO, ASSUNTOS_CONTACTO[1]),
            mensagem(REMETENTE_CONTACTO, ASSUNTOS_DEVOLUCAO[1]),
        )
        for msg in cruzados:
            with self.subTest(msg=msg):
                self.assertFalse(eh_formulario_contacto(msg))
                self.assertFalse(eh_formulario_devolucao(msg))


if __name__ == "__main__":
    unittest.main()
