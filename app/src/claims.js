// Fundação do claim de onboarding (BETA-ARCHITECTURE.md §7.1).
//
// O claim é a ponte entre a INTAKE D1 e a conta: o convite carrega o
// onboarding_id, o lojista consome-o uma única vez depois do Access, e a
// troca claim → store + membership acontece em M1 sobre o estado que este
// módulo deixa gravado.
//
// Contrato do token: opaco, 256 bits de CSPRNG (≥128 exigidos), nunca
// derivado de email ou id; só o hash SHA-256 é persistido; one-time; expira
// em 14 dias. Expirado é indistinguível de inexistente na resposta.

import { ErroHttp } from './http.js';
import { hashDeToken } from './agente.js';

export const TTL_CLAIM_DIAS = 14;

export function gerarTokenClaim() {
  const bytes = crypto.getRandomValues(new Uint8Array(32)); // 256 bits
  return btoa(String.fromCharCode(...bytes))
    .replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

// Cria um convite. Devolve o token EM CLARO uma única vez — para o email do
// convite. Na base fica só o hash. Quem chama nunca regista o valor devolvido.
export async function criarClaim(db, { emailConvidado, onboardingId = null, agora = new Date() }) {
  const token = gerarTokenClaim();
  const id = crypto.randomUUID();
  const expiraEm = new Date(agora.getTime() + TTL_CLAIM_DIAS * 24 * 60 * 60 * 1000);
  await db.prepare(
    `INSERT INTO claims (id, token_hash, email_convidado, onboarding_id, estado, criado_em, expira_em)
     VALUES (?, ?, ?, ?, 'pendente', ?, ?)`,
  ).bind(id, await hashDeToken(token), emailConvidado.toLowerCase(), onboardingId,
    agora.toISOString(), expiraEm.toISOString()).run();
  return { id, token, expiraEm };
}

// Consome um claim de forma atómica. Não cria store nem membership — essa
// troca é M1 — mas deixa gravado quem consumiu e quando, que é o estado de
// que a troca precisa.
//
// Resultados (o mapeamento para HTTP é do caller):
//   { estado: 'consumido', claim }              primeira apresentação válida
//   { estado: 'replay', claim }                 já consumido pela MESMA identidade
//   ErroHttp 404 'Convite inválido ou expirado' inexistente, expirado, ou
//                                               consumido por outra identidade
//                                               — indistinguíveis de propósito
//   ErroHttp 403                                identidade ≠ email convidado,
//                                               sem revelar qual é o email
export async function consumirClaim(db, token, { identidade, agora = new Date() }) {
  const hash = await hashDeToken(token);
  const claim = await db.prepare(
    'SELECT * FROM claims WHERE token_hash = ?',
  ).bind(hash).first();

  const invalido = () => new ErroHttp(404, 'Convite inválido ou expirado.');
  if (!claim) throw invalido();

  if (claim.estado === 'consumido') {
    // Replay pela mesma identidade: o caller redireciona para a loja em vez
    // de dar erro. Por outra identidade é indistinguível de inválido.
    if (claim.consumido_por === identidade.id) return { estado: 'replay', claim };
    throw invalido();
  }
  if (Date.parse(claim.expira_em) <= agora.getTime()) throw invalido();
  if (claim.email_convidado !== identidade.email.toLowerCase()) {
    throw new ErroHttp(403, 'Este convite é para outro endereço de email.');
  }

  // A transação de consumo é atómica: dois browsers com o mesmo link — o
  // segundo perde o UPDATE e cai no caso replay na leitura seguinte.
  const iso = agora.toISOString();
  const resultado = await db.prepare(
    `UPDATE claims SET estado = 'consumido', consumido_em = ?, consumido_por = ?
     WHERE token_hash = ? AND estado = 'pendente'`,
  ).bind(iso, identidade.id, hash).run();
  if (resultado.meta.changes !== 1) {
    const atual = await db.prepare('SELECT * FROM claims WHERE token_hash = ?').bind(hash).first();
    if (atual?.consumido_por === identidade.id) return { estado: 'replay', claim: atual };
    throw invalido();
  }
  return {
    estado: 'consumido',
    claim: { ...claim, estado: 'consumido', consumido_em: iso, consumido_por: identidade.id },
  };
}
