/* Local browser measurements, not a production Lighthouse or physical-device benchmark. */
const { chromium } = require(process.env.MRA_PLAYWRIGHT_PATH || 'playwright');
const fs = require('node:fs');
const path = require('node:path');
const base = process.env.MRA_SITE_URL || 'http://127.0.0.1:4173/dist/';
const output = process.env.MRA_QA_OUTPUT ? path.resolve(process.env.MRA_QA_OUTPUT) : path.resolve(__dirname, '../qa/art-final');
fs.mkdirSync(output, { recursive: true });
(async () => {
  const browser = process.env.MRA_CDP_URL ? await chromium.connectOverCDP(process.env.MRA_CDP_URL) : await chromium.launch({ headless: true, ...(process.env.MRA_BROWSER_PATH ? { executablePath: process.env.MRA_BROWSER_PATH } : {}) });
  const report = { environment: 'Headless Chromium; local server; desktop GPU and viewport emulation, not physical mobile devices.', samples: [] };
  try {
    for (const [width, height] of [[1440, 1000], [1920, 1080], [390, 844]]) {
      const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 1 });
      const page = await context.newPage();
      await page.addInitScript(() => {
        window.mraLongTasks = [];
        new PerformanceObserver(list => window.mraLongTasks.push(...list.getEntries().map(e => ({ start: e.startTime, duration: e.duration })))).observe({ type: 'longtask', buffered: true });
      });
      await page.goto(base);
      if (width >= 900) await page.waitForFunction(() => document.querySelector('#hero-visual').classList.contains('webgl-ready'));
      await page.waitForTimeout(2200);
      const sample = await page.evaluate(async () => {
        const started = performance.now(), deltas = []; let previous = 0;
        const hero = document.querySelector('#hero-visual');
        const framesBefore = Number(hero.dataset.webglFrames || 0);
        await new Promise(resolve => {
          function sample(now) {
            if (previous) deltas.push(now - previous); previous = now;
            if (now - started < 3000) requestAnimationFrame(sample); else resolve();
          }
          requestAnimationFrame(sample);
        });
        const ordered = [...deltas].sort((a, b) => a - b), elapsed = performance.now() - started;
        const resources = performance.getEntriesByType('resource');
        const gl = document.querySelector('#hero-webgl canvas')?.getContext('webgl2');
        const debug = gl?.getExtension('WEBGL_debug_renderer_info');
        return {
          fps: Number((deltas.length * 1000 / elapsed).toFixed(1)),
          medianFrameMs: Number(ordered[Math.floor(ordered.length * .5)].toFixed(1)),
          p95FrameMs: Number(ordered[Math.floor(ordered.length * .95)].toFixed(1)),
          framesOver50ms: deltas.filter(d => d > 50).length,
          webglFrames: Number(hero.dataset.webglFrames || 0) - framesBefore,
          drawCalls: Number(hero.dataset.drawCalls || 0), triangles: Number(hero.dataset.triangles || 0), dpr: Number(hero.dataset.dpr || 0),
          renderer: debug ? gl.getParameter(debug.UNMASKED_RENDERER_WEBGL) : 'Vector/2D',
          resourceBytes: resources.reduce((sum, r) => sum + r.decodedBodySize, 0),
          jsBytes: resources.filter(r => new URL(r.name).pathname.endsWith('.js')).reduce((sum, r) => sum + r.decodedBodySize, 0),
          requests: resources.length,
          longTasksDuringSample: window.mraLongTasks.filter(t => t.start >= started),
          maxStartupTaskMs: Math.round(Math.max(0, ...window.mraLongTasks.filter(t => t.start < started).map(t => t.duration))),
        };
      });
      report.samples.push({ width, height, ...sample });
      console.log(JSON.stringify(report.samples.at(-1)));
      await context.close();
    }
    fs.writeFileSync(path.join(output, 'performance.json'), JSON.stringify(report, null, 2));
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
