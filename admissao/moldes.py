"""A prosa controlada: todas as frases que o sistema é capaz de escrever.

Um molde é uma sequência de linhas com marcadores `@@campo@@`. Uma linha só é
emitida se **todos** os seus marcadores resolverem para campos utilizáveis e a
condição dela estiver satisfeita. Um campo por responder não produz linha
nenhuma -- é a forma mecânica de "desconhecido continua desconhecido".

`@@…@@` e não `{…}`: uma sintaxe que não colide com o `str.format` faz com que
o molde seja seguro de ler, de procurar e de editar, e não possa virar
placeholder por acidente.

Toda a frase que este sistema pode escrever numa base de conhecimento está
neste ficheiro. É essa a diferença entre "prosa gerada" e "prosa controlada":
não há como uma frase aparecer numa resposta a um cliente sem passar por aqui.

Sobre a proveniência
--------------------
Não vai linha a linha para dentro do `.md`. Vai no cabeçalho do ficheiro, e o
detalhe por campo -- quem confirmou, quando, com que referência -- fica na ficha
e no `historico.jsonl`. Escrever a marca em cada linha gerada custava tokens em
todos os prompts em cache, para sempre, e diria sempre a mesma coisa: veio da
ficha. As marcas por regra continuam a fazer sentido onde sempre fizeram: nas
regras escritas à mão, que vêm de casos concretos.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from admissao.campos import Condicao, POR_CHAVE
from admissao.ficha import Ficha

_MARCADOR = re.compile(r"@@([a-z_]+\.[a-z_]+)@@")

_MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
          "agosto", "setembro", "outubro", "novembro", "dezembro")


@dataclass(frozen=True)
class Linha:
    """Uma frase, emitida só se os marcadores dela resolverem todos."""

    texto: str
    quando: Condicao | None = None
    grupo: str = ""


@dataclass(frozen=True)
class Lista:
    """Um campo de lista, emitido como uma frase com os itens enumerados."""

    chave: str
    prefixo: str
    junta: str = ", "
    aspas: bool = False
    quando: Condicao | None = None
    grupo: str = ""


@dataclass(frozen=True)
class Livre:
    """Texto livre do cliente, emitido como linha completa e verbatim.

    Nunca a meio de uma frase: português tem concordância, e a primeira
    resposta com um complemento longo produzia uma frase partida.
    """

    chave: str
    prefixo: str = ""
    quando: Condicao | None = None
    grupo: str = ""


@dataclass(frozen=True)
class Seccao:
    titulo: str
    linhas: tuple = field(default_factory=tuple)
    quando: Condicao | None = None


def _formatar(chave: str, valor: object) -> str:
    """O valor tal como é, sem unidades.

    A unidade pertence ao molde e não ao valor: o mesmo campo vai para prosa,
    onde se escreve "acima de 50 EUR", e para o `loja.toml`, onde "50 EUR" não
    é sequer TOML válido.
    """
    if isinstance(valor, (list, tuple)):
        return ", ".join(str(v) for v in valor)
    return str(valor)


# Contrações obrigatórias em português. Um valor de escolha é escrito na forma
# que o cliente lê no formulário ("o cliente", "a loja"), e essa forma colada a
# uma preposição dá "por o cliente". A contração é mecânica e sem exceções nas
# sequências abaixo, por isso pode ser feita aqui em vez de obrigar cada molde
# a evitar preposições -- que era o que tornava as frases contorcidas.
_CONTRACOES = (
    ("por o ", "pelo "), ("por a ", "pela "),
    ("por os ", "pelos "), ("por as ", "pelas "),
    ("de o ", "do "), ("de a ", "da "),
    ("de os ", "dos "), ("de as ", "das "),
    ("em o ", "no "), ("em a ", "na "),
    ("em os ", "nos "), ("em as ", "nas "),
)


def _contrair(texto: str) -> str:
    for antes, depois in _CONTRACOES:
        texto = texto.replace(antes, depois)
    return texto


def _pontuar(texto: str) -> str:
    """Uma linha da base é uma afirmação, e uma afirmação acaba em ponto."""
    limpo = texto.rstrip()
    return limpo if limpo.endswith((".", "!", "?", ":", "»")) else limpo + "."


def _resolver(texto: str, f: Ficha) -> str | None:
    """Substitui os marcadores. Devolve None se algum campo não estiver utilizável."""
    em_falta = False

    def troca(m: re.Match[str]) -> str:
        nonlocal em_falta
        valor = f.valor(m.group(1))
        if valor is None:
            em_falta = True
            return ""
        return _formatar(m.group(1), valor)

    saida = _MARCADOR.sub(troca, texto)
    return None if em_falta else saida


def _emitir(item: object, f: Ficha, valores: dict[str, object]) -> str | None:
    quando = getattr(item, "quando", None)
    if quando is not None and not quando.ativa(valores):
        return None

    if isinstance(item, Linha):
        texto = _resolver(item.texto, f)
        return None if texto is None else _contrair(texto)

    if isinstance(item, Lista):
        valor = f.valor(item.chave)
        if valor is None:
            return None
        itens = valor if isinstance(valor, (list, tuple)) else [valor]
        texto = item.junta.join(f'"{i}"' if item.aspas else str(i) for i in itens)
        return item.prefixo + texto

    if isinstance(item, Livre):
        # Sem contração e sem tocar no texto: é a resposta do cliente, verbatim.
        valor = f.valor(item.chave)
        if valor is None:
            return None
        return item.prefixo + str(valor).strip()

    raise TypeError(f"molde desconhecido: {type(item)}")


def render(seccoes: tuple[Seccao, ...], f: Ficha) -> list[tuple[str, list[str]]]:
    """As secções com conteúdo, cada uma com as linhas que sobreviveram."""
    valores = f.utilizaveis()
    fora: list[tuple[str, list[str]]] = []
    for seccao in seccoes:
        if seccao.quando is not None and not seccao.quando.ativa(valores):
            continue
        emitidos: list[str] = []
        grupos_usados: set[str] = set()
        for item in seccao.linhas:
            grupo = getattr(item, "grupo", "")
            if grupo and grupo in grupos_usados:
                continue
            linha = _emitir(item, f, valores)
            if linha is None:
                continue
            if grupo:
                grupos_usados.add(grupo)
            emitidos.append(linha)
        if emitidos:
            fora.append((seccao.titulo, emitidos))
    return fora


def _data_por_extenso(quando: date | None = None) -> str:
    hoje = quando or date.today()
    return f"{hoje.day} de {_MESES[hoje.month - 1]} de {hoje.year}"


# ─────────────────────────────────────────────────────────────────────────────
# A base de conhecimento
# ─────────────────────────────────────────────────────────────────────────────

_ACEITA_DEVOLUCOES = Condicao("dev.aceita", igual="sim")
_ACEITA_TROCAS = Condicao("dev.trocas", igual="sim")

CONHECIMENTO: tuple[Seccao, ...] = (
    Seccao("A loja", (
        Livre("neg.o_que_vende"),
        Linha("O horário de atendimento é @@cont.horario@@."),
        Linha("O telefone de apoio é @@cont.telefone@@."),
        Linha("A loja responde aos emails @@cont.prazo_resposta@@."),
        Livre("cont.morada", prefixo="Morada da loja física: "),
    )),

    Seccao("Entregas", (
        Linha("Para Portugal continental, o prazo de entrega é de "
              "@@envio.prazo_continente@@, contados @@envio.conta_de@@ e em "
              "@@envio.dias_uteis@@."),
        Linha("Para a Madeira e os Açores, o prazo é de @@envio.prazo_ilhas@@ — "
              "não é o mesmo prazo do continente.",
              quando=Condicao("envio.ilhas", igual="sim")),
        Lista("envio.paises", prefixo="A loja envia também para: ",
              quando=Condicao("envio.internacional", igual="sim")),
        Linha("Para esses países, o prazo de entrega é de @@envio.prazo_internacional@@.",
              quando=Condicao("envio.internacional", igual="sim")),
        Linha("Os portes custam @@envio.custo_portes@@."),
        Linha("Os portes são gratuitos acima de @@envio.portes_gratis_acima@@ EUR."),
        Lista("envio.transportadoras", prefixo="Transportadoras utilizadas: "),
        Linha("A transportadora é escolhida por @@envio.quem_escolhe_transportadora@@."),
        Linha("O código de seguimento é enviado por @@envio.seguimento_por@@."),
        Livre("envio.hora_de_corte", prefixo="Hora de corte: "),
        Livre("envio.fim_de_semana", prefixo="Ao fim de semana: "),
        Linha("Os prazos de entrega não são alargados em época de saldos nem no Natal.",
              quando=Condicao("envio.prazo_muda_em_pico", igual="nao")),
        Linha("Em época de saldos ou de pico de vendas os prazos podem ser maiores.",
              quando=Condicao("envio.prazo_muda_em_pico", igual="sim")),
        Livre("envio.produtos_com_producao"),
        Livre("envio.falha_entrega", prefixo="Se a entrega falhar à primeira: "),
        Livre("envio.atrasada_a_partir_de",
              prefixo="Considera-se uma encomenda atrasada a partir de "),
        Livre("envio.perdida_a_partir_de",
              prefixo="Considera-se uma encomenda perdida a partir de "),
        Livre("envio.morada_errada", prefixo="Morada errada: "),
        Livre("envio.alterar_morada_ate", prefixo="A morada pode ser alterada "),
    )),

    Seccao("Devoluções e trocas", (
        Linha("O prazo de @@dev.prazo_dias@@ dias, a contar @@dev.conta_de@@, é o "
              "prazo para devolver um artigo."),
        Livre("dev.estado_artigo", prefixo="Estado exigido: "),
        Livre("dev.embalagem"),
        # Os portes saem sempre com as duas situações nomeadas na mesma frase.
        # Em bullets separados, cada uma lida fora de contexto contradiz a
        # outra -- foi a lição do primeiro cliente, e é por isso que não há
        # aqui uma linha só para o caso comum.
        Linha("Quando o cliente muda de ideias, os portes de devolução são pagos "
              "por @@dev.portes_desistencia@@; quando a devolução é por erro da "
              "loja, são pagos por @@dev.portes_erro_loja@@.", grupo="portes"),
        Linha("Quando o artigo chega danificado, os portes de devolução são pagos "
              "por @@dev.portes_danificado@@; quando chega o artigo errado, são "
              "pagos por @@dev.portes_artigo_errado@@.", grupo="portes-defeito"),
        Lista("dev.excluidos", prefixo="Não podem ser devolvidos: "),
        Linha("Para iniciar uma devolução, o passo padrão é o @@dev.como_iniciar@@."),
        Linha("O formulário de devolução está em @@dev.url_formulario@@."),
        Linha("A morada de devolução só se dá quando o cliente a pede diretamente.",
              quando=Condicao("dev.morada_so_a_pedido", igual="sim")),
        Livre("dev.morada", prefixo="Morada de devolução: "),
        Livre("dev.ordem_solucao", prefixo="Ordem de solução: "),
        Linha("Antes de devolver o dinheiro, a loja propõe primeiro crédito de loja.",
              quando=Condicao("dev.credito_antes_reembolso", igual="sim")),
        Livre("dev.categorias_regra_propria"),
        Livre("dev.troca_valor_diferente", prefixo="Troca com valor diferente: ",
              quando=_ACEITA_TROCAS),
        Linha("Numa troca, os portes são pagos por @@dev.portes_troca@@.",
              quando=_ACEITA_TROCAS),
        Linha("A loja não aceita trocas.",
              quando=Condicao("dev.trocas", igual="nao")),
    ), quando=_ACEITA_DEVOLUCOES),

    Seccao("Reembolsos", (
        Linha("O reembolso é processado até @@reemb.prazo_dias_uteis@@ dias úteis "
              "após a receção do artigo devolvido, @@reemb.meio@@."),
        Linha("Os portes pagos na compra @@reemb.portes_originais@@."),
        Livre("reemb.comprovativo"),
    ), quando=_ACEITA_DEVOLUCOES),

    Seccao("Problemas com encomendas", (
        Livre("enc.atrasada_accao", prefixo="Encomenda atrasada: "),
        Livre("enc.perdida_accao", prefixo="Encomenda perdida: "),
        Livre("enc.entregue_nao_recebida_accao",
              prefixo="Marcada como entregue mas o cliente não a recebeu: "),
        Livre("enc.artigo_errado_accao", prefixo="Artigo errado: "),
        Livre("enc.artigo_danificado_accao", prefixo="Artigo danificado: "),
        Livre("enc.artigo_em_falta_accao", prefixo="Artigo em falta: "),
        Livre("enc.duplicada_accao", prefixo="Encomenda duplicada: "),
        Livre("enc.cancelamento_accao", prefixo="Pedido de cancelamento: "),
        Livre("enc.alteracao_accao", prefixo="Alteração depois da compra: "),
    )),

    Seccao("Pagamentos", (
        Lista("pag.metodos", prefixo="Métodos de pagamento aceites: "),
        Linha("O pagamento é cobrado @@pag.quando_cobrado@@."),
        Livre("pag.fatura_nif"),
        Livre("pag.fatura_empresa"),
        Livre("pag.recusado", prefixo="Pagamento recusado: "),
        Livre("pag.cobranca_duplicada", prefixo="Cobrança duplicada: "),
        Livre("pag.pendente", prefixo="Pagamento pendente: "),
        Livre("pag.alterar_dados_faturacao"),
        Livre("pag.metodos_regra_propria"),
    )),

    Seccao("Garantia", (
        Linha("Os artigos têm @@gar.duracao_meses@@ meses de garantia."),
        Livre("gar.cobre", prefixo="A garantia cobre: "),
        Livre("gar.nao_cobre", prefixo="A garantia não cobre: "),
        Livre("gar.como_acionar", prefixo="Para acionar a garantia: "),
        Livre("gar.provas", prefixo="Prova exigida: "),
        Linha("Num caso de garantia, os portes de envio são pagos por @@gar.portes@@."),
        Linha("Confirmado o defeito, a loja @@gar.solucao@@."),
        Livre("gar.categorias_diferentes"),
        Livre("gar.quando_escala"),
    )),

    Seccao("Descontos e campanhas", (
        Livre("desc.cupao_invalido", prefixo="Código inválido ou expirado: "),
        Linha("Os códigos de desconto não são acumuláveis entre si.",
              quando=Condicao("desc.acumulaveis", igual="nao")),
        Linha("Os códigos de desconto podem ser acumulados entre si.",
              quando=Condicao("desc.acumulaveis", igual="sim")),
        Linha("Um código não pode ser aplicado depois de a compra estar feita.",
              quando=Condicao("desc.aplicar_apos_compra", igual="nao")),
        Livre("desc.desconto_manual_quem"),
        Linha("A loja não oferece compensações comerciais.",
              quando=Condicao("desc.compensacoes", igual="nao")),
        Livre("desc.compensacao_forma", prefixo="Compensação: ",
              quando=Condicao("desc.compensacoes", igual="sim")),
        Livre("desc.nunca_compensar", prefixo="Nunca se oferece compensação: ",
              quando=Condicao("desc.compensacoes", igual="sim")),
    ), quando=Condicao("desc.tem_codigos", igual="sim")),

    Seccao("Quando é preciso uma pessoa", (
        Lista("esc.temas_sempre_humano",
              prefixo="Estas situações passam sempre por uma pessoa da loja: "),
        Livre("proib.regras_livres"),
    )),
)


def base_de_conhecimento(f: Ficha, quando: date | None = None) -> str:
    """O `knowledge/politicas.md` desta loja.

    Um ficheiro só, no topo da pasta e em `.md`: o carregador do prompt aceita
    subpastas e `.txt`, mas o `deploy/enviar.sh` e o teste do prazo não os
    veem. O que a admissão gera fica dentro da interseção dos três.
    """
    nome = f.valor("neg.nome_comercial") or f.loja
    linhas = [
        f"# Políticas da {nome}",
        "",
        "Fonte: ficha de admissão da loja.",
        f"Última verificação: {_data_por_extenso(quando)}.",
        "",
        "> Gerado a partir das respostas confirmadas pela loja. As regras que vierem",
        "> de casos reais escrevem-se por baixo, à mão, com a marca de quem as",
        "> confirmou e quando.",
        "",
    ]
    for titulo, itens in render(CONHECIMENTO, f):
        linhas.append(f"## {titulo}")
        linhas.append("")
        for item in itens:
            linhas.append(f"- {_pontuar(item)}")
        linhas.append("")
    return "\n".join(linhas).rstrip() + "\n"


# ─────────────────────────────────────────────────────────────────────────────
# A voz
# ─────────────────────────────────────────────────────────────────────────────

# O esqueleto é copiado da voz que já funciona em produção. As chavetas simples
# são as duas que o prompt substitui; as outras estão duplicadas de propósito e
# assim têm de ficar.
_VOZ_CABECALHO = """# Como a {empresa} escreve
Estas regras são a voz desta loja. Segue-as à letra: sair delas faz o email
deixar de parecer escrito por esta empresa.

Forma fixa do email:

    {{saudação}}, {{primeiro nome}},

    {{uma linha de agradecimento ou reconhecimento}}

    {{o assunto, em um a três parágrafos curtos}}

    {{o passo seguinte, concreto}}

    Com os melhores cumprimentos,
    {assinatura}

"""

# A saudação NUNCA é escrita aqui. Vive no loja.toml e entra em cada pedido
# pelo nucleo/modelo.py -- duas fontes para o mesmo valor era como uma loja
# acabava a dizer "Olá" no prompt e "Bom dia" na configuração.
VOZ: tuple = (
    Linha('- Abre com a saudação indicada em "Saudação a usar" no pedido, seguida do\n'
          "  primeiro nome do cliente quando o souberes. Nunca uses a saudação que o\n"
          "  cliente escreveu: usa a que te for indicada."),
    Linha('- A loja fala sempre no plural: "agradecemos", "lamentamos", "verificámos",\n'
          "  \"iremos\". Nunca escrevas na primeira pessoa do singular.",
          quando=Condicao("voz.plural", igual="sim"), grupo="pessoa"),
    Linha("- A loja fala na primeira pessoa do singular.",
          quando=Condicao("voz.plural", igual="nao"), grupo="pessoa"),
    Linha('- Trata o cliente por "você". Nunca por "tu".',
          quando=Condicao("voz.tratamento", igual="você"), grupo="tratamento"),
    Linha('- Trata o cliente por "tu".',
          quando=Condicao("voz.tratamento", igual="tu"), grupo="tratamento"),
    Linha('- Fecha sempre com "Com os melhores cumprimentos," e, na linha seguinte,\n'
          '  "{assinatura}" sozinho. Sem cargo, sem "Equipa de", sem nome de pessoa.'),
    Linha("- Sem negrito, sem asteriscos, sem sublinhados, sem cabeçalhos.",
          quando=Condicao("voz.markdown", igual="nao")),
    Linha("- Sem emojis.", quando=Condicao("voz.emojis", igual="nao")),
    Lista("voz.aberturas", prefixo="- Aberturas a usar: ", aspas=True),
    Lista("voz.fechos", prefixo="- Fechos a usar: ", aspas=True),
    Lista("voz.proibidas", prefixo="- Não uses, em circunstância nenhuma: ", aspas=True),
    Lista("proib.nunca_prometer", prefixo="- Nunca prometas: ", junta="; "),
    Lista("proib.nunca_mencionar", prefixo="- Nunca menciones: ", junta="; "),
)


def voz(f: Ficha) -> str:
    """O `prompt/voz.md` desta loja.

    Acaba em duas mudanças de linha porque o molde genérico cola um cabeçalho
    logo a seguir. Um byte a menos e as duas coisas ficam na mesma linha; um
    byte a mais reescreve o prefixo em cache.
    """
    valores = f.utilizaveis()
    linhas: list[str] = []
    grupos: set[str] = set()
    for item in VOZ:
        grupo = getattr(item, "grupo", "")
        if grupo and grupo in grupos:
            continue
        saida = _emitir(item, f, valores)
        if saida is None:
            continue
        if grupo:
            grupos.add(grupo)
        linhas.append(saida)
    eixos = _eixos(f)
    if eixos:
        linhas.append(eixos)
    return _VOZ_CABECALHO + "\n".join(linhas) + "\n\n"


def _eixos(f: Ficha) -> str:
    """Os três eixos de tom, traduzidos para uma instrução.

    Uma escala de 1 a 5 é fácil de responder e não diz nada a um modelo; o que
    o modelo lê é a frase. A tradução é fixa e está aqui, não no prompt.
    """
    formal = f.valor("voz.eixo_formalidade")
    empatia = f.valor("voz.eixo_empatia")
    detalhe = f.valor("voz.eixo_detalhe")
    if formal is None or empatia is None or detalhe is None:
        return ""
    escalas = {
        "formal": {1: "muito informal", 2: "informal", 3: "nem formal nem informal",
                   4: "formal", 5: "muito formal"},
        "empatia": {1: "direto ao assunto, sem rodeios", 2: "sóbrio",
                    3: "cordial", 4: "próximo", 5: "muito próximo do cliente"},
        "detalhe": {1: "muito curto", 2: "curto", 3: "equilibrado",
                    4: "detalhado", 5: "muito detalhado"},
    }
    return (
        f"- O tom é {escalas['formal'][int(formal)]}, "
        f"{escalas['empatia'][int(empatia)]}, e o email é "
        f"{escalas['detalhe'][int(detalhe)]}."
    )


# ─────────────────────────────────────────────────────────────────────────────
# O loja.toml
# ─────────────────────────────────────────────────────────────────────────────

_LOJA_TOML = '''# A loja: o que ela é e o que diz. Igual em todas as máquinas desta loja.
#
# Gerado a partir da ficha de admissão. Editar aqui à mão funciona, mas a
# próxima geração escreve por cima: o sítio certo é a ficha.
#
# O que muda de máquina para máquina -- chaves, caminhos, DRY_RUN -- vive no
# .env, e nunca aqui.

[loja]
# O nome por que esta loja é conhecida fora da máquina onde corre: nas saídas
# em JSON e na frota. Escrito uma vez, aqui, a partir do nome da pasta -- e
# depois nunca mais mexido, porque renomear a pasta não lhe deve mudar a
# identidade. Ver nucleo/config.py, Config.identificador.
id         = "@@LOJA@@"
nome       = "@@neg.nome_comercial@@"
assinatura = "@@voz.assinatura@@"
# Saudação fixa, e não escolhida pela hora do dia: o rascunho é escrito a uma
# hora e enviado a outra, por uma pessoa.
saudacao   = "@@voz.saudacao@@"

[correio]
# Os nomes que o lojista vê na lista de mensagens. São também o sinal de
# idempotência: um email já categorizado não volta a ser processado.
categoria_rascunho = "@@corr.categoria_rascunho@@"
categoria_humano   = "@@corr.categoria_humano@@"
# Salvaguarda deliberada: se esta linha aparecer num email enviado a um
# cliente, ficamos a saber no próprio dia que ninguém está a rever.
prefixo_rascunho   = "--- rascunho automático · rever e apagar esta linha ---"

[politica]
# ATENÇÃO: este número aparece em dois sítios que têm de concordar -- aqui e em
# prosa na base de conhecimento. Os dois saem do mesmo campo da ficha, e a
# geração verifica-o antes de escrever.
prazo_devolucao_dias = @@dev.prazo_dias@@
limiar_urgencia_eur  = @@esc.limiar_urgencia_eur@@
frequencia_urgente   = "@@esc.frequencia_urgente@@"
'''


def loja_toml(f: Ficha) -> str:
    """O `loja.toml` desta loja. Só se escreve com o conjunto bloqueante completo."""
    texto = _resolver(_LOJA_TOML, f)
    if texto is None:
        raise ValueError("o loja.toml precisa de todos os campos bloqueantes")
    # O id não é uma resposta da ficha -- não se pergunta a um lojista como se
    # chama a pasta dele. É derivado aqui, uma vez. O marcador é maiúsculo de
    # propósito: o _MARCADOR só casa `@@seccao.campo@@` em minúsculas, e assim
    # o _resolver() não o procura na ficha nem dá o molde por incompleto.
    return texto.replace("@@LOJA@@", f.loja)
