"""O URI de leitura de uma base SQLite.

Camada 2. Num URI `file:`, o `#` e o `?` fecham o caminho e o `%` abre uma
sequência de escape: sem escrever o caminho, uma pasta como `loja #1` fazia o
SQLite abrir outro ficheiro. É o único sítio que escreve o URI só de leitura:
o nucleo/registo.py, o nucleo/livro.py, o nucleo/livro_comandos.py e o
descoberta/registo.py usam-no (`quote(..., safe='/:')`).

Existe como módulo à parte para o descoberta/ o poder usar sem importar
`urllib` -- a guarda de test_descoberta.py proíbe esse import em todo o
pacote, e o que aqui se faz é só escrever um caminho, não falar com a rede.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote


def uri_so_leitura(caminho: Path) -> str:
    """`file:<caminho escrito>?mode=ro`, para `sqlite3.connect(..., uri=True)`."""
    return f"file:{quote(caminho.as_posix(), safe='/:')}?mode=ro"
