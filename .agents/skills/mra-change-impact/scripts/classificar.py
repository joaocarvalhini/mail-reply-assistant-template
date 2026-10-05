"""Classifica o impacto de uma alteração no Mail Reply Assistant.

Dado um diff (--base) ou caminhos prováveis (--caminhos / stdin), devolve em
JSON (esquema mra-impacto/1): domínios, risco, flag humana, contexto do Nível 2
a recuperar, skills a invocar, propriedades de segurança em jogo, checks
dirigidos (do mais barato ao mais caro), a porta do Dev Supervisor e o nível de
eval.

Determinístico, só biblioteca padrão, sem rede. Não corre testes nem chama
modelos: diz o que correr. Na dúvida sobe o risco, nunca o baixa: um caminho
que nenhuma regra conhece fica `nao_classificado` e pede revisão.

Uso, a partir da raiz do repositório:
    python .agents/skills/mra-change-impact/scripts/classificar.py --base main
    python .agents/skills/mra-change-impact/scripts/classificar.py --caminhos nucleo/triagem.py
    git diff --name-only main | python .agents/skills/mra-change-impact/scripts/classificar.py --texto
"""
from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

ESQUEMA = "mra-impacto/1"
AQUI = Path(__file__).resolve().parent
REGRAS = AQUI.parent / "regras.json"
RAIZ_POR_OMISSAO = AQUI.parents[3]

RISCOS = ("low", "medium", "high", "critical")
NIVEIS_EVAL = ("nenhuma", "nao_informativo", "triagem", "pago_condicional", "pago_obrigatorio")

# Pastas cujo código Python entra no grafo de imports. tools/ fica de fora: o
# Supervisor tem a sua própria suite (regra tools/** → check `supervisor`).
PASTAS_PYTHON = ("nucleo", "ia", "comercio", "correio", "descoberta", "admissao", "deploy")
# Pacotes JS/TS: raiz do pacote → pasta dos testes e sufixos dos testes.
PACOTES_JS = {
    "app": ("app/tests", (".test.js",)),
    "website": ("website/tests", (".test.js",)),
    "app/ui": ("app/ui/tests", (".test.ts",)),
}
_SALTAR = ("node_modules/", "/node_modules/", "dist/", "/dist/", "vendor/", "/vendor/")
_IMPORT_JS = re.compile(
    r"""(?:\bfrom\s*|\bimport\s*\(\s*|\bimport\s+|\brequire\s*\(\s*)['"](\.{1,2}/[^'"]+)['"]""")
_EXTENSOES_JS = ("", ".js", ".mjs", ".cjs", ".ts", ".tsx", "/index.js", "/index.ts")

# Tempo de parede medido uma vez nesta máquina (Windows, 2026-10-05), só para
# ordenar do mais barato ao mais caro. Não é contrato; um valor em falta vale
# o de uma suite Python média.
TEMPO_S = {
    "py:test_projecao_app": 0.2, "py:test_lacunas": 0.4, "py:test_shopify": 0.6,
    "py:test_onboarding": 1.2, "py:test_ativacao": 5.4, "py:test_provisionador": 6.2,
    "py:test_sincronizar": 6.9, "py:test_descoberta": 8.4, "py:test_assistente": 31.5,
    "py:test_verificar_host": 57.3,
    "eval-triagem:exemplo": 0.3, "eval-triagem:prova": 0.4,
    "node:app:1": 0.2, "npm:app": 3.3, "node:website:1": 0.1, "npm:website": 0.8,
    "supervisor": 366.0, "skills": 23.0,
}
_TEMPO_POR_OMISSAO = 10.0


# --------------------------------------------------------------------------
# Padrões
# --------------------------------------------------------------------------

def padrao_para_regex(padrao: str) -> re.Pattern[str]:
    """Glob em casefold: `**/` é zero ou mais pastas, `**` atravessa pastas,
    `*` e `?` não; `{a,b}` é alternativa."""
    p = padrao.casefold()
    saida, i = [], 0
    while i < len(p):
        c = p[i]
        if p.startswith("**/", i):
            saida.append("(?:.*/)?")
            i += 3
        elif p.startswith("**", i):
            saida.append(".*")
            i += 2
        elif c == "*":
            saida.append("[^/]*")
            i += 1
        elif c == "?":
            saida.append("[^/]")
            i += 1
        elif c == "{":
            fim = p.index("}", i)
            saida.append("(?:" + "|".join(re.escape(x) for x in p[i + 1:fim].split(",")) + ")")
            i = fim + 1
        else:
            saida.append(re.escape(c))
            i += 1
    return re.compile("^" + "".join(saida) + "$")


def carregar_regras(caminho: Path = REGRAS) -> list[dict]:
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    regras = dados["regras"]
    for r in regras:
        if r["risco"] not in RISCOS:
            raise ValueError(f"risco desconhecido numa regra: {r['risco']}")
        for e in r.get("eval", []):
            if e["nivel"] not in NIVEIS_EVAL:
                raise ValueError(f"nível de eval desconhecido: {e['nivel']}")
        r["_regex"] = [padrao_para_regex(p) for p in r["padroes"]]
    return regras


def regras_que_casam(regras: list[dict], caminho: str) -> list[dict]:
    cf = caminho.casefold()
    return [r for r in regras if any(rx.match(cf) for rx in r["_regex"])]


# --------------------------------------------------------------------------
# Git
# --------------------------------------------------------------------------

def _git(raiz: Path, *args: str) -> str:
    p = subprocess.run(["git", *args], cwd=raiz, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {p.stderr.strip()}")
    return p.stdout


def alteracoes(raiz: Path, base: str) -> tuple[list[str], str, str]:
    """Os caminhos alterados desde o merge-base com `base` (árvore de trabalho
    incluída), mais os não versionados; nos renames entram o antigo e o novo.
    Devolve (caminhos, merge_base, diff em bruto)."""
    mb = _git(raiz, "merge-base", base, "HEAD").strip()
    nomes = _git(raiz, "diff", "--name-status", "-z", "-M", mb).split("\0")
    caminhos: list[str] = []
    i = 0
    while i < len(nomes) and nomes[i]:
        estado = nomes[i]
        n = 2 if estado[:1] in ("R", "C") else 1
        caminhos += nomes[i + 1:i + 1 + n]
        i += 1 + n
    for entrada in _git(raiz, "status", "--porcelain", "-z", "--untracked-files=all").split("\0"):
        if entrada.startswith("?? "):
            caminhos.append(entrada[3:])
    diff = _git(raiz, "diff", "-M", mb)
    return list(dict.fromkeys(c.replace("\\", "/") for c in caminhos if c)), mb, diff


# --------------------------------------------------------------------------
# Supervisor (import read-only)
# --------------------------------------------------------------------------

def carregar_supervisor(raiz: Path) -> ModuleType | None:
    """Importa tools/dev_supervisor.py sem o pôr no sys.path nem escrever
    bytecode. Qualquer falha devolve None e o chamador falha fechado."""
    caminho = raiz / "tools" / "dev_supervisor.py"
    nome = "_mra_dev_supervisor"
    if nome in sys.modules:
        return sys.modules[nome]
    antes = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location(nome, caminho)
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[nome] = mod  # as dataclasses resolvem o módulo por nome
        spec.loader.exec_module(mod)
        for simbolo in ("suites_do_repositorio", "selecionar_suites", "caminhos_sensiveis",
                        "caminho_sensivel", "testes_retirados"):
            if not callable(getattr(mod, simbolo, None)):
                raise AttributeError(simbolo)
        return mod
    except Exception:
        sys.modules.pop(nome, None)
        return None
    finally:
        sys.dont_write_bytecode = antes


def porta_do_supervisor(sup: ModuleType, raiz: Path, caminhos: list[str]) -> list[dict]:
    """As suites que o Supervisor escolheria para estes caminhos, tal como ele
    as escolhe (selecionar_suites com a lista do repositório)."""
    ctx = SimpleNamespace(suites=sup.suites_do_repositorio("python"),
                          cfg=SimpleNamespace(suites=None), raiz=raiz)
    saida = []
    for s in sup.selecionar_suites(ctx, caminhos):
        argv = list(s.argv)
        if argv and argv[-1] == "npm test":
            argv = ["npm", "test"]
        elif argv and Path(argv[0]).stem.casefold() == "npm":
            argv = ["npm", *argv[1:]]
        elif argv and Path(argv[0]).name.casefold().startswith("python"):
            argv[0] = "python"
        saida.append({"nome": s.nome, "cmd": " ".join(argv), "cwd": s.pasta,
                      "env": dict(s.env) if s.formato != "tap" else {}})
    return saida


# --------------------------------------------------------------------------
# Grafo de dependências (imports e literais)
# --------------------------------------------------------------------------

def _ficheiros(raiz: Path) -> list[str]:
    return [c for c in _git(raiz, "ls-files", "-z", "--cached", "--others",
                            "--exclude-standard").split("\0") if c]


def _modulo_para_caminhos(modulo: str) -> list[str]:
    base = modulo.replace(".", "/")
    return [f"{base}.py", f"{base}/__init__.py"]


def _imports_python(origem: str, texto: str) -> set[str]:
    """Os caminhos candidatos que este ficheiro importa (absolutos e relativos)."""
    try:
        arvore = ast.parse(texto)
    except SyntaxError:
        return set()
    pacote = origem.rsplit("/", 1)[0].replace("/", ".") if "/" in origem else ""
    alvos: set[str] = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            for a in no.names:
                partes = a.name.split(".")
                for k in range(1, len(partes) + 1):
                    alvos.update(_modulo_para_caminhos(".".join(partes[:k])))
        elif isinstance(no, ast.ImportFrom):
            if no.level:
                partes = pacote.split(".") if pacote else []
                partes = partes[:len(partes) - (no.level - 1)] if no.level > 1 else partes
                base = ".".join(p for p in partes + ([no.module] if no.module else []) if p)
            else:
                base = no.module or ""
            if base:
                alvos.update(_modulo_para_caminhos(base))
                for k in range(1, base.count(".") + 1):
                    alvos.update(_modulo_para_caminhos(".".join(base.split(".")[:k])))
            for a in no.names:
                alvos.update(_modulo_para_caminhos(f"{base}.{a.name}" if base else a.name))
    return alvos


def _resolver_js(origem: str, especificador: str, existentes: set[str]) -> str | None:
    partes = origem.split("/")[:-1]
    for p in especificador.split("/"):
        if p == "..":
            partes = partes[:-1]
        elif p not in (".", ""):
            partes.append(p)
    base = "/".join(partes)
    for ext in _EXTENSOES_JS:
        if base + ext in existentes:
            return base + ext
    return None


def _e_teste(caminho: str) -> bool:
    if "/" not in caminho:
        return caminho.startswith("test_") and caminho.endswith(".py")
    for _raiz_pkg, (pasta, sufixos) in PACOTES_JS.items():
        if caminho.startswith(pasta + "/") and caminho.endswith(sufixos):
            return True
    return caminho.startswith("tools/test_") and caminho.endswith(".py")


class Grafo:
    """Para cada ficheiro, os testes que dependem dele: por import (fecho
    transitivo, Python e JS) ou por citarem o seu nome num literal."""

    def __init__(self, raiz: Path, extra: list[str] = ()):
        self.raiz = raiz
        todos = _ficheiros(raiz)
        self.existentes = set(todos) | set(extra)
        arestas: dict[str, set[str]] = {}
        for f in todos:
            if any(s in f"/{f}" for s in _SALTAR):
                continue
            if f.endswith(".py") and ("/" not in f or f.split("/", 1)[0] in PASTAS_PYTHON):
                texto = self._ler(f)
                arestas[f] = {c for c in _imports_python(f, texto) if c in self.existentes}
            elif f.endswith((".js", ".mjs", ".cjs", ".ts", ".tsx")) and self._pacote(f):
                texto = self._ler(f)
                alvos = {_resolver_js(f, m, self.existentes) for m in _IMPORT_JS.findall(texto)}
                arestas[f] = {a for a in alvos if a}
        self.arestas = arestas
        self.testes = sorted(f for f in todos if _e_teste(f) and f in arestas)
        self._texto_testes = {t: self._ler(t) for t in self.testes}
        self._fecho: dict[str, set[str]] = {}

    def _ler(self, caminho: str) -> str:
        try:
            return (self.raiz / caminho).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    @staticmethod
    def _pacote(caminho: str) -> str | None:
        melhor = None
        for pkg in PACOTES_JS:
            if caminho.startswith(pkg + "/") and (melhor is None or len(pkg) > len(melhor)):
                melhor = pkg
        return melhor

    def fecho(self, origem: str) -> set[str]:
        if origem not in self._fecho:
            vistos, pilha = set(), [origem]
            while pilha:
                atual = pilha.pop()
                for prox in self.arestas.get(atual, ()):
                    if prox not in vistos:
                        vistos.add(prox)
                        pilha.append(prox)
            self._fecho[origem] = vistos
        return self._fecho[origem]

    def testes_de(self, caminho: str) -> dict[str, str]:
        """teste → porquê (import, literal ou o próprio teste)."""
        achados: dict[str, str] = {}
        if caminho in self.testes:
            achados[caminho] = "o próprio teste mudou"
        nome = caminho.rsplit("/", 1)[-1]
        literal = None
        if nome not in ("__init__.py", "package.json", "README.md") and len(nome) >= 5:
            literal = re.compile(r"(?<![\w.-])" + re.escape(nome) + r"(?![\w-])")
        for t in self.testes:
            if t in achados:
                continue
            if caminho in self.fecho(t):
                achados[t] = "importa"
            elif literal and literal.search(self._texto_testes.get(t, "")):
                achados[t] = "cita o ficheiro"
        return achados


# --------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------

def _check(id_: str, cmd: str, cwd: str = ".", env: dict | None = None,
           etiquetas: tuple[str, ...] = (), requer: str | None = None) -> dict:
    c = {"id": id_, "cmd": cmd, "cwd": cwd, "etiquetas": list(etiquetas),
         "tempo_s": TEMPO_S.get(id_, _TEMPO_POR_OMISSAO)}
    if env:
        c["env"] = env
    if requer:
        c["requer"] = requer
    return c


# Suites Python que lançam scripts locais (bash, PowerShell) em subprocesso.
_COM_SUBPROCESSOS = {"test_assistente", "test_verificar_host", "test_ativacao", "test_sincronizar",
                     "test_descoberta"}


def check_nomeado(id_: str) -> dict:
    if id_ == "npm:app":
        return _check(id_, "npm test", "app")
    if id_ == "npm:website":
        return _check(id_, "npm test", "website")
    if id_ == "npm:app-ui":
        return _check(id_, "npm test", "app/ui", requer="app/ui/node_modules")
    if id_ == "npm:app-ui-build":
        return _check(id_, "npm run build", "app/ui", requer="app/ui/node_modules")
    if id_ == "supervisor":
        return _check(id_, "python -m unittest discover -s tools")
    if id_ == "skills":
        return _check(id_, "python .agents/skills/test_skills_mra.py")
    if id_.startswith("eval-triagem:"):
        loja = id_.split(":", 1)[1]
        return _check(id_, "python eval.py --triagem", env={"LOJA_DIR": f"lojas/{loja}"},
                      etiquetas=("escreve_estado",))
    if id_.startswith("teste:"):
        return check_de_teste(id_.split(":", 1)[1])
    raise ValueError(f"check desconhecido: {id_}")


def check_de_teste(teste: str) -> dict:
    if "/" not in teste:
        mod = teste[:-3]
        return _check(f"py:{mod}", f"python -m unittest {mod}",
                      etiquetas=("subprocessos",) if mod in _COM_SUBPROCESSOS else ())
    if teste.startswith("tools/"):
        return check_nomeado("supervisor")
    for pkg, (pasta, _suf) in sorted(PACOTES_JS.items(), key=lambda kv: -len(kv[0])):
        if teste.startswith(pasta + "/"):
            if pkg == "app/ui":
                return check_nomeado("npm:app-ui")
            rel = teste[len(pkg) + 1:]
            return _check(f"node:{pkg}", f"node --test {rel}", pkg, etiquetas=())
    raise ValueError(f"teste sem comando conhecido: {teste}")


def juntar_checks(checks: list[dict]) -> list[dict]:
    """Deduplica e junta os `node --test` do mesmo pacote num só comando;
    se o `npm test` do pacote já lá está, os dirigidos desse pacote saem."""
    por_id: dict[str, dict] = {}
    ficheiros_node: dict[str, list[str]] = {}
    for c in checks:
        if c["id"].startswith("node:"):
            ficheiros_node.setdefault(c["cwd"], [])
            for f in c["cmd"].split()[2:]:
                if f not in ficheiros_node[c["cwd"]]:
                    ficheiros_node[c["cwd"]].append(f)
        else:
            por_id.setdefault(c["id"], c)
    for pkg, fs in ficheiros_node.items():
        if f"npm:{pkg}" in por_id:
            continue
        id_ = f"node:{pkg}"
        tempo = TEMPO_S.get(f"node:{pkg}:1", 2.0) * len(fs)
        c = _check(id_, "node --test " + " ".join(sorted(fs)), pkg)
        c["tempo_s"] = round(min(tempo, TEMPO_S.get(f"npm:{pkg}", tempo)), 1)
        por_id[id_] = c
    return sorted(por_id.values(), key=lambda c: (("pago" in c["etiquetas"]), c["tempo_s"], c["id"]))


# --------------------------------------------------------------------------
# Rótulos do mapa do Nível 2
# --------------------------------------------------------------------------

_LINHA_TABELA = re.compile(r"^\|\s*(?P<rotulo>[^|]+?)\s*\|\s*(?P<fontes>.+?)\s*\|\s*$")
_LINK_MD = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
_CODIGO = re.compile(r"`([^`]+)`")


def mapa_do_nivel2(raiz: Path) -> dict[str, list[str]]:
    """Rótulo → fontes (links resolvidos a partir da raiz e caminhos em código)
    da tabela de docs/project-memory/README.md."""
    readme = raiz / "docs" / "project-memory" / "README.md"
    mapa: dict[str, list[str]] = {}
    for linha in readme.read_text(encoding="utf-8").splitlines():
        m = _LINHA_TABELA.match(linha)
        if not m or m["rotulo"] in ("Tarefa", "---") or set(m["rotulo"]) <= {"-"}:
            continue
        fontes = []
        for alvo in _LINK_MD.findall(m["fontes"]):
            fontes.append((Path("docs/project-memory") / alvo).as_posix())
        fontes += [c for c in _CODIGO.findall(m["fontes"]) if "/" in c or c.endswith(".py")]
        mapa[m["rotulo"]] = [_normalizar(f) for f in dict.fromkeys(fontes)]
    return mapa


def _normalizar(caminho: str) -> str:
    partes: list[str] = []
    for p in caminho.split("/"):
        if p == "..":
            if partes:
                partes.pop()
        elif p not in (".", ""):
            partes.append(p)
    return "/".join(partes) + ("/" if caminho.endswith("/") else "")


# --------------------------------------------------------------------------
# Classificação
# --------------------------------------------------------------------------

_EXPECT_ALTERADO = re.compile(r'^[+-]\s*"expect[\w]*"\s*:')


def oraculo_alterado(diff: str, sup: ModuleType | None) -> list[str]:
    """Alterações que enfraquecem o que prova a correção: expect* mudados em
    casos.json, testes tirados ou desativados (testes_retirados do Supervisor)."""
    motivos: list[str] = []
    ficheiro = None
    expects: dict[str, int] = {}
    for linha in diff.splitlines():
        if linha.startswith("diff --git "):
            ficheiro = linha.split(" b/", 1)[-1]
            continue
        if ficheiro and re.match(r"^lojas/[^/]+/casos\.json$", ficheiro) \
                and not linha.startswith(("+++", "---")) and _EXPECT_ALTERADO.match(linha):
            expects[ficheiro] = expects.get(ficheiro, 0) + 1
    for f, n in sorted(expects.items()):
        motivos.append(f"{f}: {n} linha(s) expect* alteradas")
    if sup is not None:
        try:
            motivos += sup.testes_retirados(diff)
        except Exception as exc:  # um patch fora do formato não prova nada
            motivos.append(f"diff ilegível para o Supervisor ({type(exc).__name__}): "
                           "testes retirados por verificar")
    return motivos


def _loja(caminho: str) -> str | None:
    m = re.match(r"^lojas/([^/]+)/", caminho, re.IGNORECASE)
    return m.group(1) if m else None


def _resumo(caminhos: list[str], n: int = 3) -> str:
    mais = len(caminhos) - n
    return ", ".join(caminhos[:n]) + (f" e mais {mais}" if mais > 0 else "")


def _limpar(caminho: str) -> str:
    c = caminho.strip().replace("\\", "/")
    while c.startswith("./"):
        c = c[2:]
    return c


def lojas_do_repo(raiz: Path) -> list[str]:
    return sorted(p.name for p in (raiz / "lojas").iterdir() if (p / "loja.toml").is_file())


def classificar(caminhos: list[str], raiz: Path, regras: list[dict], *, diff: str | None = None,
                sup: ModuleType | None | bool = True, grafo: Grafo | None = None) -> dict:
    caminhos = list(dict.fromkeys(_limpar(c) for c in caminhos if c.strip()))
    if sup is True:
        sup = carregar_supervisor(raiz)
    grafo = grafo or Grafo(raiz, extra=caminhos)
    mapa = mapa_do_nivel2(raiz)
    todas_as_lojas = lojas_do_repo(raiz)

    risco = 0
    humano = False
    dominios: list[str] = []
    motivos: list[str] = []
    contexto: list[str] = []
    skills: list[str] = []
    propriedades: list[str] = []
    checks: list[dict] = []
    porque_checks: dict[str, list[str]] = {}
    evals: list[dict] = []
    nao_classificados: list[str] = []
    por_caminho: dict[str, dict] = {}

    def subir(nivel: str, motivo: str) -> None:
        nonlocal risco
        if RISCOS.index(nivel) > risco:
            risco = RISCOS.index(nivel)
        if motivo and motivo not in motivos:
            motivos.append(motivo)

    por_regra: dict[str, tuple[str, list[str]]] = {}

    def acrescentar(lista: list, itens) -> None:
        for i in itens:
            if i not in lista:
                lista.append(i)

    if sup is None:
        humano = True
        subir("high", "governanca_desconhecida: não foi possível importar o Dev Supervisor; "
                      "caminhos sensíveis por verificar")
    else:
        sensiveis = sup.caminhos_sensiveis(caminhos)
        if sensiveis:
            humano = True
            subir("high", "caminho sensível do Supervisor (decisão HUMAN): " + _resumo(sensiveis))
        proibidos = [c for c in caminhos if sup.caminho_sensivel(c)]
        if proibidos:
            humano = True
            subir("critical", "nunca versionar (segredo, base de dados ou casos reais): "
                              + _resumo(proibidos))

    for c in caminhos:
        casadas = regras_que_casam(regras, c)
        info = {"risco": "low", "dominios": [], "testes": {}}
        if not casadas:
            nao_classificados.append(c)
            subir("medium", f"nao_classificado: {c} (nenhuma regra; rever à mão)")
            info["risco"] = "medium"
        for r in casadas:
            acrescentar(dominios, r["dominios"])
            acrescentar(info["dominios"], r["dominios"])
            if RISCOS.index(r["risco"]) > RISCOS.index(info["risco"]):
                info["risco"] = r["risco"]
            subir(r["risco"], None)
            por_regra.setdefault(r["porque"], (r["risco"], []))[1].append(c)
            humano = humano or bool(r.get("humano"))
            acrescentar(contexto, r.get("contexto", []))
            acrescentar(skills, r.get("skills", []))
            acrescentar(propriedades, r.get("propriedades", []))
            for id_ in r.get("checks", []):
                ch = check_nomeado(id_)
                checks.append(ch)
                porque_checks.setdefault(ch["id"], []).append(f"regra: {c}")
            for e in r.get("eval", []):
                loja = _loja(c)
                lojas = [loja] if e["lojas"] == "da_loja" and loja else todas_as_lojas
                item = {"nivel": e["nivel"], "lojas": lojas, "caminho": c}
                if "motivo" in e:
                    item["motivo"] = e["motivo"]
                if "pergunta" in e:
                    item["pergunta"] = e["pergunta"]
                evals.append(item)
        for teste, porque in grafo.testes_de(c).items():
            ch = check_de_teste(teste)
            checks.append(ch)
            porque_checks.setdefault(ch["id"], []).append(f"{porque}: {c}")
            info["testes"][teste] = porque
        info["dominios"].sort()
        info["testes"] = dict(sorted(info["testes"].items()))
        por_caminho[c] = info

    for porque, (nivel_r, cs) in por_regra.items():
        motivos.append(f"{nivel_r}: {porque} ← {_resumo(cs)}")

    # Eval: nível máximo; a triagem corre em todas as lojas com eval ≥ triagem.
    nivel = max((NIVEIS_EVAL.index(e["nivel"]) for e in evals), default=0)
    lojas_eval = sorted({l for e in evals if NIVEIS_EVAL.index(e["nivel"]) >= 2 for l in e["lojas"]})
    for loja in lojas_eval:
        ch = check_nomeado(f"eval-triagem:{loja}")
        checks.append(ch)
        porque_checks.setdefault(ch["id"], []).append("escada de eval: triagem antes de qualquer eval paga")

    oraculo: list[str] | None = None
    if diff is not None:
        oraculo = oraculo_alterado(diff, sup if sup else None)
        if oraculo:
            subir("high", "oraculo_alterado: " + "; ".join(oraculo))

    alvo = juntar_checks(checks)
    for ch in alvo:
        ch["porque"] = sorted(set(porque_checks.get(ch["id"], ["junção de testes do pacote"])))[:6]

    contexto_resolvido = {}
    for rotulo in contexto:
        contexto_resolvido[rotulo] = mapa.get(rotulo)
        if rotulo not in mapa:
            motivos.append(f"contexto_em_falta: o mapa do Nível 2 não tem a linha «{rotulo}»")

    # A ordem das regras nunca muda o resultado: tudo o que é conjunto sai
    # ordenado (há um teste que permuta a tabela).
    evals.sort(key=lambda e: (e["caminho"], NIVEIS_EVAL.index(e["nivel"]), e.get("pergunta", ""),
                              e.get("motivo", "")))
    return {
        "esquema": ESQUEMA,
        "caminhos": caminhos,
        "risco": RISCOS[risco],
        "humano": humano,
        "dominios": sorted(dominios),
        "motivos": sorted(motivos),
        "contexto": dict(sorted(contexto_resolvido.items())),
        "skills": sorted(skills),
        "propriedades": sorted(propriedades),
        "checks": {
            "alvo": alvo,
            "porta": porta_do_supervisor(sup, raiz, caminhos) if sup else None,
        },
        "eval": {
            "nivel": NIVEIS_EVAL[nivel],
            "lojas": lojas_eval,
            "itens": evals,
        },
        "oraculo_alterado": oraculo,
        "nao_classificados": nao_classificados,
        "por_caminho": por_caminho,
    }


# --------------------------------------------------------------------------
# Saída
# --------------------------------------------------------------------------

def texto(r: dict) -> str:
    linhas = [f"risco {r['risco'].upper()}" + (" · HUMAN" if r["humano"] else "")
              + f" · {len(r['caminhos'])} caminho(s) · domínios: {', '.join(r['dominios']) or '—'}"]
    if r["nao_classificados"]:
        linhas.append("NÃO CLASSIFICADOS: " + ", ".join(r["nao_classificados"]))
    for m in r["motivos"]:
        linhas.append(f"  - {m}")
    if r["contexto"]:
        linhas.append("contexto (Nível 2): " + "; ".join(
            f"{k} → {', '.join(v) if v else 'EM FALTA'}" for k, v in r["contexto"].items()))
    if r["skills"]:
        linhas.append("skills: " + ", ".join(r["skills"]))
    if r["propriedades"]:
        linhas.append("propriedades: " + ", ".join(r["propriedades"]))
    e = r["eval"]
    linhas.append(f"eval: {e['nivel']}" + (f" (lojas: {', '.join(e['lojas'])})" if e["lojas"] else ""))
    for item in e["itens"]:
        extra = item.get("pergunta") or item.get("motivo", "")
        linhas.append(f"  - {item['nivel']} ← {item['caminho']}: {extra}")
    if r["oraculo_alterado"]:
        linhas.append("ORÁCULO ALTERADO: " + "; ".join(r["oraculo_alterado"]))
    linhas.append("checks dirigidos (do mais barato):")
    for c in r["checks"]["alvo"]:
        env = " ".join(f"{k}={v}" for k, v in c.get("env", {}).items())
        etq = f" [{', '.join(c['etiquetas'])}]" if c["etiquetas"] else ""
        req = f" (requer {c['requer']})" if c.get("requer") else ""
        linhas.append(f"  ~{c['tempo_s']:>5}s  ({c['cwd']}) {env + ' ' if env else ''}{c['cmd']}{etq}{req}")
    porta = r["checks"]["porta"]
    if porta is None:
        linhas.append("porta do Supervisor: INDISPONÍVEL (import falhou)")
    else:
        linhas.append("porta do Supervisor: " + ", ".join(s["nome"] for s in porta))
    return "\n".join(linhas)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    origem = p.add_mutually_exclusive_group()
    origem.add_argument("--base", help="ref contra a qual comparar (merge-base com HEAD)")
    origem.add_argument("--caminhos", nargs="+", help="caminhos prováveis, antes de haver diff")
    p.add_argument("--raiz", type=Path, default=RAIZ_POR_OMISSAO, help=argparse.SUPPRESS)
    p.add_argument("--texto", action="store_true", help="resumo compacto em vez de JSON")
    a = p.parse_args(argv)
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")
    raiz = a.raiz.resolve()
    regras = carregar_regras()
    diff = None
    try:
        if a.base:
            caminhos, _mb, diff = alteracoes(raiz, a.base)
        elif a.caminhos:
            caminhos = a.caminhos
        elif not sys.stdin.isatty():
            caminhos = [l.strip() for l in sys.stdin.read().splitlines() if l.strip()]
        else:
            p.error("indique --base, --caminhos ou caminhos no stdin")
    except RuntimeError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2
    if not caminhos:
        print("erro: nenhum caminho alterado", file=sys.stderr)
        return 2
    r = classificar(caminhos, raiz, regras, diff=diff)
    print(texto(r) if a.texto else json.dumps(r, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
