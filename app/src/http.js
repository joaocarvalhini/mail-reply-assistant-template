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

// Tradução de erros para respostas sem internals: ErroHttp traz mensagens
// seguras; qualquer outra falha vira um 500 genérico — nunca a mensagem da
// exceção, que pode conter segredos ou internals.
export function responderErro(falha) {
  if (typeof falha?.estado === 'number') return erro(falha.estado, falha.message);
  return erro(500, 'Não foi possível concluir o pedido.');
}
