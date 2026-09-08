#!/usr/bin/env python3
"""Verificação prévia — correr no dia da instalação, antes de ligar seja o que for.

    python verificar.py
    python verificar.py --outra-caixa outra-caixa@a-sua-empresa.pt

Confirma, por esta ordem, o que tem de estar bem para o assistente poder correr:
configuração, base de conhecimento, chave da Anthropic, autenticação no Graph,
leitura da caixa alvo e — o mais importante — que a aplicação **não** consegue ler
mais nenhuma caixa do inquilino.

Esse último ponto é a razão de este ficheiro existir. `Mail.ReadWrite` como
permissão de aplicação dá acesso a todas as caixas da empresa; é o
`New-ApplicationAccessPolicy` que o limita a uma. É o passo mais importante do
projeto e o mais fácil de esquecer, e um aviso no README não é um travão. Aqui é.

Sai com código 1 se alguma verificação obrigatória falhar, para poder ser usado
como porta de entrada num script de instalação.
"""

from __future__ import annotations

import argparse
import sys

import httpx

import assistente as a
from nucleo.custo import precos_de
from nucleo.protocolos import ErroCorreio

OK, FALHA, AVISO = "  OK  ", " FALHA", " AVISO"


class Relatorio:
    def __init__(self) -> None:
        self.falhas = 0
        self.avisos = 0

    def ok(self, titulo: str, detalhe: str = "") -> None:
        print(f"[{OK}] {titulo}" + (f" — {detalhe}" if detalhe else ""))

    def falha(self, titulo: str, detalhe: str) -> None:
        self.falhas += 1
        print(f"[{FALHA}] {titulo} — {detalhe}")

    def aviso(self, titulo: str, detalhe: str) -> None:
        self.avisos += 1
        print(f"[{AVISO}] {titulo} — {detalhe}")


def verificar_config(r: Relatorio) -> a.Config | None:
    try:
        cfg = a.carregar_config(True)
    except SystemExit as exc:
        r.falha("Configuração", str(exc))
        return None
    r.ok("Configuração", f"caixa {cfg.mailbox}, modelo {cfg.modelo}")
    if not cfg.dry_run:
        r.aviso("DRY_RUN", "está desligado: uma execução vai escrever na caixa")
    return cfg


def contar_tokens(cfg: a.Config, prompt: str) -> tuple[int, bool]:
    """(tokens, exato). O count_tokens é gratuito e é a única forma de saber o
    número a sério -- a regra de três "caracteres a dividir por 4" subestimava
    em cerca de 40% neste prompt (67748 caracteres para 28929 tokens, ou seja
    ~2,3 caracteres por token, não 4). Se a chamada falhar, cai na estimativa,
    que serve para o aviso mas não é para citar.
    """
    try:
        import anthropic

        cliente = anthropic.Anthropic(api_key=cfg.api_key)
        r = cliente.messages.count_tokens(
            model=cfg.modelo,
            system=[{"type": "text", "text": prompt}],
            messages=[{"role": "user", "content": "."}],
        )
        return int(r.input_tokens), True
    except Exception:
        return len(prompt) // 3, False


def verificar_base(r: Relatorio, cfg: a.Config) -> None:
    try:
        base = a.carregar_base(cfg.knowledge_dir)
    except SystemExit as exc:
        r.falha("Base de conhecimento", str(exc))
        return
    # Conta-se o prompt inteiro, não só a base: é o prompt que vai para cache.
    prompt = a.construir_prompt(cfg)
    tokens, exato = contar_tokens(cfg, prompt)
    marca = "" if exato else " (estimado)"
    r.ok("Base de conhecimento",
         f"{len(base)} caracteres; prompt de {tokens} tokens{marca}")
    # O cache só pega a partir de um prefixo mínimo, que varia por modelo.
    minimo = 4096 if "haiku" in cfg.modelo else 1024
    if tokens < minimo:
        r.aviso(
            "Cache do prompt",
            f"{tokens} tokens abaixo do mínimo de {minimo} do {cfg.modelo}: "
            "cada email paga o prompt inteiro",
        )


def verificar_anthropic(r: Relatorio, cfg: a.Config) -> None:
    try:
        import anthropic

        cliente = anthropic.Anthropic(api_key=cfg.api_key)
        cliente.messages.create(
            model=cfg.modelo,
            max_tokens=1,
            messages=[{"role": "user", "content": "ok"}],
        )
    except Exception as exc:
        r.falha("Chave da Anthropic", f"{type(exc).__name__}: {str(exc)[:160]}")
        return
    r.ok("Chave da Anthropic", f"{cfg.modelo} respondeu")

    # Que o modelo responda não quer dizer que se saiba quanto custa. Sem
    # preço na tabela, o registo grava 0.0 em cada linha e o metricas.py
    # imprime "$0.0000 por email" -- um zero que ninguém questiona. Aviso e
    # não falha: o assistente funciona na mesma, só fica sem contabilidade.
    if precos_de(cfg.modelo) is None:
        r.aviso(
            "Preço do modelo",
            f"{cfg.modelo} não está em nucleo/custo.py: o custo vai ficar "
            "gravado a zero em todas as linhas. Acrescentar à tabela PRECOS",
        )


def verificar_shopify(r: Relatorio, cfg: a.Config) -> None:
    shopify = a.Shopify(cfg)
    try:
        shopify._obter_token()
    except Exception as exc:
        r.falha("Autenticação na Shopify", f"{type(exc).__name__}: {str(exc)[:160]}")
        return
    r.ok("Autenticação na Shopify", f"token obtido para {cfg.shopify_store}")

    try:
        # Uma consulta a um número que não existe: confirma que o scope
        # read_orders está mesmo ativo, sem depender de haver encomendas.
        encontrada = shopify.encomenda("0", "ninguem@nao-existe.invalid")
    except Exception as exc:
        r.falha("Leitura de encomendas (read_orders)", f"{type(exc).__name__}: {str(exc)[:160]}")
        return
    r.ok("Leitura de encomendas (read_orders)", "consulta respondeu sem erro")
    if encontrada is not None:
        r.aviso("Encomenda de teste", "o número 0 devolveu uma encomenda real; inesperado")


def verificar_graph(r: Relatorio, cfg: a.Config, outra: str | None) -> None:
    try:
        # O construtor do MSAL faz descoberta do tenant e falha aqui, não na
        # primeira chamada — um tenant errado rebenta antes de haver pedido.
        # Específico do Outlook: monta URLs do Graph à mão, fora do protocolo. Ver
        # docs/template/como-acrescentar-um-fornecedor.md, "As ferramentas que ficam de fora".
        graph = a.Graph(cfg)
    except Exception as exc:
        r.falha("Ligação ao Graph", f"{type(exc).__name__}: {str(exc)[:160]}")
        return

    # verificar_ligacao() faz as duas coisas por esta ordem: pede o token e lê
    # uma mensagem da caixa alvo. Qual delas falhou lê-se no tipo da exceção,
    # e é por isso que continuam a dar duas linhas no relatório -- no dia da
    # instalação, "o segredo está errado" e "a caixa não é esta" são
    # diagnósticos diferentes e as correções também.
    try:
        graph.verificar_ligacao()
    except SystemExit as exc:
        # Só o _token() sai por aqui: o MSAL não devolveu token nenhum.
        r.falha("Autenticação no Graph", str(exc))
        return
    except ErroCorreio as exc:
        # Um ErroCorreio nasce sempre de uma resposta HTTP ao pedido da caixa,
        # e esse pedido só acontece com o token já obtido.
        r.ok("Autenticação no Graph", "token obtido")
        r.falha("Leitura da caixa alvo", f"{type(exc).__name__}: {str(exc)[:160]}")
        return
    except Exception as exc:
        # Rede, DNS, TLS. Não se sabe em qual dos dois passos foi, e inventar
        # um dos dois mandava quem instala corrigir a coisa errada.
        r.falha("Ligação ao Graph", f"{type(exc).__name__}: {str(exc)[:160]}")
        return
    r.ok("Autenticação no Graph", "token obtido")
    r.ok("Leitura da caixa alvo", cfg.mailbox)

    verificar_restricao(r, cfg, graph, outra)


def verificar_restricao(
    r: Relatorio, cfg: a.Config, graph: a.Graph, outra: str | None
) -> None:
    """A aplicação tem de falhar a ler qualquer outra caixa. É o ponto crítico."""
    if not outra:
        r.aviso(
            "Restrição a uma caixa",
            "não verificada: correr outra vez com --outra-caixa <endereço real "
            "do inquilino> para confirmar o New-ApplicationAccessPolicy",
        )
        return

    if outra.lower() == cfg.mailbox:
        r.aviso("Restrição a uma caixa", "--outra-caixa é a própria caixa alvo")
        return

    # A mesma sonda que a passagem repete uma vez por dia (Finding P0-2), e o
    # mesmo vocabulário de três valores. Estava aqui refeita à mão, com
    # `"403" in str(exc)` -- que é precisamente o que as exceções tipadas de
    # nucleo/protocolos.py existem para não haver: a comparação por texto
    # dava "resposta inesperada" a qualquer 403 cuja mensagem mudasse de
    # forma, e "resposta inesperada" aqui lê-se como "não confirmei nada".
    try:
        resultado = graph.consegue_ler_caixa(outra)
    except ErroCorreio as exc:
        r.aviso("Restrição a uma caixa", f"resposta inesperada: {str(exc)[:120]}")
        return
    except httpx.HTTPError as exc:
        r.aviso("Restrição a uma caixa", f"{type(exc).__name__}: {exc}")
        return

    if resultado == "negado":
        r.ok("Restrição a uma caixa", f"acesso a {outra} negado, como deve ser")
    elif resultado == "inexistente":
        r.aviso(
            "Restrição a uma caixa",
            f"{outra} devolveu 404 — a caixa pode não existir, o que não prova "
            "nada. Usar um endereço real do inquilino",
        )
    else:
        r.falha(
            "Restrição a uma caixa",
            f"a aplicação LEU {outra}. A política de acesso não está a restringir — "
            "correr New-ApplicationAccessPolicy antes de continuar",
        )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Verificação prévia à instalação")
    p.add_argument(
        "--outra-caixa",
        help="endereço real de outra caixa do inquilino, para provar a restrição",
    )
    args = p.parse_args(argv)

    a.saida_utf8()
    print("Verificação prévia\n")

    r = Relatorio()
    cfg = verificar_config(r)
    if cfg is not None:
        verificar_base(r, cfg)
        verificar_anthropic(r, cfg)
        verificar_graph(r, cfg, args.outra_caixa)
        verificar_shopify(r, cfg)

    print()
    if r.falhas:
        print(f"{r.falhas} verificação(ões) falharam. Não ligar o assistente.")
    elif r.avisos:
        print(f"Tudo passou, com {r.avisos} aviso(s) a rever acima.")
    else:
        print("Tudo passou.")

    print(
        "\nO SPF e o DKIM não são verificáveis daqui. No DNS do domínio:\n"
        f"  nslookup -type=txt {cfg.mailbox.partition('@')[2] if cfg else 'dominio.pt'}\n"
        f"  nslookup -type=cname selector1._domainkey."
        f"{cfg.mailbox.partition('@')[2] if cfg else 'dominio.pt'}"
    )
    return 1 if r.falhas else 0


if __name__ == "__main__":
    raise SystemExit(main())
