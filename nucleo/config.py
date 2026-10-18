"""A configuração de uma instalação.

Camada 2. Lê o .env; o que a loja *é* e *diz* vive no loja.toml e entra
por aqui também.
"""

from __future__ import annotations

import os
import re
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values, find_dotenv, load_dotenv

from nucleo import credito
from nucleo.agente_http import token_valido, url_utilizavel
from nucleo.ficheiros import (
    criar_diretorio, escrever_atomico, sincronizar_ficheiro,
)
from nucleo.taxonomia import REGIMES
from nucleo.texto import definir_loja

# ─────────────────────────────────────────────────────────────────────────────
# Configuração
# ─────────────────────────────────────────────────────────────────────────────


# Quem serve o modelo quando ninguém diz o contrário. Escrito uma vez porque
# há quem precise dele sem ter uma Config à mão: o criar_loja.py estima o custo
# de uma loja que ainda não tem .env nenhum.
FORNECEDOR_IA_OMISSAO = "anthropic"

# De onde o adaptador da Shopify tira o access token (MRA-08). A escolha é
# feita uma vez, em carregar_config(), e chega ao adaptador já decidida; ver a
# regra aí. Duas constantes e não um booleano para a Config dizer o que é, em
# vez de "verdadeiro" querer dizer uma de duas coisas.
CREDENCIAL_SHOPIFY_LOCAL = "client_credentials"
CREDENCIAL_SHOPIFY_AGENTE = "control_plane"


@dataclass(frozen=True)
class Config:
    api_key: str
    tenant_id: str
    client_id: str
    client_secret: str
    shopify_store: str
    shopify_client_id: str
    shopify_client_secret: str
    mailbox: str
    modelo: str
    knowledge_dir: Path
    blocklist: Path
    db: Path
    max_body: int
    fio_mensagens: int
    fio_chars: int
    dry_run: bool
    empresa: str
    assinatura: str
    cat_rascunho: str
    cat_humano: str
    aviso: str
    resolver_identidade: bool
    pre_rascunhos: bool
    registo_compromissos: bool
    respostas_parciais: bool
    processar_imagens: bool
    outra_caixa_verificacao: str

    # Campos que vieram do loja.toml. Todos com omissão, e não por
    # comodidade: o test_assistente constrói Config(**base) com um
    # dicionário explícito de 25 chaves, e um campo novo sem omissão
    # rebentaria as ~200 chamadas a cfg() de uma vez.
    saudacao: str = "Olá"
    prazo_devolucao_dias: int = 14
    limiar_urgencia_eur: int = 150
    frequencia_urgente: str = "cerca de duas vezes por semana"
    prompt_dir: Path = Path("lojas/exemplo/prompt")
    # A pasta da loja. As ferramentas satélite precisam dela para encontrar o
    # que é da loja e não está na Config -- os casos de ensaio, por exemplo.
    raiz: Path = Path("lojas/exemplo")
    # A pasta de estado desta loja: base de dados, cópias de segurança, logs.
    # Ver pasta_de_estado() para a razão de ser separada da raiz.
    estado: Path = Path("estado/exemplo")
    # Este não vem do loja.toml, vem do .env -- mas leva omissão pela
    # mesma razão que os de cima. Ver correio/__init__.py: um nome
    # desconhecido pára o arranque em vez de escolher por si.
    fornecedor: str = "outlook"
    # O mesmo, do outro lado: ver comercio/__init__.py.
    plataforma: str = "shopify"
    # E o terceiro: quem serve o modelo. Ver ia/__init__.py.
    fornecedor_ia: str = FORNECEDOR_IA_OMISSAO
    # "ensaio" enquanto a loja está a ser experimentada, "producao" depois.
    # Fica gravado em cada linha do registo: sem isso, o consumo dos primeiros
    # dias -- que é anormal por construção -- entra na média que descreve a
    # loja. A omissão é "producao" porque uma instalação antiga que nunca
    # ouviu falar desta variável está, de facto, em produção.
    regime: str = "producao"
    # O que o `[loja] id` do loja.toml declarou, se declarou alguma coisa.
    # Ninguém lê este campo: lê-se a propriedade identificador(), que sabe a
    # omissão. Fica aqui em cru para a omissão poder ser calculada a partir da
    # raiz, e não fixada no instante em que a Config foi construída.
    id_configurado: str = ""
    # Como a Shopify é autenticada: pelo client secret desta loja (a Tripat3s,
    # cuja app é da mesma organização) ou pelo token que o control plane
    # entrega (qualquer lojista novo). Omissão = o modo que já existia, pela
    # mesma razão dos campos de cima: o cfg() dos testes não os conhece.
    credencial_shopify: str = CREDENCIAL_SHOPIFY_LOCAL
    # Só preenchidos no modo control plane. O AGENT_TOKEN fica fora do repr:
    # uma Config entra em tracebacks e em logs de depuração, e é um segredo.
    agente_url: str = ""
    agent_token: str = field(default="", repr=False)
    # O crédito de IA está ativo nesta loja (BR-03c)? Decidido por UMA regra,
    # credito.modo_credito (CREDITO_IA=ativo, exatamente, e só numa loja sem
    # SHOPIFY_CLIENT_SECRET) -- a mesma que o sincronizador aplica. Omissão
    # False pela razão dos campos de cima (o cfg() dos testes não o conhece) e
    # porque é o que a Tripat3s e toda a loja sem a chave são: a passagem faz
    # exatamente o que fazia.
    credito_ia: bool = False

    @property
    def dominio(self) -> str:
        return self.mailbox.partition("@")[2].lower()

    @property
    def identificador(self) -> str:
        """O nome estável desta loja -- a chave por que ela é conhecida fora da
        máquina onde corre: nas saídas em JSON, na frota, e um dia numa base de
        dados que não sabe nada de pastas.

        Vem do `[loja] id`. Sem ele, é o nome da pasta -- que é o que a loja já
        é hoje, e o que todas as instalações anteriores a este campo usam. Por
        isso não há migração a fazer: uma loja sem id declarado continua a
        chamar-se o que sempre se chamou.

        Não é a mesma coisa que a pasta de estado, e é de propósito: renomear a
        pasta obriga a mover o estado (ver pasta_de_estado()), mas não tem de
        mudar o nome por que a loja é conhecida de fora.
        """
        return self.id_configurado or self.raiz.name


# ─────────────────────────────────────────────────────────────────────────────
# Segredos que uma ferramenta pode declarar não precisar
# ─────────────────────────────────────────────────────────────────────────────
#
# O carregar_config() exigia os oito, sempre. Mas o metricas.py, o lacunas.py
# e o manutencao.py leem um ficheiro SQLite e mais nada -- e recusavam-se a
# arrancar com "Falta ANTHROPIC_API_KEY no .env". Além do incómodo, obrigava
# quem só quisesse ver métricas de uma cópia da base a ter à mão a chave da
# Anthropic e o client secret do Graph, o que é o contrário do resto do
# projeto (ver a regra do Mail.ReadWrite).
#
# O eval.py já tinha resolvido isto sozinho, enchendo o os.environ de valores
# falsos, com um comentário a dizer exatamente porquê. Isto é a mesma ideia
# declarada em vez de improvisada, e o eval.py passou a usá-la.
SEGREDOS_DO_GRAPH = ("GRAPH_TENANT_ID", "GRAPH_CLIENT_ID", "GRAPH_CLIENT_SECRET")
SEGREDOS_DA_SHOPIFY = ("SHOPIFY_STORE", "SHOPIFY_CLIENT_ID", "SHOPIFY_CLIENT_SECRET")
SEGREDOS_DA_ANTHROPIC = ("ANTHROPIC_API_KEY",)
# A caixa não é um segredo, mas também não serve para nada a quem só lê a
# base -- e exigi-la impedia inspecionar uma cópia noutra máquina.
SO_A_BASE = (
    SEGREDOS_DO_GRAPH + SEGREDOS_DA_SHOPIFY + SEGREDOS_DA_ANTHROPIC + ("MAILBOX",)
)


def ler_ambiente(caminho: Path) -> dict[str, str | None]:
    """Lê um ficheiro de ambiente sem injetar nada no processo.

    A inspeção read-only (a prontidão da admissão) precisa de responder sobre
    um ficheiro sem o tornar o ambiente do processo — numa máquina com duas
    lojas, injetar o ficheiro da loja A enquanto se pergunta pela B é o
    finding que o `ENV_FILE` veio fechar. A chamada ao `dotenv_values` fica
    aqui, na porta central, porque o teste `AmbientePorLoja` proíbe-a em todo
    o lado menos neste ficheiro.

    O que sai daqui não se imprime, não se persiste e não entra em mensagens
    de erro: quem inspeciona reporta «presente/vazio/em falta», e só compara
    identificadores não-secretos.
    """
    return dict(dotenv_values(caminho, encoding="utf-8", interpolate=False))

def _modo_credito_da_loja() -> bool:
    """O crédito de IA está ativo? A MESMA regra do sincronizador
    (credito.modo_credito), sobre as mesmas chaves e a mesma fonte.

    A fonte é SÓ o ENV_FILE lido diretamente, que é o que o sincronizador lê
    (uma chave presente no ficheiro sem valor, `CREDITO_IA` sozinho na linha,
    não chega ao ambiente do processo mas conta aqui, como lá). O ambiente do
    processo não liga o crédito.

    Ambíguo (ou junto de SHOPIFY_CLIENT_SECRET) pára o arranque. A mensagem
    nomeia a regra e a causa -- que nunca leva um valor.
    """
    chaves = ("CREDITO_IA", "SHOPIFY_CLIENT_SECRET")
    ficheiro = (os.environ.get("ENV_FILE") or "").strip()
    valores: dict[str, str | None]
    if ficheiro:
        # SÓ o ENV_FILE decide (é o único sítio que o sincronizador lê, e a
        # decisão aprovada ativa o crédito aí e em mais lado nenhum): uma chave
        # no ambiente do processo mas fora do ficheiro não liga o crédito.
        do_ficheiro = ler_ambiente(Path(ficheiro))
        valores = {k: do_ficheiro[k] for k in chaves if k in do_ficheiro}
    else:
        # Sem ENV_FILE não há onde o sincronizador leia o modo: o crédito não
        # se pode ligar só pelo ambiente do processo. A chave presente é
        # ambígua e pára o arranque.
        valores = {}
        if "CREDITO_IA" in os.environ:
            sys.exit(
                "Configuração do crédito de IA ambígua: CREDITO_IA fora do ENV_FILE.\n"
                "Regra: CREDITO_IA=ativo, exatamente, no ENV_FILE da loja e só numa "
                "loja sem SHOPIFY_CLIENT_SECRET; sem a chave o crédito fica desligado."
            )
    modo, causa = credito.modo_credito(valores)
    if modo is None:
        sys.exit(
            f"Configuração do crédito de IA ambígua: {causa}.\n"
            "Regra: CREDITO_IA=ativo, exatamente, e só numa loja sem "
            "SHOPIFY_CLIENT_SECRET; sem a chave o crédito fica desligado."
        )
    return modo


# O que fica no lugar de um segredo dispensado. Não é vazio de propósito: uma
# string vazia dá um 401 sem explicação se alguém a usar por engano, e este
# aparece inteiro na mensagem de erro a dizer o que aconteceu. O ".invalid" é
# TLD reservado -- a caixa nunca casa com um domínio a sério.
NAO_PEDIDO = "nao-pedido-por-ferramenta-local"
CAIXA_NAO_PEDIDA = f"{NAO_PEDIDO}@ferramenta-local.invalid"


# Onde vivem as lojas. Não há loja por omissão, de propósito: ver
# pasta_da_loja() abaixo.
LOJAS = Path("lojas")

# Onde vive o estado de runtime, uma subpasta por loja. Nunca versionada.
ESTADO = Path("estado")


# ─────────────────────────────────────────────────────────────────────────────
# O nome técnico de uma loja
# ─────────────────────────────────────────────────────────────────────────────
#
# O nome da pasta não é um nome comercial: é um identificador técnico que
# aparece no nome de uma unidade do systemd (`assistente@%i.service`), num
# caminho de ficheiro, num comando remoto por `ssh` e numa linha de tabela. Um
# nome com um espaço lá dentro não é um nome difícil -- é um nome que parte
# essas quatro coisas, cada uma à sua maneira e nenhuma delas de forma óbvia.
#
# O nome comercial -- "A Minha Loja, Lda." -- é outra coisa, vive no `[loja]
# nome` do loja.toml e entra no prompt. O slug é o que a máquina usa:
# `a-minha-loja`. Confundi-los põe uma vírgula no nome de uma unidade.
SLUG_TECNICO = re.compile(r"[a-z0-9][a-z0-9._-]{0,30}[a-z0-9]")

# O que nunca pode aparecer num nome, venha ele de onde vier. É deliberadamente
# mais permissivo do que o slug: uma instalação que já corre há meses com um
# nome fora da regra não pode deixar de arrancar por causa desta ronda --
# renomear uma loja move estado e tem procedimento próprio. O que se recusa
# aqui é só o que é de facto perigoso num caminho, numa shell ou numa unidade.
_CARACTERES_PROIBIDOS = set(
    " " + chr(9) + chr(10) + chr(13) + chr(34) + chr(39) + chr(96)
    + "$;&|<>()[]{}*?!%" + chr(92) + "/"
)


def slug_valido(nome: str) -> bool:
    """A regra dos nomes novos, sem levantar nada."""
    return bool(nome) and SLUG_TECNICO.fullmatch(nome) is not None


def confirmar_slug(nome: str, onde: str = "a loja") -> str:
    """A regra aplicada onde um nome **novo** é escolhido: ao criar uma loja,
    ao instalar uma no servidor. Um nome escolhido hoje não tem razão nenhuma
    para ser difícil amanhã."""
    if slug_valido(nome):
        return nome
    sys.exit(
        f"{onde}: {nome!r} não serve como nome técnico.\n"
        "Minúsculas, dígitos, '-', '_' e '.', a começar e acabar em letra ou "
        "dígito, até 32 caracteres. Ex.: ceramica-do-norte\n"
        "O nome comercial da loja é outra coisa, e vive no [loja] nome do "
        "loja.toml."
    )


def confirmar_nome_utilizavel(nome: str) -> str:
    """O mínimo, aplicado ao que já existe: nada que parta um caminho, uma
    shell ou uma unidade do systemd."""
    # "." e ".." não têm caracteres proibidos e são os piores de todos: a pasta
    # de estado é `estado/<nome>`, e `estado/..` é a raiz do projeto.
    if nome in (".", ".."):
        sys.exit(f"O nome de loja {nome!r} aponta para fora da pasta de estado.")
    mau = sorted(_CARACTERES_PROIBIDOS & set(nome))
    if not nome or mau or nome.startswith("-"):
        sys.exit(
            f"O nome de loja {nome!r} não é utilizável: "
            + (f"tem {mau!r}" if mau else "começa por '-'" if nome else "está vazio")
            + ".\nEle vai para um caminho, para uma unidade do systemd e para "
            "um comando remoto. Ver docs: renomear uma loja."
        )
    return nome


def pasta_da_loja() -> Path:
    """A pasta da loja a servir, lida do LOJA_DIR. Sem omissão nenhuma.

    Isto era `Path("loja")` codificado aqui, e foi a coisa mais perigosa do
    template: uma instalação que se esquecesse da variável não falhava --
    servia a loja que estivesse nessa pasta, com a base de conhecimento e a
    assinatura dela. Uma loja nova herdava a anterior em silêncio, e o
    primeiro sinal era um cliente a receber um email assinado com o nome de
    outra empresa.

    Uma variável obrigatória troca essa falha silenciosa por uma falha no
    arranque, que é a única altura em que ninguém sofre com ela.
    """
    valor = (os.environ.get("LOJA_DIR") or "").strip()
    if not valor:
        sys.exit(
            "Falta LOJA_DIR no .env -- não há loja por omissão.\n"
            f"Lojas disponíveis: {_lojas_conhecidas() or '(nenhuma em lojas/)'}\n"
            "Ex.: LOJA_DIR=lojas/a-sua-loja"
        )
    pasta = Path(valor)
    if not pasta.is_dir():
        sys.exit(f"LOJA_DIR aponta para {pasta}, que não é uma pasta.")
    # Só o mínimo, e não o slug inteiro: uma instalação que já corre com um
    # nome fora da regra não pode deixar de arrancar por causa desta
    # verificação. Ver confirmar_nome_utilizavel().
    confirmar_nome_utilizavel(pasta.name)
    return pasta


def _lojas_conhecidas() -> str:
    if not LOJAS.is_dir():
        return ""
    return ", ".join(
        sorted(str(p) for p in LOJAS.iterdir() if (p / "loja.toml").is_file())
    )


def pasta_de_estado(raiz: Path, criar: bool = True) -> Path:
    """A pasta de estado desta loja: base de dados, cópias, logs.

    Duas pastas e não uma, de propósito:

        lojas/<nome>/    configuração. Versionada, lida e revista por pessoas.
        estado/<nome>/   estado. Escrito pela máquina, nunca versionado.

    Misturar as duas foi como uma única `assistente.db` na raiz passou
    despercebida: era estado de instalação com cara de ficheiro do projeto, e
    duas lojas na mesma máquina escreviam as duas para lá. Partilhavam o
    cursor -- uma chave só, `meta.chave = 'cursor'` -- e a loja cuja passagem
    corresse primeiro empurrava a outra para diante, que passava a saltar
    emails sem nada o assinalar.

    O nome vem da pasta da loja: LOJA_DIR=lojas/x dá estado/x. Não há nome de
    base de dados para acertar à mão, e por isso não há forma de o acertar
    mal.

    `criar=False` devolve o caminho e não toca no disco. É o que uma ferramenta
    de observação precisa: o situacao.py corre para dizer como está uma loja, e
    uma ferramenta que cria a pasta que está a observar responde a uma pergunta
    que ela própria mudou. A marca de dono continua a ser confirmada quando já
    existe -- lê-la não é escrever nada.
    """
    pasta = ESTADO / raiz.name
    if criar:
        # Durável: a entrada que liga a pasta nova ao pai só sobrevive a um
        # ciclo de energia depois do fsync da cadeia (HIGH 3 da revisão 3 do
        # M2-C). Num retry em que já existe, a mesma sincronização re-prova o
        # que a tentativa anterior pode não ter confirmado.
        criar_diretorio(pasta)
    _confirmar_dono(pasta, raiz, criar)
    return pasta


def _confirmar_dono(pasta: Path, raiz: Path, criar: bool = True) -> None:
    """Uma pasta de estado pertence a uma loja e a mais nenhuma.

    O nome da pasta de estado vem do último segmento do LOJA_DIR, e dois
    caminhos diferentes podem acabar no mesmo segmento (lojas/x e
    outra-pasta/x). Sem esta marca, essas duas lojas voltavam a partilhar o
    cursor -- exatamente o problema que a separação existe para resolver, com
    a agravante de já não se ver a olho.

    A marca é publicada atomicamente (temp exclusivo + fsync + rename +
    fsync do diretório, nucleo/ficheiros.py): um crash nunca deixa um
    loja.txt a meio, que a escrita antiga permitia — e o retry lia-o como
    «outro dono», recusando a própria loja (HIGH 4 da revisão 3 do M2-C).
    Como a escrita é atómica, o ficheiro canónico ou não existe, ou contém
    um dono COMPLETO — e por isso a leitura não infere nada:

    - conteúdo == dono EXATO: a marca é nossa. Com licença de escrita, a
      durabilidade é re-provada (fsync do ficheiro e da pasta) antes de
      confirmar — uma corrida anterior pode ter publicado sem o fsync final;
    - qualquer outro conteúdo — outro caminho, vazio, prefixo (nosso ou
      alheio), superstring, bytes ilegíveis: FAIL-CLOSED, sem tocar no
      ficheiro. Um prefixo é ambíguo por construção: não se distingue um
      truncamento nosso de um dono válido que por acaso é prefixo
      (`lojas/loja-x` é prefixo de `lojas/loja-x/loja-x`, e ambos mapeiam
      para `estado/loja-x`). Sem prova inequívoca de posse, reinterpretar
      seria roubar ownership (HIGH 2 da revisão 4 do M2-C). Estados
      ambíguos exigem intervenção humana explícita.

    A representação canónica é única — o caminho relativo tal como foi dado
    (LOJA_DIR), separadores normalizados para `/`, UTF-8, exatamente um `\\n`
    no fim — e são esses MESMOS bytes que se escrevem e que se comparam com
    os bytes lidos, sem transformação nenhuma. Sem strip, startswith,
    prefixos, substrings, basenames nem normalização de whitespace, newlines
    ou CR: ` lojas/x\\n` e `lojas/x\\t\\n` não são `lojas/x\\n`, e aceitá-los
    deixava outra LOJA_DIR reclamar a pasta (HIGH da revisão 5 do M2-C).

    Uma única exceção histórica, também byte a byte: `dono + \\r\\n`, que é
    o que o writer antigo (`write_text(dono + "\\n")`, em modo texto)
    produzia em Windows. É aceite tal como está — nunca reescrita nem
    convertida em LF — e só se escreve LF. Qualquer outra sequência de bytes
    é recusada. Decisão humana de João Carvalho, 2026-09-28 (M2-C fix pass 5).
    """
    marca = pasta / "loja.txt"
    dono = str(raiz).replace("\\", "/")
    esperado = dono.encode("utf-8") + b"\n"
    esperado_crlf_legado = dono.encode("utf-8") + b"\r\n"
    if not marca.is_file():
        if criar:
            escrever_atomico(marca, esperado)
        # Sem marca e sem licença para escrever não há nada a confirmar: a
        # pasta ainda não é de ninguém.
        return
    anterior = marca.read_bytes()
    if anterior == esperado or anterior == esperado_crlf_legado:
        if criar:
            sincronizar_ficheiro(marca)
        return
    # Os bytes em repr, não descodificados: a divergência pode ser só um
    # espaço ou um \r, e a mensagem tem de a mostrar a quem a vai resolver.
    sys.exit(
        f"A pasta de estado {pasta} tem a marca de dono {anterior!r}, que não "
        f"é exatamente {esperado!r} (a da {dono}).\n"
        "Duas lojas com o mesmo nome de pasta partilhariam o cursor, e uma "
        "delas passaria a saltar emails sem aviso.\n"
        "Dê nomes de pasta diferentes às duas lojas, ou defina DB_FILE "
        "explicitamente para uma delas."
    )


# As chaves que este módulo pôs no ambiente a partir de um ficheiro. Não é
# cache: é o que permite desfazer a leitura anterior sem tocar no que o
# processo trouxe de fora (uma unidade do systemd, uma variável na linha de
# comandos, o ambiente de um teste).
#
# Global do processo, como o nome da loja no log e pela mesma razão: o
# ambiente é global, e uma lista do que se lhe fez tem de viver ao lado dele.
_INJETADAS: set[str] = set()


def _esquecer_o_que_foi_injetado() -> None:
    """Desfaz a leitura anterior deste processo. Nada mais."""
    for chave in _INJETADAS:
        os.environ.pop(chave, None)
    _INJETADAS.clear()


def carregar_ambiente() -> None:
    """De onde vêm os segredos desta instalação.

    Sem `ENV_FILE`, é o `.env` da pasta do projeto, como sempre foi. Uma
    instalação existente não muda nada.

    Com `ENV_FILE`, é esse ficheiro e **mais nenhum** -- e é essa a parte que
    interessa. O `.env` é por pasta de instalação, não por loja: duas lojas no
    mesmo servidor partilhavam-no, e partilhar um ficheiro de segredos entre
    dois clientes não é uma inconveniência, é a falha que a separação de estado
    já tinha resolvido do lado dos dados e que continuava aberta do lado das
    credenciais.

    Pior do que partilhar seria misturar: se este ficheiro carregasse os dois,
    uma variável que faltasse no ficheiro da loja B era silenciosamente
    preenchida pelo valor da loja A -- a `SHOPIFY_STORE` de um cliente a
    responder pela do outro, sem nada o assinalar. Por isso é um ou outro,
    nunca os dois.

    Um `ENV_FILE` que aponte para um ficheiro que não existe **pára o
    arranque**. A alternativa era cair no `.env` da pasta, que é exatamente a
    mistura que isto existe para impedir, e no pior momento possível: quando
    alguém se enganou no caminho.

    **Uma segunda leitura esquece a primeira.** Carregar a loja A e depois a
    loja B no mesmo processo deixava a B com o que a A tinha trazido: o
    `load_dotenv` não sobrepõe o que já está no ambiente, e o que já lá estava
    era da A. A `MAILBOX`, a `SHOPIFY_STORE`, o `DB_FILE` -- tudo o que o
    ficheiro da B não declarasse ficava a ser da A, e o valor continua
    plausível. É a mesma falha que o ENV_FILE veio fechar entre ficheiros, a
    acontecer entre leituras.

    O que **não** é esquecido é o que o processo definiu: uma unidade do
    systemd que passe `LOJA_DIR=` continua a ganhar ao ficheiro. Só se apaga o
    que foi este módulo a injetar, e é por isso que se guarda a lista.
    """
    _esquecer_o_que_foi_injetado()

    caminho = (os.environ.get("ENV_FILE") or "").strip()
    if caminho:
        if not Path(caminho).is_file():
            sys.exit(
                f"ENV_FILE aponta para {caminho}, que não existe.\n"
                "Não se carrega o .env da pasta em substituição: num servidor "
                "com mais do que uma loja, isso dava a esta loja os segredos de "
                "outra."
            )
    else:
        # O mesmo ficheiro que o load_dotenv() sem argumentos encontraria: sobe
        # a partir deste módulo até achar um .env. Pede-se o caminho em vez de
        # o deixar implícito porque é preciso saber que chaves ele traz.
        caminho = find_dotenv(usecwd=False)
        if not caminho:
            return

    # Duas passagens pelo ficheiro, e é o preço de saber o que se injetou: a
    # primeira lê (sem tocar no ambiente) para descobrir que chaves são novas,
    # a segunda injeta. O load_dotenv continua a ser quem injeta, e continua a
    # não sobrepor -- a precedência não muda.
    valores = dotenv_values(caminho, encoding="utf-8")
    candidatas = {
        chave for chave, valor in valores.items()
        if valor is not None and chave not in os.environ and chave != "ENV_FILE"
    }
    load_dotenv(caminho)
    # Só entra na lista o que **ficou mesmo** no ambiente. A diferença importa:
    # esta lista dá licença para apagar, e uma chave apagada por engano é uma
    # variável que o processo tinha e deixou de ter.
    _INJETADAS.update(chave for chave in candidatas if chave in os.environ)


def carregar_loja(caminho: Path) -> dict:
    """O que a loja é e diz. Ausente, é erro -- não é omissão.

    A divisão entre isto e o .env é semântica, não técnica: o .env guarda
    segredos e ambiente da *instalação*, e muda de máquina para máquina; o
    loja.toml guarda o que a loja é, e é o artefacto que se copia para
    criar uma loja nova. Por isso este é versionado e o outro nunca.

    Devolver {} quando o ficheiro não existia deixava o código cair nas
    suas próprias omissões -- um assistente que arranca, decide e escreve a
    clientes com o nome, o prazo de devolução e o limiar de urgência de
    ninguém. Um assistente que não arranca é preferível a um que inventa a
    loja que serve.

    tomllib é da biblioteca padrão desde o 3.11 -- zero dependências novas.
    """
    if not caminho.is_file():
        sys.exit(f"Não encontrei o {caminho}. Uma loja sem loja.toml não é uma loja.")
    with caminho.open("rb") as f:
        return tomllib.load(f)


def carregar_config(
    dry_run_flag: bool | None, sem_segredos: tuple[str, ...] = (),
    so_leitura: bool = False, loja_opcional: bool = False,
) -> Config:
    """A configuração desta instalação.

    `sem_segredos` nomeia o que esta ferramenta declara não precisar -- use
    as constantes acima (SO_A_BASE, SEGREDOS_DO_GRAPH, ...) em vez de
    escrever os nomes à mão. O que for dispensado deixa de ser obrigatório e
    fica com um valor reconhecível; tudo o resto continua a parar o arranque
    se faltar, que é o comportamento que se quer numa passagem a sério.

    `loja_opcional` é só para quem OBSERVA e exige `so_leitura`: uma loja
    acabada de provisionar (Fase 1, «0 · Configurada») ainda não tem
    loja.toml -- o gerador retém-no até a ficha estar completa -- e o
    sincronizar.py tem de reportar o estado real dela na mesma. Sem o
    ficheiro, os valores da loja ficam nas omissões do código, que é
    aceitável só porque quem observa não decide nem escreve a clientes; a
    passagem, que decide, continua a recusar arrancar sem ele.
    """
    if loja_opcional and not so_leitura:
        raise ValueError("loja_opcional só é permitido a quem só observa "
                         "(so_leitura=True).")
    carregar_ambiente()
    # Uma variável decide a loja; as quatro abaixo derivam dela. Continuam a
    # poder ser sobrepostas uma a uma (correr a mesma loja contra outra base
    # de conhecimento, por exemplo), mas ninguém precisa de acertar em cinco
    # variáveis para instalar uma loja -- e era acertar em quatro de cinco
    # que produzia o assistente meio-desta-loja, meio-da-anterior.
    raiz = pasta_da_loja()
    # Aqui, e não em cada entrada: toda a gente passa por este funil -- a
    # passagem, o verificar, o reprocessar, as ferramentas locais -- e nenhuma
    # delas se pode esquecer de o fazer. A partir desta linha, cada linha de
    # log diz de que loja é.
    definir_loja(raiz.name)
    # `so_leitura` para quem so observa: devolve os caminhos sem criar a
    # pasta de estado nem escrever a marca de dono. Ver pasta_de_estado().
    estado = pasta_de_estado(raiz, criar=not so_leitura)
    ficheiro_da_loja = Path(os.environ.get("LOJA_FILE", str(raiz / "loja.toml")))
    if loja_opcional and not ficheiro_da_loja.exists():
        loja: dict = {}
    else:
        loja = carregar_loja(ficheiro_da_loja)

    def da_loja(seccao: str, chave: str, omissao):
        """O .env ganha ao loja.toml, e o loja.toml ganha à omissão do código.

        Esta ordem existe para uma instalação poder sobrepor um valor sem
        editar o ficheiro que é suposto ser igual em todas as máquinas
        dessa loja.
        """
        return loja.get(seccao, {}).get(chave, omissao)

    def obrigatorio(nome: str) -> str:
        valor = (os.environ.get(nome) or "").strip()
        if valor:
            return valor
        if nome in sem_segredos:
            # Dispensado por quem chamou. O .env continua a ganhar se lá
            # estiver: uma ferramenta local corrida no servidor usa os
            # valores a sério, e só numa máquina sem .env é que cai aqui.
            return CAIXA_NAO_PEDIDA if nome == "MAILBOX" else NAO_PEDIDO
        sys.exit(f"Falta {nome} no .env")

    def ligado(nome: str, omissao: str) -> bool:
        return os.environ.get(nome, omissao).strip().lower() in {"1", "true", "yes", "sim"}

    plataforma = (os.environ.get("PLATAFORMA") or "shopify").strip().lower()
    fornecedor_ia = (
        os.environ.get("FORNECEDOR_IA") or FORNECEDOR_IA_OMISSAO
    ).strip().lower()
    fornecedor = (os.environ.get("FORNECEDOR") or "outlook").strip().lower()
    if fornecedor != "outlook":
        # Uma instalação de outro fornecedor não usa o Graph, e exigir-lhe as
        # credenciais dele era pará-la antes de ela poder dizer que lhe falta
        # o adaptador. É a mesma pergunta que uma ferramenta local faz quando
        # declara que só vai ler a base -- e uma pergunta só precisa de um
        # mecanismo, não de dois a fazerem o mesmo em sítios diferentes.
        sem_segredos = tuple(dict.fromkeys(sem_segredos + SEGREDOS_DO_GRAPH))
    if plataforma != "shopify":
        # O mesmo do lado do comércio. O SEGREDOS_DA_SHOPIFY estava definido
        # e não era usado por ninguém: a constante existia, a condição não --
        # e uma instalação de outra plataforma morria a pedir um
        # SHOPIFY_CLIENT_SECRET de uma loja que não tem.
        sem_segredos = tuple(dict.fromkeys(sem_segredos + SEGREDOS_DA_SHOPIFY))
    if fornecedor_ia != FORNECEDOR_IA_OMISSAO:
        # E a terceira, pela mesma regra: quem serve o modelo decide que
        # credencial é obrigatória. Enquanto a ANTHROPIC_API_KEY foi exigida
        # sempre, a arquitetura dizia-se agnóstica ao fornecedor e a
        # configuração contradizia-a -- um fornecedor novo nem chegava a
        # arrancar para dizer que lhe faltava o adaptador.
        sem_segredos = tuple(dict.fromkeys(sem_segredos + SEGREDOS_DA_ANTHROPIC))

    # Como a Shopify é autenticada (MRA-08). Uma regra só, explícita, decidida
    # pelo que o env da loja TEM -- nunca por uma variável de modo, que seria
    # mais um sítio para se enganar:
    #
    #   SHOPIFY_CLIENT_SECRET presente   client credentials (a Tripat3s). O env
    #                                    não leva AGENT_TOKEN nem AGENTE_URL.
    #   sem SHOPIFY_CLIENT_SECRET        control plane: o token vem de
    #                                    GET /v1/credenciais, e AGENT_TOKEN e
    #                                    AGENTE_URL válidos são obrigatórios.
    #
    # Os dois juntos são ambíguos e param o arranque: a alternativa era uma
    # precedência silenciosa, e uma loja a usar o modo que ninguém escolheu.
    # As mensagens nomeiam a regra e as variáveis, nunca um valor. Só se aplica
    # a quem precisa mesmo da credencial: uma ferramenta que dispensa o
    # SHOPIFY_CLIENT_SECRET (SO_A_BASE, outra plataforma) não a escolhe -- é o
    # caso do sincronizador, cujo env legitimamente leva o AGENT_TOKEN.
    credencial_shopify = CREDENCIAL_SHOPIFY_LOCAL
    agente_url = ""
    agent_token = ""
    if "SHOPIFY_CLIENT_SECRET" not in sem_segredos:
        regra = ("Regra: com SHOPIFY_CLIENT_SECRET a loja usa client credentials "
                 "e o env não leva AGENT_TOKEN nem AGENTE_URL; sem ele usa o "
                 "control plane e exige AGENT_TOKEN e AGENTE_URL válidos.")
        segredo_shopify = (os.environ.get("SHOPIFY_CLIENT_SECRET") or "").strip()
        token_agente = (os.environ.get("AGENT_TOKEN") or "").strip()
        url_agente = (os.environ.get("AGENTE_URL") or "").strip()
        if segredo_shopify and (token_agente or url_agente):
            sys.exit("Configuração da credencial Shopify ambígua: "
                     "SHOPIFY_CLIENT_SECRET e AGENT_TOKEN/AGENTE_URL estão "
                     f"presentes ao mesmo tempo.\n{regra}")
        if not segredo_shopify and (token_agente or url_agente):
            for nome, valor in (("AGENT_TOKEN", token_agente),
                                ("AGENTE_URL", url_agente)):
                if not valor:
                    sys.exit(f"Falta {nome} no .env: sem SHOPIFY_CLIENT_SECRET a "
                             f"loja usa o control plane e precisa dos dois.\n{regra}")
            if not token_valido(token_agente):
                sys.exit(f"AGENT_TOKEN fora da forma.\n{regra}")
            base_agente = url_utilizavel(url_agente)
            if base_agente is None:
                sys.exit(f"AGENTE_URL fora da forma.\n{regra}")
            credencial_shopify = CREDENCIAL_SHOPIFY_AGENTE
            agente_url, agent_token = base_agente, token_agente
            # O que o control plane substitui deixa de ser obrigatório. O
            # SHOPIFY_STORE continua: a resposta do control plane não traz o
            # domínio da loja.
            sem_segredos = tuple(dict.fromkeys(
                sem_segredos + ("SHOPIFY_CLIENT_ID", "SHOPIFY_CLIENT_SECRET")))
        # Nem um nem outro: modo client credentials, e é o obrigatorio() a
        # dar a mensagem de sempre ("Falta SHOPIFY_... no .env").

    # O regime não se adivinha a partir do DRY_RUN: um ensaio a sério escreve
    # rascunhos na caixa, e uma loja em produção pode passar uma semana em
    # simulação depois de uma alteração ao prompt. São duas perguntas
    # diferentes e ambas ficam gravadas.
    regime = (os.environ.get("REGIME") or "producao").strip().lower()
    if regime not in REGIMES:
        sys.exit(
            f"REGIME='{regime}' não existe. Use um de: {', '.join(REGIMES)}.\n"
            "Um valor desconhecido gravado em cada linha do registo é pior do "
            "que nenhum: não se distingue de um regime novo que alguém "
            "introduziu de propósito."
        )

    dry = ligado("DRY_RUN", "true")
    return Config(
        credito_ia=_modo_credito_da_loja(),
        api_key=obrigatorio("ANTHROPIC_API_KEY"),
        tenant_id=obrigatorio("GRAPH_TENANT_ID"),
        client_id=obrigatorio("GRAPH_CLIENT_ID"),
        client_secret=obrigatorio("GRAPH_CLIENT_SECRET"),
        shopify_store=obrigatorio("SHOPIFY_STORE"),
        shopify_client_id=obrigatorio("SHOPIFY_CLIENT_ID"),
        shopify_client_secret=obrigatorio("SHOPIFY_CLIENT_SECRET"),
        mailbox=obrigatorio("MAILBOX").lower(),
        fornecedor=fornecedor,
        plataforma=plataforma,
        fornecedor_ia=fornecedor_ia,
        regime=regime,
        id_configurado=str(da_loja("loja", "id", "")).strip(),
        credencial_shopify=credencial_shopify,
        agente_url=agente_url,
        agent_token=agent_token,
        # Sonnet 5 por omissão. A base de conhecimento cacheia nos dois modelos:
        # medido com count_tokens a 26/08/2026, são 28929 tokens no Sonnet 5
        # (mínimo 1024) e 22092 no Haiku 4.5 (mínimo 4096). A nota antiga aqui
        # dizia que no Haiku nunca chegaria a ser cacheada -- era verdade quando
        # foi escrita e deixou de ser à medida que a base de conhecimento
        # dessa loja cresceu. Os números são de uma loja concreta: meça na
        # sua antes de assumir que são iguais.
        #
        # A escolha entre os dois não é de mecânica de cache, é de qualidade: no
        # subconjunto de 23 casos delicados do eval, o Haiku manteve o recall
        # (91%) e não perdeu clientes, mas a precisão de escalação caiu de 91%
        # para 77% -- escala casos que sabia resolver. Custa ~3x menos.
        modelo=os.environ.get("MODELO", "claude-sonnet-5").strip(),
        knowledge_dir=Path(os.environ.get("KNOWLEDGE_DIR", str(raiz / "knowledge"))),
        blocklist=Path(os.environ.get("BLOCKLIST_FILE", str(raiz / "blocklist.txt"))),
        # Uma base por loja, derivada da pasta da loja. Era "assistente.db"
        # fixo: duas lojas na mesma máquina escreviam para o mesmo ficheiro e
        # partilhavam o cursor, e a que corresse depois fazia a outra saltar
        # emails em silêncio. Ver pasta_de_estado().
        db=Path(os.environ.get("DB_FILE", str(estado / "assistente.db"))),
        max_body=int(os.environ.get("MAX_BODY_CHARS", "4000")),
        # Oito mensagens cobrem os fios reais que vimos, incluindo um de 18 que
        # se arrastou 11 dias: o que interessa é o fim, não o início.
        fio_mensagens=int(os.environ.get("THREAD_MESSAGES", "8")),
        # 800 e não 400: com o bodyPreview (255 fixos) o 400 nunca chegava a
        # aplicar-se. Escolhido sobre a distribuição real de 93 mensagens --
        # a 255 cortavam-se 45%, a 800 cortam-se 6,5%, por mais ~29 tokens
        # por mensagem. Ver Graph.historico().
        fio_chars=int(os.environ.get("THREAD_CHARS", "800")),
        dry_run=dry if dry_run_flag is None else dry_run_flag,
        empresa=os.environ.get("COMPANY_NAME", da_loja("loja", "nome", "a loja")).strip(),
        # Sem omissão codificada: uma instalação que se esqueça disto assinaria
        # os emails com o nome de outra loja.
        assinatura=os.environ.get(
            "SIGNATURE", da_loja("loja", "assinatura", da_loja("loja", "nome", ""))
        ).strip(),
        cat_rascunho=os.environ.get(
            "DRAFTED_CATEGORY",
            da_loja("correio", "categoria_rascunho",
                    da_loja("outlook", "categoria_rascunho", "IA-Rascunhado")),
        ).strip(),
        cat_humano=os.environ.get(
            "ESCALATED_CATEGORY",
            da_loja("correio", "categoria_humano",
                    da_loja("outlook", "categoria_humano", "Precisa de humano")),
        ).strip(),
        # Salvaguarda: se esta linha aparecer num email enviado a um cliente,
        # ficamos a saber no próprio dia que ninguém está a rever. Esvaziar a
        # variável desliga-a, quando a revisão estiver estabelecida.
        aviso=os.environ.get(
            "DRAFT_PREFIX",
            da_loja("correio", "prefixo_rascunho",
                    da_loja("outlook", "prefixo_rascunho",
                            "--- rascunho automático · rever e apagar esta linha ---")),
        ),
        saudacao=str(da_loja("loja", "saudacao", "Olá")),
        prazo_devolucao_dias=int(da_loja("politica", "prazo_devolucao_dias", 14)),
        limiar_urgencia_eur=int(da_loja("politica", "limiar_urgencia_eur", 150)),
        frequencia_urgente=str(
            da_loja("politica", "frequencia_urgente", "cerca de duas vezes por semana")
        ),
        prompt_dir=Path(os.environ.get("PROMPT_DIR", str(raiz / "prompt"))),
        raiz=raiz,
        estado=estado,
        # Resolução de identidade por níveis. Desligada dá o comportamento
        # anterior: só encontra a encomenda com número mais email exato.
        resolver_identidade=ligado("ENABLE_ORDER_IDENTITY_RESOLUTION", "true"),
        # Rascunho de retenção nos casos escalados: o texto que quem revê pode
        # enviar enquanto trata do caso. Desligado, um caso escalado leva só a
        # marca de que precisa de humano, sem texto nenhum preparado.
        pre_rascunhos=ligado("ENABLE_PRE_DRAFTS", "true"),
        registo_compromissos=ligado("ENABLE_COMMITMENT_REGISTRY", "true"),
        # Respostas parciais: rascunhar a parte coberta de um email com vários
        # assuntos, em vez de escalar o email todo. Desligar volta ao
        # comportamento anterior, em que um assunto descoberto deitava fora a
        # resposta à parte que se sabia.
        respostas_parciais=ligado("ENABLE_PARTIAL_ANSWERS", "true"),
        # Fotografias anexadas (ex.: prova de defeito) passadas ao modelo como
        # imagem. Desligar volta ao comportamento anterior: anexos existem mas
        # nunca são vistos, como se o email não os tivesse.
        processar_imagens=ligado("ENABLE_IMAGE_ATTACHMENTS", "true"),
        # Endereço de outra caixa real do mesmo inquilino, só para
        # verificar_restricao_diaria() confirmar que a aplicação continua sem
        # lhe conseguir aceder -- a prova de que o New-ApplicationAccessPolicy
        # ainda restringe Mail.ReadWrite a esta caixa. Vazio por omissão: não
        # há um endereço genérico que sirva para qualquer instalação, isto é
        # sempre um endereço real do inquilino do cliente.
        outra_caixa_verificacao=os.environ.get("OUTRA_CAIXA_VERIFICACAO", "").strip().lower(),
    )
