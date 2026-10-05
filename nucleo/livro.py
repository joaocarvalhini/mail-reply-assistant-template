"""O ledger local canónico de provisioning — `estado/.host/provisionador.db`.

Camada 2. SQLite da biblioteca padrão, no padrão do descoberta/registo.py
(SCHEMA_VERSAO em `meta`, migrações tudo-ou-nada, pré-exame read-only antes
de tocar numa base existente).

Para quê um ledger, e porquê aqui
---------------------------------
O provisionador é um processo oneshot invocado por timer: pode morrer a
qualquer momento — kill, SIGTERM, falta de disco, `TimeoutStartSec` — e o
tick seguinte tem de continuar a tentativa certa sem adivinhar nada. A
identidade de uma tentativa é `(job_id, claim_nonce)`, atribuída pelo
servidor no claim; o ledger é o único sítio do host onde ela é durável.

A pasta chama-se `.host` e não o slug de uma loja: o ledger é do host
inteiro, e um nome que começa por `.` nunca colide com `estado/<slug>/` —
os slugs começam por letra ou dígito (nucleo/config.py, SLUG_TECNICO),
incluindo o caso patológico de uma loja chamada `provisionador`.

O que NUNCA aqui vive
---------------------
Nenhum segredo: nem o AGENT_TOKEN, nem o HOST_TOKEN, nem o payload integral
do claim. A ausência é estrutural — o schema não tem coluna para isso. Os
campos de texto livre (`erro`, `ultimo_erro`) recebem apenas mensagens já
sanitizadas e truncadas por quem escreve (provisionador.py, `redigir`).

As duas fases de um passo
-------------------------
Cada linha de `passos` distingue «o side effect aconteceu e foi verificado»
(`feito_em`) de «o servidor confirmou» (`ack_em`). Um crash entre os dois
reenvia só o POST; um crash antes do `feito_em` reexecuta o side effect,
que é sempre idempotente. «Pendente» não é um estado guardado: deriva-se de
`estado != 'stale' AND ack_em IS NULL` — menos estados guardados são menos
formas de o disco e a memória divergirem.
"""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from nucleo.config import ESTADO
from nucleo.texto import agora

SCHEMA_VERSAO = 1

# O passo cuja existência prova que o payload do claim passou a validação
# (E.1 do plano M2-C). É inserido com `feito_em` na MESMA transação da
# tentativa: num restart não é preciso o payload original — `feito_em` sem
# `ack_em` manda reenviar apenas o POST.
PASSO_PAYLOAD_VALIDADO = "payload_validado"

# As migrações são passos entre versões já existentes, {versao_alvo: função}.
# Cada função corre dentro da transação aberta pelo abrir(): ou a base chega
# inteira à versão alvo, ou o rollback a deixa byte a byte como estava.
_MIGRACOES: dict[int, Callable[[sqlite3.Connection], None]] = {}

# Um statement por elemento: o bootstrap inicial corre dentro de um BEGIN
# explícito (ver abrir()) — o executescript faz commit implícito entre
# statements, e um crash a meio deixava um schema parcial que o pré-exame
# seguinte recusava como «estrutura desconhecida», exigindo reparação manual.
_CRIACAO = (
    """
CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, valor TEXT NOT NULL)
""",
    """
CREATE TABLE IF NOT EXISTS tentativas (
    job_id          TEXT NOT NULL,
    claim_nonce     TEXT NOT NULL,
    loja            TEXT NOT NULL,
    estado          TEXT NOT NULL
                    CHECK (estado IN ('running','succeeded','failed','stale')),
    erro            TEXT,
    falhas          INTEGER NOT NULL DEFAULT 0,
    ultimo_erro     TEXT,
    lease_expira_em TEXT,
    criado_em       TEXT NOT NULL,
    atualizado_em   TEXT NOT NULL,
    terminado_em    TEXT,
    ack_em          TEXT,
    PRIMARY KEY (job_id, claim_nonce)
)
""",
    """
CREATE TABLE IF NOT EXISTS passos (
    job_id      TEXT NOT NULL,
    claim_nonce TEXT NOT NULL,
    passo       TEXT NOT NULL,
    feito_em    TEXT NOT NULL,
    ack_em      TEXT,
    PRIMARY KEY (job_id, claim_nonce, passo),
    FOREIGN KEY (job_id, claim_nonce)
        REFERENCES tentativas (job_id, claim_nonce)
)
""",
)

_TABELAS = {"meta", "tentativas", "passos"}

_COLUNAS_TENTATIVA = (
    "job_id", "claim_nonce", "loja", "estado", "erro", "falhas",
    "ultimo_erro", "lease_expira_em", "criado_em", "atualizado_em",
    "terminado_em", "ack_em",
)


class ErroLivro(RuntimeError):
    """A base não é abrível por este código (schema desconhecido, versão mais
    nova, ficheiro que nem SQLite é), ou uma escrita violou um invariante da
    máquina de estados. Não se improvisa por cima: o provisionador trata
    qualquer falha do ledger como infraestrutura indisponível (fail closed).
    """


@dataclass(frozen=True)
class Tentativa:
    """Uma linha de `tentativas`. `erro`/`ultimo_erro` chegam aqui já
    sanitizados — quem escreve é que garante; esta camada não revalida."""

    job_id: str
    claim_nonce: str
    loja: str
    estado: str
    erro: str | None
    falhas: int
    ultimo_erro: str | None
    lease_expira_em: str | None
    criado_em: str
    atualizado_em: str
    terminado_em: str | None
    ack_em: str | None

    @property
    def chave(self) -> tuple[str, str]:
        return (self.job_id, self.claim_nonce)


@dataclass(frozen=True)
class Passo:
    """Uma linha de `passos`: o side effect e a confirmação do servidor."""

    passo: str
    feito_em: str
    ack_em: str | None


def caminho_padrao() -> Path:
    """O ledger do host. `estado/` é nunca-versionada (`.gitignore`)."""
    return ESTADO / ".host" / "provisionador.db"


def _chmod(caminho: Path, modo: int) -> None:
    """Best-effort: no Windows o chmod só toca no bit de read-only, e a
    proteção real vem da ACL da conta. Falhar aqui não pode impedir o boot."""
    try:
        os.chmod(caminho, modo)
    except OSError:
        pass


def _versao_do_esquema(con: sqlite3.Connection) -> int:
    linha = con.execute(
        "SELECT valor FROM meta WHERE chave = 'esquema'"
    ).fetchone()
    return int(linha[0]) if linha else 0


def _inspecionar_existente(caminho: Path) -> int:
    """A versão do schema de uma base que já existe, **sem lhe tocar**.

    Três saídas, pela estrutura e não pelo tamanho do ficheiro: sem tabelas
    nenhumas → 0 (base nova, cria-se o schema atual); exatamente as nossas
    tabelas → a versão registada; outra coisa qualquer → ErroLivro, porque
    tratar como nova era criar por cima de dados que podem ser de alguém.
    """
    ro = sqlite3.connect(f"file:{quote(caminho.as_posix(), safe='/:')}?mode=ro",
                         uri=True)
    try:
        try:
            tabelas = {
                linha[0]
                for linha in ro.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
        except sqlite3.DatabaseError:
            raise ErroLivro(
                f"A base {caminho} não é um SQLite legível. Não se cria por "
                "cima de um ficheiro que pode ter dados: se for mesmo para "
                "recomeçar, afaste-o à mão."
            ) from None
        if not tabelas:
            return 0
        if tabelas != _TABELAS:
            raise ErroLivro(
                f"A base {caminho} tem uma estrutura que este código não "
                f"conhece ({', '.join(sorted(tabelas))}). Não a trata como "
                "nova: podia estar a cobrir dados."
            )
        versao = _versao_do_esquema(ro)
        if versao < 1:
            raise ErroLivro(
                f"A base {caminho} tem meta mas não regista a versão do "
                "esquema: estrutura desconhecida, não se toca nela."
            )
        return versao
    finally:
        ro.close()


def abrir(caminho: Path) -> sqlite3.Connection:
    """Abre o ledger para escrita: cria se não existir ou estiver vazio,
    migra se for mais velho.

    Numa base que já existe, nada se escreve antes de saber o que ela é:
    primeiro o pré-exame read-only, só depois a criação/migração — que corre
    tudo-ou-nada numa só transação. Uma base mais nova do que o código é
    recusada: lê-la às cegas podia deitar fora colunas que alguém mais novo
    escreveu.
    """
    caminho.parent.mkdir(parents=True, exist_ok=True)
    _chmod(caminho.parent, 0o700)
    versao = _inspecionar_existente(caminho) if caminho.is_file() else 0
    if versao > SCHEMA_VERSAO:
        raise ErroLivro(
            f"A base {caminho} é da versão {versao} do esquema e este código "
            f"só conhece até à {SCHEMA_VERSAO}. Atualize o código em vez de "
            "tocar na base à mão."
        )
    em_falta = [
        alvo
        for alvo in range(versao + 1, SCHEMA_VERSAO + 1)
        if versao and alvo not in _MIGRACOES
    ]
    if em_falta:
        raise ErroLivro(
            f"Falta a migração da versão {versao} para a {em_falta[0]} em "
            f"_MIGRACOES: a base {caminho} não pode saltar degraus. "
            "Nada foi escrito."
        )
    con = sqlite3.connect(caminho)
    try:
        # Antes de qualquer BEGIN: o PRAGMA foreign_keys é no-op dentro de
        # uma transação. Sem isto o SQLite aceita passos de tentativas que
        # não existem — a FK do schema passa a valer de facto.
        con.execute("PRAGMA foreign_keys = ON")
        if versao and versao < SCHEMA_VERSAO:
            con.execute("BEGIN")
            for alvo in range(versao + 1, SCHEMA_VERSAO + 1):
                _MIGRACOES[alvo](con)  # presença garantida acima
            con.execute(
                "INSERT INTO meta (chave, valor) VALUES ('esquema', ?) "
                "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
                (str(SCHEMA_VERSAO),),
            )
        else:
            # Bootstrap inicial: schema completo + versão, tudo-ou-nada na
            # MESMA transação. Um crash a meio não deixa nada publicado: o
            # rollback desfaz os CREATEs e a abertura seguinte reinicializa
            # de raiz, sem reparação manual.
            con.execute("BEGIN")
            for ddl in _CRIACAO:
                con.execute(ddl)
            con.execute(
                "INSERT INTO meta (chave, valor) VALUES ('esquema', ?) "
                "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
                (str(SCHEMA_VERSAO),),
            )
        con.commit()
    except BaseException:
        con.rollback()
        con.close()
        raise
    _chmod(caminho, 0o600)
    return con


def abrir_para_leitura(caminho: Path) -> sqlite3.Connection:
    """O ledger como está, sem lhe tocar. Nunca cria, nunca migra, nunca
    escreve -- o mesmo contrato do `abrir_db_para_leitura()` do núcleo.

    O `abrir()` cria o ficheiro, corre o DDL e faz commit: certo para quem vai
    escrever, errado para quem só quer olhar (o preflight e os gates do host
    não podem alterar o ledger que verificam). `mode=ro` é do próprio SQLite:
    uma escrita por esta ligação rebenta com `OperationalError`.

    Só devolve uma base que é do livro: o pré-exame é o mesmo do `abrir()`.
    Falta de ficheiro, SQLite ilegível, tabelas que não são as nossas, meta
    sem a versão do esquema e uma base sem tabelas nenhumas -- que o `abrir()`
    inicializaria, mas que aqui não há nada para ler -- são `ErroLivro`.

    Quem lê por aqui tem de tolerar uma base mais antiga do que o código: sem
    migração, uma coluna ou tabela acrescentada depois pode não existir.
    """
    if not caminho.is_file():
        raise ErroLivro(f"Não há ledger em {caminho}. Não se cria para ler.")
    if _inspecionar_existente(caminho) < 1:
        raise ErroLivro(
            f"A base {caminho} não tem tabelas: não é um ledger para ler. "
            "Não se inicializa por uma ligação só de leitura."
        )
    return sqlite3.connect(
        f"file:{quote(caminho.as_posix(), safe='/:')}?mode=ro", uri=True)


def _para_tentativa(linha: tuple) -> Tentativa:
    return Tentativa(**dict(zip(_COLUNAS_TENTATIVA, linha)))


def obter(con: sqlite3.Connection, job_id: str, claim_nonce: str) -> Tentativa | None:
    linha = con.execute(
        "SELECT " + ", ".join(_COLUNAS_TENTATIVA) + " FROM tentativas "
        "WHERE job_id = ? AND claim_nonce = ?",
        (job_id, claim_nonce),
    ).fetchone()
    return _para_tentativa(linha) if linha else None


def tentativa_pendente(con: sqlite3.Connection) -> Tentativa | None:
    """A tentativa que uma invocação retoma, se houver uma.

    «Pendente» deriva-se: não está stale e o resultado ainda não foi
    confirmado pelo servidor. Invariante estrutural: no máximo uma — o claim
    novo marca as `running` anteriores do mesmo job como stale na mesma
    transação do INSERT (registar_tentativa). A mais antiga primeiro: é a
    que está há mais tempo à espera de fecho.
    """
    linha = con.execute(
        "SELECT " + ", ".join(_COLUNAS_TENTATIVA) + " FROM tentativas "
        "WHERE estado != 'stale' AND ack_em IS NULL "
        "ORDER BY criado_em, rowid LIMIT 1"
    ).fetchone()
    return _para_tentativa(linha) if linha else None


def registar_tentativa(
    con: sqlite3.Connection,
    job_id: str,
    claim_nonce: str,
    loja: str,
    lease_expira_em: str | None,
) -> Tentativa:
    """O nascimento de uma tentativa válida, numa só transação:

    1. as tentativas `running` anteriores **do mesmo job** (nonce diferente)
       ficam `stale` — defesa local; o claim_nonce diferente no INSERT é a
       prova de que o servidor já as considerou mortas. Nunca se toca em
       tentativas de outro job: sem confirmação do servidor, o host não
       declara morta uma tentativa que não é desta entrega;
    2. o INSERT da tentativa nova, `running`;
    3. o passo `payload_validado` já com `feito_em`: a linha É a prova de
       que a validação passou, sem guardar o payload. Num restart, `feito_em`
       sem `ack_em` manda reenviar só o POST.

    Um crash a meio não deixa metade: ou a transação commita inteira ou o
    rollback a desfaz.
    """
    instante = agora()
    try:
        con.execute(
            "UPDATE tentativas SET estado = 'stale', atualizado_em = ?, "
            "terminado_em = COALESCE(terminado_em, ?) "
            "WHERE job_id = ? AND estado = 'running' AND claim_nonce != ?",
            (instante, instante, job_id, claim_nonce),
        )
        con.execute(
            "INSERT INTO tentativas (job_id, claim_nonce, loja, estado, "
            "falhas, lease_expira_em, criado_em, atualizado_em) "
            "VALUES (?, ?, ?, 'running', 0, ?, ?, ?)",
            (job_id, claim_nonce, loja, lease_expira_em, instante, instante),
        )
        con.execute(
            "INSERT INTO passos (job_id, claim_nonce, passo, feito_em, ack_em) "
            "VALUES (?, ?, ?, ?, NULL)",
            (job_id, claim_nonce, PASSO_PAYLOAD_VALIDADO, instante),
        )
        con.commit()
    except BaseException:
        con.rollback()
        raise
    t = obter(con, job_id, claim_nonce)
    if t is None:  # inalcançável: o INSERT acabou de commitar
        raise ErroLivro("a tentativa não ficou gravada depois do commit.")
    return t


def registar_tentativa_falhada(
    con: sqlite3.Connection,
    job_id: str,
    claim_nonce: str,
    loja: str,
    lease_expira_em: str | None,
    erro: str,
) -> Tentativa:
    """Uma tentativa validamente identificada cuja validação do payload
    falhou: nasce já `failed`, para o runner só ter de entregar o resultado.

    Num crash antes desta transação não há linha nenhuma e o lease/sweep do
    servidor recupera; num crash depois, o resume-first reenvia o resultado
    persistido. Não há passo `payload_validado`: ele NÃO passou.
    """
    instante = agora()
    try:
        con.execute(
            "UPDATE tentativas SET estado = 'stale', atualizado_em = ?, "
            "terminado_em = COALESCE(terminado_em, ?) "
            "WHERE job_id = ? AND estado = 'running' AND claim_nonce != ?",
            (instante, instante, job_id, claim_nonce),
        )
        con.execute(
            "INSERT INTO tentativas (job_id, claim_nonce, loja, estado, erro, "
            "falhas, lease_expira_em, criado_em, atualizado_em, terminado_em) "
            "VALUES (?, ?, ?, 'failed', ?, 0, ?, ?, ?, ?)",
            (job_id, claim_nonce, loja, erro, lease_expira_em, instante,
             instante, instante),
        )
        con.commit()
    except BaseException:
        con.rollback()
        raise
    t = obter(con, job_id, claim_nonce)
    if t is None:  # inalcançável
        raise ErroLivro("a tentativa não ficou gravada depois do commit.")
    return t


def passo(con: sqlite3.Connection, t: Tentativa, nome: str) -> Passo | None:
    linha = con.execute(
        "SELECT passo, feito_em, ack_em FROM passos "
        "WHERE job_id = ? AND claim_nonce = ? AND passo = ?",
        (t.job_id, t.claim_nonce, nome),
    ).fetchone()
    return Passo(*linha) if linha else None


def passos_da_tentativa(con: sqlite3.Connection, t: Tentativa) -> list[Passo]:
    return [
        Passo(*linha)
        for linha in con.execute(
            "SELECT passo, feito_em, ack_em FROM passos "
            "WHERE job_id = ? AND claim_nonce = ? ORDER BY rowid",
            (t.job_id, t.claim_nonce),
        )
    ]


def marcar_passo_feito(con: sqlite3.Connection, t: Tentativa, nome: str) -> None:
    """DEPOIS do side effect verificado, nunca antes — é esta ordem que faz
    de um crash uma reexecução convergente em vez de um passo fingido."""
    con.execute(
        "INSERT INTO passos (job_id, claim_nonce, passo, feito_em, ack_em) "
        "VALUES (?, ?, ?, ?, NULL)",
        (t.job_id, t.claim_nonce, nome, agora()),
    )
    con.commit()


def marcar_passo_ack(con: sqlite3.Connection, t: Tentativa, nome: str) -> None:
    """Só com o 2xx na mão."""
    con.execute(
        "UPDATE passos SET ack_em = ? "
        "WHERE job_id = ? AND claim_nonce = ? AND passo = ? AND ack_em IS NULL",
        (agora(), t.job_id, t.claim_nonce, nome),
    )
    con.commit()


def persistir_resultado(
    con: sqlite3.Connection, t: Tentativa, estado: str, erro: str | None = None
) -> None:
    """O resultado é persistido ANTES do POST (ordem congelada): um crash
    depois daqui reenvia o MESMO resultado, nunca decide outro.

    Só de `running`: uma tentativa já terminada não muda de resultado — o
    UPDATE condicional devolve zero linhas e falha em claro, como o
    gravar_decisao() da descoberta.
    """
    if estado not in ("succeeded", "failed"):
        raise ErroLivro(f"resultado desconhecido: {estado!r}.")
    instante = agora()
    cur = con.execute(
        "UPDATE tentativas SET estado = ?, erro = ?, terminado_em = ?, "
        "atualizado_em = ? "
        "WHERE job_id = ? AND claim_nonce = ? AND estado = 'running'",
        (estado, erro, instante, instante, t.job_id, t.claim_nonce),
    )
    if not cur.rowcount:
        con.rollback()
        raise ErroLivro(
            f"a tentativa {t.job_id}/{t.claim_nonce[:8]} não está 'running': "
            "um resultado decidido não se reescreve."
        )
    con.commit()


def marcar_ack(con: sqlite3.Connection, t: Tentativa) -> None:
    """O 2xx do resultado: a tentativa fica concluída e deixa de ser pendente."""
    con.execute(
        "UPDATE tentativas SET ack_em = ?, atualizado_em = ? "
        "WHERE job_id = ? AND claim_nonce = ?",
        (agora(), agora(), t.job_id, t.claim_nonce),
    )
    con.commit()


def marcar_stale(con: sqlite3.Connection, t: Tentativa) -> None:
    """O servidor disse 404/409: a tentativa está morta para este host.

    Terminal e unidirecional — o UPDATE condicional não reabre uma linha
    stale nem toca numa já confirmada (ack_em preenchido). Se esta escrita
    falhar, o tick seguinte reenvia, recebe o mesmo 404/409 e tenta marcar
    outra vez: converge.
    """
    instante = agora()
    con.execute(
        "UPDATE tentativas SET estado = 'stale', atualizado_em = ?, "
        "terminado_em = COALESCE(terminado_em, ?) "
        "WHERE job_id = ? AND claim_nonce = ? AND estado != 'stale' "
        "AND ack_em IS NULL",
        (instante, instante, t.job_id, t.claim_nonce),
    )
    con.commit()


def registar_falha(con: sqlite3.Connection, t: Tentativa, erro: str) -> int:
    """Mais uma falha local transitória; devolve o total persistido.

    O orçamento é da TENTATIVA, não do processo: um restart não zera o
    contador. Se esta escrita falhar (sqlite/IO) o próprio ledger está
    indisponível — o chamador aborta a invocação (fail closed), sem contador
    em memória nem persistência alternativa.
    """
    instante = agora()
    con.execute(
        "UPDATE tentativas SET falhas = falhas + 1, ultimo_erro = ?, "
        "atualizado_em = ? WHERE job_id = ? AND claim_nonce = ?",
        (erro, instante, t.job_id, t.claim_nonce),
    )
    con.commit()
    linha = con.execute(
        "SELECT falhas FROM tentativas WHERE job_id = ? AND claim_nonce = ?",
        (t.job_id, t.claim_nonce),
    ).fetchone()
    if linha is None:  # inalcançável sem corrupção externa
        raise ErroLivro("a tentativa desapareceu a meio do registar_falha.")
    return int(linha[0])
