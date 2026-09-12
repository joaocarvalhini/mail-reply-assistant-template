// POST /api/onboarding — formulário pós-venda. O payload guardado é o
// canónico {contrato, respostas}: o mesmo que o download do browser produz e
// que `python criar_loja.py --importar` lê. O contrato rejeita qualquer chave
// fora dele — passwords, tokens e API keys não têm destino possível.
// Nada do corpo do pedido é escrito em logs.
import { LIMITES, erro, json, lerJson, mesmaOrigem, metodoNaoPermitido, responderErro } from '../_lib/http.js';
import { validarOnboarding } from '../_lib/validar.js';

export async function onRequestPost({ request, env }) {
  if (!mesmaOrigem(request)) return erro(403, 'Pedido fora de origem.');
  try {
    const { payload, spam } = validarOnboarding(await lerJson(request, LIMITES.onboarding));
    if (spam) return json({ accepted: true }, { estado: 202 });
    const id = crypto.randomUUID();
    await env.DB.prepare('INSERT INTO onboardings (id, created_at, estado, payload) VALUES (?, ?, ?, ?)')
      .bind(id, new Date().toISOString(), 'recebido', JSON.stringify(payload))
      .run();
    return json({ accepted: true, id }, { estado: 202 });
  } catch (falha) {
    return responderErro(falha);
  }
}

export const onRequest = () => metodoNaoPermitido();
