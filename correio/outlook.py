"""Microsoft Graph — ler a caixa e criar rascunhos.

Camada 3. Este módulo é o único sítio do template que sabe o que é o
Graph. Um adaptador para outro fornecedor substitui este ficheiro e mais
nada -- ver docs/template para o que teria de fornecer.

Não existe aqui nenhum método de envio, e a ausência é deliberada: a
aplicação nunca pediu a permissão Mail.Send. Não é uma regra que alguém
possa contornar, é uma permissão que não existe.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

import httpx
import msal

from nucleo.http import _com_retentativa
from nucleo.protocolos import AcessoNegado, ErroCorreio, MensagemNaoEncontrada
from nucleo.texto import cortar_citacao, para_texto

if TYPE_CHECKING:
    from nucleo.config import Config

GRAPH = "https://graph.microsoft.com/v1.0"
LOTE = 25

# ─────────────────────────────────────────────────────────────────────────────
# Microsoft Graph
# ─────────────────────────────────────────────────────────────────────────────

CAMPOS_LISTA = (
    "id,conversationId,internetMessageId,subject,from,toRecipients,"
    "ccRecipients,receivedDateTime,categories,hasAttachments"
)



def _erro(estado: int, detalhe: str) -> ErroCorreio:
    """Traduz o estado HTTP na excepção tipada certa.

    O 404 e o 403 têm significado próprio: o primeiro acontece em
    condições normais (alguém arrumou o email entre a listagem e o
    pedido do detalhe) e o segundo é a resposta que se *quer* quando se
    sonda outra caixa. Os restantes não se distinguem uns dos outros.
    """
    if estado == 404:
        return MensagemNaoEncontrada(estado, detalhe)
    if estado == 403:
        return AcessoNegado(estado, detalhe)
    return ErroCorreio(estado, detalhe)


class Graph:
    def __init__(self, cfg: Config) -> None:
        self.base = f"{GRAPH}/users/{cfg.mailbox}"
        self.http = httpx.Client(timeout=30.0)
        self.app = msal.ConfidentialClientApplication(
            client_id=cfg.client_id,
            authority=f"https://login.microsoftonline.com/{cfg.tenant_id}",
            client_credential=cfg.client_secret,
        )

    def _token(self) -> str:
        r = self.app.acquire_token_for_client(
            scopes=["https://graph.microsoft.com/.default"]
        )
        if "access_token" not in r:
            sys.exit(f"Graph: {r.get('error_description', 'sem token')}")
        return str(r["access_token"])

    def _pedir(self, metodo: str, url: str, **kw: object) -> dict:
        fazer = lambda: self.http.request(  # noqa: E731
            metodo,
            url,
            headers={
                "Authorization": f"Bearer {self._token()}",
                "Content-Type": "application/json",
            },
            **kw,
        )
        # Só GET se repete sozinho. Um POST (createReply) ou PATCH (marcar)
        # a meio de um 5xx pode já ter sido aplicado do lado do Graph --
        # repeti-lo às cegas arrisca duplicar um rascunho. Falha imediata é
        # o comportamento mais seguro para os dois, e essas chamadas já
        # ficam isoladas por processar() (ver erro-dossie, por exemplo).
        r = _com_retentativa(fazer) if metodo == "GET" else fazer()
        if r.status_code >= 400:
            raise _erro(r.status_code, r.text[:200])
        return r.json() if r.content else {}

    def novas(self, desde: str) -> list[dict]:
        """Mensagens recebidas depois do cursor.

        Sem filtro de "não lidas", de propósito: numa caixa que está a ser
        trabalhada, o operador abre o email minutos depois de chegar, e um
        filtro de não lidas faria desaparecer precisamente os emails em que
        alguém está a trabalhar agora. O SQLite já garante que não repetimos.
        """
        dados = self._pedir(
            "GET",
            f"{self.base}/mailFolders/inbox/messages",
            params={
                "$filter": f"receivedDateTime gt {desde}",
                "$select": CAMPOS_LISTA,
                "$orderby": "receivedDateTime asc",
                "$top": str(LOTE),
            },
        )
        return [self._converter(m) for m in dados.get("value", [])]

    def detalhe(self, msg: dict, max_body: int) -> dict:
        dados = self._pedir(
            "GET",
            f"{self.base}/messages/{msg['id']}",
            params={"$select": "internetMessageHeaders,body"},
        )
        msg["cabecalhos"] = [
            (str(h.get("name", "")), str(h.get("value", "")))
            for h in dados.get("internetMessageHeaders") or []
        ]
        corpo = cortar_citacao(para_texto((dados.get("body") or {}).get("content", "")))
        msg["corpo"] = corpo[:max_body]
        return msg

    def historico(self, msg: dict, quantas: int, max_chars: int) -> list[dict]:
        """As mensagens anteriores do mesmo fio, da mais antiga para a mais nova.

        Sem isto, uma resposta como "Sabe quando envia?" chega ao modelo sozinha
        e é indecifrável — o contexto está nas mensagens de cima, e o
        cortar_citacao() deitou-as fora de propósito para poupar tokens.

        Lê o "body" e não o "bodyPreview". O bodyPreview parecia a escolha
        económica, mas o Graph corta-o em **255 caracteres fixos**, e isso
        acontecia antes de o THREAD_CHARS sequer se aplicar -- era configuração
        morta. Medido a 01/09/2026 sobre 80 mensagens reais: 78 batiam no
        limite, e **as 37 da própria loja batiam todas**. O modelo via o fio
        inteiro por uma frincha, e mensagens da loja com várias opções chegavam
        cortadas a meio da primeira.

        Custou escalações: vários casos de CONTEXTO_EM_FALTA dizem
        explicitamente "mensagem da loja cortada" ou "cliente escolheu opção 3
        de mensagem cortada".

        O cortar_citacao() é que faz o trabalho de poupança -- deita fora a
        conversa citada, que é a parte volumosa. Medido em 93 mensagens reais:
        mediana de 226 caracteres depois de limpa, p95 de 839.
        """
        # O $orderby combinado com o filtro por conversationId é recusado pelo
        # Graph com InefficientFilter. Ordena-se aqui.
        dados = self._pedir(
            "GET",
            f"{self.base}/messages",
            params={
                "$filter": f"conversationId eq '{msg['conversation_id']}'",
                "$select": "internetMessageId,from,receivedDateTime,body,hasAttachments",
                "$top": str(max(quantas * 2, 10)),
            },
        )
        anteriores = [
            m
            for m in dados.get("value", [])
            if m.get("internetMessageId") != msg["message_id"]
        ]
        anteriores.sort(key=lambda m: m.get("receivedDateTime", ""))
        return [
            {
                "de": str((m.get("from") or {}).get("emailAddress", {}).get("address", "")).lower(),
                "em": str(m.get("receivedDateTime", ""))[:16].replace("T", " "),
                # O corpo traz a citação colada a seguir ao texto novo. Sem
                # cortar, uma resposta de quatro palavras gastava o orçamento
                # todo a repetir mensagens que já estão noutras linhas do fio.
                "texto": cortar_citacao(
                    para_texto(str((m.get("body") or {}).get("content", "")))
                )[:max_chars],
                # Só se diz QUE havia anexo, não se lê o anexo. As imagens do
                # fio anterior não vão para o modelo (custam tokens e são
                # quase sempre irrelevantes), mas ignorá-las por completo
                # levou a um erro real: a 03/09/2026 a loja mandou o código
                # da encomenda num print, o cliente respondeu a seguir, e o
                # assistente ofereceu-se para "verificar internamente" uma
                # coisa que já tinha sido enviada uma mensagem antes.
                "tem_anexos": bool(m.get("hasAttachments")),
            }
            for m in anteriores[-quantas:]
        ]

    def criar_rascunho(self, message_id: str, corpo_html: str) -> str:
        dados = self._pedir(
            "POST",
            f"{self.base}/messages/{message_id}/createReply",
            json={"comment": corpo_html},
        )
        return str(dados.get("id", ""))

    def detalhe_rascunho(self, rascunho_id: str) -> dict | None:
        """O estado atual de um rascunho criado por criar_rascunho(), pelo seu
        próprio id -- não por procurar na conversa. O id mantém-se o mesmo
        quando alguém envia o rascunho (só sentDateTime passa a vir
        preenchido); só muda se a mensagem for apagada sem ter sido enviada.

        Devolve None se já não existe (apagada); levanta em qualquer outro
        erro -- só o 404 tem um significado próprio aqui."""
        try:
            return self._pedir(
                "GET", f"{self.base}/messages/{rascunho_id}",
                params={"$select": "sentDateTime,body"},
            )
        except MensagemNaoEncontrada:
            return None

    def marcar(self, msg: dict, *categorias: str) -> None:
        """Acrescenta categorias ao email, sem apagar as que já lá estão.

        Aceita várias e faz um só PATCH: além de poupar chamadas, evita um erro
        que a versão de uma categoria de cada vez tinha. Como o PATCH manda a
        lista inteira e `msg["categorias"]` não era atualizado, duas chamadas
        seguidas mandavam ambas a lista *original* mais a sua — e a segunda
        apagava a primeira. Nunca deu problema porque só se marcava uma; passou
        a dar quando se quis marcar o tipo e a urgência.
        """
        novas = [c for c in categorias if c and c not in msg["categorias"]]
        if not novas:
            return
        atualizadas = [*msg["categorias"], *novas]
        self._pedir(
            "PATCH",
            f"{self.base}/messages/{msg['id']}",
            json={"categories": atualizadas},
        )
        # Sem isto, uma chamada seguinte voltaria a partir da lista antiga.
        msg["categorias"] = atualizadas

    def anexos(self, msg: dict) -> list[dict]:
        """Metadados dos anexos, sem o conteúdo — para filtrar antes de gastar
        largura de banda a trazer um ficheiro que nem vai ser usado."""
        dados = self._pedir(
            "GET",
            f"{self.base}/messages/{msg['id']}/attachments",
            params={"$select": "id,name,contentType,size,isInline"},
        )
        return list(dados.get("value", []))

    def conteudo_anexo(self, msg: dict, anexo_id: str) -> bytes:
        """Bytes crus de um anexo. Separado de anexos() de propósito: só se
        pede depois de já se saber, pelos metadados, que vale a pena."""
        r = self.http.get(
            f"{self.base}/messages/{msg['id']}/attachments/{anexo_id}/$value",
            headers={"Authorization": f"Bearer {self._token()}"},
        )
        if r.status_code >= 400:
            raise _erro(r.status_code, f"anexo: {r.text[:200]}")
        return r.content

    # ── o que as ferramentas precisam, com nome em vez de _pedir ──────
    #
    # Estes cinco existem para nada fora deste ficheiro ter de montar um
    # URL do Graph ou um $filter. Antes de existirem, sete sítios em cinco
    # ficheiros chegavam ao _pedir por fora, e um adaptador novo teria de
    # imitar não só os métodos mas também a forma dos parâmetros do Graph.

    def por_message_id(self, message_id: str, com_link: bool = False) -> dict | None:
        """Uma mensagem pelo Message-ID de RFC 5322, em toda a caixa.

        O webLink fica fora do $select por omissão: são centenas de
        caracteres por email e só as ferramentas de diagnóstico precisam
        dele. O caminho quente lista 25 de cada vez, de dois em dois minutos.
        """
        campos = CAMPOS_LISTA + (",webLink" if com_link else "")
        dados = self._pedir(
            "GET", f"{self.base}/messages",
            params={"$filter": f"internetMessageId eq '{message_id}'",
                    "$select": campos},
        )
        valores = dados.get("value", [])
        if not valores:
            return None
        msg = self._converter(valores[0])
        if com_link:
            msg["link"] = str(valores[0].get("webLink") or "")
        return msg

    def mensagens_do_fio(self, conversation_id: str, top: int = 25,
                         com_corpo: bool = False) -> list[dict]:
        """As mensagens de uma conversa, já normalizadas.

        Sem $orderby: o Graph recusa-o combinado com o filtro por
        conversationId (InefficientFilter). Quem quiser ordem que ordene
        pelo campo "recebido".
        """
        campos = "internetMessageId,from,receivedDateTime,hasAttachments"
        if com_corpo:
            campos += ",body"
        dados = self._pedir(
            "GET", f"{self.base}/messages",
            params={"$filter": f"conversationId eq '{conversation_id}'",
                    "$select": campos, "$top": str(top)},
        )
        return [self._converter(m) for m in dados.get("value", [])]

    def listar_pasta(self, pasta: str, top: int = 100) -> list[dict]:
        """Uma pasta inteira, seguindo a paginação do Graph."""
        url = f"{self.base}/mailFolders/{pasta}/messages"
        params: dict = {"$select": CAMPOS_LISTA, "$top": str(top)}
        saida: list[dict] = []
        while url:
            dados = self._pedir("GET", url, params=params)
            saida.extend(self._converter(m) for m in dados.get("value", []))
            url = dados.get("@odata.nextLink", "")
            params = {}
        return saida

    def verificar_ligacao(self) -> None:
        """Levanta se a autenticação ou a leitura da caixa não funcionarem."""
        self._token()
        self._pedir("GET", f"{self.base}/mailFolders/inbox/messages",
                    params={"$select": "id", "$top": "1"})

    def consegue_ler_caixa(self, endereco: str) -> str:
        """Sonda outra caixa. Devolve "negado", "inexistente" ou "lido".

        "negado" é o resultado que se quer: prova que a restrição de acesso
        por aplicação está no sítio. "lido" é um alerta de segurança -- a
        aplicação leu uma caixa que não devia. "inexistente" não prova nem
        desmente nada.
        """
        try:
            self._pedir(
                "GET", f"{GRAPH}/users/{endereco}/mailFolders/inbox/messages",
                params={"$select": "id", "$top": "1"},
            )
        except AcessoNegado:
            return "negado"
        except MensagemNaoEncontrada:
            return "inexistente"
        return "lido"

    @staticmethod
    def _converter(m: dict) -> dict:
        def enderecos(lista: object) -> list[str]:
            if not isinstance(lista, list):
                return []
            return [
                str(e.get("emailAddress", {}).get("address", "")).lower()
                for e in lista
                if e.get("emailAddress", {}).get("address")
            ]

        de = (m.get("from") or {}).get("emailAddress", {})
        return {
            "id": str(m.get("id", "")),
            # A chave do registo é o Message-ID, não o id do Graph: o id tem
            # âmbito de pasta e é reatribuído quando alguém arruma o email.
            "message_id": str(m.get("internetMessageId") or m.get("id", "")),
            "conversation_id": str(m.get("conversationId", "")),
            "assunto": str(m.get("subject") or ""),
            "de": str(de.get("address") or "").lower(),
            "nome": str(de.get("name") or ""),
            "para": enderecos(m.get("toRecipients")),
            "cc": enderecos(m.get("ccRecipients")),
            "recebido": str(m.get("receivedDateTime", "")),
            "categorias": list(m.get("categories") or []),
            "cabecalhos": [],
            "corpo": "",
            "tem_anexos": bool(m.get("hasAttachments")),
        }

def e_da_loja(endereco: str, caixa: str) -> bool:
    """Distingue quem escreveu cada mensagem do fio.

    Não basta comparar com a caixa: nas mensagens enviadas pela própria loja o
    Graph devolve por vezes o nome distinto do Exchange
    ("/O=EXCHANGELABS/OU=...") em vez do endereço SMTP. Sem apanhar esse caso,
    respostas da loja apareciam ao modelo como se fossem do cliente — e o
    modelo podia atribuir ao cliente compromissos que a loja assumiu.
    """
    endereco = (endereco or "").strip().lower()
    if not endereco or "@" not in endereco:
        return True
    if endereco == caixa:
        return True
    return endereco.partition("@")[2] == caixa.partition("@")[2]

def resumir_historico(anteriores: list[dict], caixa: str) -> str:
    """Formata o fio para o prompt, dizendo quem falou em cada linha."""
    if not anteriores:
        return ""
    linhas = []
    for m in anteriores:
        quem = "LOJA" if e_da_loja(m["de"], caixa) else "CLIENTE"
        texto = " ".join(m["texto"].split())
        # O anexo em si não vai para o modelo, mas a sua existência vai: sem
        # isto, uma mensagem que era só um print aparecia no fio como texto
        # vazio ou uma linha solta, e o modelo respondia como se nada tivesse
        # sido enviado. Marca-se mesmo quando não há texto nenhum, porque é
        # aí que o silêncio engana mais.
        marca = " [levava um anexo, que não consigo ver]" if m.get("tem_anexos") else ""
        if texto or marca:
            linhas.append(f"[{m['em']}] {quem}: {texto}{marca}")
    return "\n".join(linhas)
