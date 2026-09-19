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
"""

from __future__ import annotations

import sqlite3
from typing import Iterable

from admissao import campos as catalogo
from descoberta import candidatos, registo
from descoberta.extracao import Achado

__all__ = ["cobre_campo", "agrupar", "gravar"]

# O tipo de fonte de tudo o que este pipeline observa.
FONTE_TIPO = "website"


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


def _candidato(loja: str, grupo: list[Achado]) -> candidatos.Candidato:
    a = grupo[0]
    campo = catalogo.POR_CHAVE.get(a.campo) if a.campo else None
    return candidatos.novo(
        loja=loja, tipo="FACT", afirmacao=a.afirmacao, topico=a.topico,
        categoria=campo.seccao if campo else "",
        condicoes=a.condicoes, excecoes=a.excecoes,
        fonte_url=a.url, fonte_excerto=a.excerto, fonte_hash=a.sha256,
        fonte_tipo=FONTE_TIPO, sinais_evidencia=_sinais(grupo),
        campo_ficha=a.campo,
    )


def _evidencia(a: Achado, candidato_id: str, corrida_id: str
               ) -> registo.Evidencia:
    return registo.Evidencia(
        id=registo._novo_id("ev"), candidato_id=candidato_id,
        corrida_id=corrida_id, url=a.url, titulo=a.titulo, sha256=a.sha256,
        obtido_em=a.obtido_em, excerto=a.excerto, natureza=a.natureza)


def gravar(con: sqlite3.Connection, *, loja: str, corrida_id: str,
           achados: Iterable[Achado]) -> tuple[candidatos.Candidato, ...]:
    """Agrega e escreve: um candidato por grupo, uma evidência por achado.

    Todos nascem `a_rever` -- o `inserir()` recusa qualquer outra coisa. O id
    que vai para cada evidência é o do candidato **devolvido** pelo
    `inserir()`: numa redescoberta é o id da linha que já existia, e é com
    ele que a evidência nova fica ligada ao conhecimento que ela sustenta.
    """
    escritos: list[candidatos.Candidato] = []
    for grupo in agrupar(loja, achados):
        persistido, _criado = registo.inserir(con, _candidato(loja, grupo))
        for a in grupo:
            registo.inserir_evidencia(
                con, _evidencia(a, persistido.id, corrida_id))
        escritos.append(persistido)
    return tuple(escritos)
