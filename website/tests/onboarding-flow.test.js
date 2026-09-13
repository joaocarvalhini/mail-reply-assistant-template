import test from 'node:test';
import assert from 'node:assert/strict';
import { onboardingContract, onboardingConfig } from '../content/onboarding.js';
import { contractBlocks } from '../services/onboarding.js';
import { mountOnboarding } from '../components/onboarding-form.js';

// Fake-DOM mínimo: implementa só o que mountOnboarding toca. Se um dia
// precisar de mais do que isto, o fluxo passa para um script de browser
// (tests/*.cjs), por convenção do repo — não se constrói aqui um jsdom.
function mountFake(deps = {}) {
  const total = contractBlocks(onboardingContract).length;
  const validity = new Map(); // índice do bloco -> false = obrigatório por preencher
  const wrappers = {}; // chave condicional -> { hidden, input, querySelectorAll }

  const conditionalInput = chave => ({
    name: chave,
    type: 'text',
    value: '',
    required: false,
    disabled: false,
    reportValidity() { return !(this.required && String(this.value).trim() === ''); },
  });
  const wrapper = chave => {
    const input = conditionalInput(chave);
    const node = { hidden: true, input, querySelectorAll: () => [input] };
    wrappers[chave] = node;
    return node;
  };

  const sections = Array.from({ length: total + 1 }, (_, i) => {
    const generic = { required: true, reportValidity: () => validity.get(i) !== false };
    // O Bloco A (índice 0) tem o grupo multi-seleção obrigatório de idiomas.
    const boxes = [
      { name: 'onb.idiomas', type: 'checkbox', value: 'PT', checked: false, msg: '', setCustomValidity(m) { this.msg = m; }, reportValidity() { return this.msg === ''; } },
      { name: 'onb.idiomas', type: 'checkbox', value: 'Outro', checked: false, msg: '', setCustomValidity(m) { this.msg = m; }, reportValidity() { return this.msg === ''; } },
    ];
    const group = i === 0 ? { querySelectorAll: () => boxes } : null;
    const controls = [generic];
    if (i === 1) { // operacao: os dois gates de escolha única vivem aqui
      controls.push(
        { name: 'onb.fornecedor_email', type: 'select-one', value: 'Microsoft 365 / Outlook', required: true, reportValidity() { return this.value !== ''; } },
        { name: 'onb.plataforma', type: 'select-one', value: 'WooCommerce', required: true, reportValidity() { return this.value !== ''; } },
      );
    }
    const conditionalWrappers = [];
    if (i === 0) conditionalWrappers.push(wrapper('onb.idiomas_outro'));
    if (i === 1) conditionalWrappers.push(wrapper('onb.fornecedor_email_outro'), wrapper('onb.plataforma_outra'), wrapper('onb.shopify_dominio'));
    return {
      hidden: true,
      boxes,
      group,
      controls: [...controls, ...conditionalWrappers.map(node => node.input)],
      querySelector: sel => (sel === '.step-title' ? { focus() {} } : null),
      querySelectorAll(sel) {
        if (sel === '[data-required-group]') return group ? [group] : [];
        if (sel === 'input,select,textarea') return this.controls;
        return [];
      },
    };
  });

  const button = () => ({ hidden: false, disabled: false, handler: null, addEventListener(_t, cb) { this.handler = cb; }, click() { return this.handler?.(); } });
  const back = button();
  const next = button();
  const download = button();
  const enviar = button();
  const envioStatus = { textContent: '' };
  const progress = { hidden: false, textContent: '' };
  const form = {
    listeners: {},
    resetCalls: 0,
    addEventListener(t, cb) { (this.listeners[t] ??= []).push(cb); },
    reset() { this.resetCalls++; },
    querySelectorAll(sel) {
      if (sel === '.lead-step') return sections;
      if (sel.startsWith('[name="')) {
        const name = sel.slice(7, -2);
        return sections.flatMap(section => [...section.controls, ...section.boxes].filter(el => el.name === name));
      }
      return [];
    },
    querySelector(sel) {
      const nav = { '[data-nav="back"]': back, '[data-nav="next"]': next, '#onboarding-progress': progress, '[data-onboarding-download]': download, '[data-onboarding-submit]': enviar, '#onboarding-submit-status': envioStatus }[sel];
      if (nav) return nav;
      const campo = sel.match(/^\.field\[data-campo="(.+)"\]$/);
      if (campo) return wrappers[campo[1]] ?? null;
      return null;
    },
  };
  const dialog = {
    listeners: {},
    parentNode: null,
    addEventListener(t, cb) { (this.listeners[t] ??= []).push(cb); },
    querySelector: sel => (sel === '#onboarding-form' ? form : null),
    scrollTo() {},
  };
  const saved = {
    document: globalThis.document,
    matchMedia: globalThis.matchMedia,
    location: globalThis.location,
    window: globalThis.window,
  };
  globalThis.document = {
    querySelector: sel => (sel === '#onboarding-dialog' ? dialog : null),
    querySelectorAll: () => [],
  };
  globalThis.matchMedia = () => ({ matches: true });
  globalThis.location = { hash: '', origin: 'https://site.example' };
  globalThis.window = { addEventListener() {} };
  mountOnboarding(deps);

  const fireChange = () => { for (const cb of form.listeners.change ?? []) cb({ target: { closest: () => null } }); };
  return {
    total,
    sections,
    back,
    next,
    progress,
    form,
    dialog,
    validity,
    wrappers,
    enviar,
    envioStatus,
    visible: () => sections.findIndex(section => !section.hidden),
    // Marca um idioma (PT) e dispara o change que limpa a validação do grupo.
    checkIdioma() {
      sections[0].boxes[0].checked = true;
      for (const cb of form.listeners.change ?? []) cb({ target: { closest: () => sections[0].group } });
    },
    // Muda o valor de um gate e dispara o change que reavalia as condições.
    setGate(name, value) {
      const gate = form.querySelectorAll(`[name="${name}"]`)[0];
      gate.value = value;
      fireChange();
    },
    restore() {
      globalThis.document = saved.document;
      globalThis.matchMedia = saved.matchMedia;
      globalThis.location = saved.location;
      globalThis.window = saved.window;
    },
  };
}

test('o Seguinte atravessa todos os blocos até ao passo final', () => {
  const env = mountFake();
  try {
    assert.equal(env.visible(), 0);
    assert.match(env.progress.textContent, /Passo 1 de 6/);
    env.checkIdioma();
    for (let i = 1; i <= env.total; i++) env.next.click();
    assert.equal(env.visible(), env.total, 'o último passo é o fim');
    assert.equal(env.next.hidden, true, 'no fim já não há Seguinte');
    assert.equal(env.progress.hidden, true);
    assert.equal(env.back.hidden, false, 'do fim ainda se pode Voltar');
  } finally { env.restore(); }
});

test('Voltar regressa ao bloco anterior', () => {
  const env = mountFake();
  try {
    env.checkIdioma();
    env.next.click();
    env.next.click();
    assert.equal(env.visible(), 2);
    env.back.click();
    assert.equal(env.visible(), 1);
  } finally { env.restore(); }
});

test('um obrigatório inválido bloqueia o avanço do bloco', () => {
  const env = mountFake();
  try {
    env.checkIdioma();
    env.next.click();
    env.validity.set(1, false);
    env.next.click();
    assert.equal(env.visible(), 1, 'não avança com obrigatório inválido');
    env.validity.set(1, true);
    env.next.click();
    assert.equal(env.visible(), 2);
  } finally { env.restore(); }
});

test('o grupo multi-seleção do Bloco A exige pelo menos uma opção', () => {
  const env = mountFake();
  try {
    env.next.click();
    assert.equal(env.visible(), 0, 'sem idioma marcado não avança');
    env.checkIdioma();
    env.next.click();
    assert.equal(env.visible(), 1);
  } finally { env.restore(); }
});

test('fechar o dialog faz reset e volta ao primeiro bloco', () => {
  const env = mountFake();
  try {
    env.checkIdioma();
    env.next.click();
    env.next.click();
    for (const cb of env.dialog.listeners.close ?? []) cb();
    assert.equal(env.form.resetCalls, 1);
    assert.equal(env.visible(), 0);
  } finally { env.restore(); }
});

test('Shopify sem domínio bloqueia; com domínio passa', () => {
  const env = mountFake();
  try {
    env.checkIdioma();
    env.next.click();
    assert.equal(env.visible(), 1);
    env.setGate('onb.plataforma', 'Shopify');
    const wrapper = env.wrappers['onb.shopify_dominio'];
    assert.equal(wrapper.hidden, false, 'o domínio aparece quando a plataforma é Shopify');
    assert.equal(wrapper.input.required, true);
    env.next.click();
    assert.equal(env.visible(), 1, 'Shopify sem domínio não avança');
    wrapper.input.value = 'loja.myshopify.com';
    env.next.click();
    assert.equal(env.visible(), 2);
  } finally { env.restore(); }
});

test('plataforma não-Shopify não exige domínio e limpa o valor abandonado', () => {
  const env = mountFake();
  try {
    env.checkIdioma();
    env.next.click();
    env.setGate('onb.plataforma', 'Shopify');
    const wrapper = env.wrappers['onb.shopify_dominio'];
    wrapper.input.value = 'loja.myshopify.com';
    env.setGate('onb.plataforma', 'WooCommerce');
    assert.equal(wrapper.hidden, true);
    assert.equal(wrapper.input.disabled, true, 'inativo fica fora do FormData/JSON');
    assert.equal(wrapper.input.value, '', 'ramo abandonado não viaja com as respostas');
    env.next.click();
    assert.equal(env.visible(), 2, 'não-Shopify avança sem domínio');
  } finally { env.restore(); }
});

test('fornecedor Outro exige especificação; fornecedor normal não', () => {
  const env = mountFake();
  try {
    env.checkIdioma();
    env.next.click();
    const wrapper = env.wrappers['onb.fornecedor_email_outro'];
    assert.equal(wrapper.hidden, true, 'com Microsoft 365 o campo não aparece');
    env.setGate('onb.fornecedor_email', 'Outro');
    assert.equal(wrapper.hidden, false);
    env.next.click();
    assert.equal(env.visible(), 1, 'Outro sem especificar não avança');
    wrapper.input.value = 'ProtonMail';
    env.next.click();
    assert.equal(env.visible(), 2);
  } finally { env.restore(); }
});

test('plataforma Outra exige especificação; plataforma conhecida não', () => {
  const env = mountFake();
  try {
    env.checkIdioma();
    env.next.click();
    const wrapper = env.wrappers['onb.plataforma_outra'];
    assert.equal(wrapper.hidden, true, 'com WooCommerce o campo não aparece');
    env.setGate('onb.plataforma', 'Outra');
    assert.equal(wrapper.hidden, false);
    env.next.click();
    assert.equal(env.visible(), 1, 'Outra sem especificar não avança');
    wrapper.input.value = 'Wix';
    env.next.click();
    assert.equal(env.visible(), 2);
  } finally { env.restore(); }
});

test('idiomas com Outro exige especificação; sem Outro não', () => {
  const env = mountFake();
  try {
    const wrapper = env.wrappers['onb.idiomas_outro'];
    assert.equal(wrapper.hidden, true, 'sem Outro o campo não aparece');
    const env2 = env.sections[0];
    env2.boxes[0].checked = true; // PT
    env2.boxes[1].checked = true; // Outro
    for (const cb of env.form.listeners.change ?? []) cb({ target: { closest: () => env2.group } });
    assert.equal(wrapper.hidden, false, 'Outro marcado revela o campo');
    env.next.click();
    assert.equal(env.visible(), 0, 'Outro sem especificar não avança');
    wrapper.input.value = 'DE';
    env.next.click();
    assert.equal(env.visible(), 1);
  } finally { env.restore(); }
});

// ── Envio das respostas (passo final) ───────────────────────────────────────

const entradasProva = [
  ['onb.nome_loja', 'Loja Prova'],
  ['onb.website', 'https://loja.example'],
  ['onb.idiomas', 'PT'],
  ['empresa', ''],
];

test('sucesso real: confirmação só depois do 2xx com accepted do servidor', async () => {
  const pedidos = [];
  const env = mountFake({
    formEntries: () => entradasProva,
    fetchImpl: async (url, options) => {
      pedidos.push({ url, options });
      return { ok: true, json: async () => ({ accepted: true, id: 'onb-x' }) };
    },
  });
  try {
    await env.enviar.click();
    assert.equal(env.envioStatus.textContent, onboardingConfig.fim.enviado);
    assert.equal(env.enviar.hidden, true, 'o CTA dá lugar à confirmação');
    assert.equal(pedidos.length, 1);
    assert.equal(pedidos[0].url, 'https://site.example/api/onboarding');
    const body = JSON.parse(pedidos[0].options.body);
    assert.equal(body.contrato, 2);
    assert.deepEqual(body.respostas, {
      'onb.nome_loja': 'Loja Prova',
      'onb.website': 'https://loja.example',
      'onb.idiomas': ['PT'],
    });
    assert.equal(body.empresa, '', 'o honeypot viaja vazio');
  } finally { env.restore(); }
});

test('200 sem accepted não é sucesso', async () => {
  const env = mountFake({
    formEntries: () => entradasProva,
    fetchImpl: async () => ({ ok: true, json: async () => ({}) }),
  });
  try {
    await env.enviar.click();
    assert.notEqual(env.envioStatus.textContent, onboardingConfig.fim.enviado);
    assert.equal(env.enviar.hidden, false);
    assert.equal(env.enviar.disabled, false, 'o envio fica recuperável');
  } finally { env.restore(); }
});

test('a resposta de spam (202 accepted sem id) mostra erro, nunca sucesso', async () => {
  // O servidor descarta honeypots preenchidos com 202 {accepted:true} sem
  // persistir nada; sem o id do recibo, a UI não pode anunciar sucesso.
  const env = mountFake({
    formEntries: () => entradasProva,
    fetchImpl: async () => ({ ok: true, status: 202, json: async () => ({ accepted: true }) }),
  });
  try {
    await env.enviar.click();
    assert.notEqual(env.envioStatus.textContent, onboardingConfig.fim.enviado);
    assert.equal(env.enviar.hidden, false, 'o CTA não dá lugar a uma confirmação falsa');
    assert.equal(env.enviar.disabled, false, 'o envio fica recuperável');
    assert.equal(env.form.resetCalls, 0, 'as respostas não são apagadas');
  } finally { env.restore(); }
});

test('4xx e 5xx mostram erro, nunca sucesso', async () => {
  for (const status of [400, 403, 500, 503]) {
    const env = mountFake({
      formEntries: () => entradasProva,
      fetchImpl: async () => ({ ok: false, status, json: async () => ({ accepted: false, erro: 'x' }) }),
    });
    try {
      await env.enviar.click();
      assert.notEqual(env.envioStatus.textContent, onboardingConfig.fim.enviado, `HTTP ${status}`);
      assert.equal(env.enviar.hidden, false, `HTTP ${status}`);
      assert.equal(env.enviar.disabled, false, `HTTP ${status}: o envio fica recuperável`);
      assert.equal(env.form.resetCalls, 0, `HTTP ${status}: as respostas não são apagadas`);
    } finally { env.restore(); }
  }
});

test('falha de rede: erro recuperável e as respostas não são apagadas', async () => {
  const env = mountFake({
    formEntries: () => entradasProva,
    fetchImpl: async () => { throw new Error('rede em baixo'); },
  });
  try {
    await env.enviar.click();
    assert.equal(env.envioStatus.textContent, 'rede em baixo');
    assert.equal(env.enviar.disabled, false, 'pode tentar de novo');
    assert.equal(env.form.resetCalls, 0, 'nada foi limpo');
  } finally { env.restore(); }
});

test('cliques repetidos durante o envio não duplicam o pedido', async () => {
  let buscar;
  let conta = 0;
  const env = mountFake({
    formEntries: () => entradasProva,
    fetchImpl: () => { conta++; return new Promise(resolve => { buscar = resolve; }); },
  });
  try {
    const primeiro = env.enviar.click();
    const segundo = env.enviar.click();
    assert.equal(conta, 1, 'o segundo clique foi ignorado');
    assert.equal(env.envioStatus.textContent, onboardingConfig.fim.enviando);
    buscar({ ok: true, json: async () => ({ accepted: true, id: 'onb-1' }) });
    await primeiro;
    await segundo;
    assert.equal(env.envioStatus.textContent, onboardingConfig.fim.enviado);
  } finally { env.restore(); }
});

test('fechar depois de enviado repõe o passo final para a próxima sessão', async () => {
  const env = mountFake({
    formEntries: () => entradasProva,
    fetchImpl: async () => ({ ok: true, json: async () => ({ accepted: true, id: 'onb-1' }) }),
  });
  try {
    await env.enviar.click();
    assert.equal(env.enviar.hidden, true);
    for (const cb of env.dialog.listeners.close ?? []) cb();
    assert.equal(env.enviar.hidden, false);
    assert.equal(env.enviar.disabled, false);
    assert.equal(env.envioStatus.textContent, '');
  } finally { env.restore(); }
});
