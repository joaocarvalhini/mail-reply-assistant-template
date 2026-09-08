"""As invariantes verificadas **antes** de escrever seja o que for.

Renderiza-se tudo em memória, correm-se as guardas, e só depois se escreve.
Nunca ao contrário: não há como desfazer a escrita de um ficheiro cujos bytes
são a chave da cache do prompt.

Três dessas invariantes já custaram caro neste projeto, e é por isso que aqui
estão como código e não como recomendação num documento.
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path

# As únicas chavetas simples que podem existir num fragmento do prompt. Todas
# as outras têm de estar duplicadas.
#
# `voz` e `exemplos` ficam de fora de propósito: são substituídos por
# str.replace() *antes* do format, e a voz entra primeiro -- um `{exemplos}`
# escrito dentro da voz seria substituído pela segunda passagem, num sítio onde
# ninguém o espera.
PERMITIDAS = frozenset({"empresa", "assinatura", "base", "limiar_urgencia",
                        "frequencia_urgente"})

_PRAZO_EM_PROSA = re.compile(r"prazo de (\d+) dias")

# A pasta que nenhuma geração pode tocar: dois sha256 congelados e cerca de
# duzentas chamadas de teste dependem do conteúdo dela byte a byte.
EXEMPLO = Path("lojas/exemplo")


class GuardaFalhou(RuntimeError):
    """Levantada antes de escrever. Nada foi para o disco."""


def confirmar_chavetas(texto: str, onde: str) -> None:
    """Toda a chaveta simples é uma das conhecidas; as outras estão duplicadas.

    Um `KeyError` dentro do `.format()` não estraga um email: mata a passagem
    inteira, para todos os emails, até alguém reparar. Esta guarda diz a linha
    e a coluna, o que o KeyError não diz.
    """
    i = 0
    linha = 1
    coluna = 1
    while i < len(texto):
        c = texto[i]
        if c == "\n":
            linha += 1
            coluna = 0
        if c in "{}" and i + 1 < len(texto) and texto[i + 1] == c:
            i += 2
            coluna += 2
            continue
        if c == "}":
            raise GuardaFalhou(f"{onde}: chaveta a fechar sozinha, linha {linha}")
        if c == "{":
            fim = texto.find("}", i)
            if fim == -1:
                raise GuardaFalhou(f"{onde}: chaveta aberta e nunca fechada, linha {linha}")
            nome = texto[i + 1:fim]
            if nome not in PERMITIDAS:
                conhecidas = ", ".join(sorted(PERMITIDAS))
                raise GuardaFalhou(
                    f"{onde}: {{{nome}}} na linha {linha} não é um campo do prompt. "
                    f"Conhecidos: {conhecidas}. Se era texto literal, duplique as chavetas."
                )
            i = fim + 1
            coluna += fim - i
            continue
        i += 1
        coluna += 1


def confirmar_prazo(base: str, dias: int) -> None:
    """As duas asserções que o teste `ConfiguracaoDaLoja` faz, mas antes dele.

    A suite percorre todas as lojas em `lojas/` e reprova se a base disser um
    prazo diferente do `loja.toml`, ou se disser dois prazos diferentes. Sem
    esta guarda, a falha aparecia a quem fizesse o próximo pull -- e não a
    quem escreveu a resposta que a causou.
    """
    if f"{dias} dias" not in base:
        raise GuardaFalhou(
            f"a base não diz «{dias} dias» em lado nenhum, e o loja.toml vai dizer "
            f"prazo_devolucao_dias = {dias}"
        )
    outros = {n for n in _PRAZO_EM_PROSA.findall(base) if n != str(dias)}
    if outros:
        raise GuardaFalhou(
            "a base fala em «prazo de " + ", ".join(sorted(outros)) + " dias», "
            f"além do prazo de devolução ({dias}). O assistente escreveria dois "
            "números diferentes na mesma resposta."
        )


def confirmar_fim(texto: str, sufixo: str, onde: str) -> None:
    """O fim do ficheiro é conteúdo: entra no prompt sem ser tocado.

    O `voz.md` é seguido imediatamente por um cabeçalho do molde genérico, e
    sem a linha em branco os dois colam-se. E qualquer byte a mais ou a menos
    reescreve o prefixo em cache.
    """
    if not texto.endswith(sufixo):
        raise GuardaFalhou(
            f"{onde} tem de acabar em {sufixo!r}, e acaba em {texto[-4:]!r}"
        )


def confirmar_lf(texto: str, onde: str) -> None:
    """Sem CR. O `.gitattributes` existe por causa disto.

    Uma conversão de fim de linha num checkout mudava o prefixo do prompt e
    punha todos os emails a pagar escrita de cache em vez de leitura, sem
    aviso nenhum.
    """
    if "\r" in texto:
        raise GuardaFalhou(f"{onde} tem CR: os ficheiros do prompt são LF")


def confirmar_fora_do_exemplo(destino: Path) -> None:
    """A loja de exemplo não se gera, não se altera, não se toca."""
    alvo = destino.resolve()
    exemplo = EXEMPLO.resolve()
    if alvo == exemplo or exemplo in alvo.parents:
        raise GuardaFalhou(
            f"{destino} está dentro de {EXEMPLO}, que é a loja de referência dos "
            "testes: dois sha256 congelados e a suite inteira dependem dela."
        )


def confirmar_knowledge_plana(caminhos: list[Path]) -> None:
    """Nada em subpastas da knowledge/, e nada em .txt.

    O carregador do prompt lê `knowledge/**/*` e aceita `.md` e `.txt`, mas o
    `deploy/enviar.sh` e o teste do prazo só olham para `knowledge/*.md` no
    topo. Um ficheiro fora dessa interseção entra no prompt pago e é invisível
    às duas verificações.
    """
    for caminho in caminhos:
        partes = caminho.as_posix().split("/")
        if "knowledge" not in partes:
            continue
        indice = partes.index("knowledge")
        if len(partes) - indice != 2:
            raise GuardaFalhou(f"{caminho}: a knowledge/ é plana, sem subpastas")
        if not caminho.name.endswith(".md"):
            raise GuardaFalhou(f"{caminho}: a knowledge/ só leva .md")


def provar_prompt(voz: str, exemplos: str, base: str) -> None:
    """A prova a sério: monta o prompt pelo caminho de produção.

    As guardas acima dão bons erros; esta dá a garantia. Se o `montar_prompt`
    levantar aqui, levantaria em produção na primeira passagem.
    """
    from nucleo.prompt import montar_prompt

    with tempfile.TemporaryDirectory() as tmp:
        pasta = Path(tmp)
        (pasta / "voz.md").write_bytes(voz.encode("utf-8"))
        (pasta / "exemplos.md").write_bytes(exemplos.encode("utf-8"))
        try:
            montar_prompt("Loja de Prova", "Equipa", base, pasta, 150, "às vezes")
        except (KeyError, IndexError, ValueError) as erro:
            raise GuardaFalhou(
                f"o prompt não monta com estes ficheiros: {type(erro).__name__}: {erro}"
            ) from erro
