"""Testes de `descoberta/revisao.py` — a revisão humana dos candidatos.

Documentam o comportamento atual do módulo, sem rede nem base de dados: o
acesso ao registo (`registo.obter`, `registo.gravar_decisao`,
`registo.gravar_edicao`) e o carimbo `agora` são substituídos por mocks, e a
ligação `con` é um objeto opaco. O SQL não é testado aqui.
"""

from __future__ import annotations

import unittest
from unittest import mock

from descoberta import revisao
from descoberta.candidatos import LIMITE_AFIRMACAO, Candidato, ErroCandidato

ID = "kc_" + "a" * 32
AGORA = "2026-01-02T03:04:05Z"


def _candidato(estado: str = "a_rever", afirmacao: str = "Trocas em 30 dias.",
               **extra) -> Candidato:
    return Candidato(id=ID, dedupe_key="chave", loja="loja", tipo="POLICY",
                     afirmacao=afirmacao, estado=estado, **extra)


class _Base(unittest.TestCase):
    """Isola o registo e o relógio; `self.con` é só um marcador."""

    def setUp(self) -> None:
        self.con = object()
        self.obter = self._patch(revisao.registo, "obter")
        self.gravar_decisao = self._patch(revisao.registo, "gravar_decisao")
        self.gravar_edicao = self._patch(revisao.registo, "gravar_edicao")
        self._patch(revisao, "agora", return_value=AGORA)

    def _patch(self, alvo, nome: str, **kwargs) -> mock.MagicMock:
        patcher = mock.patch.object(alvo, nome, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def _sem_escrita(self) -> None:
        self.gravar_decisao.assert_not_called()
        self.gravar_edicao.assert_not_called()


class ConstantesTests(unittest.TestCase):
    def test_decisoes(self) -> None:
        self.assertEqual(revisao._DECISOES, {"aprovar": "aprovado",
                                             "rejeitar": "rejeitado",
                                             "perguntar": "perguntar"})

    def test_acoes_incluem_editar_no_fim(self) -> None:
        self.assertEqual(revisao.ACOES,
                         ("aprovar", "rejeitar", "perguntar", "editar"))


class AlvoTests(_Base):
    def test_devolve_o_candidato_a_rever(self) -> None:
        c = _candidato()
        self.obter.return_value = c
        self.assertIs(revisao._alvo(self.con, ID, "Ana", "aprovar"), c)
        self.obter.assert_called_once_with(self.con, ID)

    def test_por_vazio_recusa_sem_consultar_o_registo(self) -> None:
        for por in ("", "   ", "\t\n"):
            with self.subTest(por=repr(por)):
                with self.assertRaises(ErroCandidato) as ctx:
                    revisao._alvo(self.con, ID, por, "rejeitar")
                self.assertIn("rejeitar", str(ctx.exception))
                self.assertIn("--por", str(ctx.exception))
        self.obter.assert_not_called()

    def test_candidato_inexistente(self) -> None:
        self.obter.return_value = None
        with self.assertRaises(ErroCandidato) as ctx:
            revisao._alvo(self.con, ID, "Ana", "aprovar")
        self.assertIn(ID, str(ctx.exception))
        self.assertIn("não existe", str(ctx.exception))

    def test_estados_ja_revistos_sao_recusados(self) -> None:
        for estado in ("aprovado", "editado", "rejeitado", "perguntar"):
            with self.subTest(estado=estado):
                self.obter.return_value = _candidato(estado=estado)
                with self.assertRaises(ErroCandidato) as ctx:
                    revisao._alvo(self.con, ID, "Ana", "aprovar")
                self.assertIn(f"'{estado}'", str(ctx.exception))
                self.assertIn("a_rever", str(ctx.exception))

    def test_erro_de_candidato_e_value_error(self) -> None:
        self.obter.return_value = None
        with self.assertRaises(ValueError):
            revisao._alvo(self.con, ID, "Ana", "aprovar")


class DecisoesTests(_Base):
    """aprovar, rejeitar e perguntar partilham `_decidir`."""

    CASOS = (
        ("aprovar", revisao.aprovar, "aprovado"),
        ("rejeitar", revisao.rejeitar, "rejeitado"),
        ("perguntar", revisao.perguntar, "perguntar"),
    )

    def test_grava_o_estado_certo_e_devolve_o_candidato_relido(self) -> None:
        for nome, funcao, estado in self.CASOS:
            with self.subTest(acao=nome):
                self.gravar_decisao.reset_mock()
                antes = _candidato()
                depois = _candidato(estado=estado, revisto_por="Ana")
                self.obter.side_effect = [antes, depois]
                resultado = funcao(self.con, ID, por="Ana", nota="porque sim")
                self.assertIs(resultado, depois)
                self.gravar_decisao.assert_called_once_with(
                    self.con, ID, estado, "Ana", AGORA, "porque sim")
                self.gravar_edicao.assert_not_called()

    def test_nota_por_omissao_e_vazia(self) -> None:
        for nome, funcao, estado in self.CASOS:
            with self.subTest(acao=nome):
                self.gravar_decisao.reset_mock()
                self.obter.side_effect = [_candidato(), _candidato(estado=estado)]
                funcao(self.con, ID, por="Ana")
                self.gravar_decisao.assert_called_once_with(
                    self.con, ID, estado, "Ana", AGORA, "")

    def test_por_e_aparado_antes_de_gravar(self) -> None:
        self.obter.side_effect = [_candidato(), _candidato(estado="aprovado")]
        revisao.aprovar(self.con, ID, por="  Ana  ")
        self.assertEqual(self.gravar_decisao.call_args.args[3], "Ana")

    def test_nota_nao_e_aparada(self) -> None:
        self.obter.side_effect = [_candidato(), _candidato(estado="aprovado")]
        revisao.aprovar(self.con, ID, por="Ana", nota="  nota  ")
        self.assertEqual(self.gravar_decisao.call_args.args[5], "  nota  ")

    def test_por_vazio_nao_grava(self) -> None:
        for nome, funcao, _ in self.CASOS:
            with self.subTest(acao=nome):
                with self.assertRaises(ErroCandidato) as ctx:
                    funcao(self.con, ID, por="  ")
                self.assertIn(nome, str(ctx.exception))
        self._sem_escrita()

    def test_candidato_inexistente_nao_grava(self) -> None:
        self.obter.return_value = None
        for nome, funcao, _ in self.CASOS:
            with self.subTest(acao=nome):
                with self.assertRaises(ErroCandidato):
                    funcao(self.con, ID, por="Ana")
        self._sem_escrita()

    def test_candidato_ja_revisto_nao_grava(self) -> None:
        self.obter.return_value = _candidato(estado="rejeitado")
        for nome, funcao, _ in self.CASOS:
            with self.subTest(acao=nome):
                with self.assertRaises(ErroCandidato):
                    funcao(self.con, ID, por="Ana")
        self._sem_escrita()

    def test_candidato_que_desaparece_depois_de_gravar(self) -> None:
        self.obter.side_effect = [_candidato(), None]
        with self.assertRaises(ErroCandidato) as ctx:
            revisao.aprovar(self.con, ID, por="Ana")
        self.assertIn("desapareceu", str(ctx.exception))
        self.gravar_decisao.assert_called_once()

    def test_erro_do_registo_propaga(self) -> None:
        self.obter.return_value = _candidato()
        self.gravar_decisao.side_effect = ErroCandidato("falhou")
        with self.assertRaises(ErroCandidato):
            revisao.rejeitar(self.con, ID, por="Ana")


class EditarTests(_Base):
    def test_grava_a_edicao_e_devolve_o_candidato_relido(self) -> None:
        depois = _candidato(estado="editado", afirmacao="Trocas em 14 dias.")
        self.obter.side_effect = [_candidato(), depois]
        resultado = revisao.editar(self.con, ID, texto="Trocas em 14 dias.",
                                   por="Ana", nota="corrigido")
        self.assertIs(resultado, depois)
        self.gravar_edicao.assert_called_once_with(
            self.con, ID, "Trocas em 14 dias.", "Ana", AGORA, "corrigido")
        self.gravar_decisao.assert_not_called()

    def test_nota_por_omissao_e_vazia(self) -> None:
        self.obter.side_effect = [_candidato(), _candidato(estado="editado")]
        revisao.editar(self.con, ID, texto="Outro texto.", por="Ana")
        self.assertEqual(self.gravar_edicao.call_args.args[5], "")

    def test_por_e_aparado_mas_o_texto_nao(self) -> None:
        self.obter.side_effect = [_candidato(), _candidato(estado="editado")]
        revisao.editar(self.con, ID, texto="  Outro texto.  ", por="  Ana ")
        args = self.gravar_edicao.call_args.args
        self.assertEqual(args[2], "  Outro texto.  ")
        self.assertEqual(args[3], "Ana")

    def test_por_vazio(self) -> None:
        with self.assertRaises(ErroCandidato) as ctx:
            revisao.editar(self.con, ID, texto="Novo.", por=" ")
        self.assertIn("--por", str(ctx.exception))
        self.obter.assert_not_called()
        self._sem_escrita()

    def test_candidato_inexistente(self) -> None:
        self.obter.return_value = None
        with self.assertRaises(ErroCandidato) as ctx:
            revisao.editar(self.con, ID, texto="Novo.", por="Ana")
        self.assertIn("não existe", str(ctx.exception))
        self._sem_escrita()

    def test_candidato_ja_revisto(self) -> None:
        for estado in ("aprovado", "editado", "rejeitado", "perguntar"):
            with self.subTest(estado=estado):
                self.obter.return_value = _candidato(estado=estado)
                with self.assertRaises(ErroCandidato) as ctx:
                    revisao.editar(self.con, ID, texto="Novo.", por="Ana")
                self.assertIn(f"'{estado}'", str(ctx.exception))
        self._sem_escrita()

    def test_texto_vazio_ou_so_espacos(self) -> None:
        self.obter.return_value = _candidato()
        for texto in ("", "   ", "\n\t"):
            with self.subTest(texto=repr(texto)):
                with self.assertRaises(ErroCandidato) as ctx:
                    revisao.editar(self.con, ID, texto=texto, por="Ana")
                self.assertIn("--texto", str(ctx.exception))
        self._sem_escrita()

    def test_texto_acima_do_limite(self) -> None:
        self.obter.return_value = _candidato()
        texto = "x" * (LIMITE_AFIRMACAO + 1)
        with self.assertRaises(ErroCandidato) as ctx:
            revisao.editar(self.con, ID, texto=texto, por="Ana")
        self.assertIn(str(LIMITE_AFIRMACAO + 1), str(ctx.exception))
        self.assertIn(f"limite {LIMITE_AFIRMACAO}", str(ctx.exception))
        self._sem_escrita()

    def test_texto_no_limite_e_aceite(self) -> None:
        self.obter.side_effect = [_candidato(), _candidato(estado="editado")]
        texto = "x" * LIMITE_AFIRMACAO
        revisao.editar(self.con, ID, texto=texto, por="Ana")
        self.gravar_edicao.assert_called_once()
        self.assertEqual(self.gravar_edicao.call_args.args[2], texto)

    def test_texto_igual_ao_atual_e_recusado(self) -> None:
        self.obter.return_value = _candidato(afirmacao="Igual.")
        with self.assertRaises(ErroCandidato) as ctx:
            revisao.editar(self.con, ID, texto="Igual.", por="Ana")
        self.assertIn("aprovar", str(ctx.exception))
        self._sem_escrita()

    def test_comparacao_com_o_atual_e_exata(self) -> None:
        # Diferença só de espaços ou de caixa conta como texto diferente.
        for texto in ("Igual. ", "igual."):
            with self.subTest(texto=texto):
                self.gravar_edicao.reset_mock()
                self.obter.side_effect = [_candidato(afirmacao="Igual."),
                                          _candidato(estado="editado")]
                revisao.editar(self.con, ID, texto=texto, por="Ana")
                self.gravar_edicao.assert_called_once()

    def test_compara_com_a_afirmacao_atual_e_nao_com_a_original(self) -> None:
        self.obter.side_effect = [
            _candidato(afirmacao="Atual.", afirmacao_original="Original."),
            _candidato(estado="editado"),
        ]
        revisao.editar(self.con, ID, texto="Original.", por="Ana")
        self.gravar_edicao.assert_called_once()

    def test_ordem_das_verificacoes(self) -> None:
        # O estado do candidato é verificado antes do texto.
        self.obter.return_value = _candidato(estado="aprovado")
        with self.assertRaises(ErroCandidato) as ctx:
            revisao.editar(self.con, ID, texto="", por="Ana")
        self.assertIn("'aprovado'", str(ctx.exception))
        # E a autoria antes de tudo.
        with self.assertRaises(ErroCandidato) as ctx:
            revisao.editar(self.con, ID, texto="", por="")
        self.assertIn("--por", str(ctx.exception))

    def test_candidato_que_desaparece_depois_de_gravar(self) -> None:
        self.obter.side_effect = [_candidato(), None]
        with self.assertRaises(ErroCandidato) as ctx:
            revisao.editar(self.con, ID, texto="Novo.", por="Ana")
        self.assertIn("desapareceu", str(ctx.exception))
        self.gravar_edicao.assert_called_once()

    def test_erro_do_registo_propaga(self) -> None:
        self.obter.return_value = _candidato()
        self.gravar_edicao.side_effect = ErroCandidato("falhou")
        with self.assertRaises(ErroCandidato):
            revisao.editar(self.con, ID, texto="Novo.", por="Ana")


if __name__ == "__main__":
    unittest.main()
