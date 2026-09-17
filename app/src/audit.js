// Auditoria append-only (BETA-ARCHITECTURE.md §3.16).
//
// Cada linha: loja, ator, ação, alvo, quando, e before/after quando fizer
// sentido. NUNCA o valor de uma credencial — o controlo é estrutural:
// antes/depois passam pela redação de src/segredos.js antes de gravar.

import { redigir } from './segredos.js';

export async function registar(db, {
  storeId = null, ator, acao, alvo = null, antes = null, depois = null, agora = new Date(),
}) {
  await db.prepare(
    `INSERT INTO audit_log (id, store_id, ator, acao, alvo, antes, depois, em)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?)`,
  ).bind(
    crypto.randomUUID(), storeId, ator, acao, alvo,
    antes == null ? null : JSON.stringify(redigir(antes)),
    depois == null ? null : JSON.stringify(redigir(depois)),
    agora.toISOString(),
  ).run();
}
