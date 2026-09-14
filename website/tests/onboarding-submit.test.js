import test from 'node:test';
import assert from 'node:assert/strict';
import { submitOnboarding, ONBOARDING_ENDPOINT, contractBlocks, ErroCampoOnboarding } from '../services/onboarding.js';
import { onboardingContract } from '../content/onboarding.js';

const origin = 'https://site.example';
const entradas = [
  ['onb.nome_loja', 'Loja Prova'],
  ['onb.idiomas', 'PT'],
  ['onb.idiomas', 'EN'],
  ['notas', ''],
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

test('400 estruturado com campo conhecido produz ErroCampoOnboarding', async () => {
  const erro = await submitOnboarding(entradas, onboardingContract, {
    origin,
    fetchImpl: async () => ({
      ok: false,
      status: 400,
      json: async () => ({ accepted: false, erro: 'Introduza um endereço de email válido.', campo: 'onb.esc_email' }),
    }),
  }).then(() => null, falha => falha);
  assert.ok(erro instanceof ErroCampoOnboarding);
  assert.equal(erro.campo, 'onb.esc_email');
  assert.equal(erro.message, 'Introduza um endereço de email válido.');
});

test('400 sem campo reconhecido fica na mensagem genérica', async () => {
  for (const corpo of [
    { accepted: false, erro: 'A versão do formulário não é compatível.' },   // erro de envelope, sem campo
    { accepted: false, erro: 'x', campo: 'onb.nao_existe' },                 // chave fora do contrato
    { accepted: false, erro: 'x', campo: 42 },                               // campo mal formado
  ]) {
    const erro = await submitOnboarding(entradas, onboardingContract, {
      origin,
      fetchImpl: async () => ({ ok: false, status: 400, json: async () => corpo }),
    }).then(() => null, falha => falha);
    assert.ok(!(erro instanceof ErroCampoOnboarding), JSON.stringify(corpo));
    assert.equal(erro.message, 'O envio não foi aceite. As respostas continuam nesta página.');
  }
  // 400 cujo corpo não é JSON lê-se da mesma forma.
  await assert.rejects(() => submitOnboarding(entradas, onboardingContract, {
    origin,
    fetchImpl: async () => ({ ok: false, status: 400, json: async () => { throw new Error('HTML'); } }),
  }), /O envio não foi aceite/);
});

test('o honeypot lê-se de `notas` mas viaja na chave `empresa` do contrato', async () => {
  // O input escondido já não se chama `empresa` (o autofill preenchia-o como
  // organização); o nome no payload é que é o contrato com o servidor e não
  // muda. Uma entrada legada `empresa` é ignorada.
  const comHoneypot = [...entradas.filter(([chave]) => chave !== 'notas'), ['notas', 'Valor da armadilha'], ['empresa', 'legado']];
  await submitOnboarding(comHoneypot, onboardingContract, {
    origin,
    fetchImpl: async (url, options) => {
      const body = JSON.parse(options.body);
      assert.equal(body.empresa, 'Valor da armadilha', 'o valor do honeypot viaja na chave empresa');
      assert.ok(!('notas' in body), 'o nome interno não sai no payload');
      assert.ok(!('empresa' in body.respostas), 'a entrada legada não entra nas respostas');
      return { ok: true, json: async () => ({ accepted: true, id: 'onb-2' }) };
    },
  });
});
