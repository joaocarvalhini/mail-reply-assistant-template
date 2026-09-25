// Claridade homepage. The frozen C1 modules run unchanged (../main.js mounts the
// hero, provenance, «Quando pára», the lead dialog and the header); this file
// only adds the chapters: one shared observer, one finite entry per composition.
const root = document.documentElement;
const app = document.querySelector('#claridade-app');

async function start() {
  // Without the prerender, render the page first so that C1 finds its markup.
  if (!app.hasChildNodes()) app.innerHTML = (await import('./page.js')).renderHome();
  await import('../main.js');

  const header = document.querySelector('.c-header');
  const finalCta = document.querySelector('.h-final-cta');
  const heroCta = document.querySelector('.c-cta-hero');
  const lojas = document.querySelector('#lojas');
  // The store switcher reuses C1's stops.js (already loaded): mounted at once, so the
  // chapter never changes height under the reader.
  if (lojas) import('../stops.js').then(({ mountStops }) => mountStops(lojas));
  let heroVisible = true;
  if (!('IntersectionObserver' in window)) { delete root.dataset.hMotion; return; }
  const seen = new IntersectionObserver(entries => entries.forEach(entry => {
    const el = entry.target;
    if (el === heroCta) { heroVisible = entry.isIntersecting; return; }
    if (el === finalCta) {
      // One solid call to action at a time: the final one replaces the header's.
      header.classList.toggle('is-cta-away', !entry.isIntersecting && !heroVisible);
      return;
    }
    if (!entry.isIntersecting) return;
    el.dataset.seen = '';
    seen.unobserve(el);
  }), { rootMargin: '0px 0px -15% 0px' });
  document.querySelectorAll('[data-stage]').forEach(stage => seen.observe(stage));
  if (heroCta) seen.observe(heroCta);
  if (finalCta) seen.observe(finalCta);
  root.dataset.hMotion = 'ready';
}

start().catch(() => { delete root.dataset.hMotion; });
