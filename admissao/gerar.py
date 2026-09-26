"""Da ficha para os ficheiros da loja, sem escrever nada por engano.

Ordem, e não é negociável: **renderiza-se tudo em memória, correm-se as
guardas, e só depois se escreve**. Não há como desfazer a escrita de um
ficheiro cujos bytes são a chave da cache do prompt.

Três recusas deliberadas
------------------------
O `prompt/exemplos.md` e o `casos.json` **não se geram**. Exemplos são
especificação de comportamento, não factos: um exemplo inventado ensina o
modelo a inventar. E um banco de ensaio derivado das mesmas respostas que
geraram a base não testa nada -- passa sempre, e não diz nada sobre a
realidade. Os dois são copiados do molde e assinalados como trabalho humano.

O `.env` nunca é escrito. Segredos não passam por uma ferramenta que versiona
ficheiros.

E `lojas/exemplo` é intocável: dois sha256 congelados e a suite inteira
dependem dela byte a byte.

Posse dos ficheiros
-------------------
A ficha guarda o sha256 de cada ficheiro tal como o gerador o escreveu. Se o
ficheiro no disco não bate nem com o novo nem com o registado, foi editado à
mão -- e aí recusa-se, porque a base de conhecimento real cresce sobretudo à
mão, e um gerador que apague um mês de trabalho por cima é pior do que não
haver gerador nenhum.

A exceção ao sha é a adoção: `--adotar` tira o ficheiro de `gerados` e
regista-o em `adotados`, uma lista explícita na ficha. Sem ela, «sha ausente
+ bytes iguais ao render» era ambíguo entre «adoção humana» e «crash antes
de gravar a proveniência» -- e só o segundo pode ser reconciliado.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from admissao import guardas, moldes
from admissao.campos import BLOQUEANTES
from admissao.ficha import Ficha
from nucleo.ficheiros import (
    _fsync_diretorio, criar_diretorio, escrever_atomico,
    sincronizar_arvore, sincronizar_ficheiro,
)

MOLDE = Path("lojas/exemplo")

# Copiados do molde sem alteração nenhuma, e nunca gerados: ou são trabalho
# humano (exemplos, casos), ou não têm conteúdo de loja nenhum (blocklist). O
# sha deles nunca entra na ficha: quem os escreve depois é uma pessoa, e o
# gerador não conhece o que não gerou.
A_COPIAR = (
    "prompt/exemplos.md",
    "casos.json",
    "blocklist.txt",
)

# Vem do molde mas é preenchido com a ficha (client_id, application_url):
# metade copiado, metade gerado. Por isso entra no mesmo registo de sha dos
# outros gerados — sem ele, um rerun depois de a ficha mudar classificava o
# ficheiro que a própria ferramenta escreveu como «editado à mão» e retinha
# os valores velhos.
DO_MOLDE_PREENCHIDO = "shopify-app/shopify.app.toml"


@dataclass
class Ficheiro:
    relativo: str
    conteudo: str
    estado: str  # novo · alterado · inalterado · editado · retido · copiado · adotado


def _sha(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _estado(destino: Path, relativo: str, conteudo: str, ficha: Ficha) -> str:
    # A adoção aplica-se ao PATH, não aos bytes: um ficheiro adotado não é
    # criado, reescrito nem reconciliado, exista ele ou não (HIGH 1 da
    # revisão 4 do M2-C). Apagado pelo humano, continua apagado.
    if relativo in ficha.adotados:
        return "adotado"
    alvo = destino / relativo
    if not alvo.is_file():
        return "novo"
    atual = alvo.read_bytes().decode("utf-8")
    if atual == conteudo:
        return "inalterado"
    registado = ficha.gerados.get(relativo)
    if registado is not None and _sha(atual) == registado:
        return "alterado"
    return "editado"


def plano(ficha: Ficha, destino: Path, producao: bool) -> list[Ficheiro]:
    """O que seria escrito, sem escrever nada.

    `producao` decide de que estado se lê: em produção só entra o que está
    `confirmado`; numa pré-visualização entra também o que está `indicado`. É
    por isso que a pré-visualização vive fora de `lojas/` -- não existe nenhum
    caminho por onde um valor por confirmar chegue a um cliente.
    """
    fonte = ficha.confirmados() if producao else ficha
    ficheiros: list[Ficheiro] = []

    base = moldes.base_de_conhecimento(fonte)
    voz = moldes.voz(fonte)
    ficheiros.append(Ficheiro("knowledge/politicas.md", base,
                              _estado(destino, "knowledge/politicas.md", base, ficha)))
    ficheiros.append(Ficheiro("prompt/voz.md", voz,
                              _estado(destino, "prompt/voz.md", voz, ficha)))

    faltam = [c for c in BLOQUEANTES if fonte.valor(c) is None]
    if faltam:
        # Sem loja.toml a pasta não é vista pelo `_todas_as_lojas()` da suite,
        # e uma admissão a meio não deixa testes vermelhos para quem fizer o
        # próximo pull. A retenção é a funcionalidade, não uma limitação.
        ficheiros.append(Ficheiro("loja.toml", "", "retido"))
    else:
        toml = moldes.loja_toml(fonte)
        ficheiros.append(Ficheiro("loja.toml", toml,
                                  _estado(destino, "loja.toml", toml, ficha)))

    for relativo in A_COPIAR:
        origem = MOLDE / relativo
        conteudo = origem.read_bytes().decode("utf-8") if origem.is_file() else ""
        alvo = destino / relativo
        estado = "copiado" if not alvo.is_file() else _estado(
            destino, relativo, conteudo, ficha)
        ficheiros.append(Ficheiro(relativo, conteudo, estado))

    origem = MOLDE / DO_MOLDE_PREENCHIDO
    conteudo = _shopify(
        origem.read_bytes().decode("utf-8") if origem.is_file() else "", fonte)
    ficheiros.append(Ficheiro(
        DO_MOLDE_PREENCHIDO, conteudo,
        _estado(destino, DO_MOLDE_PREENCHIDO, conteudo, ficha)))

    return ficheiros


def _shopify(molde: str, ficha: Ficha) -> str:
    """Preenche os dois campos vazios da app da Shopify, se forem conhecidos.

    São identificadores, não segredos: o client secret vive no .env e não passa
    por aqui. Um campo por responder fica vazio, como no molde -- nunca
    inventado.
    """
    for chave, campo in (("tec.shopify_client_id", "client_id"),
                         ("tec.shopify_app_url", "application_url")):
        valor = ficha.valor(chave)
        if valor:
            molde = molde.replace(f'{campo} = ""', f'{campo} = "{valor}"')
    return molde


def verificar(ficheiros: list[Ficheiro], destino: Path, ficha: Ficha,
              producao: bool = True) -> None:
    """As guardas, antes de qualquer escrita. Levanta `GuardaFalhou`.

    Duas famílias, e a distinção importa. As estruturais -- chavetas, fins de
    ficheiro, LF, a knowledge plana, o exemplo intocável -- correm sempre: só
    disparam com um erro nos moldes, e um molde partido não deve chegar a
    lado nenhum, nem a uma pré-visualização.

    A do prazo é outra coisa: depende da **coerência das respostas do
    cliente**, e essas são incoerentes durante a semana de recolha inteira.
    Corria também na pré-visualização, e uma contradição em texto livre
    impedia de ver a base -- exatamente no momento para que a
    pré-visualização existe. Fica só na escrita para `lojas/`; no rascunho, a
    mesma contradição aparece no relatório de lacunas, que é onde se trata.
    """
    guardas.confirmar_fora_do_exemplo(destino)

    por_nome = {f.relativo: f for f in ficheiros}
    base = por_nome["knowledge/politicas.md"].conteudo
    voz = por_nome["prompt/voz.md"].conteudo
    exemplos = por_nome["prompt/exemplos.md"].conteudo

    guardas.confirmar_chavetas(voz, "prompt/voz.md")
    guardas.confirmar_lf(base, "knowledge/politicas.md")
    guardas.confirmar_lf(voz, "prompt/voz.md")
    guardas.confirmar_fim(voz, "\n\n", "prompt/voz.md")
    guardas.confirmar_fim(exemplos, "\n", "prompt/exemplos.md")
    guardas.confirmar_knowledge_plana([destino / f.relativo for f in ficheiros])

    prazo = ficha.confirmados().valor("dev.prazo_dias")
    if producao and prazo is not None and por_nome["loja.toml"].estado != "retido":
        guardas.confirmar_prazo(base, int(prazo))

    guardas.provar_prompt(voz, exemplos, base)


def escrever(ficheiros: list[Ficheiro], destino: Path, ficha: Ficha) -> list[str]:
    """Escreve o que mudou, e devolve o que foi tocado.

    Idempotente por comparação de bytes: correr duas vezes seguidas não toca em
    ficheiro nenhum, e portanto não reescreve o prefixo em cache -- que custa
    cerca de vinte cêntimos de cada vez, sem nada o reportar.

    As escritas são atómicas (nucleo/ficheiros.py: temp pontilhado no mesmo
    diretório → fsync → rename): um crash nunca publica um ficheiro a meio,
    que no rerun seguinte seria retido como «editado à mão» por ter um sha
    desconhecido. `bytes` de ponta a ponta, nunca `write_text`: no Windows o
    `write_text` traduz o \\n para \\r\\n, e um ficheiro cujos bytes dependem
    do sistema operativo deixa de poder ser comparado com o que se acabou de
    renderizar.
    """
    tocados: list[str] = []
    for ficheiro in ficheiros:
        if ficheiro.estado in ("retido", "editado", "adotado"):
            continue
        if ficheiro.estado == "inalterado":
            # Presença com os bytes certos NÃO é prova de durabilidade: um
            # crash anterior pode ter publicado o rename sem o fsync final.
            # Antes de este estado poder ser confirmado, sincroniza-se o
            # ficheiro e o diretório (HIGH 2 da revisão 3 do M2-C).
            sincronizar_ficheiro(destino / ficheiro.relativo)
            if (ficheiro.relativo not in A_COPIAR
                    and ficheiro.relativo not in ficha.gerados
                    and ficheiro.relativo not in ficha.adotados):
                # Bytes em disco iguais aos renderizados mas sha por
                # registar: uma loja gerada antes do registo existir, ou um
                # crash depois do rename e antes do gravar da ficha. A
                # coincidência EXATA de bytes é a prova de proveniência —
                # reconciliar o sha é o que deixa a próxima evolução do
                # conteúdo ser aplicada como gerada em vez de retida para
                # sempre como «editado à mão» (HIGH 3 da revisão 2 do M2-C).
                # Um path em `adotados` NUNCA é reconciliado: o sha ausente é
                # aí uma decisão humana explícita, não um crash (HIGH 1 da
                # revisão 3 do M2-C).
                ficha.gerados[ficheiro.relativo] = _sha(ficheiro.conteudo)
            continue
        alvo = destino / ficheiro.relativo
        criar_diretorio(alvo.parent)
        escrever_atomico(alvo, ficheiro.conteudo.encode("utf-8"))
        tocados.append(ficheiro.relativo)
        if ficheiro.relativo not in A_COPIAR:
            ficha.gerados[ficheiro.relativo] = _sha(ficheiro.conteudo)

    fixtures = MOLDE / "fixtures"
    alvo_fixtures = destino / "fixtures"
    if fixtures.is_dir() and not alvo_fixtures.is_dir():
        # mkdtemp: nome exclusivo e imprevisível, criado por ESTA invocação —
        # só ele é removido em falha, nunca um path preexistente com um nome
        # parecido. A árvore inteira é sincronizada (ficheiros e diretórios)
        # antes do rename, e o pai depois: um crash de energia não pode
        # evaporar uma árvore que o ledger marcaria como feita.
        tmp = Path(tempfile.mkdtemp(prefix=".fixtures.tmp-", dir=destino))
        try:
            shutil.copytree(fixtures, tmp, dirs_exist_ok=True)
            sincronizar_arvore(tmp)
            os.replace(tmp, alvo_fixtures)
            _fsync_diretorio(destino)
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
        tocados.append("fixtures/")
    elif fixtures.is_dir():
        # A árvore já existe — possivelmente publicada por uma corrida que
        # falhou DEPOIS do rename e ANTES do fsync do pai. A presença não é
        # prova de durabilidade: re-sincroniza-se a árvore e o pai antes de o
        # passo poder confirmar-se (HIGH 2 da revisão 3 do M2-C).
        sincronizar_arvore(alvo_fixtures)
        _fsync_diretorio(destino)
    return tocados


def adotar(ficha: Ficha, relativo: str) -> bool:
    """Entrega um ficheiro aos humanos: o gerador deixa de o conhecer.

    Existe porque a base de conhecimento real cresce sobretudo à mão, depois do
    go-live. Um ficheiro adotado nunca mais é reescrito nem reportado como
    alterado -- e isso é um fim de vida normal para um ficheiro gerado, não uma
    falha.

    A adoção é um estado EXPLÍCITO e durável: o sha sai de `gerados` e o path
    entra em `adotados`, que a ficha persiste — e aplica-se ao PATH, não aos
    bytes. Um ficheiro adotado não é criado, reescrito nem reconciliado:
    editado pelo humano, continua humano; apagado pelo humano, continua
    apagado; o render evoluir não lhe toca. Sem a marca, um rerun que
    encontrasse o ficheiro byte a byte igual ao render não distinguia
    «adotado» de «crash antes do sha ser gravado» e reconciliava o sha —
    reapropriando-se do ficheiro, que a evolução seguinte do render
    sobrescrevia (HIGH 1 da revisão 3 do M2-C). A adoção só se desfaz por
    ação humana explícita (editar a ficha), nunca por inferência de bytes.
    """
    if ficha.gerados.pop(relativo, None) is None:
        return False
    if relativo not in ficha.adotados:
        ficha.adotados.append(relativo)
        ficha.adotados.sort()
    return True
