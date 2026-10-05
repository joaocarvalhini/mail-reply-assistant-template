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
Versão 4, guardada em `meta.esquema`: a 1 era a criação original, a 2
acrescenta os CHECKs de vocabulário/autoria e o registo da dona em
`meta.loja`, a 3 acrescenta as tabelas `corridas` e `evidencias` do KD-4 --
o registo de cada corrida de extração (páginas, chamadas, contadores de
tokens, estado) e a proveniência 1:N dos candidatos -- e a 4 acrescenta a
coluna `valor` dos candidatos, que ancora a dedupe do conhecimento fechado
pelos componentes determinísticos em vez da frase (ver candidatos.py). Uma
base mais velha é migrada aqui (`_MIGRACOES`: passos entre versões já
existentes, cada um tudo-ou-nada dentro de uma transação); uma mais nova do
que o código é recusada, porque lê-la às cegas podia deitar fora colunas que
alguém mais novo escreveu. Um ficheiro sem schema nenhum é tratado como base
nova; um ficheiro com uma estrutura que não é a nossa não é tocado -- podia
estar a cobrir dados de alguém.

Metering
--------
As colunas de tokens de `corridas` (`input_tokens`, `output_tokens`,
`cache_write_tokens`, `cache_read_tokens`) são o registo de **uma** corrida,
para a revisão humana ver quanto custou o que está a rever. Não são uma
segunda contabilidade: a medição canónica da utilização de IA vive na base
do assistente, é gravada pela CLI através do módulo dono dela, e nenhum
custo é calculado aqui.
"""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from descoberta.candidatos import (
    ESTADOS,
    ESTADO_INICIAL,
    Candidato,
    ErroCandidato,
    agora,
    forca_de,
    validar,
)
from nucleo.config import confirmar_nome_utilizavel, pasta_de_estado
from nucleo.uri_sqlite import uri_so_leitura

SCHEMA_VERSAO = 4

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
# acrescentar CHECKs por ALTER: a migração 1 → 2 recria a tabela a partir
# deste texto, e ter uma só fonte impede que criar e migrar divirjam.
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
    valor              TEXT NOT NULL DEFAULT '',
    criado_em          TEXT NOT NULL,
    revisto_em         TEXT NOT NULL DEFAULT '',
    revisto_por        TEXT NOT NULL DEFAULT '',
    nota_revisao       TEXT NOT NULL DEFAULT '',
    materializado_em   TEXT NOT NULL DEFAULT '',
    CHECK (estado = 'a_rever' OR (revisto_por <> '' AND revisto_em <> ''))
"""

# O corpo da tabela tal como existia nas versões 2 e 3: igual ao atual mas
# sem a coluna `valor`, que só a v4 acrescenta (por ALTER, na migração
# 3 → 4). A migração 1 → 2 recria a tabela com este texto; se recriasse já
# com `valor`, o degrau 3 → 4 falhava com coluna duplicada nas bases que
# vêm de trás. Derivar do mesmo corpo mantém uma só fonte.
_TABELA_CANDIDATOS_V3 = "\n".join(
    linha for linha in _TABELA_CANDIDATOS.split("\n")
    if not linha.strip().startswith("valor ")
)

# As tabelas do KD-4. `corridas` regista cada corrida de extração como um
# acontecimento (uma linha nova por corrida, nunca reescrita depois de
# fechada); `evidencias` guarda a proveniência 1:N dos candidatos -- o bloco
# `fonte_*` do candidato continua a guardar a primeira fonte, e as restantes
# vivem aqui.
#
# Os quatro contadores de tokens são os mesmos quatro contadores disjuntos
# do protocolo `Modelo`, com nomes explícitos: nenhum se lê como outra
# coisa, e nenhum custo é calculado a partir deles nesta base.
_TABELA_CORRIDAS = """
    id                   TEXT PRIMARY KEY,
    loja                 TEXT NOT NULL,
    iniciada_em          TEXT NOT NULL,
    terminada_em         TEXT NOT NULL DEFAULT '',
    fornecedor           TEXT NOT NULL DEFAULT '',
    modelo               TEXT NOT NULL DEFAULT '',
    esquema_versao       INTEGER NOT NULL,
    prompt_versao        INTEGER NOT NULL,
    paginas_pedidas      INTEGER NOT NULL DEFAULT 0,
    paginas_processadas  INTEGER NOT NULL DEFAULT 0,
    paginas_falhadas     INTEGER NOT NULL DEFAULT 0,
    chamadas             INTEGER NOT NULL DEFAULT 0,
    input_tokens         INTEGER NOT NULL DEFAULT 0,
    output_tokens        INTEGER NOT NULL DEFAULT 0,
    cache_write_tokens   INTEGER NOT NULL DEFAULT 0,
    cache_read_tokens    INTEGER NOT NULL DEFAULT 0,
    -- "completa" só existe com paginas_falhadas = 0. É esta coluna que
    -- autoriza (ou proíbe) gerar QUESTION_FOR_MERCHANT: uma página que
    -- falhou não é uma resposta que não existe.
    estado               TEXT NOT NULL CHECK (estado IN
        ('a_correr', 'completa', 'parcial', 'falhada'))
"""

_TABELA_EVIDENCIAS = """
    id            TEXT PRIMARY KEY,
    candidato_id  TEXT NOT NULL REFERENCES candidatos(id),
    corrida_id    TEXT NOT NULL REFERENCES corridas(id),
    url           TEXT NOT NULL,
    titulo        TEXT NOT NULL DEFAULT '',
    sha256        TEXT NOT NULL DEFAULT '',
    obtido_em     TEXT NOT NULL DEFAULT '',
    excerto       TEXT NOT NULL,
    natureza      TEXT NOT NULL DEFAULT '',
    -- A corrida entra na chave: a mesma evidência observada numa segunda
    -- corrida grava uma linha nova, e a associação à corrida nova não se
    -- perde. Sem `corrida_id` aqui, a re-observação era silenciosamente
    -- descartada e a corrida nova parecia não ter visto nada.
    UNIQUE (corrida_id, candidato_id, url, sha256, excerto)
"""

_CRIACAO = f"""
CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, valor TEXT);
CREATE TABLE IF NOT EXISTS candidatos ({_TABELA_CANDIDATOS});
CREATE INDEX IF NOT EXISTS candidatos_estado ON candidatos (estado);
CREATE TABLE IF NOT EXISTS corridas ({_TABELA_CORRIDAS});
CREATE TABLE IF NOT EXISTS evidencias ({_TABELA_EVIDENCIAS});
CREATE INDEX IF NOT EXISTS evidencias_candidato ON evidencias (candidato_id);
CREATE INDEX IF NOT EXISTS evidencias_corrida ON evidencias (corrida_id);
"""

# A ordem das colunas na leitura, fixa: SELECT * dependeria da ordem física,
# e a ordem física muda quando uma migração acrescenta uma coluna.
_COLUNAS = (
    "id", "dedupe_key", "loja", "tipo", "categoria", "topico",
    "afirmacao", "afirmacao_original", "orientacao_cliente", "condicoes",
    "excecoes", "fonte_url", "fonte_excerto", "fonte_hash", "fonte_tipo",
    "forca_evidencia", "sinais_evidencia", "estado", "conflito_com",
    "campo_ficha", "valor", "criado_em", "revisto_em", "revisto_por",
    "nota_revisao", "materializado_em",
)

_COLUNAS_CORRIDA = (
    "id", "loja", "iniciada_em", "terminada_em", "fornecedor", "modelo",
    "esquema_versao", "prompt_versao", "paginas_pedidas",
    "paginas_processadas", "paginas_falhadas", "chamadas", "input_tokens",
    "output_tokens", "cache_write_tokens", "cache_read_tokens", "estado",
)

_COLUNAS_EVIDENCIA = (
    "id", "candidato_id", "corrida_id", "url", "titulo", "sha256",
    "obtido_em", "excerto", "natureza",
)

# Os estados de uma corrida. `a_correr` é o único que se pode reescrever:
# uma corrida fechada é um acontecimento, não um estado, e não se edita.
ESTADOS_CORRIDA = ("a_correr", "completa", "parcial", "falhada")

# As tabelas que esta base pode ter, por versão: o pré-exame read-only
# recusa tudo o que saia daqui, porque uma estrutura desconhecida pode estar
# a cobrir dados de alguém.
_TABELAS = {"meta", "candidatos", "corridas", "evidencias"}

_ID_CORRIDA = re.compile(r"kd_[0-9a-f]{32}")
_ID_EVIDENCIA = re.compile(r"ev_[0-9a-f]{32}")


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


def esquema(con: sqlite3.Connection) -> int:
    """A versão do esquema desta base, para quem lê de fora.

    As ferramentas precisam dela para saber se as tabelas novas existem: uma
    base v2 aberta só para leitura não é migrada, e perguntar-lhe pelas
    `evidencias` era um erro de SQL em vez de uma resposta.
    """
    return _versao_do_esquema(con)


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
    ro = sqlite3.connect(uri_so_leitura(caminho), uri=True)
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
        if not {"meta", "candidatos"} <= tabelas <= _TABELAS:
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
    return sqlite3.connect(uri_so_leitura(caminho), uri=True)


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


def _de_linha(linha: tuple, colunas: tuple[str, ...] = _COLUNAS) -> Candidato:
    """Uma linha da base → domínio, passando pela validação de domínio.

    A base é escrita por este módulo, mas não se confia nela: uma linha
    corrompida à mão (ou por um bug) falha em claro aqui, em vez de entrar no
    domínio com um estado fora do vocabulário ou uma força que os sinais não
    dão. A migração 1 → 2 lê com as colunas da v1 (sem `valor`): o que falta
    fica com o omisso do dataclass.
    """
    dados = dict(zip(colunas, linha))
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
    v1, criar a v2 com o corpo então vigente (`_TABELA_CANDIDATOS_V3`, sem a
    coluna `valor` que só a v4 acrescenta), copiar, largar a v1,
    reconstruir o índice. O meta.esquema avança depois, na mesma transação
    (é o abrir_db que a abre e a fecha).

    Nada se reescreve: a cópia é coluna a coluna sobre as mesmas colunas, e
    ids, dedupe_keys, estados e autoria passam intactos. Mas nada se copia à
    cega: cada linha v1 passa antes pela validação de domínio e pelos
    invariantes que a v2 impõe. Uma linha que os viole aborta a migração
    inteira -- o rollback do abrir_db deixa a base v1 como estava -- em vez
    de a silenciar ou de a copiar para um schema que a recusaria a meio.
    """
    colunas = tuple(c for c in _COLUNAS if c != "valor")  # as da v1
    lista = ", ".join(colunas)
    linhas = con.execute(f"SELECT {lista} FROM candidatos").fetchall()
    for linha in linhas:
        c = _de_linha(linha, colunas)  # vocabulário, força e dedupe coerentes
        if c.estado != ESTADO_INICIAL and not (c.revisto_por and c.revisto_em):
            raise ErroEsquema(
                f"a migração 1 → 2 abortou: o candidato {c.id} está "
                f"'{c.estado}' sem autoria (revisto_por/revisto_em), o que a "
                "versão 2 não admite. A base ficou como estava."
            )
    con.execute("ALTER TABLE candidatos RENAME TO candidatos_v1")
    con.execute(f"CREATE TABLE candidatos ({_TABELA_CANDIDATOS_V3})")
    con.execute(
        f"INSERT INTO candidatos ({lista}) SELECT {lista} FROM candidatos_v1"
    )
    con.execute("DROP TABLE candidatos_v1")
    con.execute("CREATE INDEX candidatos_estado ON candidatos (estado)")


_MIGRACOES[2] = _migrar_1_para_2


def _migrar_2_para_3(con: sqlite3.Connection) -> None:
    """A versão 3 é a 2 mais as tabelas `corridas` e `evidencias` do KD-4.

    São tabelas novas e vazias: nenhum dado de candidatos é copiado,
    reescrito ou revalidado, porque nenhum dado de candidatos muda. O
    meta.esquema avança depois, na mesma transação (é o abrir_db que a abre
    e a fecha), e qualquer falha faz rollback -- a base fica byte a byte na
    versão 2 em vez de meio migrada.
    """
    con.execute(f"CREATE TABLE corridas ({_TABELA_CORRIDAS})")
    con.execute(f"CREATE TABLE evidencias ({_TABELA_EVIDENCIAS})")
    con.execute(
        "CREATE INDEX evidencias_candidato ON evidencias (candidato_id)")
    con.execute("CREATE INDEX evidencias_corrida ON evidencias (corrida_id)")


_MIGRACOES[3] = _migrar_2_para_3


def _migrar_3_para_4(con: sqlite3.Connection) -> None:
    """A versão 4 é a 3 mais a coluna `valor` dos candidatos.

    O `valor` ancora a dedupe do conhecimento fechado (campo + valor +
    condições + exceções, sem a frase -- ver candidatos.py). As linhas
    antigas ficam com `valor` vazio: a sua dedupe_key foi calculada pela
    fórmula da afirmação e continua válida, porque a fórmula estruturada só
    se aplica quando campo e valor estão ambos preenchidos. Nenhuma chave
    existente muda, e nenhum dado é reescrito -- o preço, assumido, é uma
    possível redescoberta pontual de um candidato pré-v4 cuja leitura nova
    já venha com valor: nasce um novo `a_rever` em vez de bater na linha
    antiga, e a revisão humana funde-os.

    O meta.esquema avança depois, na mesma transação (é o abrir_db que a
    abre e a fecha), e qualquer falha faz rollback.
    """
    con.execute(
        "ALTER TABLE candidatos ADD COLUMN valor TEXT NOT NULL DEFAULT ''")


_MIGRACOES[4] = _migrar_3_para_4


def _inserir(con: sqlite3.Connection, c: Candidato) -> tuple[Candidato, bool]:
    """O núcleo do inserir(), **sem commit nem rollback**.

    Existe separado para quem grava um conjunto (a agregação) o poder fazer
    numa só transação: aqui o commit não fecha nada e o rollback não desfaz
    o trabalho de terceiros. Quem chama é dono da transação.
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
        # O DO NOTHING trata da dedupe_key; o único conflito de unicidade que
        # sobra e se espera é o id. O resto é erro inesperado e sobe como tal.
        if "candidatos.id" in str(erro):
            raise ErroCandidato(
                f"o id {c.id} já existe nesta base com outro conteúdo: um id "
                "não se reutiliza, cria-se um candidato novo."
            ) from None
        raise
    if cur.rowcount:
        return c, True
    existente = por_dedupe(con, c.dedupe_key)
    if existente is None:  # não pode acontecer: o DO NOTHING diz que há conflito
        raise ErroCandidato(f"conflito de dedupe sem linha para {c.dedupe_key}.")
    return existente, False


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
    try:
        resultado = _inserir(con, c)
    except BaseException:
        con.rollback()
        raise
    con.commit()
    return resultado


def _marcar_conflito(con: sqlite3.Connection, id: str, conflito_com: str
                     ) -> Candidato:
    """Marca o conflito num candidato criado **nesta** corrida. Sem commit.

    Só se aplica a linhas novas: um candidato que já existia nunca é
    reescrito pela agregação -- se nasceu antes do conflito ser visto, é a
    cara nova que aponta para ele. O `conflito_com` recebe sempre um id
    canónico (o da linha efetivamente persistida do par), e a força é
    rederivada dos sinais com `conflito` -- nunca se grava uma força que os
    sinais não dão. A releitura final passa pela validação de domínio, que
    recusa, entre o resto, um candidato em conflito consigo próprio.
    """
    atual = obter(con, id)
    if atual is None:
        raise ErroCandidato(
            f"_marcar_conflito: o candidato {id} não existe nesta base.")
    sinais = tuple(sorted(set(atual.sinais_evidencia) | {"conflito"}))
    con.execute(
        "UPDATE candidatos SET conflito_com = ?, sinais_evidencia = ?, "
        "forca_evidencia = ? WHERE id = ?",
        (conflito_com, _sinais_para_json(sinais), forca_de(sinais), id),
    )
    atualizado = obter(con, id)
    assert atualizado is not None  # acabou de ser escrito por esta conexão
    return atualizado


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


# --------------------------------------------------------------------------
# Corridas e evidências (KD-4)
# --------------------------------------------------------------------------
#
# Uma corrida é um acontecimento: nasce `a_correr`, fecha-se uma vez com os
# contadores finais, e nunca mais se reescreve. É ela que distingue «nenhuma
# página falou disto» de «metade das páginas falhou» -- a regra dura das
# perguntas ao lojista.
#
# Uma evidência é uma observação concreta: este excerto, desta URL, deste
# conteúdo (sha256), nesta corrida, sustenta este candidato. O `candidato_id`
# é sempre o id **canónico** -- o da linha realmente persistida, que o
# `inserir()` devolve. Um id pré-alocado que o ON CONFLICT DO NOTHING
# descartou nunca pode chegar aqui: quem escreve evidências escreve-as depois
# da inserção, com o id que a inserção devolveu.


@dataclass(frozen=True)
class Corrida:
    """Os metadados e contadores de uma corrida de extração.

    Os quatro contadores de tokens são os quatro contadores disjuntos do
    protocolo `Modelo`, somados sobre as chamadas da corrida -- incluindo as
    chamadas falhadas, que também foram pagas. Nenhum custo é calculado nem
    gravado aqui: a contabilidade da utilização vive na base do assistente,
    e estas colunas existem para a revisão humana ver quanto custou o que
    está a rever.
    """

    id: str
    loja: str
    iniciada_em: str
    terminada_em: str = ""
    fornecedor: str = ""
    modelo: str = ""
    esquema_versao: int = 0
    prompt_versao: int = 0
    paginas_pedidas: int = 0
    paginas_processadas: int = 0
    paginas_falhadas: int = 0
    chamadas: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    estado: str = "a_correr"


@dataclass(frozen=True)
class Evidencia:
    """Uma observação que sustenta um candidato. Dados, e só dados."""

    id: str
    candidato_id: str
    corrida_id: str
    url: str
    titulo: str = ""
    sha256: str = ""
    obtido_em: str = ""
    excerto: str = ""
    natureza: str = ""


def _novo_id(prefixo: str) -> str:
    return f"{prefixo}_{uuid.uuid4().hex}"


def _validar_corrida(c: Corrida) -> None:
    """Recusa corridas impossíveis antes de qualquer escrita -- e na leitura,
    porque a base não é confiável só por ter sido este módulo a escrevê-la."""
    if not _ID_CORRIDA.fullmatch(c.id):
        raise ErroCandidato(
            f"id de corrida fora de forma: {c.id!r}. O formato é kd_ seguido "
            "de 32 dígitos hexadecimais (uuid4).")
    if not c.loja.strip():
        raise ErroCandidato("corrida sem loja: o isolamento é por loja.")
    if c.estado not in ESTADOS_CORRIDA:
        raise ErroCandidato(
            f"estado de corrida desconhecido: {c.estado!r}. Válidos: "
            f"{', '.join(ESTADOS_CORRIDA)}.")
    contadores = (c.paginas_pedidas, c.paginas_processadas,
                  c.paginas_falhadas, c.chamadas, c.input_tokens,
                  c.output_tokens, c.cache_write_tokens, c.cache_read_tokens)
    if any(n < 0 for n in contadores):
        raise ErroCandidato(f"corrida {c.id} com contador negativo.")
    if c.estado == "a_correr":
        return
    # Fechada, as contas têm de bater certo: cada página pedida foi
    # processada ou falhou, e o estado é o que os contadores dão.
    if not c.terminada_em:
        raise ErroCandidato(f"corrida {c.id} fechada sem terminada_em.")
    if c.paginas_processadas + c.paginas_falhadas != c.paginas_pedidas:
        raise ErroCandidato(
            f"corrida {c.id}: {c.paginas_processadas} processadas + "
            f"{c.paginas_falhadas} falhadas não somam as "
            f"{c.paginas_pedidas} pedidas.")
    if c.estado == "completa" and c.paginas_falhadas:
        raise ErroCandidato(
            f"corrida {c.id} declarada completa com {c.paginas_falhadas} "
            "páginas falhadas: completa é só com zero falhas.")
    if c.estado == "falhada" and c.paginas_processadas:
        raise ErroCandidato(
            f"corrida {c.id} declarada falhada com {c.paginas_processadas} "
            "páginas processadas: falhada é só quando nenhuma foi lida.")
    if c.estado == "parcial" and not c.paginas_falhadas:
        raise ErroCandidato(
            f"corrida {c.id} declarada parcial sem páginas falhadas.")


def _validar_evidencia(e: Evidencia) -> None:
    if not _ID_EVIDENCIA.fullmatch(e.id):
        raise ErroCandidato(
            f"id de evidência fora de forma: {e.id!r}. O formato é ev_ "
            "seguido de 32 dígitos hexadecimais (uuid4).")
    if not re.fullmatch(r"kc_[0-9a-f]{32}", e.candidato_id):
        raise ErroCandidato(
            f"evidência {e.id} aponta para um candidato_id fora de forma: "
            f"{e.candidato_id!r}.")
    if not _ID_CORRIDA.fullmatch(e.corrida_id):
        raise ErroCandidato(
            f"evidência {e.id} aponta para uma corrida_id fora de forma: "
            f"{e.corrida_id!r}.")
    if not e.url.strip():
        raise ErroCandidato(
            f"evidência {e.id} sem URL: uma observação sem origem não é "
            "proveniência.")
    if not e.excerto.strip():
        raise ErroCandidato(
            f"evidência {e.id} sem excerto: uma observação sem o trecho que "
            "a sustenta não é verificável.")


def _corrida_de_linha(linha: tuple) -> Corrida:
    c = Corrida(**dict(zip(_COLUNAS_CORRIDA, linha)))
    try:
        _validar_corrida(c)
    except ErroCandidato as erro:
        raise ErroCandidato(
            f"a corrida {c.id} está inválida na base: {erro}") from None
    return c


def _evidencia_de_linha(linha: tuple) -> Evidencia:
    e = Evidencia(**dict(zip(_COLUNAS_EVIDENCIA, linha)))
    try:
        _validar_evidencia(e)
    except ErroCandidato as erro:
        raise ErroCandidato(
            f"a evidência {e.id} está inválida na base: {erro}") from None
    return e


def abrir_corrida(con: sqlite3.Connection, *, loja: str, fornecedor: str = "",
                  modelo: str = "", esquema_versao: int, prompt_versao: int,
                  paginas_pedidas: int) -> Corrida:
    """Abre uma corrida `a_correr` e devolve-a. Uma corrida por execução:
    é um acontecimento, não um estado, e nunca se reutiliza uma antiga.

    O isolamento impõe-se aqui como no `inserir()`: uma corrida cuja loja
    não é a dona desta base é recusada.
    """
    dona = _dona(con)
    if dona and loja != dona:
        raise ErroCandidato(
            f"a corrida é da loja '{loja}' mas esta base é de '{dona}': "
            "nenhuma loja escreve na base de outra.")
    c = Corrida(id=_novo_id("kd"), loja=loja, iniciada_em=agora(),
                fornecedor=fornecedor, modelo=modelo,
                esquema_versao=esquema_versao, prompt_versao=prompt_versao,
                paginas_pedidas=paginas_pedidas)
    _validar_corrida(c)
    con.execute(
        "INSERT INTO corridas (" + ", ".join(_COLUNAS_CORRIDA) + ") VALUES ("
        + ", ".join("?" for _ in _COLUNAS_CORRIDA) + ")",
        tuple(getattr(c, col) for col in _COLUNAS_CORRIDA),
    )
    con.commit()
    return c


def fechar_corrida(con: sqlite3.Connection, id: str, *, paginas_processadas: int,
                   paginas_falhadas: int, chamadas: int, input_tokens: int,
                   output_tokens: int, cache_write_tokens: int,
                   cache_read_tokens: int) -> Corrida:
    """Fecha a corrida com os contadores finais. O estado **deriva-se**, não
    se declara:

        nenhuma falha            -> completa
        nenhuma página lida      -> falhada
        o resto                  -> parcial

    Uma corrida `completa` com falhas é uma contradição e não se grava -- é
    essa coluna que autoriza as perguntas ao lojista, e uma página falhada
    nunca é uma ausência de informação. O UPDATE é condicional
    (`AND estado = 'a_correr'`): uma corrida fechada não se refecha nem se
    reescreve.
    """
    atual = corrida(con, id)
    if atual is None:
        raise ErroCandidato(f"a corrida {id} não existe nesta base.")
    if paginas_processadas + paginas_falhadas != atual.paginas_pedidas:
        raise ErroCandidato(
            f"fecho da corrida {id}: {paginas_processadas} processadas + "
            f"{paginas_falhadas} falhadas não somam as "
            f"{atual.paginas_pedidas} pedidas. Uma página escolhida tem de "
            "acabar num dos dois lados -- nunca esquecida.")
    if paginas_falhadas == 0:
        estado = "completa"
    elif paginas_processadas == 0:
        estado = "falhada"
    else:
        estado = "parcial"
    cur = con.execute(
        "UPDATE corridas SET terminada_em = ?, paginas_processadas = ?, "
        "paginas_falhadas = ?, chamadas = ?, input_tokens = ?, "
        "output_tokens = ?, cache_write_tokens = ?, cache_read_tokens = ?, "
        "estado = ? WHERE id = ? AND estado = 'a_correr'",
        (agora(), paginas_processadas, paginas_falhadas, chamadas,
         input_tokens, output_tokens, cache_write_tokens, cache_read_tokens,
         estado, id),
    )
    if not cur.rowcount:
        con.rollback()
        raise ErroCandidato(
            f"a corrida {id} não está 'a_correr': uma corrida fechada é um "
            "acontecimento e não se reescreve.")
    con.commit()
    fechada = corrida(con, id)
    assert fechada is not None  # acabou de ser escrita por esta conexão
    return fechada


def corrida(con: sqlite3.Connection, id: str) -> Corrida | None:
    linha = con.execute(
        "SELECT " + ", ".join(_COLUNAS_CORRIDA) + " FROM corridas "
        "WHERE id = ?", (id,)).fetchone()
    if not linha:
        return None
    return _corrida_de_linha(linha)


def _inserir_evidencia(con: sqlite3.Connection, e: Evidencia
                       ) -> tuple[Evidencia, bool]:
    """O núcleo do inserir_evidencia(), **sem commit**: para a agregação
    gravar candidatos, conflitos e evidências numa só transação."""
    _validar_evidencia(e)
    cur = con.execute(
        "INSERT INTO evidencias (" + ", ".join(_COLUNAS_EVIDENCIA)
        + ") VALUES (" + ", ".join("?" for _ in _COLUNAS_EVIDENCIA) + ") "
        "ON CONFLICT DO NOTHING",
        tuple(getattr(e, col) for col in _COLUNAS_EVIDENCIA),
    )
    if cur.rowcount:
        return e, True
    linha = con.execute(
        "SELECT " + ", ".join(_COLUNAS_EVIDENCIA) + " FROM evidencias WHERE "
        "corrida_id = ? AND candidato_id = ? AND url = ? AND sha256 = ? AND "
        "excerto = ?",
        (e.corrida_id, e.candidato_id, e.url, e.sha256, e.excerto)).fetchone()
    if not linha:  # não pode acontecer: o DO NOTHING diz que há conflito
        raise ErroCandidato(f"conflito de evidência sem linha para {e.id}.")
    return _evidencia_de_linha(linha), False


def inserir_evidencia(con: sqlite3.Connection, e: Evidencia
                      ) -> tuple[Evidencia, bool]:
    """Grava a evidência. Devolve (evidencia, criada).

    Idempotente pelo UNIQUE (corrida_id, candidato_id, url, sha256,
    excerto): a mesma observação dentro da mesma corrida não se duplica; numa
    corrida nova é uma linha nova, porque a chave inclui a corrida. Em
    conflito devolve a linha que já lá está, como o `inserir()` dos
    candidatos.
    """
    try:
        resultado = _inserir_evidencia(con, e)
    except BaseException:
        con.rollback()
        raise
    con.commit()
    return resultado


def evidencias_de(con: sqlite3.Connection, candidato_id: str
                  ) -> list[Evidencia]:
    """As evidências de um candidato, em ordem determinística."""
    return [_evidencia_de_linha(l) for l in con.execute(
        "SELECT " + ", ".join(_COLUNAS_EVIDENCIA) + " FROM evidencias "
        "WHERE candidato_id = ? ORDER BY corrida_id, url, id",
        (candidato_id,))]
