"""Escrita atómica e durável de ficheiros — a primitiva partilhada do host.

Para quê, e porquê aqui
-----------------------
O provisionador (M2-C) gera ficheiros cuja ausência ou truncagem não pode ser
confundida com trabalho humano: um `politicas.md` escrito a meio por um crash
tem um sha desconhecido e o gerador retê-lo-ia como «editado à mão» — um
side effect falhado ficaria indistinguível de um válido, e o passo acabaria
confirmado por cima de conteúdo partido. A mesma primitiva serve a captura do
AGENT_TOKEN (`env/<slug>.env`) e a ficha (`admissao/ficha.py`).

O contrato
----------
`escrever_atomico` publica o conteúdo novo inteiro ou nada: temp com nome
pontilhado no MESMO diretório → write+flush+fsync do ficheiro → os.replace →
fsync do diretório. Um crash em qualquer ponto deixa ou o ficheiro antigo
íntegro ou o novo íntegro; o temp órfão é apagado pelo chamador (o
provisionador varre `.*.tmp-*` à entrada dos passos) ou na falha imediata.

O fsync do diretório é a garantia de durabilidade do rename. Em POSIX uma
falha real dele PROPAGA: tratar «consegui escrever mas não sei se sobrevive
a um ciclo de energia» como sucesso deixava o ledger avançar por cima de um
estado que pode evaporar (HIGH 4 da revisão do M2-C). No Windows não há fsync
de diretório — o rename dentro do mesmo volume é a garantia disponível, e o
_alvo_ do M2 é um host Linux.
"""

from __future__ import annotations

import os
from pathlib import Path

# Lido a cada chamada (não fixado no import): os testes simulam POSIX no
# Windows para exercitar o caminho de falha real.
def _fsync_diretorio_suportado() -> bool:
    return os.name != "nt"


def _fsync_diretorio(pasta: Path) -> None:
    """Confirma a durabilidade do rename. Em POSIX, uma falha real é um erro
    e propaga; onde a operação não existe (Windows), é no-op."""
    if not _fsync_diretorio_suportado():
        return
    fd = os.open(pasta, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def escrever_atomico(caminho: Path, conteudo: bytes, modo: int | None = None) -> None:
    """Publica `conteudo` em `caminho` inteiro ou nada.

    `modo`, quando dado, é aplicado ao temp antes do rename (best-effort: no
    Windows o chmod só toca no bit de read-only). O diretório de destino tem
    de existir — quem cria estrutura fá-lo antes, explicitamente.
    Em qualquer falha o temp é removido antes de a exceção propagar.
    """
    tmp = caminho.parent / f".{caminho.name}.tmp-{os.getpid()}"
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(conteudo)
            f.flush()
            os.fsync(f.fileno())
        if modo is not None:
            try:
                os.chmod(tmp, modo)
            except OSError:
                pass  # Windows: a proteção real é a ACL da conta
        os.replace(tmp, caminho)
        _fsync_diretorio(caminho.parent)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
