"""Do que a seleção escolheu às páginas lidas: o laço de recolha.

Camada 4 (KD-4), passo 0 -- e é passo zero de propósito: corre antes de
qualquer chamada ao modelo, e é o que garante que nenhuma chamada acontece
sem a página estar obtida, convertida e com a proveniência colada.

A divisão de trabalho mantém-se a das macros anteriores: o KD-2 escolheu as
páginas (`paginas.Selecao`) e não as leu -- «seleciona, não lê»; o KD-3
converte um corpo já obtido em `Documento` e não vai à rede. Este módulo é a
ponte entre os dois, e mais nada: para cada página escolhida pede o corpo à
fronteira (`web.buscar`, a única via de rede do pacote) e entrega-o ao
`texto.da_resposta()`. Não escolhe, não valida URLs, não interpreta
conteúdo.

Falhas
------
Uma página que não se consegue ler **não interrompe** as outras: vira uma
`Falha` com URL, motivo (o vocabulário fechado de `web.MOTIVOS`, sem
invenção), detalhe e a proveniência da escolha (`campo`, `origem`). É esse
registo que alimenta o `paginas_falhadas` da corrida, e é ele que torna
impossível confundir «não se pôde ler» com «não havia lá nada»: a prova de
que a página não foi lida fica gravada ao lado do resultado. Uma recolha
com zero documentos e três falhas não diz nada sobre o conteúdo da loja.

A homepage não se descarrega duas vezes
---------------------------------------
A seleção já pediu a homepage (para extrair as ligações) e os `robots.txt`.
Se quem orquestra passar a **mesma** `CacheDeBusca` ao `selecionar()` e ao
`recolher()`, esses pedidos não voltam à rede: a cache é indexada pela
forma canónica do URL (a que o KD-2 grava nas páginas), e só guarda
respostas boas -- uma falha não fica memoizada, porque uma falha não é uma
resposta.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from descoberta import texto, web

__all__ = ["Falha", "Recolha", "CacheDeBusca", "recolher"]


@dataclass(frozen=True)
class Falha:
    """Uma página escolhida que não se conseguiu ler, e porquê.

    O `motivo` é sempre do vocabulário da fronteira: quem constrói a `Falha`
    recebe-o de um `ErroWeb`, e o `ErroWeb` já recusa motivos fora da lista.
    O `detalhe` é a mensagem para humanos -- lê-se, não se faz parsing dela.
    `campo` e `origem` são os da `Pagina` escolhida: dizem se a página era
    uma semente da ficha, a homepage ou uma descoberta, que é o que uma
    auditoria precisa para julgar o peso da falha sem voltar à rede.
    """

    url: str
    motivo: str
    detalhe: str = ""
    campo: str = ""
    origem: str = ""


@dataclass(frozen=True)
class Recolha:
    """O resultado inteiro: as páginas lidas e as que falharam.

    As duas listas são igualmente importantes. Os `documentos` seguem para a
    extração; as `falhas` seguem para a corrida, e enquanto houver uma a
    corrida não está completa -- logo nenhuma lacuna pode ser declarada a
    partir desta leitura.
    """

    documentos: tuple[texto.Documento, ...] = ()
    falhas: tuple[Falha, ...] = ()


class CacheDeBusca:
    """Um `buscar` com memória, para a recolha não repetir a seleção.

    Envolve o `buscar` real e memoiza por (URL canónico, tipos aceites) --
    a mesma chave com que a seleção e a recolha pedem a mesma página. A
    forma canónica é a de `web.canonico()`: é com ela que o KD-2 grava os
    URLs das páginas, e é por isso que a homepage pedida na seleção e na
    recolha cai na mesma entrada mesmo que a escrita do URL difira.

    Só se guardam respostas: um `ErroWeb` sobe como veio e não fica
    memoizado, porque uma falha de rede não é um facto sobre o servidor.
    """

    def __init__(self, buscar: Callable[..., web.Resposta]) -> None:
        self._buscar = buscar
        self._cache: dict[tuple[str, frozenset[str]], web.Resposta] = {}

    def __call__(self, url: str, *, tipos, **extra) -> web.Resposta:
        chave = (web.canonico(url) or url,
                 frozenset(t.strip().lower() for t in tipos))
        if chave not in self._cache:
            self._cache[chave] = self._buscar(url, tipos=tipos, **extra)
        return self._cache[chave]


def recolher(selecao, *, buscar: Callable[..., web.Resposta] = web.buscar
             ) -> Recolha:
    """Lê as páginas que a seleção escolheu: cada uma vira Documento ou Falha.

    A ordem é a da seleção -- que já é a ordem de prioridade (indicadas,
    homepage, descobertas). Cada `ErroWeb` vira uma `Falha` e o laço segue:
    uma página em baixo não deita fora as que se conseguiram ler, porque o
    conhecimento das boas é real e a falha da outra fica registada.

    O `buscar` é injetável, como em toda a fronteira: os testes correm sem
    rede, e o que substituem é a resposta do servidor, nunca o julgamento --
    os URLs aqui pedidos já passaram pelo `web.validar()` na seleção.
    """
    documentos: list[texto.Documento] = []
    falhas: list[Falha] = []
    for pagina in selecao.paginas:
        try:
            resposta = buscar(pagina.url, tipos=web.TIPOS_HTML)
        except web.ErroWeb as erro:
            falhas.append(Falha(pagina.url, erro.motivo, str(erro),
                                pagina.campo, pagina.origem))
            continue
        documentos.append(texto.da_resposta(resposta))
    return Recolha(tuple(documentos), tuple(falhas))
