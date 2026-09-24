import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { execFileSync } from 'node:child_process';
import { renderHome } from '../claridade/home/page.js';
import { renderClaridade } from '../claridade/page.js';

// Claridade homepage: frozen C1 + chapters, showing the product at Launch
// (docs/decisoes/2026-09-24-launch-feature-set-v1.md). These are Launch claims in
// source and previews: each reaches the public site only when PUBLICATION READY
// (Product Vision §N). Nothing POST-LAUNCH, NUNCA or unverified is allowed here.
const html = renderHome();
const text = html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
const between = (from, to) => html.slice(html.indexOf(from), html.indexOf(to));
const plain = part => part.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');

test('the page keeps the frozen C1 hero and «Quando pára» byte for byte', () => {
  const c1 = renderClaridade();
  const hero = c1.slice(c1.indexOf('<section class="c-hero"'), c1.indexOf('<section class="c-stops"'));
  const stops = c1.slice(c1.indexOf('<section class="c-stops"'), c1.indexOf('</main>'));
  assert.ok(html.includes(hero) && html.includes(stops));
});

test('chapters in the approved order', () => {
  const order = ['id="inicio"', 'id="antes"', 'id="regras"', 'id="regras-correcao"', 'id="lojas"', 'class="h-respiro"', 'id="quando-para"', 'id="ensaio"', 'id="comecar"'].map(id => html.indexOf(id));
  assert.ok(order.every((at, index) => at > -1 && (index === 0 || at > order[index - 1])), JSON.stringify(order));
});

test('knowledge: Fonte → Confirmada → Usada, with discovery from the store\'s pages inside it (L05–L07)', () => {
  const regras = plain(between('id="regras"', 'id="regras-correcao"'));
  assert.match(regras, /1 Fonte.*2 Confirmada.*3 Usada/);
  assert.match(regras, /Encontra informação nas páginas relevantes da sua loja e propõe regras, cada uma com a página de onde veio\. Nenhuma regra é usada sem a sua confirmação\./);
  // The page proposes; the proposal is fog until a person confirms it; the active version is recorded.
  assert.match(regras, /Página da loja · \/trocas-e-devolucoes.*Regra proposta.*origem: a frase sublinhada/);
  assert.match(regras, /Confirmada · Ana R\. · 15 ago\./);
  assert.match(regras, /Versão 4, ativa\. As anteriores ficam registadas\./);
  // The Launch conflict is page vs page (KD-4); never «site vs the team's replies» (discovery from past emails is POST-LAUNCH).
  assert.match(regras, /“Trocas e devoluções” diz 30 dias\. “Perguntas frequentes” diz 14\. Qual vale\?/);
  assert.doesNotMatch(text, /respostas (da equipa|anteriores|que a equipa)|emails antigos|histórico de emails/i);
  // B1: behaviour by category, never sending.
  assert.match(regras, /Também decide o que fica sempre com uma pessoa — contestações de pagamento, ameaças legais ou outros temas que queira deixar sempre com a equipa\./);
});

test('a correction becomes a proposed rule, never an active one (L17)', () => {
  const correcao = plain(between('id="regras-correcao"', 'id="lojas"'));
  assert.match(correcao, /Uma correção pode tornar-se numa nova regra\./);
  assert.match(correcao, /corrigida por Inês P\..*Porque alterou\?.*Regra proposta.*Confirma, edita ou rejeita.*Se confirmar, entra na versão seguinte\./);
  // The subject is explicit: the team corrects, the system asks and proposes, the merchant confirms.
  assert.match(correcao, /Quando a equipa corrige uma resposta, o sistema pergunta o motivo e propõe uma regra\. Só passa a valer depois de a confirmar\./);
  assert.doesNotMatch(correcao, /ativa automaticamente|entra logo|passa logo|sem confirmação/i);
});

test('test before activating, then the dry run; the team decides (L09, L10)', () => {
  const ensaio = plain(between('id="ensaio"', 'id="comecar"'));
  assert.match(ensaio, /Começa em ensaio Veja primeiro o que faria\./);
  assert.match(ensaio, /Testar Antes de ativar, mostra-lhe como trataria casos da sua loja\..*Ensaio Depois, analisa cada email novo\. Ainda não cria rascunhos\..*A sua equipa decide avançar/);
  // The limits: behaviour, not a tenant-dependent permission boundary (LFS V1, G: final copy at the M3 gate).
  assert.match(ensaio, /Não tem permissão para enviar email.*Não altera encomendas.*Trabalha apenas na caixa de apoio configurada.*Configuração, estado e acessos isolados por loja/);
});

test('self-service after entry: the six steps in the product, entry by invitation or waiting list (L08, L13, L19)', () => {
  const comecar = plain(between('id="comecar"', '<dl class="h-faq'));
  assert.match(comecar, /Configure a loja no próprio produto\./);
  assert.match(comecar, /Loja .*Email .*Shopify .*Conhecimento .*Testar .*Ativar /);
  assert.match(comecar, /A loja fica preparada depois da configuração\./);
  assert.match(comecar, /Se precisar, há apoio\./);
  assert.match(comecar, /Entrada por convite ou lista de espera\./);
  assert.match(comecar, /Avaliar a minha loja/);
});

test('today\'s limits live in the FAQ, not in the chapters; no pricing (LFS V1, F)', () => {
  const faq = plain(between('<dl class="h-faq', '</dl>'));
  assert.match(faq, /Microsoft 365 \/ Outlook na caixa de apoio e Shopify só\sem\sleitura\. Português de Portugal\./);
  assert.match(faq, /Gmail, WooCommerce ou outras plataformas\? Ainda não\. Nesta versão, Microsoft 365 \/ Outlook e Shopify\./);
  assert.match(faq, /Stock, e encomendas com mais de 60 dias\./);
  assert.match(faq, /Não tem permissão para enviar email nem para alterar encomendas/);
  assert.doesNotMatch(plain(between('id="antes"', '<dl class="h-faq')), /stock|60 dias/i, 'the chapters sell the preparation; the limits are in the FAQ');
  assert.equal((text.match(/Gmail/g) || []).length, 1, 'Gmail only as «ainda não»');
  assert.doesNotMatch(text, /€|\bpreços?\b|gratuit|grátis|mensalidade|\/mês|por mês/i, 'no prices: pricing is not decided');
});

test('copy keeps to Launch claims: nothing POST-LAUNCH, NUNCA or internal', () => {
  assert.doesNotMatch(text, /aprend|sozinh|automaticamente|lê qualquer|qualquer coisa|lê tudo|todo o histórico|ilimitad|backfill|autoaperfei|autónom|garant|nunca falha|não inventa|\bbeta\b|94 ?%|9 em 10|contexto reunido/i);
  // «Caso a caso» reads as artisanal implementation; the examples stay general (no «chargebacks»).
  assert.doesNotMatch(text, /caso a caso|chargeback/i);
  // The accompanied implementation is no longer the product's experience; we never configure the store for the merchant.
  assert.doesNotMatch(text, /Implementação acompanhada|Durante a implementação|conversa de implementação|configuramos|por si tudo/i);
  // Infrastructure is never sold by name.
  assert.doesNotMatch(text, /control plane|\bD1\b|\bhost\b|provision|\blease|runtime|Cloudflare/i);
  assert.match(text, /Antes de responder, reúne e verifica o contexto que o caso exige\./);
  assert.match(text, /Não tem permissão para enviar email/);
  // «Falta regra» is a real inbox label, but it is not introduced in this narrative: right before
  // «Quando pára» it would read as a third stop state.
  assert.doesNotMatch(text, /Falta regra/);
  assert.doesNotMatch(html, /data-stop="falta|id="stop-falta/, 'no third stop state in «Quando pára»');
  // Mail: it drafts and labels in the support mailbox, so never «só lê a caixa»; and never the
  // permission boundary «Acesso limitado à caixa de apoio», which depends on the tenant (G).
  assert.doesNotMatch(text, /Só lê a caixa/i);
  assert.doesNotMatch(text, /Acesso limitado à caixa de apoio/);
  assert.match(text, /Não altera encomendas/);
  // Only Shopify is read-only: the Outlook support mailbox is read, drafted and labelled.
  assert.doesNotMatch(text, /Outlook e Shopify, só\sem\sleitura/);
  assert.match(text, /Microsoft 365 \/ Outlook na caixa de apoio; Shopify só\sem\sleitura\./);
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
  assert.ok(decisions.every(tag => /c-cta|c-rail|c-seal-mark|data-kind="decision"|g-decision|h-loja-line|h-gate|h-rail-live|h-final|h-quiet-cta|h-loop-end|^<li data-decisao/.test(tag)), decisions.join('\n'));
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
