// identity(request) sobre Cloudflare Access: o JWT é a prova, o header sozinho
// não chega. A autorização NÃO é daqui — é membership (autorizacao.test.js).

import assert from 'node:assert/strict';
import test from 'node:test';

import { espelharPerfil, identity } from '../src/identity.js';
import { d1Memoria } from './d1-memoria.js';
import { accessFalso, CONFIG_ACCESS, payloadAccess, pedidoAccess } from './helpers.js';

const config = (buscar) => ({ ...CONFIG_ACCESS, buscar });

test('JWT válido do Access prova a identidade', async () => {
  const { buscar, assinar } = await accessFalso();
  const jwt = await assinar(payloadAccess({ sub: 'user-1', email: 'Ana@Loja.example' }));
  const quem = await identity(pedidoAccess(jwt), config(buscar));
  assert.equal(quem.id, 'user-1');
  assert.equal(quem.email, 'ana@loja.example'); // normalizado
});

test('sem JWT não há identidade — 401', async () => {
  const { buscar } = await accessFalso();
  await assert.rejects(identity(pedidoAccess(null), config(buscar)), { estado: 401 });
});

test('JWT adulterado é rejeitado', async () => {
  const { buscar, assinar } = await accessFalso();
  const jwt = await assinar(payloadAccess({ email: 'ana@loja.example' }));
  const [h, p, s] = jwt.split('.');
  const outro = await assinar(payloadAccess({ email: 'intruso@example.com' }));
  const adulterado = `${h}.${outro.split('.')[1]}.${s}`;
  assert.notEqual(p, outro.split('.')[1]);
  await assert.rejects(identity(pedidoAccess(adulterado), config(buscar)), { estado: 401 });
});

test('audience errada é rejeitada', async () => {
  const { buscar, assinar } = await accessFalso();
  const jwt = await assinar(payloadAccess({ aud: 'aud-de-outra-app' }));
  await assert.rejects(identity(pedidoAccess(jwt), config(buscar)), { estado: 401 });
});

test('issuer de outra organização é rejeitado', async () => {
  const { buscar, assinar } = await accessFalso();
  const jwt = await assinar({ ...payloadAccess(), iss: 'https://outra.cloudflareaccess.com' });
  await assert.rejects(identity(pedidoAccess(jwt), config(buscar)), { estado: 401 });
});

test('JWT expirado é rejeitado', async () => {
  const { buscar, assinar } = await accessFalso();
  const jwt = await assinar(payloadAccess({ minutos: -5 }));
  await assert.rejects(identity(pedidoAccess(jwt), config(buscar)), { estado: 401 });
});

test('kid desconhecido é rejeitado', async () => {
  const { buscar, assinar } = await accessFalso();
  const jwt = await assinar(payloadAccess(), { kid: 'chave-que-nao-existe' });
  await assert.rejects(identity(pedidoAccess(jwt), config(buscar)), { estado: 401 });
});

test('espelharPerfil é idempotente e atualiza visto_em', async () => {
  const db = d1Memoria();
  const { buscar, assinar } = await accessFalso();
  const jwt = await assinar(payloadAccess({ sub: 'user-9', email: 'rui@loja.example' }));
  const quem = await identity(pedidoAccess(jwt), config(buscar));

  const t1 = new Date('2026-09-17T10:00:00Z');
  const t2 = new Date('2026-09-17T11:00:00Z');
  await espelharPerfil(db, quem, t1);
  await espelharPerfil(db, quem, t2);
  const { results } = await db.prepare('SELECT * FROM users').bind().all();
  assert.equal(results.length, 1);
  assert.equal(results[0].email, 'rui@loja.example');
  assert.equal(results[0].visto_em, t2.toISOString());
});
