// GET /api/admin/onboardings/:id/ficheiro — o onboarding como ficheiro JSON
// canónico ({contrato, respostas}), pronto a passar diretamente a:
//
//   python criar_loja.py --importar <ficheiro>
import { autenticado } from '../../../../_lib/admin.js';
import { erro, metodoNaoPermitido } from '../../../../_lib/http.js';

const ID_VALIDO = /^[A-Za-z0-9-]{1,64}$/;

export async function onRequestGet({ request, env, params }) {
  if (!autenticado(request, env)) return erro(401, 'Não autorizado.');
  if (!ID_VALIDO.test(String(params.id))) return erro(404, 'Não encontrado.');
  const linha = await env.DB
    .prepare('SELECT payload FROM onboardings WHERE id = ?')
    .bind(String(params.id))
    .first();
  if (!linha) return erro(404, 'Não encontrado.');
  return new Response(linha.payload + '\n', {
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'Content-Disposition': `attachment; filename="onboarding-${params.id}.json"`,
      'Cache-Control': 'no-store',
    },
  });
}

export const onRequest = () => metodoNaoPermitido();
