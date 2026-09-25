// Claridade simplificada (A e B). The frozen C1 modules run unchanged (../main.js mounts the hero,
// provenance, the lead dialog and the header); this adds the store switcher and one finite entry
// per composition, played once when it is reached.
const root = document.documentElement;
const app = document.querySelector('#claridade-app');

async function start() {
  // Without the prerender, render the page first so that C1 finds its markup.
  if (!app.hasChildNodes()) app.innerHTML = (await import('./page.js')).renderSimples();
  await import('../main.js');

  const header = document.querySelector('.c-header');
  const heroCta = document.querySelector('.c-cta-hero');
  const finalCta = document.querySelector('.s-final-cta');
  const how = document.querySelector('.s-how');
  // The stores reuse C1's stops.js; a store chosen by the visitor answers without the entry's delays.
  if (how) {
    const switched = event => { if (event.target.closest('.c-tab')) how.dataset.switched = ''; };
    how.addEventListener('click', switched, true);
    how.addEventListener('keydown', switched, true);
    import('../stops.js').then(({ mountStops }) => { mountStops(how); root.dataset.sJs = 'ready'; }, () => { delete root.dataset.sJs; });
  }
  let heroVisible = true;
  if (!('IntersectionObserver' in window)) { delete root.dataset.sMotion; return; }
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
  root.dataset.sMotion = 'ready';
}

start().catch(() => { delete root.dataset.sMotion; delete root.dataset.sJs; });
