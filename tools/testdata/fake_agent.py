#!/usr/bin/env python3
"""Agente falso para os testes do dev_supervisor: imita o claude e o codex.

    python fake_agent.py claude <argumentos do claude...>
    python fake_agent.py codex <argumentos do codex...>

O comportamento vem do ambiente, que o supervisor passa aos filhos:
FAKE_CLAUDE e FAKE_CODEX escolhem o cenário; FAKE_REGISTO, se existir, é um
JSONL onde cada invocação de trabalho (não as de versão e autenticação)
deixa o argv, os nomes das variáveis de ambiente e o pid.
"""

from __future__ import annotations

import json
import os
import sys


def registar(papel: str, argv: list[str]) -> None:
    destino = os.environ.get("FAKE_REGISTO")
    if destino:
        with open(destino, "a", encoding="utf-8") as f:
            f.write(json.dumps({"papel": papel, "argv": argv, "env": sorted(os.environ),
                                "pid": os.getpid()}) + "\n")


def claude(argv: list[str]) -> int:
    cenario = os.environ.get("FAKE_CLAUDE", "edita")
    if argv == ["--version"]:
        print("2.1.287 (Claude Code)")
        return 0
    if argv[:2] == ["auth", "status"]:
        if cenario == "auth-api":
            estado = {"loggedIn": True, "authMethod": "api_key", "apiProvider": "firstParty"}
        else:
            estado = {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty",
                      "subscriptionType": "pro"}
        print(json.dumps(estado))
        return 0
    registar("claude", argv)
    return 0


def codex(argv: list[str]) -> int:
    cenario = os.environ.get("FAKE_CODEX", "approve")
    if argv == ["--version"]:
        print("codex-cli 0.159.3")
        return 0
    if argv[:2] == ["login", "status"]:
        texto = "Logged in using an API key" if cenario == "login-api" else "Logged in using ChatGPT"
        print(texto, file=sys.stderr)
        return 0
    registar("codex", argv)
    return 0


if __name__ == "__main__":
    papel, resto = sys.argv[1], sys.argv[2:]
    sys.exit(claude(resto) if papel == "claude" else codex(resto))
