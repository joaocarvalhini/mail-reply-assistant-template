import { renderDirection, renderOperation } from './page.js';
import { operations } from './content.js';
import { mountLeadForm } from '../components/lead-form.js';

const app = document.querySelector('#direction-app');
if (!app.hasChildNodes()) app.innerHTML = renderDirection();
mountLeadForm();

// Solid paper header; separation only once content passes underneath it.
const header = document.querySelector('.site-header');
function updateHeader() { header.classList.toggle('is-scrolled', scrollY > 8); }
new ResizeObserver(() => {
  document.documentElement.style.setProperty('--header-height', `${header.offsetHeight}px`);
}).observe(header);
window.addEventListener('scroll', updateHeader, { passive: true });
window.addEventListener('pageshow', updateHeader);
updateHeader();

const reduced = matchMedia('(prefers-reduced-motion: reduce)');
const desktop = matchMedia('(min-width: 900px)');
const tabs = [...document.querySelectorAll('[role="tab"][data-store]')];
const panel = document.querySelector('#operation-panel');
let current = operations[0].id;
let animations = [];
function selectStore(id) {
  if (id === current) return;
  const operation = operations.find(item => item.id === id);
  if (!operation) return;
  current = id;
  animations.forEach(animation => animation.cancel());
  tabs.forEach(tab => {
    const selected = tab.dataset.store === id;
    tab.setAttribute('aria-selected', String(selected));
    tab.tabIndex = selected ? 0 : -1;
    tab.querySelector('.store-name>span').textContent = selected ? '↳' : '↗';
  });
  panel.setAttribute('aria-labelledby', 'store-' + id);
  panel.dataset.store = id;
  panel.innerHTML = renderOperation(operation);
  document.querySelector('#operation-status').textContent = `${operation.name}: ${operation.rule}. ${operation.consequence} ${operation.next}`;
  if (!reduced.matches) {
    // Each operational layer arrives from its place in the case. Finite, readable,
    // and cancellable even when visitors switch operations quickly.
    animations = ['.rule-sheet', '.prepared-sheet', '.operation-attachment'].map((selector, index) => {
      const element = panel.querySelector(selector);
      const resting = getComputedStyle(element).transform;
      return element.animate([
        { transform: `translate(${id === 'b' ? 20 : -14}px, ${index === 2 ? 24 : 10}px) rotate(${id === 'c' ? -2 : 2}deg)`, opacity: .55 },
        { transform: resting, opacity: 1 },
      ], { duration: 300 + index * 60, easing: 'cubic-bezier(.2,.7,.2,1)' });
    });
  }
}
tabs.forEach((tab, index) => {
  tab.addEventListener('click', () => selectStore(tab.dataset.store));
  tab.addEventListener('keydown', event => {
    let next;
    if (event.key === 'ArrowRight') next = (index + 1) % tabs.length;
    if (event.key === 'ArrowLeft') next = (index + tabs.length - 1) % tabs.length;
    if (event.key === 'Home') next = 0;
    if (event.key === 'End') next = tabs.length - 1;
    if (next === undefined) return;
    event.preventDefault(); tabs[next].focus(); selectStore(tabs[next].dataset.store);
  });
});

const figure = document.querySelector('#case-object');
const host = document.querySelector('#case-webgl');
let scene = null, pending = false, failed = false, generation = 0, pageActive = true;
function eligible() {
  const bounds = figure.getBoundingClientRect();
  return pageActive && !document.hidden && desktop.matches && !reduced.matches && bounds.bottom > 0 && bounds.top < innerHeight + 150;
}
function release() { generation++; scene?.dispose(); scene = null; }
async function adapt() {
  if (!desktop.matches || reduced.matches || !pageActive) { release(); return; }
  if (pending || scene || failed || !eligible()) return;
  pending = true;
  const requestGeneration = generation;
  try {
    const [{ mountEnvelope }] = await Promise.all([import('./envelope.js'), document.fonts.ready]);
    if (requestGeneration !== generation || !eligible()) return;
    scene = mountEnvelope(host, figure, () => { failed = true; scene = null; });
  } catch {
    failed = true; host.replaceChildren(); figure.dataset.renderer = 'paper';
  } finally {
    pending = false;
    if (requestGeneration !== generation && eligible()) adapt();
  }
}
desktop.addEventListener('change', adapt);
reduced.addEventListener('change', () => { animations.forEach(animation => animation.cancel()); adapt(); });
window.addEventListener('scroll', adapt, { passive: true });
document.addEventListener('visibilitychange', adapt);
window.addEventListener('pagehide', () => { pageActive = false; release(); });
window.addEventListener('pageshow', () => { pageActive = true; adapt(); });
adapt();
