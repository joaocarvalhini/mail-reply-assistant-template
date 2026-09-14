// Helpers HTTP partilhados pelas Functions do intake. Respostas sempre JSON,
// erros sem internals, limites de tamanho e a regra de mesma origem.

export class ErroHttp extends Error {
  constructor(estado, mensagem) {
    super(mensagem);
    this.estado = estado;
  }
}

// O formulário de lead cabe muito abaixo de 16 KB; o onboarding, com os seus
// textos longos (máx. 2000 caracteres cada), cabe abaixo de 64 KB. Acima
// disto não é uma submissão legítima destes formulários.
export const LIMITES = { lead: 16 * 1024, onboarding: 64 * 1024 };

export function json(dados, { estado = 200, headers = {} } = {}) {
  return new Response(JSON.stringify(dados), {
    status: estado,
    headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', ...headers },
  });
}

export const erro = (estado, mensagem) => json({ accepted: false, erro: mensagem }, { estado });

export const metodoNaoPermitido = () => erro(405, 'Método não permitido.');

// Same-origin por defeito: um pedido com Origin de outro sítio é recusado e
// nenhuma resposta leva cabeçalhos CORS. Pedidos sem Origin (curl, servidor a
// servidor) passam — um browser envia sempre Origin num POST cross-origin.
export function mesmaOrigem(request) {
  const origin = request.headers.get('Origin');
  if (!origin) return true;
  try {
    return new URL(origin).origin === new URL(request.url).origin;
  } catch {
    return false;
  }
}

// Lê o corpo como JSON com método implícito (só é chamada em handlers POST),
// content-type estrito e limite de tamanho verificado duas vezes: no
// Content-Length anunciado e no corpo real, porque o cabeçalho pode mentir.
export async function lerJson(request, limite) {
  const tipo = (request.headers.get('Content-Type') || '').toLowerCase();
  if (!tipo.startsWith('application/json')) throw new ErroHttp(415, 'O corpo tem de ser JSON.');
  const anunciado = Number(request.headers.get('Content-Length') || 0);
  if (anunciado > limite) throw new ErroHttp(413, 'O pedido excede o tamanho permitido.');
  const texto = await request.text();
  if (texto.length > limite) throw new ErroHttp(413, 'O pedido excede o tamanho permitido.');
  try {
    return JSON.parse(texto);
  } catch {
    throw new ErroHttp(400, 'O corpo não é JSON válido.');
  }
}

// Tradução de erros para respostas sem internals: ErroHttp e ErroValidacao
// trazem mensagens seguras; qualquer outra falha vira um 500 genérico. Um
// ErroValidacao de campo (regras objetivas do contrato) inclui a chave em
// `campo`, para o browser ancorar o erro no campo certo — a chave onb.* já é
// pública (é o name do input no HTML), não é um interno.
export function responderErro(falha) {
  const estado = falha?.estado;
  if (typeof estado === 'number') return erro(estado, falha.message);
  if (falha?.name === 'ErroValidacao') {
    const campo = typeof falha.campo === 'string' && falha.campo ? { campo: falha.campo } : {};
    return json({ accepted: false, erro: falha.message, ...campo }, { estado: 400 });
  }
  return erro(500, 'Não foi possível concluir o pedido.');
}
