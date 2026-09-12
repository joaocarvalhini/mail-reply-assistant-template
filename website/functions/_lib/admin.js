// Consulta administrativa mínima. Não é um dashboard: são quatro leituras
// protegidas por um secret server-side (ADMIN_TOKEN), pensadas para curl.
// O token nunca aparece no frontend — vive apenas no ambiente do Worker.
import { erro, json, metodoNaoPermitido } from './http.js';

function seguroIgual(a, b) {
  const x = new TextEncoder().encode(a), y = new TextEncoder().encode(b);
  if (x.length !== y.length) return false;
  let diferenca = 0;
  for (let i = 0; i < x.length; i++) diferenca |= x[i] ^ y[i];
  return diferenca === 0;
}

export function autenticado(request, env) {
  // Sem token configurado, fecha: uma instalação esquecida não abre o acesso.
  if (!env.ADMIN_TOKEN) return false;
  const correspondencia = /^Bearer\s+(.+)$/.exec(request.headers.get('Authorization') || '');
  return !!correspondencia && seguroIgual(correspondencia[1], env.ADMIN_TOKEN);
}

const ID_VALIDO = /^[A-Za-z0-9-]{1,64}$/;

// Envolve um handler GET administrativo: autenticação, id no path e 404/405.
export function consulta(tabela, resumir) {
  return {
    async listar({ request, env }) {
      if (!autenticado(request, env)) return erro(401, 'Não autorizado.');
      const { results } = await env.DB
        .prepare(`SELECT id, created_at, estado, payload FROM ${tabela} ORDER BY created_at DESC LIMIT 200`)
        .all();
      return json({ [tabela]: results.map(linha => ({ ...base(linha), ...resumir(JSON.parse(linha.payload)) })) });
    },
    async obter({ request, env, params }) {
      if (!autenticado(request, env)) return erro(401, 'Não autorizado.');
      if (!ID_VALIDO.test(String(params.id))) return erro(404, 'Não encontrado.');
      const linha = await env.DB
        .prepare(`SELECT id, created_at, estado, payload FROM ${tabela} WHERE id = ?`)
        .bind(String(params.id))
        .first();
      if (!linha) return erro(404, 'Não encontrado.');
      return json({ ...base(linha), payload: JSON.parse(linha.payload) });
    },
    outroMetodo: () => metodoNaoPermitido(),
  };
}

const base = linha => ({ id: linha.id, created_at: linha.created_at, estado: linha.estado });

export const resumirLead = payload => ({ name: payload.name, email: payload.email, website: payload.website });

export const resumirOnboarding = payload => ({
  nome_loja: payload.respostas?.['onb.nome_loja'] ?? null,
  website: payload.respostas?.['onb.website'] ?? null,
});
