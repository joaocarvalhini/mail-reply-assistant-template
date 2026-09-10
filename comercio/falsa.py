"""Uma plataforma de comércio falsa, para testar sem rede nem loja.

Camada 3, irmã do correio/falso.py e pelas mesmas razões. Vive no pacote e
não no ficheiro de testes de propósito: é parte do que o template entrega.
Quem escrever um adaptador novo (WooCommerce, PrestaShop) testa-o contra os
mesmos testes que este passa, e quem escrever código que usa o Comercio não
precisa de uma loja a sério para o exercitar.

Esteve dentro do test_assistente.py enquanto o CorreioFalso já vivia no
pacote -- uma assimetria sem razão, que deixava metade do contrato sem
dublê utilizável de fora dos testes.

Cada método aceita um valor de retorno **ou** levanta, para os ramos de erro
serem tão fáceis de exercitar como os de sucesso. Tudo o que é chamado fica
em self.chamadas, por ordem.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

from comercio.shopify import emails_iguais

if TYPE_CHECKING:  # pragma: no cover - só para os tipos
    from nucleo.config import Config


class ShopifyFalsa:
    """Dublê da Shopify. Não há rede nos testes."""

    def __init__(self, por_numero=None, por_email=None, rebenta=False, data_entrega=None):
        self._numero = por_numero or []
        self._email = por_email or []
        self._rebenta = rebenta
        self._data_entrega = data_entrega
        self.chamadas = []
        # Só para montar URLs em código que o dublê não intercepta. O mesmo
        # papel que o base do CorreioFalso; o .invalid é TLD reservado.
        self.base = "https://loja-falsa.invalid/admin/api/2026-07"

    def link_admin(self, encomenda: dict | None) -> str:
        """O mesmo papel que o `base`: montar um endereço sem falar com
        ninguém. O .invalid é TLD reservado -- nunca resolve."""
        self.chamadas.append(("link_admin", encomenda))
        ident = (encomenda or {}).get("id")
        return f"https://loja-falsa.invalid/admin/orders/{ident}" if ident else ""

    def _obter_token(self) -> str:
        """O outro lado do transporte. O adaptador real pede um token antes
        de cada chamada; o falso não fala com ninguém, mas o método faz
        parte do contrato e o verificar.py chama-o."""
        self.chamadas.append(("_obter_token",))
        if self._rebenta:
            raise RuntimeError("Shopify 500")
        return "token-falso"

    def por_numero(self, numero):
        self.chamadas.append(("numero", numero))
        if self._rebenta:
            raise RuntimeError("Shopify 500")
        return list(self._numero)

    def por_email(self, email):
        self.chamadas.append(("email", email))
        if self._rebenta:
            raise RuntimeError("Shopify 500")
        return list(self._email)

    def encomenda(self, numero, email_remetente):
        """Modo de compatibilidade (ENABLE_ORDER_IDENTITY_RESOLUTION=false):
        espelha Shopify.encomenda() -- número mais email exato da compra,
        sobre os mesmos resultados de por_numero()."""
        self.chamadas.append(("encomenda", numero, email_remetente))
        if self._rebenta:
            raise RuntimeError("Shopify 500")
        for enc in self._numero:
            if emails_iguais(enc.get("email"), email_remetente) or emails_iguais(
                enc.get("contact_email"), email_remetente
            ):
                return enc
        return None

    def data_entrega(self, order_id, fulfillment_id):
        self.chamadas.append(("data_entrega", order_id, fulfillment_id))
        if self._rebenta:
            raise RuntimeError("Shopify 500")
        return self._data_entrega


# ─────────────────────────────────────────────────────────────────────────────
# O mesmo dublê, na forma que uma fábrica sabe construir
# ─────────────────────────────────────────────────────────────────────────────

# Irmão do correio/falso.py, e no mesmo sítio: fixtures/ da loja.
ENCOMENDAS_DE_ENSAIO = "encomendas.json"


def encomendas_de_ensaio(cfg: Config) -> list[dict]:
    """As encomendas que esta loja de ensaio conhece. [] se não houver.

    O formato é o dict cru da plataforma, tal como o protocolo Comercio
    descreve -- `name`, `email`, `financial_status`, `line_items` e o resto.
    Um campo em falta não rebenta: o prompt está escrito para não adivinhar o
    que não vem.
    """
    ficheiro = Path(cfg.raiz) / "fixtures" / ENCOMENDAS_DE_ENSAIO
    if not ficheiro.is_file():
        return []
    return list(json.loads(ficheiro.read_text(encoding="utf-8")))


class ComercioDeEnsaio(ShopifyFalsa):
    """A ShopifyFalsa ligada a uma loja, para as fábricas a poderem servir.

    Mesma tradução que o CorreioDeEnsaio faz do outro lado, e pela mesma
    razão: o dublê recebe dados por parâmetro, uma fábrica só tem `cfg`.

    As encomendas são as mesmas para a procura por número e por email: quem
    decide se a encomenda é mesmo daquela pessoa é o resolver_encomenda(), que
    é código genérico e não do adaptador -- e é isso que se quer exercitar.
    """

    def __init__(self, cfg: Config) -> None:
        encomendas = encomendas_de_ensaio(cfg)
        super().__init__(por_numero=encomendas, por_email=encomendas)
        self.cfg = cfg

