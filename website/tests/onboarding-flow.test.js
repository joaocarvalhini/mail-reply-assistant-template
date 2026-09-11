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
  const sections = Array.from({ length: total + 1 }, (_, i) => {
    // O Bloco A (índice 0) tem o grupo multi-seleção obrigatório de idiomas.
    const boxes = [
      { checked: false, msg: '', setCustomValidity(m) { this.msg = m; }, reportValidity() { return this.msg === ''; } },
      { checked: false, msg: '', setCustomValidity(m) { this.msg = m; }, reportValidity() { return this.msg === ''; } },
    ];
    const group = i === 0 ? { querySelectorAll: () => boxes } : null;
    const input = { required: true, reportValidity: () => validity.get(i) !== false };
    return {
      hidden: true,
      boxes,
      group,
      querySelector: sel => (sel === '.step-title' ? { focus() {} } : null),
      querySelectorAll: sel => {
        if (sel === '[data-required-group]') return group ? [group] : [];
        if (sel === 'input,select,textarea') return i < total ? [input] : [];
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
    querySelectorAll: sel => (sel === '.lead-step' ? sections : []),
    querySelector: sel => ({ '[data-nav="back"]': back, '[data-nav="next"]': next, '#onboarding-progress': progress, '[data-onboarding-download]': download })[sel] ?? null,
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
  return {
    total,
    sections,
    back,
    next,
    progress,
    form,
    dialog,
    validity,
    visible: () => sections.findIndex(section => !section.hidden),
    // Marca um idioma e dispara o change que limpa a validação do grupo.
    checkIdioma() {
      sections[0].boxes[1].checked = true;
      for (const cb of form.listeners.change ?? []) cb({ target: { closest: () => sections[0].group } });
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
