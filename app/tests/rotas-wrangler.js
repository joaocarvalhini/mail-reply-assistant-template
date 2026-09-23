// Analisador das `routes` do wrangler.toml — FAIL-CLOSED por contrato (HIGH-1).
//
// O guard do plano de agente não pode depender de um parser parcial que
// devolve [] e deixa os testes passarem: qualquer forma de TOML válida com
// `routes` que este analisador não consiga entender LANÇA — nunca passa em
// silêncio. As três sintaxes suportadas explicitamente:
//
//   A) routes = [ { pattern = "...", custom_domain = true } ]   (inline)
//   B) [[routes]] + pares chave = valor                          (tabela)
//   C) routes = [".../*"]                                        (strings)
//
// Chaves desconhecidas, valores fora de string/booleano, arrays por fechar e
// qualquer outra menção a uma chave `routes` são falha de análise — é assim
// que uma configuração futura incompatível falha em teste, não em produção.
//
// A chave `route` SINGULAR — que o wrangler também aceita, como string ou
// inline table, no topo ou dentro de `[env.X]` — é uma forma NÃO suportada
// (M1 do hardening final): o contrato operacional tem UMA forma canónica
// (`routes`) que este guard compreende integralmente, e o que não se consegue
// provar canónico e seguro é violação. Qualquer `route` singular falha a
// análise, em qualquer secção — nunca é ignorado em silêncio.

export const HOSTNAME_AGENTE = 'agente.mailreplyassistant.com';

// `#` fora de string é comentário TOML.
function semComentario(linha) {
  let emString = false;
  for (let i = 0; i < linha.length; i++) {
    const c = linha[i];
    if (c === '"' && linha[i - 1] !== '\\') emString = !emString;
    else if (c === '#' && !emString) return linha.slice(0, i);
  }
  return linha;
}

// Profundidade de `[` `]` fora de strings — para saber quando o array fecha.
function profundidade(texto) {
  let profundidade = 0;
  let emString = false;
  for (let i = 0; i < texto.length; i++) {
    const c = texto[i];
    if (c === '"' && texto[i - 1] !== '\\') emString = !emString;
    else if (!emString && c === '[') profundidade++;
    else if (!emString && c === ']') profundidade--;
  }
  return profundidade;
}

// Divide em `separador` ao nível 0, fora de strings e fora de {} / [].
function dividirTopo(texto, separador) {
  const partes = [];
  let atual = '';
  let chavetas = 0;
  let emString = false;
  for (let i = 0; i < texto.length; i++) {
    const c = texto[i];
    if (c === '"' && texto[i - 1] !== '\\') emString = !emString;
    if (!emString) {
      if (c === '{' || c === '[') chavetas++;
      else if (c === '}' || c === ']') chavetas--;
      else if (c === separador && chavetas === 0) {
        partes.push(atual);
        atual = '';
        continue;
      }
    }
    atual += c;
  }
  partes.push(atual);
  return partes.map((p) => p.trim()).filter(Boolean);
}

function valorDe(texto, contexto) {
  const t = texto.trim();
  if (t === 'true') return true;
  if (t === 'false') return false;
  const string = /^"([^"]*)"$/.exec(t);
  if (string) return string[1];
  throw new Error(`${contexto}: valor não suportado pelo analisador — ${t}`);
}

// Pares chave = valor de uma rota (inline table ou corpo de [[routes]]).
// Chave fora do vocabulário do wrangler para rotas = análise falha.
const CHAVES_ROTA = new Set(['pattern', 'custom_domain', 'zone_name', 'zone_id']);
function analisarPares(partes, contexto) {
  const pares = {};
  for (const parte of partes) {
    const m = /^([A-Za-z_][\w-]*)\s*=\s*(.+)$/s.exec(parte);
    if (!m) throw new Error(`${contexto}: linha não compreendida — ${parte}`);
    const [, chave, bruto] = m;
    if (!CHAVES_ROTA.has(chave)) {
      throw new Error(`${contexto}: chave de rota desconhecida — ${chave}`);
    }
    pares[chave] = valorDe(bruto, contexto);
  }
  if (typeof pares.pattern !== 'string' || !pares.pattern) {
    throw new Error(`${contexto}: rota sem pattern`);
  }
  return { pattern: pares.pattern, customDomain: pares.custom_domain === true };
}

function analisarArray(bruto) {
  // bruto começa em '['; o fecho tem de ser o último ']' significativo e não
  // pode haver nada a seguir.
  let emString = false;
  let fim = -1;
  let profundidade = 0;
  for (let i = 0; i < bruto.length; i++) {
    const c = bruto[i];
    if (c === '"' && bruto[i - 1] !== '\\') emString = !emString;
    else if (!emString && c === '[') profundidade++;
    else if (!emString && c === ']') {
      profundidade--;
      if (profundidade === 0) { fim = i; break; }
      if (profundidade < 0) throw new Error('routes: array mal formado');
    }
  }
  if (fim === -1) throw new Error('routes = [...] sem fecho — análise fail-closed');
  if (bruto.slice(fim + 1).trim()) {
    throw new Error(`routes: conteúdo a seguir ao array — ${bruto.slice(fim + 1).trim()}`);
  }
  const rotas = [];
  for (const elemento of dividirTopo(bruto.slice(1, fim), ',')) {
    const string = /^"([^"]*)"$/.exec(elemento);
    if (string) {
      rotas.push({ pattern: string[1], customDomain: false });
      continue;
    }
    if (elemento.startsWith('{') && elemento.endsWith('}')) {
      rotas.push(analisarPares(dividirTopo(elemento.slice(1, -1), ','), 'routes[]'));
      continue;
    }
    throw new Error(`routes: elemento não compreendido — ${elemento}`);
  }
  return rotas;
}

// Devolve [{ pattern, customDomain }]. LANÇA em qualquer forma não suportada:
// nunca devolve uma lista vazia por não ter conseguido analisar.
export function analisarRotas(toml) {
  const rotas = [];
  let encontrou = false;
  const linhas = toml.split('\n');
  let i = 0;
  while (i < linhas.length) {
    const linha = semComentario(linhas[i]).trim();
    i++;
    if (!linha) continue;

    const atribuicao = /^routes\s*=\s*(.*)$/.exec(linha);
    if (atribuicao) {
      encontrou = true;
      let buffer = atribuicao[1];
      while (profundidade(buffer) > 0 && i < linhas.length) {
        buffer += `\n${semComentario(linhas[i])}`;
        i++;
      }
      if (profundidade(buffer) !== 0) {
        throw new Error('routes = [...] sem fecho — análise fail-closed');
      }
      rotas.push(...analisarArray(buffer));
      continue;
    }

    if (/^\[\[routes\]\]$/.test(linha)) {
      encontrou = true;
      const corpo = [];
      while (i < linhas.length && !/^\s*\[/.test(semComentario(linhas[i]))) {
        corpo.push(semComentario(linhas[i]));
        i++;
      }
      rotas.push(analisarPares(
        corpo.map((l) => l.trim()).filter(Boolean),
        '[[routes]]',
      ));
      continue;
    }

    // Qualquer outra menção a uma chave `routes` (tabela simples [routes],
    // chave composta, etc.) é uma forma que não sabemos analisar: falha.
    if (/(^|[^\w"'-])routes\s*=/.test(linha) || /^\[\[?routes/.test(linha)) {
      throw new Error(`forma de routes não suportada pelo analisador: ${linha}`);
    }

    // A chave `route` SINGULAR (string ou inline table, no topo ou dentro de
    // [env.X]) é uma forma que o wrangler aceita mas este guard NÃO suporta:
    // fail-closed, nunca ignorada em silêncio — uma configuração assim falha
    // em teste, não passa com as rotas por analisar. O mesmo para tabelas
    // [route] / [[route]].
    if (/(^|[^\w"'-])route\s*=/.test(linha) || /^\[\[?route(\.|\])/.test(linha)) {
      throw new Error(`chave route singular não suportada pelo analisador — usar a forma canónica routes: ${linha}`);
    }
  }
  if (!encontrou) throw new Error('wrangler.toml sem secção routes');
  return rotas;
}

// As violações do contrato do plano de agente: o hostname de agente nunca pode
// ser servido como hostname inteiro (custom_domain ou rota sem path) — só pode
// aparecer path-qualified em /v1/*. Um wildcard que o cubra conta como ele.
//
// O matching do hostname é GLOB, com a semântica mais abrangente que o
// Cloudflare permite: `*` casa qualquer sequência, EM QUALQUER POSIÇÃO e
// incluindo pontos — `*mailreplyassistant.com`, `*agente.mailreplyassistant.com`,
// `agente.*` e `*.com` cobrem todos `agente.mailreplyassistant.com`. Um
// `startsWith("*.")` deixava estes patterns passar como seguros.
//
// FAIL-CLOSED nas duas frentes: um pattern com whitespace, com esquema, ou
// com caracteres fora do alfabeto que sabemos interpretar num hostname é
// VIOLAÇÃO — não se consegue provar que não cobre o hostname de agente, e o
// que não se prova seguro falha, nunca passa.
//
// FORMA CANÓNICA obrigatória, sem tentativa de normalização: um hostname com
// etiqueta vazia (`agente.mailreplyassistant.com.`, `agente..mailreply...`)
// depende de como a plataforma o normaliza — e como não conseguimos provar
// essa interpretação, é violação mesmo quando o glob não cobriria o hostname.
const HOSTNAME_ANALISAVEL = /^[a-z0-9.*-]+$/;

// O path canónico é UM SÓ, com casing exato: `/v1/*`. Não há família
// alternativa nem normalização silenciosa — `/V1/*` (o matching do hostname é
// case-insensitive, o do path não é), segmentos `.`/`..`, `//` e formas
// percent-encoded (`%2e`, `%2f`, `%76`) dependem de como a plataforma os
// interpreta, e o que não se consegue provar canónico é violação (fail-closed).
const PATH_CANONICO = '/v1/*';

function hostnameCanonico(host) {
  return host !== '' && !host.split('.').some((etiqueta) => etiqueta === '');
}

function pathProvavelSeguro(resto) {
  return resto === PATH_CANONICO;
}

// Glob → regex ancorada: `*` → `.*`, todo o resto escapado literalmente.
function globHostname(host) {
  const escapado = host.split('*')
    .map((parte) => parte.replace(/[.+?^${}()|[\]\\]/g, '\\$&'))
    .join('.*');
  return new RegExp(`^${escapado}$`, 'i');
}

export function violacoesDoPlanoAgente(rotas, hostname = HOSTNAME_AGENTE) {
  const alvo = hostname.toLowerCase();
  const violacoes = [];
  for (const rota of rotas) {
    const pattern = rota.pattern;
    if (pattern.includes('://')) {
      violacoes.push(`rota com esquema não reconhecida: ${pattern}`);
      continue;
    }
    if (/\s/.test(pattern)) {
      violacoes.push(`rota com whitespace não se consegue provar segura: ${pattern}`);
      continue;
    }
    const barra = pattern.indexOf('/');
    const host = (barra === -1 ? pattern : pattern.slice(0, barra)).toLowerCase();
    const resto = barra === -1 ? '' : pattern.slice(barra);
    if (!HOSTNAME_ANALISAVEL.test(host)) {
      violacoes.push(`hostname de rota fora do alfabeto analisável — não se consegue provar que não cobre ${hostname}: ${pattern}`);
      continue;
    }
    if (!hostnameCanonico(host)) {
      violacoes.push(`hostname de rota fora da forma canónica (etiqueta vazia) — não se consegue provar que não cobre ${hostname}: ${pattern}`);
      continue;
    }
    const cobreAgente = globHostname(host).test(alvo);
    if (!cobreAgente) continue;
    if (rota.customDomain) {
      violacoes.push(`${pattern} como custom_domain serviria a SPA/assets no plano de agente`);
    } else if (!pathProvavelSeguro(resto)) {
      violacoes.push(`rota do plano de agente tem de ser path-qualified (${hostname}/v1/*): ${pattern}`);
    }
  }
  return violacoes;
}
