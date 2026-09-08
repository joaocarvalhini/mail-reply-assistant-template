#!/usr/bin/env python3
"""A admissão de uma loja, do formulário aos ficheiros de `lojas/<nome>/`.

    python criar_loja.py --contagem                  quantos campos existem, e onde
    python criar_loja.py --qualificacao              as perguntas de antes do preço
    python criar_loja.py --mapa                      a folha para montar o formulário
    python criar_loja.py --nova <nome>               abre a ficha de uma loja
    python criar_loja.py --formulario --loja <nome>  a 1.ª volta, para o cliente
    python criar_loja.py --validar    --loja <nome>  o que falta, o que se contradiz
    python criar_loja.py --seguimento --loja <nome>  a 2.ª volta, só com o que falta
    python criar_loja.py --ficha-publica --loja <nome>   a parte versionável da ficha

Porque existe
-------------
Admitir um cliente era `cp -r lojas/exemplo lojas/nova` e dias a escrever à mão
o `loja.toml`, a base de conhecimento, a voz e os exemplos. Nada verificava o
que tinha ficado por responder, e o que faltava só aparecia a meio da escrita —
ou em produção.

O que esta ferramenta faz é separar três coisas que estavam misturadas: o
**formulário** que o cliente lê, a **ficha** estruturada onde as respostas
vivem, e a **base de conhecimento** que o assistente pode citar. As três saem
da mesma tabela de campos, e por isso não podem divergir.

O que **não** faz, de propósito: não infere políticas, não completa respostas,
não usa modelo nenhum. Um campo por responder continua por responder, aparece
no relatório de lacunas, e não produz uma linha de prosa.

Não lê o `.env` nem a caixa de correio. A loja entra por `--loja`.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from admissao import campos as tabela
from admissao import ficha as ficheiro
from admissao import formulario
from admissao import gerar as gerador
from admissao import guardas
from admissao import validacao
from nucleo.texto import saida_utf8

# Os formulários gerados são entregáveis, não código: vivem em entregas/, que
# o .gitignore já exclui por inteiro.
ENTREGAS = Path("entregas/admissao")

# A largura das marcas do relatório é a mesma do verificar.py, de propósito:
# quem corre as duas ferramentas no mesmo dia lê a mesma coluna.
MARCAS = {
    "ok": "[  OK  ]",
    "em_falta": "[ FALTA]",
    "opcional_em_falta": "[ falta]",
    "nao_aplicavel": "[  N/A ]",
    "invalido": "[INVAL.]",
    "contradicao": "[CONFL.]",
}


def _nome_da_loja(valor: str) -> str:
    """Aceita `a-nova-loja` ou `lojas/a-nova-loja`, e devolve o nome.

    As duas formas aparecem naturalmente: o nome é o que se escreve, o caminho
    é o que a shell completa.
    """
    return Path(valor.rstrip("/\\")).name


def _gravar(caminho: Path, texto: str) -> None:
    """Escreve em UTF-8 e LF, sempre.

    `write_bytes` e não `write_text`: no Windows o `write_text` traduz o \\n
    para \\r\\n, e um ficheiro cujo conteúdo depende do sistema operativo deixa
    de poder ser comparado byte a byte -- que é como a escrita idempotente sabe
    se alguma coisa mudou.
    """
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_bytes(texto.encode("utf-8"))


def _relatorio(f: ficheiro.Ficha, tudo: bool) -> tuple[str, int]:
    """O relatório de lacunas. Devolve o texto e o código de saída."""
    resultados = validacao.avaliar(f)
    conflitos = validacao.contradicoes(f)
    rever = validacao.a_rever(f)
    respondidos = sum(1 for r in resultados.values() if r.estado == "ok")

    linhas = [
        "",
        f"Ficha de {f.loja} — {len(resultados)} campos, {respondidos} respondidos",
        "",
    ]

    seccao_atual = ""
    for campo in tabela.CAMPOS:
        resultado = resultados.get(campo.chave)
        if resultado is None:
            continue
        interessa = tudo or resultado.estado in validacao.BLOQUEIA
        if not interessa:
            continue
        if campo.seccao != seccao_atual:
            seccao_atual = campo.seccao
            linhas.extend([seccao_atual, ""])
        linhas.append(f"  {MARCAS[resultado.estado]} {campo.chave}")
        if resultado.mensagem:
            linhas.append(f"           {resultado.mensagem}")

    if conflitos:
        linhas.extend(["", "Contradições", ""])
        for conflito in conflitos:
            linhas.append(f"  {MARCAS['contradicao']} " + " ↔ ".join(conflito.campos))
            linhas.append(f"           {conflito.descricao}")
            linhas.append(f"           Perguntar: {conflito.pergunta}")

    if rever:
        linhas.extend(["", "A confirmar antes do go-live", ""])
        for resultado in rever:
            linhas.append(f"  [ REVER] {resultado.campo}")
        linhas.append("           São campos com implicações jurídicas. Esta ferramenta")
        linhas.append("           não diz o que a lei obriga: confirme com o cliente.")

    conta: dict[str, int] = {}
    for resultado in resultados.values():
        conta[resultado.estado] = conta.get(resultado.estado, 0) + 1
    linhas.extend([
        "",
        "─" * 68,
        f"{conta.get('em_falta', 0)} obrigatórios em falta · "
        f"{len(conflitos)} contradições · "
        f"{conta.get('invalido', 0)} inválidos · "
        f"{conta.get('opcional_em_falta', 0)} opcionais em falta · "
        f"{conta.get('nao_aplicavel', 0)} não aplicáveis",
    ])

    estagio, motivos = validacao.prontidao(f)
    nomes = {
        "rascunho": "RASCUNHO — dá para pré-visualizar, não para gerar",
        "revisto": "REVISTO — nada em falta nem contraditório",
        "pronto_dry_run": "PRONTO PARA DRY-RUN — pode gerar e instalar",
    }
    linhas.extend(["", nomes[estagio]])
    for motivo in motivos:
        linhas.append(f"  falta: {motivo}")

    if estagio != "pronto_dry_run":
        linhas.extend([
            "",
            f"  python criar_loja.py --seguimento --loja {f.loja}",
        ])
    linhas.append("")
    return "\n".join(linhas), (0 if estagio == "pronto_dry_run" else 1)


def _registar_metricas(f: ficheiro.Ficha) -> None:
    """Uma linha por corrida, para melhorar a admissão do cliente seguinte."""
    destino = ficheiro.pasta(f.loja) / "metricas-admissao.jsonl"
    linha = json.dumps(validacao.metricas(f), ensure_ascii=False)
    with destino.open("a", encoding="utf-8") as saida:
        saida.write(linha + "\n")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Admissão de uma loja: formulários, ficha e validação.",
    )
    p.add_argument("--loja", default="",
                   help="nome da loja, ex.: a-nova-loja (ou lojas/a-nova-loja)")
    p.add_argument("--nova", default="", metavar="NOME",
                   help="abre a ficha de uma loja nova")
    p.add_argument("--contagem", action="store_true",
                   help="quantos campos existem, por volta")
    p.add_argument("--qualificacao", action="store_true",
                   help="as perguntas de viabilidade, antes do preço")
    p.add_argument("--mapa", action="store_true",
                   help="uma linha por campo, para montar o formulário noutra ferramenta")
    p.add_argument("--formulario", action="store_true",
                   help="a primeira volta do formulário do cliente")
    p.add_argument("--validar", action="store_true",
                   help="o que falta, o que é inválido e o que se contradiz")
    p.add_argument("--seguimento", action="store_true",
                   help="a segunda volta, só com o que ficou por resolver")
    p.add_argument("--ficha-publica", action="store_true", dest="ficha_publica",
                   help="a parte versionável da ficha, sem contactos nem casos")
    p.add_argument("--gerar", action="store_true",
                   help="mostra o que seria escrito em lojas/<nome>/")
    p.add_argument("--escrever", action="store_true",
                   help="com --gerar, escreve mesmo")
    p.add_argument("--preview", action="store_true",
                   help="gera para entregas/, a partir do que está só indicado")
    p.add_argument("--adotar", default="", metavar="FICHEIRO",
                   help="entrega um ficheiro gerado aos humanos, para sempre")
    p.add_argument("--tudo", action="store_true",
                   help="no relatório, mostra também os campos que estão bem")
    p.add_argument("--para", default="",
                   help="escreve num ficheiro em vez do sítio por omissão")
    args = p.parse_args(argv)

    saida_utf8()

    acoes = [args.contagem, args.qualificacao, args.mapa, args.formulario,
             args.validar, args.seguimento, args.ficha_publica, bool(args.nova),
             args.gerar, args.preview, bool(args.adotar)]
    if sum(bool(x) for x in acoes) != 1:
        p.error("escolha uma ação (ver --help)")

    if args.contagem:
        print()
        print(formulario.resumo_da_contagem(tabela.LOJA_TIPO))
        print()
        print("As duas últimas linhas são uma loja-tipo: só Portugal continental, sem")
        print("trocas e sem campanhas. É o número que interessa a quem preenche, porque")
        print("ninguém vê as três voltas ao mesmo tempo.")
        print()
        return 0

    if args.mapa:
        destino = Path(args.para) if args.para else ENTREGAS / "mapa-de-campos.md"
        _gravar(destino, formulario.mapa())
        print(f"Mapa de campos em {destino}")
        return 0

    if args.qualificacao:
        texto = formulario.qualificacao()
        if args.para:
            _gravar(Path(args.para), texto)
            print(f"Qualificação em {args.para}")
        else:
            print(texto)
        return 0

    if args.nova:
        nome = _nome_da_loja(args.nova)
        alvo = ficheiro.caminho(nome)
        if alvo.is_file():
            print(f"Já existe uma ficha em {alvo}. Nada foi alterado.")
            return 1
        ficheiro.gravar(ficheiro.Ficha(loja=nome), origem="nova")
        print(f"Ficha aberta em {alvo}")
        print()
        print("A ficha vive em estado/, que está fora do git: tem contactos e material")
        print("operacional. O que pode ser versionado é a ficha pública, e sai do")
        print("--ficha-publica quando houver respostas.")
        print()
        print("A seguir:")
        print(f"  python criar_loja.py --formulario --loja {nome}")
        return 0

    if not args.loja:
        p.error("esta ação precisa de --loja")
    nome = _nome_da_loja(args.loja)

    if args.formulario:
        destino = Path(args.para) if args.para else ENTREGAS / nome / "ficha-1a-volta.md"
        _gravar(destino, formulario.primeira_volta(nome))
        n = tabela.contagem()
        print(f"Formulário da 1.ª volta em {destino}")
        print(f"{n['ficha']} perguntas; as {n['complemento']} da 2.ª volta ficam para")
        print("depois do dry-run, quando o lojista já tiver visto rascunhos.")
        return 0

    f = ficheiro.carregar(nome)

    if args.validar:
        texto, codigo = _relatorio(f, args.tudo)
        print(texto)
        _registar_metricas(f)
        return codigo

    if args.seguimento:
        chaves = validacao.por_resolver(f)
        if not chaves:
            print(f"Nada por resolver em {nome}. Não há segunda volta a enviar.")
            return 0
        respostas: dict[str, str] = {}
        notas: dict[str, str] = {}
        resultados = validacao.avaliar(f)
        for chave in chaves:
            if resultados[chave].estado == "invalido" and f.bruto(chave) is not None:
                respostas[chave] = str(f.bruto(chave))
                notas[chave] = resultados[chave].mensagem
        for conflito in validacao.contradicoes(f):
            for chave in conflito.campos:
                notas[chave] = f"{conflito.descricao}. {conflito.pergunta}"
        destino = Path(args.para) if args.para else ENTREGAS / nome / "ficha-2a-volta.md"
        _gravar(destino, formulario.seguimento(chaves, nome, respostas, notas))
        print(f"Segunda volta em {destino}")
        print(f"{len(chaves)} perguntas, contra {tabela.contagem()['ficha']} da primeira.")
        return 0

    if args.adotar:
        if gerador.adotar(f, args.adotar):
            ficheiro.gravar(f, origem="adotar")
            print(f"{args.adotar} passa a ser escrito à mão. O gerador não lhe toca mais.")
            return 0
        print(f"{args.adotar} não estava a ser gerado. Nada mudou.")
        return 1

    if args.gerar or args.preview:
        producao = not args.preview
        destino = (Path("lojas") / nome if producao
                   else ENTREGAS / nome / "preview")
        if producao:
            estagio, motivos = validacao.prontidao(f)
            if estagio != "pronto_dry_run":
                print()
                print(f"Não gero para lojas/{nome}: a ficha está em {estagio.upper()}.")
                for motivo in motivos:
                    print(f"  falta: {motivo}")
                print()
                print("A pré-visualização não tem esse limite, porque não sai de entregas/:")
                print(f"  python criar_loja.py --preview --loja {nome}")
                return 1
        try:
            ficheiros = gerador.plano(f, destino, producao)
            gerador.verificar(ficheiros, destino, f)
        except guardas.GuardaFalhou as erro:
            print()
            print(f"ABORTADO, nada foi escrito: {erro}")
            return 1

        editados = [x for x in ficheiros if x.estado == "editado"]
        print()
        print(f"{'PRÉ-VISUALIZAÇÃO' if not producao else 'GERAÇÃO'} para {destino}")
        print()
        for x in ficheiros:
            print(f"  {x.estado:<11} {x.relativo}")
        if editados:
            print()
            print("Um ficheiro editado à mão não é reescrito. Ou devolve a alteração à")
            print("ficha, ou entrega-o de vez aos humanos:")
            for x in editados:
                print(f"  python criar_loja.py --adotar {x.relativo} --loja {nome}")
        if not args.escrever:
            print()
            print("Nada foi escrito. Para escrever mesmo, acrescente --escrever.")
            return 0

        tocados = gerador.escrever(ficheiros, destino, f)
        if producao:
            ficheiro.gravar(f, origem="gerar")
        print()
        if tocados:
            print(f"{len(tocados)} ficheiros escritos.")
        else:
            print("Nada mudou: nenhum ficheiro foi tocado, e a cache do prompt")
            print("continua quente.")
        return 0

    # --ficha-publica
    destino = Path(args.para) if args.para else Path("lojas") / nome / "ficha-publica.json"
    _gravar(destino, ficheiro.publica(f))
    print(f"Ficha pública em {destino}")
    print("Só factos de política: sem contactos, sem nomes de pessoas, sem casos.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
