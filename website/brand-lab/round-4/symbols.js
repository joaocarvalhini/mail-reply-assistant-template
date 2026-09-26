/* Brand lab · Ronda 4 (26/09/2026) — o intervalo que a lente nunca atravessa. Exploração; nada aprovado; fora do site.

   Base: ronda 3 · 3·2 «Superfície de imagem». A lente fica fixa (best-form: frente 9/64, traseira 4/64, bordo 2,5/64),
   o rail é do sistema (tinta), o magenta é só o marco. Esta ronda só mexe no intervalo, no limiar e na face do marco.
   Problema a resolver: a face côncava da 3·2 lê-se como rampa. Três refinamentos do mesmo gesto, que diferem só na
   curvatura da face humana:
   abrigo — côncava só acima do eixo ótico (concêntrica com a traseira da lente) e vertical abaixo: não há pé de rampa;
            a face inclina-se sobre o foco, como um abrigo;
   suave  — côncava, mas com a curvatura de uma superfície de imagem real (três vezes mais suave do que a lente): o
            intervalo é mais estreito no eixo, onde o foco pousa;
   fenda  — face plana: o intervalo é uma fenda reta de um módulo que corta o chão.
   Só a luz atravessa o intervalo. A lente nunca toca, entra ou fica contida no magenta. */

export const palette = { ink: '#0f1822', decision: '#d61f69', inkOnDark: '#e8eef4', decisionOnDark: '#ec4d8d' };
export const ids = ['abrigo', 'suave', 'fenda'];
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
  const F = L.rear + gap, xr = F + (m.w || 0);
  if (m.type === 'lip') {
    // Côncava (concêntrica com a traseira da lente) acima do eixo; vertical abaixo — sem pé de rampa.
    const Rm = L.RR + gap, fx = y => L.xcR + Math.sqrt(Rm * Rm - (y - L.cy) ** 2);
    marker = `M${n(fx(top))} ${n(top)}H${n(xr)}V${n(bot)}H${n(F)}V${n(L.cy)}A${n(Rm)} ${n(Rm)} 0 0 0 ${n(fx(top))} ${n(top)}Z`;
    faceAt = y => (y < L.cy ? fx(y) : F);
  } else if (m.type === 'petzval') {
    // Côncava suave: o raio de uma superfície de imagem, k vezes o da face traseira; mais estreita no eixo.
    const Rp = m.k * L.RR, cx = F - Rp, fx = y => cx + Math.sqrt(Rp * Rp - (y - L.cy) ** 2);
    marker = `M${n(fx(top))} ${n(top)}H${n(xr)}V${n(bot)}H${n(fx(bot))}A${n(Rp)} ${n(Rp)} 0 0 0 ${n(fx(top))} ${n(top)}Z`;
    faceAt = y => fx(y);
  } else {
    marker = rect(F, top, xr - F, bot - top);
    faceAt = () => F;
  }
  const railPath = rail === 'cut'
    ? `M${n(x0)} ${n(g)}H${n(L.corner)}A${n(L.RR)} ${n(L.RR)} 0 0 1 ${n(L.xcR + Math.sqrt(L.RR ** 2 - (g + t - L.cy) ** 2))} ${n(g + t)}H${n(x0)}Z`
    : rect(x0, g, (spec.railTo === 'face' ? faceAt(g + t) - gap : spec.railTo === 'rear' ? L.rear : L.corner) - x0, t);
  return { L, lens: lensPath(L), rail: railPath, marker, faceAt, top, bot, spec };
}

// ---- o sinal (grelha 64) --------------------------------------------------------------------------
const LENS = { sf: 9, sr: 4, e: 2.5, h: 38 }; // a lente da 3·2, fixa
export const SPEC = {
  abrigo: { g: 48, t: 4, x0: 6, vx: 38, gap: 4, railTo: 'rear', lens: LENS, marker: { type: 'lip', w: 12, up: 34, down: 4 } },
  suave: { g: 48, t: 4, x0: 6, vx: 38, gap: 4, railTo: 'face', lens: LENS, marker: { type: 'petzval', k: 3, w: 12, up: 23, down: 4 } },
  fenda: { g: 48, t: 4, x0: 6, vx: 38, gap: 4, railTo: 'rear', lens: LENS, marker: { type: 'post', w: 12, up: 23, down: 4 } },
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
export function flatMark(id, { mono = false, dark = false, silhouette = false, outline = false, attrs = '', uid = `fm${id}`, viewBox = '0 0 64 64' } = {}) {
  const c = mark(id), { ink, dec } = colours({ mono: mono || outline, dark, silhouette });
  let inner;
  if (outline) {
    const s = `fill="none" stroke="${ink}" stroke-width="1.6" stroke-linejoin="round"`;
    inner = `<path ${s} d="${c.rail}"/><path ${s} d="${c.lens}"/><g data-decisao=""><path ${s} d="${c.marker}"/></g>`;
  } else {
    const lens = silhouette ? `<path fill="${ink}" d="${c.lens}"/>` : `<path fill-rule="evenodd" fill="${ink}" d="${c.lens}${lensInner(c.L, WEIGHT)}"/>`;
    inner = `<path fill="${ink}" d="${c.rail}"/>${lens}<g data-decisao=""><path fill="${dec}" d="${c.marker}"/></g>`;
  }
  if (!SPEC[id].frame) return svg(viewBox, inner, attrs);
  return svg('0 0 64 64', `<defs><clipPath id="${uid}q"><rect x="1" y="1" width="62" height="62" rx="12"/></clipPath></defs>`
    + `<g clip-path="url(#${uid}q)">${inner}</g><rect x="1.5" y="1.5" width="61" height="61" rx="11.5" fill="none" stroke="${ink}" stroke-width="1" opacity=".4"/>`, attrs);
}

// ---- favicons: a mesma construção com números próprios em 16 e 32 --------------------------------
export const HINT = {
  // 16 e 32 px: rail, topo do marco e face plana em pixels inteiros; a 16 px o intervalo abre para 1,5–2 px (compensação ótica).
  abrigo: {
    16: { g: 12, t: 2, x0: 0, vx: 9, gap: 2, railTo: 'rear', lens: { sf: 2.5, sr: 1.2, e: 1, h: 11 }, marker: { type: 'lip', w: 4, up: 9, down: 2 }, style: 'solid' },
    32: { g: 24, t: 2, x0: 1, vx: 19, gap: 2, railTo: 'rear', lens: { sf: 4.8, sr: 2.2, e: 1.4, h: 20 }, marker: { type: 'lip', w: 6, up: 17, down: 2 }, style: 'ring', ring: { tF: 1.5, tR: 1.8, tT: 1.4 } },
  },
  suave: {
    16: { g: 12, t: 2, x0: 0, vx: 9, gap: 1.5, railTo: 'face', lens: { sf: 2.5, sr: 1.2, e: 1, h: 11 }, marker: { type: 'petzval', k: 3, w: 4, up: 6, down: 2 }, style: 'solid' },
    32: { g: 24, t: 2, x0: 1, vx: 18.6, gap: 2.4, railTo: 'face', lens: { sf: 4.8, sr: 2.2, e: 1.4, h: 20 }, marker: { type: 'petzval', k: 3, w: 6.4, up: 12, down: 2 }, style: 'ring', ring: { tF: 1.5, tR: 1.8, tT: 1.4 } },
  },
  fenda: {
    16: { g: 12, t: 2, x0: 0, vx: 9, gap: 2, railTo: 'rear', lens: { sf: 2.5, sr: 1.2, e: 1, h: 11 }, marker: { type: 'post', w: 4, up: 6, down: 2 }, style: 'solid' },
    32: { g: 24, t: 2, x0: 1, vx: 19, gap: 2, railTo: 'rear', lens: { sf: 4.8, sr: 2.2, e: 1.4, h: 20 }, marker: { type: 'post', w: 6, up: 12, down: 2 }, style: 'ring', ring: { tF: 1.5, tR: 1.8, tT: 1.4 } },
  },
};

export function favicon(id, size, { mono = false, dark = false, attrs = '' } = {}) {
  const h = HINT[id][size], c = compose(h), { ink, dec } = colours({ mono, dark });
  const lens = h.style === 'solid' ? `<path fill="${ink}" d="${c.lens}"/>` : `<path fill-rule="evenodd" fill="${ink}" d="${c.lens}${lensInner(c.L, h.ring)}"/>`;
  return svg(`0 0 ${size} ${size}`, `<path fill="${ink}" d="${c.rail}"/>${lens}<g data-decisao=""><path fill="${dec}" d="${c.marker}"/></g>`, attrs);
}

/** App icon (grelha 180). O rail entra pelo bordo esquerdo; no território, a massa magenta sai pelo direito. */
export function appIcon(id, { theme = 'light', uid = `r4ai${id}`, attrs = '' } = {}) {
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
  abrigo: { k: 5, ox: 10, oy: -22 },
  suave: { k: 5, ox: 10, oy: -22 },
  fenda: { k: 5, ox: 10, oy: -22 },
};
/** Deslocamento da lente em cada estado, em unidades do objeto. 0 é a paragem; nunca há valores positivos. */
const POSE = { normal: 0, entrada: -150, ajusta: -150, aproxima: -58, foco: 0, incerteza: -36, confirmacao: 0, confirmado: 0 };
export const POSES = { abrigo: { ...POSE }, suave: { ...POSE }, fenda: { ...POSE } };
export const STATES = Object.keys(POSES.abrigo);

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
  // crop: 'gap' (o intervalo, de perto) ou 'marker' (a face e o topo do marco)
  const vb = crop === 'marker' ? `${n(L.rear - 20)} ${n(c.top - 20)} 120 ${n(c.spec.g + c.spec.t - c.top + 34)}` : crop ? `${n(L.rear - 82)} ${n(L.cy - 64)} 150 105` : '0 0 400 280';
  return svg(vb, objectInner(id, uid), `class="obj3 obj3-${id}${crop ? ' obj3-close' : ''}" data-state="${state}" data-rear="${n(L.rear)}" data-face="${n(c.faceAt(L.cy))}" role="img"${label ? ` aria-label="${label}"` : ''}${attrs ? ' ' + attrs : ''}`);
}

// Hero: o mesmo objeto num palco largo; o rail vem do bordo esquerdo da página e, no território, a massa sai pela direita.
const HERO = { x: 300, y: -40, k: 1.4 };
export function heroObject(id, { uid = `h${id}`, label = '' } = {}) {
  const T = HERO, over = { x0: (-12 - T.x) / T.k, toX: (1212 - T.x) / T.k };
  return svg('0 0 1200 360', `<g transform="translate(${T.x} ${T.y}) scale(${T.k})">${objectInner(id, uid, over)}</g>`,
    `class="obj3 obj3-${id} obj3-hero" data-state="normal" role="img" preserveAspectRatio="xMidYMax slice"${label ? ` aria-label="${label}"` : ''}`);
}

// ---- os estudos desta ronda: só o intervalo, com a lente da 3·2 fixa ------------------------------
// Doze estudos, todos derivados da 3·2. Cada um em bruto (silhueta, contorno, cor a 128/32/16 px) antes de vidro e luz.
const I = palette.ink, M = palette.decision;
const L32 = lensGeometry({ ...LENS, cy: 48 - LENS.h / 2, x: 38 - LENS.sr - LENS.e });
const V = L32.rear, CY = L32.cy, Rm4 = L32.RR + 4;
const conc = y => L32.xcR + Math.sqrt(Rm4 * Rm4 - (y - CY) ** 2);
const polyFace = (face, top, bot, xr) => { let d = `M${n(xr)} ${n(top)}V${n(bot)}`; for (let i = 48; i >= 0; i--) { const y = top + (bot - top) * i / 48; d += `L${n(face(y))} ${n(y)}`; } return d + 'Z'; };
const railTo = x => rect(6, 48, x - 6, 4);
const railArc = () => { const xe = y => L32.xcR + Math.sqrt(L32.RR ** 2 - (y - CY) ** 2); return `M6 48H${n(xe(48))}A${n(L32.RR)} ${n(L32.RR)} 0 0 1 ${n(xe(52))} 52H6Z`; };
const ringL = `<path fill-rule="evenodd" fill="${I}" d="${lensPath(L32)}${lensInner(L32, WEIGHT)}"/>`;
const study = (rail, marker, extra = '') => `<path fill="${I}" d="${rail}"/>${ringL}<g data-decisao=""><path fill="${M}" d="${marker}"/></g>${extra}`;
const petz = k => { const Rp = k * L32.RR, cx = V + 4 - Rp; return y => cx + Math.sqrt(Rp * Rp - (y - CY) ** 2); };
const ST = [
  ['referencia', '3·2 original', 'Face côncava concêntrica, chão cortado pelo arco. O gesto próprio — e a rampa.', () => study(railArc(), polyFace(conc, 25, 52, V + 16))],
  ['finalista', 'A · Petzval 2,5×', 'Côncava mais suave, mais estreita no eixo: a rampa diminui. Afinada para 3× → «Suave».', () => { const f = petz(2.5); return study(railTo(f(52) - 4), polyFace(f, 25, 52, V + 16)); }],
  ['finalista', 'B · Lábio alto', 'Côncava só acima do eixo, vertical abaixo: sem pé de rampa; a face abriga o foco. → «Abrigo».', () => study(railTo(V), polyFace(y => (y < CY ? conc(y) : V + 4), 13, 52, V + 16))],
  ['eliminado', 'C · Nicho', 'Face reta que recolhe onde o foco pousa: o nicho tem 2/64 e desaparece abaixo de 64 px; e convida a encaixar.', () => study(railTo(V), polyFace(y => Math.max(V + 2, conc(y)), 25, 52, V + 16))],
  ['eliminado', 'D · Lâmina curva', 'Sem massa atrás, sem rampa — mas lê-se «0)», um parêntese.', () => { const o = y => L32.xcR + Math.sqrt((Rm4 + 6) ** 2 - (y - CY) ** 2); let d = 'M'; for (let i = 0; i <= 48; i++) { const y = 25 + 27 * i / 48; d += `${n(o(y))} ${n(y)}L`; } for (let i = 48; i >= 0; i--) { const y = 25 + 27 * i / 48; d += `${n(conc(y))} ${n(y)}${i ? 'L' : ''}`; } return study(railArc(), d + 'Z'); }],
  ['finalista', 'E · Corte reto', 'Face plana a 1 módulo, rail até ao vértice: a fenda corta o chão. → «Fenda».', () => study(railTo(V), rect(V + 4, 25, 12, 27))],
  ['eliminado', 'F · Arco do lado do sistema', 'Rail cortado pelo círculo da lente e face plana: volta o «rebento num caule», sem ganho no intervalo.', () => study(railArc(), rect(V + 4, 25, 12, 27))],
  ['eliminado', 'G · Face inclinada', 'Mais estreita em cima, como um abrigo — mas o marco vira copo ou balde.', () => study(railTo(V), polyFace(y => V + 6.5 - (52 - y) * (3.5 / 29), 23, 52, V + 17))],
  ['eliminado', 'H · Fenda de luz no marco', 'Luz a entrar no humano: lê-se ranhura de correio ou Pac-Man, e some a 32 px.', () => study(railTo(V), rect(V + 4, 25, 12, 27), `<path fill="#fff" d="${rect(V + 4, CY - .8, 6, 1.6)}"/>`)],
  ['eliminado', 'K · Lábio baixo', 'O lábio com o marco à altura da 3·2: a curva fica curta de mais para se ver.', () => study(railTo(V), polyFace(y => (y < CY ? conc(y) : V + 4), 21, 52, V + 16))],
  ['eliminado', 'M · Lábio invertido', 'Vertical em cima e côncava em baixo: é a rampa, isolada.', () => study(railTo(V), polyFace(y => (y < CY ? V + 4 : conc(y)), 21, 52, V + 16))],
  ['eliminado', 'N · Marco pelo eixo', 'Fenda de um módulo com o marco a subir só até ao eixo + 6: fica um «0▖».', () => study(railTo(V), rect(V + 4, CY - 6, 12, 52 - CY + 6))],
];
export const studies = ST.map(([verdict, name, why, draw]) => ({ verdict, name, why, draw }));
export const studySvg = (item, size, { silhouette = false } = {}) => {
  let inner = item.draw();
  if (silhouette) inner = inner.replace(/fill="#d61f69"/g, `fill="${I}"`).replace(/fill="#fff"/g, 'fill="#fff"').replace(`d="${lensPath(L32)}${lensInner(L32, WEIGHT)}"`, `d="${lensPath(L32)}"`);
  return svg('0 0 64 64', inner, `width="${size}" height="${size}" aria-hidden="true"`);
};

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
