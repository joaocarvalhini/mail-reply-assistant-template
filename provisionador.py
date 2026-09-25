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

import argparse
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import httpx

from admissao import ficha, gerar, guardas
from descoberta import registo as descoberta_registo
from descoberta.candidatos import ErroCandidato
from nucleo import livro
from nucleo import registo as nucleo_registo
from nucleo.config import ESTADO, LOJAS, ler_ambiente, pasta_de_estado, slug_valido
from nucleo.ficheiros import escrever_atomico
from nucleo.http import _com_retentativa
from nucleo.texto import definir_loja, log, saida_utf8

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
    try:
        valores = ler_ambiente(caminho)
    except (OSError, UnicodeError) as e:
        # Um ficheiro ilegível ou não-UTF-8 é configuração inválida como
        # qualquer outra: causa sanitizada (o TIPO do erro, nunca o conteúdo
        # — que pode ter segredos), exit 2, zero requests.
        return None, f"{caminho} ilegível ({type(e).__name__})"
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


# ─────────────────────────────────────────────────────────────────────────────
# Falhas classificadas (F do plano — quatro classes, nunca uma política única)
# ─────────────────────────────────────────────────────────────────────────────


class FalhaDeterministica(Exception):
    """Não se resolve repetindo: slug inválido, dono divergente, guardas do
    molde, ficha corrompida, helper adulterado. O desfecho é um resultado
    `failed` persistido e reportado — passa sempre pelo servidor."""


class FalhaTransitoria(Exception):
    """Pode resolver-se sozinha ou com reparo: disco, permissões, sqlite das
    bases da loja, systemctl. Com o ledger saudável é bounded
    (MAX_FALHAS_LOCAIS); sem ele, fail closed."""


class LedgerIndisponivel(Exception):
    """O state store falhou (abrir, transacionar, ou uma contradição interna).
    FAIL CLOSED: a invocação aborta sem claim, sem side effects novos e sem
    persistência alternativa — o lease/sweep do servidor governa a ownership
    até a persistência ser reparada (D.5.9)."""


class ErroTransporte(Exception):
    """A chamada HTTP não obteve resposta utilizável: rede em baixo, timeout,
    ou exceção do cliente depois das retentativas de nucleo/http.py. O timer
    é o retry de fundo; nada fica fingido no ledger."""


MAX_FALHAS_LOCAIS = 5


def _escrita_livro(fn, *args):  # noqa: ANN001, ANN202 — wrapper tipado pelo retorno
    """Uma chamada ao ledger com a política fail-closed aplicada: qualquer
    falha (sqlite, IO, ou um invariante recusado pelo próprio livro) vira
    LedgerIndisponivel e aborta a invocação. Não há contador em memória nem
    persistência alternativa — a garantia bounded só existe com o contador
    persistido."""
    try:
        return fn(*args)
    except (livro.ErroLivro, sqlite3.Error, OSError) as e:
        raise LedgerIndisponivel(redigir(e)) from e


# ─────────────────────────────────────────────────────────────────────────────
# Escrita atómica e captura do token (E.2a — a exceção «antes do ledger»)
# ─────────────────────────────────────────────────────────────────────────────

ENV_DIR = Path("env")

# As quatro chaves que o provisioning impõe no env da loja, nesta ordem, no
# topo do ficheiro. O resto da configuração operacional chega pela desired
# config (M2-E/M4), não por aqui.
CHAVES_ENV = ("LOJA_DIR", "REGIME", "DRY_RUN", "AGENT_TOKEN")


def _merge_env(slug: str, token: str, existente: str) -> str:
    """O conteúdo final de `env/<slug>.env`: as nossas quatro chaves no topo,
    por ordem fixa; tudo o resto preservado verbatim (comentários, linhas
    vazias, chaves desconhecidas). Linhas com uma chave nossa — incluindo a
    variante `export CHAVE=` que o dotenv lê — são substituídas, nunca
    duplicadas. Idempotente: fundir um ficheiro já fundido devolve os mesmos
    bytes."""
    nossas = {
        "LOJA_DIR": f"lojas/{slug}",
        "REGIME": "ensaio",
        "DRY_RUN": "true",
        "AGENT_TOKEN": token,
    }
    resto: list[str] = []
    for linha in existente.splitlines():
        base = linha.strip()
        if base.startswith("export "):
            base = base[7:].lstrip()
        chave = base.split("=", 1)[0].strip() if "=" in base else ""
        if chave not in nossas:
            resto.append(linha)
    topo = [f"{chave}={nossas[chave]}" for chave in CHAVES_ENV]
    return "\n".join(topo + resto) + "\n"


def _escrever_atomico(alvo: Path, conteudo: bytes) -> None:
    """A captura do AGENT_TOKEN: a primitiva partilhada com o modo 600
    obrigatório — o ficheiro tem um segredo desde o primeiro byte. Um crash
    nunca expõe ficheiro parcial: ou o antigo íntegro, ou o novo íntegro.
    Mantida com nome próprio porque os testes patcheiam ESTA função."""
    escrever_atomico(alvo, conteudo, modo=0o600)


def capturar_token(slug: str, token: str) -> None:
    """E.2a — a captura durável do segredo do claim, ANTES do registo da tentativa no ledger
    (a exceção única e deliberada à ordem «ledger primeiro», D.5.1).

    Não é progresso e não vai ao ledger: é o que torna a tentativa retomável.
    Corolário invariante: nunca existe no ledger uma tentativa retomável cujo
    token não esteja em disco. Um crash a meio nunca expõe ficheiro parcial;
    temps órfãos do nosso padrão são limpos à entrada. Se isto falhar, o token
    morre com o processo e o lease/reclaim do servidor governa (W0/W2/W6)."""
    ENV_DIR.mkdir(parents=True, exist_ok=True)
    alvo = ENV_DIR / f"{slug}.env"
    for orfao in ENV_DIR.glob(f".{slug}.env.tmp-*"):
        try:
            orfao.unlink()
        except OSError:
            pass
    anterior = alvo.read_bytes() if alvo.is_file() else b""
    conteudo = _merge_env(slug, token, anterior.decode("utf-8")).encode("utf-8")
    if conteudo == anterior:
        return  # já capturado: no-op
    _escrever_atomico(alvo, conteudo)


# ─────────────────────────────────────────────────────────────────────────────
# Os passos locais (E) — todos idempotentes, todos classificados
# ─────────────────────────────────────────────────────────────────────────────


def _passo_token_env(slug: str) -> None:
    """E.2b — confirma que o env da loja está capturado e impõe o merge.

    Todo o input vem do disco (o token NÃO está no ledger, por desenho), por
    isso o passo comporta-se igual na primeira execução e num resume: lê o
    token do ficheiro, exige a forma válida e reconcilia o conteúdo — no-op
    quando a captura já escreveu o esperado. Sem ficheiro ou sem token válido
    a tentativa é irrecuperável localmente: falha determinística."""
    alvo = ENV_DIR / f"{slug}.env"
    if not alvo.is_file():
        raise FalhaDeterministica(
            f"{alvo}: em falta — a captura do claim não está no disco")
    try:
        anterior = alvo.read_bytes()
    except OSError as e:
        raise FalhaTransitoria(f"{alvo}: {redigir(e)}") from e
    try:
        existente = anterior.decode("utf-8")
    except UnicodeDecodeError:
        raise FalhaDeterministica(f"{alvo}: não é UTF-8") from None
    token = (ler_ambiente(alvo).get("AGENT_TOKEN") or "").strip()
    if len(token) != TOKEN_CHARS or not _TOKEN_FORMA.fullmatch(token):
        raise FalhaDeterministica(f"{alvo}: sem AGENT_TOKEN válido")
    conteudo = _merge_env(slug, token, existente).encode("utf-8")
    if conteudo != anterior:
        try:
            _escrever_atomico(alvo, conteudo)
        except OSError as e:
            raise FalhaTransitoria(f"{alvo}: {redigir(e)}") from e
    try:
        os.chmod(alvo, 0o600)
    except OSError:
        pass


def _passo_estado_dir(slug: str) -> None:
    """E.3 — `estado/<slug>/` com a marca de dono. Idempotente por construção;
    um dono divergente é um conflito real e não se corrige em silêncio:
    `_confirmar_dono` termina o processo, que aqui é o provisionador inteiro,
    por isso o SystemExit é convertido em falha determinística."""
    try:
        pasta_de_estado(LOJAS / slug, criar=True)
    except SystemExit as e:
        raise FalhaDeterministica(redigir(e)) from None
    except OSError as e:
        raise FalhaTransitoria(redigir(e)) from e


def _limpar_temps(pasta: Path) -> None:
    """Apaga temps órfãos do nosso padrão `.*.tmp-*` (crash entre o temp e o
    rename). Só debaixo da pasta dada, só o nosso padrão; uma falha a remover
    um órfão não pode impedir o passo — o próximo arranque tenta outra vez."""
    if not pasta.is_dir():
        return
    for orfao in pasta.rglob(".??*.tmp-*"):
        try:
            if orfao.is_dir() and not orfao.is_symlink():
                shutil.rmtree(orfao, ignore_errors=True)
            else:
                orfao.unlink(missing_ok=True)
        except OSError:
            pass


def _passo_lojas_dir(slug: str) -> None:
    """E.4 — o esqueleto de `lojas/<slug>/` renderizado do molde, com a ficha
    gravada e os sha registados. Com a ficha vazia da Fase 1, `loja.toml`
    fica `retido` (não há BLOQUEANTES): a loja existe mas não fica operável —
    exatamente o «instalar apenas o necessário». Idempotente por comparação
    de bytes; edições humanas ficam retidas pela proteção de posse do gerar.

    As escritas do gerar/ficha são atómicas (nucleo/ficheiros.py): um crash
    nunca deixa um ficheiro parcial que no retry seria retido como «editado
    à mão» — o temp órfão é varrido à entrada e o ficheiro converge para os
    bytes canónicos."""
    destino = LOJAS / slug
    _limpar_temps(destino)
    _limpar_temps(ESTADO / slug)
    try:
        f = ficha.carregar(slug)
        ficheiros = gerar.plano(f, destino, producao=True)
        gerar.verificar(ficheiros, destino, f)
        gerar.escrever(ficheiros, destino, f)
        ficha.gravar(f, origem="provisionamento")
    except guardas.GuardaFalhou as e:
        raise FalhaDeterministica(redigir(e)) from e
    except SystemExit as e:
        raise FalhaDeterministica(redigir(e)) from None
    except ValueError as e:
        # ficha.json corrompida (JSONDecodeError) ou molde sem bloqueantes
        raise FalhaDeterministica(redigir(e)) from e
    except OSError as e:
        raise FalhaTransitoria(redigir(e)) from e


def _passo_bases(slug: str) -> None:
    """E.5 — `assistente.db` e `descoberta.db` criadas/migradas já, «para a
    falha aparecer aqui e não às 04:30» (§7.2). Ambas idempotentes por
    construção. Ligações fechadas no fim, em LIFO (o Windows tranca)."""
    conexoes: list[sqlite3.Connection] = []
    try:
        conexoes.append(
            nucleo_registo.abrir_db(ESTADO / slug / "assistente.db"))
        conexoes.append(descoberta_registo.abrir_db(
            descoberta_registo.caminho_da_loja(slug)))
    except (descoberta_registo.ErroEsquema, ErroCandidato) as e:
        raise FalhaDeterministica(redigir(e)) from e
    except SystemExit as e:
        raise FalhaDeterministica(redigir(e)) from None
    except (sqlite3.Error, OSError) as e:
        raise FalhaTransitoria(redigir(e)) from e
    finally:
        for con in reversed(conexoes):
            con.close()


# E.6 — o ato privilegiado é UMA operação (`systemctl enable --now`) através
# de um helper instalado pelo bootstrap humano, root-owned e fora da árvore
# mutável. Nenhum processo a correr como `assistente` copia units nem escreve
# em /usr/local.
HELPER_SINCRONIZAR = Path(
    "/usr/local/libexec/mail-reply-assistant/ativar-sincronizar")

# Indireção para os testes: o pre-check nunca segue symlinks (lstat, não
# stat) e o sudo nunca recebe mais do que o slug validado.
_lstat = os.lstat


def _cadeia_helper(helper: Path = HELPER_SINCRONIZAR) -> list[Path]:
    """O helper e os pais até `/usr` (inclusive). A raiz não se exige."""
    cadeia = [helper]
    for pai in helper.parents:
        if pai.parent == pai:
            break
        cadeia.append(pai)
        if pai == Path("/usr"):
            break
    return cadeia


def _verificar_helper() -> None:
    """O pre-check endurecido (Finding 3 da Rev3), ANTES de qualquer sudo:
    lstat do helper e de cada elemento da cadeia — rejeita symlink, exige
    regular file (helper) ou diretório (pais), dono root, sem escrita por
    group/other. Divergência → FalhaDeterministica e ZERO sudo. Ausência →
    FalhaTransitoria (o bootstrap pode ainda não ter acontecido)."""
    import stat
    cadeia = _cadeia_helper()
    for i, componente in enumerate(cadeia):
        try:
            st = _lstat(componente)
        except OSError as e:
            raise FalhaTransitoria(
                f"helper por instalar ou ilegível ({componente.name})") from e
        modo = st.st_mode
        if stat.S_ISLNK(modo):
            raise FalhaDeterministica(f"helper: {componente} é um symlink")
        if i == 0 and not stat.S_ISREG(modo):
            raise FalhaDeterministica(
                f"helper: {componente} não é um ficheiro regular")
        if i > 0 and not stat.S_ISDIR(modo):
            raise FalhaDeterministica(
                f"helper: {componente} não é um diretório")
        if st.st_uid != 0:
            raise FalhaDeterministica(
                f"helper: {componente} não pertence a root")
        if modo & 0o022:
            raise FalhaDeterministica(
                f"helper: {componente} é escrito por group/other")


def _sudo_ativar(slug: str) -> None:
    """A única chamada privilegiada de todo o M2-C: o helper recebe apenas o
    slug (nunca paths, nunca segredos — argv é visível em `ps`)."""
    subprocess.run(
        ["sudo", "-n", str(HELPER_SINCRONIZAR), slug],
        check=True, capture_output=True, timeout=60)


def _passo_sincronizar_timer(slug: str) -> None:
    """E.6 — ativa `sincronizar@<slug>.timer`. O pre-check lstat da cadeia
    corre como `assistente` antes do sudo; o helper (root-owned) valida o
    slug outra vez e executa apenas o enable --now. Enquanto sincronizar.py
    não existir, o ConditionPathExists da unit faz cada disparo ser um skip
    limpo. Falha (helper ausente, sudoers por configurar, systemctl falha) →
    transitória e bounded; helper adulterado → determinística, zero sudo."""
    _verificar_helper()
    try:
        _sudo_ativar(slug)
    except (subprocess.SubprocessError, OSError) as e:
        raise FalhaTransitoria(redigir(e)) from e


# A ordem fixa dos passos (E). `payload_validado` não tem side effect
# reexecutável: a sua linha nasce com a tentativa (D.5.2).
PASSOS = (
    livro.PASSO_PAYLOAD_VALIDADO,
    "token_env",
    "estado_dir",
    "lojas_dir",
    "bases",
    "sincronizar_timer",
)

_SIDE_EFFECTS = {
    "token_env": _passo_token_env,
    "estado_dir": _passo_estado_dir,
    "lojas_dir": _passo_lojas_dir,
    "bases": _passo_bases,
    "sincronizar_timer": _passo_sincronizar_timer,
}


def _adotar_claim(
    con: sqlite3.Connection, job_id: str, nonce: str, lease: str, payload: dict
) -> livro.Tentativa:
    """O nascimento local de uma tentativa: captura do token ANTES do registo
    no ledger (D.5.1). Se a captura falhar não há linha nenhuma e o token
    morre com o processo; se o registo falhar, o env fica com o token e o
    claim seguinte converge por merge (W2). A stale defensiva das `running`
    anteriores do MESMO job acontece na mesma transação dessa escrita
    (clarificação 1)."""
    capturar_token(str(payload["slug"]), str(payload["agent_token"]))
    return _escrita_livro(
        livro.registar_tentativa, con, job_id, nonce, str(payload["slug"]),
        lease)


# ─────────────────────────────────────────────────────────────────────────────
# O runner de duas fases (C/D.5)
# ─────────────────────────────────────────────────────────────────────────────

_STATUS_CONFIG = frozenset({400, 401, 403, 405, 413})


def _classificar(status: int) -> str:
    """A classe de uma resposta a um POST de passo/resultado (matriz F):
    2xx → confirmado; 404/409 → a tentativa está morta (stale); 400/401/403/
    405/413 → configuração do host ou bug nosso (a tentativa fica intacta);
    o resto → transporte, o timer repete."""
    if 200 <= status < 300:
        return "confirmado"
    if status in (404, 409):
        return "stale"
    if status in _STATUS_CONFIG:
        return "config"
    return "transporte"


def _fresco(con: sqlite3.Connection, t: livro.Tentativa) -> livro.Tentativa:
    fresco = _escrita_livro(livro.obter, con, t.job_id, t.claim_nonce)
    if fresco is None:  # inalcançável sem corrupção externa
        raise LedgerIndisponivel("a tentativa desapareceu do ledger a meio.")
    return fresco


def enviar_resultado(con: sqlite3.Connection, t: livro.Tentativa, cliente) -> str:  # noqa: ANN001
    """O POST do resultado persistido — reenviável à vontade: o servidor
    responde `{idempotente: true}` à reentrega igual da mesma tentativa. Um
    crash antes do 2xx repete o MESMO resultado; nunca se decide outro."""
    try:
        r = cliente.resultado(t.job_id, t.estado, t.erro, t.claim_nonce)
    except ErroTransporte as e:
        log("provisionador.transporte", loja=t.loja, job=t.job_id,
            tentativa=t.claim_nonce[:8], onde="resultado",
            erro=redigir(e)[:200])
        return "transporte"
    classe = _classificar(r.status_code)
    if classe == "confirmado":
        _escrita_livro(livro.marcar_ack, con, t)
        log("provisionador.concluida", loja=t.loja, job=t.job_id,
            tentativa=t.claim_nonce[:8], estado=t.estado)
        return "concluida"
    if classe == "stale":
        _escrita_livro(livro.marcar_stale, con, t)
        log("provisionador.stale", loja=t.loja, job=t.job_id,
            tentativa=t.claim_nonce[:8], onde="resultado",
            status=r.status_code)
        return "stale"
    log("provisionador.sem_confirmacao", loja=t.loja, job=t.job_id,
        tentativa=t.claim_nonce[:8], onde="resultado", status=r.status_code)
    return classe


def _terminar_falha(
    con: sqlite3.Connection, t: livro.Tentativa, cliente,  # noqa: ANN001
    passo: str, erro: str,
) -> str:
    """Falha determinística ou orçamento esgotado: o resultado `failed` é
    persistido ANTES do POST (ordem congelada) e depois entregue."""
    _escrita_livro(livro.persistir_resultado, con, t, "failed", erro)
    log("provisionador.falhou", loja=t.loja, job=t.job_id,
        tentativa=t.claim_nonce[:8], passo=passo, erro=erro[:200])
    return enviar_resultado(con, _fresco(con, t), cliente)


def executar_ou_retomar(con: sqlite3.Connection, t: livro.Tentativa, cliente) -> str:  # noqa: ANN001
    """Executa ou retoma a tentativa. Devolve o desfecho da invocação:
    "concluida" | "stale" | "config" | "transporte" | "falha_local".

    As duas fases de cada passo (D.5.3): `ack_em` → skip total; `feito_em`
    sem `ack_em` → só se reenvia o POST, o side effect NÃO se repete; sem
    linha → executa/reconcilia, persiste `feito_em` DEPOIS do efeito, envia.
    A única reexecução possível é a janela side-effect→`feito_em` e é
    convergente. LedgerIndisponivel propaga-se sempre: fail closed."""
    if t.estado in ("succeeded", "failed"):
        # Resultado decidido e persistido, ACK em falta: reenvio idempotente,
        # sem reexecutar nada.
        return enviar_resultado(con, t, cliente)
    for nome in PASSOS:
        row = livro.passo(con, t, nome)
        if row is not None and row.ack_em:
            continue
        if row is None:
            if nome == livro.PASSO_PAYLOAD_VALIDADO:
                # Inalcançável sem corrupção externa: a escrita da tentativa
                # grava esta linha na mesma transação (D.5.2).
                raise LedgerIndisponivel(
                    "tentativa running sem a linha payload_validado")
            try:
                _SIDE_EFFECTS[nome](t.loja)
            except FalhaDeterministica as e:
                return _terminar_falha(con, t, cliente, nome, redigir(e)[:500])
            except FalhaTransitoria as e:
                erro = redigir(e)[:500]
                falhas = _escrita_livro(livro.registar_falha, con, t, erro)
                if falhas >= MAX_FALHAS_LOCAIS:
                    log("provisionador.orcamento_esgotado", loja=t.loja,
                        job=t.job_id, tentativa=t.claim_nonce[:8],
                        passo=nome, falhas=falhas)
                    return _terminar_falha(con, t, cliente, nome, erro)
                log("provisionador.falha_local", loja=t.loja, job=t.job_id,
                    tentativa=t.claim_nonce[:8], passo=nome, falhas=falhas,
                    erro=erro[:200])
                return "falha_local"
            _escrita_livro(livro.marcar_passo_feito, con, t, nome)
        # FASE 2 — feito_em garantido em disco (agora ou de um resume).
        try:
            r = cliente.passo(t.job_id, nome, t.claim_nonce)
        except ErroTransporte as e:
            log("provisionador.transporte", loja=t.loja, job=t.job_id,
                tentativa=t.claim_nonce[:8], onde=f"passo {nome}",
                erro=redigir(e)[:200])
            return "transporte"
        classe = _classificar(r.status_code)
        if classe == "confirmado":
            _escrita_livro(livro.marcar_passo_ack, con, t, nome)
            log("provisionador.passo", loja=t.loja, job=t.job_id,
                tentativa=t.claim_nonce[:8], passo=nome)
            continue
        if classe == "stale":
            _escrita_livro(livro.marcar_stale, con, t)
            log("provisionador.stale", loja=t.loja, job=t.job_id,
                tentativa=t.claim_nonce[:8], onde=f"passo {nome}",
                status=r.status_code)
            return "stale"
        # "config" (400/401/403/405/413): a tentativa fica intacta e pendente
        # — clarificação 3. Só um 404/409 autoritativo a mata.
        log("provisionador.sem_confirmacao", loja=t.loja, job=t.job_id,
            tentativa=t.claim_nonce[:8], onde=f"passo {nome}",
            status=r.status_code)
        return classe
    _escrita_livro(livro.persistir_resultado, con, t, "succeeded")
    return enviar_resultado(con, _fresco(con, t), cliente)


# ─────────────────────────────────────────────────────────────────────────────
# O cliente HTTP real (só usado pelo main; os testes injetam um dublê)
# ─────────────────────────────────────────────────────────────────────────────


class ClienteAgente:
    """httpx com timeout explícito e TLS sempre verificado (default — nenhum
    caminho desativa a verificação). O bearer vai só no header Authorization
    e só para a AGENTE_URL já validada. 429/5xx passam pela retentativa
    partilhada de nucleo/http.py; exceções de rede viram ErroTransporte.

    Nunca se lê nem se loga `response.text` fora do parse do claim 200: é aí
    que o AGENT_TOKEN viaja em plaintext. Em erros, só o status_code."""
    TIMEOUT = 30.0

    def __init__(self, cfg: ConfigHost) -> None:
        self._http = httpx.Client(
            base_url=cfg.base_url,
            headers={"Authorization": f"Bearer {cfg.host_token}"},
            timeout=self.TIMEOUT,
        )

    def fechar(self) -> None:
        self._http.close()

    def _post(self, path: str, corpo: dict) -> httpx.Response:
        try:
            return _com_retentativa(lambda: self._http.post(path, json=corpo))
        except httpx.HTTPError as e:
            raise ErroTransporte(redigir(e)) from e

    def claim(self) -> tuple[int, object]:
        """(status, dados). `dados` é o JSON parseado num 200, None no resto
        — incluindo um 200 cujo corpo não é JSON, que o chamador trata como
        claim malformado (clarificação 4A)."""
        r = self._post("/v1/provisioning/claim", {})
        if r.status_code != 200:
            return r.status_code, None
        try:
            return 200, r.json()
        except ValueError:
            # JSONDecodeError E UnicodeDecodeError (bytes inválidos num 200):
            # ambas são subclasses de ValueError e ambas significam «corpo
            # não interpretável com segurança» → claim malformado.
            return 200, None

    def passo(self, job_id: str, nome: str, nonce: str) -> httpx.Response:
        # O job_id é UUID validado no claim: a composição do path é segura
        # por construção.
        return self._post(f"/v1/provisioning/{job_id}/passo",
                          {"passo": nome, "claim_nonce": nonce})

    def resultado(self, job_id: str, estado: str, erro: str | None,
                  nonce: str) -> httpx.Response:
        corpo: dict[str, str] = {"estado": estado, "claim_nonce": nonce}
        if erro:
            corpo["erro"] = erro
        return self._post(f"/v1/provisioning/{job_id}/resultado", corpo)


# ─────────────────────────────────────────────────────────────────────────────
# O lock global do host (D.6)
# ─────────────────────────────────────────────────────────────────────────────

LOCK_HOST = ESTADO / ".host" / "provisionador.lock"


def _adquirir_flock(caminho: Path = LOCK_HOST):
    """Um lock global por host, LOCK_NB, segurado durante TODA a invocação
    (HTTP incluído) — é o que torna impossível a janela «N1 escreve o token
    por cima do de N2 no mesmo disco» (G.1). Ocupado → None. O kernel
    liberta-o se o processo morrer: não há lock fantasma."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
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
# A invocação (C)
# ─────────────────────────────────────────────────────────────────────────────

_SAIDAS = {
    "concluida": 0,
    "stale": 0,      # a tentativa morreu, a invocação cumpriu
    "transporte": 1,
    "falha_local": 1,
    "config": 2,
}


def _invocar(con: sqlite3.Connection, cliente) -> int:  # noqa: ANN001
    """Uma invocação: retoma a tentativa pendente se houver (resume-first);
    senão faz claim de um job. Um job por invocação — o timer é o loop."""
    t = livro.tentativa_pendente(con)
    if t is None:
        try:
            status, dados = cliente.claim()
        except ErroTransporte as e:
            log("provisionador.transporte", onde="claim",
                erro=redigir(e)[:200])
            return 1
        if status == 204:
            log("provisionador.sem_trabalho")
            return 0
        if status in _STATUS_CONFIG:
            # 400/405/413: bug nosso. 401/403: configuração do host. Em
            # nenhum caso se toca no ledger nem se repete na mesma invocação.
            log("provisionador.config", onde="claim", status=status)
            return 2
        if status != 200:
            log("provisionador.transporte", onde="claim", status=status)
            return 1
        try:
            job_id, nonce, lease, payload = validar_identidade(dados)
        except ClaimInvalido as e:
            # Clarificação 4A: identidade inválida → ZERO captura, ZERO
            # ledger, ZERO POST de resultado. Lease/sweep recuperam.
            log("provisionador.claim_invalido", causa=e.causa)
            return 1
        causa = validar_payload(payload)
        if causa is not None:
            # Clarificação 4B: a identidade É válida, por isso o failed é
            # reportado. A captura não acontece (o token é inválido) e o
            # reenvio do resultado não precisa dele.
            t = _escrita_livro(livro.registar_tentativa_falhada, con, job_id,
                               nonce, str(payload["slug"]), lease, causa)
            log("provisionador.falhou", loja=t.loja, job=job_id,
                tentativa=nonce[:8], erro=causa[:200])
            return _SAIDAS[enviar_resultado(con, t, cliente)]
        try:
            t = _adotar_claim(con, job_id, nonce, lease, payload)
        except (OSError, UnicodeError) as e:
            # A captura falhou: sem linha no ledger, o token morre com o
            # processo, lease/reclaim governam (W6).
            log("provisionador.captura_falhou", loja=str(payload["slug"]),
                job=job_id, tentativa=nonce[:8], erro=redigir(e)[:200])
            return 1
        log("provisionador.claim", loja=t.loja, job=job_id,
            tentativa=nonce[:8])
    return _SAIDAS[executar_ou_retomar(con, t, cliente)]


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(
        description="O provisionador do host (M2-C). Invocado por timer; "
        "retoma a tentativa pendente ou faz claim de um job e executa os "
        "passos idempotentes da Fase 1.").parse_args(argv)
    saida_utf8()
    definir_loja("provisionador")
    cfg, causa = carregar_config_host()
    if cfg is None:
        # Fail-closed: a causa nomeia o campo, nunca o valor; zero requests.
        log("provisionador.config_invalida", causa=causa)
        return 2
    lock = _adquirir_flock()
    if lock is None:
        log("provisionador.ocupado")
        return 0
    try:
        try:
            con = livro.abrir(livro.caminho_padrao())
        except (livro.ErroLivro, sqlite3.Error, OSError) as e:
            # FAIL CLOSED (D.5.9): zero claim, zero side effects, zero
            # persistência alternativa. O host está incapaz de provisionar
            # até a persistência ser reparada; lease/sweep governam.
            log("provisionador.ledger_indisponivel", causa=redigir(e)[:200])
            return 1
        try:
            cliente = ClienteAgente(cfg)
            try:
                return _invocar(con, cliente)
            except LedgerIndisponivel as e:
                log("provisionador.ledger_indisponivel",
                    causa=redigir(e)[:200])
                return 1
            finally:
                cliente.fechar()
        finally:
            con.close()
    finally:
        lock.close()


if __name__ == "__main__":
    sys.exit(main())
