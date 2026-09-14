import test from 'node:test';
import assert from 'node:assert/strict';
import { onboardingContract } from '../content/onboarding.js';
import { validateOnboardingEntries } from '../services/onboarding.js';
import { analisarRespostas } from '../services/validar-respostas.js';
import { RESPOSTAS_COMPLETAS } from './fake-d1.js';

// As entradas tal como o FormData as entrega: pares chave/valor, com os
// múltiplos repetidos. RESPOSTAS_COMPLETAS é o mesmo fixture que a API aceita
// e que o importador Python lê — se aqui falha, falha em todo o lado.
const entradasCompletas = () => [
  ...Object.entries(RESPOSTAS_COMPLETAS).flatMap(([chave, valor]) =>
    Array.isArray(valor) ? valor.map(item => [chave, item]) : [[chave, valor]]),
  ['notas', ''],
];

const comResposta = (chave, valor) => {
  const base = entradasCompletas().filter(([k]) => k !== chave);
  if (valor !== undefined) base.push(...(Array.isArray(valor) ? valor.map(v => [chave, v]) : [[chave, valor]]));
  return base;
};

const erroDe = (erros, chave) => erros.find(erro => erro.chave === chave);

test('um formulário completo e válido não tem erros', () => {
  assert.deepEqual(validateOnboardingEntries(entradasCompletas(), onboardingContract), []);
});

test('esc_email inválido é erro de campo com mensagem amigável; válido passa', () => {
  for (const mau of ['gsdfgds', 'sem-arroba', 'sem-ponto@exemplo']) {
    const erros = validateOnboardingEntries(comResposta('onb.esc_email', mau), onboardingContract);
    const erro = erroDe(erros, 'onb.esc_email');
    assert.ok(erro, mau);
    assert.equal(erro.regra, 'email');
    assert.equal(erro.mensagem, 'Introduza um endereço de email válido.');
    assert.ok(!erro.mensagem.includes('onb.'), 'a mensagem nunca mostra a chave interna');
  }
  for (const bom of ['escalamento@loja.example', 'a.b+tag@sub.dominio.pt'])
    assert.deepEqual(validateOnboardingEntries(comResposta('onb.esc_email', bom), onboardingContract), [], bom);
});

test('todos os campos email do contrato são validados pela mesma regra', () => {
  for (const chave of ['onb.contacto_email', 'onb.caixa_apoio', 'onb.esc_email']) {
    const erros = validateOnboardingEntries(comResposta(chave, 'gsdfgds'), onboardingContract);
    assert.equal(erroDe(erros, chave)?.regra, 'email', chave);
  }
});

test('URL sem esquema é bloqueado; com http(s) passa', () => {
  for (const mau of ['loja.example', 'www.loja.example', 'ftp://loja.example']) {
    const erro = erroDe(validateOnboardingEntries(comResposta('onb.website', mau), onboardingContract), 'onb.website');
    assert.ok(erro, mau);
    assert.equal(erro.regra, 'url');
    assert.equal(erro.mensagem, 'Introduza um endereço válido, por exemplo https://exemplo.pt.');
  }
  for (const bom of ['https://loja.example', 'http://loja.example/pagina?x=1'])
    assert.deepEqual(validateOnboardingEntries(comResposta('onb.website', bom), onboardingContract), [], bom);
});

test('número inválido e inteiro com decimais são bloqueados', () => {
  const naoNumero = erroDe(validateOnboardingEntries(comResposta('onb.pol_devolucao_dias', 'trinta'), onboardingContract), 'onb.pol_devolucao_dias');
  assert.equal(naoNumero?.regra, 'numero');
  assert.equal(naoNumero?.mensagem, 'Introduza um número.');
  const decimal = erroDe(validateOnboardingEntries(comResposta('onb.pol_devolucao_dias', '30.5'), onboardingContract), 'onb.pol_devolucao_dias');
  assert.equal(decimal?.regra, 'inteiro');
  assert.equal(decimal?.mensagem, 'Introduza um número inteiro.');
  // O limiar monetário não é inteiro: decimais passam, tal como no servidor.
  assert.deepEqual(validateOnboardingEntries(comResposta('onb.esc_limiar_eur', '199.90'), onboardingContract), []);
  // Vírgula decimal e símbolo do euro são aceites, como no servidor/Python.
  assert.deepEqual(validateOnboardingEntries(comResposta('onb.esc_limiar_eur', '199,90 €'), onboardingContract), []);
});

test('número: representações que não são do formulário são recusadas', () => {
  // Number() sozinho aceitaria cada um destes ("€"→0, "0x10"→16, Infinity);
  // o Python recusa-os todos e o JS fica alinhado.
  for (const mau of ['€', '€ €', '0x10', 'NaN', 'nan', 'Infinity', 'inf', '-inf', '1e5', '1_000', '1€0', '+5']) {
    const erro = erroDe(validateOnboardingEntries(comResposta('onb.pol_devolucao_dias', mau), onboardingContract), 'onb.pol_devolucao_dias');
    assert.equal(erro?.regra, 'numero', mau);
    assert.equal(erro?.mensagem, 'Introduza um número.', mau);
  }
  // Os formatos que uma pessoa realmente escreve continuam válidos.
  for (const bom of ['30', '30,5', '30.5', '€30', '30 €', '€ 30,5 €', '-5', '30.', '.5'])
    assert.deepEqual(validateOnboardingEntries(comResposta('onb.esc_limiar_eur', bom), onboardingContract), [], bom);
});

test('número tipado não-finito é recusado também no modo do servidor', () => {
  // Um payload artesanal não passa pelo JSON, mas analisarRespostas é também
  // chamada com valores já tipados — NaN/Infinity não podem canonizar.
  for (const mau of [Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY]) {
    const { erros } = analisarRespostas({ 'onb.pol_devolucao_dias': mau }, onboardingContract);
    assert.equal(erros[0]?.regra, 'numero', String(mau));
  }
});

test('tipo errado num campo de texto é erro de tipo, não de tamanho', () => {
  // Payload artesanal: antes caía na mensagem "excede o tamanho permitido".
  const { erros } = analisarRespostas(
    { 'onb.nome_loja': 42, 'onb.esc_email': ['a@b.c'], 'onb.font_url_faq': { url: 'x' } },
    onboardingContract);
  assert.equal(erros.length, 3);
  for (const erro of erros) {
    assert.equal(erro.regra, 'tipo', erro.chave);
    assert.equal(erro.mensagem, 'O valor deste campo tem de ser texto.', erro.chave);
  }
});

test('campo obrigatório vazio ou ausente é bloqueado', () => {
  for (const entradas of [comResposta('onb.nome_loja', ''), comResposta('onb.nome_loja', '   '), comResposta('onb.nome_loja', undefined)]) {
    const erro = erroDe(validateOnboardingEntries(entradas, onboardingContract), 'onb.nome_loja');
    assert.ok(erro, JSON.stringify(entradas[0]));
    assert.equal(erro.regra, 'obrigatorio');
    assert.equal(erro.mensagem, 'Preencha este campo.');
  }
  // Multi-seleção obrigatória sem nenhuma opção.
  const idiomas = erroDe(validateOnboardingEntries(comResposta('onb.idiomas', undefined).filter(([k]) => k !== 'onb.idiomas_outro'), onboardingContract), 'onb.idiomas');
  assert.equal(idiomas?.regra, 'obrigatorio');
  assert.equal(idiomas?.mensagem, 'Selecione pelo menos uma opção.');
});

test('obrigatório condicional só conta com o gate ativo', () => {
  // Sem «Outro» nos idiomas, onb.idiomas_outro não é exigido.
  const semOutro = comResposta('onb.idiomas', ['PT', 'EN']).filter(([k]) => k !== 'onb.idiomas_outro');
  assert.deepEqual(validateOnboardingEntries(semOutro, onboardingContract), []);
  // Com «Outro», passa a ser exigido.
  const comOutroVazio = comResposta('onb.idiomas', ['PT', 'Outro']).filter(([k]) => k !== 'onb.idiomas_outro');
  assert.equal(erroDe(validateOnboardingEntries(comOutroVazio, onboardingContract), 'onb.idiomas_outro')?.regra, 'obrigatorio');
});

test('campos opcionais vazios continuam válidos', () => {
  let entradas = entradasCompletas();
  for (const opcional of ['onb.voz_saudacao', 'onb.voz_evitar', 'onb.esc_limiar_eur', 'onb.esc_temas_extra', 'onb.esc_email', 'onb.esc_nunca_prometer', 'onb.pol_reembolso', 'onb.pol_garantia', 'onb.font_url_politicas', 'onb.font_url_faq', 'onb.font_materiais'])
    entradas = entradas.filter(([k]) => k !== opcional);
  // Vazio explícito (o FormData manda sempre string, mesmo vazia).
  entradas.push(['onb.esc_email', ''], ['onb.font_url_faq', '   ']);
  assert.deepEqual(validateOnboardingEntries(entradas, onboardingContract), []);
});

test('escolha fora das opções é bloqueada; a do contrato passa', () => {
  const erro = erroDe(validateOnboardingEntries(comResposta('onb.mercado', 'Atlântida'), onboardingContract), 'onb.mercado');
  assert.equal(erro?.regra, 'opcoes');
  assert.equal(erro?.mensagem, 'Escolha uma das opções apresentadas.');
  assert.deepEqual(validateOnboardingEntries(comResposta('onb.mercado', 'Internacional'), onboardingContract), []);
});

test('texto acima do limite do contrato é bloqueado com o limite na mensagem', () => {
  const erro = erroDe(validateOnboardingEntries(comResposta('onb.voz_evitar', 'x'.repeat(2001)), onboardingContract), 'onb.voz_evitar');
  assert.equal(erro?.regra, 'tamanho');
  assert.match(erro?.mensagem, /máximo de 2000 caracteres/);
});

test('resposta a pergunta com a condição fechada é bloqueada', () => {
  // idiomas sem «Outro» mas idiomas_outro preenchido: o servidor recusa e o
  // browser assinala o campo em vez de enviar.
  const entradas = comResposta('onb.idiomas', ['PT']);
  const erro = erroDe(validateOnboardingEntries(entradas, onboardingContract), 'onb.idiomas_outro');
  assert.equal(erro?.regra, 'condicao');
});

test('o modo do servidor não exige obrigatórios e canoniza como antes', () => {
  // analisarRespostas sem exigirObrigatorios é o que a Function corre: omissões
  // não são erro (o importador regista-as), mas o formato continua a ser.
  const { limpas, erros } = analisarRespostas({ 'onb.esc_email': 'A@Loja.EXAMPLE', 'onb.pol_devolucao_dias': '30' }, onboardingContract);
  assert.deepEqual(erros, []);
  assert.equal(limpas['onb.esc_email'], 'a@loja.example', 'email canonizado em minúsculas');
  assert.equal(limpas['onb.pol_devolucao_dias'], 30, 'número tipado');
  const { erros: erroEmail } = analisarRespostas({ 'onb.esc_email': 'gsdfgds' }, onboardingContract);
  assert.equal(erroEmail[0].chave, 'onb.esc_email');
  assert.equal(erroEmail[0].regra, 'email');
});
