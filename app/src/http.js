// Helpers HTTP do control plane. Respostas sempre JSON, erros sem internals.
// Espelha o padrão de website/functions/_lib/http.js — é uma duplicação
// deliberada de ~30 linhas: app/ e website/ são deployables separados e
// importar de um para o outro acoplaria os dois.

export class ErroHttp extends Error {
  constructor(estado, mensagem) {
    super(mensagem);
    this.estado = estado;
  }
}

export function json(dados, { estado = 200, headers = {} } = {}) {
  return new Response(JSON.stringify(dados), {
    status: estado,
    headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', ...headers },
  });
}

export const erro = (estado, mensagem) => json({ ok: false, erro: mensagem }, { estado });

// `decodeURIComponent` lança URIError (que viraria 500) num segmento com
// percent-encoding inválido — um id malformado é erro do pedido, não nosso.
export function decodificarId(segmento) {
  try {
    return decodeURIComponent(segmento);
  } catch {
    throw new ErroHttp(400, 'Identificador inválido.');
  }
}

// Leitura de corpo com limite REAL em bytes, aplicado ANTES de materializar
// tudo: o Content-Length declarado é validado (ausente = desconhecido, não =
// ilimitado; inválido = 400) e a leitura do stream corta ao primeiro byte
// acima do limite. Um corpo chunked sem Content-Length não contorna o teto.
//
// `lerBytesLimitado` devolve os BYTES exatos do corpo (Uint8Array): é o que um
// HMAC sobre o corpo cru tem de cobrir — descodificar e recodificar perde o BOM
// e os bytes UTF-8 inválidos. `lerCorpoLimitado` é o mesmo, descodificado.
export async function lerBytesLimitado(request, limite) {
  const declarado = request.headers.get('Content-Length');
  if (declarado !== null) {
    // Content-Length é 1*DIGIT (RFC 9110): '1e3', '12.5', '-5' e 'abc' são
    // inválidos, não números estranhos.
    if (!/^\d+$/.test(declarado.trim())) {
      throw new ErroHttp(400, 'Content-Length inválido.');
    }
    const n = Number(declarado);
    if (!Number.isSafeInteger(n)) {
      throw new ErroHttp(400, 'Content-Length inválido.');
    }
    if (n > limite) throw new ErroHttp(413, 'Pedido demasiado grande.');
  }
  if (!request.body) return new Uint8Array(0);
  const leitor = request.body.getReader();
  const pedacos = [];
  let total = 0;
  try {
    for (;;) {
      const { done, value } = await leitor.read();
      if (done) break;
      total += value.byteLength;
      if (total > limite) throw new ErroHttp(413, 'Pedido demasiado grande.');
      pedacos.push(value);
    }
  } finally {
    leitor.releaseLock();
  }
  const bytes = new Uint8Array(total);
  let deslocamento = 0;
  for (const pedaco of pedacos) {
    bytes.set(pedaco, deslocamento);
    deslocamento += pedaco.byteLength;
  }
  return bytes;
}

export async function lerCorpoLimitado(request, limite) {
  return new TextDecoder().decode(await lerBytesLimitado(request, limite));
}

// Tradução de erros para respostas sem internals: ErroHttp traz mensagens
// seguras; qualquer outra falha vira um 500 genérico — nunca a mensagem da
// exceção, que pode conter segredos ou internals.
export function responderErro(falha) {
  if (typeof falha?.estado === 'number') return erro(falha.estado, falha.message);
  return erro(500, 'Não foi possível concluir o pedido.');
}
