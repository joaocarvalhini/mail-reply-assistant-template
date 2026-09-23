import { renderDirection, renderOperation } from './page.js';
import { operations } from './content.js';
import { mountLeadForm } from '../components/lead-form.js';

const app = document.querySelector('#direction-app');
if (!app.hasChildNodes()) app.innerHTML = renderDirection();
mountLeadForm();
// The case animation is optional: if its module fails, the complete case is shown
// and the rest of the page keeps working.
import('./case.js').then(({ mountCase }) => mountCase(), () => {
  clearTimeout(window.mraCaseBoot?.timer);
  document.documentElement.dataset.caseMotion = 'final';
});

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

reduced.addEventListener('change', () => animations.forEach(animation => animation.cancel()));
