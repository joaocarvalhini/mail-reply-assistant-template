import assert from 'node:assert/strict';
import test from 'node:test';

import { confirmarInsertD1, resultadosD1 } from '../scripts/wrangler.mjs';

test('D1 JSON: success true e RETURNING id confirmam uma linha concreta', () => {
  const id = 'id-ensaio';
  const saida = JSON.stringify([{ results: [{ id }], success: true, meta: { changes: 1 } }]);
  const [linhas] = resultadosD1(saida);
  assert.doesNotThrow(() => confirmarInsertD1(linhas, id));
});

test('D1 JSON: erros, shape desconhecida e zero alterações falham fechado', () => {
  for (const saida of [
    'não é JSON',
    '{"error":"SQL failed"}',
    '{}',
    '[]',
    '[{"results":[],"success":false}]',
    '[{"results":[]}]',
    '[{"results":[],"success":true,"error":"SQL failed"}]',
    '[{"success":true}]',
    '[{"results":{},"success":true}]',
  ]) {
    assert.throws(() => resultadosD1(saida), saida);
  }
  const [zero] = resultadosD1('[{"results":[],"success":true,"meta":{"changes":0}}]');
  assert.throws(() => confirmarInsertD1(zero, 'id-ensaio'), /exatamente uma/);
  assert.throws(() => confirmarInsertD1([{ id: 'a' }, { id: 'b' }], 'a'), /exatamente uma/);
  assert.throws(() => confirmarInsertD1([{ id: 'outro' }], 'id-ensaio'), /exatamente uma/);
  assert.throws(() => resultadosD1('[{"results":[],"success":true}]', 2), /número de statements/);
});
