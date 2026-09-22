// H2 — a configuração versionada (app/wrangler.toml) tem de IMPOSSIBILITAR que
// agente.mailreplyassistant.com seja servido como custom_domain normal do
// Worker com Static Assets: um custom_domain desse hostname deixaria o router
// de assets servir a SPA fora de /v1/* (not_found_handling =
// "single-page-application") — exatamente a superfície de browser que o plano
// de agente não pode ter (BETA-ARCHITECTURE §3.7).
//
// O teste do Worker (agente-api.test.js) prova que o CÓDIGO recusa tudo fora
// de /v1/*; este teste prova que a CONFIGURAÇÃO não abre esse caminho. Se
// alguém adicionar no futuro uma rota incompatível, falha aqui.

import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';

const TOML = readFileSync(new URL('../wrangler.toml', import.meta.url), 'utf8');
const HOSTNAME_AGENTE = 'agente.mailreplyassistant.com';

// Parse mínimo, sem dependências: o bloco `routes = [ ... ]` e as tabelas
// `{ pattern = "...", custom_domain = true }` lá dentro.
function rotas(toml) {
  const inicio = toml.indexOf('routes');
  assert.ok(inicio !== -1, 'wrangler.toml sem secção routes');
  const abre = toml.indexOf('[', inicio);
  const fecha = toml.indexOf(']', abre);
  const bloco = toml.slice(abre, fecha);
  const rotas = [];
  for (const tabela of bloco.matchAll(/\{([^{}]*)\}/g)) {
    const pattern = /pattern\s*=\s*"([^"]+)"/.exec(tabela[1]);
    if (!pattern) continue;
    rotas.push({
      pattern: pattern[1],
      customDomain: /custom_domain\s*=\s*true/.test(tabela[1]),
    });
  }
  return rotas;
}

test('nenhuma rota serve o hostname de agente como custom_domain', () => {
  for (const rota of rotas(TOML)) {
    if (rota.pattern.includes(HOSTNAME_AGENTE)) {
      assert.equal(
        rota.customDomain, false,
        `${rota.pattern} como custom_domain serviria a SPA/assets no plano de agente`,
      );
    }
  }
});

test('se existir rota do hostname de agente, é path-qualified em /v1/*', () => {
  for (const rota of rotas(TOML)) {
    if (rota.pattern.includes(HOSTNAME_AGENTE)) {
      assert.ok(
        rota.pattern.startsWith(`${HOSTNAME_AGENTE}/v1/`),
        `rota do plano de agente tem de ser path-qualified (${HOSTNAME_AGENTE}/v1/*): ${rota.pattern}`,
      );
    }
  }
});

test('run_worker_first cobre /v1/* e /api/*', () => {
  const linha = /run_worker_first\s*=\s*\[([^\]]*)\]/.exec(TOML);
  assert.ok(linha, 'wrangler.toml sem run_worker_first');
  assert.ok(linha[1].includes('"/v1/*"'), '/v1/* fora do run_worker_first');
  assert.ok(linha[1].includes('"/api/*"'), '/api/* fora do run_worker_first');
});

test('o Worker tem Static Assets com fallback de SPA — por isso a guarda acima é obrigatória', () => {
  // Esta asserção parece redundante e não é: se o fallback de SPA sair da
  // configuração, o risco que estas guardas mitigam muda de natureza e estas
  // regras têm de ser revistas, não apagadas em silêncio.
  assert.ok(/not_found_handling\s*=\s*"single-page-application"/.test(TOML));
});
