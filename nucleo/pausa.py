"""A pausa de uma loja (M2-F) — o efeito real dos comandos `pausar`/`retomar`.

    estado/<loja>/pausada      existe  → a loja está pausada
                               ausente → a loja trabalha como antes

Uma marca e mais nada. Pausar NÃO toca no env da loja (tem o AGENT_TOKEN),
no loja.toml, no regime, no `DRY_RUN`, nas bases nem nos timers: nada de
configuração se perde e nada se desprovisiona. Retomar é apagar a marca — a
loja volta exatamente ao estado em que estava, porque nada mais mudou.

Quem escreve: só o `sincronizar.py`, pelos executores de `pausar`/`retomar`,
que correm como `assistente` sem privilégios (sem `systemctl`): é por isso
que a pausa é uma marca lida pelo trabalho e não timers desligados. Todas as
units da loja são `oneshot` e cada passagem relê o disco (§10.2) — a marca
vale a partir da passagem seguinte; uma passagem já a correr termina.

Quem lê:

- as entradas do trabalho agendado — a passagem (`assistente@`), o aquecer
  (`assistente-aquecer@`), as perguntas (`assistente-perguntas@`) e o fecho
  do ciclo (`assistente-ciclo@`) — saem com 0 logo depois de carregarem a
  configuração, antes de abrirem a base ou falarem com a rede
  (`sair_se_pausada`). Uma saída
  limpa, não uma falha: sem OnFailure nem alertas por uma loja pausada;
- o `situacao.py`, que a relata no `situacao/1` (`pausada`) — é daí, e só
  daí, que o dashboard sabe que a loja está pausada.

A `manutencao@` (cópia da base e purga RGPD) continua: é local, não lê a
caixa nem chama o modelo, e parar a purga acumulava correspondência de
clientes além da janela declarada.

Ambos os efeitos são convergentes («garantir pausada», «garantir retomada»):
repeti-los não muda nada — é o que o transporte de comandos exige (§5,
invariante replay-safe). Na dúvida, pausada: uma marca que não se consegue
confirmar ausente conta como presente (fail closed).
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

from nucleo.config import ESTADO
from nucleo.ficheiros import (
    _fsync_diretorio, escrever_atomico, sincronizar_ficheiro,
)
from nucleo.texto import log

NOME = "pausada"
CONTEUDO = b"pausada\n"


class MarcaInvalida(OSError):
    """Existe `pausada` mas não é um ficheiro regular (uma pasta, um symlink,
    um FIFO…): não se apaga o que não se escreveu. Não se resolve repetindo."""


def pasta_de(raiz: Path) -> Path:
    """A pasta de estado da loja cuja pasta é `raiz` — a mesma derivação de
    `pasta_de_estado()`, sem tocar no disco."""
    return ESTADO / raiz.name


def marca(pasta_estado: Path) -> Path:
    return pasta_estado / NOME


def esta_pausada(pasta_estado: Path) -> bool:
    """Presente (ficheiro, symlink ou outra coisa) → pausada. Só a ausência
    PROVADA (FileNotFoundError) conta como a trabalhar: um erro a ler
    (permissões, E/S) é pausada — nunca se retoma trabalho por não se
    conseguir ver a marca."""
    try:
        os.lstat(marca(pasta_estado))
    except FileNotFoundError:
        return False
    except OSError:
        return True
    return True


def pausar(pasta_estado: Path) -> None:
    """Garante a marca, durável. Já presente → só re-prova a durabilidade
    (um crash anterior pode ter publicado o rename sem o fsync)."""
    caminho = marca(pasta_estado)
    try:
        modo = os.lstat(caminho).st_mode
    except FileNotFoundError:
        escrever_atomico(caminho, CONTEUDO)
        return
    if stat.S_ISREG(modo):
        sincronizar_ficheiro(caminho)
    else:
        # Presente e não é um ficheiro: a loja já está pausada (esta_pausada
        # diz True), e não se reescreve o que não se escreveu.
        _fsync_diretorio(pasta_estado)


def retomar(pasta_estado: Path) -> None:
    """Garante a ausência da marca, durável. Já ausente → só o fsync do
    diretório (a remoção anterior pode não ter chegado ao disco). Presente e
    não regular → MarcaInvalida, sem apagar nada."""
    caminho = marca(pasta_estado)
    try:
        modo = os.lstat(caminho).st_mode
    except FileNotFoundError:
        _fsync_diretorio(pasta_estado)
        return
    # Só se apaga o que esta ferramenta escreve: um ficheiro regular. O
    # lstat olha para o próprio objeto (nunca para o destino de um symlink);
    # um symlink, uma pasta, um FIFO, um socket ou um device ficam como estão
    # e a loja continua pausada (esta_pausada diz True).
    if not stat.S_ISREG(modo):
        raise MarcaInvalida("a marca de pausa não é um ficheiro")
    caminho.unlink(missing_ok=True)
    _fsync_diretorio(pasta_estado)


def sair_se_pausada(raiz: Path, ferramenta: str) -> None:
    """A guarda das entradas do trabalho agendado, logo depois do
    carregar_config() (que não fala com a rede): com a loja pausada, sai com
    0 ANTES de abrir a base, falar com o correio, o comércio ou o modelo."""
    if esta_pausada(pasta_de(raiz)):
        log("pausada", ferramenta=ferramenta)
        raise SystemExit(0)
