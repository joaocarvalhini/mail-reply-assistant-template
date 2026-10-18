"""Testes de `nucleo/texto.py` — texto, log e utilitários sem dependências.

Documentam o comportamento atual do módulo, sem rede nem base de dados. O
`httpx.post` do webhook é sempre substituído por um mock; o relógio e o stdout
do `log` também. O estado de módulo `_LOJA` é reposto no fim de cada teste.
"""

from __future__ import annotations

import io
import sys
import unittest
from datetime import datetime, timezone
from unittest import mock

from nucleo import texto
from nucleo.texto import (
    LIMITE_DISCORD, agora, cortar_citacao, definir_loja, enviar_webhook, log,
    para_html, para_texto, partir_mensagem, saida_utf8, saudacao,
    sem_lixo_apos_assinatura,
)


class SaidaUtf8Test(unittest.TestCase):
    def test_reconfigura_stdout_e_stderr(self):
        out, err = mock.Mock(), mock.Mock()
        with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err):
            saida_utf8()
        out.reconfigure.assert_called_once_with(encoding="utf-8", errors="replace")
        err.reconfigure.assert_called_once_with(encoding="utf-8", errors="replace")

    def test_ignora_fluxos_sem_reconfigure(self):
        with mock.patch.object(sys, "stdout", io.StringIO()), \
                mock.patch.object(sys, "stderr", object()):
            saida_utf8()  # não levanta


class AgoraSaudacaoTest(unittest.TestCase):
    def test_agora_formato_utc_iso(self):
        self.assertRegex(agora(), r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

    def test_agora_usa_o_relogio_em_utc(self):
        falso = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
        with mock.patch.object(texto, "datetime") as dt:
            dt.now.return_value = falso
            self.assertEqual(agora(), "2026-01-02T03:04:05Z")
        dt.now.assert_called_once_with(timezone.utc)

    def test_saudacao_e_sempre_ola(self):
        self.assertEqual(saudacao(), "Olá")


class PartirMensagemTest(unittest.TestCase):
    def test_limite_por_omissao(self):
        self.assertEqual(LIMITE_DISCORD, 2000)

    def test_texto_vazio_da_lista_vazia(self):
        self.assertEqual(partir_mensagem(""), [])

    def test_texto_curto_fica_inteiro(self):
        self.assertEqual(partir_mensagem("olá"), ["olá"])

    def test_texto_no_limite_nao_e_partido(self):
        t = "a" * LIMITE_DISCORD
        self.assertEqual(partir_mensagem(t), [t])

    def test_um_caracter_acima_do_limite_parte_a_linha(self):
        t = "a" * (LIMITE_DISCORD + 1)
        self.assertEqual(partir_mensagem(t), ["a" * LIMITE_DISCORD, "a"])

    def test_agrupa_paragrafos_ate_ao_limite(self):
        self.assertEqual(
            partir_mensagem("aaaa\n\nbbbb\n\ncccc", limite=10),
            ["aaaa\n\nbbbb", "cccc"],
        )

    def test_parte_linha_unica_maior_que_o_limite(self):
        self.assertEqual(partir_mensagem("abcdefghij", limite=5), ["abcde", "fghij"])

    def test_linha_longa_fecha_o_pedaco_em_curso(self):
        self.assertEqual(
            partir_mensagem("ab\n\ncdefghijk", limite=5),
            ["ab", "cdefg", "hijk"],
        )

    def test_bloco_grande_e_partido_por_linhas(self):
        self.assertEqual(
            partir_mensagem("aaaaa\nbbbbb\nccccc", limite=10),
            ["aaaaa", "bbbbb", "ccccc"],
        )

    def test_nenhum_pedaco_excede_o_limite(self):
        t = "\n\n".join(["palavra " * 10] * 20)
        pedacos = partir_mensagem(t, limite=50)
        self.assertGreater(len(pedacos), 1)
        self.assertTrue(all(len(p) <= 50 for p in pedacos))


class EnviarWebhookTest(unittest.TestCase):
    def test_url_vazio_nao_envia_nada(self):
        with mock.patch.object(texto.httpx, "post") as post:
            enviar_webhook("", "olá")
        post.assert_not_called()

    def test_url_nulo_nao_envia_nada(self):
        with mock.patch.object(texto.httpx, "post") as post:
            enviar_webhook(None, "olá")
        post.assert_not_called()

    def test_mensagem_vazia_nao_envia_nada(self):
        with mock.patch.object(texto.httpx, "post") as post:
            enviar_webhook("https://discord.com/api/webhooks/1/abc", "")
        post.assert_not_called()

    def test_discord_manda_json_com_content(self):
        url = "https://discord.com/api/webhooks/1/abc"
        with mock.patch.object(texto.httpx, "post") as post:
            enviar_webhook(url, "olá")
        post.assert_called_once_with(url, json={"content": "olá"}, timeout=10.0)

    def test_discordapp_tambem_e_discord(self):
        url = "https://discordapp.com/api/webhooks/1/abc"
        with mock.patch.object(texto.httpx, "post") as post:
            enviar_webhook(url, "olá")
        post.assert_called_once_with(url, json={"content": "olá"}, timeout=10.0)

    def test_outro_destino_manda_texto_cru_em_utf8(self):
        url = "https://exemplo.pt/hook"
        with mock.patch.object(texto.httpx, "post") as post:
            enviar_webhook(url, "olá")
        post.assert_called_once_with(url, content="olá".encode("utf-8"), timeout=10.0)

    def test_mensagem_longa_vai_em_varios_posts(self):
        url = "https://discord.com/api/webhooks/1/abc"
        with mock.patch.object(texto.httpx, "post") as post:
            enviar_webhook(url, "a" * (LIMITE_DISCORD + 1))
        self.assertEqual(
            post.call_args_list,
            [
                mock.call(url, json={"content": "a" * LIMITE_DISCORD}, timeout=10.0),
                mock.call(url, json={"content": "a"}, timeout=10.0),
            ],
        )

    def test_erro_do_post_propaga(self):
        with mock.patch.object(texto.httpx, "post", side_effect=RuntimeError("rede")):
            with self.assertRaises(RuntimeError):
                enviar_webhook("https://exemplo.pt/hook", "olá")


class LogTest(unittest.TestCase):
    def setUp(self):
        antes = texto._LOJA
        self.addCleanup(setattr, texto, "_LOJA", antes)
        texto._LOJA = ""

    def _log(self, *args, **kwargs) -> str:
        buf = io.StringIO()
        with mock.patch.object(sys, "stdout", buf), \
                mock.patch.object(texto, "agora", return_value="T"):
            log(*args, **kwargs)
        return buf.getvalue()

    def test_definir_loja_guarda_o_nome(self):
        definir_loja("minha-loja")
        self.assertEqual(texto._LOJA, "minha-loja")

    def test_evento_sem_campos_nem_loja(self):
        self.assertEqual(self._log("arranque"), "T | arranque\n")

    def test_campos_sem_loja(self):
        self.assertEqual(self._log("envio", a=1, b="x"), "T | envio | a=1 b=x\n")

    def test_loja_do_processo_vai_primeiro(self):
        definir_loja("L1")
        self.assertEqual(self._log("envio", a=1), "T | envio | loja=L1 a=1\n")

    def test_loja_sozinha_sem_outros_campos(self):
        definir_loja("L1")
        self.assertEqual(self._log("envio"), "T | envio | loja=L1\n")

    def test_loja_por_chamada_sobrepoe_a_do_processo(self):
        definir_loja("L1")
        self.assertEqual(self._log("envio", loja="L2", a=1), "T | envio | loja=L2 a=1\n")

    def test_loja_por_chamada_sem_loja_no_processo(self):
        self.assertEqual(self._log("envio", loja="L2"), "T | envio | loja=L2\n")

    def test_loja_vazia_ou_nula_na_chamada_cai_na_do_processo(self):
        definir_loja("L1")
        self.assertEqual(self._log("envio", loja=""), "T | envio | loja=L1\n")
        self.assertEqual(self._log("envio", loja=None), "T | envio | loja=L1\n")

    def test_usa_agora_real_no_prefixo(self):
        buf = io.StringIO()
        with mock.patch.object(sys, "stdout", buf):
            log("arranque")
        self.assertRegex(buf.getvalue(), r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z \| arranque\n$")


class ParaTextoTest(unittest.TestCase):
    def test_vazio_e_nulo_dao_string_vazia(self):
        self.assertEqual(para_texto(""), "")
        self.assertEqual(para_texto(None), "")

    def test_texto_simples_e_aparado(self):
        self.assertEqual(para_texto("  olá  "), "olá")

    def test_normaliza_nbsp_e_fins_de_linha(self):
        self.assertEqual(para_texto("a\xa0b\r\nc\rd"), "a b\nc\nd")

    def test_tira_espacos_no_fim_de_cada_linha(self):
        self.assertEqual(para_texto("a  \nb\t\nc"), "a\nb\nc")

    def test_colapsa_linhas_em_branco_a_mais(self):
        self.assertEqual(para_texto("a\n\n\n\nb"), "a\n\nb")

    def test_sem_maior_e_menor_nao_e_html(self):
        self.assertEqual(para_texto("1 < 2"), "1 < 2")

    def test_paragrafos_html(self):
        self.assertEqual(para_texto("<p>Olá</p><p>Mundo</p>"), "Olá\n\nMundo")

    def test_br_vira_quebra_de_linha(self):
        self.assertEqual(para_texto("Linha1<br>Linha2"), "Linha1\nLinha2")

    def test_ignora_head_title_style_e_script(self):
        corpo = (
            "<html><head><title>T</title><style>p{}</style></head>"
            "<body><p>Corpo</p></body></html>"
        )
        self.assertEqual(para_texto(corpo), "Corpo")
        self.assertEqual(para_texto("<script>x</script>Texto<div>b</div>"), "Texto\nb")

    def test_fecho_de_style_sem_abertura_e_ignorado(self):
        self.assertEqual(para_texto("x</style>y<p>z"), "xy\nz")

    def test_entidades_sao_convertidas(self):
        self.assertEqual(para_texto("<p>Tom &amp; Jerry</p>"), "Tom & Jerry")
        self.assertEqual(para_texto("<p>a&nbsp;b</p>"), "a b")

    def test_se_o_parser_falha_corta_as_etiquetas_por_regex(self):
        with mock.patch.object(texto._Texto, "feed", side_effect=ValueError("mau")):
            self.assertEqual(para_texto("<b>Olá</b> &amp; x"), "Olá  & x")


class CortarCitacaoTest(unittest.TestCase):
    def test_vazio_e_nulo_dao_string_vazia(self):
        self.assertEqual(cortar_citacao(""), "")
        self.assertEqual(cortar_citacao(None), "")

    def test_sem_citacao_devolve_o_texto_aparado(self):
        self.assertEqual(cortar_citacao("  Olá  \n"), "Olá")

    def test_mensagem_original_em_portugues(self):
        t = "Obrigado\n\n-----Mensagem original-----\nDe: x\nEnviada: y\nolá"
        self.assertEqual(cortar_citacao(t), "Obrigado")

    def test_original_message_em_ingles(self):
        t = "Thanks\n-----Original Message-----\nFrom: a"
        self.assertEqual(cortar_citacao(t), "Thanks")

    def test_linha_de_sublinhados(self):
        self.assertEqual(cortar_citacao("Ok\n_____\nResto"), "Ok")

    def test_cabecalho_de_e_enviado(self):
        t = "Ok\nDe: Loja\nEnviado: segunda\nTexto"
        self.assertEqual(cortar_citacao(t), "Ok")

    def test_em_escreveu(self):
        t = "Obrigado!\n\nEm 5 de agosto, Loja escreveu:\n> pergunta"
        self.assertEqual(cortar_citacao(t), "Obrigado!")

    def test_on_wrote(self):
        t = "Thanks\nOn Mon, Jan 5, Bob wrote:\n> hi"
        self.assertEqual(cortar_citacao(t), "Thanks")

    def test_gmail_com_email_entre_parenteses_angulares(self):
        t = "Obrigada\nLoja <info@loja.pt> escreveu em 10/08/2026 às 19:30:\n> x"
        self.assertEqual(cortar_citacao(t), "Obrigada")

    def test_preview_do_graph_achatado_corta_no_verbo(self):
        t = "Obrigado pela ajuda Lara Gonçalves escreveu em qui., 6/08/2026 10:00 texto"
        self.assertEqual(cortar_citacao(t), "Obrigado pela ajuda Lara Gonçalves")

    def test_corta_no_primeiro_marcador(self):
        t = "Novo\n_____\nvelho\nEm 5 de agosto, Loja escreveu:\nmais velho"
        self.assertEqual(cortar_citacao(t), "Novo")

    def test_linhas_citadas_no_fim_sao_removidas(self):
        self.assertEqual(cortar_citacao("Resposta\n> citado\n> outro"), "Resposta")

    def test_se_so_ha_citacao_devolve_o_texto_todo(self):
        t = "--- Mensagem original ---\nDe: x"
        self.assertEqual(cortar_citacao(t), t)
        self.assertEqual(cortar_citacao("> a\n> b"), "> a\n> b")


class SemLixoAposAssinaturaTest(unittest.TestCase):
    def test_texto_vazio_devolve_vazio(self):
        self.assertEqual(sem_lixo_apos_assinatura("", "A Loja"), "")

    def test_texto_nulo_devolve_nulo(self):
        self.assertIsNone(sem_lixo_apos_assinatura(None, "A Loja"))

    def test_assinatura_nula_devolve_o_texto(self):
        self.assertEqual(sem_lixo_apos_assinatura("olá\nlixo", None), "olá\nlixo")

    def test_assinatura_vazia_devolve_o_texto(self):
        self.assertEqual(sem_lixo_apos_assinatura("olá\nlixo", ""), "olá\nlixo")

    def test_assinatura_ausente_devolve_o_texto(self):
        self.assertEqual(sem_lixo_apos_assinatura("olá", "A Loja"), "olá")

    def test_corta_lixo_colado_a_assinatura(self):
        t = "Cumprimentos\nA Lojaascamentoaao"
        self.assertEqual(sem_lixo_apos_assinatura(t, "A Loja"), "Cumprimentos\nA Loja")

    def test_corta_texto_depois_de_quebra_de_linha(self):
        self.assertEqual(sem_lixo_apos_assinatura("A Loja\nmais", "A Loja"), "A Loja")

    def test_so_espaco_em_branco_depois_nao_corta(self):
        t = "Cumprimentos\nA Loja\n  "
        self.assertEqual(sem_lixo_apos_assinatura(t, "A Loja"), t)

    def test_usa_a_ultima_ocorrencia(self):
        t = "A Loja disse isto\nA Loja lixo"
        self.assertEqual(sem_lixo_apos_assinatura(t, "A Loja"), "A Loja disse isto\nA Loja")


class ParaHtmlTest(unittest.TestCase):
    def test_vazio_ou_so_espacos_da_string_vazia(self):
        self.assertEqual(para_html(""), "")
        self.assertEqual(para_html("  \n\n "), "")

    def test_linha_simples(self):
        self.assertEqual(para_html("Olá"), "<p>Olá</p>")

    def test_quebra_simples_vira_br(self):
        self.assertEqual(para_html("Olá\nmundo"), "<p>Olá<br>mundo</p>")

    def test_linha_em_branco_separa_paragrafos(self):
        self.assertEqual(para_html("a\n\nb"), "<p>a</p><p>b</p>")
        self.assertEqual(para_html("a\n  \n\nb"), "<p>a</p><p>b</p>")

    def test_paragrafos_sao_aparados(self):
        self.assertEqual(para_html("  a  \n\n  b  "), "<p>a</p><p>b</p>")

    def test_escapa_html_mas_mantem_aspas(self):
        self.assertEqual(
            para_html('<script>alert(1)</script> & "x"'),
            '<p>&lt;script&gt;alert(1)&lt;/script&gt; &amp; "x"</p>',
        )


if __name__ == "__main__":
    unittest.main()
