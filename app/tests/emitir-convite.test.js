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
import {
  BASE_APP, BASE_INTAKE, emitirConvite, linhasDe, prepararConvite, sqlLiteral,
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
      /não compreendida|sem sucesso/,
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
  const { app, executar } = await montar();
  const antigo = await emitirConvite({ email: EMAIL, onboardingId: ONBOARDING_ID, executar, agora: AGORA });
  await assert.rejects(
    emitirConvite({ email: EMAIL, onboardingId: ONBOARDING_ID, executar, agora: AGORA }),
    /1 convite\(s\) pendente\(s\).*--substituir-pendentes/,
  );
  assert.equal(contarClaims(app), 1);

  const novo = await emitirConvite({
    email: EMAIL, onboardingId: ONBOARDING_ID, substituirPendentes: true, executar, agora: AGORA,
  });
  assert.equal(novo.substituidos, 1);
  const identidade = { id: 'user-ensaio', email: EMAIL };
  // O link antigo morreu (expirado = inexistente); o novo funciona.
  await assert.rejects(consumirClaim(app, antigo.token, { identidade, agora: AGORA }), /inválido ou expirado/);
  assert.equal((await consumirClaim(app, novo.token, { identidade, agora: AGORA })).estado, 'consumido');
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
  assert.throws(() => linhasDe('{}'), /sem results/);
  assert.throws(() => linhasDe('[]'), /sem results/);
  assert.throws(() => linhasDe('{"error":{"text":"internal error"}}'), /sem results/);
  assert.throws(() => linhasDe('[{"results":[],"success":false}]'), /sem sucesso/);
});

test('prepararConvite é puro: não fala com base nenhuma', async () => {
  const convite = await prepararConvite({ email: EMAIL, onboardingId: ONBOARDING_ID, agora: AGORA });
  assert.match(convite.sql, /^INSERT INTO claims \(id, token_hash, email_convidado, onboarding_id, estado, criado_em, expira_em\) VALUES/);
  assert.ok(!convite.sql.includes(convite.token));
});
