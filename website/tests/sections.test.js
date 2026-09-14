import test from 'node:test';
import assert from 'node:assert/strict';
import { renderPage } from '../components/page.js';
import { renderHeader } from '../components/header.js';

const html = renderPage();
const position = id => html.indexOf(`id="${id}"`);

test('cada âncora da navegação principal tem uma secção correspondente', () => {
  const anchors = [...renderHeader().matchAll(/href="#([\w-]+)"/g)].map(match => match[1]);
  assert.ok(anchors.length >= 4);
  for (const id of anchors) assert.notEqual(position(id), -1, `falta a secção #${id}`);
});

test('o hero comunica o resultado e inverte os CTAs', () => {
  assert.match(html, /O trabalho/);
  assert.match(html, /já está feito/);
  const primary = html.indexOf('Pedir avaliação da minha loja');
  const secondary = html.indexOf('Ver como funciona');
  assert.ok(primary !== -1 && secondary !== -1);
  assert.ok(primary < secondary, 'o CTA de conversão vem primeiro');
  assert.match(html, /Preparado pela IA\. Enviado pela sua equipa\./);
});

test('a narrativa segue a ordem aprovada e os tokens ficam depois do valor', () => {
  const order = ['controlo-humano', 'resultados', 'implementacao', 'comercial', 'custos', 'faq'];
  for (const id of order) assert.notEqual(position(id), -1, `falta a secção #${id}`);
  for (let i = 1; i < order.length; i++) assert.ok(position(order[i - 1]) < position(order[i]), `${order[i - 1]} deve preceder ${order[i]}`);
});

test('as duas métricas públicas estão sempre contextualizadas', () => {
  assert.match(html, /137 de 182/);
  assert.match(html, /94%/);
  assert.match(html, /uma única loja real/);
  assert.match(html, /não uma garantia de desempenho noutras lojas/i);
  assert.match(html, /2026/);
});

test('o modelo comercial apresenta a forma sem fechar valores', () => {
  assert.match(html, /Implementação/);
  assert.match(html, /Mensalidade/);
  assert.match(html, /Utilização da IA/);
  assert.match(html, /CLIENTES FUNDADORES/);
  assert.doesNotMatch(html.split('</main>')[0], /\d+[,.]\d{2}\s*€|€\s*\d+/, 'não pode publicar valores');
});

test('não promete plataformas, autonomia ou resultados por provar', () => {
  const narrative = html.split('</main>')[0];
  assert.doesNotMatch(narrative, /Gmail|WooCommerce|PrestaShop|Magento/i);
  assert.doesNotMatch(html, /\bbeta\b/i);
  assert.doesNotMatch(narrative, /confidence/i);
  assert.doesNotMatch(narrative, /91%|recall|precisão de escalação/i);
  assert.doesNotMatch(narrative, /0 clientes perdidos/);
  assert.doesNotMatch(narrative, /multi-?idioma/i);
});

test('preserva a demonstração, o cenário sem dados, o lead form e o onboarding', () => {
  assert.match(html, /id="como-funciona"/);
  assert.match(html, /id="missing-data"/);
  assert.match(html, /data-lead-open/);
  assert.match(html, /onboarding/i);
});
