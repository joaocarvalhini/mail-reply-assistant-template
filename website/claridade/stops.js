// «Quando pára»: one object, two reasons to stop. Without this module both
// cases stay visible one after the other; with it, a tablist re-resolves the
// same object. Switching is instant with reduced motion.
const EASE = 'cubic-bezier(.2,.7,.2,1)';
const reduced = matchMedia('(prefers-reduced-motion: reduce)');

export function mountStops(section) {
  if (!section) return;
  const tabs = [...section.querySelectorAll('.c-tab')];
  const panels = [...section.querySelectorAll('.c-stop')];
  const list = section.querySelector('.c-tabs');
  list.setAttribute('role', 'tablist');
  tabs.forEach(tab => { tab.setAttribute('role', 'tab'); });
  panels.forEach(panel => {
    panel.setAttribute('role', 'tabpanel');
    panel.setAttribute('aria-labelledby', 'tab-' + panel.dataset.stop);
    panel.tabIndex = 0;
    panel.hidden = panel.hasAttribute('data-inactive');
  });
  // The tabs now name each case; the stacked headings stay for assistive technology.
  section.querySelectorAll('.c-stop-name').forEach(name => name.classList.add('sr-only'));
  section.dataset.stops = 'ready';
  let current = tabs.find(tab => tab.getAttribute('aria-selected') === 'true')?.dataset.tab;
  let animations = [];

  function select(id, focus = false) {
    const tab = tabs.find(item => item.dataset.tab === id);
    if (!tab) return;
    if (focus) tab.focus();
    if (id === current) return;
    current = id;
    animations.forEach(animation => animation.cancel()); animations = [];
    tabs.forEach(item => {
      const selected = item === tab;
      item.setAttribute('aria-selected', String(selected));
      item.tabIndex = selected ? 0 : -1;
    });
    panels.forEach(panel => { panel.hidden = panel.dataset.stop !== id; });
    const panel = panels.find(item => item.dataset.stop === id);
    if (reduced.matches || !panel) return;
    // Re-resolve: the case is read again, the layers resolve (sharp or fog),
    // the reply is set, and the line lights once.
    const add = (element, keyframes, delay, duration, options = {}) => {
      if (element) animations.push(element.animate(keyframes, { delay, duration, easing: EASE, fill: 'backwards', ...options }));
    };
    add(panel.querySelector('.c-light'), [{ opacity: .35 }, { opacity: 1 }], 0, 360);
    panel.querySelectorAll('.c-layer').forEach((layer, index) => add(layer, [{ opacity: .2 }, { opacity: 1 }], 80 + index * 90, layer.dataset.material === 'fog' ? 320 : 200));
    add(panel.querySelector('.c-reply .c-body'), [{ clipPath: 'inset(0 0 100% 0)' }, { clipPath: 'inset(0 0 0 0)' }], 340, 320);
    add(panel.querySelector('.c-pulse'), [{ transform: 'translateX(-110%)' }, { transform: 'translateX(420%)' }], 620, 300, { fill: 'none' });
  }

  tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => select(tab.dataset.tab));
    tab.addEventListener('keydown', event => {
      let next;
      if (event.key === 'ArrowRight') next = (index + 1) % tabs.length;
      if (event.key === 'ArrowLeft') next = (index + tabs.length - 1) % tabs.length;
      if (event.key === 'Home') next = 0;
      if (event.key === 'End') next = tabs.length - 1;
      if (next === undefined) return;
      event.preventDefault();
      select(tabs[next].dataset.tab, true);
    });
  });
  reduced.addEventListener('change', () => { if (reduced.matches) { animations.forEach(animation => animation.cancel()); animations = []; } });
}
