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
// identificada por um `claim_nonce` único (migration 0003), que é O
// IDENTIFICADOR OFICIAL DA TENTATIVA: as escritas de token e o audit da
// atribuição só correm se as autorizar a MESMA entrega que ganhou o job —
// dois claims concorrentes do mesmo host não se invalidam (ver reclamarJob) —
// e o passo e o resultado exigem o nonce da tentativa, por isso uma mensagem
// atrasada da tentativa anterior (mesmo do MESMO host) nunca atua sobre a
// tentativa nova (ver registarPasso/registarResultado).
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
import { registoStatement } from './audit.js';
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
// redige pela FORMA: QUALQUER sequência de 43+ caracteres do alfabeto
// base64url é tratada como credencial e substituída antes de persistir. Sem
// fronteiras de palavra: um token colado a outro texto (`Bearer<token>`,
// `x<token>`, `<token>x`, dois tokens colados) é um segredo na mesma, e a
// versão com fronteiras deixava esses casos passar (falso negativo provado
// em review). É o mínimo seguro para a propriedade «plaintext nunca em
// D1/dashboard» mesmo quando o host inclui o seu próprio token numa mensagem
// de erro — acidente ou não. Falsos positivos conservadores (uma string
// legítima comprida redigida, ou o texto colado ao token ir atrás) são
// aceitáveis num campo de erro; falso negativo não é.
const SEGREDO_EM_TEXTO = /[A-Za-z0-9_-]{43,}/g;

// O recuo de cada tentativa, em formato de modificador SQLite — construído a
// partir da constante, para não haver valores espalhados.
const RECUO_CASE = `CASE attempts ${RECUO_TENTATIVA_MINUTOS
  .map((minutos, i) => `WHEN ${i + 1} THEN '+${minutos} minutes'`)
  .join(' ')} ELSE '+${RECUO_TENTATIVA_MINUTOS[RECUO_TENTATIVA_MINUTOS.length - 1]} minutes' END`;

// Sweep oportunista — corre à entrada de cada operação de provisioning (não
// há cron no Worker; cada endpoint é o ponto de manutenção):
//   running com lease estourada e tentativas esgotadas → failed, terminal e
//     visível (§5: «depois fica failed e visível»). O claim_nonce é limpo:
//     a tentativa morreu SEM resultado aceite, por isso o nonce deixa de
//     identificar tentativa válida nenhuma — um resultado tardio dessa
//     tentativa é conflito, nunca fecho idempotente;
//   running com lease estourada → pending outra vez, sem dono, com o recuo da
//     tentativa seguinte em available_at. A tentativa já contou no claim. O
//     expires_at volta a ser TTL de job, para o job continuar reclamável; o
//     passo e o claim_nonce da tentativa morta são limpos AQUI — durante o
//     recuo (5/15 min) o dashboard não pode mostrar o progresso de quem já
//     perdeu a lease, só o last_error a explicar o recomeço (LOW-1), e o
//     nonce morto não pode autorizar escritas contra a tentativa seguinte;
//   pending com TTL esgotado → expired, e nunca mais é entregue.
//
// As transições TERMINAIS (failed por esgotamento, expired por TTL) levam o
// respetivo audit NO MESMO batch — a regra «emissão e resultado entram no
// audit_log» (§5) vale para as transições que o PRÓPRIO sistema produz, não
// só para as que o host envia. O audit é um INSERT ... SELECT condicionado ao
// estado que a transição acabou de gravar (finished_at/last_error/nonce do
// esgotamento; expired com TTL vencido) MAIS um NOT EXISTS por (acao, alvo):
//   - nunca um terminal sem audit — uma falha de telemetria faz rollback do
//     batch inteiro, a transição incluída;
//   - nunca dois audits da mesma transição — retry do sweep ou duas
//     instâncias a varrer ao mesmo tempo: quem perde a corrida grava zero
//     linhas (o NOT EXISTS vê o audit do vencedor);
//   - o id do audit é determinístico (`<job>:esgotado` / `<job>:expirado`) —
//     uma colisão de PK seria falha alta com rollback, nunca duplicado.
// A taxonomia é a existente: `provisionamento.job_falhado` (o mesmo evento do
// job venenoso — um job só falha uma vez) e `provisionamento.job_expirado`.
//
// Onde o nonce NÃO é limpo: no fecho terminal pelo resultado da própria
// tentativa (registarResultado) — aí o claim_nonce fica gravado no job
// terminal, porque é ele que identifica a tentativa cuja reentrega do MESMO
// resultado é idempotente (§«idempotência por tentativa»).
export async function varrerJobsExpirados(db, agora = new Date()) {
  const iso = agora.toISOString();
  const depoisEsgotado = JSON.stringify({
    motivo: 'tentativas esgotadas sem resultado',
    attempts: MAX_TENTATIVAS_JOB,
  });
  const depoisExpirado = JSON.stringify({ motivo: 'TTL do job esgotado sem claim' });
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
    // Audit do esgotamento, na MESMA unidade: só os jobs que ESTE batch acabou
    // de fechar (finished_at do sweep, erro do esgotamento, nonce limpo) e
    // ainda sem audit — o NOT EXISTS fecha a porta ao retry e ao loser.
    db.prepare(
      `INSERT INTO audit_log (id, store_id, ator, acao, alvo, antes, depois, em)
       SELECT j.id || ':esgotado', j.store_id, 'sweep', 'provisionamento.job_falhado',
              j.id, NULL, ?, ?
       FROM provisioning_jobs AS j
       WHERE j.tipo = '${TIPO_PROVISIONAR}' AND j.estado = 'failed'
         AND j.finished_at = ? AND j.last_error = 'tentativas esgotadas sem resultado'
         AND j.claim_nonce IS NULL
         AND NOT EXISTS (SELECT 1 FROM audit_log AS a
                         WHERE a.acao = 'provisionamento.job_falhado' AND a.alvo = j.id)`,
    ).bind(depoisEsgotado, iso, iso),
    // Audit do expired, na MESMA unidade: o NOT EXISTS é o que torna o sweep
    // idempotente — jobs expired há muito voltam a casaar em varriduras
    // posteriores e nunca são re-auditados.
    db.prepare(
      `INSERT INTO audit_log (id, store_id, ator, acao, alvo, antes, depois, em)
       SELECT j.id || ':expirado', j.store_id, 'sweep', 'provisionamento.job_expirado',
              j.id, NULL, ?, ?
       FROM provisioning_jobs AS j
       WHERE j.tipo = '${TIPO_PROVISIONAR}' AND j.estado = 'expired'
         AND j.expires_at <= ?
         AND NOT EXISTS (SELECT 1 FROM audit_log AS a
                         WHERE a.acao = 'provisionamento.job_expirado' AND a.alvo = j.id)`,
    ).bind(depoisExpirado, iso, iso),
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
      // da falha vai no MESMO batch e é no máximo UM por job: a guarda exige
      // a transição que esta tentativa escreveu (`failed` com o `finished_at`
      // dela) E a inexistência de um `job_falhado` para este alvo — dois
      // hosts no mesmo milissegundo veem ambos o timestamp, mas só o primeiro
      // batch a commitar grava o audit (o `NOT EXISTS` fecha a porta ao
      // segundo). Quem perde a corrida do marcador não duplica o registo — e
      // uma falha do audit faz rollback do marcador em vez de um 500 com o
      // job já falhado.
      // Quem perdeu a corrida do marcador vê `changes = 0` na sua statement
      // — sabe que não foi ele a falhar o job, e o audit do vencedor já está
      // garantido pelo NOT EXISTS. Não há nada mais a fazer com este job.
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
            WHERE id = ? AND estado = 'failed' AND finished_at = ?)
            AND NOT EXISTS (SELECT 1 FROM audit_log
              WHERE acao = 'provisionamento.job_falhado' AND alvo = ?)`,
          guardaArgs: [candidato.id, iso, candidato.id],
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
        // A identidade DESTA tentativa. Não é credencial — a autenticação
        // continua a ser só o HOST_TOKEN — mas passo e resultado só são
        // aceites com ele: é o que impede uma mensagem atrasada de uma
        // tentativa anterior (mesmo deste host) de atuar sobre esta.
        claim_nonce: nonce,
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
// é o UPDATE (id + host_id + estado='running' + claim_nonce); esta leitura é
// SÓ para traduzir o insucesso na semântica 404/409 do contrato — nunca foi
// porta de concorrência. Um job só é visível ao host que o detém: id de job
// de outro host, ou de um job sem dono, é 404 — indistinguível de
// inexistente. Dono certo com nonce que já não é o da tentativa ativa é 409:
// a mensagem veio de uma tentativa morta e nunca pode atuar sobre a nova.
async function falhaDeEscrita(db, jobId, hostId, claimNonce) {
  const job = await db.prepare(
    `SELECT host_id, estado, claim_nonce FROM provisioning_jobs
     WHERE id = ? AND tipo = '${TIPO_PROVISIONAR}'`,
  ).bind(jobId).first();
  if (!job || job.host_id !== hostId) throw new ErroHttp(404, 'Job não encontrado.');
  if (job.estado === 'running' && job.claim_nonce !== claimNonce) {
    throw new ErroHttp(409, 'A tentativa deste claim_nonce já não está ativa.');
  }
  throw new ErroHttp(409, 'O job já não está em execução.');
}

export async function registarPasso(db, { jobId, hostId, passo, claimNonce, agora = new Date() }) {
  if (!PASSO_VALIDO.test(passo ?? '')) throw new ErroHttp(400, 'Passo inválido.');
  await varrerJobsExpirados(db, agora);
  // A própria escrita é a guarda ATÓMICA de ownership, estado E tentativa —
  // id + host_id + running + claim_nonce na mesma statement, sem
  // read-then-write: se a lease expirou e o job foi reclamado outra vez,
  // mesmo pelo MESMO host (nonce novo), este UPDATE grava zero linhas e uma
  // mensagem atrasada da tentativa anterior nunca altera o progresso da
  // tentativa ativa. Retries HTTP da MESMA tentativa trazem o mesmo nonce e
  // passam normalmente.
  const r = await db.prepare(
    `UPDATE provisioning_jobs SET passo = ?
     WHERE id = ? AND host_id = ? AND estado = 'running' AND claim_nonce = ?`,
  ).bind(passo, jobId, hostId, claimNonce).run();
  if (r.meta.changes === 0) return falhaDeEscrita(db, jobId, hostId, claimNonce);
  return { ok: true, passo };
}

// Resultado final. A identidade da tentativa é (job_id, claim_nonce): só o
// nonce entregue no claim desta tentativa fecha o job — um resultado
// atrasado de uma tentativa anterior (mesmo host, nonce velho) nunca fecha a
// tentativa nova. A reentrega do MESMO resultado DA MESMA TENTATIVA é
// idempotente: confirma-se sem escrever nada — é o par do execution ledger
// do lado do host (§5), que reenvia o resultado até ter a confirmação. Um
// nonce antigo NUNCA é tratado como retry idempotente da tentativa nova.
export async function registarResultado(db, {
  jobId, hostId, estado, erro = null, claimNonce, agora = new Date(),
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
  const iso = agora.toISOString();

  // O store_id é lido ANTES do batch para o CONTEÚDO do audit — não é
  // autorização (a autorização é a guarda do UPDATE lá dentro): a coluna é
  // imutável durante a vida do job, como no claim.
  const paraAudit = await db.prepare(
    'SELECT store_id FROM provisioning_jobs WHERE id = ?',
  ).bind(jobId).first();
  // A transição terminal e o audit da primeira aceitação são UMA unidade
  // tudo-ou-nada (§«Auditáveis»: emissão e resultado entram no audit_log). O
  // audit tem a MESMA guarda da transição — o estado terminal, o host, o
  // nonce e o finished_at que esta escrita grava — mais um NOT EXISTS contra
  // duplicados: se a telemetria falhar, o batch inteiro faz rollback, o job
  // fica running e o host reenvia; se duas entregas idênticas correrem em
  // paralelo, só a primeira grava o audit. Nunca um terminal sem audit da
  // aceitação, nunca dois audits da mesma aceitação. O job terminal fica com
  // o claim_nonce gravado DE PROPÓSITO: é a identidade da tentativa que o
  // fechou, contra a qual a reentrega do mesmo resultado é reconhecida.
  const [fechado] = await db.batch([
    db.prepare(
      `UPDATE provisioning_jobs SET estado = ?, last_error = ?, finished_at = ?
       WHERE id = ? AND host_id = ? AND estado = 'running' AND claim_nonce = ?`,
    ).bind(estado, erroLimpo, iso, jobId, hostId, claimNonce),
    ...(paraAudit
      ? [registoStatement(db, {
        storeId: paraAudit.store_id,
        ator: `host:${hostId}`,
        acao: 'provisionamento.job_resultado',
        alvo: jobId,
        depois: { estado },
        agora,
        guarda: `EXISTS (SELECT 1 FROM provisioning_jobs
          WHERE id = ? AND estado = ? AND host_id = ? AND claim_nonce = ?
            AND finished_at = ?)
          AND NOT EXISTS (SELECT 1 FROM audit_log
            WHERE acao = 'provisionamento.job_resultado' AND alvo = ?)`,
        guardaArgs: [jobId, estado, hostId, claimNonce, iso, jobId],
      })]
      : []),
  ]);
  if (fechado.meta.changes === 1) return { ok: true, estado };

  const job = await db.prepare(
    `SELECT host_id, estado, last_error, claim_nonce FROM provisioning_jobs
     WHERE id = ? AND tipo = '${TIPO_PROVISIONAR}'`,
  ).bind(jobId).first();
  if (!job || job.host_id !== hostId) throw new ErroHttp(404, 'Job não encontrado.');
  // Idempotência POR TENTATIVA: só um terminal fechado pelo MESMO nonce pode
  // ser retry da mesma entrega. Com nonce diferente — tentativa morta, ou
  // tentativa nova depois de um terminal — é conflito, nunca confirmação.
  if ((job.estado === 'succeeded' || job.estado === 'failed')
      && job.claim_nonce === claimNonce) {
    if (job.estado === estado && (job.last_error ?? null) === erroLimpo) {
      return { ok: true, idempotente: true, estado: job.estado };
    }
    throw new ErroHttp(409, 'O job já tem um resultado final diferente.');
  }
  throw new ErroHttp(409, 'O job já não está em execução nesta tentativa.');
}
