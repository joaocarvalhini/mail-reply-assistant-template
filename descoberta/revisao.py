"""A revisão humana dos candidatos.

Camada 2. As quatro decisões possíveis -- aprovar, editar, rejeitar,
perguntar -- e as regras que as rodeiam. O SQL fica em registo.py; aqui fica
o que uma decisão **exige**:

- autoria, sempre: `por` e `em`. Uma decisão sem quem a tomou não é revisão,
  é escrita anónima, e este sistema não a grava;
- um candidato que exista e esteja `a_rever`: na V1 não há transições entre
  estados revistos (mudar de opinião sobre um rejeitado é rejeitar a rejeição
  noutro canal, não reescrever a base em silêncio);
- um candidato de cada vez. **Não há aprovação em massa** -- é decisão
  congelada da V1, e por isso não existe aqui nenhuma função que receba uma
  lista, um filtro ou um "todos".

Nada do que aqui se decide escreve na KB ativa: `aprovado` é a licença para
uma macro futura propor a materialização, não a materialização.
"""

from __future__ import annotations

import sqlite3

from descoberta import registo
from descoberta.candidatos import (
    LIMITE_AFIRMACAO,
    Candidato,
    ErroCandidato,
    agora,
)

# A que estado cada ação leva. `editar` não está aqui porque mexe também na
# afirmação -- tem escrita própria (registo.gravar_edicao).
_DECISOES = {"aprovar": "aprovado", "rejeitar": "rejeitado", "perguntar": "perguntar"}

ACOES = tuple(_DECISOES) + ("editar",)


def _alvo(con: sqlite3.Connection, id: str, por: str, acao: str) -> Candidato:
    """As três exigências comuns a qualquer decisão: quem, sobre quê, e em que
    estado é que isso é legítimo."""
    if not por.strip():
        raise ErroCandidato(
            f"{acao} sem dizer quem revê não é revisão. Falta o --por."
        )
    c = registo.obter(con, id)
    if c is None:
        raise ErroCandidato(f"o candidato {id} não existe nesta loja.")
    if c.estado != "a_rever":
        raise ErroCandidato(
            f"o candidato {id} está '{c.estado}': só se revê o que está "
            "'a_rever'. Na V1 uma decisão tomada não se reescreve."
        )
    return c


def _decidir(con: sqlite3.Connection, id: str, acao: str, *, por: str,
             nota: str) -> Candidato:
    _alvo(con, id, por, acao)
    registo.gravar_decisao(con, id, _DECISOES[acao], por.strip(), agora(), nota)
    c = registo.obter(con, id)
    if c is None:  # não pode acontecer: _alvo acabou de o ler
        raise ErroCandidato(f"o candidato {id} desapareceu durante a revisão.")
    return c


def aprovar(con: sqlite3.Connection, id: str, *, por: str,
            nota: str = "") -> Candidato:
    """«Revi e respondo por isto.» Não muda o texto -- como o --confirmar da
    ficha, aprovar não inventa nem corrige conteúdo."""
    return _decidir(con, id, "aprovar", por=por, nota=nota)


def rejeitar(con: sqlite3.Connection, id: str, *, por: str,
             nota: str = "") -> Candidato:
    """«Isto não entra.» O candidato fica gravado -- rejeitado é informação:
    diz à descoberta seguinte que este trecho já foi visto e recusado."""
    return _decidir(con, id, "rejeitar", por=por, nota=nota)


def perguntar(con: sqlite3.Connection, id: str, *, por: str,
              nota: str = "") -> Candidato:
    """«Isto pergunta-se ao lojista.» O destino das afirmações ambíguas,
    contraditórias ou inferidas: não se assumem, perguntam-se."""
    return _decidir(con, id, "perguntar", por=por, nota=nota)


def editar(con: sqlite3.Connection, id: str, *, texto: str, por: str,
           nota: str = "") -> Candidato:
    """Editar + aprovar num gesto só: a afirmação revista, o estado `editado`,
    a autoria. O id não muda e a afirmacao_original fica com o texto inicial
    -- é a ela que a materialização futura pode comparar para medir quanto a
    revisão humana altera."""
    c = _alvo(con, id, por, "editar")
    if not texto.strip():
        raise ErroCandidato("editar sem texto novo não é edição. Falta o --texto.")
    if len(texto) > LIMITE_AFIRMACAO:
        raise ErroCandidato(
            f"texto com {len(texto)} caracteres (limite {LIMITE_AFIRMACAO})."
        )
    if texto == c.afirmacao:
        raise ErroCandidato(
            "o texto é igual ao que lá está: isso é aprovar, não editar."
        )
    registo.gravar_edicao(con, id, texto, por.strip(), agora(), nota)
    revisto = registo.obter(con, id)
    if revisto is None:
        raise ErroCandidato(f"o candidato {id} desapareceu durante a revisão.")
    return revisto
