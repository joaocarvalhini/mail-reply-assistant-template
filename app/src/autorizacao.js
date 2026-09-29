// Autorização do dashboard (BETA-ARCHITECTURE.md §6 e §7.1).
//
// Regras congeladas:
//   - TODA a autorização passa por membership. O Access prova identidade;
//     quem vê uma loja prova-o pela membership.
//   - Um store_id vindo do browser nunca é fonte de autorização — resolve-se
//     sempre pela membership do utilizador autenticado.
//   - Um utilizador sem membership não confirma a existência de loja nenhuma:
//     a negação é 404, indistinguível de «não existe».

import { ErroHttp } from './http.js';

// A membership do utilizador na loja, ou 404. O 404 é deliberado: devolver
// 403 confirmaria que a loja existe a quem não tem membership nenhuma.
export async function exigirMembership(db, userId, storeId) {
  const membership = await db.prepare(
    'SELECT papel FROM memberships WHERE user_id = ? AND store_id = ?',
  ).bind(userId, storeId).first();
  if (!membership) throw new ErroHttp(404, 'Loja não encontrada.');
  return membership;
}

// As lojas do utilizador. Quem não tem nenhuma recebe uma lista vazia — não
// uma lista parcial, não ids de lojas alheias.
export async function lojasDoUtilizador(db, userId) {
  const { results } = await db.prepare(
    `SELECT s.id, s.slug, s.nome, s.estado, m.papel
     FROM memberships m JOIN stores s ON s.id = m.store_id
     WHERE m.user_id = ?
     ORDER BY s.nome`,
  ).bind(userId).all();
  return results;
}
