import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile, readdir } from 'node:fs/promises';
import { ids, flatMark, favicon, appIcon, object, heroObject, rejected, rejectedSvg } from '../brand-lab/symbols.js';
import { directions, criteria, scores, verdict } from '../brand-lab/content.js';
import { iconFiles } from '../brand-lab/export-icons.mjs';

// Brand lab (exploração de símbolo, 25/09/2026): a gramática dos símbolos verifica-se na geometria,
// não só no browser. O sistema é luz; a decisão humana é o único sólido e a única cor.
const DECISION = new Set(['#d61f69', '#ec4d8d', '#a8154f', '#b3175a', '#f0629c', '#f478ab', '#a1134c', '#ef5c97']);
const STATES = ['normal', 'confirmado', 'incerteza', 'decisao', 'entrada', 'foco', 'aproxima', 'meio'];

// A strict tokenizer: every attribute has a quoted value and every tag closes, as a standalone SVG file requires.
function parse(svg) {
  const tag = /<(\/?)([a-zA-Z][\w:.-]*)((?:\s+[\w:.-]+="[^"<]*")*)\s*(\/?)>/y;
  const nodes = [], stack = [];
  for (let at = svg.indexOf('<'); at >= 0; at = svg.indexOf('<', tag.lastIndex)) {
    tag.lastIndex = at;
    const match = tag.exec(svg);
    assert.ok(match, `malformed tag: ${svg.slice(at, at + 70)}`);
    const [, close, name, attrs, selfClose] = match;
    if (close) {
      assert.equal(stack.pop()?.name, name, `unbalanced </${name}>`);
      continue;
    }
    const node = { name, attr: Object.fromEntries([...attrs.matchAll(/([\w:.-]+)="([^"]*)"/g)].map(a => [a[1], a[2]])), ancestors: [...stack] };
    nodes.push(node);
    if (!selfClose) stack.push(node);
  }
  assert.equal(stack.length, 0, 'unclosed tags');
  return nodes;
}

function everySvg() {
  const list = [];
  for (const id of ids) {
    for (const opts of [{}, { mono: true }, { dark: true }, { glint: true }]) list.push([`${id} mark ${JSON.stringify(opts)}`, flatMark(id, opts), opts.mono]);
    for (const size of [16, 32]) for (const opts of [{}, { mono: true }, { dark: true }]) list.push([`${id} favicon ${size}`, favicon(id, size, opts), opts.mono]);
    list.push([`${id} app light`, appIcon(id), false], [`${id} app dark`, appIcon(id, { theme: 'dark' }), false]);
    for (const state of STATES) list.push([`${id} object ${state}`, object(id, { state }), false]);
    list.push([`${id} hero`, heroObject(id), false]);
  }
  rejected.forEach((item, index) => list.push([`rejected ${index}`, rejectedSvg(item, 56), false]));
  return list;
}

test('four directions, each with the same tests and a complete critique', () => {
  assert.deepEqual(ids, ['a', 'b', 'c', 'd']);
  for (const id of ids) {
    const d = directions[id];
    assert.ok(d.thesis && d.object && d.title, id);
    assert.deepEqual(Object.keys(d.states).sort(), ['confirmado', 'decisao', 'incerteza', 'normal'], id);
    assert.equal(d.chain.length, 4, id);
    assert.equal(d.critique.length, 9, id);
    assert.equal(d.motion.frames.length, 5, id);
    assert.equal(d.motion.grammar.at(-1)[0], 'Silêncio', `${id}: the motion ends in silence`);
    for (const [key] of criteria) assert.ok(scores[id][key][0] >= 1 && scores[id][key][0] <= 5, `${id} ${key}`);
  }
  assert.ok(verdict.length >= 4);
});

test('every symbol is a well-formed, self-contained SVG', () => {
  for (const [label, svg] of everySvg()) {
    parse(svg);
    // Only the SVG namespace may look like a URL; references are internal (#id) or embedded (data:).
    const rest = svg.replaceAll('http://www.w3.org/2000/svg', '');
    assert.doesNotMatch(rest, /https?:\/\//i, `${label}: no external URL`);
    for (const [, ref] of rest.matchAll(/url\(\s*['"]?([^)'"]*)/g)) assert.match(ref, /^(#|%23)/, `${label}: url(${ref})`);
    for (const [, ref] of rest.matchAll(/href="([^"]*)"/g)) assert.match(ref, /^(#|data:)/, `${label}: href ${ref.slice(0, 30)}`);
  }
});

test('the decision is the only colour, and it always lives inside [data-decisao]', () => {
  for (const [label, svg, mono] of everySvg()) {
    for (const node of parse(svg)) {
      for (const key of ['fill', 'stroke', 'stop-color']) {
        const value = (node.attr[key] || '').toLowerCase();
        if (!DECISION.has(value)) continue;
        assert.ok(!mono, `${label}: monochrome has no magenta`);
        assert.ok([node, ...node.ancestors].some(n => 'data-decisao' in n.attr), `${label}: <${node.name} ${key}="${value}"> outside [data-decisao]`);
      }
    }
  }
});

test('favicons are drawn for their own grid, not reduced from the 64 mark', () => {
  for (const id of ids) {
    assert.match(favicon(id, 16), /viewBox="0 0 16 16"/);
    assert.match(favicon(id, 32), /viewBox="0 0 32 32"/);
    assert.notEqual(favicon(id, 16).replace('0 0 16 16', ''), flatMark(id).replace('0 0 64 64', ''));
  }
});

test('the exported icon files are exactly what the geometry generates', async () => {
  const dir = new URL('../brand-lab/icons/', import.meta.url);
  const files = iconFiles();
  assert.deepEqual((await readdir(dir)).sort(), Object.keys(files).sort());
  for (const [name, content] of Object.entries(files)) assert.equal(await readFile(new URL(name, dir), 'utf8'), content + '\n', name);
});

test('the lab stays outside the site: not in the build, not indexed', async () => {
  const build = await readFile(new URL('../scripts/build.mjs', import.meta.url), 'utf8');
  assert.doesNotMatch(build.match(/const allowed=\[[^\]]*\]/)[0], /brand-lab/);
  const page = await readFile(new URL('../brand-lab/index.html', import.meta.url), 'utf8');
  assert.match(page, /<meta name="robots" content="noindex, nofollow">/);
});
