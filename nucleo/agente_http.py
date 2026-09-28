"""As primitivas neutras de quem fala com o plano de agente.

Dois clientes falam com `agente.<dominio>` e nenhum pode ter uma cópia
própria destas regras: o provisionador (M2-C, por host, `HOST_TOKEN`) e o
sincronizador (M2-E, por loja, `AGENT_TOKEN`). O que aqui vive não sabe
qual das duas credenciais transporta, nem que rotas existem — a autenticação
e o vocabulário de cada plano ficam em quem chama:

- a forma de um token (256 bits, base64url sem padding: 43 caracteres) e a
  redação pela forma, que é a mesma regra do control plane;
- a forma de um UUID de identidade (job_id, claim_nonce);
- a validação da AGENTE_URL — o bearer nunca sai para uma origin que não
  passe aqui;
- o canal HTTP: httpx com timeout explícito, TLS sempre verificado, sem
  seguir redirects, bearer só no header Authorization, retentativa de
  429/5xx partilhada (nucleo/http.py) e exceções de rede convertidas numa
  só classe sanitizada;
- a classificação de uma resposta de escrita (confirmado / stale / config /
  transporte).

Nunca se lê nem se loga o corpo de uma resposta de erro aqui: é quem chama
que decide o que parsear, e só nos casos 2xx do seu contrato.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

import httpx

from nucleo.http import _com_retentativa

# A forma que o registar-host.mjs e o claim emitem (256 bits, base64url sem
# padding). É também a regra de redação: qualquer sequência desta forma com
# 43+ caracteres é tratada como segredo.
TOKEN_FORMA = re.compile(r"[A-Za-z0-9_-]{43,}")
TOKEN_CHARS = 43

# O que o servidor gera (crypto.randomUUID) para job.id e claim_nonce. Um
# identificador que entra num URL tem a forma validada antes: é o que torna a
# composição do path segura por construção.
UUID = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)


def token_valido(token: object) -> bool:
    """Exatamente a forma de um token emitido pelo control plane."""
    return (isinstance(token, str) and len(token) == TOKEN_CHARS
            and TOKEN_FORMA.fullmatch(token) is not None)


def url_utilizavel(url: str) -> str | None:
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


def redigir(texto: object) -> str:
    """Qualquer sequência com a forma de um token vira [redigido].

    A regra primária continua a ser nunca construir mensagens com segredos;
    isto é a rede para a mensagem de exceção que ninguém previu. UUIDs (36
    chars) não são apanhados — não são segredos, são identidade.
    """
    return TOKEN_FORMA.sub("[redigido]", str(texto))


class ErroTransporte(Exception):
    """A chamada HTTP não obteve resposta utilizável: rede em baixo, timeout,
    ou exceção do cliente depois das retentativas de nucleo/http.py. O timer
    é o retry de fundo; nada fica fingido em nenhum ledger."""


# 400/405/413: bug nosso (o pedido não cumpre o contrato). 401/403: a
# credencial ou o âmbito estão errados — configuração do host.
STATUS_CONFIG = frozenset({400, 401, 403, 405, 413})


def classificar(status: int) -> str:
    """A classe de uma resposta a uma escrita de tentativa (matriz F do
    M2-C, a mesma para os comandos de loja): 2xx → confirmado; 404/409 → a
    tentativa está morta (stale); 400/401/403/405/413 → configuração ou bug
    nosso (a tentativa fica intacta); o resto → transporte, o timer repete."""
    if 200 <= status < 300:
        return "confirmado"
    if status in (404, 409):
        return "stale"
    if status in STATUS_CONFIG:
        return "config"
    return "transporte"


class CanalAgente:
    """O transporte partilhado: httpx com timeout explícito e TLS sempre
    verificado (default — nenhum caminho desativa a verificação), sem seguir
    redirects (um 3xx nunca leva o bearer para outra origin). O bearer vai só
    no header Authorization e só para uma base URL que passou em
    url_utilizavel — o construtor recusa outra coisa, sem dizer o valor.
    429/5xx passam pela retentativa partilhada; exceções de rede viram
    ErroTransporte, redigidas."""

    TIMEOUT = 30.0

    def __init__(self, base_url: str, token: str) -> None:
        if url_utilizavel(base_url) != base_url:
            raise ValueError("base URL por validar — o bearer não sai.")
        if not token_valido(token):
            raise ValueError("token fora da forma — o bearer não sai.")
        self._http = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=self.TIMEOUT,
            follow_redirects=False,
        )

    def fechar(self) -> None:
        self._http.close()

    def _pedir(self, pedido) -> httpx.Response:  # noqa: ANN001 — callable sem args
        try:
            return _com_retentativa(pedido)
        except httpx.HTTPError as e:
            raise ErroTransporte(redigir(e)) from e

    def post(self, path: str, corpo: dict) -> httpx.Response:
        return self._pedir(lambda: self._http.post(path, json=corpo))

    def get(self, path: str) -> httpx.Response:
        return self._pedir(lambda: self._http.get(path))
