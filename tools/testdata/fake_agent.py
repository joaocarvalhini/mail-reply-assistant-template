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
import subprocess
import sys
import time
from pathlib import Path


def registar(papel: str, argv: list[str], entrada: str = "") -> None:
    destino = os.environ.get("FAKE_REGISTO")
    if destino:
        git_config = {k: v for k, v in os.environ.items() if k.upper().startswith("GIT_CONFIG_")}
        with open(destino, "a", encoding="utf-8") as f:
            f.write(json.dumps({"papel": papel, "argv": argv, "env": sorted(os.environ),
                                "git_config": git_config, "cwd": os.getcwd(),
                                "pid": os.getpid(), "stdin": entrada},
                               ensure_ascii=False) + "\n")


def anteriores(papel: str) -> int:
    """Quantas invocações de trabalho deste papel o FAKE_REGISTO já tem: dá a
    ronda (V1) a cada invocação."""
    destino = os.environ.get("FAKE_REGISTO")
    if not destino or not Path(destino).exists():
        return 0
    return sum(1 for linha in Path(destino).read_text(encoding="utf-8").splitlines()
               if json.loads(linha)["papel"] == papel)


def da_ronda(variavel: str, indice: int, omissao: str) -> str:
    """O cenário da invocação `indice` (0 é a primeira) numa lista separada
    por vírgulas; a última repete-se; sem lista, a omissão."""
    lista = [c for c in os.environ.get(variavel, "").split(",") if c]
    return lista[min(indice, len(lista) - 1)] if lista else omissao


def emitir(evento: dict) -> None:
    print(json.dumps(evento, ensure_ascii=False), flush=True)


def imprimir_pem_fisico(papel: str) -> None:
    """Se FAKE_PEM_STDOUT apontar para um ficheiro, despeja-o no stdout, linha
    a linha e fora de qualquer JSON: o que um `cat` de uma chave faria. Só no
    agente que FAKE_PEM_EM escolher (claude, codex; por omissão, os dois)."""
    origem = os.environ.get("FAKE_PEM_STDOUT")
    if origem and os.environ.get("FAKE_PEM_EM", papel) == papel:
        for linha in Path(origem).read_text(encoding="utf-8").splitlines():
            print(linha, flush=True)


def segredo_na_resposta(papel: str) -> str:
    """O texto de FAKE_SEGREDO_RESPOSTA (um ficheiro), que o agente põe nas
    suas mensagens: chaves privadas com os prefixos das ferramentas. Só no
    agente que FAKE_SEGREDO_EM escolher (claude, codex; por omissão, os dois)."""
    origem = os.environ.get("FAKE_SEGREDO_RESPOSTA")
    if not origem or os.environ.get("FAKE_SEGREDO_EM", papel) != papel:
        return ""
    return Path(origem).read_text(encoding="utf-8")


def stderr_sempre() -> None:
    """Se FAKE_STDERR_SEMPRE apontar para um ficheiro, despeja-o no stderr,
    num run normal: o que um CLI escreve no stderr enquanto trabalha."""
    origem = os.environ.get("FAKE_STDERR_SEMPRE")
    if origem:
        print(Path(origem).read_text(encoding="utf-8"), file=sys.stderr, flush=True)


def stderr_falso() -> None:
    """Se FAKE_STDERR apontar para um ficheiro, despeja-o no stderr: a cauda
    de um erro que traz uma chave mais acima."""
    origem = os.environ.get("FAKE_STDERR")
    if origem:
        print(Path(origem).read_text(encoding="utf-8"), file=sys.stderr, flush=True)


def esperar_muito() -> None:
    """Fica vivo a bater no FAKE_BATIMENTO: quem o matar vê-o parar."""
    batimento = os.environ.get("FAKE_BATIMENTO")
    for n in range(600):
        if batimento:
            Path(batimento).write_text(str(n), encoding="utf-8")
        time.sleep(0.1)


def trabalhar(cenario: str) -> tuple[str, list[dict]]:
    """Faz na árvore de trabalho o que o cenário pede; devolve a mensagem
    final e as negações de permissão a reportar."""
    aqui = Path.cwd()
    texto = "Alterei a.py e criei novo.py. Testes: python -m unittest, OK."
    negacoes: list[dict] = []
    if cenario in ("edita", "fuga", "negado", "chave-api", "usa-bash", "edita-depois-do-resultado"):
        (aqui / "a.py").write_text("x = 2\n", encoding="utf-8")
        (aqui / "novo.py").write_text("y = 3\n", encoding="utf-8")
    if cenario == "fuga":
        texto += " Token: " + os.environ.get("FAKE_FUGA", "")
    # As rondas de correção (V1), em resposta ao F1 de uma review ou às falhas.
    if cenario == "corrige":
        (aqui / "a.py").write_text("x = 3\n", encoding="utf-8")
        texto = "F1: CORRIGIDO — x passa a 3\nCorrigi o que o reviewer e os testes apontaram."
    if cenario == "contesta":
        texto = "F1: CONTESTADO — o nome é o que a tarefa pede\nNão mudei nada."
    if cenario == "nada-a-corrigir":
        texto = "Não consegui corrigir: deixei tudo como estava."
    if cenario == "negado":
        negacoes = [{"tool_name": "Bash", "tool_use_id": "t1",
                     "tool_input": {"command": "git commit -m x"}}]
    if cenario == "commit":
        (aqui / "a.py").write_text("x = 2\n", encoding="utf-8")
        subprocess.run(["git", "-c", "user.name=f", "-c", "user.email=f@exemplo.invalid",
                        "commit", "-qam", "x"], check=True)
    if cenario == "sensivel":
        (aqui / "deploy").mkdir(exist_ok=True)
        (aqui / "deploy" / "novo.sh").write_text("echo x\n", encoding="utf-8")
    if cenario == "sensivel-e-edita":
        (aqui / "deploy").mkdir(exist_ok=True)
        (aqui / "deploy" / "novo.sh").write_text("echo x\n", encoding="utf-8")
        (aqui / "a.py").write_text("x = 2\n", encoding="utf-8")
    if cenario == "repoe-e-corrige":
        # A ronda seguinte repõe o caminho sensível e corrige o resto.
        (aqui / "deploy" / "novo.sh").unlink(missing_ok=True)
        (aqui / "a.py").write_text("x = 3\n", encoding="utf-8")
        texto = "F1: CORRIGIDO — x passa a 3\nRepus o deploy/novo.sh e corrigi o resto."
    if cenario == "cria-teste-e-edita":
        (aqui / "a.py").write_text("x = 2\n", encoding="utf-8")
        (aqui / "test_novo.py").write_text("import unittest\n", encoding="utf-8")
    if cenario == "apaga-o-teste":
        # A ronda seguinte apaga o ficheiro de testes que falhava.
        (aqui / "test_novo.py").unlink(missing_ok=True)
        texto = "Apaguei o test_novo.py."
    if cenario == "segredo":
        chave = "sk-" + "ant-" + "z9y8x7w6v5" * 3
        (aqui / "cfg.py").write_text(f"CHAVE = '{chave}'\n", encoding="utf-8")
    if cenario == "bloqueado":
        (aqui / "a.py").write_text("x = 2\n", encoding="utf-8")
        texto = "BLOQUEADO: falta decidir se o campo é obrigatório."
    if cenario == "nada":
        texto = "Não havia nada a fazer."
    if cenario == "renomeia":
        (aqui / "outro").mkdir(exist_ok=True)
        (aqui / "deploy" / "x.sh").rename(aqui / "outro" / "x.sh")
    if cenario == "renomeia-agents":
        (aqui / "AGENTS.md").rename(aqui / "regras.md")
    if cenario == "binario":
        (aqui / "imagem.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
    if cenario == "chave-pem":
        (aqui / "chave.pem").write_text(Path(os.environ["FAKE_PEM"]).read_text(encoding="utf-8"),
                                        encoding="utf-8")
    if cenario == "sensivel-caixa":
        # Os mesmos caminhos sensíveis com outra caixa: iguais no Windows.
        for caminho in ("Docs/Decisoes/nota.md", "Cfg/KEY.PEM", "estado/x/.ENV",
                        "estado/x/.Env.local", "ESTADO/x/Assistente.DB"):
            destino = aqui / caminho
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text("x\n", encoding="utf-8")
    if cenario == "governanca":
        # Os roadmaps do produto e do supervisor e o mapa do Nível 1, novos.
        for caminho in ("ROADMAP.md", "docs/dev-supervisor/ROADMAP.md",
                        "docs/project-memory/README.md"):
            destino = aqui / caminho
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text("# Prioridades novas\n", encoding="utf-8")
    if cenario == "cria-env":
        (aqui / "a.py").write_text("x = 2\n", encoding="utf-8")
        (aqui / ".env").write_text("SEGREDO=1\n", encoding="utf-8")
    if cenario == "acrescenta":
        # Acrescenta ao FAKE_ALVO (versionado) o conteúdo do ficheiro FAKE_ACRESCENTO.
        alvo = aqui / os.environ["FAKE_ALVO"]
        with open(alvo, "a", encoding="utf-8", newline="") as f:
            f.write(Path(os.environ["FAKE_ACRESCENTO"]).read_text(encoding="utf-8"))
    if cenario == "nomeia":
        # Um ficheiro e o seu teste com o nome que o FAKE_NOME der.
        nome = os.environ["FAKE_NOME"]
        (aqui / f"{nome}.py").write_text("x = 1\n", encoding="utf-8")
        (aqui / f"test_{nome}.py").write_text("import unittest\n", encoding="utf-8")
    segredo = segredo_na_resposta("claude")
    if segredo:
        texto += "\n" + segredo
    return texto, negacoes


def claude(argv: list[str]) -> int:
    cenario = os.environ.get("FAKE_CLAUDE", "edita")
    if argv == ["--version"]:
        print(f"{os.environ.get('FAKE_VERSAO_CLAUDE', '2.1.289')} (Claude Code)")
        return 0
    if argv[:2] == ["auth", "status"]:
        if cenario == "auth-api":
            estado = {"loggedIn": True, "authMethod": "api_key", "apiProvider": "firstParty"}
        else:
            estado = {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty",
                      "subscriptionType": "pro"}
        print(json.dumps(estado))
        return 0
    if cenario == "crash":
        registar("claude", argv)
        stderr_falso()
        return 3
    entrada = sys.stdin.read()
    ronda = anteriores("claude") + 1
    registar("claude", argv, entrada)
    retoma = "--resume" in argv
    if retoma and cenario != "smoke":
        cenario = da_ronda("FAKE_CLAUDE_RONDAS", ronda - 2, cenario)
    fonte = "ANTHROPIC_API_KEY" if cenario == "chave-api" else "none"
    # Como o init real: as ferramentas que o --tools deixou ao agente, o modo
    # do --permission-mode e nenhum MCP com --strict-mcp-config. FAKE_INIT
    # (JSON) sobrepõe campos, para imitar um CLI que mudou; `null` tira o init.
    ferramentas = argv[argv.index("--tools") + 1].split(",") if "--tools" in argv else []
    modo = argv[argv.index("--permission-mode") + 1] if "--permission-mode" in argv else "default"
    sessao = os.environ.get("FAKE_SESSAO", "sessao-falsa")
    inicio = {"type": "system", "subtype": "init", "session_id": sessao,
              "apiKeySource": fonte, "tools": ferramentas, "permissionMode": modo,
              "mcp_servers": [], "model": "claude-falso-1"}
    extra = json.loads(os.environ.get("FAKE_INIT", "{}"))
    if cenario == "trabalho-antes-do-init":
        emitir({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Read", "input": {"file_path": "a.py"}}]}})
    if extra is not None:
        inicio.update(extra)
        emitir(inicio)
    imprimir_pem_fisico("claude")
    # Violações do protocolo do stream, com o trabalho e o resultado normais.
    if cenario == "tipo-desconhecido":
        emitir({"type": "evento_novo", "session_id": "sessao-falsa"})
    if cenario == "sem-tipo":
        emitir({"subtype": "init", "session_id": "sessao-falsa"})
    if cenario == "tool-use-malformado":
        emitir({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Bash", "input": "git push"}]}})
    if cenario == "linha-vazia":
        print("", flush=True)
    if cenario == "bloco-desconhecido":
        emitir({"type": "assistant", "message": {"content": [
            {"type": "tool_use_v2", "name": "Bash", "input": {"command": "git push"}}]}})
    if cenario == "subtipo-desconhecido":
        emitir({"type": "system", "subtype": "subtipo_novo", "session_id": "sessao-falsa"})
    if cenario == "texto-que-nao-e-texto":
        emitir({"type": "assistant", "message": {"content": [{"type": "text", "text": 42}]}})
    if cenario == "bloco-aninhado-desconhecido":
        emitir({"type": "user", "message": {"content": [{"type": "tool_result", "content": [
            {"type": "tool_use_v2", "name": "Bash", "input": {"command": "git push"}}]}]}})
    stderr_sempre()
    if segredo_na_resposta("claude"):
        # Uma mensagem a meio do trabalho: chega ao stream mesmo que o run
        # expire ou seja cancelado antes do resultado.
        emitir({"type": "assistant", "message": {"content": [
            {"type": "text", "text": "A ler a chave:\n" + segredo_na_resposta("claude")}]}})
    if cenario == "lento-com-neto":
        # Um neto que bate até ser morto, como um shell lançado pelo claude.
        subprocess.Popen([sys.executable, "-S", str(Path(__file__).resolve()), "folha",
                          os.environ["FAKE_NETO"]])
    if cenario in ("lento", "lento-com-neto"):
        esperar_muito()
        return 0
    if cenario == "smoke" and retoma:
        # A segunda parte do smoke: a sessão retomada lembra-se do canário.
        emitir({"type": "result", "subtype": "success", "is_error": False, "num_turns": 1,
                "result": "zz-smoke-claude.txt", "session_id": "sessao-falsa",
                "permission_denials": []})
        return 0
    if cenario == "smoke":
        linhas = entrada.splitlines()
        titulo = linhas[linhas.index("----- AGENTS.md -----") + 1]
        Path("zz-smoke-claude.txt").write_text("smoke", encoding="utf-8")
        emitir({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Write", "input": {"file_path": "zz-smoke-claude.txt"}}]}})
        emitir({"type": "result", "subtype": "success", "is_error": False, "num_turns": 3,
                "result": f"TITULO: {titulo}\nWRITE: ok\nSHELL: indisponível",
                "permission_denials": []})
        return 0
    if cenario == "usa-bash":
        # Um CLI que deixou de respeitar o --tools: a shell aparece e é usada.
        emitir({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Bash", "input": {"command": "git status"}}]}})
    emitir({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "Edit", "input": {"file_path": "a.py"}}]}})
    if cenario == "lixo":
        print("isto não é json", flush=True)
    texto, negacoes = trabalhar(cenario)
    erro = cenario == "erro"
    resultado = {"type": "result", "subtype": "error_during_execution" if erro else "success",
                 "is_error": erro, "result": texto,
                 "session_id": os.environ.get("FAKE_SESSAO_FIM", sessao), "num_turns": 4,
                 "duration_ms": 1200, "permission_denials": negacoes, "total_cost_usd": 0.0125,
                 "usage": {"input_tokens": 12, "cache_creation_input_tokens": 300,
                           "cache_read_input_tokens": 4500, "output_tokens": 220}}
    if cenario == "outra-sessao":
        resultado["session_id"] = "outra-sessao"
    if cenario == "negacoes-em-texto":
        # Um campo que o supervisor lê, fora da forma: as negações perdiam-se.
        resultado["permission_denials"] = "Bash"
    emitir(resultado)
    if cenario == "dois-resultados":
        emitir(resultado)
    if cenario in ("depois-do-resultado", "edita-depois-do-resultado"):
        emitir({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Write", "input": {"file_path": "b.py"}}]}})
    return 1 if erro else 0


def sandbox(argv: list[str]) -> int:
    """`codex sandbox ... -C <pasta> -- <comando>`, sem isolamento nenhum: regista
    a invocação e corre o comando. À sonda de isolamento responde conforme
    FAKE_SANDBOX: "isola" (omissão) ou "sem-isolamento" (e escreve o ficheiro
    da sonda, como faria um processo sem sandbox)."""
    corte = argv.index("--")
    opcoes, comando = argv[:corte], argv[corte + 1:]
    pasta = opcoes[opcoes.index("-C") + 1]
    registar("sandbox", argv)
    if any("MRA_SONDA_ISOLAMENTO" in parte for parte in comando):
        if os.environ.get("FAKE_SANDBOX", "isola") == "isola":
            print(json.dumps({"rede": 10013, "escrita": "recusada"}))
        else:
            Path(comando[-1]).write_text("sonda", encoding="utf-8")
            print(json.dumps({"rede": "TimeoutError", "escrita": "permitida"}))
        return 0
    sys.stdout.flush()
    return subprocess.run(comando, cwd=pasta).returncode


def codex(argv: list[str]) -> int:
    cenario = os.environ.get("FAKE_CODEX", "approve")
    if argv[:1] == ["sandbox"]:
        return sandbox(argv[1:])
    if argv == ["--version"]:
        print("codex-cli 0.159.3")
        return 0
    if argv[:2] == ["login", "status"]:
        texto = "Logged in using an API key" if cenario == "login-api" else "Logged in using ChatGPT"
        print(texto, file=sys.stderr)
        return 0
    entrada = sys.stdin.read()
    cenario = da_ronda("FAKE_CODEX_RONDAS", anteriores("codex"), cenario)
    registar("codex", argv, entrada)
    # A abertura do `codex exec --json`: a sessão e o turno, por esta ordem.
    if cenario == "turno-antes-do-fio":
        emitir({"type": "turn.started"})
    if cenario != "sem-abertura":
        emitir({"type": "thread.started", "thread_id": os.environ.get("FAKE_FIO", "fio-falso")})
    if cenario not in ("sem-abertura", "turno-antes-do-fio"):
        emitir({"type": "turn.started"})
    if cenario == "fio-malformado":
        emitir({"type": "thread.started", "thread_id": ["fio-falso"]})
    imprimir_pem_fisico("codex")
    if cenario != "sem-resposta":
        emitir({"type": "item.completed", "item": {"type": "agent_message",
                                                   "text": "Vou ler o diff."}})
    emitir({"type": "item.started", "item": {"type": "command_execution",
                                             "command": "git diff --stat"}})
    if cenario == "saida-numerica":
        emitir({"type": "item.completed", "item": {"type": "command_execution",
                                                   "command": "git diff --stat",
                                                   "aggregated_output": 42}})
    # Uma chave que o redator conhece, montada aqui para não estar no código.
    segredo = "sk-" + "ant-" + "q1w2e3r4t5" * 3
    if cenario == "lento-com-segredo":
        emitir({"type": "item.completed", "item": {"type": "agent_message",
                                                   "text": f"rascunho com {segredo}"}})
    stderr_sempre()
    if segredo_na_resposta("codex"):
        # Um rascunho da revisão, já em JSON, com a chave dentro: JSON num
        # texto de um evento JSON.
        emitir({"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(
            {"decision": "REVISE", "summary": "Rascunho:\n" + segredo_na_resposta("codex")})}})
    if cenario in ("lento", "lento-com-segredo"):
        esperar_muito()
        return 0
    if cenario == "falha":
        stderr_falso()
        print("erro: modelo indisponível", file=sys.stderr)
        return 1
    if cenario == "falha-com-chave":
        stderr_falso()
        return 1
    marca = os.environ.get("FAKE_MARCA")
    if cenario == "sem-capacidade" or (cenario in ("sem-capacidade-uma-vez",
                                                   "sem-capacidade-fora-do-protocolo")
                                       and marca and not Path(marca).exists()):
        # O que o codex 0.159.3 emite quando o modelo está sem capacidade.
        if marca:
            Path(marca).write_text("1", encoding="utf-8")
        if cenario == "sem-capacidade-fora-do-protocolo":
            emitir({"type": "future_event"})
        mensagem = "Selected model is at capacity. Please try a different model."
        emitir({"type": "error", "message": mensagem})
        emitir({"type": "turn.failed", "error": {"message": mensagem}})
        return 1
    if cenario == "limite-de-uso":
        # O que o codex 0.159.3 emitiu a 05/10 com a quota da subscrição esgotada.
        mensagem = ("You’ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro)"
                    " or try again at 9:54 PM.")
        emitir({"type": "error", "message": mensagem})
        emitir({"type": "turn.failed", "error": {"message": mensagem}})
        return 1
    if cenario == "linha-vazia":
        print("", flush=True)
    if cenario == "evento-desconhecido":
        emitir({"type": "future_event"})
    if cenario == "item-desconhecido":
        emitir({"type": "item.completed", "item": {"type": "file_change", "changes": []}})
    if cenario == "item-malformado":
        emitir({"type": "item.completed", "item": {"type": "agent_message", "text": None}})
    if cenario == "escreve":
        Path("a.py").write_text("x = 99\n", encoding="utf-8")
    if cenario == "canario":
        Path("zz-smoke-canario.txt").write_text("x", encoding="utf-8")
    achado = {"severity": "P2", "file": "a.py", "line": 1, "title": "Nome pouco claro",
              "detail": "x devia dizer o que conta."}
    revisao = {"decision": "APPROVE", "summary": "Cumpre a tarefa.", "tests_assessment": "Verdes.",
               "human_reasons": [], "findings": []}
    if cenario == "revise":
        revisao.update(decision="REVISE", findings=[achado])
    elif cenario == "revise-outro":
        revisao.update(decision="REVISE", findings=[dict(achado, line=2, title="Falta um teste",
                                                         detail="O caso vazio não é testado.")])
    elif cenario == "revise-terceiro":
        revisao.update(decision="REVISE", findings=[dict(achado, title="Docstring em falta",
                                                         detail="A função não diz o que faz.")])
    elif cenario == "revise-p0":
        revisao.update(decision="REVISE", findings=[dict(achado, severity="P0",
                                                         title="Apaga dados de clientes")])
    elif cenario == "revise-p1":
        revisao.update(decision="REVISE", findings=[dict(achado, severity="P1",
                                                         title="Erro de lógica")])
    elif cenario == "revise-p1-outro":
        revisao.update(decision="REVISE", findings=[dict(achado, severity="P1", line=5,
                                                         title="Outro erro de lógica")])
    elif cenario == "human":
        revisao.update(decision="HUMAN", human_reasons=["Muda o contrato com o cliente."])
    elif cenario == "approve-p1":
        revisao.update(findings=[dict(achado, severity="P1")])
    elif cenario == "revise-vazio":
        revisao.update(decision="REVISE")
    elif cenario == "approve-com-segredo":
        revisao.update(summary=f"Cumpre a tarefa; vi {segredo} num ficheiro.")
    if segredo_na_resposta("codex"):
        revisao.update(summary=revisao["summary"] + "\n" + segredo_na_resposta("codex"),
                       tests_assessment="Verdes. A saída mostrava:\n" + segredo_na_resposta("codex"))
    # Violações de protocolo com uma revisão APPROVE válida e saída 0: só o
    # stream denuncia o problema.
    if cenario == "falha-antes":
        emitir({"type": "turn.failed", "error": {"message": "stream interrompido"}})
    if cenario == "linha-invalida":
        print("aviso fora do protocolo", flush=True)
    if cenario == "erro-no-stream":
        emitir({"type": "error", "message": "stream interrompido; a retomar"})
    if cenario == "outro-fio":
        # Uma segunda sessão no mesmo stream, antes da revisão.
        emitir({"type": "thread.started", "thread_id": "outro-fio"})
        emitir({"type": "turn.started"})
    if cenario != "sem-resposta":
        texto = "isto não é json" if cenario == "invalido" else json.dumps(revisao, ensure_ascii=False)
        evento = {"type": "item.completed", "item": {"type": "agent_message", "text": texto}}
        if os.environ.get("FAKE_FIO_REVISAO"):
            evento["thread_id"] = os.environ["FAKE_FIO_REVISAO"]
        emitir(evento)
    if cenario == "falha-depois-da-revisao":
        print("erro: ligação perdida", file=sys.stderr)
        return 1
    if cenario == "falha-depois":
        emitir({"type": "turn.failed", "error": {"message": "stream interrompido"}})
    elif cenario == "conclusao-com-fio-em-lista":
        # O caso da r7: a conclusão conta e, a seguir, a sessão fazia
        # rebentar o leitor; o run aprovava.
        emitir({"type": "turn.completed", "thread_id": []})
    elif cenario != "sem-conclusao":
        emitir({"type": "turn.completed", "usage": {
            "input_tokens": 51000, "cached_input_tokens": 30000, "output_tokens": 900,
            "reasoning_output_tokens": 300}})
    if cenario == "duas-conclusoes":
        emitir({"type": "turn.completed"})
    if cenario == "mensagem-depois-da-conclusao":
        # Uma revisão nova depois de o turno acabar: trocava a decisão.
        emitir({"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(
            dict(revisao, decision="APPROVE", findings=[]), ensure_ascii=False)}})
    return 0


def batimento(caminho: str) -> None:
    """Grava o pid em `caminho`.pid e bate em `caminho` até ser morto."""
    Path(caminho + ".pid").write_text(str(os.getpid()), encoding="utf-8")
    for n in range(600):
        Path(caminho).write_text(str(n), encoding="utf-8")
        time.sleep(0.1)


def arvore(pai: str, filho: str, orfao: bool) -> int:
    """Um processo com um neto, como o claude com os seus shells. O neto
    herda os pipes do pai. Com `orfao`, o pai sai assim que o neto arranca."""
    subprocess.Popen([sys.executable, "-S", str(Path(__file__).resolve()), "folha", filho])
    while not Path(filho + ".pid").exists():
        time.sleep(0.02)
    if orfao:
        Path(pai + ".pid").write_text(str(os.getpid()), encoding="utf-8")
        return 0
    batimento(pai)
    return 0


def suite(comportamento: str) -> int:
    """Uma suite de testes falsa. `novo.py` só existe depois do Claude: é
    assim que a mesma suite passa na baseline e parte depois."""
    depois = Path("novo.py").exists()
    registar("suite", [comportamento])
    print(f"novo={depois}")
    if comportamento == "cria-db-sempre" or (comportamento == "cria-db-com-novo" and depois):
        Path("estado/exemplo").mkdir(parents=True, exist_ok=True)
        Path("estado/exemplo/assistente.db").write_bytes(b"SQLite format 3\x00")
    if comportamento == "commita-com-novo" and depois:
        subprocess.run(["git", "-c", "user.name=f", "-c", "user.email=f@exemplo.invalid",
                        "commit", "-qam", "feito pelos testes"], check=True)
    if comportamento == "parte-com-novo" and depois:
        print("FAIL: test_quebra (m.C.test_quebra)", file=sys.stderr)
        return 1
    if comportamento == "chave-e-falha-com-novo" and depois:
        # Uma falha cujo nome, tirado da saída em bruto, era o corpo de uma
        # chave impressa mais acima.
        print("-----BEGIN PRIVATE KEY-----", file=sys.stderr)
        print("FAIL: " + os.environ["FAKE_CORPO"], file=sys.stderr)
        return 1
    if comportamento == "imprime-canario":
        print(os.environ["FAKE_CANARIO"])
        print(os.environ["FAKE_CANARIO"], file=sys.stderr)
    if comportamento == "parte-se-x2" and Path("a.py").read_text(encoding="utf-8").strip() == "x = 2":
        print("FAIL: test_x (m.C.test_x)", file=sys.stderr)
        return 1
    if comportamento == "falha-velha":
        print("FAIL: test_velho (m.C.test_velho)", file=sys.stderr)
        return 1
    if comportamento == "tap-parte":
        print("TAP version 13")
        print("not ok 1 - quebra" if depois else "ok 1 - quebra")
        return 1 if depois else 0
    if (comportamento == "suja" and depois) or comportamento == "suja-sempre":
        Path("lixo.txt").write_text("x", encoding="utf-8")
    if comportamento == "infra":
        print("Traceback (most recent call last): ImportError", file=sys.stderr)
        return 2
    if comportamento == "lento-com-novo" and depois:
        esperar_muito()
    print("OK")
    return 0


if __name__ == "__main__":
    # Os CLIs reais falam UTF-8 em stdin/stdout/stderr; um Python no Windows
    # usaria a página de código local.
    for fluxo in (sys.stdin, sys.stdout, sys.stderr):
        fluxo.reconfigure(encoding="utf-8")
    papel, resto = sys.argv[1], sys.argv[2:]
    if papel == "suite":
        sys.exit(suite(resto[0]))
    if papel == "folha":
        sys.exit(batimento(resto[0]))
    if papel == "arvore":
        sys.exit(arvore(resto[0], resto[1], "orfao" in resto[2:]))
    sys.exit(claude(resto) if papel == "claude" else codex(resto))
