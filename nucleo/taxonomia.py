"""As listas fechadas: categorias de escalação, compromissos, etiquetas.

Camada 1: não importa nada do projeto. São nomes portugueses que o lojista
lê na sua caixa, e são iguais em qualquer loja -- o que varia por loja são
os nomes das duas categorias do Outlook, que vivem na configuração.
"""

from __future__ import annotations

# Categorias estáveis de escalação. O "motivo" continua a ser texto livre para o
# humano que pega no caso; isto é o que se conta. Sem identificadores fixos, medir
# o efeito de uma alteração obriga a classificar texto livre com expressões
# regulares, que foi como se mediu até aqui e não é reproduzível.
# Em que regime esta instalação está a correr. Não é o mesmo que DRY_RUN: um
# ensaio produz rascunhos a sério na caixa do lojista, e é suposto produzir --
# o que o distingue é que os números desses dias não descrevem o uso normal da
# loja. Sem a distinção gravada, os primeiros dias de cada loja contaminam a
# média que serve para lhe recomendar um plano.
REGIMES = ("ensaio", "producao")

CATEGORIAS = (
    "DADOS_ENCOMENDA_EM_FALTA",   # cliente deu um número, a consulta não a encontrou
    "IDENTIDADE_NAO_VERIFICADA",  # há encomenda mas não se prova que é desta pessoa
    "INVENTARIO_INDISPONIVEL",    # pergunta de stock, sem permissão para o ler
    "CONTEXTO_EM_FALTA",          # resposta curta num fio cujo histórico não chegou
    "LACUNA_DE_CONHECIMENTO",     # a base não cobre o assunto
    "ACAO_SOBRE_ENCOMENDA",       # cancelar, alterar, reembolsar: só leitura
    "JULGAMENTO_HUMANO",          # garantia, litígio, exceção, gesto comercial
    "COMPROMISSO_ANTERIOR",       # a loja prometeu algo e falta a data ou o estado
    "OUTRO",                      # nenhuma das anteriores; a rever periodicamente
)

TIPOS_COMPROMISSO = (
    "substituicao", "reembolso", "envio", "callback", "outro", "nenhum",
)
ESTADOS_COMPROMISSO = ("pendente", "concluido", "cancelado", "desconhecido")

# As categorias acima são para medir; estas são para o lojista ler na lista de
# mensagens do Outlook. Dizem-lhe o que tem de *fazer*, não porque é que o
# sistema escalou -- "Já prometido" avisa que alguém anda a cobrar uma promessa,
# "Decisão" que é preciso julgar. Sem tradução, ficava ACAO_SOBRE_ENCOMENDA a
# ocupar meia linha.
ETIQUETAS = {
    "ACAO_SOBRE_ENCOMENDA": "Ação na encomenda",
    "COMPROMISSO_ANTERIOR": "Já prometido",
    "JULGAMENTO_HUMANO": "Decisão",
    "CONTEXTO_EM_FALTA": "Falta contexto",
    "DADOS_ENCOMENDA_EM_FALTA": "Falta informação",
    "LACUNA_DE_CONHECIMENTO": "Falta regra",
    "IDENTIDADE_NAO_VERIFICADA": "Identidade",
    "INVENTARIO_INDISPONIVEL": "Stock",
    # "OUTRO" fica de fora de propósito: uma etiqueta que diz "outro" não ajuda
    # a decidir nada e só ocupa espaço na linha.
}

ETIQUETA_URGENTE = "Urgente"


def etiquetas(categoria: str, urgencia: str) -> tuple[str, ...]:
    """As etiquetas a pôr no email, além da que marca "precisa de humano".

    Medido sobre 201 dossiês: 57% eram risco "médio". Uma etiqueta cuja maioria
    tem o mesmo valor não ajuda a priorizar -- é ruído colorido. Por isso não se
    mostram três níveis: só aparece a de urgência, e só quando é mesmo, o que
    nos dados históricos dava cerca de duas vezes por semana. A raridade é o que
    lhe dá peso.
    """
    saida = []
    nome = ETIQUETAS.get(categoria)
    if nome:
        saida.append(nome)
    if urgencia.strip().lower() in ("sim", "alto", "alta"):
        saida.append(ETIQUETA_URGENTE)
    return tuple(saida)
