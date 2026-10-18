"""Shopify — consulta de encomendas (só leitura).

Camada 3. Isto e o correio/ são irmãos: nenhum importa o outro. O que sai
daqui para o núcleo é o resultado da resolução de identidade, nunca a
encomenda em bruto -- ver Correspondencia.pode_revelar.

Duas formas de obter o access token (MRA-08)
--------------------------------------------
A forma é decidida UMA vez, em nucleo/config.py (carregar_config), pelo que o
env da loja tem, e chega aqui em `cfg.credencial_shopify`:

- `client_credentials` -- a loja tem SHOPIFY_CLIENT_SECRET (e SHOPIFY_CLIENT_ID)
  no env, e o token pede-se à Shopify com o client credentials grant. Só serve
  quando a app e a loja são da mesma organização: a Tripat3s. É o que sempre
  existiu, e nada nele mudou.
- `control_plane` -- o env NÃO tem SHOPIFY_CLIENT_SECRET e tem AGENT_TOKEN e
  AGENTE_URL válidos. O token pede-se ao control plane,
  `GET {AGENTE_URL}/v1/credenciais` com `Authorization: Bearer <AGENT_TOKEN>`
  da PRÓPRIA loja (a que corre; nunca vem do pedido), pelo canal partilhado
  (nucleo/agente_http.py: HTTPS, sem redirects, redação). É o modo de qualquer
  lojista novo, cuja app não é da organização do operador. O host nunca vê o
  refresh token nem o client secret: o refresh é do control plane.

Os dois juntos (SHOPIFY_CLIENT_SECRET com AGENT_TOKEN ou AGENTE_URL) são uma
configuração ambígua e param o arranque -- ver a regra em nucleo/config.py.
Um `cfg` sem `credencial_shopify` (os dublês, uma Config antiga) é o modo
client credentials.

No modo control plane:

- A resposta é validada de forma fechada (`_credencial_do_agente`): um objeto
  JSON só com a chave `shopify`, que tem exatamente `access_token` (texto
  imprimível, não vazio) e `expires_at` (ISO 8601 em UTC, no futuro, ou null).
  Qualquer outra chave -- um `refresh_token` incluído --, tipo ou corpo acima de
  16 KiB é inválido. `{}` (a loja ainda não ligou a Shopify, ou tem de a
  religar) é «sem credencial».
- O token fica SÓ na memória desta instância: nunca em disco, ENV_FILE, estado,
  ledger, log, mensagem de erro nem relatório. Reutiliza-se até faltarem menos
  de `_MARGEM_TOKEN` (2 minutos) para o `expires_at`, e então pede-se outro; um
  token com `expires_at` null reutiliza-se enquanto a instância viver.
- Um 401 da Shopify a um token que vinha da memória descarta-o e pede UM novo
  ao control plane, repetindo UMA vez o pedido (`_enviar_graphql`). Um 401 a um
  token acabado de pedir não renova nada, e o segundo 401 levanta como sempre.
- Falhas, fail-closed e sem laços: o control plane em baixo (rede, timeout, 5xx,
  429, qualquer estado que não seja 200), sem credencial -> ErroCredencial com
  motivo `credencial_indisponivel`; 401/403 do plano de agente (o AGENT_TOKEN
  não serve) -> `credencial_recusada`; resposta fora da forma ->
  `credencial_invalida`. A mensagem é o código fixo e, no máximo, «HTTP n» ou
  «rede»: nunca o token nem o corpo. A falha fica lembrada nesta instância --
  que é uma invocação --, e as consultas seguintes falham sem novo pedido: sem
  isto uma passagem com N emails martelava o control plane N vezes.
- ErroCredencial é um ErroShopify, e por isso a passagem trata-o exatamente como
  uma Shopify em baixo (passagem.py: escala sem dados, `erro_na_consulta`, log
  `erro-shopify`). Não se mudou essa política.

Divergência com a arquitetura: BETA-ARCHITECTURE §3.13 diz que, com o control
plane indisponível, a passagem é saltada e reporta `credencial_indisponivel`.
Aqui NÃO é saltada: segue a política de Shopify indisponível, por instrução da
MRA-08. O motivo `credencial_indisponivel` aparece no log `erro-shopify`. Quem
decidir saltar a passagem muda a passagem, não este módulo.
"""

from __future__ import annotations

import functools
import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from nucleo import agente_http
from nucleo.config import CREDENCIAL_SHOPIFY_AGENTE, CREDENCIAL_SHOPIFY_LOCAL
from nucleo.http import _com_retentativa
from nucleo.texto import log

if TYPE_CHECKING:
    from nucleo.config import Config

# ─────────────────────────────────────────────────────────────────────────────
# Shopify — consulta de encomendas (só leitura)
# ─────────────────────────────────────────────────────────────────────────────

_NUMERO_ENCOMENDA = re.compile(
    r"encomenda\s*(?:n[.ºo°]*\s*)?#?\s*(\d{4,7})|#\s*(\d{4,7})\b", re.I
)

# O prazo de devolução é de cada loja: vem do [politica] prazo_devolucao_dias
# do loja.toml e chega aqui como argumento, vindo da Config.
#
# A conta é feita aqui e não pelo modelo -- contas de datas numa única
# passagem sem espaço de raciocínio dão erros (visto em produção,
# 21/08/2026: mesmo com a data de entrega certa à mão, a resposta ainda
# errou o cálculo). O modelo só compara duas datas já prontas, não soma.
#
# Não há omissão: era 14, o prazo da primeira loja, e um chamador que se
# esquecesse do argumento anunciava a um cliente um prazo que não é o da
# loja dele. Sem prazo, a linha simplesmente não é escrita -- não dizer um
# prazo é seguro, dizer o prazo errado não é.

_TRADUCAO_FINANCEIRO = {
    "paid": "pago",
    "pending": "pagamento pendente",
    "refunded": "reembolsado",
    "partially_refunded": "parcialmente reembolsado",
    "voided": "anulado",
    "authorized": "autorizado, ainda não cobrado",
}
_TRADUCAO_EXPEDICAO = {
    "fulfilled": "expedida",
    "partial": "parcialmente expedida",
    "unfulfilled": "ainda não expedida",
    None: "ainda não expedida",
}
# O estado do envio ("shipment_status") já vem no fulfillment da Shopify —
# não é preciso outra integração para responder "onde está a minha
# encomenda" com mais do que o número de rastreio. Só nem toda transportadora
# o preenche (depende de a Shopify reconhecer a transportadora); quando
# falta, resumir_encomenda() cai só no número e no link, como sempre foi.
_TRADUCAO_ENVIO = {
    "label_printed": "etiqueta impressa, a aguardar recolha",
    "label_purchased": "etiqueta emitida, a aguardar recolha",
    "attempted_delivery": "tentativa de entrega falhada",
    "ready_for_pickup": "pronta para levantamento",
    "confirmed": "confirmada pela transportadora",
    "in_transit": "em trânsito",
    "out_for_delivery": "em rota de entrega",
    "delivered": "entregue",
    "failure": "falha na entrega",
}


def extrair_numeros_encomenda(assunto: str, corpo: str) -> list[str]:
    """Todos os números de encomenda distintos no assunto e no corpo, pela
    ordem em que aparecem primeiro.

    Existe para o caso raro de o cliente mencionar mais do que uma encomenda
    no mesmo email (ex.: duas devoluções em curso) -- visto em produção,
    22/08/2026: extrair_numero_encomenda() só devolvia a primeira, porque usa
    .search() e não .finditer(), e a segunda ficava sem resposta nenhuma,
    mesmo tendo sido mencionada.
    """
    encontrados: list[str] = []
    for texto in (assunto, corpo):
        for m in _NUMERO_ENCOMENDA.finditer(texto or ""):
            numero = m.group(1) or m.group(2)
            if numero not in encontrados:
                encontrados.append(numero)
    return encontrados


def extrair_numero_encomenda(assunto: str, corpo: str) -> str | None:
    """Procura um número de encomenda no assunto e no corpo do email.

    O cliente escreve de várias formas: "encomenda 21910", "encomenda n.º
    21910", "#21910". Nenhuma tentativa de adivinhar é feita além disto: se não
    aparecer um número plausível, mais vale escalar do que arriscar buscar a
    encomenda errada. Quando há mais do que um número, só o primeiro interessa
    aqui -- ver extrair_numeros_encomenda() para os restantes.
    """
    numeros = extrair_numeros_encomenda(assunto, corpo)
    return numeros[0] if numeros else None

# ─────────────────────────────────────────────────────────────────────────────
# Transporte: GraphQL Admin API, só leitura
# ─────────────────────────────────────────────────────────────────────────────
#
# O que sai daqui continua a ser o dict de encomenda com as chaves do REST
# (`name`, `email`, `financial_status`, `fulfillments`, ...): é o formato que
# o resumir_encomenda() e o _sinais_de_identidade() leem, e o Protocol
# Comercio não mudou. A tradução do GraphQL para esse dict vive só neste
# bloco -- quem consome não sabe que o transporte mudou.
#
# Só há `query`. Nenhum documento deste módulo declara uma `mutation`, e o
# teste de conformidade falha se aparecer uma: é a par do scope `read_orders`
# a garantia de que esta app não escreve na loja.
#
# Os campos pedidos são só os que o resto do código lê. O REST devolvia o
# objeto `customer` inteiro e as moradas completas; aqui pede-se o nome de
# faturação, o telefone da encomenda, o código postal e o telefone de
# expedição, e nada mais.
#
# `Order.customer` fica de fora de propósito. No GraphQL o objeto Customer é
# coberto pelo scope `read_customers`, que esta app não declara (ver a secção
# 7.3 da arquitetura da beta). O que o REST dava em `customer.first_name`,
# `last_name` e `phone` vem agora de `billingAddress` (o nome de quem pagou --
# não o da morada de entrega, que num presente é o de outra pessoa) e de
# `Order.phone`. Se a encomenda não tem morada de faturação o nome fica vazio
# e o sinal "nome_completo_do_remetente" não dispara: falha para o lado
# seguro, que é escalar.

VERSAO_API = "2026-01"

# `Order.fulfillments` é uma lista, não uma ligação: só aceita `first`, que a
# trunca ("Truncate the array result to this size"), e não tem cursor. A única
# prova de que não há mais é pedir UM a mais do que se está disposto a aceitar:
# se a lista volta com `limite` ou menos, o (limite+1)-ésimo não existe nesse
# instantâneo; se volta com `limite + 1`, houve truncagem. O
# `fulfillmentsCount` é uma verificação adicional -- a própria Shopify avisa
# que uma escrita recente pode não estar ainda numa contagem EXACT --, nunca a
# prova de completude.
_CAMPOS_EXPEDICAO = """
        legacyResourceId
        displayStatus
        trackingInfo(first: 1) { number company url }
"""

_CAMPOS_ENCOMENDA = """
      legacyResourceId
      name
      email
      phone
      createdAt
      cancelledAt
      displayFinancialStatus
      displayFulfillmentStatus
      currentTotalPriceSet { shopMoney { amount currencyCode } }
      billingAddress { firstName lastName }
      shippingAddress { zip phone }
      fulfillmentsCount { count precision }
"""

# Quantas expedições se aceita por encomenda: 10 na página de encomendas (o
# custo pedido escala com isto), 250 quando uma encomenda tem mais do que 10
# e se pede sozinha. Acima de 250 não há prova de completude e levanta.
_EXPEDICOES_INICIAIS = 10
_EXPEDICOES_AMPLIADAS = 250


def _campos_encomenda(limite: int) -> str:
    """Os campos de uma encomenda, com a lista de expedições pedida com
    `limite + 1` (a sonda que prova, ou desmente, que `limite` chegou)."""
    return (_CAMPOS_ENCOMENDA + f"      fulfillments(first: {limite + 1}) {{"
            + _CAMPOS_EXPEDICAO + "      }\n")


# Uma encomenda com mais de `_EXPEDICOES_INICIAIS` expedições volta a pedir-se
# inteira e sozinha, com TODOS os campos: o resultado sai só desta resposta,
# nunca de uma mistura dela com a da página (dois instantâneos diferentes).
_CONSULTA_ENCOMENDA_COMPLETA = (
    "query EncomendaCompleta($id: ID!) {\n"
    "  order(id: $id) {" + _campos_encomenda(_EXPEDICOES_AMPLIADAS) + "  }\n"
    "}\n"
)

# `reverse: true` porque o REST devolvia a mais recente primeiro, e o nível 3
# de resolver_encomenda() fala de "uma encomenda recente". O `first` é baixo
# de propósito: o custo pedido é calculado sobre ele (a Shopify recusa uma
# consulta acima de 1000 pontos) e cada encomenda traz as suas expedições.
_CONSULTA_ENCOMENDAS = (
    "query Encomendas($pesquisa: String!, $primeiras: Int!, $depois: String) {\n"
    "  orders(first: $primeiras, after: $depois, query: $pesquisa,\n"
    "         sortKey: PROCESSED_AT, reverse: true) {\n"
    "    nodes {" + _campos_encomenda(_EXPEDICOES_INICIAIS) + "    }\n"
    "    pageInfo { hasNextPage endCursor }\n"
    "  }\n"
    "}\n"
)

# O fuso da loja, que a Shopify guarda como nome IANA. Vive à parte porque é
# ele que decide o dia civil das datas (ver `_no_fuso`): o REST devolvia os
# instantes com o offset da loja, o GraphQL devolve-os em UTC.
_CONSULTA_FUSO = """
query FusoDaLoja {
  shop { ianaTimezone }
}
"""

# A data de entrega de uma só expedição. O REST ia buscá-la ao histórico de
# eventos (/orders/{id}/fulfillments/{id}/events) e escolhia o `delivered`; o
# GraphQL tem-na na própria expedição, `deliveredAt`, e o histórico de
# eventos -- uma ligação paginada que teria de se percorrer inteira para
# provar que não há um `DELIVERED` mais adiante -- deixa de ser preciso.
# Confirma-se que a expedição é desta encomenda, para o par (order_id,
# fulfillment_id) continuar a significar o mesmo.
_CONSULTA_ENTREGA = """
query EntregaDaExpedicao($id: ID!) {
  fulfillment(id: $id) {
    legacyResourceId
    order { legacyResourceId }
    deliveredAt
  }
}
"""

# Uma página tem 10 encomendas e o total tem um teto, como o REST tinha (a
# página por omissão eram 50, e o por_email pedia 10). O teto de páginas é o
# que impede uma pesquisa larga de ficar a paginar sem fim.
_PAGINA = 10
_MAXIMO_POR_NUMERO = 50
_MAXIMO_POR_EMAIL = 10
_PAGINAS_MAX = 5

# Um pedido throttled não é um erro: a Shopify diz quanto falta para haver
# pontos e o balde enche-se a `restoreRate` por segundo.
_TENTATIVAS_THROTTLE = 3
_ESPERA_MAXIMA = 10.0

# O displayStatus do fulfillment tem mais valores do que o `shipment_status`
# do REST tinha. Só passam os que o REST já dava -- o resto (DELAYED,
# PICKED_UP, ...) fica de fora, como ficava, em vez de aparecer ao cliente
# com um texto que ninguém traduziu.
_ESTADO_DO_ENVIO = {
    "LABEL_PRINTED": "label_printed",
    "LABEL_PURCHASED": "label_purchased",
    "ATTEMPTED_DELIVERY": "attempted_delivery",
    "READY_FOR_PICKUP": "ready_for_pickup",
    "CONFIRMED": "confirmed",
    "IN_TRANSIT": "in_transit",
    "OUT_FOR_DELIVERY": "out_for_delivery",
    "DELIVERED": "delivered",
    "FAILURE": "failure",
}

# O REST só distinguia estes três; os restantes valores conhecidos (por expedir,
# em curso, em espera, agendada, ...) eram `null`, que o resumo escreve como
# "ainda não expedida".
_ESTADO_DE_EXPEDICAO = {
    "FULFILLED": "fulfilled",
    "PARTIALLY_FULFILLED": "partial",
    "RESTOCKED": "restocked",
}
# Todos os valores de OrderDisplayFulfillmentStatus na 2026-01. Um valor fora
# desta lista levanta: converter um estado que não se conhece em "ainda não
# expedida" era transformar desconhecido em facto. Se a Shopify acrescentar um,
# falha alto e escala até alguém o classificar aqui.
_ESTADOS_DE_EXPEDICAO_CONHECIDOS = frozenset({
    *_ESTADO_DE_EXPEDICAO,
    "IN_PROGRESS", "ON_HOLD", "OPEN", "PENDING_FULFILLMENT",
    "REQUEST_DECLINED", "SCHEDULED", "UNFULFILLED",
})

_TERMO_SEGURO = re.compile(r"[\w#.@+\-]+")


class ErroShopify(RuntimeError):
    """Falha a falar com a Shopify: HTTP, erros de topo do GraphQL, ou uma
    resposta que não tem a forma esperada.

    Herda de RuntimeError pela mesma razão que o ErroCorreio: a passagem já
    apanha Exception e os testes já injetam RuntimeError("Shopify 500").
    `estado` é o código HTTP quando o erro veio do HTTP, e `codigos` os
    `extensions.code` do GraphQL -- para ninguém ler o texto à procura deles.
    """

    def __init__(self, detalhe: str, estado: int | None = None,
                 codigos: tuple[str, ...] = ()) -> None:
        self.estado = estado
        self.codigos = codigos
        super().__init__(f"Shopify {detalhe}"[:220])


# ─────────────────────────────────────────────────────────────────────────────
# Credencial entregue pelo control plane (modo `control_plane`, MRA-08)
# ─────────────────────────────────────────────────────────────────────────────

_ROTA_CREDENCIAIS = "/v1/credenciais"

# Quanto falta para o expires_at a partir de quando o token já não se reutiliza.
# Decisão local desta tarefa (o orquestrador regista-a): o control plane só
# renova a 5 minutos do fim e entrega sempre com mais de 1 minuto de vida, por
# isso 2 minutos chegam para uma consulta com retentativas acabar antes de o
# token expirar, e não obrigam a pedir outro a cada consulta. Um token entregue
# já dentro da margem usa-se nesse pedido e não é reutilizado.
_MARGEM_TOKEN = timedelta(minutes=2)

# O contrato diz que a resposta tem duas chaves e um token: 16 KiB é muito mais
# do que isso e muito menos do que um corpo que alguém queira empurrar.
_LIMITE_CREDENCIAL = 16 * 1024

# Texto imprimível de ASCII, sem espaços: a forma de qualquer access token da
# Shopify. Vai para um header HTTP, e um header com quebras de linha ou
# caracteres de controlo é um pedido forjado.
# Só caracteres que nunca mudam ao serem escritos num JSON (sem aspas, barras
# invertidas nem controlo): se a Shopify refletir o token no corpo de um erro, a
# redação por substituição encontra-o tal como está.
_TOKEN_SHOPIFY = re.compile(r"[A-Za-z0-9_.~-]{1,1024}")


def _agora() -> datetime:
    """O relógio, numa costura para os testes: a margem do token depende dele."""
    return datetime.now(timezone.utc)


class _CanalCredencial(agente_http.CanalAgente):
    """O canal do plano de agente com um timeout curto: a credencial é pedida
    no caminho de uma consulta a um cliente, e um control plane que não
    responde não pode segurá-la os 30 s do canal geral."""

    TIMEOUT = 10.0


class ErroCredencial(ErroShopify):
    """Não foi possível obter o token Shopify do control plane.

    `motivo` é um código fixo -- ninguém lê o texto à procura dele:
      credencial_indisponivel  o control plane não respondeu, respondeu com um
                               estado que não é 200, ou não tem credencial
                               (`{}`: a loja ainda não ligou a Shopify, ou tem
                               de a religar);
      credencial_recusada      401/403: o AGENT_TOKEN desta loja não serve;
      credencial_invalida      200 com uma resposta fora da forma do contrato.
    A mensagem é o motivo e, no máximo, um detalhe fixo («HTTP 503», «rede»):
    nunca o token, nem o AGENT_TOKEN, nem o corpo da resposta.
    """

    INDISPONIVEL = "credencial_indisponivel"
    RECUSADA = "credencial_recusada"
    INVALIDA = "credencial_invalida"

    def __init__(self, motivo: str, detalhe: str = "") -> None:
        if motivo not in (self.INDISPONIVEL, self.RECUSADA, self.INVALIDA):
            raise ValueError("motivo de credencial desconhecido")
        self.motivo = motivo
        super().__init__(f"{motivo} ({detalhe})" if detalhe else motivo)


def _termo(valor: str) -> str:
    """Um valor para a sintaxe de pesquisa da Shopify.

    O email vem do remetente, e o remetente é quem quiser: sem isto, um
    endereço com aspas e operadores alargava a pesquisa a encomendas de
    outros clientes. Valores simples passam como estão (é a forma dos
    exemplos da Shopify); o resto vai entre aspas, escapado. O que decide é
    sempre o filtro exato que o chamador aplica a seguir.
    """
    if _TERMO_SEGURO.fullmatch(valor):
        return valor
    return '"' + valor.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _objeto(valor: object) -> dict:
    return valor if isinstance(valor, dict) else {}


_UNSIGNED_INT64_MAX = 2**64 - 1
_DIGITOS_MAXIMOS = len(str(_UNSIGNED_INT64_MAX))  # 20
_DIGITOS_DECIMAIS = re.compile(r"[1-9][0-9]*", re.ASCII)


def _id_shopify(valor: object) -> int | None:
    """Um `legacyResourceId` (UnsignedInt64) tal como o GraphQL o serializa: um
    texto só de dígitos decimais ASCII, sem sinal, espaços, ponto, expoente nem
    zeros à esquerda (a forma canónica: "0900" e "900" seriam dois textos para
    o mesmo id). Aceita também um int real. Valida tudo antes de converter e
    exige 1 <= id <= 2**64 - 1; o resto (9001.9, "9001.9", bool, "", " 9001 ",
    "+9001", "9e3", 0, -1, None, listas, objetos) é None, nunca um id
    aproximado -- `int(9001.9)` dava 9001 e fazia passar um id que não existe.
    O comprimento limita-se (20 dígitos) ANTES do `int()`: um texto com
    milhares de dígitos faz o `int()` levantar ValueError (limite de
    conversão do Python), e um payload inválido tem de sair como None e
    daí como ErroShopify, nunca como excepção de outra família."""
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        inteiro = valor
    elif (isinstance(valor, str) and len(valor) <= _DIGITOS_MAXIMOS
            and _DIGITOS_DECIMAIS.fullmatch(valor)):
        inteiro = int(valor)
    else:
        return None
    return inteiro if 1 <= inteiro <= _UNSIGNED_INT64_MAX else None


def _inteiro(valor: object) -> int | None:
    """`legacyResourceId` é um UnsignedInt64, que o GraphQL serializa como texto."""
    if isinstance(valor, bool):
        return None
    try:
        return int(valor)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


# Até 40 caracteres: os códigos reais têm menos de 25, e um AGENT_TOKEN (43
# caracteres) nunca cabe na forma.
_CODIGO_GRAPHQL = re.compile(r"[A-Z][A-Z0-9_]{0,39}")


def _codigos_de_erro(erros: object) -> tuple[str, ...]:
    if not isinstance(erros, list):
        return ()
    # Os códigos entram no objeto de erro (e daí no log): só os que têm a forma de
    # um código GraphQL (THROTTLED, ACCESS_DENIED...). Texto livre, onde a Shopify
    # pudesse refletir um segredo, não passa.
    codigos = (
        str(_objeto(_objeto(e).get("extensions")).get("code"))
        for e in erros if _objeto(_objeto(e).get("extensions")).get("code")
    )
    return tuple(c for c in codigos if _CODIGO_GRAPHQL.fullmatch(c))


def _descrever_erros(erros: object,
                     redigir: Callable[[str], str] = lambda texto: texto) -> str:
    """O texto dos `errors` de topo, cortado a 200. `redigir` aplica-se ANTES do
    corte: cortar primeiro podia deixar meio token fora do alcance da redação."""
    if isinstance(erros, list):
        partes = [str(_objeto(e).get("message") or e) for e in erros]
        return redigir("; ".join(partes))[:200]
    return redigir(str(erros))[:200]


def _analisar(valor: object) -> datetime | None:
    """ISO 8601 -> datetime, ou None se o texto não o for. O `Z` final é UTC."""
    if not isinstance(valor, str) or not valor.strip():
        return None
    texto = valor.strip()
    if texto[-1] in "Zz":
        texto = texto[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(texto)
    except ValueError:
        return None


def _instante(valor: object) -> datetime | None:
    """Um instante ISO 8601 com offset explícito; sem offset não é um instante
    (é uma hora de relógio de fuso desconhecido), e o adaptador não o adivinha."""
    dt = _analisar(valor)
    return dt if dt is not None and dt.tzinfo is not None else None


def _no_fuso(valor: object, zona: ZoneInfo | None) -> str | None:
    """Um instante do GraphQL (UTC) como o REST o dava: ISO 8601 com o offset
    da loja *nesse instante* (Lisboa: `+01:00` no verão, `+00:00` no inverno).

    Regra da data civil: é o dia no fuso da loja. O REST dava o timestamp com
    o offset da loja e quem o lia cortava-lhe o dia; o GraphQL dá UTC, e
    cortar esse texto mudava o dia para quem está a leste ou a oeste de UTC
    (23:30 UTC de 10/08 é já 11/08 em Lisboa no verão). Converter para o fuso
    da loja antes de tirar a data devolve a semântica do REST.
    Sem fuso conhecido devolve None: não se inventa um.
    """
    dt = _instante(valor)
    if dt is None or zona is None:
        return None
    return dt.astimezone(zona).isoformat()


def _data_civil(valor: object) -> str | None:
    """YYYY-MM-DD de um timestamp ISO 8601, lido no offset que ele próprio traz.

    É a leitura de quem consome: o adaptador já entrega os timestamps no
    offset da loja (ver `_no_fuso`), por isso o dia civil sai daqui sem nova
    conversão -- mas por parsing, não por corte de texto. Texto que não seja
    ISO 8601 dá None, e a linha da data fica por escrever.
    """
    dt = _analisar(valor)
    return dt.date().isoformat() if dt is not None else None


def _exigir(n: dict, campo: str) -> object:
    """Um campo estrutural do nó: tem de existir e não ser null. Um Order sem
    ele não é uma encomenda que este adaptador saiba descrever, e preencher o
    buraco com um valor por omissão inventava semântica (por exemplo, a falta
    de `displayFulfillmentStatus` lia-se como "ainda não expedida")."""
    valor = n.get(campo)
    if valor is None or valor == "":
        raise ErroShopify(f"orders: encomenda sem o campo {campo} na resposta")
    return valor


def _fulfillment_de(no: object) -> dict:
    if not isinstance(no, dict):
        raise ErroShopify("orders: expedição malformada na resposta")
    f = no
    rastreio = f.get("trackingInfo")
    if rastreio is not None and not isinstance(rastreio, list):
        raise ErroShopify("orders: trackingInfo malformado na resposta")
    info = next((_objeto(i) for i in (rastreio or [])), {})
    ident = _id_shopify(f.get("legacyResourceId"))
    if ident is None:
        raise ErroShopify("orders: expedição sem id válido na resposta")
    return {
        "id": ident,
        "tracking_number": info.get("number"),
        "tracking_company": info.get("company"),
        "tracking_url": info.get("url"),
        "shipment_status": _ESTADO_DO_ENVIO.get(str(f.get("displayStatus"))),
    }


def _encomenda_de(no: object, zona: ZoneInfo | None,
                  limite_expedicoes: int = _EXPEDICOES_INICIAIS) -> dict:
    """Um nó do GraphQL, no dict de encomenda que o resto do código lê.

    Campos estruturais -- têm de vir, senão levanta (saltar em silêncio
    falsificava a contagem de candidatos, e é dela que o resolver_encomenda()
    decide se escala; e um valor por omissão inventava um estado):
      legacyResourceId (inteiro), name, createdAt (ISO 8601 com offset),
      displayFulfillmentStatus, currentTotalPriceSet.shopMoney (amount e
      currencyCode), fulfillments (a lista; vazia é uma encomenda por
      expedir, ausente não é nada) com no máximo `limite_expedicoes` (mais
      que isso é truncagem sem prova), ids válidos e distintos, e um
      fulfillmentsCount EXACT que bata com ela, e a chave cancelledAt (o valor null é "não cancelada"; a chave
      ausente não diz nada; com valor e sem fuso da loja levanta, ver
      abaixo). displayFulfillmentStatus tem de ser um valor conhecido do enum.
    Opcionais por natureza, e ficam None: email, phone, displayFinancialStatus,
    billingAddress, shippingAddress -- o prompt está escrito para não adivinhar.

    `zona` é o fuso da loja; sem ele as datas ficam None (ver `_no_fuso`).
    """
    if not isinstance(no, dict):
        raise ErroShopify("orders: encomenda malformada na resposta")
    n = no
    ident = _id_shopify(_exigir(n, "legacyResourceId"))
    nome = _exigir(n, "name")
    if ident is None or not isinstance(nome, str):
        raise ErroShopify("orders: encomenda com id ou nome inválido na resposta")

    criada = _exigir(n, "createdAt")
    if _instante(criada) is None:
        raise ErroShopify("orders: createdAt não é um instante ISO 8601 com offset")
    if "cancelledAt" not in n:
        raise ErroShopify("orders: encomenda sem o campo cancelledAt na resposta")
    cancelada = n["cancelledAt"]
    if cancelada is not None and _instante(cancelada) is None:
        raise ErroShopify("orders: cancelledAt não é um instante ISO 8601 com offset")

    if cancelada is not None and zona is None:
        # Cancelada é um facto que se sabe; o dia é que não. Devolver
        # cancelled_at=None diria "não cancelada", que é o contrário, e o
        # contrato não tem como dizer "cancelada, dia desconhecido".
        raise ErroShopify("orders: encomenda cancelada e o fuso da loja é "
                          "desconhecido, o dia do cancelamento não se pode dizer")

    estado_expedicao = _exigir(n, "displayFulfillmentStatus")
    if (not isinstance(estado_expedicao, str)
            or estado_expedicao not in _ESTADOS_DE_EXPEDICAO_CONHECIDOS):
        raise ErroShopify("orders: displayFulfillmentStatus desconhecido "
                          f"({str(estado_expedicao)[:40]!r})")

    preco = _objeto(_objeto(n.get("currentTotalPriceSet")).get("shopMoney"))
    valor, moeda = preco.get("amount"), preco.get("currencyCode")
    if not str(valor or "").strip() or not str(moeda or "").strip():
        raise ErroShopify("orders: encomenda sem currentTotalPriceSet na resposta")

    expedicoes = n.get("fulfillments")
    if not isinstance(expedicoes, list):
        raise ErroShopify("orders: encomenda sem a lista fulfillments na resposta")
    if len(expedicoes) > limite_expedicoes:
        # A sonda `limite + 1` voltou cheia: há mais do que se prova ter lido.
        raise ErroShopify("orders: mais expedições do que as que se consegue "
                          f"provar completas ({limite_expedicoes})")
    lidas = [_fulfillment_de(f) for f in expedicoes]
    if len({f["id"] for f in lidas}) != len(lidas):
        raise ErroShopify("orders: expedições com id repetido na resposta")
    contagem = _objeto(n.get("fulfillmentsCount"))
    total = contagem.get("count")
    if (isinstance(total, bool) or not isinstance(total, int)
            or contagem.get("precision") != "EXACT"):
        raise ErroShopify("orders: encomenda sem fulfillmentsCount exato na resposta")
    if total != len(lidas):
        raise ErroShopify("orders: fulfillmentsCount e lista de expedições discordam")

    faturacao = n.get("billingAddress")
    expedicao = n.get("shippingAddress")
    financeiro = n.get("displayFinancialStatus")
    return {
        "id": ident,
        "name": nome,
        "email": n.get("email"),
        # Sem Customer não há segundo email; ver a nota do topo do bloco.
        "contact_email": None,
        "created_at": _no_fuso(criada, zona),
        "cancelled_at": _no_fuso(cancelada, zona),
        "financial_status": str(financeiro).lower() if financeiro else None,
        "fulfillment_status": _ESTADO_DE_EXPEDICAO.get(estado_expedicao),
        "fulfillments": lidas,
        "customer": (
            {
                "first_name": _objeto(faturacao).get("firstName"),
                "last_name": _objeto(faturacao).get("lastName"),
                "phone": n.get("phone"),
            }
            if faturacao or n.get("phone") else None
        ),
        "shipping_address": (
            {"zip": _objeto(expedicao).get("zip"),
             "phone": _objeto(expedicao).get("phone")}
            if expedicao else None
        ),
        "current_total_price": valor,
        "currency": moeda,
    }


def _redigindo_as_falhas(metodo):
    """Modo control plane: o texto de um ErroShopify que sai de um método público
    nunca leva um token que esta instância conheça. Há muitos sítios onde a
    Shopify pode refletir um valor num campo que o código interpola numa
    mensagem (um estado de expedição inesperado, um fuso, um erro de topo): em
    vez de os redigir um a um, redige-se à saída. No outro modo não faz nada."""
    @functools.wraps(metodo)
    def envolvido(self, *args, **kwargs):
        try:
            return metodo(self, *args, **kwargs)
        except ErroShopify as exc:
            if self._canal is not None:
                exc.args = (self._sem_segredos(str(exc)),)
                # A causa (um JSONDecodeError guarda o corpo inteiro em `doc`)
                # e o contexto podem conter o token: não saem daqui.
                exc.__cause__ = None
                exc.__context__ = None
                exc.__suppress_context__ = True
            raise
    return envolvido


class Shopify:
    """Dois modos de obter o access token, escolhidos pela configuração da loja
    (`cfg.credencial_shopify`, decidido em nucleo/config.py -- ver aí a regra e
    a docstring deste módulo para o desenho completo):

    - `client_credentials` (a Tripat3s): client credentials grant. Só funciona
      porque a app e a loja pertencem à mesma organização Shopify. O token
      expira ao fim de 24h; pede-se um novo sempre que a passagem precisa de
      consultar uma encomenda.
    - `control_plane` (qualquer lojista novo): o token pede-se a
      GET /v1/credenciais com o AGENT_TOKEN desta loja, vive só em memória,
      reutiliza-se até 2 minutos antes do expires_at, e uma falha é um
      ErroCredencial (um ErroShopify) fixo, sem token nem corpo.

    As consultas vão para o GraphQL Admin API, iguais nos dois modos. O token
    vem do endpoint OAuth (client credentials, que não é parte do Admin API) ou
    do control plane.
    """

    def __init__(self, cfg: Config) -> None:
        self.base = f"https://{cfg.shopify_store}/admin/api/{VERSAO_API}"
        self._endpoint = f"{self.base}/graphql.json"
        self.http = httpx.Client(timeout=15.0)
        self._cfg = cfg
        self._token: str | None = None
        # Os dublês e as Configs anteriores à MRA-08 não têm o campo: são o
        # modo que já existia.
        modo = getattr(cfg, "credencial_shopify", CREDENCIAL_SHOPIFY_LOCAL)
        self._canal: agente_http.CanalAgente | None
        if modo == CREDENCIAL_SHOPIFY_AGENTE:
            # Criado aqui e sem rede, para os testes poderem injetar o
            # transporte. O AGENT_TOKEN vai para o header do canal e não é
            # guardado em mais nenhum atributo deste objeto.
            self._canal = _CanalCredencial(cfg.agente_url, cfg.agent_token)
        elif modo == CREDENCIAL_SHOPIFY_LOCAL:
            self._canal = None
        else:
            raise ValueError("credencial_shopify desconhecida")
        # Modo control plane: os tokens que o control plane já entregou a esta
        # instância (ver _sem_segredos). Só em memória.
        self._tokens_vistos: set[str] = set()
        # Só no modo control plane: quando o token acaba (None = não expira) e
        # o motivo da primeira falha de credencial desta instância.
        self._expira: datetime | None = None
        self._falha_credencial: str | None = None
        # `extensions.cost` da última resposta: custo pedido e gasto, e o
        # estado do balde. Só diagnóstico -- nada decide a partir daqui.
        self.ultimo_custo: dict = {}
        self._zona: ZoneInfo | None = None

    def _obter_token(self) -> str:
        if self._canal is not None:
            return self._token_do_agente()
        if self._token:
            return self._token
        r = self.http.post(
            f"https://{self._cfg.shopify_store}/admin/oauth/access_token",
            data={
                "grant_type": "client_credentials",
                "client_id": self._cfg.shopify_client_id,
                "client_secret": self._cfg.shopify_client_secret,
            },
        )
        if not 200 <= r.status_code < 300:
            raise RuntimeError(f"Shopify token {r.status_code}: {r.text[:200]}")
        self._token = r.json()["access_token"]
        return self._token

    def _token_utilizavel(self) -> bool:
        """Modo control plane: há um token em memória e ainda faltam mais de
        `_MARGEM_TOKEN` para ele acabar (ou não acaba)."""
        if not self._token:
            return False
        return self._expira is None or _agora() < self._expira - _MARGEM_TOKEN

    def _descartar_token(self) -> None:
        # O token descartado continua a poder aparecer no corpo de uma resposta
        # de erro (a Shopify devolve-o num 401): fica em `_tokens_vistos` só para
        # a redação das mensagens, em memória, até ao fim da instância.
        self._token = None
        self._expira = None

    def _token_do_agente(self) -> str:
        """Modo control plane: o token em memória, ou um novo do control plane.

        Depois de uma falha esta instância não volta a perguntar: relança o
        mesmo motivo sem rede. A instância vive uma invocação, e a passagem
        consulta a Shopify uma vez por email -- sem esta memória, um control
        plane em baixo era martelado em cada um.
        """
        if self._falha_credencial:
            raise ErroCredencial(self._falha_credencial)
        if self._token_utilizavel():
            return self._token  # type: ignore[return-value]
        self._descartar_token()
        try:
            self._token, self._expira = self._credencial_do_agente()
        except ErroCredencial as exc:
            self._falha_credencial = exc.motivo
            raise
        self._tokens_vistos.add(self._token)
        return self._token

    def _credencial_do_agente(self) -> tuple[str, datetime | None]:
        """GET /v1/credenciais, validado de forma fechada: (access_token,
        expires_at). Tudo o que não seja exatamente o contrato é um
        ErroCredencial, e nenhum corpo nem token sobe na mensagem."""
        assert self._canal is not None
        try:
            r = self._canal.get(_ROTA_CREDENCIAIS)
        except agente_http.ErroTransporte:
            raise ErroCredencial(ErroCredencial.INDISPONIVEL, "rede") from None
        if r.status_code in (401, 403):
            raise ErroCredencial(ErroCredencial.RECUSADA, f"HTTP {r.status_code}")
        if r.status_code != 200:
            raise ErroCredencial(ErroCredencial.INDISPONIVEL, f"HTTP {r.status_code}")

        invalida = ErroCredencial(ErroCredencial.INVALIDA)
        declarado = r.headers.get("content-length", "")
        # Um Content-Length só de dígitos mas gigante: não se converte (o int()
        # de milhares de dígitos levanta ValueError); mais de 12 dígitos passa
        # sempre do limite.
        if ((declarado.isascii() and declarado.isdigit()
                and (len(declarado) > 12 or int(declarado) > _LIMITE_CREDENCIAL))
                or len(r.content) > _LIMITE_CREDENCIAL):
            raise invalida
        try:
            corpo = json.loads(r.content)
        except (ValueError, RecursionError):  # inclui UnicodeDecodeError
            raise invalida from None
        if not isinstance(corpo, dict) or not set(corpo) <= {"shopify"}:
            raise invalida
        if not corpo:
            # `{}`: a loja não ligou a Shopify, ou tem de a religar.
            raise ErroCredencial(ErroCredencial.INDISPONIVEL, "sem credencial")
        credencial = corpo["shopify"]
        if (not isinstance(credencial, dict)
                or set(credencial) != {"access_token", "expires_at"}):
            raise invalida
        token, expira = credencial["access_token"], credencial["expires_at"]
        if not isinstance(token, str) or not _TOKEN_SHOPIFY.fullmatch(token):
            raise invalida
        if expira is not None:
            instante = _instante(expira)
            if (instante is None or instante.utcoffset() != timedelta(0)
                    or instante <= _agora()):
                raise invalida
            expira = instante
        return token, expira

    def _sem_segredos(self, texto: str) -> str:
        """Texto da Shopify para uma mensagem de erro. No modo control plane
        sem o access token (que a Shopify pode devolver no corpo de um 401) e
        sem nada com a forma de um token; no outro modo, tal como veio."""
        if self._canal is None:
            return texto
        # TODOS os tokens que esta instância já recebeu, o atual e os
        # descartados (o mais comprido primeiro, para um token que contém outro
        # não deixar uma ponta por redigir).
        for token in sorted(self._tokens_vistos, key=len, reverse=True):
            texto = texto.replace(token, "[redigido]")
        return agente_http.redigir(texto)

    @staticmethod
    def _espera_throttle(custo: object) -> float:
        """Quanto esperar por pontos, segundo o balde; 1s sem esses dados (o
        mínimo que a Shopify recomenda), e nunca mais do que o teto."""
        c = _objeto(custo)
        balde = _objeto(c.get("throttleStatus"))
        try:
            falta = float(c["requestedQueryCost"]) - float(balde["currentlyAvailable"])
            espera = falta / float(balde["restoreRate"])
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            espera = 1.0
        return min(max(espera, 1.0), _ESPERA_MAXIMA)

    def _enviar_graphql(self, consulta: str, variaveis: dict) -> httpx.Response:
        """O POST do documento, com as retentativas de 429/5xx.

        Modo control plane: um 401 da Shopify a um token que vinha da memória
        quer dizer que ele deixou de valer (revogado, ou rodado pelo refresh do
        control plane) -- descarta-se e repete-se UMA vez, o que pede um novo.
        Um token acabado de pedir não se renova: o 401 é dele e sobe. Nunca há
        um terceiro pedido. No outro modo é exatamente a chamada de sempre.
        """
        def pedir() -> httpx.Response:
            if self._canal is not None:
                # Modo control plane: o token escolhe-se UMA vez, antes das
                # retentativas de 429/5xx. Dentro delas, um token a atravessar a
                # margem de expiração voltava a perguntar ao control plane em
                # cada tentativa, e um 401 de um token acabado de pedir passava
                # por «da memória».
                token = self._obter_token()
                return _com_retentativa(lambda: self.http.post(
                    self._endpoint,
                    headers={"X-Shopify-Access-Token": token},
                    json={"query": consulta, "variables": variaveis},
                ))
            return _com_retentativa(lambda: self.http.post(
                self._endpoint,
                headers={"X-Shopify-Access-Token": self._obter_token()},
                json={"query": consulta, "variables": variaveis},
            ))

        da_memoria = self._canal is not None and self._token_utilizavel()
        r = pedir()
        if r.status_code == 401 and da_memoria:
            self._descartar_token()
            log("shopify-token-recusado")
            r = pedir()
        return r

    def _graphql(self, consulta: str, variaveis: dict) -> dict:
        """Um documento GraphQL, e o `data` da resposta.

        Só o 2xx é sucesso: qualquer outro estado (3xx incluído -- o cliente
        não segue redirects, e um 3xx não traz `data`) e um `errors` de topo
        levantam ErroShopify: a Shopify
        responde 200 com `errors` e campos a null quando, por exemplo, falta
        o scope ou a aprovação de dados protegidos, e ler o `data` parcial
        como se estivesse completo mostrava uma encomenda sem os campos que
        provam a quem pertence. O THROTTLED é a exceção -- repete-se, depois
        de esperar o que o balde disser.
        """
        for tentativa in range(1, _TENTATIVAS_THROTTLE + 1):
            r = self._enviar_graphql(consulta, variaveis)
            if not 200 <= r.status_code < 300:
                raise ErroShopify(
                    f"graphql {r.status_code}: {self._sem_segredos(r.text)[:200]}",
                    estado=r.status_code)
            try:
                corpo = r.json()
            except ValueError as exc:
                raise ErroShopify("graphql: resposta que não é JSON") from exc
            if not isinstance(corpo, dict):
                raise ErroShopify("graphql: resposta que não é um objeto")

            custo = _objeto(corpo.get("extensions")).get("cost")
            if isinstance(custo, dict):
                self.ultimo_custo = custo

            erros = corpo.get("errors")
            if erros:
                # E nenhum que seja, ou contenha, um token conhecido desta instância
                # (um access token em maiúsculas teria a forma de um código).
                codigos = tuple(c for c in _codigos_de_erro(erros)
                                if self._sem_segredos(c) == c)
                if "THROTTLED" in codigos and tentativa < _TENTATIVAS_THROTTLE:
                    time.sleep(self._espera_throttle(custo))
                    continue
                raise ErroShopify(
                    f"graphql: {_descrever_erros(erros, self._sem_segredos)}",
                    codigos=codigos)

            dados = corpo.get("data")
            if not isinstance(dados, dict):
                raise ErroShopify("graphql: resposta sem data")
            return dados
        raise ErroShopify("graphql: sem resposta")  # pragma: no cover

    def _fuso(self) -> ZoneInfo | None:
        """O fuso da loja, pedido uma vez. Sem ele (a consulta falhou, ou o
        nome não existe neste sistema) devolve None e regista, sem cachear a
        falha: as datas ficam por escrever em vez de sair no dia errado."""
        if self._zona is not None:
            return self._zona
        try:
            dados = self._graphql(_CONSULTA_FUSO, {})
            nome = _objeto(dados.get("shop")).get("ianaTimezone")
            if not isinstance(nome, str) or not nome:
                raise ErroShopify("shop: resposta sem ianaTimezone")
            self._zona = ZoneInfo(nome)
        except (ErroShopify, ZoneInfoNotFoundError, ValueError, OSError) as exc:
            log("shopify-fuso-indisponivel", motivo=type(exc).__name__,
                erro=self._sem_segredos(str(exc))[:120])
            return None
        return self._zona

    def _instantaneo(self, no: object) -> tuple[object, int]:
        """O nó de que se constrói a encomenda, e quantas expedições se aceita
        nele. Se a página trouxe a sonda cheia (mais de
        `_EXPEDICOES_INICIAIS`), a encomenda pede-se de novo, sozinha e
        INTEIRA, e é essa segunda resposta -- só ela -- que passa a valer: os
        campos agregados (estado, preço, cancelamento, email) e a lista têm de
        ser do mesmo instante. Se a encomenda mudou entre as duas consultas
        ganha a segunda, e a segunda também é validada por inteiro em
        `_encomenda_de`; nunca se copia a lista nova para o nó velho."""
        n = _objeto(no)
        lista = n.get("fulfillments")
        ident = _id_shopify(n.get("legacyResourceId"))
        if (ident is None or not isinstance(lista, list)
                or len(lista) <= _EXPEDICOES_INICIAIS):
            return no, _EXPEDICOES_INICIAIS
        dados = self._graphql(_CONSULTA_ENCOMENDA_COMPLETA,
                              {"id": f"gid://shopify/Order/{ident}"})
        completa = dados.get("order")
        if (not isinstance(completa, dict)
                or _id_shopify(completa.get("legacyResourceId")) != ident):
            raise ErroShopify("orders: a encomenda do segundo pedido não é a pedida")
        return completa, _EXPEDICOES_AMPLIADAS

    def _procurar(self, tipo: str, pesquisa: str, aceitar: Callable[[dict], bool],
                  maximo: int) -> list[dict]:
        """As encomendas que a pesquisa devolve e o filtro exato aceita, até
        `maximo`, seguindo a paginação.

        O filtro existe porque a pesquisa da Shopify é uma ajuda, não uma
        garantia: por_email() alimenta o nível de confiança que revela a
        encomenda sem número, e um resultado a mais seria mostrar a de outro
        cliente. O que conta é o que se prova aqui, não o que a pesquisa
        achou parecido.

        Falha para o lado seguro: só devolve quando provou que percorreu o
        conjunto -- a Shopify disse que não há página seguinte -- ou quando já
        tem `maximo` (>1) correspondências *distintas*, que basta para o
        resolver_encomenda() concluir "vários candidatos" e não muda com o que
        vier a seguir. Levanta se: chegou ao teto de páginas com mais por ver;
        o pageInfo não se consegue ler; o cursor seguinte já foi usado (a
        paginação não avança); uma página com mais por ver não trouxe nenhuma
        encomenda nova; ou a mesma encomenda voltou com conteúdo diferente.
        Uma encomenda que reaparece igual conta uma vez só -- senão um cursor
        que não avança enchia o `maximo` de repetidas, e isso era uma
        pluralidade falsa. O teto de páginas fica como defesa adicional.
        O `tipo` é só para o registo; o termo da pesquisa pode ser o email de
        um cliente e não vai para lá.
        """
        encontradas: list[dict] = []
        vistas: dict[int, dict] = {}
        cursores: set[str | None] = {None}
        cursor: str | None = None
        zona = self._fuso()
        for _ in range(_PAGINAS_MAX):
            dados = self._graphql(
                _CONSULTA_ENCOMENDAS,
                {"pesquisa": pesquisa, "primeiras": _PAGINA, "depois": cursor},
            )
            ligacao = _objeto(dados.get("orders"))
            nos = ligacao.get("nodes")
            if not isinstance(nos, list):
                raise ErroShopify("orders: resposta sem a lista de encomendas")
            novas = 0
            for no in nos:
                no_final, limite = self._instantaneo(no)
                encomenda = _encomenda_de(no_final, zona, limite)
                anterior = vistas.get(encomenda["id"])
                if anterior is not None:
                    if anterior != encomenda:
                        raise ErroShopify(
                            "orders: a mesma encomenda voltou com conteúdo diferente")
                    continue
                vistas[encomenda["id"]] = encomenda
                novas += 1
                if aceitar(encomenda):
                    encontradas.append(encomenda)
                    if len(encontradas) >= maximo:
                        return encontradas
            pagina = ligacao.get("pageInfo")
            if not isinstance(pagina, dict) or not isinstance(
                    pagina.get("hasNextPage"), bool):
                raise ErroShopify("orders: pageInfo em falta ou malformado")
            if not pagina["hasNextPage"]:
                return encontradas
            cursor = pagina.get("endCursor")
            if not isinstance(cursor, str) or not cursor:
                raise ErroShopify("orders: página seguinte sem cursor")
            if cursor in cursores:
                raise ErroShopify("orders: cursor repetido, a paginação não avança")
            if not novas:
                raise ErroShopify("orders: página com mais por ver e sem encomendas novas")
            cursores.add(cursor)
        log("shopify-paginacao-truncada", tipo=tipo, paginas=_PAGINAS_MAX)
        raise ErroShopify(
            f"orders: pesquisa por {tipo} truncada ao fim de {_PAGINAS_MAX} páginas"
        )

    @_redigindo_as_falhas
    def por_numero(self, numero: str) -> list[dict]:
        nome = f"#{numero}"
        return self._procurar(
            "numero", f"name:{_termo(nome)}", lambda enc: enc["name"] == nome,
            _MAXIMO_POR_NUMERO,
        )

    @_redigindo_as_falhas
    def por_email(self, email: str) -> list[dict]:
        return self._procurar(
            "email", f"email:{_termo(email)}",
            lambda enc: emails_iguais(enc.get("email"), email),
            _MAXIMO_POR_EMAIL,
        )

    @_redigindo_as_falhas
    def encomenda(self, numero: str, email_remetente: str) -> dict | None:
        """Compatibilidade: número mais email exato. Ver resolver_encomenda()."""
        for enc in self.por_numero(numero):
            if emails_iguais(enc.get("email"), email_remetente) or emails_iguais(
                enc.get("contact_email"), email_remetente
            ):
                return enc
        return None

    def link_admin(self, encomenda: dict | None) -> str:
        """Link para a encomenda no admin da Shopify, para quem vai decidir.

        Era uma função do módulo, chamada pela raiz de composição com a
        `cfg` -- e por isso o motor sabia como se escreve um endereço da
        Shopify. Passa a método pela mesma razão que as outras quatro: o
        formato é da plataforma.
        """
        ident = (encomenda or {}).get("id")
        if not ident:
            return ""
        loja = self._cfg.shopify_store.partition(".")[0]
        return f"https://admin.shopify.com/store/{loja}/orders/{ident}"

    @_redigindo_as_falhas
    def data_entrega(self, order_id: int, fulfillment_id: int) -> str | None:
        """Data real de entrega, a partir do `deliveredAt` da expedição -- o
        estado ("delivered") não tem data própria, e "created_at" é quando a
        etiqueta foi criada, não quando chegou ao cliente. Visto em produção,
        21/08/2026: sem isto, uma resposta confundiu a data da encomenda com
        a de entrega e citou um prazo errado com ar de certeza.

        O `deliveredAt` vem em UTC e converte-se para o dia da loja (ver
        `_no_fuso`). Sem `deliveredAt`, sem instante legível ou sem fuso da
        loja não há data -- e sem data não há prazo de devolução, que é o lado
        seguro. Uma falha da Shopify aqui devolve None, como sempre devolveu:
        a encomenda continua a ser mostrada, só sem a linha da data.
        """
        if _inteiro(order_id) is None or _inteiro(fulfillment_id) is None:
            return None
        try:
            dados = self._graphql(
                _CONSULTA_ENTREGA,
                {"id": f"gid://shopify/Fulfillment/{int(fulfillment_id)}"},
            )
        except ErroShopify as exc:
            log("erro-data-entrega", encomenda=order_id,
                erro=self._sem_segredos(str(exc)))
            return None
        expedicao = _objeto(dados.get("fulfillment"))
        if _id_shopify(_objeto(expedicao.get("order")).get("legacyResourceId")) != int(order_id):
            return None
        if _id_shopify(expedicao.get("legacyResourceId")) != int(fulfillment_id):
            return None
        return _data_civil(_no_fuso(expedicao.get("deliveredAt"), self._fuso()))

@dataclass(frozen=True)
class Correspondencia:
    """O resultado de procurar a encomenda de quem escreveu.

    A confiança é decidida aqui, no código, e não pelo modelo: o modelo recebe
    só o resultado. "Adivinhar" uma encomenda é o erro mais caro possível deste
    sistema, porque expõe dados de um cliente a outro.
    """
    encomenda: dict | None
    confianca: str          # "exata" | "alta" | "media" | "nenhuma"
    razoes: tuple[str, ...]
    candidatos: int = 0
    # (número, data) de cada candidata -- só preenchido quando o email de
    # quem escreveu já bate com todas elas (ver resolver_encomenda). Nesse
    # caso a titularidade está provada; falta só saber qual das compras é.
    # Número e data não são segredo (ver pode_revelar), por isso podem ir
    # para o cliente escolher, ao contrário dos restantes dados da encomenda.
    opcoes: tuple[tuple[str, str], ...] = ()

    @property
    def pode_revelar(self) -> bool:
        """Só se revela ao cliente com identidade provada.

        "media" não chega de propósito: é o nível em que há indícios mas não
        prova, e é exatamente aí que um engano mostra a encomenda de outra
        pessoa.
        """
        return self.encomenda is not None and self.confianca in ("exata", "alta")


def emails_iguais(a: object, b: object) -> bool:
    return str(a or "").strip().lower() == str(b or "").strip().lower() and bool(a)


def _normalizar(texto: object) -> str:
    return " ".join(str(texto or "").lower().split())


def _sinais_de_identidade(encomenda: dict, msg: dict, historico: str) -> list[str]:
    """Que indícios ligam esta encomenda a quem escreveu, além do email.

    Compara-se contra o nome do remetente e contra o texto que ele escreveu:
    um cliente que dá o código postal ou o telefone está a identificar-se, mesmo
    escrevendo de outro endereço.
    """
    texto = _normalizar(f"{msg.get('corpo', '')} {msg.get('assunto', '')} {historico}")
    nome_remetente = _normalizar(msg.get("nome"))
    cliente = encomenda.get("customer") or {}
    morada = encomenda.get("shipping_address") or {}
    razoes = []

    apelidos = [
        _normalizar(cliente.get("first_name")),
        _normalizar(cliente.get("last_name")),
    ]
    # Um primeiro nome sozinho é fraco de mais para contar: há muitos "João".
    # Exige-se nome e apelido, ou o nome completo tal como está na encomenda.
    if all(apelidos) and all(p and p in nome_remetente for p in apelidos):
        razoes.append("nome_completo_do_remetente")

    for campo, etiqueta in (
        (cliente.get("phone"), "telefone"),
        (morada.get("phone"), "telefone"),
    ):
        digitos = re.sub(r"\D", "", str(campo or ""))
        if len(digitos) >= 9 and digitos[-9:] in re.sub(r"\D", "", texto):
            razoes.append(f"{etiqueta}_no_texto")
            break

    codigo = str(morada.get("zip") or "").strip()
    if codigo and len(codigo) >= 7 and codigo.lower() in texto:
        razoes.append("codigo_postal_no_texto")

    return razoes


def _opcoes(encomendas: list[dict]) -> tuple[tuple[str, str], ...]:
    """(número, data) de cada encomenda -- só os dois campos que já não são
    segredo (ver Correspondencia.opcoes). Nunca passar o dict inteiro daqui
    para a frente: é assim que se garante que morada, telefone e valor não
    seguem por engano para o aviso ao modelo."""
    return tuple(
        (str(enc.get("name", "")), _data_civil(enc.get("created_at")) or "")
        for enc in encomendas
    )


def resolver_encomenda(shopify: "Shopify", msg: dict, historico: str,
                       numero: str | None) -> Correspondencia:
    """Encontra a encomenda de quem escreveu, por níveis de certeza.

    Nível 1  número + email da compra igual ao remetente        -> exata
    Nível 2  número + outro indício de identidade                -> alta
    Nível 3  sem número, mas o email do remetente tem exatamente
             uma encomenda recente                               -> alta
    Nível 4  vários candidatos, ou só o número                    -> nenhuma

    O nível 4 escala de propósito. Um número de encomenda não é segredo, e
    sozinho não prova nada.
    """
    if numero:
        candidatos = shopify.por_numero(numero)
        do_remetente = [
            enc for enc in candidatos
            if emails_iguais(enc.get("email"), msg["de"])
            or emails_iguais(enc.get("contact_email"), msg["de"])
        ]
        if len(do_remetente) == 1:
            return Correspondencia(do_remetente[0], "exata",
                                   ("numero_e_email_da_compra",), len(candidatos))
        if len(do_remetente) > 1:
            # O email bate, mas há mais do que uma encomenda em jogo e não se
            # sabe de qual o cliente fala. Escolher a primeira seria adivinhar
            # -- mas, ao contrário do nível "media", o email já prova que é a
            # mesma pessoa, por isso leva as opções (não revela os outros
            # dados), em vez do silêncio total de quando a identidade nem
            # chegou a confirmar-se.
            return Correspondencia(None, "nenhuma", ("varios_candidatos",),
                                   len(do_remetente), _opcoes(do_remetente))
        if len(candidatos) == 1:
            enc = candidatos[0]
            sinais = _sinais_de_identidade(enc, msg, historico)
            if sinais:
                return Correspondencia(
                    enc, "alta", ("numero_de_encomenda", *sinais), 1
                )
            # Só o número: pode ser o cliente a escrever de outro email, mas
            # pode ser alguém a citar um número que viu. Não se revela.
            return Correspondencia(enc, "media", ("apenas_numero_de_encomenda",), 1)
        if len(candidatos) > 1:
            return Correspondencia(None, "nenhuma", ("varios_candidatos",),
                                   len(candidatos))
        return Correspondencia(None, "nenhuma", ("numero_sem_correspondencia",), 0)

    # Sem número: o email do remetente é a única pista. Só serve se for
    # inequívoco. Antes desta camada, estes casos nunca eram sequer procurados.
    porEmail = shopify.por_email(msg["de"])
    if len(porEmail) == 1:
        return Correspondencia(porEmail[0], "alta", ("email_da_compra_unico",), 1)
    if len(porEmail) > 1:
        # Mesmo raciocínio do ramo acima: o email do remetente já é a prova
        # de identidade (é o nível que revela quando há só uma correspondência
        # -- "email_da_compra_unico"); ter mais do que uma só muda o problema
        # de "quem é" para "qual das compras é".
        return Correspondencia(None, "nenhuma", ("email_com_varias_encomendas",),
                               len(porEmail), _opcoes(porEmail))
    return Correspondencia(None, "nenhuma", ("sem_numero_e_email_desconhecido",), 0)

def resumir_encomenda(encomenda: dict, shopify: "Shopify | None" = None,
                      prazo_dias: int | None = None) -> str:
    """Texto curto para o prompt: só os factos que respondem a "onde está a
    minha encomenda" e "até quando posso devolver", nunca dados de
    pagamento nem morada completa.

    `shopify`, quando passado, é usado para ir buscar a data real de entrega
    a cada fulfillment "delivered" -- uma chamada extra à Shopify por
    encomenda entregue, só quando a encomenda já vai ser revelada ao
    cliente. Sem `shopify`, a data de entrega e o prazo de devolução ficam
    de fora (ex.: em testes).

    `prazo_dias` é o prazo de devolução desta loja. Sem ele, a linha do
    prazo fica de fora, pela mesma razão.
    """
    linhas = [f"Encomenda {encomenda.get('name', '?')}"]
    feita = _data_civil(encomenda.get("created_at"))
    if feita:
        linhas.append(f"Feita em: {feita}")
    linhas.append(
        f"Pagamento: {_TRADUCAO_FINANCEIRO.get(encomenda.get('financial_status'), encomenda.get('financial_status') or 'desconhecido')}"
    )
    if encomenda.get("cancelled_at"):
        # Um cancelamento conhecido nunca se omite: sem dia legível diz-se
        # cancelada, sem dia.
        cancelada = _data_civil(encomenda["cancelled_at"])
        linhas.append(f"Cancelada em: {cancelada}" if cancelada
                      else "Cancelada (data desconhecida)")
    estado = encomenda.get("fulfillment_status")
    linhas.append(f"Envio: {_TRADUCAO_EXPEDICAO.get(estado, estado or 'ainda não expedida')}")
    for f in encomenda.get("fulfillments") or []:
        rastreio = f.get("tracking_number")
        if rastreio:
            linhas.append(f"Código de rastreio: {rastreio}")
        transportadora = f.get("tracking_company")
        if transportadora:
            linhas.append(f"Transportadora: {transportadora}")
        estado_envio = f.get("shipment_status")
        if estado_envio:
            linhas.append(
                f"Estado do envio: {_TRADUCAO_ENVIO.get(estado_envio, estado_envio)}"
            )
        if estado_envio == "delivered" and shopify is not None:
            try:
                data = shopify.data_entrega(encomenda["id"], f["id"])
            except Exception as exc:
                # Não ter a data de entrega não deve impedir o resto do
                # resumo: a encomenda continua a ser mostrada, só sem essa
                # linha -- o prompt já instrui a não adivinhar quando falta.
                sem_segredos = getattr(shopify, "_sem_segredos", str)
                log("erro-data-entrega",
                    encomenda=sem_segredos(str(encomenda.get("name", "?"))),
                    erro=sem_segredos(f"{type(exc).__name__}: {exc}"))
                data = None
            if data:
                linhas.append(f"Entregue em: {data}")
                if prazo_dias is not None:
                    limite = datetime.fromisoformat(data) + timedelta(days=prazo_dias)
                    linhas.append(
                        f"Prazo de devolução ({prazo_dias} dias desde a "
                        f"entrega) termina em: {limite:%Y-%m-%d}"
                    )
        url = f.get("tracking_url")
        if url:
            linhas.append(f"Link de rastreio: {url}")
    valor = encomenda.get("current_total_price")
    if valor:
        linhas.append(f"Valor: {valor} {encomenda.get('currency') or ''}".strip())
    return "\n".join(linhas)
