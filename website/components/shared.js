export const escapeHTML = (value = '') => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const paths = {
  arrow: '<path d="M4 12h15m-6-6 6 6-6 6"/>',
  down: '<path d="M12 4v15m-6-6 6 6 6-6"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="1.5"/><path d="m3 6 9 7 9-7"/>',
  reply: '<path d="m10 4-7 7 7 7M3 11h11a7 7 0 0 1 7 7v2"/>',
  order: '<path d="m3 7 9-4 9 4v11l-9 4-9-4V7Zm0 0 9 4 9-4M12 11v11M7.5 5 17 9v5"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  plus: '<path d="M5 12h14M12 5v14"/>',
  person: '<circle cx="12" cy="7" r="3"/><path d="M5 21v-3a7 7 0 0 1 14 0v3"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  pause: '<path d="M8 4v16M16 4v16"/>',
};
export const icon = name => `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${paths[name] || paths.mail}</svg>`;
export const mark = `<svg class="brand-mark" viewBox="0 0 36 36" aria-hidden="true"><path d="M5 9h26v19H5zM5 9l13 11L31 9M6 28l9-10m15 10-9-10"/></svg>`;
export const button = (label, href, secondary = false) => `<a class="button ${secondary ? 'button-secondary' : ''}" href="${escapeHTML(href)}">${escapeHTML(label)}${icon('arrow')}</a>`;
