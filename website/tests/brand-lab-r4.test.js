import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile, readdir } from 'node:fs/promises';
import { ids, SPEC, HINT, POSES, STATES, MODULE, compose, mark, objectGeometry, flatMark, favicon, appIcon, object, heroObject, studies, studySvg, lookalikes, lookalikeSvg } from '../brand-lab/round-4/symbols.js';
import { finalists, questions, critique, criteria, scores, gate } from '../brand-lab/round-4/content.js';
import { iconFiles } from '../brand-lab/round-4/export-icons.mjs';
import { SPEC as R3SPEC } from '../brand-lab/round-3/symbols.js';

// Brand lab, ronda 4 (o intervalo): três refinamentos do mesmo gesto, com a lente da 3·2 fixa. O rail é do sistema; o
// magenta é só o marco, fica em [data-decisao], nunca toca nem cobre a lente, e não tem pé de rampa (abrigo, fenda).
const DECISION = new Set(['#d61f69', '#ec4d8d', '#a8154f', '#f0629c']);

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
    for (const opts of [{}, { mono: true }, { dark: true }, { silhouette: true }, { outline: true }]) list.push([`${id} mark ${JSON.stringify(opts)}`, flatMark(id, opts), Boolean(opts.mono || opts.silhouette || opts.outline)]);
    for (const size of [16, 32]) for (const opts of [{}, { mono: true }, { dark: true }]) list.push([`${id} favicon ${size} ${JSON.stringify(opts)}`, favicon(id, size, opts), Boolean(opts.mono)]);
    list.push([`${id} app light`, appIcon(id), false], [`${id} app dark`, appIcon(id, { theme: 'dark' }), false]);
    for (const state of STATES) list.push([`${id} object ${state}`, object(id, { state }), false], [`${id} gap close-up ${state}`, object(id, { state, crop: true }), false], [`${id} marker close-up ${state}`, object(id, { state, crop: 'marker' }), false]);
    list.push([`${id} hero`, heroObject(id), false]);
  }
  studies.forEach((item, i) => list.push([`study ${i}`, studySvg(item, 56), false], [`study ${i} silhouette`, studySvg(item, 56, { silhouette: true }), true]));
  lookalikes.forEach(([name, inner]) => list.push([`look-alike ${name}`, lookalikeSvg(inner, 48), true]));
  return list;
}

// A face de trás da lente (o ponto mais à direita da lente a cada altura).
const rearAt = (L, y) => L.xcR + Math.sqrt(Math.max(0, L.RR ** 2 - (y - L.cy) ** 2));
// A menor distância horizontal entre o sistema (lente e rail) e a face do marco, na altura em que se enfrentam.
function clearance(c) {
  const { L, spec: s } = c;
  let min = Infinity;
  const from = Math.max(L.top, c.top), to = Math.min(L.bot, c.bot);
  for (let y = from; y <= to; y += (to - from) / 400) min = Math.min(min, c.faceAt(y) - rearAt(L, y));
  // O rail: acaba no vértice traseiro, ou é cortado pelo arco da face traseira.
  for (let y = s.g; y <= s.g + s.t; y += s.t / 40) {
    const railEnd = s.rail === 'cut' ? rearAt(L, y) : s.railTo === 'face' ? c.faceAt(s.g + s.t) - s.gap : (s.railTo === 'rear' ? L.rear : L.corner);
    if (y >= c.top && y <= c.bot) min = Math.min(min, c.faceAt(y) - railEnd);
  }
  return min;
}

test('three refinements of the same gesture: the 3·2 lens stays fixed, only the gap and the marker face change', () => {
  assert.deepEqual(ids, ['abrigo', 'suave', 'fenda']);
  for (const id of ids) {
    assert.deepEqual(SPEC[id].lens, R3SPEC.imagem.lens, `${id}: the 3·2 lens`);
    assert.equal(SPEC[id].vx, R3SPEC.imagem.vx, `${id}: same stop`);
    assert.equal(SPEC[id].gap, MODULE, `${id}: one-module gap`);
    const f = finalists[id];
    assert.ok(f.n && f.name && f.relation && f.thesis && f.gap && f.marker, id);
    assert.deepEqual(Object.keys(f.motion).sort(), ['claro', 'confirmacao', 'incerteza'], id);
    for (const [key] of questions) assert.ok(critique[id][key]?.length > 3, `${id}: ${key}`);
  }
  assert.equal(questions.length, 12);
  assert.ok(studies.length >= 10 && studies.length <= 15, 'a short round: 10–15 studies');
  for (const row of ['controlo', 'original', ...ids]) for (const [key] of criteria) assert.ok(scores[row][key] >= 1 && scores[row][key] <= 5, `${row} ${key}`);
  assert.ok(['A', 'B'].includes(gate.answer));
});

test('no ramp: below the optical axis the human face is vertical (abrigo, fenda) or barely inclined (suave); it never reaches over the lens', () => {
  for (const id of ids) {
    const c = mark(id), { L } = c;
    const below = [];
    for (let y = L.cy; y <= c.bot; y += .5) below.push(c.faceAt(y));
    const drift = Math.max(...below) - Math.min(...below);
    if (id === 'suave') assert.ok(drift < 2.5, `suave: gentle (${drift.toFixed(2)})`);
    else assert.ok(drift < 1e-9, `${id}: vertical below the axis (${drift})`);
    for (let y = c.top; y <= c.bot; y += .5) assert.ok(c.faceAt(y) > L.rear + 1, `${id}: the marker never reaches over the lens at y=${y}`);
  }
  // The original 3·2 face, for contrast, runs 5.5/64 toward the lens below the axis: the ramp.
});

test('every symbol is a well-formed, self-contained SVG', () => {
  for (const [label, svg] of everySvg()) {
    parse(svg);
    const rest = svg.replaceAll('http://www.w3.org/2000/svg', '');
    assert.doesNotMatch(rest, /https?:\/\//i, `${label}: no external URL`);
    assert.doesNotMatch(rest, /NaN|Infinity/, `${label}: no broken numbers`);
    for (const [, ref] of rest.matchAll(/url\(\s*['"]?([^)'"]*)/g)) assert.match(ref, /^(#|%23)/, `${label}: url(${ref})`);
    for (const [, ref] of rest.matchAll(/href="([^"]*)"/g)) assert.match(ref, /^(#|data:)/, `${label}: href`);
  }
});

test('the decision is the only colour and always lives inside [data-decisao]; mono, silhouette and outline have none', () => {
  for (const [label, svg, noColour] of everySvg()) {
    for (const node of parse(svg)) {
      for (const key of ['fill', 'stroke', 'stop-color']) {
        const value = (node.attr[key] || '').toLowerCase();
        if (!DECISION.has(value)) continue;
        assert.ok(!noColour, `${label}: no magenta in mono, silhouette or outline`);
        assert.ok([node, ...node.ancestors].some(n => 'data-decisao' in n.attr), `${label}: <${node.name} ${key}="${value}"> outside [data-decisao]`);
      }
    }
  }
});

test('the rail belongs to the system: it is ink, never magenta', () => {
  for (const id of ids) {
    const nodes = parse(flatMark(id));
    const rail = nodes.find(n => n.name === 'path' && n.attr.d === mark(id).rail);
    assert.ok(rail, id);
    assert.equal(rail.attr.fill, '#0f1822', `${id}: rail in ink`);
    assert.ok(!rail.ancestors.some(n => 'data-decisao' in n.attr), `${id}: rail outside the decision`);
  }
});

test('the lens and the rail never reach the marker: the gap holds at 64, 32 and 16 px and in the object', () => {
  const cases = [];
  for (const id of ids) {
    cases.push([`${id} 64`, mark(id), SPEC[id].gap]);
    cases.push([`${id} 32`, compose(HINT[id][32]), HINT[id][32].gap]);
    cases.push([`${id} 16`, compose(HINT[id][16]), HINT[id][16].gap]);
    cases.push([`${id} object`, objectGeometry(id), SPEC[id].gap * 5]);
  }
  for (const [label, c, gap] of cases) {
    // No eixo, o intervalo é exatamente o intervalo canónico.
    assert.ok(Math.abs(c.faceAt(c.L.cy) - c.L.rear - gap) < 1e-9, `${label}: canonical gap on the axis`);
    assert.ok(clearance(c) >= gap - 1e-6, `${label}: clearance ${clearance(c).toFixed(3)} < ${gap}`);
    // O marco levanta-se acima do eixo ótico: o foco pousa-lhe na face, não na aresta.
    assert.ok(c.top < c.L.cy - 1e-9, `${label}: the marker rises above the optical axis`);
  }
});

test('the gap is a proportion of the mark, and survives 16 px on whole pixels', () => {
  for (const id of ids) {
    assert.equal(SPEC[id].gap % (MODULE / 2), 0, `${id}: gap in half-modules`);
    const h = HINT[id][16];
    assert.ok(h.gap >= 1.5, `${id}: at least 1.5 px at 16 px`);
    assert.ok(Number.isInteger(h.g) && Number.isInteger(h.t) && Number.isInteger(h.g - h.marker.up), `${id}: rail and marker top on whole pixels`);
    if (h.marker.type !== 'petzval') assert.ok(Number.isInteger(h.vx + h.gap), `${id}: vertical face on a whole pixel`);
  }
});

test('motion: the lens only moves back from the stop, stops earlier under uncertainty, and never moves on confirmation', () => {
  for (const id of ids) {
    const p = POSES[id];
    assert.deepEqual(Object.keys(p).sort(), [...STATES].sort(), id);
    for (const [state, x] of Object.entries(p)) assert.ok(x <= 0, `${id} ${state}: never past the stop`);
    for (const state of ['normal', 'foco', 'confirmacao', 'confirmado']) assert.equal(p[state], 0, `${id} ${state}: at the stop`);
    assert.ok(p.incerteza < 0 && p.incerteza > p.aproxima, `${id}: uncertainty stops earlier, after approaching`);
    // Mesmo a hesitação (7 px para trás) nunca leva a lente à frente da paragem.
    const svg = object(id, { state: 'foco' });
    for (const [k, v] of Object.entries(p)) assert.match(svg, new RegExp(`--p-${k}:${v}px`), `${id}: pose ${k} in the object`);
  }
});

test('the light lands on the marker face; the diverging rays never reach it', () => {
  for (const id of ids) {
    const c = objectGeometry(id), svg = object(id);
    const out = svg.slice(svg.indexOf('class="rays-out"'), svg.indexOf('class="focus-spot'));
    const ends = [...out.matchAll(/d="M[\d.]+ [\d.]+L([\d.]+) ([\d.]+)"/g)].map(m => [Number(m[1]), Number(m[2])]);
    assert.ok(ends.length >= 3, id);
    for (const [x, y] of ends) assert.ok(Math.abs(x - c.faceAt(y)) < .02, `${id}: ray ends on the face (${x}, ${y})`);
    assert.equal(new Set(ends.map(e => e.join())).size, 1, `${id}: one focus, on the axis`);
    const div = svg.slice(svg.indexOf('class="rays-div"'), svg.indexOf('</g>', svg.indexOf('class="rays-div"')));
    for (const m of div.matchAll(/d="M[\d.]+ [\d.]+L([\d.]+) ([\d.]+)"/g)) assert.ok(Number(m[1]) < c.faceAt(c.L.cy) - 10, `${id}: diverging ray stays short of the marker`);
  }
});

test('favicons have their own grid; the exported icons match the geometry', async () => {
  for (const id of ids) {
    assert.match(favicon(id, 16), /viewBox="0 0 16 16"/);
    assert.match(favicon(id, 32), /viewBox="0 0 32 32"/);
  }
  const dir = new URL('../brand-lab/round-4/icons/', import.meta.url);
  const files = iconFiles();
  assert.deepEqual((await readdir(dir)).sort(), Object.keys(files).sort());
  for (const [name, content] of Object.entries(files)) assert.equal(await readFile(new URL(name, dir), 'utf8'), content + '\n', name);
});

test('round 4 stays outside the site and is not indexed', async () => {
  const build = await readFile(new URL('../scripts/build.mjs', import.meta.url), 'utf8');
  assert.doesNotMatch(build.match(/const allowed=\[[^\]]*\]/)[0], /brand-lab/);
  assert.match(await readFile(new URL('../brand-lab/round-4/index.html', import.meta.url), 'utf8'), /<meta name="robots" content="noindex, nofollow">/);
});
