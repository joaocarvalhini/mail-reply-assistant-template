/* Brand lab · Ronda 3 — compõe a página a partir de symbols.js e content.js.
   Movimento: estados (data-state) com transições CSS finitas e poses em dados (POSES, só para trás da paragem):
   evento → reação → transformação → estado final → silêncio. */
import { ids, SPEC, POSES, flatMark, favicon, appIcon, object, heroObject, sketches, sketchPasses, sketchSvg, lookalikes, lookalikeSvg } from './symbols.js';
import { flatMark as r2Mark, favicon as r2Favicon, appIcon as r2AppIcon, object as r2Object } from '../round-2/symbols.js';
import { hero, intro, criteria, refinements as R, questions, critique, scores, baselineName, gapNotes, gate } from './content.js';

const esc = value => String(value).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const dataUrl = svg => 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
let counter = 0;
const uid = prefix => `${prefix}${++counter}_`;

const img = (svg, size, alt = '') => `<img src="${dataUrl(svg)}" width="${size}" height="${size}" ${alt ? `alt="${esc(alt)}"` : 'alt="" aria-hidden="true"'} decoding="sync">`;
const zoom = (svg, size, scale, label) => `<figure class="px"><canvas width="${size}" height="${size}" data-src="${dataUrl(svg)}" style="width:${size * scale}px;height:${size * scale}px" role="img" aria-label="${esc(label)}"></canvas><figcaption>${size} px, ×${scale}</figcaption></figure>`;
const stateName = { normal: 'normal', foco: 'caso claro', incerteza: 'incerteza', confirmacao: 'confirmação humana', confirmado: 'confirmado', entrada: 'evento', ajusta: 'reação', aproxima: 'aproximação' };
const obj = (id, state, extra = {}) => object(id, { uid: uid(`o${id}`), state, label: `${R[id].n} · ${R[id].name} — ${stateName[state]}`, ...extra });
const STATES = [['normal', 'Normal'], ['foco', 'Caso claro'], ['incerteza', 'Incerteza'], ['confirmado', 'Confirmação humana']];
const FILMS = {
  claro: [['entrada', 'Evento: a informação entra, difusa'], ['ajusta', 'Reação: a lente ganha foco'], ['aproxima', 'Transformação: desliza no rail'], ['foco', 'Pára à beira do intervalo; a luz chega à face do marco'], ['foco', 'Silêncio']],
  incerteza: [['entrada', 'Evento: a informação entra'], ['ajusta', 'Foco incompleto'], ['incerteza', 'Hesita uma vez', true], ['incerteza', 'Pára mais cedo; a luz não chega'], ['incerteza', 'Silêncio']],
  confirmacao: [['foco', 'A lente está parada'], ['confirmacao', 'O marco responde uma vez'], ['confirmado', 'Estado final'], ['confirmado', 'Silêncio']],
};
const FILM_TITLE = { claro: 'Caso claro', incerteza: 'Incerteza', confirmacao: 'Confirmação humana' };

// Sequências (ms desde o evento); todas acabam em ≤ 2,4 s e em silêncio.
const SEQUENCES = {
  claro: [[0, 'entrada'], [180, 'ajusta'], [460, 'aproxima'], [900, 'foco']],
  incerteza: [[0, 'entrada'], [180, 'ajusta'], [460, 'incerteza']],
  confirmacao: [[0, 'foco'], [60, 'confirmacao'], [1000, 'confirmado']],
};
const SETTLE = { claro: 2300, incerteza: 2050, confirmacao: 1100 };

const framed = id => Boolean(SPEC[id].frame);
const wordmark = (id, { size = 'l', dark = false } = {}) => `<div class="lockup lockup-${size}${dark ? ' on-dark' : ''}">${img(flatMark(id, { dark, uid: uid('wm') }), size === 'l' ? 48 : size === 'm' ? 34 : 26)}<span class="wm">Mail Reply Assistant</span></div>`;
const tab = (svg16, dark) => `<div class="tab${dark ? ' tab-dark' : ''}">${img(svg16, 16)}<span>Mail Reply Assistant</span><span class="tab-x" aria-hidden="true">×</span></div>`;
const headerTest = (id, narrow = false) => `<div class="hdr${narrow ? ' hdr-narrow' : ''}"><span class="hdr-brand">${img(flatMark(id, { uid: uid('hd') }), narrow ? 26 : 30)}<span class="wm">Mail Reply Assistant</span></span>${narrow ? '' : '<span class="hdr-nav"><span>Como funciona</span><span>Quando pára</span></span>'}<span class="cta" data-decisao>${narrow ? 'Avaliar' : 'Avaliar a minha loja'}</span></div>`;

function heroTest(id) {
  return `<div class="hero-test hero-${id}">
    <div class="hero-copy"><p class="hero-cat">${esc(hero.category)}</p><p class="hero-h1">${esc(hero.title)}</p><p class="hero-lead">${esc(hero.lead)}</p>
      <p class="hero-actions"><span class="cta cta-big" data-decisao>${esc(hero.cta)}</span><span class="hero-link">Quando pára ↓</span></p></div>
    <div class="hero-stage">${heroObject(id, { uid: uid(`h${id}`), label: `${R[id].n} · ${R[id].name}, no hero` }).replace('data-state="normal"', 'data-state="foco" data-still')}<p class="hero-line">Tudo até à <span data-decisao>decisão.</span></p></div>
  </div>`;
}

const motionStage = (id, compact = false) => `<div class="motion${compact ? ' motion-compact' : ''}" data-dir="${id}">
  <div class="motion-stage">${obj(id, 'foco', { attrs: 'data-motion data-still' })}</div>
  <div class="motion-actions" role="group" aria-label="Movimento ${R[id].n}"><button type="button" data-play="claro">Caso claro</button><button type="button" data-play="incerteza">Incerteza</button><button type="button" data-play="confirmacao">Confirmação humana</button></div>
</div>`;
const film = (id, key) => `<div class="film-block"><h4>${FILM_TITLE[key]}</h4><div class="film" aria-label="Passo a passo, ${esc(R[id].n)}, ${FILM_TITLE[key]}">${FILMS[key].map(([s, l, hesita], i) => `<figure>${obj(id, s, { attrs: `data-still${hesita ? ' data-hesita' : ''}` })}<figcaption>${i + 1} · ${esc(l)}</figcaption></figure>`).join('')}</div></div>`;

function section(id) {
  const v = R[id];
  const fr = framed(id) ? ' <span class="small">— sinal enquadrado: o quadro faz parte do sinal</span>' : '';
  return `<section class="dir" id="${id}" aria-labelledby="${id}-t" data-dir="${id}">
  <header class="dir-head"><p class="kicker"><span class="letter">${v.n}</span>${esc(v.relation)}</p><h2 id="${id}-t">${esc(v.name)}</h2><p class="thesis">${esc(v.thesis)}</p></header>
  <div class="dir-top">
    <figure class="stage stage-big">${obj(id, 'foco', { attrs: 'data-switch data-still' })}
      <div class="state-tabs" role="group" aria-label="Estado do objeto ${v.n}">${STATES.map(([s, l]) => `<button type="button" data-set-state="${s}" aria-pressed="${s === 'foco'}">${l}</button>`).join('')}</div>
      <figcaption>${esc(v.object)}</figcaption></figure>
    <div class="dir-side">
      <ol class="chain">${v.parts.map(([k, t]) => `<li><b>${esc(k)}</b><span>${esc(t)}</span></li>`).join('')}</ol>
      <div class="noname"><p class="label">Sem efeitos · silhueta · contorno · 32 · 16${fr}</p><div class="noname-row">${img(flatMark(id, { uid: uid('nn') }), 96, `${v.n}, sinal sem efeitos`)}${img(flatMark(id, { silhouette: true, uid: uid('nn') }), 72, `${v.n}, silhueta`)}${img(flatMark(id, { outline: true, uid: uid('nn') }), 72, `${v.n}, contorno`)}${img(favicon(id, 32), 32)}${img(favicon(id, 16), 16)}</div></div>
    </div>
  </div>
  <div class="panels">
    <div class="panel"><h3>Silhueta · contorno · monocromático</h3><div class="mono">
      <span class="sw sw-white">${img(flatMark(id, { silhouette: true, uid: uid('mo') }), 72, `${v.n}, silhueta a preto`)}</span><span class="sw sw-white">${img(flatMark(id, { outline: true, uid: uid('mo') }), 72, `${v.n}, contorno`)}</span><span class="sw sw-white">${img(flatMark(id, { mono: true, uid: uid('mo') }), 72, `${v.n}, monocromático`)}</span><span class="sw sw-ink">${img(flatMark(id, { mono: true, dark: true, uid: uid('mo') }), 72, `${v.n}, invertido`)}</span><span class="sw sw-air">${img(flatMark(id, { uid: uid('mo') }), 72)}</span><span class="sw sw-paper">${img(flatMark(id, { uid: uid('mo') }), 72)}</span></div>
      <p class="small">Silhueta a preto · contorno · tinta · invertido · Ar · Papel.</p></div>
    <div class="panel"><h3>128 · 32 · 16 px</h3><div class="sizes"><figure>${img(flatMark(id, { uid: uid('sz') }), 128, `${v.n}, 128 px`)}<figcaption>128</figcaption></figure><figure>${img(favicon(id, 32), 32)}<figcaption>32</figcaption></figure><figure>${img(favicon(id, 16), 16)}<figcaption>16</figcaption></figure></div>
      <div class="zooms">${zoom(favicon(id, 32), 32, 4, `${v.n}, 32 px ampliado`)}${zoom(favicon(id, 16), 16, 8, `${v.n}, 16 px ampliado`)}</div></div>
    <div class="panel"><h3>Favicon e app icon</h3><div class="tabs">${tab(favicon(id, 16), false)}${tab(favicon(id, 16, { dark: true }), true)}</div>
      <div class="icons">${img(appIcon(id, { uid: uid('ai') }), 120, `${v.n}, app icon claro`)}${img(appIcon(id, { theme: 'dark', uid: uid('ai') }), 120, `${v.n}, app icon escuro`)}${img(appIcon(id, { uid: uid('ai') }), 60)}${img(appIcon(id, { theme: 'dark', uid: uid('ai') }), 60)}${img(appIcon(id, { uid: uid('ai') }), 29)}</div>
      <button type="button" class="ghost" data-favicon="${id}">Ver no separador deste browser</button></div>
    <div class="panel"><h3>Com o nome</h3>${wordmark(id)}${wordmark(id, { size: 's' })}<div class="lockup-dark">${wordmark(id, { size: 'm', dark: true })}</div></div>
  </div>
  <div class="panel panel-wide"><h3>Header simplificado</h3><div class="hdr-tests">${headerTest(id)}${headerTest(id, true)}</div></div>
  <div class="panel panel-wide"><h3>Hero simplificado <span class="small">— teste do símbolo, com o texto do C1; não é a homepage</span></h3>${heroTest(id)}</div>
  <div class="panel panel-wide"><h3>Lente e marco, de perto <span class="small">— ${esc(v.gapKind)}</span></h3><div class="gap-row"><figure class="close">${obj(id, 'foco', { crop: true, attrs: 'data-still' })}<figcaption>Caso claro: a luz atravessa o intervalo</figcaption></figure><figure class="close">${obj(id, 'incerteza', { crop: true, attrs: 'data-still' })}<figcaption>Incerteza: pára mais cedo</figcaption></figure><figure class="close">${obj(id, 'confirmado', { crop: true, attrs: 'data-still' })}<figcaption>Confirmação humana</figcaption></figure><figure>${img(flatMark(id, { silhouette: true, uid: uid('gp') }), 150, `${v.n}, silhueta do intervalo`)}<figcaption>Silhueta: o intervalo como forma</figcaption></figure></div></div>
  <div class="panel panel-wide"><h3>Estados</h3><div class="states">${STATES.map(([s, l]) => `<figure>${obj(id, s, { attrs: 'data-still' })}<figcaption><b>${l}</b></figcaption></figure>`).join('')}</div></div>
  <div class="panel panel-wide"><h3>Movimento</h3><div class="motion-row">
    <ol class="grammar"><li><b>Caso claro</b> ${esc(v.motion.claro)}</li><li><b>Incerteza</b> ${esc(v.motion.incerteza)}</li><li><b>Confirmação humana</b> ${esc(v.motion.confirmacao)}</li></ol>
    ${motionStage(id)}</div>
    <div class="films">${Object.keys(FILMS).map(k => film(id, k)).join('')}</div></div>
  <div class="panel panel-wide critique"><h3>Autocrítica</h3><dl>${questions.map(([k, q]) => `<div><dt>${esc(q)}</dt><dd>${esc(critique[id][k])}</dd></div>`).join('')}</dl></div>
</section>`;
}

const sheet = (hid, title, introText, body) => `<section class="sheet" id="${hid}" aria-labelledby="${hid}-t"><h2 id="${hid}-t">${title}</h2>${introText ? `<p class="intro-p">${introText}</p>` : ''}${body}</section>`;
const trio = (cell, base) => `<div class="trio">${base ? `<figure class="trio-cell is-base"><figcaption><span class="letter">R2</span>${baselineName} (base)</figcaption>${base()}</figure>` : ''}${ids.map(id => `<figure class="trio-cell"><figcaption><span class="letter">${R[id].n}</span>${esc(R[id].name)}</figcaption>${cell(id)}</figure>`).join('')}</div>`;
const look = size => `<div class="lookalikes" aria-label="Símbolos com que não se pode confundir">${lookalikes.map(([name, inner]) => `<figure>${img(lookalikeSvg(inner, size), size)}${img(lookalikeSvg(inner, 16), 16)}<figcaption>${esc(name)}</figcaption></figure>`).join('')}</div>`;

function sheets() {
  const rows = ['base', ...ids];
  const name = k => k === 'base' ? baselineName : `${R[k].n} · ${R[k].name}`;
  const table = `<table class="scores"><caption>Avaliação do designer, de 1 a 5 — não é uma decisão. A ${baselineName} é reavaliada com a mesma severidade.</caption>
    <thead><tr><th scope="col">Critério</th>${rows.map(k => `<th scope="col">${esc(name(k))}</th>`).join('')}</tr></thead>
    <tbody>${criteria.map(([key, label, q]) => `<tr><th scope="row">${label}<span>${esc(q)}</span></th>${rows.map(k => `<td data-l="${esc(name(k))}"><b>${scores[k][key]}</b></td>`).join('')}</tr>`).join('')}
    <tr class="total"><th scope="row">Total</th>${rows.map(k => `<td data-l="${esc(name(k))}"><b>${criteria.reduce((s, [c]) => s + scores[k][c], 0)}</b><span>de 50</span></td>`).join('')}</tr></tbody></table>`;
  return sheet('silhuetas', 'Só silhuetas', 'Sem vidro, sem cor, sem efeitos: a forma tem de se aguentar sozinha. Em baixo, os símbolos com que não se pode confundir, no mesmo tamanho.',
      trio(id => `<div class="sil">${img(flatMark(id, { silhouette: true, uid: uid('sl') }), 160, `${R[id].n}, silhueta`)}${img(flatMark(id, { silhouette: true, uid: uid('sl') }), 48)}${img(flatMark(id, { silhouette: true, uid: uid('sl') }), 24)}</div>`,
        () => `<div class="sil">${img(r2Mark('v2', { silhouette: true }), 160, `${baselineName}, silhueta`)}${img(r2Mark('v2', { silhouette: true }), 48)}${img(r2Mark('v2', { silhouette: true }), 24)}</div>`) + look(48))
    + sheet('pixeis', '16 e 32 px', 'Os favicons têm geometria própria (a lente cheia a 16 px). Em baixo, o raster real ampliado.',
      trio(id => `<div class="sil">${img(favicon(id, 32), 32)}${img(favicon(id, 16), 16)}${tab(favicon(id, 16), false)}</div><div class="zooms">${zoom(favicon(id, 32), 32, 4, `${R[id].n} 32`)}${zoom(favicon(id, 16), 16, 8, `${R[id].n} 16`)}</div>`,
        () => `<div class="sil">${img(r2Favicon('v2', 32), 32)}${img(r2Favicon('v2', 16), 16)}${tab(r2Favicon('v2', 16), false)}</div><div class="zooms">${zoom(r2Favicon('v2', 32), 32, 4, `${baselineName} 32`)}${zoom(r2Favicon('v2', 16), 16, 8, `${baselineName} 16`)}</div>`))
    + sheet('intervalo', 'Intervalo e marco', 'A mesma pergunta nas quatro: o que é o espaço entre o sistema e a decisão? Silhueta, de perto, e o que o intervalo quer dizer.',
      trio(id => `<div class="sil">${img(flatMark(id, { silhouette: true, uid: uid('iv') }), 120, `${R[id].n}, silhueta`)}</div><div class="close" style="margin-top:12px">${obj(id, 'foco', { crop: true, attrs: 'data-still' })}</div><p class="note"><b>${esc(R[id].gapKind)}.</b> ${esc(gapNotes.find(([k]) => k === R[id].n)[1])}</p>`,
        () => `<div class="sil">${img(r2Mark('v2', { silhouette: true }), 120, `${baselineName}, silhueta`)}</div><p class="note">${esc(gapNotes[0][1])}</p>`))
    + sheet('objetos', 'Objetos grandes', 'Caso claro, parado.', trio(id => `<div class="big">${obj(id, 'foco', { attrs: 'data-still' })}</div>`,
        () => `<div class="big">${r2Object('v2', { uid: uid('r2o'), state: 'foco', attrs: 'data-still' }).replace('class="obj2', 'class="obj2 obj2-base')}</div>`))
    + sheet('monocromatico', 'Monocromático', 'Sem magenta: a decisão pintada com a tinta. Claro, escuro e favicon.',
      trio(id => `<div class="sil"><span class="sw sw-white">${img(flatMark(id, { mono: true, uid: uid('mc') }), 80, `${R[id].n}, monocromático`)}</span><span class="sw sw-ink">${img(flatMark(id, { mono: true, dark: true, uid: uid('mc') }), 80, `${R[id].n}, invertido`)}</span><span class="sw sw-white">${img(favicon(id, 32, { mono: true }), 32)}</span><span class="sw sw-white">${img(favicon(id, 16, { mono: true }), 16)}</span></div>`,
        () => `<div class="sil"><span class="sw sw-white">${img(r2Mark('v2', { mono: true }), 80, `${baselineName}, monocromático`)}</span><span class="sw sw-ink">${img(r2Mark('v2', { mono: true, dark: true }), 80)}</span></div>`))
    + sheet('movimento', 'Movimento, lado a lado', 'Evento → reação → transformação → estado final → silêncio. Cada sequência corre uma vez e pára (≤ 2,4 s). A lente nunca passa da paragem; na confirmação, não se mexe. Com movimento reduzido, os botões mostram logo o estado final.',
      `<p><button type="button" class="ghost" data-play-all="claro">Reproduzir as três — caso claro</button> <button type="button" class="ghost" data-play-all="incerteza">Incerteza</button> <button type="button" class="ghost" data-play-all="confirmacao">Confirmação humana</button></p>` + trio(id => motionStage(id, true)))
    + sheet('comparar', 'Lado a lado', `As três e a ${baselineName} nos mesmos testes.`,
      `<div class="cmp">${[
        ['Objeto', id => obj(id, 'foco', { attrs: 'data-still' })],
        ['Sem o nome · 128', id => img(flatMark(id, { uid: uid('cm') }), 128, `${R[id].n}, 128`)],
        ['32 · 16', id => `<span class="pair">${img(favicon(id, 32), 32)}${img(favicon(id, 16), 16)}</span>`],
        ['App icon', id => `<span class="pair">${img(appIcon(id, { uid: uid('ci') }), 76)}${img(appIcon(id, { theme: 'dark', uid: uid('ci') }), 76)}</span>`],
        ['Com o nome', id => wordmark(id, { size: 's' })],
        ['Header', id => headerTest(id, true)],
      ].map(([label, cell]) => `<div class="cmp-row"><p class="cmp-label">${label}</p>${ids.map(id => `<div class="cmp-cell"><span class="cmp-letter">${R[id].n}</span>${cell(id)}</div>`).join('')}</div>`).join('')}</div>${table}`);
}

function search() {
  return `<section class="search" id="pesquisa" aria-labelledby="pesquisa-t"><h2 id="pesquisa-t">Pesquisa de forma</h2>
    <p class="intro-p">Cerca de 130 esboços em nove passagens, todos testados em bruto primeiro — silhueta a preto, cor e contorno a 128, 32 e 16 px, com o raster ampliado — ao lado dos símbolos que o brief proíbe. Ficam aqui os que explicam as decisões, com o motivo por que saíram. Só os sobreviventes receberam vidro, luz e movimento.</p>
    <div class="passes">${sketchPasses.map(([key, title, text]) => `<div class="pass"><h3>${esc(title)}</h3><p>${esc(text)}</p><ul class="sk-list">${sketches.filter(s => s.pass === key).map(s => `<li><span class="sk-marks">${sketchSvg(s, 56)}${sketchSvg(s, 16)}</span><span><b>${esc(s.name)}</b><span>${esc(s.why)}</span></span></li>`).join('')}</ul></div>`).join('')}
    <div class="pass"><h3>Sobreviventes</h3><p>O marco plantado, fora do rail (→ 3·1); a face côncava concêntrica com o chão cortado pelo mesmo arco (→ 3·2); a massa magenta enquadrada que sai do quadro (→ 3·3).</p><ul class="sk-list">${ids.map(id => `<li class="kept"><span class="sk-marks">${img(flatMark(id, { silhouette: true, uid: uid('sv') }), 56)}${img(favicon(id, 16), 16)}</span><span><b>${R[id].n} · ${esc(R[id].name)}</b><span>${esc(R[id].relation)}</span></span></li>`).join('')}</ul></div></div>
    <h3 style="margin-top:28px">Os símbolos que não pode parecer</h3>${look(40)}</section>`;
}

function page() {
  document.getElementById('conteudo').innerHTML = `<section class="intro" id="inicio" aria-labelledby="intro-t">
      <p class="eyebrow">${esc(intro.eyebrow)}</p>
      <h1 id="intro-t">${esc(intro.title)}</h1>
      <p class="intro-p">${esc(intro.lead)}</p>
      <p class="intro-p">${esc(intro.fixed)}</p>
      <p class="chainline">${intro.chain.map(esc).join(' → ')} → <span data-decisao>decisão humana</span></p>
      <div class="lineup">${ids.map(id => `<a class="lineup-card" href="#${id}">${obj(id, 'foco', { attrs: 'data-still' })}<span class="kicker"><span class="letter">${R[id].n}</span>${esc(R[id].relation)}</span><span class="lineup-name">${esc(R[id].name)}</span></a>`).join('')}</div>
      <div class="noname-all" aria-label="As três, sem o nome, e a base">${[['R2', r2Mark('v2'), r2Mark('v2', { silhouette: true }), baselineName], ...ids.map(id => [R[id].n, flatMark(id, { uid: uid('na') }), flatMark(id, { silhouette: true, uid: uid('na') }), R[id].name])].map(([n, m, s, label]) => `<figure>${img(m, 96, `${label} sem o nome`)}<figcaption>${esc(n)}</figcaption></figure><figure>${img(s, 56, `${label} silhueta`)}<figcaption>${esc(n)} · silhueta</figcaption></figure>`).join('')}</div>
    </section>
    ${search()}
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
    // A hesitação: um só desvio, para trás, e depois quieta. Nunca para a frente da paragem.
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
    document.title = `Mail Reply Assistant · ronda 3 · ${R[fav.dataset.favicon].n}`;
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

// Para os testes: onde está agora a face traseira da lente (unidades do objeto), e onde está a face do marco.
function lensEdge(svg) {
  const shift = el => { const t = getComputedStyle(el).transform; return t && t !== 'none' ? new DOMMatrixReadOnly(t).m41 : 0; };
  return { rear: Number(svg.dataset.rear) + shift(svg.querySelector('.lens-move')) + shift(svg.querySelector('.lens')), face: Number(svg.dataset.face) };
}
window.brandLab3 = {
  play: (id, scenario = 'claro') => play(document.querySelector(`#movimento .motion[data-dir="${id}"] svg[data-motion]`), scenario),
  lensEdge: id => lensEdge(document.querySelector(`#movimento .motion[data-dir="${id}"] svg[data-motion]`)),
  sequences: SEQUENCES, settle: SETTLE, poses: POSES,
};
