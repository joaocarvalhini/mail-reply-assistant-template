// H2/HIGH-1 — a configuração versionada (app/wrangler.toml) tem de IMPOSSIBILITAR
// que agente.mailreplyassistant.com seja servido como custom_domain normal do
// Worker com Static Assets: um custom_domain desse hostname deixaria o router
// de assets servir a SPA fora de /v1/* (not_found_handling =
// "single-page-application") — exatamente a superfície de browser que o plano
// de agente não pode ter (BETA-ARCHITECTURE §3.7).
//
// O teste do Worker (agente-api.test.js) prova que o CÓDIGO recusa tudo fora
// de /v1/*; este teste prova que a CONFIGURAÇÃO não abre esse caminho. Se
// alguém adicionar no futuro uma rota incompatível, falha aqui.
//
// O guard é FAIL-CLOSED (tests/rotas-wrangler.js): as três sintaxes TOML
// válidas de routes são analisadas — inline tables, [[routes]] e strings — e
// qualquer forma que o analisador não entenda FALHA o teste. Nunca uma
// análise vazia a deixar passar. A chave `route` SINGULAR (forma que o
// wrangler aceita mas o guard não suporta) falha em qualquer secção, e o
// path só é seguro na forma canónica exata `/v1/*` — casing exato, sem
// segmentos ambíguos nem percent-encoding.

import assert from 'node:assert/strict';
import test from 'node:test';
import { existsSync, readFileSync } from 'node:fs';

import {
  HOSTNAME_AGENTE, analisarRotas, violacoesDoPlanoAgente,
} from './rotas-wrangler.js';

const TOML = readFileSync(new URL('../wrangler.toml', import.meta.url), 'utf8');

test('o wrangler.toml real analisa sem violações do plano de agente', () => {
  const rotas = analisarRotas(TOML);
  assert.ok(rotas.length > 0, 'análise não devolveu nenhuma rota');
  assert.deepEqual(violacoesDoPlanoAgente(rotas), []);
});

// ── Adversariais: as três sintaxes TOML válidas, uma a uma ──────────────────

test('sintaxe A (inline array): custom_domain do hostname de agente FALHA', () => {
  const toml = `routes = [\n  { pattern = "${HOSTNAME_AGENTE}", custom_domain = true }\n]\n`;
  assert.deepEqual(violacoesDoPlanoAgente(analisarRotas(toml)), [
    `${HOSTNAME_AGENTE} como custom_domain serviria a SPA/assets no plano de agente`,
  ]);
});

test('sintaxe A: rota path-qualified em /v1/* passa', () => {
  const toml = `routes = [\n  { pattern = "${HOSTNAME_AGENTE}/v1/*" }\n]\n`;
  assert.deepEqual(violacoesDoPlanoAgente(analisarRotas(toml)), []);
});

test('sintaxe B ([[routes]]): hostname de agente inteiro FALHA', () => {
  const toml = `[[routes]]\npattern = "${HOSTNAME_AGENTE}"\ncustom_domain = true\n`;
  assert.deepEqual(violacoesDoPlanoAgente(analisarRotas(toml)), [
    `${HOSTNAME_AGENTE} como custom_domain serviria a SPA/assets no plano de agente`,
  ]);
});

test('sintaxe B: rota path-qualified em /v1/* passa', () => {
  const toml = `[[routes]]\npattern = "${HOSTNAME_AGENTE}/v1/*"\n`;
  assert.deepEqual(violacoesDoPlanoAgente(analisarRotas(toml)), []);
});

test('sintaxe C (strings): o hostname de agente fora de /v1/* FALHA', () => {
  // Era o buraco do parser antigo: sem tabelas {} a análise devolvia [] e o
  // teste passava vacuamente.
  const toml = `routes = ["${HOSTNAME_AGENTE}/*"]\n`;
  assert.deepEqual(violacoesDoPlanoAgente(analisarRotas(toml)), [
    `rota do plano de agente tem de ser path-qualified (${HOSTNAME_AGENTE}/v1/*): ${HOSTNAME_AGENTE}/*`,
  ]);
});

test('sintaxe C: rota path-qualified em /v1/* passa', () => {
  const toml = `routes = ["${HOSTNAME_AGENTE}/v1/*"]\n`;
  assert.deepEqual(violacoesDoPlanoAgente(analisarRotas(toml)), []);
});

test('app.mailreplyassistant.com não gera falso positivo em nenhuma sintaxe', () => {
  for (const toml of [
    'routes = [\n  { pattern = "app.mailreplyassistant.com", custom_domain = true }\n]\n',
    '[[routes]]\npattern = "app.mailreplyassistant.com"\ncustom_domain = true\n',
    'routes = ["app.mailreplyassistant.com/*"]\n',
  ]) {
    assert.deepEqual(violacoesDoPlanoAgente(analisarRotas(toml)), [], toml);
  }
});

// ── Fail-closed: o que não se consegue entender FALHA, nunca passa ──────────

test('análise que não entende a configuração FALHA FECHADO', () => {
  // Array por fechar.
  assert.throws(() => analisarRotas(`routes = [\n  { pattern = "${HOSTNAME_AGENTE}"\n`), /sem fecho/);
  // Chave de rota desconhecida.
  assert.throws(() => analisarRotas('routes = [{ patterne = "x" }]\n'), /desconhecida/);
  // Valor fora de string/booleano.
  assert.throws(() => analisarRotas('routes = [{ pattern = "x", custom_domain = 1 }]\n'), /não suportado/);
  // Rota sem pattern.
  assert.throws(() => analisarRotas('routes = [{ custom_domain = true }]\n'), /sem pattern/);
  // Forma de routes não suportada (tabela simples).
  assert.throws(() => analisarRotas('[routes]\npattern = "x"\n'), /não suportada/);
  // Lixo a seguir ao array.
  assert.throws(() => analisarRotas('routes = ["x"] lixo\n'), /a seguir ao array/);
  // Sem secção routes nenhuma.
  assert.throws(() => analisarRotas('name = "app"\n'), /sem secção routes/);
});

test('um wildcard que cubra o hostname de agente fora de /v1/* FALHA', () => {
  const toml = 'routes = ["*.mailreplyassistant.com/*"]\n';
  assert.equal(violacoesDoPlanoAgente(analisarRotas(toml)).length, 1);
});

// ── MEDIUM — wildcards em QUALQUER posição do hostname contam como o hostname
//
// O Cloudflare permite `*` em posições gerais do hostname, e `*` casa qualquer
// sequência (incluindo pontos): estes patterns cobrem todos
// agente.mailreplyassistant.com e têm de falhar fora de /v1/*.

test('wildcards em posição prefixo, sufixo e meio do hostname FALHAM fora de /v1/*', () => {
  const perigosos = [
    '*mailreplyassistant.com/*',
    '*agente.mailreplyassistant.com/*',
    'agente.*/*',
    '*.com/*',
    'agente.mailreplyassistant.*/*',
    'a*.mailreplyassistant.com/*',
    'agente.mailreplyassistant.c*/*',
    '*.mailreplyassistant.com*',
  ];
  for (const pattern of perigosos) {
    const toml = `routes = ["${pattern}"]\n`;
    assert.equal(
      violacoesDoPlanoAgente(analisarRotas(toml)).length,
      1,
      `pattern que cobre o hostname de agente passou como seguro: ${pattern}`,
    );
  }
});

test('um wildcard que cobre o hostname DENTRO de /v1/* passa', () => {
  for (const pattern of [
    '*.mailreplyassistant.com/v1/*',
    'agente.mailreplyassistant.com/v1/*',
  ]) {
    const toml = `routes = ["${pattern}"]\n`;
    assert.deepEqual(violacoesDoPlanoAgente(analisarRotas(toml)), [], pattern);
  }
});

test('path quase-/v1 não passa: /v1 exato e /v1x/* FALHAM', () => {
  for (const pattern of [
    'agente.mailreplyassistant.com/v1',
    'agente.mailreplyassistant.com/v1x/*',
    'agente.mailreplyassistant.com/v1*',
  ]) {
    const toml = `routes = ["${pattern}"]\n`;
    assert.equal(violacoesDoPlanoAgente(analisarRotas(toml)).length, 1, pattern);
  }
});

test('case não contorna: hostname de agente em maiúsculas é coberto', () => {
  const toml = 'routes = ["AGENTE.MailReplyAssistant.com/*"]\n';
  assert.equal(violacoesDoPlanoAgente(analisarRotas(toml)).length, 1);
});

test('FAIL CLOSED: whitespace ou alfabeto desconhecido no pattern é violação', () => {
  const suspeitos = [
    'agente.mailreplyassistant.com/v1/* ', // espaço a seguir ao path «seguro»
    'agente.mailreplyassistant.com /v1/*', // espaço no hostname
    'agente!.mailreplyassistant.com/v1/*', // carácter fora do alfabeto
  ];
  for (const pattern of suspeitos) {
    const toml = `routes = ["${pattern}"]\n`;
    assert.equal(violacoesDoPlanoAgente(analisarRotas(toml)).length, 1, pattern);
  }
});

// ── Formas NÃO canónicas: sem prova de interpretação segura, é violação ─────
//
// O guard declara fail-closed: se o hostname ou o path não estiverem numa
// forma canónica que o analisador consiga PROVAR segura, é violação — mesmo
// que não se prove explorabilidade real no Cloudflare. Nunca se normaliza um
// padrão estranho para o tornar seguro.

test('FAIL CLOSED: hostname com etiqueta vazia ou path ambíguo é violação', () => {
  const suspeitos = [
    'agente.mailreplyassistant.com.', // FQDN com ponto final — interpretação por provar
    'agente.mailreplyassistant.com./*', // idem, com path
    'agente..mailreplyassistant.com/*', // etiqueta vazia no meio
    'agente.mailreplyassistant.com/v1/../*', // «..» no path
    'agente.mailreplyassistant.com/v1//*', // segmento vazio
    'agente.mailreplyassistant.com/v1/%2e%2e/*', // percent-encoding no path
    '/v1/../*', // sem hostname nenhum
  ];
  for (const pattern of suspeitos) {
    const toml = `routes = ["${pattern}"]\n`;
    assert.equal(
      violacoesDoPlanoAgente(analisarRotas(toml)).length,
      1,
      `forma não canónica passou como segura: ${pattern}`,
    );
  }
});

// ── M1 — a chave `route` SINGULAR é forma NÃO suportada: fail-closed ────────
//
// O wrangler aceita `route` (string ou inline table) no topo e dentro de
// [env.X], mas o guard só compreende integralmente a forma canónica `routes`.
// O que não se consegue provar canónico e seguro é violação: qualquer
// `route` singular FALHA a análise — nunca fica por ler em silêncio.

test('M1: route singular — string ou inline table, no topo ou em [env.X] — FALHA FECHADO', () => {
  const inseguros = [
    `route = "${HOSTNAME_AGENTE}/*"\n`,
    `route = { pattern = "${HOSTNAME_AGENTE}", custom_domain = true }\n`,
    `[env.prod]\nroute = "${HOSTNAME_AGENTE}/*"\n`,
    `[env.prod]\nroute = { pattern = "${HOSTNAME_AGENTE}", custom_domain = true }\n`,
    // routes seguro + route inseguro a coexistir: o route singular não pode
    // ficar por analisar só porque há um routes válido ao lado.
    `routes = [{ pattern = "${HOSTNAME_AGENTE}/v1/*" }]\nroute = "${HOSTNAME_AGENTE}/*"\n`,
    `[env.prod]\nroutes = ["${HOSTNAME_AGENTE}/v1/*"]\nroute = { pattern = "${HOSTNAME_AGENTE}" }\n`,
    // whitespace razoável à volta do `=`.
    `route  =  "${HOSTNAME_AGENTE}/*"\n`,
    // tabelas [route] / [[route]].
    `[route]\npattern = "${HOSTNAME_AGENTE}"\n`,
    `[[route]]\npattern = "${HOSTNAME_AGENTE}"\n`,
  ];
  for (const toml of inseguros) {
    assert.throws(() => analisarRotas(toml), /route singular não suportada/, toml);
  }
});

test('M1: comentário com a palavra route não é falso positivo', () => {
  const toml = `# route = "${HOSTNAME_AGENTE}/*" — comentário, não configuração
routes = [{ pattern = "${HOSTNAME_AGENTE}/v1/*" }]
`;
  assert.deepEqual(violacoesDoPlanoAgente(analisarRotas(toml)), []);
});

test('M1: uma chave estrangeira que contém route não é route singular', () => {
  // A deteção exige fronteira de chave: `my_route`/`xroute` são outras chaves.
  const toml = `routes = [{ pattern = "${HOSTNAME_AGENTE}/v1/*" }]
my_route = "não é a chave route do wrangler"
`;
  assert.deepEqual(violacoesDoPlanoAgente(analisarRotas(toml)), []);
});

// ── L1 — o path só é seguro na forma canónica exata `/v1/*` ─────────────────
//
// Sem normalização silenciosa: casing diferente, segmentos `.`/`..`, `//` e
// percent-encoding dependem da interpretação da plataforma — o que não se
// prova canónico é violação, mesmo quando «quer dizer» /v1/*.

test('L1: /v1/* canónico passa; qualquer desvio de casing ou de forma FALHA', () => {
  const seguro = `routes = ["${HOSTNAME_AGENTE}/v1/*"]\n`;
  assert.deepEqual(violacoesDoPlanoAgente(analisarRotas(seguro)), []);

  const naoCanonicos = [
    `${HOSTNAME_AGENTE}/V1/*`, // o hostname é case-insensitive, o path canónico não é
    `${HOSTNAME_AGENTE}/v1/../*`,
    `${HOSTNAME_AGENTE}/v1/./*`,
    `${HOSTNAME_AGENTE}/v1//*`,
    `${HOSTNAME_AGENTE}/v1/%2e%2e/*`,
    `${HOSTNAME_AGENTE}/v1%2f*`,
    `${HOSTNAME_AGENTE}/%76%31/*`, // «v1» percent-encoded
    `${HOSTNAME_AGENTE}/v1/%2A`,
    `${HOSTNAME_AGENTE}/v1`, // sem wildcard
    `${HOSTNAME_AGENTE}/v1/*x`,
  ];
  for (const pattern of naoCanonicos) {
    const toml = `routes = ["${pattern}"]\n`;
    assert.equal(
      violacoesDoPlanoAgente(analisarRotas(toml)).length,
      1,
      `path não canónico passou como seguro: ${pattern}`,
    );
  }
});

// ── I4 — wrangler.json / wrangler.jsonc sem suporte do guard FALHAM ─────────
//
// O guard só sabe ler wrangler.toml. Uma migração silenciosa para o formato
// JSON deixava o guard cego às rotas — a presença do ficheiro tem de falhar
// aqui, com mensagem clara, e não em produção. A verificação é pelos paths
// exatos da configuração real da app: fixtures noutros diretórios não podem
// ser falsos positivos.

test('I4: wrangler.json/wrangler.jsonc na configuração real FALHAM — formato não suportado pelo guard', () => {
  for (const nome of ['wrangler.json', 'wrangler.jsonc']) {
    assert.ok(
      !existsSync(new URL(`../${nome}`, import.meta.url)),
      `${nome} presente em app/: configuração Wrangler não suportada pelo guard — `
      + 'usar o wrangler.toml canónico ou atualizar o guard (tests/rotas-wrangler.js) primeiro',
    );
  }
});

test('run_worker_first cobre /v1/* e /api/*', () => {
  const linha = /run_worker_first\s*=\s*\[([^\]]*)\]/.exec(TOML);
  assert.ok(linha, 'wrangler.toml sem run_worker_first');
  assert.ok(linha[1].includes('"/v1/*"'), '/v1/* fora do run_worker_first');
  assert.ok(linha[1].includes('"/api/*"'), '/api/* fora do run_worker_first');
});

test('o Worker tem Static Assets com fallback de SPA — por isso a guarda acima é obrigatória', () => {
  // Esta asserção parece redundante e não é: se o fallback de SPA sair da
  // configuração, o risco que estas guardas mitigam muda de natureza e estas
  // regras têm de ser revistas, não apagadas em silêncio.
  assert.ok(/not_found_handling\s*=\s*"single-page-application"/.test(TOML));
});
