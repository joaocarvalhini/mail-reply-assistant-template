"""Dos achados validados aos candidatos: agregação, sinais e escrita.

Camada 4 (KD-4), passos 3 e 4. A extração leu cada página sozinha; este
módulo é o primeiro a olhar para **todas** as páginas da corrida juntas. Não
fala com modelo nenhum: tudo aqui é determinístico, e cada regra tem teste.

Agrupamento
-----------
A fusão é conservadora de propósito -- fundir mal apaga conhecimento:

- Achados **com `campo`** agrupam por `campo`: é a única chave de
  equivalência semântica em que o sistema pode confiar, porque a chave veio
  do catálogo canónico e não da redação da página. Dentro do campo, achados
  de tipo fechado (inteiro, moeda, sim_nao, escolha, escala) com valor
  subdividem pelo valor normalizado **e pelas condições/exceções
  normalizadas**: «30 dias apenas para roupa» e «30 dias apenas para
  sapatos» são duas regras condicionais diferentes, e fundi-las fazia um
  candidato representar uma das condições com as evidências das duas. Os de
  tipo textual e os vagos subdividem pela `chave_dedupe` exata. «Trocas em
  30 dias» e «Pode trocar até 30 dias» fundem-se se e só se mapearem o
  mesmo campo, com o mesmo valor e as mesmas condições.
- Achados **sem `campo`** agrupam só por `chave_dedupe` exata: redações
  diferentes não se fundem, porque fundir por semelhança de texto exigiria a
  semântica que esta V1 não tem.

Cada grupo dá **um** candidato, que fica com a afirmação do primeiro achado
(a ordem é a da seleção: indicadas, homepage, descobertas) e com evidências
de **todos** -- um candidato agregado preserva todas as proveniências, e o
sinal `multiplas_fontes` marca os que mais do que uma página confirmam.

Tipo do candidato
-----------------
Sempre `FACT`. A extração pediu factos sobre a operação; a classificação
fina (POLICY, PROCEDURE, ESCALATION_HINT) é um julgamento que fica para a
revisão humana, não se inventa aqui uma regra de palpite.

Ids canónicos
-------------
`registo.inserir()` é idempotente por `dedupe_key` e devolve o candidato
**realmente persistido** -- que, numa segunda corrida, pode ser uma linha já
existente, com outro id do que o pré-alocado. É esse id, e nunca o
pré-alocado, que entra em `evidencias.candidato_id`: uma evidência que
apontasse para um id descartado pelo ON CONFLICT apontava para o vazio.
O mesmo vale para `conflito_com`: só é escrito **depois** de todos os
candidatos do conjunto estarem persistidos, e aponta sempre para o id
canónico do par -- nunca para um id pré-alocado.

Escrita atómica
---------------
`gravar()` escreve o conjunto inteiro -- candidatos, marcas de conflito e
evidências -- numa **única transação**: os núcleos do registo
(`_inserir`/`_inserir_evidencia`) não comitam, e qualquer falha a meio faz
rollback de tudo. Não há meio conjunto gravado: nem candidato sem
evidência, nem `conflito_com` órfão, nem evidência a apontar para um id que
ficou por persistir. Uma falha (disco, colisão de id, outra conexão com a
base bloqueada) deixa a base exatamente como estava e a corrida `a_correr`
-- a CLI regista o consumo na mesma (as chamadas foram pagas) e a corrida
pode ser repetida.

Conflitos
---------
Conflito determinístico = dois achados do **mesmo campo**, de tipo fechado,
com **as mesmas condições e exceções** e valores normalizados diferentes:
inteiro/moeda/escala com números diferentes, sim_nao com sim contra nao,
escolha com membros diferentes. Condições diferentes nunca são conflito:
«30 dias para roupa» e «14 dias para sapatos» não se contradizem, são duas
regras. Tipo textual nunca é conflito (texto livre diferente não é prova de
contradição) e um achado vago nunca conflita (ambiguidade não contradiz
nada). O resultado são N candidatos, **nenhum vencedor**: cada um ganha o
sinal `conflito` (a força cai para moderada, por regra do domínio) e um
`conflito_com` que aponta para o seguinte do conjunto, em anel -- com três
valores, a→b, b→c, c→a, e qualquer um leva aos outros.
"""

from __future__ import annotations

import sqlite3
from typing import Iterable

from admissao import campos as catalogo
from descoberta import candidatos, extracao, registo
from descoberta.extracao import Achado

__all__ = ["cobre_campo", "agrupar", "gravar", "perguntas_em_falta"]

# O tipo de fonte de tudo o que este pipeline observa.
FONTE_TIPO = "website"

# O tópico que uma pergunta ao lojista herda da secção do campo. Inverso do
# mapa da extração; uma secção sem tópico deixa o campo vazio, que é o que a
# dedupe já sabe tratar.
_TOPICO_POR_SECCAO: dict[str, str] = {}
for _t, _ss in extracao.SECCOES_POR_TOPICO.items():
    for _s in _ss:
        _TOPICO_POR_SECCAO.setdefault(_s, _t)


def cobre_campo(achado: Achado) -> bool:
    """Se este achado **responde** ao campo que identifica -- e só então.

    Não basta `a.campo` preenchido. Um achado cujo valor obrigatório para o
    tipo do campo foi rejeitado ou limpo na validação (um inteiro ilegível,
    uma escolha fora da lista) não responde à pergunta, e não pode suprimi-la
    junto do lojista. Um achado `vaga` também não: «normalmente 5 dias» não é
    um valor, é uma indicação -- e a pergunta continua por fazer.

    Regra determinística:
    - sem `campo`, ou natureza `vaga`: não cobre;
    - tipo fechado (inteiro, moeda, sim_nao, escolha, escala): cobre só com
      `valor` não vazio -- o valor que a validação limpou não conta;
    - tipo textual (texto, texto_longo, lista, url, email): a afirmação é a
      resposta, e basta.
    """
    if not achado.campo or achado.natureza == "vaga":
        return False
    campo = catalogo.POR_CHAVE.get(achado.campo)
    if campo is None:
        # Impossível depois da validação da extração; se acontecer, a leitura
        # conservadora é «não cobre», nunca «cobre».
        return False
    if campo.tipo in catalogo.TIPOS_FECHADOS:
        return bool(achado.valor)
    return True


def _sinais(grupo: list[Achado]) -> tuple[str, ...]:
    """Os sinais do candidato, derivados da natureza e da prova literal.

    A derivação é a da decisão, em código: explícita/condicional com excerto
    verificado dá o trio forte; um excerto que não existe na página retira
    `excerto_direto` e junta `inferencia`; um achado vago é inferência desde
    logo. Os sinais são os do achado que deu a afirmação ao candidato; a
    natureza de cada observação fica na sua evidência.
    """
    primeiro = grupo[0]
    sinais: set[str] = set()
    if primeiro.natureza == "vaga":
        sinais.add("inferencia")
    else:
        sinais.update(("explicita_na_fonte", "fonte_primaria"))
        if primeiro.excerto_verificado:
            sinais.add("excerto_direto")
        else:
            sinais.add("inferencia")
    # Fontes são páginas: duas observações na mesma página não se confirmam
    # uma à outra (um pedaço que se repete por sobreposição não é uma fonte).
    if len({(a.url, a.sha256) for a in grupo}) > 1:
        sinais.add("multiplas_fontes")
    return tuple(sorted(sinais))


def _chave_sem_campo(loja: str, a: Achado) -> str:
    return candidatos.chave_dedupe(loja, "FACT", a.topico, a.afirmacao,
                                   a.condicoes, a.excecoes)


def agrupar(loja: str, achados: Iterable[Achado]) -> list[list[Achado]]:
    """Os achados em grupos: cada grupo dará exatamente um candidato.

    Determinístico e na ordem de chegada (que é a da seleção). Devolve listas
    e não um dicionário para a ordem dos grupos ser a ordem em que o
    conhecimento apareceu.
    """
    com_campo: dict[str, list[Achado]] = {}
    sem_campo: dict[str, list[Achado]] = {}
    for a in achados:
        if a.campo:
            com_campo.setdefault(a.campo, []).append(a)
        else:
            sem_campo.setdefault(_chave_sem_campo(loja, a), []).append(a)
    grupos: list[list[Achado]] = []
    for chave, do_campo in com_campo.items():
        campo = catalogo.POR_CHAVE[chave]
        if campo.tipo in catalogo.TIPOS_FECHADOS:
            # Tipo fechado: a equivalência é o valor **e as condições**.
            # Duas regras com o mesmo valor mas condições ou exceções
            # diferentes são conhecimento diferente e não se fundem. Vagos e
            # valores limpos não têm valor com que agrupar -- ficam pela
            # dedupe exata.
            por_valor: dict[tuple[str, str, str], list[Achado]] = {}
            livres: dict[str, list[Achado]] = {}
            for a in do_campo:
                if a.natureza != "vaga" and a.valor:
                    por_valor.setdefault(_condicional(a), []).append(a)
                else:
                    livres.setdefault(
                        _chave_sem_campo(loja, a), []).append(a)
            grupos.extend(por_valor.values())
            grupos.extend(livres.values())
        else:
            # Tipo textual: texto livre diferente não se funde nem
            # contradiz -- cada redação é o seu grupo.
            por_redacao: dict[str, list[Achado]] = {}
            for a in do_campo:
                por_redacao.setdefault(_chave_sem_campo(loja, a), []).append(a)
            grupos.extend(por_redacao.values())
    grupos.extend(sem_campo.values())
    return grupos


def _condicional(a: Achado) -> tuple[str, str, str]:
    """A identidade determinística de um achado de valor fechado.

    Valor, condições e exceções normalizados: é por estes componentes -- e
    não pela frase -- que dois achados são a mesma regra, se fundem, ou se
    contradizem.
    """
    return (candidatos._normalizar(a.valor),
            candidatos._normalizar(a.condicoes),
            candidatos._normalizar(a.excecoes))


def _candidato(loja: str, grupo: list[Achado]) -> candidatos.Candidato:
    a = grupo[0]
    campo = catalogo.POR_CHAVE.get(a.campo) if a.campo else None
    # O valor persistido é o dos tipos fechados: é ele que ancora a identidade
    # determinística do candidato (ver candidatos.chave_dedupe). Num campo
    # textual a resposta é a afirmação, e o valor não entra na identidade.
    valor = a.valor if (campo is not None
                        and campo.tipo in catalogo.TIPOS_FECHADOS) else ""
    return candidatos.novo(
        loja=loja, tipo="FACT", afirmacao=a.afirmacao, topico=a.topico,
        categoria=campo.seccao if campo else "",
        condicoes=a.condicoes, excecoes=a.excecoes,
        fonte_url=a.url, fonte_excerto=a.excerto, fonte_hash=a.sha256,
        fonte_tipo=FONTE_TIPO, sinais_evidencia=_sinais(grupo),
        campo_ficha=a.campo, valor=valor,
    )


def _conjuntos_de_conflito(grupos: list[list[Achado]]) -> list[list[int]]:
    """Os conjuntos de grupos que se contradizem deterministicamente.

    Mesmo campo, tipo fechado, **mesmas condições e exceções**, valores
    diferentes -- o agrupamento já garante que dois grupos com a mesma
    identidade condicional têm valores diferentes. Condições diferentes
    nunca são conflito: são duas regras, não uma contradição. Vagos e grupos
    sem valor ficam de fora: não há nada com que contradizer.
    """
    por_identidade: dict[tuple[str, str, str], list[int]] = {}
    for i, grupo in enumerate(grupos):
        primeiro = grupo[0]
        campo = catalogo.POR_CHAVE.get(primeiro.campo) if primeiro.campo else None
        if campo is None or campo.tipo not in catalogo.TIPOS_FECHADOS:
            continue
        if primeiro.natureza == "vaga" or not primeiro.valor:
            continue
        por_identidade.setdefault(
            (primeiro.campo,) + _condicional(primeiro)[1:], []).append(i)
    return [idxs for idxs in por_identidade.values() if len(idxs) > 1]


def _evidencia(a: Achado, candidato_id: str, corrida_id: str
               ) -> registo.Evidencia:
    return registo.Evidencia(
        id=registo._novo_id("ev"), candidato_id=candidato_id,
        corrida_id=corrida_id, url=a.url, titulo=a.titulo, sha256=a.sha256,
        obtido_em=a.obtido_em, excerto=a.excerto, natureza=a.natureza)


def gravar(con: sqlite3.Connection, *, loja: str, corrida_id: str,
           achados: Iterable[Achado]) -> tuple[candidatos.Candidato, ...]:
    """Agrega e escreve: um candidato por grupo, uma evidência por achado.

    Todos nascem `a_rever` -- o `inserir()` recusa qualquer outra coisa.

    A escrita do conjunto é **atómica**: candidatos, marcas de conflito e
    evidências correm numa única transação (os núcleos `_inserir` e
    `_inserir_evidencia` do registo não comitam). Qualquer falha a meio --
    disco, colisão de id, outra conexão com a base bloqueada -- faz rollback
    de tudo: nunca fica meio conjunto gravado, nem um `conflito_com` órfão,
    nem uma evidência a apontar para um id que não chegou a existir.

    Os `conflito_com` só se escrevem **depois** de todos os candidatos do
    conjunto estarem persistidos, e apontam sempre para o id canónico -- o
    da linha efetivamente persistida, que o `_inserir()` devolve. Um
    candidato que já existia nunca é reescrito: se nasceu antes do conflito
    ser visto, é a cara nova que aponta para ele.
    """
    grupos = agrupar(loja, achados)
    construidos = [_candidato(loja, g) for g in grupos]
    try:
        persistidos: list[candidatos.Candidato] = []
        criados: list[bool] = []
        for c in construidos:
            persistido, criado = registo._inserir(con, c)
            persistidos.append(persistido)
            criados.append(criado)
        # Conflitos: anel sobre os ids canónicos já persistidos, e só se
        # marca quem nasceu nesta corrida.
        for conjunto in _conjuntos_de_conflito(grupos):
            for ordem, i in enumerate(conjunto):
                if not criados[i]:
                    continue  # já existia: não se reescreve
                alvo = persistidos[conjunto[(ordem + 1) % len(conjunto)]].id
                persistidos[i] = registo._marcar_conflito(
                    con, persistidos[i].id, alvo)
        for grupo, persistido in zip(grupos, persistidos):
            for a in grupo:
                registo._inserir_evidencia(
                    con, _evidencia(a, persistido.id, corrida_id))
    except BaseException:
        con.rollback()
        raise
    con.commit()
    return tuple(persistidos)


def perguntas_em_falta(con: sqlite3.Connection, *, loja: str,
                       corrida: registo.Corrida, achados: Iterable[Achado],
                       valores_ficha: dict[str, object],
                       respondidos: Iterable[str]
                       ) -> tuple[candidatos.Candidato, ...]:
    """As lacunas da corrida viram QUESTION_FOR_MERCHANT -- ou nada.

    Passo 5. A guarda é dura e absoluta: só uma corrida `completa` (zero
    páginas falhadas) autoriza perguntas, porque uma página que não se leu
    não é uma ausência de informação -- pode ser exatamente a página que
    respondia. Sem essa prova, nenhuma pergunta nasce.

    Nenhuma pergunta passa por uma chamada ao modelo: o texto é o
    `Campo.pergunta` do catálogo -- escrito por humanos, revisto, e já usado
    no formulário. A agregação decide **se existe** lacuna; o catálogo decide
    **como se pergunta**. São duas responsabilidades e não se misturam.

    Uma lacuna só é lacuna quando o campo é necessário (obrigatório,
    apresentado, condição ativa sobre os valores utilizáveis da ficha), não
    respondido na ficha, e não coberto por um achado que **responde** ao
    campo (`cobre_campo` -- um valor limpo na validação não suprime a
    pergunta). Conhecimento em falta sem campo canónico não gera pergunta
    nenhuma: não se inventa uma pergunta livre, nem por modelo nem por
    template; a via «isto pergunta-se» para esse caso é a ação humana
    `perguntar` da revisão.
    """
    if corrida.estado != "completa":
        raise candidatos.ErroCandidato(
            f"perguntas ao lojista só com corrida completa: esta está "
            f"'{corrida.estado}'. Uma página falhada não é uma resposta que "
            "não existe.")
    cobertos = {a.campo for a in achados if cobre_campo(a)}
    vistos = set(respondidos)
    escritos: list[candidatos.Candidato] = []
    for campo in catalogo.CAMPOS:
        if not (campo.obrigatorio and campo.apresentado):
            continue
        if (campo.condicao is not None
                and not campo.condicao.ativa(valores_ficha)):
            continue
        if campo.chave in vistos or campo.chave in cobertos:
            continue
        persistido, _criado = registo.inserir(con, candidatos.novo(
            loja=loja, tipo="QUESTION_FOR_MERCHANT",
            afirmacao=f"Falta responder: {campo.pergunta}",
            topico=_TOPICO_POR_SECCAO.get(campo.seccao, ""),
            categoria=campo.seccao, campo_ficha=campo.chave,
            # Sem evidência nenhuma: a força é `fraca`, derivada, e é isso
            # que uma pergunta por lacuna é -- não há fonte, há uma ausência.
            sinais_evidencia=(),
        ))
        escritos.append(persistido)
    return tuple(escritos)
