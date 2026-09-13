import test from 'node:test';
import assert from 'node:assert/strict';
import { submitOnboarding, ONBOARDING_ENDPOINT, contractBlocks } from '../services/onboarding.js';
import { onboardingContract } from '../content/onboarding.js';

const origin = 'https://site.example';
const entradas = [
  ['onb.nome_loja', 'Loja Prova'],
  ['onb.idiomas', 'PT'],
  ['onb.idiomas', 'EN'],
  ['empresa', ''],
];

test('o payload enviado é o canónico: contrato + respostas + honeypot', async () => {
  const chavesContrato = new Set(
    contractBlocks(onboardingContract).flatMap(bloco => bloco.campos).map(campo => campo.chave));
  const result = await submitOnboarding(entradas, onboardingContract, {
    origin,
    fetchImpl: async (url, options) => {
      assert.equal(url, origin + ONBOARDING_ENDPOINT);
      assert.equal(options.method, 'POST');
      assert.equal(options.headers['Content-Type'], 'application/json');
      assert.equal(options.credentials, 'same-origin');
      const body = JSON.parse(options.body);
      assert.deepEqual(Object.keys(body).sort(), ['contrato', 'empresa', 'respostas']);
      assert.equal(body.contrato, 2);
      assert.deepEqual(body.respostas, { 'onb.nome_loja': 'Loja Prova', 'onb.idiomas': ['PT', 'EN'] });
      for (const chave of Object.keys(body.respostas))
        assert.ok(chavesContrato.has(chave), `${chave} existe no contrato`);
      assert.equal(body.empresa, '');
      return { ok: true, json: async () => ({ accepted: true, id: 'onb-1' }) };
    },
  });
  assert.equal(result.kind, 'accepted');
  assert.equal(result.id, 'onb-1');
});

test('a resposta de spam (202 accepted sem id) nunca é sucesso', async () => {
  // O servidor descarta honeypots preenchidos com 202 {accepted:true} e sem
  // persistir nada — o recibo genuíno traz sempre o id da linha criada.
  await assert.rejects(() => submitOnboarding(entradas, onboardingContract, {
    origin,
    fetchImpl: async () => ({ ok: true, status: 202, json: async () => ({ accepted: true }) }),
  }), /confirmar a receção/);
});

test('um destino fora da origem é rejeitado antes da rede', async () => {
  await assert.rejects(
    () => submitOnboarding(entradas, onboardingContract, {
      origin,
      endpoint: 'https://outside.example/api/onboarding',
      fetchImpl: () => assert.fail('Destino inválido não pode sair'),
    }),
  );
});

test('resposta não-2xx ou sem accepted nunca é sucesso', async () => {
  for (const response of [
    { ok: false, status: 400 },
    { ok: false, status: 403 },
    { ok: false, status: 500 },
    { ok: false, status: 503 },
    { ok: true, json: async () => ({ accepted: false }) },
    { ok: true, json: async () => { throw new Error('HTML em vez de JSON'); } },
  ]) {
    await assert.rejects(() => submitOnboarding(entradas, onboardingContract, { origin, fetchImpl: async () => response }));
  }
});

test('falha de rede é erro, nunca sucesso', async () => {
  await assert.rejects(() => submitOnboarding(entradas, onboardingContract, {
    origin,
    fetchImpl: async () => { throw new TypeError('Failed to fetch'); },
  }));
});
