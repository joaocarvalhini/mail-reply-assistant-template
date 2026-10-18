// Envelope encryption (§3.13): DEK por loja, KEK versionada, aad = store_id.
// O teste que interessa é o que prova que o acesso indevido falha.

import assert from 'node:assert/strict';
import test from 'node:test';

import {
  ErroCifra, cifrar, credencialStatement, decifrar, guardarCredencial, keksDeSegredo,
  lerCredencial, lerCredencialVersionada, reenvelopar, revogarCredencial,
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

// ── credencialStatement (MRA-04): o upsert da credencial, para um db.batch ────

const contarCredenciais = async (db) =>
  (await db.prepare('SELECT COUNT(*) AS n FROM store_credentials').first()).n;

test('credencialStatement sem guarda só escreve ao run(), e é o mesmo upsert de guardarCredencial', async () => {
  const { db, keystore } = await cenario();
  const statement = await credencialStatement(db, keystore, {
    storeId: 'loja-a', provider: 'shopify', valor: SEGREDO,
  });
  assert.equal(await contarCredenciais(db), 0); // construir não escreve
  const { meta } = await statement.run();
  assert.equal(meta.changes, 1);
  assert.equal(await lerCredencial(db, keystore, 'loja-a', 'shopify'), SEGREDO);

  const segunda = await credencialStatement(db, keystore, {
    storeId: 'loja-a', provider: 'shopify', valor: 'novo-valor',
  });
  await segunda.run();
  const linha = await db.prepare('SELECT credential_revision FROM store_credentials').first();
  assert.equal(linha.credential_revision, 2);
  assert.equal(await lerCredencial(db, keystore, 'loja-a', 'shopify'), 'novo-valor');
});

test('credencialStatement com guarda falsa não escreve nada, nem num reconnect', async () => {
  const { db, keystore } = await cenario();
  const falsa = await credencialStatement(db, keystore, {
    storeId: 'loja-a', provider: 'shopify', valor: SEGREDO, guarda: '? = ?', guardaArgs: [1, 2],
  });
  assert.equal((await falsa.run()).meta.changes, 0);
  assert.equal(await contarCredenciais(db), 0);

  // Com uma credencial já guardada, a guarda falsa deixa-a byte a byte igual.
  await guardarCredencial(db, keystore, { storeId: 'loja-a', provider: 'shopify', valor: 'original' });
  const antes = await db.prepare('SELECT * FROM store_credentials').first();
  const outra = await credencialStatement(db, keystore, {
    storeId: 'loja-a', provider: 'shopify', valor: 'substituto', guarda: '? = ?', guardaArgs: [1, 2],
  });
  assert.equal((await outra.run()).meta.changes, 0);
  assert.deepEqual({ ...(await db.prepare('SELECT * FROM store_credentials').first()) }, { ...antes });
  assert.equal(await lerCredencial(db, keystore, 'loja-a', 'shopify'), 'original');
});

test('credencialStatement com guarda verdadeira escreve, e o reconnect sobe credential_revision', async () => {
  const { db, keystore } = await cenario();
  const guardada = (valor) => credencialStatement(db, keystore, {
    storeId: 'loja-a', provider: 'shopify', valor, guarda: '? = ?', guardaArgs: [1, 1],
  });
  assert.equal((await (await guardada(SEGREDO)).run()).meta.changes, 1);
  assert.equal(await lerCredencial(db, keystore, 'loja-a', 'shopify'), SEGREDO);
  assert.equal((await (await guardada('novo-valor')).run()).meta.changes, 1);
  const linha = await db.prepare('SELECT credential_revision FROM store_credentials').first();
  assert.equal(linha.credential_revision, 2);
  assert.equal(await lerCredencial(db, keystore, 'loja-a', 'shopify'), 'novo-valor');
});

test('credencialStatement num batch: com a guarda falsa o batch não deixa rasto', async () => {
  const { db, keystore } = await cenario();
  const falsa = await credencialStatement(db, keystore, {
    storeId: 'loja-a', provider: 'shopify', valor: SEGREDO, guarda: '? = ?', guardaArgs: [1, 2],
  });
  const [resultado] = await db.batch([falsa]);
  assert.equal(resultado.meta.changes, 0);
  assert.equal(await contarCredenciais(db), 0);
});

// ── lerCredencialVersionada (MRA-05-2): o valor e a identidade da versão guardada ──

test('lerCredencialVersionada: null sem credencial; lerCredencial continua igual', async () => {
  const { db, keystore } = await cenario();
  assert.equal(await lerCredencialVersionada(db, keystore, 'loja-a', 'shopify'), null);
  assert.equal(await lerCredencial(db, keystore, 'loja-a', 'shopify'), null);
  await guardarCredencial(db, keystore, { storeId: 'loja-a', provider: 'shopify', valor: SEGREDO });
  const lida = await lerCredencialVersionada(db, keystore, 'loja-a', 'shopify');
  assert.equal(lida.valor, SEGREDO);
  assert.equal(await lerCredencial(db, keystore, 'loja-a', 'shopify'), SEGREDO);
  const linha = await db.prepare('SELECT id, credential_revision FROM store_credentials').first();
  assert.deepEqual({ id: lida.id, revisao: lida.revisao }, {
    id: linha.id, revisao: linha.credential_revision,
  });
  assert.equal(lida.revisao, 1);
  // Outra loja e outro provider não a veem.
  assert.equal(await lerCredencialVersionada(db, keystore, 'loja-b', 'shopify'), null);
  assert.equal(await lerCredencialVersionada(db, keystore, 'loja-a', 'microsoft'), null);
});

test('lerCredencialVersionada: o upsert sobe a revisão e mantém o id; DELETE + INSERT dá um id novo', async () => {
  const { db, keystore } = await cenario();
  await guardarCredencial(db, keystore, { storeId: 'loja-a', provider: 'shopify', valor: 'v1' });
  const primeira = await lerCredencialVersionada(db, keystore, 'loja-a', 'shopify');
  await guardarCredencial(db, keystore, { storeId: 'loja-a', provider: 'shopify', valor: 'v2' });
  const upsert = await lerCredencialVersionada(db, keystore, 'loja-a', 'shopify');
  assert.equal(upsert.valor, 'v2');
  assert.equal(upsert.id, primeira.id);
  assert.equal(upsert.revisao, primeira.revisao + 1);

  await revogarCredencial(db, 'loja-a', 'shopify');
  await guardarCredencial(db, keystore, { storeId: 'loja-a', provider: 'shopify', valor: 'v3' });
  const recriada = await lerCredencialVersionada(db, keystore, 'loja-a', 'shopify');
  assert.equal(recriada.valor, 'v3');
  assert.notEqual(recriada.id, primeira.id);
  assert.equal(recriada.revisao, 1);
});

test('lerCredencialVersionada falha como lerCredencial: KEK errada é ErroCifra', async () => {
  const { db, keystore } = await cenario();
  await guardarCredencial(db, keystore, { storeId: 'loja-a', provider: 'shopify', valor: SEGREDO });
  const outra = keksDeSegredo(JSON.stringify(keystoreTeste([1])));
  await assert.rejects(lerCredencialVersionada(db, outra, 'loja-a', 'shopify'), ErroCifra);
});

test('keystore inválido falha no arranque, não à primeira leitura', async () => {
  assert.throws(() => keksDeSegredo('não é json'), { estado: 500 });
  assert.throws(() => keksDeSegredo('{}'), { estado: 500 });
  assert.throws(() => keksDeSegredo(JSON.stringify({ 1: 'curta' })), { estado: 500 });
});
