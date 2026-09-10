#!/usr/bin/env python3
"""Como está esta loja. Um instantâneo, para uma pessoa ou para uma máquina.

    python situacao.py            uma dúzia de linhas, para ler
    python situacao.py --json     o mesmo, com contrato, para o frota.py juntar
    python situacao.py --dias 7   a janela dos números (omissão: 30)

Porque existe
-------------
Para saber como está uma loja era preciso entrar no servidor dela e correr três
ferramentas: o `metricas.py` para os números, o `journalctl` para saber se a
passagem ainda corre, e o `medir_deriva.py` para o estado dos rascunhos. Com
uma loja dá; com cinco, ninguém o faz -- e o primeiro a dar pela loja parada é
o cliente.

Isto responde a essas perguntas de uma vez, e sem credencial nenhuma: lê a
base de dados desta loja e a configuração dela, e mais nada. Nenhuma chamada ao
modelo, ao correio ou ao comércio. Pode correr numa cópia da base, noutra
máquina, sem chaves.

O contrato
----------
O `--json` tem versão (`situacao/1`) e é ele que o `frota.py` lê, hoje por
`ssh`. É deliberado que a topologia -- que loja está em que máquina -- viva no
frota.toml e não aqui: esta ferramenta não sabe onde corre nem quantas irmãs
tem, e é isso que permite redistribuir lojas por mais máquinas sem alterar
contrato nenhum.

O que **não** faz: não decide nada, não escreve nada, não corrige nada. Uma
ferramenta de observação que age é outra coisa, e essa outra coisa não é desta
fase.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timedelta, timezone

import assistente as a

CONTRATO = "situacao/1"

# A partir de quantos minutos sem uma passagem a loja deixa de contar como
# viva. O temporizador corre de 2 em 2 minutos; 15 dá folga para um arranque
# lento, uma passagem demorada ou uma máquina a reiniciar, e continua a apanhar
# um serviço parado no espaço de um café.
MINUTOS_ATE_PARADA = 15


def _quando(valor: str) -> datetime | None:
    try:
        return datetime.strptime(valor, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def minutos_desde(marca: str, agora: datetime | None = None) -> float | None:
    """Minutos desde uma marca de tempo do registo. None se não houver marca."""
    quando = _quando(marca)
    if quando is None:
        return None
    agora = agora or datetime.now(timezone.utc)
    return (agora - quando).total_seconds() / 60


def esta_viva(marca: str, agora: datetime | None = None) -> bool:
    """Uma loja está viva se correu há pouco. Sem batimento nenhum, não está.

    Função à parte e sem base de dados para poder ser exercitada sozinha: é o
    juízo que decide se alguém é acordado, e um juízo desses não pode depender
    de haver um ficheiro no disco para ser testado.
    """
    minutos = minutos_desde(marca, agora)
    return minutos is not None and minutos < MINUTOS_ATE_PARADA


def situacao(cfg: a.Config, dias: int = 30) -> dict:
    """O documento desta loja. Nunca levanta por falta de base de dados."""
    documento: dict = {
        "contrato": CONTRATO,
        "loja": cfg.raiz.name,
        "identificador": cfg.identificador,
        "em": a.agora(),
        "janela_dias": dias,
        "configuracao": {
            "regime": cfg.regime,
            "dry_run": cfg.dry_run,
            "caixa": cfg.mailbox,
            "correio": cfg.fornecedor,
            "comercio": cfg.plataforma,
            "ia": cfg.fornecedor_ia,
            "modelo": cfg.modelo,
        },
    }

    if not cfg.db.is_file():
        # Uma loja acabada de instalar, ou um LOJA_DIR errado. As duas
        # merecem resposta e nenhuma merece um traceback: quem lê isto está a
        # olhar para cinco lojas de uma vez.
        documento["estado"] = "sem-dados"
        documento["viva"] = False
        documento["nota"] = f"não há base de dados em {cfg.db}"
        return documento

    con = a.abrir_db(cfg.db)
    try:
        return _com_a_base(documento, con, dias)
    finally:
        con.close()


def _com_a_base(documento: dict, con: sqlite3.Connection, dias: int) -> dict:
    desde = (datetime.now(timezone.utc) - timedelta(days=dias)).strftime(
        "%Y-%m-%dT%H:%M:%SZ")

    b = a.batimento(con)
    cursor = a.cursor_atual(con)
    resultados = a.contagem_de_resultados(con, desde)
    custo_emails = a.custo_dos_emails(con, desde)
    ferramentas = a.consumo_por_ferramenta(con, desde)
    custo_ferramentas = sum(f[2] or 0 for f in ferramentas)

    documento["viva"] = esta_viva(b["ultima_passagem"])
    documento["estado"] = b["estado"] or "nunca-correu"
    documento["batimento"] = {
        "ultima_passagem": b["ultima_passagem"],
        "minutos_desde_a_ultima_passagem": (
            round(minutos_desde(b["ultima_passagem"]) or 0, 1)
            if b["ultima_passagem"] else None),
        "ultima_decisao": b["ultima_decisao"],
        "ultimo_erro": b["ultimo_erro"],
        "ultimo_erro_em": b["ultimo_erro_em"],
        "falhas_seguidas": b["falhas_seguidas"],
    }
    # O cursor diz até onde a caixa foi lida. Um cursor a envelhecer com a
    # passagem a correr é outra avaria que o batimento sozinho não vê: o
    # serviço está vivo e não está a avançar.
    documento["cursor"] = {
        "em": cursor,
        "minutos_de_atraso": (round(minutos_desde(cursor) or 0, 1)
                              if cursor else None),
    }
    documento["processados"] = a.contagem_por_acao(con, desde)
    documento["ciclo"] = {
        "ultimo_fecho_em": a.ultimo_fecho_de_ciclo(con),
        "por_fechar": a.contar_rascunhos_por_fechar(con),
        "resultados": resultados,
        "aceites_sem_alteracao": resultados.get("enviado-tal-e-qual", 0),
        "editados": resultados.get("enviado-editado", 0),
        "apagados": resultados.get("apagado", 0),
    }
    documento["aprendizagem"] = {
        "divergencias_por_rever": a.contar_divergencias(con, "revisto_em"),
    }
    documento["custo"] = {
        "emails": round(custo_emails["custo"], 4),
        "ferramentas": round(custo_ferramentas, 4),
        "total": round(custo_emails["custo"] + custo_ferramentas, 4),
        "emails_que_chegaram_ao_modelo": custo_emails["emails"],
        "chamadas": custo_emails["chamadas"],
        "por_ferramenta": {f[0]: round(f[2] or 0, 4) for f in ferramentas},
        "cache_leitura": custo_emails["cache_leitura"],
        "cache_escrita": custo_emails["cache_escrita"],
    }
    return documento


def _linhas(d: dict) -> list[str]:
    """O mesmo documento, para uma pessoa ler sem contar chavetas."""
    cfg = d["configuracao"]
    saude = "VIVA" if d.get("viva") else "PARADA"
    linhas = [
        "",
        f"{d['loja']}  ({d['identificador']})  ·  {saude}  ·  {d['estado']}",
        f"  regime {cfg['regime']} · dry_run {cfg['dry_run']} · caixa {cfg['caixa']}",
        f"  correio {cfg['correio']} · comércio {cfg['comercio']} · "
        f"ia {cfg['ia']}/{cfg['modelo']}",
    ]
    if d["estado"] == "sem-dados":
        linhas += [f"  {d['nota']}", ""]
        return linhas

    b, ciclo, custo = d["batimento"], d["ciclo"], d["custo"]
    linhas += [
        "",
        f"  última passagem      {b['ultima_passagem'] or '(nunca)'}"
        + (f"  ({b['minutos_desde_a_ultima_passagem']} min)"
           if b["minutos_desde_a_ultima_passagem"] is not None else ""),
        f"  última decisão       {b['ultima_decisao'] or '(nenhuma)'}",
        f"  cursor               {d['cursor']['em'] or '(vazio)'}",
    ]
    if b["ultimo_erro"]:
        linhas.append(f"  último erro          {b['ultimo_erro_em']} — "
                      f"{b['ultimo_erro'][:80]}")
    if b["falhas_seguidas"]:
        linhas.append(f"  falhas seguidas      {b['falhas_seguidas']}")

    processados = " · ".join(f"{k} {v}" for k, v in
                             sorted(d["processados"].items())) or "(nenhum)"
    linhas += [
        "",
        f"  {d['janela_dias']} dias           {processados}",
        f"  ciclo                {ciclo['aceites_sem_alteracao']} tal e qual · "
        f"{ciclo['editados']} editados · {ciclo['apagados']} apagados · "
        f"{ciclo['por_fechar']} por fechar",
        f"  último fecho         {ciclo['ultimo_fecho_em'] or '(nunca)'}",
        f"  por rever            "
        f"{d['aprendizagem']['divergencias_por_rever']} divergência(s)",
        "",
        f"  custo                ${custo['total']:.2f}  "
        f"(emails ${custo['emails']:.2f} + ferramentas ${custo['ferramentas']:.2f})",
        "",
    ]
    return linhas


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="O estado desta loja, num instantâneo")
    p.add_argument("--json", action="store_true",
                   help="o documento com contrato, para uma máquina ler")
    p.add_argument("--dias", type=int, default=30,
                   help="janela dos números (omissão: 30)")
    args = p.parse_args(argv)

    a.saida_utf8()
    # Como o metricas.py: lê a base e a configuração, e mais nada. Exigir os
    # segredos impedia correr isto contra uma cópia da base, que é
    # precisamente o que se quer poder fazer quando há cinco lojas.
    cfg = a.carregar_config(True, a.SO_A_BASE)
    documento = situacao(cfg, args.dias)

    if args.json:
        print(json.dumps(documento, ensure_ascii=False, indent=2))
    else:
        print("\n".join(_linhas(documento)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
