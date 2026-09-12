#!/usr/bin/env python3
"""Testes do percurso ficha → confirmação → prontidão → ativação segura.

Cobre o --transcrever e o --confirmar do criar_loja.py (a porta de entrada da
ficha que substitui a edição manual do JSON), a prontidão derivada, a
coerência entre ficha e ambiente, e a guarda da primeira ativação.
"""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import criar_loja
from admissao import ativacao
from admissao import ficha as ficheiro
from admissao import gerar as gerador
from admissao import transcricao
from admissao import validacao
from admissao.campos import POR_CHAVE
from admissao.ficha import Ficha


class Canonizacao(unittest.TestCase):
    """O valor da ficha a partir do que a pessoa escreveu na consola."""

    @staticmethod
    def canon(chave: str, texto: str) -> object:
        return transcricao.canonizar(POR_CHAVE[chave], texto)

    def test_texto_fica_como_esta_menos_as_pontas(self) -> None:
        self.assertEqual(self.canon("qual.nome_loja", "  Loja Nova "), "Loja Nova")

    def test_vazio_e_erro(self) -> None:
        with self.assertRaises(transcricao.ErroTranscricao):
            self.canon("qual.nome_loja", "   ")

    def test_inteiro_entra_como_numero(self) -> None:
        valor = self.canon("qual.volume_emails_dia", "30")
        self.assertEqual(valor, 30)
        self.assertIsInstance(valor, int)

    def test_moeda_aceita_euros_e_virgula(self) -> None:
        self.assertEqual(self.canon("envio.portes_gratis_acima", "50 €"), 50)
        self.assertEqual(self.canon("desc.compensacao_max", "7,50"), 7.5)

    def test_numero_invalido(self) -> None:
        with self.assertRaises(transcricao.ErroTranscricao):
            self.canon("qual.volume_emails_dia", "muitos")

    def test_escolha_devolve_a_forma_exata_da_tabela(self) -> None:
        self.assertEqual(self.canon("qual.plataforma", "shopify"), "Shopify")
        self.assertEqual(self.canon("qual.fornecedor_email",
                                    "microsoft 365 / outlook"),
                         "Microsoft 365 / Outlook")

    def test_escolha_fora_da_lista_nomeia_as_opcoes(self) -> None:
        with self.assertRaises(transcricao.ErroTranscricao) as ctx:
            self.canon("qual.plataforma", "Wix")
        self.assertIn("Shopify", str(ctx.exception))

    def test_sim_nao_fica_canonico(self) -> None:
        self.assertEqual(self.canon("dev.aceita", "Não"), "nao")
        self.assertEqual(self.canon("dev.aceita", "SIM"), "sim")

    def test_sim_nao_invalido(self) -> None:
        with self.assertRaises(transcricao.ErroTranscricao):
            self.canon("dev.aceita", "talvez")

    def test_escala_fica_em_texto_como_na_ficha_exemplo(self) -> None:
        self.assertEqual(self.canon("voz.eixo_formalidade", "4"), "4")

    def test_lista_separa_por_ponto_e_virgula_ou_linhas(self) -> None:
        self.assertEqual(self.canon("qual.idiomas", "Português; Inglês\nEspanhol"),
                         ["Português", "Inglês", "Espanhol"])

    def test_email_em_minusculas(self) -> None:
        self.assertEqual(self.canon("qual.caixa_apoio", "Apoio@LOJA.pt"),
                         "apoio@loja.pt")


class Transcrever(unittest.TestCase):
    """A porta de entrada das respostas, em memória."""

    def setUp(self) -> None:
        self.f = Ficha(loja="x")

    def transcrever(self, *pares: tuple[str, str], **kwargs) -> list:
        kwargs.setdefault("hoje", "2026-02-03")
        return transcricao.transcrever(self.f, list(pares), **kwargs)

    def test_resposta_valida_entra_indicada_com_proveniencia(self) -> None:
        eventos = self.transcrever(
            ("qual.nome_loja", "Loja Nova"),
            por="Ana", fonte="chamada", referencia="chamada de 3/fev")
        self.assertEqual([e.resultado for e in eventos], ["novo"])
        self.assertEqual(self.f.valor("qual.nome_loja"), "Loja Nova")
        self.assertEqual(self.f.estado("qual.nome_loja"), "indicado")
        prov = self.f.proveniencia("qual.nome_loja")
        self.assertEqual(prov["fonte"], "chamada")
        self.assertEqual(prov["referencia"], "chamada de 3/fev")
        self.assertEqual(prov["por"], "Ana")
        self.assertEqual(prov["em"], "2026-02-03")

    def test_campo_inexistente_e_recusado(self) -> None:
        eventos = self.transcrever(("qual.foo", "x"))
        self.assertEqual(eventos[0].resultado, "recusado")
        self.assertIn("não existe", eventos[0].detalhe)

    def test_campo_derivado_e_recusado(self) -> None:
        eventos = self.transcrever(("neg.pasta", "x"))
        self.assertEqual(eventos[0].resultado, "recusado")
        self.assertIn("calculado", eventos[0].detalhe)

    def test_pergunta_fechada_e_recusada(self) -> None:
        eventos = self.transcrever(("qual.gmail_tipo", "Google Workspace com domínio próprio"))
        self.assertEqual(eventos[0].resultado, "recusado")
        self.assertIn("fechada", eventos[0].detalhe)

    def test_a_porta_abre_a_pergunta_seguinte_no_mesmo_comando(self) -> None:
        eventos = self.transcrever(
            ("qual.fornecedor_email", "Gmail ou Google Workspace"),
            ("qual.gmail_tipo", "Google Workspace com domínio próprio"))
        self.assertEqual([e.resultado for e in eventos], ["novo", "novo"])
        self.assertEqual(self.f.valor("qual.gmail_tipo"),
                         "Google Workspace com domínio próprio")

    def test_valor_invalido_nao_toca_na_ficha(self) -> None:
        eventos = self.transcrever(("qual.volume_emails_dia", "muitos"))
        self.assertEqual(eventos[0].resultado, "recusado")
        self.assertIsNone(self.f.valor("qual.volume_emails_dia"))

    def test_chavetas_sao_recusadas(self) -> None:
        eventos = self.transcrever(("qual.nome_loja", "Loja {Nova}"))
        self.assertEqual(eventos[0].resultado, "recusado")
        self.assertIn("chavetas", eventos[0].detalhe)

    def test_mesmo_valor_e_inalterado_e_guarda_a_proveniencia(self) -> None:
        self.transcrever(("qual.nome_loja", "Loja Nova"), por="Ana")
        eventos = self.transcrever(("qual.nome_loja", "Loja Nova"), por="Bruno",
                                   hoje="2026-02-04")
        self.assertEqual(eventos[0].resultado, "inalterado")
        prov = self.f.proveniencia("qual.nome_loja")
        self.assertEqual(prov["por"], "Ana")
        self.assertEqual(prov["em"], "2026-02-03")

    def test_valor_novo_atualiza_o_indicado(self) -> None:
        self.transcrever(("qual.nome_loja", "Loja Nova"))
        eventos = self.transcrever(("qual.nome_loja", "Loja Velha"), hoje="2026-02-04")
        self.assertEqual(eventos[0].resultado, "atualizado")
        self.assertEqual(self.f.valor("qual.nome_loja"), "Loja Velha")
        self.assertEqual(self.f.estado("qual.nome_loja"), "indicado")

    def test_escrever_sobre_confirmado_volta_a_indicado_com_aviso(self) -> None:
        """Quem responde por cima do confirmado não herda a confirmação."""
        self.f.responder("qual.nome_loja", "Loja Nova", estado="confirmado",
                         por="Ana", em="2026-01-10")
        eventos = self.transcrever(("qual.nome_loja", "Loja Velha"))
        self.assertEqual(eventos[0].resultado, "atualizado")
        self.assertIn("confirmado", eventos[0].detalhe)
        self.assertEqual(self.f.estado("qual.nome_loja"), "indicado")

    def test_nunca_confirma(self) -> None:
        self.transcrever(("qual.nome_loja", "Loja Nova"))
        self.assertEqual(self.f.estado("qual.nome_loja"), "indicado")


class MarcarNaoAplicavel(unittest.TestCase):

    def test_marca_sem_valor(self) -> None:
        f = Ficha(loja="x")
        eventos = transcricao.marcar_nao_aplicavel(
            f, ["dev.excluidos"], por="Ana", hoje="2026-02-03")
        self.assertEqual(eventos[0].resultado, "novo")
        self.assertEqual(f.estado("dev.excluidos"), "nao_aplicavel")
        self.assertIsNone(f.valor("dev.excluidos"))

    def test_rerun_e_inalterado(self) -> None:
        f = Ficha(loja="x")
        transcricao.marcar_nao_aplicavel(f, ["dev.excluidos"], hoje="2026-02-03")
        eventos = transcricao.marcar_nao_aplicavel(f, ["dev.excluidos"], hoje="2026-02-04")
        self.assertEqual(eventos[0].resultado, "inalterado")

    def test_inexistente_e_recusado(self) -> None:
        f = Ficha(loja="x")
        eventos = transcricao.marcar_nao_aplicavel(f, ["foo.bar"], hoje="2026-02-03")
        self.assertEqual(eventos[0].resultado, "recusado")


class Confirmar(unittest.TestCase):
    """O gesto que passa indicado a confirmado, em memória."""

    def setUp(self) -> None:
        self.f = Ficha(loja="x")

    def confirmar(self, *chaves: str) -> list:
        return transcricao.confirmar(self.f, list(chaves), por="Ana", em="2026-02-03")

    def test_indicado_valido_confirma_com_por_e_em(self) -> None:
        self.f.responder("qual.nome_loja", "Loja Nova", estado="indicado",
                         fonte="onboarding", referencia="onboarding.json")
        eventos = self.confirmar("qual.nome_loja")
        self.assertEqual([e.resultado for e in eventos], ["confirmado"])
        self.assertEqual(self.f.estado("qual.nome_loja"), "confirmado")
        prov = self.f.proveniencia("qual.nome_loja")
        self.assertEqual(prov["por"], "Ana")
        self.assertEqual(prov["em"], "2026-02-03")
        # A fonte original não se perde: quem respondeu e quem confirmou são
        # factos diferentes, e os dois ficam.
        self.assertEqual(prov["fonte"], "onboarding")
        self.assertEqual(prov["referencia"], "onboarding.json")

    def test_confirmar_nao_muda_o_valor(self) -> None:
        self.f.responder("qual.nome_loja", "Loja Nova", estado="indicado")
        self.confirmar("qual.nome_loja")
        self.assertEqual(self.f.bruto("qual.nome_loja"), "Loja Nova")

    def test_desconhecido_e_recusado(self) -> None:
        eventos = self.confirmar("qual.nome_loja")
        self.assertEqual(eventos[0].resultado, "recusado")
        self.assertIn("não inventa", eventos[0].detalhe)
        self.assertEqual(self.f.estado("qual.nome_loja"), "desconhecido")

    def test_inexistente_e_recusado(self) -> None:
        eventos = self.confirmar("qual.foo")
        self.assertEqual(eventos[0].resultado, "recusado")

    def test_invalido_e_recusado_com_a_razao(self) -> None:
        self.f.responder("qual.volume_emails_dia", "muitos", estado="indicado")
        eventos = self.confirmar("qual.volume_emails_dia")
        self.assertEqual(eventos[0].resultado, "recusado")
        self.assertIn("número", eventos[0].detalhe)
        self.assertEqual(self.f.estado("qual.volume_emails_dia"), "indicado")

    def test_pergunta_fechada_e_recusada(self) -> None:
        self.f.responder("qual.gmail_tipo", "Google Workspace com domínio próprio",
                         estado="indicado")
        eventos = self.confirmar("qual.gmail_tipo")
        self.assertEqual(eventos[0].resultado, "recusado")

    def test_nao_aplicavel_e_recusado(self) -> None:
        self.f.responder("dev.excluidos", None, estado="nao_aplicavel",
                         por="Ana", em="2026-01-10")
        eventos = self.confirmar("dev.excluidos")
        self.assertEqual(eventos[0].resultado, "recusado")

    def test_ja_confirmado_nao_toca_em_nada(self) -> None:
        self.f.responder("qual.nome_loja", "Loja Nova", estado="confirmado",
                         por="Ana", em="2026-01-10")
        antes = dict(self.f.campos["qual.nome_loja"])
        eventos = transcricao.confirmar(self.f, ["qual.nome_loja"],
                                        por="Bruno", em="2026-02-03")
        self.assertEqual(eventos[0].resultado, "ja_confirmado")
        self.assertEqual(self.f.campos["qual.nome_loja"], antes)


class CriarLojaCLI(unittest.TestCase):
    """Base dos testes end-to-end: um repo descartável, com a cwd lá dentro."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.raiz = Path(self.tmp.name)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.raiz)

    @staticmethod
    def arvore(pasta: Path) -> dict[str, bytes]:
        if not pasta.is_dir():
            return {}
        return {str(p.relative_to(pasta)): p.read_bytes()
                for p in sorted(pasta.rglob("*")) if p.is_file()}

    def correr(self, *argv: str) -> tuple[int, str]:
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(saida):
            try:
                codigo = criar_loja.main(list(argv))
            except SystemExit as erro:
                codigo = erro.code if isinstance(erro.code, int) else 2
        return codigo, saida.getvalue()

    def ficha(self, nome: str = "loja-x") -> Ficha:
        return ficheiro.de_ficheiro(self.raiz / "estado" / nome / "ficha.json", nome)


class TranscreverCLI(CriarLojaCLI):

    def test_valor_valido_e_gravado_indicado(self) -> None:
        codigo, saida = self.correr("--transcrever", "--loja", "loja-x",
                                    "qual.nome_loja=Loja X")
        self.assertEqual(codigo, 0, saida)
        self.assertIn("[ novo ] qual.nome_loja", saida)
        f = self.ficha()
        self.assertEqual(f.valor("qual.nome_loja"), "Loja X")
        self.assertEqual(f.estado("qual.nome_loja"), "indicado")

    def test_tipo_invalido_e_recusado_sem_escrita(self) -> None:
        codigo, saida = self.correr("--transcrever", "--loja", "loja-x",
                                    "qual.volume_emails_dia=muitos")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("[RECUS.] qual.volume_emails_dia", saida)
        self.assertIn("número", saida)
        self.assertFalse((self.raiz / "estado" / "loja-x" / "ficha.json").exists())

    def test_escolha_invalida_e_recusada(self) -> None:
        codigo, saida = self.correr("--transcrever", "--loja", "loja-x",
                                    "qual.plataforma=Wix")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("[RECUS.] qual.plataforma", saida)
        self.assertIn("Shopify", saida)

    def test_campo_inexistente_e_recusado(self) -> None:
        codigo, saida = self.correr("--transcrever", "--loja", "loja-x",
                                    "qual.foo=bar")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("não existe", saida)

    def test_item_sem_igual_e_erro_de_uso(self) -> None:
        codigo, saida = self.correr("--transcrever", "--loja", "loja-x",
                                    "qual.nome_loja")
        self.assertEqual(codigo, 2, saida)
        self.assertIn("CAMPO=VALOR", saida)

    def test_pergunta_fechada_e_recusada(self) -> None:
        codigo, saida = self.correr(
            "--transcrever", "--loja", "loja-x",
            "qual.gmail_tipo=Google Workspace com domínio próprio")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("fechada", saida)

    def test_proveniencia_fica_registada(self) -> None:
        codigo, _ = self.correr("--transcrever", "--loja", "loja-x",
                                "--por", "Ana", "--fonte", "chamada",
                                "--referencia", "chamada 3/fev",
                                "qual.nome_loja=Loja X")
        self.assertEqual(codigo, 0)
        prov = self.ficha().proveniencia("qual.nome_loja")
        self.assertEqual(prov["por"], "Ana")
        self.assertEqual(prov["fonte"], "chamada")
        self.assertEqual(prov["referencia"], "chamada 3/fev")

    def test_rerun_nao_muda_um_byte(self) -> None:
        argv = ("--transcrever", "--loja", "loja-x",
                "qual.nome_loja=Loja X", "dev.aceita=sim")
        self.correr(*argv)
        antes = self.arvore(self.raiz / "estado")
        # «Sim» com maiúscula canoniza para o mesmo valor: é o mesmo rerun.
        codigo, saida = self.correr(*argv[:-1], "dev.aceita=Sim")
        self.assertEqual(codigo, 0, saida)
        self.assertIn("[ igual]", saida)
        self.assertIn("Nada mudou", saida)
        self.assertEqual(self.arvore(self.raiz / "estado"), antes)

    def test_nao_aplicavel_marca_sem_valor(self) -> None:
        codigo, saida = self.correr("--transcrever", "--loja", "loja-x",
                                    "--nao-aplicavel", "dev.excluidos")
        self.assertEqual(codigo, 0, saida)
        self.assertEqual(self.ficha().estado("dev.excluidos"), "nao_aplicavel")

    def test_interativo_pergunta_so_o_que_falta(self) -> None:
        with mock.patch("builtins.input",
                        side_effect=["Loja X", "https://www.loja-x.pt", "q"]):
            codigo, saida = self.correr("--transcrever", "--loja", "loja-x")
        self.assertEqual(codigo, 0, saida)
        f = self.ficha()
        self.assertEqual(f.valor("qual.nome_loja"), "Loja X")
        self.assertEqual(f.valor("qual.website"), "https://www.loja-x.pt")
        # A terceira pergunta ficou por responder: «q» termina sem a gravar.
        self.assertIsNone(f.valor("qual.plataforma"))
        self.assertIn("Qual é o endereço do site?", saida)

    def test_interativo_recusado_repete_a_pergunta(self) -> None:
        with mock.patch("builtins.input",
                        side_effect=["Loja X", "https://www.loja-x.pt",
                                     "Wix", "Shopify", "q"]):
            codigo, saida = self.correr("--transcrever", "--loja", "loja-x")
        self.assertEqual(codigo, 0, saida)
        self.assertIn("recusado", saida)
        self.assertEqual(self.ficha().valor("qual.plataforma"), "Shopify")


class ConfirmarCLI(CriarLojaCLI):

    def preparar(self) -> None:
        codigo, saida = self.correr("--transcrever", "--loja", "loja-x",
                                    "qual.nome_loja=Loja X", "dev.aceita=sim",
                                    "enc.atrasada_accao=Avisamos e damos nova data")
        self.assertEqual(codigo, 0, saida)

    def test_confirma_o_indicado_com_por_e_em(self) -> None:
        self.preparar()
        codigo, saida = self.correr("--confirmar", "--loja", "loja-x",
                                    "--por", "Ana", "--em", "2026-02-03",
                                    "qual.nome_loja")
        self.assertEqual(codigo, 0, saida)
        self.assertIn("[conf. ] qual.nome_loja", saida)
        f = self.ficha()
        self.assertEqual(f.estado("qual.nome_loja"), "confirmado")
        prov = f.proveniencia("qual.nome_loja")
        self.assertEqual(prov["por"], "Ana")
        self.assertEqual(prov["em"], "2026-02-03")
        # O valor não mudou: confirmar não é responder.
        self.assertEqual(f.bruto("qual.nome_loja"), "Loja X")

    def test_sem_por_recusa(self) -> None:
        self.preparar()
        codigo, saida = self.correr("--confirmar", "--loja", "loja-x",
                                    "qual.nome_loja")
        self.assertEqual(codigo, 2, saida)
        self.assertIn("--por", saida)

    def test_campo_vazio_e_recusado_sem_escrita(self) -> None:
        codigo, saida = self.correr("--confirmar", "--loja", "loja-x",
                                    "--por", "Ana", "qual.nome_loja")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("[RECUS.] qual.nome_loja", saida)
        self.assertIn("não inventa", saida)
        self.assertFalse((self.raiz / "estado" / "loja-x" / "ficha.json").exists())

    def test_campo_inexistente_e_recusado(self) -> None:
        codigo, saida = self.correr("--confirmar", "--loja", "loja-x",
                                    "--por", "Ana", "qual.foo")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("não existe", saida)

    def test_item_com_valor_e_erro_de_uso(self) -> None:
        codigo, saida = self.correr("--confirmar", "--loja", "loja-x",
                                    "--por", "Ana", "qual.nome_loja=Loja X")
        self.assertEqual(codigo, 2, saida)
        self.assertIn("só recebe nomes", saida)

    def test_data_invalida_e_erro_de_uso(self) -> None:
        codigo, saida = self.correr("--confirmar", "--loja", "loja-x",
                                    "--por", "Ana", "--em", "3 de fevereiro",
                                    "qual.nome_loja")
        self.assertEqual(codigo, 2, saida)
        self.assertIn("AAAA-MM-DD", saida)

    def test_rerun_e_igual_e_nao_grava_nada(self) -> None:
        self.preparar()
        self.correr("--confirmar", "--loja", "loja-x", "--por", "Ana",
                    "--em", "2026-02-03", "qual.nome_loja")
        antes = self.arvore(self.raiz / "estado")
        codigo, saida = self.correr("--confirmar", "--loja", "loja-x",
                                    "--por", "Bruno", "--em", "2026-02-04",
                                    "qual.nome_loja")
        self.assertEqual(codigo, 0, saida)
        self.assertIn("[ igual] qual.nome_loja", saida)
        self.assertIn("Nada mudou", saida)
        self.assertEqual(self.arvore(self.raiz / "estado"), antes)
        # E quem confirmou primeiro é que fica: um rerun não é uma revisão.
        self.assertEqual(self.ficha().proveniencia("qual.nome_loja")["por"], "Ana")

    def test_criticos_so_confirma_os_criticos(self) -> None:
        self.preparar()
        codigo, saida = self.correr("--confirmar", "--loja", "loja-x",
                                    "--por", "Ana", "--criticos")
        self.assertEqual(codigo, 0, saida)
        f = self.ficha()
        self.assertEqual(f.estado("enc.atrasada_accao"), "confirmado")
        self.assertEqual(f.estado("qual.nome_loja"), "indicado")

    def test_todos_confirma_o_que_esta_indicado(self) -> None:
        self.preparar()
        codigo, saida = self.correr("--confirmar", "--loja", "loja-x",
                                    "--por", "Ana", "--todos")
        self.assertEqual(codigo, 0, saida)
        f = self.ficha()
        for chave in ("qual.nome_loja", "dev.aceita", "enc.atrasada_accao"):
            self.assertEqual(f.estado(chave), "confirmado", chave)

    def test_todos_e_criticos_juntos_e_erro_de_uso(self) -> None:
        codigo, saida = self.correr("--confirmar", "--loja", "loja-x",
                                    "--por", "Ana", "--todos", "--criticos")
        self.assertEqual(codigo, 2, saida)


class ProntidaoCLI(CriarLojaCLI):
    """O --prontidao: derivado, read-only, e a morrer com um .env trocado."""

    REPO = Path(__file__).resolve().parent

    def setUp(self) -> None:
        super().setUp()
        shutil.copytree(self.REPO / "lojas" / "exemplo", self.raiz / "lojas" / "exemplo")

    def preparar_loja(self, nome: str = "loja-x", mutar=None) -> Ficha:
        f = ficheiro.de_ficheiro(self.REPO / "admissao" / "ficha-exemplo.json")
        f.loja = nome
        if mutar is not None:
            mutar(f)
        ficheiro.gravar(f, origem="teste")
        return f

    def gerar_loja(self, nome: str = "loja-x") -> None:
        f = self.ficha(nome)
        destino = self.raiz / "lojas" / nome
        ficheiros = gerador.plano(f, destino, True)
        gerador.escrever(ficheiros, destino, f)
        ficheiro.gravar(f, origem="gerar")

    def escrever_env(self, nome: str = "loja-x", omitir: tuple = (),
                     substituir: dict | None = None) -> Path:
        linhas = {
            "LOJA_DIR": f"lojas/{nome}",
            "FORNECEDOR": "outlook",
            "PLATAFORMA": "shopify",
            "DRY_RUN": "true",
            "REGIME": "ensaio",
            "MAILBOX": "apoio@loja-nova.example",
            "ANTHROPIC_API_KEY": "sk-ant-teste",
            "GRAPH_TENANT_ID": "00000000-0000-0000-0000-000000000000",
            "GRAPH_CLIENT_ID": "11111111-1111-1111-1111-111111111111",
            "GRAPH_CLIENT_SECRET": "segredo-graph-teste",
            "SHOPIFY_STORE": "loja-nova.myshopify.com",
            "SHOPIFY_CLIENT_ID": "22222222",
            "SHOPIFY_CLIENT_SECRET": "segredo-shopify-teste",
        }
        for chave in omitir:
            linhas.pop(chave)
        for chave, valor in (substituir or {}).items():
            linhas[chave] = valor
        pasta = self.raiz / "env"
        pasta.mkdir(exist_ok=True)
        alvo = pasta / f"{nome}.env"
        alvo.write_text("".join(f"{k}={v}\n" for k, v in linhas.items()),
                        encoding="utf-8")
        return alvo

    def test_sem_ficha_recusa_sem_criar_estado(self) -> None:
        codigo, saida = self.correr("--prontidao", "--loja", "loja-x")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("Não há ficha", saida)
        self.assertFalse((self.raiz / "estado").exists())

    def test_ficha_incompleta_nao_pronta(self) -> None:
        self.correr("--nova", "loja-x")
        codigo, saida = self.correr("--prontidao", "--loja", "loja-x")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("ESTADO: NÃO PRONTA", saida)
        self.assertIn("obrigatórios por responder", saida)
        self.assertIn("--transcrever", saida)

    def test_read_only_nao_toca_em_nada(self) -> None:
        self.preparar_loja()
        self.gerar_loja()
        self.escrever_env()
        antes = self.arvore(self.raiz)
        for _ in range(2):
            codigo, _ = self.correr("--prontidao", "--loja", "loja-x")
            self.assertEqual(codigo, 0)
        self.assertEqual(self.arvore(self.raiz), antes)

    def test_verde_quando_tudo_certo_e_sem_segredos_no_output(self) -> None:
        self.preparar_loja()
        self.gerar_loja()
        self.escrever_env()
        codigo, saida = self.correr("--prontidao", "--loja", "loja-x")
        self.assertEqual(codigo, 0, saida)
        self.assertIn("ESTADO: PRONTA PARA ATIVAR", saida)
        self.assertNotIn("BLOCKERS", saida)
        self.assertIn("MANUAL", saida)  # os exemplos do molde, o verificar.py…
        # Identificadores aparecem; segredos, nunca.
        self.assertIn("apoio@loja-nova.example", saida)
        for segredo in ("sk-ant-teste", "segredo-graph-teste", "segredo-shopify-teste"):
            self.assertNotIn(segredo, saida)

    def test_geracao_ausente_bloqueia(self) -> None:
        self.preparar_loja()
        self.escrever_env()
        codigo, saida = self.correr("--prontidao", "--loja", "loja-x")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("por gerar", saida)
        self.assertIn("--gerar", saida)

    def test_geracao_desatualizada_bloqueia(self) -> None:
        self.preparar_loja()
        self.gerar_loja()
        self.escrever_env()
        # A ficha mudou depois do --gerar: o que está em disco já não é o que
        # a ficha confirmada geraria. O campo escolhido renderiza, mas não é
        # bloqueante nem crítico — o estágio mantém-se e é a geração que acusa.
        codigo, _ = self.correr("--transcrever", "--loja", "loja-x",
                                "voz.eixo_formalidade=2")
        self.assertEqual(codigo, 0)
        codigo, saida = self.correr("--prontidao", "--loja", "loja-x")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("desatualizada", saida)

    def test_adapter_inexistente_nunca_e_verde(self) -> None:
        def sem_shopify(f: Ficha) -> None:
            f.responder("qual.plataforma", "WooCommerce", estado="confirmado",
                        por="Ana", em="2026-02-03")
            for chave in ("tec.shopify_dominio", "tec.shopify_client_id",
                          "tec.shopify_app_url"):
                f.campos.pop(chave, None)

        self.preparar_loja(mutar=sem_shopify)
        self.gerar_loja()
        self.escrever_env(omitir=("PLATAFORMA", "SHOPIFY_STORE", "SHOPIFY_CLIENT_ID",
                                  "SHOPIFY_CLIENT_SECRET"))
        codigo, saida = self.correr("--prontidao", "--loja", "loja-x")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("SEM ADAPTADOR", saida)
        self.assertIn("ESTADO: NÃO PRONTA", saida)

    def test_ambiente_em_falta_bloqueia_e_aponta_o_env(self) -> None:
        self.preparar_loja()
        self.gerar_loja()
        codigo, saida = self.correr("--prontidao", "--loja", "loja-x")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("ambiente em falta", saida)
        self.assertIn("--env", saida)

    def test_secret_em_falta_e_vazio_bloqueiam(self) -> None:
        self.preparar_loja()
        self.gerar_loja()
        self.escrever_env(omitir=("SHOPIFY_CLIENT_SECRET",),
                          substituir={"GRAPH_CLIENT_SECRET": ""})
        codigo, saida = self.correr("--prontidao", "--loja", "loja-x")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("SHOPIFY_CLIENT_SECRET em falta", saida)
        self.assertIn("GRAPH_CLIENT_SECRET vazio", saida)
        self.assertNotIn("segredo", saida)

    def test_mailbox_cruzada_bloqueia(self) -> None:
        self.preparar_loja()
        self.gerar_loja()
        self.escrever_env(substituir={"MAILBOX": "apoio@outra-loja.example"})
        codigo, saida = self.correr("--prontidao", "--loja", "loja-x")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("MAILBOX", saida)
        self.assertIn("outra loja", saida)

    def test_shopify_store_cruzada_bloqueia(self) -> None:
        self.preparar_loja()
        self.gerar_loja()
        self.escrever_env(substituir={"SHOPIFY_STORE": "outra.myshopify.com"})
        codigo, saida = self.correr("--prontidao", "--loja", "loja-x")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("SHOPIFY_STORE", saida)
        self.assertIn("outra loja", saida)

    def test_loja_dir_cruzado_bloqueia(self) -> None:
        self.preparar_loja()
        self.gerar_loja()
        self.escrever_env(substituir={"LOJA_DIR": "lojas/outra"})
        codigo, saida = self.correr("--prontidao", "--loja", "loja-x")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("LOJA_DIR", saida)
        self.assertIn("outra loja", saida)

    def test_dry_run_ausente_ou_false_bloqueia(self) -> None:
        self.preparar_loja()
        self.gerar_loja()
        self.escrever_env(omitir=("DRY_RUN",))
        codigo, saida = self.correr("--prontidao", "--loja", "loja-x")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("DRY_RUN", saida)
        self.escrever_env(substituir={"DRY_RUN": "false"})
        codigo, saida = self.correr("--prontidao", "--loja", "loja-x")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("DRY_RUN", saida)

    def test_regime_ausente_ou_producao_bloqueia(self) -> None:
        self.preparar_loja()
        self.gerar_loja()
        self.escrever_env(omitir=("REGIME",))
        codigo, saida = self.correr("--prontidao", "--loja", "loja-x")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("REGIME", saida)
        self.escrever_env(substituir={"REGIME": "producao"})
        codigo, saida = self.correr("--prontidao", "--loja", "loja-x")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("ensaio", saida)

    def test_duas_lojas_isoladas_e_env_trocado_morre(self) -> None:
        for nome in ("loja-x", "loja-y"):
            self.preparar_loja(nome)
            self.gerar_loja(nome)
            self.escrever_env(nome)
        estado_a = self.arvore(self.raiz / "estado" / "loja-x")
        codigo, saida = self.correr("--prontidao", "--loja", "loja-y")
        self.assertEqual(codigo, 0, saida)
        codigo, saida = self.correr("--prontidao", "--loja", "loja-x")
        self.assertEqual(codigo, 0, saida)
        # O estado de A não foi tocado pelos comandos sobre B.
        self.assertEqual(self.arvore(self.raiz / "estado" / "loja-x"), estado_a)
        # E B com o ambiente de A não fica verde.
        codigo, saida = self.correr("--prontidao", "--loja", "loja-y",
                                    "--ambiente", "env/loja-x.env")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("outra loja", saida)


class FragmentoEnv(unittest.TestCase):
    """O fragmento impresso pelo --env: identidade, simulação e ensaio sempre,
    segredos nunca, e nenhuma configuração executável para o que não tem
    adaptador."""

    REPO = Path(__file__).resolve().parent

    def ouro(self) -> Ficha:
        return ficheiro.de_ficheiro(self.REPO / "admissao" / "ficha-exemplo.json")

    def test_inclui_fornecedor_plataforma_dry_run_e_regime(self) -> None:
        fragmento = criar_loja._fragmento_env(self.ouro())
        self.assertIn("LOJA_DIR=lojas/loja-nova", fragmento)
        self.assertIn("FORNECEDOR=outlook", fragmento)
        self.assertIn("PLATAFORMA=shopify", fragmento)
        self.assertIn("DRY_RUN=true", fragmento)
        self.assertIn("REGIME=ensaio", fragmento)

    def test_nunca_imprime_segredos(self) -> None:
        fragmento = criar_loja._fragmento_env(self.ouro())
        for variavel, _nota in criar_loja._SEGREDOS:
            for linha in fragmento.splitlines():
                if linha.startswith(variavel + "="):
                    valor = linha.split("=", 1)[1].split("#", 1)[0].strip()
                    self.assertEqual(valor, "", linha)

    def test_sem_adaptador_sai_comentado_e_nao_executavel(self) -> None:
        f = self.ouro()
        f.responder("qual.plataforma", "WooCommerce", estado="confirmado",
                    por="Ana", em="2026-02-03")
        fragmento = criar_loja._fragmento_env(f)
        self.assertIn("SEM ADAPTADOR", fragmento)
        for linha in fragmento.splitlines():
            self.assertFalse(linha.startswith("PLATAFORMA="), linha)
        # E o correio, que tem adaptador, continua executável.
        self.assertIn("FORNECEDOR=outlook", fragmento)

    def test_ficha_vazia_comenta_mas_nunca_omite_o_ensaio(self) -> None:
        fragmento = criar_loja._fragmento_env(Ficha(loja="x"))
        self.assertIn("# FORNECEDOR=", fragmento)
        self.assertIn("# PLATAFORMA=", fragmento)
        self.assertIn("por responder", fragmento)
        self.assertIn("DRY_RUN=true", fragmento)
        self.assertIn("REGIME=ensaio", fragmento)

    def test_shopify_client_id_entra_no_fragmento(self) -> None:
        """É identificador, não segredo, e o --prontidao exige-o no ambiente."""
        f = self.ouro()
        f.responder("tec.shopify_client_id", "id-da-app-123", estado="confirmado",
                    por="Ana", em="2026-02-03")
        fragmento = criar_loja._fragmento_env(f)
        self.assertIn("SHOPIFY_CLIENT_ID=id-da-app-123", fragmento)

    def test_fragmento_cobre_os_identificadores_que_o_prontidao_espera(self) -> None:
        f = self.ouro()
        f.responder("tec.shopify_client_id", "id-da-app-123", estado="confirmado",
                    por="Ana", em="2026-02-03")
        linhas = criar_loja._fragmento_env(f).splitlines()
        for var in ("SHOPIFY_STORE=", "SHOPIFY_CLIENT_ID=", "GRAPH_TENANT_ID=",
                    "MAILBOX="):
            self.assertTrue(any(l.startswith(var) for l in linhas), var)

    def test_shopify_client_id_em_falta_e_nomeado_nunca_executavel(self) -> None:
        # A ficha de exemplo é Shopify e não tem o campo: fica nomeado como
        # pendente, mas nenhuma linha executável é emitida.
        fragmento = criar_loja._fragmento_env(self.ouro())
        self.assertIn("tec.shopify_client_id", fragmento)
        for linha in fragmento.splitlines():
            self.assertFalse(linha.startswith("SHOPIFY_CLIENT_ID="), linha)

    def test_loja_sem_shopify_nao_recebe_shopify_client_id(self) -> None:
        f = self.ouro()
        f.responder("qual.plataforma", "WooCommerce", estado="confirmado",
                    por="Ana", em="2026-02-03")
        # Nem um valor residual na ficha produz configuração executável Shopify.
        f.responder("tec.shopify_client_id", "id-residual", estado="indicado")
        fragmento = criar_loja._fragmento_env(f)
        self.assertNotIn("id-residual", fragmento)
        for linha in fragmento.splitlines():
            self.assertFalse(linha.startswith("SHOPIFY_CLIENT_ID"), linha)


class IndicadosNosArtefactos(unittest.TestCase):
    """Só contam os campos cujo destino é um ficheiro gerado em lojas/."""

    def test_so_os_que_alimentam_artefactos(self) -> None:
        f = Ficha(loja="x")
        f.responder("cont.telefone", "220 000 000", estado="indicado")   # knowledge
        f.responder("neg.responsavel", "Ana", estado="indicado")         # ficha
        f.responder("tec.modelo", "claude-haiku-4-5", estado="indicado")  # .env
        self.assertEqual(validacao.indicados_nos_artefactos(f), ["cont.telefone"])

    def test_condicao_fechada_nao_conta(self) -> None:
        f = Ficha(loja="x")
        f.responder("tec.shopify_client_id", "id", estado="indicado")
        self.assertEqual(validacao.indicados_nos_artefactos(f), [])
        f.responder("qual.plataforma", "Shopify", estado="indicado")
        self.assertEqual(validacao.indicados_nos_artefactos(f),
                         ["tec.shopify_client_id"])


class GeracaoComIndicados(CriarLojaCLI):
    """Finding 2 do ensaio E2E: críticos confirmados chegavam para
    PRONTO PARA DRY-RUN, e a geração final lia só o confirmado — os
    não-críticos revistos mas ainda indicados ficavam fora dos artefactos
    em silêncio. A escrita final recusa; a revisão continua aberta."""

    REPO = Path(__file__).resolve().parent

    def setUp(self) -> None:
        super().setUp()
        shutil.copytree(self.REPO / "lojas" / "exemplo", self.raiz / "lojas" / "exemplo")

    def preparar(self, indicados: tuple[str, ...] = ()) -> None:
        f = ficheiro.de_ficheiro(self.REPO / "admissao" / "ficha-exemplo.json")
        f.loja = "loja-x"
        for chave in indicados:
            f.campos[chave]["estado"] = "indicado"
        ficheiro.gravar(f, origem="teste")

    def test_escrita_final_recusada_com_indicados(self) -> None:
        self.preparar(("cont.telefone",))
        codigo, saida = self.correr("--gerar", "--loja", "loja-x", "--escrever")
        self.assertEqual(codigo, 1, saida)
        self.assertIn("Escrita final recusada", saida)
        self.assertIn("cont.telefone", saida)
        self.assertIn("--confirmar", saida)
        self.assertFalse((self.raiz / "lojas" / "loja-x").exists())

    def test_dry_run_marca_a_fronteira_sem_escrever(self) -> None:
        self.preparar(("cont.telefone",))
        codigo, saida = self.correr("--gerar", "--loja", "loja-x")
        self.assertEqual(codigo, 0, saida)
        self.assertIn("só indicados", saida)
        self.assertIn("cont.telefone", saida)
        self.assertFalse((self.raiz / "lojas" / "loja-x").exists())

    def test_preview_continua_aberto_para_revisao(self) -> None:
        self.preparar(("cont.telefone",))
        codigo, saida = self.correr("--preview", "--loja", "loja-x", "--escrever")
        self.assertEqual(codigo, 0, saida)
        politicas = (self.raiz / "entregas" / "admissao" / "loja-x" / "preview"
                     / "knowledge" / "politicas.md").read_text(encoding="utf-8")
        self.assertIn("O telefone de apoio é 220 000 000.", politicas)
        self.assertFalse((self.raiz / "lojas" / "loja-x").exists())

    def test_depois_de_confirmar_a_geracao_passa(self) -> None:
        self.preparar(("cont.telefone",))
        codigo, saida = self.correr("--confirmar", "--loja", "loja-x",
                                    "--por", "Ana", "cont.telefone")
        self.assertEqual(codigo, 0, saida)
        codigo, saida = self.correr("--gerar", "--loja", "loja-x", "--escrever")
        self.assertEqual(codigo, 0, saida)
        politicas = (self.raiz / "lojas" / "loja-x" / "knowledge"
                     / "politicas.md").read_text(encoding="utf-8")
        self.assertIn("O telefone de apoio é 220 000 000.", politicas)

    def test_indicado_fora_dos_artefactos_nao_bloqueia(self) -> None:
        # neg.responsavel vive só na ficha: não torna os artefactos incompletos.
        self.preparar(("neg.responsavel",))
        codigo, saida = self.correr("--gerar", "--loja", "loja-x", "--escrever")
        self.assertEqual(codigo, 0, saida)
        self.assertTrue((self.raiz / "lojas" / "loja-x" / "loja.toml").is_file())


class ShopifyAppToml(CriarLojaCLI):
    """Finding 3 do ensaio E2E: o shopify.app.toml era copiado sem registo de
    sha, e um rerun depois de a ficha mudar classificava o ficheiro que a
    própria ferramenta escreveu como «editado à mão», retendo os valores
    velhos. Agora entra no mesmo mecanismo de fingerprint dos outros gerados
    — e a edição humana continua protegida."""

    REPO = Path(__file__).resolve().parent
    REL = "shopify-app/shopify.app.toml"

    def setUp(self) -> None:
        super().setUp()
        shutil.copytree(self.REPO / "lojas" / "exemplo", self.raiz / "lojas" / "exemplo")
        f = ficheiro.de_ficheiro(self.REPO / "admissao" / "ficha-exemplo.json")
        f.loja = "loja-x"
        f.responder("tec.shopify_client_id", "client-id-1", estado="confirmado",
                    por="Ana", em="2026-02-03")
        f.responder("tec.shopify_app_url", "https://app.loja-nova.example",
                    estado="confirmado", por="Ana", em="2026-02-03")
        ficheiro.gravar(f, origem="teste")

    def alvo(self) -> Path:
        return self.raiz / "lojas" / "loja-x" / "shopify-app" / "shopify.app.toml"

    def gerar(self) -> dict[str, str]:
        f = ficheiro.carregar("loja-x")
        ficheiros = gerador.plano(f, self.raiz / "lojas" / "loja-x", True)
        gerador.escrever(ficheiros, self.raiz / "lojas" / "loja-x", f)
        ficheiro.gravar(f, origem="gerar")
        return {x.relativo: x.estado for x in ficheiros}

    def mudar_client_id(self, novo: str) -> None:
        f = ficheiro.carregar("loja-x")
        f.responder("tec.shopify_client_id", novo, estado="confirmado",
                    por="Ana", em="2026-02-04")
        ficheiro.gravar(f, origem="teste")

    def test_primeira_geracao_preenche_e_regista_o_sha(self) -> None:
        estados = self.gerar()
        self.assertEqual(estados[self.REL], "novo")
        texto = self.alvo().read_text(encoding="utf-8")
        self.assertIn('client_id = "client-id-1"', texto)
        self.assertIn('application_url = "https://app.loja-nova.example"', texto)
        self.assertIn(self.REL, ficheiro.carregar("loja-x").gerados)

    def test_rerun_sem_mudancas_e_byte_identico(self) -> None:
        self.gerar()
        antes = self.alvo().read_bytes()
        estados = self.gerar()
        self.assertEqual(estados[self.REL], "inalterado")
        self.assertEqual(self.alvo().read_bytes(), antes)

    def test_ficha_mudada_atualiza_o_ficheiro(self) -> None:
        self.gerar()
        self.mudar_client_id("client-id-2")
        estados = self.gerar()
        # «alterado», não «editado»: fomos nós que o escrevemos da última vez.
        self.assertEqual(estados[self.REL], "alterado")
        self.assertIn('client_id = "client-id-2"',
                      self.alvo().read_text(encoding="utf-8"))

    def test_edicao_humana_continua_protegida(self) -> None:
        self.gerar()
        self.alvo().write_bytes(b"# mexido a mao\n")
        estados = self.gerar()
        self.assertEqual(estados[self.REL], "editado")
        self.assertEqual(self.alvo().read_bytes(), b"# mexido a mao\n")

    def test_loja_antiga_sem_sha_entra_no_registo_sem_ser_tocada(self) -> None:
        """Uma loja gerada antes deste registo: os bytes iguais aos renderizados
        provam a autoria, e o sha é registado sem escrever o ficheiro."""
        self.gerar()
        antes = self.alvo().read_bytes()
        f = ficheiro.carregar("loja-x")
        f.gerados.pop(self.REL)
        ficheiro.gravar(f, origem="teste")
        estados = self.gerar()
        self.assertEqual(estados[self.REL], "inalterado")
        self.assertEqual(self.alvo().read_bytes(), antes)
        self.assertIn(self.REL, ficheiro.carregar("loja-x").gerados)
        # E a partir daí uma mudança na ficha atualiza, em vez de proteger.
        self.mudar_client_id("client-id-2")
        estados = self.gerar()
        self.assertEqual(estados[self.REL], "alterado")
        self.assertIn('client_id = "client-id-2"',
                      self.alvo().read_text(encoding="utf-8"))


class ParidadeAdaptadores(unittest.TestCase):
    """A tabela fechada do ativacao não pode divergir dos registos reais.

    A admissão não importa o correio/comercio (regra de camadas, verificada
    no test_assistente); quem garante que os alvos da tabela continuam a
    existir e a não ser dublês é este teste — como o MAPA do onboarding tem
    a paridade dele com o contrato JSON.
    """

    def test_correio(self) -> None:
        import correio
        for nome in ativacao._CORREIO.values():
            self.assertIn(nome, correio.FORNECEDORES)
            self.assertNotIn(nome, correio.DUBLES)

    def test_comercio(self) -> None:
        import comercio
        for nome in ativacao._COMERCIO.values():
            self.assertIn(nome, comercio.PLATAFORMAS)
            self.assertNotIn(nome, comercio.DUBLES)


@unittest.skipIf(shutil.which("bash") is None, "precisa de bash")
class DeployGuard(unittest.TestCase):
    """A guarda da primeira ativação, corrida a sério com o script real.

    O --simular atravessa o passo 1/5 (existência, permissões, guarda) e sai
    antes de tocar no systemd: é o sítio exato onde a guarda tem de matar uma
    instalação errada. O systemctl é um dublê que lê um marcador — «enabled»
    é o estado que o script controla, e é isso que se finge aqui.
    """

    REPO = Path(__file__).resolve().parent
    MODELOS = (
        "assistente@.service", "assistente@.timer",
        "assistente-aquecer@.service", "assistente-aquecer@.timer",
        "assistente-perguntas@.service", "assistente-perguntas@.timer",
        "assistente-ciclo@.service", "assistente-ciclo@.timer",
        "assistente-manutencao@.service", "assistente-manutencao@.timer",
        "assistente-alerta@.service",
    )

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.destino = Path(self.tmp.name) / "srv"
        (self.destino / "lojas" / "loja-x").mkdir(parents=True)
        (self.destino / "env").mkdir(parents=True)
        (self.destino / "deploy").mkdir(parents=True)
        for modelo in self.MODELOS:
            shutil.copy2(self.REPO / "deploy" / modelo, self.destino / "deploy" / modelo)
        self.marcador = Path(self.tmp.name) / "timer-enabled"
        self.systemctl = Path(self.tmp.name) / "systemctl"
        self.systemctl.write_text(
            "#!/usr/bin/env bash\n"
            "# Dublê do systemctl: enabled só se o marcador existir.\n"
            '[ -f "$MARCADOR" ] && exit 0\n'
            "exit 1\n", encoding="utf-8")
        self.systemctl.chmod(0o755)

    def escrever_env(self, linhas: dict[str, str]) -> None:
        alvo = self.destino / "env" / "loja-x.env"
        alvo.write_text("".join(f"{k}={v}\n" for k, v in linhas.items()),
                        encoding="utf-8")
        alvo.chmod(0o600)

    @staticmethod
    def env_bom() -> dict[str, str]:
        return {"LOJA_DIR": "lojas/loja-x", "DRY_RUN": "true", "REGIME": "ensaio"}

    def instalar(self) -> subprocess.CompletedProcess:
        env = dict(os.environ)
        env["DESTINO"] = str(self.destino).replace("\\", "/")
        env["SYSTEMCTL"] = str(self.systemctl).replace("\\", "/")
        env["MARCADOR"] = str(self.marcador).replace("\\", "/")
        return subprocess.run(
            ["bash", str(self.REPO / "deploy" / "instalar-loja.sh").replace("\\", "/"),
             "loja-x", "--simular"],
            capture_output=True, text=True, encoding="utf-8", env=env, cwd=self.REPO)

    def test_primeira_ativacao_com_dry_run_false_e_recusada(self) -> None:
        self.escrever_env({**self.env_bom(), "DRY_RUN": "false"})
        r = self.instalar()
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("primeira ativação", r.stderr)
        self.assertIn("Nada foi instalado.", r.stderr)

    def test_primeira_ativacao_sem_dry_run_e_recusada(self) -> None:
        env = self.env_bom()
        del env["DRY_RUN"]
        r = None
        self.escrever_env(env)
        r = self.instalar()
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("DRY_RUN", r.stderr)

    def test_primeira_ativacao_em_ensaio_passa(self) -> None:
        self.escrever_env(self.env_bom())
        r = self.instalar()
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("--simular: nada foi verificado", r.stdout)

    def test_regime_em_falta_e_recusado(self) -> None:
        env = self.env_bom()
        del env["REGIME"]
        self.escrever_env(env)
        r = self.instalar()
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("REGIME=ensaio", r.stderr)

    def test_regime_producao_e_recusado(self) -> None:
        self.escrever_env({**self.env_bom(), "REGIME": "producao"})
        r = self.instalar()
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("REGIME=ensaio", r.stderr)

    def test_loja_ja_ativada_nao_e_quebrada_por_dry_run_false(self) -> None:
        """Sair de simulação é a decisão humana: o timer enabled é a prova de
        que a primeira ativação já aconteceu, e a guarda não se intromete."""
        self.marcador.touch()
        self.escrever_env({**self.env_bom(), "DRY_RUN": "false", "REGIME": "producao"})
        r = self.instalar()
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("já ativada antes", r.stdout)

    def test_loja_dir_de_outra_loja_e_recusado(self) -> None:
        self.escrever_env({**self.env_bom(), "LOJA_DIR": "lojas/outra"})
        r = self.instalar()
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("outra loja", r.stderr)

    def test_dry_run_com_comentario_inline_conta_como_true(self) -> None:
        """O fragmento do --env escreve «DRY_RUN=true   # …»: a guarda lê o
        mesmo formato que o dotenv lê, comentário incluído."""
        self.escrever_env({
            "LOJA_DIR": "lojas/loja-x",
            "DRY_RUN": "true        # uma loja nova começa em simulação",
            "REGIME": "ensaio       # sem esta linha, a omissão é producao",
        })
        r = self.instalar()
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)


if __name__ == "__main__":
    unittest.main()
