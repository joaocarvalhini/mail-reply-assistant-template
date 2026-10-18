#!/usr/bin/env python3
"""Sincronização segura da documentação do MRA para o ramo de estudo.

    main (commit fonte) → allowlist → filtro → commit local em `docs/chatgpt-study`

Lê só do objeto Git; exporta caminhos exatos da allowlist (`.md`, ficheiros
normais, que passam o filtro); um ficheiro bloqueado impede qualquer escrita.
Commit novo, filho do HEAD do ramo, sem hooks. `--dry-run` (omissão) faz todas as
verificações sem escrever no repositório; `--aplicar` relê o destino antes de
escrever e antes do commit e deixa o marcador `sync-pendente`; `--recuperar` repõe
só o que ele regista. Saídas: 0 ok · 2 bloqueado · 3 recusado · 4 falhou · 5
recuperação necessária; `--silencioso` devolve sempre 0. Nunca importado por
produção nem pelo Dev Supervisor; sem rede, sem push (ver SUBCOMANDOS).
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

# ── Constantes e erros ───────────────────────────────────────────────────────
RAMO = "docs/chatgpt-study"
SNAPSHOT_INICIAL = "f7a1f26"
PREFIXO_ESTADO = "docs/chatgpt-study/"
ESTADO_MD = PREFIXO_ESTADO + "ESTADO-DO-MRA.md"
MANIFESTO = PREFIXO_ESTADO + "sync-manifest.json"
ALLOWLIST = "docs_sync_allowlist.txt"
ESQUEMA = "mra-docs-sync/1"
MARCADOR = "sync-pendente"
LIMITE_BYTES = 1 << 20
N_INTEGRACOES = 10
TRAILER = "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
REMOTO_MAIN, REMOTO_RAMO = "refs/remotes/origin/main", "refs/remotes/origin/" + RAMO  # só refs locais
NOTA_VERIFICACAO = "Esta ferramenta não verifica testes, deploy nem estado de produção, nem afirma maturidade ou prioridades."
NOTA_HERDADO = "O conteúdo do ramo fora do manifesto é herdado e não corresponde necessariamente ao commit fonte."
OK, BLOQUEADO, RECUSADO, FALHOU, RECUPERAR = 0, 2, 3, 4, 5
_RESULTADOS = {OK: "ok", BLOQUEADO: "bloqueado", RECUSADO: "recusado", FALHOU: "falhou", RECUPERAR: "recuperacao-necessaria"}
# Exceções do filtro: (caminho, regra) → motivo. Alteração versionada e revista,
# nunca por linha de comando. Estas regras nunca se excecionam:
EXCECOES: dict[tuple[str, str], str] = {}
INDESATIVAVEIS = frozenset({"utf8", "nulo", "tamanho", "chave-privada"})

class Erro(Exception):
    codigo = FALHOU

    def __init__(self, regra: str, detalhe: str = "") -> None:
        super().__init__(regra)
        self.regra, self.detalhe = regra, detalhe

class Recusa(Erro): codigo = RECUSADO  # noqa: E701
class Falha(Erro): codigo = FALHOU  # noqa: E701
class RecuperacaoNecessaria(Erro): codigo = RECUPERAR  # noqa: E701

class Bloqueio(Erro):
    codigo = BLOQUEADO

    def __init__(self, bloqueios: list[tuple[str, str]]) -> None:
        super().__init__("conteudo-bloqueado")
        self.bloqueios = bloqueios

# ── Git: um único ponto de execução ──────────────────────────────────────────
SUBCOMANDOS = frozenset({
    "rev-parse", "merge-base", "cat-file", "ls-tree", "log", "worktree", "status", "diff",
    "diff-tree", "add", "restore", "rm", "commit", "config", "symbolic-ref", "rev-list", "ls-files"})
_VARS_GIT = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
             "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
             "GIT_NAMESPACE", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT")
# Pasta de hooks que nunca existe (nem é criada): nenhum hook corre.
_SEM_HOOKS = os.path.join(tempfile.gettempdir(), "docs-sync-sem-hooks-" + uuid.uuid4().hex)

def _ambiente() -> dict[str, str]:
    """Ambiente de todos os comandos Git: sem variáveis herdadas que redirecionem o
    repositório, sem lazy fetch (clone parcial) e sem pedidos de credenciais."""
    env = {k: v for k, v in os.environ.items() if k not in _VARS_GIT
           and not k.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))}
    env.update(GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="")
    return env

def _correr(argv: list[str], cwd: str) -> tuple[int, bytes]:
    """O ÚNICO uso de subprocess: lista de argumentos, sem shell."""
    try:
        r = subprocess.run(argv, cwd=cwd, env=_ambiente(), shell=False, capture_output=True,
                           timeout=60, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        raise Falha("git-indisponivel") from None
    return r.returncode, r.stdout

def _exec(cwd: Path, *args: str) -> tuple[int, bytes]:
    if args[0] not in SUBCOMANDOS:
        raise Falha("subcomando-proibido", args[0])
    return _correr(["git", "-c", f"core.hooksPath={_SEM_HOOKS}", "-c", "core.fsmonitor=false",
                    "-c", "core.quotePath=false", "--no-pager", "--no-optional-locks", *args], str(cwd))

def _git(cwd: Path, *args: str, ok: tuple[int, ...] = (0,)) -> bytes:
    rc, out = _exec(cwd, *args)
    if rc not in ok:
        raise Falha("git-falhou", f"{args[0]} rc={rc}")
    return out

def _txt(cwd: Path, *args: str) -> str:
    return _git(cwd, *args).decode("utf-8", "replace").strip()

def _nomes(saida: bytes) -> set[str]:
    return {n.decode("utf-8", "replace") for n in saida.split(b"\0") if n}

# ── Dados não confiáveis: validar antes de qualquer argumento de git ─────────
SHA40 = re.compile(r"[0-9a-f]{40}")
SHA64 = re.compile(r"[0-9a-f]{64}")
SHA_CURTO = re.compile(r"[0-9a-f]{4,40}")
CAMINHO = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._/-]*\.md")
SEGMENTOS_NEGADOS = frozenset({
    "inbox", "work-logs", "lojas", "estado", "entregas", "eval", "env", "logs", "backups",
    "deploy", "case-study", ".agents", ".claude", "skills", "node_modules", ".git"})
EXTENSOES_NEGADAS = (".pem", ".key", ".crt", ".cer", ".p12", ".pfx", ".db", ".sqlite", ".sqlite3")

def caminho_valido(c: str) -> bool:
    """Relativo, ASCII seguro, `.md`, sem `..`/`.`/vazios, `\\`, `:` nem globs."""
    return bool(CAMINHO.fullmatch(c)) and all(s not in ("", ".", "..") for s in c.split("/"))

def negado(c: str) -> bool:
    """A denylist (em código) tem prioridade sobre a allowlist."""
    partes = c.lower().split("/")
    return (any(p in SEGMENTOS_NEGADOS for p in partes[:-1]) or c.startswith(PREFIXO_ESTADO)
            or partes[-1].startswith((".env", ".dev.vars", "frota.toml"))
            or partes[-1].endswith(EXTENSOES_NEGADAS))

# ── Fonte: sempre o objeto Git, nunca a árvore de trabalho ───────────────────
def resolver_fonte(repo: Path, ref: str) -> str:
    """SHA completo de um commit alcançável de `refs/heads/main`."""
    if ref != "main" and not SHA_CURTO.fullmatch(ref):
        raise Recusa("fonte-invalida")
    rc, out = _exec(repo, "rev-parse", "--verify", "--quiet",  # ref: 'main' ou hex, já validado
                    ("refs/heads/main" if ref == "main" else ref) + "^{commit}")
    sha = out.decode("utf-8", "replace").strip()
    if rc != 0 or not SHA40.fullmatch(sha):
        raise Recusa("fonte-inexistente")
    if _exec(repo, "merge-base", "--is-ancestor", sha, "refs/heads/main")[0]:
        raise Recusa("fonte-fora-da-main")
    return sha

def ler_blob(cwd: Path, rev: str, caminho: str) -> tuple[bytes | None, str | None]:
    """(bytes, None) ou (None, regra): `em-falta` | `nao-ficheiro-normal`."""
    if rev != "HEAD" and not SHA40.fullmatch(rev):
        raise Falha("rev-invalida")
    if not (caminho_valido(caminho) or caminho in (ALLOWLIST, MANIFESTO)):
        raise Falha("caminho-invalido")
    out = _git(cwd, "ls-tree", "-z", "--full-tree", rev, "--", caminho)
    if not out:
        return None, "em-falta"
    modo, tipo, obj = (out.partition(b"\t")[0].decode("ascii", "replace").split() + ["", "", ""])[:3]
    if tipo != "blob" or modo not in ("100644", "100755") or not SHA40.fullmatch(obj):
        return None, "nao-ficheiro-normal"
    return _git(cwd, "cat-file", "blob", obj), None

def carregar_allowlist(dados: bytes) -> list[str]:
    """Um caminho `.md` exato por linha; `#` abre um comentário de linha inteira."""
    try:
        texto = dados.decode("utf-8")
    except UnicodeDecodeError:
        raise Recusa("allowlist-nao-utf8") from None
    caminhos: list[str] = []
    for n, linha in enumerate(texto.splitlines(), 1):
        c = linha.strip()
        if not c or c.startswith("#"):
            continue
        if not caminho_valido(c) or negado(c) or c in caminhos:
            raise Recusa("allowlist-invalida", f"linha {n}")
        caminhos.append(c)
    return caminhos

# ── Filtro de conteúdo: devolve códigos de regra, nunca excertos ─────────────

# Chave privada, montada por componentes: o literal contínuo (hífenes + BEGIN/
# END) nunca aparece no código. O padrão é EQUIVALENTE ao literal
# «<hífenes>(BEGIN|END) [TIPO ]PRIVATE KEY[ BLOCK]<hífenes>»: apanha cabeçalho,
# rodapé, chave truncada (só uma das pontas) e chave inteira, de qualquer tipo.
HIFENS = "-" * 5
MARCAS = ("BEGIN", "END")
CHAVE = "PRIVATE KEY"
_PEM = re.compile(re.escape(HIFENS) + "(?:" + "|".join(MARCAS) + ") (?:[A-Z0-9]+ )*"
                  + CHAVE + "(?: BLOCK)?" + re.escape(HIFENS))
_DER = re.compile(r"^MII[A-Za-z0-9+/]{60,}={0,2}$", re.M)  # corpo base64 da chave
_TOKEN = re.compile(
    r"(?<![A-Za-z0-9])(?:sk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
    r"|xox[abprs]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}"
    r"|shp(?:at|ss|ca|pa)_[0-9a-fA-F]{16,}|glpat-[A-Za-z0-9_-]{20,})")
_JWT = re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*")
_BEARER = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{16,}")
# Custo linear (1 MB de 'a'): os começos só valem no início de uma sequência
# (lookbehind) e nenhum quantificador ilimitado fica à frente de outro.
_URL = re.compile(r"(?<![A-Za-z0-9+.-])[A-Za-z][A-Za-z0-9+.-]*://[^\s/:@]+:[^\s/@]+@")
# Atribuição de segredo: palavra sensível em qualquer ponto do nome (sem limite), `:`/`=` e um valor
# de 16 ou mais caracteres não brancos; as aspas de abertura e de fecho não contam.
_ATRIB = re.compile(
    r"""(?i)(?<![\w-])(?=[\w-]*?(?:api[_-]?key|secret|token|password|passwd|senha|chave|segredo))"""
    r"""[\w-]+["']?[ \t]*[:=][ \t]*"""
    r"""(?:"(?:\\\S|[^\s"\\]){16}|'(?:\\\S|[^\s'\\]){16}|[^\s"']\S{14}[^\s"'])\S*""")  # `\"` conta como 1
_UTIL = re.compile(r"[A-Za-z]:[\\/]+Users[\\/]|/home/[^/\s]+/|/Users/[^/\s]+/")
_CLIENTE = re.compile(r"DADOS-DE-CLIENTE|CLIENTE-REAL|CONFIDENCIAL|NAO-PARTILHAR|NÃO-PARTILHAR")
_EMAIL = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})")
_TEL = re.compile(r"(?<![\w.])(?:(?:\+|00)\d{1,3}(?:[ .-]?\d){6,12}"
                  r"|[29]\d{2}[ .-]\d{3}[ .-]\d{3})(?!\w)")
_IP = re.compile(r"(?<![\d.])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?!\d|\.\d)")

def _email_ok(m: re.Match) -> bool:  # domínios example.* e TLDs reservados
    partes = m.group(1).lower().split(".")
    return "example" in partes[:-1] or partes[-1] in ("example", "invalid", "test", "localhost")

def _tel_ok(m: re.Match) -> bool:  # só zeros ou placeholders explícitos
    digitos = re.sub(r"\D", "", m.group())
    return set(digitos) <= {"0"} or digitos in ("123456789", "351123456789")

def _ip_ok(m: re.Match) -> bool:  # não-IP, loopback, 0.0.0.0 e blocos de documentação
    o = tuple(int(g) for g in m.groups())
    return (max(o) > 255 or o in ((0, 0, 0, 0), (127, 0, 0, 1))
            or o[:3] in ((192, 0, 2), (198, 51, 100), (203, 0, 113)))

_REGRAS = (("chave-privada", _PEM), ("chave-privada", _DER), ("token", _TOKEN),
           ("jwt", _JWT), ("bearer", _BEARER), ("url-credenciais", _URL),
           ("atribuicao-segredo", _ATRIB), ("caminho-utilizador", _UTIL),
           ("marcador-cliente", _CLIENTE))
_COM_EXCECAO = (("email", _EMAIL, _email_ok), ("telefone", _TEL, _tel_ok), ("ip", _IP, _ip_ok))

def analisar(caminho: str, dados: bytes) -> list[str]:
    """Códigos das regras violadas por `dados` (vazio = passa)."""
    if len(dados) > LIMITE_BYTES:
        return ["tamanho"]
    if b"\0" in dados:
        return ["nulo"]
    try:
        texto = dados.decode("utf-8")
    except UnicodeDecodeError:
        return ["utf8"]
    regras = [r for r, rx in _REGRAS if rx.search(texto)]
    regras += [r for r, rx, ok in _COM_EXCECAO if any(not ok(m) for m in rx.finditer(texto))]
    return [r for r in dict.fromkeys(regras)
            if r in INDESATIVAVEIS or (caminho, r) not in EXCECOES]

def redigir(texto: str) -> str:
    """Redação simples: toda a consola e todo o log passam por aqui."""
    for rx in (_PEM, _DER, _TOKEN, _JWT, _BEARER, _URL, _ATRIB, _EMAIL):
        texto = rx.sub("<redigido>", texto)
    return texto

# ── Destino: a worktree do ramo de estudo ────────────────────────────────────
def descobrir_worktree(repo: Path, explicito: str | None) -> Path:
    texto = _git(repo, "worktree", "list", "--porcelain").decode("utf-8", "replace")
    entradas = []  # (caminho, ramo), a principal primeiro
    for bloco in texto.replace("\r\n", "\n").split("\n\n"):
        campos = dict(ln.partition(" ")[::2] for ln in bloco.split("\n") if ln)
        if "worktree" in campos:
            entradas.append((campos["worktree"], campos.get("branch")))
    alvos = [i for i, (_, r) in enumerate(entradas) if r == "refs/heads/" + RAMO]
    if len(alvos) != 1:
        raise Recusa("destino-ausente" if not alvos else "destino-ambiguo")
    if alvos[0] == 0:
        raise Recusa("destino-e-a-worktree-principal")
    wt = Path(entradas[alvos[0]][0])  # só o caminho que o Git deu
    if explicito is not None and (os.path.normcase(os.path.realpath(explicito))
                                  != os.path.normcase(os.path.realpath(wt))):
        raise Recusa("worktree-diferente-do-ramo")
    return wt

def verificar_destino(wt: Path, esperado: str | None) -> tuple[str, Path]:
    """(HEAD, git-dir da worktree) ou recusa. O marcador pendente dá 5."""
    gitdir = Path(_txt(wt, "rev-parse", "--absolute-git-dir"))
    if (gitdir / MARCADOR).exists():
        raise RecuperacaoNecessaria("sync-pendente")
    if _git(wt, "symbolic-ref", "-q", "HEAD", ok=(0, 1)).decode().strip() != "refs/heads/" + RAMO:
        raise Recusa("destino-noutro-ramo")
    if any((gitdir / n).exists() for n in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD",
                                           "rebase-merge", "rebase-apply")):
        raise Recusa("operacao-a-meio")
    if _git(wt, "status", "--porcelain=v1", "-z", "--untracked-files=all"):
        raise Recusa("destino-sujo")
    rc, snap = _exec(wt, "rev-parse", "--verify", "--quiet", SNAPSHOT_INICIAL + "^{commit}")
    if rc != 0 or _exec(wt, "merge-base", "--is-ancestor", snap.decode().strip(), "HEAD")[0]:
        raise Recusa("snapshot-nao-e-antecessor")
    head = _txt(wt, "rev-parse", "--verify", "HEAD^{commit}")
    if esperado is not None and not (SHA_CURTO.fullmatch(esperado) and head.startswith(esperado)):
        raise Recusa("head-inesperado")
    if not all(_git(wt, "config", "--get", k, ok=(0, 1)).strip() for k in ("user.name", "user.email")):
        raise Recusa("identidade-em-falta")
    return head, gitdir

def _alvo(wt: Path, caminho: str) -> Path:
    return wt.joinpath(*caminho.split("/"))

def _destino_seguro(wt: Path, caminho: str) -> None:
    """Nenhum componente do destino é symlink/junção que saia da worktree."""
    raiz = Path(os.path.realpath(wt))
    if (os.path.normcase(os.path.realpath(_alvo(raiz, caminho)))
            != os.path.normcase(str(_alvo(raiz, caminho)))):
        raise Recusa("destino-com-ligacao", caminho)

# ── O plano ──────────────────────────────────────────────────────────────────
def ler_manifesto(wt: Path) -> dict | None:
    dados, _ = ler_blob(wt, "HEAD", MANIFESTO)  # o manifesto anterior; malformado = recusa
    if dados is None:
        return None
    try:
        m = json.loads(dados.decode("utf-8"))
        ok = (m["esquema"] == ESQUEMA and SHA40.fullmatch(m["fonte"])
              and SHA64.fullmatch(m["allowlist_sha256"])
              and all(caminho_valido(f["caminho"]) and not f["caminho"].startswith(PREFIXO_ESTADO)
                      and SHA64.fullmatch(f["sha256"]) for f in m["ficheiros"]))
    except (ValueError, KeyError, TypeError, AttributeError):
        ok = False
    if not ok:
        raise Recusa("manifesto-malformado")
    return m

def construir_plano(repo: Path, ref: str, explicito: str | None, esperado: str | None) -> SimpleNamespace:
    fonte = resolver_fonte(repo, ref)
    wt = descobrir_worktree(repo, explicito)
    head, gitdir = verificar_destino(wt, esperado)
    dados, _ = ler_blob(repo, fonte, ALLOWLIST)
    if dados is None:
        raise Recusa("allowlist-em-falta")
    lista = carregar_allowlist(dados)
    anterior = ler_manifesto(wt)
    removidos = [f["caminho"] for f in (anterior or {}).get("ficheiros", [])
                 if f["caminho"] not in lista and ler_blob(wt, "HEAD", f["caminho"])[0] is not None]
    for c in (*lista, *removidos, ESTADO_MD, MANIFESTO):
        _destino_seguro(wt, c)
    conteudo, novos, alterados, iguais, bloqueios = {}, [], [], [], []
    for c in lista:
        novo, regra = ler_blob(repo, fonte, c)
        regras = [regra] if novo is None else analisar(c, novo)
        bloqueios += [(c, r) for r in regras]
        if regras:
            continue
        conteudo[c] = novo
        atual, regra_d = ler_blob(wt, "HEAD", c)
        if regra_d == "nao-ficheiro-normal":
            raise Recusa("destino-nao-ficheiro", c)
        (novos if atual is None else iguais if atual == novo else alterados).append(c)
    fora = sorted(n for n in _nomes(_git(repo, "ls-tree", "-r", "-z", "--name-only", "--full-tree",
                                         fonte)) if caminho_valido(n) and n not in lista)
    allow_sha = hashlib.sha256(dados).hexdigest()
    return SimpleNamespace(
        repo=repo, wt=wt, gitdir=gitdir, fonte=fonte, head=head, allowlist=lista,
        allow_sha=allow_sha, conteudo=conteudo, novos=novos, alterados=alterados,
        iguais=iguais, removidos=removidos, bloqueios=bloqueios, anterior=anterior,
        candidatos=[n for n in fora if not negado(n)], negados=sum(map(negado, fora)),
        permitidos=set(lista) | set(removidos) | {ESTADO_MD, MANIFESTO}, estado=None,
        titulo=f"docs(estudo): sincronizar documentação de {fonte[:7]}",
        sem_alteracoes=(anterior is not None and anterior["fonte"] == fonte
                        and anterior["allowlist_sha256"] == allow_sha
                        and not (novos or alterados or removidos)))

def relatorio(p: SimpleNamespace, aplicar: bool) -> list[str]:
    linhas = [f"modo: {'aplicar' if aplicar else 'dry-run (nada é escrito)'}",
              f"fonte: {p.fonte}", f"destino: {p.wt} (HEAD {p.head})",
              f"allowlist: {len(p.allowlist)} ficheiros, sha256 {p.allow_sha}",
              "novos: {}; alterados: {}; removidos: {}; iguais: {}".format(
                  *map(len, (p.novos, p.alterados, p.removidos, p.iguais)))]
    for rotulo, lista in (("novo", p.novos), ("alterado", p.alterados), ("removido", p.removidos)):
        linhas += [f"  {rotulo}: {c}" for c in lista]
    linhas += [f"  BLOQUEADO: {c} [{r}]" for c, r in p.bloqueios]
    linhas.append("commit previsto: " + ("nenhum (sem alterações)" if p.sem_alteracoes else p.titulo))
    origem = _ref_local(p.repo, REMOTO_MAIN)  # guia manual, só com a ref local
    linhas.append("origin/main local: " + ("ausente (não comparado)" if origem is None else "igual à fonte"
                  if origem == p.fonte else f"aviso: {origem[:12]} difere da fonte {p.fonte[:12]}"))
    linhas.append(f"candidatos fora da allowlist (nunca exportados): {len(p.candidatos)}; "
                  f"negados pela denylist: {p.negados}")
    return linhas + [f"  candidato: {c}" for c in p.candidatos]

def _ref_local(cwd: Path, ref: str) -> str | None:  # SHA de uma ref que já existe localmente (nunca fetch)
    rc, out = _exec(cwd, "rev-parse", "--verify", "--quiet", ref + "^{commit}")
    sha = out.decode("utf-8", "replace").strip()
    return sha if rc == 0 and SHA40.fullmatch(sha) else None

# ── Estado verificável ───────────────────────────────────────────────────────
def integracoes_recentes(repo: Path, fonte: str) -> list[dict[str, str]]:
    saida = _git(repo, "log", "--merges", "-n", str(N_INTEGRACOES), "--format=%H%x09%s",
                 fonte).decode("utf-8", "replace")
    return [{"sha": s, "assunto": re.sub(r"[\x00-\x1f\x7f]", " ", a)}
            for s, _, a in (ln.partition("\t") for ln in saida.split("\n")) if SHA40.fullmatch(s)]

def gerar_estado(p: SimpleNamespace, data: str, integracoes: list[dict[str, str]]) -> tuple[bytes, bytes]:
    """(ESTADO-DO-MRA.md, sync-manifest.json): só factos do Git e dos ficheiros."""
    ficheiros = [{"caminho": c, "sha256": hashlib.sha256(p.conteudo[c]).hexdigest()}
                 for c in sorted(p.conteudo)]
    m = {"esquema": ESQUEMA, "estado": "sincronizado", "fonte": p.fonte, "data_utc": data,
         "allowlist": ALLOWLIST, "allowlist_sha256": p.allow_sha, "head_antes": p.head,
         "ficheiros": ficheiros, "removidos": sorted(p.removidos),
         "integracoes_recentes": integracoes, "nota": NOTA_VERIFICACAO + " " + NOTA_HERDADO}
    md = ["# Estado do MRA — sincronização de documentação", "", "Gerado por `docs_sync.py`. Só factos obtidos do Git e dos ficheiros.", "",
          "- Estado: sincronizado", f"- Commit fonte (main): `{p.fonte}`", f"- Data (UTC): {data}",
          f"- SHA-256 da allowlist: `{p.allow_sha}`", f"- HEAD do ramo antes (o pai): `{p.head}`",
          "- Este estado identifica-se pelo commit que o contém; o SHA desse commit não se grava aqui.",
          "", "## Ficheiros exportados", "",
          *[f"- `{f['caminho']}` — `{f['sha256']}`" for f in ficheiros], "",
          "## Removidos (saíram da allowlist)", "",
          *([f"- `{c}`" for c in sorted(p.removidos)] or ["- nenhum"]), "",
          f"## Integrações recentes (últimos {N_INTEGRACOES} merges da main)", "",
          *([f"- `{i['sha']}` {i['assunto']}".rstrip() for i in integracoes] or ["- nenhum"]), "",
          "## Limites", "", "- " + NOTA_VERIFICACAO, "- " + NOTA_HERDADO, ""]
    return ("\n".join(md).encode("utf-8"),
            (json.dumps(m, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8"))

def preparar_estado(p: SimpleNamespace, agora: datetime | None = None) -> None:
    """Gera e analisa o estado (também no dry-run); os bloqueios juntam-se aos do plano."""
    p.estado, p.escrever = {}, {}  # escrever: o que será escrito, commitado e analisado
    if p.sem_alteracoes:
        return
    data = (agora or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    md, manifesto = gerar_estado(p, data, integracoes_recentes(p.repo, p.fonte))
    p.estado = {ESTADO_MD: md, MANIFESTO: manifesto}
    p.escrever = {c: p.conteudo[c] for c in p.novos + p.alterados} | p.estado
    p.bloqueios +=[(c, r) for c, d in p.estado.items() for r in analisar(c, d)]

# ── Trinco, escrita e commit ─────────────────────────────────────────────────
def _dir_comum(repo: Path) -> Path:
    return Path(_txt(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))

@contextlib.contextmanager
def _trinco(comum: Path):  # noqa: ANN202
    """Trinco exclusivo do kernel (como em sincronizar.py): sem trinco órfão."""
    (comum / "docs-sync").mkdir(exist_ok=True)
    f = (comum / "docs-sync" / "trinco").open("a+b")
    try:
        f.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise Recusa("trinco-ocupado") from None
    try:
        yield
    finally:
        f.close()

def _entrada_indice(wt: Path, caminho: str) -> tuple[str, str] | None:
    """(modo, objeto) da entrada do índice (`git ls-files -s`); None = sem entrada.
    Mais de uma, fase de conflito ou formato inesperado = recusa."""
    linhas = [e.partition(b"\t") for e in _git(wt, "ls-files", "-s", "-z", "--", caminho).split(b"\0") if e]
    campos = [m.decode("ascii", "replace").split() for m, _, n in linhas if n.decode("utf-8", "replace") == caminho]
    if not campos:
        return None
    if len(campos) > 1 or len(campos[0]) != 3 or campos[0][2] != "0" or not SHA40.fullmatch(campos[0][1]):
        raise Recusa("indice-alterado", caminho)
    return campos[0][0], campos[0][1]

def _reconfirmar(p: SimpleNamespace, caminhos: list[str], escrito: bool) -> None:
    """Relê HEAD, ramo, worktree (limpa; antes do commit, o índice e os ficheiros = o preparado)."""
    if _txt(p.wt, "rev-parse", "--verify", "HEAD^{commit}") != p.head:
        raise Recusa("head-mudou")
    if _git(p.wt, "symbolic-ref", "-q", "HEAD", ok=(0, 1)).decode().strip() != "refs/heads/" + RAMO:
        raise Recusa("destino-noutro-ramo")
    sujo = {e[3:].decode("utf-8", "replace") for e in _git(
        p.wt, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames").split(b"\0") if e}
    if sujo - (set(caminhos) if escrito else set()):
        raise Recusa("destino-sujo")
    for c in caminhos:
        _destino_seguro(p.wt, c)
        if escrito:
            entrada = _entrada_indice(p.wt, c)
            if entrada is not None and entrada[0] != "100644":  # symlink, executável...
                raise Recusa("indice-alterado", c)
            indice = None if entrada is None else _git(p.wt, "cat-file", "blob", entrada[1])  # em falta = 4
            ficheiro = _alvo(p.wt, c)
            if {indice, ficheiro.read_bytes() if ficheiro.is_file() else None} != {p.escrever.get(c)}:
                raise Recusa("indice-alterado", c)

def _espacos_ok(cwd: Path, *args: str) -> bool:
    """`git diff --check`: sem problemas = saída vazia (rc 0, ou 1 com --no-index)."""
    rc, out = _exec(cwd, "diff", "--check", "--no-renames", *args)
    return rc in (0, 1) and not out.strip()

def _verificar_previa(p: SimpleNamespace) -> None:
    """Guia manual, refs locais, antes de escrever (dry-run incluído): `diff --check` (cópia fora
    do repositório; falha fechada) e HEAD..origin/<ramo> só com caminhos permitidos."""
    if p.sem_alteracoes:
        return
    with tempfile.TemporaryDirectory() as t:
        Path(t, "a").mkdir()
        for c, dados in p.escrever.items():
            alvo = Path(t, "b", *c.split("/"))
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.write_bytes(dados)
        if not _espacos_ok(Path(t), "--no-index", "a", "b"):
            raise Falha("diff-check")
    remoto = _ref_local(p.wt, REMOTO_RAMO)
    if remoto and not _nomes(_git(p.wt, "diff", "--name-only", "-z", "--no-renames", remoto,
                                  "HEAD")) <= p.permitidos:
        raise Falha("diff-origem-fora-da-allowlist")

def aplicar(p: SimpleNamespace, agora: datetime | None = None) -> str | None:
    """Escreve e commita; devolve o SHA do commit novo (None = sem alterações)."""
    if p.estado is None:
        preparar_estado(p, agora)
    if p.bloqueios:
        raise Bloqueio(p.bloqueios)
    if p.sem_alteracoes:
        return None
    caminhos = sorted(set(p.escrever) | set(p.removidos))
    _verificar_previa(p)
    _reconfirmar(p, caminhos, escrito=False)
    marcador = p.gitdir / MARCADOR
    marcador.write_text(json.dumps({"fonte": p.fonte, "head": p.head, "caminhos": caminhos}), "utf-8")
    # Qualquer erro daqui até ao fim deixa o marcador: a seguinte dá 5 e --recuperar repõe.
    for c, dados in p.escrever.items():
        _alvo(p.wt, c).parent.mkdir(parents=True, exist_ok=True)
        _alvo(p.wt, c).write_bytes(dados)
    for c in p.removidos:
        _alvo(p.wt, c).unlink(missing_ok=True)
    _git(p.wt, "add", "-A", "--", *caminhos)
    if not _nomes(_git(p.wt, "diff", "--cached", "--name-only", "-z", "--no-renames")) <= p.permitidos:
        raise Falha("indice-fora-da-allowlist")
    if not _espacos_ok(p.wt, "--cached"):  # o mesmo `diff --check`, agora sobre o índice
        raise Falha("diff-check")
    _reconfirmar(p, caminhos, escrito=True)  # imediatamente antes do commit
    _git(p.wt, "commit", "--no-verify", "-q", "-m", p.titulo, "-m", f"Fonte: {p.fonte}", "-m", TRAILER)
    novo = _txt(p.wt, "rev-parse", "--verify", "HEAD^{commit}")
    if _txt(p.wt, "rev-parse", novo + "^") != p.head:
        raise Falha("pai-inesperado")
    if not _nomes(_git(p.wt, "diff-tree", "--no-commit-id", "--name-only", "-r", "-z",
                       "--no-renames", novo)) <= p.permitidos:
        raise Falha("commit-fora-da-allowlist")
    marcador.unlink()
    return novo

def recuperar(wt: Path, gitdir: Path) -> list[str] | None:
    """Repõe exatamente os caminhos do marcador (restore / rm --cached); nunca reset
    nem clean. Recusa (3) se o HEAD já não for o do marcador. None = sem marcador."""
    marcador = gitdir / MARCADOR
    if not marcador.exists():
        return None
    try:
        dados = json.loads(marcador.read_text(encoding="utf-8"))
        caminhos, head = dados["caminhos"], dados["head"]
        ok = bool(SHA40.fullmatch(head)) and isinstance(caminhos, list) and all(
            c in (ESTADO_MD, MANIFESTO) or (caminho_valido(c) and not c.startswith(PREFIXO_ESTADO))
            for c in caminhos)
    except (OSError, ValueError, KeyError, TypeError):
        ok = False
    if not ok:
        raise RecuperacaoNecessaria("marcador-ilegivel")
    if _txt(wt, "rev-parse", "--verify", "HEAD^{commit}") != head:
        raise Recusa("head-mudou-desde-o-marcador")  # o marcador fica para inspeção manual
    for c in caminhos:
        _destino_seguro(wt, c)
        if ler_blob(wt, "HEAD", c)[0] is not None:
            _git(wt, "restore", "--source=HEAD", "--staged", "--worktree", "--", c)
        else:
            _git(wt, "rm", "--cached", "-q", "--ignore-unmatch", "--", c)
            _alvo(wt, c).unlink(missing_ok=True)
    marcador.unlink()
    return caminhos

# ── Log e CLI ────────────────────────────────────────────────────────────────
def registar(repo: Path, ctx: dict) -> None:  # JSONL só acrescentado no git-dir comum; nunca conteúdo
    pasta = _dir_comum(repo) / "docs-sync"
    pasta.mkdir(exist_ok=True)
    data = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with (pasta / "log.jsonl").open("a", encoding="utf-8") as f:
        f.write(redigir(json.dumps({"data": data, **ctx}, ensure_ascii=False)) + "\n")

class _Parser(argparse.ArgumentParser):
    def error(self, message: str):  # noqa: ANN201 — argumentos maus = recusa (3), não 2
        raise Recusa("argumentos")

def _parser() -> argparse.ArgumentParser:
    ap = _Parser(description=f"Sincroniza a documentação da main para o ramo {RAMO} "
                 "(commit local; nunca push).", allow_abbrev=False)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--dry-run", action="store_true", help="omissão: só mostra o plano")
    g.add_argument("--aplicar", action="store_true")
    g.add_argument("--recuperar", action="store_true")
    ap.add_argument("--fonte", default="main", help="commit da main (omissão: a ponta)")
    ap.add_argument("--worktree", help="deve coincidir com a worktree do ramo")
    ap.add_argument("--head-esperado", help="HEAD do ramo documental esperado")
    ap.add_argument("--repo", help="repositório de onde ler (omissão: pasta do módulo)")
    ap.add_argument("--silencioso", action="store_true", help="devolve sempre 0")
    return ap

def _executar(a: argparse.Namespace, repo: Path, ctx: dict, linhas: list[str]) -> None:
    if a.recuperar:
        with _trinco(_dir_comum(repo)):
            wt = descobrir_worktree(repo, a.worktree)
            feitos = recuperar(wt, Path(_txt(wt, "rev-parse", "--absolute-git-dir")))
        ctx["resultado"] = "sem-marcador" if feitos is None else "recuperado"
        linhas.append("nada a recuperar" if feitos is None else f"recuperado: {len(feitos)} caminho(s)")
        return
    with _trinco(_dir_comum(repo)) if a.aplicar else contextlib.nullcontext():
        p = construir_plano(repo, a.fonte, a.worktree, a.head_esperado)
        ctx.update(fonte=p.fonte, head_antes=p.head)
        preparar_estado(p)  # o dry-run gera e analisa o estado como o --aplicar
        linhas += relatorio(p, a.aplicar)
        if p.bloqueios:
            raise Bloqueio(p.bloqueios)
        if not a.aplicar:
            _verificar_previa(p)  # mesmos códigos de saída que o --aplicar
            ctx["resultado"] = "dry-run"
            return
        novo = aplicar(p)
    ctx["resultado"], ctx["head_depois"] = ("sem alterações" if novo is None else "sincronizado"), novo
    if novo is None:
        linhas.append("sem alterações: nenhum commit criado")
        return
    linhas += [f"sincronizado: commit {novo}",
               "publicação (NÃO executada; exige aprovação humana explícita):",
               f'  git -C "{p.wt}" push origin {RAMO}']
    if (remoto := _ref_local(p.wt, REMOTO_RAMO)) and (  # só refs locais já existentes
            n := int(_txt(p.wt, "rev-list", "--count", f"{remoto}..HEAD"))):
        linhas.append(f"aviso: o ramo local está {n} commit(s) à frente de origin/{RAMO}")

def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # Modo e --repo lidos em bruto: o log existe mesmo que o parsing falhe.
    repo_arg = next((argv[i + 1] for i in range(len(argv) - 1)
                     if argv[i] == "--repo" and not argv[i + 1].startswith("-")), None)
    repo_arg = next((x[7:] for x in argv if x.startswith("--repo=")), repo_arg)
    modo = "aplicar" if "--aplicar" in argv else "recuperar" if "--recuperar" in argv else "dry-run"
    ctx: dict = {"modo": modo, "fonte": None, "head_antes": None, "head_depois": None,
                 "bloqueios": [], "resultado": "falhou", "codigo": FALHOU, "erro": None}
    linhas: list[str] = []
    repo = Path(__file__).resolve().parent
    try:
        repo = Path(repo_arg).resolve() if repo_arg else repo
        a = _parser().parse_args(argv)
        ctx["modo"] = "aplicar" if a.aplicar else "recuperar" if a.recuperar else "dry-run"
        _executar(a, repo, ctx, linhas)
        ctx["codigo"] = OK
    except Erro as e:
        ctx.update(codigo=e.codigo, resultado=_RESULTADOS[e.codigo], erro=e.regra)
        if isinstance(e, Bloqueio):
            ctx["bloqueios"] = [{"caminho": c, "regra": r} for c, r in e.bloqueios]
            linhas += [x for c, r in e.bloqueios if (x := f"  BLOQUEADO: {c} [{r}]") not in linhas]
        linhas.append(f"{ctx['resultado']}: {e.regra} {e.detalhe}".rstrip())
    except Exception as e:  # noqa: BLE001 — nunca o texto cru da exceção
        ctx["erro"] = type(e).__name__
        linhas.append(f"falhou: erro inesperado ({type(e).__name__})")
    if ctx["modo"] != "dry-run" or ctx["erro"] == "argumentos":  # argumentos inválidos também ficam no log
        try:
            registar(repo, ctx)
        except Exception as e:  # noqa: BLE001
            linhas.append(f"aviso: log indisponível ({type(e).__name__})")
    if "--silencioso" in argv:
        print(redigir(f"docs_sync: {ctx['resultado']} (saída {ctx['codigo']})"), file=sys.stderr)
        return OK
    print(redigir("\n".join(linhas)))
    return ctx["codigo"]

if __name__ == "__main__":
    for _f in (sys.stdout, sys.stderr):
        _f.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
