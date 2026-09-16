"""A fundação da Knowledge Discovery V1 (M1): candidatos, persistência, revisão.

Corre da raiz do repositório, sem rede, sem credenciais, sem modelo:

    python -m unittest test_descoberta -v

Cada teste trabalha numa pasta descartável com o ESTADO do núcleo apontado
para lá: nada aqui toca em estado/ nem em lojas/ do repositório.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import shutil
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

    def test_fonte_alterada_nunca_e_forte(self) -> None:
        """A fonte deixou de ser a fonte que foi lida: o excerto já não se
        confirma onde se leu. Regra determinística: fonte_alterada limita a
        moderada, como conflito e inferência."""
        c = self.novo(sinais_evidencia=(
            "explicita_na_fonte", "excerto_direto", "fonte_primaria",
            "fonte_alterada"))
        self.assertEqual(c.forca_evidencia, "moderada")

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


class CamposDerivadosNaoSeDeclaram(Base):
    """A força e a dedupe_key derivam dos campos canónicos: o limite de
    escrita recalcula-as e recusa divergências. Quem as escreve à mão está a
    mentir sobre a evidência, ou a tentar fugir à idempotência."""

    def test_forca_forte_forjada_sobre_sinais_fracos_e_recusada(self) -> None:
        c = self.novo(sinais_evidencia=("historico_observado",))
        self.assertEqual(c.forca_evidencia, "fraca")
        c.forca_evidencia = "forte"
        with self.assertRaises(ErroCandidato):
            registo.inserir(self.abrir(), c)

    def test_dedupe_key_com_formato_valido_mas_semantica_errada_e_recusada(
            self) -> None:
        c = self.novo()
        c.dedupe_key = hashlib.sha256(b"outra coisa qualquer").hexdigest()
        with self.assertRaises(ErroCandidato):
            registo.inserir(self.abrir(), c)

    def test_candidato_editado_revalida_contra_a_afirmacao_original(
            self) -> None:
        """A chave fica com o texto que originou o candidato: depois de uma
        edição, a leitura (que revalida) continua a aceitá-lo, e a chave não
        bate com a afirmação revista."""
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        revisao.editar(con, c.id, texto="Até 14 dias, sem custos.", por="Ana")
        lido = registo.obter(con, c.id)
        self.assertEqual(lido.estado, "editado")
        self.assertEqual(
            lido.dedupe_key,
            candidatos.chave_dedupe(lido.loja, lido.tipo, lido.topico,
                                    lido.afirmacao_original))
        self.assertNotEqual(
            lido.dedupe_key,
            candidatos.chave_dedupe(lido.loja, lido.tipo, lido.topico,
                                    lido.afirmacao))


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

    def test_mesma_politica_e_mesmas_condicoes_faz_dedupe(self) -> None:
        a = self.novo(tipo="POLICY", condicoes="só com talão de compra",
                      excecoes="exceto artigos personalizados")
        b = self.novo(tipo="POLICY", condicoes="  SÓ com talao de compra ",
                      excecoes="exceto artigos personalizados")
        self.assertEqual(a.dedupe_key, b.dedupe_key)

    def test_mesma_afirmacao_com_condicoes_diferentes_sao_dois_candidatos(
            self) -> None:
        """«Trocas aceites» e «trocas aceites, só em saldos» não são a mesma
        política: o segundo não pode desaparecer em silêncio."""
        con = self.abrir()
        a, _ = registo.inserir(con, self.novo(tipo="POLICY",
                                              condicoes="em qualquer altura"))
        b, criado = registo.inserir(con, self.novo(tipo="POLICY",
                                                   condicoes="só em saldos"))
        self.assertTrue(criado)
        self.assertNotEqual(a.id, b.id)
        self.assertEqual(len(registo.listar(con)), 2)

    def test_mesma_afirmacao_com_excecoes_diferentes_sao_dois_candidatos(
            self) -> None:
        con = self.abrir()
        a, _ = registo.inserir(con, self.novo(tipo="POLICY"))
        b, criado = registo.inserir(
            con, self.novo(tipo="POLICY",
                           excecoes="exceto artigos personalizados"))
        self.assertTrue(criado)
        self.assertNotEqual(a.id, b.id)
        self.assertEqual(len(registo.listar(con)), 2)

    def test_orientacao_ao_cliente_nao_entra_na_chave(self) -> None:
        """Decisão documentada: a orientação ao cliente é a formulação da
        mesma afirmação para fora, não conhecimento distinto. Entrar na chave
        tornava a dedupe instável (uma reformulação de tom criava duplicado)
        sem separar nada que a revisão humana precisasse de separar."""
        a = self.novo(orientacao_cliente="Diz ao cliente que tem 30 dias.")
        b = self.novo(orientacao_cliente="Informa que o prazo é de 30 dias.")
        self.assertEqual(a.dedupe_key, b.dedupe_key)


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

    def test_candidato_de_outra_loja_e_recusado_nesta_base(self) -> None:
        """O invariante central: a base da loja A não aceita um candidato que
        diz ser da loja B, venha ele de onde vier -- não depende da CLI."""
        con = self.abrir("loja-a")
        with self.assertRaises(ErroCandidato):
            registo.inserir(con, self.novo("loja-b"))
        self.assertEqual(registo.listar(con), [])

    def test_base_copiada_para_a_pasta_de_outra_loja_nao_abre(self) -> None:
        """A dona fica registada em meta.loja: uma base copiada à mão para a
        pasta errada falha em claro na abertura, em vez de se ler como se
        fosse daqui."""
        origem = registo.caminho_da_loja("loja-a")
        con = registo.abrir_db(origem)
        registo.inserir(con, self.novo("loja-a"))
        con.close()
        destino = registo.caminho_da_loja("loja-b", criar=False)
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(origem, destino)
        with self.assertRaises(ErroCandidato):
            registo.abrir_db(destino)

    def test_linha_de_outra_loja_na_base_e_detetada_na_leitura(self) -> None:
        """Corrupção manual: uma linha que diz ser de outra loja não se
        devolve como se estivesse tudo bem."""
        con = self.abrir("loja-a")
        c, _ = registo.inserir(con, self.novo("loja-a"))
        con.execute("UPDATE candidatos SET loja = 'loja-b' WHERE id = ?",
                    (c.id,))
        con.commit()
        with self.assertRaises(ErroCandidato):
            registo.listar(con)
        with self.assertRaises(ErroCandidato):
            registo.obter(con, c.id)

    def test_duas_lojas_legitimas_continuam_isoladas_depois_das_guardas(
            self) -> None:
        """As guardas não podem atrapalhar o caso normal: cada loja escreve e
        lê a sua base, e nenhuma vê a da outra."""
        con_a, con_b = self.abrir("loja-a"), self.abrir("loja-b")
        a, criado_a = registo.inserir(con_a, self.novo("loja-a"))
        b, criado_b = registo.inserir(con_b, self.novo("loja-b"))
        self.assertTrue(criado_a)
        self.assertTrue(criado_b)
        self.assertEqual([c.id for c in registo.listar(con_a)], [a.id])
        self.assertEqual([c.id for c in registo.listar(con_b)], [b.id])
        revisao.aprovar(con_b, b.id, por="Ana")
        self.assertEqual(registo.obter(con_b, b.id).estado, "aprovado")
        self.assertEqual(registo.obter(con_a, a.id).estado, "a_rever")

    def test_nome_de_loja_nao_escapa_a_pasta_de_estado(self) -> None:
        """`..` e afins não chegam a compor caminho nenhum: o nome passa pelo
        mínimo do núcleo, como qualquer outra entrada."""
        for nome in ("..", ".", "a/b", "a\\b", ""):
            with self.subTest(nome=nome):
                with self.assertRaises(SystemExit):
                    registo.caminho_da_loja(nome, criar=False)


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

    def test_base_mais_nova_sai_intacta_da_tentativa_de_abertura(self) -> None:
        """A versão lê-se antes de criar o que quer que seja: uma base do
        futuro não pode ser alterada pelo código antigo antes da recusa."""
        caminho = registo.caminho_da_loja("loja-a")
        con = registo.abrir_db(caminho)
        registo.inserir(con, self.novo())
        con.execute("UPDATE meta SET valor = '99' WHERE chave = 'esquema'")
        con.commit()
        con.close()
        antes = caminho.read_bytes()
        with self.assertRaises(ErroEsquema):
            registo.abrir_db(caminho)
        self.assertEqual(caminho.read_bytes(), antes)
        ro = registo.abrir_db_para_leitura(caminho)
        self.addCleanup(ro.close)
        tabelas = {l[0] for l in ro.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'")}
        self.assertEqual(tabelas, {"meta", "candidatos"})

    def test_degrau_de_migracao_em_falta_e_recusado_sem_escrever(self) -> None:
        """Se a base precisa de uma migração que não está em _MIGRACOES, não
        se escreve a versão final por cima: falha, e a base fica como estava."""
        caminho = registo.caminho_da_loja("loja-a")
        con = registo.abrir_db(caminho)
        con.close()
        antes = caminho.read_bytes()
        # Simula código que conhece uma versão 3 sem ter o degrau 2 → 3.
        with patch.object(registo, "SCHEMA_VERSAO", 3):
            with self.assertRaises(ErroEsquema):
                registo.abrir_db(caminho)
        self.assertEqual(caminho.read_bytes(), antes)
        ro = registo.abrir_db_para_leitura(caminho)
        self.addCleanup(ro.close)
        self.assertEqual(registo._versao_do_esquema(ro), 2)

    def test_linha_com_tipo_invalido_na_base_falha_em_claro(self) -> None:
        """A leitura revalida o domínio: uma linha corrompida à mão não entra
        no domínio como se fosse válida."""
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        con.execute("UPDATE candidatos SET tipo = 'TONE' WHERE id = ?", (c.id,))
        con.commit()
        with self.assertRaises(ErroCandidato):
            registo.obter(con, c.id)

    def test_linha_com_forca_incoerente_na_base_falha_em_claro(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())  # sem sinais: fraca
        con.execute("UPDATE candidatos SET forca_evidencia = 'forte' "
                    "WHERE id = ?", (c.id,))
        con.commit()
        with self.assertRaises(ErroCandidato):
            registo.listar(con)

    def test_json_estragado_na_base_nao_entra_no_dominio(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        con.execute("UPDATE candidatos SET sinais_evidencia = 'não é json' "
                    "WHERE id = ?", (c.id,))
        con.commit()
        with self.assertRaises(ErroCandidato):
            registo.obter(con, c.id)


class BaseVaziaOuEstranha(Base):
    """Um ficheiro sem schema utilizável é uma base nova, não uma «versão 0»
    a precisar de uma migração que não existe. Mas essa graça tem limite:
    uma estrutura que não é a nossa -- ou um ficheiro que nem SQLite é --
    falha em claro, porque criar por cima podia cobrir dados de alguém."""

    def test_ficheiro_de_zero_bytes_abre_como_base_nova(self) -> None:
        caminho = registo.caminho_da_loja("loja-a")
        caminho.write_bytes(b"")
        con = registo.abrir_db(caminho)  # sem o falso «migração 0→1 em falta»
        self.addCleanup(con.close)
        self.assertEqual(registo._versao_do_esquema(con), registo.SCHEMA_VERSAO)
        self.assertEqual(registo._valor_meta(con, "loja"), "loja-a")
        _, criado = registo.inserir(con, self.novo())
        self.assertTrue(criado)

    def test_sqlite_valido_sem_tabelas_abre_como_base_nova(self) -> None:
        caminho = registo.caminho_da_loja("loja-a")
        con = sqlite3.connect(caminho)
        con.execute("CREATE TABLE temporaria (x)")
        con.execute("DROP TABLE temporaria")
        con.commit()
        con.execute("VACUUM")
        con.close()
        self.assertGreater(caminho.stat().st_size, 0)  # SQLite válido, vazio
        con = registo.abrir_db(caminho)
        self.addCleanup(con.close)
        self.assertEqual(registo._versao_do_esquema(con), registo.SCHEMA_VERSAO)

    def test_estrutura_desconhecida_nao_e_tratada_como_base_nova(self) -> None:
        caminho = registo.caminho_da_loja("loja-a")
        con = sqlite3.connect(caminho)
        con.execute("CREATE TABLE outra_coisa (dados TEXT)")
        con.execute("INSERT INTO outra_coisa VALUES ('não é nosso')")
        con.commit()
        con.close()
        antes = caminho.read_bytes()
        with self.assertRaises(ErroEsquema) as ctx:
            registo.abrir_db(caminho)
        self.assertNotIn("migração", str(ctx.exception))  # não é o erro falso
        self.assertEqual(caminho.read_bytes(), antes)  # e não lhe tocou

    def test_ficheiro_que_nem_sqlite_e_falha_em_claro_sem_lhe_tocar(
            self) -> None:
        caminho = registo.caminho_da_loja("loja-a")
        caminho.write_bytes(b"isto nao e uma base sqlite" * 100)
        antes = caminho.read_bytes()
        with self.assertRaises(ErroEsquema):
            registo.abrir_db(caminho)
        self.assertEqual(caminho.read_bytes(), antes)

    def test_meta_sem_versao_de_esquema_e_estrutura_desconhecida(self) -> None:
        caminho = registo.caminho_da_loja("loja-a")
        con = sqlite3.connect(caminho)
        con.execute("CREATE TABLE meta (chave TEXT PRIMARY KEY, valor TEXT)")
        con.execute("CREATE TABLE candidatos (id TEXT)")
        con.commit()
        con.close()
        with self.assertRaises(ErroEsquema):
            registo.abrir_db(caminho)


# O schema exato do commit 882df47 (a versão 1 real): as mesmas colunas pela
# mesma ordem, sem os CHECKs, sem meta.loja. Não se falsifica com o CREATE
# atual -- o teste da migração tem de partir da v1 verdadeira.
_SQL_V1 = """
CREATE TABLE meta (chave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE candidatos (
    id                 TEXT PRIMARY KEY,
    dedupe_key         TEXT NOT NULL UNIQUE,
    loja               TEXT NOT NULL,
    tipo               TEXT NOT NULL,
    categoria          TEXT NOT NULL DEFAULT '',
    topico             TEXT NOT NULL DEFAULT '',
    afirmacao          TEXT NOT NULL,
    afirmacao_original TEXT NOT NULL DEFAULT '',
    orientacao_cliente TEXT NOT NULL DEFAULT '',
    condicoes          TEXT NOT NULL DEFAULT '',
    excecoes           TEXT NOT NULL DEFAULT '',
    fonte_url          TEXT NOT NULL DEFAULT '',
    fonte_excerto      TEXT NOT NULL DEFAULT '',
    fonte_hash         TEXT NOT NULL DEFAULT '',
    fonte_tipo         TEXT NOT NULL DEFAULT '',
    forca_evidencia    TEXT NOT NULL DEFAULT '',
    sinais_evidencia   TEXT NOT NULL DEFAULT '[]',
    estado             TEXT NOT NULL,
    conflito_com       TEXT NOT NULL DEFAULT '',
    campo_ficha        TEXT NOT NULL DEFAULT '',
    criado_em          TEXT NOT NULL,
    revisto_em         TEXT NOT NULL DEFAULT '',
    revisto_por        TEXT NOT NULL DEFAULT '',
    nota_revisao       TEXT NOT NULL DEFAULT '',
    materializado_em   TEXT NOT NULL DEFAULT ''
);
CREATE INDEX candidatos_estado ON candidatos (estado);
"""


class Migracao1Para2(Base):
    """Uma base v1 (criada por 882df47, sem CHECKs nem meta.loja) aberta por
    este código é migrada para a versão 2: dados intactos, constraints novas
    a valer de facto, meta coerente. E a migração é tudo-ou-nada: uma linha
    que viole um invariante v2 aborta tudo e deixa a base v1 como estava."""

    def _gravar_v1(self, *candidatos: Candidato, loja: str = "loja-a") -> Path:
        """Uma base v1 real, escrita por SQL direto sobre o schema de 882df47
        -- a v1 não tinha os CHECKs, por isso aceita o que a v2 recusa."""
        caminho = registo.caminho_da_loja(loja)
        con = sqlite3.connect(caminho)
        con.executescript(_SQL_V1)
        con.execute("INSERT INTO meta (chave, valor) VALUES ('esquema', '1')")
        colunas = ", ".join(registo._COLUNAS)
        for c in candidatos:
            con.execute(
                f"INSERT INTO candidatos ({colunas}) VALUES ("
                + ", ".join("?" for _ in registo._COLUNAS) + ")",
                tuple(getattr(c, col) if col != "sinais_evidencia"
                      else registo._sinais_para_json(c.sinais_evidencia)
                      for col in registo._COLUNAS),
            )
        con.commit()
        con.close()
        return caminho

    def _aprovado_na_v1(self) -> Candidato:
        """Um candidato revisto gravado pela v1: autoria presente, mas sem
        nenhum CHECK a impô-la -- era o Python que garantia."""
        c = self.novo(topico="trocas", afirmacao="As trocas são aceites.")
        c.estado = "aprovado"
        c.revisto_por = "Ana"
        c.revisto_em = "2026-09-16T10:00:00Z"
        c.nota_revisao = "confirmado com a loja"
        return c

    def test_migracao_preserva_dados_e_marca_a_versao_2(self) -> None:
        a_rever = self.novo(sinais_evidencia=("explicita_na_fonte",
                                              "excerto_direto"))
        revisto = self._aprovado_na_v1()
        caminho = self._gravar_v1(a_rever, revisto)
        con = registo.abrir_db(caminho)
        self.addCleanup(con.close)
        self.assertEqual(registo._versao_do_esquema(con), 2)
        self.assertEqual(registo._valor_meta(con, "loja"), "loja-a")
        lidos = {c.id: c for c in registo.listar(con)}
        self.assertEqual(set(lidos), {a_rever.id, revisto.id})
        novo_lido = lidos[a_rever.id]
        self.assertEqual(novo_lido.dedupe_key, a_rever.dedupe_key)
        self.assertEqual(novo_lido.estado, "a_rever")
        self.assertEqual(novo_lido.forca_evidencia, "moderada")
        self.assertEqual(novo_lido.sinais_evidencia,
                         ("excerto_direto", "explicita_na_fonte"))
        self.assertEqual(novo_lido.revisto_por, "")
        revisto_lido = lidos[revisto.id]
        self.assertEqual(revisto_lido.dedupe_key, revisto.dedupe_key)
        self.assertEqual(revisto_lido.estado, "aprovado")  # não ressuscita
        self.assertEqual(revisto_lido.revisto_por, "Ana")  # não reescreve
        self.assertEqual(revisto_lido.revisto_em, "2026-09-16T10:00:00Z")
        self.assertEqual(revisto_lido.nota_revisao, "confirmado com a loja")

    def test_os_checks_passam_a_existir_de_facto(self) -> None:
        caminho = self._gravar_v1(self.novo())
        con = registo.abrir_db(caminho)
        self.addCleanup(con.close)
        schema = con.execute(
            "SELECT sql FROM sqlite_master WHERE name = 'candidatos'"
        ).fetchone()[0]
        self.assertIn("CHECK", schema)
        (c,) = registo.listar(con)
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("UPDATE candidatos SET estado = 'publicado' "
                        "WHERE id = ?", (c.id,))
        con.rollback()
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("UPDATE candidatos SET estado = 'aprovado' "
                        "WHERE id = ?", (c.id,))  # revisto sem autoria
        con.rollback()

    def test_reabrir_uma_v2_e_idempotente(self) -> None:
        original = self.novo()
        caminho = self._gravar_v1(original)
        registo.abrir_db(caminho).close()
        for _ in range(2):
            con = registo.abrir_db(caminho)
            self.assertEqual(registo._versao_do_esquema(con), 2)
            lido = registo.obter(con, original.id)
            self.assertEqual(lido.dedupe_key, original.dedupe_key)
            con.close()

    def test_linha_incompativel_aborta_e_a_base_fica_intacta(self) -> None:
        """A v1 deixava gravar (por SQL à mão) um revisto sem autoria; a v2
        não admite essa linha. A migração aborta inteira: nada de meio
        migrado, nada de linhas silenciadas."""
        bom = self.novo()
        mau = self.novo(topico="trocas", afirmacao="As trocas são aceites.")
        mau.estado = "aprovado"  # sem revisto_por nem revisto_em
        caminho = self._gravar_v1(bom, mau)
        antes = caminho.read_bytes()
        with self.assertRaises(ErroEsquema) as ctx:
            registo.abrir_db(caminho)
        self.assertIn(mau.id, str(ctx.exception))
        self.assertEqual(caminho.read_bytes(), antes)  # rollback integral
        ro = registo.abrir_db_para_leitura(caminho)
        self.addCleanup(ro.close)
        self.assertEqual(registo._versao_do_esquema(ro), 1)  # continua v1
        schema = ro.execute(
            "SELECT sql FROM sqlite_master WHERE name = 'candidatos'"
        ).fetchone()[0]
        self.assertNotIn("CHECK", schema)  # e com o schema antigo
        self.assertEqual(
            ro.execute("SELECT COUNT(*) FROM candidatos").fetchone()[0], 2)

    def test_linha_com_dominio_invalido_na_v1_aborta_a_migracao(self) -> None:
        """Força incoerente com os sinais: inválida em qualquer versão, e a
        migração não a copia para o schema novo como se fosse válida."""
        c = self.novo()
        c.forca_evidencia = "forte"  # sem sinais que a deem
        caminho = self._gravar_v1(c)
        antes = caminho.read_bytes()
        with self.assertRaises((ErroEsquema, ErroCandidato)):
            registo.abrir_db(caminho)
        self.assertEqual(caminho.read_bytes(), antes)


class CandidatoNovoNaInsercao(Base):
    """O boundary que a M2 vai usar: inserir() é só para candidatos novos.
    `a_rever`, sem autoria, sem revisão, sem edição pré-aplicadas -- um
    candidato já decidido não entra por aqui, passa pelo fluxo de revisão.
    A regra não vive no validar(): a leitura continua a reconstruir da base
    linhas já revistas."""

    def test_inserir_recusa_candidato_ja_aprovado(self) -> None:
        con = self.abrir()
        c = self.novo()
        c.estado = "aprovado"
        c.revisto_por = "Ana"
        c.revisto_em = "2026-09-16T10:00:00Z"
        with self.assertRaises(ErroCandidato):
            registo.inserir(con, c)
        self.assertEqual(registo.listar(con), [])

    def test_inserir_recusa_revisao_preenchida_mesmo_a_rever(self) -> None:
        for campo, valor in (("revisto_por", "Ana"),
                             ("revisto_em", "2026-09-16T10:00:00Z"),
                             ("nota_revisao", "visto de passagem"),
                             ("materializado_em", "2026-09-16T10:00:00Z")):
            with self.subTest(campo=campo):
                c = self.novo()
                setattr(c, campo, valor)
                with self.assertRaises(ErroCandidato):
                    registo.inserir(self.abrir(), c)

    def test_inserir_recusa_candidato_ja_editado(self) -> None:
        """afirmacao_original diferente da afirmação é marca de uma edição já
        aplicada -- e edição é uma decisão, não nasce no insert."""
        c = self.novo()
        c.afirmacao_original = "O texto original, antes da edição."
        c.dedupe_key = candidatos.chave_dedupe(c.loja, c.tipo, c.topico,
                                               c.afirmacao_original)
        with self.assertRaises(ErroCandidato):
            registo.inserir(self.abrir(), c)

    def test_candidato_novo_entra_e_a_leitura_de_revistos_nao_parte(
            self) -> None:
        con = self.abrir()
        c, criado = registo.inserir(con, self.novo())
        self.assertTrue(criado)
        revisao.aprovar(con, c.id, por="Ana")
        lido = registo.obter(con, c.id)  # validar() genérico continua a ler
        self.assertEqual(lido.estado, "aprovado")
        self.assertEqual(lido.revisto_por, "Ana")
        self.assertEqual([x.id for x in registo.listar(con, "aprovado")],
                         [c.id])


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


class DecisaoNaPersistencia(Base):
    """«Nenhuma decisão humana sem autoria» não pode existir só em
    revisao.py: quem chama o registo diretamente -- ou escreve SQL à mão --
    encontra a mesma regra no limite de escrita e no SQLite."""

    def test_gravar_decisao_recusa_estado_invalido(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        for estado in ("publicado", "a_rever", ""):
            with self.subTest(estado=estado):
                with self.assertRaises(ErroCandidato):
                    registo.gravar_decisao(con, c.id, estado, "Ana",
                                           "2026-09-16T10:00:00Z", "")
        self.assertEqual(registo.obter(con, c.id).estado, "a_rever")

    def test_gravar_decisao_recusa_decisao_anonima(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        with self.assertRaises(ErroCandidato):
            registo.gravar_decisao(con, c.id, "aprovado", "  ",
                                   "2026-09-16T10:00:00Z", "")
        with self.assertRaises(ErroCandidato):
            registo.gravar_decisao(con, c.id, "aprovado", "Ana", "", "")
        self.assertEqual(registo.obter(con, c.id).estado, "a_rever")

    def test_gravar_edicao_recusa_edicao_anonima(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        with self.assertRaises(ErroCandidato):
            registo.gravar_edicao(con, c.id, "Outro texto.", " ",
                                  "2026-09-16T10:00:00Z", "")
        with self.assertRaises(ErroCandidato):
            registo.gravar_edicao(con, c.id, "Outro texto.", "Ana", "", "")
        self.assertEqual(registo.obter(con, c.id).estado, "a_rever")

    def test_sqlite_recusa_estado_fora_do_vocabulario(self) -> None:
        """O CHECK é a mesma regra ao nível do SQLite: nem uma escrita à mão
        grava um estado que o vocabulário não conhece."""
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("UPDATE candidatos SET estado = 'publicado' "
                        "WHERE id = ?", (c.id,))
        con.rollback()

    def test_sqlite_recusa_estado_revisto_sem_autoria(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("UPDATE candidatos SET estado = 'aprovado' "
                        "WHERE id = ?", (c.id,))
        con.rollback()

    def test_decisao_concorrente_nao_sobrescreve_a_autoria(self) -> None:
        """Duas conexões leem `a_rever`; a segunda decisão encontra zero
        linhas no UPDATE condicional e falha, em vez de apagar a autoria da
        primeira."""
        caminho = registo.caminho_da_loja("loja-a")
        con1 = registo.abrir_db(caminho)
        self.addCleanup(con1.close)
        c, _ = registo.inserir(con1, self.novo())
        con2 = registo.abrir_db(caminho)
        self.addCleanup(con2.close)
        self.assertEqual(registo.obter(con1, c.id).estado, "a_rever")
        self.assertEqual(registo.obter(con2, c.id).estado, "a_rever")
        revisao.aprovar(con1, c.id, por="Ana")
        with self.assertRaises(ErroCandidato):
            registo.gravar_decisao(con2, c.id, "rejeitado", "Bruno",
                                   "2026-09-16T11:00:00Z", "")
        lido = registo.obter(con2, c.id)
        self.assertEqual(lido.estado, "aprovado")
        self.assertEqual(lido.revisto_por, "Ana")

    def test_edicao_concorrente_nao_sobrescreve_a_autoria(self) -> None:
        caminho = registo.caminho_da_loja("loja-a")
        con1 = registo.abrir_db(caminho)
        self.addCleanup(con1.close)
        c, _ = registo.inserir(con1, self.novo())
        con2 = registo.abrir_db(caminho)
        self.addCleanup(con2.close)
        revisao.aprovar(con1, c.id, por="Ana")
        with self.assertRaises(ErroCandidato):
            registo.gravar_edicao(con2, c.id, "Texto do Bruno.", "Bruno",
                                  "2026-09-16T11:00:00Z", "")
        lido = registo.obter(con2, c.id)
        self.assertEqual(lido.afirmacao, c.afirmacao)
        self.assertEqual(lido.revisto_por, "Ana")


class ErrosDeDominioNaEscrita(Base):
    def test_colisao_de_id_e_erro_de_dominio_nao_sqlite(self) -> None:
        """Um id duplicado com outro conteúdo não vaza IntegrityError: o
        contrato do pacote é ErroCandidato."""
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        outro = self.novo(id=c.id,
                          afirmacao="Outra afirmação, outro conhecimento.")
        self.assertNotEqual(outro.dedupe_key, c.dedupe_key)
        with self.assertRaises(ErroCandidato):
            registo.inserir(con, outro)
        self.assertEqual(len(registo.listar(con)), 1)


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

    def test_rever_sem_acao_mostra_o_candidato_inteiro(self) -> None:
        """A listagem corta a afirmação para dar overview; a decisão tem de
        poder ver tudo antes: afirmação completa, condições, exceções, fonte,
        sinais e força."""
        con = self.abrir()
        afirmacao = ("As devoluções são aceites até 30 dias após a compra, "
                     "contados da data de entrega, em todo o catálogo, "
                     "incluindo artigos em promoção.")
        self.assertGreater(len(afirmacao), 110)  # cortada na listagem
        c, _ = registo.inserir(con, self.novo(
            afirmacao=afirmacao, tipo="POLICY", categoria="loja",
            topico="devolucoes",
            orientacao_cliente="Diz ao cliente que tem 30 dias para devolver.",
            condicoes="só com talão de compra",
            excecoes="exceto artigos personalizados",
            fonte_url="https://loja.example/devolucoes",
            fonte_excerto="Aceitamos devoluções até 30 dias após a compra.",
            fonte_tipo="pagina_politicas",
            sinais_evidencia=("explicita_na_fonte", "excerto_direto"),
            conflito_com="kc_" + "d" * 32))
        con.close()
        codigo, texto = self._correr(["--rever", c.id, "--loja", "loja-a"])
        self.assertEqual(codigo, 0)
        self.assertIn(afirmacao, texto)  # completa, sem corte
        self.assertNotIn("...", texto)
        for parte in (c.id, "loja-a", "POLICY", "loja", "devolucoes",
                      c.orientacao_cliente, c.condicoes, c.excecoes,
                      c.fonte_url, c.fonte_excerto, c.fonte_tipo,
                      "explicita_na_fonte", "excerto_direto", "moderada",
                      c.conflito_com, "a_rever", "--por"):
            with self.subTest(parte=parte):
                self.assertIn(parte, texto)

    def test_rever_sem_acao_e_so_leitura(self) -> None:
        """Inspecionar não cria a base que inspeciona, nem a muda."""
        codigo, _ = self._correr(
            ["--rever", "kc_" + "f" * 32, "--loja", "loja-a"])
        self.assertEqual(codigo, 1)
        self.assertFalse(
            registo.caminho_da_loja("loja-a", criar=False).is_file())

    def test_detalhe_depois_de_edicao_mostra_o_original(self) -> None:
        con = self.abrir()
        c, _ = registo.inserir(con, self.novo())
        revisao.editar(con, c.id, texto="Até 14 dias, sem custos.", por="Ana")
        con.close()
        codigo, texto = self._correr(["--rever", c.id, "--loja", "loja-a"])
        self.assertEqual(codigo, 0)
        self.assertIn("editado", texto)
        self.assertIn("Até 14 dias, sem custos.", texto)
        self.assertIn("As devoluções são aceites até 30 dias.", texto)
        self.assertIn("Ana", texto)

    def test_detalhe_de_inexistente_diz_que_nao_existe(self) -> None:
        self.abrir().close()
        codigo, texto = self._correr(
            ["--rever", "kc_" + "f" * 32, "--loja", "loja-a"])
        self.assertEqual(codigo, 1)
        self.assertIn("não existe", texto)


class SemRedeSemModelo(Base):
    """A M1 é domínio + persistência + revisão: corre com a internet desligada
    e sem chave nenhuma, e não pode ganhar dependências de fornecedores."""

    # Nomes de fornecedores não podem aparecer em lado nenhum do pacote --
    # nem em código, nem em comentários: a decisão é provider-agnostic.
    FORNECEDORES = ("anthropic", "openai", "haiku", "gpt", "claude")
    # E nenhum import pode ser de rede.
    IMPORTS_DE_REDE = ("httpx", "requests", "urllib", "socket", "aiohttp")

    def _ficheiros_python(self, pasta: Path) -> list[Path]:
        """Recursivo de propósito: uma macro posterior pode criar subpacotes,
        e um glob("*.py") deixava de os ver. Só o __pycache__ fica de fora --
        é artefacto de execução, não código."""
        return [f for f in sorted(pasta.rglob("*.py"))
                if "__pycache__" not in f.parts]

    def test_o_pacote_nao_importa_rede_nem_modelo(self) -> None:
        import re as _re
        pasta = Path(__file__).parent / "descoberta"
        for ficheiro in self._ficheiros_python(pasta):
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

    def test_o_scan_e_recursivo(self) -> None:
        """A guarda tem de apanhar um ficheiro aninhado num subpacote, e de
        ignorar o __pycache__."""
        with TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            (pasta / "plano").mkdir()
            (pasta / "__pycache__").mkdir()
            (pasta / "ok.py").write_text("import json\n", encoding="utf-8")
            (pasta / "plano" / "motor.py").write_text("import socket\n",
                                                      encoding="utf-8")
            (pasta / "__pycache__" / "lixo.py").write_text(
                "import socket\n", encoding="utf-8")
            vistos = {f.relative_to(pasta).as_posix()
                      for f in self._ficheiros_python(pasta)}
            self.assertEqual(vistos, {"ok.py", "plano/motor.py"})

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
