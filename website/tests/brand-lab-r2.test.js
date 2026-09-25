import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile, readdir } from 'node:fs/promises';
import { ids, MARK, flatMark, favicon, appIcon, object, heroObject, tested, testedSvg } from '../brand-lab/round-2/symbols.js';
import { variants, criteria, critique, scores, verdict } from '../brand-lab/round-2/content.js';
import { iconFiles } from '../brand-lab/round-2/export-icons.mjs';

// Brand lab, ronda 2 (família A×B): uma só espécie de lente; a decisão é o único sólido e a única cor,
// fica sempre fora da lente e a luz só lhe chega à face.
const DECISION = new Set(['#d61f69', '#ec4d8d', '#a8154f', '#f0629c']);
const STATES = ['normal', 'foco', 'incerteza', 'confirmacao', 'entrada', 'ajusta', 'aproxima'];

function parse(svg) {
  const tag = /<(\/?)([a-zA-Z][\w:.-]*)((?:\s+[\w:.-]+="[^"<]*")*)\s*(\/?)>/y;
  const nodes = [], stack = [];
  for (let at = svg.indexOf('<'); at >= 0; at = svg.indexOf('<', tag.lastIndex)) {
    tag.lastIndex = at;
    const match = tag.exec(svg);
    assert.ok(match, `malformed tag: ${svg.slice(at, at + 70)}`);
    const [, close, name, attrs, selfClose] = match;
    if (close) { assert.equal(stack.pop()?.name, name, `unbalanced </${name}>`); continue; }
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
    for (const opts of [{}, { mono: true }, { dark: true }, { silhouette: true }]) list.push([`${id} mark ${JSON.stringify(opts)}`, flatMark(id, opts), Boolean(opts.mono || opts.silhouette)]);
    for (const size of [16, 32]) for (const opts of [{}, { mono: true }, { dark: true }]) list.push([`${id} favicon ${size}`, favicon(id, size, opts), Boolean(opts.mono)]);
    list.push([`${id} app light`, appIcon(id), false], [`${id} app dark`, appIcon(id, { theme: 'dark' }), false]);
    for (const state of STATES) list.push([`${id} object ${state}`, object(id, { state }), false]);
    list.push([`${id} hero`, heroObject(id), false]);
  }
  tested.forEach((item, i) => list.push([`tested ${i}`, testedSvg(item, 56), false]));
  return list;
}

// Caixa de um caminho feito só de M, H, V e Z (as formas humanas).
function box(d) {
  let x = 0, y = 0;
  const xs = [], ys = [];
  for (const [, cmd, args] of d.matchAll(/([MHVZ])([^MHVZ]*)/g)) {
    const v = args.trim().split(/[\s,]+/).filter(Boolean).map(Number);
    if (cmd === 'M') [x, y] = v; else if (cmd === 'H') x = v[0]; else if (cmd === 'V') y = v[0];
    if (cmd !== 'Z') { xs.push(x); ys.push(y); }
  }
  return { x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys) };
}
function vertices(d) {
  let x = 0, y = 0;
  const points = [];
  for (const [, cmd, args] of d.matchAll(/([MHVZ])([^MHVZ]*)/g)) {
    const v = args.trim().split(/[\s,]+/).filter(Boolean).map(Number);
    if (cmd === 'M') [x, y] = v; else if (cmd === 'H') x = v[0]; else if (cmd === 'V') y = v[0];
    if (cmd !== 'Z') points.push([x, y]);
  }
  return points;
}
// Strictly inside (points on an edge count as outside).
function inside(poly, x, y) {
  let hit = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) hit = !hit;
  }
  return hit;
}

test('three variants of one family, each with the full set of texts', () => {
  assert.deepEqual(ids, ['v1', 'v2', 'v3']);
  for (const id of ids) {
    const v = variants[id];
    assert.ok(v.thesis && v.object && v.name && v.relation, id);
    assert.equal(v.chain.length, 4, id);
    assert.deepEqual(Object.keys(v.motion).sort(), ['claro', 'confirmacao', 'incerteza'], id);
    assert.equal(critique[id].length, 9, id);
    for (const [key] of criteria) assert.ok(scores[id][key] >= 1 && scores[id][key] <= 5, `${id} ${key}`);
  }
  assert.equal(criteria.length, 10);
  assert.ok(verdict.length >= 4);
});

test('every symbol is a well-formed, self-contained SVG', () => {
  for (const [label, svg] of everySvg()) {
    parse(svg);
    const rest = svg.replaceAll('http://www.w3.org/2000/svg', '');
    assert.doesNotMatch(rest, /https?:\/\//i, `${label}: no external URL`);
    for (const [, ref] of rest.matchAll(/url\(\s*['"]?([^)'"]*)/g)) assert.match(ref, /^(#|%23)/, `${label}: url(${ref})`);
    for (const [, ref] of rest.matchAll(/href="([^"]*)"/g)) assert.match(ref, /^(#|data:)/, `${label}: href`);
  }
});

test('the decision is the only colour and always lives inside [data-decisao]; mono and silhouette have none', () => {
  for (const [label, svg, noColour] of everySvg()) {
    for (const node of parse(svg)) {
      for (const key of ['fill', 'stroke', 'stop-color']) {
        const value = (node.attr[key] || '').toLowerCase();
        if (!DECISION.has(value)) continue;
        assert.ok(!noColour, `${label}: no magenta in mono or silhouette`);
        assert.ok([node, ...node.ancestors].some(n => 'data-decisao' in n.attr), `${label}: <${node.name} ${key}="${value}"> outside [data-decisao]`);
      }
    }
  }
});

test('the lens and the human element never overlap: the system stops at the decision and never contains it', () => {
  for (const id of ids) {
    const { lens: l, human } = MARK[id];
    const lens = { x0: l.cx - l.w, x1: l.cx + (l.wR ?? l.w), y0: l.t, y1: l.b };
    const poly = vertices(human);
    // No point strictly inside the lens's box may fall strictly inside the human shape (touching is allowed).
    for (let x = lens.x0 + .25; x < lens.x1; x += .25) {
      for (let y = lens.y0 + .25; y < lens.y1; y += .25) assert.ok(!inside(poly, x, y), `${id}: human shape inside the lens area at ${x},${y}`);
    }
  }
  // v2 and v3 stop before the human element with a visible gap; v1 rests on the rail.
  const v2 = MARK.v2.lens, step = box(MARK.v2.human);
  assert.ok(step.x1 - 8 >= v2.cx + v2.w + 6, 'v2: a clear gap before the marco');
  assert.ok(box(MARK.v3.human).x0 >= MARK.v3.lens.cx + 5, 'v3: a clear gap before the threshold');
});

test('the focus converges on a single point, on the human side', () => {
  for (const id of ids) {
    const svg = object(id);
    const out = svg.slice(svg.indexOf('class="rays-out"'), svg.indexOf('class="focus-spot'));
    const ends = [...out.matchAll(/d="M[\d.]+ [\d.]+L([\d.]+) ([\d.]+)"/g)].map(m => `${m[1]},${m[2]}`);
    assert.equal(ends.length, 3, id);
    assert.equal(new Set(ends).size, 1, `${id}: the converging rays share one focus`);
  }
});

test('favicons have their own grid; the exported icons match the geometry', async () => {
  for (const id of ids) {
    assert.match(favicon(id, 16), /viewBox="0 0 16 16"/);
    assert.match(favicon(id, 32), /viewBox="0 0 32 32"/);
  }
  const dir = new URL('../brand-lab/round-2/icons/', import.meta.url);
  const files = iconFiles();
  assert.deepEqual((await readdir(dir)).sort(), Object.keys(files).sort());
  for (const [name, content] of Object.entries(files)) assert.equal(await readFile(new URL(name, dir), 'utf8'), content + '\n', name);
});

test('round 2 stays outside the site and is not indexed', async () => {
  const build = await readFile(new URL('../scripts/build.mjs', import.meta.url), 'utf8');
  assert.doesNotMatch(build.match(/const allowed=\[[^\]]*\]/)[0], /brand-lab/);
  assert.match(await readFile(new URL('../brand-lab/round-2/index.html', import.meta.url), 'utf8'), /<meta name="robots" content="noindex, nofollow">/);
});
