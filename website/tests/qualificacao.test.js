import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { CONTRACT_VERSION, STEP_KEYS, loadContract, isActive, visibleFields, pruneAnswers, siteFields, stepFields, answeredPairs } from '../services/qualificacao.js';
import { renderField, renderStep, fieldId } from '../components/qualificacao.js';
import { renderLeadDialog } from '../components/dialogs.js';
import { CONTACT_FIELDS } from '../services/leads.js';

const contract = JSON.parse(readFileSync(fileURLToPath(new URL('../content/qualificacao.json', import.meta.url)), 'utf8'));
const fields = siteFields(contract);
const byKey = key => contract.campos.find(field => field.chave === key);
const ok = data => ({ ok: true, json: async () => data });

// The gate and its two answers, read from the contract instead of retyped, so a
// wording change in admissao/campos.py does not silently make these tests lie.
const GATE = 'qual.fornecedor_email';
const GMAIL = byKey(GATE).escolhas.find(choice => /gmail/i.test(choice));
const OUTRO = byKey(GATE).escolhas.find(choice => /outro/i.test(choice));
const WORKSPACE = byKey('qual.gmail_tipo').escolhas.find(choice => /workspace/i.test(choice));

test('o contrato tem a versão que este código sabe ler', () => {
  assert.equal(contract.contrato, CONTRACT_VERSION);
  assert.ok(Array.isArray(contract.campos) && contract.campos.length);
});

test('cada chave que o site mostra existe no contrato', () => {
  // A guarda contra uma segunda lista de campos: o site escolhe quais mostra,
  // mas nunca inventa um que o contrato não defina.
  for (const [step, keys] of Object.entries(STEP_KEYS)) {
    for (const key of keys) {
      assert.ok(byKey(key), `${step}: ${key} não existe no contrato`);
    }
    assert.equal(stepFields(contract, step).length, keys.length);
  }
});

test('a pergunta condicional fica inativa enquanto a porta não for respondida', () => {
  const visible = visibleFields(fields, {}).map(field => field.chave);
  assert.ok(visible.includes(GATE));
  assert.ok(!visible.includes('qual.gmail_tipo'));
  assert.ok(!visible.includes('qual.outro_fornecedor'));
});

test('a condição aceita o valor em minúsculas e com espaços', () => {
  const answers = { [GATE]: '  ' + GMAIL.toUpperCase() + ' ' };
  assert.ok(isActive(byKey('qual.gmail_tipo'), fields, answers));
});

test('a condição aceita `igual` como lista, e não só como texto', () => {
  const campo = { chave: 'x', condicao: { campo: GATE, igual: ['nada', GMAIL], diferente: null } };
  assert.ok(isActive(campo, [...fields, campo], { [GATE]: GMAIL }));
  assert.ok(!isActive(campo, [...fields, campo], { [GATE]: OUTRO }));
});

test('a cadeia de segundo nível: gmail_admin depende de duas portas', () => {
  const admin = byKey('qual.gmail_admin');
  // A porta directa respondida, mas a porta da porta não: continua inativa.
  assert.ok(!isActive(admin, fields, { 'qual.gmail_tipo': WORKSPACE }));
  assert.ok(isActive(admin, fields, { [GATE]: GMAIL, 'qual.gmail_tipo': WORKSPACE }));
});

test('a resposta de um ramo abandonado é descartada', () => {
  const answers = { [GATE]: GMAIL, 'qual.gmail_tipo': WORKSPACE, 'qual.gmail_admin': 'Ana' };
  assert.equal(Object.keys(pruneAnswers(fields, answers)).length, 3);
  const trocou = pruneAnswers(fields, { ...answers, [GATE]: OUTRO });
  assert.deepEqual(Object.keys(trocou), [GATE]);
});

test('só as respostas visíveis entram no resumo, com a redação do contrato', () => {
  const pairs = answeredPairs(fields, { [GATE]: GMAIL, 'qual.gmail_admin': 'Ana' });
  assert.deepEqual(pairs, [[byKey(GATE).pergunta, GMAIL]]);
});

test('contrato ausente, inválido ou de versão desconhecida é tratado como ausente', async () => {
  const casos = [
    () => { throw new Error('sem rede') },
    async () => ({ ok: false }),
    async () => ok({ contrato: 999, campos: [{}] }),
    async () => ok({ contrato: CONTRACT_VERSION, campos: [] }),
    async () => ok(null),
    async () => ({ ok: true, json: async () => { throw new Error('HTML em vez de JSON') } }),
  ];
  for (const fetchImpl of casos) {
    assert.equal(await loadContract('content/qualificacao.json', { fetchImpl }), null);
  }
  assert.equal((await loadContract('x', { fetchImpl: async () => ok(contract) })).contrato, CONTRACT_VERSION);
});

test('o markup escapa o conteúdo do contrato e liga rótulo a controlo', () => {
  const html = renderField({ chave: 'qual.x', tipo: 'texto', pergunta: 'A <b>pergunta</b>', escolhas: [], ajuda: '', exemplo: '', condicao: null });
  assert.ok(html.includes('&lt;b&gt;'));
  assert.ok(!html.includes('<b>'));
  assert.ok(html.includes('for="' + fieldId('qual.x') + '"'));
});

test('poucas escolhas saem em radios, muitas saem em select', () => {
  assert.match(renderField(byKey(GATE)), /role="radiogroup"/);
  assert.match(renderField(byKey('qual.ferramenta_equipa')), /<select/);
  assert.equal(renderStep(stepFields(contract, 'contexto')).match(/class="field"/g).length, STEP_KEYS.contexto.length);
});

test('nenhum input do formulário escapa às duas categorias', () => {
  // A invariante que fecha a porta a uma terceira lista de campos: o que o
  // markup pré-renderizado recolhe são campos de contacto, e o que os passos
  // recolhem vem todo do contrato. Um input novo em qualquer dos dois lados sem
  // declaração faz este teste falhar. A única exceção declarada é `notas`, o
  // honeypot anti-spam: escondido, nunca persistido, e o servidor recusa-o
  // preenchido. O nome é propositadamente neutro — `empresa` era interpretado
  // pelo autofill como organização e preenchia a armadilha.
  const nomes = html => [...new Set([...html.matchAll(/name="([^"]+)"/g)].map(m => m[1]))].sort();
  assert.deepEqual(nomes(renderLeadDialog()), [...Object.keys(CONTACT_FIELDS), 'notas'].sort());
  const html = renderLeadDialog();
  assert.ok(!html.includes('name="empresa"'), 'o honeypot já não usa o nome empresa');
  assert.ok(!html.includes('id="lead-empresa"'), 'o honeypot já não usa o id lead-empresa');
  for (const nome of nomes(renderStep(siteFields(contract)))) {
    assert.ok(byKey(nome), nome + ' nao existe no contrato');
  }
});

test('o site nunca mostra qual.website, que o campo de contacto já cobre', () => {
  assert.ok(byKey('qual.website'), 'o contrato devia continuar a defini-lo');
  assert.ok(!Object.values(STEP_KEYS).flat().includes('qual.website'));
});
