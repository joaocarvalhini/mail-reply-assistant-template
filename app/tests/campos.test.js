// Contrato da projeção app/content/campos.json tal como o dashboard a
// consome. A paridade byte-a-byte com admissao/campos.py é verificada do lado
// Python (test_projecao_app.py); aqui verifica-se a FORMA, que é o que o
// consumidor JS precisa.

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const RAIZ_APP = dirname(dirname(fileURLToPath(import.meta.url)));
const campos = JSON.parse(readFileSync(join(RAIZ_APP, 'content', 'campos.json'), 'utf8'));

const TIPOS = ['texto', 'texto_longo', 'inteiro', 'moeda', 'sim_nao', 'escolha', 'lista', 'email', 'url', 'escala'];
const FASES = ['qualificacao', 'ficha', 'complemento', 'tecnica'];

test('formato versionado', () => {
  assert.equal(campos.versao, 'campos/1');
  assert.ok(Array.isArray(campos.campos));
  assert.ok(campos.campos.length > 100);
});

test('cada campo tem a forma que o dashboard consome', () => {
  const chaves = new Set();
  for (const campo of campos.campos) {
    assert.equal(typeof campo.chave, 'string');
    assert.ok(!chaves.has(campo.chave), `chave duplicada: ${campo.chave}`);
    chaves.add(campo.chave);
    assert.equal(typeof campo.seccao, 'string');
    assert.ok(TIPOS.includes(campo.tipo), `tipo desconhecido: ${campo.tipo}`);
    assert.equal(typeof campo.pergunta, 'string');
    assert.ok(FASES.includes(campo.fase), `fase desconhecida: ${campo.fase}`);
    assert.equal(typeof campo.obrigatorio, 'boolean');
    assert.ok(Array.isArray(campo.escolhas));
    if (campo.condicao !== null) {
      assert.ok(chaves.has(campo.condicao.campo) || campos.campos.some((c) => c.chave === campo.condicao.campo),
        `condição aponta para campo inexistente: ${campo.condicao.campo}`);
    }
    // destino e insercao são mecânica do gerador: não saem na projeção.
    assert.ok(!('destino' in campo));
    assert.ok(!('insercao' in campo));
  }
});

test('bloqueantes referenciam campos existentes', () => {
  const chaves = new Set(campos.campos.map((c) => c.chave));
  assert.ok(campos.bloqueantes.length > 0);
  for (const chave of campos.bloqueantes) assert.ok(chaves.has(chave), `bloqueante fantasma: ${chave}`);
});
