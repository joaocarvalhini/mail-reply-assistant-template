"""Testes de `nucleo/pausa.py` — a marca `estado/<loja>/pausada`.

Documentam o comportamento atual do módulo, sem rede nem base de dados. O
disco é sempre uma pasta temporária; onde interessa só QUE o módulo pede a
durabilidade (fsync), as funções de `nucleo.ficheiros` são substituídas por
mocks. Os casos de symlink saltam se o sistema não os deixa criar.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from nucleo import pausa
from nucleo.pausa import (
    CONTEUDO, NOME, MarcaInvalida, esta_pausada, marca, pasta_de, pausar,
    retomar, sair_se_pausada,
)


class _ComPasta(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)
        self.marca = self.pasta / NOME

    def _symlink(self, destino: Path) -> None:
        try:
            os.symlink(destino, self.marca)
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"symlinks indisponíveis: {e}")


class ConstantesTest(unittest.TestCase):
    def test_valores(self):
        self.assertEqual(NOME, "pausada")
        self.assertEqual(CONTEUDO, b"pausada\n")

    def test_marca_invalida_e_um_oserror(self):
        self.assertTrue(issubclass(MarcaInvalida, OSError))


class PastaDeMarcaTest(unittest.TestCase):
    def test_pasta_de_usa_o_nome_da_raiz_sob_estado(self):
        with mock.patch.object(pausa, "ESTADO", Path("/var/estado")):
            self.assertEqual(pasta_de(Path("/srv/lojas/minha-loja")),
                             Path("/var/estado") / "minha-loja")

    def test_pasta_de_nao_toca_no_disco(self):
        with mock.patch.object(pausa, "ESTADO", Path("/nao/existe")), \
                mock.patch.object(pausa.os, "lstat") as lstat:
            pasta_de(Path("x/loja"))
        lstat.assert_not_called()

    def test_marca_junta_o_nome(self):
        self.assertEqual(marca(Path("estado/loja")),
                         Path("estado/loja") / "pausada")


class EstaPausadaTest(_ComPasta):
    def test_ausente_nao_esta_pausada(self):
        self.assertFalse(esta_pausada(self.pasta))

    def test_pasta_de_estado_inexistente_nao_esta_pausada(self):
        self.assertFalse(esta_pausada(self.pasta / "nao-existe"))

    def test_ficheiro_regular_esta_pausada(self):
        self.marca.write_bytes(CONTEUDO)
        self.assertTrue(esta_pausada(self.pasta))

    def test_ficheiro_vazio_esta_pausada(self):
        # Conta a presença, não o conteúdo.
        self.marca.write_bytes(b"")
        self.assertTrue(esta_pausada(self.pasta))

    def test_pasta_no_lugar_da_marca_esta_pausada(self):
        self.marca.mkdir()
        self.assertTrue(esta_pausada(self.pasta))

    def test_symlink_esta_pausada(self):
        alvo = self.pasta / "alvo"
        alvo.write_bytes(b"x")
        self._symlink(alvo)
        self.assertTrue(esta_pausada(self.pasta))

    def test_symlink_pendente_esta_pausada(self):
        # lstat olha para o próprio link, não para o destino que falta.
        self._symlink(self.pasta / "nao-existe")
        self.assertTrue(esta_pausada(self.pasta))

    def test_erro_de_leitura_conta_como_pausada(self):
        with mock.patch.object(pausa.os, "lstat",
                               side_effect=PermissionError("negado")):
            self.assertTrue(esta_pausada(self.pasta))

    def test_outro_oserror_conta_como_pausada(self):
        with mock.patch.object(pausa.os, "lstat", side_effect=OSError("E/S")):
            self.assertTrue(esta_pausada(self.pasta))

    def test_file_not_found_e_a_unica_ausencia(self):
        with mock.patch.object(pausa.os, "lstat",
                               side_effect=FileNotFoundError()):
            self.assertFalse(esta_pausada(self.pasta))


class PausarTest(_ComPasta):
    def test_ausente_escreve_a_marca_com_o_conteudo(self):
        pausar(self.pasta)
        self.assertEqual(self.marca.read_bytes(), CONTEUDO)
        self.assertTrue(esta_pausada(self.pasta))

    def test_ausente_delega_em_escrever_atomico(self):
        with mock.patch.object(pausa, "escrever_atomico") as escrever, \
                mock.patch.object(pausa, "sincronizar_ficheiro") as sync:
            pausar(self.pasta)
        escrever.assert_called_once_with(self.marca, CONTEUDO)
        sync.assert_not_called()

    def test_ja_presente_so_reprova_a_durabilidade(self):
        self.marca.write_bytes(b"outro conteudo")
        with mock.patch.object(pausa, "escrever_atomico") as escrever, \
                mock.patch.object(pausa, "sincronizar_ficheiro") as sync:
            pausar(self.pasta)
        sync.assert_called_once_with(self.marca)
        escrever.assert_not_called()
        self.assertEqual(self.marca.read_bytes(), b"outro conteudo")

    def test_repetir_nao_muda_nada(self):
        pausar(self.pasta)
        pausar(self.pasta)
        self.assertEqual(self.marca.read_bytes(), CONTEUDO)
        self.assertEqual(os.listdir(self.pasta), [NOME])

    def test_nao_regular_so_sincroniza_o_diretorio(self):
        self.marca.mkdir()
        with mock.patch.object(pausa, "escrever_atomico") as escrever, \
                mock.patch.object(pausa, "sincronizar_ficheiro") as sync, \
                mock.patch.object(pausa, "_fsync_diretorio") as fsync_dir:
            pausar(self.pasta)
        fsync_dir.assert_called_once_with(self.pasta)
        escrever.assert_not_called()
        sync.assert_not_called()
        self.assertTrue(self.marca.is_dir())

    def test_symlink_nao_e_reescrito(self):
        alvo = self.pasta / "alvo"
        alvo.write_bytes(b"x")
        self._symlink(alvo)
        with mock.patch.object(pausa, "escrever_atomico") as escrever, \
                mock.patch.object(pausa, "_fsync_diretorio") as fsync_dir:
            pausar(self.pasta)
        escrever.assert_not_called()
        fsync_dir.assert_called_once_with(self.pasta)
        self.assertTrue(self.marca.is_symlink())
        self.assertEqual(alvo.read_bytes(), b"x")

    def test_erro_de_lstat_que_nao_e_ausencia_propaga(self):
        with mock.patch.object(pausa.os, "lstat",
                               side_effect=PermissionError("negado")):
            with self.assertRaises(PermissionError):
                pausar(self.pasta)


class RetomarTest(_ComPasta):
    def test_presente_apaga_a_marca(self):
        self.marca.write_bytes(CONTEUDO)
        retomar(self.pasta)
        self.assertFalse(self.marca.exists())
        self.assertFalse(esta_pausada(self.pasta))

    def test_presente_sincroniza_o_diretorio(self):
        self.marca.write_bytes(CONTEUDO)
        with mock.patch.object(pausa, "_fsync_diretorio") as fsync_dir:
            retomar(self.pasta)
        fsync_dir.assert_called_once_with(self.pasta)

    def test_ausente_so_sincroniza_o_diretorio(self):
        with mock.patch.object(pausa, "_fsync_diretorio") as fsync_dir:
            retomar(self.pasta)
        fsync_dir.assert_called_once_with(self.pasta)
        self.assertFalse(esta_pausada(self.pasta))

    def test_repetir_nao_muda_nada(self):
        self.marca.write_bytes(CONTEUDO)
        retomar(self.pasta)
        retomar(self.pasta)
        self.assertEqual(os.listdir(self.pasta), [])

    def test_nao_toca_noutros_ficheiros_da_pasta(self):
        outro = self.pasta / "outro"
        outro.write_bytes(b"fica")
        self.marca.write_bytes(CONTEUDO)
        retomar(self.pasta)
        self.assertEqual(outro.read_bytes(), b"fica")

    def test_pasta_no_lugar_da_marca_levanta_e_nao_apaga(self):
        self.marca.mkdir()
        with mock.patch.object(pausa, "_fsync_diretorio") as fsync_dir:
            with self.assertRaises(MarcaInvalida):
                retomar(self.pasta)
        fsync_dir.assert_not_called()
        self.assertTrue(self.marca.is_dir())
        self.assertTrue(esta_pausada(self.pasta))

    def test_symlink_levanta_e_nao_apaga_link_nem_destino(self):
        alvo = self.pasta / "alvo"
        alvo.write_bytes(b"x")
        self._symlink(alvo)
        with mock.patch.object(pausa, "_fsync_diretorio"):
            with self.assertRaises(MarcaInvalida):
                retomar(self.pasta)
        self.assertTrue(self.marca.is_symlink())
        self.assertEqual(alvo.read_bytes(), b"x")
        self.assertTrue(esta_pausada(self.pasta))

    def test_erro_de_lstat_que_nao_e_ausencia_propaga(self):
        with mock.patch.object(pausa.os, "lstat",
                               side_effect=PermissionError("negado")):
            with self.assertRaises(PermissionError):
                retomar(self.pasta)

    def test_ficheiro_removido_entre_lstat_e_unlink_nao_falha(self):
        # unlink(missing_ok=True): uma corrida com outro retomar é inofensiva.
        self.marca.write_bytes(CONTEUDO)
        original = Path.unlink

        def unlink_depois_de_apagar(self_, missing_ok=False):
            original(self_)
            return original(self_, missing_ok=missing_ok)

        with mock.patch.object(pausa, "_fsync_diretorio"), \
                mock.patch.object(Path, "unlink", unlink_depois_de_apagar):
            retomar(self.pasta)
        self.assertFalse(self.marca.exists())


class CicloTest(_ComPasta):
    def test_pausar_e_retomar(self):
        self.assertFalse(esta_pausada(self.pasta))
        pausar(self.pasta)
        self.assertTrue(esta_pausada(self.pasta))
        retomar(self.pasta)
        self.assertFalse(esta_pausada(self.pasta))

    def test_pausar_depois_de_retomar_volta_a_pausar(self):
        pausar(self.pasta)
        retomar(self.pasta)
        pausar(self.pasta)
        self.assertEqual(self.marca.read_bytes(), CONTEUDO)


class SairSePausadaTest(_ComPasta):
    def setUp(self):
        super().setUp()
        self.raiz = Path("lojas") / "minha"
        self.estado = self.pasta / "minha"
        self.estado.mkdir()
        patcher = mock.patch.object(pausa, "ESTADO", self.pasta)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_pausada_sai_com_0_e_regista(self):
        (self.estado / NOME).write_bytes(CONTEUDO)
        with mock.patch.object(pausa, "log") as log:
            with self.assertRaises(SystemExit) as ctx:
                sair_se_pausada(self.raiz, "passagem")
        self.assertEqual(ctx.exception.code, 0)
        log.assert_called_once_with("pausada", ferramenta="passagem")

    def test_nao_pausada_devolve_none_sem_registar(self):
        with mock.patch.object(pausa, "log") as log:
            self.assertIsNone(sair_se_pausada(self.raiz, "passagem"))
        log.assert_not_called()

    def test_pasta_de_estado_inexistente_nao_sai(self):
        with mock.patch.object(pausa, "log") as log:
            self.assertIsNone(
                sair_se_pausada(Path("lojas") / "outra", "aquecer"))
        log.assert_not_called()

    def test_erro_a_ler_a_marca_sai_com_0(self):
        with mock.patch.object(pausa.os, "lstat",
                               side_effect=PermissionError("negado")), \
                mock.patch.object(pausa, "log"):
            with self.assertRaises(SystemExit) as ctx:
                sair_se_pausada(self.raiz, "perguntas")
        self.assertEqual(ctx.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
