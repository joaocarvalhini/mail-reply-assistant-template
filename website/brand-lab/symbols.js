/* Brand lab — símbolo-objeto do Mail Reply Assistant. Exploração, ronda 1 (25/09/2026).
   Nada aqui está aprovado; nada disto entra no site.

   Gramática comum às quatro direções (Product Vision §J, «A decisão é matéria»):
   - o sistema é luz: vidro, contorno, nitidez;
   - a decisão humana é matéria: o único sólido e a única cor (magenta), sempre dentro de
     [data-decisao] — o harness verifica-o;
   - monocromático: o contorno continua a ser o sistema e o preenchimento a decisão.

   Este módulo não toca no DOM: o laboratório (lab.js), a exportação dos ícones e os testes
   usam as mesmas funções, por isso só há uma geometria por direção. */

export const palette = {
  ink: '#0f1822',
  decision: '#d61f69',
  decisionLight: '#ec4d8d',
  decisionDeep: '#a8154f',
  inkOnDark: '#e8eef4',
  decisionOnDark: '#ec4d8d',
};

// Uma grelha de 64 para o sinal plano; 32 e 16 têm geometria própria, alinhada ao píxel.
const FLAT = {
  // O anel tem peso ótico: mais fino onde a luz bate (cima, à esquerda), mais espesso do lado oposto.
  a: ({ ink, dec }) => `<path fill-rule="evenodd" fill="${ink}" d="M32 9a18 18 0 1 1 0 36a18 18 0 1 1 0-36zM31.3 11a15.3 15.3 0 1 0 0 30.6a15.3 15.3 0 1 0 0-30.6z"/>`
    + `<g data-decisao=""><rect x="8" y="45" width="48" height="7" rx="1.2" fill="${dec}"/></g>`,
  b: ({ ink, dec }) => `<path d="M21 8.5C32 19.5 32 44.5 21 55.5C10 44.5 10 19.5 21 8.5Z" fill="none" stroke="${ink}" stroke-width="2.9" stroke-linejoin="round"/>`
    + `<g data-decisao=""><circle cx="48" cy="32" r="6.5" fill="${dec}"/></g>`,
  c: ({ ink, dec }) => `<circle cx="32" cy="32" r="21.5" fill="none" stroke="${ink}" stroke-width="3"/>`
    + `<g data-decisao=""><path d="M44 12.38A23 23 0 0 1 44 51.62Z" fill="${dec}"/></g>`,
  d: ({ ink, dec }) => `<rect x="14.6" y="7.6" width="13.8" height="48.8" rx="3.4" fill="none" stroke="${ink}" stroke-width="2.8"/>`
    + `<g data-decisao=""><rect x="34.2" y="6.2" width="16.6" height="51.6" rx="4.8" fill="${dec}"/></g>`,
};

// Uma sugestão de vidro para os ícones de B e D. A e C não a levam: num anel, lê-se como a lente de uma câmara.
const GLINT = {
  b: '<path d="M19.6 15.5C14.9 24 14.9 40 19.6 48.5" fill="none" stroke="#fff" stroke-width="1.5" stroke-linecap="round"/>',
  d: '<path d="M18.4 13V51" stroke="#fff" stroke-width="1.5" stroke-linecap="round"/>',
};

const HINTED = {
  a: {
    16: ({ ink, dec }) => `<circle cx="8" cy="6.6" r="4.7" fill="none" stroke="${ink}" stroke-width="1.4"/><g data-decisao=""><rect x="1" y="12" width="14" height="3" fill="${dec}"/></g>`,
    32: ({ ink, dec }) => `<circle cx="16" cy="13.4" r="9.3" fill="none" stroke="${ink}" stroke-width="2.1"/><g data-decisao=""><rect x="3" y="24" width="26" height="4" fill="${dec}"/></g>`,
  },
  b: {
    16: ({ ink, dec }) => `<path d="M5.5 1.5C9 4.5 9 11.5 5.5 14.5C2 11.5 2 4.5 5.5 1.5Z" fill="none" stroke="${ink}" stroke-width="1.3" stroke-linejoin="round"/><g data-decisao=""><circle cx="12.2" cy="8" r="2.7" fill="${dec}"/></g>`,
    32: ({ ink, dec }) => `<path d="M11 3.5C17 9 17 23 11 28.5C5 23 5 9 11 3.5Z" fill="none" stroke="${ink}" stroke-width="2" stroke-linejoin="round"/><g data-decisao=""><circle cx="24.6" cy="16" r="4.2" fill="${dec}"/></g>`,
  },
  c: {
    16: ({ ink, dec }) => `<circle cx="8" cy="8" r="6.1" fill="none" stroke="${ink}" stroke-width="1.4"/><g data-decisao=""><path d="M11 1.9A6.8 6.8 0 0 1 11 14.1Z" fill="${dec}"/></g>`,
    32: ({ ink, dec }) => `<circle cx="16" cy="16" r="12.4" fill="none" stroke="${ink}" stroke-width="2.1"/><g data-decisao=""><path d="M22.5 4.22A13.45 13.45 0 0 1 22.5 27.78Z" fill="${dec}"/></g>`,
  },
  d: {
    16: ({ ink, dec }) => `<rect x="2.6" y="1.6" width="3.8" height="12.8" rx=".8" fill="none" stroke="${ink}" stroke-width="1.2"/><g data-decisao=""><rect x="9" y="1" width="5" height="14" rx="1" fill="${dec}"/></g>`,
    32: ({ ink, dec }) => `<rect x="5.9" y="2.9" width="7.2" height="26.2" rx="1.6" fill="none" stroke="${ink}" stroke-width="1.8"/><g data-decisao=""><rect x="18" y="2" width="9" height="28" rx="2" fill="${dec}"/></g>`,
  },
};

export const ids = ['a', 'b', 'c', 'd'];

const svg = (viewBox, inner, attrs = '') => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${viewBox}"${attrs ? ' ' + attrs : ''}>${inner}</svg>`;

const colors = ({ mono = false, dark = false } = {}) => {
  const ink = dark ? palette.inkOnDark : palette.ink;
  return { ink, dec: mono ? ink : (dark ? palette.decisionOnDark : palette.decision) };
};

/** Sinal plano (grelha 64). `glint` acrescenta o reflexo de vidro; `mono` pinta a decisão com a tinta. */
export function flatMark(id, { mono = false, dark = false, glint = false, attrs = '' } = {}) {
  const c = colors({ mono, dark });
  return svg('0 0 64 64', FLAT[id](c) + (glint && !mono && GLINT[id] ? `<g class="s-glint" opacity="${dark ? '.55' : '.9'}">${GLINT[id]}</g>` : ''), attrs);
}

/** Favicon com geometria própria para 16 e 32 px (nunca é o sinal de 64 reduzido). */
export function favicon(id, size, { mono = false, dark = false, attrs = '' } = {}) {
  return svg(`0 0 ${size} ${size}`, HINTED[id][size](colors({ mono, dark })), attrs);
}

/** App icon, grelha 180. A direção A estende a linha de ponta a ponta, como no hero da Claridade. */
export function appIcon(id, { theme = 'light', uid = `ai${id}`, attrs = '' } = {}) {
  const dark = theme === 'dark';
  const c = colors({ dark });
  const bg = dark ? ['#1a2632', '#0b131b'] : ['#fbfdfe', '#dde6ee'];
  const edge = dark ? 'rgba(255,255,255,.08)' : 'rgba(15,24,34,.1)';
  const inner = FLAT[id](c) + (GLINT[id] ? `<g class="s-glint" opacity="${dark ? '.5' : '.95'}">${GLINT[id]}</g>` : '');
  const bleed = id === 'a'
    ? `<g data-decisao=""><rect x="0" y="119.25" width="180" height="15.75" fill="${c.dec}" clip-path="url(#${uid}t)"/></g>` : '';
  return svg('0 0 180 180', `<defs><linearGradient id="${uid}g" x1="0" y1="0" x2=".4" y2="1"><stop offset="0" stop-color="${bg[0]}"/><stop offset="1" stop-color="${bg[1]}"/></linearGradient>`
    + `<clipPath id="${uid}t"><rect width="180" height="180" rx="40"/></clipPath></defs>`
    + `<rect width="180" height="180" rx="40" fill="url(#${uid}g)"/>${bleed}`
    + `<g transform="translate(18 18) scale(2.25)">${inner}</g>`
    + `<rect x=".5" y=".5" width="179" height="179" rx="39.5" fill="none" stroke="${edge}"/>`, attrs);
}

/* ------------------------------------------------------------------------------------------
   Objetos materiais. As peças têm classes estáveis; o estado vive em data-state no <svg> e o
   CSS do laboratório move as peças (repouso, foco, incerteza, decisão). O mesmo desenho serve
   o objeto grande, os estados, o hero e o movimento.
   ------------------------------------------------------------------------------------------ */

// Grão da névoa: uma imagem pequena, repetida — nunca um filtro vivo por cada objeto.
const GRAIN = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='96' height='96'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.95' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix values='0 0 0 0 .22 0 0 0 0 .27 0 0 0 0 .32 0 0 0 1 0'/%3E%3C/filter%3E%3Crect width='96' height='96' filter='url(%23n)' opacity='.58'/%3E%3C/svg%3E";

const commonDefs = u => `<filter id="${u}bl" x="-10%" y="-60%" width="120%" height="220%"><feGaussianBlur stdDeviation="1.8"/></filter>`
  + `<filter id="${u}sf" x="-40%" y="-300%" width="180%" height="700%"><feGaussianBlur stdDeviation="6"/></filter>`
  + `<pattern id="${u}gr" width="96" height="96" patternUnits="userSpaceOnUse"><image href="${GRAIN}" width="96" height="96"/></pattern>`
  + `<radialGradient id="${u}bd" cx=".32" cy=".26" r=".9"><stop class="gs" offset="0" stop-color="#ffffff" stop-opacity=".97"/><stop class="gs" offset=".55" stop-color="#f3f7fa" stop-opacity=".9"/><stop class="gs" offset="1" stop-color="#d3dfe9" stop-opacity=".94"/></radialGradient>`
  + `<linearGradient id="${u}rm" x1=".12" y1=".08" x2=".88" y2=".96"><stop offset="0" stop-color="#ffffff"/><stop offset=".42" stop-color="#b8c8d8"/><stop offset="1" stop-color="#33465a"/></linearGradient>`
  + `<radialGradient id="${u}cs"><stop offset="0" stop-color="#fff8ea" stop-opacity=".95"/><stop offset="1" stop-color="#ffe9c4" stop-opacity="0"/></radialGradient>`
  + `<linearGradient id="${u}fd" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".16" stop-color="#fff"/><stop offset=".84" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>`;

const decisionGradient = (u, name = 'dc') => `<linearGradient id="${u}${name}" x1="0" y1="0" x2=".55" y2="1"><stop offset="0" stop-color="#f0629c"/><stop offset=".45" stop-color="#d61f69"/><stop offset="1" stop-color="#a8154f"/></linearGradient>`;

// Linhas de texto (palavras com espaços), determinísticas: lêem-se como correspondência, não como um ícone de lista.
function words(x1, x2, y) {
  let seed = (y * 7919 + x1 * 104729) % 233280, x = x1, d = '';
  while (x < x2 - 8) {
    seed = (seed * 9301 + 49297) % 233280;
    const w = Math.min(10 + (seed / 233280) * 34, x2 - x);
    d += `M${x.toFixed(1)} ${y}h${w.toFixed(1)}`;
    x += w + 8;
  }
  return d;
}
const rows = (list, attrs) => `<g fill="none" stroke-linecap="round" ${attrs}><path d="${list.map(([x1, x2, y]) => words(x1, x2, y)).join('')}"/></g>`;

// O caso por trás do objeto: linhas difusas (o contexto ainda por ler), a desvanecer nas pontas.
function context(u, list, box) {
  return `<g class="ctx fx"><mask id="${u}mk"><rect x="${box[0]}" y="${box[1]}" width="${box[2]}" height="${box[3]}" fill="url(#${u}fd)"/></mask>`
    + `<g mask="url(#${u}mk)"><g filter="url(#${u}bl)" opacity=".62">${rows(list, 'stroke="#94a3b2" stroke-width="2.8"')}</g></g></g>`;
}

const arc = (cx, cy, r, from, to) => {
  const p = a => [cx + r * Math.cos(a * Math.PI / 180), cy - r * Math.sin(a * Math.PI / 180)].map(v => v.toFixed(2));
  const [x1, y1] = p(from), [x2, y2] = p(to);
  return `M${x1} ${y1}A${r} ${r} 0 0 1 ${x2} ${y2}`;
};

// A · a lente (vidro com espessura, luz de cima à esquerda) e a linha (matéria).
function lensA(u, cx, cy, R, list, scale = 1.34) {
  const r = R - 7;
  return `<ellipse class="hover-shadow fx" cx="${cx + 4}" cy="${cy + R + 1}" rx="${R * .6}" ry="3.4" fill="#0f1822" opacity="0" filter="url(#${u}sf)"/>`
    + `<g class="lens-move"><g class="lens">`
    + `<ellipse class="contact fx" cx="${cx + 3}" cy="${cy + R + 1.4}" rx="${R * .34}" ry="2.4" fill="#0f1822" opacity=".42"/>`
    + `<ellipse class="caustic fx" cx="${cx + R * .34}" cy="${cy + R + 2.2}" rx="${R * .56}" ry="${R > 90 ? 6 : 4.2}" fill="url(#${u}cs)"/>`
    + `<circle class="body" cx="${cx}" cy="${cy}" r="${R}" fill="url(#${u}bd)"/>`
    + `<clipPath id="${u}in"><circle cx="${cx}" cy="${cy}" r="${r}"/></clipPath>`
    + `<g clip-path="url(#${u}in)"><g class="inner">`
    + `<g transform="translate(${cx} ${cy}) scale(${scale}) translate(${-cx} ${-cy})">${rows(list, 'stroke="#3b4a58" stroke-width="2.5" opacity=".9"')}</g>`
    + `<g data-decisao="" class="fx"><radialGradient id="${u}tn"><stop offset="0" stop-color="#d61f69" stop-opacity=".26"/><stop offset="1" stop-color="#d61f69" stop-opacity="0"/></radialGradient>`
    + `<ellipse cx="${cx}" cy="${cy + R}" rx="${R * .92}" ry="${R * .38}" fill="url(#${u}tn)"/></g></g>`
    + `<g class="fog"><rect x="${cx - R}" y="${cy - R}" width="${2 * R}" height="${2 * R}" fill="#f4f7fa" fill-opacity=".72"/><rect x="${cx - R}" y="${cy - R}" width="${2 * R}" height="${2 * R}" fill="url(#${u}gr)"/></g></g>`
    + `<path class="thick fx" d="${arc(cx, cy, r - 1.6, -8, -104)}" fill="none" stroke="#0f1822" stroke-opacity=".2" stroke-width="${R > 90 ? 6 : 4}" stroke-linecap="round"/>`
    + `<circle class="rim" cx="${cx}" cy="${cy}" r="${R - 3.5}" fill="none" stroke="url(#${u}rm)" stroke-width="7"/>`
    + `<circle cx="${cx}" cy="${cy}" r="${r + .4}" fill="none" stroke="#1d3246" stroke-opacity=".32" stroke-width="1.2"/>`
    + `<circle cx="${cx}" cy="${cy}" r="${R - .4}" fill="none" stroke="#0f1822" stroke-opacity=".3" stroke-width=".8"/>`
    + `<path class="spec fx" d="${arc(cx, cy, r - 7, 152, 108)}" fill="none" stroke="#fff" stroke-width="${R > 90 ? 7 : 5}" stroke-linecap="round" opacity=".9"/>`
    + `<path class="verified fx" d="${arc(cx, cy, R - 3.5, 170, 116)}" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round"/>`
    + `</g></g>`;
}

function railA(u, x1, x2, y, h) {
  return `<g data-decisao="" class="line">${decisionGradient(u)}`
    + `<rect class="line-glow fx" x="${x1}" y="${y - 3}" width="${x2 - x1}" height="${h + 6}" rx="4" fill="#ec4d8d" filter="url(#${u}sf)"/>`
    + `<rect class="dec-fill" x="${x1}" y="${y}" width="${x2 - x1}" height="${h}" rx="2" fill="url(#${u}dc)"/>`
    + `<rect class="fx" x="${x1 + 1}" y="${y}" width="${x2 - x1 - 2}" height="1.3" fill="#fff" opacity=".45"/></g>`;
}

// B · a lente de perfil: dois prismas unidos pela base; o feixe disperso converge num ponto.
function vesica(cx, cy, h, w) {
  const t = cy - h / 2, b = cy + h / 2, k = w * 1.33;
  return `M${cx} ${t}C${cx + k} ${cy - h * .27} ${cx + k} ${cy + h * .27} ${cx} ${b}C${cx - k} ${cy + h * .27} ${cx - k} ${cy - h * .27} ${cx} ${t}Z`;
}

function prismB(u, { cx, cy, h, w, px, raysIn, inside, out, diverge, pr }) {
  const shape = vesica(cx, cy, h, w);
  return `<g class="ray-in">${raysIn.map(d => `<path d="${d}" fill="none" stroke="#7f8e9d" stroke-width="2.2" stroke-linecap="round" stroke-dasharray=".1 5.5"/>`).join('')}</g>`
    + `<g class="lens-move"><g class="lens"><linearGradient id="${u}vb" x1="0" x2="1"><stop class="gs" offset="0" stop-color="#ffffff" stop-opacity=".97"/><stop class="gs" offset=".5" stop-color="#f1f6fa" stop-opacity=".9"/><stop class="gs" offset="1" stop-color="#cbdae7" stop-opacity=".95"/></linearGradient>`
    + `<linearGradient id="${u}vr" x1="0" x2="1"><stop offset="0" stop-color="#ffffff"/><stop offset=".5" stop-color="#aebfd0"/><stop offset="1" stop-color="#30445a"/></linearGradient>`
    + `<path class="body" d="${shape}" fill="url(#${u}vb)"/>`
    + `<clipPath id="${u}vc"><path d="${shape}"/></clipPath>`
    + `<g clip-path="url(#${u}vc)"><g class="inner">${inside.map(d => `<path d="${d}" fill="none" stroke="#33434f" stroke-width="1.6" stroke-linecap="round" opacity=".55"/>`).join('')}</g>`
    + `<g class="fog"><rect x="${cx - w * 2}" y="${cy - h / 2}" width="${w * 4}" height="${h}" fill="#f4f7fa" fill-opacity=".6"/><rect x="${cx - w * 2}" y="${cy - h / 2}" width="${w * 4}" height="${h}" fill="url(#${u}gr)"/></g></g>`
    + `<path class="rim" d="${shape}" fill="none" stroke="url(#${u}vr)" stroke-width="${h > 250 ? 5 : 3.6}" stroke-linejoin="round"/>`
    + `<path class="spec fx" d="M${cx - w * .12} ${cy - h * .38}C${cx - w * .78} ${cy - h * .16} ${cx - w * .78} ${cy + h * .16} ${cx - w * .12} ${cy + h * .38}" fill="none" stroke="#fff" stroke-width="${h > 250 ? 3.4 : 2.4}" stroke-linecap="round" opacity=".9"/>`
    + `<path class="verified fx" d="${shape}" fill="none" stroke="#fff" stroke-width="1.4" stroke-dasharray="0 ${h * 1.5} ${h * .46} ${h * 3}"/>`
    + `</g></g>`
    + `<g class="ray-out">${out.map(d => `<path pathLength="1" d="${d}" fill="none" stroke="#1f2f3d" stroke-width="1.7" stroke-linecap="round" opacity=".62"/>`).join('')}</g>`
    + `<g class="ray-div">${diverge.map(d => `<path pathLength="1" d="${d}" fill="none" stroke="#7f8e9d" stroke-width="1.6" stroke-linecap="round" opacity=".7"/>`).join('')}</g>`
    + `<g data-decisao="" class="point">${`<radialGradient id="${u}pt" cx=".36" cy=".3" r=".75"><stop offset="0" stop-color="#f478ab"/><stop offset=".5" stop-color="#d61f69"/><stop offset="1" stop-color="#a1134c"/></radialGradient>`}`
    + `<circle class="point-glow fx" cx="${px}" cy="${cy}" r="${pr * 2}" fill="#ec4d8d" opacity="0" filter="url(#${u}sf)"/>`
    + `<circle class="focus-ring fx" cx="${px}" cy="${cy}" r="${pr + 7}" fill="none" stroke="#d61f69" stroke-width="1.2" opacity="0"/>`
    + `<circle class="point-hollow" cx="${px}" cy="${cy}" r="${pr - 1}" fill="none" stroke="#d61f69" stroke-width="3" opacity="0"/>`
    + `<g class="point-solid"><circle class="dec-fill" cx="${px}" cy="${cy}" r="${pr}" fill="url(#${u}pt)"/><circle class="fx" cx="${px - pr * .34}" cy="${cy - pr * .36}" r="${pr * .26}" fill="#fff" opacity=".55"/></g></g>`;
}

// C · um só disco: névoa à esquerda, nítido ao centro, e a última parte — sólida — é da equipa.
function discC(u, cx, cy, R, chordX, list) {
  const r = R - 7, dx = chordX - cx, dy = Math.sqrt(R * R - dx * dx);
  const seg = `M${chordX} ${(cy - dy).toFixed(2)}A${R} ${R} 0 0 1 ${chordX} ${(cy + dy).toFixed(2)}Z`;
  const x0 = cx - R, bw = (chordX - x0) / 4;
  const bands = [0, 1, 2, 3].map(i => `<g class="band b${i + 1}"><rect x="${(x0 + i * bw).toFixed(2)}" y="${cy - R}" width="${(bw + .6).toFixed(2)}" height="${2 * R}" fill="#f4f7fa" fill-opacity=".8"/><rect x="${(x0 + i * bw).toFixed(2)}" y="${cy - R}" width="${(bw + .6).toFixed(2)}" height="${2 * R}" fill="url(#${u}gr)"/></g>`).join('');
  return `<g class="disc">`
    + `<circle class="body" cx="${cx}" cy="${cy}" r="${R}" fill="url(#${u}bd)"/>`
    + `<clipPath id="${u}dc2"><circle cx="${cx}" cy="${cy}" r="${r}"/></clipPath>`
    + `<g clip-path="url(#${u}dc2)"><g class="inner"><g transform="translate(${cx} ${cy}) scale(1.16) translate(${-cx} ${-cy})">${rows(list, 'stroke="#3b4a58" stroke-width="2.5" opacity=".9"')}</g></g><g class="fog">${bands}</g></g>`
    + `<circle class="rim" cx="${cx}" cy="${cy}" r="${R - 3.5}" fill="none" stroke="url(#${u}rm)" stroke-width="7"/>`
    + `<circle cx="${cx}" cy="${cy}" r="${r + .4}" fill="none" stroke="#1d3246" stroke-opacity=".3" stroke-width="1.2"/>`
    + `<path class="spec fx" d="${arc(cx, cy, r - 9, 154, 112)}" fill="none" stroke="#fff" stroke-width="${R > 130 ? 8 : 6}" stroke-linecap="round" opacity=".9"/>`
    + `<path class="verified fx" d="${arc(cx, cy, R - 3.5, 172, 120)}" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round"/>`
    + `<g data-decisao="" class="segment">${decisionGradient(u, 'sg')}`
    + `<path class="segment-glow fx" d="${seg}" fill="#ec4d8d" opacity="0" filter="url(#${u}sf)"/>`
    + `<path class="segment-solid dec-fill" d="${seg}" fill="url(#${u}sg)"/>`
    + `<path class="fx" d="${arc(cx, cy, R - 5, 52, 24)}" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" opacity=".42"/>`
    + `<path class="edge-light fx" d="M${chordX + .9} ${(cy - dy + 3).toFixed(2)}V${(cy + dy - 3).toFixed(2)}" stroke="#fff" stroke-width="1.6" opacity=".35"/>`
    + `</g><circle cx="${cx}" cy="${cy}" r="${R - .4}" fill="none" stroke="#0f1822" stroke-opacity=".28" stroke-width=".8"/></g>`;
}

// D · passagem: a lâmina de vidro (o que o sistema preparou) chega junto da lâmina magenta.
function slabsD(u, { x, y, w, h, gap, list }) {
  const gx = x, mx = x + w + gap, rx = Math.round(w * .19);
  return `<ellipse class="glass-shadow fx" cx="${gx + w * .75}" cy="${y + h + 4}" rx="${w * .78}" ry="5" fill="#0f1822" opacity=".1" filter="url(#${u}sf)"/>`
    + `<ellipse class="fx" cx="${mx + w * .7}" cy="${y + h + 4}" rx="${w * .8}" ry="6" fill="#0f1822" opacity=".24" filter="url(#${u}sf)"/>`
    + `<g data-decisao="" class="slab-dec">${decisionGradient(u, 'sd')}`
    + `<rect class="dec-glow fx" x="${mx - 4}" y="${y - 4}" width="${w + 8}" height="${h + 8}" rx="${rx + 4}" fill="#ec4d8d" opacity="0" filter="url(#${u}sf)"/>`
    + `<rect class="dec-fill" x="${mx}" y="${y}" width="${w}" height="${h}" rx="${rx}" fill="url(#${u}sd)"/>`
    + `<rect class="fx" x="${mx + rx}" y="${y + 1}" width="${w - 2 * rx}" height="1.3" fill="#fff" opacity=".5"/>`
    + `<linearGradient id="${u}ca" x1="0" x2="1"><stop offset="0" stop-color="#fff4e4" stop-opacity=".55"/><stop offset="1" stop-color="#fff4e4" stop-opacity="0"/></linearGradient>`
    + `<rect class="caustic fx" x="${mx}" y="${y + h * .1}" width="${w * .42}" height="${h * .8}" rx="${rx}" fill="url(#${u}ca)"/></g>`
    + `<g class="lens-move"><g class="glass">`
    + `<linearGradient id="${u}gb" x1="0" y1="0" x2=".6" y2="1"><stop class="gs" offset="0" stop-color="#ffffff" stop-opacity=".97"/><stop class="gs" offset=".6" stop-color="#eef4f8" stop-opacity=".9"/><stop class="gs" offset="1" stop-color="#d0dde8" stop-opacity=".95"/></linearGradient>`
    + `<rect class="body" x="${gx}" y="${y}" width="${w}" height="${h}" rx="${rx}" fill="url(#${u}gb)"/>`
    + `<clipPath id="${u}gc"><rect x="${gx + 4}" y="${y + 4}" width="${w - 8}" height="${h - 8}" rx="${rx - 3}"/></clipPath>`
    + `<g clip-path="url(#${u}gc)"><g class="inner"><g transform="translate(3 4)">${rows(list, 'stroke="#3b4a58" stroke-width="2.5" opacity=".9"')}</g></g>`
    + `<g class="fog"><rect x="${gx}" y="${y}" width="${w}" height="${h}" fill="#f4f7fa" fill-opacity=".62"/><rect x="${gx}" y="${y}" width="${w}" height="${h}" fill="url(#${u}gr)"/></g></g>`
    + `<rect class="rim" x="${gx + 2.5}" y="${y + 2.5}" width="${w - 5}" height="${h - 5}" rx="${rx - 2}" fill="none" stroke="url(#${u}rm)" stroke-width="5"/>`
    + `<rect x="${gx + .4}" y="${y + .4}" width="${w - .8}" height="${h - .8}" rx="${rx}" fill="none" stroke="#0f1822" stroke-opacity=".3" stroke-width=".8"/>`
    + `<path class="spec fx" d="M${gx + 8} ${y + rx + 6}V${y + h - rx - 6}" stroke="#fff" stroke-width="3" stroke-linecap="round" opacity=".9"/>`
    + `<path class="verified fx" d="M${gx + rx} ${y + 2.6}H${gx + w - rx}" stroke="#fff" stroke-width="1.6" stroke-linecap="round"/>`
    + `</g></g>`;
}

const OBJECT = {
  a: u => {
    const list = [[70, 330, 76], [70, 318, 94], [70, 334, 112], [70, 300, 130], [70, 326, 148], [70, 284, 166], [70, 312, 184]];
    return `<defs>${commonDefs(u)}</defs>${context(u, list, [46, 62, 308, 132])}`
      + `<ellipse class="fx" cx="200" cy="232" rx="176" ry="6" fill="#0f1822" opacity=".13" filter="url(#${u}sf)"/>`
      + railA(u, 30, 370, 206, 14) + lensA(u, 200, 124, 82, list);
  },
  b: u => {
    const cy = 140;
    return `<defs>${commonDefs(u)}</defs>`
      + `<path class="fx" d="M24 ${cy}H376" stroke="#9aa9b8" stroke-width="1.2" stroke-dasharray="2 6" opacity=".7"/>`
      + prismB(u, {
        cx: 150, cy, h: 200, w: 30, px: 318, pr: 15,
        raysIn: ['M24 86L126 99', 'M24 146L121 140', 'M24 196L126 181'],
        inside: ['M126 99L176 104', 'M121 140L179 140', 'M126 181L176 176'],
        out: ['M176 104L318 140', 'M179 140L318 140', 'M176 176L318 140'],
        diverge: ['M176 104L350 90', 'M179 140L356 150', 'M176 176L346 206'],
      });
  },
  c: u => {
    const list = [[36, 364, 84], [36, 330, 102], [36, 352, 120], [36, 306, 138], [36, 344, 156], [36, 318, 174], [36, 350, 192]];
    return `<defs>${commonDefs(u)}</defs>${context(u, list, [16, 70, 368, 136])}`
      + `<ellipse class="fx" cx="206" cy="252" rx="96" ry="7" fill="#0f1822" opacity=".18" filter="url(#${u}sf)"/>`
      + discC(u, 200, 138, 106, 257, list);
  },
  d: u => {
    const list = [[36, 364, 70], [36, 326, 88], [36, 352, 106], [36, 300, 124], [36, 340, 142], [36, 318, 160], [36, 350, 178], [36, 296, 196]];
    return `<defs>${commonDefs(u)}</defs>${context(u, list, [16, 56, 368, 156])}`
      + slabsD(u, { x: 128, y: 42, w: 64, h: 194, gap: 18, list });
  },
};

/** Objeto grande (viewBox 400×280), no estado pedido. */
export function object(id, { uid = `o${id}`, state = 'normal', label = '', attrs = '' } = {}) {
  return svg('0 0 400 280', OBJECT[id](uid), `class="obj obj-${id}" data-state="${state}" role="img"${label ? ` aria-label="${label}"` : ''}${attrs ? ' ' + attrs : ''}`);
}

// Hero: o mesmo objeto em palco largo (1200×360); a linha da A é a linha da página, de ponta a ponta.
const HERO = {
  a: u => {
    const list = [[40, 1160, 118], [40, 1080, 146], [40, 1130, 174], [40, 1000, 202], [40, 1110, 230]];
    return `<defs>${commonDefs(u)}</defs>${context(u, list, [0, 96, 1200, 160])}`
      + railA(u, -10, 1210, 300, 18) + lensA(u, 600, 178, 122, list, 1.2);
  },
  b: u => {
    const cy = 190;
    return `<defs>${commonDefs(u)}</defs>`
      + `<path class="fx" d="M0 ${cy}H1200" stroke="#9aa9b8" stroke-width="1.4" stroke-dasharray="2 8" opacity=".6"/>`
      + prismB(u, {
        cx: 470, cy, h: 300, w: 44, px: 880, pr: 23,
        raysIn: ['M0 100L435 133', 'M0 202L426 190', 'M0 292L435 247'],
        inside: ['M435 133L508 141', 'M426 190L514 190', 'M435 247L508 239'],
        out: ['M508 141L880 190', 'M514 190L880 190', 'M508 239L880 190'],
        diverge: ['M508 141L930 118', 'M514 190L940 205', 'M508 239L925 280'],
      });
  },
  c: u => {
    const list = [[40, 1160, 120], [40, 1060, 150], [40, 1130, 180], [40, 1000, 210], [40, 1100, 240]];
    return `<defs>${commonDefs(u)}</defs>${context(u, list, [0, 100, 1200, 160])}`
      + `<ellipse class="fx" cx="610" cy="340" rx="140" ry="8" fill="#0f1822" opacity=".18" filter="url(#${u}sf)"/>`
      + discC(u, 600, 184, 150, 681, list);
  },
  d: u => {
    const list = [[40, 1160, 112], [40, 1060, 142], [40, 1130, 172], [40, 1000, 202], [40, 1100, 232]];
    return `<defs>${commonDefs(u)}</defs>${context(u, list, [0, 92, 1200, 160])}`
      + slabsD(u, { x: 506, y: 40, w: 84, h: 294, gap: 24, list });
  },
};

export function heroObject(id, { uid = `h${id}`, label = '' } = {}) {
  return svg('0 0 1200 360', HERO[id](uid), `class="obj obj-${id} obj-hero" data-state="normal" role="img" preserveAspectRatio="xMidYMax slice"${label ? ` aria-label="${label}"` : ''}`);
}

/* ------------------------------------------------------------------------------------------
   Formas testadas e eliminadas nas quatro rondas de sketches (e as tentativas de contenção
   desta ronda). Ficam no laboratório com o motivo: a exploração não começa do zero.
   ------------------------------------------------------------------------------------------ */
const I = palette.ink, M = palette.decision;
// Cada forma separa a parte do sistema (ink) da decisão (dec), como as quatro direções.
export const rejected = [
  { name: 'Lente + barra vertical', why: 'Lê-se «OI», «0|» ou o símbolo de ligar/desligar.', ink: `<circle cx="25" cy="32" r="15" fill="none" stroke="${I}" stroke-width="4"/>`, dec: `<rect x="47" y="20" width="6" height="24" rx="1.5" fill="${M}"/>` },
  { name: 'Lente a tocar a barra', why: 'Vira a letra «d».', ink: `<circle cx="27" cy="32" r="17" fill="none" stroke="${I}" stroke-width="4"/>`, dec: `<rect x="46" y="16" width="7" height="32" rx="1.5" fill="${M}"/>` },
  { name: 'Linha a atravessar a lente', why: 'Roundel do Metro de Londres; perto do «sentido proibido».', dec: `<rect x="4" y="30" width="56" height="5" rx="1.5" fill="${M}"/>`, ink: `<circle cx="32" cy="32" r="16" fill="none" stroke="${I}" stroke-width="4"/>`, decFirst: true },
  { name: 'Lente sobre base curta', why: 'Avatar de utilizador ou peão.', ink: `<circle cx="30" cy="26" r="16" fill="none" stroke="${I}" stroke-width="4"/>`, dec: `<rect x="18" y="45" width="24" height="5" rx="1.2" fill="${M}"/>` },
  { name: 'Lente e ponto (de frente)', why: 'Interruptor ou «o.» — genérico.', ink: `<circle cx="25" cy="32" r="15" fill="none" stroke="${I}" stroke-width="4"/>`, dec: `<circle cx="51" cy="32" r="5.5" fill="${M}"/>` },
  { name: 'Prisma triangular', why: 'Sinal de aviso, play ou Pink Floyd; e um prisma dispersa a luz — o contrário do produto.', ink: `<path d="M8 44L24 14L40 44Z" fill="none" stroke="${I}" stroke-width="3.6" stroke-linejoin="round"/><path d="M36 34L50 38" stroke="${I}" stroke-width="2.2" stroke-linecap="round"/>`, dec: `<circle cx="55" cy="39.5" r="4.6" fill="${M}"/>` },
  { name: 'Prisma na ponta', why: 'Sinal de cedência de passagem.', ink: `<path d="M12 10H52L32 44Z" fill="none" stroke="${I}" stroke-width="3.6" stroke-linejoin="round"/>`, dec: `<rect x="6" y="45" width="52" height="4.6" rx="1" fill="${M}"/>` },
  { name: 'Cristal facetado', why: 'Casa, caixa ou joia.', ink: `<path d="M16 46L14 24L30 10L48 18L50 46Z" fill="none" stroke="${I}" stroke-width="3.5" stroke-linejoin="round"/><path d="M30 10L32 46M14 24L32 30L48 18" fill="none" stroke="${I}" stroke-width="1.8"/>`, dec: `<rect x="8" y="50" width="48" height="4.5" rx="1.5" fill="${M}"/>` },
  { name: 'Estratos em cápsula', why: 'Tubo de ensaio ou comprimido.', ink: `<rect x="21" y="7" width="22" height="50" rx="11" fill="none" stroke="${I}" stroke-width="3.5"/><path d="M23 32H41" stroke="${I}" stroke-width="1.6"/>`, dec: `<path d="M22.8 42H41.2V46A9.2 9.2 0 0 1 22.8 46Z" fill="${M}"/>` },
  { name: 'Contenção · folha com janela', why: 'A 16 px é um ícone de documento.', contain: true, ink: `<rect x="13" y="5" width="38" height="54" rx="5" fill="none" stroke="${I}" stroke-width="3.8"/><path d="M20 15H40M20 21H36" stroke="${I}" stroke-width="2.4" stroke-linecap="round"/><rect x="13" y="28" width="38" height="17" fill="${I}" fill-opacity=".1"/>`, dec: `<rect x="19" y="34.5" width="26" height="4.5" rx="1" fill="${M}"/>` },
  { name: 'Contenção · janela com peitoril', why: 'Portátil.', contain: true, ink: `<rect x="12" y="10" width="40" height="30" rx="4" fill="none" stroke="${I}" stroke-width="3.5"/><path d="M18 20H38M18 27H32" stroke="${I}" stroke-width="2.2" stroke-linecap="round"/>`, dec: `<rect x="6" y="42" width="52" height="5.5" rx="1.2" fill="${M}"/>` },
  { name: 'Contenção · vigia num quadrado', why: 'Instagram.', contain: true, ink: `<rect x="8" y="8" width="48" height="48" rx="12" fill="none" stroke="${I}" stroke-width="3.6"/><circle cx="32" cy="32" r="13" fill="none" stroke="${I}" stroke-width="3.2"/>`, dec: `<rect x="21" y="36" width="22" height="5" fill="${M}"/>` },
  { name: 'Contenção · janela como ícone', why: 'Balão de chat ou app de notas.', contain: true, ink: `<rect x="6" y="6" width="52" height="52" rx="14" fill="${I}"/><rect x="13" y="13" width="38" height="31" rx="6" fill="#fbfaf6"/><path d="M19 23H40M19 30H34" stroke="${I}" stroke-width="2.6" stroke-linecap="round"/>`, dec: `<rect x="6" y="46" width="52" height="5" fill="${M}"/>` },
  { name: 'Contenção · a decisão dentro da lente', why: 'Taça com líquido; e contradiz a gramática: o sistema pára na decisão, não a contém.', contain: true, dec: `<path d="M19.2 34A13.5 13.5 0 0 0 44.8 34Z" fill="${M}"/>`, ink: `<circle cx="32" cy="30" r="15.5" fill="none" stroke="${I}" stroke-width="4"/>`, decFirst: true },
  { name: 'Selo em cúpula', why: 'Nascer do sol ou capacete.', dec: `<path d="M13 42A20 20 0 1 1 51 42Z" fill="${M}"/>`, ink: `<rect x="8" y="45" width="48" height="4" rx="1.5" fill="${I}"/>`, decFirst: true },
  { name: 'Selo de lacre', why: '«Sentido proibido» ou uma cara.', dec: `<path d="M32 9C44 8 55 17 54 30C56 42 45 55 32 54C19 56 8 44 10 31C8 18 20 8 32 9Z" fill="${M}"/><circle cx="32" cy="31" r="12" fill="none" stroke="#fff" stroke-width="3"/><path d="M26 35H38" stroke="#fff" stroke-width="3" stroke-linecap="round"/>`, ink: '' },
  { name: 'Selo postal', why: 'Bonito a 128 px, ilegível a 16 px — e um selo postal é envio, o que o produto não faz.', ink: `<path d="M12 10h40v44H12z" fill="none" stroke="${I}" stroke-width="2.4" stroke-dasharray="2.6 1.4"/><circle cx="32" cy="27" r="8" fill="none" stroke="${I}" stroke-width="2.6"/>`, dec: `<rect x="18" y="38" width="28" height="3.6" rx="1" fill="${M}"/>` },
  { name: 'Marcador (fita)', why: 'Ícone genérico de «guardar».', ink: `<rect x="15" y="6" width="34" height="40" rx="4" fill="none" stroke="${I}" stroke-width="3.5"/>`, dec: `<path d="M34 32H42V58L38 53L34 58Z" fill="${M}"/>` },
  { name: 'Marco sólido', why: 'Seta para cima, casa — ou batom.', ink: `<rect x="6" y="44" width="52" height="3.6" rx="1" fill="${I}"/>`, dec: `<path d="M26 44V20L32 14L38 20V44Z" fill="${M}"/>` },
  { name: 'C · a última parte com fenda', why: 'Tentativa de afastar o «◐»: vira as letras «D)» ou «C)». Ficou a versão contínua.', ink: `<path d="M40.5 10.5A23 23 0 1 0 40.5 53.5" fill="none" stroke="${I}" stroke-width="3"/><path d="M40.5 10.2V53.8" stroke="${I}" stroke-width="3"/>`, dec: `<path d="M44.5 12.7A23 23 0 0 1 44.5 51.3Z" fill="${M}"/>` },
  { name: 'D · lâmina encostada', why: 'Menos «pausa», mas a 16 px vira «/|» e lê-se como cartões encostados. Ficou o ‖, que já é o glifo do produto.', dec: `<rect x="38" y="6.2" width="16.6" height="51.6" rx="4.8" fill="${M}"/>`, ink: `<rect x="18" y="12" width="13.2" height="46" rx="3.2" fill="none" stroke="${I}" stroke-width="2.8" transform="rotate(14 31.2 58)"/>`, decFirst: true },
  { name: 'Dobra', why: 'Polaroid ou vaso.', ink: `<path d="M14 6H50V38H14Z" fill="none" stroke="${I}" stroke-width="3.5" stroke-linejoin="round"/>`, dec: `<path d="M14 38H50L46 54H18Z" fill="${M}"/>` },
];

export const rejectedSvg = (item, size) => {
  const dec = `<g data-decisao="">${item.dec}</g>`;
  return svg('0 0 64 64', item.decFirst ? dec + item.ink : item.ink + dec, `width="${size}" height="${size}" aria-hidden="true"`);
};
