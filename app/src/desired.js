// Desired configuration em revisões (BETA-ARCHITECTURE.md §3.10).
//
// A `ficha.json` não se move para D1: aqui vive a INTENÇÃO do lojista, em
// revisões monotónicas por loja; a configuração efetiva continua a ser o que o
// pipeline do runtime aplicou e reportou. O dashboard não escreve ficheiros de
// loja.
//
// Revisões existem para não haver stale writes: a submissão carrega a revisão
// que o utilizador estava a editar e, se já não for a atual, é recusada com
// conflito. Dois separadores abertos não se sobrepõem em silêncio.
//
// A decisão é a própria statement, não uma leitura seguida de escrita: o
// INSERT só grava se `MAX(revision)` ainda for a base que o browser mandou.
// Duas submissões concorrentes sobre a mesma base — só uma passa.

import { ErroHttp } from './http.js';

// A revisão em vigor, ou null quando a loja ainda não tem configuração
// nenhuma (o caso do passo 1 acabado de abrir).
export async function revisaoAtual(db, storeId) {
  const linha = await db.prepare(
    `SELECT revision, payload, criado_por, criado_em FROM desired_config_revisions
     WHERE store_id = ? ORDER BY revision DESC LIMIT 1`,
  ).bind(storeId).first();
  if (!linha) return null;
  return { ...linha, payload: JSON.parse(linha.payload) };
}

// Grava a revisão seguinte. `baseRevision` é a revisão que o browser estava a
// editar — 0 quando ainda não existe nenhuma, e é assim que a revisão 1 nasce.
//
// O par (INSERT da revisão, UPDATE do ponteiro da loja) vai num batch
// tudo-ou-nada, e o ponteiro é recalculado a partir das revisões dentro da
// mesma transação: `stores.desired_revision` não pode ficar a apontar para uma
// revisão que não existe, nem ficar atrás da última que existe.
export async function gravarRevisao(db, { storeId, baseRevision, payload, ator, agora = new Date() }) {
  if (!Number.isSafeInteger(baseRevision) || baseRevision < 0) {
    throw new ErroHttp(400, 'Revisão base inválida.');
  }
  const revisao = baseRevision + 1;
  const [inserida] = await db.batch([
    // A revisão sai do próprio MAX() em vez de ser um literal: é o que torna
    // isto uma agregação, e é o mesmo que a statement do ledger faz. Com a
    // guarda do HAVING, MAX + 1 é exatamente `baseRevision + 1`.
    db.prepare(
      `INSERT INTO desired_config_revisions (store_id, revision, payload, criado_por, criado_em)
       SELECT ?, COALESCE(MAX(revision), 0) + 1, ?, ?, ?
       FROM desired_config_revisions WHERE store_id = ?
       HAVING COALESCE(MAX(revision), 0) = ?`,
    ).bind(storeId, JSON.stringify(payload), ator, agora.toISOString(),
      storeId, baseRevision),
    db.prepare(
      `UPDATE stores
       SET desired_revision = (SELECT COALESCE(MAX(revision), 0)
                               FROM desired_config_revisions WHERE store_id = ?)
       WHERE id = ?`,
    ).bind(storeId, storeId),
  ]);
  if (inserida.meta.changes === 0) {
    // A base já não é a atual: outra submissão passou à frente. O browser relê
    // e reaplica sobre a revisão nova — nunca se sobrepõe em silêncio.
    const atual = await revisaoAtual(db, storeId);
    throw new ErroHttp(409,
      `A configuração mudou entretanto (revisão ${atual?.revision ?? 0}). Recarregue e volte a submeter.`);
  }
  return { revision: revisao };
}
