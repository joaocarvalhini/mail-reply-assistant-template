// A troca claim → store + membership owner (BETA-ARCHITECTURE.md §7.1).
//
// É a ponte entre a INTAKE D1 e a conta. O claim já foi consumido de forma
// atómica por src/claims.js; aqui nasce a loja a que ele dá direito, e o
// utilizador que o consumiu fica `owner`. Depois disto, TODA a autorização
// passa por memberships (src/autorizacao.js) — nunca por um store_id vindo do
// browser.
//
// Três invariantes, e nenhum deles é uma leitura seguida de escrita:
//
//   - loja, membership e ligação do claim entram num único db.batch()
//     tudo-ou-nada. Não há loja sem dono, nem claim ligado a loja que não
//     existe;
//   - uma store só aceita o primeiro claim: o claim é one-time e é ele que
//     cria a loja, por isso o segundo consumo cai em `replay` e devolve a
//     mesma loja em vez de criar outra;
//   - dois onboardings do mesmo website dão duas lojas (§7.1): a deduplicação
//     é decisão humana no momento de convidar. O slug colide, e a colisão
//     resolve-se por sufixo — não se recusa a segunda loja.
//
// O slug é validado aqui E outra vez no host (§7.2). São as regras de
// `nucleo/config.py` (SLUG_TECNICO, pasta_a_partir_do_nome); a tabela de casos
// de `tests/casos-slug.json` é lida pelos testes dos dois lados, para as duas
// implementações não poderem divergir em silêncio.

import { ErroHttp } from './http.js';
import { registar } from './audit.js';

// nucleo/config.py: SLUG_TECNICO = [a-z0-9][a-z0-9._-]{0,30}[a-z0-9]
const SLUG_TECNICO = /^[a-z0-9][a-z0-9._-]{0,30}[a-z0-9]$/;

export const slugValido = (nome) => typeof nome === 'string' && SLUG_TECNICO.test(nome);

// nucleo/config.py: pasta_a_partir_do_nome(). Sem acentos, minúsculas, hífens
// no lugar do resto. O nome comercial da loja é outra coisa e vive na ficha.
export function derivarSlug(nome) {
  const semAcentos = String(nome ?? '').normalize('NFKD').replace(/\p{M}/gu, '');
  const pedacos = [...semAcentos]
    .map((c) => (/[\p{L}\p{N}]/u.test(c) ? c.toLowerCase() : '-'))
    .join('')
    .split('-')
    .filter(Boolean);
  return pedacos.join('-');
}

// O slug que a loja vai ter, já dentro da regra técnica. Um nome comercial que
// não sobreviva à derivação (só símbolos, ou uma única letra) é recusado aqui
// em vez de dar uma pasta impossível no host.
export function confirmarSlug(nome) {
  const slug = derivarSlug(nome);
  if (!slugValido(slug)) {
    throw new ErroHttp(400, 'O nome da loja não dá um nome técnico utilizável.');
  }
  return slug;
}

// Candidatos por ordem: o slug, depois o slug com sufixo. Truncado para caber
// nos 32 caracteres da regra técnica — um sufixo que rebentasse o limite dava
// um slug inválido em vez de uma loja.
function candidatoSlug(base, tentativa) {
  if (tentativa === 0) return base;
  const sufixo = `-${tentativa + 1}`;
  return `${base.slice(0, 32 - sufixo.length).replace(/[-._]+$/, '')}${sufixo}`;
}

const TENTATIVAS_SLUG = 50;

async function slugOcupado(db, slug) {
  return Boolean(await db.prepare('SELECT 1 AS existe FROM stores WHERE slug = ?').bind(slug).first());
}

// Cria loja + membership owner + ligação do claim, num batch tudo-ou-nada.
//
// As três statements trazem a MESMA guarda — o claim ainda não aponta para
// loja nenhuma — dentro da própria transação. Quem chega tarde grava zero
// linhas em vez de deixar uma loja órfã sem claim ligado: não há leitura
// seguida de escrita a decidir isto do lado de fora.
async function criarLoja(db, { claim, identidade, nome, agora }) {
  const base = confirmarSlug(nome);
  const iso = agora.toISOString();
  const LIVRE = 'EXISTS (SELECT 1 FROM claims WHERE id = ? AND store_id IS NULL)';

  for (let tentativa = 0; tentativa < TENTATIVAS_SLUG; tentativa++) {
    const slug = candidatoSlug(base, tentativa);
    const storeId = crypto.randomUUID();
    try {
      const resultados = await db.batch([
        db.prepare(
          `INSERT INTO stores (id, slug, nome, criado_em) SELECT ?, ?, ?, ? WHERE ${LIVRE}`,
        ).bind(storeId, slug, nome, iso, claim.id),
        db.prepare(
          `INSERT INTO memberships (user_id, store_id, papel, criado_em)
           SELECT ?, ?, 'owner', ? WHERE ${LIVRE}`,
        ).bind(identidade.id, storeId, iso, claim.id),
        db.prepare('UPDATE claims SET store_id = ? WHERE id = ? AND store_id IS NULL')
          .bind(storeId, claim.id),
      ]);
      const gravadas = resultados.reduce((total, r) => total + r.meta.changes, 0);
      // Zero: o claim já tinha loja. Quem chamou relê e devolve a que existe.
      if (gravadas === 0) return null;
      if (gravadas !== 3) throw new ErroHttp(409, 'A loja não pôde ser criada a partir deste convite.');
      return { id: storeId, slug, nome };
    } catch (erro) {
      // Perder a corrida do slug é o caso normal de dois onboardings do mesmo
      // website. Qualquer outra falha não é nossa para reinterpretar.
      if (erro instanceof ErroHttp || !(await slugOcupado(db, slug))) throw erro;
    }
  }
  throw new ErroHttp(409, 'Não foi possível atribuir um nome técnico à loja.');
}

// A loja de um claim, quando ele já a criou. Relê o claim da base em vez de
// confiar na cópia em memória: entre a leitura do consumo e aqui, outra
// tentativa pode tê-la criado.
async function lojaDoClaim(db, claimId) {
  const linha = await db.prepare(
    `SELECT s.id, s.slug, s.nome FROM claims c JOIN stores s ON s.id = c.store_id
     WHERE c.id = ?`,
  ).bind(claimId).first();
  return linha ?? null;
}

// claim consumido → loja + membership owner.
//
// Idempotente por construção: o mesmo claim apresentado outra vez devolve a
// mesma loja (`ja_existia`), e um consumo que morreu entre o UPDATE do claim e
// a criação da loja é retomado — sem isto o convite ficava queimado sem loja
// nenhuma, e o lojista sem caminho de recuperação.
export async function trocarClaimPorLoja(db, { resultadoClaim, identidade, nome, agora = new Date() }) {
  const { claim } = resultadoClaim;
  const existente = await lojaDoClaim(db, claim.id);
  if (existente) return { estado: 'ja_existia', loja: existente };

  const loja = await criarLoja(db, { claim, identidade, nome, agora });
  if (!loja) return { estado: 'ja_existia', loja: await lojaDoClaim(db, claim.id) };

  await registar(db, {
    storeId: loja.id,
    ator: identidade.id,
    acao: 'loja.criada_por_claim',
    alvo: loja.slug,
    depois: { claim_id: claim.id, onboarding_id: claim.onboarding_id, papel: 'owner' },
    agora,
  });
  return { estado: 'criada', loja };
}
