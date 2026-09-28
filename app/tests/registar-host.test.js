// M2-A — registo operacional de hosts (scripts/registar-host.mjs):
//
//   - o HOST_TOKEN é CSPRNG de 256 bits e tem a forma canónica base64url;
//   - o SQL que vai para o wrangler leva o hash SHA-256 e NUNCA o token —
//     argv de processo, logs e histórico de shell ficam limpos;
//   - se o INSERT falhar, o token não é devolvido nem apresentado.

import assert from 'node:assert/strict';
import test from 'node:test';

import { hashDeToken } from '../src/agente.js';
import {
  comandoVerificacaoSchema, comandoWrangler, prepararRegistoHost, registarHost,
} from '../scripts/registar-host.mjs';
import { comandoNpx } from '../scripts/wrangler.mjs';
import { POOL_PADRAO } from '../src/provisioning.js';

// O mock do wrangler: o preflight (LOW-6) é a primeira chamada e tem de
// «ver» o índice na base; o INSERT é a segunda.
const wranglerFalso = (argvVistos, { schemaPresente = true } = {}) => (argv) => {
  argvVistos.push(argv);
  if (argv[argv.length - 1].includes('idx_hosts_nome')) {
    return JSON.stringify([{ results: schemaPresente ? [{ name: 'idx_hosts_nome' }] : [], success: true }]);
  }
  const id = /VALUES \('([^']+)'/.exec(argv.at(-1))?.[1];
  return JSON.stringify([{ results: [{ id }], success: true }]);
};

test('o token é opaco, de 256 bits e em base64url canónico', async () => {
  const a = await prepararRegistoHost({ nome: 'beta-1', pool: 'beta' });
  const b = await prepararRegistoHost({ nome: 'beta-1', pool: 'beta' });
  assert.match(a.token, /^[A-Za-z0-9_-]{43}$/);
  assert.notEqual(a.token, b.token);
  assert.equal(a.hash, await hashDeToken(a.token));
});

test('o SQL leva id, nome, pool e hash — e nunca o token', async () => {
  const registo = await prepararRegistoHost({ nome: 'beta-1', pool: 'beta' });
  assert.ok(registo.sql.includes(registo.hash));
  assert.ok(registo.sql.includes(registo.id));
  assert.ok(registo.sql.includes("'beta-1'"));
  assert.ok(!registo.sql.includes(registo.token));
});

test('nome e pool com caracteres fora do alfabeto são recusados', async () => {
  for (const mau of ["o'hara", '../etc', 'com espaço', 'com_$inal', '']) {
    await assert.rejects(prepararRegistoHost({ nome: mau, pool: 'beta' }));
    await assert.rejects(prepararRegistoHost({ nome: 'beta-1', pool: mau }));
  }
});

test('o comando wrangler leva só o hash — o token nunca entra em argv', async () => {
  const argvVistos = [];
  const registo = await registarHost({
    nome: 'beta-1', pool: 'beta', executar: wranglerFalso(argvVistos),
  });
  // LOW-6: preflight do schema primeiro, INSERT depois.
  assert.equal(argvVistos.length, 2);
  const preflight = argvVistos[0].join(' ');
  assert.ok(preflight.includes('idx_hosts_nome'));
  const argv = argvVistos[1].join(' ');
  assert.ok(argv.includes(registo.hash));
  assert.ok(!argv.includes(registo.token));
  assert.ok(argv.includes('--remote'));
  assert.ok(argv.includes('--json'));
});

test('LOW-6: sem o índice único na base o registo é recusado antes do INSERT', async () => {
  const argvVistos = [];
  await assert.rejects(
    registarHost({
      nome: 'beta-1', pool: 'beta', executar: wranglerFalso(argvVistos, { schemaPresente: false }),
    }),
    /idx_hosts_nome/,
  );
  // Só o preflight correu: nenhum INSERT foi tentado e nenhum token saiu.
  assert.equal(argvVistos.length, 1);
  assert.ok(argvVistos[0][argvVistos[0].length - 1].includes('idx_hosts_nome'));
});

test('comandoVerificacaoSchema pergunta pelo índice da migration 0002', () => {
  const argv = comandoVerificacaoSchema();
  assert.deepEqual(argv.slice(0, 3), ['d1', 'execute', 'mail-reply-assistant-app']);
  assert.ok(argv.includes('--remote'));
  assert.ok(argv[argv.length - 1].includes('idx_hosts_nome'));
});

test('--local troca a flag; a base é a APP D1', async () => {
  const argvVistos = [];
  await registarHost({
    nome: 'beta-1', pool: 'beta', remote: false, executar: wranglerFalso(argvVistos),
  });
  for (const argv of argvVistos) {
    assert.deepEqual(argv.slice(0, 3), ['d1', 'execute', 'mail-reply-assistant-app']);
    assert.ok(argv.includes('--local'));
    assert.ok(!argv.includes('--remote'));
  }
});

test('se o INSERT falhar, o token não é devolvido', async () => {
  await assert.rejects(
    registarHost({
      nome: 'beta-1', pool: 'beta',
      executar: (argv) => {
        if (argv[argv.length - 1].includes('idx_hosts_nome')) {
          return JSON.stringify([{ results: [{ name: 'idx_hosts_nome' }], success: true }]);
        }
        throw new Error('wrangler falhou');
      },
    }),
    /wrangler falhou/,
  );
});

test('M2-D: um pool que não recebe jobs é recusado antes de qualquer wrangler', async () => {
  const argvVistos = [];
  // `bta` é a gralha típica: sem a guarda, o host ficava registado e a
  // receber 204 para sempre.
  await assert.rejects(
    registarHost({ nome: 'beta-1', pool: 'bta', executar: wranglerFalso(argvVistos) }),
    /Pool 'bta' não recebe jobs.*'beta'.*--permitir-pool-novo/,
  );
  assert.equal(argvVistos.length, 0);
});

test('M2-D: outro pool só com opt-in explícito; o pool beta é o dos jobs', async () => {
  assert.equal(POOL_PADRAO, 'beta');
  const argvVistos = [];
  const registo = await registarHost({
    nome: 'ensaio-1', pool: 'ensaio', permitirPoolNovo: true, executar: wranglerFalso(argvVistos),
  });
  assert.equal(registo.pool, 'ensaio');
  assert.ok(argvVistos[1].join(' ').includes("'ensaio'"));
});

test('Windows: o wrangler corre pelo npx-cli.js do Node, nunca por npx.cmd sem shell', () => {
  // npx.cmd sem shell falha com EINVAL desde o Node 18.20.2/20.12.2; com
  // shell, o SQL do argv passava pelo cmd.exe.
  const windows = comandoNpx({
    plataforma: 'win32', node: 'C:\\nodejs\\node.exe', existe: () => true,
  });
  assert.equal(windows.programa, 'C:\\nodejs\\node.exe');
  assert.match(windows.prefixo[0], /node_modules[\\/]npm[\\/]bin[\\/]npx-cli\.js$/);
  assert.equal(windows.prefixo[1], 'wrangler');
  assert.deepEqual(comandoNpx({ plataforma: 'linux' }), { programa: 'npx', prefixo: ['wrangler'] });
  assert.throws(
    () => comandoNpx({ plataforma: 'win32', node: 'C:\\x\\node.exe', existe: () => false }),
    /npx-cli\.js não encontrado/,
  );
});

test('comandoWrangler é puro e deterministico', () => {
  assert.deepEqual(
    comandoWrangler('SQL'),
    ['d1', 'execute', 'mail-reply-assistant-app', '--remote', '--json', '--command', 'SQL'],
  );
});

test('stdout de erro com exit 0 nunca confirma índice nem INSERT', async () => {
  const indiceValido = JSON.stringify([{ results: [{ name: 'idx_hosts_nome' }], success: true }]);
  for (const erroDeSchema of [
    '{"error":"idx_hosts_nome missing"}',
    '[{"results":[{"name":"idx_hosts_nome"}],"success":false}]',
  ]) {
    await assert.rejects(registarHost({
      nome: 'beta-1', pool: 'beta', executar: () => erroDeSchema,
    }));
  }
  for (const erroDeInsert of [
    '{"error":"SQL failed"}',
    '[{"results":[],"success":false}]',
    '[{"results":[],"success":true,"meta":{"changes":0}}]',
    '[{"results":[{"id":"errado"}],"success":true}]',
  ]) {
    await assert.rejects(registarHost({
      nome: 'beta-1', pool: 'beta', executar: (argv) =>
        argv.at(-1).includes('idx_hosts_nome') ? indiceValido : erroDeInsert,
    }));
  }
});
