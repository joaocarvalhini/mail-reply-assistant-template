"""Gera as cópias das skills MRA para o Claude Code.

A fonte única de cada skill é `.agents/skills/mra-*/SKILL.md` (Agent Skills;
o Codex lê aí). O Claude Code só lê `.claude/skills/`, e neste repositório não
há symlinks (core.symlinks=false no Windows). Este script escreve
`.claude/skills/<skill>/SKILL.md` com o mesmo corpo, o frontmatter canónico, o
frontmatter só do Claude de `agents/claude.json` e um aviso de que é gerado.

- Valida todas as fontes e o destino antes de escrever o que quer que seja:
  `.claude/skills` e cada ancestral até à raiz do repositório não podem ser
  symlinks, junctions nem reparse points, e o destino resolvido tem de ser
  exatamente <raiz>/.claude/skills.
- Escreve cada cópia de forma atómica (ficheiro temporário + os.replace),
  em UTF-8 e LF. O conjunto não é atómico: guarda o conteúdo original de cada
  alvo gerido e, se uma escrita ou remoção falhar a meio, repõe os alvos já
  alterados. Se a reposição também falhar, pára com erro fatal e a lista
  exata do que ficou por repor; `--verificar` deteta o estado residual e uma
  nova execução repara-o (o resultado só depende das fontes).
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
import stat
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


class FalhaDeGeracao(RuntimeError):
    """A aplicação falhou a meio. `por_repor` vazio = tudo foi reposto."""

    def __init__(self, mensagem: str, por_repor: list[str]):
        super().__init__(mensagem)
        self.por_repor = por_repor


def e_ligacao(p: Path) -> bool:
    """Symlink, junction ou outro reparse point (Windows), sem os seguir."""
    try:
        st = os.lstat(p)
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    if getattr(os.path, "isjunction", None) and os.path.isjunction(p):
        return True
    atributos = getattr(st, "st_file_attributes", 0)
    return bool(atributos & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def fronteira_do_destino(destino: Path, raiz: Path) -> list[str]:
    """Erros de fronteira: o destino tem de ser <raiz>/.claude/skills, sem
    ligações em nenhum segmento a partir da raiz, e resolver para lá."""
    esperado = raiz / ".claude" / "skills"
    if destino.absolute() != esperado.absolute():
        return [f"destino inesperado: {destino} (esperado {esperado})"]
    atual = raiz
    for parte in (".claude", "skills"):
        atual = atual / parte
        if e_ligacao(atual):
            return [f"{atual} é um symlink, junction ou reparse point: recusado"]
        if os.path.lexists(atual) and not atual.is_dir():
            return [f"{atual} existe e não é uma pasta"]
    if os.path.lexists(destino) and destino.resolve() != raiz.resolve() / ".claude" / "skills":
        return [f"{destino} resolve fora da fronteira ({destino.resolve()})"]
    return []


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
    if e_ligacao(pasta) or not pasta.is_dir():
        return False
    conteudo = list(pasta.iterdir())
    f = pasta / "SKILL.md"
    if conteudo != [f] or e_ligacao(f) or not f.is_file():
        return False
    linhas = f.read_bytes().decode("utf-8", errors="replace").split("\n")
    return len(linhas) > 1 and linhas[0] == "---" and linhas[1].startswith(f"{MARCA}{pasta.name}/SKILL.md ")


@dataclass
class Plano:
    escrever: dict[Path, str] = field(default_factory=dict)
    remover: list[Path] = field(default_factory=list)
    erros: list[str] = field(default_factory=list)


def planear(fonte: Path = FONTE, destino: Path = DESTINO, raiz: Path = RAIZ) -> Plano:
    """Tudo o que gerar faria, validado antes de tocar no disco."""
    plano = Plano()
    plano.erros += fronteira_do_destino(destino, raiz)
    if plano.erros:
        return plano  # sem fronteira não se olha sequer para dentro do destino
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
        if e_ligacao(f.parent) or e_ligacao(f):
            plano.erros.append(f"{f.parent.name}: o destino é um symlink, junction ou reparse point")
    return plano


def _escrever_atomico(f: Path, dados: bytes) -> None:
    f.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".gerar-", dir=f.parent)
    try:
        with os.fdopen(fd, "wb") as saida:
            saida.write(dados)
        os.replace(tmp, f)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _repor(aplicados: list[tuple[str, Path]], originais: dict[Path, bytes | None],
           orfaos: dict[Path, bytes], criadas: list[Path]) -> list[str]:
    """Desfaz, por ordem inversa, o que já foi aplicado. Devolve o que não
    foi possível repor (vazio = estado original reposto)."""
    falhas = []
    for acao, alvo in reversed(aplicados):
        try:
            if acao == "escrito":
                if originais[alvo] is None:
                    alvo.unlink(missing_ok=True)
                else:
                    _escrever_atomico(alvo, originais[alvo])
            else:  # "removido": volta a pasta e o SKILL.md tal como estavam
                alvo.mkdir(exist_ok=True)
                _escrever_atomico(alvo / "SKILL.md", orfaos[alvo])
        except Exception as exc:
            falhas.append(f"{alvo}: {type(exc).__name__}: {exc}")
    for pasta in reversed(criadas):
        try:
            if pasta.is_dir() and not any(pasta.iterdir()):
                pasta.rmdir()
        except OSError as exc:
            falhas.append(f"{pasta}: {exc}")
    return falhas


def gerar(fonte: Path = FONTE, destino: Path = DESTINO, raiz: Path = RAIZ) -> tuple[Plano, list[str]]:
    plano = planear(fonte, destino, raiz)
    feito: list[str] = []
    if plano.erros:
        return plano, feito
    originais = {f: (f.read_bytes() if f.is_file() else None) for f in plano.escrever}
    orfaos = {p: (p / "SKILL.md").read_bytes() for p in plano.remover}
    aplicados: list[tuple[str, Path]] = []
    criadas: list[Path] = []
    try:
        for f, texto in plano.escrever.items():
            dados = texto.encode("utf-8")
            if originais[f] == dados:
                continue
            for pasta in (destino, f.parent):
                if not pasta.exists() and pasta not in criadas:
                    criadas.append(pasta)
            _escrever_atomico(f, dados)
            aplicados.append(("escrito", f))
            feito.append(f"escrito {f.parent.name}/SKILL.md")
        for p in plano.remover:
            (p / "SKILL.md").unlink()
            aplicados.append(("removido", p))
            p.rmdir()
            feito.append(f"removido órfão gerado {p.name}")
    except Exception as exc:
        por_repor = _repor(aplicados, originais, orfaos, criadas)
        if por_repor:
            raise FalhaDeGeracao(
                f"a geração falhou a meio ({type(exc).__name__}: {exc}) e a reposição também falhou. "
                "Estado por repor: " + "; ".join(por_repor)
                + ". Correr --verificar e voltar a gerar.", por_repor) from exc
        raise FalhaDeGeracao(f"a geração falhou a meio ({type(exc).__name__}: {exc}); "
                             "tudo reposto como estava", []) from exc
    return plano, feito


def diferencas(fonte: Path = FONTE, destino: Path = DESTINO, raiz: Path = RAIZ) -> list[str]:
    plano = planear(fonte, destino, raiz)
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
    try:
        plano, feito = gerar()
    except FalhaDeGeracao as exc:
        print(f"{'ERRO FATAL' if exc.por_repor else 'erro'}: {exc}", file=sys.stderr)
        return 2
    for e in plano.erros:
        print(f"erro: {e}", file=sys.stderr)
    for linha in feito:
        print(linha)
    return 1 if plano.erros else 0


if __name__ == "__main__":
    sys.exit(main())
