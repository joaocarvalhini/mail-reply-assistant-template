// A superfície mínima de M1: o claim do convite, a lista das lojas do
// utilizador e o passo 1 do wizard. Nada mais do Dashboard V1 (§11) existe
// ainda — as superfícies seguintes têm fontes de verdade que são M2+.
//
// O encaminhamento é o pathname: `/claim` abre a troca do convite, tudo o
// resto abre a lista. Sem biblioteca de router — há duas vistas.
//
// O token do convite chega no fragmento (`/claim#<token>`) e é lido só de lá
// — `src/convite.ts` explica porquê. Daqui ele segue apenas no corpo do POST.

import { useCallback, useEffect, useState } from 'react';
import { ErroApi, listarLojas, trocarConvite, type Loja } from './api';
import { rotaDeConvite, tokenDoConvite } from './convite';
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
  const [storeId, setStoreId] = useState<string | null>(null);
  const abrir = useCallback((id: string) => setStoreId(id), []);

  if (storeId) return <WizardLoja storeId={storeId} aoVoltar={() => setStoreId(null)} />;
  if (rotaDeConvite(window.location.pathname)) {
    return <Claim token={tokenDoConvite(window.location.hash)} aoEntrar={abrir} />;
  }
  return <Lojas aoAbrir={abrir} />;
}
