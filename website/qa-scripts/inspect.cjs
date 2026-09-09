const { chromium } = require(process.env.MRA_PLAYWRIGHT_PATH || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const origin = process.env.MRA_PREVIEW_URL || 'http://127.0.0.1:4173';
// Os outputs continuam em website/qa/, que e ignorado. Este ficheiro mudou
// de pasta para ser versionado; o destino nao mudou.
const out = path.join(__dirname, '..', 'qa');
fs.mkdirSync(out, { recursive: true });

(async () => {
  const browser = await chromium.launch({ headless: true, executablePath: process.env.MRA_BROWSER_PATH || undefined });
  const errors = [];
  const external = [];
  const results = [];
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 1 });
    page.on('pageerror', error => errors.push(error.message));
    page.on('request', request => { if (!request.url().startsWith(origin)) external.push(request.url()); });
    page.on('response', response => { if (response.status() >= 400) errors.push(`${response.status()} ${response.url()}`); });
    await page.goto(origin, { waitUntil: 'networkidle' });
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(2100);
    await page.screenshot({ path: path.join(out, 'desktop-hero.png') });
    await page.screenshot({ path: path.join(out, 'desktop-full.png'), fullPage: true });
    assert.equal(await page.locator('#envelope-toggle').getAttribute('aria-pressed'), 'true');
    await page.locator('#envelope-toggle').click();
    assert.equal(await page.locator('#envelope-toggle').getAttribute('aria-pressed'), 'false');
    await page.locator('#envelope-toggle').click();
    results.push('Envelope opens and closes; state exposed to assistive technology.');

    await page.locator('#filter-toggle').click();
    await page.waitForTimeout(1200);
    assert.match(await page.locator('#filter-status').textContent(), /3 para an/);
    assert.equal(await page.locator('.is-filtered .relevant').count(), 3);
    assert.equal(await page.locator('.is-filtered .excluded').count(), 2);
    await page.locator('#processo').screenshot({ path: path.join(out, 'desktop-filter.png') });
    await page.locator('#filter-toggle').click();
    assert.equal(await page.locator('#filter-toggle').getAttribute('aria-pressed'), 'false');
    results.push('Filter example separates three relevant and two excluded messages; reset works.');

    await page.locator('#contexto').screenshot({ path: path.join(out, 'desktop-context.png') });
    await page.locator('#context-toggle').click();
    await page.waitForTimeout(1200);
    assert.equal(await page.locator('#context-result').isVisible(), true);
    assert.match(await page.locator('#context-result-copy').textContent(), /expedida/);
    await page.locator('#contexto').screenshot({ path: path.join(out, 'desktop-context-gathered.png') });
    await page.locator('#missing-data').check();
    await page.waitForTimeout(550);
    assert.match(await page.locator('#context-result-copy').textContent(), /precisa de verificar/);
    assert.match(await page.locator('#review-state').textContent(), /VERIFICA/);
    assert.equal((await page.locator('#draft-text').inputValue()).includes('j\u00e1 foi expedida'), false);
    await page.locator('#review-start').click();
    await page.locator('#review-checked').check();
    await page.locator('#review-confirm').click();
    assert.match(await page.locator('#review-finished').textContent(), /trata da resposta/);
    await page.locator('#context-toggle').click();
    assert.equal(await page.locator('#context-result').isVisible(), false);
    await page.locator('#missing-data').uncheck();
    assert.match(await page.locator('#draft-text').inputValue(), /expedida/);
    assert.equal(await page.locator('#review-start').isVisible(), true);
    // Rapid toggle must not allow a stale timer to reveal a result after reset.
    await page.locator('#context-toggle').click();
    await page.locator('#context-toggle').click();
    await page.waitForTimeout(550);
    assert.equal(await page.locator('#context-result').isVisible(), false);
    results.push('Context generation, missing-data handoff and rapid reset behave correctly.');

    await page.locator('#revisao').screenshot({ path: path.join(out, 'desktop-review.png') });
    assert.equal(await page.locator('#draft-text').evaluate(el => el.readOnly), true);
    await page.locator('#review-start').click();
    assert.equal(await page.locator('#review-confirm').isDisabled(), true);
    await page.locator('#draft-text').fill('Texto revisto neste exemplo ficticio.');
    await page.locator('#review-checked').check();
    assert.equal(await page.locator('#review-confirm').isEnabled(), true);
    await page.locator('#draft-text').fill('Texto alterado depois da confirmacao.');
    assert.equal(await page.locator('#review-confirm').isDisabled(), true);
    await page.locator('#review-checked').check();
    await page.locator('#review-confirm').click();
    assert.equal(await page.locator('#draft-text').evaluate(el => el.readOnly), true);
    assert.equal(await page.locator('#review-finished').isVisible(), true);
    await page.locator('#review-reset').click();
    assert.match(await page.locator('#draft-text').inputValue(), /#1042/);
    results.push('Human confirmation required; editing invalidates prior confirmation; reset restores fictitious draft.');

    assert.equal(await page.locator('#hours').textContent(), '22');
    await page.locator('#custos').screenshot({ path: path.join(out, 'desktop-roi.png') });
    for (const [id, value] of [['emails', '100'], ['days', '31'], ['minutes', '10']]) {
      await page.locator('#' + id).fill(value);
    }
    assert.equal(await page.locator('#hours').textContent(), '516,7');
    await page.screenshot({ path: path.join(out, 'desktop-roi-max.png') });
    await page.locator('#emails').fill('0');
    assert.equal(await page.locator('#hours').textContent(), '0');
    await page.locator('#roi-reset').click();
    assert.equal(await page.locator('#hours').textContent(), '22');
    results.push('ROI default, maximum, zero and reset match the input arithmetic.');

    for (const summary of await page.locator('.questions summary').all()) {
      await summary.click();
      assert.equal(await summary.evaluate(el => el.parentElement.open), true);
      await summary.click();
    }
    const pdf = await page.request.get(origin + '/assets/documents/mail-reply-assistant.pdf');
    assert.equal(pdf.status(), 200);
    assert.ok((await pdf.body()).subarray(0, 4).toString() === '%PDF');
    results.push('All FAQ items expand; the actual factual PDF is served locally.');

    const layouts = [];
    for (const width of [320, 375, 390, 768, 1024, 1440, 1920]) {
      await page.setViewportSize({ width, height: 1000 });
      await page.waitForTimeout(100);
      const overflow = await page.evaluate(() => ({ width: innerWidth, scroll: document.documentElement.scrollWidth,
        elements: [...document.querySelectorAll('body *')].filter(el => {
          const r = el.getBoundingClientRect();
          return r.width && r.right > innerWidth + 2 && getComputedStyle(el).position !== 'absolute';
        }).map(el => ({ tag: el.tagName, class: el.className, right: Math.round(el.getBoundingClientRect().right) })) }));
      layouts.push({ width, ...overflow });
    }
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(origin, { waitUntil: 'networkidle' });
    await page.waitForTimeout(2100);
    await page.screenshot({ path: path.join(out, 'mobile-hero.png') });
    await page.screenshot({ path: path.join(out, 'mobile-full.png'), fullPage: true });
    for (const id of ['processo', 'contexto', 'revisao', 'custos']) {
      await page.locator('#' + id).screenshot({ path: path.join(out, 'mobile-' + id + '.png') });
    }

    const accessible = await browser.newPage({ viewport: { width: 390, height: 844 }, reducedMotion: 'reduce' });
    await accessible.goto(origin, { waitUntil: 'networkidle' });
    assert.equal(await accessible.locator('#envelope-toggle').getAttribute('aria-pressed'), 'true');
    const motion = await accessible.locator('.envelope').evaluate(el => getComputedStyle(el).transitionDuration);
    assert.equal(motion, '0s');
    await accessible.keyboard.press('Tab');
    assert.equal(await accessible.evaluate(() => document.activeElement.className), 'skip-link');
    await accessible.keyboard.press('Enter');
    await accessible.locator('#context-toggle').click();
    assert.equal(await accessible.locator('#context-result').isVisible(), true);
    results.push('Reduced motion removes transitions; keyboard skip link works; context result appears without motion.');
    const storage = await page.evaluate(() => ({ local: localStorage.length, session: sessionStorage.length, cookie: document.cookie }));
    assert.deepEqual(storage, { local: 0, session: 0, cookie: '' });
    assert.deepEqual(errors, []);
    assert.deepEqual(external, []);
    const report = { results, layouts, errors, externalRequests: external, storage };
    fs.writeFileSync(path.join(out, 'report.json'), JSON.stringify(report, null, 2));
    console.log(JSON.stringify(report, null, 2));
    assert.ok(layouts.every(x => x.scroll <= x.width), 'Horizontal overflow; see report.json');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
