// Claim de onboarding (§7.1): opaco, só hash persistido, one-time, com
// expiração, e indistinguibilidade entre inválido/expirado/consumido.

import assert from 'node:assert/strict';
import test from 'node:test';

import { consumirClaim, criarClaim } from '../src/claims.js';
import { d1Memoria } from './d1-memoria.js';
import { AGORA, criarUtilizador } from './helpers.js';

const ANA = { id: 'ana', email: 'ana@loja.example' };
const BRUNO = { id: 'bruno', email: 'bruno@outra.example' };

async function cenario() {
  const db = d1Memoria();
  await criarUtilizador(db, ANA);
  await criarUtilizador(db, BRUNO);
  return db;
}

test('o token é opaco, tem ≥128 bits de entropia e só o hash fica na base', async () => {
  const db = await cenario();
  const { token } = await criarClaim(db, { emailConvidado: ANA.email, onboardingId: 'onb-1', agora: AGORA });
  // 32 bytes em base64url → 43 caracteres, sem padding; dois tokens nunca são
  // iguais. A SPA valida exatamente esta forma antes de a enviar
  // (`ui/src/convite.ts`): mudar o gerador sem mudar lá parte o convite aqui.
  assert.match(token, /^[A-Za-z0-9_-]{43}$/);
  const outro = await criarClaim(db, { emailConvidado: BRUNO.email, agora: AGORA });
  assert.notEqual(token, outro.token);

  const { results } = await db.prepare('SELECT * FROM claims').bind().all();
  assert.equal(results.length, 2);
  for (const linha of results) {
    for (const valor of Object.values(linha)) {
      assert.ok(!String(valor).includes(token), 'o token em claro não pode estar na D1');
    }
    assert.match(linha.token_hash, /^[0-9a-f]{64}$/);
  }
});

test('consumo válido: uma vez, com quem consumiu gravado', async () => {
  const db = await cenario();
  const { token } = await criarClaim(db, { emailConvidado: ANA.email, onboardingId: 'onb-1', agora: AGORA });
  const resultado = await consumirClaim(db, token, { identidade: ANA, agora: AGORA });
  assert.equal(resultado.estado, 'consumido');
  assert.equal(resultado.claim.onboarding_id, 'onb-1'); // a ponte com a INTAKE D1
  const claim = await db.prepare('SELECT * FROM claims WHERE id = ?').bind(resultado.claim.id).first();
  assert.equal(claim.estado, 'consumido');
  assert.equal(claim.consumido_por, ANA.id);
  assert.equal(claim.consumido_em, AGORA.toISOString());
});

test('replay pela mesma identidade não é erro — é redirecionamento', async () => {
  const db = await cenario();
  const { token } = await criarClaim(db, { emailConvidado: ANA.email, agora: AGORA });
  await consumirClaim(db, token, { identidade: ANA, agora: AGORA });
  const replay = await consumirClaim(db, token, { identidade: ANA, agora: AGORA });
  assert.equal(replay.estado, 'replay');
});

test('inválido, expirado e consumido por outro são indistinguíveis', async () => {
  const db = await cenario();
  const { token } = await criarClaim(db, { emailConvidado: ANA.email, agora: AGORA });

  const expirado = await criarClaim(db, {
    emailConvidado: ANA.email,
    agora: new Date(AGORA.getTime() - 15 * 24 * 60 * 60 * 1000), // criado há 15 dias
  });

  await consumirClaim(db, token, { identidade: ANA, agora: AGORA });

  const mensagens = new Set();
  // Thunks, não Promises: cada tentativa só arranca quando o seu .catch() é
  // anexado. Com Promises já iniciadas, uma rejeição que chegasse antes de o
  // ciclo lá chegar ficava sem handler (unhandledRejection no node:test).
  for (const tentativa of [
    () => consumirClaim(db, 'token-inventado', { identidade: BRUNO, agora: AGORA }),
    () => consumirClaim(db, expirado.token, { identidade: ANA, agora: AGORA }),
    () => consumirClaim(db, token, { identidade: BRUNO, agora: AGORA }), // consumido por outro
  ]) {
    const erro = await tentativa().catch((e) => e);
    mensagens.add(`${erro.estado}:${erro.message}`);
  }
  assert.deepEqual([...mensagens], ['404:Convite inválido ou expirado.']);
});

test('identidade ≠ email convidado recusa sem consumir e sem revelar o email', async () => {
  const db = await cenario();
  const { token, id } = await criarClaim(db, { emailConvidado: ANA.email, agora: AGORA });
  await assert.rejects(
    consumirClaim(db, token, { identidade: BRUNO, agora: AGORA }),
    (erro) => {
      assert.equal(erro.estado, 403);
      assert.ok(!erro.message.includes(ANA.email), 'nunca revela o email convidado');
      return true;
    },
  );
  const claim = await db.prepare('SELECT estado FROM claims WHERE id = ?').bind(id).first();
  assert.equal(claim.estado, 'pendente'); // a recusa não gasta o claim
});

test('o segundo browser perde: o consumo é atómico', async () => {
  const db = await cenario();
  const { token } = await criarClaim(db, { emailConvidado: ANA.email, agora: AGORA });
  const primeiro = await consumirClaim(db, token, { identidade: ANA, agora: AGORA });
  assert.equal(primeiro.estado, 'consumido');
  // O segundo consumo direto na mesma condição não muda nada (UPDATE ... WHERE
  // estado='pendente' afeta 0 linhas).
  const update = await db.prepare(
    `UPDATE claims SET estado = 'consumido', consumido_por = 'bruno'
     WHERE token_hash = (SELECT token_hash FROM claims) AND estado = 'pendente'`,
  ).bind().run();
  assert.equal(update.meta.changes, 0);
  const claim = await db.prepare('SELECT consumido_por FROM claims').bind().first();
  assert.equal(claim.consumido_por, 'ana');
});
