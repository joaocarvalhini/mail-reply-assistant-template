// Ajuda contextual (§11.2): formato versionado, validação, e os dois testes
// de paridade — todo o par (provider, step) declarado tem ficheiro; todo o
// código de erro sanitizado da API tem entrada em known_errors.

import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

import { PARES_SETUP, problemasDeAjuda, problemasDeCobertura } from '../src/ajuda.js';
import { ERROS_SANITIZADOS } from '../src/erros.js';

const RAIZ_APP = dirname(dirname(fileURLToPath(import.meta.url)));
const PASTA_SETUP = join(RAIZ_APP, 'content', 'setup');

function documentosEmDisco() {
  const documentos = new Map();
  for (const provider of readdirSync(PASTA_SETUP)) {
    for (const ficheiro of readdirSync(join(PASTA_SETUP, provider))) {
      const step = ficheiro.replace(/\.json$/, '');
      documentos.set(`${provider}/${step}`,
        JSON.parse(readFileSync(join(PASTA_SETUP, provider, ficheiro), 'utf8')));
    }
  }
  return documentos;
}

test('todo o par (provider, step) declarado tem ficheiro válido', () => {
  for (const { provider, step } of PARES_SETUP) {
    const caminho = join(PASTA_SETUP, provider, `${step}.json`);
    assert.ok(existsSync(caminho), `falta ${caminho}`);
    const doc = JSON.parse(readFileSync(caminho, 'utf8'));
    assert.deepEqual(problemasDeAjuda(doc, { provider, step }), []);
  }
});

test('não há ficheiros de ajuda sem par declarado', () => {
  const declarados = new Set(PARES_SETUP.map(({ provider, step }) => `${provider}/${step}`));
  for (const chave of documentosEmDisco().keys()) {
    assert.ok(declarados.has(chave), `ficheiro sem par declarado: ${chave}`);
  }
});

test('cobertura de erros sanitizados na ajuda', () => {
  const documentos = documentosEmDisco();
  assert.deepEqual(problemasDeCobertura(documentos, ERROS_SANITIZADOS), []);
  // O mecanismo deteta mesmo uma falha — senão o teste de cima não prova nada.
  const falta = problemasDeCobertura(documentos, [
    { codigo: 'microsoft_erro_inventado', provider: 'microsoft', step: 'ligar' },
  ]);
  assert.equal(falta.length, 1);
  const semFicheiro = problemasDeCobertura(documentos, [
    { codigo: 'provider_fantasma', provider: 'gmail', step: 'ligar' },
  ]);
  assert.equal(semFicheiro.length, 1);
});

test('a validação deteta um documento mal formado', () => {
  const problemas = problemasDeAjuda({ versao: 'outra', instructions: 'texto solto' });
  assert.ok(problemas.length >= 4);
  assert.ok(problemas.some((p) => p.includes('last_verified')));
  assert.ok(problemas.some((p) => p.includes('versao')));
});
