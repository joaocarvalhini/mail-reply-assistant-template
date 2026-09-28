// Transporte de comandos de loja — `GET /v1/comandos` e
// `POST /v1/comandos/<id>/resultado` (BETA-ARCHITECTURE.md §5, decisão
// «M2-E command delivery semantics», 2026-09-28, João Carvalho;
// CONTRATO-API.md §«Comandos de loja»).
//
// Este módulo é o CANAL, não a semântica de nenhum comando: não conhece
// `pausar`, `retomar` nem outro tipo (M2-F). Duas identidades que nunca se
// confundem:
//
//   command_id  (commands.id)  — o efeito lógico, para sempre. A idempotência
//     do EFEITO é do host (ledger local por command_id, M2-E Pass 2): um
//     efeito já provado nunca volta a correr só porque apareceu um nonce novo.
//   claim_nonce                — a TENTATIVA de entrega. UUID, o mesmo formato
//     do provisioning (crypto.randomUUID()). Só a tentativa viva fecha o
//     comando; um nonce morto é 409 e não altera nada.
//
// Regras do canal:
//
//   - a loja é SEMPRE a do AGENT_TOKEN: a fila, a entrega e a guarda do
//     resultado filtram por `store_id` do token. Um id de outra loja é 404,
//     indistinguível de inexistente;
//   - FIFO, um comando em voo por loja: a cabeça é o comando mais antigo em
//     `pending`/`running`. Uma cabeça em recuo bloqueia os seguintes — um
//     comando mais novo nunca ultrapassa um mais antigo;
//   - o nonce nasce SÓ na transição pending -> running. Durante a lease, o
//     GET reentrega a MESMA tentativa (mesmo nonce, mesma lease_expira_em) e
//     não a prolonga: uma resposta de GET perdida não cria tentativas órfãs;
//   - lease perdida → o sweep devolve o comando a `pending` com recuo (5, 15
//     min), ou fecha-o `failed` (3 tentativas esgotadas) ou `expired` (TTL);
//     só aí um GET seguinte pode criar uma tentativa nova, com nonce novo;
//   - o transporte NÃO promete exactly-once para efeitos arbitrários: há uma
//     janela inevitável entre «o efeito aconteceu» e «a prova foi persistida
//     no host». Por isso só podem ser transportados comandos cujo executor
//     seja REPLAY-SAFE — convergente por natureza («garantir PAUSADO=true»)
//     ou protegido por uma guarda de idempotência própria.
//
// Atomicidade: cada transição é uma statement condicional (a guarda É a
// escrita, sem read-then-write), e as transições terminais levam o audit no
// MESMO db.batch, com guarda da transição + NOT EXISTS contra duplicados.

import { ErroHttp } from './http.js';
import { registoStatement } from './audit.js';
import { redigir, redigirFormaDeCredencial } from './segredos.js';

export const LEASE_COMANDO_MINUTOS = 15;
export const MAX_TENTATIVAS_COMANDO = 3;
// Recuo depois da 1.ª e da 2.ª lease perdida. Não há recuo depois da 3.ª: a
// tentativa esgotada fecha o comando `failed`.
export const RECUO_COMANDO_MINUTOS = Object.freeze([5, 15]);
export const LIMITE_RESULTADO = 4096;   // bytes do `resultado` serializado
export const LIMITE_ERRO = 500;         // caracteres, depois da redação

export const ERRO_ESGOTADO = 'tentativas esgotadas sem resultado';
const ERRO_LEASE = 'lease expirou sem resultado';
const ERRO_TTL = 'TTL do comando esgotado';

// crypto.randomUUID(): UUID v4, minúsculas. Um nonce tem uma representação e
// uma só — não se normaliza caixa nem espaços.
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;

const CHAVES_RESULTADO = new Set(['claim_nonce', 'estado', 'resultado', 'erro']);

const RECUO_CASE = `CASE attempts ${RECUO_COMANDO_MINUTOS
  .map((minutos, i) => `WHEN ${i + 1} THEN '+${minutos} minutes'`)
  .join(' ')} ELSE '+${RECUO_COMANDO_MINUTOS[RECUO_COMANDO_MINUTOS.length - 1]} minutes' END`;

// A cabeça da fila de uma loja: o comando não terminal mais antigo.
const NAO_TERMINAL = `state IN ('pending', 'running')`;

// Sweep oportunista, à entrada de cada operação do canal (não há cron no
// Worker). Global, como o do provisioning: é manutenção, não leitura — nada
// de outra loja sai daqui. Ordem das statements = ordem da decisão para uma
// lease expirada: esgotado → failed; TTL atingido → expired; senão → pending
// com recuo. Depois, um pending com TTL atingido → expired.
//
// O recuo conta a partir do FIM DA LEASE perdida, não do instante em que o
// sweep correu: o sweep é oportunista (corre quando alguém chama o canal), e
// o recuo não pode depender de quando o host voltou a perguntar.
export async function varrerComandos(db, agora = new Date()) {
  const iso = agora.toISOString();
  const leasePerdida = `state = 'running' AND lease_expires_at <= ?`;
  await db.batch([
    db.prepare(
      `UPDATE commands
       SET state = 'failed', finished_at = ?, last_error = ?,
           claim_nonce = NULL, lease_expires_at = NULL
       WHERE ${leasePerdida} AND attempts >= ?`,
    ).bind(iso, ERRO_ESGOTADO, iso, MAX_TENTATIVAS_COMANDO),
    db.prepare(
      `UPDATE commands
       SET state = 'expired', finished_at = ?, last_error = ?,
           claim_nonce = NULL, lease_expires_at = NULL
       WHERE ${leasePerdida} AND expires_at <= ?`,
    ).bind(iso, ERRO_TTL, iso, iso),
    db.prepare(
      `UPDATE commands
       SET state = 'pending', started_at = NULL, last_error = ?,
           claim_nonce = NULL, lease_expires_at = NULL,
           available_at = strftime('%Y-%m-%dT%H:%M:%fZ', lease_expires_at, ${RECUO_CASE})
       WHERE ${leasePerdida}`,
    ).bind(ERRO_LEASE, iso),
    db.prepare(
      `UPDATE commands SET state = 'expired', finished_at = ?, last_error = ?
       WHERE state = 'pending' AND expires_at <= ?`,
    ).bind(iso, ERRO_TTL, iso),
    // Audits das transições terminais do PRÓPRIO sistema, na mesma unidade.
    // Guarda do esgotamento: o que ESTE batch acabou de gravar (finished_at,
    // erro e nonce limpo — um `failed` do host guarda o nonce). O NOT EXISTS
    // fecha a porta a retries e a sweeps concorrentes; o id determinístico
    // faria uma colisão falhar alto, nunca duplicar.
    db.prepare(
      `INSERT INTO audit_log (id, store_id, ator, acao, alvo, antes, depois, em)
       SELECT c.id || ':esgotado', c.store_id, 'sweep', 'comando.falhado', c.id, NULL, ?, ?
       FROM commands AS c
       WHERE c.state = 'failed' AND c.finished_at = ? AND c.last_error = ?
         AND c.claim_nonce IS NULL
         AND NOT EXISTS (SELECT 1 FROM audit_log AS a
                         WHERE a.acao = 'comando.falhado' AND a.alvo = c.id)`,
    ).bind(
      JSON.stringify({ motivo: ERRO_ESGOTADO, tentativas: MAX_TENTATIVAS_COMANDO }),
      iso, iso, ERRO_ESGOTADO,
    ),
    db.prepare(
      `INSERT INTO audit_log (id, store_id, ator, acao, alvo, antes, depois, em)
       SELECT c.id || ':expirado', c.store_id, 'sweep', 'comando.expirado', c.id, NULL, ?, ?
       FROM commands AS c
       WHERE c.state = 'expired' AND c.expires_at <= ?
         AND NOT EXISTS (SELECT 1 FROM audit_log AS a
                         WHERE a.acao = 'comando.expirado' AND a.alvo = c.id)`,
    ).bind(JSON.stringify({ motivo: ERRO_TTL }), iso, iso),
  ]);
}

function cabecaDaFila(db, storeId) {
  return db.prepare(
    `SELECT id, type, payload, state, attempts, claim_nonce, lease_expires_at,
            available_at, expires_at
     FROM commands WHERE store_id = ? AND ${NAO_TERMINAL}
     ORDER BY created_at, rowid LIMIT 1`,
  ).bind(storeId).first();
}

function tentativaEntregue(linha) {
  let payload;
  try {
    payload = JSON.parse(linha.payload);
  } catch {
    // O payload é escrito pelo control plane; corrompido é falha nossa. Sai
    // como 500 genérico — a lease expira e o comando esgota as tentativas.
    throw new Error('payload de comando corrompido');
  }
  return {
    id: linha.id,
    tipo: linha.type,
    payload,
    claim_nonce: linha.claim_nonce,
    lease_expira_em: linha.lease_expires_at,
    tentativa: linha.attempts,
  };
}

// GET /v1/comandos — devolve a tentativa em voo da loja, reclamando a cabeça
// da fila se estiver disponível. `null` = nada a entregar (204).
export async function entregarComando(db, { storeId, agora = new Date() }) {
  await varrerComandos(db, agora);
  const iso = agora.toISOString();

  const cabeca = await cabecaDaFila(db, storeId);
  if (!cabeca) return null;

  if (cabeca.state === 'pending') {
    const disponivel = (cabeca.available_at == null || cabeca.available_at <= iso)
      && cabeca.expires_at > iso;
    if (!disponivel) return null; // cabeça em recuo: bloqueia a fila inteira

    // A transição pending -> running é UMA statement condicional: continua
    // pending, continua disponível, continua a ser a cabeça e não há outro
    // comando da loja em voo. Dois GET concorrentes geram cada um o seu UUID,
    // mas só um grava — o outro relê e recebe a tentativa do vencedor. O
    // last_error da tentativa morta sai: a tentativa nova recomeça limpa.
    const lease = new Date(agora.getTime() + LEASE_COMANDO_MINUTOS * 60_000).toISOString();
    await db.prepare(
      `UPDATE commands
       SET state = 'running', claim_nonce = ?, attempts = attempts + 1,
           started_at = ?, lease_expires_at = ?, available_at = NULL, last_error = NULL
       WHERE id = ? AND store_id = ? AND state = 'pending'
         AND (available_at IS NULL OR available_at <= ?) AND expires_at > ?
         AND NOT EXISTS (
           SELECT 1 FROM commands AS outro
           WHERE outro.store_id = commands.store_id AND outro.id <> commands.id
             AND (outro.state = 'running'
               OR (outro.state = 'pending'
                 AND (outro.created_at < commands.created_at
                   OR (outro.created_at = commands.created_at AND outro.rowid < commands.rowid)))))`,
    ).bind(crypto.randomUUID(), iso, lease, cabeca.id, storeId, iso, iso).run();
  }

  // Relê: o vencedor da corrida (este pedido ou outro) deixou a cabeça
  // running; a lease viva é reentregue tal e qual.
  const emVoo = await cabecaDaFila(db, storeId);
  if (!emVoo || emVoo.state !== 'running' || !(emVoo.lease_expires_at > iso)) return null;
  return tentativaEntregue(emVoo);
}

// Serialização canónica (chaves ordenadas): a comparação de idempotência não
// pode depender da ordem das chaves que o host enviou.
function canonico(valor) {
  if (Array.isArray(valor)) return `[${valor.map(canonico).join(',')}]`;
  if (valor && typeof valor === 'object') {
    return `{${Object.keys(valor).sort()
      .map((k) => `${JSON.stringify(k)}:${canonico(valor[k])}`).join(',')}}`;
  }
  return JSON.stringify(valor);
}

// A política de redação para o `resultado`: chaves com nome de segredo
// (segredos.redigir) e qualquer texto com a FORMA de uma credencial.
function redigirResultado(valor) {
  if (Array.isArray(valor)) return valor.map(redigirResultado);
  if (valor && typeof valor === 'object') {
    return Object.fromEntries(Object.entries(valor).map(([k, v]) => [k, redigirResultado(v)]));
  }
  return typeof valor === 'string' ? redigirFormaDeCredencial(valor) : valor;
}

const eObjeto = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

// Validação do corpo do resultado. Fechado: o que não está no contrato é 400.
export function validarResultado(corpo) {
  if (!eObjeto(corpo)) throw new ErroHttp(400, 'Resultado inválido.');
  for (const chave of Object.keys(corpo)) {
    if (!CHAVES_RESULTADO.has(chave)) throw new ErroHttp(400, 'Resultado: campo fora do contrato.');
  }
  const { claim_nonce: claimNonce, estado, resultado, erro } = corpo;
  if (typeof claimNonce !== 'string' || !UUID.test(claimNonce)) {
    throw new ErroHttp(400, 'claim_nonce em falta ou fora da forma — a tentativa identifica-se pelo nonce entregue.');
  }
  if (estado !== 'succeeded' && estado !== 'failed') throw new ErroHttp(400, 'Resultado inválido.');

  let resultadoCanonico = null;
  if (resultado !== undefined) {
    if (!eObjeto(resultado)) throw new ErroHttp(400, 'O resultado tem de ser um objeto.');
    if (new TextEncoder().encode(JSON.stringify(resultado)).byteLength > LIMITE_RESULTADO) {
      throw new ErroHttp(400, 'Resultado demasiado grande.');
    }
    resultadoCanonico = canonico(redigir(redigirResultado(resultado)));
  }

  let erroLimpo = null;
  if (erro !== undefined) {
    if (estado !== 'failed') throw new ErroHttp(400, 'erro só é aceite num resultado failed.');
    if (typeof erro !== 'string') throw new ErroHttp(400, 'erro tem de ser texto.');
    // Redação ANTES do corte: um token a atravessar o limite também é redigido.
    erroLimpo = redigirFormaDeCredencial(erro).slice(0, LIMITE_ERRO);
  }
  return { claimNonce, estado, resultado: resultadoCanonico, erro: erroLimpo };
}

// POST /v1/comandos/<id>/resultado — só a tentativa viva (id + loja do token
// + running + claim_nonce) fecha o comando. A reentrega do MESMO resultado da
// MESMA tentativa confirma sem escrever nada; tudo o resto é 409.
export async function registarResultadoComando(db, {
  storeId, commandId, corpo, agora = new Date(),
}) {
  const { claimNonce, estado, resultado, erro } = validarResultado(corpo);
  // O sweep corre ANTES da guarda: uma lease expirada já foi invalidada
  // quando o UPDATE a procura, por isso nunca fecha um comando.
  await varrerComandos(db, agora);
  const iso = agora.toISOString();

  // Lido para 404 e para o CONTEÚDO do audit (tentativa); a autorização é a
  // guarda do UPDATE. Outra loja e inexistente são o mesmo 404.
  const comando = await db.prepare(
    'SELECT attempts FROM commands WHERE id = ? AND store_id = ?',
  ).bind(commandId, storeId).first();
  if (!comando) throw new ErroHttp(404, 'Comando não encontrado.');

  const [fechado] = await db.batch([
    db.prepare(
      `UPDATE commands SET state = ?, result = ?, last_error = ?, finished_at = ?
       WHERE id = ? AND store_id = ? AND state = 'running' AND claim_nonce = ?`,
    ).bind(estado, resultado, erro, iso, commandId, storeId, claimNonce),
    // Audit na MESMA unidade: guarda da transição que esta escrita grava +
    // NOT EXISTS. Nunca leva nonce, token, resultado nem erro.
    registoStatement(db, {
      storeId,
      ator: 'agente',
      acao: 'comando.resultado',
      alvo: commandId,
      depois: { estado, tentativa: comando.attempts },
      agora,
      guarda: `EXISTS (SELECT 1 FROM commands
        WHERE id = ? AND store_id = ? AND state = ? AND claim_nonce = ? AND finished_at = ?)
        AND NOT EXISTS (SELECT 1 FROM audit_log WHERE acao = 'comando.resultado' AND alvo = ?)`,
      guardaArgs: [commandId, storeId, estado, claimNonce, iso, commandId],
    }),
  ]);
  if (fechado.meta.changes === 1) return { ok: true, estado };

  const atual = await db.prepare(
    `SELECT state, claim_nonce, result, last_error FROM commands WHERE id = ? AND store_id = ?`,
  ).bind(commandId, storeId).first();
  // Idempotência POR TENTATIVA: só um terminal fechado pelo MESMO nonce, com
  // o MESMO resultado (já redigido e canónico), é retry da mesma entrega.
  if ((atual.state === 'succeeded' || atual.state === 'failed') && atual.claim_nonce === claimNonce) {
    if (atual.state === estado && (atual.result ?? null) === resultado
        && (atual.last_error ?? null) === erro) {
      return { ok: true, idempotente: true, estado: atual.state };
    }
    throw new ErroHttp(409, 'O comando já tem um resultado final diferente.');
  }
  throw new ErroHttp(409, 'O comando já não está em execução nesta tentativa.');
}
