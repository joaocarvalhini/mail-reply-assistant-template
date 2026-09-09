const clamp = value => Math.max(0, Math.min(1, value));

function mountDataField(canvas, reduced) {
  const ctx = canvas.getContext('2d', { alpha: true });
  if (!ctx) return;
  const owner = canvas.closest('.hero-stage, .workflow');
  const flow = document.querySelector('#workflow-scene');
  const isWorkflow = canvas.dataset.field === 'workflow';
  const css = getComputedStyle(document.documentElement);
  const cold = css.getPropertyValue('--accent-rgb').trim();
  let width = 0, height = 0, active = false, raf = 0, last = 0, clock = 0;
  // Deterministic positions. The motes follow data paths, not constellations.
  const motes = Array.from({ length: 54 }, (_, i) => ({
    phase: ((i * 37) % 101) / 101,
    lane: i % 3,
    offset: (((i * 19) % 47) - 23) / 47,
    depth: .3 + (i % 7) / 10,
  }));
  const state = () => isWorkflow ? Number(flow.dataset.step) : 0;
  function draw(now = 0) {
    raf = 0;
    if (!active || document.hidden || !width || !height) return;
    const quiet = reduced.matches || state() === 5;
    if (now - last > 30 || quiet || !last) {
      const delta = last ? Math.min(now - last, 80) : 16;
      if (!quiet) clock += delta / 1000;
      last = now;
      ctx.clearRect(0, 0, width, height);
      const mobile = innerWidth < 640;
      const count = mobile ? 18 : 48;
      const center = isWorkflow ? [.5, .5] : mobile ? [.54, .66] : [.74, .43];
      const sources = isWorkflow ? [[.14,.29],[.87,.25],[.2,.84]] : [[.46,.82],[.98,.13],[.99,.69]];
      for (const dot of motes.slice(0, count)) {
        const phase = (dot.phase + clock * (isWorkflow && state() === 3 ? .1 : .033)) % 1;
        const source = sources[dot.lane];
        const pull = isWorkflow && state() >= 2 ? phase : phase * .83;
        const arc = Math.sin(phase * Math.PI);
        const x = (source[0] + (center[0] - source[0]) * pull + dot.offset * .1 * (1 - pull)) * width;
        const y = (source[1] + (center[1] - source[1]) * pull + arc * dot.offset * .13) * height;
        const alpha = quiet ? .055 : arc * (.12 + dot.depth * .18);
        ctx.fillStyle = `rgba(${cold},${alpha})`;
        const radius = .55 + dot.depth * .45;
        ctx.fillRect(x, y, dot.lane === 1 ? 3 + dot.depth * 3 : radius, radius);
      }
      canvas.dataset.frames = String(Number(canvas.dataset.frames || 0) + 1);
    }
    if (!quiet) raf = requestAnimationFrame(draw);
  }
  function request() { if (!raf && active && !document.hidden) raf = requestAnimationFrame(draw); }
  function resize() {
    const rect = canvas.getBoundingClientRect(); width = rect.width; height = rect.height;
    canvas.width = Math.ceil(width); canvas.height = Math.ceil(height); last = 0; request();
  }
  const observer = new IntersectionObserver(([entry]) => {
    active = entry.isIntersecting;
    if (active) request(); else { cancelAnimationFrame(raf); raf = 0; }
  });
  observer.observe(owner);
  new ResizeObserver(resize).observe(canvas);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) { cancelAnimationFrame(raf); raf = 0; } else { last = 0; request(); }
  });
  reduced.addEventListener('change', () => { last = 0; request(); });
  if (isWorkflow) owner.addEventListener('mra:workflow', request);
  resize();
}

export function mountArtDirection() {
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const main = document.querySelector('main');
  document.querySelectorAll('h2').forEach(heading => {
    if (heading.closest('dialog')) return;
    const lines = heading.innerHTML.split(/<br\s*\/?\s*>/i);
    heading.innerHTML = lines.map((line, index) => `<span class="line-reveal" style="--line:${index}"><span>${line}</span></span>`).join('');
  });
  const reveal = new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (entry.isIntersecting) { entry.target.classList.add('is-revealed'); reveal.unobserve(entry.target); }
    });
  }, { threshold: .15, rootMargin: '0px 0px -25px' });
  document.querySelectorAll('h2, .closing').forEach(heading => reveal.observe(heading));
  main.classList.add('motion-enabled');
  const scopes = [...document.querySelectorAll('.hero-stage, .workflow, .integrations, .costs, .closing')];
  const visible = new Set();
  function updatePauses() { scopes.forEach(el => el.classList.toggle('ambient-paused', !visible.has(el) || document.hidden || reduced.matches)); }
  const observer = new IntersectionObserver(entries => {
    entries.forEach(entry => { if (entry.isIntersecting) visible.add(entry.target); else visible.delete(entry.target); });
    updatePauses();
  });
  scopes.forEach(el => observer.observe(el));
  document.addEventListener('visibilitychange', updatePauses);
  reduced.addEventListener('change', updatePauses);
  document.querySelectorAll('.data-field').forEach(canvas => mountDataField(canvas, reduced));
  const hero = document.querySelector('.hero-stage');
  hero.addEventListener('pointermove', event => {
    if (reduced.matches || event.pointerType === 'touch') return;
    const rect = hero.getBoundingClientRect();
    hero.style.setProperty('--pointer-x', String(clamp((event.clientX - rect.left) / rect.width)));
    hero.style.setProperty('--pointer-y', String(clamp((event.clientY - rect.top) / rect.height)));
  }, { passive: true });
}
