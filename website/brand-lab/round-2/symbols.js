/* Brand lab · Ronda 2 (25/09/2026) — uma só família A×B: a lente de perfil (B) e a linha da decisão (A).
   Exploração; nada aprovado; fora do site.

   A espécie: uma lente de perfil com os bordos retificados (um elemento ótico, não uma folha), com peso ótico —
   a face de saída, virada para a decisão, é mais espessa. A decisão é sempre matéria magenta, sempre fora da
   lente e sempre dentro de [data-decisao]. A lente foca a luz sobre a face do elemento humano; nunca o contém.

   Três relações com a decisão:
   v1 · Pousada — a lente assenta no rail;
   v2 · Até ao marco — a lente pára no rail, a um espaço exato do marco (o degrau magenta);
   v3 · Diante do limiar — meia lente (plano-convexa) pára diante do limiar vertical; o foco termina na face dele. */

export const palette = { ink: '#0f1822', decision: '#d61f69', inkOnDark: '#e8eef4', decisionOnDark: '#ec4d8d' };
export const ids = ['v1', 'v2', 'v3'];

// ---- geometria da lente -------------------------------------------------------------------
const lerp = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
function split(p, t) {
  const [a, b, c, d] = p, ab = lerp(a, b, t), bc = lerp(b, c, t), cd = lerp(c, d, t);
  const abc = lerp(ab, bc, t), bcd = lerp(bc, cd, t), m = lerp(abc, bcd, t);
  return [[a, ab, abc, m], [m, bcd, cd, d]];
}
const yAt = (p, t) => { const u = 1 - t; return u * u * u * p[0][1] + 3 * u * u * t * p[1][1] + 3 * u * t * t * p[2][1] + t * t * t * p[3][1]; };
function tFor(p, y) {
  let lo = 0, hi = 1; const up = yAt(p, 1) > yAt(p, 0);
  for (let i = 0; i < 44; i++) { const m = (lo + hi) / 2; if ((yAt(p, m) < y) === up) lo = m; else hi = m; }
  return (lo + hi) / 2;
}
const n = v => Number(v.toFixed(2));

/** Perfil de lente: faces cúbicas, bordos cortados a direito em cutT/cutB (o bordo retificado). */
export function lensPath({ cx, t, b, wL, wR = wL, cutT = null, cutB = null }) {
  const h = b - t, cy = (t + b) / 2, kR = wR * 1.333, kL = wL * 1.333;
  let R = [[cx, t], [cx + kR, cy - h * .27], [cx + kR, cy + h * .27], [cx, b]];
  let L = [[cx, b], [cx - kL, cy + h * .27], [cx - kL, cy - h * .27], [cx, t]];
  if (cutB != null) { R = split(R, tFor(R, cutB))[0]; L = split(L, tFor(L, cutB))[1]; }
  if (cutT != null) { R = split(R, tFor(R, cutT))[1]; L = split(L, tFor(L, cutT))[0]; }
  const c = s => `C${n(s[1][0])} ${n(s[1][1])} ${n(s[2][0])} ${n(s[2][1])} ${n(s[3][0])} ${n(s[3][1])}`;
  return `M${n(R[0][0])} ${n(R[0][1])}${c(R)}L${n(L[0][0])} ${n(L[0][1])}${c(L)}Z`;
}

// A lente plana da marca: exterior menos interior, com o interior deslocado para a luz (cima, à esquerda).
function weighted({ cx, t, b, w, wR = w, dx = .7, tip = 1.5 }) {
  const outer = lensPath({ cx, t: t - tip, b: b + tip, wL: w, wR, cutT: t, cutB: b });
  const inner = lensPath({ cx: cx - dx, t: t - tip + 3.4, b: b + tip - 2.8, wL: w - 2.3, wR: Math.max(.01, wR - 2.8), cutT: t + 2.4, cutB: b - 2 });
  return { outer, inner };
}
const svg = (viewBox, inner, attrs = '') => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${viewBox}"${attrs ? ' ' + attrs : ''}>${inner}</svg>`;

// ---- o sinal (grelha 64) --------------------------------------------------------------------
export const MARK = {
  v1: { lens: { cx: 32, t: 7, b: 45, w: 8 }, human: 'M9 45H55V52H9Z' },
  v2: { lens: { cx: 23, t: 7, b: 45, w: 8 }, human: 'M6 45H44V37H52V52H6Z' },
  v3: { lens: { cx: 34, t: 10, b: 54, w: 12, wR: .01, dx: 2, tip: 2.5 }, human: 'M40.5 14H48.5V50H40.5Z' },
};

/** Sinal plano. mono: a decisão pintada com a tinta. silhouette: tudo cheio, só forma. */
export function flatMark(id, { mono = false, dark = false, silhouette = false, attrs = '' } = {}) {
  const ink = dark ? palette.inkOnDark : palette.ink;
  const dec = mono || silhouette ? ink : (dark ? palette.decisionOnDark : palette.decision);
  const { outer, inner } = weighted(MARK[id].lens);
  const lens = silhouette ? `<path fill="${ink}" d="${outer}"/>` : `<path fill-rule="evenodd" fill="${ink}" d="${outer}${inner}"/>`;
  return svg('0 0 64 64', `${lens}<g data-decisao=""><path fill="${dec}" d="${MARK[id].human}"/></g>`, attrs);
}

// Favicons: geometria própria, contorno uniforme (o peso ótico não sobrevive abaixo de 32 px).
const HINT = {
  v1: {
    16: { lens: { cx: 8, t: 1.5, b: 12.2, wL: 2.25, cutT: 1.9, cutB: 11.9 }, sw: 1.2, human: 'M1 12H15V15H1Z' },
    32: { lens: { cx: 16, t: 2.6, b: 23.4, wL: 4.3, cutT: 3.3, cutB: 23 }, sw: 1.7, human: 'M3 23H29V27H3Z' },
  },
  v2: {
    16: { lens: { cx: 5.6, t: 1.7, b: 12.2, wL: 2.2, cutT: 2.1, cutB: 11.9 }, sw: 1.2, human: 'M1 12H11V8.5H14V15H1Z' },
    32: { lens: { cx: 11.5, t: 3, b: 23.4, wL: 4.2, cutT: 3.7, cutB: 23 }, sw: 1.7, human: 'M2 23H21.5V18H25.5V27H2Z' },
  },
  v3: {
    16: { lens: { cx: 8.4, t: 1.6, b: 14.4, wL: 3.8, wR: .01, cutT: 2.6, cutB: 13.4 }, sw: 1.3, human: 'M10.5 3.5H13.5V12.5H10.5Z' },
    32: { lens: { cx: 16.8, t: 3.6, b: 28.4, wL: 7.2, wR: .01, cutT: 5.4, cutB: 26.6 }, sw: 1.9, human: 'M21 7H25V25H21Z' },
  },
};

export function favicon(id, size, { mono = false, dark = false, attrs = '' } = {}) {
  const ink = dark ? palette.inkOnDark : palette.ink;
  const dec = mono ? ink : (dark ? palette.decisionOnDark : palette.decision);
  const h = HINT[id][size];
  return svg(`0 0 ${size} ${size}`, `<path fill="none" stroke="${ink}" stroke-width="${h.sw}" stroke-linejoin="round" d="${lensPath(h.lens)}"/><g data-decisao=""><path fill="${dec}" d="${h.human}"/></g>`, attrs);
}

/** App icon (grelha 180). O rail de v1 e v2 corre até ao bordo do ícone, como a linha da página. */
export function appIcon(id, { theme = 'light', uid = `r2ai${id}`, attrs = '' } = {}) {
  const dark = theme === 'dark';
  const ink = dark ? palette.inkOnDark : palette.ink, dec = dark ? palette.decisionOnDark : palette.decision;
  const bg = dark ? ['#1a2632', '#0b131b'] : ['#fbfdfe', '#dde6ee'];
  const { outer, inner } = weighted(MARK[id].lens);
  const bleed = { v1: '<rect x="0" y="119.25" width="180" height="15.75"/>', v2: '<rect x="0" y="119.25" width="60" height="15.75"/>', v3: '' }[id];
  return svg('0 0 180 180', `<defs><linearGradient id="${uid}g" x1="0" y1="0" x2=".4" y2="1"><stop offset="0" stop-color="${bg[0]}"/><stop offset="1" stop-color="${bg[1]}"/></linearGradient>`
    + `<clipPath id="${uid}t"><rect width="180" height="180" rx="40"/></clipPath></defs>`
    + `<rect width="180" height="180" rx="40" fill="url(#${uid}g)"/>`
    + `<g data-decisao="" fill="${dec}" clip-path="url(#${uid}t)">${bleed}</g>`
    + `<g transform="translate(18 18) scale(2.25)"><path fill-rule="evenodd" fill="${ink}" d="${outer}${inner}"/><g data-decisao=""><path fill="${dec}" d="${MARK[id].human}"/></g></g>`
    + `<rect x=".5" y=".5" width="179" height="179" rx="39.5" fill="none" stroke="${dark ? 'rgba(255,255,255,.08)' : 'rgba(15,24,34,.1)'}"/>`, attrs);
}

// ---- o objeto físico ------------------------------------------------------------------------
const GRAIN = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='96' height='96'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.95' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix values='0 0 0 0 .22 0 0 0 0 .27 0 0 0 0 .32 0 0 0 1 0'/%3E%3C/filter%3E%3Crect width='96' height='96' filter='url(%23n)' opacity='.58'/%3E%3C/svg%3E";

const defs = u => `<filter id="${u}sf" x="-40%" y="-300%" width="180%" height="700%"><feGaussianBlur stdDeviation="6"/></filter>`
  + `<pattern id="${u}gr" width="96" height="96" patternUnits="userSpaceOnUse"><image href="${GRAIN}" width="96" height="96"/></pattern>`
  + `<linearGradient id="${u}bd" x1="0" x2="1"><stop class="gs" offset="0" stop-color="#ffffff" stop-opacity=".97"/><stop class="gs" offset=".5" stop-color="#f0f5f9" stop-opacity=".9"/><stop class="gs" offset="1" stop-color="#c9d8e5" stop-opacity=".95"/></linearGradient>`
  + `<linearGradient id="${u}rm" x1="0" x2="1" y1=".2" y2=".8"><stop offset="0" stop-color="#ffffff"/><stop offset=".45" stop-color="#aebfd0"/><stop offset="1" stop-color="#2c4056"/></linearGradient>`
  + `<radialGradient id="${u}fs"><stop offset="0" stop-color="#fffaf0"/><stop offset=".45" stop-color="#fff1d6" stop-opacity=".85"/><stop offset="1" stop-color="#ffe9c4" stop-opacity="0"/></radialGradient>`;

const decGrad = (u, name) => `<linearGradient id="${u}${name}" x1="0" y1="0" x2=".55" y2="1"><stop offset="0" stop-color="#f0629c"/><stop offset=".45" stop-color="#d61f69"/><stop offset="1" stop-color="#a8154f"/></linearGradient>`;

// A lente em vidro: corpo, raios por dentro, névoa, aro com luz, reflexo do lado da luz, bordos retificados.
function glassLens(u, L, { inside = [], sw = 4, before = '', after = '' } = {}) {
  const shape = lensPath(L);
  const x0 = L.cx - L.wL * 1.2, w = (L.wL + (L.wR ?? L.wL)) * 1.2, top = L.cutT ?? L.t, h = (L.cutB ?? L.b) - top;
  return `<g class="lens-move"><g class="lens">${before}`
    + `<path class="body" d="${shape}" fill="url(#${u}bd)"/>`
    + `<clipPath id="${u}lc"><path d="${shape}"/></clipPath>`
    + `<g clip-path="url(#${u}lc)"><g class="inner">${inside.map(d => `<path d="${d}" fill="none" stroke="#33434f" stroke-width="1.6" stroke-linecap="round" opacity=".5"/>`).join('')}</g>`
    + `<g class="fog"><rect x="${x0}" y="${top}" width="${w}" height="${h}" fill="#f4f7fa" fill-opacity=".72"/><rect x="${x0}" y="${top}" width="${w}" height="${h}" fill="url(#${u}gr)"/></g></g>`
    + `<path class="rim" d="${shape}" fill="none" stroke="url(#${u}rm)" stroke-width="${sw}" stroke-linejoin="round"/>`
    + `<path class="edge fx" d="M${L.cx - 7} ${top + 1.4}H${L.cx + 5}M${L.cx - 7} ${top + h - 1.4}H${L.cx + 5}" stroke="#fff" stroke-width="1.6" stroke-linecap="round" opacity=".8"/>`
    + `<path class="spec fx" d="M${L.cx - L.wL * .3} ${top + h * .1}C${L.cx - L.wL * .82} ${top + h * .32} ${L.cx - L.wL * .82} ${top + h * .68} ${L.cx - L.wL * .3} ${top + h * .9}" fill="none" stroke="#fff" stroke-width="${sw * .8}" stroke-linecap="round" opacity=".9"/>`
    + `<path class="verified fx" d="${shape}" fill="none" stroke="#fff" stroke-width="1.4" stroke-dasharray="0 ${h * 1.45} ${h * .5} ${h * 4}"/>`
    + `${after}</g></g>`;
}

// Os raios: entram difusos (pontilhados) e viajam com a lente; à chegada, convergem na face do elemento humano.
// Na incerteza divergem a partir da lente e não chegam lá.
const raysIn = list => `<g class="rays-in">${list.map(d => `<path d="${d}" fill="none" stroke="#7f8e9d" stroke-width="2.1" stroke-linecap="round" stroke-dasharray=".1 5.5"/>`).join('')}</g>`;
const raysDiv = list => `<g class="rays-div">${list.map(d => `<path pathLength="1" d="${d}" fill="none" stroke="#7f8e9d" stroke-width="1.5" stroke-linecap="round" opacity=".75"/>`).join('')}</g>`;
const raysOut = (u, list, f) => `<g class="rays-out">${list.map(d => `<path pathLength="1" d="${d}" fill="none" stroke="#1f2f3d" stroke-width="1.6" stroke-linecap="round" opacity=".6"/>`).join('')}</g>`
  + `<ellipse class="focus-spot fx" cx="${f[0]}" cy="${f[1]}" rx="${f[2]}" ry="${f[3]}" fill="url(#${u}fs)"/>`;

// O elemento humano: matéria magenta com brilho no topo; responde uma vez à confirmação.
function human(u, d, { glow }) {
  return `<g data-decisao="" class="human">${decGrad(u, 'hd')}`
    + `<path class="human-glow fx" d="${glow}" fill="#ec4d8d" opacity="0" filter="url(#${u}sf)"/>`
    + `<path class="dec-fill" d="${d}" fill="url(#${u}hd)"/>`
    + `</g>`;
}

const OBJECT = {
  v1: u => {
    const L = { cx: 196, t: 34, b: 218, wL: 36, cutT: 40, cutB: 214 };
    return `<defs>${defs(u)}</defs>`
      + `<ellipse class="fx" cx="200" cy="236" rx="176" ry="6" fill="#0f1822" opacity=".13" filter="url(#${u}sf)"/>`
      + human(u, 'M34 214H366V228H34Z', { glow: 'M30 210H370V232H30Z' })
      + `<rect class="fx" x="35" y="214" width="330" height="1.3" fill="#fff" opacity=".5"/>`
      + `<ellipse class="hover-shadow fx" cx="200" cy="216" rx="40" ry="3" fill="#0f1822" opacity="0" filter="url(#${u}sf)"/>`
      + raysOut(u, ['M226 104L302 214', 'M231 132L302 214', 'M225 162L302 214'], [302, 214.5, 30, 4.2])
      + glassLens(u, L, {
        inside: ['M160 96L226 104', 'M158 130L231 132', 'M160 166L225 162'],
        before: raysIn(['M-60 40L160 96', 'M-60 112L158 130', 'M-60 184L160 166']),
        after: raysDiv(['M226 104L330 112', 'M231 132L334 150', 'M225 162L318 186']),
      });
  },
  v2: u => {
    const L = { cx: 186, t: 36, b: 218, wL: 35, cutT: 42, cutB: 214 };
    return `<defs>${defs(u)}</defs>`
      + `<ellipse class="fx" cx="190" cy="236" rx="170" ry="6" fill="#0f1822" opacity=".13" filter="url(#${u}sf)"/>`
      + human(u, 'M22 214H294V164H330V228H22Z', { glow: 'M290 160H334V232H290Z' })
      + `<rect class="fx" x="23" y="214" width="270" height="1.3" fill="#fff" opacity=".5"/><rect class="fx" x="295" y="164" width="34" height="1.3" fill="#fff" opacity=".5"/>`
      + raysOut(u, ['M216 106L294 190', 'M221 132L294 190', 'M216 162L294 190'], [295, 190, 5, 22])
      + glassLens(u, L, {
        inside: ['M151 98L216 106', 'M149 130L221 132', 'M151 166L216 162'],
        before: raysIn(['M-80 58L151 98', 'M-80 124L149 130', 'M-80 190L151 166']),
        after: raysDiv(['M216 106L262 100', 'M221 132L266 146', 'M216 162L258 196']),
      });
  },
  v3: u => {
    const L = { cx: 244, t: 48, b: 232, wL: 48, wR: .01, cutT: 56, cutB: 224 };
    return `<defs>${defs(u)}</defs>`
      + `<ellipse class="fx" cx="240" cy="246" rx="120" ry="6" fill="#0f1822" opacity=".13" filter="url(#${u}sf)"/>`
      + human(u, 'M290 56H312V224H290Z', { glow: 'M286 52H316V228H286Z' })
      + `<rect class="fx" x="291" y="56" width="1.4" height="168" fill="#fff" opacity=".45"/>`
      + raysOut(u, ['M244 106L290 140', 'M244 140L290 140', 'M244 174L290 140'], [291, 140, 5, 22])
      + glassLens(u, L, {
        inside: ['M204 104L244 106', 'M198 140L244 140', 'M204 176L244 174'], sw: 4.4,
        before: raysIn(['M-80 98L204 104', 'M-80 140L198 140', 'M-80 182L204 176']),
        after: raysDiv(['M244 106L280 90', 'M244 140L282 150', 'M244 174L278 200']),
      });
  },
};

export function object(id, { uid = `o${id}`, state = 'normal', label = '', attrs = '' } = {}) {
  return svg('0 0 400 280', OBJECT[id](uid), `class="obj2 obj2-${id}" data-state="${state}" role="img"${label ? ` aria-label="${label}"` : ''}${attrs ? ' ' + attrs : ''}`);
}

// Hero: o mesmo objeto, maior, num palco largo; em v1 e v2 o rail chega ao bordo da página.
const HERO = {
  v1: '<rect x="-10" y="274.7" width="1220" height="18.9"/>',
  v2: '<rect x="-10" y="274.7" width="480" height="18.9"/>',
  v3: '',
};
export function heroObject(id, { uid = `h${id}`, label = '' } = {}) {
  const inner = OBJECT[id](uid);
  return svg('0 0 1200 360', `<g data-decisao="" class="hero-rail" fill="#d61f69">${HERO[id]}</g><g transform="translate(330 -14) scale(1.35)">${inner}</g>`,
    `class="obj2 obj2-${id} obj2-hero" data-state="normal" role="img" preserveAspectRatio="xMidYMax slice"${label ? ` aria-label="${label}"` : ''}`);
}

// ---- formas testadas nesta ronda e eliminadas ------------------------------------------------
const I = palette.ink, M = palette.decision;
const stroke = d => `<path fill="none" stroke="${I}" stroke-width="3" stroke-linejoin="round" d="${d}"/>`;
const heavy = ({ outer, inner }) => `<path fill-rule="evenodd" fill="${I}" d="${outer}${inner}"/>`;
export const tested = [
  { name: 'Vesica no rail', why: 'Chama sobre o castiçal; folha.', ink: stroke(lensPath({ cx: 32, t: 5, b: 45, wL: 9 })), dec: `<rect x="10" y="45" width="44" height="6.5" rx="1" fill="${M}"/>` },
  { name: 'Assimétrica com base plana', why: 'Vela de barco sobre o casco.', ink: stroke(lensPath({ cx: 31, t: 3, b: 51, wL: 12, wR: 5.5, cutB: 44 })), dec: `<rect x="10" y="44" width="44" height="6.5" rx="1" fill="${M}"/>` },
  { name: 'Plano-convexa pousada no rail', why: 'Também vela de barco.', ink: `<g transform="rotate(10 30 44)">${stroke(lensPath({ cx: 32, t: 4, b: 52, wL: 13, wR: .01, cutB: 44 }))}</g>`, dec: `<rect x="9" y="44" width="46" height="7" rx="1" fill="${M}"/>` },
  { name: 'Lente larga de bordo cego', why: 'Lê-se o algarismo «0» sublinhado.', ink: heavy(weighted({ cx: 32, t: 8, b: 45, w: 10.5, tip: 3 })), dec: `<rect x="9" y="45" width="46" height="7" rx="1" fill="${M}"/>` },
  { name: 'Foco em cunha até ao limiar', why: '«▶|» — o botão de saltar faixa.', ink: stroke(lensPath({ cx: 16, t: 10, b: 54, wL: 8 })) + `<path d="M24 20L43 32L24 44" fill="none" stroke="${I}" stroke-width="1.6" stroke-linejoin="round"/>`, dec: `<rect x="45" y="18" width="6.5" height="28" rx="1.5" fill="${M}"/>` },
  { name: 'Lente e raio até ao rail', why: 'Uma lupa banal.', ink: stroke(lensPath({ cx: 28, t: 4, b: 40, wL: 9 })) + `<path d="M34 30L42 44" stroke="${I}" stroke-width="1.6"/>`, dec: `<rect x="10" y="45" width="44" height="6.5" rx="1" fill="${M}"/>` },
  { name: 'Pára antes do rail', why: 'Lê-se «0_», texto.', ink: stroke(lensPath({ cx: 20, t: 8, b: 50, wL: 9 })), dec: `<rect x="34" y="44" width="24" height="6.5" rx="1" fill="${M}"/>` },
  { name: 'Bordo espesso (elemento de objetiva)', why: 'Vaso, barril ou copo.', ink: heavy(weighted({ cx: 32, t: 5, b: 46, w: 11, tip: 8 })), dec: `<rect x="15" y="46" width="34" height="8" rx="1.2" fill="${M}"/>` },
  { name: 'No canto (chão e parede altos)', why: 'Lê-se «0⌋», quase «OJ»; a parede alta fecha a lente.', ink: heavy(weighted({ cx: 25, t: 8, b: 45, w: 8 })), dec: `<path d="M8 45H47V12H55V52H8Z" fill="${M}"/>` },
  { name: 'Marco sem chão', why: 'Lê-se «0ı».', ink: heavy(weighted({ cx: 24, t: 8, b: 52, w: 8 })), dec: `<rect x="43" y="30" width="8" height="22" rx="1.2" fill="${M}"/>` },
  { name: 'Lente com eixo central', why: 'Tulipa ou semente.', ink: stroke(lensPath({ cx: 32, t: 3, b: 51, wL: 10, cutB: 44 })) + `<path d="M32 8V40" stroke="${I}" stroke-width="1.6"/>`, dec: `<rect x="10" y="44" width="44" height="6.5" rx="1" fill="${M}"/>` },
  { name: 'Inclinada para a decisão', why: 'Viva, mas folha ou prancha; fica para o movimento, não para o sinal.', ink: `<g transform="rotate(8 23 45)">${heavy(weighted({ cx: 23, t: 7, b: 45, w: 8 }))}</g>`, dec: `<path d="M6 45H44V37H52V52H6Z" fill="${M}"/>` },
];
export const testedSvg = (item, size) => svg('0 0 64 64', `${item.ink}<g data-decisao="">${item.dec}</g>`, `width="${size}" height="${size}" aria-hidden="true"`);
