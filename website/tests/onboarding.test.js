import test from 'node:test';
import assert from 'node:assert/strict';
import { onboardingContract, onboardingConfig } from '../content/onboarding.js';
import { CONTRACT_VERSION, contractBlocks, blockFields, matchesCondition } from '../services/onboarding.js';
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
    'onb.idiomas_outro',
    'onb.contacto_nome',
    'onb.contacto_email',
  ]);
});

test('todos os campos do Bloco A são obrigatórios', () => {
  for (const field of blocoA) {
    assert.equal(field.obrigatorio, true, field.chave);
  }
});

test('a V1 tem os seis blocos por esta ordem', () => {
  assert.deepEqual(contractBlocks(onboardingContract).map(bloco => bloco.id), [
    'loja', 'operacao', 'voz', 'escalamento', 'politicas', 'fontes',
  ]);
});

test('os campos obrigatórios são exatamente os decididos na V1', () => {
  // A regra: sem omissão segura, não inferível pela equipa e necessário para
  // configurar a loja sem voltar ao cliente. Se esta contagem mudar, muda por
  // decisão explícita — o teste é o registo dela.
  const incondicionais = todosCampos.filter(field => field.obrigatorio && !field.condicao).map(field => field.chave);
  assert.deepEqual(incondicionais, [
    'onb.nome_loja',
    'onb.website',
    'onb.mercado',
    'onb.idiomas',
    'onb.contacto_nome',
    'onb.contacto_email',
    'onb.caixa_apoio',
    'onb.fornecedor_email',
    'onb.plataforma',
    'onb.voz_assinatura',
    'onb.voz_tratamento',
    'onb.voz_tom',
    'onb.pol_entrega',
    'onb.pol_portes',
    'onb.pol_devolucao_dias',
    'onb.pol_devolucao_portes',
  ]);
  // Obrigatórios só sob condição: o gate certo ativa a exigência.
  assert.deepEqual(todosCampos.filter(field => field.obrigatorio && field.condicao).map(field => field.chave), [
    'onb.idiomas_outro',
    'onb.fornecedor_email_outro',
    'onb.plataforma_outra',
    'onb.shopify_dominio',
  ]);
  assert.equal(todosCampos.length, 31);
});

test('toda a condicao aponta para um campo que existe no contrato', () => {
  for (const field of todosCampos.filter(field => field.condicao)) {
    assert.ok(byKey(field.condicao.campo), `${field.chave} depende de ${field.condicao.campo}, que não existe`);
    assert.ok(typeof field.condicao.igual === 'string', field.chave);
  }
});

test('campos condicionais nascem escondidos e sem required no markup', () => {
  for (const field of todosCampos.filter(field => field.condicao)) {
    const html = renderField(field);
    assert.match(html, /<div class="field" data-campo="[^"]+" hidden>/, field.chave);
    assert.doesNotMatch(html, /required/, field.chave);
  }
});

test('matchesCondition: igualdade simples, multi-seleção e gate por responder', () => {
  const cond = { campo: 'onb.plataforma', igual: 'Shopify' };
  assert.equal(matchesCondition(cond, ['Shopify']), true);
  assert.equal(matchesCondition(cond, ['shopify']), true, 'ignora maiúsculas');
  assert.equal(matchesCondition(cond, ['WooCommerce']), false);
  assert.equal(matchesCondition(cond, []), false, 'gate por responder deixa o campo inativo');
  assert.equal(matchesCondition(cond, undefined), false);
  // Multi-seleção: basta um dos valores marcados corresponder.
  const idiomas = { campo: 'onb.idiomas', igual: 'Outro' };
  assert.equal(matchesCondition(idiomas, ['PT', 'Outro']), true);
  assert.equal(matchesCondition(idiomas, ['PT', 'EN']), false);
  assert.equal(matchesCondition(null, ['qualquer']), true, 'sem condição está sempre ativo');
});

test('as escolhas dos novos campos de escolha única são as da especificação', () => {
  assert.deepEqual(byKey('onb.fornecedor_email').escolhas, ['Microsoft 365 / Outlook', 'Gmail / Google Workspace', 'Outro']);
  assert.deepEqual(byKey('onb.plataforma').escolhas, ['Shopify', 'WooCommerce', 'Outra']);
  assert.deepEqual(byKey('onb.voz_tratamento').escolhas, ['Você', 'Tu']);
  assert.deepEqual(byKey('onb.voz_tom').escolhas, ['Direto', 'Equilibrado', 'Caloroso']);
  assert.deepEqual(byKey('onb.pol_devolucao_portes').escolhas, ['O cliente paga', 'A loja paga', 'Depende do motivo']);
});

test('texto_longo rende textarea e numero rende input numérico com o passo certo', () => {
  assert.match(renderField(byKey('onb.voz_evitar')), /<textarea[^>]*name="onb\.voz_evitar"/);
  const limiar = renderField(byKey('onb.esc_limiar_eur'));
  assert.match(limiar, /type="number"/);
  assert.match(limiar, /min="0"/);
  assert.match(limiar, /step="any"/, 'valores monetários aceitam decimais');
  assert.doesNotMatch(limiar, /required/);
  const dias = renderField(byKey('onb.pol_devolucao_dias'));
  assert.match(dias, /type="number"[^>]*required/);
  assert.match(dias, /step="1"/, 'dias são inteiros');
});

test('nenhum campo pede segredos, e o Bloco B diz como se configuram', () => {
  // Passwords, chaves de API, tokens e credenciais nunca entram no formulário
  // (criar_loja.py trata-os à parte, por canal seguro).
  for (const field of todosCampos) {
    assert.doesNotMatch(field.chave + ' ' + field.pergunta, /password|palavra-passe|secret|token|api.?key|credencial/i, field.chave);
  }
  const operacao = contractBlocks(onboardingContract).find(bloco => bloco.id === 'operacao');
  assert.match(operacao.nota, /nunca/i);
  assert.match(operacao.nota, /canal seguro/i);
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
  // contrato faz este teste falhar. A única exceção declarada é `notas`, o
  // honeypot anti-spam: nunca é resposta, nunca entra no payload (o serializer
  // só lê onb.*) e o servidor recusa-o preenchido. O nome é propositadamente
  // neutro — `empresa` era interpretado pelo autofill como organização.
  const html = renderOnboardingDialog();
  const nomes = [...new Set([...html.matchAll(/name="([^"]+)"/g)].map(m => m[1]))];
  assert.ok(nomes.length, 'o dialog devia ter campos');
  assert.ok(!nomes.includes('empresa'), 'o honeypot já não usa o nome empresa');
  for (const nome of nomes) {
    if (nome === 'notas') continue;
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
