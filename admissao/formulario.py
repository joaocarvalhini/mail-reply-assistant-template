"""Os Markdown que o cliente lê, todos projetados da mesma tabela.

Um emissor, três chamadas: qualificação, primeira volta, seguimento. A razão de
ser um só é a segunda volta: quando o cliente lê "eu já respondi a isso", a
pergunta tem de estar escrita **exatamente** com as mesmas palavras da primeira
vez -- e a única forma de garantir isso é as duas virem do mesmo sítio.

Não escreve ficheiros nem lê o disco: devolve texto. Quem grava é o
`criar_loja.py`.
"""

from __future__ import annotations

import json

from admissao.campos import CAMPOS, Campo, Condicao, POR_CHAVE, contagem, da_fase

# O que a ficha guarda e o que o cliente lê são coisas diferentes. A ficha
# guarda "sim"/"nao" -- sem acentos, comparáveis, estáveis; o formulário
# mostra "Sim"/"Não". Um valor interno à vista num documento que vai para o
# cliente parece um erro de quem o escreveu, e é.
_ROTULOS = {"sim": "Sim", "nao": "Não"}


def rotulo(valor: str) -> str:
    return _ROTULOS.get(valor, valor)

# As três saídas que o cliente tem sempre, e que nenhuma pergunta pode tirar.
# Sem elas, uma pergunta a que ele não sabe responder trava o formulário
# inteiro -- e um formulário travado volta uma semana depois, vazio.
_SAIDAS = (
    "**não sei** — respondemos a isso na segunda volta;",
    "**não se aplica** — a pergunta desaparece e não volta;",
    "**está nesta página** — indique o endereço e nós lemos, e depois só lhe "
    "pedimos que confirme.",
)

_INTRO_FICHA = """Este formulário dá-nos o que o assistente precisa de saber para começar a
escrever rascunhos de resposta aos seus clientes. **Ele nunca envia nada**: deixa
o rascunho na pasta de rascunhos, para uma pessoa da sua equipa ler, corrigir e
enviar.

Responda com o que **é verdade hoje**. Se uma regra tem exceções, escreva-as —
o assistente não as adivinha, e uma regra escrita pela metade é pior do que uma
regra em falta: em falta ele pergunta a uma pessoa, pela metade ele responde
com meia verdade.

Em qualquer pergunta pode responder:

{saidas}

Não é preciso responder a tudo de uma vez, e não é preciso responder a tudo.
O que ficar por fechar vem numa segunda volta curta, só com o que falta."""

_INTRO_QUALIFICACAO = """{n} perguntas rápidas, antes de falarmos de prazo e de preço. Servem para
sabermos se o assistente encaixa no vosso caso e o que é preciso do vosso lado —
há situações em que o trabalho é de dias e outras em que depende de aprovações
de terceiros, e é melhor saber isso agora do que a meio.

Não precisa de preparar nada para responder."""

_INTRO_SEGUIMENTO = """Segunda volta. Só o que ficou por fechar da primeira — não é preciso rever
nada do que já respondeu.

Onde a pergunta aparece com a sua resposta ao lado, é porque precisamos só de
uma confirmação ou de uma correção."""


def _marcas(campo: Campo) -> str:
    partes = []
    if campo.obrigatorio:
        partes.append("obrigatória")
    if campo.critico:
        partes.append("entra numa resposta a clientes")
    return "  ·  ".join(partes)


def _linhas_de_apoio(campo: Campo) -> list[str]:
    """Condição, escolhas, exemplo e ajuda -- por esta ordem, sempre."""
    linhas: list[str] = []
    if campo.condicao is not None:
        linhas.append(f"*{campo.condicao.texto()}*")
    if campo.escolhas:
        linhas.append("Escolha uma: " + " · ".join(rotulo(e) for e in campo.escolhas))
    if campo.tipo == "lista" and not campo.escolhas:
        linhas.append("Pode indicar várias, separadas por ponto e vírgula.")
    if campo.exemplo:
        linhas.append(f"Exemplo: {campo.exemplo}")
    if campo.ajuda:
        linhas.append(f"> {campo.ajuda}")
    return linhas


def _pergunta(campo: Campo, numero: int, resposta: str = "", nota: str = "") -> list[str]:
    fora = [f"**{numero}. {campo.pergunta}**"]
    marcas = _marcas(campo)
    if marcas:
        fora[0] += f"  ·  {marcas}"
    fora.extend(_linhas_de_apoio(campo))
    if nota:
        fora.append(f"**{nota}**")
    if resposta:
        fora.append(f"Respondeu: «{rotulo(resposta)}». Confirma, ou corrige?")
    fora.append("")
    fora.append("Resposta:")
    fora.append("")
    return fora


def _grelha(campos: list[Campo], titulo: str) -> list[str]:
    """Um bloco de campos como tabela, e não como perguntas seguidas.

    Nove situações com encomendas escritas como dezoito perguntas seguidas não
    são respondidas até ao fim. Em tabela, são uma coisa só, e vê-se de relance
    o que falta.
    """
    fora = [f"### {titulo}", ""]
    primeiro = campos[0]
    if primeiro.condicao is not None:
        fora.extend([f"*{primeiro.condicao.texto()}*", ""])
    if primeiro.ajuda:
        fora.extend([f"> {primeiro.ajuda}", ""])
    fora.append("| Situação | Resposta |")
    fora.append("|---|---|")
    for campo in campos:
        opcoes = ""
        if campo.escolhas:
            opcoes = " *(" + " / ".join(rotulo(e) for e in campo.escolhas) + ")*"
        fora.append(f"| {campo.pergunta}{opcoes} | |")
    fora.append("")
    return fora


def _por_seccao(campos: list[Campo]) -> list[tuple[str, list[Campo]]]:
    ordenadas: list[tuple[str, list[Campo]]] = []
    for campo in campos:
        if not ordenadas or ordenadas[-1][0] != campo.seccao:
            ordenadas.append((campo.seccao, []))
        ordenadas[-1][1].append(campo)
    return ordenadas


def render_formulario(
    campos: list[Campo],
    titulo: str,
    intro: str,
    respostas: dict[str, str] | None = None,
    notas: dict[str, str] | None = None,
) -> str:
    """O Markdown de um formulário. Os três formulários passam por aqui."""
    respostas = respostas or {}
    notas = notas or {}
    linhas = [f"# {titulo}", "", intro, "", "---", ""]
    numero = 0
    for seccao, do_grupo in _por_seccao(campos):
        linhas.extend([f"## {seccao}", ""])
        # Os membros de um bloco não são necessariamente seguidos na tabela --
        # os portes por motivo têm o das trocas mais abaixo, depois da porta
        # que pergunta se a loja aceita trocas. A grelha sai inteira no sítio
        # do primeiro membro, e os outros são saltados onde quer que estejam.
        feitos: set[str] = set()
        for campo in do_grupo:
            if campo.chave in feitos:
                continue
            if campo.bloco:
                bloco = [c for c in do_grupo if c.bloco == campo.bloco]
                linhas.extend(_grelha(bloco, campo.bloco))
                feitos.update(c.chave for c in bloco)
                numero += len(bloco)
                continue
            numero += 1
            linhas.extend(_pergunta(
                campo, numero,
                resposta=respostas.get(campo.chave, ""),
                nota=notas.get(campo.chave, ""),
            ))
    return "\n".join(linhas).rstrip() + "\n"


def qualificacao() -> str:
    campos = [c for c in da_fase("qualificacao") if c.apresentado]
    # Duas contagens, e as duas verdadeiras: quem usa Microsoft 365 -- o
    # caminho suportado -- salta as quatro perguntas de Gmail, e responde a
    # dez das catorze que estão na página. Uma faixa diz isso sem mentir a
    # nenhum dos dois; um número só mentia sempre a um deles.
    minimo = len([c for c in campos if not c.condicao])
    quantas = (f"{minimo} a {len(campos)}" if minimo != len(campos)
               else str(len(campos)))
    return render_formulario(
        campos,
        f"Antes de avançarmos — {quantas} perguntas",
        _INTRO_QUALIFICACAO.format(n=quantas),
    )


def primeira_volta(nome_loja: str = "") -> str:
    campos = [c for c in da_fase("ficha") if c.apresentado]
    titulo = f"Ficha da loja — {nome_loja}" if nome_loja else "Ficha da loja"
    return render_formulario(
        campos, titulo, _INTRO_FICHA.format(saidas="\n".join(f"- {s}" for s in _SAIDAS))
    )


_INTRO_TECNICA = """A parte técnica da instalação: onde está o correio, onde está a loja online, e
que canais usamos para avisar de falhas. É a conversa com quem administra os
sistemas, e não com quem responde aos clientes — por isso está separada das
perguntas sobre políticas.

**Nada aqui é secreto.** Pedimos identificadores — o tenant, o client id, o
domínio da loja — que não abrem porta nenhuma sozinhos. As chaves e os client
secrets nunca passam por um formulário, por um ficheiro guardado, nem por nós:
são colados diretamente no `.env` da máquina onde o assistente corre, por quem
faz a instalação."""


def tecnica(nome_loja: str = "") -> str:
    """A configuração técnica, o terceiro momento.

    Separada da ficha de propósito: são perguntas para outra pessoa, noutro
    momento, e juntá-las era pedir credenciais a quem ainda nem decidiu comprar
    e políticas a quem só quer instalar.
    """
    campos = [c for c in da_fase("tecnica") if c.apresentado]
    titulo = f"Configuração técnica — {nome_loja}" if nome_loja else "Configuração técnica"
    return render_formulario(campos, titulo, _INTRO_TECNICA)


def seguimento(
    chaves: list[str],
    nome_loja: str = "",
    respostas: dict[str, str] | None = None,
    notas: dict[str, str] | None = None,
) -> str:
    """A segunda volta: só o que ficou por resolver, na redação da primeira.

    Inclui também os campos de complemento, que nunca foram perguntados —
    ficaram deliberadamente de fora da primeira volta para ela caber numa
    sessão.
    """
    pedidos = [POR_CHAVE[k] for k in chaves if k in POR_CHAVE]
    ordem = {c.chave: i for i, c in enumerate(CAMPOS)}
    pedidos.sort(key=lambda c: ordem[c.chave])
    titulo = f"Ficha da loja, segunda volta — {nome_loja}" if nome_loja else "Ficha da loja, segunda volta"
    return render_formulario(pedidos, titulo, _INTRO_SEGUIMENTO, respostas, notas)


def mapa() -> str:
    """A folha de construção do mesmo formulário noutra ferramenta.

    Uma linha por campo. Quem montar isto no Tally não tem de inventar o modelo
    de dados outra vez, e não pode divergir do validador -- os dois são
    impressões da mesma tabela.
    """
    n = contagem()
    linhas = [
        "# Mapa de campos",
        "",
        "Uma linha por campo da admissão, para montar o formulário noutra ferramenta.",
        "Gerado da tabela em `admissao/campos.py`: se algo aqui estiver errado, é lá",
        "que se corrige, e este ficheiro volta a sair certo.",
        "",
        f"**{n['campos']} campos** — {n['qualificacao']} de qualificação, "
        f"{n['ficha']} na primeira volta, {n['complemento']} na segunda, "
        f"{n['derivados']} derivado. {n['condicionais']} são condicionais e "
        f"{n['criticos']} entram em respostas a clientes.",
        "",
        "| Campo | Fase | Tipo | Pergunta | Obrigatório | Condição | Exemplo | Destino |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for campo in CAMPOS:
        condicao = campo.condicao.para_tally() if campo.condicao else ""
        pergunta = campo.pergunta or "*(derivado, não é perguntado)*"
        escolhas = " / ".join(campo.escolhas)
        tipo = f"{campo.tipo}: {escolhas}" if escolhas else campo.tipo
        linhas.append(
            f"| `{campo.chave}` | {campo.fase} | {tipo} | {pergunta} | "
            f"{'sim' if campo.obrigatorio else ''} | {condicao} | "
            f"{campo.exemplo} | {campo.destino} |"
        )
    linhas.append("")
    return "\n".join(linhas)


# O contrato que atravessa a fronteira de linguagem. Sobe quando a forma mudar
# de maneira que o outro lado deixe de conseguir ler o que já lia.
CONTRATO = 1


def _condicao_em_dados(condicao: Condicao | None) -> dict | None:
    """A condição como dados, com os três casos que a classe tem."""
    if condicao is None:
        return None
    igual = condicao.igual
    return {
        "campo": condicao.campo,
        "igual": list(igual) if isinstance(igual, tuple) else igual,
        "diferente": condicao.diferente,
    }


def contrato_qualificacao() -> dict:
    """A qualificação como dados, para quem não corre Python.

    A quarta impressão da mesma tabela -- depois do formulário, do seguimento
    e do mapa -- e a única que atravessa uma fronteira de linguagem. É por isso
    que leva um número de versão: o consumidor do outro lado tem de poder
    falhar alto quando a forma mudar, em vez de interpretar mal em silêncio.

    **Só a fase de qualificação, e nunca a ficha.** A ficha é pós-venda, tem
    contactos e material operacional, e não tem nada que fazer numa página
    pública. É a mesma fronteira que o `test_a_qualificacao_nao_traz_perguntas
    _da_ficha` já defende do lado do Markdown.

    Não leva data de geração, de propósito: um carimbo temporal fazia o
    ficheiro mudar a cada regeneração, e o teste de deriva deixava de saber
    distinguir "o campos.py mudou" de "alguém correu o comando outra vez".

    Também não leva `critico`, `sensivel`, `publico`, `destino` nem `bloco`:
    são decisões internas da admissão, e cada campo exportado passa a ser
    contrato que alguém do outro lado pode começar a usar.
    """
    campos = [
        {
            "chave": campo.chave,
            "seccao": campo.seccao,
            "tipo": campo.tipo,
            "pergunta": campo.pergunta,
            "obrigatorio": campo.obrigatorio,
            "escolhas": list(campo.escolhas),
            "exemplo": campo.exemplo,
            "ajuda": campo.ajuda,
            "condicao": _condicao_em_dados(campo.condicao),
        }
        for campo in da_fase("qualificacao") if campo.apresentado
    ]
    return {
        "contrato": CONTRATO,
        "gerado_de": "admissao/campos.py",
        "campos": campos,
    }


def contrato_qualificacao_json() -> str:
    """O contrato na forma exata em que é gravado.

    A serialização vive aqui, e não no `criar_loja.py`, para o teste de deriva
    poder comparar exatamente os bytes que a ferramenta escreve.
    """
    texto = json.dumps(contrato_qualificacao(), ensure_ascii=False, indent=2)
    return texto + "\n"


def resumo_da_contagem(valores: dict[str, object] | None = None) -> str:
    """Os números que a documentação cita, para não serem escritos à mão."""
    n = contagem()
    linhas = [
        f"{'campos':>16}  {n['campos']}",
        f"{'perguntas':>16}  {n['perguntas']}",
        f"{'derivados':>16}  {n['derivados']}",
        "",
        f"{'qualificação':>16}  {n['qualificacao']}",
        f"{'1.ª volta':>16}  {n['ficha']}",
        f"{'2.ª volta':>16}  {n['complemento']}",
        "",
        f"{'condicionais':>16}  {n['condicionais']}",
        f"{'obrigatórios':>16}  {n['obrigatorios']}",
        f"{'críticos':>16}  {n['criticos']}",
        f"{'sensíveis':>16}  {n['sensiveis']}",
        f"{'públicos':>16}  {n['publicos']}",
    ]
    if valores is not None:
        vistos = contagem(valores, fase="ficha")["apresentados"]
        segunda = contagem(valores, fase="complemento")["apresentados"]
        linhas.extend([
            "",
            f"{'loja-tipo, 1.ª':>16}  {vistos}",
            f"{'loja-tipo, 2.ª':>16}  {segunda}",
        ])
    return "\n".join(linhas)
