#!/usr/bin/env python3
"""Testes do sincronizador (M2-E Pass 2) e do seu ledger de comandos
(`nucleo/livro_comandos.py`).

Sem dependências novas: unittest, TemporaryDirectory e dublês injetados, como
o test_provisionador. Nenhum teste toca em rede, systemd ou servidores reais.

Os executores usados para o canal são DUBLÊS DE TESTE registados só dentro
de cada teste (`teste_convergente`): o canal e o ledger precisam de um efeito
controlável para provar crash/replay/idempotência. Os executores reais —
`pausar`/`retomar` (M2-F) — têm a sua secção (G), e o harness esvazia o
registo para as outras.

    python -m unittest test_sincronizar -v
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import httpx

import sincronizar
from nucleo import agente_http, livro_comandos

REPO = Path(__file__).resolve().parent

AGENT_TOKEN_FALSO = "c" * 43
HOST_TOKEN_FALSO = "h" * 43
URL = "https://agente.exemplo.com"
CMD = "cmd-1"
NONCE_1 = "22222222-2222-4222-8222-222222222222"
NONCE_2 = "33333333-3333-4333-8333-333333333333"
LEASE = "2026-09-28T12:15:00.000Z"
LEASE_2 = "2026-09-28T12:40:00.000Z"
TIPO_TESTE = "teste_convergente"
MARCA_PAYLOAD = "MARCA-DO-PAYLOAD-QUE-NAO-SAI"
CAMINHO_RESULTADO = f"/v1/comandos/{CMD}/resultado"


def entrega(command_id: str = CMD, tipo: str = TIPO_TESTE,
            payload: object = None, nonce: str = NONCE_1, numero: int = 1,
            lease: str = LEASE) -> dict:
    return {"id": command_id, "tipo": tipo,
            "payload": {"alvo": MARCA_PAYLOAD} if payload is None else payload,
            "claim_nonce": nonce, "lease_expira_em": lease,
            "tentativa": numero}


def resposta_de(*itens: dict) -> httpx.Response:
    return httpx.Response(200, json={"comandos": list(itens)})


class CanalFalso:
    """O dublê do canal partilhado: regista pedidos e devolve o que estiver
    programado por (método, caminho); sem programa, o contrato feliz —
    estado 200, comandos 204, resultado 200. Exceções programadas levantam."""

    def __init__(self) -> None:
        self.pedidos: list[tuple[str, str, object]] = []
        self._filas: dict[tuple[str, str], list] = {}
        self.fechado = False

    def programar(self, metodo: str, caminho: str, *respostas: object) -> None:
        self._filas.setdefault((metodo, caminho), []).extend(respostas)

    def _responder(self, metodo: str, caminho: str,
                   omissao: httpx.Response) -> httpx.Response:
        fila = self._filas.get((metodo, caminho))
        if fila:
            item = fila.pop(0)
            if isinstance(item, BaseException):
                raise item
            return item
        return omissao

    def post(self, caminho: str, corpo: dict) -> httpx.Response:
        self.pedidos.append(("POST", caminho, json.loads(json.dumps(corpo))))
        if caminho == "/v1/estado":
            return self._responder("POST", caminho, httpx.Response(
                200, json={"projecao": "atualizada"}))
        return self._responder("POST", caminho, httpx.Response(
            200, json={"ok": True, "estado": corpo.get("estado")}))

    def get(self, caminho: str) -> httpx.Response:
        self.pedidos.append(("GET", caminho, None))
        return self._responder("GET", caminho, httpx.Response(204))

    def fechar(self) -> None:
        self.fechado = True

    def de(self, metodo: str, caminho: str) -> list:
        return [c for m, p, c in self.pedidos if (m, p) == (metodo, caminho)]

    def resultados(self) -> list[dict]:
        return [c for m, p, c in self.pedidos
                if m == "POST" and p.endswith("/resultado")]


class ExecutorDeTeste:
    """Um DUBLÊ replay-safe (convergente): conta as execuções e devolve um
    resultado fixo. Pode ser programado para falhar."""

    def __init__(self, resultado: object = None) -> None:
        self.chamadas: list[dict] = []
        self.resultado = {"aplicado": True} if resultado is None else resultado
        self.falhas: list[BaseException] = []

    def __call__(self, payload: dict) -> object:
        self.chamadas.append(payload)
        if self.falhas:
            raise self.falhas.pop(0)
        return self.resultado


def preparar_loja(raiz: Path, *, env_extra: str = "",
                  token: str = AGENT_TOKEN_FALSO, url: str = URL) -> None:
    """O que uma loja provisionada (Fase 1) tem no disco: a pasta da loja
    (sem loja.toml — o gerador retém-no), a pasta de estado com a marca de
    dono, e o env da loja com as chaves que o provisionador escreve."""
    (raiz / "lojas" / "loja-x").mkdir(parents=True)
    (raiz / "estado" / "loja-x").mkdir(parents=True)
    (raiz / "estado" / "loja-x" / "loja.txt").write_bytes(b"lojas/loja-x\n")
    (raiz / "env").mkdir()
    (raiz / "env" / "loja-x.env").write_text(
        "LOJA_DIR=lojas/loja-x\nREGIME=ensaio\nDRY_RUN=true\n"
        f"AGENT_TOKEN={token}\nAGENTE_URL={url}\n{env_extra}",
        encoding="utf-8")


class BaseLoja(unittest.TestCase):
    """cwd numa TemporaryDirectory com uma loja provisionada; o ambiente do
    processo como o systemd o dá (LOJA_DIR + ENV_FILE); o log substituído por
    um Mock; o canal por um CanalFalso; EXECUTORES vazio (como em produção)
    salvo o que cada teste registar."""

    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        anterior = os.getcwd()
        os.chdir(self.tmp.name)
        self.addCleanup(os.chdir, anterior)
        preparar_loja(Path(self.tmp.name))
        ambiente = mock.patch.dict(os.environ, {
            "LOJA_DIR": "lojas/loja-x", "ENV_FILE": "env/loja-x.env"})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        os.environ.pop("HOST_TOKEN", None)
        self.addCleanup(mock.patch.stopall)
        self.logs = mock.patch.object(sincronizar, "log", autospec=True).start()
        self.canal = CanalFalso()
        self.fabrica = mock.patch.object(
            sincronizar, "_abrir_canal", return_value=self.canal).start()
        mock.patch.dict(sincronizar.EXECUTORES, clear=True).start()

    # ── utilitários ──────────────────────────────────────────────────────

    def registar_executor(self, executor: ExecutorDeTeste | None = None
                          ) -> ExecutorDeTeste:
        executor = executor or ExecutorDeTeste()
        sincronizar.EXECUTORES[TIPO_TESTE] = executor
        return executor

    def programar_entrega(self, *itens: dict) -> None:
        self.canal.programar("GET", "/v1/comandos", resposta_de(*itens))

    def main(self) -> int:
        return sincronizar.main([])

    def eventos(self) -> list[str]:
        return [c.args[0] for c in self.logs.call_args_list]

    def texto_de_logs(self) -> str:
        return " ".join(str(c) for c in self.logs.call_args_list)

    def ledger(self) -> sqlite3.Connection:
        con = livro_comandos.abrir(Path("estado/loja-x/comandos.db"))
        self.addCleanup(con.close)
        return con

    def dump_do_ledger(self) -> str:
        caminho = Path("estado/loja-x/comandos.db")
        if not caminho.is_file():
            return ""
        con = sqlite3.connect(caminho)
        try:
            return "\n".join(
                repr(linha) for tabela in ("meta", "efeitos", "tentativas")
                for linha in con.execute(f"SELECT * FROM {tabela}"))
        finally:
            con.close()


# ─────────────────────────────────────────────────────────────────────────────
# A — configuração
# ─────────────────────────────────────────────────────────────────────────────


class Config(BaseLoja):

    def test_config_valida_normaliza_a_origin_e_nao_mostra_o_token(self) -> None:
        Path("env/loja-x.env").write_text(
            "LOJA_DIR=lojas/loja-x\n"
            f"AGENT_TOKEN={AGENT_TOKEN_FALSO}\nAGENTE_URL={URL}/\n",
            encoding="utf-8")
        cfg, causa = sincronizar.carregar_config_loja()
        self.assertEqual(causa, "")
        assert cfg is not None
        self.assertEqual((cfg.slug, cfg.base_url), ("loja-x", URL))
        self.assertEqual(cfg.agent_token, AGENT_TOKEN_FALSO)
        self.assertEqual(cfg.pasta_estado, Path("estado/loja-x"))
        self.assertNotIn(AGENT_TOKEN_FALSO, repr(cfg))

    def _com_env(self, conteudo: str) -> tuple:
        Path("env/loja-x.env").write_text(conteudo, encoding="utf-8")
        return sincronizar.carregar_config_loja()

    def test_agente_url_invalida_fail_closed_sem_requests(self) -> None:
        for mau in ("http://agente.exemplo.com", "https://agente.exemplo.com/v1",
                    "https://u:p@agente.exemplo.com", "https://agente.exemplo.com?x=1",
                    "agente.exemplo.com", "https://agente.exemplo.com:99999"):
            with self.subTest(url=mau):
                cfg, causa = self._com_env(
                    f"AGENT_TOKEN={AGENT_TOKEN_FALSO}\nAGENTE_URL={mau}\n")
                self.assertIsNone(cfg)
                self.assertEqual(causa, "AGENTE_URL fora da forma")
                self.assertEqual(self.main(), 2)
        self.fabrica.assert_not_called()
        self.assertEqual(self.canal.pedidos, [])
        self.assertIn("sincronizar.config_invalida", self.eventos())

    def test_agente_url_em_falta(self) -> None:
        cfg, causa = self._com_env(f"AGENT_TOKEN={AGENT_TOKEN_FALSO}\n")
        self.assertIsNone(cfg)
        self.assertEqual(causa, "AGENTE_URL em falta")

    def test_agent_token_obrigatorio_e_na_forma_sem_mostrar_valor(self) -> None:
        cfg, causa = self._com_env(f"AGENTE_URL={URL}\n")
        self.assertEqual((cfg, causa), (None, "AGENT_TOKEN em falta"))
        for mau in ("curto", AGENT_TOKEN_FALSO + "x", "c" * 42 + "!"):
            with self.subTest(tamanho=len(mau)):
                cfg, causa = self._com_env(
                    f"AGENT_TOKEN={mau}\nAGENTE_URL={URL}\n")
                self.assertEqual((cfg, causa), (None, "AGENT_TOKEN fora da forma"))
                self.assertNotIn(mau, causa)
        self.assertEqual(self.main(), 2)
        self.fabrica.assert_not_called()

    def test_host_token_nao_e_necessario(self) -> None:
        """O env do host nem existe neste cwd: a loja sincroniza só com o
        env dela."""
        self.assertFalse(Path("env/.host.env").exists())
        cfg, causa = sincronizar.carregar_config_loja()
        self.assertEqual(causa, "")
        self.assertEqual(self.main(), 0)

    def test_host_token_no_env_da_loja_e_fail_closed(self) -> None:
        cfg, causa = self._com_env(
            f"AGENT_TOKEN={AGENT_TOKEN_FALSO}\nAGENTE_URL={URL}\n"
            f"HOST_TOKEN={HOST_TOKEN_FALSO}\n")
        self.assertIsNone(cfg)
        self.assertIn("HOST_TOKEN", causa)
        self.assertNotIn(HOST_TOKEN_FALSO, causa)
        self.assertEqual(self.main(), 2)
        self.fabrica.assert_not_called()

    def test_host_token_no_ambiente_do_processo_e_fail_closed(self) -> None:
        with mock.patch.dict(os.environ, {"HOST_TOKEN": HOST_TOKEN_FALSO}):
            self.assertEqual(self.main(), 2)
        self.fabrica.assert_not_called()
        self.assertNotIn(HOST_TOKEN_FALSO, self.texto_de_logs())

    def test_env_de_outra_loja_ou_loja_dir_divergente_fail_closed(self) -> None:
        with mock.patch.dict(os.environ, {"ENV_FILE": "env/loja-y.env"}):
            Path("env/loja-y.env").write_text(
                f"AGENT_TOKEN={AGENT_TOKEN_FALSO}\nAGENTE_URL={URL}\n",
                encoding="utf-8")
            self.assertEqual(sincronizar.carregar_config_loja(),
                             (None, "ENV_FILE não é o env desta loja"))
        cfg, causa = self._com_env(
            f"LOJA_DIR=lojas/outra\nAGENT_TOKEN={AGENT_TOKEN_FALSO}\n"
            f"AGENTE_URL={URL}\n")
        self.assertEqual(causa, "LOJA_DIR do env da loja diverge do do processo")

    def test_loja_nao_provisionada_ou_marca_de_outro_dono(self) -> None:
        Path("estado/loja-x/loja.txt").write_bytes(b"outra/loja-x\n")
        cfg, causa = sincronizar.carregar_config_loja()
        self.assertEqual(causa, "a marca de dono da pasta de estado não é desta loja")
        Path("estado/loja-x/loja.txt").unlink()
        Path("estado/loja-x").rmdir()
        cfg, causa = sincronizar.carregar_config_loja()
        self.assertIn("não está provisionada", causa)

    def test_o_canal_real_leva_o_agent_token_e_nunca_o_host_token(self) -> None:
        """O fio real: o bearer é o AGENT_TOKEN, só para a AGENTE_URL."""
        cfg, _ = sincronizar.carregar_config_loja()
        assert cfg is not None
        vistos: list[httpx.Request] = []

        def tratar(pedido: httpx.Request) -> httpx.Response:
            vistos.append(pedido)
            return httpx.Response(204)

        real = httpx.Client

        def fabrica(**kw: object) -> httpx.Client:
            kw["transport"] = httpx.MockTransport(tratar)
            return real(**kw)

        with mock.patch.object(agente_http.httpx, "Client", fabrica):
            canal = agente_http.CanalAgente(cfg.base_url, cfg.agent_token)
        try:
            canal.get("/v1/comandos")
        finally:
            canal.fechar()
        self.assertEqual(str(vistos[0].url), f"{URL}/v1/comandos")
        self.assertEqual(vistos[0].headers["authorization"],
                         f"Bearer {AGENT_TOKEN_FALSO}")
        self.assertNotIn(HOST_TOKEN_FALSO, str(vistos[0].headers))


class EnvDaLojaVindoDoProvisionador(unittest.TestCase):
    """A ponta do M2-C que o M2-E consome: o env que a captura do claim
    escreve é, por si só, uma configuração válida do sincronizador — numa
    escrita atómica única, com AGENTE_URL e sem HOST_TOKEN."""

    def test_a_captura_escreve_token_e_agente_url_numa_so_escrita(self) -> None:
        import provisionador

        with TemporaryDirectory() as d:
            anterior = os.getcwd()
            os.chdir(d)
            try:
                escritas: list[bytes] = []
                real = provisionador._escrever_atomico

                def espiar(alvo: Path, conteudo: bytes) -> None:
                    escritas.append(conteudo)
                    real(alvo, conteudo)

                with mock.patch.object(provisionador, "_escrever_atomico", espiar):
                    provisionador.capturar_token("loja-x", AGENT_TOKEN_FALSO, URL)
                self.assertEqual(len(escritas), 1)
                texto = escritas[0].decode("utf-8")
                self.assertIn(f"AGENT_TOKEN={AGENT_TOKEN_FALSO}\n", texto)
                self.assertIn(f"AGENTE_URL={URL}\n", texto)
                self.assertNotIn("HOST_TOKEN", texto)
                Path("lojas/loja-x").mkdir(parents=True)
                Path("estado/loja-x").mkdir(parents=True)
                with mock.patch.dict(os.environ, {
                        "LOJA_DIR": "lojas/loja-x",
                        "ENV_FILE": "env/loja-x.env"}):
                    os.environ.pop("HOST_TOKEN", None)
                    cfg, causa = sincronizar.carregar_config_loja()
                self.assertEqual(causa, "")
                assert cfg is not None
                self.assertEqual(cfg.base_url, URL)
            finally:
                os.chdir(anterior)


# ─────────────────────────────────────────────────────────────────────────────
# B — estado real (POST /v1/estado)
# ─────────────────────────────────────────────────────────────────────────────


def _chaves_topo_do_contrato() -> set[str]:
    """As chaves de topo do situacao/1, lidas do próprio app/src/estado.js —
    lidas e não repetidas aqui, para não haver uma segunda cópia."""
    fonte = (REPO / "app" / "src" / "estado.js").read_text(encoding="utf-8")
    bloco = fonte.partition("export const CHAVES_TOPO = new Set([")[2]
    bloco = bloco.partition("]);")[0]
    return set(re.findall(r"'([a-z_]+)'", bloco))


class Estado(BaseLoja):

    def test_post_situacao_1_real_de_uma_loja_na_fase_1(self) -> None:
        """Sem loja.toml (Fase 1) e sem base: o documento é o situacao/1 que
        o situacao.py produz — «sem-dados», parada — e não uma invenção."""
        self.assertEqual(self.main(), 0)
        (corpo,) = self.canal.de("POST", "/v1/estado")
        self.assertEqual(corpo["contrato"], "situacao/1")
        self.assertEqual(corpo["loja"], "loja-x")
        self.assertLessEqual(set(corpo), _chaves_topo_do_contrato())
        self.assertEqual(corpo["configuracao"]["regime"], "ensaio")
        self.assertIs(corpo["configuracao"]["dry_run"], True)
        self.assertEqual((corpo["estado"], corpo["viva"], corpo["saude"]),
                         ("sem-dados", False, "parada"))
        self.assertRegex(corpo["em"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        # O estado vai antes dos comandos.
        self.assertEqual([m for m, _, _ in self.canal.pedidos], ["POST", "GET"])
        self.assertNotIn(AGENT_TOKEN_FALSO, json.dumps(corpo))

    def test_com_a_base_criada_pelo_provisioning_reporta_nunca_correu(self) -> None:
        from nucleo import registo
        registo.abrir_db(Path("estado/loja-x/assistente.db")).close()
        self.assertEqual(self.main(), 0)
        (corpo,) = self.canal.de("POST", "/v1/estado")
        self.assertEqual(corpo["estado"], "nunca-correu")
        self.assertEqual(corpo["saude"], "parada")
        self.assertIn("batimento", corpo)

    def test_loja_opcional_e_so_para_quem_observa(self) -> None:
        """A extensão do carregar_config que o estado da Fase 1 precisa não
        muda nada a quem decide: sem loja.toml a passagem continua a não
        arrancar, e loja_opcional sem so_leitura é recusado."""
        from nucleo.config import SO_A_BASE, carregar_config
        with self.assertRaises(SystemExit):
            carregar_config(None, SO_A_BASE, so_leitura=True)
        with self.assertRaises(ValueError):
            carregar_config(None, SO_A_BASE, loja_opcional=True)
        cfg = carregar_config(None, SO_A_BASE, so_leitura=True,
                              loja_opcional=True)
        self.assertEqual((cfg.raiz, cfg.identificador), (Path("lojas/loja-x"), "loja-x"))
        # Observar não criou nada na pasta de estado.
        self.assertEqual(sorted(p.name for p in Path("estado/loja-x").iterdir()),
                         ["loja.txt"])

    def test_respostas_2xx_projecao_atualizada_ou_obsoleta(self) -> None:
        for projecao in ("atualizada", "obsoleta"):
            with self.subTest(projecao=projecao):
                self.canal.programar("POST", "/v1/estado", httpx.Response(
                    200, json={"projecao": projecao}))
                self.assertEqual(self.main(), 0)
        self.assertIn("sincronizar.estado", self.eventos())

    def test_401_403_no_estado_fail_closed_sem_pedir_comandos(self) -> None:
        for status in (401, 403):
            with self.subTest(status=status):
                self.canal.pedidos.clear()
                self.canal.programar("POST", "/v1/estado", httpx.Response(status))
                self.assertEqual(self.main(), 2)
                self.assertEqual(self.canal.de("GET", "/v1/comandos"), [])
        self.assertIn("sincronizar.autenticacao", self.eventos())
        self.assertFalse(Path("estado/loja-x/comandos.db").exists())

    # M2-F: o GATE que o M2-E deixou para o primeiro executor real. Com
    # efeitos reais, um estado que o control plane não aceitou adia os
    # comandos: nem GET, nem ledger, nem efeito — o dashboard não podia
    # confirmar o que mudasse.

    def test_400_no_estado_e_config_e_os_comandos_esperam(self) -> None:
        self.programar_entrega(entrega(tipo="pausar", payload={}))
        self.canal.programar("POST", "/v1/estado", httpx.Response(400))
        self.assertEqual(self.main(), 2)
        self.assertEqual(self.canal.de("GET", "/v1/comandos"), [])
        self.assertIn("sincronizar.comandos_adiados", self.eventos())
        self.assertFalse(Path("estado/loja-x/comandos.db").exists())
        self.assertFalse(Path("estado/loja-x/pausada").exists())

    def test_transporte_ou_5xx_no_estado_e_exit_1_e_os_comandos_esperam(self) -> None:
        for falha in (agente_http.ErroTransporte("rede em baixo"),
                      httpx.Response(503)):
            with self.subTest(falha=type(falha).__name__):
                self.canal.pedidos.clear()
                self.canal.programar("POST", "/v1/estado", falha)
                self.assertEqual(self.main(), 1)
                self.assertEqual(self.canal.de("GET", "/v1/comandos"), [])

    def test_estado_local_indisponivel_tambem_adia_os_comandos(self) -> None:
        with mock.patch.object(sincronizar, "documento_de_estado",
                               side_effect=sincronizar.EstadoIndisponivel("x")):
            self.assertEqual(self.main(), 1)
        self.assertEqual(self.canal.de("GET", "/v1/comandos"), [])

    def test_os_comandos_adiados_correm_no_run_seguinte(self) -> None:
        executor = self.registar_executor()
        self.canal.programar("POST", "/v1/estado", httpx.Response(503))
        self.programar_entrega(entrega())
        self.assertEqual(self.main(), 1)
        self.assertEqual(executor.chamadas, [])
        self.assertEqual(self.main(), 0)
        self.assertEqual(len(executor.chamadas), 1)
        self.assertEqual(len(self.canal.resultados()), 1)

    def test_estado_local_indisponivel_nao_inventa_documento(self) -> None:
        with mock.patch.object(sincronizar, "documento_de_estado",
                               side_effect=sincronizar.EstadoIndisponivel("x")):
            self.assertEqual(self.main(), 1)
        self.assertEqual(self.canal.de("POST", "/v1/estado"), [])
        self.assertIn("sincronizar.estado_indisponivel", self.eventos())

    def test_documento_de_outra_loja_nao_e_enviado(self) -> None:
        cfg, _ = sincronizar.carregar_config_loja()
        assert cfg is not None
        import situacao
        real = situacao.situacao

        def outra(c, dias=30):  # noqa: ANN001, ANN202
            doc = real(c, dias)
            doc["loja"] = "outra-loja"
            return doc

        with mock.patch.object(situacao, "situacao", outra):
            with self.assertRaises(sincronizar.EstadoIndisponivel):
                sincronizar.documento_de_estado(cfg)


# ─────────────────────────────────────────────────────────────────────────────
# C — o poll de comandos
# ─────────────────────────────────────────────────────────────────────────────


class Poll(BaseLoja):

    def test_204_e_nada_a_fazer(self) -> None:
        self.assertEqual(self.main(), 0)
        self.assertIn("sincronizar.sem_comandos", self.eventos())
        self.assertEqual(self.canal.resultados(), [])
        con = self.ledger()
        self.assertEqual(con.execute("SELECT COUNT(*) FROM efeitos").fetchone(), (0,))

    def test_comando_valido_executa_prova_e_confirma(self) -> None:
        executor = self.registar_executor()
        self.programar_entrega(entrega())
        self.assertEqual(self.main(), 0)
        self.assertEqual(executor.chamadas, [{"alvo": MARCA_PAYLOAD}])
        self.assertEqual(self.canal.de("POST", CAMINHO_RESULTADO), [{
            "claim_nonce": NONCE_1, "estado": "succeeded",
            "resultado": {"aplicado": True}}])
        con = self.ledger()
        efeito = livro_comandos.obter_efeito(con, CMD)
        assert efeito is not None
        self.assertEqual((efeito.tipo, efeito.desfecho), (TIPO_TESTE, "succeeded"))
        t = livro_comandos.obter_tentativa(con, CMD, NONCE_1)
        assert t is not None
        self.assertEqual((t.estado, t.numero, t.lease_expira_em),
                         ("confirmada", 1, LEASE))
        self.assertIn("sincronizar.confirmado", self.eventos())

    def test_o_command_id_e_percent_encoded_no_path(self) -> None:
        self.registar_executor()
        self.programar_entrega(entrega(command_id="cmd:1"))
        self.assertEqual(self.main(), 0)
        self.assertEqual(len(self.canal.de("POST", "/v1/comandos/cmd%3A1/resultado")), 1)

    def test_respostas_malformadas_nao_tocam_em_nada(self) -> None:
        """Classe A: identidade não confiável → zero ledger, zero execução,
        zero POST de resultado. A lease expira e o sweep governa."""
        executor = self.registar_executor()
        base = entrega()
        maus = {
            "nao_json": httpx.Response(200, content=b"<html>"),
            "bytes_invalidos": httpx.Response(200, content=b"\xff\xfe"),
            "envelope_extra": httpx.Response(200, json={"comandos": [base], "x": 1}),
            "lista_vazia": httpx.Response(200, json={"comandos": []}),
            "dois_comandos": resposta_de(base, entrega(command_id="cmd-2")),
            "chave_extra": resposta_de({**base, "store_id": "loja-b"}),
            "chave_em_falta": resposta_de({k: v for k, v in base.items() if k != "tentativa"}),
            "id_com_barra": resposta_de(entrega(command_id="../x")),
            "id_vazio": resposta_de(entrega(command_id="")),
            "tipo_nao_texto": resposta_de({**base, "tipo": 7}),
            "tipo_fora_da_forma": resposta_de(entrega(tipo="Pausar!")),
            "nonce_maiusculas": resposta_de(entrega(
                nonce="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa".upper())),
            "nonce_nao_v4": resposta_de(entrega(
                nonce="aaaaaaaa-aaaa-1aaa-8aaa-aaaaaaaaaaaa")),
            "nonce_nao_uuid": resposta_de(entrega(nonce="x" * 36)),
            "lease_invalida": resposta_de(entrega(lease="amanha")),
            "tentativa_bool": resposta_de({**base, "tentativa": True}),
            "tentativa_zero": resposta_de(entrega(numero=0)),
        }
        for nome, resposta in maus.items():
            with self.subTest(caso=nome):
                self.canal.programar("GET", "/v1/comandos", resposta)
                self.assertEqual(self.main(), 1)
        self.assertEqual(executor.chamadas, [])
        self.assertEqual(self.canal.resultados(), [])
        con = self.ledger()
        self.assertEqual(con.execute("SELECT COUNT(*) FROM efeitos").fetchone(), (0,))
        self.assertEqual(con.execute("SELECT COUNT(*) FROM tentativas").fetchone(), (0,))
        self.assertIn("sincronizar.entrega_invalida", self.eventos())

    def test_tipo_nao_suportado_fecha_failed_sem_side_effect(self) -> None:
        """Nenhum executor registado (o estado real deste passe): fail
        closed — nada corre, o desfecho failed é provado e reportado, e a
        fila da loja não fica presa."""
        self.programar_entrega(entrega(tipo="pausar"))
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.canal.de("POST", CAMINHO_RESULTADO), [{
            "claim_nonce": NONCE_1, "estado": "failed",
            "erro": sincronizar.ERRO_SEM_EXECUTOR}])
        efeito = livro_comandos.obter_efeito(self.ledger(), CMD)
        assert efeito is not None
        self.assertEqual(efeito.desfecho, "failed")
        self.assertIn("sincronizar.sem_executor", self.eventos())

    def test_os_unicos_executores_reais_sao_pausar_e_retomar(self) -> None:
        """Sem o patch do harness: o registo real tem SÓ os dois executores
        replay-safe do M2-F — mais nenhum tipo corre neste host."""
        mock.patch.stopall()
        self.assertEqual(sincronizar.EXECUTORES, {
            "pausar": sincronizar.executar_pausar,
            "retomar": sincronizar.executar_retomar})

    def test_payload_nao_objeto_com_identidade_valida_fecha_failed(self) -> None:
        executor = self.registar_executor()
        self.programar_entrega(entrega(payload=["nao", "objeto"]))
        self.assertEqual(self.main(), 0)
        self.assertEqual(executor.chamadas, [])
        (corpo,) = self.canal.resultados()
        self.assertEqual((corpo["estado"], corpo["erro"]),
                         ("failed", sincronizar.ERRO_PAYLOAD))

    def test_get_401_403_e_config_e_5xx_transporte(self) -> None:
        for status, saida in ((401, 2), (403, 2), (400, 2), (500, 1), (503, 1)):
            with self.subTest(status=status):
                self.canal.programar("GET", "/v1/comandos", httpx.Response(status))
                self.assertEqual(self.main(), saida)
        self.canal.programar("GET", "/v1/comandos",
                             agente_http.ErroTransporte("timeout"))
        self.assertEqual(self.main(), 1)
        self.assertEqual(self.canal.resultados(), [])


# ─────────────────────────────────────────────────────────────────────────────
# D — ledger, crash, replay e idempotência
# ─────────────────────────────────────────────────────────────────────────────


class Replay(BaseLoja):

    def tentativa(self, nonce: str = NONCE_1) -> livro_comandos.Tentativa:
        t = livro_comandos.obter_tentativa(self.ledger(), CMD, nonce)
        assert t is not None
        return t

    def test_mesma_entrega_outra_vez_nao_reexecuta(self) -> None:
        executor = self.registar_executor()
        cfg, _ = sincronizar.carregar_config_loja()
        assert cfg is not None
        con = self.ledger()
        e = sincronizar.validar_entrega({"comandos": [entrega()]})
        self.canal.programar("POST", CAMINHO_RESULTADO, httpx.Response(503))
        self.assertEqual(sincronizar.processar(con, self.canal, e), "transporte")
        self.assertEqual(sincronizar.processar(con, self.canal, e), "ok")
        self.assertEqual(len(executor.chamadas), 1)
        primeiro, segundo = self.canal.resultados()
        self.assertEqual(primeiro, segundo)  # o MESMO desfecho, byte a byte
        self.assertIn("sincronizar.ja_provado", self.eventos())

    def test_nonce_novo_com_efeito_provado_nao_reexecuta(self) -> None:
        """A exceção explícita dos comandos de loja: um efeito provado por
        command_id responde à entrega nova com o desfecho persistido."""
        executor = self.registar_executor()
        self.programar_entrega(entrega())
        self.canal.programar("POST", CAMINHO_RESULTADO, httpx.Response(409))
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.tentativa(NONCE_1).estado, "stale")
        self.programar_entrega(entrega(nonce=NONCE_2, numero=2, lease=LEASE_2))
        self.assertEqual(self.main(), 0)
        self.assertEqual(len(executor.chamadas), 1)
        primeiro, segundo = self.canal.resultados()
        self.assertEqual(primeiro["claim_nonce"], NONCE_1)
        self.assertEqual(segundo["claim_nonce"], NONCE_2)
        self.assertEqual({k: v for k, v in primeiro.items() if k != "claim_nonce"},
                         {k: v for k, v in segundo.items() if k != "claim_nonce"})
        self.assertEqual(self.tentativa(NONCE_2).estado, "confirmada")

    def test_post_falha_depois_da_prova_e_o_rerun_so_reenvia(self) -> None:
        executor = self.registar_executor()
        self.programar_entrega(entrega())
        self.canal.programar("POST", CAMINHO_RESULTADO,
                             agente_http.ErroTransporte("rede em baixo"))
        self.assertEqual(self.main(), 1)
        efeito = livro_comandos.obter_efeito(self.ledger(), CMD)
        assert efeito is not None
        self.assertEqual(efeito.desfecho, "succeeded")  # prova ANTES do POST
        self.assertEqual(self.tentativa().estado, "recebida")
        # Run seguinte: só o acknowledgement — e o GET não é a origem dele.
        self.canal.pedidos.clear()
        self.assertEqual(self.main(), 0)
        self.assertEqual(len(executor.chamadas), 1)
        self.assertEqual([(m, p) for m, p, _ in self.canal.pedidos], [
            ("POST", "/v1/estado"), ("POST", CAMINHO_RESULTADO),
            ("GET", "/v1/comandos")])
        self.assertEqual(self.tentativa().estado, "confirmada")

    def test_crash_entre_a_prova_e_o_post_reenvia_sem_reexecutar(self) -> None:
        executor = self.registar_executor()
        self.programar_entrega(entrega())
        with mock.patch.object(sincronizar, "enviar_resultado",
                               side_effect=KeyboardInterrupt("kill -9 simulado")):
            with self.assertRaises(KeyboardInterrupt):
                self.main()
        self.assertEqual(self.canal.resultados(), [])
        self.assertEqual(self.main(), 0)
        self.assertEqual(len(executor.chamadas), 1)
        self.assertEqual(len(self.canal.resultados()), 1)
        self.assertEqual(self.tentativa().estado, "confirmada")

    def test_crash_antes_do_efeito_retoma_a_mesma_entrega(self) -> None:
        """A entrega ficou registada, o processo morreu antes do executor:
        nada foi decidido nem enviado; o GET reentrega a MESMA tentativa e o
        efeito (replay-safe) corre então — uma vez."""
        executor = self.registar_executor()
        self.programar_entrega(entrega())
        with mock.patch.object(sincronizar, "_executar",
                               side_effect=KeyboardInterrupt("crash")):
            with self.assertRaises(KeyboardInterrupt):
                self.main()
        efeito = livro_comandos.obter_efeito(self.ledger(), CMD)
        assert efeito is not None
        self.assertIsNone(efeito.desfecho)
        self.assertEqual(self.tentativa().estado, "recebida")
        self.assertEqual(self.canal.resultados(), [])
        # O resume-first não envia o que não está decidido.
        self.assertEqual(livro_comandos.por_confirmar(self.ledger(), 5), [])
        self.programar_entrega(entrega())
        self.assertEqual(self.main(), 0)
        self.assertEqual(len(executor.chamadas), 1)
        self.assertEqual(self.tentativa().estado, "confirmada")

    def test_2xx_404_409_fecham_a_entrega_sem_reexecutar(self) -> None:
        for status, estado in ((200, "confirmada"), (404, "stale"), (409, "stale")):
            with self.subTest(status=status):
                command_id = f"cmd-{status}"
                executor = self.registar_executor(ExecutorDeTeste())
                self.programar_entrega(entrega(command_id=command_id))
                self.canal.programar("POST", f"/v1/comandos/{command_id}/resultado",
                                     httpx.Response(status))
                self.assertEqual(self.main(), 0)
                t = livro_comandos.obter_tentativa(self.ledger(), command_id, NONCE_1)
                assert t is not None
                self.assertEqual(t.estado, estado)
                # Um run seguinte sem entrega nova não reenvia nem reexecuta.
                antes = len(self.canal.resultados())
                self.assertEqual(self.main(), 0)
                self.assertEqual(len(self.canal.resultados()), antes)
                self.assertEqual(len(executor.chamadas), 1)

    def test_5xx_e_rede_mantem_o_ack_pendente_ate_confirmar(self) -> None:
        executor = self.registar_executor()
        self.programar_entrega(entrega())
        self.canal.programar("POST", CAMINHO_RESULTADO, httpx.Response(503),
                             httpx.Response(429),
                             agente_http.ErroTransporte("timeout"))
        self.assertEqual(self.main(), 1)
        self.assertEqual(self.main(), 1)
        self.assertEqual(self.main(), 1)
        self.assertEqual(self.tentativa().estado, "recebida")
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.tentativa().estado, "confirmada")
        self.assertEqual(len(executor.chamadas), 1)
        self.assertEqual(len(self.canal.resultados()), 4)
        # Enquanto o ack esteve pendente não se pediu trabalho novo.
        self.assertEqual(len(self.canal.de("GET", "/v1/comandos")), 2)

    def test_401_403_no_resultado_fail_closed_e_o_ack_fica_pendente(self) -> None:
        self.registar_executor()
        self.programar_entrega(entrega())
        self.canal.programar("POST", CAMINHO_RESULTADO, httpx.Response(401))
        self.assertEqual(self.main(), 2)
        self.assertEqual(self.tentativa().estado, "recebida")
        self.canal.programar("POST", CAMINHO_RESULTADO, httpx.Response(403))
        self.assertEqual(self.main(), 2)
        self.assertEqual(len(self.canal.de("GET", "/v1/comandos")), 1)
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.tentativa().estado, "confirmada")

    def test_falha_transitoria_nao_decide_nem_reporta_e_o_rerun_converge(self) -> None:
        executor = self.registar_executor()
        executor.falhas.append(sincronizar.FalhaTransitoria("disco ocupado"))
        self.programar_entrega(entrega())
        self.assertEqual(self.main(), 1)
        self.assertEqual(self.canal.resultados(), [])
        efeito = livro_comandos.obter_efeito(self.ledger(), CMD)
        assert efeito is not None
        self.assertIsNone(efeito.desfecho)
        self.programar_entrega(entrega())
        self.assertEqual(self.main(), 0)
        self.assertEqual(len(executor.chamadas), 2)  # replay-safe, por contrato
        self.assertEqual(self.canal.resultados()[0]["estado"], "succeeded")

    def test_falha_deterministica_decide_failed_com_erro_redigido(self) -> None:
        executor = self.registar_executor()
        executor.falhas.append(sincronizar.FalhaDeterministica(
            f"recusado {AGENT_TOKEN_FALSO} " + "x" * 600))
        self.programar_entrega(entrega())
        self.assertEqual(self.main(), 0)
        (corpo,) = self.canal.resultados()
        self.assertEqual(corpo["estado"], "failed")
        self.assertNotIn(AGENT_TOKEN_FALSO, corpo["erro"])
        self.assertIn("[redigido]", corpo["erro"])
        self.assertLessEqual(len(corpo["erro"]), sincronizar.LIMITE_ERRO)

    def test_bug_do_executor_nao_decide_nada(self) -> None:
        executor = self.registar_executor()
        executor.falhas.append(KeyError("bug"))
        self.programar_entrega(entrega())
        self.assertEqual(self.main(), 1)
        self.assertEqual(self.canal.resultados(), [])
        self.assertIn("sincronizar.executor_falhou", self.eventos())

    def test_resultado_redigido_e_limitado(self) -> None:
        self.registar_executor(ExecutorDeTeste({"nota": f"t={AGENT_TOKEN_FALSO}"}))
        self.programar_entrega(entrega())
        self.assertEqual(self.main(), 0)
        (corpo,) = self.canal.resultados()
        self.assertEqual(corpo["resultado"], {"nota": "t=[redigido]"})
        # Texto grande que NÃO tem a forma de um token (senão era redigido).
        self.registar_executor(ExecutorDeTeste({"grande": "y " * 3000}))
        self.programar_entrega(entrega(command_id="cmd-2"))
        self.assertEqual(self.main(), 0)
        corpo = self.canal.resultados()[-1]
        self.assertEqual(corpo, {"claim_nonce": NONCE_1, "estado": "succeeded"})
        self.assertIn("sincronizar.resultado_descartado", self.eventos())

    def test_mesmo_command_id_com_payload_ou_tipo_diferente_fail_closed(self) -> None:
        executor = self.registar_executor()
        self.programar_entrega(entrega())
        self.assertEqual(self.main(), 0)
        antes = len(self.canal.resultados())
        for mudado in (entrega(payload={"alvo": "outro"}, nonce=NONCE_2),
                       entrega(tipo="outro_tipo", nonce=NONCE_2)):
            with self.subTest(mudado=mudado["tipo"]):
                self.programar_entrega(mudado)
                self.assertEqual(self.main(), 1)
        self.assertEqual(len(executor.chamadas), 1)
        self.assertEqual(len(self.canal.resultados()), antes)
        self.assertIsNone(livro_comandos.obter_tentativa(self.ledger(), CMD, NONCE_2))
        self.assertIn("sincronizar.identidade_divergente", self.eventos())

    def test_mesma_tentativa_com_outro_numero_ou_lease_fail_closed(self) -> None:
        self.registar_executor()
        self.programar_entrega(entrega())
        self.canal.programar("POST", CAMINHO_RESULTADO, httpx.Response(503))
        self.assertEqual(self.main(), 1)
        self.canal.programar("POST", CAMINHO_RESULTADO, httpx.Response(503))
        self.programar_entrega(entrega(numero=2))
        self.assertEqual(self.main(), 1)  # o reenvio falhou: nem há GET
        con = self.ledger()
        for mudada in (entrega(numero=2), entrega(lease=LEASE_2)):
            with self.subTest(numero=mudada["tentativa"]):
                e = sincronizar.validar_entrega({"comandos": [mudada]})
                self.assertEqual(sincronizar.processar(con, self.canal, e), "local")

    def test_ordem_executor_prova_post(self) -> None:
        ordem: list[str] = []
        executor = self.registar_executor()
        executor_real = executor.__call__

        def espiar_executor(payload: dict) -> object:
            ordem.append("efeito")
            return executor_real(payload)

        sincronizar.EXECUTORES[TIPO_TESTE] = espiar_executor
        registar_real = livro_comandos.registar_desfecho

        def espiar_registo(*a: object, **k: object) -> object:
            ordem.append("prova")
            return registar_real(*a, **k)

        post_real = self.canal.post

        def espiar_post(caminho: str, corpo: dict) -> httpx.Response:
            if caminho.endswith("/resultado"):
                ordem.append("post")
            return post_real(caminho, corpo)

        self.programar_entrega(entrega())
        with mock.patch.object(livro_comandos, "registar_desfecho", espiar_registo), \
                mock.patch.object(self.canal, "post", espiar_post):
            self.assertEqual(self.main(), 0)
        self.assertEqual(ordem, ["efeito", "prova", "post"])


# O schema exato, com uma única alteração cirúrgica: mesmas tabelas, mesmas
# colunas, uma constraint a menos (ou um objeto a mais). É o que a review do
# M2-E (fix pass 3) mostrou que o pré-exame aceitava.
SEM_PK_EFEITOS = ("    command_id   TEXT PRIMARY KEY,",
                  "    command_id   TEXT NOT NULL,")
SEM_PK_TENTATIVAS = (
    "    CHECK ((estado = 'recebida') = (fechada_em IS NULL)),\n"
    "    PRIMARY KEY (command_id, claim_nonce)\n",
    "    CHECK ((estado = 'recebida') = (fechada_em IS NULL))\n")
SEM_FK = ("    command_id      TEXT NOT NULL REFERENCES efeitos (command_id),",
          "    command_id      TEXT NOT NULL,")
SEM_CHECK_DECIDIDO = (
    "    CHECK ((desfecho IS NULL) = (decidido_em IS NULL)),\n", "")
SEM_CHECK_DESFECHO = (
    "    desfecho     TEXT CHECK (desfecho IN ('succeeded','failed')),",
    "    desfecho     TEXT,")
VARIANTES = {
    "sem_pk_efeitos": SEM_PK_EFEITOS,
    "sem_pk_tentativas": SEM_PK_TENTATIVAS,
    "sem_fk": SEM_FK,
    "sem_check_decidido": SEM_CHECK_DECIDIDO,
    "sem_check_desfecho": SEM_CHECK_DESFECHO,
}


def criar_base_variante(caminho: Path, antigo: str, novo: str) -> None:
    """Uma base com o DDL do ledger alterado num único sítio — criada com
    sqlite3 cru, como alguém de fora do módulo dono a criaria."""
    ddl = [d.replace(antigo, novo) for d in livro_comandos._CRIACAO]
    assert sum(d.count(antigo) for d in livro_comandos._CRIACAO) == 1, antigo
    con = sqlite3.connect(caminho)
    try:
        for d in ddl:
            con.execute(d)
        con.execute("INSERT INTO meta (chave, valor) VALUES ('esquema', ?)",
                    (str(livro_comandos.SCHEMA_VERSAO),))
        con.commit()
    finally:
        con.close()


def criar_base_com_orfa(caminho: Path) -> None:
    """Uma base com o schema EXATO e uma tentativa sem o efeito dela —
    escrita com as FOREIGN KEY desligadas (o default do sqlite3 cru)."""
    livro_comandos.abrir(caminho).close()
    con = sqlite3.connect(caminho)
    try:
        con.execute(
            "INSERT INTO tentativas (command_id, claim_nonce, numero, "
            "lease_expira_em, recebida_em, estado) "
            "VALUES ('fantasma', ?, 1, ?, ?, 'recebida')",
            (NONCE_1, LEASE, LEASE))
        con.commit()
        assert con.execute("PRAGMA quick_check").fetchall() == [("ok",)]
        assert con.execute("PRAGMA foreign_key_check").fetchall()
    finally:
        con.close()


def criar_base_com_trigger(caminho: Path) -> None:
    livro_comandos.abrir(caminho).close()
    con = sqlite3.connect(caminho)
    try:
        con.execute("CREATE TRIGGER apaga AFTER INSERT ON tentativas "
                    "BEGIN DELETE FROM efeitos; END")
        con.commit()
    finally:
        con.close()


def criar_ficheiro_vazio(caminho: Path) -> None:
    caminho.write_bytes(b"")


def criar_base_so_com_view(caminho: Path) -> None:
    con = sqlite3.connect(caminho)
    try:
        con.execute("CREATE VIEW intrusa AS SELECT 1 AS x")
        con.commit()
    finally:
        con.close()


def criar_base_sem_objetos_nao_vazia(caminho: Path) -> None:
    """Um SQLite válido, com cabeçalho e páginas, mas sem objeto nenhum —
    uma tabela criada e largada deixa exatamente isso."""
    con = sqlite3.connect(caminho)
    try:
        con.execute("PRAGMA user_version = 7")
        con.execute("CREATE TABLE efemera (x)")
        con.execute("DROP TABLE efemera")
        con.commit()
    finally:
        con.close()
    assert caminho.stat().st_size > 0


def sidecars(pasta: Path) -> list[str]:
    """Journal, WAL, SHM ou temps do bootstrap deixados numa pasta."""
    return sorted(p.name for p in pasta.iterdir()
                  if p.name.endswith(("-journal", "-wal", "-shm"))
                  or ".tmp-" in p.name)


def impressao_do_ficheiro(caminho: Path) -> tuple[bytes, int]:
    return caminho.read_bytes(), caminho.stat().st_mtime_ns


class LedgerCorrompido(BaseLoja):
    """Corrupção, schema desconhecido ou versão mais nova: FAIL CLOSED — o
    estado real continua a ser reportado, mas nenhum GET de comandos e
    nenhum efeito."""

    def _correr_com_base(self, preparar) -> None:  # noqa: ANN001
        executor = self.registar_executor()
        caminho = Path("estado/loja-x/comandos.db")
        preparar(caminho)
        antes = impressao_do_ficheiro(caminho)
        self.programar_entrega(entrega())
        self.assertEqual(self.main(), 1)
        # Recusada sem mutação: nem reparo, nem migração, nem recriação.
        self.assertEqual(impressao_do_ficheiro(caminho), antes)
        self.assertEqual(sidecars(caminho.parent), [])
        self.assertEqual(self.canal.de("GET", "/v1/comandos"), [])
        self.assertEqual(len(self.canal.de("POST", "/v1/estado")), 1)
        self.assertEqual(executor.chamadas, [])
        self.assertIn("sincronizar.ledger_indisponivel", self.eventos())

    def test_ficheiro_que_nao_e_sqlite(self) -> None:
        self._correr_com_base(lambda c: c.write_bytes(b"isto nao e sqlite" * 50))

    def test_schema_desconhecido(self) -> None:
        def preparar(c: Path) -> None:
            con = sqlite3.connect(c)
            con.execute("CREATE TABLE outra (x)")
            con.commit()
            con.close()
        self._correr_com_base(preparar)

    def test_colunas_diferentes(self) -> None:
        def preparar(c: Path) -> None:
            livro_comandos.abrir(c).close()
            con = sqlite3.connect(c)
            con.execute("ALTER TABLE efeitos ADD COLUMN payload TEXT")
            con.commit()
            con.close()
        self._correr_com_base(preparar)

    def test_versao_mais_nova(self) -> None:
        def preparar(c: Path) -> None:
            livro_comandos.abrir(c).close()
            con = sqlite3.connect(c)
            con.execute("UPDATE meta SET valor = '99' WHERE chave = 'esquema'")
            con.commit()
            con.close()
        self._correr_com_base(preparar)

    def test_mesmas_tabelas_e_colunas_sem_constraints_de_seguranca(self) -> None:
        for nome, (antigo, novo) in VARIANTES.items():
            with self.subTest(variante=nome):
                caminho = Path("estado/loja-x/comandos.db")
                caminho.unlink(missing_ok=True)
                self.canal.pedidos.clear()
                self._correr_com_base(
                    lambda c, a=antigo, n=novo: criar_base_variante(c, a, n))

    def test_tentativa_orfa_e_recusada_antes_de_qualquer_efeito(self) -> None:
        self._correr_com_base(criar_base_com_orfa)

    def test_objeto_a_mais_e_recusado(self) -> None:
        self._correr_com_base(criar_base_com_trigger)

    def test_ledger_existente_so_com_view_nao_chega_ao_executor(self) -> None:
        """M2-E fix pass 4 — um ficheiro que existe nunca é «base nova»."""
        self._correr_com_base(criar_base_so_com_view)

    def test_ledger_existente_com_zero_bytes_nao_chega_ao_executor(self) -> None:
        self._correr_com_base(criar_ficheiro_vazio)
        self.assertEqual(Path("estado/loja-x/comandos.db").stat().st_size, 0)

    def test_falha_de_escrita_a_meio_aborta_sem_post(self) -> None:
        executor = self.registar_executor()
        self.programar_entrega(entrega())
        with mock.patch.object(livro_comandos, "registar_desfecho",
                               side_effect=sqlite3.OperationalError("disco")):
            self.assertEqual(self.main(), 1)
        self.assertEqual(len(executor.chamadas), 1)
        self.assertEqual(self.canal.resultados(), [])  # sem prova, sem POST


class SchemaDoLedger(unittest.TestCase):
    """O pré-exame de uma comandos.db existente (M2-E fix pass 3): read-only,
    schema exato (PRIMARY KEY, FOREIGN KEY, CHECK, nenhum objeto a mais) e
    integridade referencial, antes de qualquer operação."""

    def setUp(self) -> None:
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.caminho = Path(pasta.name) / "estado" / "loja-x" / "comandos.db"
        self.caminho.parent.mkdir(parents=True)

    def recusada(self, texto: str) -> None:
        antes = impressao_do_ficheiro(self.caminho)
        with self.assertRaises(livro_comandos.ErroLivroComandos) as ctx:
            livro_comandos.abrir(self.caminho).close()
        self.assertIn(texto, str(ctx.exception))
        self.assertEqual(impressao_do_ficheiro(self.caminho), antes)
        # Nenhum ficheiro auxiliar deixado por uma tentativa de escrita.
        self.assertEqual(sorted(p.name for p in self.caminho.parent.iterdir()),
                         ["comandos.db"])

    def test_a_referencia_declara_as_constraints_de_que_o_codigo_depende(self) -> None:
        """A assinatura esperada não pode perder, ela própria, o que protege."""
        objetos, detalhe = livro_comandos._assinatura_esperada()
        por_tabela = {t: (info, idx, fks) for t, info, idx, fks in detalhe}
        pk = {t: sorted((c[5], c[1]) for c in info if c[5])
              for t, (info, _, _) in por_tabela.items()}
        self.assertEqual(pk["efeitos"], [(1, "command_id")])
        self.assertEqual(pk["tentativas"], [(1, "command_id"), (2, "claim_nonce")])
        (fk,) = por_tabela["tentativas"][2]
        self.assertEqual(fk[2:5], ("efeitos", "command_id", "command_id"))
        sql = {nome: texto for tipo, nome, _, texto in objetos if tipo == "table"}
        for check in ("(desfecho IS NULL) = (decidido_em IS NULL)",
                      "desfecho IS NOT NULL OR (resultado IS NULL AND erro IS NULL)",
                      "erro IS NULL OR desfecho = 'failed'",
                      "desfecho IN ('succeeded','failed')"):
            self.assertIn(check, sql["efeitos"])
        for check in ("estado IN ('recebida','confirmada','stale')",
                      "(estado = 'recebida') = (fechada_em IS NULL)"):
            self.assertIn(check, sql["tentativas"])

    def test_base_valida_com_dados_abre_normalmente(self) -> None:
        con = livro_comandos.abrir(self.caminho)
        livro_comandos.receber(
            con, command_id=CMD, claim_nonce=NONCE_1, tipo=TIPO_TESTE,
            impressao="i", numero=1, lease_expira_em=LEASE)
        livro_comandos.registar_desfecho(con, CMD, "succeeded")
        con.close()
        con = livro_comandos.abrir(self.caminho)
        try:
            efeito = livro_comandos.obter_efeito(con, CMD)
            assert efeito is not None
            self.assertEqual(efeito.desfecho, "succeeded")
            self.assertEqual(con.execute("PRAGMA foreign_keys").fetchone(), (1,))
            self.assertEqual(con.execute("PRAGMA synchronous").fetchone(), (2,))
        finally:
            con.close()

    def test_sem_primary_key_sem_foreign_key_ou_sem_check_e_recusada(self) -> None:
        for nome, (antigo, novo) in VARIANTES.items():
            with self.subTest(variante=nome):
                self.caminho.unlink(missing_ok=True)
                criar_base_variante(self.caminho, antigo, novo)
                self.recusada("schema exato")

    def test_trigger_a_mais_e_recusado(self) -> None:
        criar_base_com_trigger(self.caminho)
        self.recusada("schema exato")

    def test_tentativa_orfa_passa_no_quick_check_mas_e_recusada(self) -> None:
        criar_base_com_orfa(self.caminho)
        self.recusada("referências partidas")

    def test_schema_futuro_ou_desconhecido_continua_fail_closed(self) -> None:
        livro_comandos.abrir(self.caminho).close()
        con = sqlite3.connect(self.caminho)
        con.execute("UPDATE meta SET valor = '2' WHERE chave = 'esquema'")
        con.commit()
        con.close()
        self.recusada("versão 2")
        self.caminho.unlink()
        con = sqlite3.connect(self.caminho)
        con.execute("CREATE TABLE outra (x)")
        con.commit()
        con.close()
        self.recusada("estrutura que este código não conhece")

    # ── existência do ficheiro ≠ validade do schema (fix pass 4) ─────────

    def test_path_ausente_faz_o_bootstrap_do_schema_legitimo(self) -> None:
        self.assertFalse(self.caminho.exists())
        livro_comandos.abrir(self.caminho).close()
        self.assertEqual(sorted(p.name for p in self.caminho.parent.iterdir()),
                         ["comandos.db"])  # sem temp nem journal deixados
        ro = sqlite3.connect(f"file:{self.caminho.as_posix()}?mode=ro", uri=True)
        try:
            self.assertEqual(livro_comandos._assinatura(ro),
                             livro_comandos._assinatura_esperada())
            self.assertEqual(ro.execute(
                "SELECT valor FROM meta WHERE chave = 'esquema'").fetchone(),
                (str(livro_comandos.SCHEMA_VERSAO),))
        finally:
            ro.close()
        # E um ledger válido existente continua a abrir, sem ser reescrito.
        antes = impressao_do_ficheiro(self.caminho)
        livro_comandos.abrir(self.caminho).close()
        self.assertEqual(impressao_do_ficheiro(self.caminho), antes)

    def test_ficheiro_existente_com_zero_bytes_e_recusado(self) -> None:
        criar_ficheiro_vazio(self.caminho)
        self.recusada("não tem o schema do ledger")
        self.assertEqual(self.caminho.stat().st_size, 0)

    def test_base_existente_so_com_view_e_recusada_e_a_view_fica(self) -> None:
        criar_base_so_com_view(self.caminho)
        self.recusada("não tem o schema do ledger")
        con = sqlite3.connect(f"file:{self.caminho.as_posix()}?mode=ro", uri=True)
        try:
            self.assertEqual(con.execute(
                "SELECT type, name FROM sqlite_master").fetchall(),
                [("view", "intrusa")])
        finally:
            con.close()

    def test_base_existente_sem_tabelas_mas_nao_vazia_e_recusada(self) -> None:
        criar_base_sem_objetos_nao_vazia(self.caminho)
        self.recusada("não tem o schema do ledger")

    def test_path_existente_que_nao_e_ficheiro_e_recusado(self) -> None:
        self.caminho.mkdir()
        with self.assertRaises(livro_comandos.ErroLivroComandos):
            livro_comandos.abrir(self.caminho).close()
        self.assertTrue(self.caminho.is_dir())
        self.assertEqual(list(self.caminho.iterdir()), [])
        self.assertEqual(sidecars(self.caminho.parent), [])

    def test_ficheiro_que_aparece_durante_o_bootstrap_nao_e_substituido(self) -> None:
        """A corrida verificação→criação: o path estava ausente quando se
        olhou e existe quando se publica. O link falha, o intruso fica
        intacto, o temp é removido."""
        criar_base_so_com_view(self.caminho)
        antes = impressao_do_ficheiro(self.caminho)
        with mock.patch.object(livro_comandos.os.path, "lexists",
                               return_value=False):
            with self.assertRaises(livro_comandos.ErroLivroComandos) as ctx:
                livro_comandos.abrir(self.caminho).close()
        self.assertIn("não se substitui nem se adota", str(ctx.exception))
        self.assertEqual(impressao_do_ficheiro(self.caminho), antes)
        self.assertEqual(sidecars(self.caminho.parent), [])

    def test_crash_no_bootstrap_nao_deixa_ledger_parcial(self) -> None:
        """Um crash antes da publicação deixa o path AUSENTE — e por isso o
        run seguinte faz o bootstrap normalmente, em vez de ficar preso num
        ficheiro parcial que a regra nova recusaria para sempre."""
        with mock.patch.object(livro_comandos.os, "link",
                               side_effect=OSError("crash simulado")):
            with self.assertRaises(OSError):
                livro_comandos.abrir(self.caminho).close()
        self.assertFalse(self.caminho.exists())
        self.assertEqual(sidecars(self.caminho.parent), [])
        livro_comandos.abrir(self.caminho).close()
        self.assertTrue(self.caminho.is_file())

    def test_base_corrompida_continua_fail_closed(self) -> None:
        self.caminho.write_bytes(b"SQLite format 3\x00" + b"\xff" * 4096)
        self.recusada("não é um SQLite legível")


class Livro(unittest.TestCase):
    """O ledger isolado: schema, invariantes e ausência de segredos."""

    def setUp(self) -> None:
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.caminho = Path(pasta.name) / "estado" / "loja-x" / "comandos.db"
        self.caminho.parent.mkdir(parents=True)
        self.con = livro_comandos.abrir(self.caminho)
        self.addCleanup(self.con.close)

    def receber(self, nonce: str = NONCE_1, impressao: str = "i1",
                numero: int = 1, lease: str = LEASE):  # noqa: ANN201
        return livro_comandos.receber(
            self.con, command_id=CMD, claim_nonce=nonce, tipo=TIPO_TESTE,
            impressao=impressao, numero=numero, lease_expira_em=lease)

    def test_schema_separado_do_de_provisioning(self) -> None:
        tabelas = {l[0] for l in self.con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertEqual(tabelas, {"meta", "efeitos", "tentativas"})
        self.assertEqual(livro_comandos.caminho_da_loja(Path("estado/x")),
                         Path("estado/x/comandos.db"))
        self.assertEqual(self.con.execute("PRAGMA synchronous").fetchone(), (2,))

    def test_pasta_de_estado_em_falta_nao_se_inventa(self) -> None:
        with self.assertRaises(livro_comandos.ErroLivroComandos):
            livro_comandos.abrir(self.caminho.parent.parent / "outra" / "comandos.db")

    def test_nonce_novo_fecha_a_entrega_anterior_e_mantem_o_efeito(self) -> None:
        self.receber()
        livro_comandos.registar_desfecho(self.con, CMD, "succeeded", '{"a":1}')
        efeito, t2 = self.receber(NONCE_2, numero=2, lease=LEASE_2)
        self.assertEqual(efeito.desfecho, "succeeded")
        self.assertEqual(t2.estado, "recebida")
        t1 = livro_comandos.obter_tentativa(self.con, CMD, NONCE_1)
        assert t1 is not None
        self.assertEqual(t1.estado, "stale")
        self.assertEqual([t.claim_nonce for _, t in
                          livro_comandos.por_confirmar(self.con, 5)], [NONCE_2])

    def test_um_desfecho_decidido_nao_se_reescreve(self) -> None:
        self.receber()
        livro_comandos.registar_desfecho(self.con, CMD, "succeeded")
        with self.assertRaises(livro_comandos.ErroLivroComandos):
            livro_comandos.registar_desfecho(self.con, CMD, "failed", None, "outra coisa")
        efeito = livro_comandos.obter_efeito(self.con, CMD)
        assert efeito is not None
        self.assertEqual(efeito.desfecho, "succeeded")

    def test_invariantes_da_maquina_de_estados(self) -> None:
        _, t = self.receber()
        with self.assertRaises(livro_comandos.ErroLivroComandos):
            livro_comandos.confirmar(self.con, t)  # sem prova não há ack
        with self.assertRaises(livro_comandos.ErroLivroComandos):
            livro_comandos.registar_desfecho(self.con, CMD, "succeeded", None, "erro")
        with self.assertRaises(livro_comandos.ErroLivroComandos):
            livro_comandos.registar_desfecho(self.con, CMD, "talvez")
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("UPDATE efeitos SET desfecho = 'succeeded' "
                             "WHERE command_id = ?", (CMD,))  # sem decidido_em
        livro_comandos.marcar_stale(self.con, t)
        livro_comandos.marcar_stale(self.con, t)  # converge, sem erro
        fechada = livro_comandos.obter_tentativa(self.con, CMD, NONCE_1)
        assert fechada is not None
        self.assertEqual(fechada.estado, "stale")
        self.assertIsNotNone(fechada.fechada_em)

    def test_identidade_divergente(self) -> None:
        self.receber()
        with self.assertRaises(livro_comandos.IdentidadeDivergente):
            self.receber(NONCE_2, impressao="i2")
        with self.assertRaises(livro_comandos.IdentidadeDivergente):
            self.receber(numero=2)
        # O rollback não deixou metade: nem a entrega nova, nem stale na antiga.
        self.assertIsNone(livro_comandos.obter_tentativa(self.con, CMD, NONCE_2))
        t1 = livro_comandos.obter_tentativa(self.con, CMD, NONCE_1)
        assert t1 is not None
        self.assertEqual(t1.estado, "recebida")

    def test_reabrir_uma_base_existente_nao_a_altera(self) -> None:
        self.receber()
        self.con.close()
        antes = self.caminho.read_bytes()
        con = livro_comandos.abrir(self.caminho)
        con.close()
        self.assertEqual(self.caminho.read_bytes(), antes)
        self.con = livro_comandos.abrir(self.caminho)
        self.addCleanup(self.con.close)


class LivroCaminhoComCaracteresDeUri(unittest.TestCase):
    """Uma pasta como `loja #1`: num URI, o `#` e o `?` fecham o caminho e o
    `%` abre uma sequência de escape.

    O pré-exame read-only de uma base que já existe monta um URI com o
    caminho. Sem o caminho escrito (percent-encoding), o SQLite abria outro
    ficheiro, que com `mode=ro` não existe e o ledger era dado por ilegível.
    O `?` não é um nome de pasta válido no Windows, por isso só entra nos
    sistemas onde o é.
    """

    NOMES = ("loja #1", "loja 100%41") + (("loja ?1",) if os.name != "nt" else ())

    def setUp(self) -> None:
        pasta = TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.raiz = Path(pasta.name) / "estado"

    def caminho(self, nome: str) -> Path:
        caminho = self.raiz / nome / "comandos.db"
        caminho.parent.mkdir(parents=True)
        return caminho

    def test_reabrir_uma_base_que_existe_le_o_pre_exame_certo(self) -> None:
        for nome in self.NOMES:
            with self.subTest(pasta=nome):
                caminho = self.caminho(nome)
                con = livro_comandos.abrir(caminho)
                livro_comandos.receber(
                    con, command_id=CMD, claim_nonce=NONCE_1, tipo=TIPO_TESTE,
                    impressao="i1", numero=1, lease_expira_em=LEASE)
                con.close()

                # Existe: passa pelo pré-exame read-only em vez de criar.
                con = livro_comandos.abrir(caminho)
                self.addCleanup(con.close)
                self.assertIsNotNone(livro_comandos.obter_efeito(con, CMD))
                self.assertIsNotNone(
                    livro_comandos.obter_tentativa(con, CMD, NONCE_1))

    def test_recusa_continua_a_ver_a_base_certa(self) -> None:
        """A versão mais nova só se recusa se o pré-exame ler *esta* base."""
        for nome in self.NOMES:
            with self.subTest(pasta=nome):
                caminho = self.caminho(nome)
                livro_comandos.abrir(caminho).close()
                con = sqlite3.connect(caminho)
                con.execute("UPDATE meta SET valor = '99' WHERE chave = 'esquema'")
                con.commit()
                con.close()
                antes = caminho.read_bytes()

                with self.assertRaises(livro_comandos.ErroLivroComandos):
                    livro_comandos.abrir(caminho)
                self.assertEqual(caminho.read_bytes(), antes)

    def test_pasta_em_falta_continua_a_dar_erro(self) -> None:
        for nome in self.NOMES:
            with self.subTest(pasta=nome):
                with self.assertRaises(livro_comandos.ErroLivroComandos):
                    livro_comandos.abrir(self.raiz / nome / "comandos.db")


# ─────────────────────────────────────────────────────────────────────────────
# E — concorrência
# ─────────────────────────────────────────────────────────────────────────────


class Concorrencia(BaseLoja):

    def test_lock_ocupado_sai_sem_pedidos(self) -> None:
        lock = sincronizar._adquirir_lock(Path("estado/loja-x") / sincronizar.NOME_LOCK)
        assert lock is not None
        try:
            self.assertEqual(self.main(), 0)
        finally:
            lock.close()
        self.assertIn("sincronizar.ocupado", self.eventos())
        self.fabrica.assert_not_called()
        self.assertEqual(self.canal.pedidos, [])


_FILHO = r'''
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, os.environ["REPO"])
import httpx
import sincronizar

ENTREGA = json.loads(os.environ["ENTREGA"])

class Canal:
    def post(self, caminho, corpo):
        if caminho == "/v1/estado":
            return httpx.Response(200, json={"projecao": "atualizada"})
        with open("posts.log", "a") as f:
            f.write(caminho + "\n")
        return httpx.Response(200, json={"ok": True})
    def get(self, caminho):
        return httpx.Response(200, json={"comandos": [ENTREGA]})
    def fechar(self):
        pass

def executor(payload):
    with open("efeitos.log", "a") as f:
        f.write(str(os.getpid()) + "\n")
    Path("dentro.flag").write_text("1")
    time.sleep(float(os.environ["DORMIR"]))
    return {"ok": True}

sincronizar._abrir_canal = lambda cfg: Canal()
sincronizar.documento_de_estado = lambda cfg: {"contrato": "situacao/1", "loja": cfg.slug}
sincronizar.EXECUTORES["teste_convergente"] = executor
sys.exit(sincronizar.main([]))
'''


class DoisProcessos(unittest.TestCase):
    """Duas instâncias REAIS (dois processos) do sincronizador da mesma
    loja: no máximo uma chega ao efeito. O lock é do kernel, não do systemd."""

    def _filho(self, pasta: str, dormir: float,
               a_entregar: dict | None = None) -> subprocess.Popen:
        env = {**os.environ, "REPO": str(REPO), "DORMIR": str(dormir),
               "LOJA_DIR": "lojas/loja-x", "ENV_FILE": "env/loja-x.env",
               "ENTREGA": json.dumps(a_entregar or entrega()),
               "PYTHONIOENCODING": "utf-8"}
        env.pop("HOST_TOKEN", None)
        return subprocess.Popen([sys.executable, "-c", _FILHO], cwd=pasta,
                                env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True,
                                encoding="utf-8")

    def test_no_maximo_uma_instancia_executa_o_efeito(self) -> None:
        with TemporaryDirectory() as pasta:
            preparar_loja(Path(pasta))
            primeiro = self._filho(pasta, dormir=3.0)
            try:
                limite = time.monotonic() + 60
                while not (Path(pasta) / "dentro.flag").exists():
                    if primeiro.poll() is not None or time.monotonic() > limite:
                        self.fail("o primeiro sincronizador não chegou ao efeito: "
                                  + primeiro.communicate()[1][-2000:])
                    time.sleep(0.05)
                # O primeiro está DENTRO do efeito, com o lock: o segundo sai.
                segundo = self._filho(pasta, dormir=0.0)
                saida2, erro2 = segundo.communicate(timeout=60)
                self.assertEqual(segundo.returncode, 0, erro2[-2000:])
                self.assertIn("sincronizar.ocupado", saida2)
            finally:
                saida1, erro1 = primeiro.communicate(timeout=60)
            self.assertEqual(primeiro.returncode, 0, erro1[-2000:])
            # Um terceiro, já sem concorrência, recebe uma entrega NOVA do
            # mesmo comando (lease perdida, nonce novo): o efeito está provado
            # e não se repete — só o desfecho é reenviado.
            terceiro = self._filho(pasta, dormir=0.0, a_entregar=entrega(
                nonce=NONCE_2, numero=2, lease=LEASE_2))
            saida3, erro3 = terceiro.communicate(timeout=60)
            self.assertEqual(terceiro.returncode, 0, erro3[-2000:])
            self.assertIn("sincronizar.ja_provado", saida3)
            efeitos = (Path(pasta) / "efeitos.log").read_text().splitlines()
            self.assertEqual(len(efeitos), 1)
            posts = (Path(pasta) / "posts.log").read_text().splitlines()
            self.assertEqual(len(posts), 2)  # a entrega do 1.º e a reentrega do 3.º


# ─────────────────────────────────────────────────────────────────────────────
# F — segurança
# ─────────────────────────────────────────────────────────────────────────────


class Seguranca(BaseLoja):

    def test_tokens_nonce_e_payload_nunca_em_logs_nem_no_ledger(self) -> None:
        executor = self.registar_executor()
        executor.falhas.append(sincronizar.FalhaTransitoria(
            f"falhou com {AGENT_TOKEN_FALSO}"))
        self.programar_entrega(entrega())
        self.canal.programar("POST", "/v1/estado", agente_http.ErroTransporte(
            f"rede {AGENT_TOKEN_FALSO}"))
        self.main()
        self.programar_entrega(entrega())
        self.canal.programar("POST", CAMINHO_RESULTADO, agente_http.ErroTransporte(
            f"Authorization: Bearer {AGENT_TOKEN_FALSO}"))
        self.main()
        self.programar_entrega(entrega())
        self.canal.programar("GET", "/v1/comandos", httpx.Response(401))
        self.main()
        logs = self.texto_de_logs()
        for segredo in (AGENT_TOKEN_FALSO, HOST_TOKEN_FALSO, NONCE_1,
                        MARCA_PAYLOAD, f"Bearer {AGENT_TOKEN_FALSO[:8]}"):
            with self.subTest(segredo=segredo[:10]):
                self.assertNotIn(segredo, logs)
        dump = self.dump_do_ledger()
        self.assertTrue(dump)
        for segredo in (AGENT_TOKEN_FALSO, HOST_TOKEN_FALSO, MARCA_PAYLOAD):
            self.assertNotIn(segredo, dump)
        self.assertIn(CMD, logs)  # o command_id serve para correlação

    def test_host_token_nunca_entra_no_processo_da_loja(self) -> None:
        """Mesmo com um env do host no disco ao lado, o sincronizador não o
        lê: nem a chave nem o valor chegam ao ambiente do processo."""
        Path("env/.host.env").write_text(
            f"HOST_TOKEN={HOST_TOKEN_FALSO}\nAGENTE_URL={URL}\n", encoding="utf-8")
        self.assertEqual(self.main(), 0)
        self.assertNotIn("HOST_TOKEN", os.environ)
        self.assertNotIn(HOST_TOKEN_FALSO, " ".join(os.environ.values()))
        fonte = (REPO / "sincronizar.py").read_text(encoding="utf-8")
        self.assertNotIn(".host.env", fonte)

    def test_nao_existe_segunda_copia_do_cliente_http(self) -> None:
        """O sincronizador fala com o plano de agente só pelo canal
        partilhado: nenhum httpx direto, nenhuma cópia das regras."""
        for nome in ("sincronizar.py", "nucleo/livro_comandos.py", "provisionador.py"):
            with self.subTest(ficheiro=nome):
                fonte = (REPO / nome).read_text(encoding="utf-8")
                self.assertNotIn("httpx.Client(", fonte)
                self.assertNotIn("_com_retentativa", fonte)
                self.assertNotIn("urlparse", fonte)
                self.assertNotIn("verify=False", fonte)
        agentes_do_host = ("sincronizar.py", "provisionador.py",
                           "nucleo/livro_comandos.py", "nucleo/agente_http.py")
        clientes = [nome for nome in agentes_do_host
                    if "httpx.Client(" in (REPO / nome).read_text(encoding="utf-8")]
        self.assertEqual(clientes, ["nucleo/agente_http.py"])
        self.assertIs(sincronizar.classificar, agente_http.classificar)
        self.assertIs(sincronizar.redigir, agente_http.redigir)



# ─────────────────────────────────────────────────────────────────────────────
# G — wiring: systemd e deploy
# ─────────────────────────────────────────────────────────────────────────────


def _diretivas(caminho: Path) -> list[tuple[str, str]]:
    """(chave, valor) de cada linha não-comentário de uma unit do systemd."""
    pares = []
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith(("#", ";", "[")) or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        pares.append((chave.strip(), valor.strip()))
    return pares


class Wiring(unittest.TestCase):
    """A unit corre o runner real, com o env SÓ da loja; o timer que o
    provisionador ativa dispara essa unit; o deploy leva o que o runner
    importa. Asserções estáticas: nenhum teste toca em systemd."""

    SERVICO = REPO / "deploy" / "sincronizar@.service"
    TIMER = REPO / "deploy" / "sincronizar@.timer"
    GUIAO = REPO / "deploy" / "enviar.sh"

    def test_a_unit_corre_o_sincronizar_real_como_oneshot(self) -> None:
        d = _diretivas(self.SERVICO)
        valores = dict(d)
        self.assertEqual(valores["ExecStart"],
                         "/opt/assistente/.venv/bin/python /opt/assistente/sincronizar.py")
        self.assertEqual(valores["Type"], "oneshot")
        self.assertEqual(valores["WorkingDirectory"], "/opt/assistente")
        self.assertEqual((valores["User"], valores["Group"]),
                         ("assistente", "assistente"))
        # O sincronizador não precisa de sudo: o hardening fica inteiro.
        self.assertEqual(valores["NoNewPrivileges"], "true")
        self.assertEqual(valores["RestrictSUIDSGID"], "true")
        # Um só mecanismo: sem [Install], é o timer que o dispara.
        seccoes = [l.strip() for l in self.SERVICO.read_text(
            encoding="utf-8").splitlines() if l.strip().startswith("[")]
        self.assertEqual(seccoes, ["[Unit]", "[Service]"])
        self.assertTrue((REPO / valores["ExecStart"].split()[-1]
                         .removeprefix("/opt/assistente/")).is_file())

    def test_o_env_da_unit_e_so_o_da_loja(self) -> None:
        d = _diretivas(self.SERVICO)
        ambiente = [v for k, v in d if k == "Environment"]
        self.assertEqual(ambiente, ["LOJA_DIR=lojas/%i",
                                    "ENV_FILE=/opt/assistente/env/%i.env"])
        self.assertNotIn("EnvironmentFile", dict(d))
        fonte = "\n".join(f"{k}={v}" for k, v in d)
        self.assertNotIn("HOST_TOKEN", fonte)
        self.assertNotIn(".host.env", fonte)

    def test_o_env_da_unit_e_o_que_o_provisionador_escreve(self) -> None:
        """O ENV_FILE da unit é exatamente o env/<slug>.env da captura, e o
        sincronizador aceita-o (o nome do ficheiro é o slug da LOJA_DIR)."""
        import provisionador
        self.assertEqual(provisionador.ENV_DIR, Path("env"))
        valores = dict(_diretivas(self.SERVICO))
        self.assertEqual(valores["ExecStart"].split()[-1].rsplit("/", 1)[0],
                         valores["WorkingDirectory"])
        with mock.patch.dict(os.environ, {"LOJA_DIR": "lojas/loja-x",
                                          "ENV_FILE": "/opt/assistente/env/loja-x.env"}):
            os.environ.pop("HOST_TOKEN", None)
            # Sem o disco do host, a validação pára no ficheiro em falta —
            # nunca no nome: o par (LOJA_DIR, ENV_FILE) da unit é aceite.
            with TemporaryDirectory() as d:
                anterior = os.getcwd()
                os.chdir(d)
                try:
                    Path("lojas/loja-x").mkdir(parents=True)
                    _, causa = sincronizar.carregar_config_loja()
                finally:
                    os.chdir(anterior)
        self.assertEqual(causa, "ENV_FILE em falta no disco")

    def test_o_timer_dispara_esta_unit_e_e_o_que_o_helper_ativa(self) -> None:
        valores = dict(_diretivas(self.TIMER))
        self.assertEqual(valores["Unit"], "sincronizar@%i.service")
        self.assertEqual(valores["OnUnitActiveSec"], "2min")
        helper = (REPO / "deploy" / "ativar-sincronizar.sh").read_text(
            encoding="utf-8")
        self.assertIn('/bin/systemctl enable --now "sincronizar@${1}.timer"', helper)

    def _allowlist(self) -> list[str]:
        guiao = self.GUIAO.read_text(encoding="utf-8")
        bloco = guiao.partition("COMUNS=(")[2].partition(")")[0]
        return [l.strip() for l in bloco.splitlines() if l.strip()]

    def test_a_allowlist_do_deploy_leva_o_runner_e_os_modulos_novos(self) -> None:
        nomes = self._allowlist()
        self.assertIn("sincronizar.py", nomes)
        self.assertIn("nucleo", nomes)   # agente_http.py e livro_comandos.py
        self.assertIn("situacao.py", nomes)  # o documento situacao/1
        self.assertIn("deploy", nomes)   # a unit e o timer
        # Explícita, nunca genérica: nada de globs nem da raiz inteira.
        for nome in nomes:
            with self.subTest(nome=nome):
                self.assertNotIn("*", nome)
                self.assertNotIn(nome, (".", "./", "/"))

    def test_o_arquivo_real_leva_o_runtime_do_sincronizador(self) -> None:
        try:
            r = subprocess.run(["git", "archive", "HEAD", "--", *self._allowlist()],
                               capture_output=True, cwd=REPO, timeout=60)
        except (OSError, subprocess.SubprocessError) as exc:
            raise unittest.SkipTest(f"git indisponível: {exc}") from exc
        if r.returncode != 0:
            raise unittest.SkipTest(f"git archive devolveu {r.returncode}")
        import io
        import tarfile
        with tarfile.open(fileobj=io.BytesIO(r.stdout)) as tar:
            nomes = set(tar.getnames())
        for ficheiro in ("sincronizar.py", "situacao.py",
                         "nucleo/agente_http.py", "nucleo/livro_comandos.py",
                         "nucleo/ficheiros.py", "deploy/sincronizar@.service",
                         "deploy/sincronizar@.timer"):
            with self.subTest(ficheiro=ficheiro):
                self.assertIn(ficheiro, nomes)
        self.assertNotIn("test_sincronizar.py", nomes)


if __name__ == "__main__":
    unittest.main()


# ─────────────────────────────────────────────────────────────────────────────
# H — os executores reais: pausar / retomar (M2-F)
# ─────────────────────────────────────────────────────────────────────────────


def _arvore(raiz: Path, fora: set[str]) -> dict[str, bytes]:
    """Os bytes de cada ficheiro da árvore, menos os que a invocação pode
    legitimamente escrever (ledger, lock, marca de pausa)."""
    return {str(p.relative_to(raiz)): p.read_bytes()
            for p in sorted(raiz.rglob("*"))
            if p.is_file() and p.name not in fora}


class PausarRetomar(BaseLoja):
    """Os executores reais, pela invocação inteira (main): entrega → efeito
    no disco → desfecho persistido → POST → novo relato de estado."""

    MARCA = Path("estado/loja-x/pausada")
    DO_CANAL = {"comandos.db", "comandos.db-wal", "comandos.db-shm",
                "comandos.db-journal", "sincronizar.lock", "pausada"}

    def setUp(self) -> None:
        super().setUp()
        sincronizar.EXECUTORES.update(pausar=sincronizar.executar_pausar,
                                      retomar=sincronizar.executar_retomar)

    def pedir(self, tipo: str, command_id: str = CMD, payload: object = None,
              **kw: object) -> int:
        self.programar_entrega(entrega(command_id, tipo=tipo,
                                       payload={} if payload is None else payload,
                                       **kw))
        return self.main()

    def relatos(self) -> list[bool | None]:
        return [c.get("pausada") for c in self.canal.de("POST", "/v1/estado")]

    def test_pausar_escreve_a_marca_reporta_o_resultado_e_o_estado_real(self) -> None:
        self.assertEqual(self.pedir("pausar"), 0)
        self.assertTrue(self.MARCA.is_file())
        self.assertEqual(self.canal.resultados(), [{
            "claim_nonce": NONCE_1, "estado": "succeeded",
            "resultado": {"pausada": True}}])
        # O estado antes do comando e o estado real DEPOIS do efeito, na
        # mesma invocação: o dashboard confirma sem esperar pelo timer.
        self.assertEqual(self.relatos(), [False, True])
        metodos = [(m, p) for m, p, _ in self.canal.pedidos]
        self.assertEqual(metodos, [("POST", "/v1/estado"), ("GET", "/v1/comandos"),
                                   ("POST", CAMINHO_RESULTADO), ("POST", "/v1/estado")])

    def test_pausar_nao_toca_em_configuracao_nem_desprovisiona(self) -> None:
        from nucleo import registo
        registo.abrir_db(Path("estado/loja-x/assistente.db")).close()
        antes = _arvore(Path("."), self.DO_CANAL)
        self.assertEqual(self.pedir("pausar"), 0)
        self.assertEqual(self.pedir("retomar", "cmd-2"), 0)
        self.assertEqual(_arvore(Path("."), self.DO_CANAL), antes)

    def test_retomar_apaga_a_marca_e_a_loja_volta_ao_estado_anterior(self) -> None:
        self.assertEqual(self.pedir("pausar"), 0)
        self.canal.pedidos.clear()
        self.assertEqual(self.pedir("retomar", "cmd-2"), 0)
        self.assertFalse(self.MARCA.exists())
        self.assertEqual(self.canal.resultados()[-1]["resultado"], {"pausada": False})
        self.assertEqual(self.relatos(), [True, False])

    def test_convergentes_repetir_nao_muda_nada(self) -> None:
        for command_id in ("cmd-1", "cmd-2"):
            self.assertEqual(self.pedir("pausar", command_id), 0)
            self.assertTrue(self.MARCA.is_file())
        for command_id in ("cmd-3", "cmd-4"):
            self.assertEqual(self.pedir("retomar", command_id), 0)
            self.assertFalse(self.MARCA.exists())
        self.assertEqual([r["estado"] for r in self.canal.resultados()],
                         ["succeeded"] * 4)

    def test_um_efeito_provado_nao_se_repete_com_nonce_novo(self) -> None:
        """pausar provado; o POST do resultado perdeu-se; o sweep deu uma
        tentativa nova (nonce novo). A reentrega NÃO reexecuta: responde
        com o desfecho persistido."""
        self.canal.programar("POST", CAMINHO_RESULTADO,
                             agente_http.ErroTransporte("perdido"))
        self.assertEqual(self.pedir("pausar"), 1)
        self.assertTrue(self.MARCA.is_file())
        self.MARCA.unlink()  # prova: se reexecutasse, a marca voltava
        self.canal.pedidos.clear()
        self.assertEqual(self.pedir("pausar", nonce=NONCE_2, numero=2, lease=LEASE_2), 0)
        self.assertFalse(self.MARCA.exists())
        self.assertIn("sincronizar.ja_provado", self.eventos())
        self.assertEqual(self.canal.resultados()[-1], {
            "claim_nonce": NONCE_2, "estado": "succeeded",
            "resultado": {"pausada": True}})

    def test_payload_nao_vazio_fecha_failed_sem_efeito(self) -> None:
        self.assertEqual(self.pedir("pausar", payload={"ate": "amanha"}), 0)
        self.assertFalse(self.MARCA.exists())
        self.assertEqual(self.canal.resultados(), [{
            "claim_nonce": NONCE_1, "estado": "failed",
            "erro": sincronizar.ERRO_PAYLOAD}])
        # Sem efeito, sem segundo relato.
        self.assertEqual(len(self.relatos()), 1)

    def test_marca_que_nao_e_ficheiro_retomar_falha_deterministico(self) -> None:
        self.MARCA.mkdir()
        self.assertEqual(self.pedir("retomar"), 0)
        self.assertTrue(self.MARCA.is_dir())
        (resultado,) = self.canal.resultados()
        self.assertEqual(resultado["estado"], "failed")
        self.assertEqual(resultado["erro"], "a marca de pausa não é um ficheiro")

    def test_marca_que_e_symlink_retomar_falha_deterministico_sem_apagar(self) -> None:
        alvo = self.MARCA.with_name("alvo.txt")
        alvo.write_bytes(b"nao mexer")
        self.MARCA.symlink_to(alvo.name)
        self.assertEqual(self.pedir("retomar"), 0)
        self.assertTrue(self.MARCA.is_symlink())
        self.assertEqual(alvo.read_bytes(), b"nao mexer")
        (resultado,) = self.canal.resultados()
        self.assertEqual(resultado["estado"], "failed")
        self.assertEqual(resultado["erro"], "a marca de pausa não é um ficheiro")

    def test_falha_de_disco_e_transitoria_sem_post_e_sem_desfecho(self) -> None:
        with mock.patch("nucleo.pausa.escrever_atomico",
                        side_effect=PermissionError("sem escrita")):
            self.assertEqual(self.pedir("pausar"), 1)
        self.assertFalse(self.MARCA.exists())
        self.assertEqual(self.canal.resultados(), [])
        self.assertIn("sincronizar.falha_transitoria", self.eventos())
        self.assertIsNone(livro_comandos.obter_efeito(self.ledger(), CMD).desfecho)
        # A lease viva reentrega a mesma tentativa: agora o disco responde.
        self.assertEqual(self.pedir("pausar"), 0)
        self.assertTrue(self.MARCA.is_file())

    def test_o_documento_situacao_1_real_leva_pausada(self) -> None:
        """Sem dublê do documento: o situacao.py real lê a marca."""
        self.MARCA.write_bytes(b"pausada\n")
        self.assertEqual(self.main(), 0)
        (corpo,) = self.canal.de("POST", "/v1/estado")
        self.assertIs(corpo["pausada"], True)
        self.assertLessEqual(set(corpo), _chaves_topo_do_contrato())
