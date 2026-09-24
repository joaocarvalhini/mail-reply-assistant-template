import { renderClaridade } from './page.js';
import { hero } from './content.js';
import { mountLeadForm } from '../components/lead-form.js';

const root = document.documentElement;
const app = document.querySelector('#claridade-app');
if (!app.hasChildNodes()) app.innerHTML = renderClaridade();
// Review-only control: the approved D2 headline of R1 in the same composition.
if (new URLSearchParams(location.search).get('titulo') === 'd2') document.querySelector('#hero-title').textContent = hero.titleD2;
mountLeadForm();

// Each enhancement is optional. If the case module fails, the complete case is
// shown; provenance and the stop switcher fail independently.
import('./case.js').then(({ mountCase }) => mountCase(), () => {
  clearTimeout(window.mraClaridadeBoot?.timer);
  root.dataset.cMotion = 'final';
});
import('./provenance.js').then(({ mountProvenance }) => document.querySelectorAll('.caso').forEach(mountProvenance), () => {});
import('./stops.js').then(({ mountStops }) => mountStops(document.querySelector('#quando-para')), () => {});

// Solid header; separation only once content passes underneath it.
const header = document.querySelector('.c-header');
const updateHeader = () => header.classList.toggle('is-scrolled', scrollY > 8);
new ResizeObserver(() => root.style.setProperty('--header-height', `${header.offsetHeight}px`)).observe(header);
addEventListener('scroll', updateHeader, { passive: true });
addEventListener('pageshow', updateHeader);
updateHeader();

// One call to action at a time: the header's stays quiet while the hero's own
// is on screen, and becomes solid once it has scrolled away.
const heroCta = document.querySelector('.c-cta-hero');
if (heroCta && 'IntersectionObserver' in window) {
  new IntersectionObserver(([entry]) => header.classList.toggle('is-cta-away', !entry.isIntersecting), { rootMargin: '-72px 0px 0px 0px' }).observe(heroCta);
} else header.classList.add('is-cta-away');
