"""Claude — uma chamada por email.

Camada 2. Tudo o que varia por email vai na mensagem do utilizador, nunca
no bloco de sistema: pôr lá a saudação ou a data invalidaria a cache da
base de conhecimento a cada chamada.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from nucleo.esquemas import ESQUEMA_NUCLEO
from nucleo.taxonomia import CATEGORIAS, ESTADOS_COMPROMISSO, TIPOS_COMPROMISSO
from nucleo.texto import agora, log, saudacao, sem_lixo_apos_assinatura

# Quem serviu a chamada. Hoje há um fornecedor só, e é por isso que isto é uma
# constante e não um parâmetro -- mas o nome dele tem de ficar gravado em cada
# linha do registo desde já: o custo por email é (fornecedor, modelo), e no dia
# em que houver um segundo, as linhas antigas não dizem qual foi. É o único
# dado desta ronda que não se recupera depois -- o histórico não se refaz.
FORNECEDOR = "anthropic"


def cfg_saudacao(cfg: Config) -> str:
    """A saudação da loja, com a do código como rede.

    O getattr existe porque o eval.py e os testes constroem Config sem
    passar pelo loja.toml."""
    return getattr(cfg, "saudacao", "") or saudacao()

if TYPE_CHECKING:
    from nucleo.config import Config


def decidir(
    cliente: object, cfg: Config, prompt: str, msg: dict,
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

    def _chamar(schema: dict, conteudo: str) -> dict:
        # Imagens vão sempre nas duas chamadas (núcleo e dossiê): são prova do
        # mesmo email, não fazem sentido só numa delas. Ficam na mensagem do
        # utilizador, nunca no prefixo de sistema — mudam a cada email, ao
        # contrário da base de conhecimento.
        if imagens:
            conteudo_msg: object = [
                {"type": "text", "text": conteudo},
                *(
                    {"type": "image", "source": {
                        "type": "base64", "media_type": img["media_type"], "data": img["data"],
                    }}
                    for img in imagens
                ),
            ]
        else:
            conteudo_msg = conteudo
        # Cronometra-se só a chamada, não a recolha de contexto que a
        # antecede: o que interessa saber é quanto do tempo de uma passagem é
        # o modelo, para se poder decidir se o esquema ou o max_tokens estão a
        # custar tempo. A curva de complexidade do esquema (ver a nota acima
        # de ESQUEMA_NUCLEO) foi medida à mão numa experiência isolada --
        # isto é o mesmo número, mas contínuo e em produção.
        t0 = time.monotonic()
        resposta = cliente.messages.create(  # type: ignore[attr-defined]
            model=cfg.modelo,
            # 1024 chegava para a maioria dos casos, mas um dossiê completo
            # (resumo + resposta sugerida, ambos textos livres) mais os
            # restantes campos do esquema pode ultrapassar isso em casos com
            # vários pontos -- visto em produção, 20/08/2026: a resposta
            # cortava a meio da string, sempre, nesse caso específico.
            max_tokens=2048,
            # A base de conhecimento é o prefixo de todas as chamadas e não
            # muda durante a passagem, nem entre o núcleo e o dossiê do mesmo
            # email: marcá-la para cache paga-se ao segundo uso.
            #
            # ttl="1h" e não o de 5 minutos por omissão: medido sobre os
            # timestamps reais de produção (26-30/08/2026, 171 emails), o
            # intervalo mediano entre emails que chegam ao modelo é de ~15
            # minutos. Com 5 minutos, só 25% das chamadas apanhavam a cache
            # quente e 75% reescreviam as ~29K tokens do prefixo a 1,25x; com
            # 1 hora, 89% apanham-na e só 11% escrevem, a 2x. A escrita custa
            # o dobro mas acontece 6x menos vezes. Ver docs/case-study/tripat3s/06-engineering/
            # cost-optimization.md para a medição e a aritmética.
            system=[{
                "type": "text",
                "text": prompt,
                "cache_control": {"type": "ephemeral", "ttl": "1h"},
            }],
            thinking={"type": "disabled"},
            output_config={"format": {"type": "json_schema", "schema": schema}},
            messages=[{"role": "user", "content": conteudo_msg}],
        )
        # getattr com omissão: os dublês dos testes não constroem um objeto
        # usage, e não vale a pena obrigá-los a isso só para contar tokens.
        uso["latencia_ms"] += round((time.monotonic() - t0) * 1000)
        u = getattr(resposta, "usage", None)
        uso["chamadas"] += 1
        uso["entrada"] += int(getattr(u, "input_tokens", 0) or 0)
        uso["saida"] += int(getattr(u, "output_tokens", 0) or 0)
        uso["cache_escrita"] += int(getattr(u, "cache_creation_input_tokens", 0) or 0)
        uso["cache_leitura"] += int(getattr(u, "cache_read_input_tokens", 0) or 0)

        texto = next(
            (b.text for b in resposta.content if getattr(b, "type", "") == "text"), ""
        )
        return json.loads(texto)

    dados = _chamar(ESQUEMA_NUCLEO, pedido)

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
