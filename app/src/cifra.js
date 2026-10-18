// Envelope encryption das credenciais dos lojistas (BETA-ARCHITECTURE.md
// §3.13). AES-256-GCM via Web Crypto — corre igual no Worker e no Node dos
// testes.
//
//   DEK         uma por loja, gerada com crypto.getRandomValues
//   ciphertext  = AES-GCM(DEK, credencial, iv,  aad = store_id)
//   wrapped_dek = AES-GCM(KEK_v, DEK,     iv2,  aad = store_id)
//   KEK         Workers Secret, versionada (kek_version na linha)
//
// O `aad = store_id` é o controlo de isolamento: uma linha copiada da loja A
// para a loja B NÃO desencripta. Rotação de KEK é re-wrap dos DEKs, sem tocar
// nas credenciais. Nenhuma função deste módulo escreve o valor em claro em
// lado nenhum — quem chama lerCredencial recebe uma string e é responsável
// por a não deixar fugir para logs, audit ou respostas.

import { ErroHttp } from './http.js';

const bytesParaB64 = (bytes) => btoa(String.fromCharCode(...bytes));
const b64ParaBytes = (b64) => Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));

export class ErroCifra extends Error {
  constructor() {
    // Mensagem curta e fixa, de propósito: nada de internals de cifra em erro.
    super('Credencial ilegível.');
  }
}

export function gerarDEK() {
  return crypto.getRandomValues(new Uint8Array(32));
}

async function importarAes(bytes) {
  return crypto.subtle.importKey('raw', bytes, 'AES-GCM', false, ['encrypt', 'decrypt']);
}

async function aesGcm(chaveBytes, aad) {
  const chave = await importarAes(chaveBytes);
  return { chave, dadosAdicionais: new TextEncoder().encode(aad) };
}

// Cifra texto com a DEK da loja. Devolve { ciphertext, iv } em base64.
export async function cifrar(dek, aad, textoClaro) {
  const { chave, dadosAdicionais } = await aesGcm(dek, aad);
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const ct = new Uint8Array(await crypto.subtle.encrypt(
    { name: 'AES-GCM', iv, additionalData: dadosAdicionais },
    chave,
    new TextEncoder().encode(textoClaro),
  ));
  return { ciphertext: bytesParaB64(ct), iv: bytesParaB64(iv) };
}

// Decifra. Qualquer falha — chave errada, AAD errado, ciphertext adulterado —
// é a mesma ErroCifra, sem detalhe.
export async function decifrar(dek, aad, { ciphertext, iv }) {
  const { chave, dadosAdicionais } = await aesGcm(dek, aad);
  try {
    const claro = await crypto.subtle.decrypt(
      { name: 'AES-GCM', iv: b64ParaBytes(iv), additionalData: dadosAdicionais },
      chave,
      b64ParaBytes(ciphertext),
    );
    return new TextDecoder().decode(claro);
  } catch {
    throw new ErroCifra();
  }
}

// Envelopa a DEK com a KEK da versão atual. AAD = store_id, como na cifra da
// credencial: a DEK envelopada também não atravessa lojas.
export async function enveloparDEK(kek, storeId, dek) {
  return cifrar(kek, storeId, bytesParaB64(dek));
}

export async function desenveloparDEK(kek, storeId, { ciphertext, iv }) {
  return b64ParaBytes(await decifrar(kek, storeId, { ciphertext, iv }));
}

// Lê o mapa de KEKs do secret da plataforma: JSON {"1": "<b64>", "2": ...}.
// A versão atual é a mais alta. Valida que cada chave tem 32 bytes — uma KEK
// mal colada falha aqui, no arranque, e não à primeira desencriptação.
export function keksDeSegredo(segredoJson) {
  let parsed;
  try {
    parsed = JSON.parse(segredoJson);
  } catch {
    throw new ErroHttp(500, 'Keystore de credenciais inválido.');
  }
  const keks = new Map();
  for (const [versao, b64] of Object.entries(parsed)) {
    const numero = Number(versao);
    let bytes;
    try {
      bytes = b64ParaBytes(b64);
    } catch {
      throw new ErroHttp(500, 'Keystore de credenciais inválido.');
    }
    if (!Number.isInteger(numero) || numero < 1 || bytes.length !== 32) {
      throw new ErroHttp(500, 'Keystore de credenciais inválido.');
    }
    keks.set(numero, bytes);
  }
  if (keks.size === 0) throw new ErroHttp(500, 'Keystore de credenciais vazio.');
  return { keks, versaoAtual: Math.max(...keks.keys()) };
}

function kek(keystore, versao) {
  const chave = keystore.keks.get(versao);
  if (!chave) throw new ErroCifra();
  return chave;
}

const ATUALIZAR_CREDENCIAL = `ON CONFLICT(store_id, provider) DO UPDATE SET
       ciphertext = excluded.ciphertext,
       iv = excluded.iv,
       wrapped_dek = excluded.wrapped_dek,
       wrapped_dek_iv = excluded.wrapped_dek_iv,
       kek_version = excluded.kek_version,
       credential_revision = store_credentials.credential_revision + 1,
       atualizado_em = excluded.atualizado_em`;

// A statement de escrita da credencial, para quem a quer num `db.batch` com
// outras escritas (o callback Shopify, MRA-04). O ÚNICO sítio com o SQL de
// store_credentials: a cifra é feita aqui, a escrita só acontece ao `run()`.
// Com `guarda` (fragmento SQL booleano + `guardaArgs`) o upsert é condicional —
// `INSERT … SELECT … WHERE <guarda>`, como registoStatement em audit.js — e com
// a guarda falsa não escreve nada (changes = 0).
export async function credencialStatement(db, keystore, {
  storeId, provider, valor, agora = new Date(), guarda = null, guardaArgs = [],
}) {
  const dek = gerarDEK();
  const { ciphertext, iv } = await cifrar(dek, storeId, valor);
  const envelopada = await enveloparDEK(kek(keystore, keystore.versaoAtual), storeId, dek);
  const iso = agora.toISOString();
  const valores = [crypto.randomUUID(), storeId, provider, ciphertext, iv, envelopada.ciphertext,
    envelopada.iv, keystore.versaoAtual];
  const colunas = `(id, store_id, provider, ciphertext, iv, wrapped_dek, wrapped_dek_iv,
        kek_version, credential_revision, criado_em, atualizado_em)`;
  if (guarda) {
    return db.prepare(
      `INSERT INTO store_credentials ${colunas}
     SELECT ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?
     WHERE ${guarda}
     ${ATUALIZAR_CREDENCIAL}`,
    ).bind(...valores, iso, iso, ...guardaArgs);
  }
  return db.prepare(
    `INSERT INTO store_credentials ${colunas}
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
     ${ATUALIZAR_CREDENCIAL}`,
  ).bind(...valores, iso, iso);
}

// Guarda (ou substitui) a credencial de uma loja. Um único escritor: o
// reconnect substitui o ciphertext e incrementa credential_revision. Devolve
// só metadata — nunca o valor.
export async function guardarCredencial(db, keystore, { storeId, provider, valor, agora = new Date() }) {
  const statement = await credencialStatement(db, keystore, { storeId, provider, valor, agora });
  await statement.run();
  return { provider, kekVersion: keystore.versaoAtual };
}

// Lê a credencial de uma loja. Devolve null se não existir. O valor devolvido
// destina-se à troca OAuth ou à entrega de curta duração ao runtime — nunca a
// uma resposta de browser, a um log ou ao audit_log.
export async function lerCredencial(db, keystore, storeId, provider) {
  return (await lerCredencialVersionada(db, keystore, storeId, provider))?.valor ?? null;
}

// A mesma leitura, com a identidade da versão guardada num só SELECT: o `id`
// muda num DELETE + INSERT e o `credential_revision` num upsert, por isso o par
// identifica a credencial lida (os webhooks Shopify, MRA-05-2, guardam o batch
// de escrita com ele). Devolve null ou { valor, id, revisao }; o mesmo cuidado
// com o valor que em lerCredencial.
export async function lerCredencialVersionada(db, keystore, storeId, provider) {
  const linha = await db.prepare(
    `SELECT id, credential_revision, ciphertext, iv, wrapped_dek, wrapped_dek_iv, kek_version
     FROM store_credentials WHERE store_id = ? AND provider = ?`,
  ).bind(storeId, provider).first();
  if (!linha) return null;
  const dek = await desenveloparDEK(kek(keystore, linha.kek_version), storeId, {
    ciphertext: linha.wrapped_dek, iv: linha.wrapped_dek_iv,
  });
  const valor = await decifrar(dek, storeId, { ciphertext: linha.ciphertext, iv: linha.iv });
  return { valor, id: linha.id, revisao: linha.credential_revision };
}

// Rotação de KEK: re-wrap da DEK com a versão atual, sem tocar na credencial.
export async function reenvelopar(db, keystore, storeId, provider, agora = new Date()) {
  const linha = await db.prepare(
    `SELECT wrapped_dek, wrapped_dek_iv, kek_version
     FROM store_credentials WHERE store_id = ? AND provider = ?`,
  ).bind(storeId, provider).first();
  if (!linha) return false;
  const dek = await desenveloparDEK(kek(keystore, linha.kek_version), storeId, {
    ciphertext: linha.wrapped_dek, iv: linha.wrapped_dek_iv,
  });
  const nova = await enveloparDEK(kek(keystore, keystore.versaoAtual), storeId, dek);
  await db.prepare(
    `UPDATE store_credentials
     SET wrapped_dek = ?, wrapped_dek_iv = ?, kek_version = ?, atualizado_em = ?
     WHERE store_id = ? AND provider = ?`,
  ).bind(nova.ciphertext, nova.iv, keystore.versaoAtual, agora.toISOString(), storeId, provider).run();
  return true;
}

// A statement de revogação, para quem a quer num `db.batch` com outras escritas
// (os webhooks Shopify, MRA-05). Com `guarda` (fragmento SQL booleano +
// `guardaArgs`) o DELETE é condicional e, com a guarda falsa, não apaga nada.
export function revogacaoStatement(db, { storeId, provider, guarda = null, guardaArgs = [] }) {
  return db.prepare(
    `DELETE FROM store_credentials WHERE store_id = ? AND provider = ?${guarda ? ` AND ${guarda}` : ''}`,
  ).bind(storeId, provider, ...guardaArgs);
}

// Revogação (§3.13): apagar o ciphertext; a próxima entrega falha.
export async function revogarCredencial(db, storeId, provider) {
  const resultado = await revogacaoStatement(db, { storeId, provider }).run();
  return resultado.meta.changes > 0;
}
