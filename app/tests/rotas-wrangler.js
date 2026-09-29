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
//
// A deteção é ESTRUTURAL, não por regex sobre o texto (M1-bis): cada
// cabeçalho `[...]`/`[[...]]` e cada chave de atribuição — no início da linha
// ou dentro de uma inline table — é lido como caminho de chave TOML
// (whitespace sintático, segmentos "entre aspas" ou 'literais', chaves
// pontuadas) e são os SEGMENTOS que se comparam. `[env.prod.route]`,
// `[ route ]`, `"route" =`, `env.prod."route" =` e `[[env.prod.routes]]` são
// todos o mesmo caminho para o TOML e para este guard. Um segmento `route`
// falha sempre; um segmento `routes` só é aceite nas duas formas canónicas
// que a análise abaixo lê e valida — `routes = [...]` com a chave nua no
// início da linha, e o cabeçalho exato `[[routes]]`.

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

// ── Estrutura das chaves: route/routes em QUALQUER grafia TOML (M1-bis) ─────

const CARACTER_DE_CHAVE_NUA = /[A-Za-z0-9_-]/;

// Índice das aspas que fecham a string básica aberta em `i` (respeita `\"`).
function fimDeStringBasica(linha, i) {
  for (let j = i + 1; j < linha.length; j++) {
    if (linha[j] === '\\') j++;
    else if (linha[j] === '"') return j;
  }
  return -1;
}

function fimDeString(linha, i) {
  return linha[i] === '"' ? fimDeStringBasica(linha, i) : linha.indexOf("'", i + 1);
}

// Lê um caminho de chave TOML a partir de `i`: segmentos nus, "básicos" ou
// 'literais', separados por pontos com whitespace opcional à volta. Devolve
// { segmentos, fim, escapado } — `fim` já depois do whitespace final — ou
// null se não houver aqui um caminho de chave.
function lerCaminhoDeChave(linha, i) {
  const segmentos = [];
  let escapado = false;
  for (;;) {
    while (linha[i] === ' ' || linha[i] === '\t') i++;
    if (linha[i] === '"' || linha[i] === "'") {
      const fecho = fimDeString(linha, i);
      if (fecho === -1) return null;
      const conteudo = linha.slice(i + 1, fecho);
      if (linha[i] === '"' && conteudo.includes('\\')) escapado = true;
      segmentos.push(conteudo);
      i = fecho + 1;
    } else {
      const inicio = i;
      while (i < linha.length && CARACTER_DE_CHAVE_NUA.test(linha[i])) i++;
      if (i === inicio) return null;
      segmentos.push(linha.slice(inicio, i));
    }
    while (linha[i] === ' ' || linha[i] === '\t') i++;
    if (linha[i] !== '.') return { segmentos, fim: i, escapado };
    i++;
  }
}

// Uma linha lida fora de strings: o código sem comentário, a variação de
// profundidade de [] / {}, e as posições onde pode começar uma chave de
// inline table (a seguir a `{` ou a `,`). Strings multilinha ficam fora do
// que este guard sabe ler — falham fechado.
function examinarLinha(linha) {
  const posicoes = [];
  let delta = 0;
  for (let i = 0; i < linha.length; i++) {
    const c = linha[i];
    if (c === '"' || c === "'") {
      if (linha.startsWith(c.repeat(3), i)) {
        throw new Error(`string multilinha não suportada pelo analisador: ${linha.trim()}`);
      }
      const fecho = fimDeString(linha, i);
      if (fecho === -1) throw new Error(`string por fechar — análise fail-closed: ${linha.trim()}`);
      i = fecho;
    } else if (c === '#') {
      return { codigo: linha.slice(0, i), posicoes, delta };
    } else if (c === '[' || c === '{') {
      delta++;
      if (c === '{') posicoes.push(i + 1);
    } else if (c === ']' || c === '}') {
      delta--;
    } else if (c === ',') {
      posicoes.push(i + 1);
    }
  }
  return { codigo: linha, posicoes, delta };
}

// Os segmentos de um caminho contra a regra: `route` nunca; `routes` só
// quando `canonico` (a forma exata que analisarRotas lê e valida). Uma chave
// com escapes (`"route"`) não se consegue comparar sem descodificar —
// falha fechado em vez de adivinhar.
function verificarSegmentos({ segmentos, escapado }, linha, canonico) {
  if (escapado) {
    throw new Error(`chave com escapes não suportada pelo analisador: ${linha}`);
  }
  if (segmentos.includes('route')) {
    throw new Error(`chave route singular não suportada pelo analisador — usar a forma canónica routes: ${linha}`);
  }
  if (segmentos.includes('routes') && !canonico) {
    throw new Error(`forma de routes não suportada pelo analisador: ${linha}`);
  }
}

function verificarCabecalho(conteudo) {
  const tabelaDeArray = conteudo.startsWith('[[');
  const caminho = lerCaminhoDeChave(conteudo, tabelaDeArray ? 2 : 1);
  if (!caminho || conteudo.slice(caminho.fim).trimEnd() !== (tabelaDeArray ? ']]' : ']')) {
    throw new Error(`cabeçalho de tabela não compreendido — análise fail-closed: ${conteudo}`);
  }
  verificarSegmentos(caminho, conteudo, conteudo === '[[routes]]');
}

// Percorre TODAS as chaves estruturais do ficheiro — cabeçalhos, chaves no
// início da linha e chaves dentro de inline tables (também nas linhas de
// continuação de um array) — e lança à primeira forma de route/routes que
// não seja canónica. Uma linha de topo que não seja nem cabeçalho nem
// `chave = valor` também lança: o que não se lê, não se prova seguro.
function verificarChavesDeRota(toml) {
  let profundidade = 0;
  for (const bruta of toml.split('\n')) {
    const { codigo, posicoes, delta } = examinarLinha(bruta.replace(/\r$/, ''));
    const conteudo = codigo.trim();
    if (profundidade === 0 && conteudo) {
      if (conteudo.startsWith('[')) {
        verificarCabecalho(conteudo);
      } else {
        const caminho = lerCaminhoDeChave(codigo, 0);
        if (!caminho || codigo[caminho.fim] !== '=') {
          throw new Error(`linha não compreendida pelo analisador — fail-closed: ${conteudo}`);
        }
        verificarSegmentos(caminho, conteudo, /^routes\s*=/.test(conteudo));
      }
    } else if (profundidade > 0) {
      // Continuação de um array ou de uma inline table multilinha: uma chave
      // no início da linha também conta.
      posicoes.unshift(0);
    }
    for (const posicao of posicoes) {
      const caminho = lerCaminhoDeChave(codigo, posicao);
      if (caminho && codigo[caminho.fim] === '=') verificarSegmentos(caminho, conteudo, false);
    }
    profundidade += delta;
    if (profundidade < 0) throw new Error(`fecho sem abertura — análise fail-closed: ${conteudo}`);
  }
  if (profundidade !== 0) throw new Error('estrutura [...] / {...} sem fecho — análise fail-closed');
}

// Devolve [{ pattern, customDomain }]. LANÇA em qualquer forma não suportada:
// nunca devolve uma lista vazia por não ter conseguido analisar.
export function analisarRotas(toml) {
  verificarChavesDeRota(toml);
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
    // Qualquer outra forma de route/routes já foi recusada, antes deste
    // ciclo, pela verificação estrutural (verificarChavesDeRota).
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
