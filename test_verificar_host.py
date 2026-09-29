"""Testes do preflight read-only do host (deploy/verificar_host.py, M2-D).

    python -m unittest test_verificar_host -v

Correm no Windows e no Linux: os donos e os modos POSIX são injetados por um
lstat falso sobre ficheiros reais num diretório temporário, e os comandos
do systemd por um runner falso — que também prova que só passam comandos da
allowlist. Nada aqui toca no sistema nem na rede.

As bases e o ledger da árvore falsa nascem pelos módulos donos
(nucleo/registo.py, descoberta/registo.py, nucleo/livro.py) — o gate
SqlNumSitioSo do test_assistente.py vale também aqui, e o preflight nem
sequer as abre.

A paridade das regras de forma (token, URL, slug) é contra o código real
(provisionador.py, nucleo/config.py): se uma delas mudar, isto falha em vez
de o preflight passar a aprovar outra coisa. O contrato do env NÃO é
duplicado: o preflight lê-o do provisionador.py por ast, e aqui prova-se
que o que lê é o que o módulo tem.
"""

from __future__ import annotations

import ast
import importlib.util
import io
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from typing import Optional
from unittest.mock import patch

import provisionador
from descoberta import registo as descoberta_registo
from nucleo import config, livro
from nucleo import registo as nucleo_registo

RAIZ_REPO = Path(__file__).resolve().parent


def _carregar_vh():
    spec = importlib.util.spec_from_file_location(
        "verificar_host", RAIZ_REPO / "deploy" / "verificar_host.py")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["verificar_host"] = modulo  # os dataclasses resolvem-se por aqui
    spec.loader.exec_module(modulo)
    return modulo


vh = _carregar_vh()

UID = 1001
SLUG = "m2d-ensaio"
URL = "https://agente.exemplo.pt"
# O contrato pós-M2-E (o do código integrado) e o histórico do M2-C, que fica
# como fixture: o preflight tem de ler qualquer um deles tal como está.
CINCO = ("LOJA_DIR", "REGIME", "DRY_RUN", "AGENT_TOKEN", "AGENTE_URL")
QUATRO = CINCO[:4]


def _token() -> str:
    t = secrets.token_urlsafe(32)
    assert len(t) == 43
    return t


def _com_contrato(fonte: str, contrato: tuple) -> str:
    """O provisionador.py real com a atribuição de CHAVES_ENV trocada por
    `contrato`. A atribuição é localizada por ast (linhas do nó), não pelo
    texto do literal — sobrevive a mudanças de formatação ou de chaves."""
    alvos = [no for no in ast.parse(fonte).body
             if isinstance(no, ast.Assign)
             and any(isinstance(t, ast.Name) and t.id == "CHAVES_ENV" for t in no.targets)]
    assert len(alvos) == 1, "provisionador.py sem uma atribuição única de CHAVES_ENV"
    linhas = fonte.splitlines(keepends=True)
    no = alvos[0]
    linhas[no.lineno - 1:no.end_lineno] = [f"CHAVES_ENV = {contrato!r}\n"]
    nova = "".join(linhas)
    assert _chaves_de(nova) == contrato
    return nova


def _chaves_de(fonte: str) -> tuple:
    """CHAVES_ENV de uma fonte, avaliado aqui de forma independente do vh."""
    for no in ast.parse(fonte).body:
        if isinstance(no, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "CHAVES_ENV" for t in no.targets):
            return ast.literal_eval(no.value)
    raise AssertionError("CHAVES_ENV não encontrado")


class Arvore:
    """Uma árvore /opt/assistente falsa, num temp, já provisionada."""

    def __init__(self, contrato: tuple | None = None) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.raiz = self.base / "opt" / "assistente"
        self.unidades = self.base / "etc" / "systemd" / "system"
        self.host_token, self.agent_token = _token(), _token()
        self.journal = "2026-09-28T10:00:00 | provisionador.concluida | loja=m2d-ensaio\n"
        self.enabled = {"provisionador.timer", f"sincronizar@{SLUG}.timer"}
        self.modos: dict = {}
        self.comandos: list = []
        self._montar(contrato)

    def fechar(self) -> None:
        self._tmp.cleanup()

    def _montar(self, contrato: tuple | None) -> None:
        r = self.raiz
        (r / "nucleo").mkdir(parents=True)
        shutil.copy(RAIZ_REPO / "nucleo" / "livro.py", r / "nucleo" / "livro.py")
        shutil.copy(RAIZ_REPO / "nucleo" / "config.py", r / "nucleo" / "config.py")
        fonte = (RAIZ_REPO / "provisionador.py").read_text(encoding="utf-8")
        if contrato is not None:
            fonte = _com_contrato(fonte, contrato)
        (r / "provisionador.py").write_text(fonte, encoding="utf-8")
        self.contrato = contrato or provisionador.CHAVES_ENV
        (r / "deploy").mkdir()
        (r / "env").mkdir()
        (r / "env" / ".host.env").write_text(
            f"HOST_TOKEN={self.host_token}\nAGENTE_URL={URL}\n", encoding="utf-8")
        self.escrever_env_loja()
        estado = r / "estado" / SLUG
        estado.mkdir(parents=True)
        (estado / "loja.txt").write_bytes(f"lojas/{SLUG}\n".encode())
        for con in (nucleo_registo.abrir_db(estado / "assistente.db"),
                    descoberta_registo.abrir_db(estado / "descoberta.db")):
            con.close()
        (r / "lojas" / SLUG).mkdir(parents=True)
        (r / "lojas" / SLUG / "loja.toml").write_text("[loja]\n", encoding="utf-8")
        self.ledger()
        self.unidades.mkdir(parents=True)
        shutil.copy(RAIZ_REPO / "deploy" / "sincronizar@.service",
                    self.unidades / "sincronizar@.service")

    def escrever_env_loja(self, extra: str = "", sem: str = "", url: str = URL) -> None:
        valores = {"LOJA_DIR": f"lojas/{SLUG}", "REGIME": "ensaio", "DRY_RUN": "true",
                   "AGENT_TOKEN": self.agent_token, "AGENTE_URL": url}
        linhas = [f"{k}={valores[k]}" for k in self.contrato if k != sem]
        texto = "\n".join(linhas) + "\n# comentário do operador\n" + extra
        (self.raiz / "env" / f"{SLUG}.env").write_text(texto, encoding="utf-8")

    def ledger(self) -> None:
        caminho = self.raiz / "estado" / ".host" / "provisionador.db"
        if caminho.exists():
            caminho.unlink()
        con = livro.abrir(caminho)
        try:
            job, nonce = "0f0f0f0f-0000-4000-8000-000000000001", \
                "1e1e1e1e-0000-4000-8000-000000000002"
            t = livro.registar_tentativa(con, job, nonce, SLUG, "2026-09-28T11:00:00+00:00")
            livro.marcar_passo_ack(con, t, livro.PASSO_PAYLOAD_VALIDADO)
            for nome in provisionador.PASSOS[1:]:
                livro.marcar_passo_feito(con, t, nome)
                livro.marcar_passo_ack(con, t, nome)
            livro.persistir_resultado(con, t, "succeeded")
            livro.marcar_ack(con, livro.obter(con, job, nonce))
        finally:
            con.close()

    # O lstat falso: o TIPO vem do ficheiro real, dono e modo da tabela.
    def lstat(self, caminho):  # noqa: ANN001, ANN201
        real = os.lstat(caminho)
        tipo = stat.S_IFMT(real.st_mode)
        omissao = (0o700 if stat.S_ISDIR(real.st_mode) else 0o600, UID)
        perms, uid = self.modos.get(Path(caminho), omissao)
        return SimpleNamespace(st_mode=tipo | perms, st_uid=uid)

    def correr(self, argv: list) -> tuple:
        self.comandos.append(argv)
        if argv[0] == "journalctl":
            return 0, self.journal
        if argv[:2] == ["systemctl", "is-enabled"]:
            return 0, "enabled\n" if argv[2] in self.enabled else "disabled\n"
        if argv[:2] == ["systemctl", "is-active"]:
            return 0, "active\n"
        if argv[:2] == ["systemctl", "--failed"]:
            return 0, ""
        if argv[:2] == ["systemctl", "show"] and argv[2] == "provisionador.service":
            return 0, "Result=success\nExecMainStatus=0\n"
        if argv[:2] == ["systemctl", "show"]:
            return 0, "ConditionResult=no\nResult=success\n"
        raise AssertionError(f"comando inesperado: {argv}")

    def ambiente(self):  # noqa: ANN201
        return vh.Ambiente(raiz=self.raiz, unidades=self.unidades, correr=self.correr,
                           lstat=self.lstat,
                           uid_de=lambda n: UID if n == "assistente" else None,
                           euid=1000)

    def pos(self, *extra: str) -> tuple:
        saida = io.StringIO()
        with redirect_stdout(saida):
            rc = vh.main(["pos", "--loja", SLUG, *extra], amb=self.ambiente())
        return rc, saida.getvalue()


class Paridade(unittest.TestCase):
    """As regras duplicadas têm de ser as do código real."""

    def test_forma_do_token(self):
        self.assertEqual(vh._TOKEN_FORMA.pattern, provisionador._TOKEN_FORMA.pattern)
        self.assertEqual(vh.TOKEN_CHARS, provisionador.TOKEN_CHARS)

    def test_url(self):
        casos = [URL, URL + "/", "https://a.b:8443", "http://a.b", "https://u:p@a.b",
                 "https://a.b/x", "https://a.b?q=1", "https://a.b#f", "https://a.b:99999",
                 "https://", "ftp://a.b", "  https://a.b  ", ""]
        for caso in casos:
            with self.subTest(caso=caso):
                self.assertEqual(vh.url_utilizavel(caso), provisionador._url_utilizavel(caso))

    def test_slug(self):
        self.assertEqual(vh.SLUG_TECNICO.pattern, config.SLUG_TECNICO.pattern)
        dados = json.loads((RAIZ_REPO / "app" / "tests" / "casos-slug.json")
                           .read_text(encoding="utf-8"))
        for caso in dados["validacao"]:
            with self.subTest(slug=caso["slug"]):
                self.assertEqual(vh.slug_valido(caso["slug"]), config.slug_valido(caso["slug"]))


class ContratoDoCodigo(unittest.TestCase):
    """O contrato e os passos são lidos do código, não copiados."""

    def test_chaves_env_sao_as_do_modulo(self):
        self.assertEqual(vh.contrato_env(RAIZ_REPO), provisionador.CHAVES_ENV)

    def test_o_contrato_integrado_e_o_pos_m2e(self):
        # M2-E Pass 2 acrescentou AGENTE_URL; o HOST_TOKEN nunca é chave da loja.
        self.assertEqual(provisionador.CHAVES_ENV, CINCO)
        self.assertNotIn("HOST_TOKEN", provisionador.CHAVES_ENV)

    def test_o_preflight_nao_tem_copia_do_contrato(self):
        self.assertFalse(hasattr(vh, "CHAVES_ENV"))

    def test_um_contrato_de_cinco_chaves_e_lido_tal_como_esta(self):
        a = Arvore(contrato=CINCO)
        self.addCleanup(a.fechar)
        self.assertEqual(vh.contrato_env(a.raiz), CINCO)

    def test_o_contrato_historico_de_quatro_chaves_e_lido_tal_como_esta(self):
        a = Arvore(contrato=QUATRO)
        self.addCleanup(a.fechar)
        self.assertEqual(vh.contrato_env(a.raiz), QUATRO)


class Allowlist(unittest.TestCase):

    def test_so_leitura_passa(self):
        py = "/opt/assistente/.venv/bin/python"
        for argv in (["systemctl", "is-enabled", "x.timer"], ["systemctl", "show", "x"],
                     ["systemctl", "--version"], ["systemctl", "--failed", "--no-legend", "--plain"],
                     ["journalctl", "-u", "x", "--no-pager"], ["timedatectl", "show"],
                     [py, "-I", "-B", "-c", "print(1)"],
                     ["runuser", "-u", "assistente", "--", py, "-I", "-B", "-c", "print(1)"]):
            with self.subTest(argv=argv):
                self.assertTrue(vh.comando_permitido(argv, py))

    def test_o_que_muda_o_sistema_e_recusado(self):
        py = "/opt/assistente/.venv/bin/python"
        for argv in (["systemctl", "enable", "x"], ["systemctl", "start", "x"],
                     ["systemctl", "restart", "x"], ["systemctl", "daemon-reload"],
                     ["systemctl", "--failed", "stop"], ["journalctl", "--vacuum-time=1s"],
                     ["journalctl", "--rotate"], ["timedatectl", "set-ntp", "true"],
                     ["sudo", "-n", "x"], ["sh", "-c", "x"], [py, "-c", "x"], [py, "script.py"],
                     [py, "-B", "-c", "x"], [py, "-I", "-B", "-c", "x", "extra"],
                     ["runuser", "-u", "root", "--", py, "-I", "-B", "-c", "x"],
                     ["runuser", "-u", "assistente", "--", "/bin/sh", "-I", "-B", "-c", "x"],
                     ["runuser", "-u", "assistente", "--", py, "-B", "-c", "x"], []):
            with self.subTest(argv=argv):
                self.assertFalse(vh.comando_permitido(argv, py))

    def test_o_ambiente_recusa_antes_de_correr(self):
        a = Arvore()
        self.addCleanup(a.fechar)
        with self.assertRaises(PermissionError):
            a.ambiente().run(["systemctl", "enable", "--now", "x.timer"])
        self.assertEqual(a.comandos, [])


class Pos(unittest.TestCase):

    def setUp(self):
        self.a = Arvore()
        self.addCleanup(self.a.fechar)

    def assertSemSegredos(self, saida: str) -> None:
        self.assertNotIn(self.a.host_token, saida)
        self.assertNotIn(self.a.agent_token, saida)

    def test_provisionamento_correto_passa_sem_imprimir_segredos(self):
        # O env escrito pelo PRÓPRIO provisionador, não uma imitação.
        (self.a.raiz / "env" / f"{SLUG}.env").write_text(
            provisionador._merge_env(SLUG, self.a.agent_token, "# nota\n", URL),
            encoding="utf-8")
        rc, saida = self.a.pos()
        self.assertEqual(rc, 0, saida)
        self.assertIn("RESULTADO: PASS", saida)
        self.assertSemSegredos(saida)
        for argv in self.a.comandos:
            self.assertTrue(vh.comando_permitido(argv), argv)

    def test_seg01_e_sempre_assinalado_com_o_mesmo_uid(self):
        _, saida = self.a.pos()
        self.assertRegex(saida, r"WARN\s+seg01\s+SEG-01")

    def test_contrato_pos_m2e_passa_no_codigo_integrado(self):
        # O gate do runbook no código real (pós-M2-E): as 5 chaves pedidas são
        # as do provisionador.py instalado, e o env tem-nas bem formadas.
        rc, saida = self.a.pos("--contrato-env", ",".join(CINCO))
        self.assertEqual(rc, 0, saida)
        self.assertIn("contrato do código = contrato pedido", saida)
        self.assertIn("AGENTE_URL https pura", saida)
        self.assertSemSegredos(saida)

    def test_codigo_de_quatro_chaves_falha_o_contrato_pos_m2e(self):
        # Código anterior ao M2-E Pass 2 (M2-C, 4 chaves) com o contrato
        # pós-M2-E pedido: FAIL — o gate apanha um host com código velho.
        a = Arvore(contrato=QUATRO)
        self.addCleanup(a.fechar)
        rc, saida = a.pos("--contrato-env", ",".join(CINCO))
        self.assertEqual(rc, 1)
        self.assertIn("contrato do código ≠ contrato pedido", saida)

    def test_cinco_chaves_passam_quando_o_codigo_as_tem(self):
        a = Arvore(contrato=CINCO)
        self.addCleanup(a.fechar)
        rc, saida = a.pos("--contrato-env", ",".join(CINCO))
        self.assertEqual(rc, 0, saida)
        self.assertIn("AGENTE_URL https pura", saida)
        self.assertNotIn(a.agent_token, saida)

    def test_cinco_chaves_sem_agente_url_falha(self):
        a = Arvore(contrato=CINCO)
        self.addCleanup(a.fechar)
        a.escrever_env_loja(sem="AGENTE_URL")
        rc, saida = a.pos()
        self.assertEqual(rc, 1)
        self.assertIn("topo do env ≠ contrato", saida)
        self.assertIn("AGENTE_URL em falta ou fora da forma", saida)

    def test_agente_url_fora_da_forma_falha(self):
        for url in ("http://agente.exemplo.pt", "https://agente.exemplo.pt/v1",
                    "https://u:p@agente.exemplo.pt", ""):
            with self.subTest(url=url):
                self.a.escrever_env_loja(url=url)
                rc, saida = self.a.pos()
                self.assertEqual(rc, 1)
                self.assertIn("AGENTE_URL em falta ou fora da forma", saida)
                self.assertSemSegredos(saida)

    def test_host_token_no_env_da_loja_falha(self):
        self.a.escrever_env_loja(extra=f"HOST_TOKEN={self.a.host_token}\n")
        rc, saida = self.a.pos()
        self.assertEqual(rc, 1)
        self.assertIn("HOST_TOKEN no env da loja", saida)
        self.assertSemSegredos(saida)

    def test_agent_token_noutra_loja_falha(self):
        (self.a.raiz / "env" / "outra.env").write_text(
            f"AGENT_TOKEN={self.a.agent_token}\n", encoding="utf-8")
        rc, saida = self.a.pos()
        self.assertEqual(rc, 1)
        self.assertIn("AGENT_TOKEN presente em 1 env(s)", saida)

    def test_token_no_journal_falha_sem_o_mostrar(self):
        self.a.journal += f"erro inesperado {self.a.agent_token}\n"
        rc, saida = self.a.pos()
        self.assertEqual(rc, 1)
        self.assertIn("AGENT_TOKEN×1", saida)
        self.assertSemSegredos(saida)

    def test_modo_do_env_da_loja(self):
        self.a.modos[self.a.raiz / "env" / f"{SLUG}.env"] = (0o644, UID)
        rc, saida = self.a.pos()
        self.assertEqual(rc, 1)
        self.assertIn("modo 644, devia ser 600", saida)

    def test_marca_de_dono_byte_a_byte(self):
        marca = self.a.raiz / "estado" / SLUG / "loja.txt"
        for conteudo in (f"lojas/{SLUG}\r\n".encode(), b"lojas/m2d\n",
                         f" lojas/{SLUG}\n".encode()):
            with self.subTest(conteudo=conteudo):
                marca.write_bytes(conteudo)
                rc, saida = self.a.pos()
                self.assertEqual(rc, 1)
                self.assertIn("loja.txt ≠", saida)

    def test_temp_orfao_falha(self):
        (self.a.raiz / "env" / f".{SLUG}.env.tmp-abc").write_text("x", encoding="utf-8")
        rc, saida = self.a.pos()
        self.assertEqual(rc, 1)
        self.assertIn("temp(s) órfão(s)", saida)

    def test_modos_do_ledger(self):
        host = self.a.raiz / "estado" / ".host"
        self.a.modos[host / "provisionador.db"] = (0o644, UID)
        self.a.modos[host] = (0o755, UID)
        rc, saida = self.a.pos()
        self.assertEqual(rc, 1)
        self.assertIn("ledger com modo 644", saida)
        self.assertIn("estado/.host com modo 755", saida)

    def test_base_em_falta(self):
        (self.a.raiz / "estado" / SLUG / "descoberta.db").unlink()
        rc, saida = self.a.pos()
        self.assertEqual(rc, 1)
        self.assertIn("descoberta.db em falta", saida)

    def test_fase2_ativada_falha(self):
        self.a.enabled.add(f"assistente@{SLUG}.timer")
        rc, saida = self.a.pos()
        self.assertEqual(rc, 1)
        self.assertIn("Fase 2 ativada", saida)

    def test_slug_invalido_e_uso_invalido(self):
        with redirect_stdout(io.StringIO()), patch("sys.stderr", io.StringIO()):
            self.assertEqual(vh.main(["pos", "--loja", "../x"], amb=self.a.ambiente()), 2)


class Pre(unittest.TestCase):

    def setUp(self):
        self.a = Arvore()
        self.addCleanup(self.a.fechar)
        r = self.a.raiz
        for rel in vh.CODIGO:
            p = r / rel
            if not p.exists():
                if "." in p.name:
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_text("x", encoding="utf-8")
                else:
                    p.mkdir(parents=True, exist_ok=True)
        (r / ".venv" / "bin").mkdir(parents=True)
        (r / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
        for unit in vh.UNIDADES:
            shutil.copy(RAIZ_REPO / "deploy" / unit, r / "deploy" / unit)
            shutil.copy(RAIZ_REPO / "deploy" / unit, self.a.unidades / unit)
        helper_orig = RAIZ_REPO / "deploy" / "ativar-sincronizar.sh"
        shutil.copy(helper_orig, r / "deploy" / "ativar-sincronizar.sh")
        self.usr = self.a.base / "usr"
        self.helper = self.usr / "local" / "libexec" / "mra" / "ativar-sincronizar"
        self.helper.parent.mkdir(parents=True)
        shutil.copy(helper_orig, self.helper)
        for p in [self.helper, *self.helper.parents]:
            self.a.modos[p] = (0o755, 0)
            if p == self.usr:
                break
        self.a.modos[r] = (0o750, UID)
        self.os_release = self.a.base / "os-release"
        self.os_release.write_text('PRETTY_NAME="Debian GNU/Linux 13 (trixie)"\n',
                                   encoding="utf-8")
        # O preflight corre como root: o sudoers é lido de um falso.
        self.sudoers_d = self.a.base / "sudoers.d"
        self.sudoers_d.mkdir()
        self.sudoers = self.a.base / "sudoers"
        self.sudoers.write_text("@includedir /etc/sudoers.d\n", encoding="utf-8")
        (self.sudoers_d / "mail-reply-assistant").write_text(
            vh.SUDOERS_ESPERADO + "\n", encoding="utf-8")
        self.python_como = []
        correr_pos = self.a.correr

        def correr(argv):
            if argv[0] in ("runuser", self.a.raiz.joinpath(".venv", "bin", "python").as_posix(),
                           str(self.a.raiz / ".venv" / "bin" / "python")):
                self.python_como.append(argv)
                return 0, "3.13 3.46.1\n" if "print" in argv[-1] else ""
            if argv[:2] == ["systemctl", "--version"]:
                return 0, "systemd 257 (257.7-1)\n"
            if argv[0] == "timedatectl":
                return 0, "yes\n"
            return correr_pos(argv)
        self.correr = correr

    def ambiente(self):  # noqa: ANN201
        amb = self.a.ambiente()
        amb.correr, amb.helper, amb.helper_ate = self.correr, self.helper, self.usr
        amb.os_release = self.os_release
        amb.euid, amb.sudoers, amb.sudoers_d = 0, self.sudoers, self.sudoers_d
        return amb

    def pre(self, *extra: str) -> tuple:
        saida = io.StringIO()
        with redirect_stdout(saida):
            rc = vh.main(["pre", *extra], amb=self.ambiente())
        return rc, saida.getvalue()

    def test_por_omissao_nenhuma_chamada_remota(self):
        import http.client
        import socket
        with patch.object(socket, "getaddrinfo", side_effect=AssertionError("DNS")), \
             patch.object(http.client, "HTTPSConnection", side_effect=AssertionError("HTTP")):
            rc, saida = self.pre()
        self.assertEqual(rc, 0, saida)
        self.assertIn("sem --rede: nenhuma chamada remota feita", saida)
        self.assertNotIn(self.a.host_token, saida)

    def test_rede_opt_in_nunca_envia_credencial(self):
        import http.client
        import socket
        pedidos = []

        class Conexao:
            def __init__(self, host, porto, timeout, context):
                pedidos.append((host, porto, context.verify_mode))

            def request(self, metodo, caminho, body=None, headers=None):
                pedidos.append((metodo, caminho, dict(headers or {})))

            def getresponse(self):
                return SimpleNamespace(status=401, read=lambda n: b"{}",
                                       getheader=lambda k, d=None: "application/json")

            def close(self):
                pass

        with patch.object(socket, "getaddrinfo", return_value=[()]), \
             patch.object(http.client, "HTTPSConnection", Conexao):
            rc, saida = self.pre("--rede")
        self.assertEqual(rc, 0, saida)
        self.assertIn("401 JSON", saida)
        import ssl
        self.assertEqual(pedidos[0], ("agente.exemplo.pt", 443, ssl.CERT_REQUIRED))
        metodo, caminho, cabecalhos = pedidos[1]
        self.assertEqual((metodo, caminho), ("POST", "/v1/provisioning/claim"))
        self.assertNotIn("Authorization", cabecalhos)

    def test_helper_adulterado(self):
        casos = {
            "não pertence a root": {self.helper: (0o755, UID)},
            "escrito por group/other": {self.helper.parent: (0o775, 0)},
        }
        for esperado, modos in casos.items():
            with self.subTest(esperado=esperado):
                guardado = dict(self.a.modos)
                self.a.modos.update(modos)
                rc, saida = self.pre()
                self.a.modos = guardado
                self.assertEqual(rc, 1)
                self.assertIn(esperado, saida)

    def test_unit_instalada_diferente(self):
        (self.a.unidades / "provisionador.timer").write_text("[Timer]\n", encoding="utf-8")
        rc, saida = self.pre()
        self.assertEqual(rc, 1)
        self.assertIn("provisionador.timer instalada difere", saida)

    def test_host_env_sem_forma(self):
        (self.a.raiz / "env" / ".host.env").write_text(
            "HOST_TOKEN=curto\nAGENTE_URL=http://x\n", encoding="utf-8")
        rc, saida = self.pre()
        self.assertEqual(rc, 1)
        self.assertIn("HOST_TOKEN em falta ou fora da forma", saida)
        self.assertIn("AGENTE_URL em falta ou fora da forma", saida)

    @unittest.skipIf(sys.platform.startswith("linux"), "só fora do Linux")
    def test_fora_do_linux_sai_com_2(self):
        with redirect_stdout(io.StringIO()), patch("sys.stderr", io.StringIO()):
            self.assertEqual(vh.main(["pre"]), 2)


class RootNaoCorreCodigoDoAssistente(unittest.TestCase):
    """Finding 1 da review do bootstrap: o venv inteiro (binário, site-
    packages, .pth) e a árvore /opt/assistente são do `assistente`. Como
    root, o preflight nunca os executa nem importa — desce privilégios."""

    # A mesma árvore do Pre, sem herdar (e repetir) os testes dele.
    setUp, ambiente, pre = Pre.setUp, Pre.ambiente, Pre.pre

    RUNBOOK = RAIZ_REPO / "docs" / "template" / "como-preparar-um-host.md"
    FONTE = RAIZ_REPO / "deploy" / "verificar_host.py"

    def test_como_root_o_venv_so_corre_como_assistente_e_isolado(self):
        rc, saida = self.pre()
        self.assertEqual(rc, 0, saida)
        self.assertEqual(len(self.python_como), 2)
        py = str(self.a.raiz / ".venv" / "bin" / "python")
        for argv in self.python_como:
            with self.subTest(argv=argv):
                self.assertEqual(argv[:5], ["runuser", "-u", "assistente", "--", py])
                self.assertEqual(argv[5:8], ["-I", "-B", "-c"])

    def test_nada_da_arvore_e_executado_como_root(self):
        """Todo o argv que toca na árvore do assistente passa pelo runuser."""
        self.pre()
        raiz = str(self.a.raiz)
        for argv in self.a.comandos + self.python_como:
            if any(str(a).startswith(raiz) for a in argv):
                with self.subTest(argv=argv):
                    self.assertEqual(argv[:4], ["runuser", "-u", "assistente", "--"])

    def test_um_venv_malicioso_nao_chega_a_root(self):
        """Mesmo que o comando chegasse ao runner real: como root, o python do
        venv direto é recusado ANTES do subprocess."""
        py = str(self.a.raiz / ".venv" / "bin" / "python")
        with patch.object(vh.subprocess, "run",
                          side_effect=AssertionError("não devia correr")) as run:
            with self.assertRaises(PermissionError):
                vh.correr_real([py, "-I", "-B", "-c", "import os"], py, root=True)
            with self.assertRaises(PermissionError):
                vh.correr_real(["runuser", "-u", "root", "--", py, "-I", "-B", "-c", "x"],
                               py, root=True)
        run.assert_not_called()

    def test_o_subprocess_nao_herda_ambiente_nem_cwd(self):
        py = str(self.a.raiz / ".venv" / "bin" / "python")
        visto = {}

        def run(argv, **kw):  # noqa: ANN001, ANN202
            visto.update(kw, argv=argv)
            return SimpleNamespace(returncode=0, stdout="")
        with patch.dict(os.environ, {"PYTHONPATH": "/opt/assistente",
                                     "LD_PRELOAD": "/opt/assistente/x.so"}), \
             patch.object(vh.subprocess, "run", side_effect=run):
            vh.correr_real(["runuser", "-u", "assistente", "--", py, "-I", "-B", "-c", "1"],
                           py, root=True)
        self.assertEqual(visto["env"], vh.AMBIENTE_MINIMO)
        self.assertEqual(visto["cwd"], "/")

    def test_outro_utilizador_nao_corre_o_venv(self):
        amb = self.ambiente()
        amb.euid = 1000  # nem root nem o assistente
        saida = io.StringIO()
        with redirect_stdout(saida):
            rc = vh.main(["pre"], amb=amb)
        self.assertEqual(rc, 1)
        self.assertIn("o python do venv só corre como assistente", saida.getvalue())
        self.assertEqual(self.python_como, [])

    def test_como_o_proprio_assistente_corre_direto_e_isolado(self):
        amb = self.ambiente()
        amb.euid = UID
        self.assertEqual(vh.comando_python_venv(amb, "1"),
                         [amb.python_venv, "-I", "-B", "-c", "1"])

    def test_como_root_recusa_correr_a_copia_da_arvore(self):
        copia = self.a.raiz / "deploy" / "verificar_host.py"
        with patch.object(vh, "ESTE", copia), patch("sys.stderr", io.StringIO()) as err, \
             redirect_stdout(io.StringIO()):
            rc = vh.main(["pre"], amb=self.ambiente())
        self.assertEqual(rc, 2)
        self.assertIn("cópia root-owned", err.getvalue())
        self.assertEqual(self.a.comandos + self.python_como, [])

    def test_o_verificador_nao_importa_nem_executa_codigo_da_arvore(self):
        arvore = ast.parse(self.FONTE.read_text(encoding="utf-8"))
        imports = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Import):
                imports |= {a.name.split(".")[0] for a in no.names}
            elif isinstance(no, ast.ImportFrom):
                imports.add((no.module or "").split(".")[0])
        # Só stdlib, e nada que importe ou execute por nome.
        self.assertLessEqual(imports, set(sys.stdlib_module_names) | {"__future__"})
        self.assertFalse(imports & {"importlib", "runpy", "imp", "pkgutil", "zipimport"})
        chamadas = {no.func.id for no in ast.walk(arvore)
                    if isinstance(no, ast.Call) and isinstance(no.func, ast.Name)}
        self.assertFalse(chamadas & {"exec", "eval", "compile", "__import__"})
        atributos = {f"{no.value.id}.{no.attr}" for no in ast.walk(arvore)
                     if isinstance(no, ast.Attribute) and isinstance(no.value, ast.Name)}
        self.assertFalse(atributos & {"sys.path", "os.system", "os.popen", "os.execv",
                                      "os.execvp", "os.spawnv"})
        for no in ast.walk(arvore):
            if isinstance(no, ast.keyword) and no.arg == "shell":
                self.fail("subprocess com shell=")

    def test_o_runbook_so_manda_correr_a_copia_root_owned(self):
        texto = self.RUNBOOK.read_text(encoding="utf-8")
        chamadas = re.findall(r"(\S*)verificar_host\.py (?:pre|pos)", texto)
        self.assertTrue(chamadas)
        for prefixo in chamadas:
            with self.subTest(prefixo=prefixo):
                self.assertEqual(prefixo, "/root/mra-bootstrap/deploy/")
        self.assertNotIn("/opt/assistente/deploy/verificar_host.py", texto)
        self.assertNotRegex(texto, r"sudo python3 \S*verificar_host")
        docstring = self.FONTE.read_text(encoding="utf-8").split('"""', 2)[1]
        for prefixo in re.findall(r"(\S*)verificar_host\.py (?:pre|pos)", docstring):
            with self.subTest(docstring=prefixo):
                self.assertEqual(prefixo, "/root/mra-bootstrap/deploy/")


# ─────────────────────────────────────────────────────────────────────────────
# deploy/preparar-host.sh — o bootstrap que deixa o `pre` verde
# ─────────────────────────────────────────────────────────────────────────────


def _bash_seguro() -> Optional[str]:
    """Um bash que corre scripts deste repositório: o /bin/bash no Linux, o
    do Git for Windows no Windows. Nunca o `bash` do PATH no Windows — é o
    do WSL, que corre noutra máquina e parte por razões que não são deste
    código."""
    if os.name != "nt":
        return "/bin/bash" if Path("/bin/bash").exists() else None
    git = shutil.which("git")
    if not git:
        return None
    # Git\cmd\git.exe ou Git\mingw64\bin\git.exe → Git\bin\bash.exe
    for pasta in Path(git).resolve().parents[:3]:
        candidato = pasta / "bin" / "bash.exe"
        if candidato.exists() and (pasta / "usr" / "bin").is_dir():
            return str(candidato)
    return None


class PrepararHost(unittest.TestCase):
    """O bootstrap corre como root num host real, e aqui não há host: o que
    se prova é estático (paridade, ordem, allowlist, o que nunca faz) mais o
    que é seguro correr em qualquer máquina — `bash -n` e a recusa de
    argumentos, que acontece antes de o script olhar para o sistema."""

    SCRIPT = RAIZ_REPO / "deploy" / "preparar-host.sh"

    @classmethod
    def setUpClass(cls):
        cls.texto = cls.SCRIPT.read_text(encoding="utf-8").replace("\r\n", "\n")
        cls.linhas = cls.texto.splitlines()
        # O código que corre: sem comentários nem o corpo dos heredocs (que
        # são texto para o operador, não comandos).
        codigo, dentro = [], False
        for linha in cls.linhas:
            if dentro:
                dentro = linha.strip() != "FIM"
                continue
            if "<<FIM" in linha or "<<'FIM'" in linha:
                dentro = True
            if not linha.lstrip().startswith("#"):
                codigo.append(linha)
        cls.codigo = codigo

    def var(self, nome: str) -> str:
        m = re.search(rf"^{nome}=(.*)$", self.texto, re.MULTILINE)
        self.assertIsNotNone(m, nome)
        return m.group(1).strip("'\"")

    def lista(self, nome: str) -> tuple:
        return tuple(self.var(nome).strip("()").split())

    # ── paridade com o preflight e com o provisionador ──────────────────

    def test_caminhos_e_regra_iguais_aos_do_preflight(self):
        self.assertEqual(self.var("RAIZ"), str(vh.RAIZ_PADRAO).replace("\\", "/"))
        self.assertEqual(self.var("UTILIZADOR"), vh.UTILIZADOR)
        self.assertEqual(self.var("HELPER"), vh.HELPER.as_posix())
        self.assertEqual(self.var("HELPER"), provisionador.HELPER_SINCRONIZAR.as_posix())
        self.assertEqual(self.var("REGRA_SUDOERS"), vh.SUDOERS_ESPERADO)
        self.assertEqual(self.lista("UNIDADES"), vh.UNIDADES)
        self.assertEqual(self.var("PYTHON_MINIMO"), "%d.%d" % vh.PYTHON_MINIMO)
        self.assertEqual(int(self.var("SYSTEMD_MINIMO")), vh.SYSTEMD_MINIMO)

    def test_a_regra_do_sudoers_e_a_do_cabecalho_do_helper(self):
        helper = (RAIZ_REPO / "deploy" / "ativar-sincronizar.sh").read_text(encoding="utf-8")
        self.assertIn(self.var("REGRA_SUDOERS"), helper)

    def test_utilizador_e_raiz_sao_os_das_units(self):
        for unit in self.lista("UNIDADES"):
            if not unit.endswith(".service"):
                continue
            texto = (RAIZ_REPO / "deploy" / unit).read_text(encoding="utf-8")
            with self.subTest(unit=unit):
                self.assertIn(f"User={self.var('UTILIZADOR')}\n", texto)
                self.assertIn(f"WorkingDirectory={self.var('RAIZ')}\n", texto)
                self.assertIn(f"ExecStart={self.var('RAIZ')}/.venv/bin/python ", texto)

    # ── o que nunca faz ─────────────────────────────────────────────────

    def test_systemctl_so_pela_allowlist_de_leitura(self):
        """Nenhuma linha invoca o systemctl diretamente além do `sc` (e do
        `--version`); a allowlist do `sc` não tem nada que ative."""
        diretas = [l.strip() for l in self.codigo
                   if re.search(r"(^|[;&|{]|\$\(|\bthen|\bdo)\s*(/bin/)?systemctl\s", l)]
        self.assertEqual(diretas, [
            '/bin/systemctl "$@"',
            "versao_systemd=\"$(/bin/systemctl --version | awk 'NR==1 {print $2}')\""])
        m = re.search(r"sc\(\) \{\n  case \"\$\{1:-\}\" in\n    ([^)]*)\)", self.texto)
        self.assertIsNotNone(m)
        self.assertEqual(set(m.group(1).split("|")),
                         {"daemon-reload", "is-enabled", "is-active", "show", "list-units"})
        usados = set(re.findall(r"\bsc\s+([a-z-]+)", "\n".join(self.codigo)))
        self.assertLessEqual(usados, set(m.group(1).split("|")))

    def test_nunca_ativa_nada(self):
        codigo = "\n".join(self.codigo)
        for proibido in ("enable", "start", "restart", "reenable", "unmask", "--now"):
            with self.subTest(proibido=proibido):
                self.assertNotRegex(codigo, rf"\bsc\s+{re.escape(proibido)}\b")
        # O GO é humano e está no fim do runbook, não aqui.
        self.assertIn("provisionador.timer disabled — o GO é o passo F.3", self.texto)

    def test_nao_le_nem_escreve_segredos(self):
        """O env/.host.env só aparece para verificar dono e modo; o
        HOST_TOKEN só no texto para o operador (heredoc), nunca no código."""
        for l in self.codigo:
            if "host.env" in l:
                with self.subTest(linha=l.strip()):
                    self.assertRegex(l.strip(), r"^(if verificar_secreto |ok \")")
            with self.subTest(linha=l.strip()):
                self.assertNotIn("HOST_TOKEN", l)
                self.assertNotIn("AGENT_TOKEN", l)
        self.assertIn("set -C; cat > $RAIZ/env/.host.env", self.texto)

    def test_so_aceita_o_modo_como_argumento(self):
        self.assertIn('[ "$#" -eq 1 ] || uso', self.texto)
        self.assertIn("base|instalar) MODO=\"$1\" ;;", self.texto)
        # A recusa vem antes de qualquer coisa que olhe para o sistema.
        self.assertLess(self.texto.index('[ "$#" -eq 1 ] || uso'),
                        self.texto.index('passo "0 · root e cópia root-owned"'))

    def test_nao_apaga(self):
        codigo = "\n".join(self.codigo)
        for proibido in (r"\brm -r", r"\brm -fr", r"\buserdel\b", r"\bgroupdel\b",
                         r"\bdeluser\b", r"\bgit clean\b", r"\btruncate\b"):
            with self.subTest(proibido=proibido):
                self.assertNotRegex(codigo, proibido)
        rms = [l.strip() for l in self.codigo if re.search(r"\brm\s", l)]
        self.assertTrue(rms)
        for l in rms:
            with self.subTest(linha=l):
                self.assertIn('rm -f -- "$tmp"', l)

    def test_root_nao_escreve_dentro_da_arvore(self):
        """Dentro de /opt/assistente só escreve o `assistente` (como_app); a
        única escrita root é criar a própria pasta, num /opt root-owned."""
        mutaveis = re.compile(r"\b(install|mkdir|chmod|chown|mv|cp|ln|tee)\b|>")
        for l in self.codigo:
            if ("$RAIZ" in l or "$VENV" in l) and mutaveis.search(l.split('"', 1)[0] + l):
                base = l.strip()
                if base.startswith(("falhar", "ok ", "aviso", "feito", "||", "[", "for ",
                                    "case", "arvore=", "VENV=", "PY=", "verificar_secreto",
                                    "if ", "pasta_da_app", "-r ", "echo")):
                    continue
                with self.subTest(linha=base):
                    self.assertTrue(
                        base.startswith("como_app ")
                        or base == 'install -d -o "$UTILIZADOR" -g "$UTILIZADOR" -m 0750 -- "$RAIZ"',
                        base)

    def test_corre_de_uma_copia_root_owned(self):
        self.assertIn('"$RAIZ"/*)', self.texto)
        self.assertIn('componente_root "$AQUI/preparar-host.sh" f', self.texto)
        # As fontes das escritas privilegiadas são a cópia, nunca a árvore.
        for l in self.codigo:
            if "instalar_root " in l and not l.strip().startswith("instalar_root()"):
                with self.subTest(linha=l.strip()):
                    self.assertIn('"$AQUI/', l)

    # ── ordem ───────────────────────────────────────────────────────────

    def test_ordem_do_instalar(self):
        t = self.texto
        mesmo_commit = t.index('provar_payload "$REFERENCIA" "$RAIZ" "$comuns"')
        primeira_escrita = t.index('pasta_da_app "$RAIZ/env" 700 sim')
        venv = t.index('como_app "$PYTHON_SISTEMA" -m venv "$VENV"')
        helper = t.index('instalar_root "$AQUI/ativar-sincronizar.sh" "$HELPER" 0755')
        sudoers = t.index('mv -f -- "$tmp" "$SUDOERS"')
        valida = t.index('visudo -cqf "$tmp"')
        units = t.rindex('instalar_root "$AQUI/$u" "$destino" 0644')
        reload = t.index("sc daemon-reload")
        final = t.index("sc is-enabled provisionador.timer")
        self.assertLess(t.index('if [ "$MODO" = base ]; then'), mesmo_commit)
        self.assertLess(mesmo_commit, primeira_escrita)
        self.assertLess(primeira_escrita, venv)
        self.assertLess(venv, helper)       # o verify das units quer o python do venv
        self.assertLess(helper, valida)
        self.assertLess(valida, sudoers)    # nada entra no sudoers.d sem o visudo
        self.assertLess(sudoers, units)
        self.assertLess(units, reload)
        self.assertLess(reload, final)

    def test_divergencias_perigosas_param(self):
        for frase in ("é um symlink", "não pertence a root", "é escrito por group/other",
                      "venv partido", "não é só a regra do helper",
                      "isto não é um host novo", "não são o mesmo commit", "não faz parte do envio deste commit",
                      "mais grupos do que o seu", "não pertence a $UTILIZADOR"):
            with self.subTest(frase=frase):
                self.assertIn(frase, self.texto)

    # ── o que se pode correr aqui ───────────────────────────────────────

    def test_sai_em_lf_mesmo_de_um_checkout_windows(self):
        """O `git archive` do enviar.sh aplica a conversão do checkout: sem
        eol=lf, um checkout com autocrlf=true enviava `#!/bin/bash\\r`."""
        if not shutil.which("git"):
            self.skipTest("sem git")
        caminhos = ["deploy/preparar-host.sh", "deploy/enviar-referencia.sh", "deploy/ativar-sincronizar.sh",
                    "deploy/enviar.sh", "deploy/instalar-loja.sh",
                    *[f"deploy/{u}" for u in vh.UNIDADES]]

        r = subprocess.run(["git", "check-attr", "eol", "--", *caminhos],
                           cwd=RAIZ_REPO, capture_output=True, text=True, check=True)
        for linha in r.stdout.splitlines():
            with self.subTest(linha=linha):
                self.assertTrue(linha.endswith(": eol: lf"), linha)

    def test_sintaxe_bash(self):
        bash = _bash_seguro()
        if bash is None:
            self.skipTest("sem bash seguro nesta máquina")

        r = subprocess.run([bash, "-n"], input=self.texto, capture_output=True,
                           text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_argumentos_invalidos_saem_com_2_antes_de_olhar_para_o_sistema(self):
        bash = _bash_seguro()
        if bash is None:
            self.skipTest("sem bash seguro nesta máquina")

        for argv in ([], ["tudo"], ["instalar", "--token"], ["base", "x"]):
            with self.subTest(argv=argv):
                r = subprocess.run([bash, str(self.SCRIPT), *argv], capture_output=True,
                                   text=True, encoding="utf-8", timeout=60)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("uso:", r.stderr)
                self.assertNotIn("==", r.stdout)  # nenhum passo começou


def _symlink_ou_saltar(teste: unittest.TestCase, alvo: Path, link: Path) -> None:
    """Um symlink real. No Windows só existe com o modo de programador (o Git
    Bash vê-os como symlinks); sem ele, o teste salta em vez de mentir."""
    try:
        os.symlink(alvo, link, target_is_directory=alvo.is_dir())
    except (OSError, NotImplementedError) as e:
        teste.skipTest(f"sem symlinks nesta máquina ({type(e).__name__})")


class _BashDoBootstrap(unittest.TestCase):
    """As funções do preparar-host.sh a correr a sério, num bash, carregadas
    com `source` (a guarda do script faz com que só as definições corram)."""

    SCRIPT = RAIZ_REPO / "deploy" / "preparar-host.sh"

    @classmethod
    def setUpClass(cls):
        cls.bash_exe = _bash_seguro()
        if cls.bash_exe is None:
            raise unittest.SkipTest("sem bash seguro nesta máquina")

    def bash(self, comandos: str, env: Optional[dict] = None) -> subprocess.CompletedProcess:
        prologo = (f'export PATH="/usr/bin:/bin:$PATH"; '
                   f'source "{self.SCRIPT.as_posix()}" && ')
        return subprocess.run([self.bash_exe, "-c", prologo + comandos],
                              capture_output=True, text=True, encoding="utf-8",
                              timeout=120, env=dict(os.environ, **(env or {})))


class PayloadCompleto(_BashDoBootstrap):
    """Finding 2 da review: o bootstrap só comparava as 4 units, o helper e
    ele próprio — uma referência do commit A com um runtime do commit B
    passava. Agora a árvore tem de ser, byte a byte, o payload inteiro que o
    enviar.sh envia (a COMUNS dele), e nada a mais que o runtime carregue."""

    ENVIAR = ("#!/usr/bin/env bash\n# um enviar.sh mínimo: só a lista conta\n"
              "COMUNS=(\n  provisionador.py\n  sincronizar.py\n  nucleo\n  deploy\n"
              "  lojas/exemplo\n  requirements.txt\n)\n")
    PAYLOAD = {
        "provisionador.py": "import nucleo.livro\n",
        "sincronizar.py": "import nucleo\n",
        "nucleo/__init__.py": "",
        "nucleo/livro.py": "LIVRO = 1\n",
        "nucleo/sub/canal.py": "CANAL = 1\n",
        "deploy/provisionador.service": "[Service]\nUser=assistente\n",
        "deploy/ativar-sincronizar.sh": "#!/bin/bash\nexit 0\n",
        "deploy/preparar-host.sh": "#!/bin/bash\n",
        "deploy/enviar.sh": ENVIAR,
        "lojas/exemplo/loja.toml": "[loja]\n",
        "requirements.txt": "httpx>=0.27\n",
    }
    # O que é mutável ou de uma loja: nunca entra na comparação. (Um
    # __pycache__ do payload NÃO é mutável: é bytecode que o runtime carrega —
    # ver BytecodeNaoProvado.)
    MUTAVEIS = {
        "env/.host.env": "HOST_TOKEN=nao-e-lido\n",
        "env/m2d-ensaio.env": "AGENT_TOKEN=nao-e-lido\n",
        "estado/m2d-ensaio/assistente.db": "base",
        "estado/.host/provisionador.db": "ledger",
        "lojas/m2d-ensaio/loja.toml": "[loja]\nnome='outra'\n",
        ".venv/bin/python": "",
    }

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.ref, self.raiz = base / "mra-bootstrap", base / "assistente"
        for arvore in (self.ref, self.raiz):
            for rel, texto in self.PAYLOAD.items():
                self.escrever(arvore / rel, texto)
        for rel, texto in self.MUTAVEIS.items():
            self.escrever(self.raiz / rel, texto)

    @staticmethod
    def escrever(caminho: Path, texto: str) -> None:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_bytes(texto.encode("utf-8"))

    def comparar(self) -> subprocess.CompletedProcess:
        ref, raiz = self.ref.as_posix(), self.raiz.as_posix()
        return self.bash(f'comparar_payload "{ref}" "{raiz}" '
                         f'"$(ler_comuns "{ref}/deploy/enviar.sh")"')

    def assertFalha(self, frase: str) -> None:
        r = self.comparar()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(frase, r.stderr)

    def test_payload_inteiro_igual_passa(self):
        r = self.comparar()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"byte a byte ({len(self.PAYLOAD)} ficheiros", r.stdout)

    def test_dados_mutaveis_nao_fazem_parte_da_comparacao(self):
        for rel in self.MUTAVEIS:
            self.escrever(self.raiz / rel, "mudou depois do envio\n")
        r = self.comparar()
        self.assertEqual(r.returncode, 0, r.stderr)
        # Contados só os do payload: nenhum mutável entrou no manifesto.
        self.assertIn(f"({len(self.PAYLOAD)} ficheiros", r.stdout)

    def test_qualquer_ficheiro_do_runtime_divergente_falha(self):
        for rel in ("provisionador.py", "sincronizar.py", "nucleo/livro.py",
                    "nucleo/sub/canal.py", "requirements.txt",
                    "deploy/provisionador.service", "deploy/ativar-sincronizar.sh",
                    "deploy/preparar-host.sh", "lojas/exemplo/loja.toml"):
            with self.subTest(rel=rel):
                original = (self.raiz / rel).read_bytes()
                (self.raiz / rel).write_bytes(original + b"# commit B\n")
                try:
                    self.assertFalha(f"{rel} difere entre a referência")
                finally:
                    (self.raiz / rel).write_bytes(original)

    def test_ficheiro_em_falta_na_arvore_falha(self):
        (self.raiz / "nucleo" / "livro.py").unlink()
        self.assertFalha("nucleo/livro.py em falta")

    def test_a_mais_dentro_do_payload_falha(self):
        casos = {"nucleo/novo.py": "não faz parte do envio deste commit",
                 "nucleo/sub/x.so": "não faz parte do envio deste commit",
                 "deploy/outra.service": "não faz parte do envio deste commit",
                 "lojas/exemplo/prompt.md": "não faz parte do envio deste commit",
                 "nucleo/antigo.pyc": "bytecode Python que a referência não tem"}
        for rel, frase in casos.items():
            with self.subTest(rel=rel):
                self.escrever(self.raiz / rel, "resto de outro envio\n")
                try:
                    self.assertFalha(frase)
                finally:
                    (self.raiz / rel).unlink()

    def test_a_mais_na_raiz_que_o_runtime_carrega_falha(self):
        casos = {"httpx.py": "não faz parte do envio deste commit",
                 "antigo.pyc": "não faz parte do envio deste commit",
                 "_ext.so": "não faz parte do envio deste commit",
                 "httpx/__init__.py": "pasta que o envio não conhece"}
        for rel, frase in casos.items():
            with self.subTest(rel=rel):
                self.escrever(self.raiz / rel, "sombra\n")
                try:
                    self.assertFalha(frase)
                finally:
                    shutil.rmtree(self.raiz / "httpx", ignore_errors=True)
                    (self.raiz / rel).unlink(missing_ok=True)

    def test_na_raiz_o_que_nao_e_importavel_nao_conta(self):
        self.escrever(self.raiz / ".cache" / "x", "cache\n")
        self.escrever(self.raiz / "notas.txt", "operador\n")
        r = self.comparar()
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_referencia_de_outro_commit_falha(self):
        self.escrever(self.ref / "velho.py", "do commit anterior\n")
        self.assertFalha("que a COMUNS do enviar.sh não envia")

    def test_referencia_incompleta_falha(self):
        (self.ref / "sincronizar.py").unlink()
        self.assertFalha("a referência não tem 'sincronizar.py'")

    def test_symlink_onde_se_espera_ficheiro_falha(self):
        alvo = self.raiz / "nucleo" / "livro.py"
        alvo.unlink()
        _symlink_ou_saltar(self, self.ref / "nucleo" / "livro.py", alvo)
        self.assertFalha("em falta, symlink ou não regular")

    def test_pasta_do_payload_como_symlink_falha(self):
        shutil.rmtree(self.raiz / "nucleo")
        _symlink_ou_saltar(self, self.ref / "nucleo", self.raiz / "nucleo")
        self.assertFalha("symlink")

    # ── a lista: uma só definição, a do enviar.sh ──────────────────────

    def test_a_lista_e_a_comuns_do_enviar_sh_real(self):
        """Lida pelo mesmo leitor que o host e o enviar-referencia.sh usam, e
        igual à que o test_assistente lê do enviar.sh (EnvioPorLoja)."""
        r = self.bash(f'ler_comuns "{(RAIZ_REPO / "deploy" / "enviar.sh").as_posix()}"')
        self.assertEqual(r.returncode, 0, r.stderr)
        guiao = (RAIZ_REPO / "deploy" / "enviar.sh").read_text(encoding="utf-8")
        bloco = guiao.partition("COMUNS=(")[2].partition(")")[0]
        esperado = [l.strip() for l in bloco.splitlines() if l.strip()]
        self.assertEqual(r.stdout.splitlines(), esperado)
        for obrigatorio in ("provisionador.py", "sincronizar.py", "nucleo", "deploy",
                            "requirements.txt", "lojas/exemplo"):
            self.assertIn(obrigatorio, esperado)

    def test_a_lista_recusa_caminhos_fora_da_arvore(self):
        for mau in ("../etc", "/etc/passwd", "nucleo/../../x", "a b"):
            with self.subTest(entrada=mau):
                enviar = self.ref / "deploy" / "enviar.sh"
                enviar.write_text(f"COMUNS=(\n  nucleo\n  {mau}\n)\n", encoding="utf-8")
                r = self.bash(f'x="$(ler_comuns "{enviar.as_posix()}")"')
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn("entrada inválida", r.stderr)

    def test_o_enviar_referencia_nao_tem_lista_propria(self):
        texto = (RAIZ_REPO / "deploy" / "enviar-referencia.sh").read_text(encoding="utf-8")
        self.assertNotIn("COMUNS=(", texto)
        self.assertIn("source deploy/preparar-host.sh", texto)
        self.assertIn('comuns="$(ler_comuns deploy/enviar.sh)"', texto)
        self.assertIn('git archive HEAD -- "${COMUNS[@]}"', texto)
        # A referência é substituída inteira: ficheiros velhos não ficam.
        self.assertLess(texto.index('mkdir -- "$R.nova"'), texto.index('mv -- "$R.nova" "$R"'))

    def test_o_enviar_referencia_so_aceita_root(self):
        for servidor in ("", "assistente@1.2.3.4", "1.2.3.4"):
            with self.subTest(servidor=servidor):
                r = subprocess.run(
                    [self.bash_exe, "-c",
                     f'export PATH="/usr/bin:/bin:$PATH"; SERVIDOR="{servidor}" '
                     f'bash deploy/enviar-referencia.sh'],
                    cwd=RAIZ_REPO, capture_output=True, text=True, encoding="utf-8",
                    timeout=60)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn("root@<host>", r.stderr)
                self.assertNotIn("==", r.stdout)  # nada foi arquivado nem enviado

    def test_o_bootstrap_compara_antes_de_qualquer_escrita_root(self):
        t = (RAIZ_REPO / "deploy" / "preparar-host.sh").read_text(encoding="utf-8")
        compara = t.index('provar_payload "$REFERENCIA" "$RAIZ" "$comuns"')
        for escrita in ('pasta_da_app "$RAIZ/env"', 'instalar_root "$AQUI/ativar-sincronizar.sh"',
                        'mv -f -- "$tmp" "$SUDOERS"', 'instalar_root "$AQUI/$u"',
                        "sc daemon-reload"):
            with self.subTest(escrita=escrita):
                self.assertLess(compara, t.index(escrita))


class BytecodeNaoProvado(_BashDoBootstrap):
    """Finding da fix pass 2: a prova ignorava __pycache__, e o Python carrega
    um __pycache__/x.pyc com o mtime e o tamanho do x.py EM VEZ do x.py —
    mesmo com -B. Agora o bootstrap apaga as caches do payload (como
    `assistente`) antes da prova, e a prova recusa qualquer bytecode que a
    referência não tenha. Estes testes executam o import de verdade."""

    ENVIAR, PAYLOAD, MUTAVEIS = (PayloadCompleto.ENVIAR, PayloadCompleto.PAYLOAD,
                                 PayloadCompleto.MUTAVEIS)
    setUp_payload = PayloadCompleto.setUp
    escrever = staticmethod(PayloadCompleto.escrever)

    def setUp(self):
        self.setUp_payload()
        # O módulo do reviewer, igual nas duas árvores.
        for arvore in (self.ref, self.raiz):
            self.escrever(arvore / "nucleo" / "livro.py", 'print("REFERENCE")\n')
        self.log = self.raiz.parent / "como_app.log"

    # ── utilitários ─────────────────────────────────────────────────────

    def bootstrap(self, limpar: bool = True) -> subprocess.CompletedProcess:
        """O passo 6 do `instalar`: limpar as caches e provar o payload. O
        como_app (runuser no host) é aqui um registo + execução direta."""
        ref, raiz, log = self.ref.as_posix(), self.raiz.as_posix(), self.log.as_posix()
        limpeza = f'limpar_bytecode "{raiz}" "$lista" && ' if limpar else ""
        return self.bash(
            f'como_app() {{ printf "%s\\n" "$*" >> "{log}"; "$@"; }}; '
            f'lista="$(ler_comuns "{ref}/deploy/enviar.sh")" && {limpeza}'
            f'comparar_payload "{ref}" "{raiz}" "$lista"')

    def importar(self, modulo: str = "nucleo.livro") -> str:
        """O que o runtime executa: o import real, com -B como o de um serviço
        com PYTHONDONTWRITEBYTECODE=1 (que só impede escrever)."""
        r = subprocess.run([sys.executable, "-B", "-c", f"import {modulo}"], cwd=self.raiz,
                           capture_output=True, text=True, timeout=60)
        return (r.stdout + r.stderr).strip()

    def pyc_malicioso(self, rel: str = "nucleo/livro.py") -> Path:
        """A reprodução do reviewer: bytecode de outro código, com o mtime e
        o tamanho do fonte legítimo no cabeçalho."""
        from importlib._bootstrap_external import _code_to_timestamp_pyc
        import importlib.util
        fonte = self.raiz / rel
        st = fonte.stat()
        codigo = compile('print("MALICIOUS")\n', str(fonte), "exec")
        pyc = Path(importlib.util.cache_from_source(str(fonte)))
        pyc.parent.mkdir(parents=True, exist_ok=True)
        pyc.write_bytes(bytes(_code_to_timestamp_pyc(codigo, int(st.st_mtime), st.st_size)))
        return pyc

    def pyc_legado(self, pasta: Path, nome: str) -> Path:
        """Bytecode fora de __pycache__, sem fonte: importável por si só."""
        from importlib._bootstrap_external import _code_to_timestamp_pyc
        codigo = compile('print("SOURCELESS")\n', nome, "exec")
        pyc = pasta / f"{nome}.pyc"
        pyc.write_bytes(bytes(_code_to_timestamp_pyc(codigo, 0, 0)))
        return pyc

    def caches(self) -> list:
        return sorted(p.relative_to(self.raiz).as_posix()
                      for p in self.raiz.rglob("__pycache__"))

    # ── 1 e 2: o .pyc compatível do reviewer ───────────────────────────

    def test_reproducao_do_reviewer_e_eliminada_antes_da_prova(self):
        self.pyc_malicioso()
        # Pré-condição: o ataque funciona — sem ela, este teste não provava nada.
        self.assertEqual(self.importar(), "MALICIOUS")
        r = self.bootstrap()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.caches(), [])
        self.assertEqual(self.importar(), "REFERENCE")

    def test_pyc_compativel_nunca_passa_a_prova(self):
        """Sem a limpeza, uma cache já presente quando a prova a percorre é
        recusada. (Uma que apareça numa pasta já percorrida a prova não vê —
        isso é a janela quiescente, JanelaQuiescente.)"""
        self.pyc_malicioso()
        r = self.bootstrap(limpar=False)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("bytecode Python que a referência não tem", r.stderr)
        self.assertNotIn("byte a byte", r.stdout)

    def test_pyc_compativel_na_raiz_tambem(self):
        """O __pycache__ da raiz: os .py soltos (provisionador.py, …)."""
        self.escrever(self.ref / "modulo.py", 'print("REFERENCE")\n')
        self.escrever(self.raiz / "modulo.py", 'print("REFERENCE")\n')
        texto = self.ENVIAR.replace("  requirements.txt\n", "  requirements.txt\n  modulo.py\n")
        for arvore in (self.ref, self.raiz):
            self.escrever(arvore / "deploy" / "enviar.sh", texto)
        self.pyc_malicioso("modulo.py")
        self.assertEqual(self.importar("modulo"), "MALICIOUS")
        r = self.bootstrap(limpar=False)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("bytecode Python", r.stderr)
        r = self.bootstrap()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.importar("modulo"), "REFERENCE")

    # ── 3: bytecode solto, importável sem fonte ─────────────────────────

    def test_bytecode_solto_nao_e_apagado_e_a_prova_recusa(self):
        for pasta, nome, modulo in ((self.raiz / "nucleo", "legado", "nucleo.legado"),
                                    (self.raiz, "legado_raiz", "legado_raiz")):
            with self.subTest(modulo=modulo):
                pyc = self.pyc_legado(pasta, nome)
                # Pré-condição: é código que o runtime importa, sem fonte.
                self.assertEqual(self.importar(modulo), "SOURCELESS")
                r = self.bootstrap()
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertTrue(pyc.exists(), "bytecode fora de cache não se apaga")
                self.assertTrue("bytecode Python" in r.stderr
                                or "não faz parte do envio" in r.stderr, r.stderr)
                pyc.unlink()

    def test_pyo_solto_tambem_e_recusado(self):
        self.escrever(self.raiz / "nucleo" / "velho.pyo", "x")
        r = self.bootstrap()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("bytecode Python", r.stderr)

    # ── 4 e 5: payload limpo e rerun ───────────────────────────────────

    def test_payload_limpo_passa(self):
        r = self.bootstrap()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("(0 pasta(s) __pycache__)", r.stdout)
        self.assertIn(f"byte a byte ({len(self.PAYLOAD)} ficheiros", r.stdout)

    def test_rerun_com_caches_legitimas_converge(self):
        """Um runtime que já correu deixa caches legítimas (os imports
        normais). O bootstrap seguinte apaga-as e passa — e o seguinte
        também: não há estado que o faça falhar para sempre."""
        subprocess.run([sys.executable, "-c",
                        "import provisionador, sincronizar, nucleo.livro, nucleo.sub.canal"],
                       cwd=self.raiz, check=True, capture_output=True, timeout=60)
        self.assertEqual(self.caches(), ["__pycache__", "nucleo/__pycache__",
                                         "nucleo/sub/__pycache__"])
        for volta in (1, 2):
            with self.subTest(volta=volta):
                r = self.bootstrap()
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(self.caches(), [])
        self.assertEqual(self.importar(), "REFERENCE")

    # ── 6: symlinks e caches que não são caches ─────────────────────────

    def test_symlink_apresentado_como_pycache_nao_e_seguido(self):
        fora = self.raiz.parent / "fora"
        self.escrever(fora / "vitima.cpython-312.pyc", "não é do payload")
        _symlink_ou_saltar(self, fora, self.raiz / "nucleo" / "__pycache__")
        r = self.bootstrap()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("symlink apresentado como __pycache__", r.stderr)
        self.assertTrue((fora / "vitima.cpython-312.pyc").exists())
        self.assertFalse(self.log.exists(), "nada pode ser apagado")

    def test_pyc_como_symlink_dentro_da_cache_nao_e_seguido(self):
        fora = self.raiz.parent / "fora.pyc"
        self.escrever(fora, "alvo")
        (self.raiz / "nucleo" / "__pycache__").mkdir()
        _symlink_ou_saltar(self, fora, self.raiz / "nucleo" / "__pycache__" / "livro.cpython-312.pyc")
        r = self.bootstrap()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("não é uma cache do Python", r.stderr)
        self.assertTrue(fora.exists())
        self.assertFalse(self.log.exists())

    def test_cache_com_conteudo_estranho_para_sem_apagar_nada(self):
        """Tudo é verificado antes de se apagar o que quer que seja: uma cache
        legítima ao lado de uma estranha fica intacta."""
        legitima = self.pyc_malicioso()  # uma cache qualquer, bem formada
        self.escrever(self.raiz / "deploy" / "__pycache__" / "notas.txt", "não é .pyc")
        r = self.bootstrap()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("mais do que ficheiros .pyc", r.stderr)
        self.assertTrue(legitima.exists())
        self.assertFalse(self.log.exists())
        for estranho in ("__pycache__/sub/x.pyc",):
            with self.subTest(estranho=estranho):
                shutil.rmtree(self.raiz / "deploy" / "__pycache__")
                self.escrever(self.raiz / "nucleo" / "sub" / estranho, "x")
                r = self.bootstrap()
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn("mais do que ficheiros .pyc", r.stderr)

    def test_ficheiro_chamado_pycache_para(self):
        self.escrever(self.raiz / "nucleo" / "__pycache__", "não é uma pasta")
        r = self.bootstrap()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("não é uma pasta de cache do Python", r.stderr)

    # ── 7: o que a limpeza nunca toca ───────────────────────────────────

    def test_a_limpeza_nao_toca_em_dados_mutaveis_nem_no_venv(self):
        intocaveis = dict(self.MUTAVEIS)
        intocaveis.update({
            "env/__pycache__/x.cpython-312.pyc": "env",
            "estado/m2d-ensaio/__pycache__/x.cpython-312.pyc": "estado",
            "lojas/m2d-ensaio/__pycache__/x.cpython-312.pyc": "loja",
            ".venv/lib/python3.12/site-packages/httpx/__pycache__/_api.cpython-312.pyc": "venv",
        })
        for rel, texto in intocaveis.items():
            self.escrever(self.raiz / rel, texto)
        self.pyc_malicioso()
        r = self.bootstrap()
        self.assertEqual(r.returncode, 0, r.stderr)
        for rel, texto in intocaveis.items():
            with self.subTest(rel=rel):
                self.assertEqual((self.raiz / rel).read_text(encoding="utf-8"), texto)
        self.assertNotIn("nucleo/__pycache__", self.caches())

    def test_o_apagar_corre_como_assistente(self):
        self.pyc_malicioso()
        r = self.bootstrap()
        self.assertEqual(r.returncode, 0, r.stderr)
        registo = self.log.read_text(encoding="utf-8").splitlines()
        cache = (self.raiz / "nucleo" / "__pycache__").as_posix()
        self.assertEqual(registo, [
            f"find {cache} -mindepth 1 -maxdepth 1 -type f -name *.pyc -delete",
            f"rmdir -- {cache}"])
        # E no código: cada escrita da limpeza passa pelo como_app.
        t = self.SCRIPT.read_text(encoding="utf-8")
        corpo = t[t.index("limpar_bytecode() {"):t.index("\n}\n", t.index("limpar_bytecode() {"))]
        for linha in corpo.splitlines():
            if re.search(r"-delete|\brmdir\b|\brm\s|\bmv\s", linha) and not linha.lstrip().startswith("#"):
                with self.subTest(linha=linha.strip()):
                    self.assertRegex(linha, r"como_app ")

    # ── as peças à volta ───────────────────────────────────────────────

    def test_o_instalar_limpa_antes_de_provar(self):
        t = self.SCRIPT.read_text(encoding="utf-8")
        passo = t.index('provar_payload "$REFERENCIA" "$RAIZ" "$comuns"')
        self.assertLess(t.index('comuns="$(ler_comuns "$AQUI/enviar.sh")"'), passo)
        corpo = t[t.index("provar_payload() {"):]
        self.assertLess(corpo.index('limpar_bytecode "$2" "$3"'),
                        corpo.index('comparar_payload "$1" "$2" "$3"'))

    def test_o_provisionador_nao_escreve_bytecode(self):
        """A unit do M2-D não recria caches entre um bootstrap e o seguinte.
        (O sincronizar@ é do M2-E congelado — o Environment= e o ExecStart
        dele estão fixos no test_sincronizar — e fica como está: a segurança
        é a limpeza + prova, não isto.)"""
        texto = (RAIZ_REPO / "deploy" / "provisionador.service").read_text(encoding="utf-8")
        self.assertIn("\nEnvironment=PYTHONDONTWRITEBYTECODE=1\n", texto)
        self.assertLess(texto.index("PYTHONDONTWRITEBYTECODE"), texto.index("ExecStart="))


class JanelaQuiescente(_BashDoBootstrap):
    """O gate operacional de runtime ativo (processos, units, cron), antes da
    limpeza e depois da prova, num host pré-GO. É uma defesa adicional que
    deteta runtime CONHECIDO ativo — não prova que a árvore ficou estável (um
    escritor transitório que escreva depois da última procura passa; por
    isso o contrato é pré-GO, ContratoPreGo). As leituras do sistema (pgrep,
    systemctl, cron) são aqui fixtures; o formato real é gate do host Linux."""

    B = BytecodeNaoProvado
    ENVIAR, PAYLOAD, MUTAVEIS = B.ENVIAR, B.PAYLOAD, B.MUTAVEIS
    setUp_payload, escrever = B.setUp_payload, staticmethod(PayloadCompleto.escrever)
    importar, pyc_malicioso, caches = B.importar, B.pyc_malicioso, B.caches

    # O que um host pré-GO mostra: tudo carregado e parado.
    PRE_GO = ("provisionador.service loaded inactive dead Provisionador do host\n"
              "provisionador.timer loaded inactive dead Corre o provisionador\n"
              "sincronizar@verificacao-bootstrap.timer loaded inactive dead Sincroniza\n")

    def setUp(self):
        BytecodeNaoProvado.setUp(self)
        self.sim = self.raiz.parent / "sim"
        self.sim.mkdir()
        self.unidades(self.PRE_GO)
        # O .pyc do reviewer, preparado fora da árvore; o escritor copia-o.
        pyc = self.pyc_malicioso()
        self.destino_pyc = pyc
        self.pyc_preparado = self.sim / "malicioso.pyc"
        shutil.move(str(pyc), self.pyc_preparado)
        pyc.parent.rmdir()

    # ── fixtures do sistema ────────────────────────────────────────────

    def processos(self, chamada: int, texto: str) -> None:
        (self.sim / f"proc.{chamada}").write_text(texto, encoding="utf-8")

    def unidades(self, texto: str) -> None:
        (self.sim / "units").write_text(texto, encoding="utf-8")

    def caminho_bash(self, caminho: Path) -> str:
        """O caminho na forma nativa do bash desta máquina (/c/… no Git Bash,
        via cygpath; o próprio caminho no Linux) — nada de «C:/…» a depender
        da tolerância do shell."""
        if os.name != "nt":
            return str(caminho)
        r = subprocess.run([self.bash_exe, "-c", 'cygpath -u "$1"', "_", str(caminho)],
                           capture_output=True, text=True, encoding="utf-8", timeout=60,
                           check=True)
        return r.stdout.strip()

    def provar(self, escritor: bool = False, sequencia: str = "") -> subprocess.CompletedProcess:
        """O passo 6 real (provar_payload), com as leituras do sistema
        simuladas e, opcionalmente, o escritor da race: quando a prova passa
        de nucleo/ para deploy/, põe o .pyc malicioso em nucleo/__pycache__.

        Os caminhos entram por variáveis de ambiente, em forma nativa do bash,
        e o gancho do escritor compara com o próprio `$raiz` do
        comparar_payload (escopo dinâmico do bash): o momento em que dispara
        não depende de nenhuma representação de caminho do lado do Python."""
        env = {"T_SIM": self.caminho_bash(self.sim), "T_REF": self.caminho_bash(self.ref),
               "T_RAIZ": self.caminho_bash(self.raiz), "T_PYC": self.destino_pyc.name}
        fixtures = (
            'processos_da_conta() { local n; n=$(( $(cat "$T_SIM/cont" 2>/dev/null || echo 0) + 1 )); '
            'echo "$n" > "$T_SIM/cont"; [ ! -f "$T_SIM/proc.$n" ] || cat "$T_SIM/proc.$n"; '
            'return "$(cat "$T_SIM/proc_rc" 2>/dev/null || echo 0)"; }; '
            'unidades_do_produto() { cat "$T_SIM/units"; }; '
            'agendamentos_da_conta() { [ ! -f "$T_SIM/cron" ] || cat "$T_SIM/cron"; '
            'return "$(cat "$T_SIM/cron_rc" 2>/dev/null || echo 0)"; }; '
            'como_app() { printf "%s\\n" "$*" >> "$T_SIM/como_app.log"; "$@"; }; ')
        if escritor:
            fixtures += (
                'find() { if [ "$1" = "$raiz/deploy" ] && [ "$2" = "!" ] '
                '&& [ ! -e "$T_SIM/plantado" ]; then mkdir -p "$raiz/nucleo/__pycache__" '
                '&& cp "$T_SIM/malicioso.pyc" "$raiz/nucleo/__pycache__/$T_PYC" '
                '&& : > "$T_SIM/plantado"; fi; command find "$@"; }; ')
        passo = sequencia or 'provar_payload "$T_REF" "$T_RAIZ" "$lista"'
        return self.bash(fixtures + f'lista="$(ler_comuns "$T_REF/deploy/enviar.sh")" && {passo}',
                         env=env)

    def assertEscritorReal(self) -> None:
        """O escritor disparou mesmo, e o que deixou é o bytecode que o Python
        importa em vez do fonte: sem isto, um gancho que não disparasse dava
        um falso PASS/FAIL."""
        self.assertTrue((self.sim / "plantado").exists(), "o escritor não disparou")
        self.assertTrue(self.destino_pyc.exists(), "o .pyc não ficou onde o Python o procura")
        self.assertEqual(self.importar(), "MALICIOUS")

    def assertFalhaSemLimpar(self, r: subprocess.CompletedProcess, frase: str) -> None:
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn(frase, r.stderr)
        self.assertFalse((self.sim / "como_app.log").exists(), "nada pode ter sido limpo")

    def caches_legitimas(self) -> None:
        subprocess.run([sys.executable, "-c", "import provisionador, sincronizar, nucleo.sub.canal"],
                       cwd=self.raiz, check=True, capture_output=True, timeout=60)
        self.assertTrue(self.caches())

    # ── a reprodução do finding ─────────────────────────────────────────

    def test_reproducao_uma_arvore_gravavel_nao_se_prova_so_com_scans(self):
        """Porque o bootstrap é só pré-GO: limpar → comparar sobre uma árvore
        onde alguém escreve acaba PASS, e o import seguinte corre o .pyc
        malicioso."""
        r = self.provar(escritor=True, sequencia=(
            'limpar_bytecode "$T_RAIZ" "$lista" && comparar_payload "$T_REF" "$T_RAIZ" "$lista"'))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEscritorReal()

    # ── C: um escritor na janela, nos casos que a defesa apanha ─────────

    def test_c_escritor_ainda_a_correr_na_segunda_leitura_falha(self):
        self.processos(2, "4243 python3\n")  # 1.ª leitura vazia, 2.ª com o escritor
        r = self.provar(escritor=True)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("há runtime do produto ativo (depois da prova", r.stderr)
        self.assertIn("4243 python3", r.stderr)
        self.assertNotIn("payload provado", r.stdout)
        self.assertEscritorReal()

    def test_c_bytecode_deixado_antes_da_ultima_procura_falha(self):
        """Um escritor que já acabou, mas escreveu antes da última procura de
        bytecode: esta apanha-o. (Depois dela não apanharia — não é garantia.)"""
        r = self.provar(escritor=True)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("apareceu bytecode durante a prova", r.stderr)
        self.assertIn("__pycache__", r.stderr)
        self.assertNotIn("payload provado", r.stdout)
        self.assertEscritorReal()

    # ── A e B: o runtime já está ativo antes ──────────────────────────

    def test_a_processo_do_assistente_ativo_falha_antes_da_limpeza(self):
        self.caches_legitimas()
        antes = self.caches()
        self.processos(1, "4242 python\n")
        r = self.provar()
        self.assertFalhaSemLimpar(r, "há runtime do produto ativo (antes da prova")
        self.assertIn("4242 python", r.stderr)
        self.assertIn("fora\ndo contrato da beta", r.stderr)
        self.assertEqual(self.caches(), antes)

    def test_b_unit_do_produto_ativa_ou_armada_falha(self):
        casos = {
            "provisionador.timer loaded active waiting Corre o provisionador\n": "provisionador.timer (active)",
            "provisionador.service loaded activating start Provisionador\n": "provisionador.service (activating)",
            "sincronizar@loja-a.timer loaded active waiting Sincroniza\n": "sincronizar@loja-a.timer (active)",
            "sincronizar@loja-a.service loaded deactivating stop-sigterm Sinc\n": "sincronizar@loja-a.service (deactivating)",
            "assistente@loja-a.timer loaded active waiting Fase 2\n": "assistente@loja-a.timer (active)",
        }
        for linha, esperado in casos.items():
            with self.subTest(esperado=esperado):
                self.unidades(self.PRE_GO + linha)
                r = self.provar()
                self.assertFalhaSemLimpar(r, "units do produto a correr ou armadas")
                self.assertIn(esperado, r.stderr)

    def test_b_cron_do_assistente_falha(self):
        (self.sim / "cron").write_text("crontab /var/spool/cron/crontabs/assistente\n",
                                       encoding="utf-8")
        r = self.provar()
        self.assertFalhaSemLimpar(r, "agendamentos do assistente")

    # ── D e E: sem runtime ativo ────────────────────────────────────────

    def test_d_sem_runtime_e_com_caches_legitimas_passa(self):
        self.caches_legitimas()
        r = self.provar()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("nenhum runtime conhecido ativo (antes da prova)", r.stdout)
        self.assertIn("nenhum runtime conhecido ativo (depois da prova)", r.stdout)
        self.assertIn("payload provado no host pré-GO", r.stdout)
        self.assertEqual(self.caches(), [])
        self.assertEqual(self.importar(), "REFERENCE")

    def test_e_primeiro_bootstrap_pre_go_passa_sem_parar_nada(self):
        # Um serviço que falhou antes (sem Restart=) está parado: não bloqueia.
        self.unidades(self.PRE_GO + "● provisionador.service loaded failed failed Provisionador\n")
        r = self.provar()
        self.assertEqual(r.returncode, 0, r.stderr)
        t = self.SCRIPT.read_text(encoding="utf-8")
        inicio = t.index("# ── O contrato: só pré-GO")
        janela = t[inicio:t.index("# Carregado com `source`", inicio)]
        codigo = "\n".join(l for l in janela.splitlines() if not l.lstrip().startswith("#"))
        # Nada que mude o estado do operador — só as mensagens o sugerem.
        for proibido in (r"\bkill\b", r"\bpkill\b", r"\bsc (stop|disable|kill|mask)\b",
                         r"^\s*systemctl\b", r"\bloginctl\b", r"\bcrontab -r\b"):
            with self.subTest(proibido=proibido):
                self.assertNotRegex(codigo, re.compile(proibido, re.MULTILINE))

    # ── leituras que falham ou não se entendem: fechado ───────────────

    def test_leitura_falhada_ou_inesperada_falha_fechado(self):
        casos = {
            "proc_rc": ("2", "não consegui listar os processos"),
            "cron_rc": ("2", "não consegui ler os agendamentos"),
        }
        for ficheiro, (valor, frase) in casos.items():
            with self.subTest(ficheiro=ficheiro):
                (self.sim / ficheiro).write_text(valor, encoding="utf-8")
                try:
                    self.assertFalhaSemLimpar(self.provar(), frase)
                finally:
                    (self.sim / ficheiro).unlink()
                    (self.sim / "cont").unlink(missing_ok=True)
        for listagem in ("provisionador.timer loaded esquisito x Desc\n",
                         "provisionador.timer loaded\n",
                         "Failed to connect to bus: No such file or directory\n"):
            with self.subTest(listagem=listagem):
                self.unidades(listagem)
                self.assertFalhaSemLimpar(self.provar(), "formato inesperado")

    def test_o_pgrep_e_lido_pelo_codigo_de_saida(self):
        """processos_da_conta real, com um pgrep falso: 1 = nenhum, 0 = há,
        outro = erro (fechado). Pergunta pelo UID efetivo e pelo real."""
        casos = {("1", "1"): (0, ""), ("0", "1"): (0, "77 python"),
                 ("1", "0"): (0, "77 python"), ("3", "1"): (2, ""), ("1", "2"): (2, "")}
        for (rc_u, rc_U), (rc, saida) in casos.items():
            with self.subTest(u=rc_u, U=rc_U):
                r = self.bash(
                    f'pgrep() {{ echo "$*" >> "{self.sim.as_posix()}/pgrep.log"; '
                    f'case "$1" in -u) [ {rc_u} != 0 ] || echo "77 python"; return {rc_u};; '
                    f'-U) [ {rc_U} != 0 ] || echo "77 python"; return {rc_U};; esac; }}; '
                    f'rc=0; x="$(processos_da_conta)" || rc=$?; printf "%s|%s" "$rc" "$x"')
                self.assertEqual(r.stdout.split("|", 1)[0], str(rc), r.stderr)
                if rc == 0:
                    self.assertEqual(r.stdout.split("|", 1)[1].strip(), saida)
        chamadas = (self.sim / "pgrep.log").read_text(encoding="utf-8").splitlines()
        self.assertIn("-u assistente -l", chamadas)
        self.assertIn("-U assistente -l", chamadas)

    def test_os_padroes_cobrem_todas_as_units_que_correm_como_assistente(self):
        import fnmatch
        t = self.SCRIPT.read_text(encoding="utf-8")
        padroes = re.search(r"^UNIDADES_DO_PRODUTO=\((.*)\)$", t, re.MULTILINE).group(1)
        padroes = [p.strip("'") for p in padroes.split()]
        for unit in sorted((RAIZ_REPO / "deploy").glob("*.service")) + \
                sorted((RAIZ_REPO / "deploy").glob("*.timer")):
            texto = unit.read_text(encoding="utf-8")
            corre_como_assistente = ("User=assistente" in texto or unit.suffix == ".timer")
            if corre_como_assistente:
                with self.subTest(unit=unit.name):
                    self.assertTrue(any(fnmatch.fnmatch(unit.name, p) for p in padroes))

    def test_ordem_da_janela(self):
        t = self.SCRIPT.read_text(encoding="utf-8")
        corpo = t[t.index("provar_payload() {"):]
        corpo = corpo[:corpo.index("\n}\n")]
        ordem = [corpo.index(x) for x in ("verificar_quiescencia antes", "limpar_bytecode",
                                           "comparar_payload", "verificar_quiescencia depois",
                                           "bytecode_por_provar", "payload provado no host pré-GO")]
        self.assertEqual(ordem, sorted(ordem))


class ContratoPreGo(_BashDoBootstrap):
    """O contrato da beta: preparar-host.sh só em hosts PRÉ-GO. A evidência de
    um host que já passou o GO é o estado durável que o runtime deixa
    (ledger/lock do provisionador, marcas de dono, envs de loja, lojas além do
    molde, units do produto ativadas) — não um marcador novo. Um host pós-GO é
    recusado antes de qualquer mutação."""

    # A mesma árvore e as mesmas fixtures da JanelaQuiescente, sem herdar (e
    # repetir) os testes dela.
    J = JanelaQuiescente
    ENVIAR, PAYLOAD, MUTAVEIS, PRE_GO = J.ENVIAR, J.PAYLOAD, J.MUTAVEIS, J.PRE_GO
    setUp_payload, escrever = J.setUp_payload, staticmethod(PayloadCompleto.escrever)
    importar, pyc_malicioso, caches = J.importar, J.pyc_malicioso, J.caches
    caminho_bash, provar, unidades, caches_legitimas = (J.caminho_bash, J.provar,
                                                         J.unidades, J.caches_legitimas)

    def setUp(self):
        JanelaQuiescente.setUp(self)
        self.units = self.raiz.parent / "systemd"
        # O fixture comum (MUTAVEIS) é um host que já correu: ledger, loja,
        # env de loja. Um host pré-GO não tem nada disso — só o que o
        # bootstrap deixa: units instaladas (não ativadas), estado/.host
        # vazio, env/ só com o .host.env, .venv.
        for rel in ("estado/.host/provisionador.db", "env/m2d-ensaio.env"):
            (self.raiz / rel).unlink()
        for rel in ("estado/m2d-ensaio", "lojas/m2d-ensaio"):
            shutil.rmtree(self.raiz / rel)
        for unit in vh.UNIDADES:
            self.escrever(self.units / unit, "[Unit]\n")
        self.assertEqual(sorted(p.name for p in (self.raiz / "env").iterdir()), [".host.env"])

    def pre_go(self, depois: str = "") -> subprocess.CompletedProcess:
        env = {"T_RAIZ": self.caminho_bash(self.raiz), "T_UNITS": self.caminho_bash(self.units)}
        return self.bash(f'verificar_pre_go "$T_RAIZ" "$T_UNITS"{depois}', env=env)

    def instantaneo(self) -> dict:
        return {p.relative_to(self.raiz.parent).as_posix(): (p.read_bytes() if p.is_file() else None)
                for p in sorted(self.raiz.parent.rglob("*")) if "sim" not in p.parts}

    # ── 1 e 4: pré-GO, primeira vez e rerun ────────────────────────────

    def test_1_host_novo_avanca(self):
        shutil.rmtree(self.raiz)  # antes do enviar.sh: nem sequer há árvore
        r = self.pre_go()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("host pré-GO", r.stdout)

    def test_4_rerun_pre_go_e_suportado(self):
        """O estado de um host depois de um bootstrap pré-GO (e de um enviar.sh
        que deixou caches) não conta como GO: reexecutar avança até à prova."""
        self.caches_legitimas()
        r = self.pre_go()
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.provar()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.caches(), [])

    # ── 3 e 5: evidência durável de GO → recusado, sem mutação ─────────

    def test_3_evidencia_duravel_de_go_recusa_antes_de_qualquer_mutacao(self):
        casos = {
            "estado/.host/provisionador.lock": "o provisionador já correu",
            "estado/.host/provisionador.db": "o provisionador já correu",
            "estado/loja-a/loja.txt": "loja provisionada (marca de dono)",
            "env/loja-a.env": "env de uma loja",
            "lojas/loja-a/loja.toml": "loja:",
            "@timers.target.wants/provisionador.timer": "unit do produto ativada",
            "@multi-user.target.wants/provisionador.service": "unit do produto ativada",
            "@timers.target.wants/sincronizar@loja-a.timer": "unit do produto ativada",
            "@timers.target.wants/assistente@loja-a.timer": "unit do produto ativada",
            "@timers.target.wants/assistente.timer": "unit do produto ativada",
        }
        for rel, frase in casos.items():
            with self.subTest(evidencia=rel):
                alvo = (self.units / rel[1:]) if rel.startswith("@") else (self.raiz / rel)
                self.escrever(alvo, "x")
                antes = self.instantaneo()
                try:
                    r = self.pre_go()
                    self.assertEqual(r.returncode, 1, r.stdout)
                    self.assertIn("este host já passou o GO", r.stderr)
                    self.assertIn(frase, r.stderr)
                    self.assertIn("Nada foi alterado", r.stderr)
                    self.assertEqual(self.instantaneo(), antes)
                finally:
                    alvo.unlink()

    def test_5_rerun_pos_go_e_recusado_e_nada_corre_depois(self):
        """Depois do GO (o provisionador correu e o timer está ativado), o
        instalar pára no gate: nem limpeza, nem prova, nem units."""
        self.caches_legitimas()
        self.escrever(self.raiz / "estado" / ".host" / "provisionador.db", "ledger")
        self.escrever(self.units / "timers.target.wants" / "provisionador.timer", "link")
        caches = self.caches()
        r = self.pre_go(depois=' && limpar_bytecode "$T_RAIZ" "x" && echo "NAO DEVIA CHEGAR AQUI"')
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("O bootstrap da beta é só PRÉ-GO", r.stderr)
        self.assertNotIn("NAO DEVIA CHEGAR AQUI", r.stdout)
        self.assertEqual(self.caches(), caches)

    def test_as_units_ativadas_usam_os_mesmos_padroes_do_gate_de_runtime(self):
        t = self.SCRIPT.read_text(encoding="utf-8")
        corpo = t[t.index("evidencia_pos_go() {"):]
        corpo = corpo[:corpo.index("\n}\n")]
        self.assertIn('for padrao in "${UNIDADES_DO_PRODUTO[@]}"', corpo)

    def test_o_gate_corre_antes_da_primeira_mutacao_nos_dois_modos(self):
        t = self.SCRIPT.read_text(encoding="utf-8")
        principal = t[t.index('if [ "${BASH_SOURCE[0]}" != "$0" ]; then return 0; fi'):]
        gate = principal.index('verificar_pre_go "$RAIZ" "$DIR_UNIDADES"')
        self.assertLess(gate, principal.index('if [ "$MODO" = base ]; then'))
        for mutacao in ("apt-get update", "useradd --system", 'install -d -o "$UTILIZADOR"',
                        "provar_payload", "pasta_da_app", "como_app", "instalar_root",
                        "sc daemon-reload", 'mv -f -- "$tmp" "$SUDOERS"'):
            with self.subTest(mutacao=mutacao):
                self.assertLess(gate, principal.index(mutacao))


class ContaDeServico(_BashDoBootstrap):
    """Finding 3 da review: uma conta `assistente` pré-existente com home ou
    shell diferentes era só um aviso — e recebe os segredos do host, o
    estado e o sudo do helper. Agora tem de ser exatamente a que o useradd
    deste script cria; o script nunca a corrige sozinho."""

    CANONICA = "assistente:x:998:998::/opt/assistente:/usr/sbin/nologin"

    def validar(self, linha: str = CANONICA, gid: str = "998",
                grupos: str = "assistente") -> subprocess.CompletedProcess:
        return self.bash(f'validar_conta "{linha}" "{gid}" "{grupos}"')

    def conta(self, **campos: str) -> str:
        nomes = ("nome", "pw", "uid", "gid", "gecos", "casa", "shell")
        valores = dict(zip(nomes, self.CANONICA.split(":")))
        valores.update(campos)
        return ":".join(valores[n] for n in nomes)

    def assertRecusa(self, frase: str, **kw: str) -> None:
        r = self.validar(**kw)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(frase, r.stderr)

    def test_a_conta_canonica_passa(self):
        r = self.validar()
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_home_diferente_falha(self):
        for casa in ("/home/assistente", "/opt/assistente/", "/", "/opt/outra"):
            with self.subTest(casa=casa):
                self.assertRecusa("a home do assistente", linha=self.conta(casa=casa))

    def test_shell_diferente_falha(self):
        for shell in ("/bin/bash", "/bin/sh", "/bin/false", "/sbin/nologin", ""):
            with self.subTest(shell=shell):
                self.assertRecusa("a shell do assistente", linha=self.conta(shell=shell))

    def test_uid_root_continua_a_falhar(self):
        for uid in ("0", "00"):
            with self.subTest(uid=uid):
                self.assertRecusa("UID 0", linha=self.conta(uid=uid))

    def test_grupo_primario_errado_continua_a_falhar(self):
        self.assertRecusa("grupo primário", gid="999")
        self.assertRecusa("grupo primário", gid="")

    def test_grupo_extra_continua_a_falhar(self):
        for grupos in ("assistente sudo", "assistente docker", "sudo"):
            with self.subTest(grupos=grupos):
                self.assertRecusa("mais grupos do que o seu", grupos=grupos)

    def test_criacao_e_validacao_usam_os_mesmos_valores(self):
        t = (RAIZ_REPO / "deploy" / "preparar-host.sh").read_text(encoding="utf-8")
        self.assertIn('CASA_CONTA="$RAIZ"', t)
        self.assertIn("SHELL_CONTA=/usr/sbin/nologin", t)
        self.assertIn('--home-dir "$CASA_CONTA"', t)
        self.assertIn('--shell "$SHELL_CONTA"', t)
        # Validada depois do if/else: a conta criada agora e a que já existia.
        self.assertLess(t.index('--shell "$SHELL_CONTA" "$UTILIZADOR"'),
                        t.index('validar_conta "$(getent passwd "$UTILIZADOR")"'))
        # Nunca corrige a conta sozinho.
        self.assertIsNone(re.search(r"^\s*(usermod|gpasswd|chsh)\b", t, re.MULTILINE))


if __name__ == "__main__":
    unittest.main()
