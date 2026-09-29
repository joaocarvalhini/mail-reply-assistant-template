// Estado real reportado pelo host — `POST /v1/estado` e a sua projeção
// `store_runtime_state` (BETA-ARCHITECTURE.md §3.2, §3.3, §4; CONTRATO-API.md
// §«Plano de agente»).
//
// O corpo é o documento `situacao/1` que o `situacao.py --json` já produz.
// Não se inventa um segundo formato de estado: o que aqui se valida é esse
// contrato, e só esse — outra versão, ou um corpo que não seja um documento
// situacao/1 bem formado, é recusado (400) sem escrever nada.
//
// Três regras que não se contornam:
//
//   - a loja é a do AGENT_TOKEN. O documento traz `loja` (o nome da pasta da
//     loja no host, que é o slug); serve só para validar contra a loja
//     derivada — divergência é 403 e nada é escrito. Um campo que o
//     situacao/1 não tem (`store_id` incluído) é 400: o que não está no
//     contrato não é ignorado em silêncio;
//   - a projeção guarda o mínimo que o dashboard mostra do runtime (§11.4).
//     `caixa`, `ultimo_erro`, custos e contagens NÃO entram — nem em D1, nem
//     na resposta, nem em audit;
//   - `pausada` (M2-F) é a marca de pausa lida do disco do host. É a ÚNICA
//     fonte de «a loja está pausada» no dashboard: nunca o comando pedido,
//     nunca o resultado dele. Opcional no documento — um host anterior ao
//     M2-F não a manda e a projeção fica `null` (desconhecido), nunca `false`;
//   - replay e ordem: a escrita é um UPSERT condicional sobre `situacao_em`
//     (o `em` do host). O mesmo relato outra vez deixa a mesma projeção; um
//     relato mais antigo que chegue atrasado não sobrepõe um mais novo.

import { ErroHttp } from './http.js';

export const CONTRATO_SITUACAO = 'situacao/1';

// As chaves de topo que o situacao.py produz (`situacao()` e `_com_a_base()`).
// Fechado: acrescentar uma chave ao documento Python sem a acrescentar aqui
// faz o relato falhar alto em vez de passar dados que ninguém reviu. A
// paridade com o Python é provada pela fixture partilhada
// tests/situacao-1.json (lida aqui e em test_assistente.py).
export const CHAVES_TOPO = new Set([
  'contrato', 'loja', 'identificador', 'em', 'janela_dias', 'configuracao',
  'pausada', 'estado', 'viva', 'saude', 'nota', 'batimento', 'cursor',
  'processados', 'ciclo', 'aprendizagem', 'custo',
]);

// nucleo/taxonomia.py: REGIMES. situacao.py: saude().
const REGIMES = new Set(['ensaio', 'producao']);
const SAUDES = new Set(['parada', 'degradada', 'ok']);

// nucleo/texto.agora(): "%Y-%m-%dT%H:%M:%SZ", sempre UTC, ao segundo.
const INSTANTE_HOST = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/;
// O estado da passagem é um código curto (`ok`, `erro-graph`, `sem-dados`,
// `nunca-correu`…), nunca texto livre.
const CODIGO_ESTADO = /^[a-z0-9][a-z0-9_-]{0,39}$/;

// situacao.py: MINUTOS_DE_FOLGA_NO_FUTURO. Um relato com `em` no futuro
// além desta folga não é aceite: como a ordem é por `em`, um só relato com
// o relógio adiantado congelava a projeção até essa data.
const MINUTOS_DE_FOLGA_NO_FUTURO = 5;

// Sem relato há mais do que isto, a loja deixa de contar como `online`. O
// sincronizar@ corre de 2 em 2 minutos; 15 é o mesmo limite que o
// situacao.py usa para dar uma passagem como parada.
export const MINUTOS_ATE_OFFLINE = 15;

const recusar = (mensagem) => { throw new ErroHttp(400, mensagem); };
const eObjeto = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

function instanteDoHost(valor, campo) {
  if (typeof valor !== 'string' || !INSTANTE_HOST.test(valor)
      || Number.isNaN(Date.parse(valor))) {
    recusar(`situacao/1: ${campo} fora da forma.`);
  }
  return valor;
}

// Valida o documento e devolve SÓ a projeção. Nada do documento sai daqui
// além dos campos listados no retorno.
export function projetarSituacao(documento, agora) {
  if (!eObjeto(documento)) recusar('O estado tem de ser um documento situacao/1.');
  if (documento.contrato !== CONTRATO_SITUACAO) {
    recusar('Contrato de estado desconhecido — só situacao/1 é aceite.');
  }
  for (const chave of Object.keys(documento)) {
    if (!CHAVES_TOPO.has(chave)) recusar('situacao/1: campo fora do contrato.');
  }
  if (typeof documento.loja !== 'string' || !documento.loja) recusar('situacao/1: loja em falta.');

  const em = instanteDoHost(documento.em, 'em');
  if (Date.parse(em) > agora.getTime() + MINUTOS_DE_FOLGA_NO_FUTURO * 60_000) {
    recusar('situacao/1: em no futuro — relógio do host adiantado.');
  }

  const { configuracao } = documento;
  if (!eObjeto(configuracao)) recusar('situacao/1: configuracao em falta.');
  if (!REGIMES.has(configuracao.regime)) recusar('situacao/1: regime desconhecido.');
  if (typeof configuracao.dry_run !== 'boolean') recusar('situacao/1: dry_run em falta.');
  if (documento.pausada !== undefined && typeof documento.pausada !== 'boolean') {
    recusar('situacao/1: pausada fora da forma.');
  }

  if (typeof documento.estado !== 'string' || !CODIGO_ESTADO.test(documento.estado)) {
    recusar('situacao/1: estado fora da forma.');
  }
  if (typeof documento.viva !== 'boolean') recusar('situacao/1: viva em falta.');
  if (!SAUDES.has(documento.saude)) recusar('situacao/1: saude desconhecida.');
  // situacao.saude(): uma loja que não está viva é «parada», sempre.
  if (!documento.viva && documento.saude !== 'parada') {
    recusar('situacao/1: saude incoerente com viva.');
  }

  // `batimento` não existe num documento «sem-dados» (loja sem base ainda).
  // Quando existe, `ultima_passagem` é "" numa loja que nunca correu.
  let ultimaPassagem = null;
  if (documento.batimento !== undefined) {
    if (!eObjeto(documento.batimento)) recusar('situacao/1: batimento fora da forma.');
    const marca = documento.batimento.ultima_passagem;
    if (marca !== '' && marca !== null && marca !== undefined) {
      ultimaPassagem = instanteDoHost(marca, 'ultima_passagem');
    }
  }

  return {
    loja: documento.loja,
    projecao: {
      contrato: CONTRATO_SITUACAO,
      situacao_em: em,
      estado: documento.estado,
      saude: documento.saude,
      regime: configuracao.regime,
      dry_run: configuracao.dry_run,
      pausada: documento.pausada ?? null,
      ultima_passagem: ultimaPassagem,
    },
  };
}

// POST /v1/estado, já autenticado com AGENT_TOKEN. `storeId` vem SÓ da
// autenticação. Devolve `{ projecao: 'atualizada' | 'obsoleta' }` — o host
// não precisa de reenviar um relato obsoleto; há um mais novo gravado.
export async function registarEstado(db, { storeId, documento, agora }) {
  const { loja, projecao } = projetarSituacao(documento, agora);

  // O `loja` do documento valida contra a loja do token, nunca a escolhe.
  const store = await db.prepare('SELECT slug FROM stores WHERE id = ?').bind(storeId).first();
  if (!store || store.slug !== loja) {
    throw new ErroHttp(403, 'A loja declarada não corresponde à credencial.');
  }

  // UPSERT condicional: a guarda de ordem está na própria statement. `>=`
  // e não `>`: o replay do MESMO relato reescreve os mesmos valores e renova
  // `reportado_em` (o host continua vivo) — idempotente no conteúdo.
  const { meta } = await db.prepare(
    `INSERT INTO store_runtime_state
       (store_id, contrato, situacao_em, reportado_em, estado, saude, regime, dry_run,
        pausada, ultima_passagem)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
     ON CONFLICT (store_id) DO UPDATE SET
       contrato = excluded.contrato,
       situacao_em = excluded.situacao_em,
       reportado_em = excluded.reportado_em,
       estado = excluded.estado,
       saude = excluded.saude,
       regime = excluded.regime,
       dry_run = excluded.dry_run,
       pausada = excluded.pausada,
       ultima_passagem = excluded.ultima_passagem
     WHERE excluded.situacao_em >= store_runtime_state.situacao_em`,
  ).bind(
    storeId, projecao.contrato, projecao.situacao_em, agora.toISOString(),
    projecao.estado, projecao.saude, projecao.regime, projecao.dry_run ? 1 : 0,
    projecao.pausada === null ? null : Number(projecao.pausada),
    projecao.ultima_passagem,
  ).run();

  return { projecao: meta.changes > 0 ? 'atualizada' : 'obsoleta' };
}

// A leitura do dashboard: SÓ a projeção reportada. Sem relato, `null` — o
// dashboard mostra «sem relato», nunca um estado inferido de intenção
// (desired config, provisioning job, comandos pendentes ou `stores.estado`).
export async function estadoReportado(db, storeId, agora) {
  const linha = await db.prepare(
    `SELECT situacao_em, reportado_em, estado, saude, regime, dry_run, pausada, ultima_passagem
     FROM store_runtime_state WHERE store_id = ?`,
  ).bind(storeId).first();
  if (!linha) return null;
  const minutos = (agora.getTime() - Date.parse(linha.reportado_em)) / 60_000;
  return {
    online: minutos < MINUTOS_ATE_OFFLINE,
    ultima_sincronizacao: linha.reportado_em,
    situacao_em: linha.situacao_em,
    ultima_passagem: linha.ultima_passagem,
    estado: linha.estado,
    saude: linha.saude,
    regime: linha.regime,
    dry_run: linha.dry_run === 1,
    // null: o host não reporta pausa (anterior ao M2-F) — desconhecido.
    pausada: linha.pausada == null ? null : linha.pausada === 1,
  };
}
