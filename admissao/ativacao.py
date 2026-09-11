"""A prontidão de uma loja para ser ativada — derivada, recalculada, read-only.

Porque existe
-------------
«Esta loja está pronta para ativar?» era respondida a olho: abria-se a ficha,
olhava-se para o .env, corria-se o verificar.py, e cada pessoa juntava as
peças à sua maneira. Na segunda loja real descobriu-se que uma das peças
estava partida: um .env válido da loja A passava nos checks da loja B, porque
as credenciais funcionam — só que apontam para a caixa e para a loja erradas.

O que este módulo responde
--------------------------
Uma coisa só: PRONTA PARA ATIVAR ou NÃO PRONTA, com os blockers nomeados e o
próximo passo seguro. Tudo derivado das fontes reais — a ficha, a pasta
lojas/<nome>/, os registos de adaptadores e o ficheiro de ambiente lido sem o
injetar — e nada gravado. Um `ativacao.json` seria uma segunda fonte de
verdade, e ficava velho no primeiro dia.

O que **não** faz, de propósito: não corre o verificar.py (fala com a rede e
custa cêntimos por chamada), não lê a caixa, não envia nada. Esses passos
continuam humanos e aparecem no relatório como MANUAL.

Segredos
--------
O ambiente é lido pelo `ler_ambiente` do núcleo, que não injeta nada no
processo. De um segredo reporta-se PRESENTE, VAZIO ou EM FALTA — nunca o
valor, nem em mensagens de erro, nem no relatório, nem na ficha. Os
identificadores (MAILBOX, SHOPIFY_STORE, os tenant/client ID) não são
segredos: são eles que apanham um ambiente trocado, e por isso aparecem nas
mensagens de mismatch.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from admissao import gerar as gerador
from admissao import onboarding, validacao
from admissao.ficha import Ficha
from nucleo.config import ler_ambiente

# Destes nunca se imprime o valor, em nenhuma circunstância.
SEGREDOS = (
    "ANTHROPIC_API_KEY",
    "GRAPH_CLIENT_SECRET",
    "SHOPIFY_CLIENT_SECRET",
    "ALERTA_WEBHOOK_URL",
    "PERGUNTAS_WEBHOOK_URL",
)

# A correspondência fechada entre o que a ficha diz e o adaptador que a serve.
# Um valor fora desta tabela é SEM ADAPTADOR, e não se finge o contrário. A
# admissão não pode importar o correio/comercio (a regra de camadas), por isso
# a paridade desta tabela com os registos reais é garantida por teste, no
# test_ativacao.py — como o MAPA do onboarding o é com o contrato JSON.
_CORREIO = {onboarding.CORREIO_COM_ADAPTADOR: "outlook"}
_COMERCIO = {onboarding.COMERCIO_COM_ADAPTADOR: "shopify"}

# O que o núcleo aceita como «ligado» — o mesmo conjunto do ligado() da Config.
_VERDADEIROS = ("1", "true", "yes", "sim")

# Identificadores que a coerência compara entre a ficha e o ambiente. Nenhum é
# segredo: são o que distingue a caixa e a loja de um cliente das de outro.
_COERENCIA_OUTLOOK = (
    ("tec.graph_tenant_id", "GRAPH_TENANT_ID"),
    ("tec.graph_client_id", "GRAPH_CLIENT_ID"),
)

_ESTAGIOS = {
    "rascunho": "RASCUNHO — dá para pré-visualizar, não para gerar",
    "revisto": "REVISTO — nada em falta nem contraditório",
    "pronto_dry_run": "PRONTO PARA DRY-RUN — a ficha deixa gerar",
}


def adaptador_correio(f: Ficha) -> str | None:
    """O adaptador de correio que serve esta loja, ou None — SEM ADAPTADOR.

    A tabela é fechada e tem paridade testada com o registo real: um «Gmail»
    ou um «Outro» nunca sai daqui como se tivesse integração.
    """
    return _CORREIO.get(str(f.valor("qual.fornecedor_email") or ""))


def adaptador_comercio(f: Ficha) -> str | None:
    """O adaptador de comércio que serve esta loja, ou None — SEM ADAPTADOR."""
    return _COMERCIO.get(str(f.valor("qual.plataforma") or ""))


def _nomes(chaves: list[str], limite: int = 4) -> str:
    resto = "…" if len(chaves) > limite else ""
    return ", ".join(chaves[:limite]) + resto


def _estado_var(valores: dict[str, str | None], nome: str) -> str:
    """PRESENTE, VAZIO ou EM FALTA. O valor nunca sai daqui."""
    if nome not in valores:
        return "EM FALTA"
    valor = valores[nome]
    if valor is None or not valor.strip():
        return "VAZIO"
    return "PRESENTE"


def _texto_var(valores: dict[str, str | None], nome: str) -> str:
    """O valor de um identificador não-segredo, já limpo. Nunca chamar com segredos."""
    valor = valores.get(nome)
    return "" if valor is None else valor.strip()


@dataclass
class Prontidao:
    """O resultado derivado: secções para ler, blockers, manuais, próximo passo."""

    nome: str
    estagio: str = ""
    seccoes: list[tuple[str, list[str]]] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    manual: list[str] = field(default_factory=list)
    proximo: str = ""

    @property
    def pronta(self) -> bool:
        return not self.blockers


def _ficha(f: Ficha, rel: Prontidao) -> list[str]:
    estagio, motivos = validacao.prontidao(f)
    rel.estagio = estagio
    resultados = validacao.avaliar(f)
    em_falta = [r.campo for r in resultados.values() if r.estado == "em_falta"]
    invalidos = [r for r in resultados.values() if r.estado == "invalido"]
    conflitos = validacao.contradicoes(f)
    criticos = validacao.criticos_por_confirmar(f)
    if em_falta:
        rel.blockers.append(
            f"{len(em_falta)} obrigatórios por responder: {_nomes(em_falta)}")
    for r in invalidos:
        rel.blockers.append(f"{r.campo} inválido: {r.mensagem}")
    for conflito in conflitos:
        rel.blockers.append(f"contradição: {conflito.descricao}")
    if criticos:
        rel.blockers.append(
            f"{len(criticos)} críticos por confirmar: {_nomes(criticos)}")
    linhas = [f"estágio: {_ESTAGIOS[estagio]}"]
    for motivo in motivos:
        linhas.append(f"  {motivo}")
    linhas.append(f"{len(em_falta)} obrigatórios em falta · {len(invalidos)} inválidos · "
                  f"{len(conflitos)} contradições · {len(criticos)} críticos por confirmar")
    return linhas


def _geracao(f: Ficha, rel: Prontidao) -> tuple[list[str], bool]:
    """Compara a ficha confirmada com o que está em lojas/. Nada é escrito."""
    nome = rel.nome
    destino = Path("lojas") / nome
    if rel.estagio != "pronto_dry_run":
        return [f"por avaliar — a ficha ainda não está {_ESTAGIOS['pronto_dry_run']}"], False
    ficheiros = gerador.plano(f, destino, True)
    novos = [x.relativo for x in ficheiros if x.estado in ("novo", "copiado")]
    alterados = [x.relativo for x in ficheiros if x.estado == "alterado"]
    retidos = [x.relativo for x in ficheiros if x.estado == "retido"]
    editados = [x.relativo for x in ficheiros if x.estado == "editado"]
    if novos:
        rel.blockers.append(
            f"lojas/{nome} por gerar ou incompleta: {_nomes(novos)}")
    if alterados:
        rel.blockers.append(
            f"geração desatualizada em {len(alterados)} ficheiros: {_nomes(alterados)}")
    if retidos:
        rel.blockers.append(f"retido: {_nomes(retidos)}")
    resumo = " · ".join(f"{len(g)} {rotulo}" for rotulo, g in (
        ("novos", novos), ("alterados", alterados), ("retidos", retidos),
        ("editados à mão", editados)) if g)
    linhas = [f"{len(ficheiros)} ficheiros: {resumo or 'tudo em dia'}"]
    if editados:
        linhas.append("editados à mão não bloqueiam: os humanos mandam neles")
    geracao_ok = not (novos or alterados or retidos)
    if geracao_ok:
        for relativo in ("prompt/exemplos.md", "casos.json"):
            alvo, molde = destino / relativo, gerador.MOLDE / relativo
            if alvo.is_file() and molde.is_file() and alvo.read_bytes() == molde.read_bytes():
                rel.manual.append(
                    f"{relativo} é ainda o do molde — substituir por material real desta loja")
    return linhas, geracao_ok


def _adaptadores(f: Ficha, rel: Prontidao) -> tuple[list[str], str | None, str | None]:
    corr, com = adaptador_correio(f), adaptador_comercio(f)
    linhas: list[str] = []
    for rotulo, valor, adaptador in (
        ("correio", f.valor("qual.fornecedor_email"), corr),
        ("comércio", f.valor("qual.plataforma"), com),
    ):
        if adaptador:
            linhas.append(f"{rotulo:<10} {adaptador} — adaptador registado")
        else:
            linhas.append(f"{rotulo:<10} «{valor or 'por responder'}» — SEM ADAPTADOR")
            rel.blockers.append(
                f"{rotulo} SEM ADAPTADOR: «{valor or 'por responder'}» não tem "
                "integração; a loja não pode ser ativada")
    return linhas, corr, com


def _coerencia(f: Ficha, rel: Prontidao, caminho: Path,
               corr: str | None, com: str | None) -> list[str]:
    """Coerência ficha ↔ ambiente. É aqui que um .env de outra loja morre.

    Compara só identificadores não-secretos. Os segredos ficam para o
    `_segredos`, que reporta o estado e nunca o valor.
    """
    valores = ler_ambiente(caminho)
    linhas: list[str] = []

    loja_dir = _texto_var(valores, "LOJA_DIR")
    if not loja_dir:
        rel.blockers.append("LOJA_DIR em falta no ambiente — sem ele o assistente "
                            "não sabe de que loja lê")
    elif loja_dir != f"lojas/{rel.nome}":
        rel.blockers.append(
            f"LOJA_DIR={loja_dir} não é lojas/{rel.nome} — este ambiente é de outra loja")
    else:
        linhas.append(f"LOJA_DIR      {loja_dir} — corresponde")

    for esperado, var in ((corr, "FORNECEDOR"), (com, "PLATAFORMA")):
        if esperado is None:
            continue  # o blocker já está em ADAPTADORES
        atual = _texto_var(valores, var).lower()
        if not atual:
            rel.blockers.append(f"{var} não está explícito no ambiente")
        elif atual != esperado:
            rel.blockers.append(
                f"{var}={atual} mas a ficha pede {esperado} — ambiente de outra loja?")
        else:
            linhas.append(f"{var:<13} {atual} — corresponde à ficha")

    caixa = f.valor("qual.caixa_apoio")
    mailbox = _texto_var(valores, "MAILBOX")
    if caixa and mailbox:
        if mailbox.lower() != str(caixa).lower():
            rel.blockers.append(
                f"MAILBOX do ambiente não é a caixa da ficha («{caixa}») — "
                "ambiente de outra loja?")
        else:
            linhas.append(f"MAILBOX       {mailbox} — corresponde à ficha")

    if com == "shopify":
        dominio = f.valor("tec.shopify_dominio")
        store = _texto_var(valores, "SHOPIFY_STORE")
        if dominio and store:
            if store.lower() != str(dominio).lower():
                rel.blockers.append(
                    f"SHOPIFY_STORE do ambiente não é o domínio da ficha "
                    f"(«{dominio}») — ambiente de outra loja?")
            else:
                linhas.append(f"SHOPIFY_STORE {store} — corresponde à ficha")

    if corr == "outlook":
        for chave, var in _COERENCIA_OUTLOOK:
            esperado = f.valor(chave)
            atual = _texto_var(valores, var)
            if esperado and atual and atual != str(esperado):
                rel.blockers.append(
                    f"{var} do ambiente não é o da ficha — credenciais de outro "
                    "registo?")

    dry = _texto_var(valores, "DRY_RUN").lower()
    if not dry:
        rel.blockers.append("DRY_RUN não está explícito — a primeira ativação "
                            "exige DRY_RUN=true escrito no ambiente")
    elif dry not in _VERDADEIROS:
        rel.blockers.append("DRY_RUN não está a true — nenhuma loja é ativada "
                            "diretamente em produção")

    regime = _texto_var(valores, "REGIME").lower()
    if not regime:
        rel.blockers.append("REGIME não está explícito — a omissão é producao, e "
                            "uma loja nova começa em ensaio")
    elif regime != "ensaio":
        rel.blockers.append(f"REGIME={regime} — a primeira ativação é em ensaio; "
                            "sair dele é uma decisão humana posterior")

    return linhas or ["sem identificadores comuns por verificar"]


def _segredos(rel: Prontidao, caminho: Path, corr: str | None, com: str | None) -> list[str]:
    """O estado de cada variável necessária. Os valores nunca aparecem."""
    valores = ler_ambiente(caminho)
    necessarias = ["ANTHROPIC_API_KEY", "MAILBOX"]
    if corr == "outlook":
        necessarias += ["GRAPH_TENANT_ID", "GRAPH_CLIENT_ID", "GRAPH_CLIENT_SECRET"]
    if com == "shopify":
        necessarias += ["SHOPIFY_STORE", "SHOPIFY_CLIENT_ID", "SHOPIFY_CLIENT_SECRET"]
    linhas: list[str] = []
    for var in necessarias:
        estado = _estado_var(valores, var)
        linhas.append(f"{var:<22} {estado}")
        if estado != "PRESENTE":
            rel.blockers.append(f"{var} {estado.lower()} no ambiente")
    for var in ("ALERTA_WEBHOOK_URL", "PERGUNTAS_WEBHOOK_URL"):
        estado = _estado_var(valores, var)
        linhas.append(f"{var:<22} {estado} (opcional)")
        if estado != "PRESENTE":
            rel.manual.append(f"{var} {estado.lower()} — sem canal, uma falha "
                              "agendada passa em silêncio")
    return linhas


def avaliar_loja(f: Ficha, ambiente: str = "") -> Prontidao:
    """Esta loja está pronta para ativar? Tudo derivado, nada escrito."""
    rel = Prontidao(nome=f.loja)
    rel.seccoes.append((f"FICHA (estado/{rel.nome}/ficha.json)", _ficha(f, rel)))
    geracao_linhas, geracao_ok = _geracao(f, rel)
    rel.seccoes.append((f"GERAÇÃO (lojas/{rel.nome})", geracao_linhas))
    adapt_linhas, corr, com = _adaptadores(f, rel)
    rel.seccoes.append(("ADAPTADORES", adapt_linhas))
    ambiente_linhas, caminho = _ambiente(f, rel, ambiente, corr, com)
    rel.seccoes.append((f"AMBIENTE ({caminho})", ambiente_linhas))
    if caminho.is_file():
        rel.seccoes.append(("SECRETS (só o estado — os valores nunca aparecem)",
                            _segredos(rel, caminho, corr, com)))
    rel.manual.append("a verificação real fala com a rede e não é automatizada:")
    rel.manual.append(f"  LOJA_DIR=lojas/{rel.nome} ENV_FILE={caminho} python verificar.py")
    if geracao_ok:
        rel.manual.append(f"  LOJA_DIR=lojas/{rel.nome} python eval.py --triagem")
    rel.manual.append(f"instalação no servidor, com a guarda da primeira ativação:")
    rel.manual.append(f"  sudo deploy/instalar-loja.sh {rel.nome}")
    rel.proximo = _proximo_passo(rel, caminho)
    return rel


def _ambiente(f: Ficha, rel: Prontidao, ambiente: str,
              corr: str | None, com: str | None) -> tuple[list[str], Path]:
    """Resolve o ficheiro de ambiente e corre a coerência, se ele existir."""
    explicito = ambiente or os.environ.get("ENV_FILE", "").strip()
    if explicito:
        caminho = Path(explicito)
        candidatos = [caminho]
    else:
        candidatos = [Path("env") / f"{rel.nome}.env", Path(".env")]
        caminho = next((c for c in candidatos if c.is_file()), candidatos[0])
    if not caminho.is_file():
        procurados = " nem ".join(str(c) for c in candidatos)
        rel.blockers.append(f"ambiente em falta: {procurados}")
        rel.manual.append(f"python criar_loja.py --env --loja {rel.nome}   "
                          "(impresso; os segredos são preenchidos à mão no ficheiro)")
        return [f"{caminho}: não existe"], caminho
    return _coerencia(f, rel, caminho, corr, com), caminho


def _proximo_passo(rel: Prontidao, caminho: Path) -> str:
    nome = rel.nome
    if rel.pronta:
        return (f"sudo deploy/instalar-loja.sh {nome}   (no servidor; a primeira "
                "ativação exige DRY_RUN=true e REGIME=ensaio)")
    primeiro = rel.blockers[0]
    if "por responder" in primeiro or "inválido" in primeiro or "contradição" in primeiro:
        return f"python criar_loja.py --transcrever --loja {nome}"
    if "por confirmar" in primeiro:
        return f"python criar_loja.py --confirmar --loja {nome} --por <quem> --criticos"
    if "por gerar" in primeiro or "desatualizada" in primeiro:
        return f"python criar_loja.py --gerar --loja {nome} --escrever"
    if "ambiente em falta" in primeiro:
        return f"python criar_loja.py --env --loja {nome}"
    return f"corrigir o que está acima e correr outra vez:  " \
           f"python criar_loja.py --prontidao --loja {nome}"


def texto(rel: Prontidao) -> str:
    linhas = ["", f"PRONTIDÃO DE {rel.nome}", ""]
    for titulo, corpo in rel.seccoes:
        linhas.append(titulo)
        linhas.extend(f"  {linha}" for linha in corpo)
        linhas.append("")
    linhas.append("ESTADO: PRONTA PARA ATIVAR" if rel.pronta else "ESTADO: NÃO PRONTA")
    if rel.blockers:
        linhas.extend(["", "BLOCKERS"])
        linhas.extend(f"  - {blocker}" for blocker in rel.blockers)
    if rel.manual:
        linhas.extend(["", "MANUAL (passos humanos — esta ferramenta não os automatiza)"])
        linhas.extend(f"  - {passo}" for passo in rel.manual)
    linhas.extend(["", "PRÓXIMO PASSO", f"  {rel.proximo}", ""])
    return "\n".join(linhas)
