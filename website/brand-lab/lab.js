/* Brand lab — compõe o laboratório a partir de symbols.js e content.js.
   Movimento: cada sequência é uma lista de estados (data-state) com transições CSS finitas:
   evento → reação → estado final → silêncio. Sem ciclos, sem movimento em repouso. */
import { ids, flatMark, favicon, appIcon, object, heroObject, rejected, rejectedSvg } from './symbols.js';
import { directions as T, criteria, hero, scores, verdict } from './content.js';

const esc = value => String(value).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const dataUrl = svg => 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
let counter = 0;
const uid = prefix => `${prefix}${++counter}_`;

// Os sinais e ícones vão como imagem: o browser rasteriza-os como rasterizaria um logótipo ou um favicon.
const img = (svg, size, alt = '') => `<img src="${dataUrl(svg)}" width="${size}" height="${size}" ${alt ? `alt="${esc(alt)}"` : 'alt="" aria-hidden="true"'} decoding="sync">`;
const zoom = (svg, size, scale, label) => `<figure class="px"><canvas width="${size}" height="${size}" data-src="${dataUrl(svg)}" style="width:${size * scale}px;height:${size * scale}px" role="img" aria-label="${esc(label)}"></canvas><figcaption>${size} px, ×${scale}</figcaption></figure>`;
const obj = (id, state, extra = {}) => object(id, { uid: uid(`o${id}`), state, label: `${T[id].letter}: ${T[id].name} — ${stateName[state] || state}`, ...extra });

const STATES = [['normal', 'Normal'], ['confirmado', 'Foco / confirmado'], ['incerteza', 'Incerteza'], ['decisao', 'Decisão / paragem']];
const stateName = { normal: 'normal', confirmado: 'foco / confirmado', incerteza: 'incerteza', decisao: 'decisão / paragem', entrada: 'evento', foco: 'foco', aproxima: 'aproximação', meio: 'reação' };

// Sequências (ms desde o evento). Todas terminam em ≤ 2,4 s e em silêncio.
const SEQUENCES = {
  a: { claro: [[0, 'entrada'], [140, 'foco'], [640, 'normal'], [1320, 'decisao'], [1700, 'normal']], incerteza: [[0, 'entrada'], [140, 'incerteza']], confirmacao: [[0, 'normal'], [40, 'confirmado']] },
  b: { claro: [[0, 'entrada'], [140, 'foco'], [660, 'normal'], [1320, 'decisao'], [1700, 'normal']], incerteza: [[0, 'entrada'], [140, 'foco'], [660, 'incerteza']], confirmacao: [[0, 'normal'], [40, 'confirmado']] },
  c: { claro: [[0, 'entrada'], [160, 'meio'], [640, 'normal'], [1320, 'decisao'], [1700, 'normal']], incerteza: [[0, 'entrada'], [160, 'incerteza']], confirmacao: [[0, 'normal'], [40, 'confirmado']] },
  d: { claro: [[0, 'entrada'], [140, 'foco'], [600, 'normal'], [1300, 'decisao'], [1680, 'normal']], incerteza: [[0, 'entrada'], [140, 'incerteza']], confirmacao: [[0, 'normal'], [40, 'confirmado']] },
};

function wordmark(id, { size = 'l', dark = false } = {}) {
  const px = size === 'l' ? 44 : size === 'm' ? 30 : 22;
  return `<div class="lockup lockup-${size}${dark ? ' on-dark' : ''}">${img(flatMark(id, { dark }), px)}<span class="wm">Mail Reply Assistant</span></div>`;
}

function tab(id, dark) {
  return `<div class="tab${dark ? ' tab-dark' : ''}">${img(favicon(id, 16, { dark }), 16)}<span>Mail Reply Assistant</span><span class="tab-x" aria-hidden="true">×</span></div>`;
}

function headerTest(id, { narrow = false } = {}) {
  return `<div class="hdr${narrow ? ' hdr-narrow' : ''}">
    <span class="hdr-brand">${img(flatMark(id), narrow ? 24 : 28)}<span class="wm">Mail Reply Assistant</span></span>
    ${narrow ? '' : '<span class="hdr-nav"><span>Como funciona</span><span>Quando pára</span></span>'}
    <span class="cta" data-decisao>${narrow ? 'Avaliar' : 'Avaliar a minha loja'}</span>
  </div>`;
}

function heroTest(id) {
  const label = `${T[id].letter}: ${T[id].name}, no hero`;
  return `<div class="hero-test hero-${id}">
    <div class="hero-copy">
      <p class="hero-cat">${esc(hero.category)}</p>
      <p class="hero-h1">${esc(hero.title)}</p>
      <p class="hero-lead">${esc(hero.lead)}</p>
      <p class="hero-actions"><span class="cta cta-big" data-decisao>${esc(hero.cta)}</span><span class="hero-link">Quando pára ↓</span></p>
    </div>
    <div class="hero-stage">${heroObject(id, { uid: uid(`h${id}`), label })}<p class="hero-line">Tudo até à <span data-decisao>decisão.</span></p></div>
  </div>`;
}

function motionStage(id, { compact = false } = {}) {
  const t = T[id];
  return `<div class="motion${compact ? ' motion-compact' : ''}" data-dir="${id}">
    <div class="motion-stage">${obj(id, 'normal', { attrs: 'data-motion' })}</div>
    <div class="motion-actions" role="group" aria-label="Movimento ${t.letter}">
      <button type="button" data-play="claro">Caso claro</button>
      <button type="button" data-play="incerteza">Incerteza</button>
      <button type="button" data-play="confirmacao">Confirmação humana</button>
    </div>
  </div>`;
}

function dirSection(id) {
  const t = T[id];
  const sizes = `<div class="sizes">
      <figure>${img(flatMark(id), 128, `${t.letter}, 128 px`)}<figcaption>128</figcaption></figure>
      <figure>${img(flatMark(id), 64)}<figcaption>64</figcaption></figure>
      <figure>${img(favicon(id, 32), 32)}<figcaption>32</figcaption></figure>
      <figure>${img(favicon(id, 16), 16)}<figcaption>16</figcaption></figure>
    </div>
    <div class="zooms">${zoom(favicon(id, 32), 32, 4, `${t.letter}, favicon de 32 px ampliado`)}${zoom(favicon(id, 16), 16, 8, `${t.letter}, favicon de 16 px ampliado`)}</div>`;
  return `<section class="dir" id="dir-${id}" aria-labelledby="dir-${id}-t" data-dir="${id}">
  <header class="dir-head">
    <p class="kicker"><span class="letter">${t.letter}</span>${esc(t.relation)}${t.replaces ? `<span class="replaces">substitui «${esc(t.replaces)}» — ver eliminados</span>` : ''}</p>
    <h2 id="dir-${id}-t">${esc(t.title)}</h2>
    <p class="thesis">${esc(t.thesis)}</p>
  </header>
  <div class="dir-top">
    <figure class="stage stage-big">
      ${obj(id, 'normal', { attrs: 'data-switch' })}
      <div class="state-tabs" role="group" aria-label="Estado do objeto ${t.letter}">${STATES.map(([s, l], i) => `<button type="button" data-set-state="${s}" aria-pressed="${i === 0}">${l}</button>`).join('')}</div>
      <figcaption>${esc(t.object)}</figcaption>
    </figure>
    <div class="dir-side">
      <ol class="chain">${t.chain.map(([k, v]) => `<li><b>${esc(k)}</b><span>${esc(v)}</span></li>`).join('')}</ol>
      <div class="noname"><p class="label">Sem o nome</p><div class="noname-row">${img(flatMark(id), 96, `${t.letter}, sem o nome`)}${img(favicon(id, 32), 32)}${img(favicon(id, 16), 16)}</div></div>
    </div>
  </div>
  <div class="panels">
    <div class="panel"><h3>Tamanhos</h3>${sizes}</div>
    <div class="panel"><h3>App icon e favicon</h3>
      <div class="icons">${img(appIcon(id, { uid: uid('ai') }), 120, `${t.letter}, app icon claro`)}${img(appIcon(id, { theme: 'dark', uid: uid('ai') }), 120, `${t.letter}, app icon escuro`)}${img(appIcon(id, { uid: uid('ai') }), 60)}${img(appIcon(id, { theme: 'dark', uid: uid('ai') }), 60)}${img(appIcon(id, { uid: uid('ai') }), 29)}</div>
      <div class="tabs">${tab(id, false)}${tab(id, true)}</div>
      <button type="button" class="ghost" data-favicon="${id}">Ver no separador deste browser</button>
    </div>
    <div class="panel"><h3>Monocromático e fundos claros</h3>
      <div class="mono">
        <span class="sw sw-white">${img(flatMark(id, { mono: true }), 72, `${t.letter}, monocromático`)}</span>
        <span class="sw sw-ink">${img(flatMark(id, { mono: true, dark: true }), 72, `${t.letter}, monocromático invertido`)}</span>
        <span class="sw sw-air">${img(flatMark(id), 72)}</span>
        <span class="sw sw-mineral">${img(flatMark(id), 72)}</span>
        <span class="sw sw-paper">${img(flatMark(id), 72)}</span>
      </div>
      <p class="small">Tinta · invertido · Ar · Mineral · Papel. Em monocromático, o contorno continua a ser o sistema e o preenchimento a decisão.</p>
    </div>
    <div class="panel"><h3>Com o nome</h3>${wordmark(id, { size: 'l' })}${wordmark(id, { size: 's' })}<div class="lockup-dark">${wordmark(id, { size: 'm', dark: true })}</div></div>
  </div>
  <div class="panel panel-wide"><h3>Header simplificado</h3><div class="hdr-tests">${headerTest(id)}${headerTest(id, { narrow: true })}</div></div>
  <div class="panel panel-wide"><h3>Hero simplificado <span class="small">— teste do símbolo, com o texto do C1; não é a homepage</span></h3>${heroTest(id)}</div>
  <div class="panel panel-wide"><h3>Estados</h3><div class="states">${STATES.map(([s, l]) => `<figure>${obj(id, s, { attrs: 'data-still' })}<figcaption><b>${l}</b> ${esc(t.states[s])}</figcaption></figure>`).join('')}</div></div>
  <div class="panel panel-wide"><h3>Movimento</h3>
    <div class="motion-row">
      <ol class="grammar">${t.motion.grammar.map(([k, v]) => `<li><b>${esc(k)}</b> ${esc(v)}</li>`).join('')}<li class="alt"><b>Incerteza</b> ${esc(t.motion.uncertain)}</li><li class="alt"><b>Confirmação humana</b> ${esc(t.motion.confirm)}</li></ol>
      ${motionStage(id)}
    </div>
    <div class="film" aria-label="Passo a passo, ${t.letter}">${t.motion.frames.map(([s, l], i) => `<figure>${obj(id, s, { attrs: 'data-still' })}<figcaption>${i + 1} · ${esc(l)}</figcaption></figure>`).join('')}</div>
  </div>
  <div class="panel panel-wide critique"><h3>Autocrítica</h3><dl>${t.critique.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl></div>
</section>`;
}

function compare() {
  const row = (label, cell, cls = '') => `<div class="cmp-row ${cls}"><p class="cmp-label">${label}</p>${ids.map(id => `<div class="cmp-cell"><span class="cmp-letter">${T[id].letter}</span>${cell(id)}</div>`).join('')}</div>`;
  const table = `<table class="scores"><caption>Avaliação do designer, de 1 a 5 — não é uma decisão</caption>
    <thead><tr><th scope="col">Critério</th>${ids.map(id => `<th scope="col">${T[id].letter} · ${esc(T[id].relation)}</th>`).join('')}</tr></thead>
    <tbody>${criteria.map(([key, label, question]) => `<tr><th scope="row">${label}<span>${esc(question)}</span></th>${ids.map(id => `<td data-l="${T[id].letter}"><b>${scores[id][key][0]}</b><span>${esc(scores[id][key][1])}</span></td>`).join('')}</tr>`).join('')}
    <tr class="total"><th scope="row">Total</th>${ids.map(id => `<td data-l="${T[id].letter}"><b>${criteria.reduce((sum, [key]) => sum + scores[id][key][0], 0)}</b><span>de 40</span></td>`).join('')}</tr></tbody></table>`;
  return `<section class="compare" id="comparar" aria-labelledby="comparar-t">
    <h2 id="comparar-t">Lado a lado</h2>
    <p class="intro-p">As quatro direções nos mesmos testes. As células vazias de nome são o teste principal: sem «Mail Reply Assistant» ao lado, o que se lê?</p>
    ${row('Objeto', id => obj(id, 'normal', { attrs: 'data-still' }), 'row-obj')}
    ${row('Sem o nome · 128 px', id => img(flatMark(id), 128, `${T[id].letter}, 128 px`))}
    ${row('32 px', id => img(favicon(id, 32), 32))}
    ${row('16 px', id => img(favicon(id, 16), 16))}
    ${row('16 px, rasterizado e ampliado', id => zoom(favicon(id, 16), 16, 6, `${T[id].letter}, 16 px ampliado`))}
    ${row('Monocromático', id => `<span class="pair">${img(flatMark(id, { mono: true }), 56)}<span class="sw-ink sw-tight">${img(flatMark(id, { mono: true, dark: true }), 56)}</span></span>`)}
    ${row('App icon', id => `<span class="pair">${img(appIcon(id, { uid: uid('ci') }), 76)}${img(appIcon(id, { theme: 'dark', uid: uid('ci') }), 76)}</span>`)}
    ${row('Separador', id => tab(id, false) + tab(id, true), 'row-tabs')}
    ${row('Com o nome', id => wordmark(id, { size: 's' }), 'row-wide')}
    ${row('Header', id => headerTest(id, { narrow: true }), 'row-wide row-2')}
    ${table}
  </section>`;
}

function motionAll() {
  return `<section class="motion-all" id="movimento" aria-labelledby="movimento-t">
    <h2 id="movimento-t">Movimento, lado a lado</h2>
    <p class="intro-p">Evento → reação → estado final → silêncio. Cada sequência corre uma vez e pára (≤ 2,4 s). Com movimento reduzido, os botões mostram logo o estado final, e o passo a passo de cada direção fica visível na sua secção.</p>
    <p><button type="button" class="ghost" data-play-all>Reproduzir as quatro — caso claro</button> <button type="button" class="ghost" data-play-all="incerteza">Reproduzir as quatro — incerteza</button></p>
    <div class="motion-grid">${ids.map(id => `<div><p class="kicker"><span class="letter">${T[id].letter}</span>${esc(T[id].relation)}</p>${motionStage(id, { compact: true })}</div>`).join('')}</div>
  </section>`;
}

function recommendation() {
  return `<section class="reco" id="recomendacao" aria-labelledby="reco-t">
    <h2 id="reco-t">Recomendação do designer</h2>
    ${verdict.map(([title, paragraphs]) => `<div class="reco-block"><h3>${esc(title)}</h3>${paragraphs.map(p => `<p>${esc(p)}</p>`).join('')}</div>`).join('')}
  </section>`;
}

function eliminated() {
  const item = r => `<li${r.contain ? ' class="contain"' : ''}><span class="rj-marks">${rejectedSvg(r, 56)}${rejectedSvg(r, 16)}</span><span><b>${esc(r.name)}</b> ${esc(r.why)}</span></li>`;
  return `<section class="rejected" id="eliminados" aria-labelledby="eliminados-t">
    <h2 id="eliminados-t">Formas eliminadas</h2>
    <p class="intro-p">Quatro rondas de sketches antes deste laboratório e as tentativas de «contenção» desta ronda. Ficam aqui com o motivo, para a decisão não recomeçar do zero.</p>
    <h3>Contenção (a direção C original) — não sobreviveu</h3>
    <ul class="rj-list">${rejected.filter(r => r.contain).map(item).join('')}</ul>
    <h3>Outras</h3>
    <ul class="rj-list">${rejected.filter(r => !r.contain).map(item).join('')}</ul>
  </section>`;
}

function page() {
  const main = document.getElementById('conteudo');
  main.innerHTML = `<section class="intro" id="inicio" aria-labelledby="intro-t">
      <p class="eyebrow">Mail Reply Assistant · laboratório de símbolo · ronda 1 · 25/09/2026 · exploração, não aprovada</p>
      <h1 id="intro-t">Existe um símbolo que diga «isto é Mail Reply Assistant» sem o nome ao lado?</h1>
      <p class="intro-p">Quatro direções de símbolo-objeto, todas com a mesma gramática: <b>o sistema é luz</b> — vidro, contorno, nitidez — e <b>a decisão humana é matéria</b>: o único sólido e a única cor. Cada uma propõe uma relação diferente entre as duas: repouso, convergência, a última parte e passagem.</p>
      <div class="lineup">${ids.map(id => `<a class="lineup-card" href="#dir-${id}">${obj(id, 'normal', { attrs: 'data-still' })}<span class="kicker"><span class="letter">${T[id].letter}</span>${esc(T[id].relation)}</span><span class="lineup-name">${esc(T[id].name)}</span></a>`).join('')}</div>
      <div class="noname-all" aria-label="As quatro, sem o nome">${ids.map(id => `<figure>${img(flatMark(id), 88, `${T[id].letter} sem o nome`)}<figcaption>${T[id].letter}</figcaption></figure>`).join('')}</div>
    </section>
    ${ids.map(dirSection).join('')}
    ${compare()}
    ${motionAll()}
    ${recommendation()}
    ${eliminated()}`;
}

// ---- comportamento ------------------------------------------------------------------------
const timers = new WeakMap();

function jump(svg, state) {
  svg.setAttribute('data-still', '');
  svg.dataset.state = state;
  svg.getBoundingClientRect();
  if (!svg.hasAttribute('data-motion') && !svg.hasAttribute('data-switch')) return;
  requestAnimationFrame(() => requestAnimationFrame(() => svg.removeAttribute('data-still')));
}

function play(svg, id, scenario) {
  (timers.get(svg) || []).forEach(clearTimeout);
  const steps = SEQUENCES[id][scenario];
  if (reduced.matches) { jump(svg, steps.at(-1)[1]); return Promise.resolve(); }
  svg.setAttribute('data-still', '');
  svg.dataset.state = steps[0][1];
  svg.dataset.scenario = scenario;
  svg.getBoundingClientRect();
  svg.removeAttribute('data-still');
  const list = steps.slice(1).map(([at, state]) => setTimeout(() => {
    svg.dataset.state = state;
    // A hesitação da incerteza: um só desvio lateral, depois quieta.
    if (state === 'incerteza') {
      const mover = svg.querySelector('.lens-move');
      mover?.animate([{ transform: 'translateX(0)' }, { transform: 'translateX(-5px)' }, { transform: 'translateX(4px)' }, { transform: 'translateX(0)' }], { duration: 620, delay: 520, easing: 'ease-in-out' });
    }
  }, at));
  timers.set(svg, list);
  return new Promise(resolve => setTimeout(resolve, steps.at(-1)[0] + 900));
}

function bind() {
  document.addEventListener('click', event => {
    const setter = event.target.closest('[data-set-state]');
    if (setter) {
      const figure = setter.closest('.stage');
      const svg = figure.querySelector('svg[data-switch]');
      (timers.get(svg) || []).forEach(clearTimeout);
      if (reduced.matches) jump(svg, setter.dataset.setState); else svg.dataset.state = setter.dataset.setState;
      figure.querySelectorAll('[data-set-state]').forEach(button => button.setAttribute('aria-pressed', String(button === setter)));
      return;
    }
    const player = event.target.closest('[data-play]');
    if (player) {
      const stage = player.closest('.motion');
      play(stage.querySelector('svg[data-motion]'), stage.dataset.dir, player.dataset.play);
      return;
    }
    const all = event.target.closest('[data-play-all]');
    if (all) {
      document.querySelectorAll('.motion-all .motion').forEach(stage => play(stage.querySelector('svg[data-motion]'), stage.dataset.dir, all.dataset.playAll || 'claro'));
      return;
    }
    const fav = event.target.closest('[data-favicon]');
    if (fav) {
      const link = document.querySelector('link[rel="icon"]');
      link.href = dataUrl(favicon(fav.dataset.favicon, 32));
      document.title = `Mail Reply Assistant · ${T[fav.dataset.favicon].letter}`;
      fav.textContent = 'No separador — veja a aba deste browser';
    }
  });
}

function rasterise() {
  for (const canvas of document.querySelectorAll('canvas[data-src]')) {
    const image = new Image();
    image.onload = () => {
      const ctx = canvas.getContext('2d');
      ctx.fillStyle = '#ffffff';
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
      canvas.dataset.ready = '1';
    };
    image.src = canvas.dataset.src;
  }
}

page();
bind();
rasterise();
document.documentElement.dataset.ready = '1';

// Para o harness de QA: reproduzir e fixar estados sem depender de cliques.
window.brandLab = {
  play: (id, scenario = 'claro', scope = '.motion-all') => play(document.querySelector(`${scope} .motion[data-dir="${id}"] svg[data-motion]`), id, scenario),
  sequences: SEQUENCES,
};
