// Prova estrutural de que as rotas /api/* do Worker passam pela membership.
//
// Os outros testes de autorização citam rotas pelo nome: uma rota nova escapava
// se ninguém lhe escrevesse o teste negativo. Aqui as rotas vêm do próprio
// código — `ROTAS_APP`, derivada da tabela que o despacho de `fetch` percorre
// (src/worker.js) — e cada rota de loja é pedida por um utilizador autenticado
// SEM membership nessa loja. Uma rota nova entra na tabela, logo entra neste
// percurso sozinha; se não passar pela membership, o percurso falha.
//
// O JWT é assinado pelo Access falso local (tests/helpers.js): prova o contrato
// do Worker, não o Cloudflare Access real.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

import { exigirMembership } from '../src/autorizacao.js';
import { responderErro } from '../src/http.js';
import { ROTAS_APP, criarWorker } from '../src/worker.js';
import { criarClaim } from '../src/claims.js';
import { d1IntakeMemoria, d1Memoria } from './d1-memoria.js';
import {
  CONFIG_ACCESS, CONFIG_SHOPIFY_TESTE, accessFalso, criarLoja, criarMembership, criarUtilizador,
  keystoreTeste, payloadAccess,
} from './helpers.js';

const ANA = { sub: 'user-ana', email: 'ana@loja.example' };
const BRUNO = { sub: 'user-bruno', email: 'bruno@outra.example' };
const LOJA_ALHEIA = { id: 'loja-da-ana', slug: 'loja-da-ana', nome: 'Loja da Ana' };

const ONBOARDING = {
  contrato: 2,
  respostas: { 'onb.nome_loja': 'Cerâmica do Norte' },
};

// Uma rota que o Worker não serve, acrescentada à lista só dentro do teste que
// prova que o percurso apanha rotas de loja sem membership.
const ROTA_FANTASMA = { metodo: 'GET', padrao: '/api/lojas/:id/nova-rota' };

const daLoja = ({ padrao }) => padrao.includes(':id');
const etiqueta = ({ metodo, padrao }) => `${metodo} ${padrao}`;

async function montar() {
  const access = await accessFalso();
  const worker = criarWorker({ buscarJwks: access.buscar });
  const env = {
    APP_DB: d1Memoria(),
    INTAKE_DB: d1IntakeMemoria(),
    ACCESS_TEAM_DOMAIN: CONFIG_ACCESS.teamDomain,
    ACCESS_AUD: CONFIG_ACCESS.audience,
    CREDENTIALS_KEKS: JSON.stringify(keystoreTeste([1])),
    ...CONFIG_SHOPIFY_TESTE,
  };
  await env.INTAKE_DB.prepare(
    'INSERT INTO onboardings (id, created_at, estado, payload) VALUES (?, ?, ?, ?)',
  ).bind('onb-1', '2026-09-01T00:00:00.000Z', 'recebido', JSON.stringify(ONBOARDING)).run();

  // A loja da Ana existe e é dela; o Bruno é um utilizador autenticado sem
  // membership em loja nenhuma. Ambos já têm linha em `users`, para o espelho
  // de perfil de cada pedido não mexer na fotografia da D1.
  await criarUtilizador(env.APP_DB, { id: ANA.sub, email: ANA.email });
  await criarUtilizador(env.APP_DB, { id: BRUNO.sub, email: BRUNO.email });
  await criarLoja(env.APP_DB, LOJA_ALHEIA);
  await criarMembership(env.APP_DB, { userId: ANA.sub, storeId: LOJA_ALHEIA.id });

  async function pedir(caminho, { metodo = 'GET', quem = BRUNO, token, corpo = {} } = {}) {
    const headers = {};
    // `token: null` é o pedido sem cabeçalho nenhum.
    const autorizacao = token === null
      ? null
      : (token ?? await access.assinar(payloadAccess({ ...quem, aud: CONFIG_ACCESS.audience })));
    if (autorizacao !== null) headers['Cf-Access-Jwt-Assertion'] = autorizacao;
    // As rotas de loja recusam antes de ler o corpo; o corpo só existe para o
    // pedido ser bem formado em qualquer método.
    if (metodo !== 'GET') headers['Content-Type'] = 'application/json';
    const resposta = await worker.fetch(new Request(`https://app.exemplo${caminho}`, {
      method: metodo, headers, body: metodo === 'GET' ? undefined : JSON.stringify(corpo),
    }), env);
    const texto = await resposta.text();
    return { estado: resposta.status, texto, corpo: JSON.parse(texto) };
  }
  return { env, pedir };
}

// A única escrita que um pedido autenticado faz antes de qualquer rota: o
// espelho de perfil (`autenticar()` → `espelharPerfil`) atualiza `users.visto_em`
// em todo o pedido. É a única coluna fora da fotografia; qualquer outra
// coluna de `users`, e qualquer outra tabela, conta.
const EXCECAO_ESPELHO_DE_PERFIL = { users: ['visto_em'] };

// As duas bases inteiras, tabela a tabela: a APP D1 e a INTAKE D1.
function fotografia(env) {
  const foto = {};
  for (const [base, db] of [['APP_DB', env.APP_DB], ['INTAKE_DB', env.INTAKE_DB]]) {
    const tabelas = db.sqlite.prepare(
      "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name",
    ).all();
    foto[base] = {};
    for (const { name } of tabelas) {
      const excluidas = base === 'APP_DB' ? (EXCECAO_ESPELHO_DE_PERFIL[name] ?? []) : [];
      const colunas = db.sqlite.prepare(`PRAGMA table_info("${name}")`).all()
        .map((c) => c.name).filter((c) => !excluidas.includes(c));
      assert.ok(colunas.length > 0, `${base}.${name}: a fotografia ficou sem colunas`);
      const lista = colunas.map((c) => `"${c}"`).join(', ');
      foto[base][name] = db.sqlite.prepare(`SELECT ${lista} FROM "${name}"`).all()
        .map((linha) => JSON.stringify(linha)).sort();
    }
  }
  return foto;
}

// A resposta que a membership dá a quem não a tem, tirada da própria
// `exigirMembership` e não escrita à mão.
async function negacaoDaMembership() {
  const falha = await exigirMembership(d1Memoria(), 'ninguem', 'nenhuma-loja')
    .then(() => null, (e) => e);
  assert.ok(falha, 'exigirMembership devia recusar quem não tem membership');
  const resposta = responderErro(falha);
  assert.equal(resposta.status, 404);
  return resposta.json();
}

// O percurso negativo das rotas de loja: com JWT válido e sem membership, é 404
// igual a uma loja inexistente, com o corpo da própria negação da membership, e
// a D1 fica como estava.
async function percorrerRotasDeLoja(m, rotas) {
  const negacao = await negacaoDaMembership();
  for (const rota of rotas.filter(daLoja)) {
    const aRota = (id) => rota.padrao.replace(':id', encodeURIComponent(id));
    const antes = fotografia(m.env);

    const alheia = await m.pedir(aRota(LOJA_ALHEIA.id), { metodo: rota.metodo });
    const inexistente = await m.pedir(aRota('loja-que-nao-existe'), { metodo: rota.metodo });

    assert.equal(alheia.estado, 404, `${etiqueta(rota)}: loja alheia`);
    assert.equal(inexistente.estado, 404, `${etiqueta(rota)}: loja inexistente`);
    assert.deepEqual(alheia.corpo, inexistente.corpo, `${etiqueta(rota)}: alheia ≠ inexistente`);
    assert.deepEqual(
      alheia.corpo, negacao, `${etiqueta(rota)}: a resposta não é a da membership`,
    );
    assert.ok(!alheia.texto.includes(LOJA_ALHEIA.nome), `${etiqueta(rota)}: revela a loja`);
    assert.deepEqual(fotografia(m.env), antes, `${etiqueta(rota)}: escreveu na D1`);
  }
}

// ── Enumeração ──────────────────────────────────────────────────────────────

test('as rotas /api/* saem do despacho do Worker, sem lista escrita à mão', () => {
  assert.ok(ROTAS_APP.some(daLoja), 'o Worker devia ter rotas de loja');
  assert.ok(ROTAS_APP.some((r) => !daLoja(r)), 'o Worker devia ter rotas sem loja');
  for (const rota of ROTAS_APP) {
    assert.match(rota.metodo, /^[A-Z]+$/, etiqueta(rota));
    // Só `:id` é parâmetro: outro parâmetro precisava de ser percorrido à mão.
    assert.match(rota.padrao, /^\/api\/[a-z0-9\-/]*(:id[a-z0-9\-/]*)?$/, etiqueta(rota));
    assert.equal(rota.padrao.split(':id').length <= 2, true, etiqueta(rota));
  }

  // O despacho é a tabela e mais nada: um `/api/...` fora dela, ou um `pathname`
  // lido noutro sítio, seria uma rota que este percurso não vê. Os comentários
  // não contam; o `pathname` aparece duas vezes — a extração e o `exec`.
  const fonte = readFileSync(fileURLToPath(new URL('../src/worker.js', import.meta.url)), 'utf8');
  // Linhas partidas por LF ou CRLF: com CRLF o `.` não apanha o `\r` e o `$`
  // deixava o comentário inteiro de fora do corte.
  const codigo = fonte.split(/\r?\n/).map((linha) => linha.replace(/\/\/.*$/, '')).join('\n');
  const literais = [...codigo.matchAll(/'(\/api[^']*)'/g)].map((m) => m[1]);
  assert.deepEqual(
    new Set(literais), new Set(ROTAS_APP.map((r) => r.padrao)),
    'há padrões /api no worker.js fora da tabela de rotas',
  );
  assert.equal(
    (codigo.match(/\/api/g) ?? []).length, literais.length,
    'há referências a /api no worker.js que não são entradas da tabela de rotas',
  );
  assert.equal(
    (codigo.match(/\bpathname\b/g) ?? []).length, 2,
    'o `pathname` é lido fora do despacho por tabela: uma rota nova pode escapar ao percurso',
  );
});

// ── Rotas de loja ───────────────────────────────────────────────────────────

test('toda a rota de loja sem membership é 404, igual a loja inexistente — e nada é escrito', async () => {
  const m = await montar();
  await percorrerRotasDeLoja(m, ROTAS_APP);
});

test('sem JWT do Access toda a rota /api/* é 401, e nada é escrito', async () => {
  const m = await montar();
  for (const rota of ROTAS_APP) {
    const antes = fotografia(m.env);
    const caminho = rota.padrao.replace(':id', encodeURIComponent(LOJA_ALHEIA.id));
    const resposta = await m.pedir(caminho, { metodo: rota.metodo, token: null });
    assert.equal(resposta.estado, 401, etiqueta(rota));
    assert.deepEqual(fotografia(m.env), antes, `${etiqueta(rota)}: escreveu na D1`);
  }
});

test('o percurso é a sério: o dono da loja chega a cada rota de loja', async () => {
  // Sem este controlo, o percurso negativo passava também se as rotas de loja
  // respondessem 404 a toda a gente.
  const m = await montar();
  for (const rota of ROTAS_APP.filter(daLoja)) {
    const caminho = rota.padrao.replace(':id', encodeURIComponent(LOJA_ALHEIA.id));
    const resposta = await m.pedir(caminho, { metodo: rota.metodo, quem: ANA });
    assert.notEqual(resposta.estado, 404, etiqueta(rota));
    assert.ok(resposta.estado < 500, `${etiqueta(rota)}: ${resposta.estado}`);
  }
});

test('uma rota de loja nova que não passe pela membership faz o percurso falhar', async () => {
  const m = await montar();
  // A lista local leva a rota fantasma; `ROTAS_APP` (congelada) não é tocada.
  // O Worker não a serve, responde-lhe «não encontrado» e não a negação da
  // membership — e é isso que o percurso tem de apanhar.
  await assert.rejects(
    percorrerRotasDeLoja(m, [...ROTAS_APP, ROTA_FANTASMA]),
    (falha) => falha instanceof assert.AssertionError
      && falha.message.includes(etiqueta(ROTA_FANTASMA)),
  );
  // E sem ela o percurso passa: a falha de cima é da rota, não do cenário.
  await percorrerRotasDeLoja(m, ROTAS_APP);
});

// ── Rotas sem loja ──────────────────────────────────────────────────────────

test('as rotas sem loja: sem JWT é 401, e com JWT não revelam lojas alheias', async () => {
  const m = await montar();
  const semLoja = ROTAS_APP.filter((rota) => !daLoja(rota));
  const alheio = [LOJA_ALHEIA.id, LOJA_ALHEIA.slug, LOJA_ALHEIA.nome];

  for (const rota of semLoja) {
    const semJwt = await m.pedir(rota.padrao, { metodo: rota.metodo, token: null });
    assert.equal(semJwt.estado, 401, `${etiqueta(rota)}: sem JWT`);

    const comJwt = await m.pedir(rota.padrao, { metodo: rota.metodo, quem: BRUNO });
    for (const valor of alheio) {
      assert.ok(!comJwt.texto.includes(valor), `${etiqueta(rota)}: revela «${valor}»`);
    }
  }

  // GET /api/lojas: o Bruno vê uma lista vazia; a Ana vê a sua e só a sua.
  const dele = await m.pedir('/api/lojas', { quem: BRUNO });
  assert.equal(dele.estado, 200);
  assert.deepEqual(dele.corpo.lojas, []);
  const dela = await m.pedir('/api/lojas', { quem: ANA });
  assert.deepEqual(dela.corpo.lojas.map((l) => l.id), [LOJA_ALHEIA.id]);
});

test('POST /api/claim: o convite já consumido por outro não revela a loja de quem o usou', async () => {
  const m = await montar();
  const { token } = await criarClaim(m.env.APP_DB, { emailConvidado: ANA.email, onboardingId: 'onb-1' });
  const consumo = await m.pedir('/api/claim', { metodo: 'POST', quem: ANA, corpo: { token } });
  assert.equal(consumo.estado, 200);
  const loja = consumo.corpo.loja;

  const alheio = await m.pedir('/api/claim', { metodo: 'POST', quem: BRUNO, corpo: { token } });
  const inventado = await m.pedir('/api/claim', {
    metodo: 'POST', quem: BRUNO, corpo: { token: 'nunca-existiu' },
  });
  assert.equal(alheio.estado, 404);
  assert.deepEqual(alheio.corpo, inventado.corpo);
  for (const valor of [loja.id, loja.slug, loja.nome, ANA.email]) {
    assert.ok(!alheio.texto.includes(valor), `revela «${valor}»`);
  }
  // O Bruno continua sem loja nenhuma.
  assert.deepEqual((await m.pedir('/api/lojas', { quem: BRUNO })).corpo.lojas, []);
});
