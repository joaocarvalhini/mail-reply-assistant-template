#!/usr/bin/env python3
"""Preflight read-only de um host de provisionamento (ensaio M2-D).

Como root, SEMPRE a partir da cópia root-owned (runbook D.3.0), nunca da
que está em /opt/assistente/deploy — essa o `assistente` pode reescrever:

    python3 -I /root/mra-bootstrap/deploy/verificar_host.py pre
    python3 -I /root/mra-bootstrap/deploy/verificar_host.py pre --rede
    python3 -I /root/mra-bootstrap/deploy/verificar_host.py pos --loja <slug>
    python3 -I /root/mra-bootstrap/deploy/verificar_host.py pos --loja <slug> \\
        --contrato-env LOJA_DIR,REGIME,DRY_RUN,AGENT_TOKEN,AGENTE_URL

Os gates do runbook (docs/template/como-preparar-um-host.md) passados a
código: `pre` antes de ativar o provisionador.timer, `pos` depois do
provisioning da loja de teste. Uma linha por verificação:
`PASS|FAIL|WARN|INFO <id> <mensagem>`; exit 0 sem FAIL, 1 com algum FAIL,
2 para uso inválido ou plataforma que não é Linux.

O que isto NUNCA faz, por construção:

  - escrever: nenhum ficheiro, nenhum bytecode (`dont_write_bytecode`, e
    o python do venv corre com `-B`);
  - abrir bases SQLite: cada base tem um único módulo dono do seu SQL
    (gate SqlNumSitioSo do test_assistente.py) e este script não é um
    deles. Existência e modos do ledger e das bases verificam-se aqui (é
    filesystem); o conteúdo e a integridade ficam nos snippets G5/G9 do
    runbook;
  - mudar o sistema: os subprocessos passam por uma allowlist de leitura
    (`systemctl is-enabled|is-active|show|--version|--failed`, `journalctl`,
    `timedatectl show`, o python do venv com `-I -B -c`); não há sudo, nem
    enable/start/restart;
  - executar ou importar como root código que o `assistente` controla: o
    venv inteiro é dele, por isso o python do venv só corre como ele
    (`runuser -u assistente --`, em modo isolado `-I`, com ambiente mínimo
    e cwd `/`); da árvore só se leem bytes (comparações, `ast.parse`), e o
    script recusa correr como root a partir de dentro dela;
  - falar com a rede sem `--rede`. Com `--rede`: DNS, TLS verificado e um
    POST ao claim SEM Authorization, à espera de 401 (o Worker recusa antes
    de ler ou escrever o que quer que seja);
  - imprimir segredos: os tokens são lidos para memória para serem
    comparados, e só saem booleanos e contagens.

Só stdlib, e sintaxe que corre no python3 do sistema antes de haver venv:
é assim que diz «Python < 3.12» em vez de rebentar.

O contrato do env da loja NÃO está fixo aqui: as chaves (`CHAVES_ENV`) são
lidas do `provisionador.py` instalado, por `ast` — sem o importar nem
executar. O contrato é o do código que corre no host, não uma
cópia que diverge quando esse código muda (M2-E Pass 2 acrescenta
AGENTE_URL). As regras de forma (token, URL, slug) são duplicadas porque o
provisionador importa httpx e não se pode importar antes do venv; o
test_verificar_host.py prova a paridade com o original.
"""

from __future__ import annotations

import argparse
import ast
import os
import re
import stat
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlparse

sys.dont_write_bytecode = True

# ─────────────────────────────────────────────────────────────────────────────
# Regras de forma — paridade com provisionador.py e nucleo/config.py
# (provada em test_verificar_host.py)
# ─────────────────────────────────────────────────────────────────────────────

TOKEN_CHARS = 43
_TOKEN_FORMA = re.compile(r"[A-Za-z0-9_-]{43,}")
SLUG_TECNICO = re.compile(r"[a-z0-9][a-z0-9._-]{0,30}[a-z0-9]")


def token_valido(valor: str) -> bool:
    return len(valor) == TOKEN_CHARS and _TOKEN_FORMA.fullmatch(valor) is not None


def url_utilizavel(url: str) -> Optional[str]:
    """A mesma regra de provisionador._url_utilizavel: https, hostname, sem
    userinfo/query/fragment, path vazio ou `/`, port opcional."""
    try:
        p = urlparse(url.strip())
        port = p.port
    except ValueError:
        return None
    if p.scheme != "https" or not p.hostname:
        return None
    if p.username is not None or p.password is not None:
        return None
    if p.query or p.fragment or p.path not in ("", "/"):
        return None
    return f"https://{p.hostname}" + (f":{port}" if port else "")


def slug_valido(nome: str) -> bool:
    return bool(nome) and SLUG_TECNICO.fullmatch(nome) is not None


# ─────────────────────────────────────────────────────────────────────────────
# O que o host deve ter (layout do runbook, secção D.2)
# ─────────────────────────────────────────────────────────────────────────────

RAIZ_PADRAO = Path("/opt/assistente")
UTILIZADOR = "assistente"
UNIDADES = ("provisionador.service", "provisionador.timer",
            "sincronizar@.service", "sincronizar@.timer")
HELPER = Path("/usr/local/libexec/mail-reply-assistant/ativar-sincronizar")
SUDOERS_ESPERADO = (
    "assistente ALL=(root) NOPASSWD: "
    "/usr/local/libexec/mail-reply-assistant/ativar-sincronizar")
CODIGO = ("provisionador.py", "nucleo/livro.py", "nucleo/config.py",
          "admissao", "descoberta", "lojas/exemplo/loja.toml",
          "requirements.txt", "deploy/ativar-sincronizar.sh")
# Nunca deviam estar num host (a allowlist do enviar.sh não os envia): se
# estão, vieram de um deploy antigo e podem ser de outro cliente.
RESTOS = ("docs", "website", "documentos")
TIMERS_FASE2 = ("assistente", "assistente-aquecer", "assistente-perguntas",
                "assistente-ciclo", "assistente-manutencao")
PYTHON_MINIMO = (3, 12)
SYSTEMD_MINIMO = 244


# ─────────────────────────────────────────────────────────────────────────────
# Relatório
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class Relatorio:
    linhas: list = field(default_factory=list)

    def _add(self, nivel: str, ident: str, msg: str) -> None:
        self.linhas.append((nivel, ident, msg))

    def ok(self, ident: str, msg: str) -> None:
        self._add("PASS", ident, msg)

    def falha(self, ident: str, msg: str) -> None:
        self._add("FAIL", ident, msg)

    def aviso(self, ident: str, msg: str) -> None:
        self._add("WARN", ident, msg)

    def info(self, ident: str, msg: str) -> None:
        self._add("INFO", ident, msg)

    def verificar(self, cond: bool, ident: str, ok: str, ko: str) -> bool:
        (self.ok if cond else self.falha)(ident, ok if cond else ko)
        return cond

    @property
    def falhou(self) -> bool:
        return any(n == "FAIL" for n, _, _ in self.linhas)

    def texto(self) -> str:
        return "\n".join(f"{n:<4}  {i:<22} {m}" for n, i, m in self.linhas)


# ─────────────────────────────────────────────────────────────────────────────
# Subprocessos — só leitura, por allowlist
# ─────────────────────────────────────────────────────────────────────────────

_SYSTEMCTL_LEITURA = {"is-enabled", "is-active", "show", "--version"}
# O python do venv: modo isolado (-I: sem PYTHONPATH/PYTHONHOME, sem
# user-site, sem cwd no sys.path), sem bytecode, só `-c`.
_PYTHON_ISOLADO = ["-I", "-B", "-c"]
# Os subprocessos não herdam o ambiente de quem chama (PYTHONPATH, LD_*…).
AMBIENTE_MINIMO = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C",
                   "PYTHONDONTWRITEBYTECODE": "1"}


def _python_venv_isolado(resto: list) -> bool:
    return len(resto) == 4 and resto[:3] == _PYTHON_ISOLADO


def comando_permitido(argv: list, python_venv: Optional[str] = None,
                      root: bool = False) -> bool:
    """A allowlist. Tudo o que não está aqui é recusado antes de correr.
    Com `root`, o python do venv — código que o `assistente` pode reescrever
    — só passa embrulhado em `runuser -u assistente --`."""
    if not argv:
        return False
    exe, resto = argv[0], argv[1:]
    if exe == "systemctl":
        if resto[:1] == ["--failed"]:
            return all(a in ("--failed", "--no-legend", "--plain") for a in resto)
        return bool(resto) and resto[0] in _SYSTEMCTL_LEITURA
    if exe == "journalctl":
        proibidas = {"--rotate", "--vacuum-size", "--vacuum-time",
                     "--vacuum-files", "--flush", "--sync", "--relinquish-var",
                     "--smart-relinquish-var", "--setup-keys", "--update-catalog"}
        return not any(a.split("=", 1)[0] in proibidas for a in resto)
    if exe == "timedatectl":
        return resto[:1] == ["show"]
    if exe == "runuser":
        return (python_venv is not None
                and resto[:4] == ["-u", UTILIZADOR, "--", python_venv]
                and _python_venv_isolado(resto[4:]))
    if python_venv is not None and exe == python_venv:
        return not root and _python_venv_isolado(resto)
    return False


def comando_python_venv(amb: "Ambiente", codigo: str) -> Optional[list]:
    """O argv para correr `codigo` no python do venv, SEMPRE como
    `assistente`: como root desce privilégios com runuser; como o próprio
    `assistente` corre direto; como outro utilizador não corre (None) —
    seria dar-lhe código que o `assistente` escreve."""
    base = [amb.python_venv, *_PYTHON_ISOLADO, codigo]
    if amb.euid == 0:
        return ["runuser", "-u", UTILIZADOR, "--", *base]
    uid = amb.uid_de(UTILIZADOR)
    if uid is not None and amb.euid == uid:
        return base
    return None


def correr_real(argv: list, python_venv: Optional[str] = None,
                root: bool = False) -> tuple:
    if not comando_permitido(argv, python_venv, root):
        raise PermissionError(f"comando fora da allowlist: {argv[0]}")
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=60,
                           env=dict(AMBIENTE_MINIMO), cwd="/", errors="replace")
    except (OSError, subprocess.SubprocessError) as e:
        return 127, f"{type(e).__name__}"
    return r.returncode, r.stdout


# ─────────────────────────────────────────────────────────────────────────────
# O ambiente (injetável nos testes)
# ─────────────────────────────────────────────────────────────────────────────


def _uid_de(nome: str) -> Optional[int]:
    try:
        import pwd
        return pwd.getpwnam(nome).pw_uid
    except (ImportError, KeyError):
        return None


@dataclass
class Ambiente:
    raiz: Path = RAIZ_PADRAO
    unidades: Path = Path("/etc/systemd/system")
    helper: Path = HELPER
    helper_ate: Path = Path("/usr")
    sudoers: Path = Path("/etc/sudoers")
    sudoers_d: Path = Path("/etc/sudoers.d")
    os_release: Path = Path("/etc/os-release")
    correr: Callable = correr_real
    lstat: Callable = os.lstat
    uid_de: Callable = _uid_de
    euid: int = field(default_factory=lambda: getattr(os, "geteuid", lambda: -1)())

    @property
    def python_venv(self) -> str:
        return str(self.raiz / ".venv" / "bin" / "python")

    def run(self, argv: list) -> tuple:
        root = self.euid == 0
        if self.correr is correr_real:
            return correr_real(argv, self.python_venv, root)
        if not comando_permitido(argv, self.python_venv, root):
            raise PermissionError(f"comando fora da allowlist: {argv[0]}")
        return self.correr(argv)


# ─────────────────────────────────────────────────────────────────────────────
# Leituras
# ─────────────────────────────────────────────────────────────────────────────


def ler_env(caminho: Path) -> tuple:
    """(linhas_brutas, {chave: valor}) sem interpretar mais do que o
    necessário: comentários e vazias ignorados, `export ` aceite, aspas
    envolventes retiradas. Os valores nunca saem desta função para output."""
    brutas = caminho.read_text(encoding="utf-8").splitlines()
    valores: dict = {}
    for linha in brutas:
        base = linha.strip()
        if not base or base.startswith("#") or "=" not in base:
            continue
        if base.startswith("export "):
            base = base[7:].lstrip()
        chave, valor = base.split("=", 1)
        valor = valor.strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
            valor = valor[1:-1]
        valores[chave.strip()] = valor
    return brutas, valores


def _chave_da_linha(linha: str) -> str:
    base = linha.strip()
    if base.startswith("export "):
        base = base[7:].lstrip()
    return base.split("=", 1)[0].strip() if "=" in base else ""


def _atribuicao(arvore: ast.Module, nome: str) -> Optional[ast.expr]:
    for no in arvore.body:
        if isinstance(no, ast.Assign):
            for alvo in no.targets:
                if isinstance(alvo, ast.Name) and alvo.id == nome:
                    return no.value
        if (isinstance(no, ast.AnnAssign) and isinstance(no.target, ast.Name)
                and no.target.id == nome and no.value is not None):
            return no.value
    return None


def _modulo(raiz: Path, caminho: str) -> ast.Module:
    return ast.parse((raiz / caminho).read_text(encoding="utf-8"))


def contrato_env(raiz: Path) -> tuple:
    """`CHAVES_ENV` do provisionador.py instalado, por ast (sem executar)."""
    valor = _atribuicao(_modulo(raiz, "provisionador.py"), "CHAVES_ENV")
    if valor is None:
        raise ValueError("CHAVES_ENV não encontrado em provisionador.py")
    chaves = ast.literal_eval(valor)
    if not (isinstance(chaves, tuple) and chaves
            and all(isinstance(c, str) for c in chaves)):
        raise ValueError("CHAVES_ENV não é um tuplo de strings")
    return chaves


def _user_da_unit(caminho: Path) -> Optional[str]:
    try:
        for linha in caminho.read_text(encoding="utf-8").splitlines():
            if linha.startswith("User="):
                return linha[5:].strip()
    except OSError:
        return None
    return None


def _modo(st) -> int:  # noqa: ANN001
    return stat.S_IMODE(st.st_mode)


# ─────────────────────────────────────────────────────────────────────────────
# Verificações partilhadas
# ─────────────────────────────────────────────────────────────────────────────


def verificar_ficheiro_secreto(rel: Relatorio, amb: Ambiente, ident: str,
                               caminho: Path, uid: Optional[int]) -> bool:
    """Existe, é regular, não é symlink, dono `assistente`, modo 600."""
    try:
        st = amb.lstat(caminho)
    except OSError:
        rel.falha(ident, f"{caminho} em falta")
        return False
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
        rel.falha(ident, f"{caminho} não é um ficheiro regular (ou é symlink)")
        return False
    ok = rel.verificar(uid is not None and st.st_uid == uid, ident,
                       f"{caminho} pertence a {UTILIZADOR}",
                       f"{caminho} não pertence a {UTILIZADOR}")
    ok &= rel.verificar(_modo(st) == 0o600, ident, f"{caminho} com modo 600",
                        f"{caminho} com modo {_modo(st):o}, devia ser 600")
    return ok


def verificar_seg01(rel: Relatorio, amb: Ambiente) -> None:
    """SEG-01 (runbook M.1): com o mesmo UID, o runtime da loja consegue
    abrir o env/.host.env. Não é corrigível aqui: é uma decisão humana."""
    unit = amb.unidades / "sincronizar@.service"
    user = _user_da_unit(unit) or _user_da_unit(
        amb.raiz / "deploy" / "sincronizar@.service")
    host_env = amb.raiz / "env" / ".host.env"
    uid_runtime = amb.uid_de(user) if user else None
    try:
        dono = amb.lstat(host_env).st_uid
    except OSError:
        rel.info("seg01", "env/.host.env em falta — SEG-01 por avaliar")
        return
    if uid_runtime is not None and dono == uid_runtime:
        rel.aviso("seg01", f"SEG-01: env/.host.env pertence a '{user}', o mesmo "
                  "UID do runtime sincronizar@ — o runtime da loja consegue "
                  "abrir o HOST_TOKEN. Exige a decisão G0 registada.")
    else:
        rel.info("seg01", "env/.host.env e o runtime sincronizar@ com UIDs "
                 "diferentes")


def verificar_cadeia_helper(rel: Relatorio, amb: Ambiente) -> None:
    """O mesmo pre-check que o provisionador faz antes do sudo (lstat do
    helper e dos pais até /usr): sem symlinks, root, sem escrita g/o."""
    cadeia = [amb.helper]
    for pai in amb.helper.parents:
        cadeia.append(pai)
        if pai == amb.helper_ate or pai.parent == pai:
            break
    for i, comp in enumerate(cadeia):
        try:
            st = amb.lstat(comp)
        except OSError:
            rel.falha("helper", f"{comp} em falta (o bootstrap D.3.5 não correu)")
            return
        if stat.S_ISLNK(st.st_mode):
            rel.falha("helper", f"{comp} é um symlink")
            return
        if i == 0 and not stat.S_ISREG(st.st_mode):
            rel.falha("helper", f"{comp} não é um ficheiro regular")
            return
        if i > 0 and not stat.S_ISDIR(st.st_mode):
            rel.falha("helper", f"{comp} não é um diretório")
            return
        if st.st_uid != 0:
            rel.falha("helper", f"{comp} não pertence a root")
            return
        if st.st_mode & 0o022:
            rel.falha("helper", f"{comp} é escrito por group/other")
            return
    rel.ok("helper", "cadeia do helper root-owned, sem symlinks nem escrita g/o")
    original = amb.raiz / "deploy" / "ativar-sincronizar.sh"
    try:
        igual = amb.helper.read_bytes() == original.read_bytes()
    except OSError:
        rel.falha("helper", "não consegui comparar com deploy/ativar-sincronizar.sh")
        return
    rel.verificar(igual, "helper", "helper igual a deploy/ativar-sincronizar.sh",
                  "helper diferente de deploy/ativar-sincronizar.sh")


def _systemctl(amb: Ambiente, *args: str) -> str:
    _, saida = amb.run(["systemctl", *args])
    return saida.strip()


def _propriedades(amb: Ambiente, unit: str, *props: str) -> dict:
    argv = ["show", unit]
    for p in props:
        argv += ["-p", p]
    valores = {}
    for linha in _systemctl(amb, *argv).splitlines():
        if "=" in linha:
            k, v = linha.split("=", 1)
            valores[k] = v
    return valores


# ─────────────────────────────────────────────────────────────────────────────
# pre — antes de ativar o provisionador.timer
# ─────────────────────────────────────────────────────────────────────────────


def verificar_pre(amb: Ambiente, rede: bool = False) -> Relatorio:
    rel = Relatorio()
    raiz = amb.raiz

    try:
        for linha in amb.os_release.read_text(encoding="utf-8").splitlines():
            if linha.startswith("PRETTY_NAME="):
                rel.info("so", linha.split("=", 1)[1].strip('"'))
    except OSError:
        rel.aviso("so", f"{amb.os_release} ilegível")

    uid = amb.uid_de(UTILIZADOR)
    rel.verificar(uid is not None, "utilizador", f"utilizador {UTILIZADOR} existe",
                  f"utilizador {UTILIZADOR} não existe (D.3.1)")

    try:
        st = amb.lstat(raiz)
        rel.verificar(stat.S_ISDIR(st.st_mode) and not stat.S_ISLNK(st.st_mode),
                      "arvore", f"{raiz} é um diretório", f"{raiz} não é um diretório")
        rel.verificar(uid is not None and st.st_uid == uid, "arvore",
                      f"{raiz} pertence a {UTILIZADOR}",
                      f"{raiz} não pertence a {UTILIZADOR}")
        rel.verificar(not st.st_mode & 0o002, "arvore", f"{raiz} sem escrita por other",
                      f"{raiz} escrito por other")
    except OSError:
        rel.falha("arvore", f"{raiz} em falta (D.3.1/D.3.2)")
        return rel

    for rel_path in CODIGO:
        caminho = raiz / rel_path
        rel.verificar(caminho.exists(), "codigo", f"{rel_path}",
                      f"{rel_path} em falta (o enviar.sh não correu?)")
    for resto in RESTOS:
        if (raiz / resto).exists():
            rel.aviso("restos", f"{resto}/ presente: não faz parte do envio e pode "
                      "ter dados de outro cliente — rever antes do ensaio")

    # Python do venv
    py = Path(amb.python_venv)
    versao = comando_python_venv(
        amb, "import sys, sqlite3; "
        "print('%d.%d' % sys.version_info[:2], sqlite3.sqlite_version)")
    if not py.exists():
        rel.falha("python", f"{py} em falta (D.3.3)")
    elif versao is None:
        rel.falha("python", f"o python do venv só corre como {UTILIZADOR}: "
                  "correr este preflight como root (desce privilégios) ou como "
                  f"{UTILIZADOR}")
    else:
        rc, saida = amb.run(versao)
        partes = saida.split()
        if rc != 0 or len(partes) != 2:
            rel.falha("python", "o python do venv não arranca")
        else:
            versao = tuple(int(x) for x in partes[0].split("."))
            rel.verificar(versao >= PYTHON_MINIMO, "python",
                          f"python do venv {partes[0]}",
                          f"python do venv {partes[0]} < 3.12")
            rel.info("sqlite", f"sqlite {partes[1]}")
        rc, _ = amb.run(comando_python_venv(amb, "import httpx, dotenv, anthropic, msal"))
        rel.verificar(rc == 0, "dependencias", "requirements importáveis no venv",
                      "requirements por instalar no venv (D.3.3)")

    rc, saida = amb.run(["systemctl", "--version"])
    m = re.match(r"systemd (\d+)", saida)
    if rc != 0 or not m:
        rel.falha("systemd", "systemctl indisponível")
    else:
        rel.verificar(int(m.group(1)) >= SYSTEMD_MINIMO, "systemd",
                      f"systemd {m.group(1)}", f"systemd {m.group(1)} < {SYSTEMD_MINIMO}")

    rc, saida = amb.run(["timedatectl", "show", "-p", "NTPSynchronized", "--value"])
    if saida.strip() == "yes":
        rel.ok("ntp", "relógio sincronizado")
    else:
        rel.aviso("ntp", "relógio NÃO sincronizado (C8)")

    # env/ e env/.host.env
    env_dir = raiz / "env"
    try:
        modo = _modo(amb.lstat(env_dir))
        if modo != 0o700:
            rel.aviso("env", f"env/ com modo {modo:o}, o runbook pede 700")
    except OSError:
        rel.falha("env", "env/ em falta (D.3.4)")
    host_env = env_dir / ".host.env"
    if verificar_ficheiro_secreto(rel, amb, "host_env", host_env, uid):
        _verificar_valores_host_env(rel, host_env)

    # Units instaladas = deploy/
    for unit in UNIDADES:
        instalada, original = amb.unidades / unit, raiz / "deploy" / unit
        try:
            igual = instalada.read_bytes() == original.read_bytes()
        except OSError:
            rel.falha("units", f"{unit} por instalar (D.3.7)")
            continue
        rel.verificar(igual, "units", f"{unit} instalada e igual a deploy/",
                      f"{unit} instalada difere de deploy/ (reinstalar)")

    verificar_cadeia_helper(rel, amb)
    _verificar_sudoers(rel, amb)
    verificar_seg01(rel, amb)

    for unit in ("provisionador.timer",):
        rel.info("estado", f"{unit}: {_systemctl(amb, 'is-enabled', unit) or '?'}"
                 f" / {_systemctl(amb, 'is-active', unit) or '?'}")

    if rede:
        verificar_rede(rel, host_env)
    else:
        rel.info("rede", "sem --rede: nenhuma chamada remota feita")
    return rel


def _verificar_valores_host_env(rel: Relatorio, host_env: Path) -> None:
    try:
        _, valores = ler_env(host_env)
    except (OSError, UnicodeError) as e:
        rel.falha("host_env", f"env/.host.env ilegível ({type(e).__name__})")
        return
    rel.verificar(token_valido(valores.get("HOST_TOKEN", "")), "host_env",
                  "HOST_TOKEN presente e com a forma", "HOST_TOKEN em falta ou fora da forma")
    rel.verificar(url_utilizavel(valores.get("AGENTE_URL", "")) is not None, "host_env",
                  "AGENTE_URL https pura", "AGENTE_URL em falta ou fora da forma")
    rel.verificar("AGENT_TOKEN" not in valores, "host_env",
                  "sem AGENT_TOKEN no env do host", "AGENT_TOKEN no env do host")


def _verificar_sudoers(rel: Relatorio, amb: Ambiente) -> None:
    if amb.euid != 0:
        rel.info("sudoers", "não sou root: sudoers por verificar "
                 "(correr `sudo -l -U assistente`)")
        return
    ficheiros = [amb.sudoers]
    if amb.sudoers_d.is_dir():
        # O sudo ignora ficheiros de sudoers.d com '.' ou terminados em '~'.
        ficheiros += sorted(p for p in amb.sudoers_d.iterdir()
                            if "." not in p.name and not p.name.endswith("~"))
    regras = []
    for f in ficheiros:
        try:
            for linha in f.read_text(encoding="utf-8").splitlines():
                base = " ".join(linha.split())
                if base and not base.startswith("#") and re.search(r"\bassistente\b", base):
                    regras.append(base)
        except (OSError, UnicodeError):
            rel.aviso("sudoers", f"{f} ilegível")
    if regras == [SUDOERS_ESPERADO]:
        rel.ok("sudoers", "assistente só pode correr o helper (heurística; "
               "confirmar com `sudo -l -U assistente`)")
    elif SUDOERS_ESPERADO not in regras:
        rel.falha("sudoers", "falta a regra do helper para assistente (D.3.6)")
    else:
        rel.aviso("sudoers", f"{len(regras) - 1} regra(s) além da do helper "
                  "mencionam assistente — rever com `sudo -l -U assistente`")


def verificar_rede(rel: Relatorio, host_env: Path) -> None:
    """Só com --rede. DNS, TLS verificado e o claim SEM Authorization: o
    Worker responde 401 JSON antes de ler ou escrever o que quer que seja.
    O HOST_TOKEN nunca é enviado daqui."""
    import http.client
    import socket
    import ssl

    try:
        _, valores = ler_env(host_env)
    except (OSError, UnicodeError):
        rel.falha("rede", "sem env/.host.env não sei o AGENTE_URL")
        return
    base = url_utilizavel(valores.get("AGENTE_URL", ""))
    if base is None:
        rel.falha("rede", "AGENTE_URL fora da forma")
        return
    p = urlparse(base)
    host, porto = p.hostname or "", p.port or 443
    try:
        socket.getaddrinfo(host, porto, proto=socket.IPPROTO_TCP)
        rel.ok("rede_dns", f"{host} resolve")
    except OSError as e:
        rel.falha("rede_dns", f"{host} não resolve ({type(e).__name__})")
        return
    contexto = ssl.create_default_context()
    conn = http.client.HTTPSConnection(host, porto, timeout=15, context=contexto)
    try:
        conn.request("POST", "/v1/provisioning/claim", body=b"",
                     headers={"Content-Length": "0"})
        r = conn.getresponse()
        tipo = r.getheader("Content-Type", "") or ""
        r.read(4096)  # descartado: não se imprime o corpo
    except ssl.SSLError as e:
        rel.falha("rede_tls", f"TLS falhou ({type(e).__name__})")
        return
    except OSError as e:
        rel.falha("rede_http", f"sem resposta ({type(e).__name__})")
        return
    finally:
        conn.close()
    rel.ok("rede_tls", "TLS verificado")
    rel.verificar(r.status == 401 and tipo.startswith("application/json"),
                  "rede_rota", "claim sem credencial → 401 JSON (rota e Worker certos)",
                  f"claim sem credencial → {r.status} {tipo or '(sem tipo)'}; "
                  "esperado 401 JSON (runbook J: control plane / rota)")


# ─────────────────────────────────────────────────────────────────────────────
# pos — depois do provisioning da loja de teste
# ─────────────────────────────────────────────────────────────────────────────


def verificar_pos(amb: Ambiente, slug: str,
                  contrato_pedido: Optional[tuple] = None) -> Relatorio:
    rel = Relatorio()
    raiz = amb.raiz
    uid = amb.uid_de(UTILIZADOR)

    # O contrato vem do código instalado.
    try:
        contrato = contrato_env(raiz)
        rel.info("contrato", "CHAVES_ENV do provisionador.py instalado: "
                 + ",".join(contrato))
    except (OSError, SyntaxError, ValueError) as e:
        rel.falha("contrato", f"não consegui ler CHAVES_ENV ({e})")
        return rel
    if contrato_pedido is not None:
        rel.verificar(contrato == contrato_pedido, "contrato",
                      "contrato do código = contrato pedido",
                      "contrato do código ≠ contrato pedido "
                      f"({','.join(contrato_pedido)})")

    host_env = raiz / "env" / ".host.env"
    try:
        _, host = ler_env(host_env)
    except (OSError, UnicodeError):
        host = {}
        rel.falha("host_env", "env/.host.env ilegível")
    host_token = host.get("HOST_TOKEN", "")

    env_loja = raiz / "env" / f"{slug}.env"
    agent_token = ""
    if verificar_ficheiro_secreto(rel, amb, "env_loja", env_loja, uid):
        try:
            texto = env_loja.read_text(encoding="utf-8")
            brutas, loja = ler_env(env_loja)
        except (OSError, UnicodeError) as e:
            rel.falha("env_loja", f"env da loja ilegível ({type(e).__name__})")
            brutas, loja, texto = [], {}, ""
        topo = [_chave_da_linha(l) for l in brutas[:len(contrato)]]
        rel.verificar(topo == list(contrato), "env_loja",
                      f"as {len(contrato)} chaves do contrato no topo, por ordem",
                      "topo do env ≠ contrato: " + ",".join(k or "?" for k in topo))
        agent_token = loja.get("AGENT_TOKEN", "")
        _verificar_valores_loja(rel, slug, contrato, loja, host)
        rel.verificar("HOST_TOKEN" not in loja
                      and not (host_token and host_token in texto),
                      "tokens", "HOST_TOKEN ausente do env da loja",
                      "HOST_TOKEN no env da loja")
    if agent_token:
        rel.verificar(agent_token != host_token, "tokens",
                      "AGENT_TOKEN ≠ HOST_TOKEN", "AGENT_TOKEN igual ao HOST_TOKEN")
        try:
            no_host = "AGENT_TOKEN" in host or agent_token in host_env.read_text(
                encoding="utf-8")
        except (OSError, UnicodeError):
            no_host = False
        rel.verificar(not no_host, "tokens", "AGENT_TOKEN ausente do env do host",
                      "AGENT_TOKEN no env do host")
        outros = 0
        for p in sorted((raiz / "env").glob("*.env")):
            if p.name in (f"{slug}.env", ".host.env"):
                continue
            try:
                outros += agent_token in p.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                rel.aviso("tokens", f"env/{p.name} ilegível")
        rel.verificar(outros == 0, "tokens", "AGENT_TOKEN só no env desta loja",
                      f"AGENT_TOKEN presente em {outros} env(s) de outra(s) loja(s)")

    # Temps órfãos da escrita atómica (`.<nome>.tmp-*`).
    orfaos = 0
    for pasta in (raiz / "env", raiz / "estado" / slug, raiz / "lojas" / slug):
        if pasta.is_dir():
            orfaos += sum(1 for _ in pasta.rglob(".*.tmp-*"))
    rel.verificar(orfaos == 0, "atomico", "nenhum temp órfão de escrita atómica",
                  f"{orfaos} temp(s) órfão(s) .*.tmp-*")

    # Marca de dono: bytes exatos.
    marca = raiz / "estado" / slug / "loja.txt"
    esperado = f"lojas/{slug}\n".encode("utf-8")
    try:
        bytes_marca = marca.read_bytes()
        rel.verificar(bytes_marca == esperado, "dono",
                      f"loja.txt = {esperado!r}", f"loja.txt ≠ {esperado!r}")
    except OSError:
        rel.falha("dono", "estado/<slug>/loja.txt em falta")

    rel.verificar((raiz / "lojas" / slug / "loja.toml").is_file(), "lojas",
                  "lojas/<slug>/loja.toml presente", "lojas/<slug>/loja.toml em falta")

    for nome in ("assistente.db", "descoberta.db"):
        rel.verificar((raiz / "estado" / slug / nome).is_file(), "bases",
                      f"{nome} presente", f"{nome} em falta")
    rel.info("bases", "conteúdo e integridade das bases e do ledger: snippets "
             "G5/G9 do runbook (este script não abre bases)")

    verificar_ledger(rel, amb, slug)
    _verificar_systemd_pos(rel, amb, slug)
    verificar_journal(rel, amb, slug, host_token, agent_token)
    verificar_seg01(rel, amb)
    return rel


def _verificar_valores_loja(rel: Relatorio, slug: str, contrato: tuple,
                            loja: dict, host: dict) -> None:
    esperados = {"LOJA_DIR": f"lojas/{slug}", "REGIME": "ensaio", "DRY_RUN": "true"}
    for chave in contrato:
        valor = loja.get(chave)
        if chave in esperados:
            rel.verificar(valor == esperados[chave], "env_loja",
                          f"{chave}={esperados[chave]}",
                          f"{chave} em falta ou ≠ {esperados[chave]}")
        elif chave == "AGENT_TOKEN":
            rel.verificar(token_valido(valor or ""), "env_loja",
                          "AGENT_TOKEN com a forma", "AGENT_TOKEN em falta ou fora da forma")
        elif chave == "AGENTE_URL":
            base = url_utilizavel(valor or "")
            if rel.verificar(base is not None, "env_loja", "AGENTE_URL https pura",
                             "AGENTE_URL em falta ou fora da forma"):
                if base != url_utilizavel(host.get("AGENTE_URL", "")):
                    rel.aviso("env_loja", "AGENTE_URL da loja ≠ AGENTE_URL do host")
        else:
            rel.info("env_loja", f"{chave}: no contrato, valor não verificado aqui")


def verificar_ledger(rel: Relatorio, amb: Ambiente, slug: str) -> None:
    """Só o que é filesystem: o ledger existe, é regular, modo 600, e a
    pasta estado/.host modo 700. O que está lá dentro é do nucleo/livro.py."""
    caminho = amb.raiz / "estado" / ".host" / "provisionador.db"
    try:
        st_db = amb.lstat(caminho)
        modo_dir = _modo(amb.lstat(caminho.parent))
    except OSError:
        rel.falha("ledger", "estado/.host/provisionador.db em falta")
        return
    rel.verificar(stat.S_ISREG(st_db.st_mode) and not stat.S_ISLNK(st_db.st_mode),
                  "ledger", "ledger é um ficheiro regular",
                  "ledger não é um ficheiro regular (ou é symlink)")
    rel.verificar(_modo(st_db) == 0o600, "ledger", "ledger com modo 600",
                  f"ledger com modo {_modo(st_db):o}")
    rel.verificar(modo_dir == 0o700, "ledger", "estado/.host com modo 700",
                  f"estado/.host com modo {modo_dir:o}")


def _verificar_systemd_pos(rel: Relatorio, amb: Ambiente, slug: str) -> None:
    for unit in ("provisionador.timer", f"sincronizar@{slug}.timer"):
        rel.verificar(_systemctl(amb, "is-enabled", unit) == "enabled", "systemd",
                      f"{unit} enabled", f"{unit} não está enabled")
        rel.verificar(_systemctl(amb, "is-active", unit) == "active", "systemd",
                      f"{unit} active", f"{unit} não está active")
    falhadas = [l.split()[0] for l in
                _systemctl(amb, "--failed", "--no-legend", "--plain").splitlines()
                if l.strip()]
    rel.verificar(not falhadas, "systemd", "nenhuma unit falhada",
                  "units falhadas: " + ",".join(falhadas))
    ativadas = []
    for t in TIMERS_FASE2:
        unit = f"{t}@{slug}.timer"
        if _systemctl(amb, "is-enabled", unit) == "enabled":
            ativadas.append(unit)
    rel.verificar(not ativadas, "fase2", "nenhum timer da Fase 2 ativado",
                  "Fase 2 ativada (fora do M2-D): " + ",".join(ativadas))
    prov = _propriedades(amb, "provisionador.service", "Result", "ExecMainStatus")
    rel.verificar(prov.get("Result") == "success" and prov.get("ExecMainStatus") == "0",
                  "systemd", "provisionador.service: última invocação com sucesso",
                  f"provisionador.service: Result={prov.get('Result')} "
                  f"ExecMainStatus={prov.get('ExecMainStatus')}")
    sinc = _propriedades(amb, f"sincronizar@{slug}.service", "ConditionResult", "Result")
    if (amb.raiz / "sincronizar.py").exists():
        rel.info("runtime", "sincronizar.py presente: os gates R (após integração "
                 "M2-E Pass 2) aplicam-se")
        rel.verificar(sinc.get("Result") == "success", "runtime",
                      "sincronizar@ com sucesso",
                      f"sincronizar@: Result={sinc.get('Result')}")
    else:
        rel.verificar(sinc.get("ConditionResult") == "no"
                      and sinc.get("Result") == "success", "runtime",
                      "sincronizar@ salta limpo (sincronizar.py ainda não existe)",
                      f"sincronizar@: ConditionResult={sinc.get('ConditionResult')} "
                      f"Result={sinc.get('Result')}")


def contar_tokens(texto: str, segredos: tuple) -> tuple:
    """(ocorrências exatas de cada segredo, sequências com a forma de token).
    Devolve só números — nunca os valores."""
    exatas = tuple(texto.count(s) if s else 0 for s in segredos)
    return exatas, len(_TOKEN_FORMA.findall(texto))


def verificar_journal(rel: Relatorio, amb: Ambiente, slug: str,
                      host_token: str, agent_token: str) -> None:
    rc, texto = amb.run(["journalctl", "-u", "provisionador.service",
                         "-u", f"sincronizar@{slug}.service",
                         "--no-pager", "-o", "cat"])
    if rc != 0:
        rel.aviso("journal", "não consegui ler o journal (correr como root)")
        return
    (ht, at), forma = contar_tokens(texto, (host_token, agent_token))
    rel.verificar(ht == 0 and at == 0, "journal",
                  "nenhum HOST_TOKEN/AGENT_TOKEN no journal",
                  f"journal com HOST_TOKEN×{ht} AGENT_TOKEN×{at}")
    rel.verificar(forma == 0, "journal", "nenhuma sequência com forma de token",
                  f"{forma} sequência(s) com forma de token no journal — investigar")


# ─────────────────────────────────────────────────────────────────────────────
# main
# ─────────────────────────────────────────────────────────────────────────────


ESTE = Path(__file__)


def dentro_da_arvore(caminho: Path, raiz: Path) -> bool:
    """`caminho` (resolvido, symlinks incluídos) está dentro de `raiz`."""
    try:
        caminho.resolve().relative_to(raiz.resolve())
    except ValueError:
        return False
    return True


def main(argv: Optional[list] = None, amb: Optional[Ambiente] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Preflight read-only do host de provisionamento (M2-D). "
        "Nunca escreve, nunca muda o sistema, nunca imprime segredos.")
    parser.add_argument("--raiz", type=Path, default=RAIZ_PADRAO,
                        help="a árvore da aplicação (omissão: /opt/assistente)")
    sub = parser.add_subparsers(dest="modo", required=True)
    pre = sub.add_parser("pre", help="antes de ativar o provisionador.timer")
    pre.add_argument("--rede", action="store_true",
                     help="opt-in: DNS, TLS e claim SEM credencial (espera 401)")
    pos = sub.add_parser("pos", help="depois do provisioning da loja de teste")
    pos.add_argument("--loja", required=True, help="o slug da loja de teste")
    pos.add_argument("--contrato-env", default=None,
                     help="chaves esperadas, por ordem, separadas por vírgula")
    args = parser.parse_args(argv)

    # Um host com LANG=C não pode rebentar a meio do relatório por causa de
    # um «≠» ou de um acento (o mesmo que nucleo.texto.saida_utf8 faz).
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8", errors="replace")

    if amb is None:
        if not sys.platform.startswith("linux"):
            print("verificar_host.py só corre no host Linux.", file=sys.stderr)
            return 2
        amb = Ambiente(raiz=args.raiz)
    if amb.euid == 0 and dentro_da_arvore(ESTE, amb.raiz):
        print(f"Como root, este script corre da cópia root-owned (runbook D.3.0), "
              f"nunca de {amb.raiz}: essa o {UTILIZADOR} pode reescrever.",
              file=sys.stderr)
        return 2
    if sys.version_info[:2] < PYTHON_MINIMO:
        print(f"INFO  python3 do sistema {sys.version_info[0]}.{sys.version_info[1]}"
              " (< 3.12; o que conta é o do venv)")

    if args.modo == "pre":
        rel = verificar_pre(amb, rede=args.rede)
    else:
        if not slug_valido(args.loja):
            print("slug inválido.", file=sys.stderr)
            return 2
        pedido = None
        if args.contrato_env:
            pedido = tuple(c.strip() for c in args.contrato_env.split(",") if c.strip())
        rel = verificar_pos(amb, args.loja, pedido)
    print(rel.texto())
    print("RESULTADO: " + ("FAIL" if rel.falhou else "PASS"))
    return 1 if rel.falhou else 0


if __name__ == "__main__":
    sys.exit(main())
