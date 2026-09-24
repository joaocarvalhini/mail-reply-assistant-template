import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { execFileSync } from 'node:child_process';
import { renderHome } from '../claridade/home/page.js';
import { renderClaridade } from '../claridade/page.js';

// Claridade homepage: frozen C1 + chapters, only claims publishable today
// (Product Vision §N; plan decisions O1–O7).
const html = renderHome();
const text = html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');

test('the page keeps the frozen C1 hero and «Quando pára» byte for byte', () => {
  const c1 = renderClaridade();
  const hero = c1.slice(c1.indexOf('<section class="c-hero"'), c1.indexOf('<section class="c-stops"'));
  const stops = c1.slice(c1.indexOf('<section class="c-stops"'), c1.indexOf('</main>'));
  assert.ok(html.includes(hero) && html.includes(stops));
});

test('chapters in the approved order', () => {
  const order = ['id="inicio"', 'id="antes"', 'id="regras"', 'id="lojas"', 'class="h-respiro"', 'id="quando-para"', 'id="ensaio"', 'id="comecar"'].map(id => html.indexOf(id));
  assert.ok(order.every((at, index) => at > -1 && (index === 0 || at > order[index - 1])), JSON.stringify(order));
});

test('knowledge is Fonte → Confirmada → Usada, during the accompanied implementation', () => {
  assert.match(text, /1 Fonte.*2 Confirmada.*3 Usada/);
  assert.match(text, /Durante a implementação, reunimos as regras da loja e respostas anteriores\. Confirmamos consigo o que vale antes de essa regra entrar num caso\./);
  assert.match(text, /Exemplo · conversa de implementação/);
});

test('copy keeps to claims publishable today', () => {
  assert.doesNotMatch(text, /encontrad|descobre|deteta|sozinh[oa]s? (as|a|o)|encontra (as )?pol[ií]ticas|aprende|autoaperfei|autónom|garant|nunca falha|não inventa|self-service|configure sozinho|\bbeta\b|replay|94 ?%|9 em 10|contexto reunido|versões|rollback/i);
  assert.match(text, /Por convite\. Implementação acompanhada\./);
  assert.match(text, /Antes de responder, reúne e verifica o contexto que o caso exige\./);
  assert.match(text, /Não tem permissão para enviar email/);
  // «Falta regra» is a real inbox label, but it is not introduced in this narrative: right before
  // «Quando pára» it would read as a third stop state.
  assert.doesNotMatch(text, /Falta regra/);
  assert.doesNotMatch(html, /data-stop="falta|id="stop-falta/, 'no third stop state in «Quando pára»');
  // Mail access: Mail.ReadWrite limited to the support mailbox (it drafts and labels there), so never «só lê».
  assert.doesNotMatch(text, /Só lê a caixa/i);
  assert.match(text, /Acesso limitado à caixa de apoio/);
  assert.match(text, /Não altera encomendas/);
  // Only Shopify is read-only: the Outlook support mailbox is read, drafted and labelled.
  assert.doesNotMatch(text, /Outlook e Shopify, só\sem\sleitura/);
  assert.match(text, /Microsoft 365 \/ Outlook na caixa de apoio; Shopify só\sem\sleitura\./);
  assert.match(text, /Microsoft 365 \/ Outlook na caixa de apoio e Shopify só\sem\sleitura\./);
  assert.match(text, /Configuração, estado e acessos isolados por loja/);
  assert.equal((html.match(/data-stop="(identidade|reembolso)"/g) || []).length, 2);
});

test('magenta markers only on human decisions; ids unique; three stores', () => {
  const ids = [...html.matchAll(/\bid="([^"]+)"/g)].map(match => match[1]);
  assert.equal(new Set(ids).size, ids.length);
  for (const ref of [...html.matchAll(/aria-(?:describedby|controls|labelledby)="([^"]+)"/g)].map(match => match[1])) assert.ok(ids.includes(ref), ref);
  assert.deepEqual(['loja-a', 'loja-b', 'loja-c'].map(id => html.includes(`data-stop="${id}"`)), [true, true, true]);
  assert.equal((html.match(/class="h-loja-line"/g) || []).length, 1, 'only the store that needs a person gets the line');
  const decisions = [...html.matchAll(/<(\w+)[^>]*data-decisao[^>]*>/g)].map(match => match[0]);
  assert.ok(decisions.every(tag => /c-cta|c-rail|c-seal-mark|data-kind="decision"|g-decision|h-loja-line|h-gate|h-rail-live|h-final|h-quiet-cta|^<li data-decisao/.test(tag)), decisions.join('\n'));
});

test('build and shell: new entry, C1 checkpoint untouched except the post-freeze factual correction', async () => {
  const build = await readFile(new URL('../scripts/build.mjs', import.meta.url), 'utf8');
  assert.match(build, /renderHome\(\)/);
  const shell = await readFile(new URL('../claridade-home.html', import.meta.url), 'utf8');
  assert.match(shell, /claridade\/home\/main\.js/);
  assert.match(shell, /noindex, nofollow/);
  let diff = null;
  try {
    diff = execFileSync('git', ['diff', '-U0', 'ef13b6e', '--', 'claridade.html', 'claridade/page.js', 'claridade/content.js', 'claridade/main.js', 'claridade/case.js', 'claridade/provenance.js', 'claridade/stops.js', 'claridade/claridade.css'], { cwd: new URL('..', import.meta.url), encoding: 'utf8' });
  } catch { /* no git here: nothing to compare */ }
  if (diff === null) return;
  // Since ef13b6e, the only allowed change to C1 is the stack line copy (24/09/2026):
  // Outlook works in the support mailbox; only Shopify is read-only.
  const changed = diff.split('\n').filter(line => /^[+-](?![+-])/.test(line));
  assert.deepEqual(changed, [
    "-  stack: 'Hoje: Microsoft 365 / Outlook e Shopify, só em leitura. Português de Portugal.',",
    "+  stack: 'Hoje: Microsoft 365 / Outlook na caixa de apoio; Shopify só em leitura. Português de Portugal.',",
  ], 'C1 differs from ef13b6e beyond the factual correction');
});
