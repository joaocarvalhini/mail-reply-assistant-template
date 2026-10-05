"""Inventário de evidência das propriedades de segurança do control plane.

Lê ../propriedades.json, que diz, por propriedade, o que os testes citados
exercitam (alcance, por tipo de teste), o que fica de fora e se há um gate ao
vivo por fechar. É evidência disponível, não garantia universal.

  --verificar         cada teste citado ainda existe com o mesmo nome, cada
                      secção de origem (e de gate) ainda existe (deriva);
  --lacunas           o que não está em evidencia_local, com o que falta;
  --propriedade ID…   alcance, lacunas e comandos estruturados para correr a evidência;
  (sem opções)        resumo: estado, tipos de teste, gate.

Só lê ficheiros do repositório; não corre testes nem acede à rede.

    python .agents/skills/mra-control-plane-safety/scripts/propriedades.py --propriedade membership-fail-closed
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import shlex
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DADOS = AQUI.parent / "propriedades.json"
RAIZ = AQUI.parents[3]
ESTADOS = ("evidencia_local", "evidencia_parcial", "nao_implementada")
TIPOS = ("unitario", "rota", "cliente", "config", "processo")
PACOTES_JS = ("app/ui", "app", "website")  # o mais específico primeiro


class EsquemaInvalido(ValueError):
    pass


def carregar(caminho: Path = DADOS) -> list[dict]:
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    if set(dados.get("estados", {})) != set(ESTADOS) or set(dados.get("tipos", {})) != set(TIPOS):
        raise EsquemaInvalido("o vocabulário de estados/tipos do JSON difere do script")
    props = dados["propriedades"]
    ids = [p["id"] for p in props]
    if len(ids) != len(set(ids)):
        raise EsquemaInvalido("ids de propriedade repetidos")
    for p in props:
        if p["estado"] not in ESTADOS:
            raise EsquemaInvalido(f"{p['id']}: estado desconhecido {p['estado']}")
        for e in p["evidencia"] + p.get("relacionados", []):
            if e.get("tipo") not in TIPOS:
                raise EsquemaInvalido(f"{p['id']}: tipo de teste desconhecido em {e['ficheiro']}")
        if p["estado"] == "nao_implementada":
            if p["evidencia"]:
                raise EsquemaInvalido(f"{p['id']}: nao_implementada não pode ter evidência")
        elif not p["evidencia"] or not p.get("alcance"):
            raise EsquemaInvalido(f"{p['id']}: {p['estado']} exige evidência e alcance")
        if p["estado"] == "evidencia_local" and (p.get("gate_ao_vivo") or {}).get("estado") == "aberto":
            raise EsquemaInvalido(f"{p['id']}: com um gate ao vivo aberto o estado é evidencia_parcial")
    return props


def _teste_existe(raiz: Path, ficheiro: str, nome: str) -> bool:
    f = raiz / ficheiro
    if not f.is_file():
        return False
    texto = f.read_text(encoding="utf-8", errors="replace")
    if ficheiro.endswith(".py"):
        return re.search(rf"^\s*def\s+{re.escape(nome)}\s*\(", texto, re.MULTILINE) is not None
    return any(q + nome + q in texto for q in ("'", '"', "`"))


def _heading_existe(raiz: Path, ficheiro: str, seccao: str) -> bool:
    f = raiz / ficheiro
    if not f.is_file():
        return False
    if not seccao:
        return True
    return any(l.lstrip("#").strip() == seccao for l in
               f.read_text(encoding="utf-8").splitlines() if l.startswith("#"))


def verificar(props: list[dict], raiz: Path = RAIZ) -> list[str]:
    erros = []
    for p in props:
        for e in p["evidencia"] + p.get("relacionados", []):
            if not _teste_existe(raiz, e["ficheiro"], e["teste"]):
                erros.append(f"{p['id']}: teste em falta em {e['ficheiro']}: «{e['teste']}»")
        fontes = list(p["fontes"])
        if p.get("gate_ao_vivo"):
            fontes.append(p["gate_ao_vivo"]["fonte"])
        for fonte in fontes:
            if not _heading_existe(raiz, fonte["ficheiro"], fonte["seccao"]):
                erros.append(f"{p['id']}: secção em falta em {fonte['ficheiro']}: «{fonte['seccao']}»")
    return erros


def _classe_do_teste(raiz: Path, ficheiro: str, nome: str) -> str | None:
    arvore = ast.parse((raiz / ficheiro).read_text(encoding="utf-8"))
    for no in ast.walk(arvore):
        if isinstance(no, ast.ClassDef) and any(
                isinstance(f, ast.FunctionDef) and f.name == nome for f in no.body):
            return no.name
    return None


def _comando(argv: list[str], cwd: str, requer: str | None = None) -> dict:
    c = {"argv": argv, "cwd": cwd, "humano": shlex.join(argv)}
    if requer:
        c["requer"] = requer
    return c


def comandos(props: list[dict], raiz: Path = RAIZ) -> list[dict]:
    """Comandos estruturados (argv, cwd) para a evidência: um `node --test`
    por pacote com os ficheiros citados, o `npm test` do app/ui e um unittest
    Python por teste, até à classe e ao método."""
    node: dict[str, list[str]] = {}
    python: list[str] = []
    for p in props:
        for e in p["evidencia"]:
            f = e["ficheiro"]
            if f.endswith(".py"):
                classe = _classe_do_teste(raiz, f, e["teste"])
                alvo = f"{f[:-3]}.{classe}.{e['teste']}" if classe else f[:-3]
                if alvo not in python:
                    python.append(alvo)
                continue
            pacote = next(pkg for pkg in PACOTES_JS if f.startswith(pkg + "/"))
            rel = f[len(pacote) + 1:]
            node.setdefault(pacote, [])
            if rel not in node[pacote]:
                node[pacote].append(rel)
    saida = []
    for pacote, fs in sorted(node.items()):
        if pacote == "app/ui":
            saida.append(_comando(["npm", "test"], pacote, requer="app/ui/node_modules"))
        else:
            saida.append(_comando(["node", "--test", *sorted(fs)], pacote))
    if python:
        saida.append(_comando(["python", "-m", "unittest", *python], "."))
    return saida


def _tipos(p: dict) -> str:
    contagem: dict[str, int] = {}
    for e in p["evidencia"]:
        contagem[e["tipo"]] = contagem.get(e["tipo"], 0) + 1
    return ", ".join(f"{t} {n}" for t, n in sorted(contagem.items())) or "—"


def _gate(p: dict) -> str:
    g = p.get("gate_ao_vivo")
    return f"gate ao vivo {g['id']} {g['estado']}" if g else ""


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Inventário de evidência das propriedades do control plane.")
    modo = p.add_mutually_exclusive_group()
    modo.add_argument("--verificar", action="store_true")
    modo.add_argument("--lacunas", action="store_true")
    modo.add_argument("--propriedade", nargs="+", metavar="ID")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")
    try:
        props = carregar()
    except EsquemaInvalido as exc:
        print(f"erro: propriedades.json: {exc}", file=sys.stderr)
        return 2

    if a.verificar:
        erros = verificar(props)
        for e in erros:
            print(e, file=sys.stderr)
        n = sum(len(x["evidencia"]) + len(x.get("relacionados", [])) for x in props)
        if not erros:
            print(f"ok: {len(props)} propriedades, {n} testes citados, todos existem; fontes e gates existem")
        return 1 if erros else 0

    if a.lacunas:
        lacunas = [x for x in props if x["estado"] != "evidencia_local" or x.get("fora_do_alcance")]
        if a.json:
            print(json.dumps(lacunas, ensure_ascii=False, indent=1))
        else:
            for x in lacunas:
                print(f"{x['estado']:<18} {x['id']} {_gate(x)}")
                for f in x.get("fora_do_alcance", []):
                    print(f"    fora: {f}")
        return 0

    if a.propriedade:
        por_id = {x["id"]: x for x in props}
        desconhecidas = [i for i in a.propriedade if i not in por_id]
        if desconhecidas:
            print(f"erro: propriedades desconhecidas: {', '.join(desconhecidas)}", file=sys.stderr)
            return 2
        escolhidas = [por_id[i] for i in a.propriedade]
        cmds = comandos(escolhidas)
        if a.json:
            print(json.dumps({"propriedades": escolhidas, "comandos": cmds}, ensure_ascii=False, indent=1))
            return 0
        print("Evidência disponível, não garantia: os testes mostram o alcance indicado, nada mais.")
        for x in escolhidas:
            print(f"{x['id']} [{x['estado']}] {x['titulo']}")
            if x.get("alcance"):
                print(f"  alcance: {x['alcance']}")
            for f in x.get("fora_do_alcance", []):
                print(f"  fora: {f}")
            if x.get("gate_ao_vivo"):
                print(f"  {_gate(x)} ({x['gate_ao_vivo']['fonte']['ficheiro']})")
            if not x["evidencia"]:
                print("  sem evidência: escrever o teste negativo antes de depender dela")
        for c in cmds:
            req = f"  (requer {c['requer']})" if c.get("requer") else ""
            print(f"({c['cwd']}) {c['humano']}{req}")
        return 0

    for x in props:
        print(f"{x['estado']:<18} {x['id']:<38} {_tipos(x)}  {_gate(x)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
