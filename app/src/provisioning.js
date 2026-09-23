// Criação do provisioning job (BETA-ARCHITECTURE.md §7.2, §5) e, desde M2-B,
// o claim atómico, a lease, o progresso por passo e o resultado final.
//
// Quem cria o job é o CONTROL PLANE, quando o lojista conclui o passo «Loja»
// do wizard. Nunca o host, nunca o browser. O job não nomeia host nenhum: o
// host reclama-o do seu pool, e o claim é atómico e server-side.
//
// O AGENT_TOKEN é cunhado no CLAIM, nunca na criação (decisão M4, opção A).
// Um job `pending` não carrega segredo nenhum: o payload é só material
// estrutural (versão, slug, nome, revisão), por isso a criação do job não
// precisa de KEK e um job pendente lido em fuga não vale nada. No claim
// vencedor o control plane gera um token NOVO (CSPRNG), grava APENAS o hash
// em `agent_tokens`, revoga o(s) token(s) ativo(s) anterior(es) da loja e
// entrega o plaintext UMA vez, na resposta HTTPS ao host vencedor — nunca em
// D1, payload, audit, log, erro ou dashboard. Cada nova entrega invalida a
// anterior: no re-claim do mesmo job (lease perdida) só o host novo fica com
// um token válido, e a loja nunca tem dois tokens ativos. Cada entrega é
// identificada por um `claim_nonce` único (migration 0003): as escritas de
// token e o audit da atribuição só correm se as autorizar a MESMA entrega que
// ganhou o job — dois claims concorrentes do mesmo host não se invalidam
// (ver reclamarJob).
//
// Formato do payload: `provisionar/3`, sem envelope. Jobs `provisionar/2`
// (agent token em envelope cifrado dentro do payload) são TRANSICIONADOS no
// claim: o envelope é obsoleto e nem é lido — uma KEK antiga em falta ou um
// envelope corrompido não impedem o claim — e o job é persistido no formato
// novo, sem material secreto antigo. Um job cujo payload esteja
// estruturalmente corrompido é marcado `failed` com um erro seguro e o claim
// continua ao candidato seguinte: um job venenoso nunca bloqueia o pool
// (HIGH-2).
//
// Estados: o vocabulário de §5, sem máquina de estados nova
// (`pending → running → succeeded | failed | expired`, no CHECK da tabela).
//
// Criação única, sem ler-depois-escrever: o INSERT traz a sua guarda
// `WHERE NOT EXISTS` — duas conclusões concorrentes do passo 1 produzem um
// só job, e a que perde fica com o job do vencedor.
//
// Recuperação (§11.5: «se uma recuperação só for possível com SQL manual, o
// desenho está incompleto»): um job terminal `failed`/`expired` não condena a
// loja. Uma conclusão posterior do passo «Loja» cria um job NOVO. O token do
// ciclo morto NÃO é revogado na criação — a revogação é do claim vencedor do
// job novo (rotação é por entrega): a loja fica com o token antigo até lá e
// com exactamente um token ativo a partir daí. Um job `pending`, `running` ou
// `succeeded` continua a bloquear: reprovisionar por cima de trabalho vivo
// ou de uma loja já provisionada é a ação explícita `reprovisionar` do
// dashboard, não um efeito colateral do wizard.

import { ErroHttp } from './http.js';
import { gerarTokenOpaco, hashDeToken } from './agente.js';
import { registoStatement, registar } from './audit.js';
import { REDIGIDO } from './segredos.js';

export const TIPO_PROVISIONAR = 'provisionar';
// provisionar/2: o agent token deixou de viajar em claro dentro do payload.
// provisionar/3: o agent token deixou de existir no payload — é cunhado no
// claim (M4); não há envelope nem qualquer material secreto no job.
export const VERSAO_PAYLOAD = 'provisionar/3';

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
// Devolve { estado: 'criado' | 'ja_existia', job }. Não gera agent token e
// não precisa de keystore: o token é cunhado no claim (ver o cabeçalho) e um
// job `pending` não carrega segredo nenhum.
export async function criarJobDeProvisionamento(db, {
  loja, desiredRevision, ator, pool = POOL_PADRAO, agora = new Date(),
}) {
  const existente = await jobDeProvisionamento(db, loja.id);
  const recuperacao = existente !== null
    && !['pending', 'running', 'succeeded'].includes(existente.estado);
  if (existente && !recuperacao) return { estado: 'ja_existia', job: existente };

  const jobId = crypto.randomUUID();
  const iso = agora.toISOString();
  const expira = new Date(agora.getTime() + TTL_JOB_DIAS * 24 * 60 * 60 * 1000).toISOString();
  const payload = JSON.stringify({
    versao: VERSAO_PAYLOAD,
    slug: loja.slug,
    nome: loja.nome,
    desired_revision: desiredRevision,
  });

  // A guarda é a mesma de sempre: não pode existir um job vivo
  // (`pending`/`running`/`succeeded`) da loja. Na recuperação o job morto não
  // barra — e o token do ciclo morto NÃO é revogado aqui: a revogação é do
  // claim vencedor do job novo (rotação é por entrega), por isso a loja não
  // fica sem credencial enquanto o trabalho novo não é entregue.
  const guarda = `NOT EXISTS (SELECT 1 FROM provisioning_jobs
    WHERE store_id = ? AND tipo = '${TIPO_PROVISIONAR}'
      AND estado IN ${ESTADOS_BLOQUEIAM_NOVO_JOB})`;
  // O audit entra no MESMO batch que o INSERT, com a guarda inversa
  // (`EXISTS` do id que acabámos de tentar gravar): se a guarda do INSERT
  // recusou — outra conclusão ganhou a corrida — o audit grava zero linhas.
  // Nunca há commit sem audit nem audit sem commit (ver reclamarJob).
  const [jobGravado] = await db.batch([
    db.prepare(
      `INSERT INTO provisioning_jobs
         (id, store_id, host_id, pool, tipo, estado, payload, desired_revision,
          created_at, expires_at)
       SELECT ?, ?, NULL, ?, '${TIPO_PROVISIONAR}', 'pending', ?, ?, ?, ?
       WHERE ${guarda}`,
    ).bind(jobId, loja.id, pool, payload, desiredRevision, iso, expira, loja.id),
    registoStatement(db, {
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
      guarda: `EXISTS (SELECT 1 FROM provisioning_jobs WHERE id = ?)`,
      guardaArgs: [jobId],
    }),
  ]);

  if (jobGravado.meta.changes === 0) {
    // Outra conclusão do passo ganhou a corrida: o job dela serve.
    const job = await jobDeProvisionamento(db, loja.id);
    if (job) return { estado: 'ja_existia', job };
    throw new ErroHttp(409, 'O provisionamento desta loja não pôde ser agendado.');
  }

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

// Um AGENT_TOKEN/HOST_TOKEN em claro tem sempre esta forma (base64url sem
// padding, 32 bytes → 43 caracteres). O control plane NUNCA conhece o valor
// em claro — só o hash — por isso não pode redigir «a credencial conhecida»;
// redige pela FORMA: qualquer sequência isolada de 43 caracteres do alfabeto
// base64url é tratada como credencial e substituída antes de persistir. É o
// mínimo seguro para a propriedade «plaintext nunca em D1/dashboard» mesmo
// quando o host inclui o seu próprio token numa mensagem de erro — acidente
// ou não. Falso positivo (uma string legítima de 43 caracteres redigida) é
// aceitável num campo de erro; falso negativo não é.
const SEGREDO_EM_TEXTO = /(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{43}(?![A-Za-z0-9_-])/g;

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
           last_error = 'tentativas esgotadas sem resultado',
           claim_nonce = NULL
       WHERE tipo = '${TIPO_PROVISIONAR}' AND estado = 'running'
         AND expires_at <= ? AND attempts >= ?`,
    ).bind(iso, iso, MAX_TENTATIVAS_JOB),
    db.prepare(
      `UPDATE provisioning_jobs
       SET estado = 'pending', host_id = NULL, started_at = NULL,
           claim_nonce = NULL, passo = NULL,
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

// A análise estrutural do payload — a única validação que o claim faz. Um
// `provisionar/2` é aceite: o envelope é obsoleto e NEM É LIDO, por isso uma
// KEK antiga em falta ou um envelope corrompido não impedem o claim. Devolve
// { ok: true, payload, campos } — o payload canónico no formato novo, é assim
// que um /2 perde o envelope ao ser reclamado — ou { ok: false, motivo }, com
// um motivo seguro: descreve a forma, nunca o conteúdo.
const VERSOES_ACEITES = new Set(['provisionar/2', VERSAO_PAYLOAD]);

function analisarPayload(bruto) {
  let payload;
  try {
    payload = JSON.parse(bruto);
  } catch {
    return { ok: false, motivo: 'payload não é JSON válido' };
  }
  if (typeof payload !== 'object' || payload === null || Array.isArray(payload)) {
    return { ok: false, motivo: 'payload não é um objeto' };
  }
  if (!VERSOES_ACEITES.has(payload.versao)) {
    return { ok: false, motivo: 'versão de payload não suportada' };
  }
  if (typeof payload.slug !== 'string' || !payload.slug
      || typeof payload.nome !== 'string' || !payload.nome
      || !Number.isSafeInteger(payload.desired_revision) || payload.desired_revision < 0) {
    return { ok: false, motivo: 'payload estruturalmente inválido' };
  }
  return {
    ok: true,
    payload: JSON.stringify({
      versao: VERSAO_PAYLOAD,
      slug: payload.slug,
      nome: payload.nome,
      desired_revision: payload.desired_revision,
    }),
    campos: {
      slug: payload.slug,
      nome: payload.nome,
      desired_revision: payload.desired_revision,
    },
  };
}

// O claim (§7.2): atribuição atómica e server-side de, no máximo, um job
// pending do pool do host — e já fora de recuo. O pedido não nomeia loja; o
// payload não nomeia host. Dois hosts a reclamar ao mesmo tempo: o UPDATE
// condicional é a única porta — um deles grava 0 linhas e volta a tentar com
// o candidato seguinte.
//
// É aqui, e só aqui, que o AGENT_TOKEN é cunhado (decisão M4, opção A):
//   - o token novo é gerado ANTES do batch — CSPRNG e hash são puros, sem
//     efeitos: se o batch não correr, não fica token órfão nenhum;
//   - o batch é tudo-ou-nada: job `running` com lease e host, token anterior
//     da loja revogado, token novo gravado (só o hash) e audit da atribuição
//     são uma única unidade coerente — nunca um revogado sozinho, nunca um
//     job running sem token, nunca um token novo sem job, nunca um commit sem
//     audit;
//   - a identidade da entrega é um `claim_nonce` (UUID CSPRNG) gerado por
//     tentativa e gravado SÓ pelo statement que ganha a transição
//     `pending -> running`. As escritas de token e o audit exigem igualdade
//     exata desse nonce — `host_id` não chega: dois claims concorrentes do
//     MESMO host deixam o job running com o mesmo host_id, e sem o nonce o
//     perdedor revogaria o token do vencedor e gravaria um token nunca
//     entregue (`started_at` isolado também não chega: dois claims podem
//     ocorrer no mesmo milissegundo). Quem perde a corrida grava zero linhas
//     em TODAS as statements. Sem read-then-write, sem TOCTOU;
//   - o plaintext sai UMA vez, na resposta HTTPS ao vencedor — nunca em D1,
//     audit, log, erro ou dashboard.
//
// Um candidato cujo payload não seja utilizável (JSON partido, versão
// desconhecida, campos estruturais em falta) é marcado `failed` com um erro
// seguro e o claim continua ao candidato seguinte: um job venenoso nunca
// bloqueia o pool (HIGH-2).
export async function reclamarJob(db, { hostId, pool, agora = new Date() }) {
  await varrerJobsExpirados(db, agora);
  const iso = agora.toISOString();
  const leaseExpira = new Date(agora.getTime() + LEASE_JOB_MINUTOS * 60 * 1000).toISOString();

  // Cada iteração entrega um job, mata um venenoso ou perde uma corrida. O
  // limite é só uma rede: derrotas seguidas significam trabalho a ser
  // entregue a outros hosts, e «nada para já» (204) é a resposta correcta.
  for (let tentativa = 0; tentativa < 10; tentativa++) {
    const candidato = await db.prepare(
      `SELECT id, store_id, payload FROM provisioning_jobs
       WHERE tipo = '${TIPO_PROVISIONAR}' AND estado = 'pending' AND pool = ?
         AND expires_at > ? AND (available_at IS NULL OR available_at <= ?)
       ORDER BY created_at, rowid LIMIT 1`,
    ).bind(pool, iso, iso).first();
    if (!candidato) return null;

    const analise = analisarPayload(candidato.payload);
    if (!analise.ok) {
      // Job venenoso: falha terminal com erro seguro, fora do caminho dos
      // saudáveis. A guarda `estado = 'pending'` faz o marcador ser único
      // mesmo com dois hosts a vê-lo ao mesmo tempo — e nunca é um 500
      // repetido: na próxima iteração o candidato seguinte é outro. O audit
      // da falha vai no MESMO batch, com guarda no `finished_at` que esta
      // tentativa escreve: quem perde a corrida do marcador não duplica o
      // registo — e uma falha do audit faz rollback do marcador em vez de um
      // 500 com o job já falhado.
      await db.batch([
        db.prepare(
          `UPDATE provisioning_jobs
           SET estado = 'failed', finished_at = ?, last_error = ?
           WHERE id = ? AND tipo = '${TIPO_PROVISIONAR}' AND estado = 'pending'`,
        ).bind(iso, analise.motivo, candidato.id),
        registoStatement(db, {
          storeId: candidato.store_id,
          ator: `host:${hostId}`,
          acao: 'provisionamento.job_falhado',
          alvo: candidato.id,
          depois: { motivo: analise.motivo },
          agora,
          guarda: `EXISTS (SELECT 1 FROM provisioning_jobs
            WHERE id = ? AND estado = 'failed' AND finished_at = ?)`,
          guardaArgs: [candidato.id, iso],
        }),
      ]);
      continue;
    }

    const agentToken = gerarTokenOpaco();
    const tokenHash = await hashDeToken(agentToken);
    // A identidade desta entrega: um nonce novo por tentativa. Só o statement
    // que ganha a transição `pending -> running` o grava; as escritas de token
    // e o audit da atribuição exigem igualdade exata dele. Dois claims do MESMO
    // host — ou no mesmo milissegundo — têm nonces diferentes: o perdedor
    // grava zero linhas nas quatro statements, nem revoga nem cria token nem
    // audita.
    const nonce = crypto.randomUUID();
    const entregueA = `EXISTS (SELECT 1 FROM provisioning_jobs
      WHERE id = ? AND estado = 'running' AND host_id = ? AND claim_nonce = ?)`;
    const [jobAtualizado, , tokenGravado] = await db.batch([
      // A porta atómica: se outro host reclamou entretanto, changes = 0 e o
      // ciclo tenta o candidato seguinte. Uma tentativa nova recomeça do
      // passo 1 (§7.2): o progresso e o erro da tentativa morta são limpos
      // AQUI, e o payload fica persistido no formato novo — para um /2, é
      // nesta escrita que o envelope obsoleto sai do job.
      db.prepare(
        `UPDATE provisioning_jobs
         SET estado = 'running', host_id = ?, started_at = ?, expires_at = ?,
             attempts = attempts + 1, passo = NULL, last_error = NULL, payload = ?,
             claim_nonce = ?
         WHERE id = ? AND estado = 'pending'`,
      ).bind(hostId, iso, leaseExpira, analise.payload, nonce, candidato.id),
      db.prepare(
        `UPDATE agent_tokens SET revogado_em = ?
         WHERE store_id = ? AND revogado_em IS NULL AND ${entregueA}`,
      ).bind(iso, candidato.store_id, candidato.id, hostId, nonce),
      db.prepare(
        `INSERT INTO agent_tokens (id, store_id, token_hash, criado_em)
         SELECT ?, ?, ?, ? WHERE ${entregueA}`,
      ).bind(crypto.randomUUID(), candidato.store_id, tokenHash, iso, candidato.id, hostId, nonce),
      // O audit da atribuição — nunca o token — fecha o batch, com a MESMA
      // guarda de entrega: ou a entrega toda commita com o registo, ou nada
      // commita. Uma falha de audit faz rollback da entrega (o job fica
      // pending, o token anterior continua ativo) em vez de um 500 depois do
      // commit, que faria o host perder a credencial.
      registoStatement(db, {
        storeId: candidato.store_id,
        ator: `host:${hostId}`,
        acao: 'provisionamento.job_atribuido',
        alvo: candidato.id,
        depois: { pool, lease_expira_em: leaseExpira },
        agora,
        guarda: entregueA,
        guardaArgs: [candidato.id, hostId, nonce],
      }),
    ]);

    if (jobAtualizado.meta.changes === 0) continue; // perdeu a corrida
    if (tokenGravado.meta.changes !== 1) {
      // Incoerente por construção — a guarda viu o job running deste host e
      // deste nonce na mesma transação. Falhar alto: nunca devolver uma
      // entrega sem token gravado correspondente.
      throw new ErroHttp(500, 'A entrega do job não pôde ser concluída.');
    }

    return {
      job: {
        id: candidato.id,
        tipo: TIPO_PROVISIONAR,
        lease_expira_em: leaseExpira,
        payload: {
          versao: VERSAO_PAYLOAD,
          slug: analise.campos.slug,
          nome: analise.campos.nome,
          desired_revision: analise.campos.desired_revision,
          agent_token: agentToken,
        },
      },
    };
  }
  return null;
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
  // A redação vem ANTES do corte: um token a atravessar o limite de 500
  // caracteres também fica redigido. A comparação de idempotência usa o valor
  // já limpo, por isso a reentrega do mesmo erro bruto continua idempotente.
  const erroLimpo = erro == null
    ? null
    : String(erro).replace(SEGREDO_EM_TEXTO, REDIGIDO).slice(0, LIMITE_ERRO);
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
    // O audit do resultado fica DEPOIS do commit de propósito — ao contrário
    // do claim, aqui uma falha de audit não põe credencial nenhuma em risco:
    // o host reenvia o resultado e a reentrega é confirmada na via idempotente.
    // Incluí-lo no batch exigiria um INSERT com subquery para o store_id, sem
    // ganho de segurança (decisão registada no CONTRATO-API).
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
