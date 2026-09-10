#!/usr/bin/env python3
"""Avisa quando a passagem falhou. Chamado pelo systemd via OnFailure=, nunca
à mão -- ver Finding M-6: hoje uma falha repetida só se descobre a olhar
para o journalctl.

Funciona em duas camadas:

1. Escreve sempre para o stderr (vai para o journal, com o carimbo de erro
   do próprio systemd) -- não depende de nada estar configurado.
2. Se ALERTA_WEBHOOK_URL estiver definido no ambiente da loja -- o
   `env/<loja>.env` apontado pelo ENV_FILE da unidade, ou o `.env` da pasta
   quando não há ENV_FILE -- envia também um POST com o texto em bruto no
   corpo. É o formato que https://ntfy.sh espera (grátis,
   sem conta, sem chave: basta escolher um nome de tópico e assinar no
   telemóvel ou no browser) -- mas serve qualquer endpoint que aceite um
   POST de texto simples.

Sem ALERTA_WEBHOOK_URL, o assistente continua a funcionar exatamente como
antes: só fica mais visível no journal. Configurar o webhook é uma decisão
de operação (que canal o lojista/a equipa vigia), por isso fica de fora até
alguém a tomar -- não vem escolhido à partida.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import httpx


def ultimas_linhas(unidade: str, n: int = 15) -> str:
    """Best-effort: se o journalctl não estiver disponível ou falhar, o alerta
    sai na mesma -- sem contexto é pior do que sem alerta nenhum, mas não é
    motivo para este próprio script falhar."""
    try:
        r = subprocess.run(
            ["journalctl", "-u", unidade, "-n", str(n), "--no-pager"],
            capture_output=True, text=True, timeout=10,
        )
        return r.stdout.strip() or "(journalctl não devolveu linhas)"
    except Exception as exc:
        return f"(não foi possível ler o journal: {type(exc).__name__}: {exc})"


def qual_unidade() -> str:
    """Que unidade falhou, por ordem de fiabilidade.

    O systemd põe MONITOR_UNIT no ambiente de quem é chamado por OnFailure=
    (desde a v244), e é a fonte certa: nomeia sempre a unidade que falhou de
    facto, sem ninguém ter de a configurar.

    Isto importa porque o guia manda renomear as unidades por loja quando há
    mais do que uma no mesmo servidor (assistente-nome.service). Com a
    omissão fixa, o alerta continuava a ler o journal de "assistente.service"
    -- uma unidade que já não existe -- e chegava sempre sem contexto
    nenhum, que é o mesmo sintoma que o alerta foi criado para resolver.

    O SERVICO_A_VIGIAR fica como escape para um systemd anterior à v244 ou
    para uma invocação à mão.
    """
    return (
        os.environ.get("MONITOR_UNIT", "").strip()
        or os.environ.get("SERVICO_A_VIGIAR", "").strip()
        or "assistente.service"
    )


def carregar_ambiente_da_loja() -> None:
    """O ambiente desta loja, pela porta central -- ou nenhum.

    Com várias lojas no mesmo servidor, a unidade passa `ENV_FILE` e o alerta
    tem de sair pelo canal **desta** loja. Um `load_dotenv()` aqui lia o `.env`
    da pasta mesmo com ENV_FILE definido, e mandava o aviso de uma loja para o
    canal de outra -- que é a mesma fuga do lado do correio, do lado do aviso.

    Importado aqui dentro e à prova de falha, e não no topo: este ficheiro
    corre **quando o assistente falha**, e a primeira camada dele -- escrever
    para o journal -- não pode depender de mais nada importar. Se o núcleo não
    importar, sai o aviso sem webhook, que é melhor do que não sair aviso
    nenhum. O que não se faz, em caso nenhum, é ler o ficheiro partilhado.

    A unidade corre este ficheiro pelo caminho absoluto
    (`/opt/assistente/deploy/alertar.py`), e é isso que faz o import falhar
    sempre, não só às vezes: para um script invocado por caminho, o Python põe
    `sys.path[0]` na pasta que o contém -- `deploy/` -- e não usa o diretório
    de trabalho (`WorkingDirectory=/opt/assistente` na unidade) para nada
    disto. O `nucleo/` vive um nível acima, e sem essa pasta no `sys.path` o
    `import nucleo` falhava sempre, silenciosamente engolido pelo `except` --
    o aviso saía para o journal, mas nunca lia o `ENV_FILE`, e o webhook da
    loja nunca chegava a disparar.
    """
    try:
        raiz = Path(__file__).resolve().parent.parent
        if str(raiz) not in sys.path:
            sys.path.insert(0, str(raiz))
        from nucleo.config import carregar_ambiente
    except Exception as exc:  # noqa: BLE001
        print(f"[assistente] sem ambiente ({type(exc).__name__}): o aviso vai "
              "só para o journal", file=sys.stderr)
        return
    carregar_ambiente()


def main() -> int:
    carregar_ambiente_da_loja()
    unidade = qual_unidade()
    contexto = ultimas_linhas(unidade)

    mensagem = f"[assistente] {unidade} falhou.\n\n{contexto}"
    print(mensagem, file=sys.stderr)

    url = os.environ.get("ALERTA_WEBHOOK_URL", "").strip()
    if not url:
        return 0

    # O Discord recusa um corpo em texto cru: exige JSON com um campo
    # "content". Deteta-se pelo URL para manter compatibilidade com qualquer
    # outro recetor que aceite texto. A mesma lógica está em
    # assistente.enviar_webhook() -- duplicada de propósito, porque este
    # ficheiro corre quando o assistente FALHA e não pode depender dele.
    discord = "discord.com/api/webhooks" in url or "discordapp.com/api/webhooks" in url
    try:
        if discord:
            httpx.post(url, json={"content": mensagem[:2000]}, timeout=10.0)
        else:
            httpx.post(url, content=mensagem[:2000].encode("utf-8"), timeout=10.0)
    except Exception as exc:
        # Se a rede estiver em baixo, é normal isto falhar também -- o
        # registo no journal (acima) já ficou feito, e é isso que garante
        # que a falha nunca desaparece em silêncio.
        print(f"[assistente] falhou a enviar o alerta: {type(exc).__name__}: {exc}",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
