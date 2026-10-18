// Passo 1 do wizard (§11.1): estado derivado, nunca flag; pré-preenchimento a
// partir do onboarding que o convite carrega (§7.1).

import assert from 'node:assert/strict';
import test from 'node:test';

import campos from '../content/campos.json' with { type: 'json' };
import mapa from '../content/onboarding-mapa.json' with { type: 'json' };
import {
  bloqueantesEmFalta, campoDoPasso1, condicaoAtiva, criticosPorConfirmar,
  estadoDoPasso1, utilizaveis, validarPayload,
} from '../src/wizard.js';
import {
  ESTADO_PRE_PREENCHIDO, lerOnboarding, nomeDaLoja, preencherDeOnboarding,
} from '../src/onboarding.js';
import { d1IntakeMemoria } from './d1-memoria.js';

const POR_CHAVE = new Map(campos.campos.map((c) => [c.chave, c]));

// Um payload com todos os bloqueantes respondidos e confirmados.
function payloadCompleto(extra = {}) {
  const entradas = {};
  for (const chave of campos.bloqueantes) {
    const campo = POR_CHAVE.get(chave);
    entradas[chave] = {
      valor: campo.escolhas.length ? campo.escolhas[0] : 'resposta',
      estado: 'confirmado',
      fonte: 'dashboard',
    };
  }
  return { campos: { ...entradas, ...extra } };
}

test('o passo nasce incompleto: sem desired config, faltam todos os bloqueantes', () => {
  const estado = estadoDoPasso1({ campos: {} });
  assert.equal(estado.completo, false);
  assert.deepEqual(estado.bloqueantes_em_falta, campos.bloqueantes);
  assert.deepEqual(estado.criticos_por_confirmar, []);
  assert.equal(estado.passo, 1);
});

test('bloqueantes respondidos e nenhum crítico indicado fecham o passo', () => {
  const estado = estadoDoPasso1(payloadCompleto());
  assert.deepEqual(estado.bloqueantes_em_falta, []);
  assert.deepEqual(estado.criticos_por_confirmar, []);
  assert.equal(estado.completo, true);
});

// admissao/validacao.em_falta_bloqueante(): só `indicado` e `confirmado`
// produzem valor. Desconhecido continua desconhecido.
test('um bloqueante por confirmar conta como respondido; desconhecido não', () => {
  const chave = campos.bloqueantes[0];
  const indicado = payloadCompleto();
  indicado.campos[chave] = { valor: 'x', estado: 'indicado', fonte: 'onboarding' };
  assert.deepEqual(bloqueantesEmFalta(indicado), []);

  const desconhecido = payloadCompleto();
  desconhecido.campos[chave] = { valor: 'x', estado: 'desconhecido', fonte: null };
  assert.deepEqual(bloqueantesEmFalta(desconhecido), [chave]);

  const vazio = payloadCompleto();
  vazio.campos[chave] = { valor: '', estado: 'confirmado', fonte: null };
  assert.deepEqual(bloqueantesEmFalta(vazio), [chave]);
});

// admissao/validacao.criticos_por_confirmar(): indicado chega para
// pré-visualizar; para produção tem de haver alguém que confirmou.
test('um crítico apenas indicado bloqueia o passo; desconhecido não', () => {
  const critico = campos.campos.find((c) => c.critico && c.condicao === null);
  const indicado = payloadCompleto({
    [critico.chave]: { valor: 'x', estado: 'indicado', fonte: 'onboarding' },
  });
  assert.deepEqual(criticosPorConfirmar(indicado), [critico.chave]);
  assert.equal(estadoDoPasso1(indicado).completo, false);

  const confirmado = payloadCompleto({
    [critico.chave]: { valor: 'x', estado: 'confirmado', fonte: 'dashboard' },
  });
  assert.deepEqual(criticosPorConfirmar(confirmado), []);
  assert.equal(estadoDoPasso1(confirmado).completo, true);

  // Um crítico que ninguém respondeu não bloqueia o passo 1 — é trabalho do
  // passo 4, e não se inventa aqui uma regra mais apertada que a do domínio.
  assert.deepEqual(criticosPorConfirmar(payloadCompleto()), []);
});

test('um crítico condicional só conta com a porta aberta', () => {
  const condicional = campos.campos.find((c) => c.critico && c.condicao?.igual);
  const porta = condicional.condicao;
  const esperado = Array.isArray(porta.igual) ? porta.igual[0] : porta.igual;

  const fechada = payloadCompleto({
    [condicional.chave]: { valor: 'x', estado: 'indicado', fonte: 'onboarding' },
  });
  assert.deepEqual(criticosPorConfirmar(fechada), []);

  const aberta = payloadCompleto({
    [porta.campo]: { valor: esperado, estado: 'confirmado', fonte: 'dashboard' },
    [condicional.chave]: { valor: 'x', estado: 'indicado', fonte: 'onboarding' },
  });
  assert.deepEqual(criticosPorConfirmar(aberta), [condicional.chave]);
});

test('condicaoAtiva segue a semântica de admissao/campos.Condicao', () => {
  assert.equal(condicaoAtiva(null, {}), true);
  assert.equal(condicaoAtiva({ campo: 'a', igual: 'sim', diferente: null }, {}), false);
  assert.equal(condicaoAtiva({ campo: 'a', igual: 'sim', diferente: null }, { a: 'Sim' }), true);
  assert.equal(condicaoAtiva({ campo: 'a', igual: ['sim', 'talvez'], diferente: null }, { a: ' TALVEZ ' }), true);
  assert.equal(condicaoAtiva({ campo: 'a', igual: null, diferente: 'nao' }, { a: 'sim' }), true);
  assert.equal(condicaoAtiva({ campo: 'a', igual: null, diferente: 'nao' }, { a: 'Não'.toLowerCase() }), true);
  assert.equal(condicaoAtiva({ campo: 'a', igual: null, diferente: 'nao' }, { a: 'nao' }), false);
  // Uma lista não ativa nada: os dez campos-porta são sim_nao ou escolha, e
  // converter listas a texto seria uma regra que os dois lados não partilham.
  assert.equal(condicaoAtiva({ campo: 'a', igual: 'pt', diferente: null }, { a: ['pt'] }), false);
});

test('o passo apresenta os bloqueantes e os críticos por confirmar, e mais nada', () => {
  const critico = campos.campos.find((c) => c.critico && c.condicao === null);
  const payload = payloadCompleto({
    [critico.chave]: { valor: 'x', estado: 'indicado', fonte: 'onboarding' },
  });
  const chaves = campoDoPasso1(payload).map((c) => c.chave);
  assert.deepEqual([...chaves].sort(), [...campos.bloqueantes, critico.chave].sort());
});

test('utilizaveis devolve só o que tem valor e estado utilizável', () => {
  const valores = utilizaveis({
    campos: {
      'neg.nome_comercial': { valor: 'Loja', estado: 'confirmado' },
      'voz.saudacao': { valor: 'Olá', estado: 'indicado' },
      'voz.assinatura': { valor: 'Equipa', estado: 'desconhecido' },
      'dev.prazo_dias': { valor: null, estado: 'confirmado' },
      'esc.quem_recebe': { valor: 'x', estado: 'nao_aplicavel' },
    },
  });
  assert.deepEqual(valores, { 'neg.nome_comercial': 'Loja', 'voz.saudacao': 'Olá' });
});

// ── Pré-preenchimento a partir do onboarding ────────────────────────────────

const ONBOARDING = {
  contrato: 2,
  respostas: {
    'onb.nome_loja': 'Cerâmica do Norte',
    'onb.website': 'https://ceramica.example',
    'onb.voz_saudacao': 'Olá',
    'onb.voz_assinatura': 'Equipa da Cerâmica',
    'onb.esc_limiar_eur': 150,
    'onb.pol_devolucao_dias': '14 dias',
    'onb.mercado': 'Portugal',
    'onb.idiomas': ['PT', 'EN'],
  },
};

test('o onboarding pré-preenche as entradas diretas, em estado indicado', () => {
  const { campos: preenchidos } = preencherDeOnboarding(ONBOARDING);
  assert.equal(preenchidos['neg.nome_comercial'].valor, 'Cerâmica do Norte');
  assert.equal(preenchidos['neg.nome_comercial'].estado, ESTADO_PRE_PREENCHIDO);
  assert.equal(preenchidos['neg.nome_comercial'].fonte, 'onboarding');
  assert.equal(preenchidos['qual.nome_loja'].valor, 'Cerâmica do Norte'); // dois destinos
  assert.equal(preenchidos['voz.saudacao'].valor, 'Olá');
  assert.equal(preenchidos['esc.limiar_urgencia_eur'].valor, 150);
});

test('o que precisa de transformação não é adivinhado — é listado com a razão', () => {
  const { campos: preenchidos, por_responder: porResponder } = preencherDeOnboarding(ONBOARDING);
  assert.equal(preenchidos['dev.prazo_dias'], undefined); // transformado
  assert.equal(preenchidos['qual.idiomas'], undefined); // transformado
  const chaves = porResponder.map((p) => p.chave);
  assert.ok(chaves.includes('onb.pol_devolucao_dias'));
  assert.ok(chaves.includes('onb.mercado')); // sem_destino
  for (const entrada of porResponder) assert.ok(entrada.motivo.length > 0);
});

test('a configuração da equipa entra com a sua proveniência', () => {
  const { campos: preenchidos } = preencherDeOnboarding(ONBOARDING);
  for (const [chave, valor] of Object.entries(mapa.da_equipa)) {
    assert.equal(preenchidos[chave].valor, valor);
    assert.equal(preenchidos[chave].fonte, 'configuracao da equipa');
    assert.equal(preenchidos[chave].estado, ESTADO_PRE_PREENCHIDO);
  }
});

// O pré-preenchimento não fecha o passo sozinho: é isso que obriga a haver
// alguém que confirmou, e a responder o que o onboarding não sabe.
test('o passo pré-preenchido continua por fechar', () => {
  const estado = estadoDoPasso1({ campos: preencherDeOnboarding(ONBOARDING).campos });
  assert.equal(estado.completo, false);
  assert.ok(estado.bloqueantes_em_falta.includes('esc.frequencia_urgente'));
  assert.ok(estado.bloqueantes_em_falta.includes('dev.prazo_dias'));
  assert.ok(!estado.bloqueantes_em_falta.includes('neg.nome_comercial'));
});

test('sem nome no onboarding não há loja, e diz-se porquê', () => {
  assert.throws(() => nomeDaLoja(null), { estado: 409 });
  assert.throws(() => nomeDaLoja({ respostas: {} }), { estado: 409 });
  assert.equal(nomeDaLoja(ONBOARDING), 'Cerâmica do Norte');
});

// ── Leitura do onboarding na INTAKE D1 ──────────────────────────────────────

// `payload` entra como texto: é assim que o website o guarda, e é o que permite
// montar JSON inválido.
async function guardarOnboarding(intake, id, payload) {
  await intake.prepare('INSERT INTO onboardings (id, created_at, estado, payload) VALUES (?, ?, ?, ?)')
    .bind(id, '2026-09-01T00:00:00.000Z', 'recebido', payload)
    .run();
}

test('lerOnboarding devolve o documento com os campos que o wizard lê', async () => {
  const intake = d1IntakeMemoria();
  await guardarOnboarding(intake, 'onb-1', JSON.stringify(ONBOARDING));

  const lido = await lerOnboarding(intake, 'onb-1');
  assert.deepEqual(lido, ONBOARDING);
  assert.equal(nomeDaLoja(lido), 'Cerâmica do Norte');
  // O que sai da leitura alimenta o pré-preenchimento tal como o objeto original.
  assert.deepEqual(preencherDeOnboarding(lido), preencherDeOnboarding(ONBOARDING));
});

test('lerOnboarding de um id que não existe devolve null, sem lançar', async () => {
  const intake = d1IntakeMemoria();
  await guardarOnboarding(intake, 'onb-1', JSON.stringify(ONBOARDING));

  assert.equal(await lerOnboarding(intake, 'onb-que-nao-existe'), null);
  // Sem id não há consulta: não chega a tocar na base.
  assert.equal(await lerOnboarding(intake, undefined), null);
  assert.equal(await lerOnboarding(intake, ''), null);
  assert.equal(await lerOnboarding(null, null), null);
});

test('lerOnboarding com id mas sem binding da INTAKE falha com 503', async () => {
  await assert.rejects(() => lerOnboarding(undefined, 'onb-1'), { estado: 503 });
});

// Comportamento atual, documentado sem o alterar: o payload é interpretado como
// JSON e só um objeto serve; o resto é «sem onboarding» (null), nunca uma exceção.
test('lerOnboarding com payload ilegível ou sem respostas não derruba o pedido', async () => {
  const intake = d1IntakeMemoria();

  await guardarOnboarding(intake, 'json-invalido', '{"contrato": 2, "respostas": ');
  await guardarOnboarding(intake, 'vazio', '');
  await guardarOnboarding(intake, 'nulo', 'null');
  await guardarOnboarding(intake, 'texto', '"olá"');
  await guardarOnboarding(intake, 'numero', '42');
  assert.equal(await lerOnboarding(intake, 'json-invalido'), null);
  assert.equal(await lerOnboarding(intake, 'vazio'), null);
  assert.equal(await lerOnboarding(intake, 'nulo'), null);
  assert.equal(await lerOnboarding(intake, 'texto'), null);
  assert.equal(await lerOnboarding(intake, 'numero'), null);

  // Objeto com campos em falta: devolvido tal como está, sem validar o contrato.
  await guardarOnboarding(intake, 'sem-respostas', JSON.stringify({ contrato: 2 }));
  await guardarOnboarding(intake, 'objeto-vazio', '{}');
  const semRespostas = await lerOnboarding(intake, 'sem-respostas');
  assert.deepEqual(semRespostas, { contrato: 2 });
  assert.deepEqual(await lerOnboarding(intake, 'objeto-vazio'), {});

  // Quem consome decide o que fazer com a falta: sem nome não há loja (409), e
  // o pré-preenchimento só traz a configuração da equipa.
  assert.throws(() => nomeDaLoja(semRespostas), { estado: 409 });
  assert.throws(() => nomeDaLoja(null), { estado: 409 });
  const { campos: preenchidos, por_responder: porResponder } = preencherDeOnboarding(semRespostas);
  assert.deepEqual(Object.keys(preenchidos).sort(), Object.keys(mapa.da_equipa).sort());
  assert.deepEqual(porResponder, []);
});

// Defeito menor, documentado: um array JSON passa por «objeto» (typeof) e é
// devolvido como onboarding. Inofensivo a jusante (nomeDaLoja dá 409 e
// preencherDeOnboarding não encontra respostas), mas não é um documento válido.
test('lerOnboarding devolve um array JSON tal como está (comportamento atual)', async () => {
  const intake = d1IntakeMemoria();
  await guardarOnboarding(intake, 'lista', '[1, 2]');

  const lido = await lerOnboarding(intake, 'lista');
  assert.deepEqual(lido, [1, 2]);
  assert.throws(() => nomeDaLoja(lido), { estado: 409 });
  assert.deepEqual(Object.keys(preencherDeOnboarding(lido).campos).sort(), Object.keys(mapa.da_equipa).sort());
});

test('lerOnboarding nunca lê fora do onboardingId pedido', async () => {
  const intake = d1IntakeMemoria();
  const outro = {
    contrato: 2,
    respostas: { 'onb.nome_loja': 'Vidros do Sul', 'onb.voz_saudacao': 'Boas' },
  };
  await guardarOnboarding(intake, 'onb-1', JSON.stringify(ONBOARDING));
  await guardarOnboarding(intake, 'onb-2', JSON.stringify(outro));

  assert.deepEqual(await lerOnboarding(intake, 'onb-1'), ONBOARDING);
  assert.deepEqual(await lerOnboarding(intake, 'onb-2'), outro);
  assert.equal(nomeDaLoja(await lerOnboarding(intake, 'onb-2')), 'Vidros do Sul');

  // Nem por prefixo, nem por padrão: o id é igualdade, não LIKE.
  assert.equal(await lerOnboarding(intake, 'onb-'), null);
  assert.equal(await lerOnboarding(intake, 'onb-%'), null);
  assert.equal(await lerOnboarding(intake, "onb-1' OR '1'='1"), null);

  // Um onboarding ilegível não é substituído pelo vizinho.
  await guardarOnboarding(intake, 'onb-3', 'não é json');
  assert.equal(await lerOnboarding(intake, 'onb-3'), null);
});

// ── Validação da submissão ──────────────────────────────────────────────────

test('o dashboard não inventa campos nem estados', () => {
  assert.throws(() => validarPayload({ campos: { 'nao.existe': { valor: 'x', estado: 'confirmado' } } }),
    { estado: 400 });
  assert.throws(() => validarPayload({ campos: { 'voz.saudacao': { valor: 'x', estado: 'inventado' } } }),
    { estado: 400 });
  assert.throws(() => validarPayload({ campos: [] }), { estado: 400 });
  assert.throws(() => validarPayload(null), { estado: 400 });
});

test('um campo de escolhas recusa valor fora da tabela', () => {
  const escolha = campos.campos.find((c) => c.escolhas.length > 0 && !c.derivado);
  assert.throws(
    () => validarPayload({ campos: { [escolha.chave]: { valor: 'outra coisa', estado: 'confirmado' } } }),
    { estado: 400 },
  );
  const ok = validarPayload({
    campos: { [escolha.chave]: { valor: escolha.escolhas[0], estado: 'confirmado' } },
  });
  assert.equal(ok.campos[escolha.chave].valor, escolha.escolhas[0]);
  // Desconhecido não passa pela validação de escolhas: é a ausência de resposta.
  validarPayload({ campos: { [escolha.chave]: { valor: null, estado: 'desconhecido' } } });
});

test('um campo derivado não se responde', () => {
  const derivado = campos.campos.find((c) => c.derivado);
  if (!derivado) return;
  assert.throws(
    () => validarPayload({ campos: { [derivado.chave]: { valor: 'x', estado: 'confirmado' } } }),
    { estado: 400 },
  );
});
