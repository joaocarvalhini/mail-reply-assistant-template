"""A passagem: uma volta à caixa, do email à decisão gravada.

Camada 4, a raiz de composição. É o único módulo que precisa do correio e
do comércio ao mesmo tempo, e é por isso que não vive dentro do núcleo --
se vivesse, o núcleo deixava de servir para outro fornecedor.

O processar() já recebia o graph e o shopify por parâmetro antes desta
separação existir. Foi essa injeção, feita por outra razão, que tornou
esta divisão possível sem tocar em nenhum corpo de função.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import sqlite3
import sys
from collections.abc import Callable, Mapping
from datetime import datetime, timezone

from comercio import DUBLES as DUBLES_DE_COMERCIO, PLATAFORMAS, criar as criar_comercio
from comercio.shopify import (
    Correspondencia,
    extrair_numero_encomenda,
    extrair_numeros_encomenda,
    resolver_encomenda,
    resumir_encomenda,
)
from correio import DUBLES as DUBLES_DE_CORREIO, FORNECEDORES, criar as criar_correio
from correio.outlook import resumir_historico
from ia import DUBLES as DUBLES_DE_IA, FORNECEDORES_DE_IA, criar as criar_modelo
from nucleo.protocolos import Comercio, Correio, MensagemNaoEncontrada
from nucleo.anexos import (
    _TAMANHO_MAX_ANEXO,
    nota_anexos_ignorados,
    selecionar_anexos_de_imagem,
)
from nucleo import credito
from nucleo.config import Config, carregar_config
from nucleo.esquemas import ESQUEMA_NUCLEO
from nucleo.modelo import MAX_TOKENS, RespostaIlegivel, decidir
from nucleo.pausa import sair_se_pausada
from nucleo.prompt import construir_prompt
from nucleo.registo import (
    CHAVE_CREDITO_SEGUIDAS,
    abrir_db,
    batimento,
    compromissos_do_fio,
    cursor_atual,
    cursor_seguro,
    gravar_batimento,
    gravar_compromisso,
    gravar_credito_retido,
    gravar_cursor,
    gravar_meta,
    gravar_rascunho_id,
    ja_processado,
    ler_meta,
    registar,
    registar_consumo,
    resumir_compromissos,
)
from nucleo.taxonomia import ETIQUETA_URGENTE, etiquetas
from nucleo.texto import agora, log, para_html, saida_utf8
from nucleo.triagem import (
    carregar_blocklist,
    desembrulhar_formularios,
    triar,
    triar_cabecalhos,
)

# ─────────────────────────────────────────────────────────────────────────────
# Passagem
# ─────────────────────────────────────────────────────────────────────────────


def confirmar_costuras(cfg: Config) -> None:
    """Os três nomes configurados existem? Antes de tudo o resto.

    As fábricas já recusam um nome que não conheçam, mas só são chamadas
    quando há trabalho: o `criar_comercio` e o `criar_modelo` vinham depois
    do `if not mensagens: return 0`, e o `criar_correio` depois do arranque
    de cursor vazio. Uma instalação com PLATAFORMA ou FORNECEDOR_IA mal
    escritos passava dias a correr de dois em dois minutos, a sair com
    código 0 e a parecer saudável -- e falhava no primeiro email a sério,
    que é o pior momento possível para descobrir um erro de instalação.

    Responde a duas perguntas, e a segunda é do mesmo feitio: **um dublê está
    escolhido numa instalação que não está em simulação?** Um dublê não fala
    com ninguém -- não lê caixa nenhuma, não consulta encomendas, não chama
    modelo nenhum. Escolhido a sério, dava um assistente que corre de dois em
    dois minutos, sai com código 0 e parece saudável enquanto não responde a
    um único cliente. É a mesma falha silenciosa que a primeira pergunta
    existe para apanhar, e apanha-se no mesmo sítio.

    A pergunta é aqui e não nas fábricas de propósito: o criar_comercio e o
    criar_modelo só são chamados quando há trabalho, e uma instalação assim
    passaria dias sem nada o assinalar.

    Só consulta os três registos. Não constrói adaptadores, não abre
    ligação nenhuma, não lê o disco: é uma pergunta a três dicionários, e
    pode correr antes de tudo.
    """
    for variavel, escolhido, conhecidos, dubles in (
        ("FORNECEDOR", cfg.fornecedor, FORNECEDORES, DUBLES_DE_CORREIO),
        ("PLATAFORMA", cfg.plataforma, PLATAFORMAS, DUBLES_DE_COMERCIO),
        ("FORNECEDOR_IA", cfg.fornecedor_ia, FORNECEDORES_DE_IA, DUBLES_DE_IA),
    ):
        if escolhido not in conhecidos:
            sys.exit(
                f"{variavel}={escolhido!r} não existe. "
                f"Conhecidos: {', '.join(sorted(conhecidos))}."
            )
        if escolhido in dubles and not cfg.dry_run:
            sys.exit(
                f"{variavel}={escolhido!r} é um dublê de ensaio: não lê caixa "
                "nenhuma, não consulta encomendas e não chama modelo nenhum.\n"
                "Uma instalação assim com DRY_RUN=false corria a parecer "
                "saudável sem responder a um único cliente.\n"
                "Ou ponha DRY_RUN=true, ou escolha um adaptador a sério: "
                f"{', '.join(sorted(set(conhecidos) - dubles))}."
            )


# ─────────────────────────────────────────────────────────────────────────────
# O crédito de IA na passagem (BR-03c)
# ─────────────────────────────────────────────────────────────────────────────
#
# Só existe com `cfg.credito_ia`. O fluxo, por email que chega ao modelo:
#
#     estimar o teto -> reservar -> UMA chamada -> liquidar (com o consumo) | libertar
#
# Sem o modo, nada disto corre e processar() é o que era. O desenho completo, a
# estimativa e as decisões normativas estão em nucleo/credito.py.


def _agora_utc() -> datetime:
    """O relógio da passagem para o crédito. Função de módulo, e não um
    `datetime.now` solto, para os testes o substituírem."""
    return datetime.now(timezone.utc)


class _ContaDoCredito:
    """O que a passagem viu do crédito: quantas reservas obteve e os códigos
    dos motivos por que reteve emails. Preenchida por processar(); lida por
    _passagem() para o estado, o batimento e a meta. Só códigos, nunca valores."""

    def __init__(self) -> None:
        self.reservas = 0
        self.motivos: list[str] = []


class _UmaChamada:
    """Embrulha o cliente do modelo para uma reserva cobrir UMA chamada.

    A reserva é do teto de uma chamada: uma segunda `responder()` levantaria
    RuntimeError em vez de gastar sem cobertura. Regista se a chamada saiu
    (`chamou`) e o que o fornecedor reportou (`gasto`, None até a chamada
    devolver) -- é o que decide, numa falha, se a reserva se liberta ou se
    liquida. Só decidir() a usa.
    """

    def __init__(self, cliente: object) -> None:
        self._cliente = cliente
        self.chamou = False
        self.gasto: dict | None = None

    def responder(self, **kwargs: object) -> tuple[str, dict]:
        if self.chamou:
            raise RuntimeError("uma reserva cobre uma só chamada ao modelo")
        self.chamou = True
        texto, gasto = self._cliente.responder(**kwargs)  # type: ignore[attr-defined]
        self.gasto = dict(gasto)
        return texto, gasto


def _reservar(con: sqlite3.Connection, cfg: Config, textos: tuple[str, ...],
              imagens: int, agora: datetime) -> tuple[credito.Reserva | None, str]:
    """(reserva, "") ou (None, motivo). O teto vem de uma estimativa CONSERVADORA
    da entrada (credito.tokens_entrada_maximos) e de MAX_TOKENS de saída. Uma
    recusa e uma base que não responde são ambas «sem reserva»: o motivo é um
    código (credito.MOTIVOS ou credito.MOTIVO_INDISPONIVEL), nunca um valor."""
    try:
        teto = credito.custo_maximo_micros(
            cfg, credito.tokens_entrada_maximos(textos, imagens), MAX_TOKENS)
        resultado = credito.reservar(con, teto, agora=agora)
    except (credito.ErroCredito, ValueError) as exc:
        log("erro-credito", fase="reservar", causa=type(exc).__name__)
        return None, credito.MOTIVO_INDISPONIVEL
    if isinstance(resultado, credito.Recusa):
        return None, resultado.motivo
    return resultado, ""


def _uso_conhecido(uso: Mapping) -> bool:
    """O fornecedor reportou algum token? Um `uso` todo a zero (ou vazio) é um
    adaptador que não mediu: não se trata como «não custou nada»."""
    return any(uso.get(k) for k in ("entrada", "saida", "cache_escrita", "cache_leitura"))


def _fechar_reserva(con: sqlite3.Connection, cfg: Config, reserva: credito.Reserva,
                    uso: Mapping, ferramenta: str, chamadas: int, fase: str) -> bool:
    """Liquida a reserva e grava o consumo na mesma transação: pelo custo real
    do `uso`, ou pelo TETO reservado se o `uso` não é conhecido (nunca se
    subestima). False, registado no log, se a cópia local não deixou fechar:
    a reserva fica em voo e a recuperação das órfãs fecha-a pelo teto."""
    try:
        real = (credito.custo_real_micros(cfg.fornecedor_ia, cfg.modelo, dict(uso))
                if _uso_conhecido(uso) else None)
        if real is None:
            credito.liquidar_pelo_teto(con, reserva, ferramenta=ferramenta, cfg=cfg,
                                       chamadas=chamadas)
        else:
            credito.liquidar_com_consumo(con, reserva, real, ferramenta=ferramenta,
                                         cfg=cfg, uso=uso, chamadas=chamadas)
    except (credito.ErroCredito, ValueError) as exc:
        # ValueError: um `uso` que o adaptador devolveu fora do contrato. A
        # chamada já foi paga e a decisão não se deita fora por isso.
        log("erro-credito", fase=fase, causa=type(exc).__name__)
        return False
    return True


_NOMES_SEM_ENVIO = frozenset({
    "ConnectError", "ConnectTimeout", "ConnectionRefusedError", "gaierror",
    "NameResolutionError", "InvalidURL", "UnsupportedProtocol",
})


def _certamente_sem_gasto(exc: BaseException) -> bool:
    """A falha prova que o fornecedor nunca processou o pedido? Só então a
    reserva se liberta. Prova-o: a resposta HTTP de erro do próprio fornecedor
    (`status_code` inteiro: a API respondeu a recusar), ou uma falha de ligação
    ANTES de haver ligação (recusada, DNS, URL inválido), na própria exceção ou
    na cadeia de causas. Todo o resto depois de a chamada sair -- timeout,
    ligação cortada, erro de leitura, exceção desconhecida -- é gasto
    desconhecido e cobra-se o teto: nunca se liberta crédito de uma chamada que
    pode ter sido faturada."""
    visto: set[int] = set()
    atual: BaseException | None = exc
    while atual is not None and id(atual) not in visto:
        visto.add(id(atual))
        if type(atual).__name__ in _NOMES_SEM_ENVIO:
            return True
        estado = getattr(atual, "status_code", None)
        if isinstance(estado, int) and not isinstance(estado, bool) and estado >= 400:
            return True
        atual = atual.__cause__ or atual.__context__
    return False


def _fechar_reserva_apos_falha(con: sqlite3.Connection, cfg: Config,
                               reserva: credito.Reserva, uma: _UmaChamada,
                               exc: Exception) -> None:
    """Uma falha técnica depois de reservar. Quatro casos, por esta ordem:

    1. RespostaIlegivel: a chamada foi paga e o `uso` vem na exceção -> real.
    2. A chamada devolveu (ou a exceção traz `.uso`) e algo falhou a seguir ->
       real, ferramenta `email.falha-paga`.
    3. TimeoutError dentro da chamada: pode ter sido faturada e o `uso` não se
       sabe -> pelo TETO (`email.sem-uso`).
    4. O resto (a chamada nem saiu, ou o fornecedor a recusou) -> nada foi
       gasto: `libertar`.
    """
    uso_da_excecao = getattr(exc, "uso", None)
    if isinstance(exc, RespostaIlegivel):
        _fechar_reserva(con, cfg, reserva, exc.uso, credito.FERRAMENTA_ILEGIVEL,
                        exc.uso.get("chamadas", 1), "ilegivel")
    elif uma.gasto is not None or isinstance(uso_da_excecao, Mapping):
        _fechar_reserva(con, cfg, reserva,
                        uma.gasto if uma.gasto is not None else uso_da_excecao,
                        credito.FERRAMENTA_FALHA_PAGA, 1, "falha-paga")
    elif uma.chamou and not _certamente_sem_gasto(exc):
        # O pedido pode ter chegado ao fornecedor e ser faturado (timeout, ligação
        # cortada a meio, erro de leitura...): gasto desconhecido, pelo TETO.
        _fechar_reserva(con, cfg, reserva, {}, credito.FERRAMENTA_SEM_USO, 1, "sem-uso")
    else:
        try:
            credito.libertar(con, reserva)
        except credito.ErroCredito as erro:
            log("erro-credito", fase="libertar", causa=type(erro).__name__)


def processar(msg: dict, cfg: Config, graph: Correio, shopify: Comercio,
              con: sqlite3.Connection, cliente: object, prompt: str,
              bloqueados: frozenset[str], *,
              relogio: Callable[[], datetime] | None = None,
              conta: _ContaDoCredito | None = None) -> str:
    """O caminho completo de um email, até à decisão gravada.

    Com `cfg.credito_ia` (BR-03c), imediatamente antes da chamada ao modelo:
    estima-se o teto e reserva-se. Sem reserva (sem lease, lease expirada, sem
    orçamento, par não tarifável, base indisponível) NÃO há chamada: devolve
    `sem-orcamento` antes de qualquer escrita -- sem linha em `processados`, sem
    rascunho, sem marca -- e o cursor_seguro() recua para a passagem seguinte
    voltar a ver o email. Com reserva, a chamada é uma só e fecha-se por
    liquidar (consumo + reserva na mesma transação) ou libertar. dry_run e
    regime não mudam nada disto: continua a gastar crédito.

    `relogio` (só por palavra-chave) é o relógio do crédito, resolvido em tempo
    de chamada; `conta` recebe o que a passagem precisa de saber do crédito.
    Sem o modo ativo, nenhum dos dois é usado e processar() é o que era.
    """
    if ja_processado(con, msg["message_id"]):
        return "repetido"

    motivo = triar(msg, cfg, bloqueados)
    if motivo:
        registar(con, msg, "saltar", motivo, "", regime=cfg.regime)
        return "saltado"

    try:
        graph.detalhe(msg, cfg.max_body)
    except RuntimeError as exc:
        if not isinstance(exc, MensagemNaoEncontrada):
            raise
        # A mensagem foi movida ou apagada entre a listagem e este pedido --
        # normal quando o lojista já respondeu ou arquivou manualmente antes
        # de a passagem chegar cá. Sem corpo não há nada a decidir; e um erro
        # aqui não deve derrubar as restantes mensagens da passagem.
        registar(con, msg, "saltar", "mensagem-desapareceu-antes-do-detalhe", "",
                 regime=cfg.regime)
        return "saltado"
    veio_do_formulario_contacto, veio_do_formulario_devolucao, motivo = (
        desembrulhar_formularios(msg)
    )
    if motivo:
        registar(con, msg, "saltar", motivo, "", regime=cfg.regime)
        return "saltado"
    motivo = triar_cabecalhos(msg, veio_do_formulario_contacto, veio_do_formulario_devolucao)
    if motivo:
        registar(con, msg, "saltar", motivo, "", regime=cfg.regime)
        return "saltado"

    imagens: list[dict] = []
    nota_anexos = ""
    if cfg.processar_imagens and msg.get("tem_anexos"):
        try:
            candidatos, ignorados = selecionar_anexos_de_imagem(graph.anexos(msg))
            nota_anexos = nota_anexos_ignorados(ignorados)
            for a in candidatos:
                conteudo = graph.conteudo_anexo(msg, a["id"])
                if len(conteudo) <= _TAMANHO_MAX_ANEXO:
                    imagens.append({
                        "media_type": a["contentType"],
                        "data": base64.standard_b64encode(conteudo).decode("ascii"),
                    })
        except Exception as exc:
            # Uma falha a ir buscar anexos não deve impedir a decisão: segue
            # sem imagem nenhuma, como se o email não tivesse anexos.
            log("erro-anexos", email=msg["message_id"][:40],
                erro=f"{type(exc).__name__}: {exc}")

    historico = ""
    if msg["conversation_id"]:
        try:
            anteriores = graph.historico(msg, cfg.fio_mensagens, cfg.fio_chars)
            historico = resumir_historico(anteriores, cfg.mailbox)
        except Exception as exc:
            # Falhar a ir buscar o fio não impede decidir: sem contexto o modelo
            # escala, que é o que fazia antes de isto existir.
            log("erro-historico", email=msg["message_id"][:40],
                erro=f"{type(exc).__name__}: {exc}")

    compromissos = ""
    if cfg.registo_compromissos and msg["conversation_id"]:
        compromissos = resumir_compromissos(
            compromissos_do_fio(con, msg["conversation_id"])
        )

    dados_encomenda = ""
    aviso_identidade = ""
    confianca = "nao-procurada"
    # O número pode estar só nas mensagens antigas do fio: numa resposta curta
    # como "e quando envia?" não aparece em lado nenhum do email novo.
    numero = extrair_numero_encomenda(msg["assunto"], msg["corpo"]) or (
        extrair_numero_encomenda("", historico) if historico else None
    )
    try:
        if cfg.resolver_identidade:
            achado = resolver_encomenda(shopify, msg, historico, numero)
        elif numero:
            enc = shopify.encomenda(numero, msg["de"])
            achado = Correspondencia(
                enc, "exata" if enc else "nenhuma", ("modo_compatibilidade",)
            )
        else:
            achado = Correspondencia(None, "nenhuma", ())
    except Exception as exc:
        # Uma falha a consultar a Shopify não deve impedir a decisão: o modelo
        # escala na mesma por falta de dados, como fazia antes desta integração
        # existir.
        log("erro-shopify", email=msg["message_id"][:40], erro=f"{type(exc).__name__}: {exc}")
        achado = Correspondencia(None, "nenhuma", ("erro_na_consulta",))

    confianca = achado.confianca
    if achado.pode_revelar and achado.encomenda is not None:
        dados_encomenda = resumir_encomenda(achado.encomenda, shopify, cfg.prazo_devolucao_dias)
        # Um email pode falar de mais do que uma encomenda (ex.: duas
        # devoluções no mesmo pedido) -- sem isto, só a primeira chegava ao
        # modelo e a segunda ficava sem resposta (visto em produção,
        # 22/08/2026). Cada número extra passa pela mesma verificação de
        # identidade do primeiro; nunca se junta uma encomenda que não se
        # prove ser desta pessoa, mesmo que o número apareça no email.
        outras_encomendas = []
        if cfg.resolver_identidade:
            for outro in extrair_numeros_encomenda(msg["assunto"], msg["corpo"]):
                if outro == numero:
                    continue
                try:
                    outro_achado = resolver_encomenda(shopify, msg, historico, outro)
                except Exception as exc:
                    log("erro-shopify", email=msg["message_id"][:40],
                        erro=f"{type(exc).__name__}: {exc}")
                    continue
                if outro_achado.pode_revelar and outro_achado.encomenda is not None:
                    outras_encomendas.append(resumir_encomenda(outro_achado.encomenda, shopify, cfg.prazo_devolucao_dias))
        if outras_encomendas:
            # Só ter os dados das duas não bastou em teste: o modelo continuava
            # a responder só à primeira, sem se aperceber de que havia uma
            # segunda encomenda a tratar. Sem espaço de raciocínio na chamada,
            # tem de se dizer explicitamente para tratar de cada uma.
            dados_encomenda = (
                "O cliente mencionou mais do que uma encomenda -- seguem os "
                "dados de cada uma, separados. Refere sempre os números de "
                "encomenda concretos na resposta, nunca só \"a encomenda\" ou "
                "\"o artigo\" em genérico: se for claro a qual das duas a "
                "mensagem se refere, trata dessa pelo número; se não for "
                "claro, pergunta ao cliente qual delas, citando os dois "
                "números.\n\n" + dados_encomenda + "\n\n"
                + "\n\n".join(outras_encomendas)
            )
    elif achado.confianca == "media":
        # Há uma encomenda plausível mas não se provou que é desta pessoa. Diz-se
        # ao modelo que existe, para ele escalar com a categoria certa e sugerir
        # um pedido de confirmação -- nunca revelar um único dado da encomenda.
        # Texto do pedido de confirmação definido diretamente pelo cliente,
        # 21 de agosto de 2026, a partir do caso real da Beatriz Lavaredas
        # (deu um número de encomenda que era de outra pessoa).
        aviso_identidade = (
            f"Existe uma encomenda com o número {numero}, mas não foi possível "
            "confirmar que pertence a quem escreveu: o email do remetente não é "
            "o da compra e não há outro indício que ligue os dois. Não reveles "
            "nada sobre essa encomenda -- nem o nome, nem o email, nem o "
            "telefone associados a ela. No dossiê, sugere uma resposta que diga "
            "ao cliente que o número de encomenda indicado está associado a um "
            "email diferente do que escreveu, e que para confirmar que a "
            "encomenda é mesmo dele precisa de indicar o email e o número de "
            "telefone que usou no momento da compra. Categoria: "
            "IDENTIDADE_NAO_VERIFICADA."
        )
    elif achado.opcoes:
        # O email de quem escreveu já bate com todas as candidatas -- ao
        # contrário do "media" ou do "vários candidatos" sem email
        # confirmado, aqui não há dúvida de quem é, só de qual das compras
        # fala. Não é um problema de identidade: é normal pedir para
        # especificar, tal como quando não dá número nenhum. Só o número e a
        # data vão no aviso (nunca o resto dos dados de cada encomenda).
        lista = "; ".join(f"{numero} ({data})" for numero, data in achado.opcoes)
        aviso_identidade = (
            f"O email de quem escreveu corresponde a mais do que uma "
            f"encomenda: {lista}. É a mesma pessoa, com mais do que uma "
            "compra -- isto não é um problema de identidade. Não reveles "
            "nenhum outro dado de nenhuma delas (nem estado, nem valor, nem "
            "morada) além do número e da data já aqui indicados. Responde "
            "diretamente perguntando a qual das encomendas o cliente se "
            "refere, citando os números; não precisas de escalar só por "
            "causa disto."
        )
    elif "varios_candidatos" in achado.razoes:
        aviso_identidade = (
            f"A procura devolveu {achado.candidatos} encomendas possíveis e "
            "nenhuma pode ser assumida como a certa. Não reveles dados de "
            "nenhuma. Categoria: IDENTIDADE_NAO_VERIFICADA."
        )
    elif numero:
        # O cliente deu um número e a consulta não encontrou nada com ele —
        # diferente de não ter dado número nenhum. Sem este aviso, as duas
        # situações chegavam ao modelo exatamente iguais (nada), e só uma
        # delas deve escalar.
        aviso_identidade = (
            f"O cliente indicou o número de encomenda {numero}, mas a consulta "
            "não encontrou nenhuma encomenda com esse número associada a esta "
            "pessoa. Categoria: DADOS_ENCOMENDA_EM_FALTA."
        )

    reserva = None
    uma: _UmaChamada | None = None
    if cfg.credito_ia:
        # Antes de qualquer chamada: nenhuma sai sem uma reserva que a cubra.
        # O teto estima por EXCESSO tudo o que decidir() envia -- o prompt de
        # sistema, o pedido montado a partir do email, do fio, das encomendas e
        # dos compromissos, e o esquema --, mais as imagens a um teto fixo cada.
        reserva, recusa = _reservar(
            con, cfg,
            (prompt, str(msg["nome"]), str(msg["de"]), str(msg["assunto"]),
             str(msg["corpo"]), historico, dados_encomenda, aviso_identidade,
             compromissos, nota_anexos, json.dumps(ESQUEMA_NUCLEO)),
            len(imagens), (relogio or _agora_utc)())
        if reserva is None:
            # Sem reserva não há chamada, e o email NÃO se perde nem recebe uma
            # resposta inventada: nada é escrito (nem `processados`, nem
            # rascunho, nem marca) e o resultado faz o cursor_seguro() recuar.
            # O motivo fica no log -- um código, nunca um valor.
            log("credito-retido", email=msg["message_id"][:40], motivo=recusa)
            if conta is not None:
                conta.motivos.append(recusa)
            return "sem-orcamento"
        if conta is not None:
            conta.reservas += 1
        uma = _UmaChamada(cliente)

    try:
        decisao = decidir(cliente if uma is None else uma, cfg, prompt, msg,
                          dados_encomenda, historico, aviso_identidade,
                          compromissos, tuple(imagens), nota_anexos)
    except Exception as exc:
        # Uma falha técnica não é uma decisão. Fica por marcar para a passagem
        # seguinte tentar outra vez — nunca se perde um email por causa disto.
        if reserva is not None:
            # Com crédito, a reserva fecha-se (e o consumo pago grava-se, na
            # mesma transação) em vez do registar_consumo antigo, que não
            # leva a reserva_id e deixaria o gasto fora da lease.
            _fechar_reserva_apos_falha(con, cfg, reserva, uma, exc)
        elif isinstance(exc, RespostaIlegivel):
            # ... mas o que já foi pago fica gravado. A chamada saiu da conta e
            # a fatura é mensal e agregada: este custo não se recupera depois.
            #
            # Vai para a tabela `consumo` e **não** para `processados`, e a
            # razão é a linha de cima: uma linha em `processados` marcava a
            # mensagem como vista, e o ja_processado() da passagem seguinte
            # devolvia "repetido" -- o email nunca mais seria tentado.
            #
            # Com `origem="email"`, porque é o que é: uma chamada provocada por
            # uma mensagem continua a ser consumo de email mesmo quando a
            # resposta veio ilegível. Ver consumo_de_email().
            registar_consumo(
                con, "email.resposta-ilegivel", cfg, exc.uso,
                chamadas=exc.uso.get("chamadas", 1), origem="email",
            )
        log("erro-modelo", email=msg["message_id"][:40], erro=f"{type(exc).__name__}: {exc}")
        return "falhado"

    if reserva is not None:
        # O gasto real liquida a reserva e grava-se em `consumo` (reserva_id =
        # lease_seq) numa só transação, ANTES de tudo o que escreve a decisão:
        # se o processo morrer a seguir, o gasto já está medido e fechado. Se a
        # cópia local não deixar fechar, a decisão paga NÃO se deita fora (seria
        # pagar duas vezes pelo mesmo email): a reserva fica em voo e a
        # recuperação das órfãs fecha-a pelo teto.
        uso_da_decisao = decisao.get("_uso") or {}
        _fechar_reserva(con, cfg, reserva, uso_da_decisao, credito.FERRAMENTA_DECISAO,
                        uso_da_decisao.get("chamadas", 1), "liquidar")

    acao = decisao["acao"]
    motivo = decisao["motivo"]
    corpo = decisao["corpo"]

    if cfg.registo_compromissos and decisao["compromisso_tipo"] not in ("", "nenhum"):
        # Regista-se independentemente da ação: um rascunho pode prometer uma
        # substituição tanto quanto um caso escalado.
        gravar_compromisso(
            con, msg["conversation_id"], decisao["compromisso_tipo"],
            decisao["compromisso_descricao"], decisao["compromisso_estado"],
            decisao["compromisso_data"],
        )

    extra = {
        "categoria": decisao["categoria"],
        "lacuna_tema": decisao["lacuna_tema"],
        "lacuna_em_falta": decisao["lacuna_em_falta"],
        "confianca_encomenda": confianca,
        # O link para o admin continua útil: é para onde quem revê tem de ir
        # quando o caso exige mexer na encomenda.
        "dossie_link": shopify.link_admin(achado.encomenda) if acao == "escalar" else "",
        "por_responder": decisao["por_responder"] if cfg.respostas_parciais else "",
        "urgencia": decisao.get("urgencia", ""),
        # Só os emails que chegaram ao modelo têm custo -- os saltados pela
        # triagem registam-se antes daqui e ficam com tudo a zero, que é o
        # valor certo: não custaram nada.
        "modelo": cfg.modelo,
        "fornecedor_modelo": cfg.fornecedor_ia,
        # Ao contrário do custo, isto vale para todas as linhas: um email
        # saltado pela triagem durante um ensaio foi tratado em ensaio.
        "regime": cfg.regime,
        "uso": decisao.get("_uso") or {},
    }

    if acao == "rascunhar" and corpo.strip():
        parcial = bool(extra["por_responder"].strip())
        html_corpo = para_html(corpo)
        if cfg.aviso:
            html_corpo = f"<p>{html.escape(cfg.aviso)}</p>" + html_corpo
        rascunho_id = ""
        if not cfg.dry_run:
            try:
                rascunho_id = graph.criar_rascunho(msg["id"], html_corpo)
                log("rascunho", email=msg["message_id"][:40], draft=rascunho_id[:20],
                    shopify=bool(dados_encomenda), identidade=confianca,
                    parcial=extra["por_responder"] or "-")
            except Exception as exc:
                # Sem isto, uma falha aqui (ex.: 5xx no createReply) derrubava
                # a passagem inteira sem apanhar -- perdendo não só este
                # email como todos os que viriam a seguir no mesmo lote.
                # Fica registado como "rascunhar" na mesma (o texto existe,
                # só não há rascunho de facto na caixa); visível no journal
                # para se criar à mão se for preciso.
                log("erro-rascunho", email=msg["message_id"][:40],
                    erro=f"{type(exc).__name__}: {exc}")
        else:
            log("rascunho-simulado", email=msg["message_id"][:40],
                shopify=bool(dados_encomenda), identidade=confianca,
                parcial=extra["por_responder"] or "-")
        registar(con, msg, "rascunhar", motivo, corpo, rascunho_id=rascunho_id, **extra)
        # Sem rascunho_id não há rascunho nenhum na caixa (criar_rascunho()
        # falhou acima) -- marcar "IA-Rascunhado" seria enganador, dava a
        # entender que há uma resposta pronta à espera quando não há nada.
        if not cfg.dry_run and rascunho_id:
            try:
                graph.marcar(msg, cfg.cat_rascunho)
                # Um rascunho parcial responde a uma parte do email e deixa outra
                # por tratar. Sem esta segunda marca ficaria na fila dos
                # rascunhados normais e alguém enviava-o como se estivesse
                # completo — o rascunho é uma ajuda a quem revê, não uma resposta
                # fechada.
                if parcial:
                    graph.marcar(msg, cfg.cat_humano)
            except Exception as exc:
                log("erro-marcar", email=msg["message_id"][:40],
                    erro=f"{type(exc).__name__}: {exc}")
        return "rascunhado-parcial" if parcial else "rascunhado"

    if acao == "rascunhar":
        acao, motivo = "escalar", "modelo escolheu rascunhar mas devolveu corpo vazio"
        extra["categoria"] = "OUTRO"
        extra["por_responder"] = ""

    if acao == "escalar":
        log("escalado", email=msg["message_id"][:40], categoria=extra["categoria"],
            identidade=confianca, urgente=extra["urgencia"] or "-", motivo=motivo)
        if extra["lacuna_tema"]:
            log("lacuna", tema=extra["lacuna_tema"], falta=extra["lacuna_em_falta"])
        # O corpo vai para o registo tal como nos rascunhados: é a resposta de
        # retenção, e é o que a medição de deriva compara com o email que
        # acabou por ser enviado. Antes ficava em "dossie_resposta" e a
        # comparação não chegava aos escalados.
        resposta_sugerida = corpo.strip() if cfg.pre_rascunhos else ""
        registar(con, msg, "escalar", motivo, resposta_sugerida, **extra)
        # O rascunho é só o email, sem nota nenhuma à volta -- o lojista pediu
        # para tirar a nota interna, quer só o texto que mandaria. Quando não há
        # nada seguro a dizer, o corpo vem vazio e não se cria rascunho: fica só
        # a marca de que precisa de uma pessoa.
        if not cfg.dry_run:
            try:
                # Além da marca de "precisa de humano", o tipo de caso e a
                # urgência: é o que permite decidir por onde começar sem abrir
                # nada. Vão as três no mesmo PATCH.
                graph.marcar(msg, cfg.cat_humano,
                             *etiquetas(extra["categoria"], extra["urgencia"]))
            except Exception as exc:
                # Ver a nota equivalente no ramo "rascunhar": sem isto, uma
                # falha aqui derrubava o resto do lote, não só este email.
                log("erro-marcar", email=msg["message_id"][:40],
                    erro=f"{type(exc).__name__}: {exc}")
            if resposta_sugerida:
                try:
                    rascunho_id = graph.criar_rascunho(msg["id"], para_html(resposta_sugerida))
                    log("rascunho-sugerido", email=msg["message_id"][:40], draft=rascunho_id[:20])
                    gravar_rascunho_id(con, msg["message_id"], rascunho_id)
                except Exception as exc:
                    log("erro-rascunho", email=msg["message_id"][:40],
                        erro=f"{type(exc).__name__}: {exc}")
        elif resposta_sugerida:
            log("rascunho-sugerido-simulado", email=msg["message_id"][:40])
        return "escalado"

    registar(con, msg, "saltar", motivo, "", **extra)
    return "saltado"


def verificar_restricao_diaria(con: sqlite3.Connection, cfg: Config,
                               graph: Correio) -> None:
    """P0-2: confirma, uma vez por dia, que a aplicação continua sem conseguir
    ler outra caixa do inquilino -- a única prova de que o
    New-ApplicationAccessPolicy (uma política do Exchange, fora deste
    repositório) ainda restringe Mail.ReadWrite a esta caixa. Sem isto, a
    política podia ser removida ou nunca ter sido aplicada, e nada o
    assinalaria -- é o mesmo teste que verificar.py --outra-caixa faz à mão
    na instalação, só que repetido sozinho.

    Sem OUTRA_CAIXA_VERIFICACAO no .env, não há uma segunda caixa real do
    inquilino conhecida para testar, e a verificação fica desligada -- não se
    inventa um endereço só para ter uma verificação a correr.
    """
    if not cfg.outra_caixa_verificacao:
        return
    hoje = agora()[:10]
    if ler_meta(con, "ultima-verificacao-seguranca") == hoje:
        return

    try:
        resultado = graph.consegue_ler_caixa(cfg.outra_caixa_verificacao)
    except Exception as exc:  # noqa: BLE001
        # Um erro diferente (rede, token) não prova nada sobre a política de
        # acesso -- tenta-se outra vez amanhã, sem gravar a data.
        log("erro-verificacao-seguranca", erro=f"{type(exc).__name__}: {exc}"[:200])
        return

    if resultado == "negado":
        gravar_meta(con, "ultima-verificacao-seguranca", hoje)
        return
    if resultado == "inexistente":
        # Não prova nada -- o endereço pode simplesmente não existir hoje
        # (uma pessoa que saiu, uma caixa renomeada). Fica registado para
        # não ficar a repetir o mesmo aviso a cada passagem do dia.
        log("aviso-verificacao-seguranca",
            motivo=f"{cfg.outra_caixa_verificacao} devolveu 404 -- endereço "
                   "pode não existir, a restrição não ficou provada nem "
                   "desmentida")
        gravar_meta(con, "ultima-verificacao-seguranca", hoje)
        return

    # A aplicação leu uma caixa que não é a sua: a política de acesso não
    # está a restringir.
    sys.exit(
        f"ALERTA DE SEGURANÇA: a aplicação conseguiu ler "
        f"{cfg.outra_caixa_verificacao}, uma caixa que não é a sua. "
        "A política de acesso (New-ApplicationAccessPolicy) não está a "
        "restringir Mail.ReadWrite a esta caixa -- corrigir antes de "
        "continuar."
    )


# Quantas passagens seguidas sem nenhuma decisão antes de a passagem sair com
# erro -- o que dispara o OnFailure= do systemd e o alerta (deploy/alertar.py).
# Três passagens são ~6 minutos: uma falha isolada, que se resolve sozinha na
# seguinte, não acorda ninguém; uma avaria que não se resolve, acorda.
#
# Sem isto, uma paragem total era invisível: processar() apanha a exceção,
# regista "falhado", e main() saía com código 0 -- para o systemd a passagem
# tinha corrido bem, e o alerta do M-6 nunca disparava. Visto em produção a
# 30/08/2026: a conta da Anthropic ficou sem créditos e nada o assinalou.
FALHAS_SEGUIDAS_PARA_ALERTA = 3
# Depois do primeiro aviso, repete-se de hora a hora em vez de a cada 2
# minutos: uma avaria longa não deve encher o telemóvel de quem a recebe.
PASSAGENS_ENTRE_AVISOS = 30


def falhas_seguidas(contagem: dict[str, int], antes: int) -> int:
    """O contador de passagens seguidas em que o modelo não decidiu nada.

    Três casos, e o terceiro é o que importa distinguir:

    - a passagem produziu alguma decisão -> zero, está tudo bem;
    - houve falhas do modelo e mais nada -> +1, pode ser uma avaria;
    - nem uma coisa nem outra (ex.: um lote só de newsletters, que a triagem
      descarta antes de chegar ao modelo) -> **inalterado**. Não diz nada
      sobre a saúde da API, e zerar aqui esconderia uma avaria a decorrer.
    """
    produziu = sum(contagem.get(k, 0) for k in
                   ("rascunhado", "rascunhado-parcial", "escalado"))
    if produziu:
        return 0
    if contagem.get("falhado", 0):
        return antes + 1
    return antes


def deve_alertar(seguidas: int) -> bool:
    """Na passagem em que se cruza o limite, e depois de hora a hora."""
    if seguidas < FALHAS_SEGUIDAS_PARA_ALERTA:
        return False
    return (seguidas == FALHAS_SEGUIDAS_PARA_ALERTA
            or seguidas % PASSAGENS_ENTRE_AVISOS == 0)


def _batimento_seguro(con: sqlite3.Connection, estado: str, erro: str) -> None:
    """Grava o batimento sem nunca tapar o erro que o motivou.

    Se a base estiver trancada ou o disco cheio, o registo do problema falha --
    e o problema original é mais importante do que o registo dele. Uma exceção
    daqui substituiria a causa pela consequência no journal.
    """
    try:
        gravar_batimento(con, estado, erro=erro)
    except Exception as exc:  # noqa: BLE001
        log("erro-batimento", erro=f"{type(exc).__name__}: {exc}"[:200])


def _estado_do_credito(con: sqlite3.Connection, conta: _ContaDoCredito,
                       retidas: int) -> None:
    """A falta de crédito persistente fica visível na meta (registo.credito_retido):

    - houve retidas -> `credito-retidas-seguidas` +1, com o último motivo;
    - houve pelo menos uma reserva e nenhuma retida -> volta a 0;
    - nenhuma das duas (só triagem, caixa vazia) -> inalterado: não diz nada
      sobre o crédito, e zerar escondia uma falta que continua.

    Só códigos, nunca valores. Nunca derruba a passagem.
    """
    try:
        if retidas:
            antes = ler_meta(con, CHAVE_CREDITO_SEGUIDAS, "0")
            gravar_credito_retido(
                con, retidas, (int(antes) if antes.isdigit() else 0) + 1,
                conta.motivos[-1] if conta.motivos else "desconhecido")
        elif conta.reservas:
            gravar_credito_retido(con, 0, 0)
    except sqlite3.Error as exc:
        log("erro-credito", fase="estado", causa=type(exc).__name__)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Uma passagem pela caixa de apoio")
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("--dry-run", dest="dry", action="store_true", default=None)
    grupo.add_argument("--no-dry-run", dest="dry", action="store_false")
    args = parser.parse_args(argv)

    saida_utf8()
    cfg = carregar_config(args.dry)
    # Loja pausada pelo lojista (M2-F): nenhuma passagem, antes da base e da
    # rede. Sai com 0 — pausada não é avaria (nucleo/pausa.py).
    sair_se_pausada(cfg.raiz, "passagem")
    # Antes da base e antes da rede: um nome mal escrito no .env não pode
    # sobreviver a uma passagem só porque hoje não havia emails.
    confirmar_costuras(cfg)
    con = abrir_db(cfg.db)

    # A partir daqui há onde escrever, e por isso não há saída sem rasto.
    #
    # Os caminhos que escapavam eram os terminais e os mais graves: um
    # `sys.exit` do token que não veio, o alerta de segurança da verificação
    # diária, um adaptador ou um prompt que não se conseguem construir, uma
    # exceção inesperada a meio do lote. Todos deixavam a loja calada -- e uma
    # loja calada, na frota, lê-se como uma caixa sem emails.
    #
    # Re-lançar é a parte que não se negoceia: o processo continua a falhar, o
    # systemd continua a ver a falha e o OnFailure continua a disparar. O que
    # muda é que fica escrito que aconteceu, e o quê.
    #
    # A ligação fecha-se no finally, depois de o batimento de erro ter sido
    # gravado: todos os caminhos de saída passam por aqui.
    try:
        return _passagem(cfg, con, args)
    except SystemExit as exc:
        # Uma saída deliberada -- o alerta de segurança, um token que não veio,
        # um nome que não existe. Tem mensagem, e é ela que interessa.
        _batimento_seguro(con, "erro-saida",
                          str(exc) or f"saiu com código {exc.code}")
        raise
    except Exception as exc:
        _batimento_seguro(con, "erro-inesperado",
                          f"{type(exc).__name__}: {exc}")
        raise
    finally:
        con.close()


def _passagem(cfg: Config, con: sqlite3.Connection, args) -> int:
    cursor = cursor_atual(con)
    if not cursor:
        # Primeira passagem: começa agora. Responder a um ano de arquivo seria
        # caro e errado. Nem se chega a falar com o Graph.
        gravar_cursor(con, agora())
        log("cursor-inicial", em=agora())
        gravar_batimento(con, "arranque")
        return 0

    if cfg.credito_ia:
        # Uma reserva em voo de um processo que morreu entre reservar e
        # liquidar fecha-se pelo teto (credito.recuperar_reservas_orfas). Nunca
        # derruba a passagem: a base ocupada fica no log e tenta-se na seguinte.
        try:
            orfas = credito.recuperar_reservas_orfas(con, cfg, _agora_utc())
            if orfas:
                log("credito-orfas", n=orfas)
        except credito.ErroCredito as exc:
            log("erro-credito", fase="orfas", causa=type(exc).__name__)

    try:
        # O construtor do MSAL faz descoberta do tenant, portanto uma
        # configuração errada falha aqui e não na primeira chamada.
        graph = criar_correio(cfg)
        mensagens = graph.novas(cursor)
    except Exception as exc:
        log("erro-graph", erro=f"{type(exc).__name__}: {exc}")
        gravar_batimento(con, "erro-graph",
                         erro=f"{type(exc).__name__}: {exc}")
        return 1

    verificar_restricao_diaria(con, cfg, graph)

    if not mensagens:
        # O ponto cego que isto veio fechar: uma caixa parada e um
        # servico parado davam o mesmo registo, que era nenhum.
        gravar_batimento(con, "sem-mensagens")
        return 0

    cliente = criar_modelo(cfg)
    shopify = criar_comercio(cfg)
    prompt = construir_prompt(cfg)
    bloqueados = carregar_blocklist(cfg.blocklist)

    contagem: dict[str, int] = {}
    resultados: list[tuple[str, str]] = []
    # Só com o crédito ativo processar() recebe a conta; sem ele a chamada é a
    # de sempre.
    conta = _ContaDoCredito()
    extra = {"conta": conta} if cfg.credito_ia else {}
    for msg in mensagens:
        resultado = processar(msg, cfg, graph, shopify, con, cliente, prompt,
                              bloqueados, **extra)
        contagem[resultado] = contagem.get(resultado, 0) + 1
        resultados.append((msg["recebido"], resultado))

    # O registar() avança o cursor mensagem a mensagem, à medida que cada uma é
    # tratada. Se uma falhou a meio do lote, o cursor já passou à frente dela --
    # recua-se para o último ponto seguro, para a passagem seguinte a voltar a
    # ver. Ver cursor_seguro().
    seguro = cursor_seguro(cursor, resultados)
    if cursor_atual(con) > seguro:
        gravar_cursor(con, seguro)
        retidas_no_lote = contagem.get("sem-orcamento", 0)
        log("cursor-recuado", para=seguro, falhadas=contagem.get("falhado", 0),
            **({"retidas": retidas_no_lote} if retidas_no_lote else {}))

    log("passagem", vistos=len(mensagens), dry_run=cfg.dry_run, **contagem)

    # Uma falha isolada continua a ser absorvida (o timer volta a tentar daqui
    # a 2 minutos, e o cursor não avançou). O que não pode passar em silêncio é
    # *nada* ser decidido, passagem após passagem.
    falhadas = contagem.get("falhado", 0)
    # Retidas sem crédito de IA (BR-03c): NÃO são falhas do modelo -- o modelo
    # nem foi chamado --, não contam para o alerta de «tudo falhou» e não
    # zeram o contador de falhas. Mas não ficam em silêncio: estado do
    # batimento, e a meta do crédito (ver _estado_do_credito).
    retidas = contagem.get("sem-orcamento", 0)
    decidiu = any(contagem.get(k, 0) for k in
                  ("rascunhado", "rascunhado-parcial", "escalado"))
    if falhadas:
        estado, erro = "falhas", f"{falhadas} mensagem(ns) falharam no modelo"
    elif retidas:
        estado = "usage_budget_exhausted"
        erro = (f"{retidas} mensagem(ns) retidas sem crédito de IA: "
                f"{conta.motivos[-1] if conta.motivos else 'desconhecido'}")
    else:
        estado, erro = "ok", ""
    gravar_batimento(con, estado, erro=erro, decidiu=decidiu)
    if cfg.credito_ia:
        _estado_do_credito(con, conta, retidas)

    antes = ler_meta(con, "falhas_seguidas", "0")
    seguidas = falhas_seguidas(contagem, int(antes) if antes.isdigit() else 0)
    gravar_meta(con, "falhas_seguidas", str(seguidas))
    # Uma passagem só com retidas não avalia o alerta: o contador ficou como
    # estava (e se já estava em 3, deve_alertar(3) dispararia outra vez por uma
    # avaria que não é do modelo).
    if not (retidas and not falhadas) and deve_alertar(seguidas):
        sys.exit(
            f"ALERTA: {seguidas} passagens seguidas sem nenhuma decisão do "
            "modelo — tudo o que lhe chegou falhou. Causas mais prováveis: "
            "saldo esgotado na conta da Anthropic, chave inválida, ou a API "
            "em baixo. Ver: journalctl -u assistente | grep erro-modelo"
        )
    return 0
