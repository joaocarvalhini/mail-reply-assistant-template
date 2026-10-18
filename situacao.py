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
from typing import Callable

import assistente as a
from nucleo import pausa

CONTRATO = "situacao/1"

# A partir de quantos minutos sem uma passagem a loja deixa de contar como
# viva. O temporizador corre de 2 em 2 minutos; 15 dá folga para um arranque
# lento, uma passagem demorada ou uma máquina a reiniciar, e continua a apanhar
# um serviço parado no espaço de um café.
MINUTOS_ATE_PARADA = 15

# Quanto se tolera de relógio adiantado. Uma marca no futuro não é um sinal de
# saúde: ou o relógio da máquina está errado, ou alguém escreveu na base à mão.
# Sem este limite, um relógio adiantado um dia dava uma loja eternamente
# "viva" -- e a frota deixava de ver que ela parou.
MINUTOS_DE_FOLGA_NO_FUTURO = 5

# Os estados de passagem que não são saúde. A loja pode ter corrido há um
# minuto e estar a falhar em todas as passagens: "correu" e "correu bem" são
# perguntas diferentes, e juntá-las num só campo era dar por saudável uma loja
# que não responde a ninguém desde ontem.
#
# `usage_budget_exhausted` (BR-03c): a passagem correu, mas deixou emails
# retidos por falta de crédito de IA -- a loja não está a servir os clientes
# dela, e a saúde fica degradada (§3.19) em vez de «ok».
ESTADOS_MAUS = ("erro-graph", "erro-saida", "erro-inesperado", "falhas",
                "usage_budget_exhausted")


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

    Uma marca no futuro também não conta. Não é um sinal de saúde: ou o relógio
    da máquina está errado, ou alguém escreveu na base à mão -- e nos dois
    casos uma loja parada ficava "viva" para sempre.
    """
    minutos = minutos_desde(marca, agora)
    if minutos is None:
        return False
    return -MINUTOS_DE_FOLGA_NO_FUTURO <= minutos < MINUTOS_ATE_PARADA


def saude(viva: bool, estado: str, falhas_seguidas: int = 0) -> str:
    """Três palavras, e não duas: **parada**, **degradada**, **ok**.

    "Viva" responde a "correu há pouco?". Não responde a "está a servir os
    clientes dela?" -- uma loja pode correr de dois em dois minutos, certinha,
    e falhar todas as passagens contra o Graph desde ontem. Enquanto isto foi
    um só campo, essa loja aparecia na frota exatamente como uma saudável.
    """
    if not viva:
        return "parada"
    if estado in ESTADOS_MAUS or falhas_seguidas:
        return "degradada"
    return "ok"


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
        # A pausa pedida pelo lojista (M2-F), lida do disco — a marca que os
        # executores de pausar/retomar escrevem e que a passagem respeita. É
        # daqui, e só daqui, que o dashboard sabe que a loja está pausada.
        "pausada": pausa.esta_pausada(pausa.pasta_de(cfg.raiz)),
    }

    if not cfg.db.is_file():
        # Uma loja acabada de instalar, ou um LOJA_DIR errado. As duas
        # merecem resposta e nenhuma merece um traceback: quem lê isto está a
        # olhar para cinco lojas de uma vez. E nenhuma merece uma base criada
        # por ter sido observada.
        documento["estado"] = "sem-dados"
        documento["viva"] = False
        documento["saude"] = "parada"
        documento["nota"] = f"não há base de dados em {cfg.db}"
        return documento

    # Em modo de leitura: este processo não pode alterar um byte da base que
    # está a descrever. Ver nucleo/registo.abrir_db_para_leitura().
    con = a.abrir_db_para_leitura(cfg.db)
    try:
        return _com_a_base(documento, con, dias)
    finally:
        con.close()


def _tolerante(consulta: Callable, omissao):
    """O valor da consulta, ou a omissão se a base for mais antiga do que o
    código.

    Sem a migração que o abrir_db() faria, uma coluna acrescentada depois
    pode não existir -- e o preço de nunca migrar é ter de aguentar isso.
    Uma secção do
    documento que não se consegue ler vale menos do que as outras; um traceback
    faz perder as outras todas.
    """
    try:
        return consulta()
    except sqlite3.OperationalError:
        return omissao


def _com_a_base(documento: dict, con: sqlite3.Connection, dias: int) -> dict:
    desde = (datetime.now(timezone.utc) - timedelta(days=dias)).strftime(
        "%Y-%m-%dT%H:%M:%SZ")

    # Cada secção é lida à parte e tolera faltar: uma base mais antiga do que
    # o código não tem as colunas que a migração do abrir_db() lhe daria, e
    # aqui não se migra nada. Ver _tolerante().
    b = a.batimento(con)
    cursor = a.cursor_atual(con)
    resultados = _tolerante(lambda: a.contagem_de_resultados(con, desde), {})
    custo_emails = _tolerante(
        lambda: a.custo_dos_emails(con, desde),
        {"emails": 0, "custo": 0.0, "chamadas": 0,
         "cache_leitura": 0, "cache_escrita": 0})
    ferramentas = _tolerante(lambda: a.consumo_por_ferramenta(con, desde), [])
    custo_ferramentas = sum(f[2] or 0 for f in ferramentas)

    documento["viva"] = esta_viva(b["ultima_passagem"])
    documento["estado"] = b["estado"] or "nunca-correu"
    documento["saude"] = saude(documento["viva"], documento["estado"],
                               b["falhas_seguidas"])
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
    documento["processados"] = _tolerante(
        lambda: a.contagem_por_acao(con, desde), {})
    documento["ciclo"] = {
        "ultimo_fecho_em": _tolerante(lambda: a.ultimo_fecho_de_ciclo(con), ""),
        "por_fechar": _tolerante(lambda: a.contar_rascunhos_por_fechar(con), 0),
        "resultados": resultados,
        "aceites_sem_alteracao": resultados.get("enviado-tal-e-qual", 0),
        "editados": resultados.get("enviado-editado", 0),
        "apagados": resultados.get("apagado", 0),
    }
    documento["aprendizagem"] = {
        # Chamava-se `divergencias_por_rever`, e não é isso que conta: conta as
        # linhas com rascunho gravado e fio que ainda não foram marcadas como
        # olhadas. Se houve divergência entre o rascunho e o que o lojista
        # enviou -- e quanta -- só se sabe depois de o aprender.py ir buscar a
        # resposta real e comparar. Um nome que promete um juízo já feito faz
        # ler o número como uma medida de qualidade, e ele é uma fila de
        # trabalho.
        "casos_por_analisar": _tolerante(
            lambda: a.contar_divergencias(con, "revisto_em"), 0),
    }
    # As chamadas ficam separadas pela mesma razão que o custo: as de email
    # escalam com o volume que o lojista recebe, as das ferramentas com o que
    # nós fizermos à loja. Um campo `chamadas` sozinho -- que só contava as de
    # email -- lia-se como o total, e uma tarde a afinar o prompt desaparecia
    # da conta.
    chamadas_de_ferramentas = sum(f[1] or 0 for f in ferramentas)
    documento["custo"] = {
        "emails": round(custo_emails["custo"], 4),
        "ferramentas": round(custo_ferramentas, 4),
        "total": round(custo_emails["custo"] + custo_ferramentas, 4),
        "emails_que_chegaram_ao_modelo": custo_emails["emails"],
        "chamadas_de_email": custo_emails["chamadas"],
        "chamadas_de_ferramentas": chamadas_de_ferramentas,
        "chamadas_total": custo_emails["chamadas"] + chamadas_de_ferramentas,
        "por_ferramenta": {f[0]: round(f[2] or 0, 4) for f in ferramentas},
        "cache_leitura": custo_emails["cache_leitura"],
        "cache_escrita": custo_emails["cache_escrita"],
    }
    return documento


def _linhas(d: dict) -> list[str]:
    """O mesmo documento, para uma pessoa ler sem contar chavetas."""
    cfg = d["configuracao"]
    estado_de_saude = (d.get("saude") or "?").upper()
    linhas = [
        "",
        f"{d['loja']}  ({d['identificador']})  ·  {estado_de_saude}"
        f"  ·  {d['estado']}",
        f"  regime {cfg['regime']} · dry_run {cfg['dry_run']} · caixa {cfg['caixa']}",
        f"  correio {cfg['correio']} · comércio {cfg['comercio']} · "
        f"ia {cfg['ia']}/{cfg['modelo']}",
    ]
    if d.get("pausada"):
        linhas.append("  PAUSADA pelo lojista — nenhuma passagem corre até retomar")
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
        f"  por analisar         "
        f"{d['aprendizagem']['casos_por_analisar']} caso(s) com rascunho",
        "",
        f"  custo                ${custo['total']:.2f}  "
        f"(emails ${custo['emails']:.2f} + ferramentas ${custo['ferramentas']:.2f})",
        f"  chamadas             {custo['chamadas_total']} "
        f"({custo['chamadas_de_email']} de email + "
        f"{custo['chamadas_de_ferramentas']} de ferramentas)",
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
    # `None` e nao `True`: forcar o dry_run fazia o documento dizer que uma
    # loja em producao estava em simulacao -- e o dry_run e um dos campos
    # que a frota mostra. `so_leitura` porque observar nao pode criar a
    # pasta de estado nem escrever a marca de dono da loja observada.
    cfg = a.carregar_config(None, a.SO_A_BASE, so_leitura=True)
    documento = situacao(cfg, args.dias)

    if args.json:
        print(json.dumps(documento, ensure_ascii=False, indent=2))
    else:
        print("\n".join(_linhas(documento)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
