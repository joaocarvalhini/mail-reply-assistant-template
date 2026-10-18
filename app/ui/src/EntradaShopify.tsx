// A entrada pelo «App URL» da Shopify (MRA-07; a lógica está em
// `src/entrada-shopify.ts`).
//
// O lojista chegou a `/?shop=…&hmac=…`. Aqui a query é só reencaminhada: tira-se
// do histórico (replaceState), pedem-se as lojas do utilizador ao servidor e
// navega-se para a rota de instalação da loja com `location.replace`, para o
// `hmac` não ficar no histórico. Com várias lojas, só navega depois de o
// utilizador escolher. A query nunca é renderizada nem registada, e o único
// pedido que a leva é essa navegação de topo.

import { useEffect, useState } from 'react';
import { ErroApi, listarLojas } from './api';
import {
  MENSAGEM_SEM_LOJAS, TITULO_ESCOLHA, decidirEntrada, urlDeInstalacao,
  type DecisaoDeEntrada,
} from './entrada-shopify';

export function EntradaShopify({ query }: { query: string }) {
  const [decisao, setDecisao] = useState<DecisaoDeEntrada | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    let vivo = true;
    // A query sai do URL visível e do histórico já, antes de qualquer pedido.
    window.history.replaceState(null, '', '/');
    listarLojas()
      .then(({ lojas }) => {
        if (!vivo) return;
        const proxima = decidirEntrada(lojas, query);
        if (proxima.tipo === 'redirecionar') {
          window.location.replace(proxima.url);
          return;
        }
        setDecisao(proxima);
      })
      .catch((falha: ErroApi) => vivo && setErro(falha.message));
    return () => { vivo = false; };
  }, [query]);

  if (erro) return <p className="erro">{erro}</p>;
  if (!decisao) return <p>A preparar a ligação à Shopify…</p>;

  if (decisao.tipo === 'sem-lojas') {
    return (
      <section>
        <h1>Sem lojas</h1>
        <p>{MENSAGEM_SEM_LOJAS}</p>
      </section>
    );
  }
  if (decisao.tipo === 'escolher') {
    return (
      <section>
        <h1>{TITULO_ESCOLHA}</h1>
        <ul className="lojas">
          {decisao.lojas.map((loja) => (
            <li key={loja.id}>
              <button
                type="button"
                className="ligacao"
                onClick={() => window.location.replace(urlDeInstalacao(loja.id, query))}
              >
                {loja.nome}
              </button>
            </li>
          ))}
        </ul>
      </section>
    );
  }
  // 'redirecionar': a navegação já foi pedida; enquanto o browser a faz.
  return <p>A preparar a ligação à Shopify…</p>;
}
