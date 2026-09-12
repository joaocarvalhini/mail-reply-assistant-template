import test from 'node:test';
import assert from 'node:assert/strict';
import { submitOnboarding, ONBOARDING_ENDPOINT } from '../services/onboarding.js';
import { onboardingContract } from '../content/onboarding.js';

const origin = 'https://site.example';
const entradas = [
  ['onb.nome_loja', 'Loja Prova'],
  ['onb.idiomas', 'PT'],
  ['onb.idiomas', 'EN'],
  ['empresa', ''],
];

test('o payload enviado é o canónico: contrato + respostas + honeypot', async () => {
  const result = await submitOnboarding(entradas, onboardingContract, {
    origin,
    fetchImpl: async (url, options) => {
      assert.equal(url, origin + ONBOARDING_ENDPOINT);
      assert.equal(options.method, 'POST');
      assert.equal(options.credentials, 'same-origin');
      const body = JSON.parse(options.body);
      assert.equal(body.contrato, 2);
      assert.deepEqual(body.respostas, { 'onb.nome_loja': 'Loja Prova', 'onb.idiomas': ['PT', 'EN'] });
      assert.equal(body.empresa, '');
      return { ok: true, json: async () => ({ accepted: true }) };
    },
  });
  assert.equal(result.kind, 'accepted');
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
    { ok: true, json: async () => ({ accepted: false }) },
    { ok: true, json: async () => { throw new Error('HTML em vez de JSON'); } },
  ]) {
    await assert.rejects(() => submitOnboarding(entradas, onboardingContract, { origin, fetchImpl: async () => response }));
  }
});
