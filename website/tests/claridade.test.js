import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { renderClaridade, renderCase, renderStops } from '../claridade/page.js';
import { heroCase, stops } from '../claridade/content.js';

// C1 «Claridade»: the prerendered HTML is the complete final state and keeps
// the product's facts (docs/product/PRODUCT-VISION-WEBSITE.md §K, §N, §Q).
const html = renderClaridade();
const text = html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');

test('prerender contains the complete prepared case and both stops', () => {
  assert.match(text, /Atendimento por email para lojas online/);
  assert.match(text, /Cada email de cliente, preparado como a sua loja o trataria\./);
  assert.match(text, /12 out\./);
  assert.match(text, /Confirmada · Ana R\. · 15 ago\./);
  assert.match(text, /Pronto para revisão/);
  assert.match(text, /Enviar é da sua equipa/);
  assert.match(text, /Tudo até à decisão\./);
  for (const stop of stops) {
    assert.match(html, new RegExp(`id="stop-${stop.id}"`));
    assert.ok(text.includes(stop.stop.label), stop.id);
  }
  assert.match(text, /se conseguimos/, 'holding reply never promises the result');
});

test('every provenance mark resolves to an origin in the page', () => {
  const ids = new Set([...html.matchAll(/\bid="([^"]+)"/g)].map(match => match[1]));
  const refs = [...html.matchAll(/aria-describedby="([^"]+)"/g)].map(match => match[1]);
  assert.ok(refs.length >= 7);
  for (const ref of refs) assert.ok(ids.has(ref), 'missing origin ' + ref);
  assert.equal(ids.size, [...html.matchAll(/\bid="([^"]+)"/g)].length, 'ids are unique');
});

test('the hero teaches paper, lens, crystal and solid only; fog belongs to «Quando pára»', () => {
  assert.doesNotMatch(renderCase(), /data-material="fog"/);
  assert.match(renderStops(), /data-material="fog"/);
  assert.deepEqual([...new Set(heroCase.layers.map(layer => layer.material))].sort(), ['crystal', 'lens']);
});

test('the window shows four forms of knowledge, not a table of rows', () => {
  const hero = renderCase();
  assert.equal((hero.match(/class="c-layer c-reading"/g) || []).length, 1, 'one reading');
  assert.equal((hero.match(/class="c-layer c-plate" data-material="lens"/g) || []).length, 1, 'the verified data share one lens');
  assert.equal((hero.match(/class="c-datum"/g) || []).length, 2, 'order and delivery under the lens');
  assert.equal((hero.match(/class="c-layer c-crystal"/g) || []).length, 1, 'one confirmed rule');
  assert.equal((hero.match(/class="c-layer c-calc"/g) || []).length, 1, 'one calculation');
  // The readout names its sources in their materials: the delivery date (lens) and the rule's days (crystal).
  assert.match(hero, /<span class="c-token" data-kind="data">12 set\.<\/span>/);
  assert.match(hero, /<span class="c-token" data-kind="rule">30 dias<\/span>/);
  assert.match(hero, /calculado em código/);
});

test('one call to action per place; the stack line travels with the object', () => {
  const header = html.slice(0, html.indexOf('</header>'));
  assert.equal((header.match(/data-lead-open/g) || []).length, 1);
  assert.doesNotMatch(header, /href="#quando-para"/, 'no second route to the same place in the header');
  assert.match(html, /class="c-cta c-cta-hero"/);
  assert.match(renderCase(), /Hoje: Microsoft 365 \/ Outlook na caixa de apoio; Shopify só\sem\sleitura\. Português de Portugal\./);
  assert.match(text, /Quem envia é a sua equipa\./);
});

test('in the identity stop no order data is shown or used', () => {
  const identity = stops.find(stop => stop.id === 'identidade');
  const shown = JSON.stringify(identity);
  assert.doesNotMatch(shown, /12 set|entregue|12 out/);
  assert.equal(identity.layers.find(layer => layer.material === 'fog').kind, 'unknown');
});

test('copy keeps to claims publishable today', () => {
  assert.doesNotMatch(text, /confirma a encomenda/i);
  assert.doesNotMatch(text, /aprende|autónom|autonom|garant|nunca falha|não inventa|self-service|beta/i);
  // magenta is human decision: only CTA, line, confirmation seal and decision marks carry data-decisao
  const decisions = [...html.matchAll(/<(\w+)[^>]*data-decisao[^>]*>/g)].map(match => match[0]);
  assert.ok(decisions.every(tag => /c-cta|c-rail|c-seal-mark|data-kind="decision"|g-decision/.test(tag)), decisions.join('\n'));
});

test('build includes and prerenders the Claridade entry', async () => {
  const build = await readFile(new URL('../scripts/build.mjs', import.meta.url), 'utf8');
  assert.match(build, /'claridade'\]/);
  assert.match(build, /renderClaridade\(\)/);
  const shell = await readFile(new URL('../claridade.html', import.meta.url), 'utf8');
  assert.match(shell, /<div id="claridade-app"><\/div>/);
  assert.match(shell, /noindex, nofollow/);
});
