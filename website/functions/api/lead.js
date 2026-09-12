// POST /api/lead — pedido de avaliação do formulário comercial. Validação
// server-side independente do browser; só o payload validado é persistido.
// Nada do corpo do pedido é escrito em logs.
import { LIMITES, erro, json, lerJson, mesmaOrigem, metodoNaoPermitido, responderErro } from '../_lib/http.js';
import { validarLead } from '../_lib/validar.js';

export async function onRequestPost({ request, env }) {
  if (!mesmaOrigem(request)) return erro(403, 'Pedido fora de origem.');
  try {
    const { lead, spam } = validarLead(await lerJson(request, LIMITES.lead));
    // Honeypot preenchido: finge-se o sucesso e nada é guardado.
    if (spam) return json({ accepted: true }, { estado: 202 });
    const id = crypto.randomUUID();
    await env.DB.prepare('INSERT INTO leads (id, created_at, estado, payload) VALUES (?, ?, ?, ?)')
      .bind(id, new Date().toISOString(), 'novo', JSON.stringify(lead))
      .run();
    return json({ accepted: true, id }, { estado: 202 });
  } catch (falha) {
    return responderErro(falha);
  }
}

export const onRequest = () => metodoNaoPermitido();
