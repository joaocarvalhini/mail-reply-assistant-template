#!/usr/bin/env python3
"""Verificação prévia — correr no dia da instalação, antes de ligar seja o que for.

    python verificar.py
    python verificar.py --outra-caixa outra-caixa@a-sua-empresa.pt
    python verificar.py --json

Confirma, por esta ordem, o que tem de estar bem para o assistente poder correr:
configuração, base de conhecimento, credencial do modelo, autenticação no
fornecedor de correio, leitura da caixa alvo e — o mais importante — que a
aplicação **não** consegue ler mais nenhuma caixa do inquilino.

Esse último ponto é a razão de este ficheiro existir. `Mail.ReadWrite` como
permissão de aplicação dá acesso a todas as caixas da empresa; é o
`New-ApplicationAccessPolicy` que o limita a uma. É o passo mais importante do
projeto e o mais fácil de esquecer, e um aviso no README não é um travão. Aqui é.

Sai com código 1 se alguma verificação obrigatória falhar, para poder ser usado
como porta de entrada num script de instalação.

O `--json`
----------
A mesma coisa, legível por uma máquina. Cada verificação tem um **id estável**
-- `ia.credencial`, `correio.restricao_caixa`, `comercio.token` -- e é o id que
é o contrato, não o título. O título é para uma pessoa ler no dia da
instalação e pode mudar; o id é o que uma dashboard vai ligar ao botão
"Testar ligação", e esse não muda sem se mudar a versão do contrato.

O nome do fornecedor vai num campo, e nunca dentro do título. Enquanto os
títulos diziam "Chave da Anthropic" e "Autenticação na Shopify", uma
instalação com outro fornecedor via o nome do fornecedor da primeira loja no
seu próprio relatório de instalação.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
import tomllib

import httpx

import assistente as a
from nucleo.custo import precos_de
from nucleo.protocolos import ErroCorreio

OK, FALHA, AVISO = "  OK  ", " FALHA", " AVISO"

# A versão do contrato da saída em JSON. Sobe quando um id desaparecer ou mudar
# de significado -- acrescentar uma verificação nova não é motivo, porque quem
# lê por id não repara nas que não conhece.
CONTRATO = "verificacao/1"


class Relatorio:
    """Recolhe o que foi verificado, e imprime-o à medida (ou não).

    Era só um contador com três métodos que imprimiam. Passa a guardar as
    verificações porque a mesma corrida tem de poder sair como texto para uma
    pessoa ou como documento para uma máquina -- e duas funções a produzir as
    duas saídas divergiriam à primeira verificação nova.
    """

    def __init__(self, silencioso: bool = False) -> None:
        self.falhas = 0
        self.avisos = 0
        self.silencioso = silencioso
        self.verificacoes: list[dict] = []

    def _registar(self, ident: str, estado: str, titulo: str, detalhe: str,
                  fornecedor: str = "") -> None:
        self.verificacoes.append({
            "id": ident,
            "estado": estado,
            "titulo": titulo,
            "detalhe": detalhe,
            "fornecedor": fornecedor,
        })
        if self.silencioso:
            return
        marca = {"ok": OK, "falha": FALHA, "aviso": AVISO}[estado]
        print(f"[{marca}] {titulo}" + (f" — {detalhe}" if detalhe else ""))

    def ok(self, ident: str, titulo: str, detalhe: str = "",
           fornecedor: str = "") -> None:
        self._registar(ident, "ok", titulo, detalhe, fornecedor)

    def falha(self, ident: str, titulo: str, detalhe: str,
              fornecedor: str = "") -> None:
        self.falhas += 1
        self._registar(ident, "falha", titulo, detalhe, fornecedor)

    def aviso(self, ident: str, titulo: str, detalhe: str,
              fornecedor: str = "") -> None:
        self.avisos += 1
        self._registar(ident, "aviso", titulo, detalhe, fornecedor)

    def documento(self, cfg: a.Config | None) -> dict:
        return {
            "contrato": CONTRATO,
            "loja": cfg.raiz.name if cfg else "",
            "identificador": cfg.identificador if cfg else "",
            "em": a.agora(),
            "resumo": {
                "estado": ("falha" if self.falhas
                           else "avisos" if self.avisos else "ok"),
                "falhas": self.falhas,
                "avisos": self.avisos,
            },
            "verificacoes": self.verificacoes,
        }


# Os erros que uma configuração mal escrita produz, e que este ficheiro existe
# para apanhar. Um `MAX_BODY_CHARS=banana` é um ValueError vindo de um int(),
# um loja.toml partido é um TOMLDecodeError, um ficheiro sem permissões é um
# OSError. São falhas de configuração, e uma verificação que rebenta com
# traceback perante uma delas é uma verificação que não serve para verificar.
#
# A lista é fechada de propósito: um erro de programação não tem nada que se
# disfarçar de "falha estruturada" num JSON bem formado.
ERROS_DE_CONFIGURACAO = (ValueError, OSError, tomllib.TOMLDecodeError)


def verificar_config(r: Relatorio) -> a.Config | None:
    try:
        # `None` e não `True`: forçar o dry_run fazia esta ferramenta verificar
        # uma instalação que não é a que vai correr. O aviso abaixo -- que
        # existe desde o primeiro dia -- nunca chegava a disparar, porque a
        # própria chamada garantia que a condição era falsa.
        cfg = a.carregar_config(None)
    except SystemExit as exc:
        r.falha("config", "Configuração", str(exc) or "configuração recusada")
        return None
    except ERROS_DE_CONFIGURACAO as exc:
        r.falha("config", "Configuração", f"{type(exc).__name__}: {exc}")
        return None
    r.ok("config", "Configuração", f"caixa {cfg.mailbox}, modelo {cfg.modelo}")
    if not cfg.dry_run:
        r.aviso("dry_run", "DRY_RUN",
                "está desligado: uma execução vai escrever na caixa")
    return cfg


def verificar_costuras(r: Relatorio, cfg: a.Config) -> bool:
    """Os três nomes configurados existem, e nenhum é um dublê a sério.

    É a mesma pergunta que a passagem faz no arranque, e tem de ser feita aqui
    também: quem corre o verificar.py está a decidir se liga o assistente, e
    uma instalação com `FORNECEDOR=falso` e `DRY_RUN=false` passava a
    verificação inteira -- os dublês respondem a tudo -- para depois não
    responder a um único cliente.
    """
    try:
        a.confirmar_costuras(cfg)
    except SystemExit as exc:
        r.falha("costuras", "Costuras configuradas", str(exc))
        return False
    r.ok("costuras", "Costuras configuradas",
         f"correio {cfg.fornecedor}, comércio {cfg.plataforma}, "
         f"ia {cfg.fornecedor_ia}")
    return True


def contar_tokens(cfg: a.Config, prompt: str) -> tuple[int, bool]:
    """(tokens, exato). O count_tokens é gratuito e é a única forma de saber o
    número a sério -- a regra de três "caracteres a dividir por 4" subestimava
    em cerca de 40% neste prompt (67748 caracteres para 28929 tokens, ou seja
    ~2,3 caracteres por token, não 4). Se a chamada falhar, cai na estimativa,
    que serve para o aviso mas não é para citar.
    """
    try:
        return a.criar_modelo(cfg).contar_tokens(sistema=prompt, texto="."), True
    except Exception:
        return len(prompt) // 3, False


def verificar_base(r: Relatorio, cfg: a.Config) -> None:
    try:
        base = a.carregar_base(a.documentos_de(cfg.knowledge_dir))
    except SystemExit as exc:
        r.falha("conhecimento.base", "Base de conhecimento", str(exc))
        return
    # Conta-se o prompt inteiro, não só a base: é o prompt que vai para cache.
    prompt = a.construir_prompt(cfg)
    tokens, exato = contar_tokens(cfg, prompt)
    marca = "" if exato else " (estimado)"
    r.ok("conhecimento.base", "Base de conhecimento",
         f"{len(base)} caracteres; prompt de {tokens} tokens{marca}")
    # O cache só pega a partir de um prefixo mínimo, que varia por modelo.
    minimo = 4096 if "haiku" in cfg.modelo else 1024
    if tokens < minimo:
        r.aviso(
            "conhecimento.cache", "Cache do prompt",
            f"{tokens} tokens abaixo do mínimo de {minimo} do {cfg.modelo}: "
            "cada email paga o prompt inteiro",
        )


def verificar_modelo(r: Relatorio, cfg: a.Config) -> None:
    """A credencial de quem serve o modelo, seja ele quem for.

    Chamava-se verificar_anthropic() e dizia "Chave da Anthropic" venha lá o
    que viesse no FORNECEDOR_IA. A arquitetura dizia-se agnóstica ao
    fornecedor e o relatório de instalação contradizia-a.
    """
    try:
        cliente = a.criar_modelo(cfg)
        # Sem sistema e sem esquema: a pergunta aqui é só se a chave abre a
        # porta, e um pedido mínimo é o que custa menos a fazer essa pergunta.
        _texto, uso = cliente.responder(texto="ok", max_tokens=1)
    except Exception as exc:
        r.falha("ia.credencial", f"Credencial de {cfg.fornecedor_ia}",
                f"{type(exc).__name__}: {str(exc)[:160]}", cfg.fornecedor_ia)
        return
    r.ok("ia.credencial", f"Credencial de {cfg.fornecedor_ia}",
         f"{cfg.modelo} respondeu", cfg.fornecedor_ia)
    # Custa cêntimos e corre uma vez por instalação. Fica gravado pela mesma
    # razão que o resto: o que não for gravado no dia não se recupera, e uma
    # ferramenta de fora da lista é como a lista deixa de estar fechada.
    a.registar_consumo_se_houver_base(cfg.db, "verificar", cfg, uso)

    # Que o modelo responda não quer dizer que se saiba quanto custa. Sem
    # preço na tabela, o registo grava 0.0 em cada linha e o metricas.py
    # imprime "$0.0000 por email" -- um zero que ninguém questiona. Aviso e
    # não falha: o assistente funciona na mesma, só fica sem contabilidade.
    if precos_de(cfg.fornecedor_ia, cfg.modelo) is None:
        r.aviso(
            "ia.preco", "Preço do modelo",
            f"o par ({cfg.fornecedor_ia}, {cfg.modelo}) não está em "
            "nucleo/custo.py: o custo vai ficar gravado a zero em todas as "
            "linhas. Acrescentar à tabela PRECOS",
            cfg.fornecedor_ia,
        )


def verificar_comercio(r: Relatorio, cfg: a.Config) -> None:
    loja = a.criar_comercio(cfg)
    try:
        loja._obter_token()
    except Exception as exc:
        r.falha("comercio.token", f"Autenticação em {cfg.plataforma}",
                f"{type(exc).__name__}: {str(exc)[:160]}", cfg.plataforma)
        return
    r.ok("comercio.token", f"Autenticação em {cfg.plataforma}",
         f"token obtido para {cfg.shopify_store}", cfg.plataforma)

    try:
        # Uma consulta a um número que não existe: confirma que o scope
        # read_orders está mesmo ativo, sem depender de haver encomendas.
        encontrada = loja.encomenda("0", "ninguem@nao-existe.invalid")
    except Exception as exc:
        r.falha("comercio.leitura", "Leitura de encomendas (read_orders)",
                f"{type(exc).__name__}: {str(exc)[:160]}", cfg.plataforma)
        return
    r.ok("comercio.leitura", "Leitura de encomendas (read_orders)",
         "consulta respondeu sem erro", cfg.plataforma)
    if encontrada is not None:
        r.aviso("comercio.encomenda_de_teste", "Encomenda de teste",
                "o número 0 devolveu uma encomenda real; inesperado",
                cfg.plataforma)


def verificar_graph(r: Relatorio, cfg: a.Config, outra: str | None) -> None:
    try:
        # O construtor do MSAL faz descoberta do tenant e falha aqui, não na
        # primeira chamada — um tenant errado rebenta antes de haver pedido.
        graph = a.criar_correio(cfg)
    except Exception as exc:
        r.falha("correio.ligacao", f"Ligação a {cfg.fornecedor}",
                f"{type(exc).__name__}: {str(exc)[:160]}", cfg.fornecedor)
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
        r.falha("correio.autenticacao", f"Autenticação em {cfg.fornecedor}",
                str(exc), cfg.fornecedor)
        return
    except ErroCorreio as exc:
        # Um ErroCorreio nasce sempre de uma resposta HTTP ao pedido da caixa,
        # e esse pedido só acontece com o token já obtido.
        r.ok("correio.autenticacao", f"Autenticação em {cfg.fornecedor}",
             "token obtido", cfg.fornecedor)
        r.falha("correio.caixa", "Leitura da caixa alvo",
                f"{type(exc).__name__}: {str(exc)[:160]}", cfg.fornecedor)
        return
    except Exception as exc:
        # Rede, DNS, TLS. Não se sabe em qual dos dois passos foi, e inventar
        # um dos dois mandava quem instala corrigir a coisa errada.
        r.falha("correio.ligacao", f"Ligação a {cfg.fornecedor}",
                f"{type(exc).__name__}: {str(exc)[:160]}", cfg.fornecedor)
        return
    r.ok("correio.autenticacao", f"Autenticação em {cfg.fornecedor}",
         "token obtido", cfg.fornecedor)
    r.ok("correio.caixa", "Leitura da caixa alvo", cfg.mailbox, cfg.fornecedor)

    verificar_restricao(r, cfg, graph, outra)


def verificar_restricao(
    r: Relatorio, cfg: a.Config, graph: a.Graph, outra: str | None
) -> None:
    """A aplicação tem de falhar a ler qualquer outra caixa. É o ponto crítico."""
    ident = "correio.restricao_caixa"
    titulo = "Restrição a uma caixa"
    if not outra:
        r.aviso(
            ident, titulo,
            "não verificada: correr outra vez com --outra-caixa <endereço real "
            "do inquilino> para confirmar o New-ApplicationAccessPolicy",
            cfg.fornecedor,
        )
        return

    if outra.lower() == cfg.mailbox:
        r.aviso(ident, titulo, "--outra-caixa é a própria caixa alvo",
                cfg.fornecedor)
        return

    # A mesma sonda que a passagem repete uma vez por dia (Finding P0-2), e a
    # mesmo vocabulário de três valores. Estava aqui refeita à mão, com
    # `"403" in str(exc)` -- que é precisamente o que as exceções tipadas de
    # nucleo/protocolos.py existem para não haver: a comparação por texto
    # dava "resposta inesperada" a qualquer 403 cuja mensagem mudasse de
    # forma, e "resposta inesperada" aqui lê-se como "não confirmei nada".
    try:
        resultado = graph.consegue_ler_caixa(outra)
    except ErroCorreio as exc:
        r.aviso(ident, titulo, f"resposta inesperada: {str(exc)[:120]}",
                cfg.fornecedor)
        return
    except httpx.HTTPError as exc:
        r.aviso(ident, titulo, f"{type(exc).__name__}: {exc}", cfg.fornecedor)
        return

    if resultado == "negado":
        r.ok(ident, titulo, f"acesso a {outra} negado, como deve ser",
             cfg.fornecedor)
    elif resultado == "inexistente":
        r.aviso(
            ident, titulo,
            f"{outra} devolveu 404 — a caixa pode não existir, o que não prova "
            "nada. Usar um endereço real do inquilino",
            cfg.fornecedor,
        )
    else:
        r.falha(
            ident, titulo,
            f"a aplicação LEU {outra}. A política de acesso não está a restringir — "
            "correr New-ApplicationAccessPolicy antes de continuar",
            cfg.fornecedor,
        )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Verificação prévia à instalação")
    p.add_argument(
        "--outra-caixa",
        help="endereço real de outra caixa do inquilino, para provar a restrição",
    )
    p.add_argument(
        "--json", action="store_true",
        help="a mesma verificação, com ids estáveis, para uma máquina ler",
    )
    args = p.parse_args(argv)

    a.saida_utf8()
    if not args.json:
        print("Verificação prévia\n")

    r = Relatorio(silencioso=args.json)

    def tudo() -> a.Config | None:
        c = verificar_config(r)
        if c is None:
            return None
        # As costuras primeiro: sem elas, as verificações seguintes constroem
        # adaptadores que a passagem se recusaria a construir, e diriam que
        # está tudo bem numa instalação que não arranca.
        if not verificar_costuras(r, c):
            return c
        verificar_base(r, c)
        verificar_modelo(r, c)
        verificar_graph(r, c, args.outra_caixa)
        verificar_comercio(r, c)
        return c

    if args.json:
        # As verificações podem escrever no log, e o log() imprime para o
        # stdout -- que é onde ele deve ir num serviço. Aqui o stdout é um
        # documento, e uma linha de log no meio dele torna-o ilegível para
        # quem o vai ler. Vai tudo para o stderr, onde uma pessoa continua a
        # vê-lo.
        with contextlib.redirect_stdout(sys.stderr):
            cfg = tudo()
    else:
        cfg = tudo()

    if args.json:
        # Só o documento, e mais nada: quem o lê é um programa, e uma linha de
        # prosa antes do JSON obriga-o a adivinhar onde começa.
        print(json.dumps(r.documento(cfg), ensure_ascii=False, indent=2))
        return 1 if r.falhas else 0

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
