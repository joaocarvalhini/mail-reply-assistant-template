// Passo 3 do wizard — o painel «Shopify» (BETA-ARCHITECTURE.md §11.1, MRA-07).
//
// Mostra o estado da integração que o SERVIDOR deriva e a ação que se segue
// (`src/integracao-shopify.ts`). Não há estado local de ligação, nem campo para
// a shop: a ligação começa na Shopify, que abre o «App URL» da app. Ao voltar do
// callback (`/lojas/<id>`) o painel monta de novo e lê o estado atualizado.

import { useEffect, useState } from 'react';
import { lerIntegracoes, type IntegracaoShopify } from './api';
import { vistaDaShopify } from './integracao-shopify';

export function PainelShopify({ storeId }: { storeId: string }) {
  const [integracao, setIntegracao] = useState<IntegracaoShopify | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    let vivo = true;
    lerIntegracoes(storeId)
      .then(({ shopify }) => vivo && setIntegracao(shopify))
      .catch((falha: Error) => vivo && setErro(falha.message));
    return () => { vivo = false; };
  }, [storeId]);

  if (!integracao) return erro ? <p className="erro">{erro}</p> : null;

  const vista = vistaDaShopify(integracao);

  return (
    <section className="integracao" aria-labelledby="titulo-shopify">
      <h2 id="titulo-shopify">Shopify</h2>
      <p className={vista.ligado ? 'estado feito' : 'estado por-fazer'}>{vista.frase}</p>
      {vista.desde ? (
        <p className="meta">Ligada em {new Date(vista.desde).toLocaleString('pt-PT')}.</p>
      ) : null}
      {vista.nota ? <p className="meta">{vista.nota}</p> : null}
      {vista.acao ? <p>{vista.acao}</p> : null}
    </section>
  );
}
