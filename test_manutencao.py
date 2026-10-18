"""Testes do manutencao.py: a cópia de segurança do registo e a purga do texto.

Sem rede. Cada teste cria a sua base numa pasta temporária, com as funções do
assistente (abrir_db e registar) -- o esquema da tabela `processados` é o real,
não uma cópia dele escrita à mão.

Este ficheiro não escreve SQL nem abre a base por fora: o SqlNumSitioSo (em
test_assistente.py) proíbe-o fora dos módulos donos, e a lista de ficheiros de
teste que ficam de fora dessa guarda é uma decisão de arquitetura, não minha.
Por isso as bases escrevem-se com o registar() e leem-se com as consultas do
nucleo/registo.py, e a comparação "a base ficou igual" faz-se com o despejo do
próprio sqlite3 (iterdump), que cobre o esquema, o cursor e todas as colunas.
"""

from __future__ import annotations

import contextlib
import io
import os
import sqlite3
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import assistente as a
import manutencao
import test_assistente
from nucleo import registo as nucleo_registo
from nucleo.uri_sqlite import uri_so_leitura

TEXTO_LONGO = "Boa tarde, gostava de saber da minha encomenda. " * 100

# O que a purga tem de deixar em todas as linhas (ver o comentário a seguir a
# COLUNAS_A_PURGAR no manutencao.py), nos nomes que o ler() dá às colunas.
CAMPOS_QUE_FICAM = (
    "message_id", "acao", "motivo", "categoria", "em",
    "lacuna_tema", "lacuna_em_falta", "urgencia",
)


def iso(dias_atras: float) -> str:
    """Um `em` como o que o registo grava, `dias_atras` dias antes de agora."""
    quando = datetime.now(timezone.utc) - timedelta(days=dias_atras)
    return quando.strftime("%Y-%m-%dT%H:%M:%SZ")


# Os três textos de uma linha levam o message_id dentro, para se poder dizer,
# olhando para o despejo da base, de que linha é o texto que sobrou.
def marca_assunto(message_id: str) -> str:
    return f"assunto de {message_id}"


def marca_corpo(message_id: str) -> str:
    return f"corpo de {message_id} " + TEXTO_LONGO


def marca_por_responder(message_id: str) -> str:
    return f"por responder de {message_id}"


def gravar(con: sqlite3.Connection, message_id: str, em: str, *,
           assunto: str | None = None, corpo: str | None = None,
           por_responder: str | None = None) -> None:
    """Uma linha em `processados`, pelo registar() real, com o `em` à escolha.

    O registar() grava sempre o instante de agora; o `em` é o único campo que
    a idade da linha decide, por isso o instante é substituído durante a
    chamada. Cada `em` tem de ser diferente dos outros da mesma base: o ler()
    junta as consultas pela ordem dele.
    """
    assunto = marca_assunto(message_id) if assunto is None else assunto
    corpo = marca_corpo(message_id) if corpo is None else corpo
    por_responder = (marca_por_responder(message_id)
                     if por_responder is None else por_responder)
    with patch.object(nucleo_registo, "agora", lambda: em):
        a.registar(
            con,
            {"message_id": message_id, "conversation_id": f"conv-{message_id}",
             "assunto": assunto, "recebido": em},
            "rascunho", f"motivo de {message_id}", corpo,
            categoria="LACUNA_DE_CONHECIMENTO", lacuna_tema="prazo",
            lacuna_em_falta="politica", confianca_encomenda="alta",
            dossie_link=f"https://loja.example/{message_id}",
            por_responder=por_responder, urgencia="normal",
        )


def despejo(caminho: Path) -> str:
    """Tudo o que a base tem (esquema, cursor, linhas), como texto."""
    with contextlib.closing(a.abrir_db_para_leitura(caminho)) as con:
        return "\n".join(con.iterdump())


def ler(caminho: Path) -> dict[str, dict]:
    """As linhas de `processados` por message_id, só pelas consultas do registo.

    Cada consulta devolve um bocado da linha; juntam-se pela ordem do `em`.
    Se faltar uma linha numa delas (por exemplo, a purga apagou o tema da
    lacuna), as contas não batem e é isso que o teste mostra.
    """
    with contextlib.closing(a.abrir_db_para_leitura(caminho)) as con:
        decisoes = a.decisoes_com_acao(con, "rascunho")  # a mais recente primeiro
        lacunas = a.lacunas_registadas(con)              # idem
        emails = list(reversed(a.emails_processados(con)))  # do mais antigo
    if not len(decisoes) == len(lacunas) == len(emails):
        raise AssertionError(
            f"as consultas não vêem as mesmas linhas: {len(decisoes)} decisões, "
            f"{len(lacunas)} lacunas, {len(emails)} emails")
    linhas: dict[str, dict] = {}
    for (message_id, assunto, motivo), (tema, em_falta, _, em), \
            (acao, categoria, urgencia, corpo) in zip(decisoes, lacunas, emails):
        linhas[message_id] = {
            "message_id": message_id, "assunto": assunto, "motivo": motivo,
            "corpo": corpo, "acao": acao, "categoria": categoria,
            "urgencia": urgencia, "lacuna_tema": tema,
            "lacuna_em_falta": em_falta, "em": em,
        }
    return linhas


def calado(funcao, *args, **kwargs):
    """Corre `funcao` e devolve (resultado, o que escreveu no stdout)."""
    saida = io.StringIO()
    with contextlib.redirect_stdout(saida):
        resultado = funcao(*args, **kwargs)
    return resultado, saida.getvalue()


def hoje_utc() -> str:
    return f"{datetime.now(timezone.utc):%Y-%m-%d}"


class Base(unittest.TestCase):
    """Uma pasta temporária por teste, e uma base nela."""

    def setUp(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.db = self.tmp / "assistente.db"
        self.backups = self.tmp / "backups"

    def criar_base(self, *args: tuple[str, str]) -> None:
        """Cria a base com uma linha por (message_id, em)."""
        con = a.abrir_db(self.db)
        try:
            for message_id, em in args:
                gravar(con, message_id, em)
        finally:
            con.close()


class Copiar(Base):
    CURSOR = "2026-10-01T00:00:00Z"

    def setUp(self) -> None:
        super().setUp()
        self.criar_base(("<a@x>", iso(5)), ("<b@x>", iso(200)))
        con = a.abrir_db(self.db)
        try:
            a.gravar_meta(con, "cursor", self.CURSOR)
        finally:
            con.close()

    def test_a_copia_tem_os_mesmos_dados_que_o_original(self) -> None:
        # O nome leva a data UTC do momento: se o teste atravessar a
        # meia-noite, qualquer das duas datas é legítima.
        antes = hoje_utc()
        destino, _ = calado(manutencao.copiar, self.db, self.backups, False)
        depois = hoje_utc()

        self.assertIsNotNone(destino)
        self.assertTrue(destino.is_file())
        self.assertEqual(destino.parent, self.backups)
        self.assertIn(destino.name,
                      {f"assistente-{antes}.db", f"assistente-{depois}.db"})
        self.assertEqual(ler(destino), ler(self.db))
        self.assertEqual(len(ler(destino)), 2)

    def test_a_copia_e_uma_base_sqlite_igual_a_original(self) -> None:
        destino, _ = calado(manutencao.copiar, self.db, self.backups, False)

        # Esquema, cursor e todas as colunas de todas as linhas.
        self.assertEqual(despejo(destino), despejo(self.db))
        with contextlib.closing(a.abrir_db_para_leitura(destino)) as con:
            self.assertEqual(a.cursor_atual(con), self.CURSOR)

    def test_a_copia_nao_altera_a_origem(self) -> None:
        antes = despejo(self.db)
        calado(manutencao.copiar, self.db, self.backups, False)
        self.assertEqual(despejo(self.db), antes)

    def test_cria_a_pasta_de_copias_se_nao_existir(self) -> None:
        pasta = self.tmp / "a" / "b" / "backups"
        destino, _ = calado(manutencao.copiar, self.db, pasta, False)
        self.assertTrue(destino.is_file())

    def test_simular_nao_escreve_nada(self) -> None:
        destino, saida = calado(manutencao.copiar, self.db, self.backups, True)

        self.assertIsNone(destino)
        self.assertFalse(self.backups.exists())
        self.assertIn("[simular]", saida)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()),
                         ["assistente.db"])

    def test_simular_com_a_pasta_ja_criada_nao_lhe_acrescenta_nada(self) -> None:
        self.backups.mkdir()
        calado(manutencao.copiar, self.db, self.backups, True)
        self.assertEqual(list(self.backups.iterdir()), [])

    def test_sem_base_de_origem_para_com_mensagem(self) -> None:
        with self.assertRaises(SystemExit) as erro:
            manutencao.copiar(self.tmp / "nao-existe.db", self.backups, False)
        self.assertIn("Não encontrei a base", str(erro.exception))
        self.assertFalse(self.backups.exists())


class Rodar(Base):
    NOMES = [f"assistente-2026-09-{d:02d}.db" for d in range(1, 8)]

    def criar_copias(self, nomes: list[str]) -> None:
        self.backups.mkdir(exist_ok=True)
        for nome in nomes:
            (self.backups / nome).write_bytes(b"copia")

    def restantes(self) -> list[str]:
        return sorted(p.name for p in self.backups.iterdir())

    def test_fica_so_com_as_mais_recentes_e_apaga_as_mais_antigas(self) -> None:
        self.criar_copias(self.NOMES)

        apagadas = manutencao.rodar(self.backups, 3, False)

        self.assertEqual(sorted(p.name for p in apagadas), self.NOMES[:4])
        self.assertEqual(self.restantes(), self.NOMES[4:])

    def test_a_ordem_e_a_do_nome_e_nao_a_da_criacao(self) -> None:
        # Criadas por ordem inversa: a mais recente em disco é a de nome mais
        # antigo, e é essa que sai.
        self.criar_copias(list(reversed(self.NOMES)))

        manutencao.rodar(self.backups, 2, False)

        self.assertEqual(self.restantes(), self.NOMES[-2:])

    def test_com_menos_copias_do_que_o_pedido_nao_apaga_nada(self) -> None:
        self.criar_copias(self.NOMES[:3])

        self.assertEqual(manutencao.rodar(self.backups, 3, False), [])
        self.assertEqual(manutencao.rodar(self.backups, 10, False), [])
        self.assertEqual(self.restantes(), self.NOMES[:3])

    def test_so_toca_nos_ficheiros_db(self) -> None:
        self.criar_copias(self.NOMES)
        (self.backups / "LEIA-ME.txt").write_text("nota", encoding="utf-8")

        manutencao.rodar(self.backups, 1, False)

        self.assertEqual(self.restantes(), ["LEIA-ME.txt", self.NOMES[-1]])

    def test_simular_nao_apaga_nada(self) -> None:
        self.criar_copias(self.NOMES)

        _, saida = calado(manutencao.rodar, self.backups, 3, True)

        self.assertEqual(self.restantes(), self.NOMES)
        self.assertIn("[simular]", saida)

    def test_pasta_inexistente_nao_rebenta(self) -> None:
        self.assertEqual(manutencao.rodar(self.backups, 3, False), [])
        self.assertFalse(self.backups.exists())

    def test_manter_menos_de_um_e_recusado_e_nao_apaga_nada(self) -> None:
        # Guardar zero cópias apagaria também a que acabou de ser feita; e
        # copias[:-0] é a lista vazia, que não apagava nada.
        self.criar_copias(self.NOMES[:3])

        for manter in (0, -1):
            for simular in (False, True):
                with self.subTest(manter=manter, simular=simular):
                    with self.assertRaises(ValueError):
                        calado(manutencao.rodar, self.backups, manter, simular)

        self.assertEqual(self.restantes(), self.NOMES[:3])

    def test_manter_um_guarda_so_a_mais_recente(self) -> None:
        self.criar_copias(self.NOMES[:3])

        manutencao.rodar(self.backups, 1, False)

        self.assertEqual(self.restantes(), self.NOMES[2:3])


class CaminhoComCaracteresDeUri(Base):
    """Uma pasta como `loja #1`: num URI, o `#` e o `?` fecham o caminho.

    Sem o caminho escrito (percent-encoding) no URI, o SQLite abria outro
    ficheiro, que com `mode=ro` não existe. O `?` não é um nome de pasta válido
    no Windows, por isso só entra nos sistemas onde o é.
    """

    NOMES = ("loja #1", "loja 100%41") + (("loja ?1",) if os.name != "nt" else ())

    def pasta(self, nome: str) -> Path:
        pasta = self.tmp / nome
        pasta.mkdir()
        return pasta

    def test_abrir_db_para_leitura_le_os_dados_certos(self) -> None:
        for nome in self.NOMES:
            with self.subTest(pasta=nome):
                self.db = self.pasta(nome) / "assistente.db"
                self.criar_base(("<a@x>", iso(5)), ("<b@x>", iso(200)))

                self.assertEqual(sorted(ler(self.db)), ["<a@x>", "<b@x>"])

    def test_copiar_base_copia_os_dados(self) -> None:
        for nome in self.NOMES:
            with self.subTest(pasta=nome):
                pasta = self.pasta(nome)
                self.db = pasta / "assistente.db"
                self.criar_base(("<a@x>", iso(5)), ("<b@x>", iso(200)))
                destino = pasta / "copia.db"

                nucleo_registo.copiar_base(self.db, destino)

                self.assertEqual(sorted(ler(destino)), ["<a@x>", "<b@x>"])
                self.assertEqual(despejo(destino), despejo(self.db))

    def test_base_que_nao_existe_continua_a_dar_erro(self) -> None:
        for nome in self.NOMES:
            with self.subTest(pasta=nome):
                pasta = self.pasta(nome)
                with self.assertRaises(sqlite3.OperationalError):
                    nucleo_registo.copiar_base(pasta / "nao-existe.db",
                                               pasta / "copia.db")
                with self.assertRaises(SystemExit):
                    a.abrir_db_para_leitura(pasta / "nao-existe.db")


class UriSoLeitura(unittest.TestCase):
    """O `uri_so_leitura` escreve o caminho, sem abrir base nenhuma.

    Puro texto, por isso corre igual em qualquer sistema: os caminhos são
    puros (PurePosixPath, PureWindowsPath) e não precisam de existir.
    """

    def test_cerquilha_interrogacao_e_percentagem_vao_escritas(self) -> None:
        caminho = PurePosixPath("/srv/loja #1/a?b%41/assistente.db")

        self.assertEqual(
            uri_so_leitura(caminho),  # type: ignore[arg-type]
            "file:/srv/loja%20%231/a%3Fb%2541/assistente.db?mode=ro",
        )

    def test_caminho_de_windows_com_letra_da_unidade(self) -> None:
        caminho = PureWindowsPath("C:\\Dados\\loja #1\\a?b%41\\assistente.db")

        self.assertEqual(
            uri_so_leitura(caminho),  # type: ignore[arg-type]
            "file:C:/Dados/loja%20%231/a%3Fb%2541/assistente.db?mode=ro",
        )

    def test_e_sempre_so_de_leitura(self) -> None:
        self.assertTrue(
            uri_so_leitura(PurePosixPath("/srv/assistente.db")).endswith("?mode=ro"))  # type: ignore[arg-type]


class Purgar(Base):
    JANELA = 90
    VELHAS = ("<velha1@x>", "<velha2@x>")
    NOVAS = ("<nova1@x>", "<nova2@x>")

    def setUp(self) -> None:
        super().setUp()
        con = a.abrir_db(self.db)
        try:
            gravar(con, "<velha1@x>", iso(self.JANELA + 1))
            # Só com corpo: o assunto e o por_responder já estão vazios.
            gravar(con, "<velha2@x>", iso(400), assunto="", por_responder="")
            gravar(con, "<nova1@x>", iso(self.JANELA - 1))
            gravar(con, "<nova2@x>", iso(1))
            # Velha mas sem texto livre nenhum: já está como a purga a deixaria.
            gravar(con, "<vazia@x>", iso(300), assunto="", corpo="",
                   por_responder="")
        finally:
            con.close()

    def purgar(self, simular: bool = False, dias: int | None = None) -> int:
        con = a.abrir_db(self.db)
        try:
            quantas, _ = calado(manutencao.purgar, con, dias or self.JANELA, simular)
        finally:
            con.close()
        return quantas

    def textos_que_sobram(self, message_id: str) -> list[str]:
        """Dos três textos da linha, os que ainda estão na base."""
        base = despejo(self.db)
        return [marca for marca in (marca_assunto(message_id),
                                    marca_corpo(message_id),
                                    marca_por_responder(message_id))
                if marca in base]

    def test_so_as_linhas_mais_velhas_do_que_a_janela_perdem_o_texto(self) -> None:
        self.assertEqual(len(self.textos_que_sobram("<velha1@x>")), 3)

        self.purgar()

        for chave in self.VELHAS:
            self.assertEqual(self.textos_que_sobram(chave), [], chave)
            self.assertFalse(ler(self.db)[chave]["assunto"])
            self.assertFalse(ler(self.db)[chave]["corpo"])

    def test_as_linhas_mais_recentes_ficam_intactas(self) -> None:
        antes = {c: l for c, l in ler(self.db).items() if c in self.NOVAS}

        self.purgar()

        depois = {c: l for c, l in ler(self.db).items() if c in self.NOVAS}
        self.assertEqual(depois, antes)
        for chave in self.NOVAS:
            self.assertEqual(len(self.textos_que_sobram(chave)), 3, chave)

    def test_a_fronteira_da_janela_segue_os_dias_pedidos(self) -> None:
        # Com 30 dias, a linha de 89 dias já é velha: são três (a "vazia" não
        # conta, já não tinha texto).
        self.assertEqual(self.purgar(dias=30), 3)

        self.assertEqual(self.textos_que_sobram("<nova1@x>"), [])
        self.assertEqual(len(self.textos_que_sobram("<nova2@x>")), 3)

    def test_nenhuma_linha_e_apagada(self) -> None:
        antes = set(ler(self.db))

        self.purgar()

        self.assertEqual(set(ler(self.db)), antes)
        self.assertEqual(len(antes), 5)
        with contextlib.closing(a.abrir_db_para_leitura(self.db)) as con:
            for chave in antes:
                self.assertTrue(a.ja_processado(con, chave), chave)

    def test_a_chave_e_a_classificacao_ficam_em_todas_as_linhas(self) -> None:
        def classificacao() -> dict[str, dict]:
            return {c: {k: l[k] for k in CAMPOS_QUE_FICAM}
                    for c, l in ler(self.db).items()}

        antes = classificacao()

        self.purgar()

        depois = classificacao()
        self.assertEqual(depois, antes)
        for chave, linha in depois.items():
            for campo, valor in linha.items():
                self.assertTrue(valor, f"{chave}: {campo} ficou vazio")

    def test_devolve_o_numero_de_linhas_purgadas(self) -> None:
        # velha1 e velha2 têm texto; a "vazia" é velha mas não tinha nada.
        self.assertEqual(self.purgar(), 2)

    def test_uma_segunda_purga_nao_encontra_nada(self) -> None:
        self.purgar()
        self.assertEqual(self.purgar(), 0)

    def test_simular_nao_muda_nada_na_base(self) -> None:
        antes = despejo(self.db)

        quantas = self.purgar(simular=True)

        self.assertEqual(despejo(self.db), antes)
        # Diz quantas purgaria, mas não purga.
        self.assertEqual(quantas, 2)

    def test_a_purga_devolve_o_espaco_ao_disco(self) -> None:
        antes = self.db.stat().st_size
        self.purgar()
        self.assertLess(self.db.stat().st_size, antes)


class Principal(Base):
    """O main(), com a configuração apontada para a base temporária."""

    def setUp(self) -> None:
        super().setUp()
        self.estado = self.tmp / "estado" / "loja"
        self.estado.mkdir(parents=True)
        self.db = self.estado / "assistente.db"
        self.criar_base(("<velha@x>", iso(200)), ("<nova@x>", iso(2)))

        self.pedidos: list[tuple] = []

        def carregar_config(*args, **kwargs):
            self.pedidos.append((args, kwargs))
            return SimpleNamespace(db=self.db, estado=self.estado)

        for alvo, valor in (("carregar_config", carregar_config),
                            ("saida_utf8", lambda: None)):
            patcher = patch.object(manutencao.a, alvo, valor)
            patcher.start()
            self.addCleanup(patcher.stop)

    def ficheiros(self) -> list[str]:
        return sorted(str(p.relative_to(self.tmp)) for p in self.tmp.rglob("*"))

    def correr(self, *argv: str) -> tuple[int, str]:
        return calado(manutencao.main, list(argv))

    def corpo(self, caminho: Path, message_id: str) -> str | None:
        return ler(caminho)[message_id]["corpo"]

    def test_simular_corre_sem_escrever_nada(self) -> None:
        base_antes = despejo(self.db)
        bytes_antes = self.db.read_bytes()
        ficheiros_antes = self.ficheiros()

        codigo, saida = self.correr("--simular")

        self.assertEqual(codigo, 0)
        self.assertEqual(despejo(self.db), base_antes)
        self.assertEqual(self.db.read_bytes(), bytes_antes)
        self.assertEqual(self.ficheiros(), ficheiros_antes)
        self.assertFalse((self.estado / "backups").exists())
        self.assertIn("[simular] copiaria", saida)
        self.assertIn("1 linha(s) com mais de 90 dias seriam purgadas", saida)

    def test_simular_nao_migra_uma_base_de_esquema_antigo(self) -> None:
        """Com `--simular` a base abre-se só para leitura: o abrir_db() (que o
        abrir_db_existente() chama) acrescenta as colunas e a tabela que
        faltam, e a simulação prometia não escrever nada.

        O abrir_db() só sabe criar o esquema atual, por isso a base antiga vem
        do auxiliar do CustoEmBaseLegacy (test_assistente.py), que a escreve
        com o esquema de antes da coluna `origem` do consumo e das colunas
        novas de `processados`. Este ficheiro não pode escrever SQL.

        Essa base também não tem a coluna `por_responder`, que a purga
        consulta: em modo leitura não há migração, e a simulação tem de
        concluir na mesma (a coluna que falta não tem texto a purgar).
        """
        auxiliar = test_assistente.CustoEmBaseLegacy("_base_sem_coluna_origem")
        auxiliar.setUp()
        self.addCleanup(auxiliar.tmp.cleanup)
        self.db = auxiliar._base_sem_coluna_origem()
        antes = self.db.read_bytes()

        codigo, saida = self.correr("--simular")

        self.assertEqual(codigo, 0)
        self.assertEqual(self.db.read_bytes(), antes)
        self.assertIn("0 linha(s) com mais de 90 dias seriam purgadas", saida)

    def test_simular_abre_a_base_so_para_leitura(self) -> None:
        # Numa base atual, a simulação corre até ao fim sem passar pelo
        # abrir_db_existente() (que migra e escreve).
        with patch.object(manutencao.a, "abrir_db_existente",
                          side_effect=AssertionError("abriu a base para escrita")):
            codigo, saida = self.correr("--simular", "--purgar")

        self.assertEqual(codigo, 0)
        self.assertIn("1 linha(s) com mais de 90 dias seriam purgadas", saida)

    def test_sem_simular_continua_a_abrir_a_base_existente(self) -> None:
        with patch.object(manutencao.a, "abrir_db_para_leitura",
                          side_effect=AssertionError("abriu a base só para leitura")):
            codigo, _ = self.correr("--purgar")

        self.assertEqual(codigo, 0)
        self.assertFalse(self.corpo(self.db, "<velha@x>"))

    def test_simular_pede_a_configuracao_so_para_leitura(self) -> None:
        # Com so_leitura o carregar_config() não cria estado/<loja>/ nem a
        # marca de dono (ver pasta_de_estado, criar=False).
        self.correr("--simular")
        (args, kwargs), = self.pedidos
        self.assertEqual(args, (True, a.SO_A_BASE))
        self.assertIs(kwargs.get("so_leitura"), True)

    def test_sem_simular_a_configuracao_nao_e_so_para_leitura(self) -> None:
        self.correr("--backup")
        (args, kwargs), = self.pedidos
        self.assertEqual(args, (True, a.SO_A_BASE))
        self.assertFalse(kwargs.get("so_leitura", False))

    def test_manter_menos_de_um_e_um_erro_de_uso_do_argparse(self) -> None:
        for manter in ("0", "-3"):
            with self.subTest(manter=manter):
                self.pedidos.clear()
                erro = io.StringIO()
                with contextlib.redirect_stderr(erro), \
                        self.assertRaises(SystemExit) as saida:
                    self.correr("--manter", manter)

                # O mesmo código e formato de uso que o argparse dá a um
                # --dias que não é um número.
                self.assertEqual(saida.exception.code, 2)
                self.assertIn("usage:", erro.getvalue())
                self.assertIn("--manter", erro.getvalue())
                # Recusado antes de qualquer trabalho.
                self.assertEqual(self.pedidos, [])
                self.assertFalse((self.estado / "backups").exists())

    def test_simular_nao_apaga_copias_antigas(self) -> None:
        pasta = self.tmp / "copias"
        pasta.mkdir()
        nomes = [f"assistente-2026-01-{d:02d}.db" for d in range(1, 6)]
        for nome in nomes:
            (pasta / nome).write_bytes(b"x")

        codigo, saida = self.correr("--simular", "--pasta", str(pasta), "--manter", "2")

        self.assertEqual(codigo, 0)
        self.assertEqual(sorted(p.name for p in pasta.iterdir()), nomes)
        self.assertIn("[simular] apagaria a cópia antiga", saida)

    def test_so_pede_a_configuracao_da_base(self) -> None:
        self.correr("--simular")
        (args, _), = self.pedidos
        self.assertEqual(args, (True, a.SO_A_BASE))

    def test_sem_opcoes_faz_a_copia_e_a_purga(self) -> None:
        codigo, saida = self.correr()

        self.assertEqual(codigo, 0)
        copias = list((self.estado / "backups").glob("*.db"))
        self.assertEqual(len(copias), 1)
        # A cópia é feita antes da purga: leva o texto que a purga apaga.
        self.assertEqual(self.corpo(copias[0], "<velha@x>"), marca_corpo("<velha@x>"))
        self.assertFalse(self.corpo(self.db, "<velha@x>"))
        self.assertEqual(self.corpo(self.db, "<nova@x>"), marca_corpo("<nova@x>"))
        self.assertIn("cópia de segurança:", saida)

    def test_so_backup_nao_purga(self) -> None:
        antes = despejo(self.db)

        self.correr("--backup")

        self.assertEqual(despejo(self.db), antes)
        self.assertEqual(len(list((self.estado / "backups").glob("*.db"))), 1)

    def test_so_purgar_nao_copia(self) -> None:
        self.correr("--purgar")

        self.assertFalse((self.estado / "backups").exists())
        self.assertFalse(self.corpo(self.db, "<velha@x>"))

    def test_dias_muda_a_janela_da_purga(self) -> None:
        self.correr("--purgar", "--dias", "1")
        self.assertFalse(self.corpo(self.db, "<nova@x>"))


if __name__ == "__main__":
    unittest.main()
