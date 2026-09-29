// Envelope encryption (§3.13): DEK por loja, KEK versionada, aad = store_id.
// O teste que interessa é o que prova que o acesso indevido falha.

import assert from 'node:assert/strict';
import test from 'node:test';

import {
  ErroCifra, cifrar, decifrar, guardarCredencial, keksDeSegredo,
  lerCredencial, reenvelopar, revogarCredencial,
} from '../src/cifra.js';
import { d1Memoria } from './d1-memoria.js';
import { criarLoja, keystoreTeste } from './helpers.js';

const SEGREDO = 'refresh-token-super-secreto-da-loja-xyz';

async function cenario(versoes = [1]) {
  const db = d1Memoria();
  await criarLoja(db, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  await criarLoja(db, { id: 'loja-b', slug: 'loja-b', nome: 'Loja B' });
  const mapa = keystoreTeste(versoes);
  return { db, keystore: keksDeSegredo(JSON.stringify(mapa)), mapa };
}

test('roundtrip: guarda cifrado, lê em claro no caminho autorizado', async () => {
  const { db, keystore } = await cenario();
  await guardarCredencial(db, keystore, { storeId: 'loja-a', provider: 'microsoft', valor: SEGREDO });
  assert.equal(await lerCredencial(db, keystore, 'loja-a', 'microsoft'), SEGREDO);
});

test('nenhuma credencial em plaintext na D1', async () => {
  const { db, keystore } = await cenario();
  await guardarCredencial(db, keystore, { storeId: 'loja-a', provider: 'microsoft', valor: SEGREDO });
  const linha = await db.prepare('SELECT * FROM store_credentials WHERE store_id = ?')
    .bind('loja-a').first();
  for (const [coluna, valor] of Object.entries(linha)) {
    assert.ok(!String(valor).includes(SEGREDO), `plaintext em ${coluna}`);
  }
});

test('aad = store_id: uma linha copiada da loja A para a loja B não desencripta', async () => {
  const { db, keystore } = await cenario();
  await guardarCredencial(db, keystore, { storeId: 'loja-a', provider: 'microsoft', valor: SEGREDO });

  // O ataque: copiar a linha da loja A trocando o store_id.
  await db.prepare(
    `INSERT INTO store_credentials
       (id, store_id, provider, ciphertext, iv, wrapped_dek, wrapped_dek_iv,
        kek_version, credential_revision, criado_em, atualizado_em)
     SELECT 'copia', 'loja-b', provider, ciphertext, iv, wrapped_dek, wrapped_dek_iv,
            kek_version, credential_revision, criado_em, atualizado_em
     FROM store_credentials WHERE store_id = 'loja-a'`,
  ).bind().run();

  await assert.rejects(lerCredencial(db, keystore, 'loja-b', 'microsoft'), ErroCifra);
  // E a loja A continua a ler a sua.
  assert.equal(await lerCredencial(db, keystore, 'loja-a', 'microsoft'), SEGREDO);
});

test('ciphertext adulterado não desencripta', async () => {
  const { db, keystore } = await cenario();
  await guardarCredencial(db, keystore, { storeId: 'loja-a', provider: 'microsoft', valor: SEGREDO });
  const linha = await db.prepare('SELECT ciphertext, iv FROM store_credentials WHERE store_id = ?')
    .bind('loja-a').first();
  const adulterado = linha.ciphertext.slice(0, -4) + 'AAAA';
  await assert.rejects(
    decifrar(new Uint8Array(32), 'loja-a', { ciphertext: adulterado, iv: linha.iv }),
  );
});

test('KEK errada não desenvelopa', async () => {
  const { db, keystore } = await cenario();
  await guardarCredencial(db, keystore, { storeId: 'loja-a', provider: 'microsoft', valor: SEGREDO });
  const outra = keksDeSegredo(JSON.stringify(keystoreTeste([1])));
  await assert.rejects(lerCredencial(db, outra, 'loja-a', 'microsoft'), ErroCifra);
});

test('rotação de KEK é re-wrap: a credencial não é tocada', async () => {
  const db = d1Memoria();
  await criarLoja(db, { id: 'loja-a', slug: 'loja-a', nome: 'Loja A' });
  const mapa = keystoreTeste([1]);
  const ks1 = keksDeSegredo(JSON.stringify(mapa));
  await guardarCredencial(db, ks1, { storeId: 'loja-a', provider: 'microsoft', valor: SEGREDO });
  const antes = await db.prepare('SELECT ciphertext, kek_version FROM store_credentials')
    .bind().first();
  assert.equal(antes.kek_version, 1);

  // Nova versão de KEK entra no keystore; re-wrap.
  const mapa2 = { ...mapa, ...keystoreTeste([2]) };
  const ks2 = keksDeSegredo(JSON.stringify(mapa2));
  assert.equal(ks2.versaoAtual, 2);
  assert.equal(await reenvelopar(db, ks2, 'loja-a', 'microsoft'), true);

  const depois = await db.prepare('SELECT ciphertext, kek_version FROM store_credentials')
    .bind().first();
  assert.equal(depois.kek_version, 2);
  assert.equal(depois.ciphertext, antes.ciphertext); // a credencial não foi tocada
  assert.equal(await lerCredencial(db, ks2, 'loja-a', 'microsoft'), SEGREDO);
  // Depois do re-wrap, a KEK velha sozinha já não chega.
  const ksSoV2 = keksDeSegredo(JSON.stringify({ 2: mapa2[2] }));
  assert.equal(await lerCredencial(db, ksSoV2, 'loja-a', 'microsoft'), SEGREDO);
});

test('reconnect substitui o ciphertext e incrementa credential_revision', async () => {
  const { db, keystore } = await cenario();
  await guardarCredencial(db, keystore, { storeId: 'loja-a', provider: 'microsoft', valor: SEGREDO });
  await guardarCredencial(db, keystore, { storeId: 'loja-a', provider: 'microsoft', valor: 'novo-valor' });
  const linha = await db.prepare(
    'SELECT credential_revision FROM store_credentials WHERE store_id = ? AND provider = ?',
  ).bind('loja-a', 'microsoft').first();
  assert.equal(linha.credential_revision, 2);
  assert.equal(await lerCredencial(db, keystore, 'loja-a', 'microsoft'), 'novo-valor');
});

test('revogar é apagar o ciphertext: a leitura seguinte falha', async () => {
  const { db, keystore } = await cenario();
  await guardarCredencial(db, keystore, { storeId: 'loja-a', provider: 'microsoft', valor: SEGREDO });
  assert.equal(await revogarCredencial(db, 'loja-a', 'microsoft'), true);
  assert.equal(await lerCredencial(db, keystore, 'loja-a', 'microsoft'), null);
});

test('a falha de desencriptação não revela internals', async () => {
  const erro = await decifrar(new Uint8Array(32), 'loja-a', {
    ciphertext: 'AAAA', iv: 'AAAA',
  }).catch((e) => e);
  assert.ok(erro instanceof ErroCifra);
  assert.equal(erro.message, 'Credencial ilegível.');
});

test('keystore inválido falha no arranque, não à primeira leitura', async () => {
  assert.throws(() => keksDeSegredo('não é json'), { estado: 500 });
  assert.throws(() => keksDeSegredo('{}'), { estado: 500 });
  assert.throws(() => keksDeSegredo(JSON.stringify({ 1: 'curta' })), { estado: 500 });
});
