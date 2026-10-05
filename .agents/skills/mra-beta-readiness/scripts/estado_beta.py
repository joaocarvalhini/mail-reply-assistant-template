"""Digest compacto do estado da beta, a partir das fontes canónicas.

Lê as secções por título (nunca por número de linha) e devolve, com a linha
onde cada coisa está hoje:
  - BETA-ARCHITECTURE §0: estado das frentes e o SHA contra o qual foi verificado;
  - BETA-ARCHITECTURE §12: macros, dependências, caminho crítico, gate acima da numeração;
  - ROADMAP.md: callouts AGORA, PRÓXIMOS GRANDES GATES e DEPENDÊNCIAS EXTERNAS;
  - runbook de host: lacunas abertas;
  - Git: commits em `main` desde o SHA do §0 que tocam caminhos da beta, e as
    branches com worktree (trabalho em curso).

Não decide prioridades nem resolve divergências: mostra-as. Título em falta →
erro (código 2), nunca um digest parcial calado. Não grava ficheiros.

    python .agents/skills/mra-beta-readiness/scripts/estado_beta.py
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

RAIZ_POR_OMISSAO = Path(__file__).resolve().parents[4]
ARQUITETURA = "docs/architecture/BETA-ARCHITECTURE.md"
ROADMAP = "ROADMAP.md"
HOST = "docs/template/como-preparar-um-host.md"
# Caminhos cujo movimento em main pode desatualizar o §0.
CAMINHOS_DA_BETA = ("app/", "sincronizar.py", "provisionador.py", "nucleo/", "comercio/", "correio/",
                    "ia/", "admissao/", "descoberta/", "deploy/", "website/functions/", ARQUITETURA,
                    ROADMAP)


class FonteEmFalta(Exception):
    pass


# --------------------------------------------------------------------------
# Markdown por estrutura
# --------------------------------------------------------------------------

def _nivel(linha: str) -> int:
    m = re.match(r"^(#{1,6})\s", linha)
    return len(m[1]) if m else 0


def seccao(linhas: list[str], prefixo: str, fonte: str) -> tuple[int, int]:
    """(início, fim) da secção cujo título começa por `prefixo`; acaba no
    próximo título de nível igual ou superior. Índices 0-based."""
    for i, l in enumerate(linhas):
        n = _nivel(l)
        if n and l[n:].strip().startswith(prefixo):
            fim = next((j for j in range(i + 1, len(linhas)) if 0 < _nivel(linhas[j]) <= n), len(linhas))
            return i, fim
    raise FonteEmFalta(f"{fonte}: não há título a começar por «{prefixo}»")


def tabela(linhas: list[str], inicio: int, fim: int, depois_de: str | None = None) -> tuple[int, list[list[str]]]:
    """A primeira tabela markdown do intervalo (depois da linha que contém
    `depois_de`, se dado): (linha 0-based do cabeçalho, linhas de dados)."""
    i = inicio
    if depois_de:
        i = next((k for k in range(inicio, fim) if depois_de in linhas[k]), None)
        if i is None:
            raise FonteEmFalta(f"não há «{depois_de}» na secção")
    while i < fim and not linhas[i].lstrip().startswith("|"):
        i += 1
    if i >= fim:
        raise FonteEmFalta("tabela em falta na secção")
    cabecalho, linhas_dados = i, []
    for k in range(i + 2, fim):
        l = linhas[k].strip()
        if l.startswith(">"):
            l = l.lstrip("> ").strip()
        if not l.startswith("|"):
            break
        linhas_dados.append([c.strip() for c in l.strip("|").split("|")])
    return cabecalho, linhas_dados


def callout(linhas: list[str], titulo: str, fonte: str) -> tuple[int, list[str]]:
    """Um callout `> [!tipo] TÍTULO`: (linha 0-based, conteúdo sem `> `)."""
    for i, l in enumerate(linhas):
        m = re.match(r"^>\s*\[![a-z]+\]\s*(.+)$", l)
        if m and m[1].strip().startswith(titulo):
            corpo = []
            for k in range(i + 1, len(linhas)):
                if not linhas[k].startswith(">"):
                    break
                corpo.append(linhas[k][1:].strip())
            return i, corpo
    raise FonteEmFalta(f"{fonte}: não há callout «{titulo}»")


def _limpo(texto: str) -> str:
    return re.sub(r"\*\*|`", "", texto).strip()


def _negritos(corpo: list[str]) -> list[str]:
    return [_limpo(m) for l in corpo for m in re.findall(r"\*\*(.+?)\*\*", l)
            if l.startswith("**")]


# --------------------------------------------------------------------------
# Extração
# --------------------------------------------------------------------------

def _ler(raiz: Path, rel: str) -> list[str]:
    f = raiz / rel
    if not f.is_file():
        raise FonteEmFalta(f"{rel}: ficheiro em falta")
    return f.read_text(encoding="utf-8").splitlines()


def arquitetura(raiz: Path) -> dict:
    l = _ler(raiz, ARQUITETURA)
    i0, f0 = seccao(l, "0.", ARQUITETURA)
    linha_estado = next((k for k in range(i0, f0) if l[k].startswith("Estado das frentes")), None)
    if linha_estado is None:
        raise FonteEmFalta(f"{ARQUITETURA} §0: falta a frase «Estado das frentes»")
    verificado = re.search(r"a (\d{4}-\d{2}-\d{2}).*?@ `([0-9a-f]{7,40})`", l[linha_estado])
    cab, linhas = tabela(l, linha_estado, f0)
    frentes: dict[str, list[str]] = {}
    entregues: set[str] = set()
    for frente, estado, *resto in linhas:
        frentes.setdefault(_limpo(estado), []).append(_limpo(frente))
        if _limpo(estado) == "IMPLEMENTED":
            entregues |= set(re.findall(r"\bM\d\b", " ".join([frente, *resto])))

    i12, f12 = seccao(l, "12.", ARQUITETURA)
    cab12, macros = tabela(l, i12, f12)
    ic, fc = seccao(l, "Caminho crítico", ARQUITETURA)
    caminho = next((k for k in range(ic + 1, fc) if l[k].startswith("**M")), None)
    gate = next((k for k in range(ic, fc) if "Gate acima da numeração" in l[k]), None)
    texto_gate = ""
    if gate is not None:
        partes = []
        for k in range(gate, fc):
            if not l[k].startswith(">"):
                break
            partes.append(l[k].lstrip("> ").strip())
        texto_gate = _limpo(" ".join(partes).split(":", 1)[-1])
    return {
        "fonte": ARQUITETURA,
        "estado": {"linha": cab + 1, "verificado_em": verificado[1] if verificado else None,
                   "sha": verificado[2] if verificado else None, "frentes": frentes,
                   "marcos_com_entregas": sorted(entregues)},
        "macros": {"linha": cab12 + 1, "itens": [
            {"id": _limpo(m[0]), "nome": _limpo(m[1]), "depende_de": _limpo(m[3])} for m in macros]},
        "caminho_critico": {"linha": caminho + 1, "texto": _limpo(l[caminho]).rstrip(".")} if caminho else None,
        "gate": {"linha": gate + 1, "texto": texto_gate} if gate is not None else None,
    }


def roadmap(raiz: Path) -> dict:
    l = _ler(raiz, ROADMAP)
    atualizado = next((re.sub(r"^updated:\s*", "", x).strip('" ') for x in l[:20]
                       if x.startswith("updated:")), None)
    ia, agora = callout(l, "AGORA", ROADMAP)
    ig, gates = callout(l, "PRÓXIMOS GRANDES GATES", ROADMAP)
    ie, dep = callout(l, "DEPENDÊNCIAS EXTERNAS", ROADMAP)
    externas = []
    for x in dep:
        if x.startswith("| E") and "|" in x[1:]:
            c = [y.strip() for y in x.strip("|").split("|")]
            externas.append({"id": c[0], "dependencia": _limpo(c[1]), "bloqueia": _limpo(c[2])})
    return {
        "fonte": ROADMAP,
        "atualizado": atualizado,
        "agora": {"linha": ia + 1, "itens": _negritos(agora)},
        "gates": {"linha": ig + 1, "itens": _negritos(gates)},
        "externas": {"linha": ie + 1, "itens": externas},
    }


def host(raiz: Path) -> dict:
    l = _ler(raiz, HOST)
    i, f = seccao(l, "Abertas", HOST)
    cab, linhas = tabela(l, i, f)
    return {"fonte": HOST, "linha": cab + 1,
            "abertas": [{"id": _limpo(x[0]), "lacuna": _limpo(x[1])[:140]} for x in linhas]}


def git(raiz: Path, sha: str | None) -> dict:
    def correr(*a: str) -> str | None:
        p = subprocess.run(["git", *a], cwd=raiz, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        return p.stdout if p.returncode == 0 else None

    saida: dict = {"main": None, "desde_o_estado": None, "branches_em_curso": []}
    main = correr("rev-parse", "--short", "main")
    if main is None:
        return saida
    saida["main"] = main.strip()
    if sha:
        log = correr("log", "--format=%h %s", f"{sha}..main", "--", *CAMINHOS_DA_BETA)
        total = correr("rev-list", "--count", f"{sha}..main")
        if log is not None and total is not None:
            linhas = [x for x in log.splitlines() if x]
            saida["desde_o_estado"] = {"commits": int(total), "em_caminhos_da_beta": len(linhas),
                                       "recentes": linhas[:8]}
    arvores = correr("worktree", "list", "--porcelain") or ""
    saida["branches_em_curso"] = sorted({x.split("refs/heads/", 1)[1] for x in arvores.splitlines()
                                         if x.startswith("branch refs/heads/")} - {"main"})
    return saida


def divergencias(a: dict, r: dict) -> list[str]:
    """Sinais, não conclusões: marcos que o AGORA do ROADMAP ainda dá como
    trabalho atual e que o §0 já mostra com entregas IMPLEMENTED."""
    agora = set(re.findall(r"\bM\d\b", " ".join(r["agora"]["itens"])))
    comuns = sorted(agora & set(a["estado"]["marcos_com_entregas"]))
    if not comuns:
        return []
    return [f"o AGORA do ROADMAP ({r['fonte']}:{r['agora']['linha']}, updated {r['atualizado']}) cita "
            f"{', '.join(comuns)}; o §0 ({a['fonte']}:{a['estado']['linha']}) mostra entregas IMPLEMENTED "
            f"desses marcos. Confirmar qual está atual antes de priorizar."]


def digest(raiz: Path) -> dict:
    a = arquitetura(raiz)
    r = roadmap(raiz)
    return {"esquema": "mra-estado-beta/1", "arquitetura": a, "roadmap": r,
            "host": host(raiz), "git": git(raiz, a["estado"]["sha"]), "divergencias": divergencias(a, r)}


# --------------------------------------------------------------------------
# Saída
# --------------------------------------------------------------------------

def texto(d: dict) -> str:
    a, r, h, g = d["arquitetura"], d["roadmap"], d["host"], d["git"]
    e = a["estado"]
    o = [f"FONTE {a['fonte']}:{e['linha']} — estado das frentes verificado a {e['verificado_em']} "
         f"contra main@{e['sha']}"]
    if g["desde_o_estado"]:
        s = g["desde_o_estado"]
        o.append(f"  main@{g['main']} tem {s['commits']} commit(s) desde então; "
                 f"{s['em_caminhos_da_beta']} tocam caminhos da beta (o §0 pode estar desatualizado):")
        o += [f"    {x}" for x in s["recentes"]]
    elif g["main"] is None:
        o.append("  Git indisponível: frescura do §0 por verificar")
    for estado in sorted(e["frentes"], key=lambda x: (x != "IMPLEMENTED", x)):
        frentes = e["frentes"][estado]
        if estado == "IMPLEMENTED":
            o.append(f"  IMPLEMENTED: {len(frentes)} frentes")
        else:
            o.append(f"  {estado}: " + "; ".join(frentes))
    if a["caminho_critico"]:
        o.append(f"CAMINHO CRÍTICO ({a['fonte']}:{a['caminho_critico']['linha']}): {a['caminho_critico']['texto']}")
    o.append(f"MACROS ({a['fonte']}:{a['macros']['linha']}): " + " · ".join(
        f"{m['id']} {m['nome']} ← {m['depende_de']}" for m in a["macros"]["itens"]))
    if a["gate"]:
        o.append(f"GATE ({a['fonte']}:{a['gate']['linha']}): {a['gate']['texto']}")
    o.append(f"ROADMAP (updated {r['atualizado']}) AGORA ({r['fonte']}:{r['agora']['linha']}): "
             + " | ".join(r["agora"]["itens"]))
    o.append(f"ROADMAP PRÓXIMOS GATES ({r['fonte']}:{r['gates']['linha']}): " + " | ".join(r["gates"]["itens"]))
    o.append(f"DEPENDÊNCIAS EXTERNAS ({r['fonte']}:{r['externas']['linha']}):")
    o += [f"  {x['id']} {x['dependencia']} → bloqueia: {x['bloqueia']}" for x in r["externas"]["itens"]]
    o.append(f"HOST, LACUNAS ABERTAS ({h['fonte']}:{h['linha']}):")
    o += [f"  {x['id']} {x['lacuna']}" for x in h["abertas"]]
    for x in d["divergencias"]:
        o.append(f"DIVERGÊNCIA (sinal): {x}")
    if g["branches_em_curso"]:
        o.append("BRANCHES COM WORKTREE (trabalho em curso): " + ", ".join(g["branches_em_curso"]))
    return "\n".join(o)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Digest do estado da beta a partir das fontes canónicas.")
    p.add_argument("--json", action="store_true")
    p.add_argument("--raiz", type=Path, default=RAIZ_POR_OMISSAO, help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")
    try:
        d = digest(a.raiz.resolve())
    except FonteEmFalta as exc:
        print(f"erro: fonte fora da estrutura esperada: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(d, ensure_ascii=False, indent=1) if a.json else texto(d))
    return 0


if __name__ == "__main__":
    sys.exit(main())
