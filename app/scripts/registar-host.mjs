#!/usr/bin/env node
// Registo operacional de um host de provisionamento (M2-A; decisão: script
// operacional, sem endpoint admin).
//
//   node scripts/registar-host.mjs --nome beta-1 --pool beta [--local|--remote]
//     [--permitir-pool-novo]   (só para um pool que não é o POOL_PADRAO)
//
// Regras de segurança cumpridas por construção:
//
//   - o HOST_TOKEN é gerado em memória (256 bits CSPRNG, o gerarTokenOpaco de
//     src/agente.js) e NUNCA aparece em argv, ficheiros temporários, logs ou
//     histórico de shell — a chamada ao wrangler leva apenas o hash SHA-256;
//   - o token em claro é impresso uma única vez, no stdout, e só DEPOIS de o
//     INSERT estar confirmado: um token órfão sem linha na base é pior do que
//     repetir o script;
//   - na APP D1 fica só o hash (tabela hosts, BETA-ARCHITECTURE §3.3). Quem
//     tem o hash não autentica nada.
//
// O token em claro vive no host, no ficheiro de ambiente da plataforma
// (bootstrap G2). Rodar o token = registar um hash novo (novo token) e apagar
// o antigo da base — operação manual e deliberada, fora deste script.
//
// O nome é ÚNICO na base (idx_hosts_nome, migration 0002): correr o script
// outra vez para o mesmo nome falha no INSERT — e como o token só é impresso
// depois do INSERT confirmado, uma repetição acidental nunca deixa um segundo
// host com o mesmo nome nem um token a funcionar sem linha na base.
//
// A migration 0002 tem de estar aplicada ANTES do primeiro registo (LOW-6):
// sem o índice único, um registo repetido não falharia no INSERT e o script
// imprimiria um token para um host duplicado. O preflight em registarHost()
// recusa o registo quando a constraint esperada ainda não está na base — não
// é um mecanismo de migrations, é só uma verificação de pré-condição.

import { pathToFileURL } from 'node:url';

import { gerarTokenOpaco, hashDeToken } from '../src/agente.js';
import { POOL_PADRAO } from '../src/provisioning.js';
// O output do d1 execute nunca contém o token: o SQL só transporta o hash.
import { confirmarInsertD1, executarWrangler, resultadosD1 } from './wrangler.mjs';

// Nome e pool entram num literal SQL (o wrangler d1 não aceita parâmetros),
// por isso o alfabeto é fechado: minúsculas, dígitos e hífenes. Nada de
// aspas, espaços ou pontuação = nada de injeção possível.
const IDENTIFICADOR_VALIDO = /^[a-z0-9][a-z0-9-]{0,62}$/;

// M2-D: os jobs só nascem no POOL_PADRAO (criarJobDeProvisionamento). Um
// host noutro pool autentica, faz polling e recebe 204 para sempre — uma
// gralha em --pool era um host «registado» que nunca trabalha, sem erro
// nenhum. Outro pool só com opt-in explícito (--permitir-pool-novo).
export async function prepararRegistoHost({
  nome, pool, permitirPoolNovo = false, agora = new Date(),
}) {
  if (!IDENTIFICADOR_VALIDO.test(nome ?? '')) {
    throw new Error(`Nome de host inválido: '${nome}'. Usa [a-z0-9-], ex.: beta-1.`);
  }
  if (!IDENTIFICADOR_VALIDO.test(pool ?? '')) {
    throw new Error(`Pool inválido: '${pool}'. Usa [a-z0-9-], ex.: beta.`);
  }
  if (pool !== POOL_PADRAO && !permitirPoolNovo) {
    throw new Error(
      `Pool '${pool}' não recebe jobs: o control plane só os cria no pool '${POOL_PADRAO}'. `
      + 'Se é mesmo um pool novo, repete com --permitir-pool-novo.',
    );
  }
  const id = crypto.randomUUID();
  const token = gerarTokenOpaco();
  const hash = await hashDeToken(token);
  const sql = 'INSERT INTO hosts (id, nome, pool, token_hash, criado_em) VALUES '
    + `('${id}', '${nome}', '${pool}', '${hash}', '${agora.toISOString()}') RETURNING id;`;
  return { id, nome, pool, token, hash, sql };
}

// O comando wrangler. Repara: o SQL leva o hash, nunca o token — e é o SQL
// inteiro que vai para argv, por isso o token não pode constar dele.
export function comandoWrangler(sql, { remote = true, base = 'mail-reply-assistant-app' } = {}) {
  return ['d1', 'execute', base, remote ? '--remote' : '--local', '--json', '--command', sql];
}

// A verificação de pré-condição (LOW-6): pergunta à base se o índice único da
// migration 0002 já lá está. A resposta JSON tem de conter exatamente a
// linha do índice, nunca apenas texto que o mencione.
export function comandoVerificacaoSchema({ remote = true, base = 'mail-reply-assistant-app' } = {}) {
  return comandoWrangler(
    "SELECT name FROM sqlite_master WHERE type = 'index' AND name = 'idx_hosts_nome'",
    { remote, base },
  );
}

function verificarSchema(executar, { remote }) {
  const [linhas] = resultadosD1(executar(comandoVerificacaoSchema({ remote })));
  if (linhas.length !== 1 || linhas[0]?.name !== 'idx_hosts_nome') {
    throw new Error(
      'A APP D1 ainda não tem idx_hosts_nome (migration 0002). Aplica as '
      + 'migrations antes de registar hosts — sem a unicidade de hosts.nome '
      + 'um registo repetido não falha e deixa um host duplicado.',
    );
  }
}

// `executar` recebe argv do wrangler (sem o 'wrangler' em si), devolve o
// stdout e lança em caso de falha. Injetável para os testes correrem sem
// wrangler nem Cloudflare.
export async function registarHost({
  nome, pool, permitirPoolNovo = false, remote = true, executar,
}) {
  const registo = await prepararRegistoHost({ nome, pool, permitirPoolNovo });
  verificarSchema(executar, { remote });
  const [linhas] = resultadosD1(executar(comandoWrangler(registo.sql, { remote })));
  confirmarInsertD1(linhas, registo.id);
  return registo;
}

function lerArgumentos(argv) {
  const opcoes = { nome: null, pool: null, remote: true, permitirPoolNovo: false };
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--nome') opcoes.nome = argv[++i];
    else if (argv[i] === '--pool') opcoes.pool = argv[++i];
    else if (argv[i] === '--remote') opcoes.remote = true;
    else if (argv[i] === '--local') opcoes.remote = false;
    else if (argv[i] === '--permitir-pool-novo') opcoes.permitirPoolNovo = true;
    else throw new Error(`Argumento desconhecido: '${argv[i]}'.`);
  }
  return opcoes;
}

async function main() {
  const { nome, pool, remote, permitirPoolNovo } = lerArgumentos(process.argv.slice(2));
  if (!nome || !pool) {
    console.error('Uso: node scripts/registar-host.mjs --nome <nome> --pool <pool> [--local|--remote] [--permitir-pool-novo]');
    process.exit(1);
  }
  const registo = await registarHost({
    nome, pool, permitirPoolNovo, remote, executar: executarWrangler,
  });
  console.log(`Host '${registo.nome}' registado no pool '${registo.pool}' (id ${registo.id}).`);
  console.log('');
  console.log('HOST_TOKEN — mostrado UMA única vez; guarda-o já no sítio de onde');
  console.log('o bootstrap do host o lê. Na base ficou só o hash SHA-256.');
  console.log('');
  console.log(registo.token);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((falha) => {
    console.error(`Falhou o registo do host: ${falha.message}`);
    console.error('HOST_TOKEN não apresentado: o INSERT não foi confirmado.');
    console.error('Se a linha foi gravada, segue a recuperação L7 do runbook antes de repetir.');
    process.exit(1);
  });
}
