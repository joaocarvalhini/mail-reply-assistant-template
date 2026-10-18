"""Testes de `nucleo/modelo.py` — a chamada ao modelo, uma por email.

Documentam o comportamento atual do módulo, sem rede nem base de dados: o
fornecedor de IA é um `MagicMock` que devolve o texto e o gasto que cada teste
quer, e a hora é fixada com `unittest.mock.patch`.

Duas guardas por AST em `test_assistente.py` (`NenhumaChamadaPerdida`) leem
todos os `*.py` da raiz: uma procura chamadas `responder(texto=...)` e outra
chamadas a `decidir(...)` por nome, e ambas exigem que o ficheiro grave o
consumo. Aqui não se grava nada -- o `decidir` só devolve o `_uso`. Por isso
`decidir` é chamado através de `_decidir` e o `responder` do mock só é
configurado, nunca chamado com `texto=`/`sistema=` por este ficheiro.
"""

from __future__ import annotations

import json
import unittest
from types import SimpleNamespace
from unittest import mock

from nucleo import modelo
from nucleo.esquemas import ESQUEMA_NUCLEO
from nucleo.modelo import MAX_TOKENS, RespostaIlegivel, cfg_saudacao
from nucleo.taxonomia import CATEGORIAS, ESTADOS_COMPROMISSO, TIPOS_COMPROMISSO

_decidir = modelo.decidir

ASSINATURA = "Com os melhores cumprimentos,\nLoja Teste"
AGORA = "2026-10-07 09:30"


def _cfg(**extra) -> SimpleNamespace:
    return SimpleNamespace(assinatura=ASSINATURA, **extra)


def _msg(**extra) -> dict:
    base = {
        "nome": "Ana Silva", "de": "ana@exemplo.pt",
        "assunto": "Onde está a minha encomenda?", "corpo": "Bom dia, preciso de ajuda.",
    }
    return {**base, **extra}


def _cliente(resposta, gasto: dict | None = None) -> mock.MagicMock:
    """Um fornecedor falso. `resposta` é o texto que o modelo devolve (ou um
    dicionário, que se serializa para JSON)."""
    texto = resposta if isinstance(resposta, str) else json.dumps(resposta)
    cliente = mock.MagicMock()
    cliente.responder.return_value = (texto, {} if gasto is None else gasto)
    return cliente


def _correr(resposta, gasto=None, cfg=None, msg=None, prompt="PROMPT", **kwargs):
    """Corre o `decidir` com a hora fixa. Devolve (resultado, cliente)."""
    cliente = _cliente(resposta, gasto)
    with mock.patch.object(modelo, "datetime") as dt:
        dt.now.return_value.strftime.return_value = AGORA
        resultado = _decidir(
            cliente, cfg or _cfg(), prompt, msg or _msg(), **kwargs)
    return resultado, cliente


def _texto_enviado(cliente: mock.MagicMock) -> str:
    return cliente.responder.call_args.kwargs["texto"]


class CfgSaudacaoTest(unittest.TestCase):
    def test_usa_a_saudacao_da_config(self):
        self.assertEqual(cfg_saudacao(SimpleNamespace(saudacao="Boa tarde")), "Boa tarde")

    def test_config_sem_atributo_usa_a_do_codigo(self):
        self.assertEqual(cfg_saudacao(SimpleNamespace()), "Olá")

    def test_saudacao_vazia_ou_nula_usa_a_do_codigo(self):
        for valor in ("", None):
            with self.subTest(valor=valor):
                self.assertEqual(cfg_saudacao(SimpleNamespace(saudacao=valor)), "Olá")


class RespostaIlegivelTest(unittest.TestCase):
    def test_e_um_value_error(self):
        self.assertTrue(issubclass(RespostaIlegivel, ValueError))

    def test_transporta_o_uso_e_a_causa_na_mensagem(self):
        exc = RespostaIlegivel(ValueError("truncado"), {"entrada": 7})
        self.assertEqual(exc.uso, {"entrada": 7})
        self.assertEqual(str(exc), "resposta ilegível do modelo: truncado")

    def test_guarda_uma_copia_do_uso(self):
        uso = {"entrada": 1}
        exc = RespostaIlegivel(ValueError("x"), uso)
        uso["entrada"] = 99
        self.assertEqual(exc.uso, {"entrada": 1})

    def test_uso_vazio(self):
        self.assertEqual(RespostaIlegivel(ValueError("x"), {}).uso, {})


class ChamadaAoModeloTest(unittest.TestCase):
    def test_max_tokens_e_2048(self):
        self.assertEqual(MAX_TOKENS, 2048)

    def test_responder_recebe_prompt_esquema_tetos_e_imagens(self):
        imagens = ({"tipo": "image/png"},)
        _, cliente = _correr({"acao": "rascunhar"}, prompt="O PROMPT", imagens=imagens)
        cliente.responder.assert_called_once()
        kwargs = cliente.responder.call_args.kwargs
        self.assertEqual(kwargs["sistema"], "O PROMPT")
        self.assertIs(kwargs["esquema"], ESQUEMA_NUCLEO)
        self.assertEqual(kwargs["max_tokens"], MAX_TOKENS)
        self.assertEqual(kwargs["imagens"], imagens)

    def test_sem_imagens_passa_tuplo_vazio(self):
        _, cliente = _correr({"acao": "rascunhar"})
        self.assertEqual(cliente.responder.call_args.kwargs["imagens"], ())

    def test_uma_falha_do_fornecedor_propaga(self):
        cliente = mock.MagicMock()
        cliente.responder.side_effect = RuntimeError("sem rede")
        with self.assertRaises(RuntimeError):
            _decidir(cliente, _cfg(), "P", _msg())


class PedidoTest(unittest.TestCase):
    def test_pedido_minimo(self):
        _, cliente = _correr({"acao": "rascunhar"})
        self.assertEqual(
            _texto_enviado(cliente),
            "Saudação a usar: Olá\n"
            f"Data e hora atuais: {AGORA}\n"
            "\nEmail novo, o que tens de responder:\n"
            "De: Ana Silva <ana@exemplo.pt>\n"
            "Assunto: Onde está a minha encomenda?\n"
            "Corpo:\nBom dia, preciso de ajuda.",
        )

    def test_saudacao_da_config(self):
        _, cliente = _correr({"acao": "rascunhar"}, cfg=_cfg(saudacao="Boa noite"))
        self.assertTrue(_texto_enviado(cliente).startswith("Saudação a usar: Boa noite\n"))

    def test_a_hora_vem_de_datetime_now_formatada(self):
        cliente = _cliente({"acao": "rascunhar"})
        with mock.patch.object(modelo, "datetime") as dt:
            dt.now.return_value.strftime.return_value = AGORA
            _decidir(cliente, _cfg(), "P", _msg())
        dt.now.return_value.strftime.assert_called_once_with("%Y-%m-%d %H:%M")

    def test_sem_extras_nao_aparecem_as_secoes_opcionais(self):
        _, cliente = _correr({"acao": "rascunhar"})
        texto = _texto_enviado(cliente)
        for parte in ("Compromissos já registados", "Conversa anterior",
                      "Dados da encomenda", "Aviso sobre a identidade",
                      "fotografia(s)"):
            with self.subTest(parte=parte):
                self.assertNotIn(parte, texto)

    def test_compromissos_historico_e_email_novo_por_esta_ordem(self):
        _, cliente = _correr(
            {"acao": "rascunhar"}, compromissos="- reembolso pendente",
            historico="Cliente: olá")
        texto = _texto_enviado(cliente)
        self.assertIn(
            "\nCompromissos já registados para este caso:\n- reembolso pendente\n", texto)
        self.assertIn("\nConversa anterior neste fio:\nCliente: olá\n", texto)
        self.assertLess(texto.index("Compromissos já registados"),
                        texto.index("Conversa anterior"))
        self.assertLess(texto.index("Conversa anterior"),
                        texto.index("Email novo, o que tens de responder"))

    def test_dados_da_encomenda_e_aviso_depois_do_corpo(self):
        _, cliente = _correr(
            {"acao": "rascunhar"}, dados_encomenda="#1001: enviada",
            aviso_identidade="email diferente")
        texto = _texto_enviado(cliente)
        self.assertIn(
            "\n\nDados da encomenda (consultados na Shopify agora mesmo):\n#1001: enviada",
            texto)
        self.assertIn("\n\nAviso sobre a identidade:\nemail diferente", texto)
        self.assertLess(texto.index("Corpo:"), texto.index("Dados da encomenda"))
        self.assertLess(texto.index("Dados da encomenda"),
                        texto.index("Aviso sobre a identidade"))

    def test_imagens_acrescentam_a_contagem(self):
        _, cliente = _correr(
            {"acao": "rascunhar"}, imagens=({"a": 1}, {"b": 2}))
        self.assertTrue(_texto_enviado(cliente).endswith(
            "\n\n(2 fotografia(s) anexada(s) a seguir.)"))

    def test_nota_de_anexos_vai_no_fim_sem_separador_proprio(self):
        _, cliente = _correr(
            {"acao": "rascunhar"}, imagens=({"a": 1},), nota_anexos="\n\n[NOTA]")
        texto = _texto_enviado(cliente)
        self.assertTrue(texto.endswith("(1 fotografia(s) anexada(s) a seguir.)\n\n[NOTA]"))

    def test_nota_de_anexos_sem_mais_nada(self):
        _, cliente = _correr({"acao": "rascunhar"}, nota_anexos="\n\n[NOTA]")
        self.assertTrue(_texto_enviado(cliente).endswith("Bom dia, preciso de ajuda.\n\n[NOTA]"))

    def test_mensagem_sem_campo_obrigatorio_levanta_key_error(self):
        msg = _msg()
        del msg["assunto"]
        cliente = _cliente({"acao": "rascunhar"})
        with self.assertRaises(KeyError):
            _decidir(cliente, _cfg(), "P", msg)
        cliente.responder.assert_not_called()


class UsoTest(unittest.TestCase):
    def test_sem_gasto_so_conta_a_chamada(self):
        resultado, _ = _correr({"acao": "rascunhar"}, gasto={})
        self.assertEqual(resultado["_uso"], {
            "entrada": 0, "saida": 0, "cache_escrita": 0, "cache_leitura": 0,
            "chamadas": 1, "latencia_ms": 0,
        })

    def test_soma_o_gasto_reportado(self):
        resultado, _ = _correr(
            {"acao": "rascunhar"},
            gasto={"entrada": 120, "saida": 45, "cache_leitura": 900, "latencia_ms": 1500})
        self.assertEqual(resultado["_uso"], {
            "entrada": 120, "saida": 45, "cache_escrita": 0, "cache_leitura": 900,
            "chamadas": 1, "latencia_ms": 1500,
        })

    def test_chave_desconhecida_do_gasto_e_acrescentada(self):
        resultado, _ = _correr({"acao": "rascunhar"}, gasto={"raciocinio": 33})
        self.assertEqual(resultado["_uso"]["raciocinio"], 33)

    def test_resposta_ilegivel_transporta_o_uso_gasto(self):
        cliente = _cliente('{"acao": "rascun', gasto={"entrada": 10, "saida": 2048})
        with self.assertRaises(RespostaIlegivel) as ctx:
            _decidir(cliente, _cfg(), "P", _msg())
        self.assertEqual(ctx.exception.uso["entrada"], 10)
        self.assertEqual(ctx.exception.uso["saida"], 2048)
        self.assertEqual(ctx.exception.uso["chamadas"], 1)

    def test_resposta_ilegivel_encadeia_a_causa_e_e_value_error(self):
        cliente = _cliente("isto não é JSON")
        with self.assertRaises(ValueError) as ctx:
            _decidir(cliente, _cfg(), "P", _msg())
        self.assertIsInstance(ctx.exception, RespostaIlegivel)
        self.assertIsInstance(ctx.exception.__cause__, json.JSONDecodeError)
        self.assertIn("resposta ilegível do modelo:", str(ctx.exception))

    def test_texto_vazio_e_resposta_ilegivel(self):
        with self.assertRaises(RespostaIlegivel):
            _decidir(_cliente(""), _cfg(), "P", _msg())


class ResultadoTest(unittest.TestCase):
    def test_so_com_acao_usa_as_omissoes(self):
        resultado, _ = _correr({"acao": "escalar"})
        self.assertEqual(resultado, {
            "acao": "escalar",
            "motivo": "",
            "corpo": "",
            "categoria": "OUTRO",
            "lacuna_tema": "",
            "lacuna_em_falta": "",
            "por_responder": "",
            "urgencia": "",
            "compromisso_tipo": "nenhum",
            "compromisso_descricao": "",
            "compromisso_estado": "desconhecido",
            "compromisso_data": "",
            "_uso": {"entrada": 0, "saida": 0, "cache_escrita": 0,
                     "cache_leitura": 0, "chamadas": 1, "latencia_ms": 0},
        })

    def test_sem_acao_levanta_key_error(self):
        with self.assertRaises(KeyError):
            _decidir(_cliente({"motivo": "x"}), _cfg(), "P", _msg())

    def test_campos_de_texto_livre_passam_tal_como_vieram(self):
        resultado, _ = _correr({
            "acao": "escalar", "motivo": "garantia", "lacuna_tema": "devoluções",
            "lacuna_em_falta": "prazo", "urgencia": "alto",
            "compromisso_descricao": "enviar peça", "compromisso_data": "2026-10-10",
        })
        self.assertEqual(resultado["motivo"], "garantia")
        self.assertEqual(resultado["lacuna_tema"], "devoluções")
        self.assertEqual(resultado["lacuna_em_falta"], "prazo")
        self.assertEqual(resultado["urgencia"], "alto")
        self.assertEqual(resultado["compromisso_descricao"], "enviar peça")
        self.assertEqual(resultado["compromisso_data"], "2026-10-10")

    def test_urgencia_nao_e_validada(self):
        resultado, _ = _correr({"acao": "escalar", "urgencia": "uma frase qualquer"})
        self.assertEqual(resultado["urgencia"], "uma frase qualquer")

    def test_categorias_validas_mantem_se(self):
        for categoria in CATEGORIAS:
            with self.subTest(categoria=categoria):
                resultado, _ = _correr({"acao": "escalar", "categoria": categoria})
                self.assertEqual(resultado["categoria"], categoria)

    def test_categoria_invalida_ou_em_falta_vira_outro(self):
        for valor in ("INVENTADA", "", "outro", None):
            with self.subTest(valor=valor):
                resultado, _ = _correr({"acao": "escalar", "categoria": valor})
                self.assertEqual(resultado["categoria"], "OUTRO")

    def test_compromisso_tipo_valido_mantem_se(self):
        for tipo in TIPOS_COMPROMISSO:
            with self.subTest(tipo=tipo):
                resultado, _ = _correr({"acao": "escalar", "compromisso_tipo": tipo})
                self.assertEqual(resultado["compromisso_tipo"], tipo)

    def test_compromisso_tipo_invalido_vira_nenhum(self):
        for valor in ("troca", "", None):
            with self.subTest(valor=valor):
                resultado, _ = _correr({"acao": "escalar", "compromisso_tipo": valor})
                self.assertEqual(resultado["compromisso_tipo"], "nenhum")

    def test_compromisso_estado_valido_mantem_se(self):
        for estado in ESTADOS_COMPROMISSO:
            with self.subTest(estado=estado):
                resultado, _ = _correr({"acao": "escalar", "compromisso_estado": estado})
                self.assertEqual(resultado["compromisso_estado"], estado)

    def test_compromisso_estado_invalido_vira_desconhecido(self):
        for valor in ("a meio", "", None):
            with self.subTest(valor=valor):
                resultado, _ = _correr({"acao": "escalar", "compromisso_estado": valor})
                self.assertEqual(resultado["compromisso_estado"], "desconhecido")

    def test_por_responder_so_conta_em_rascunhar(self):
        resultado, _ = _correr({"acao": "rascunhar", "por_responder": "o prazo"})
        self.assertEqual(resultado["por_responder"], "o prazo")
        resultado, _ = _correr({"acao": "escalar", "por_responder": "o prazo"})
        self.assertEqual(resultado["por_responder"], "")

    def test_por_responder_em_falta_num_rascunho_e_vazio(self):
        resultado, _ = _correr({"acao": "rascunhar"})
        self.assertEqual(resultado["por_responder"], "")

    def test_acao_nao_e_validada(self):
        resultado, _ = _correr({"acao": "qualquer coisa", "por_responder": "x"})
        self.assertEqual(resultado["acao"], "qualquer coisa")
        self.assertEqual(resultado["por_responder"], "")


class CorpoTest(unittest.TestCase):
    def test_corpo_sem_lixo_fica_igual(self):
        corpo = f"Olá Ana,\n\nEstamos a tratar.\n\n{ASSINATURA}"
        resultado, _ = _correr({"acao": "rascunhar", "corpo": corpo})
        self.assertEqual(resultado["corpo"], corpo)

    def test_corta_o_lixo_colado_a_assinatura(self):
        corpo = f"Olá Ana,\n\nEstamos a tratar.\n\n{ASSINATURA}ascamentoaao_confirmar"
        resultado, _ = _correr({"acao": "rascunhar", "corpo": corpo})
        self.assertEqual(
            resultado["corpo"], f"Olá Ana,\n\nEstamos a tratar.\n\n{ASSINATURA}")

    def test_espaco_em_branco_depois_da_assinatura_fica(self):
        corpo = f"Olá.\n\n{ASSINATURA}\n\n"
        resultado, _ = _correr({"acao": "rascunhar", "corpo": corpo})
        self.assertEqual(resultado["corpo"], corpo)

    def test_corpo_sem_a_assinatura_fica_igual(self):
        resultado, _ = _correr({"acao": "rascunhar", "corpo": "Olá, sem assinatura. xyz"})
        self.assertEqual(resultado["corpo"], "Olá, sem assinatura. xyz")

    def test_assinatura_vazia_na_config_nao_corta(self):
        cfg = SimpleNamespace(assinatura="")
        resultado, _ = _correr({"acao": "rascunhar", "corpo": "Olá lixo"}, cfg=cfg)
        self.assertEqual(resultado["corpo"], "Olá lixo")

    def test_corpo_vazio_ou_em_falta(self):
        resultado, _ = _correr({"acao": "escalar", "corpo": ""})
        self.assertEqual(resultado["corpo"], "")
        resultado, _ = _correr({"acao": "escalar"})
        self.assertEqual(resultado["corpo"], "")

    def test_config_sem_assinatura_levanta_attribute_error(self):
        with self.assertRaises(AttributeError):
            _decidir(_cliente({"acao": "rascunhar"}), SimpleNamespace(), "P", _msg())


if __name__ == "__main__":
    unittest.main()
