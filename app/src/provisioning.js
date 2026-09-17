// Criação do provisioning job (BETA-ARCHITECTURE.md §7.2, §5).
//
// Quem cria o job é o CONTROL PLANE, quando o lojista conclui o passo «Loja»
// do wizard. Nunca o host, nunca o browser. O job não nomeia host nenhum: o
// host reclama-o do seu pool, e o claim é atómico e server-side — isso é M2,
// e nada disso vive aqui.
//
// O agent token é gerado aqui, porque o control plane é dono do hash. O valor
// em claro entra UMA vez no payload do job — é assim que o provisionador o
// escreve em `env/<loja>.env` — e não existe em mais lado nenhum. O audit
// regista a criação do job, nunca o token.
//
// Estados: o vocabulário de §5, sem máquina de estados nova
// (`pending → running → succeeded | failed | expired`, no CHECK da tabela).
//
// Criação única, sem ler-depois-escrever: as duas statements entram num batch
// tudo-ou-nada e cada uma traz a sua guarda `WHERE NOT EXISTS`. Duas conclusões
// concorrentes do passo 1 — uma cria o par (token, job), a outra grava zero
// linhas e devolve o job que já existe.

import { ErroHttp } from './http.js';
import { gerarTokenOpaco, hashDeToken } from './agente.js';
import { registar } from './audit.js';

export const TIPO_PROVISIONAR = 'provisionar';
export const VERSAO_PAYLOAD = 'provisionar/1';

// O pool por omissão da beta. O pool é do host, não da loja: é por aqui que um
// host reclama trabalho (§7.2). Uma loja com destino a outro pool é operação,
// não self-service.
export const POOL_PADRAO = 'beta';

// Um job que ninguém reclama não fica pendente para sempre. Sete dias cobrem
// um fim de semana e um host de férias; passado isso é caso de operação.
export const TTL_JOB_DIAS = 7;

const SELECT_JOB = `SELECT id, store_id, host_id, pool, tipo, estado, passo, desired_revision,
         created_at, expires_at
  FROM provisioning_jobs WHERE store_id = ? AND tipo = '${TIPO_PROVISIONAR}'`;

export async function jobDeProvisionamento(db, storeId) {
  return db.prepare(SELECT_JOB).bind(storeId).first();
}

// Cria o job de provisionamento da loja, uma só vez.
//
// Devolve { estado: 'criado' | 'ja_existia', job }. O token em claro sai
// apenas dentro do payload gravado — esta função não o devolve a quem chama,
// para não haver caminho por onde ele chegue ao browser.
export async function criarJobDeProvisionamento(db, {
  loja, desiredRevision, ator, pool = POOL_PADRAO, agora = new Date(),
}) {
  const existente = await jobDeProvisionamento(db, loja.id);
  if (existente) return { estado: 'ja_existia', job: existente };

  const token = gerarTokenOpaco();
  const jobId = crypto.randomUUID();
  const iso = agora.toISOString();
  const expira = new Date(agora.getTime() + TTL_JOB_DIAS * 24 * 60 * 60 * 1000).toISOString();
  const payload = JSON.stringify({
    versao: VERSAO_PAYLOAD,
    slug: loja.slug,
    nome: loja.nome,
    desired_revision: desiredRevision,
    agent_token: token,
  });

  const resultados = await db.batch([
    db.prepare(
      `INSERT INTO agent_tokens (id, store_id, token_hash, criado_em)
       SELECT ?, ?, ?, ?
       WHERE NOT EXISTS (SELECT 1 FROM provisioning_jobs
                         WHERE store_id = ? AND tipo = '${TIPO_PROVISIONAR}')`,
    ).bind(crypto.randomUUID(), loja.id, await hashDeToken(token), iso, loja.id),
    db.prepare(
      `INSERT INTO provisioning_jobs
         (id, store_id, host_id, pool, tipo, estado, payload, desired_revision,
          created_at, expires_at)
       SELECT ?, ?, NULL, ?, '${TIPO_PROVISIONAR}', 'pending', ?, ?, ?, ?
       WHERE NOT EXISTS (SELECT 1 FROM provisioning_jobs
                         WHERE store_id = ? AND tipo = '${TIPO_PROVISIONAR}')`,
    ).bind(jobId, loja.id, pool, payload, desiredRevision, iso, expira, loja.id),
  ]);

  const gravadas = resultados.reduce((total, r) => total + r.meta.changes, 0);
  if (gravadas === 0) {
    // Outra conclusão do passo ganhou a corrida: o job dela serve.
    const job = await jobDeProvisionamento(db, loja.id);
    if (job) return { estado: 'ja_existia', job };
  }
  if (gravadas !== 2) {
    throw new ErroHttp(409, 'O provisionamento desta loja não pôde ser agendado.');
  }

  await registar(db, {
    storeId: loja.id,
    ator,
    acao: 'provisionamento.job_criado',
    alvo: jobId,
    depois: { pool, desired_revision: desiredRevision, tipo: TIPO_PROVISIONAR },
    agora,
  });
  return { estado: 'criado', job: await jobDeProvisionamento(db, loja.id) };
}
