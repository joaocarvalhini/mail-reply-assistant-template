"""Prepara uma eval dirigida e diz quantos casos chegariam ao modelo.

Filtra o banco de casos de uma loja, grava o subconjunto numa pasta nova fora
do repositório (só com as fixtures de imagem que os casos citam), corre sobre
ele a triagem determinística do próprio eval.py (grátis) e conta os casos que
passam a triagem: são as chamadas lógicas ao modelo previstas para a eval
dirigida. Não é um limite de pedidos HTTP nem de custo faturado: os retries do
fornecedor podem aumentar os pedidos reais.

Fail-closed em tudo o que é fronteira: fixtures só com caminhos relativos
simples, sem symlinks, dentro da pasta de fixtures do banco; a pasta de saída
tem de ser nova e fora do repositório; um banco de casos fora da loja exige
--banco-externo; qualquer código de saída do eval.py diferente de 0, ou uma
saída que não traga exatamente um resultado por caso selecionado, é falha.

Só imprime ids, contagens e comandos; nunca o conteúdo dos emails.

    python .agents/skills/mra-email-evals/scripts/subconjunto.py --loja prova
    python .agents/skills/mra-email-evals/scripts/subconjunto.py --loja exemplo --com-campo imagens --json

Códigos de saída: 0 triagem verde; 1 triagem reprovada (resultado completo);
2 uso, validação ou erro de execução.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path, PurePosixPath, PureWindowsPath

RAIZ = Path(__file__).resolve().parents[4]
CAMPOS_DE_CONTEXTO = ("dados_encomenda", "historico", "aviso_identidade", "compromissos", "imagens",
                      "nota_anexos", "expect_categoria", "expect_corpo", "expect_sem_corpo",
                      "expect_parcial", "expect_sem_parcial", "expect_compromisso",
                      "expect_sem_data_de_compromisso")
NOTA_CHAMADAS = ("chamadas lógicas previstas: casos que chegam ao modelo depois da triagem. Não é um "
                 "limite de pedidos HTTP nem de custo faturado: retries do fornecedor podem aumentar "
                 "os pedidos reais.")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_SEGMENTO = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
_LOJA = re.compile(r"[a-z0-9][a-z0-9_-]*")
_LINHA_CASO = re.compile(r"^(PASS|FALHA|ERRO|----)  (\S+) ")
_CORRETOS = re.compile(r"^(\d+)/(\d+) casos corretos$")
_ADIADOS = re.compile(r"^(\d+) casos passaram a triagem ")


class Recusa(Exception):
    """Entrada fora do contrato: o script pára antes de escrever ou correr."""


# --------------------------------------------------------------------------
# Seleção
# --------------------------------------------------------------------------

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


# --------------------------------------------------------------------------
# Fronteiras de caminhos
# --------------------------------------------------------------------------

def e_ligacao(p: Path) -> bool:
    """Symlink, junction NTFS ou outro reparse point, sem os seguir."""
    try:
        st = os.lstat(p)
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    if getattr(os.path, "isjunction", None) and os.path.isjunction(p):
        return True
    return bool(getattr(st, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def sem_aliases(base: Path, alvo: Path) -> Path:
    """`alvo` tem de estar lexicalmente dentro de `base`, sem nenhuma ligação
    em nenhum segmento a partir de `base` (inclusive), e resolver exatamente
    para o mesmo sítio. Devolve o caminho lexical absoluto."""
    base_abs = Path(os.path.normpath(base.absolute()))
    alvo_abs = Path(os.path.normpath(alvo.absolute()))
    try:
        rel = alvo_abs.relative_to(base_abs)
    except ValueError:
        raise Recusa(f"{alvo} fica fora de {base}") from None
    atual = base_abs
    for parte in (None, *rel.parts):
        if parte is not None:
            atual = atual / parte
        if e_ligacao(atual):
            raise Recusa(f"{atual} é um symlink, junction ou reparse point: aliases não são aceites")
    if os.path.lexists(alvo_abs) and alvo_abs.resolve() != base_abs.resolve() / rel:
        raise Recusa(f"{alvo} resolve para outro sítio ({alvo_abs.resolve()})")
    return alvo_abs


def dentro_de(caminho: Path, pasta: Path) -> bool:
    try:
        caminho.resolve().relative_to(pasta.resolve())
        return True
    except ValueError:
        return False


def fixture_relativa(nome) -> PurePosixPath:
    """Um nome de fixture aceitável: texto, relativo, só segmentos simples
    (sem `..`, `.`, vazios, barras invertidas, `:` ou letras de unidade)."""
    if not isinstance(nome, str) or not nome:
        raise Recusa(f"fixture inválida: {nome!r}")
    if "\\" in nome or ":" in nome or PureWindowsPath(nome).is_absolute() or nome.startswith("/"):
        raise Recusa(f"fixture com caminho absoluto ou separador inválido: {nome!r}")
    partes = nome.split("/")
    if any(not _SEGMENTO.fullmatch(p) or p in (".", "..") for p in partes):
        raise Recusa(f"fixture fora do formato (segmentos simples, sem ..): {nome!r}")
    return PurePosixPath(*partes)


def _sem_symlinks(base: Path, rel: PurePosixPath) -> Path:
    """O ficheiro `base/rel`, provado regular, sem symlink em nenhum segmento
    (a própria `base` incluída) e resolvido dentro de `base`."""
    if base.is_symlink():
        raise Recusa(f"a pasta de fixtures é um symlink: {base}")
    atual = base
    for parte in rel.parts:
        atual = atual / parte
        try:
            modo = os.lstat(atual).st_mode
        except FileNotFoundError:
            raise Recusa(f"fixture citada e inexistente: {rel.as_posix()}") from None
        if stat.S_ISLNK(modo):
            raise Recusa(f"fixture atravessa um symlink: {rel.as_posix()}")
    if not stat.S_ISREG(os.lstat(atual).st_mode):
        raise Recusa(f"fixture não é um ficheiro regular: {rel.as_posix()}")
    if not dentro_de(atual, base):
        raise Recusa(f"fixture resolve fora da pasta de fixtures: {rel.as_posix()}")
    return atual


def validar_fixtures(casos: list[dict], pasta_fixtures: Path) -> dict[PurePosixPath, Path]:
    """Todas as fixtures citadas, validadas antes de se escrever o que quer que seja."""
    origem: dict[PurePosixPath, Path] = {}
    for c in casos:
        imagens = c.get("imagens") or []
        if not isinstance(imagens, list):
            raise Recusa(f"caso {c['id']}: imagens tem de ser uma lista")
        for nome in imagens:
            rel = fixture_relativa(nome)
            origem.setdefault(rel, _sem_symlinks(pasta_fixtures, rel))
    return origem


def pasta_de_saida(pedida: Path | None, loja: str) -> Path:
    """Contrato de --saida: uma pasta que ainda não existe, cujo pai existe e
    fica fora do repositório. É criada aqui (0700). Sem --saida, mkdtemp."""
    if pedida is None:
        return Path(tempfile.mkdtemp(prefix=f"mra-evals-{loja}-"))
    if os.path.lexists(pedida):
        raise Recusa(f"--saida já existe (nunca se escreve por cima): {pedida}")
    pai = pedida.absolute().parent
    if not pai.is_dir():
        raise Recusa(f"o pai de --saida não existe: {pai}")
    if dentro_de(pai, RAIZ):
        raise Recusa("o subconjunto não pode ficar dentro do repositório (casos podem ter dados "
                     "de clientes)")
    pedida.mkdir(mode=0o700)
    return pedida


def gravar(casos: list[dict], fixtures: dict[PurePosixPath, Path], destino: Path) -> Path:
    """Escreve casos.json e as fixtures na pasta nova `destino`, sempre em
    criação exclusiva: um ficheiro que já lá esteja é erro, nunca é substituído."""
    f = destino / "casos.json"
    try:
        with open(f, "x", encoding="utf-8", newline="\n") as saida:
            json.dump(casos, saida, ensure_ascii=False, indent=1)
        for rel, src in sorted(fixtures.items()):
            alvo = destino / "fixtures" / Path(*rel.parts)
            alvo.parent.mkdir(parents=True, exist_ok=True)
            if not dentro_de(alvo, destino / "fixtures") or alvo.parent.is_symlink():
                raise Recusa(f"destino da fixture fora da pasta do subconjunto: {rel.as_posix()}")
            with open(src, "rb") as ler, open(alvo, "xb") as escrever:
                escrever.write(ler.read())
    except FileExistsError as exc:
        raise Recusa(f"o destino já tem este ficheiro (nunca se substitui): {exc.filename}") from None
    return f


# --------------------------------------------------------------------------
# Banco de casos ↔ loja
# --------------------------------------------------------------------------

def origem_do_banco(casos: Path | None, loja_dir: Path, externo: bool) -> tuple[Path, str]:
    """(caminho, "loja" | "externo"). Um banco dentro da pasta da loja é da
    loja; fora dela só com --banco-externo; dentro de outra loja do
    repositório, nunca. Sem inferência por nomes."""
    if casos is None:
        if externo:
            raise Recusa("--banco-externo exige --casos")
        return sem_aliases(loja_dir, loja_dir / "casos.json"), "loja"
    if dentro_de(casos, loja_dir):
        if externo:
            raise Recusa("--banco-externo com um banco que está dentro da pasta da loja")
        return sem_aliases(loja_dir, casos), "loja"
    if dentro_de(casos, RAIZ / "lojas"):
        raise Recusa("o banco de casos está dentro de outra loja do repositório")
    if not externo:
        raise Recusa("o banco de casos está fora da pasta da loja: confirmar com --banco-externo")
    return casos, "externo"


# --------------------------------------------------------------------------
# Triagem (eval.py, sem alterações)
# --------------------------------------------------------------------------

def ler_triagem(stdout: str, codigo: int, selecionados: list[str]) -> dict:
    """Interpreta a saída do `eval.py --triagem` de forma estrita. Devolve o
    resultado por caso ou, em qualquer incoerência, `erro_de_execucao`.
    Nunca se infere sucesso de uma saída parcial."""
    linhas = [l for l in stdout.splitlines()]
    por_id: dict[str, str] = {}
    problemas: list[str] = []
    for l in linhas:
        m = _LINHA_CASO.match(l)
        if m:
            if m[2] in por_id:
                problemas.append(f"resultado duplicado para {m[2]}")
            por_id[m[2]] = m[1]
    em_falta = sorted(set(selecionados) - set(por_id))
    a_mais = sorted(set(por_id) - set(selecionados))
    if em_falta:
        problemas.append(f"{len(em_falta)} caso(s) sem resultado: {', '.join(em_falta[:10])}")
    if a_mais:
        problemas.append(f"resultados para ids não selecionados: {', '.join(a_mais[:10])}")
    cabecalho = next((l for l in linhas if l.strip()), "")
    if not cabecalho.startswith(f"{len(selecionados)} caso(s) · só triagem · "):
        problemas.append("cabeçalho do eval.py ausente ou com outro número de casos")
    marcas = list(por_id.values())
    julgados = marcas.count("PASS") + marcas.count("FALHA")
    corretos = next((_CORRETOS.match(l) for l in linhas if _CORRETOS.match(l)), None)
    if not corretos or int(corretos[2]) != julgados or int(corretos[1]) != marcas.count("PASS"):
        problemas.append("resumo «x/y casos corretos» ausente ou incoerente com as linhas")
    adiados = next((_ADIADOS.match(l) for l in linhas if _ADIADOS.match(l)), None)
    if (int(adiados[1]) if adiados else 0) != marcas.count("----"):
        problemas.append("resumo «casos passaram a triagem» incoerente com as linhas")
    perdidos = any(l.startswith("CLIENTES PERDIDOS:") for l in linhas)
    if not perdidos and not any(l.startswith("clientes perdidos:") for l in linhas):
        problemas.append("linha de clientes perdidos ausente")
    erros_tecnicos = [i for i in selecionados if por_id.get(i) == "ERRO"]
    reprovada = bool(marcas.count("FALHA") or perdidos)
    # O eval.py sai com 1 por FALHA, clientes perdidos ou ERRO técnico.
    sai_com_1 = reprovada or bool(erros_tecnicos)
    if codigo == 0 and sai_com_1:
        problemas.append("código 0 com falhas ou erros na saída")
    if codigo not in (0, 1) or (codigo == 1 and not sai_com_1):
        problemas.append(f"eval.py saiu com {codigo}")
    if erros_tecnicos:
        # Sem veredito técnico para todos os casos, o conjunto não tem veredito:
        # nunca se lê um ERRO como pior qualidade da triagem ou do modelo.
        problemas.append(f"{len(erros_tecnicos)} caso(s) sem veredito técnico (ERRO): "
                         + ", ".join(erros_tecnicos[:10]))
    resultado = {
        "codigo": codigo,
        "pass": [i for i in selecionados if por_id.get(i) == "PASS"],
        "falha": [i for i in selecionados if por_id.get(i) == "FALHA"],
        "erro": erros_tecnicos,
        "ao_modelo": [i for i in selecionados if por_id.get(i) == "----"],
        "perdidos": perdidos,
        "erro_de_execucao": "; ".join(problemas),
    }
    resultado["estado"] = ("erro_de_execucao" if problemas else "reprovada" if reprovada else "verde")
    return resultado


def triagem(casos_json: Path, loja_dir: str, selecionados: list[str]) -> dict:
    """Corre `eval.py --triagem --casos` como a CI o corre (LOJA_DIR relativo,
    a partir da raiz). O stdout não é reencaminhado (traz notas dos casos)."""
    env = {**os.environ, "LOJA_DIR": loja_dir, "PYTHONIOENCODING": "utf-8"}
    p = subprocess.run([sys.executable, "eval.py", "--triagem", "--casos", str(casos_json)],
                       cwd=RAIZ, env=env, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    r = ler_triagem(p.stdout, p.returncode, selecionados)
    if r["estado"] == "erro_de_execucao":
        cauda = [l for l in p.stderr.strip().splitlines() if l.strip()][-3:]
        r["stderr"] = " | ".join(cauda)[:400]
    return r


# --------------------------------------------------------------------------
# Comandos
# --------------------------------------------------------------------------

def comando(argv: list[str], cwd: str = ".", env: dict | None = None) -> dict:
    """Comando estruturado; `humano` é derivado da estrutura com quoting POSIX
    (só para ler — executar sempre a partir de `argv`)."""
    prefixo = [f"{k}={shlex.quote(v)}" for k, v in (env or {}).items()]
    return {"argv": argv, "cwd": cwd, "env": env or {}, "humano": " ".join([*prefixo, shlex.join(argv)])}


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def loja_relativa(texto) -> str:
    """O LOJA_DIR como o eval.py o quer: relativo à raiz, só segmentos simples
    separados por `/`. Recusa qualquer unidade (`C:foo` incluído, que o
    PureWindowsPath não dá como absoluto), raiz, UNC, `\\`, `:` e `..`."""
    if not isinstance(texto, str) or not texto.strip("/"):
        raise Recusa(f"--loja-dir inválido: {texto!r}")
    janelas = PureWindowsPath(texto)
    if ("\\" in texto or ":" in texto or janelas.drive or janelas.root
            or PurePosixPath(texto).is_absolute()):
        raise Recusa(f"--loja-dir tem de ser relativo à raiz, sem unidade, UNC nem `\\`: {texto!r}")
    partes = texto.rstrip("/").split("/")
    if any(p in (".", "..") or not _SEGMENTO.fullmatch(p) for p in partes):
        raise Recusa(f"--loja-dir só aceita segmentos simples, sem `.` nem `..`: {texto!r}")
    return "/".join(partes)


def raiz_das_lojas() -> Path:
    """A fronteira física: <repo>/lojas, uma pasta real. Se `lojas/` (ou a
    própria raiz do repositório) for um alias, recusa antes de usar qualquer
    resolve() como base de containment."""
    lojas = RAIZ / "lojas"
    if e_ligacao(RAIZ) or e_ligacao(lojas):
        raise Recusa(f"{lojas} é um symlink, junction ou reparse point: recusado")
    if not lojas.is_dir():
        raise Recusa(f"{lojas} não existe ou não é uma pasta")
    if lojas.resolve() != RAIZ.resolve() / "lojas":
        raise Recusa(f"{lojas} resolve fora do repositório ({lojas.resolve()})")
    return lojas


def identidade_da_loja(loja_dir: str) -> tuple[Path, str]:
    """(pasta, id canónico). A loja tem de estar fisicamente em <repo>/lojas,
    sem aliases (symlink, junction, reparse point) nem na pasta nem no
    loja.toml, e ter um loja.toml legível. O id é `[loja] id` ou, sem ele, o
    nome lexical da pasta, exatamente como Config.identificador
    (`self.raiz.name`), nunca o nome depois de resolve()."""
    lojas = raiz_das_lojas()
    partes = loja_dir.split("/")
    if partes[0] != "lojas" or len(partes) < 2:
        raise Recusa(f"{loja_dir} não é uma pasta dentro de lojas/")
    pasta = sem_aliases(lojas, RAIZ / loja_dir)
    ficha = sem_aliases(lojas, pasta / "loja.toml")
    if not ficha.is_file():
        raise Recusa(f"{loja_dir} não é uma loja (sem loja.toml)")
    try:
        dados = tomllib.loads(ficha.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise Recusa(f"{loja_dir}/loja.toml ilegível: {exc}") from None
    declarado = str((dados.get("loja") or {}).get("id", "")).strip()
    return pasta, declarado or pasta.name


def preparar(a: argparse.Namespace) -> tuple[list[dict], list[dict], str, Path, str, dict, dict]:
    if not a.loja and not a.loja_dir:
        raise Recusa("indicar --loja, --loja-dir, ou os dois")
    if a.loja is not None and not _LOJA.fullmatch(a.loja):
        raise Recusa(f"--loja fora do formato: {a.loja!r}")
    loja_dir = loja_relativa(a.loja_dir if a.loja_dir is not None else f"lojas/{a.loja}")
    pasta_loja, id_loja = identidade_da_loja(loja_dir)
    if a.loja is not None and a.loja not in (id_loja, pasta_loja.name):
        raise Recusa(f"--loja {a.loja!r} contradiz --loja-dir {loja_dir!r} "
                     f"(id canónico {id_loja!r}, pasta {pasta_loja.name!r})")
    loja = {"id": id_loja, "pasta": loja_dir}
    banco, tipo = origem_do_banco(a.casos, pasta_loja, a.banco_externo)
    try:
        casos = json.loads(banco.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise Recusa(f"casos: {exc}") from None
    if not isinstance(casos, list) or not all(isinstance(c, dict) and isinstance(c.get("id"), str)
                                              for c in casos):
        raise Recusa("o banco de casos tem de ser uma lista de objetos com id")
    maus = [c["id"] for c in casos if not _ID.fullmatch(c["id"])]
    if maus:
        raise Recusa(f"ids fora do formato (a leitura da triagem exige ids sem espaços): {maus[:5]}")
    if a.ids:
        desconhecidos = sorted(set(a.ids) - {c["id"] for c in casos})
        if desconhecidos:
            raise Recusa(f"ids inexistentes: {', '.join(desconhecidos)}")
    escolhidos = filtrar(casos, ids=set(a.ids or ()), expect=a.expect, categorias=a.categoria,
                         com_campo=a.com_campo)
    if not escolhidos:
        raise Recusa("nenhum caso corresponde aos filtros")
    fixtures = validar_fixtures(escolhidos, banco.parent / "fixtures")
    return casos, escolhidos, loja_dir, banco, tipo, fixtures, loja


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Subconjunto de casos e chamadas lógicas previstas, antes de gastar.")
    p.add_argument("--loja", help="identificador lógico a verificar. Sozinho, é também a pasta "
                                   "(lojas/<loja>). Com --loja-dir, tem de ser o [loja] id dessa pasta "
                                   "ou o nome dela. Um id diferente do nome da pasta exige --loja-dir.")
    p.add_argument("--loja-dir", help="pasta da loja, relativa à raiz e dentro de lojas/ "
                                       "(omissão: lojas/<loja>); obrigatória quando o id não é o nome da pasta")
    p.add_argument("--casos", type=Path, help="banco de casos (omissão: <loja-dir>/casos.json)")
    p.add_argument("--banco-externo", action="store_true",
                   help="confirma que --casos está fora da pasta da loja (ex.: eval/ da instalação)")
    p.add_argument("--ids", nargs="+", help="ids de casos")
    p.add_argument("--expect", nargs="+", choices=("saltar", "escalar", "rascunhar"))
    p.add_argument("--categoria", nargs="+", help="valores de expect_categoria")
    p.add_argument("--com-campo", nargs="+", choices=CAMPOS_DE_CONTEXTO,
                   help="casos que trazem pelo menos um destes campos")
    p.add_argument("--saida", type=Path,
                   help="pasta NOVA para o subconjunto, fora do repositório (omissão: temporária)")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")

    try:
        casos, escolhidos, loja_dir, banco, tipo, fixtures, loja = preparar(a)
        destino = pasta_de_saida(a.saida, loja_dir.rsplit("/", 1)[-1])
        casos_json = gravar(escolhidos, fixtures, destino)
    except Recusa as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2
    selecionados = [c["id"] for c in escolhidos]
    t = triagem(casos_json, loja_dir, selecionados)

    resultado = {
        "loja": loja,
        "loja_dir": loja_dir,
        "banco": {"origem": "casos_da_loja" if tipo == "loja" else "casos_externos",
                  "caminho": str(banco), "casos": len(casos)},
        "selecionados": selecionados,
        "subconjunto": str(casos_json),
        "triagem": t,
        "casos_que_chegam_ao_modelo": t["ao_modelo"],
        "chamadas_logicas_previstas": len(t["ao_modelo"]) if t["estado"] != "erro_de_execucao" else None,
        "nota": NOTA_CHAMADAS,
        "comando_eval_paga": comando(["python", "eval.py", "--casos", str(casos_json)],
                                     env={"LOJA_DIR": loja_dir}),
    }
    if a.json:
        print(json.dumps(resultado, ensure_ascii=False, indent=1))
    else:
        origem = "banco da loja" if tipo == "loja" else "BANCO EXTERNO"
        print(f"{loja['id']} [{loja_dir}] ({origem}): {len(escolhidos)}/{len(casos)} casos selecionados → {casos_json}")
        if t["estado"] == "erro_de_execucao":
            print(f"ERRO a correr ou a ler a triagem: {t['erro_de_execucao']}")
            if t.get("stderr"):
                print(f"  stderr: {t['stderr']}")
        else:
            print(f"triagem grátis: {len(t['pass'])} PASS, {len(t['falha'])} FALHA, {len(t['erro'])} ERRO"
                  + (" · CLIENTES PERDIDOS" if t["perdidos"] else ""))
            for marca in ("falha", "erro"):
                if t[marca]:
                    print(f"  {marca.upper()}: {', '.join(t[marca])}")
            print(f"chegam ao modelo: {len(t['ao_modelo'])} caso(s) → {len(t['ao_modelo'])} chamada(s) "
                  "lógica(s) prevista(s)")
            print(f"  ({NOTA_CHAMADAS})")
            if t["ao_modelo"]:
                print(f"  {', '.join(t['ao_modelo'])}")
                print(f"eval paga dirigida (só com orçamento aprovado): {resultado['comando_eval_paga']['humano']}")
    return {"verde": 0, "reprovada": 1}.get(t["estado"], 2)


if __name__ == "__main__":
    sys.exit(main())
