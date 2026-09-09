"""Shopify — consulta de encomendas (só leitura).

Camada 3. Isto e o correio/ são irmãos: nenhum importa o outro. O que sai
daqui para o núcleo é o resultado da resolução de identidade, nunca a
encomenda em bruto -- ver Correspondencia.pode_revelar.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

import httpx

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

class Shopify:
    """Client credentials grant: só funciona porque a app e a loja pertencem à
    mesma organização Shopify. O token expira ao fim de 24h; pede-se um novo
    sempre que a passagem precisa de consultar uma encomenda.
    """

    def __init__(self, cfg: Config) -> None:
        self.base = f"https://{cfg.shopify_store}/admin/api/2026-01"
        self.http = httpx.Client(timeout=15.0)
        self._cfg = cfg
        self._token: str | None = None

    def _obter_token(self) -> str:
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
        if r.status_code >= 400:
            raise RuntimeError(f"Shopify token {r.status_code}: {r.text[:200]}")
        self._token = r.json()["access_token"]
        return self._token

    # Campos pedidos à Shopify. Inclui os de identidade, que servem para
    # confirmar que a encomenda é de quem escreveu, e nunca são mostrados ao
    # cliente nem enviados ao modelo.
    CAMPOS_ENCOMENDA = (
        "id,name,email,contact_email,created_at,cancelled_at,financial_status,"
        "fulfillment_status,fulfillments,customer,shipping_address,"
        "current_total_price,currency"
    )

    def _procurar(self, **params: str) -> list[dict]:
        r = _com_retentativa(lambda: self.http.get(
            f"{self.base}/orders.json",
            headers={"X-Shopify-Access-Token": self._obter_token()},
            params={"status": "any", "fields": self.CAMPOS_ENCOMENDA, **params},
        ))
        if r.status_code >= 400:
            raise RuntimeError(f"Shopify orders {r.status_code}: {r.text[:200]}")
        return list(r.json().get("orders", []))

    def por_numero(self, numero: str) -> list[dict]:
        return self._procurar(name=f"#{numero}")

    def por_email(self, email: str) -> list[dict]:
        return self._procurar(email=email, limit="10")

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

    def data_entrega(self, order_id: int, fulfillment_id: int) -> str | None:
        """Data real de entrega, a partir do histórico de eventos da
        transportadora -- o fulfillment em si só tem um estado
        ("delivered"), sem data própria; "created_at" é quando a etiqueta
        foi criada, não quando chegou ao cliente. Visto em produção,
        21/08/2026: sem isto, uma resposta confundiu a data da encomenda com
        a de entrega e citou um prazo errado com ar de certeza.
        """
        r = self.http.get(
            f"{self.base}/orders/{order_id}/fulfillments/{fulfillment_id}/events.json",
            headers={"X-Shopify-Access-Token": self._obter_token()},
        )
        if r.status_code >= 400:
            return None
        for evento in r.json().get("fulfillment_events", []):
            if evento.get("status") == "delivered":
                return str(evento.get("happened_at") or "")[:10] or None
        return None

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
        (str(enc.get("name", "")), str(enc.get("created_at", ""))[:10])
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
    linhas = [
        f"Encomenda {encomenda.get('name', '?')}",
        f"Feita em: {(encomenda.get('created_at') or '')[:10]}",
        f"Pagamento: {_TRADUCAO_FINANCEIRO.get(encomenda.get('financial_status'), encomenda.get('financial_status') or 'desconhecido')}",
    ]
    if encomenda.get("cancelled_at"):
        linhas.append(f"Cancelada em: {encomenda['cancelled_at'][:10]}")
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
                log("erro-data-entrega", encomenda=encomenda.get("name", "?"),
                    erro=f"{type(exc).__name__}: {exc}")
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
