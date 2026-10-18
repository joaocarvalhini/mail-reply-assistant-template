"""Registo local — SQLite.

Camada 2. O cursor vive aqui: apagar esta base faz o assistente
reprocessar tudo desde o início, e é essa a razão de as colunas novas
serem acrescentadas com ALTER TABLE em vez de a base ser recriada.
"""

from __future__ import annotations

import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from nucleo.custo import custo_estimado
from nucleo.taxonomia import ESTADOS_COMPROMISSO, TIPOS_COMPROMISSO
from nucleo.texto import agora, log
from nucleo.uri_sqlite import uri_so_leitura

if TYPE_CHECKING:
    from nucleo.config import Config

# ─────────────────────────────────────────────────────────────────────────────
# Registo local — SQLite
# ─────────────────────────────────────────────────────────────────────────────


# Colunas acrescentadas depois de já haver registos em produção. Cada uma é
# adicionada com ALTER TABLE se faltar, para uma base existente não ser perdida
# nem ter de ser recriada — o cursor vive na mesma base e apagá-la faria o
# assistente reprocessar tudo desde o início.
COLUNAS_NOVAS = (
    ("categoria", "TEXT"),
    ("lacuna_tema", "TEXT"),
    ("lacuna_em_falta", "TEXT"),
    ("por_responder", "TEXT"),
    ("confianca_encomenda", "TEXT"),
    ("dossie_tipo", "TEXT"),
    ("dossie_resumo", "TEXT"),
    ("dossie_validacao", "TEXT"),
    ("dossie_accao", "TEXT"),
    ("dossie_risco", "TEXT"),
    ("dossie_resposta", "TEXT"),
    ("dossie_link", "TEXT"),
    ("rascunho_id", "TEXT"),
    ("resultado_estado", "TEXT"),
    ("resultado_semelhanca", "REAL"),
    ("resultado_medido_em", "TEXT"),
    # Custo real por email (o que a API reportou em usage), para se poder
    # medir o efeito de uma alteração sem esperar pela fatura mensal.
    ("modelo", "TEXT"),
    # Quem serviu a chamada. O `modelo` sozinho não chega: o preço por milhão
    # de tokens é do par (fornecedor, modelo), e dois fornecedores podem servir
    # o mesmo nome de modelo a preços diferentes. Fica vazio nas linhas
    # anteriores a esta coluna e nas que nunca chegaram ao modelo.
    ("fornecedor_modelo", "TEXT"),
    ("tokens_entrada", "INTEGER"),
    ("tokens_saida", "INTEGER"),
    ("tokens_cache_escrita", "INTEGER"),
    ("tokens_cache_leitura", "INTEGER"),
    ("chamadas_modelo", "INTEGER"),
    ("custo_estimado", "REAL"),
    # Tempo gasto dentro da(s) chamada(s) ao modelo, em milissegundos. Só a
    # chamada, não a recolha de contexto que a antecede. Era a lacuna de
    # observabilidade mais óbvia: sabia-se o que cada email custava em
    # dinheiro mas não em tempo, e num sistema que corre de dois em dois
    # minutos com lotes de 25 isso decide se o lote cabe na janela.
    ("latencia_ms", "INTEGER"),
    # Guardado para se poder verificar que a etiqueta continua rara. Se a taxa
    # de "urgente" subir muito acima do que se via nos dados históricos (~2 por
    # semana), a etiqueta deixou de querer dizer alguma coisa e o prompt tem de
    # ser apertado -- ver a secção "A urgência".
    ("urgencia", "TEXT"),
    # Em que regime a instalação estava quando este email foi tratado --
    # "ensaio" ou "producao", da Config. Vem de uma variável de ambiente que
    # pode mudar a meio da vida da loja, e por isso tem de ficar na linha: a
    # base não guarda o histórico de quando é que o regime mudou. É o segundo
    # dado desta ronda que não se recupera depois.
    ("regime", "TEXT"),
    # Quando uma divergência entre o rascunho e o email enviado já foi olhada e
    # tratada. Sem isto, o aprender.py mostra as mesmas em todas as corridas,
    # muito depois de já terem virado regra, e a lista útil fica enterrada.
    ("revisto_em", "TEXT"),
)


def abrir_db(caminho: Path) -> sqlite3.Connection:
    # A base vive em estado/<loja>/, que pode ainda não existir numa
    # instalação acabada de montar. sqlite3.connect() não cria a pasta.
    caminho.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(caminho)
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, valor TEXT);
        CREATE TABLE IF NOT EXISTS processados (
            message_id      TEXT PRIMARY KEY,
            conversation_id TEXT,
            assunto         TEXT,
            acao            TEXT,
            motivo          TEXT,
            corpo           TEXT,
            em              TEXT
        );
        -- Um compromisso por (conversa, tipo): a loja pode prometer só um
        -- envio de substituição por caso, e a mensagem mais recente sobre esse
        -- tipo é que vale. Sobrevive fora da janela de mensagens do fio, que é
        -- o problema real que isto resolve — um cliente que volte a perguntar
        -- duas semanas depois não pode fazer o compromisso "desaparecer".
        CREATE TABLE IF NOT EXISTS compromissos (
            conversation_id TEXT NOT NULL,
            tipo            TEXT NOT NULL,
            descricao       TEXT,
            estado          TEXT,
            data_prometida  TEXT,
            atualizado_em   TEXT,
            PRIMARY KEY (conversation_id, tipo)
        );
        -- O que o modelo custou fora do caminho do email. A tabela
        -- `processados` guarda o custo de uma decisão sobre uma mensagem, e é
        -- por isso que tem o message_id como chave -- mas a maior parte das
        -- chamadas ao modelo desta instalação não são sobre mensagem nenhuma:
        -- o aquecimento da cache corre num temporizador de 20 em 20 minutos, o
        -- aprender.py compõe perguntas todas as noites, e as ferramentas de
        -- bancada gastam dolares por corrida.
        --
        -- Nada disso ficava gravado. A chave da API é da agência e a fatura é
        -- mensal e agregada: o custo real de uma loja não se reconstrói depois
        -- a partir de coisa nenhuma. Ou fica na linha no dia, ou não fica.
        --
        -- Uma linha por chamada, e não um contador acumulado: um contador
        -- responde "quanto" e nunca responde "quando", e é "quando" que diz se
        -- foi o aquecimento da noite ou uma corrida do eval.py.
        CREATE TABLE IF NOT EXISTS consumo (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            em                TEXT NOT NULL,
            -- Quem gastou: "aquecer", "eval", "aprender.perguntar", ... É o
            -- que separa o custo de produção do custo de desenvolvimento, e
            -- as duas coisas não se somam para responder à mesma pergunta.
            ferramenta        TEXT NOT NULL,
            fornecedor_modelo TEXT,
            modelo            TEXT,
            entrada           INTEGER,
            saida             INTEGER,
            cache_escrita     INTEGER,
            cache_leitura     INTEGER,
            chamadas          INTEGER,
            latencia_ms       INTEGER,
            custo_estimado    REAL,
            regime            TEXT,
            -- De onde veio esta chamada: "ferramenta" (o aquecimento, o
            -- eval, o aprender) ou "email" (uma chamada provocada por uma
            -- mensagem, que nao chegou a ter linha em `processados`).
            --
            -- Sem esta coluna, o custo de um email cuja resposta veio
            -- truncada era contado como custo de ferramenta: a chamada de
            -- email desaparecia da conta dos emails e aparecia na das
            -- ferramentas. Duas contas erradas em vez de uma.
            --
            -- NULL nas linhas anteriores a esta coluna, e por isso lidas
            -- como "ferramenta" -- que e o que todas eram.
            origem            TEXT
        );
        CREATE INDEX IF NOT EXISTS consumo_em ON consumo (em);
        -- A cópia local da lease de crédito de IA (BR-02, §3.19). É uma cópia
        -- OPERACIONAL e nunca a autoridade: guarda o que o control plane
        -- emitiu e o que foi gasto, e reconstrói-se. A verdade do que se gastou
        -- é o `consumo` (as linhas com reserva_id = lease_seq).
        --
        -- Estados: ativa | a_reportar | reportada | nao_reportavel. Só as duas
        -- primeiras são «vivas», e há no máximo uma viva de cada vez.
        -- `expira_em` está na forma toISOString do control plane
        -- (AAAA-MM-DDTHH:MM:SS.mmmZ), por isso compara-se como texto.
        CREATE TABLE IF NOT EXISTS lease_local (
            lease_seq       INTEGER PRIMARY KEY,
            montante_micros INTEGER NOT NULL,
            moeda           TEXT NOT NULL,
            expira_em       TEXT NOT NULL,
            recebida_em     TEXT NOT NULL,
            gasto_micros    INTEGER NOT NULL DEFAULT 0,
            em_voo_micros   INTEGER NOT NULL DEFAULT 0,
            renovar         INTEGER NOT NULL DEFAULT 0,
            estado          TEXT NOT NULL DEFAULT 'ativa',
            reportado_micros INTEGER,
            fechada_em      TEXT,
            motivo          TEXT
        );

        -- Uma linha por reserva EM VOO (uma por chamada ao modelo): é o que
        -- impede liquidar ou libertar duas vezes a MESMA reserva e comer o
        -- orçamento de outra do mesmo tamanho. O `reserva_id` do consumo
        -- continua a ser o lease_seq (a reserva da arquitetura, §3.19); esta
        -- tabela só dá identidade local a cada chamada. Nunca é autoridade.
        CREATE TABLE IF NOT EXISTS reserva_local (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            lease_seq    INTEGER NOT NULL,
            teto_micros  INTEGER NOT NULL,
            estado       TEXT NOT NULL DEFAULT 'em_voo',
            criada_em    TEXT NOT NULL,
            fechada_em   TEXT
        );
        """
    )
    existentes = {
        linha[1] for linha in con.execute("PRAGMA table_info(processados)")
    }
    for nome, tipo in COLUNAS_NOVAS:
        if nome not in existentes:
            con.execute(f"ALTER TABLE processados ADD COLUMN {nome} {tipo}")
    # O mesmo do lado do consumo, pela mesma razao: uma base que ja tenha a
    # tabela sem a coluna nao pode ser recriada.
    do_consumo = {linha[1] for linha in con.execute("PRAGMA table_info(consumo)")}
    if "origem" not in do_consumo:
        con.execute("ALTER TABLE consumo ADD COLUMN origem TEXT")
    # A ligação da chamada à lease (BR-02): o `lease_seq` que a reservou. NULL
    # nas linhas anteriores e nas das ferramentas e da Tripat3s, que não passam
    # por crédito -- as linhas antigas não se tocam.
    if "reserva_id" not in do_consumo:
        try:
            con.execute("ALTER TABLE consumo ADD COLUMN reserva_id INTEGER")
        except sqlite3.OperationalError as e:
            # Outro processo (o sincronizador e a passagem abrem a mesma base)
            # migrou-a entre o PRAGMA e o ALTER: a coluna já lá está, e é o que
            # se queria. Qualquer outro erro sobe.
            if "duplicate column name" not in str(e):
                raise
    con.execute(
        "CREATE INDEX IF NOT EXISTS consumo_reserva ON consumo (reserva_id)")
    con.commit()
    return con


def abrir_db_existente(caminho: Path) -> sqlite3.Connection:
    """Como o abrir_db(), mas recusa-se a criar uma base que não existia.

    É o que as ferramentas de leitura querem. As três que leem o registo --
    metricas.py, lacunas.py e manutencao.py -- usavam sqlite3.connect()
    diretamente, e isso tem dois defeitos de uma vez: cria um ficheiro
    assistente.db de 0 bytes só por se ter perguntado pelas métricas (e a
    seguir o manutencao.py já não avisa que não há base, porque passou a
    haver uma, vazia), e rebenta com "no such table: processados" em vez de
    dizer o que se passa.

    Existindo, passa pelo abrir_db() -- é ele que acrescenta as colunas em
    falta numa base antiga. Sem isso, uma ferramenta rebenta em qualquer
    instalação onde o assistente ainda não correu desde a última migração,
    que foi a razão de o aprender.py já o fazer.
    """
    if not caminho.is_file():
        sys.exit(
            f"Não encontrei a base em {caminho}.\n"
            "O assistente ainda não correu para esta loja, ou o LOJA_DIR "
            "aponta para outra."
        )
    return abrir_db(caminho)


def abrir_db_para_leitura(caminho: Path) -> sqlite3.Connection:
    """A base como está, sem lhe tocar. Nunca cria, nunca migra, nunca escreve.

    O `abrir_db()` faz três coisas que uma ferramenta de observação não pode
    fazer: cria o ficheiro se não existir, corre o DDL (CREATE TABLE IF NOT
    EXISTS, ALTER TABLE) e faz commit. São exatamente as certas para quem vai
    escrever, e todas erradas para quem só quer olhar -- um instantâneo que
    altera o que está a medir não é um instantâneo, e uma cópia de segurança
    aberta para inspeção deixava de ser igual ao original.

    `mode=ro` é do próprio SQLite: uma tentativa de escrita rebenta com
    "attempt to write a readonly database" em vez de passar despercebida.

    Quem lê por aqui tem de tolerar uma base mais antiga do que o código: sem
    o ALTER TABLE, uma coluna acrescentada depois pode não existir. Ver
    situacao.py, que trata cada secção do documento como podendo faltar.
    """
    if not caminho.is_file():
        sys.exit(f"Não encontrei a base em {caminho}.")
    return sqlite3.connect(uri_so_leitura(caminho), uri=True)


def cursor_atual(con: sqlite3.Connection) -> str:
    linha = con.execute("SELECT valor FROM meta WHERE chave = 'cursor'").fetchone()
    return linha[0] if linha else ""


def gravar_cursor(con: sqlite3.Connection, valor: str) -> None:
    con.execute(
        "INSERT INTO meta (chave, valor) VALUES ('cursor', ?) "
        "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
        (valor,),
    )
    con.commit()


def ler_meta(con: sqlite3.Connection, chave: str, omissao: str = "") -> str:
    """Versão genérica de cursor_atual(), para outras chaves da tabela meta
    que não sejam o cursor -- por agora só a data da última verificação de
    segurança (ver verificar_restricao_diaria())."""
    linha = con.execute("SELECT valor FROM meta WHERE chave = ?", (chave,)).fetchone()
    return linha[0] if linha else omissao


def gravar_meta(con: sqlite3.Connection, chave: str, valor: str) -> None:
    con.execute(
        "INSERT INTO meta (chave, valor) VALUES (?, ?) "
        "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
        (chave, valor),
    )
    con.commit()


# A visibilidade do crédito de IA (BR-03c), na mesma tabela `meta` do batimento
# e pela mesma razão: estado atual, um valor por chave, sem histórico.
#
#   credito-retidas           quantas mensagens a última passagem com retenção
#                             deixou retidas (0 depois de uma passagem boa)
#   credito-retidas-seguidas  passagens seguidas com mensagens retidas
#   credito-ultimo-motivo     o código da última recusa (credito.MOTIVOS ou
#                             reserva-indisponivel); nunca um valor
#   credito-retido-em         quando foi a última retenção
#
# Não entram em batimento(): o situacao/1 tem as chaves fechadas.
CHAVE_CREDITO_RETIDAS = "credito-retidas"
CHAVE_CREDITO_SEGUIDAS = "credito-retidas-seguidas"
CHAVE_CREDITO_MOTIVO = "credito-ultimo-motivo"
CHAVE_CREDITO_EM = "credito-retido-em"


def gravar_credito_retido(con: sqlite3.Connection, retidas: int, seguidas: int,
                          motivo: str | None = None) -> None:
    """Grava o estado da falta de crédito, numa só transação.

    `motivo` None não toca no último motivo nem na hora (a passagem boa que
    repõe os contadores a zero deixa dito qual foi a última causa).
    """
    pares = [(CHAVE_CREDITO_RETIDAS, str(retidas)),
             (CHAVE_CREDITO_SEGUIDAS, str(seguidas))]
    if motivo is not None:
        pares += [(CHAVE_CREDITO_MOTIVO, motivo), (CHAVE_CREDITO_EM, agora())]
    for chave, valor in pares:
        con.execute(
            "INSERT INTO meta (chave, valor) VALUES (?, ?) "
            "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
            (chave, valor),
        )
    con.commit()


def credito_retido(con: sqlite3.Connection) -> dict:
    """O que a última passagem deixou dito sobre a falta de crédito. Tudo a
    zero / "" numa loja sem o modo ou que nunca ficou sem crédito."""
    def inteiro(chave: str) -> int:
        valor = ler_meta(con, chave, "0")
        return int(valor) if valor.isdigit() else 0

    return {
        "retidas": inteiro(CHAVE_CREDITO_RETIDAS),
        "retidas_seguidas": inteiro(CHAVE_CREDITO_SEGUIDAS),
        "ultimo_motivo": ler_meta(con, CHAVE_CREDITO_MOTIVO),
        "retido_em": ler_meta(con, CHAVE_CREDITO_EM),
    }


# Os resultados de uma mensagem que NÃO ficou tratada e que a passagem seguinte
# tem de voltar a ver: «falhado» (o modelo não decidiu) e «sem-orcamento» (o
# crédito de IA não cobria a chamada, BR-03c). Nenhum deixa linha em
# `processados`, e é por isso que o cursor não pode passar por cima deles.
RESULTADOS_POR_TRATAR = ("falhado", "sem-orcamento")


def cursor_seguro(inicial: str, resultados: list[tuple[str, str]]) -> str:
    """Até onde o cursor pode avançar sem saltar uma mensagem por processar.

    `resultados` é (recebido, resultado) por mensagem, na ordem em que foram
    tratadas. O cursor avança até à última mensagem tratada antes da primeira
    que ficou por tratar (RESULTADOS_POR_TRATAR: falhou, ou ficou retida sem
    orçamento de IA), e nunca para lá dela.

    Sem isto, uma falha a meio de um lote perdia a mensagem em silêncio: o
    registar() de uma mensagem *posterior* empurrava o cursor para diante da
    falhada, e a passagem seguinte -- que só pede mensagens recebidas depois do
    cursor -- nunca mais a via. Ficava sem rascunho, sem categoria e sem
    registo, que é exatamente o "cliente perdido" que o eval.py conta e que
    todo o resto foi desenhado para tornar impossível.

    Reprocessar as que já correram bem não custa nada: ja_processado() apanha-as
    pelo Message-ID e devolve "repetido" sem chamar o modelo.
    """
    seguro = inicial
    for recebido, resultado in resultados:
        if resultado in RESULTADOS_POR_TRATAR:
            # O Graph pede `receivedDateTime gt cursor`: se uma mensagem JÁ
            # tratada partilha o instante desta, o cursor em `seguro` exclui-a
            # para sempre. Recua-se para um segundo antes (as já tratadas voltam
            # a ser vistas e o ja_processado() descarta-as), sem nunca ficar
            # abaixo do cursor inicial.
            if seguro >= recebido:
                seguro = max(inicial, _um_segundo_antes(recebido, inicial))
            break
        if recebido > seguro:
            seguro = recebido
    return seguro


def _um_segundo_antes(recebido: str, inicial: str) -> str:
    """O instante um segundo antes de `recebido`, no mesmo formato. Se o texto
    não é um instante ISO legível devolve o cursor inicial (o mais conservador)."""
    try:
        z = recebido.endswith("Z")
        quando = datetime.fromisoformat(recebido[:-1] + "+00:00" if z else recebido)
        antes = quando - timedelta(seconds=1)
        if z:
            return antes.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return antes.isoformat()
    except ValueError:
        return inicial


def ja_processado(con: sqlite3.Connection, message_id: str) -> bool:
    return (
        con.execute(
            "SELECT 1 FROM processados WHERE message_id = ?", (message_id,)
        ).fetchone()
        is not None
    )


def compromissos_do_fio(con: sqlite3.Connection, conversation_id: str) -> list[dict]:
    if not conversation_id:
        return []
    linhas = con.execute(
        "SELECT tipo, descricao, estado, data_prometida, atualizado_em "
        "FROM compromissos WHERE conversation_id = ? AND estado = 'pendente' "
        "ORDER BY atualizado_em DESC",
        (conversation_id,),
    ).fetchall()
    return [
        {"tipo": t, "descricao": d, "estado": e, "data": dt, "em": em}
        for t, d, e, dt, em in linhas
    ]


def resumir_compromissos(compromissos: list[dict]) -> str:
    if not compromissos:
        return ""
    linhas = []
    for c in compromissos:
        data = f", data prometida: {c['data']}" if c["data"] else ", sem data confirmada"
        linhas.append(
            f"- {c['tipo']}: {c['descricao']} (estado: {c['estado']}{data}, "
            f"registado em {c['em'][:10]})"
        )
    return "\n".join(linhas)


def gravar_compromisso(con: sqlite3.Connection, conversation_id: str, tipo: str,
                       descricao: str, estado: str, data_prometida: str) -> None:
    """Substitui o compromisso deste tipo nesta conversa pelo mais recente.

    Não é um histórico de tudo o que já foi prometido, é o estado atual: se a
    loja prometeu um reembolso e depois disse que já foi feito, o que importa
    ao próximo email é "concluído", não as duas mensagens.
    """
    if not conversation_id or tipo not in TIPOS_COMPROMISSO or tipo == "nenhum":
        return
    con.execute(
        "INSERT INTO compromissos (conversation_id, tipo, descricao, estado, "
        " data_prometida, atualizado_em) VALUES (?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(conversation_id, tipo) DO UPDATE SET "
        " descricao=excluded.descricao, estado=excluded.estado, "
        " data_prometida=excluded.data_prometida, atualizado_em=excluded.atualizado_em",
        (conversation_id, tipo, descricao,
         estado if estado in ESTADOS_COMPROMISSO else "desconhecido",
         data_prometida, agora()),
    )
    con.commit()


def registar(con: sqlite3.Connection, msg: dict, acao: str, motivo: str, corpo: str,
             categoria: str = "", lacuna_tema: str = "", lacuna_em_falta: str = "",
             confianca_encomenda: str = "", dossie_link: str = "",
             por_responder: str = "", rascunho_id: str = "",
             urgencia: str = "",
             modelo: str = "", fornecedor_modelo: str = "",
             regime: str = "", uso: dict | None = None) -> None:
    """Guarda a decisão. O corpo fica gravado para a medição de deriva.

    `rascunho_id` é o id do Graph devolvido por criar_rascunho() -- pelo seu
    próprio id, e não pela conversa, dá para verificar mais tarde, sem
    ambiguidade, se o rascunho foi enviado tal e qual, editado ou apagado.
    Ver medir_deriva.py --fechar-ciclo.

    As colunas vão nomeadas e não por posição: a tabela ganha colunas com o
    tempo, e um INSERT posicional passa a gravar valores na coluna errada sem
    dar erro.
    """
    u = uso or {}
    con.execute(
        "INSERT OR REPLACE INTO processados "
        "(message_id, conversation_id, assunto, acao, motivo, corpo, em, "
        " categoria, lacuna_tema, lacuna_em_falta, confianca_encomenda, "
        " dossie_link, por_responder, rascunho_id, "
        " modelo, fornecedor_modelo, tokens_entrada, tokens_saida, "
        " tokens_cache_escrita, tokens_cache_leitura, chamadas_modelo, "
        " custo_estimado, urgencia, "
        " latencia_ms, regime) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
        "        ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            msg["message_id"], msg["conversation_id"], msg["assunto"],
            acao, motivo, corpo, agora(),
            categoria, lacuna_tema, lacuna_em_falta, confianca_encomenda,
            dossie_link, por_responder, rascunho_id,
            modelo, fornecedor_modelo if modelo else "",
            u.get("entrada", 0), u.get("saida", 0),
            u.get("cache_escrita", 0), u.get("cache_leitura", 0),
            u.get("chamadas", 0),
            custo_estimado(fornecedor_modelo, modelo, u) if modelo else 0.0,
            urgencia, u.get("latencia_ms", 0), regime,
        ),
    )
    if msg["recebido"] > cursor_atual(con):
        gravar_cursor(con, msg["recebido"])
    con.commit()


# ─────────────────────────────────────────────────────────────────────────────
# O batimento
# ─────────────────────────────────────────────────────────────────────────────
#
# Uma passagem sem mensagens saía em `if not mensagens: return 0` sem escrever
# nada em lado nenhum. A consequência: uma loja parada há três dias e uma loja
# sem emails há três dias produziam exatamente o mesmo registo -- e a única
# pergunta que uma frota tem de saber responder é qual das duas é.
#
# Não se resolve a olhar para o systemd: o systemd sabe da unidade, não da
# loja, vive noutra máquina, e no Windows nem existe. O sítio onde a loja diz
# que está viva tem de ser o mesmo onde ela guarda tudo o resto.
#
# São chaves na tabela `meta` e não linhas numa tabela nova: é estado atual, um
# valor por chave, sobrescrito de dois em dois minutos. Um histórico de
# batimentos seria uma linha a cada dois minutos por loja, para responder a uma
# pergunta que ninguém faz.
CHAVE_ULTIMA_PASSAGEM = "ultima-passagem"
CHAVE_ESTADO_DA_PASSAGEM = "ultima-passagem-estado"
CHAVE_ULTIMA_DECISAO = "ultima-decisao"
CHAVE_ULTIMO_ERRO = "ultimo-erro"
CHAVE_ULTIMO_ERRO_EM = "ultimo-erro-em"


def gravar_batimento(con: sqlite3.Connection, estado: str, erro: str = "",
                     decidiu: bool = False) -> None:
    """Diz que esta passagem correu, e como acabou.

    `estado` é o que aconteceu -- "ok", "sem-mensagens", "erro-graph",
    "falhas", "arranque". `decidiu` marca a hora da última decisão a sério: uma
    loja pode estar viva e a saltar newsletters durante dias, e as duas coisas
    não se leem da mesma maneira.

    O último erro fica gravado com a hora, e **não é apagado por uma passagem
    boa**: uma avaria que se resolveu sozinha às três da manhã tem de continuar
    a ser visível de manhã. Quem a lê compara-a com a hora da última passagem.
    """
    gravar_meta(con, CHAVE_ULTIMA_PASSAGEM, agora())
    gravar_meta(con, CHAVE_ESTADO_DA_PASSAGEM, estado)
    if decidiu:
        gravar_meta(con, CHAVE_ULTIMA_DECISAO, agora())
    if erro:
        gravar_meta(con, CHAVE_ULTIMO_ERRO, erro[:300])
        gravar_meta(con, CHAVE_ULTIMO_ERRO_EM, agora())


def batimento(con: sqlite3.Connection) -> dict:
    """O que a última passagem deixou dito. Tudo "" numa loja que nunca correu."""
    return {
        "ultima_passagem": ler_meta(con, CHAVE_ULTIMA_PASSAGEM),
        "estado": ler_meta(con, CHAVE_ESTADO_DA_PASSAGEM),
        "ultima_decisao": ler_meta(con, CHAVE_ULTIMA_DECISAO),
        "ultimo_erro": ler_meta(con, CHAVE_ULTIMO_ERRO),
        "ultimo_erro_em": ler_meta(con, CHAVE_ULTIMO_ERRO_EM),
        "falhas_seguidas": int(ler_meta(con, "falhas_seguidas", "0") or 0),
    }


# A ferramenta da linha de `consumo` de uma decisão lida com sucesso quando o
# crédito de IA está ativo (BR-03c). Ver consumo_de_email().
FERRAMENTA_DECISAO = "email.decisao"


def registar_consumo(con: sqlite3.Connection, ferramenta: str, cfg: Config,
                     uso: dict, chamadas: int = 1,
                     origem: str = "ferramenta",
                     reserva_id: int | None = None) -> None:
    """Uma linha por chamada ao modelo que não é sobre uma mensagem.

    `reserva_id` liga a chamada à lease de crédito que a reservou (é o
    `lease_seq`, BR-02). None é o comportamento de sempre -- as ferramentas e
    a Tripat3s não passam por crédito. O gasto reportável de uma lease
    calcula-se por estas linhas: o `consumo` é a verdade medida.

    Recebe a Config e lê-lhe três campos -- o modelo, quem o serve e o regime.
    Não a importa em tempo de execução, para o módulo de armazenamento não
    passar a arrastar a configuração para o seu grafo de imports; é a mesma
    razão por que o custo_estimado() vive fora daqui.

    O custo é calculado agora, com a tabela de preços de hoje, mas os quatro
    contadores ficam gravados em cru ao lado dele: foi isso que permitiu, a
    03/09/2026, recalcular três dias de linhas quando se descobriu que a
    tabela tinha o preço antigo do Sonnet. Um custo sem os tokens que o
    produziram é um número que não se pode corrigir.
    """
    _inserir_consumo(con, ferramenta, cfg, uso, chamadas, origem, reserva_id)
    con.commit()


def _inserir_consumo(con: sqlite3.Connection, ferramenta: str, cfg: Config,
                     uso: dict, chamadas: int, origem: str,
                     reserva_id: int | None, custo: float | None = None) -> None:
    """A escrita de uma linha de `consumo`, SEM commit.

    Existe para a escrita poder entrar numa transação que é de quem chama: a
    passagem com crédito (BR-03c) grava o consumo e fecha a reserva na mesma
    transação (liquidar_com_consumo_na_lease). `custo` (dólares) None é o
    custo_estimado() do `uso`, como sempre; um valor explícito é para o que
    não tem `uso` (uma reserva assumida pelo teto).
    """
    con.execute(
        "INSERT INTO consumo (em, ferramenta, fornecedor_modelo, modelo, "
        " entrada, saida, cache_escrita, cache_leitura, chamadas, "
        " latencia_ms, custo_estimado, regime, origem, reserva_id) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            agora(), ferramenta, cfg.fornecedor_ia, cfg.modelo,
            uso.get("entrada", 0), uso.get("saida", 0),
            uso.get("cache_escrita", 0), uso.get("cache_leitura", 0),
            chamadas, uso.get("latencia_ms", 0),
            (custo if custo is not None
             else custo_estimado(cfg.fornecedor_ia, cfg.modelo, uso)),
            cfg.regime, origem, reserva_id,
        ),
    )


# ─────────────────────────────────────────────────────────────────────────────
# As consultas das ferramentas
# ─────────────────────────────────────────────────────────────────────────────
#
# Estavam espalhadas por sete módulos: o metricas.py, o lacunas.py, o
# manutencao.py, o medir_deriva.py, o aprender.py, o aquecer.py e o
# reprocessar.py escreviam SQL próprio contra a tabela `processados`.
#
# Não é arrumação: é o que decide o custo da mudança seguinte. Enquanto o SQL
# estiver em sete sítios, trocar o SQLite por outra coisa é uma caça pelo
# repositório; com ele todo aqui, é um módulo. E há um defeito real hoje --
# quem chamava sqlite3.connect() diretamente criava uma base de 0 bytes
# quando o LOJA_DIR estava errado, em vez de falhar (ver abrir_db_existente).
#
# Cada função devolve dados simples, e nenhuma imprime nem decide nada: o que
# se faz com as linhas continua a ser da ferramenta que as pediu.



def registar_consumo_se_houver_base(caminho: Path, ferramenta: str, cfg: Config,
                                    uso: dict, chamadas: int = 1) -> bool:
    """O mesmo, para quem não tem ligação aberta -- e **nunca cria a base**.

    As ferramentas de bancada (eval, verificar, verificar_kb) não abrem base
    nenhuma: leem a configuração, chamam o modelo e imprimem. Abri-la com o
    abrir_db() para gravar o consumo recriava o defeito que o
    abrir_db_existente() foi escrito para evitar -- um ficheiro de 0 bytes só
    por se ter perguntado uma coisa, e o CI a criar `estado/exemplo/` a cada
    corrida do eval.

    Sem base, não se grava e diz-se porquê. É a escolha certa: quem corre o
    eval numa máquina que não é o servidor da loja não está a medir o consumo
    dessa loja, está a experimentar o prompt.
    """
    if not caminho.is_file():
        log("consumo-nao-gravado", ferramenta=ferramenta,
            motivo=f"nao ha base em {caminho}")
        return False
    con = abrir_db(caminho)
    try:
        registar_consumo(con, ferramenta, cfg, uso, chamadas)
    finally:
        # Fecha-se, ao contrário do que as ferramentas fazem com a ligação
        # principal: esta é aberta para uma escrita e mais nada.
        con.close()
    return True


def _estado_da_tabela_consumo(con: sqlite3.Connection) -> tuple[bool, bool]:
    """(a tabela `consumo` existe, tem a coluna `origem`) -- nunca escreve.

    Duas leituras de esquema puras (`sqlite_master`, `PRAGMA table_info`), as
    únicas formas seguras de saber isto numa ligação `mode=ro`: uma base
    aberta para leitura não pode ser migrada, e por isso as funções que leem
    `consumo` não podem assumir a forma que o `abrir_db()` lhe daria.

    A tabela nasceu depois da Fase A (uma base ainda mais antiga não a tem
    nenhuma); a coluna `origem` nasceu depois da tabela, no mesmo commit que
    passou a escrever `origem='email'` -- por isso uma base sem a coluna
    nunca teve uma linha dessa origem, e não é preciso ler nenhuma para o
    saber.
    """
    existe = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='consumo'"
    ).fetchone() is not None
    if not existe:
        return False, False
    tem_origem = any(
        linha[1] == "origem" for linha in con.execute("PRAGMA table_info(consumo)")
    )
    return True, tem_origem


def consumo_por_ferramenta(con: sqlite3.Connection, desde: str = "") -> list[tuple]:
    """(ferramenta, chamadas, custo, entrada, saida, cache_escrita,
    cache_leitura) por ferramenta, da mais cara para a menos."""
    existe, tem_origem = _estado_da_tabela_consumo(con)
    if not existe:
        # Uma base sem a tabela nenhuma não tem consumo de ferramenta
        # nenhum registado -- não é uma falha, é a base a dizer a verdade
        # sobre o que tem.
        return []
    condicao, valores = _janela(desde)
    # Só o que é de ferramenta. Uma chamada provocada por um email continua a
    # ser consumo de email mesmo quando a resposta veio ilegível -- contá-la
    # aqui punha a conta das ferramentas artificialmente alta e a dos emails
    # artificialmente baixa, e as duas passavam a estar erradas.
    #
    # Sem a coluna `origem`, nenhuma linha pode ser de email -- ver a nota em
    # _estado_da_tabela_consumo() -- por isso o filtro nem é escrito: referir
    # uma coluna que não existe rebentava a consulta inteira, e com ela as
    # linhas de ferramenta que a base tem de verdade.
    filtro_origem = (
        " AND COALESCE(origem, 'ferramenta') != 'email' " if tem_origem else " "
    )
    return con.execute(
        f"SELECT ferramenta, COALESCE(SUM(chamadas), 0), "
        f"       COALESCE(SUM(custo_estimado), 0), COALESCE(SUM(entrada), 0), "
        f"       COALESCE(SUM(saida), 0), COALESCE(SUM(cache_escrita), 0), "
        f"       COALESCE(SUM(cache_leitura), 0) "
        f"FROM consumo WHERE {condicao}{filtro_origem}"
        f"GROUP BY ferramenta ORDER BY 3 DESC",
        valores,
    ).fetchall()


def ultimo_consumo(con: sqlite3.Connection, ferramenta: str = "") -> str:
    """Quando é que esta ferramenta gastou pela última vez. "" se nunca."""
    condicao, valores = ("ferramenta = ?", [ferramenta]) if ferramenta else ("1=1", [])
    linha = con.execute(
        f"SELECT em FROM consumo WHERE {condicao} ORDER BY em DESC LIMIT 1", valores
    ).fetchone()
    return linha[0] if linha else ""


def ultima_chamada_ao_modelo(con: sqlite3.Connection) -> str:
    """Quando é que um email chegou ao modelo pela última vez. "" se nunca.

    Conta as chamadas reais e os aquecimentos: as duas renovam o TTL da
    cache na mesma.
    """
    linha = con.execute(
        "SELECT em FROM processados WHERE chamadas_modelo > 0 "
        "ORDER BY em DESC LIMIT 1"
    ).fetchone()
    return linha[0] if linha else ""


def decisoes_com_acao(con: sqlite3.Connection, acao: str) -> list[tuple]:
    """(message_id, assunto, motivo) das decisões desta ação, das mais
    recentes para as mais antigas."""
    return con.execute(
        "SELECT message_id, assunto, motivo FROM processados "
        "WHERE acao = ? ORDER BY em DESC",
        (acao,),
    ).fetchall()


def _janela(desde: str) -> tuple[str, list]:
    """A condição de data partilhada pelas três consultas das métricas."""
    return ("em >= ?", [desde]) if desde else ("1=1", [])


def emails_processados(con: sqlite3.Connection, desde: str = "") -> list[tuple]:
    """(acao, categoria, urgencia, corpo) na janela pedida."""
    condicao, valores = _janela(desde)
    return con.execute(
        f"SELECT acao, categoria, urgencia, corpo FROM processados "
        f"WHERE {condicao} ORDER BY em",
        valores,
    ).fetchall()


def resultados_medidos(con: sqlite3.Connection, desde: str = "") -> list[tuple]:
    """O estado dos rascunhos cujo ciclo já foi fechado."""
    condicao, valores = _janela(desde)
    return con.execute(
        f"SELECT resultado_estado FROM processados "
        f"WHERE {condicao} AND COALESCE(resultado_estado, '') != '' "
        f"  AND resultado_estado != 'pendente'",
        valores,
    ).fetchall()


def custos_por_email(con: sqlite3.Connection, desde: str = "") -> list[tuple]:
    """Só os emails que chegaram ao modelo: os outros não custaram nada."""
    condicao, valores = _janela(desde)
    return con.execute(
        f"SELECT acao, custo_estimado, tokens_entrada, tokens_saida, "
        f"       tokens_cache_escrita, tokens_cache_leitura, chamadas_modelo, "
        f"       latencia_ms "
        f"FROM processados WHERE {condicao} AND COALESCE(chamadas_modelo, 0) > 0",
        valores,
    ).fetchall()


# ─────────────────────────────────────────────────────────────────────────────
# As contagens do instantâneo
# ─────────────────────────────────────────────────────────────────────────────
#
# O situacao.py precisa de números e não de linhas. As consultas que já existem
# devolvem o corpo dos emails, porque foram escritas para ferramentas que o
# mostram -- e puxar meses de correspondência do disco para contar quantas são
# é caro e desnecessário. Estas contam na base.


def contagem_por_acao(con: sqlite3.Connection, desde: str = "") -> dict[str, int]:
    condicao, valores = _janela(desde)
    return {
        (acao or "(vazio)"): n
        for acao, n in con.execute(
            f"SELECT acao, COUNT(*) FROM processados WHERE {condicao} GROUP BY acao",
            valores,
        )
    }


def contagem_de_resultados(con: sqlite3.Connection, desde: str = "") -> dict[str, int]:
    """Quantos rascunhos acabaram em cada estado. O fecho do ciclo, em números."""
    condicao, valores = _janela(desde)
    return {
        estado: n
        for estado, n in con.execute(
            f"SELECT resultado_estado, COUNT(*) FROM processados "
            f"WHERE {condicao} AND COALESCE(resultado_estado, '') != '' "
            f"GROUP BY resultado_estado",
            valores,
        )
    }


def contar_rascunhos_por_fechar(con: sqlite3.Connection) -> int:
    (quantos,) = con.execute(
        "SELECT COUNT(*) FROM processados WHERE rascunho_id != '' "
        "  AND COALESCE(resultado_estado, '') NOT IN "
        "      ('enviado-tal-e-qual', 'enviado-editado', 'apagado')"
    ).fetchone()
    return int(quantos)


def ultimo_fecho_de_ciclo(con: sqlite3.Connection) -> str:
    """Quando é que alguém (ou o temporizador) verificou o destino de um
    rascunho pela última vez. "" se nunca."""
    linha = con.execute(
        "SELECT MAX(resultado_medido_em) FROM processados "
        "WHERE COALESCE(resultado_medido_em, '') != ''"
    ).fetchone()
    return linha[0] or "" if linha else ""


def contar_divergencias(con: sqlite3.Connection, coluna_revisto: str) -> int:
    """Quantas edições do lojista ainda não foram olhadas."""
    (quantas,) = con.execute(
        f"SELECT COUNT(*) FROM processados WHERE corpo != '' "
        f"AND conversation_id != '' AND COALESCE({coluna_revisto}, '') = ''"
    ).fetchone()
    return int(quantas)


def consumo_de_email(con: sqlite3.Connection, desde: str = "") -> dict:
    """O que se gastou por causa de um email e não ficou numa linha de
    `processados`.

    Hoje há uma só origem para isto: uma resposta do modelo que veio truncada.
    A chamada foi paga, mas não houve decisão para gravar -- e a mensagem não
    pode ser marcada como processada, ou nunca mais era tentada.

    Fica na tabela `consumo`, com `origem='email'`, e é somado do lado dos
    emails. É o mínimo que não mente sobre a categoria: chamar-lhe ferramenta
    baixava a conta dos emails e subia a das ferramentas ao mesmo tempo.

    Uma base sem a tabela `consumo`, ou sem a coluna `origem`, nunca teve uma
    linha desta origem -- ver a nota em _estado_da_tabela_consumo(). Devolve
    zero, e é a verdade: não há nada para somar, não uma falha de leitura.

    **Fica de fora a ferramenta `email.decisao`** (BR-03c). Com o crédito de
    IA ativo, uma decisão lida com sucesso grava a sua linha de `consumo`
    (origem `email`, com a `reserva_id` da lease) para o gasto da lease ficar
    medido, mas o custo dessa decisão JÁ está em `processados` -- somá-lo aqui
    contava o mesmo email duas vezes em custo_dos_emails(). As outras linhas de
    origem `email` (resposta ilegível, falha paga, sem uso, reserva órfã) não
    têm linha em `processados` e contam como sempre.
    """
    existe, tem_origem = _estado_da_tabela_consumo(con)
    if not existe or not tem_origem:
        return {"custo": 0.0, "chamadas": 0, "cache_leitura": 0, "cache_escrita": 0}
    condicao, valores = _janela(desde)
    linha = con.execute(
        f"SELECT COALESCE(SUM(custo_estimado), 0), COALESCE(SUM(chamadas), 0), "
        f"       COALESCE(SUM(cache_leitura), 0), COALESCE(SUM(cache_escrita), 0) "
        f"FROM consumo WHERE {condicao} AND origem = 'email' "
        f"AND ferramenta != '{FERRAMENTA_DECISAO}'",
        valores,
    ).fetchone()
    custo, chamadas, leitura, escrita = linha
    return {"custo": float(custo), "chamadas": int(chamadas),
            "cache_leitura": int(leitura), "cache_escrita": int(escrita)}


def custo_dos_emails(con: sqlite3.Connection, desde: str = "") -> dict:
    """O que os emails custaram na janela, já somado.

    Duas parcelas, e a segunda é pequena e importante: as decisões gravadas em
    `processados`, mais as chamadas que um email provocou e cuja resposta não
    se conseguiu ler. As duas são custo de email.
    """
    condicao, valores = _janela(desde)
    linha = con.execute(
        f"SELECT COUNT(*), COALESCE(SUM(custo_estimado), 0), "
        f"       COALESCE(SUM(chamadas_modelo), 0), "
        f"       COALESCE(SUM(tokens_cache_leitura), 0), "
        f"       COALESCE(SUM(tokens_cache_escrita), 0) "
        f"FROM processados WHERE {condicao} AND COALESCE(chamadas_modelo, 0) > 0",
        valores,
    ).fetchone()
    emails, custo, chamadas, leitura, escrita = linha
    ilegiveis = consumo_de_email(con, desde)
    return {
        "emails": int(emails),
        "custo": float(custo) + ilegiveis["custo"],
        "chamadas": int(chamadas) + ilegiveis["chamadas"],
        "cache_leitura": int(leitura) + ilegiveis["cache_leitura"],
        "cache_escrita": int(escrita) + ilegiveis["cache_escrita"],
        # À parte, porque não é a mesma coisa: um email cuja resposta se leu e
        # um cuja resposta se perdeu contam os dois para o custo, e só o
        # primeiro conta para o que o assistente fez.
        "chamadas_sem_decisao": ilegiveis["chamadas"],
    }


def escalacoes_por_categoria(con: sqlite3.Connection) -> list[tuple]:
    """(categoria, quantas), da mais frequente para a menos. As anteriores à
    taxonomia aparecem como "(sem categoria)"."""
    return con.execute(
        "SELECT COALESCE(NULLIF(categoria,''),'(sem categoria)'), COUNT(*) "
        "FROM processados WHERE acao='escalar' GROUP BY 1 ORDER BY 2 DESC"
    ).fetchall()


def lacunas_registadas(con: sqlite3.Connection) -> list[tuple]:
    """(tema, em falta, assunto, quando) das lacunas de conhecimento."""
    return con.execute(
        "SELECT lacuna_tema, lacuna_em_falta, assunto, em FROM processados "
        "WHERE categoria='LACUNA_DE_CONHECIMENTO' AND COALESCE(lacuna_tema,'') != '' "
        "ORDER BY em DESC"
    ).fetchall()


def corpos_gravados(con: sqlite3.Connection, acoes: tuple[str, ...]) -> list[tuple]:
    """(message_id, assunto, corpo) do que a IA escreveu, para comparar com o
    que acabou por ser enviado."""
    marcas = ", ".join("?" for _ in acoes)
    return con.execute(
        f"SELECT message_id, assunto, corpo FROM processados "
        f"WHERE acao IN ({marcas}) AND corpo != '' AND conversation_id != '' "
        f"ORDER BY em DESC",
        acoes,
    ).fetchall()


def casos_processados(con: sqlite3.Connection, acoes: tuple[str, ...]) -> list[tuple]:
    """(message_id, assunto) dos emails tratados com estas ações."""
    marcas = ", ".join("?" for _ in acoes)
    return con.execute(
        f"SELECT message_id, assunto FROM processados "
        f"WHERE acao IN ({marcas}) AND conversation_id != '' ORDER BY em DESC",
        acoes,
    ).fetchall()


def rascunhos_por_fechar(con: sqlite3.Connection) -> list[tuple]:
    """(message_id, corpo, rascunho_id) dos rascunhos cujo destino ainda não
    foi verificado."""
    return con.execute(
        "SELECT message_id, corpo, rascunho_id FROM processados "
        "WHERE rascunho_id != '' "
        "  AND COALESCE(resultado_estado, '') NOT IN "
        "      ('enviado-tal-e-qual', 'enviado-editado', 'apagado') "
        "ORDER BY em DESC"
    ).fetchall()


def gravar_resultado(con: sqlite3.Connection, message_id: str, estado: str,
                     semelhanca: float) -> None:
    """O que aconteceu ao rascunho: enviado tal e qual, editado, ou apagado."""
    con.execute(
        "UPDATE processados SET resultado_estado = ?, resultado_semelhanca = ?, "
        "resultado_medido_em = ? WHERE message_id = ?",
        (estado, semelhanca, agora(), message_id),
    )


def divergencias(con: sqlite3.Connection, coluna_revisto: str,
                 tudo: bool) -> list[tuple]:
    """(message_id, assunto, acao, corpo) do que tem corpo gravado e fio.

    `tudo=False` deixa de fora o que já foi olhado e tratado -- sem isso, o
    aprender.py mostra as mesmas divergências em todas as corridas, muito
    depois de já terem virado regra.
    """
    condicao = "" if tudo else f" AND COALESCE({coluna_revisto}, '') = ''"
    return con.execute(
        "SELECT message_id, assunto, acao, corpo FROM processados "
        f"WHERE corpo != '' AND conversation_id != ''{condicao} ORDER BY em DESC"
    ).fetchall()


def marcar_revisto(con: sqlite3.Connection, coluna_revisto: str,
                   message_id: str) -> bool:
    """Diz que esta divergência já foi olhada. False se a linha não existe."""
    cur = con.execute(
        f"UPDATE processados SET {coluna_revisto} = ? WHERE message_id = ?",
        (agora(), message_id),
    )
    con.commit()
    return cur.rowcount > 0


def contar_por_purgar(con: sqlite3.Connection, colunas: tuple[str, ...],
                      limite: str) -> int:
    """Quantas linhas anteriores a `limite` ainda têm texto livre gravado.

    Serve também a simulação, que abre a base só para leitura e por isso a
    pode encontrar anterior à migração que acrescentou uma destas colunas.
    Uma coluna que não existe não tem texto: não conta, em vez de rebentar
    com "no such column".
    """
    existentes = {
        linha[1] for linha in con.execute("PRAGMA table_info(processados)")
    }
    colunas = tuple(c for c in colunas if c in existentes)
    if not colunas:
        return 0
    (quantas,) = con.execute(
        f"SELECT COUNT(*) FROM processados WHERE {_condicao_de_purga(colunas)}",
        (limite,),
    ).fetchone()
    return int(quantas)


def purgar_texto_livre(con: sqlite3.Connection, colunas: tuple[str, ...],
                       limite: str) -> None:
    """Esvazia essas colunas e devolve o espaço ao disco.

    O VACUUM vem a seguir de propósito: sem ele o ficheiro não encolhe, e o
    ponto da purga é tanto não guardar texto de clientes como o tamanho.
    """
    con.execute(
        f"UPDATE processados SET {', '.join(f'{c} = NULL' for c in colunas)} "
        f"WHERE {_condicao_de_purga(colunas)}",
        (limite,),
    )
    con.commit()
    con.execute("VACUUM")


def _condicao_de_purga(colunas: tuple[str, ...]) -> str:
    return ("em < ? AND ("
            + " OR ".join(f"COALESCE({c},'') != ''" for c in colunas)
            + ")")


def copiar_base(origem: Path, destino: Path) -> None:
    """Uma cópia de segurança consistente, com a base a ser usada.

    O .backup() do sqlite3 e não um copy do ficheiro: uma escrita a meio da
    cópia dava um ficheiro corrompido, e a passagem corre de dois em dois
    minutos. A origem abre em modo de leitura para a cópia nunca poder
    alterar o que está a copiar.
    """
    fonte = sqlite3.connect(uri_so_leitura(origem), uri=True)
    try:
        alvo = sqlite3.connect(destino)
        try:
            fonte.backup(alvo)
        finally:
            alvo.close()
    finally:
        fonte.close()


def gravar_rascunho_id(con: sqlite3.Connection, message_id: str, rascunho_id: str) -> None:
    """Só usado no ramo 'escalar', onde o rascunho da resposta sugerida é
    criado depois de registar() já ter corrido -- um UPDATE pequeno em vez de
    reordenar as escritas, para não perder a garantia de que o registo fica
    gravado mesmo que a criação do rascunho falhe a seguir."""
    con.execute(
        "UPDATE processados SET rascunho_id = ? WHERE message_id = ?",
        (rascunho_id, message_id),
    )
    con.commit()


# ─────────────────────────────────────────────────────────────────────────────
# A cópia local da lease de crédito (BR-02, §3.19)
# ─────────────────────────────────────────────────────────────────────────────
#
# Primitivas, e nenhuma decide política: quem decide o que fazer com um motivo
# ou com um estado é o nucleo/credito.py. Aqui vive só o SQL.
#
# A cópia NUNCA é a autoridade -- guarda o que o control plane emitiu e o que
# foi gasto, e reconstrói-se. Duas garantias, ambas do SQLite e não do Python:
#
# - cada mudança é uma escrita condicional dentro de uma transação imediata
#   (BEGIN IMMEDIATE): a guarda e a escrita são o mesmo passo, nunca
#   «ler e depois escrever». Dois processos (a passagem e o sincronizador) ou
#   duas threads nunca excedem a lease;
# - há no máximo uma lease viva (ativa ou a_reportar), e o lease_seq só cresce.

ESTADOS_VIVOS = ("ativa", "a_reportar")
ESTADOS_FINAIS = ("reportada", "nao_reportavel")
COLUNAS_LEASE = (
    "lease_seq", "montante_micros", "moeda", "expira_em", "recebida_em",
    "gasto_micros", "em_voo_micros", "renovar", "estado", "reportado_micros",
    "fechada_em", "motivo",
)


@contextmanager
def _imediata(con: sqlite3.Connection) -> Iterator[None]:
    """Uma transação de escrita tomada à cabeça (BEGIN IMMEDIATE).

    É o ponto de série das primitivas da lease: quem a toma primeiro escreve,
    os outros esperam pelo busy_timeout da ligação e, se não chegar, levantam
    sqlite3.OperationalError sem terem escrito nada. Recusa uma transação já
    aberta -- no modo legado do sqlite3 um BEGIN explícito só faz sentido sem
    ela, e misturar duas desfazia a atomicidade que isto existe para dar.
    Qualquer exceção desfaz tudo.
    """
    if con.in_transaction:
        raise sqlite3.ProgrammingError("há uma transação aberta na ligação")
    con.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        con.rollback()
        raise
    else:
        con.commit()


def lease_local_viva(con: sqlite3.Connection) -> dict | None:
    """A lease viva (ativa ou a_reportar) como dicionário, ou None."""
    linhas = con.execute(
        f"SELECT {', '.join(COLUNAS_LEASE)} FROM lease_local "
        "WHERE estado IN ('ativa', 'a_reportar') "
        "ORDER BY lease_seq DESC LIMIT 1"
    ).fetchall()
    return dict(zip(COLUNAS_LEASE, linhas[0])) if linhas else None


def guardar_lease_local(con: sqlite3.Connection, lease_seq: int,
                        montante_micros: int, moeda: str, expira_em: str,
                        recebida_em: str) -> bool:
    """Guarda a lease emitida pelo control plane. False se não ficou.

    Uma só escrita condicional: só entra se NÃO há lease viva e se o
    `lease_seq` é maior do que todos os já vistos -- uma lease repetida ou
    mais velha do que uma já fechada não ressuscita.
    """
    with _imediata(con):
        cur = con.execute(
            "INSERT INTO lease_local "
            "(lease_seq, montante_micros, moeda, expira_em, recebida_em) "
            "SELECT ?, ?, ?, ?, ? "
            "WHERE NOT EXISTS (SELECT 1 FROM lease_local "
            "                  WHERE estado IN ('ativa', 'a_reportar')) "
            "  AND ? > COALESCE((SELECT MAX(lease_seq) FROM lease_local), 0)",
            (lease_seq, montante_micros, moeda, expira_em, recebida_em,
             lease_seq),
        )
        return cur.rowcount == 1


def reservar_na_lease(con: sqlite3.Connection, teto: int,
                      agora_iso: str) -> tuple[int | None, str, int | None]:
    """Reserva `teto` micros na lease ativa. (lease_seq, "", id_local) ou
    (None, motivo, None). O `id_local` é a identidade desta reserva em
    `reserva_local`, gravada na MESMA transação que soma ao que está em voo.

    A guarda e a escrita são a mesma instrução: só soma ao que está em voo se
    a lease está ativa, não expirou e `montante - gasto - em_voo` cobre o
    teto. Os motivos de recusa são diagnosticados DEPOIS, dentro da mesma
    transação: sem-lease, lease-expirada ou sem-orcamento (que marca a lease
    para renovar).
    """
    with _imediata(con):
        cur = con.execute(
            "UPDATE lease_local SET em_voo_micros = em_voo_micros + ? "
            "WHERE estado = 'ativa' AND expira_em > ? "
            "  AND montante_micros - gasto_micros - em_voo_micros >= ?",
            (teto, agora_iso, teto),
        )
        if cur.rowcount > 0:
            linha = con.execute(
                "SELECT lease_seq FROM lease_local WHERE estado = 'ativa' "
                "ORDER BY lease_seq DESC LIMIT 1"
            ).fetchone()
            id_local = con.execute(
                "INSERT INTO reserva_local (lease_seq, teto_micros, estado, criada_em) "
                "VALUES (?, ?, 'em_voo', ?)",
                (int(linha[0]), teto, agora_iso),
            ).lastrowid
            return int(linha[0]), "", int(id_local)
        linha = con.execute(
            "SELECT expira_em FROM lease_local WHERE estado = 'ativa' "
            "ORDER BY lease_seq DESC LIMIT 1"
        ).fetchone()
        if linha is None:
            return None, "sem-lease", None
        if linha[0] <= agora_iso:
            return None, "lease-expirada", None
        con.execute("UPDATE lease_local SET renovar = 1 WHERE estado = 'ativa'")
        return None, "sem-orcamento", None


_FECHO_LOCAL = "strftime('%Y-%m-%dT%H:%M:%fZ', 'now')"


def _fechar_reserva_local(con: sqlite3.Connection, id_local: int, lease_seq: int,
                          teto: int, estado: str) -> bool:
    """Fecha UMA reserva em voo (a escrita condicional é a prova): False se já
    não estava em voo, ou se o `id_local`, a lease ou o teto não são os dela."""
    cur = con.execute(
        f"UPDATE reserva_local SET estado = ?, fechada_em = {_FECHO_LOCAL} "
        "WHERE id = ? AND lease_seq = ? AND teto_micros = ? AND estado = 'em_voo'",
        (estado, id_local, lease_seq, teto),
    )
    return cur.rowcount == 1


def liquidar_na_lease(con: sqlite3.Connection, lease_seq: int, teto: int,
                      real: int, id_local: int) -> bool:
    """Troca a reserva de `teto` pelo gasto `real` -- mesmo acima do teto.

    Só se ainda há `teto` em voo (escrita condicional): uma segunda
    liquidação da mesma reserva não encontra nada e devolve False. Um custo
    real acima do reservado fica registado -- o passado não se nega -- e
    fecha o orçamento.
    """
    with _imediata(con):
        if not _fechar_reserva_local(con, id_local, lease_seq, teto, "liquidada"):
            return False
        cur = con.execute(
            "UPDATE lease_local SET em_voo_micros = em_voo_micros - ?, "
            "gasto_micros = gasto_micros + ? "
            "WHERE lease_seq = ? AND em_voo_micros >= ?",
            (teto, real, lease_seq, teto),
        )
        return cur.rowcount == 1


def libertar_na_lease(con: sqlite3.Connection, lease_seq: int,
                      teto: int, id_local: int) -> bool:
    """Devolve a reserva (falha ou cancelamento: nada foi gasto)."""
    with _imediata(con):
        if not _fechar_reserva_local(con, id_local, lease_seq, teto, "libertada"):
            return False
        cur = con.execute(
            "UPDATE lease_local SET em_voo_micros = em_voo_micros - ? "
            "WHERE lease_seq = ? AND em_voo_micros >= ?",
            (teto, lease_seq, teto),
        )
        return cur.rowcount == 1


def liquidar_com_consumo_na_lease(
        con: sqlite3.Connection, lease_seq: int, teto: int, real: int,
        id_local: int, ferramenta: str, cfg: Config, uso: dict, chamadas: int,
        custo: float | None = None) -> bool:
    """Fecha a reserva E grava o consumo, na MESMA transação (BEGIN IMMEDIATE).

    É o que a arquitetura exige (§3.19): ou ficam as duas coisas -- a reserva
    liquidada pelo custo real, a lease com o gasto somado e a linha de
    `consumo` com `reserva_id = lease_seq` -- ou nenhuma. Um crash a meio nunca
    deixa consumo medido com a reserva por fechar, nem a reserva fechada sem o
    consumo que o reporte da lease vai medir.

    False, sem escrever nada, se a reserva já não estava em voo (a segunda
    liquidação da mesma reserva não duplica o gasto nem o consumo). Se a lease
    não tem `teto` em voo -- o que contradiz a reserva acabada de fechar -- é
    uma inconsistência da cópia: levanta sqlite3.IntegrityError e desfaz tudo,
    a reserva incluída. Uma exceção em qualquer ponto desfaz tudo.

    `custo` (dólares) é para o consumo sem `uso` (assumido pelo teto): ver
    _inserir_consumo().
    """
    with _imediata(con):
        if not _fechar_reserva_local(con, id_local, lease_seq, teto, "liquidada"):
            return False
        cur = con.execute(
            "UPDATE lease_local SET em_voo_micros = em_voo_micros - ?, "
            "gasto_micros = gasto_micros + ? "
            "WHERE lease_seq = ? AND em_voo_micros >= ?",
            (teto, real, lease_seq, teto),
        )
        if cur.rowcount != 1:
            raise sqlite3.IntegrityError("a lease não tinha a reserva em voo")
        _inserir_consumo(con, ferramenta, cfg, uso, chamadas, "email",
                         lease_seq, custo)
        return True


def reservas_em_voo_antes(con: sqlite3.Connection,
                          limite_iso: str) -> list[tuple[int, int, int]]:
    """(id, lease_seq, teto_micros) das reservas AINDA em voo criadas antes de
    `limite_iso` (a forma toISOString, comparada como texto): as que um
    processo que morreu deixou para trás. Só lê."""
    return [(int(i), int(s), int(t)) for i, s, t in con.execute(
        "SELECT id, lease_seq, teto_micros FROM reserva_local "
        "WHERE estado = 'em_voo' AND criada_em < ? ORDER BY id",
        (limite_iso,),
    ).fetchall()]


def custos_da_lease(con: sqlite3.Connection,
                    lease_seq: int) -> list[tuple[str | None, str | None, float | None]]:
    """(fornecedor_modelo, modelo, custo_estimado) das chamadas desta lease,
    pela ordem em que foram gravadas. É a verdade medida do que se gastou."""
    return con.execute(
        "SELECT fornecedor_modelo, modelo, custo_estimado FROM consumo "
        "WHERE reserva_id = ? ORDER BY id",
        (lease_seq,),
    ).fetchall()


def congelar_reporte(con: sqlite3.Connection, lease_seq: int, corte_iso: str,
                     para_micros: Callable[[list], int]) -> bool:
    """Passa a lease ativa a a_reportar, com o valor a reportar CONGELADO.

    Só congela se não há nada em voo, ou se a lease expirou antes de
    `corte_iso` (uma reserva perdida não segura o reporte para sempre). O
    valor sai de `para_micros(linhas)` sobre o consumo medido, dentro da
    mesma transação: o que se reporta é o que ficou gravado, e um reenvio
    depois de rede ou 5xx leva exatamente o mesmo valor.
    """
    with _imediata(con):
        linha = con.execute(
            "SELECT 1 FROM lease_local WHERE lease_seq = ? AND estado = 'ativa' "
            "  AND (em_voo_micros = 0 OR expira_em <= ?)",
            (lease_seq, corte_iso),
        ).fetchone()
        if linha is None:
            return False
        micros = para_micros(custos_da_lease(con, lease_seq))
        # Com uma reserva ainda em voo (uma órfã que a passagem não recuperou a
        # tempo) o gasto é desconhecido: o consumo medido pode ficar abaixo do
        # real. Reporta-se o montante da lease -- o pior caso, que é o que o
        # servidor cobraria de qualquer forma -- e nunca menos do que se gastou.
        em_voo, montante = con.execute(
            "SELECT em_voo_micros, montante_micros FROM lease_local WHERE lease_seq = ?",
            (lease_seq,),
        ).fetchone()
        if em_voo > 0:
            micros = max(micros, montante)
        cur = con.execute(
            "UPDATE lease_local SET estado = 'a_reportar', reportado_micros = ? "
            "WHERE lease_seq = ? AND estado = 'ativa'",
            (micros, lease_seq),
        )
        return cur.rowcount == 1


def fechar_lease_local(con: sqlite3.Connection, lease_seq: int,
                       estado_final: str, motivo: str, agora_iso: str) -> bool:
    """Fecha uma lease a_reportar como reportada ou nao_reportavel.

    O consumo medido nunca se apaga: fechar só muda o estado da cópia.
    """
    if estado_final not in ESTADOS_FINAIS:
        raise ValueError("estado final fora do vocabulário")
    with _imediata(con):
        cur = con.execute(
            "UPDATE lease_local SET estado = ?, motivo = ?, fechada_em = ? "
            "WHERE lease_seq = ? AND estado = 'a_reportar'",
            (estado_final, motivo, agora_iso, lease_seq),
        )
        return cur.rowcount == 1
