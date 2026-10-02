#!/usr/bin/env python3
"""MRA Dev Supervisor (V0): o Claude implementa, o supervisor verifica, o Codex revê.

Uma passagem, sem loop: preflight -> testes de baseline -> Claude Code em modo
restrito -> guardas -> testes depois -> Codex read-only -> decisão
APPROVE/REVISE/HUMAN -> relatório. Nada é commitado, enviado, integrado ou
publicado: essas decisões ficam com quem lê o relatório.

É ferramenta de desenvolvimento, não do produto: o deploy/enviar.sh envia uma
allowlist (COMUNS) e tools/ não está nela.

Só biblioteca padrão, como o resto do repositório, e testável sem gastar quota:
os executáveis dos agentes e as suites são injetáveis (ver Config), e o
tools/test_dev_supervisor.py usa agentes falsos e repositórios temporários.

    python tools/dev_supervisor.py --tarefa "..." [--dry-run] [--complexa]
    python tools/dev_supervisor.py --ficheiro-tarefa tarefa.md
    python tools/dev_supervisor.py --smoke

Em Windows, o ponto de entrada é o tools/dev-supervisor.ps1.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, TextIO

# Versões dos CLIs com que as flags abaixo foram verificadas (--help local e
# smoke real). Outra versão não bloqueia: dá um alerta para correr --smoke,
# porque o Claude Code atualiza-se sozinho e uma flag pode mudar de sentido.
VERSOES_VALIDADAS = {"claude": "2.1.287", "codex": "0.159.3"}

# Sonnet por omissão; Opus só quando a tarefa é classificada como complexa
# (--complexa) ou pedido explicitamente (--modelo-claude). Decisão do João
# Carvalho a 02/10/2026, na aprovação do plano da V0.
MODELO_CLAUDE = "sonnet"
MODELO_CLAUDE_COMPLEXA = "opus"
MODELO_CODEX = "gpt-6-sol"
ESFORCO = "high"
ESFORCOS = ("low", "medium", "high", "xhigh", "max")

ORDEM = {"APPROVE": 0, "REVISE": 1, "HUMAN": 2}
CODIGOS_SAIDA = {"APPROVE": 0, "REVISE": 10, "HUMAN": 20}
SAIDA_USO = 2
SAIDA_ABORT = 30
SAIDA_CANCELADO = 130

# Posta no ambiente de todos os filhos. Se já existir quando o supervisor
# arranca, é o Claude (ou um teste que ele lançou) a tentar lançá-lo outra vez:
# recursão a gastar quota, recusada.
MARCA_ATIVO = "MRA_DEV_SUPERVISOR_ATIVO"

# Com qualquer uma destas no ambiente, o claude ou o codex faturam a API em vez
# de usar a subscrição (em -p, o claude usa sempre a ANTHROPIC_API_KEY quando
# ela existe) ou falam com outro fornecedor. Saem do ambiente dos filhos; o
# nome fica no relatório, o valor nunca.
VARIAVEIS_DE_FATURACAO = (
    "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
    "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY",
    "OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL",
)

RAMOS_PROTEGIDOS = ("main", "master")
PREFIXOS_PROTEGIDOS = ("deploy/",)

# Um destes no git-dir da worktree é uma operação a meio: o diff deixava de
# ser só o trabalho do Claude.
OPERACOES_EM_CURSO = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "REBASE_HEAD",
                      "BISECT_LOG", "rebase-merge", "rebase-apply")


class Abortar(Exception):
    """O preflight falhou: nada correu e não há nada a desfazer."""


class ErroInterno(Exception):
    """Defeito do próprio supervisor, nunca do trabalho revisto."""


# --------------------------------------------------------------------------
# Redação de segredos
# --------------------------------------------------------------------------

_NOME_SENSIVEL = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|PASSWD|AUTH|CREDENTIAL|COOKIE",
                            re.IGNORECASE)

PADROES_DE_SEGREDO = (
    re.compile(r"sk-ant-[A-Za-z0-9_\-]{10,}"),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}"),
    re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),
)

REDIGIDO = "<redigido>"


class Redator:
    """Tira segredos de tudo o que vai para disco ou para a consola.

    Duas fontes: os valores das variáveis de ambiente com nome de segredo (um
    teste ou um agente que os imprima não os deixa no log) e os formatos
    conhecidos de chaves.
    """

    def __init__(self, ambiente: dict[str, str]) -> None:
        valores = {v for k, v in ambiente.items() if _NOME_SENSIVEL.search(k) and len(v) >= 8}
        self.valores = sorted(valores, key=len, reverse=True)

    def __call__(self, texto: str) -> str:
        for valor in self.valores:
            texto = texto.replace(valor, REDIGIDO)
        for padrao in PADROES_DE_SEGREDO:
            texto = padrao.sub(REDIGIDO, texto)
        return texto

    def encontra(self, texto: str) -> bool:
        return self(texto) != texto


# --------------------------------------------------------------------------
# Processos filhos
# --------------------------------------------------------------------------

@dataclass
class Processo:
    argv: list[str]
    codigo: int | None = None
    stdout: str = ""
    stderr: str = ""
    duracao: float = 0.0
    expirou: bool = False


def matar_arvore(proc: subprocess.Popen) -> None:
    """Mata o filho e os netos: o claude e o codex lançam shells e testes."""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def correr(argv: list[str], *, cwd: Path, env: dict[str, str], timeout: float,
           entrada: str | None = None, ao_linha: Callable[[str], None] | None = None,
           ao_minuto: Callable[[int], None] | None = None) -> Processo:
    """Corre um filho com timeout; Ctrl+C e timeout matam a árvore inteira.

    O filho arranca no seu próprio grupo de processos, por isso um Ctrl+C na
    consola chega só ao supervisor, que o mata em vez de o deixar órfão. A
    entrada vai por stdin e nunca como argumento: as prompts passavam por
    regras de quoting que partem aspas e acentos.
    """
    opcoes: dict = {}
    if os.name == "nt":
        opcoes["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        opcoes["start_new_session"] = True
    inicio = time.monotonic()
    proc = subprocess.Popen(argv, cwd=cwd, env=env,
                            stdin=subprocess.PIPE if entrada is not None else subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, **opcoes)
    saida: list[str] = []
    erros: list[str] = []

    def ler(fluxo, destino: list[str], callback) -> None:
        for bruto in iter(fluxo.readline, b""):
            linha = bruto.decode("utf-8", errors="replace")
            destino.append(linha)
            if callback is not None:
                callback(linha.rstrip("\r\n"))
        fluxo.close()

    leitores = [threading.Thread(target=ler, args=(proc.stdout, saida, ao_linha), daemon=True),
                threading.Thread(target=ler, args=(proc.stderr, erros, None), daemon=True)]
    for leitor in leitores:
        leitor.start()
    if entrada is not None:
        def escrever() -> None:
            try:
                proc.stdin.write(entrada.encode("utf-8"))
                proc.stdin.close()
            except OSError:
                pass
        threading.Thread(target=escrever, daemon=True).start()

    resultado = Processo(argv=list(argv))
    minutos = 0
    try:
        while True:
            try:
                proc.wait(timeout=0.2)
                break
            except subprocess.TimeoutExpired:
                decorrido = time.monotonic() - inicio
                if decorrido > timeout:
                    resultado.expirou = True
                    matar_arvore(proc)
                    break
                if ao_minuto is not None and int(decorrido // 60) > minutos:
                    minutos = int(decorrido // 60)
                    ao_minuto(minutos)
    except KeyboardInterrupt:
        matar_arvore(proc)
        raise
    for leitor in leitores:
        leitor.join(timeout=10)
    resultado.codigo = proc.returncode
    resultado.stdout = "".join(saida)
    resultado.stderr = "".join(erros)
    resultado.duracao = time.monotonic() - inicio
    return resultado


# --------------------------------------------------------------------------
# Git, só pela allowlist
# --------------------------------------------------------------------------

# O supervisor só lê o Git. Commit, push, merge, reset, checkout e companhia
# não estão aqui, e este é o único sítio por onde o supervisor fala com o git:
# pedir outro subcomando é um defeito e rebenta antes de correr.
GIT_LEITURA = frozenset({"status", "diff", "log", "show", "rev-parse", "symbolic-ref",
                         "ls-files", "for-each-ref"})
# Só contra um índice temporário (GIT_INDEX_FILE): fotografam a árvore de
# trabalho, ficheiros novos incluídos, sem tocar no índice real.
GIT_COM_INDICE = frozenset({"add", "write-tree"})


class ErroGit(Exception):
    pass


class Git:
    def __init__(self, raiz: Path, env: dict[str, str]) -> None:
        self.raiz = raiz
        self.env = dict(env)
        # O git status também refresca o índice; sem isto escrevia nele.
        self.env["GIT_OPTIONAL_LOCKS"] = "0"

    def __call__(self, *args: str, indice: Path | None = None,
                 aceitar_falha: bool = False) -> str | None:
        sub = args[0]
        if sub in GIT_COM_INDICE:
            if indice is None:
                raise ErroInterno(f"git {sub} só corre contra um índice temporário")
        elif sub not in GIT_LEITURA:
            raise ErroInterno(f"git {sub} não está na allowlist do supervisor")
        env = self.env
        if indice is not None:
            env = dict(env, GIT_INDEX_FILE=str(indice))
        p = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=self.raiz, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
        if p.returncode != 0:
            if aceitar_falha:
                return None
            erro = p.stderr.decode("utf-8", "replace").strip()
            raise ErroGit(f"git {' '.join(args)} saiu com {p.returncode}: {erro}")
        return p.stdout.decode("utf-8", "replace")


# --------------------------------------------------------------------------
# Configuração e preflight
# --------------------------------------------------------------------------

@dataclass
class Config:
    repo: Path
    ambiente: dict[str, str]
    tarefa: str = ""
    dry_run: bool = False
    smoke: bool = False
    complexa: bool = False
    modelo_claude: str | None = None
    esforco_claude: str = ESFORCO
    modelo_codex: str = MODELO_CODEX
    esforco_codex: str = ESFORCO
    timeout_claude: float = 1800
    timeout_codex: float = 900
    timeout_testes: float = 900
    # Injeção para testes: comandos dos agentes (None = resolver no PATH).
    claude_cmd: list[str] | None = None
    codex_cmd: list[str] | None = None
    saida: TextIO = field(default_factory=lambda: sys.stdout)


@dataclass
class Contexto:
    cfg: Config
    raiz: Path
    git_dir: Path
    ramo: str
    base: str
    git: Git
    env: dict[str, str]
    removidas: list[str]
    claude: list[str]
    codex: list[str]
    versoes: dict[str, str]
    modelo_claude: str
    alertas: list[str] = field(default_factory=list)

    @property
    def trinco(self) -> Path:
        return self.git_dir / "dev-supervisor.lock"


def ramo_protegido(ramo: str) -> bool:
    return ramo in RAMOS_PROTEGIDOS or ramo.startswith(PREFIXOS_PROTEGIDOS)


def ambiente_dos_filhos(base: dict[str, str]) -> tuple[dict[str, str], list[str]]:
    env = dict(base)
    removidas = [nome for nome in VARIAVEIS_DE_FATURACAO if nome in env]
    for nome in removidas:
        del env[nome]
    env[MARCA_ATIVO] = "1"
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env, removidas


def resolver_executavel(nome: str, injetado: list[str] | None, env: dict[str, str]) -> list[str]:
    """O .exe real, nunca um shim .cmd/.ps1.

    O `claude` do npm é um claude.cmd: um argumento que passasse por ali era
    reinterpretado pelo cmd.exe. O binário verdadeiro vive ao lado, dentro de
    node_modules.
    """
    if injetado:
        return list(injetado)
    caminho = shutil.which(nome, path=env.get("PATH"))
    if caminho is None:
        raise Abortar(f"{nome} não encontrado no PATH")
    if os.name == "nt" and not caminho.lower().endswith(".exe"):
        if nome == "claude":
            real = (Path(caminho).parent / "node_modules" / "@anthropic-ai" / "claude-code"
                    / "bin" / "claude.exe")
            if real.is_file():
                return [str(real)]
        raise Abortar(f"{nome} resolve para {caminho}, que não é um .exe; "
                      "o supervisor não passa argumentos pelo cmd.exe")
    return [caminho]


def _versao(cmd: list[str], cfg: Config, env: dict[str, str]) -> str:
    p = correr([*cmd, "--version"], cwd=cfg.repo, env=env, timeout=60)
    achada = re.search(r"\d+\.\d+\.\d+", p.stdout + p.stderr)
    if p.codigo != 0 or achada is None:
        raise Abortar(f"não consegui ler a versão de {' '.join(cmd)}")
    return achada.group(0)


def verificar_auth_claude(cmd: list[str], raiz: Path, env: dict[str, str]) -> None:
    """Subscrição claude.ai, nunca API: a verificação não gasta quota."""
    p = correr([*cmd, "auth", "status"], cwd=raiz, env=env, timeout=60)
    try:
        estado = json.loads(p.stdout)
    except json.JSONDecodeError:
        raise Abortar("claude auth status não devolveu JSON; inicia sessão com `claude auth login`")
    metodo, fornecedor = estado.get("authMethod"), estado.get("apiProvider")
    if estado.get("loggedIn") is not True or metodo != "claude.ai" or fornecedor != "firstParty":
        raise Abortar(f"o Claude não está na subscrição (loggedIn={estado.get('loggedIn')}, "
                      f"authMethod={metodo}, apiProvider={fornecedor}); recuso faturar a API")


def verificar_auth_codex(cmd: list[str], raiz: Path, env: dict[str, str]) -> None:
    p = correr([*cmd, "login", "status"], cwd=raiz, env=env, timeout=60)
    texto = (p.stdout + p.stderr).strip()
    if p.codigo != 0 or "ChatGPT" not in texto:
        raise Abortar(f"o Codex não está com sessão ChatGPT ({texto[:120] or 'sem resposta'}); "
                      "recuso faturar a API")


def preflight(cfg: Config) -> Contexto:
    """Tudo o que tem de ser verdade antes de gastar quota. Falha fechado."""
    if cfg.ambiente.get(MARCA_ATIVO):
        raise Abortar(f"{MARCA_ATIVO} já está definido: o supervisor não se lança a si próprio")
    env, removidas = ambiente_dos_filhos(cfg.ambiente)
    raiz_txt = Git(cfg.repo, env)("rev-parse", "--show-toplevel", aceitar_falha=True)
    if not raiz_txt:
        raise Abortar(f"{cfg.repo} não está num repositório git")
    raiz = Path(raiz_txt.strip()).resolve()
    git = Git(raiz, env)
    git_dir = Path(git("rev-parse", "--absolute-git-dir").strip()).resolve()
    comum = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").strip()).resolve()
    if git_dir == comum:
        raise Abortar("isto é o checkout principal; corre o supervisor numa worktree dedicada "
                      "(git worktree add ../<nome> -b <branch>)")
    ramo = git("symbolic-ref", "--quiet", "--short", "HEAD", aceitar_falha=True)
    if not ramo:
        raise Abortar("HEAD destacado: o supervisor precisa de uma branch")
    ramo = ramo.strip()
    if ramo_protegido(ramo):
        raise Abortar(f"a branch {ramo} é protegida; usa uma branch de trabalho")
    em_curso = [nome for nome in OPERACOES_EM_CURSO if (git_dir / nome).exists()]
    if em_curso:
        raise Abortar(f"há uma operação git a meio ({', '.join(em_curso)})")
    sujos = git("status", "--porcelain=v1", "--untracked-files=all").splitlines()
    if sujos:
        raise Abortar("a árvore de trabalho não está limpa:\n  " + "\n  ".join(sujos[:10]))
    ambientes = [p.name for p in raiz.glob(".env*") if p.name != ".env.example"]
    if (raiz / "env").is_dir():
        ambientes.append("env/")
    if ambientes:
        raise Abortar(f"a worktree tem {', '.join(ambientes)}: testes e eval podiam usar "
                      "chaves reais; uma worktree dedicada não leva segredos")
    trinco = git_dir / "dev-supervisor.lock"
    if trinco.exists():
        raise Abortar(f"outro run em curso nesta worktree, ou um trinco órfão: {trinco} "
                      "(apaga-o só se não houver nenhum supervisor a correr)")

    claude = resolver_executavel("claude", cfg.claude_cmd, env)
    codex = resolver_executavel("codex", cfg.codex_cmd, env)
    versoes = {"claude": _versao(claude, cfg, env), "codex": _versao(codex, cfg, env)}
    verificar_auth_claude(claude, raiz, env)
    verificar_auth_codex(codex, raiz, env)

    modelo = cfg.modelo_claude or (MODELO_CLAUDE_COMPLEXA if cfg.complexa else MODELO_CLAUDE)
    ctx = Contexto(cfg=cfg, raiz=raiz, git_dir=git_dir, ramo=ramo,
                   base=git("rev-parse", "HEAD").strip(), git=git, env=env,
                   removidas=removidas, claude=claude, codex=codex, versoes=versoes,
                   modelo_claude=modelo)
    for nome, versao in versoes.items():
        if versao != VERSOES_VALIDADAS[nome]:
            ctx.alertas.append(f"{nome} {versao} não é a versão validada "
                               f"({VERSOES_VALIDADAS[nome]}): corre --smoke")
    if removidas:
        ctx.alertas.append("removidas do ambiente dos agentes: " + ", ".join(removidas))
    return ctx


class Trinco:
    """Um run por worktree. Criação exclusiva: dois supervisores não correm juntos."""

    def __init__(self, caminho: Path) -> None:
        self.caminho = caminho

    def __enter__(self) -> "Trinco":
        try:
            with open(self.caminho, "x", encoding="utf-8") as f:
                f.write(f"{os.getpid()}\n")
        except FileExistsError:
            raise Abortar(f"outro run em curso nesta worktree: {self.caminho}")
        return self

    def __exit__(self, *_: object) -> None:
        self.caminho.unlink(missing_ok=True)


# --------------------------------------------------------------------------
# Dry-run e ponto de entrada
# --------------------------------------------------------------------------

def mostrar_plano(ctx: Contexto) -> None:
    escrever = lambda texto="": print(texto, file=ctx.cfg.saida)  # noqa: E731
    escrever("DRY-RUN: preflight OK; nenhum agente nem teste foi corrido.")
    escrever(f"  worktree: {ctx.raiz}")
    escrever(f"  branch:   {ctx.ramo} @ {ctx.base[:12]}")
    escrever(f"  claude:   {' '.join(ctx.claude)} ({ctx.versoes['claude']}), "
             f"modelo {ctx.modelo_claude}, esforço {ctx.cfg.esforco_claude}")
    escrever(f"  codex:    {' '.join(ctx.codex)} ({ctx.versoes['codex']}), "
             f"modelo {ctx.cfg.modelo_codex}, esforço {ctx.cfg.esforco_codex}")
    for alerta in ctx.alertas:
        escrever(f"  alerta:   {alerta}")


def executar(cfg: Config) -> int:
    escrever = lambda texto="": print(texto, file=cfg.saida, flush=True)  # noqa: E731
    try:
        ctx = preflight(cfg)
    except (Abortar, ErroGit) as exc:
        escrever(f"ABORT: {exc}")
        return SAIDA_ABORT
    if cfg.dry_run:
        mostrar_plano(ctx)
        return 0
    escrever("Nesta versão só existe --dry-run.")
    return SAIDA_USO


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="dev_supervisor",
        description="MRA Dev Supervisor: Claude implementa, testes e guardas verificam, "
                    "Codex revê em read-only. Nunca faz commit, push, merge ou deploy.")
    origem = parser.add_mutually_exclusive_group(required=True)
    origem.add_argument("--tarefa", help="descrição da tarefa")
    origem.add_argument("--ficheiro-tarefa", type=Path, help="ficheiro UTF-8 com a tarefa")
    origem.add_argument("--smoke", action="store_true",
                        help="chamadas reais mínimas para validar flags e autenticação")
    parser.add_argument("--dry-run", action="store_true",
                        help="só preflight e comandos; não corre agentes nem testes")
    parser.add_argument("--complexa", action="store_true",
                        help=f"tarefa classificada como complexa: Claude usa {MODELO_CLAUDE_COMPLEXA}")
    parser.add_argument("--modelo-claude", help=f"por omissão {MODELO_CLAUDE} "
                                                f"({MODELO_CLAUDE_COMPLEXA} com --complexa)")
    parser.add_argument("--esforco-claude", default=ESFORCO, choices=ESFORCOS)
    parser.add_argument("--modelo-codex", default=MODELO_CODEX)
    parser.add_argument("--esforco-codex", default=ESFORCO, choices=ESFORCOS)
    parser.add_argument("--timeout-claude", type=float, default=1800, help="segundos")
    parser.add_argument("--timeout-codex", type=float, default=900, help="segundos")
    parser.add_argument("--timeout-testes", type=float, default=900, help="segundos, por suite")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    tarefa = args.tarefa or ""
    if args.ficheiro_tarefa is not None:
        tarefa = args.ficheiro_tarefa.read_text(encoding="utf-8-sig")
    if not args.smoke and not tarefa.strip():
        parser.error("a tarefa está vazia")
    cfg = Config(repo=args.repo, ambiente=dict(os.environ), tarefa=tarefa.strip(),
                 dry_run=args.dry_run, smoke=args.smoke, complexa=args.complexa,
                 modelo_claude=args.modelo_claude, esforco_claude=args.esforco_claude,
                 modelo_codex=args.modelo_codex, esforco_codex=args.esforco_codex,
                 timeout_claude=args.timeout_claude, timeout_codex=args.timeout_codex,
                 timeout_testes=args.timeout_testes)
    return executar(cfg)


if __name__ == "__main__":
    sys.exit(main())
