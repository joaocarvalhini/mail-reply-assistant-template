"""Mede o classificador contra o histórico do repositório (grátis, sem rede).

Para cada commit sem merge que muda código e testes ao mesmo tempo, classifica
só os caminhos que não são testes e pergunta: os testes que o commit mudou
estão nos checks escolhidos? Compara com a seleção do Dev Supervisor para os
mesmos caminhos (a baseline sem skill). Só conta caminhos que ainda existem
em HEAD, porque o grafo e as regras são os de hoje.

Também dá a distribuição de risco por commit, o tempo estimado dos checks
dirigidos contra o da porta do Supervisor (tempos medidos em TEMPO_S) e um
proxy de coincidência: quantas das unidades de teste escolhidas pelo alvo o
mesmo commit também alterou. Não é precisão nem um limite dela: erra nos dois
sentidos (um teste escolhido e não alterado pode ter sido necessário; um
teste alterado pode ter sido irrelevante para a mudança medida).

    python .agents/skills/mra-change-impact/scripts/medir_historico.py [--ate REF] [--max N]

Isto é recall retrospetivo no recorte histórico definido, com as regras e o
grafo de hoje e só sobre commits que alteraram código e testes que ainda
existem. Não é previsão de recall futuro: as regras foram escritas por quem
conhece este histórico (overfitting possível); não mede falsos negativos que
historicamente ninguém testou; não mede precisão global; o alvo pode pedir
checks desnecessários.
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import classificar as c  # noqa: E402

SEMPRE = {"py:test_assistente", "py:test_shopify", "py:test_descoberta", "npm:app"}


def _git(raiz: Path, *a: str) -> str:
    return subprocess.run(["git", *a], cwd=raiz, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", check=True).stdout


def check_do_teste(t: str) -> str:
    """O id de check que corre este ficheiro de teste."""
    if "/" not in t:
        return f"py:{t[:-3]}"
    if t.startswith("tools/"):
        return "supervisor"
    if t.startswith("app/ui/"):
        return "npm:app-ui"
    if t.startswith("app/"):
        return "npm:app"
    if t.startswith("website/"):
        return "npm:website"
    return t


def cobertos_pelo_alvo(r: dict) -> set[str]:
    ids = set()
    for ch in r["checks"]["alvo"]:
        if ch["id"].startswith("node:"):
            ids.add("npm:" + ch["cwd"])  # node --test dirigido ao pacote
            ids |= {f"{ch['cwd']}/{f}" for f in ch["argv"][2:]}
        ids.add(ch["id"])
    return ids


def unidades_do_alvo(r: dict) -> set[str]:
    """As unidades de teste do alvo no mesmo espaço que check_do_teste (py:X,
    npm:<pacote>, supervisor); a triagem e os testes da camada ficam de fora."""
    unidades = set()
    for ch in r["checks"]["alvo"]:
        if ch["id"].startswith(("py:", "npm:")) or ch["id"] == "supervisor":
            unidades.add(ch["id"] if ch["id"] != "npm:app-ui-build" else "npm:app-ui")
        elif ch["id"].startswith("node:"):
            unidades.add("npm:" + ch["cwd"])
    return unidades


def cobertos_pela_porta(sup, raiz: Path, caminhos: list[str]) -> set[str]:
    ctx = SimpleNamespace(suites=sup.suites_do_repositorio("python"), cfg=SimpleNamespace(suites=None), raiz=raiz)
    ids = set()
    for s in sup.selecionar_suites(ctx, caminhos):
        nomes = {"python": {f"py:{m}" for m in sup.CI_PYTHON}, "app": {"npm:app"}, "website": {"npm:website"},
                 "app-ui": {"npm:app-ui"}, "dev-supervisor": {"supervisor"}}
        ids |= nomes.get(s.nome, {f"py:{s.nome}"} if s.nome.startswith("test_") else set())
    return ids


def tempo(ids: list[dict]) -> float:
    return round(sum(ch["tempo_s"] for ch in ids), 1)


def tempo_porta(r: dict) -> float:
    t = 0.0
    for s in r["checks"]["porta"] or []:
        if s["nome"] == "python":
            t += sum(c.TEMPO_S[f"py:{m}"] for m in ("test_assistente", "test_shopify", "test_descoberta"))
        elif s["nome"].startswith("eval-"):
            t += c.TEMPO_S["eval-triagem:" + s["nome"].split("-", 1)[1]]
        elif s["nome"] == "dev-supervisor":
            t += c.TEMPO_S["supervisor"]
        elif s["nome"] in ("app", "website"):
            t += c.TEMPO_S[f"npm:{s['nome']}"]
        else:
            t += c.TEMPO_S.get(f"py:{s['nome']}", c._TEMPO_POR_OMISSAO)
    return round(t, 1)


def medir(raiz: Path, ate: str, maximo: int | None) -> dict:
    regras = c.carregar_regras()
    sup = c.carregar_supervisor(raiz)
    grafo = c.Grafo(raiz)
    existentes = set(c._ficheiros(raiz))
    shas = _git(raiz, "rev-list", "--no-merges", ate).split()[:maximo]
    riscos: dict[str, int] = {}
    linhas = []
    for sha in shas:
        mudados = [p for p in _git(raiz, "show", "--name-only", "--format=", sha).splitlines() if p]
        if not mudados:
            continue
        r_todos = c.classificar(mudados, raiz, regras, sup=sup, grafo=grafo)
        riscos[r_todos["risco"]] = riscos.get(r_todos["risco"], 0) + 1
        testes = [p for p in mudados if p in existentes and c._e_teste(p)]
        codigo = [p for p in mudados if p in existentes and not c._e_teste(p)
                  and not p.startswith("tools/") and not p.endswith(".md")]
        if not testes or not codigo:
            continue
        r = c.classificar(codigo, raiz, regras, sup=sup, grafo=grafo)
        alvo = cobertos_pelo_alvo(r)
        porta = cobertos_pela_porta(sup, raiz, codigo)
        esperados = {check_do_teste(t) for t in testes}
        unidades = unidades_do_alvo(r)
        linhas.append({
            "unidades_alvo": len(unidades), "unidades_alvo_alteradas": len(unidades & esperados),
            "sha": sha[:8], "codigo": len(codigo), "esperados": sorted(esperados),
            "alvo": sorted(esperados & alvo), "porta": sorted(esperados & porta),
            "nao_sempre": sorted(esperados - SEMPRE),
            "alvo_nao_sempre": sorted((esperados - SEMPRE) & alvo),
            "porta_nao_sempre": sorted((esperados - SEMPRE) & porta),
            "falhou_alvo": sorted(esperados - alvo),
            "tempo_alvo": tempo(r["checks"]["alvo"]), "tempo_porta": tempo_porta(r),
        })

    def recall(chave_ok: str, chave_total: str) -> tuple[int, int]:
        return sum(len(l[chave_ok]) for l in linhas), sum(len(l[chave_total]) for l in linhas)

    a_ok, a_tot = recall("alvo", "esperados")
    p_ok, p_tot = recall("porta", "esperados")
    an_ok, an_tot = recall("alvo_nao_sempre", "nao_sempre")
    pn_ok, pn_tot = recall("porta_nao_sempre", "nao_sempre")
    falhas: dict[str, int] = {}
    for l in linhas:
        for f in l["falhou_alvo"]:
            falhas[f] = falhas.get(f, 0) + 1
    return {
        "commits_vistos": len(shas),
        "commits_com_codigo_e_testes": len(linhas),
        "riscos_por_commit": riscos,
        "recall_alvo": [a_ok, a_tot],
        "recall_porta": [p_ok, p_tot],
        "recall_alvo_fora_das_sempre_ligadas": [an_ok, an_tot],
        "recall_porta_fora_das_sempre_ligadas": [pn_ok, pn_tot],
        "coincidencia_alvo_com_testes_alterados": [sum(l["unidades_alvo_alteradas"] for l in linhas),
                                sum(l["unidades_alvo"] for l in linhas)],
        "unidades_alvo_medianas_por_commit": statistics.median(l["unidades_alvo"] for l in linhas) if linhas else None,
        "testes_falhados_pelo_alvo": dict(sorted(falhas.items(), key=lambda kv: -kv[1])),
        "tempo_mediano_alvo_s": statistics.median(l["tempo_alvo"] for l in linhas) if linhas else None,
        "tempo_mediano_porta_s": statistics.median(l["tempo_porta"] for l in linhas) if linhas else None,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Recall do classificador sobre o histórico.")
    p.add_argument("--ate", default="HEAD")
    p.add_argument("--max", type=int, default=None)
    a = p.parse_args(argv)
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")
    print(json.dumps(medir(c.RAIZ_POR_OMISSAO, a.ate, a.max), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
