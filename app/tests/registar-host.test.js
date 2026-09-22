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

// O mock do wrangler: o preflight (LOW-6) é a primeira chamada e tem de
// «ver» o índice na base; o INSERT é a segunda.
const wranglerFalso = (argvVistos, { schemaPresente = true } = {}) => (argv) => {
  argvVistos.push(argv);
  if (argv[argv.length - 1].includes('idx_hosts_nome')) {
    return schemaPresente ? 'idx_hosts_nome' : '';
  }
  return '';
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
        if (argv[argv.length - 1].includes('idx_hosts_nome')) return 'idx_hosts_nome';
        throw new Error('wrangler falhou');
      },
    }),
    /wrangler falhou/,
  );
});

test('comandoWrangler é puro e deterministico', () => {
  assert.deepEqual(
    comandoWrangler('SQL'),
    ['d1', 'execute', 'mail-reply-assistant-app', '--remote', '--command', 'SQL'],
  );
});
