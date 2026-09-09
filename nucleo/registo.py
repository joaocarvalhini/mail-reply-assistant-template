"""Registo local — SQLite.

Camada 2. O cursor vive aqui: apagar esta base faz o assistente
reprocessar tudo desde o início, e é essa a razão de as colunas novas
serem acrescentadas com ALTER TABLE em vez de a base ser recriada.
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from nucleo.custo import custo_estimado
from nucleo.taxonomia import ESTADOS_COMPROMISSO, TIPOS_COMPROMISSO
from nucleo.texto import agora, log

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
        """
    )
    existentes = {
        linha[1] for linha in con.execute("PRAGMA table_info(processados)")
    }
    for nome, tipo in COLUNAS_NOVAS:
        if nome not in existentes:
            con.execute(f"ALTER TABLE processados ADD COLUMN {nome} {tipo}")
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


def cursor_seguro(inicial: str, resultados: list[tuple[str, str]]) -> str:
    """Até onde o cursor pode avançar sem saltar uma mensagem por processar.

    `resultados` é (recebido, resultado) por mensagem, na ordem em que foram
    tratadas. O cursor avança até à última mensagem tratada antes da primeira
    que falhou, e nunca para lá dela.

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
        if resultado == "falhado":
            break
        if recebido > seguro:
            seguro = recebido
    return seguro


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
