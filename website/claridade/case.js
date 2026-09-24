// «O caso por dentro»: one finite entry that explains causality — read, verify,
// apply, calculate, compose, stop — then nothing moves. The prerendered HTML is
// already the final state: without JavaScript, with reduced motion or if this
// module fails, the complete case is shown. Any wheel, key, touch, click or a
// real scroll during the entry jumps straight to the final state.
const EASE = 'cubic-bezier(.2,.7,.2,1)';
const root = document.documentElement;
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const compact = matchMedia('(max-width: 979px)');

export function mountCase(figure = document.querySelector('#caso')) {
  if (!figure) return;
  clearTimeout(window.mraClaridadeBoot?.timer);
  const obj = figure.querySelector('.c-obj');
  let animations = [], timers = [], ghosts = [], observer = null, done = false, unlisten = () => {};

  function finish() {
    timers.forEach(clearTimeout); timers = [];
    ghosts.forEach(ghost => ghost.remove()); ghosts = [];
    unlisten(); unlisten = () => {};
    root.dataset.cMotion = 'final';
    figure.dataset.caseState = 'ready';
  }
  function settle() {
    done = true;
    animations.forEach(animation => animation.cancel()); animations = [];
    observer?.disconnect(); observer = null;
    finish();
  }

  function play() {
    if (done) return;
    done = true; // one entry per page view
    observer?.disconnect(); observer = null;
    const k = compact.matches ? .8 : 1;
    const $ = selector => figure.querySelector(selector);
    const $$ = selector => [...figure.querySelectorAll(selector)];
    const add = (element, keyframes, at, duration, options = {}) => {
      if (!element) return null;
      const animation = element.animate(keyframes, { delay: at * k, duration: duration * k, easing: EASE, fill: 'backwards', ...options });
      animations.push(animation);
      return animation;
    };
    const at = (state, ms) => timers.push(setTimeout(() => { figure.dataset.caseState = state; }, ms * k));

    // 0–300 ms: the window is empty and dim — the system has not looked yet.
    // Read: morning light passes over the customer's words; the marks appear.
    const glow = 'linear-gradient(var(--light), var(--light))';
    $$('.c-email .c-read').forEach((span, index) => {
      add(span, [
        { backgroundImage: glow, backgroundSize: '0% 100%' },
        { backgroundImage: glow, backgroundSize: '100% 100%', offset: .6 },
        { backgroundImage: glow, backgroundSize: '100% 100%' },
      ], 250 + index * 90, 360, { fill: 'none' });
      add(span.querySelector('.g'), [{ opacity: .2, transform: 'scale(.6)' }, { opacity: 1, transform: 'none' }], 420 + index * 90, 160);
    });

    // Verify: the lightbox comes on and the light scans the plates top-left to bottom-right.
    // Each plate goes from dim to sharp as the light passes and keeps a lit edge.
    add($('.c-light'), [{ opacity: 0 }, { opacity: .55, offset: .25 }, { opacity: 1 }], 480, 900);
    add($('.c-scan'), [
      { opacity: 0, transform: 'translateX(-120%) rotate(8deg)' },
      { opacity: 1, offset: .2 },
      { opacity: 1, offset: .75 },
      { opacity: 0, transform: 'translateX(330%) rotate(8deg)' },
    ], 520, 1000, { pseudoElement: '::before', fill: 'none' });
    // The papers catch the light on the edge that faces the window.
    for (const paper of $$('.c-email, .c-reply')) add(paper, [{ opacity: 0 }, { opacity: 1 }], 560, 700, { pseudoElement: '::after' });
    at('verifying', 520);
    // Read → verify under the lens (one reading after the other) → apply the rule → calculate.
    const form = { 'c-reading': 560, 'c-plate': 700, 'c-crystal': 1000, 'c-calc': 1300 };
    $$('.c-layer').forEach(layer => {
      const kind = Object.keys(form).find(name => layer.classList.contains(name));
      const start = form[kind] ?? 700;
      if (kind === 'c-crystal') {
        // Apply: the confirmed rule settles onto the data (≤ 2 px overshoot) and its seal is drawn.
        add(layer, [
          { opacity: .2, transform: 'translateY(-9px)' },
          { opacity: 1, transform: 'translateY(1.5px)', offset: .72 },
          { opacity: 1, transform: 'none' },
        ], start, 300);
        add(layer.querySelector('.c-seal'), [{ clipPath: 'inset(0 100% 0 0)' }, { clipPath: 'inset(0 0 0 0)' }], start + 200, 240);
      } else {
        add(layer, [{ opacity: .2 }, { opacity: 1 }], start, kind === 'c-calc' ? 150 : 200);
      }
      add(layer.querySelector(':scope > .c-edge'), [{ transform: 'scaleX(0)', opacity: 1 }, { transform: 'none', opacity: 1 }], start + 40, 240);
    });
    $$('.c-plate .c-datum + .c-datum').forEach((datum, index) => add(datum, [{ opacity: .35 }, { opacity: 1 }], 840 + index * 120, 180));
    at('applying', 1000);
    // Calculate: the tokens are already there (delivery date, the rule's days);
    // the result appears sharp — no rolling counter.
    add($('.c-calc .c-result'), [{ opacity: 0 }, { opacity: 1 }], 1400, 150);

    // Compose: the reply is set line by line and each marked phrase receives its
    // value from the layer it came from, along a short path.
    at('composing', 1500);
    for (const selector of ['.c-reply .c-prefix', '.c-reply .c-body', '.c-reply .c-sign']) {
      add($(selector), [{ clipPath: 'inset(0 0 100% 0)' }, { clipPath: 'inset(0 0 0 0)' }], selector.endsWith('sign') ? 1880 : 1500, selector.endsWith('body') ? 420 : 200);
    }
    const base = obj.getBoundingClientRect();
    $$('.c-reply .c-prov[data-travel]').forEach((mark, index) => {
      const source = $(`#origem-${mark.dataset.src} .c-v`);
      if (!source) return;
      // A datum lands on its own word (#1042); a rule or a result lands where its phrase begins.
      const anchor = mark.dataset.kind === 'data' ? mark.querySelector('.c-tail') || mark : mark;
      const from = source.getBoundingClientRect(), to = anchor.getClientRects()[0] || anchor.getBoundingClientRect();
      const ghost = document.createElement('span');
      ghost.className = 'c-ghost'; ghost.setAttribute('aria-hidden', 'true');
      ghost.textContent = mark.dataset.travel;
      obj.append(ghost); ghosts.push(ghost);
      // Land on the mark, kept inside the object when the phrase starts at a line end.
      const x0 = from.left - base.left, y0 = from.top - base.top;
      const x1 = Math.max(0, Math.min(to.left - base.left, base.width - ghost.offsetWidth - 4)), y1 = to.top - base.top - 2;
      const delay = 1600 + index * 120;
      const flight = add(ghost, [
        { opacity: 0, transform: `translate(${x0}px, ${y0}px)` },
        { opacity: 1, transform: `translate(${x0}px, ${y0}px)`, offset: .15 },
        { opacity: 1, transform: `translate(${x1}px, ${y1}px)`, offset: .82 },
        { opacity: 0, transform: `translate(${x1}px, ${y1}px)` },
      ], delay, 460, { fill: 'both' });
      add(mark.querySelector('.g'), [{ opacity: 0, transform: 'scale(.3)' }, { opacity: 1, transform: 'none' }], delay + 360, 140);
      flight?.finished.then(() => ghost.remove(), () => {});
    });

    // Stop: the case settles on the line; the line lights once, left to right.
    add($('.c-pulse'), [{ transform: 'translateX(-110%)' }, { transform: 'translateX(420%)' }], 2080, 320, { fill: 'none' });
    timers.push(setTimeout(() => { figure.dataset.caseState = 'ready'; }, 2250 * k));
    add($('.c-hint'), [{ opacity: 0 }, { opacity: 1 }], 2250, 150);

    root.dataset.cMotion = 'playing';
    figure.dataset.caseState = 'reading';
    listen();
    Promise.all(animations.map(animation => animation.finished)).then(() => {
      if (!animations.length) return;
      animations = [];
      finish();
    }, () => {});
  }

  // Interruption: the visitor's intent always wins over the demonstration.
  function listen() {
    const startY = scrollY, startedAt = performance.now();
    const stop = () => settle();
    const onScroll = () => { if (performance.now() - startedAt > 350 && Math.abs(scrollY - startY) > 140) settle(); };
    const onTouch = () => { if (performance.now() - startedAt > 350) settle(); };
    addEventListener('wheel', stop, { passive: true });
    addEventListener('keydown', stop);
    addEventListener('scroll', onScroll, { passive: true });
    addEventListener('touchstart', onTouch, { passive: true });
    figure.addEventListener('pointerdown', stop);
    unlisten = () => {
      removeEventListener('wheel', stop); removeEventListener('keydown', stop);
      removeEventListener('scroll', onScroll); removeEventListener('touchstart', onTouch);
      figure.removeEventListener('pointerdown', stop);
    };
  }

  reduced.addEventListener('change', () => { if (reduced.matches) settle(); });
  if (root.dataset.cMotion !== 'pending' || reduced.matches) { settle(); return; }
  figure.dataset.caseState = 'waiting';
  const start = () => {
    if (done) return;
    if (!('IntersectionObserver' in window)) { play(); return; }
    observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) play();
    }, { rootMargin: '0px 0px -18% 0px' });
    observer.observe(figure.querySelector('.c-window'));
  };
  // Fonts settle the layout first; a slow font never keeps the case dim for long.
  Promise.race([document.fonts?.ready ?? Promise.resolve(), new Promise(resolve => setTimeout(resolve, 600))]).then(start);
}
