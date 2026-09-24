#!/usr/bin/env python3
"""O provisionador do host — agente oneshot invocado por timer (M2-C).

Uma invocação: retoma a tentativa pendente se houver uma (resume-first);
senão faz claim de um job, captura o AGENT_TOKEN em disco de forma atómica,
regista a tentativa no ledger local (`nucleo/livro.py`), executa os passos
idempotentes da Fase 1 reportando cada um, e entrega o resultado final. O
timer é o loop e a política de retry de fundo: cada invocação continua onde
a anterior ficou, sem adivinhar.

A identidade de uma tentativa é `(job_id, claim_nonce)` — atribuída pelo
servidor, nunca inventada aqui. 404/409 a escrever progresso ou resultado
matam a tentativa localmente (stale terminal); 401/403 são configuração do
host (a tentativa fica intacta para retomar quando a credencial for
corrigida); o resto é transporte e o tick seguinte repete.

Segredos: o HOST_TOKEN vive em `env/.host.env` (600) e vai só no header
Authorization, e só depois de AGENTE_URL validada; o AGENT_TOKEN chega uma
vez na resposta do claim e é capturado em `env/<slug>.env` (600) antes de
qualquer escrita ao ledger. Nenhum dos dois entra em logs, exceções, no
ledger ou em argumentos de subprocessos. O que vai para logs e para o campo
`erro` passa por redigir().

Fora de scope, de propósito: `sincronizar.py` e o ledger de comandos são
M2-E; a ativação da loja (Fase 2) é um comando posterior. Isto instala
apenas o necessário para a loja passar a existir no host.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from nucleo.config import ler_ambiente, slug_valido

# ─────────────────────────────────────────────────────────────────────────────
# Configuração do processo (fail-closed)
# ─────────────────────────────────────────────────────────────────────────────

# O ficheiro de ambiente DO HOST: HOST_TOKEN + AGENTE_URL. O nome começa por
# "." e por isso nunca colide com o `env/<slug>.env` de uma loja (os slugs
# começam por letra ou dígito). Criado à mão no bootstrap, modo 600.
ENV_HOST = Path("env/.host.env")

# A forma que o registar-host.mjs emite (256 bits, base64url sem padding) e
# que o claim entrega como agent_token. É também a regra de redação: qualquer
# sequência desta forma com 43+ caracteres é tratada como segredo.
_TOKEN_FORMA = re.compile(r"[A-Za-z0-9_-]{43,}")
TOKEN_CHARS = 43

# O que o servidor gera (crypto.randomUUID) para job.id e claim_nonce. O
# job_id entra no URL dos POSTs de passo/resultado — validar a forma é o que
# torna a composição do path segura por construção.
_UUID = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)

TIPO_JOB = "provisionar"
VERSAO_PAYLOAD = "provisionar/3"


@dataclass(frozen=True)
class ConfigHost:
    """A configuração validada do host. Só existe depois de passar todas as
    regras — um valor por validar nunca chega a um request."""
    base_url: str
    host_token: str


def _url_utilizavel(url: str) -> str | None:
    """A base URL validada, ou None. Regras (plano M2-C, H.2): scheme
    exatamente https, hostname obrigatório, sem userinfo, sem query, sem
    fragment, path vazio ou `/`, port opcional. O bearer nunca sai para uma
    origin que não passe aqui."""
    try:
        p = urlparse(url.strip())
        port = p.port  # levanta ValueError se o porto for inválido
    except ValueError:
        return None
    if p.scheme != "https" or not p.hostname:
        return None
    if p.username is not None or p.password is not None:
        return None
    if p.query or p.fragment or p.path not in ("", "/"):
        return None
    return f"https://{p.hostname}" + (f":{port}" if port else "")


def carregar_config_host(caminho: Path = ENV_HOST) -> tuple[ConfigHost | None, str]:
    """Lê e valida o env do host. (config, "") ou (None, causa).

    A causa nunca contém valores: diz-se QUE falhou («HOST_TOKEN fora da
    forma»), nunca o que lá estava. Qualquer falha aqui é exit 2 com zero
    requests — uma config inválida não se tenta na mesma.
    """
    if not caminho.is_file():
        return None, f"{caminho} em falta"
    valores = ler_ambiente(caminho)
    token = (valores.get("HOST_TOKEN") or "").strip()
    if not token:
        return None, "HOST_TOKEN em falta"
    if len(token) != TOKEN_CHARS or not _TOKEN_FORMA.fullmatch(token):
        return None, "HOST_TOKEN fora da forma"
    url = (valores.get("AGENTE_URL") or "").strip()
    if not url:
        return None, "AGENTE_URL em falta"
    base = _url_utilizavel(url)
    if base is None:
        return None, "AGENTE_URL fora da forma"
    return ConfigHost(base_url=base, host_token=token), ""


# ─────────────────────────────────────────────────────────────────────────────
# Redação (defesa em profundidade — o servidor já redige pela mesma forma)
# ─────────────────────────────────────────────────────────────────────────────


def redigir(texto: object) -> str:
    """Qualquer sequência com a forma de um token vira [redigido].

    A regra primária continua a ser nunca construir mensagens com segredos;
    isto é a rede para a mensagem de exceção que ninguém previu. UUIDs (36
    chars) não são apanhados — não são segredos, são identidade.
    """
    return _TOKEN_FORMA.sub("[redigido]", str(texto))


# ─────────────────────────────────────────────────────────────────────────────
# Validação do claim (payload `provisionar/3`)
# ─────────────────────────────────────────────────────────────────────────────
#
# Duas classes separadas (clarificação 4 da aprovação do M2-C):
#
# A) ESTRUTURA/IDENTIDADE inválida — job_id, claim_nonce, tipo, versão do
#    envelope, slug (escolhe paths): ZERO captura, ZERO ledger, ZERO POST de
#    resultado (não se reporta com uma identidade que o próprio host
#    considera inválida). Log sanitizado, exit 1; lease/sweep recuperam.
#
# B) SEMÂNTICA do payload inválida — nome, desired_revision, agent_token:
#    a identidade é válida, por isso o host PODE e DEVE reportar `failed`
#    com essa identidade. A captura não acontece (o token é inválido); a
#    tentativa nasce `failed` e só é «retomada» para reenviar o resultado,
#    que não usa o token.


class ClaimInvalido(Exception):
    """Classe A: a resposta do claim não é interpretável com segurança."""

    def __init__(self, causa: str) -> None:
        # A causa nomeia o campo, nunca o valor.
        super().__init__(causa)
        self.causa = causa


def _iso_parseavel(valor: object) -> bool:
    if not isinstance(valor, str) or not valor:
        return False
    try:
        datetime.fromisoformat(valor)
    except ValueError:
        return False
    return True


def validar_identidade(dados: object) -> tuple[str, str, str, dict]:
    """Classe A. Devolve (job_id, claim_nonce, lease_expira_em, payload)."""
    if not isinstance(dados, dict) or not isinstance(dados.get("job"), dict):
        raise ClaimInvalido("envelope sem job")
    job = dados["job"]
    job_id = job.get("id")
    if not isinstance(job_id, str) or not _UUID.fullmatch(job_id):
        raise ClaimInvalido("job.id")
    if job.get("tipo") != TIPO_JOB:
        raise ClaimInvalido("job.tipo")
    nonce = job.get("claim_nonce")
    if not isinstance(nonce, str) or not _UUID.fullmatch(nonce):
        raise ClaimInvalido("claim_nonce")
    lease = job.get("lease_expira_em")
    if not _iso_parseavel(lease):
        raise ClaimInvalido("lease_expira_em")
    payload = job.get("payload")
    if not isinstance(payload, dict):
        raise ClaimInvalido("payload")
    if payload.get("versao") != VERSAO_PAYLOAD:
        raise ClaimInvalido("payload.versao")
    slug = payload.get("slug")
    if not isinstance(slug, str) or not slug_valido(slug):
        raise ClaimInvalido("payload.slug")
    return job_id, nonce, lease, payload


def validar_payload(payload: dict) -> str | None:
    """Classe B. None = válido; string = causa curta para o `failed` (nome do
    campo, nunca o valor)."""
    nome = payload.get("nome")
    if not isinstance(nome, str) or not nome.strip():
        return "payload inválido: nome"
    revisao = payload.get("desired_revision")
    # bool É int em Python — e "desired_revision: true" não é uma revisão.
    if isinstance(revisao, bool) or not isinstance(revisao, int) or revisao < 0:
        return "payload inválido: desired_revision"
    token = payload.get("agent_token")
    if (not isinstance(token, str) or len(token) != TOKEN_CHARS
            or not _TOKEN_FORMA.fullmatch(token)):
        return "payload inválido: agent_token"
    return None
