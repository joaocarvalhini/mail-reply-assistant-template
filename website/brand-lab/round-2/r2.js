/* Brand lab · Ronda 2 — compõe a página a partir de symbols.js e content.js.
   Movimento: estados (data-state) com transições CSS finitas: evento → reação → transformação → estado final → silêncio. */
import { ids, flatMark, favicon, appIcon, object, heroObject, tested, testedSvg } from './symbols.js';
import { variants as V, criteria, hero, critique, scores, verdict } from './content.js';

const esc = value => String(value).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const dataUrl = svg => 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
let counter = 0;
const uid = prefix => `${prefix}${++counter}_`;

const img = (svg, size, alt = '') => `<img src="${dataUrl(svg)}" width="${size}" height="${size}" ${alt ? `alt="${esc(alt)}"` : 'alt="" aria-hidden="true"'} decoding="sync">`;
const zoom = (svg, size, scale, label) => `<figure class="px"><canvas width="${size}" height="${size}" data-src="${dataUrl(svg)}" style="width:${size * scale}px;height:${size * scale}px" role="img" aria-label="${esc(label)}"></canvas><figcaption>${size} px, ×${scale}</figcaption></figure>`;
const stateName = { normal: 'normal', foco: 'foco', incerteza: 'incerteza', confirmacao: 'confirmação humana', entrada: 'evento', ajusta: 'reação', aproxima: 'aproximação' };
const obj = (id, state, extra = {}) => object(id, { uid: uid(`o${id}`), state, label: `${V[id].n} · ${V[id].name} — ${stateName[state]}`, ...extra });
const STATES = [['normal', 'Normal'], ['foco', 'Foco (claro)'], ['incerteza', 'Incerteza'], ['confirmacao', 'Confirmação humana']];
const FRAMES = [['entrada', 'Evento: a informação entra'], ['ajusta', 'Reação: a lente ajusta'], ['aproxima', 'Transformação: aproxima-se'], ['foco', 'Estado final: pára; o foco chega à decisão'], ['normal', 'Silêncio']];

// Sequências (ms desde o evento); todas acabam em ≤ 2,4 s e em silêncio.
const SEQUENCES = {
  claro: [[0, 'entrada'], [160, 'ajusta'], [520, 'foco'], [1780, 'normal']],
  incerteza: [[0, 'entrada'], [160, 'ajusta'], [520, 'incerteza']],
  confirmacao: [[0, 'normal'], [40, 'confirmacao']],
};

const wordmark = (id, { size = 'l', dark = false } = {}) => `<div class="lockup lockup-${size}${dark ? ' on-dark' : ''}">${img(flatMark(id, { dark }), size === 'l' ? 48 : size === 'm' ? 34 : 26)}<span class="wm">Mail Reply Assistant</span></div>`;
const tab = (id, dark) => `<div class="tab${dark ? ' tab-dark' : ''}">${img(favicon(id, 16, { dark }), 16)}<span>Mail Reply Assistant</span><span class="tab-x" aria-hidden="true">×</span></div>`;
const headerTest = (id, narrow = false) => `<div class="hdr${narrow ? ' hdr-narrow' : ''}"><span class="hdr-brand">${img(flatMark(id), narrow ? 26 : 30)}<span class="wm">Mail Reply Assistant</span></span>${narrow ? '' : '<span class="hdr-nav"><span>Como funciona</span><span>Quando pára</span></span>'}<span class="cta" data-decisao>${narrow ? 'Avaliar' : 'Avaliar a minha loja'}</span></div>`;

function heroTest(id) {
  return `<div class="hero-test hero-${id}">
    <div class="hero-copy"><p class="hero-cat">${esc(hero.category)}</p><p class="hero-h1">${esc(hero.title)}</p><p class="hero-lead">${esc(hero.lead)}</p>
      <p class="hero-actions"><span class="cta cta-big" data-decisao>${esc(hero.cta)}</span><span class="hero-link">Quando pára ↓</span></p></div>
    <div class="hero-stage">${heroObject(id, { uid: uid(`h${id}`), label: `${V[id].n} · ${V[id].name}, no hero` }).replace('data-state="normal"', 'data-state="foco" data-still')}<p class="hero-line">Tudo até à <span data-decisao>decisão.</span></p></div>
  </div>`;
}

const motionStage = (id, compact = false) => `<div class="motion${compact ? ' motion-compact' : ''}" data-dir="${id}">
  <div class="motion-stage">${obj(id, 'normal', { attrs: 'data-motion' })}</div>
  <div class="motion-actions" role="group" aria-label="Movimento ${V[id].n}"><button type="button" data-play="claro">Caso claro</button><button type="button" data-play="incerteza">Incerteza</button><button type="button" data-play="confirmacao">Confirmação humana</button></div>
</div>`;

function section(id) {
  const v = V[id];
  return `<section class="dir" id="${id}" aria-labelledby="${id}-t" data-dir="${id}">
  <header class="dir-head"><p class="kicker"><span class="letter">${v.n}</span>${esc(v.relation)}</p><h2 id="${id}-t">${esc(v.name)}</h2><p class="thesis">${esc(v.thesis)}</p></header>
  <div class="dir-top">
    <figure class="stage stage-big">${obj(id, 'foco', { attrs: 'data-switch' })}
      <div class="state-tabs" role="group" aria-label="Estado do objeto ${v.n}">${STATES.map(([s, l]) => `<button type="button" data-set-state="${s}" aria-pressed="${s === 'foco'}">${l}</button>`).join('')}</div>
      <figcaption>${esc(v.object)}</figcaption></figure>
    <div class="dir-side">
      <ol class="chain">${v.chain.map(step => { const [k, ...r] = step.split(': '); return `<li><b>${esc(k)}</b><span>${esc(r.join(': '))}</span></li>`; }).join('')}</ol>
      <div class="noname"><p class="label">Sem efeitos · silhueta · sem o nome</p><div class="noname-row">${img(flatMark(id), 96, `${v.n}, sinal sem efeitos`)}${img(flatMark(id, { silhouette: true }), 72, `${v.n}, silhueta`)}${img(favicon(id, 32), 32)}${img(favicon(id, 16), 16)}</div></div>
    </div>
  </div>
  <div class="panels">
    <div class="panel"><h3>128 · 64 · 32 · 16 px</h3><div class="sizes">${[128, 64].map(s => `<figure>${img(flatMark(id), s, s === 128 ? `${v.n}, 128 px` : '')}<figcaption>${s}</figcaption></figure>`).join('')}<figure>${img(favicon(id, 32), 32)}<figcaption>32</figcaption></figure><figure>${img(favicon(id, 16), 16)}<figcaption>16</figcaption></figure></div>
      <div class="zooms">${zoom(favicon(id, 32), 32, 4, `${v.n}, 32 px ampliado`)}${zoom(favicon(id, 16), 16, 8, `${v.n}, 16 px ampliado`)}</div></div>
    <div class="panel"><h3>Favicon e app icon</h3><div class="tabs">${tab(id, false)}${tab(id, true)}</div>
      <div class="icons">${img(appIcon(id, { uid: uid('ai') }), 120, `${v.n}, app icon claro`)}${img(appIcon(id, { theme: 'dark', uid: uid('ai') }), 120, `${v.n}, app icon escuro`)}${img(appIcon(id, { uid: uid('ai') }), 60)}${img(appIcon(id, { theme: 'dark', uid: uid('ai') }), 60)}${img(appIcon(id, { uid: uid('ai') }), 29)}</div>
      <button type="button" class="ghost" data-favicon="${id}">Ver no separador deste browser</button></div>
    <div class="panel"><h3>Monocromático</h3><div class="mono">
      <span class="sw sw-white">${img(flatMark(id, { mono: true }), 72, `${v.n}, monocromático`)}</span><span class="sw sw-ink">${img(flatMark(id, { mono: true, dark: true }), 72, `${v.n}, invertido`)}</span>
      <span class="sw sw-white">${img(flatMark(id, { silhouette: true }), 72)}</span><span class="sw sw-air">${img(flatMark(id), 72)}</span><span class="sw sw-paper">${img(flatMark(id), 72)}</span></div>
      <p class="small">Tinta · invertido · silhueta · Ar · Papel.</p></div>
    <div class="panel"><h3>Com o nome</h3>${wordmark(id)}${wordmark(id, { size: 's' })}<div class="lockup-dark">${wordmark(id, { size: 'm', dark: true })}</div></div>
  </div>
  <div class="panel panel-wide"><h3>Header simplificado</h3><div class="hdr-tests">${headerTest(id)}${headerTest(id, true)}</div></div>
  <div class="panel panel-wide"><h3>Hero simplificado <span class="small">— teste do símbolo, com o texto do C1; não é a homepage</span></h3>${heroTest(id)}</div>
  <div class="panel panel-wide"><h3>Estados</h3><div class="states">${STATES.map(([s, l]) => `<figure>${obj(id, s, { attrs: 'data-still' })}<figcaption><b>${l}</b></figcaption></figure>`).join('')}</div></div>
  <div class="panel panel-wide"><h3>Movimento</h3><div class="motion-row">
    <ol class="grammar"><li><b>Caso claro</b> ${esc(v.motion.claro)}</li><li><b>Incerteza</b> ${esc(v.motion.incerteza)}</li><li><b>Confirmação humana</b> ${esc(v.motion.confirmacao)}</li></ol>
    ${motionStage(id)}</div>
    <div class="film" aria-label="Passo a passo, ${v.n}">${FRAMES.map(([s, l], i) => `<figure>${obj(id, s, { attrs: 'data-still' })}<figcaption>${i + 1} · ${esc(l)}</figcaption></figure>`).join('')}</div></div>
  <div class="panel panel-wide critique"><h3>Autocrítica</h3><dl>${critique[id].map(([k, t]) => `<div><dt>${esc(k)}</dt><dd>${esc(t)}</dd></div>`).join('')}</dl></div>
</section>`;
}

const sheet = (hid, title, intro, body) => `<section class="sheet" id="${hid}" aria-labelledby="${hid}-t"><h2 id="${hid}-t">${title}</h2>${intro ? `<p class="intro-p">${intro}</p>` : ''}${body}</section>`;
const trio = cell => `<div class="trio">${ids.map(id => `<figure class="trio-cell"><figcaption><span class="letter">${V[id].n}</span>${esc(V[id].name)}</figcaption>${cell(id)}</figure>`).join('')}</div>`;

function sheets() {
  const table = `<table class="scores"><caption>Avaliação do designer, de 1 a 5 — não é uma decisão</caption>
    <thead><tr><th scope="col">Critério</th>${ids.map(id => `<th scope="col">${V[id].n} · ${esc(V[id].name)}</th>`).join('')}</tr></thead>
    <tbody>${criteria.map(([key, label, q]) => `<tr><th scope="row">${label}<span>${esc(q)}</span></th>${ids.map(id => `<td data-l="${V[id].n}"><b>${scores[id][key]}</b></td>`).join('')}</tr>`).join('')}
    <tr class="total"><th scope="row">Total</th>${ids.map(id => `<td data-l="${V[id].n}"><b>${criteria.reduce((s, [k]) => s + scores[id][k], 0)}</b><span>de 50</span></td>`).join('')}</tr></tbody></table>`;
  return sheet('silhuetas', 'Só silhuetas', 'Sem vidro, sem cor, sem efeitos: a forma tem de se aguentar sozinha.',
      trio(id => `<div class="sil">${img(flatMark(id, { silhouette: true }), 160, `${V[id].n}, silhueta`)}${img(flatMark(id, { silhouette: true }), 48)}${img(flatMark(id, { silhouette: true }), 24)}</div>`))
    + sheet('pixeis', '16 e 32 px', 'Os favicons têm geometria própria. Em baixo, o raster real ampliado.',
      trio(id => `<div class="sil">${img(favicon(id, 32), 32)}${img(favicon(id, 16), 16)}${tab(id, false)}</div><div class="zooms">${zoom(favicon(id, 32), 32, 4, `${V[id].n} 32`)}${zoom(favicon(id, 16), 16, 8, `${V[id].n} 16`)}</div>`))
    + sheet('objetos', 'Objetos grandes', '', trio(id => `<div class="big">${obj(id, 'foco', { attrs: 'data-still' })}</div>`))
    + sheet('monocromatico', 'Monocromático', '', trio(id => `<div class="sil"><span class="sw sw-white">${img(flatMark(id, { mono: true }), 80)}</span><span class="sw sw-ink">${img(flatMark(id, { mono: true, dark: true }), 80)}</span><span class="sw sw-white">${img(favicon(id, 32, { mono: true }), 32)}</span></div>`))
    + sheet('movimento', 'Movimento, lado a lado', 'Evento → reação → transformação → estado final → silêncio. Cada sequência corre uma vez e pára (≤ 2,4 s). Com movimento reduzido, os botões mostram logo o estado final.',
      `<p><button type="button" class="ghost" data-play-all="claro">Reproduzir as três — caso claro</button> <button type="button" class="ghost" data-play-all="incerteza">Incerteza</button> <button type="button" class="ghost" data-play-all="confirmacao">Confirmação humana</button></p>` + trio(id => motionStage(id, true)))
    + sheet('comparar', 'Lado a lado', 'As três nos mesmos testes. Uma só espécie; muda a relação com a decisão.',
      `<div class="cmp">${[
        ['Objeto', id => obj(id, 'foco', { attrs: 'data-still' })],
        ['Sem o nome · 128', id => img(flatMark(id), 128, `${V[id].n}, 128`)],
        ['32 · 16', id => `<span class="pair">${img(favicon(id, 32), 32)}${img(favicon(id, 16), 16)}</span>`],
        ['App icon', id => `<span class="pair">${img(appIcon(id, { uid: uid('ci') }), 76)}${img(appIcon(id, { theme: 'dark', uid: uid('ci') }), 76)}</span>`],
        ['Com o nome', id => wordmark(id, { size: 's' })],
        ['Header', id => headerTest(id, true)],
      ].map(([label, cell]) => `<div class="cmp-row"><p class="cmp-label">${label}</p>${ids.map(id => `<div class="cmp-cell"><span class="cmp-letter">${V[id].n}</span>${cell(id)}</div>`).join('')}</div>`).join('')}</div>${table}`);
}

function page() {
  document.getElementById('conteudo').innerHTML = `<section class="intro" id="inicio" aria-labelledby="intro-t">
      <p class="eyebrow">Mail Reply Assistant · laboratório de símbolo · ronda 2 · A×B · exploração, não aprovada</p>
      <h1 id="intro-t">Uma só espécie: a lente de perfil e a linha da decisão.</h1>
      <p class="intro-p">Da A fica a linha — o rail, o marco, o limiar — e a chegada, o repouso e a paragem. Da B fica a lente de perfil — o instrumento, o foco, a convergência. A lente prepara tudo <b>até</b> à decisão e pára; a luz que ela junta chega à face do elemento humano, mas o magenta nunca está dentro da lente.</p>
      <p class="chainline">informação difusa → recolha → foco → clarificação → preparação → aproximação ao limite → paragem → <span data-decisao>decisão humana</span></p>
      <div class="lineup">${ids.map(id => `<a class="lineup-card" href="#${id}">${obj(id, 'foco', { attrs: 'data-still' })}<span class="kicker"><span class="letter">${V[id].n}</span>${esc(V[id].relation)}</span><span class="lineup-name">${esc(V[id].name)}</span></a>`).join('')}</div>
      <div class="noname-all" aria-label="As três, sem o nome">${ids.map(id => `<figure>${img(flatMark(id), 96, `${V[id].n} sem o nome`)}<figcaption>${V[id].n}</figcaption></figure>`).join('')}${ids.map(id => `<figure>${img(flatMark(id, { silhouette: true }), 56, `${V[id].n} silhueta`)}<figcaption>${V[id].n} · silhueta</figcaption></figure>`).join('')}</div>
    </section>
    ${ids.map(section).join('')}
    ${sheets()}
    <section class="reco" id="recomendacao" aria-labelledby="reco-t"><h2 id="reco-t">Recomendação do designer</h2>${verdict.map(([t, ps]) => `<div class="reco-block"><h3>${esc(t)}</h3>${ps.map(p => `<p>${esc(p)}</p>`).join('')}</div>`).join('')}</section>
    <section class="rejected" id="testadas" aria-labelledby="testadas-t"><h2 id="testadas-t">Testadas nesta ronda e eliminadas</h2>
      <p class="intro-p">Todas dentro da família A×B. Ficam com o motivo; as eliminações da ronda 1 continuam <a href="../#eliminados">na ronda 1</a>.</p>
      <ul class="rj-list">${tested.map(t => `<li><span class="rj-marks">${testedSvg(t, 56)}${testedSvg(t, 16)}</span><span><b>${esc(t.name)}</b> ${esc(t.why)}</span></li>`).join('')}</ul></section>`;
}

// ---- comportamento --------------------------------------------------------------------------
const timers = new WeakMap();
function jump(svg, state) {
  svg.setAttribute('data-still', '');
  svg.dataset.state = state;
  svg.getBoundingClientRect();
  requestAnimationFrame(() => requestAnimationFrame(() => svg.removeAttribute('data-still')));
}

function play(svg, scenario) {
  (timers.get(svg) || []).forEach(clearTimeout);
  const steps = SEQUENCES[scenario];
  if (reduced.matches) { jump(svg, steps.at(-1)[1]); return Promise.resolve(); }
  svg.setAttribute('data-still', '');
  svg.dataset.state = steps[0][1];
  svg.getBoundingClientRect();
  svg.removeAttribute('data-still');
  timers.set(svg, steps.slice(1).map(([at, state]) => setTimeout(() => {
    svg.dataset.state = state;
    // A hesitação: um só desvio, depois quieta.
    if (state === 'incerteza') svg.querySelector('.lens-move')?.animate([{ transform: 'translateX(0)' }, { transform: 'translateX(-6px)' }, { transform: 'translateX(4px)' }, { transform: 'translateX(0)' }], { duration: 600, delay: 700, easing: 'ease-in-out' });
  }, at)));
  return new Promise(resolve => setTimeout(resolve, steps.at(-1)[0] + 900));
}

document.addEventListener('click', event => {
  const setter = event.target.closest('[data-set-state]');
  if (setter) {
    const figure = setter.closest('.stage'), svg = figure.querySelector('svg[data-switch]');
    if (reduced.matches) jump(svg, setter.dataset.setState); else svg.dataset.state = setter.dataset.setState;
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
    document.title = `Mail Reply Assistant · ronda 2 · ${V[fav.dataset.favicon].n}`;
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
window.brandLab2 = {
  play: (id, scenario = 'claro') => play(document.querySelector(`#movimento .motion[data-dir="${id}"] svg[data-motion]`), scenario),
  sequences: SEQUENCES,
};
