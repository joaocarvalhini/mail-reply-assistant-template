// Criação do provisioning job pelo control plane (§7.2, §5) e o contrato do
// AGENT_TOKEN cunhado no CLAIM (decisão M4, opção A):
//
//   - a criação NÃO gera token nem precisa de keystore: um job `pending` não
//     carrega segredo nenhum — o payload `provisionar/3` é só material
//     estrutural (versão, slug, nome, revisão);
//   - o token só nasce no claim vencedor, com o anterior revogado no mesmo
//     batch — e os testes não se contentam em inspecionar objetos: procuram
//     valores na base depois de gravada.

import assert from 'node:assert/strict';
import test from 'node:test';

import { autenticarAgente } from '../src/agente.js';
import {
  POOL_PADRAO, TIPO_PROVISIONAR, TTL_JOB_DIAS, VERSAO_PAYLOAD,
  criarJobDeProvisionamento, jobDeProvisionamento, reclamarJob,
} from '../src/provisioning.js';
import { d1Memoria } from './d1-memoria.js';
import {
  AGORA, criarHost, criarLoja, criarUtilizador, pedidoBearer,
} from './helpers.js';

const LOJA = { id: 'loja-a', slug: 'ceramica-do-norte', nome: 'Cerâmica do Norte' };
const OUTRA = { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' };

async function cenario() {
  const db = d1Memoria();
  await criarUtilizador(db, { id: 'user-ana', email: 'ana@loja.example' });
  await criarLoja(db, LOJA);
  await criarLoja(db, OUTRA);
  return db;
}

const criar = (db, { loja = LOJA } = {}) => criarJobDeProvisionamento(db, {
  loja, desiredRevision: 1, ator: 'user-ana', agora: AGORA,
});

// Sempre lido da BASE, nunca do objeto que foi para o INSERT. Com histórico
// de recuperações, é o payload do job MAIS RECENTE.
async function payloadGravado(db, storeId = LOJA.id) {
  const { payload } = await db.prepare(
    'SELECT payload FROM provisioning_jobs WHERE store_id = ? ORDER BY rowid DESC LIMIT 1',
  ).bind(storeId).first();
  return JSON.parse(payload);
}

const tokensAtivos = async (db, storeId = LOJA.id) => (await db.prepare(
  'SELECT * FROM agent_tokens WHERE store_id = ? AND revogado_em IS NULL',
).bind(storeId).all()).results;

// Um claim vencedor, como o plano de agente o faria — é assim que os testes
// de recuperação chegam a um token ativo real.
async function reclamar(db, { hostId = 'host-1' } = {}) {
  return reclamarJob(db, { hostId, pool: POOL_PADRAO, agora: AGORA });
}

test('o passo Loja concluído cria o job, no vocabulário de estados de §5', async () => {
  const db = await cenario();
  const { estado, job } = await criar(db);

  assert.equal(estado, 'criado');
  assert.equal(job.store_id, LOJA.id);
  assert.equal(job.tipo, TIPO_PROVISIONAR);
  assert.equal(job.estado, 'pending');
  assert.equal(job.pool, POOL_PADRAO);
  assert.equal(job.desired_revision, 1);
  assert.equal(job.passo, null);
  assert.equal(
    Date.parse(job.expires_at) - Date.parse(job.created_at),
    TTL_JOB_DIAS * 24 * 60 * 60 * 1000,
  );
});

// §7.2: um host nunca nomeia uma loja; uma loja nunca nomeia um host.
test('o job nasce sem host: quem o reclama é o host, do seu pool', async () => {
  const db = await cenario();
  const { job } = await criar(db);
  assert.equal(job.host_id, null);
  const payload = await payloadGravado(db);
  assert.ok(!('host' in payload) && !('host_id' in payload));
});

test('o payload é provisionar/3: material estrutural, sem envelope nem token', async () => {
  const db = await cenario();
  await criar(db);
  const payload = await payloadGravado(db);

  assert.deepEqual(
    Object.keys(payload).sort(),
    ['desired_revision', 'nome', 'slug', 'versao'],
  );
  assert.equal(payload.versao, VERSAO_PAYLOAD);
  assert.equal(payload.versao, 'provisionar/3');
  assert.equal(payload.slug, LOJA.slug);
  assert.equal(payload.nome, LOJA.nome);
  assert.equal(payload.desired_revision, 1);
  // O formato novo não tem credencial nenhuma dentro do job.
  assert.equal(payload.agent_token, undefined);
  assert.equal(payload.agent_token_envelope, undefined);
});

test('a criação não gera credencial: agent_tokens fica vazia até ao claim', async () => {
  const db = await cenario();
  await criar(db);
  const { n } = await db.prepare('SELECT COUNT(*) AS n FROM agent_tokens').bind().first();
  assert.equal(n, 0);
  // E não precisa de keystore — não há parâmetro keystore nem segredo a ler:
  // criar() acima corre sem nada disso, de propósito.
});

test('o job devolvido ao dashboard não traz o payload', async () => {
  const db = await cenario();
  const { job } = await criar(db);
  assert.equal(job.payload, undefined);
  assert.deepEqual(
    Object.keys(job).sort(),
    ['created_at', 'desired_revision', 'estado', 'expires_at', 'host_id', 'id', 'last_error',
      'passo', 'pool', 'store_id', 'tipo'],
  );
});

// ── Criação única ───────────────────────────────────────────────────────────

test('o job é criado uma só vez', async () => {
  const db = await cenario();
  const primeira = await criar(db);
  const segunda = await criar(db);

  assert.equal(primeira.estado, 'criado');
  assert.equal(segunda.estado, 'ja_existia');
  assert.equal(segunda.job.id, primeira.job.id);
  const jobs = await db.prepare('SELECT COUNT(*) AS n FROM provisioning_jobs').bind().first();
  assert.equal(jobs.n, 1);
});

// A guarda vive na statement, não numa leitura anterior: quem chega dentro da
// janela grava zero linhas em vez de criar um segundo job.
test('conclusão que perde a corrida não cria um segundo job', async () => {
  const db = await cenario();
  let interferiu = false;
  const dbEmCorrida = {
    ...db,
    async batch(statements) {
      if (!interferiu) {
        interferiu = true;
        assert.equal((await criar(db)).estado, 'criado');
      }
      return db.batch(statements);
    },
  };

  const perdedora = await criarJobDeProvisionamento(dbEmCorrida, {
    loja: LOJA, desiredRevision: 1, ator: 'user-ana', agora: AGORA,
  });
  assert.ok(interferiu);
  assert.equal(perdedora.estado, 'ja_existia');
  const jobs = await db.prepare('SELECT COUNT(*) AS n FROM provisioning_jobs').bind().first();
  assert.equal(jobs.n, 1);
});

test('a criação do job entra no audit, sem segredo nenhum', async () => {
  const db = await cenario();
  const { job } = await criar(db);
  const linha = await db.prepare(
    "SELECT * FROM audit_log WHERE acao = 'provisionamento.job_criado'",
  ).bind().first();
  assert.equal(linha.store_id, LOJA.id);
  assert.equal(linha.alvo, job.id);
  // Não há token nem envelope no mundo — e o audit também não os inventa.
  assert.ok(!linha.depois.includes('agent_token'));
  assert.ok(!linha.depois.includes('envelope'));
});

test('sem passo concluído não há job: a loja não tem nada agendado', async () => {
  const db = await cenario();
  assert.equal(await jobDeProvisionamento(db, LOJA.id), null);
});

// ── B2 — recuperação: um job terminal não condena a loja (§11.5) ────────────
//
// A recuperação cria um job NOVO. O token do ciclo morto NÃO é revogado na
// criação — a revogação é do claim vencedor do job novo (rotação é por
// entrega, M4): a loja fica com o token antigo até lá e com exactamente um
// ativo a partir daí. Um job vivo (pending/running/succeeded) continua a
// bloquear.

// Põe o job da loja num estado terminal, como o ciclo de vida real faria.
async function terminarJob(db, estado) {
  await db.prepare(
    'UPDATE provisioning_jobs SET estado = ?, finished_at = ? WHERE store_id = ?',
  ).bind(estado, AGORA.toISOString(), LOJA.id).run();
}

test('um job failed volta a provisioning por uma conclusão posterior do wizard', async () => {
  const db = await cenario();
  await criarHost(db, { id: 'host-1', pool: POOL_PADRAO });
  const { job: primeiro } = await criar(db);

  // O primeiro ciclo chega a ser entregue: token A fica ativo.
  const entregaA = await reclamar(db);
  const tokenA = entregaA.job.payload.agent_token;
  assert.equal((await tokensAtivos(db)).length, 1);
  await terminarJob(db, 'failed');

  const { estado, job: recuperado } = await criarJobDeProvisionamento(db, {
    loja: LOJA, desiredRevision: 2, ator: 'user-ana', agora: AGORA,
  });
  assert.equal(estado, 'criado');
  assert.notEqual(recuperado.id, primeiro.id);
  assert.equal(recuperado.estado, 'pending');
  assert.equal(recuperado.desired_revision, 2);
  // «O job da loja» passa a ser o mais recente.
  assert.equal((await jobDeProvisionamento(db, LOJA.id)).id, recuperado.id);
  // Na criação da recuperação o token A continua ativo — a rotação acontece
  // no claim do job novo, não aqui.
  assert.equal((await tokensAtivos(db)).length, 1);
  assert.equal((await autenticarAgente(db, pedidoBearer(tokenA))).storeId, LOJA.id);

  // O claim do job novo: token B nasce, token A morre — UM só ativo.
  const entregaB = await reclamar(db);
  const tokenB = entregaB.job.payload.agent_token;
  assert.notEqual(tokenB, tokenA);
  const ativos = await tokensAtivos(db);
  assert.equal(ativos.length, 1);
  await assert.rejects(autenticarAgente(db, pedidoBearer(tokenA)), { estado: 401 });
  assert.equal((await autenticarAgente(db, pedidoBearer(tokenB))).storeId, LOJA.id);

  // O audit regista a recuperação — sem token nem envelope.
  const linha = await db.prepare(
    "SELECT * FROM audit_log WHERE acao = 'provisionamento.job_recriado'",
  ).bind().first();
  assert.equal(linha.store_id, LOJA.id);
  assert.equal(linha.alvo, recuperado.id);
  const depois = JSON.parse(linha.depois);
  assert.equal(depois.recupera_job, primeiro.id);
  assert.equal(depois.motivo, 'failed');
  assert.ok(!linha.depois.includes(tokenB));
});

test('um job expired recupera da mesma forma', async () => {
  const db = await cenario();
  const { job: primeiro } = await criar(db);
  await terminarJob(db, 'expired');

  const { estado, job: recuperado } = await criarJobDeProvisionamento(db, {
    loja: LOJA, desiredRevision: 2, ator: 'user-ana', agora: AGORA,
  });
  assert.equal(estado, 'criado');
  assert.notEqual(recuperado.id, primeiro.id);
  const linha = await db.prepare(
    "SELECT depois FROM audit_log WHERE acao = 'provisionamento.job_recriado'",
  ).bind().first();
  assert.equal(JSON.parse(linha.depois).motivo, 'expired');
});

test('um job succeeded NÃO é recriado pelo wizard — rotação é ação explícita', async () => {
  const db = await cenario();
  await criarHost(db, { id: 'host-1', pool: POOL_PADRAO });
  const { job: primeiro } = await criar(db);
  const entrega = await reclamar(db);
  const token = entrega.job.payload.agent_token;
  await terminarJob(db, 'succeeded');

  const { estado, job } = await criar(db);
  assert.equal(estado, 'ja_existia');
  assert.equal(job.id, primeiro.id);
  const jobs = await db.prepare('SELECT COUNT(*) AS n FROM provisioning_jobs').bind().first();
  assert.equal(jobs.n, 1);
  // E o token da loja viva continua a autenticar — nada o revogou.
  assert.equal((await tokensAtivos(db)).length, 1);
  assert.equal((await autenticarAgente(db, pedidoBearer(token))).storeId, LOJA.id);
});

test('duas recuperações concorrentes não duplicam jobs', async () => {
  const db = await cenario();
  await criar(db);
  await terminarJob(db, 'failed');

  // A segunda conclusão corre «dentro» do batch da primeira: perde a corrida
  // na guarda e fica com o job da primeira.
  let interferiu = false;
  const dbEmCorrida = {
    ...db,
    async batch(statements) {
      if (!interferiu) {
        interferiu = true;
        assert.equal((await criarJobDeProvisionamento(db, {
          loja: LOJA, desiredRevision: 2, ator: 'user-ana', agora: AGORA,
        })).estado, 'criado');
      }
      return db.batch(statements);
    },
  };
  const perdedora = await criarJobDeProvisionamento(dbEmCorrida, {
    loja: LOJA, desiredRevision: 2, ator: 'user-ana', agora: AGORA,
  });
  assert.ok(interferiu);
  assert.equal(perdedora.estado, 'ja_existia');

  // Um job morto + um vivo; a criação não tocou em credenciais.
  const jobs = await db.prepare(
    'SELECT estado, COUNT(*) AS n FROM provisioning_jobs GROUP BY estado ORDER BY estado',
  ).bind().all();
  assert.deepEqual(jobs.results.map((r) => ({ ...r })), [
    { estado: 'failed', n: 1 }, { estado: 'pending', n: 1 },
  ]);
  const { n } = await db.prepare('SELECT COUNT(*) AS n FROM agent_tokens').bind().first();
  assert.equal(n, 0);
});
