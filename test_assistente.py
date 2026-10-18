"""Testes do assistente.

Sem dependências: corre na biblioteca padrão.

    python -m unittest test_assistente -v

Cobre as três coisas que se partem em silêncio: as regras de triagem (a camada
que decide o que nunca custa dinheiro), o tratamento de texto nas duas fronteiras
não confiáveis, e o registo local — incluindo a chave em que assenta.
"""

from __future__ import annotations

import ast
import contextlib
import hashlib
import inspect
import io
import json
import os
import re
import shutil
import socket
import sqlite3
import stat
import subprocess
import sys
import tarfile
import unittest
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

from aprender import (
    LIMIAR_DIVERGENCIA,
    compor_pergunta,
    LIMIAR_REESCRITA,
    REGUA,
    agrupar,
    aviso_sem_leitura,
    classificar,
    formatar_mensagem,
    mesmo_padrao,
    recolher,
    texto_acrescentado,
)

# O que o modelo devolve ao --perguntar: os campos, não a mensagem montada.
RESPOSTA_PERGUNTA = {
    "abertura": "ok",
    "casos": [{"titulo": "t", "cliente": "c", "assistente": "a",
               "enviaste": "e", "pergunta": "p"}],
    "fecho": "f",
}
import aquecer
import frota
import metricas
import situacao
import subprocess
from aquecer import (
    CHAVE_ULTIMO_AQUECIMENTO,
    MINUTOS_ATE_AQUECER,
    deve_aquecer,
    minutos_desde_ultima_chamada,
)
from exportar import anonimizar, anonimizar_endereco, palpitar
from medir_deriva import (
    comparar_gravado,
    contexto_do_caso,
    fechar_ciclo,
    linha_de_falhas,
    linhas_de_falhas,
)
from verificar_kb import analisar_base
import httpx
import verificar
from comercio.shopify import ErroCredencial, Shopify
from comercio.falsa import ComercioDeEnsaio, ShopifyFalsa
from correio.falso import CorreioDeEnsaio, CorreioFalso
from ia.falso import ModeloDeEnsaio
from admissao import campos as campos_admissao
from admissao import formulario as formulario_admissao
from admissao import ficha as ficha_admissao
from admissao import gerar as gerar_admissao
from admissao import guardas as guardas_admissao
from admissao import moldes as moldes_admissao
from admissao import validacao as validacao_admissao
import criar_loja
import eval as eval_modulo
from eval import avaliar
from comercio import PLATAFORMAS, criar as criar_comercio
from ia import FORNECEDORES_DE_IA, criar as criar_modelo
from ia.anthropic import Anthropic
from correio import FORNECEDORES, criar as criar_correio
import nucleo.config
import passagem
import nucleo.custo
import nucleo.texto
from nucleo.config import carregar_config, carregar_loja, pasta_da_loja, pasta_de_estado
from nucleo.custo import precos_de
from nucleo.esquemas import ESQUEMA_NUCLEO
from nucleo.protocolos import (
    AcessoNegado,
    Comercio,
    Correio,
    ErroCorreio,
    MensagemNaoEncontrada,
    Modelo,
)

from assistente import (
    CATEGORIAS,
    DOMINIOS_BASE,
    _NUCLEO,
    carregar_base,
    documentos_de,
    fragmentos_de,
    construir_prompt,
    montar_prompt,
    FALHAS_SEGUIDAS_PARA_ALERTA,
    PASSAGENS_ENTRE_AVISOS,
    deve_alertar,
    falhas_seguidas,
    Config,
    Correspondencia,
    Graph,
    _com_retentativa,
    agora,
    compromissos_do_fio,
    confirmar_costuras,
    decidir,
    emails_iguais,
    gravar_compromisso,
    nota_anexos_ignorados,
    resolver_encomenda,
    resumir_compromissos,
    abrir_db,
    abrir_db_existente,
    abrir_db_para_leitura,
    carregar_blocklist,
    cortar_citacao,
    carregar_config,
    cursor_atual,
    gravar_cursor,
    cursor_seguro,
    custo_estimado,
    desembrulhar_formulario_contacto,
    desembrulhar_formulario_devolucao,
    desembrulhar_formularios,
    ETIQUETAS,
    ETIQUETA_URGENTE,
    etiquetas,
    extrair_numero_encomenda,
    extrair_numeros_encomenda,
    gravar_meta,
    gravar_batimento,
    gravar_resultado,
    batimento,
    ja_processado,
    ler_meta,
    para_html,
    partir_mensagem,
    para_texto,
    processar,
    registar,
    registar_consumo,
    registar_consumo_se_houver_base,
    consumo_de_email,
    custo_dos_emails,
    RespostaIlegivel,
    consumo_por_ferramenta,
    contar_rascunhos_por_fechar,
    ultimo_consumo,
    somar_uso,
    resumir_encomenda,
    resumir_historico,
    saudacao,
    selecionar_anexos_de_imagem,
    verificar_restricao_diaria,
    sem_lixo_apos_assinatura,
    triar,
    triar_cabecalhos,
)

CAIXA = "apoio@loja.pt"


def cfg(**over: object) -> Config:
    base: dict[str, object] = {
        "api_key": "x", "tenant_id": "x", "client_id": "x", "client_secret": "x",
        "shopify_store": "x.myshopify.com", "shopify_client_id": "x",
        "shopify_client_secret": "x",
        "mailbox": CAIXA, "modelo": "claude-sonnet-5",
        "knowledge_dir": Path("lojas/exemplo/knowledge"),
        "blocklist": Path("lojas/exemplo/blocklist.txt"),
        "db": Path("t.db"), "max_body": 4000, "dry_run": True,
        "fio_mensagens": 8, "fio_chars": 400, "resolver_identidade": True,
        "pre_rascunhos": True, "registo_compromissos": True,
        "respostas_parciais": True, "processar_imagens": True,
        "empresa": "A Loja", "assinatura": "Equipa",
        "cat_rascunho": "IA-Rascunhado", "cat_humano": "Precisa de humano",
        "aviso": "--- rascunho automático ---",
        "outra_caixa_verificacao": "",
    }
    base.update(over)
    return Config(**base)  # type: ignore[arg-type]


def msg(**over: object) -> dict:
    base: dict[str, object] = {
        "id": "AAMk-1",
        "message_id": "<abc@mail.gmail.com>",
        "conversation_id": "conv-1",
        "assunto": "Dúvida sobre uma encomenda",
        "de": "cliente@cliente.example",
        "nome": "Ana Silva",
        "para": [CAIXA],
        "cc": [],
        "recebido": "2026-08-06T10:00:00Z",
        "categorias": [],
        "cabecalhos": [],
        "corpo": "Boa tarde, quando chega a minha encomenda?",
    }
    base.update(over)
    return base


BLOQUEADOS = frozenset(DOMINIOS_BASE)


class Triagem(unittest.TestCase):
    def test_email_de_cliente_passa(self) -> None:
        self.assertIsNone(triar(msg(), cfg(), BLOQUEADOS))

    def test_ja_processado(self) -> None:
        self.assertEqual(
            triar(msg(categorias=["IA-Rascunhado"]), cfg(), BLOQUEADOS), "ja-processado"
        )
        self.assertEqual(
            triar(msg(categorias=["Precisa de humano"]), cfg(), BLOQUEADOS),
            "ja-processado",
        )

    def test_outras_categorias_nao_bloqueiam(self) -> None:
        self.assertIsNone(triar(msg(categorias=["Urgente"]), cfg(), BLOQUEADOS))

    def test_anti_ciclo_dominio_proprio(self) -> None:
        """Um email do nosso domínio é um colega ou o nosso próprio rascunho."""
        self.assertEqual(
            triar(msg(de="joao@loja.pt"), cfg(), BLOQUEADOS), "dominio-proprio"
        )

    def test_a_propria_caixa(self) -> None:
        self.assertEqual(triar(msg(de=CAIXA), cfg(), BLOQUEADOS), "a-propria-caixa")

    def test_remetentes_automaticos(self) -> None:
        for endereco in (
            "noreply@parceiro.com", "no-reply@parceiro.com", "NoReply@Parceiro.com",
            "notifications@app.io", "mailer-daemon@servidor.net",
            "bounces+1@campanha.co", "newsletter@revista.pt",
        ):
            with self.subTest(endereco=endereco):
                motivo = triar(msg(de=endereco.lower()), cfg(), BLOQUEADOS)
                self.assertIsNotNone(motivo)
                self.assertTrue(motivo.startswith("remetente-automatico"))

    def test_dominio_bloqueado(self) -> None:
        motivo = triar(msg(de="pedidos@shopify.com"), cfg(), BLOQUEADOS)
        self.assertTrue(motivo.startswith("dominio-bloqueado"))

    def test_subdominio_bloqueado(self) -> None:
        motivo = triar(msg(de="alertas@mail.stripe.com"), cfg(), BLOQUEADOS)
        self.assertTrue(motivo.startswith("dominio-bloqueado"))

    def test_dominio_parecido_nao_bloqueia(self) -> None:
        """notshopify.com não pode casar com shopify.com."""
        self.assertIsNone(triar(msg(de="ana@notshopify.com"), cfg(), BLOQUEADOS))

    def test_formulario_contacto_shopify_passa(self) -> None:
        """mailer@shopify.com com o assunto do formulário não é bloqueado —

        é um cliente real disfarçado de notificação (visto em produção,
        18/08/2026): o replyTo já aponta para o cliente, só falta não
        descartar a mensagem antes de a poder desembrulhar.
        """
        motivo = triar(
            msg(de="mailer@shopify.com",
                assunto="Nova mensagem de cliente em 17/08/2026 às 14:45"),
            cfg(), BLOQUEADOS,
        )
        self.assertIsNone(motivo)

    def test_formulario_contacto_shopify_em_ingles_passa(self) -> None:
        """4 casos reais entre 29/08 e 01/09/2026 ficaram bloqueados como
        dominio-bloqueado:shopify.com por o assunto vir em inglês -- o
        padrão só reconhecia "Nova mensagem de cliente". Este teste é
        literalmente um dos assuntos reais encontrados na base de produção."""
        motivo = triar(
            msg(de="mailer@shopify.com",
                assunto="New customer message on August 29, 2026 at 1:35 pm"),
            cfg(), BLOQUEADOS,
        )
        self.assertIsNone(motivo)

    def test_mailer_shopify_com_outro_assunto_continua_bloqueado(self) -> None:
        """A exceção é só para o formulário de contacto, não para mailer@ em geral."""
        motivo = triar(
            msg(de="mailer@shopify.com", assunto="A tua fatura mensal"),
            cfg(), BLOQUEADOS,
        )
        self.assertTrue(motivo.startswith("dominio-bloqueado"))

    def test_outro_local_shopify_com_assunto_de_formulario_continua_bloqueado(self) -> None:
        """Só mailer@shopify.com tem a exceção, não qualquer remetente do domínio."""
        motivo = triar(
            msg(de="pedidos@shopify.com",
                assunto="Nova mensagem de cliente em 17/08/2026 às 14:45"),
            cfg(), BLOQUEADOS,
        )
        self.assertTrue(motivo.startswith("dominio-bloqueado"))

    def test_formulario_devolucao_formspree_passa(self) -> None:
        """noreply@formspree.io com o assunto do formulário de devolução não é
        bloqueado como remetente automático -- é uma submissão real do
        formulário de devolução do site, disfarçada de notificação (visto em
        produção, 22/08/2026: todas as submissões estavam a ser descartadas
        desde sempre, "noreply" apanhava-as em _ROBOS)."""
        motivo = triar(
            msg(de="noreply@formspree.io", assunto="New submission from Devolução site"),
            cfg(), BLOQUEADOS,
        )
        self.assertIsNone(motivo)

    def test_formspree_com_outro_assunto_continua_bloqueado(self) -> None:
        """A exceção é só para o formulário de devolução, não para o Formspree em geral."""
        motivo = triar(
            msg(de="noreply@formspree.io", assunto="The Missing Step in Your AI-Generated Form"),
            cfg(), BLOQUEADOS,
        )
        self.assertTrue(motivo.startswith("remetente-automatico"))

    def test_outro_local_formspree_com_assunto_de_formulario_continua_bloqueado(self) -> None:
        """Só noreply@formspree.io tem a exceção, não qualquer remetente do domínio."""
        motivo = triar(
            msg(de="newsletter@formspree.io", assunto="New submission from Devolução site"),
            cfg(), BLOQUEADOS,
        )
        self.assertTrue(motivo.startswith("remetente-automatico"))

    def test_loja_nao_e_destinataria(self) -> None:
        self.assertEqual(
            triar(msg(para=["outra@empresa.pt"], cc=[]), cfg(), BLOQUEADOS),
            "nao-endereçado",
        )

    def test_loja_em_cc_passa(self) -> None:
        self.assertIsNone(
            triar(msg(para=["outra@empresa.pt"], cc=[CAIXA]), cfg(), BLOQUEADOS)
        )

    def test_sem_destinatarios_passa(self) -> None:
        """Entrega por Bcc não tem destinatários: decide o modelo, não a triagem."""
        self.assertIsNone(triar(msg(para=[], cc=[]), cfg(), BLOQUEADOS))

    def test_sem_remetente(self) -> None:
        self.assertEqual(triar(msg(de=""), cfg(), BLOQUEADOS), "sem-remetente")


class TriagemCabecalhos(unittest.TestCase):
    def test_mensagem_normal_passa(self) -> None:
        self.assertIsNone(triar_cabecalhos(msg(cabecalhos=[("Received", "mx.gmail.com")])))

    def test_list_unsubscribe(self) -> None:
        motivo = triar_cabecalhos(msg(cabecalhos=[("List-Unsubscribe", "<https://x>")]))
        self.assertTrue(motivo.startswith("cabecalho-massa"))

    def test_feedback_id_bloqueia_fora_do_formulario_de_contacto(self) -> None:
        """feedback-id continua a ser sinal de bulk mail para o resto do correio."""
        motivo = triar_cabecalhos(msg(cabecalhos=[("Feedback-ID", "1:2:3:SendGrid")]))
        self.assertEqual(motivo, "cabecalho-massa:feedback-id")

    def test_feedback_id_nao_bloqueia_formulario_de_contacto(self) -> None:
        """A Shopify carimba feedback-id em tudo o que reencaminha, incluindo o
        formulário de contacto -- não é bulk mail aqui (visto em produção,
        20/08/2026: um cliente real ficava descartado em silêncio).

        veio_do_formulario_contacto=True simula o que processar() calcula
        antes de desembrulhar_formulario_contacto() substituir msg["de"] --
        a esta altura, no fluxo real, msg["de"] já não é
        "mailer@shopify.com"."""
        motivo = triar_cabecalhos(
            msg(cabecalhos=[("Feedback-ID", "1:2:3:SendGrid")]),
            veio_do_formulario_contacto=True,
        )
        self.assertIsNone(motivo)

    def test_outro_cabecalho_massa_continua_a_bloquear_formulario_de_contacto(self) -> None:
        """A exceção é só para feedback-id -- outros sinais de bulk mail continuam
        a bloquear o formulário de contacto na mesma."""
        motivo = triar_cabecalhos(
            msg(cabecalhos=[("List-Unsubscribe", "<https://x>")]),
            veio_do_formulario_contacto=True,
        )
        self.assertEqual(motivo, "cabecalho-massa:list-unsubscribe")

    def test_list_unsubscribe_bloqueia_fora_do_formulario_de_devolucao(self) -> None:
        """list-unsubscribe continua a ser sinal de bulk mail para o resto do correio."""
        motivo = triar_cabecalhos(msg(cabecalhos=[("List-Unsubscribe", "<https://x>")]))
        self.assertEqual(motivo, "cabecalho-massa:list-unsubscribe")

    def test_list_unsubscribe_nao_bloqueia_formulario_de_devolucao(self) -> None:
        """O Formspree carimba list-unsubscribe em tudo o que envia, incluindo
        as submissões do formulário de devolução do site -- não é bulk mail
        aqui (visto em produção, 22/08/2026: todas as submissões deste
        formulário estavam a ser descartadas desde sempre)."""
        motivo = triar_cabecalhos(
            msg(cabecalhos=[("List-Unsubscribe", "<https://x>")]),
            veio_do_formulario_devolucao=True,
        )
        self.assertIsNone(motivo)

    def test_outro_cabecalho_massa_continua_a_bloquear_formulario_de_devolucao(self) -> None:
        """A exceção é só para list-unsubscribe -- outros sinais de bulk mail
        continuam a bloquear o formulário de devolução na mesma."""
        motivo = triar_cabecalhos(
            msg(cabecalhos=[("Feedback-ID", "1:2:3:SendGrid")]),
            veio_do_formulario_devolucao=True,
        )
        self.assertEqual(motivo, "cabecalho-massa:feedback-id")

    def test_cabecalho_e_insensivel_a_maiusculas(self) -> None:
        self.assertIsNotNone(triar_cabecalhos(msg(cabecalhos=[("list-ID", "<news>")])))

    def test_precedence_massa(self) -> None:
        for valor in ("bulk", "list", "junk", "auto_reply", "Bulk"):
            with self.subTest(valor=valor):
                self.assertEqual(
                    triar_cabecalhos(msg(cabecalhos=[("Precedence", valor)])),
                    "precedence-massa",
                )

    def test_precedence_normal_passa(self) -> None:
        self.assertIsNone(triar_cabecalhos(msg(cabecalhos=[("Precedence", "normal")])))

    def test_auto_submitted(self) -> None:
        for valor in ("auto-generated", "auto-replied", "AUTO-NOTIFIED"):
            with self.subTest(valor=valor):
                self.assertEqual(
                    triar_cabecalhos(msg(cabecalhos=[("Auto-Submitted", valor)])),
                    "auto-submitted",
                )

    def test_auto_submitted_no_passa(self) -> None:
        """RFC 3834: `no` é o que uma mensagem escrita por uma pessoa diz."""
        self.assertIsNone(triar_cabecalhos(msg(cabecalhos=[("Auto-Submitted", "no")])))

    def test_corpo_vazio(self) -> None:
        self.assertEqual(triar_cabecalhos(msg(corpo="  \n ")), "corpo-vazio")


class FormularioContactoShopify(unittest.TestCase):
    """Mensagens de cliente reencaminhadas pelo Shopify como mailer@shopify.com.

    O corpo real (visto ao vivo em produção, 18/08/2026, via Graph) é o texto
    já achatado pelo para_texto()/cortar_citacao() do detalhe do email — daí
    o formato "Rótulo:\\n\\nValor" usado nos casos abaixo, não HTML.
    """

    CORPO_REAL = (
        "Recebeu uma nova mensagem do formulário de contacto da sua loja "
        "online.\n\nCódigo do país:\n\nPT\n\nName:\n\nPatrícia Exemplo\n\n"
        "E-mail:\n\npatricia.exemplo@cliente.example\n\nPhone:\n\n900000001"
        "\n\nCorpo:\n\nBoa tarde, já tinha enviado email mas não recebi "
        "mais resposta.\n\nWebsite:\n\n"
    )

    def test_extrai_remetente_real_e_corpo(self) -> None:
        m = msg(de="mailer@shopify.com", nome="Loja Exemplo (Shopify)",
                corpo=self.CORPO_REAL)
        self.assertTrue(desembrulhar_formulario_contacto(m))
        self.assertEqual(m["de"], "patricia.exemplo@cliente.example")
        self.assertEqual(m["nome"], "Patrícia Exemplo")
        self.assertIn("já tinha enviado email", m["corpo"])
        # O campo "Website" do formulário (sempre vazio nos casos reais) não
        # deve ficar pendurado no fim do texto que vai para o modelo.
        self.assertNotIn("Website", m["corpo"])

    def test_corpo_sem_marcador_do_formulario_nao_mexe_na_mensagem(self) -> None:
        """Uma notificação genuína do Shopify não deve ser confundida com isto."""
        original = msg(de="mailer@shopify.com", corpo="Aviso qualquer da plataforma.")
        m = dict(original)
        self.assertFalse(desembrulhar_formulario_contacto(m))
        self.assertEqual(m, original)

    def test_corpo_sem_email_valido_nao_mexe_na_mensagem(self) -> None:
        original = msg(
            de="mailer@shopify.com",
            corpo="Recebeu uma nova mensagem do formulário de contacto da "
                  "sua loja online.\n\nName:\n\nAlguém\n\nCorpo:\n\nOlá.",
        )
        m = dict(original)
        self.assertFalse(desembrulhar_formulario_contacto(m))
        self.assertEqual(m, original)

    def test_versao_inglesa_do_formulario_tambem_se_reconhece(self) -> None:
        """4 casos reais entre 29/08 e 01/09/2026 (assunto "New customer
        message on...") foram descartados como dominio-bloqueado:shopify.com
        antes sequer de chegar aqui -- o assunto só reconhecia português (ver
        _PADRAO_FORMULARIO_CONTACTO). O formato exato do corpo em inglês não
        foi confirmado contra um caso real (os filtros do Graph nesta caixa
        não devolveram um exemplo); isto é a tentativa razoável, calcada no
        formato português conhecido, com "Email"/"Message" em vez de
        "E-mail"/"Corpo"."""
        m = msg(
            de="mailer@shopify.com", nome="Loja Exemplo (Shopify)",
            corpo="You received a new message from your online store's "
                  "contact form.\n\nName:\n\nJohn Doe\n\nEmail:\n\n"
                  "john@example.com\n\nMessage:\n\nHi, still waiting on my "
                  "order.\n\nWebsite:\n\n",
        )
        self.assertTrue(desembrulhar_formulario_contacto(m))
        self.assertEqual(m["de"], "john@example.com")
        self.assertIn("still waiting", m["corpo"])
        self.assertNotIn("Website", m["corpo"])


class FormularioDevolucaoFormspree(unittest.TestCase):
    """Submissões do formulário de devolução do site, reencaminhadas pelo
    Formspree como noreply@formspree.io.

    O corpo real (visto ao vivo em produção, 22/08/2026, via Graph) é uma
    lista plana de "campo\\n\\nvalor\\n\\n" por cada campo do formulário --
    já achatada pelo para_texto() do detalhe do email.
    """

    CORPO_REAL = (
        "You've received a new form submission. --\n\n"
        "New form submission on Devolução site\n\n"
        "Someone just submitted a form on www.loja-exemplo.example/. "
        "Here's what they had to say:\n\n"
        "numero_pedido\n#21990\n\n"
        "email\nalexandra.exemplo@cliente.example\n\n"
        "nome\nAlexandra Exemplo\n\n"
        "telefone\n900000002\n\n"
        "produto\nArtigo de exemplo\n\n"
        "motivo_principal\nnao_gostei\n\n"
        "onde_erro\nproduto\n\n"
        "descricao\nO som dos fones ouve-se muito no exterior, os fones não "
        "abafam o som e de um lado ouve-se mais do que no outro.\n\n"
        "detalhe_motivo\nA ligação por Bluetooth faz conflito com outros "
        "dispositivos. Não corresponde à realidade descrita no anúncio.\n\n"
        "foto_1\nimage (1).jpg\n\n"
        "foto_2\nimage (2).jpg\n\n"
    )

    def test_extrai_remetente_real_e_campos(self) -> None:
        m = msg(de="noreply@formspree.io", nome="Formspree", corpo=self.CORPO_REAL)
        self.assertTrue(desembrulhar_formulario_devolucao(m))
        self.assertEqual(m["de"], "alexandra.exemplo@cliente.example")
        self.assertEqual(m["nome"], "Alexandra Exemplo")
        self.assertIn("#21990", m["corpo"])
        self.assertIn("900000002", m["corpo"])
        self.assertIn("não abafam o som", m["corpo"])
        # Os nomes de ficheiro das fotos não interessam ao modelo -- as fotos
        # em si chegam como anexos, apanhados por processar_imagens().
        self.assertNotIn("image (1).jpg", m["corpo"])

    def test_corpo_sem_email_valido_nao_mexe_na_mensagem(self) -> None:
        original = msg(
            de="noreply@formspree.io",
            corpo="New form submission on Devolução site\n\nnome\nAlguém\n\n",
        )
        m = dict(original)
        self.assertFalse(desembrulhar_formulario_devolucao(m))
        self.assertEqual(m, original)


class DesembrulharFormularios(unittest.TestCase):
    """A função partilhada por processar() e pelas ferramentas offline
    (medir_deriva.py, reprocessar.py, eval.py) -- ver Finding L-2: sem ela,
    essas ferramentas descartavam submissões de formulário que a produção
    processa corretamente, porque nunca calculavam os flags que
    triar_cabecalhos() precisa para as exceções de feedback-id/list-unsubscribe.
    """

    def test_email_normal_nao_e_tocado(self) -> None:
        original = msg()
        m = dict(original)
        contacto, devolucao, motivo = desembrulhar_formularios(m)
        self.assertEqual((contacto, devolucao, motivo), (False, False, None))
        self.assertEqual(m, original)

    def test_formulario_de_contacto_reconhecido(self) -> None:
        m = msg(de="mailer@shopify.com", corpo=FormularioContactoShopify.CORPO_REAL)
        contacto, devolucao, motivo = desembrulhar_formularios(m)
        self.assertEqual((contacto, devolucao, motivo), (True, False, None))
        self.assertEqual(m["de"], "patricia.exemplo@cliente.example")

    def test_formulario_de_devolucao_reconhecido(self) -> None:
        # eh_formulario_devolucao() exige também que o assunto bata com o
        # padrão do Formspree -- ao contrário do de contacto, que só olha
        # para o remetente.
        m = msg(
            de="noreply@formspree.io",
            assunto="New submission from Devolução site",
            corpo=FormularioDevolucaoFormspree.CORPO_REAL,
        )
        contacto, devolucao, motivo = desembrulhar_formularios(m)
        self.assertEqual((contacto, devolucao, motivo), (False, True, None))
        self.assertEqual(m["de"], "alexandra.exemplo@cliente.example")

    def test_contacto_com_cara_de_formulario_mas_corpo_nao_bate_certo(self) -> None:
        """Remetente mailer@shopify.com sem o corpo do formulário: descarta,
        e os dois flags voltam a False -- a mensagem nunca chega a
        triar_cabecalhos(), por isso não faz sentido dizer que "veio" de lá."""
        m = msg(de="mailer@shopify.com", corpo="Aviso qualquer da plataforma.")
        self.assertEqual(
            desembrulhar_formularios(m),
            (False, False, "formulario-contacto-nao-reconhecido"),
        )

    def test_devolucao_com_cara_de_formulario_mas_corpo_nao_bate_certo(self) -> None:
        m = msg(
            de="noreply@formspree.io",
            assunto="New submission from Devolução site",
            corpo="New form submission on Devolução site\n\nnome\nAlguém\n\n",
        )
        self.assertEqual(
            desembrulhar_formularios(m),
            (False, False, "formulario-devolucao-nao-reconhecido"),
        )


class _RespostaFalsa:
    def __init__(self, status: int, headers: dict[str, str] | None = None) -> None:
        self.status_code = status
        self.headers = headers or {}


class RetentativaHttp(unittest.TestCase):
    """Graph._pedir() (só GET) e Shopify._procurar() partilham isto -- ver
    Finding M-2. Um 429/5xx é transitório e vale a pena repetir; um 4xx
    permanente (token inválido, pedido mal formado) sai já na primeira, sem
    disfarçar o erro real atrás de tentativas inúteis.
    """

    def setUp(self) -> None:
        # As esperas reais (1s, 2s, ...) tornariam esta classe a mais lenta da
        # suite de longe; o que se testa é a lógica de decisão, não o relógio.
        self._sleep = patch("assistente.time.sleep").start()
        self.addCleanup(patch.stopall)

    def test_sucede_depois_de_um_503(self) -> None:
        respostas = iter([_RespostaFalsa(503), _RespostaFalsa(200)])
        r = _com_retentativa(lambda: next(respostas))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self._sleep.call_count, 1)

    def test_esgota_as_tentativas_e_devolve_o_ultimo_erro(self) -> None:
        chamadas = []

        def pedido() -> _RespostaFalsa:
            chamadas.append(1)
            return _RespostaFalsa(429)

        r = _com_retentativa(pedido, tentativas=3)
        self.assertEqual(r.status_code, 429)
        self.assertEqual(len(chamadas), 3)

    def test_erro_permanente_nao_repete(self) -> None:
        chamadas = []

        def pedido() -> _RespostaFalsa:
            chamadas.append(1)
            return _RespostaFalsa(404)

        r = _com_retentativa(pedido, tentativas=3)
        self.assertEqual(r.status_code, 404)
        self.assertEqual(len(chamadas), 1)
        self._sleep.assert_not_called()

    def test_respeita_retry_after_do_429(self) -> None:
        respostas = iter([_RespostaFalsa(429, {"retry-after": "7"}), _RespostaFalsa(200)])
        r = _com_retentativa(lambda: next(respostas))
        self.assertEqual(r.status_code, 200)
        self._sleep.assert_called_once_with(7.0)


class Blocklist(unittest.TestCase):
    def test_ficheiro_em_falta_devolve_a_base(self) -> None:
        self.assertIn("shopify.com", carregar_blocklist(Path("nao-existe.txt")))

    def test_ficheiro_acrescenta_a_base(self) -> None:
        with TemporaryDirectory() as d:
            p = Path(d) / "b.txt"
            p.write_text("# nota\n@Fornecedor.PT\n\nplataforma.com  # inline\n", encoding="utf-8")
            dominios = carregar_blocklist(p)
        self.assertIn("fornecedor.pt", dominios)
        self.assertIn("plataforma.com", dominios)
        self.assertIn("stripe.com", dominios)


class Texto(unittest.TestCase):
    def test_extrai_paragrafos(self) -> None:
        t = para_texto("<p>Boa tarde</p><p>Quando chega?</p>")
        self.assertIn("Boa tarde", t)
        self.assertIn("Quando chega?", t)

    def test_ignora_script_e_style(self) -> None:
        self.assertEqual(para_texto("<style>p{}</style><p>Olá</p><script>x()</script>"), "Olá")

    def test_descodifica_entidades(self) -> None:
        self.assertEqual(para_texto("<p>caf&eacute;&nbsp;preto</p>"), "café preto")

    def test_texto_simples_passa(self) -> None:
        self.assertEqual(para_texto("Sem etiquetas"), "Sem etiquetas")

    def test_corta_separador_do_outlook(self) -> None:
        corpo = "A minha pergunta.\n\nDe: Loja <apoio@loja.pt>\nEnviada: 5 agosto\n\nAntigo"
        self.assertEqual(cortar_citacao(corpo), "A minha pergunta.")

    def test_corta_mensagem_original(self) -> None:
        self.assertEqual(
            cortar_citacao("Obrigada!\n\n-----Mensagem original-----\nAntigo"), "Obrigada!"
        )

    def test_corta_linha_escreveu(self) -> None:
        corpo = "Ainda não chegou.\n\nEm 5 de agosto, Loja escreveu:\n> antigo"
        self.assertEqual(cortar_citacao(corpo), "Ainda não chegou.")

    def test_corta_citacao_do_gmail(self) -> None:
        """O nome vem primeiro, não "Em"/"On" -- é assim que o Gmail cita.

        Achado num email real de cliente: sem esta regra, a resposta anterior da
        própria loja ficava colada à reclamação nova, e ia parar ao modelo.
        """
        corpo = (
            "Ainda não recebi nada, já passou o prazo.\n\n"
            "Atenciosamente,\nCristina Exemplo\n\n"
            "Loja Exemplo Loja Exemplo <apoio@loja-exemplo.example> escreveu em seg., "
            "10/08/2026 às 19:30 :\n\n"
            "Boa tarde Cristina,\n\nSim, o prazo indicado já foi ultrapassado."
        )
        cortado = cortar_citacao(corpo)
        self.assertIn("Ainda não recebi nada", cortado)
        self.assertNotIn("Boa tarde Cristina", cortado)

    def test_corta_citacao_em_preview_achatado(self) -> None:
        """O bodyPreview do Graph vem numa linha só e sem o <email>.

        Sem isto, uma resposta de quatro palavras trazia colada a mensagem
        inteira que estava a citar, e gastava o orçamento do fio a repetir o
        que já está noutras linhas do histórico.
        """
        preview = (
            "Por mim tudo bem Loja Exemplo Loja Exemplo escreveu em qui., "
            "6/08/2026 às 03:30 : Boa noite, Lamentamos que o problema se mantenha."
        )
        cortado = cortar_citacao(preview)
        self.assertIn("Por mim tudo bem", cortado)
        self.assertNotIn("Lamentamos", cortado)

    def test_nao_corta_escreveu_em_texto_normal(self) -> None:
        # "escreveu em" só marca citação quando vem seguido de data
        texto = "O meu filho escreveu em papel que gostou muito dos fones."
        self.assertEqual(cortar_citacao(texto), texto)

    def test_corta_citacao_achatada_em_ingles(self) -> None:
        cortado = cortar_citacao("Hi, John Smith wrote on Thu, 6/08/2026 at 10:00 : Hello")
        self.assertIn("Hi,", cortado)
        self.assertNotIn("Hello", cortado)

    def test_corta_linhas_citadas_no_fim(self) -> None:
        self.assertEqual(cortar_citacao("Nova\n> antiga\n> antiga"), "Nova")

    def test_nunca_devolve_vazio(self) -> None:
        self.assertTrue(cortar_citacao("-----Mensagem original-----\nSó citação"))


class HtmlDeSaida(unittest.TestCase):
    """O corpo vem do modelo, que leu um email não confiável. É escapado, não filtrado."""

    def test_envolve_paragrafos(self) -> None:
        self.assertEqual(para_html("Olá\n\nAdeus"), "<p>Olá</p><p>Adeus</p>")

    def test_quebra_de_linha_simples(self) -> None:
        self.assertEqual(para_html("Uma\nDuas"), "<p>Uma<br>Duas</p>")

    def test_escapa_html(self) -> None:
        saida = para_html("<script>alert(1)</script>")
        self.assertNotIn("<script>", saida)
        self.assertIn("&lt;script&gt;", saida)

    def test_escapa_e_comercial(self) -> None:
        self.assertEqual(para_html("Portes & taxas"), "<p>Portes &amp; taxas</p>")

    def test_texto_vazio(self) -> None:
        self.assertEqual(para_html("   "), "")


class LixoAposAssinatura(unittest.TestCase):
    """Rede de segurança contra um glitch de geração visto em produção
    (18/08/2026, primeira instalação): o modelo escreveu uma vez a assinatura
    com lixo colado sem espaço, "<assinatura>ascamentoaao_confirmar" em vez de
    só a assinatura.

    A assinatura aqui é a da loja de exemplo. O que o teste fixa é a mecânica
    — última ocorrência, corta o que vier colado — e essa não depende de que
    loja seja."""

    def test_texto_limpo_fica_igual(self) -> None:
        texto = "Com os melhores cumprimentos,\nLoja Exemplo"
        self.assertEqual(sem_lixo_apos_assinatura(texto, "Loja Exemplo"), texto)

    def test_corta_lixo_colado_sem_espaco(self) -> None:
        texto = "Com os melhores cumprimentos,\nLoja Exemploascamentoaao_confirmar"
        self.assertEqual(
            sem_lixo_apos_assinatura(texto, "Loja Exemplo"),
            "Com os melhores cumprimentos,\nLoja Exemplo",
        )

    def test_assinatura_ausente_fica_igual(self) -> None:
        texto = "Com os melhores cumprimentos,\nEquipa"
        self.assertEqual(sem_lixo_apos_assinatura(texto, "Loja Exemplo"), texto)

    def test_usa_a_ultima_ocorrencia(self) -> None:
        texto = ("Loja Exemplo vende artigos.\n\n"
                 "Com os melhores cumprimentos,\nLoja Exemplolixo")
        self.assertTrue(
            sem_lixo_apos_assinatura(texto, "Loja Exemplo").endswith("Loja Exemplo")
        )

    def test_texto_ou_assinatura_vazios(self) -> None:
        self.assertEqual(sem_lixo_apos_assinatura("", "Loja Exemplo"), "")
        self.assertEqual(sem_lixo_apos_assinatura("texto", ""), "texto")


class Saudacao(unittest.TestCase):
    """Regra do lojista, 28/08/2026: "Olá" substitui bom dia/boa tarde/boa
    noite -- confirmado a partir de edições reais em produção."""

    def test_e_sempre_ola(self) -> None:
        self.assertEqual(saudacao(), "Olá")

    def test_nao_depende_da_hora(self) -> None:
        # saudacao() já não aceita argumento nenhum -- não há mais uma hora
        # para variar. Chamar sem argumentos várias vezes dá sempre o mesmo.
        self.assertEqual(saudacao(), saudacao())


class NumeroDeEncomenda(unittest.TestCase):
    def test_no_assunto(self) -> None:
        self.assertEqual(
            extrair_numero_encomenda("Encomenda #21910", "sem número aqui"), "21910"
        )

    def test_no_corpo_com_ordinal(self) -> None:
        self.assertEqual(
            extrair_numero_encomenda("Dúvida", "a minha encomenda n.º 21910 não chegou"),
            "21910",
        )

    def test_palavra_encomenda_sem_hash(self) -> None:
        self.assertEqual(
            extrair_numero_encomenda("Estado", "estado da encomenda 21910, por favor"),
            "21910",
        )

    def test_sem_numero(self) -> None:
        self.assertIsNone(extrair_numero_encomenda("Dúvida", "quero saber sobre o produto"))

    def test_numero_curto_nao_conta(self) -> None:
        # com menos de 4 dígitos é demasiado fácil confundir com outra coisa
        # (código postal, quantidade); mais vale não extrair do que extrair mal
        self.assertIsNone(extrair_numero_encomenda("Dúvida", "tenho 42 anos"))

    def test_dois_numeros_no_assunto(self) -> None:
        """Visto em produção, 22/08/2026: cliente com duas devoluções em curso
        mencionou as duas encomendas no assunto, só a primeira era resolvida."""
        self.assertEqual(
            extrair_numeros_encomenda("Pedido de devolução – Encomendas #21039 e #20852", ""),
            ["21039", "20852"],
        )

    def test_um_numero_so_devolve_lista_de_um(self) -> None:
        self.assertEqual(
            extrair_numeros_encomenda("Encomenda #21910", "sem número aqui"), ["21910"]
        )

    def test_numero_repetido_nao_duplica(self) -> None:
        self.assertEqual(
            extrair_numeros_encomenda("Encomenda #21910", "a encomenda 21910 já chegou?"),
            ["21910"],
        )

    def test_sem_numero_devolve_lista_vazia(self) -> None:
        self.assertEqual(extrair_numeros_encomenda("Dúvida", "sem número nenhum"), [])


class ResumoDeEncomenda(unittest.TestCase):
    def test_inclui_rastreio_quando_existe(self) -> None:
        encomenda = {
            "name": "#21910", "created_at": "2026-08-09T10:00:00Z",
            "financial_status": "paid", "fulfillment_status": "fulfilled",
            "fulfillments": [{"tracking_number": "RR123", "tracking_url": "https://t.pt/RR123"}],
        }
        resumo = resumir_encomenda(encomenda)
        self.assertIn("#21910", resumo)
        self.assertIn("pago", resumo)
        self.assertIn("expedida", resumo)
        self.assertIn("RR123", resumo)

    def test_sem_expedicao_nao_inventa_rastreio(self) -> None:
        encomenda = {
            "name": "#21911", "created_at": "2026-08-10T10:00:00Z",
            "financial_status": "pending", "fulfillment_status": None,
            "fulfillments": [],
        }
        resumo = resumir_encomenda(encomenda)
        self.assertIn("ainda não expedida", resumo)
        self.assertIn("pagamento pendente", resumo)
        self.assertNotIn("rastreio", resumo.lower().split("\n")[-1])

    def test_encomenda_cancelada(self) -> None:
        encomenda = {
            "name": "#21912", "created_at": "2026-08-11T10:00:00Z",
            "cancelled_at": "2026-08-12T10:00:00Z",
            "financial_status": "refunded", "fulfillment_status": None,
            "fulfillments": [],
        }
        resumo = resumir_encomenda(encomenda)
        self.assertIn("Cancelada em", resumo)

    def test_inclui_estado_do_envio_quando_a_shopify_o_devolve(self) -> None:
        """A Shopify já devolve isto no fulfillment; só faltava ler.

        Achado ao auditar o pipeline, 18/08/2026: o código só lia
        tracking_number e tracking_url, e descartava shipment_status e
        tracking_company que já vinham na mesma resposta.
        """
        encomenda = {
            "name": "#21920", "created_at": "2026-08-13T10:00:00Z",
            "financial_status": "paid", "fulfillment_status": "fulfilled",
            "fulfillments": [{
                "tracking_number": "RR456", "tracking_url": "https://t.pt/RR456",
                "tracking_company": "CTT", "shipment_status": "in_transit",
            }],
        }
        resumo = resumir_encomenda(encomenda)
        self.assertIn("CTT", resumo)
        self.assertIn("em trânsito", resumo)

    def test_sem_estado_do_envio_nao_inventa_nada(self) -> None:
        """Nem toda transportadora está reconhecida pela Shopify -- sem o
        campo, o resumo continua só com o que já existia."""
        encomenda = {
            "name": "#21921", "created_at": "2026-08-13T10:00:00Z",
            "financial_status": "paid", "fulfillment_status": "fulfilled",
            "fulfillments": [{"tracking_number": "RR789", "tracking_url": "https://t.pt/RR789"}],
        }
        resumo = resumir_encomenda(encomenda)
        self.assertNotIn("Transportadora", resumo)
        self.assertNotIn("Estado do envio", resumo)


class AnexosDeImagem(unittest.TestCase):
    def _anexo(self, **over: object) -> dict:
        base = {
            "@odata.type": "#microsoft.graph.fileAttachment",
            "id": "AAMk-anexo-1", "name": "foto.jpg", "contentType": "image/jpeg",
            "size": 500_000, "isInline": False,
        }
        base.update(over)
        return base

    def test_imagem_valida_e_selecionada(self) -> None:
        imagens, ignorados = selecionar_anexos_de_imagem([self._anexo()])
        self.assertEqual(len(imagens), 1)
        self.assertEqual(ignorados, [])

    def test_imagem_inline_e_ignorada_em_silencio(self) -> None:
        """O logótipo da assinatura não é prova nenhuma do cliente."""
        imagens, ignorados = selecionar_anexos_de_imagem([self._anexo(isInline=True)])
        self.assertEqual(imagens, [])
        self.assertEqual(ignorados, [], "inline não deve aparecer nem como ignorado")

    def test_tipo_nao_suportado_fica_ignorado(self) -> None:
        anexo = self._anexo(name="fatura.pdf", contentType="application/pdf")
        imagens, ignorados = selecionar_anexos_de_imagem([anexo])
        self.assertEqual(imagens, [])
        self.assertEqual(len(ignorados), 1)

    def test_imagem_grande_demais_fica_ignorada(self) -> None:
        anexo = self._anexo(size=20_000_000)
        imagens, ignorados = selecionar_anexos_de_imagem([anexo])
        self.assertEqual(imagens, [])
        self.assertEqual(len(ignorados), 1)

    def test_item_attachment_nao_e_foto_do_cliente(self) -> None:
        """Um email encaminhado como anexo, não uma fotografia."""
        anexo = self._anexo(**{"@odata.type": "#microsoft.graph.itemAttachment"})
        imagens, ignorados = selecionar_anexos_de_imagem([anexo])
        self.assertEqual(imagens, [])
        self.assertEqual(ignorados, [])

    def test_limite_de_imagens_por_email(self) -> None:
        anexos = [self._anexo(id=f"a{i}", name=f"foto{i}.jpg") for i in range(10)]
        imagens, _ = selecionar_anexos_de_imagem(anexos)
        self.assertEqual(len(imagens), 4)

    def test_nota_vazia_sem_ignorados(self) -> None:
        self.assertEqual(nota_anexos_ignorados([]), "")

    def test_nota_menciona_nome_e_quantidade(self) -> None:
        nota = nota_anexos_ignorados([self._anexo(name="relatorio.pdf")])
        self.assertIn("relatorio.pdf", nota)
        self.assertIn("1", nota)

    def test_video_pede_fotos_em_vez_de_reenviar(self) -> None:
        """Visto em produção, 22/08/2026: pedir para reenviar 'noutro formato'
        engana o cliente -- nenhum formato de vídeo chega a ser visto."""
        nota = nota_anexos_ignorados(
            [self._anexo(name="problema.mov", contentType="video/quicktime")]
        )
        self.assertIn("fotografias ou capturas de ecrã", nota)

    def test_video_instrui_a_nao_pedir_reenvio(self) -> None:
        nota = nota_anexos_ignorados(
            [self._anexo(name="video.mp4", contentType="video/mp4")]
        )
        self.assertIn("não peças para reenviar", nota)

    def test_video_e_outro_ficheiro_tem_as_duas_notas(self) -> None:
        nota = nota_anexos_ignorados([
            self._anexo(name="problema.mov", contentType="video/quicktime"),
            self._anexo(name="fatura.pdf", contentType="application/pdf"),
        ])
        self.assertIn("fotografias ou capturas de ecrã", nota)
        self.assertIn("fatura.pdf", nota)


class ErroDaApi(RuntimeError):
    """Como o APIStatusError do SDK: o fornecedor RESPONDEU com um erro HTTP
    (`status_code`), logo não processou nem faturou o pedido."""

    status_code = 529


class ClienteFalso:
    """Só regista o que decidir() lhe pede, para testar a forma da mensagem
    sem gastar créditos nem depender da rede. O que o modelo decide perante
    uma imagem a sério é testado pelo eval, com as fixtures da loja.

    Aceita um dicionário só (a mesma resposta em toda a chamada -- serve
    quando "acao" nunca é "escalar", e por isso decidir() só chama uma vez) ou
    uma lista (uma resposta por chamada, pela ordem: núcleo primeiro, dossiê
    a seguir se escalar).
    """

    modelo = "claude-sonnet-5"

    def __init__(self, resposta: dict | list[dict], rebenta: bool = False) -> None:
        self.pedidos: list[dict] = []
        self._respostas = resposta if isinstance(resposta, list) else None
        self._resposta_unica = None if isinstance(resposta, list) else resposta
        self._rebenta = rebenta

    def responder(self, **kwargs: object) -> tuple[str, dict]:
        self.pedidos.append(kwargs)
        if self._rebenta:
            raise ErroDaApi("Anthropic 529: sobrecarregado")
        if self._respostas is not None:
            resposta = self._respostas[len(self.pedidos) - 1]
        else:
            resposta = self._resposta_unica
        # Sem números de uso: o dublê não simula tokens, e o decidir() tem de
        # aguentar um adaptador que não os reporte -- o que também acontece
        # com a API a sério quando a resposta vem de uma cache local.
        return json.dumps(resposta), {}


class DecidirComImagens(unittest.TestCase):
    _DECISAO_SIMPLES = {"acao": "saltar", "motivo": "x", "corpo": "", "categoria": "OUTRO"}

    def test_sem_imagens_o_adaptador_nao_recebe_nenhuma(self) -> None:
        cliente = ClienteFalso(self._DECISAO_SIMPLES)
        decidir(cliente, cfg(), "prompt", msg())
        self.assertIsInstance(cliente.pedidos[0]["texto"], str)
        self.assertEqual(cliente.pedidos[0]["imagens"], ())

    def test_com_imagens_as_imagens_chegam_ao_adaptador(self) -> None:
        """O motor entrega as imagens no formato neutro que o anexos.py
        produz. Transformá-las em blocos da API é do adaptador, e é lá que
        essa forma é testada (ver AdaptadorAnthropic)."""
        cliente = ClienteFalso(self._DECISAO_SIMPLES)
        imagens = ({"media_type": "image/png", "data": "dadosbase64"},)
        decidir(cliente, cfg(), "prompt", msg(), imagens=imagens)
        self.assertEqual(cliente.pedidos[0]["imagens"], imagens)

    def test_nota_de_anexos_ignorados_entra_no_pedido(self) -> None:
        cliente = ClienteFalso(self._DECISAO_SIMPLES)
        decidir(cliente, cfg(), "prompt", msg(), nota_anexos="\n\nFicheiro não processado.")
        conteudo = cliente.pedidos[0]["texto"]
        self.assertIn("Ficheiro não processado", conteudo)


class HistoricoDoFio(unittest.TestCase):
    def test_marca_quem_falou(self) -> None:
        saida = resumir_historico(
            [
                {"de": "cliente@cliente.example", "em": "2026-08-13 14:01", "texto": "já tem novidade?"},
                {"de": CAIXA, "em": "2026-08-13 20:00", "texto": "seguem 2 novas unidades"},
            ],
            CAIXA,
        )
        self.assertIn("CLIENTE: já tem novidade?", saida)
        self.assertIn("LOJA: seguem 2 novas unidades", saida)

    def test_remetente_vazio_conta_como_loja(self) -> None:
        saida = resumir_historico(
            [{"de": "", "em": "2026-08-13 20:00", "texto": "resposta da loja"}], CAIXA
        )
        self.assertIn("LOJA:", saida)

    def test_anexo_no_fio_e_assinalado(self) -> None:
        """A 03/09/2026 a loja mandou o código da encomenda num print. O
        cliente respondeu a seguir e o assistente ofereceu-se para "verificar
        internamente" uma coisa enviada uma mensagem antes. A imagem não vai
        para o modelo, mas a existência dela tem de ir."""
        saida = resumir_historico(
            [{"de": CAIXA, "em": "2026-09-03 15:36",
              "texto": "Segue o código da encomenda.", "tem_anexos": True}],
            CAIXA,
        )
        self.assertIn("Segue o código da encomenda.", saida)
        self.assertIn("levava um anexo", saida)

    def test_mensagem_so_com_anexo_nao_desaparece_do_fio(self) -> None:
        """O caso pior: um print sem texto nenhum. Sem a marca, a linha
        desaparecia do histórico e o modelo respondia como se nada tivesse
        sido enviado."""
        saida = resumir_historico(
            [{"de": CAIXA, "em": "2026-09-03 15:36", "texto": "", "tem_anexos": True}],
            CAIXA,
        )
        self.assertIn("LOJA:", saida)
        self.assertIn("levava um anexo", saida)

    def test_mensagem_sem_texto_e_sem_anexo_continua_a_ser_omitida(self) -> None:
        self.assertEqual(
            resumir_historico(
                [{"de": CAIXA, "em": "2026-09-03 15:36", "texto": ""}], CAIXA
            ),
            "",
        )

    def test_nome_distinto_do_exchange_conta_como_loja(self) -> None:
        """Achado num fio real: a resposta da loja aparecia como CLIENTE.

        O Graph devolve por vezes o X.500 do Exchange em vez do SMTP nas
        mensagens enviadas pela própria caixa. Sem isto, o modelo podia
        atribuir ao cliente compromissos que a loja assumiu.
        """
        saida = resumir_historico(
            [{
                "de": "/o=exchangelabs/ou=exchange administrative group/cn=abc",
                "em": "2026-08-12 14:32",
                "texto": "Alô! Amanhã :)",
            }],
            CAIXA,
        )
        self.assertIn("LOJA: Alô! Amanhã", saida)
        self.assertNotIn("CLIENTE", saida)

    def test_colega_do_mesmo_dominio_conta_como_loja(self) -> None:
        saida = resumir_historico(
            [{"de": f"geral@{CAIXA.partition('@')[2]}", "em": "2026-08-13 10:00",
              "texto": "seguimos amanhã"}],
            CAIXA,
        )
        self.assertIn("LOJA:", saida)

    def test_cliente_continua_a_ser_cliente(self) -> None:
        saida = resumir_historico(
            [{"de": "pessoa@cliente.example", "em": "2026-08-13 10:00", "texto": "olá"}], CAIXA
        )
        self.assertIn("CLIENTE:", saida)

    def test_fio_vazio(self) -> None:
        self.assertEqual(resumir_historico([], CAIXA), "")

    def test_ignora_mensagens_sem_texto(self) -> None:
        saida = resumir_historico(
            [
                {"de": "cliente@cliente.example", "em": "2026-08-13 14:01", "texto": "   "},
                {"de": "cliente@cliente.example", "em": "2026-08-13 15:00", "texto": "obrigado"},
            ],
            CAIXA,
        )
        self.assertEqual(len(saida.strip().split("\n")), 1)

    def test_achata_quebras_de_linha(self) -> None:
        saida = resumir_historico(
            [{"de": "c@x.pt", "em": "2026-08-13 14:01", "texto": "olá\n\nboa tarde"}], CAIXA
        )
        self.assertNotIn("\n\n", saida)
        self.assertIn("olá boa tarde", saida)


def encomenda_falsa(**over):
    base = {
        "name": "#21910",
        "email": "cliente@cliente.example",
        "created_at": "2026-08-10T10:00:00Z",
        "financial_status": "paid",
        "fulfillment_status": "fulfilled",
        "fulfillments": [],
        "customer": {"first_name": "Marta", "last_name": "Exemplo", "phone": None},
        "shipping_address": {"zip": "1234-567", "phone": None},
    }
    base.update(over)
    return base


class ResolucaoDeIdentidade(unittest.TestCase):
    """A regra mais cara de violar: nunca mostrar a encomenda de outra pessoa."""

    def test_numero_e_email_da_compra_e_exata(self) -> None:
        s = ShopifyFalsa(por_numero=[encomenda_falsa()])
        r = resolver_encomenda(s, msg(de="cliente@cliente.example"), "", "21910")
        self.assertEqual(r.confianca, "exata")
        self.assertTrue(r.pode_revelar)

    def test_numero_com_email_diferente_sem_indicios_nao_revela(self) -> None:
        # O caso perigoso: o número não é segredo, qualquer um o pode citar.
        s = ShopifyFalsa(por_numero=[encomenda_falsa()])
        r = resolver_encomenda(s, msg(de="outra.pessoa@cliente.example"), "", "21910")
        self.assertEqual(r.confianca, "media")
        self.assertFalse(r.pode_revelar)

    def test_numero_com_email_diferente_mas_nome_completo_bate(self) -> None:
        s = ShopifyFalsa(por_numero=[encomenda_falsa()])
        m = msg(de="marta.p@outro.pt", nome="Marta Exemplo")
        r = resolver_encomenda(s, m, "", "21910")
        self.assertEqual(r.confianca, "alta")
        self.assertTrue(r.pode_revelar)
        self.assertIn("nome_completo_do_remetente", r.razoes)

    def test_primeiro_nome_sozinho_nao_chega(self) -> None:
        s = ShopifyFalsa(por_numero=[encomenda_falsa()])
        m = msg(de="marta@outro.pt", nome="Marta")
        r = resolver_encomenda(s, m, "", "21910")
        self.assertFalse(r.pode_revelar)

    def test_codigo_postal_no_texto_conta_como_indicio(self) -> None:
        s = ShopifyFalsa(por_numero=[encomenda_falsa()])
        m = msg(de="outro@cliente.example", nome="X", corpo="moro no 1234-567, é essa")
        r = resolver_encomenda(s, m, "", "21910")
        self.assertEqual(r.confianca, "alta")
        self.assertIn("codigo_postal_no_texto", r.razoes)

    def test_telefone_no_texto_conta_como_indicio(self) -> None:
        enc = encomenda_falsa(customer={"first_name": "A", "last_name": "B",
                                        "phone": "+351 912345678"})
        s = ShopifyFalsa(por_numero=[enc])
        m = msg(de="outro@cliente.example", nome="X", corpo="o meu contacto e 912345678")
        r = resolver_encomenda(s, m, "", "21910")
        self.assertEqual(r.confianca, "alta")

    def test_varios_candidatos_nunca_escolhe(self) -> None:
        s = ShopifyFalsa(por_numero=[encomenda_falsa(), encomenda_falsa(name="#21911")])
        r = resolver_encomenda(s, msg(de="cliente@cliente.example"), "", "21910")
        self.assertIsNone(r.encomenda)
        self.assertFalse(r.pode_revelar)
        self.assertIn("varios_candidatos", r.razoes)

    def test_varios_candidatos_com_email_a_bater_leva_opcoes(self) -> None:
        """O email do remetente confirma que são todas dele -- diferente do
        caso sem nenhum email a bater, aqui há uma lista segura (número +
        data) para o cliente escolher, em vez do silêncio total."""
        s = ShopifyFalsa(por_numero=[
            encomenda_falsa(name="#21910", created_at="2026-08-10T10:00:00Z"),
            encomenda_falsa(name="#21910", created_at="2026-08-20T10:00:00Z"),
        ])
        r = resolver_encomenda(s, msg(de="cliente@cliente.example"), "", "21910")
        self.assertFalse(r.pode_revelar)
        self.assertEqual(r.opcoes, (("#21910", "2026-08-10"), ("#21910", "2026-08-20")))

    def test_varios_candidatos_sem_email_a_bater_nao_leva_opcoes(self) -> None:
        s = ShopifyFalsa(por_numero=[
            encomenda_falsa(name="#21910", email="a@a.pt"),
            encomenda_falsa(name="#21910", email="b@b.pt"),
        ])
        r = resolver_encomenda(s, msg(de="curioso@cliente.example"), "", "21910")
        self.assertFalse(r.pode_revelar)
        self.assertEqual(r.opcoes, ())

    def test_sem_numero_mas_email_com_uma_encomenda(self) -> None:
        # Capacidade nova: antes disto, sem número nunca se procurava.
        s = ShopifyFalsa(por_email=[encomenda_falsa()])
        r = resolver_encomenda(s, msg(de="cliente@cliente.example"), "", None)
        self.assertEqual(r.confianca, "alta")
        self.assertTrue(r.pode_revelar)

    def test_sem_numero_e_email_com_varias_encomendas_escala(self) -> None:
        s = ShopifyFalsa(por_email=[encomenda_falsa(), encomenda_falsa(name="#22000")])
        r = resolver_encomenda(s, msg(de="cliente@cliente.example"), "", None)
        self.assertIsNone(r.encomenda)
        self.assertFalse(r.pode_revelar)
        # O email já é a prova de identidade (é o que revela quando há só uma
        # correspondência) -- ter mais do que uma leva às opções, não ao
        # silêncio total do "media" ou do número sem email a bater.
        self.assertEqual(r.opcoes, (("#21910", "2026-08-10"), ("#22000", "2026-08-10")))

    def test_sem_numero_e_email_desconhecido(self) -> None:
        s = ShopifyFalsa()
        r = resolver_encomenda(s, msg(de="ninguem@cliente.example"), "", None)
        self.assertIsNone(r.encomenda)
        self.assertEqual(r.confianca, "nenhuma")

    def test_numero_sem_correspondencia(self) -> None:
        s = ShopifyFalsa(por_numero=[])
        r = resolver_encomenda(s, msg(de="cliente@cliente.example"), "", "99999")
        self.assertIsNone(r.encomenda)
        self.assertIn("numero_sem_correspondencia", r.razoes)

    def test_contact_email_tambem_conta_como_exato(self) -> None:
        enc = encomenda_falsa(email="", contact_email="cliente@cliente.example")
        s = ShopifyFalsa(por_numero=[enc])
        r = resolver_encomenda(s, msg(de="cliente@cliente.example"), "", "21910")
        self.assertEqual(r.confianca, "exata")

    def test_numero_vindo_do_historico_do_fio(self) -> None:
        s = ShopifyFalsa(por_numero=[encomenda_falsa()])
        m = msg(de="cliente@cliente.example", corpo="e quando envia?")
        r = resolver_encomenda(s, m, "[LOJA] sobre a encomenda 21910", "21910")
        self.assertTrue(r.pode_revelar)


class EmailsIguais(unittest.TestCase):
    def test_ignora_maiusculas_e_espacos(self) -> None:
        self.assertTrue(emails_iguais(" Cliente@cliente.example ", "cliente@cliente.example"))

    def test_vazio_nunca_e_igual(self) -> None:
        self.assertFalse(emails_iguais("", ""))
        self.assertFalse(emails_iguais(None, "a@b.pt"))


class Taxonomia(unittest.TestCase):
    def test_categorias_sao_unicas_e_maiusculas(self) -> None:
        self.assertEqual(len(CATEGORIAS), len(set(CATEGORIAS)))
        for c in CATEGORIAS:
            self.assertEqual(c, c.upper())

    def test_outro_existe_como_escape(self) -> None:
        self.assertIn("OUTRO", CATEGORIAS)


class Registo(unittest.TestCase):
    def setUp(self) -> None:
        pasta = TemporaryDirectory()
        # LIFO: a ligação fecha antes de o Windows tentar apagar o ficheiro.
        self.addCleanup(pasta.cleanup)
        self.con = abrir_db(Path(pasta.name) / "t.db")
        self.addCleanup(self.con.close)

    def test_cursor_comeca_vazio(self) -> None:
        self.assertEqual(cursor_atual(self.con), "")

    def test_registar_e_reler(self) -> None:
        m = msg()
        self.assertFalse(ja_processado(self.con, m["message_id"]))
        registar(self.con, m, "rascunhar", "sabia responder", "Boa tarde,")
        self.assertTrue(ja_processado(self.con, m["message_id"]))
        self.assertEqual(cursor_atual(self.con), "2026-08-06T10:00:00Z")

    def test_a_chave_e_o_message_id_nao_o_id_do_graph(self) -> None:
        """O id do Graph muda quando alguém arruma o email; o Message-ID não."""
        registar(self.con, msg(), "saltar", "newsletter", "")
        movido = msg(id="AAMk-arquivo")
        self.assertNotEqual(movido["id"], msg()["id"])
        self.assertTrue(ja_processado(self.con, movido["message_id"]))

    def test_mensagem_diferente_nao_se_confunde(self) -> None:
        registar(self.con, msg(), "saltar", "newsletter", "")
        self.assertFalse(ja_processado(self.con, "<outro@mail.com>"))

    def test_cursor_nunca_anda_para_tras(self) -> None:
        registar(self.con, msg(recebido="2026-08-06T12:00:00Z"), "saltar", "x", "")
        registar(
            self.con,
            msg(message_id="<b@x>", recebido="2026-08-06T09:00:00Z"),
            "saltar", "x", "",
        )
        self.assertEqual(cursor_atual(self.con), "2026-08-06T12:00:00Z")

    def test_guarda_o_corpo_para_medir_deriva(self) -> None:
        registar(self.con, msg(), "rascunhar", "ok", "Boa tarde, as entregas...")
        linha = self.con.execute("SELECT acao, corpo FROM processados").fetchone()
        self.assertEqual(linha[0], "rascunhar")
        self.assertIn("entregas", linha[1])


class CursorSeguro(unittest.TestCase):
    """Uma falha a meio do lote não pode deixar o cursor à frente dela.

    O registar() de uma mensagem posterior empurrava o cursor para diante da
    que falhou, e a passagem seguinte -- que só pede o que veio depois do
    cursor -- nunca mais a via: sem rascunho, sem categoria e sem registo.
    """

    INICIAL = "2026-08-06T08:00:00Z"

    def test_sem_falhas_avanca_ate_a_ultima(self) -> None:
        seguro = cursor_seguro(self.INICIAL, [
            ("2026-08-06T10:00:00Z", "rascunhado"),
            ("2026-08-06T10:01:00Z", "escalado"),
            ("2026-08-06T10:02:00Z", "saltado"),
        ])
        self.assertEqual(seguro, "2026-08-06T10:02:00Z")

    def test_falha_a_meio_para_antes_dela(self) -> None:
        """O caso que perdia o email: falha às 10:01, sucesso às 10:02."""
        seguro = cursor_seguro(self.INICIAL, [
            ("2026-08-06T10:00:00Z", "rascunhado"),
            ("2026-08-06T10:01:00Z", "falhado"),
            ("2026-08-06T10:02:00Z", "escalado"),
        ])
        # Tem de ficar ANTES das 10:01, para essa voltar a aparecer.
        self.assertEqual(seguro, "2026-08-06T10:00:00Z")
        self.assertLess(seguro, "2026-08-06T10:01:00Z")

    def test_falha_na_primeira_nao_avanca_nada(self) -> None:
        seguro = cursor_seguro(self.INICIAL, [
            ("2026-08-06T10:00:00Z", "falhado"),
            ("2026-08-06T10:01:00Z", "rascunhado"),
        ])
        self.assertEqual(seguro, self.INICIAL)

    def test_duas_falhas_para_na_mais_antiga(self) -> None:
        seguro = cursor_seguro(self.INICIAL, [
            ("2026-08-06T10:00:00Z", "escalado"),
            ("2026-08-06T10:01:00Z", "falhado"),
            ("2026-08-06T10:02:00Z", "falhado"),
        ])
        self.assertEqual(seguro, "2026-08-06T10:00:00Z")

    def test_repetido_conta_como_tratado(self) -> None:
        """Já está no registo; passar à frente dele não perde nada."""
        seguro = cursor_seguro(self.INICIAL, [
            ("2026-08-06T10:00:00Z", "repetido"),
            ("2026-08-06T10:01:00Z", "rascunhado"),
        ])
        self.assertEqual(seguro, "2026-08-06T10:01:00Z")

    def test_lote_vazio_deixa_o_cursor_quieto(self) -> None:
        self.assertEqual(cursor_seguro(self.INICIAL, []), self.INICIAL)

    def test_nunca_recua_para_antes_do_cursor_inicial(self) -> None:
        """Defesa contra ordem inesperada do Graph: uma mensagem mais antiga
        que o cursor não o pode puxar para trás."""
        seguro = cursor_seguro(self.INICIAL, [
            ("2026-08-06T07:00:00Z", "saltado"),
            ("2026-08-06T09:00:00Z", "rascunhado"),
        ])
        self.assertEqual(seguro, "2026-08-06T09:00:00Z")


# O CorreioFalso vive em correio/falso.py: é parte do que o template
# entrega, não um pormenor destes testes. O nome antigo fica como alias
# para as ~40 utilizações abaixo não mudarem.
GraphFalso = CorreioFalso


class VerificarRestricaoDiaria(unittest.TestCase):
    """P0-2: a única defesa automática contra a política de acesso do
    Exchange ser removida. Ver Finding P0-2 em docs/case-study/tripat3s/07-roadmap/improvements.md.
    """

    def setUp(self) -> None:
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.con = abrir_db(Path(pasta.name) / "t.db")
        self.addCleanup(self.con.close)

    def test_sem_outra_caixa_configurada_nao_faz_nada(self) -> None:
        c = cfg(outra_caixa_verificacao="")
        g = GraphFalso(AcessoNegado(403, "negado"))
        verificar_restricao_diaria(self.con, c, g)
        self.assertEqual(len(g.chamadas), 0)

    def test_403_confirma_a_restricao_e_grava_a_data(self) -> None:
        c = cfg(outra_caixa_verificacao="colega@empresa.example")
        g = GraphFalso(AcessoNegado(403, "negado"))
        verificar_restricao_diaria(self.con, c, g)
        self.assertEqual(len(g.chamadas), 1)
        self.assertEqual(ler_meta(self.con, "ultima-verificacao-seguranca"), agora()[:10])

    def test_404_nao_prova_nada_mas_nao_repete_no_mesmo_dia(self) -> None:
        c = cfg(outra_caixa_verificacao="pessoa-que-ja-saiu@empresa.example")
        g = GraphFalso(MensagemNaoEncontrada(404, "não encontrado"))
        verificar_restricao_diaria(self.con, c, g)
        self.assertEqual(ler_meta(self.con, "ultima-verificacao-seguranca"), agora()[:10])

    def test_erro_diferente_nao_grava_data_tenta_outra_vez_depois(self) -> None:
        c = cfg(outra_caixa_verificacao="colega@empresa.example")
        g = GraphFalso(RuntimeError("Graph 500: falha do servidor"))
        verificar_restricao_diaria(self.con, c, g)
        self.assertEqual(ler_meta(self.con, "ultima-verificacao-seguranca"), "")

    def test_ja_verificado_hoje_nao_chama_o_graph_outra_vez(self) -> None:
        c = cfg(outra_caixa_verificacao="colega@empresa.example")
        gravar_meta(self.con, "ultima-verificacao-seguranca", agora()[:10])
        g = GraphFalso(AcessoNegado(403, "negado"))
        verificar_restricao_diaria(self.con, c, g)
        self.assertEqual(len(g.chamadas), 0)

    def test_sucesso_a_ler_a_outra_caixa_e_um_alarme_de_seguranca(self) -> None:
        """O cenário que a verificação existe para apanhar: a política de
        acesso deixou de restringir, e a aplicação leu uma caixa que não é a
        sua."""
        c = cfg(outra_caixa_verificacao="colega@empresa.example")
        g = GraphFalso(None)
        with self.assertRaises(SystemExit) as ctx:
            verificar_restricao_diaria(self.con, c, g)
        self.assertIn("ALERTA DE SEGURANÇA", str(ctx.exception))
        # De propósito, não fica gravado como "verificado" -- não seria
        # verdade, e mascararia o alarme se alguém corrigir a política e a
        # passagem seguinte relançar a verificação no mesmo dia.
        self.assertEqual(ler_meta(self.con, "ultima-verificacao-seguranca"), "")


class RegistoDeCompromissos(unittest.TestCase):
    """Sobrevive fora da janela do fio: é o problema real que resolve."""

    def setUp(self) -> None:
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.con = abrir_db(Path(pasta.name) / "t.db")
        self.addCleanup(self.con.close)

    def test_sem_compromissos_devolve_vazio(self) -> None:
        self.assertEqual(compromissos_do_fio(self.con, "conv-1"), [])
        self.assertEqual(resumir_compromissos([]), "")

    def test_grava_e_relê(self) -> None:
        gravar_compromisso(self.con, "conv-1", "substituicao",
                           "enviar novo par de fones", "pendente", "")
        compromissos = compromissos_do_fio(self.con, "conv-1")
        self.assertEqual(len(compromissos), 1)
        self.assertEqual(compromissos[0]["tipo"], "substituicao")
        self.assertIn("enviar novo par", compromissos[0]["descricao"])

    def test_sem_data_nunca_inventa_uma(self) -> None:
        gravar_compromisso(self.con, "conv-1", "envio", "vai seguir", "pendente", "")
        c = compromissos_do_fio(self.con, "conv-1")[0]
        self.assertEqual(c["data"], "")
        self.assertIn("sem data confirmada", resumir_compromissos([c]))

    def test_atualizar_o_mesmo_tipo_substitui_nao_duplica(self) -> None:
        gravar_compromisso(self.con, "conv-1", "reembolso", "a processar",
                           "pendente", "")
        gravar_compromisso(self.con, "conv-1", "reembolso", "já emitido",
                           "concluido", "")
        compromissos = self.con.execute(
            "SELECT COUNT(*) FROM compromissos WHERE conversation_id='conv-1'"
        ).fetchone()[0]
        self.assertEqual(compromissos, 1)

    def test_concluido_nao_aparece_como_pendente(self) -> None:
        # compromissos_do_fio só devolve pendentes: um caso fechado não deve
        # continuar a aparecer como algo por cumprir.
        gravar_compromisso(self.con, "conv-1", "reembolso", "feito",
                           "concluido", "")
        self.assertEqual(compromissos_do_fio(self.con, "conv-1"), [])

    def test_conversas_diferentes_nao_se_misturam(self) -> None:
        gravar_compromisso(self.con, "conv-1", "envio", "A", "pendente", "")
        gravar_compromisso(self.con, "conv-2", "envio", "B", "pendente", "")
        self.assertEqual(len(compromissos_do_fio(self.con, "conv-1")), 1)
        self.assertEqual(compromissos_do_fio(self.con, "conv-1")[0]["descricao"], "A")

    def test_tipo_nenhum_nunca_se_grava(self) -> None:
        gravar_compromisso(self.con, "conv-1", "nenhum", "x", "pendente", "")
        self.assertEqual(compromissos_do_fio(self.con, "conv-1"), [])

    def test_conversation_id_vazio_nao_grava(self) -> None:
        gravar_compromisso(self.con, "", "envio", "x", "pendente", "")
        n = self.con.execute("SELECT COUNT(*) FROM compromissos").fetchone()[0]
        self.assertEqual(n, 0)

    def test_data_confirmada_aparece_no_resumo(self) -> None:
        gravar_compromisso(self.con, "conv-1", "envio", "duas unidades novas",
                           "pendente", "2026-08-20")
        resumo = resumir_compromissos(compromissos_do_fio(self.con, "conv-1"))
        self.assertIn("2026-08-20", resumo)


class Anonimizacao(unittest.TestCase):
    """A anonimização do exportar.py.

    Se isto se partir, vazam dados de clientes para um ficheiro — e em silêncio,
    porque ninguém relê 200 emails à procura de um telefone que escapou.
    """

    def test_email_mantem_o_dominio(self) -> None:
        """O domínio é o que a triagem lê; sem ele os casos não testam nada."""
        self.assertEqual(
            anonimizar("escreve para ana.silva@cliente.example"),
            "escreve para <email>@cliente.example",
        )

    def test_telemovel(self) -> None:
        self.assertEqual(anonimizar("liga 912345678"), "liga <TELEFONE>")

    def test_fixo_com_espacos(self) -> None:
        """O formato em que as pessoas realmente escrevem números."""
        self.assertEqual(anonimizar("liga 21 234 5678"), "liga <TELEFONE>")

    def test_telefone_com_indicativo_e_separadores(self) -> None:
        for numero in ("+351 912 345 678", "96.123.4567", "213-456-789"):
            with self.subTest(numero=numero):
                self.assertNotIn("4", anonimizar(f"contacto {numero}"))

    def test_iban(self) -> None:
        self.assertEqual(
            anonimizar("IBAN PT50 0002 0123 1234 5678 9015 4"), "IBAN <IBAN>"
        )

    def test_codigo_postal(self) -> None:
        self.assertIn("<COD-POSTAL>", anonimizar("morada 1234-567 Ramada"))

    def test_numero_de_encomenda(self) -> None:
        self.assertEqual(
            anonimizar("a encomenda 1029384 não chegou"),
            "a encomenda <NUMERO> não chegou",
        )

    def test_nome_do_remetente_na_assinatura(self) -> None:
        limpo = anonimizar("Cumprimentos,\nAna Silva", "Ana Silva")
        self.assertNotIn("Ana", limpo)
        self.assertNotIn("Silva", limpo)

    def test_nao_troca_iniciais_curtas(self) -> None:
        """Partes com menos de 3 letras trocariam palavras por todo o lado."""
        self.assertIn("de", anonimizar("a encomenda de teste", "Ana de Sá"))

    def test_numeros_inofensivos_ficam(self) -> None:
        texto = "São 3 artigos, 25 euros, chegou dia 12"
        self.assertEqual(anonimizar(texto), texto)

    def test_nenhuma_sequencia_de_nove_digitos_sobrevive(self) -> None:
        """Rede de segurança: qualquer coisa com forma de telefone ou NIF."""
        for texto in (
            "liga 912345678", "liga 21 234 5678", "NIF 123456789",
            "+351 912 345 678", "96.123.4567",
        ):
            with self.subTest(texto=texto):
                self.assertIsNone(
                    re.search(r"(?:\d[\s.-]?){8}\d", anonimizar(texto)),
                    f"vazou um número em {texto!r}",
                )


class EnderecoAnonimizado(unittest.TestCase):
    def test_pessoa_e_tapada(self) -> None:
        self.assertEqual(anonimizar_endereco("ana.silva@cliente.example"), "<pessoa>@cliente.example")

    def test_generico_fica_intacto(self) -> None:
        """`noreply@` é categoria, não identidade: tapá-lo apagava o caso."""
        for endereco in ("noreply@shopify.com", "info@fornecedor.pt",
                         "newsletter@revista.pt"):
            with self.subTest(endereco=endereco):
                self.assertEqual(anonimizar_endereco(endereco), endereco)

    def test_endereco_sem_dominio(self) -> None:
        self.assertEqual(anonimizar_endereco("invalido"), "<endereco>")


class Palpite(unittest.TestCase):
    def test_estado_de_encomenda(self) -> None:
        for corpo in (
            "onde está a minha encomenda?",
            "ainda não chegou nada",
            "qual é o código de seguimento?",
        ):
            with self.subTest(corpo=corpo):
                self.assertEqual(palpitar("", corpo), "estado-encomenda")

    def test_devolucao(self) -> None:
        self.assertEqual(palpitar("", "quero devolver os fones"), "devolucao-garantia")

    def test_outro(self) -> None:
        self.assertEqual(palpitar("", "obrigado pelo bom serviço"), "outro")


class Processar(unittest.TestCase):
    """O caminho completo de um email -- Finding H-2. Concentra o maior
    número de ramos do sistema (10 pontos de retorno) e, até aqui, não tinha
    um único teste: nem test_assistente.py a importava, nem o eval.py a
    exercita (chama decidir() diretamente, com dados_encomenda já pronto).

    Os dublês (GraphFalso, ShopifyFalsa, ClienteFalso) já existiam para
    testar peças isoladas -- aqui ligam-se as três ao mesmo tempo, tal como
    processar() as usa a sério.
    """

    _SALTAR = {"acao": "saltar", "motivo": "não é cliente", "corpo": "", "categoria": "OUTRO"}
    _RASCUNHAR = {
        "acao": "rascunhar", "motivo": "sabia responder",
        "corpo": "Boa tarde,\n\nAs entregas demoram 24 a 48 horas.\n\nCom os melhores cumprimentos,\nA Loja",
        "categoria": "OUTRO",
    }
    _RASCUNHAR_PARCIAL = {**_RASCUNHAR, "por_responder": "pediu também um desconto por fidelidade"}
    _RASCUNHAR_CORPO_VAZIO = {"acao": "rascunhar", "motivo": "x", "corpo": "   ",
                              "categoria": "JULGAMENTO_HUMANO"}
    # Escalar traz a resposta de retenção no próprio "corpo": desde que o
    # dossiê foi removido, é uma chamada só e é este o texto que vira rascunho.
    _ESCALAR = {
        "acao": "escalar", "motivo": "pede cancelamento",
        "corpo": "Boa tarde,\n\nVamos verificar se conseguimos cancelar.",
        "categoria": "ACAO_SOBRE_ENCOMENDA",
    }
    # Sem nada seguro a dizer: o corpo fica vazio e não se cria rascunho.
    _ESCALAR_SEM_RESPOSTA = {
        "acao": "escalar", "motivo": "não está na base", "corpo": "",
        "categoria": "LACUNA_DE_CONHECIMENTO",
        "lacuna_tema": "prazo Madeira", "lacuna_em_falta": "se é diferente do continente",
    }
    _ESCALAR_URGENTE = {**_ESCALAR, "urgencia": "sim", "categoria": "JULGAMENTO_HUMANO"}

    def setUp(self) -> None:
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.con = abrir_db(Path(pasta.name) / "t.db")
        self.addCleanup(self.con.close)
        self.bloqueados = BLOQUEADOS

    def _correr(self, m, c, cliente, graph=None, shopify=None):
        graph = graph if graph is not None else GraphFalso()
        shopify = shopify if shopify is not None else ShopifyFalsa()
        return processar(m, c, graph, shopify, self.con, cliente, "prompt", self.bloqueados), graph, shopify

    def _linha(self, message_id: str) -> dict:
        cols = ("message_id", "acao", "motivo", "corpo", "categoria",
                "por_responder", "lacuna_tema", "rascunho_id", "urgencia")
        linha = self.con.execute(
            f"SELECT {', '.join(cols)} FROM processados WHERE message_id = ?", (message_id,)
        ).fetchone()
        return dict(zip(cols, linha)) if linha else {}

    # --- Antes de chegar ao modelo -------------------------------------

    def test_repetido_nao_toca_em_nada(self) -> None:
        m = msg()
        registar(self.con, m, "saltar", "já visto", "")
        resultado, graph, shopify = self._correr(m, cfg(), ClienteFalso(self._SALTAR))
        self.assertEqual(resultado, "repetido")
        self.assertEqual(graph.chamadas, [])
        self.assertEqual(shopify.chamadas, [])

    def test_saltado_pela_triagem_nunca_chega_ao_detalhe(self) -> None:
        m = msg(de="newsletter@algumaloja.com")
        resultado, graph, _ = self._correr(m, cfg(), ClienteFalso(self._SALTAR))
        self.assertEqual(resultado, "saltado")
        self.assertEqual(graph.chamadas, [])  # nunca chegou a pedir detalhe()
        self.assertEqual(self._linha(m["message_id"])["motivo"], "remetente-automatico:newsletter")

    def test_mensagem_apagada_a_meio_e_saltada_sem_derrubar(self) -> None:
        """O bug de produção de 26/08/2026 (ver Finding C-1 / cursor_seguro):
        o Graph devolve 404 ao pedir o detalhe porque a mensagem já não está
        lá. Salta-se só esta, sem propagar a exceção."""
        m = msg()
        graph = GraphFalso(detalhe=MensagemNaoEncontrada(404, "ErrorItemNotFound"))
        resultado, _, _ = self._correr(m, cfg(), ClienteFalso(self._SALTAR), graph=graph)
        self.assertEqual(resultado, "saltado")
        self.assertEqual(self._linha(m["message_id"])["motivo"],
                          "mensagem-desapareceu-antes-do-detalhe")

    def test_erro_no_detalhe_que_nao_e_404_propaga(self) -> None:
        """Só o 404 tem tratamento especial. Um 500 (ou qualquer outro) tem
        de continuar a propagar -- é um erro genuíno, não "a mensagem já não
        está lá"."""
        m = msg()
        graph = GraphFalso(detalhe=RuntimeError("Graph 500: falha do servidor"))
        with self.assertRaises(RuntimeError):
            self._correr(m, cfg(), ClienteFalso(self._SALTAR), graph=graph)

    def test_formulario_de_contacto_nao_reconhecido_e_saltado(self) -> None:
        m = msg(
            de="mailer@shopify.com", nome="Loja Exemplo (Shopify)",
            assunto="Nova mensagem de cliente da loja",
            corpo="Aviso qualquer da plataforma, não é o formulário.",
        )
        resultado, _, _ = self._correr(m, cfg(), ClienteFalso(self._SALTAR))
        self.assertEqual(resultado, "saltado")
        self.assertEqual(self._linha(m["message_id"])["motivo"],
                          "formulario-contacto-nao-reconhecido")

    def test_saltado_pelos_cabecalhos_depois_do_detalhe(self) -> None:
        """Diferente da triagem inicial: só se decide depois de ir buscar o
        detalhe (cabeçalhos não vêm na listagem)."""
        m = msg(cabecalhos=[("Precedence", "bulk")])
        resultado, graph, _ = self._correr(m, cfg(), ClienteFalso(self._SALTAR))
        self.assertEqual(resultado, "saltado")
        self.assertEqual(len(graph.chamadas), 1)  # chegou a pedir detalhe()
        self.assertEqual(self._linha(m["message_id"])["motivo"], "precedence-massa")

    # --- Anexos e histórico: falhas isoladas não impedem a decisão ------

    def test_erro_a_ir_buscar_anexos_nao_impede_a_decisao(self) -> None:
        m = msg(tem_anexos=True)
        graph = GraphFalso(anexos=RuntimeError("Graph 500"))
        resultado, _, _ = self._correr(m, cfg(), ClienteFalso(self._SALTAR), graph=graph)
        self.assertEqual(resultado, "saltado")  # decidiu na mesma, sem imagem nenhuma

    def test_anexo_de_imagem_valido_chega_ao_pedido_do_modelo(self) -> None:
        m = msg(tem_anexos=True)
        graph = GraphFalso(
            anexos=[{
                "id": "a1", "contentType": "image/png", "size": 100,
                "@odata.type": "#microsoft.graph.fileAttachment", "isInline": False,
            }],
            conteudo_anexo=b"bytes-da-imagem",
        )
        cliente = ClienteFalso(self._SALTAR)
        self._correr(m, cfg(), cliente, graph=graph)
        imagens = cliente.pedidos[0]["imagens"]
        self.assertEqual(len(imagens), 1)
        self.assertEqual(imagens[0]["media_type"], "image/png")

    def test_erro_a_ir_buscar_historico_nao_impede_a_decisao(self) -> None:
        m = msg(conversation_id="conv-1")
        graph = GraphFalso(historico=RuntimeError("Graph 500"))
        resultado, _, _ = self._correr(m, cfg(), ClienteFalso(self._SALTAR), graph=graph)
        self.assertEqual(resultado, "saltado")

    def test_historico_do_fio_chega_ao_pedido_do_modelo(self) -> None:
        m = msg(conversation_id="conv-1")
        graph = GraphFalso(historico=[
            {"de": "cliente@cliente.example", "em": "2026-08-01 10:00", "texto": "sabe quando envia?"},
        ])
        cliente = ClienteFalso(self._SALTAR)
        self._correr(m, cfg(), cliente, graph=graph)
        self.assertIn("sabe quando envia?", cliente.pedidos[0]["texto"])

    def test_compromisso_registado_chega_ao_pedido_do_modelo(self) -> None:
        gravar_compromisso(self.con, "conv-1", "reembolso", "39,90€ prometidos", "pendente", "")
        m = msg(conversation_id="conv-1")
        cliente = ClienteFalso(self._SALTAR)
        self._correr(m, cfg(registo_compromissos=True), cliente)
        self.assertIn("39,90€ prometidos", cliente.pedidos[0]["texto"])

    # --- Identidade e dados da encomenda ---------------------------------

    def test_modo_compatibilidade_encontra_por_numero_mais_email(self) -> None:
        m = msg(corpo="Boa tarde, a encomenda 21910 ainda não chegou.")
        shopify = ShopifyFalsa(por_numero=[encomenda_falsa(name="#21910", email="cliente@cliente.example")])
        cliente = ClienteFalso(self._SALTAR)
        self._correr(m, cfg(resolver_identidade=False), cliente, shopify=shopify)
        self.assertIn("#21910", cliente.pedidos[0]["texto"])

    def test_resolucao_por_niveis_dados_chegam_ao_pedido(self) -> None:
        m = msg(corpo="Boa tarde, a encomenda 21910 ainda não chegou.")
        shopify = ShopifyFalsa(por_numero=[encomenda_falsa(name="#21910", email="cliente@cliente.example")])
        cliente = ClienteFalso(self._SALTAR)
        self._correr(m, cfg(resolver_identidade=True), cliente, shopify=shopify)
        conteudo = cliente.pedidos[0]["texto"]
        self.assertIn("#21910", conteudo)
        self.assertIn("Dados da encomenda", conteudo)

    def test_erro_na_shopify_nao_impede_a_decisao(self) -> None:
        m = msg(corpo="Encomenda 21910, ainda não chegou.")
        shopify = ShopifyFalsa(rebenta=True)
        resultado, _, _ = self._correr(m, cfg(), ClienteFalso(self._SALTAR), shopify=shopify)
        self.assertEqual(resultado, "saltado")  # decidiu na mesma, sem dados

    def test_confianca_media_avisa_sem_revelar_dados(self) -> None:
        """Existe encomenda com o número, mas o email não bate certo e não há
        outro indício -- não se revela nada, só se avisa."""
        m = msg(de="curioso@cliente.example", corpo="Encomenda 21910, qual o estado?")
        shopify = ShopifyFalsa(por_numero=[encomenda_falsa(name="#21910", email="dona@cliente.example")])
        cliente = ClienteFalso(self._SALTAR)
        self._correr(m, cfg(), cliente, shopify=shopify)
        conteudo = cliente.pedidos[0]["texto"]
        self.assertIn("não foi possível confirmar", conteudo)
        self.assertIn("IDENTIDADE_NAO_VERIFICADA", conteudo)
        self.assertNotIn("2026-08-10", conteudo)  # created_at da encomenda_falsa -- não vaza

    def test_numero_sem_correspondencia_avisa_dados_em_falta(self) -> None:
        m = msg(corpo="Encomenda 30402, ainda não chegou.")
        cliente = ClienteFalso(self._SALTAR)
        self._correr(m, cfg(), cliente, shopify=ShopifyFalsa(por_numero=[]))
        conteudo = cliente.pedidos[0]["texto"]
        self.assertIn("DADOS_ENCOMENDA_EM_FALTA", conteudo)

    def test_varias_encomendas_do_mesmo_email_pede_para_especificar_sem_escalar(self) -> None:
        """Diferente de 'media' ou de um número sem correspondência: aqui o
        email de quem escreveu bate com as duas encomendas -- a identidade
        já está provada, só falta saber qual delas. Não é suposto forçar
        IDENTIDADE_NAO_VERIFICADA nem esconder o número e a data, que já não
        são segredo (ver Correspondencia.opcoes)."""
        m = msg(de="cliente@cliente.example", corpo="Encomenda 21910, qual o estado?")
        shopify = ShopifyFalsa(por_numero=[
            encomenda_falsa(name="#21910", email="cliente@cliente.example"),
            encomenda_falsa(name="#21910", email="cliente@cliente.example",
                             created_at="2026-08-20T10:00:00Z"),
        ])
        cliente = ClienteFalso(self._SALTAR)
        self._correr(m, cfg(), cliente, shopify=shopify)
        conteudo = cliente.pedidos[0]["texto"]
        self.assertNotIn("IDENTIDADE_NAO_VERIFICADA", conteudo)
        self.assertIn("#21910 (2026-08-10)", conteudo)
        self.assertIn("#21910 (2026-08-20)", conteudo)
        self.assertIn("perguntando a qual das encomendas", conteudo)
        # A garantia de segurança que continua a valer: nenhum outro dado
        # da encomenda (o nome da cliente é "Marta Exemplo" na fixture).
        self.assertNotIn("Marta", conteudo)
        self.assertNotIn("1234-567", conteudo)

    def test_numero_com_varios_candidatos_sem_email_a_bater_continua_a_escalar(self) -> None:
        """O caso genuinamente inseguro: o número existe em mais do que uma
        encomenda e nenhuma tem o email de quem escreveu -- aqui não há
        titularidade provada nenhuma, e o tratamento continua a ser o
        silêncio total, sem opções."""
        m = msg(de="curioso@cliente.example", corpo="Encomenda 21910, qual o estado?")
        shopify = ShopifyFalsa(por_numero=[
            encomenda_falsa(name="#21910", email="outra-pessoa@cliente.example"),
            encomenda_falsa(name="#21910", email="mais-outra@cliente.example"),
        ])
        cliente = ClienteFalso(self._SALTAR)
        self._correr(m, cfg(), cliente, shopify=shopify)
        conteudo = cliente.pedidos[0]["texto"]
        self.assertIn("IDENTIDADE_NAO_VERIFICADA", conteudo)
        self.assertIn("2 encomendas possíveis", conteudo)
        self.assertNotIn("2026-08-10", conteudo)

    # --- Aplicação da decisão: rascunhar ---------------------------------

    def test_rascunhar_em_dry_run_nao_chama_o_graph_para_escrever(self) -> None:
        m = msg()
        resultado, graph, _ = self._correr(m, cfg(dry_run=True), ClienteFalso(self._RASCUNHAR))
        self.assertEqual(resultado, "rascunhado")
        self.assertNotIn("criar_rascunho", [c[0] for c in graph.chamadas])
        self.assertNotIn("marcar", [c[0] for c in graph.chamadas])
        self.assertEqual(self._linha(m["message_id"])["acao"], "rascunhar")

    def test_rascunhar_fora_de_dry_run_cria_rascunho_e_marca(self) -> None:
        m = msg()
        resultado, graph, _ = self._correr(m, cfg(dry_run=False), ClienteFalso(self._RASCUNHAR))
        self.assertEqual(resultado, "rascunhado")
        nomes = [c[0] for c in graph.chamadas]
        self.assertEqual(nomes.count("criar_rascunho"), 1)
        self.assertEqual([c for c in graph.chamadas if c[0] == "marcar"],
                          [("marcar", m["message_id"], "IA-Rascunhado")])
        self.assertEqual(self._linha(m["message_id"])["rascunho_id"], "AAMk-fake")

    def test_erro_a_criar_rascunho_nao_derruba_a_passagem(self) -> None:
        """Bug encontrado ao ligar o rascunho_id ao registo: sem try/except
        aqui, uma falha do Graph nesta chamada propagava por processar() e
        main() acima, derrubando a passagem inteira -- não só este email, mas
        todos os que viriam a seguir no mesmo lote."""
        m = msg()
        graph = GraphFalso(criar_rascunho=RuntimeError("Graph 500: instável"))
        resultado, graph, _ = self._correr(
            m, cfg(dry_run=False), ClienteFalso(self._RASCUNHAR), graph=graph
        )
        self.assertEqual(resultado, "rascunhado")
        linha = self._linha(m["message_id"])
        self.assertEqual(linha["acao"], "rascunhar")
        self.assertEqual(linha["rascunho_id"], "")
        # Sem rascunho criado, marcar "IA-Rascunhado" seria enganador -- por
        # isso não se tenta.
        self.assertNotIn("marcar", [c[0] for c in graph.chamadas])

    def test_erro_a_marcar_rascunho_nao_derruba_a_passagem(self) -> None:
        m = msg()
        graph = GraphFalso(marcar=RuntimeError("Graph 500: instável"))
        resultado, _, _ = self._correr(
            m, cfg(dry_run=False), ClienteFalso(self._RASCUNHAR), graph=graph
        )
        self.assertEqual(resultado, "rascunhado")
        self.assertEqual(self._linha(m["message_id"])["rascunho_id"], "AAMk-fake")

    def test_rascunho_parcial_marca_as_duas_categorias(self) -> None:
        m = msg()
        resultado, graph, _ = self._correr(
            m, cfg(dry_run=False, respostas_parciais=True), ClienteFalso(self._RASCUNHAR_PARCIAL)
        )
        self.assertEqual(resultado, "rascunhado-parcial")
        marcas = [c[2] for c in graph.chamadas if c[0] == "marcar"]
        self.assertEqual(marcas, ["IA-Rascunhado", "Precisa de humano"])
        self.assertTrue(self._linha(m["message_id"])["por_responder"])

    def test_rascunhar_com_corpo_vazio_e_rebaixado_a_escalar(self) -> None:
        """O modelo escolheu "rascunhar" mas não escreveu nada -- não pode
        sair como se fosse uma resposta. Vira escalação, categoria OUTRO."""
        m = msg()
        resultado, _, _ = self._correr(m, cfg(), ClienteFalso(self._RASCUNHAR_CORPO_VAZIO))
        self.assertEqual(resultado, "escalado")
        linha = self._linha(m["message_id"])
        self.assertEqual(linha["acao"], "escalar")
        self.assertEqual(linha["categoria"], "OUTRO")
        self.assertEqual(linha["motivo"], "modelo escolheu rascunhar mas devolveu corpo vazio")

    # --- Aplicação da decisão: escalar -----------------------------------

    def test_escalar_sem_resposta_nao_cria_rascunho(self) -> None:
        """Sem nada seguro a dizer, o corpo vem vazio: fica só a marca."""
        cliente = ClienteFalso(self._ESCALAR_SEM_RESPOSTA)
        m = msg()
        resultado, graph, _ = self._correr(m, cfg(dry_run=False), cliente)
        self.assertEqual(resultado, "escalado")
        self.assertNotIn("criar_rascunho", [c[0] for c in graph.chamadas])
        self.assertEqual([c[2] for c in graph.chamadas if c[0] == "marcar"],
                          ["Precisa de humano", "Falta regra"])
        self.assertEqual(self._linha(m["message_id"])["lacuna_tema"], "prazo Madeira")

    def test_escalar_com_resposta_cria_rascunho(self) -> None:
        cliente = ClienteFalso(self._ESCALAR)
        m = msg()
        resultado, graph, _ = self._correr(m, cfg(dry_run=False), cliente)
        self.assertEqual(resultado, "escalado")
        criados = [c for c in graph.chamadas if c[0] == "criar_rascunho"]
        self.assertEqual(len(criados), 1)
        self.assertIn("Vamos verificar se conseguimos", criados[0][2])
        self.assertEqual(self._linha(m["message_id"])["rascunho_id"], "AAMk-fake")

    def test_escalar_faz_uma_so_chamada_ao_modelo(self) -> None:
        """O dossiê era uma segunda chamada por cada caso escalado. Removido a
        01/09/2026: a resposta de retenção passou a sair na primeira."""
        cliente = ClienteFalso(self._ESCALAR)
        self._correr(msg(), cfg(dry_run=False), cliente)
        self.assertEqual(len(cliente.pedidos), 1)

    def test_corpo_do_escalado_fica_gravado(self) -> None:
        """Antes ficava em dossie_resposta e a medição de deriva, que compara
        pelo corpo, nunca chegava aos casos escalados."""
        cliente = ClienteFalso(self._ESCALAR)
        m = msg()
        self._correr(m, cfg(dry_run=False), cliente)
        self.assertIn("Vamos verificar se conseguimos",
                      self._linha(m["message_id"])["corpo"])

    def test_urgente_acrescenta_a_etiqueta(self) -> None:
        cliente = ClienteFalso(self._ESCALAR_URGENTE)
        m = msg()
        _, graph, _ = self._correr(m, cfg(dry_run=False), cliente)
        self.assertEqual([c[2] for c in graph.chamadas if c[0] == "marcar"],
                          ["Precisa de humano", "Decisão", "Urgente"])
        self.assertEqual(self._linha(m["message_id"])["urgencia"], "sim")

    def test_erro_a_criar_rascunho_sugerido_nao_derruba_a_passagem(self) -> None:
        cliente = ClienteFalso(self._ESCALAR)
        m = msg()
        graph = GraphFalso(criar_rascunho=RuntimeError("Graph 500: instável"))
        resultado, _, _ = self._correr(m, cfg(dry_run=False), cliente, graph=graph)
        self.assertEqual(resultado, "escalado")
        # O registo já tinha corrido antes da tentativa de rascunho -- fica
        # sem rascunho_id, mas não se perde a escalação em si.
        self.assertEqual(self._linha(m["message_id"])["rascunho_id"], "")

    def test_erro_a_marcar_precisa_de_humano_nao_derruba_a_passagem(self) -> None:
        cliente = ClienteFalso(self._ESCALAR)
        m = msg()
        graph = GraphFalso(marcar=RuntimeError("Graph 500: instável"))
        resultado, _, _ = self._correr(m, cfg(dry_run=False), cliente, graph=graph)
        self.assertEqual(resultado, "escalado")
        self.assertEqual(self._linha(m["message_id"])["rascunho_id"], "AAMk-fake")

    def test_escalar_em_dry_run_nao_escreve_na_caixa(self) -> None:
        cliente = ClienteFalso(self._ESCALAR)
        m = msg()
        resultado, graph, _ = self._correr(m, cfg(dry_run=True), cliente)
        self.assertEqual(resultado, "escalado")
        nomes = [c[0] for c in graph.chamadas]
        self.assertNotIn("criar_rascunho", nomes)
        self.assertNotIn("marcar", nomes)
        # Mas fica gravado -- dry_run só afeta a caixa, não o registo.
        self.assertEqual(self._linha(m["message_id"])["acao"], "escalar")

    def test_pre_rascunhos_desligado_nao_prepara_texto(self) -> None:
        cliente = ClienteFalso(self._ESCALAR)
        m = msg()
        _, graph, _ = self._correr(m, cfg(dry_run=False, pre_rascunhos=False), cliente)
        self.assertNotIn("criar_rascunho", [c[0] for c in graph.chamadas])
        self.assertEqual(self._linha(m["message_id"])["corpo"], "")

    def test_saltar_do_modelo_e_registado(self) -> None:
        m = msg(corpo="Reserve já o seu stand na feira 2027")
        resultado, _, _ = self._correr(m, cfg(), ClienteFalso(self._SALTAR))
        self.assertEqual(resultado, "saltado")
        self.assertEqual(self._linha(m["message_id"])["acao"], "saltar")

    def test_erro_no_modelo_devolve_falhado_sem_registar(self) -> None:
        m = msg()
        cliente = ClienteFalso(self._SALTAR, rebenta=True)
        resultado, _, _ = self._correr(m, cfg(), cliente)
        self.assertEqual(resultado, "falhado")
        self.assertFalse(ja_processado(self.con, m["message_id"]))


class FecharCiclo(unittest.TestCase):
    """medir_deriva.py --fechar-ciclo -- fecho de ciclo do draft pelo id,
    sem chamar o Claude. A parte que decide se um rascunho foi aceite tal e
    qual, editado, ou apagado, é a única com lógica a proteger; o resto do
    ficheiro só imprime."""

    def setUp(self) -> None:
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.con = abrir_db(Path(pasta.name) / "t.db")
        self.addCleanup(self.con.close)

    def _semear(self, message_id: str, corpo: str, rascunho_id: str, **over) -> None:
        m = msg(message_id=message_id)
        registar(self.con, m, "rascunhar", "sabia responder", corpo,
                 rascunho_id=rascunho_id, **over)

    def _resultado(self, message_id: str) -> tuple[str, object]:
        linha = self.con.execute(
            "SELECT resultado_estado, resultado_semelhanca FROM processados "
            "WHERE message_id = ?", (message_id,)
        ).fetchone()
        return linha

    def test_rascunho_apagado(self) -> None:
        self._semear("<a@x>", "Boa tarde,\n\nO seu artigo já foi enviado.", "D1")
        graph = GraphFalso(detalhe_rascunho=None)
        fechar_ciclo(graph, self.con, 0)
        estado, sem = self._resultado("<a@x>")
        self.assertEqual(estado, "apagado")
        self.assertIsNone(sem)

    def test_rascunho_ainda_pendente(self) -> None:
        self._semear("<a@x>", "Boa tarde,\n\nO seu artigo já foi enviado.", "D1")
        graph = GraphFalso(detalhe_rascunho={"sentDateTime": None, "body": {"content": ""}})
        fechar_ciclo(graph, self.con, 0)
        estado, sem = self._resultado("<a@x>")
        self.assertEqual(estado, "pendente")
        self.assertIsNone(sem)

    def test_rascunho_enviado_tal_e_qual(self) -> None:
        corpo = "Boa tarde,\n\nO seu artigo já foi enviado.\n\nCumprimentos,\nA Loja"
        self._semear("<a@x>", corpo, "D1")
        graph = GraphFalso(detalhe_rascunho={
            "sentDateTime": "2026-08-27T10:00:00Z",
            "body": {"content": f"<html><body><p>{corpo}</p></body></html>"},
        })
        fechar_ciclo(graph, self.con, 0)
        estado, sem = self._resultado("<a@x>")
        self.assertEqual(estado, "enviado-tal-e-qual")
        self.assertGreaterEqual(sem, 90.0)

    def test_rascunho_enviado_editado(self) -> None:
        self._semear("<a@x>", "Boa tarde,\n\nO seu artigo já foi enviado.", "D1")
        graph = GraphFalso(detalhe_rascunho={
            "sentDateTime": "2026-08-27T10:00:00Z",
            "body": {"content": "<p>Boa tarde. Afinal ainda não foi enviado, "
                                 "peço desculpa pelo erro, vamos verificar já.</p>"},
        })
        fechar_ciclo(graph, self.con, 0)
        estado, sem = self._resultado("<a@x>")
        self.assertEqual(estado, "enviado-editado")
        self.assertLess(sem, 90.0)

    def test_sem_rascunho_id_nunca_e_verificado(self) -> None:
        self._semear("<a@x>", "texto", "")  # rascunho_id vazio: nunca criado
        graph = GraphFalso(detalhe_rascunho=None)
        fechar_ciclo(graph, self.con, 0)
        self.assertEqual(graph.chamadas, [])
        self.assertEqual(self._resultado("<a@x>"), (None, None))

    def test_ja_resolvido_nao_e_reverificado(self) -> None:
        self._semear("<a@x>", "texto", "D1")
        self.con.execute(
            "UPDATE processados SET resultado_estado = 'apagado' WHERE message_id = '<a@x>'"
        )
        self.con.commit()
        graph = GraphFalso(detalhe_rascunho={"sentDateTime": "2026-08-27T10:00:00Z", "body": {}})
        fechar_ciclo(graph, self.con, 0)
        self.assertEqual(graph.chamadas, [])  # não voltou a perguntar ao Graph

    def test_pendente_e_reverificado_na_proxima_corrida(self) -> None:
        """Diferente de 'apagado'/'enviado-*', que são estados finais --
        'pendente' significa que ainda pode mudar, por isso continua a ser
        candidato nas corridas seguintes."""
        self._semear("<a@x>", "texto", "D1")
        self.con.execute(
            "UPDATE processados SET resultado_estado = 'pendente' WHERE message_id = '<a@x>'"
        )
        self.con.commit()
        graph = GraphFalso(detalhe_rascunho=None)
        fechar_ciclo(graph, self.con, 0)
        self.assertEqual(len(graph.chamadas), 1)
        self.assertEqual(self._resultado("<a@x>")[0], "apagado")


class FalhasSeguidas(unittest.TestCase):
    """A deteção de paragem total. Sem isto, uma avaria que impede TODAS as
    respostas (saldo esgotado, chave inválida) saía com código 0 e o alerta
    do systemd nunca disparava -- visto em produção a 30/08/2026."""

    def test_passagem_que_produziu_algo_poe_a_zero(self) -> None:
        self.assertEqual(falhas_seguidas({"rascunhado": 1}, 5), 0)
        self.assertEqual(falhas_seguidas({"escalado": 1}, 5), 0)
        self.assertEqual(falhas_seguidas({"rascunhado-parcial": 1}, 5), 0)

    def test_produzir_algo_conta_mesmo_havendo_falhas(self) -> None:
        """Uma falha isolada no meio de um lote que correu bem não é avaria."""
        self.assertEqual(falhas_seguidas({"escalado": 2, "falhado": 1}, 2), 0)

    def test_so_falhas_incrementa(self) -> None:
        self.assertEqual(falhas_seguidas({"falhado": 1}, 0), 1)
        self.assertEqual(falhas_seguidas({"falhado": 1, "repetido": 1}, 1), 2)

    def test_lote_que_nem_chega_ao_modelo_nao_mexe_no_contador(self) -> None:
        """Só newsletters: a triagem descarta-as antes do modelo, por isso a
        passagem não diz nada sobre a saúde da API. Zerar aqui esconderia uma
        avaria a decorrer; incrementar inventaria uma que não se viu."""
        self.assertEqual(falhas_seguidas({"saltado": 3}, 2), 2)
        self.assertEqual(falhas_seguidas({"repetido": 1}, 2), 2)
        self.assertEqual(falhas_seguidas({}, 0), 0)

    def test_alerta_so_ao_cruzar_o_limite(self) -> None:
        self.assertFalse(deve_alertar(0))
        self.assertFalse(deve_alertar(FALHAS_SEGUIDAS_PARA_ALERTA - 1))
        self.assertTrue(deve_alertar(FALHAS_SEGUIDAS_PARA_ALERTA))

    def test_nao_repete_o_alerta_a_cada_passagem(self) -> None:
        """Uma avaria de horas não deve encher o telemóvel de quem a recebe."""
        seguintes = range(FALHAS_SEGUIDAS_PARA_ALERTA + 1, PASSAGENS_ENTRE_AVISOS)
        self.assertFalse(any(deve_alertar(n) for n in seguintes))

    def test_repete_de_hora_a_hora(self) -> None:
        self.assertTrue(deve_alertar(PASSAGENS_ENTRE_AVISOS))
        self.assertTrue(deve_alertar(PASSAGENS_ENTRE_AVISOS * 2))

    def test_o_caso_real_de_30_08(self) -> None:
        """A forma exata das passagens do dia em que o saldo se esgotou:
        'vistos=2 repetido=1 falhado=1', repetida passagem após passagem."""
        contagem = {"repetido": 1, "falhado": 1}
        n = 0
        alertas = []
        for _ in range(5):
            n = falhas_seguidas(contagem, n)
            alertas.append(deve_alertar(n))
        self.assertEqual(alertas, [False, False, True, False, False])


class CustoEstimado(unittest.TestCase):
    """A aritmética de custo. Não é faturação -- serve para comparar antes e
    depois de uma alteração sem esperar pela fatura mensal."""

    def test_leitura_de_cache_custa_um_decimo_da_entrada(self) -> None:
        """É a razão de ser do TTL de 1 hora: ler o prefixo em vez de o
        reescrever."""
        so_leitura = custo_estimado("anthropic", "claude-sonnet-5", {"cache_leitura": 1_000_000})
        so_entrada = custo_estimado("anthropic", "claude-sonnet-5", {"entrada": 1_000_000})
        self.assertAlmostEqual(so_leitura, so_entrada * 0.1, places=6)

    def test_escrita_de_cache_custa_o_dobro_da_entrada(self) -> None:
        so_escrita = custo_estimado("anthropic", "claude-sonnet-5", {"cache_escrita": 1_000_000})
        so_entrada = custo_estimado("anthropic", "claude-sonnet-5", {"entrada": 1_000_000})
        self.assertAlmostEqual(so_escrita, so_entrada * 2.0, places=6)

    def test_soma_todas_as_componentes(self) -> None:
        c = custo_estimado("anthropic", "claude-sonnet-5", {
            "entrada": 1_000_000, "saida": 1_000_000,
            "cache_escrita": 1_000_000, "cache_leitura": 1_000_000,
        })
        # 3 (entrada) + 15 (saída) + 6 (escrita 2x) + 0,30 (leitura 0,1x)
        self.assertAlmostEqual(c, 24.30, places=4)

    def test_modelo_desconhecido_devolve_zero_em_vez_de_inventar(self) -> None:
        self.assertEqual(custo_estimado("anthropic", "modelo-que-nao-existe", {"entrada": 999}), 0.0)

    def test_uso_vazio_nao_rebenta(self) -> None:
        self.assertEqual(custo_estimado("anthropic", "claude-sonnet-5", {}), 0.0)

    def test_haiku_e_mais_barato_que_sonnet_no_mesmo_uso(self) -> None:
        uso = {"entrada": 100_000, "saida": 10_000}
        self.assertLess(
            custo_estimado("anthropic", "claude-haiku-4-5", uso),
            custo_estimado("anthropic", "claude-sonnet-5", uso),
        )

    def test_id_datado_custa_o_mesmo_que_o_alias(self) -> None:
        """Quem fixa a versão exata escreve o id datado. Era o caso mais
        provável de todos e dava custo zero, gravado assim em cada linha do
        registo -- e um zero não levanta suspeitas a ninguém."""
        uso = {"entrada": 100_000, "saida": 10_000}
        for alias, datado in (
            ("claude-haiku-4-5", "claude-haiku-4-5-20251001"),
            ("claude-sonnet-5", "claude-sonnet-5-20250929"),
        ):
            with self.subTest(modelo=datado):
                self.assertEqual(custo_estimado("anthropic", datado, uso),
                                 custo_estimado("anthropic", alias, uso))
                self.assertGreater(custo_estimado("anthropic", datado, uso), 0.0)

    def test_uma_versao_nova_nao_herda_o_preco_da_anterior(self) -> None:
        """Só um sufixo de data se corta. "claude-opus-5-1" é outro modelo e
        outro preço: dar-lhe o do "claude-opus-5" era inventar um número."""
        self.assertIsNone(precos_de("anthropic", "claude-opus-5-1"))
        self.assertEqual(custo_estimado("anthropic", "claude-opus-5-1", {"entrada": 999}), 0.0)

    def test_o_mesmo_modelo_noutro_fornecedor_nao_herda_o_preco(self) -> None:
        """O preço é de quem serve. O mesmo nome de modelo revendido por
        outro tem outra tabela, e dar-lhe a da Anthropic era inventar um
        número -- exatamente o que a regra do sufixo de data já evitava do
        outro lado."""
        self.assertIsNone(precos_de("outro-qualquer", "claude-sonnet-5"))
        self.assertEqual(
            custo_estimado("outro-qualquer", "claude-sonnet-5", {"entrada": 999}), 0.0)

    def test_sem_fornecedor_nao_ha_preco(self) -> None:
        """As linhas gravadas antes de a coluna existir têm o fornecedor
        vazio. Não se lhes pode atribuir um preço a posteriori: o custo delas
        já está gravado, e recalculá-lo com um palpite era pior."""
        self.assertIsNone(precos_de("", "claude-sonnet-5"))

    def test_a_politica_de_cache_e_do_par_e_nao_uma_constante(self) -> None:
        """Os multiplicadores de cache eram globais: 2,0 e 0,1 aplicados a
        toda a gente. Assumiam que qualquer fornecedor cobra a cache como a
        Anthropic, e essa suposição só se descobre errada numa fatura.

        Aqui está um par fictício com outra política -- escrita mais cara,
        leitura mais cara -- e o custo tem de a seguir.
        """
        outro = {("revendedor", "modelo-x"): nucleo.custo.Precos(10.0, 20.0, 1.25, 0.5)}
        with patch.dict(nucleo.custo.PRECOS, outro):
            leitura = custo_estimado("revendedor", "modelo-x", {"cache_leitura": 1_000_000})
            escrita = custo_estimado("revendedor", "modelo-x", {"cache_escrita": 1_000_000})
        self.assertAlmostEqual(leitura, 10.0 * 0.5, places=6)
        self.assertAlmostEqual(escrita, 10.0 * 1.25, places=6)
        # E a Anthropic continua exatamente onde estava.
        self.assertAlmostEqual(
            custo_estimado("anthropic", "claude-sonnet-5", {"cache_leitura": 1_000_000}),
            3.00 * 0.1, places=6)

    def test_um_fornecedor_sem_cache_nao_paga_cache(self) -> None:
        """Não é hipotético: um fornecedor sem cache nenhuma reporta zero
        nesses contadores, e mesmo que não reportasse, a política a zero dá o
        número certo."""
        sem_cache = {("simples", "modelo-y"): nucleo.custo.Precos(1.0, 2.0, 0.0, 0.0)}
        with patch.dict(nucleo.custo.PRECOS, sem_cache):
            c = custo_estimado("simples", "modelo-y",
                               {"entrada": 1_000_000, "cache_escrita": 1_000_000,
                                "cache_leitura": 1_000_000})
        self.assertAlmostEqual(c, 1.0, places=6)

    def test_os_quatro_contadores_nao_se_sobrepoem(self) -> None:
        """O contrato do usage: entrada, cache_escrita, cache_leitura e saida
        são disjuntos, e a conta soma-os sem subtrair nada. Se um adaptador
        devolvesse a entrada já a incluir os tokens de cache, os mesmos
        tokens eram pagos duas vezes -- e o número continuava plausível.

        A prova é a aditividade: o custo das partes tem de dar o do todo.
        """
        partes = [{"entrada": 1_000}, {"cache_escrita": 1_000},
                  {"cache_leitura": 1_000}, {"saida": 1_000}]
        junto = {k: v for parte in partes for k, v in parte.items()}
        soma = sum(custo_estimado("anthropic", "claude-sonnet-5", p) for p in partes)
        self.assertAlmostEqual(
            custo_estimado("anthropic", "claude-sonnet-5", junto), soma, places=10)

    def test_a_tabela_da_anthropic_nao_mudou(self) -> None:
        """A regressão que interessa a quem já corre: os quatro números de
        cada par continuam os mesmos depois de a forma da tabela mudar."""
        self.assertEqual(precos_de("anthropic", "claude-sonnet-5"), (3.00, 15.00, 2.0, 0.1))
        self.assertEqual(precos_de("anthropic", "claude-haiku-4-5"), (1.00, 5.00, 2.0, 0.1))
        self.assertEqual(precos_de("anthropic", "claude-opus-5"), (5.00, 25.00, 2.0, 0.1))

    def test_os_precos_sao_lidos_pelo_nome(self) -> None:
        """Um tuplo de quatro posições desempacotado pela ordem errada trocava
        a escrita pela leitura e ninguém reparava: os dois são números
        pequenos. Os campos têm nome por isso."""
        p = precos_de("anthropic", "claude-sonnet-5")
        self.assertEqual((p.entrada, p.saida), (3.00, 15.00))
        self.assertEqual((p.cache_escrita, p.cache_leitura), (2.0, 0.1))

    def test_precos_de_diz_quando_nao_sabe(self) -> None:
        self.assertIsNone(precos_de("anthropic", "modelo-que-nao-existe"))
        self.assertIsNone(precos_de("anthropic", ""))
        self.assertIsNotNone(precos_de("anthropic", "claude-sonnet-5"))


class RegistoDeCusto(unittest.TestCase):
    """O custo tem de chegar ao registo, senão não há como medir nada."""

    def setUp(self) -> None:
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.con = abrir_db(Path(pasta.name) / "t.db")
        self.addCleanup(self.con.close)

    def _custo(self, message_id: str) -> tuple:
        return self.con.execute(
            "SELECT modelo, tokens_entrada, tokens_saida, tokens_cache_escrita, "
            "tokens_cache_leitura, chamadas_modelo, custo_estimado "
            "FROM processados WHERE message_id = ?", (message_id,)
        ).fetchone()

    def test_saltado_pela_triagem_fica_a_zero(self) -> None:
        """Um email descartado pela triagem não chega ao modelo -- zero é o
        valor certo, não um valor em falta."""
        m = msg(de="newsletter@x.com")
        registar(self.con, m, "saltar", "remetente-automatico:newsletter", "")
        modelo, entrada, saida, esc, leit, chamadas, custo = self._custo(m["message_id"])
        self.assertEqual((entrada, saida, esc, leit, chamadas), (0, 0, 0, 0, 0))
        self.assertEqual(custo, 0.0)

    def _latencia(self, message_id: str) -> int | None:
        return self.con.execute(
            "SELECT latencia_ms FROM processados WHERE message_id = ?", (message_id,)
        ).fetchone()[0]

    def test_latencia_da_chamada_fica_gravada(self) -> None:
        """Era a lacuna de observabilidade mais óbvia: sabia-se o que cada
        email custava em dinheiro, não em tempo."""
        m = msg()
        registar(self.con, m, "rascunhar", "sabia responder", "Olá,",
                 modelo="claude-sonnet-5",
                 uso={"entrada": 500, "saida": 300, "cache_escrita": 0,
                      "cache_leitura": 29_000, "chamadas": 1, "latencia_ms": 5340})
        self.assertEqual(self._latencia(m["message_id"]), 5340)

    def test_uso_sem_latencia_grava_zero_e_nao_rebenta(self) -> None:
        """Os registos anteriores a 03/09/2026 não têm o campo, e há
        chamadores (medir_deriva, reprocessar) que constroem o `uso` à mão."""
        m = msg()
        registar(self.con, m, "rascunhar", "x", "Olá,", modelo="claude-sonnet-5",
                 uso={"entrada": 1, "saida": 1, "cache_escrita": 0,
                      "cache_leitura": 0, "chamadas": 1})
        self.assertEqual(self._latencia(m["message_id"]), 0)

    def test_uso_reportado_pela_api_fica_gravado(self) -> None:
        m = msg()
        registar(self.con, m, "rascunhar", "sabia responder", "Olá,", modelo="claude-sonnet-5",
                 fornecedor_modelo="anthropic",
                 uso={"entrada": 500, "saida": 300, "cache_escrita": 0,
                      "cache_leitura": 29_000, "chamadas": 1})
        modelo, entrada, saida, esc, leit, chamadas, custo = self._custo(m["message_id"])
        self.assertEqual(modelo, "claude-sonnet-5")
        self.assertEqual((entrada, saida, esc, leit, chamadas), (500, 300, 0, 29_000, 1))
        self.assertGreater(custo, 0)

    def test_email_com_cache_quente_custa_menos_que_com_cache_fria(self) -> None:
        """A comparação que justifica o TTL de 1 hora, no próprio registo."""
        quente = msg(message_id="<quente@x>")
        registar(self.con, quente, "rascunhar", "x", "corpo", modelo="claude-sonnet-5",
                 fornecedor_modelo="anthropic",
                 uso={"entrada": 500, "saida": 300, "cache_escrita": 0,
                      "cache_leitura": 29_000, "chamadas": 1})
        fria = msg(message_id="<fria@x>")
        registar(self.con, fria, "rascunhar", "x", "corpo", modelo="claude-sonnet-5",
                 fornecedor_modelo="anthropic",
                 uso={"entrada": 500, "saida": 300, "cache_escrita": 29_000,
                      "cache_leitura": 0, "chamadas": 1})
        self.assertLess(self._custo("<quente@x>")[6], self._custo("<fria@x>")[6])

    def test_processar_grava_o_uso_que_o_cliente_reportou(self) -> None:
        """Ponta a ponta: o que a API reporta em usage tem de chegar ao
        registo por si só, sem ninguém o copiar à mão."""
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        cliente = ClienteFalso({"acao": "saltar", "motivo": "x", "corpo": "",
                                "categoria": "OUTRO"})
        m = msg()
        processar(m, cfg(), GraphFalso(), ShopifyFalsa(), self.con, cliente,
                  "prompt", BLOQUEADOS)
        modelo, _e, _s, _esc, _l, chamadas, _c = self._custo(m["message_id"])
        self.assertEqual(modelo, "claude-sonnet-5")
        self.assertEqual(chamadas, 1)  # o ClienteFalso não traz usage, mas contou a chamada

    def _fornecedor(self, message_id: str) -> str | None:
        return self.con.execute(
            "SELECT fornecedor_modelo FROM processados WHERE message_id = ?",
            (message_id,)
        ).fetchone()[0]

    def test_o_fornecedor_fica_gravado_ao_lado_do_modelo(self) -> None:
        """O nome do modelo sozinho não diz o preço: quem o serviu decide-o.

        Enquanto houver um fornecedor só, isto parece redundante. No dia em
        que houver dois, é a diferença entre saber o custo histórico por
        fornecedor e ter uma coluna de "anthropic" presumido para trás.
        """
        m = msg()
        registar(self.con, m, "rascunhar", "x", "Olá,", modelo="claude-sonnet-5",
                 fornecedor_modelo="anthropic",
                 uso={"entrada": 1, "saida": 1, "chamadas": 1})
        self.assertEqual(self._fornecedor(m["message_id"]), "anthropic")

    def test_sem_chamada_ao_modelo_nao_ha_fornecedor(self) -> None:
        """Um email saltado pela triagem não foi servido por ninguém. Gravar
        "anthropic" nessa linha inventava uma chamada que não houve, e a
        contagem por fornecedor passava a incluir emails que nunca custaram
        nada."""
        m = msg(de="newsletter@x.com")
        registar(self.con, m, "saltar", "remetente-automatico:newsletter", "",
                 fornecedor_modelo="anthropic")
        self.assertEqual(self._fornecedor(m["message_id"]), "")

    def test_processar_grava_o_fornecedor_sem_ninguem_o_passar(self) -> None:
        """Ponta a ponta, como o do uso: a raiz de composição sabe quem serviu
        a chamada, e o registo tem de o receber sem ninguém copiar nada."""
        cliente = ClienteFalso({"acao": "saltar", "motivo": "x", "corpo": "",
                                "categoria": "OUTRO"})
        m = msg()
        processar(m, cfg(), GraphFalso(), ShopifyFalsa(), self.con, cliente,
                  "prompt", BLOQUEADOS)
        self.assertEqual(self._fornecedor(m["message_id"]), "anthropic")


class TabelaDeConsumo(unittest.TestCase):
    """O que o modelo custou fora do caminho do email.

    A tabela `processados` guarda o custo de uma decisão sobre uma mensagem.
    Mas a maior parte das chamadas ao modelo desta instalação não é sobre
    mensagem nenhuma: o aquecimento corre de 20 em 20 minutos, o aprender.py
    compõe perguntas todas as noites, e as ferramentas de bancada gastam
    dólares por corrida. Nada disso ficava gravado em lado nenhum.

    A chave da API é da agência e a fatura é mensal e agregada: o custo real de
    uma loja não se reconstrói depois a partir de coisa nenhuma. Ou fica na
    linha no dia, ou não fica -- é o mesmo argumento do regime, e é por isso
    que esta é uma das duas peças da fase que têm prazo.
    """

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.caminho = Path(self.tmp.name) / "t.db"
        self.con = abrir_db(self.caminho)
        self.addCleanup(self.con.close)

    def _tabelas(self, con) -> set:
        return {n for (n,) in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}

    def _linhas(self) -> list[tuple]:
        return self.con.execute(
            "SELECT ferramenta, entrada, saida, cache_escrita, cache_leitura, "
            "chamadas, custo_estimado, regime, modelo, fornecedor_modelo "
            "FROM consumo ORDER BY id").fetchall()

    def test_uma_base_nova_traz_a_tabela(self) -> None:
        self.assertIn("consumo", self._tabelas(self.con))

    def test_uma_base_antiga_ganha_a_tabela_sem_perder_nada(self) -> None:
        """A migração que interessa: as instalações que já correm têm meses de
        linhas e o cursor da caixa lá dentro. Uma base recriada faria o
        assistente reprocessar tudo desde o início."""
        antiga = Path(self.tmp.name) / "antiga.db"
        con = sqlite3.connect(antiga)
        con.executescript(
            "CREATE TABLE meta (chave TEXT PRIMARY KEY, valor TEXT);"
            "CREATE TABLE processados (message_id TEXT PRIMARY KEY, "
            " conversation_id TEXT, assunto TEXT, acao TEXT, motivo TEXT, "
            " corpo TEXT, em TEXT);"
            "INSERT INTO meta VALUES ('cursor', '2026-08-01T10:00:00Z');"
            "INSERT INTO processados (message_id, acao, em) "
            " VALUES ('<antigo@x>', 'rascunhar', '2026-08-01T09:00:00Z');")
        con.commit()
        con.close()

        migrada = abrir_db(antiga)
        self.addCleanup(migrada.close)
        self.assertIn("consumo", self._tabelas(migrada))
        self.assertEqual(cursor_atual(migrada), "2026-08-01T10:00:00Z")
        self.assertTrue(ja_processado(migrada, "<antigo@x>"))
        # E as colunas que a tabela antiga não tinha continuam a ser
        # acrescentadas, como já eram.
        colunas = {l[1] for l in migrada.execute("PRAGMA table_info(processados)")}
        self.assertIn("regime", colunas)
        self.assertIn("custo_estimado", colunas)

    def test_uma_chamada_deixa_uma_linha_com_os_quatro_contadores(self) -> None:
        registar_consumo(
            self.con, "aquecer", cfg(regime="ensaio"),
            {"entrada": 12, "saida": 4, "cache_escrita": 0,
             "cache_leitura": 28_000, "latencia_ms": 900})
        [linha] = self._linhas()
        ferramenta, entrada, saida, escrita, leitura, chamadas, _custo, regime, *_ = linha
        self.assertEqual(ferramenta, "aquecer")
        self.assertEqual((entrada, saida, escrita, leitura), (12, 4, 0, 28_000))
        self.assertEqual(chamadas, 1)
        self.assertEqual(regime, "ensaio")

    def test_o_custo_e_o_do_par_fornecedor_modelo(self) -> None:
        uso = {"entrada": 1_000_000, "saida": 0, "cache_escrita": 0,
               "cache_leitura": 0}
        registar_consumo(self.con, "eval",
                         cfg(modelo="claude-sonnet-5", fornecedor_ia="anthropic"),
                         uso)
        self.assertAlmostEqual(self._linhas()[0][6], 3.00)

    def test_um_fornecedor_sem_preco_grava_os_tokens_na_mesma(self) -> None:
        """O custo sai a zero -- é melhor não mostrar custo nenhum do que um
        número com o preço de outro fornecedor. Mas os tokens ficam, e é isso
        que permite recalcular: foi o que salvou os três dias de linhas quando
        se descobriu que a tabela tinha o preço antigo do Sonnet."""
        registar_consumo(self.con, "aquecer", cfg(fornecedor_ia="falso"),
                         {"entrada": 500, "saida": 10, "cache_leitura": 9_000})
        linha = self._linhas()[0]
        self.assertEqual(linha[6], 0.0)
        self.assertEqual((linha[1], linha[4]), (500, 9_000))
        self.assertEqual(linha[9], "falso")

    def test_varias_chamadas_numa_so_linha_dizem_quantas_foram(self) -> None:
        """Uma corrida do eval.py são dezenas de chamadas. Interessa somá-las
        numa linha por corrida e saber quantas foram, não gravar dezenas."""
        registar_consumo(self.con, "eval", cfg(), {"entrada": 90_000}, chamadas=23)
        self.assertEqual(self._linhas()[0][5], 23)

    def test_o_resumo_por_ferramenta_ordena_pelo_que_custa(self) -> None:
        registar_consumo(self.con, "aquecer", cfg(), {"entrada": 1_000})
        registar_consumo(self.con, "aquecer", cfg(), {"entrada": 1_000})
        registar_consumo(self.con, "eval", cfg(), {"entrada": 500_000}, chamadas=9)
        resumo = consumo_por_ferramenta(self.con)
        self.assertEqual([r[0] for r in resumo], ["eval", "aquecer"])
        self.assertEqual(resumo[0][1], 9)
        self.assertEqual(resumo[1][1], 2)

    def test_o_resumo_respeita_a_janela(self) -> None:
        registar_consumo(self.con, "aquecer", cfg(), {"entrada": 1_000})
        self.con.execute("UPDATE consumo SET em = '2020-01-01T00:00:00Z'")
        self.con.commit()
        self.assertEqual(consumo_por_ferramenta(self.con, "2026-01-01T00:00:00Z"), [])
        self.assertEqual(len(consumo_por_ferramenta(self.con)), 1)

    def test_sem_consumo_nenhum_o_resumo_e_vazio(self) -> None:
        self.assertEqual(consumo_por_ferramenta(self.con), [])
        self.assertEqual(ultimo_consumo(self.con), "")

    def test_o_ultimo_consumo_pode_ser_de_uma_ferramenta_so(self) -> None:
        registar_consumo(self.con, "aquecer", cfg(), {"entrada": 1})
        self.assertNotEqual(ultimo_consumo(self.con, "aquecer"), "")
        self.assertEqual(ultimo_consumo(self.con, "eval"), "")


class ConsumoDoAquecimento(unittest.TestCase):
    """O aquecimento é a chamada ao modelo mais frequente da instalação, e era
    a única que não deixava rasto.

    Corre de 40 em 40 minutos de silêncio -- todas as noites, todos os fins de
    semana -- e o custo era calculado, impresso no log e nunca somado por
    ninguém. Numa fatura mensal agregada, isso é dinheiro que não se atribui a
    loja nenhuma depois.
    """

    def setUp(self) -> None:
        # ignore_cleanup_errors porque isto corre o main() a sério, e o main()
        # não fecha a ligação -- como nenhuma ferramenta deste repositório, que
        # são todas processos de uma passagem só: quem fecha é a saída do
        # processo. No Windows, o ficheiro fica trancado até lá, e a limpeza do
        # temporário rebentava depois de o teste já ter passado.
        self.tmp = TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "t.db"
        self.cfg = cfg(db=self.db, fornecedor_ia="falso", regime="ensaio")

    def _correr(self, argv, cliente=None) -> int:
        cliente = cliente or ModeloDeEnsaio(self.cfg)
        with patch.object(aquecer.a, "carregar_config", lambda *a, **k: self.cfg), \
             patch.object(aquecer.a, "criar_modelo", lambda cfg: cliente), \
             patch.object(aquecer.a, "construir_prompt", lambda cfg: "P" * 3_000):
            return aquecer.main(argv)

    def _consumo(self) -> list[tuple]:
        con = abrir_db(self.db)
        self.addCleanup(con.close)
        return con.execute(
            "SELECT ferramenta, entrada, saida, cache_leitura, chamadas, regime "
            "FROM consumo ORDER BY id").fetchall()

    def test_um_aquecimento_deixa_uma_linha(self) -> None:
        self.assertEqual(self._correr(["--forcar"]), 0)
        [(ferramenta, _entrada, _saida, leitura, chamadas, regime)] = self._consumo()
        self.assertEqual(ferramenta, "aquecer")
        self.assertEqual(chamadas, 1)
        self.assertEqual(regime, "ensaio")
        # O prefixo foi lido da cache, que é o que o aquecimento existe para
        # renovar. Sem tokens de leitura, não houve aquecimento nenhum.
        self.assertGreater(leitura, 0)

    def test_uma_cache_quente_nao_gasta_nem_grava(self) -> None:
        """De dia, com emails de dez em dez minutos, o aquecedor não faz nada
        -- e uma linha de consumo a dizer que fez seria falsa."""
        self.assertEqual(self._correr(["--forcar"]), 0)
        self.assertEqual(len(self._consumo()), 1)
        self.assertEqual(self._correr([]), 0)
        self.assertEqual(len(self._consumo()), 1)

    def test_uma_simulacao_nao_grava_consumo(self) -> None:
        self.assertEqual(self._correr(["--simular"]), 0)
        self.assertEqual(self._consumo(), [])

    def test_uma_chamada_falhada_nao_grava_uma_linha_de_zeros(self) -> None:
        """Uma chamada que rebentou não renovou o TTL nem gastou nada que se
        saiba. Uma linha de zeros seria ruído a fingir de medição."""
        class Rebenta:
            modelo = "x"

            def responder(self, **kw):
                raise RuntimeError("API em baixo")

        self.assertEqual(self._correr(["--forcar"], Rebenta()), 0)
        self.assertEqual(self._consumo(), [])

    def test_a_marca_de_ultimo_aquecimento_continua_a_valer(self) -> None:
        """A decisão de aquecer não mudou: continua a sair da tabela meta e do
        registo, e não da tabela nova. Gravar o consumo é medir, não decidir."""
        self._correr(["--forcar"])
        con = abrir_db(self.db)
        self.addCleanup(con.close)
        self.assertNotEqual(ler_meta(con, CHAVE_ULTIMO_AQUECIMENTO), "")


class LigacaoDoAquecimento(unittest.TestCase):
    """O main() do aquecedor fecha a base que abriu, venha o retorno ou a
    saída de onde vier."""

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cfg = cfg(db=Path(self.tmp.name) / "t.db",
                       fornecedor_ia="falso", regime="ensaio")
        self.abertas: list[sqlite3.Connection] = []

    def _abrir(self, caminho: Path) -> sqlite3.Connection:
        con = abrir_db(caminho)
        self.addCleanup(con.close)
        self.abertas.append(con)
        return con

    def _correr(self, argv, **remendos) -> None:
        base = {
            "carregar_config": lambda *a, **k: self.cfg,
            "abrir_db": self._abrir,
            "criar_modelo": lambda cfg: ModeloDeEnsaio(self.cfg),
            "construir_prompt": lambda cfg: "P" * 3_000,
        }
        base.update(remendos)
        with contextlib.ExitStack() as pilha:
            for nome, valor in base.items():
                pilha.enter_context(patch.object(aquecer.a, nome, valor))
            aquecer.main(argv)

    def _ficou_fechada(self, con: sqlite3.Connection) -> bool:
        try:
            con.execute("SELECT 1")
        except sqlite3.ProgrammingError:
            return True
        return False

    def test_fecha_depois_de_aquecer(self) -> None:
        self._correr(["--forcar"])
        [aberta] = self.abertas
        self.assertTrue(self._ficou_fechada(aberta))

    def test_fecha_numa_cache_quente(self) -> None:
        """O retorno antecipado, sem chamar a API."""
        self._correr(["--forcar"])
        self._correr([])
        self.assertEqual(len(self.abertas), 2)
        self.assertTrue(all(self._ficou_fechada(c) for c in self.abertas))

    def test_fecha_numa_simulacao(self) -> None:
        self._correr(["--simular"])
        [aberta] = self.abertas
        self.assertTrue(self._ficou_fechada(aberta))

    def test_fecha_num_system_exit(self) -> None:
        def rebenta(cfg):
            raise SystemExit("Base de conhecimento vazia")

        with self.assertRaises(SystemExit):
            self._correr(["--forcar"], construir_prompt=rebenta)
        [aberta] = self.abertas
        self.assertTrue(self._ficou_fechada(aberta))

    def test_fecha_numa_excecao(self) -> None:
        def rebenta(cfg):
            raise RuntimeError("modelo por construir")

        with self.assertRaises(RuntimeError):
            self._correr(["--forcar"], criar_modelo=rebenta)
        [aberta] = self.abertas
        self.assertTrue(self._ficou_fechada(aberta))


class ConsumoDoAprender(unittest.TestCase):
    """As duas chamadas do ciclo de melhoria. Pouco por noite, e todas as
    noites: sem isto, o custo de manter o ciclo a andar não aparecia em conta
    nenhuma."""

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.con = abrir_db(Path(self.tmp.name) / "t.db")
        self.addCleanup(self.con.close)
        self.cfg = cfg(fornecedor_ia="falso")

    def _ferramentas(self) -> list[str]:
        return [f for (f,) in self.con.execute(
            "SELECT ferramenta FROM consumo ORDER BY id")]

    def test_compor_a_pergunta_fica_gravado(self) -> None:
        compor_pergunta(ClienteFalso(RESPOSTA_PERGUNTA), self.cfg, [{
            "assunto": "a", "escrito": "x", "enviado": "y", "vezes": 1,
        }], self.con)
        self.assertEqual(self._ferramentas(), ["aprender.perguntar"])

    def test_classificar_fica_gravado(self) -> None:
        cliente = ClienteFalso({"grupos": [{"indice": 0, "veredito": "lacuna",
                                            "porque": "p", "onde": ""}]})
        classificar(cliente, self.cfg, "# base", [[{"acrescentado": "x"}]], self.con)
        self.assertEqual(self._ferramentas(), ["aprender.classificar"])

    def test_sem_base_a_funcao_continua_a_correr(self) -> None:
        """As duas são exercitadas sem base nenhuma nos testes que já existiam,
        e têm de continuar a poder ser."""
        self.assertEqual(compor_pergunta(ClienteFalso(RESPOSTA_PERGUNTA),
                                         self.cfg, []), "")
        self.assertEqual(classificar(ClienteFalso({}), self.cfg, "# base", []), [])
        self.assertEqual(self._ferramentas(), [])

    def test_as_duas_chamadas_sao_ferramentas_diferentes(self) -> None:
        """Uma corre em cada corrida com --classificar, a outra todas as
        noites no temporizador. Somá-las escondia qual é que custa."""
        compor_pergunta(ClienteFalso(RESPOSTA_PERGUNTA), self.cfg, [{
            "assunto": "a", "escrito": "x", "enviado": "y", "vezes": 1,
        }], self.con)
        classificar(ClienteFalso({"grupos": []}), self.cfg, "# base",
                    [[{"acrescentado": "x"}]], self.con)
        self.assertEqual(sorted(self._ferramentas()),
                         ["aprender.classificar", "aprender.perguntar"])


class ConsumoDasFerramentas(unittest.TestCase):
    """As ferramentas de bancada gastam dólares por corrida, e não gravavam.

    Uma corrida do eval.py ou do reprocessar.py são dezenas de chamadas com o
    prompt inteiro. É das coisas mais caras que se faz a uma loja, é feita a
    mando de quem a está a afinar, e não aparecia em conta nenhuma.
    """

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.caminho = Path(self.tmp.name) / "t.db"

    def test_sem_base_nao_grava_e_nao_cria_ficheiro(self) -> None:
        """O defeito que o abrir_db_existente() foi escrito para evitar: um
        ficheiro de 0 bytes só por se ter perguntado uma coisa. O CI corre o
        eval.py sem estado/ nenhum, e não pode passar a criá-lo."""
        gravou = registar_consumo_se_houver_base(
            self.caminho, "eval", cfg(), {"entrada": 10})
        self.assertFalse(gravou)
        self.assertFalse(self.caminho.exists())

    def test_com_base_grava_e_fecha_a_ligacao(self) -> None:
        con = abrir_db(self.caminho)
        con.close()
        self.assertTrue(registar_consumo_se_houver_base(
            self.caminho, "eval", cfg(), {"entrada": 10}, chamadas=7))
        con = abrir_db(self.caminho)
        self.addCleanup(con.close)
        [(ferramenta, chamadas)] = con.execute(
            "SELECT ferramenta, chamadas FROM consumo").fetchall()
        self.assertEqual((ferramenta, chamadas), ("eval", 7))

    def test_uma_corrida_soma_se_numa_linha_so(self) -> None:
        """Uma linha por corrida a dizer quantas chamadas foram, e não dezenas
        de linhas iguais: o que interessa saber é o que a corrida custou."""
        total: dict = {}
        for _ in range(3):
            somar_uso(total, {"entrada": 100, "saida": 20, "chamadas": 1,
                              "latencia_ms": 500})
        self.assertEqual(total["entrada"], 300)
        self.assertEqual(total["chamadas"], 3)
        self.assertEqual(total["latencia_ms"], 1_500)

    def test_somar_uso_aceita_chaves_que_ainda_nao_existem(self) -> None:
        """Um adaptador pode reportar uma chave que o acumulador não tinha; o
        que não pode é perdê-la em silêncio."""
        self.assertEqual(somar_uso({}, {"nova": 5})["nova"], 5)


class RespostaIlegivelDoModelo(unittest.TestCase):
    """Uma chamada paga cuja resposta não se consegue ler não pode desaparecer.

    O `decidir()` acumula o que a chamada gastou e só depois interpreta a
    resposta. Quando ela vem truncada, o `json.loads` levantava e o gasto morria
    com a exceção -- mas a chamada tinha saído da conta na mesma, e a fatura é
    mensal e agregada.

    O que se grava, e onde, tem de respeitar uma distinção que o contrato
    `situacao/1` acabou de fazer: **uma chamada provocada por um email continua
    a ser consumo de email**, mesmo quando a resposta veio ilegível. Contá-la
    como ferramenta punha duas contas erradas ao mesmo tempo -- a dos emails
    curta, a das ferramentas comprida.
    """

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.con = abrir_db(Path(self.tmp.name) / "t.db")
        self.addCleanup(self.con.close)
        self.cfg = cfg(modelo="claude-sonnet-5", fornecedor_ia="anthropic")

    # O que um modelo devolve quando a resposta é cortada a meio: JSON que
    # começa bem e não fecha. É o caso real visto em produção a 20/08/2026.
    TRUNCADA = '{"acao": "rascunhar", "motivo": "sim", "corpo": "Olá, Ana,'

    def _cliente(self, texto: str, uso: dict | None = None) -> object:
        """Um dublê que devolve texto cru e um uso não-zero. O ClienteFalso
        devolve dicionários já feitos, e o que aqui interessa é precisamente o
        texto não ser interpretável."""
        gasto = uso or {"entrada": 1_000_000, "saida": 40, "cache_escrita": 0,
                        "cache_leitura": 0, "latencia_ms": 900}

        class Duble:
            modelo = "claude-sonnet-5"

            def responder(self, **kw):
                return texto, dict(gasto)

        return Duble()

    def _consumo(self) -> list[tuple]:
        return self.con.execute(
            "SELECT ferramenta, origem, chamadas, custo_estimado, entrada "
            "FROM consumo ORDER BY id").fetchall()

    # ── 1 e 2 · o uso sobrevive à exceção ────────────────────────────────
    def test_a_excecao_transporta_o_uso_ja_pago(self) -> None:
        with self.assertRaises(RespostaIlegivel) as erro:
            decidir(self._cliente(self.TRUNCADA), self.cfg, "prompt", msg(), "", "")
        self.assertEqual(erro.exception.uso["entrada"], 1_000_000)
        self.assertEqual(erro.exception.uso["chamadas"], 1)
        self.assertEqual(erro.exception.uso["latencia_ms"], 900)

    def test_continua_a_ser_um_valueerror(self) -> None:
        """Herda de ValueError, que é o que o JSONDecodeError já era: todos os
        `except Exception` e `except ValueError` que existem continuam a
        apanhá-la exatamente como antes."""
        self.assertTrue(issubclass(RespostaIlegivel, ValueError))
        with self.assertRaises(ValueError):
            decidir(self._cliente(self.TRUNCADA), self.cfg, "prompt", msg(), "", "")

    def test_nao_faz_parte_do_contrato_dos_fornecedores(self) -> None:
        """Um adaptador não a levanta nem a conhece. Está no módulo que a
        levanta, e não no protocolo."""
        self.assertNotIn(
            "RespostaIlegivel",
            Path("nucleo/protocolos.py").read_text(encoding="utf-8"))
        for adaptador in ("ia/anthropic.py", "ia/falso.py"):
            with self.subTest(adaptador=adaptador):
                self.assertNotIn("RespostaIlegivel",
                                 Path(adaptador).read_text(encoding="utf-8"))

    # ── 3 e 4 · a mensagem não fica marcada, e continua retentável ───────
    def test_o_email_nao_fica_marcado_como_processado(self) -> None:
        m = msg()
        resultado = processar(m, self.cfg, GraphFalso(), ShopifyFalsa(), self.con,
                              self._cliente(self.TRUNCADA), "prompt", BLOQUEADOS)
        self.assertEqual(resultado, "falhado")
        self.assertFalse(ja_processado(self.con, m["message_id"]),
                         "o email ficou marcado e nunca mais seria tentado")
        self.assertEqual(
            self.con.execute("SELECT COUNT(*) FROM processados").fetchone()[0], 0)

    def test_a_passagem_seguinte_volta_a_tentar_e_consegue(self) -> None:
        """A prova de que continua retentável: a mesma mensagem, com o modelo
        a responder bem à segunda, é decidida normalmente."""
        m = msg()
        processar(m, self.cfg, GraphFalso(), ShopifyFalsa(), self.con,
                  self._cliente(self.TRUNCADA), "prompt", BLOQUEADOS)
        boa = ClienteFalso({"acao": "escalar", "motivo": "x", "corpo": "",
                            "categoria": "OUTRO"})
        resultado = processar(m, self.cfg, GraphFalso(), ShopifyFalsa(), self.con,
                              boa, "prompt", BLOQUEADOS)
        self.assertEqual(resultado, "escalado")
        self.assertTrue(ja_processado(self.con, m["message_id"]))

    def test_o_cursor_nao_avanca_por_causa_de_uma_falha(self) -> None:
        """O cursor_seguro() recua até antes da primeira falhada. Uma linha em
        `processados` teria avançado o cursor -- é a segunda razão para o
        consumo não ir para lá."""
        antes = cursor_atual(self.con)
        processar(msg(), self.cfg, GraphFalso(), ShopifyFalsa(), self.con,
                  self._cliente(self.TRUNCADA), "prompt", BLOQUEADOS)
        self.assertEqual(cursor_atual(self.con), antes)

    # ── 5 e 6 · a categoria certa ────────────────────────────────────────
    def test_o_gasto_fica_gravado_como_consumo_de_email(self) -> None:
        processar(msg(), self.cfg, GraphFalso(), ShopifyFalsa(), self.con,
                  self._cliente(self.TRUNCADA), "prompt", BLOQUEADOS)
        [(ferramenta, origem, chamadas, custo, entrada)] = self._consumo()
        self.assertEqual(ferramenta, "email.resposta-ilegivel")
        self.assertEqual(origem, "email")
        self.assertEqual(chamadas, 1)
        self.assertEqual(entrada, 1_000_000)
        # 1M de entrada a 3,00 $/M mais 40 de saida a 15,00 $/M.
        self.assertAlmostEqual(custo, 3.0006)

    def test_nao_aparece_na_conta_das_ferramentas(self) -> None:
        """A metade do finding que a revisão levantou: contá-la como ferramenta
        punha a conta das ferramentas artificialmente alta."""
        processar(msg(), self.cfg, GraphFalso(), ShopifyFalsa(), self.con,
                  self._cliente(self.TRUNCADA), "prompt", BLOQUEADOS)
        self.assertEqual(consumo_por_ferramenta(self.con), [],
                         "uma chamada de email apareceu como ferramenta")

    def test_aparece_na_conta_dos_emails(self) -> None:
        processar(msg(), self.cfg, GraphFalso(), ShopifyFalsa(), self.con,
                  self._cliente(self.TRUNCADA), "prompt", BLOQUEADOS)
        emails = custo_dos_emails(self.con)
        self.assertEqual(emails["chamadas"], 1)
        self.assertAlmostEqual(emails["custo"], 3.0006)
        # E fica dito que essa chamada não produziu decisão nenhuma: um email
        # cuja resposta se leu e um cuja resposta se perdeu contam os dois para
        # o custo, e só o primeiro conta para o que o assistente fez.
        self.assertEqual(emails["emails"], 0)
        self.assertEqual(emails["chamadas_sem_decisao"], 1)

    def test_as_tres_contagens_do_contrato_batem_certo(self) -> None:
        """chamadas_de_email + chamadas_de_ferramentas == chamadas_total, com
        uma resposta ilegível pelo meio."""
        registar(self.con, msg(message_id="<bom@x>"), "rascunhar", "x", "corpo",
                 modelo="claude-sonnet-5", fornecedor_modelo="anthropic",
                 uso={"entrada": 10, "chamadas": 1})
        registar_consumo(self.con, "aquecer", self.cfg, {"entrada": 5})
        processar(msg(message_id="<mau@x>"), self.cfg, GraphFalso(), ShopifyFalsa(),
                  self.con, self._cliente(self.TRUNCADA), "prompt", BLOQUEADOS)

        d = situacao.situacao(cfg(db=Path(self.tmp.name) / "t.db"))
        custo = d["custo"]
        self.assertEqual(custo["chamadas_de_email"], 2)      # o bom + o ilegível
        self.assertEqual(custo["chamadas_de_ferramentas"], 1)  # o aquecimento
        self.assertEqual(custo["chamadas_total"], 3)
        self.assertEqual(
            custo["chamadas_de_email"] + custo["chamadas_de_ferramentas"],
            custo["chamadas_total"])

    # ── 7 · as ferramentas ───────────────────────────────────────────────
    def test_uma_ferramenta_preserva_o_uso_das_chamadas_anteriores(self) -> None:
        """Numa ferramenta, a mesma falha é consumo de ferramenta: foi uma
        corrida do eval que a provocou, não um email."""
        total: dict = {}
        somar_uso(total, {"entrada": 100, "chamadas": 1})
        try:
            decidir(self._cliente(self.TRUNCADA), self.cfg, "prompt", msg(), "", "")
        except RespostaIlegivel as exc:
            somar_uso(total, exc.uso)
        self.assertEqual(total["chamadas"], 2)
        self.assertEqual(total["entrada"], 1_000_100)

    def test_o_eval_soma_o_uso_de_um_caso_que_falhou(self) -> None:
        total: dict = {}
        caso = {"id": "x", "email": {"from": "cliente@fora.example",
                                     "from_name": "C", "subject": "Olá",
                                     "to": ["{mailbox}"], "body": "Bom dia"},
                "expect": "rascunhar"}
        obtido, etapa, _detalhe = avaliar(
            caso, self.cfg, BLOQUEADOS, self._cliente(self.TRUNCADA), "prompt",
            Path("lojas/exemplo/fixtures"), total)
        self.assertEqual(etapa, "modelo")
        self.assertEqual(total.get("chamadas"), 1)
        self.assertEqual(total.get("entrada"), 1_000_000)

    # ── 9 · o caminho normal fica igual ──────────────────────────────────
    def test_com_json_valido_nada_muda(self) -> None:
        """A decisão, o `_uso` e a ausência de linha no consumo: tudo como
        antes de esta exceção existir."""
        boa = {"acao": "rascunhar", "motivo": "porque sim", "corpo": "Olá,",
               "categoria": "OUTRO"}
        cliente = self._cliente(json.dumps(boa))
        decisao = decidir(cliente, self.cfg, "prompt", msg(), "", "")
        self.assertEqual(decisao["acao"], "rascunhar")
        self.assertEqual(decisao["motivo"], "porque sim")
        self.assertEqual(decisao["_uso"]["chamadas"], 1)
        self.assertEqual(decisao["_uso"]["entrada"], 1_000_000)

    def test_uma_passagem_normal_nao_grava_consumo_de_email(self) -> None:
        processar(msg(), self.cfg, GraphFalso(), ShopifyFalsa(), self.con,
                  ClienteFalso({"acao": "escalar", "motivo": "x", "corpo": "",
                                "categoria": "OUTRO"}),
                  "prompt", BLOQUEADOS)
        self.assertEqual(self._consumo(), [],
                         "uma decisão normal criou uma linha de consumo")

    # ── retrocompatibilidade da coluna ───────────────────────────────────
    def test_uma_base_com_consumo_sem_origem_ganha_a_coluna(self) -> None:
        """As linhas antigas são lidas como ferramenta -- que é o que todas
        eram, porque esta era a única origem que existia."""
        antiga = Path(self.tmp.name) / "antiga.db"
        con = sqlite3.connect(antiga)
        con.executescript(
            "CREATE TABLE meta (chave TEXT PRIMARY KEY, valor TEXT);"
            "CREATE TABLE processados (message_id TEXT PRIMARY KEY, em TEXT);"
            "CREATE TABLE consumo (id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " em TEXT NOT NULL, ferramenta TEXT NOT NULL, fornecedor_modelo TEXT,"
            " modelo TEXT, entrada INTEGER, saida INTEGER, cache_escrita INTEGER,"
            " cache_leitura INTEGER, chamadas INTEGER, latencia_ms INTEGER,"
            " custo_estimado REAL, regime TEXT);"
            "INSERT INTO consumo (em, ferramenta, chamadas, custo_estimado)"
            " VALUES ('2026-09-01T10:00:00Z', 'aquecer', 3, 0.5);")
        con.commit()
        con.close()

        migrada = abrir_db(antiga)
        self.addCleanup(migrada.close)
        colunas = {l[1] for l in migrada.execute("PRAGMA table_info(consumo)")}
        self.assertIn("origem", colunas)
        [(ferramenta, chamadas, *_)] = consumo_por_ferramenta(migrada)
        self.assertEqual((ferramenta, chamadas), ("aquecer", 3))
        self.assertEqual(consumo_de_email(migrada)["chamadas"], 0)


class NenhumaChamadaPerdida(unittest.TestCase):
    """A guarda que fecha a porta a esta classe de defeito voltar.

    Oito dos nove sítios que chamavam o modelo deitavam fora o `uso`, e a razão
    por que isso passou meses despercebido é que não falha nada: a chamada
    funciona, a ferramenta imprime o que tinha a imprimir, e o custo
    desaparece. Só se descobre a olhar para uma fatura agregada e a tentar
    dividi-la por lojas -- que é precisamente o que não se consegue fazer
    depois.

    Uma chamada nova ao modelo que se esqueça de gravar é a mesma falha outra
    vez. Isto lê o repositório e conta-as, como o EnvioPorLoja faz à allowlist
    do deploy e o SqlNumSitioSo ao SQL.
    """

    # Quem regista o consumo, de uma forma ou de outra.
    GRAVAM = ("registar_consumo", "registar_consumo_se_houver_base")

    # A única excepção, e tem de continuar a ser: o motor devolve o `_uso` a
    # quem o chamou, e é a passagem que o grava na linha do email -- em
    # `processados`, com o message_id, que é onde o custo de uma decisão sobre
    # uma mensagem pertence. Ver test_o_motor_devolve_o_uso_a_quem_chamou.
    DEVOLVEM = ("nucleo/modelo.py",)

    def _modulos(self) -> list[Path]:
        raiz = Path(".")
        ficheiros = [p for p in raiz.glob("*.py")]
        for pacote in ("nucleo", "correio", "comercio", "ia", "admissao", "deploy"):
            ficheiros += list((raiz / pacote).glob("*.py"))
        return [p for p in ficheiros if p.name != "test_assistente.py"]

    def _chama(self, arvore: ast.AST, nome: str) -> bool:
        """As duas formas. `a.decidir(...)` é um Attribute, mas a passagem faz
        `from nucleo.modelo import decidir` e chama-o pelo nome -- e uma
        ferramenta nova pode fazer o mesmo."""
        for n in ast.walk(arvore):
            if not isinstance(n, ast.Call):
                continue
            if isinstance(n.func, ast.Attribute) and n.func.attr == nome:
                return True
            if isinstance(n.func, ast.Name) and n.func.id == nome:
                return True
        return False

    def _chama_o_modelo(self, arvore: ast.AST) -> bool:
        """O `responder` do protocolo de IA, e só ele.

        O protocolo é keyword-only (`ia/anthropic.py`: `def responder(self, *,
        sistema, texto, ...)`), por isso toda a chamada ao modelo leva
        `texto=` ou `sistema=`. Exigir a assinatura é o que separa a chamada
        ao modelo do `Ficha.responder` da admissão, que grava uma resposta na
        ficha e nunca fala com o modelo -- procurar só o nome punha os dois
        no mesmo saco.
        """
        for n in ast.walk(arvore):
            if not isinstance(n, ast.Call):
                continue
            func = n.func
            e_responder = (
                isinstance(func, ast.Attribute) and func.attr == "responder"
            ) or (isinstance(func, ast.Name) and func.id == "responder")
            if e_responder and any(k.arg in ("texto", "sistema") for k in n.keywords):
                return True
        return False

    def test_quem_chama_o_modelo_grava_o_que_gastou(self) -> None:
        vistos = []
        for caminho in self._modulos():
            origem = caminho.read_text(encoding="utf-8")
            arvore = ast.parse(origem, str(caminho))
            if not self._chama_o_modelo(arvore):
                continue
            relativo = caminho.as_posix()
            vistos.append(relativo)
            if relativo in self.DEVOLVEM:
                continue
            with self.subTest(modulo=relativo):
                # **Chamadas, e não presença textual.** A versão anterior
                # procurava a palavra `registar_consumo` no ficheiro, e um
                # comentário a dizer "isto não grava consumo" passava no teste.
                self.assertTrue(
                    any(self._chama(arvore, g) for g in self.GRAVAM),
                    f"{relativo} chama o modelo e não grava o consumo. "
                    "Ou grava, ou entra no DEVOLVEM com a razão escrita.")
        # Se um dia ninguém chamar o modelo, é porque a procura deixou de
        # funcionar -- e um teste que não vê nada passa sempre.
        self.assertGreater(len(vistos), 3, f"só encontrei {vistos}")

    def test_quem_decide_grava_o_que_a_decisao_gastou(self) -> None:
        """O mesmo do outro lado: o decidir() embrulha a chamada, e quem o usa
        recebe o `_uso` no resultado. Esquecê-lo perde a corrida inteira."""
        for caminho in self._modulos():
            origem = caminho.read_text(encoding="utf-8")
            arvore = ast.parse(origem, str(caminho))
            if not self._chama(arvore, "decidir"):
                continue
            relativo = caminho.as_posix()
            with self.subTest(modulo=relativo):
                self.assertTrue(
                    any(self._chama(arvore, g) for g in self.GRAVAM)
                    or self._chama(arvore, "registar"),
                    f"{relativo} chama o decidir() e não grava o consumo")

    def test_uma_corrida_interrompida_nao_perde_o_que_ja_pagou(self) -> None:
        """As ferramentas de várias chamadas acumulam o consumo e gravam-no no
        fim. Um Ctrl-C ou um erro a ir buscar o email seguinte perdia o custo
        de todas as chamadas já pagas até aí -- e o dinheiro já tinha saído.

        A gravação passa a estar num `finally`. Isto lê o código: um `finally`
        que se perca numa reescrita não dá erro nenhum, dá silêncio.
        """
        for ficheiro in ("eval.py", "reprocessar.py", "medir_deriva.py"):
            with self.subTest(ferramenta=ficheiro):
                arvore = ast.parse(Path(ficheiro).read_text(encoding="utf-8"))
                protegidas = [
                    no for no in ast.walk(arvore)
                    if isinstance(no, ast.Try) and no.finalbody
                    and any(self._chama(ast.Module(body=no.finalbody, type_ignores=[]), g)
                            for g in self.GRAVAM)
                ]
                self.assertTrue(
                    protegidas,
                    f"{ficheiro} grava o consumo fora de um finally: uma "
                    "corrida interrompida perde o que já pagou")

    def test_o_motor_devolve_o_uso_a_quem_chamou(self) -> None:
        """A excepção só é válida enquanto isto for verdade."""
        origem = Path("nucleo/modelo.py").read_text(encoding="utf-8")
        self.assertIn('resultado["_uso"] = uso', origem)

    def test_a_passagem_grava_esse_uso_na_linha_do_email(self) -> None:
        origem = Path("passagem.py").read_text(encoding="utf-8")
        self.assertIn('"uso": decisao.get("_uso")', origem)

    def test_o_motor_tambem_devolve_o_uso_quando_nao_ha_decisao(self) -> None:
        """A excepção do DEVOLVEM tem duas metades, e a segunda é a que faltava:
        quando há decisão, o `_uso` vai no resultado; quando a resposta não se
        consegue ler, vai na excepção. Sem as duas, a excepção deste teste
        deixava de ser verdadeira metade das vezes -- precisamente as vezes em
        que se perdia dinheiro."""
        origem = Path("nucleo/modelo.py").read_text(encoding="utf-8")
        self.assertIn("raise RespostaIlegivel(exc, uso)", origem)
        # E quem chama grava-o, em vez de o deitar fora com a excepção.
        self.assertIn("isinstance(exc, RespostaIlegivel)",
                      Path("passagem.py").read_text(encoding="utf-8"))
        for ferramenta in ("eval.py", "reprocessar.py", "medir_deriva.py"):
            with self.subTest(ferramenta=ferramenta):
                self.assertIn("RespostaIlegivel",
                              Path(ferramenta).read_text(encoding="utf-8"))


class CustoTotalDaLoja(unittest.TestCase):
    """O painel tem de responder "quanto custou esta loja", e não "quanto
    custaram os emails desta loja".

    São coisas diferentes e leem-se de maneiras diferentes: a parcela dos
    emails escala com o volume que o lojista recebe, a das ferramentas escala
    com o que nós fizermos à loja. Somadas sem distinção, uma tarde a afinar o
    prompt parecia um mês de tráfego.
    """

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "t.db"
        self.con = abrir_db(self.db)
        self.addCleanup(self.con.close)

    def _correr(self) -> str:
        saida = io.StringIO()
        with patch.object(metricas.a, "carregar_config",
                          lambda *a, **k: cfg(db=self.db)), \
             patch.object(metricas.a, "abrir_db_existente", lambda c: self.con), \
             contextlib.redirect_stdout(saida):
            metricas.main(["--tudo"])
        return saida.getvalue()

    def test_o_total_soma_as_duas_parcelas(self) -> None:
        registar(self.con, msg(), "rascunhar", "x", "corpo",
                 modelo="claude-sonnet-5", fornecedor_modelo="anthropic",
                 uso={"entrada": 1_000_000, "chamadas": 1})
        registar_consumo(self.con, "aquecer",
                         cfg(modelo="claude-sonnet-5", fornecedor_ia="anthropic"),
                         {"entrada": 1_000_000})
        texto = self._correr()
        self.assertIn("TOTAL DA LOJA", texto)
        self.assertIn("$6.00", texto)
        self.assertIn("emails $3.00 + ferramentas $3.00", texto)

    def test_as_ferramentas_aparecem_uma_a_uma(self) -> None:
        """Saber que se gastou não chega: interessa saber em quê. O
        aquecimento que corre sozinho e uma corrida do eval não têm a mesma
        resposta."""
        registar_consumo(self.con, "aquecer", cfg(), {"entrada": 1_000})
        registar_consumo(self.con, "eval", cfg(), {"entrada": 9_000}, chamadas=12)
        texto = self._correr()
        self.assertIn("aquecer", texto)
        self.assertIn("eval", texto)
        self.assertIn("12 chamada(s)", texto)

    def test_sem_consumo_nenhum_diz_que_nao_ha_e_nao_rebenta(self) -> None:
        registar(self.con, msg(), "saltar", "newsletter", "")
        texto = self._correr()
        self.assertIn("Ferramentas: sem consumo gravado", texto)

    def test_uma_resposta_ilegivel_conta_como_email_e_nao_como_ferramenta(self) -> None:
        """O painel tem de pôr esta chamada do lado certo. Uma loja cujo único
        gasto foi uma resposta que não se conseguiu ler dizia "Sem registos
        nesta janela" -- o custo existia e não aparecia em lado nenhum."""
        registar_consumo(self.con, "email.resposta-ilegivel",
                         cfg(modelo="claude-sonnet-5", fornecedor_ia="anthropic"),
                         {"entrada": 1_000_000}, origem="email")
        texto = self._correr()
        self.assertIn("respostas ilegíveis", texto)
        self.assertIn("TOTAL DA LOJA", texto)
        self.assertIn("emails $3.00 + ferramentas $0.00", texto)
        self.assertNotIn("Sem registos nesta janela", texto)

    def test_uma_loja_so_com_ferramentas_ainda_da_total(self) -> None:
        """O caso de uma loja em dry-run: o aquecimento já corre, os emails
        ainda não chegam ao modelo. O custo existe na mesma."""
        registar(self.con, msg(), "saltar", "newsletter", "")
        registar_consumo(self.con, "aquecer",
                         cfg(modelo="claude-sonnet-5", fornecedor_ia="anthropic"),
                         {"entrada": 1_000_000})
        texto = self._correr()
        self.assertIn("TOTAL DA LOJA", texto)
        self.assertIn("emails $0.00 + ferramentas $3.00", texto)


class CompararGravado(unittest.TestCase):
    """medir_deriva.py --comparar-gravado -- o corpo tal como foi escrito na
    altura, nunca regenerado, contra a resposta real. Não chama o Claude."""

    def setUp(self) -> None:
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.con = abrir_db(Path(pasta.name) / "t.db")
        self.addCleanup(self.con.close)

    def _semear(self, message_id: str, corpo: str, acao: str = "rascunhar") -> None:
        m = msg(message_id=message_id)
        registar(self.con, m, acao, "sabia responder", corpo)

    def _correr(self, graph, incluir_escalados=False, limite=0, so_numero=True) -> str:
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            comparar_gravado(graph, cfg(), self.con, incluir_escalados, limite, so_numero)
        return saida.getvalue()

    def _msg_falsa(self, message_id: str, conversation_id: str, recebido: str) -> dict:
        return {
            "id": "AAMk-1", "internetMessageId": message_id,
            "conversationId": conversation_id, "subject": "Duvida",
            "from": {"emailAddress": {"address": "cliente@cliente.example"}},
            "receivedDateTime": recebido,
        }

    def _resposta_loja(self, recebido: str, corpo_html: str) -> dict:
        return {"value": [{
            "from": {"emailAddress": {"address": CAIXA}},
            "receivedDateTime": recebido,
            "body": {"content": corpo_html},
        }]}

    def test_compara_corpo_gravado_com_resposta_real(self) -> None:
        self._semear("<a@x>", "Texto que a IA escreveu.")
        graph = GraphFalso(pedir_respostas={
            "<a@x>": {"value": [self._msg_falsa("<a@x>", "conv-1", "2026-08-20T10:00:00Z")]},
            "conv-1": self._resposta_loja(
                "2026-08-20T15:00:00Z", "<p>Texto que a IA escreveu.</p>"
            ),
        })
        saida = self._correr(graph)
        self.assertIn("1 email(is) com resposta real", saida)
        self.assertIn("100%", saida)

    def test_resposta_editada_da_semelhanca_baixa(self) -> None:
        self._semear("<a@x>", "Texto original da IA, bem diferente.")
        graph = GraphFalso(pedir_respostas={
            "<a@x>": {"value": [self._msg_falsa("<a@x>", "conv-1", "2026-08-20T10:00:00Z")]},
            "conv-1": self._resposta_loja(
                "2026-08-20T15:00:00Z", "<p>Resposta totalmente reescrita pelo lojista.</p>"
            ),
        })
        saida = self._correr(graph)
        self.assertNotIn("100%", saida)

    def test_mostra_o_texto_quando_nao_e_so_numero(self) -> None:
        self._semear("<a@x>", "Texto original.")
        graph = GraphFalso(pedir_respostas={
            "<a@x>": {"value": [self._msg_falsa("<a@x>", "conv-1", "2026-08-20T10:00:00Z")]},
            "conv-1": self._resposta_loja("2026-08-20T15:00:00Z", "<p>Texto original.</p>"),
        })
        saida = self._correr(graph, so_numero=False)
        self.assertIn("[O QUE A IA ESCREVEU NA ALTURA]", saida)
        self.assertIn("[O QUE FOI REALMENTE ENVIADO]", saida)

    def test_sem_resposta_ainda_visivel_nao_entra_na_comparacao(self) -> None:
        self._semear("<a@x>", "Texto.")
        graph = GraphFalso(pedir_respostas={
            "<a@x>": {"value": [self._msg_falsa("<a@x>", "conv-1", "2026-08-20T10:00:00Z")]},
            "conv-1": {"value": []},
        })
        saida = self._correr(graph)
        self.assertIn("0 email(is) com resposta real", saida)
        self.assertIn("1 sem resposta ainda visível", saida)

    def test_escalados_de_fora_por_omissao(self) -> None:
        self._semear("<a@x>", "Texto rascunhado.", acao="rascunhar")
        self._semear("<b@x>", "Resumo do dossiê.", acao="escalar")
        graph = GraphFalso(pedir_respostas={
            "<a@x>": {"value": [self._msg_falsa("<a@x>", "conv-1", "2026-08-20T10:00:00Z")]},
            "conv-1": self._resposta_loja("2026-08-20T15:00:00Z", "<p>Texto rascunhado.</p>"),
        })
        saida = self._correr(graph)
        self.assertIn("1 email(is) com resposta real", saida)

    def test_sem_nenhum_email_gravado_sai_com_erro(self) -> None:
        graph = GraphFalso()
        with self.assertRaises(SystemExit):
            comparar_gravado(graph, cfg(), self.con, False, 0, True)


class ContextoQueFalha(unittest.TestCase):
    """medir_deriva.py: o histórico do fio e a encomenda que não se leem
    deixam o caso correr sem esse contexto, como sempre -- mas contados, para
    o resumo dizer quantos rascunhos foram regenerados com menos do que
    deviam."""

    ENCOMENDA = {
        "id": 1, "name": "#21910", "email": "cliente@cliente.example",
        "created_at": "2026-09-01T10:00:00Z", "financial_status": "paid",
        "fulfillment_status": None, "total_price": "39.90", "currency": "EUR",
        "line_items": [{"title": "Camisola", "quantity": 1}],
    }
    FIO = [{"de": "cliente@cliente.example", "em": "2026-08-13 14:01",
            "texto": "já tem novidade?"}]

    def _caso(self) -> dict:
        return msg(assunto="Encomenda #21910")

    def test_historico_que_falha_conta_e_o_caso_segue_sem_ele(self) -> None:
        falhas: Counter[str] = Counter()
        historico, dados = contexto_do_caso(
            GraphFalso(historico=RuntimeError("Graph 500")),
            ShopifyFalsa(por_numero=[self.ENCOMENDA]), cfg(), self._caso(), falhas)
        self.assertEqual(historico, "")
        self.assertIn("#21910", dados)
        self.assertEqual(falhas, Counter(historico=1))

    def test_encomenda_que_falha_conta_e_o_caso_segue_sem_ela(self) -> None:
        falhas: Counter[str] = Counter()
        historico, dados = contexto_do_caso(
            GraphFalso(historico=self.FIO), ShopifyFalsa(rebenta=True),
            cfg(), self._caso(), falhas)
        self.assertIn("já tem novidade?", historico)
        self.assertEqual(dados, "")
        self.assertEqual(falhas, Counter(encomenda=1))

    def test_as_duas_falham_e_contam_cada_uma(self) -> None:
        falhas: Counter[str] = Counter()
        for _ in range(2):
            contexto_do_caso(
                GraphFalso(historico=RuntimeError("Graph 500")),
                ShopifyFalsa(rebenta=True), cfg(), self._caso(), falhas)
        self.assertEqual(falhas, Counter(historico=2, encomenda=2))

    def test_sem_falhas_nada_se_conta(self) -> None:
        falhas: Counter[str] = Counter()
        historico, dados = contexto_do_caso(
            GraphFalso(historico=self.FIO), ShopifyFalsa(por_numero=[self.ENCOMENDA]),
            cfg(), self._caso(), falhas)
        self.assertTrue(historico)
        self.assertTrue(dados)
        self.assertEqual(sum(falhas.values()), 0)
        self.assertEqual(linhas_de_falhas(falhas), [])

    def test_encomenda_que_nao_existe_nao_e_uma_falha(self) -> None:
        """A consulta correu e não achou nada: é uma resposta, não um erro."""
        falhas: Counter[str] = Counter()
        contexto_do_caso(GraphFalso(), ShopifyFalsa(), cfg(), self._caso(), falhas)
        self.assertEqual(sum(falhas.values()), 0)

    def test_o_resumo_diz_quantos_e_porque_sem_nomes(self) -> None:
        linhas = linhas_de_falhas(Counter(historico=3, encomenda=1))
        self.assertEqual(linhas, [
            "3 casos sem o histórico do fio (a consulta falhou)",
            "1 caso sem os dados da encomenda (a consulta falhou)",
        ])

    def test_o_resumo_so_mostra_o_que_falhou(self) -> None:
        self.assertEqual(linhas_de_falhas(Counter(encomenda=2)),
                         ["2 casos sem os dados da encomenda (a consulta falhou)"])
        self.assertEqual(linha_de_falhas(0, "o que for"), "")


class RecolherSemLeitura(unittest.TestCase):
    """aprender.py: um caso cuja resposta real não se lê continua a saltar,
    mas fica contado para o resumo o dizer."""

    class _GraphQueFalhaNoFio(CorreioFalso):
        """Falha só a procura da resposta real, não a do email."""

        def _pedir(self, metodo, url, **kw):
            if "conv-falha" in str((kw.get("params") or {}).get("$filter", "")):
                raise RuntimeError("Graph 500")
            return super()._pedir(metodo, url, **kw)

    def setUp(self) -> None:
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.con = abrir_db(Path(pasta.name) / "t.db")
        self.addCleanup(self.con.close)

    @staticmethod
    def _email(message_id: str, conversation_id: str) -> dict:
        return {"value": [{
            "id": "AAMk-1", "internetMessageId": message_id,
            "conversationId": conversation_id, "subject": "Duvida",
            "from": {"emailAddress": {"address": "cliente@cliente.example"}},
            "receivedDateTime": "2026-08-20T10:00:00Z",
        }]}

    def _semear(self, message_id: str, conversation_id: str) -> None:
        registar(self.con, msg(message_id=message_id, conversation_id=conversation_id),
                 "rascunhar", "sabia responder", "Texto que a IA escreveu.")

    def _graph(self) -> Graph:
        return self._GraphQueFalhaNoFio(pedir_respostas={
            "<a@x>": self._email("<a@x>", "conv-falha"),
            "<b@x>": self._email("<b@x>", "conv-ok"),
            "conv-ok": {"value": [{
                "from": {"emailAddress": {"address": CAIXA}},
                "receivedDateTime": "2026-08-20T15:00:00Z",
                "body": {"content": "<p>Resposta totalmente reescrita pelo lojista.</p>"},
            }]},
        })

    def test_caso_que_falha_salta_e_conta(self) -> None:
        self._semear("<a@x>", "conv-falha")
        self._semear("<b@x>", "conv-ok")
        casos, sem_leitura = recolher(self._graph(), cfg(), self.con, False)
        self.assertEqual(sem_leitura, 1)
        self.assertEqual([c["message_id"] for c in casos], ["<b@x>"])

    def test_sem_falhas_conta_zero(self) -> None:
        self._semear("<b@x>", "conv-ok")
        casos, sem_leitura = recolher(self._graph(), cfg(), self.con, False)
        self.assertEqual(sem_leitura, 0)
        self.assertEqual(len(casos), 1)

    def test_resposta_ausente_nao_e_uma_falha(self) -> None:
        """Sem resposta ainda visível a consulta correu bem: continua a saltar
        em silêncio, como antes."""
        self._semear("<c@x>", "conv-vazia")
        graph = self._GraphQueFalhaNoFio(pedir_respostas={
            "<c@x>": self._email("<c@x>", "conv-vazia"),
            "conv-vazia": {"value": []},
        })
        casos, sem_leitura = recolher(graph, cfg(), self.con, False)
        self.assertEqual((casos, sem_leitura), ([], 0))

    def test_o_aviso_diz_quantos_e_porque_e_some_quando_nao_ha(self) -> None:
        self.assertEqual(aviso_sem_leitura(3),
                         "3 casos sem a resposta real do lojista (a consulta falhou)")
        self.assertEqual(aviso_sem_leitura(1),
                         "1 caso sem a resposta real do lojista (a consulta falhou)")
        self.assertEqual(aviso_sem_leitura(0), "")


class AnalisarBase(unittest.TestCase):
    """verificar_kb.py: só a parte que não precisa de rede -- montar o pedido
    e interpretar a resposta. Confirmar se o Claude acha mesmo boas
    contradições exige uma chamada real, fora do que testes automáticos
    cobrem."""

    def test_sem_contradicoes_devolve_lista_vazia(self) -> None:
        cliente = ClienteFalso({"contradicoes": []})
        self.assertEqual(analisar_base(cliente, cfg(), "# base\nregra unica"), [])

    def test_contradicoes_chegam_tal_e_qual(self) -> None:
        achado = {"contradicoes": [
            {"documentos": "a.md > X e b.md > Y", "descricao": "dizem coisas diferentes",
             "gravidade": "alta"},
        ]}
        cliente = ClienteFalso(achado)
        resultado = analisar_base(cliente, cfg(), "# base")
        self.assertEqual(resultado, achado["contradicoes"])

    def test_pedido_leva_a_base_inteira_no_conteudo(self) -> None:
        cliente = ClienteFalso({"contradicoes": []})
        analisar_base(cliente, cfg(), "REGRA-MUITO-ESPECIFICA-DE-TESTE")
        self.assertIn("REGRA-MUITO-ESPECIFICA-DE-TESTE",
                       cliente.pedidos[0]["texto"])


class Etiquetas(unittest.TestCase):
    """As etiquetas que o lojista vê na lista de mensagens do Outlook.

    Existem porque, sem elas, todos os casos escalados chegam com a mesma
    marca e não há por onde decidir qual abrir primeiro.
    """

    def test_traduz_a_categoria_para_o_que_ha_a_fazer(self) -> None:
        """"ACAO_SOBRE_ENCOMENDA" não diz nada a quem não escreveu o código."""
        self.assertEqual(etiquetas("ACAO_SOBRE_ENCOMENDA", "nao"),
                         ("Ação na encomenda",))
        self.assertEqual(etiquetas("COMPROMISSO_ANTERIOR", "nao"), ("Já prometido",))

    def test_urgente_acresce_a_do_tipo(self) -> None:
        self.assertEqual(etiquetas("JULGAMENTO_HUMANO", "sim"),
                         ("Decisão", "Urgente"))

    def test_urgente_aceita_o_que_o_modelo_costuma_devolver(self) -> None:
        """O campo é texto livre: o modelo pode responder "sim", "Alto" ou
        "ALTA". Só estes contam como urgente."""
        for valor in ("sim", "SIM", " Sim ", "alto", "alta"):
            self.assertIn(ETIQUETA_URGENTE, etiquetas("JULGAMENTO_HUMANO", valor),
                          f"{valor!r} devia contar como urgente")

    def test_qualquer_outra_coisa_nao_e_urgente(self) -> None:
        """Na dúvida, não urgente: uma etiqueta que aparece de mais deixa de
        querer dizer alguma coisa."""
        for valor in ("", "nao", "não", "medio", "baixo", "talvez", "true"):
            self.assertNotIn(ETIQUETA_URGENTE, etiquetas("JULGAMENTO_HUMANO", valor),
                             f"{valor!r} não devia contar como urgente")

    def test_outro_nao_gera_etiqueta(self) -> None:
        """Uma etiqueta a dizer "outro" não ajuda a decidir nada."""
        self.assertEqual(etiquetas("OUTRO", "nao"), ())

    def test_outro_urgente_leva_so_a_de_urgencia(self) -> None:
        self.assertEqual(etiquetas("OUTRO", "sim"), (ETIQUETA_URGENTE,))

    def test_categoria_desconhecida_nao_rebenta(self) -> None:
        self.assertEqual(etiquetas("CATEGORIA_QUE_NAO_EXISTE", "nao"), ())

    def test_todas_as_categorias_reais_tem_traducao(self) -> None:
        """Menos "OUTRO", que é deliberadamente omitida."""
        sem_traducao = [c for c in CATEGORIAS if c != "OUTRO" and c not in ETIQUETAS]
        self.assertEqual(sem_traducao, [])

    def test_nenhuma_etiqueta_e_longa_de_mais(self) -> None:
        """Numa linha do Outlook com três etiquetas, o que é comprido corta."""
        for nome in [*ETIQUETAS.values(), ETIQUETA_URGENTE]:
            self.assertLessEqual(len(nome), 20, nome)


class MarcarVarias(unittest.TestCase):
    """O PATCH das categorias manda a lista inteira, por isso marcar duas de
    cada vez a partir da lista original apagava a primeira."""

    class _Stub:
        base = "https://graph.example/v1.0/me"

        def __init__(self) -> None:
            self.pedidos: list[dict] = []

        def _pedir(self, metodo: str, url: str, **kw: object) -> dict:
            self.pedidos.append(dict(kw.get("json") or {}))  # type: ignore[arg-type]
            return {}

        marcar = Graph.marcar

    def test_varias_categorias_num_so_pedido(self) -> None:
        stub = self._Stub()
        m = {"id": "1", "categorias": []}
        stub.marcar(m, "Precisa de humano", "Decisão", "Urgente")
        self.assertEqual(len(stub.pedidos), 1)
        self.assertEqual(stub.pedidos[0]["categories"],
                         ["Precisa de humano", "Decisão", "Urgente"])

    def test_preserva_as_que_ja_la_estavam(self) -> None:
        stub = self._Stub()
        m = {"id": "1", "categorias": ["Etiqueta do lojista"]}
        stub.marcar(m, "Decisão")
        self.assertEqual(stub.pedidos[0]["categories"],
                         ["Etiqueta do lojista", "Decisão"])

    def test_chamadas_seguidas_nao_se_apagam(self) -> None:
        """O erro que a assinatura antiga tinha."""
        stub = self._Stub()
        m = {"id": "1", "categorias": []}
        stub.marcar(m, "Precisa de humano")
        stub.marcar(m, "Urgente")
        self.assertEqual(stub.pedidos[-1]["categories"],
                         ["Precisa de humano", "Urgente"])

    def test_nao_repete_o_que_ja_esta(self) -> None:
        stub = self._Stub()
        m = {"id": "1", "categorias": ["Decisão"]}
        stub.marcar(m, "Decisão")
        self.assertEqual(stub.pedidos, [])

    def test_ignora_vazias(self) -> None:
        stub = self._Stub()
        m = {"id": "1", "categorias": []}
        stub.marcar(m, "Decisão", "")
        self.assertEqual(stub.pedidos[0]["categories"], ["Decisão"])


class Webhook(unittest.TestCase):
    """O Discord recusa texto cru e corta a 2000 caracteres."""

    def test_texto_curto_fica_inteiro(self) -> None:
        self.assertEqual(partir_mensagem("Olá"), ["Olá"])

    def test_texto_vazio_nao_gera_pedacos(self) -> None:
        self.assertEqual(partir_mensagem(""), [])

    def test_corta_entre_paragrafos_e_nao_a_meio_de_um(self) -> None:
        """Um corte cego a 2000 parte uma frase e a mensagem seguinte começa
        em '…encomenda'."""
        blocos = ["A" * 900, "B" * 900, "C" * 900]
        pedacos = partir_mensagem("\n\n".join(blocos), limite=2000)
        self.assertEqual(len(pedacos), 2)
        for pedaco in pedacos:
            self.assertLessEqual(len(pedaco), 2000)
        # Nenhum bloco ficou partido ao meio.
        for bloco in blocos:
            self.assertTrue(any(bloco in p for p in pedacos))

    def test_linha_maior_que_o_limite_e_partida(self) -> None:
        """Sem isto, uma linha gigante ficava por enviar."""
        pedacos = partir_mensagem("X" * 5000, limite=2000)
        self.assertEqual([len(p) for p in pedacos], [2000, 2000, 1000])

    def test_nada_se_perde_no_corte(self) -> None:
        texto = "\n\n".join(f"parágrafo {i} " + "z" * 300 for i in range(20))
        self.assertEqual("".join(partir_mensagem(texto, limite=2000)).replace("\n", ""),
                         texto.replace("\n", ""))


class Aprender(unittest.TestCase):
    """As partes do aprender.py que decidem o que chega à lista do lojista.

    O valor da ferramenta está em não mostrar ruído: se agrupar mal, uma lista
    de quinze divergências não diz por onde começar, que é o problema que ela
    existe para resolver.
    """

    def test_extrai_so_o_que_foi_acrescentado(self) -> None:
        original = "Olá.\n\nVamos verificar internamente.\n\nCumprimentos"
        final = "Olá.\n\nVamos verificar internamente.\n\nLeva até 10 dias úteis.\n\nCumprimentos"
        self.assertIn("10 dias úteis", texto_acrescentado(original, final))

    def test_texto_igual_nao_acrescenta_nada(self) -> None:
        igual = "Olá.\n\nA sua encomenda foi expedida."
        self.assertEqual(texto_acrescentado(igual, igual).strip(), "")

    def test_reescritas_ficam_para_o_limiar(self) -> None:
        """O diff sozinho não distingue uma reescrita de um acrescento: o
        difflib pode devolver uma frase reescrita como inserção. Quem trata
        disso é o LIMIAR_REESCRITA, que abaixo de certa semelhança mostra o
        texto novo inteiro em vez do diff. Este teste trava a relação entre os
        dois limiares -- uma reescrita tem de ser sempre também uma
        divergência, senão nunca chega a ser olhada."""
        self.assertLess(LIMIAR_REESCRITA, LIMIAR_DIVERGENCIA)

    def test_texto_removido_nao_conta_como_acrescento(self) -> None:
        """Interessa o que a pessoa achou que faltava, não o que cortou."""
        original = "Olá.\n\nParágrafo a mais.\n\nCumprimentos"
        final = "Olá.\n\nCumprimentos"
        self.assertEqual(texto_acrescentado(original, final).strip(), "")

    def test_mesmo_padrao_apesar_de_nomes_diferentes(self) -> None:
        """Dois clientes, o mesmo acrescento: é um padrão, não dois casos."""
        self.assertTrue(mesmo_padrao(
            "Olá Maria, o reembolso leva até 10 dias úteis a chegar à conta.",
            "Olá João, o reembolso leva até 10 dias úteis a chegar à conta.",
        ))

    def test_assuntos_diferentes_nao_sao_o_mesmo_padrao(self) -> None:
        self.assertFalse(mesmo_padrao(
            "O reembolso leva até 10 dias úteis a chegar à conta.",
            "Pode enviar a capa para a morada do envelope da transportadora.",
        ))

    def test_agrupa_repeticoes_e_ordena_pelas_mais_vistas(self) -> None:
        casos = [
            {"acrescentado": "o reembolso leva até 10 dias úteis"},
            {"acrescentado": "pode enviar para a morada do envelope"},
            {"acrescentado": "o reembolso leva até 10 dias úteis a chegar"},
            {"acrescentado": "o reembolso leva até 10 dias uteis"},
        ]
        grupos = agrupar(casos)
        self.assertEqual([len(g) for g in grupos], [3, 1])

    def test_caso_unico_continua_a_aparecer(self) -> None:
        """Visto uma vez pode ser ruído, mas esconder não é a solução."""
        grupos = agrupar([{"acrescentado": "algo que só aconteceu uma vez"}])
        self.assertEqual(len(grupos), 1)

    def test_sem_casos_nao_ha_grupos(self) -> None:
        self.assertEqual(agrupar([]), [])

    def test_perguntar_sem_casos_nao_chama_o_modelo(self) -> None:
        cliente = ClienteFalso({"abertura": "", "casos": [], "fecho": ""})
        self.assertEqual(compor_pergunta(cliente, cfg(), []), "")
        self.assertEqual(cliente.pedidos, [])

    def test_pergunta_leva_o_par_completo(self) -> None:
        """Sem os três — o que o cliente perguntou, o que a IA escreveu, o que
        ele enviou — o lojista tem de abrir cada caso para perceber do que se
        trata, que é o trabalho que isto existe para lhe poupar."""
        cliente = ClienteFalso(RESPOSTA_PERGUNTA)
        compor_pergunta(cliente, cfg(), [{
            "assunto": "Re: Encomenda", "vezes": 2,
            "pergunta": "PERGUNTA-DO-CLIENTE",
            "escrito": "TEXTO-DA-IA",
            "enviado": "TEXTO-ENVIADO",
        }])
        conteudo = cliente.pedidos[0]["texto"]
        for esperado in ("PERGUNTA-DO-CLIENTE", "TEXTO-DA-IA", "TEXTO-ENVIADO"):
            self.assertIn(esperado, conteudo)

    def test_pergunta_diz_quantas_vezes_se_repetiu(self) -> None:
        cliente = ClienteFalso(RESPOSTA_PERGUNTA)
        compor_pergunta(cliente, cfg(), [{
            "assunto": "x", "vezes": 3, "pergunta": "p",
            "escrito": "e", "enviado": "n",
        }])
        self.assertIn("3x", cliente.pedidos[0]["texto"])

    def test_pergunta_aguenta_falta_do_email_original(self) -> None:
        """O Graph pode não devolver o email — a mensagem sai na mesma."""
        cliente = ClienteFalso(RESPOSTA_PERGUNTA)
        compor_pergunta(cliente, cfg(), [{
            "assunto": "x", "vezes": 1, "escrito": "e", "enviado": "n",
        }])
        self.assertIn("não disponível", cliente.pedidos[0]["texto"])

    def test_classificar_sem_grupos_nao_chama_o_modelo(self) -> None:
        cliente = ClienteFalso({"grupos": []})
        self.assertEqual(classificar(cliente, cfg(), "# base", []), [])
        self.assertEqual(cliente.pedidos, [])

    def test_classificar_devolve_o_veredito_por_indice(self) -> None:
        achado = {"grupos": [{"indice": 0, "veredito": "saliencia",
                              "onde": "Reembolso", "porque": "já lá está"}]}
        cliente = ClienteFalso(achado)
        saida = classificar(cliente, cfg(), "# base", [[{"acrescentado": "x"}]])
        self.assertEqual(saida, achado["grupos"])

    def test_classificar_leva_a_base_e_os_acrescentos(self) -> None:
        cliente = ClienteFalso({"grupos": []})
        classificar(cliente, cfg(), "REGRA-DE-TESTE",
                    [[{"acrescentado": "ACRESCENTO-DE-TESTE"}]])
        conteudo = cliente.pedidos[0]["texto"]
        self.assertIn("REGRA-DE-TESTE", conteudo)
        self.assertIn("ACRESCENTO-DE-TESTE", conteudo)


class FormatarMensagem(unittest.TestCase):
    """A formatação é código e não instrução ao modelo, para ser sempre a
    mesma. Um registo visual que oscila de dia para dia lê-se pior do que um
    registo feio mas constante."""

    @staticmethod
    def _dados(n: int = 1) -> dict:
        return {
            "abertura": "Três respostas que alteraste.",
            "casos": [{
                "titulo": f"Encomenda #{i}",
                "cliente": f"perguntou {i}",
                "assistente": f"escreveu {i}",
                "enviaste": f"enviaste {i}",
                "pergunta": f"porquê {i}?",
            } for i in range(1, n + 1)],
            "fecho": "Se foi pontual, basta dizeres.",
        }

    def test_cada_caso_e_um_paragrafo_fechado(self) -> None:
        """O partir_mensagem corta entre parágrafos. Com três casos a mensagem
        passa dos 2000 do Discord na mesma (só os links são ~960), mas assim
        parte-se entre casos e nunca a meio de um."""
        saida = formatar_mensagem(self._dados(3), [{"vezes": 1}] * 3)
        blocos = saida.split("\n\n")
        for i in (1, 2, 3):
            um_so = [b for b in blocos if b.startswith(f"{REGUA}\n**{i}** |")]
            self.assertEqual(len(um_so), 1, f"caso {i} não é um bloco fechado")

    def test_repeticao_so_aparece_quando_ha_repeticao(self) -> None:
        uma = formatar_mensagem(self._dados(1), [{"vezes": 1}])
        duas = formatar_mensagem(self._dados(1), [{"vezes": 2}])
        self.assertNotIn("visto", uma)
        self.assertIn("visto 2×", duas)

    def test_link_vai_pelo_codigo_e_so_quando_existe(self) -> None:
        com = formatar_mensagem(
            self._dados(1), [{"vezes": 1, "link": "https://outlook.example/a"}])
        self.assertIn("[abrir o email](https://outlook.example/a)", com)
        self.assertNotIn("abrir o email",
                         formatar_mensagem(self._dados(1), [{"vezes": 1}]))

    def test_quebra_de_linha_num_campo_nao_desalinha(self) -> None:
        dados = self._dados(1)
        dados["casos"][0]["cliente"] = "perguntou\nem duas linhas"
        saida = formatar_mensagem(dados, [{"vezes": 1}])
        self.assertIn("**O cliente** — perguntou em duas linhas", saida)

    def test_parentese_reto_num_campo_nao_parte_o_link(self) -> None:
        """"Re: [URGENTE] fone" fechava a sintaxe do link mascarado a meio."""
        dados = self._dados(1)
        dados["casos"][0]["titulo"] = "Re: [URGENTE] fone"
        saida = formatar_mensagem(
            dados, [{"vezes": 1, "link": "https://outlook.example/a"}])
        self.assertIn("**1** | Re: URGENTE fone", saida)
        self.assertEqual(saida.count("["), 1)

    def test_modelo_a_devolver_menos_casos_do_que_os_dados_nao_rebenta(self) -> None:
        """Se ele saltar um caso, sai a mensagem com os que devolveu -- e não
        um par trocado entre o texto de um caso e o link de outro."""
        saida = formatar_mensagem(self._dados(2), [
            {"vezes": 1, "link": "https://outlook.example/a"},
            {"vezes": 1, "link": "https://outlook.example/b"},
            {"vezes": 1, "link": "https://outlook.example/c"},
        ])
        self.assertIn("https://outlook.example/a", saida)
        self.assertIn("https://outlook.example/b", saida)
        self.assertNotIn("https://outlook.example/c", saida)

    def test_sem_casos_nao_ha_mensagem(self) -> None:
        self.assertEqual(formatar_mensagem({"abertura": "olá", "casos": [],
                                            "fecho": "adeus"}, []), "")
        self.assertEqual(formatar_mensagem({}, []), "")


class SuiteDeTestes(unittest.TestCase):
    """Guarda contra um modo de falha silencioso deste próprio ficheiro."""

    def test_nao_ha_classes_de_teste_com_nome_repetido(self) -> None:
        """Duas classes com o mesmo nome: a segunda apaga a primeira e os
        testes dela desaparecem sem erro nenhum. Aconteceu a 01/09/2026 --
        uma classe nova chamada HistoricoDoFio apagou 8 testes existentes, e
        só se notou porque o total desceu quando devia ter subido."""
        nomes = re.findall(r"^class (\w+)\(unittest\.TestCase\)",
                           Path(__file__).read_text(encoding="utf-8"), re.M)
        repetidos = {n for n in nomes if nomes.count(n) > 1}
        self.assertEqual(repetidos, set(), f"classes de teste repetidas: {repetidos}")


class GraphHistorico(unittest.TestCase):
    """O Graph.historico real, que o GraphFalso substitui por um dublê e por
    isso nunca era exercitado.

    Nome distinto de HistoricoDoFio de propósito: essa testa o
    resumir_historico(), e duas classes com o mesmo nome no mesmo módulo
    fazem a segunda apagar a primeira em silêncio.

    Existe porque o bodyPreview cortava tudo a 255 caracteres fixos, antes de
    o THREAD_CHARS se aplicar. Medido a 01/09/2026: 78 de 80 mensagens batiam
    no limite, e as 37 da própria loja batiam todas. Estes testes travam a
    volta atrás.
    """

    class _Stub:
        base = "https://graph.example/v1.0/me"

        def __init__(self, mensagens: list[dict]) -> None:
            self._mensagens = mensagens
            self.params: dict = {}

        def _pedir(self, metodo: str, url: str, **kw: object) -> dict:
            self.params = dict(kw.get("params") or {})  # type: ignore[arg-type]
            return {"value": self._mensagens}

        historico = Graph.historico

    @staticmethod
    def _msg(texto: str, mid: str = "<outra@x>", de: str = "cliente@example.com") -> dict:
        return {
            "internetMessageId": mid,
            "from": {"emailAddress": {"address": de}},
            "receivedDateTime": "2026-09-01T10:00:00Z",
            "body": {"content": texto},
        }

    def _correr(self, mensagens: list[dict], max_chars: int = 800) -> tuple:
        stub = self._Stub(mensagens)
        saida = stub.historico({"conversation_id": "c1", "message_id": "<eu@x>"},
                               8, max_chars)
        return stub, saida

    def test_pede_o_corpo_e_nao_o_bodypreview(self) -> None:
        """O bodyPreview vem cortado a 255 pelo Graph -- pedir isso era perder
        o fio a meio de uma frase, e nenhum THREAD_CHARS o recuperava."""
        stub, _ = self._correr([self._msg("olá")])
        selecionado = stub.params["$select"]
        self.assertIn("body", selecionado)
        self.assertNotIn("bodyPreview", selecionado)

    def test_le_o_texto_de_dentro_do_corpo(self) -> None:
        _, saida = self._correr([self._msg("<p>Temos duas opções para si</p>")])
        self.assertEqual(saida[0]["texto"], "Temos duas opções para si")

    def test_texto_longo_sobrevive_ao_limite_de_255(self) -> None:
        """O caso que motivou a mudança: uma mensagem da loja com opções."""
        longo = "A" * 600
        _, saida = self._correr([self._msg(longo)])
        self.assertEqual(len(saida[0]["texto"]), 600)

    def test_respeita_o_limite_pedido(self) -> None:
        _, saida = self._correr([self._msg("B" * 900)], max_chars=800)
        self.assertEqual(len(saida[0]["texto"]), 800)

    def test_corpo_em_falta_nao_rebenta(self) -> None:
        sem_corpo = self._msg("x")
        del sem_corpo["body"]
        _, saida = self._correr([sem_corpo])
        self.assertEqual(saida[0]["texto"], "")

    def test_pede_e_devolve_se_a_mensagem_tinha_anexo(self) -> None:
        """Sem isto, um print da loja no fio era invisível e o assistente
        prometia ir buscar o que já tinha sido enviado (visto a 03/09/2026)."""
        com = self._msg("segue o print")
        com["hasAttachments"] = True
        stub, saida = self._correr([com])
        self.assertIn("hasAttachments", stub.params["$select"])
        self.assertTrue(saida[0]["tem_anexos"])

    def test_sem_o_campo_hasattachments_assume_que_nao_havia(self) -> None:
        _, saida = self._correr([self._msg("texto simples")])
        self.assertFalse(saida[0]["tem_anexos"])

    def test_exclui_a_propria_mensagem(self) -> None:
        _, saida = self._correr([
            self._msg("do fio", mid="<outra@x>"),
            self._msg("sou eu", mid="<eu@x>"),
        ])
        self.assertEqual([m["texto"] for m in saida], ["do fio"])


class Aquecer(unittest.TestCase):
    """A decisão de aquecer ou não é o que faz o aquecedor valer a pena: se
    aquecesse sempre, o custo dos ciclos comia a poupança das reescritas."""

    def _base(self, registos: tuple[tuple[str, int], ...],
              aquecido_em: str = "") -> sqlite3.Connection:
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        con.execute("CREATE TABLE processados (em TEXT, chamadas_modelo INTEGER)")
        con.execute("CREATE TABLE meta (chave TEXT PRIMARY KEY, valor TEXT)")
        con.executemany("INSERT INTO processados VALUES (?, ?)", registos)
        if aquecido_em:
            con.execute("INSERT INTO meta VALUES (?, ?)",
                        (CHAVE_ULTIMO_AQUECIMENTO, aquecido_em))
        return con

    def test_silencio_longo_aquece(self) -> None:
        self.assertTrue(deve_aquecer(MINUTOS_ATE_AQUECER))
        self.assertTrue(deve_aquecer(MINUTOS_ATE_AQUECER + 30))

    def test_cache_ainda_quente_nao_aquece(self) -> None:
        self.assertFalse(deve_aquecer(0))
        self.assertFalse(deve_aquecer(MINUTOS_ATE_AQUECER - 1))

    def test_aquece_antes_de_expirar(self) -> None:
        """O TTL é de 60 minutos: aquecer só aos 60 já era tarde."""
        self.assertLess(MINUTOS_ATE_AQUECER, 60)

    def test_sem_registo_nenhum_aquece(self) -> None:
        """Primeiro arranque: não há por onde saber, e a cache está fria."""
        self.assertTrue(deve_aquecer(None))

    def test_conta_minutos_desde_a_ultima_chamada(self) -> None:
        con = self._base((("2026-08-31T10:00:00Z", 1),))
        agora = datetime(2026, 8, 31, 10, 45, 0)
        self.assertAlmostEqual(minutos_desde_ultima_chamada(con, agora), 45.0)

    def test_ignora_emails_que_nao_chegaram_ao_modelo(self) -> None:
        """Um email descartado pela triagem não lê a cache, logo não a renova."""
        con = self._base((
            ("2026-08-31T10:00:00Z", 1),
            ("2026-08-31T10:40:00Z", 0),
        ))
        agora = datetime(2026, 8, 31, 10, 45, 0)
        self.assertAlmostEqual(minutos_desde_ultima_chamada(con, agora), 45.0)

    def test_base_vazia_devolve_none(self) -> None:
        self.assertIsNone(
            minutos_desde_ultima_chamada(self._base(()), datetime(2026, 8, 31))
        )

    def test_aquecimento_anterior_conta_como_leitura(self) -> None:
        """Sem isto, um silêncio longo aquecia a cada passagem do temporizador
        em vez de a cada 40 minutos -- o custo dos ciclos comia a poupança."""
        con = self._base((("2026-08-31T10:00:00Z", 1),),
                         aquecido_em="2026-08-31T10:50:00Z")
        agora = datetime(2026, 8, 31, 11, 0, 0)
        self.assertAlmostEqual(minutos_desde_ultima_chamada(con, agora), 10.0)
        self.assertFalse(deve_aquecer(minutos_desde_ultima_chamada(con, agora)))

    def test_email_real_mais_recente_que_o_aquecimento_manda(self) -> None:
        con = self._base((("2026-08-31T10:50:00Z", 1),),
                         aquecido_em="2026-08-31T10:00:00Z")
        agora = datetime(2026, 8, 31, 11, 0, 0)
        self.assertAlmostEqual(minutos_desde_ultima_chamada(con, agora), 10.0)

    def test_so_aquecimento_sem_emails_conta(self) -> None:
        con = self._base((), aquecido_em="2026-08-31T10:30:00Z")
        agora = datetime(2026, 8, 31, 11, 0, 0)
        self.assertAlmostEqual(minutos_desde_ultima_chamada(con, agora), 30.0)

    def test_data_ilegivel_devolve_none(self) -> None:
        con = self._base((("nao-e-uma-data", 1),))
        self.assertIsNone(minutos_desde_ultima_chamada(con, datetime(2026, 8, 31)))


# ─────────────────────────────────────────────────────────────────────────────
# A rede de segurança da separação em pacotes
#
# Estas duas classes nasceram antes de qualquer código se mexer, e é essa a
# razão de existirem. Cobrem as duas coisas que a reorganização pode partir
# em silêncio: o prompt deixar de ser byte a byte o que era, e o núcleo passar
# a depender do fornecedor de email.
# ─────────────────────────────────────────────────────────────────────────────

# Uma base mínima e fixa, para o molde do prompt poder ser fixado num sha256
# sem que uma edição à knowledge/ o ponha vermelho. A base real muda quase
# todas as semanas; o molde à volta dela não deve mudar nunca sem intenção.
BASE_OURO = '<documento nome="ouro.md">\nRegra de ouro para o teste.\n</documento>'

# A loja com que o molde é montado para efeitos de hash. Tem de ser a de
# exemplo e não uma loja real: os hashes abaixo incluem o nome interpolado.
LOJA_OURO = Path("lojas/exemplo")

# ─────────────────────────────────────────────────────────────────────────
# REGENERADOS UMA VEZ, EM 06/09/2026, DE PROPÓSITO.
#
# Os valores anteriores foram calculados sobre o assistente.py original, em
# a242251, com o nome e os fragmentos de prompt da primeira loja lá dentro.
# Fixavam, portanto, o prompt *dessa loja* — e mantê-los verdes obrigava o
# template a arrastar consigo o nome e a voz de um cliente.
#
# Estes são os hashes do TEMPLATE: o molde de nucleo/prompt.py montado com os
# fragmentos da loja de exemplo e uma base fixa. A partir daqui a regra antiga
# volta a valer inteira -- não se regeneram para pôr o teste verde. Se ficarem
# vermelhos, ou a alteração ao molde era intencional (e aí regenera-se e
# escreve-se porquê no commit) ou partiu-se alguma coisa.
#
# Isto NÃO protege a cache de uma instalação: cada loja tem a sua voz e a sua
# base, e o prefixo dela é outro. Quem protege a cache em produção é a
# impressão digital do deploy/enviar.sh, que compara o prompt local com o que
# está no servidor antes de enviar.
# ─────────────────────────────────────────────────────────────────────────
SHA_MOLDE = "0aad10b6bc76b23800de9b913bffa6722674bb4819e9eec8872c68d04557ae3c"
SHA_PREFIXO = "d046968737ce68512c97a52cecae9ddda38a5b5da9531e6649cee546b175d165"


class PromptByteIdentico(unittest.TestCase):
    """O prompt é um único bloco com cache_control de ~29 mil tokens. Um
    carácter de deriva parte a cache e todos os emails passam a pagar escrita
    (2x entrada) em vez de leitura (0,1x). Nada no sistema alerta para isso:
    a fatura sobe e mais nada. Daí os sha256 fixos."""

    def montar(self, base: str = BASE_OURO) -> str:
        loja = carregar_loja(LOJA_OURO / "loja.toml")
        return montar_prompt(
            loja["loja"]["nome"],
            loja["loja"]["assinatura"],
            base,
            **fragmentos_de(LOJA_OURO / "prompt"),
            limiar_urgencia=loja["politica"]["limiar_urgencia_eur"],
            frequencia_urgente=loja["politica"]["frequencia_urgente"],
        )

    def test_molde_identico_ao_ouro(self) -> None:
        obtido = hashlib.sha256(self.montar().encode("utf-8")).hexdigest()
        self.assertEqual(obtido, SHA_MOLDE)

    def test_prefixo_cacheavel_intacto(self) -> None:
        # 1024 tokens é o mínimo cacheável do Sonnet 5; 4096 caracteres cobrem-no
        # com folga. Se o molde inteiro mudar mas o princípio ficar igual, este
        # teste diz que a parte que a cache lê primeiro está intacta.
        obtido = hashlib.sha256(self.montar()[:4096].encode("utf-8")).hexdigest()
        self.assertEqual(obtido, SHA_PREFIXO)

    def test_a_base_de_uma_loja_a_serio_continua_a_entrar(self) -> None:
        """Não é o molde: é a montagem completa, a partir de uma pasta de
        loja no disco, como a produção a faz."""
        montado = construir_prompt(cfg(knowledge_dir=LOJA_OURO / "knowledge",
                                       prompt_dir=LOJA_OURO / "prompt"))
        self.assertIn("# BASE DE CONHECIMENTO", montado)
        self.assertIn('<documento nome="politicas.md">', montado)
        # E o molde à volta dela não se perdeu pelo caminho. O nome vem da
        # cfg() de teste, que é "A Loja" — o que também prova que o slot
        # {empresa} continua a ser interpolado e não ficou colado a uma loja.
        self.assertIn("# Como a A Loja escreve", montado)


class PromptSemDisco(unittest.TestCase):
    """O motor do prompt recebe conteúdo. Ler ficheiros é da periferia.

    Era o maior obstáculo a mover a knowledge para outro lado -- uma base de
    dados, uma dashboard onde o cliente a edita. Enquanto o carregar_base() e
    o montar_prompt() abrissem ficheiros, essa mudança tocava no motor, que é
    o código sob PromptByteIdentico: o mais caro de mexer em todo o projeto.

    Depois desta separação, o que muda é quem lhes entrega o texto.
    """

    def test_o_prompt_monta_sem_tocar_no_disco(self) -> None:
        """A prova da fronteira: nem uma pasta, nem um Path, nem um ficheiro
        temporário. Só texto."""
        montado = montar_prompt(
            "Loja de Teste", "Equipa",
            carregar_base([("regras.md", "Devoluções em 14 dias.")]),
            voz="Escreve com clareza.", exemplos="Sem exemplos.",
            limiar_urgencia=150, frequencia_urgente="às vezes",
        )
        self.assertIn("Devoluções em 14 dias.", montado)
        self.assertIn("Escreve com clareza.", montado)
        self.assertIn("Loja de Teste", montado)

    def test_a_leitura_do_disco_da_o_mesmo_que_o_conteudo(self) -> None:
        """A fronteira não pode mudar um byte: o prefixo em cache é comparado
        byte a byte, e uma diferença aqui punha todos os emails a pagar
        escrita de cache em vez de leitura."""
        do_disco = carregar_base(documentos_de(LOJA_OURO / "knowledge"))
        documentos = [
            (p.name, p.read_text(encoding="utf-8").strip())
            for p in sorted((LOJA_OURO / "knowledge").glob("**/*"),
                            key=lambda p: p.as_posix().lower())
            if p.suffix.lower() in {".md", ".txt"}
        ]
        self.assertEqual(do_disco, carregar_base(documentos))

    def test_documentos_de_devolve_nome_e_texto_por_ordem_estavel(self) -> None:
        """A ordem entra no prefixo em cache. Se variasse entre corridas, a
        cache nunca acertava."""
        documentos = documentos_de(LOJA_OURO / "knowledge")
        self.assertTrue(documentos)
        self.assertEqual(documentos, documentos_de(LOJA_OURO / "knowledge"))
        for nome, texto in documentos:
            with self.subTest(documento=nome):
                self.assertTrue(nome.endswith((".md", ".txt")))
                self.assertTrue(texto.strip())

    def test_uma_base_vazia_continua_a_parar_o_arranque(self) -> None:
        """Um assistente sem base de conhecimento responde a clientes com o
        que inventar. Falhar é o comportamento certo, dos dois lados da
        fronteira."""
        with self.assertRaises(SystemExit):
            carregar_base([])
        with self.assertRaises(SystemExit):
            carregar_base([("vazio.md", "")])
        with TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit) as erro:
                documentos_de(Path(tmp))
            self.assertIn("vazia", str(erro.exception))

    def test_fragmentos_de_encaixa_no_montar_prompt(self) -> None:
        """As chaves são os nomes dos parâmetros de propósito: quem tem os
        fragmentos em ficheiros passa **fragmentos_de(pasta), quem os tem
        noutro sítio passa os dois à mão."""
        fragmentos = fragmentos_de(LOJA_OURO / "prompt")
        self.assertEqual(set(fragmentos), {"voz", "exemplos"})
        montado = montar_prompt("X", "Y", BASE_OURO, **fragmentos)
        self.assertIn("# Como a X escreve", montado)


# Que pacotes cada camada pode importar. Vazio significa: nenhum do projeto.
# O núcleo não conhece nem o fornecedor de email nem a plataforma de comércio,
# e é isso que permite trocar qualquer um deles sem lhe tocar.
CAMADAS = {
    "nucleo": frozenset(),
    "correio": frozenset({"nucleo"}),
    "comercio": frozenset({"nucleo"}),
    # A admissão corre antes de existir um .env: pode ler o nucleo (precisa do
    # montar_prompt para provar as chavetas) e nada mais do projeto. Importar o
    # assistente puxava o carregar_config, que sai com erro sem chave da API.
    "admissao": frozenset({"nucleo"}),
}


def _modulos_do_projeto(raiz: Path) -> frozenset[str]:
    nomes = {p.stem for p in raiz.glob("*.py")}
    nomes |= {p.name for p in raiz.iterdir() if (p / "__init__.py").exists()}
    return frozenset(nomes)


class Camadas(unittest.TestCase):
    """Os imports apontam sempre para baixo. Um import de volta para o
    assistente.py, que é a fachada e importa tudo, rebentaria no arranque —
    e um import do núcleo para o correio faria o template deixar de servir
    para outro fornecedor sem ninguém dar por isso."""

    def importados(self, ficheiro: Path) -> set[str]:
        arvore = ast.parse(ficheiro.read_text(encoding="utf-8"), str(ficheiro))
        nomes: set[str] = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                nomes |= {a.name.partition(".")[0] for a in no.names}
            elif isinstance(no, ast.ImportFrom) and no.level == 0 and no.module:
                nomes.add(no.module.partition(".")[0])
        return nomes

    def test_cada_camada_so_importa_as_de_baixo(self) -> None:
        raiz = Path(__file__).parent
        do_projeto = _modulos_do_projeto(raiz)
        vistos = 0
        for pacote, permitidos in CAMADAS.items():
            pasta = raiz / pacote
            if not pasta.is_dir():
                continue  # ainda não existe: o teste cresce com a migração
            for ficheiro in sorted(pasta.glob("*.py")):
                vistos += 1
                proibidos = (
                    self.importados(ficheiro) & do_projeto
                ) - permitidos - {pacote}
                self.assertEqual(
                    proibidos, set(),
                    f"{pacote}/{ficheiro.name} importa {sorted(proibidos)}; "
                    f"só pode importar {sorted(permitidos) or 'nada do projeto'}",
                )
        self.assertGreaterEqual(vistos, 0)



def _todas_as_lojas() -> list[Path]:
    """Todas as pastas de loja do repositório, a de exemplo incluída.

    Percorrer em vez de fixar uma: numa instalação a sério esta pasta tem a
    loja do cliente ao lado da de exemplo, e é a do cliente que interessa
    verificar. O guia de onboarding pedia "confirme à mão" precisamente
    porque o teste antigo só olhava para uma pasta fixa.
    """
    raiz = Path("lojas")
    return sorted(p for p in raiz.iterdir() if (p / "loja.toml").is_file())


class ConfiguracaoDaLoja(unittest.TestCase):
    """O loja.toml é o artefacto que se copia para criar uma loja nova.

    Estes testes existem porque os valores que ele guarda aparecem em dois
    sítios que ninguém em runtime consegue confrontar: o código e a prosa
    da base de conhecimento.
    """

    def test_ha_pelo_menos_uma_loja(self) -> None:
        self.assertTrue(_todas_as_lojas(), "lojas/ não tem nenhuma loja")

    def test_o_prazo_de_devolucao_concorda_com_a_base(self) -> None:
        """O prazo está no TOML e, em prosa, na base de conhecimento.

        Se uma loja puser 30 no TOML e deixar a base a dizer 14, o assistente
        calcula um prazo e escreve outro na mesma resposta. Nada em runtime
        apanha isso.
        """
        for pasta in _todas_as_lojas():
            with self.subTest(loja=pasta.name):
                loja = carregar_loja(pasta / "loja.toml")
                dias = loja["politica"]["prazo_devolucao_dias"]
                base = "\n".join(
                    f.read_text(encoding="utf-8")
                    for f in sorted((pasta / "knowledge").glob("*.md"))
                )
                self.assertIn(f"{dias} dias", base,
                              f"o TOML diz {dias} dias e a base nunca o menciona")
                outros = {n for n in re.findall(r"prazo de (\d+) dias", base)} - {str(dias)}
                self.assertEqual(
                    outros, set(),
                    f"a base fala de prazos que o TOML não conhece: {sorted(outros)}")

    def test_nenhuma_loja_esta_codificada_como_omissao(self) -> None:
        """O núcleo não pode ter o nome de loja nenhuma lá dentro.

        É esta a garantia que faz o template servir a loja seguinte: se um
        nome comercial aparecer num módulo do núcleo, alguém codificou um
        cliente onde devia estar configuração.
        """
        modulos = ("nucleo/config.py", "nucleo/prompt.py", "nucleo/modelo.py")
        for pasta in _todas_as_lojas():
            nome = carregar_loja(pasta / "loja.toml")["loja"]["nome"]
            for modulo in modulos:
                with self.subTest(loja=pasta.name, modulo=modulo):
                    self.assertNotIn(
                        nome, Path(modulo).read_text(encoding="utf-8"),
                        f"{modulo} tem o nome da loja {pasta.name} lá dentro")

    def test_a_loja_tem_as_quatro_pecas(self) -> None:
        """Uma pasta de loja incompleta arranca e falha tarde: sem prompt não
        há voz, sem knowledge o assistente escala tudo."""
        for pasta in _todas_as_lojas():
            with self.subTest(loja=pasta.name):
                self.assertTrue((pasta / "loja.toml").is_file())
                self.assertTrue((pasta / "prompt" / "voz.md").is_file())
                self.assertTrue((pasta / "prompt" / "exemplos.md").is_file())
                self.assertTrue(
                    list((pasta / "knowledge").glob("*.md")),
                    "knowledge/ sem nenhum .md")


class PrazoDeDevolucaoEDaLoja(unittest.TestCase):
    """O prazo de devolução vem do loja.toml, e não tem omissão no código.

    Tinha: `PRAZO_DEVOLUCAO_DIAS = 14` em comercio/shopify.py, o prazo da
    primeira loja. A produção sempre passou o valor da Config, por isso não
    houve consequência -- mas um chamador que se esquecesse do argumento
    anunciava a um cliente o prazo de outra loja, com uma data concreta e
    com ar de facto verificado.

    Hoje, sem prazo, a linha não é escrita. Não dizer um prazo é seguro;
    dizer o prazo errado não é.
    """

    ENTREGUE = {
        "id": 1,
        "name": "#1001",
        "created_at": "2026-01-10T10:00:00Z",
        "financial_status": "paid",
        "fulfillment_status": "fulfilled",
        "fulfillments": [{"id": 1, "shipment_status": "delivered"}],
    }

    class ShopifyComEntrega:
        def data_entrega(self, encomenda_id, fulfillment_id):
            return "2026-01-15"

    def test_sem_prazo_nao_ha_linha_de_prazo(self) -> None:
        resumo = resumir_encomenda(self.ENTREGUE, self.ShopifyComEntrega())
        self.assertIn("Entregue em: 2026-01-15", resumo)
        self.assertNotIn("Prazo de devolução", resumo)

    def test_com_prazo_a_data_limite_e_calculada(self) -> None:
        resumo = resumir_encomenda(self.ENTREGUE, self.ShopifyComEntrega(), 30)
        self.assertIn("Prazo de devolução (30 dias desde a entrega)", resumo)
        self.assertIn("2026-02-14", resumo)

    def test_o_prazo_de_uma_loja_nao_aparece_noutra(self) -> None:
        """Duas lojas, dois prazos, a mesma função e nenhuma linha de código
        entre elas."""
        a = resumir_encomenda(self.ENTREGUE, self.ShopifyComEntrega(), 14)
        b = resumir_encomenda(self.ENTREGUE, self.ShopifyComEntrega(), 30)
        self.assertIn("14 dias", a)
        self.assertNotIn("30 dias", a)
        self.assertIn("30 dias", b)
        self.assertNotIn("14 dias", b)


class SemLojaPorOmissao(unittest.TestCase):
    """Não pode existir uma loja por omissão. Em lado nenhum.

    Esta classe existe por causa de uma falha concreta do template: a pasta
    da loja era `Path("loja")` codificada no config.py, e a knowledge/ dessa
    pasta era a de um cliente a sério. Uma instalação nova que se esquecesse
    de apontar a variável não falhava — arrancava, e respondia a clientes com
    a base de conhecimento e a assinatura da loja anterior.

    O sintoma só aparecia no fim, num email já enviado. Estes testes trocam
    isso por uma falha no arranque.
    """

    def test_sem_LOJA_DIR_nao_arranca(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(SystemExit) as e:
                pasta_da_loja()
        self.assertIn("LOJA_DIR", str(e.exception))

    def test_LOJA_DIR_a_apontar_para_o_nada_nao_arranca(self) -> None:
        with patch.dict(os.environ, {"LOJA_DIR": "lojas/nao-existe"}, clear=True):
            with self.assertRaises(SystemExit):
                pasta_da_loja()

    def test_LOJA_DIR_valido_resolve(self) -> None:
        with patch.dict(os.environ, {"LOJA_DIR": "lojas/exemplo"}, clear=True):
            self.assertEqual(pasta_da_loja(), Path("lojas/exemplo"))

    def test_loja_toml_em_falta_e_erro_e_nao_omissao(self) -> None:
        """Devolver {} aqui deixava o código cair nas suas próprias omissões
        e assinar emails em nome de ninguém."""
        with TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit):
                carregar_loja(Path(tmp) / "loja.toml")

    def test_nenhum_modulo_do_nucleo_aponta_para_uma_pasta_loja_fixa(self) -> None:
        """A pasta singular loja/ era a loja de um cliente. Se voltar a
        aparecer codificada, volta o mesmo problema."""
        for modulo in sorted(Path("nucleo").glob("*.py")):
            with self.subTest(modulo=modulo.name):
                texto = modulo.read_text(encoding="utf-8")
                self.assertNotIn('Path("loja/', texto)
                self.assertNotIn("Path('loja/", texto)

    def test_o_repositorio_nao_tem_uma_loja_fora_de_lojas(self) -> None:
        self.assertFalse(Path("loja").exists(),
                         "voltou a existir uma pasta loja/ fora de lojas/")


CREDENCIAIS_FALSAS = {
    "ANTHROPIC_API_KEY": "x", "GRAPH_TENANT_ID": "x", "GRAPH_CLIENT_ID": "x",
    "GRAPH_CLIENT_SECRET": "x", "SHOPIFY_STORE": "x", "SHOPIFY_CLIENT_ID": "x",
    "SHOPIFY_CLIENT_SECRET": "x", "MAILBOX": "apoio@loja.example",
}


class EstadoPorLoja(unittest.TestCase):
    """Duas lojas na mesma máquina não podem partilhar estado.

    Esta classe existe por causa de uma falha encontrada a simular o
    onboarding de uma segunda loja: DB_FILE tinha a omissão fixa
    "assistente.db", igual para toda a gente. Duas lojas escreviam para o
    mesmo ficheiro, e o cursor da caixa é uma chave só -- meta.chave =
    'cursor'. A loja cuja passagem corresse a seguir empurrava o cursor da
    outra para diante, e essa passava a saltar emails de clientes sem nada o
    assinalar. É a falha mais cara que este sistema pode ter, e a única
    classe de falha que ele foi desenhado para nunca ter.

    A separação é por convenção e não por configuração: lojas/<nome> dá
    estado/<nome>. Não há nome de base para acertar à mão, e por isso não há
    forma de o acertar mal.
    """

    def setUp(self) -> None:
        # ESTADO apontado para um temporário: estes testes criam pastas, e
        # não devem sujar a árvore do repositório.
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.estado = Path(self.tmp.name) / "estado"
        remendo = patch.object(nucleo.config, "ESTADO", self.estado)
        remendo.start()
        self.addCleanup(remendo.stop)

        # O .env de quem corre os testes não pode entrar aqui: o que se testa
        # são as omissões do CÓDIGO, e um .env com DB_FILE definido punha as
        # duas lojas a apontar para a mesma base -- e o teste a passar a dizer
        # que estava tudo bem.
        sem_dotenv = patch.object(nucleo.config, "load_dotenv", lambda *a, **k: False)
        sem_dotenv.start()
        self.addCleanup(sem_dotenv.stop)

        # A segunda loja é construída aqui, copiando a de exemplo -- que é o
        # que o guia manda fazer. Apontar para uma pasta que tivesse de estar
        # no repositório tornava estes testes dependentes de dados que não são
        # do produto: foi o que aconteceu, e passaram a dar erro assim que essa
        # pasta foi removida.
        self.loja_b = Path(self.tmp.name) / "lojas" / "segunda"
        shutil.copytree(Path("lojas/exemplo"), self.loja_b)

    def _config(self, loja_dir: str):
        ambiente = dict(CREDENCIAIS_FALSAS, LOJA_DIR=loja_dir)
        with patch.dict(os.environ, ambiente):
            # O .env de uma instalação define DB_FILE; aqui interessa a
            # omissão do código, que é o que uma loja nova apanha.
            os.environ.pop("DB_FILE", None)
            return carregar_config(None)

    def test_a_pasta_de_estado_deriva_do_nome_da_loja(self) -> None:
        self.assertEqual(pasta_de_estado(Path("lojas/exemplo")), self.estado / "exemplo")
        self.assertEqual(pasta_de_estado(Path("lojas/outra-qualquer")), self.estado / "outra-qualquer")

    def test_duas_lojas_dao_bases_de_dados_diferentes(self) -> None:
        a = self._config("lojas/exemplo")
        b = self._config(str(self.loja_b))
        self.assertNotEqual(a.db, b.db)
        self.assertEqual(a.db, self.estado / "exemplo" / "assistente.db")
        self.assertEqual(b.db, self.estado / "segunda" / "assistente.db")

    def test_nenhum_caminho_de_estado_e_partilhado(self) -> None:
        a = self._config("lojas/exemplo")
        b = self._config(str(self.loja_b))
        for campo in ("db", "estado", "raiz", "knowledge_dir", "prompt_dir", "blocklist"):
            with self.subTest(campo=campo):
                self.assertNotEqual(getattr(a, campo), getattr(b, campo),
                                    f"as duas lojas partilham {campo}")

    def test_o_cursor_de_uma_loja_nao_mexe_no_da_outra(self) -> None:
        """A prova direta do bug que isto corrige."""
        a = self._config("lojas/exemplo")
        b = self._config(str(self.loja_b))
        con_a, con_b = abrir_db(a.db), abrir_db(b.db)
        self.addCleanup(con_a.close)
        self.addCleanup(con_b.close)

        gravar_cursor(con_a, "2026-09-10T00:00:00Z")
        gravar_cursor(con_b, "2026-09-07T00:00:00Z")

        self.assertEqual(cursor_atual(con_a), "2026-09-10T00:00:00Z")
        self.assertEqual(cursor_atual(con_b), "2026-09-07T00:00:00Z")

    def test_os_processados_de_uma_loja_nao_aparecem_na_outra(self) -> None:
        a = self._config("lojas/exemplo")
        b = self._config(str(self.loja_b))
        con_a, con_b = abrir_db(a.db), abrir_db(b.db)
        self.addCleanup(con_a.close)
        self.addCleanup(con_b.close)

        registar(con_a, msg(message_id="<so-da-a@x>"), "rascunhar", "da loja A", "")
        registar(con_b, msg(message_id="<so-da-b@x>"), "escalar", "da loja B", "")

        def ids(con):
            return {l[0] for l in con.execute("SELECT message_id FROM processados")}

        self.assertEqual(ids(con_a), {"<so-da-a@x>"})
        self.assertEqual(ids(con_b), {"<so-da-b@x>"})

    def test_o_mesmo_email_em_duas_lojas_nao_conta_como_repetido(self) -> None:
        """Um reencaminhamento que chegue às duas caixas tem de ser decidido
        nas duas. Com a base partilhada, a segunda dava-o por já processado."""
        a = self._config("lojas/exemplo")
        b = self._config(str(self.loja_b))
        con_a, con_b = abrir_db(a.db), abrir_db(b.db)
        self.addCleanup(con_a.close)
        self.addCleanup(con_b.close)

        m = msg(message_id="<o-mesmo@x>")
        registar(con_a, m, "rascunhar", "tratado na A", "")
        self.assertTrue(ja_processado(con_a, m["message_id"]))
        self.assertFalse(ja_processado(con_b, m["message_id"]))

    def test_DB_FILE_continua_a_poder_sobrepor(self) -> None:
        """A omissão é segura; a sobreposição continua a existir para os
        casos excecionais."""
        escolhida = Path(self.tmp.name) / "outra.db"
        ambiente = dict(CREDENCIAIS_FALSAS, LOJA_DIR="lojas/exemplo",
                        DB_FILE=str(escolhida))
        with patch.dict(os.environ, ambiente):
            self.assertEqual(carregar_config(None).db, escolhida)

    def test_duas_lojas_com_o_mesmo_nome_de_pasta_nao_arrancam(self) -> None:
        """estado/<nome> vem do último segmento do LOJA_DIR. Dois caminhos
        diferentes podem acabar no mesmo segmento; sem esta guarda voltavam a
        partilhar o cursor, e desta vez sem se ver."""
        outra_raiz = Path(self.tmp.name) / "outro-sitio" / "exemplo"
        outra_raiz.mkdir(parents=True)

        self.assertEqual(pasta_de_estado(Path("lojas/exemplo")), self.estado / "exemplo")
        with self.assertRaises(SystemExit) as e:
            pasta_de_estado(outra_raiz)
        self.assertIn("exemplo", str(e.exception))

    def test_a_mesma_loja_reabre_a_sua_pasta_sem_se_queixar(self) -> None:
        for _ in range(3):
            self.assertEqual(pasta_de_estado(Path("lojas/exemplo")), self.estado / "exemplo")


class DuasLojasNaoSeMisturam(unittest.TestCase):
    """Duas lojas, duas passagens inteiras, um só processo.

    É a afirmação central do template posta à prova de ponta a ponta. O
    `LojaNova` copia o molde e compara prompts; o `EstadoPorLoja` compara
    caminhos. Nenhum dos dois corria o sistema. Este corre: duas passagens
    completas -- triagem, decisão, registo, categorias -- uma a seguir à
    outra, no mesmo processo, pelas fábricas a sério.

    O processo é o mesmo de propósito. Um estado global esquecido (o nome da
    loja no log, uma cache de prompt, um caminho de base de dados calculado
    uma vez) só se vê assim: em produção são processos separados, e um
    processo separado esconde exatamente o defeito que isto procura.

    A loja B é a `lojas/prova`, versionada. A loja A é uma cópia do molde --
    como manda o guia de onboarding, e como o LojaNova já faz -- porque o
    molde está congelado e não pode ganhar uma caixa de entrada de ensaio.
    """

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.estado = Path(self.tmp.name) / "estado"
        for alvo, valor in (("ESTADO", self.estado),):
            remendo = patch.object(nucleo.config, alvo, valor)
            remendo.start()
            self.addCleanup(remendo.stop)
        sem_dotenv = patch.object(nucleo.config, "load_dotenv", lambda *a, **k: False)
        sem_dotenv.start()
        self.addCleanup(sem_dotenv.stop)

        # A loja A é uma cópia do molde com uma caixa de ensaio acrescentada.
        self.raiz_a = Path(self.tmp.name) / "lojas" / "exemplo"
        shutil.copytree(Path("lojas/exemplo"), self.raiz_a)
        (self.raiz_a / "fixtures" / "caixa.json").write_text(json.dumps([{
            "id": "ensaio-a-1",
            "message_id": "<so-da-loja-a@ficcao.invalid>",
            "conversation_id": "conversa-a-1",
            "assunto": "Prazo de entrega",
            "de": "cliente-a@ficcao.invalid",
            "nome": "Cliente A",
            "recebido": "2026-09-01T09:00:00Z",
            "corpo": "Quanto tempo demora a entrega?",
        }]), encoding="utf-8")

        self.raiz_b = Path("lojas/prova")

    def _cfg(self, raiz: Path, caixa: str):
        ambiente = {
            "LOJA_DIR": str(raiz), "MAILBOX": caixa,
            "FORNECEDOR": "falso", "PLATAFORMA": "falsa",
            "FORNECEDOR_IA": "falso", "DRY_RUN": "true", "REGIME": "ensaio",
        }
        with patch.dict(os.environ, ambiente):
            os.environ.pop("DB_FILE", None)
            return carregar_config(None)

    def _passagem(self, cfg_loja) -> str:
        """Uma passagem completa pelas fábricas. Devolve o que foi para o log."""
        saida = io.StringIO()
        with patch.object(passagem, "carregar_config", lambda *a, **k: cfg_loja), \
             contextlib.redirect_stdout(saida):
            # Duas: a primeira só fixa o cursor (é o que uma instalação nova
            # faz), a segunda é que vê mensagens.
            passagem.main([])
            passagem.main([])
        return saida.getvalue()

    def _linhas(self, cfg_loja, tabela: str = "processados") -> list[tuple]:
        con = abrir_db(cfg_loja.db)
        try:
            return con.execute(f"SELECT message_id FROM {tabela}").fetchall()
        finally:
            con.close()

    def _correr_as_duas(self):
        # Carregar uma e correr, carregar a outra e correr -- e nao carregar as
        # duas primeiro. E o que um processo a serio faz, e a ordem importa: o
        # nome que vai em cada linha de log e posto pelo carregar_config(), num
        # global do processo. Ver test_o_nome_do_log_vem_do_carregar_config.
        self.cfg_a = self._cfg(self.raiz_a, "apoio@loja-a.invalid")
        self.log_a = self._passagem(self.cfg_a)
        self.cfg_b = self._cfg(self.raiz_b, "apoio@loja-b.invalid")
        self.log_b = self._passagem(self.cfg_b)

    # ── configuração ─────────────────────────────────────────────────────
    def test_cada_loja_monta_o_seu_prompt(self) -> None:
        cfg_a = self._cfg(self.raiz_a, "apoio@loja-a.invalid")
        cfg_b = self._cfg(self.raiz_b, "apoio@loja-b.invalid")
        prompt_a = construir_prompt(cfg_a)
        prompt_b = construir_prompt(cfg_b)

        self.assertIn("Loja Exemplo", prompt_a)
        self.assertIn("Cerâmica do Norte", prompt_b)
        # E, o que interessa mesmo: nada de uma aparece na outra.
        for marca in ("Cerâmica do Norte", "Barcelos", "palha", "Até breve"):
            with self.subTest(marca=marca):
                self.assertNotIn(marca, prompt_a)
        # Marcas de identidade, e nao frases soltas: a voz da loja de prova
        # cita "Com os melhores cumprimentos" na lista do que NAO usar, e uma
        # proibicao nao e contaminacao.
        for marca in ("Loja Exemplo", "Equipa Loja Exemplo"):
            with self.subTest(marca=marca):
                self.assertNotIn(marca, prompt_b)
        self.assertIn("Ate breve,".replace("Ate", "Até"), prompt_b)

    def test_as_politicas_de_uma_nao_chegam_a_outra(self) -> None:
        """O prazo de devolução é o caso caro: o assistente calcula um prazo a
        partir do TOML e cita outro da base. Entre lojas, seria citar o prazo
        de outra empresa a um cliente."""
        cfg_a = self._cfg(self.raiz_a, "apoio@loja-a.invalid")
        cfg_b = self._cfg(self.raiz_b, "apoio@loja-b.invalid")
        self.assertEqual(cfg_a.prazo_devolucao_dias, 30)
        self.assertEqual(cfg_b.prazo_devolucao_dias, 14)
        self.assertEqual(cfg_a.limiar_urgencia_eur, 80)
        self.assertEqual(cfg_b.limiar_urgencia_eur, 300)
        self.assertIn("acima de ~80 EUR", construir_prompt(cfg_a))
        self.assertIn("acima de ~300 EUR", construir_prompt(cfg_b))

    def test_as_categorias_da_caixa_sao_de_cada_loja(self) -> None:
        cfg_a = self._cfg(self.raiz_a, "apoio@loja-a.invalid")
        cfg_b = self._cfg(self.raiz_b, "apoio@loja-b.invalid")
        self.assertEqual(cfg_a.cat_humano, "Precisa de humano")
        self.assertEqual(cfg_b.cat_humano, "Ver com uma pessoa")

    def test_o_identificador_e_de_cada_uma(self) -> None:
        self.assertEqual(self._cfg(self.raiz_a, "a@x.invalid").identificador,
                         "exemplo")
        self.assertEqual(self._cfg(self.raiz_b, "b@x.invalid").identificador,
                         "prova-ceramica")

    # ── estado ───────────────────────────────────────────────────────────
    def test_cada_loja_escreve_na_sua_base(self) -> None:
        self._correr_as_duas()
        self.assertNotEqual(self.cfg_a.db, self.cfg_b.db)
        ids_a = {i for (i,) in self._linhas(self.cfg_a)}
        ids_b = {i for (i,) in self._linhas(self.cfg_b)}
        self.assertIn("<so-da-loja-a@ficcao.invalid>", ids_a)
        self.assertIn("<peca-partida@ficcao.invalid>", ids_b)
        self.assertEqual(ids_a & ids_b, set(),
                         "há uma mensagem gravada nas duas bases")

    def test_os_cursores_sao_independentes(self) -> None:
        """O defeito que a separação existe para evitar: a loja cuja passagem
        corresse a seguir empurrava o cursor da outra, e essa passava a saltar
        emails de clientes sem nada o assinalar."""
        self._correr_as_duas()
        con_a, con_b = abrir_db(self.cfg_a.db), abrir_db(self.cfg_b.db)
        self.addCleanup(con_a.close)
        self.addCleanup(con_b.close)
        gravar_cursor(con_a, "2030-01-01T00:00:00Z")
        self.assertNotEqual(cursor_atual(con_a), cursor_atual(con_b))

    def test_a_marca_de_dono_nomeia_a_dona(self) -> None:
        self._correr_as_duas()
        marca_a = (self.estado / "exemplo" / "loja.txt").read_text(encoding="utf-8")
        marca_b = (self.estado / "prova" / "loja.txt").read_text(encoding="utf-8")
        self.assertIn("exemplo", marca_a)
        self.assertNotIn("prova", marca_a)
        self.assertIn("prova", marca_b)

    def test_o_batimento_e_de_cada_loja(self) -> None:
        """Duas lojas, dois batimentos. Um batimento partilhado dava uma loja
        parada a parecer viva por causa da outra."""
        self._correr_as_duas()
        con_a, con_b = abrir_db(self.cfg_a.db), abrir_db(self.cfg_b.db)
        self.addCleanup(con_a.close)
        self.addCleanup(con_b.close)
        self.assertNotEqual(batimento(con_a)["ultima_passagem"], "")
        self.assertNotEqual(batimento(con_b)["ultima_passagem"], "")

    # ── observabilidade ──────────────────────────────────────────────────
    def test_cada_linha_de_log_diz_de_que_loja_e(self) -> None:
        """No mesmo servidor, dois assistentes escrevem para o mesmo journal.
        Sem isto, nenhuma pergunta de frota tem resposta."""
        self._correr_as_duas()
        for texto, minha, outra in ((self.log_a, "loja=exemplo", "loja=prova"),
                                    (self.log_b, "loja=prova", "loja=exemplo")):
            linhas = [l for l in texto.splitlines() if " | " in l]
            self.assertTrue(linhas, "a passagem não escreveu no log")
            with self.subTest(loja=minha):
                self.assertTrue(all(minha in l for l in linhas),
                                f"há linhas sem {minha}: {linhas}")
                self.assertFalse(any(outra in l for l in linhas))

    def test_o_nome_do_log_vem_do_carregar_config(self) -> None:
        """A invariante que faz a linha de log dizer a loja certa.

        O nome vive num global do processo (nucleo/texto._LOJA) e e posto uma
        vez, dentro do carregar_config(). Em producao chega, porque cada
        processo carrega a sua configuracao e mais nenhuma.

        O que isto fixa e a condicao: **quem obtiver uma Config sem passar pelo
        carregar_config fica com o nome da loja anterior no log.** Uma
        ferramenta futura que percorra varias lojas no mesmo processo tem de
        chamar definir_loja() a cada uma, ou passar loja= em cada log().
        """
        self._cfg(self.raiz_a, "apoio@loja-a.invalid")
        self.assertEqual(nucleo.texto._LOJA, "exemplo")
        self._cfg(self.raiz_b, "apoio@loja-b.invalid")
        self.assertEqual(nucleo.texto._LOJA, "prova")

    def test_a_blocklist_e_de_cada_loja(self) -> None:
        """A loja de prova descarta um domínio que a outra não conhece."""
        self._correr_as_duas()
        self.assertIn("<newsletter@feira-de-ceramica.invalid>",
                      {i for (i,) in self._linhas(self.cfg_b)})
        con = abrir_db(self.cfg_b.db)
        self.addCleanup(con.close)
        [(acao,)] = con.execute(
            "SELECT acao FROM processados WHERE message_id = ?",
            ("<newsletter@feira-de-ceramica.invalid>",)).fetchall()
        self.assertEqual(acao, "saltar")

    def test_o_consumo_e_de_cada_loja(self) -> None:
        """O que motivou metade desta fase: o custo tem de ser atribuível a uma
        loja e a mais nenhuma."""
        self._correr_as_duas()
        con_b = abrir_db(self.cfg_b.db)
        self.addCleanup(con_b.close)
        registar_consumo(con_b, "aquecer", self.cfg_b, {"entrada": 100})
        con_a = abrir_db(self.cfg_a.db)
        self.addCleanup(con_a.close)
        self.assertEqual(len(consumo_por_ferramenta(con_b)), 1)
        self.assertEqual(consumo_por_ferramenta(con_a), [])


class SituacaoDaLoja(unittest.TestCase):
    """O instantâneo de uma loja: vivo ou parado, quanto custou, onde vai o
    ciclo.

    Para saber isto era preciso entrar no servidor e correr três ferramentas --
    o metricas.py, o journalctl e o medir_deriva.py. Com uma loja dá; com
    cinco, ninguém o faz, e o primeiro a dar pela loja parada é o cliente.
    """

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "t.db"
        self.cfg = cfg(db=self.db, raiz=Path("lojas/prova"),
                       id_configurado="prova-ceramica", regime="ensaio")

    def _con(self):
        con = abrir_db(self.db)
        self.addCleanup(con.close)
        return con

    # ── o juízo, sozinho ─────────────────────────────────────────────────
    def test_uma_loja_que_correu_agora_esta_viva(self) -> None:
        self.assertTrue(situacao.esta_viva(agora()))

    def test_uma_loja_calada_ha_muito_esta_parada(self) -> None:
        """É o juízo que decide se alguém é acordado. Fica em função à parte,
        sem base de dados, para poder ser exercitado sozinho."""
        velha = datetime(2026, 1, 1).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertFalse(situacao.esta_viva(velha))

    def test_sem_batimento_nenhum_nao_esta_viva(self) -> None:
        """"Nunca correu" não é "está bem". Uma loja instalada e nunca
        arrancada é precisamente o que se quer ver."""
        self.assertFalse(situacao.esta_viva(""))

    def test_uma_marca_ilegivel_nao_conta_como_viva(self) -> None:
        self.assertFalse(situacao.esta_viva("ontem"))

    # ── o documento ──────────────────────────────────────────────────────
    def test_uma_loja_sem_base_diz_isso_e_nao_rebenta(self) -> None:
        """Quem lê isto está a olhar para cinco lojas de uma vez. Uma loja
        acabada de instalar merece resposta, não um traceback."""
        d = situacao.situacao(self.cfg)
        self.assertEqual(d["estado"], "sem-dados")
        self.assertFalse(d["viva"])
        self.assertFalse(self.db.exists(), "o instantâneo criou a base")

    def test_o_documento_traz_contrato_e_identidade(self) -> None:
        self._con()
        d = situacao.situacao(self.cfg)
        self.assertEqual(d["contrato"], "situacao/1")
        self.assertEqual(d["loja"], "prova")
        self.assertEqual(d["identificador"], "prova-ceramica")

    def test_as_tres_costuras_estao_no_documento(self) -> None:
        """A frota tem de conseguir responder "que lojas usam o quê" sem abrir
        o .env de ninguém."""
        self._con()
        c = situacao.situacao(self.cfg)["configuracao"]
        self.assertEqual((c["correio"], c["comercio"], c["ia"]),
                         ("outlook", "shopify", "anthropic"))
        self.assertEqual(c["regime"], "ensaio")

    def test_o_batimento_chega_ao_documento(self) -> None:
        con = self._con()
        gravar_batimento(con, "sem-mensagens")
        d = situacao.situacao(self.cfg)
        self.assertTrue(d["viva"])
        self.assertEqual(d["estado"], "sem-mensagens")
        self.assertEqual(d["batimento"]["falhas_seguidas"], 0)

    def test_uma_loja_parada_aparece_parada(self) -> None:
        con = self._con()
        gravar_meta(con, "ultima-passagem", "2026-01-01T00:00:00Z")
        gravar_meta(con, "ultima-passagem-estado", "ok")
        d = situacao.situacao(self.cfg)
        self.assertFalse(d["viva"])
        self.assertEqual(d["estado"], "ok",
                         "o estado é o que ela disse; vivo é outra pergunta")

    def test_os_numeros_vem_da_base(self) -> None:
        con = self._con()
        registar(con, msg(message_id="<a@x>"), "rascunhar", "x", "corpo",
                 modelo="claude-sonnet-5", fornecedor_modelo="anthropic",
                 uso={"entrada": 1_000_000, "chamadas": 1})
        registar(con, msg(message_id="<b@x>"), "saltar", "newsletter", "")
        registar_consumo(con, "aquecer",
                         cfg(modelo="claude-sonnet-5", fornecedor_ia="anthropic"),
                         {"entrada": 1_000_000})
        d = situacao.situacao(self.cfg)
        self.assertEqual(d["processados"], {"rascunhar": 1, "saltar": 1})
        self.assertAlmostEqual(d["custo"]["emails"], 3.0)
        self.assertAlmostEqual(d["custo"]["ferramentas"], 3.0)
        self.assertAlmostEqual(d["custo"]["total"], 6.0)
        self.assertEqual(d["custo"]["por_ferramenta"]["aquecer"], 3.0)
        # As chamadas ficam separadas: as de email escalam com o volume que o
        # lojista recebe, as das ferramentas com o que nos fizermos a loja. Um
        # campo `chamadas` sozinho -- que so contava as de email -- lia-se como
        # o total.
        self.assertEqual(d["custo"]["chamadas_de_email"], 1)
        self.assertEqual(d["custo"]["chamadas_de_ferramentas"], 1)
        self.assertEqual(d["custo"]["chamadas_total"], 2)

    def test_os_nomes_do_contrato_dizem_o_que_os_numeros_sao(self) -> None:
        """O contrato e novo: os nomes enganadores corrigem-se agora, antes de
        ganharem consumidores.

        O `divergencias_por_rever` nao contava divergencias: contava linhas com
        rascunho gravado ainda por olhar. Se houve divergencia -- e quanta --
        so se sabe depois de o aprender.py ir buscar a resposta real e
        comparar. Um nome que promete um juizo ja feito faz ler o numero como
        uma medida de qualidade, e ele e uma fila de trabalho.
        """
        con = self._con()
        registar(con, msg(message_id="<d@x>"), "rascunhar", "x", "um corpo")
        d = situacao.situacao(self.cfg)
        self.assertEqual(d["aprendizagem"]["casos_por_analisar"], 1)
        self.assertNotIn("divergencias_por_rever", d["aprendizagem"])
        self.assertNotIn("chamadas", d["custo"])

    def test_o_estado_do_ciclo_esta_la(self) -> None:
        con = self._con()
        registar(con, msg(message_id="<c@x>"), "rascunhar", "x", "corpo",
                 rascunho_id="AAMk-1")
        d = situacao.situacao(self.cfg)
        self.assertEqual(d["ciclo"]["por_fechar"], 1)
        self.assertEqual(d["ciclo"]["ultimo_fecho_em"], "")
        gravar_resultado(con, "<c@x>", "enviado-tal-e-qual", 98.0)
        con.commit()
        d = situacao.situacao(self.cfg)
        self.assertEqual(d["ciclo"]["por_fechar"], 0)
        self.assertEqual(d["ciclo"]["aceites_sem_alteracao"], 1)
        self.assertNotEqual(d["ciclo"]["ultimo_fecho_em"], "")

    def test_o_atraso_do_cursor_e_visivel(self) -> None:
        """Um cursor a envelhecer com a passagem a correr é outra avaria que o
        batimento sozinho não vê: o serviço está vivo e não está a avançar."""
        con = self._con()
        gravar_cursor(con, "2026-01-01T00:00:00Z")
        d = situacao.situacao(self.cfg)
        self.assertGreater(d["cursor"]["minutos_de_atraso"], 60)

    # ── as condições de correr em qualquer lado ──────────────────────────
    def test_corre_sem_credenciais_nenhumas(self) -> None:
        """A frota lê cinco lojas. Se isto exigisse os segredos de cada uma,
        não se podia correr contra uma cópia da base."""
        origem = Path("situacao.py").read_text(encoding="utf-8")
        self.assertIn("a.SO_A_BASE", origem)

    def test_nao_escreve_nada(self) -> None:
        """Uma ferramenta de observação que age é outra coisa, e essa outra
        coisa não é desta fase."""
        origem = Path("situacao.py").read_text(encoding="utf-8")
        for proibido in ("registar(", "gravar_", "criar_correio", "criar_modelo",
                         "criar_comercio"):
            with self.subTest(proibido=proibido):
                self.assertNotIn(proibido, origem)

    def test_o_instantaneo_nao_altera_um_byte_da_base(self) -> None:
        """A prova do contrato, e não a promessa.

        O abrir_db() cria o ficheiro, corre o DDL e faz commit -- as três
        certas para quem vai escrever, e todas erradas para quem só quer olhar.
        Uma base aberta assim muda de conteúdo só por ter sido observada, e uma
        cópia de segurança inspecionada deixa de ser igual ao original.
        """
        con = self._con()
        registar(con, msg(), "rascunhar", "x", "corpo")
        con.commit()
        antes = hashlib.sha256(self.db.read_bytes()).hexdigest()
        situacao.situacao(self.cfg)
        self.assertEqual(hashlib.sha256(self.db.read_bytes()).hexdigest(), antes)

    def test_a_base_e_aberta_em_modo_de_leitura(self) -> None:
        """`mode=ro` é do próprio SQLite: uma escrita rebenta com "readonly
        database" em vez de passar despercebida."""
        self._con()
        con = abrir_db_para_leitura(self.db)
        self.addCleanup(con.close)
        with self.assertRaises(sqlite3.OperationalError):
            con.execute("INSERT INTO meta VALUES ('x', 'y')")

    def test_uma_base_mais_antiga_do_que_o_codigo_e_lida_na_mesma(self) -> None:
        """Sem o ALTER TABLE, uma coluna acrescentada depois pode não existir.
        Uma secção que não se consegue ler vale menos do que as outras; um
        traceback faz perder as outras todas -- incluindo o batimento, que é a
        que diz se a loja está viva.

        O relógio é fixo e as datas da base são relativas a ele: a janela de
        30 dias do instantâneo é medida contra o agora, e uma data literal na
        fixture deixou de cair na janela quando o calendário avançou (CI de
        2026-10-01). Dois momentos, em lados opostos de uma viragem de mês.
        """
        for n, agora in enumerate((datetime(2026, 9, 30, 23, 0, tzinfo=timezone.utc),
                                   datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc))):
            with self.subTest(agora=agora.isoformat()):
                self._base_antiga_e_lida(f"antiga{n}.db", agora)

    def _base_antiga_e_lida(self, nome: str, agora: datetime) -> None:
        class RelogioFixo(datetime):
            @classmethod
            def now(cls, tz=None):
                return agora

        def marca(**delta) -> str:
            return (agora - timedelta(**delta)).strftime("%Y-%m-%dT%H:%M:%SZ")

        antiga = Path(self.tmp.name) / nome
        con = sqlite3.connect(antiga)
        con.executescript(
            "CREATE TABLE meta (chave TEXT PRIMARY KEY, valor TEXT);"
            "CREATE TABLE processados (message_id TEXT PRIMARY KEY, "
            " conversation_id TEXT, assunto TEXT, acao TEXT, motivo TEXT, "
            " corpo TEXT, em TEXT);"
            f"INSERT INTO meta VALUES ('ultima-passagem', '{marca(hours=1)}');"
            "INSERT INTO processados (message_id, acao, em) "
            f" VALUES ('<a@x>', 'rascunhar', '{marca(days=1)}');")
        con.commit()
        con.close()
        antes = hashlib.sha256(antiga.read_bytes()).hexdigest()

        with patch.object(situacao, "datetime", RelogioFixo):
            d = situacao.situacao(cfg(db=antiga, raiz=Path("lojas/prova")))
        self.assertEqual(d["batimento"]["ultima_passagem"], marca(hours=1))
        self.assertEqual(d["processados"], {"rascunhar": 1})
        # As secções que dependem de colunas mais recentes ficam vazias, e não
        # rebentam.
        self.assertEqual(d["ciclo"]["por_fechar"], 0)
        self.assertEqual(d["custo"]["total"], 0)
        self.assertEqual(d["aprendizagem"]["casos_por_analisar"], 0)
        # E a base antiga continua exatamente como estava: nem migrada, nem
        # tocada.
        self.assertEqual(hashlib.sha256(antiga.read_bytes()).hexdigest(), antes)

    def test_observar_nao_cria_a_pasta_de_estado(self) -> None:
        """Uma ferramenta que cria a pasta que está a observar responde a uma
        pergunta que ela própria mudou."""
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        estado = Path(tmp.name) / "estado"
        with patch.object(nucleo.config, "ESTADO", estado):
            caminho = nucleo.config.pasta_de_estado(Path("lojas/prova"),
                                                    criar=False)
        self.assertFalse(caminho.exists())
        self.assertFalse(estado.exists())

    def test_o_dry_run_do_documento_e_o_da_instalacao(self) -> None:
        """Forçar o dry_run fazia o documento dizer que uma loja em produção
        estava em simulação -- e o dry_run é um dos campos que a frota mostra.
        Um painel que mente sobre isso é pior do que não ter painel."""
        origem = Path("situacao.py").read_text(encoding="utf-8")
        self.assertIn("carregar_config(None, a.SO_A_BASE, so_leitura=True)", origem)
        self.assertFalse(situacao.situacao(cfg(db=self.db, dry_run=False))
                         ["configuracao"]["dry_run"])

    def test_vai_no_deploy(self) -> None:
        """Corre no servidor da loja. Fora da allowlist, o guião manda correr
        uma coisa que não está lá."""
        self.assertIn("situacao.py",
                      Path("deploy/enviar.sh").read_text(encoding="utf-8"))

    def test_o_documento_e_o_que_o_control_plane_aceita(self) -> None:
        """Paridade com `POST /v1/estado` (M2-E): o control plane aceita SÓ as
        chaves de topo do situacao/1, fechadas. `app/tests/situacao-1.json` é
        a forma que os testes do control plane usam; se o documento ganhar ou
        perder uma chave sem a fixture mudar, falha aqui -- e não em produção,
        com o relato recusado."""
        forma = json.loads(Path("app/tests/situacao-1.json").read_text(encoding="utf-8"))
        # Sem base: o documento «sem-dados» traz `nota` e perde as secções.
        sem_base = situacao.situacao(self.cfg)
        self.assertLessEqual(set(sem_base), set(forma) | {"nota"})
        self._con()
        com_base = situacao.situacao(self.cfg)
        self.assertEqual(set(com_base), set(forma))
        self.assertEqual(set(com_base["configuracao"]), set(forma["configuracao"]))
        self.assertEqual(set(com_base["batimento"]), set(forma["batimento"]))


class CustoEmBaseLegacy(unittest.TestCase):
    """O situacao.py contra uma base mais antiga do que a coluna `origem`, ou
    mais antiga do que a própria tabela `consumo`.

    O `custo_dos_emails()` chamava sempre o `consumo_de_email()`, que faz
    `... AND origem = 'email'`. Numa base sem essa coluna -- ou sem a tabela
    `consumo` nenhuma -- isso é um `sqlite3.OperationalError`, e o
    `_tolerante()` do situacao.py engolia a EXCEÇÃO INTEIRA: não só a parte
    que dependia de `consumo`, mas também a soma feita sobre `processados`,
    que não tem nada que ver com a falta da coluna e estava correta.

    O resultado visível era uma loja com histórico real -- `chamadas_modelo`
    e `custo_estimado` gravados desde sempre em `processados` -- a mostrar
    `$0.00` e `0 chamadas` no instantâneo, só por a base ainda não ter
    passado pela migração mais recente. Numa base só de leitura isso não se
    corrige sozinho: a base fica naquele esquema até alguém a abrir com
    `abrir_db()` a sério.
    """

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _base_sem_tabela_consumo(self) -> Path:
        """A mais antiga das duas: só `meta` e `processados`, de antes de a
        Fase B introduzir a tabela `consumo`."""
        caminho = Path(self.tmp.name) / "sem_consumo.db"
        con = sqlite3.connect(caminho)
        con.executescript("""
            CREATE TABLE meta (chave TEXT PRIMARY KEY, valor TEXT);
            CREATE TABLE processados (
                message_id TEXT PRIMARY KEY, conversation_id TEXT,
                assunto TEXT, acao TEXT, motivo TEXT, corpo TEXT, em TEXT,
                chamadas_modelo INTEGER, custo_estimado REAL,
                tokens_cache_leitura INTEGER, tokens_cache_escrita INTEGER
            );
            INSERT INTO meta VALUES ('cursor', '2026-08-01T10:00:00Z');
            INSERT INTO processados
                (message_id, acao, em, chamadas_modelo, custo_estimado,
                 tokens_cache_leitura, tokens_cache_escrita)
                VALUES ('<legacy-a@x>', 'rascunhar', '2026-08-01T09:00:00Z',
                        1, 0.05, 29000, 0);
        """)
        con.commit()
        con.close()
        return caminho

    def _base_sem_coluna_origem(self) -> Path:
        """A intermédia: já tem `consumo` -- com linhas de ferramenta reais
        -- mas de antes de a coluna `origem` existir."""
        caminho = Path(self.tmp.name) / "sem_origem.db"
        con = sqlite3.connect(caminho)
        con.executescript("""
            CREATE TABLE meta (chave TEXT PRIMARY KEY, valor TEXT);
            CREATE TABLE processados (
                message_id TEXT PRIMARY KEY, conversation_id TEXT,
                assunto TEXT, acao TEXT, motivo TEXT, corpo TEXT, em TEXT,
                chamadas_modelo INTEGER, custo_estimado REAL,
                tokens_cache_leitura INTEGER, tokens_cache_escrita INTEGER
            );
            CREATE TABLE consumo (
                id INTEGER PRIMARY KEY AUTOINCREMENT, em TEXT NOT NULL,
                ferramenta TEXT NOT NULL, fornecedor_modelo TEXT, modelo TEXT,
                entrada INTEGER, saida INTEGER, cache_escrita INTEGER,
                cache_leitura INTEGER, chamadas INTEGER, latencia_ms INTEGER,
                custo_estimado REAL, regime TEXT
            );
            INSERT INTO meta VALUES ('cursor', '2026-08-01T10:00:00Z');
            INSERT INTO processados
                (message_id, acao, em, chamadas_modelo, custo_estimado,
                 tokens_cache_leitura, tokens_cache_escrita)
                VALUES ('<legacy-b@x>', 'rascunhar', '2026-08-01T09:00:00Z',
                        1, 0.05, 29000, 0);
            INSERT INTO consumo (em, ferramenta, chamadas, custo_estimado)
                VALUES ('2026-08-01T08:00:00Z', 'aquecer', 3, 0.5);
        """)
        con.commit()
        con.close()
        return caminho

    # ── nucleo/registo.py, diretamente ───────────────────────────────────
    def test_custo_dos_emails_sem_tabela_consumo(self) -> None:
        con = sqlite3.connect(self._base_sem_tabela_consumo())
        self.addCleanup(con.close)
        d = custo_dos_emails(con)
        self.assertEqual(d["emails"], 1)
        self.assertAlmostEqual(d["custo"], 0.05)
        self.assertEqual(d["chamadas"], 1)
        self.assertEqual(d["cache_leitura"], 29000)

    def test_custo_dos_emails_sem_coluna_origem(self) -> None:
        con = sqlite3.connect(self._base_sem_coluna_origem())
        self.addCleanup(con.close)
        d = custo_dos_emails(con)
        self.assertEqual(d["emails"], 1)
        self.assertAlmostEqual(d["custo"], 0.05)
        self.assertEqual(d["chamadas"], 1)

    def test_consumo_por_ferramenta_sem_tabela(self) -> None:
        """Sem a tabela, não há consumo de ferramenta registado nenhum --
        `[]` é a verdade, não uma falha."""
        con = sqlite3.connect(self._base_sem_tabela_consumo())
        self.addCleanup(con.close)
        self.assertEqual(consumo_por_ferramenta(con), [])

    def test_consumo_por_ferramenta_sem_coluna_origem_preserva_o_que_ja_la_estava(self) -> None:
        """A tabela existe, sem a coluna: as linhas que já lá estavam --
        anteriores à distinção email/ferramenta -- são todas de ferramenta, e
        continuam a aparecer."""
        con = sqlite3.connect(self._base_sem_coluna_origem())
        self.addCleanup(con.close)
        [(ferramenta, chamadas, custo, *_)] = consumo_por_ferramenta(con)
        self.assertEqual(ferramenta, "aquecer")
        self.assertEqual(chamadas, 3)
        self.assertAlmostEqual(custo, 0.5)

    def test_consumo_de_email_sem_tabela_e_sem_coluna_e_zero_e_nao_falha(self) -> None:
        for construtor in (self._base_sem_tabela_consumo,
                          self._base_sem_coluna_origem):
            with self.subTest(base=construtor.__name__):
                con = sqlite3.connect(construtor())
                self.addCleanup(con.close)
                self.assertEqual(consumo_de_email(con),
                                 {"custo": 0.0, "chamadas": 0,
                                  "cache_leitura": 0, "cache_escrita": 0})

    # ── de ponta a ponta, pelo situacao.py ────────────────────────────────
    def test_situacao_preserva_os_valores_legacy_sem_tabela_consumo(self) -> None:
        """O caso visível: uma loja com histórico real a mostrar $0.00 só por
        a base ainda não ter a tabela mais recente."""
        d = situacao.situacao(cfg(db=self._base_sem_tabela_consumo()), dias=9999)
        self.assertEqual(d["processados"], {"rascunhar": 1})
        self.assertAlmostEqual(d["custo"]["emails"], 0.05)
        self.assertAlmostEqual(d["custo"]["total"], 0.05)
        self.assertEqual(d["custo"]["chamadas_de_email"], 1)
        self.assertEqual(d["custo"]["cache_leitura"], 29000)

    def test_situacao_preserva_os_valores_legacy_sem_coluna_origem(self) -> None:
        d = situacao.situacao(cfg(db=self._base_sem_coluna_origem()), dias=9999)
        self.assertEqual(d["processados"], {"rascunhar": 1})
        self.assertAlmostEqual(d["custo"]["emails"], 0.05)
        self.assertAlmostEqual(d["custo"]["ferramentas"], 0.5)
        self.assertAlmostEqual(d["custo"]["total"], 0.55)
        self.assertEqual(d["custo"]["chamadas_de_email"], 1)
        self.assertEqual(d["custo"]["chamadas_de_ferramentas"], 3)
        self.assertEqual(d["custo"]["por_ferramenta"]["aquecer"], 0.5)

    def test_a_base_fica_byte_a_byte_igual_apos_a_leitura(self) -> None:
        """A garantia que interessa mais do que qualquer número: ler o
        instantâneo de uma base legacy não pode ser a forma como ela deixa
        de o ser. Read-only quer dizer isto, e não só "não escrevi por
        querer"."""
        for construtor in (self._base_sem_tabela_consumo,
                          self._base_sem_coluna_origem):
            with self.subTest(base=construtor.__name__):
                caminho = construtor()
                antes = hashlib.sha256(caminho.read_bytes()).hexdigest()
                situacao.situacao(cfg(db=caminho), dias=9999)
                depois = hashlib.sha256(caminho.read_bytes()).hexdigest()
                self.assertEqual(antes, depois)


class FrotaLeDoisSitios(unittest.TestCase):
    """A frota junta os instantâneos das lojas, estejam onde estiverem.

    Não há agente nas máquinas dos clientes, não há porta aberta, não há base
    central e não há credencial nova: é o `ssh` que o deploy já usa a correr o
    `situacao.py` que já lá está.

    A topologia -- que loja está em que máquina -- vive no frota.toml e em mais
    lado nenhum. É isso que permite mudar uma loja de máquina, ou distribuir as
    lojas por várias, sem alterar contrato nenhum.
    """

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.caminho = Path(self.tmp.name) / "frota.toml"

    def _escrever(self, texto: str) -> Path:
        self.caminho.write_text(texto, encoding="utf-8")
        return self.caminho

    def test_uma_loja_local_e_outra_remota_convivem(self) -> None:
        f = self._escrever(
            '[[loja]]\nnome = "aqui"\nlocal = true\nloja_dir = "lojas/prova"\n'
            '[[loja]]\nnome = "la"\nhost = "u@h"\nloja_dir = "lojas/outra"\n')
        lojas = frota.carregar_frota(f)
        self.assertEqual([l["nome"] for l in lojas], ["aqui", "la"])
        self.assertNotIn("ssh", frota.comando(lojas[0]))
        self.assertEqual(frota.comando(lojas[1])[0], "ssh")

    def test_duas_lojas_no_mesmo_host_sao_dois_comandos(self) -> None:
        """A forma que a fase inteira existe para permitir: mesma máquina,
        processos, estados e segredos separados."""
        f = self._escrever(
            '[[loja]]\nnome = "b"\nhost = "u@h"\nloja_dir = "lojas/b"\n'
            'env_file = "/opt/assistente/env/b.env"\n'
            '[[loja]]\nnome = "c"\nhost = "u@h"\nloja_dir = "lojas/c"\n'
            'env_file = "/opt/assistente/env/c.env"\n')
        b, c = frota.carregar_frota(f)
        cmd_b, cmd_c = frota.comando(b)[-1], frota.comando(c)[-1]
        self.assertIn("lojas/b", cmd_b)
        self.assertIn("env/b.env", cmd_b)
        self.assertNotIn("lojas/c", cmd_b)
        self.assertNotIn("env/c.env", cmd_b)
        self.assertIn("lojas/c", cmd_c)

    def test_uma_loja_local_nao_herda_o_ambiente_da_frota(self) -> None:
        """O finding: o comando local copiava o `os.environ` inteiro e trocava
        duas chaves.

        Bastava correr a frota a partir de uma shell onde alguém tivesse
        exportado `ENV_FILE` ou `MAILBOX` de uma loja para o instantâneo da
        seguinte ser tirado com metade da configuração da anterior. Um
        instantâneo errado numa frota é pior do que instantâneo nenhum: parece
        uma resposta.
        """
        loja = {"nome": "b", "local": True, "loja_dir": "lojas/b",
                "env_file": "env/b.env"}
        sujo = {"ENV_FILE": "env/a.env", "LOJA_DIR": "lojas/a",
                "MAILBOX": "apoio@a.invalid", "DB_FILE": "estado/a/x.db",
                "LOJA_FILE": "lojas/a/loja.toml",
                "SHOPIFY_STORE": "loja-a.myshopify.com"}
        with patch.dict(os.environ, sujo):
            ambiente = frota.ambiente_da_loja(loja)
        self.assertEqual(ambiente["LOJA_DIR"], "lojas/b")
        self.assertEqual(ambiente["ENV_FILE"], "env/b.env")
        for chave in ("MAILBOX", "DB_FILE", "LOJA_FILE", "SHOPIFY_STORE"):
            with self.subTest(variavel=chave):
                self.assertNotIn(chave, ambiente)

    def test_o_ambiente_leva_o_que_o_sistema_precisa(self) -> None:
        """Limpar demais era partir o subprocesso: um Python sem PATH nem
        SystemRoot não arranca no Windows."""
        with patch.dict(os.environ, {"PATH": "/usr/bin"}):
            ambiente = frota.ambiente_da_loja(
                {"local": True, "loja_dir": "lojas/x"})
        self.assertEqual(ambiente.get("PATH"), "/usr/bin")

    def test_sem_env_file_declarado_nao_se_inventa_um(self) -> None:
        """Uma loja sem `env_file` no frota.toml usa o `.env` da pasta. Herdar
        o ENV_FILE de quem chamou a frota apontava-a a outra loja."""
        with patch.dict(os.environ, {"ENV_FILE": "env/a.env"}):
            ambiente = frota.ambiente_da_loja(
                {"local": True, "loja_dir": "lojas/x"})
        self.assertNotIn("ENV_FILE", ambiente)

    def test_uma_loja_local_corre_na_pasta_do_projeto(self) -> None:
        """O situacao.py resolve `lojas/<loja>` a partir do diretório de
        trabalho. Correr a frota de outra pasta dava "sem-dados" em todas as
        lojas locais -- e "sem-dados" lê-se como um facto sobre a loja."""
        vistos = {}

        def espiar(*a, **kw):
            vistos.update(kw)
            return type("R", (), {"returncode": 0, "stdout": "{}", "stderr": ""})()

        with patch.object(frota.subprocess, "run", espiar):
            frota.perguntar({"nome": "x", "local": True, "loja_dir": "lojas/prova"})
        self.assertEqual(Path(vistos["cwd"]).resolve(),
                         Path("frota.py").resolve().parent)

    def test_o_ficheiro_de_topologia_nao_escolhe_o_executavel(self) -> None:
        """"Qualquer executável" nomeado num ficheiro de topologia e corrido
        por ssh num servidor de cliente é uma escolha que este ficheiro não
        devia poder fazer."""
        comando = frota.comando({"nome": "x", "host": "u@h",
                                 "loja_dir": "lojas/x",
                                 "python": "/tmp/qualquer-coisa"})
        self.assertNotIn("/tmp/qualquer-coisa", " ".join(comando))
        self.assertIn(frota.PYTHON_REMOTO, comando[-1])
        # E o exemplo versionado deixou de o anunciar.
        exemplo = Path("frota.example.toml").read_text(encoding="utf-8")
        self.assertNotIn('python = ', exemplo)

    def test_um_host_que_parece_uma_opcao_e_recusado(self) -> None:
        """O host entra na linha de comandos antes do comando remoto, onde o
        ssh ainda aceita opções."""
        for mau in ("-oProxyCommand=touch /tmp/x", "-4", "", "u@h com espaco"):
            with self.subTest(host=mau):
                with self.assertRaises(SystemExit):
                    frota.comando({"nome": "x", "host": mau,
                                   "loja_dir": "lojas/x"})

    def test_o_ssh_nunca_pede_palavra_passe(self) -> None:
        """Sem BatchMode, um servidor que peça palavra-passe deixa a frota
        inteira à espera de alguém escrever no teclado."""
        f = self._escrever('[[loja]]\nnome = "x"\nhost = "u@h"\n'
                           'loja_dir = "lojas/x"\n')
        comando = frota.comando(frota.carregar_frota(f)[0])
        self.assertIn("BatchMode=yes", comando)

    def test_sem_ficheiro_diz_o_que_falta(self) -> None:
        with self.assertRaises(SystemExit) as erro:
            frota.carregar_frota(Path(self.tmp.name) / "nao-existe.toml")
        self.assertIn("frota.example.toml", str(erro.exception))

    def test_o_exemplo_versionado_carrega(self) -> None:
        """O ficheiro que se copia tem de ser válido: um exemplo que não carrega
        manda quem o copiou depurar o exemplo."""
        lojas = frota.carregar_frota(Path("frota.example.toml"))
        self.assertGreaterEqual(len(lojas), 2)
        for loja in lojas:
            with self.subTest(loja=loja.get("nome")):
                self.assertIn("loja_dir", loja)

    def test_a_frota_nao_escreve_nem_executa_mais_nada(self) -> None:
        """Uma ferramenta de frota que age é orquestração, e orquestração é
        outra fase -- com outras garantias e outro tipo de revisão."""
        origem = Path("frota.py").read_text(encoding="utf-8")
        for proibido in ("systemctl", "restart", "rm ", "install", "write_text"):
            with self.subTest(proibido=proibido):
                self.assertNotIn(proibido, origem)

    def test_o_frota_toml_nao_e_versionado(self) -> None:
        """Tem endereços de servidores de clientes. Mesma regra do .env."""
        ignorados = Path(".gitignore").read_text(encoding="utf-8")
        self.assertIn("frota.toml", ignorados)
        self.assertIn("!frota.example.toml", ignorados)


class LojaParadaEDetetada(unittest.TestCase):
    """O juízo que decide se alguém é acordado, e a distinção que ele tem de
    manter.

    **Inacessível nunca é saudável.** É a mesma distinção que a sonda de restos
    do deploy/enviar.sh faz com o código 9: um servidor que não respondeu não é
    um servidor limpo, é um servidor sobre o qual ninguém sabe nada.
    """

    def _loja(self, **over) -> dict:
        base = {"nome": "x", "local": True, "loja_dir": "lojas/prova"}
        base.update(over)
        return base

    def test_um_host_inacessivel_nao_conta_como_saudavel(self) -> None:
        d = frota._inacessivel(self._loja(local=False, host="u@h"),
                               "não respondeu em 30s")
        self.assertFalse(d["viva"])
        self.assertEqual(d["estado"], "inacessivel")
        self.assertIn("30s", d["nota"])

    def test_uma_resposta_que_nao_e_o_documento_e_inacessivel(self) -> None:
        """Um servidor que devolve uma mensagem de erro do shell não está a
        dizer que está bem -- está a dizer que ninguém sabe."""
        with patch.object(frota.subprocess, "run", lambda *a, **k: type(
                "R", (), {"returncode": 0, "stdout": "bash: situacao.py: not found",
                          "stderr": ""})()):
            d = frota.perguntar(self._loja())
        self.assertEqual(d["estado"], "inacessivel")
        self.assertFalse(d["viva"])

    def test_um_timeout_aparece_como_problema_e_nao_some(self) -> None:
        def rebenta(*a, **k):
            raise subprocess.TimeoutExpired("ssh", frota.TIMEOUT)

        with patch.object(frota.subprocess, "run", rebenta):
            d = frota.perguntar(self._loja(local=False, host="u@h"))
        self.assertEqual(d["estado"], "inacessivel")

    def test_uma_loja_viva_passa_com_o_documento_dela(self) -> None:
        documento = {"contrato": "situacao/1", "loja": "x", "viva": True,
                     "estado": "ok", "saude": "ok", "custo": {"total": 1.5}}
        with patch.object(frota.subprocess, "run", lambda *a, **k: type(
                "R", (), {"returncode": 0, "stdout": json.dumps(documento),
                          "stderr": ""})()):
            d = frota.perguntar(self._loja())
        self.assertTrue(d["viva"])
        self.assertEqual(d["onde"], "local")

    # ── viva não é saudável ──────────────────────────────────────────────
    def test_uma_loja_a_falhar_nao_e_saudavel(self) -> None:
        """"Correu há pouco" e "está a servir os clientes dela" são perguntas
        diferentes. Uma loja pode correr de dois em dois minutos, certinha, e
        falhar todas as passagens contra o Graph desde ontem -- e enquanto isto
        foi um só campo, aparecia na frota igual a uma saudável."""
        self.assertEqual(situacao.saude(True, "erro-graph"), "degradada")
        self.assertEqual(situacao.saude(True, "erro-saida"), "degradada")
        self.assertEqual(situacao.saude(True, "erro-inesperado"), "degradada")
        self.assertEqual(situacao.saude(True, "falhas"), "degradada")

    def test_falhas_seguidas_tambem_degradam(self) -> None:
        self.assertEqual(situacao.saude(True, "ok", falhas_seguidas=2), "degradada")
        self.assertEqual(situacao.saude(True, "ok", falhas_seguidas=0), "ok")

    def test_uma_loja_parada_e_parada_venha_o_estado_que_vier(self) -> None:
        self.assertEqual(situacao.saude(False, "ok"), "parada")

    def test_um_relogio_no_futuro_nao_conta_como_vivo(self) -> None:
        """Não é sinal de saúde: ou o relógio da máquina está errado, ou alguém
        escreveu na base à mão. Sem este limite, um relógio adiantado um dia
        dava uma loja eternamente viva -- e a frota deixava de ver que parou."""
        futuro = (datetime.now(timezone.utc) + timedelta(hours=6)).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        self.assertFalse(situacao.esta_viva(futuro))
        # Uma folga pequena continua a passar: relógios não estão todos ao
        # segundo, e uma loja não pode piscar por causa disso.
        quase_agora = (datetime.now(timezone.utc) + timedelta(minutes=1)).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        self.assertTrue(situacao.esta_viva(quase_agora))

    def test_a_frota_conta_as_degradadas_como_precisando_de_atencao(self) -> None:
        degradada = {"contrato": "situacao/1", "loja": "a", "viva": True,
                     "estado": "erro-graph", "saude": "degradada"}
        with patch.object(frota, "carregar_frota",
                          lambda c: [{"nome": "a", "local": True,
                                      "loja_dir": "lojas/prova"}]), \
             patch.object(frota, "perguntar", lambda l: dict(degradada)), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(frota.main([]), 1)

    # ── o contrato é validado, não acreditado ────────────────────────────
    def _resposta(self, saida: str, codigo: int = 0) -> dict:
        with patch.object(frota.subprocess, "run", lambda *a, **k: type(
                "R", (), {"returncode": codigo, "stdout": saida, "stderr": ""})()):
            return frota.perguntar({"nome": "b", "local": True,
                                    "loja_dir": "lojas/b"})

    def test_um_codigo_de_saida_mau_manda_mesmo_com_json_bonito(self) -> None:
        """Um processo que saiu com 255 e imprimiu um documento a dizer-se
        saudável está a dizer duas coisas contraditórias, e a que se acredita é
        a do sistema operativo."""
        bom = json.dumps({"contrato": "situacao/1", "loja": "b", "viva": True,
                          "estado": "ok", "saude": "ok"})
        d = self._resposta(bom, codigo=255)
        self.assertEqual(d["estado"], "inacessivel")

    def test_o_documento_da_loja_errada_e_recusado(self) -> None:
        """O caso que mais interessa, e o mais silencioso: pedir a B e receber
        o de A dá uma frota onde A aparece duas vezes, saudável, e B nunca
        aparece parada."""
        de_outra = json.dumps({"contrato": "situacao/1", "loja": "a",
                               "viva": True, "estado": "ok", "saude": "ok"})
        d = self._resposta(de_outra)
        self.assertEqual(d["estado"], "inacessivel")
        self.assertIn("pedi a loja", d["nota"])

    def test_um_identificador_diferente_do_esperado_e_recusado(self) -> None:
        documento = json.dumps({"contrato": "situacao/1", "loja": "b",
                                "identificador": "outra-coisa", "viva": True,
                                "estado": "ok", "saude": "ok"})
        with patch.object(frota.subprocess, "run", lambda *a, **k: type(
                "R", (), {"returncode": 0, "stdout": documento, "stderr": ""})()):
            d = frota.perguntar({"nome": "b", "local": True, "loja_dir": "lojas/b",
                                 "identificador": "o-esperado"})
        self.assertEqual(d["estado"], "inacessivel")
        self.assertIn("identificador", d["nota"])

    def test_um_booleano_em_texto_e_recusado(self) -> None:
        """`"viva": "false"` é uma string verdadeira. Uma loja parada passava a
        aparecer viva por causa de umas aspas."""
        d = self._resposta(json.dumps({"contrato": "situacao/1", "loja": "b",
                                       "viva": "false", "estado": "ok",
                                       "saude": "ok"}))
        self.assertEqual(d["estado"], "inacessivel")
        self.assertIn("booleano", d["nota"])

    def test_uma_lista_nao_e_um_documento(self) -> None:
        d = self._resposta("[]")
        self.assertEqual(d["estado"], "inacessivel")

    def test_um_contrato_de_outra_versao_e_recusado(self) -> None:
        """Um documento de outra versão pode ter os mesmos campos com outro
        significado, e isso lê-se pior do que não ter documento nenhum."""
        d = self._resposta(json.dumps({"contrato": "situacao/2", "loja": "b",
                                       "viva": True, "estado": "ok",
                                       "saude": "ok"}))
        self.assertEqual(d["estado"], "inacessivel")
        self.assertIn("contrato", d["nota"])

    def test_uma_loja_invalida_nao_derruba_a_recolha_das_outras(self) -> None:
        lojas = [{"nome": "boa", "local": True, "loja_dir": "lojas/boa"},
                 {"nome": "ma", "local": True, "loja_dir": "lojas/ma"}]
        boa = {"contrato": "situacao/1", "loja": "boa", "viva": True,
               "estado": "ok", "saude": "ok"}

        def responder(l):
            if l["nome"] == "boa":
                return dict(boa)
            return frota._inacessivel(l, "resposta inválida")

        saida = io.StringIO()
        with patch.object(frota, "carregar_frota", lambda c: lojas), \
             patch.object(frota, "perguntar", responder), \
             contextlib.redirect_stdout(saida):
            codigo = frota.main([])
        self.assertEqual(codigo, 1)
        self.assertIn("boa", saida.getvalue())
        self.assertIn("ma", saida.getvalue())

    def test_o_codigo_de_saida_diz_se_ha_alguma_a_precisar_de_atencao(self) -> None:
        """Assim isto serve num cron sem ninguém ter de ler a tabela."""
        vivas = {"contrato": "situacao/1", "loja": "a", "viva": True,
                 "estado": "ok", "saude": "ok"}
        with patch.object(frota, "carregar_frota",
                          lambda c: [{"nome": "a", "local": True,
                                      "loja_dir": "lojas/prova"}]), \
             patch.object(frota, "perguntar", lambda l: dict(vivas)), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(frota.main([]), 0)
        with patch.object(frota, "carregar_frota",
                          lambda c: [{"nome": "a", "local": True,
                                      "loja_dir": "lojas/prova"}]), \
             patch.object(frota, "perguntar",
                          lambda l: dict(vivas, viva=False, saude="parada")), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(frota.main([]), 1)

    # ── um documento coerente consigo mesmo, e não só bem tipado ─────────
    #
    # A validação de tipos (test_um_booleano_em_texto_e_recusado, acima)
    # garantia que `viva` era um bool e `saude` era texto -- mas não que os
    # três campos concordassem entre si. Um documento com
    # `viva=false, estado=falhas, saude=ok` passava os testes de tipo todos, e
    # a frota tratava uma loja parada e a falhar como saudável: o próprio
    # ponto da validação, contornado por um documento que se contradiz a si
    # mesmo em vez de mal formado.

    def test_saude_ok_com_viva_false_e_recusado(self) -> None:
        """A reprodução exata do achado: os três campos são individualmente
        válidos, e a combinação não é."""
        d = self._resposta(json.dumps({"contrato": "situacao/1", "loja": "b",
                                       "viva": False, "estado": "falhas",
                                       "saude": "ok"}))
        self.assertEqual(d["estado"], "inacessivel")
        self.assertIn("viva", d["nota"])
        # E o exit code, de ponta a ponta: já não é 0 para uma loja parada.
        with patch.object(frota, "carregar_frota",
                          lambda c: [{"nome": "b", "local": True,
                                      "loja_dir": "lojas/b"}]), \
             patch.object(frota.subprocess, "run", lambda *a, **k: type(
                 "R", (), {"returncode": 0, "stdout": json.dumps(
                     {"contrato": "situacao/1", "loja": "b", "viva": False,
                      "estado": "falhas", "saude": "ok"}), "stderr": ""})()), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(frota.main([]), 1)

    def test_saude_ok_com_estado_mau_e_recusado(self) -> None:
        """A loja está viva -- corre de dois em dois minutos -- mas o próprio
        `estado` que o documento traz é um dos que situacao.py considera não
        saudáveis. `saude=ok` não pode dizer o contrário do `estado` no mesmo
        documento."""
        for estado_mau in ("erro-graph", "erro-saida", "erro-inesperado",
                           "falhas"):
            with self.subTest(estado=estado_mau):
                d = self._resposta(json.dumps({
                    "contrato": "situacao/1", "loja": "b", "viva": True,
                    "estado": estado_mau, "saude": "ok"}))
                self.assertEqual(d["estado"], "inacessivel")
                self.assertIn("estado", d["nota"])

    def test_saude_fora_do_vocabulario_e_recusado(self) -> None:
        """Só três valores existem (situacao.py, saude()). Qualquer outro --
        de um bug, de uma versão futura do contrato, ou de uma resposta
        forjada -- não pode ser aceite só porque é uma string."""
        for saude_estranha in ("excelente", "OK", "", "None", "ótima"):
            with self.subTest(saude=saude_estranha):
                d = self._resposta(json.dumps({
                    "contrato": "situacao/1", "loja": "b", "viva": True,
                    "estado": "ok", "saude": saude_estranha}))
                self.assertEqual(d["estado"], "inacessivel")
                self.assertIn("vocabulário", d["nota"])

    def test_documentos_coerentes_continuam_todos_a_passar(self) -> None:
        """A correção não pode reprovar o que já era válido -- as três
        combinações que situacao.saude() produz de facto."""
        for viva, estado, saude_esperada in (
            (True, "ok", "ok"),
            (True, "erro-graph", "degradada"),
            (False, "sem-mensagens", "parada"),
            (False, "ok", "parada"),
        ):
            with self.subTest(viva=viva, estado=estado, saude=saude_esperada):
                d = self._resposta(json.dumps({
                    "contrato": "situacao/1", "loja": "b", "viva": viva,
                    "estado": estado, "saude": saude_esperada}))
                self.assertNotEqual(d["estado"], "inacessivel")
                self.assertEqual(d["saude"], saude_esperada)


class AmbientePorLoja(unittest.TestCase):
    """Os segredos passam a poder ser por loja, e não por pasta de instalação.

    O `.env` é lido a partir da pasta do projeto. Enquanto cada loja teve o seu
    servidor, chegou. No momento em que duas lojas partilham uma máquina --
    que é o que esta fase existe para permitir -- passa a ser um ficheiro de
    segredos partilhado entre dois clientes.

    A separação de estado já tinha resolvido isto do lado dos dados
    (estado/<loja>/); do lado das credenciais continuava aberto.

    O pior caso não é partilhar, é **misturar**: se os dois ficheiros fossem
    carregados, uma variável em falta no ficheiro da loja B era silenciosamente
    preenchida pelo valor da loja A. A SHOPIFY_STORE de um cliente a responder
    pela do outro, sem nada o assinalar.
    """

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        guardado = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(guardado)))
        os.environ.pop("ENV_FILE", None)
        # Um processo acabado de arrancar não tem memória de leituras
        # anteriores. Sem isto, a lista de injetadas atravessava testes.
        nucleo.config._INJETADAS.clear()
        self.addCleanup(nucleo.config._INJETADAS.clear)

    def _ficheiro(self, nome: str, texto: str) -> Path:
        caminho = Path(self.tmp.name) / nome
        caminho.write_text(texto, encoding="utf-8")
        return caminho

    def test_sem_env_file_le_o_ficheiro_da_pasta(self) -> None:
        """Uma instalação existente não sabe que isto aconteceu: sem ENV_FILE,
        o ficheiro é o mesmo que sempre foi -- o que o dotenv encontra a subir
        a partir do projeto.

        A asserção é sobre o valor que chega ao ambiente, e não sobre a forma
        da chamada: o que tem de continuar igual é o resultado."""
        alvo = self._ficheiro("como-um-env-da-pasta", "MAILBOX=antigo@x.invalid\n")
        os.environ.pop("MAILBOX", None)
        with patch.object(nucleo.config, "find_dotenv", lambda **k: str(alvo)):
            nucleo.config.carregar_ambiente()
        self.assertEqual(os.environ.get("MAILBOX"), "antigo@x.invalid")

    def test_sem_env_file_e_sem_ficheiro_nenhum_nao_rebenta(self) -> None:
        """Uma árvore acabada de clonar não tem .env. O eval.py corre nela."""
        with patch.object(nucleo.config, "find_dotenv", lambda **k: ""):
            nucleo.config.carregar_ambiente()  # não levanta

    def test_com_env_file_le_esse_e_nao_o_da_pasta(self) -> None:
        alvo = self._ficheiro("loja-b.env", "MAILBOX=b@b.invalid\n")
        chamadas = []
        with patch.dict(os.environ, {"ENV_FILE": str(alvo)}), \
             patch.object(nucleo.config, "load_dotenv",
                          lambda *a, **k: chamadas.append(a)):
            nucleo.config.carregar_ambiente()
        self.assertEqual(chamadas, [(str(alvo),)])

    def test_um_env_file_inexistente_para_o_arranque(self) -> None:
        """A alternativa seria cair no .env da pasta -- que é exatamente a
        mistura que isto existe para impedir, e no pior momento possível:
        quando alguém se enganou no caminho."""
        with patch.dict(os.environ, {"ENV_FILE": str(Path(self.tmp.name) / "nao.env")}):
            with self.assertRaises(SystemExit) as erro:
                nucleo.config.carregar_ambiente()
        self.assertIn("ENV_FILE", str(erro.exception))
        self.assertIn("segredos de outra", str(erro.exception))

    # As variáveis que uma loja traz e a seguinte não pode herdar. A caixa e a
    # loja da plataforma são as caras: um assistente a responder da caixa certa
    # com as encomendas de outra empresa.
    HERDAVEIS = ("MAILBOX", "SHOPIFY_STORE", "LOJA_DIR", "DB_FILE", "LOJA_FILE")

    def test_a_segunda_leitura_esquece_a_primeira(self) -> None:
        """O teste que fecha a fuga entre leituras, **sem limpar nada pelo
        meio**.

        Carregar a loja A e a seguir a loja B, no mesmo processo, deixava a B
        com tudo o que a A tinha trazido e o ficheiro dela não declarava: o
        load_dotenv não sobrepõe o que já está no ambiente, e o que já lá
        estava era da A.

        Limpar as variáveis à mão entre as duas leituras -- que era o que este
        teste fazia -- escondia exatamente o defeito que ele diz testar.
        """
        a_env = self._ficheiro("a.env",
                               "MAILBOX=apoio@a.invalid\n"
                               "SHOPIFY_STORE=loja-a.myshopify.com\n"
                               "LOJA_DIR=lojas/a\n"
                               "DB_FILE=estado/a/assistente.db\n")
        b_env = self._ficheiro("b.env", "MAILBOX=apoio@b.invalid\n")
        for chave in self.HERDAVEIS:
            os.environ.pop(chave, None)

        os.environ["ENV_FILE"] = str(a_env)
        nucleo.config.carregar_ambiente()
        self.assertEqual(os.environ.get("MAILBOX"), "apoio@a.invalid")
        self.assertEqual(os.environ.get("SHOPIFY_STORE"), "loja-a.myshopify.com")

        # Nada é limpo aqui. É este o cenário.
        os.environ["ENV_FILE"] = str(b_env)
        nucleo.config.carregar_ambiente()
        self.assertEqual(os.environ.get("MAILBOX"), "apoio@b.invalid")
        for chave in ("SHOPIFY_STORE", "LOJA_DIR", "DB_FILE"):
            with self.subTest(variavel=chave):
                self.assertIsNone(os.environ.get(chave),
                                  f"a loja B herdou {chave} da loja A")

    def test_o_que_o_processo_definiu_sobrevive_a_troca_de_loja(self) -> None:
        """A outra metade da regra, e a que não pode partir-se ao corrigir a
        primeira: uma unidade do systemd que passe LOJA_DIR manda, e continua a
        mandar depois de uma segunda leitura."""
        a_env = self._ficheiro("a2.env", "LOJA_DIR=lojas/do-ficheiro-a\n")
        b_env = self._ficheiro("b2.env", "LOJA_DIR=lojas/do-ficheiro-b\n")
        os.environ["LOJA_DIR"] = "lojas/do-processo"

        for caminho in (a_env, b_env):
            os.environ["ENV_FILE"] = str(caminho)
            nucleo.config.carregar_ambiente()
            self.assertEqual(os.environ["LOJA_DIR"], "lojas/do-processo")

    def test_esquecer_nao_apaga_o_que_nao_foi_injetado(self) -> None:
        """A lista dá licença para apagar. Uma chave apagada por engano é uma
        variável que o processo tinha e deixou de ter."""
        os.environ["UMA_COISA_DO_PROCESSO"] = "fica"
        alvo = self._ficheiro("c2.env", "OUTRA_COISA=vai\n")
        os.environ["ENV_FILE"] = str(alvo)
        nucleo.config.carregar_ambiente()
        nucleo.config.carregar_ambiente()
        self.assertEqual(os.environ.get("UMA_COISA_DO_PROCESSO"), "fica")
        self.assertEqual(os.environ.get("OUTRA_COISA"), "vai")

    def test_a_variavel_do_processo_continua_a_ganhar(self) -> None:
        """Um systemd que passe LOJA_DIR na unidade tem de ganhar ao ficheiro,
        como já ganhava ao .env."""
        alvo = self._ficheiro("c.env", "LOJA_DIR=lojas/do-ficheiro\n")
        with patch.dict(os.environ, {"ENV_FILE": str(alvo),
                                     "LOJA_DIR": "lojas/do-processo"}):
            nucleo.config.carregar_ambiente()
            self.assertEqual(os.environ["LOJA_DIR"], "lojas/do-processo")

    # ── o --caixa do eval.py é um valor explícito do processo ────────────
    #
    # A regressão que a pré-revisão encontrou, e que só aparece com ENV_FILE
    # definido: a primeira leitura injetava a MAILBOX do ficheiro e ficava dona
    # dela; o `--caixa` escrevia por cima; e a segunda leitura -- a que
    # acontece dentro do carregar_config() -- esquecia a chave, porque era
    # sua, e repunha a da loja. O `--caixa` deixava de ter efeito nenhum, em
    # silêncio, com o cabeçalho a anunciar uma caixa que ninguém pediu.

    def _correr_eval(self, *argv, **ambiente) -> str:
        base = {"LOJA_DIR": "lojas/prova", "FORNECEDOR": "falso",
                "PLATAFORMA": "falsa", "FORNECEDOR_IA": "falso"}
        base.update(ambiente)
        saida = io.StringIO()
        with patch.dict(os.environ, base), \
             patch.object(nucleo.config, "ESTADO", Path(self.tmp.name) / "estado"), \
             contextlib.redirect_stdout(saida):
            os.environ.pop("MAILBOX", None)
            os.environ.pop("DB_FILE", None)
            nucleo.config._INJETADAS.clear()
            eval_modulo.main(["--triagem", *argv])
        return saida.getvalue()

    def test_a_caixa_pedida_ganha_a_do_ficheiro(self) -> None:
        alvo = self._ficheiro("loja-b.env", "MAILBOX=apoio@b.invalid\n")
        texto = self._correr_eval("--caixa", "outra@caixa-pedida.invalid",
                                  ENV_FILE=str(alvo))
        self.assertIn("caixa outra@caixa-pedida.invalid", texto)
        self.assertNotIn("apoio@b.invalid", texto)

    def test_sem_caixa_pedida_vale_a_do_ficheiro(self) -> None:
        """A outra metade: o `--caixa` não pode ser a única forma de a caixa
        certa chegar ao ensaio."""
        alvo = self._ficheiro("loja-b2.env", "MAILBOX=apoio@b.invalid\n")
        self.assertIn("caixa apoio@b.invalid",
                      self._correr_eval(ENV_FILE=str(alvo)))

    def test_sem_ficheiro_nenhum_ha_uma_caixa_de_recurso(self) -> None:
        """O comportamento legacy: numa árvore acabada de clonar, sem ENV_FILE
        e sem .env, o ensaio corre à mesma."""
        with patch.object(nucleo.config, "find_dotenv", lambda **k: ""):
            self.assertIn("caixa apoio@loja.pt", self._correr_eval())

    def test_a_caixa_pedida_nunca_entra_na_lista_de_injetadas(self) -> None:
        """A causa, fixada onde ela vive: um valor do processo não pode ser
        registado como tendo vindo do ficheiro, ou a leitura seguinte apaga-o."""
        alvo = self._ficheiro("loja-b3.env", "MAILBOX=apoio@b.invalid\n")
        os.environ.pop("MAILBOX", None)
        os.environ["ENV_FILE"] = str(alvo)
        os.environ["MAILBOX"] = "explicita@x.invalid"   # como o --caixa faz
        nucleo.config.carregar_ambiente()
        self.assertNotIn("MAILBOX", nucleo.config._INJETADAS)
        nucleo.config.carregar_ambiente()   # a segunda leitura, a que apagava
        self.assertEqual(os.environ["MAILBOX"], "explicita@x.invalid")

    def test_o_caixa_e_lido_antes_do_ambiente(self) -> None:
        """A ordem é a correção. Escrita como teste porque uma reescrita que a
        troque não dá erro nenhum -- dá um `--caixa` sem efeito."""
        origem = Path("eval.py").read_text(encoding="utf-8")
        self.assertLess(origem.index('os.environ["MAILBOX"] = args.caixa'),
                        origem.index("a.carregar_ambiente()"))
        # E a omissão continua depois, que é a ordem oposta e igualmente
        # deliberada: senão o setdefault ganhava à caixa da loja.
        self.assertGreater(origem.index('os.environ.setdefault("MAILBOX"'),
                           origem.index("a.carregar_ambiente()"))

    def test_o_carregar_config_passa_por_aqui(self) -> None:
        """A guarda não vale nada se houver um caminho que a contorne."""
        origem = Path("nucleo/config.py").read_text(encoding="utf-8")
        self.assertIn("carregar_ambiente()", origem)

    def test_ninguem_carrega_o_ambiente_por_fora(self) -> None:
        """A porta central só é central se for a única.

        Havia três portas laterais -- o eval.py, o aprender.py e o
        deploy/alertar.py chamavam `load_dotenv()` diretamente, e um
        `load_dotenv()` lê o `.env` da pasta mesmo com ENV_FILE definido. Numa
        máquina com duas lojas, isso é a caixa, o webhook ou a loja da
        plataforma de um cliente a entrar no processo de outro.

        Conta chamadas e não texto: a prosa dos comentários fala destas
        funções para explicar porque não se usam.
        """
        permitidos = {"nucleo/config.py"}
        raiz = Path(".")
        ficheiros = [p for p in raiz.glob("*.py")]
        for pacote in ("nucleo", "correio", "comercio", "ia", "admissao", "deploy"):
            ficheiros += list((raiz / pacote).glob("*.py"))

        for caminho in ficheiros:
            if caminho.name == "test_assistente.py":
                continue
            if caminho.as_posix() in permitidos:
                continue
            arvore = ast.parse(caminho.read_text(encoding="utf-8"), str(caminho))
            chamadas = {
                no.func.id if isinstance(no.func, ast.Name) else no.func.attr
                for no in ast.walk(arvore)
                if isinstance(no, ast.Call)
                and isinstance(no.func, (ast.Name, ast.Attribute))
            }
            with self.subTest(modulo=caminho.as_posix()):
                for proibida in ("load_dotenv", "dotenv_values"):
                    self.assertNotIn(
                        proibida, chamadas,
                        f"{caminho.as_posix()} carrega o ambiente por fora do "
                        "carregar_ambiente()")

    def test_com_env_file_o_ficheiro_da_pasta_nem_e_procurado(self) -> None:
        """O cenário do finding, no ponto onde ele acontece: o `.env` da pasta
        tem a loja A, o ENV_FILE aponta para a B. O ficheiro da A não pode ser
        lido -- nem sequer procurado."""
        b_env = self._ficheiro("so-b.env", "MAILBOX=apoio@b.invalid\n")
        os.environ.pop("MAILBOX", None)

        def nao_devia_ser_chamado(**kw):
            raise AssertionError("procurou o .env da pasta com ENV_FILE definido")

        os.environ["ENV_FILE"] = str(b_env)
        with patch.object(nucleo.config, "find_dotenv", nao_devia_ser_chamado):
            nucleo.config.carregar_ambiente()
        self.assertEqual(os.environ.get("MAILBOX"), "apoio@b.invalid")


class AlertarPorCaminhoAbsoluto(unittest.TestCase):
    """O deploy/alertar.py, corrido exatamente como a unidade o corre.

    A unidade não invoca `python deploy/alertar.py` a partir da raiz: invoca
    `/opt/assistente/.venv/bin/python /opt/assistente/deploy/alertar.py`, por
    caminho absoluto. Para um script invocado assim, o Python põe
    `sys.path[0]` na pasta que o contém -- `deploy/` -- e não usa o
    `WorkingDirectory` da unidade para nada disto. O `import nucleo` falhava
    sempre nesse arranque, engolido em silêncio pelo `except` que o próprio
    ficheiro já tinha: o aviso saía para o journal, mas nunca lia o
    `ENV_FILE`, e o webhook da loja nunca disparava.

    Os testes correm um subprocesso a sério, sem `PYTHONPATH`, com o mesmo
    caminho absoluto e o mesmo `WorkingDirectory` que a unidade declara --
    é a única forma de provar isto sem depender de o processo de teste já
    ter o projeto no `sys.path`.
    """

    RAIZ = Path(__file__).resolve().parent
    SCRIPT = RAIZ / "deploy" / "alertar.py"

    def _ambiente_minimo(self, **extra: str) -> dict:
        """O mínimo para o Python arrancar no sistema operativo -- sem
        PYTHONPATH, e sem nenhuma variável de uma loja anterior."""
        base = {chave: os.environ[chave] for chave in
                ("PATH", "PATHEXT", "SystemRoot", "SYSTEMROOT", "SystemDrive",
                 "COMSPEC", "TEMP", "TMP", "HOME", "USERPROFILE")
                if chave in os.environ}
        base.update(extra)
        return base

    def _correr(self, **ambiente_extra: str) -> subprocess.CompletedProcess:
        # O filho e a leitura combinam a codificação do stderr: o filho
        # escreve em UTF-8 (PYTHONIOENCODING só mexe nos fluxos padrão, não no
        # sys.path, no import nem no cwd) e o `text=True` lê em UTF-8. Sem
        # isto, o filho usava a página de código do sistema (cp1252) e o
        # processo de teste a sua própria -- UTF-8 com PYTHONUTF8=1 -- e a
        # thread de leitura falhava com UnicodeDecodeError no «ã».
        ambiente = self._ambiente_minimo(PYTHONIOENCODING="utf-8")
        ambiente.update(ambiente_extra)
        return subprocess.run(
            [sys.executable, str(self.SCRIPT)],
            cwd=str(self.RAIZ),  # o WorkingDirectory=/opt/assistente da unidade
            env=ambiente,
            capture_output=True, text=True, encoding="utf-8", timeout=15,
        )

    def test_corre_por_caminho_absoluto_sem_pythonpath(self) -> None:
        """A reprodução exata do finding: sem isto, o stderr dizia "sem
        ambiente (ModuleNotFoundError)"."""
        r = self._correr()
        self.assertNotIn("sem ambiente", r.stderr)
        self.assertNotIn("ModuleNotFoundError", r.stderr)
        self.assertEqual(r.returncode, 0)

    def test_o_env_file_e_mesmo_lido_neste_arranque(self) -> None:
        """Não chega o import não falhar: a prova é o ENV_FILE ter sido lido
        e usado. Um webhook para uma porta que recusa a ligação (127.0.0.1:1)
        falha de imediato -- e só é tentado se o carregar_ambiente() tiver
        corrido."""
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env_file = Path(self.tmp.name) / "loja.env"
        env_file.write_text("ALERTA_WEBHOOK_URL=http://127.0.0.1:1/nope\n",
                            encoding="utf-8")
        r = self._correr(ENV_FILE=str(env_file))
        self.assertIn("falhou a enviar o alerta", r.stderr)

    def test_sem_env_file_continua_a_avisar_so_para_o_journal(self) -> None:
        """O comportamento sem nenhum ambiente configurado: escreve para o
        stderr e sai com 0, como sempre fez."""
        r = self._correr()
        self.assertIn("falhou.", r.stderr)
        self.assertEqual(r.returncode, 0)


class NomeTecnicoDeLoja(unittest.TestCase):
    """O nome da pasta não é o nome comercial.

    O nome técnico aparece no nome de uma unidade do systemd
    (`assistente@%i.service`), num caminho de ficheiro, num comando remoto por
    `ssh` e numa linha de tabela. Um nome com um espaço lá dentro não é um nome
    difícil -- é um nome que parte essas quatro coisas, cada uma à sua maneira
    e nenhuma delas de forma óbvia.

    "Cerâmica do Norte" é o nome comercial e vive no `[loja] nome` do
    loja.toml, que entra no prompt. O slug é `ceramica-do-norte`.

    Duas regras e não uma, de propósito: a estrita aplica-se onde um nome
    **novo** é escolhido; a mínima, ao que já existe. Uma instalação que corre
    há meses com um nome fora da regra não pode deixar de arrancar por causa
    desta ronda -- renomear uma loja move estado e tem procedimento próprio.
    """

    def test_a_regra_dos_nomes_novos(self) -> None:
        for bom in ("ceramica-do-norte", "prova", "loja_1", "a-b.c", "x1"):
            with self.subTest(nome=bom):
                self.assertTrue(nucleo.config.slug_valido(bom))
        for mau in ("Loja", "com espaco", "-inicio", "fim-", "", "a",
                    "a" * 40, "loja/outra", "x;y", "acentuação"):
            with self.subTest(nome=mau):
                self.assertFalse(nucleo.config.slug_valido(mau))

    def test_criar_uma_loja_com_nome_mau_e_recusado(self) -> None:
        """É aqui que o nome nasce, e é aqui que se apanha: depois de a loja
        existir, mudá-lo obriga a mover estado."""
        with self.assertRaises(SystemExit) as erro:
            criar_loja._nome_da_loja("Loja Com Espaços")
        self.assertIn("nome técnico", str(erro.exception))

    def test_criar_uma_loja_com_nome_bom_passa(self) -> None:
        self.assertEqual(criar_loja._nome_da_loja("lojas/ceramica-do-norte"),
                         "ceramica-do-norte")

    def test_uma_loja_ja_instalada_com_nome_legado_continua_a_arrancar(self) -> None:
        """A compatibilidade que não se sacrifica: o mínimo recusa o que parte
        um caminho ou uma shell, e mais nada."""
        self.assertEqual(
            nucleo.config.confirmar_nome_utilizavel("Loja_Antiga_2024"),
            "Loja_Antiga_2024")

    def test_um_nome_perigoso_para_o_arranque(self) -> None:
        for mau in ("com espaco", "x;rm -rf /", "..", "-x", "a`b`", "a$b"):
            with self.subTest(nome=mau):
                with self.assertRaises(SystemExit):
                    nucleo.config.confirmar_nome_utilizavel(mau)

    def test_a_frota_recusa_um_nome_que_parte_o_comando(self) -> None:
        with self.assertRaises(SystemExit):
            frota.nome_da_loja({"nome": "loja; rm -rf /", "loja_dir": "lojas/x"})

    def test_a_frota_aceita_um_nome_legado(self) -> None:
        """Excluir da frota precisamente a loja mais antiga seria o contrário
        do objetivo."""
        self.assertEqual(
            frota.nome_da_loja({"nome": "Loja_Antiga", "loja_dir": "lojas/x"}),
            "Loja_Antiga")

    def test_o_instalador_recusa_um_nome_mau(self) -> None:
        """A mesma regra, escrita no shell porque o script corre antes de haver
        Python garantido."""
        guiao = Path("deploy/instalar-loja.sh").read_text(encoding="utf-8")
        self.assertIn("*[!a-z0-9._-]* | -* | *- )", guiao)
        self.assertIn("Nome de loja invalido", guiao)


class UnitsSemLojaLiteral(unittest.TestCase):
    """As unidades do systemd passam a ser uma por loja, sem edição à mão.

    O guião mandava copiar quatro unidades e renomeá-las por loja, acertando o
    `Unit=` de cada timer e o `OnFailure=` do serviço. Com três clientes eram
    doze ficheiros editados à mão, e cada um deles uma oportunidade de apontar
    uma loja para o estado de outra -- que é a falha mais cara que este sistema
    pode ter.

    Uma unidade modelo (`assistente@.service`) resolve-o: `systemctl enable
    assistente@a-sua-loja.timer` e mais nada. O que estes testes protegem é a
    condição que o torna verdade -- **nenhum modelo pode nomear uma loja**.
    """

    PASTA = Path("deploy")

    def modelos(self) -> list[Path]:
        return sorted(p for p in self.PASTA.iterdir() if "@" in p.name)

    def test_ha_modelos(self) -> None:
        nomes = {p.name for p in self.modelos()}
        for esperado in ("assistente@.service", "assistente@.timer",
                         "assistente-aquecer@.service", "assistente-aquecer@.timer",
                         "assistente-perguntas@.service", "assistente-perguntas@.timer",
                         "assistente-alerta@.service"):
            with self.subTest(unidade=esperado):
                self.assertIn(esperado, nomes)

    def test_nenhum_modelo_nomeia_uma_loja(self) -> None:
        """A condição toda. Um nome de loja num modelo dava a mesma loja a
        todas as instâncias -- e uma delas a servir clientes de outra."""
        lojas = [p.name for p in Path("lojas").iterdir() if p.is_dir()]
        for modelo in self.modelos():
            texto = modelo.read_text(encoding="utf-8")
            for loja in lojas:
                with self.subTest(unidade=modelo.name, loja=loja):
                    self.assertNotIn(f"lojas/{loja}", texto)

    def test_cada_modelo_recebe_a_loja_e_o_ambiente_dela(self) -> None:
        """As duas variáveis que fazem a unidade ser de uma loja. Sem o
        ENV_FILE, duas lojas na mesma máquina voltavam a partilhar o .env."""
        for modelo in self.modelos():
            if not modelo.name.endswith(".service"):
                continue
            texto = modelo.read_text(encoding="utf-8")
            with self.subTest(unidade=modelo.name):
                self.assertIn("Environment=LOJA_DIR=lojas/%i", texto)
                self.assertIn("Environment=ENV_FILE=", texto)
                self.assertIn("%i.env", texto)

    def test_cada_timer_aponta_ao_servico_da_sua_instancia(self) -> None:
        """Um `Unit=` sem %i punha todos os temporizadores a acordar o serviço
        da mesma loja -- e as outras nunca corriam, em silêncio."""
        for modelo in self.modelos():
            if not modelo.name.endswith(".timer"):
                continue
            texto = modelo.read_text(encoding="utf-8")
            servico = modelo.name.replace("@.timer", "@%i.service")
            with self.subTest(unidade=modelo.name):
                self.assertIn(f"Unit={servico}", texto)
                self.assertIn(f"Requires={servico}", texto)

    def test_o_alerta_e_da_loja_que_falhou(self) -> None:
        """Com várias lojas na mesma máquina, um alerta sem nome de loja manda
        alguém procurar em qual."""
        texto = (self.PASTA / "assistente@.service").read_text(encoding="utf-8")
        self.assertIn("OnFailure=assistente-alerta@%i.service", texto)

    def test_as_unidades_antigas_continuam_la(self) -> None:
        """As instalações que já correm usam-nas. Apagá-las seria partir a
        Tripat3s a partir do repositório."""
        for antiga in ("assistente.service", "assistente.timer",
                       "assistente-alerta.service"):
            with self.subTest(unidade=antiga):
                self.assertTrue((self.PASTA / antiga).is_file())

    def test_o_instalador_existe_e_nao_escreve_segredos(self) -> None:
        """Um script que escreva credenciais é uma questão de tempo até as
        commitar. O ficheiro de ambiente é escrito por uma pessoa."""
        texto = (self.PASTA / "instalar-loja.sh").read_text(encoding="utf-8")
        self.assertIn("--simular", texto)
        self.assertIn("não o escreve", texto)
        for proibido in ("ANTHROPIC_API_KEY=", "CLIENT_SECRET=", "> $AMBIENTE",
                         ">> $AMBIENTE"):
            with self.subTest(proibido=proibido):
                self.assertNotIn(proibido, texto)

    def test_o_instalador_valida_antes_de_ativar(self) -> None:
        """A ordem que interessa: sem loja e sem ambiente, não se ativa nada.
        Um temporizador ativo sobre uma loja incompleta corre de dois em dois
        minutos a falhar."""
        texto = (self.PASTA / "instalar-loja.sh").read_text(encoding="utf-8")
        posicao_validacao = texto.index("Nada foi instalado.")
        posicao_ativacao = texto.index("systemctl enable --now")
        self.assertLess(posicao_validacao, posicao_ativacao)

    def test_a_verificacao_corre_antes_da_ativacao(self) -> None:
        """A ordem era a inversa: instalava, ativava os cinco temporizadores, e
        só depois verificava. Uma verificação falhada deixava a loja a correr de
        dois em dois minutos contra uma configuração acabada de descobrir
        errada -- com a caixa de um cliente do outro lado."""
        texto = (self.PASTA / "instalar-loja.sh").read_text(encoding="utf-8")
        verificacao = texto.index("verificar.py")
        # A primeira ativação a sério (a do plano é dentro de um echo).
        ativacao = texto.index('systemctl enable --now "$nome"')
        instalacao = texto.index('cp "$DESTINO/deploy/$modelo"')
        self.assertLess(verificacao, instalacao)
        self.assertLess(verificacao, ativacao)
        self.assertIn("ABORTADO: a verificação falhou", texto)

    def test_uma_verificacao_falhada_nao_deixa_nada_ativo(self) -> None:
        """O `exit 1` tem de estar entre a verificação e a instalação, e não
        depois dela."""
        texto = (self.PASTA / "instalar-loja.sh").read_text(encoding="utf-8")
        aborto = texto.index("Nada foi instalado nem ativado.")
        instalacao = texto.index('cp "$DESTINO/deploy/$modelo"')
        self.assertLess(aborto, instalacao)

    def test_o_caminho_e_o_utilizador_vem_das_unidades(self) -> None:
        """Aceitava DESTINO, UTILIZADOR e PYTHON como variáveis, e as unidades
        ignoravam-nas: continuavam com /opt/assistente e User=assistente
        escritos lá dentro. Uma instalação com DESTINO=/srv/assistente punha os
        ficheiros num sítio e o systemd ia buscar o código a outro -- e o erro
        só aparecia dois minutos depois, na primeira passagem."""
        texto = (self.PASTA / "instalar-loja.sh").read_text(encoding="utf-8")
        self.assertIn("sed -n 's/^WorkingDirectory=//p'", texto)
        self.assertIn("sed -n 's/^User=//p'", texto)
        self.assertIn("nao e suportado: a unidade diz", texto)

    def test_o_que_o_instalador_le_bate_certo_com_a_unidade(self) -> None:
        """A leitura só vale se a unidade continuar a declarar as três coisas
        pelos nomes que o script procura."""
        unidade = (self.PASTA / "assistente@.service").read_text(encoding="utf-8")
        self.assertIn("WorkingDirectory=/opt/assistente", unidade)
        self.assertIn("User=assistente", unidade)
        [execstart] = [l for l in unidade.splitlines()
                       if l.startswith("ExecStart=")]
        self.assertTrue(execstart.split("=", 1)[1].split(" ")[0].endswith(
            "/.venv/bin/python"))


class FechoDeCicloAutomatico(unittest.TestCase):
    """O elo do ciclo de melhoria que só acontecia se alguém se lembrasse.

    O `--fechar-ciclo` não chama o modelo: pergunta ao correio, pelo id de cada
    rascunho, o que lhe aconteceu. Não custa nada correr todos os dias, é
    idempotente, e mede o único número que diz se o assistente está a servir
    para alguma coisa -- quantos rascunhos foram enviados sem alterações.

    Corria à mão. Ninguém se lembrava, e o número ficava por medir.
    """

    PASTA = Path("deploy")

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.con = abrir_db(Path(self.tmp.name) / "t.db")
        self.addCleanup(self.con.close)

    def _rascunho(self, message_id: str, estado: str = "") -> None:
        registar(self.con, msg(message_id=message_id), "rascunhar", "x", "corpo",
                 rascunho_id=f"AAMk-{message_id}")
        if estado:
            gravar_resultado(self.con, message_id, estado, 95.0)
            self.con.commit()

    def _correr(self, graph, **kw) -> str:
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            fechar_ciclo(graph, self.con, kw.pop("limite", 0), **kw)
        return saida.getvalue()

    # ── o comportamento ──────────────────────────────────────────────────
    def test_um_rascunho_ja_fechado_nao_e_verificado_outra_vez(self) -> None:
        """A corrida automática tem de ser barata sempre, e não só da
        primeira vez: só sai da lista o que já tem estado final."""
        self._rascunho("<fechado@x>", "enviado-tal-e-qual")
        g = CorreioFalso()
        self._correr(g)
        self.assertNotIn("detalhe_rascunho", [c[0] for c in g.chamadas])

    def test_um_pendente_continua_a_ser_verificado(self) -> None:
        """Um rascunho na pasta fica lá o tempo que o lojista demorar. Sair da
        lista ao primeiro "pendente" era perder o resultado dele."""
        self._rascunho("<pendente@x>")
        self._correr(CorreioFalso(detalhe_rascunho={"id": "x"}))
        [(estado,)] = self.con.execute(
            "SELECT resultado_estado FROM processados").fetchall()
        self.assertEqual(estado, "pendente")
        self.assertEqual(contar_rascunhos_por_fechar(self.con), 1)

    def test_o_limite_trava_as_chamadas_ao_correio(self) -> None:
        """A lista cresce com o tempo. Sem limite, uma loja com meses de
        histórico faria centenas de pedidos de cada vez -- e é isso que o
        temporizador corre, sozinho, duas vezes por dia."""
        for i in range(5):
            self._rascunho(f"<r{i}@x>")
        g = CorreioFalso(detalhe_rascunho={"id": "x"})
        self._correr(g, limite=2)
        self.assertEqual(
            len([c for c in g.chamadas if c[0] == "detalhe_rascunho"]), 2)

    def test_nao_chama_o_modelo(self) -> None:
        """A condição que torna aceitável correr isto sozinho todos os dias."""
        origem = Path("medir_deriva.py").read_text(encoding="utf-8")
        corpo = origem[origem.index("def fechar_ciclo"):
                       origem.index("def casos_do_registo")]
        for proibido in ("decidir(", "responder(", "criar_modelo"):
            with self.subTest(proibido=proibido):
                self.assertNotIn(proibido, corpo)

    # ── a saída para o temporizador ──────────────────────────────────────
    def test_o_json_diz_o_mesmo_que_a_tabela(self) -> None:
        self._rascunho("<a@x>")
        self._rascunho("<b@x>")
        texto = self._correr(CorreioFalso(detalhe_rascunho={"id": "x"}),
                             como_json=True)
        d = json.loads(texto)
        self.assertEqual(d["contrato"], "ciclo/1")
        self.assertEqual(d["verificados"], 2)
        self.assertEqual(d["estados"]["pendente"], 2)
        self.assertEqual(d["pendentes"], 2)

    def test_sem_rascunhos_o_json_continua_a_ser_json(self) -> None:
        """O temporizador corre em lojas que ainda não criaram rascunho
        nenhum. Uma linha de prosa nesse caso obriga quem lê o journal a
        tratar dois formatos."""
        d = json.loads(self._correr(CorreioFalso(), como_json=True))
        self.assertEqual(d["verificados"], 0)

    # ── as unidades ──────────────────────────────────────────────────────
    def test_ha_unidade_e_temporizador_para_o_ciclo(self) -> None:
        servico = (self.PASTA / "assistente-ciclo@.service").read_text(
            encoding="utf-8")
        self.assertIn("--fechar-ciclo", servico)
        self.assertIn("--json", servico)
        self.assertIn("-n 50", servico)
        self.assertTrue((self.PASTA / "assistente-ciclo@.timer").is_file())

    def test_a_manutencao_deixa_de_ser_uma_linha_de_crontab(self) -> None:
        """Uma linha de crontab não aparece no systemctl list-timers, não deixa
        rasto no journal com o nome da loja, e não é vista por quem instala a
        loja seguinte."""
        servico = (self.PASTA / "assistente-manutencao@.service").read_text(
            encoding="utf-8")
        self.assertIn("manutencao.py", servico)
        self.assertIn("Environment=LOJA_DIR=lojas/%i", servico)
        self.assertTrue((self.PASTA / "assistente-manutencao@.timer").is_file())

    def test_o_instalador_ativa_os_cinco(self) -> None:
        texto = (self.PASTA / "instalar-loja.sh").read_text(encoding="utf-8")
        self.assertIn("TIMERS=(assistente aquecer perguntas ciclo manutencao)",
                      texto)

    def test_nenhum_dos_dois_acorda_ninguem_a_falhar(self) -> None:
        """Falhar a medir ou a fazer uma cópia não afeta cliente nenhum. Um
        OnFailure aqui treinava a equipa a ignorar alertas."""
        for unidade in ("assistente-ciclo@.service",
                        "assistente-manutencao@.service"):
            with self.subTest(unidade=unidade):
                texto = (self.PASTA / unidade).read_text(encoding="utf-8")
                self.assertNotIn("OnFailure=", texto)


class EstadoForaDoGit(unittest.TestCase):
    """Nada de estado pode ser comitado por acidente.

    O .gitignore ignorava o nome "assistente.db" e mais nada. Bastava dar um
    nome próprio à base de uma loja -- que é o que uma segunda loja obriga a
    fazer -- para ela deixar de estar ignorada, e um `git add .` distraído
    comitava correspondência de clientes.
    """

    IGNORADOS = (
        "assistente.db",
        "estado/exemplo/assistente.db",
        "estado/teste/assistente.db",
        "estado/teste/logs/assistente-2026-09.log",
        "estado/teste/backups/assistente-2026-09-07.db",
        "onboarding.db",
        "lojas/outra-qualquer/dados.sqlite",
        "backups/copia.db",
        "logs/passagem.log",
        ".env",
        ".env.producao",
        # O que o exportar.py grava: correspondência de clientes, só
        # pseudonimizada. Os padrões cobriam lojas/*/real-*.json e o caminho
        # por omissão da ferramenta é eval/, que não era ignorada por
        # ninguém -- e o README afirmava que era.
        "eval/real-2026-09.json",
        # Um caso etiquetado à mão a partir do exportado é tão sensível como
        # o exportado, e deixa de casar com "real-*". Por isso a pasta
        # inteira, e não o padrão do nome.
        "eval/casos-etiquetados-agosto.json",
        "lojas/exemplo/real-2026-09.json",
        "lojas/exemplo/casos-reais-2026-09.json",
    )
    VERSIONADOS = (".env.example", "lojas/exemplo/loja.toml", "assistente.py")

    def _check_ignore(self, caminhos: tuple[str, ...]) -> set[str]:
        """Devolve os que o git ignora. Salta o teste se não houver git."""
        # Os caminhos vão como argumentos e não por stdin: em modo de texto o
        # Windows traduz o \n para \r\n, e o git recebia um \r colado ao fim
        # de cada caminho, que não casava com padrão nenhum -- e o teste
        # passava a dizer que tudo estava por ignorar.
        try:
            r = subprocess.run(
                ["git", "check-ignore", "--", *caminhos],
                capture_output=True, text=True,
                cwd=Path(__file__).parent, timeout=30,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise unittest.SkipTest(f"git indisponível: {exc}") from exc
        if r.returncode not in (0, 1):
            raise unittest.SkipTest(f"git check-ignore devolveu {r.returncode}")
        return {l.strip().replace("\\", "/") for l in r.stdout.splitlines() if l.strip()}

    def test_qualquer_base_de_dados_ou_estado_fica_fora_do_git(self) -> None:
        ignorados = self._check_ignore(self.IGNORADOS)
        for caminho in self.IGNORADOS:
            with self.subTest(caminho=caminho):
                self.assertIn(caminho, ignorados,
                              f"{caminho} podia ser comitado por acidente")

    def test_o_que_tem_de_ser_versionado_nao_e_ignorado(self) -> None:
        ignorados = self._check_ignore(self.VERSIONADOS)
        self.assertEqual(ignorados, set(),
                         f"ficheiros que têm de ir para o git estão ignorados: {ignorados}")

    def test_nao_ha_estado_versionado_neste_repositorio(self) -> None:
        """A guarda de trás para a frente: nada com cara de estado pode já
        estar no índice do git."""
        try:
            r = subprocess.run(["git", "ls-files"], capture_output=True, text=True,
                               cwd=Path(__file__).parent, timeout=30)
        except (OSError, subprocess.SubprocessError) as exc:
            raise unittest.SkipTest(f"git indisponível: {exc}") from exc
        if r.returncode != 0:
            raise unittest.SkipTest("git ls-files falhou")
        suspeitos = [
            f for f in r.stdout.splitlines()
            if f.endswith((".db", ".sqlite", ".sqlite3"))
            or f == ".env" or f.startswith(("estado/", "logs/", "backups/", "eval/"))
        ]
        self.assertEqual(suspeitos, [], f"estado versionado: {suspeitos}")


class EnvioPorLoja(unittest.TestCase):
    """O deploy leva o que corre em produção e uma loja. Mais nada.

    Duas correções, com o mesmo defeito por trás. A primeira: o
    `git archive HEAD` não tinha pathspec, e `lojas/` é versionada de
    propósito -- cada servidor recebia a voz, as políticas e a knowledge de
    todos os clientes. A segunda: filtrar só `lojas/` não chegava, porque a
    raiz do repositório **não é conteúdo de produção**. Continuava a ir
    `docs/`, e lá dentro o case-study da primeira instalação: 41 ficheiros
    com as políticas, os custos medidos e as decisões de um cliente, para o
    servidor de outro.

    A regra que estes testes fixam é a inversa da que lá estava: nada vai
    para produção a não ser o que está nomeado no `enviar.sh`.
    """

    RAIZ = Path(__file__).parent
    GUIAO = RAIZ / "deploy" / "enviar.sh"

    # O que é da agência e nunca pode chegar a um servidor de cliente.
    # admissao/ saiu daqui com o M2-C: o provisionador.py precisa dela (e do
    # molde lojas/exemplo) no host para criar o esqueleto da loja.
    DA_AGENCIA = ("docs", "documentos", "website", ".agents", ".github",
                  "README.md", "criar_loja.py", "test_assistente.py")

    # Os pontos de entrada que correm no servidor: o que os units do systemd
    # chamam, mais o que o guião de instalação manda correr lá.
    ENTRADAS = ("assistente.py", "provisionador.py", "sincronizar.py",
                "aquecer.py",
                "aprender.py", "eval.py",
                "verificar.py", "verificar_kb.py", "metricas.py", "lacunas.py",
                "manutencao.py", "medir_deriva.py", "reprocessar.py",
                "exportar.py", "casos_antigos.py", "passagem.py",
                "deploy/alertar.py")

    def _git(self, *args: str, cwd: Path | None = None) -> str:
        try:
            r = subprocess.run(["git", *args], capture_output=True, text=True,
                               cwd=cwd or self.RAIZ, timeout=60)
        except (OSError, subprocess.SubprocessError) as exc:
            raise unittest.SkipTest(f"git indisponível: {exc}") from exc
        if r.returncode != 0:
            raise unittest.SkipTest(f"git {args[0]} devolveu {r.returncode}")
        return r.stdout

    def allowlist(self) -> list[str]:
        """A lista COMUNS, lida do próprio enviar.sh.

        Lida e não repetida aqui: uma segunda cópia da lista dentro dos testes
        passava a estar certa sozinha, e era exatamente isso que estes testes
        existem para impedir.
        """
        guiao = self.GUIAO.read_text(encoding="utf-8")
        bloco = guiao.partition("COMUNS=(")[2].partition(")")[0]
        nomes = [l.strip() for l in bloco.splitlines() if l.strip()]
        self.assertTrue(nomes, "não consegui ler a lista COMUNS do enviar.sh")
        return nomes

    def arquivo(self, *pathspec: str, cwd: Path | None = None) -> list[str]:
        """Os nomes dentro do tar que o `git archive` produz."""
        try:
            r = subprocess.run(["git", "archive", "HEAD", "--", *pathspec],
                               capture_output=True, cwd=cwd or self.RAIZ, timeout=60)
        except (OSError, subprocess.SubprocessError) as exc:
            raise unittest.SkipTest(f"git indisponível: {exc}") from exc
        if r.returncode != 0:
            raise unittest.SkipTest(f"git archive devolveu {r.returncode}")
        with tarfile.open(fileobj=io.BytesIO(r.stdout)) as tar:
            return [n for n in tar.getnames() if not n.endswith("/")]

    # ── a forma do guião ────────────────────────────────────────────────

    def test_o_guiao_arquiva_por_allowlist(self) -> None:
        """A guarda de texto: o dia em que o pathspec desaparecer, isto cai."""
        guiao = self.GUIAO.read_text(encoding="utf-8")
        self.assertNotIn("git archive HEAD |", guiao,
                         "o envio voltou a levar o repositório inteiro")
        self.assertNotIn("git ls-tree --name-only HEAD | grep -v", guiao,
                         "o envio voltou a derivar os comuns por exclusão")
        # "${LOJAS[@]}" e não "$LOJA_DIR": o envio passou a aceitar mais do que
        # uma loja, e o array é o que impede um nome com espaços de se partir
        # em dois pathspecs que não existem.
        self.assertIn('git archive HEAD -- "${COMUNS[@]}" "${LOJAS[@]}"', guiao)

    def test_tudo_o_que_a_allowlist_nomeia_existe(self) -> None:
        """Um nome mal escrito sairia do arquivo em silêncio: o git archive
        não se queixa de um pathspec que não casa quando outros casam."""
        for caminho in self.allowlist():
            with self.subTest(caminho=caminho):
                self.assertTrue(self._git("ls-tree", "--name-only", "HEAD", "--", caminho).strip(),
                                f"{caminho} está na allowlist e não está em HEAD")

    def test_a_allowlist_fecha_nos_imports(self) -> None:
        """O custo de uma allowlist é o esquecimento. Isto calcula o fecho de
        imports a partir dos pontos de entrada do servidor e exige que tudo o
        que ele alcança esteja na lista."""
        permitidos = set(self.allowlist())
        pacotes = {p.name for p in self.RAIZ.iterdir()
                   if p.is_dir() and (p / "__init__.py").is_file()}
        modulos = {p.stem for p in self.RAIZ.glob("*.py")}
        vistos: set[str] = set()
        por_ver = list(self.ENTRADAS)
        while por_ver:
            alvo = por_ver.pop()
            if alvo in vistos:
                continue
            vistos.add(alvo)
            caminho = self.RAIZ / alvo
            if not caminho.is_file():
                continue
            for no in ast.walk(ast.parse(caminho.read_text(encoding="utf-8"), alvo)):
                nomes: list[str] = []
                if isinstance(no, ast.Import):
                    nomes = [a.name.split(".")[0] for a in no.names]
                elif isinstance(no, ast.ImportFrom) and no.level == 0 and no.module:
                    nomes = [no.module.split(".")[0]]
                for nome in nomes:
                    if nome in pacotes:
                        with self.subTest(precisa=nome, por_causa_de=alvo):
                            self.assertIn(nome, permitidos,
                                          f"{alvo} importa {nome}, que não vai no deploy")
                    elif nome in modulos:
                        por_ver.append(nome + ".py")
        for alvo in vistos:
            if alvo.endswith(".py") and (self.RAIZ / alvo).is_file():
                raiz_do_alvo = alvo.split("/")[0]
                with self.subTest(precisa=alvo):
                    self.assertTrue(
                        alvo in permitidos or raiz_do_alvo in permitidos,
                        f"{alvo} corre no servidor e não vai no deploy")

    def test_o_que_e_da_agencia_nao_esta_na_allowlist(self) -> None:
        permitidos = set(self.allowlist())
        for nome in self.DA_AGENCIA:
            with self.subTest(caminho=nome):
                self.assertNotIn(nome, permitidos)

    # ── o arquivo a sério, contra o repositório real ────────────────────

    def test_o_arquivo_real_nao_leva_documentacao_nem_case_study(self) -> None:
        nomes = self.arquivo(*self.allowlist(), "lojas/exemplo")
        intrusos = [n for n in nomes
                    if n.split("/")[0] in self.DA_AGENCIA or "case-study" in n]
        self.assertEqual(intrusos, [], f"conteúdo da agência no deploy: {intrusos[:5]}")

    def test_o_arquivo_real_leva_o_que_o_servidor_corre(self) -> None:
        nomes = set(self.arquivo(*self.allowlist(), "lojas/exemplo"))
        for entrada in self.ENTRADAS:
            with self.subTest(entrada=entrada):
                self.assertIn(entrada, nomes)
        self.assertIn("requirements.txt", nomes)
        self.assertIn("deploy/assistente.service", nomes)

    def test_a_loja_pedida_vai_inteira(self) -> None:
        """Filtrar não pode tirar nada à loja que o servidor é suposto servir."""
        nomes = set(self.arquivo(*self.allowlist(), "lojas/exemplo"))
        ficheiros = [f for f in self._git("ls-files", "lojas/exemplo").splitlines()
                     if f.strip()]
        self.assertTrue(ficheiros, "lojas/exemplo não tem ficheiros no git")
        em_falta = [f for f in ficheiros if f not in nomes]
        self.assertEqual(em_falta, [], f"o envio perdeu {em_falta[:5]}")

    # ── o cenário que o repositório de hoje ainda não tem ───────────────

    def test_com_duas_lojas_e_documentacao_de_cliente_so_vai_uma(self) -> None:
        """O cenário do segundo cliente, montado num repositório descartável.

        O repositório de hoje tem uma loja só, e por isso o defeito não se vê
        nele. Este teste constrói o que ele vai ser: duas lojas, e material de
        um cliente fora de lojas/ -- que é a metade do defeito que filtrar
        `lojas/` não apanhava.
        """
        with TemporaryDirectory() as tmp:
            repo = Path(tmp)
            permitidos = self.allowlist()
            for caminho in permitidos:
                alvo = repo / caminho
                if (self.RAIZ / caminho).is_dir():
                    alvo.mkdir(parents=True, exist_ok=True)
                    (alvo / "__init__.py").write_text("", encoding="utf-8")
                else:
                    alvo.parent.mkdir(parents=True, exist_ok=True)
                    alvo.write_text("# codigo\n", encoding="utf-8")

            # Material de cliente fora de lojas/ -- a metade do defeito que o
            # filtro de lojas/ não apanhava.
            for caminho, conteudo in (
                ("docs/case-study/cliente-a/politicas.md", "SEGREDO OPERACIONAL DO CLIENTE A"),
                ("documentos/proposta-cliente-a.md", "PRECO ACORDADO COM O CLIENTE A"),
                ("website/index.html", "<p>site da agencia</p>"),
                ("README.md", "notas da agencia"),
            ):
                alvo = repo / caminho
                alvo.parent.mkdir(parents=True, exist_ok=True)
                alvo.write_text(conteudo, encoding="utf-8")

            # Duas lojas, cada uma com knowledge própria.
            for loja in ("cliente-a", "cliente-b"):
                pasta = repo / "lojas" / loja / "knowledge"
                pasta.mkdir(parents=True, exist_ok=True)
                (pasta / "politicas.md").write_text(
                    f"REGRAS PRIVADAS DA LOJA {loja.upper()}", encoding="utf-8")
                (repo / "lojas" / loja / "loja.toml").write_text(
                    f'[loja]\nnome = "{loja}"\n', encoding="utf-8")

            self._git("init", "-q", cwd=repo)
            self._git("add", "-A", cwd=repo)
            self._git("-c", "user.email=t@t", "-c", "user.name=t",
                      "commit", "-q", "-m", "duas lojas", cwd=repo)

            nomes = self.arquivo(*permitidos, "lojas/cliente-a", cwd=repo)

            # A loja do servidor vai inteira.
            self.assertIn("lojas/cliente-a/knowledge/politicas.md", nomes)
            self.assertIn("assistente.py", nomes)
            # A do outro cliente não vai de forma nenhuma.
            outros = [n for n in nomes if n.startswith("lojas/cliente-b")]
            self.assertEqual(outros, [], f"a loja do outro cliente foi no tar: {outros}")
            # E nada do que é da agência vai, esteja onde estiver.
            for proibido in ("docs/case-study/cliente-a/politicas.md",
                             "documentos/proposta-cliente-a.md",
                             "website/index.html", "README.md"):
                with self.subTest(caminho=proibido):
                    self.assertNotIn(proibido, nomes)
            self.assertEqual([n for n in nomes if n.startswith(("docs/", "documentos/", "website/"))],
                             [], "material da agência no deploy")


class RestosDeDeploysAntigos(unittest.TestCase):
    """O aviso sobre ficheiros que a allowlist já não envia tem de aparecer.

    Um servidor que recebeu deploys anteriores à allowlist continua a ter em
    disco o que já lá foi posto -- o `tar -x` escreve por cima e nunca apaga.
    Entre isso pode estar `docs/case-study/`, que é material operacional de
    outro cliente, e por isso o deploy avisa no fim.

    A primeira versão da sonda fazia `ls -d` sobre a lista toda de caminhos.
    O `ls` imprime os que existem e sai com não-zero se algum faltar, e com
    `set -o pipefail` o `if` lia esse não-zero como "não há nada" -- o aviso
    desaparecia exatamente no caso mais provável: um servidor com só um dos
    caminhos antigos. Estes testes correm o bloco a sério, com o ssh
    simulado, porque a forma do erro estava na composição e não numa peça.
    """

    RAIZ = Path(__file__).parent
    GUIAO = RAIZ / "deploy" / "enviar.sh"

    def setUp(self) -> None:
        self.bash = shutil.which("bash")
        if self.bash is None:
            raise unittest.SkipTest("bash indisponível")
        if shutil.which("sh") is None:
            raise unittest.SkipTest("sh indisponível")

    def bloco(self) -> str:
        """O bloco da sonda, lido do próprio enviar.sh."""
        guiao = self.GUIAO.read_text(encoding="utf-8").replace("\r\n", "\n")
        bloco = guiao.partition('ANTIGOS="docs')[2]
        self.assertTrue(bloco, "não encontrei o bloco da sonda no enviar.sh")
        return 'ANTIGOS="docs' + bloco

    def correr(self, destino: Path, estado_ssh: int = 0) -> str:
        """Corre o bloco com o ssh simulado. Devolve o que ele imprimiu.

        O duplo de ssh deita fora o nome do servidor e corre o resto onde o
        servidor o correria -- que é a única diferença entre isto e um deploy
        a sério.
        """
        # as_posix e aspas: em Windows o caminho traz barras invertidas, e o
        # shell come-as antes de o `cd` as ver.
        guiao = (
            "set -euo pipefail\n"
            f"SERVIDOR=servidor-de-teste\nDESTINO='{destino.as_posix()}'\n"
            "ssh() {\n"
            f"  if [ {estado_ssh} -ne 0 ]; then return {estado_ssh}; fi\n"
            '  shift\n  sh -c "$1"\n'
            "}\n"
            + self.bloco()
        )
        r = subprocess.run([self.bash, "-c", guiao], capture_output=True, text=True,
                           encoding="utf-8", cwd=self.RAIZ, timeout=60)
        self.assertEqual(r.returncode, 0, f"o bloco saiu com {r.returncode}: {r.stderr}")
        return r.stdout

    def _servidor(self, *restos: str) -> Path:
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        destino = Path(pasta.name)
        for resto in restos:
            alvo = destino / resto
            if resto.endswith(".py") or resto.endswith(".md"):
                alvo.write_text("resto de um deploy antigo", encoding="utf-8")
            else:
                alvo.mkdir()
        # O que a allowlist envia hoje está lá na mesma, e não pode ser
        # confundido com resto.
        (destino / "assistente.py").write_text("# codigo", encoding="utf-8")
        (destino / "nucleo").mkdir()
        return destino

    def test_com_um_so_caminho_antigo_o_aviso_aparece(self) -> None:
        """O caso que o `ls -d` engolia, e o mais provável de todos: um
        servidor a que só sobrou o docs/."""
        saida = self.correr(self._servidor("docs"))
        self.assertIn("AVISO", saida)
        self.assertIn("docs", saida)

    def test_o_aviso_lista_o_que_encontrou_e_nada_mais(self) -> None:
        saida = self.correr(self._servidor("docs", "README.md"))
        self.assertIn("docs", saida)
        self.assertIn("README.md", saida)
        for nunca_esteve in ("website", "documentos", "admissao"):
            with self.subTest(caminho=nunca_esteve):
                self.assertNotIn(nunca_esteve, saida)

    def test_um_servidor_limpo_nao_leva_aviso_nenhum(self) -> None:
        """Um caminho que não existe é o caso normal, e não é uma falha."""
        saida = self.correr(self._servidor())
        self.assertNotIn("AVISO", saida)

    def test_uma_falha_de_ssh_continua_distinguivel(self) -> None:
        """Um servidor inacessível não pode passar por servidor limpo: o que
        se sabe é que ninguém olhou, e é isso que tem de ser dito."""
        saida = self.correr(self._servidor("docs"), estado_ssh=255)
        self.assertIn("não consegui verificar", saida)
        self.assertIn("255", saida)
        self.assertIn("ninguém olhou", saida)

    def test_a_pasta_de_destino_ausente_diz_o_que_e(self) -> None:
        """E é diferente das duas anteriores: não é um resto, nem é uma falha
        de ligação."""
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        saida = self.correr(Path(pasta.name) / "nao-existe")
        self.assertIn("Não consegui entrar", saida)
        self.assertNotIn("AVISO", saida)

    def test_a_sonda_nao_volta_a_usar_ls_sobre_a_lista(self) -> None:
        """A guarda de texto: é a forma do comando que estava errada."""
        guiao = self.GUIAO.read_text(encoding="utf-8")
        self.assertNotIn("ls -d docs", guiao)
        self.assertIn("if [ -e", guiao, "a sonda deixou de testar um a um")

    def test_a_sonda_nunca_apaga_nada(self) -> None:
        """O que este bloco pode fazer numa máquina de cliente: olhar."""
        bloco = self.bloco()
        for destrutivo in ("rm ", "rm -", "unlink", "find ", "mv ", "truncate"):
            with self.subTest(comando=destrutivo.strip()):
                self.assertNotIn(destrutivo, bloco)


class ConfirmacaoPosEnvio(unittest.TestCase):
    """A confirmação depois do envio: a impressão digital remota tem de bater
    com a local, e o único estado em que ela pode faltar é um host novo por
    instalar.

    Encontrado no primeiro bootstrap numa VPS limpa (runbook D.3.2): entre o
    `preparar-host.sh base` e o `instalar` ainda não há .venv, a impressão
    remota não corria, e o enviar.sh saía com erro depois de o código ter
    chegado -- o runbook não se completava. Aí a confirmação é o `instalar`
    (comparar_payload, byte a byte contra a referência root-owned). Em
    qualquer outro estado, sem impressão digital continua a ser erro.

    Corre o bloco a sério com o ssh simulado, como RestosDeDeploysAntigos; a
    impressão remota é simulada pelo venv da árvore: sem .venv/bin/python não
    há impressão, e com ele é o que lá estiver escrito.
    """

    RAIZ = Path(__file__).parent
    GUIAO = RAIZ / "deploy" / "enviar.sh"
    LOCAL = "aaaaaaaaaaaa"

    def setUp(self) -> None:
        self.bash = shutil.which("bash")
        if self.bash is None:
            raise unittest.SkipTest("bash indisponível")
        if shutil.which("sh") is None:
            raise unittest.SkipTest("sh indisponível")
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.tmp = Path(pasta.name)
        self.raiz = self.tmp / "opt-assistente"
        self.ref = self.tmp / "mra-bootstrap"
        # Um host depois do `base` e do envio: a árvore com o payload, a
        # referência, e nada do que o `instalar` cria.
        (self.raiz / "nucleo").mkdir(parents=True)
        (self.raiz / "assistente.py").write_text("# codigo", encoding="utf-8")
        (self.ref / "deploy").mkdir(parents=True)

    def bloco(self) -> str:
        """Da sonda até à sonda de restos, lido do próprio enviar.sh."""
        guiao = self.GUIAO.read_text(encoding="utf-8").replace("\r\n", "\n")
        bloco = guiao.partition("SONDA_POR_INSTALAR='")[2].partition('ANTIGOS="docs')[0]
        self.assertTrue(bloco, "não encontrei o bloco da confirmação no enviar.sh")
        return "SONDA_POR_INSTALAR='" + bloco

    def venv(self, impressao: str) -> None:
        """Um venv cujo python imprime `impressao` ('' = corre e falha)."""
        (self.raiz / ".venv" / "bin").mkdir(parents=True)
        (self.raiz / ".venv" / "bin" / "python").write_text(impressao, encoding="utf-8")

    def correr(self, lojas: str = "lojas/exemplo", remota_antes: str = "",
               destino: Path | None = None, estado_ssh: int = 0):
        destino = destino or self.raiz
        guiao = (
            "set -euo pipefail\n"
            f"SERVIDOR=root@servidor-de-teste\nDESTINO='{destino.as_posix()}'\n"
            f"RAIZ_DO_BOOTSTRAP='{self.raiz.as_posix()}'\n"
            f"REFERENCIA_DO_BOOTSTRAP='{self.ref.as_posix()}'\n"
            f"LOJAS=({lojas})\n"
            f"local_impressao={self.LOCAL}\nremota_impressao='{remota_antes}'\n"
            "ssh() {\n"
            f"  if [ {estado_ssh} -ne 0 ]; then return {estado_ssh}; fi\n"
            '  shift\n  sh -c "$1"\n'
            "}\n"
            "impressao_remota() {\n"
            '  [ -f "$DESTINO/.venv/bin/python" ] || return 1\n'
            '  i="$(cat "$DESTINO/.venv/bin/python")"\n'
            '  [ -n "$i" ] || return 1\n'
            '  echo "$i"\n'
            "}\n"
            + self.bloco()
        )
        r = subprocess.run([self.bash, "-c", guiao], capture_output=True, text=True,
                           encoding="utf-8", cwd=self.RAIZ, timeout=60)
        return r.returncode, r.stdout + r.stderr

    def assertErro(self, estado: int, saida: str) -> None:
        self.assertEqual(estado, 1, saida)
        self.assertIn("ERRO", saida)
        self.assertNotIn("Enviado", saida)

    # ── o host novo por instalar ───────────────────────────────────────

    def test_host_novo_sem_venv_segue_para_o_instalar(self) -> None:
        estado, saida = self.correr()
        self.assertEqual(estado, 0, saida)
        self.assertIn("NÃO confirmado aqui", saida)
        self.assertIn("preparar-host.sh instalar", saida)
        self.assertNotIn("Enviado e confirmado", saida)
        self.assertNotIn("ERRO", saida)

    def test_host_novo_aceita_a_barra_final_do_molde(self) -> None:
        estado, saida = self.correr(lojas="lojas/exemplo/")
        self.assertEqual(estado, 0, saida)
        self.assertIn("NÃO confirmado aqui", saida)

    # ── o host com venv: o comportamento de sempre ─────────────────────

    def test_host_com_venv_funcional_confirma_pela_impressao(self) -> None:
        self.venv(self.LOCAL)
        estado, saida = self.correr()
        self.assertEqual(estado, 0, saida)
        self.assertIn("Enviado e confirmado", saida)
        self.assertNotIn("NÃO confirmado", saida)

    def test_venv_que_falha_e_erro(self) -> None:
        """O erro real: o venv existe e a impressão não sai. Não é um host por
        instalar, e não passa por um."""
        self.venv("")
        estado, saida = self.correr()
        self.assertErro(estado, saida)
        self.assertIn("Rever o venv", saida)

    def test_impressao_diferente_e_erro(self) -> None:
        """O caso original de 02/09: o envio saiu sem erro e o conteúdo não
        mudou."""
        self.venv("bbbbbbbbbbbb")
        estado, saida = self.correr(remota_antes="bbbbbbbbbbbb")
        self.assertErro(estado, saida)

    def test_venv_partido_nao_e_host_novo(self) -> None:
        (self.raiz / ".venv").mkdir()  # partido: sem bin/python
        estado, saida = self.correr()
        self.assertErro(estado, saida)

    # ── o que não é um host por instalar, sem venv ─────────────────────

    def test_instalar_a_meio_e_erro(self) -> None:
        """env/ e estado/ nascem no `instalar` antes do venv: com eles, o venv
        devia existir."""
        for pasta in ("env", "estado"):
            with self.subTest(pasta=pasta):
                (self.raiz / pasta).mkdir()
                estado, saida = self.correr()
                self.assertErro(estado, saida)
                (self.raiz / pasta).rmdir()

    def test_sem_referencia_e_erro(self) -> None:
        """Sem a referência não há `instalar` que prove o envio."""
        (self.ref / "deploy").rmdir()
        self.ref.rmdir()
        estado, saida = self.correr()
        self.assertErro(estado, saida)

    def test_outra_loja_e_erro(self) -> None:
        """O `instalar` só prova a COMUNS: uma loja fora do molde ficava por
        confirmar."""
        for lojas in ("lojas/cliente", "lojas/exemplo lojas/cliente"):
            with self.subTest(lojas=lojas):
                estado, saida = self.correr(lojas=lojas)
                self.assertErro(estado, saida)

    def test_outro_destino_e_erro(self) -> None:
        """O `instalar` prova a RAIZ dele, não um DESTINO qualquer."""
        outro = self.tmp / "outro"
        outro.mkdir()
        estado, saida = self.correr(destino=outro)
        self.assertErro(estado, saida)

    def test_ssh_que_falha_na_sonda_e_erro(self) -> None:
        """Um servidor que não respondeu não é um host por instalar."""
        estado, saida = self.correr(estado_ssh=255)
        self.assertErro(estado, saida)

    # ── paridade com o bootstrap ───────────────────────────────────────

    def test_raiz_e_referencia_sao_as_do_bootstrap(self) -> None:
        guiao = self.GUIAO.read_text(encoding="utf-8")
        preparar = (self.RAIZ / "deploy" / "preparar-host.sh").read_text(encoding="utf-8")
        referencia = (self.RAIZ / "deploy" / "enviar-referencia.sh").read_text(encoding="utf-8")
        self.assertIn("\nRAIZ_DO_BOOTSTRAP=/opt/assistente\n", guiao.replace("\r\n", "\n"))
        self.assertIn("\nRAIZ=/opt/assistente\n", preparar.replace("\r\n", "\n"))
        self.assertIn("\nREFERENCIA_DO_BOOTSTRAP=/root/mra-bootstrap\n", guiao.replace("\r\n", "\n"))
        self.assertIn("R=/root/mra-bootstrap", referencia)

    def test_a_sonda_olha_para_o_que_o_instalar_cria(self) -> None:
        preparar = (self.RAIZ / "deploy" / "preparar-host.sh").read_text(encoding="utf-8")
        for criado in ('pasta_da_app "$RAIZ/env"', 'pasta_da_app "$RAIZ/estado"',
                       'VENV="$RAIZ/.venv"'):
            self.assertIn(criado, preparar)
        self.assertIn("for caminho in .venv env estado; do", self.bloco())

    def test_a_sonda_nunca_escreve_nada(self) -> None:
        sonda = self.bloco().partition("host_por_instalar()")[0]
        for destrutivo in ("rm ", "mkdir", "unlink", "mv ", "truncate", ">", "touch",
                           "chown", "chmod", "python"):
            with self.subTest(comando=destrutivo.strip()):
                self.assertNotIn(destrutivo, sonda)


class SqlNumSitioSo(unittest.TestCase):
    """Cada base tem um único módulo dono do seu SQL.

    A regra original era «todo o SQL no nucleo/registo.py»: sete ferramentas
    escreviam SQL próprio (metricas, lacunas, manutencao, medir_deriva,
    aprender, aquecer, reprocessar), e com o SQL em sete sítios, trocar o
    SQLite por outra coisa era uma caça pelo repositório. Além disso, quem
    chamava sqlite3.connect() diretamente criava uma base de 0 bytes quando o
    LOJA_DIR estava errado, em vez de falhar.

    A Knowledge Discovery V1 (decisão 2026-09-16, refinamento registado no
    decision record) trouxe uma **segunda base**, `estado/<loja>/
    descoberta.db`, e com ela o refinamento: não «um módulo para todo o SQL»,
    mas **uma base = um módulo dono do seu SQL**. A lista de donos é fechada
    e explícita -- um terceiro dono aparece neste diff antes de existir no
    código. O que a guarda continua a proibir é o defeito original: SQL
    espalhado pelas ferramentas e pelos pacotes.
    """

    RAIZ = Path(__file__).parent
    # Os únicos donos de SQL que existem, e a base de cada um. O terceiro
    # entrou com o M2-C: nucleo/livro.py é o dono da provisionador.db, o
    # ledger local do host (estado/.host/), keyed por (job_id, claim_nonce).
    # O quarto entrou com o M2-E Pass 2: nucleo/livro_comandos.py é o dono da
    # comandos.db, o ledger de comandos POR LOJA (estado/<loja>/), SEPARADO do
    # de provisioning — keyed por command_id (efeito) e por (command_id,
    # claim_nonce) (entrega). Decisão D do briefing do M2-E Pass 2 («ledger
    # SEPARADO do ledger de provisioning», João Carvalho, 2026-09-28).
    DONOS = {
        RAIZ / "nucleo" / "registo.py": "assistente.db",
        RAIZ / "descoberta" / "registo.py": "descoberta.db",
        RAIZ / "nucleo" / "livro.py": "provisionador.db",
        RAIZ / "nucleo" / "livro_comandos.py": "comandos.db",
    }
    PALAVRAS = ("SELECT ", "INSERT ", "UPDATE ", "DELETE ", "CREATE TABLE",
                "ALTER TABLE", "VACUUM")
    # Os testes ficam de fora pelo motivo de sempre: precisam de corromper as
    # bases de propósito para provar que a leitura valida.
    TESTES = ("test_assistente.py", "test_descoberta.py", "test_provisionador.py",
              "test_sincronizar.py", "test_credito.py")
    # Diretórios técnicos, não código do projeto.
    IGNORAR = {".venv", "__pycache__", ".git", "node_modules"}

    # O vocabulário da base do outro dono não pode aparecer no módulo deste:
    # não é um parser SQL, é a tripwire que impede os dois donos de se
    # misturarem sem ninguém dar por isso.
    ALHEIO = {
        "assistente.db": ("descoberta.db", "candidatos", "provisionador.db",
                          "comandos.db"),
        "descoberta.db": ("assistente.db", "processados", "consumo",
                          "provisionador.db", "comandos.db"),
        "provisionador.db": ("assistente.db", "descoberta.db", "candidatos",
                             "processados", "consumo", "comandos.db"),
        "comandos.db": ("assistente.db", "descoberta.db", "provisionador.db",
                        "candidatos", "processados", "consumo"),
    }

    def _modulos(self) -> list[Path]:
        """Recursivo: o scan antigo (`*.py` e `*/*.py`) deixava de ver código
        a mais de um nível de profundidade -- e um pacote novo aninhado não
        pode ficar invisível à guarda."""
        return [f for f in sorted(self.RAIZ.rglob("*.py"))
                if f not in self.DONOS and f.name not in self.TESTES
                and not (set(f.parts) & self.IGNORAR)]

    def test_os_donos_sao_exatamente_estes_quatro(self) -> None:
        """A lista é fechada de propósito: acrescentar um dono é uma decisão
        arquitetural, e este teste é onde ela se regista. O terceiro foi o
        ledger do provisionador (M2-C); o quarto, o ledger de comandos por
        loja (M2-E Pass 2)."""
        self.assertEqual(set(self.DONOS.values()),
                         {"assistente.db", "descoberta.db", "provisionador.db",
                          "comandos.db"})
        for dono in self.DONOS:
            self.assertTrue(dono.is_file(),
                            f"{dono} desapareceu: quem é o dono da base?")

    def test_cada_dono_so_conhece_a_sua_base(self) -> None:
        for dono, base in self.DONOS.items():
            texto = dono.read_text(encoding="utf-8")
            for alheio in self.ALHEIO[base]:
                with self.subTest(dono=dono.name, alheio=alheio):
                    self.assertNotIn(
                        alheio, texto,
                        f"{dono.name} menciona {alheio}: cada dono trata só "
                        "da sua base")

    def test_ninguem_escreve_sql_fora_dos_donos(self) -> None:
        for ficheiro in self._modulos():
            texto = ficheiro.read_text(encoding="utf-8")
            for palavra in self.PALAVRAS:
                with self.subTest(ficheiro=ficheiro.name, sql=palavra.strip()):
                    self.assertNotIn(
                        palavra, texto,
                        f"{ficheiro.name} escreve SQL: passa pelo módulo dono "
                        "da base (nucleo/registo.py ou descoberta/registo.py)")

    def test_ninguem_abre_a_base_por_fora(self) -> None:
        """sqlite3.connect() fora dos donos é o defeito da base de 0 bytes a
        voltar. Quem precisa de uma base usa abrir_db() ou
        abrir_db_existente() do módulo dono dela."""
        for ficheiro in self._modulos():
            arvore = ast.parse(ficheiro.read_text(encoding="utf-8"), str(ficheiro))
            for no in ast.walk(arvore):
                if not isinstance(no, ast.Call) or not isinstance(no.func, ast.Attribute):
                    continue
                dono = getattr(no.func.value, "id", "")
                with self.subTest(ficheiro=ficheiro.name, linha=no.lineno):
                    self.assertFalse(
                        dono == "sqlite3" and no.func.attr == "connect",
                        f"{ficheiro.name}:{no.lineno} abre a base por fora")


class LojaNova(unittest.TestCase):
    """Acrescentar uma loja não toca no núcleo.

    É a afirmação central do template, e esta classe é a prova. Faz mesmo o
    que o guia de onboarding manda fazer: copia lojas/exemplo/ para uma pasta
    nova, muda-lhe os valores, e monta o prompt dessa loja com o mesmo código
    que monta o de qualquer outra. Se algum dia for preciso editar um módulo
    de nucleo/ para acrescentar uma loja, um destes testes fica vermelho.

    A loja nova é construída em tempo de execução, e não guardada no
    repositório, por duas razões: o passo que se quer testar é a *cópia*, e
    duas lojas de exemplo versionadas divergiriam uma da outra ao primeiro
    esquecimento.
    """

    MOLDE = Path("lojas/exemplo")

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.raiz = Path(self.tmp.name) / "lojas" / "a-nova-loja"
        shutil.copytree(self.MOLDE, self.raiz)

        # O passo 2 do guia: preencher o loja.toml. Feito à mão em texto, e
        # não com uma biblioteca de escrita de TOML, porque é assim que o
        # lojista o vai fazer.
        toml = self.raiz / "loja.toml"
        toml.write_text(
            toml.read_text(encoding="utf-8")
            .replace('nome       = "Loja Exemplo"', 'nome       = "Loja Nova"')
            .replace('assinatura = "Equipa Loja Exemplo"', 'assinatura = "Equipa Loja Nova"')
            .replace("limiar_urgencia_eur  = 80", "limiar_urgencia_eur  = 250")
            .replace('frequencia_urgente   = "uma ou duas vezes por mês"',
                     'frequencia_urgente   = "quase todos os dias"'),
            encoding="utf-8",
        )
        self.loja = carregar_loja(toml)

    def montar(self, raiz: Path | None = None) -> str:
        raiz = self.raiz if raiz is None else raiz
        loja = carregar_loja(raiz / "loja.toml")
        return montar_prompt(
            loja["loja"]["nome"],
            loja["loja"]["assinatura"],
            carregar_base(documentos_de(raiz / "knowledge")),
            **fragmentos_de(raiz / "prompt"),
            limiar_urgencia=loja["politica"]["limiar_urgencia_eur"],
            frequencia_urgente=loja["politica"]["frequencia_urgente"],
        )

    def test_o_prompt_sai_com_a_loja_nova_e_sem_a_do_molde(self) -> None:
        montado = self.montar()
        self.assertIn("Loja Nova", montado)
        self.assertIn("Equipa Loja Nova", montado)
        # A identidade da loja de onde se copiou não sobrou em lado nenhum.
        self.assertNotIn("Equipa Loja Exemplo", montado)

    def test_os_valores_de_politica_chegam_ao_prompt(self) -> None:
        montado = self.montar()
        self.assertIn("acima de ~250 EUR", montado)
        self.assertIn("quase todos os dias", montado)
        # E os do molde não sobraram de lado nenhum.
        self.assertNotIn("acima de ~80 EUR", montado)
        self.assertNotIn("uma ou duas vezes por mês", montado)

    def test_duas_lojas_dao_prompts_diferentes_sem_tocar_no_codigo(self) -> None:
        self.assertNotEqual(self.montar(), self.montar(self.MOLDE))

    def test_o_esqueleto_de_politicas_fica_fora_do_prompt(self) -> None:
        """O .template é excluído pelo sufixo, e é o que permite guardar o
        formulário de onboarding no repositório sem o injetar no modelo."""
        montado = self.montar()
        self.assertIn("Políticas da Loja Exemplo", montado)
        self.assertNotIn("Copie este ficheiro para `politicas.md`", montado)

    def test_a_configuracao_da_loja_nova_carrega_inteira(self) -> None:
        for seccao in ("loja", "correio", "politica"):
            self.assertIn(seccao, self.loja)
        self.assertEqual(self.loja["politica"]["prazo_devolucao_dias"], 30)

    def test_a_loja_nova_traz_o_banco_de_ensaio_do_molde(self) -> None:
        """O passo 6 do guia manda substituir os casos pelos da loja nova.
        Só é possível substituir o que se copiou: o molde tem de os trazer."""
        self.assertTrue((self.raiz / "casos.json").is_file())
        self.assertTrue((self.raiz / "fixtures").is_dir())


class FerramentasLocais(unittest.TestCase):
    """As que leem a base e mais nada têm de correr sem os segredos de rede.

    O carregar_config() exigia os oito sempre, e o metricas.py recusava-se a
    arrancar com "Falta ANTHROPIC_API_KEY" para ler um ficheiro SQLite. O
    eval.py já tinha contornado isso à sua maneira; isto é o mecanismo
    declarado que os dois passaram a usar.
    """

    def setUp(self) -> None:
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.tmp = Path(pasta.name)
        guardado = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(guardado)))
        for nome in nucleo.config.SO_A_BASE:
            os.environ.pop(nome, None)
        os.environ["LOJA_DIR"] = "lojas/exemplo"

    def test_sem_um_unico_segredo_a_config_carrega(self) -> None:
        c = carregar_config(True, nucleo.config.SO_A_BASE)
        self.assertEqual(c.api_key, nucleo.config.NAO_PEDIDO)
        self.assertEqual(c.mailbox, nucleo.config.CAIXA_NAO_PEDIDA)

    def test_o_que_nao_foi_dispensado_continua_obrigatorio(self) -> None:
        """A dispensa é por nome. Dispensar o Graph não dispensa a Anthropic
        -- senão uma ferramenta que chama o modelo arrancava sem chave e só
        rebentava lá à frente."""
        with self.assertRaises(SystemExit) as e:
            carregar_config(True, nucleo.config.SEGREDOS_DO_GRAPH)
        self.assertIn("ANTHROPIC_API_KEY", str(e.exception))

    def test_o_env_ganha_a_dispensa(self) -> None:
        """No servidor os valores a sério estão lá, e são esses que valem."""
        os.environ["ANTHROPIC_API_KEY"] = "sk-ant-verdadeira"
        c = carregar_config(True, nucleo.config.SO_A_BASE)
        self.assertEqual(c.api_key, "sk-ant-verdadeira")

    def test_o_valor_de_recurso_nao_passa_por_uma_caixa_a_serio(self) -> None:
        """Se alguém o usar por engano, tem de dar erro e não silêncio: o
        .invalid é TLD reservado e nunca casa com um domínio verdadeiro."""
        c = carregar_config(True, nucleo.config.SO_A_BASE)
        self.assertTrue(c.dominio.endswith(".invalid"))
        self.assertIn(nucleo.config.NAO_PEDIDO, c.mailbox)

    def test_uma_ferramenta_de_leitura_nao_cria_base_nenhuma(self) -> None:
        """sqlite3.connect() criava um assistente.db de 0 bytes só por se
        perguntar pelas métricas -- e a seguir o manutencao.py deixava de
        avisar que não havia base, porque passava a haver uma, vazia."""
        caminho = self.tmp / "nao-existe" / "assistente.db"
        with self.assertRaises(SystemExit) as e:
            abrir_db_existente(caminho)
        self.assertIn("Não encontrei a base", str(e.exception))
        self.assertFalse(caminho.exists())
        self.assertFalse(caminho.parent.exists())

    def test_uma_base_existente_abre_e_migra(self) -> None:
        """Existindo, passa pelo abrir_db() -- que é quem acrescenta as
        colunas em falta numa base antiga."""
        caminho = self.tmp / "assistente.db"
        abrir_db(caminho).close()
        con = abrir_db_existente(caminho)
        self.addCleanup(con.close)
        colunas = {l[1] for l in con.execute("PRAGMA table_info(processados)")}
        self.assertIn("revisto_em", colunas)


class LogPorLoja(unittest.TestCase):
    """Cada linha de log diz de que loja é.

    Duas lojas no mesmo servidor escrevem para o mesmo journal, e sem esta
    marca as linhas são indistinguíveis: "erro-graph" não diz de quem, e
    nenhuma pergunta de frota -- que lojas falharam ontem, qual está a
    escalar mais -- tem resposta. Retrofitar depois obrigava a tocar nas 27
    chamadas espalhadas pelo projeto.
    """

    def setUp(self) -> None:
        anterior = nucleo.texto._LOJA
        self.addCleanup(nucleo.texto.definir_loja, anterior)

    def _linha(self, *args: object, **kw: object) -> str:
        capturado = io.StringIO()
        with contextlib.redirect_stdout(capturado):
            nucleo.texto.log(*args, **kw)  # type: ignore[arg-type]
        return capturado.getvalue().strip()

    def test_sem_loja_definida_a_linha_fica_como_estava(self) -> None:
        """As ferramentas que correm antes de haver Config nenhuma continuam
        a escrever o que escreviam."""
        nucleo.texto.definir_loja("")
        self.assertEqual(self._linha("evento", x=1).split(" | ")[1:], ["evento", "x=1"])

    def test_a_loja_vai_primeiro(self) -> None:
        """Primeiro e não no meio: é por onde se filtra o journal, e um campo
        que muda de posição conforme o evento não serve para isso."""
        nucleo.texto.definir_loja("tripat3s")
        self.assertIn("| loja=tripat3s email=<a@b>", self._linha("rascunho", email="<a@b>"))

    def test_uma_chamada_pode_dizer_de_que_loja_fala(self) -> None:
        """O caminho que um processo a servir várias lojas usará, por
        mensagem: o parâmetro ganha ao valor do processo."""
        nucleo.texto.definir_loja("uma")
        self.assertIn("loja=outra", self._linha("evento", loja="outra"))

    def test_carregar_config_diz_qual_e_a_loja(self) -> None:
        """Ninguém tem de se lembrar de o fazer: toda a gente passa pelo
        carregar_config, e é lá que fica definido."""
        nucleo.texto.definir_loja("")
        guardado = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(guardado)))
        for nome in nucleo.config.SO_A_BASE:
            os.environ.pop(nome, None)
        os.environ["LOJA_DIR"] = "lojas/exemplo"
        carregar_config(True, nucleo.config.SO_A_BASE)
        self.assertEqual(nucleo.texto._LOJA, "exemplo")


class IdentificadorDaLoja(unittest.TestCase):
    """Uma loja tem de ter um nome que sobreviva à pasta onde vive.

    Até aqui a identidade de uma loja era o nome da pasta, e mais nada. Serve
    enquanto tudo o que a observa está na mesma máquina que ela: o LOJA_DIR
    aponta, e a pasta de estado deriva daí. Deixa de servir no instante em que
    alguém de fora tem de nomeá-la -- uma saída em JSON, a frota, e um dia uma
    base de dados que não sabe o que é uma pasta.

    O procedimento de renomear uma loja (docs/template) tem cinco passos e
    perde histórico se algum falhar. Um nome declarado no loja.toml separa as
    duas coisas: a pasta pode mudar, a identidade não.

    O que **não** muda é a marca de dono da pasta de estado. É a guarda que
    impede duas lojas de partilharem cursor, compara o caminho e mais nada, e
    escrever-lhe o id lá dentro faria falhar o arranque de todas as
    instalações que já existem -- ver test_a_marca_de_dono_continua_a_ser_o_caminho.
    """

    def setUp(self) -> None:
        # O mesmo cuidado do EstadoPorLoja: estas configurações criam pastas
        # de estado, e não devem sujar a árvore do repositório.
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.estado = Path(self.tmp.name) / "estado"
        remendo = patch.object(nucleo.config, "ESTADO", self.estado)
        remendo.start()
        self.addCleanup(remendo.stop)
        sem_dotenv = patch.object(nucleo.config, "load_dotenv", lambda *a, **k: False)
        sem_dotenv.start()
        self.addCleanup(sem_dotenv.stop)

    def _config(self, loja_dir: str):
        with patch.dict(os.environ, dict(CREDENCIAIS_FALSAS, LOJA_DIR=loja_dir)):
            os.environ.pop("DB_FILE", None)
            return carregar_config(None)

    def _loja_com_id(self, nome: str, id_declarado: str | None) -> Path:
        raiz = Path(self.tmp.name) / "lojas" / nome
        shutil.copytree(Path("lojas/exemplo"), raiz)
        if id_declarado is not None:
            toml = raiz / "loja.toml"
            toml.write_text(
                toml.read_text(encoding="utf-8").replace(
                    "[loja]", f'[loja]\nid         = "{id_declarado}"', 1),
                encoding="utf-8")
        return raiz

    def test_sem_id_declarado_a_loja_chama_se_como_a_pasta(self) -> None:
        """A omissão não é vazio nem "desconhecido": é o que a loja já é hoje.
        É isto que faz com que não haja migração nenhuma a correr."""
        self.assertEqual(cfg().identificador, "exemplo")
        self.assertEqual(cfg(raiz=Path("lojas/outra-qualquer")).identificador,
                         "outra-qualquer")

    def test_o_id_declarado_ganha_ao_nome_da_pasta(self) -> None:
        self.assertEqual(
            cfg(id_configurado="loja-a", raiz=Path("lojas/pasta-b")).identificador,
            "loja-a")

    def test_a_loja_de_exemplo_nao_precisa_de_declarar_nada(self) -> None:
        """A loja que está no repositório não tem `[loja] id`, de propósito: é
        ela que exercita o caminho da omissão em cada corrida da suite."""
        self.assertNotIn("id ", (Path("lojas/exemplo/loja.toml")
                                 .read_text(encoding="utf-8")))
        self.assertEqual(self._config("lojas/exemplo").identificador, "exemplo")

    def test_o_id_do_loja_toml_chega_a_config(self) -> None:
        raiz = self._loja_com_id("pasta-nova", "loja-de-sempre")
        c = self._config(str(raiz))
        self.assertEqual(c.identificador, "loja-de-sempre")
        # E a pasta de estado continua a derivar da pasta, não do id: é a
        # convenção que impede duas lojas de partilharem cursor, e o id não
        # tem nada que ver com ela.
        self.assertEqual(c.estado, self.estado / "pasta-nova")

    def test_um_id_vazio_cai_na_omissao(self) -> None:
        """Um `id = ""` deixado por engano não pode dar uma loja sem nome nas
        saídas em JSON -- um identificador vazio agrega tudo o que estiver
        vazio, e ninguém repara."""
        raiz = self._loja_com_id("pasta-vazia", "   ")
        self.assertEqual(self._config(str(raiz)).identificador, "pasta-vazia")

    def test_a_marca_de_dono_continua_a_ser_o_caminho(self) -> None:
        """A guarda de _confirmar_dono() compara o conteúdo do loja.txt com o
        caminho da loja. Se o id passasse a ser escrito lá, o primeiro arranque
        de qualquer instalação existente falhava a dizer que a pasta de estado
        é de outra loja."""
        raiz = self._loja_com_id("com-id", "outro-nome")
        self._config(str(raiz))
        marca = self.estado / "com-id" / "loja.txt"
        self.assertEqual(marca.read_text(encoding="utf-8").strip(),
                         str(raiz).replace("\\", "/"))
        self.assertNotIn("outro-nome", marca.read_text(encoding="utf-8"))

    def test_o_gerador_escreve_o_id_da_loja_nova(self) -> None:
        """Uma loja gerada nasce com o nome declarado. Não é uma pergunta da
        ficha: ninguém pergunta a um lojista como se chama a pasta dele."""
        f = ficha_ouro()
        self.assertIn(f'id         = "{f.loja}"', moldes_admissao.loja_toml(f))


class RegimeDaInstalacao(unittest.TestCase):
    """Ensaio e produção são números diferentes, e a diferença tem de ficar
    gravada na altura.

    Os primeiros dias de uma loja são anormais por construção: a base de
    conhecimento ainda está a ser afinada, o lojista mexe no prompt, e o
    volume não é o volume real. Se essas linhas ficarem indistinguíveis das
    outras, contaminam a média que descreve a loja -- e é essa média que
    depois serve para lhe recomendar um plano.

    Não se recupera depois: o regime muda com uma variável de ambiente e a
    base não guarda o histórico dessa mudança. Ou fica na linha no dia, ou
    não fica nunca.
    """

    def setUp(self) -> None:
        guardado = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(guardado)))
        for nome in nucleo.config.SO_A_BASE:
            os.environ.pop(nome, None)
        os.environ.pop("REGIME", None)
        os.environ["LOJA_DIR"] = "lojas/exemplo"
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.con = abrir_db(Path(pasta.name) / "t.db")
        self.addCleanup(self.con.close)

    def _regime(self, message_id: str) -> str | None:
        return self.con.execute(
            "SELECT regime FROM processados WHERE message_id = ?", (message_id,)
        ).fetchone()[0]

    def test_uma_instalacao_que_nunca_ouviu_falar_disto_esta_em_producao(self) -> None:
        """A omissão não é "desconhecido": as instalações que já correm hoje
        estão em produção, e marcá-las de outra forma seria inventar."""
        self.assertEqual(carregar_config(True, nucleo.config.SO_A_BASE).regime,
                         "producao")

    def test_o_ensaio_e_declarado(self) -> None:
        os.environ["REGIME"] = "ensaio"
        self.assertEqual(carregar_config(True, nucleo.config.SO_A_BASE).regime,
                         "ensaio")

    def test_o_regime_nao_se_adivinha_a_partir_do_dry_run(self) -> None:
        """São duas perguntas diferentes: um ensaio escreve rascunhos a sério
        na caixa, e uma loja em produção pode passar uma semana em simulação
        depois de uma alteração ao prompt."""
        os.environ["REGIME"] = "ensaio"
        self.assertEqual(carregar_config(False, nucleo.config.SO_A_BASE).regime,
                         "ensaio")
        os.environ["REGIME"] = "producao"
        self.assertEqual(carregar_config(True, nucleo.config.SO_A_BASE).regime,
                         "producao")

    def test_um_regime_desconhecido_para_o_arranque(self) -> None:
        """Como o fornecedor de correio: um nome que ninguém reconhece pára,
        em vez de ser gravado em milhares de linhas até alguém reparar."""
        os.environ["REGIME"] = "testes"
        with self.assertRaises(SystemExit) as e:
            carregar_config(True, nucleo.config.SO_A_BASE)
        self.assertIn("REGIME", str(e.exception))

    def test_o_regime_fica_gravado_em_cada_linha(self) -> None:
        m = msg()
        registar(self.con, m, "rascunhar", "x", "Olá,", regime="ensaio")
        self.assertEqual(self._regime(m["message_id"]), "ensaio")

    def test_um_email_saltado_num_ensaio_tambem_e_do_ensaio(self) -> None:
        """Ao contrário do custo, isto não é sobre a chamada ao modelo: um
        email que a triagem descartou foi tratado por esta instalação, neste
        regime, e conta para o volume."""
        m = msg(de="newsletter@x.com")
        processar(m, cfg(regime="ensaio"), GraphFalso(), ShopifyFalsa(), self.con,
                  ClienteFalso({}), "prompt", BLOQUEADOS)
        self.assertEqual(self._regime(m["message_id"]), "ensaio")

    def test_nenhuma_gravacao_da_passagem_esquece_o_regime(self) -> None:
        """A guarda que impede o defeito de voltar por uma porta lateral.

        O registar() tem omissão vazia -- tem de ter, ou as dezenas de
        chamadas destes testes deixavam de compilar. A consequência é que uma
        gravação nova que se esqueça do regime não falha: grava vazio, em
        silêncio, e só se descobre quando alguém for contar. Isto lê o
        passagem.py e conta as chamadas.
        """
        arvore = ast.parse(Path("passagem.py").read_text(encoding="utf-8"),
                           "passagem.py")
        chamadas = [no for no in ast.walk(arvore)
                    if isinstance(no, ast.Call)
                    and isinstance(no.func, ast.Name) and no.func.id == "registar"]
        self.assertTrue(chamadas, "não encontrei chamadas ao registar()")
        for no in chamadas:
            nomes = {kw.arg for kw in no.keywords}
            with self.subTest(linha=no.lineno):
                self.assertTrue(
                    "regime" in nomes or None in nomes,
                    f"registar() na linha {no.lineno} não passa o regime")
        # E o dicionário que as três chamadas com ** desdobram tem-no lá.
        self.assertIn('"regime": cfg.regime',
                      Path("passagem.py").read_text(encoding="utf-8"))


class BatimentoDaPassagem(unittest.TestCase):
    """Uma loja parada e uma loja sem emails têm de deixar registos diferentes.

    A passagem saía em `if not mensagens: return 0` sem escrever nada. Ao fim
    de três dias de silêncio, o registo de uma caixa calma e o de um serviço
    morto eram indistinguíveis -- e distinguir os dois é a única pergunta que
    uma frota tem mesmo de saber responder.

    Não se resolve a olhar para o systemd: o systemd sabe da unidade e não da
    loja, vive noutra máquina, e no Windows nem existe. O sítio onde a loja diz
    que está viva tem de ser o mesmo onde ela guarda tudo o resto.
    """

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.con = abrir_db(Path(self.tmp.name) / "t.db")
        self.addCleanup(self.con.close)
        self.cfg = cfg(db=Path(self.tmp.name) / "t.db")
        self.abertas: list[sqlite3.Connection] = []

    def _abrir(self, caminho: Path) -> sqlite3.Connection:
        """O abrir_db() da passagem: uma ligação própria a cada main(), que o
        main() fecha. O self.con fica de fora, para se ler o registo depois."""
        con = abrir_db(caminho)
        self.addCleanup(con.close)
        self.abertas.append(con)
        return con

    def _correr(self, graph, cliente=None, mensagens_ja_vistas: bool = True) -> int:
        if mensagens_ja_vistas:
            gravar_cursor(self.con, "2026-01-01T00:00:00Z")
        with patch.object(passagem, "carregar_config", lambda *a, **k: self.cfg), \
             patch.object(passagem, "abrir_db", self._abrir), \
             patch.object(passagem, "criar_correio", lambda c: graph), \
             patch.object(passagem, "criar_comercio", lambda c: ShopifyFalsa()), \
             patch.object(passagem, "criar_modelo",
                          lambda c: cliente or ClienteFalso({})), \
             patch.object(passagem, "construir_prompt", lambda c: "prompt"):
            return passagem.main([])

    def test_uma_caixa_sem_mensagens_novas_deixa_rasto(self) -> None:
        """O ponto cego inteiro numa linha: antes disto, esta passagem não
        escrevia um byte."""
        self._correr(GraphFalso(novas=[]))
        b = batimento(self.con)
        self.assertNotEqual(b["ultima_passagem"], "")
        self.assertEqual(b["estado"], "sem-mensagens")

    def test_o_primeiro_arranque_tambem_conta_como_batimento(self) -> None:
        self._correr(GraphFalso(novas=[]), mensagens_ja_vistas=False)
        self.assertEqual(batimento(self.con)["estado"], "arranque")

    def test_um_erro_do_graph_fica_dito_com_a_hora(self) -> None:
        self._correr(GraphFalso(novas=RuntimeError("Graph 503")))
        b = batimento(self.con)
        self.assertEqual(b["estado"], "erro-graph")
        self.assertIn("Graph 503", b["ultimo_erro"])
        self.assertNotEqual(b["ultimo_erro_em"], "")

    def test_uma_passagem_com_trabalho_marca_a_ultima_decisao(self) -> None:
        self._correr(GraphFalso(novas=[msg()]),
                     ClienteFalso({"acao": "escalar", "motivo": "x", "corpo": "",
                                   "categoria": "OUTRO"}))
        b = batimento(self.con)
        self.assertEqual(b["estado"], "ok")
        self.assertNotEqual(b["ultima_decisao"], "")

    def test_uma_passagem_so_de_newsletters_nao_marca_decisao(self) -> None:
        """A loja está viva, e não decidiu nada. São duas informações
        diferentes e não se leem da mesma maneira."""
        self._correr(GraphFalso(novas=[msg(de="newsletter@x.com")]))
        b = batimento(self.con)
        self.assertEqual(b["estado"], "ok")
        self.assertEqual(b["ultima_decisao"], "")

    def test_falhas_do_modelo_ficam_no_estado(self) -> None:
        self._correr(GraphFalso(novas=[msg()]),
                     ClienteFalso(RuntimeError("sem saldo")))
        b = batimento(self.con)
        self.assertEqual(b["estado"], "falhas")
        self.assertIn("falharam no modelo", b["ultimo_erro"])

    def test_um_erro_antigo_nao_e_apagado_por_uma_passagem_boa(self) -> None:
        """Uma avaria que se resolveu sozinha às três da manhã tem de continuar
        visível de manhã. Quem a lê compara-a com a hora da última passagem."""
        self._correr(GraphFalso(novas=RuntimeError("Graph 503")))
        self._correr(GraphFalso(novas=[]))
        b = batimento(self.con)
        self.assertEqual(b["estado"], "sem-mensagens")
        self.assertIn("Graph 503", b["ultimo_erro"])

    def test_o_batimento_nao_toca_no_cursor(self) -> None:
        """A garantia que interessa: isto é medição, e o cursor é o sítio onde
        o assistente ia. Um deslize aqui salta emails de clientes."""
        gravar_cursor(self.con, "2026-05-05T10:00:00Z")
        with patch.object(passagem, "carregar_config", lambda *a, **k: self.cfg), \
             patch.object(passagem, "abrir_db", self._abrir), \
             patch.object(passagem, "criar_correio", lambda c: GraphFalso(novas=[])):
            passagem.main([])
        self.assertEqual(cursor_atual(self.con), "2026-05-05T10:00:00Z")

    # ── os caminhos terminais que escapavam ──────────────────────────────
    def _correr_e_apanhar(self, **remendos) -> BaseException | None:
        """Corre a passagem com um remendo que a faz sair pelo caminho mau, e
        devolve o que saiu. Re-lançar é o comportamento esperado."""
        gravar_cursor(self.con, "2026-01-01T00:00:00Z")
        base = {
            "carregar_config": lambda *a, **k: self.cfg,
            "abrir_db": self._abrir,
            "criar_correio": lambda c: GraphFalso(novas=[msg()]),
            "criar_comercio": lambda c: ShopifyFalsa(),
            "criar_modelo": lambda c: ClienteFalso({}),
            "construir_prompt": lambda c: "prompt",
        }
        base.update(remendos)
        pilha = contextlib.ExitStack()
        with pilha:
            for nome, valor in base.items():
                pilha.enter_context(patch.object(passagem, nome, valor))
            try:
                passagem.main([])
            except BaseException as exc:  # noqa: BLE001
                return exc
        return None

    def test_um_token_que_nao_veio_deixa_rasto(self) -> None:
        """O `sys.exit` do _token() é um SystemExit, e um `except Exception`
        não o apanha. A loja ficava calada, e uma loja calada na frota lê-se
        como uma caixa sem emails."""
        def rebenta(cfg):
            raise SystemExit("Graph: o MSAL não devolveu token")

        saiu = self._correr_e_apanhar(criar_correio=rebenta)
        self.assertIsInstance(saiu, SystemExit)
        b = batimento(self.con)
        self.assertEqual(b["estado"], "erro-saida")
        self.assertIn("não devolveu token", b["ultimo_erro"])

    def test_o_alerta_de_seguranca_deixa_rasto(self) -> None:
        """O caminho mais grave do sistema: a aplicação leu uma caixa que não
        é a sua. Saía com a mensagem e sem uma linha no registo."""
        def alerta(con, cfg, graph):
            raise SystemExit("ALERTA DE SEGURANÇA: a aplicação conseguiu ler ...")

        saiu = self._correr_e_apanhar(verificar_restricao_diaria=alerta)
        self.assertIsInstance(saiu, SystemExit)
        b = batimento(self.con)
        self.assertEqual(b["estado"], "erro-saida")
        self.assertIn("ALERTA DE SEGURANÇA", b["ultimo_erro"])

    def test_um_prompt_que_nao_se_constroi_deixa_rasto(self) -> None:
        """`Base de conhecimento vazia` é um sys.exit no meio da passagem."""
        def rebenta(cfg):
            raise SystemExit("Base de conhecimento vazia")

        self._correr_e_apanhar(construir_prompt=rebenta)
        self.assertEqual(batimento(self.con)["estado"], "erro-saida")

    def test_um_adaptador_que_nao_se_constroi_deixa_rasto(self) -> None:
        def rebenta(cfg):
            raise SystemExit("PLATAFORMA='x' não existe")

        self._correr_e_apanhar(criar_comercio=rebenta)
        self.assertEqual(batimento(self.con)["estado"], "erro-saida")

    def test_uma_excecao_inesperada_do_lote_deixa_rasto_e_continua_a_falhar(self) -> None:
        """Um erro de programação não pode virar um estado silencioso -- mas
        também não pode ser engolido. Fica escrito **e** volta a ser lançado:
        o processo falha, o systemd vê, e o OnFailure dispara."""
        def rebenta(*a, **k):
            raise KeyError("uma chave que ninguém esperava")

        saiu = self._correr_e_apanhar(processar=rebenta)
        self.assertIsInstance(saiu, KeyError)
        b = batimento(self.con)
        self.assertEqual(b["estado"], "erro-inesperado")
        self.assertIn("KeyError", b["ultimo_erro"])

    def test_o_alerta_de_falhas_seguidas_tambem_deixa_rasto(self) -> None:
        """O sys.exit do fim da passagem é o alerta que existe para acordar
        alguém. Aparecer na frota é metade do ponto."""
        gravar_meta(self.con, "falhas_seguidas", "2")
        saiu = self._correr_e_apanhar(
            criar_modelo=lambda c: ClienteFalso(RuntimeError("sem saldo")))
        self.assertIsInstance(saiu, SystemExit)
        self.assertEqual(batimento(self.con)["estado"], "erro-saida")

    def test_o_batimento_nunca_tapa_o_erro_que_o_motivou(self) -> None:
        """Se a base estiver trancada, o registo do problema falha -- e o
        problema original é mais importante do que o registo dele."""
        def rebenta(*a, **k):
            raise RuntimeError("base trancada")

        with patch.object(passagem, "gravar_batimento", rebenta):
            saiu = self._correr_e_apanhar(
                construir_prompt=lambda c: (_ for _ in ()).throw(
                    SystemExit("prompt em falta")))
        self.assertIsInstance(saiu, SystemExit)
        self.assertIn("prompt em falta", str(saiu))

    # ── a ligação que o main() abriu fecha-se em todos os caminhos ───────
    def _ficou_fechada(self, con: sqlite3.Connection) -> bool:
        try:
            con.execute("SELECT 1")
        except sqlite3.ProgrammingError:
            return True
        return False

    def test_a_ligacao_fecha_num_retorno_normal(self) -> None:
        self.assertEqual(self._correr(GraphFalso(novas=[])), 0)
        [aberta] = self.abertas
        self.assertTrue(self._ficou_fechada(aberta))

    def test_a_ligacao_fecha_num_retorno_com_codigo_de_erro(self) -> None:
        self.assertEqual(self._correr(GraphFalso(novas=RuntimeError("Graph 503"))), 1)
        [aberta] = self.abertas
        self.assertTrue(self._ficou_fechada(aberta))

    def test_a_ligacao_fecha_num_system_exit(self) -> None:
        def rebenta(cfg):
            raise SystemExit("Graph: o MSAL não devolveu token")

        saiu = self._correr_e_apanhar(criar_correio=rebenta)
        self.assertIsInstance(saiu, SystemExit)
        [aberta] = self.abertas
        self.assertTrue(self._ficou_fechada(aberta))
        # Fechar não custou o rasto: o batimento foi gravado antes.
        self.assertEqual(batimento(self.con)["estado"], "erro-saida")

    def test_a_ligacao_fecha_numa_excecao(self) -> None:
        def rebenta(*a, **k):
            raise KeyError("uma chave que ninguém esperava")

        saiu = self._correr_e_apanhar(processar=rebenta)
        self.assertIsInstance(saiu, KeyError)
        [aberta] = self.abertas
        self.assertTrue(self._ficou_fechada(aberta))
        self.assertEqual(batimento(self.con)["estado"], "erro-inesperado")

    def test_uma_loja_que_nunca_correu_diz_isso_e_nao_rebenta(self) -> None:
        self.assertEqual(batimento(self.con)["ultima_passagem"], "")
        self.assertEqual(batimento(self.con)["falhas_seguidas"], 0)


class VerificacaoEmJson(unittest.TestCase):
    """A verificação prévia legível por uma máquina.

    Existe para o botão "Testar ligação" da dashboard, que ainda não existe --
    e é por isso que o que se fixa aqui é o **contrato**, não a prosa. O id de
    cada verificação é o que o botão vai ligar; o título é para uma pessoa ler
    no dia da instalação e pode mudar amanhã.

    Corrige de passagem um defeito que a saída de texto tinha: os títulos
    diziam "Chave da Anthropic" e "Autenticação na Shopify" venha lá o que
    viesse no .env. Uma instalação com outro fornecedor via o nome do
    fornecedor da primeira loja no seu próprio relatório.
    """

    # Os ids que a dashboard vai poder contar como existentes. Acrescentar um
    # não parte nada; tirar ou renomear um obriga a subir o CONTRATO.
    IDS = {
        "config", "conhecimento.base", "ia.credencial",
        "correio.autenticacao", "correio.caixa", "correio.restricao_caixa",
        "comercio.token", "comercio.leitura",
    }

    def _correr(self, *argv, **ambiente) -> tuple[str, int]:
        base = {
            "LOJA_DIR": "lojas/prova", "MAILBOX": "apoio@ceramica.invalid",
            "FORNECEDOR": "falso", "PLATAFORMA": "falsa",
            "FORNECEDOR_IA": "falso", "DRY_RUN": "true",
        }
        base.update(ambiente)
        saida = io.StringIO()
        with patch.dict(os.environ, base), \
             patch.object(nucleo.config, "load_dotenv", lambda *a, **k: False), \
             patch.object(nucleo.config, "ESTADO", Path(self.tmp.name) / "estado"), \
             contextlib.redirect_stdout(saida):
            os.environ.pop("DB_FILE", None)
            codigo = verificar.main(list(argv))
        return saida.getvalue(), codigo

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)

    def test_a_saida_e_json_e_mais_nada(self) -> None:
        """Quem lê é um programa. Uma linha de prosa antes do documento
        obriga-o a adivinhar onde começa."""
        texto, _codigo = self._correr("--json")
        documento = json.loads(texto)
        self.assertEqual(documento["contrato"], "verificacao/1")

    def test_o_documento_traz_a_loja_e_o_identificador(self) -> None:
        documento = json.loads(self._correr("--json")[0])
        self.assertEqual(documento["loja"], "prova")
        self.assertEqual(documento["identificador"], "prova-ceramica")

    def test_os_ids_estao_todos_la(self) -> None:
        documento = json.loads(self._correr("--json")[0])
        presentes = {v["id"] for v in documento["verificacoes"]}
        em_falta = self.IDS - presentes
        self.assertEqual(em_falta, set(), f"faltam ids: {sorted(em_falta)}")

    def test_o_fornecedor_e_um_campo_e_nao_parte_do_titulo(self) -> None:
        """O que impede o relatório de uma loja dizer o nome do fornecedor de
        outra. O título pode nomeá-lo para uma pessoa ler; o que uma máquina lê
        é o campo."""
        documento = json.loads(self._correr("--json")[0])
        por_id = {v["id"]: v for v in documento["verificacoes"]}
        self.assertEqual(por_id["ia.credencial"]["fornecedor"], "falso")
        self.assertEqual(por_id["comercio.token"]["fornecedor"], "falsa")
        self.assertEqual(por_id["correio.caixa"]["fornecedor"], "falso")
        # E nenhum id nomeia um fornecedor concreto: o id é o contrato.
        for ident in por_id:
            with self.subTest(id=ident):
                for nome in ("anthropic", "shopify", "outlook", "falso"):
                    self.assertNotIn(nome, ident)

    def test_o_resumo_conta_falhas_e_avisos(self) -> None:
        documento = json.loads(self._correr("--json")[0])
        estados = [v["estado"] for v in documento["verificacoes"]]
        self.assertEqual(documento["resumo"]["falhas"],
                         estados.count("falha"))
        self.assertEqual(documento["resumo"]["avisos"],
                         estados.count("aviso"))
        self.assertIn(documento["resumo"]["estado"], ("ok", "avisos", "falha"))

    def test_o_codigo_de_saida_e_o_mesmo_nos_dois_modos(self) -> None:
        """O --json é uma segunda saída da mesma corrida, não uma segunda
        corrida. Um script de instalação que troque de modo não pode passar a
        ver outro veredito."""
        _texto_json, codigo_json = self._correr("--json")
        _texto, codigo = self._correr()
        self.assertEqual(codigo_json, codigo)

    def test_um_estado_por_verificacao_e_so_tres_valores(self) -> None:
        documento = json.loads(self._correr("--json")[0])
        for v in documento["verificacoes"]:
            with self.subTest(id=v["id"]):
                self.assertIn(v["estado"], ("ok", "falha", "aviso"))

    def test_um_duble_em_producao_reprova(self) -> None:
        """Os dublês respondem a tudo: sem esta verificação, uma instalação com
        `FORNECEDOR=falso` e `DRY_RUN=false` passava o relatório inteiro para
        depois não responder a um único cliente."""
        texto, codigo = self._correr("--json", DRY_RUN="false")
        documento = json.loads(texto)
        por_id = {v["id"]: v for v in documento["verificacoes"]}
        self.assertEqual(por_id["costuras"]["estado"], "falha")
        self.assertIn("DRY_RUN", por_id["costuras"]["detalhe"])
        self.assertEqual(codigo, 1)

    def test_o_dry_run_verificado_e_o_da_instalacao(self) -> None:
        """O aviso do DRY_RUN existe desde o primeiro dia e nunca disparava: a
        própria chamada ao carregar_config forçava a condição a ser falsa."""
        documento = json.loads(self._correr("--json", DRY_RUN="false")[0])
        estados = {v["id"]: v["estado"] for v in documento["verificacoes"]}
        self.assertEqual(estados.get("dry_run"), "aviso")

    def test_sem_costuras_nao_se_verifica_o_resto(self) -> None:
        """As verificações seguintes construiriam adaptadores que a passagem se
        recusaria a construir, e diriam que está tudo bem numa instalação que
        não arranca."""
        documento = json.loads(self._correr("--json", DRY_RUN="false")[0])
        ids = {v["id"] for v in documento["verificacoes"]}
        self.assertNotIn("ia.credencial", ids)
        self.assertNotIn("correio.caixa", ids)

    def test_uma_configuracao_invalida_ainda_da_documento(self) -> None:
        """`MAX_BODY_CHARS=banana` é um ValueError vindo de um int(). Uma
        verificação que rebenta com traceback perante uma configuração mal
        escrita é uma verificação que não serve para verificar -- e quem a
        chamar por HTTP recebe um corpo vazio em vez de um diagnóstico."""
        texto, codigo = self._correr("--json", MAX_BODY_CHARS="banana")
        documento = json.loads(texto)
        self.assertEqual(documento["contrato"], "verificacao/1")
        self.assertEqual(documento["resumo"]["estado"], "falha")
        [falha] = [v for v in documento["verificacoes"] if v["estado"] == "falha"]
        self.assertEqual(falha["id"], "config")
        self.assertIn("banana", falha["detalhe"])
        self.assertEqual(codigo, 1)

    def test_uma_loja_inexistente_ainda_da_documento(self) -> None:
        """O outro erro de configuração que acontece a sério, no dia da
        instalação: o LOJA_DIR mal escrito."""
        texto, codigo = self._correr("--json", LOJA_DIR="lojas/nao-existe")
        documento = json.loads(texto)
        self.assertEqual(documento["resumo"]["falhas"], 1)
        self.assertEqual(codigo, 1)

    def test_um_erro_de_programacao_nao_se_disfarca_de_falha(self) -> None:
        """A lista de erros apanhados é fechada de propósito: um bug não tem
        nada que se disfarçar de "falha estruturada" num JSON bem formado."""
        self.assertNotIn(Exception, verificar.ERROS_DE_CONFIGURACAO)
        self.assertNotIn(RuntimeError, verificar.ERROS_DE_CONFIGURACAO)

    def test_a_verificacao_nao_grava_consumo_sem_base(self) -> None:
        """Corre-se antes de a loja existir. Criar a base aqui era criar o
        ficheiro de 0 bytes que o abrir_db_existente evita."""
        self._correr("--json")
        self.assertFalse((Path(self.tmp.name) / "estado" / "prova"
                          / "assistente.db").exists())


class VerificacaoPrevia(unittest.TestCase):
    """O que corre no dia da instalação, em verificar.py.

    Passou a ir pelo protocolo -- verificar_ligacao() e consegue_ler_caixa()
    -- em vez de refazer os pedidos com _token()/_pedir() e classificar a
    resposta com `"403" in str(exc)`. Era a única comparação por texto que
    restava no repositório, e nucleo/protocolos.py diz por escrito que o
    `estado: int` existe para não haver nenhuma.
    """

    def relatar(self, g: object, outra: str | None, **over: object) -> verificar.Relatorio:
        r = verificar.Relatorio()
        with contextlib.redirect_stdout(io.StringIO()):
            verificar.verificar_restricao(r, cfg(**over), g, outra)
        return r

    def test_a_ligacao_pede_o_token_e_so_depois_le_a_caixa(self) -> None:
        g = CorreioFalso()
        g.verificar_ligacao()
        self.assertEqual(g.chamadas, [("_token",), ("_pedir", "GET")])

    def test_sem_token_nao_se_chega_a_ler_a_caixa(self) -> None:
        """As duas linhas do relatório distinguem-se pelo tipo da exceção, e
        é isso que diz a quem instala qual das duas coisas corrigir."""
        g = CorreioFalso(token=SystemExit("Graph: sem token"))
        with self.assertRaises(SystemExit):
            g.verificar_ligacao()
        self.assertEqual(g.chamadas, [("_token",)])

    def test_negado_e_o_resultado_que_se_quer(self) -> None:
        r = self.relatar(CorreioFalso(AcessoNegado(403, "negado")), "colega@empresa.example")
        self.assertEqual((r.falhas, r.avisos), (0, 0))

    def test_inexistente_nao_prova_nem_desmente(self) -> None:
        g = CorreioFalso(MensagemNaoEncontrada(404, "não encontrado"))
        r = self.relatar(g, "pessoa-que-ja-saiu@empresa.example")
        self.assertEqual((r.falhas, r.avisos), (0, 1))

    def test_ler_a_outra_caixa_e_a_falha_que_trava_a_instalacao(self) -> None:
        """O cenário que este ficheiro existe para apanhar: a aplicação leu
        uma caixa que não é a sua, logo o New-ApplicationAccessPolicy não
        está no sítio."""
        r = self.relatar(CorreioFalso(), "colega@empresa.example")
        self.assertEqual((r.falhas, r.avisos), (1, 0))

    def test_erro_inesperado_avisa_mas_nao_confirma_nada(self) -> None:
        r = self.relatar(CorreioFalso(ErroCorreio(500, "falha do servidor")),
                         "colega@empresa.example")
        self.assertEqual((r.falhas, r.avisos), (0, 1))

    def test_falha_de_transporte_avisa_mas_nao_confirma_nada(self) -> None:
        r = self.relatar(CorreioFalso(httpx.ConnectError("sem rede")),
                         "colega@empresa.example")
        self.assertEqual((r.falhas, r.avisos), (0, 1))

    def test_sem_endereco_nao_se_sonda_nada(self) -> None:
        g = CorreioFalso(AcessoNegado(403, "negado"))
        r = self.relatar(g, None)
        self.assertEqual((r.falhas, r.avisos), (0, 1))
        self.assertEqual(g.chamadas, [])

    def test_a_propria_caixa_alvo_nao_prova_restricao_nenhuma(self) -> None:
        g = CorreioFalso(AcessoNegado(403, "negado"))
        r = self.relatar(g, CAIXA)
        self.assertEqual((r.falhas, r.avisos), (0, 1))
        self.assertEqual(g.chamadas, [])


def superficie_do_protocolo(protocolo: object) -> set[str]:
    """Os nomes que um adaptador tem mesmo de implementar.

    O fallback para Python < 3.12 (antes do __protocol_attrs__) apanhava o
    _abc_impl e o _is_protocol, que o typing põe na classe e que nenhum
    adaptador implementa -- nessas versões o teste acusava os dois como
    métodos em falta. Nunca se viu porque o CI corre 3.12 e o
    desenvolvimento 3.14; era uma compatibilidade afirmada e não exercitada.
    """
    nomes = set(getattr(protocolo, "__protocol_attrs__", ()))
    if not nomes:  # Python < 3.12
        nomes = {
            n for n in vars(protocolo)
            if not n.startswith("__") and n not in {"_abc_impl", "_is_protocol"}
        }
    return {n for n in nomes if n != "base"}


class ConformidadeDoCorreio(unittest.TestCase):
    """O adaptador real e o falso têm de cobrir o mesmo contrato.

    Isto existe por causa de uma falha real: o GraphFalso nunca implementou
    novas() nem _token(), e durante meses ninguém deu por isso -- um dublê
    que diverge do adaptador enfraquece a suite inteira em silêncio, porque
    os testes continuam verdes a exercitar uma coisa que já não existe.
    """

    def superficie(self) -> set[str]:
        return superficie_do_protocolo(Correio)

    def test_o_protocolo_nao_tem_forma_nenhuma_de_enviar(self) -> None:
        """A ausência é a garantia: a aplicação nunca pediu Mail.Send, e um
        método com esse nome apareceria em qualquer autocompletar."""
        suspeitos = {n for n in self.superficie()
                     if "enviar" in n or "send" in n.lower() or "responder" in n}
        self.assertEqual(suspeitos, set())

    def test_o_adaptador_real_cobre_o_protocolo(self) -> None:
        em_falta = self.superficie() - set(dir(Graph))
        self.assertEqual(em_falta, set(), f"Graph não implementa {sorted(em_falta)}")

    def test_o_falso_cobre_o_protocolo(self) -> None:
        em_falta = self.superficie() - set(dir(CorreioFalso))
        self.assertEqual(em_falta, set(),
                         f"CorreioFalso não implementa {sorted(em_falta)}")

    def test_o_token_sem_access_token_sai_com_a_mensagem(self) -> None:
        """A credencial expirada tem de dar a mensagem escrita, nao um NameError.

        O _token() chamava sys.exit() num modulo que nao importava o sys. O ramo
        so corre quando a MSAL devolve resposta sem access_token -- segredo
        rodado, tenant errado, credencial expirada -- e e precisamente o cenario
        que uma plataforma tem de tratar bem.

        Passou meses despercebido pela razao que o docstring desta classe ja
        conta: o CorreioFalso substitui o _token() inteiro, portanto nenhum
        teste chegava a esta linha.
        """
        graph = Graph.__new__(Graph)
        graph.app = type("MsalFalsa", (), {
            "acquire_token_for_client":
                lambda self, scopes: {"error_description": "credencial expirada"},
        })()
        with self.assertRaises(SystemExit) as capturado:
            graph._token()
        self.assertIn("credencial expirada", str(capturado.exception))


class ConformidadeDoComercio(unittest.TestCase):
    """O mesmo que o ConformidadeDoCorreio, para a outra metade.

    O correio tinha protocolo, dublê no pacote e este teste; o comércio não
    tinha nenhuma das três, e a Shopify era a única implementação sem nada
    a dizer o que um adaptador novo teria de fornecer.
    """

    def superficie(self) -> set[str]:
        return superficie_do_protocolo(Comercio)

    def test_o_protocolo_nao_tem_forma_nenhuma_de_escrever(self) -> None:
        """A app declara read_orders e mais nada. Cancelar, alterar e
        reembolsar escalam sempre para uma pessoa, e é a ausência da
        permissão que o garante -- um método de escrita aqui desfazia isso."""
        suspeitos = {
            n for n in self.superficie()
            if any(v in n for v in ("cancelar", "criar", "alterar", "atualizar",
                                    "reembolsar", "apagar", "cancel", "refund",
                                    "update", "create", "delete"))
        }
        self.assertEqual(suspeitos, set())

    def test_o_adaptador_real_cobre_o_protocolo(self) -> None:
        em_falta = self.superficie() - set(dir(Shopify))
        self.assertEqual(em_falta, set(), f"Shopify não implementa {sorted(em_falta)}")

    def test_o_falso_cobre_o_protocolo(self) -> None:
        em_falta = self.superficie() - set(dir(ShopifyFalsa))
        self.assertEqual(em_falta, set(),
                         f"ShopifyFalsa não implementa {sorted(em_falta)}")

    def test_o_dossie_de_identidade_nao_esta_no_protocolo(self) -> None:
        """A decisão de revelar ou não os dados vive em código genérico
        (resolver_encomenda), e não em cada adaptador. Um adaptador novo não
        se pode enganar nela porque não lhe toca."""
        self.assertNotIn("resolver_encomenda", self.superficie())
        self.assertNotIn("pode_revelar", self.superficie())
class CosturasConfirmadasNoArranque(unittest.TestCase):
    """Um nome mal escrito no .env não pode sobreviver a uma passagem.

    As fábricas recusam um nome que não conheçam, mas só eram chamadas
    quando havia trabalho: o comércio e o modelo depois do
    `if not mensagens: return 0`, e o correio depois do arranque de cursor
    vazio. Uma instalação com PLATAFORMA=shopfy passava dias a correr de dois
    em dois minutos, a sair com código 0 e a parecer saudável -- e falhava no
    primeiro email a sério, que é o pior momento para descobrir um erro de
    instalação.
    """

    def _cfg(self, **over):
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        return cfg(db=Path(pasta.name) / "t.db", **over)

    def test_os_nomes_de_hoje_passam(self) -> None:
        confirmar_costuras(self._cfg())  # não levanta

    def test_uma_plataforma_desconhecida_para_o_arranque(self) -> None:
        with self.assertRaises(SystemExit) as erro:
            confirmar_costuras(self._cfg(plataforma="shopfy"))
        self.assertIn("PLATAFORMA", str(erro.exception))
        self.assertIn("shopify", str(erro.exception))

    def test_um_fornecedor_de_ia_desconhecido_para_o_arranque(self) -> None:
        with self.assertRaises(SystemExit) as erro:
            confirmar_costuras(self._cfg(fornecedor_ia="antropic"))
        self.assertIn("FORNECEDOR_IA", str(erro.exception))
        self.assertIn("anthropic", str(erro.exception))

    def test_um_fornecedor_de_correio_desconhecido_para_o_arranque(self) -> None:
        with self.assertRaises(SystemExit) as erro:
            confirmar_costuras(self._cfg(fornecedor="gmial"))
        self.assertIn("FORNECEDOR", str(erro.exception))
        self.assertIn("outlook", str(erro.exception))

    def test_a_confirmacao_nao_abre_ligacao_nenhuma(self) -> None:
        """A condição que o torna aceitável no arranque: são três consultas a
        dicionários. Se um dia construir adaptadores, passa a fazer descoberta
        de tenant a cada dois minutos."""
        corpo = ast.parse(inspect.getsource(confirmar_costuras)).body[0]
        chamadas = {
            no.func.id if isinstance(no.func, ast.Name) else no.func.attr
            for no in ast.walk(corpo) if isinstance(no, ast.Call)
            and isinstance(no.func, (ast.Name, ast.Attribute))
        }
        for proibida in ("criar", "criar_correio", "criar_comercio", "criar_modelo",
                         "connect", "Client", "post", "get"):
            with self.subTest(chamada=proibida):
                self.assertNotIn(proibida, chamadas)

    def test_a_passagem_confirma_antes_de_tocar_na_base(self) -> None:
        """O que o defeito pedia: sem mensagens nenhumas -- sem sequer chegar
        ao Graph -- uma configuração errada tem de parar a passagem."""
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        base = Path(pasta.name) / "t.db"
        errada = cfg(db=base, plataforma="woocommerce")
        with patch.object(passagem, "carregar_config", lambda *a, **k: errada):
            with self.assertRaises(SystemExit) as erro:
                passagem.main([])
        self.assertIn("PLATAFORMA", str(erro.exception))
        # E parou antes de criar o que quer que seja.
        self.assertFalse(base.exists(), "a base foi criada antes de a config ser validada")

    def test_com_os_nomes_certos_a_passagem_segue(self) -> None:
        """A outra metade: a confirmação não pode passar a impedir o arranque
        normal. Cursor vazio dá o mesmo 0 de sempre, sem falar com o Graph."""
        # ignore_cleanup_errors: o main() não fecha a ligação (em produção o
        # processo acaba a seguir), e o Windows não apaga um .db aberto.
        pasta = TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(pasta.cleanup)
        boa = cfg(db=Path(pasta.name) / "t.db")
        with patch.object(passagem, "carregar_config", lambda *a, **k: boa):
            self.assertEqual(passagem.main([]), 0)


class LinkAdministrativo(unittest.TestCase):
    """O endereço do painel é da plataforma, e não do motor.

    O `link_admin(cfg, encomenda)` era uma função do módulo da Shopify,
    chamada pela raiz de composição. O resultado: uma plataforma nova
    resolvia a encomenda corretamente -- a resolução é código genérico e
    funciona -- e a seguir escrevia para o registo um endereço
    `admin.shopify.com` para uma encomenda que não vive na Shopify. Um link
    que abre a página errada, ou nada, no dossiê de um caso escalado.
    """

    class ComercioAlternativo:
        """Uma plataforma que não é a Shopify, com o formato de link dela.

        É o WooCommerce em espírito: o painel vive no próprio site da loja e
        o endereço não se parece nada com o da Shopify.
        """

        base = "https://loja.example/wp-json/wc/v3"

        def __init__(self, encomenda: dict | None = None) -> None:
            self._encomenda = encomenda

        def por_numero(self, numero):
            return [self._encomenda] if self._encomenda else []

        def por_email(self, email):
            return [self._encomenda] if self._encomenda else []

        def encomenda(self, numero, email_remetente):
            return self._encomenda

        def data_entrega(self, order_id, fulfillment_id):
            return None

        def _obter_token(self):
            return "sem-token"

        def link_admin(self, encomenda):
            ident = (encomenda or {}).get("id")
            return f"https://loja.example/wp-admin/post.php?post={ident}&action=edit" if ident else ""

    ENCOMENDA = {
        "id": 987, "name": "#1001", "email": "cliente@cliente.example",
        "created_at": "2026-09-01T10:00:00Z", "financial_status": "paid",
        "fulfillment_status": None, "total_price": "39.90", "currency": "EUR",
        "line_items": [{"title": "Camisola", "quantity": 1}],
    }

    def setUp(self) -> None:
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.con = abrir_db(Path(pasta.name) / "t.db")
        self.addCleanup(self.con.close)

    def _link_gravado(self, comercio) -> str:
        m = msg(corpo="Boa tarde, quero cancelar a encomenda #1001.")
        cliente = ClienteFalso({
            "acao": "escalar", "motivo": "pede cancelamento",
            "corpo": "Vamos verificar.", "categoria": "ACAO_SOBRE_ENCOMENDA",
        })
        processar(m, cfg(dry_run=True), GraphFalso(), comercio, self.con,
                  cliente, "prompt", BLOQUEADOS)
        return self.con.execute(
            "SELECT dossie_link FROM processados WHERE message_id = ?",
            (m["message_id"],)
        ).fetchone()[0]

    def test_o_motor_grava_o_link_da_plataforma_que_esta_a_correr(self) -> None:
        """O teste que o defeito pedia: com outra plataforma ligada, o link
        gravado é o dela e não há vestígio da Shopify."""
        link = self._link_gravado(self.ComercioAlternativo(self.ENCOMENDA))
        self.assertEqual(link, "https://loja.example/wp-admin/post.php?post=987&action=edit")
        self.assertNotIn("shopify", link.lower())

    def test_com_a_shopify_o_link_e_o_de_sempre(self) -> None:
        """A outra metade: quem corre a Shopify continua a receber
        exatamente o mesmo endereço de antes."""
        adaptador = criar_comercio(cfg(shopify_store="a-loja.myshopify.com"))
        self.assertEqual(adaptador.link_admin({"id": 555}),
                         "https://admin.shopify.com/store/a-loja/orders/555")

    def test_sem_encomenda_nao_ha_link(self) -> None:
        for comercio in (criar_comercio(cfg()), self.ComercioAlternativo(None),
                         ShopifyFalsa()):
            with self.subTest(comercio=type(comercio).__name__):
                self.assertEqual(comercio.link_admin(None), "")
                self.assertEqual(comercio.link_admin({}), "")

    def test_o_link_esta_no_contrato(self) -> None:
        """Se sair do protocolo, um adaptador novo deixa de ser obrigado a
        fornecê-lo e o motor volta a ter de o inventar."""
        self.assertIn("link_admin", superficie_do_protocolo(Comercio))

    def test_o_motor_nao_sabe_escrever_enderecos_de_plataforma(self) -> None:
        """A guarda. O motor não pode voltar a conhecer o formato de nenhuma
        plataforma -- é assim que este defeito volta."""
        for ficheiro in (Path("passagem.py"), Path("nucleo") / "prompt.py",
                         Path("nucleo") / "modelo.py"):
            texto = ficheiro.read_text(encoding="utf-8")
            with self.subTest(ficheiro=str(ficheiro)):
                self.assertNotIn("admin.shopify.com", texto)
                self.assertNotIn("wp-admin", texto)


class DublesComNome(unittest.TestCase):
    """Os três dublês entram pelas fábricas, como os adaptadores a sério.

    Estavam nos pacotes e fora dos dicionários: utilizáveis por um teste que
    os importasse pelo nome, e inúteis para pôr uma loja a correr. Uma loja de
    ensaio -- a que serve para provar que duas lojas não se misturam --
    precisa das três costuras servidas sem rede, sem credenciais e sem custo,
    e é isso que um nome no dicionário compra.

    O que isto **não** é: um segundo fornecedor. Nenhum destes prova que a
    abstração serve outra API a sério; isso só se prova com outra API. O que
    provam é que uma loja corre inteira sem nenhuma.
    """

    def _cfg(self, **over):
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        return cfg(db=Path(pasta.name) / "t.db", **over)

    def _de_ensaio(self, **over):
        return self._cfg(fornecedor="falso", plataforma="falsa",
                         fornecedor_ia="falso", **over)

    # ── as fábricas ──────────────────────────────────────────────────────
    def test_as_tres_fabricas_servem_o_duble_pelo_nome(self) -> None:
        c = self._de_ensaio()
        self.assertIsInstance(criar_correio(c), CorreioDeEnsaio)
        self.assertIsInstance(criar_comercio(c), ComercioDeEnsaio)
        self.assertIsInstance(criar_modelo(c), ModeloDeEnsaio)

    def test_os_adaptadores_a_serio_continuam_a_ser_a_omissao(self) -> None:
        """A entrada nova não pode mudar o que uma instalação sem nada
        declarado apanha."""
        self.assertEqual(Config.__dataclass_fields__["fornecedor"].default, "outlook")
        self.assertEqual(Config.__dataclass_fields__["plataforma"].default, "shopify")
        self.assertEqual(Config.__dataclass_fields__["fornecedor_ia"].default,
                         "anthropic")

    # ── o travão ─────────────────────────────────────────────────────────
    def test_os_nomes_de_ensaio_passam_em_simulacao(self) -> None:
        confirmar_costuras(self._de_ensaio(dry_run=True))  # não levanta

    def test_um_duble_fora_de_simulacao_para_o_arranque(self) -> None:
        """Um dublê não lê caixa nenhuma. Escolhido a sério, dava um
        assistente a correr de dois em dois minutos, a sair com código 0 e a
        parecer saudável sem responder a um único cliente -- a mesma falha
        silenciosa que esta função existe para apanhar."""
        for variavel, escolha in (("FORNECEDOR", {"fornecedor": "falso"}),
                                  ("PLATAFORMA", {"plataforma": "falsa"}),
                                  ("FORNECEDOR_IA", {"fornecedor_ia": "falso"})):
            with self.subTest(variavel=variavel):
                with self.assertRaises(SystemExit) as erro:
                    confirmar_costuras(self._cfg(dry_run=False, **escolha))
                self.assertIn(variavel, str(erro.exception))
                self.assertIn("DRY_RUN", str(erro.exception))

    def test_a_mensagem_nomeia_os_adaptadores_a_serio(self) -> None:
        """Quem instalou não quer saber que escolheu mal: quer saber o que
        podia ter escolhido."""
        with self.assertRaises(SystemExit) as erro:
            confirmar_costuras(self._cfg(dry_run=False, fornecedor="falso"))
        self.assertIn("outlook", str(erro.exception))

    def test_o_travao_e_no_arranque_e_nao_na_fabrica(self) -> None:
        """O criar_comercio e o criar_modelo só são chamados quando há
        trabalho. Se o travão vivesse lá, uma instalação mal configurada
        passava dias a parecer saudável -- que é o defeito, não a correção."""
        origem = Path("passagem.py").read_text(encoding="utf-8")
        self.assertIn("if escolhido in dubles and not cfg.dry_run:", origem)

    # ── o contrato do modelo ─────────────────────────────────────────────
    def test_o_duble_de_ia_cobre_o_protocolo(self) -> None:
        """Sobre uma instância, e não sobre a classe: o contrato Modelo pede
        um `modelo`, que é um atributo e não um método -- e um atributo só
        existe depois do __init__. É a mesma razão por que o adaptador da
        Anthropic o define lá."""
        em_falta = superficie_do_protocolo(Modelo) - set(dir(ModeloDeEnsaio()))
        self.assertEqual(em_falta, set(),
                         f"ModeloDeEnsaio não cumpre {sorted(em_falta)}")

    def test_o_duble_de_ia_escala_e_nao_escreve_prosa(self) -> None:
        """Um dublê nunca pode produzir texto que se pareça com uma resposta a
        um cliente. Escalar com o corpo vazio é o que o próprio sistema faz na
        dúvida, e é o único resultado que não se confunde com trabalho."""
        texto, _uso = ModeloDeEnsaio().responder(
            sistema="prompt", texto="olá", esquema=ESQUEMA_NUCLEO, max_tokens=64)
        decisao = json.loads(texto)
        self.assertEqual(decisao["acao"], "escalar")
        self.assertEqual(decisao["corpo"], "")
        self.assertIn("ensaio", decisao["motivo"])

    def test_os_contadores_do_duble_sao_disjuntos(self) -> None:
        """O contrato que impede a dupla contagem: a entrada não conta o que
        veio da cache. Um dublê que o quebrasse ensinava a aritmética errada a
        quem escrevesse o adaptador seguinte por imitação."""
        _t, uso = ModeloDeEnsaio().responder(
            sistema="s" * 300, texto="t" * 120, esquema=ESQUEMA_NUCLEO,
            max_tokens=64)
        self.assertEqual(uso["cache_leitura"], 100)
        self.assertEqual(uso["entrada"], 40)
        self.assertEqual(uso["cache_escrita"], 0)
        # Sem cache, o prefixo entra todo pela entrada e nada pela leitura.
        _t2, sem_cache = ModeloDeEnsaio().responder(
            sistema="s" * 300, texto="t" * 120, esquema=ESQUEMA_NUCLEO,
            max_tokens=64, cachear=False)
        self.assertEqual(sem_cache["entrada"], 140)
        self.assertEqual(sem_cache["cache_leitura"], 0)

    def test_o_duble_nao_inventa_latencia(self) -> None:
        """Zero, e não um número plausível: não houve chamada nenhuma, e uma
        latência falsa entrava nas medianas do metricas.py como tempo real."""
        _t, uso = ModeloDeEnsaio().responder(texto="x", max_tokens=8)
        self.assertEqual(uso["latencia_ms"], 0)

    def test_o_duble_de_ia_nao_tem_preco(self) -> None:
        """O custo de uma loja de ensaio tem de sair a zero por si -- e sai,
        porque o par (falso, modelo) não está na tabela de preços."""
        self.assertIsNone(precos_de("falso", "claude-sonnet-5"))
        self.assertEqual(
            custo_estimado("falso", "claude-sonnet-5",
                           {"entrada": 10_000, "saida": 5_000}), 0.0)

    # ── a caixa de ensaio é da loja ──────────────────────────────────────
    def test_sem_ficheiro_a_caixa_de_ensaio_esta_vazia(self) -> None:
        self.assertEqual(criar_correio(self._de_ensaio()).novas(""), [])

    def test_a_caixa_de_ensaio_vem_da_pasta_da_loja(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        raiz = Path(tmp.name) / "lojas" / "uma"
        (raiz / "fixtures").mkdir(parents=True)
        (raiz / "fixtures" / "caixa.json").write_text(
            json.dumps([{"assunto": "Onde está a encomenda?",
                         "corpo": "Bom dia, ainda não recebi nada."}]),
            encoding="utf-8")
        [mensagem] = criar_correio(self._de_ensaio(raiz=raiz)).novas("")
        self.assertEqual(mensagem["assunto"], "Onde está a encomenda?")
        # As chaves que a passagem lê, e que ninguém quer escrever à mão para
        # exercitar uma só.
        for chave in ("id", "message_id", "conversation_id", "de", "recebido"):
            self.assertIn(chave, mensagem)

    def test_duas_lojas_de_ensaio_nao_veem_a_mesma_caixa(self) -> None:
        """O ensaio do que a loja de prova vai provar: a caixa vem da pasta da
        loja, e não de uma constante partilhada."""
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        caixas = {}
        for nome, assunto in (("a", "Assunto da A"), ("b", "Assunto da B")):
            raiz = Path(tmp.name) / "lojas" / nome
            (raiz / "fixtures").mkdir(parents=True)
            (raiz / "fixtures" / "caixa.json").write_text(
                json.dumps([{"assunto": assunto}]), encoding="utf-8")
            caixas[nome] = criar_correio(self._de_ensaio(raiz=raiz)).novas("")
        self.assertEqual(caixas["a"][0]["assunto"], "Assunto da A")
        self.assertEqual(caixas["b"][0]["assunto"], "Assunto da B")


class EscolhaDoFornecedor(unittest.TestCase):
    """Trocar de fornecedor de correio é uma variável, não uma edição.

    O guia prometia "uma linha em passagem.main()" e havia sete sítios a
    fazer Graph(cfg) à mão: a costura estava desenhada e não estava ligada.
    Estes testes existem para a promessa e o código não voltarem a divergir
    em silêncio -- que é a única forma como isto se estraga.
    """

    def _config(self, **ambiente: str):
        base = dict(CREDENCIAIS_FALSAS, LOJA_DIR="lojas/exemplo")
        base.update(ambiente)
        with patch.dict(os.environ, base), patch.object(
            nucleo.config, "load_dotenv", lambda *a, **k: False
        ):
            return carregar_config(None)

    def test_a_omissao_e_o_outlook(self) -> None:
        """Uma instalação que não conheça a variável continua a funcionar."""
        self.assertEqual(self._config().fornecedor, "outlook")

    def test_o_nome_do_fornecedor_e_normalizado(self) -> None:
        self.assertEqual(self._config(FORNECEDOR=" Outlook ").fornecedor, "outlook")

    def test_o_registo_aponta_para_o_adaptador_real(self) -> None:
        """Sem instanciar: o construtor do Graph fala com o MSAL, e um
        teste não vai à rede para verificar um dicionário."""
        self.assertIs(FORNECEDORES["outlook"](), Graph)

    def test_um_fornecedor_desconhecido_para_a_instalacao(self) -> None:
        """E a mensagem diz quais existem: quem escreveu o nome errado
        está a instalar, e é isso que lhe falta ver nesse momento."""
        with self.assertRaises(SystemExit) as erro:
            criar_correio(self._config(FORNECEDOR="gmail"))
        self.assertIn("outlook", str(erro.exception))

    def test_fora_do_outlook_as_credenciais_do_graph_nao_sao_obrigatorias(self) -> None:
        """Enquanto foram incondicionais, uma instalação de outro
        fornecedor nem chegava a arrancar para dizer que lhe faltava o
        adaptador -- morria a pedir um GRAPH_TENANT_ID que não usa."""
        ambiente = {c: v for c, v in CREDENCIAIS_FALSAS.items()
                    if not c.startswith("GRAPH_")}
        ambiente.update(LOJA_DIR="lojas/exemplo", FORNECEDOR="gmail")
        with patch.dict(os.environ, ambiente, clear=True), patch.object(
            nucleo.config, "load_dotenv", lambda *a, **k: False
        ):
            cfg_sem_graph = carregar_config(None)
        # Não vazio: o valor dispensado é reconhecível, e aparece inteiro numa
        # mensagem de erro se alguém o usar por engano. Uma string vazia dava
        # um 401 sem explicação.
        self.assertEqual(cfg_sem_graph.tenant_id, nucleo.config.NAO_PEDIDO)
        self.assertEqual(cfg_sem_graph.fornecedor, "gmail")

    def test_a_seccao_outlook_antiga_continua_a_ser_lida(self) -> None:
        """A secção passou a chamar-se [correio]. As lojas instaladas com
        o nome antigo não têm de mudar nada -- e é isso que se testa."""
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        loja = Path(tmp.name) / "lojas" / "antiga"
        shutil.copytree(Path("lojas/exemplo"), loja)
        toml = loja / "loja.toml"
        toml.write_text(
            toml.read_text(encoding="utf-8").replace("[correio]", "[outlook]"),
            encoding="utf-8",
        )
        with patch.object(nucleo.config, "ESTADO", Path(tmp.name) / "estado"):
            lida = self._config(LOJA_DIR=str(loja))
        self.assertEqual(lida.cat_rascunho, "IA-Rascunhado")


class EscolhaDaPlataforma(unittest.TestCase):
    """O mesmo que o EscolhaDoFornecedor, do lado do comércio.

    O comercio/__init__.py estava vazio e havia quatro sítios a fazer
    Shopify(cfg) à mão -- a raiz de composição, o verificar, o reprocessar e
    o medir_deriva. O protocolo Comercio descrevia o que uma plataforma nova
    teria de fornecer, e a seguir obrigava a editar quatro ficheiros para a
    ligar. Era a assimetria entre as duas metades do sistema: o correio tinha
    fábrica, o comércio tinha intenção.
    """

    def _config(self, **ambiente: str):
        base = dict(CREDENCIAIS_FALSAS, LOJA_DIR="lojas/exemplo")
        base.update(ambiente)
        with patch.dict(os.environ, base), patch.object(
            nucleo.config, "load_dotenv", lambda *a, **k: False
        ):
            return carregar_config(None)

    def test_a_omissao_e_a_shopify(self) -> None:
        """Uma instalação que não conheça a variável continua a funcionar."""
        self.assertEqual(self._config().plataforma, "shopify")

    def test_o_nome_da_plataforma_e_normalizado(self) -> None:
        self.assertEqual(self._config(PLATAFORMA=" Shopify ").plataforma, "shopify")

    def test_o_registo_aponta_para_o_adaptador_real(self) -> None:
        self.assertIs(PLATAFORMAS["shopify"](), Shopify)

    def test_uma_plataforma_desconhecida_para_a_instalacao(self) -> None:
        with self.assertRaises(SystemExit) as erro:
            criar_comercio(self._config(PLATAFORMA="woocommerce"))
        self.assertIn("shopify", str(erro.exception))

    def test_a_fabrica_devolve_um_adaptador_que_cumpre_o_contrato(self) -> None:
        """O construtor da Shopify não fala com a rede -- guarda o domínio e
        as credenciais e mais nada -- por isso dá para o instanciar aqui."""
        adaptador = criar_comercio(self._config())
        for metodo in ("por_numero", "por_email", "encomenda", "data_entrega"):
            with self.subTest(metodo=metodo):
                self.assertTrue(callable(getattr(adaptador, metodo, None)))

    def test_fora_da_shopify_as_credenciais_dela_nao_sao_obrigatorias(self) -> None:
        """O espelho do que já valia para o Graph. O SEGREDOS_DA_SHOPIFY
        estava definido e não era usado por ninguém: a constante existia, a
        condição não -- e uma instalação de outra plataforma morria a pedir um
        SHOPIFY_CLIENT_SECRET de uma loja que não tem."""
        ambiente = {c: v for c, v in CREDENCIAIS_FALSAS.items()
                    if not c.startswith("SHOPIFY_")}
        ambiente.update(LOJA_DIR="lojas/exemplo", PLATAFORMA="woocommerce")
        with patch.dict(os.environ, ambiente, clear=True), patch.object(
            nucleo.config, "load_dotenv", lambda *a, **k: False
        ):
            sem_shopify = carregar_config(None)
        self.assertEqual(sem_shopify.shopify_client_secret, nucleo.config.NAO_PEDIDO)
        self.assertEqual(sem_shopify.plataforma, "woocommerce")

    def test_com_a_shopify_as_credenciais_dela_continuam_obrigatorias(self) -> None:
        """A dispensa é condicional, não é uma porta aberta: quem corre a
        Shopify tem de a configurar, e falhar no arranque é a única altura em
        que essa falha não custa nada."""
        ambiente = {c: v for c, v in CREDENCIAIS_FALSAS.items()
                    if not c.startswith("SHOPIFY_")}
        ambiente.update(LOJA_DIR="lojas/exemplo")
        with patch.dict(os.environ, ambiente, clear=True), patch.object(
            nucleo.config, "load_dotenv", lambda *a, **k: False
        ):
            with self.assertRaises(SystemExit) as erro:
                carregar_config(None)
        self.assertIn("SHOPIFY", str(erro.exception))

    def test_ninguem_instancia_um_adaptador_pelo_nome(self) -> None:
        """A guarda que mantém as duas costuras ligadas.

        Uma fábrica não serve de nada enquanto houver um sítio a fazer
        Graph(cfg) ou Shopify(cfg) -- foi assim que a do correio ficou
        desenhada e desligada durante meses. Isto lê a árvore de sintaxe de
        todos os módulos e conta as construções diretas, em vez de confiar em
        que ninguém se esqueça.

        Os módulos que definem os adaptadores e as fábricas que os escolhem
        estão fora, por definição: alguém tem de os construir.
        """
        raiz = Path(__file__).parent
        fora = {raiz / "correio" / "outlook.py", raiz / "correio" / "__init__.py",
                raiz / "comercio" / "shopify.py", raiz / "comercio" / "__init__.py"}
        adaptadores = {"Graph", "Shopify"}
        for ficheiro in sorted(raiz.glob("*.py")) + sorted(raiz.glob("*/*.py")):
            if ficheiro in fora or ".venv" in ficheiro.parts:
                continue
            arvore = ast.parse(ficheiro.read_text(encoding="utf-8"), str(ficheiro))
            for no in ast.walk(arvore):
                if not isinstance(no, ast.Call):
                    continue
                alvo = no.func
                nome = (alvo.id if isinstance(alvo, ast.Name)
                        else alvo.attr if isinstance(alvo, ast.Attribute) else "")
                with self.subTest(ficheiro=ficheiro.name, linha=no.lineno):
                    self.assertNotIn(
                        nome, adaptadores,
                        f"{ficheiro.name}:{no.lineno} constrói {nome} pelo nome "
                        "em vez de pedir à fábrica")


AGENT_TOKEN_DE_TESTE = "t" * 43
URL_AGENTE_DE_TESTE = "https://agente.exemplo.test"
SEGREDO_SHOPIFY_DE_TESTE = "segredo-que-nao-pode-aparecer"
TOKEN_SHOPIFY_DE_TESTE = "shpat_0123456789abcdef"


class CredencialShopifyNaConfig(unittest.TestCase):
    """Como a Shopify é autenticada (MRA-08): decidido uma vez, pelo que o env
    da loja tem. Com SHOPIFY_CLIENT_SECRET, client credentials; sem ele, o
    control plane (AGENT_TOKEN e AGENTE_URL); os dois juntos, ambíguo."""

    def _carregar(self, ambiente: dict[str, str],
                  sem_segredos: tuple[str, ...] = ()):
        base = {c: v for c, v in CREDENCIAIS_FALSAS.items()
                if not c.startswith("SHOPIFY_CLIENT_")}
        base.update(LOJA_DIR="lojas/exemplo")
        base.update(ambiente)
        with patch.dict(os.environ, base, clear=True), patch.object(
            nucleo.config, "load_dotenv", lambda *a, **k: False
        ):
            return carregar_config(None, sem_segredos, so_leitura=True)

    def _recusa(self, ambiente: dict[str, str]) -> str:
        with self.assertRaises(SystemExit) as erro:
            self._carregar(ambiente)
        return str(erro.exception)

    # --- Ambíguo: falha fechada, a regra nomeada e nenhum valor ------------

    def test_secret_e_agent_token_param_o_arranque(self) -> None:
        texto = self._recusa({"SHOPIFY_CLIENT_ID": "id-da-app",
                              "SHOPIFY_CLIENT_SECRET": SEGREDO_SHOPIFY_DE_TESTE,
                              "AGENT_TOKEN": AGENT_TOKEN_DE_TESTE})
        for nome in ("SHOPIFY_CLIENT_SECRET", "AGENT_TOKEN", "AGENTE_URL"):
            self.assertIn(nome, texto)
        self.assertIn("ambígua", texto)
        for valor in (SEGREDO_SHOPIFY_DE_TESTE, AGENT_TOKEN_DE_TESTE, "id-da-app"):
            self.assertNotIn(valor, texto)

    def test_secret_e_so_o_agente_url_tambem_param(self) -> None:
        texto = self._recusa({"SHOPIFY_CLIENT_ID": "id-da-app",
                              "SHOPIFY_CLIENT_SECRET": SEGREDO_SHOPIFY_DE_TESTE,
                              "AGENTE_URL": URL_AGENTE_DE_TESTE})
        for nome in ("SHOPIFY_CLIENT_SECRET", "AGENT_TOKEN", "AGENTE_URL"):
            self.assertIn(nome, texto)
        for valor in (SEGREDO_SHOPIFY_DE_TESTE, URL_AGENTE_DE_TESTE):
            self.assertNotIn(valor, texto)

    def test_os_tres_juntos_param(self) -> None:
        texto = self._recusa({"SHOPIFY_CLIENT_ID": "x",
                              "SHOPIFY_CLIENT_SECRET": SEGREDO_SHOPIFY_DE_TESTE,
                              "AGENT_TOKEN": AGENT_TOKEN_DE_TESTE,
                              "AGENTE_URL": URL_AGENTE_DE_TESTE})
        self.assertIn("ambígua", texto)
        for valor in (SEGREDO_SHOPIFY_DE_TESTE, AGENT_TOKEN_DE_TESTE, URL_AGENTE_DE_TESTE):
            self.assertNotIn(valor, texto)

    def test_o_ambiguo_so_conta_para_quem_precisa_da_credencial(self) -> None:
        """O sincronizador e as ferramentas que só leem a base dispensam o
        SHOPIFY_CLIENT_SECRET, e o env de uma loja a sério leva o AGENT_TOKEN:
        a regra não se aplica, e não parte nenhum deles."""
        ambiente = {"SHOPIFY_CLIENT_SECRET": SEGREDO_SHOPIFY_DE_TESTE,
                    "AGENT_TOKEN": AGENT_TOKEN_DE_TESTE,
                    "AGENTE_URL": URL_AGENTE_DE_TESTE}
        for nome, sem_segredos, extra in (
            ("SO_A_BASE", nucleo.config.SO_A_BASE, {}),
            ("outra plataforma", (), {"PLATAFORMA": "woocommerce"}),
        ):
            with self.subTest(nome):
                lida = self._carregar({**ambiente, **extra}, sem_segredos)
                self.assertEqual(lida.credencial_shopify,
                                 nucleo.config.CREDENCIAL_SHOPIFY_LOCAL)

    # --- Client credentials: a Tripat3s -------------------------------------

    def test_so_o_secret_e_o_modo_de_sempre(self) -> None:
        lida = self._carregar({"SHOPIFY_CLIENT_ID": "id-da-app",
                               "SHOPIFY_CLIENT_SECRET": SEGREDO_SHOPIFY_DE_TESTE})
        self.assertEqual(lida.credencial_shopify, nucleo.config.CREDENCIAL_SHOPIFY_LOCAL)
        self.assertEqual(lida.shopify_client_id, "id-da-app")
        self.assertEqual(lida.shopify_client_secret, SEGREDO_SHOPIFY_DE_TESTE)
        self.assertEqual((lida.agente_url, lida.agent_token), ("", ""))

    def test_nenhum_dos_dois_da_a_mensagem_de_sempre(self) -> None:
        self.assertEqual(self._recusa({}), "Falta SHOPIFY_CLIENT_ID no .env")
        self.assertEqual(self._recusa({"SHOPIFY_CLIENT_ID": "id-da-app"}),
                         "Falta SHOPIFY_CLIENT_SECRET no .env")

    def test_um_secret_so_de_espacos_e_como_se_nao_existisse(self) -> None:
        lida = self._carregar({"SHOPIFY_CLIENT_SECRET": "   ",
                               "AGENT_TOKEN": AGENT_TOKEN_DE_TESTE,
                               "AGENTE_URL": URL_AGENTE_DE_TESTE})
        self.assertEqual(lida.credencial_shopify,
                         nucleo.config.CREDENCIAL_SHOPIFY_AGENTE)

    # --- Control plane --------------------------------------------------------

    def test_agent_token_e_agente_url_validos_sem_secret_e_o_control_plane(self) -> None:
        lida = self._carregar({"AGENT_TOKEN": AGENT_TOKEN_DE_TESTE,
                               "AGENTE_URL": f" {URL_AGENTE_DE_TESTE}/ "})
        self.assertEqual(lida.credencial_shopify,
                         nucleo.config.CREDENCIAL_SHOPIFY_AGENTE)
        self.assertEqual(lida.shopify_client_id, nucleo.config.NAO_PEDIDO)
        self.assertEqual(lida.shopify_client_secret, nucleo.config.NAO_PEDIDO)
        self.assertEqual(lida.agente_url, URL_AGENTE_DE_TESTE)  # normalizada
        self.assertEqual(lida.agent_token, AGENT_TOKEN_DE_TESTE)

    def test_a_loja_continua_a_ser_obrigatoria_no_control_plane(self) -> None:
        ambiente = {c: v for c, v in CREDENCIAIS_FALSAS.items()
                    if not c.startswith("SHOPIFY_")}
        ambiente.update(LOJA_DIR="lojas/exemplo", AGENT_TOKEN=AGENT_TOKEN_DE_TESTE,
                        AGENTE_URL=URL_AGENTE_DE_TESTE)
        with patch.dict(os.environ, ambiente, clear=True), patch.object(
            nucleo.config, "load_dotenv", lambda *a, **k: False
        ):
            with self.assertRaises(SystemExit) as erro:
                carregar_config(None, so_leitura=True)
        self.assertEqual(str(erro.exception), "Falta SHOPIFY_STORE no .env")

    def test_so_um_dos_dois_nomeia_o_que_falta(self) -> None:
        texto = self._recusa({"AGENT_TOKEN": AGENT_TOKEN_DE_TESTE})
        self.assertIn("Falta AGENTE_URL", texto)
        self.assertNotIn(AGENT_TOKEN_DE_TESTE, texto)
        texto = self._recusa({"AGENTE_URL": URL_AGENTE_DE_TESTE})
        self.assertIn("Falta AGENT_TOKEN", texto)
        self.assertNotIn(URL_AGENTE_DE_TESTE, texto)

    def test_token_ou_url_fora_da_forma_param_sem_o_valor(self) -> None:
        texto = self._recusa({"AGENT_TOKEN": "curto-demais",
                              "AGENTE_URL": URL_AGENTE_DE_TESTE})
        self.assertIn("AGENT_TOKEN fora da forma", texto)
        self.assertNotIn("curto-demais", texto)
        for url in ("http://agente.exemplo.test", "https://u:p@agente.exemplo.test",
                    "https://agente.exemplo.test/caminho", "agente.exemplo.test"):
            with self.subTest(url):
                texto = self._recusa({"AGENT_TOKEN": AGENT_TOKEN_DE_TESTE,
                                      "AGENTE_URL": url})
                self.assertIn("AGENTE_URL fora da forma", texto)
                self.assertNotIn(url, texto)
                self.assertNotIn(AGENT_TOKEN_DE_TESTE, texto)

    def test_o_repr_da_config_nao_tem_o_agent_token(self) -> None:
        lida = self._carregar({"AGENT_TOKEN": AGENT_TOKEN_DE_TESTE,
                               "AGENTE_URL": URL_AGENTE_DE_TESTE})
        self.assertNotIn(AGENT_TOKEN_DE_TESTE, repr(lida))
        self.assertNotIn(AGENT_TOKEN_DE_TESTE, str(lida))

    def test_o_bearer_e_o_agent_token_do_env_file_da_loja(self) -> None:
        """Do ficheiro da loja que corre, e de mais nenhum sítio; e o ficheiro
        fica com os mesmos bytes."""
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ficheiro = Path(tmp.name) / "loja.env"
        ficheiro.write_text(
            "\n".join(f"{k}={v}" for k, v in {
                **{c: v for c, v in CREDENCIAIS_FALSAS.items()
                   if not c.startswith("SHOPIFY_CLIENT_")},
                "LOJA_DIR": "lojas/exemplo",
                "AGENT_TOKEN": AGENT_TOKEN_DE_TESTE,
                "AGENTE_URL": URL_AGENTE_DE_TESTE,
            }.items()) + "\n", encoding="utf-8")
        antes = ficheiro.read_bytes()
        nucleo.config._INJETADAS.clear()
        self.addCleanup(nucleo.config._INJETADAS.clear)
        with patch.dict(os.environ, {"ENV_FILE": str(ficheiro)}, clear=True):
            lida = carregar_config(None, so_leitura=True)
        self.assertEqual(lida.agent_token, AGENT_TOKEN_DE_TESTE)

        vistos: list[tuple[str, str | None]] = []

        def agente(request: httpx.Request) -> httpx.Response:
            vistos.append((str(request.url), request.headers.get("authorization")))
            return httpx.Response(200, json={})

        cliente_real = httpx.Client
        with patch.object(httpx, "Client", lambda **kw: cliente_real(
                transport=httpx.MockTransport(agente), **kw)):
            adaptador = criar_comercio(lida)
        with self.assertRaises(ErroCredencial):  # `{}`: sem credencial
            adaptador._obter_token()
        self.assertEqual(vistos, [(f"{URL_AGENTE_DE_TESTE}/v1/credenciais",
                                   f"Bearer {AGENT_TOKEN_DE_TESTE}")])
        self.assertEqual(ficheiro.read_bytes(), antes)


class CredencialShopifyNaPassagem(unittest.TestCase):
    """processar() com a Shopify real em modo control plane, sem rede: o
    plano de agente e a Shopify são hosts de um MockTransport, e qualquer
    outro host é um erro do teste."""

    _SEM_DECISAO = Processar._ESCALAR

    def setUp(self) -> None:
        patch("time.sleep").start()
        self.addCleanup(patch.stopall)

    def _cfg(self):
        return cfg(
            credencial_shopify=nucleo.config.CREDENCIAL_SHOPIFY_AGENTE,
            agente_url=URL_AGENTE_DE_TESTE, agent_token=AGENT_TOKEN_DE_TESTE,
            shopify_client_id=nucleo.config.NAO_PEDIDO,
            shopify_client_secret=nucleo.config.NAO_PEDIDO,
        )

    def _shopify_real(self, agente, shopify=None):
        def despachar(request: httpx.Request) -> httpx.Response:
            if request.url.host == "agente.exemplo.test":
                return agente(request)
            if request.url.host == "x.myshopify.com" and shopify is not None:
                return shopify(request)
            raise AssertionError(f"host inesperado: {request.url.host}")

        cliente_real = httpx.Client
        with patch.object(httpx, "Client", lambda **kw: cliente_real(
                transport=httpx.MockTransport(despachar), **kw)):
            return criar_comercio(self._cfg())

    def _correr(self, shopify):
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        con = abrir_db(Path(pasta.name) / "t.db")
        self.addCleanup(con.close)
        cliente = ClienteFalso(self._SEM_DECISAO)
        m = msg(corpo="Encomenda 21910, ainda não chegou.")
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            resultado = processar(m, self._cfg(), GraphFalso(), shopify, con,
                                  cliente, "prompt", BLOQUEADOS)
        linha = con.execute(
            "SELECT acao, motivo, categoria, corpo FROM processados "
            "WHERE message_id = ?", (m["message_id"],)).fetchone()
        return (resultado, cliente.pedidos[0]["texto"], linha, saida.getvalue(),
                "\n".join(con.iterdump()))

    def test_credencial_indisponivel_decide_como_uma_shopify_em_baixo(self) -> None:
        real = self._correr(self._shopify_real(
            lambda r: httpx.Response(503, text="CORPO-DO-CONTROL-PLANE")))
        falsa = self._correr(ShopifyFalsa(rebenta=True))
        self.assertEqual(real[0], falsa[0])   # o mesmo resultado
        self.assertEqual(real[1], falsa[1])   # o mesmo texto ao modelo
        self.assertEqual(real[2], falsa[2])   # a mesma linha registada
        self.assertIsNotNone(real[2])
        self.assertIn("erro-shopify", real[3])
        self.assertIn("credencial_indisponivel", real[3])
        for saida in (real[3], real[4]):
            self.assertNotIn(AGENT_TOKEN_DE_TESTE, saida)
            self.assertNotIn("CORPO-DO-CONTROL-PLANE", saida)

    def test_o_token_entregue_nao_chega_ao_log_nem_a_base(self) -> None:
        """A Shopify recusa o token e devolve-o no corpo: nada disso sobe."""
        real = self._correr(self._shopify_real(
            lambda r: httpx.Response(200, json={"shopify": {
                "access_token": TOKEN_SHOPIFY_DE_TESTE, "expires_at": None}}),
            lambda r: httpx.Response(
                401, text=f"Invalid {TOKEN_SHOPIFY_DE_TESTE} {AGENT_TOKEN_DE_TESTE}")))
        falsa = self._correr(ShopifyFalsa(rebenta=True))
        self.assertEqual(real[:3], falsa[:3])
        self.assertIn("erro-shopify", real[3])
        for saida in (real[1], real[3], real[4]):
            self.assertNotIn(TOKEN_SHOPIFY_DE_TESTE, saida)
            self.assertNotIn(AGENT_TOKEN_DE_TESTE, saida)


JSON_TRIVIAL = json.dumps({"ok": True})


class EscolhaDoModelo(unittest.TestCase):
    """A terceira costura, e a que estava desenhada há mais tempo sem
    contrato: o decidir() já recebia `cliente: object` por parâmetro, mas
    quem o construía escrevia o SDK à mão, e a forma da API vivia dentro do
    motor.

    É a condição de tudo o que a plataforma vai querer em IA -- vários
    fornecedores, chave por cliente, modelo por tarefa. Sem isto, cada uma
    dessas coisas mexia no caminho quente.
    """

    def _config(self, **ambiente: str):
        base = dict(CREDENCIAIS_FALSAS, LOJA_DIR="lojas/exemplo")
        base.update(ambiente)
        with patch.dict(os.environ, base), patch.object(
            nucleo.config, "load_dotenv", lambda *a, **k: False
        ):
            return carregar_config(None)

    def test_a_omissao_e_a_anthropic(self) -> None:
        self.assertEqual(self._config().fornecedor_ia, "anthropic")

    def test_o_nome_e_normalizado(self) -> None:
        self.assertEqual(self._config(FORNECEDOR_IA=" Anthropic ").fornecedor_ia,
                         "anthropic")

    def test_o_registo_aponta_para_o_adaptador_real(self) -> None:
        self.assertIs(FORNECEDORES_DE_IA["anthropic"](), Anthropic)

    def test_um_fornecedor_desconhecido_para_a_instalacao(self) -> None:
        with self.assertRaises(SystemExit) as erro:
            criar_modelo(self._config(FORNECEDOR_IA="openai"))
        self.assertIn("anthropic", str(erro.exception))

    def test_fora_da_anthropic_a_chave_dela_nao_e_obrigatoria(self) -> None:
        """O terceiro lado da mesma regra, e o que faltava.

        A ANTHROPIC_API_KEY era exigida sempre, mesmo com FORNECEDOR_IA a
        apontar para outro sítio: a arquitetura dizia-se agnóstica ao
        fornecedor e a configuração contradizia-a. Uma instalação de outro
        fornecedor nem chegava a arrancar para dizer que lhe faltava o
        adaptador -- morria a pedir uma chave que não usa.
        """
        ambiente = {c: v for c, v in CREDENCIAIS_FALSAS.items()
                    if not c.startswith("ANTHROPIC_")}
        ambiente.update(LOJA_DIR="lojas/exemplo", FORNECEDOR_IA="outro-qualquer")
        with patch.dict(os.environ, ambiente, clear=True), patch.object(
            nucleo.config, "load_dotenv", lambda *a, **k: False
        ):
            sem_anthropic = carregar_config(None)
        self.assertEqual(sem_anthropic.api_key, nucleo.config.NAO_PEDIDO)
        self.assertEqual(sem_anthropic.fornecedor_ia, "outro-qualquer")

    def test_com_a_anthropic_a_chave_dela_continua_obrigatoria(self) -> None:
        """A dispensa é condicional e não é uma porta aberta: quem corre com
        a omissão -- que é toda a gente hoje -- continua a parar no arranque
        se lhe faltar a chave."""
        ambiente = {c: v for c, v in CREDENCIAIS_FALSAS.items()
                    if not c.startswith("ANTHROPIC_")}
        ambiente.update(LOJA_DIR="lojas/exemplo")
        with patch.dict(os.environ, ambiente, clear=True), patch.object(
            nucleo.config, "load_dotenv", lambda *a, **k: False
        ):
            with self.assertRaises(SystemExit) as erro:
                carregar_config(None)
        self.assertIn("ANTHROPIC_API_KEY", str(erro.exception))

    def test_as_tres_dispensas_sao_independentes(self) -> None:
        """Dispensar uma não dispensa as outras -- senão um nome errado numa
        variável abria a porta às credenciais todas."""
        ambiente = dict(CREDENCIAIS_FALSAS, LOJA_DIR="lojas/exemplo",
                        FORNECEDOR_IA="outro-qualquer")
        del ambiente["GRAPH_TENANT_ID"]
        with patch.dict(os.environ, ambiente, clear=True), patch.object(
            nucleo.config, "load_dotenv", lambda *a, **k: False
        ):
            with self.assertRaises(SystemExit) as erro:
                carregar_config(None)
        self.assertIn("GRAPH_TENANT_ID", str(erro.exception))

    def test_nenhum_modulo_fora_do_ia_conhece_o_sdk(self) -> None:
        """A guarda da costura. Tudo o que é forma da API do fornecedor vive
        em ia/anthropic.py -- os blocos de sistema, o cache_control, os nomes
        dos campos de usage. Um import do SDK noutro sítio é a costura a
        abrir outra vez.
        """
        raiz = Path(__file__).parent
        for ficheiro in sorted(raiz.glob("*.py")) + sorted(raiz.glob("*/*.py")):
            if ficheiro.parent.name == "ia" or ficheiro.name == "test_assistente.py":
                continue
            if ".venv" in ficheiro.parts:
                continue
            arvore = ast.parse(ficheiro.read_text(encoding="utf-8"), str(ficheiro))
            for no in ast.walk(arvore):
                nomes: list[str] = []
                if isinstance(no, ast.Import):
                    nomes = [alias.name.split(".")[0] for alias in no.names]
                elif isinstance(no, ast.ImportFrom) and no.level == 0 and no.module:
                    nomes = [no.module.split(".")[0]]
                with self.subTest(ficheiro=ficheiro.name, linha=getattr(no, "lineno", 0)):
                    self.assertNotIn("anthropic", nomes,
                                     f"{ficheiro.name} importa o SDK diretamente")


class AdaptadorAnthropic(unittest.TestCase):
    """A forma do pedido, agora que ela vive num sítio só.

    Estes testes estavam no DecidirComImagens e no Processar, a olhar para o
    que o motor mandava para a API. Mudaram-se para cá com o código: o que o
    motor entrega é conteúdo, e traduzi-lo para blocos do fornecedor é o
    trabalho do adaptador.
    """

    class SdkFalso:
        def __init__(self, uso: object = None) -> None:
            self.pedidos: list[dict] = []
            self._uso = uso
            self.messages = self

        def create(self, **kwargs: object) -> object:
            self.pedidos.append(kwargs)
            bloco = type("Bloco", (), {"type": "text", "text": JSON_TRIVIAL})()
            return type("Resposta", (), {"content": [bloco], "usage": self._uso})()

    def _adaptador(self, uso: object = None):
        adaptador = Anthropic.__new__(Anthropic)
        adaptador.modelo = "claude-sonnet-5"
        adaptador.cliente = self.SdkFalso(uso)
        return adaptador

    def test_o_prefixo_de_sistema_vai_marcado_para_cache_de_uma_hora(self) -> None:
        """O TTL de 1h é a decisão de custo mais rentável do projeto: com 5
        minutos, 75% das chamadas reescreviam as ~29K tokens do prefixo."""
        adaptador = self._adaptador()
        adaptador.responder(sistema="base", texto="oi", esquema={"type": "object"},
                            max_tokens=10)
        sistema = adaptador.cliente.pedidos[0]["system"][0]
        self.assertEqual(sistema["cache_control"], {"type": "ephemeral", "ttl": "1h"})

    def test_sem_cache_o_bloco_vai_sem_marca(self) -> None:
        """Uma instrução curta que corre uma vez por corrida não tem segunda
        leitura para a cache pagar."""
        adaptador = self._adaptador()
        adaptador.responder(sistema="instrucao", texto="oi", max_tokens=10,
                            cachear=False)
        self.assertNotIn("cache_control", adaptador.cliente.pedidos[0]["system"][0])

    def test_sem_sistema_nao_vai_bloco_nenhum(self) -> None:
        adaptador = self._adaptador()
        adaptador.responder(texto="ok", max_tokens=1)
        self.assertNotIn("system", adaptador.cliente.pedidos[0])
        self.assertNotIn("output_config", adaptador.cliente.pedidos[0])

    def test_sem_imagens_o_conteudo_e_uma_string(self) -> None:
        adaptador = self._adaptador()
        adaptador.responder(texto="oi", max_tokens=10)
        conteudo = adaptador.cliente.pedidos[0]["messages"][0]["content"]
        self.assertIsInstance(conteudo, str)

    def test_com_imagens_o_conteudo_ganha_um_bloco_por_imagem(self) -> None:
        adaptador = self._adaptador()
        adaptador.responder(texto="oi", max_tokens=10, imagens=(
            {"media_type": "image/png", "data": "dadosbase64"},
        ))
        conteudo = adaptador.cliente.pedidos[0]["messages"][0]["content"]
        self.assertEqual(conteudo[0]["type"], "text")
        self.assertEqual(conteudo[1], {
            "type": "image",
            "source": {"type": "base64", "media_type": "image/png", "data": "dadosbase64"},
        })

    def test_o_uso_sai_com_as_palavras_do_projeto(self) -> None:
        """Traduzir aqui é o que impede o resto do sistema de ganhar
        cache_creation_input_tokens no vocabulário."""
        uso_sdk = type("Uso", (), {
            "input_tokens": 500, "output_tokens": 300,
            "cache_creation_input_tokens": 0, "cache_read_input_tokens": 29_000,
        })()
        _texto, uso = self._adaptador(uso_sdk).responder(texto="oi", max_tokens=10)
        self.assertEqual(uso["entrada"], 500)
        self.assertEqual(uso["saida"], 300)
        self.assertEqual(uso["cache_leitura"], 29_000)
        self.assertIn("latencia_ms", uso)

    def test_uma_resposta_sem_usage_conta_zeros_e_nao_rebenta(self) -> None:
        """Os dublês dos testes não constroem um objeto usage, e a API
        também não o traz sempre."""
        _texto, uso = self._adaptador().responder(texto="oi", max_tokens=10)
        self.assertEqual(uso["entrada"], 0)

    def test_o_timeout_so_vai_quando_e_pedido(self) -> None:
        """A análise da base inteira demora mais do que responder a um email,
        e é a única chamada que o pede."""
        adaptador = self._adaptador()
        adaptador.responder(texto="oi", max_tokens=10)
        self.assertNotIn("timeout", adaptador.cliente.pedidos[0])
        adaptador.responder(texto="oi", max_tokens=10, timeout=120.0)
        self.assertEqual(adaptador.cliente.pedidos[1]["timeout"], 120.0)


class TabelaDeCampos(unittest.TestCase):
    """A tabela de campos é a fonte de cinco artefactos ao mesmo tempo.

    Um engano numa chave não parte nada de imediato: tira uma pergunta do
    formulário do cliente e uma regra da base de conhecimento, e as duas
    coisas só se descobrem quando o assistente não sabe responder. Estes
    testes existem para o engano falhar aqui.
    """

    def test_as_chaves_nao_se_repetem(self) -> None:
        chaves = [c.chave for c in campos_admissao.CAMPOS]
        repetidas = sorted({k for k in chaves if chaves.count(k) > 1})
        self.assertEqual(repetidas, [], f"chaves repetidas: {repetidas}")

    def test_toda_a_condicao_aponta_para_um_campo_que_existe(self) -> None:
        """Uma condição para um campo inexistente nunca fica ativa, e a
        pergunta desaparece do formulário sem ninguém dar por isso."""
        for c in campos_admissao.CAMPOS:
            if c.condicao is not None:
                with self.subTest(campo=c.chave):
                    self.assertIn(c.condicao.campo, campos_admissao.POR_CHAVE)

    def test_todo_o_campo_tem_pergunta_tipo_fase_e_destino(self) -> None:
        for c in campos_admissao.CAMPOS:
            with self.subTest(campo=c.chave):
                self.assertIn(c.tipo, campos_admissao.TIPOS)
                self.assertIn(c.fase, campos_admissao.FASES)
                self.assertIn(c.insercao, campos_admissao.INSERCOES)
                self.assertTrue(c.destino, "um campo sem destino é uma pergunta para nada")
                self.assertTrue(
                    any(c.destino.startswith(d) for d in campos_admissao.DESTINOS),
                    f"destino desconhecido: {c.destino}",
                )
                if c.apresentado:
                    self.assertTrue(c.pergunta.strip(), "campo apresentado sem pergunta")

    def test_o_campo_derivado_nao_e_perguntado_nem_obrigatorio(self) -> None:
        for c in campos_admissao.CAMPOS:
            if c.derivado:
                with self.subTest(campo=c.chave):
                    self.assertEqual(c.pergunta, "")
                    self.assertFalse(c.obrigatorio)
                    self.assertIsNone(c.condicao)

    def test_so_um_tipo_fechado_entra_a_meio_de_uma_frase(self) -> None:
        """Português tem concordância: "devolvido " + resposta_livre parte à
        primeira resposta com um complemento longo. Texto livre só pode sair
        como linha completa."""
        for c in campos_admissao.CAMPOS:
            if c.insercao == "frase":
                with self.subTest(campo=c.chave):
                    self.assertIn(c.tipo, campos_admissao.TIPOS_FECHADOS)

    def test_os_tipos_de_escolha_trazem_as_escolhas(self) -> None:
        for c in campos_admissao.CAMPOS:
            with self.subTest(campo=c.chave):
                if c.tipo in ("escolha", "escala"):
                    self.assertTrue(c.escolhas, "escolha sem opções")
                if c.tipo == "sim_nao":
                    self.assertEqual(c.escolhas, campos_admissao.SIM_NAO)

    def test_nenhuma_pergunta_traz_chavetas(self) -> None:
        """As perguntas atravessam moldes e formulários; uma chaveta solta
        vira placeholder onde ninguém a espera."""
        for c in campos_admissao.CAMPOS:
            with self.subTest(campo=c.chave):
                self.assertNotIn("{", c.pergunta)
                self.assertNotIn("}", c.pergunta)

    def test_o_conjunto_bloqueante_existe_todo(self) -> None:
        """Sem estes campos não se escreve o loja.toml, e sem loja.toml a
        pasta não é vista pelos testes de loja. Uma chave errada aqui deixava
        passar uma loja incompleta para produção."""
        for chave in campos_admissao.BLOQUEANTES:
            with self.subTest(campo=chave):
                self.assertIn(chave, campos_admissao.POR_CHAVE)

    def test_a_loja_tipo_so_usa_campos_que_existem(self) -> None:
        for chave in campos_admissao.LOJA_TIPO:
            with self.subTest(campo=chave):
                self.assertIn(chave, campos_admissao.POR_CHAVE)

    def test_a_segunda_volta_nunca_e_obrigatoria(self) -> None:
        """Se um campo de complemento fosse obrigatório, a primeira volta
        ficava bloqueada à espera de uma pergunta que não é feita nela."""
        for c in campos_admissao.da_fase("complemento"):
            with self.subTest(campo=c.chave):
                self.assertFalse(c.obrigatorio)

    def test_nada_de_pessoal_vai_para_a_ficha_publica(self) -> None:
        """A ficha pública é a única parte versionada em git. Leva factos de
        política; nomes, emails e casos de clientes nunca."""
        privados = ("neg.responsavel", "neg.email_responsavel", "esc.quem_recebe")
        for chave in privados:
            with self.subTest(campo=chave):
                self.assertFalse(campos_admissao.POR_CHAVE[chave].publico)
        for c in campos_admissao.CAMPOS:
            if c.seccao == "Exemplos":
                with self.subTest(campo=c.chave):
                    self.assertFalse(c.publico, "exemplos de clientes não são públicos")

    def test_a_contagem_sai_da_tabela(self) -> None:
        """Nenhum documento escreve estes números à mão -- é a razão de a
        contagem existir como função."""
        n = campos_admissao.contagem()
        self.assertEqual(n["campos"], len(campos_admissao.CAMPOS))
        self.assertEqual(
            n["perguntas"] + n["derivados"], n["campos"],
            "todo o campo ou é perguntado ou é derivado",
        )
        vistos = campos_admissao.contagem(campos_admissao.LOJA_TIPO)["apresentados"]
        self.assertLess(vistos, n["perguntas"],
                        "as portas têm de fechar alguma coisa numa loja-tipo")


class FormularioEMapa(unittest.TestCase):
    """O formulário do cliente e o validador têm de ser a mesma coisa.

    No processo antigo eram dois documentos: um `politicas.md.template` que o
    cliente preenchia e a base que alguém escrevia à mão a partir dele. Bastou
    um mês para o primeiro deixar de descrever o segundo -- e o `politicas.md`
    que ele mandava criar nunca chegou sequer a existir. Estes testes existem
    para os artefactos não poderem voltar a divergir: são todos impressões da
    mesma tabela.
    """

    def _perguntas_soltas(self, fase: str) -> list:
        return [c for c in campos_admissao.da_fase(fase)
                if c.apresentado and not c.bloco]

    def test_a_primeira_volta_tem_uma_pergunta_por_campo(self) -> None:
        texto = formulario_admissao.primeira_volta("Loja Nova")
        marcador = chr(10) + "Resposta:"
        self.assertEqual(texto.count(marcador),
                         len(self._perguntas_soltas("ficha")))

    def test_os_campos_em_bloco_saem_em_grelha_e_uma_so_vez(self) -> None:
        """Um bloco tem membros que não são seguidos na tabela: os portes de
        troca ficam depois da porta que pergunta se a loja aceita trocas. Já
        saiu o mesmo título duas vezes por causa disso."""
        texto = formulario_admissao.primeira_volta()
        blocos = {c.bloco for c in campos_admissao.da_fase("ficha") if c.bloco}
        for bloco in blocos:
            with self.subTest(bloco=bloco):
                self.assertEqual(texto.count(f"### {bloco}"), 1)

    def test_a_qualificacao_nao_traz_perguntas_da_ficha(self) -> None:
        """São documentos com públicos diferentes: um é de antes do preço."""
        texto = formulario_admissao.qualificacao()
        for campo in campos_admissao.da_fase("ficha"):
            if campo.pergunta:
                with self.subTest(campo=campo.chave):
                    self.assertNotIn(campo.pergunta, texto)

    def test_a_qualificacao_anuncia_o_numero_de_perguntas_que_traz(self) -> None:
        """O cliente conta as perguntas da pagina; o numero tem de bater certo.

        Sao duas contagens verdadeiras ao mesmo tempo. Estao catorze perguntas
        na pagina, e quem usa Microsoft 365 -- o caminho suportado -- salta as
        quatro de Gmail e responde a dez. O titulo dizia "dez": certo para a
        loja-tipo, errado para quem tem as catorze a frente. A faixa e o unico
        numero que nao mente a nenhum dos dois, e sai da tabela como tudo o
        resto nesta cadeia.
        """
        texto = formulario_admissao.qualificacao()
        campos = self._perguntas_soltas("qualificacao")
        marcador = chr(10) + "Resposta:"
        self.assertEqual(texto.count(marcador), len(campos))
        minimo = len([c for c in campos if not c.condicao])
        self.assertLess(minimo, len(campos), "sem condicionais nao ha faixa")
        self.assertIn(f"{minimo} a {len(campos)} perguntas", texto.splitlines()[0])

    def test_o_contrato_nao_traz_nenhum_campo_da_ficha(self) -> None:
        """A ficha e pos-venda e o contrato e publico.

        A ficha tem contactos, nomes de pessoas e material operacional. O
        contrato vai para dentro do website, num ficheiro estatico que
        qualquer pessoa que abra a pagina pode descarregar. A fronteira e a
        mesma que o test_a_qualificacao_nao_traz_perguntas_da_ficha defende do
        lado do Markdown; aqui defende-se do lado dos dados.
        """
        contrato = formulario_admissao.contrato_qualificacao()
        chaves = {c["chave"] for c in contrato["campos"]}
        for campo in campos_admissao.CAMPOS:
            if campo.fase != "qualificacao":
                with self.subTest(campo=campo.chave):
                    self.assertNotIn(campo.chave, chaves)

    def test_toda_a_condicao_do_contrato_aponta_para_dentro_dele(self) -> None:
        """Um ramo que o consumidor nao consegue avaliar e pior que nenhum.

        As perguntas condicionais da qualificacao dependem umas das outras --
        o ramo do Gmail sao tres. Se uma condicao apontasse para um campo da
        ficha, que nao e exportado, o website recebia uma pergunta que nunca
        conseguia decidir se devia mostrar, e ou mostrava sempre ou nunca.
        """
        contrato = formulario_admissao.contrato_qualificacao()
        chaves = {c["chave"] for c in contrato["campos"]}
        for campo in contrato["campos"]:
            condicao = campo["condicao"]
            if condicao:
                with self.subTest(campo=campo["chave"]):
                    self.assertIn(condicao["campo"], chaves)

    def test_o_contrato_commitado_e_o_que_o_gerador_produz_hoje(self) -> None:
        """A rede que impede o website de ficar calado com a versao antiga.

        O contrato atravessa uma fronteira de linguagem: o campos.py muda de
        um lado e o ficheiro do outro lado nao muda sozinho. Sem este teste, a
        divergencia so aparecia quando um cliente respondesse a uma pergunta
        que ja nao existe -- ou nao respondesse a uma que passou a existir.

        Salta quando o website nao esta presente, e e deliberado: o site pode
        vir a viver em repositorio proprio, e nesse dia este teste deixa de ter
        o que verificar deste lado. E por isso que o contrato leva um numero de
        versao -- e ele que fica a proteger a fronteira quando esta rede sair.

        A pasta e o ficheiro sao verificados em separado, e a distincao e o
        ponto todo. Sem website/ nao ha nada que verificar deste lado. Mas um
        website/ presente sem contrato nao e o cenario da separacao: e um
        contrato apagado, que e exatamente quando a rede tem de disparar.
        Olhar so para o ficheiro fazia os dois colapsar no mesmo skip, e o
        segundo passava despercebido sem nunca dar sinal.
        """
        site = Path(__file__).parent / "website"
        if not site.is_dir():
            self.skipTest("website/ nao esta neste repositorio")
        alvo = site / "content" / "qualificacao.json"
        self.assertTrue(
            alvo.is_file(),
            "website/ existe mas o contrato nao: "
            "corra python criar_loja.py --contrato",
        )
        self.assertEqual(
            alvo.read_bytes().decode("utf-8"),
            formulario_admissao.contrato_qualificacao_json(),
            "contrato desatualizado: corra python criar_loja.py --contrato",
        )

    def test_a_segunda_volta_so_traz_o_que_foi_pedido(self) -> None:
        pedidos = ["envio.prazo_continente", "dev.prazo_dias"]
        texto = formulario_admissao.seguimento(pedidos, "Loja Nova")
        for chave in pedidos:
            with self.subTest(campo=chave):
                self.assertIn(campos_admissao.POR_CHAVE[chave].pergunta, texto)
        self.assertNotIn(campos_admissao.POR_CHAVE["gar.cobre"].pergunta, texto)

    def test_a_redacao_e_identica_nas_duas_voltas(self) -> None:
        """Quando o cliente diz «eu já respondi a isso», a pergunta tem de
        estar escrita com as mesmas palavras -- senão parece outra."""
        chave = "envio.prazo_continente"
        pergunta = campos_admissao.POR_CHAVE[chave].pergunta
        self.assertIn(pergunta, formulario_admissao.primeira_volta())
        self.assertIn(pergunta, formulario_admissao.seguimento([chave]))

    def test_a_segunda_volta_ecoa_a_resposta_e_a_contradicao(self) -> None:
        texto = formulario_admissao.seguimento(
            ["dev.prazo_dias"],
            respostas={"dev.prazo_dias": "30 dias"},
            notas={"dev.prazo_dias": "O site diz 14 dias."},
        )
        self.assertIn("Respondeu: «30 dias»", texto)
        self.assertIn("O site diz 14 dias.", texto)

    def test_o_mapa_tem_uma_linha_por_campo(self) -> None:
        """É a folha para montar o mesmo formulário noutra ferramenta. Um
        campo que falte aqui é uma pergunta que o Tally não faz e o validador
        continua a exigir."""
        texto = formulario_admissao.mapa()
        for campo in campos_admissao.CAMPOS:
            with self.subTest(campo=campo.chave):
                self.assertIn(f"| `{campo.chave}` |", texto)

    def test_o_cabecalho_do_mapa_bate_com_a_tabela(self) -> None:
        """A contagem não pode divergir da realidade porque é lida dela."""
        n = campos_admissao.contagem()
        self.assertIn(f"**{n['campos']} campos**", formulario_admissao.mapa())

    def test_a_condicao_aparece_ao_cliente_e_ao_construtor(self) -> None:
        campo = campos_admissao.POR_CHAVE["envio.prazo_ilhas"]
        self.assertIn(campo.condicao.texto(), formulario_admissao.primeira_volta())
        self.assertIn(campo.condicao.para_tally(), formulario_admissao.mapa())

    def test_o_formulario_diz_as_tres_saidas(self) -> None:
        """Sem elas, uma pergunta a que o cliente não sabe responder trava o
        formulário todo -- e um formulário travado volta vazio."""
        texto = formulario_admissao.primeira_volta()
        for saida in ("não sei", "não se aplica", "está nesta página"):
            with self.subTest(saida=saida):
                self.assertIn(saida, texto)


# ─────────────────────────────────────────────────────────────────────────────
# Admissão de uma loja
# ─────────────────────────────────────────────────────────────────────────────

FICHA_OURO = Path("admissao/ficha-exemplo.json")


def ficha_ouro():
    """A ficha de referência, completa e confirmada. Vive fora de lojas/ para
    não ser apanhada pelos testes que percorrem as lojas a sério."""
    return ficha_admissao.de_ficheiro(FICHA_OURO)


class MoldesDeProsa(unittest.TestCase):
    """Toda a frase que este sistema pode escrever numa base de conhecimento
    está no ficheiro dos moldes. Se um marcador apontar para um campo que não
    existe, a linha desaparece em silêncio -- e a regra que ela dizia deixa de
    estar na base sem ninguém dar por isso."""

    def _itens(self):
        for seccao in moldes_admissao.CONHECIMENTO:
            for item in seccao.linhas:
                yield seccao.titulo, item
        for item in moldes_admissao.VOZ:
            yield "voz", item

    def test_todo_o_marcador_aponta_para_um_campo_que_existe(self) -> None:
        for titulo, item in self._itens():
            texto = getattr(item, "texto", "")
            for chave in moldes_admissao._MARCADOR.findall(texto):
                with self.subTest(seccao=titulo, campo=chave):
                    self.assertIn(chave, campos_admissao.POR_CHAVE)

    def test_todo_o_campo_de_lista_ou_livre_existe(self) -> None:
        for titulo, item in self._itens():
            chave = getattr(item, "chave", "")
            if chave:
                with self.subTest(seccao=titulo, campo=chave):
                    self.assertIn(chave, campos_admissao.POR_CHAVE)

    def test_toda_a_condicao_de_molde_aponta_para_um_campo(self) -> None:
        for titulo, item in self._itens():
            quando = getattr(item, "quando", None)
            if quando is not None:
                with self.subTest(seccao=titulo):
                    self.assertIn(quando.campo, campos_admissao.POR_CHAVE)

    def test_duas_linhas_do_mesmo_grupo_nunca_saem_juntas(self) -> None:
        """Os portes por motivo saem como par, com as duas situações na mesma
        frase. Em bullets separados, cada um lido fora de contexto contradiz o
        outro -- foi a lição do primeiro cliente."""
        f = ficha_ouro()
        for titulo, itens in moldes_admissao.render(moldes_admissao.CONHECIMENTO, f):
            grupos = [getattr(i, "grupo", "") for _, i in self._itens()]
            self.assertEqual(len(itens), len(set(itens)), f"linhas repetidas em {titulo}")

    def test_so_a_linha_do_prazo_de_devolucao_fala_em_prazo_de_n_dias(self) -> None:
        """O ConfiguracaoDaLoja reprova a base que tenha dois «prazo de N dias»
        diferentes. Um molde que introduza o segundo deixa a suite vermelha para
        quem fizer o próximo pull, e não para quem o escreveu."""
        textos = [getattr(i, "texto", "") for _, i in self._itens()]
        padrao = re.compile(r"prazo de (@@[a-z_.]+@@|\d+) dias")
        com_prazo = [t for t in textos if padrao.search(t)]
        self.assertEqual(len(com_prazo), 1, f"moldes com «prazo de N dias»: {com_prazo}")
        self.assertIn("@@dev.prazo_dias@@", com_prazo[0])

    def test_a_voz_nao_escreve_a_saudacao(self) -> None:
        """A saudação vive no loja.toml e entra em cada pedido pelo modelo.
        Escrita também na voz, eram duas fontes para o mesmo valor -- e a loja
        acabava a dizer «Olá» num sítio e «Bom dia» no outro."""
        texto = moldes_admissao.voz(ficha_ouro())
        self.assertNotIn("Olá", texto)


class ValidacaoDaFicha(unittest.TestCase):
    """Os seis resultados da validação, e a diferença entre eles.

    O que esta classe protege é sobretudo uma distinção: «não respondeu» e «não
    se aplica» não são a mesma coisa. Perguntar a uma loja que não envia para
    as ilhas qual é o prazo das ilhas é como se perde a segunda volta."""

    def test_a_ficha_de_referencia_esta_pronta(self) -> None:
        estagio, motivos = validacao_admissao.prontidao(ficha_ouro())
        self.assertEqual(estagio, "pronto_dry_run", motivos)

    def test_um_obrigatorio_por_responder_e_lacuna_e_nao_erro(self) -> None:
        f = ficha_admissao.Ficha(loja="vazia")
        resultados = validacao_admissao.avaliar(f)
        self.assertEqual(resultados["dev.aceita"].estado, "em_falta")

    def test_um_opcional_por_responder_nao_bloqueia(self) -> None:
        f = ficha_admissao.Ficha(loja="vazia")
        resultado = validacao_admissao.avaliar(f)["cont.morada"]
        self.assertEqual(resultado.estado, "opcional_em_falta")
        self.assertNotIn(resultado.estado, validacao_admissao.BLOQUEIA)

    def test_uma_condicao_inativa_da_nao_aplicavel_e_nunca_em_falta(self) -> None:
        f = ficha_admissao.Ficha(loja="continental")
        f.responder("envio.ilhas", "nao", estado="confirmado", por="Ana", em="2026-09-08")
        self.assertEqual(
            validacao_admissao.avaliar(f)["envio.prazo_ilhas"].estado, "nao_aplicavel")

    def test_responder_com_a_porta_fechada_e_contradicao(self) -> None:
        f = ficha_admissao.Ficha(loja="incoerente")
        f.responder("envio.ilhas", "nao", estado="confirmado", por="Ana", em="2026-09-08")
        f.responder("envio.prazo_ilhas", "5 dias", estado="confirmado",
                    por="Ana", em="2026-09-08")
        self.assertEqual(
            validacao_admissao.avaliar(f)["envio.prazo_ilhas"].estado, "contradicao")

    def test_uma_resposta_vazia_nao_e_resposta(self) -> None:
        f = ficha_admissao.Ficha(loja="vazia")
        f.responder("cont.horario", "   ", estado="indicado")
        self.assertEqual(validacao_admissao.avaliar(f)["cont.horario"].estado, "invalido")

    def test_confirmado_sem_quem_e_quando_e_invalido(self) -> None:
        """A proveniência é estrutural, não opcional: sem nome e data,
        «confirmado» é só uma palavra."""
        f = ficha_admissao.Ficha(loja="sem-proveniencia")
        f.responder("cont.horario", "das 9h às 18h", estado="confirmado")
        self.assertEqual(validacao_admissao.avaliar(f)["cont.horario"].estado, "invalido")

    def test_a_proveniencia_por_omissao_chega(self) -> None:
        f = ficha_admissao.Ficha(loja="com-omissao",
                                 origem_padrao={"por": "Ana", "em": "2026-09-08"})
        f.responder("cont.horario", "das 9h às 18h", estado="confirmado")
        self.assertEqual(validacao_admissao.avaliar(f)["cont.horario"].estado, "ok")

    def test_um_numero_escrito_por_extenso_e_invalido(self) -> None:
        f = ficha_admissao.Ficha(loja="x", origem_padrao={"por": "A", "em": "2026-09-08"})
        f.responder("dev.aceita", "sim", estado="confirmado")
        f.responder("dev.prazo_dias", "trinta", estado="confirmado")
        self.assertEqual(validacao_admissao.avaliar(f)["dev.prazo_dias"].estado, "invalido")

    def test_uma_chaveta_numa_resposta_e_invalida(self) -> None:
        """Os fragmentos gerados passam por um str.format(); uma chaveta solta
        levanta KeyError e mata a passagem inteira, não um email."""
        f = ficha_admissao.Ficha(loja="x", origem_padrao={"por": "A", "em": "2026-09-08"})
        f.responder("cont.horario", "das {9} às 18h", estado="confirmado")
        self.assertEqual(validacao_admissao.avaliar(f)["cont.horario"].estado, "invalido")

    def test_um_campo_fora_de_validade_nao_vale(self) -> None:
        """Nada usa isto ainda. Está escrito e testado agora para o ciclo
        pós-go-live não obrigar a mexer no contrato de dados."""
        f = ficha_admissao.Ficha(loja="x", origem_padrao={"por": "A", "em": "2026-09-08"})
        f.responder("cont.horario", "das 9h às 18h", estado="confirmado",
                    valido_ate="2020-01-01")
        self.assertIsNone(f.valor("cont.horario"))

    def test_acentos_e_aspas_sobrevivem_a_ida_e_volta(self) -> None:
        f = ficha_admissao.Ficha(loja="x")
        original = 'Ação: "não" à terça — três, ç, ü'
        f.responder("cont.horario", original, estado="indicado")
        de_volta = json.loads(f.para_json())
        self.assertEqual(de_volta["campos"]["cont.horario"]["valor"], original)

    def test_o_indicado_nao_chega_para_producao(self) -> None:
        f = ficha_admissao.Ficha(loja="x")
        f.responder("cont.horario", "das 9h às 18h", estado="indicado")
        self.assertIsNotNone(f.valor("cont.horario"))
        self.assertIsNone(f.confirmados().valor("cont.horario"))


class CoerenciaEntreCampos(unittest.TestCase):
    """Duas respostas da mesma ficha que não podem ser ambas verdade.

    Cada regra devolve uma pergunta para o cliente, nunca uma resolução: o
    sistema inteiro assenta em nunca resolver uma ambiguidade sozinho. E
    nenhuma delas sabe direito -- não há mínimos legais aqui dentro."""

    def _base(self):
        f = ficha_admissao.Ficha(loja="x", origem_padrao={"por": "A", "em": "2026-09-08"})
        f.responder("dev.aceita", "sim", estado="confirmado")
        f.responder("dev.prazo_dias", 30, estado="confirmado")
        return f

    def test_prazo_repetido_em_texto_livre(self) -> None:
        f = self._base()
        f.responder("pag.fatura_nif", "Aplica-se o prazo de 60 dias.", estado="confirmado")
        conflitos = validacao_admissao.contradicoes(f)
        self.assertEqual(len(conflitos), 1)
        self.assertIn("60", conflitos[0].descricao)
        self.assertTrue(conflitos[0].pergunta.endswith("?"))

    def test_prazo_igual_nao_e_conflito(self) -> None:
        f = self._base()
        f.responder("pag.fatura_nif", "Vale o prazo de 30 dias.", estado="confirmado")
        self.assertEqual(validacao_admissao.contradicoes(f), [])

    def test_portes_invertidos(self) -> None:
        f = self._base()
        f.responder("dev.portes_desistencia", "a loja", estado="confirmado")
        f.responder("dev.portes_erro_loja", "o cliente", estado="confirmado")
        self.assertEqual(len(validacao_admissao.contradicoes(f)), 1)

    def test_portes_normais_nao_sao_conflito(self) -> None:
        f = self._base()
        f.responder("dev.portes_desistencia", "o cliente", estado="confirmado")
        f.responder("dev.portes_erro_loja", "a loja", estado="confirmado")
        self.assertEqual(validacao_admissao.contradicoes(f), [])

    def test_credito_sem_meio_de_reembolso(self) -> None:
        f = self._base()
        f.responder("dev.credito_antes_reembolso", "sim", estado="confirmado")
        self.assertEqual(len(validacao_admissao.contradicoes(f)), 1)

    def test_nenhuma_regra_sabe_direito(self) -> None:
        """Uma garantia curta é assinalada para revisão humana, e nunca
        corrigida nem declarada ilegal: esta ferramenta não é fonte de direito
        e o que a lei obriga muda sem avisar o código."""
        f = self._base()
        f.responder("gar.duracao_meses", 6, estado="confirmado")
        self.assertEqual(validacao_admissao.contradicoes(f), [])
        rever = [r.campo for r in validacao_admissao.a_rever(f)]
        self.assertIn("gar.duracao_meses", rever)


class GeracaoDaLoja(unittest.TestCase):
    """Gerar uma loja a partir de uma ficha, sem tocar em nada que não seja dela."""

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.destino = Path(self.tmp.name) / "lojas" / "gerada"
        self.f = ficha_ouro()

    def _gerar(self, producao: bool = True):
        ficheiros = gerar_admissao.plano(self.f, self.destino, producao)
        gerar_admissao.verificar(ficheiros, self.destino, self.f)
        gerar_admissao.escrever(ficheiros, self.destino, self.f)
        return ficheiros

    def test_gerar_duas_vezes_nao_altera_byte_nenhum(self) -> None:
        """Reescrever um ficheiro do prompt custa cerca de vinte cêntimos de
        cache, e nada no sistema reporta isso."""
        self._gerar()
        antes = {p: p.read_bytes() for p in self.destino.rglob("*") if p.is_file()}
        segundos = gerar_admissao.plano(self.f, self.destino, True)
        tocados = gerar_admissao.escrever(segundos, self.destino, self.f)
        depois = {p: p.read_bytes() for p in self.destino.rglob("*") if p.is_file()}
        self.assertEqual(tocados, [])
        self.assertEqual(antes, depois)

    def test_a_mesma_ficha_da_sempre_o_mesmo_texto(self) -> None:
        primeiro = moldes_admissao.base_de_conhecimento(self.f, quando=date(2026, 9, 8))
        segundo = moldes_admissao.base_de_conhecimento(self.f, quando=date(2026, 9, 8))
        self.assertEqual(primeiro, segundo)

    def test_um_campo_desconhecido_nao_produz_frase(self) -> None:
        """É a forma mecânica de «desconhecido continua desconhecido»."""
        f = ficha_ouro()
        f.campos.pop("gar.duracao_meses")
        base = moldes_admissao.base_de_conhecimento(f)
        self.assertNotIn("meses de garantia", base)
        self.assertIn("A garantia cobre", base)

    def test_o_voz_gerado_monta_o_prompt(self) -> None:
        """A prova a sério: o mesmo caminho de código que corre em produção.
        Um KeyError aqui seria um KeyError na primeira passagem, para todos os
        emails ao mesmo tempo."""
        voz = moldes_admissao.voz(self.f)
        exemplos = (Path("lojas/exemplo/prompt/exemplos.md")
                    .read_bytes().decode("utf-8"))
        guardas_admissao.provar_prompt(voz, exemplos, "# BASE\n")

    def test_os_ficheiros_gerados_nao_tem_cr(self) -> None:
        """O .gitattributes existe porque uma conversão de fim de linha num
        checkout mudava o prefixo em cache sem aviso nenhum."""
        self._gerar()
        for caminho in self.destino.rglob("*.md"):
            with self.subTest(ficheiro=caminho.name):
                self.assertNotIn(b"\r", caminho.read_bytes())

    def test_o_voz_acaba_em_duas_mudancas_de_linha(self) -> None:
        """O molde genérico cola um cabeçalho logo a seguir."""
        self.assertTrue(moldes_admissao.voz(self.f).endswith("\n\n"))

    def test_a_base_gerada_passa_o_teste_do_prazo(self) -> None:
        """As duas asserções que o ConfiguracaoDaLoja faz, mas antes dele."""
        base = moldes_admissao.base_de_conhecimento(self.f)
        dias = self.f.valor("dev.prazo_dias")
        self.assertIn(f"{dias} dias", base)
        outros = set(re.findall(r"prazo de (\d+) dias", base)) - {str(dias)}
        self.assertEqual(outros, set())

    def test_um_prazo_diferente_em_texto_livre_aborta_a_geracao(self) -> None:
        f = ficha_ouro()
        f.responder("pag.fatura_nif", "Vale o prazo de 60 dias.", estado="confirmado",
                    por="Ana", em="2026-09-08")
        ficheiros = gerar_admissao.plano(f, self.destino, True)
        with self.assertRaises(guardas_admissao.GuardaFalhou):
            gerar_admissao.verificar(ficheiros, self.destino, f)
        self.assertFalse(self.destino.exists(), "não pode ter escrito nada")

    def test_o_exemplos_e_o_casos_sao_copiados_e_nao_gerados(self) -> None:
        """Um exemplo gerado ensina o modelo a inventar, e um banco de ensaio
        feito das mesmas respostas que geraram a base passa sempre."""
        self._gerar()
        for relativo in ("prompt/exemplos.md", "casos.json"):
            with self.subTest(ficheiro=relativo):
                self.assertEqual(
                    (self.destino / relativo).read_bytes(),
                    (Path("lojas/exemplo") / relativo).read_bytes(),
                )

    def test_a_loja_gerada_nao_herda_a_identidade_do_exemplo(self) -> None:
        """Uma loja a responder a clientes com a assinatura de outra empresa é
        a falha mais cara que este sistema pode ter."""
        self._gerar()
        molde = carregar_loja(Path("lojas/exemplo/loja.toml"))
        for caminho in self.destino.rglob("*"):
            if not caminho.is_file() or caminho.suffix not in (".md", ".toml"):
                continue
            if caminho.name == "exemplos.md":
                continue
            texto = caminho.read_text(encoding="utf-8")
            with self.subTest(ficheiro=caminho.name):
                self.assertNotIn(molde["loja"]["assinatura"], texto)

    def test_o_ficheiro_editado_a_mao_nao_e_reescrito(self) -> None:
        """A base real cresce sobretudo à mão, depois do go-live. Um gerador
        que apague um mês de trabalho por cima é pior do que não haver
        gerador."""
        self._gerar()
        alvo = self.destino / "knowledge/politicas.md"
        alvo.write_bytes(alvo.read_bytes() + b"- Regra escrita a mao.\n")
        conteudo = alvo.read_bytes()
        ficheiros = gerar_admissao.plano(self.f, self.destino, True)
        estados = {x.relativo: x.estado for x in ficheiros}
        self.assertEqual(estados["knowledge/politicas.md"], "editado")
        gerar_admissao.escrever(ficheiros, self.destino, self.f)
        self.assertEqual(alvo.read_bytes(), conteudo)

    def test_adotar_entrega_o_ficheiro_aos_humanos(self) -> None:
        self._gerar()
        self.assertTrue(gerar_admissao.adotar(self.f, "knowledge/politicas.md"))
        self.assertNotIn("knowledge/politicas.md", self.f.gerados)

    def test_a_previsualizacao_nao_e_bloqueada_por_uma_contradicao(self) -> None:
        """A guarda do prazo depende da coerência das respostas do cliente, e
        essas são incoerentes durante a semana de recolha inteira. Corria
        também na pré-visualização, e impedia de ver a base exatamente no
        momento para que a pré-visualização existe."""
        f = ficha_ouro()
        f.responder("pag.fatura_nif", "Vale o prazo de 60 dias.", estado="confirmado",
                    por="Ana", em="2026-09-08")
        ficheiros = gerar_admissao.plano(f, self.destino, producao=False)
        gerar_admissao.verificar(ficheiros, self.destino, f, producao=False)
        gerar_admissao.escrever(ficheiros, self.destino, f)
        self.assertTrue((self.destino / "knowledge/politicas.md").is_file())

    def test_mas_a_escrita_para_lojas_continua_bloqueada(self) -> None:
        f = ficha_ouro()
        f.responder("pag.fatura_nif", "Vale o prazo de 60 dias.", estado="confirmado",
                    por="Ana", em="2026-09-08")
        ficheiros = gerar_admissao.plano(f, self.destino, producao=True)
        with self.assertRaises(guardas_admissao.GuardaFalhou):
            gerar_admissao.verificar(ficheiros, self.destino, f, producao=True)

    def test_a_previsualizacao_usa_o_indicado_e_a_producao_nao(self) -> None:
        """É o que torna seguro gerar a partir do que ainda não foi confirmado:
        a pré-visualização não sai de entregas/."""
        f = ficha_ouro()
        f.responder("cont.telefone", "910 000 000", estado="indicado")
        previa = gerar_admissao.plano(f, self.destino, producao=False)
        producao = gerar_admissao.plano(f, self.destino, producao=True)
        texto_previa = [x for x in previa if x.relativo.endswith("politicas.md")][0]
        texto_producao = [x for x in producao if x.relativo.endswith("politicas.md")][0]
        self.assertIn("910 000 000", texto_previa.conteudo)
        self.assertNotIn("910 000 000", texto_producao.conteudo)


class LojaIncompleta(unittest.TestCase):
    """Uma admissão a meio não pode deixar a suite vermelha para a equipa.

    O `_todas_as_lojas()` só recolhe pastas que já têm `loja.toml`, e indexa
    o prazo de devolução diretamente. Reter o `loja.toml` até haver resposta
    usa essa invariante em vez de inventar outra."""

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.destino = Path(self.tmp.name) / "lojas" / "meio"

    def test_sem_o_conjunto_bloqueante_nao_ha_loja_toml(self) -> None:
        f = ficha_ouro()
        f.campos.pop("dev.prazo_dias")
        ficheiros = gerar_admissao.plano(f, self.destino, True)
        estados = {x.relativo: x.estado for x in ficheiros}
        self.assertEqual(estados["loja.toml"], "retido")
        gerar_admissao.escrever(ficheiros, self.destino, f)
        self.assertFalse((self.destino / "loja.toml").exists())
        self.assertTrue((self.destino / "knowledge/politicas.md").exists())

    def test_com_o_conjunto_completo_o_loja_toml_aparece(self) -> None:
        f = ficha_ouro()
        ficheiros = gerar_admissao.plano(f, self.destino, True)
        gerar_admissao.escrever(ficheiros, self.destino, f)
        self.assertTrue((self.destino / "loja.toml").exists())
        loja = carregar_loja(self.destino / "loja.toml")
        for seccao in ("loja", "correio", "politica"):
            self.assertIn(seccao, loja)
        dias = loja["politica"]["prazo_devolucao_dias"]
        base = (self.destino / "knowledge/politicas.md").read_text(encoding="utf-8")
        self.assertIn(f"{dias} dias", base)

    def test_o_relatorio_diz_o_que_retem_o_loja_toml(self) -> None:
        f = ficha_ouro()
        f.campos.pop("dev.prazo_dias")
        estagio, motivos = validacao_admissao.prontidao(f)
        self.assertNotEqual(estagio, "pronto_dry_run")
        self.assertTrue(any("dev.prazo_dias" in m for m in motivos), motivos)


class ExemploIntocavel(unittest.TestCase):
    """Dois sha256 congelados e cerca de duzentas chamadas de teste dependem de
    lojas/exemplo byte a byte."""

    def test_gerar_para_o_exemplo_e_recusado(self) -> None:
        with self.assertRaises(guardas_admissao.GuardaFalhou):
            guardas_admissao.confirmar_fora_do_exemplo(Path("lojas/exemplo"))

    def test_gerar_para_dentro_do_exemplo_e_recusado(self) -> None:
        with self.assertRaises(guardas_admissao.GuardaFalhou):
            guardas_admissao.confirmar_fora_do_exemplo(Path("lojas/exemplo/knowledge"))

    def test_outra_loja_passa(self) -> None:
        guardas_admissao.confirmar_fora_do_exemplo(Path("lojas/outra-qualquer"))


class GuardasDoPrompt(unittest.TestCase):
    """As invariantes correm antes de escrever. Depois de escrever não há
    volta atrás: os bytes são a chave da cache."""

    def test_uma_chaveta_desconhecida_e_recusada(self) -> None:
        with self.assertRaises(guardas_admissao.GuardaFalhou):
            guardas_admissao.confirmar_chavetas("olá {prazo}", "teste")

    def test_as_chavetas_conhecidas_passam(self) -> None:
        guardas_admissao.confirmar_chavetas("olá {empresa} e {assinatura}", "teste")

    def test_as_chavetas_duplicadas_passam(self) -> None:
        guardas_admissao.confirmar_chavetas('{{"acao": "escalar"}}', "teste")

    def test_o_exemplos_dentro_da_voz_e_recusado(self) -> None:
        """A voz é substituída primeiro; um {exemplos} lá dentro seria
        substituído pela segunda passagem, num sítio onde ninguém o espera."""
        with self.assertRaises(guardas_admissao.GuardaFalhou):
            guardas_admissao.confirmar_chavetas("{exemplos}", "teste")

    def test_um_ficheiro_com_cr_e_recusado(self) -> None:
        with self.assertRaises(guardas_admissao.GuardaFalhou):
            guardas_admissao.confirmar_lf("linha\r\n", "teste")

    def test_a_knowledge_e_plana_e_so_md(self) -> None:
        """O carregador lê knowledge/**/* e aceita .txt, mas o deploy e o teste
        do prazo só olham para knowledge/*.md no topo. Um ficheiro fora dessa
        interseção entra no prompt pago e é invisível às duas verificações."""
        with self.assertRaises(guardas_admissao.GuardaFalhou):
            guardas_admissao.confirmar_knowledge_plana([Path("lojas/x/knowledge/sub/a.md")])
        with self.assertRaises(guardas_admissao.GuardaFalhou):
            guardas_admissao.confirmar_knowledge_plana([Path("lojas/x/knowledge/a.txt")])
        guardas_admissao.confirmar_knowledge_plana([Path("lojas/x/knowledge/a.md")])


class KnowledgePlana(unittest.TestCase):
    """A mesma regra, aplicada às lojas que existem mesmo."""

    def test_nenhuma_loja_tem_knowledge_em_subpastas_nem_txt(self) -> None:
        for pasta in _todas_as_lojas():
            knowledge = pasta / "knowledge"
            if not knowledge.is_dir():
                continue
            for caminho in knowledge.rglob("*"):
                if not caminho.is_file() or caminho.suffix == ".template":
                    continue
                with self.subTest(ficheiro=str(caminho)):
                    self.assertEqual(caminho.parent, knowledge, "sem subpastas")
                    self.assertEqual(caminho.suffix, ".md", "só .md")


class FichaSemSegredos(unittest.TestCase):
    """A ficha é o único sítio da admissão que guarda respostas, e a ficha
    pública é a única parte versionada. Nenhuma das duas leva credenciais."""

    SUSPEITAS = ("password", "senha", "api_key", "apikey", "client_secret",
                 "token", "secret")

    def test_nenhum_campo_da_tabela_pede_uma_credencial(self) -> None:
        for campo in campos_admissao.CAMPOS:
            texto = (campo.chave + " " + campo.pergunta).lower()
            for suspeita in self.SUSPEITAS:
                with self.subTest(campo=campo.chave, suspeita=suspeita):
                    self.assertNotIn(suspeita, texto)

    def test_a_ficha_de_referencia_nao_tem_nada_com_forma_de_chave(self) -> None:
        cru = FICHA_OURO.read_text(encoding="utf-8").lower()
        for suspeita in self.SUSPEITAS:
            with self.subTest(suspeita=suspeita):
                self.assertNotIn(suspeita, cru)
        self.assertNotIn("sk-ant", cru)

    def test_a_ficha_publica_leva_o_que_a_loja_ja_publica(self) -> None:
        """O telefone e o horário entram de propósito: são o que está no site
        da loja, e é o histórico deles que dá valor ao ficheiro versionado. O
        que não entra é o que ninguém publicou."""
        publica = json.loads(ficha_admissao.publica(ficha_ouro()))["campos"]
        self.assertIn("cont.telefone", publica)
        for chave in ("neg.responsavel", "neg.email_responsavel", "cont.morada",
                      "esc.quem_recebe", "ex.respostas_boas"):
            with self.subTest(campo=chave):
                self.assertNotIn(chave, publica)
    def test_a_ficha_publica_nao_leva_contactos_nem_casos(self) -> None:
        publica = json.loads(ficha_admissao.publica(ficha_ouro()))
        for chave in publica["campos"]:
            campo = campos_admissao.POR_CHAVE[chave]
            with self.subTest(campo=chave):
                self.assertTrue(campo.publico)
                self.assertNotEqual(campo.seccao, "Exemplos")
        self.assertNotIn("neg.responsavel", publica["campos"])
        self.assertNotIn("ex.respostas_boas", publica["campos"])


class EsqueletoConsistente(unittest.TestCase):
    """O formulário antigo é aposentado como instrumento, não apagado.

    O `politicas.md.template` era a única lista do que a primeira admissão
    perguntava. Transformá-lo numa asserção é como se aposenta um documento num
    repositório sem dependências de desenvolvimento: se o formulário novo
    deixar de cobrir uma daquelas perguntas, este teste diz qual."""

    EQUIVALENTES = {
        "Prazo para Portugal continental": "envio.prazo_continente",
        "Prazo para ilhas": "envio.prazo_ilhas",
        "Prazo para a União Europeia": "envio.prazo_internacional",
        "Custo de portes e valor a partir do qual são gratuitos": "envio.custo_portes",
        "Transportadora utilizada e forma de seguimento da encomenda": "envio.transportadoras",
        "O que acontece se a encomenda não for entregue à primeira tentativa": "envio.falha_entrega",
        "Prazo para devolver": "dev.prazo_dias",
        "Estado em que o artigo tem de ser devolvido": "dev.estado_artigo",
        "Quem paga os portes de devolução": "dev.portes_desistencia",
        "Prazo de reembolso após receção do artigo devolvido": "reemb.prazo_dias_uteis",
        "Artigos que não podem ser devolvidos": "dev.excluidos",
        "Duração da garantia": "gar.duracao_meses",
        "O que a garantia cobre e o que não cobre": "gar.cobre",
        "Processo para acionar a garantia": "gar.como_acionar",
        "Métodos de pagamento aceites": "pag.metodos",
        "Quando é que o pagamento é cobrado": "pag.quando_cobrado",
        "Política de faturação (NIF, fatura em nome de empresa)": "pag.fatura_nif",
        "Como consultar o estado de uma encomenda": "enc.como_consultar",
        "Até quando é possível alterar ou cancelar uma encomenda": "enc.cancelamento_accao",
        "O que fazer se chegou um artigo errado ou danificado": "enc.artigo_errado_accao",
        "Horário de atendimento": "cont.horario",
        "Telefone": "cont.telefone",
        "Prazo habitual de resposta a emails": "cont.prazo_resposta",
        "Morada da loja física, se existir": "cont.morada",
    }

    def _perguntas_do_esqueleto(self) -> list[str]:
        texto = Path("lojas/exemplo/knowledge/politicas.md.template").read_text(
            encoding="utf-8")
        return [m.group(1).strip()
                for m in re.finditer(r"^- (.+):$", texto, flags=re.MULTILINE)]

    def test_o_esqueleto_continua_a_ter_as_perguntas_que_se_conhecem(self) -> None:
        perguntas = self._perguntas_do_esqueleto()
        self.assertTrue(perguntas, "o esqueleto deixou de ter perguntas")
        for pergunta in perguntas:
            with self.subTest(pergunta=pergunta):
                self.assertIn(pergunta, self.EQUIVALENTES)

    def test_cada_pergunta_antiga_tem_um_campo_novo(self) -> None:
        for pergunta, chave in self.EQUIVALENTES.items():
            with self.subTest(pergunta=pergunta):
                self.assertIn(chave, campos_admissao.POR_CHAVE)


class ConfiguracaoTecnica(unittest.TestCase):
    """O terceiro momento da admissão, e a linha que os segredos não passam.

    Veio da ficha de cliente novo que existia em HTML: o que ela recolhia --
    modelo, segunda caixa de verificação, identificadores do Graph e da
    Shopify, canais de alerta -- passou para a tabela de campos, para haver
    uma definição só. O que ela gerava passou para o criar_loja.py, para haver
    um dono só de cada output.
    """

    def test_a_fase_tecnica_existe_e_esta_separada(self) -> None:
        """Três formulários para três momentos: pedir credenciais a quem ainda
        não decidiu comprar é como um formulário volta vazio."""
        tecnica = campos_admissao.da_fase("tecnica")
        self.assertTrue(tecnica)
        for campo in tecnica:
            with self.subTest(campo=campo.chave):
                self.assertTrue(campo.chave.startswith("tec."))

    def test_nenhum_campo_tecnico_pede_um_segredo(self) -> None:
        # Só a pergunta: a ajuda fala de segredos de propósito, para dizer que
        # não passam por aqui. É a explicação da fronteira, não um pedido.
        proibidos = ("secret", "password", "senha", "api_key", "token", "chave da api")
        for campo in campos_admissao.da_fase("tecnica"):
            texto = (campo.chave + " " + campo.pergunta).lower()
            for proibido in proibidos:
                with self.subTest(campo=campo.chave, proibido=proibido):
                    self.assertNotIn(proibido, texto)

    def test_os_campos_que_vieram_da_ficha_antiga_estao_todos(self) -> None:
        """Nenhum deles se perde na aposentação do HTML."""
        for chave in ("tec.modelo", "tec.outra_caixa", "tec.graph_tenant_id",
                      "tec.graph_client_id", "tec.shopify_dominio",
                      "tec.shopify_client_id", "tec.webhook_alertas",
                      "tec.webhook_perguntas", "qual.volume_emails_dia"):
            with self.subTest(campo=chave):
                self.assertIn(chave, campos_admissao.POR_CHAVE)

    def test_o_fragmento_do_env_traz_identificadores_e_nao_segredos(self) -> None:
        """Identificadores vivem na ficha; chaves e client secrets nunca."""
        f = ficha_ouro()
        fragmento = criar_loja._fragmento_env(f)
        self.assertIn("MODELO=claude-sonnet-5", fragmento)
        self.assertIn("OUTRA_CAIXA_VERIFICACAO=", fragmento)
        for variavel, _nota in criar_loja._SEGREDOS:
            with self.subTest(variavel=variavel):
                self.assertIn(f"{variavel}=  ", fragmento)

    def test_a_ficha_nunca_guarda_um_segredo(self) -> None:
        for campo in campos_admissao.CAMPOS:
            with self.subTest(campo=campo.chave):
                self.assertNotIn(campo.destino, [v for v, _ in criar_loja._SEGREDOS])

    def test_a_armadilha_do_pack_passou_a_ser_perguntada(self) -> None:
        """Era a pergunta que faltou no primeiro cliente, e estava documentada
        no playbook sem estar no formulário."""
        self.assertIn("dev.valor_artigo_em_pack", campos_admissao.POR_CHAVE)


class SegundaVolta(unittest.TestCase):
    """A segunda volta tem de caber numa sessão, senão volta vazia.

    Trazia tudo o que faltava, incluindo os cinquenta e tal campos de
    complemento que nunca chegaram a ser perguntados -- 51 perguntas contra 83
    da primeira, quando a documentação prometia meia dúzia. Uma segunda volta
    do tamanho da primeira não é uma segunda volta.
    """

    def _ficha_com_buracos(self):
        f = ficha_ouro()
        f.campos.pop("gar.provas")                       # obrigatório em falta
        f.responder("gar.solucao", "talvez", estado="confirmado",
                    por="Ana", em="2026-09-08")          # inválido
        f.responder("dev.excluidos", ["nada"], estado="indicado")  # crítico por confirmar
        return f

    def test_traz_so_o_que_bloqueia(self) -> None:
        f = self._ficha_com_buracos()
        chaves = validacao_admissao.por_resolver(f)
        self.assertIn("gar.provas", chaves)
        self.assertIn("gar.solucao", chaves)
        self.assertIn("dev.excluidos", chaves)
        for chave in chaves:
            with self.subTest(campo=chave):
                self.assertNotEqual(campos_admissao.POR_CHAVE[chave].fase, "complemento")

    def test_um_critico_so_indicado_entra(self) -> None:
        """É o que impede a loja de passar a produção: tem de ser perguntado."""
        f = self._ficha_com_buracos()
        self.assertIn("dev.excluidos", validacao_admissao.por_resolver(f))

    def test_com_complemento_traz_tambem_os_opcionais(self) -> None:
        f = self._ficha_com_buracos()
        curta = validacao_admissao.por_resolver(f)
        longa = validacao_admissao.por_resolver(f, complemento=True)
        self.assertGreater(len(longa), len(curta))
        self.assertTrue(set(curta) <= set(longa))

    def test_os_dois_lados_de_uma_contradicao_entram(self) -> None:
        f = ficha_ouro()
        f.responder("pag.fatura_nif", "Vale o prazo de 60 dias.", estado="confirmado",
                    por="Ana", em="2026-09-08")
        chaves = validacao_admissao.por_resolver(f)
        self.assertIn("dev.prazo_dias", chaves)
        self.assertIn("pag.fatura_nif", chaves)


class LinguagemParaOCliente(unittest.TestCase):
    """O que a ficha guarda e o que o cliente lê são coisas diferentes.

    O formulário mostrava "Escolha uma: sim · nao" -- um valor interno, sem
    til, num documento que vai para o lojista. Parece um erro de quem o
    escreveu, e é.
    """

    def test_o_formulario_mostra_sim_e_nao_em_portugues(self) -> None:
        texto = formulario_admissao.primeira_volta("Loja Nova")
        self.assertIn("Escolha uma: Sim · Não", texto)
        self.assertNotIn("Escolha uma: sim · nao", texto)

    def test_as_grelhas_tambem(self) -> None:
        texto = formulario_admissao.primeira_volta()
        self.assertNotIn("*(sim / nao)*", texto)

    def test_a_ficha_guarda_a_forma_canonica(self) -> None:
        """Se a forma que o cliente lê chegasse à ficha, uma condição como
        `dev.aceita = sim` deixava de casar e a secção das devoluções
        desaparecia da base sem uma única mensagem de erro."""
        f = ficha_admissao.Ficha(loja="x")
        for escrito in ("Não", "NAO", " não "):
            with self.subTest(escrito=escrito):
                f.responder("dev.aceita", escrito, estado="indicado")
                self.assertEqual(f.valor("dev.aceita"), "nao")
        f.responder("dev.aceita", "Sim", estado="indicado")
        self.assertEqual(f.valor("dev.aceita"), "sim")

    def test_a_condicao_casa_com_o_que_foi_escrito_pelo_cliente(self) -> None:
        f = ficha_admissao.Ficha(loja="x")
        f.responder("dev.aceita", "Sim", estado="indicado")
        condicao = campos_admissao.POR_CHAVE["dev.prazo_dias"].condicao
        self.assertTrue(condicao.ativa(f.utilizaveis()))


class PausaDaLoja(unittest.TestCase):
    """M2-F: a marca `estado/<loja>/pausada` (nucleo/pausa.py), a guarda das
    entradas do trabalho agendado e o relato no situacao/1.

    Os executores que a escrevem, pela invocação do sincronizador inteira,
    estão em test_sincronizar (PausarRetomar)."""

    RAIZ = Path("lojas/loja-p")

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        anterior = os.getcwd()
        os.chdir(self.tmp.name)
        self.addCleanup(os.chdir, anterior)
        self.pasta = Path("estado/loja-p")
        self.pasta.mkdir(parents=True)
        self.cfg = cfg(raiz=self.RAIZ, db=self.pasta / "assistente.db",
                       fornecedor_ia="falso", regime="ensaio")

    def marcar(self) -> None:
        from nucleo import pausa
        pausa.pausar(self.pasta)

    # ── a marca ──────────────────────────────────────────────────────────

    def test_pausar_e_retomar_sao_convergentes(self) -> None:
        from nucleo import pausa
        self.assertFalse(pausa.esta_pausada(self.pasta))
        pausa.pausar(self.pasta)
        pausa.pausar(self.pasta)
        self.assertTrue(pausa.esta_pausada(self.pasta))
        self.assertEqual((self.pasta / "pausada").read_bytes(), b"pausada\n")
        pausa.retomar(self.pasta)
        pausa.retomar(self.pasta)
        self.assertFalse(pausa.esta_pausada(self.pasta))
        self.assertEqual(sorted(p.name for p in self.pasta.iterdir()), [])

    def test_na_duvida_pausada(self) -> None:
        """Só a ausência PROVADA conta como a trabalhar: um erro a ler a
        marca não retoma trabalho."""
        from nucleo import pausa
        with patch("nucleo.pausa.os.lstat", side_effect=PermissionError("x")):
            self.assertTrue(pausa.esta_pausada(self.pasta))

    def test_uma_marca_que_nao_e_ficheiro_pausa_e_nao_se_apaga(self) -> None:
        from nucleo import pausa
        (self.pasta / "pausada").mkdir()
        self.assertTrue(pausa.esta_pausada(self.pasta))
        pausa.pausar(self.pasta)  # já pausada: não reescreve
        self.assertTrue((self.pasta / "pausada").is_dir())
        with self.assertRaises(pausa.MarcaInvalida):
            pausa.retomar(self.pasta)
        self.assertTrue((self.pasta / "pausada").is_dir())

    def test_pausar_so_acrescenta_a_marca_e_retomar_devolve_tudo_como_estava(self) -> None:
        """Pausar não toca no env (AGENT_TOKEN), no loja.toml, no regime, nas
        bases nem nos timers: a árvore inteira fica byte a byte igual, com uma
        única entrada a mais."""
        from nucleo import pausa
        Path("lojas/loja-p").mkdir(parents=True)
        Path("env").mkdir()
        ficheiros = {
            Path("lojas/loja-p/loja.toml"): b'regime = "producao"\n',
            Path("env/loja-p.env"): b"AGENT_TOKEN=segredo\n",
            self.pasta / "assistente.db": b"SQLite\x00base",
            self.pasta / "comandos.db": b"SQLite\x00livro",
        }
        for caminho, conteudo in ficheiros.items():
            caminho.write_bytes(conteudo)

        def arvore() -> dict[str, bytes]:
            return {p.as_posix(): p.read_bytes()
                    for p in Path(".").rglob("*") if p.is_file()}

        antes = arvore()
        pausa.pausar(self.pasta)
        durante = arvore()
        self.assertEqual(set(durante) - set(antes), {"estado/loja-p/pausada"})
        self.assertEqual({k: v for k, v in durante.items() if k in antes}, antes)
        pausa.retomar(self.pasta)
        self.assertEqual(arvore(), antes)

    def test_a_pausa_nao_tem_como_tocar_em_timers(self) -> None:
        """Os executores correm como `assistente` sem privilégios: o módulo
        nem importa o que lhe permitiria desligar units ou correr processos."""
        fonte = (Path(__file__).parent / "nucleo" / "pausa.py").read_text(
            encoding="utf-8")
        codigo = fonte.split("from __future__", 1)[1]
        for proibido in ("subprocess", "systemctl", "os.system", "shutil"):
            self.assertNotIn(proibido, codigo)

    def _recusa_retomar(self) -> None:
        """Retomar recusa a marca e não apaga nada; a loja continua pausada."""
        from nucleo import pausa
        with self.assertRaises(pausa.MarcaInvalida):
            pausa.retomar(self.pasta)
        self.assertTrue(pausa.esta_pausada(self.pasta))

    def test_retomar_so_apaga_um_ficheiro_regular(self) -> None:
        from nucleo import pausa
        pausa.pausar(self.pasta)
        self.assertTrue((self.pasta / "pausada").is_file())
        pausa.retomar(self.pasta)
        self.assertFalse(os.path.lexists(self.pasta / "pausada"))
        self.assertFalse(pausa.esta_pausada(self.pasta))

    def test_retomar_sem_marca_e_idempotente(self) -> None:
        from nucleo import pausa
        pausa.retomar(self.pasta)
        pausa.retomar(self.pasta)
        self.assertFalse(pausa.esta_pausada(self.pasta))

    def test_retomar_recusa_um_symlink_e_o_destino_fica_intacto(self) -> None:
        alvo = self.pasta / "alvo.txt"
        alvo.write_bytes(b"nao mexer")
        (self.pasta / "pausada").symlink_to(alvo.name)
        self._recusa_retomar()
        self.assertTrue((self.pasta / "pausada").is_symlink())
        self.assertEqual(alvo.read_bytes(), b"nao mexer")

    def test_retomar_recusa_um_symlink_para_um_ficheiro_regular_fora_da_pasta(self) -> None:
        """O destino é regular, mas a marca é o symlink: lstat, não stat."""
        fora = Path("fora.txt")
        fora.write_bytes(b"nao mexer")
        (self.pasta / "pausada").symlink_to(fora.resolve())
        self._recusa_retomar()
        self.assertEqual(fora.read_bytes(), b"nao mexer")

    def test_retomar_recusa_um_symlink_partido(self) -> None:
        (self.pasta / "pausada").symlink_to("nao-existe")
        self._recusa_retomar()
        self.assertTrue((self.pasta / "pausada").is_symlink())

    def test_retomar_recusa_um_diretorio(self) -> None:
        (self.pasta / "pausada").mkdir()
        self._recusa_retomar()
        self.assertTrue((self.pasta / "pausada").is_dir())

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO só em POSIX")
    def test_retomar_recusa_um_fifo(self) -> None:
        os.mkfifo(self.pasta / "pausada")
        self._recusa_retomar()
        self.assertTrue(stat.S_ISFIFO(os.lstat(self.pasta / "pausada").st_mode))

    @unittest.skipUnless(hasattr(socket, "AF_UNIX"), "sockets Unix só em POSIX")
    def test_retomar_recusa_um_socket(self) -> None:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.bind(str(self.pasta / "pausada"))
            self._recusa_retomar()
            self.assertTrue(stat.S_ISSOCK(os.lstat(self.pasta / "pausada").st_mode))

    def test_retomar_recusa_qualquer_tipo_nao_regular_sem_chegar_ao_unlink(self) -> None:
        """Em qualquer plataforma: um device, um FIFO ou um socket simulados
        pelo modo. O que nunca pode acontecer é um unlink."""
        from nucleo import pausa
        for tipo in (stat.S_IFCHR, stat.S_IFBLK, stat.S_IFIFO, stat.S_IFSOCK, stat.S_IFLNK):
            with self.subTest(tipo=oct(tipo)):
                falso = os.stat_result((tipo | 0o600, 0, 0, 1, 0, 0, 0, 0, 0, 0))
                with patch("nucleo.pausa.os.lstat", return_value=falso), \
                     patch.object(Path, "unlink") as unlink:
                    with self.assertRaises(pausa.MarcaInvalida):
                        pausa.retomar(self.pasta)
                unlink.assert_not_called()

    def test_uma_marca_estranha_e_sempre_pausada(self) -> None:
        from nucleo import pausa
        (self.pasta / "pausada").symlink_to("nao-existe")
        self.assertTrue(pausa.esta_pausada(self.pasta))
        (self.pasta / "pausada").unlink()
        (self.pasta / "pausada").mkdir()
        self.assertTrue(pausa.esta_pausada(self.pasta))

    def test_a_pasta_e_a_do_estado_da_loja(self) -> None:
        from nucleo import pausa
        self.assertEqual(pausa.pasta_de(self.RAIZ),
                         pasta_de_estado(self.RAIZ, criar=False))

    # ── a guarda do trabalho agendado ────────────────────────────────────

    def _nunca(self, *_a: object, **_k: object) -> None:
        raise AssertionError("uma loja pausada chegou à base ou à rede")

    def _pausada(self, correr, ferramenta: str) -> None:
        self.marcar()
        with patch("nucleo.pausa.log") as log:
            with self.assertRaises(SystemExit) as saida:
                correr()
        self.assertEqual(saida.exception.code, 0)
        log.assert_called_once_with("pausada", ferramenta=ferramenta)
        self.assertFalse(self.cfg.db.exists())

    def test_a_passagem_nao_corre_com_a_loja_pausada(self) -> None:
        with patch.object(passagem, "carregar_config", lambda *a, **k: self.cfg), \
             patch.object(passagem, "confirmar_costuras", self._nunca), \
             patch.object(passagem, "abrir_db", self._nunca), \
             patch.object(passagem, "criar_correio", self._nunca):
            self._pausada(lambda: passagem.main([]), "passagem")

    def test_o_aquecer_nao_chama_o_modelo_com_a_loja_pausada(self) -> None:
        with patch.object(aquecer.a, "carregar_config", lambda *a, **k: self.cfg), \
             patch.object(aquecer.a, "abrir_db", self._nunca), \
             patch.object(aquecer.a, "criar_modelo", self._nunca):
            self._pausada(lambda: aquecer.main(["--forcar"]), "aquecer")

    def test_as_perguntas_nao_correm_com_a_loja_pausada(self) -> None:
        import aprender
        with patch.object(aprender.a, "carregar_ambiente", lambda: None), \
             patch.object(aprender.a, "carregar_config", lambda *a, **k: self.cfg), \
             patch.object(aprender.a, "abrir_db", self._nunca), \
             patch.object(aprender.a, "criar_correio", self._nunca):
            self._pausada(lambda: aprender.main(["--perguntar", "3"]), "perguntas")

    def test_o_fecho_do_ciclo_nao_le_a_caixa_com_a_loja_pausada(self) -> None:
        import medir_deriva
        with patch.object(medir_deriva.a, "carregar_config", lambda *a, **k: self.cfg), \
             patch.object(medir_deriva.a, "criar_correio", self._nunca):
            self._pausada(lambda: medir_deriva.main(["--fechar-ciclo", "--json"]),
                          "fechar-ciclo")

    def test_sem_marca_a_guarda_deixa_passar(self) -> None:
        from nucleo import pausa
        pausa.sair_se_pausada(self.RAIZ, "passagem")  # não levanta

    def test_a_manutencao_continua_com_a_loja_pausada(self) -> None:
        """Cópia da base e purga RGPD: locais, sem caixa nem modelo — parar a
        purga acumulava correspondência de clientes além da janela."""
        fonte = Path(__file__).with_name("manutencao.py").read_text(encoding="utf-8")
        self.assertNotIn("pausa", fonte)

    # ── o relato ─────────────────────────────────────────────────────────

    def test_o_situacao_1_relata_a_marca_mesmo_sem_base(self) -> None:
        self.assertIs(situacao.situacao(self.cfg)["pausada"], False)
        self.marcar()
        documento = situacao.situacao(self.cfg)
        self.assertEqual(documento["estado"], "sem-dados")
        self.assertIs(documento["pausada"], True)
        self.assertIn("PAUSADA", "\n".join(situacao._linhas(documento)))

    def test_o_situacao_1_com_base_tambem_a_relata(self) -> None:
        abrir_db(self.cfg.db).close()
        self.marcar()
        self.assertIs(situacao.situacao(self.cfg)["pausada"], True)


if __name__ == "__main__":
    unittest.main()
