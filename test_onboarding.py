"""A ponte onboarding.json → ficha: contrato, MAPA, transformações e rerun.

Corre da raiz do repositório, sem tocar em estado/ nem em lojas/:

    python -m unittest test_onboarding -v

Os testes end-to-end do comando (--importar, dry-run e --escrever) vivem na
classe ImportarCLI, que trabalha numa pasta descartável.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

import criar_loja
from admissao import ficha as ficheiro
from admissao import onboarding
from admissao import validacao
from admissao.campos import POR_CHAVE
from admissao.ficha import Ficha

CONTRATO = onboarding.carregar_contrato()
CHAVES_DO_CONTRATO = [c["chave"] for c in onboarding.campos_do(CONTRATO)]


def respostas_completas() -> dict[str, object]:
    """Um onboarding v2 completo e válido, como o download do website o entrega."""
    return {
        "onb.nome_loja": "Loja Prova",
        "onb.website": "https://loja-prova.example",
        "onb.mercado": "Portugal",
        "onb.idiomas": ["PT", "EN", "Outro"],
        "onb.idiomas_outro": "Alemão",
        "onb.contacto_nome": "Ana Ramos",
        "onb.contacto_email": "ana@loja-prova.example",
        "onb.caixa_apoio": "apoio@loja-prova.example",
        "onb.fornecedor_email": "Microsoft 365 / Outlook",
        "onb.plataforma": "Shopify",
        "onb.shopify_dominio": "loja-prova.myshopify.com",
        "onb.voz_saudacao": "Olá",
        "onb.voz_assinatura": "Equipa Loja Prova",
        "onb.voz_tratamento": "Você",
        "onb.voz_tom": "Equilibrado",
        "onb.voz_evitar": "Atenciosamente; Caro cliente",
        "onb.esc_limiar_eur": "200",
        "onb.esc_temas_extra": "suspeita de fraude\nchargebacks",
        "onb.esc_email": "escalamento@loja-prova.example",
        "onb.esc_nunca_prometer": "datas concretas de reembolso; descontos fora de campanha",
        "onb.pol_entrega": "2 a 4 dias úteis, Portugal continental",
        "onb.pol_portes": "3,90 €; grátis acima de 50 €",
        "onb.pol_devolucao_dias": "30",
        "onb.pol_devolucao_portes": "A loja paga",
        "onb.pol_reembolso": "5 dias úteis, pelo mesmo método de pagamento",
        "onb.pol_garantia": "3 anos; acionada por email com fatura",
        "onb.font_url_politicas": "https://loja-prova.example/pages/politicas",
        "onb.font_url_faq": "https://loja-prova.example/pages/faq",
        "onb.font_materiais": "Guias de tom e exemplos de respostas.",
    }


def payload_ficheiro(tmp: Path, respostas: dict, contrato: object = 2) -> Path:
    alvo = tmp / "onboarding.json"
    alvo.write_text(json.dumps({"contrato": contrato, "respostas": respostas},
                               ensure_ascii=False), encoding="utf-8")
    return alvo


def planear_de(respostas: dict) -> onboarding.Plano:
    """A composição real do comando: validar contra o contrato, depois planear."""
    return onboarding.planear(onboarding.validar_respostas(respostas, CONTRATO), CONTRATO)


class Paridade(unittest.TestCase):
    """Todo o onb.* tem sentença no MAPA, e toda a sentença aponta a campos reais."""

    def test_todo_o_campo_do_contrato_tem_entrada_no_mapa(self) -> None:
        self.assertEqual(sorted(CHAVES_DO_CONTRATO), sorted(onboarding.MAPA))

    def test_todo_o_destino_existe_na_tabela_de_admissao(self) -> None:
        for chave, entrada in onboarding.MAPA.items():
            for destino in entrada.destinos:
                self.assertIn(destino, POR_CHAVE, f"{chave} → {destino} não existe")

    def test_toda_a_entrada_tem_categoria_conhecida(self) -> None:
        for chave, entrada in onboarding.MAPA.items():
            self.assertIn(entrada.categoria,
                          ("direto", "transformado", "sem_destino"), chave)
            if entrada.categoria == "sem_destino":
                self.assertFalse(entrada.destinos, chave)
                self.assertTrue(entrada.nota, f"{chave} sem razão do sem destino")
            else:
                self.assertTrue(entrada.destinos, chave)

    def test_transformacoes_cobrem_exatamente_os_transformados(self) -> None:
        com_transformacao = {k for k, e in onboarding.MAPA.items()
                             if e.categoria == "transformado" and not e.consumido_por}
        self.assertEqual(com_transformacao, set(onboarding._TRANSFORMACOES))


class ValidacaoDoPayload(unittest.TestCase):
    def carregar(self, tmp_name: str, respostas: dict, contrato: object = 2) -> dict:
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            alvo = payload_ficheiro(Path(d), respostas, contrato)
            return onboarding.carregar_payload(alvo)

    def test_contrato_v2_valido(self) -> None:
        limpas = self.carregar("ok", respostas_completas())
        self.assertEqual(limpas["onb.nome_loja"], "Loja Prova")
        self.assertEqual(limpas["onb.pol_devolucao_dias"], 30)   # número canonizado
        self.assertEqual(limpas["onb.esc_limiar_eur"], 200)
        self.assertEqual(limpas["onb.idiomas"], ["PT", "EN", "Outro"])

    def test_contrato_diferente_e_recusado(self) -> None:
        for versao in (1, 3, "2"):
            with self.assertRaises(onboarding.ErroOnboarding):
                self.carregar("versao", respostas_completas(), contrato=versao)

    def test_envelope_sem_contrato_e_recusado(self) -> None:
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            alvo = Path(d) / "x.json"
            alvo.write_text(json.dumps({"respostas": {}}), encoding="utf-8")
            with self.assertRaises(onboarding.ErroOnboarding):
                onboarding.carregar_payload(alvo)

    def test_chave_fora_do_contrato_recusa_tudo(self) -> None:
        respostas = respostas_completas()
        respostas["onb.inventado"] = "x"
        with self.assertRaises(onboarding.ErroOnboarding):
            self.carregar("desconhecida", respostas)

    def test_segredos_nao_passam_da_validacao(self) -> None:
        for segredo in ("ANTHROPIC_API_KEY", "GRAPH_CLIENT_SECRET",
                        "SHOPIFY_CLIENT_SECRET", "ALERTA_WEBHOOK_URL",
                        "PERGUNTAS_WEBHOOK_URL", "onb.ANTHROPIC_API_KEY"):
            respostas = respostas_completas()
            respostas[segredo] = "valor-qualquer"
            with self.assertRaises(onboarding.ErroOnboarding, msg=segredo):
                self.carregar("segredo", respostas)

    def test_resposta_com_gate_fechado_e_recusada(self) -> None:
        respostas = respostas_completas()
        respostas["onb.plataforma"] = "WooCommerce"  # o domínio Shopify fica órfão
        with self.assertRaises(onboarding.ErroOnboarding):
            self.carregar("gate", respostas)

    def test_tipos_errados_sao_recusados(self) -> None:
        for chave, mau in (
            ("onb.idiomas", "PT"),                       # multipla sem lista
            ("onb.idiomas", ["PT", "XX"]),               # opção fora das escolhas
            ("onb.pol_devolucao_dias", "trinta"),        # número ilegível
            ("onb.pol_devolucao_dias", "30.5"),          # inteiro com decimais
            ("onb.mercado", "Lua"),                      # escolha fora das opções
            ("onb.contacto_email", "ana-sem-arroba"),    # email inválido
            ("onb.website", "loja-prova.example"),       # url sem esquema
        ):
            respostas = respostas_completas()
            respostas[chave] = mau
            with self.assertRaises(onboarding.ErroOnboarding, msg=f"{chave}={mau!r}"):
                self.carregar("tipo", respostas)

    def test_respostas_vazias_sao_ignoradas(self) -> None:
        respostas = respostas_completas()
        respostas["onb.voz_saudacao"] = "   "
        respostas["onb.font_url_faq"] = ""
        limpas = self.carregar("vazias", respostas)
        self.assertNotIn("onb.voz_saudacao", limpas)
        self.assertNotIn("onb.font_url_faq", limpas)

    def test_numero_nao_finito_e_erro_de_validacao_nunca_crash(self) -> None:
        # "inf"/"nan" passavam pelo float() e o int() seguinte explodia com
        # OverflowError/ValueError fora do ErroOnboarding.
        for mau in ("inf", "-inf", "Infinity", "nan", "NaN",
                    float("inf"), float("-inf"), float("nan")):
            respostas = respostas_completas()
            respostas["onb.pol_devolucao_dias"] = mau
            with self.assertRaises(onboarding.ErroOnboarding, msg=f"valor={mau!r}"):
                onboarding.validar_respostas(respostas, CONTRATO)

    def test_numero_int_gigante_nao_crasha(self) -> None:
        # Um JSON artesanal pode trazer um int Python arbitrariamente grande;
        # float(10**400) lançava OverflowError fora do ErroOnboarding.
        respostas = respostas_completas()
        respostas["onb.pol_devolucao_dias"] = 10 ** 400
        with self.assertRaises(onboarding.ErroOnboarding):
            onboarding.validar_respostas(respostas, CONTRATO)
        # Números normais continuam aceites.
        respostas = respostas_completas()
        limpas = onboarding.validar_respostas(respostas, CONTRATO)
        self.assertEqual(limpas["onb.pol_devolucao_dias"], 30)

    def test_numero_representacoes_fora_do_formulario_recusadas(self) -> None:
        # O float() sozinho aceitaria "1e5", "1_000" e "+5"; "1€0" passava pelo
        # replace cego de "€". Nada disto é uma resposta do formulário, e o JS
        # (services/validar-respostas.js) recusa exatamente os mesmos casos.
        for mau in ("€", "€ €", "0x10", "1e5", "1_000", "1€0", "+5"):
            respostas = respostas_completas()
            respostas["onb.pol_devolucao_dias"] = mau
            with self.assertRaises(onboarding.ErroOnboarding, msg=mau):
                onboarding.validar_respostas(respostas, CONTRATO)

    def test_numero_formatos_do_formulario_aceites(self) -> None:
        for bom, esperado in (("30", 30), ("30,5", 30.5), ("30.5", 30.5),
                              ("€30", 30), ("30 €", 30), ("€ 30,5 €", 30.5),
                              ("-5", -5), ("30.", 30), (".5", 0.5),
                              (42, 42), (7.5, 7.5)):
            respostas = respostas_completas()
            respostas["onb.esc_limiar_eur"] = bom
            limpas = onboarding.validar_respostas(respostas, CONTRATO)
            self.assertEqual(limpas["onb.esc_limiar_eur"], esperado, repr(bom))


class Mapeamento(unittest.TestCase):
    def setUp(self) -> None:
        # A mesma composição do comando: validar contra o contrato, depois planear.
        self.respostas = onboarding.validar_respostas(respostas_completas(), CONTRATO)
        self.plano = planear_de(respostas_completas())
        self.propostas = {p.chave: p for p in self.plano.propostas}

    def test_diretos(self) -> None:
        esperado = {
            "neg.nome_comercial": "Loja Prova",
            "qual.nome_loja": "Loja Prova",
            "qual.website": "https://loja-prova.example",
            "neg.responsavel": "Ana Ramos",
            "neg.email_responsavel": "ana@loja-prova.example",
            "qual.caixa_apoio": "apoio@loja-prova.example",
            "qual.plataforma": "Shopify",
            "tec.shopify_dominio": "loja-prova.myshopify.com",
            "voz.saudacao": "Olá",
            "voz.assinatura": "Equipa Loja Prova",
            "esc.limiar_urgencia_eur": 200,
            "esc.quem_recebe": "escalamento@loja-prova.example",
            "envio.prazo_continente": "2 a 4 dias úteis, Portugal continental",
            "envio.custo_portes": "3,90 €; grátis acima de 50 €",
            "dev.prazo_dias": 30,
            "font.url_faq": "https://loja-prova.example/pages/faq",
            "font.documentos": "Guias de tom e exemplos de respostas.",
        }
        for chave, valor in esperado.items():
            self.assertEqual(self.propostas[chave].valor, valor, chave)
            self.assertEqual(self.propostas[chave].origem, "cliente", chave)

    def test_idiomas_normalizados_e_outro_fundido(self) -> None:
        self.assertEqual(self.propostas["qual.idiomas"].valor,
                         ["Português", "Inglês", "Alemão"])

    def test_fornecedor_canonizado(self) -> None:
        self.assertEqual(self.propostas["qual.fornecedor_email"].valor,
                         "Microsoft 365 / Outlook")
        respostas = {**self.respostas, "onb.fornecedor_email": "Gmail / Google Workspace"}
        plano = planear_de(respostas)
        propostas = {p.chave: p for p in plano.propostas}
        self.assertEqual(propostas["qual.fornecedor_email"].valor,
                         "Gmail ou Google Workspace")

    def test_tratamento_em_minusculas(self) -> None:
        self.assertEqual(self.propostas["voz.tratamento"].valor, "você")

    def test_texto_longo_dividido_em_listas(self) -> None:
        self.assertEqual(self.propostas["voz.proibidas"].valor,
                         ["Atenciosamente", "Caro cliente"])
        self.assertEqual(self.propostas["esc.temas_sempre_humano"].valor,
                         ["suspeita de fraude", "chargebacks"])
        self.assertEqual(self.propostas["proib.nunca_prometer"].valor,
                         ["datas concretas de reembolso", "descontos fora de campanha"])

    def test_prazo_de_devolucao_abre_o_portao(self) -> None:
        self.assertEqual(self.propostas["dev.aceita"].valor, "sim")
        self.assertIn("derivada", self.propostas["dev.aceita"].nota)

    def test_portes_de_devolucao_uniformes_nos_quatro_motivos(self) -> None:
        for chave in ("dev.portes_desistencia", "dev.portes_danificado",
                      "dev.portes_artigo_errado", "dev.portes_erro_loja"):
            self.assertEqual(self.propostas[chave].valor, "a loja", chave)

    def test_portes_depende_do_motivo_fica_sem_destino(self) -> None:
        respostas = {**self.respostas, "onb.pol_devolucao_portes": "Depende do motivo"}
        plano = planear_de(respostas)
        propostas = {p.chave: p for p in plano.propostas}
        for chave in ("dev.portes_desistencia", "dev.portes_danificado",
                      "dev.portes_artigo_errado", "dev.portes_erro_loja"):
            self.assertNotIn(chave, propostas)
        self.assertIn(("onb.pol_devolucao_portes", "Depende do motivo"),
                      [(c, v) for c, v, _ in plano.sem_destino])

    def test_url_de_politicas_serve_os_tres_campos(self) -> None:
        for chave in ("font.url_envio", "font.url_devolucoes", "font.url_termos"):
            self.assertEqual(self.propostas[chave].valor,
                             "https://loja-prova.example/pages/politicas", chave)

    def test_sem_destino_sao_reportados_com_valor(self) -> None:
        sem_destino = {c: v for c, v, _ in self.plano.sem_destino}
        self.assertEqual(sem_destino, {
            "onb.mercado": "Portugal",
            "onb.voz_tom": "Equilibrado",
            "onb.pol_reembolso": "5 dias úteis, pelo mesmo método de pagamento",
            "onb.pol_garantia": "3 anos; acionada por email com fatura",
        })

    def test_defaults_da_equipa_com_proveniencia_propria(self) -> None:
        self.assertEqual(self.propostas["corr.categoria_rascunho"].valor, "IA-Rascunhado")
        self.assertEqual(self.propostas["corr.categoria_humano"].valor, "Precisa de humano")
        for chave in ("corr.categoria_rascunho", "corr.categoria_humano"):
            self.assertEqual(self.propostas[chave].origem, "equipa", chave)

    def test_frequencia_urgente_nunca_e_preenchida(self) -> None:
        self.assertNotIn("esc.frequencia_urgente", self.propostas)
        f = Ficha(loja="prova")
        onboarding.aplicar(f, self.plano, "onboarding.json")
        self.assertEqual(f.estado("esc.frequencia_urgente"), "desconhecido")

    def test_campos_importados_sao_validos_na_tabela(self) -> None:
        """Nenhum campo escrito pelo import pode ficar inválido ou contraditório."""
        f = Ficha(loja="prova")
        onboarding.aplicar(f, self.plano, "onboarding.json")
        resultados = validacao.avaliar(f)
        for proposta in self.plano.propostas:
            self.assertEqual(resultados[proposta.chave].estado, "ok",
                             f"{proposta.chave}: {resultados[proposta.chave].mensagem}")
        self.assertEqual(validacao.contradicoes(f), [])

    def test_sem_adaptador_reportado_mas_registado(self) -> None:
        respostas = respostas_completas()
        respostas["onb.fornecedor_email"] = "Gmail / Google Workspace"
        respostas["onb.plataforma"] = "WooCommerce"
        del respostas["onb.shopify_dominio"]  # o gate fecha-se, o campo não viaja
        plano = planear_de(respostas)
        self.assertEqual(len(plano.sem_adaptador), 2)
        self.assertIn("Gmail", plano.sem_adaptador[0])
        self.assertIn("WooCommerce", plano.sem_adaptador[1])
        propostas = {p.chave: p for p in plano.propostas}
        # A escolha fica na ficha; o que não sai é configuração executável.
        self.assertEqual(propostas["qual.fornecedor_email"].valor,
                         "Gmail ou Google Workspace")
        self.assertEqual(propostas["qual.plataforma"].valor, "WooCommerce")

    def test_com_adaptadores_existentes_nao_ha_aviso(self) -> None:
        self.assertEqual(self.plano.sem_adaptador, [])


class Rerun(unittest.TestCase):
    """As três regras: confirmado intocável, indicado atualizável, vazio preenchido."""

    def setUp(self) -> None:
        self.plano = planear_de(respostas_completas())

    def test_nova_ficha_fica_toda_indicada(self) -> None:
        f = Ficha(loja="prova")
        resultado = onboarding.aplicar(f, self.plano, "onboarding.json")
        self.assertTrue(all(a.resultado == "novo" for a in resultado))
        for proposta in self.plano.propostas:
            self.assertEqual(f.estado(proposta.chave), "indicado", proposta.chave)
        self.assertEqual(f.proveniencia("voz.assinatura")["fonte"], "onboarding")
        self.assertEqual(f.proveniencia("corr.categoria_rascunho")["fonte"],
                         "configuracao da equipa")

    def test_confirmado_nunca_e_sobrescrito(self) -> None:
        f = Ficha(loja="prova")
        f.responder("voz.assinatura", "Assinatura Confirmada", estado="confirmado",
                    por="Ana", em="2026-09-01", fonte="formulario")
        resultado = onboarding.aplicar(f, self.plano, "onboarding.json")
        assinatura = next(a for a in resultado if a.proposta.chave == "voz.assinatura")
        self.assertEqual(assinatura.resultado, "preservado_confirmado")
        self.assertEqual(f.bruto("voz.assinatura"), "Assinatura Confirmada")

    def test_indicado_e_atualizado_pela_nova_submissao(self) -> None:
        f = Ficha(loja="prova")
        onboarding.aplicar(f, self.plano, "onboarding.json")
        respostas = respostas_completas()
        respostas["onb.voz_assinatura"] = "Equipa Nova Assinatura"
        plano2 = planear_de(respostas)
        resultado = onboarding.aplicar(f, plano2, "onboarding2.json")
        assinatura = next(a for a in resultado if a.proposta.chave == "voz.assinatura")
        self.assertEqual(assinatura.resultado, "atualizado")
        self.assertEqual(f.bruto("voz.assinatura"), "Equipa Nova Assinatura")
        self.assertEqual(f.estado("voz.assinatura"), "indicado")  # continua indicado

    def test_mesmo_ficheiro_e_idempotente(self) -> None:
        f = Ficha(loja="prova")
        onboarding.aplicar(f, self.plano, "onboarding.json")
        antes = json.loads(json.dumps(f.campos))
        resultado = onboarding.aplicar(f, self.plano, "onboarding.json")
        self.assertTrue(all(a.resultado == "inalterado" for a in resultado))
        self.assertEqual(json.loads(json.dumps(f.campos)), antes)

    def test_nao_aplicavel_tambem_e_preservado(self) -> None:
        f = Ficha(loja="prova")
        f.responder("voz.assinatura", None, estado="nao_aplicavel",
                    por="Ana", em="2026-09-01")
        resultado = onboarding.aplicar(f, self.plano, "onboarding.json")
        assinatura = next(a for a in resultado if a.proposta.chave == "voz.assinatura")
        self.assertEqual(assinatura.resultado, "preservado_nao_aplicavel")
        self.assertEqual(f.estado("voz.assinatura"), "nao_aplicavel")


class SlugEColisoes(unittest.TestCase):
    def test_slug_derivado_do_nome(self) -> None:
        self.assertEqual(onboarding.derivar_slug(respostas_completas()), "loja-prova")

    def test_sem_nome_nao_ha_slug(self) -> None:
        respostas = respostas_completas()
        del respostas["onb.nome_loja"]
        with self.assertRaises(onboarding.ErroOnboarding):
            onboarding.derivar_slug(respostas)

    def test_outra_loja_com_o_mesmo_slug_e_recusada(self) -> None:
        f = Ficha(loja="loja-prova")
        onboarding.aplicar(f, self.plano_sem_adaptador(), "onboarding.json")
        outra = respostas_completas()
        outra["onb.website"] = "https://outra-loja.example"
        outra["onb.nome_loja"] = "Loja Prova"  # mesmo nome, outro website
        with self.assertRaises(onboarding.ErroOnboarding):
            onboarding.confirmar_identidade(f, outra)

    def test_o_mesmo_site_com_variantes_de_url_passa(self) -> None:
        f = Ficha(loja="loja-prova")
        onboarding.aplicar(f, self.plano_sem_adaptador(), "onboarding.json")
        mesma = respostas_completas()
        mesma["onb.website"] = "https://www.loja-prova.example/"
        onboarding.confirmar_identidade(f, mesma)  # não levanta

    def plano_sem_adaptador(self):
        return planear_de(respostas_completas())


class Relatorio(unittest.TestCase):
    def test_tem_as_seccoes_do_contrato(self) -> None:
        f = Ficha(loja="loja-prova")
        plano = planear_de(respostas_completas())
        aplicacoes = onboarding.aplicar(f, plano, "onboarding.json")
        texto = onboarding.relatorio("loja-prova", "onboarding.json", plano, aplicacoes, f)
        for seccao in ("IMPORTADO DO CLIENTE", "CONFIGURAÇÃO/OMISSÃO DA EQUIPA",
                       "SEM DESTINO", "EM FALTA", "ESTÁGIO"):
            self.assertIn(seccao, texto)
        self.assertIn("esc.frequencia_urgente", texto)
        self.assertIn("calibra", texto)
        self.assertIn("RASCUNHO", texto)

    def test_confirmado_ignorado_aparece_no_relatorio(self) -> None:
        f = Ficha(loja="loja-prova")
        f.responder("voz.assinatura", "Assinatura Confirmada", estado="confirmado",
                    por="Ana", em="2026-09-01", fonte="formulario")
        plano = planear_de(respostas_completas())
        aplicacoes = onboarding.aplicar(f, plano, "onboarding.json")
        texto = onboarding.relatorio("loja-prova", "onboarding.json", plano, aplicacoes, f)
        self.assertIn("IGNORADO POR JÁ ESTAR CONFIRMADO", texto)
        self.assertIn("Assinatura Confirmada", texto)


class ImportarCLI(unittest.TestCase):
    """O comando --importar do criar_loja.py, end-to-end, numa pasta descartável.

    A pasta tem o mínimo para o comando correr: o contrato canónico (lido de
    website/content/, relativo à cwd) e a lojas/exemplo versionada, que faz de
    testemunha -- o import nunca lhe pode tocar, a ela nem a lojas/ nenhuma.
    """

    def setUp(self) -> None:
        repo = Path(__file__).resolve().parent
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.raiz = Path(self.tmp.name)
        (self.raiz / "website" / "content").mkdir(parents=True)
        shutil.copy2(repo / "website" / "content" / "onboarding.json",
                     self.raiz / "website" / "content" / "onboarding.json")
        shutil.copytree(repo / "lojas" / "exemplo", self.raiz / "lojas" / "exemplo")
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.raiz)
        self.payload = payload_ficheiro(self.raiz, respostas_completas())
        self.lojas_antes = self.arvore(self.raiz / "lojas")

    @staticmethod
    def arvore(pasta: Path) -> dict[str, bytes]:
        if not pasta.is_dir():
            return {}
        return {str(p.relative_to(pasta)): p.read_bytes()
                for p in sorted(pasta.rglob("*")) if p.is_file()}

    def correr(self, *argv: str) -> tuple[int, str]:
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            codigo = criar_loja.main(list(argv))
        return codigo, saida.getvalue()

    def escrever(self, *argv: str) -> tuple[int, str]:
        return self.correr("--importar", *argv, "--escrever")

    def test_dry_run_nao_escreve_nada(self) -> None:
        codigo, saida = self.correr("--importar", "onboarding.json")
        self.assertEqual(codigo, 0)
        self.assertIn("Nada foi escrito.", saida)
        for seccao in ("IMPORTADO DO CLIENTE", "CONFIGURAÇÃO/OMISSÃO DA EQUIPA",
                       "SEM DESTINO", "EM FALTA", "ESTÁGIO"):
            self.assertIn(seccao, saida)
        self.assertFalse((self.raiz / "estado").exists())
        self.assertFalse((self.raiz / "entregas").exists())
        self.assertEqual(self.arvore(self.raiz / "lojas"), self.lojas_antes)

    def test_escrever_grava_a_ficha_e_nada_mais(self) -> None:
        codigo, _ = self.escrever("onboarding.json")
        self.assertEqual(codigo, 0)
        alvo = self.raiz / "estado" / "loja-prova" / "ficha.json"
        self.assertTrue(alvo.is_file())
        f = ficheiro.de_ficheiro(alvo, "loja-prova")
        self.assertEqual(f.valor("voz.assinatura"), "Equipa Loja Prova")
        self.assertEqual(f.estado("voz.assinatura"), "indicado")
        self.assertEqual(f.proveniencia("voz.assinatura")["fonte"], "onboarding")
        self.assertEqual(f.valor("corr.categoria_rascunho"), "IA-Rascunhado")
        self.assertEqual(f.valor("corr.categoria_humano"), "Precisa de humano")
        self.assertEqual(f.proveniencia("corr.categoria_rascunho")["fonte"],
                         "configuracao da equipa")
        self.assertEqual(f.estado("esc.frequencia_urgente"), "desconhecido")
        self.assertFalse((self.raiz / "lojas" / "loja-prova").exists())
        self.assertEqual(self.arvore(self.raiz / "lojas"), self.lojas_antes)

    def test_rerun_do_mesmo_ficheiro_nao_muda_um_byte(self) -> None:
        self.escrever("onboarding.json")
        estado_antes = self.arvore(self.raiz / "estado")
        entregas_antes = self.arvore(self.raiz / "entregas")
        codigo, saida = self.escrever("onboarding.json")
        self.assertEqual(codigo, 0)
        self.assertIn("nada mudou", saida)
        self.assertEqual(self.arvore(self.raiz / "estado"), estado_antes)
        self.assertEqual(self.arvore(self.raiz / "entregas"), entregas_antes)

    def preview(self, nome: str = "loja-prova") -> Path:
        return self.raiz / "entregas" / "admissao" / nome / "preview"

    def test_escrever_corre_o_preview_para_entregas(self) -> None:
        codigo, saida = self.escrever("onboarding.json")
        self.assertEqual(codigo, 0)
        self.assertIn("PRÉ-VISUALIZAÇÃO", saida)
        self.assertIn("lojas/ não foi tocada", saida)
        preview = self.preview()
        politicas = (preview / "knowledge" / "politicas.md").read_text(encoding="utf-8")
        self.assertIn("Os portes custam 3,90 €; grátis acima de 50 €.", politicas)
        voz = (preview / "prompt" / "voz.md").read_text(encoding="utf-8")
        self.assertIn('"Atenciosamente", "Caro cliente"', voz)
        self.assertIn("Nunca prometas: datas concretas de reembolso", voz)
        # A ficha do import está longe dos bloqueantes: o loja.toml fica retido.
        self.assertIn("retido", saida)
        self.assertFalse((preview / "loja.toml").exists())
        # E a lojas/ versionada continua byte a byte igual.
        self.assertEqual(self.arvore(self.raiz / "lojas"), self.lojas_antes)

    def test_rerun_com_nova_submissao_atualiza_o_preview_sem_o_amarrotar(self) -> None:
        """Sem o sha dos gerados persistido na ficha, o rerun via os próprios
        ficheiros de preview como «editado à mão» e recusava-se a atualizá-los."""
        self.escrever("onboarding.json")
        respostas = respostas_completas()
        respostas["onb.pol_portes"] = "4,90 €; grátis acima de 60 €"
        payload_ficheiro(self.raiz, respostas)
        codigo, saida = self.escrever("onboarding.json")
        self.assertEqual(codigo, 0)
        self.assertNotIn("editado", saida)
        politicas = (self.preview() / "knowledge" / "politicas.md").read_text(
            encoding="utf-8")
        self.assertIn("Os portes custam 4,90 €; grátis acima de 60 €.", politicas)

    def test_rerun_com_nova_submissao_atualiza_o_indicado(self) -> None:
        self.escrever("onboarding.json")
        respostas = respostas_completas()
        respostas["onb.voz_assinatura"] = "Equipa Nova Assinatura"
        payload_ficheiro(self.raiz, respostas)
        codigo, saida = self.escrever("onboarding.json")
        self.assertEqual(codigo, 0)
        self.assertIn("atualizado", saida)
        f = ficheiro.carregar("loja-prova")
        self.assertEqual(f.valor("voz.assinatura"), "Equipa Nova Assinatura")
        self.assertEqual(f.estado("voz.assinatura"), "indicado")

    def test_confirmado_por_uma_pessoa_nunca_e_sobrescrito(self) -> None:
        self.escrever("onboarding.json")
        f = ficheiro.carregar("loja-prova")
        f.responder("voz.assinatura", "Assinatura Decidida Pela Equipa",
                    estado="confirmado", por="Ana", em="2026-09-01", fonte="formulario")
        ficheiro.gravar(f, origem="teste")
        codigo, saida = self.escrever("onboarding.json")
        self.assertEqual(codigo, 0)
        self.assertIn("IGNORADO POR JÁ ESTAR CONFIRMADO", saida)
        self.assertIn("Assinatura Decidida Pela Equipa", saida)
        relida = ficheiro.carregar("loja-prova")
        self.assertEqual(relida.valor("voz.assinatura"), "Assinatura Decidida Pela Equipa")
        self.assertEqual(relida.estado("voz.assinatura"), "confirmado")

    def test_colisao_com_outra_loja_e_recusada_sem_escrita(self) -> None:
        self.escrever("onboarding.json")
        alvo = self.raiz / "estado" / "loja-prova" / "ficha.json"
        antes = alvo.read_bytes()
        outra = respostas_completas()
        outra["onb.website"] = "https://outra-loja.example"
        (self.raiz / "outra.json").write_text(json.dumps(
            {"contrato": 2, "respostas": outra}, ensure_ascii=False), encoding="utf-8")
        codigo, saida = self.escrever("outra.json")
        self.assertEqual(codigo, 1)
        self.assertIn("Recusado", saida)
        self.assertIn("Nada foi escrito.", saida)
        self.assertEqual(alvo.read_bytes(), antes)

    def test_loja_explicita_e_respeitada(self) -> None:
        codigo, _ = self.escrever("onboarding.json", "--loja", "nome-escolhido")
        self.assertEqual(codigo, 0)
        self.assertTrue((self.raiz / "estado" / "nome-escolhido" / "ficha.json").is_file())
        self.assertFalse((self.raiz / "estado" / "loja-prova").exists())

    def test_contrato_diferente_e_recusado_sem_escrita(self) -> None:
        payload_ficheiro(self.raiz, respostas_completas(), contrato=3)
        codigo, saida = self.escrever("onboarding.json")
        self.assertEqual(codigo, 1)
        self.assertIn("Nada foi escrito.", saida)
        self.assertFalse((self.raiz / "estado").exists())

    def test_segredo_no_payload_recusa_tudo_sem_escrita(self) -> None:
        respostas = respostas_completas()
        respostas["SHOPIFY_CLIENT_SECRET"] = "segredo-colado-a-mao"
        payload_ficheiro(self.raiz, respostas)
        codigo, _ = self.escrever("onboarding.json")
        self.assertEqual(codigo, 1)
        self.assertFalse((self.raiz / "estado").exists())

    def test_ficheiro_inexistente_e_recusado(self) -> None:
        codigo, saida = self.correr("--importar", "nao-existe.json")
        self.assertEqual(codigo, 1)
        self.assertIn("Nada foi escrito.", saida)

    def test_sem_adaptador_e_reportado_e_fica_na_ficha(self) -> None:
        respostas = respostas_completas()
        respostas["onb.fornecedor_email"] = "Gmail / Google Workspace"
        respostas["onb.plataforma"] = "WooCommerce"
        del respostas["onb.shopify_dominio"]  # o gate fecha-se, o campo não viaja
        payload_ficheiro(self.raiz, respostas)
        codigo, saida = self.escrever("onboarding.json")
        self.assertEqual(codigo, 0)
        self.assertIn("SEM ADAPTADOR", saida)
        self.assertIn("Gmail", saida)
        self.assertIn("WooCommerce", saida)
        f = ficheiro.carregar("loja-prova")
        self.assertEqual(f.valor("qual.fornecedor_email"), "Gmail ou Google Workspace")
        self.assertEqual(f.valor("qual.plataforma"), "WooCommerce")

    def test_o_fixture_da_api_importa_end_to_end(self) -> None:
        """O JSON que GET /api/admin/onboardings/:id/ficheiro devolve — gerado
        pela validação server-side do website — passa no mesmo comando do
        download do browser."""
        repo = Path(__file__).resolve().parent
        shutil.copy2(repo / "website" / "tests" / "fixtures" / "onboarding-api.json",
                     self.payload)
        codigo, saida = self.escrever("onboarding.json")
        self.assertEqual(codigo, 0, saida)
        f = ficheiro.carregar("loja-prova")
        self.assertEqual(f.valor("neg.nome_comercial"), "Loja Prova")


class CompatibilidadeComAApi(unittest.TestCase):
    """O JSON recuperado por GET /api/admin/onboardings/:id/ficheiro continua
    importável. O fixture é gerado pela validação server-side do website
    (website/functions/_lib/validar.js — o tests/api-onboarding.test.js garante
    que o que a API guarda é exatamente este ficheiro)."""

    FIXTURE = Path("website/tests/fixtures/onboarding-api.json")

    def test_payload_da_api_importa_e_planeia(self) -> None:
        respostas = onboarding.carregar_payload(self.FIXTURE, CONTRATO)
        plano = onboarding.planear(respostas, CONTRATO)
        self.assertEqual(respostas["onb.nome_loja"], "Loja Prova")
        self.assertTrue(plano.propostas, "o payload da API devia gerar propostas")


if __name__ == "__main__":
    unittest.main()
