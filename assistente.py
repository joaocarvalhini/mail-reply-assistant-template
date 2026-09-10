#!/usr/bin/env python3
"""Mail Reply Assistant — assistente de rascunhos de apoio ao cliente.

Uma passagem: lê a caixa de apoio, decide o que fazer com cada email novo e
deixa um rascunho encadeado na pasta Rascunhos. Nunca envia nada — a aplicação
não tem sequer permissão para isso.

    python assistente.py            uma passagem e sai
    python assistente.py --dry-run  faz tudo menos escrever na caixa

Correr de 2 em 2 minutos a partir de um systemd timer ou do Agendador de
Tarefas. Não há ciclo interno nem processo permanente: um arranque limpo de dois
em dois minutos é mais robusto do que um processo que tem de sobreviver a
semanas, e o estado vive no SQLite.

    timer (2 min)
      ├─ Graph: mensagens recebidas depois do cursor
      ├─ SQLite: já processei este internetMessageId? → sim, salta
      ├─ Triagem determinística: robôs, newsletters, domínio próprio → salta
      ├─ Graph: anexos de imagem, se houver (prova de defeito)
      ├─ Claude: 1 chamada → {"acao": "rascunhar"|"escalar"|"saltar", ...}
      │    "escalar" acionável pede uma 2ª chamada, para o dossiê
      └─ "rascunhar" → Graph createReply; "escalar" → categoria para humano

Três ações, não duas. "Saltar" (não é correspondência de cliente) e "escalar"
(é um cliente cuja pergunta não sabemos responder) precisam de tratamento
diferente: o primeiro não precisa de ninguém, o segundo precisa de alguém hoje.
O volume de escalações é também a única métrica que diz se a base de
conhecimento está a chegar.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import os
import re
import sqlite3
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from io import StringIO
from pathlib import Path

import httpx
import msal
from dotenv import load_dotenv

from comercio import criar as criar_comercio  # noqa: E402
from ia import criar as criar_modelo  # noqa: E402
from correio import criar as criar_correio  # noqa: E402
from nucleo.protocolos import Correio  # noqa: E402
from correio.outlook import (  # noqa: E402
    CAMPOS_LISTA,
    GRAPH,
    LOTE,
    Graph,
    e_da_loja,
    resumir_historico,
)

from nucleo.http import _HTTP_TRANSITORIO, _com_retentativa  # noqa: E402
from nucleo.config import (  # noqa: E402
    Config,
    carregar_ambiente,
    SEGREDOS_DA_ANTHROPIC,
    SEGREDOS_DA_SHOPIFY,
    SEGREDOS_DO_GRAPH,
    SO_A_BASE,
    carregar_config,
)
from nucleo.texto import (  # noqa: E402
    LIMITE_DISCORD,
    agora,
    cortar_citacao,
    enviar_webhook,
    log,
    para_html,
    para_texto,
    partir_mensagem,
    saida_utf8,
    saudacao,
    sem_lixo_apos_assinatura,
)


from nucleo.triagem import (  # noqa: E402
    DOMINIOS_BASE,
    carregar_blocklist,
    desembrulhar_formulario_contacto,
    desembrulhar_formulario_devolucao,
    desembrulhar_formularios,
    eh_formulario_contacto,
    eh_formulario_devolucao,
    triar,
    triar_cabecalhos,
)


# ─────────────────────────────────────────────────────────────────────────────
# O prompt
# ─────────────────────────────────────────────────────────────────────────────

from nucleo.taxonomia import (  # noqa: E402
    CATEGORIAS,
    ESTADOS_COMPROMISSO,
    ETIQUETAS,
    ETIQUETA_URGENTE,
    TIPOS_COMPROMISSO,
    etiquetas,
)

from nucleo.esquemas import ESQUEMA_NUCLEO  # noqa: E402

from nucleo.prompt import (  # noqa: E402
    _NUCLEO,
    carregar_base,
    documentos_de,
    fragmentos_de,
    construir_prompt,
    montar_prompt,
)


from nucleo.registo import (  # noqa: E402
    COLUNAS_NOVAS,
    abrir_db,
    abrir_db_existente,
    abrir_db_para_leitura,
    batimento,
    casos_processados,
    compromissos_do_fio,
    consumo_de_email,
    consumo_por_ferramenta,
    contagem_de_resultados,
    contagem_por_acao,
    contar_divergencias,
    contar_por_purgar,
    contar_rascunhos_por_fechar,
    custo_dos_emails,
    copiar_base,
    corpos_gravados,
    cursor_atual,
    cursor_seguro,
    custos_por_email,
    decisoes_com_acao,
    divergencias,
    emails_processados,
    escalacoes_por_categoria,
    gravar_batimento,
    gravar_compromisso,
    gravar_cursor,
    gravar_meta,
    gravar_rascunho_id,
    gravar_resultado,
    ja_processado,
    lacunas_registadas,
    ler_meta,
    marcar_revisto,
    purgar_texto_livre,
    rascunhos_por_fechar,
    registar,
    registar_consumo,
    registar_consumo_se_houver_base,
    resultados_medidos,
    resumir_compromissos,
    ultima_chamada_ao_modelo,
    ultimo_consumo,
    ultimo_fecho_de_ciclo,
)


from comercio.shopify import (  # noqa: E402
    Correspondencia,
    Shopify,
    _normalizar,
    _opcoes,
    _sinais_de_identidade,
    emails_iguais,
    extrair_numero_encomenda,
    extrair_numeros_encomenda,
    resolver_encomenda,
    resumir_encomenda,
)












from nucleo.anexos import (  # noqa: E402
    _MAX_IMAGENS_POR_EMAIL,
    _TAMANHO_MAX_ANEXO,
    _TIPOS_IMAGEM_SUPORTADOS,
    nota_anexos_ignorados,
    selecionar_anexos_de_imagem,
)


# ─────────────────────────────────────────────────────────────────────────────
# Claude — uma chamada por email
# ─────────────────────────────────────────────────────────────────────────────

from nucleo.custo import (  # noqa: E402
    PRECOS,
    Precos,
    custo_estimado,
    precos_de,
    somar_uso,
)


from nucleo.modelo import RespostaIlegivel, decidir  # noqa: E402


from passagem import (  # noqa: E402
    FALHAS_SEGUIDAS_PARA_ALERTA,
    PASSAGENS_ENTRE_AVISOS,
    confirmar_costuras,
    deve_alertar,
    falhas_seguidas,
    main,
    processar,
    verificar_restricao_diaria,
)


if __name__ == "__main__":
    raise SystemExit(main())
