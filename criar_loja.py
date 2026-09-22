#!/usr/bin/env python3
"""A admissão de uma loja, do formulário aos ficheiros de `lojas/<nome>/`.

    python criar_loja.py --contagem                  quantos campos existem, e onde
    python criar_loja.py --qualificacao              as perguntas de antes do preço
    python criar_loja.py --mapa                      a folha para montar o formulário
    python criar_loja.py --nova <nome>               abre a ficha de uma loja
    python criar_loja.py --importar <ficheiro>       o onboarding.json do website → ficha
    python criar_loja.py --transcrever --loja <nome> CAMPO=VALOR…  responde a ficha
    python criar_loja.py --confirmar --loja <nome> --por <quem> CAMPO…  confirma
    python criar_loja.py --prontidao --loja <nome>   está pronta para ativar? (read-only)
    python criar_loja.py --formulario --loja <nome>  a 1.ª volta, para o cliente
    python criar_loja.py --validar    --loja <nome>  o que falta, o que se contradiz
    python criar_loja.py --seguimento --loja <nome>  a 2.ª volta, só com o que falta
    python criar_loja.py --tecnica    --loja <nome>  a configuração técnica
    python criar_loja.py --env        --loja <nome>  o fragmento de .env, para colar
    python criar_loja.py --custo      --loja <nome>  o custo mensal estimado
    python criar_loja.py --ficha-publica --loja <nome>   a parte versionável da ficha
    python criar_loja.py --candidatos --loja <nome>      os candidatos a conhecimento
    python criar_loja.py --rever <id> --loja <nome>      o candidato inteiro, antes de decidir
    python criar_loja.py --rever <id> --loja <nome> --acao aprovar --por <quem>
    python criar_loja.py --descobrir --loja <nome>       uma corrida de descoberta (KD-4)

Porque existe
-------------
Admitir um cliente era `cp -r lojas/exemplo lojas/nova` e dias a escrever à mão
o `loja.toml`, a base de conhecimento, a voz e os exemplos. Nada verificava o
que tinha ficado por responder, e o que faltava só aparecia a meio da escrita —
ou em produção.

O que esta ferramenta faz é separar três coisas que estavam misturadas: o
**formulário** que o cliente lê, a **ficha** estruturada onde as respostas
vivem, e a **base de conhecimento** que o assistente pode citar. As três saem
da mesma tabela de campos, e por isso não podem divergir.

O que **não** faz, de propósito: não infere políticas, não completa respostas.
Um campo por responder continua por responder, aparece no relatório de lacunas,
e não produz uma linha de prosa.

A exceção é o `--descobrir`: é ele quem chama o modelo, uma vez por página
lida, e grava candidatos `a_rever` com a evidência que os sustenta — nunca
conhecimento aprovado. O consumo dessas chamadas entra no registo de consumo
da loja como qualquer outra chamada; não há contabilidade paralela.

Só o `--descobrir` lê o `.env` (precisa do fornecedor de IA); a caixa de
correio continua fora. A loja entra por `--loja`.
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import date
from pathlib import Path

from admissao import ativacao
from admissao import campos as tabela
from admissao import ficha as ficheiro
from admissao import formulario
from admissao import gerar as gerador
from admissao import guardas
from admissao import onboarding
from admissao import transcricao
from admissao import validacao
from descoberta import agregacao
from descoberta import extracao
from descoberta import paginas as paginas_d
from descoberta import recolha
from descoberta import registo as registo_d
from descoberta import revisao
from descoberta import web as web_d
from descoberta.candidatos import ErroCandidato
from ia import DUBLES as _IA_DUBLES
from ia import criar as criar_modelo
from nucleo import config as configuracao
from nucleo import registo as registo_n
from nucleo.config import confirmar_slug
from nucleo.texto import definir_loja, saida_utf8

# Os formulários gerados são entregáveis, não código: vivem em entregas/, que
# o .gitignore já exclui por inteiro.
ENTREGAS = Path("entregas/admissao")

# O contrato da qualificação é a excepção: não é um entregável para o cliente,
# é um ficheiro versionado que o website lê. Vive dentro de website/ para o dia
# em que o site tiver repositório próprio -- um `git subtree split` leva com ele
# tudo o que está debaixo desse prefixo, e o site continua a construir-se sem
# Python nenhum.
CONTRATO_SITE = Path("website/content/qualificacao.json")

# A largura das marcas do relatório é a mesma do verificar.py, de propósito:
# quem corre as duas ferramentas no mesmo dia lê a mesma coluna.
MARCAS = {
    "ok": "[  OK  ]",
    "em_falta": "[ FALTA]",
    "opcional_em_falta": "[ falta]",
    "nao_aplicavel": "[  N/A ]",
    "invalido": "[INVAL.]",
    "contradicao": "[CONFL.]",
}


def _nome_da_loja(valor: str) -> str:
    """Aceita `a-nova-loja` ou `lojas/a-nova-loja`, e devolve o nome.

    As duas formas aparecem naturalmente: o nome é o que se escreve, o caminho
    é o que a shell completa.

    O nome é confirmado como slug técnico: vai dar o nome a uma pasta, a uma
    unidade do systemd (`assistente@%i.service`) e a um comando remoto. É aqui
    que se apanha, porque é aqui que ele é escolhido -- depois de a loja
    existir, mudá-lo obriga a mover estado.
    """
    return confirmar_slug(Path(valor.rstrip("/" + chr(92))).name, "nome da loja")


def _gravar(caminho: Path, texto: str) -> None:
    """Escreve em UTF-8 e LF, sempre.

    `write_bytes` e não `write_text`: no Windows o `write_text` traduz o \\n
    para \\r\\n, e um ficheiro cujo conteúdo depende do sistema operativo deixa
    de poder ser comparado byte a byte -- que é como a escrita idempotente sabe
    se alguma coisa mudou.
    """
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_bytes(texto.encode("utf-8"))


def _relatorio(f: ficheiro.Ficha, tudo: bool) -> tuple[str, int]:
    """O relatório de lacunas. Devolve o texto e o código de saída."""
    resultados = validacao.avaliar(f)
    conflitos = validacao.contradicoes(f)
    rever = validacao.a_rever(f)
    respondidos = sum(1 for r in resultados.values() if r.estado == "ok")

    linhas = [
        "",
        f"Ficha de {f.loja} — {len(resultados)} campos, {respondidos} respondidos",
        "",
    ]

    seccao_atual = ""
    for campo in tabela.CAMPOS:
        resultado = resultados.get(campo.chave)
        if resultado is None:
            continue
        interessa = tudo or resultado.estado in validacao.BLOQUEIA
        if not interessa:
            continue
        if campo.seccao != seccao_atual:
            seccao_atual = campo.seccao
            linhas.extend([seccao_atual, ""])
        linhas.append(f"  {MARCAS[resultado.estado]} {campo.chave}")
        if resultado.mensagem:
            linhas.append(f"           {resultado.mensagem}")

    if conflitos:
        linhas.extend(["", "Contradições", ""])
        for conflito in conflitos:
            linhas.append(f"  {MARCAS['contradicao']} " + " ↔ ".join(conflito.campos))
            linhas.append(f"           {conflito.descricao}")
            linhas.append(f"           Perguntar: {conflito.pergunta}")

    if rever:
        linhas.extend(["", "A confirmar antes do go-live", ""])
        for resultado in rever:
            linhas.append(f"  [ REVER] {resultado.campo}")
        linhas.append("           São campos com implicações jurídicas. Esta ferramenta")
        linhas.append("           não diz o que a lei obriga: confirme com o cliente.")

    conta: dict[str, int] = {}
    for resultado in resultados.values():
        conta[resultado.estado] = conta.get(resultado.estado, 0) + 1
    linhas.extend([
        "",
        "─" * 68,
        f"{conta.get('em_falta', 0)} obrigatórios em falta · "
        f"{len(conflitos)} contradições · "
        f"{conta.get('invalido', 0)} inválidos · "
        f"{conta.get('opcional_em_falta', 0)} opcionais em falta · "
        f"{conta.get('nao_aplicavel', 0)} não aplicáveis",
    ])

    estagio, motivos = validacao.prontidao(f)
    nomes = {
        "rascunho": "RASCUNHO — dá para pré-visualizar, não para gerar",
        "revisto": "REVISTO — nada em falta nem contraditório",
        "pronto_dry_run": "PRONTO PARA DRY-RUN — pode gerar e instalar",
    }
    linhas.extend(["", nomes[estagio]])
    for motivo in motivos:
        linhas.append(f"  falta: {motivo}")

    if estagio != "pronto_dry_run":
        linhas.extend([
            "",
            f"  python criar_loja.py --seguimento --loja {f.loja}",
        ])
    linhas.append("")
    return "\n".join(linhas), (0 if estagio == "pronto_dry_run" else 1)


def _registar_metricas(f: ficheiro.Ficha) -> None:
    """Uma linha por corrida, para melhorar a admissão do cliente seguinte."""
    destino = ficheiro.pasta(f.loja) / "metricas-admissao.jsonl"
    linha = json.dumps(validacao.metricas(f), ensure_ascii=False)
    with destino.open("a", encoding="utf-8") as saida:
        saida.write(linha + "\n")


def _importar(args) -> int:
    """onboarding.json do website → ficha. Dry-run por omissão.

    A regra de ouro: esta ação nunca toca em lojas/. O que --escrever grava é
    a ficha em estado/<nome>/ e a pré-visualização em entregas/ -- a geração da
    loja continua humana, pelo --gerar de sempre.
    """
    caminho = Path(args.importar)
    try:
        respostas = onboarding.carregar_payload(caminho)
        nome = (_nome_da_loja(args.loja) if args.loja
                else onboarding.derivar_slug(respostas))
        f = onboarding.ficha_existente(nome) or ficheiro.Ficha(loja=nome)
        onboarding.confirmar_identidade(f, respostas)
    except onboarding.ErroOnboarding as erro:
        print()
        print(f"Importação recusada: {erro}")
        print()
        print("Nada foi escrito.")
        return 1
    plano = onboarding.planear(respostas)
    aplicacoes = onboarding.aplicar(f, plano, referencia=caminho.name)
    print(onboarding.relatorio(nome, caminho.name, plano, aplicacoes, f))
    if not args.escrever:
        print("Nada foi escrito. Para gravar a ficha, acrescente --escrever.")
        return 0

    # A pré-visualização é o pipeline de sempre (o do --preview), não um
    # mecanismo segundo. Corre antes do gravar: o escrever() regista na ficha
    # o sha do que escreveu, e uma única gravação persiste campos e gerados --
    # é isso que deixa o rerun distinguir "alterado pelo import" de "editado
    # à mão" em vez de recusar os próprios ficheiros.
    destino = ENTREGAS / nome / "preview"
    try:
        ficheiros = gerador.plano(f, destino, False)
        gerador.verificar(ficheiros, destino, f, False)
    except guardas.GuardaFalhou as erro:
        print()
        print(f"ABORTADO, nada foi escrito: {erro}")
        return 1
    tocados = gerador.escrever(ficheiros, destino, f)
    if tocados or any(a.resultado in ("novo", "atualizado") for a in aplicacoes):
        ficheiro.gravar(f, origem="importar")
        print(f"Ficha gravada em {ficheiro.caminho(nome)}")
    else:
        print("A ficha já dizia isto: nada mudou, nada foi gravado.")
    print()
    print(f"PRÉ-VISUALIZAÇÃO em {destino}")
    print()
    for x in ficheiros:
        print(f"  {x.estado:<11} {x.relativo}")
    editados = [x for x in ficheiros if x.estado == "editado"]
    if editados:
        print()
        print("Um ficheiro editado à mão não é reescrito. Ou devolve a alteração à")
        print("ficha, ou entrega-o de vez aos humanos:")
        for x in editados:
            print(f"  python criar_loja.py --adotar {x.relativo} --loja {nome}")
    print()
    if tocados:
        print(f"{len(tocados)} ficheiros de pré-visualização escritos.")
    else:
        print("A pré-visualização já estava em dia: nenhum ficheiro tocado.")
    print("lojas/ não foi tocada -- a geração final continua humana, pelo --gerar.")
    return 0


_MARCAS_TRANSCRICAO = {
    "novo": "[ novo ]",
    "atualizado": "[atual.]",
    "inalterado": "[ igual]",
    "recusado": "[RECUS.]",
}


def _fechar_transcricao(f: ficheiro.Ficha, eventos: list[transcricao.Evento]) -> int:
    """O relatório da transcrição, a gravação (só se algo mudou) e o exit code."""
    mudou = [e for e in eventos if e.resultado in ("novo", "atualizado")]
    recusados = [e for e in eventos if e.resultado == "recusado"]
    print()
    for evento in eventos:
        print(f"  {_MARCAS_TRANSCRICAO[evento.resultado]} {evento.chave}")
        if evento.detalhe:
            print(f"           {evento.detalhe}")
    print()
    if mudou:
        ficheiro.gravar(f, origem="transcrever")
        print(f"Ficha gravada em {ficheiro.caminho(f.loja)} — tudo indicado.")
        print("Confirmar é outro gesto, e outra pessoa pode fazê-lo:")
        print(f"  python criar_loja.py --confirmar --loja {f.loja} --por <quem> CAMPO…")
    else:
        print("Nada mudou: nada foi gravado.")
    if recusados:
        print()
        print(f"{len(recusados)} recusados ficaram por escrever. Corrija e corra")
        print("outra vez — o que já estava bem não se perde.")
    return 1 if recusados else 0


def _mostrar_pergunta(campo: tabela.Campo, resultado: validacao.Resultado,
                      nota: str, f: ficheiro.Ficha) -> None:
    print()
    print(f"{campo.seccao} · {campo.chave}")
    print(f"  {campo.pergunta}")
    if campo.escolhas:
        print("  opções: " + " · ".join(campo.escolhas))
    if campo.exemplo:
        print(f"  ex.: {campo.exemplo}")
    if campo.ajuda:
        print(f"  ({campo.ajuda})")
    bruto = f.bruto(campo.chave)
    if resultado.estado == "invalido" and bruto is not None:
        if isinstance(bruto, list):
            bruto = "; ".join(str(v) for v in bruto)
        print(f"  agora: «{bruto}» — {resultado.mensagem}")
    if nota:
        print(f"  conflito: {nota}")


def _transcrever_interativo(args, f: ficheiro.Ficha, *, por: str, fonte: str,
                            hoje: str) -> int:
    """Sem pares na linha de comandos, pergunta-se um a um o que falta.

    A lista de alvos é a mesma do --validar: o que bloqueia, mais os dois lados
    de cada contradição. Enter salta, «q» termina — e o que já foi respondido
    fica gravado à mesma, porque uma sessão interrompida não deita fora meia
    hora de chamada com o cliente.
    """
    resultados = validacao.avaliar(f)
    conflitos = validacao.contradicoes(f)
    em_conflito = {c for conflito in conflitos for c in conflito.campos}
    notas: dict[str, str] = {}
    for conflito in conflitos:
        for chave in conflito.campos:
            notas[chave] = f"{conflito.descricao} Perguntar: {conflito.pergunta}"
    alvos: list[tabela.Campo] = []
    for campo in tabela.CAMPOS:
        resultado = resultados.get(campo.chave)
        if resultado is None:
            continue
        if resultado.estado in validacao.BLOQUEIA or campo.chave in em_conflito:
            alvos.append(campo)
        elif args.com_complemento and resultado.estado == "opcional_em_falta":
            alvos.append(campo)
    if not alvos:
        print(f"Nada por resolver em {f.loja}.")
        return 0
    print()
    print(f"{f.loja}: {len(alvos)} campos por resolver. Enter salta, «q» termina.")
    eventos: list[transcricao.Evento] = []
    for campo in alvos:
        _mostrar_pergunta(campo, resultados[campo.chave],
                          notas.get(campo.chave, ""), f)
        while True:
            try:
                linha = input("  > ")
            except EOFError:
                print()
                linha = "q"
            if linha.strip().lower() == "q":
                return _fechar_transcricao(f, eventos)
            if not linha.strip():
                break
            # Um par de cada vez, e não o lote inteiro: a resposta pode abrir
            # a porta condicional da pergunta que vem a seguir.
            evento = transcricao.transcrever(
                f, [(campo.chave, linha)], por=por, fonte=fonte, hoje=hoje)[0]
            if evento.resultado != "recusado":
                eventos.append(evento)
                break
            print(f"     recusado: {evento.detalhe}")
    return _fechar_transcricao(f, eventos)


def _transcrever(args, f: ficheiro.Ficha) -> int:
    """Responde campos da ficha sem editar JSON à mão.

    Duas formas: pares CAMPO=VALOR na linha de comandos, ou nenhum par e o
    comando pergunta, um a um, só o que está por resolver. Nada é confirmado
    aqui: transcrever indica; confirmar é outro gesto.
    """
    por = args.por
    fonte = args.fonte or "transcricao"
    hoje = date.today().isoformat()
    if args.nao_aplicavel and args.itens:
        print("Ou pares CAMPO=VALOR, ou --nao-aplicavel CAMPO… — os dois juntos não.")
        return 2
    if args.nao_aplicavel:
        eventos = transcricao.marcar_nao_aplicavel(
            f, args.nao_aplicavel, por=por, fonte=fonte, hoje=hoje)
        return _fechar_transcricao(f, eventos)
    if not args.itens:
        return _transcrever_interativo(args, f, por=por, fonte=fonte, hoje=hoje)
    pares: list[tuple[str, str]] = []
    for item in args.itens:
        chave, sep, valor = item.partition("=")
        if not sep or not chave.strip():
            print(f"Não percebi «{item}»: o formato é CAMPO=VALOR.")
            return 2
        pares.append((chave.strip(), valor))
    eventos = transcricao.transcrever(
        f, pares, por=por, fonte=fonte, referencia=args.referencia, hoje=hoje)
    return _fechar_transcricao(f, eventos)


_MARCAS_CONFIRMACAO = {
    "confirmado": "[conf. ]",
    "ja_confirmado": "[ igual]",
    "recusado": "[RECUS.]",
}


def _confirmar(args, f: ficheiro.Ficha) -> int:
    """Passa campos indicados a confirmado, com quem e quando.

    Confirmar não muda valores: diz «revi e respondo por isto». O import do
    onboarding e o --transcrever indicam; este comando confirma — e é o único
    sítio onde o estado confirmado nasce.
    """
    if not args.por:
        print("Falta --por: confirmar sem dizer quem confirmou não é confirmação.")
        return 2
    em = args.em or date.today().isoformat()
    try:
        date.fromisoformat(em)
    except ValueError:
        print(f"Data inválida: «{em}». O formato é AAAA-MM-DD.")
        return 2
    combinacoes = sum(bool(x) for x in (args.todos, args.criticos, args.itens))
    if combinacoes > 1:
        print("Escolha uma: CAMPO…, --criticos ou --todos.")
        return 2
    if args.todos:
        chaves = [c.chave for c in tabela.CAMPOS if f.estado(c.chave) == "indicado"]
    elif args.criticos:
        chaves = validacao.criticos_por_confirmar(f)
    elif args.itens:
        chaves = []
        for item in args.itens:
            if "=" in item:
                print(f"«{item}» traz um valor: o --confirmar só recebe nomes de")
                print("campos. Para responder, use o --transcrever.")
                return 2
            chaves.append(item.strip())
    else:
        print("Diga o que confirmar: CAMPO…, --criticos ou --todos.")
        return 2
    if not chaves:
        print(f"Nada a confirmar em {f.loja}.")
        return 0
    eventos = transcricao.confirmar(f, chaves, por=args.por, em=em)
    confirmados = [e for e in eventos if e.resultado == "confirmado"]
    recusados = [e for e in eventos if e.resultado == "recusado"]
    print()
    for evento in eventos:
        print(f"  {_MARCAS_CONFIRMACAO[evento.resultado]} {evento.chave}")
        if evento.detalhe:
            print(f"           {evento.detalhe}")
    print()
    if confirmados:
        ficheiro.gravar(f, origem="confirmar")
        print(f"Ficha gravada — {len(confirmados)} confirmados por {args.por} em {em}.")
    else:
        print("Nada mudou: nada foi gravado.")
    estagio, motivos = validacao.prontidao(f)
    if estagio == "pronto_dry_run":
        print()
        print("A ficha está PRONTA PARA DRY-RUN. A seguir:")
        print(f"  python criar_loja.py --preview --loja {f.loja}")
    return 1 if recusados else 0


def _candidatos(nome: str) -> int:
    """Os candidatos a conhecimento desta loja. Só lê: não cria a base se ela
    não existir -- uma inspeção não pode criar aquilo que vai inspecionar."""
    caminho = registo_d.caminho_da_loja(nome, criar=False)
    if not caminho.is_file():
        print(f"{nome}: ainda não há base de candidatos ({caminho}).")
        print("A base nasce quando a descoberta ou a revisão forem usadas,")
        print("nunca por omissão.")
        return 0
    con = registo_d.abrir_db_para_leitura(caminho)
    try:
        todos = registo_d.listar(con)
        # As evidências só existem do esquema v3 em diante, e uma base antiga
        # aberta só para leitura não é migrada -- sem a guarda, a pergunta
        # seguinte era um erro de SQL em vez de uma lista vazia.
        evidencias = {}
        if todos and registo_d.esquema(con) >= 3:
            evidencias = {c.id: registo_d.evidencias_de(con, c.id)
                          for c in todos}
    finally:
        con.close()
    if not todos:
        print(f"{nome}: a base existe mas não tem candidatos.")
        return 0
    conta: dict[str, int] = {}
    for c in todos:
        conta[c.estado] = conta.get(c.estado, 0) + 1
    print()
    print(f"Candidatos de {nome} — {len(todos)} no total: "
          + " · ".join(f"{n} {e}" for e, n in sorted(conta.items())))
    print()
    for c in todos:
        topico = f" · {c.topico}" if c.topico else ""
        print(f"  [{c.estado:<9}] {c.id}  {c.tipo}{topico} ({c.forca_evidencia})")
        afirmacao = c.afirmacao if len(c.afirmacao) <= 110 else c.afirmacao[:107] + "..."
        print(f"              {afirmacao}")
        if c.estado != "a_rever":
            print(f"              revisto por {c.revisto_por} em {c.revisto_em}")
        if c.fonte_url:
            print(f"              fonte: {c.fonte_url}")
        evs = evidencias.get(c.id, [])
        if evs:
            corridas = sorted({e.corrida_id for e in evs})
            print(f"              evidências: {len(evs)} · "
                  f"corrida(s): {', '.join(corridas)}")
    print()
    print("Rever um a um (não há aprovação em massa):")
    print(f"  python criar_loja.py --rever <id> --loja {nome} "
          "--acao aprovar|editar|rejeitar|perguntar --por <quem>")
    return 0


_USO_VAZIO = {"entrada": 0, "saida": 0, "cache_escrita": 0,
              "cache_leitura": 0, "latencia_ms": 0, "chamadas": 0}


def _somar_uso(total: dict, parte: dict) -> None:
    for chave in _USO_VAZIO:
        total[chave] += int(parte.get(chave, 0))


def _config_para_descoberta(nome: str) -> configuracao.Config:
    """A configuração de uma corrida de descoberta, a partir do que existe.

    Duas situações legítimas:

    - A loja já tem estrutura operacional (`lojas/<nome>/loja.toml`): a
      configuração é a normal da instalação, com os segredos que a
      descoberta não usa dispensados -- Graph, Shopify e MAILBOX não servem
      para ler páginas públicas.
    - A loja acabou de nascer pelo `--nova`: a ficha já vive em
      `estado/<nome>/`, mas ainda não há loja.toml nenhum, e exigi-lo aqui
      obrigava a gerar a estrutura operacional inteira só para descobrir
      conhecimento. A configuração mínima vem do ambiente e da pasta de
      estado -- os mesmos sítios de sempre -- sem Graph, sem Shopify e sem
      Mailbox, que esta corrida nunca toca.

    O regime de uma loja sem estrutura operacional é «ensaio», sempre, e a
    base de consumo é a canónica do estado dela -- nenhum dos dois se lê do
    ambiente: o `.env` é da instalação e pode ser partilhado entre lojas, e
    um REGIME=producao ou um DB_FILE de outra loja não podem fazer nascer
    esta em produção nem escrever o consumo dela na base de outra. O que
    continua a vir do ambiente é o que a corrida precisa e não é desta
    loja: fornecedor, modelo e os limites de texto.
    """
    if (Path("lojas") / nome / "loja.toml").is_file():
        # A loja entra por --loja; o LOJA_DIR segue-a, para a configuração
        # desta corrida ser a desta loja e não a do ambiente que por acaso
        # estiver definido.
        os.environ["LOJA_DIR"] = str(Path("lojas") / nome)
        return configuracao.carregar_config(
            True,
            configuracao.SEGREDOS_DO_GRAPH + configuracao.SEGREDOS_DA_SHOPIFY
            + ("MAILBOX",))
    configuracao.carregar_ambiente()
    definir_loja(nome)
    estado = configuracao.pasta_de_estado(Path("lojas") / nome)
    return configuracao.Config(
        api_key=configuracao.NAO_PEDIDO,
        tenant_id=configuracao.NAO_PEDIDO,
        client_id=configuracao.NAO_PEDIDO,
        client_secret=configuracao.NAO_PEDIDO,
        shopify_store=configuracao.NAO_PEDIDO,
        shopify_client_id=configuracao.NAO_PEDIDO,
        shopify_client_secret=configuracao.NAO_PEDIDO,
        mailbox=configuracao.CAIXA_NAO_PEDIDA,
        modelo=os.environ.get("MODELO", "claude-sonnet-5").strip(),
        knowledge_dir=Path("lojas") / nome / "knowledge",
        blocklist=Path("lojas") / nome / "blocklist.txt",
        db=estado / "assistente.db",
        max_body=int(os.environ.get("MAX_BODY_CHARS", "4000")),
        fio_mensagens=int(os.environ.get("THREAD_MESSAGES", "8")),
        fio_chars=int(os.environ.get("THREAD_CHARS", "800")),
        dry_run=True,
        empresa=nome,
        assinatura="",
        cat_rascunho="",
        cat_humano="",
        aviso="",
        resolver_identidade=True,
        pre_rascunhos=True,
        registo_compromissos=True,
        respostas_parciais=True,
        processar_imagens=True,
        outra_caixa_verificacao="",
        fornecedor_ia=(os.environ.get("FORNECEDOR_IA")
                       or configuracao.FORNECEDOR_IA_OMISSAO).strip().lower(),
        regime="ensaio",
        raiz=Path("lojas") / nome,
        estado=estado,
    )


def _descobrir(nome: str, *, cfg=None, modelo=None,
               buscar=None, resolver=None) -> int:
    """Uma corrida de descoberta inteira: seleção, recolha, extração,
    agregação e -- só com a corrida completa -- perguntas ao lojista.

    O `cfg` e o `modelo` são injetáveis como o `buscar` e o `resolver` dos
    outros passos: os testes correm o fio inteiro sem rede nem credenciais.
    Sem eles, a configuração vem do ambiente desta instalação -- ver
    `_config_para_descoberta()`: uma loja que só tem o estado do `--nova`
    (sem loja.toml) descobre na mesma, sem estrutura operacional gerada
    antes de tempo.

    A unidade de chamada é a página: um documento, uma chamada (ou uma por
    pedaço, se a página for grande), nunca duas páginas no mesmo pedido. Uma
    página falhada -- na seleção (homepage ilegível, página indicada pelo
    lojista que a fronteira ou o robots não deixaram ler), na recolha ou na
    extração -- conta como falhada e a corrida não fica completa: uma página
    que não se leu não é uma ausência de informação, e só a ausência provada
    autoriza perguntas. As exclusões deliberadas da seleção (sem relevância,
    fora do domínio, cap, links descobertos que o robots proíbe) não são
    falhas: nenhuma delas é uma página que a corrida se comprometeu a ler.

    O consumo de **todas** as chamadas, incluídas as das extrações falhadas,
    vai para o registo de consumo da loja (`descoberta.extrair`) e para os
    contadores da corrida. Não há ledger paralelo: os quatro contadores de
    tokens são os mesmos do protocolo do modelo.

    Duas guardas antes de qualquer chamada faturável:

    - **Crédito (§3.19 da arquitetura da beta):** enquanto o enforcement
      canónico (crédito/lease/reserva) não estiver integrado neste fluxo, a
      descoberta só corre com um fornecedor de ensaio (`FORNECEDOR_IA=falso`).
      Com um fornecedor faturável a corrida recusa-se **antes** de qualquer
      chamada -- nenhuma página é pedida ao modelo sem enforcement.
    - **Metering:** o destino canónico do consumo (a `assistente.db` da loja)
      é aberto -- e criado, se ainda não existir -- depois da seleção e antes
      da primeira chamada: uma seleção vazia (site em baixo, typo) não cria
      a base, porque não há trabalho nenhum para meter. Se não se puder
      escrever lá, não se gasta nada. E o registo do consumo corre num
      `finally`: uma falha na agregação, depois das extrações, não pode
      deixar o gasto por gravar.
    """
    f = ficheiro.carregar(nome)
    if cfg is None:
        cfg = _config_para_descoberta(nome)
    # Resolvidos aqui dentro, e não como omissões na assinatura: uma omissão
    # fica congelada na definição e um `main()` a sério não a pode trocar
    # -- e é o `main()` que os testes de ponta a ponta correm.
    buscar = buscar or web_d.buscar
    resolver = resolver or web_d.resolver_dns
    if cfg.fornecedor_ia not in _IA_DUBLES:
        print(f"{nome}: a descoberta com FORNECEDOR_IA={cfg.fornecedor_ia!r} "
              "faz chamadas faturáveis ao modelo, e o enforcement de crédito")
        print("(§3.19: lease/reserva antes de gastar) ainda não está integrado")
        print("neste fluxo. Sem ele, nenhuma chamada billable pode sair.")
        print()
        print("Para desenvolvimento e testes locais, use o fornecedor de")
        print("ensaio: FORNECEDOR_IA=falso. Nada foi chamado nem gravado.")
        return 1
    if modelo is None:
        modelo = criar_modelo(cfg)

    cache = recolha.CacheDeBusca(buscar)
    selecao = paginas_d.selecionar(f.utilizaveis(), buscar=cache,
                                   resolver=resolver)
    if not selecao.paginas:
        print(f"{nome}: a seleção não escolheu página nenhuma"
              + (f" ({selecao.falha})." if selecao.falha else "."))
        print("Sem páginas não há corrida -- nada foi gravado, e nenhuma")
        print("ausência foi provada.")
        return 1

    # Preflight de metering: o destino canónico do consumo tem de existir e
    # aceitar escrita ANTES da primeira chamada ao modelo -- e só depois da
    # seleção: sem páginas não há trabalho, e uma base criada por uma
    # seleção vazia mente sobre o consumo da loja. A base é a do núcleo --
    # nenhuma contabilidade paralela se cria aqui.
    try:
        registo_n.abrir_db(cfg.db).close()
    except Exception as erro:
        print(f"{nome}: não foi possível abrir o registo de consumo da loja "
              f"em {cfg.db}: {erro}")
        print("Sem destino de persistência para o consumo, nenhuma chamada")
        print("ao modelo se faz. Nada foi chamado nem gravado.")
        return 1

    rec = recolha.recolher(selecao, buscar=cache)
    campos = extracao.campos_para(
        {t for p in selecao.paginas for t in p.topicos})
    achados: list = []
    recusas: list = []
    # Falhas da seleção que significam «não conseguimos conhecer o
    # conteúdo»: a homepage falhada, e cada página que o lojista indicou e
    # que a fronteira ou o robots não deixaram ler. Contam para a
    # completude como qualquer página falhada. Ficam de fora as exclusões
    # deliberadas (sem relevância, fora do domínio, cap) e as dos links
    # descobertos (campo vazio): nenhuma é uma página que a corrida se
    # comprometeu a ler.
    falhas_selecao: list[tuple[str, str]] = []
    if selecao.falha:
        url_homepage = next(
            (r.url for r in selecao.recusas
             if r.campo == paginas_d.CAMPO_HOMEPAGE
             and r.motivo == selecao.falha), "(homepage)")
        falhas_selecao.append((url_homepage, selecao.falha))
    falhas_selecao.extend(
        (r.url, r.motivo) for r in selecao.recusas
        if r.campo and r.campo != paginas_d.CAMPO_HOMEPAGE
        and r.motivo in ("recusada_pela_fronteira", "robots_proibe"))
    falhas: list[tuple[str, str]] = falhas_selecao + [
        (fl.url, fl.motivo) for fl in rec.falhas]
    falhas_extracao = 0
    uso = dict(_USO_VAZIO)
    con = registo_d.abrir_db(registo_d.caminho_da_loja(nome))
    try:
        corrida = registo_d.abrir_corrida(
            con, loja=nome, fornecedor=cfg.fornecedor_ia, modelo=cfg.modelo,
            esquema_versao=extracao.ESQUEMA_VERSAO,
            prompt_versao=extracao.PROMPT_VERSAO,
            paginas_pedidas=len(selecao.paginas) + len(falhas_selecao))
        try:
            for documento in rec.documentos:
                try:
                    leitura = extracao.extrair(documento, modelo=modelo,
                                               campos_visiveis=campos)
                except extracao.ErroExtracao as erro:
                    falhas_extracao += 1
                    falhas.append((documento.url, erro.motivo))
                    achados.extend(erro.parciais)
                    recusas.extend(erro.recusas)
                    _somar_uso(uso, erro.uso)
                else:
                    achados.extend(leitura.achados)
                    recusas.extend(leitura.recusas)
                    _somar_uso(uso, leitura.uso)
            escritos = agregacao.gravar(con, loja=nome, corrida_id=corrida.id,
                                        achados=achados)
            fechada = registo_d.fechar_corrida(
                con, corrida.id,
                paginas_processadas=len(rec.documentos) - falhas_extracao,
                paginas_falhadas=len(falhas), chamadas=uso["chamadas"],
                input_tokens=uso["entrada"], output_tokens=uso["saida"],
                cache_write_tokens=uso["cache_escrita"],
                cache_read_tokens=uso["cache_leitura"])
            perguntas: tuple = ()
            if fechada.estado == "completa":
                respondidos = {
                    chave for chave in f.campos
                    if f.estado(chave) in ("indicado", "confirmado",
                                           "nao_aplicavel")
                }
                perguntas = agregacao.perguntas_em_falta(
                    con, loja=nome, corrida=fechada, achados=achados,
                    valores_ficha=f.utilizaveis(), respondidos=respondidos)
        finally:
            # O consumo grava-se aconteça o que acontecer à agregação: as
            # chamadas já foram pagas quando a agregação falha, e um gasto
            # sem linha no registo é o que esta guarda existe para impedir.
            if uso["chamadas"]:
                registo_n.registar_consumo_se_houver_base(
                    cfg.db, "descoberta.extrair", cfg, uso,
                    chamadas=uso["chamadas"])
    finally:
        con.close()

    print()
    print(f"Descoberta de {nome} — corrida {corrida.id} ({fechada.estado})")
    print()
    print(f"  páginas: {fechada.paginas_pedidas} pedidas · "
          f"{fechada.paginas_processadas} lidas · "
          f"{fechada.paginas_falhadas} falhadas")
    for url, motivo in falhas:
        print(f"    falhou: {url} ({motivo})")
    print(f"  achados: {len(achados)} · recusados na validação: "
          f"{len(recusas)}")
    print(f"  candidatos gravados: {len(escritos)} (todos a_rever)")
    if fechada.estado == "completa":
        print(f"  perguntas ao lojista: {len(perguntas)}")
    else:
        print("  perguntas ao lojista: nenhuma -- a corrida não está")
        print("  completa, e uma página falhada não é uma resposta em falta.")
    print(f"  chamadas ao modelo: {uso['chamadas']} · tokens: "
          f"{uso['entrada']} in · {uso['saida']} out · "
          f"{uso['cache_escrita']} cache-write · "
          f"{uso['cache_leitura']} cache-read")
    print()
    if escritos or perguntas:
        print("A seguir:")
        print(f"  python criar_loja.py --candidatos --loja {nome}")
    return 0 if fechada.estado == "completa" else 1


def _detalhe_candidato(caminho: Path, id: str, nome: str) -> int:
    """O candidato inteiro, read-only. A listagem corta a afirmação para dar
    overview; decidir sem ver a afirmação completa, as condições, a fonte e os
    sinais não é revisão -- por isso o detalhe existe e não escreve nada."""
    if not caminho.is_file():
        print(f"Não há base de candidatos em {caminho}.")
        return 1
    con = registo_d.abrir_db_para_leitura(caminho)
    try:
        c = registo_d.obter(con, id)
    finally:
        con.close()
    if c is None:
        print(f"O candidato {id} não existe nesta loja.")
        print(f"A lista: python criar_loja.py --candidatos --loja {nome}")
        return 1
    print()
    print(f"Candidato {c.id} — loja {c.loja} — estado: {c.estado}")
    print()
    print(f"  tipo:        {c.tipo}")
    if c.categoria:
        print(f"  categoria:   {c.categoria}")
    if c.topico:
        print(f"  tópico:      {c.topico}")
    print()
    print(f"  afirmação:   {c.afirmacao}")
    if c.afirmacao_original and c.afirmacao_original != c.afirmacao:
        print(f"  original:    {c.afirmacao_original}")
    if c.orientacao_cliente:
        print()
        print(f"  ao cliente:  {c.orientacao_cliente}")
    if c.condicoes:
        print(f"  condições:   {c.condicoes}")
    if c.excecoes:
        print(f"  exceções:    {c.excecoes}")
    if c.fonte_url or c.fonte_excerto or c.fonte_tipo:
        print()
        if c.fonte_tipo:
            print(f"  fonte ({c.fonte_tipo}):")
        else:
            print("  fonte:")
        if c.fonte_url:
            print(f"    url:     {c.fonte_url}")
        if c.fonte_excerto:
            print(f"    excerto: {c.fonte_excerto}")
    print()
    print(f"  evidência:   {c.forca_evidencia}"
          + (f" ({', '.join(c.sinais_evidencia)})" if c.sinais_evidencia
             else " (sem sinais)"))
    if c.conflito_com:
        print(f"  em conflito com: {c.conflito_com}")
    if c.campo_ficha:
        print(f"  campo da ficha:  {c.campo_ficha}")
    print(f"  criado em:   {c.criado_em}")
    if c.estado != "a_rever":
        print(f"  revisto por: {c.revisto_por} em {c.revisto_em}")
        if c.nota_revisao:
            print(f"  nota:        {c.nota_revisao}")
    else:
        print()
        print("Decidir (um de cada vez, com o teu nome):")
        print(f"  python criar_loja.py --rever {c.id} --loja {nome} "
              "--acao aprovar|editar|rejeitar|perguntar --por <quem>")
    return 0


def _rever(args, nome: str) -> int:
    """--rever <id> sem --acao mostra o candidato inteiro (read-only); com
    --acao é uma decisão humana sobre ele. Um de cada vez, com nome."""
    caminho = registo_d.caminho_da_loja(nome, criar=False)
    if not args.acao:
        return _detalhe_candidato(caminho, args.rever, nome)
    if not args.por:
        print("Falta --por: rever sem dizer quem reviu não é revisão.")
        return 2
    if args.acao not in revisao.ACOES:
        print(f"Ação desconhecida: «{args.acao}». Use uma de: "
              + ", ".join(revisao.ACOES) + ".")
        return 2
    if args.acao == "editar" and not args.texto.strip():
        print("Editar sem --texto não é edição.")
        return 2
    if not caminho.is_file():
        print(f"Não há base de candidatos em {caminho}: nada a rever.")
        return 1
    con = registo_d.abrir_db(caminho)
    try:
        try:
            if args.acao == "editar":
                c = revisao.editar(con, args.rever, texto=args.texto,
                                   por=args.por, nota=args.nota)
            elif args.acao == "aprovar":
                c = revisao.aprovar(con, args.rever, por=args.por, nota=args.nota)
            elif args.acao == "rejeitar":
                c = revisao.rejeitar(con, args.rever, por=args.por, nota=args.nota)
            else:
                c = revisao.perguntar(con, args.rever, por=args.por, nota=args.nota)
        except ErroCandidato as erro:
            print(f"Recusado: {erro}")
            return 1
    finally:
        con.close()
    print(f"  [{c.estado}] {c.id} — revisto por {c.revisto_por} em {c.revisto_em}")
    if c.estado == "editado":
        print(f"  original: {c.afirmacao_original}")
        print(f"  revisto:  {c.afirmacao}")
    return 0


def _prontidao(args) -> int:
    """Esta loja está pronta para ativar? Derivado das fontes, read-only.

    Não grava ficha, não cria estado/, não escreve em lojas/ e não injeta o
    ambiente no processo: ler é tudo o que faz, e por isso pode ser corrido
    as vezes que forem precisas enquanto se fecham blockers.
    """
    nome = _nome_da_loja(args.loja)
    f = onboarding.ficha_existente(nome)
    if f is None:
        print(f"Não há ficha em estado/{nome}/ficha.json.")
        print()
        print("Comece por:")
        print(f"  python criar_loja.py --nova {nome}")
        print("  python criar_loja.py --importar onboarding.json --escrever")
        return 1
    rel = ativacao.avaliar_loja(f, ambiente=args.ambiente)
    print(ativacao.texto(rel))
    return 0 if rel.pronta else 1


# Os segredos que o fragmento deixa por preencher, de propósito. Nenhum deles
# entra num formulário, numa ficha, ou num ficheiro que esta ferramenta escreva.
_SEGREDOS = (
    ("ANTHROPIC_API_KEY", "a chave da conta da agência"),
    ("GRAPH_CLIENT_SECRET", "o segredo do registo no Entra"),
    ("SHOPIFY_CLIENT_SECRET", "o segredo da app privada"),
)


def _fragmento_env(f: ficheiro.Ficha) -> str:
    """O .env a partir do que a ficha sabe, com os segredos por preencher.

    Impresso, nunca escrito: um ficheiro com credenciais escrito por uma
    ferramenta que versiona ficheiros é uma questão de tempo até ser
    commitado. Quem instala cola isto no .env da máquina e preenche as três
    linhas que faltam.

    Duas linhas são decisão da casa e não da ficha: uma loja nova arranca
    sempre com DRY_RUN=true e REGIME=ensaio. Sem a segunda escrita, a omissão
    do runtime é producao — e uma loja nova nunca começa em produção por
    omissão. Um fornecedor ou plataforma SEM ADAPTADOR sai comentado: uma
    linha executável fingia uma integração que não existe.

    O SHOPIFY_CLIENT_ID entra pela ficha e não pelo varrimento dos destinos
    `.env`: na tabela o destino dele é o shopify.app.toml, mas o --prontidao
    também o exige no ambiente. É identificador, não segredo.
    """
    linhas = [
        "# Fragmento gerado da ficha. Cole no .env e preencha os segredos.",
        f"LOJA_DIR=lojas/{f.loja}",
    ]
    for variavel, adaptador, chave in (
        ("FORNECEDOR", ativacao.adaptador_correio(f), "qual.fornecedor_email"),
        ("PLATAFORMA", ativacao.adaptador_comercio(f), "qual.plataforma"),
    ):
        if adaptador:
            linhas.append(f"{variavel}={adaptador}")
            continue
        valor = f.valor(chave)
        if valor is None:
            linhas.append(f"# {variavel}=     # por responder na ficha: {chave}")
        else:
            linhas.append(f"# {variavel}=     # SEM ADAPTADOR para «{valor}» —")
            linhas.append("#                  sem integração não há configuração executável")
    linhas.append("DRY_RUN=true        # uma loja nova começa sempre em simulação")
    linhas.append("REGIME=ensaio       # sem esta linha, a omissão é producao")
    por_variavel: dict[str, str] = {}
    for campo in tabela.CAMPOS:
        if not campo.destino.startswith(".env "):
            continue
        valor = f.valor(campo.chave)
        if valor is not None:
            por_variavel[campo.destino.split(" ", 1)[1]] = str(valor)
    caixa = f.valor("qual.caixa_apoio")
    if caixa:
        por_variavel["MAILBOX"] = str(caixa)
    # O client ID da app Shopify é um identificador, não um segredo, e o
    # --prontidao exige-o no ambiente. O destino dele na tabela é o
    # shopify.app.toml e não o .env, por isso o ciclo acima nunca o via — e
    # quem seguia este fragmento à letra ficava com a loja bloqueada.
    shopify = ativacao.adaptador_comercio(f) == "shopify"
    if shopify:
        client_id = f.valor("tec.shopify_client_id")
        if client_id is not None:
            por_variavel["SHOPIFY_CLIENT_ID"] = str(client_id)
    for variavel in sorted(por_variavel):
        linhas.append(f"{variavel}={por_variavel[variavel]}")
    linhas.append("")
    for variavel, nota in _SEGREDOS:
        linhas.append(f"{variavel}=          # {nota}")
    em_falta = [(c.chave, c.destino) for c in tabela.da_fase("tecnica")
                if c.destino.startswith(".env ") and f.valor(c.chave) is None]
    if shopify and f.valor("tec.shopify_client_id") is None:
        em_falta.append(("tec.shopify_client_id",
                         ".env SHOPIFY_CLIENT_ID (e shopify-app/shopify.app.toml)"))
    if em_falta:
        linhas.append("")
        linhas.append("# Por responder na ficha, e por isso não vêm preenchidos:")
        for chave, destino in em_falta:
            linhas.append(f"#   {chave} -> {destino}")
    return chr(10).join(linhas)


def _custo(f: ficheiro.Ficha, nome: str) -> str:
    """Quanto custa por mês, a partir do volume e do prompt desta loja.

    Não inventa preços nem pressupostos: os preços vêm do nucleo/custo.py, os
    multiplicadores de cache também, e o tamanho do prefixo é medido no prompt
    que esta loja gerou. O que fica de fora fica dito -- a saída do modelo não
    se estima sem dados desta loja, e este número é um piso, não uma fatura.
    """
    from nucleo.config import FORNECEDOR_IA_OMISSAO
    from nucleo.custo import precos_de
    from nucleo.prompt import (
        carregar_base, documentos_de, fragmentos_de, montar_prompt,
    )

    pasta = Path("lojas") / nome
    if not (pasta / "prompt" / "voz.md").is_file():
        return ("Ainda não há loja gerada para medir o prompt." + chr(10)
                + f"  python criar_loja.py --gerar --loja {nome} --escrever")
    modelo = str(f.valor("tec.modelo") or "claude-sonnet-5")
    volume = f.valor("qual.volume_emails_dia")
    if volume is None:
        return "Falta qual.volume_emails_dia na ficha; sem volume não há estimativa."

    # Sem .env, e portanto sem Config: a estimativa é para o fornecedor por
    # omissão, que é o que a loja vai ter se ninguém disser o contrário.
    precos = precos_de(FORNECEDOR_IA_OMISSAO, modelo)
    if precos is None:
        return f"O modelo {modelo} não está na tabela de preços do nucleo/custo.py."
    entrada = precos.entrada

    prompt = montar_prompt(
        str(f.valor("neg.nome_comercial") or nome),
        str(f.valor("voz.assinatura") or ""),
        carregar_base(documentos_de(pasta / "knowledge")),
        **fragmentos_de(pasta / "prompt"),
        limiar_urgencia=int(f.valor("esc.limiar_urgencia_eur") or 150),
        frequencia_urgente=str(f.valor("esc.frequencia_urgente") or ""),
    )
    # A mesma aproximação que o verificar.py usa quando não pode contar tokens
    # a sério: três caracteres por token.
    tokens = len(prompt) // 3
    por_email = tokens * precos.cache_leitura * entrada / 1_000_000
    mes = por_email * int(volume) * 30

    return chr(10).join([
        f"Loja {nome} · modelo {modelo} · {volume} emails por dia",
        "",
        f"  prefixo do prompt      ~{tokens} tokens",
        f"  leitura de cache       {precos.cache_leitura:g}x o preço de entrada "
        f"({entrada:.2f} $/M)",
        f"  por email              ~{por_email:.4f} $",
        f"  por mês (30 dias)      ~{mes:.2f} $",
        "",
        "É um piso, não uma fatura: conta a leitura do prefixo em cache, que é o",
        "termo dominante, e deixa de fora a saída do modelo, o histórico do fio e",
        "as escritas de cache. Esses só se medem com tráfego a sério, e o",
        "metricas.py mostra-os a partir do registo.",
    ])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Admissão de uma loja: formulários, ficha e validação.",
    )
    p.add_argument("--loja", default="",
                   help="nome da loja, ex.: a-nova-loja (ou lojas/a-nova-loja)")
    p.add_argument("--nova", default="", metavar="NOME",
                   help="abre a ficha de uma loja nova")
    p.add_argument("--importar", default="", metavar="FICHEIRO",
                   help="importa um onboarding.json do website para a ficha; "
                        "sem --escrever é só o plano")
    p.add_argument("--transcrever", action="store_true",
                   help="responde campos da ficha: CAMPO=VALOR…, ou um a um "
                        "sobre o que falta quando não há pares")
    p.add_argument("--confirmar", action="store_true",
                   help="confirma campos já respondidos (precisa de --por)")
    p.add_argument("--prontidao", action="store_true",
                   help="está pronta para ativar? Relatório derivado, read-only")
    p.add_argument("--ambiente", default="", metavar="FICHEIRO",
                   help="no --prontidao, o ficheiro de ambiente a inspecionar "
                        "(omissão: env/<loja>.env, depois .env)")
    p.add_argument("--por", default="",
                   help="quem transcreve, confirma ou revê (obrigatório no "
                        "--confirmar e no --rever)")
    p.add_argument("--em", default="", metavar="AAAA-MM-DD",
                   help="a data da confirmação (por omissão: hoje)")
    p.add_argument("--fonte", default="",
                   help="de onde vieram as respostas (omissão: transcricao)")
    p.add_argument("--referencia", default="",
                   help="p.ex. o email ou a chamada de onde foram transcritas")
    p.add_argument("--todos", action="store_true",
                   help="no --confirmar, todos os campos indicados")
    p.add_argument("--criticos", action="store_true",
                   help="no --confirmar, só os campos críticos por confirmar")
    p.add_argument("--nao-aplicavel", nargs="+", default=[], metavar="CAMPO",
                   dest="nao_aplicavel",
                   help="no --transcrever, marca campos como não aplicáveis")
    p.add_argument("--contagem", action="store_true",
                   help="quantos campos existem, por volta")
    p.add_argument("--qualificacao", action="store_true",
                   help="as perguntas de viabilidade, antes do preço")
    p.add_argument("--mapa", action="store_true",
                   help="uma linha por campo, para montar o formulário noutra ferramenta")
    p.add_argument("--contrato", action="store_true",
                   help="a qualificação em JSON, para o website a consumir")
    p.add_argument("--formulario", action="store_true",
                   help="a primeira volta do formulário do cliente")
    p.add_argument("--validar", action="store_true",
                   help="o que falta, o que é inválido e o que se contradiz")
    p.add_argument("--seguimento", action="store_true",
                   help="a segunda volta, só com o que ficou por resolver")
    p.add_argument("--ficha-publica", action="store_true", dest="ficha_publica",
                   help="a parte versionável da ficha, sem contactos nem casos")
    p.add_argument("--gerar", action="store_true",
                   help="mostra o que seria escrito em lojas/<nome>/")
    p.add_argument("--escrever", action="store_true",
                   help="com --gerar ou --importar, escreve mesmo")
    p.add_argument("--preview", action="store_true",
                   help="gera para entregas/, a partir do que está só indicado")
    p.add_argument("--adotar", default="", metavar="FICHEIRO",
                   help="entrega um ficheiro gerado aos humanos, para sempre")
    p.add_argument("--tecnica", action="store_true",
                   help="o formulário da configuração técnica")
    p.add_argument("--env", action="store_true",
                   help="o fragmento de .env com os identificadores já preenchidos")
    p.add_argument("--custo", action="store_true",
                   help="quanto custa por mês, a partir do volume e do prompt gerado")
    p.add_argument("--candidatos", action="store_true",
                   help="os candidatos a conhecimento da loja (read-only)")
    p.add_argument("--descobrir", action="store_true",
                   help="corre uma descoberta: lê as páginas do site, extrai "
                        "achados com o modelo e grava candidatos a_rever")
    p.add_argument("--rever", default="", metavar="ID",
                   help="sem --acao, mostra o candidato inteiro (read-only); "
                        "com --acao aprovar|editar|rejeitar|perguntar e --por "
                        "<quem>, decide [--nota …] [--texto …]")
    p.add_argument("--acao", default="",
                   help="no --rever, a decisão: aprovar, editar, rejeitar, perguntar")
    p.add_argument("--texto", default="",
                   help="no --rever --acao editar, a afirmação revista")
    p.add_argument("--nota", default="",
                   help="no --rever, uma nota que fica gravada com a decisão")
    p.add_argument("--com-complemento", action="store_true", dest="com_complemento",
                   help="no seguimento, junta as perguntas opcionais que ficaram por fazer")
    p.add_argument("--tudo", action="store_true",
                   help="no relatório, mostra também os campos que estão bem")
    p.add_argument("--para", default="",
                   help="escreve num ficheiro em vez do sítio por omissão")
    p.add_argument("itens", nargs="*", metavar="CAMPO=VALOR",
                   help="no --transcrever, as respostas; no --confirmar, os campos")
    args = p.parse_args(argv)

    saida_utf8()

    acoes = [args.contagem, args.qualificacao, args.mapa, args.contrato, args.formulario,
             args.validar, args.seguimento, args.ficha_publica, bool(args.nova),
             bool(args.importar), args.gerar, args.preview, bool(args.adotar),
             args.tecnica, args.env, args.custo, args.transcrever, args.confirmar,
             args.prontidao, args.candidatos, args.descobrir, bool(args.rever)]
    if sum(bool(x) for x in acoes) != 1:
        p.error("escolha uma ação (ver --help)")

    if (args.itens or args.nao_aplicavel) and not (args.transcrever or args.confirmar):
        p.error("CAMPO=VALOR e --nao-aplicavel só com --transcrever ou --confirmar")

    if args.contagem:
        print()
        print(formulario.resumo_da_contagem(tabela.LOJA_TIPO))
        print()
        print("As duas últimas linhas são uma loja-tipo: só Portugal continental, sem")
        print("trocas e sem campanhas. É o número que interessa a quem preenche, porque")
        print("ninguém vê as três voltas ao mesmo tempo.")
        print()
        return 0

    if args.mapa:
        destino = Path(args.para) if args.para else ENTREGAS / "mapa-de-campos.md"
        _gravar(destino, formulario.mapa())
        print(f"Mapa de campos em {destino}")
        return 0

    if args.contrato:
        destino = Path(args.para) if args.para else CONTRATO_SITE
        _gravar(destino, formulario.contrato_qualificacao_json())
        n = len(formulario.contrato_qualificacao()["campos"])
        print(f"Contrato {formulario.CONTRATO} em {destino}")
        print(f"{n} perguntas de qualificação. A ficha não sai daqui.")
        return 0

    if args.qualificacao:
        texto = formulario.qualificacao()
        if args.para:
            _gravar(Path(args.para), texto)
            print(f"Qualificação em {args.para}")
        else:
            print(texto)
        return 0

    if args.nova:
        nome = _nome_da_loja(args.nova)
        alvo = ficheiro.caminho(nome)
        if alvo.is_file():
            print(f"Já existe uma ficha em {alvo}. Nada foi alterado.")
            return 1
        ficheiro.gravar(ficheiro.Ficha(loja=nome), origem="nova")
        print(f"Ficha aberta em {alvo}")
        print()
        print("A ficha vive em estado/, que está fora do git: tem contactos e material")
        print("operacional. O que pode ser versionado é a ficha pública, e sai do")
        print("--ficha-publica quando houver respostas.")
        print()
        print("A seguir:")
        print(f"  python criar_loja.py --formulario --loja {nome}")
        return 0

    if args.importar:
        return _importar(args)

    if args.prontidao:
        if not args.loja:
            p.error("o --prontidao precisa de --loja")
        return _prontidao(args)

    if not args.loja:
        p.error("esta ação precisa de --loja")
    nome = _nome_da_loja(args.loja)

    if args.candidatos:
        return _candidatos(nome)

    if args.descobrir:
        return _descobrir(nome)

    if args.rever:
        return _rever(args, nome)

    if args.tecnica:
        destino = Path(args.para) if args.para else ENTREGAS / nome / "configuracao-tecnica.md"
        _gravar(destino, formulario.tecnica(nome))
        print(f"Configuração técnica em {destino}")
        print("Identificadores, não segredos: chaves, client secrets e tokens não")
        print("passam por aqui nem pela ficha. Vão à mão para o .env, na máquina.")
        return 0

    if args.formulario:
        destino = Path(args.para) if args.para else ENTREGAS / nome / "ficha-1a-volta.md"
        _gravar(destino, formulario.primeira_volta(nome))
        n = tabela.contagem()
        print(f"Formulário da 1.ª volta em {destino}")
        print(f"{n['ficha']} perguntas; as {n['complemento']} da 2.ª volta ficam para")
        print("depois do dry-run, quando o lojista já tiver visto rascunhos.")
        return 0

    f = ficheiro.carregar(nome)

    if args.transcrever:
        return _transcrever(args, f)

    if args.confirmar:
        return _confirmar(args, f)

    if args.validar:
        texto, codigo = _relatorio(f, args.tudo)
        print(texto)
        _registar_metricas(f)
        return codigo

    if args.seguimento:
        chaves = validacao.por_resolver(f, complemento=args.com_complemento)
        if not chaves:
            print(f"Nada por resolver em {nome}. Não há segunda volta a enviar.")
            return 0
        respostas: dict[str, str] = {}
        notas: dict[str, str] = {}
        resultados = validacao.avaliar(f)
        for chave in chaves:
            if resultados[chave].estado == "invalido" and f.bruto(chave) is not None:
                respostas[chave] = str(f.bruto(chave))
                notas[chave] = resultados[chave].mensagem
        for conflito in validacao.contradicoes(f):
            pergunta = conflito.pergunta[0].upper() + conflito.pergunta[1:]
            for chave in conflito.campos:
                notas[chave] = f"{conflito.descricao}. {pergunta}"
        destino = Path(args.para) if args.para else ENTREGAS / nome / "ficha-2a-volta.md"
        _gravar(destino, formulario.seguimento(chaves, nome, respostas, notas))
        print(f"Segunda volta em {destino}")
        if args.com_complemento:
            print(f"{len(chaves)} perguntas: o que bloqueia mais o complemento.")
        else:
            opcionais = len(validacao.por_resolver(f, complemento=True)) - len(chaves)
            print(f"{len(chaves)} perguntas — só o que bloqueia a loja.")
            if opcionais:
                print(f"Ficam de fora {opcionais} opcionais, que sem resposta fazem o")
                print("assistente escalar e não errar. Para as juntar: --com-complemento")
        return 0

    if args.adotar:
        if gerador.adotar(f, args.adotar):
            ficheiro.gravar(f, origem="adotar")
            print(f"{args.adotar} passa a ser escrito à mão. O gerador não lhe toca mais.")
            return 0
        print(f"{args.adotar} não estava a ser gerado. Nada mudou.")
        return 1

    if args.gerar or args.preview:
        producao = not args.preview
        destino = (Path("lojas") / nome if producao
                   else ENTREGAS / nome / "preview")
        pendentes: list[str] = []
        if producao:
            estagio, motivos = validacao.prontidao(f)
            if estagio != "pronto_dry_run":
                print()
                print(f"Não gero para lojas/{nome}: a ficha está em {estagio.upper()}.")
                for motivo in motivos:
                    print(f"  falta: {motivo}")
                print()
                print("A pré-visualização não tem esse limite, porque não sai de entregas/:")
                print(f"  python criar_loja.py --preview --loja {nome}")
                return 1
            pendentes = validacao.indicados_nos_artefactos(f)
            if pendentes and args.escrever:
                # A geração final lê só o confirmado: estes valores seriam
                # omitidos dos artefactos sem aviso. A fronteira é esta —
                # a escrita recusa-se; a pré-visualização continua aberta.
                print()
                print(f"Escrita final recusada em lojas/{nome}: {len(pendentes)} respostas")
                print("que alimentam os artefactos estão preenchidas mas ainda só")
                print("indicadas, e a produção lê só o confirmado — ficariam fora do")
                print("loja.toml, da knowledge, da voz ou da app da Shopify, sem aviso:")
                for chave in pendentes[:8]:
                    print(f"  {chave}")
                if len(pendentes) > 8:
                    print(f"  … e mais {len(pendentes) - 8}")
                print()
                print("Confirme-as, ou marque como não aplicáveis as que não o são:")
                print(f"  python criar_loja.py --confirmar --loja {nome} --por <quem> --todos")
                print(f"  python criar_loja.py --transcrever --loja {nome} --nao-aplicavel CAMPO…")
                print("Para as rever no sítio onde apareceriam, sem escrever em lojas/:")
                print(f"  python criar_loja.py --preview --loja {nome}")
                return 1
        try:
            ficheiros = gerador.plano(f, destino, producao)
            gerador.verificar(ficheiros, destino, f, producao)
        except guardas.GuardaFalhou as erro:
            print()
            print(f"ABORTADO, nada foi escrito: {erro}")
            return 1

        editados = [x for x in ficheiros if x.estado == "editado"]
        print()
        print(f"{'PRÉ-VISUALIZAÇÃO' if not producao else 'GERAÇÃO'} para {destino}")
        print()
        for x in ficheiros:
            print(f"  {x.estado:<11} {x.relativo}")
        if pendentes:
            print()
            print(f"Nota: {len(pendentes)} campos só indicados alimentam estes artefactos")
            print("e ficariam de fora da escrita final — que é recusada enquanto não")
            print("forem confirmados:")
            for chave in pendentes[:8]:
                print(f"  {chave}")
            if len(pendentes) > 8:
                print(f"  … e mais {len(pendentes) - 8}")
        if editados:
            print()
            print("Um ficheiro editado à mão não é reescrito. Ou devolve a alteração à")
            print("ficha, ou entrega-o de vez aos humanos:")
            for x in editados:
                print(f"  python criar_loja.py --adotar {x.relativo} --loja {nome}")
        if not args.escrever:
            print()
            print("Nada foi escrito. Para escrever mesmo, acrescente --escrever.")
            return 0

        tocados = gerador.escrever(ficheiros, destino, f)
        if producao:
            ficheiro.gravar(f, origem="gerar")
        print()
        if tocados:
            print(f"{len(tocados)} ficheiros escritos.")
        else:
            print("Nada mudou: nenhum ficheiro foi tocado, e a cache do prompt")
            print("continua quente.")
        return 0

    if args.env:
        print()
        print(_fragmento_env(f))
        return 0

    if args.custo:
        print()
        print(_custo(f, nome))
        return 0

    # --ficha-publica
    destino = Path(args.para) if args.para else Path("lojas") / nome / "ficha-publica.json"
    _gravar(destino, ficheiro.publica(f))
    print(f"Ficha pública em {destino}")
    print("Leva os factos que a loja já publica no site — políticas, prazos, horário,")
    print("telefone de apoio. Não leva nomes de pessoas, emails internos, moradas,")
    print("credenciais nem casos de clientes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
