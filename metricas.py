#!/usr/bin/env python3
"""Painel de números do registo local: para onde vão os emails e porquê.

    python metricas.py              últimos 30 dias
    python metricas.py --dias 7     só a última semana
    python metricas.py --tudo       desde sempre

Lê só o que já está gravado em processados. Não faz chamadas à API nem à
caixa — os números não mudam se este script correr dez vezes seguidas.

Serve para responder à pergunta que motivou toda esta arquitetura: a
percentagem de escalação está mesmo a descer, e em que categorias é que
ainda há trabalho a fazer?
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone

import assistente as a

LARGURA = 72


def _barra(n: int, total: int, largura: int = 30) -> str:
    if total == 0:
        return ""
    cheio = round(largura * n / total)
    return "█" * cheio + "░" * (largura - cheio)


def _tabela(titulo: str, contagem: Counter, total: int) -> None:
    if not contagem:
        return
    print(f"\n{titulo}")
    for chave, n in contagem.most_common():
        rotulo = (chave or "(vazio)")[:28]
        print(f"  {rotulo:<28} {n:>4}  {_barra(n, total)}  {n/total:.0%}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Métricas do registo local")
    p.add_argument("--dias", type=int, default=30, help="janela em dias (omissão: 30)")
    p.add_argument("--tudo", action="store_true", help="ignora a janela, usa tudo")
    args = p.parse_args(argv)

    a.saida_utf8()
    # Esta ferramenta lê a base e mais nada: nenhuma chamada ao modelo, ao
    # Graph ou à Shopify. Exigir esses segredos impedia inspecionar uma cópia
    # da base numa máquina que não seja o servidor -- ver SO_A_BASE.
    cfg = a.carregar_config(True, a.SO_A_BASE)
    con = a.abrir_db_existente(cfg.db)

    desde = ""
    if not args.tudo:
        desde = (datetime.now(timezone.utc) - timedelta(days=args.dias)).strftime(
            "%Y-%m-%dT%H:%M:%SZ")

    linhas = a.emails_processados(con, desde)
    resultados_draft = a.resultados_medidos(con, desde)
    custos = a.custos_por_email(con, desde)
    ferramentas = a.consumo_por_ferramenta(con, desde)
    # As chamadas que um email provocou e cuja resposta não se conseguiu ler:
    # não têm linha em `processados` -- a mensagem não pode ser marcada como
    # vista, ou nunca mais era tentada -- e ficam no consumo com origem de
    # email.
    ilegiveis = a.consumo_de_email(con, desde)

    janela = "todo o histórico" if args.tudo else f"últimos {args.dias} dia(s)"
    print(f"\n{len(linhas)} email(is) processado(s) · {janela}\n")
    # Uma loja em dry-run tem o aquecimento a correr e ainda não tem emails: o
    # custo existe na mesma, e sair aqui escondia-o. O mesmo vale para uma loja
    # cujo único gasto foi uma chamada cuja resposta não se conseguiu ler.
    if not linhas and not ferramentas and not ilegiveis["chamadas"]:
        print("Sem registos nesta janela.\n")
        return 0

    if linhas:
        acoes = Counter(acao or "(vazio)" for acao, *_ in linhas)
        total = len(linhas)
        print("─" * LARGURA)
        for chave in ("rascunhar", "escalar", "saltar"):
            n = acoes.get(chave, 0)
            print(f"  {chave:<12} {n:>4}  {_barra(n, total)}  {n/total:.0%}")
        outras = total - sum(acoes.get(c, 0) for c in ("rascunhar", "escalar", "saltar"))
        if outras:
            print(f"  outro/erro   {outras:>4}")

        escalados = [l for l in linhas if l[0] == "escalar"]
        if escalados:
            _tabela(
                f"Categoria dos {len(escalados)} escalado(s)",
                Counter(cat or "(sem categoria)" for _, cat, _, _ in escalados),
                len(escalados),
            )

            # A etiqueta "Urgente" só vale enquanto for rara: se disparar muito
            # acima do que se via nos dados históricos (~2 por semana), deixou de
            # querer dizer alguma coisa e o critério no prompt tem de apertar.
            urgentes = [l for l in escalados
                        if (l[2] or "").strip().lower() in ("sim", "alto", "alta")]
            if urgentes:
                print(f"\n{len(urgentes)} de {len(escalados)} escalado(s) marcados "
                      f"URGENTE ({len(urgentes) / len(escalados) * 100:.0f}%)")

            # Escalar não é ficar calado: quase todos devem trazer a resposta de
            # retenção já escrita, para quem revê não começar do zero.
            com_resposta = [l for l in escalados if (l[3] or "").strip()]
            print(f"{len(com_resposta)} de {len(escalados)} escalado(s) já trazem "
                  f"resposta escrita ({len(com_resposta) / len(escalados) * 100:.0f}%)")

    if resultados_draft:
        estados = Counter(r[0] for r in resultados_draft)
        _tabela(
            f"Resultado de {len(resultados_draft)} rascunho(s) verificado(s) "
            "pelo id (medir_deriva.py --fechar-ciclo)",
            estados, len(resultados_draft),
        )
        aceites = estados.get("enviado-tal-e-qual", 0)
        enviados = aceites + estados.get("enviado-editado", 0)
        if enviados:
            print(f"\nTaxa de aceitação sem alterações: {aceites}/{enviados} "
                  f"dos enviados ({aceites/enviados:.0%})")
    else:
        print("\nResultado dos rascunhos: sem dados ainda. Correr "
              "'medir_deriva.py --fechar-ciclo' periodicamente para começar a medir.")

    # O custo dos emails tem duas parcelas: as decisões gravadas, e as chamadas
    # que um email provocou e cuja resposta não se conseguiu ler -- essas não
    # têm linha em `processados`. Somar as duas parcelas aqui é o que impede a
    # conta dos emails de sair curta.
    custo_emails = sum(c[1] or 0 for c in custos) + ilegiveis["custo"]
    custo_ferramentas = sum(f[2] or 0 for f in ferramentas)

    if custos:
        total = custo_emails
        chamadas = sum(c[6] or 0 for c in custos)
        escrita = sum(c[4] or 0 for c in custos)
        leitura = sum(c[5] or 0 for c in custos)
        print(f"\n{'─' * LARGURA}")
        print(f"Custo · {len(custos)} email(is) que chegaram ao modelo\n")
        print(f"  total                     ${total:.2f}")
        print(f"  por email                 ${total/len(custos):.4f}")
        print(f"  chamadas ao modelo        {chamadas}  ({chamadas/len(custos):.2f} por email)")

        # A taxa de acerto da cache é o número que decide o custo nesta
        # arquitetura: o prefixo (~29K tokens) é o mesmo em todas as chamadas,
        # e lê-se a 0,1x ou reescreve-se a 2x consoante apanhe a cache quente.
        if escrita + leitura:
            print(f"  cache                     {100*leitura/(escrita+leitura):.0f}% lida "
                  f"({leitura:,} tokens) · {escrita:,} tokens reescritos".replace(",", " "))

        # Latência: mediana e p95, não média. Uma média esconde exatamente o
        # que interessa aqui -- o lote é de 25 emails processados em série e é
        # a cauda que decide se ele cabe na janela de dois minutos entre
        # passagens. Registada a partir de 03/09/2026.
        lat = sorted(c[7] for c in custos if c[7])
        if lat:
            p95 = lat[min(int(len(lat) * 0.95), len(lat) - 1)]
            print(f"  latência por email        {lat[len(lat)//2]/1000:.1f}s mediana · "
                  f"{p95/1000:.1f}s p95  ({len(lat)} com registo)")

        # Custo por resultado útil, não por token: um rascunho poupa uma
        # resposta inteira ao lojista; uma escalação poupa-lhe a investigação.
        for acao, etiqueta in (("rascunhar", "por rascunho"), ("escalar", "por escalação")):
            linhas_acao = [c for c in custos if c[0] == acao]
            if linhas_acao:
                soma = sum(c[1] or 0 for c in linhas_acao)
                print(f"  {etiqueta:<25} ${soma/len(linhas_acao):.4f}  "
                      f"({len(linhas_acao)} email(is), ${soma:.2f})")
    elif not ilegiveis["chamadas"]:
        print("\nCusto: sem dados ainda. O registo de tokens começou a 30/08/2026; "
              "emails anteriores não o têm.")

    if ilegiveis["chamadas"]:
        # Fora do bloco de cima de propósito: há lojas com chamadas ilegíveis e
        # nenhuma bem sucedida, e essas são as que mais precisam de aparecer.
        print(f"\n  respostas ilegíveis       {ilegiveis['chamadas']} chamada(s) "
              f"pagas sem decisão (${ilegiveis['custo']:.4f})")

    # O custo que não é de nenhum email. O aquecimento da cache corre num
    # temporizador todo o dia, o aprender.py compõe perguntas todas as noites,
    # e as ferramentas de bancada gastam por corrida. Ficava tudo fora desta
    # conta -- e a fatura da API é uma só, mensal e agregada.
    if ferramentas:
        print(f"\n{'─' * LARGURA}")
        print("Custo fora do caminho do email\n")
        for ferramenta, chamadas_f, custo_f, *_tokens in ferramentas:
            print(f"  {ferramenta:<25} ${custo_f:.4f}"
                  f"  ({chamadas_f} chamada(s))")
        print(f"\n  {'total das ferramentas':<25} ${custo_ferramentas:.2f}")
    else:
        print("\nFerramentas: sem consumo gravado nesta janela.")

    if custos or ferramentas or ilegiveis["chamadas"]:
        # A única linha que responde à pergunta "quanto é que esta loja custou".
        # As duas parcelas ficam à vista porque não se leem da mesma maneira: a
        # de cima escala com o volume de emails, a de baixo com o que nós
        # fizermos à loja.
        print(f"\n  {'TOTAL DA LOJA':<25} ${custo_emails + custo_ferramentas:.2f}"
              f"   (emails ${custo_emails:.2f} + ferramentas "
              f"${custo_ferramentas:.2f})")

    print(f"\n{'─' * LARGURA}")
    print("Para ver quais casos e não só quantos: lacunas.py")
    print("Para saber se o rascunho está bom: medir_deriva.py\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
