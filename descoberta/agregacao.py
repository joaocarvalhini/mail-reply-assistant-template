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
  subdividem pelo valor normalizado; os de tipo textual e os vagos subdividem
  pela `chave_dedupe` exata. «Trocas em 30 dias» e «Pode trocar até 30 dias»
  fundem-se se e só se mapearem o mesmo campo com o mesmo valor.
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
O mesmo vale para `conflito_com`: os ids do par são resolvidos contra a base
(`por_dedupe`) **antes** de qualquer escrita, e só se pré-aloca um id para o
candidato que ainda não existe. Um candidato já persistido nunca é
reescrito -- se ele nasceu antes do conflito ser visto, o `conflito_com`
fica na cara nova, que aponta para ele.

Conflitos
---------
Conflito determinístico = dois achados do **mesmo campo**, de tipo fechado,
com valores normalizados diferentes: inteiro/moeda/escala com números
diferentes, sim_nao com sim contra nao, escolha com membros diferentes. Tipo
textual nunca é conflito (texto livre diferente não é prova de contradição)
e um achado vago nunca conflita (ambiguidade não contradiz nada). O resultado
são N candidatos, **nenhum vencedor**: cada um ganha o sinal `conflito` (a
força cai para moderada, por regra do domínio) e um `conflito_com` que
aponta para o seguinte do conjunto, em anel -- com três valores, a→b, b→c,
c→a, e qualquer um leva aos outros.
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
            # Tipo fechado: o valor é a equivalência. Vagos e valores limpos
            # não têm valor com que agrupar -- ficam pela dedupe exata.
            por_valor: dict[str, list[Achado]] = {}
            livres: dict[str, list[Achado]] = {}
            for a in do_campo:
                if a.natureza != "vaga" and a.valor:
                    por_valor.setdefault(
                        candidatos._normalizar(a.valor), []).append(a)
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


def _candidato(loja: str, grupo: list[Achado], conflito_com: str = "",
               id: str = "") -> candidatos.Candidato:
    a = grupo[0]
    campo = catalogo.POR_CHAVE.get(a.campo) if a.campo else None
    sinais = _sinais(grupo)
    if conflito_com:
        sinais = tuple(sorted(set(sinais) | {"conflito"}))
    return candidatos.novo(
        loja=loja, tipo="FACT", afirmacao=a.afirmacao, topico=a.topico,
        categoria=campo.seccao if campo else "",
        condicoes=a.condicoes, excecoes=a.excecoes,
        fonte_url=a.url, fonte_excerto=a.excerto, fonte_hash=a.sha256,
        fonte_tipo=FONTE_TIPO, sinais_evidencia=sinais,
        campo_ficha=a.campo, conflito_com=conflito_com, id=id,
    )


def _conjuntos_de_conflito(grupos: list[list[Achado]]) -> list[list[int]]:
    """Os conjuntos de grupos que se contradizem deterministicamente.

    Mesmo campo, tipo fechado, valores diferentes -- o agrupamento já garante
    que dois grupos do mesmo campo fechado com valor têm valores diferentes.
    Vagos e grupos sem valor ficam de fora: não há nada com que contradizer.
    """
    por_campo: dict[str, list[int]] = {}
    for i, grupo in enumerate(grupos):
        primeiro = grupo[0]
        campo = catalogo.POR_CHAVE.get(primeiro.campo) if primeiro.campo else None
        if campo is None or campo.tipo not in catalogo.TIPOS_FECHADOS:
            continue
        if primeiro.natureza == "vaga" or not primeiro.valor:
            continue
        por_campo.setdefault(primeiro.campo, []).append(i)
    return [idxs for idxs in por_campo.values() if len(idxs) > 1]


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

    Os ids canónicos são resolvidos **antes** de qualquer escrita: quem já
    existe na base (`por_dedupe`) empresta o seu id ao `conflito_com` do par
    e não é reescrito; quem não existe recebe um id pré-alocado que o
    `inserir()` vai mesmo persistir. O id que vai para cada evidência é
    sempre o do candidato **devolvido** pelo `inserir()` ou encontrado na
    base -- nunca um id pré-alocado que o ON CONFLICT tenha descartado.
    """
    grupos = agrupar(loja, achados)
    # Cada candidato é construído uma vez: o id pré-alocado é estável, para o
    # `conflito_com` do par poder apontar para ele antes de ele existir na
    # base -- e ser esse mesmo id que o `inserir()` persiste.
    construidos = [_candidato(loja, g) for g in grupos]
    canonicos = [
        (existente.id, existente)
        if (existente := registo.por_dedupe(con, c.dedupe_key)) else (c.id, None)
        for c in construidos
    ]
    for conjunto in _conjuntos_de_conflito(grupos):
        for ordem, i in enumerate(conjunto):
            alvo = canonicos[conjunto[(ordem + 1) % len(conjunto)]][0]
            c = construidos[i]
            if canonicos[i][1] is not None:
                continue  # já existe: não se reescreve, o par aponta para ele
            sinais = tuple(sorted(set(c.sinais_evidencia) | {"conflito"}))
            construidos[i] = _candidato(loja, grupos[i], conflito_com=alvo,
                                        id=c.id)
    escritos: list[candidatos.Candidato] = []
    for grupo, c in zip(grupos, construidos):
        persistido, _criado = registo.inserir(con, c)
        for a in grupo:
            registo.inserir_evidencia(
                con, _evidencia(a, persistido.id, corrida_id))
        escritos.append(persistido)
    return tuple(escritos)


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
