import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { onRequestPost, onRequest } from '../functions/api/onboarding.js';
import { fakeD1, postJson, RESPOSTAS_COMPLETAS } from './fake-d1.js';

const URL_ONB = 'https://site.example/api/onboarding';

async function submeter(body, { headers } = {}) {
  const DB = fakeD1();
  const response = await onRequestPost({ request: postJson(URL_ONB, body, headers), env: { DB } });
  return { response, DB };
}

const valido = () => ({ contrato: 2, respostas: { ...RESPOSTAS_COMPLETAS }, empresa: '' });

test('onboarding válido é persistido no formato canónico do importador', async () => {
  const { response, DB } = await submeter(valido());
  assert.equal(response.status, 202);
  const recibo = await response.json();
  assert.equal(recibo.accepted, true);
  const linha = DB.tabelas.onboardings[0];
  assert.equal(linha.estado, 'recebido');
  assert.ok(!Number.isNaN(Date.parse(linha.created_at)));
  const payload = JSON.parse(linha.payload);
  assert.deepEqual(Object.keys(payload), ['contrato', 'respostas']);
  assert.equal(payload.contrato, 2);
  // Normalização igual à do Python: números tipados, email em minúsculas.
  assert.equal(payload.respostas['onb.pol_devolucao_dias'], 30);
  assert.equal(payload.respostas['onb.esc_limiar_eur'], 200);
  assert.equal(payload.respostas['onb.contacto_email'], 'ana@loja-prova.example');
  assert.ok(!('empresa' in payload.respostas));

  // O fixture é exatamente este payload: o teste Python importa-o com
  // criar_loja.py --importar e prova a compatibilidade ponta a ponta.
  const fixture = JSON.parse(await readFile(new URL('./fixtures/onboarding-api.json', import.meta.url), 'utf8'));
  assert.deepEqual(payload, fixture);
});

test('versão de contrato incompatível é recusada', async () => {
  for (const contrato of [1, 3, '2', undefined]) {
    const { response, DB } = await submeter({ ...valido(), contrato });
    assert.equal(response.status, 400, String(contrato));
    assert.equal(DB.tabelas.onboardings.length, 0);
  }
});

test('segredos não entram: chaves fora do contrato recusam tudo', async () => {
  const tentativas = [
    { ...valido(), respostas: { ...RESPOSTAS_COMPLETAS, ANTHROPIC_API_KEY: 'sk-ant-xxx' } },
    { ...valido(), respostas: { ...RESPOSTAS_COMPLETAS, 'onb.password': 'segredo' } },
    { ...valido(), token: 'abc123' },
  ];
  for (const body of tentativas) {
    const { response, DB } = await submeter(body);
    assert.equal(response.status, 400);
    assert.equal(DB.tabelas.onboardings.length, 0);
  }
});

test('tipos errados, escolhas fora das opções e gates fechados são recusados', async () => {
  const casos = [
    { 'onb.mercado': 'Atlântida' },                                  // escolha fora das opções
    { 'onb.idiomas': 'PT' },                                         // multipla tem de ser lista
    { 'onb.idiomas': ['PT', 'Klingon'] },                            // item fora das opções
    { 'onb.pol_devolucao_dias': 'trinta' },                          // número inválido
    { 'onb.pol_devolucao_dias': 30.5 },                              // inteiro exigido
    { 'onb.contacto_email': 'sem-arroba' },                          // email inválido
    { 'onb.website': 'loja-prova.example' },                         // url sem esquema
    { 'onb.idiomas': ['PT'], 'onb.idiomas_outro': 'Alemão' },        // condição fechada
    { 'onb.voz_tom': ['Direto'] },                                   // escolha não é lista
  ];
  for (const respostas of casos) {
    const { response, DB } = await submeter({ contrato: 2, respostas: { ...RESPOSTAS_COMPLETAS, ...respostas } });
    assert.equal(response.status, 400, JSON.stringify(respostas));
    assert.equal(DB.tabelas.onboardings.length, 0);
  }
});

test('respostas vazias são retiradas, como no importador Python', async () => {
  const { response, DB } = await submeter({
    contrato: 2,
    respostas: { ...RESPOSTAS_COMPLETAS, 'onb.voz_saudacao': '   ', 'onb.font_url_faq': '', 'onb.esc_temas_extra': [] },
  });
  assert.equal(response.status, 202);
  const payload = JSON.parse(DB.tabelas.onboardings[0].payload);
  for (const chave of ['onb.voz_saudacao', 'onb.font_url_faq', 'onb.esc_temas_extra'])
    assert.ok(!(chave in payload.respostas), chave);
});

test('o 400 de validação de campo é estruturado: campo + mensagem segura', async () => {
  const { response, DB } = await submeter({
    contrato: 2,
    respostas: { ...RESPOSTAS_COMPLETAS, 'onb.esc_email': 'gsdfgds' },
  });
  assert.equal(response.status, 400);
  const corpo = await response.json();
  assert.equal(corpo.accepted, false);
  assert.equal(corpo.campo, 'onb.esc_email', 'o frontend consegue ancorar o erro no campo');
  assert.equal(corpo.erro, 'Introduza um endereço de email válido.');
  assert.ok(!corpo.erro.includes('onb.'), 'a mensagem não mostra a chave interna');
  assert.ok(!corpo.erro.includes('gsdfgds'), 'a mensagem não devolve o valor submetido');
  assert.deepEqual(Object.keys(corpo).sort(), ['accepted', 'campo', 'erro'], 'sem internals extra');
  assert.equal(DB.tabelas.onboardings.length, 0);
});

test('erros de envelope (versão, chaves desconhecidas) não trazem campo', async () => {
  for (const body of [
    { ...valido(), contrato: 1 },
    { ...valido(), respostas: { ...RESPOSTAS_COMPLETAS, 'onb.password': 'segredo' } },
  ]) {
    const { response } = await submeter(body);
    assert.equal(response.status, 400);
    const corpo = await response.json();
    assert.ok(!('campo' in corpo), JSON.stringify(corpo));
    assert.ok(typeof corpo.erro === 'string' && corpo.erro.length > 0);
  }
});

test('payload excessivo dá 413', async () => {
  const { response, DB } = await submeter({
    contrato: 2,
    respostas: { ...RESPOSTAS_COMPLETAS, 'onb.voz_evitar': 'x'.repeat(70 * 1024) },
  });
  assert.equal(response.status, 413);
  assert.equal(DB.tabelas.onboardings.length, 0);
});

test('honeypot preenchido finge sucesso e não persiste nada', async () => {
  const { response, DB } = await submeter({ ...valido(), empresa: 'Spam Bot' });
  assert.equal(response.status, 202);
  assert.equal(DB.tabelas.onboardings.length, 0);
});

test('payload que não é objeto, Origin externo e outros métodos são recusados', async () => {
  let { response } = await submeter([1, 2, 3]);
  assert.equal(response.status, 400);
  ({ response } = await submeter(valido(), { headers: { Origin: 'https://evil.example' } }));
  assert.equal(response.status, 403);
  assert.equal(onRequest().status, 405);
});
