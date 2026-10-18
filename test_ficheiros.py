"""Testes de `nucleo/ficheiros.py` — a escrita atómica e durável de ficheiros.

Documentam o comportamento atual do módulo, sem rede nem base de dados. O
disco é sempre um diretório temporário; o que depende da plataforma (fsync de
diretório, chmod) é isolado com `unittest.mock` ou protegido por `skipUnless`.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from nucleo import ficheiros

POSIX = os.name != "nt"


class _ComTemporario(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)


class FsyncDiretorioTests(unittest.TestCase):
    def test_suportado_segue_a_plataforma(self) -> None:
        self.assertEqual(ficheiros._fsync_diretorio_suportado(), os.name != "nt")

    def test_sem_suporte_e_noop(self) -> None:
        with mock.patch.object(ficheiros, "_fsync_diretorio_suportado",
                               return_value=False), \
                mock.patch.object(ficheiros.os, "open") as abrir, \
                mock.patch.object(ficheiros.os, "fsync") as fsync:
            ficheiros._fsync_diretorio(Path("qualquer"))
        abrir.assert_not_called()
        fsync.assert_not_called()

    def test_com_suporte_abre_sincroniza_e_fecha(self) -> None:
        pasta = Path("pasta")
        with mock.patch.object(ficheiros, "_fsync_diretorio_suportado",
                               return_value=True), \
                mock.patch.object(ficheiros.os, "open", return_value=7) as abrir, \
                mock.patch.object(ficheiros.os, "fsync") as fsync, \
                mock.patch.object(ficheiros.os, "close") as fechar:
            ficheiros._fsync_diretorio(pasta)
        abrir.assert_called_once_with(pasta, os.O_RDONLY)
        fsync.assert_called_once_with(7)
        fechar.assert_called_once_with(7)

    def test_falha_do_fsync_propaga_e_fecha_o_descritor(self) -> None:
        with mock.patch.object(ficheiros, "_fsync_diretorio_suportado",
                               return_value=True), \
                mock.patch.object(ficheiros.os, "open", return_value=7), \
                mock.patch.object(ficheiros.os, "fsync",
                                  side_effect=OSError("fsync")), \
                mock.patch.object(ficheiros.os, "close") as fechar:
            with self.assertRaises(OSError):
                ficheiros._fsync_diretorio(Path("pasta"))
        fechar.assert_called_once_with(7)

    def test_falha_do_open_propaga(self) -> None:
        with mock.patch.object(ficheiros, "_fsync_diretorio_suportado",
                               return_value=True), \
                mock.patch.object(ficheiros.os, "open",
                                  side_effect=FileNotFoundError):
            with self.assertRaises(FileNotFoundError):
                ficheiros._fsync_diretorio(Path("inexistente"))


class SincronizarFicheiroTests(_ComTemporario):
    def test_ficheiro_existente_sincroniza_ficheiro_e_diretorio(self) -> None:
        alvo = self.dir / "a.txt"
        alvo.write_bytes(b"x")
        with mock.patch.object(ficheiros, "_fsync_diretorio") as pasta:
            ficheiros.sincronizar_ficheiro(alvo)
        pasta.assert_called_once_with(self.dir)
        self.assertEqual(alvo.read_bytes(), b"x")

    def test_ficheiro_vazio(self) -> None:
        alvo = self.dir / "vazio"
        alvo.write_bytes(b"")
        ficheiros.sincronizar_ficheiro(alvo)
        self.assertEqual(alvo.read_bytes(), b"")

    def test_ficheiro_inexistente_propaga(self) -> None:
        with self.assertRaises(FileNotFoundError):
            ficheiros.sincronizar_ficheiro(self.dir / "nao-existe")

    def test_modo_de_abertura_depende_da_plataforma(self) -> None:
        esperado = os.O_RDONLY if os.name != "nt" else os.O_RDWR
        caminho = self.dir / "a"
        with mock.patch.object(ficheiros.os, "open", return_value=9) as abrir, \
                mock.patch.object(ficheiros.os, "fsync"), \
                mock.patch.object(ficheiros.os, "close"), \
                mock.patch.object(ficheiros, "_fsync_diretorio"):
            ficheiros.sincronizar_ficheiro(caminho)
        abrir.assert_called_once_with(caminho, esperado)

    def test_falha_do_fsync_propaga_fecha_e_nao_sincroniza_o_diretorio(self) -> None:
        with mock.patch.object(ficheiros.os, "open", return_value=9), \
                mock.patch.object(ficheiros.os, "fsync",
                                  side_effect=OSError("fsync")), \
                mock.patch.object(ficheiros.os, "close") as fechar, \
                mock.patch.object(ficheiros, "_fsync_diretorio") as pasta:
            with self.assertRaises(OSError):
                ficheiros.sincronizar_ficheiro(self.dir / "a")
        fechar.assert_called_once_with(9)
        pasta.assert_not_called()

    def test_falha_do_fsync_de_diretorio_propaga(self) -> None:
        alvo = self.dir / "a.txt"
        alvo.write_bytes(b"x")
        with mock.patch.object(ficheiros, "_fsync_diretorio",
                               side_effect=OSError("dir")):
            with self.assertRaises(OSError):
                ficheiros.sincronizar_ficheiro(alvo)


class CriarDiretorioTests(_ComTemporario):
    def test_cria_a_cadeia_toda(self) -> None:
        pasta = self.dir / "a" / "b" / "c"
        ficheiros.criar_diretorio(pasta)
        self.assertTrue(pasta.is_dir())

    def test_diretorio_existente_nao_falha(self) -> None:
        pasta = self.dir / "a"
        pasta.mkdir()
        (pasta / "f").write_bytes(b"x")
        ficheiros.criar_diretorio(pasta)
        ficheiros.criar_diretorio(pasta)
        self.assertEqual((pasta / "f").read_bytes(), b"x")

    def test_sincroniza_a_pasta_e_todos_os_pais(self) -> None:
        pasta = self.dir / "a" / "b"
        with mock.patch.object(ficheiros, "_fsync_diretorio") as sincronizar:
            ficheiros.criar_diretorio(pasta)
        self.assertEqual([c.args[0] for c in sincronizar.call_args_list],
                         [pasta, *pasta.parents])

    def test_retry_com_tudo_existente_sincroniza_na_mesma(self) -> None:
        pasta = self.dir / "a"
        pasta.mkdir()
        with mock.patch.object(ficheiros, "_fsync_diretorio") as sincronizar:
            ficheiros.criar_diretorio(pasta)
        self.assertEqual(sincronizar.call_args_list[0].args[0], pasta)
        self.assertEqual(sincronizar.call_count, 1 + len(pasta.parents))

    def test_caminho_relativo_sincroniza_ate_a_raiz_relativa(self) -> None:
        pasta = Path("a") / "b"
        with mock.patch.object(Path, "mkdir") as criar, \
                mock.patch.object(ficheiros, "_fsync_diretorio") as sincronizar:
            ficheiros.criar_diretorio(pasta)
        criar.assert_called_once_with(parents=True, exist_ok=True)
        self.assertEqual([c.args[0] for c in sincronizar.call_args_list],
                         [pasta, Path("a"), Path(".")])

    def test_caminho_que_e_ficheiro_propaga(self) -> None:
        ocupado = self.dir / "ficheiro"
        ocupado.write_bytes(b"x")
        with self.assertRaises(OSError):
            ficheiros.criar_diretorio(ocupado)

    def test_falha_do_fsync_propaga(self) -> None:
        with mock.patch.object(ficheiros, "_fsync_diretorio",
                               side_effect=OSError("dir")):
            with self.assertRaises(OSError):
                ficheiros.criar_diretorio(self.dir / "a")


class AplicarModoTests(_ComTemporario):
    def test_garantida_segue_a_plataforma(self) -> None:
        self.assertEqual(ficheiros._permissoes_garantidas(), os.name != "nt")

    def test_garantida_a_falha_do_chmod_propaga(self) -> None:
        with mock.patch.object(ficheiros, "_permissoes_garantidas",
                               return_value=True), \
                mock.patch.object(ficheiros.os, "chmod",
                                  side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                ficheiros._aplicar_modo(self.dir / "a", 0o600)

    def test_best_effort_engole_a_falha_do_chmod(self) -> None:
        with mock.patch.object(ficheiros, "_permissoes_garantidas",
                               return_value=False), \
                mock.patch.object(ficheiros.os, "chmod",
                                  side_effect=PermissionError) as chmod:
            ficheiros._aplicar_modo(self.dir / "a", 0o600)
        chmod.assert_called_once_with(self.dir / "a", 0o600)

    def test_chama_chmod_com_o_modo_pedido(self) -> None:
        for garantida in (True, False):
            with self.subTest(garantida=garantida), \
                    mock.patch.object(ficheiros, "_permissoes_garantidas",
                                      return_value=garantida), \
                    mock.patch.object(ficheiros.os, "chmod") as chmod:
                ficheiros._aplicar_modo(Path("x"), 0o640)
            chmod.assert_called_once_with(Path("x"), 0o640)


class ModoFinalTests(_ComTemporario):
    def test_modo_explicito_ganha(self) -> None:
        alvo = self.dir / "a"
        alvo.write_bytes(b"x")
        self.assertEqual(ficheiros._modo_final(alvo, 0o600), 0o600)

    def test_modo_explicito_zero_nao_e_tratado_como_ausente(self) -> None:
        self.assertEqual(ficheiros._modo_final(self.dir / "a", 0), 0)

    def test_ficheiro_novo_nasce_0o644(self) -> None:
        self.assertEqual(ficheiros._modo_final(self.dir / "nao-existe", None),
                         0o644)

    def test_sem_modo_preserva_o_do_ficheiro_existente(self) -> None:
        with mock.patch.object(Path, "stat",
                               return_value=SimpleNamespace(st_mode=0o100640)):
            self.assertEqual(ficheiros._modo_final(Path("x"), None), 0o640)

    def test_falha_do_stat_cai_em_0o644(self) -> None:
        with mock.patch.object(Path, "stat", side_effect=PermissionError):
            self.assertEqual(ficheiros._modo_final(Path("x"), None), 0o644)


class EscreverAtomicoTests(_ComTemporario):
    def _nomes(self) -> list[str]:
        return sorted(p.name for p in self.dir.iterdir())

    def test_cria_ficheiro_novo(self) -> None:
        alvo = self.dir / "novo.txt"
        ficheiros.escrever_atomico(alvo, b"ola")
        self.assertEqual(alvo.read_bytes(), b"ola")
        self.assertEqual(self._nomes(), ["novo.txt"])

    def test_substitui_o_conteudo_existente(self) -> None:
        alvo = self.dir / "a.txt"
        alvo.write_bytes(b"antigo e mais comprido")
        ficheiros.escrever_atomico(alvo, b"novo")
        self.assertEqual(alvo.read_bytes(), b"novo")
        self.assertEqual(self._nomes(), ["a.txt"])

    def test_conteudo_vazio(self) -> None:
        alvo = self.dir / "a.txt"
        alvo.write_bytes(b"antigo")
        ficheiros.escrever_atomico(alvo, b"")
        self.assertEqual(alvo.read_bytes(), b"")

    def test_conteudo_binario_e_preservado_byte_a_byte(self) -> None:
        dados = bytes(range(256)) + b"\r\n\x00"
        alvo = self.dir / "bin"
        ficheiros.escrever_atomico(alvo, dados)
        self.assertEqual(alvo.read_bytes(), dados)

    def test_diretorio_de_destino_inexistente_propaga_sem_criar_nada(self) -> None:
        with self.assertRaises(OSError):
            ficheiros.escrever_atomico(self.dir / "falta" / "a.txt", b"x")
        self.assertEqual(self._nomes(), [])

    def test_o_temp_e_criado_no_mesmo_diretorio_com_prefixo_do_alvo(self) -> None:
        alvo = self.dir / "a.txt"
        vistos: list[Path] = []
        real = ficheiros._aplicar_modo

        def espiar(caminho: Path, modo: int) -> None:
            vistos.append(caminho)
            real(caminho, modo)

        with mock.patch.object(ficheiros, "_aplicar_modo", side_effect=espiar):
            ficheiros.escrever_atomico(alvo, b"x")
        self.assertEqual(len(vistos), 1)
        self.assertEqual(vistos[0].parent, self.dir)
        self.assertTrue(vistos[0].name.startswith(".a.txt.tmp-"))

    def test_modo_explicito_e_aplicado_ao_temp(self) -> None:
        with mock.patch.object(ficheiros, "_aplicar_modo") as aplicar:
            ficheiros.escrever_atomico(self.dir / "a", b"x", modo=0o600)
        aplicar.assert_called_once()
        self.assertEqual(aplicar.call_args.args[1], 0o600)

    def test_sem_modo_ficheiro_novo_recebe_0o644(self) -> None:
        with mock.patch.object(ficheiros, "_aplicar_modo") as aplicar:
            ficheiros.escrever_atomico(self.dir / "a", b"x")
        self.assertEqual(aplicar.call_args.args[1], 0o644)

    def test_sem_modo_reescrita_usa_o_modo_do_existente(self) -> None:
        alvo = self.dir / "a"
        alvo.write_bytes(b"x")
        with mock.patch.object(ficheiros, "_modo_final",
                               wraps=ficheiros._modo_final) as final:
            ficheiros.escrever_atomico(alvo, b"y")
        final.assert_called_once_with(alvo, None)

    @unittest.skipUnless(POSIX, "bits de permissão só são garantidos em POSIX")
    def test_posix_modo_explicito_fica_no_ficheiro_final(self) -> None:
        alvo = self.dir / "segredo.env"
        ficheiros.escrever_atomico(alvo, b"TOKEN=x", modo=0o600)
        self.assertEqual(alvo.stat().st_mode & 0o777, 0o600)

    @unittest.skipUnless(POSIX, "bits de permissão só são garantidos em POSIX")
    def test_posix_ficheiro_novo_sem_modo_fica_0o644(self) -> None:
        alvo = self.dir / "novo"
        ficheiros.escrever_atomico(alvo, b"x")
        self.assertEqual(alvo.stat().st_mode & 0o777, 0o644)

    @unittest.skipUnless(POSIX, "bits de permissão só são garantidos em POSIX")
    def test_posix_reescrita_sem_modo_preserva_o_modo(self) -> None:
        alvo = self.dir / "a"
        alvo.write_bytes(b"x")
        os.chmod(alvo, 0o640)
        ficheiros.escrever_atomico(alvo, b"y")
        self.assertEqual(alvo.stat().st_mode & 0o777, 0o640)

    def test_falha_do_replace_remove_o_temp_e_preserva_o_antigo(self) -> None:
        alvo = self.dir / "a.txt"
        alvo.write_bytes(b"antigo")
        with mock.patch.object(ficheiros.os, "replace",
                               side_effect=OSError("replace")):
            with self.assertRaises(OSError):
                ficheiros.escrever_atomico(alvo, b"novo")
        self.assertEqual(alvo.read_bytes(), b"antigo")
        self.assertEqual(self._nomes(), ["a.txt"])

    def test_falha_do_fsync_do_ficheiro_nao_publica_nada(self) -> None:
        alvo = self.dir / "a.txt"
        with mock.patch.object(ficheiros.os, "fsync",
                               side_effect=OSError("fsync")):
            with self.assertRaises(OSError):
                ficheiros.escrever_atomico(alvo, b"novo")
        self.assertEqual(self._nomes(), [])

    def test_falha_do_chmod_em_posix_aborta_e_remove_o_temp(self) -> None:
        alvo = self.dir / "a.txt"
        alvo.write_bytes(b"antigo")
        with mock.patch.object(ficheiros, "_permissoes_garantidas",
                               return_value=True), \
                mock.patch.object(ficheiros.os, "chmod",
                                  side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                ficheiros.escrever_atomico(alvo, b"novo", modo=0o600)
        self.assertEqual(alvo.read_bytes(), b"antigo")
        self.assertEqual(self._nomes(), ["a.txt"])

    def test_falha_do_chmod_best_effort_nao_impede_a_escrita(self) -> None:
        alvo = self.dir / "a.txt"
        with mock.patch.object(ficheiros, "_permissoes_garantidas",
                               return_value=False), \
                mock.patch.object(ficheiros.os, "chmod",
                                  side_effect=PermissionError):
            ficheiros.escrever_atomico(alvo, b"novo", modo=0o600)
        self.assertEqual(alvo.read_bytes(), b"novo")

    def test_falha_do_fsync_do_diretorio_propaga(self) -> None:
        alvo = self.dir / "a.txt"
        with mock.patch.object(ficheiros, "_fsync_diretorio",
                               side_effect=OSError("dir")) as pasta:
            with self.assertRaises(OSError):
                ficheiros.escrever_atomico(alvo, b"novo")
        pasta.assert_called_once_with(self.dir)
        # O rename já tinha acontecido; não sobra nenhum temp.
        self.assertEqual(self._nomes(), ["a.txt"])

    def test_interrupcao_tambem_remove_o_temp_e_repropaga(self) -> None:
        alvo = self.dir / "a.txt"
        with mock.patch.object(ficheiros.os, "replace",
                               side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                ficheiros.escrever_atomico(alvo, b"novo")
        self.assertEqual(self._nomes(), [])

    def test_falha_a_remover_o_temp_nao_esconde_o_erro_original(self) -> None:
        alvo = self.dir / "a.txt"
        with mock.patch.object(ficheiros.os, "replace",
                               side_effect=OSError("replace")), \
                mock.patch.object(Path, "unlink",
                                  side_effect=PermissionError("unlink")):
            with self.assertRaises(OSError) as ctx:
                ficheiros.escrever_atomico(alvo, b"novo")
        self.assertEqual(str(ctx.exception), "replace")

    def test_so_remove_o_temp_proprio_e_deixa_outros_ficheiros(self) -> None:
        alheio = self.dir / ".a.txt.tmp-alheio"
        alheio.write_bytes(b"humano")
        alvo = self.dir / "a.txt"
        with mock.patch.object(ficheiros.os, "replace",
                               side_effect=OSError("replace")):
            with self.assertRaises(OSError):
                ficheiros.escrever_atomico(alvo, b"novo")
        self.assertEqual(self._nomes(), [".a.txt.tmp-alheio"])
        self.assertEqual(alheio.read_bytes(), b"humano")

    def test_duas_escritas_seguidas_deixam_so_a_ultima(self) -> None:
        alvo = self.dir / "a.txt"
        ficheiros.escrever_atomico(alvo, b"1")
        ficheiros.escrever_atomico(alvo, b"2")
        self.assertEqual(alvo.read_bytes(), b"2")
        self.assertEqual(self._nomes(), ["a.txt"])


class SincronizarArvoreTests(_ComTemporario):
    def _arvore(self) -> Path:
        raiz = self.dir / "raiz"
        (raiz / "a" / "b").mkdir(parents=True)
        (raiz / "a" / "b" / "fundo.txt").write_bytes(b"1")
        (raiz / "a" / "meio.txt").write_bytes(b"2")
        return raiz

    def test_pasta_vazia_so_sincroniza_a_propria_pasta(self) -> None:
        raiz = self.dir / "vazia"
        raiz.mkdir()
        with mock.patch.object(ficheiros, "_fsync_diretorio") as pasta, \
                mock.patch.object(ficheiros.os, "fsync") as fsync:
            ficheiros.sincronizar_arvore(raiz)
        pasta.assert_called_once_with(raiz)
        fsync.assert_not_called()

    def test_sincroniza_todos_os_ficheiros_e_diretorios(self) -> None:
        raiz = self._arvore()
        with mock.patch.object(ficheiros, "_fsync_diretorio") as pasta, \
                mock.patch.object(ficheiros.os, "fsync") as fsync:
            ficheiros.sincronizar_arvore(raiz)
        self.assertEqual(fsync.call_count, 2)
        self.assertEqual({c.args[0] for c in pasta.call_args_list},
                         {raiz, raiz / "a", raiz / "a" / "b"})

    def test_diretorios_mais_fundos_primeiro_e_a_raiz_no_fim(self) -> None:
        raiz = self._arvore()
        with mock.patch.object(ficheiros, "_fsync_diretorio") as pasta, \
                mock.patch.object(ficheiros.os, "fsync"):
            ficheiros.sincronizar_arvore(raiz)
        ordem = [c.args[0] for c in pasta.call_args_list]
        self.assertEqual(ordem, [raiz / "a" / "b", raiz / "a", raiz])

    def test_funciona_sem_mocks(self) -> None:
        raiz = self._arvore()
        ficheiros.sincronizar_arvore(raiz)
        self.assertEqual((raiz / "a" / "b" / "fundo.txt").read_bytes(), b"1")
        self.assertEqual((raiz / "a" / "meio.txt").read_bytes(), b"2")

    def test_symlinks_sao_ignorados(self) -> None:
        raiz = self.dir / "raiz"
        raiz.mkdir()
        fora = self.dir / "fora.txt"
        fora.write_bytes(b"x")
        try:
            (raiz / "ligacao").symlink_to(fora)
            (raiz / "pendente").symlink_to(self.dir / "nao-existe")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks indisponíveis nesta plataforma")
        with mock.patch.object(ficheiros, "_fsync_diretorio") as pasta, \
                mock.patch.object(ficheiros.os, "fsync") as fsync:
            ficheiros.sincronizar_arvore(raiz)
        fsync.assert_not_called()
        pasta.assert_called_once_with(raiz)

    def test_falha_do_fsync_de_ficheiro_propaga_e_fecha_o_descritor(self) -> None:
        raiz = self.dir / "raiz"
        raiz.mkdir()
        (raiz / "f").write_bytes(b"x")
        with mock.patch.object(ficheiros.os, "fsync",
                               side_effect=OSError("fsync")), \
                mock.patch.object(ficheiros.os, "close",
                                  wraps=os.close) as fechar:
            with self.assertRaises(OSError):
                ficheiros.sincronizar_arvore(raiz)
        fechar.assert_called_once()

    def test_falha_do_fsync_de_diretorio_propaga(self) -> None:
        raiz = self._arvore()
        with mock.patch.object(ficheiros, "_fsync_diretorio",
                               side_effect=OSError("dir")), \
                mock.patch.object(ficheiros.os, "fsync"):
            with self.assertRaises(OSError):
                ficheiros.sincronizar_arvore(raiz)


if __name__ == "__main__":
    unittest.main()
