// «O Caso»: one finite entry that shows causality — the email is read, the order
// is found, the store's rule is applied, the deadline is calculated and the draft
// is written — then everything stays still. No loop, no ambient motion.
// The prerendered HTML is already the final state: without JavaScript, with
// reduced motion or if this module fails, the complete case is shown.
const EASE = 'cubic-bezier(.2,.7,.2,1)';
const root = document.documentElement;
const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const compact = matchMedia('(max-width: 979px)');

export function mountCase() {
  const figure = document.querySelector('#caso');
  if (!figure) return;
  clearTimeout(window.mraCaseBoot?.timer);
  let animations = [], timers = [], observer = null, done = false;

  function settle() {
    done = true;
    timers.forEach(clearTimeout); timers = [];
    animations.forEach(animation => animation.cancel()); animations = [];
    observer?.disconnect(); observer = null;
    root.dataset.caseMotion = 'final';
    figure.dataset.caseState = 'ready';
  }

  function play() {
    if (done) return;
    done = true; // one entry per page view
    observer?.disconnect(); observer = null;
    const scale = compact.matches ? .8 : 1;
    const one = selector => figure.querySelector(selector);
    const add = (element, keyframes, delay, duration) => {
      if (element) animations.push(element.animate(keyframes, { delay: delay * scale, duration: duration * scale, easing: EASE, fill: 'backwards' }));
    };
    const sweep = height => [{ backgroundSize: `0% ${height}` }, { backgroundSize: `100% ${height}` }];
    const arrive = (x, y) => [{ opacity: 0, transform: `translate(${x}px, ${y}px)` }, { opacity: 1, transform: 'none' }];

    // Read: the order number and the request are marked in the customer's words.
    add(one('.caso-email .m-data'), sweep('100%'), 250, 220);
    add(one('.caso-email .m-read'), sweep('1.5px'), 330, 260);
    // Find, apply, calculate: the path runs through each check in the order the work happens.
    add(one('.caso-fio'), [{ transform: 'scaleY(0)' }, { transform: 'none' }], 480, 1180);
    add(one('.caso-ramo'), [{ transform: 'scaleX(0)' }, { transform: 'none' }], 1560, 200);
    const timing = { read: [520, 170], data: [0, 170], rule: [1000, 220], calc: [1300, 170] };
    let dataDelay = 610;
    figure.querySelectorAll('.caso-motor li').forEach(row => {
      const [at, duration] = timing[row.dataset.kind] || timing.data;
      const delay = row.dataset.kind === 'data' ? (dataDelay += 90) - 90 : at;
      add(row, row.dataset.kind === 'rule' ? arrive(14, 0) : arrive(-8, 0), delay, duration);
    });
    add(one('.caso-motor [data-kind="calc"] b'), arrive(0, 6), 1390, 280);
    // Write: the draft arrives, then its phrases take the colour of their source.
    add(one('.caso-rascunho'), arrive(0, 12), 1650, 240);
    add(one('.caso-rascunho .m-data'), sweep('100%'), 1900, 240);
    add(one('.caso-rascunho .m-rule'), sweep('2px'), 2000, 260);
    figure.querySelectorAll('.caso-rascunho .m-tag').forEach((tag, index) => add(tag, arrive(0, 4), 2100 + index * 100, 160));
    // Hand over: the case stops at the team's decision.
    add(one('.caso-etiqueta'), arrive(0, 6), 2200, 180);
    add(one('.caso-enviar'), arrive(0, 6), 2270, 180);

    root.dataset.caseMotion = 'playing';
    figure.dataset.caseState = 'reading';
    for (const [state, at] of [['context', 520], ['rule', 1000], ['draft', 1650]]) {
      timers.push(setTimeout(() => { figure.dataset.caseState = state; }, at * scale));
    }
    Promise.all(animations.map(animation => animation.finished)).then(() => {
      if (!animations.length) return;
      timers.forEach(clearTimeout); timers = []; animations = [];
      root.dataset.caseMotion = 'final';
      figure.dataset.caseState = 'ready';
    }, () => {});
  }

  reduced.addEventListener('change', () => { if (reduced.matches) settle(); });
  if (root.dataset.caseMotion !== 'pending' || reduced.matches) { settle(); return; }
  figure.dataset.caseState = 'waiting';
  const start = () => {
    if (done) return;
    if (!('IntersectionObserver' in window)) { play(); return; }
    observer = new IntersectionObserver(entries => {
      if (entries.some(entry => entry.isIntersecting)) play();
    }, { rootMargin: '0px 0px -12% 0px' });
    observer.observe(figure.querySelector('.caso-painel'));
  };
  // Fonts settle the layout first; a slow font never keeps the case hidden for long.
  Promise.race([document.fonts?.ready ?? Promise.resolve(), new Promise(resolve => setTimeout(resolve, 600))]).then(start);
}
