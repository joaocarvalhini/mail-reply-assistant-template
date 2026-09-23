/* V3 browser evidence; shares the existing harness environment, not a runtime dependency. */
const { chromium } = require(process.env.MRA_PLAYWRIGHT_PATH || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const base = process.env.MRA_DIRECTION_URL || 'http://127.0.0.1:4173/dist/v3.html';
const output = path.resolve(process.env.MRA_QA_OUTPUT || path.join(__dirname, '../qa/v3-direction'));
fs.mkdirSync(output, { recursive: true });
const report = { viewports: [], checks: [], errors: [], externalRequests: [] };
const viewports = [[1920,1080],[1600,900],[1440,900],[1280,900],[1100,900],[1024,900],[900,900],
  [1920,720],[1440,650],[1024,720],[900,720],
  [899,900],[800,900],[768,1024],[620,900],[390,844],[375,812],[360,800],[320,780],[390,650]];

(async () => {
  const browser = process.env.MRA_CDP_URL
    ? await chromium.connectOverCDP(process.env.MRA_CDP_URL)
    : await chromium.launch({ headless: true, ...(process.env.MRA_BROWSER_PATH ? { executablePath: process.env.MRA_BROWSER_PATH } : {}) });
  const contexts = [];
  const context = await browser.newContext({ deviceScaleFactor: 1 }); contexts.push(context);
  await context.route('**/api/**', route => {
    report.errors.push('Unmocked API: ' + route.request().url()); return route.abort();
  });
  const page = await context.newPage();
  const requests = [];
  page.on('pageerror', error => report.errors.push(error.message));
  page.on('console', message => { if (message.type() === 'error') report.errors.push(message.text()); });
  page.on('response', response => { if (response.status() >= 400) report.errors.push(`${response.status()}: ${response.url()}`); });
  page.on('request', request => {
    requests.push(request.url());
    if (new URL(request.url()).origin !== new URL(base).origin) report.externalRequests.push(request.url());
  });
  async function shot(name, fullPage = false) { await page.screenshot({ path: path.join(output, name + '.png'), fullPage }); }
  async function overflow() {
    const result = await page.evaluate(() => ({ viewport: innerWidth, document: document.documentElement.scrollWidth }));
    assert.ok(result.document <= result.viewport, JSON.stringify(result));
  }
  // «O Caso» plays once, when it is on screen. «waiting» is only a resting state
  // while the case has not been reached; on screen, wait for the finished entry.
  async function settle() {
    await page.evaluate(() => document.fonts.ready);
    await page.waitForFunction(() => {
      const figure = document.querySelector('#caso'), state = figure.dataset.caseState;
      if (state === 'ready') return true;
      return state === 'waiting' && figure.querySelector('.caso-painel').getBoundingClientRect().top > innerHeight * .88;
    });
  }
  async function scrollTo(selector) {
    await page.locator(selector).evaluate(element => window.scrollTo({ top: element.getBoundingClientRect().top + scrollY - document.querySelector('.site-header').offsetHeight - 16, behavior: 'instant' }));
    await page.waitForTimeout(120);
  }
  async function scrollSettled() {
    // Native focus scrolling can still be running when Playwright focus() returns.
    // Finish it before activating a second, competing smooth anchor scroll.
    await page.evaluate(() => new Promise(resolve => {
      let previous = scrollY, stable = 0;
      function sample() {
        stable = scrollY === previous ? stable + 1 : 0;
        previous = scrollY;
        if (stable >= 4) resolve(); else requestAnimationFrame(sample);
      }
      requestAnimationFrame(sample);
    }));
  }
  // Every visible text of the case is whole, unobscured and at least 12px, in two
  // passes (top and bottom of the case) because phones need a scroll to see it all.
  async function caseLegibility() {
    await scrollTo('#caso');
    await page.waitForFunction(() => document.querySelector('#caso').dataset.caseState === 'ready');
    await page.evaluate(() => Promise.all(document.getAnimations().map(animation => animation.finished.catch(() => {}))));
    const inspect = () => page.evaluate(() => {
      const problems = [];
      const header = document.querySelector('.site-header').getBoundingClientRect().bottom;
      const walker = document.createTreeWalker(document.querySelector('#caso'), NodeFilter.SHOW_TEXT);
      while (walker.nextNode()) {
        const node = walker.currentNode, element = node.parentElement, label = node.textContent.trim().slice(0, 24);
        if (!label || element.closest('.sr-only') || !element.getClientRects().length) continue;
        if (!element.closest('[aria-hidden="true"]') && parseFloat(getComputedStyle(element).fontSize) < 12) problems.push('small: ' + label);
        const range = document.createRange(); range.selectNodeContents(node);
        for (const rect of range.getClientRects()) {
          if (!rect.width || !rect.height) continue;
          if (rect.left < -.5 || rect.right > innerWidth + .5) problems.push('clipped: ' + label);
          if (rect.top < header || rect.bottom > innerHeight) continue;
          const hit = document.elementFromPoint((rect.left + rect.right) / 2, (rect.top + rect.bottom) / 2);
          if (!hit || !(element.contains(hit) || hit.contains(element))) problems.push('covered: ' + label);
        }
      }
      return problems;
    });
    const top = await inspect();
    await page.locator('#caso').evaluate(element => window.scrollTo({ top: element.getBoundingClientRect().bottom + scrollY - innerHeight + 8, behavior: 'instant' }));
    await page.waitForTimeout(80);
    const bottom = await inspect();
    assert.deepEqual([...top, ...bottom], [], 'Case text is whole, unobscured and >=12px');
  }
  try {
    for (const [width, height] of viewports) {
      const key = `${width}x${height}`, before = requests.length;
      await page.setViewportSize({ width, height }); await page.goto(base);
      await page.evaluate(() => scrollTo({ top: 0, behavior: 'instant' })); await settle();
      await overflow();
      const hero = await page.locator('#caso').evaluate(element => ({ ...element.dataset, motion: document.documentElement.dataset.caseMotion }));
      const cta = await page.locator('.hero-actions [data-lead-open]:visible').boundingBox();
      const resources = await page.evaluate(() => {
        const all = performance.getEntriesByType('resource');
        return {
          count: all.length,
          decodedBytes: all.reduce((sum, resource) => sum + resource.decodedBodySize, 0),
          javascriptBytes: all.filter(resource => /\.js(?:$|\?)/.test(resource.name)).reduce((sum, resource) => sum + resource.decodedBodySize, 0),
          fontBytes: all.filter(resource => /\.woff2(?:$|\?)/.test(resource.name)).reduce((sum, resource) => sum + resource.decodedBodySize, 0),
        };
      });
      assert.ok(cta.y + cta.height <= height, 'Hero CTA above the fold: ' + key);
      assert.ok(!requests.slice(before).some(url => url.includes('/vendor/three')), 'No Three.js on V3: ' + key);
      assert.ok(resources.javascriptBytes < 120000, 'JavaScript budget: ' + JSON.stringify(resources));
      await shot('hero-' + key); await shot('full-' + key, true);
      const targets = await page.locator('.site-header a:visible, .site-header button:visible, .hero-actions a:visible, .hero-actions button:visible').evaluateAll(elements => elements.map(el => ({ text: el.textContent, height: el.getBoundingClientRect().height })));
      assert.ok(targets.every(target => target.height >= 44), 'Header/Hero targets >=44px: ' + JSON.stringify(targets));
      await caseLegibility(); await shot('case-' + key);
      await scrollTo('.signature'); await overflow(); await shot('signature-' + key);
      assert.ok(await page.locator('.site-header').evaluate(el => Math.abs(el.getBoundingClientRect().top) < 1 && el.classList.contains('is-scrolled')), 'Header remains sticky with scroll separation');
      await scrollTo('.store-tabs'); await shot('store-a-' + key);
      const common = await page.locator('.common-question').innerText();
      for (const id of ['b', 'c', 'a']) {
        await page.locator('#store-' + id).click();
        assert.equal(await page.locator('#store-' + id).getAttribute('aria-selected'), 'true');
        assert.equal(await page.locator('.common-question').innerText(), common, 'Input stays constant');
        const text = await page.locator('#operation-panel').innerText();
        if (id === 'a') { assert.match(text, /30 dias/); assert.match(text, /a cargo da nossa loja/); }
        if (id === 'b') { assert.match(text, /14 dias/); assert.match(text, /ficam a seu cargo/); }
        if (id === 'c') { assert.match(text, /Decisão da equipa/); assert.match(text, /Resposta de retenção preparada/i); assert.match(text, /por decidir/); }
        await page.evaluate(() => Promise.all(document.getAnimations().map(animation => animation.finished.catch(() => {}))));
        await overflow();
        const preparation = await page.evaluate(() => {
          const attachment = document.querySelector('.operation-attachment').getBoundingClientRect();
          const excerpt = document.querySelector('.draft-excerpt blockquote');
          const range = document.createRange(); range.selectNodeContents(excerpt);
          return {
            attachment: attachment.toJSON(), excerpt: excerpt.getBoundingClientRect().toJSON(),
            obscured: [...range.getClientRects()].some(rect => rect.left < attachment.right && rect.right > attachment.left && rect.top < attachment.bottom && rect.bottom > attachment.top),
          };
        });
        assert.equal(preparation.obscured, false, 'Applied rule must not obscure the reply: ' + id + ' / ' + key);
        if (id === 'a') assert.ok(preparation.attachment.bottom < preparation.excerpt.top, 'Store A attaches the included condition above the draft');
        if (id === 'b') assert.ok(preparation.attachment.top > preparation.excerpt.bottom, 'Store B separates the customer cost beneath the draft');
        if (id === 'c') assert.match(await page.locator('.operation-attachment').innerText(), /Análise humana/);
        if (id !== 'a') await shot('store-' + id + '-' + key);
      }
      // Touch-safe controls and keyboard tabs do not need hover or drag.
      await page.locator('#store-a').focus(); await page.keyboard.press('ArrowRight');
      assert.equal(await page.locator('#store-b').getAttribute('aria-selected'), 'true');
      await page.keyboard.press('End'); assert.equal(await page.locator('#store-c').getAttribute('aria-selected'), 'true');
      await page.keyboard.press('Home'); assert.equal(await page.locator('#store-a').getAttribute('aria-selected'), 'true');
      await page.keyboard.press('Tab'); assert.equal(await page.evaluate(() => document.activeElement.id), 'operation-panel');
      await shot('keyboard-' + key);
      await page.evaluate(() => scrollTo({ top: document.body.scrollHeight, behavior: 'instant' })); await overflow();
      await page.locator('.header-cta').click();
      assert.ok(await page.locator('#lead-dialog').isVisible());
      await page.waitForFunction(() => document.querySelector('#lead-form').dataset.enhanced === 'true');
      await shot('evaluation-' + key);
      await page.keyboard.press('Escape'); assert.ok(!(await page.locator('#lead-dialog').isVisible()));
      assert.ok(await page.locator('.header-cta').evaluate(element => element === document.activeElement));
      const exampleLink = page.locator('.hero-actions .text-link:visible');
      await exampleLink.focus(); await scrollSettled(); await page.keyboard.press('Enter');
      await page.waitForFunction(() => Math.abs(document.querySelector('.signature').getBoundingClientRect().top - document.querySelector('.site-header').offsetHeight - 16) < 3);
      await scrollSettled();
      await page.locator('.wordmark').focus(); await scrollSettled(); await page.keyboard.press('Enter');
      await page.waitForFunction(() => scrollY === 0 && !document.querySelector('.site-header').classList.contains('is-scrolled'));
      const heroButton = page.locator('.hero-actions [data-lead-open]:visible');
      await heroButton.hover(); await heroButton.focus();
      assert.ok(await heroButton.evaluate(el => {
        const box = el.getBoundingClientRect();
        return box.top >= document.querySelector('.site-header').getBoundingClientRect().bottom && box.bottom <= innerHeight && getComputedStyle(el).outlineStyle !== 'none';
      }), 'Hero keyboard focus is visible below the sticky header');
      await shot('focus-' + key);
      await page.keyboard.press('Enter'); assert.ok(await page.locator('#lead-dialog').isVisible());
      await page.keyboard.press('Escape');
      assert.ok(await heroButton.evaluate(el => el === document.activeElement));
      report.viewports.push({ width, height, hero, cta, resources, passed: true });
      console.log('V3 viewport passed: ' + key);
    }

    report.checks.push('Case text whole, unobscured and >=12px; no Three.js and JavaScript under budget at every viewport');
    report.checks.push('Distinct operational attachments in A/B/C; reply remains unobscured in all viewports');
    report.checks.push('Sticky header, anchors, visible keyboard focus, Hero/header dialog open and return focus; targets >=44px');
    // Entry: no flash of the final state, readable intermediate states, then stillness.
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.addInitScript(() => {
      window.caseFrames = [];
      function sample() {
        const figure = document.querySelector('#caso'), draft = document.querySelector('.caso-rascunho');
        if (figure && draft) window.caseFrames.push({ t: performance.now(), state: figure.dataset.caseState, motion: document.documentElement.dataset.caseMotion, draft: getComputedStyle(draft).opacity });
        if (!window.stopCaseFrames) requestAnimationFrame(sample);
      }
      requestAnimationFrame(sample);
    });
    await page.goto(base);
    await page.waitForFunction(() => ['reading', 'context', 'rule', 'draft'].includes(document.querySelector('#caso').dataset.caseState));
    await shot('entry-start'); await page.waitForTimeout(900); await shot('entry-middle'); await settle(); await shot('entry-end');
    const frames = await page.evaluate(() => { window.stopCaseFrames = true; return window.caseFrames; });
    assert.equal(frames[0].draft, '0', 'No flash of the prepared draft before the entry');
    assert.ok(new Set(frames.map(frame => frame.state).filter(state => !['ready', 'waiting'].includes(state))).size >= 3, 'Intermediate case states');
    assert.equal(frames.at(-1).state, 'ready');
    assert.equal(await page.evaluate(() => document.getAnimations().filter(animation => animation.playState === 'running').length), 0, 'The case is still after its entry');
    fs.writeFileSync(path.join(output, 'motion-frames.json'), JSON.stringify(frames, null, 2));
    await scrollTo('.store-tabs'); await page.locator('#store-b').click(); await page.waitForTimeout(75); await shot('store-change-middle');
    report.checks.push('Case entry without flash, intermediate states, no animation at rest, tab transition');

    // Resize and change the accessibility setting live.
    await page.evaluate(() => scrollTo({ top: 0, behavior: 'instant' }));
    await page.setViewportSize({ width: 390, height: 844 }); await overflow();
    await page.setViewportSize({ width: 1440, height: 900 }); await overflow();
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await shot('reduced-desktop'); await scrollTo('.store-tabs'); await page.locator('#store-c').click();
    assert.equal(await page.evaluate(() => document.getAnimations().filter(animation => animation.playState === 'running').length), 0);
    await shot('reduced-decision');
    for (const [width, height] of viewports) {
      await page.setViewportSize({ width, height });
      const start = requests.length; await page.goto(base); await page.waitForTimeout(150);
      await page.evaluate(() => scrollTo({ top: 0, behavior: 'instant' }));
      assert.ok(!requests.slice(start).some(url => url.includes('/vendor/three')));
      assert.equal(await page.locator('#caso').getAttribute('data-case-state'), 'ready', 'Reduced motion shows the final case at once');
      await overflow(); await shot('reduced-hero-' + width + 'x' + height);
      await caseLegibility(); await shot('reduced-case-' + width + 'x' + height);
      assert.equal(await page.evaluate(() => document.getAnimations().filter(animation => animation.playState === 'running').length), 0);
    }
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    report.checks.push('Live resize, reduced motion at desktop/mobile: complete static case, no animation, no Three.js');

    await page.locator('.hero-actions .text-link:visible').click();
    await page.waitForFunction(() => Math.abs(document.querySelector('.signature').getBoundingClientRect().top - document.querySelector('.site-header').offsetHeight - 16) < 3);
    report.checks.push('Hero anchor reaches the signature experience');

    // Existing evaluation controller: verify a mocked, explicitly submitted request.
    await page.locator('.header-cta').click();
    await page.locator('#lead-name').fill('Teste V3');
    await page.locator('#lead-email').fill('teste@example.com');
    await page.locator('#lead-website').fill('https://example.com');
    let payload;
    await page.route('**/api/lead', async route => {
      payload = route.request().postDataJSON();
      await route.fulfill({ status: 202, contentType: 'application/json', body: JSON.stringify({ accepted: true, id: 'v3-qa' }) });
    });
    await page.locator('#lead-submit').click();
    await page.waitForFunction(() => document.querySelector('#lead-status').textContent === 'Pedido recebido.');
    assert.equal(payload.email, 'teste@example.com');
    await page.keyboard.press('Escape'); report.checks.push('Existing lead flow, mocked 202, no real submission');

    // Independent contexts: a failed case module, a dense screen and no JavaScript keep the explanation.
    const fallback = await browser.newContext({ viewport: { width: 1440, height: 900 } }); contexts.push(fallback);
    const fallbackPage = await fallback.newPage();
    await fallbackPage.route('**/direction/case.js', route => route.abort());
    await fallbackPage.goto(base);
    await fallbackPage.waitForFunction(() => document.documentElement.dataset.caseMotion === 'final', null, { timeout: 3500 });
    assert.equal(await fallbackPage.locator('.caso-rascunho').evaluate(el => getComputedStyle(el).opacity), '1', 'Failed module shows the complete case');
    await fallbackPage.locator('#store-c').click();
    assert.match(await fallbackPage.locator('.prepared-sheet').innerText(), /Decisão da equipa/);
    await fallbackPage.screenshot({ path: path.join(output, 'module-fallback.png'), fullPage: true });
    const highDpr = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 }); contexts.push(highDpr);
    const highDprPage = await highDpr.newPage(); await highDprPage.goto(base);
    await highDprPage.waitForFunction(() => document.querySelector('#caso').dataset.caseState === 'ready');
    await highDprPage.screenshot({ path: path.join(output, 'hero-dpr-2.png') });
    const nojs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 390, height: 844 } }); contexts.push(nojs);
    const nojsPage = await nojs.newPage(); await nojsPage.goto(base);
    const title = await nojsPage.locator('#hero-title').innerText();
    assert.match(title, /dados/); assert.match(title, /regras/);
    const caseText = await nojsPage.locator('#caso').innerText();
    assert.match(caseText, /12 out\./); assert.match(caseText, /Pronto para revisão/);
    assert.match(await nojsPage.locator('#operation-panel').innerText(), /30 dias/);
    await nojsPage.screenshot({ path: path.join(output, 'no-javascript.png'), fullPage: true });
    report.checks.push('Failed case module, DPR 2 capture, prerendered no-JS content');
    const touch = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }); contexts.push(touch);
    const touchPage = await touch.newPage(); await touchPage.goto(base);
    await touchPage.locator('#store-c').tap();
    assert.match(await touchPage.locator('.prepared-sheet').innerText(), /Decisão da equipa/);
    await touchPage.screenshot({ path: path.join(output, 'touch-decision.png') });
    report.checks.push('Mobile touch selection without hover or drag');
    assert.deepEqual(report.errors, []); assert.deepEqual(report.externalRequests, []);
    report.passed = true; console.log('V3 browser QA passed. Evidence: ' + output);
  } catch (error) {
    report.failure = { message: error.message, state: await page.evaluate(() => ({ y: scrollY, hash: location.hash, focus: document.activeElement.tagName, header: document.querySelector('.site-header')?.className })).catch(() => null) };
    await shot('failure').catch(() => {});
    throw error;
  } finally {
    fs.writeFileSync(path.join(output, 'report.json'), JSON.stringify(report, null, 2));
    for (const context of contexts) await context.close();
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
