"""Claude — uma chamada por email.

Camada 2. Tudo o que varia por email vai na mensagem do utilizador, nunca
no bloco de sistema: pôr lá a saudação ou a data invalidaria a cache da
base de conhecimento a cada chamada.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from nucleo.esquemas import ESQUEMA_NUCLEO
from nucleo.protocolos import Modelo
from nucleo.taxonomia import CATEGORIAS, ESTADOS_COMPROMISSO, TIPOS_COMPROMISSO
from nucleo.texto import agora, log, saudacao, sem_lixo_apos_assinatura

# Teto de tokens da resposta. Vive aqui e não no adaptador: é uma decisão
# sobre o que se pede -- cabe um dossiê completo na resposta? -- e não sobre
# a forma da API de ninguém.
MAX_TOKENS = 2048


def cfg_saudacao(cfg: Config) -> str:
    """A saudação da loja, com a do código como rede.

    O getattr existe porque o eval.py e os testes constroem Config sem
    passar pelo loja.toml."""
    return getattr(cfg, "saudacao", "") or saudacao()

if TYPE_CHECKING:
    from nucleo.config import Config


class RespostaIlegivel(ValueError):
    """O modelo respondeu, a chamada foi paga, e o texto não é JSON válido.

    Existe por uma razão só: **transportar o `uso`**. O `decidir()` acumula o
    que a chamada gastou e só depois interpreta a resposta; quando a resposta
    vem truncada, o `json.loads` levantava e o gasto morria com a exceção. A
    chamada tinha saído da conta na mesma, e a fatura é mensal e agregada --
    esse custo não se recupera depois de nenhum lado.

    Herda de `ValueError` de propósito, que é o que o `json.JSONDecodeError`
    já era: todos os `except Exception` e `except ValueError` que existem
    continuam a apanhá-la exatamente como antes, e quem não souber o que ela é
    não tem de saber. Quem quiser gravar o gasto lê o `.uso`.

    **Não é uma arquitetura de erros.** É uma exceção com um atributo, no
    módulo que a levanta. Não está no `nucleo/protocolos.py` de propósito: não
    faz parte do contrato dos fornecedores -- um adaptador não a levanta nem a
    conhece.
    """

    def __init__(self, causa: Exception, uso: dict) -> None:
        self.uso = dict(uso)
        super().__init__(f"resposta ilegível do modelo: {causa}")


def decidir(
    cliente: Modelo, cfg: Config, prompt: str, msg: dict,
    dados_encomenda: str = "", historico: str = "", aviso_identidade: str = "",
    compromissos: str = "", imagens: tuple[dict, ...] = (), nota_anexos: str = "",
) -> dict:
    """Devolve a decisão do modelo. Levanta em caso de falha técnica.

    Passou de tuplo a dicionário quando a decisão ganhou categoria e lacuna:
    um tuplo de seis posições é fácil de desempacotar pela ordem errada.
    """
    # A saudação vai aqui e não no prompt de sistema: já foi "Bom dia"/"Boa
    # tarde"/"Boa noite" consoante a hora, e mudar isso ao longo do dia
    # invalidaria a cache da base de conhecimento a cada mudança -- a regra
    # atual (sempre "Olá") já não varia, mas mantém-se aqui para não haver
    # duas fontes de verdade se a regra mudar outra vez.
    pedido = f"Saudação a usar: {cfg_saudacao(cfg)}\n"
    # Sem isto o modelo não tem como calcular prazos (ex.: 14 dias desde que o
    # cliente pediu a devolução) -- só vê datas soltas no fio, sem nada para
    # comparar com "agora". Visto em produção, 20/08/2026: uma resposta
    # aprovou um adiamento sem verificar se ainda cabia no prazo.
    pedido += f"Data e hora atuais: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
    if compromissos:
        # Antes do fio: é a fonte da verdade sobre o que já foi prometido,
        # mesmo que o fio visível não o mostre.
        pedido += f"\nCompromissos já registados para este caso:\n{compromissos}\n"
    if historico:
        # Antes do email novo, para o modelo o ler já com o caso em mente.
        pedido += f"\nConversa anterior neste fio:\n{historico}\n"
    pedido += (
        f"\nEmail novo, o que tens de responder:\n"
        f"De: {msg['nome']} <{msg['de']}>\n"
        f"Assunto: {msg['assunto']}\n"
        f"Corpo:\n{msg['corpo']}"
    )
    if dados_encomenda:
        pedido += f"\n\nDados da encomenda (consultados na Shopify agora mesmo):\n{dados_encomenda}"
    if aviso_identidade:
        pedido += f"\n\nAviso sobre a identidade:\n{aviso_identidade}"
    if imagens:
        pedido += f"\n\n({len(imagens)} fotografia(s) anexada(s) a seguir.)"
    if nota_anexos:
        pedido += nota_anexos

    # Soma do que cada chamada gastou, para o registo saber o custo real deste
    # email. Sem isto não há forma de provar que uma alteração de cache ou de
    # modelo fez o que se esperava -- a fatura da Anthropic é mensal e
    # agregada, e não se consegue atribuir a nada.
    uso = {"entrada": 0, "saida": 0, "cache_escrita": 0, "cache_leitura": 0,
           "chamadas": 0, "latencia_ms": 0}

    # 1024 chegava para a maioria dos casos, mas um dossiê completo (resumo +
    # resposta sugerida, ambos textos livres) mais os restantes campos do
    # esquema pode ultrapassar isso em casos com vários pontos -- visto em
    # produção, 20/08/2026: a resposta cortava a meio da string, sempre, nesse
    # caso específico.
    texto, gasto = cliente.responder(
        sistema=prompt, texto=pedido, esquema=ESQUEMA_NUCLEO,
        max_tokens=MAX_TOKENS, imagens=imagens,
    )
    uso["chamadas"] += 1
    for chave, valor in gasto.items():
        uso[chave] = uso.get(chave, 0) + valor
    try:
        dados = json.loads(texto)
    except json.JSONDecodeError as exc:
        # A chamada foi feita e foi paga. O que falhou foi ler a resposta, e
        # sem isto o `uso` morria com a exceção -- ver RespostaIlegivel.
        raise RespostaIlegivel(exc, uso) from exc

    def _validar(valor: str, validos: tuple[str, ...], omissao: str) -> str:
        """Os enums saíram dos esquemas (ver nota acima de ESQUEMA_NUCLEO); a
        validação que faziam passa a ser feita aqui, sobre texto livre."""
        return valor if valor in validos else omissao

    resultado = {
        "acao": dados["acao"],
        "motivo": dados.get("motivo", ""),
        "corpo": sem_lixo_apos_assinatura(dados.get("corpo", ""), cfg.assinatura),
        "categoria": _validar(dados.get("categoria", ""), CATEGORIAS, "OUTRO"),
        "lacuna_tema": dados.get("lacuna_tema", ""),
        "lacuna_em_falta": dados.get("lacuna_em_falta", ""),
        # Só conta em "rascunhar": num caso escalado tudo ficou por responder,
        # e marcar isso não acrescenta nada a quem já vai olhar para o caso.
        "por_responder": (dados.get("por_responder", "")
                          if dados["acao"] == "rascunhar" else ""),
        # Texto livre validado em código, como as outras classificações: o
        # modelo pode devolver "alto", "true" ou uma frase, e etiquetas() só
        # reconhece os valores que sabe.
        "urgencia": dados.get("urgencia", ""),
        "compromisso_tipo": _validar(dados.get("compromisso_tipo", ""),
                                     TIPOS_COMPROMISSO, "nenhum"),
        "compromisso_descricao": dados.get("compromisso_descricao", ""),
        "compromisso_estado": _validar(dados.get("compromisso_estado", ""),
                                       ESTADOS_COMPROMISSO, "desconhecido"),
        "compromisso_data": dados.get("compromisso_data", ""),
    }

    # Prefixado com "_" para se distinguir dos campos que vieram do modelo:
    # este é medição do que a chamada custou, não parte da decisão.
    resultado["_uso"] = uso
    return resultado
