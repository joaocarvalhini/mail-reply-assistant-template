"""Gera as cópias das skills MRA para o Claude Code.

A fonte única de cada skill é `.agents/skills/mra-*/SKILL.md` (Agent Skills;
o Codex lê aí). O Claude Code só lê `.claude/skills/`, e neste repositório não
há symlinks (core.symlinks=false no Windows). Este script escreve
`.claude/skills/<skill>/SKILL.md` com o mesmo corpo, o frontmatter canónico, o
frontmatter só do Claude de `agents/claude.json` e um aviso de que é gerado.

    python .agents/skills/gerar_copias_claude.py              # escreve
    python .agents/skills/gerar_copias_claude.py --verificar  # falha se diferirem
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

FONTE = Path(__file__).resolve().parent
RAIZ = FONTE.parents[1]
DESTINO = RAIZ / ".claude" / "skills"
PREFIXO = "mra-"


def _escalar(valor) -> str:
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, str) and valor and all(ch.isalnum() or ch in "-_./ " for ch in valor):
        return valor
    return json.dumps(valor, ensure_ascii=False)


def dividir(texto: str) -> tuple[list[str], str]:
    """(linhas do frontmatter, corpo). O SKILL.md tem de abrir com ---."""
    if not texto.startswith("---\n"):
        raise ValueError("o SKILL.md não abre com frontmatter")
    fim = texto.index("\n---\n", 4)
    return texto[4:fim].split("\n"), texto[fim + 5:]


def copia(skill: Path) -> str:
    texto = (skill / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    frontmatter, corpo = dividir(texto)
    extra_f = skill / "agents" / "claude.json"
    extra = json.loads(extra_f.read_text(encoding="utf-8")) if extra_f.is_file() else {}
    chaves = {l.split(":", 1)[0] for l in frontmatter if ":" in l and not l.startswith(" ")}
    repetidas = chaves & set(extra)
    if repetidas:
        raise ValueError(f"{skill.name}: claude.json repete chaves do SKILL.md: {sorted(repetidas)}")
    origem = f".agents/skills/{skill.name}/SKILL.md"
    linhas = ["---",
              f"# GERADO a partir de {origem} por .agents/skills/gerar_copias_claude.py.",
              "# Não editar: editar a fonte e voltar a gerar.",
              *frontmatter,
              *(f"{k}: {_escalar(v)}" for k, v in extra.items()),
              "---"]
    return "\n".join(linhas) + "\n" + corpo


def skills() -> list[Path]:
    return sorted(p for p in FONTE.iterdir()
                  if p.is_dir() and p.name.startswith(PREFIXO) and (p / "SKILL.md").is_file())


def diferencas() -> list[str]:
    erros = []
    esperadas = {s.name: copia(s) for s in skills()}
    for nome, texto in esperadas.items():
        f = DESTINO / nome / "SKILL.md"
        if not f.is_file():
            erros.append(f"{nome}: cópia em falta")
        elif f.read_bytes() != texto.encode("utf-8"):
            erros.append(f"{nome}: a cópia difere da fonte")
    if DESTINO.is_dir():
        for p in DESTINO.iterdir():
            if p.is_dir() and p.name.startswith(PREFIXO) and p.name not in esperadas:
                erros.append(f"{p.name}: cópia sem fonte em .agents/skills/")
    return erros


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Gera .claude/skills/mra-* a partir de .agents/skills/")
    p.add_argument("--verificar", action="store_true", help="não escreve; falha se houver diferenças")
    a = p.parse_args(argv)
    if a.verificar:
        erros = diferencas()
        for e in erros:
            print(e, file=sys.stderr)
        return 1 if erros else 0
    for s in skills():
        f = DESTINO / s.name / "SKILL.md"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(copia(s).encode("utf-8"))
        print(f"escrito {f.relative_to(RAIZ).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
