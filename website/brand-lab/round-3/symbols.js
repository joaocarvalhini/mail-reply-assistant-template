/* Brand lab · Ronda 3 (25/09/2026) — «Até ao marco», só forma. Exploração; nada aprovado; fora do site.

   Base: ronda 2 · variante 2. A física não muda: a lente percorre um rail e pára a um intervalo exato de um marco
   levantado; só a luz atravessa o intervalo. Duas correções fixas nesta ronda:
   - o rail é do sistema (tinta). O magenta fica só no marco, e a lente nunca toca em magenta;
   - o intervalo é uma proporção da marca (em módulos de 4/64), não um espaço qualquer.

   Três refinamentos da mesma identidade. Diferem na silhueta da lente, na relação lente ↔ rail, na proporção do
   marco e no intervalo:
   plantado   — lente simétrica de vidro cortado; o rail acaba debaixo da lente; marco esguio plantado abaixo do
                chão; intervalo em cunha de 1,5 módulos.
   imagem     — lente best-form (frente mais curva); o chão cortado pelo arco da face traseira; o marco tem a face
                côncava, concêntrica com a face traseira — a superfície onde a imagem da lente se forma. Folga
                constante de 1 módulo.
   territorio — lente estreita e alta; rail fino desde o bordo; a decisão é uma massa magenta que continua até ao
                bordo. Intervalo largo, 2 módulos.

   Faces das lentes: arcos de círculo verdadeiros (ótica honesta) e bordo (land) plano. */

export const palette = { ink: '#0f1822', decision: '#d61f69', inkOnDark: '#e8eef4', decisionOnDark: '#ec4d8d' };
export const ids = ['plantado', 'imagem', 'territorio'];
export const MODULE = 4; // 4/64: a espessura do rail e a unidade do intervalo

const n = v => Number(v.toFixed(2));
const radius = (s, h) => (s * s + (h / 2) ** 2) / (2 * Math.abs(s));

// ---- geometria --------------------------------------------------------------------------------
/** Lente de perfil: face da frente (bojo para a esquerda), bordo plano em cima e em baixo, face de trás (bojo
    para a direita). x = linha do bordo da frente; e = largura do bordo; sf/sr = flecha de cada face. */
export function lensGeometry({ x, cy, h, sf, sr, e }) {
  const top = cy - h / 2, bot = cy + h / 2;
  const RF = radius(sf, h), RR = radius(sr, h);
  return { x, cy, h, sf, sr, e, top, bot, RF, RR, xcF: x - sf + RF, xcR: x + e + sr - RR, front: x - sf, rear: x + e + sr, corner: x + e };
}
export function lensPath(L) {
  const rear = L.sr ? `A${n(L.RR)} ${n(L.RR)} 0 0 1 ${n(L.x + L.e)} ${n(L.bot)}` : `V${n(L.bot)}`; // face plana: plano-convexa
  const front = L.sf ? `A${n(L.RF)} ${n(L.RF)} 0 0 1 ${n(L.x)} ${n(L.top)}` : `V${n(L.top)}`;
  return `M${n(L.x)} ${n(L.top)}H${n(L.x + L.e)}${rear}H${n(L.x)}${front}Z`;
}
/** O interior da lente para o contorno com peso ótico: arcos concêntricos às faces, mais grossos atrás. */
export function lensInner(L, { tF, tR, tT }) {
  const rF = L.RF - tF, rR = L.RR - tR;
  const xF = d => L.xcF - Math.sqrt(Math.max(0, rF * rF - d * d)), xR = d => L.xcR + Math.sqrt(Math.max(0, rR * rR - d * d));
  // Até onde vai o interior: o bordo interior (h/2 − tT), ou antes, se as duas faces interiores se cruzarem.
  let d = L.h / 2 - tT;
  if (xF(d) > xR(d)) { let lo = 0, hi = d; for (let i = 0; i < 40; i++) { const m = (lo + hi) / 2; if (xF(m) > xR(m)) hi = m; else lo = m; } d = lo; }
  const yT = L.cy - d, yB = L.cy + d;
  return `M${n(xF(d))} ${n(yT)}H${n(xR(d))}A${n(rR)} ${n(rR)} 0 0 1 ${n(xR(d))} ${n(yB)}H${n(xF(d))}A${n(rF)} ${n(rF)} 0 0 1 ${n(xF(d))} ${n(yT)}Z`;
}
const rect = (x, y, w, h) => `M${n(x)} ${n(y)}H${n(x + w)}V${n(y + h)}H${n(x)}Z`;

/** Uma composição (em qualquer grelha): lente, rail e marco, e as medidas que os testes verificam. */
export function compose(spec) {
  const { g, t, x0, vx, gap, lens: p, marker: m, rail = 'end' } = spec;
  const L = lensGeometry({ ...p, cy: g - p.h / 2, x: vx - p.sr - p.e });
  const top = g - m.up, bot = g + m.down;
  let marker, faceAt;
  if (m.type === 'image') {
    const Rm = L.RR + gap, fx = y => L.xcR + Math.sqrt(Rm * Rm - (y - L.cy) ** 2);
    const xr = L.rear + gap + m.w;
    marker = `M${n(fx(top))} ${n(top)}H${n(xr)}V${n(bot)}H${n(fx(bot))}A${n(Rm)} ${n(Rm)} 0 0 0 ${n(fx(top))} ${n(top)}Z`;
    faceAt = y => fx(y);
  } else {
    const face = L.rear + gap, right = m.type === 'mass' ? m.toX : face + m.w;
    marker = rect(face, top, right - face, bot - top);
    faceAt = () => face;
  }
  const railPath = rail === 'cut'
    ? `M${n(x0)} ${n(g)}H${n(L.corner)}A${n(L.RR)} ${n(L.RR)} 0 0 1 ${n(L.xcR + Math.sqrt(L.RR ** 2 - (g + t - L.cy) ** 2))} ${n(g + t)}H${n(x0)}Z`
    : rect(x0, g, (spec.railTo === 'rear' ? L.rear : L.corner) - x0, t);
  return { L, lens: lensPath(L), rail: railPath, marker, faceAt, top, bot, spec };
}

// ---- o sinal (grelha 64) --------------------------------------------------------------------------
export const SPEC = {
  plantado: { g: 48, t: 4, x0: 6, vx: 40, gap: 6, railTo: 'rear', lens: { sf: 7.5, sr: 7.5, e: 3, h: 38 }, marker: { type: 'post', w: 8, up: 24, down: 8 } },
  imagem: { g: 48, t: 4, x0: 6, vx: 38, gap: 4, rail: 'cut', lens: { sf: 9, sr: 4, e: 2.5, h: 38 }, marker: { type: 'image', w: 12, up: 23, down: 4 } },
  territorio: { g: 48, t: 3, x0: 0, vx: 33, gap: 8, railTo: 'rear', frame: true, lens: { sf: 6.5, sr: 6.5, e: 2.5, h: 40 }, marker: { type: 'mass', toX: 64, up: 25, down: 3 } },
};
const WEIGHT = { tF: 2.5, tR: 3.3, tT: 2.3 }; // peso ótico: a face de trás, virada para a decisão, é mais grossa
export const mark = id => compose(SPEC[id]);

const svg = (viewBox, inner, attrs = '') => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${viewBox}"${attrs ? ' ' + attrs : ''}>${inner}</svg>`;
const colours = ({ mono, dark, silhouette }) => {
  const ink = dark ? palette.inkOnDark : palette.ink;
  return { ink, dec: mono || silhouette ? ink : (dark ? palette.decisionOnDark : palette.decision) };
};

/** Sinal plano. mono: a decisão pintada com a tinta. silhouette: tudo cheio. outline: tudo em contorno.
    O território é um sinal enquadrado: o rail entra pelo bordo e a massa sai pelo outro; o quadro mostra o corte. */
export function flatMark(id, { mono = false, dark = false, silhouette = false, outline = false, attrs = '', uid = `fm${id}` } = {}) {
  const c = mark(id), { ink, dec } = colours({ mono: mono || outline, dark, silhouette });
  let inner;
  if (outline) {
    const s = `fill="none" stroke="${ink}" stroke-width="1.6" stroke-linejoin="round"`;
    inner = `<path ${s} d="${c.rail}"/><path ${s} d="${c.lens}"/><g data-decisao=""><path ${s} d="${c.marker}"/></g>`;
  } else {
    const lens = silhouette ? `<path fill="${ink}" d="${c.lens}"/>` : `<path fill-rule="evenodd" fill="${ink}" d="${c.lens}${lensInner(c.L, WEIGHT)}"/>`;
    inner = `<path fill="${ink}" d="${c.rail}"/>${lens}<g data-decisao=""><path fill="${dec}" d="${c.marker}"/></g>`;
  }
  if (!SPEC[id].frame) return svg('0 0 64 64', inner, attrs);
  return svg('0 0 64 64', `<defs><clipPath id="${uid}q"><rect x="1" y="1" width="62" height="62" rx="12"/></clipPath></defs>`
    + `<g clip-path="url(#${uid}q)">${inner}</g><rect x="1.5" y="1.5" width="61" height="61" rx="11.5" fill="none" stroke="${ink}" stroke-width="1" opacity=".4"/>`, attrs);
}

// ---- favicons: a mesma construção com números próprios em 16 e 32 --------------------------------
export const HINT = {
  // 16 e 32 px: rail, topo e face do marco em pixels inteiros; o intervalo em pixels inteiros onde a face é plana.
  plantado: {
    16: { g: 12, t: 2, x0: 0, vx: 9, gap: 2, railTo: 'rear', lens: { sf: 2.1, sr: 2.1, e: 1, h: 11 }, marker: { type: 'post', w: 3, up: 6, down: 3 }, style: 'solid' },
    32: { g: 24, t: 2, x0: 1, vx: 19, gap: 3, railTo: 'rear', lens: { sf: 3.9, sr: 3.9, e: 1.6, h: 20 }, marker: { type: 'post', w: 4, up: 12, down: 5 }, style: 'ring', ring: { tF: 1.5, tR: 1.8, tT: 1.4 } },
  },
  imagem: {
    16: { g: 12, t: 2, x0: 0, vx: 9, gap: 1.5, rail: 'cut', lens: { sf: 2.5, sr: 1.2, e: 1, h: 11 }, marker: { type: 'image', w: 4, up: 6, down: 2 }, style: 'solid' },
    32: { g: 24, t: 2, x0: 1, vx: 18.6, gap: 2.4, rail: 'cut', lens: { sf: 4.8, sr: 2.2, e: 1.4, h: 20 }, marker: { type: 'image', w: 6.4, up: 12, down: 2 }, style: 'ring', ring: { tF: 1.5, tR: 1.8, tT: 1.4 } },
  },
  territorio: {
    16: { g: 12, t: 2, x0: 0, vx: 8, gap: 2, railTo: 'rear', lens: { sf: 1.9, sr: 1.9, e: 1, h: 11 }, marker: { type: 'mass', toX: 16, up: 6, down: 2 }, style: 'solid' },
    32: { g: 24, t: 2, x0: 0, vx: 16, gap: 4, railTo: 'rear', lens: { sf: 3.5, sr: 3.5, e: 1.4, h: 21 }, marker: { type: 'mass', toX: 32, up: 12, down: 2 }, style: 'ring', ring: { tF: 1.5, tR: 1.8, tT: 1.4 } },
  },
};
export function favicon(id, size, { mono = false, dark = false, attrs = '' } = {}) {
  const h = HINT[id][size], c = compose(h), { ink, dec } = colours({ mono, dark });
  const lens = h.style === 'solid' ? `<path fill="${ink}" d="${c.lens}"/>` : `<path fill-rule="evenodd" fill="${ink}" d="${c.lens}${lensInner(c.L, h.ring)}"/>`;
  return svg(`0 0 ${size} ${size}`, `<path fill="${ink}" d="${c.rail}"/>${lens}<g data-decisao=""><path fill="${dec}" d="${c.marker}"/></g>`, attrs);
}

/** App icon (grelha 180). O rail entra pelo bordo esquerdo; no território, a massa magenta sai pelo direito. */
export function appIcon(id, { theme = 'light', uid = `r3ai${id}`, attrs = '' } = {}) {
  const dark = theme === 'dark', c = mark(id);
  const ink = dark ? palette.inkOnDark : palette.ink, dec = dark ? palette.decisionOnDark : palette.decision;
  const bg = dark ? ['#1a2632', '#0b131b'] : ['#fbfdfe', '#dde6ee'];
  const k = 2.25, o = 18, s = SPEC[id];
  const y = v => o + v * k;
  const railBleed = `<rect x="0" y="${n(y(s.g))}" width="${n(o + s.x0 * k + 1)}" height="${n(s.t * k)}" fill="${ink}"/>`;
  const massBleed = s.marker.type === 'mass' ? `<g data-decisao=""><rect x="${n(o + s.marker.toX * k - 1)}" y="${n(y(s.g - s.marker.up))}" width="${n(180 - o - s.marker.toX * k + 1)}" height="${n((s.marker.up + s.marker.down) * k)}" fill="${dec}"/></g>` : '';
  return svg('0 0 180 180', `<defs><linearGradient id="${uid}g" x1="0" y1="0" x2=".4" y2="1"><stop offset="0" stop-color="${bg[0]}"/><stop offset="1" stop-color="${bg[1]}"/></linearGradient>`
    + `<clipPath id="${uid}t"><rect width="180" height="180" rx="40"/></clipPath></defs>`
    + `<rect width="180" height="180" rx="40" fill="url(#${uid}g)"/>`
    + `<g clip-path="url(#${uid}t)">${railBleed}${massBleed}</g>`
    + `<g transform="translate(${o} ${o}) scale(${k})"><path fill="${ink}" d="${c.rail}"/><path fill-rule="evenodd" fill="${ink}" d="${c.lens}${lensInner(c.L, WEIGHT)}"/><g data-decisao=""><path fill="${dec}" d="${c.marker}"/></g></g>`
    + `<rect x=".5" y=".5" width="179" height="179" rx="39.5" fill="none" stroke="${dark ? 'rgba(255,255,255,.08)' : 'rgba(15,24,34,.1)'}"/>`, attrs);
}

// ---- o objeto físico (400 × 280) ------------------------------------------------------------------
// A mesma construção, à escala do objeto. O rail vem de fora do quadro, pela esquerda; no território, a massa
// magenta sai pela direita. As poses do movimento são dados: a lente só se desloca para trás da paragem.
export const OBJ = {
  plantado: { k: 5, ox: 10, oy: -22 },
  imagem: { k: 5, ox: 10, oy: -22 },
  territorio: { k: 5, ox: 40, oy: -22 },
};
/** Deslocamento da lente em cada estado, em unidades do objeto. 0 é a paragem; nunca há valores positivos. */
export const POSES = {
  plantado: { normal: 0, entrada: -150, ajusta: -150, aproxima: -58, foco: 0, incerteza: -38, confirmacao: 0, confirmado: 0 },
  imagem: { normal: 0, entrada: -150, ajusta: -150, aproxima: -58, foco: 0, incerteza: -34, confirmacao: 0, confirmado: 0 },
  territorio: { normal: 0, entrada: -150, ajusta: -150, aproxima: -58, foco: 0, incerteza: -46, confirmacao: 0, confirmado: 0 },
};
export const STATES = Object.keys(POSES.plantado);

export function scaleSpec(spec, { k, ox, oy }, { x0 = -30, toX = 440 } = {}) {
  const m = spec.marker;
  return {
    ...spec, g: oy + spec.g * k, t: spec.t * k, x0, vx: ox + spec.vx * k, gap: spec.gap * k,
    lens: { sf: spec.lens.sf * k, sr: spec.lens.sr * k, e: spec.lens.e * k, h: spec.lens.h * k },
    marker: { ...m, w: (m.w || 0) * k, up: m.up * k, down: m.down * k, toX: m.type === 'mass' ? toX : undefined },
  };
}
export const objectGeometry = (id, over = {}) => compose(scaleSpec(SPEC[id], OBJ[id], over));

const GRAIN = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='96' height='96'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.95' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix values='0 0 0 0 .22 0 0 0 0 .27 0 0 0 0 .32 0 0 0 1 0'/%3E%3C/filter%3E%3Crect width='96' height='96' filter='url(%23n)' opacity='.58'/%3E%3C/svg%3E";
const defs = u => `<filter id="${u}sf" x="-40%" y="-300%" width="180%" height="700%"><feGaussianBlur stdDeviation="6"/></filter>`
  + `<filter id="${u}gl" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="7"/></filter>`
  + `<pattern id="${u}gr" width="96" height="96" patternUnits="userSpaceOnUse"><image href="${GRAIN}" width="96" height="96"/></pattern>`
  + `<linearGradient id="${u}bd" x1="0" x2="1"><stop class="gs" offset="0" stop-color="#ffffff" stop-opacity=".97"/><stop class="gs" offset=".55" stop-color="#eef4f8" stop-opacity=".9"/><stop class="gs" offset="1" stop-color="#c6d6e4" stop-opacity=".95"/></linearGradient>`
  + `<linearGradient id="${u}rm" x1="0" x2="1" y1=".2" y2=".8"><stop offset="0" stop-color="#ffffff"/><stop offset=".42" stop-color="#aebfd0"/><stop offset="1" stop-color="#2c4056"/></linearGradient>`
  + `<linearGradient id="${u}rl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3a4d61"/><stop offset=".5" stop-color="#1c2a38"/><stop offset="1" stop-color="#0f1822"/></linearGradient>`
  + `<radialGradient id="${u}fs"><stop offset="0" stop-color="#fffaf0"/><stop offset=".45" stop-color="#fff1d6" stop-opacity=".85"/><stop offset="1" stop-color="#ffe9c4" stop-opacity="0"/></radialGradient>`
  + `<linearGradient id="${u}pl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5a0f30" stop-opacity="0"/><stop offset="1" stop-color="#5a0f30" stop-opacity=".45"/></linearGradient>`;
const decGrad = u => `<linearGradient id="${u}hd" x1="0" y1="0" x2=".55" y2="1"><stop offset="0" stop-color="#f0629c"/><stop offset=".45" stop-color="#d61f69"/><stop offset="1" stop-color="#a8154f"/></linearGradient>`;

const pt = (x, y) => `${n(x)} ${n(y)}`;
const onFront = (L, d) => L.xcF - Math.sqrt(L.RF ** 2 - d * d);
const onRear = (L, d) => L.xcR + Math.sqrt(L.RR ** 2 - d * d);

// Raios: entram difusos com a lente, atravessam-na e, parada a lente, chegam à face do marco. Na incerteza divergem.
function rays(u, c) {
  const L = c.L, H = L.h / 2, ds = [-.52 * H, 0, .52 * H];
  const face = c.faceAt(L.cy);
  const inn = ds.map(d => [onFront(L, d), L.cy + d]);
  const out = ds.map(d => [onRear(L, d * .9), L.cy + d * .9]);
  const raysIn = `<g class="rays-in">${inn.map(([x, y], i) => `<path d="M${pt(x - 330, y + (i - 1) * 26)}L${pt(x, y)}" fill="none" stroke="#7f8e9d" stroke-width="2.1" stroke-linecap="round" stroke-dasharray=".1 5.5"/>`).join('')}</g>`;
  const inside = inn.map(([x, y], i) => `M${pt(x - 2, y)}L${pt(out[i][0], out[i][1])}`);
  const divEnd = face - L.rear - 14; // os raios divergentes nunca chegam ao marco, mesmo com a lente parada mais cedo
  const raysDiv = `<g class="rays-div">${out.map(([x, y], i) => `<path pathLength="1" d="M${pt(x, y)}L${pt(x + divEnd, y + (i - 1) * 34 + (i === 1 ? 10 : 0))}" fill="none" stroke="#7f8e9d" stroke-width="1.5" stroke-linecap="round" opacity=".75"/>`).join('')}</g>`;
  let raysOut, spot;
  if (c.spec.marker.type === 'image') {
    // Superfície de imagem: cada ponto da face traseira chega ao ponto correspondente da face côncava.
    // Só onde há face: do topo do marco até à altura da base da lente.
    const Rm = L.RR + c.spec.gap, a0 = Math.asin((c.top + 6 - L.cy) / Rm), a1 = Math.asin((L.bot - 14 - L.cy) / Rm);
    const angs = [0, 1, 2, 3, 4].map(i => a0 + (a1 - a0) * i / 4);
    raysOut = `<g class="rays-out">${angs.map(a => `<path pathLength="1" d="M${pt(L.xcR + L.RR * Math.cos(a), L.cy + L.RR * Math.sin(a))}L${pt(L.xcR + Rm * Math.cos(a), L.cy + Rm * Math.sin(a))}" fill="none" stroke="#1f2f3d" stroke-width="1.6" stroke-linecap="round" opacity=".6"/>`).join('')}</g>`;
    spot = `<path class="focus-spot fx" d="M${pt(L.xcR + (Rm + 1.5) * Math.cos(a0), L.cy + (Rm + 1.5) * Math.sin(a0))}A${n(Rm + 1.5)} ${n(Rm + 1.5)} 0 0 1 ${pt(L.xcR + (Rm + 1.5) * Math.cos(a1), L.cy + (Rm + 1.5) * Math.sin(a1))}" fill="none" stroke="url(#${u}fs)" stroke-width="7" stroke-linecap="round"/>`
      + `<path class="focus-line fx" d="M${pt(L.xcR + (Rm + 1) * Math.cos(a0), L.cy + (Rm + 1) * Math.sin(a0))}A${n(Rm + 1)} ${n(Rm + 1)} 0 0 1 ${pt(L.xcR + (Rm + 1) * Math.cos(a1), L.cy + (Rm + 1) * Math.sin(a1))}" fill="none" stroke="#fff6e4" stroke-width="2" stroke-linecap="round"/>`;
  } else {
    raysOut = `<g class="rays-out">${out.map(([x, y]) => `<path pathLength="1" d="M${pt(x, y)}L${pt(face, L.cy)}" fill="none" stroke="#1f2f3d" stroke-width="1.6" stroke-linecap="round" opacity=".6"/>`).join('')}</g>`;
    spot = `<ellipse class="focus-spot fx" cx="${n(face + 1)}" cy="${n(L.cy)}" rx="5" ry="22" fill="url(#${u}fs)"/><path class="focus-line fx" d="M${pt(face + 1, L.cy - 14)}V${n(L.cy + 14)}" stroke="#fff6e4" stroke-width="2" stroke-linecap="round"/>`;
  }
  return { raysIn, inside, raysDiv, raysOut, spot };
}

function glassLens(u, c, r) {
  const L = c.L, shape = c.lens;
  const x0 = L.front - 4, w = L.rear - L.front + 8;
  return `<g class="lens"><path class="body" d="${shape}" fill="url(#${u}bd)"/>`
    + `<clipPath id="${u}lc"><path d="${shape}"/></clipPath>`
    + `<g clip-path="url(#${u}lc)"><g class="inner">${r.inside.map(d => `<path d="${d}" fill="none" stroke="#33434f" stroke-width="1.6" stroke-linecap="round" opacity=".5"/>`).join('')}</g>`
    + `<path class="weight fx" d="${lensInner(L, { tF: 0, tR: 5, tT: 0 })}" fill="none" stroke="#9fb3c6" stroke-width="1.2" opacity=".55"/>`
    + `<g class="fog"><rect x="${n(x0)}" y="${n(L.top)}" width="${n(w)}" height="${n(L.h)}" fill="#f4f7fa" fill-opacity=".72"/><rect x="${n(x0)}" y="${n(L.top)}" width="${n(w)}" height="${n(L.h)}" fill="url(#${u}gr)"/></g></g>`
    + `<path class="rim" d="${shape}" fill="none" stroke="url(#${u}rm)" stroke-width="4" stroke-linejoin="round"/>`
    + `<path class="edge fx" d="M${pt(L.x + .5, L.top + 1.3)}H${n(L.x + L.e - .5)}M${pt(L.x + .5, L.bot - 1.3)}H${n(L.x + L.e - .5)}" stroke="#fff" stroke-width="1.6" stroke-linecap="round" opacity=".85"/>`
    + `<path class="spec fx" d="M${pt(onFront(L, -.78 * L.h / 2) + 5, L.cy - .78 * L.h / 2)}Q${pt(L.front + 3.5, L.cy)} ${pt(onFront(L, .78 * L.h / 2) + 5, L.cy + .78 * L.h / 2)}" fill="none" stroke="#fff" stroke-width="3.2" stroke-linecap="round" opacity=".9"/>`
    + `<path class="verified fx" d="${shape}" fill="none" stroke="#fff" stroke-width="1.4" stroke-dasharray="0 ${n(L.h * 1.45)} ${n(L.h * .5)} ${n(L.h * 4)}"/>`
    + `</g>`;
}

function railObject(u, c) {
  const s = c.spec, L = c.L;
  const cutEdge = s.rail === 'cut' ? `<path class="fx" d="M${pt(L.corner, s.g)}A${n(L.RR)} ${n(L.RR)} 0 0 1 ${pt(L.xcR + Math.sqrt(L.RR ** 2 - (s.g + s.t - L.cy) ** 2), s.g + s.t)}" fill="none" stroke="#9fb3c6" stroke-width="1.2" opacity=".8"/>` : '';
  return `<g class="rail"><path d="${c.rail}" fill="url(#${u}rl)"/><rect class="fx" x="${n(s.x0)}" y="${n(s.g)}" width="${n((s.railTo === 'rear' ? L.rear : L.corner) - s.x0 - 1)}" height="1.3" fill="#fff" opacity=".45"/>${cutEdge}</g>`;
}

function humanObject(u, c) {
  const s = c.spec, top = c.top, faceTop = c.faceAt(top);
  const below = s.g + s.t; // abaixo do fundo do rail: a parte plantada
  const planted = c.bot > below + .5 ? `<clipPath id="${u}mc"><path d="${c.marker}"/></clipPath><rect class="fx" clip-path="url(#${u}mc)" x="${n(faceTop - 40)}" y="${n(below)}" width="400" height="${n(c.bot - below)}" fill="url(#${u}pl)"/>` : '';
  const right = s.marker.type === 'mass' ? 440 : c.faceAt(c.spec.g - s.marker.up) + s.marker.w;
  return `<g data-decisao="" class="human">${decGrad(u)}`
    + `<path class="human-glow fx" d="${c.marker}" fill="#ec4d8d" opacity="0" filter="url(#${u}gl)"/>`
    + `<path class="dec-fill" d="${c.marker}" fill="url(#${u}hd)"/>${planted}`
    + `<rect class="fx" x="${n(faceTop + .6)}" y="${n(top)}" width="${n(Math.min(right, 400) - faceTop - 1.2)}" height="1.3" fill="#fff" opacity=".5"/>`
    + `</g>`;
}

function objectInner(id, u, over = {}) {
  const c = objectGeometry(id, over), r = rays(u, c), L = c.L, s = c.spec;
  const shadowW = (Math.min(c.faceAt(s.g) + 60, 400) - L.front) / 2 + 40;
  const move = POSES[id];
  const style = Object.entries(move).map(([k, v]) => `--p-${k}:${v}px`).join(';');
  return `<defs>${defs(u)}</defs>`
    + `<ellipse class="fx" cx="${n(L.front + shadowW - 20)}" cy="${n(s.g + s.t + 14)}" rx="${n(shadowW)}" ry="6" fill="#0f1822" opacity=".13" filter="url(#${u}sf)"/>`
    + humanObject(u, c)
    + railObject(u, c)
    + r.raysOut + r.spot
    + `<g class="lens-move" style="${style}">${r.raysIn}${glassLens(u, c, r)}${r.raysDiv}</g>`;
}

export function object(id, { uid = `o${id}`, state = 'normal', label = '', attrs = '', crop = false } = {}) {
  const c = objectGeometry(id), L = c.L;
  const vb = crop ? `${n(L.rear - 82)} ${n(L.cy - 64)} 150 105` : '0 0 400 280';
  return svg(vb, objectInner(id, uid), `class="obj3 obj3-${id}${crop ? ' obj3-close' : ''}" data-state="${state}" data-rear="${n(L.rear)}" data-face="${n(c.faceAt(L.cy))}" role="img"${label ? ` aria-label="${label}"` : ''}${attrs ? ' ' + attrs : ''}`);
}

// Hero: o mesmo objeto num palco largo; o rail vem do bordo esquerdo da página e, no território, a massa sai pela direita.
const HERO = { x: 300, y: -40, k: 1.4 };
export function heroObject(id, { uid = `h${id}`, label = '' } = {}) {
  const T = HERO, over = { x0: (-12 - T.x) / T.k, toX: (1212 - T.x) / T.k };
  return svg('0 0 1200 360', `<g transform="translate(${T.x} ${T.y}) scale(${T.k})">${objectInner(id, uid, over)}</g>`,
    `class="obj3 obj3-${id} obj3-hero" data-state="normal" role="img" preserveAspectRatio="xMidYMax slice"${label ? ` aria-label="${label}"` : ''}`);
}

// ---- a pesquisa de forma: esboços representativos, com o motivo ---------------------------------
// Cerca de 130 esboços em nove passagens (brutos: silhueta, cor e contorno a 128/32/16 px, ao lado dos símbolos
// que o brief proíbe). Aqui ficam os que explicam as decisões. Mesma grelha 64; rail de tinta; magenta só no marco.
const I = palette.ink, M = palette.decision;
const L64 = (p, vx, g = 48) => lensGeometry({ ...p, cy: g - p.h / 2, x: vx - Math.max(0, p.sr) - p.e });
const ring = L => `<path fill="none" stroke="${I}" stroke-width="3" stroke-linejoin="round" d="${lensPath(L)}"/>`;
const tilt = (L, deg) => `<g transform="rotate(${deg} ${n(L.x + L.e / 2)} ${n(L.bot)})">${ring(L)}</g>`;
const ink = d => `<path fill="${I}" d="${d}"/>`;
const dec = d => `<path fill="${M}" d="${d}"/>`;
const SYM = { sf: 8, sr: 8, e: 2.5, h: 38 };
function concaveFace(L, gap, up, w, down, g = 48) {
  const Rm = L.RR + gap, fx = y => L.xcR + Math.sqrt(Rm * Rm - (y - L.cy) ** 2), top = g - up, bot = g + down;
  return `M${n(fx(top))} ${n(top)}H${n(L.rear + gap + w)}V${n(bot)}H${n(fx(bot))}A${n(Rm)} ${n(Rm)} 0 0 0 ${n(fx(top))} ${n(top)}Z`;
}
const SK = [
  ['lente', 'Vesica simétrica (a da ronda 2)', 'A 16–32 px, em contorno, é o algarismo «0»; cheia, semente ou chama.', () => { const L = L64(SYM, 38); return ring(L); }],
  ['lente', 'Bordo largo', 'Barril, vaso ou copo.', () => { const L = L64({ sf: 8, sr: 8, e: 6, h: 38 }, 40); return ring(L); }],
  ['lente', 'Traseira quase plana', 'Vela ou meia-lua «◖».', () => ring(L64({ sf: 12, sr: 3, e: 2, h: 38 }, 38))],
  ['lente', 'Plano-convexa', '«D» ao contrário; meia-lua.', () => ring(L64({ sf: 12, sr: 0, e: 2.5, h: 38 }, 38))],
  ['lente', 'Menisco', 'Lua crescente «☾».', () => { const L = lensGeometry({ sf: 14, sr: 7, e: 4, h: 38, cy: 29, x: 34 }); return `<path fill="none" stroke="${I}" stroke-width="3" stroke-linejoin="round" d="M${n(L.x)} ${n(L.top)}H${n(L.x + L.e)}A${n(L.RR)} ${n(L.RR)} 0 0 0 ${n(L.x + L.e)} ${n(L.bot)}H${n(L.x)}A${n(L.RF)} ${n(L.RF)} 0 0 1 ${n(L.x)} ${n(L.top)}Z"/>`; }],
  ['lente', 'Estreita e alta', 'Grão de arroz; a 16 px, um «0» estreito.', () => ring(L64({ sf: 5, sr: 5, e: 2, h: 46 }, 36))],
  ['lente', 'Larga', '«O», orbe.', () => ring(L64({ sf: 12, sr: 12, e: 2, h: 36 }, 44))],
  ['lente', 'Barriga para a decisão', 'Vela de balão (spinnaker).', () => ring(L64({ sf: 4, sr: 11, e: 2, h: 38 }, 42))],
  ['rail', 'Rail curto e centrado', 'Peão de xadrez.', () => { const L = L64(SYM, 38); return ring(L) + ink(rect(16, 48, 28, 4)) + dec(rect(44, 24, 8, 28)); }],
  ['rail', 'Rail até ao marco', 'Prateleira ou aparador: rail e marco fazem um «L».', () => { const L = L64(SYM, 38); return ring(L) + ink(rect(4, 48, 42, 4)) + dec(rect(46, 26, 8, 26)); }],
  ['rail', 'Intervalo de ½ módulo', 'A 16 px a lente e o marco fundem-se.', () => { const L = L64(SYM, 44); return ring(L) + ink(rect(4, 48, L.rear - 4, 4)) + dec(rect(46, 26, 8, 26)); }],
  ['rail', 'Lente inclinada', 'Folha; fica para o movimento, não para o sinal.', () => { const L = L64(SYM, 36); return tilt(L, -8) + ink(rect(4, 48, 34, 4)) + dec(rect(46, 26, 8, 26)); }],
  ['rail', 'Lente presa pelo aro', 'Lanterna, urna ou vaso.', () => { const L = lensGeometry({ sf: 8, sr: 8, e: 4, h: 36, cy: 27.5, x: 20 }); return ring(L) + ink(rect(17, 7, 14, 2.5)) + ink(rect(17, 45.5, 14, 2.5)) + ink(rect(4, 48, 32, 4)) + dec(rect(46, 26, 8, 26)); }],
  ['marco', 'Bloco quase quadrado', '«■», o parar dos leitores de media.', () => { const L = L64(SYM, 42); return ring(L) + ink(rect(4, 48, L.rear - 4, 4)) + dec(rect(46, 36, 12, 16)); }],
  ['marco', 'Chanfro exterior', 'Ícone de ficheiro com o canto dobrado.', () => { const L = L64(SYM, 42); return ring(L) + ink(rect(4, 48, L.rear - 4, 4)) + dec('M46 26H51L56 31V52H46Z'); }],
  ['marco', 'Cunha: face alta para a lente', 'Bandeira, casa, seta.', () => { const L = L64(SYM, 42); return ring(L) + ink(rect(4, 48, L.rear - 4, 4)) + dec('M46 26L57 36V52H46Z'); }],
  ['marco', 'Calço baixo', '«◢», a pega de redimensionar das janelas: interface.', () => { const L = L64(SYM, 42); return ring(L) + ink(rect(4, 48, L.rear - 4, 4)) + dec('M46 36L59 48H46Z'); }],
  ['marco', 'Montante com chão magenta', 'A letra «L».', () => { const L = L64(SYM, 42); return ring(L) + ink(rect(4, 48, L.rear - 4, 4)) + dec('M46 26H51V48H62V52H46Z'); }],
  ['marco', 'Anteparo num pé', '«⊥», glifo.', () => { const L = L64(SYM, 42); return ring(L) + ink(rect(4, 48, L.rear - 4, 4)) + dec('M50 22H54V45H58V48H46V45H50Z'); }],
  ['marco', 'Topo redondo', 'Lápide; «0l».', () => { const L = L64(SYM, 42); return ring(L) + ink(rect(4, 48, L.rear - 4, 4)) + dec('M46 52V31A4.5 4.5 0 0 1 55 31V52Z'); }],
  ['marco', 'Entalhe onde o foco pousa', 'Pac-Man, fita; o entalhe desaparece a 32 px.', () => { const L = L64(SYM, 42); return ring(L) + ink(rect(4, 48, L.rear - 4, 4)) + dec(`M46 24H55V52H46V${n(L.cy + 3)}L49 ${n(L.cy)}L46 ${n(L.cy - 3)}Z`); }],
  ['marco', 'Portal: braço sobre o intervalo', 'O algarismo «7».', () => { const L = L64(SYM, 34); return ring(L) + ink(rect(4, 48, L.rear - 4, 4)) + dec(`M35 ${n(L.cy)}H48V52H43V${n(L.cy + 5)}H35Z`); }],
  ['marco', 'Face convexa', '«◖», «D»; o intervalo aperta no eixo e fecha-se a 16 px.', () => { const L = L64(SYM, 36); return ring(L) + ink(rect(4, 48, L.rear - 4, 4)) + dec(`M44 22H56V52H48C43 44 42 30 44 22Z`); }],
  ['marco', 'Batente do próprio sistema', 'Mais um glifo: «0⌋|».', () => { const L = L64(SYM, 33); return ring(L) + ink(rect(4, 48, 32, 4)) + ink(rect(34, 40, 3, 8)) + dec(rect(43, 24, 9, 28)); }],
  ['marco', 'Marco afunilado', 'Calço de porta.', () => { const L = L64(SYM, 36); return ring(L) + ink(rect(4, 48, L.rear - 4, 4)) + dec('M42 52V24H49L53 52Z'); }],
  ['gesto', 'Face côncava alta, simétrica ao eixo', 'Encaixe ou tomada: parece que a lente vai entrar.', () => { const L = L64(SYM, 38); return ring(L) + ink(rect(4, 48, L.corner - 4, 4)) + dec(concaveFace(L, 4, 38, 8, 4)); }],
  ['gesto', 'Face côncava, rail acaba na lente', 'Rampa de skate: a lente parece que vai subir.', () => { const L = L64({ sf: 9, sr: 7, e: 2.5, h: 38 }, 37); return ring(L) + ink(rect(4, 48, L.corner - 4, 4)) + dec(concaveFace(L, 5, 24, 9, 4)); }],
  ['gesto', 'Fenda paralela (traseira plana)', 'Vela; «◖|».', () => { const L = L64({ sf: 11, sr: 1.5, e: 2, h: 38 }, 40); return ring(L) + ink(rect(4, 48, L.rear - 4, 4)) + dec(rect(45, 24, 9, 28)); }],
  ['gesto', 'Faceta traseira paralela ao marco', 'Invisível abaixo de 64 px.', () => {
    const L = L64(SYM, 40), cut = L.rear - 3, yc = Math.sqrt(L.RR ** 2 - (cut - L.xcR) ** 2);
    const d = `M${n(L.x)} ${n(L.top)}H${n(L.corner)}A${n(L.RR)} ${n(L.RR)} 0 0 1 ${n(cut)} ${n(L.cy - yc)}V${n(L.cy + yc)}A${n(L.RR)} ${n(L.RR)} 0 0 1 ${n(L.corner)} ${n(L.bot)}H${n(L.x)}A${n(L.RF)} ${n(L.RF)} 0 0 1 ${n(L.x)} ${n(L.top)}Z`;
    return `<path fill="none" stroke="${I}" stroke-width="3" stroke-linejoin="round" d="${d}"/>` + ink(rect(4, 48, cut - 4, 4)) + dec(rect(cut + 5, 20, 9, 32));
  }],
];
export const sketches = SK.map(([pass, name, why, draw]) => ({ pass, name, why, draw }));
export const sketchPasses = [
  ['lente', 'Perfil da lente', 'Faces simétricas, best-form, plano-convexa, menisco, bordo, proporção, faceta. Sozinha, nenhuma lente sobrevive a 16 px como forma própria: as simétricas são «0», as assimétricas derivam para «D», meia-lua, vela ou lua.'],
  ['rail', 'Lente ↔ rail', 'Assento, afundamento, espessura, rail centrado ou a arrastar-se, intervalos de ½ a 2 módulos, inclinação, aro. O rail a arrastar-se atrás da lente tira-lhe o peão; o intervalo de 1 módulo funde-se a 16 px, o de 1,5–2 lê-se.'],
  ['marco', 'O marco', 'Proporção, altura em relação ao eixo ótico, plantado, chanfros, cunhas, calços, L, pé, topo redondo, entalhe, portal, face convexa, batente próprio, fundação, afunilado. Quase tudo vira glifo ou interface.'],
  ['gesto', 'Um gesto único?', 'Folga constante (face côncava concêntrica), fenda paralela, faceta, território, patamar. A face côncava é a única que dá um gesto próprio — e é também a que arrisca «rampa».'],
];
export const sketchSvg = (item, size) => svg('0 0 64 64', item.draw().replace(/<path fill="#d61f69"/g, '<g data-decisao=""><path fill="#d61f69"').replace(/(<g data-decisao=""><path fill="#d61f69"[^>]*\/>)/g, '$1</g>'), `width="${size}" height="${size}" aria-hidden="true"`);

// Os símbolos que o brief proíbe (e os que esta ronda descobriu), em silhueta simples: para comparar lado a lado.
const ringP = (cx, cy, rx, ry, t) => `M${cx - rx} ${cy}A${rx} ${ry} 0 1 0 ${cx + rx} ${cy}A${rx} ${ry} 0 1 0 ${cx - rx} ${cy}ZM${cx - rx + t} ${cy}A${rx - t} ${ry - t} 0 1 1 ${cx + rx - t} ${cy}A${rx - t} ${ry - t} 0 1 1 ${cx - rx + t} ${cy}Z`;
export const lookalikes = [
  ['0', `<path fill-rule="evenodd" d="${ringP(32, 32, 13, 21, 5)}"/>`],
  ['peão', '<circle cx="32" cy="15" r="8"/><path d="M26 23H38L36 27H28Z"/><path d="M28 27H36C37 36 40 42 44 46H20C24 42 27 36 28 27Z"/><path d="M16 46H48V54H16Z"/>'],
  ['lupa', `<path fill-rule="evenodd" d="${ringP(27, 27, 15, 15, 5)}"/><path d="M36 40L41 35L56 50L51 55Z"/>`],
  ['chama', '<path d="M32 5C38 17 47 25 47 38C47 49 40 57 32 57C24 57 17 49 17 38C17 27 26 22 32 5Z"/>'],
  ['folha', '<path d="M14 50C14 28 28 12 52 10C52 34 38 50 14 50Z"/><path d="M12 54L20 44L22 46L14 56Z"/>'],
  ['vaso', '<path d="M25 8H39V14C39 18 48 24 48 36C48 48 42 56 32 56C22 56 16 48 16 36C16 24 25 18 25 14Z"/>'],
  ['vela', '<path d="M33 6V42H13Z"/><path d="M35 12L50 42H35Z"/><path d="M8 45H56L50 54H14Z"/>'],
  ['▶|', '<path d="M12 14L40 32L12 50Z"/><path d="M44 14H51V50H44Z"/>'],
  ['⏻', '<path fill-rule="evenodd" d="M22 17A20 20 0 1 0 42 17L39 21A15 15 0 1 1 25 21Z"/><path d="M29.5 8H34.5V32H29.5Z"/>'],
  ['‖', '<path d="M17 12H27V52H17ZM37 12H47V52H37Z"/>'],
  ['■', '<path d="M14 14H50V50H14Z"/>'],
  ['spinner', '<path fill-rule="evenodd" d="M32 10A22 22 0 1 1 10 32H15A17 17 0 1 0 32 15Z"/>'],
  ['avatar', '<circle cx="32" cy="22" r="11"/><path d="M12 56C12 42 21 36 32 36C43 36 52 42 52 56Z"/>'],
  ['orbe', '<circle cx="32" cy="32" r="20"/>'],
  ['rampa', '<path d="M8 52H56V20H50C50 38 40 48 22 48H8Z"/>'],
  ['◢', '<path d="M52 16V52H16Z"/>'],
  ['D', '<path fill-rule="evenodd" d="M16 10H30C44 10 50 20 50 32C50 44 44 54 30 54H16ZM22 16V48H30C39 48 44 41 44 32C44 23 39 16 30 16Z"/>'],
  ['7', '<path d="M14 12H50V18L32 54H25L42 18H14Z"/>'],
];
export const lookalikeSvg = (inner, size) => svg('0 0 64 64', inner, `width="${size}" height="${size}" fill="${I}" aria-hidden="true"`);
