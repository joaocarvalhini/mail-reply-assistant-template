import test from 'node:test';
import assert from 'node:assert/strict';
import { mountLeadForm } from '../components/lead-form.js';

// Fake-DOM mínimo para o submit do lead, na mesma convenção de
// onboarding-flow.test.js: implementa só o que mountLeadForm toca antes e
// durante o submit. Sem contrato de qualificação (o fetch falha), fica o
// formulário curto — o que se quer provar aqui é o envio, não os passos.
function mountFake({ fetchImpl, entries }) {
  const form = {
    listeners: {},
    resetCalls: 0,
    addEventListener(t, cb) { (this.listeners[t] ??= []).push(cb); },
    reportValidity: () => true,
    reset() { this.resetCalls++; },
  };
  const dialog = { listeners: {}, addEventListener(t, cb) { (this.listeners[t] ??= []).push(cb); } };
  const submit = { disabled: false };
  const status = { textContent: '' };
  const saved = { document: globalThis.document, location: globalThis.location };
  globalThis.document = {
    querySelector: sel => ({
      '#lead-dialog': dialog,
      '#lead-form': form,
      '#lead-status': status,
      '#lead-submit': submit,
    })[sel] ?? null,
    querySelectorAll: () => [],
  };
  globalThis.location = { origin: 'https://site.example' };
  mountLeadForm({ fetchImpl, formEntries: () => entries });
  const enviar = () => form.listeners.submit[0]({ preventDefault() {} });
  return {
    form, submit, status, enviar,
    restore() {
      globalThis.document = saved.document;
      globalThis.location = saved.location;
    },
  };
}

const entradas = [
  ['name', 'Ana'],
  ['email', 'ana@loja.example'],
  ['website', 'https://loja.example'],
  ['message', ''],
  ['notas', ''],
];

test('sucesso só depois de o servidor confirmar; o formulário é limpo', async () => {
  const pedidos = [];
  const env = mountFake({
    entries: entradas,
    fetchImpl: async (url, options) => {
      if (options?.method !== 'POST') return { ok: false }; // o fetch do contrato de qualificação
      pedidos.push({ url, options });
      return { ok: true, json: async () => ({ accepted: true, id: 'x' }) };
    },
  });
  try {
    await env.enviar();
    assert.equal(env.status.textContent, 'Pedido recebido.');
    assert.equal(env.form.resetCalls, 1);
    assert.equal(env.submit.disabled, false, 'o botão volta a aceitar envios');
    assert.equal(pedidos[0].url, 'https://site.example/api/lead');
    const body = JSON.parse(pedidos[0].options.body);
    assert.equal(body.name, 'Ana');
    assert.equal(body.empresa, '', 'o honeypot viaja, vazio');
  } finally { env.restore(); }
});

test('erro do servidor é recuperável e não apaga o que foi escrito', async () => {
  const env = mountFake({
    entries: entradas,
    fetchImpl: async () => ({ ok: false, status: 500 }),
  });
  try {
    await env.enviar();
    assert.notEqual(env.status.textContent, 'Pedido recebido.');
    assert.match(env.status.textContent, /Tente novamente/);
    assert.equal(env.form.resetCalls, 0, 'os dados ficam para nova tentativa');
    assert.equal(env.submit.disabled, false);
  } finally { env.restore(); }
});

test('double-submit: o segundo envio concorrente é ignorado', async () => {
  let conta = 0;
  let libertar;
  const env = mountFake({
    entries: entradas,
    fetchImpl: (url, options) => {
      if (options?.method !== 'POST') return Promise.resolve({ ok: false });
      conta++;
      return new Promise(resolve => { libertar = resolve; });
    },
  });
  try {
    const primeiro = env.enviar();
    const segundo = env.enviar();
    assert.equal(conta, 1);
    libertar({ ok: true, json: async () => ({ accepted: true, id: 'x' }) });
    await primeiro;
    await segundo;
    assert.equal(env.status.textContent, 'Pedido recebido.');
  } finally { env.restore(); }
});

test('a resposta de spam (202 accepted sem id) mostra erro genérico, nunca sucesso', async () => {
  // O servidor descarta honeypots preenchidos com 202 {accepted:true} sem
  // persistir nada; sem o id do recibo, a UI não pode anunciar sucesso nem
  // revelar a armadilha — é o mesmo erro genérico de confirmação.
  const env = mountFake({
    entries: entradas,
    fetchImpl: async (url, options) => {
      if (options?.method !== 'POST') return { ok: false };
      return { ok: true, status: 202, json: async () => ({ accepted: true }) };
    },
  });
  try {
    await env.enviar();
    assert.notEqual(env.status.textContent, 'Pedido recebido.');
    assert.match(env.status.textContent, /confirmar a receção/);
    assert.doesNotMatch(env.status.textContent, /honeypot|notas|spam/i, 'nada revela a armadilha');
    assert.equal(env.form.resetCalls, 0, 'os dados ficam para nova tentativa');
    assert.equal(env.submit.disabled, false, 'o envio fica recuperável');
  } finally { env.restore(); }
});

test('falha de rede: erro recuperável e os dados não são apagados', async () => {
  const env = mountFake({
    entries: entradas,
    fetchImpl: async (url, options) => {
      if (options?.method !== 'POST') return { ok: false };
      throw new TypeError('Failed to fetch');
    },
  });
  try {
    await env.enviar();
    assert.notEqual(env.status.textContent, 'Pedido recebido.');
    assert.equal(env.form.resetCalls, 0, 'nada foi limpo');
    assert.equal(env.submit.disabled, false, 'pode tentar de novo');
  } finally { env.restore(); }
});
