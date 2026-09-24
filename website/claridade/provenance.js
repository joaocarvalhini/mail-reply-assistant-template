// «Porque diz isto?»: every marked phrase of a prepared reply lights the layer it
// came from, and every layer lights the phrases it produced. Hover and focus
// preview; click, tap, Enter or Space pin; Escape clears. Nothing depends only on
// hover, and the relation is also in the markup (aria-describedby).
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const finePointer = matchMedia('(hover: hover) and (pointer: fine)');

export function mountProvenance(figure) {
  const marks = [...figure.querySelectorAll('.c-prov')];
  if (!marks.length) return;
  const obj = figure.querySelector('.c-obj');
  const svg = figure.querySelector('.c-links'), path = svg?.querySelector('path');
  let pinned = null;

  marks.forEach(mark => {
    mark.tabIndex = 0;
    mark.setAttribute('role', 'button');
    mark.setAttribute('aria-pressed', 'false');
  });
  const hint = figure.querySelector('[data-hint] .c-hint-how');
  const updateHint = () => { if (hint) hint.textContent = finePointer.matches ? 'Passe o cursor ou clique numa frase marcada.' : 'Toque numa frase marcada para ver a origem.'; };
  updateHint(); finePointer.addEventListener?.('change', updateHint);

  const origin = src => document.getElementById('origem-' + src);

  function light(src) {
    if (src) figure.dataset.focus = src; else delete figure.dataset.focus;
    figure.querySelectorAll('.is-lit').forEach(element => element.classList.remove('is-lit'));
    document.querySelectorAll('.c-decision.is-lit').forEach(element => { if (!src || element.id !== 'origem-' + src) element.classList.remove('is-lit'); });
    if (!src) { link(null); return; }
    origin(src)?.classList.add('is-lit');
    marks.filter(mark => mark.dataset.src === src).forEach(mark => mark.classList.add('is-lit'));
    link(src);
  }

  // A short dotted path from the origin to the phrase, when both are in the object.
  function link(src) {
    if (!svg || !path) return;
    const from = src && origin(src), to = src && marks.find(mark => mark.dataset.src === src);
    if (!from || !to || !obj.contains(from)) { svg.classList.remove('is-on'); return; }
    const base = obj.getBoundingClientRect(), a = from.getBoundingClientRect(), b = to.getClientRects()[0] || to.getBoundingClientRect();
    let d;
    if (b.left > a.right - 24) {
      const x0 = a.right - base.left, y0 = a.top + a.height / 2 - base.top, x1 = b.left - base.left - 4, y1 = b.top + b.height / 2 - base.top;
      const mid = (x0 + x1) / 2;
      d = `M${x0} ${y0} C${mid} ${y0} ${mid} ${y1} ${x1} ${y1}`;
    } else {
      const x0 = a.left + Math.min(a.width - 16, 48) - base.left, y0 = a.bottom - base.top, x1 = b.left + 12 - base.left, y1 = b.top - base.top - 3;
      const mid = (y0 + y1) / 2;
      d = `M${x0} ${y0} C${x0} ${mid} ${x1} ${mid} ${x1} ${y1}`;
    }
    path.setAttribute('d', d);
    svg.classList.add('is-on');
    if (!reduced.matches && path.animate) {
      const length = path.getTotalLength();
      path.animate([{ strokeDashoffset: length }, { strokeDashoffset: 0 }], { duration: 180, easing: 'ease-out' });
    }
  }

  function pin(src) {
    pinned = pinned === src ? null : src;
    marks.forEach(mark => mark.setAttribute('aria-pressed', String(!!pinned && mark.dataset.src === pinned)));
    light(pinned);
  }

  marks.forEach(mark => {
    const src = mark.dataset.src;
    mark.addEventListener('pointerenter', event => { if (event.pointerType === 'mouse' && !pinned) light(src); });
    mark.addEventListener('pointerleave', event => { if (event.pointerType === 'mouse') light(pinned); });
    mark.addEventListener('focus', () => light(src));
    mark.addEventListener('blur', () => light(pinned));
    mark.addEventListener('click', () => pin(src));
    mark.addEventListener('keydown', event => {
      if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); pin(src); }
    });
  });

  // Reverse direction: a layer lights the phrases it produced (pointer and tap).
  figure.querySelectorAll('.c-window [id^="origem-"]').forEach(layer => {
    const src = layer.id.replace('origem-', '');
    if (!marks.some(mark => mark.dataset.src === src)) return;
    layer.addEventListener('pointerenter', event => { if (event.pointerType === 'mouse' && !pinned) light(src); });
    layer.addEventListener('pointerleave', event => { if (event.pointerType === 'mouse') light(pinned); });
    layer.addEventListener('click', () => pin(src));
  });

  document.addEventListener('keydown', event => { if (event.key === 'Escape' && (pinned || figure.dataset.focus)) { pinned = null; pin(null); } });
  document.addEventListener('pointerdown', event => { if (pinned && !figure.contains(event.target)) { pinned = null; pin(null); } });
  addEventListener('resize', () => { if (figure.dataset.focus) link(figure.dataset.focus); }, { passive: true });
}
