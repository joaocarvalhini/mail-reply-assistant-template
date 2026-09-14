import test from 'node:test';
import assert from 'node:assert/strict';
import { onboardingContract, onboardingConfig } from '../content/onboarding.js';
import { contractBlocks } from '../services/onboarding.js';
import { mountOnboarding } from '../components/onboarding-form.js';
import { RESPOSTAS_COMPLETAS } from './fake-d1.js';

// Fake-DOM mínimo: implementa só o que mountOnboarding toca. Se um dia
// precisar de mais do que isto, o fluxo passa para um script de browser
// (tests/*.cjs), por convenção do repo — não se constrói aqui um jsdom.
function mountFake(deps = {}) {
  const total = contractBlocks(onboardingContract).length;
  const validity = new Map(); // índice do bloco -> false = obrigatório por preencher
  const focused = []; // chaves dos campos focados, por ordem

  // Um .field por campo do contrato: suporta o que a marcação de erros toca
  // (data-invalid, aria-invalid, aria-describedby, .field-error, focus) e o
  // que os campos condicionais precisam (hidden, input com required/disabled).
  const fieldNodes = {};
  const makeFieldNode = chave => {
    const input = {
      name: chave,
      type: 'text',
      value: '',
      required: false,
      disabled: false,
      attrs: {},
      setAttribute(a, v) { this.attrs[a] = v; },
      getAttribute(a) { return a in this.attrs ? this.attrs[a] : null; },
      removeAttribute(a) { delete this.attrs[a]; },
      focus() { focused.push(chave); },
      reportValidity() { return !(this.required && String(this.value).trim() === ''); },
    };
    // O id é o do markup real (components/onboarding.js, renderField).
    const erro = { id: `${chave.replace(/[^a-z0-9]+/gi, '-')}-error`, textContent: '', hidden: true };
    const node = {
      hidden: true,
      input,
      erro,
      attrs: {},
      setAttribute(a, v) { this.attrs[a] = v; },
      removeAttribute(a) { delete this.attrs[a]; },
      querySelector(sel) {
        if (sel === '.field-error') return erro;
        if (sel === 'input,select,textarea') return input;
        return null;
      },
      querySelectorAll: sel => (sel === 'input,select,textarea' ? [input] : []),
    };
    fieldNodes[chave] = node;
    return node;
  };
  for (const bloco of contractBlocks(onboardingContract))
    for (const campo of bloco.campos) makeFieldNode(campo.chave);
  const wrappers = fieldNodes; // nome antigo, usado pelos testes de condicionais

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
    if (i === 0) conditionalWrappers.push(fieldNodes['onb.idiomas_outro']);
    if (i === 1) conditionalWrappers.push(fieldNodes['onb.fornecedor_email_outro'], fieldNodes['onb.plataforma_outra'], fieldNodes['onb.shopify_dominio']);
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
      if (sel === '.field[data-invalid]') return Object.values(fieldNodes).filter(node => 'data-invalid' in node.attrs);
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
      if (campo) return fieldNodes[campo[1]] ?? null;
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
    fieldNodes,
    focused,
    enviar,
    envioStatus,
    visible: () => sections.findIndex(section => !section.hidden),
    // Marca um idioma (PT) e dispara o change que limpa a validação do grupo.
    checkIdioma() {
      sections[0].boxes[0].checked = true;
      for (const cb of form.listeners.change ?? []) cb({ target: { closest: sel => (sel === '[data-required-group]' ? sections[0].group : null) } });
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
    for (const cb of env.form.listeners.change ?? []) cb({ target: { closest: sel => (sel === '[data-required-group]' ? env2.group : null) } });
    assert.equal(wrapper.hidden, false, 'Outro marcado revela o campo');
    env.next.click();
    assert.equal(env.visible(), 0, 'Outro sem especificar não avança');
    wrapper.input.value = 'DE';
    env.next.click();
    assert.equal(env.visible(), 1);
  } finally { env.restore(); }
});

// ── Envio das respostas (passo final) ───────────────────────────────────────

// As entradas completas e válidas, tal como o FormData as entrega (o fixture é
// o mesmo que a API aceita). A validação local corre antes do POST: testes de
// envio precisam de entradas que a passem.
const entradasProva = [
  ...Object.entries(RESPOSTAS_COMPLETAS).flatMap(([chave, valor]) =>
    Array.isArray(valor) ? valor.map(item => [chave, item]) : [[chave, valor]]),
  ['notas', ''],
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
    assert.deepEqual(body.respostas, RESPOSTAS_COMPLETAS);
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

test('falha de rede: erro genérico recuperável e as respostas não são apagadas', async () => {
  const env = mountFake({
    formEntries: () => entradasProva,
    fetchImpl: async () => { throw new Error('rede em baixo'); },
  });
  try {
    await env.enviar.click();
    assert.equal(env.envioStatus.textContent, onboardingConfig.fim.erro, 'mensagens técnicas nunca chegam à UI');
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

// ── Erros de validação por campo ────────────────────────────────────────────
//
// A causa da falha observada em produção: um valor inválido (ex. esc_email =
// "gsdfgds") ia ao servidor e o 400 voltava sem indicação do campo. Agora a
// validação local bloqueia antes do fetch e um 400 estruturado ancora no
// campo — sempre com as respostas intactas.

const comResposta = (chave, valor) => {
  const base = entradasProva.filter(([k]) => k !== chave);
  if (valor !== undefined) base.push(...(Array.isArray(valor) ? valor.map(v => [chave, v]) : [[chave, valor]]));
  return base;
};

test('esc_email inválido é bloqueado antes do fetch, com o campo marcado e focado', async () => {
  let pedidos = 0;
  const env = mountFake({
    formEntries: () => comResposta('onb.esc_email', 'gsdfgds'),
    fetchImpl: async () => { pedidos++; throw new Error('a validação local falhou: não pode haver fetch'); },
  });
  try {
    await env.enviar.click();
    assert.equal(pedidos, 0, 'nenhum pedido saiu');
    const node = env.fieldNodes['onb.esc_email'];
    assert.ok('data-invalid' in node.attrs, 'o campo fica marcado');
    assert.equal(node.input.attrs['aria-invalid'], 'true');
    assert.equal(node.erro.hidden, false);
    assert.equal(node.erro.textContent, 'Introduza um endereço de email válido.');
    assert.deepEqual(env.focused, ['onb.esc_email'], 'o primeiro erro recebe o foco');
    assert.equal(env.visible(), 3, 'o formulário leva o utilizador ao bloco do campo (escalamento)');
    assert.equal(env.envioStatus.textContent, onboardingConfig.fim.erroValidacao);
    assert.equal(env.enviar.disabled, false, 'o envio fica disponível depois de corrigir');
    assert.equal(env.form.resetCalls, 0, 'as respostas não são apagadas');
  } finally { env.restore(); }
});

test('editar o campo limpa o erro assinalado', async () => {
  const env = mountFake({
    formEntries: () => comResposta('onb.esc_email', 'gsdfgds'),
    fetchImpl: async () => { throw new Error('não pode haver fetch'); },
  });
  try {
    await env.enviar.click();
    const node = env.fieldNodes['onb.esc_email'];
    assert.ok('data-invalid' in node.attrs);
    for (const cb of env.form.listeners.input ?? []) cb({ target: { closest: () => node } });
    assert.ok(!('data-invalid' in node.attrs), 'a marca desaparece ao editar');
    assert.equal(node.erro.hidden, true);
    assert.equal(node.erro.textContent, '');
  } finally { env.restore(); }
});

test('o erro fica associado ao campo via aria-describedby, preservando o hint', async () => {
  const env = mountFake({
    formEntries: () => comResposta('onb.esc_email', 'gsdfgds'),
    fetchImpl: async () => { throw new Error('não pode haver fetch'); },
  });
  try {
    const node = env.fieldNodes['onb.esc_email'];
    // O hint já referenciado pelo controlo (components/onboarding.js, ajuda).
    node.input.setAttribute('aria-describedby', 'onb-esc-email-hint');
    await env.enviar.click();
    assert.equal(node.input.attrs['aria-describedby'], 'onb-esc-email-hint onb-esc-email-error',
      'o erro junta-se ao hint, sem o substituir');
    for (const cb of env.form.listeners.input ?? []) cb({ target: { closest: () => node } });
    assert.equal(node.input.attrs['aria-describedby'], 'onb-esc-email-hint',
      'ao limpar sai só a referência ao erro; o hint fica');
  } finally { env.restore(); }
});

test('sem hint prévio, limpar o erro remove o aria-describedby por completo', async () => {
  const env = mountFake({
    formEntries: () => comResposta('onb.esc_email', 'gsdfgds'),
    fetchImpl: async () => { throw new Error('não pode haver fetch'); },
  });
  try {
    const node = env.fieldNodes['onb.esc_email'];
    await env.enviar.click();
    assert.equal(node.input.attrs['aria-describedby'], 'onb-esc-email-error');
    for (const cb of env.form.listeners.input ?? []) cb({ target: { closest: () => node } });
    assert.ok(!('aria-describedby' in node.input.attrs), 'não sobra um aria-describedby vazio');
  } finally { env.restore(); }
});

test('fechar o dialog remove também a associação aria-describedby do erro', async () => {
  const env = mountFake({
    formEntries: () => comResposta('onb.esc_email', 'gsdfgds'),
    fetchImpl: async () => { throw new Error('não pode haver fetch'); },
  });
  try {
    const node = env.fieldNodes['onb.esc_email'];
    await env.enviar.click();
    assert.ok('aria-describedby' in node.input.attrs);
    for (const cb of env.dialog.listeners.close ?? []) cb();
    assert.ok(!('aria-describedby' in node.input.attrs), 'o reset não deixa referências ao erro');
  } finally { env.restore(); }
});

test('campo obrigatório vazio é bloqueado antes do fetch e leva ao bloco certo', async () => {
  let pedidos = 0;
  const env = mountFake({
    formEntries: () => comResposta('onb.nome_loja', ''),
    fetchImpl: async () => { pedidos++; throw new Error('não pode haver fetch'); },
  });
  try {
    await env.enviar.click();
    assert.equal(pedidos, 0);
    assert.equal(env.fieldNodes['onb.nome_loja'].erro.textContent, 'Preencha este campo.');
    assert.deepEqual(env.focused, ['onb.nome_loja']);
    assert.equal(env.visible(), 0, 'o primeiro bloco é mostrado');
    assert.equal(env.form.resetCalls, 0);
  } finally { env.restore(); }
});

test('campos opcionais vazios continuam válidos: o envio acontece', async () => {
  let pedidos = 0;
  const env = mountFake({
    formEntries: () => comResposta('onb.esc_email', ''),
    fetchImpl: async () => { pedidos++; return { ok: true, json: async () => ({ accepted: true, id: 'onb-1' }) }; },
  });
  try {
    await env.enviar.click();
    assert.equal(pedidos, 1, 'o opcional vazio não bloqueou o envio');
    assert.equal(env.envioStatus.textContent, onboardingConfig.fim.enviado);
  } finally { env.restore(); }
});

test('400 estruturado da API é mostrado no campo correto, com as respostas intactas', async () => {
  let pedidos = 0;
  const env = mountFake({
    formEntries: () => entradasProva,
    fetchImpl: async () => {
      pedidos++;
      return { ok: false, status: 400, json: async () => ({ accepted: false, erro: 'Introduza um endereço de email válido.', campo: 'onb.esc_email' }) };
    },
  });
  try {
    await env.enviar.click();
    assert.equal(pedidos, 1, 'a validação local passou; o pedido saiu');
    const node = env.fieldNodes['onb.esc_email'];
    assert.ok('data-invalid' in node.attrs);
    assert.equal(node.erro.textContent, 'Introduza um endereço de email válido.');
    assert.deepEqual(env.focused, ['onb.esc_email']);
    assert.equal(env.visible(), 3);
    assert.equal(env.envioStatus.textContent, onboardingConfig.fim.erroValidacao);
    assert.equal(env.enviar.disabled, false, 'dá para corrigir e tentar de novo');
    assert.equal(env.form.resetCalls, 0, 'as respostas não são apagadas');
  } finally { env.restore(); }
});

test('400 sem campo reconhecido fica na mensagem genérica, sem marcar campos', async () => {
  const env = mountFake({
    formEntries: () => entradasProva,
    fetchImpl: async () => ({ ok: false, status: 400, json: async () => ({ accepted: false, erro: 'A versão do formulário não é compatível.' }) }),
  });
  try {
    await env.enviar.click();
    assert.equal(env.envioStatus.textContent, onboardingConfig.fim.erro);
    assert.ok(!Object.values(env.fieldNodes).some(node => 'data-invalid' in node.attrs), 'nenhum campo fica marcado');
    assert.equal(env.enviar.disabled, false);
    assert.equal(env.form.resetCalls, 0);
  } finally { env.restore(); }
});

test('5xx mantém os dados e permite retry até ao sucesso', async () => {
  let tentativas = 0;
  const env = mountFake({
    formEntries: () => entradasProva,
    fetchImpl: async () => {
      tentativas++;
      if (tentativas === 1) return { ok: false, status: 503, json: async () => ({ accepted: false }) };
      return { ok: true, json: async () => ({ accepted: true, id: 'onb-2' }) };
    },
  });
  try {
    await env.enviar.click();
    assert.equal(env.envioStatus.textContent, onboardingConfig.fim.erro);
    assert.equal(env.enviar.disabled, false, 'o CTA volta a estar ativo');
    assert.equal(env.form.resetCalls, 0, 'as respostas continuam preenchidas');
    await env.enviar.click();
    assert.equal(tentativas, 2, 'o retry enviou de novo');
    assert.equal(env.envioStatus.textContent, onboardingConfig.fim.enviado);
  } finally { env.restore(); }
});

test('fechar o dialog limpa também os erros de campo', async () => {
  const env = mountFake({
    formEntries: () => comResposta('onb.esc_email', 'gsdfgds'),
    fetchImpl: async () => { throw new Error('não pode haver fetch'); },
  });
  try {
    await env.enviar.click();
    assert.ok('data-invalid' in env.fieldNodes['onb.esc_email'].attrs);
    for (const cb of env.dialog.listeners.close ?? []) cb();
    assert.ok(!('data-invalid' in env.fieldNodes['onb.esc_email'].attrs));
    assert.equal(env.form.resetCalls, 1);
  } finally { env.restore(); }
});
