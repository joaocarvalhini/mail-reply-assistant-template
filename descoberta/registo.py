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
lojas com o mesmo nome de pasta de partilharem estado. Além disso, a base
regista em `meta.loja` a loja a que pertence, e cada linha grava a loja a que
pertence. O limite impõe-se nos dois sentidos: `inserir()` recusa um
candidato cuja loja não é a dona da base, e a leitura recusa uma linha que
diga ser de outra loja -- se um ficheiro for copiado à mão para a pasta
errada, ou uma linha for escrita à mão na base errada, o engano falha em
claro na primeira abertura ou listagem em vez de ficar invisível.

A base **não nasce por omissão**: nenhum caminho do assistente, do onboarding
ou da geração a cria. Só quem usa a descoberta -- inserir um candidato ou
rever um -- abre a base para escrita. As ferramentas de leitura abrem-na em
`mode=ro` e nunca a criam.

Esquema
-------
Versão 2, guardada em `meta.esquema`: a 1 era a criação original, a 2
acrescenta os CHECKs de vocabulário/autoria e o registo da dona em
`meta.loja`. Uma base mais velha é migrada aqui (`_MIGRACOES`: passos entre
versões já existentes, cada um tudo-ou-nada dentro de uma transação); uma
mais nova do que o código é recusada, porque lê-la às cegas podia deitar
fora colunas que alguém mais novo escreveu. Um ficheiro sem schema nenhum é
tratado como base nova; um ficheiro com uma estrutura que não é a nossa não
é tocado -- podia estar a cobrir dados de alguém.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from pathlib import Path

from descoberta.candidatos import (
    ESTADOS,
    ESTADO_INICIAL,
    Candidato,
    ErroCandidato,
    validar,
)
from nucleo.config import confirmar_nome_utilizavel, pasta_de_estado

SCHEMA_VERSAO = 2

# As migrações são passos entre versões já existentes, {versao_alvo: função}.
# Cada função corre dentro da transação aberta pelo abrir_db: ou a base chega
# inteira à versão alvo, ou o rollback a deixa byte a byte como estava. O SQL
# da criação não é uma migração: é o estado ao qual a versão atual corresponde.
_MIGRACOES: dict[int, Callable[[sqlite3.Connection], None]] = {}

# As duas CHECK são a regra «nenhuma decisão humana sem autoria» ao nível do
# SQLite: o Python valida antes (mensagens de domínio), mas uma escrita à mão
# ou um bug não podem gravar um estado fora do vocabulário, nem um estado
# revisto sem quem e sem quando. As listas repetem as de candidatos.py de
# propósito -- o vocabulário muda por decisão, não por acidente, e o diff de
# uma mudança tem de tocar nos dois sítios.
#
# O corpo da tabela vive separado do CREATE porque o SQLite não deixa
# acrescentar CHECKs por ALTER: a migração 1 → 2 recria a tabela com este
# mesmo texto, e ter uma só fonte impede que criar e migrar divirjam.
_TABELA_CANDIDATOS = """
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
    estado             TEXT NOT NULL CHECK (estado IN
        ('a_rever', 'aprovado', 'editado', 'rejeitado', 'perguntar')),
    conflito_com       TEXT NOT NULL DEFAULT '',
    campo_ficha        TEXT NOT NULL DEFAULT '',
    criado_em          TEXT NOT NULL,
    revisto_em         TEXT NOT NULL DEFAULT '',
    revisto_por        TEXT NOT NULL DEFAULT '',
    nota_revisao       TEXT NOT NULL DEFAULT '',
    materializado_em   TEXT NOT NULL DEFAULT '',
    CHECK (estado = 'a_rever' OR (revisto_por <> '' AND revisto_em <> ''))
"""

_CRIACAO = f"""
CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE IF NOT EXISTS candidatos ({_TABELA_CANDIDATOS});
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
    """A base não é abrível por este código: mais nova do que ele sabe ler,
    estrutura que não é a desta base, ou ficheiro que nem SQLite é. Não se
    toca nela -- a alternativa era criar por cima de dados de alguém."""


def caminho_da_loja(nome: str, criar: bool = True) -> Path:
    """A base de candidatos desta loja. A pasta e a marca de dono são as do
    núcleo; com `criar=False` não se toca no disco.

    O nome passa pelo mínimo do núcleo antes de compor qualquer caminho:
    `..` e afins apontavam para fora da pasta de estado."""
    confirmar_nome_utilizavel(nome)
    return pasta_de_estado(Path("lojas") / nome, criar=criar) / "descoberta.db"


def _versao_do_esquema(con: sqlite3.Connection) -> int:
    linha = con.execute(
        "SELECT valor FROM meta WHERE chave = 'esquema'"
    ).fetchone()
    return int(linha[0]) if linha else 0


def _valor_meta(con: sqlite3.Connection, chave: str) -> str:
    linha = con.execute(
        "SELECT valor FROM meta WHERE chave = ?", (chave,)
    ).fetchone()
    return linha[0] if linha else ""


def _inspecionar_existente(caminho: Path) -> tuple[int, str]:
    """Versão do esquema e loja dona de uma base que já existe, **sem lhe
    tocar**: leitura em `mode=ro` antes de qualquer CREATE.

    É o que garante que uma base mais nova do que o código -- ou uma base
    copiada para a pasta de outra loja -- sai da tentativa de abertura byte a
    byte igual ao que estava, em vez de ser alterada pelo código antigo antes
    de ser recusada.

    Três saídas, pela estrutura e não pelo tamanho do ficheiro:

    - sem tabelas nenhumas (ficheiro de 0 bytes, ou um SQLite válido sem
      schema) → ``(0, "")``: é uma base vazia, trata-se como nova e cria-se
      o schema atual -- nunca se exige uma «migração 0 → 1» que não existe;
    - exatamente o nosso schema (meta + candidatos) → a versão registada e a
      dona, e o abrir_db decide (migra, aceita ou recusa);
    - outra coisa qualquer -- tabelas que não são as nossas, meta sem versão
      de esquema, um ficheiro que nem SQLite é → ErroEsquema: tratar isso
      como base nova era criar por cima de dados que podem ser de alguém.
    """
    ro = sqlite3.connect(f"file:{caminho.as_posix()}?mode=ro", uri=True)
    try:
        try:
            tabelas = {l[0] for l in ro.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'")}
        except sqlite3.DatabaseError:
            raise ErroEsquema(
                f"A base {caminho} não é um SQLite legível. Não se cria por "
                "cima de um ficheiro que pode ter dados: se for mesmo para "
                "recomeçar, afaste-o à mão."
            ) from None
        if not tabelas:
            return 0, ""
        if tabelas != {"meta", "candidatos"}:
            raise ErroEsquema(
                f"A base {caminho} tem uma estrutura que este código não "
                f"conhece ({', '.join(sorted(tabelas))}). Não a trata como "
                "nova: podia estar a cobrir dados."
            )
        versao = _versao_do_esquema(ro)
        if versao < 1:
            raise ErroEsquema(
                f"A base {caminho} tem meta mas não regista a versão do "
                "esquema: estrutura desconhecida, não se toca nela."
            )
        return versao, _valor_meta(ro, "loja")
    finally:
        ro.close()


def _gravar_meta(con: sqlite3.Connection, dona: str) -> None:
    """Versão do esquema e loja dona, na meta. Na migração corre dentro da
    transação do rebuild: o meta.esquema só avança quando o schema novo está
    completo, e é o commit daqui que fecha a transação."""
    con.execute(
        "INSERT INTO meta (chave, valor) VALUES ('esquema', ?) "
        "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
        (str(SCHEMA_VERSAO),),
    )
    con.execute(
        "INSERT INTO meta (chave, valor) VALUES ('loja', ?) "
        "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
        (dona,),
    )
    con.commit()


def abrir_db(caminho: Path) -> sqlite3.Connection:
    """Abre para escrever: cria se não existir ou estiver vazia, migra se for
    mais velha.

    `estado/<loja>/` pode ainda não existir e o sqlite3.connect() não cria a
    pasta -- a mesma nota do abrir_db() do núcleo.

    Numa base que já existe, nada se escreve antes de saber o que ela é:
    primeiro o pré-exame read-only (versão, dona, degraus de migração), só
    depois a criação/migração. A dona é o nome da pasta de estado --
    `estado/<loja>/descoberta.db` -- e fica registada em `meta.loja`.

    A migração é tudo-ou-nada: os degraus e a atualização da meta correm numa
    só transação, e qualquer falha faz rollback -- a base fica byte a byte
    como estava, na versão em que estava, em vez de meio migrada.
    """
    dona = caminho.parent.name
    caminho.parent.mkdir(parents=True, exist_ok=True)
    versao = 0
    registada = ""
    if caminho.is_file():
        versao, registada = _inspecionar_existente(caminho)
    # versao 0 = ficheiro inexistente ou sem schema utilizável: cria-se como
    # base nova, sem passar pelo mecanismo de migrações.
    if versao:
        if versao > SCHEMA_VERSAO:
            raise ErroEsquema(
                f"A base {caminho} é da versão {versao} do esquema e este "
                f"código só conhece até à {SCHEMA_VERSAO}. Atualize o código "
                "em vez de tocar na base à mão."
            )
        if registada and registada != dona:
            raise ErroCandidato(
                f"A base {caminho} pertence à loja '{registada}' mas está na "
                f"pasta de '{dona}'. Uma base copiada à mão não se abre como "
                "se fosse daqui: reponha-a na pasta certa."
            )
        em_falta = [alvo for alvo in range(versao + 1, SCHEMA_VERSAO + 1)
                    if alvo not in _MIGRACOES]
        if em_falta:
            raise ErroEsquema(
                f"Falta a migração da versão {versao} para a {em_falta[0]} em "
                f"_MIGRACOES: a base {caminho} não pode saltar degraus nem "
                "fingir que já está na versão final. Nada foi escrito."
            )
    con = sqlite3.connect(caminho)
    if versao and versao < SCHEMA_VERSAO:
        try:
            con.execute("BEGIN")
            for alvo in range(versao + 1, SCHEMA_VERSAO + 1):
                _MIGRACOES[alvo](con)  # presença garantida acima
            _gravar_meta(con, dona)
        except BaseException:
            con.rollback()
            con.close()
            raise
    else:
        con.executescript(_CRIACAO)
        _gravar_meta(con, dona)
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


def _dona(con: sqlite3.Connection) -> str:
    """A loja dona desta base, registada em `meta.loja` pelo abrir_db.

    Vazia só numa base aberta para leitura criada antes de este registo
    existir -- e aí a verificação de isolamento não tem com que comparar.
    """
    return _valor_meta(con, "loja")


def _de_linha(linha: tuple) -> Candidato:
    """Uma linha da base → domínio, passando pela validação de domínio.

    A base é escrita por este módulo, mas não se confia nela: uma linha
    corrompida à mão (ou por um bug) falha em claro aqui, em vez de entrar no
    domínio com um estado fora do vocabulário ou uma força que os sinais não
    dão.
    """
    dados = dict(zip(_COLUNAS, linha))
    dados["sinais_evidencia"] = _sinais_de_json(dados["sinais_evidencia"],
                                                dados["id"])
    c = Candidato(**dados)
    try:
        validar(c)
    except ErroCandidato as erro:
        raise ErroCandidato(
            f"o candidato {c.id} está inválido na base: {erro}"
        ) from None
    return c


def _confirmar_dona(con: sqlite3.Connection, c: Candidato) -> None:
    """Uma linha que diz ser de outra loja é corrupção ou cópia manual: falha
    em claro, não se devolve como se estivesse tudo bem."""
    dona = _dona(con)
    if dona and c.loja != dona:
        raise ErroCandidato(
            f"o candidato {c.id} diz ser da loja '{c.loja}' mas esta base é "
            f"de '{dona}': a base foi copiada ou escrita à mão. Não se lê "
            "como se estivesse tudo bem."
        )


def _migrar_1_para_2(con: sqlite3.Connection) -> None:
    """A versão 2 é a 1 mais os dois CHECKs (vocabulário de estados; estado
    revisto exige autoria) e a dona em meta.loja. O SQLite não deixa
    acrescentar CHECKs por ALTER, por isso a tabela é recriada: renomear a
    v1, criar a v2 com o mesmo texto da criação, copiar, largar a v1,
    reconstruir o índice. O meta.esquema avança depois, na mesma transação
    (é o abrir_db que a abre e a fecha).

    Nada se reescreve: a cópia é coluna a coluna sobre as mesmas colunas, e
    ids, dedupe_keys, estados e autoria passam intactos. Mas nada se copia à
    cega: cada linha v1 passa antes pela validação de domínio e pelos
    invariantes que a v2 impõe. Uma linha que os viole aborta a migração
    inteira -- o rollback do abrir_db deixa a base v1 como estava -- em vez
    de a silenciar ou de a copiar para um schema que a recusaria a meio.
    """
    colunas = ", ".join(_COLUNAS)
    linhas = con.execute(f"SELECT {colunas} FROM candidatos").fetchall()
    for linha in linhas:
        c = _de_linha(linha)  # vocabulário, força e dedupe coerentes
        if c.estado != ESTADO_INICIAL and not (c.revisto_por and c.revisto_em):
            raise ErroEsquema(
                f"a migração 1 → 2 abortou: o candidato {c.id} está "
                f"'{c.estado}' sem autoria (revisto_por/revisto_em), o que a "
                "versão 2 não admite. A base ficou como estava."
            )
    con.execute("ALTER TABLE candidatos RENAME TO candidatos_v1")
    con.execute(f"CREATE TABLE candidatos ({_TABELA_CANDIDATOS})")
    con.execute(
        f"INSERT INTO candidatos ({colunas}) SELECT {colunas} FROM candidatos_v1"
    )
    con.execute("DROP TABLE candidatos_v1")
    con.execute("CREATE INDEX candidatos_estado ON candidatos (estado)")


_MIGRACOES[2] = _migrar_1_para_2


def inserir(con: sqlite3.Connection, c: Candidato) -> tuple[Candidato, bool]:
    """Grava o candidato. Devolve (candidato, criado).

    A dedupe_key é UNIQUE: reinserir o mesmo conhecimento na mesma loja não
    cria outra linha nem altera a que lá está -- devolve-a. É essa a semântica
    do DO NOTHING: o que já foi revisto (aprovado, editado, rejeitado) não é
    reescrito por uma redescoberta do mesmo trecho.

    O isolamento por loja impõe-se aqui e não na CLI: um candidato cuja loja
    não é a dona desta base é recusado, venha ele de onde vier.

    E inserir é só para candidatos **novos**: `a_rever`, sem autoria, sem
    revisão e sem edição pré-aplicadas. Um candidato já decidido não entra
    por aqui -- nasce `a_rever` e é decidido pelo fluxo de revisão. A regra
    vive neste limite e não no validar() de propósito: a leitura tem de
    continuar a reconstruir da base linhas já revistas.
    """
    validar(c)
    if (c.estado != ESTADO_INICIAL or c.revisto_por or c.revisto_em
            or c.nota_revisao or c.materializado_em
            or c.afirmacao_original not in ("", c.afirmacao)):
        raise ErroCandidato(
            f"inserir() é só para candidatos novos ('{ESTADO_INICIAL}', sem "
            "autoria nem revisão pré-preenchidas). Um candidato revisto não "
            "se insere já decidido: nasce a_rever e passa pelo fluxo de "
            "revisão."
        )
    dona = _dona(con)
    if dona and c.loja != dona:
        raise ErroCandidato(
            f"o candidato é da loja '{c.loja}' mas esta base é de '{dona}': "
            "nenhuma loja escreve na base de outra."
        )
    try:
        cur = con.execute(
            "INSERT INTO candidatos (" + ", ".join(_COLUNAS) + ") VALUES ("
            + ", ".join("?" for _ in _COLUNAS) + ") "
            "ON CONFLICT(dedupe_key) DO NOTHING",
            tuple(getattr(c, col) if col != "sinais_evidencia"
                  else _sinais_para_json(c.sinais_evidencia) for col in _COLUNAS),
        )
    except sqlite3.IntegrityError as erro:
        con.rollback()
        # O DO NOTHING trata da dedupe_key; o único conflito de unicidade que
        # sobra e se espera é o id. O resto é erro inesperado e sobe como tal.
        if "candidatos.id" in str(erro):
            raise ErroCandidato(
                f"o id {c.id} já existe nesta base com outro conteúdo: um id "
                "não se reutiliza, cria-se um candidato novo."
            ) from None
        raise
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
    if not linha:
        return None
    c = _de_linha(linha)
    _confirmar_dona(con, c)
    return c


def por_dedupe(con: sqlite3.Connection, dedupe_key: str) -> Candidato | None:
    linha = con.execute(
        "SELECT " + ", ".join(_COLUNAS) + " FROM candidatos WHERE dedupe_key = ?",
        (dedupe_key,),
    ).fetchone()
    if not linha:
        return None
    c = _de_linha(linha)
    _confirmar_dona(con, c)
    return c


def listar(con: sqlite3.Connection, estado: str = "") -> list[Candidato]:
    """Todos, ou só os de um estado. Ordem determinística: criação, depois id
    -- duas leituras da mesma base dão a mesma lista."""
    sql = "SELECT " + ", ".join(_COLUNAS) + " FROM candidatos"
    valores: tuple = ()
    if estado:
        sql += " WHERE estado = ?"
        valores = (estado,)
    sql += " ORDER BY criado_em, id"
    candidatos = [_de_linha(linha) for linha in con.execute(sql, valores)]
    for c in candidatos:
        _confirmar_dona(con, c)
    return candidatos


def gravar_decisao(con: sqlite3.Connection, id: str, estado: str, por: str,
                   em: str, nota: str) -> None:
    """O UPDATE de uma decisão humana. O SQL mora aqui; as regras de quando é
    legítimo moram em revisao.py -- é a divisão do nucleo/registo.py, onde as
    consultas vivem no módulo de armazenamento e as decisões nas ferramentas.

    Mas a persistência não confia em quem a chama: «nenhuma decisão sem
    autoria» e «uma decisão tomada não se reescreve» valem aqui também. O
    UPDATE é condicional (`AND estado = 'a_rever'`): duas conexões que leram
    `a_rever` em simultâneo não se sobrescrevem -- a segunda encontra zero
    linhas e falha, em vez de apagar a autoria da primeira.
    """
    if estado not in ESTADOS or estado == ESTADO_INICIAL:
        raise ErroCandidato(
            f"estado de decisão desconhecido: {estado!r}. Uma decisão grava "
            f"um destes: {', '.join(e for e in ESTADOS if e != ESTADO_INICIAL)}."
        )
    if not por.strip():
        raise ErroCandidato("decisão sem autoria: nenhuma decisão humana se "
                            "grava sem dizer quem a tomou.")
    if not em.strip():
        raise ErroCandidato("decisão sem data: nenhuma decisão humana se "
                            "grava sem dizer quando foi tomada.")
    cur = con.execute(
        "UPDATE candidatos SET estado = ?, revisto_por = ?, revisto_em = ?, "
        "nota_revisao = ? WHERE id = ? AND estado = 'a_rever'",
        (estado, por, em, nota, id),
    )
    if not cur.rowcount:
        con.rollback()
        raise ErroCandidato(
            f"o candidato {id} não está 'a_rever' (não existe, ou foi revisto "
            "entretanto por outra conexão): uma decisão tomada não se "
            "reescreve."
        )
    con.commit()


def gravar_edicao(con: sqlite3.Connection, id: str, afirmacao: str, por: str,
                  em: str, nota: str) -> None:
    """Editar é decidir: a afirmação revista, o estado `editado` e a autoria,
    numa escrita só. A afirmacao_original não se toca -- é o texto que a fonte
    produziu, e a V1 guarda original + atual e mais nada.

    As mesmas garantias do gravar_decisao: autoria obrigatória, e UPDATE
    condicional para duas edições concorrentes não se sobrescreverem.
    """
    if not por.strip():
        raise ErroCandidato("edição sem autoria: nenhuma decisão humana se "
                            "grava sem dizer quem a tomou.")
    if not em.strip():
        raise ErroCandidato("edição sem data: nenhuma decisão humana se "
                            "grava sem dizer quando foi tomada.")
    cur = con.execute(
        "UPDATE candidatos SET afirmacao = ?, estado = 'editado', "
        "revisto_por = ?, revisto_em = ?, nota_revisao = ? "
        "WHERE id = ? AND estado = 'a_rever'",
        (afirmacao, por, em, nota, id),
    )
    if not cur.rowcount:
        con.rollback()
        raise ErroCandidato(
            f"o candidato {id} não está 'a_rever' (não existe, ou foi revisto "
            "entretanto por outra conexão): uma decisão tomada não se "
            "reescreve."
        )
    con.commit()
