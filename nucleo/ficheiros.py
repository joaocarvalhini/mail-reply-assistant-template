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
`escrever_atomico` publica o conteúdo novo inteiro ou nada: temp criado por
`tempfile.mkstemp` no MESMO diretório → write+flush+fsync do ficheiro →
chmod da política de permissões → os.replace → fsync do diretório. Um crash
em qualquer ponto deixa ou o ficheiro antigo íntegro ou o novo íntegro.

O temp é **exclusivo e imprevisível** (mkstemp: nome aleatório + O_EXCL):
nunca se abre, trunca ou segue um path preexistente — um ficheiro humano,
um symlink ou um hardlink com um nome que «pareça nosso» é intocável. E o
único temp que uma falha remove é o que a própria invocação acabou de criar:
ter sido devolvido pelo mkstemp É a prova de posse. Órfãos deixados por um
crash NÃO são varridos por wildcard — sem prova durável de posse, um órfão
no disco é preferível a apagar dados humanos (HIGH 1/2 da revisão 2 do M2-C).

O fsync do diretório é a garantia de durabilidade do rename. Em POSIX uma
falha real dele PROPAGA: tratar «consegui escrever mas não sei se sobrevive
a um ciclo de energia» como sucesso deixava o ledger avançar por cima de um
estado que pode evaporar. No Windows não há fsync de diretório — o rename
dentro do mesmo volume é a garantia disponível, e o alvo do M2 é um host
Linux.

Duas companheiras fecham as janelas que o retry expõe:

- `sincronizar_ficheiro`: um destino que JÁ existe com os bytes certos não
  está provado durável (o crash pode ter sido depois do rename e antes do
  fsync); o caminho «inalterado» sincroniza ficheiro + diretório antes de
  confirmar.
- `criar_diretorio`: um mkdir novo também precisa do fsync do PAI — é lá
  que vive a entrada que liga o diretório novo à árvore. Sincroniza a cadeia
  toda, de cada retry, sem depender de saber o que a tentativa anterior
  confirmou.

Permissões (política por caller)
--------------------------------
O mkstemp cria o temp 0o600 — um segredo nunca passa por um inode permissivo.
Antes do rename aplica-se a política do caller:

- `modo` explícito (o env com o AGENT_TOKEN usa 0o600): aplicado sempre; em
  POSIX uma falha ao garanti-lo ABORTA a escrita (no Windows o chmod só toca
  no bit read-only e a proteção real é a ACL da conta — aí é best-effort);
- sem `modo` (ficheiros normais da admissão, ficha, backups): reescrita
  **preserva o modo do ficheiro existente**; ficheiro novo nasce 0o644, o
  contrato que o `write_bytes` anterior produzia sob o umask comum.

O dono não se copia: o ficheiro final fica com o utilizador que escreve, como
em qualquer reescrita feita por esse utilizador. Não se faz chown — seria
privilegiado ou silenciosamente impossível.
"""

from __future__ import annotations

import os
import tempfile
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


def sincronizar_ficheiro(caminho: Path) -> None:
    """fsync de um ficheiro JÁ publicado e do diretório que o contém.

    A presença dos bytes certos no disco não prova durabilidade: um crash
    anterior pode ter publicado o rename sem o fsync final. Num retry, o
    caminho «já existe / inalterado» chama isto ANTES de o passo se poder
    confirmar (HIGH 2 da revisão 3 do M2-C). No Windows o fsync de ficheiro
    exige um handle com escrita; o de diretório é no-op, como no resto do
    módulo. Em POSIX uma falha real propaga.
    """
    fd = os.open(caminho, os.O_RDONLY if os.name != "nt" else os.O_RDWR)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    _fsync_diretorio(caminho.parent)


def criar_diretorio(pasta: Path) -> None:
    """mkdir -p com durabilidade estrutural (HIGH 3 da revisão 3 do M2-C).

    Criar um diretório e fazer-lhe fsync não chega: a ENTRADA que o liga à
    árvore vive no diretório pai, e é o fsync do pai que a torna durável.
    Depois do mkdir sincroniza-se cada diretório do caminho até à raiz
    (relativa ou absoluta) — num retry em que tudo já existe, a mesma
    sincronização re-prova o que a tentativa anterior pode não ter conseguido
    confirmar, sem marcadores nem timestamps. Em POSIX uma falha real
    propaga; no Windows o fsync de diretório é no-op (política do módulo).
    """
    pasta.mkdir(parents=True, exist_ok=True)
    for nivel in (pasta, *pasta.parents):
        _fsync_diretorio(nivel)


def _permissoes_garantidas() -> bool:
    """Onde uma falha de chmod é um erro e não um detalhe. Lido a cada
    chamada: os testes simulam POSIX no Windows."""
    return os.name != "nt"


def _aplicar_modo(caminho: Path, modo: int) -> None:
    """A política de permissões é garantida em POSIX (falhar aborta) e
    best-effort no Windows, onde o chmod só toca no bit read-only."""
    if _permissoes_garantidas():
        os.chmod(caminho, modo)
    else:
        try:
            os.chmod(caminho, modo)
        except OSError:
            pass


def _modo_final(caminho: Path, modo: int | None) -> int:
    """A política por caller: o modo pedido; ou, sem pedido, o modo do
    ficheiro existente (reescrita preserva), ou 0o644 para um ficheiro novo
    (o contrato do `write_bytes` sob umask comum)."""
    if modo is not None:
        return modo
    try:
        return caminho.stat().st_mode & 0o777
    except OSError:
        return 0o644


def escrever_atomico(caminho: Path, conteudo: bytes, modo: int | None = None) -> None:
    """Publica `conteudo` em `caminho` inteiro ou nada.

    O diretório de destino tem de existir — quem cria estrutura fá-lo antes,
    explicitamente. Em qualquer falha, o temp removido é apenas o que esta
    invocação criou (o mkstemp provou que é nosso).
    """
    final = _modo_final(caminho, modo)
    fd, tmp_str = tempfile.mkstemp(
        prefix=f".{caminho.name}.tmp-", dir=str(caminho.parent))
    tmp = Path(tmp_str)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(conteudo)
            f.flush()
            os.fsync(f.fileno())
        _aplicar_modo(tmp, final)
        os.replace(tmp, caminho)
        _fsync_diretorio(caminho.parent)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def sincronizar_arvore(pasta: Path) -> None:
    """fsync de todos os ficheiros e diretórios de uma árvore recém-criada,
    os mais profundos primeiro — a durabilidade que o rename a seguir
    pressupõe. Sem isto, uma árvore publicada por rename podia evaporar num
    ciclo de energia mesmo assim (HIGH 4 da revisão 2 do M2-C).

    O fsync de ficheiro aplica-se em qualquer plataforma; o de diretório é
    no-op onde não existe (Windows). Em POSIX uma falha real propaga.
    """
    entradas = sorted(pasta.rglob("*"), key=lambda p: len(p.parts),
                      reverse=True)
    for entrada in entradas:
        if entrada.is_symlink() or not entrada.exists():
            continue
        if entrada.is_dir():
            _fsync_diretorio(entrada)
        else:
            # No Windows o fsync exige um handle com escrita; o ficheiro não
            # é modificado — só se garante a durabilidade do que lá está.
            fd = os.open(entrada,
                         os.O_RDONLY if os.name != "nt" else os.O_RDWR)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    _fsync_diretorio(pasta)
