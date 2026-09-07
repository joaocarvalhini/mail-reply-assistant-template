"""Anexos — evidência visual (ex.: fotografia de um defeito).

Camada 2.
"""

from __future__ import annotations

# ─────────────────────────────────────────────────────────────────────────────
# Anexos — evidência visual (ex.: fotografia de um defeito)
# ─────────────────────────────────────────────────────────────────────────────

_TIPOS_IMAGEM_SUPORTADOS = {"image/jpeg", "image/png", "image/gif", "image/webp"}
# 5 MB por imagem: bem acima do que uma fotografia de telemóvel normal pesa,
# e uma margem de segurança sob o limite da própria API da Claude.
_TAMANHO_MAX_ANEXO = 5 * 1024 * 1024
# Um email de reclamação real tem no máximo uma ou duas fotos e por vezes um
# vídeo (não suportado); um limite alto serve só para nunca mandar dezenas de
# imagens para o modelo por engano.
_MAX_IMAGENS_POR_EMAIL = 4


def selecionar_anexos_de_imagem(anexos: list[dict]) -> tuple[list[dict], list[dict]]:
    """Separa os anexos do Graph em (candidatos a imagem, ignorados).

    Nunca falha: um anexo que não sirva fica só de fora, não impede os outros
    nem a decisão. "isInline" fica sempre de fora sem entrar em "ignorados" —
    é o logótipo da assinatura, não prova nenhuma que o cliente tenha
    enviado, e mencioná-lo ao modelo seria ruído.
    """
    imagens, ignorados = [], []
    for a in anexos:
        if not str(a.get("@odata.type", "")).endswith("fileAttachment"):
            continue  # itemAttachment: um email encaminhado, não uma foto
        if a.get("isInline"):
            continue
        tipo = a.get("contentType", "")
        tamanho = a.get("size") or 0
        if tipo in _TIPOS_IMAGEM_SUPORTADOS and 0 < tamanho <= _TAMANHO_MAX_ANEXO:
            imagens.append(a)
        else:
            ignorados.append(a)
    return imagens[:_MAX_IMAGENS_POR_EMAIL], ignorados


def nota_anexos_ignorados(ignorados: list[dict]) -> str:
    """Texto a acrescentar ao pedido quando há anexos que não foram vistos.

    Sem isto, um ficheiro que o cliente mandou como prova (um PDF, um vídeo,
    uma imagem grande demais) desaparecia em silêncio, e o modelo respondia
    como se não tivesse chegado nada — pior do que escalar a dizer que não
    conseguiu processar o ficheiro.

    Vídeo tem nota à parte: o sistema não vê vídeo nenhum, seja qual for o
    formato ou o tamanho -- pedir para reenviar "num formato mais comum"
    engana o cliente, porque nenhum formato de vídeo chega a ser visto.
    Visto em produção, 22/08/2026: mais do que um cliente ficou preso a
    reenviar vídeos (às vezes porque uma resposta anterior tinha pedido
    vídeo), sem nunca ser isso a resolver. A instrução certa é pedir fotos
    ou capturas de ecrã do momento exato do problema.
    """
    if not ignorados:
        return ""
    videos = [a for a in ignorados if str(a.get("contentType", "")).startswith("video/")]
    outros = [a for a in ignorados if not str(a.get("contentType", "")).startswith("video/")]
    nota = ""
    if videos:
        nota += (
            "\n\nO cliente anexou vídeo, que este sistema nunca consegue "
            "ver, seja qual for o formato -- não peças para reenviar "
            "\"noutro formato\" ou \"mais comum\" (ex.: MP4), isso não "
            "resolve nada. Em vez de vídeo, pede fotografias ou capturas de "
            "ecrã do momento exato do problema (ex.: o ecrã do telemóvel a "
            "mostrar a tentativa de ligação, ou o LED do produto no estado "
            "descrito)."
        )
    if outros:
        nomes = ", ".join(a.get("name") or "(sem nome)" for a in outros[:3])
        nota += (
            f"\n\nO cliente também anexou {len(outros)} outro(s) ficheiro(s) "
            f"que não foi possível processar automaticamente ({nomes}). "
            "Trata isto como se não tivesse chegado prova nenhuma."
        )
    return nota
