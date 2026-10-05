"""Gera as cópias das skills MRA para o Claude Code.

A fonte única de cada skill é `.agents/skills/mra-*/SKILL.md` (Agent Skills;
o Codex lê aí). O Claude Code só lê `.claude/skills/`, e neste repositório não
há symlinks (core.symlinks=false no Windows). Este script escreve
`.claude/skills/<skill>/SKILL.md` com o mesmo corpo, o frontmatter canónico, o
frontmatter só do Claude de `agents/claude.json` e um aviso de que é gerado.

- Valida todas as fontes antes de escrever o que quer que seja.
- Escreve cada cópia de forma atómica (ficheiro temporário + os.replace),
  em UTF-8 e LF.
- Remove cópias órfãs (skill removida ou renomeada) só quando são
  inequivocamente geradas: pasta `mra-*` com apenas um SKILL.md que traz o
  cabeçalho deste script. Qualquer outra coisa é erro e nada se escreve.

    python .agents/skills/gerar_copias_claude.py              # gera e limpa órfãos gerados
    python .agents/skills/gerar_copias_claude.py --verificar  # falha se houver diferenças
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

FONTE = Path(__file__).resolve().parent
RAIZ = FONTE.parents[1]
DESTINO = RAIZ / ".claude" / "skills"
PREFIXO = "mra-"
MARCA = "# GERADO a partir de .agents/skills/"
_ESCALAR_SIMPLES = re.compile(r"^[A-Za-z0-9 ._/-]+$")


class FonteInvalida(ValueError):
    pass


def _escalar(valor) -> str:
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, str) and _ESCALAR_SIMPLES.match(valor):
        return valor
    return json.dumps(valor, ensure_ascii=False)


def dividir(texto: str) -> tuple[list[str], str]:
    """(linhas do frontmatter, corpo). O SKILL.md tem de abrir com ---."""
    if not texto.startswith("---\n"):
        raise FonteInvalida("o SKILL.md não abre com frontmatter")
    try:
        fim = texto.index("\n---\n", 4)
    except ValueError:
        raise FonteInvalida("o frontmatter do SKILL.md não fecha") from None
    return texto[4:fim].split("\n"), texto[fim + 5:]


def copia(skill: Path) -> str:
    texto = (skill / "SKILL.md").read_bytes().decode("utf-8").replace("\r\n", "\n")
    frontmatter, corpo = dividir(texto)
    if f"name: {skill.name}" not in frontmatter:
        raise FonteInvalida(f"{skill.name}: o name do SKILL.md não é o nome da pasta")
    extra_f = skill / "agents" / "claude.json"
    extra = json.loads(extra_f.read_text(encoding="utf-8")) if extra_f.is_file() else {}
    if not isinstance(extra, dict):
        raise FonteInvalida(f"{skill.name}: agents/claude.json tem de ser um objeto")
    chaves = {l.split(":", 1)[0] for l in frontmatter if ":" in l and not l.startswith(" ")}
    repetidas = chaves & set(extra)
    if repetidas:
        raise FonteInvalida(f"{skill.name}: claude.json repete chaves do SKILL.md: {sorted(repetidas)}")
    linhas = ["---",
              f"{MARCA}{skill.name}/SKILL.md por .agents/skills/gerar_copias_claude.py.",
              "# Não editar: editar a fonte e voltar a gerar.",
              *frontmatter,
              *(f"{k}: {_escalar(v)}" for k, v in extra.items()),
              "---"]
    return "\n".join(linhas) + "\n" + corpo


def skills(fonte: Path = FONTE) -> list[Path]:
    return sorted(p for p in fonte.iterdir()
                  if p.is_dir() and p.name.startswith(PREFIXO) and (p / "SKILL.md").is_file())


def e_gerada(pasta: Path) -> bool:
    """Uma pasta de cópia só se remove se for inequivocamente desta ferramenta:
    só um SKILL.md, ficheiro regular, com o cabeçalho de gerado na 2.ª linha."""
    if pasta.is_symlink() or not pasta.is_dir():
        return False
    conteudo = list(pasta.iterdir())
    f = pasta / "SKILL.md"
    if conteudo != [f] or f.is_symlink() or not f.is_file():
        return False
    linhas = f.read_bytes().decode("utf-8", errors="replace").split("\n")
    return len(linhas) > 1 and linhas[0] == "---" and linhas[1].startswith(f"{MARCA}{pasta.name}/SKILL.md ")


@dataclass
class Plano:
    escrever: dict[Path, str] = field(default_factory=dict)
    remover: list[Path] = field(default_factory=list)
    erros: list[str] = field(default_factory=list)


def planear(fonte: Path = FONTE, destino: Path = DESTINO) -> Plano:
    """Tudo o que gerar faria, validado antes de tocar no disco."""
    plano = Plano()
    for s in skills(fonte):
        try:
            plano.escrever[destino / s.name / "SKILL.md"] = copia(s)
        except (FonteInvalida, json.JSONDecodeError, UnicodeDecodeError) as exc:
            plano.erros.append(f"{s.name}: {exc}")
    if destino.is_dir():
        nomes = {s.name for s in skills(fonte)}
        for p in sorted(destino.iterdir()):
            if p.name.startswith(PREFIXO) and p.name not in nomes:
                if e_gerada(p):
                    plano.remover.append(p)
                else:
                    plano.erros.append(f"{p.name}: em .claude/skills sem fonte e não marcada como gerada "
                                       "(não se remove; rever à mão)")
    for f in plano.escrever:
        if f.parent.is_symlink() or f.is_symlink():
            plano.erros.append(f"{f.parent.name}: o destino é um symlink")
    return plano


def _escrever_atomico(f: Path, texto: str) -> None:
    f.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".gerar-", dir=f.parent)
    try:
        with os.fdopen(fd, "wb") as saida:
            saida.write(texto.encode("utf-8"))
        os.replace(tmp, f)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def gerar(fonte: Path = FONTE, destino: Path = DESTINO) -> tuple[Plano, list[str]]:
    plano = planear(fonte, destino)
    feito: list[str] = []
    if plano.erros:
        return plano, feito
    for f, texto in plano.escrever.items():
        if not f.is_file() or f.read_bytes() != texto.encode("utf-8"):
            _escrever_atomico(f, texto)
            feito.append(f"escrito {f.parent.name}/SKILL.md")
    for p in plano.remover:
        (p / "SKILL.md").unlink()
        p.rmdir()
        feito.append(f"removido órfão gerado {p.name}")
    return plano, feito


def diferencas(fonte: Path = FONTE, destino: Path = DESTINO) -> list[str]:
    plano = planear(fonte, destino)
    erros = list(plano.erros)
    for f, texto in plano.escrever.items():
        if not f.is_file():
            erros.append(f"{f.parent.name}: cópia em falta")
        elif f.read_bytes() != texto.encode("utf-8"):
            erros.append(f"{f.parent.name}: a cópia difere da fonte")
    erros += [f"{p.name}: cópia órfã (a fonte foi removida ou renomeada)" for p in plano.remover]
    return erros


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Gera .claude/skills/mra-* a partir de .agents/skills/")
    p.add_argument("--verificar", action="store_true", help="não escreve; falha se houver diferenças")
    a = p.parse_args(argv)
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")
    if a.verificar:
        erros = diferencas()
        for e in erros:
            print(e, file=sys.stderr)
        return 1 if erros else 0
    plano, feito = gerar()
    for e in plano.erros:
        print(f"erro: {e}", file=sys.stderr)
    for linha in feito:
        print(linha)
    return 1 if plano.erros else 0


if __name__ == "__main__":
    sys.exit(main())
