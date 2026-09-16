"""A fundação da Knowledge Discovery V1 (M1): candidatos, persistência, revisão.

Corre da raiz do repositório, sem rede, sem credenciais, sem modelo:

    python -m unittest test_descoberta -v

Cada teste trabalha numa pasta descartável com o ESTADO do núcleo apontado
para lá: nada aqui toca em estado/ nem em lojas/ do repositório.
"""

from __future__ import annotations

import contextlib
import io
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import criar_loja
import nucleo.config
from descoberta import candidatos, registo, revisao
from descoberta.candidatos import Candidato, ErroCandidato
from descoberta.registo import ErroEsquema


class Base(unittest.TestCase):
    """Uma pasta de estado descartável por teste, como o EstadoPorLoja faz."""

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.estado = Path(self.tmp.name) / "estado"
        remendo = patch.object(nucleo.config, "ESTADO", self.estado)
        remendo.start()
        self.addCleanup(remendo.stop)

    def abrir(self, loja: str = "loja-a") -> sqlite3.Connection:
        con = registo.abrir_db(registo.caminho_da_loja(loja))
        self.addCleanup(con.close)
        return con

    def novo(self, loja: str = "loja-a", **campos) -> Candidato:
        argumentos = {"loja": loja, "tipo": "FACT", "topico": "devolucoes",
                      "afirmacao": "As devoluções são aceites até 30 dias."}
        argumentos.update(campos)
        return candidatos.novo(**argumentos)


class CriacaoDeCandidato(Base):
    def test_candidato_novo_nasce_a_rever_com_id_e_carimbo(self) -> None:
        c = self.novo()
        self.assertEqual(c.estado, "a_rever")
        self.assertTrue(c.id.startswith("kc_"))
        self.assertEqual(len(c.id), 35)
        self.assertTrue(c.criado_em.endswith("Z"))
        self.assertEqual(c.afirmacao_original, c.afirmacao)
        self.assertEqual(c.revisto_por, "")
        self.assertEqual(c.materializado_em, "")

    def test_dois_candidatos_tem_ids_diferentes(self) -> None:
        self.assertNotEqual(self.novo().id, self.novo().id)

    def test_id_fornecido_tem_de_ter_a_forma_do_sistema(self) -> None:
        c = self.novo(id="kc_" + "a" * 32)
        self.assertEqual(c.id, "kc_" + "a" * 32)
        with self.assertRaises(ErroCandidato):
            self.novo(id="nao-e-um-id")

    def test_afirmacao_vazia_e_recusada(self) -> None:
        with self.assertRaises(ErroCandidato):
            self.novo(afirmacao="   ")

    def test_afirmacao_absurdamente_grande_e_recusada(self) -> None:
        with self.assertRaises(ErroCandidato):
            self.novo(afirmacao="x" * (candidatos.LIMITE_AFIRMACAO + 1))

    def test_conflito_consigo_proprio_e_recusado(self) -> None:
        with self.assertRaises(ErroCandidato):
            self.novo(id="kc_" + "b" * 32, conflito_com="kc_" + "b" * 32)


class Vocabulario(Base):
    def test_tipos_aprovados(self) -> None:
        self.assertEqual(
            candidatos.TIPOS,
            ("FACT", "POLICY", "PROCEDURE", "ESCALATION_HINT",
             "QUESTION_FOR_MERCHANT"),
        )

    def test_todos_os_tipos_sao_aceites(self) -> None:
        for tipo in candidatos.TIPOS:
            with self.subTest(tipo=tipo):
                self.assertEqual(self.novo(tipo=tipo).tipo, tipo)

    def test_tipo_fora_da_lista_e_recusado(self) -> None:
        for tipo in ("TONE", "VOICE", "EXCEPTION", "fact", ""):
            with self.subTest(tipo=tipo):
                with self.assertRaises(ErroCandidato):
                    self.novo(tipo=tipo)

    def test_estados_aprovados(self) -> None:
        self.assertEqual(
            candidatos.ESTADOS,
            ("a_rever", "aprovado", "editado", "rejeitado", "perguntar"),
        )

    def test_estado_fora_da_lista_e_recusado_na_escrita(self) -> None:
        c = self.novo()
        c.estado = "publicado"
        with self.assertRaises(ErroCandidato):
            registo.inserir(self.abrir(), c)

    def test_forca_fora_da_lista_e_recusada(self) -> None:
        c = self.novo()
        c.forca_evidencia = "altissima"
        with self.assertRaises(ErroCandidato):
            registo.inserir(self.abrir(), c)


class ForcaDeEvidencia(Base):
    def test_explicita_excerto_e_primaria_dao_forte(self) -> None:
        c = self.novo(sinais_evidencia=(
            "explicita_na_fonte", "excerto_direto", "fonte_primaria"))
        self.assertEqual(c.forca_evidencia, "forte")

    def test_conflito_nunca_e_forte(self) -> None:
        c = self.novo(sinais_evidencia=(
            "explicita_na_fonte", "excerto_direto", "fonte_primaria", "conflito"))
        self.assertNotEqual(c.forca_evidencia, "forte")

    def test_inferencia_nunca_e_forte(self) -> None:
        c = self.novo(sinais_evidencia=(
            "explicita_na_fonte", "excerto_direto", "fonte_primaria",
            "inferencia"))
        self.assertNotEqual(c.forca_evidencia, "forte")

    def test_historico_observado_e_sempre_fraca(self) -> None:
        c = self.novo(sinais_evidencia=(
            "explicita_na_fonte", "excerto_direto", "fonte_primaria",
            "historico_observado"))
        self.assertEqual(c.forca_evidencia, "fraca")

    def test_sem_sinais_e_fraca(self) -> None:
        self.assertEqual(self.novo().forca_evidencia, "fraca")

    def test_sinal_desconhecido_e_recusado(self) -> None:
        with self.assertRaises(ErroCandidato):
            self.novo(sinais_evidencia=("confianca_do_modelo",))

    def test_nenhum_nivel_aprova(self) -> None:
        """A força é informativa: um candidato forte continua a_rever."""
        c = self.novo(sinais_evidencia=(
            "explicita_na_fonte", "excerto_direto", "fonte_primaria"))
        self.assertEqual(c.forca_evidencia, "forte")
        self.assertEqual(c.estado, "a_rever")


class Dedupe(Base):
    def test_a_chave_e_deterministica(self) -> None:
        self.assertEqual(self.novo().dedupe_key, self.novo().dedupe_key)

    def test_a_chave_ignora_caso_acentos_e_espacos(self) -> None:
        a = self.novo(afirmacao="As devoluções são aceites até 30 dias.")
        b = self.novo(afirmacao="  as DEVOLUCOES   são aceites até 30 dias. ")
        self.assertEqual(a.dedupe_key, b.dedupe_key)

    def test_reinsercao_devolve_o_existente_sem_criar_outro(self) -> None:
        con = self.abrir()
        primeiro, criado = registo.inserir(con, self.novo())
        self.assertTrue(criado)
        segundo, criado = registo.inserir(con, self.novo())
        self.assertFalse(criado)
        self.assertEqual(segundo.id, primeiro.id)
        self.assertEqual(len(registo.listar(con)), 1)

    def test_reinsercao_com_fonte_nova_nao_altera_o_existente(self) -> None:
        """A fonte não entra na chave: uma redescoberta do mesmo trecho noutra
        página é a mesma afirmação, e a V1 não a reescreve."""
        con = self.abrir()
        registo.inserir(con, self.novo(fonte_url="https://loja.example/a"))
        existente, criado = registo.inserir(
            con, self.novo(fonte_url="https://loja.example/b"))
        self.assertFalse(criado)
        self.assertEqual(existente.fonte_url, "https://loja.example/a")

    def test_reinsercao_sobre_rejeitado_nao_o_ressuscita(self) -> None:
        """Ressuscitar um rejeitado é uma decisão humana, não da descoberta."""
        con = self.abrir()
        primeiro, _ = registo.inserir(con, self.novo())
        revisao.rejeitar(con, primeiro.id, por="Ana", nota="já não é assim")
        existente, criado = registo.inserir(con, self.novo())
        self.assertFalse(criado)
        self.assertEqual(existente.estado, "rejeitado")
        self.assertEqual(existente.revisto_por, "Ana")

    def test_reinsercao_sobre_editado_devolve_o_editado(self) -> None:
        """A chave fica com o texto original de propósito: redescobrir esse
        texto devolve o candidato já revisto, em vez de criar um duplicado."""
        con = self.abrir()
        primeiro, _ = registo.inserir(con, self.novo())
        revisao.editar(con, primeiro.id, texto="Até 14 dias, sem custos.",
                       por="Ana")
        existente, criado = registo.inserir(con, self.novo())
        self.assertFalse(criado)
        self.assertEqual(existente.id, primeiro.id)
        self.assertEqual(existente.estado, "editado")
        self.assertEqual(existente.afirmacao, "Até 14 dias, sem custos.")


class IsolamentoPorLoja(Base):
    def test_cada_loja_tem_a_sua_base(self) -> None:
        a = registo.caminho_da_loja("loja-a", criar=False)
        b = registo.caminho_da_loja("loja-b", criar=False)
        self.assertEqual(a, self.estado / "loja-a" / "descoberta.db")
        self.assertEqual(b, self.estado / "loja-b" / "descoberta.db")

    def test_o_mesmo_conhecimento_em_duas_lojas_fica_separado(self) -> None:
        con_a, con_b = self.abrir("loja-a"), self.abrir("loja-b")
        a, _ = registo.inserir(con_a, self.novo("loja-a"))
        b, _ = registo.inserir(con_b, self.novo("loja-b"))
        self.assertNotEqual(a.id, b.id)
        self.assertNotEqual(a.dedupe_key, b.dedupe_key)
        self.assertEqual([c.id for c in registo.listar(con_a)], [a.id])
        self.assertEqual([c.id for c in registo.listar(con_b)], [b.id])

    def test_a_marca_de_dono_guarda_a_pasta_de_estado(self) -> None:
        """A guarda é a do núcleo: duas raízes com o mesmo nome de pasta não
        podem partilhar estado -- e a descoberta herda-a por usar
        pasta_de_estado()."""
        registo.caminho_da_loja("loja-a")
        outra_raiz = Path(self.tmp.name) / "outro-sitio" / "loja-a"
        outra_raiz.mkdir(parents=True)
        with self.assertRaises(SystemExit):
            nucleo.config.pasta_de_estado(outra_raiz)


class Persistencia(Base):
    def test_sobrevive_a_reabertura(self) -> None:
        caminho = registo.caminho_da_loja("loja-a")
        con = registo.abrir_db(caminho)
        c, _ = registo.inserir(con, self.novo(sinais_evidencia=(
            "explicita_na_fonte", "excerto_direto")))
        revisao.aprovar(con, c.id, por="Ana", nota="confirmado com a loja")
        con.close()

        con2 = registo.abrir_db(caminho)
        self.addCleanup(con2.close)
        lido = registo.obter(con2, c.id)
        self.assertIsNotNone(lido)
        self.assertEqual(lido.id, c.id)
        self.assertEqual(lido.dedupe_key, c.dedupe_key)
        self.assertEqual(lido.afirmacao, c.afirmacao)
        self.assertEqual(lido.afirmacao_original, c.afirmacao_original)
        self.assertEqual(lido.estado, "aprovado")
        self.assertEqual(lido.revisto_por, "Ana")
        self.assertEqual(lido.nota_revisao, "confirmado com a loja")
        self.assertTrue(lido.revisto_em.endswith("Z"))
        self.assertEqual(lido.sinais_evidencia,
                         ("excerto_direto", "explicita_na_fonte"))

    def test_abertura_para_leitura_nao_escreve(self) -> None:
        caminho = registo.caminho_da_loja("loja-a")
        con = registo.abrir_db(caminho)
        registo.inserir(con, self.novo())
        con.close()
        ro = registo.abrir_db_para_leitura(caminho)
        self.addCleanup(ro.close)
        self.assertEqual(len(registo.listar(ro)), 1)
        with self.assertRaises(sqlite3.OperationalError):
            ro.execute("INSERT INTO meta (chave, valor) VALUES ('x', 'y')")

    def test_leitura_de_base_inexistente_falha_com_explicacao(self) -> None:
        caminho = registo.caminho_da_loja("loja-a", criar=False)
        with self.assertRaises(ErroCandidato):
            registo.abrir_db_para_leitura(caminho)
        self.assertFalse(caminho.is_file())  # e não a criou

    def test_criacao_e_idempotente_e_o_esquema_fica_marcado(self) -> None:
        caminho = registo.caminho_da_loja("loja-a")
        for _ in range(3):
            con = registo.abrir_db(caminho)
            con.close()
        con = registo.abrir_db(caminho)
        self.addCleanup(con.close)
        self.assertEqual(registo._versao_do_esquema(con), registo.SCHEMA_VERSAO)

    def test_base_mais_nova_que_o_codigo_e_recusada(self) -> None:
        caminho = registo.caminho_da_loja("loja-a")
        con = registo.abrir_db(caminho)
        con.execute("UPDATE meta SET valor = '99' WHERE chave = 'esquema'")
        con.commit()
        con.close()
        with self.assertRaises(ErroEsquema):
            registo.abrir_db(caminho)

    def test_json_estragado_na_base_nao_entra_no_dominio(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        con.execute("UPDATE candidatos SET sinais_evidencia = 'não é json' "
                    "WHERE id = ?", (c.id,))
        con.commit()
        with self.assertRaises(ErroCandidato):
            registo.obter(con, c.id)


class RevisaoHumana(Base):
    def test_aprovar(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        revisto = revisao.aprovar(con, c.id, por="Ana Ramos")
        self.assertEqual(revisto.estado, "aprovado")
        self.assertEqual(revisto.revisto_por, "Ana Ramos")
        self.assertTrue(revisto.revisto_em.endswith("Z"))

    def test_aprovar_exige_quem(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        with self.assertRaises(ErroCandidato):
            revisao.aprovar(con, c.id, por="  ")

    def test_editar_exige_quem_e_texto(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        with self.assertRaises(ErroCandidato):
            revisao.editar(con, c.id, texto="Outro texto.", por="")
        with self.assertRaises(ErroCandidato):
            revisao.editar(con, c.id, texto="  ", por="Ana")

    def test_rejeitar_exige_quem(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        with self.assertRaises(ErroCandidato):
            revisao.rejeitar(con, c.id, por="")

    def test_perguntar_exige_quem(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        with self.assertRaises(ErroCandidato):
            revisao.perguntar(con, c.id, por="")
        revisto = revisao.perguntar(con, c.id, por="Ana",
                                    nota="confirmar o prazo com a loja")
        self.assertEqual(revisto.estado, "perguntar")
        self.assertEqual(revisto.nota_revisao, "confirmar o prazo com a loja")

    def test_edicao_preserva_o_original_e_o_id(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        revisto = revisao.editar(con, c.id, texto="Até 14 dias.", por="Ana")
        self.assertEqual(revisto.id, c.id)
        self.assertEqual(revisto.dedupe_key, c.dedupe_key)
        self.assertEqual(revisto.estado, "editado")
        self.assertEqual(revisto.afirmacao, "Até 14 dias.")
        self.assertEqual(revisto.afirmacao_original,
                         "As devoluções são aceites até 30 dias.")

    def test_editar_com_o_mesmo_texto_e_aprovar_mal_chamado(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        with self.assertRaises(ErroCandidato):
            revisao.editar(con, c.id, texto=c.afirmacao, por="Ana")

    def test_decisao_sobre_inexistente_falha(self) -> None:
        con = self.abrir()
        for acao in (revisao.aprovar, revisao.rejeitar, revisao.perguntar):
            with self.subTest(acao=acao.__name__):
                with self.assertRaises(ErroCandidato):
                    acao(con, "kc_" + "f" * 32, por="Ana")

    def test_uma_decisao_tomada_nao_se_reescreve(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        revisao.aprovar(con, c.id, por="Ana")
        for acao in (revisao.aprovar, revisao.rejeitar, revisao.perguntar):
            with self.subTest(acao=acao.__name__):
                with self.assertRaises(ErroCandidato):
                    acao(con, c.id, por="Outra pessoa")


class SemAprovacaoEmMassa(Base):
    """Decisão congelada da V1: não existe --aprovar-tudo, --bulk, nem helper
    interno que decida por mais do que um candidato de cada vez. POLICY
    incluída -- não há exceção por tipo nem por força de evidência."""

    def test_nao_ha_funcao_de_aprovacao_em_lote(self) -> None:
        for nome in dir(revisao):
            self.assertNotIn("tudo", nome.lower())
            self.assertNotIn("bulk", nome.lower())
            self.assertNotIn("lote", nome.lower())

    def test_as_decisoes_recebem_um_so_id(self) -> None:
        import inspect
        for nome in ("aprovar", "rejeitar", "perguntar", "editar"):
            with self.subTest(funcao=nome):
                parametros = inspect.signature(getattr(revisao, nome)).parameters
                self.assertIn("id", parametros)
                self.assertNotIn("ids", parametros)
                for p in parametros.values():
                    self.assertIsNot(p.kind, inspect.Parameter.VAR_POSITIONAL)

    def test_a_cli_nao_tem_opcao_de_massa(self) -> None:
        for opcao in ("--aprovar-tudo", "--aprovar-confianca-alta", "--bulk"):
            with self.subTest(opcao=opcao):
                with self.assertRaises(SystemExit):
                    criar_loja.main(
                        ["--candidatos", "--loja", "loja-a", opcao])

    def test_rever_exige_um_id_concreto(self) -> None:
        with self.assertRaises(SystemExit):
            criar_loja.main(["--rever", "--loja", "loja-a"])


class CLI(Base):
    def _correr(self, argv: list[str]) -> tuple[int, str]:
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            codigo = criar_loja.main(argv)
        return codigo, saida.getvalue()

    def test_candidatos_sem_base_nao_cria_nada(self) -> None:
        codigo, texto = self._correr(["--candidatos", "--loja", "loja-a"])
        self.assertEqual(codigo, 0)
        self.assertIn("ainda não há base", texto)
        self.assertFalse(
            registo.caminho_da_loja("loja-a", criar=False).is_file())

    def test_candidatos_lista_o_que_ha(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo(topico="devolucoes"))
        con.close()
        codigo, texto = self._correr(["--candidatos", "--loja", "loja-a"])
        self.assertEqual(codigo, 0)
        self.assertIn(c.id, texto)
        self.assertIn("a_rever", texto)

    def test_rever_aprova_com_por(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        con.close()
        codigo, _ = self._correr(
            ["--rever", c.id, "--loja", "loja-a", "--acao", "aprovar",
             "--por", "Ana Ramos"])
        self.assertEqual(codigo, 0)
        con2 = self.abrir()
        self.assertEqual(registo.obter(con2, c.id).estado, "aprovado")

    def test_rever_sem_por_recusa(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        con.close()
        codigo, texto = self._correr(
            ["--rever", c.id, "--loja", "loja-a", "--acao", "aprovar"])
        self.assertEqual(codigo, 2)
        self.assertIn("--por", texto)
        con2 = self.abrir()
        self.assertEqual(registo.obter(con2, c.id).estado, "a_rever")

    def test_rever_com_acao_desconhecida_recusa(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        con.close()
        codigo, _ = self._correr(
            ["--rever", c.id, "--loja", "loja-a", "--acao", "publicar",
             "--por", "Ana"])
        self.assertEqual(codigo, 2)

    def test_rever_inexistente_falha_sem_escrever(self) -> None:
        self.abrir().close()
        codigo, texto = self._correr(
            ["--rever", "kc_" + "f" * 32, "--loja", "loja-a",
             "--acao", "aprovar", "--por", "Ana"])
        self.assertEqual(codigo, 1)
        self.assertIn("Recusado", texto)


class SemRedeSemModelo(Base):
    """A M1 é domínio + persistência + revisão: corre com a internet desligada
    e sem chave nenhuma, e não pode ganhar dependências de fornecedores."""

    # Nomes de fornecedores não podem aparecer em lado nenhum do pacote --
    # nem em código, nem em comentários: a decisão é provider-agnostic.
    FORNECEDORES = ("anthropic", "openai", "haiku", "gpt", "claude")
    # E nenhum import pode ser de rede.
    IMPORTS_DE_REDE = ("httpx", "requests", "urllib", "socket", "aiohttp")

    def test_o_pacote_nao_importa_rede_nem_modelo(self) -> None:
        import re as _re
        pasta = Path(__file__).parent / "descoberta"
        for ficheiro in pasta.glob("*.py"):
            with self.subTest(ficheiro=ficheiro.name):
                texto = ficheiro.read_text(encoding="utf-8")
                for nome in self.FORNECEDORES:
                    self.assertNotIn(nome, texto.lower(),
                                     f"{nome} mencionado em {ficheiro.name}")
                for linha in texto.splitlines():
                    if _re.match(r"\s*(import|from)\s", linha):
                        for modulo in self.IMPORTS_DE_REDE:
                            self.assertNotIn(modulo, linha,
                                             f"{linha} em {ficheiro.name}")

    def test_os_modulos_importam_sem_credenciais(self) -> None:
        """Num processo limpo, com um ambiente sem chaves nenhumas."""
        import os
        import subprocess
        import sys
        resultado = subprocess.run(
            [sys.executable, "-c",
             "import descoberta.candidatos, descoberta.registo, descoberta.revisao"],
            env={"PATH": os.environ.get("PATH", ""), "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")},
            capture_output=True, text=True)
        self.assertEqual(resultado.returncode, 0, resultado.stderr)


if __name__ == "__main__":
    unittest.main()
