// Auditoria append-only (BETA-ARCHITECTURE.md §3.16).
//
// Cada linha: loja, ator, ação, alvo, quando, e before/after quando fizer
// sentido. NUNCA o valor de uma credencial — o controlo é estrutural:
// antes/depois passam pela redação de src/segredos.js antes de gravar.

import { redigir } from './segredos.js';

const COLUNAS = '(id, store_id, ator, acao, alvo, antes, depois, em)';
const MARCAS = '?, ?, ?, ?, ?, ?, ?, ?';

// A statement de registo, para quem precisa de a incluir num `db.batch` com
// outras escritas. Com `guarda` (fragmento SQL booleano + `guardaArgs`), o
// INSERT é condicional — `INSERT ... SELECT ... WHERE <guarda>` — e só grava
// se a guarda se verificar DENTRO da mesma transação: é assim que o audit da
// atribuição de um provisioning job fica na mesma unidade tudo-ou-nada que a
// entrega (job + revogação + token novo), em vez de correr depois do commit,
// onde uma falha de telemetria transformaria uma entrega bem sucedida num 500
// que faria o host perder a credencial.
export function registoStatement(db, {
  storeId = null, ator, acao, alvo = null, antes = null, depois = null, agora = new Date(),
  guarda = null, guardaArgs = [],
}) {
  const valores = [
    crypto.randomUUID(), storeId, ator, acao, alvo,
    antes == null ? null : JSON.stringify(redigir(antes)),
    depois == null ? null : JSON.stringify(redigir(depois)),
    agora.toISOString(),
  ];
  const sql = guarda
    ? `INSERT INTO audit_log ${COLUNAS} SELECT ${MARCAS} WHERE ${guarda}`
    : `INSERT INTO audit_log ${COLUNAS} VALUES (${MARCAS})`;
  return db.prepare(sql).bind(...valores, ...guardaArgs);
}

export async function registar(db, campos) {
  await registoStatement(db, campos).run();
}
