import test from 'node:test';
import assert from 'node:assert/strict';
import { onboardingContract } from '../content/onboarding.js';
import { contractBlocks } from '../services/onboarding.js';
import { mountOnboarding } from '../components/onboarding-form.js';

// Fake-DOM mínimo: implementa só o que mountOnboarding toca. Se um dia
// precisar de mais do que isto, o fluxo passa para um script de browser
// (tests/*.cjs), por convenção do repo — não se constrói aqui um jsdom.
function mountFake() {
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

  const button = () => ({ hidden: false, handler: null, addEventListener(_t, cb) { this.handler = cb; }, click() { this.handler?.(); } });
  const back = button();
  const next = button();
  const download = button();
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
      const nav = { '[data-nav="back"]': back, '[data-nav="next"]': next, '#onboarding-progress': progress, '[data-onboarding-download]': download }[sel];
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
  globalThis.location = { hash: '' };
  globalThis.window = { addEventListener() {} };
  mountOnboarding();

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
