// M2-D — emissão operacional do convite (scripts/emitir-convite.mjs):
//
//   - o INSERT é o de criarClaim(), capturado: o convite emitido pelo script
//     é consumido por consumirClaim() como qualquer outro;
//   - o token nunca entra em argv: o SQL só leva o hash;
//   - o link sai só depois do INSERT, e os preflights recusam — antes de
//     qualquer escrita — o que daria uma loja recusada ou uma segunda loja.

import assert from 'node:assert/strict';
import test from 'node:test';

import { hashDeToken } from '../src/agente.js';
import { TTL_CLAIM_DIAS, consumirClaim } from '../src/claims.js';
import { trocarClaimPorLoja } from '../src/loja.js';
import { criarJobDeProvisionamento } from '../src/provisioning.js';
import {
  BASE_APP, BASE_INTAKE, comandoD1, emitirConvite, linhasDe, prepararConvite,
  sqlClaimsDoOnboarding, sqlLiteral,
} from '../scripts/emitir-convite.mjs';
import { d1IntakeMemoria, d1Memoria } from './d1-memoria.js';
import { AGORA, criarUtilizador } from './helpers.js';
import { wranglerMemoria } from './wrangler-memoria.js';

const ONBOARDING_ID = '6f1c1e2a-3b4d-4e5f-8a9b-0c1d2e3f4a5b';
const EMAIL = 'ensaio@mailreplyassistant.com';

async function montar({ nome = 'Loja de Ensaio M2-D' } = {}) {
  const app = d1Memoria();
  const intake = d1IntakeMemoria();
  // `nome: null` é o onboarding sem a resposta — undefined cairia na omissão.
  const respostas = nome === null ? {} : { 'onb.nome_loja': nome };
  await intake.prepare('INSERT INTO onboardings (id, created_at, estado, payload) VALUES (?, ?, ?, ?)')
    .bind(ONBOARDING_ID, AGORA.toISOString(), 'recebido', JSON.stringify({ contrato: 2, respostas }))
    .run();
  // O utilizador que o Access apresentaria ao consumir o convite.
  await criarUtilizador(app, { id: 'user-ensaio', email: EMAIL });
  const wrangler = wranglerMemoria({ [BASE_APP]: app, [BASE_INTAKE]: intake });
  return { app, intake, ...wrangler };
}

const contarClaims = (app) => app.sqlite.prepare('SELECT COUNT(*) AS n FROM claims').get().n;

test('o convite do script é o de criarClaim(): hash, pendente, 14 dias, email em minúsculas', async () => {
  const { app, executar } = await montar();
  const convite = await emitirConvite({
    email: 'Ensaio@MailReplyAssistant.com', onboardingId: ONBOARDING_ID, executar, agora: AGORA,
  });
  assert.match(convite.token, /^[A-Za-z0-9_-]{43}$/);
  assert.equal(convite.link, `https://app.mailreplyassistant.com/claim#${convite.token}`);
  assert.deepEqual(convite.loja, { nome: 'Loja de Ensaio M2-D', slug: 'loja-de-ensaio-m2-d' });

  const linha = app.sqlite.prepare('SELECT * FROM claims WHERE id = ?').get(convite.id);
  assert.equal(linha.token_hash, await hashDeToken(convite.token));
  assert.equal(linha.email_convidado, EMAIL);
  assert.equal(linha.onboarding_id, ONBOARDING_ID);
  assert.equal(linha.estado, 'pendente');
  assert.equal(linha.store_id, null);
  assert.equal(Date.parse(linha.expira_em) - AGORA.getTime(), TTL_CLAIM_DIAS * 24 * 60 * 60 * 1000);

  // O fluxo canónico consome-o como a qualquer outro convite.
  const consumo = await consumirClaim(app, convite.token, {
    identidade: { id: 'user-ensaio', email: EMAIL }, agora: AGORA,
  });
  assert.equal(consumo.estado, 'consumido');
});

test('o token nunca entra em argv, e o link só existe depois do INSERT', async () => {
  const { executar, argvVistos } = await montar();
  const convite = await emitirConvite({ email: EMAIL, onboardingId: ONBOARDING_ID, executar, agora: AGORA });
  const argv = argvVistos.map((a) => a.join(' ')).join('\n');
  assert.ok(!argv.includes(convite.token));
  assert.ok(argv.includes(await hashDeToken(convite.token)));
  // Ordem: onboarding (INTAKE) → claims do onboarding (APP) → INSERT (APP).
  assert.deepEqual(argvVistos.map((a) => a[2]), [BASE_INTAKE, BASE_APP, BASE_APP]);
  assert.match(argvVistos[2].at(-1), /^INSERT INTO claims/);
  for (const a of argvVistos) assert.ok(a.includes('--remote') && a.includes('--json'));
});

test('se o INSERT falhar, nem token nem link são devolvidos', async () => {
  const { executar } = await montar();
  await assert.rejects(
    emitirConvite({
      email: EMAIL,
      onboardingId: ONBOARDING_ID,
      agora: AGORA,
      executar: (argv) => {
        if (argv.at(-1).startsWith('INSERT')) throw new Error('wrangler falhou');
        return executar(argv);
      },
    }),
    /wrangler falhou/,
  );
});

test('um INSERT que o wrangler reporta como erro (mesmo com exit 0) não devolve link', async () => {
  const { app, executar } = await montar();
  for (const saidaDeErro of [
    '{"error":{"text":"internal error"}}',
    '[{"results":[],"success":false}]',
  ]) {
    await assert.rejects(
      emitirConvite({
        email: EMAIL,
        onboardingId: ONBOARDING_ID,
        agora: AGORA,
        executar: (argv) => (argv.at(-1).startsWith('INSERT') ? saidaDeErro : executar(argv)),
      }),
      /não compreendida|não confirmou/,
    );
  }
  assert.equal(contarClaims(app), 0);
});

test('preflight: onboarding inexistente, sem nome ou com nome inutilizável não emite nada', async () => {
  for (const [nome, erro] of [
    [null, /não tem onb\.nome_loja/],
    ['   ', /não tem onb\.nome_loja/],
    ['!!', /não dá um nome técnico/],
  ]) {
    const { app, executar } = await montar({ nome });
    await assert.rejects(
      emitirConvite({ email: EMAIL, onboardingId: ONBOARDING_ID, executar, agora: AGORA }), erro,
    );
    assert.equal(contarClaims(app), 0);
  }
  const { app, executar } = await montar();
  await assert.rejects(
    emitirConvite({
      email: EMAIL, onboardingId: '00000000-0000-4000-8000-000000000000', executar, agora: AGORA,
    }),
    /não existe na INTAKE/,
  );
  assert.equal(contarClaims(app), 0);
});

test('preflight: um onboarding que já deu loja não recebe segundo convite', async () => {
  const { app, executar } = await montar();
  const primeiro = await emitirConvite({ email: EMAIL, onboardingId: ONBOARDING_ID, executar, agora: AGORA });
  await consumirClaim(app, primeiro.token, { identidade: { id: 'user-ensaio', email: EMAIL }, agora: AGORA });
  for (const substituirPendentes of [false, true]) {
    await assert.rejects(
      emitirConvite({
        email: EMAIL, onboardingId: ONBOARDING_ID, substituirPendentes, executar, agora: AGORA,
      }),
      /já foi usado por um convite/,
    );
  }
  assert.equal(contarClaims(app), 1);
});

test('convite pendente bloqueia; --substituir-pendentes expira o anterior e emite um novo', async () => {
  const { app, executar, argvVistos } = await montar();
  const antigo = await emitirConvite({ email: EMAIL, onboardingId: ONBOARDING_ID, executar, agora: AGORA });
  await assert.rejects(
    emitirConvite({ email: EMAIL, onboardingId: ONBOARDING_ID, executar, agora: AGORA }),
    /1 convite\(s\) pendente\(s\).*--substituir-pendentes/,
  );
  assert.equal(contarClaims(app), 1);

  const antes = argvVistos.length;
  const novo = await emitirConvite({
    email: EMAIL, onboardingId: ONBOARDING_ID, substituirPendentes: true, executar, agora: AGORA,
  });
  assert.equal(argvVistos.length, antes + 3); // INTAKE, preflight, um batch de escrita
  assert.match(argvVistos.at(-1).at(-1), /^UPDATE claims .* RETURNING id; INSERT INTO claims .* RETURNING id$/);
  assert.equal(novo.substituidos, 1);
  const identidade = { id: 'user-ensaio', email: EMAIL };
  // O link antigo morreu (expirado = inexistente); o novo funciona.
  await assert.rejects(consumirClaim(app, antigo.token, { identidade, agora: AGORA }), /inválido ou expirado/);
  assert.equal((await consumirClaim(app, novo.token, { identidade, agora: AGORA })).estado, 'consumido');
});

test('--substituir-pendentes faz rollback da expiração se o INSERT do batch falhar', async () => {
  const { app, executar } = await montar();
  const antigo = await emitirConvite({ email: EMAIL, onboardingId: ONBOARDING_ID, executar, agora: AGORA });
  const expiraAntes = app.sqlite.prepare('SELECT expira_em FROM claims WHERE id = ?').get(antigo.id).expira_em;
  await assert.rejects(emitirConvite({
    email: EMAIL, onboardingId: ONBOARDING_ID, substituirPendentes: true, agora: AGORA,
    executar: (argv) => {
      if (!argv.at(-1).startsWith('UPDATE claims')) return executar(argv);
      const comErro = [...argv];
      comErro[comErro.length - 1] = comErro.at(-1).replace('; INSERT INTO claims', '; INSERT INTO tabela_inexistente');
      return executar(comErro);
    },
  }));
  assert.equal(app.sqlite.prepare('SELECT expira_em FROM claims WHERE id = ?').get(antigo.id).expira_em, expiraAntes);
  assert.equal(contarClaims(app), 1);
  const identidade = { id: 'user-ensaio', email: EMAIL };
  assert.equal((await consumirClaim(app, antigo.token, { identidade, agora: AGORA })).estado, 'consumido');
});

test('email e onboarding fora do alfabeto são recusados antes de qualquer wrangler', async () => {
  const { executar, argvVistos } = await montar();
  for (const [email, onboardingId] of [
    ["o'hara@x.pt", ONBOARDING_ID],
    ['sem-arroba', ONBOARDING_ID],
    ['a b@x.pt', ONBOARDING_ID],
    [EMAIL, "x'; DROP TABLE claims; --"],
    [EMAIL, 'onb-1'],
  ]) {
    await assert.rejects(emitirConvite({ email, onboardingId, executar, agora: AGORA }));
  }
  assert.equal(argvVistos.length, 0);
});

test('sqlLiteral só aceita o alfabeto seguro e o número certo de parâmetros', () => {
  assert.equal(sqlLiteral('INSERT INTO t (a, b)\n  VALUES (?, ?)', ['x', null]), "INSERT INTO t (a, b) VALUES ('x', NULL)");
  assert.throws(() => sqlLiteral('SELECT ?', ["'"]), /alfabeto seguro/);
  assert.throws(() => sqlLiteral('SELECT ?', [1]), /alfabeto seguro/);
  assert.throws(() => sqlLiteral('SELECT ?, ?', ['a']), /parâmetros/);
});

test('a resposta do wrangler que não se consegue ler falha fechado', () => {
  assert.deepEqual(linhasDe('[{"results":[{"n":1}],"success":true}]'), [{ n: 1 }]);
  assert.throws(() => linhasDe('┌────┐ tabela'), /não compreendida/);
  assert.throws(() => linhasDe('{}'), /não compreendida/);
  assert.throws(() => linhasDe('[]'), /não compreendida/);
  assert.throws(() => linhasDe('{"error":{"text":"internal error"}}'), /não compreendida/);
  assert.throws(() => linhasDe('[{"results":[],"success":false}]'), /não confirmou/);
});

test('prepararConvite é puro: não fala com base nenhuma', async () => {
  const convite = await prepararConvite({ email: EMAIL, onboardingId: ONBOARDING_ID, agora: AGORA });
  assert.match(convite.sql, /^INSERT INTO claims \(id, token_hash, email_convidado, onboarding_id, estado, criado_em, expira_em\) SELECT/);
  assert.match(convite.sql, /WHERE NOT EXISTS .* RETURNING id$/);
  assert.ok(!convite.sql.includes(convite.token));
});

test('dois preflights iguais: o segundo INSERT não emite link nem cria segunda loja/job', async () => {
  const { app, executar } = await montar();
  const convites = await Promise.all([0, 1].map(() => prepararConvite({
    email: EMAIL, onboardingId: ONBOARDING_ID, agora: AGORA,
  })));
  const consulta = sqlClaimsDoOnboarding(ONBOARDING_ID, AGORA);
  const snapshots = [app.sqlite.prepare(consulta).get(), app.sqlite.prepare(consulta).get()]
    .map((linha) => ({ ...linha }));
  assert.deepEqual(snapshots, [{ usados: 0, pendentes: 0 }, { usados: 0, pendentes: 0 }]);

  const [primeiro, segundo] = convites;
  assert.deepEqual(linhasDe(executar(comandoD1(BASE_APP, primeiro.sql))), [{ id: primeiro.id }]);
  assert.deepEqual(linhasDe(executar(comandoD1(BASE_APP, segundo.sql))), []);
  assert.equal(contarClaims(app), 1);

  // O operador B ainda recebe o snapshot antigo; a guarda do INSERT, e não
  // esse preflight, decide. A versão anterior devolvia aqui um segundo link.
  const preflightAntigo = JSON.stringify([{ results: [snapshots[1]], success: true }]);
  await assert.rejects(emitirConvite({
    email: EMAIL, onboardingId: ONBOARDING_ID, agora: AGORA,
    executar: (argv) => argv[2] === BASE_APP && argv.at(-1).startsWith('SELECT COALESCE')
      ? preflightAntigo : executar(argv),
  }), /não confirmou exatamente uma linha inserida/);
  assert.equal(contarClaims(app), 1);

  const identidade = { id: 'user-ensaio', email: EMAIL };
  const resultadoClaim = await consumirClaim(app, primeiro.token, { identidade, agora: AGORA });
  const troca = await trocarClaimPorLoja(app, {
    resultadoClaim, identidade, nome: 'Loja de Ensaio M2-D', agora: AGORA,
  });
  await criarJobDeProvisionamento(app, {
    loja: troca.loja, desiredRevision: 1, ator: identidade.id, agora: AGORA,
  });
  assert.equal(app.sqlite.prepare('SELECT COUNT(*) AS n FROM stores').get().n, 1);
  assert.deepEqual(app.sqlite.prepare('SELECT pool, estado FROM provisioning_jobs').all().map((linha) => ({ ...linha })), [
    { pool: 'beta', estado: 'pending' },
  ]);
});

test('--substituir-pendentes perde para consumo entre preflight e batch', async () => {
  const { app, executar } = await montar();
  const antigo = await emitirConvite({ email: EMAIL, onboardingId: ONBOARDING_ID, executar, agora: AGORA });
  const snapshot = { ...app.sqlite.prepare(sqlClaimsDoOnboarding(ONBOARDING_ID, AGORA)).get() };
  assert.deepEqual(snapshot, { usados: 0, pendentes: 1 });
  const identidade = { id: 'user-ensaio', email: EMAIL };
  await consumirClaim(app, antigo.token, { identidade, agora: AGORA });

  const preflightAntigo = JSON.stringify([{ results: [snapshot], success: true }]);
  await assert.rejects(emitirConvite({
    email: EMAIL, onboardingId: ONBOARDING_ID, substituirPendentes: true, agora: AGORA,
    executar: (argv) => argv[2] === BASE_APP && argv.at(-1).startsWith('SELECT COALESCE')
      ? preflightAntigo : executar(argv),
  }), /não confirmou exatamente uma linha inserida/);
  assert.equal(contarClaims(app), 1);
  assert.equal(app.sqlite.prepare("SELECT estado FROM claims WHERE id = ?").get(antigo.id).estado, 'consumido');
});

test('claim já consumido bloqueia o próprio INSERT, mesmo com preflight antigo', async () => {
  const { app, executar } = await montar();
  const antigo = await emitirConvite({ email: EMAIL, onboardingId: ONBOARDING_ID, executar, agora: AGORA });
  const novo = await prepararConvite({ email: EMAIL, onboardingId: ONBOARDING_ID, agora: AGORA });
  await consumirClaim(app, antigo.token, {
    identidade: { id: 'user-ensaio', email: EMAIL }, agora: AGORA,
  });
  assert.deepEqual(linhasDe(executar(comandoD1(BASE_APP, novo.sql))), []);
  assert.equal(contarClaims(app), 1);
});
