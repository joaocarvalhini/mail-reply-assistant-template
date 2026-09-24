import { renderLeadDialog } from '../components/dialogs.js';
import { escapeHTML as e } from '../components/shared.js';
import { hero, heroCase, stops } from './content.js';

// Provenance marks. ○ ● ‖ are drawn by CSS (independent of font coverage and
// forced-colors safe); § = ? are typographic. Always paired with a text label.
const GLYPH = { read: '', data: '', decision: '', rule: '§', calc: '=', unknown: '?' };
const NAME = { read: 'lido', data: 'dado verificado', rule: 'regra confirmada', calc: 'cálculo', decision: 'decisão', unknown: 'por confirmar' };
export const glyph = kind => `<span class="g g-${kind}" aria-hidden="true"${kind === 'decision' ? ' data-decisao' : ''}>${GLYPH[kind]}</span>`;
// A mark's glyph never starts a line: it travels with the last word of its phrase.
const withGlyph = (text, kind) => {
  const cut = text.lastIndexOf(' ') + 1;
  return `${e(text.slice(0, cut))}<span class="c-tail">${e(text.slice(cut))}${glyph(kind)}</span>`;
};

const cta = (className = '') => `<button class="c-cta ${className}" type="button" data-lead-open data-decisao>${e(hero.cta)}</button>`;
// On the narrowest screens the header keeps a shorter label for the same action.
const headerCta = () => `<button class="c-cta c-cta-header" type="button" data-lead-open data-decisao><span>Avaliar a <span class="c-cta-long">minha </span>loja</span></button>`;

function renderEmail(email) {
  const body = email.parts.map(part => part.read
    ? `<span class="c-read" data-kind="${part.read}" data-src="${part.source}">${withGlyph(part.text, part.read)}</span>`
    : e(part.text)).join('');
  return `<article class="c-paper c-email" aria-label="Email recebido">
    <header class="c-meta"><span class="c-from"><b>${e(email.from)}</b><span class="c-address">${e(email.address)}</span></span><span class="c-time">${e(email.time)}</span></header>
    <p class="c-subject">${e(email.subject)}</p>
    <p class="c-body">${body}</p>
  </article>`;
}

// Inside the window each kind of knowledge has its own form, so the case reads
// as an instrument and not as a table: the reading (○) is a note on the light;
// the verified data (●) sit together under one lens; an unusable datum (?) sits
// under fog; the confirmed rule (§) is a crystal laid over the data; and the
// calculation (=) is a readout whose tokens name the layers it came from.
const renderReading = layer => `<li class="c-layer c-reading" id="origem-${layer.id}" data-kind="read">
    ${glyph('read')}<span class="c-key">${e(layer.key)}</span><span class="c-v">${e(layer.value)}</span><span class="c-src">${e(layer.source)}</span>
  </li>`;

const renderDatum = layer => `<div class="c-datum" id="origem-${layer.id}" data-kind="${layer.kind}">
      <p class="c-key">${glyph(layer.kind)}${e(layer.key)}</p>
      <p class="c-v">${e(layer.value)}</p>
      ${layer.note ? `<p class="c-note">${e(layer.note)}</p>` : ''}
    </div>`;

const renderPlate = (group, material) => `<li class="c-layer c-plate" data-material="${material}">
    <span class="c-edge" aria-hidden="true"></span>
    <p class="c-legend">${e(group[0].source)}</p>
    <div class="c-data">${group.map(renderDatum).join('')}</div>
  </li>`;

const renderCrystal = layer => `<li class="c-layer c-crystal" id="origem-${layer.id}" data-kind="rule" data-material="crystal">
    <span class="c-edge" aria-hidden="true"></span>
    <p class="c-key">${glyph('rule')}${e(layer.key)}</p>
    <p class="c-v">${e(layer.value)}</p>
    <p class="c-seal"><span class="c-seal-mark" data-decisao><strong>${e(layer.seal.state)}</strong> · ${e(layer.seal.who)} · ${e(layer.seal.when)}</span><span class="c-seal-origin">origem: ${e(layer.seal.origin)}</span></p>
  </li>`;

const renderCalc = layer => `<li class="c-layer c-calc" id="origem-${layer.id}" data-kind="calc" data-material="lens">
    <p class="c-key">${glyph('calc')}${e(layer.key)}<span class="c-note">${e(layer.note)}</span></p>
    <p class="c-formula">${layer.formula.map(token => token.kind
      ? `<span class="c-token" data-kind="${token.kind}">${e(token.text)}</span>`
      : `<span class="c-op">${e(token.text)}</span>`).join(' ')}</p>
    <p class="c-v c-result">${e(layer.value)}</p>
  </li>`;

function renderLayers(layers) {
  const items = [];
  for (let index = 0; index < layers.length; index++) {
    const layer = layers[index];
    if (layer.kind === 'read') items.push(renderReading(layer));
    else if (layer.kind === 'rule') items.push(renderCrystal(layer));
    else if (layer.kind === 'calc') items.push(renderCalc(layer));
    else {
      // Consecutive data under the same material share one plate.
      const group = [layer];
      while (layers[index + 1] && layers[index + 1].material === layer.material && ['data', 'unknown'].includes(layers[index + 1].kind)) group.push(layers[++index]);
      items.push(renderPlate(group, layer.material));
    }
  }
  return items.join('');
}

function renderReply(reply, { hint = true } = {}) {
  const body = reply.parts.map(part => part.mark
    // «Porque diz isto?»: each marked phrase names its origin for assistive technology.
    // provenance.js makes it operable (focus, tap, keys).
    ? `<mark class="c-prov" data-kind="${part.mark}" data-src="${part.source}"${part.mark === 'decision' ? ' data-decisao' : ''}${part.travel ? ` data-travel="${e(part.travel)}"` : ''} aria-describedby="origem-${part.source}">${withGlyph(part.text, part.mark)}<span class="sr-only"> (${NAME[part.mark]})</span></mark>`
    : e(part.text)).join('');
  return `<article class="c-paper c-reply" aria-label="${e(reply.heading)}">
    <header class="c-meta"><span class="c-from"><b>${e(reply.heading)}</b></span><span class="c-time">${e(reply.place)}</span></header>
    ${reply.prefix ? `<p class="c-prefix">${e(reply.prefix)}</p>` : ''}
    <p class="c-body">${body}</p>
    <p class="c-sign">${e(reply.signature)}</p>
    ${hint ? '<p class="c-hint" data-hint><span class="c-hint-q">Porque diz isto?</span> <span class="c-hint-how">Escolha uma frase marcada para ver a origem.</span></p>' : ''}
  </article>`;
}

// The instrument: an engraved label on the bezel, then the lightbox with the layers.
function renderWindow(layers, label) {
  return `<div class="c-window" role="group" aria-label="${e(label)}">
    <p class="c-bezel"><span class="c-window-title">Por dentro do caso</span><span class="c-window-note">Exemplo<span class="c-long"> ilustrativo</span> · dados fictícios</span></p>
    <div class="c-panel">
      <span class="c-light" aria-hidden="true"></span><span class="c-scan" aria-hidden="true"></span>
      <ol class="c-layers">${renderLayers(layers)}</ol>
    </div>
  </div>`;
}

// The decision line: solid, pigmented, the architecture of the page. The case
// rests on it; the brand line rests beside it; below it is the team's side.
const bar = '<span class="c-bar" aria-hidden="true"><span class="c-glint"></span><span class="c-pulse"></span></span>';

// The object itself: paper → window → paper, with the provenance links layer.
const renderObject = (data, label, options) => `<div class="c-stage"><div class="c-obj">
      ${renderEmail(data.email)}
      ${renderWindow(data.layers, label)}
      ${renderReply(data.reply, options)}
      <svg class="c-links" aria-hidden="true" focusable="false"><path/></svg>
    </div></div>`;

// «O caso por dentro»: one object. Paper (the customer's words) → the window
// (what the system verified, what a person confirmed) → paper (the prepared
// reply) → the solid line where the case stops for the team's decision.
// The prerendered HTML is the complete final state; case.js only animates it.
export function renderCase(data = heroCase) {
  return `<figure class="caso" id="${data.id}" data-case-state="ready" aria-labelledby="${data.id}-titulo">
    <p class="sr-only" id="${data.id}-titulo">Exemplo ilustrativo: um pedido de devolução preparado por dentro, até à decisão da equipa.</p>
    ${renderObject(data, 'O que o sistema verificou e a regra que a loja confirmou')}
    <div class="c-rail" data-decisao>
      ${bar}
      <p class="c-line">${e(data.line.lead)} <span class="c-line-word">${e(data.line.word)}</span></p>
      <div class="c-rail-row">
        <p class="c-stack">${e(hero.stack)}</p>
        <div class="c-decide">
          <p class="c-decision">${glyph('decision')}<span class="c-state"><span class="c-state-pending">${e(data.stop.pending)}</span><span class="c-state-ready">${e(data.stop.state)}</span></span><span class="c-sep" aria-hidden="true">·</span><strong>${e(data.stop.owner)}</strong></p>
          <p class="c-inbox">${e(data.stop.inbox)}</p>
        </div>
      </div>
    </div>
  </figure>`;
}

function renderStop(stop, index) {
  return `<div class="c-stop" id="stop-${stop.id}" data-stop="${stop.id}"${index ? ' data-inactive' : ''}>
    <figure class="caso caso-stop" aria-labelledby="stop-${stop.id}-titulo">
      <p class="c-stop-name" id="stop-${stop.id}-titulo">${e(stop.tab)}</p>
      ${renderObject(stop, 'O que o sistema verificou e o que não pôde usar', { hint: false })}
      <div class="c-rail" data-decisao>
        ${bar}
        <div class="c-rail-row">
          <p class="c-cause"><span class="c-label">${e(stop.stop.label)}</span>${e(stop.stop.cause)}</p>
          <div class="c-decide"><p class="c-decision"${stop.stop.decisionId ? ` id="origem-${stop.stop.decisionId}"` : ''}>${glyph('decision')}<strong>${e(stop.stop.owner)}</strong></p></div>
        </div>
      </div>
    </figure>
  </div>`;
}

export function renderStops() {
  return `<section class="c-stops" id="quando-para" aria-labelledby="stops-title">
    <div class="c-stops-head">
      <h2 id="stops-title">Quando pára</h2>
      <p>Quando não consegue provar, ou quando o caso pede uma ação na encomenda, o sistema pára antes — e diz porquê. A resposta fica preparada.</p>
      <div class="c-tabs" aria-label="Escolher um caso">${stops.map((stop, index) => `<button type="button" class="c-tab" id="tab-${stop.id}" data-tab="${stop.id}" aria-controls="stop-${stop.id}" aria-selected="${index === 0}" tabindex="${index ? -1 : 0}">${glyph(index ? 'decision' : 'unknown')}${e(stop.tab)}</button>`).join('')}</div>
    </div>
    ${stops.map(renderStop).join('')}
  </section>`;
}

export function renderClaridade() {
  return `<header class="c-header">
    <a class="c-wordmark" href="#inicio" aria-label="Mail Reply Assistant, início">Mail Reply Assistant</a>
    ${headerCta()}
  </header>
  <main id="principal" tabindex="-1">
    <section class="c-hero" id="inicio" aria-labelledby="hero-title">
      <div class="c-intro">
        <p class="c-category">${e(hero.category)}</p>
        <h1 id="hero-title">${e(hero.title)}</h1>
        <div class="c-intro-side">
          <p class="c-lede">${e(hero.lede)}</p>
          <div class="c-actions">${cta('c-cta-hero')}<a class="c-textlink" href="#quando-para">${e(hero.secondary)} <span aria-hidden="true">↓</span></a></div>
        </div>
      </div>
      ${renderCase()}
    </section>
    ${renderStops()}
  </main>${renderLeadDialog()}`;
}
