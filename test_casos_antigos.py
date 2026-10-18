"""Testes do casos_antigos.py, sem rede.

Documentam o comportamento que o código tem hoje, defeitos incluídos: onde um
teste fixa algo que parece um defeito, o nome e o comentário dizem-no, para
quem corrigir o código saber que o teste tem de mudar com ele.

O correio é um CorreioFalso a que se põe uma caixa em memória. O que muda é só
o transporte (_pedir) e o detalhe; o resto do contrato do protocolo Correio
vem do dublê de correio/falso.py, que não se altera.

    python -m unittest test_casos_antigos
"""

from __future__ import annotations

import io
import re
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import assistente as a
import casos_antigos
from casos_antigos import LARGURA, _quebrar, encontrar_pares, listar_pasta, resposta_da_loja
from correio.falso import CorreioFalso
from nucleo.config import Config

CAIXA = "apoio@loja.pt"
CLIENTE = "ana@cliente.example"


def cfg() -> Config:
    return Config(
        api_key="x", tenant_id="x", client_id="x", client_secret="x",
        shopify_store="x.myshopify.com", shopify_client_id="x",
        shopify_client_secret="x",
        mailbox=CAIXA, modelo="claude-sonnet-5",
        knowledge_dir=Path("inexistente/knowledge"),
        blocklist=Path("inexistente/blocklist.txt"),
        db=Path("inexistente/t.db"), max_body=4000, dry_run=True,
        fio_mensagens=8, fio_chars=400, resolver_identidade=True,
        pre_rascunhos=True, registo_compromissos=True,
        respostas_parciais=True, processar_imagens=True,
        empresa="A Loja", assinatura="Equipa",
        cat_rascunho="IA-Rascunhado", cat_humano="Precisa de humano",
        aviso="--- rascunho automático ---",
        outra_caixa_verificacao="",
    )


CFG = cfg()
BLOQUEADOS = frozenset(a.DOMINIOS_BASE)


def t(hora: str, dia: str = "10") -> str:
    return f"2026-03-{dia}T{hora}Z"


def bruta(id: str, conv: str, de: str | None, recebido: str, assunto: str = "Dúvida",
          para: tuple[str, ...] = (CAIXA,), categorias: tuple[str, ...] = (),
          nome: str = "Ana", anexos: bool = False) -> dict:
    """Uma mensagem como o Graph a devolve. `de=None` omite o remetente."""
    m: dict = {
        "id": id,
        "conversationId": conv,
        "internetMessageId": f"<{id}@teste.invalid>",
        "subject": assunto,
        "toRecipients": [{"emailAddress": {"address": p}} for p in para],
        "ccRecipients": [],
        "receivedDateTime": recebido,
        "categories": list(categorias),
        "hasAttachments": anexos,
    }
    if de is not None:
        m["from"] = {"emailAddress": {"address": de, "name": nome}}
    return m


def convertida(m: dict) -> dict:
    return a.Graph._converter(m)


def da_loja(id: str, conv: str, recebido: str) -> dict:
    return bruta(id, conv, CAIXA, recebido, assunto="Re: Dúvida", para=(CLIENTE,), nome="Loja")


class CorreioDaCaixa(CorreioFalso):
    """O CorreioFalso com uma caixa em memória atrás do _pedir.

    pastas: pasta -> lista de páginas; cada página é uma lista de mensagens
        cruas ou uma resposta completa do Graph (dict), para se poder pôr nela
        chaves que não sejam "value". Uma pasta que não esteja aqui está vazia.
    fios: conversation_id -> lista de mensagens cruas (ou resposta completa).
    corpos: id -> corpo que o detalhe() preenche.
    """

    def __init__(self, pastas: dict | None = None, fios: dict | None = None,
                 corpos: dict[str, str] | None = None) -> None:
        super().__init__()
        self.pastas = pastas or {}
        self.fios = fios or {}
        self.corpos = corpos or {}
        self.pedidos: list[tuple[str, str, object]] = []
        self.detalhados: list[str] = []

    def _pagina(self, pasta: str, n: int) -> dict:
        paginas = self.pastas.get(pasta, [[]])
        if n >= len(paginas):
            return {"value": []}
        pagina = paginas[n]
        resposta = dict(pagina) if isinstance(pagina, dict) else {"value": list(pagina)}
        if n + 1 < len(paginas):
            resposta["@odata.nextLink"] = f"{self.base}/paginas/{pasta}/{n + 1}"
        return resposta

    def _pedir(self, metodo: str, url: str, **kw: object) -> dict:
        self.chamadas.append(("_pedir", metodo))
        self.pedidos.append((metodo, url, kw.get("params")))
        pastas = f"{self.base}/mailFolders/"
        paginas = f"{self.base}/paginas/"
        if url.startswith(pastas):
            return self._pagina(url[len(pastas):].removesuffix("/messages"), 0)
        if url.startswith(paginas):
            pasta, _, n = url[len(paginas):].rpartition("/")
            return self._pagina(pasta, int(n))
        if url == f"{self.base}/messages":
            filtro = kw["params"]["$filter"]  # type: ignore[index]
            conversa = re.fullmatch(r"conversationId eq '(.*)'", filtro).group(1)  # type: ignore[union-attr]
            resposta = self.fios.get(conversa, [])
            return dict(resposta) if isinstance(resposta, dict) else {"value": list(resposta)}
        raise AssertionError(f"pedido inesperado: {metodo} {url}")

    def detalhe(self, msg: dict, max_body: int) -> dict:
        self.detalhados.append(msg["id"])
        msg["corpo"] = self.corpos[msg["id"]]
        return msg


class ListarPasta(unittest.TestCase):
    def test_pasta_com_mensagens_devolve_as_mensagens_convertidas(self) -> None:
        m1 = bruta("m1", "conv-1", "Ana@Cliente.Example", t("09:00"), assunto="Olá",
                   anexos=True)
        m2 = bruta("m2", "conv-2", CLIENTE, t("10:00"))
        correio = CorreioDaCaixa(pastas={"deleteditems": [[m1, m2]]})
        mensagens = listar_pasta(correio, "deleteditems")
        self.assertEqual([m["id"] for m in mensagens], ["m1", "m2"])
        self.assertEqual(mensagens[0], {
            "id": "m1",
            "message_id": "<m1@teste.invalid>",
            "conversation_id": "conv-1",
            "assunto": "Olá",
            "de": "ana@cliente.example",
            "nome": "Ana",
            "para": [CAIXA],
            "cc": [],
            "recebido": t("09:00"),
            "categorias": [],
            "cabecalhos": [],
            "corpo": "",
            "tem_anexos": True,
        })

    def test_o_primeiro_pedido_leva_a_query_toda(self) -> None:
        correio = CorreioDaCaixa(pastas={"inbox": [[bruta("m1", "c", CLIENTE, t("09:00"))]]})
        listar_pasta(correio, "inbox")
        self.assertEqual(correio.pedidos, [(
            "GET",
            f"{correio.base}/mailFolders/inbox/messages",
            {
                "$select": a.CAMPOS_LISTA,
                "$top": "100",
                "$orderby": "receivedDateTime asc",
            },
        )])

    def test_segue_o_nextlink_sem_repetir_a_query(self) -> None:
        correio = CorreioDaCaixa(pastas={"inbox": [
            [bruta("m1", "c1", CLIENTE, t("09:00"))],
            [bruta("m2", "c2", CLIENTE, t("10:00"))],
            [bruta("m3", "c3", CLIENTE, t("11:00"))],
        ]})
        mensagens = listar_pasta(correio, "inbox")
        self.assertEqual([m["id"] for m in mensagens], ["m1", "m2", "m3"])
        self.assertEqual(
            [(url, params is None) for _, url, params in correio.pedidos],
            [
                (f"{correio.base}/mailFolders/inbox/messages", False),
                (f"{correio.base}/paginas/inbox/1", True),
                (f"{correio.base}/paginas/inbox/2", True),
            ],
        )

    def test_pasta_vazia_devolve_lista_vazia(self) -> None:
        correio = CorreioDaCaixa(pastas={"deleteditems": [[]]})
        self.assertEqual(listar_pasta(correio, "deleteditems"), [])
        self.assertEqual(len(correio.pedidos), 1)

    def test_resposta_sem_value_conta_como_pasta_vazia(self) -> None:
        correio = CorreioDaCaixa(pastas={"deleteditems": [{}]})
        self.assertEqual(listar_pasta(correio, "deleteditems"), [])


class RespostaDaLoja(unittest.TestCase):
    def setUp(self) -> None:
        self.c1 = convertida(bruta("c1", "conv-1", CLIENTE, t("09:00")))

    def _resposta(self, *fio: dict, cliente: dict | None = None) -> dict | None:
        self.correio = CorreioDaCaixa(fios={"conv-1": list(fio)})
        return resposta_da_loja(self.correio, cliente or self.c1, CFG)

    def test_pede_o_fio_pela_consulta_geral_com_o_filtro_da_conversa(self) -> None:
        self._resposta(da_loja("l1", "conv-1", t("10:00")))
        self.assertEqual(self.correio.pedidos, [(
            "GET",
            f"{self.correio.base}/messages",
            {
                "$filter": "conversationId eq 'conv-1'",
                "$select": a.CAMPOS_LISTA,
                "$top": "25",
            },
        )])

    def test_devolve_a_mensagem_da_loja_convertida(self) -> None:
        r = self._resposta(da_loja("l1", "conv-1", t("10:00")))
        assert r is not None
        self.assertEqual(r["id"], "l1")
        self.assertEqual(r["de"], CAIXA)
        self.assertEqual(r["recebido"], t("10:00"))
        self.assertEqual(r["corpo"], "")  # só metadados; o corpo vem depois, no detalhe

    def test_com_varias_respostas_devolve_a_primeira_no_tempo(self) -> None:
        # O Graph devolve-as por ordem nenhuma; quem decide é o recebido.
        r = self._resposta(
            da_loja("tarde", "conv-1", t("15:00")),
            da_loja("cedo", "conv-1", t("10:00")),
            da_loja("meio", "conv-1", t("12:00")),
        )
        assert r is not None
        self.assertEqual(r["id"], "cedo")

    def test_so_mensagens_do_cliente_no_fio_nao_tem_resposta(self) -> None:
        r = self._resposta(
            bruta("c1", "conv-1", CLIENTE, t("09:00")),
            bruta("c2", "conv-1", CLIENTE, t("11:00")),
        )
        self.assertIsNone(r)

    def test_fio_vazio_nao_tem_resposta(self) -> None:
        self.assertIsNone(self._resposta())

    def test_resposta_anterior_a_pergunta_nao_conta(self) -> None:
        self.assertIsNone(self._resposta(da_loja("l0", "conv-1", t("08:00"))))

    def test_resposta_com_a_mesma_hora_da_pergunta_nao_conta(self) -> None:
        # A comparação é estritamente maior.
        self.assertIsNone(self._resposta(da_loja("l0", "conv-1", t("09:00"))))

    def test_a_resposta_e_a_primeira_depois_da_pergunta_e_nao_depois_de_tudo(self) -> None:
        r = self._resposta(
            da_loja("antes", "conv-1", t("08:00")),
            da_loja("depois", "conv-1", t("10:00")),
        )
        assert r is not None
        self.assertEqual(r["id"], "depois")

    def test_a_propria_pergunta_nao_e_resposta(self) -> None:
        self.assertIsNone(self._resposta(bruta("c1", "conv-1", CLIENTE, t("09:00"))))

    def test_o_mesmo_dominio_da_caixa_conta_como_loja(self) -> None:
        r = self._resposta(bruta("colega", "conv-1", "joao@loja.pt", t("10:00")))
        assert r is not None
        self.assertEqual(r["id"], "colega")

    def test_remetente_sem_arroba_ou_em_falta_conta_como_loja(self) -> None:
        # e_da_loja trata o nome distinto do Exchange (sem @) e a ausência de
        # remetente como "da loja". Pode apanhar mensagens que não o são.
        casos = {
            "exchange": "/O=EXCHANGELABS/OU=GRUPO/CN=RECIPIENTS/CN=APOIO",
            "ausente": None,
        }
        for nome, de in casos.items():
            with self.subTest(nome):
                r = self._resposta(bruta("x", "conv-1", de, t("10:00")))
                assert r is not None
                self.assertEqual(r["id"], "x")

    def test_mensagem_posterior_do_cliente_nao_e_resposta_e_nao_esconde_a_da_loja(self) -> None:
        r = self._resposta(
            bruta("c2", "conv-1", CLIENTE, t("10:00")),
            da_loja("l1", "conv-1", t("11:00")),
        )
        assert r is not None
        self.assertEqual(r["id"], "l1")

    def test_so_le_a_primeira_pagina_do_fio(self) -> None:
        # Hoje: $top 25, sem $orderby e sem seguir o @odata.nextLink. Num fio
        # com mais de 25 mensagens, uma resposta que caia fora da primeira
        # página não se vê. Se isto mudar, este teste muda com ele.
        correio = CorreioDaCaixa()
        correio.fios["conv-1"] = {
            "value": [bruta("c1", "conv-1", CLIENTE, t("09:00"))],
            "@odata.nextLink": f"{correio.base}/messages?$skip=25",
        }
        self.assertIsNone(resposta_da_loja(correio, self.c1, CFG))
        self.assertEqual(len(correio.pedidos), 1)


class EncontrarPares(unittest.TestCase):
    def _pares(self, correio: CorreioDaCaixa, mensagens: list[dict],
               limite: int = 15) -> list[tuple[dict, dict]]:
        return encontrar_pares(correio, mensagens, CFG, BLOQUEADOS, limite)

    def _conversas_respondidas(self, n: int) -> tuple[CorreioDaCaixa, list[dict]]:
        """n conversas, cada uma com uma pergunta (09:00 do dia i) e uma resposta
        (10:00 do dia i). A mais recente é a de índice n."""
        fios: dict[str, list[dict]] = {}
        clientes = []
        for i in range(1, n + 1):
            dia = f"{i:02d}"
            conv = f"conv-{i}"
            clientes.append(convertida(bruta(f"c{i}", conv, CLIENTE, t("09:00", dia))))
            fios[conv] = [da_loja(f"l{i}", conv, t("10:00", dia))]
        return CorreioDaCaixa(fios=fios), clientes

    # ── o que devolve ──────────────────────────────────────────────────────

    def test_sem_mensagens_nao_ha_pares_nem_pedidos(self) -> None:
        correio = CorreioDaCaixa()
        self.assertEqual(self._pares(correio, []), [])
        self.assertEqual(correio.pedidos, [])

    def test_uma_pergunta_respondida_da_um_par(self) -> None:
        c1 = convertida(bruta("c1", "conv-1", CLIENTE, t("09:00")))
        correio = CorreioDaCaixa(fios={"conv-1": [da_loja("l1", "conv-1", t("10:00"))]})
        pares = self._pares(correio, [c1])
        self.assertEqual(len(pares), 1)
        self.assertIs(pares[0][0], c1)
        self.assertEqual(pares[0][1]["id"], "l1")

    def test_pergunta_sem_resposta_nao_da_par(self) -> None:
        c1 = convertida(bruta("c1", "conv-1", CLIENTE, t("09:00")))
        correio = CorreioDaCaixa(fios={"conv-1": [bruta("c1", "conv-1", CLIENTE, t("09:00"))]})
        self.assertEqual(self._pares(correio, [c1]), [])
        self.assertEqual(len(correio.pedidos), 1)

    def test_mais_recentes_primeiro_pela_pergunta(self) -> None:
        correio, clientes = self._conversas_respondidas(3)
        pares = self._pares(correio, clientes)
        self.assertEqual([p[0]["id"] for p in pares], ["c3", "c2", "c1"])
        self.assertEqual([p[1]["id"] for p in pares], ["l3", "l2", "l1"])

    def test_a_ordem_da_lista_de_entrada_nao_conta(self) -> None:
        correio, clientes = self._conversas_respondidas(3)
        pares = self._pares(correio, [clientes[1], clientes[2], clientes[0]])
        self.assertEqual([p[0]["id"] for p in pares], ["c3", "c2", "c1"])

    # ── agrupar por conversa ───────────────────────────────────────────────

    def test_fio_com_duas_perguntas_e_uma_resposta_depois_das_duas_da_um_so_par(self) -> None:
        r_c1 = bruta("c1", "conv-1", CLIENTE, t("09:00"))
        r_c2 = bruta("c2", "conv-1", CLIENTE, t("10:00"))
        r_l1 = da_loja("l1", "conv-1", t("11:00"))
        correio = CorreioDaCaixa(fios={"conv-1": [r_c1, r_c2, r_l1]})
        c1, c2 = convertida(r_c1), convertida(r_c2)
        pares = self._pares(correio, [c1, c2])
        self.assertEqual(len(pares), 1)
        self.assertIs(pares[0][0], c1)  # ancorado na primeira do cliente
        self.assertEqual(pares[0][1]["id"], "l1")
        self.assertEqual(len(correio.pedidos), 1)  # uma busca por conversa

    def test_a_ancora_e_a_primeira_mesmo_com_a_lista_ao_contrario(self) -> None:
        r_c1 = bruta("c1", "conv-1", CLIENTE, t("09:00"))
        r_c2 = bruta("c2", "conv-1", CLIENTE, t("10:00"))
        correio = CorreioDaCaixa(fios={"conv-1": [r_c1, r_c2, da_loja("l1", "conv-1", t("11:00"))]})
        pares = self._pares(correio, [convertida(r_c2), convertida(r_c1)])
        self.assertEqual([p[0]["id"] for p in pares], ["c1"])

    def test_resposta_entre_as_duas_perguntas_pertence_ao_par_da_primeira(self) -> None:
        r_c1 = bruta("c1", "conv-1", CLIENTE, t("09:00"))
        r_l1 = da_loja("l1", "conv-1", t("10:00"))
        r_c2 = bruta("c2", "conv-1", CLIENTE, t("11:00"))
        correio = CorreioDaCaixa(fios={"conv-1": [r_c1, r_l1, r_c2]})
        pares = self._pares(correio, [convertida(r_c1), convertida(r_c2)])
        self.assertEqual([(p[0]["id"], p[1]["id"]) for p in pares], [("c1", "l1")])

    def test_a_ancora_e_a_primeira_da_lista_recebida_e_nao_a_da_conversa(self) -> None:
        # Se a pergunta original não está na lista (outra pasta, ou o filtro
        # --contem a tirou), a âncora passa a ser a mensagem seguinte, e uma
        # resposta que já tinha sido dada antes dela deixa de contar.
        r_c1 = bruta("c1", "conv-1", CLIENTE, t("09:00"))
        r_l1 = da_loja("l1", "conv-1", t("10:00"))
        r_c2 = bruta("c2", "conv-1", CLIENTE, t("11:00"))
        correio = CorreioDaCaixa(fios={"conv-1": [r_c1, r_l1, r_c2]})
        self.assertEqual(self._pares(correio, [convertida(r_c2)]), [])

    def test_conversas_diferentes_dao_pares_diferentes(self) -> None:
        correio, clientes = self._conversas_respondidas(2)
        self.assertEqual(len(self._pares(correio, clientes)), 2)

    # ── o que ignora ───────────────────────────────────────────────────────

    def test_ignora_o_que_a_triagem_descarta_sem_ir_ao_graph(self) -> None:
        casos = {
            "a propria caixa": {"de": CAIXA},
            "colega do mesmo dominio": {"de": "joao@loja.pt"},
            "remetente automatico": {"de": "noreply@cliente.example"},
            "dominio bloqueado": {"de": "alguem@shopify.com"},
            "ja rascunhado": {"categorias": ("IA-Rascunhado",)},
            "ja escalado": {"categorias": ("Precisa de humano",)},
            "sem remetente": {"de": None},
            "nao enderecado a caixa": {"para": ("outra@loja.pt",)},
        }
        for nome, extra in casos.items():
            with self.subTest(nome):
                opcoes = {"de": CLIENTE, **extra}
                m = convertida(bruta("m1", "conv-1", opcoes.pop("de"), t("09:00"), **opcoes))
                correio = CorreioDaCaixa(
                    fios={"conv-1": [da_loja("l1", "conv-1", t("10:00"))]})
                self.assertEqual(self._pares(correio, [m]), [])
                self.assertEqual(correio.pedidos, [])

    def test_o_que_e_ignorado_nao_atrapalha_o_que_passa(self) -> None:
        colega = convertida(bruta("colega", "conv-a", "joao@loja.pt", t("09:00")))
        cliente = convertida(bruta("c1", "conv-b", CLIENTE, t("10:00")))
        correio = CorreioDaCaixa(fios={
            "conv-a": [da_loja("la", "conv-a", t("11:00"))],
            "conv-b": [da_loja("lb", "conv-b", t("11:00"))],
        })
        pares = self._pares(correio, [colega, cliente])
        self.assertEqual([(p[0]["id"], p[1]["id"]) for p in pares], [("c1", "lb")])
        self.assertEqual(len(correio.pedidos), 1)

    # ── o limite ───────────────────────────────────────────────────────────

    def test_o_limite_corta_e_nao_pede_as_conversas_que_sobram(self) -> None:
        correio, clientes = self._conversas_respondidas(3)
        pares = self._pares(correio, clientes, limite=2)
        self.assertEqual([p[0]["id"] for p in pares], ["c3", "c2"])
        self.assertEqual(len(correio.pedidos), 2)  # a conv-1 nem chegou a ser pedida

    def test_limite_maior_que_os_pares_devolve_todos(self) -> None:
        correio, clientes = self._conversas_respondidas(3)
        self.assertEqual(len(self._pares(correio, clientes, limite=50)), 3)

    def test_conversas_sem_resposta_nao_gastam_o_limite(self) -> None:
        correio, clientes = self._conversas_respondidas(2)
        sem_resposta = convertida(bruta("c9", "conv-9", CLIENTE, t("09:00", "20")))
        correio.fios["conv-9"] = [bruta("c9", "conv-9", CLIENTE, t("09:00", "20"))]
        pares = self._pares(correio, clientes + [sem_resposta], limite=1)
        self.assertEqual([p[0]["id"] for p in pares], ["c2"])
        self.assertEqual(len(correio.pedidos), 2)  # conv-9 (vazia) e conv-2

    def test_limite_zero_ainda_devolve_o_primeiro_par_se_o_mais_recente_tem_resposta(self) -> None:
        # Defeito hoje: o limite só é verificado depois de cada busca, por isso
        # com limite 0 (o `-n 0` da linha de comandos) o primeiro candidato
        # ainda entra na lista.
        correio, clientes = self._conversas_respondidas(3)
        pares = self._pares(correio, clientes, limite=0)
        self.assertEqual([p[0]["id"] for p in pares], ["c3"])
        self.assertEqual(len(correio.pedidos), 1)

    def test_limite_zero_com_o_mais_recente_sem_resposta_para_logo_e_nao_devolve_nada(self) -> None:
        # O mesmo defeito, no outro sentido: pára no primeiro candidato mesmo
        # que o seguinte tivesse resposta.
        correio, clientes = self._conversas_respondidas(2)
        sem_resposta = convertida(bruta("c9", "conv-9", CLIENTE, t("09:00", "20")))
        pares = self._pares(correio, clientes + [sem_resposta], limite=0)
        self.assertEqual(pares, [])
        self.assertEqual(len(correio.pedidos), 1)


class Quebrar(unittest.TestCase):
    def test_texto_curto_fica_numa_linha_com_a_indentacao_por_omissao(self) -> None:
        self.assertEqual(_quebrar("Olá, tudo bem?"), "  Olá, tudo bem?")

    def test_texto_curto_com_a_indentacao_pedida(self) -> None:
        self.assertEqual(_quebrar("Olá", "    "), "    Olá")
        self.assertEqual(_quebrar("Olá", ""), "Olá")

    def test_texto_comprido_quebra_em_linhas_ate_a_largura_com_a_indentacao(self) -> None:
        texto = " ".join(f"palavra{i}" for i in range(80))
        for indent in ("", "  ", "    ", "........"):
            with self.subTest(indent=indent):
                linhas = _quebrar(texto, indent).split("\n")
                self.assertGreater(len(linhas), 1)
                for linha in linhas:
                    self.assertLessEqual(len(linha), LARGURA)
                    self.assertTrue(linha.startswith(indent))
                    self.assertFalse(linha[len(indent):].startswith(" "))
                # Nada se perde nem se troca de sítio.
                self.assertEqual(
                    " ".join(l[len(indent):] for l in linhas).split(), texto.split())

    def test_a_largura_do_texto_e_a_largura_menos_a_indentacao(self) -> None:
        indent = "    "
        cabe = "a" * (LARGURA - len(indent))
        self.assertEqual(_quebrar(cabe, indent), indent + cabe)
        nao_cabe = cabe[:-1] + " b"  # um caracter a mais do que cabe
        self.assertEqual(_quebrar(nao_cabe, indent), indent + cabe[:-1] + "\n" + indent + "b")

    def test_palavra_maior_que_a_linha_e_partida(self) -> None:
        linhas = _quebrar("x" * 200, "  ").split("\n")
        self.assertGreater(len(linhas), 1)
        self.assertTrue(all(len(l) <= LARGURA for l in linhas))
        self.assertEqual("".join(l.strip() for l in linhas), "x" * 200)

    def test_cada_linha_do_texto_e_um_paragrafo_e_nao_se_junta_a_seguinte(self) -> None:
        self.assertEqual(_quebrar("um\ndois"), "  um\n  dois")

    def test_linha_em_branco_separa_e_varias_seguidas_valem_uma(self) -> None:
        self.assertEqual(_quebrar("um\n\ndois"), "  um\n\n  dois")
        self.assertEqual(_quebrar("um\n\n\n\ndois"), "  um\n\n  dois")
        self.assertEqual(_quebrar("um\n   \t\ndois"), "  um\n\n  dois")  # só espaços = em branco

    def test_linhas_em_branco_no_inicio_somem_mas_uma_no_fim_deixa_um_salto(self) -> None:
        self.assertEqual(_quebrar("\n\num"), "  um")
        self.assertEqual(_quebrar("um\n\n"), "  um\n")

    def test_tira_os_espacos_das_pontas_de_cada_paragrafo(self) -> None:
        self.assertEqual(_quebrar("   olá   \n\t mundo\t"), "  olá\n  mundo")

    def test_vazio_nulo_ou_so_espacos_dao_texto_vazio(self) -> None:
        for texto in ("", None, "   ", "\n \n\t\n"):
            with self.subTest(texto=texto):
                self.assertEqual(_quebrar(texto), "")  # type: ignore[arg-type]

    def test_cada_paragrafo_comprido_quebra_por_si(self) -> None:
        paragrafo = " ".join(["palavra"] * 30)
        linhas = _quebrar(f"{paragrafo}\n\n{paragrafo}").split("\n")
        self.assertEqual(linhas.count(""), 1)
        self.assertTrue(all(len(l) <= LARGURA for l in linhas))
        self.assertGreater(len(linhas), 3)


class Main(unittest.TestCase):
    def _caixa(self) -> CorreioDaCaixa:
        """Duas conversas respondidas, a conv-2 mais recente que a conv-1."""
        c1 = bruta("c1", "conv-1", CLIENTE, t("09:15:30", "10"),
                   assunto="Reclamação sobre a encomenda")
        l1 = da_loja("l1", "conv-1", t("14:05:00", "11"))
        c2 = bruta("c2", "conv-2", CLIENTE, t("10:00:00", "12"), assunto="Troca de tamanho")
        l2 = da_loja("l2", "conv-2", t("16:30:00", "12"))
        return CorreioDaCaixa(
            pastas={"deleteditems": [[c1, c2]], "inbox": [[c1]]},
            fios={"conv-1": [c1, l1], "conv-2": [c2, l2]},
            corpos={
                "c1": "A caixa chegou partida.",
                "l1": "Pedimos desculpa. Enviamos outra.",
                "c2": "Posso trocar para o tamanho M?",
                "l2": "Claro, indique-nos a encomenda.",
            },
        )

    def _correr(self, correio: CorreioDaCaixa, *argv: str) -> tuple[int, str]:
        saida = io.StringIO()
        with patch.object(a, "carregar_config", return_value=CFG) as carregar, \
                patch.object(a, "criar_correio", return_value=correio) as criar, \
                patch.object(a, "saida_utf8"), \
                redirect_stdout(saida):
            codigo = casos_antigos.main(list(argv))
        carregar.assert_called_once_with(True)
        criar.assert_called_once_with(CFG)
        return codigo, saida.getvalue()

    def test_imprime_o_par_no_formato_atual_e_devolve_zero(self) -> None:
        correio = self._caixa()
        correio.pastas["deleteditems"] = [[correio.pastas["deleteditems"][0][0]]]  # só a conv-1
        codigo, saida = self._correr(correio)
        sep = "━" * LARGURA
        self.assertEqual(codigo, 0)
        self.assertEqual(saida, (
            "\nA listar deleteditems...\n"
            "1 mensagem(ns) na pasta.\n\n"
            "A procurar respostas na caixa inteira (uma conversa de cada vez)...\n"
            "1 par(es) — a ir buscar o corpo completo de cada um...\n\n"
            f"{sep}\n"
            "Reclamação sobre a encomenda   ·   2026-03-10 09:15\n"
            f"{sep}\n"
            "\n  CLIENTE\n"
            "    A caixa chegou partida.\n"
            "\n  LOJA  (2026-03-11 14:05)\n"
            "    Pedimos desculpa. Enviamos outra.\n"
            "\n"
            f"{sep}\n"
            "Não gastou créditos da API nem escreveu nada. Leitura só.\n\n"
        ))
        self.assertEqual(correio.detalhados, ["c1", "l1"])

    def test_por_omissao_le_a_pasta_deleteditems_e_mostra_a_mais_recente_primeiro(self) -> None:
        correio = self._caixa()
        codigo, saida = self._correr(correio)
        self.assertEqual(codigo, 0)
        self.assertEqual(correio.pedidos[0][1], f"{correio.base}/mailFolders/deleteditems/messages")
        self.assertIn("A listar deleteditems...", saida)
        self.assertIn("2 mensagem(ns) na pasta.", saida)
        self.assertIn("2 par(es)", saida)
        self.assertLess(saida.index("Troca de tamanho"), saida.index("Reclamação sobre a encomenda"))
        # Os corpos só se vão buscar depois de escolhidos os pares, dois a dois.
        self.assertEqual(correio.detalhados, ["c2", "l2", "c1", "l1"])
        # Uma listagem da pasta e depois uma busca de resposta por conversa.
        self.assertEqual(
            [url.endswith("/mailFolders/deleteditems/messages") for _, url, _ in correio.pedidos],
            [True, False, False])

    def test_pasta_pedida_na_linha_de_comandos(self) -> None:
        correio = self._caixa()
        codigo, saida = self._correr(correio, "--pasta", "inbox")
        self.assertEqual(codigo, 0)
        self.assertEqual(correio.pedidos[0][1], f"{correio.base}/mailFolders/inbox/messages")
        self.assertIn("A listar inbox...", saida)
        self.assertIn("1 mensagem(ns) na pasta.", saida)
        self.assertIn("Reclamação sobre a encomenda", saida)
        self.assertNotIn("Troca de tamanho", saida)

    def test_n_limita_os_pares(self) -> None:
        correio = self._caixa()
        codigo, saida = self._correr(correio, "-n", "1")
        self.assertEqual(codigo, 0)
        self.assertIn("1 par(es)", saida)
        self.assertIn("Troca de tamanho", saida)
        self.assertNotIn("Reclamação sobre a encomenda", saida)
        self.assertEqual(correio.detalhados, ["c2", "l2"])

    def test_contem_filtra_pelo_assunto_sem_distinguir_maiusculas(self) -> None:
        correio = self._caixa()
        codigo, saida = self._correr(correio, "--contem", "RECLAMAÇÃO")
        self.assertEqual(codigo, 0)
        # A contagem da pasta é anterior ao filtro.
        self.assertIn("2 mensagem(ns) na pasta.", saida)
        self.assertIn("1 par(es)", saida)
        self.assertIn("Reclamação sobre a encomenda", saida)
        self.assertNotIn("Troca de tamanho", saida)

    def test_pasta_vazia_diz_que_nao_ha_pares_e_devolve_zero(self) -> None:
        correio = CorreioDaCaixa(pastas={"deleteditems": [[]]})
        codigo, saida = self._correr(correio)
        self.assertEqual(codigo, 0)
        self.assertEqual(saida, (
            "\nA listar deleteditems...\n"
            "0 mensagem(ns) na pasta.\n\n"
            "A procurar respostas na caixa inteira (uma conversa de cada vez)...\n"
            "Nenhum par pergunta-resposta encontrado com estes filtros.\n\n"
        ))
        self.assertEqual(correio.detalhados, [])

    def test_sem_pares_nao_vai_buscar_corpos_nem_imprime_o_rodape(self) -> None:
        c1 = bruta("c1", "conv-1", CLIENTE, t("09:00"))
        correio = CorreioDaCaixa(pastas={"deleteditems": [[c1]]},
                                 fios={"conv-1": [c1]})  # ninguém respondeu
        codigo, saida = self._correr(correio)
        self.assertEqual(codigo, 0)
        self.assertIn("1 mensagem(ns) na pasta.", saida)
        self.assertTrue(saida.endswith("Nenhum par pergunta-resposta encontrado com estes filtros.\n\n"))
        self.assertNotIn("Leitura só", saida)
        self.assertEqual(correio.detalhados, [])

    def test_filtro_sem_correspondencias_tambem_nao_e_erro(self) -> None:
        correio = self._caixa()
        codigo, saida = self._correr(correio, "--contem", "nada disto")
        self.assertEqual(codigo, 0)
        self.assertIn("2 mensagem(ns) na pasta.", saida)
        self.assertIn("Nenhum par pergunta-resposta encontrado com estes filtros.", saida)
        self.assertEqual(correio.pedidos[1:], [])  # só a listagem; nenhuma busca de resposta


if __name__ == "__main__":
    unittest.main()
