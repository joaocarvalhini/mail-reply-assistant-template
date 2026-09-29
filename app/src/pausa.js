// Pausar/retomar pelo dashboard (M2-F) — a emissão dos dois comandos e a
// leitura do seu estado (BETA-ARCHITECTURE.md §3.3, §5, §11.5 «FIRST
// VERTICAL SLICE»; CONTRATO-API.md §«Pausar e retomar»).
//
// Este módulo cria comandos; não os entrega. A entrega, a lease, o retry e o
// fecho são do canal (src/comandos.js, M2-E), sem segunda fila nem segunda
// máquina de estados: pending → running → succeeded | failed | expired.
//
// Regras que não se contornam aqui:
//
//   - a loja é SEMPRE a da rota, já resolvida por membership (worker.js):
//     nenhum id do browser escolhe a loja do comando;
//   - o id do comando nunca vem do browser. O browser manda uma `chave` de
//     idempotência (UUID v4, gerada por intenção) e o id é DERIVADO dela e da
//     loja — o mesmo pedido repetido dá o mesmo comando, e uma chave nunca
//     alcança um comando de outra loja;
//   - o dashboard exprime intenção; o estado «pausada» mostrado é SÓ o que o
//     host reporta (store_runtime_state.pausada, src/estado.js). Nada aqui
//     escreve na projeção nem decide pela projeção: um `pausar` sobre uma loja
//     que o dashboard já vê pausada é aceite — no host é um no-op convergente;
//   - o que sai de um comando para o browser é o estado do transporte e o
//     erro curto já redigido. Nunca payload, resultado, claim_nonce ou lease.

import { ErroHttp } from './http.js';
import { registoStatement } from './audit.js';
import { statementEnfileirar, varrerComandos } from './comandos.js';

// Os únicos tipos que o dashboard emite. O vocabulário do §3.3 é maior; os
// outros tipos não têm executor nem superfície ainda.
export const TIPOS_DO_DASHBOARD = new Set(['pausar', 'retomar']);

// TTL de um pedido de pausa/retoma: um host em baixo durante mais do que
// isto não aplica, quando voltar, uma intenção de ontem — o comando fica
// `expired` e visível, e o lojista pede outra vez. Cobre com folga as três
// tentativas com recuo do canal (15 + 5 + 15 + 15 + 15 min).
export const TTL_COMANDO_HORAS = 24;

// Quantos comandos recentes a visão geral mostra.
const LIMITE_LISTA = 10;

const CHAVE = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const CHAVES_CORPO = new Set(['tipo', 'chave']);

const eObjeto = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

export function validarPedido(corpo) {
  if (!eObjeto(corpo)) throw new ErroHttp(400, 'Pedido inválido.');
  for (const chave of Object.keys(corpo)) {
    if (!CHAVES_CORPO.has(chave)) throw new ErroHttp(400, 'Pedido: campo fora do contrato.');
  }
  if (!TIPOS_DO_DASHBOARD.has(corpo.tipo)) throw new ErroHttp(400, 'Pedido desconhecido.');
  if (typeof corpo.chave !== 'string' || !CHAVE.test(corpo.chave)) {
    throw new ErroHttp(400, 'Chave do pedido em falta ou fora da forma.');
  }
  return { tipo: corpo.tipo, chave: corpo.chave };
}

// O id do comando: sha256(loja, chave). Determinístico (o replay dá o mesmo
// id) e com a loja lá dentro (a mesma chave noutra loja dá outro id). Dentro
// do alfabeto que o host aceita num path (sincronizar.COMMAND_ID).
export async function idDoComando(storeId, chave) {
  const bytes = new Uint8Array(await crypto.subtle.digest(
    'SHA-256', new TextEncoder().encode(`${storeId}\n${chave}`),
  ));
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
  return `cmd-${hex.slice(0, 32)}`;
}

function paraBrowser(linha) {
  return {
    id: linha.id,
    tipo: linha.type,
    estado: linha.state,
    tentativas: linha.attempts,
    erro: linha.last_error ?? null,
    criado_em: linha.created_at,
    iniciado_em: linha.started_at ?? null,
    terminado_em: linha.finished_at ?? null,
    expira_em: linha.expires_at,
  };
}

const COLUNAS = `id, type, state, attempts, last_error, created_at, started_at,
                 finished_at, expires_at`;

function lerComando(db, storeId, id) {
  return db.prepare(`SELECT ${COLUNAS} FROM commands WHERE id = ? AND store_id = ?`)
    .bind(id, storeId).first();
}

// POST /api/lojas/<store>/comandos. Devolve `{ comando, replay }`.
export async function emitirComando(db, { storeId, ator, corpo, agora = new Date() }) {
  const { tipo, chave } = validarPedido(corpo);
  const id = await idDoComando(storeId, chave);

  const existente = await lerComando(db, storeId, id);
  if (existente) return replayOuConflito(existente, tipo);

  const expiraEm = new Date(agora.getTime() + TTL_COMANDO_HORAS * 3_600_000);
  try {
    // Comando e audit da emissão na MESMA unidade tudo-ou-nada.
    await db.batch([
      statementEnfileirar(db, { id, storeId, tipo, payload: {}, expiraEm, agora }),
      registoStatement(db, {
        storeId, ator, acao: 'comando.emitido', alvo: id, depois: { tipo }, agora,
      }),
    ]);
  } catch (falha) {
    // Dois pedidos concorrentes com a mesma chave: o segundo INSERT colide
    // na PRIMARY KEY e o batch inteiro (audit incluído) é desfeito. É um
    // replay — responde-se com o comando que ganhou.
    const vencedor = await lerComando(db, storeId, id);
    if (vencedor) return replayOuConflito(vencedor, tipo);
    throw falha;
  }
  return { comando: paraBrowser(await lerComando(db, storeId, id)), replay: false };
}

function replayOuConflito(linha, tipo) {
  if (linha.type !== tipo) {
    throw new ErroHttp(409, 'Esta chave já foi usada para outro pedido.');
  }
  return { comando: paraBrowser(linha), replay: true };
}

// GET /api/lojas/<store>/comandos — os comandos recentes da loja, do mais
// novo para o mais antigo. O sweep do canal corre antes (é manutenção
// global, não leitura): um comando cujo TTL passou com o host em baixo
// aparece `expired`, não `pending` para sempre.
export async function comandosRecentes(db, { storeId, agora = new Date() }) {
  await varrerComandos(db, agora);
  const { results } = await db.prepare(
    `SELECT ${COLUNAS} FROM commands WHERE store_id = ?
     ORDER BY queue_seq IS NULL, queue_seq DESC, created_at DESC LIMIT ?`,
  ).bind(storeId, LIMITE_LISTA).all();
  return results.map(paraBrowser);
}
