"""O crédito de IA no runtime — micros, teto por chamada e cópia da lease (BR-02).

Camada 2: importa só `nucleo.custo` (os preços) e `nucleo.registo` (onde vive
todo o SQL da `assistente.db`). Esta é a parte do runtime que NÃO decide nada
sobre a passagem: mede, reserva e liquida. Quem bloqueia as chamadas de IA
(`sem-orcamento`) é a passagem (BR-03c), que usa estas primitivas; o `ia/` não
é tocado aqui. O protocolo com o control plane (`GET /v1/lease`,
`POST /v1/utilizacao`) vive no sincronizador.

O fluxo da passagem com o crédito ativo (BR-03c)

    estimar -> reservar -> UMA chamada -> liquidar (com o consumo) | libertar

1. Estima-se o teto da chamada (`tokens_entrada_maximos` por EXCESSO, mais
   `MAX_TOKENS` de saída -> `custo_maximo_micros`) e reserva-se
   (`reservar`). Uma recusa (`Recusa`, ou `ErroCredito`) significa ZERO chamadas
   ao modelo: o email fica retido (resultado `sem-orcamento`), sem linha em
   `processados`, e a passagem seguinte volta a tentá-lo.
2. Faz-se UMA chamada; a reserva cobre exatamente uma.
3. O custo real (`custo_real_micros` do `uso`) liquida a reserva e grava a
   linha de `consumo` (`reserva_id` = `lease_seq`) na MESMA transação
   (`liquidar_com_consumo`): ou ficam as duas coisas ou nenhuma. A folga volta
   à lease; um custo acima do teto fica registado e fecha o orçamento.
4. Se a chamada nem saiu, `libertar` devolve o teto. Se saiu e não há `uso`
   conhecido (um `TimeoutError` dentro da chamada, ou um adaptador que não
   reportou nada) assume-se o TETO reservado (`liquidar_pelo_teto`): nunca se
   subestima o gasto.
5. Uma reserva em voo de um processo que morreu (crash entre reservar e
   fechar) é recuperada pela passagem seguinte
   (`recuperar_reservas_orfas`): depois de `IDADE_RESERVA_ORFA` fecha-se PELO
   TETO. Divergência assumida face ao texto da §3.19 («libertadas»): libertar
   uma reserva cuja chamada pode ter saído subestimava o gasto.

O que é normativo aqui

- **Dinheiro em micros inteiros** (1 micro = 10^-6 da unidade). O custo
  estimado vem em dólares (float de `custo_estimado`); converte-se sempre por
  EXCESSO (arredonda para cima), a partir da forma decimal mais curta do float
  (`repr`: 0.1 dá 100000 e não 100001), e soma-se em inteiros -- nunca em
  float acumulado. Um par (fornecedor, modelo) fora de `PRECOS` NÃO custa 0:
  em enforcement é «não tarifável» e falha fechado (None, nunca 0).
- **O teto de uma chamada** (`custo_maximo_micros`) é o limite SUPERIOR do que
  ela pode custar: a entrada ao pior multiplicador (o maior de 1, cache_escrita
  e cache_leitura), a saída ao preço de saída, por excesso, mais 1 micro de
  folga para o erro de float do `custo_estimado`. Assim o teto nunca fica abaixo
  do custo real dos mesmos tokens.
- **Reserva atómica.** `reservar` só tem sucesso se `montante - gasto - em_voo`
  cobre o teto e a lease não expirou (relógio injetável), numa única escrita
  condicional dentro de uma transação imediata (registo.reservar_na_lease).
  Duas reservas que juntas excedem a lease: só a primeira passa. Cada Reserva
  liquida-se ou liberta-se UMA vez. O consumo e o fecho da reserva gravam-se na
  MESMA transação (`liquidar_com_consumo`, BR-03c): um crash a meio deixa as
  duas coisas por fazer -- o «em voo» fica preso (fail-closed: bloqueia gasto,
  nunca o deixa passar) até `recuperar_reservas_orfas` o fechar pelo teto.
- **A cópia local nunca é autoridade.** `lease_local` guarda o que o control
  plane emitiu e o que foi gasto; reconstrói-se. O que se reporta calcula-se
  pelas linhas de `consumo` com esse `reserva_id` (`medir_lease`). Uma só
  lease viva de cada vez.
- **A resposta do control plane valida-se de forma fechada** (`validar_lease`):
  chaves exatas, inteiros seguros e não-bool, moeda e data na forma. Fora
  disso a lease é recusada sem efeitos; a causa nomeia o campo, nunca o valor.

O modo de crédito (`modo_credito`) — decisão proposta, por registar

O crédito só está ativo se o env da loja declarar `CREDITO_IA=ativo`, exatamente.
Sem a chave, o sincronizador faz o que sempre fez (a Tripat3s fica fora, tal
como está). Qualquer outro valor -- vazio, `1`, `sim`, `ATIVO` -- é
configuração ambígua e falha fechada, sem o valor na causa. `CREDITO_IA` junto
de `SHOPIFY_CLIENT_SECRET` (uma loja em client credentials, como a Tripat3s) é
igualmente recusado: o crédito não se liga por engano a uma loja legada.

Outras decisões normativas propostas (a registar pelo orquestrador)

- O reporte é LIMITADO ao montante da lease: se o consumo medido o excede, o
  servidor recusaria o excesso com 409 e cobraria o total às 24 h na mesma;
  reporta-se o montante e o consumo medido fica preservado localmente. O
  mesmo vale para um consumo não tarifável: reporta-se o montante (o pior caso).
- Uma lease expirada sem consumo reporta 0.
- `MARGEM_EM_VOO` (15 min): uma lease expirada com reservas ainda em voo só é
  reportada depois desta margem -- dá tempo a liquidações tardias. Uma
  liquidação ainda mais tardia fica fora do reporte (perda limitada; o consumo
  fica gravado).
- Limites da lease: montante entre 1 e `MONTANTE_MAXIMO_MICROS` (2 000 000,
  o LEASE_TETO_MICROS do Worker: se o servidor o subir, o runtime recusa a
  lease -- fail-closed) e validade de até `VALIDADE_MAXIMA` (2 h) desde agora.
- Folga de 1 micro no teto (ver acima).
- Uma lease com `sem-orcamento` fica marcada para renovar: reporta-se e pede-se
  outra. Um teto por chamada acima de qualquer lease possível renovaria sem fim;
  o limite do servidor (leases por reportar) trava-o.

Decisões normativas propostas na BR-03c (a registar pelo orquestrador)

- **A estimativa da entrada nunca subestima.** `tokens_entrada_maximos` conta
  UM token por byte UTF-8 de cada texto enviado (o limite superior de qualquer
  tokenizador), mais `MARGEM_TOKENS_ENTRADA` (a moldura do pedido que não é
  texto do email) e `TOKENS_POR_IMAGEM` por imagem. O teto sai ~3x acima do
  custo real típico: o que sobra volta à lease na liquidação. Um teto acima
  de qualquer lease possível retém tudo (visível como `usage_budget_exhausted`).
- **Falhas.** A chamada nem saiu, ou o fornecedor recusou -> `libertar`. Saiu e
  o `uso` é conhecido -> liquida-se pelo real. Saiu e o `uso` é desconhecido
  (timeout) -> pelo teto.
- **Órfãs pelo teto** (acima) e `IDADE_RESERVA_ORFA` = 10 min: maior do que
  uma chamada com o timeout do adaptador e as retentativas do SDK, menor do
  que `MARGEM_EM_VOO`, para o teto ficar medido antes de o reporte congelar.
"""

from __future__ import annotations

import math
import re
import sqlite3
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from fractions import Fraction

from nucleo import registo
from nucleo.custo import custo_estimado, precos_de

MICROS = 1_000_000
MOEDA = "USD"
TARIFA = "beta-1-para-1"
CONTRATO = "utilizacao/1"

# O mesmo teto absoluto de uma lease que o Worker emite (LEASE_TETO_MICROS).
MONTANTE_MAXIMO_MICROS = 2_000_000
VALIDADE_MAXIMA = timedelta(hours=2)
MARGEM_EM_VOO = timedelta(minutes=15)
SEQ_MAXIMO = 2 ** 53 - 1  # inteiro seguro: o lease_seq do fio vem de JSON

MOTIVOS = ("sem-lease", "lease-expirada", "sem-orcamento", "nao-tarifavel")
# A base da cópia local não respondeu (ocupada, ilegível): não é uma recusa da
# lease, é a passagem a não conseguir reservar. Vive fora de MOTIVOS (que são os
# da recusa) e é o único outro código que a passagem regista.
MOTIVO_INDISPONIVEL = "reserva-indisponivel"

# A estimativa da entrada (BR-03c). Um token por byte UTF-8 já é o limite
# superior de qualquer tokenizador; a margem cobre a moldura do pedido que não
# é texto do email (a saudação, a data, os títulos de secção, a estrutura da
# mensagem). TOKENS_POR_IMAGEM está acima do máximo por imagem que o fornecedor
# documenta: o conteúdo de uma imagem é base64 e o seu custo depende das
# dimensões, não dos bytes.
MARGEM_TOKENS_ENTRADA = 4096
TOKENS_POR_IMAGEM = 10_000

# Uma reserva em voo mais velha do que isto é de um processo que morreu: maior
# do que uma chamada (timeout do adaptador mais as retentativas do SDK), menor
# do que MARGEM_EM_VOO.
IDADE_RESERVA_ORFA = timedelta(minutes=10)

# As ferramentas das linhas de `consumo` que a passagem grava com `reserva_id`.
FERRAMENTA_DECISAO = registo.FERRAMENTA_DECISAO
FERRAMENTA_ILEGIVEL = "email.resposta-ilegivel"
FERRAMENTA_FALHA_PAGA = "email.falha-paga"
FERRAMENTA_SEM_USO = "email.sem-uso"
FERRAMENTA_ORFA = "email.reserva-orfa"

CHAVES_LEASE = frozenset(
    {"lease_seq", "montante_micros", "moeda_comercial", "expira_em"})
FORMA_DATA = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{3}Z")
ESTADOS_LIQUIDACAO = frozenset({"liquidada", "ja_liquidada"})


class ErroCredito(Exception):
    """A cópia local da lease não se conseguiu usar (base ocupada, reserva
    desconhecida). Fail-closed: quem chama trata como «sem crédito»."""


class LeaseInvalida(ErroCredito):
    """A lease do control plane está fora do contrato. A causa nomeia o
    campo, nunca o valor."""

    def __init__(self, causa: str) -> None:
        super().__init__(causa)
        self.causa = causa


@dataclass(frozen=True)
class Reserva:
    """Uma reserva em voo. `reserva_id` é o `lease_seq` e é o que se grava em
    `consumo.reserva_id`."""

    reserva_id: int
    teto_micros: int
    # A identidade local desta reserva (reserva_local.id): fora da comparação
    # para a igualdade continuar a ser a do contrato (lease + teto), mas é ela
    # que impede liquidar duas vezes a mesma reserva. 0 = sem identidade, e
    # liquidar/libertar recusam-na.
    id_local: int = field(default=0, compare=False)


@dataclass(frozen=True)
class Recusa:
    """A reserva não foi feita. `motivo` está em MOTIVOS."""

    motivo: str


# ─────────────────────────────────────────────────────────────────────────────
# Dinheiro em micros
# ─────────────────────────────────────────────────────────────────────────────


def _inteiro(valor: object) -> bool:
    # bool É int em Python -- e `True` não é uma quantidade.
    return isinstance(valor, int) and not isinstance(valor, bool)


def dolares_para_micros(valor: float) -> int:
    """Dólares (o float de `custo_estimado`) em micros, SEMPRE por excesso.

    Parte do `repr`, a forma decimal mais curta do float, e não do valor
    binário: 0.1 tem de dar 100000 e não 100001. Recusa bool, não-finito e
    negativo.
    """
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValueError("o custo tem de ser um número")
    f = float(valor)
    if not math.isfinite(f) or f < 0:
        raise ValueError("o custo tem de ser finito e não negativo")
    return math.ceil(Fraction(repr(f)) * MICROS)


def custo_real_micros(fornecedor: str, modelo: str, uso: dict) -> int | None:
    """O custo estimado de uma chamada em micros, ou None se o par não é
    tarifável (nunca 0)."""
    if precos_de(fornecedor, modelo) is None:
        return None
    return dolares_para_micros(custo_estimado(fornecedor, modelo, uso))


def custo_maximo_micros(cfg, tokens_entrada_estimados: int,  # noqa: ANN001
                        max_tokens_saida: int) -> int | None:
    """O limite SUPERIOR do que uma chamada pode custar, em micros.

    Entrada ao pior multiplicador (o maior de 1, cache_escrita e
    cache_leitura -- a cache_escrita incluída), saída ao preço de saída, tudo
    exato (Fraction sobre o `repr` dos preços) e por excesso, mais 1 micro de
    folga para o erro de float do `custo_estimado`. Dólares por milhão de
    tokens são micros por token. None se o par não tem preço: nunca 0.
    """
    for n in (tokens_entrada_estimados, max_tokens_saida):
        if not _inteiro(n) or n < 0:
            raise ValueError("os tokens têm de ser inteiros não negativos")
    precos = precos_de(cfg.fornecedor_ia, cfg.modelo)
    if precos is None:
        return None
    pior = max(Fraction(1), Fraction(repr(precos.cache_escrita)),
               Fraction(repr(precos.cache_leitura)))
    exato = (tokens_entrada_estimados * Fraction(repr(precos.entrada)) * pior
             + max_tokens_saida * Fraction(repr(precos.saida)))
    return math.ceil(exato) + 1


def tokens_entrada_maximos(textos: Iterable[str], imagens: int) -> int:
    """O limite SUPERIOR dos tokens de entrada de uma chamada (por excesso).

    Um token por byte UTF-8 de cada texto -- nenhum tokenizador gera mais
    tokens do que bytes --, mais MARGEM_TOKENS_ENTRADA, mais TOKENS_POR_IMAGEM
    por imagem. Determinístico: não chama a rede nem um tokenizador. Quem
    chama passa TODOS os textos que vão no pedido (o prompt de sistema, o que
    o email traz, o esquema). Não-str, bool ou imagens negativas são erro de
    programação (ValueError).
    """
    if not _inteiro(imagens) or imagens < 0:
        raise ValueError("as imagens têm de ser um inteiro não negativo")
    total = MARGEM_TOKENS_ENTRADA + imagens * TOKENS_POR_IMAGEM
    for texto in textos:
        if not isinstance(texto, str):
            raise ValueError("os textos da estimativa têm de ser str")
        total += len(texto.encode("utf-8"))
    return total


def medir_lease(linhas: list) -> int | None:
    """O gasto medido de uma lease, em micros: a soma, em inteiros, de cada
    linha de `consumo` (fornecedor_modelo, modelo, custo_estimado). None se
    alguma linha não é tarifável -- o que ninguém sabe medir não vale 0."""
    total = 0
    for fornecedor, modelo, custo in linhas:
        if custo is None or precos_de(fornecedor or "", modelo or "") is None:
            return None
        total += dolares_para_micros(custo)
    return total


def a_reportar(medido: int | None, montante: int) -> int:
    """O que se reporta: o medido, limitado ao montante da lease. Não medido
    (None) reporta o montante -- o pior caso, que é o que o servidor cobraria
    de qualquer forma."""
    if medido is None:
        return montante
    return min(medido, montante)


# ─────────────────────────────────────────────────────────────────────────────
# Tempo
# ─────────────────────────────────────────────────────────────────────────────


def iso(agora: datetime) -> str:
    """A forma toISOString do control plane (AAAA-MM-DDTHH:MM:SS.mmmZ, UTC).
    Exige um instante com fuso horário: um relógio ingénuo não se compara."""
    if agora.tzinfo is None or agora.utcoffset() is None:
        raise ValueError("o instante tem de ter fuso horário")
    u = agora.astimezone(timezone.utc)
    return u.strftime("%Y-%m-%dT%H:%M:%S.") + f"{u.microsecond // 1000:03d}Z"


# ─────────────────────────────────────────────────────────────────────────────
# Reservar, liquidar, libertar
# ─────────────────────────────────────────────────────────────────────────────


def reservar(con: sqlite3.Connection, teto: int | None, *,
             agora: datetime) -> Reserva | Recusa:
    """Reserva `teto` micros na lease local. Atómico (ver o topo).

    `teto` None (par não tarifável) é uma recusa `nao-tarifavel`; um teto que
    não seja um inteiro >= 1 é um erro de programação (ValueError). Uma base
    ocupada ou ilegível levanta ErroCredito -- nunca uma reserva fingida.
    """
    if teto is None:
        return Recusa("nao-tarifavel")
    if not _inteiro(teto) or teto < 1:
        raise ValueError("o teto tem de ser um inteiro >= 1")
    try:
        seq, motivo, id_local = registo.reservar_na_lease(con, teto, iso(agora))
    except sqlite3.Error as e:
        raise ErroCredito(f"reserva indisponível ({type(e).__name__})") from None
    if seq is None:
        return Recusa(motivo)
    return Reserva(reserva_id=seq, teto_micros=teto, id_local=id_local)


def liquidar(con: sqlite3.Connection, reserva: Reserva, custo_real: int) -> None:
    """Troca a reserva pelo custo real, que pode ser menor (devolve a folga) ou
    maior (fica registado, não nega o passado, e fecha o orçamento). Uma
    reserva liquida-se ou liberta-se uma só vez: a segunda levanta
    ErroCredito('reserva-desconhecida')."""
    if not _inteiro(custo_real) or custo_real < 0:
        raise ValueError("o custo real tem de ser um inteiro >= 0")
    try:
        feito = registo.liquidar_na_lease(
            con, reserva.reserva_id, reserva.teto_micros, custo_real, reserva.id_local)
    except sqlite3.Error as e:
        raise ErroCredito(f"liquidação indisponível ({type(e).__name__})") from None
    if not feito:
        raise ErroCredito("reserva-desconhecida")


def libertar(con: sqlite3.Connection, reserva: Reserva) -> None:
    """Falha ou cancelamento: nada foi gasto, o teto volta à lease."""
    try:
        feito = registo.libertar_na_lease(
            con, reserva.reserva_id, reserva.teto_micros, reserva.id_local)
    except sqlite3.Error as e:
        raise ErroCredito(f"libertação indisponível ({type(e).__name__})") from None
    if not feito:
        raise ErroCredito("reserva-desconhecida")


def liquidar_com_consumo(con: sqlite3.Connection, reserva: Reserva,
                         custo_real: int, *, ferramenta: str, cfg,  # noqa: ANN001
                         uso: Mapping, chamadas: int,
                         custo_dolares: float | None = None) -> None:
    """Liquida a reserva E grava a linha de `consumo` (origem `email`,
    `reserva_id` = lease_seq) numa só transação: ou ficam as duas coisas ou
    nenhuma (registo.liquidar_com_consumo_na_lease).

    As validações são as de `liquidar`. A segunda liquidação da mesma reserva
    levanta ErroCredito('reserva-desconhecida') e não grava nada. Uma base
    ocupada ou uma inconsistência da cópia levantam ErroCredito com o NOME do
    tipo do erro, nunca o texto: a reserva fica em voo (a recuperação das
    órfãs fecha-a pelo teto).
    """
    if not _inteiro(custo_real) or custo_real < 0:
        raise ValueError("o custo real tem de ser um inteiro >= 0")
    if not isinstance(ferramenta, str) or not ferramenta:
        raise ValueError("a ferramenta tem de ser um texto não vazio")
    if not _inteiro(chamadas) or chamadas < 0:
        raise ValueError("as chamadas têm de ser um inteiro >= 0")
    if not isinstance(uso, Mapping):
        raise ValueError("o uso tem de ser um mapa")
    if custo_dolares is not None:
        dolares_para_micros(custo_dolares)  # ValueError se não for um custo
    try:
        feito = registo.liquidar_com_consumo_na_lease(
            con, reserva.reserva_id, reserva.teto_micros, custo_real,
            reserva.id_local, ferramenta, cfg, dict(uso), chamadas, custo_dolares)
    except sqlite3.Error as e:
        raise ErroCredito(f"liquidação indisponível ({type(e).__name__})") from None
    if not feito:
        raise ErroCredito("reserva-desconhecida")


def liquidar_pelo_teto(con: sqlite3.Connection, reserva: Reserva, *,
                       ferramenta: str, cfg, chamadas: int) -> None:  # noqa: ANN001
    """Liquida pelo TETO reservado, sem `uso` conhecido: a chamada pode ter
    saído e não se sabe o que custou, e o que se não sabe medir não se subestima.
    O `consumo` fica com o custo do teto (`medir_lease` conta o teto)."""
    liquidar_com_consumo(
        con, reserva, reserva.teto_micros, ferramenta=ferramenta, cfg=cfg,
        uso={}, chamadas=chamadas, custo_dolares=reserva.teto_micros / MICROS)


def recuperar_reservas_orfas(con: sqlite3.Connection, cfg,  # noqa: ANN001
                             agora: datetime) -> int:
    """Fecha PELO TETO as reservas em voo mais velhas do que
    IDADE_RESERVA_ORFA: são de um processo que morreu entre reservar e
    liquidar (a chamada pode ter saído). Devolve quantas fechou.

    Idempotente: uma reserva já fechada (por outra ligação, entretanto) é
    ignorada. As recentes não se tocam -- podem ser de uma chamada ainda a
    decorrer. Uma base ocupada levanta ErroCredito.
    """
    limite = iso(agora - IDADE_RESERVA_ORFA)
    try:
        orfas = registo.reservas_em_voo_antes(con, limite)
    except sqlite3.Error as e:
        raise ErroCredito(f"recuperação indisponível ({type(e).__name__})") from None
    fechadas = 0
    for id_local, lease_seq, teto in orfas:
        reserva = Reserva(reserva_id=lease_seq, teto_micros=teto, id_local=id_local)
        try:
            liquidar_pelo_teto(con, reserva, ferramenta=FERRAMENTA_ORFA, cfg=cfg,
                               chamadas=0)
        except ErroCredito as e:
            if str(e) != "reserva-desconhecida":
                raise
            continue
        fechadas += 1
    return fechadas


def deve_reportar(lease: dict, agora: datetime) -> bool:
    """Esta lease local tem de ser reportada ao control plane? Sim se já está
    a reportar; se ativa, quando expirou, está esgotada ou pede renovação."""
    if lease["estado"] == "a_reportar":
        return True
    if lease["estado"] != "ativa":
        return False
    return (lease["expira_em"] <= iso(agora)
            or lease["gasto_micros"] >= lease["montante_micros"]
            or bool(lease["renovar"]))


# ─────────────────────────────────────────────────────────────────────────────
# O contrato do fio
# ─────────────────────────────────────────────────────────────────────────────


def validar_lease(dados: object, agora: datetime) -> dict:
    """`{lease_seq, montante_micros, moeda_comercial, expira_em}` -- fechado.

    Levanta LeaseInvalida(campo) -- o nome do campo, nunca o valor -- se não
    for exatamente isto: chaves exatas, inteiros seguros e não-bool, montante
    entre 1 e MONTANTE_MAXIMO_MICROS, moeda USD e `expira_em` na forma
    toISOString, no futuro e a no máximo VALIDADE_MAXIMA.
    """
    iso(agora)  # o relógio tem de ter fuso: ValueError, não uma lease aceite
    if not isinstance(dados, dict) or set(dados) != CHAVES_LEASE:
        raise LeaseInvalida("envelope")
    seq = dados["lease_seq"]
    if not _inteiro(seq) or not 1 <= seq <= SEQ_MAXIMO:
        raise LeaseInvalida("lease_seq")
    montante = dados["montante_micros"]
    if not _inteiro(montante) or not 1 <= montante <= MONTANTE_MAXIMO_MICROS:
        raise LeaseInvalida("montante_micros")
    if dados["moeda_comercial"] != MOEDA:
        raise LeaseInvalida("moeda_comercial")
    expira = dados["expira_em"]
    if not isinstance(expira, str) or not FORMA_DATA.fullmatch(expira):
        raise LeaseInvalida("expira_em")
    try:
        quando = datetime.strptime(expira, "%Y-%m-%dT%H:%M:%S.%fZ").replace(
            tzinfo=timezone.utc)
    except ValueError:
        raise LeaseInvalida("expira_em") from None
    if not agora < quando <= agora + VALIDADE_MAXIMA:
        raise LeaseInvalida("expira_em")
    return {"lease_seq": seq, "montante_micros": montante,
            "moeda_comercial": MOEDA, "expira_em": expira}


def corpo_utilizacao(lease_seq: int, micros: int) -> dict:
    """O reporte `utilizacao/1`, de chaves fechadas. Tarifa beta 1:1: o custo
    comercial é igual ao do fornecedor (uma tarifa, não uma identidade)."""
    for n in (lease_seq, micros):
        if not _inteiro(n) or n < 0:
            raise ValueError("o reporte leva só inteiros não negativos")
    return {
        "tipo": CONTRATO,
        "lease_seq": lease_seq,
        "custo_fornecedor_micros": micros,
        "moeda_fornecedor": MOEDA,
        "custo_comercial_micros": micros,
        "tarifa_id": TARIFA,
    }


def resposta_utilizacao_valida(dados: object) -> bool:
    """O 200 do reporte: exatamente `{estado: liquidada | ja_liquidada}`."""
    return (isinstance(dados, dict) and set(dados) == {"estado"}
            and isinstance(dados["estado"], str)
            and dados["estado"] in ESTADOS_LIQUIDACAO)


# ─────────────────────────────────────────────────────────────────────────────
# O modo de crédito
# ─────────────────────────────────────────────────────────────────────────────


def modo_credito(valores: Mapping[str, str | None]) -> tuple[bool | None, str]:
    """(modo, causa) a partir do env da loja. True/False é uma decisão; None é
    configuração ambígua (falha fechada) e a causa nunca leva o valor.

    Sem `CREDITO_IA` o modo está inativo. Só o valor exato `ativo` o liga, e
    nunca numa loja com `SHOPIFY_CLIENT_SECRET` (client credentials).
    """
    if "CREDITO_IA" not in valores:
        return False, ""
    if valores["CREDITO_IA"] != "ativo":
        return None, "CREDITO_IA fora da forma"
    if "SHOPIFY_CLIENT_SECRET" in valores:
        return None, "CREDITO_IA numa loja em client credentials"
    return True, ""
