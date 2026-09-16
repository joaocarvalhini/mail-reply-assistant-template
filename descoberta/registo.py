"""A base de candidatos de uma loja — `estado/<loja>/descoberta.db`.

Camada 2. SQLite da biblioteca padrão, nos moldes do nucleo/registo.py mas
pequeno e próprio: uma tabela `meta` com a versão do esquema e uma tabela
`candidatos`. Não há aqui fontes web, histórico, lacunas nem readiness --
essas tabelas pertencem a macros posteriores, e criá-las agora era antecipar
desenho que ainda não foi posto à prova.

Isolamento
----------
Uma base por loja, derivada da pasta da loja pelo `pasta_de_estado()` do
núcleo -- é ele que escreve a marca de dono (`loja.txt`) que impede duas
lojas com o mesmo nome de pasta de partilharem estado. Além disso, cada linha
grava a loja a que pertence: se um ficheiro for copiado à mão para a pasta
errada, o engano lê-se na primeira listagem em vez de ficar invisível.

A base **não nasce por omissão**: nenhum caminho do assistente, do onboarding
ou da geração a cria. Só quem usa a descoberta -- inserir um candidato ou
rever um -- abre a base para escrita. As ferramentas de leitura abrem-na em
`mode=ro` e nunca a criam.

Esquema
-------
Versão 1, guardada em `meta.esquema`. Uma base mais velha é migrada aqui
(`_MIGRACOES`, vazia na V1: a criação é a migração zero); uma mais nova do que
o código é recusada, porque lê-la às cegas podia deitar fora colunas que
alguém mais novo escreveu.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from descoberta.candidatos import Candidato, ErroCandidato, validar
from nucleo.config import pasta_de_estado

SCHEMA_VERSAO = 1

# O SQL da criação não é a migração 1: é o estado ao qual a versão 1
# corresponde. As migrações futuras são passos entre versões já existentes,
# e entram aqui como {versao_alvo: sql}.
_MIGRACOES: dict[int, str] = {}

_CRIACAO = """
CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE IF NOT EXISTS candidatos (
    id                 TEXT PRIMARY KEY,
    dedupe_key         TEXT NOT NULL UNIQUE,
    loja               TEXT NOT NULL,
    tipo               TEXT NOT NULL,
    categoria          TEXT NOT NULL DEFAULT '',
    topico             TEXT NOT NULL DEFAULT '',
    afirmacao          TEXT NOT NULL,
    afirmacao_original TEXT NOT NULL DEFAULT '',
    orientacao_cliente TEXT NOT NULL DEFAULT '',
    condicoes          TEXT NOT NULL DEFAULT '',
    excecoes           TEXT NOT NULL DEFAULT '',
    fonte_url          TEXT NOT NULL DEFAULT '',
    fonte_excerto      TEXT NOT NULL DEFAULT '',
    fonte_hash         TEXT NOT NULL DEFAULT '',
    fonte_tipo         TEXT NOT NULL DEFAULT '',
    forca_evidencia    TEXT NOT NULL DEFAULT '',
    sinais_evidencia   TEXT NOT NULL DEFAULT '[]',
    estado             TEXT NOT NULL,
    conflito_com       TEXT NOT NULL DEFAULT '',
    campo_ficha        TEXT NOT NULL DEFAULT '',
    criado_em          TEXT NOT NULL,
    revisto_em         TEXT NOT NULL DEFAULT '',
    revisto_por        TEXT NOT NULL DEFAULT '',
    nota_revisao       TEXT NOT NULL DEFAULT '',
    materializado_em   TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS candidatos_estado ON candidatos (estado);
"""

# A ordem das colunas na leitura, fixa: SELECT * dependeria da ordem física,
# e a ordem física muda quando uma migração acrescenta uma coluna.
_COLUNAS = (
    "id", "dedupe_key", "loja", "tipo", "categoria", "topico",
    "afirmacao", "afirmacao_original", "orientacao_cliente", "condicoes",
    "excecoes", "fonte_url", "fonte_excerto", "fonte_hash", "fonte_tipo",
    "forca_evidencia", "sinais_evidencia", "estado", "conflito_com",
    "campo_ficha", "criado_em", "revisto_em", "revisto_por", "nota_revisao",
    "materializado_em",
)


class ErroEsquema(RuntimeError):
    """A base é mais nova do que este código sabe ler. Não se toca nela."""


def caminho_da_loja(nome: str, criar: bool = True) -> Path:
    """A base de candidatos desta loja. A pasta e a marca de dono são as do
    núcleo; com `criar=False` não se toca no disco."""
    return pasta_de_estado(Path("lojas") / nome, criar=criar) / "descoberta.db"


def _versao_do_esquema(con: sqlite3.Connection) -> int:
    linha = con.execute(
        "SELECT valor FROM meta WHERE chave = 'esquema'"
    ).fetchone()
    return int(linha[0]) if linha else 0


def abrir_db(caminho: Path) -> sqlite3.Connection:
    """Abre para escrever: cria se não existir, migra se for mais velha.

    `estado/<loja>/` pode ainda não existir e o sqlite3.connect() não cria a
    pasta -- a mesma nota do abrir_db() do núcleo.
    """
    caminho.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(caminho)
    con.executescript(_CRIACAO)
    versao = _versao_do_esquema(con)
    if versao > SCHEMA_VERSAO:
        con.close()
        raise ErroEsquema(
            f"A base {caminho} é da versão {versao} do esquema e este código "
            f"só conhece até à {SCHEMA_VERSAO}. Atualize o código em vez de "
            "tocar na base à mão."
        )
    for alvo in range(versao + 1, SCHEMA_VERSAO + 1):
        if alvo in _MIGRACOES:
            con.executescript(_MIGRACOES[alvo])
    con.execute(
        "INSERT INTO meta (chave, valor) VALUES ('esquema', ?) "
        "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
        (str(SCHEMA_VERSAO),),
    )
    con.commit()
    return con


def abrir_db_para_leitura(caminho: Path) -> sqlite3.Connection:
    """A base como está, sem lhe tocar. Nunca cria, nunca migra, nunca escreve
    -- o mesmo contrato do abrir_db_para_leitura() do núcleo, e pela mesma
    razão: uma ferramenta de observação não pode alterar o que observa."""
    if not caminho.is_file():
        raise ErroCandidato(f"Não há base de candidatos em {caminho}.")
    return sqlite3.connect(f"file:{caminho.as_posix()}?mode=ro", uri=True)


def _sinais_para_json(sinais: tuple[str, ...]) -> str:
    """Serialização determinística: ordenados, sem espaços, sempre os mesmos
    bytes para o mesmo conjunto."""
    return json.dumps(sorted(sinais), ensure_ascii=False)


def _sinais_de_json(texto: str, id: str) -> tuple[str, ...]:
    """Nunca confiar em JSON vindo da base sem o validar: uma linha escrita à
    mão, ou por um bug, não pode entrar no domínio como se fosse válida."""
    try:
        dados = json.loads(texto)
    except json.JSONDecodeError:
        raise ErroCandidato(f"sinais_evidencia ilegíveis no candidato {id}.") from None
    if not isinstance(dados, list) or not all(isinstance(s, str) for s in dados):
        raise ErroCandidato(f"sinais_evidencia inválidos no candidato {id}.")
    return tuple(dados)


def _de_linha(linha: tuple) -> Candidato:
    dados = dict(zip(_COLUNAS, linha))
    dados["sinais_evidencia"] = _sinais_de_json(dados["sinais_evidencia"],
                                                dados["id"])
    return Candidato(**dados)


def inserir(con: sqlite3.Connection, c: Candidato) -> tuple[Candidato, bool]:
    """Grava o candidato. Devolve (candidato, criado).

    A dedupe_key é UNIQUE: reinserir o mesmo conhecimento na mesma loja não
    cria outra linha nem altera a que lá está -- devolve-a. É essa a semântica
    do DO NOTHING: o que já foi revisto (aprovado, editado, rejeitado) não é
    reescrito por uma redescoberta do mesmo trecho.
    """
    validar(c)
    cur = con.execute(
        "INSERT INTO candidatos (" + ", ".join(_COLUNAS) + ") VALUES ("
        + ", ".join("?" for _ in _COLUNAS) + ") "
        "ON CONFLICT(dedupe_key) DO NOTHING",
        tuple(getattr(c, col) if col != "sinais_evidencia"
              else _sinais_para_json(c.sinais_evidencia) for col in _COLUNAS),
    )
    con.commit()
    if cur.rowcount:
        return c, True
    existente = por_dedupe(con, c.dedupe_key)
    if existente is None:  # não pode acontecer: o DO NOTHING diz que há conflito
        raise ErroCandidato(f"conflito de dedupe sem linha para {c.dedupe_key}.")
    return existente, False


def obter(con: sqlite3.Connection, id: str) -> Candidato | None:
    linha = con.execute(
        "SELECT " + ", ".join(_COLUNAS) + " FROM candidatos WHERE id = ?", (id,)
    ).fetchone()
    return _de_linha(linha) if linha else None


def por_dedupe(con: sqlite3.Connection, dedupe_key: str) -> Candidato | None:
    linha = con.execute(
        "SELECT " + ", ".join(_COLUNAS) + " FROM candidatos WHERE dedupe_key = ?",
        (dedupe_key,),
    ).fetchone()
    return _de_linha(linha) if linha else None


def listar(con: sqlite3.Connection, estado: str = "") -> list[Candidato]:
    """Todos, ou só os de um estado. Ordem determinística: criação, depois id
    -- duas leituras da mesma base dão a mesma lista."""
    sql = "SELECT " + ", ".join(_COLUNAS) + " FROM candidatos"
    valores: tuple = ()
    if estado:
        sql += " WHERE estado = ?"
        valores = (estado,)
    sql += " ORDER BY criado_em, id"
    return [_de_linha(linha) for linha in con.execute(sql, valores)]


def gravar_decisao(con: sqlite3.Connection, id: str, estado: str, por: str,
                   em: str, nota: str) -> None:
    """O UPDATE de uma decisão humana. O SQL mora aqui; as regras de quando é
    legítimo moram em revisao.py -- é a divisão do nucleo/registo.py, onde as
    consultas vivem no módulo de armazenamento e as decisões nas ferramentas."""
    con.execute(
        "UPDATE candidatos SET estado = ?, revisto_por = ?, revisto_em = ?, "
        "nota_revisao = ? WHERE id = ?",
        (estado, por, em, nota, id),
    )
    con.commit()


def gravar_edicao(con: sqlite3.Connection, id: str, afirmacao: str, por: str,
                  em: str, nota: str) -> None:
    """Editar é decidir: a afirmação revista, o estado `editado` e a autoria,
    numa escrita só. A afirmacao_original não se toca -- é o texto que a fonte
    produziu, e a V1 guarda original + atual e mais nada."""
    con.execute(
        "UPDATE candidatos SET afirmacao = ?, estado = 'editado', "
        "revisto_por = ?, revisto_em = ?, nota_revisao = ? WHERE id = ?",
        (afirmacao, por, em, nota, id),
    )
    con.commit()
