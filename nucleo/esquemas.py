"""O esquema JSON da resposta do modelo.

Camada 1: não importa nada do projeto. O comentário que acompanha o esquema
é o mais caro do repositório -- mapeia a curva medida entre número de
propriedades e latência, e é o que impede alguém de acrescentar um campo
sem saber o que isso custa.
"""

from __future__ import annotations

# Um único esquema com todos os campos (dossiê e compromisso incluídos) chegou
# a 19 propriedades e a API passou a responder "Grammar compilation timed out"
# de forma consistente — descoberto a meio de uma corrida do eval.py que ficava
# presa sem erro nenhum, minutos a fio. Um esquema sem esses campos resolve em
# 1-2 segundos. A correção é dividir em duas chamadas: uma pequena, sempre; uma
# maior, só para o dossiê, só quando o caso escala. O núcleo já viu 10 e 12
# propriedades funcionarem a semana toda; é só o total de ~19 que falha. (As 12
# funcionam, mas não de graça — ver a curva medida ao fundo deste comentário.)
#
# Só "acao" fica com enum estrito nos dois esquemas. Os outros campos de
# classificação eram "enum" e a soma disso também contribuiu para o esquema
# pesado; passam a "string" livre, e o Python valida e substitui por um valor
# de segurança quando o modelo devolve algo fora da lista.
#
# NÃO JUNTAR OS DOIS ESQUEMAS PARA POUPAR CACHE. Cada esquema tem a sua própria
# entrada de cache (o esquema entra no prefixo), por isso um arranque a frio de
# um caso escalado escreve as ~31K do prompt duas vezes em vez de uma — metade
# do custo de escrita do dia. É tentador uni-los para poupar isso; foi medido a
# 31/08/2026, com uma chamada real por configuração, e não dá:
#
#   11 propriedades (o núcleo atual)      5,34 s   OK
#   17 propriedades (núcleo + dossiê)    67,89 s   OK, mas acima do timeout
#   19 propriedades (controlo)          184,03 s   400 "Schema is too complex"
#
# O cliente é criado com timeout=60.0, por isso as 17 propriedades estourariam
# o timeout em *todas* as chamadas — falha total, não intermitente. As duas
# entradas de cache são o preço de manter cada chamada nos ~5 s.
#
# A curva foi mapeada a 01/09/2026, quando se pôs a hipótese de acrescentar um
# campo de urgência ao núcleo (para etiquetar os casos no Outlook). Mesma
# medição, uma chamada real por configuração, prompt de sistema mínimo para
# isolar o esquema:
#
#   11 propriedades    5,71 s    <- o núcleo de hoje
#   12 propriedades   10,69 s    cabe, com folga de 5,6x para o timeout
#   13 propriedades   12,83 s
#   14 propriedades   20,16 s
#
# Ou seja: dá para acrescentar um campo, mas **duplica a latência da chamada**
# (5,7 -> 10,7 s), e essa chamada acontece em todos os emails, não só nos que
# escalam. Não é bloqueante — a passagem tem TimeoutStartSec=600 — mas é um
# custo real, e não uma extensão gratuita. Acrescentar campos ao núcleo é uma
# decisão a tomar com estes números à frente, não por conveniência.
#
# Os tempos absolutos seriam outros com as ~33K tokens de contexto real; o que
# estes números comparam bem é o efeito do esquema, não a latência final.
# Ver docs/case-study/tripat3s/06-engineering/cost-optimization.md.
ESQUEMA_NUCLEO = {
    "type": "object",
    "properties": {
        "acao": {"type": "string", "enum": ["rascunhar", "escalar", "saltar"]},
        "motivo": {"type": "string"},
        "corpo": {"type": "string"},
        "categoria": {"type": "string"},
        # Só preenchido quando categoria é LACUNA_DE_CONHECIMENTO. Alimenta a
        # fila de lacunas: "não sei" não chega, é preciso saber o que falta.
        "lacuna_tema": {"type": "string"},
        "lacuna_em_falta": {"type": "string"},
        # Registo de compromissos: fica no núcleo porque se aplica a qualquer
        # ação, não só a escalar — um rascunho pode prometer uma substituição
        # tanto quanto um caso escalado, e tem de ficar registado nos dois.
        "compromisso_tipo": {"type": "string"},
        "compromisso_descricao": {"type": "string"},
        "compromisso_estado": {"type": "string"},
        "compromisso_data": {"type": "string"},
        # Resposta parcial: o que ficou por responder neste email. Quando vem
        # preenchido, o rascunho é criado à mesma mas o email leva também a
        # categoria de humano — não pode sair como se estivesse completo.
        "por_responder": {"type": "string"},
        # Urgência: alimenta a etiqueta no Outlook. "sim" só nos casos que não
        # podem esperar; ver a secção do prompt. Fica no núcleo e não no dossiê
        # porque a etiqueta tem de existir mesmo quando não há dossiê nenhum.
        "urgencia": {"type": "string"},
    },
    "required": ["acao", "motivo", "corpo", "categoria"],
    "additionalProperties": False,
}
