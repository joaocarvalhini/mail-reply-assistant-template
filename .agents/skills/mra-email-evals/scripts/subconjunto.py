"""Prepara um eval dirigido e diz quanto custa antes de gastar.

Filtra o banco de casos de uma loja, grava o subconjunto numa pasta fora do
repositório (com as fixtures de imagem que os casos citam), corre sobre ele a
triagem determinística do próprio eval.py (grátis) e conta os casos que
chegariam ao modelo: é esse o número de chamadas pagas da eval dirigida.

Só imprime ids, contagens e comandos; nunca o conteúdo dos emails.

    python .agents/skills/mra-email-evals/scripts/subconjunto.py --loja prova
    python .agents/skills/mra-email-evals/scripts/subconjunto.py --loja exemplo --categoria ACAO_SOBRE_ENCOMENDA
    python .agents/skills/mra-email-evals/scripts/subconjunto.py --loja exemplo --com-campo imagens --json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[4]
CAMPOS_DE_CONTEXTO = ("dados_encomenda", "historico", "aviso_identidade", "compromissos", "imagens",
                      "nota_anexos", "expect_categoria", "expect_corpo", "expect_sem_corpo",
                      "expect_parcial", "expect_sem_parcial", "expect_compromisso",
                      "expect_sem_data_de_compromisso")
_LINHA_CASO = re.compile(r"^(PASS|FALHA|ERRO|----)\s{2}(\S+)\s")


def filtrar(casos: list[dict], *, ids=None, expect=None, categorias=None, com_campo=None) -> list[dict]:
    """E entre filtros, OU dentro de cada um. Sem filtros, todos os casos."""
    saida = []
    for c in casos:
        if ids and c["id"] not in ids:
            continue
        if expect and c.get("expect") not in expect:
            continue
        if categorias and c.get("expect_categoria") not in categorias:
            continue
        if com_campo and not any(c.get(campo) for campo in com_campo):
            continue
        saida.append(c)
    return saida


def dentro_de(caminho: Path, pasta: Path) -> bool:
    try:
        caminho.resolve().relative_to(pasta.resolve())
        return True
    except ValueError:
        return False


def gravar(casos: list[dict], origem: Path, destino: Path) -> Path:
    """Grava casos.json em `destino` e copia só as fixtures citadas em `imagens`."""
    destino.mkdir(parents=True, exist_ok=True)
    f = destino / "casos.json"
    f.write_text(json.dumps(casos, ensure_ascii=False, indent=1), encoding="utf-8")
    citadas = {img for c in casos for img in (c.get("imagens") or [])}
    for img in sorted(citadas):
        src = origem.parent / "fixtures" / img
        if not src.is_file():
            raise FileNotFoundError(f"fixture citada e inexistente: {img}")
        (destino / "fixtures").mkdir(exist_ok=True)
        shutil.copyfile(src, destino / "fixtures" / img)
    return f


def triagem(casos_json: Path, loja_dir: str) -> dict:
    """Corre `eval.py --triagem --casos` como a CI o corre (LOJA_DIR relativo,
    a partir da raiz) e lê só a marca e o id de cada linha."""
    env = {**os.environ, "LOJA_DIR": loja_dir, "PYTHONIOENCODING": "utf-8"}
    p = subprocess.run([sys.executable, "eval.py", "--triagem", "--casos", str(casos_json)],
                       cwd=RAIZ, env=env, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    por_marca: dict[str, list[str]] = {"PASS": [], "FALHA": [], "ERRO": [], "----": []}
    for linha in p.stdout.splitlines():
        m = _LINHA_CASO.match(linha)
        if m:
            por_marca[m[1]].append(m[2])
    return {"codigo": p.returncode, "ao_modelo": por_marca["----"], "pass": por_marca["PASS"],
            "falha": por_marca["FALHA"], "erro": por_marca["ERRO"],
            "perdidos": "CLIENTES PERDIDOS" in p.stdout,
            "erro_de_execucao": (p.stderr.strip().splitlines() or [""])[-1] if p.returncode and
            not any(por_marca.values()) else ""}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Subconjunto de casos + custo em chamadas, antes de gastar.")
    p.add_argument("--loja", required=True, help="nome da pasta em lojas/ (ou use --loja-dir)")
    p.add_argument("--loja-dir", help="LOJA_DIR relativo à raiz (omissão: lojas/<loja>)")
    p.add_argument("--casos", type=Path, help="banco de casos (omissão: <loja-dir>/casos.json)")
    p.add_argument("--ids", nargs="+", help="ids de casos")
    p.add_argument("--expect", nargs="+", choices=("saltar", "escalar", "rascunhar"))
    p.add_argument("--categoria", nargs="+", help="valores de expect_categoria")
    p.add_argument("--com-campo", nargs="+", choices=CAMPOS_DE_CONTEXTO,
                   help="casos que trazem pelo menos um destes campos")
    p.add_argument("--saida", type=Path, help="pasta do subconjunto (omissão: pasta temporária)")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")

    loja_dir = (a.loja_dir or f"lojas/{a.loja}").replace("\\", "/")
    if Path(loja_dir).is_absolute():
        p.error("--loja-dir tem de ser relativo à raiz (o eval.py compara a marca de dono byte a byte)")
    origem = a.casos or (RAIZ / loja_dir / "casos.json")
    try:
        casos = json.loads(origem.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"erro: casos: {exc}", file=sys.stderr)
        return 2
    if a.ids:
        desconhecidos = sorted(set(a.ids) - {c["id"] for c in casos})
        if desconhecidos:
            print(f"erro: ids inexistentes: {', '.join(desconhecidos)}", file=sys.stderr)
            return 2
    escolhidos = filtrar(casos, ids=set(a.ids or ()), expect=a.expect, categorias=a.categoria,
                         com_campo=a.com_campo)
    if not escolhidos:
        print("erro: nenhum caso corresponde aos filtros", file=sys.stderr)
        return 2

    destino = a.saida or Path(tempfile.mkdtemp(prefix=f"mra-evals-{a.loja}-"))
    if dentro_de(destino, RAIZ):
        print("erro: o subconjunto não pode ficar dentro do repositório (casos podem ter dados de "
              "clientes)", file=sys.stderr)
        return 2
    casos_json = gravar(escolhidos, origem, destino)
    t = triagem(casos_json, loja_dir)

    resultado = {
        "loja": a.loja,
        "loja_dir": loja_dir,
        "casos_no_banco": len(casos),
        "selecionados": [c["id"] for c in escolhidos],
        "subconjunto": str(casos_json),
        "triagem": t,
        "chamadas_pagas": len(t["ao_modelo"]),
        "comando_pago": f"LOJA_DIR={loja_dir} python eval.py --casos {casos_json.as_posix()}",
    }
    if a.json:
        print(json.dumps(resultado, ensure_ascii=False, indent=1))
    else:
        print(f"{a.loja}: {len(escolhidos)}/{len(casos)} casos selecionados → {casos_json}")
        if t["erro_de_execucao"]:
            print(f"ERRO a correr a triagem: {t['erro_de_execucao']}")
        print(f"triagem grátis: {len(t['pass'])} PASS, {len(t['falha'])} FALHA, {len(t['erro'])} ERRO"
              + (" · CLIENTES PERDIDOS" if t["perdidos"] else ""))
        for marca in ("falha", "erro"):
            if t[marca]:
                print(f"  {marca.upper()}: {', '.join(t[marca])}")
        print(f"chegam ao modelo: {len(t['ao_modelo'])} → {len(t['ao_modelo'])} chamada(s) paga(s)")
        if t["ao_modelo"]:
            print(f"  {', '.join(t['ao_modelo'])}")
            print(f"eval paga dirigida (só com orçamento aprovado): {resultado['comando_pago']}")
    if t["erro_de_execucao"] or t["falha"] or t["erro"] or t["perdidos"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
