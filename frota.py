#!/usr/bin/env python3
"""Todas as lojas, num sítio só. Corre do lado da agência, não no servidor.

    python frota.py                 uma linha por loja
    python frota.py --json          o mesmo, para outra ferramenta ler
    python frota.py --loja prova    só uma
    python frota.py --frota outra.toml

Porque existe
-------------
Com uma loja, entrar no servidor e correr o `situacao.py` chega. Com cinco, a
pergunta muda: **qual delas parou?** E essa não tem resposta se for preciso
visitar cinco máquinas para a fazer.

Isto não é infraestrutura nova. Não há agente nas máquinas dos clientes, não há
porta aberta, não há base de dados central e não há credencial nova: usa o
`ssh` que o `deploy/enviar.sh` já usa, corre lá o `situacao.py` que já lá está,
e junta os documentos aqui.

A topologia vive no `frota.toml`
--------------------------------
Que loja está em que máquina é conhecimento desta ferramenta e de mais
ninguém. O `situacao.py` não sabe onde corre nem quantas irmãs tem, e é isso
que permite mudar uma loja de máquina -- ou distribuir as lojas por várias --
sem alterar contrato nenhum.

Duas entradas com o mesmo `host` são duas lojas na mesma máquina. Entradas com
`host` diferente são lojas em máquinas diferentes. As duas formas funcionam ao
mesmo tempo, de propósito: é o que permite ter uma instalação antiga onde está
e as novas noutro lado.

O que **não** faz
-----------------
Não escreve, não reinicia, não corrige, não instala. Uma ferramenta de frota
que age é orquestração, e orquestração é outra fase -- com outras garantias,
outra autenticação e outro tipo de revisão. Esta só olha.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import tomllib
from pathlib import Path

FROTA = Path("frota.toml")

# O contrato que o situacao.py produz. A frota le por este nome e recusa
# tudo o resto: um documento de outra versao pode ter os mesmos campos com
# outro significado, e isso le-se pior do que nao ter documento nenhum.
CONTRATO = "situacao/1"

# O vocabulário de `saude` que um documento situacao/1 pode mesmo produzir
# (ver situacao.py, saude()), e os estados que essa função trata como não
# saudáveis (situacao.py, ESTADOS_MAUS). Repetidos aqui, e não importados,
# pela mesma razão que o CONTRATO acima é uma string literal e não um import:
# o situacao.py arrasta o assistente inteiro, e a frota é só stdlib.
SAUDE_VOCABULARIO = ("parada", "degradada", "ok")
ESTADOS_MAUS = ("erro-graph", "erro-saida", "erro-inesperado", "falhas",
                "usage_budget_exhausted")

# Segundos até desistir de uma máquina. Uma loja que não responde em 30
# segundos é uma loja com um problema, e é isso que se quer ver -- não uma
# frota inteira presa à espera dela.
TIMEOUT = 30

# BatchMode=yes é obrigatório e não uma opção: sem isso, um servidor que peça
# palavra-passe deixa a frota inteira à espera de alguém escrever no teclado.
# Com isto, falha depressa e aparece como inacessível, que é a verdade.
OPCOES_SSH = ("-o", "BatchMode=yes", "-o", f"ConnectTimeout={TIMEOUT}")


def saida_utf8() -> None:
    """O mesmo que o nucleo/texto.saida_utf8(), escrito aqui.

    Esta ferramenta é a única que corre do lado da agência e não precisa de
    nada do projeto: só stdlib. Importar o núcleo por causa de quatro linhas
    trazia o httpx atrás, e com ele a obrigação de ter o venv instalado para
    poder olhar para a frota.
    """
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8", errors="replace")


def carregar_frota(caminho: Path) -> list[dict]:
    if not caminho.is_file():
        sys.exit(
            f"Não encontrei o {caminho}.\n"
            "Copie o frota.example.toml e escreva lá as suas lojas. O ficheiro "
            "tem endereços de servidores de clientes e por isso não é "
            "versionado, tal como o .env."
        )
    with caminho.open("rb") as f:
        dados = tomllib.load(f)
    lojas = dados.get("loja", [])
    if not lojas:
        sys.exit(f"O {caminho} não tem nenhuma [[loja]].")
    return lojas


# O interpretador de uma instalação remota. Fixo, e não configurável: o
# frota.toml passou a poder nomear qualquer executável, e "qualquer
# executável" corrido por `ssh` num servidor de cliente é uma escolha que um
# ficheiro de topologia não devia poder fazer. Uma instalação usa o venv do
# sítio para onde o deploy escreve, e é sempre este caminho.
PYTHON_REMOTO = ".venv/bin/python"

# O que um subprocesso precisa do sistema para arrancar, e mais nada. Ver
# ambiente_da_loja(): tudo o que diga respeito a uma loja é deixado de fora de
# propósito.
DO_SISTEMA = (
    "PATH", "PATHEXT", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
    "SystemRoot", "SYSTEMROOT", "SystemDrive", "COMSPEC", "TEMP", "TMP",
    "LANG", "LC_ALL", "PYTHONPATH", "PYTHONIOENCODING", "PYTHONHOME",
)


def nome_da_loja(loja: dict) -> str:
    """O nome técnico desta entrada, e uma recusa se ele não for utilizável.

    Aqui aplica-se o mínimo e não o slug inteiro: uma loja instalada há meses
    com um nome fora da regra tem de continuar a poder ser observada -- excluir
    da frota precisamente a loja mais antiga seria o contrário do objetivo. O
    que se recusa é o que parte um comando remoto.
    """
    nome = loja.get("nome") or Path(loja["loja_dir"]).name
    mau = [c for c in nome if c.isspace() or c in "\"'`$;&|<>()"]
    if not nome or mau or nome.startswith("-"):
        sys.exit(f"nome de loja inválido no frota.toml: {nome!r}")
    return nome


def confirmar_host(host: str) -> str:
    """Um destino de ssh, e não uma opção de ssh.

    O host entra na linha de comandos antes do comando remoto, onde o `ssh`
    ainda aceita opções: um valor começado por `-` deixa de ser um destino e
    passa a ser uma instrução ao cliente de ssh. O ficheiro de topologia não
    tem nada que poder fazer isso.
    """
    if not host or host.startswith("-"):
        sys.exit(f"host inválido no frota.toml: {host!r}")
    if any(c.isspace() for c in host):
        sys.exit(f"host com espaços no frota.toml: {host!r}")
    return host


def ambiente_da_loja(loja: dict) -> dict:
    """O ambiente de um instantâneo local. **Não herda o desta ferramenta.**

    Copiava o `os.environ` inteiro e trocava duas chaves. Bastava correr o
    `frota.py` a partir de uma shell onde alguém tivesse exportado `ENV_FILE`,
    `DB_FILE` ou `MAILBOX` de uma loja -- ou correr a frota logo a seguir a
    olhar para uma loja -- para o instantâneo da loja seguinte ser tirado com
    metade da configuração da anterior. E um instantâneo errado numa frota é
    pior do que instantâneo nenhum: parece uma resposta.

    Fica só o que o sistema operativo precisa para arrancar um Python, mais as
    duas variáveis que dizem qual é a loja.
    """
    ambiente = {chave: os.environ[chave] for chave in DO_SISTEMA
                if chave in os.environ}
    ambiente["LOJA_DIR"] = loja["loja_dir"]
    if loja.get("env_file"):
        ambiente["ENV_FILE"] = loja["env_file"]
    return ambiente


def comando(loja: dict) -> list[str]:
    """O comando que produz o instantâneo desta loja.

    Uma loja local corre aqui mesmo; uma remota corre pelo ssh, na pasta da
    instalação. Nos dois casos é o mesmo `situacao.py --json`: o que muda é o
    transporte, e é só isso que esta ferramenta sabe fazer.
    """
    if loja.get("local"):
        # Localmente o ambiente vai no subprocess (ver ambiente_da_loja) e não
        # na linha de comandos, e o interpretador é este mesmo.
        return [sys.executable, "situacao.py", "--json"]

    ambiente = {"LOJA_DIR": loja["loja_dir"]}
    if loja.get("env_file"):
        ambiente["ENV_FILE"] = loja["env_file"]
    dentro = [PYTHON_REMOTO, "situacao.py", "--json"]
    atribuicoes = " ".join(f"{k}={shlex.quote(v)}" for k, v in ambiente.items())
    remoto = (f"cd {shlex.quote(loja.get('destino', '/opt/assistente'))} && "
              f"{atribuicoes} {' '.join(shlex.quote(p) for p in dentro)}")
    return ["ssh", *OPCOES_SSH, confirmar_host(loja.get("host", "")), remoto]


def perguntar(loja: dict) -> dict:
    """O documento desta loja, ou um que diga porque não se conseguiu obter.

    **Inacessível nunca é saudável.** É a distinção que a sonda de restos do
    deploy/enviar.sh já fazia com o código 9: um servidor que não respondeu não
    é um servidor limpo, é um servidor sobre o qual ninguém sabe nada. Aqui é
    igual -- uma loja que não responde aparece como problema, e não some da
    lista.
    """
    ambiente = ambiente_da_loja(loja) if loja.get("local") else None
    try:
        r = subprocess.run(comando(loja), capture_output=True, text=True,
                           timeout=TIMEOUT, env=ambiente,
                           # A pasta do projeto, e não a de onde alguém chamou
                           # a frota: o situacao.py resolve `lojas/<loja>` a
                           # partir do diretório de trabalho, e correr a frota
                           # de outra pasta dava "sem-dados" em todas as lojas
                           # locais.
                           cwd=str(Path(__file__).resolve().parent)
                           if loja.get("local") else None)
    except subprocess.TimeoutExpired:
        return _inacessivel(loja, f"não respondeu em {TIMEOUT}s")
    except OSError as exc:
        return _inacessivel(loja, f"{type(exc).__name__}: {exc}")

    # O código de saída manda, e manda sozinho. Um processo que saiu com 255 e
    # imprimiu um documento a dizer-se saudável está a dizer duas coisas
    # contraditórias, e a que se acredita é a do sistema operativo -- o
    # documento pode ser de outra corrida, de outra loja, ou de um `cat` que
    # alguém deixou num alias.
    if r.returncode != 0:
        return _inacessivel(loja, (r.stderr or "").strip()[-200:] or
                            f"saiu com código {r.returncode}")
    try:
        documento = json.loads(r.stdout)
    except json.JSONDecodeError:
        return _inacessivel(loja, "a resposta não era o documento esperado: "
                                  + r.stdout.strip()[:120])

    problema = validar(documento, loja)
    if problema:
        return _inacessivel(loja, problema)

    documento["onde"] = "local" if loja.get("local") else loja.get("host", "?")
    return documento


def validar(documento: object, loja: dict) -> str:
    """O que está errado com esta resposta, ou "" se não estiver nada.

    Uma frota que acredita no que lhe respondem não é uma frota, é uma lista de
    esperanças. O que se recebe atravessou um `ssh`, uma shell e um processo em
    máquina alheia, e cada um desses degraus tem maneiras de devolver qualquer
    coisa que se parece com uma resposta.

    O caso que mais interessa não é o JSON partido -- esse vê-se. É o
    **documento da loja errada**: pedir a B e receber o de A dá uma frota onde
    a loja A aparece duas vezes, saudável, e a B nunca aparece parada.
    """
    if not isinstance(documento, dict):
        return f"a resposta não é um documento: {type(documento).__name__}"
    if documento.get("contrato") != CONTRATO:
        return f"contrato inesperado: {documento.get('contrato')!r}"

    esperada = nome_da_loja(loja)
    if documento.get("loja") != esperada:
        return (f"pedi a loja {esperada!r} e respondeu {documento.get('loja')!r}")
    if loja.get("identificador") and documento.get("identificador") != loja["identificador"]:
        return (f"identificador inesperado: {documento.get('identificador')!r} "
                f"em vez de {loja['identificador']!r}")

    # Os tipos dos campos que a tabela lê. Um `"viva": "false"` é uma string
    # verdadeira, e uma loja parada passava a aparecer viva por causa de umas
    # aspas.
    if not isinstance(documento.get("viva"), bool):
        return f"campo 'viva' não é booleano: {documento.get('viva')!r}"
    for campo in ("estado", "saude"):
        if not isinstance(documento.get(campo), str):
            return f"campo {campo!r} não é texto: {documento.get(campo)!r}"

    # Coerência mínima entre os três campos, e não só o tipo de cada um. Sem
    # isto, um `viva=false, estado=falhas, saude=ok` passava por aqui: os
    # três são strings e booleanos válidos, e a frota tratava uma loja parada
    # e a falhar como saudável -- o próprio ponto da validação, contornado
    # por um documento que se contradiz a si mesmo em vez de estar mal
    # formado.
    viva, estado, saude = (documento["viva"], documento["estado"],
                           documento["saude"])
    if saude not in SAUDE_VOCABULARIO:
        return f"saude fora do vocabulário: {saude!r}"
    if saude == "ok" and not viva:
        return "saude='ok' mas viva=false"
    if saude == "ok" and estado in ESTADOS_MAUS:
        return f"saude='ok' mas estado={estado!r}"
    return ""


def _inacessivel(loja: dict, porque: str) -> dict:
    return {
        "contrato": "situacao/1",
        "loja": loja.get("nome") or Path(loja["loja_dir"]).name,
        "identificador": "",
        "onde": "local" if loja.get("local") else loja.get("host", "?"),
        "estado": "inacessivel",
        "viva": False,
        # Inacessivel nao e parada nem saudavel: e "ninguem sabe". Fica na
        # coluna da saude com nome proprio, para nao se confundir com uma loja
        # de que se sabe que esta parada.
        "saude": "inacessivel",
        "nota": porque,
    }


def _linha(d: dict) -> str:
    # A saude, e nao o "viva": uma loja pode ter corrido ha um minuto e estar a
    # falhar todas as passagens desde ontem. Enquanto a coluna foi o "viva",
    # essa loja aparecia aqui igual a uma saudavel.
    saude = d.get("saude") or ("viva" if d.get("viva") else "PARADA")
    custo = d.get("custo") or {}
    ciclo = d.get("ciclo") or {}
    batimento = d.get("batimento") or {}
    minutos = batimento.get("minutos_desde_a_ultima_passagem")
    return (
        f"  {d['loja'][:16]:<16} {saude:<7} {d.get('estado', '?')[:14]:<14} "
        f"{(str(round(minutos)) + 'min' if minutos is not None else '-'):>7} "
        f"{('$' + format(custo.get('total', 0), '.2f')):>8} "
        f"{str(ciclo.get('por_fechar', '-')):>4} "
        f"{d.get('onde', '')[:22]}"
    )


def relatar(documentos: list[dict]) -> None:
    # Precisa de atencao tudo o que nao esta "ok": parada, degradada ou
    # inacessivel. Uma loja degradada corre, e nao esta a servir ninguem.
    paradas = [d for d in documentos if (d.get("saude") or "?") != "ok"]
    print()
    print(f"  {'loja':<16} {'saúde':<7} {'estado':<14} {'passou':>7} "
          f"{'custo':>8} {'ciclo':>4} onde")
    print("  " + "─" * 76)
    for d in documentos:
        print(_linha(d))
    print()
    print(f"  {len(documentos)} loja(s) · {len(paradas)} a precisar de atenção")
    for d in paradas:
        motivo = d.get("nota") or (d.get("batimento") or {}).get("ultimo_erro") or ""
        print(f"    {d['loja']}: {d.get('estado')}"
              + (f" — {motivo[:90]}" if motivo else ""))
    print()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Todas as lojas, num sítio só")
    p.add_argument("--frota", type=Path, default=FROTA,
                   help=f"o ficheiro de topologia (omissão: {FROTA})")
    p.add_argument("--loja", default="", help="só esta loja")
    p.add_argument("--json", action="store_true",
                   help="os documentos todos, para outra ferramenta ler")
    args = p.parse_args(argv)

    saida_utf8()
    lojas = carregar_frota(args.frota)
    if args.loja:
        lojas = [l for l in lojas
                 if (l.get("nome") or Path(l["loja_dir"]).name) == args.loja]
        if not lojas:
            sys.exit(f"Não há nenhuma loja {args.loja!r} no {args.frota}.")

    documentos = [perguntar(l) for l in lojas]

    if args.json:
        print(json.dumps({"lojas": documentos}, ensure_ascii=False, indent=2))
    else:
        relatar(documentos)

    # Sai com 1 se alguma loja precisa de atenção: assim isto serve como
    # verificação num cron sem ninguém ter de ler a tabela.
    return 0 if all((d.get("saude") or "?") == "ok" for d in documentos) else 1


if __name__ == "__main__":
    raise SystemExit(main())
