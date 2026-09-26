/* Brand lab · Ronda 4 — compõe a página a partir de symbols.js e content.js. A 3·1 (controlo) e a 3·2 (original)
   vêm da ronda 3, só para comparar; a ronda 3 não é alterada.
   Movimento: estados (data-state) com transições CSS finitas e poses em dados, sempre para trás da paragem. */
import { ids, POSES, mark, flatMark, favicon, appIcon, object, heroObject, studies, studySvg, lookalikes, lookalikeSvg } from './symbols.js';
import * as R3 from '../round-3/symbols.js';
import { hero, intro, criteria, finalists as F, questions, critique, scores, gate } from './content.js';

const esc = value => String(value).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const dataUrl = svg => 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
let counter = 0;
const uid = prefix => `${prefix}${++counter}_`;

const img = (svg, w, alt = '', h = w) => `<img src="${dataUrl(svg)}" width="${w}" height="${h}" ${alt ? `alt="${esc(alt)}"` : 'alt="" aria-hidden="true"'} decoding="sync">`;
const zoom = (svg, size, scale, label) => `<figure class="px"><canvas width="${size}" height="${size}" data-src="${dataUrl(svg)}" style="width:${size * scale}px;height:${size * scale}px" role="img" aria-label="${esc(label)}"></canvas><figcaption>${size} px, ×${scale}</figcaption></figure>`;

// Tudo o que se compara: as três finalistas e os dois controlos da ronda 3.
const ROWS = {
  controlo: { n: '3·1', name: 'Marco plantado (controlo)', M: R3, id: 'plantado' },
  original: { n: '3·2', name: 'Superfície de imagem (original)', M: R3, id: 'imagem' },
  ...Object.fromEntries(ids.map(id => [id, { n: F[id].n, name: F[id].name, M: { flatMark, favicon, appIcon, object, mark }, id }])),
};
const R = k => ROWS[k];
const markOf = (k, o = {}) => R(k).M.flatMark(R(k).id, { uid: uid('m'), ...o });
const favOf = (k, size, o = {}) => R(k).M.favicon(R(k).id, size, o);
const objOf = (k, state, extra = {}) => R(k).M.object(R(k).id, { uid: uid(`o${R(k).id}`), state, label: `${R(k).n} · ${R(k).name}`, ...extra });
// Recorte do intervalo no sinal plano (mesma janela em todos: 10/64 atrás do vértice, 16 acima do eixo).
function gapCrop(k, o = {}) {
  const L = R(k).M.mark(R(k).id).L;
  const vb = `${L.rear - 10} ${L.cy - 16} 26 42`;
  return markOf(k, o).replace(/viewBox="[^"]*"/, `viewBox="${vb}"`);
}

const stateName = { normal: 'normal', foco: 'caso claro', incerteza: 'incerteza', confirmacao: 'confirmação humana', confirmado: 'confirmado', entrada: 'evento', ajusta: 'reação', aproxima: 'aproximação' };
const obj = (id, state, extra = {}) => object(id, { uid: uid(`o${id}`), state, label: `${F[id].n} · ${F[id].name} — ${stateName[state]}`, ...extra });
const STATES = [['normal', 'Normal'], ['foco', 'Caso claro'], ['incerteza', 'Incerteza'], ['confirmado', 'Confirmação humana']];
const FILMS = {
  claro: [['entrada', 'A lente aproxima-se, difusa'], ['ajusta', 'Ganha foco'], ['aproxima', 'Desliza no rail'], ['foco', 'Pára; só a luz atravessa; a face acende'], ['foco', 'Silêncio']],
  incerteza: [['entrada', 'A lente aproxima-se'], ['ajusta', 'Foco incompleto'], ['incerteza', 'Hesita uma vez', true], ['incerteza', 'Pára mais cedo; a luz não chega'], ['incerteza', 'Silêncio']],
  confirmacao: [['foco', 'A lente está parada'], ['confirmacao', 'O marco responde uma vez'], ['confirmado', 'Estado final'], ['confirmado', 'Silêncio']],
};
const FILM_TITLE = { claro: 'Caso claro', incerteza: 'Incerteza', confirmacao: 'Confirmação humana' };
const SEQUENCES = {
  claro: [[0, 'entrada'], [180, 'ajusta'], [460, 'aproxima'], [900, 'foco']],
  incerteza: [[0, 'entrada'], [180, 'ajusta'], [460, 'incerteza']],
  confirmacao: [[0, 'foco'], [60, 'confirmacao'], [1000, 'confirmado']],
};
const SETTLE = { claro: 2300, incerteza: 2050, confirmacao: 1100 };

const wordmark = (id, { size = 'l', dark = false } = {}) => `<div class="lockup lockup-${size}${dark ? ' on-dark' : ''}">${img(flatMark(id, { dark, uid: uid('wm') }), size === 'l' ? 48 : size === 'm' ? 34 : 26)}<span class="wm">Mail Reply Assistant</span></div>`;
const tab = (svg16, dark) => `<div class="tab${dark ? ' tab-dark' : ''}">${img(svg16, 16)}<span>Mail Reply Assistant</span><span class="tab-x" aria-hidden="true">×</span></div>`;
const headerTest = (id, narrow = false) => `<div class="hdr${narrow ? ' hdr-narrow' : ''}"><span class="hdr-brand">${img(flatMark(id, { uid: uid('hd') }), narrow ? 26 : 30)}<span class="wm">Mail Reply Assistant</span></span>${narrow ? '' : '<span class="hdr-nav"><span>Como funciona</span><span>Quando pára</span></span>'}<span class="cta" data-decisao>${narrow ? 'Avaliar' : 'Avaliar a minha loja'}</span></div>`;
const heroTest = id => `<div class="hero-test hero-${id}">
    <div class="hero-copy"><p class="hero-cat">${esc(hero.category)}</p><p class="hero-h1">${esc(hero.title)}</p><p class="hero-lead">${esc(hero.lead)}</p>
      <p class="hero-actions"><span class="cta cta-big" data-decisao>${esc(hero.cta)}</span><span class="hero-link">Quando pára ↓</span></p></div>
    <div class="hero-stage">${heroObject(id, { uid: uid(`h${id}`), label: `${F[id].n} · ${F[id].name}, no hero` }).replace('data-state="normal"', 'data-state="foco" data-still')}<p class="hero-line">Tudo até à <span data-decisao>decisão.</span></p></div>
  </div>`;
const motionStage = (id, compact = false) => `<div class="motion${compact ? ' motion-compact' : ''}" data-dir="${id}">
  <div class="motion-stage">${obj(id, 'foco', { attrs: 'data-motion data-still' })}</div>
  <div class="motion-actions" role="group" aria-label="Movimento ${F[id].n}"><button type="button" data-play="claro">Caso claro</button><button type="button" data-play="incerteza">Incerteza</button><button type="button" data-play="confirmacao">Confirmação humana</button></div>
</div>`;
const film = (id, key) => `<div class="film-block"><h4>${FILM_TITLE[key]}</h4><div class="film" aria-label="Passo a passo, ${esc(F[id].n)}, ${FILM_TITLE[key]}">${FILMS[key].map(([s, l, hesita], i) => `<figure>${obj(id, s, { attrs: `data-still${hesita ? ' data-hesita' : ''}` })}<figcaption>${i + 1} · ${esc(l)}</figcaption></figure>`).join('')}</div></div>`;

function section(id) {
  const v = F[id];
  return `<section class="dir" id="${id}" aria-labelledby="${id}-t" data-dir="${id}">
  <header class="dir-head"><p class="kicker"><span class="letter">${v.n}</span>${esc(v.relation)}</p><h2 id="${id}-t">${esc(v.name)}</h2><p class="thesis">${esc(v.thesis)}</p></header>
  <div class="dir-top">
    <figure class="stage stage-big">${obj(id, 'foco', { attrs: 'data-switch data-still' })}
      <div class="state-tabs" role="group" aria-label="Estado do objeto ${v.n}">${STATES.map(([s, l]) => `<button type="button" data-set-state="${s}" aria-pressed="${s === 'foco'}">${l}</button>`).join('')}</div>
      <figcaption>O mesmo vidro e o mesmo rail da 3·2; só muda a face do marco e o intervalo.</figcaption></figure>
    <div class="dir-side">
      <ol class="chain"><li><b>Intervalo</b><span>${esc(v.gap)}</span></li><li><b>Marco</b><span>${esc(v.marker)}</span></li><li><b>Lente</b><span>A da 3·2, fixa: frente 9/64, traseira 4/64, bordo 2,5/64.</span></li></ol>
      <div class="noname"><p class="label">Sem efeitos · silhueta · contorno · 32 · 16</p><div class="noname-row">${img(flatMark(id, { uid: uid('nn') }), 96, `${v.n}, sinal sem efeitos`)}${img(flatMark(id, { silhouette: true, uid: uid('nn') }), 72, `${v.n}, silhueta`)}${img(flatMark(id, { outline: true, uid: uid('nn') }), 72, `${v.n}, contorno`)}${img(favicon(id, 32), 32)}${img(favicon(id, 16), 16)}</div></div>
    </div>
  </div>
  <div class="panels">
    <div class="panel"><h3>Silhueta · contorno · monocromático</h3><div class="mono">
      <span class="sw sw-white">${img(flatMark(id, { silhouette: true, uid: uid('mo') }), 72, `${v.n}, silhueta a preto`)}</span><span class="sw sw-white">${img(flatMark(id, { outline: true, uid: uid('mo') }), 72, `${v.n}, contorno`)}</span><span class="sw sw-white">${img(flatMark(id, { mono: true, uid: uid('mo') }), 72, `${v.n}, monocromático`)}</span><span class="sw sw-ink">${img(flatMark(id, { mono: true, dark: true, uid: uid('mo') }), 72, `${v.n}, invertido`)}</span><span class="sw sw-air">${img(flatMark(id, { uid: uid('mo') }), 72)}</span></div>
      <p class="small">Silhueta a preto · contorno · tinta · invertido · Ar.</p></div>
    <div class="panel"><h3>128 · 32 · 16 px</h3><div class="sizes"><figure>${img(flatMark(id, { uid: uid('sz') }), 128, `${v.n}, 128 px`)}<figcaption>128</figcaption></figure><figure>${img(favicon(id, 32), 32)}<figcaption>32</figcaption></figure><figure>${img(favicon(id, 16), 16)}<figcaption>16</figcaption></figure></div>
      <div class="zooms">${zoom(favicon(id, 32), 32, 4, `${v.n}, 32 px ampliado`)}${zoom(favicon(id, 16), 16, 8, `${v.n}, 16 px ampliado`)}</div></div>
    <div class="panel"><h3>Favicon e app icon</h3><div class="tabs">${tab(favicon(id, 16), false)}${tab(favicon(id, 16, { dark: true }), true)}</div>
      <div class="icons">${img(appIcon(id, { uid: uid('ai') }), 120, `${v.n}, app icon claro`)}${img(appIcon(id, { theme: 'dark', uid: uid('ai') }), 120, `${v.n}, app icon escuro`)}${img(appIcon(id, { uid: uid('ai') }), 60)}${img(appIcon(id, { uid: uid('ai') }), 29)}</div>
      <button type="button" class="ghost" data-favicon="${id}">Ver no separador deste browser</button></div>
    <div class="panel"><h3>Com o nome</h3>${wordmark(id)}${wordmark(id, { size: 's' })}<div class="lockup-dark">${wordmark(id, { size: 'm', dark: true })}</div></div>
  </div>
  <div class="panel panel-wide"><h3>O intervalo, de perto</h3><div class="gap-row"><figure>${img(gapCrop(id, { silhouette: true }), 104, `${v.n}, intervalo em silhueta`, 168)}<figcaption>Silhueta</figcaption></figure><figure>${img(gapCrop(id), 104, `${v.n}, intervalo a cores`, 168)}<figcaption>Cor</figcaption></figure><figure class="close">${obj(id, 'foco', { crop: true, attrs: 'data-still' })}<figcaption>Caso claro: só a luz atravessa</figcaption></figure><figure class="close">${obj(id, 'incerteza', { crop: true, attrs: 'data-still' })}<figcaption>Incerteza: pára mais cedo</figcaption></figure></div></div>
  <div class="panel panel-wide"><h3>O marco, de perto</h3><div class="gap-row"><figure class="close">${obj(id, 'foco', { crop: 'marker', attrs: 'data-still' })}<figcaption>Face e topo do marco, com a luz</figcaption></figure><figure class="close">${obj(id, 'confirmado', { crop: 'marker', attrs: 'data-still' })}<figcaption>Confirmação humana</figcaption></figure><figure>${img(flatMark(id, { outline: true, uid: uid('mk') }).replace(/viewBox="[^"]*"/, `viewBox="${mark(id).L.rear} ${mark(id).top - 4} 20 ${48 + 8 - mark(id).top + 4}"`), 100, `${v.n}, marco em contorno`, 150)}<figcaption>Contorno da face</figcaption></figure></div></div>
  <div class="panel panel-wide"><h3>Header simplificado</h3><div class="hdr-tests">${headerTest(id)}${headerTest(id, true)}</div></div>
  <div class="panel panel-wide"><h3>Hero simplificado <span class="small">— teste do símbolo, com o texto do C1; não é a homepage</span></h3>${heroTest(id)}</div>
  <div class="panel panel-wide"><h3>Estados</h3><div class="states">${STATES.map(([s, l]) => `<figure>${obj(id, s, { attrs: 'data-still' })}<figcaption><b>${l}</b></figcaption></figure>`).join('')}</div></div>
  <div class="panel panel-wide"><h3>Movimento</h3><div class="motion-row">
    <ol class="grammar"><li><b>Caso claro</b> ${esc(v.motion.claro)}</li><li><b>Incerteza</b> ${esc(v.motion.incerteza)}</li><li><b>Confirmação humana</b> ${esc(v.motion.confirmacao)}</li></ol>
    ${motionStage(id)}</div>
    <div class="films">${Object.keys(FILMS).map(k => film(id, k)).join('')}</div></div>
  <div class="panel panel-wide critique"><h3>Autocrítica</h3><dl>${questions.map(([k, q]) => `<div><dt>${esc(q)}</dt><dd>${esc(critique[id][k])}</dd></div>`).join('')}</dl></div>
</section>`;
}

const sheet = (hid, title, introText, body) => `<section class="sheet" id="${hid}" aria-labelledby="${hid}-t"><h2 id="${hid}-t">${title}</h2>${introText ? `<p class="intro-p">${introText}</p>` : ''}${body}</section>`;
const grid = (keys, cell) => `<div class="trio">${keys.map(k => `<figure class="trio-cell${ids.includes(k) ? '' : ' is-base'}"><figcaption><span class="letter">${R(k).n}</span>${esc(R(k).name)}</figcaption>${cell(k)}</figure>`).join('')}</div>`;
const ALL = ['controlo', 'original', ...ids];
const look = size => `<div class="lookalikes" aria-label="Símbolos com que não se pode confundir">${lookalikes.map(([name, inner]) => `<figure>${img(lookalikeSvg(inner, size), size)}${img(lookalikeSvg(inner, 16), 16)}<figcaption>${esc(name)}</figcaption></figure>`).join('')}</div>`;
const versus = (base, text) => `<div class="cmp">${[
  ['Silhueta · 128', k => img(markOf(k, { silhouette: true }), 128, `${R(k).n}, silhueta`)],
  ['Cor · 128', k => img(markOf(k), 128, `${R(k).n}, cor`)],
  ['Intervalo', k => `<span class="pair">${img(gapCrop(k, { silhouette: true }), 52, '', 84)}${img(gapCrop(k), 52, '', 84)}</span>`],
  ['32 · 16', k => `<span class="pair">${img(favOf(k, 32), 32)}${img(favOf(k, 16), 16)}</span>`],
  ['Objeto', k => objOf(k, 'foco', { attrs: 'data-still' })],
].map(([label, cell]) => `<div class="cmp-row cmp-4"><p class="cmp-label">${label}</p>${[base, ...ids].map(k => `<div class="cmp-cell"><span class="cmp-letter">${R(k).n}</span>${cell(k)}</div>`).join('')}</div>`).join('')}</div><p class="note">${text}</p>`;

function sheets() {
  const table = `<table class="scores"><caption>Avaliação do designer, de 1 a 5 — não é uma decisão. Os dois controlos da ronda 3 com a mesma severidade.</caption>
    <thead><tr><th scope="col">Critério</th>${ALL.map(k => `<th scope="col">${esc(R(k).n)}</th>`).join('')}</tr></thead>
    <tbody>${criteria.map(([key, label, q]) => `<tr><th scope="row">${label}<span>${esc(q)}</span></th>${ALL.map(k => `<td data-l="${esc(R(k).n)}"><b>${scores[k][key]}</b></td>`).join('')}</tr>`).join('')}
    <tr class="total"><th scope="row">Total</th>${ALL.map(k => `<td data-l="${esc(R(k).n)}"><b>${criteria.reduce((s, [c]) => s + scores[k][c], 0)}</b><span>de 40</span></td>`).join('')}</tr></tbody></table>`;
  return sheet('intervalo', '1 · Só o intervalo', 'A mesma janela nas cinco: 10/64 atrás do vértice da lente, do eixo até ao chão. Silhueta, cor e o objeto de perto, com a luz a atravessar.',
      grid(ALL, k => `<div class="sil">${img(gapCrop(k, { silhouette: true }), 104, `${R(k).n}, intervalo em silhueta`, 168)}${img(gapCrop(k), 104, '', 168)}</div><div class="close" style="margin-top:12px">${objOf(k, 'foco', { crop: true, attrs: 'data-still' })}</div>`))
    + sheet('silhuetas', '2 · Silhuetas', 'Sem vidro, sem cor. Em baixo, os símbolos com que não se pode confundir — a rampa incluída.',
      grid(ALL, k => `<div class="sil">${img(markOf(k, { silhouette: true }), 150, `${R(k).n}, silhueta`)}${img(markOf(k, { silhouette: true }), 48)}${img(markOf(k, { silhouette: true }), 24)}</div>`) + look(48))
    + sheet('pixeis', '3 · 16 e 32 px', 'Favicons com geometria própria. Em baixo, o raster real ampliado.',
      grid(ALL, k => `<div class="sil">${img(favOf(k, 32), 32)}${img(favOf(k, 16), 16)}${tab(favOf(k, 16), false)}</div><div class="zooms">${zoom(favOf(k, 32), 32, 4, `${R(k).n} 32`)}${zoom(favOf(k, 16), 16, 8, `${R(k).n} 16`)}</div>`))
    + sheet('monocromatico', '4 · Monocromático', 'Sem magenta: a decisão pintada com a tinta.',
      grid(ALL, k => `<div class="sil"><span class="sw sw-white">${img(markOf(k, { mono: true }), 80, `${R(k).n}, monocromático`)}</span><span class="sw sw-ink">${img(markOf(k, { mono: true, dark: true }), 80)}</span><span class="sw sw-white">${img(favOf(k, 16, { mono: true }), 16)}</span></div>`))
    + sheet('objetos', '5 · Objetos', 'Caso claro, parado: a lente pára; só a luz atravessa.', grid(ALL, k => `<div class="big">${objOf(k, 'foco', { attrs: 'data-still' })}</div>`))
    + sheet('movimento', '6 · Movimento', 'Clear case, incerteza e confirmação, lado a lado. Cada sequência corre uma vez e pára (≤ 2,4 s). A matéria nunca atravessa; na confirmação, a lente não se mexe.',
      `<p><button type="button" class="ghost" data-play-all="claro">Caso claro — as três</button> <button type="button" class="ghost" data-play-all="incerteza">Incerteza</button> <button type="button" class="ghost" data-play-all="confirmacao">Confirmação humana</button></p>` + grid(ids, k => motionStage(k, true)))
    + sheet('vs-controlo', '7 · Ronda 4 contra a 3·1 (controlo)', '', versus('controlo', 'A pergunta: ganhámos propriedade suficiente para abandonar a clareza simples da 3·1? A Fenda é a 3·1 com outra lente; o Abrigo só se distingue a 64 px ou mais; a Suave é menos clara e ainda inclina. Resposta desta ronda: não.'))
    + sheet('vs-original', '8 · Ronda 4 contra a 3·2 original', '', versus('original', 'A 3·2 tem o gesto e a rampa. O Abrigo e a Fenda tiram a rampa e, com ela, a maior parte do gesto; a Suave tira metade de cada.') + table);
}

function studiesSection() {
  const verdictName = { referencia: 'Referência', finalista: 'Finalista', eliminado: 'Eliminado' };
  return `<section class="search" id="estudos" aria-labelledby="estudos-t"><h2 id="estudos-t">Doze estudos, só do intervalo</h2>
    <p class="intro-p">Todos derivados da 3·2, com a lente fixa; todos em bruto — silhueta a preto, cor a 128, 32 e 16 px — antes de vidro, luz ou movimento. Em cada um, a mesma pergunta: o vazio parece intencional e protegido, ou parece rampa, encaixe, canal, porta ou interface?</p>
    <ul class="sk-list">${studies.map(s => `<li${s.verdict === 'finalista' ? ' class="kept"' : ''}><span class="sk-marks">${studySvg(s, 64)}${studySvg(s, 64, { silhouette: true })}${studySvg(s, 16)}</span><span><b>${esc(verdictName[s.verdict])} · ${esc(s.name)}</b><span>${esc(s.why)}</span></span></li>`).join('')}</ul></section>`;
}

function page() {
  document.getElementById('conteudo').innerHTML = `<section class="intro" id="inicio" aria-labelledby="intro-t">
      <p class="eyebrow">${esc(intro.eyebrow)}</p>
      <h1 id="intro-t">${esc(intro.title)}</h1>
      <p class="intro-p">${esc(intro.lead)}</p>
      <p class="intro-p">${esc(intro.rule)}</p>
      <p class="chainline">sistema | espaço que deliberadamente não atravessa | <span data-decisao>decisão humana</span></p>
      <div class="lineup">${ids.map(id => `<a class="lineup-card" href="#${id}">${obj(id, 'foco', { attrs: 'data-still' })}<span class="kicker"><span class="letter">${F[id].n}</span>${esc(F[id].relation)}</span><span class="lineup-name">${esc(F[id].name)}</span></a>`).join('')}</div>
      <div class="noname-all" aria-label="As três, sem o nome, e os controlos">${ALL.map(k => `<figure>${img(markOf(k), 96, `${R(k).name} sem o nome`)}<figcaption>${esc(R(k).n)}</figcaption></figure><figure>${img(markOf(k, { silhouette: true }), 56, `${R(k).name} silhueta`)}<figcaption>${esc(R(k).n)} · silhueta</figcaption></figure>`).join('')}</div>
    </section>
    ${studiesSection()}
    ${ids.map(section).join('')}
    ${sheets()}
    <section class="gate" id="portao" aria-labelledby="portao-t"><h2 id="portao-t">Portão de decisão</h2>
      <p class="gate-verdict"><b>${esc(gate.label)}</b></p>
      ${gate.blocks.map(([t, ps]) => `<div class="reco-block"><h3>${esc(t)}</h3>${ps.map(p => `<p>${esc(p)}</p>`).join('')}</div>`).join('')}</section>`;
}

// ---- comportamento --------------------------------------------------------------------------------
const timers = new WeakMap();
function jump(svg, state) {
  svg.setAttribute('data-still', '');
  svg.dataset.state = state;
  svg.getBoundingClientRect();
  requestAnimationFrame(() => requestAnimationFrame(() => svg.removeAttribute('data-still')));
}
function play(svg, scenario) {
  (timers.get(svg) || []).forEach(clearTimeout);
  svg.querySelector('.lens')?.getAnimations().forEach(a => a.cancel());
  const steps = SEQUENCES[scenario];
  if (reduced.matches) { jump(svg, scenario === 'confirmacao' ? 'confirmado' : steps.at(-1)[1]); return Promise.resolve(); }
  svg.setAttribute('data-still', '');
  svg.dataset.state = steps[0][1];
  svg.getBoundingClientRect();
  svg.removeAttribute('data-still');
  timers.set(svg, steps.slice(1).map(([at, state]) => setTimeout(() => {
    svg.dataset.state = state;
    // A hesitação: um só desvio, para trás. Nunca para a frente da paragem.
    if (state === 'incerteza') svg.querySelector('.lens')?.animate([{ transform: 'translateX(0)' }, { transform: 'translateX(-7px)' }, { transform: 'translateX(-2px)' }, { transform: 'translateX(0)' }], { duration: 560, delay: 820, easing: 'ease-in-out' });
  }, at)));
  return new Promise(resolve => setTimeout(resolve, SETTLE[scenario]));
}
document.addEventListener('click', event => {
  const setter = event.target.closest('[data-set-state]');
  if (setter) {
    const figure = setter.closest('.stage'), svg = figure.querySelector('svg[data-switch]');
    if (reduced.matches) jump(svg, setter.dataset.setState); else { svg.removeAttribute('data-still'); svg.dataset.state = setter.dataset.setState; }
    figure.querySelectorAll('[data-set-state]').forEach(b => b.setAttribute('aria-pressed', String(b === setter)));
    return;
  }
  const player = event.target.closest('[data-play]');
  if (player) { play(player.closest('.motion').querySelector('svg[data-motion]'), player.dataset.play); return; }
  const all = event.target.closest('[data-play-all]');
  if (all) { document.querySelectorAll('#movimento .motion svg[data-motion]').forEach(svg => play(svg, all.dataset.playAll)); return; }
  const fav = event.target.closest('[data-favicon]');
  if (fav) {
    document.querySelector('link[rel="icon"]').href = dataUrl(favicon(fav.dataset.favicon, 32));
    document.title = `Mail Reply Assistant · ronda 4 · ${F[fav.dataset.favicon].n}`;
    fav.textContent = 'No separador — veja a aba deste browser';
  }
});

page();
for (const canvas of document.querySelectorAll('canvas[data-src]')) {
  const image = new Image();
  image.onload = () => { const ctx = canvas.getContext('2d'); ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, canvas.width, canvas.height); ctx.drawImage(image, 0, 0, canvas.width, canvas.height); canvas.dataset.ready = '1'; };
  image.src = canvas.dataset.src;
}
document.documentElement.dataset.ready = '1';

function lensEdge(svg) {
  const shift = el => { const t = getComputedStyle(el).transform; return t && t !== 'none' ? new DOMMatrixReadOnly(t).m41 : 0; };
  return { rear: Number(svg.dataset.rear) + shift(svg.querySelector('.lens-move')) + shift(svg.querySelector('.lens')), face: Number(svg.dataset.face) };
}
window.brandLab4 = {
  play: (id, scenario = 'claro') => play(document.querySelector(`#movimento .motion[data-dir="${id}"] svg[data-motion]`), scenario),
  lensEdge: id => lensEdge(document.querySelector(`#movimento .motion[data-dir="${id}"] svg[data-motion]`)),
  sequences: SEQUENCES, settle: SETTLE, poses: POSES,
};
