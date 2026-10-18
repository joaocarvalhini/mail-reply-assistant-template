#!/usr/bin/env python3
"""O sincronizador de UMA loja — agente oneshot invocado por timer (M2-E).

    sincronizar@<slug>.timer → sincronizar@<slug>.service → este ficheiro

Uma invocação, só HTTPS outbound para o plano de agente (`agente.<dominio>`),
autenticada pelo AGENT_TOKEN desta loja:

1. carrega e valida a configuração da loja (LOJA_DIR + o env DELA, e só esse);
2. adquire o lock da loja — no máximo um sincronizador ativo por loja, pelo
   kernel, sem depender de o systemd não lançar dois;
3. reporta o estado REAL do host: `POST /v1/estado` com o documento
   `situacao/1` que o `situacao.py --json` produz (reported state; nunca a
   intenção/desired state);
4. reenvia os resultados já decididos e ainda por confirmar (resume-first);
5. `GET /v1/comandos` — 204 é «nada a fazer»; 200 traz no máximo uma
   entrega, validada estritamente;
6. regista a entrega no ledger local (`nucleo/livro_comandos.py`,
   `estado/<slug>/comandos.db`) e só executa se o efeito do `command_id` não
   estiver já provado E existir executor replay-safe para o tipo;
7. persiste a prova/desfecho ANTES do POST do resultado;
8. `POST /v1/comandos/<id>/resultado` com `claim_nonce`; classifica a
   resposta e fecha a entrega localmente;
9. só no modo de crédito (`CREDITO_IA=ativo` no env da loja, BR-02), DEPOIS
   de tudo o que está acima: reporta a lease local de crédito de IA
   (`POST /v1/utilizacao`, `utilizacao/1`) quando expirou, está esgotada ou
   há outra a pedir, e pede uma nova (`GET /v1/lease`) quando não há lease
   local viva. No máximo um POST e um GET por invocação; sem o modo, esta
   fase não existe e o sincronizador faz exatamente o que fazia.

Uma entrega por invocação: o timer é o loop (como no provisionador). Nada
aqui repete pedidos em ciclo — as únicas retentativas são as de 429/5xx do
canal partilhado (nucleo/agente_http.py), limitadas.

Identidades (decisão «M2-E command delivery semantics», 2026-09-28):
`command_id` é o efeito lógico, para sempre; `(command_id, claim_nonce)` é
uma entrega. Um efeito provado nunca se reexecuta — nem com um nonce novo —
e o desfecho persistido responde à entrega atual. 2xx confirma; 404/409 fecha
a entrega como stale, sem reexecutar; rede/timeout/429/5xx deixam o
resultado por confirmar para o run seguinte; 401/403 é configuração — fail
closed, sem mais pedidos.

A fronteira que isto não fecha: entre o efeito externo e a prova persistida
há uma janela em que um crash reexecuta o efeito. Por isso só executores
REPLAY-SAFE (convergentes, ou com guarda de idempotência própria) podem ser
registados em EXECUTORES. Os únicos são `pausar` e `retomar` (M2-F),
convergentes por natureza: garantem a presença/ausência de
`estado/<slug>/pausada` (nucleo/pausa.py). Um tipo sem executor fecha em
`failed`, sem side effect, e a fila da loja nunca fica presa por isso.

Com efeitos reais, nenhum comando novo é pedido numa invocação cujo relato
de estado o control plane não aceitou (M2-F, o gate deixado pelo M2-E): o
dashboard confirma um efeito pelo estado real reportado, e um host cujo
estado não chega — rede, 5xx, contrato recusado (400), estado local
indisponível — não muda de estado às cegas. Depois de um efeito executado,
o estado é reportado outra vez na mesma invocação.

Segredos: o AGENT_TOKEN vive em `env/<slug>.env` e vai só no header
Authorization, e só depois de AGENTE_URL validada. O HOST_TOKEN nunca é lido
aqui — a presença dele no ambiente ou no env da loja é configuração inválida
(fail closed). Nenhum token, header Authorization, payload, resultado ou
claim_nonce entra em logs; o `command_id` entra, para correlação.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from nucleo import agente_http, credito, livro_comandos, pausa, registo
from nucleo.agente_http import ErroTransporte, classificar, redigir
from nucleo.config import ESTADO, ler_ambiente, pasta_de_estado, slug_valido
from nucleo.texto import definir_loja, log, saida_utf8

# ─────────────────────────────────────────────────────────────────────────────
# Configuração da loja (fail-closed)
# ─────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ConfigLoja:
    """A configuração validada. Só existe depois de passar todas as regras —
    um valor por validar nunca chega a um request."""

    slug: str
    raiz: Path
    pasta_estado: Path
    base_url: str
    agent_token: str
    # O modo de crédito de IA (BR-02): só True se o env da loja o declarar de
    # forma inequívoca (credito.modo_credito). Por omissão a loja fica fora.
    credito: bool = False

    def __repr__(self) -> str:  # o token nunca aparece num repr acidental
        return (f"ConfigLoja(slug={self.slug!r}, base_url={self.base_url!r}, "
                "agent_token=[redigido])")


def _caminho_normal(valor: str) -> str:
    return valor.strip().replace("\\", "/")


def carregar_config_loja(
    environ: Mapping[str, str] | None = None,
) -> tuple[ConfigLoja | None, str]:
    """(config, "") ou (None, causa). A causa nomeia a regra, nunca o valor.

    O processo recebe do systemd só `LOJA_DIR=lojas/<slug>` e
    `ENV_FILE=/opt/assistente/env/<slug>.env`; tudo o resto vem desse
    ficheiro — que é da loja e de mais nenhuma, e que o provisionador escreve
    com AGENT_TOKEN e AGENTE_URL (M2-C/M2-E).
    """
    env = os.environ if environ is None else environ
    if "HOST_TOKEN" in env:
        return None, ("HOST_TOKEN no ambiente do processo — o sincronizador "
                      "corre só com o env da loja")
    loja_dir = (env.get("LOJA_DIR") or "").strip()
    if not loja_dir:
        return None, "LOJA_DIR em falta"
    raiz = Path(loja_dir)
    slug = raiz.name
    if not slug_valido(slug):
        return None, "LOJA_DIR não termina num nome técnico de loja"
    if not raiz.is_dir():
        return None, "LOJA_DIR não é uma pasta"
    env_file = (env.get("ENV_FILE") or "").strip()
    if not env_file:
        return None, "ENV_FILE em falta"
    caminho_env = Path(env_file)
    if caminho_env.name != f"{slug}.env":
        return None, "ENV_FILE não é o env desta loja"
    if not caminho_env.is_file():
        return None, "ENV_FILE em falta no disco"
    try:
        valores = ler_ambiente(caminho_env)
    except (OSError, UnicodeError) as e:
        return None, f"ENV_FILE ilegível ({type(e).__name__})"
    if "HOST_TOKEN" in valores:
        return None, "HOST_TOKEN no env da loja — credencial do host fora do sítio"
    declarado = valores.get("LOJA_DIR")
    if declarado is not None and _caminho_normal(declarado) != _caminho_normal(loja_dir):
        return None, "LOJA_DIR do env da loja diverge do do processo"
    token = (valores.get("AGENT_TOKEN") or "").strip()
    if not token:
        return None, "AGENT_TOKEN em falta"
    if not agente_http.token_valido(token):
        return None, "AGENT_TOKEN fora da forma"
    url = (valores.get("AGENTE_URL") or "").strip()
    if not url:
        return None, "AGENTE_URL em falta"
    base = agente_http.url_utilizavel(url)
    if base is None:
        return None, "AGENTE_URL fora da forma"
    # Fail closed: uma declaração ambígua do crédito é configuração inválida,
    # e a causa nomeia a regra, nunca o valor.
    modo, causa_modo = credito.modo_credito(valores)
    if modo is None:
        return None, causa_modo
    pasta = ESTADO / slug
    if not pasta.is_dir():
        return None, "pasta de estado em falta — a loja não está provisionada"
    try:
        # Só LÊ a marca de dono: uma pasta de estado de outra LOJA_DIR não é
        # desta loja, e o sincronizador não escreve marcas.
        pasta_de_estado(raiz, criar=False)
    except SystemExit:
        return None, "a marca de dono da pasta de estado não é desta loja"
    return ConfigLoja(slug=slug, raiz=raiz, pasta_estado=pasta,
                      base_url=base, agent_token=token, credito=modo), ""


# ─────────────────────────────────────────────────────────────────────────────
# O lock da loja
# ─────────────────────────────────────────────────────────────────────────────

NOME_LOCK = "sincronizar.lock"


def _adquirir_lock(caminho: Path):  # noqa: ANN202 — ficheiro aberto ou None
    """Um lock por loja, LOCK_NB, segurado durante TODA a invocação (HTTP
    incluído). Ocupado → None. O kernel liberta-o se o processo morrer: não
    há lock fantasma. É a garantia de que duas instâncias da mesma loja não
    executam o mesmo efeito em paralelo — não depende do systemd."""
    f = caminho.open("a+b")
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


# ─────────────────────────────────────────────────────────────────────────────
# Estado real (POST /v1/estado, situacao/1)
# ─────────────────────────────────────────────────────────────────────────────

CONTRATO_SITUACAO = "situacao/1"


class EstadoIndisponivel(Exception):
    """O documento situacao/1 não se conseguiu produzir localmente."""


def documento_de_estado(cfg: ConfigLoja) -> dict:
    """O documento situacao/1 desta loja, EXATAMENTE como o
    `situacao.py --json` o produz — não há segundo formato de estado.

    `loja_opcional`: uma loja acabada de provisionar (Fase 1) ainda não tem
    loja.toml, e é precisamente aí que o dashboard precisa de estado real.
    `so_leitura`: observar não cria a pasta de estado nem escreve marcas.
    """
    import situacao  # importa o runtime inteiro; só quando é preciso
    from nucleo.config import SO_A_BASE, carregar_config

    try:
        cfg_runtime = carregar_config(None, SO_A_BASE, so_leitura=True,
                                      loja_opcional=True)
        documento = situacao.situacao(cfg_runtime)
    except SystemExit as e:
        raise EstadoIndisponivel(f"configuração: {redigir(e)[:160]}") from None
    except Exception as e:  # noqa: BLE001 — qualquer falha local é «sem estado»
        raise EstadoIndisponivel(type(e).__name__) from None
    if documento.get("contrato") != CONTRATO_SITUACAO:
        raise EstadoIndisponivel("o documento não é situacao/1")
    if documento.get("loja") != cfg.slug:
        raise EstadoIndisponivel("o documento é de outra loja")
    return documento


def reportar_estado(cfg: ConfigLoja, canal) -> str:  # noqa: ANN001
    """POST /v1/estado. Devolve "ok" | "auth" | "config" | "transporte" |
    "local". O corpo da resposta só se lê num 200, e só o campo `projecao`."""
    try:
        documento = documento_de_estado(cfg)
    except EstadoIndisponivel as e:
        log("sincronizar.estado_indisponivel", causa=str(e)[:200])
        return "local"
    try:
        r = canal.post("/v1/estado", documento)
    except ErroTransporte as e:
        log("sincronizar.transporte", onde="estado", erro=redigir(e)[:200])
        return "transporte"
    if 200 <= r.status_code < 300:
        projecao = None
        try:
            dados = r.json()
            if isinstance(dados, dict):
                projecao = dados.get("projecao")
        except ValueError:
            pass
        log("sincronizar.estado", projecao=(
            projecao if projecao in ("atualizada", "obsoleta") else "?"))
        return "ok"
    if r.status_code in (401, 403):
        log("sincronizar.autenticacao", onde="estado", status=r.status_code)
        return "auth"
    log("sincronizar.estado_recusado", status=r.status_code)
    return "config" if 400 <= r.status_code < 500 else "transporte"


# ─────────────────────────────────────────────────────────────────────────────
# Entregas de comandos (GET /v1/comandos) — validação estrita
# ─────────────────────────────────────────────────────────────────────────────

# CONTRATO-API §«Comandos de loja»: o claim_nonce é um UUID v4 canónico
# (crypto.randomUUID(): minúsculas) — o POST do resultado recusa outra forma.
NONCE = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")
# O `command_id` é opaco para o contrato; o host só aceita um alfabeto que
# compõe um path sem ambiguidade (e percent-encoda-o na mesma). Fora dele a
# entrega é recusada sem POST — a lease expira e o sweep governa.
COMMAND_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
# O vocabulário de tipos é fechado no control plane (§3.3); aqui só a forma.
TIPO = re.compile(r"[a-z][a-z0-9_]{0,39}")
CHAVES_ENTREGA = frozenset(
    {"id", "tipo", "payload", "claim_nonce", "lease_expira_em", "tentativa"})

LIMITE_RESULTADO = 4096  # bytes do `resultado` serializado (comandos.js)
LIMITE_ERRO = 500        # caracteres, depois da redação (comandos.js)
MAX_REENVIOS = 5         # resultados por confirmar reenviados por invocação


class EntregaInvalida(Exception):
    """A resposta do GET não é interpretável com segurança (classe A: a
    identidade não se pode confiar). ZERO ledger, ZERO execução, ZERO POST —
    não se reporta com uma identidade que o próprio host considera
    inválida. A causa nomeia o campo, nunca o valor."""

    def __init__(self, causa: str) -> None:
        super().__init__(causa)
        self.causa = causa


@dataclass(frozen=True)
class Entrega:
    command_id: str
    tipo: str
    payload: object
    claim_nonce: str
    lease_expira_em: str
    numero: int


def _iso(valor: object) -> bool:
    if not isinstance(valor, str) or not valor:
        return False
    try:
        datetime.fromisoformat(valor)
    except ValueError:
        return False
    return True


def validar_entrega(dados: object) -> Entrega:
    """`{ "comandos": [ {id, tipo, payload, claim_nonce, lease_expira_em,
    tentativa} ] }` — fechado. Na beta há no máximo um comando em voo por
    loja; uma lista vazia num 200 (o vazio é 204) ou com mais de um também é
    uma resposta fora do contrato. O `payload` fica por validar aqui: um
    payload fora da forma com identidade válida é classe B (failed)."""
    if not isinstance(dados, dict) or set(dados) != {"comandos"}:
        raise EntregaInvalida("envelope")
    lista = dados["comandos"]
    if not isinstance(lista, list) or len(lista) != 1:
        raise EntregaInvalida("comandos")
    item = lista[0]
    if not isinstance(item, dict) or set(item) != CHAVES_ENTREGA:
        raise EntregaInvalida("comando")
    command_id = item["id"]
    if not isinstance(command_id, str) or not COMMAND_ID.fullmatch(command_id):
        raise EntregaInvalida("id")
    tipo = item["tipo"]
    if not isinstance(tipo, str) or not TIPO.fullmatch(tipo):
        raise EntregaInvalida("tipo")
    nonce = item["claim_nonce"]
    if not isinstance(nonce, str) or not NONCE.fullmatch(nonce):
        raise EntregaInvalida("claim_nonce")
    if not _iso(item["lease_expira_em"]):
        raise EntregaInvalida("lease_expira_em")
    numero = item["tentativa"]
    # bool É int em Python — e `tentativa: true` não é um número.
    if isinstance(numero, bool) or not isinstance(numero, int) or numero < 1:
        raise EntregaInvalida("tentativa")
    return Entrega(command_id=command_id, tipo=tipo, payload=item["payload"],
                   claim_nonce=nonce, lease_expira_em=item["lease_expira_em"],
                   numero=numero)


def _canonico(valor: object) -> str:
    """JSON canónico (chaves ordenadas, sem espaços) — a mesma forma a cada
    reentrega, independentemente da ordem das chaves no fio."""
    return json.dumps(valor, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def impressao(payload: object) -> str:
    """A identidade do conteúdo, sem o conteúdo: sha256 da forma canónica.
    É o que o ledger guarda do payload."""
    return hashlib.sha256(_canonico(payload).encode("utf-8")).hexdigest()


# ─────────────────────────────────────────────────────────────────────────────
# Executores — o dispatcher (vazio neste passe)
# ─────────────────────────────────────────────────────────────────────────────


class FalhaTransitoria(Exception):
    """O executor não conseguiu agora e pode conseguir depois (disco,
    serviço a reiniciar). Não se decide nada e NÃO se faz POST: o contrato
    diz que uma falha transitória não se reporta — a lease expira e o retry
    é do sweep. O efeito, sendo replay-safe, pode voltar a correr."""


class FalhaDeterministica(Exception):
    """Não se resolve repetindo (payload recusado pelo executor, pré-condição
    impossível). O desfecho `failed` é decidido e reportado. A mensagem vai
    para o campo `erro` depois de redigida: nunca pôr lá segredos nem PII."""


# Um executor recebe o payload (uma cópia) e devolve o `resultado` (dict,
# opcional). TEM de ser replay-safe: convergente por natureza ou protegido
# por uma guarda de idempotência própria — a janela efeito→prova reexecuta-o
# num crash. Registar aqui um executor não replay-safe é um bug de desenho.
Executor = Callable[[dict], "dict | None"]

ERRO_SEM_EXECUTOR = "tipo de comando sem executor neste host"
ERRO_PAYLOAD = "payload do comando fora da forma"


def _pasta_desta_loja() -> Path:
    """A pasta de estado da loja deste processo. O `LOJA_DIR` já foi
    validado por carregar_config_loja() nesta invocação (e é o mesmo que o
    systemd dá a todas as units da loja): a marca que o executor escreve é
    exatamente a que a passagem e o situacao.py leem (pausa.pasta_de)."""
    return pausa.pasta_de(Path((os.environ.get("LOJA_DIR") or "").strip()))


def _sem_payload(payload: dict) -> None:
    # `pausar` e `retomar` não levam nada: o que vier é fora do contrato.
    if payload:
        raise FalhaDeterministica(ERRO_PAYLOAD)


def executar_pausar(payload: dict) -> dict:
    """«Garantir pausada» — convergente: repetir não muda nada. Não toca em
    configuração, regime, bases nem timers (nucleo/pausa.py)."""
    _sem_payload(payload)
    pasta = _pasta_desta_loja()
    try:
        pausa.pausar(pasta)
    except OSError as x:
        raise FalhaTransitoria(type(x).__name__) from None
    if not pausa.esta_pausada(pasta):
        raise FalhaTransitoria("a marca de pausa não ficou no disco")
    return {"pausada": True}


def executar_retomar(payload: dict) -> dict:
    """«Garantir retomada» — convergente: sem marca, a loja volta a trabalhar
    exatamente como antes da pausa (nada mais tinha mudado)."""
    _sem_payload(payload)
    pasta = _pasta_desta_loja()
    try:
        pausa.retomar(pasta)
    except pausa.MarcaInvalida as x:
        raise FalhaDeterministica(str(x)) from None
    except OSError as x:
        raise FalhaTransitoria(type(x).__name__) from None
    if pausa.esta_pausada(pasta):
        raise FalhaTransitoria("a marca de pausa continua no disco")
    return {"pausada": False}


# Só executores REPLAY-SAFE (ver o topo). O GATE que o M2-E deixou para o
# primeiro executor real — a política de continuar para os comandos depois
# de o POST /v1/estado falhar ou ser recusado — foi reavaliado no M2-F: com
# efeitos reais, _sincronizar() já não pede comandos sem o relato aceite.
EXECUTORES: dict[str, Executor] = {
    "pausar": executar_pausar,
    "retomar": executar_retomar,
}


class LedgerIndisponivel(Exception):
    """O ledger de comandos falhou (abrir, transacionar, um invariante).
    FAIL CLOSED: nenhum efeito novo, nenhum GET novo nesta invocação."""


def _livro(fn, *args, **kwargs):  # noqa: ANN001, ANN002, ANN003, ANN202
    """Uma chamada ao ledger com a política fail-closed aplicada.
    IdentidadeDivergente passa tal e qual: tem tratamento próprio."""
    try:
        return fn(*args, **kwargs)
    except livro_comandos.IdentidadeDivergente:
        raise
    except (livro_comandos.ErroLivroComandos, sqlite3.Error, OSError,
            ValueError) as e:
        raise LedgerIndisponivel(redigir(e)) from e


def _redigir_valor(valor: object) -> object:
    """A redação pela forma, aplicada a cada texto (chaves incluídas) do
    resultado — antes de o guardar e de o enviar. A responsabilidade
    primária é do executor; isto é a rede."""
    if isinstance(valor, dict):
        return {redigir(k): _redigir_valor(v) for k, v in valor.items()}
    if isinstance(valor, list):
        return [_redigir_valor(v) for v in valor]
    if isinstance(valor, str):
        return redigir(valor)
    return valor


def _resultado_para_guardar(resultado: object) -> str | None:
    """O `resultado` de um executor em JSON canónico, ou None. Fora do
    contrato (não-objeto, não serializável, acima de 4 KB) → ValueError."""
    if resultado is None:
        return None
    if not isinstance(resultado, dict):
        raise ValueError("o resultado tem de ser um objeto")
    limpo = _redigir_valor(resultado)
    compacto = json.dumps(limpo, separators=(",", ":"), ensure_ascii=False)
    if len(compacto.encode("utf-8")) > LIMITE_RESULTADO:
        raise ValueError("resultado acima do limite")
    return _canonico(limpo)


def _erro_seguro(texto: object) -> str:
    """Redação ANTES do corte, como no control plane."""
    return redigir(texto)[:LIMITE_ERRO]


def _executar(con: sqlite3.Connection, e: Entrega,  # noqa: ANN202
              executados: list[str] | None = None):
    """O efeito ainda não está provado. Devolve o Efeito com o desfecho já
    decidido e DURÁVEL, ou uma string de desfecho da invocação quando não
    há decisão ("transitoria" | "local"). Um executor que correu até ao fim
    acrescenta o command_id a `executados` — o estado real mudou."""
    if not isinstance(e.payload, dict):
        log("sincronizar.payload_invalido", comando=e.command_id, tipo=e.tipo)
        return _livro(livro_comandos.registar_desfecho, con, e.command_id,
                      "failed", None, ERRO_PAYLOAD)
    executor = EXECUTORES.get(e.tipo)
    if executor is None:
        # Fail closed: nenhum side effect. O failed fecha o comando (é
        # definitivo) — a fila da loja nunca fica presa por falta de executor.
        log("sincronizar.sem_executor", comando=e.command_id, tipo=e.tipo)
        return _livro(livro_comandos.registar_desfecho, con, e.command_id,
                      "failed", None, ERRO_SEM_EXECUTOR)
    try:
        resultado = executor(dict(e.payload))
    except FalhaTransitoria as x:
        log("sincronizar.falha_transitoria", comando=e.command_id,
            tipo=e.tipo, erro=redigir(x)[:200])
        return "transitoria"
    except FalhaDeterministica as x:
        return _livro(livro_comandos.registar_desfecho, con, e.command_id,
                      "failed", None, _erro_seguro(x))
    except Exception as x:  # noqa: BLE001 — bug do executor: nada decidido
        log("sincronizar.executor_falhou", comando=e.command_id, tipo=e.tipo,
            erro=type(x).__name__)
        return "local"
    if executados is not None:
        executados.append(e.command_id)
    try:
        guardado = _resultado_para_guardar(resultado)
    except (ValueError, TypeError) as x:
        # O efeito ACONTECEU: o desfecho é succeeded. O que se perde é só o
        # resultado fora do contrato — bug do executor, dito em voz alta.
        log("sincronizar.resultado_descartado", comando=e.command_id,
            tipo=e.tipo, causa=type(x).__name__)
        guardado = None
    return _livro(livro_comandos.registar_desfecho, con, e.command_id,
                  "succeeded", guardado, None)


# ─────────────────────────────────────────────────────────────────────────────
# O POST do resultado e a classificação do acknowledgement
# ─────────────────────────────────────────────────────────────────────────────


def _corpo_resultado(efeito: livro_comandos.Efeito,
                     t: livro_comandos.Tentativa) -> dict:
    corpo: dict = {"claim_nonce": t.claim_nonce, "estado": efeito.desfecho}
    if efeito.resultado is not None:
        corpo["resultado"] = json.loads(efeito.resultado)
    if efeito.erro is not None:
        corpo["erro"] = efeito.erro
    return corpo


def enviar_resultado(con: sqlite3.Connection, canal,  # noqa: ANN001
                     efeito: livro_comandos.Efeito,
                     t: livro_comandos.Tentativa) -> str:
    """O POST do desfecho PERSISTIDO para ESTA entrega — reenviável à
    vontade: o servidor confirma a reentrega igual da mesma tentativa sem
    escrever. Devolve "ok" | "auth" | "config" | "transporte"."""
    try:
        corpo = _corpo_resultado(efeito, t)
    except ValueError as x:
        raise LedgerIndisponivel("resultado guardado ilegível") from x
    caminho = f"/v1/comandos/{quote(efeito.command_id, safe='')}/resultado"
    try:
        r = canal.post(caminho, corpo)
    except ErroTransporte as x:
        log("sincronizar.transporte", onde="resultado",
            comando=efeito.command_id, erro=redigir(x)[:200])
        return "transporte"
    classe = classificar(r.status_code)
    if classe == "confirmado":
        _livro(livro_comandos.confirmar, con, t)
        log("sincronizar.confirmado", comando=efeito.command_id,
            desfecho=efeito.desfecho)
        return "ok"
    if classe == "stale":
        # A entrega morreu no control plane: fecha-se localmente, o efeito
        # NÃO se repete. Uma entrega nova do mesmo comando reenvia o desfecho.
        _livro(livro_comandos.marcar_stale, con, t)
        log("sincronizar.stale", comando=efeito.command_id,
            status=r.status_code)
        return "ok"
    if r.status_code in (401, 403):
        log("sincronizar.autenticacao", onde="resultado",
            comando=efeito.command_id, status=r.status_code)
        return "auth"
    log("sincronizar.sem_confirmacao", comando=efeito.command_id,
        status=r.status_code)
    return classe


def processar(con: sqlite3.Connection, canal, e: Entrega,  # noqa: ANN001
              executados: list[str] | None = None) -> str:
    """Uma entrega validada: ledger → (executor replay-safe → prova) → POST."""
    try:
        efeito, t = _livro(
            livro_comandos.receber, con, command_id=e.command_id,
            claim_nonce=e.claim_nonce, tipo=e.tipo,
            impressao=impressao(e.payload), numero=e.numero,
            lease_expira_em=e.lease_expira_em)
    except livro_comandos.IdentidadeDivergente:
        # O mesmo command_id com outro conteúdo é uma impossibilidade do
        # contrato: nada se executa, nada se reporta. A lease expira.
        log("sincronizar.identidade_divergente", comando=e.command_id)
        return "local"
    if t.estado != "recebida":
        # Esta entrega já foi fechada (confirmada ou stale) e o GET voltou a
        # trazê-la: nada a fazer até o control plane a mudar.
        log("sincronizar.entrega_fechada", comando=e.command_id,
            estado=t.estado)
        return "ok"
    if efeito.desfecho is None:
        decidido = _executar(con, e, executados)
        if isinstance(decidido, str):
            return decidido
        efeito = decidido
    else:
        # Idempotência local por command_id: o efeito está provado — nunca
        # se reexecuta, e o desfecho persistido responde a esta entrega.
        log("sincronizar.ja_provado", comando=e.command_id,
            desfecho=efeito.desfecho)
    return enviar_resultado(con, canal, efeito, t)


def sincronizar_comandos(con: sqlite3.Connection, canal,  # noqa: ANN001
                         executados: list[str] | None = None) -> str:
    """Resume-first (reenvio dos desfechos por confirmar), depois no máximo
    uma entrega nova. Devolve o desfecho da fase de comandos."""
    for efeito, t in _livro(livro_comandos.por_confirmar, con, MAX_REENVIOS):
        desfecho = enviar_resultado(con, canal, efeito, t)
        if desfecho != "ok":
            # Sem confirmar o que já está decidido, não se pede trabalho novo.
            return desfecho
    try:
        r = canal.get("/v1/comandos")
    except ErroTransporte as x:
        log("sincronizar.transporte", onde="comandos", erro=redigir(x)[:200])
        return "transporte"
    if r.status_code == 204:
        log("sincronizar.sem_comandos")
        return "ok"
    if r.status_code in (401, 403):
        log("sincronizar.autenticacao", onde="comandos", status=r.status_code)
        return "auth"
    if r.status_code != 200:
        log("sincronizar.comandos_recusado", status=r.status_code)
        return "config" if 400 <= r.status_code < 500 else "transporte"
    try:
        dados = r.json()
    except ValueError:
        # JSONDecodeError e UnicodeDecodeError: corpo não interpretável.
        dados = None
    try:
        entrega = validar_entrega(dados)
    except EntregaInvalida as x:
        log("sincronizar.entrega_invalida", causa=x.causa)
        return "local"
    return processar(con, canal, entrega, executados)


# ─────────────────────────────────────────────────────────────────────────────
# A invocação
# ─────────────────────────────────────────────────────────────────────────────

_SAIDAS = {"ok": 0, "transporte": 1, "local": 1, "transitoria": 1,
           "config": 2, "auth": 2}


# ─────────────────────────────────────────────────────────────────────────────
# A fase de crédito de IA (BR-02) — só no modo CREDITO_IA=ativo
# ─────────────────────────────────────────────────────────────────────────────
#
# A cópia local da lease nunca é a autoridade: o control plane é. Aqui só se
# reporta o que o `consumo` mediu e se pede a lease seguinte. Nada se repete em
# laço: no máximo um POST /v1/utilizacao e um GET /v1/lease por invocação, e o
# timer é o retry. Nem valores, nem custos, nem tokens vão para os logs — só
# eventos, o lease_seq, estados HTTP e motivos.


def _agora() -> datetime:
    """O relógio da fase de crédito (indireção para os testes o fixarem)."""
    return datetime.now(timezone.utc)


def reportar_lease(con: sqlite3.Connection, canal,  # noqa: ANN001
                   agora: datetime) -> str:
    """O reporte da lease local viva, se já é devido. Devolve "ok" | "auth" |
    "config" | "transporte" | "local".

    Idempotente: o valor a reportar é CONGELADO (`reportado_micros`) antes do
    primeiro POST, por isso rede ou 5xx reenviam o MESMO corpo. 200 fecha a
    lease; 404/409 passam-na a «não reportável» (o consumo medido fica) e
    nunca se repetem.
    """
    lease = registo.lease_local_viva(con)
    if lease is None or not credito.deve_reportar(lease, agora):
        return "ok"
    seq = lease["lease_seq"]
    if lease["estado"] == "ativa":
        montante = lease["montante_micros"]
        no_teto: list[bool] = []

        def para_micros(linhas: list) -> int:
            medido = credito.medir_lease(linhas)
            if medido is None or medido > montante:
                no_teto.append(True)
            return credito.a_reportar(medido, montante)

        corte = credito.iso(agora - credito.MARGEM_EM_VOO)
        if not registo.congelar_reporte(con, seq, corte, para_micros):
            # Ainda há reservas em voo dentro da margem: espera-se.
            log("sincronizar.credito_reporte_em_espera", lease=seq)
            return "ok"
        if no_teto:
            log("sincronizar.credito_reporte_no_teto", lease=seq)
        lease = registo.lease_local_viva(con)
        if (lease is None or lease["lease_seq"] != seq
                or lease["estado"] != "a_reportar"):
            return "local"
    micros = lease["reportado_micros"]
    if micros is None:
        # a_reportar sem valor congelado: a cópia está incoerente. Fail closed.
        log("sincronizar.credito_reporte_sem_valor", lease=seq)
        return "local"
    try:
        r = canal.post("/v1/utilizacao", credito.corpo_utilizacao(seq, micros))
    except ErroTransporte as e:
        log("sincronizar.transporte", onde="utilizacao", erro=redigir(e)[:200])
        return "transporte"
    if 200 <= r.status_code < 300:
        try:
            dados = r.json()
        except ValueError:
            dados = None
        if r.status_code == 200 and credito.resposta_utilizacao_valida(dados):
            registo.fechar_lease_local(con, seq, "reportada",
                                       dados["estado"], credito.iso(agora))
            log("sincronizar.credito_reportado", lease=seq, estado=dados["estado"])
            return "ok"
        # Sem confirmação inteligível não se fecha: o reenvio é idempotente.
        log("sincronizar.credito_resposta_invalida", lease=seq,
            status=r.status_code)
        return "transporte"
    if r.status_code in (404, 409):
        motivo = ("lease-desconhecida" if r.status_code == 404
                  else "reporte-recusado")
        registo.fechar_lease_local(con, seq, "nao_reportavel", motivo,
                                   credito.iso(agora))
        log("sincronizar.credito_nao_reportavel", lease=seq,
            status=r.status_code)
        return "ok"
    if r.status_code in (401, 403):
        log("sincronizar.autenticacao", onde="utilizacao", status=r.status_code)
        return "auth"
    log("sincronizar.credito_reporte_recusado", lease=seq, status=r.status_code)
    return "config" if 400 <= r.status_code < 500 else "transporte"


def pedir_lease(con: sqlite3.Connection, canal,  # noqa: ANN001
                agora: datetime) -> str:
    """O GET /v1/lease, só quando não há lease local viva. Devolve "ok" |
    "auth" | "config" | "transporte" | "local". Um único pedido."""
    if registo.lease_local_viva(con) is not None:
        return "ok"
    try:
        r = canal.get("/v1/lease")
    except ErroTransporte as e:
        log("sincronizar.transporte", onde="lease", erro=redigir(e)[:200])
        return "transporte"
    if r.status_code == 204:
        log("sincronizar.credito_sem_credito")
        return "ok"
    if r.status_code in (401, 403):
        log("sincronizar.autenticacao", onde="lease", status=r.status_code)
        return "auth"
    if r.status_code != 200:
        log("sincronizar.credito_lease_recusada", status=r.status_code)
        return "config" if 400 <= r.status_code < 500 else "transporte"
    try:
        dados = r.json()
    except ValueError:
        dados = None
    try:
        lease = credito.validar_lease(dados, agora)
    except credito.LeaseInvalida as x:
        # Recusada sem efeitos: nada se escreve com uma lease fora do contrato.
        log("sincronizar.credito_lease_invalida", causa=x.causa)
        return "local"
    if not registo.guardar_lease_local(
            con, lease["lease_seq"], lease["montante_micros"],
            lease["moeda_comercial"], lease["expira_em"], credito.iso(agora)):
        log("sincronizar.credito_lease_recusada_localmente",
            lease=lease["lease_seq"])
        return "local"
    log("sincronizar.credito_lease", lease=lease["lease_seq"])
    return "ok"


def sincronizar_credito(cfg: ConfigLoja, canal) -> str:  # noqa: ANN001
    """A fase de crédito: reporta e depois pede. Devolve o desfecho da fase.

    Sem a base do assistente não há nada a reportar nem onde guardar uma
    lease: não a cria (quem a cria é a passagem) e não pede nada.
    """
    caminho = cfg.pasta_estado / "assistente.db"
    if not caminho.is_file():
        log("sincronizar.credito_sem_base")
        return "ok"
    try:
        con = registo.abrir_db(caminho)
    except (sqlite3.Error, OSError, ValueError) as e:
        log("sincronizar.credito_local_indisponivel", erro=type(e).__name__)
        return "local"
    try:
        agora = _agora()
        reporte = reportar_lease(con, canal, agora)
        if reporte == "auth":
            return reporte  # a credencial não serve: nada mais se pede
        pedido = pedir_lease(con, canal, agora)
        return max(reporte, pedido, key=_SAIDAS.__getitem__)
    except (sqlite3.Error, OSError, ValueError, credito.ErroCredito) as e:
        log("sincronizar.credito_local_indisponivel", erro=type(e).__name__)
        return "local"
    finally:
        con.close()


def _abrir_canal(cfg: ConfigLoja) -> agente_http.CanalAgente:
    """O canal partilhado com o AGENT_TOKEN desta loja (indireção para os
    testes injetarem um dublê)."""
    return agente_http.CanalAgente(cfg.base_url, cfg.agent_token)


def _sincronizar(cfg: ConfigLoja, canal) -> int:  # noqa: ANN001
    estado = reportar_estado(cfg, canal)
    if estado == "auth":
        return 2  # fail closed: a credencial não serve, nada mais se pede
    if estado != "ok":
        # M2-F: com executores reais, nenhum comando corre numa invocação
        # cujo estado real o control plane não aceitou — o efeito ficava sem
        # confirmação no dashboard. O comando espera na fila (lease/sweep) e
        # o timer volta a tentar daqui a 2 minutos.
        log("sincronizar.comandos_adiados", causa=estado)
        return _SAIDAS[estado]
    try:
        con = livro_comandos.abrir(
            livro_comandos.caminho_da_loja(cfg.pasta_estado))
    except (livro_comandos.ErroLivroComandos, sqlite3.Error, OSError) as e:
        # FAIL CLOSED: sem ledger não há GET (um GET reclama uma tentativa
        # que não se podia registar) nem efeitos.
        log("sincronizar.ledger_indisponivel", causa=redigir(e)[:200])
        return max(_SAIDAS[estado], 1)
    executados: list[str] = []
    try:
        try:
            comandos = sincronizar_comandos(con, canal, executados)
        except LedgerIndisponivel as e:
            log("sincronizar.ledger_indisponivel", causa=redigir(e)[:200])
            comandos = "local"
    finally:
        con.close()
    saida = max(_SAIDAS[estado], _SAIDAS[comandos])
    if executados:
        # O estado real mudou nesta invocação: reporta-o já, para o
        # dashboard o confirmar sem esperar pelo timer seguinte.
        saida = max(saida, _SAIDAS[reportar_estado(cfg, canal)])
    return saida


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(
        description="O sincronizador de uma loja (M2-E). Invocado pelo "
        "sincronizar@<slug>.timer: reporta o estado real e processa no "
        "máximo um comando.").parse_args(argv)
    saida_utf8()
    cfg, causa = carregar_config_loja()
    if cfg is None:
        # Fail closed: a causa nomeia a regra, nunca o valor; zero requests.
        log("sincronizar.config_invalida", causa=causa)
        return 2
    definir_loja(cfg.slug)
    try:
        lock = _adquirir_lock(cfg.pasta_estado / NOME_LOCK)
    except OSError as e:
        log("sincronizar.lock_indisponivel", erro=type(e).__name__)
        return 1
    if lock is None:
        log("sincronizar.ocupado")
        return 0
    try:
        canal = _abrir_canal(cfg)
        try:
            saida = _sincronizar(cfg, canal)
            if cfg.credito and saida != 2:
                # A fase de crédito corre DEPOIS de tudo o que já existia e
                # nunca com auth/config falhados; no máximo 1 POST e 1 GET.
                saida = max(saida, _SAIDAS[sincronizar_credito(cfg, canal)])
            return saida
        finally:
            canal.fechar()
    finally:
        lock.close()


if __name__ == "__main__":
    sys.exit(main())
