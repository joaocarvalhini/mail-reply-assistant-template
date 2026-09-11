import test from 'node:test';
import assert from 'node:assert/strict';
import { onboardingContract, onboardingConfig } from '../content/onboarding.js';
import { CONTRACT_VERSION, contractBlocks, blockFields } from '../services/onboarding.js';
import { renderField, renderBlock, fieldId } from '../components/onboarding.js';
import { renderOnboardingDialog } from '../components/dialogs.js';

const blocoA = blockFields(onboardingContract, 'loja');
const todosCampos = contractBlocks(onboardingContract).flatMap(bloco => bloco.campos);
const byKey = key => todosCampos.find(field => field.chave === key);

test('o contrato de onboarding é próprio e separado do de qualificação', () => {
  assert.equal(onboardingContract.contrato, CONTRACT_VERSION);
  assert.ok(Array.isArray(onboardingContract.blocos) && onboardingContract.blocos.length);
  for (const bloco of contractBlocks(onboardingContract)) {
    for (const campo of bloco.campos) {
      assert.ok(campo.chave.startsWith('onb.'), `${campo.chave} tem de viver no espaço onb.*`);
    }
  }
});

test('o Bloco A é o primeiro e tem os campos da especificação, por ordem', () => {
  assert.equal(contractBlocks(onboardingContract)[0].id, 'loja');
  assert.deepEqual(blocoA.map(field => field.chave), [
    'onb.nome_loja',
    'onb.website',
    'onb.mercado',
    'onb.idiomas',
    'onb.contacto_nome',
    'onb.contacto_email',
  ]);
});

test('todos os campos do Bloco A são obrigatórios', () => {
  for (const field of blocoA) {
    assert.equal(field.obrigatorio, true, field.chave);
  }
});

test('as escolhas de mercado e idiomas são as da especificação', () => {
  assert.deepEqual(byKey('onb.mercado').escolhas, ['Portugal', 'Espanha', 'Portugal + UE', 'Internacional', 'Outro']);
  assert.deepEqual(byKey('onb.idiomas').escolhas, ['PT', 'EN', 'ES', 'FR', 'Outro']);
});

test('a copy visível é a especificada', () => {
  assert.equal(onboardingConfig.intro, 'Vamos começar pelo essencial. Parte desta informação poderá já estar preenchida com os dados que nos forneceu anteriormente.');
  assert.equal(onboardingConfig.seguinte, 'Seguinte');
  assert.equal(byKey('onb.contacto_nome').pergunta, 'Quem conhece melhor a forma como a equipa responde aos clientes?');
  assert.equal(byKey('onb.contacto_nome').ajuda, 'Esta pessoa será o nosso contacto caso seja necessário esclarecer alguma regra ou resposta.');
});

test('versão desconhecida ou forma inválida não rende blocos', () => {
  assert.deepEqual(contractBlocks(null), []);
  assert.deepEqual(contractBlocks({ contrato: 999, blocos: onboardingContract.blocos }), []);
  assert.deepEqual(contractBlocks({ contrato: CONTRACT_VERSION, blocos: [{ id: 'x', titulo: 'X', campos: [] }] }), []);
  assert.deepEqual(blockFields(onboardingContract, 'nao-existe'), []);
});

test('o markup escapa o conteúdo do contrato e liga rótulo a controlo', () => {
  const html = renderField({ chave: 'onb.x', tipo: 'texto', pergunta: 'A <b>pergunta</b>', obrigatorio: true, escolhas: [], ajuda: '', prefill: null });
  assert.ok(html.includes('&lt;b&gt;'));
  assert.ok(!html.includes('<b>'));
  assert.ok(html.includes('for="' + fieldId('onb.x') + '"'));
});

test('obrigatório leva required; opcional diz-se no rótulo', () => {
  assert.match(renderField(byKey('onb.nome_loja')), /required/);
  // Nenhum campo do Bloco A é opcional; o rótulo "(opcional)" testa-se com um
  // campo sintético para a regra continuar provada.
  const opcional = renderField({ chave: 'onb.extra', tipo: 'texto', pergunta: 'Campo extra', obrigatorio: false, escolhas: [], ajuda: '', prefill: null });
  assert.match(opcional, /\(opcional\)/);
  assert.doesNotMatch(opcional, /required/);
  assert.doesNotMatch(renderBlock(contractBlocks(onboardingContract)[0]), /\(opcional\)/);
});

test('loja, website, contacto operacional e email suportam prefill', () => {
  const slots = {
    'onb.nome_loja': 'loja',
    'onb.website': 'website',
    'onb.contacto_nome': 'contacto',
    'onb.contacto_email': 'email',
  };
  for (const field of blocoA) {
    const html = renderField(field);
    if (slots[field.chave]) {
      assert.ok(html.includes(`data-prefill="${slots[field.chave]}"`), field.chave);
    } else {
      assert.doesNotMatch(html, /data-prefill/, field.chave);
    }
  }
});

test('idiomas saem em checkboxes agrupados; mercado, com 5 opções, sai em select', () => {
  const idiomas = renderField(byKey('onb.idiomas'));
  assert.match(idiomas, /role="group"/);
  assert.equal(idiomas.match(/type="checkbox"/g).length, 5);
  assert.equal(new Set([...idiomas.matchAll(/name="([^"]+)"/g)].map(m => m[1])).size, 1);
  assert.match(renderField(byKey('onb.mercado')), /<select/);
  assert.match(renderField(byKey('onb.contacto_email')), /type="email"/);
  assert.match(renderField(byKey('onb.website')), /type="url"/);
});

test('obrigatório num multi-select é do grupo, não de cada checkbox', () => {
  // required nativo num checkbox exigiria marcar essa opção específica; a
  // obrigatoriedade do grupo ("pelo menos uma") viaja em data-required-group
  // e é validada no Seguinte.
  const idiomas = renderField(byKey('onb.idiomas'));
  assert.match(idiomas, /data-required-group/);
  assert.match(idiomas, /aria-required="true"/);
  assert.doesNotMatch(idiomas, /type="checkbox"[^>]*required/);
  const mercado = renderField(byKey('onb.mercado'));
  assert.match(mercado, /<select[^>]* required/);
});

test('a ajuda do contacto liga-se ao campo por aria-describedby', () => {
  const html = renderField(byKey('onb.contacto_nome'));
  const id = fieldId('onb.contacto_nome');
  assert.ok(html.includes(`id="${id}-hint"`));
  assert.ok(html.includes(`aria-describedby="${id}-hint"`));
});

test('nenhum input do dialog escapa ao contrato de onboarding', () => {
  // A mesma invariante do formulário de leads: um input novo sem declaração no
  // contrato faz este teste falhar.
  const nomes = [...new Set([...renderOnboardingDialog().matchAll(/name="([^"]+)"/g)].map(m => m[1]))];
  assert.ok(nomes.length, 'o dialog devia ter campos');
  for (const nome of nomes) {
    assert.ok(byKey(nome), nome + ' não existe no contrato de onboarding');
  }
});

test('o dialog tem uma secção por bloco, o passo final e a intro', () => {
  const html = renderOnboardingDialog();
  assert.equal(html.match(/class="lead-step"/g).length, contractBlocks(onboardingContract).length + 1);
  assert.ok(html.includes('data-step="fim"'));
  assert.ok(html.includes('aria-labelledby="onboarding-title"'));
  assert.ok(html.includes(onboardingConfig.intro));
  assert.ok(html.includes('aria-live="polite"'));
});
