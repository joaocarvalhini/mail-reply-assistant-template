"""O ledger local de comandos de UMA loja — `estado/<slug>/comandos.db`.

Camada 2. SQLite da biblioteca padrão, no padrão do nucleo/livro.py (o ledger
de provisioning do host): SCHEMA_VERSAO em `meta`, bootstrap tudo-ou-nada,
pré-exame read-only antes de tocar numa base existente. É um ledger À PARTE
do de provisioning, de propósito: este é por loja e guarda comandos de
runtime; aquele é do host e guarda passos de provisioning. Nunca se misturam.

Para quê
--------
O `sincronizar.py` é um processo oneshot invocado pelo `sincronizar@<slug>.timer`
e pode morrer a qualquer momento. O control plane entrega comandos por
TENTATIVA (decisão «M2-E command delivery semantics», 2026-09-28, João
Carvalho; CONTRATO-API §«Comandos de loja»). Há duas identidades, e o schema
representa-as em duas tabelas:

    efeitos     keyed por `command_id` — o EFEITO lógico, para sempre. Guarda
                o desfecho decidido (succeeded/failed + resultado/erro) a
                reenviar. Um desfecho decidido nunca se reescreve e nunca se
                volta a executar — nem quando chega um `claim_nonce` novo.
    tentativas  keyed por `(command_id, claim_nonce)` — uma ENTREGA. Guarda se
                o resultado desta entrega já foi confirmado (2xx) ou se a
                entrega morreu (404/409, ou um nonce novo do mesmo comando).

A ordem que torna um crash inofensivo (a do provisioning, D.5):

    executor replay-safe → registar_desfecho() (commit durável)
                         → POST do resultado
                         → confirmar() ou marcar_stale()

Um crash depois do registar_desfecho() reenvia o MESMO desfecho; nunca se
decide outro nem se repete o efeito.

A fronteira que isto NÃO fecha
------------------------------
Entre «o efeito externo aconteceu» e «o registar_desfecho() commitou» há uma
janela inevitável: um crash aí reexecuta o efeito na entrega seguinte. Não há
exactly-once para efeitos arbitrários, e este ledger não o finge. Por isso só
podem ser ligados a este mecanismo executores REPLAY-SAFE — convergentes por
natureza («garantir PAUSADO=true») ou protegidos por uma guarda de
idempotência própria (ex.: `desired_revision`). Decisão arquitetural aprovada
(BETA-ARCHITECTURE §5, invariante replay-safe).

O que NUNCA aqui vive
---------------------
Nenhum segredo e nenhum payload: nem o AGENT_TOKEN, nem o HOST_TOKEN, nem o
`payload` do comando. Do payload guarda-se só a IMPRESSÃO (sha256 da forma
canónica) — o suficiente para detetar que o mesmo `command_id` chegou com
outro conteúdo, que é uma impossibilidade do contrato e fecha em falha. O
`resultado` e o `erro` guardados são os que o host vai enviar (já redigidos e
limitados por quem escreve): são o mínimo para reenviar sem reexecutar.
"""

from __future__ import annotations

import os
import sqlite3
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from nucleo.ficheiros import sincronizar_ficheiro
from nucleo.texto import agora

SCHEMA_VERSAO = 1
NOME = "comandos.db"

_MIGRACOES: dict[int, Callable[[sqlite3.Connection], None]] = {}

# Um statement por elemento: o bootstrap corre dentro de um BEGIN explícito
# (ver abrir()), como no nucleo/livro.py.
_CRIACAO = (
    """
CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, valor TEXT NOT NULL)
""",
    """
CREATE TABLE IF NOT EXISTS efeitos (
    command_id   TEXT PRIMARY KEY,
    tipo         TEXT NOT NULL,
    impressao    TEXT NOT NULL,
    visto_em     TEXT NOT NULL,
    desfecho     TEXT CHECK (desfecho IN ('succeeded','failed')),
    resultado    TEXT,
    erro         TEXT,
    decidido_em  TEXT,
    CHECK ((desfecho IS NULL) = (decidido_em IS NULL)),
    CHECK (desfecho IS NOT NULL OR (resultado IS NULL AND erro IS NULL)),
    CHECK (erro IS NULL OR desfecho = 'failed')
)
""",
    """
CREATE TABLE IF NOT EXISTS tentativas (
    command_id      TEXT NOT NULL REFERENCES efeitos (command_id),
    claim_nonce     TEXT NOT NULL,
    numero          INTEGER NOT NULL,
    lease_expira_em TEXT NOT NULL,
    recebida_em     TEXT NOT NULL,
    estado          TEXT NOT NULL
                    CHECK (estado IN ('recebida','confirmada','stale')),
    fechada_em      TEXT,
    CHECK ((estado = 'recebida') = (fechada_em IS NULL)),
    PRIMARY KEY (command_id, claim_nonce)
)
""",
)

# A estrutura exata que este código conhece: tabelas E colunas. Uma base com
# as tabelas certas mas colunas diferentes não é esta base.
_ESTRUTURA = {
    "meta": ("chave", "valor"),
    "efeitos": ("command_id", "tipo", "impressao", "visto_em", "desfecho",
                "resultado", "erro", "decidido_em"),
    "tentativas": ("command_id", "claim_nonce", "numero", "lease_expira_em",
                   "recebida_em", "estado", "fechada_em"),
}

_COLUNAS_EFEITO = _ESTRUTURA["efeitos"]
_COLUNAS_TENTATIVA = _ESTRUTURA["tentativas"]


class ErroLivroComandos(RuntimeError):
    """A base não é abrível por este código (não é SQLite, schema
    desconhecido, versão mais nova, integridade falhada) ou uma escrita
    violou um invariante. Quem chama trata como ledger indisponível: FAIL
    CLOSED — nenhum efeito, nenhum GET de comandos."""


class IdentidadeDivergente(ErroLivroComandos):
    """O mesmo `command_id` (ou a mesma tentativa) chegou com outro tipo,
    outro payload, outro número ou outra lease. É uma impossibilidade do
    contrato: não se executa nada, não se reporta nada."""


@dataclass(frozen=True)
class Efeito:
    """Uma linha de `efeitos`. `desfecho` None = o efeito ainda não está
    provado localmente."""

    command_id: str
    tipo: str
    impressao: str
    visto_em: str
    desfecho: str | None
    resultado: str | None
    erro: str | None
    decidido_em: str | None


@dataclass(frozen=True)
class Tentativa:
    """Uma linha de `tentativas`: uma entrega `(command_id, claim_nonce)`."""

    command_id: str
    claim_nonce: str
    numero: int
    lease_expira_em: str
    recebida_em: str
    estado: str
    fechada_em: str | None


def caminho_da_loja(pasta_de_estado: Path) -> Path:
    """O ledger de uma loja vive na pasta de estado DELA (`estado/<slug>/`),
    ao lado das outras bases da loja — nunca versionada (`.gitignore`)."""
    return pasta_de_estado / NOME


def _chmod(caminho: Path, modo: int) -> None:
    """Best-effort, como no nucleo/livro.py: no Windows o chmod só toca no
    bit de read-only."""
    try:
        os.chmod(caminho, modo)
    except OSError:
        pass


def _assinatura(con: sqlite3.Connection) -> tuple:
    """Tudo o que o schema declara, lido pelo próprio SQLite — só leituras.

    - `sqlite_master` (tipo, nome, tabela, SQL): o conjunto EXATO de objetos.
      Apanha um trigger, uma view ou um índice a mais (um trigger podia
      apagar efeitos por baixo do ledger) e, pelo SQL guardado, os CHECK —
      o SQLite não tem PRAGMA para eles;
    - `PRAGMA table_info`: nome, tipo, NOT NULL, default e a posição de cada
      coluna na PRIMARY KEY;
    - `PRAGMA index_list`/`index_info`: os índices, incluindo os implícitos
      que materializam as PRIMARY KEY de texto;
    - `PRAGMA foreign_key_list`: as FOREIGN KEY declaradas.

    Os PRAGMA por objeto só correm depois de o conjunto de objetos bater com
    o esperado (ver _inspecionar_existente): nunca se interpola num PRAGMA um
    nome que não seja nosso.
    """
    objetos = sorted(con.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master").fetchall(),
        key=repr)
    detalhe = []
    for tabela in sorted(_ESTRUTURA):
        indices = con.execute(f'PRAGMA index_list("{tabela}")').fetchall()
        detalhe.append((
            tabela,
            con.execute(f'PRAGMA table_info("{tabela}")').fetchall(),
            sorted((tuple(i), con.execute(
                f'PRAGMA index_info("{i[1]}")').fetchall()) for i in indices),
            con.execute(f'PRAGMA foreign_key_list("{tabela}")').fetchall(),
        ))
    return objetos, detalhe


def _assinatura_esperada() -> tuple:
    """A assinatura do schema ATUAL, produzida pelo mesmo SQLite a partir do
    mesmo `_CRIACAO` que o bootstrap executa, numa base em memória.

    Porque é uma comparação exata, e porque é segura: o único escritor
    legítimo deste schema é este módulo, e o SQLite guarda o texto do CREATE
    tal como foi emitido (menos o `IF NOT EXISTS`). Passar a referência pelo
    mesmo SQLite aplica-lhe exatamente a mesma normalização — não há parser
    SQL nosso nem regex sobre DDL. Uma base com as mesmas tabelas e colunas
    mas sem uma PRIMARY KEY, uma FOREIGN KEY ou um CHECK tem outra
    assinatura e é recusada; uma que só difira em espaços também — não foi
    este código que a criou, e o fail-closed prefere recusá-la.
    """
    ref = sqlite3.connect(":memory:")
    try:
        for ddl in _CRIACAO:
            ref.execute(ddl)
        return _assinatura(ref)
    finally:
        ref.close()


def _inspecionar_existente(caminho: Path) -> int:
    """A versão do schema de uma base que já existe, **sem lhe tocar**.

    Ligação `mode=ro`: nada aqui cria, altera, repara ou migra — uma base
    recusada fica byte a byte como estava. Um ficheiro que EXISTE nunca é
    «base nova»: vazio (0 bytes), sem tabelas, só com uma view ou um
    trigger — tudo isso é recusado. Só um path ausente chega ao bootstrap
    (ver abrir()). Por esta ordem, e qualquer divergência → ErroLivroComandos:

    1. exatamente as nossas tabelas, com as nossas colunas;
    2. a versão registada em `meta` (mais nova → quem chama recusa);
    3. na versão atual, a assinatura completa do schema (_assinatura) igual
       à esperada — PRIMARY KEY, FOREIGN KEY, CHECK, e nenhum objeto a mais;
    4. `PRAGMA quick_check` = ok (páginas e estrutura);
    5. `PRAGMA foreign_key_check` VAZIO: nenhuma tentativa órfã. O
       quick_check não vê isto, e uma entrega sem o efeito dela levava o
       receber() a tratar o mesmo command_id como um efeito novo.

    Tratar como nova era criar por cima de dados que podem ser de alguém, e
    ler às cegas era executar efeitos contra um registo em que não se pode
    confiar.
    """
    try:
        ro = sqlite3.connect(
            f"file:{quote(caminho.as_posix(), safe='/:')}?mode=ro", uri=True)
    except sqlite3.Error:
        # Uma pasta, um ficheiro sem leitura: existe e não é um ledger.
        raise ErroLivroComandos(
            f"{caminho} existe mas não se abre como base de dados.") from None
    try:
        try:
            tabelas = {
                linha[0]
                for linha in ro.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'")
            }
            if not tabelas:
                raise ErroLivroComandos(
                    f"A base {caminho} existe mas não tem o schema do ledger. "
                    "Um ficheiro existente nunca é adotado nem completado: "
                    "se for mesmo para recomeçar, afaste-o à mão.")
            if tabelas != set(_ESTRUTURA):
                raise ErroLivroComandos(
                    f"A base {caminho} tem uma estrutura que este código não "
                    f"conhece ({', '.join(sorted(tabelas))}).")
            for tabela, colunas in _ESTRUTURA.items():
                reais = tuple(l[1] for l in ro.execute(
                    f"PRAGMA table_info({tabela})"))
                if reais != colunas:
                    raise ErroLivroComandos(
                        f"A base {caminho}: a tabela {tabela} não tem as "
                        "colunas que este código conhece.")
            linha = ro.execute(
                "SELECT valor FROM meta WHERE chave = 'esquema'").fetchone()
            try:
                versao = int(linha[0]) if linha else 0
            except ValueError:
                versao = 0
            if versao < 1:
                raise ErroLivroComandos(
                    f"A base {caminho} não regista uma versão de esquema "
                    "válida.")
            if versao > SCHEMA_VERSAO:
                return versao  # quem chama recusa: código mais velho
            # Só a assinatura da versão atual é conhecida. Quando existir uma
            # migração, a base mais velha tem de ser provada contra o schema
            # DESSA versão antes de migrar — não se migra às cegas.
            if versao != SCHEMA_VERSAO:
                raise ErroLivroComandos(
                    f"A base {caminho} é da versão {versao}, cujo schema este "
                    "código não sabe provar.")
            if (not _objetos_conferem(ro)
                    or _assinatura(ro) != _assinatura_esperada()):
                raise ErroLivroComandos(
                    f"A base {caminho} não tem o schema exato do ledger "
                    "(PRIMARY KEY, FOREIGN KEY, CHECK ou objetos a mais).")
            verificacao = ro.execute("PRAGMA quick_check").fetchall()
            if verificacao != [("ok",)]:
                raise ErroLivroComandos(
                    f"A base {caminho} falhou a verificação de integridade.")
            if ro.execute("PRAGMA foreign_key_check").fetchall():
                raise ErroLivroComandos(
                    f"A base {caminho} tem referências partidas (tentativas "
                    "sem o efeito delas).")
        except sqlite3.DatabaseError:
            raise ErroLivroComandos(
                f"A base {caminho} não é um SQLite legível. Não se cria por "
                "cima de um ficheiro que pode ter dados: se for mesmo para "
                "recomeçar, afaste-o à mão."
            ) from None
        return versao
    finally:
        ro.close()


def _objetos_conferem(con: sqlite3.Connection) -> bool:
    """O conjunto de (tipo, nome) de sqlite_master é exatamente o esperado —
    a condição para a _assinatura poder interpolar nomes em PRAGMA."""
    reais = sorted(con.execute(
        "SELECT type, name FROM sqlite_master").fetchall())
    esperados = sorted((t, n) for t, n, _, _ in _assinatura_esperada()[0])
    return reais == esperados


def _criar(caminho: Path) -> None:
    """O bootstrap — o ÚNICO caminho que escreve um schema, e só para um path
    que não existia.

    A base nasce num temp exclusivo na mesma pasta (mkstemp: nome aleatório
    + O_EXCL — ser devolvido pelo mkstemp é a prova de posse), recebe o
    schema e a versão numa só transação, fica durável (fsync do ficheiro e da
    pasta) e só então é publicada com `os.link`, que FALHA se o destino já
    existir: um ficheiro que apareça entre a verificação e a publicação nunca
    é substituído nem adotado. Um crash a meio deixa, no máximo, um temp
    órfão (nunca apagado por wildcard — a política de nucleo/ficheiros.py) e
    nunca uma comandos.db parcial, que o pré-exame recusaria para sempre.
    """
    fd, nome = tempfile.mkstemp(prefix=f".{caminho.name}.tmp-",
                                dir=str(caminho.parent))
    os.close(fd)
    tmp = Path(nome)
    try:
        con = sqlite3.connect(tmp, isolation_level=None)
        try:
            con.execute("PRAGMA synchronous = FULL")
            con.execute("BEGIN IMMEDIATE")
            for ddl in _CRIACAO:
                con.execute(ddl)
            con.execute("INSERT INTO meta (chave, valor) VALUES ('esquema', ?)",
                        (str(SCHEMA_VERSAO),))
            con.execute("COMMIT")
        finally:
            con.close()
        _chmod(tmp, 0o600)
        sincronizar_ficheiro(tmp)
        try:
            os.link(tmp, caminho)
        except FileExistsError:
            raise ErroLivroComandos(
                f"Apareceu um {caminho} entre a verificação e a criação: "
                "não se substitui nem se adota um ficheiro que não é nosso."
            ) from None
        # A entrada nova na pasta da loja também tem de ser durável.
        sincronizar_ficheiro(caminho)
    finally:
        # Só o temp que ESTA invocação criou. Depois do link, o ledger vive
        # no nome canónico; isto remove apenas o segundo nome.
        tmp.unlink(missing_ok=True)


def abrir(caminho: Path) -> sqlite3.Connection:
    """Abre o ledger para escrita.

    A pasta de estado da loja tem de existir — é o provisioning que a cria,
    com a marca de dono. O ledger de comandos não a inventa: uma loja sem
    pasta de estado não é uma loja deste host.

    Existência do ficheiro e validade do schema são estados SEPARADOS:

    - path ausente (nenhuma entrada: nem ficheiro, nem pasta, nem symlink)
      → bootstrap (_criar), e mais nada;
    - path existente — qualquer um, incluindo o que _criar acabou de
      publicar — → o pré-exame read-only completo (_inspecionar_existente).
      Vazio, sem tabelas, só com objetos desconhecidos, parcial, corrompido
      ou de outra versão → FAIL CLOSED, sem tocar num byte. Um ficheiro
      existente nunca é adotado nem completado.

    `synchronous = FULL` explícito: cada commit está no disco quando o
    commit() volta — é o que faz de registar_desfecho() uma prova durável
    ANTES do POST. Não há migrações (_MIGRACOES vazio): uma versão que não a
    atual é recusada pelo pré-exame.
    """
    if not caminho.parent.is_dir():
        raise ErroLivroComandos(
            f"A pasta {caminho.parent} não existe: a loja não está "
            "provisionada neste host.")
    if not os.path.lexists(caminho):
        _criar(caminho)
    versao = _inspecionar_existente(caminho)
    if versao != SCHEMA_VERSAO:
        raise ErroLivroComandos(
            f"A base {caminho} é da versão {versao} do esquema e este código "
            f"só conhece a {SCHEMA_VERSAO}.")
    con = sqlite3.connect(caminho, isolation_level=None)
    try:
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("PRAGMA synchronous = FULL")
    except BaseException:
        con.close()
        raise
    _chmod(caminho, 0o600)
    return con


# ─────────────────────────────────────────────────────────────────────────────
# Leituras
# ─────────────────────────────────────────────────────────────────────────────


def obter_efeito(con: sqlite3.Connection, command_id: str) -> Efeito | None:
    linha = con.execute(
        "SELECT " + ", ".join(_COLUNAS_EFEITO) + " FROM efeitos "
        "WHERE command_id = ?", (command_id,)).fetchone()
    return Efeito(*linha) if linha else None


def obter_tentativa(con: sqlite3.Connection, command_id: str,
                    claim_nonce: str) -> Tentativa | None:
    linha = con.execute(
        "SELECT " + ", ".join(_COLUNAS_TENTATIVA) + " FROM tentativas "
        "WHERE command_id = ? AND claim_nonce = ?",
        (command_id, claim_nonce)).fetchone()
    return Tentativa(*linha) if linha else None


def por_confirmar(con: sqlite3.Connection,
                  limite: int) -> list[tuple[Efeito, Tentativa]]:
    """As entregas vivas cujo desfecho JÁ está decidido e cujo resultado
    ainda não foi confirmado: só falta o POST. A mais antiga primeiro, e no
    máximo `limite` — uma invocação nunca entra num ciclo sem fim."""
    linhas = con.execute(
        "SELECT " + ", ".join("t." + c for c in _COLUNAS_TENTATIVA) + " "
        "FROM tentativas AS t JOIN efeitos AS e USING (command_id) "
        "WHERE t.estado = 'recebida' AND e.desfecho IS NOT NULL "
        "ORDER BY t.recebida_em, t.rowid LIMIT ?", (limite,)).fetchall()
    pares = []
    for linha in linhas:
        t = Tentativa(*linha)
        e = obter_efeito(con, t.command_id)
        if e is None:  # inalcançável: a FK garante-o
            raise ErroLivroComandos("tentativa sem efeito no ledger.")
        pares.append((e, t))
    return pares


# ─────────────────────────────────────────────────────────────────────────────
# Escritas — cada uma é UMA transação, commit durável antes de voltar
# ─────────────────────────────────────────────────────────────────────────────


def receber(
    con: sqlite3.Connection, *, command_id: str, claim_nonce: str, tipo: str,
    impressao: str, numero: int, lease_expira_em: str,
) -> tuple[Efeito, Tentativa]:
    """Regista uma entrega recebida do GET, numa só transação:

    1. o efeito: novo → nasce sem desfecho; conhecido → o tipo e a impressão
       do payload TÊM de coincidir (senão IdentidadeDivergente, rollback);
    2. a tentativa: conhecida → tem de ser a MESMA entrega (número e lease
       iguais — o GET reentrega-a tal e qual); nova → as outras entregas
       ainda `recebida` do mesmo comando ficam `stale` (o nonce novo prova
       que o servidor já as considerou mortas) e esta nasce `recebida`.

    Devolve o estado de ambas depois do commit. Nada aqui executa nada.
    """
    instante = agora()
    con.execute("BEGIN IMMEDIATE")
    try:
        efeito = obter_efeito(con, command_id)
        if efeito is None:
            con.execute(
                "INSERT INTO efeitos (command_id, tipo, impressao, visto_em) "
                "VALUES (?, ?, ?, ?)",
                (command_id, tipo, impressao, instante))
        elif efeito.tipo != tipo or efeito.impressao != impressao:
            raise IdentidadeDivergente(
                f"o comando {command_id} já foi visto com outro tipo ou "
                "outro payload.")
        tentativa = obter_tentativa(con, command_id, claim_nonce)
        if tentativa is None:
            con.execute(
                "UPDATE tentativas SET estado = 'stale', fechada_em = ? "
                "WHERE command_id = ? AND claim_nonce != ? "
                "AND estado = 'recebida'",
                (instante, command_id, claim_nonce))
            con.execute(
                "INSERT INTO tentativas (command_id, claim_nonce, numero, "
                "lease_expira_em, recebida_em, estado) "
                "VALUES (?, ?, ?, ?, ?, 'recebida')",
                (command_id, claim_nonce, numero, lease_expira_em, instante))
        elif (tentativa.numero != numero
              or tentativa.lease_expira_em != lease_expira_em):
            raise IdentidadeDivergente(
                f"a tentativa do comando {command_id} voltou com outro "
                "número ou outra lease.")
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise
    efeito = obter_efeito(con, command_id)
    tentativa = obter_tentativa(con, command_id, claim_nonce)
    if efeito is None or tentativa is None:  # inalcançável
        raise ErroLivroComandos("a entrega não ficou gravada depois do commit.")
    return efeito, tentativa


def registar_desfecho(
    con: sqlite3.Connection, command_id: str, desfecho: str,
    resultado: str | None = None, erro: str | None = None,
) -> Efeito:
    """A PROVA local do efeito — persistida ANTES do POST do resultado.

    Só de «sem desfecho»: um desfecho decidido nunca se reescreve. O UPDATE
    condicional devolve zero linhas e falha em claro se outro já decidiu.
    `resultado` é JSON canónico e `erro` texto já redigido e truncado — quem
    chama garante; aqui só se impõe a máquina de estados.
    """
    if desfecho not in ("succeeded", "failed"):
        raise ErroLivroComandos(f"desfecho desconhecido: {desfecho!r}.")
    if erro is not None and desfecho != "failed":
        raise ErroLivroComandos("erro só acompanha um desfecho failed.")
    con.execute("BEGIN IMMEDIATE")
    try:
        cur = con.execute(
            "UPDATE efeitos SET desfecho = ?, resultado = ?, erro = ?, "
            "decidido_em = ? WHERE command_id = ? AND desfecho IS NULL",
            (desfecho, resultado, erro, agora(), command_id))
        if cur.rowcount != 1:
            raise ErroLivroComandos(
                f"o comando {command_id} já tem desfecho (ou não existe): "
                "um desfecho decidido não se reescreve.")
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise
    efeito = obter_efeito(con, command_id)
    if efeito is None:  # inalcançável
        raise ErroLivroComandos("o efeito desapareceu depois do commit.")
    return efeito


def _fechar(con: sqlite3.Connection, t: Tentativa, estado: str) -> None:
    """Fecha uma entrega viva. Condicional a `recebida`: uma entrega já
    fechada não muda (um retry depois de um crash converge sem erro)."""
    con.execute("BEGIN IMMEDIATE")
    try:
        if estado == "confirmada":
            efeito = obter_efeito(con, t.command_id)
            if efeito is None or efeito.desfecho is None:
                raise ErroLivroComandos(
                    f"o comando {t.command_id} não tem desfecho decidido: "
                    "não há resultado que o servidor pudesse ter confirmado.")
        con.execute(
            "UPDATE tentativas SET estado = ?, fechada_em = ? "
            "WHERE command_id = ? AND claim_nonce = ? AND estado = 'recebida'",
            (estado, agora(), t.command_id, t.claim_nonce))
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise


def confirmar(con: sqlite3.Connection, t: Tentativa) -> None:
    """O 2xx do resultado desta entrega. Só uma entrega com desfecho
    decidido pode ser confirmada — um 2xx sem prova local é impossível."""
    _fechar(con, t, "confirmada")


def marcar_stale(con: sqlite3.Connection, t: Tentativa) -> None:
    """404/409: esta entrega morreu no control plane. Terminal e
    unidirecional; o efeito (e o desfecho dele) fica intocado — a próxima
    entrega do mesmo comando reenvia o desfecho, nunca reexecuta."""
    _fechar(con, t, "stale")
