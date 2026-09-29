// Formato versionado da ajuda contextual do setup (BETA-ARCHITECTURE.md
// §11.2). O conteúdo vive em app/content/setup/<provider>/<step>.json, em Git,
// escrito por humano — nunca pelo produto. Produto determinístico (o que
// executa) e conteúdo de ajuda (o que explica) nunca se misturam: nenhuma
// decisão do produto lê este conteúdo.
//
// M0 entrega o formato, a validação e a paridade — não o conteúdo completo do
// wizard.

export const VERSAO_AJUDA = 'setup-ajuda/1';

// Os pares (provider, step) que TÊM de ter ficheiro. Cresce com o wizard; o
// teste de paridade falha se faltar um ficheiro ou sobrar um ficheiro sem par.
export const PARES_SETUP = Object.freeze([
  { provider: 'microsoft', step: 'ligar' },
  { provider: 'shopify', step: 'ligar' },
]);

const DATA_ISO = /^\d{4}-\d{2}-\d{2}$/;

// Valida um documento de ajuda contra o formato. Devolve a lista de problemas
// (vazia = válido) em vez de lançar, para o teste poder mostrar tudo de uma
// vez.
export function problemasDeAjuda(doc, { provider, step } = {}) {
  const problemas = [];
  if (!doc || typeof doc !== 'object') return ['o documento não é um objeto'];
  if (doc.versao !== VERSAO_AJUDA) problemas.push(`versao tem de ser "${VERSAO_AJUDA}"`);
  if (provider && doc.provider !== provider) problemas.push(`provider diverge do caminho (${provider})`);
  if (step && doc.step !== step) problemas.push(`step diverge do caminho (${step})`);
  if (typeof doc.title !== 'string' || !doc.title.trim()) problemas.push('title em falta');
  if (!Array.isArray(doc.instructions) || doc.instructions.length === 0
      || doc.instructions.some((i) => typeof i !== 'string' || !i.trim())) {
    problemas.push('instructions tem de ser uma lista não vazia de texto');
  }
  if (!Array.isArray(doc.official_links)
      || doc.official_links.some((l) => { try { new URL(l); return false; } catch { return true; } })) {
    problemas.push('official_links tem de ser uma lista de URLs');
  }
  if (!Array.isArray(doc.assets)) problemas.push('assets tem de ser uma lista');

  // known_errors: mapa de código sanitizado → { explicacao, recovery[] }.
  if (!doc.known_errors || typeof doc.known_errors !== 'object' || Array.isArray(doc.known_errors)) {
    problemas.push('known_errors tem de ser um objeto');
  } else {
    for (const [codigo, entrada] of Object.entries(doc.known_errors)) {
      if (typeof entrada?.explicacao !== 'string' || !entrada.explicacao.trim()
          || !Array.isArray(entrada?.recovery) || entrada.recovery.length === 0) {
        problemas.push(`known_errors.${codigo} exige explicacao e recovery[]`);
      }
    }
  }

  // last_verified é obrigatório: instruções sobre ecrãs de terceiros
  // envelhecem, e um passo com data velha é sinalizado em vez de mentir.
  if (typeof doc.last_verified !== 'string' || !DATA_ISO.test(doc.last_verified)) {
    problemas.push('last_verified tem de ser uma data ISO (AAAA-MM-DD)');
  }
  return problemas;
}

// Paridade: cada par declarado tem documento válido; cada código de erro
// sanitizado com provider+step tem entrada em known_errors desse documento.
// `documentos` é um Map de "<provider>/<step>" → documento já validado.
export function problemasDeCobertura(documentos, errosSanitizados) {
  const problemas = [];
  for (const { provider, step } of PARES_SETUP) {
    if (!documentos.has(`${provider}/${step}`)) {
      problemas.push(`falta app/content/setup/${provider}/${step}.json`);
    }
  }
  for (const erro of errosSanitizados) {
    if (!erro.provider || !erro.step) continue;
    const doc = documentos.get(`${erro.provider}/${erro.step}`);
    if (!doc) {
      problemas.push(`erro ${erro.codigo}: par (${erro.provider}, ${erro.step}) sem ficheiro`);
    } else if (!doc.known_errors?.[erro.codigo]) {
      problemas.push(`erro ${erro.codigo} sem entrada em known_errors de ${erro.provider}/${erro.step}`);
    }
  }
  return problemas;
}
