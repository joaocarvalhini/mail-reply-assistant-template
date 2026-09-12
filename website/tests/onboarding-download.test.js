import test from 'node:test';
import assert from 'node:assert/strict';
import { onboardingContract, onboardingConfig } from '../content/onboarding.js';
import { CONTRACT_VERSION, ONBOARDING_FILE, serializeOnboarding, onboardingFileText, contractBlocks } from '../services/onboarding.js';
import { renderOnboardingDialog } from '../components/dialogs.js';
import { downloadOnboarding } from '../components/onboarding-form.js';

const respostasCompletas = [
  ['onb.nome_loja', 'Loja Prova'],
  ['onb.website', 'https://loja.example'],
  ['onb.mercado', 'Portugal'],
  ['onb.idiomas', 'PT'],
  ['onb.idiomas', 'EN'],
  ['onb.contacto_nome', 'Ana'],
  ['onb.contacto_email', 'ana@loja.example'],
];

// Substitui o mínimo do browser (document, URL.createObjectURL, fetch) enquanto
// `fn` corre, e conta o que cada um fez. Nenhum destes testes abre um browser.
function withFakeBrowser(fn) {
  const calls = { anchors: 0, clicks: 0, appends: 0, fetches: 0 };
  const anchor = { href: '', download: '', click() { calls.clicks++; }, remove() {} };
  const originalDocument = globalThis.document;
  const originalCreate = URL.createObjectURL;
  const originalRevoke = URL.revokeObjectURL;
  const originalFetch = globalThis.fetch;
  const originalSetTimeout = globalThis.setTimeout;
  globalThis.document = {
    createElement(tag) { assert.equal(tag, 'a'); calls.anchors++; return anchor; },
    body: { append() { calls.appends++; } },
  };
  URL.createObjectURL = () => 'blob:teste';
  URL.revokeObjectURL = () => {};
  globalThis.fetch = () => { calls.fetches++; return Promise.reject(new Error('rede proibida neste fluxo')); };
  // O revoke atrasado do componente é irrelevante aqui; sem este stub o timer
  // real segurava o processo de testes cinco segundos depois de tudo passar.
  globalThis.setTimeout = () => 0;
  try {
    fn(calls, anchor);
  } finally {
    globalThis.document = originalDocument;
    URL.createObjectURL = originalCreate;
    URL.revokeObjectURL = originalRevoke;
    globalThis.fetch = originalFetch;
    globalThis.setTimeout = originalSetTimeout;
  }
}

test('o payload traz a versão do contrato e todos os campos do Bloco A', () => {
  const payload = serializeOnboarding(respostasCompletas, onboardingContract);
  assert.equal(payload.contrato, CONTRACT_VERSION);
  assert.deepEqual(payload.respostas, {
    'onb.nome_loja': 'Loja Prova',
    'onb.website': 'https://loja.example',
    'onb.mercado': 'Portugal',
    'onb.idiomas': ['PT', 'EN'],
    'onb.contacto_nome': 'Ana',
    'onb.contacto_email': 'ana@loja.example',
  });
});

test('mercado, escolha única, fica uma string — nunca um array', () => {
  // O Bloco A rende mercado como select (5 opções); a regra é a mesma se um
  // bloco futuro o renderizar como radios: um só valor por chave de escolha.
  const payload = serializeOnboarding([['onb.mercado', 'Espanha']], onboardingContract);
  assert.equal(payload.respostas['onb.mercado'], 'Espanha');
});

test('idiomas preservam várias seleções por ordem; uma só continua array', () => {
  let payload = serializeOnboarding([['onb.idiomas', 'PT'], ['onb.idiomas', 'ES'], ['onb.idiomas', 'FR']], onboardingContract);
  assert.deepEqual(payload.respostas['onb.idiomas'], ['PT', 'ES', 'FR']);
  payload = serializeOnboarding([['onb.idiomas', 'PT']], onboardingContract);
  assert.deepEqual(payload.respostas['onb.idiomas'], ['PT']);
});

test('campos fora do espaço onb.* ficam de fora do payload', () => {
  const payload = serializeOnboarding([
    ['name', 'Nome do lead'],
    ['email', 'lead@example.com'],
    ['website', 'https://lead.example'],
    ['onb.nome_loja', 'Loja Prova'],
  ], onboardingContract);
  assert.deepEqual(Object.keys(payload.respostas), ['onb.nome_loja']);
});

test('um campo onb.* futuro entra no payload sem mexer no serializer', () => {
  // Campo simples que o contrato ainda não declara (Bloco B/C): entra como está.
  let payload = serializeOnboarding([['onb.futuro_canal', 'whatsapp']], onboardingContract);
  assert.equal(payload.respostas['onb.futuro_canal'], 'whatsapp');
  // E se for múltiplo antes de o contrato o dizer, a repetição da chave acumula.
  payload = serializeOnboarding([['onb.futuro_canais', 'whatsapp'], ['onb.futuro_canais', 'sms']], onboardingContract);
  assert.deepEqual(payload.respostas['onb.futuro_canais'], ['whatsapp', 'sms']);
});

test('o serializer lê diretamente de um FormData, como no click do dialog', () => {
  const data = new FormData();
  for (const [chave, valor] of respostasCompletas) data.append(chave, valor);
  assert.deepEqual(serializeOnboarding(data, onboardingContract), serializeOnboarding(respostasCompletas, onboardingContract));
});

test('o JSON final inclui automaticamente todos os campos onb.* dos seis blocos', () => {
  // Entradas sintéticas geradas do próprio contrato: um valor por campo, dois
  // no multi-seleção. O serializer não conhece a V1 — se um bloco futuro
  // acrescentar campos, este teste continua a provar a cobertura total.
  const campos = contractBlocks(onboardingContract).flatMap(bloco => bloco.campos);
  const entries = campos.flatMap(field =>
    field.tipo === 'multipla'
      ? [[field.chave, field.escolhas[0]], [field.chave, field.escolhas[1]]]
      : [[field.chave, 'valor-' + field.chave]]);
  const payload = serializeOnboarding(entries, onboardingContract);
  assert.equal(payload.contrato, CONTRACT_VERSION);
  assert.deepEqual(Object.keys(payload.respostas), campos.map(field => field.chave));
  for (const field of campos) {
    const valor = payload.respostas[field.chave];
    if (field.tipo === 'multipla') {
      assert.deepEqual(valor, [field.escolhas[0], field.escolhas[1]], field.chave);
    } else {
      assert.equal(valor, 'valor-' + field.chave, field.chave);
    }
  }
});

test('campos condicionais entram no JSON quando preenchidos; ausentes ficam de fora', () => {
  // O serializer é genérico: o que chega como par onb.* entra, o que o
  // formulário deixou disabled (condição inativa) nem sequer aparece.
  const com = serializeOnboarding([
    ['onb.plataforma', 'Outra'],
    ['onb.plataforma_outra', 'Wix'],
    ['onb.idiomas', 'PT'],
    ['onb.idiomas', 'Outro'],
    ['onb.idiomas_outro', 'DE'],
  ], onboardingContract);
  assert.equal(com.respostas['onb.plataforma_outra'], 'Wix');
  assert.equal(com.respostas['onb.idiomas_outro'], 'DE');
  assert.deepEqual(com.respostas['onb.idiomas'], ['PT', 'Outro']);
  const sem = serializeOnboarding([
    ['onb.plataforma', 'Shopify'],
    ['onb.shopify_dominio', 'loja.myshopify.com'],
  ], onboardingContract);
  assert.equal(sem.respostas['onb.shopify_dominio'], 'loja.myshopify.com');
  assert.ok(!('onb.plataforma_outra' in sem.respostas));
  assert.ok(!('onb.fornecedor_email_outro' in sem.respostas));
});

test('o texto do ficheiro é JSON válido com o contrato e as respostas', () => {
  const text = onboardingFileText(respostasCompletas, onboardingContract);
  assert.deepEqual(JSON.parse(text), serializeOnboarding(respostasCompletas, onboardingContract));
});

test('o passo final tem o envio como CTA principal e a descarga como fallback, nunca submit', () => {
  const html = renderOnboardingDialog();
  const fim = html.slice(html.indexOf('data-step="fim"'));
  assert.match(fim, /<button class="button" type="button" data-onboarding-submit>/);
  assert.match(fim, /<button class="quiet-button" type="button" data-onboarding-download>/);
  assert.ok(fim.indexOf('data-onboarding-submit') < fim.indexOf('data-onboarding-download'), 'o envio vem primeiro');
  assert.ok(fim.includes(onboardingConfig.fim.enviar));
  assert.ok(fim.includes(onboardingConfig.fim.download));
  assert.ok(fim.includes(onboardingConfig.fim.nota));
});

test('o ficheiro só é criado quando a ação de download é invocada', () => {
  withFakeBrowser((calls, anchor) => {
    renderOnboardingDialog();
    serializeOnboarding(respostasCompletas, onboardingContract);
    onboardingFileText(respostasCompletas, onboardingContract);
    assert.equal(calls.anchors, 0, 'renderizar e serializar não podem descarregar nada');
    downloadOnboarding(respostasCompletas);
    assert.equal(calls.anchors, 1);
    assert.equal(calls.appends, 1);
    assert.equal(calls.clicks, 1);
    assert.equal(anchor.download, ONBOARDING_FILE);
  });
});

test('serializar e descarregar não tocam na rede', () => {
  withFakeBrowser(calls => {
    serializeOnboarding(respostasCompletas, onboardingContract);
    downloadOnboarding(respostasCompletas);
    renderOnboardingDialog();
    assert.equal(calls.fetches, 0);
  });
});
