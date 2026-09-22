// Criação do provisioning job (BETA-ARCHITECTURE.md §7.2, §5) e, desde M2-B,
// o claim atómico, a lease, o progresso por passo e o resultado final.
//
// Quem cria o job é o CONTROL PLANE, quando o lojista conclui o passo «Loja»
// do wizard. Nunca o host, nunca o browser. O job não nomeia host nenhum: o
// host reclama-o do seu pool, e o claim é atómico e server-side.
//
// O agent token é gerado aqui, porque o control plane é dono do hash. Em
// claro, ele NUNCA é persistido: na `agent_tokens` fica o hash, e no payload
// do job fica um envelope cifrado com o mecanismo de §3.13 já usado nas
// credenciais dos lojistas (src/cifra.js) — DEK por registo, envelopada com a
// KEK versionada da plataforma. O provisionador continua a receber o valor em
// claro «uma vez, no payload» (§7.2): a decifra acontece em `reclamarJob()`,
// no momento autorizado da entrega, e o token existe só em memória e na
// resposta HTTPS do claim — nunca no audit, nunca numa leitura do dashboard.
//
// O que fica gravado, por representação:
//   agent_tokens.token_hash          SHA-256 do token (é por aqui que ele
//                                    autentica depois)
//   payload.agent_token_envelope     ciphertext + iv + wrapped_dek +
//                                    wrapped_dek_iv + kek_version
//
// Estados: o vocabulário de §5, sem máquina de estados nova
// (`pending → running → succeeded | failed | expired`, no CHECK da tabela).
//
// Criação única, sem ler-depois-escrever: as statements entram num batch
// tudo-ou-nada e cada INSERT traz a sua guarda `WHERE NOT EXISTS`. Duas
// conclusões concorrentes do passo 1 — uma cria o par (token, job), a outra
// grava zero linhas e devolve o job que já existe.
//
// Recuperação (§11.5: «se uma recuperação só for possível com SQL manual, o
// desenho está incompleto»): um job terminal `failed`/`expired` não condena a
// loja. Uma conclusão posterior do passo «Loja» cria um job NOVO — com token
// NOVO e o anterior revogado no mesmo batch, para nunca haver dois tokens
// ativos da mesma loja. Um job `pending`, `running` ou `succeeded` continua a
// bloquear: reprovisionar por cima de trabalho vivo ou de uma loja já
// provisionada é a ação explícita `reprovisionar` do dashboard, não um
// efeito colateral do wizard.

import { ErroHttp } from './http.js';
import { gerarTokenOpaco, hashDeToken } from './agente.js';
import { cifrar, decifrar, desenveloparDEK, enveloparDEK, gerarDEK } from './cifra.js';
import { registar } from './audit.js';

export const TIPO_PROVISIONAR = 'provisionar';
// provisionar/2: o agent token deixou de viajar em claro dentro do payload.
export const VERSAO_PAYLOAD = 'provisionar/2';

// O AAD segue a convenção de §3.13 — ligado à loja, para um envelope copiado
// da loja A para a loja B não decifrar — com o propósito no prefixo, para o
// envelope de uma credencial da MESMA loja também não poder ser trocado por
// este. Mesmo mecanismo, mesmas funções; só o AAD é que é mais específico.
export const aadDoAgentToken = (storeId) => `agent-token:${storeId}`;

// O pool por omissão da beta. O pool é do host, não da loja: é por aqui que um
// host reclama trabalho (§7.2). Uma loja com destino a outro pool é operação,
// não self-service.
export const POOL_PADRAO = 'beta';

// Um job que ninguém reclama não fica pendente para sempre. Sete dias cobrem
// um fim de semana e um host de férias; passado isso é caso de operação.
export const TTL_JOB_DIAS = 7;

// Retry bounded com recuo crescente (§5 «Retry»): depois de esgotadas as
// tentativas o job fica `failed` e visível; antes disso, cada recomeço espera
// um recuo que cresce com o número de tentativas já feitas. RECUO_TENTATIVA_
// MINUTOS[i] é o recuo depois da tentativa i+1; a lista tem de ter
// MAX_TENTATIVAS_JOB − 1 entradas (não há recuo depois da última).
export const MAX_TENTATIVAS_JOB = 3;
export const RECUO_TENTATIVA_MINUTOS = Object.freeze([5, 15]);

// Um job nestes estados bloqueia a criação de outro pelo wizard: `pending` e
// `running` são trabalho vivo; `succeeded` é uma loja provisionada (§7.2:
// «Rotação = job novo» é ação explícita, não efeito do wizard). Só `failed` e
// `expired` abrem o caminho de recuperação.
const ESTADOS_BLOQUEIAM_NOVO_JOB = `('pending', 'running', 'succeeded')`;

// O envelope do agent token, na mesma forma que `store_credentials` guarda
// uma credencial (§3.13): DEK própria para este registo, envelopada com a KEK
// da versão atual. A `kek_version` viaja com o envelope para a rotação de KEK
// não invalidar jobs já criados.
function kekAtual(keystore) {
  const chave = keystore.keks.get(keystore.versaoAtual);
  if (!chave) throw new ErroHttp(500, 'Keystore de credenciais indisponível.');
  return chave;
}

async function cifrarAgentToken(keystore, storeId, token) {
  const aad = aadDoAgentToken(storeId);
  const dek = gerarDEK();
  const { ciphertext, iv } = await cifrar(dek, aad, token);
  const envelopada = await enveloparDEK(kekAtual(keystore), aad, dek);
  return {
    ciphertext,
    iv,
    wrapped_dek: envelopada.ciphertext,
    wrapped_dek_iv: envelopada.iv,
    kek_version: keystore.versaoAtual,
  };
}

// O outro lado do envelope, para M2 usar no momento autorizado da entrega ao
// host. Vive aqui e não no provisionador para o formato ter um único dono.
// Quem chama recebe uma string em claro e é responsável por ela não ir parar a
// logs, ao audit nem a uma resposta de browser.
// `storeId` vem do `provisioning_jobs.store_id` de quem chama, e é ele que
// forma o AAD: um envelope transplantado para o job de outra loja não decifra.
export async function decifrarAgentToken(keystore, storeId, payload) {
  const envelope = payload?.agent_token_envelope;
  if (!envelope) throw new ErroHttp(500, 'Job sem credencial de agente.');
  const chave = keystore?.keks?.get(envelope.kek_version);
  if (!chave) throw new ErroHttp(500, 'Keystore de credenciais indisponível.');
  const aad = aadDoAgentToken(storeId);
  const dek = await desenveloparDEK(chave, aad, {
    ciphertext: envelope.wrapped_dek, iv: envelope.wrapped_dek_iv,
  });
  return decifrar(dek, aad, { ciphertext: envelope.ciphertext, iv: envelope.iv });
}

// O job mais recente da loja — com histórico de recuperações, «o job da loja»
// passa a ser o último, não qualquer um. `last_error` é seguro para o
// dashboard: curto, sem segredos (LIMITE_ERRO) — é o que explica um recomeço
// por recuo ou um falhanço terminal.
const SELECT_JOB = `SELECT id, store_id, host_id, pool, tipo, estado, passo, desired_revision,
         created_at, expires_at, last_error
  FROM provisioning_jobs WHERE store_id = ? AND tipo = '${TIPO_PROVISIONAR}'
  ORDER BY created_at DESC, rowid DESC LIMIT 1`;

export async function jobDeProvisionamento(db, storeId) {
  return db.prepare(SELECT_JOB).bind(storeId).first();
}

// Cria o job de provisionamento da loja — ou, se o anterior terminou
// `failed`/`expired`, o job de recuperação que substitui esse ciclo.
//
// Devolve { estado: 'criado' | 'ja_existia', job }. O token em claro sai
// apenas dentro do payload gravado — esta função não o devolve a quem chama,
// para não haver caminho por onde ele chegue ao browser.
export async function criarJobDeProvisionamento(db, {
  loja, desiredRevision, ator, keystore, pool = POOL_PADRAO, agora = new Date(),
}) {
  if (!keystore?.keks?.size) throw new ErroHttp(500, 'Keystore de credenciais indisponível.');
  const existente = await jobDeProvisionamento(db, loja.id);
  const recuperacao = existente !== null
    && !['pending', 'running', 'succeeded'].includes(existente.estado);
  if (existente && !recuperacao) return { estado: 'ja_existia', job: existente };

  const token = gerarTokenOpaco();
  const jobId = crypto.randomUUID();
  const iso = agora.toISOString();
  const expira = new Date(agora.getTime() + TTL_JOB_DIAS * 24 * 60 * 60 * 1000).toISOString();
  // A cifra acontece ANTES do batch: uma KEK em falta ou uma falha de cifra
  // lança aqui, sem nada persistido — nem token, nem job. O batch a seguir
  // continua a ser tudo-ou-nada.
  const envelope = await cifrarAgentToken(keystore, loja.id, token);
  const payload = JSON.stringify({
    versao: VERSAO_PAYLOAD,
    slug: loja.slug,
    nome: loja.nome,
    desired_revision: desiredRevision,
    agent_token_envelope: envelope,
  });

  // A guarda é a mesma nas três escritas: não pode existir um job vivo
  // (`pending`/`running`/`succeeded`) da loja. Na recuperação, o job morto
  // não barra — e o token anterior é revogado no MESMO batch, para a loja
  // nunca ficar com dois tokens ativos (ou um token ativo de um ciclo morto).
  const guarda = `NOT EXISTS (SELECT 1 FROM provisioning_jobs
    WHERE store_id = ? AND tipo = '${TIPO_PROVISIONAR}'
      AND estado IN ${ESTADOS_BLOQUEIAM_NOVO_JOB})`;
  const resultados = await db.batch([
    // A revogação traz a MESMA guarda: quem perde a corrida não revoga o
    // token do vencedor — sem a guarda, o batch do perdedor apagava o token
    // ativo que o do vencedor acabou de criar.
    db.prepare(
      `UPDATE agent_tokens SET revogado_em = ?
       WHERE store_id = ? AND revogado_em IS NULL AND ${guarda}`,
    ).bind(iso, loja.id, loja.id),
    db.prepare(
      `INSERT INTO agent_tokens (id, store_id, token_hash, criado_em)
       SELECT ?, ?, ?, ? WHERE ${guarda}`,
    ).bind(crypto.randomUUID(), loja.id, await hashDeToken(token), iso, loja.id),
    db.prepare(
      `INSERT INTO provisioning_jobs
         (id, store_id, host_id, pool, tipo, estado, payload, desired_revision,
          created_at, expires_at)
       SELECT ?, ?, NULL, ?, '${TIPO_PROVISIONAR}', 'pending', ?, ?, ?, ?
       WHERE ${guarda}`,
    ).bind(jobId, loja.id, pool, payload, desiredRevision, iso, expira, loja.id),
  ]);

  const [, tokenGravado, jobGravado] = resultados.map((r) => r.meta.changes);
  if (jobGravado === 0) {
    // Outra conclusão do passo ganhou a corrida: o job dela serve.
    const job = await jobDeProvisionamento(db, loja.id);
    if (job) return { estado: 'ja_existia', job };
  }
  if (tokenGravado !== 1 || jobGravado !== 1) {
    throw new ErroHttp(409, 'O provisionamento desta loja não pôde ser agendado.');
  }

  await registar(db, {
    storeId: loja.id,
    ator,
    acao: recuperacao ? 'provisionamento.job_recriado' : 'provisionamento.job_criado',
    alvo: jobId,
    depois: recuperacao
      ? {
        pool,
        desired_revision: desiredRevision,
        tipo: TIPO_PROVISIONAR,
        recupera_job: existente.id,
        motivo: existente.estado,
      }
      : { pool, desired_revision: desiredRevision, tipo: TIPO_PROVISIONAR },
    agora,
  });
  return { estado: 'criado', job: await jobDeProvisionamento(db, loja.id) };
}

// ---------------------------------------------------------------------------
// M2-B — claim atómico, lease, progresso por passo e resultado final
// (CONTRATO-API §«Plano de agente»; BETA-ARCHITECTURE §5, §7.2).
//
// `expires_at` tem dois significados conforme o estado: num job `pending` é o
// TTL do job (TTL_JOB_DIAS, a contar da criação); num job `running` é o fim
// da lease. `available_at` é o recuo entre tentativas (só em `pending`). O
// sweep resolve as passagens de prazo.
//
// A lease de 30 minutos cobre uma execução completa do provisionador com
// folga larga (os passos são locais: pastas, ficheiros, bases, um systemctl).
// A arquitetura não fixa o número; se a prática mostrar jobs legítimos a
// estourar a lease, é aqui que se mexe.
export const LEASE_JOB_MINUTOS = 30;

// O passo é um nome curto e estável que o dashboard pode mostrar tal qual.
// Alfabeto fechado: nada de markup, espaços ou path separators vindos do host.
export const PASSO_VALIDO = /^[a-z0-9][a-z0-9_-]{0,59}$/;

// O host é instruído a nunca pôr segredos no erro; o corte de tamanho é a
// rede de segurança do lado de cá.
const LIMITE_ERRO = 500;

// O recuo de cada tentativa, em formato de modificador SQLite — construído a
// partir da constante, para não haver valores espalhados.
const RECUO_CASE = `CASE attempts ${RECUO_TENTATIVA_MINUTOS
  .map((minutos, i) => `WHEN ${i + 1} THEN '+${minutos} minutes'`)
  .join(' ')} ELSE '+${RECUO_TENTATIVA_MINUTOS[RECUO_TENTATIVA_MINUTOS.length - 1]} minutes' END`;

// Sweep oportunista — corre à entrada de cada operação de provisioning (não
// há cron no Worker; cada endpoint é o ponto de manutenção):
//   running com lease estourada e tentativas esgotadas → failed, terminal e
//     visível (§5: «depois fica failed e visível»);
//   running com lease estourada → pending outra vez, sem dono, com o recuo da
//     tentativa seguinte em available_at. A tentativa já contou no claim. O
//     expires_at volta a ser TTL de job, para o job continuar reclamável; o
//     passo da tentativa morta é limpo AQUI — durante o recuo (5/15 min) o
//     dashboard não pode mostrar o progresso de quem já perdeu a lease, só o
//     last_error a explicar o recomeço (LOW-1);
//   pending com TTL esgotado → expired, e nunca mais é entregue.
export async function varrerJobsExpirados(db, agora = new Date()) {
  const iso = agora.toISOString();
  await db.batch([
    db.prepare(
      `UPDATE provisioning_jobs
       SET estado = 'failed', finished_at = ?,
           last_error = 'tentativas esgotadas sem resultado'
       WHERE tipo = '${TIPO_PROVISIONAR}' AND estado = 'running'
         AND expires_at <= ? AND attempts >= ?`,
    ).bind(iso, iso, MAX_TENTATIVAS_JOB),
    db.prepare(
      `UPDATE provisioning_jobs
       SET estado = 'pending', host_id = NULL, started_at = NULL,
           passo = NULL,
           last_error = 'lease expirou sem resultado',
           expires_at = strftime('%Y-%m-%dT%H:%M:%fZ', created_at, '+${TTL_JOB_DIAS} days'),
           available_at = strftime('%Y-%m-%dT%H:%M:%fZ', ?, ${RECUO_CASE})
       WHERE tipo = '${TIPO_PROVISIONAR}' AND estado = 'running'
         AND expires_at <= ? AND attempts < ?`,
    ).bind(iso, iso, MAX_TENTATIVAS_JOB),
    db.prepare(
      `UPDATE provisioning_jobs SET estado = 'expired'
       WHERE tipo = '${TIPO_PROVISIONAR}' AND estado = 'pending' AND expires_at <= ?`,
    ).bind(iso),
  ]);
}

// O claim (§7.2): atribuição atómica e server-side de, no máximo, um job
// pending do pool do host — e já fora de recuo. O pedido não nomeia loja; o
// payload não nomeia host. Dois hosts a reclamar ao mesmo tempo: o UPDATE
// condicional é a única porta — um deles grava 0 linhas e volta a tentar com
// o candidato seguinte.
//
// É aqui, e só aqui, que o agent token é decifrado: o valor em claro vai na
// resposta HTTPS ao provisionador e não fica gravado em lado nenhum deste
// lado. O audit regista a atribuição — nunca o token nem o envelope.
export async function reclamarJob(db, { hostId, pool, keystore, agora = new Date() }) {
  await varrerJobsExpirados(db, agora);
  const iso = agora.toISOString();
  const leaseExpira = new Date(agora.getTime() + LEASE_JOB_MINUTOS * 60 * 1000).toISOString();

  let entrega = null;
  for (let tentativa = 0; tentativa < 3 && !entrega; tentativa++) {
    const candidato = await db.prepare(
      `SELECT id, store_id, payload FROM provisioning_jobs
       WHERE tipo = '${TIPO_PROVISIONAR}' AND estado = 'pending' AND pool = ?
         AND expires_at > ? AND (available_at IS NULL OR available_at <= ?)
       ORDER BY created_at LIMIT 1`,
    ).bind(pool, iso, iso).first();
    if (!candidato) return null;

    // A decifra acontece ANTES de marcar o job: uma KEK em falta ou um
    // envelope ilegível lança aqui, com o job ainda pending — em vez de
    // queimar uma lease de 30 minutos por cada claim condenado.
    const payload = JSON.parse(candidato.payload);
    const agentToken = await decifrarAgentToken(keystore, candidato.store_id, payload);

    // A porta atómica: se outro host reclamou entretanto, changes = 0 e o
    // ciclo tenta o candidato seguinte. Uma tentativa nova recomeça do passo
    // 1 (§7.2): o progresso e o erro da tentativa morta são limpos AQUI, para
    // um job novamente `running` nunca mostrar passo ou last_error obsoletos.
    const r = await db.prepare(
      `UPDATE provisioning_jobs
       SET estado = 'running', host_id = ?, started_at = ?, expires_at = ?,
           attempts = attempts + 1, passo = NULL, last_error = NULL
       WHERE id = ? AND estado = 'pending'`,
    ).bind(hostId, iso, leaseExpira, candidato.id).run();
    if (r.meta.changes === 1) {
      entrega = { jobId: candidato.id, storeId: candidato.store_id, payload, agentToken };
    }
  }
  if (!entrega) return null;

  await registar(db, {
    storeId: entrega.storeId,
    ator: `host:${hostId}`,
    acao: 'provisionamento.job_atribuido',
    alvo: entrega.jobId,
    depois: { pool, lease_expira_em: leaseExpira },
    agora,
  });
  return {
    job: {
      id: entrega.jobId,
      tipo: TIPO_PROVISIONAR,
      lease_expira_em: leaseExpira,
      payload: {
        versao: entrega.payload.versao,
        slug: entrega.payload.slug,
        nome: entrega.payload.nome,
        desired_revision: entrega.payload.desired_revision,
        agent_token: entrega.agentToken,
      },
    },
  };
}

// A classificação de uma escrita recusada pela guarda condicional. A guarda
// é o UPDATE (id + host_id + estado esperado); esta leitura é SÓ para
// traduzir o insucesso na semântica 404/409 do contrato — nunca foi porta de
// concorrência. Um job só é visível ao host que o detém: id de job de outro
// host, ou de um job sem dono, é 404 — indistinguível de inexistente.
async function falhaDeEscrita(db, jobId, hostId) {
  const job = await db.prepare(
    `SELECT host_id, estado FROM provisioning_jobs
     WHERE id = ? AND tipo = '${TIPO_PROVISIONAR}'`,
  ).bind(jobId).first();
  if (!job || job.host_id !== hostId) throw new ErroHttp(404, 'Job não encontrado.');
  throw new ErroHttp(409, 'O job já não está em execução.');
}

export async function registarPasso(db, { jobId, hostId, passo, agora = new Date() }) {
  if (!PASSO_VALIDO.test(passo ?? '')) throw new ErroHttp(400, 'Passo inválido.');
  await varrerJobsExpirados(db, agora);
  // A própria escrita é a guarda de ownership e de estado: se a lease expirou
  // e outro host reclamou o job, este UPDATE grava zero linhas — o host antigo
  // não corrompe o progresso do dono atual, mesmo que tenha validado tudo
  // antes da lease morrer.
  const r = await db.prepare(
    `UPDATE provisioning_jobs SET passo = ?
     WHERE id = ? AND host_id = ? AND estado = 'running'`,
  ).bind(passo, jobId, hostId).run();
  if (r.meta.changes === 0) return falhaDeEscrita(db, jobId, hostId);
  return { ok: true, passo };
}

// Resultado final. A reentrega do MESMO resultado é idempotente: confirma-se
// sem escrever nada — é o par do execution ledger do lado do host (§5), que
// reenvia o resultado até ter a confirmação.
export async function registarResultado(db, {
  jobId, hostId, estado, erro = null, agora = new Date(),
}) {
  if (estado !== 'succeeded' && estado !== 'failed') {
    throw new ErroHttp(400, 'Resultado inválido.');
  }
  const erroLimpo = erro == null ? null : String(erro).slice(0, LIMITE_ERRO);
  await varrerJobsExpirados(db, agora);
  // Como no passo: a escrita condicional é a única porta. Dois resultados
  // divergentes em corrida — o mesmo host a reenviar, ou o host antigo contra
  // o novo dono — só um grava; o outro cai na classificação e recebe 409/404.
  const r = await db.prepare(
    `UPDATE provisioning_jobs SET estado = ?, last_error = ?, finished_at = ?
     WHERE id = ? AND host_id = ? AND estado = 'running'`,
  ).bind(estado, erroLimpo, agora.toISOString(), jobId, hostId).run();
  if (r.meta.changes === 1) {
    const job = await db.prepare(
      'SELECT store_id FROM provisioning_jobs WHERE id = ?',
    ).bind(jobId).first();
    await registar(db, {
      storeId: job.store_id,
      ator: `host:${hostId}`,
      acao: 'provisionamento.job_resultado',
      alvo: jobId,
      depois: { estado },
      agora,
    });
    return { ok: true, estado };
  }

  const job = await db.prepare(
    `SELECT host_id, estado, last_error FROM provisioning_jobs
     WHERE id = ? AND tipo = '${TIPO_PROVISIONAR}'`,
  ).bind(jobId).first();
  if (!job || job.host_id !== hostId) throw new ErroHttp(404, 'Job não encontrado.');
  if (job.estado === 'succeeded' || job.estado === 'failed') {
    if (job.estado === estado && (job.last_error ?? null) === erroLimpo) {
      return { ok: true, idempotente: true, estado: job.estado };
    }
    throw new ErroHttp(409, 'O job já tem um resultado final diferente.');
  }
  throw new ErroHttp(409, 'O job já não está em execução.');
}
