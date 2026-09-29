#!/usr/bin/env node
// Emissão operacional de um convite de onboarding (BETA-ARCHITECTURE §7.1;
// M2-D, lacuna L1 do runbook do host: `criarClaim()` não tinha caller).
//
//   node scripts/emitir-convite.mjs --email <email> --onboarding <id>
//     [--local|--remote] [--substituir-pendentes]
//
// É o PRIMEIRO passo do fluxo canónico, e só esse. O resto é o produto:
//
//   convite (este script) → o convidado abre o link no browser → Access (OTP
//   para esse email) → POST /api/claim → loja + membership owner → wizard,
//   passo «Loja» → o Worker cria o provisioning job (pending, pool beta).
//
// Nada aqui escreve lojas, memberships nem jobs, e nada contorna o Access ou
// a autorização do Worker. Mesma decisão do registar-host.mjs: script
// operacional, sem endpoint admin.
//
// Regras de segurança cumpridas por construção:
//
//   - os valores do INSERT são os de `criarClaim()` (src/claims.js), capturados
//     e colocados num INSERT guardado: token de 256 bits CSPRNG, só o hash na
//     base, TTL de 14 dias — a mesma função que os testes do fluxo usam;
//   - o token nunca aparece em argv, ficheiros, logs ou histórico de shell:
//     o SQL que vai para o wrangler só leva o hash;
//   - o link com o token é impresso UMA vez, no stdout, e só DEPOIS de o
//     INSERT estar confirmado. Vai no fragmento (`/claim#<token>`), que o
//     browser nunca envia em pedido HTTP nenhum (CONTRATO-API §«Claim»).
//
// Preflights (leitura), antes de gerar seja o que for:
//
//   - o onboarding existe na INTAKE D1 e tem `onb.nome_loja` que dá um slug
//     técnico válido — sem isso o claim era consumido e a loja recusada (409);
//   - o onboarding ainda não deu loja (claim consumido ou ligado a loja): um
//     segundo convite criava uma SEGUNDA loja e um segundo job no pool;
//   - convites pendentes e vivos do mesmo onboarding bloqueiam, pela mesma
//     razão: dois links usados davam duas lojas. `--substituir-pendentes`
//     expira-os (expira_em = agora) ANTES do INSERT do novo — se o INSERT
//     falhar depois, fica-se sem link nenhum, nunca com dois.
//
// Os preflights são só para mensagens úteis ao operador. A guarda que decide
// a emissão vive no INSERT; a substituição expira e insere num único batch D1.

import { pathToFileURL } from 'node:url';

import { criarClaim } from '../src/claims.js';
import { confirmarSlug } from '../src/loja.js';
import { confirmarInsertD1, executarWrangler, resultadosD1 } from './wrangler.mjs';

export const BASE_APP = 'mail-reply-assistant-app';
export const BASE_INTAKE = 'mail-reply-assistant-intake';
export const URL_APP = 'https://app.mailreplyassistant.com';

// Email e onboarding entram em literais SQL (o wrangler d1 não aceita
// parâmetros): alfabetos fechados, sem aspas nem espaços. O email é o que o
// Access vai apresentar — `consumirClaim()` compara-o em minúsculas.
const EMAIL_VALIDO = /^[a-z0-9._+-]+@[a-z0-9-]+(\.[a-z0-9-]+)+$/;
// O website cria onboardings com crypto.randomUUID().
const ONBOARDING_VALIDO = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
// Tudo o que pode chegar a um literal: ids, hashes hex, email validado, ISO.
const LITERAL_SEGURO = /^[A-Za-z0-9@._:+-]*$/;

function literal(valor) {
  if (valor === null) return 'NULL';
  if (typeof valor !== 'string' || !LITERAL_SEGURO.test(valor)) {
    throw new Error('Valor fora do alfabeto seguro para SQL literal.');
  }
  return `'${valor}'`;
}

// O `?` de cada statement trocado pelo literal do argumento correspondente.
// O SQL das funções canónicas não tem `?` dentro de literais.
export function sqlLiteral(sql, args) {
  const partes = sql.split('?');
  if (partes.length - 1 !== args.length) {
    throw new Error('Número de parâmetros não corresponde ao SQL.');
  }
  const montado = partes.reduce((acc, parte, i) => acc + literal(args[i - 1]) + parte);
  return montado.replace(/\s+/g, ' ').trim();
}

// O INSERT continua a usar os valores produzidos por criarClaim(). A única
// alteração é a guarda, dentro da MESMA statement que escreve a linha: dois
// operadores podem ler o mesmo preflight, mas só um INSERT vê o onboarding livre.
export function sqlClaimGuardado(sqlCanonico, onboardingId, agora) {
  const forma = /^INSERT INTO claims \((id, token_hash, email_convidado, onboarding_id, estado, criado_em, expira_em)\) VALUES \((.+)\)$/;
  const partes = forma.exec(sqlCanonico);
  if (!partes) throw new Error('criarClaim() mudou: INSERT canónico não reconhecido.');
  const id = literal(validarOnboardingId(onboardingId));
  const instante = literal(agora.toISOString());
  return `INSERT INTO claims (${partes[1]}) SELECT ${partes[2]} `
    + 'WHERE NOT EXISTS (SELECT 1 FROM claims WHERE onboarding_id = '
    + `${id} AND (estado = 'consumido' OR store_id IS NOT NULL `
    + `OR (estado = 'pendente' AND expira_em > ${instante}))) RETURNING id`;
}

// Uma D1 que só grava o que lhe pedem para escrever. Serve para correr a
// função canónica e levar o SQL dela ao wrangler, em vez de o reescrever.
function d1Captura() {
  const escritas = [];
  return {
    escritas,
    prepare(sql) {
      return {
        bind(...args) {
          return {
            async run() {
              escritas.push({ sql, args });
              return { success: true, meta: { changes: 1 } };
            },
          };
        },
      };
    },
  };
}

export function normalizarEmail(email) {
  const normalizado = String(email ?? '').trim().toLowerCase();
  if (!EMAIL_VALIDO.test(normalizado)) {
    throw new Error(`Email inválido: '${email}'. É o endereço com que o convidado entra no Access.`);
  }
  return normalizado;
}

export function validarOnboardingId(onboardingId) {
  if (!ONBOARDING_VALIDO.test(onboardingId ?? '')) {
    throw new Error(`Onboarding inválido: '${onboardingId}'. Esperado o id (UUID) do onboarding na INTAKE.`);
  }
  return onboardingId;
}

export async function prepararConvite({ email, onboardingId, agora = new Date() }) {
  const emailConvidado = normalizarEmail(email);
  validarOnboardingId(onboardingId);
  const captura = d1Captura();
  const { id, token, expiraEm } = await criarClaim(captura, { emailConvidado, onboardingId, agora });
  if (captura.escritas.length !== 1) throw new Error('criarClaim() mudou: esperava uma única escrita.');
  const [{ sql, args }] = captura.escritas;
  return {
    id,
    token,
    email: emailConvidado,
    onboardingId,
    expiraEm,
    sql: sqlClaimGuardado(sqlLiteral(sql, args), onboardingId, agora),
    link: `${URL_APP}/claim#${token}`,
  };
}

export function comandoD1(base, sql, { remote = true } = {}) {
  return ['d1', 'execute', base, remote ? '--remote' : '--local', '--json', '--command', sql];
}

// `wrangler d1 execute --json` devolve [{ results: [...], success, meta }].
// Qualquer outra forma é falha fechada — incluindo `{ "error": … }` e
// `success: false`, seja qual for o exit code do wrangler: um preflight que
// não se consegue ler não passa, e uma escrita sem sucesso lido não imprime
// link nenhum.
export function linhasDe(saida) {
  return resultadosD1(saida)[0];
}

export function sqlOnboarding(onboardingId) {
  return 'SELECT json_extract(payload, \'$.respostas."onb.nome_loja"\') AS nome '
    + `FROM onboardings WHERE id = ${literal(validarOnboardingId(onboardingId))}`;
}

export function sqlClaimsDoOnboarding(onboardingId, agora) {
  const id = literal(validarOnboardingId(onboardingId));
  return 'SELECT '
    + "COALESCE(SUM(CASE WHEN estado = 'consumido' OR store_id IS NOT NULL THEN 1 ELSE 0 END), 0) AS usados, "
    + "COALESCE(SUM(CASE WHEN estado = 'pendente' AND store_id IS NULL "
    + `AND expira_em > ${literal(agora.toISOString())} THEN 1 ELSE 0 END), 0) AS pendentes `
    + `FROM claims WHERE onboarding_id = ${id}`;
}

// Expira os convites pendentes do onboarding: `consumirClaim()` trata
// expirado como inexistente. Não há estado «revogado» no schema — a
// expiração é o mecanismo que já existe.
export function sqlExpirarPendentes(onboardingId, agora) {
  const id = literal(validarOnboardingId(onboardingId));
  const instante = literal(agora.toISOString());
  return `UPDATE claims SET expira_em = ${instante} `
    + `WHERE onboarding_id = ${id} AND estado = 'pendente' AND store_id IS NULL `
    + `AND expira_em > ${instante} AND NOT EXISTS (`
    + `SELECT 1 FROM claims AS usado WHERE usado.onboarding_id = ${id} `
    + "AND (usado.estado = 'consumido' OR usado.store_id IS NOT NULL)) RETURNING id";
}

function lojaDoOnboarding(executar, onboardingId, { remote }) {
  const [linha] = linhasDe(executar(comandoD1(BASE_INTAKE, sqlOnboarding(onboardingId), { remote })));
  if (!linha) throw new Error(`O onboarding ${onboardingId} não existe na INTAKE D1.`);
  const nome = typeof linha.nome === 'string' ? linha.nome.trim() : '';
  if (!nome) {
    throw new Error(
      `O onboarding ${onboardingId} não tem onb.nome_loja: o claim seria consumido e a loja recusada.`,
    );
  }
  try {
    return { nome, slug: confirmarSlug(nome) };
  } catch {
    throw new Error(`O nome «${nome}» não dá um nome técnico de loja utilizável.`);
  }
}

// `executar` recebe argv do wrangler (sem o 'wrangler' em si), devolve o
// stdout e lança em caso de falha. Injetável: os testes correm-no contra as
// D1 em memória, sem wrangler nem Cloudflare.
export async function emitirConvite({
  email, onboardingId, remote = true, substituirPendentes = false, executar, agora = new Date(),
}) {
  const convite = await prepararConvite({ email, onboardingId, agora });
  const loja = lojaDoOnboarding(executar, onboardingId, { remote });

  const [claims] = linhasDe(executar(comandoD1(
    BASE_APP, sqlClaimsDoOnboarding(onboardingId, agora), { remote },
  )));
  if (Number(claims?.usados ?? 0) > 0) {
    throw new Error(
      `O onboarding ${onboardingId} já foi usado por um convite (loja criada ou em criação). `
      + 'Um convite novo criava uma segunda loja — nada foi emitido.',
    );
  }
  const pendentes = Number(claims?.pendentes ?? 0);
  if (pendentes > 0 && !substituirPendentes) {
    throw new Error(
      `Já há ${pendentes} convite(s) pendente(s) deste onboarding. Dois links usados davam duas `
      + 'lojas; para invalidar o(s) anterior(es) e emitir um novo, repete com --substituir-pendentes.',
    );
  }
  // O Wrangler envia as duas statements de um --command ao endpoint D1 como
  // um batch transacional. A guarda do INSERT é ainda a proteção decisiva se
  // o preflight ficou desatualizado antes deste comando.
  const sql = substituirPendentes
    ? `${sqlExpirarPendentes(onboardingId, agora)}; ${convite.sql}`
    : convite.sql;
  const resultados = resultadosD1(
    executar(comandoD1(BASE_APP, sql, { remote })), substituirPendentes ? 2 : 1,
  );
  const inseridos = resultados.at(-1);
  confirmarInsertD1(inseridos, convite.id);
  return { ...convite, loja, substituidos: substituirPendentes ? resultados[0].length : 0 };
}

function lerArgumentos(argv) {
  const opcoes = { email: null, onboardingId: null, remote: true, substituirPendentes: false };
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--email') opcoes.email = argv[++i];
    else if (argv[i] === '--onboarding') opcoes.onboardingId = argv[++i];
    else if (argv[i] === '--remote') opcoes.remote = true;
    else if (argv[i] === '--local') opcoes.remote = false;
    else if (argv[i] === '--substituir-pendentes') opcoes.substituirPendentes = true;
    else throw new Error(`Argumento desconhecido: '${argv[i]}'.`);
  }
  return opcoes;
}

async function main() {
  const opcoes = lerArgumentos(process.argv.slice(2));
  if (!opcoes.email || !opcoes.onboardingId) {
    console.error('Uso: node scripts/emitir-convite.mjs --email <email> --onboarding <id> '
      + '[--local|--remote] [--substituir-pendentes]');
    process.exit(1);
  }
  const convite = await emitirConvite({ ...opcoes, executar: executarWrangler });
  console.log(`Convite ${convite.id} emitido para ${convite.email}.`);
  console.log(`Loja: «${convite.loja.nome}» (slug previsto ${convite.loja.slug}); `
    + `onboarding ${convite.onboardingId}; expira em ${convite.expiraEm.toISOString()}.`);
  if (convite.substituidos > 0) {
    console.log(`${convite.substituidos} convite(s) pendente(s) anterior(es) expirado(s).`);
  }
  console.log('');
  console.log('Link do convite — mostrado UMA única vez. Abre-o num browser e entra no');
  console.log(`Access com ${convite.email}. Não o copies para chat, ticket nem notas.`);
  console.log('');
  console.log(convite.link);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((falha) => {
    console.error(`Falhou a emissão do convite: ${falha.message}`);
    console.error('Nada foi apresentado de propósito: sem INSERT confirmado,');
    console.error('nenhum link sai da memória deste processo.');
    process.exit(1);
  });
}
