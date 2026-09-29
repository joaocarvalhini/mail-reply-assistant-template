// A troca claim → store + membership owner (§7.1), e a regra do slug que o
// control plane aplica e o host volta a aplicar (§7.2).

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

import { criarClaim, consumirClaim } from '../src/claims.js';
import { confirmarSlug, derivarSlug, slugValido, trocarClaimPorLoja } from '../src/loja.js';
import { exigirMembership, lojasDoUtilizador } from '../src/autorizacao.js';
import { d1Memoria } from './d1-memoria.js';
import { AGORA, criarUtilizador } from './helpers.js';

const CASOS = JSON.parse(readFileSync(
  join(dirname(fileURLToPath(import.meta.url)), 'casos-slug.json'), 'utf8',
));

const ana = { id: 'user-ana', email: 'ana@loja.example' };
const bruno = { id: 'user-bruno', email: 'bruno@outra.example' };

async function cenario() {
  const db = d1Memoria();
  await criarUtilizador(db, ana);
  await criarUtilizador(db, bruno);
  return db;
}

async function convidar(db, { email = ana.email, onboardingId = 'onb-1' } = {}) {
  return criarClaim(db, { emailConvidado: email, onboardingId, agora: AGORA });
}

async function trocar(db, token, { identidade = ana, nome = 'Cerâmica do Norte' } = {}) {
  const resultado = await consumirClaim(db, token, { identidade, agora: AGORA });
  return trocarClaimPorLoja(db, { resultadoClaim: resultado, identidade, nome, agora: AGORA });
}

// A tabela é a mesma que test_projecao_app.py lê do lado Python: as duas
// implementações da regra não podem divergir em silêncio.
test('o slug segue a regra de nucleo/config.py, caso a caso', () => {
  for (const caso of CASOS.derivacao) {
    const slug = derivarSlug(caso.nome);
    assert.equal(slug, caso.slug, `derivação de ${JSON.stringify(caso.nome)}`);
    assert.equal(slugValido(slug), caso.valido, `validade de ${JSON.stringify(slug)}`);
  }
  for (const caso of CASOS.validacao) {
    assert.equal(slugValido(caso.slug), caso.valido, `validade de ${JSON.stringify(caso.slug)}`);
  }
});

test('um nome comercial que não dá nome técnico é recusado antes de criar a loja', () => {
  assert.throws(() => confirmarSlug('!!!'), { estado: 400 });
  assert.throws(() => confirmarSlug('A'), { estado: 400 });
  assert.equal(confirmarSlug('Cerâmica do Norte'), 'ceramica-do-norte');
});

test('claim consumido cria loja e membership owner, ligados ao onboarding', async () => {
  const db = await cenario();
  const { token, id } = await convidar(db);
  const { estado, loja } = await trocar(db, token);

  assert.equal(estado, 'criada');
  assert.equal(loja.slug, 'ceramica-do-norte');
  assert.equal(loja.nome, 'Cerâmica do Norte');
  assert.equal((await exigirMembership(db, ana.id, loja.id)).papel, 'owner');
  const claim = await db.prepare('SELECT * FROM claims WHERE id = ?').bind(id).first();
  assert.equal(claim.estado, 'consumido');
  assert.equal(claim.store_id, loja.id);
  assert.equal(claim.onboarding_id, 'onb-1');
  const auditoria = await db.prepare(
    "SELECT * FROM audit_log WHERE acao = 'loja.criada_por_claim'",
  ).bind().first();
  assert.equal(auditoria.store_id, loja.id);
  assert.equal(auditoria.ator, ana.id);
});

test('replay do mesmo convite devolve a mesma loja e não cria uma segunda', async () => {
  const db = await cenario();
  const { token } = await convidar(db);
  const primeira = await trocar(db, token);
  const segunda = await trocar(db, token);

  assert.equal(segunda.estado, 'ja_existia');
  assert.equal(segunda.loja.id, primeira.loja.id);
  const { n } = await db.prepare('SELECT COUNT(*) AS n FROM stores').bind().first();
  assert.equal(n, 1);
  const membros = await db.prepare('SELECT COUNT(*) AS n FROM memberships').bind().first();
  assert.equal(membros.n, 1);
});

// Dois browsers com o mesmo link: o segundo perde o UPDATE atómico do claim e
// cai em replay — nunca em duas lojas.
test('dois browsers com o mesmo convite dão uma loja só', async () => {
  const db = await cenario();
  const { token } = await convidar(db);
  const resultados = await Promise.all([
    consumirClaim(db, token, { identidade: ana, agora: AGORA }),
    consumirClaim(db, token, { identidade: ana, agora: AGORA }),
  ]);
  const lojas = [];
  for (const resultado of resultados) {
    lojas.push(await trocarClaimPorLoja(db, {
      resultadoClaim: resultado, identidade: ana, nome: 'Cerâmica do Norte', agora: AGORA,
    }));
  }
  assert.equal(new Set(lojas.map((l) => l.loja.id)).size, 1);
  const { n } = await db.prepare('SELECT COUNT(*) AS n FROM stores').bind().first();
  assert.equal(n, 1);
});

// §7.1: dois onboardings do mesmo website → dois convites → duas lojas. A
// deduplicação é decisão humana no momento de convidar, não automática.
test('onboarding duplicado dá duas lojas, com slugs distintos', async () => {
  const db = await cenario();
  const a = await convidar(db, { onboardingId: 'onb-1' });
  const b = await convidar(db, { onboardingId: 'onb-2' });
  const primeira = await trocar(db, a.token);
  const segunda = await trocar(db, b.token);

  assert.equal(primeira.loja.slug, 'ceramica-do-norte');
  assert.equal(segunda.loja.slug, 'ceramica-do-norte-2');
  assert.notEqual(primeira.loja.id, segunda.loja.id);
  const { n } = await db.prepare('SELECT COUNT(*) AS n FROM stores').bind().first();
  assert.equal(n, 2);
});

test('conta já existente ganha membership nova, sem utilizador duplicado', async () => {
  const db = await cenario();
  const a = await convidar(db, { onboardingId: 'onb-1' });
  const b = await convidar(db, { onboardingId: 'onb-2' });
  await trocar(db, a.token);
  await trocar(db, b.token, { nome: 'Segunda Loja' });

  const utilizadores = await db.prepare('SELECT COUNT(*) AS n FROM users').bind().first();
  assert.equal(utilizadores.n, 2); // ana e bruno do cenário; nenhuma ana nova
  const lojas = await lojasDoUtilizador(db, ana.id);
  assert.deepEqual(lojas.map((l) => l.papel), ['owner', 'owner']);
});

// Um consumo que morreu entre o UPDATE do claim e a criação da loja deixava o
// convite queimado sem loja nenhuma. A reapresentação retoma.
test('convite consumido sem loja é retomado na reapresentação', async () => {
  const db = await cenario();
  const { token, id } = await convidar(db);
  await consumirClaim(db, token, { identidade: ana, agora: AGORA }); // sem trocar

  const claim = await db.prepare('SELECT * FROM claims WHERE id = ?').bind(id).first();
  assert.equal(claim.estado, 'consumido');
  assert.equal(claim.store_id, null);

  const retomada = await trocar(db, token);
  assert.equal(retomada.estado, 'criada');
  assert.equal((await db.prepare('SELECT store_id FROM claims WHERE id = ?').bind(id).first()).store_id,
    retomada.loja.id);
});

test('convite de outro endereço é recusado sem revelar qual', async () => {
  const db = await cenario();
  const { token } = await convidar(db, { email: ana.email });
  await assert.rejects(
    consumirClaim(db, token, { identidade: bruno, agora: AGORA }),
    (erro) => {
      assert.equal(erro.estado, 403);
      assert.ok(!erro.message.includes(ana.email));
      return true;
    },
  );
  const { n } = await db.prepare('SELECT COUNT(*) AS n FROM stores').bind().first();
  assert.equal(n, 0);
});

test('convite inexistente, expirado e consumido por outro são indistinguíveis', async () => {
  const db = await cenario();
  const mensagens = new Set();
  const estados = new Set();

  const apanhar = async (promessa) => {
    try { await promessa; assert.fail('devia ter falhado'); } catch (erro) {
      mensagens.add(erro.message); estados.add(erro.estado);
    }
  };

  await apanhar(consumirClaim(db, 'token-que-nunca-existiu', { identidade: ana, agora: AGORA }));

  const expirado = await convidar(db);
  const depois = new Date(AGORA.getTime() + 15 * 24 * 60 * 60 * 1000);
  await apanhar(consumirClaim(db, expirado.token, { identidade: ana, agora: depois }));

  const alheio = await convidar(db, { email: ana.email });
  await trocar(db, alheio.token);
  await apanhar(consumirClaim(db, alheio.token, { identidade: bruno, agora: AGORA }));

  assert.deepEqual([...estados], [404]);
  assert.equal(mensagens.size, 1, `respostas distinguíveis: ${[...mensagens]}`);
});

test('um utilizador sem membership não vê a loja nem a confirma', async () => {
  const db = await cenario();
  const { token } = await convidar(db);
  const { loja } = await trocar(db, token);

  assert.deepEqual(await lojasDoUtilizador(db, bruno.id), []);
  await assert.rejects(exigirMembership(db, bruno.id, loja.id), (erro) => {
    assert.equal(erro.estado, 404); // 403 confirmaria que a loja existe
    return true;
  });
  // E uma loja inventada dá exatamente a mesma resposta.
  await assert.rejects(exigirMembership(db, bruno.id, 'loja-que-nao-existe'), { estado: 404 });
});
