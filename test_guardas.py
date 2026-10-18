"""Testes de `admissao/guardas.py` -- as invariantes verificadas antes de escrever.

Documentam o comportamento atual do módulo, sem rede nem base de dados. As
guardas são funções puras sobre texto, exceto duas: `confirmar_fora_do_exemplo`
resolve caminhos (por isso a pasta de exemplo é substituída por uma pasta
temporária) e `provar_prompt` chama o `montar_prompt` real, que só formata
texto em memória -- não lê nem escreve nada.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from admissao import guardas
from admissao.guardas import (
    EXEMPLO,
    PERMITIDAS,
    GuardaFalhou,
    confirmar_chavetas,
    confirmar_fim,
    confirmar_fora_do_exemplo,
    confirmar_knowledge_plana,
    confirmar_lf,
    confirmar_prazo,
    provar_prompt,
)


class Constantes(unittest.TestCase):
    def test_guarda_falhou_e_um_runtime_error(self):
        self.assertTrue(issubclass(GuardaFalhou, RuntimeError))

    def test_campos_permitidos(self):
        self.assertEqual(
            PERMITIDAS,
            frozenset({"empresa", "assinatura", "base", "limiar_urgencia",
                       "frequencia_urgente"}),
        )

    def test_voz_e_exemplos_nao_sao_campos_permitidos(self):
        self.assertNotIn("voz", PERMITIDAS)
        self.assertNotIn("exemplos", PERMITIDAS)

    def test_exemplo_aponta_para_a_loja_de_referencia(self):
        self.assertEqual(EXEMPLO, Path("lojas/exemplo"))


class ConfirmarChavetas(unittest.TestCase):
    def _falha(self, texto: str, onde: str = "voz.md") -> str:
        with self.assertRaises(GuardaFalhou) as ctx:
            confirmar_chavetas(texto, onde)
        return str(ctx.exception)

    def test_texto_vazio_passa(self):
        self.assertIsNone(confirmar_chavetas("", "voz.md"))

    def test_texto_sem_chavetas_passa(self):
        self.assertIsNone(confirmar_chavetas("Olá,\nbom dia.\n", "voz.md"))

    def test_cada_campo_permitido_passa(self):
        for nome in sorted(PERMITIDAS):
            with self.subTest(nome=nome):
                self.assertIsNone(confirmar_chavetas("{" + nome + "}", "voz.md"))

    def test_todos_os_campos_no_mesmo_texto(self):
        texto = "{empresa} {assinatura} {base} {limiar_urgencia} {frequencia_urgente}"
        self.assertIsNone(confirmar_chavetas(texto, "voz.md"))

    def test_chavetas_duplicadas_passam(self):
        for texto in ("{{", "}}", "{{}}", "{{{{", "{{texto}}"):
            with self.subTest(texto=texto):
                self.assertIsNone(confirmar_chavetas(texto, "voz.md"))

    def test_json_com_chavetas_duplicadas_passa(self):
        self.assertIsNone(confirmar_chavetas('{{"acao": "rascunhar"}}', "exemplos.md"))

    def test_campo_permitido_entre_chavetas_duplicadas_passa(self):
        self.assertIsNone(confirmar_chavetas("{{{empresa}}}", "voz.md"))

    def test_chaveta_a_fechar_sozinha(self):
        mensagem = self._falha("texto } texto")
        self.assertEqual(mensagem, "voz.md: chaveta a fechar sozinha, linha 1")

    def test_chaveta_a_fechar_sozinha_depois_de_duplicada(self):
        self.assertIn("a fechar sozinha", self._falha("{{}"))

    def test_chaveta_a_fechar_sozinha_depois_de_campo_valido(self):
        self.assertIn("a fechar sozinha", self._falha("{empresa}}"))

    def test_chaveta_a_abrir_e_nunca_fechada(self):
        mensagem = self._falha("texto { texto")
        self.assertEqual(mensagem, "voz.md: chaveta aberta e nunca fechada, linha 1")

    def test_chaveta_aberta_depois_de_duplicada(self):
        self.assertIn("nunca fechada", self._falha("{{{"))

    def test_chaveta_aberta_sozinha_no_fim(self):
        self.assertIn("nunca fechada", self._falha("{"))

    def test_campo_desconhecido(self):
        mensagem = self._falha("Olá {xyz}")
        self.assertIn("voz.md: {xyz} na linha 1 não é um campo do prompt.", mensagem)
        self.assertIn(
            "Conhecidos: assinatura, base, empresa, frequencia_urgente, limiar_urgencia.",
            mensagem,
        )
        self.assertIn("duplique as chavetas", mensagem)

    def test_chavetas_vazias_sao_campo_desconhecido(self):
        self.assertIn("{} na linha 1", self._falha("{}"))

    def test_voz_e_exemplos_sao_campos_desconhecidos(self):
        for nome in ("voz", "exemplos"):
            with self.subTest(nome=nome):
                self.assertIn("{" + nome + "} na linha 1", self._falha("{" + nome + "}"))

    def test_nome_do_campo_distingue_maiusculas(self):
        self.assertIn("{Empresa} na linha 1", self._falha("{Empresa}"))

    def test_onde_aparece_no_inicio_da_mensagem(self):
        mensagem = self._falha("}", onde="lojas/x/prompt/voz.md")
        self.assertTrue(mensagem.startswith("lojas/x/prompt/voz.md: "))

    def test_linha_da_chaveta_a_fechar_sozinha(self):
        self.assertEqual(
            self._falha("a\nb\n}"),
            "voz.md: chaveta a fechar sozinha, linha 3",
        )

    def test_linha_da_chaveta_nunca_fechada(self):
        self.assertEqual(
            self._falha("ola\n{abc"),
            "voz.md: chaveta aberta e nunca fechada, linha 2",
        )

    def test_linha_do_campo_desconhecido(self):
        self.assertIn("{xyz} na linha 3", self._falha("a\nb\n{xyz}"))

    def test_campos_validos_nas_linhas_anteriores_nao_atrapalham(self):
        self.assertIn("{xyz} na linha 2", self._falha("{empresa}\n{xyz}"))

    def test_falha_na_primeira_chaveta_problematica(self):
        mensagem = self._falha("{xyz}\n}")
        self.assertIn("{xyz} na linha 1", mensagem)


class ConfirmarPrazo(unittest.TestCase):
    def _falha(self, base: str, dias: int) -> str:
        with self.assertRaises(GuardaFalhou) as ctx:
            confirmar_prazo(base, dias)
        return str(ctx.exception)

    def test_base_com_o_prazo_passa(self):
        self.assertIsNone(confirmar_prazo("Devoluções num prazo de 14 dias.", 14))

    def test_prazo_sem_prosa_de_prazo_passa(self):
        self.assertIsNone(confirmar_prazo("Tem 14 dias para devolver.", 14))

    def test_prazo_repetido_igual_passa(self):
        base = "prazo de 14 dias. Repetimos: prazo de 14 dias."
        self.assertIsNone(confirmar_prazo(base, 14))

    def test_outros_numeros_de_dias_fora_da_prosa_de_prazo_passam(self):
        base = "Tem 14 dias para devolver. A entrega demora 3 dias."
        self.assertIsNone(confirmar_prazo(base, 14))

    def test_base_vazia_falha(self):
        self.assertIn("a base não diz «14 dias» em lado nenhum", self._falha("", 14))

    def test_base_sem_o_prazo_falha(self):
        mensagem = self._falha("Aceitamos devoluções.", 14)
        self.assertEqual(
            mensagem,
            "a base não diz «14 dias» em lado nenhum, e o loja.toml vai dizer "
            "prazo_devolucao_dias = 14",
        )

    def test_base_com_outro_prazo_em_vez_do_esperado_falha_por_falta(self):
        mensagem = self._falha("prazo de 30 dias", 14)
        self.assertIn("a base não diz «14 dias» em lado nenhum", mensagem)

    def test_segundo_prazo_em_prosa_falha(self):
        base = "Tem 14 dias. Mas o prazo de 30 dias aplica-se a outros casos."
        mensagem = self._falha(base, 14)
        self.assertIn("«prazo de 30 dias»", mensagem)
        self.assertIn("além do prazo de devolução (14)", mensagem)
        self.assertIn("dois números diferentes", mensagem)

    def test_varios_prazos_diferentes_vao_ordenados_e_sem_repetir(self):
        base = ("prazo de 14 dias; prazo de 30 dias; prazo de 10 dias; "
                "prazo de 30 dias")
        self.assertIn("«prazo de 10, 30 dias»", self._falha(base, 14))

    def test_prazo_esperado_nao_conta_como_outro(self):
        base = "prazo de 14 dias e prazo de 30 dias"
        mensagem = self._falha(base, 14)
        self.assertNotIn("14,", mensagem)
        self.assertIn("«prazo de 30 dias»", mensagem)

    def test_correspondencia_do_prazo_e_por_substring(self):
        # "14 dias" procura-se como texto simples: "114 dias" também o contém.
        self.assertIsNone(confirmar_prazo("Tem 114 dias para devolver.", 14))

    def test_prazo_em_prosa_com_mais_digitos_conta_como_outro(self):
        # A prosa, ao contrário, é comparada pelo número inteiro (\d+).
        mensagem = self._falha("prazo de 114 dias", 14)
        self.assertIn("«prazo de 114 dias»", mensagem)

    def test_zero_dias_passa_se_a_base_disser_zero_dias(self):
        self.assertIsNone(confirmar_prazo("Não há devoluções: 0 dias.", 0))
        self.assertIsNone(confirmar_prazo("prazo de 0 dias", 0))

    def test_zero_dias_sem_a_frase_falha(self):
        mensagem = self._falha("Aceitamos devoluções.", 0)
        self.assertIn("a base não diz «0 dias» em lado nenhum", mensagem)
        self.assertIn("prazo_devolucao_dias = 0", mensagem)

    def test_zero_dias_com_outro_prazo_em_prosa_falha(self):
        mensagem = self._falha("0 dias; prazo de 14 dias", 0)
        self.assertIn("«prazo de 14 dias»", mensagem)


class ConfirmarFim(unittest.TestCase):
    def test_texto_com_o_sufixo_passa(self):
        self.assertIsNone(confirmar_fim("Voz da loja.\n\n", "\n\n", "voz.md"))

    def test_texto_so_com_o_sufixo_passa(self):
        self.assertIsNone(confirmar_fim("\n\n", "\n\n", "voz.md"))

    def test_sufixo_vazio_passa_sempre(self):
        self.assertIsNone(confirmar_fim("", "", "voz.md"))
        self.assertIsNone(confirmar_fim("qualquer coisa", "", "voz.md"))

    def test_texto_sem_o_sufixo_falha(self):
        with self.assertRaises(GuardaFalhou) as ctx:
            confirmar_fim("Voz da loja.\n", "\n\n", "voz.md")
        self.assertEqual(
            str(ctx.exception),
            "voz.md tem de acabar em '\\n\\n', e acaba em 'ja.\\n'",
        )

    def test_mensagem_mostra_so_os_ultimos_quatro_caracteres(self):
        with self.assertRaises(GuardaFalhou) as ctx:
            confirmar_fim("abcdefgh", "\n", "x")
        self.assertIn("e acaba em 'efgh'", str(ctx.exception))

    def test_texto_curto_mostra_o_que_tem(self):
        with self.assertRaises(GuardaFalhou) as ctx:
            confirmar_fim("ab", "\n", "x")
        self.assertIn("e acaba em 'ab'", str(ctx.exception))

    def test_texto_vazio_com_sufixo_falha(self):
        with self.assertRaises(GuardaFalhou) as ctx:
            confirmar_fim("", "\n", "x")
        self.assertIn("e acaba em ''", str(ctx.exception))

    def test_sufixo_so_conta_no_fim(self):
        with self.assertRaises(GuardaFalhou):
            confirmar_fim("\n\nresto", "\n\n", "voz.md")

    def test_sufixo_com_um_byte_a_mais_falha_se_nao_for_o_fim(self):
        with self.assertRaises(GuardaFalhou):
            confirmar_fim("texto\n\n ", "\n\n", "voz.md")


class ConfirmarLf(unittest.TestCase):
    def test_texto_vazio_passa(self):
        self.assertIsNone(confirmar_lf("", "voz.md"))

    def test_texto_com_lf_passa(self):
        self.assertIsNone(confirmar_lf("linha 1\nlinha 2\n", "voz.md"))

    def test_crlf_falha(self):
        with self.assertRaises(GuardaFalhou) as ctx:
            confirmar_lf("linha 1\r\nlinha 2\n", "voz.md")
        self.assertEqual(
            str(ctx.exception), "voz.md tem CR: os ficheiros do prompt são LF")

    def test_cr_sozinho_falha(self):
        with self.assertRaises(GuardaFalhou):
            confirmar_lf("linha 1\rlinha 2", "exemplos.md")

    def test_cr_no_fim_falha(self):
        with self.assertRaises(GuardaFalhou):
            confirmar_lf("texto\r", "voz.md")

    def test_onde_aparece_na_mensagem(self):
        with self.assertRaises(GuardaFalhou) as ctx:
            confirmar_lf("\r", "lojas/x/voz.md")
        self.assertTrue(str(ctx.exception).startswith("lojas/x/voz.md tem CR"))


class ConfirmarForaDoExemplo(unittest.TestCase):
    """A pasta de exemplo é trocada por uma temporária: `EXEMPLO` é relativa
    ao diretório de trabalho e o teste não pode depender de onde corre."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name).resolve()
        self.exemplo = self.raiz / "lojas" / "exemplo"
        (self.exemplo / "prompt").mkdir(parents=True)
        (self.raiz / "lojas" / "outra").mkdir()
        patcher = mock.patch.object(guardas, "EXEMPLO", self.exemplo)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_propria_pasta_de_exemplo_falha(self):
        with self.assertRaises(GuardaFalhou) as ctx:
            confirmar_fora_do_exemplo(self.exemplo)
        mensagem = str(ctx.exception)
        self.assertIn(f"{self.exemplo} está dentro de {self.exemplo}", mensagem)
        self.assertIn("loja de referência dos testes", mensagem)

    def test_ficheiro_dentro_do_exemplo_falha(self):
        with self.assertRaises(GuardaFalhou):
            confirmar_fora_do_exemplo(self.exemplo / "loja.toml")

    def test_ficheiro_numa_subpasta_do_exemplo_falha(self):
        with self.assertRaises(GuardaFalhou):
            confirmar_fora_do_exemplo(self.exemplo / "prompt" / "voz.md")

    def test_caminho_que_so_resolve_para_o_exemplo_falha(self):
        destino = self.raiz / "lojas" / "outra" / ".." / "exemplo" / "loja.toml"
        with self.assertRaises(GuardaFalhou):
            confirmar_fora_do_exemplo(destino)

    def test_outra_loja_passa(self):
        self.assertIsNone(
            confirmar_fora_do_exemplo(self.raiz / "lojas" / "outra" / "loja.toml"))

    def test_pasta_pai_do_exemplo_passa(self):
        self.assertIsNone(confirmar_fora_do_exemplo(self.raiz / "lojas"))

    def test_pasta_com_o_mesmo_prefixo_passa(self):
        self.assertIsNone(
            confirmar_fora_do_exemplo(self.raiz / "lojas" / "exemplo2" / "loja.toml"))

    def test_caminho_que_nao_existe_passa_se_for_fora(self):
        self.assertIsNone(
            confirmar_fora_do_exemplo(self.raiz / "lojas" / "nova" / "loja.toml"))

    def test_caminho_que_nao_existe_falha_se_for_dentro(self):
        with self.assertRaises(GuardaFalhou):
            confirmar_fora_do_exemplo(self.exemplo / "nao" / "existe.md")


class ConfirmarKnowledgePlana(unittest.TestCase):
    def test_lista_vazia_passa(self):
        self.assertIsNone(confirmar_knowledge_plana([]))

    def test_md_no_topo_da_knowledge_passa(self):
        self.assertIsNone(confirmar_knowledge_plana(
            [Path("lojas/x/knowledge/devolucoes.md"), Path("lojas/x/knowledge/faq.md")]))

    def test_caminhos_fora_da_knowledge_sao_ignorados(self):
        self.assertIsNone(confirmar_knowledge_plana([
            Path("lojas/x/prompt/voz.md"),
            Path("lojas/x/prompt/sub/notas.txt"),
            Path("loja.toml"),
        ]))

    def test_so_o_nome_exato_knowledge_conta(self):
        self.assertIsNone(confirmar_knowledge_plana(
            [Path("lojas/x/knowledge-antiga/sub/notas.txt")]))

    def test_subpasta_falha(self):
        caminho = Path("lojas/x/knowledge/sub/faq.md")
        with self.assertRaises(GuardaFalhou) as ctx:
            confirmar_knowledge_plana([caminho])
        self.assertEqual(
            str(ctx.exception), f"{caminho}: a knowledge/ é plana, sem subpastas")

    def test_subpasta_mais_funda_falha(self):
        with self.assertRaises(GuardaFalhou) as ctx:
            confirmar_knowledge_plana([Path("lojas/x/knowledge/a/b/c.md")])
        self.assertIn("sem subpastas", str(ctx.exception))

    def test_txt_no_topo_falha(self):
        caminho = Path("lojas/x/knowledge/notas.txt")
        with self.assertRaises(GuardaFalhou) as ctx:
            confirmar_knowledge_plana([caminho])
        self.assertEqual(str(ctx.exception), f"{caminho}: a knowledge/ só leva .md")

    def test_ficheiro_sem_extensao_falha(self):
        with self.assertRaises(GuardaFalhou) as ctx:
            confirmar_knowledge_plana([Path("lojas/x/knowledge/LEIAME")])
        self.assertIn("só leva .md", str(ctx.exception))

    def test_extensao_em_maiusculas_falha(self):
        with self.assertRaises(GuardaFalhou) as ctx:
            confirmar_knowledge_plana([Path("lojas/x/knowledge/FAQ.MD")])
        self.assertIn("só leva .md", str(ctx.exception))

    def test_subpasta_com_txt_falha_primeiro_pela_subpasta(self):
        with self.assertRaises(GuardaFalhou) as ctx:
            confirmar_knowledge_plana([Path("lojas/x/knowledge/sub/notas.txt")])
        self.assertIn("sem subpastas", str(ctx.exception))

    def test_falha_no_primeiro_caminho_mau_da_lista(self):
        caminhos = [
            Path("lojas/x/knowledge/bom.md"),
            Path("lojas/x/knowledge/mau.txt"),
            Path("lojas/x/knowledge/sub/pior.md"),
        ]
        with self.assertRaises(GuardaFalhou) as ctx:
            confirmar_knowledge_plana(caminhos)
        self.assertIn("mau.txt", str(ctx.exception))

    def test_usa_a_primeira_knowledge_do_caminho(self):
        with self.assertRaises(GuardaFalhou) as ctx:
            confirmar_knowledge_plana([Path("knowledge/knowledge/faq.md")])
        self.assertIn("sem subpastas", str(ctx.exception))


class ProvarPrompt(unittest.TestCase):
    def _falha(self, voz: str, exemplos: str, base: str) -> GuardaFalhou:
        with self.assertRaises(GuardaFalhou) as ctx:
            provar_prompt(voz, exemplos, base)
        return ctx.exception

    def test_fragmentos_validos_passam(self):
        self.assertIsNone(provar_prompt("Voz da loja.\n\n", "Exemplos.\n", "Base."))

    def test_fragmentos_vazios_passam(self):
        self.assertIsNone(provar_prompt("", "", ""))

    def test_campos_conhecidos_na_voz_passam(self):
        self.assertIsNone(provar_prompt("Fala em nome da {empresa}.\n", "", "Base."))

    def test_chavetas_duplicadas_nos_exemplos_passam(self):
        self.assertIsNone(provar_prompt("", '{{"acao": "rascunhar"}}\n', "Base."))

    def test_chavetas_na_base_nao_sao_interpretadas(self):
        # A base entra como argumento do format(), não como parte do molde.
        self.assertIsNone(provar_prompt("", "", "{xyz} } {"))

    def test_base_nula_passa(self):
        # A base entra como argumento do format(): None vira o texto "None".
        self.assertIsNone(provar_prompt("", "", None))

    def test_voz_nula_nao_e_apanhada(self):
        # O str.replace() levanta TypeError, que a guarda não converte.
        with self.assertRaises(TypeError):
            provar_prompt(None, "", "Base.")

    def test_exemplos_nulos_nao_sao_apanhados(self):
        with self.assertRaises(TypeError):
            provar_prompt("", None, "Base.")

    def test_chama_o_montar_prompt_com_valores_fixos(self):
        with mock.patch("nucleo.prompt.montar_prompt") as montar:
            provar_prompt("voz", "exemplos", "base")
        montar.assert_called_once_with(
            "Loja de Prova", "Equipa", "base", "voz", "exemplos", 150, "às vezes")

    def test_campo_desconhecido_na_voz_falha_com_key_error(self):
        erro = self._falha("Olá {xyz}", "", "Base.")
        self.assertEqual(
            str(erro),
            "o prompt não monta com estes ficheiros: KeyError: 'xyz'",
        )
        self.assertIsInstance(erro.__cause__, KeyError)

    def test_campo_desconhecido_nos_exemplos_falha(self):
        erro = self._falha("", "{xyz}", "Base.")
        self.assertIn("KeyError", str(erro))

    def test_chaveta_a_fechar_sozinha_falha_com_value_error(self):
        erro = self._falha("texto }", "", "Base.")
        self.assertIn("o prompt não monta com estes ficheiros: ValueError:", str(erro))
        self.assertIsInstance(erro.__cause__, ValueError)

    def test_chaveta_aberta_falha_com_value_error(self):
        erro = self._falha("{", "", "Base.")
        self.assertIsInstance(erro.__cause__, ValueError)

    def test_campo_posicional_falha_com_index_error(self):
        erro = self._falha("{0}", "", "Base.")
        self.assertIn("o prompt não monta com estes ficheiros: IndexError:", str(erro))
        self.assertIsInstance(erro.__cause__, IndexError)

    def test_erro_de_outro_tipo_nao_e_apanhado(self):
        with mock.patch("nucleo.prompt.montar_prompt", side_effect=TypeError("x")):
            with self.assertRaises(TypeError):
                provar_prompt("voz", "exemplos", "base")

    def test_erro_apanhado_e_convertido_em_guarda_falhou(self):
        for tipo in (KeyError, IndexError, ValueError):
            with self.subTest(tipo=tipo.__name__):
                with mock.patch("nucleo.prompt.montar_prompt", side_effect=tipo("boom")):
                    with self.assertRaises(GuardaFalhou) as ctx:
                        provar_prompt("voz", "exemplos", "base")
                self.assertIn(tipo.__name__, str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
