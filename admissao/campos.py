"""A tabela de campos da admissão. A única fonte.

O formulário que o cliente preenche, o mapa para construir o mesmo formulário
no Tally, a validação, o relatório de lacunas, o questionário de seguimento e
os moldes de prosa são todos **projeções desta tabela**. Nenhum deles é escrito
à mão, e por isso nenhum pode divergir dos outros.

Vocabulário, para não haver duas contagens da mesma coisa:

    Campo       uma chave na ficha. Unidade atómica: é o que a validação, os
                moldes e o histórico manipulam.
    Pergunta    uma frase que o cliente lê. Um campo tem no máximo uma; um
                campo derivado não tem nenhuma.
    Condicional tem `condicao`. A pergunta só aparece com a condição ativa;
                com ela inativa o campo é "não aplicável", nunca "em falta".
    Derivado    calculado de outros campos, nunca apresentado.

Nenhum documento escreve a contagem à mão: `criar_loja.py --contagem` lê-a
daqui.

Porque é que a condição é *dados* e não uma função
--------------------------------------------------
Uma condição tem de saber imprimir-se de três maneiras: como frase para o
cliente ("responda só se indicou Sim em..."), como regra para o Tally
("dev.aceita = sim") e como teste sobre a ficha. Uma lambda sabe fazer a
terceira e nenhuma das outras duas, e ao fim de uma semana havia duas
definições da mesma condição a divergir em silêncio.

Regra de admissão de um campo
-----------------------------
Um campo só entra se tem destino num ficheiro gerado, **ou** se evita uma
ida-e-volta que já aconteceu com um cliente real. Se não é nenhuma das duas,
vai para o ciclo pós-go-live e não para o formulário. Vários campos abaixo
existem por causa da segunda metade da regra: são esclarecimentos que a base
do primeiro cliente teve de acrescentar depois de emails reais, e que uma
pergunta feita a tempo teria evitado.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, replace

# ─────────────────────────────────────────────────────────────────────────────
# Vocabulário fechado
# ─────────────────────────────────────────────────────────────────────────────

# O estado de um campo na ficha. Quatro, e não mais: "substituído" é um
# acontecimento e vive no histórico, não aqui.
ESTADOS = ("desconhecido", "indicado", "confirmado", "nao_aplicavel")

# Só estes dois produzem um byte de output. É a forma mecânica de
# "desconhecido continua desconhecido".
ESTADOS_UTILIZAVEIS = ("indicado", "confirmado")

# Só este produz output de produção. O `indicado` chega para uma pré-visualização
# fora de `lojas/`, e mais nada.
ESTADO_DE_PRODUCAO = "confirmado"

# Três momentos, e não um formulário gigante: a qualificação e para antes do
# preço, a ficha e o complemento sao o que a loja diz, e a técnica e o que a
# loja usa -- correio, comércio, modelo. Misturá-los era pedir credenciais a
# quem ainda nem decidiu comprar, e políticas a quem so quer instalar.
FASES = ("qualificacao", "ficha", "complemento", "tecnica")

TIPOS = (
    "texto", "texto_longo", "inteiro", "moeda", "sim_nao",
    "escolha", "lista", "email", "url", "escala",
)

# Os tipos cujo valor pode entrar *a meio* de uma frase de molde. Português tem
# concordância: "O artigo tem de ser devolvido " + resposta_livre parte à
# primeira resposta com um complemento longo.
#
# Texto livre tem dois destinos possíveis, e nenhum deles é o meio de uma
# frase: `linha`, que o emite como bullet completo e verbatim, e `fim`, que o
# põe no fim de uma frase-molde -- seguro porque não há nada a seguir com que
# concordar.
TIPOS_FECHADOS = ("inteiro", "moeda", "sim_nao", "escolha", "escala")

INSERCOES = ("frase", "fim", "linha", "nenhuma")

# Prefixos de destino aceites. O validador da tabela exige que todo o campo
# tenha um, e que seja um destes -- um destino inventado é um campo que ninguém
# consome, ou seja, uma pergunta que o cliente responde para nada.
DESTINOS = ("ficha", "loja.toml", "knowledge", "prompt/voz.md", ".env", "shopify-app")

SIM_NAO = ("sim", "nao")


@dataclass(frozen=True)
class Condicao:
    """Uma condição escrita uma vez, lida por três consumidores."""

    campo: str
    igual: str | tuple[str, ...] | None = None
    diferente: str | None = None

    def ativa(self, valores: dict[str, object]) -> bool:
        """Verdadeira quando a pergunta deve ser feita.

        `valores` traz só os campos utilizáveis (indicado ou confirmado). Um
        campo condicional cuja porta ainda não foi respondida fica inativo: não
        se pergunta pelas ilhas antes de saber se a loja envia para as ilhas.
        """
        atual = valores.get(self.campo)
        if atual is None:
            return False
        texto = str(atual).strip().lower()
        if self.igual is not None:
            esperados = (self.igual,) if isinstance(self.igual, str) else self.igual
            return texto in tuple(e.lower() for e in esperados)
        if self.diferente is not None:
            return texto != self.diferente.lower()
        return True

    def texto(self) -> str:
        """A frase que aparece no formulário, por baixo da pergunta."""
        outro = POR_CHAVE.get(self.campo)
        rotulo = outro.pergunta if outro else self.campo
        if self.igual is not None:
            esperados = (self.igual,) if isinstance(self.igual, str) else self.igual
            valores = " ou ".join(f"«{e}»" for e in esperados)
            return f"Responda só se indicou {valores} em: {rotulo}"
        if self.diferente is not None:
            return f"Responda só se **não** indicou «{self.diferente}» em: {rotulo}"
        return f"Depende de: {rotulo}"

    def para_tally(self) -> str:
        """A mesma condição na notação de um construtor de formulários."""
        if self.igual is not None:
            esperados = (self.igual,) if isinstance(self.igual, str) else self.igual
            return f"{self.campo} = " + " | ".join(esperados)
        if self.diferente is not None:
            return f"{self.campo} != {self.diferente}"
        return f"{self.campo} respondido"


@dataclass(frozen=True)
class Campo:
    """Um campo da ficha, e tudo o que os cinco consumidores precisam de saber.

    `critico` marca os campos em que uma resposta errada faz o assistente
    afirmar uma política falsa a um cliente. São os que têm de estar
    `confirmado`, e não só `indicado`, para a loja poder ir para produção.

    `sensivel` marca os que costumam ter implicações jurídicas. **Não guarda
    nenhuma regra legal**: só faz aparecer uma linha de revisão no relatório.
    Esta ferramenta não é fonte de direito e não corrige nada.

    `publico` marca os que podem entrar na ficha sanitizada versionada -- factos
    de política, nunca contactos, nomes de pessoas ou casos.
    """

    chave: str
    seccao: str
    tipo: str
    pergunta: str
    fase: str = "ficha"
    obrigatorio: bool = False
    condicao: Condicao | None = None
    escolhas: tuple[str, ...] = ()
    exemplo: str = ""
    ajuda: str = ""
    destino: str = "ficha"
    insercao: str = "nenhuma"
    critico: bool = False
    sensivel: bool = False
    publico: bool = False
    derivado: bool = False
    bloco: str = ""

    @property
    def apresentado(self) -> bool:
        """Um campo derivado nunca é perguntado a ninguém."""
        return not self.derivado


def _grelha_de_encomendas() -> list[Campo]:
    """As nove situações de "problemas com encomendas", em grelha.

    Dezoito campos, uma pergunta visual. Escritas como dezoito perguntas
    seguidas, ninguém as responde até ao fim -- e a base do primeiro cliente
    tem uma secção para cada uma destas situações, todas escritas depois do
    go-live porque nenhuma foi perguntada a tempo.
    """
    situacoes = (
        ("atrasada", "A encomenda está atrasada face ao prazo indicado"),
        ("perdida", "A encomenda parece perdida"),
        ("entregue_nao_recebida", "A transportadora diz entregue e o cliente diz que não recebeu"),
        ("artigo_errado", "Chegou um artigo diferente do que foi comprado"),
        ("artigo_danificado", "O artigo chegou danificado"),
        ("artigo_em_falta", "Faltou um artigo na encomenda"),
        ("duplicada", "O cliente fez a mesma encomenda duas vezes"),
        ("cancelamento", "O cliente pede para cancelar"),
        ("alteracao", "O cliente pede para alterar a encomenda depois de a fazer"),
    )
    campos: list[Campo] = []
    for sufixo, rotulo in situacoes:
        campos.append(Campo(
            chave=f"enc.{sufixo}_accao",
            seccao="Problemas com encomendas",
            tipo="texto_longo",
            pergunta=f"{rotulo}. O que faz a loja, normalmente?",
            obrigatorio=True,
            destino="knowledge > Encomendas",
            insercao="linha",
            critico=True,
            bloco="Situações com encomendas",
        ))
        campos.append(Campo(
            chave=f"enc.{sufixo}_escala",
            seccao="Problemas com encomendas",
            tipo="sim_nao",
            escolhas=SIM_NAO,
            pergunta=f"{rotulo}. Quer sempre uma pessoa a decidir este caso?",
            obrigatorio=True,
            destino="knowledge > Encomendas",
            insercao="frase",
            bloco="Situações com encomendas",
        ))
    return campos


# ─────────────────────────────────────────────────────────────────────────────
# Qualificação — antes do preço
# ─────────────────────────────────────────────────────────────────────────────

_QUALIFICACAO: tuple[Campo, ...] = (
    Campo("qual.nome_loja", "Qualificação", "texto", "Como se chama a loja?",
          fase="qualificacao", obrigatorio=True, exemplo="Loja Nova"),
    Campo("qual.website", "Qualificação", "url", "Qual é o endereço do site?",
          fase="qualificacao", obrigatorio=True, exemplo="https://www.loja-nova.pt"),
    Campo("qual.plataforma", "Qualificação", "escolha",
          "Em que plataforma está a loja online?",
          fase="qualificacao", obrigatorio=True,
          escolhas=("Shopify", "WooCommerce", "PrestaShop", "Magento", "Outra", "Não tem loja online"),
          ajuda="Só a Shopify tem integração; nas outras o assistente responde sem "
                "consultar encomendas."),
    Campo("qual.fornecedor_email", "Qualificação", "escolha",
          "Onde está a caixa de email do apoio ao cliente?",
          fase="qualificacao", obrigatorio=True,
          escolhas=("Microsoft 365 / Outlook", "Gmail ou Google Workspace", "Outro"),
          ajuda="É a pergunta que mais muda o prazo e o preço."),
    Campo("qual.gmail_tipo", "Qualificação", "escolha",
          "É uma conta Google Workspace com domínio próprio, ou uma conta @gmail.com gratuita?",
          fase="qualificacao", obrigatorio=True,
          condicao=Condicao("qual.fornecedor_email", igual="Gmail ou Google Workspace"),
          escolhas=("Google Workspace com domínio próprio", "Conta @gmail.com gratuita"),
          ajuda="Com Workspace, o administrador do cliente configura o acesso e não é "
                "preciso mais nada. Numa conta gratuita o caminho é outro e muito mais longo."),
    Campo("qual.gmail_admin", "Qualificação", "texto",
          "Quem é o administrador do Google Workspace, e está disponível para configurar o acesso?",
          fase="qualificacao", obrigatorio=True,
          condicao=Condicao("qual.gmail_tipo", igual="Google Workspace com domínio próprio")),
    Campo("qual.gmail_caixa_tipo", "Qualificação", "escolha",
          "A caixa de apoio é a de um utilizador, ou é um Grupo do Google?",
          fase="qualificacao", obrigatorio=True,
          condicao=Condicao("qual.fornecedor_email", igual="Gmail ou Google Workspace"),
          escolhas=("Caixa de um utilizador", "Grupo do Google", "Não sei"),
          ajuda="Um Grupo do Google não tem pasta de rascunhos, e é aí que este "
                "assistente deixa o trabalho."),
    Campo("qual.outro_fornecedor", "Qualificação", "texto",
          "Qual é o fornecedor de email?",
          fase="qualificacao", obrigatorio=True,
          condicao=Condicao("qual.fornecedor_email", igual="Outro"),
          ajuda="Fora de Outlook e Gmail, o caso passa a avaliação técnica antes de "
                "haver preço ou prazo."),
    Campo("qual.caixa_apoio", "Qualificação", "email",
          "Qual é o endereço de email do apoio ao cliente?",
          fase="qualificacao", obrigatorio=True, exemplo="apoio@loja-nova.pt"),
    Campo("qual.volume_emails_dia", "Qualificação", "inteiro",
          "Quantos emails de clientes recebem por dia, mais ou menos?",
          fase="qualificacao", obrigatorio=True, exemplo="30",
          ajuda="É o que dá a estimativa de custo mensal."),
    Campo("qual.pessoas_a_responder", "Qualificação", "inteiro",
          "Quantas pessoas respondem a esses emails?",
          fase="qualificacao", obrigatorio=True, exemplo="2"),
    Campo("qual.idiomas", "Qualificação", "lista",
          "Em que idiomas respondem aos clientes?",
          fase="qualificacao", obrigatorio=True, exemplo="Português, Inglês"),
    Campo("qual.ferramenta_equipa", "Qualificação", "escolha",
          "A equipa trabalha dentro do Outlook/Gmail, ou por cima de uma ferramenta de apoio?",
          fase="qualificacao", obrigatorio=True,
          escolhas=("Diretamente no Outlook ou Gmail", "Front", "Hiver", "Missive",
                    "Gmelius", "Zendesk", "Outra"),
          ajuda="O assistente entrega um rascunho na caixa. Se quem revê vive noutra "
                "ferramenta, o rascunho aparece onde ninguém olha."),
    Campo("qual.integracoes", "Qualificação", "texto_longo",
          "Há alguma integração necessária além da loja online?",
          fase="qualificacao", exemplo="API da transportadora, CRM"),
)


# ─────────────────────────────────────────────────────────────────────────────
# Ficha — depois do contrato
# ─────────────────────────────────────────────────────────────────────────────

_IDENTIFICACAO: tuple[Campo, ...] = (
    Campo("neg.nome_comercial", "Identificação e contactos", "texto",
          "Qual é o nome comercial da loja, tal como quer que apareça nas respostas?",
          obrigatorio=True, exemplo="Loja Nova",
          destino="loja.toml [loja] nome", insercao="nenhuma", publico=True),
    Campo("neg.pasta", "Identificação e contactos", "texto",
          "", derivado=True, destino="ficha",
          ajuda="A pasta da loja, derivada do nome comercial. Não é perguntada."),
    Campo("neg.o_que_vende", "Identificação e contactos", "texto_longo",
          "O que é que a loja vende? Duas ou três linhas chegam.",
          obrigatorio=True, destino="knowledge > A loja", insercao="linha", publico=True),
    Campo("neg.responsavel", "Identificação e contactos", "texto",
          "Quem é a pessoa responsável por confirmar estas respostas?",
          obrigatorio=True, destino="ficha",
          ajuda="O nome fica no registo de proveniência de cada regra: é assim que "
                "daqui a três meses se sabe quem disse o quê."),
    Campo("neg.email_responsavel", "Identificação e contactos", "email",
          "Qual é o email dessa pessoa?", obrigatorio=True, destino="ficha"),
    Campo("cont.horario", "Identificação e contactos", "texto",
          "Qual é o horário de atendimento?",
          obrigatorio=True, exemplo="dias úteis, das 9h às 18h",
          destino="knowledge > Contactos e horários", insercao="fim", publico=True),
    Campo("cont.telefone", "Identificação e contactos", "texto",
          "Há telefone de apoio? Qual?",
          destino="knowledge > Contactos e horários", insercao="fim", publico=True),
    Campo("cont.prazo_resposta", "Identificação e contactos", "texto",
          "Em quanto tempo costumam responder a um email?",
          obrigatorio=True, exemplo="até 24 horas úteis",
          destino="knowledge > Contactos e horários", insercao="fim", publico=True),
    Campo("cont.morada", "Identificação e contactos", "texto_longo",
          "Existe loja física? Qual é a morada?",
          destino="knowledge > Contactos e horários", insercao="linha"),
)

_ENTREGAS: tuple[Campo, ...] = (
    Campo("envio.prazo_continente", "Entregas", "texto",
          "Qual é o prazo de entrega para Portugal continental?",
          obrigatorio=True, exemplo="2 a 4 dias úteis",
          destino="knowledge > Entregas", insercao="linha", critico=True, publico=True),
    Campo("envio.conta_de", "Entregas", "escolha",
          "Esse prazo conta a partir da compra ou a partir da expedição?",
          obrigatorio=True, escolhas=("da compra", "da expedição"),
          destino="knowledge > Entregas", insercao="frase", critico=True, publico=True,
          ajuda="Quase todas as reclamações de atraso são esta distinção. Sem ela, o "
                "assistente e o cliente contam dias diferentes."),
    Campo("envio.dias_uteis", "Entregas", "escolha",
          "O prazo está em dias úteis ou em dias corridos?",
          obrigatorio=True, escolhas=("dias úteis", "dias corridos"),
          destino="knowledge > Entregas", insercao="frase", critico=True, publico=True),
    Campo("envio.hora_de_corte", "Entregas", "texto",
          "Há uma hora de corte para a encomenda seguir no mesmo dia?",
          exemplo="encomendas até às 14h seguem no próprio dia",
          destino="knowledge > Entregas", insercao="linha", publico=True),
    Campo("envio.fim_de_semana", "Entregas", "texto",
          "O que acontece a uma encomenda feita ao fim de semana?",
          exemplo="encomendas de sábado e domingo seguem na segunda-feira",
          destino="knowledge > Entregas", insercao="linha", publico=True),
    Campo("envio.prazo_muda_em_pico", "Entregas", "sim_nao",
          "Os prazos mudam em época de saldos ou no Natal?",
          escolhas=SIM_NAO, destino="knowledge > Entregas", insercao="frase", publico=True),
    Campo("envio.produtos_com_producao", "Entregas", "texto_longo",
          "Há produtos com prazo de produção próprio, como artigos personalizados?",
          destino="knowledge > Entregas", insercao="linha", publico=True),
    Campo("envio.ilhas", "Entregas", "sim_nao",
          "Envia para a Madeira e os Açores?",
          obrigatorio=True, escolhas=SIM_NAO,
          destino="knowledge > Entregas", insercao="nenhuma", publico=True),
    Campo("envio.prazo_ilhas", "Entregas", "texto",
          "Qual é o prazo de entrega para as ilhas?",
          obrigatorio=True, condicao=Condicao("envio.ilhas", igual="sim"),
          exemplo="5 a 7 dias úteis",
          destino="knowledge > Entregas", insercao="linha", critico=True, publico=True,
          ajuda="Tem de ser separado do continente: já houve atrasos reais por se ter "
                "dado o prazo do continente a um cliente das ilhas."),
    Campo("envio.internacional", "Entregas", "sim_nao",
          "Envia para fora de Portugal?",
          obrigatorio=True, escolhas=SIM_NAO, destino="knowledge > Entregas"),
    Campo("envio.paises", "Entregas", "lista",
          "Para que países envia?",
          obrigatorio=True, condicao=Condicao("envio.internacional", igual="sim"),
          destino="knowledge > Entregas", insercao="linha", publico=True),
    Campo("envio.prazo_internacional", "Entregas", "texto",
          "Qual é o prazo de entrega para esses países?",
          obrigatorio=True, condicao=Condicao("envio.internacional", igual="sim"),
          exemplo="5 a 7 dias úteis",
          destino="knowledge > Entregas", insercao="linha", critico=True, publico=True),
    Campo("envio.custo_portes", "Entregas", "texto",
          "Quanto custam os portes?",
          obrigatorio=True, exemplo="3,90 EUR para o continente",
          destino="knowledge > Entregas", insercao="linha", critico=True, publico=True),
    Campo("envio.portes_gratis_acima", "Entregas", "moeda",
          "A partir de que valor é que os portes são gratuitos?",
          exemplo="50", destino="knowledge > Entregas", insercao="frase", publico=True),
    Campo("envio.transportadoras", "Entregas", "lista",
          "Que transportadoras usa?",
          obrigatorio=True, exemplo="CTT Expresso, DPD",
          destino="knowledge > Entregas", insercao="linha", publico=True),
    Campo("envio.quem_escolhe_transportadora", "Entregas", "escolha",
          "Quem escolhe a transportadora?",
          escolhas=("o cliente, no checkout", "a loja"),
          destino="knowledge > Entregas", insercao="frase", publico=True),
    Campo("envio.seguimento_por", "Entregas", "escolha",
          "Quem envia o código de seguimento ao cliente?",
          obrigatorio=True, escolhas=("a loja", "a transportadora"),
          destino="knowledge > Entregas", insercao="frase", publico=True,
          ajuda="Muda a resposta a «não recebi o código»: ou a loja reenvia, ou "
                "encaminha para a transportadora."),
    Campo("envio.falha_entrega", "Entregas", "texto_longo",
          "O que acontece se a encomenda não for entregue à primeira tentativa?",
          obrigatorio=True, destino="knowledge > Entregas", insercao="linha",
          critico=True, publico=True),
    Campo("envio.atrasada_a_partir_de", "Entregas", "texto",
          "A partir de quando é que consideram uma encomenda atrasada?",
          exemplo="dois dias úteis depois do prazo indicado",
          destino="knowledge > Entregas", insercao="linha", publico=True),
    Campo("envio.perdida_a_partir_de", "Entregas", "texto",
          "A partir de quando é que consideram uma encomenda perdida?",
          exemplo="15 dias úteis sem movimento no seguimento",
          destino="knowledge > Entregas", insercao="linha", publico=True),
    Campo("envio.morada_errada", "Entregas", "texto_longo",
          "O que se faz quando o cliente deu uma morada errada?",
          destino="knowledge > Entregas", insercao="linha", publico=True),
    Campo("envio.alterar_morada_ate", "Entregas", "texto",
          "Até quando é possível alterar a morada de uma encomenda?",
          exemplo="até a encomenda ser expedida",
          destino="knowledge > Entregas", insercao="linha", publico=True),
)

_DEVOLUCOES: tuple[Campo, ...] = (
    Campo("dev.aceita", "Devoluções e trocas", "sim_nao",
          "A loja aceita devoluções?",
          obrigatorio=True, escolhas=SIM_NAO, destino="knowledge > Devoluções e trocas"),
    Campo("dev.prazo_dias", "Devoluções e trocas", "inteiro",
          "Quantos dias tem o cliente para devolver um artigo?",
          obrigatorio=True, condicao=Condicao("dev.aceita", igual="sim"),
          exemplo="30", destino="loja.toml [politica] prazo_devolucao_dias",
          insercao="frase", critico=True, sensivel=True, publico=True,
          ajuda="Este número vai para dois sítios ao mesmo tempo, a configuração e a "
                "base de conhecimento, e o sistema garante que concordam."),
    Campo("dev.conta_de", "Devoluções e trocas", "escolha",
          "Esse prazo conta a partir da compra ou da entrega?",
          obrigatorio=True, condicao=Condicao("dev.aceita", igual="sim"),
          escolhas=("da compra", "da entrega"),
          destino="knowledge > Devoluções e trocas", insercao="frase",
          critico=True, publico=True),
    Campo("dev.estado_artigo", "Devoluções e trocas", "texto_longo",
          "Em que estado tem o artigo de voltar?",
          obrigatorio=True, condicao=Condicao("dev.aceita", igual="sim"),
          exemplo="sem uso, com a embalagem original e todos os acessórios",
          destino="knowledge > Devoluções e trocas", insercao="linha",
          critico=True, publico=True),
    Campo("dev.embalagem", "Devoluções e trocas", "texto",
          "A embalagem original é obrigatória?",
          condicao=Condicao("dev.aceita", igual="sim"),
          destino="knowledge > Devoluções e trocas", insercao="linha", publico=True),
    Campo("dev.portes_desistencia", "Devoluções e trocas", "escolha",
          "Devolução por o cliente ter mudado de ideias: quem paga os portes?",
          obrigatorio=True, condicao=Condicao("dev.aceita", igual="sim"),
          escolhas=("o cliente", "a loja"),
          destino="knowledge > Devoluções e trocas", insercao="frase",
          critico=True, publico=True, bloco="Quem paga os portes, por motivo"),
    Campo("dev.portes_danificado", "Devoluções e trocas", "escolha",
          "Artigo chegou danificado: quem paga os portes da devolução?",
          obrigatorio=True, condicao=Condicao("dev.aceita", igual="sim"),
          escolhas=("o cliente", "a loja"),
          destino="knowledge > Devoluções e trocas", insercao="frase",
          critico=True, publico=True, bloco="Quem paga os portes, por motivo"),
    Campo("dev.portes_artigo_errado", "Devoluções e trocas", "escolha",
          "Chegou o artigo errado: quem paga os portes da devolução?",
          obrigatorio=True, condicao=Condicao("dev.aceita", igual="sim"),
          escolhas=("o cliente", "a loja"),
          destino="knowledge > Devoluções e trocas", insercao="frase",
          critico=True, publico=True, bloco="Quem paga os portes, por motivo"),
    Campo("dev.portes_erro_loja", "Devoluções e trocas", "escolha",
          "Erro da loja: quem paga os portes da devolução?",
          obrigatorio=True, condicao=Condicao("dev.aceita", igual="sim"),
          escolhas=("o cliente", "a loja"),
          destino="knowledge > Devoluções e trocas", insercao="frase",
          critico=True, publico=True, bloco="Quem paga os portes, por motivo"),
    Campo("dev.excluidos", "Devoluções e trocas", "lista",
          "Que artigos não podem ser devolvidos?",
          condicao=Condicao("dev.aceita", igual="sim"),
          exemplo="artigos de higiene pessoal, produtos personalizados",
          destino="knowledge > Devoluções e trocas", insercao="linha",
          critico=True, sensivel=True, publico=True),
    Campo("dev.como_iniciar", "Devoluções e trocas", "escolha",
          "Como é que o cliente inicia uma devolução?",
          obrigatorio=True, condicao=Condicao("dev.aceita", igual="sim"),
          escolhas=("formulário no site", "email para o apoio", "telefone"),
          destino="knowledge > Devoluções e trocas", insercao="frase", critico=True),
    Campo("dev.url_formulario", "Devoluções e trocas", "url",
          "Qual é o endereço desse formulário?",
          obrigatorio=True, condicao=Condicao("dev.como_iniciar", igual="formulário no site"),
          destino="knowledge > Devoluções e trocas", insercao="linha", publico=True),
    Campo("dev.morada", "Devoluções e trocas", "texto_longo",
          "Para que morada é que o cliente envia a devolução?",
          condicao=Condicao("dev.aceita", igual="sim"),
          destino="knowledge > Devoluções e trocas", insercao="linha"),
    Campo("dev.morada_so_a_pedido", "Devoluções e trocas", "sim_nao",
          "Essa morada só deve ser dada quando o cliente a pedir diretamente?",
          condicao=Condicao("dev.aceita", igual="sim"), escolhas=SIM_NAO,
          destino="knowledge > Devoluções e trocas", insercao="frase",
          ajuda="Há lojas que preferem não a adiantar, para o processo passar primeiro "
                "por uma autorização."),
    Campo("dev.trocas", "Devoluções e trocas", "sim_nao",
          "A loja aceita trocas?",
          obrigatorio=True, escolhas=SIM_NAO, destino="knowledge > Devoluções e trocas"),
    Campo("dev.portes_troca", "Devoluções e trocas", "escolha",
          "Numa troca, quem paga os portes?",
          obrigatorio=True, condicao=Condicao("dev.trocas", igual="sim"),
          escolhas=("o cliente", "a loja"),
          destino="knowledge > Devoluções e trocas", insercao="frase",
          critico=True, publico=True, bloco="Quem paga os portes, por motivo"),
    Campo("dev.troca_valor_diferente", "Devoluções e trocas", "texto_longo",
          "E se o artigo novo tiver um preço diferente do que foi comprado?",
          obrigatorio=True, condicao=Condicao("dev.trocas", igual="sim"),
          destino="knowledge > Devoluções e trocas", insercao="linha", critico=True),
    Campo("dev.ordem_solucao", "Devoluções e trocas", "texto_longo",
          "Quando um cliente reclama de um artigo, que solução é que a loja propõe primeiro?",
          obrigatorio=True,
          exemplo="primeiro a troca sem custo; só se recusar é que se fala em reembolso",
          destino="knowledge > Devoluções e trocas", insercao="linha", critico=True),
    Campo("dev.credito_antes_reembolso", "Devoluções e trocas", "sim_nao",
          "A loja tenta oferecer crédito de loja antes de devolver o dinheiro?",
          escolhas=SIM_NAO, destino="knowledge > Devoluções e trocas", insercao="frase"),
    Campo("dev.valor_artigo_em_pack", "Devoluções e trocas", "texto_longo",
          "Se vendem packs ou kits: como se calcula o valor de UM artigo "
          "devolvido de dentro de um pack?",
          condicao=Condicao("dev.aceita", igual="sim"),
          exemplo="divisão igual pelo total do pack, ou o preço individual do artigo",
          destino="knowledge > Devoluções e trocas", insercao="linha",
          critico=True, publico=True,
          ajuda="Foi a pergunta que faltou no primeiro cliente. E tem uma segunda "
                "metade, que é a que costuma faltar: calculado esse valor, o "
                "assistente pode escrevê-lo ao cliente, ou fica em rascunho para "
                "alguém rever, como qualquer outro reembolso?"),
    Campo("dev.categorias_regra_propria", "Devoluções e trocas", "texto_longo",
          "Há categorias de produto com regras próprias de devolução?",
          exemplo="fones e relógios: por higiene, só troca e nunca reembolso",
          destino="knowledge > Devoluções e trocas", insercao="linha",
          critico=True, sensivel=True, publico=True),
)

_REEMBOLSOS: tuple[Campo, ...] = (
    Campo("reemb.prazo_dias_uteis", "Reembolsos", "inteiro",
          "Quantos dias úteis demora o reembolso depois de receberem o artigo?",
          obrigatorio=True, condicao=Condicao("dev.aceita", igual="sim"),
          exemplo="14", destino="knowledge > Reembolsos", insercao="frase",
          critico=True, publico=True),
    Campo("reemb.meio", "Reembolsos", "escolha",
          "Por que meio é feito o reembolso?",
          obrigatorio=True, condicao=Condicao("dev.aceita", igual="sim"),
          escolhas=("pelo mesmo método de pagamento", "por transferência bancária",
                    "em crédito de loja"),
          destino="knowledge > Reembolsos", insercao="frase", critico=True, publico=True),
    Campo("reemb.portes_originais", "Reembolsos", "escolha",
          "Os portes pagos na compra são devolvidos?",
          condicao=Condicao("dev.aceita", igual="sim"),
          escolhas=("sim, são devolvidos", "não são devolvidos", "depende do motivo"),
          destino="knowledge > Reembolsos", insercao="frase",
          critico=True, sensivel=True, publico=True),
    Campo("reemb.comprovativo", "Reembolsos", "texto",
          "Quem envia o comprovativo do reembolso ao cliente?",
          condicao=Condicao("dev.aceita", igual="sim"),
          destino="knowledge > Reembolsos", insercao="linha", publico=True),
)

_ENCOMENDAS_EXTRA: tuple[Campo, ...] = (
    Campo("enc.como_consultar", "Problemas com encomendas", "texto_longo",
          "Como é que o cliente consulta o estado de uma encomenda?",
          exemplo="pela conta no site, ou pelo link de seguimento no email de expedição",
          destino="knowledge > Encomendas", insercao="linha", publico=True),
)

_PAGAMENTOS: tuple[Campo, ...] = (
    Campo("pag.metodos", "Pagamentos", "lista",
          "Que métodos de pagamento aceitam?",
          obrigatorio=True, exemplo="Multibanco, MB WAY, Visa, PayPal",
          destino="knowledge > Pagamentos", insercao="linha", critico=True, publico=True),
    Campo("pag.quando_cobrado", "Pagamentos", "texto",
          "Quando é que o pagamento é cobrado?",
          exemplo="no momento em que a encomenda é feita",
          destino="knowledge > Pagamentos", insercao="linha", publico=True),
    Campo("pag.fatura_nif", "Pagamentos", "texto_longo",
          "Como funciona o pedido de fatura com NIF?",
          destino="knowledge > Pagamentos", insercao="linha", publico=True),
    Campo("pag.fatura_empresa", "Pagamentos", "texto_longo",
          "É possível pedir fatura em nome de uma empresa? Até quando?",
          destino="knowledge > Pagamentos", insercao="linha", publico=True),
    Campo("pag.recusado", "Pagamentos", "texto_longo",
          "O que diz a loja quando um pagamento é recusado?",
          destino="knowledge > Pagamentos", insercao="linha", publico=True),
    Campo("pag.cobranca_duplicada", "Pagamentos", "texto_longo",
          "E quando o cliente diz que foi cobrado duas vezes?",
          destino="knowledge > Pagamentos", insercao="linha", critico=True, publico=True),
    Campo("pag.pendente", "Pagamentos", "texto_longo",
          "E quando o pagamento fica pendente?",
          destino="knowledge > Pagamentos", insercao="linha", publico=True),
    Campo("pag.alterar_dados_faturacao", "Pagamentos", "texto_longo",
          "É possível alterar os dados de faturação depois da compra?",
          destino="knowledge > Pagamentos", insercao="linha", sensivel=True, publico=True),
    Campo("pag.metodos_regra_propria", "Pagamentos", "texto_longo",
          "Há métodos de pagamento com regras próprias de reembolso?",
          exemplo="Klarna e MB WAY têm processos diferentes",
          destino="knowledge > Pagamentos", insercao="linha", critico=True, publico=True),
)

_GARANTIA: tuple[Campo, ...] = (
    Campo("gar.duracao_meses", "Garantia", "inteiro",
          "Quantos meses de garantia têm os artigos?",
          obrigatorio=True, exemplo="24",
          destino="knowledge > Garantia", insercao="frase",
          critico=True, sensivel=True, publico=True),
    Campo("gar.cobre", "Garantia", "texto_longo",
          "O que é que a garantia cobre?",
          obrigatorio=True, destino="knowledge > Garantia", insercao="linha",
          critico=True, publico=True),
    Campo("gar.nao_cobre", "Garantia", "texto_longo",
          "E o que é que não cobre?",
          obrigatorio=True, destino="knowledge > Garantia", insercao="linha",
          critico=True, sensivel=True, publico=True),
    Campo("gar.como_acionar", "Garantia", "texto_longo",
          "Como é que o cliente aciona a garantia?",
          obrigatorio=True, destino="knowledge > Garantia", insercao="linha", publico=True),
    Campo("gar.provas", "Garantia", "texto_longo",
          "Que prova pedem antes de avançar? Fotografia, vídeo, ambos?",
          obrigatorio=True, destino="knowledge > Garantia", insercao="linha",
          critico=True, publico=True),
    Campo("gar.portes", "Garantia", "escolha",
          "Num caso de garantia, quem paga os portes de envio?",
          escolhas=("o cliente", "a loja", "depende do caso"),
          destino="knowledge > Garantia", insercao="frase", critico=True, publico=True),
    Campo("gar.solucao", "Garantia", "escolha",
          "Confirmado o defeito, a loja substitui, repara ou reembolsa?",
          obrigatorio=True,
          escolhas=("substitui", "repara", "reembolsa", "depende do produto"),
          destino="knowledge > Garantia", insercao="frase", critico=True, publico=True),
    Campo("gar.categorias_diferentes", "Garantia", "texto_longo",
          "Há categorias de produto com garantia diferente?",
          destino="knowledge > Garantia", insercao="linha", sensivel=True, publico=True),
    Campo("gar.quando_escala", "Garantia", "texto_longo",
          "Que casos de garantia quer sempre decidir pessoalmente?",
          destino="knowledge > Garantia", insercao="linha"),
)

_DESCONTOS: tuple[Campo, ...] = (
    Campo("desc.tem_codigos", "Descontos e compensações", "sim_nao",
          "A loja usa códigos promocionais?",
          obrigatorio=True, escolhas=SIM_NAO, destino="knowledge > Descontos"),
    Campo("desc.cupao_invalido", "Descontos e compensações", "texto_longo",
          "O que se responde quando um código não funciona ou já expirou?",
          obrigatorio=True, condicao=Condicao("desc.tem_codigos", igual="sim"),
          destino="knowledge > Descontos", insercao="linha", publico=True),
    Campo("desc.acumulaveis", "Descontos e compensações", "sim_nao",
          "Os códigos podem ser acumulados entre si?",
          condicao=Condicao("desc.tem_codigos", igual="sim"), escolhas=SIM_NAO,
          destino="knowledge > Descontos", insercao="frase", publico=True),
    Campo("desc.aplicar_apos_compra", "Descontos e compensações", "sim_nao",
          "É possível aplicar um código depois de a compra estar feita?",
          condicao=Condicao("desc.tem_codigos", igual="sim"), escolhas=SIM_NAO,
          destino="knowledge > Descontos", insercao="frase", critico=True, publico=True),
    Campo("desc.desconto_manual_quem", "Descontos e compensações", "texto",
          "Quem é que pode autorizar um desconto fora de campanha?",
          destino="knowledge > Descontos", insercao="linha"),
    Campo("desc.compensacoes", "Descontos e compensações", "sim_nao",
          "A loja oferece compensações quando erra? Vale, desconto na compra seguinte?",
          obrigatorio=True, escolhas=SIM_NAO, destino="knowledge > Descontos"),
    Campo("desc.compensacao_forma", "Descontos e compensações", "texto_longo",
          "Que forma tem essa compensação?",
          obrigatorio=True, condicao=Condicao("desc.compensacoes", igual="sim"),
          destino="knowledge > Descontos", insercao="linha", critico=True),
    Campo("desc.compensacao_max", "Descontos e compensações", "moeda",
          "Até que valor é que uma compensação pode ir sem passar por si?",
          condicao=Condicao("desc.compensacoes", igual="sim"),
          destino="knowledge > Descontos", insercao="frase", critico=True),
    Campo("desc.nunca_compensar", "Descontos e compensações", "texto_longo",
          "Em que casos é que a loja nunca oferece compensação?",
          condicao=Condicao("desc.compensacoes", igual="sim"),
          destino="knowledge > Descontos", insercao="linha", critico=True),
)

_VOZ: tuple[Campo, ...] = (
    Campo("voz.saudacao", "Voz", "texto",
          "Como é que as respostas começam? A saudação é sempre a mesma.",
          obrigatorio=True, exemplo="Olá",
          destino="loja.toml [loja] saudacao", insercao="nenhuma",
          ajuda="Fixa, e não escolhida pela hora: o rascunho é escrito a uma hora e "
                "enviado a outra, por uma pessoa."),
    Campo("voz.assinatura", "Voz", "texto",
          "Como é que as respostas assinam?",
          obrigatorio=True, exemplo="Equipa Loja Nova",
          destino="loja.toml [loja] assinatura", insercao="nenhuma"),
    Campo("voz.tratamento", "Voz", "escolha",
          "Trata os clientes por «você» ou por «tu»?",
          obrigatorio=True, escolhas=("você", "tu"),
          destino="prompt/voz.md", insercao="frase"),
    Campo("voz.plural", "Voz", "sim_nao",
          "A loja fala no plural («agradecemos», «lamentamos»)?",
          obrigatorio=True, escolhas=SIM_NAO,
          destino="prompt/voz.md", insercao="nenhuma"),
    Campo("voz.eixo_formalidade", "Voz", "escala",
          "Numa escala de 1 a 5, quão formal quer o tom? (1 muito informal, 5 muito formal)",
          obrigatorio=True, escolhas=("1", "2", "3", "4", "5"),
          destino="prompt/voz.md", insercao="nenhuma", bloco="Tom, em três eixos"),
    Campo("voz.eixo_empatia", "Voz", "escala",
          "De 1 a 5, quão empático? (1 direto ao assunto, 5 muito empático)",
          obrigatorio=True, escolhas=("1", "2", "3", "4", "5"),
          destino="prompt/voz.md", insercao="nenhuma", bloco="Tom, em três eixos"),
    Campo("voz.eixo_detalhe", "Voz", "escala",
          "De 1 a 5, quão detalhado? (1 muito curto, 5 muito detalhado)",
          obrigatorio=True, escolhas=("1", "2", "3", "4", "5"),
          destino="prompt/voz.md", insercao="nenhuma", bloco="Tom, em três eixos"),
    Campo("voz.emojis", "Voz", "sim_nao",
          "Pode usar emojis nas respostas?",
          obrigatorio=True, escolhas=SIM_NAO, destino="prompt/voz.md", insercao="nenhuma"),
    Campo("voz.markdown", "Voz", "sim_nao",
          "Pode usar negrito, listas e cabeçalhos?",
          obrigatorio=True, escolhas=SIM_NAO, destino="prompt/voz.md", insercao="nenhuma"),
    Campo("voz.aberturas", "Voz", "lista",
          "Que frases costumam abrir um email?",
          obrigatorio=True, exemplo="Obrigado pelo seu contacto.; Lamentamos a situação.",
          destino="prompt/voz.md", insercao="linha"),
    Campo("voz.fechos", "Voz", "lista",
          "E que frases costumam fechar?",
          obrigatorio=True, exemplo="Ficamos a aguardar a sua resposta.",
          destino="prompt/voz.md", insercao="linha"),
    Campo("voz.proibidas", "Voz", "lista",
          "Que expressões é que nunca devem aparecer numa resposta?",
          obrigatorio=True, exemplo="Atenciosamente; Não hesite em contactar-nos; Caro cliente",
          destino="prompt/voz.md", insercao="linha", critico=True),
    Campo("voz.comunicar_atraso", "Voz", "texto_longo",
          "Como é que a loja comunica um atraso? Escreva como diria a um cliente.",
          destino="ficha", insercao="nenhuma",
          ajuda="Serve de material para os exemplos; não entra automaticamente em lado nenhum."),
    Campo("voz.comunicar_recusa", "Voz", "texto_longo",
          "E como comunica uma recusa? Escreva como diria a um cliente.",
          destino="ficha", insercao="nenhuma"),
)

_ESCALAMENTO: tuple[Campo, ...] = (
    Campo("esc.limiar_urgencia_eur", "Escalamento", "moeda",
          "Acima de que valor de encomenda quer que um caso seja sempre tratado como urgente?",
          obrigatorio=True, exemplo="150",
          destino="loja.toml [politica] limiar_urgencia_eur", insercao="nenhuma",
          critico=True),
    Campo("esc.frequencia_urgente", "Escalamento", "escolha",
          "Com que frequência espera ter casos mesmo urgentes?",
          obrigatorio=True,
          escolhas=("uma ou duas vezes por mês", "cerca de duas vezes por semana",
                    "quase todos os dias"),
          destino="loja.toml [politica] frequencia_urgente", insercao="nenhuma",
          ajuda="A etiqueta de urgência só vale enquanto for rara; isto calibra-a."),
    Campo("esc.temas_sempre_humano", "Escalamento", "lista",
          "Que situações quer que passem sempre por uma pessoa, sem exceção?",
          obrigatorio=True,
          exemplo="ameaça legal; chargeback; suspeita de fraude; cliente agressivo; "
                  "reclamação grave; pedido fora da política; cliente empresarial",
          destino="knowledge > Escalamento", insercao="linha", critico=True),
    Campo("esc.quem_recebe", "Escalamento", "texto",
          "Quem é que trata dos casos que passam para uma pessoa?",
          destino="ficha"),
)

_PROIBIDO: tuple[Campo, ...] = (
    Campo("proib.nunca_prometer", "Regras proibidas", "lista",
          "O que é que o assistente nunca deve prometer a um cliente?",
          obrigatorio=True,
          exemplo="uma data concreta de reembolso; um desconto; a aceitação de uma devolução",
          destino="prompt/voz.md", insercao="linha", critico=True),
    Campo("proib.nunca_mencionar", "Regras proibidas", "lista",
          "Há assuntos que o assistente nunca deve mencionar?",
          exemplo="concorrentes; margens; fornecedores",
          destino="prompt/voz.md", insercao="linha"),
    Campo("proib.regras_livres", "Regras proibidas", "texto_longo",
          "Mais alguma regra do género «nunca faça isto»?",
          destino="knowledge > Regras da loja", insercao="linha", critico=True),
)

_CORREIO: tuple[Campo, ...] = (
    Campo("corr.categoria_rascunho", "Etiquetas na caixa", "texto",
          "Que nome quer na etiqueta dos emails que o assistente já rascunhou?",
          obrigatorio=True, exemplo="IA-Rascunhado",
          destino="loja.toml [correio] categoria_rascunho", insercao="nenhuma",
          ajuda="É o que vê na lista de mensagens, e é também o sinal que impede o "
                "mesmo email de ser processado duas vezes."),
    Campo("corr.categoria_humano", "Etiquetas na caixa", "texto",
          "E na etiqueta dos que precisam de uma pessoa?",
          obrigatorio=True, exemplo="Precisa de humano",
          destino="loja.toml [correio] categoria_humano", insercao="nenhuma"),
    Campo("corr.filtros_existentes", "Etiquetas na caixa", "texto_longo",
          "Já usam etiquetas ou regras próprias nessa caixa?",
          destino="ficha",
          ajuda="Uma regra que arquive o que o assistente etiqueta esconde o trabalho feito."),
)

_TECNICA: tuple[Campo, ...] = (
    Campo("tec.modelo", "Configuração técnica", "escolha",
          "Que modelo vai servir esta loja?",
          fase="tecnica", obrigatorio=True,
          escolhas=("claude-sonnet-5", "claude-haiku-4-5", "claude-opus-5"),
          destino=".env MODELO",
          ajuda="O Sonnet 5 é a omissão. O Haiku custa cerca de três vezes menos e "
                "não perde clientes, mas escala casos que sabia resolver."),
    Campo("tec.outra_caixa", "Configuração técnica", "email",
          "Qual é o endereço de uma segunda caixa do mesmo domínio, que o "
          "assistente nunca deve conseguir ler?",
          fase="tecnica", obrigatorio=True,
          exemplo="financeiro@a-sua-loja.pt",
          destino=".env OUTRA_CAIXA_VERIFICACAO", critico=True,
          ajuda="É com ela que se prova, no dia da instalação e uma vez por dia "
                "depois disso, que a aplicação só lê a caixa de apoio. Sem uma "
                "segunda caixa a restrição não fica provada nem desmentida."),
    Campo("tec.graph_tenant_id", "Configuração técnica", "texto",
          "Qual é o Directory (tenant) ID do registo da aplicação?",
          fase="tecnica", condicao=Condicao("qual.fornecedor_email",
                                            igual="Microsoft 365 / Outlook"),
          destino=".env GRAPH_TENANT_ID",
          ajuda="É um identificador, não um segredo. O client secret nunca passa "
                "por aqui: vai direto para o .env, à mão."),
    Campo("tec.graph_client_id", "Configuração técnica", "texto",
          "E o Application (client) ID?",
          fase="tecnica", condicao=Condicao("qual.fornecedor_email",
                                            igual="Microsoft 365 / Outlook"),
          destino=".env GRAPH_CLIENT_ID"),
    Campo("tec.shopify_dominio", "Configuração técnica", "texto",
          "Qual é o domínio *.myshopify.com da loja?",
          fase="tecnica", condicao=Condicao("qual.plataforma", igual="Shopify"),
          exemplo="a-sua-loja.myshopify.com", destino=".env SHOPIFY_STORE",
          ajuda="É o domínio interno da Shopify, não o endereço público."),
    Campo("tec.shopify_client_id", "Configuração técnica", "texto",
          "E o client ID da app privada?",
          fase="tecnica", condicao=Condicao("qual.plataforma", igual="Shopify"),
          destino="shopify-app/shopify.app.toml"),
    Campo("tec.shopify_app_url", "Configuração técnica", "url",
          "E o application_url dessa app?",
          fase="tecnica", condicao=Condicao("qual.plataforma", igual="Shopify"),
          destino="shopify-app/shopify.app.toml"),
    Campo("tec.webhook_alertas", "Configuração técnica", "url",
          "Para onde devem ir os alertas de falha?",
          fase="tecnica", destino=".env ALERTA_WEBHOOK_URL",
          ajuda="Discord, ntfy, ou outro. Sem canal, uma execução agendada falha "
                "sem ninguém saber."),
    Campo("tec.webhook_perguntas", "Configuração técnica", "url",
          "E as perguntas diárias ao lojista?",
          fase="tecnica", destino=".env PERGUNTAS_WEBHOOK_URL",
          ajuda="É por aqui que o ciclo de melhoria contínua fala com a loja "
                "depois do go-live."),
)

_FONTES: tuple[Campo, ...] = (
    Campo("font.url_envio", "Fontes", "url",
          "Qual é a página com a política de envios?",
          destino="ficha", bloco="Páginas que já existem",
          ajuda="Indique a página e nós lemos; depois pedimos-lhe só que confirme. "
                "Não é preciso reescrever aqui o que já lá está."),
    Campo("font.url_devolucoes", "Fontes", "url",
          "E a página de devoluções e trocas?",
          destino="ficha", bloco="Páginas que já existem"),
    Campo("font.url_termos", "Fontes", "url",
          "E os termos e condições?",
          destino="ficha", bloco="Páginas que já existem"),
    Campo("font.url_faq", "Fontes", "url",
          "E as perguntas frequentes?",
          destino="ficha", bloco="Páginas que já existem"),
    Campo("font.url_garantia", "Fontes", "url",
          "E a página de garantia, se for separada?",
          destino="ficha", bloco="Páginas que já existem"),
    Campo("font.documentos", "Fontes", "texto_longo",
          "Há algum documento interno que ajude a responder a clientes?",
          destino="ficha"),
)

_EXEMPLOS: tuple[Campo, ...] = (
    Campo("ex.respostas_boas", "Exemplos", "texto_longo",
          "Cole cinco a dez respostas reais que considere bons exemplos do vosso tom.",
          obrigatorio=True, destino="ficha",
          ajuda="Apague nomes, moradas, telefones, emails e números de encomenda antes "
                "de colar. Precisamos do tom, não dos dados do cliente."),
    Campo("ex.casos", "Exemplos", "texto_longo",
          "E um exemplo de cada um destes casos: pedido simples, atraso, devolução, "
          "erro da loja, reclamação, um que deva sempre passar por uma pessoa, e um "
          "que deva ser ignorado.",
          destino="ficha",
          ajuda="Mesma regra: sem dados pessoais. Estes servem para montar o banco de "
                "ensaio que testa o assistente antes de ele arrancar."),
    Campo("ex.anonimizacao_confirmada", "Exemplos", "sim_nao",
          "Confirma que apagou nomes, moradas, telefones, emails e números de cartão "
          "dos textos que colou?",
          obrigatorio=True, escolhas=SIM_NAO, destino="ficha", critico=True),
)


# ─────────────────────────────────────────────────────────────────────────────
# A segunda volta
# ─────────────────────────────────────────────────────────────────────────────

# Estes campos existem, têm destino, e valem a pena -- mas não são precisos
# para o assistente arrancar em dry-run. Ficam para a segunda volta, que segue
# depois de o lojista já ter visto rascunhos e perceber para que serve isto.
#
# O critério: um campo fica para a segunda volta quando a ausência dele **não**
# faz o assistente errar, só o faz escalar. Escalar é o comportamento seguro,
# já implementado, e escalar de mais durante uma semana custa muito menos do
# que um formulário de 130 perguntas que ninguém acaba.
#
# Repare no caso das nove situações com encomendas: as perguntas "quer sempre
# uma pessoa a decidir?" ficam todas aqui, porque sem resposta o assistente
# escala na mesma -- é a omissão dele. Já "o que faz a loja?" nas cinco
# situações mais frequentes fica na primeira volta, porque sem isso não há
# resposta nenhuma a dar.
_COMPLEMENTO: frozenset[str] = frozenset({
    "envio.hora_de_corte", "envio.fim_de_semana", "envio.prazo_muda_em_pico",
    "envio.produtos_com_producao", "envio.quem_escolhe_transportadora",
    "envio.atrasada_a_partir_de", "envio.perdida_a_partir_de",
    "envio.morada_errada", "envio.alterar_morada_ate",
    "dev.embalagem", "dev.morada_so_a_pedido", "dev.credito_antes_reembolso",
    "reemb.portes_originais", "reemb.comprovativo",
    "enc.atrasada_escala", "enc.perdida_escala", "enc.entregue_nao_recebida_escala",
    "enc.artigo_errado_escala", "enc.artigo_danificado_escala",
    "enc.artigo_em_falta_accao", "enc.artigo_em_falta_escala",
    "enc.duplicada_accao", "enc.duplicada_escala",
    "enc.cancelamento_accao", "enc.cancelamento_escala",
    "enc.alteracao_accao", "enc.alteracao_escala",
    "pag.fatura_empresa", "pag.recusado", "pag.cobranca_duplicada", "pag.pendente",
    "pag.alterar_dados_faturacao", "pag.metodos_regra_propria",
    "gar.portes", "gar.categorias_diferentes", "gar.quando_escala",
    "desc.cupao_invalido", "desc.acumulaveis", "desc.aplicar_apos_compra",
    "desc.desconto_manual_quem", "desc.compensacao_forma", "desc.compensacao_max",
    "desc.nunca_compensar",
    "voz.comunicar_atraso", "voz.comunicar_recusa",
    "proib.nunca_mencionar", "proib.regras_livres",
    "corr.filtros_existentes",
    "font.url_termos", "font.url_garantia", "font.documentos",
    "ex.casos",
})


def _com_fases(campos: tuple[Campo, ...]) -> tuple[Campo, ...]:
    """Move para a segunda volta os campos listados, e tira-lhes a obrigação.

    Feito aqui e não em cada literal para a lista da segunda volta ser uma
    coisa que se lê de uma vez e se discute -- é uma decisão de produto, não
    uma propriedade de cada campo isolado.
    """
    return tuple(
        replace(c, fase="complemento", obrigatorio=False)
        if c.chave in _COMPLEMENTO else c
        for c in campos
    )


CAMPOS: tuple[Campo, ...] = _com_fases(
    _QUALIFICACAO
    + _IDENTIFICACAO
    + _ENTREGAS
    + _DEVOLUCOES
    + _REEMBOLSOS
    + tuple(_grelha_de_encomendas())
    + _ENCOMENDAS_EXTRA
    + _PAGAMENTOS
    + _GARANTIA
    + _DESCONTOS
    + _VOZ
    + _ESCALAMENTO
    + _PROIBIDO
    + _CORREIO
    + _TECNICA
    + _FONTES
    + _EXEMPLOS
)

POR_CHAVE: dict[str, Campo] = {c.chave: c for c in CAMPOS}


# ─────────────────────────────────────────────────────────────────────────────
# Conjunto bloqueante: sem estes, não se escreve o loja.toml
# ─────────────────────────────────────────────────────────────────────────────

# Uma loja sem `loja.toml` não é vista pelo `_todas_as_lojas()` da suite de
# testes, e portanto uma admissão a meio não deixa a suite vermelha para quem
# fizer o próximo pull. É uma invariante que já existia; isto usa-a em vez de
# inventar outra.
BLOQUEANTES: tuple[str, ...] = (
    "neg.nome_comercial",
    "voz.saudacao",
    "voz.assinatura",
    "dev.prazo_dias",
    "esc.limiar_urgencia_eur",
    "esc.frequencia_urgente",
    "corr.categoria_rascunho",
    "corr.categoria_humano",
)


def seccoes(fase: str) -> tuple[str, ...]:
    """As secções dessa fase, pela ordem em que os campos aparecem na tabela."""
    vistas: list[str] = []
    for campo in CAMPOS:
        if campo.fase == fase and campo.apresentado and campo.seccao not in vistas:
            vistas.append(campo.seccao)
    return tuple(vistas)


def da_fase(fase: str) -> tuple[Campo, ...]:
    return tuple(c for c in CAMPOS if c.fase == fase)


def criticos() -> tuple[Campo, ...]:
    return tuple(c for c in CAMPOS if c.critico)


def publicos() -> tuple[Campo, ...]:
    return tuple(c for c in CAMPOS if c.publico)


def pasta_a_partir_do_nome(nome: str) -> str:
    """O nome da pasta da loja, derivado do nome comercial.

    Sem acentos, minúsculas, hífens no lugar do resto. É o único campo derivado
    da tabela, e existe para ninguém ter de escolher um nome de pasta duas
    vezes -- que é como duas lojas acabam com o mesmo último segmento e passam
    a partilhar estado.
    """
    sem_acentos = unicodedata.normalize("NFKD", nome)
    sem_acentos = "".join(c for c in sem_acentos if not unicodedata.combining(c))
    limpo = [c.lower() if c.isalnum() else "-" for c in sem_acentos]
    pedacos = "".join(limpo).split("-")
    return "-".join(p for p in pedacos if p)


def contagem(
    valores: dict[str, object] | None = None,
    fase: str | None = None,
) -> dict[str, int]:
    """Os números que a documentação cita, lidos da tabela e nunca escritos à mão.

    `valores` simula uma loja concreta: com ele, `apresentados` passa a ser o
    que *essa* loja veria, depois das condições resolvidas. `fase` limita a
    contagem a uma volta -- é o número que interessa a quem preenche, porque
    ninguém vê as três voltas ao mesmo tempo.
    """
    apresentados = [c for c in CAMPOS if c.apresentado]
    if fase is not None:
        apresentados = [c for c in apresentados if c.fase == fase]
    if valores is not None:
        apresentados = [
            c for c in apresentados
            if c.condicao is None or c.condicao.ativa(valores)
        ]
    return {
        "campos": len(CAMPOS),
        "perguntas": len([c for c in CAMPOS if c.apresentado]),
        "derivados": len([c for c in CAMPOS if c.derivado]),
        "condicionais": len([c for c in CAMPOS if c.condicao is not None]),
        "obrigatorios": len([c for c in CAMPOS if c.obrigatorio]),
        "criticos": len(criticos()),
        "sensiveis": len([c for c in CAMPOS if c.sensivel]),
        "publicos": len(publicos()),
        "qualificacao": len(da_fase("qualificacao")),
        "ficha": len(da_fase("ficha")),
        "complemento": len(da_fase("complemento")),
        "apresentados": len(apresentados),
    }


# Uma loja-tipo: só Portugal continental, sem trocas, sem campanhas. Serve para
# a contagem dizer quantas perguntas alguém *chega mesmo a ver*, em vez de
# quantas existem -- que é o número que interessa a quem preenche.
LOJA_TIPO: dict[str, object] = {
    "qual.fornecedor_email": "Microsoft 365 / Outlook",
    "envio.ilhas": "nao",
    "envio.internacional": "nao",
    "dev.aceita": "sim",
    "dev.trocas": "nao",
    "dev.como_iniciar": "email para o apoio",
    "desc.tem_codigos": "nao",
    "desc.compensacoes": "nao",
}
