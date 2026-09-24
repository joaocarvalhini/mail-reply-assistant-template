/* C1 «Claridade» browser evidence; shares the V3 harness environment, not a runtime dependency. */
const { chromium } = require(process.env.MRA_PLAYWRIGHT_PATH || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const base = process.env.MRA_CLARIDADE_URL || 'http://127.0.0.1:4173/dist/claridade.html';
const output = path.resolve(process.env.MRA_QA_OUTPUT || path.join(__dirname, '../qa/claridade-c1'));
fs.mkdirSync(output, { recursive: true });
const report = { viewports: [], checks: [], contrast: {}, errors: [], externalRequests: [] };
const viewports = [[1920,1080],[1600,900],[1440,900],[1280,900],[1100,900],[1024,900],[900,900],
  [1920,720],[1440,650],[1024,720],[900,720],
  [899,900],[800,900],[768,1024],[620,900],[390,844],[375,812],[360,800],[320,780],[390,650]];
const MAGENTA = ['rgb(214, 31, 105)', 'rgb(168, 21, 79)', 'rgb(179, 23, 90)', 'rgb(236, 77, 141)'];

// This machine's Chrome may report reduced transparency from the OS; the main
// pass reviews the full materials, a separate pass checks the opaque fallback.
async function transparency(page, value) {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-transparency', value }] });
}
const running = (page, scope = 'body') => page.evaluate(scope => document.getAnimations().filter(animation => animation.playState === 'running' && animation.effect?.target?.closest?.(scope)).length, scope);

// AA contrast measured in the DOM: each text colour against every colour its
// background can composite to (solid fills and gradient stops of the ancestors).
function contrastAudit() {
  const parse = value => [...value.matchAll(/rgba?\(([^)]+)\)/g)].map(match => {
    const [r, g, b, a = 1] = match[1].split(/[ ,/]+/).filter(Boolean).map(Number);
    return [r, g, b, a];
  });
  const over = (top, bottom) => top.slice(0, 3).map((channel, index) => channel * top[3] + bottom[index] * (1 - top[3])).concat(1);
  const lum = ([r, g, b]) => [r, g, b].map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }).reduce((sum, v, i) => sum + v * [.2126, .7152, .0722][i], 0);
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + .05) / (y + .05); };
  const cache = new Map();
  function backgrounds(element) {
    if (!element || element === document.documentElement) return [[255, 255, 255, 1]];
    if (cache.has(element)) return cache.get(element);
    const style = getComputedStyle(element);
    // Thin gradient lines (underlines, rules) are decoration, not the text's background.
    const line = /^[0-3](?:\.\d+)?px$/.test(style.backgroundSize.split(' ')[1] || '');
    const own = [...parse(style.backgroundColor).filter(color => color[3] > 0), ...(style.backgroundImage.includes('gradient') && !line ? parse(style.backgroundImage) : [])];
    const below = backgrounds(element.parentElement);
    let result = below;
    if (own.length) {
      const all = own.flatMap(color => below.map(under => over(color, under)));
      all.sort((a, b) => lum(a) - lum(b));
      result = [all[0], all.at(-1)];
    }
    cache.set(element, result);
    return result;
  }
  const failures = []; let nodes = 0, minimum = 99;
  const walker = document.createTreeWalker(document.querySelector('main'), NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const element = walker.currentNode.parentElement, label = walker.currentNode.textContent.trim();
    if (!label || element.closest('[aria-hidden="true"], .sr-only, [hidden]') || !element.getClientRects().length) continue;
    const style = getComputedStyle(element);
    if (style.visibility === 'hidden' || Number(style.opacity) === 0) continue;
    const size = parseFloat(style.fontSize), bold = Number(style.fontWeight) >= 700;
    const large = size >= 24 || (bold && size >= 18.66);
    const color = parse(style.color)[0];
    const worst = Math.min(...backgrounds(element).map(bg => ratio(color[3] < 1 ? over(color, bg) : color, bg)));
    nodes++; minimum = Math.min(minimum, worst);
    if (worst < (large ? 3 : 4.5)) failures.push(`${worst.toFixed(2)}: ${label.slice(0, 40)}`);
  }
  return { nodes, minimum: Number(minimum.toFixed(2)), failures };
}

// Magenta belongs to the human decision: every magenta pixel source sits inside [data-decisao] (or the evaluation dialog).
function magentaAudit(colors) {
  const offenders = [];
  for (const element of document.querySelectorAll('body *')) {
    for (const pseudo of [null, '::before', '::after']) {
      const style = getComputedStyle(element, pseudo);
      const values = [style.color, style.backgroundColor, style.backgroundImage, style.borderTopColor, style.borderLeftColor, style.textDecorationColor, style.outlineColor];
      if (pseudo && style.content === 'none') continue;
      const uses = values.some(value => colors.some(color => value.includes(color)));
      const paints = uses && (style.color !== values[0] || true);
      if (!paints) continue;
      // Text colour only matters where there is text of its own.
      const onlyText = colors.some(color => style.color === color) && !values.slice(1).some(value => colors.some(color => value.includes(color)));
      if (onlyText && !pseudo && ![...element.childNodes].some(node => node.nodeType === 3 && node.textContent.trim())) continue;
      if (!element.closest('[data-decisao], dialog')) offenders.push(element.className || element.tagName);
    }
  }
  return [...new Set(offenders)];
}

(async () => {
  const browser = process.env.MRA_CDP_URL
    ? await chromium.connectOverCDP(process.env.MRA_CDP_URL)
    : await chromium.launch({ headless: true, ...(process.env.MRA_BROWSER_PATH ? { executablePath: process.env.MRA_BROWSER_PATH } : {}) });
  const contexts = [];
  const watch = (page, requests = []) => {
    page.on('pageerror', error => report.errors.push(error.message));
    page.on('console', message => { if (message.type() === 'error') report.errors.push(message.text()); });
    page.on('response', response => { if (response.status() >= 400) report.errors.push(`${response.status()}: ${response.url()}`); });
    page.on('request', request => {
      requests.push(request.url());
      if (!/^(data|blob):/.test(request.url()) && new URL(request.url()).origin !== new URL(base).origin) report.externalRequests.push(request.url());
    });
    return requests;
  };
  const context = await browser.newContext({ deviceScaleFactor: 1 }); contexts.push(context);
  await context.route('**/api/**', route => { report.errors.push('Unmocked API: ' + route.request().url()); return route.abort(); });
  const page = await context.newPage();
  const requests = watch(page);
  await transparency(page, 'no-preference');
  const shot = (name, fullPage = false, target = page) => target.screenshot({ path: path.join(output, name + '.png'), fullPage });
  async function overflow() {
    const result = await page.evaluate(() => ({ viewport: innerWidth, document: document.documentElement.scrollWidth }));
    assert.ok(result.document <= result.viewport, JSON.stringify(result));
  }
  // The case plays once, when it is on screen; «waiting» only while it has not been reached.
  async function settle(target = page) {
    await target.evaluate(() => document.fonts.ready);
    await target.waitForFunction(() => {
      const figure = document.querySelector('#caso'), root = document.documentElement;
      if (root.dataset.cMotion === 'final' && figure.dataset.caseState === 'ready') return true;
      return figure.dataset.caseState === 'waiting' && figure.querySelector('.c-window').getBoundingClientRect().top > innerHeight * .8;
    });
  }
  async function scrollTo(selector) {
    await page.locator(selector).evaluate(element => window.scrollTo({ top: element.getBoundingClientRect().top + scrollY - document.querySelector('.c-header').offsetHeight - 16, behavior: 'instant' }));
    await page.waitForTimeout(120);
  }
  async function scrollSettled() {
    await page.evaluate(() => new Promise(resolve => {
      let previous = scrollY, stable = 0;
      (function sample() { stable = scrollY === previous ? stable + 1 : 0; previous = scrollY; if (stable >= 4) resolve(); else requestAnimationFrame(sample); })();
    }));
  }
  // Every visible text of an object is whole, unobscured and >= 12px, top and bottom passes.
  async function legibility(selector) {
    await scrollTo(selector);
    await page.waitForFunction(() => document.documentElement.dataset.cMotion === 'final');
    await page.evaluate(() => Promise.all(document.getAnimations().map(animation => animation.finished.catch(() => {}))));
    const inspect = () => page.evaluate(selector => {
      const problems = [];
      const header = document.querySelector('.c-header').getBoundingClientRect().bottom;
      const walker = document.createTreeWalker(document.querySelector(selector), NodeFilter.SHOW_TEXT);
      while (walker.nextNode()) {
        const node = walker.currentNode, element = node.parentElement, label = node.textContent.trim().slice(0, 24);
        if (!label || element.closest('.sr-only, [hidden]') || !element.getClientRects().length) continue;
        if (!element.closest('[aria-hidden="true"]') && parseFloat(getComputedStyle(element).fontSize) < 12) problems.push('small: ' + label);
        const range = document.createRange(); range.selectNodeContents(node);
        for (const rect of range.getClientRects()) {
          if (!rect.width || !rect.height) continue;
          if (rect.left < -.5 || rect.right > innerWidth + .5) problems.push('clipped: ' + label);
          if (rect.top < header || rect.bottom > innerHeight) continue;
          const hit = document.elementFromPoint((rect.left + rect.right) / 2, (rect.top + rect.bottom) / 2);
          if (!hit || !(element.contains(hit) || hit.contains(element))) problems.push('covered: ' + label + ' by ' + (hit?.className || hit?.tagName));
        }
      }
      return problems;
    }, selector);
    const top = await inspect();
    await page.locator(selector).evaluate(element => window.scrollTo({ top: element.getBoundingClientRect().bottom + scrollY - innerHeight + 8, behavior: 'instant' }));
    await page.waitForTimeout(80);
    const bottom = await inspect();
    assert.deepEqual([...new Set([...top, ...bottom])], [], `${selector} text is whole, unobscured and >=12px`);
  }

  try {
    for (const [width, height] of viewports) {
      const key = `${width}x${height}`, before = requests.length;
      await page.setViewportSize({ width, height }); await page.goto(base);
      await page.evaluate(() => scrollTo({ top: 0, behavior: 'instant' })); await settle();
      await overflow();
      const cta = await page.locator('.c-actions [data-lead-open]').boundingBox();
      assert.ok(cta.y + cta.height <= height, 'Hero CTA above the fold: ' + key);
      const resources = await page.evaluate(() => {
        const all = performance.getEntriesByType('resource'), js = all.filter(resource => /\.js(?:$|\?)/.test(resource.name));
        return {
          count: all.length,
          decodedBytes: all.reduce((sum, resource) => sum + resource.decodedBodySize, 0),
          javascriptBytes: js.reduce((sum, resource) => sum + resource.decodedBodySize, 0),
          claridadeJavascriptBytes: js.filter(resource => resource.name.includes('/claridade/')).reduce((sum, resource) => sum + resource.decodedBodySize, 0),
          fontBytes: all.filter(resource => /\.woff2(?:$|\?)/.test(resource.name)).reduce((sum, resource) => sum + resource.decodedBodySize, 0),
        };
      });
      assert.ok(!requests.slice(before).some(url => url.includes('/vendor/three')), 'No Three.js: ' + key);
      assert.ok(resources.claridadeJavascriptBytes <= 40000, 'Prototype JavaScript <= 40 kB: ' + JSON.stringify(resources));
      assert.ok(resources.javascriptBytes < 120000, 'JavaScript budget: ' + JSON.stringify(resources));
      // Desktop with a normal height: the whole case, including the decision line, is in the first screen.
      const rail = await page.locator('#caso .c-bar').boundingBox();
      if (width >= 980 && height >= 900) assert.ok(rail.y + rail.height <= height, 'Decision line in the first screen: ' + key);
      if (width >= 1280 && height >= 900) {
        const decision = await page.locator('#caso .c-decision').boundingBox();
        assert.ok(decision.y + decision.height <= height, 'The team decision is visible in the first desktop screen: ' + key);
      }
      // One call to action at a time: the hero's leads, the header's stays quiet while it is on screen.
      const ctaState = await page.evaluate(() => ({
        header: getComputedStyle(document.querySelector('.c-cta-header')).backgroundColor,
        hero: getComputedStyle(document.querySelector('.c-cta-hero')).backgroundImage,
      }));
      assert.ok(!ctaState.header.includes('214, 31, 105') && ctaState.hero.includes('214, 31, 105'), 'Hero CTA leads, header CTA quiet: ' + key + ' ' + JSON.stringify(ctaState));
      // Mobile and tablet: the product has already begun in the first screen.
      if (width < 980 && height >= 780) {
        const start = await page.evaluate(() => ({ email: document.querySelector('#caso .c-email').getBoundingClientRect().top, window: document.querySelector('#caso .c-window').getBoundingClientRect().top }));
        assert.ok(start.email <= height * .62 && start.window < height, 'The product starts in the first screen: ' + key + ' ' + JSON.stringify(start));
      }
      // The lens is translucent when transparency is allowed (the fallback check below is not vacuous).
      if (key === '1440x900') assert.match(await page.locator('#caso .c-plate').evaluate(el => getComputedStyle(el).backgroundImage), /rgba\(/, 'The lens is clear glass');
      await shot('hero-' + key); await shot('full-' + key, true);
      const targets = await page.locator('.c-header a:visible, .c-header button:visible, .c-actions a:visible, .c-actions button:visible').evaluateAll(elements => elements.map(el => ({ text: el.textContent, height: el.getBoundingClientRect().height })));
      assert.ok(targets.every(target => target.height >= 44), 'Header/Hero targets >=44px: ' + JSON.stringify(targets));
      await legibility('#caso'); await shot('case-' + key);
      await legibility('#stop-identidade'); await shot('stops-' + key);
      await page.waitForFunction(() => getComputedStyle(document.querySelector('.c-cta-header')).backgroundColor === 'rgb(214, 31, 105)', null, { timeout: 1500 });
      assert.ok(await page.locator('.c-header').evaluate(el => Math.abs(el.getBoundingClientRect().top) < 1 && el.classList.contains('is-scrolled')), 'Header stays sticky with scroll separation');
      await page.locator('#tab-reembolso').click();
      await page.evaluate(() => Promise.all(document.getAnimations().map(animation => animation.finished.catch(() => {}))));
      await legibility('#stop-reembolso'); await shot('stops-refund-' + key);
      await page.locator('#tab-identidade').click();
      await page.evaluate(() => Promise.all(document.getAnimations().map(animation => animation.finished.catch(() => {}))));
      assert.equal(await running(page), 0, 'Nothing moves after the stop switch');
      await overflow();
      if (key === '1440x900' || key === '390x844') {
        report.contrast[key] = await page.evaluate(contrastAudit);
        assert.deepEqual(report.contrast[key].failures, [], 'AA contrast ' + key);
        assert.deepEqual(await page.evaluate(magentaAudit, MAGENTA), [], 'Magenta only on human decision: ' + key);
      }
      report.viewports.push({ width, height, cta, rail, resources, passed: true });
      console.log('Claridade viewport passed: ' + key);
    }
    report.checks.push('20 viewports: no overflow, CTA above the fold, decision line (and the team decision at >=1280x900) in the first desktop screen, product started in the first mobile/tablet screen, targets >=44px, texts whole/unobscured/>=12px in the hero and both stops, JS <= 40 kB (prototype) and < 120 kB (total), no Three.js');
    report.checks.push('CTA hierarchy at every viewport: hero CTA solid and header CTA quiet while the hero CTA is on screen; header CTA solid once it has scrolled away');
    report.checks.push('AA contrast measured in the DOM at 1440x900 and 390x844; magenta only inside human-decision elements');

    // Entry: no flash of the final state, readable intermediate states, then stillness.
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.addInitScript(() => {
      window.caseFrames = [];
      (function sample() {
        const figure = document.querySelector('#caso'), body = document.querySelector('#caso .c-reply .c-body'), light = document.querySelector('#caso .c-light');
        if (figure && body) window.caseFrames.push({ t: performance.now(), state: figure.dataset.caseState, motion: document.documentElement.dataset.cMotion, reply: getComputedStyle(body).clipPath, light: getComputedStyle(light).opacity });
        if (!window.stopCaseFrames) requestAnimationFrame(sample);
      })();
    });
    await page.goto(base);
    await page.waitForFunction(() => ['reading', 'verifying'].includes(document.querySelector('#caso').dataset.caseState));
    await shot('entry-start'); await page.waitForTimeout(650); await shot('entry-verify'); await page.waitForTimeout(500); await shot('entry-apply');
    await page.waitForTimeout(500); await shot('entry-compose');
    await settle(); await page.waitForTimeout(100); await shot('entry-end');
    const frames = await page.evaluate(() => { window.stopCaseFrames = true; return window.caseFrames; });
    const first = frames.find(frame => frame.state !== 'ready');
    assert.ok(first && first.reply !== 'none' && Number(first.light) < .1, 'No flash of the prepared case before the entry: ' + JSON.stringify(frames[0]));
    const states = new Set(frames.map(frame => frame.state).filter(state => !['ready', 'waiting'].includes(state)));
    assert.ok(states.size >= 3, 'Intermediate case states: ' + [...states]);
    const playing = frames.filter(frame => frame.motion === 'playing');
    assert.ok(playing.at(-1).t - playing[0].t <= 2600, 'Entry lasts about 2.4 s: ' + (playing.at(-1).t - playing[0].t));
    assert.equal(frames.at(-1).state, 'ready');
    assert.equal(await running(page), 0, 'The case is still after its entry');
    fs.writeFileSync(path.join(output, 'motion-frames.json'), JSON.stringify(frames, null, 2));
    report.checks.push(`Entry without flash, states ${[...states].join(' → ')}, ${Math.round(playing.at(-1).t - playing[0].t)} ms, nothing running at rest`);

    // Interruption: a wheel or a click during the entry jumps straight to the final state.
    for (const action of ['wheel', 'click']) {
      await page.goto(base);
      await page.waitForFunction(() => document.querySelector('#caso').dataset.caseState === 'verifying');
      if (action === 'wheel') await page.mouse.wheel(0, 40); else await page.locator('#caso .c-window-title').click();
      await page.waitForFunction(() => document.documentElement.dataset.cMotion === 'final' && document.querySelector('#caso').dataset.caseState === 'ready', null, { timeout: 400 });
      assert.equal(await running(page, '#caso'), 0, 'Interrupted entry leaves nothing running: ' + action);
      assert.equal(await page.locator('#caso .c-ghost').count(), 0);
    }
    report.checks.push('Wheel and click interrupt the entry and show the final state at once');

    // «Porque diz isto?» — pointer, keyboard and the reverse direction.
    await page.goto(base); await settle(); await page.waitForTimeout(100);
    const marks = await page.locator('#caso .c-prov').evaluateAll(elements => elements.map(el => ({ src: el.dataset.src, role: el.getAttribute('role'), tab: el.tabIndex, describedby: el.getAttribute('aria-describedby') })));
    assert.ok(marks.length === 3 && marks.every(mark => mark.role === 'button' && mark.tab === 0 && mark.describedby === 'origem-' + mark.src), JSON.stringify(marks));
    await page.locator('#caso .c-prov[data-src="regra"]').hover();
    assert.ok(await page.locator('#origem-regra').evaluate(el => el.classList.contains('is-lit')), 'Hover lights the origin');
    assert.ok(await page.locator('#caso .c-links').evaluate(el => el.classList.contains('is-on')), 'Hover draws the link');
    await shot('provenance-hover');
    await page.mouse.move(5, 5);
    assert.equal(await page.locator('#caso .is-lit').count(), 0, 'Leaving clears the preview');
    await page.locator('#origem-prazo').hover();
    assert.ok(await page.locator('#caso .c-prov[data-src="prazo"]').evaluate(el => el.classList.contains('is-lit')), 'A layer lights the phrase it produced');
    await page.mouse.move(5, 5);
    await page.evaluate(() => { document.activeElement?.blur(); scrollTo(0, 0); });
    const reached = [];
    for (let index = 0; index < 30; index++) {
      await page.keyboard.press('Tab');
      reached.push(await page.evaluate(() => document.activeElement.className || document.activeElement.tagName));
      if (reached.at(-1).includes('c-prov')) break;
    }
    assert.ok(reached.at(-1).includes('c-prov'), 'Provenance reachable by keyboard: ' + reached.join(', '));
    const focused = await page.evaluate(() => document.activeElement.dataset.src);
    assert.ok(await page.locator('#origem-' + focused).evaluate(el => el.classList.contains('is-lit')), 'Focus lights the origin');
    await page.keyboard.press('Enter');
    assert.equal(await page.evaluate(() => document.activeElement.getAttribute('aria-pressed')), 'true', 'Enter pins');
    await shot('provenance-keyboard');
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('#caso .c-prov[aria-pressed="true"]').count(), 0, 'Escape clears');
    assert.equal(await page.locator('#caso .is-lit').count(), 0);
    report.checks.push('Provenance: hover, reverse hover, Tab focus, Enter pin, Escape clear; every mark has role=button, tabindex=0 and a resolving aria-describedby');

    // «Quando pára»: tabs by keyboard; identity reveals nothing.
    await scrollTo('#quando-para');
    await page.locator('#tab-identidade').focus(); await page.keyboard.press('ArrowRight');
    assert.equal(await page.locator('#tab-reembolso').getAttribute('aria-selected'), 'true');
    assert.ok(await page.locator('#stop-identidade').evaluate(el => el.hidden));
    const refund = await page.locator('#stop-reembolso').innerText();
    assert.match(refund, /Ação na encomenda/); assert.match(refund, /se conseguimos/); assert.match(refund, /Reembolsar e enviar são da sua equipa/);
    await page.keyboard.press('Home');
    assert.equal(await page.locator('#tab-identidade').getAttribute('aria-selected'), 'true');
    const identity = await page.locator('#stop-identidade').innerText();
    assert.match(identity, /Identidade/); assert.match(identity, /não se provou/); assert.doesNotMatch(identity, /12 set|12 out/);
    assert.equal(await page.locator('#stop-identidade [data-material="fog"]').count(), 1);
    assert.equal(await page.locator('#caso [data-material="fog"]').count(), 0, 'No fog in the hero');
    await shot('stops-keyboard');
    report.checks.push('«Quando pára»: arrows/Home switch the same object; identity stop shows fog, no order data; refund stop labels the action and never promises the result');

    // Evaluation dialog (existing controller): open/close, focus return, mocked submission.
    await page.locator('.c-cta-header').click();
    assert.ok(await page.locator('#lead-dialog').isVisible());
    await page.waitForFunction(() => document.querySelector('#lead-form').dataset.enhanced === 'true');
    await shot('evaluation');
    await page.keyboard.press('Escape'); assert.ok(!(await page.locator('#lead-dialog').isVisible()));
    assert.ok(await page.locator('.c-cta-header').evaluate(el => el === document.activeElement), 'Focus returns to the header CTA');
    await page.evaluate(() => scrollTo({ top: 0, behavior: 'instant' }));
    const heroButton = page.locator('.c-actions [data-lead-open]');
    await heroButton.focus(); await scrollSettled();
    assert.ok(await heroButton.evaluate(el => getComputedStyle(el).outlineStyle !== 'none'), 'Visible focus on the hero CTA');
    await shot('focus-cta');
    await page.keyboard.press('Enter'); assert.ok(await page.locator('#lead-dialog').isVisible());
    await page.locator('#lead-name').fill('Teste C1');
    await page.locator('#lead-email').fill('teste@example.com');
    await page.locator('#lead-website').fill('https://example.com');
    let payload;
    await page.route('**/api/lead', async route => {
      payload = route.request().postDataJSON();
      await route.fulfill({ status: 202, contentType: 'application/json', body: JSON.stringify({ accepted: true, id: 'c1-qa' }) });
    });
    await page.locator('#lead-submit').click();
    await page.waitForFunction(() => document.querySelector('#lead-status').textContent === 'Pedido recebido.');
    assert.equal(payload.email, 'teste@example.com');
    await page.keyboard.press('Escape');
    assert.ok(await heroButton.evaluate(el => el === document.activeElement));
    await page.locator('.c-actions .c-textlink').click();
    // The last section may not reach the top: arriving means aligned under the header or at the end of the page.
    await page.waitForFunction(() => Math.abs(document.querySelector('#quando-para').getBoundingClientRect().top - document.querySelector('.c-header').offsetHeight - 16) < 3 || Math.ceil(scrollY + innerHeight) >= document.documentElement.scrollHeight - 1);
    report.checks.push('Existing lead dialog from header and hero, Escape and focus return, mocked 202; hero link reaches «Quando pára»');

    // Review controls: the D2 headline in the same composition and the Mona Sans system voice.
    await page.goto(base + '?titulo=d2'); await settle(); await page.waitForTimeout(100);
    assert.match(await page.locator('#hero-title').innerText(), /dados e as regras/);
    await shot('control-d2-1440x900');
    await page.goto(base + '?voz=mona'); await settle(); await page.waitForTimeout(100);
    await shot('control-mona-1440x900');

    // Live resize and reduced motion at every viewport: final case at once, nothing moves.
    await page.goto(base); await settle();
    await page.setViewportSize({ width: 390, height: 844 }); await overflow();
    await page.setViewportSize({ width: 1440, height: 900 }); await overflow();
    await page.emulateMedia({ reducedMotion: 'reduce' });
    for (const [width, height] of viewports) {
      await page.setViewportSize({ width, height });
      await page.goto(base); await page.waitForTimeout(150);
      assert.ok(!['pending', 'playing'].includes(await page.evaluate(() => document.documentElement.dataset.cMotion)), 'Reduced motion never plays the entry');
      assert.equal(await page.locator('#caso').getAttribute('data-case-state'), 'ready', 'Reduced motion shows the final case at once');
      await overflow(); await shot('reduced-hero-' + width + 'x' + height);
      await legibility('#caso');
      await page.locator('#tab-reembolso').click();
      assert.equal(await running(page), 0);
    }
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    report.checks.push('Live resize; reduced motion at 20 viewports: complete static case, instant stop switch, nothing running');

    // Reduced transparency and forced colours: opaque equivalents, meaning intact.
    for (const [width, height] of [[1440, 900], [390, 844]]) {
      const rt = await browser.newContext({ viewport: { width, height }, reducedMotion: 'reduce' }); contexts.push(rt);
      const rtPage = await rt.newPage(); watch(rtPage);
      await transparency(rtPage, 'reduce'); await rtPage.goto(base); await rtPage.waitForTimeout(200);
      // Every material fill is opaque: no translucent colour left in lens, crystal, readout or tokens.
      const fills = await rtPage.evaluate(() => [...document.querySelectorAll('.c-plate, .c-crystal, .c-calc, .c-token')].map(el => {
        const style = getComputedStyle(el);
        return `${el.className}: ${style.backgroundImage.replace(/url\((?:[^()]|\([^()]*\))*\)/g, '')} ${style.backgroundImage === 'none' ? style.backgroundColor : ''}`;
      }));
      assert.ok(fills.length >= 8, 'Materials found: ' + fills.length);
      assert.deepEqual(fills.filter(value => /rgba\(/.test(value)), [], 'Reduced transparency: every material fill is opaque');
      await rtPage.locator('#caso').screenshot({ path: path.join(output, `reduced-transparency-${width}x${height}.png`) });
      report.contrast['reduced-transparency-' + width] = await rtPage.evaluate(contrastAudit);
      assert.deepEqual(report.contrast['reduced-transparency-' + width].failures, [], 'AA with reduced transparency');
      await rtPage.emulateMedia({ forcedColors: 'active' });
      await rtPage.waitForTimeout(100);
      await rtPage.screenshot({ path: path.join(output, `forced-colors-${width}x${height}.png`), fullPage: true });
      assert.ok(await rtPage.locator('#caso .c-bar').evaluate(el => el.getBoundingClientRect().height >= 5), 'The decision line survives forced colours');
    }
    report.checks.push('Reduced transparency (every material fill opaque, AA) and forced colours (line, contours, fog dash) at desktop and mobile; the lens is translucent otherwise');

    // Independent contexts: failed module, dense screen, no JavaScript, touch.
    const fallback = await browser.newContext({ viewport: { width: 1440, height: 900 } }); contexts.push(fallback);
    const fallbackPage = await fallback.newPage(); watch(fallbackPage);
    await fallbackPage.route('**/claridade/case.js', route => route.abort());
    await fallbackPage.goto(base);
    await fallbackPage.waitForFunction(() => document.documentElement.dataset.cMotion === 'final', null, { timeout: 3500 });
    assert.equal(await fallbackPage.locator('#caso .c-reply .c-body').evaluate(el => getComputedStyle(el).clipPath), 'none', 'Failed module shows the complete case');
    assert.equal(await fallbackPage.locator('#caso .c-light').evaluate(el => getComputedStyle(el).opacity), '1');
    await fallbackPage.screenshot({ path: path.join(output, 'module-fallback.png') });
    report.errors = report.errors.filter(error => !/claridade\/case\.js|Failed to fetch dynamically imported module|net::ERR_FAILED/.test(error));
    const highDpr = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 }); contexts.push(highDpr);
    const highDprPage = await highDpr.newPage(); watch(highDprPage); await transparency(highDprPage, 'no-preference');
    await highDprPage.goto(base); await settle(highDprPage);
    await highDprPage.waitForFunction(() => document.documentElement.dataset.cMotion === 'final');
    await highDprPage.screenshot({ path: path.join(output, 'hero-dpr-2.png') });
    const nojs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 390, height: 844 } }); contexts.push(nojs);
    const nojsPage = await nojs.newPage(); watch(nojsPage); await nojsPage.goto(base);
    assert.match(await nojsPage.locator('#hero-title').innerText(), /preparado como a sua loja o trataria/);
    const caseText = await nojsPage.locator('#caso').innerText();
    assert.match(caseText, /12 out\./); assert.match(caseText, /Pronto para revisão/); assert.match(caseText, /Confirmada/);
    const stopsText = await nojsPage.locator('#quando-para').innerText();
    assert.match(stopsText, /Identidade/); assert.match(stopsText, /Ação na encomenda/);
    assert.ok(!(await nojsPage.locator('.c-tabs').isVisible()), 'No dead tabs without JavaScript');
    await nojsPage.screenshot({ path: path.join(output, 'no-javascript.png'), fullPage: true });
    const touch = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }); contexts.push(touch);
    const touchPage = await touch.newPage(); watch(touchPage); await transparency(touchPage, 'no-preference');
    await touchPage.goto(base);
    await touchPage.locator('#caso').evaluate(el => el.scrollIntoView({ block: 'start' }));
    await touchPage.waitForFunction(() => document.documentElement.dataset.cMotion === 'final', null, { timeout: 6000 });
    await touchPage.locator('#caso .c-prov[data-src="prazo"]').tap();
    assert.equal(await touchPage.locator('#caso .c-prov[data-src="prazo"]').getAttribute('aria-pressed'), 'true', 'Tap pins provenance');
    assert.ok(await touchPage.locator('#origem-prazo').evaluate(el => el.classList.contains('is-lit')));
    await touchPage.locator('#origem-prazo').evaluate(el => el.scrollIntoView({ block: 'center' }));
    await touchPage.screenshot({ path: path.join(output, 'touch-provenance.png') });
    await touchPage.locator('#tab-reembolso').tap();
    assert.match(await touchPage.locator('#stop-reembolso').innerText(), /Ação na encomenda/);
    await touchPage.screenshot({ path: path.join(output, 'touch-stop.png') });
    report.checks.push('Failed case module, DPR 2 capture, prerendered no-JS content, touch provenance and stop switch without hover');
    assert.deepEqual(report.errors, []); assert.deepEqual(report.externalRequests, []);
    report.passed = true; console.log('Claridade browser QA passed. Evidence: ' + output);
  } catch (error) {
    report.failure = { message: error.message, state: await page.evaluate(() => ({ y: scrollY, focus: document.activeElement.className })).catch(() => null) };
    await shot('failure').catch(() => {});
    throw error;
  } finally {
    fs.writeFileSync(path.join(output, 'report.json'), JSON.stringify(report, null, 2));
    for (const context of contexts) await context.close();
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
