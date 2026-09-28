"""A ficha da loja: ler, escrever, guardar histórico.

Onde vive, e porquê
-------------------
`estado/<loja>/ficha.json`. A ficha tem contactos, nomes de pessoas e material
operacional, e `estado/` está inteiro fora do git — é a mesma separação que já
existe entre o que é configuração revista por pessoas (`lojas/`) e o que é
estado escrito pela máquina.

O que pode ser versionado é uma **ficha pública**, gerada à parte, só com os
campos marcados `publico` na tabela: factos de política, sem contactos, sem
nomes e sem casos de clientes. Serve de histórico em git de quando cada política
mudou, e de rede contra perda acidental.

Formato
-------
JSON, e não TOML: o `tomllib` da biblioteca padrão **só lê**. A ficha é escrita
por script três vezes (transcrição, segunda volta, cada alteração confirmada) e
tem de aguentar acentos, aspas e cardinais em texto livre — escrever TOML à mão
para isso era uma fábrica de bugs de citação, e uma dependência nova está fora
de questão.

Chaves planas com pontos, e não aninhadas: um campo alterado é uma linha de
diff, e um campo pode mudar de secção sem mudar de sítio no ficheiro. Também é
o que torna a migração futura para uma base de dados um `for` — uma linha por
campo.

O envelope de cada campo
------------------------
    valor · estado · fonte · referencia · por · em · valido_de · valido_ate

As quatro últimas herdam de `origem_padrao` quando não estão presentes. Com
perto de 150 campos, repetir "quem confirmou e quando" em todos triplicava o
ficheiro e enchia cada diff de ruído; assim um diff mostra só o que mudou mesmo.

Um campo desconhecido **não tem chave `valor`**. A ausência representa a
ausência, e não há discussão entre string vazia, `null` e chave em falta.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

import unicodedata

from admissao.campos import ESTADOS, ESTADOS_UTILIZAVEIS, POR_CHAVE, SIM_NAO
from nucleo.config import pasta_de_estado
from nucleo.ficheiros import escrever_atomico

FICHA_VERSAO = 1

# Quantas cópias da ficha se guardam. O mesmo número que o `manutencao.py`
# guarda da base de dados, pela mesma razão: chega para recuar duas semanas e
# não chega para encher o disco.
COPIAS = 14


def _agora() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _hoje() -> str:
    return date.today().isoformat()


def _confirmar_posse_disjunta(gerados: dict, adotados: list) -> None:
    """`gerados` e `adotados` são conjuntos logicamente disjuntos: um path no
    cruzamento é proveniência contraditória (o gerador diz-se dono e
    entregue aos humanos ao mesmo tempo), e não há regra segura para
    escolher um dos donos — falha-se em vez de adivinhar (HIGH 1 da revisão
    4 do M2-C). Aplicada na leitura e na gravação: estado inválido não é
    usado nem persistido. A mensagem nomeia paths intra-loja, nunca valores.
    """
    comuns = sorted(set(gerados) & set(adotados))
    if comuns:
        raise ValueError(
            "ficha com proveniência contraditória — paths simultaneamente "
            f"em gerados e adotados: {', '.join(comuns)}")


@dataclass
class Ficha:
    """As respostas de uma loja, e de onde vieram."""

    loja: str
    origem_padrao: dict[str, str] = field(default_factory=dict)
    gerados: dict[str, str] = field(default_factory=dict)
    campos: dict[str, dict] = field(default_factory=dict)
    # Ficheiros entregues aos humanos por `--adotar` (admissao/gerar.py). O
    # sha é removido de `gerados` e o path fica registado AQUI: sem esta
    # marca explícita, um rerun que encontrasse o ficheiro byte a byte igual
    # ao render não conseguiria distinguir «adotado» de «crash antes do sha
    # ser persistido» e reapropriava-se dele (HIGH 1 da revisão 3 do M2-C).
    adotados: list[str] = field(default_factory=list)

    # ── leitura ──────────────────────────────────────────────────────────
    def estado(self, chave: str) -> str:
        """O estado de um campo. Um campo que não está na ficha é desconhecido."""
        return str(self.campos.get(chave, {}).get("estado", "desconhecido"))

    def bruto(self, chave: str) -> object | None:
        return self.campos.get(chave, {}).get("valor")

    def dentro_da_validade(self, chave: str, quando: str | None = None) -> bool:
        """Um campo com validade expirada não vale como resposta.

        Nada usa isto ainda: escrito agora porque o ciclo pós-go-live vai
        precisar (uma política de campanha que termina, um prazo que muda numa
        data marcada), e porque um contrato de dados que só ganha campos
        quando são precisos ganha-os na forma errada.
        """
        env = self.campos.get(chave, {})
        agora = quando or _hoje()
        de, ate = env.get("valido_de"), env.get("valido_ate")
        if de and agora < str(de):
            return False
        if ate and agora > str(ate):
            return False
        return True

    def valor(self, chave: str) -> object | None:
        """O valor utilizável de um campo, ou None.

        É por aqui que passa a regra que mantém "desconhecido continua
        desconhecido": um campo que não esteja `indicado` ou `confirmado` não
        devolve valor nenhum, e portanto não produz um byte de output.
        """
        if self.estado(chave) not in ESTADOS_UTILIZAVEIS:
            return None
        if not self.dentro_da_validade(chave):
            return None
        return self.bruto(chave)

    def valor_de_producao(self, chave: str) -> object | None:
        """Só o que está confirmado. O `indicado` chega para pré-visualizar."""
        if self.estado(chave) != "confirmado":
            return None
        if not self.dentro_da_validade(chave):
            return None
        return self.bruto(chave)

    def utilizaveis(self) -> dict[str, object]:
        """Os valores que as condições veem."""
        return {
            chave: self.valor(chave)
            for chave in self.campos
            if self.valor(chave) is not None
        }

    def confirmados(self) -> "Ficha":
        """Uma vista da ficha com o que está confirmado, e mais nada.

        É esta que a produção usa. Um valor `indicado` chega para uma
        pré-visualização, que vive fora de `lojas/`; para escrever no que o
        assistente pode citar a um cliente tem de haver alguém que o confirmou,
        com nome e data.
        """
        return Ficha(
            loja=self.loja,
            origem_padrao=dict(self.origem_padrao),
            gerados=dict(self.gerados),
            adotados=list(self.adotados),
            campos={
                chave: dict(envelope)
                for chave, envelope in self.campos.items()
                if envelope.get("estado") in ("confirmado", "nao_aplicavel")
            },
        )

    def proveniencia(self, chave: str) -> dict[str, str]:
        """A proveniência do campo, já com as omissões da ficha aplicadas."""
        env = self.campos.get(chave, {})
        junta = dict(self.origem_padrao)
        for k in ("fonte", "referencia", "por", "em"):
            if env.get(k):
                junta[k] = str(env[k])
        return junta

    # ── escrita ──────────────────────────────────────────────────────────
    def responder(
        self,
        chave: str,
        valor: object,
        estado: str = "indicado",
        **proveniencia: str,
    ) -> None:
        """Grava uma resposta. Usado pela transcrição e pelos testes."""
        if estado not in ESTADOS:
            raise ValueError(f"estado desconhecido: {estado}")
        envelope: dict[str, object] = {"estado": estado}
        if estado != "desconhecido":
            envelope["valor"] = _canonico(chave, valor)
        for k, v in proveniencia.items():
            if v:
                envelope[k] = v
        if estado == "nao_aplicavel":
            envelope.pop("valor", None)
        self.campos[chave] = envelope

    def para_json(self) -> str:
        """Serialização determinista: a mesma ficha dá sempre os mesmos bytes."""
        corpo = {
            "ficha": FICHA_VERSAO,
            "loja": self.loja,
            "atualizada_em": _agora(),
            "origem_padrao": self.origem_padrao,
            "gerados": self.gerados,
            "adotados": sorted(self.adotados),
            "campos": self.campos,
        }
        return json.dumps(corpo, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _canonico(chave: str, valor: object) -> object:
    """"Não" e "NAO" entram na ficha como "nao".

    O formulário mostra "Sim"/"Não" ao cliente e a ficha guarda "sim"/"nao".
    Se a forma que ele lê chegasse à ficha, uma condição como
    `dev.aceita = sim` deixava de casar e a secção inteira das devoluções
    desaparecia da base sem uma mensagem de erro -- que é a pior falha que
    este sistema pode ter.
    """
    campo = POR_CHAVE.get(chave)
    if campo is None or campo.tipo != "sim_nao" or not isinstance(valor, str):
        return valor
    sem_acentos = unicodedata.normalize("NFKD", valor.strip().lower())
    sem_acentos = "".join(c for c in sem_acentos if not unicodedata.combining(c))
    return sem_acentos if sem_acentos in SIM_NAO else valor


def pasta(nome: str) -> Path:
    """A pasta de estado desta loja.

    Reutiliza o `pasta_de_estado` do núcleo em vez de inventar caminhos: é ele
    que escreve a marca de dono que impede duas lojas com o mesmo nome de pasta
    de partilharem estado.
    """
    return pasta_de_estado(Path("lojas") / nome)


def caminho(nome: str) -> Path:
    return pasta(nome) / "ficha.json"


def de_ficheiro(alvo: Path, nome: str = "") -> Ficha:
    """Lê uma ficha de um caminho qualquer -- usado pela ficha de referência."""
    dados = json.loads(alvo.read_text(encoding="utf-8"))
    gerados = dict(dados.get("gerados", {}))
    adotados = [str(p) for p in dados.get("adotados", [])]
    _confirmar_posse_disjunta(gerados, adotados)
    return Ficha(
        loja=str(dados.get("loja", nome or alvo.parent.name)),
        origem_padrao=dict(dados.get("origem_padrao", {})),
        gerados=gerados,
        campos=dict(dados.get("campos", {})),
        adotados=adotados,
    )


def carregar(nome: str) -> Ficha:
    """A ficha da loja. Se não existir, uma vazia -- não é erro."""
    alvo = caminho(nome)
    if not alvo.is_file():
        return Ficha(loja=nome)
    dados = json.loads(alvo.read_text(encoding="utf-8"))
    gerados = dict(dados.get("gerados", {}))
    # A chave é opcional: fichas gravadas antes desta versão não a têm, e
    # código antigo ignora-a ao ler fichas novas. Compatível nos dois
    # sentidos, sem migração.
    adotados = [str(p) for p in dados.get("adotados", [])]
    _confirmar_posse_disjunta(gerados, adotados)
    return Ficha(
        loja=str(dados.get("loja", nome)),
        origem_padrao=dict(dados.get("origem_padrao", {})),
        gerados=gerados,
        campos=dict(dados.get("campos", {})),
        adotados=adotados,
    )


def _diferencas(antes: dict[str, dict], depois: dict[str, dict]) -> list[dict]:
    """Uma linha por campo alterado, para o histórico."""
    linhas: list[dict] = []
    for chave in sorted(set(antes) | set(depois)):
        a, d = antes.get(chave, {}), depois.get(chave, {})
        if a == d:
            continue
        linhas.append({
            "quando": _agora(),
            "campo": chave,
            "estado_antes": a.get("estado", "desconhecido"),
            "estado_depois": d.get("estado", "desconhecido"),
            "valor_antes": a.get("valor"),
            "valor_depois": d.get("valor"),
        })
    return linhas


def gravar(ficha: Ficha, origem: str = "admissao") -> Path:
    """Grava a ficha, deixa cópia e acrescenta o histórico.

    O histórico é append-only e existe desde a primeira corrida, mesmo antes de
    haver pipeline de alterações: uma regra substituída não é um estado do
    campo, é um acontecimento, e um acontecimento sem registo não se audita
    depois. Custa trinta linhas agora e evita redesenhar o modelo mais tarde.
    """
    _confirmar_posse_disjunta(ficha.gerados, ficha.adotados)
    alvo = caminho(ficha.loja)
    antes = carregar(ficha.loja).campos if alvo.is_file() else {}

    if alvo.is_file():
        copias = pasta(ficha.loja) / "backups"
        copias.mkdir(parents=True, exist_ok=True)
        marca = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M")
        escrever_atomico(copias / f"ficha-{marca}.json", alvo.read_bytes())
        antigas = sorted(copias.glob("ficha-*.json"))
        for velha in antigas[:-COPIAS]:
            velha.unlink()

    # Atómica (temp + fsync + rename): um crash nunca publica uma ficha a
    # meio, que no arranque seguinte falharia o parse como se o ficheiro
    # estivesse corrompido por fora.
    escrever_atomico(alvo, ficha.para_json().encode("utf-8"))

    linhas = _diferencas(antes, ficha.campos)
    if linhas:
        registo = pasta(ficha.loja) / "historico.jsonl"
        with registo.open("a", encoding="utf-8") as f:
            for linha in linhas:
                f.write(json.dumps({**linha, "origem": origem}, ensure_ascii=False) + "\n")
    return alvo


def publica(ficha: Ficha) -> str:
    """A ficha sanitizada, a única parte que pode ser versionada.

    Só campos marcados `publico` na tabela: o que a loja já publica no site --
    políticas, prazos, horário de atendimento, telefone de apoio. Fora ficam os
    nomes de pessoas, os emails internos, a morada, as credenciais e os casos de
    clientes. A proveniência é reduzida à fonte e à data, que é o que dá valor
    ao histórico sem expor quem respondeu.
    """
    campos: dict[str, dict] = {}
    for chave, envelope in sorted(ficha.campos.items()):
        campo = POR_CHAVE.get(chave)
        if campo is None or not campo.publico:
            continue
        if envelope.get("estado") not in ESTADOS_UTILIZAVEIS:
            continue
        limpo = {"valor": envelope.get("valor"), "estado": envelope["estado"]}
        prov = ficha.proveniencia(chave)
        if prov.get("fonte"):
            limpo["fonte"] = prov["fonte"]
        if prov.get("em"):
            limpo["em"] = prov["em"]
        campos[chave] = limpo
    corpo = {
        "ficha_publica": FICHA_VERSAO,
        "loja": ficha.loja,
        "campos": campos,
    }
    return json.dumps(corpo, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
