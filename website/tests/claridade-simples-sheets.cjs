/* Review screens and side-by-side sheets for the simplified Claridade direction (A vs B, and both
   against the current homepage). Needs the build served as for the harnesses; the evidence is local
   (qa/ is ignored by Git). MRA_SITE_BASE changes the address; MRA_QA_OUTPUT the folder.
   usage: MRA_PLAYWRIGHT_PATH=… MRA_BROWSER_PATH=… node tests/claridade-simples-sheets.cjs */
const { chromium } = require(process.env.MRA_PLAYWRIGHT_PATH || 'playwright');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const site = process.env.MRA_SITE_BASE || 'http://127.0.0.1:4173/dist/';
const out = path.resolve(process.env.MRA_QA_OUTPUT || path.join(__dirname, '../qa/claridade-simples'));
const pages = { atual: 'claridade-home.html', a: 'claridade-simples-a.html', b: 'claridade-simples-b.html' };
const label = { atual: 'Homepage atual (baseline)', a: 'Variante A — linguagem atual, conteúdo simplificado', b: 'Variante B — «Ar»: azul-acinzentado, vidro, lente' };
const sizes = { desktop: [1440, 900], mobile: [390, 844] };
const sections = [['como-funciona', '#como-funciona'], ['quando', '#quando'], ['comecar', '#comecar'], ['final', '.s-final']];

async function capture(browser) {
  const shots = {};
  for (const [key, file] of Object.entries(pages)) {
    for (const [device, [width, height]] of Object.entries(sizes)) {
      const dir = path.join(out, 'screens', key); fs.mkdirSync(dir, { recursive: true });
      const context = await browser.newContext({ viewport: { width, height } });
      const page = await context.newPage();
      const cdp = await context.newCDPSession(page);
      await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-transparency', value: 'no-preference' }] });
      await page.goto(site + file);
      await page.waitForTimeout(3400); // the hero's finite entry, then silence
      const name = n => path.join(dir, `${n}-${device}.png`);
      await page.screenshot({ path: name('hero') });
      if (key !== 'atual') {
        for (const [n, selector] of sections) {
          await page.locator(selector).evaluate(el => scrollTo({ top: el.getBoundingClientRect().top + scrollY - 70, behavior: 'instant' }));
          await page.waitForTimeout(3000);
          await page.screenshot({ path: name(n) });
        }
      }
      // Every composition has played its entry: scroll through, then back to the top for the full page.
      const total = await page.evaluate(() => document.documentElement.scrollHeight);
      for (let y = 0; y < total; y += height * .7) { await page.evaluate(top => scrollTo({ top, behavior: 'instant' }), y); await page.waitForTimeout(350); }
      await page.waitForTimeout(3200);
      await page.evaluate(() => scrollTo({ top: 0, behavior: 'instant' })); await page.waitForTimeout(500);
      await page.screenshot({ path: name('full'), fullPage: true });
      shots[`${key}-${device}`] = total;
      await context.close();
    }
  }
  return shots;
}

// A sheet is an HTML page of labelled columns, rendered at the size of its content.
async function sheet(browser, file, title, columns, { width = 1440, imgWidth } = {}) {
  const html = `<!doctype html><meta charset="utf-8"><style>
    body{margin:0;padding:28px 32px 36px;background:#1c2024;color:#eef1f4;font:14px/1.4 'Segoe UI',system-ui,sans-serif}
    h1{margin:0 0 18px;font-size:19px;font-weight:600;letter-spacing:.01em}
    .row{display:flex;gap:24px;align-items:flex-start}
    .col{flex:0 0 auto}
    .col p{margin:0 0 8px;font-size:13px;font-weight:600;color:#c9d1d9}
    .col p span{font-weight:400;color:#9aa4ae}
    img{display:block;${imgWidth ? `width:${imgWidth}px;` : ''}height:auto;border-radius:3px;box-shadow:0 0 0 1px rgba(255,255,255,.08)}
    .stack img+img{margin-top:18px}
  </style><h1>${title}</h1><div class="row">${columns.map(col => `<div class="col"><p>${col.label}${col.note ? ` <span>${col.note}</span>` : ''}</p><div class="stack">${col.images.map(src => `<img src="${pathToFileURL(src).href}">`).join('')}</div></div>`).join('')}</div>`;
  const htmlFile = path.join(out, 'compare', file.replace(/\.png$/, '.html'));
  fs.writeFileSync(htmlFile, html);
  const context = await browser.newContext({ viewport: { width, height: 100 } });
  const page = await context.newPage();
  await page.goto(pathToFileURL(htmlFile).href);
  await page.waitForFunction(() => [...document.images].every(img => img.complete));
  await page.screenshot({ path: path.join(out, 'compare', file), fullPage: true });
  await context.close();
}

(async () => {
  const browser = await chromium.launch({ headless: true, ...(process.env.MRA_BROWSER_PATH ? { executablePath: process.env.MRA_BROWSER_PATH } : {}) });
  fs.mkdirSync(path.join(out, 'compare'), { recursive: true });
  const heights = await capture(browser);
  const img = (key, n, device) => path.join(out, 'screens', key, `${n}-${device}.png`);
  const px = (key, device) => `${heights[`${key}-${device}`]} px de altura`;
  // A | B, the first screen.
  await sheet(browser, 'ab-hero-desktop.png', 'Primeiro ecrã · 1440×900 · A | B', ['a', 'b'].map(k => ({ label: label[k], images: [img(k, 'hero', 'desktop')] })), { width: 1540, imgWidth: 720 });
  await sheet(browser, 'ab-hero-mobile.png', 'Primeiro ecrã · 390×844 · A | B', ['a', 'b'].map(k => ({ label: label[k], images: [img(k, 'hero', 'mobile')] })), { width: 900 });
  // A | B, section by section.
  await sheet(browser, 'ab-seccoes-desktop.png', 'Secções · 1440×900 · A | B — como funciona · quando pára · como começa · decisão final', ['a', 'b'].map(k => ({ label: label[k], images: sections.map(([n]) => img(k, n, 'desktop')) })), { width: 1540, imgWidth: 720 });
  await sheet(browser, 'ab-seccoes-mobile.png', 'Secções · 390×844 · A | B', ['a', 'b'].map(k => ({ label: label[k], images: sections.map(([n]) => img(k, n, 'mobile')) })), { width: 900 });
  // The whole page, A | B.
  await sheet(browser, 'ab-pagina-desktop.png', 'Página inteira · 1440 · A | B', ['a', 'b'].map(k => ({ label: label[k], note: px(k, 'desktop'), images: [img(k, 'full', 'desktop')] })), { width: 1300, imgWidth: 600 });
  await sheet(browser, 'ab-pagina-mobile.png', 'Página inteira · 390 · A | B', ['a', 'b'].map(k => ({ label: label[k], note: px(k, 'mobile'), images: [img(k, 'full', 'mobile')] })), { width: 900, imgWidth: 390 });
  // The simplification: the current homepage against both, at the same scale.
  await sheet(browser, 'atual-a-b-desktop.png', 'Simplificação · 1440, mesma escala · atual | A | B', ['atual', 'a', 'b'].map(k => ({ label: label[k], note: px(k, 'desktop'), images: [img(k, 'full', 'desktop')] })), { width: 1300, imgWidth: 390 });
  await sheet(browser, 'atual-a-b-mobile.png', 'Simplificação · 390, mesma escala · atual | A | B', ['atual', 'a', 'b'].map(k => ({ label: label[k], note: px(k, 'mobile'), images: [img(k, 'full', 'mobile')] })), { width: 900, imgWidth: 250 });
  fs.writeFileSync(path.join(out, 'compare', 'heights.json'), JSON.stringify(heights, null, 2));
  console.log(JSON.stringify(heights));
  await browser.close();
})().catch(error => { console.error(error); process.exitCode = 1; });
