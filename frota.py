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
import shlex
import subprocess
import sys
import tomllib
from pathlib import Path

FROTA = Path("frota.toml")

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


def comando(loja: dict) -> list[str]:
    """O comando que produz o instantâneo desta loja.

    Uma loja local corre aqui mesmo; uma remota corre pelo ssh, na pasta da
    instalação. Nos dois casos é o mesmo `situacao.py --json`: o que muda é o
    transporte, e é só isso que esta ferramenta sabe fazer.
    """
    python = loja.get("python") or (
        ".venv/bin/python" if not loja.get("local") else sys.executable)
    dentro = [python, "situacao.py", "--json"]
    ambiente = {"LOJA_DIR": loja["loja_dir"]}
    if loja.get("env_file"):
        ambiente["ENV_FILE"] = loja["env_file"]

    if loja.get("local"):
        # Localmente o ambiente vai no subprocess, não na linha de comandos.
        return dentro

    atribuicoes = " ".join(f"{k}={shlex.quote(v)}" for k, v in ambiente.items())
    remoto = (f"cd {shlex.quote(loja.get('destino', '/opt/assistente'))} && "
              f"{atribuicoes} {' '.join(shlex.quote(p) for p in dentro)}")
    return ["ssh", *OPCOES_SSH, loja["host"], remoto]


def perguntar(loja: dict) -> dict:
    """O documento desta loja, ou um que diga porque não se conseguiu obter.

    **Inacessível nunca é saudável.** É a distinção que a sonda de restos do
    deploy/enviar.sh já fazia com o código 9: um servidor que não respondeu não
    é um servidor limpo, é um servidor sobre o qual ninguém sabe nada. Aqui é
    igual -- uma loja que não responde aparece como problema, e não some da
    lista.
    """
    ambiente = None
    if loja.get("local"):
        import os

        ambiente = dict(os.environ, LOJA_DIR=loja["loja_dir"])
        if loja.get("env_file"):
            ambiente["ENV_FILE"] = loja["env_file"]

    try:
        r = subprocess.run(comando(loja), capture_output=True, text=True,
                           timeout=TIMEOUT, env=ambiente)
    except subprocess.TimeoutExpired:
        return _inacessivel(loja, f"não respondeu em {TIMEOUT}s")
    except OSError as exc:
        return _inacessivel(loja, f"{type(exc).__name__}: {exc}")

    if r.returncode != 0 and not r.stdout.strip():
        return _inacessivel(loja, (r.stderr or "").strip()[-200:] or
                            f"saiu com código {r.returncode}")
    try:
        documento = json.loads(r.stdout)
    except json.JSONDecodeError:
        return _inacessivel(loja, "a resposta não era o documento esperado: "
                                  + r.stdout.strip()[:120])
    documento["onde"] = "local" if loja.get("local") else loja.get("host", "?")
    return documento


def _inacessivel(loja: dict, porque: str) -> dict:
    return {
        "contrato": "situacao/1",
        "loja": loja.get("nome") or Path(loja["loja_dir"]).name,
        "identificador": "",
        "onde": "local" if loja.get("local") else loja.get("host", "?"),
        "estado": "inacessivel",
        "viva": False,
        "nota": porque,
    }


def _linha(d: dict) -> str:
    saude = "viva" if d.get("viva") else "PARADA"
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
    paradas = [d for d in documentos if not d.get("viva")]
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
    return 1 if any(not d.get("viva") for d in documentos) else 0


if __name__ == "__main__":
    raise SystemExit(main())
