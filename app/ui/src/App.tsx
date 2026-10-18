// A superfície mínima de M1: o claim do convite, a lista das lojas do
// utilizador e o passo 1 do wizard. Nada mais do Dashboard V1 (§11) existe
// ainda — as superfícies seguintes têm fontes de verdade que são M2+.
//
// O encaminhamento é o pathname: `/claim` abre a troca do convite,
// `/lojas/<id>` abre o wizard dessa loja (é para onde o callback Shopify devolve
// o lojista, MRA-04), tudo o resto abre a lista. Sem biblioteca de router.
// Exceção (MRA-07): `/` com `shop` e `hmac` na query é a entrada pelo «App URL»
// da Shopify — não é navegação normal, encaminha para a instalação da loja
// (`src/entrada-shopify.ts`).
//
// O token do convite chega no fragmento (`/claim#<token>`) e é lido só de lá
// — `src/convite.ts` explica porquê. Daqui ele segue apenas no corpo do POST.

import { useCallback, useEffect, useState } from 'react';
import { ErroApi, listarLojas, trocarConvite, type Loja } from './api';
import { rotaDeConvite, tokenDoConvite } from './convite';
import { EntradaShopify } from './EntradaShopify';
import { queryDeInstalacao } from './entrada-shopify';
import { lojaDaRota } from './rota-loja';
import { WizardLoja } from './WizardLoja';

function Lojas({ aoAbrir }: { aoAbrir: (storeId: string) => void }) {
  const [lojas, setLojas] = useState<Loja[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    let vivo = true;
    listarLojas()
      .then(({ lojas: lista }) => vivo && setLojas(lista))
      .catch((falha: ErroApi) => vivo && setErro(falha.message));
    return () => { vivo = false; };
  }, []);

  if (erro) return <p className="erro">{erro}</p>;
  if (!lojas) return <p>A carregar…</p>;

  // Quem não tem membership nenhuma não vê lista, não vê ids e não confirma
  // que existe loja nenhuma (§7.1).
  if (lojas.length === 0) {
    return (
      <section>
        <h1>Sem lojas</h1>
        <p>Esta conta ainda não está ligada a nenhuma loja. Abra o link do convite que recebeu por email.</p>
      </section>
    );
  }

  return (
    <section>
      <h1>As suas lojas</h1>
      <ul className="lojas">
        {lojas.map((loja) => (
          <li key={loja.id}>
            <button type="button" className="ligacao" onClick={() => aoAbrir(loja.id)}>
              {loja.nome}
            </button>
            <span className="meta">{loja.slug} · {loja.papel}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Claim({ token, aoEntrar }: { token: string | null; aoEntrar: (storeId: string) => void }) {
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    // Link sem fragmento: não há convite nenhum para apresentar, e não se faz
    // um pedido só para ouvir isso do servidor.
    if (!token) {
      setErro('Convite em falta.');
      return;
    }
    let vivo = true;
    // O token só viaja no corpo. O fragmento nunca foi enviado ao servidor, e
    // o `replaceState` abaixo tira-o também do histórico do browser.
    trocarConvite(token)
      .then(({ loja }) => {
        if (!vivo) return;
        window.history.replaceState(null, '', '/');
        aoEntrar(loja.id);
      })
      .catch((falha: ErroApi) => vivo && setErro(falha.message));
    return () => { vivo = false; };
  }, [token, aoEntrar]);

  if (erro) {
    return (
      <section>
        <h1>Convite não aceite</h1>
        <p className="erro">{erro}</p>
        <p>Se o link é antigo, peça um convite novo a quem o enviou.</p>
      </section>
    );
  }
  return <p>A aceitar o convite…</p>;
}

export function App() {
  // A query de instalação da Shopify, lida UMA vez ao abrir: a entrada limpa-a
  // do URL, e um re-render não pode perdê-la nem voltar a lê-la.
  const [entrada] = useState<string | null>(
    () => queryDeInstalacao(window.location.pathname, window.location.search),
  );
  // A loja inicial vem do pathname (`/lojas/<id>`); a autorização continua a ser
  // do servidor, pela membership, no GET do wizard.
  const [storeId, setStoreId] = useState<string | null>(() => lojaDaRota(window.location.pathname));
  const abrir = useCallback((id: string) => setStoreId(id), []);
  const voltar = () => {
    // Sai de `/lojas/<id>`: sem isto, recarregar reabria o wizard.
    window.history.replaceState(null, '', '/');
    setStoreId(null);
  };

  if (entrada !== null) return <EntradaShopify query={entrada} />;
  if (storeId) return <WizardLoja storeId={storeId} aoVoltar={voltar} />;
  if (rotaDeConvite(window.location.pathname)) {
    return <Claim token={tokenDoConvite(window.location.hash)} aoEntrar={abrir} />;
  }
  return <Lojas aoAbrir={abrir} />;
}
