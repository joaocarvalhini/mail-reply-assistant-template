import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { renderSimples, lede } from '../claridade/simples/page.js';
import { renderClaridade, renderCase } from '../claridade/page.js';
import { renderHome } from '../claridade/home/page.js';

// Claridade simplificada, variantes A e B (25/09/2026): a direction exploration for human
// review, built on the frozen C1. The claims are the Launch homepage's
// (docs/decisoes/2026-09-24-launch-feature-set-v1.md), in source and preview only: nothing here
// is PUBLICATION READY (Product Vision §N). Nothing POST-LAUNCH, NUNCA or unverified.
const html = renderSimples();
const text = html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');
const between = (from, to) => html.slice(html.indexOf(from), html.indexOf(to));
const plain = part => part.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ');

test('A and B are the same page: the shells differ only in material and label', async () => {
  const [a, b] = await Promise.all(['a', 'b'].map(variant => readFile(new URL(`../claridade-simples-${variant}.html`, import.meta.url), 'utf8')));
  const strip = shell => shell
    .replace(/data-variante="[ab]"/, '')
    .replace(/<meta name="theme-color" content="[^"]+">/, '')
    .replace(/ · [AB]<\/title>/, '</title>')
    .replace(/\s*<link rel="stylesheet" href="claridade\/simples\/vidro\.css">/, '');
  assert.equal(strip(a), strip(b));
  assert.doesNotMatch(a, /vidro\.css/);
  assert.match(b, /claridade\/simples\/simples\.css">\s*<link rel="stylesheet" href="claridade\/simples\/vidro\.css">/);
  for (const shell of [a, b]) {
    assert.match(shell, /noindex, nofollow/);
    assert.match(shell, /claridade\/simples\/main\.js/);
  }
});

test('the hero is C1\'s, with the case byte for byte; only the subtitle is shorter', () => {
  assert.ok(html.includes(renderCase()), 'the case object is unchanged');
  const c1 = renderClaridade();
  const header = c1.slice(0, c1.indexOf('<p class="c-lede">'));
  assert.ok(html.startsWith(header), 'header, category, H1 and the start of the hero unchanged');
  assert.match(text, /Cada email de cliente, preparado como a sua loja o trataria\./);
  assert.match(html, /<p class="c-lede">Encontra a encomenda, confirma que é de quem escreve e aplica as regras que a sua loja confirmou\. Quem envia é a sua equipa\.<\/p>/);
  // P2 (Product Vision §P): the subtitle says the order is found and proved to be the sender's.
  assert.match(lede, /Encontra a encomenda, confirma que é de quem escreve/);
  assert.ok(lede.split(/\s+/).length <= 24, 'short subtitle');
  assert.ok(html.includes('href="#quando"') && !html.includes('href="#quando-para"'));
});

test('five moments, in order; the long chapters are gone', () => {
  const order = ['id="inicio"', 'id="como-funciona"', 'id="quando"', 'id="comecar"', 'class="s-final"', 'id="perguntas"'].map(id => html.indexOf(id));
  assert.ok(order.every((at, index) => at > -1 && (index === 0 || at > order[index - 1])), JSON.stringify(order));
  for (const gone of ['id="antes"', 'id="regras"', 'id="regras-correcao"', 'id="lojas"', 'class="h-respiro"', 'id="quando-para"', 'id="ensaio"', 'class="h-interlude"']) assert.ok(!html.includes(gone), gone);
  const main = html.slice(0, html.indexOf('</main>'));
  assert.equal((main.match(/<h2 /g) || []).length, 4, 'one heading per moment after the hero');
});

test('how it works: reads the case, applies the store\'s confirmed rules, prepares for review', () => {
  const como = plain(between('id="como-funciona"', 'id="quando"'));
  assert.match(como, /1 Lê o caso Lê a conversa na caixa de apoio configurada e vai buscar à Shopify só o que o caso precisa\./);
  assert.match(como, /2 Aplica as regras da sua loja Propõe regras a partir das páginas da sua loja\. Nenhuma é usada sem a sua confirmação\./);
  assert.match(como, /3 Prepara para revisão O rascunho aparece na conversa, com uma etiqueta\. A equipa revê e envia\./);
  assert.match(como, /Shopify · só\sleitura.*#1042.*12 set\..*Identidade exata · o email da compra é o de quem escreve/);
  // The same question, three stores (Creative Direction §4): only the confirmed rule changes; Store C needs a person.
  assert.deepEqual(['loja-a', 'loja-b', 'loja-c'].map(id => html.includes(`data-stop="${id}"`)), [true, true, true]);
  assert.match(como, /Devoluções: 30 dias\s· portes pela loja.*Confirmada · Ana R\. · 15 ago\. origem: página «Trocas e devoluções»/);
  assert.match(como, /14 dias\s· portes pelo cliente/);
  assert.equal((html.match(/class="s-state s-state-line"/g) || []).length, 1, 'only the store that needs a person gets the line');
  assert.match(como, /A devolução é decidida pela equipa/);
});

test('when it stops: three causes at the line, the labels the team sees, the reply prepared', () => {
  const quando = plain(between('id="quando"', 'id="comecar"'));
  assert.match(quando, /Quando não deve responder, pára — e diz porquê\./);
  assert.match(quando, /Identidade.*A encomenda existe, mas não se provou que é de quem escreve\. Nada foi revelado nem usado\./);
  assert.match(quando, /Ação na encomenda.*Reembolsar altera a encomenda\. O sistema só lê a encomenda e não executa ações\./);
  // B1: behaviour by category — always to a person, never sending.
  assert.match(quando, /Decisão.*A loja decidiu que este tipo de pedido vai sempre para uma pessoa\./);
  assert.match(quando, /A decisão é da sua equipa Chega etiquetado, com a resposta para o cliente não ficar à espera\./);
  // The labels exist in the product (nucleo/taxonomia.py); «Falta regra» would read as a fourth stop.
  assert.doesNotMatch(text, /Falta regra/);
});

test('how it starts: six steps in the product, the dry run first, entry by invitation (L08–L10, L13, L19)', () => {
  const comeca = plain(between('id="comecar"', 'id="perguntas"'));
  assert.match(comeca, /Configure a loja no próprio produto\./);
  assert.match(comeca, /Começa em modo de ensaio: vê o que faria antes de fazer seja o que for\./);
  assert.match(comeca, /Loja .*Email Ligue a caixa de apoio com a sua conta Microsoft\. Shopify Instale a partir da Shopify, só\sem\sleitura\. Conhecimento .*Testar .*Ativar Começa em ensaio\. Avançar é consigo\./);
  // The limits: behaviour, not a tenant-dependent permission boundary (LFS V1, G: final copy at the M3 gate).
  assert.match(comeca, /Não tem permissão para enviar email Não altera encomendas Trabalha apenas na caixa de apoio configurada Configuração, estado e acessos isolados por loja/);
  assert.match(comeca, /A primeira decisão é sua\. Avaliar a minha loja/);
  assert.match(comeca, /Entrada por convite ou lista de espera\. Se precisar, há apoio\./);
});

test('the questions hold today\'s limits and the depth that left the chapters; no pricing (LFS V1, F)', () => {
  const perguntas = plain(html.slice(html.indexOf('id="perguntas"'), html.indexOf('</main>')));
  assert.match(perguntas, /Microsoft 365 \/ Outlook na caixa de apoio e Shopify só\sem\sleitura\. Português de Portugal\./);
  assert.match(perguntas, /Gmail, WooCommerce ou outras plataformas\? Ainda não\. Nesta versão, Microsoft 365 \/ Outlook e Shopify\./);
  assert.match(perguntas, /Stock, e encomendas com mais de 60 dias\. Quando o caso depende disso, chega etiquetado para uma pessoa\./);
  assert.match(perguntas, /Só na caixa de apoio que configurar\. Recomendamos ligar uma conta com acesso apenas a essa caixa\./);
  // KD-4: the conflict is page vs page; never «site vs the team's replies» (discovery from past emails is POST-LAUNCH).
  assert.match(perguntas, /E se duas páginas da loja se contradizem\? Pergunta-lhe qual vale\./);
  // L17: a correction becomes a proposed rule, never an active one.
  assert.match(perguntas, /E quando a equipa corrige uma resposta\? O sistema pergunta o motivo e propõe uma regra\. Só passa a valer depois de a confirmar\./);
  assert.doesNotMatch(plain(between('id="como-funciona"', 'id="perguntas"')), /stock|60 dias/i, 'the limits live in the questions');
  assert.equal((text.match(/Gmail/g) || []).length, 1, 'Gmail only as «ainda não»');
  assert.doesNotMatch(text, /€|\bpreços?\b|gratuit|grátis|mensalidade|\/mês|por mês/i, 'no prices: pricing is not decided');
});

test('copy keeps to Launch claims: nothing POST-LAUNCH, NUNCA or internal', () => {
  assert.doesNotMatch(text, /aprend|sozinh|automaticamente|lê qualquer|qualquer coisa|lê tudo|todo o histórico|ilimitad|backfill|autoaperfei|autónom|garant|nunca falha|não inventa|\bbeta\b|94 ?%|9 em 10|contexto reunido/i);
  assert.doesNotMatch(text, /caso a caso|chargeback/i);
  assert.doesNotMatch(text, /Implementação acompanhada|Durante a implementação|conversa de implementação|configuramos|por si tudo/i);
  assert.doesNotMatch(text, /respostas (da equipa|anteriores|que a equipa)|emails antigos|histórico de emails/i);
  assert.doesNotMatch(text, /control plane|\bD1\b|\bhost\b|provision|\blease|runtime|Cloudflare/i);
  assert.doesNotMatch(text, /envia automaticamente|envio automático|responde sozinho/i, 'never autonomous sending');
  assert.doesNotMatch(text, /Só lê a caixa/i);
  assert.doesNotMatch(text, /Acesso limitado à caixa de apoio/);
  assert.doesNotMatch(text, /Outlook e Shopify, só\sem\sleitura/);
  assert.match(text, /Microsoft 365 \/ Outlook na caixa de apoio; Shopify só\sem\sleitura\./);
  assert.match(text, /Não tem permissão para enviar email/);
});

test('magenta markers only on human decisions; ids unique; references resolve', () => {
  const ids = [...html.matchAll(/\bid="([^"]+)"/g)].map(match => match[1]);
  assert.equal(new Set(ids).size, ids.length);
  for (const ref of [...html.matchAll(/aria-(?:describedby|controls|labelledby)="([^"]+)"/g)].map(match => match[1])) assert.ok(ids.includes(ref), ref);
  const decisions = [...html.matchAll(/<(\w+)[^>]*data-decisao[^>]*>/g)].map(match => match[0]);
  assert.ok(decisions.every(tag => /c-cta|c-rail|c-seal-mark|data-kind="decision"|g-decision|s-state|s-threshold-line|s-threshold-foot|s-final|^<li style="--i:5" data-decisao/.test(tag)), decisions.join('\n'));
});

test('the build publishes both variants, and the homepage and C1 are left as they are', async () => {
  const build = await readFile(new URL('../scripts/build.mjs', import.meta.url), 'utf8');
  assert.match(build, /renderSimples\(\)/);
  assert.match(build, /claridade-simples-\$\{variant\}\.html/);
  assert.match(build, /renderHome\(\)/);
  // The current homepage still renders on its own; nothing here reaches into claridade/home.
  assert.ok(renderHome().includes('id="lojas"'));
  const page = await readFile(new URL('../claridade/simples/page.js', import.meta.url), 'utf8');
  assert.doesNotMatch(page, /home\//);
});
