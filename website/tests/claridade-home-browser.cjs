/* Claridade homepage browser evidence (claridade-home.html). The frozen C1 parts
   (hero, «Quando pára») are regression here: the new gates apply only to the new chapters. */
const { chromium } = require(process.env.MRA_PLAYWRIGHT_PATH || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const base = process.env.MRA_CLARIDADE_HOME_URL || 'http://127.0.0.1:4173/dist/claridade-home.html';
const output = path.resolve(process.env.MRA_QA_OUTPUT || path.join(__dirname, '../qa/claridade-home'));
fs.mkdirSync(output, { recursive: true });
const report = { viewports: [], checks: [], contrast: {}, budgets: {}, errors: [], externalRequests: [] };
const viewports = [[1920,1080],[1600,900],[1440,900],[1280,900],[1100,900],[1024,900],[900,900],
  [1920,720],[1440,650],[1024,720],[900,720],
  [899,900],[800,900],[768,1024],[620,900],[390,844],[375,812],[360,800],[320,780],[390,650]];
const MAGENTA = ['rgb(214, 31, 105)', 'rgb(168, 21, 79)', 'rgb(179, 23, 90)', 'rgb(236, 77, 141)'];
const NEW = ['#antes', '#regras', '#regras-correcao', '#lojas', '.h-respiro', '#ensaio', '#comecar', '.h-faq'];
// Evidence names for the review (the correction is the second movement of «As regras»).
const NAME = { '#regras-correcao': 'regras-feedback', '.h-respiro': 'respiro', '.h-faq': 'faq' };
async function transparency(page, value) {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-transparency', value }] });
}
const running = page => page.evaluate(() => document.getAnimations().filter(animation => animation.playState === 'running').length);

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
  const browser = await chromium.launch({ headless: true, ...(process.env.MRA_BROWSER_PATH ? { executablePath: process.env.MRA_BROWSER_PATH } : {}) });
  const contexts = [];
  const watch = page => {
    const requests = [];
    page.on('pageerror', error => report.errors.push(error.message));
    page.on('console', message => { if (message.type() === 'error') report.errors.push(message.text()); });
    page.on('response', response => { if (response.status() >= 400) report.errors.push(`${response.status()}: ${response.url()}`); });
    page.on('request', request => {
      requests.push(request.url());
      if (!/^(data|blob):/.test(request.url()) && new URL(request.url()).origin !== new URL(base).origin) report.externalRequests.push(request.url());
    });
    return requests;
  };
  const context = await browser.newContext(); contexts.push(context);
  await context.route('**/api/**', route => { report.errors.push('Unmocked API: ' + route.request().url()); return route.abort(); });
  const page = await context.newPage();
  const requests = watch(page);
  await transparency(page, 'no-preference');
  const shot = (name, fullPage = false, target = page) => target.screenshot({ path: path.join(output, name + '.png'), fullPage });
  const jsBytes = () => page.evaluate(() => performance.getEntriesByType('resource').filter(r => /\.js(?:$|\?)/.test(r.name) && r.name.includes('/claridade/')).reduce((sum, r) => sum + r.decodedBodySize, 0));
  const overflow = async () => {
    const result = await page.evaluate(() => ({ viewport: innerWidth, document: document.documentElement.scrollWidth }));
    assert.ok(result.document <= result.viewport, JSON.stringify(result));
  };
  const settleAll = () => page.evaluate(() => Promise.all(document.getAnimations().map(animation => animation.finished.catch(() => {}))));
  async function visit(selector) {
    await page.locator(selector).evaluate(el => scrollTo({ top: el.getBoundingClientRect().top + scrollY - 80, behavior: 'instant' }));
    await page.waitForTimeout(950); await settleAll();
  }
  // Every visible text of a new chapter is whole, unobscured and >= 12px.
  async function legibility(selector) {
    const problems = await page.evaluate(selector => {
      const out = [], root = document.querySelector(selector), header = document.querySelector('.c-header').getBoundingClientRect().bottom;
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      while (walker.nextNode()) {
        const node = walker.currentNode, el = node.parentElement, label = node.textContent.trim().slice(0, 24);
        if (!label || el.closest('.sr-only, [hidden]') || !el.getClientRects().length) continue;
        if (!el.closest('[aria-hidden="true"]') && parseFloat(getComputedStyle(el).fontSize) < 12) out.push('small: ' + label);
        const range = document.createRange(); range.selectNodeContents(node);
        for (const rect of range.getClientRects()) {
          if (!rect.width) continue;
          if (rect.left < -.5 || rect.right > innerWidth + .5) out.push('clipped: ' + label);
          if (rect.top < header || rect.bottom > innerHeight) continue;
          const hit = document.elementFromPoint((rect.left + rect.right) / 2, (rect.top + rect.bottom) / 2);
          if (!hit || !(el.contains(hit) || hit.contains(el))) out.push('covered: ' + label + ' by ' + (hit?.className || hit?.tagName));
        }
      }
      return out;
    }, selector);
    assert.deepEqual([...new Set(problems)], [], selector + ' text whole, unobscured, >=12px');
  }
  // Anti-cards: no row with more than 3 shadowed boxes side by side in a new chapter.
  const cardRows = selector => page.evaluate(selector => {
    const boxes = [...document.querySelectorAll(`${selector} *`)].filter(el => {
      const s = getComputedStyle(el), r = el.getBoundingClientRect();
      return r.width > 120 && r.height > 60 && s.boxShadow !== 'none' && el.offsetParent && !el.closest('[hidden]');
    }).map(el => el.getBoundingClientRect());
    return Math.max(0, ...boxes.map(a => boxes.filter(b => Math.abs(b.top - a.top) < 8).length));
  }, selector);

  try {
    for (const [width, height] of viewports) {
      const key = `${width}x${height}`, before = requests.length;
      await page.setViewportSize({ width, height }); await page.goto(base);
      await page.waitForFunction(() => document.documentElement.dataset.hMotion === 'ready');
      await overflow();
      const cta = await page.locator('.c-actions [data-lead-open]').boundingBox();
      assert.ok(cta.y + cta.height <= height, 'Hero CTA above the fold: ' + key);
      await page.waitForTimeout(400);
      const initial = await jsBytes();
      assert.ok(initial <= 42000, 'Initial own JS <= 42 kB: ' + initial);
      assert.ok(!requests.slice(before).some(url => /home\/page\.js|vendor\/three/.test(url)), 'Prerendered: no home/page.js, no Three.js');
      await shot('hero-' + key);
      for (const selector of NEW) {
        await visit(selector); await overflow(); await legibility(selector);
        assert.ok(await cardRows(selector) <= 3, 'Anti-cards: ' + selector + ' ' + key);
        if (width === 390 && height === 844) {
          // A chapter in movements is judged movement by movement: each is one composition.
          const heights = await page.locator(selector).evaluate(el => {
            const parts = el.querySelectorAll(':scope > [data-movement]');
            return (parts.length ? [...parts] : [el]).map(part => Math.round(part.getBoundingClientRect().height));
          });
          for (const h of heights) assert.ok(h <= 844 * 1.6, `New chapter height <= 1.6 viewports: ${selector} ${h}`);
        }
        if (key === '1440x900' || key === '390x844') await shot(`${NAME[selector] || selector.replace(/[#.]/g, '')}-${key}`);
      }
      await visit('#quando-para'); await overflow();
      if (key === '1440x900' || key === '390x844') await shot('quando-para-' + key);
      await page.evaluate(() => scrollTo({ top: document.body.scrollHeight, behavior: 'instant' })); await page.waitForTimeout(600); await settleAll();
      const total = await jsBytes();
      assert.ok(total <= 55000, 'Total own JS <= 55 kB: ' + total);
      assert.equal(await running(page), 0, 'Nothing moves at rest: ' + key);
      // One solid CTA at a time at the end: the final one; the header's stays quiet.
      const ends = await page.evaluate(() => ({ header: getComputedStyle(document.querySelector('.c-cta-header')).backgroundColor, final: document.querySelector('.h-final-cta').getBoundingClientRect().top < innerHeight }));
      if (ends.final) assert.ok(!ends.header.includes('214, 31, 105'), 'Header CTA quiet while the final CTA is on screen: ' + key);
      if (key === '1440x900' || key === '390x844') {
        await shot('full-' + key, true);
        report.contrast[key] = await page.evaluate(contrastAudit);
        assert.deepEqual(report.contrast[key].failures, [], 'AA contrast ' + key);
        assert.deepEqual(await page.evaluate(magentaAudit, MAGENTA), [], 'Magenta only on human decision ' + key);
      }
      report.budgets[key] = { initial, total };
      report.viewports.push({ width, height, passed: true });
      console.log('Claridade home viewport passed: ' + key);
    }
    report.checks.push('20 viewports: overflow, hero CTA above the fold, new chapters legible/unobscured/>=12px, anti-cards, new chapter (or movement) height <=1.6 vp at 390x844, nothing running at rest, header CTA quiet at the final CTA');
    report.checks.push('Budgets: initial own JS <=42 kB, total <=55 kB; home/page.js never requested when prerendered; AA and magenta audits at 1440x900 and 390x844');

    // Stores: tabs by click and keyboard; the line only for the store that needs a person.
    await page.setViewportSize({ width: 1440, height: 900 }); await page.goto(base);
    await page.waitForFunction(() => document.querySelector('#lojas').dataset.stops === 'ready');
    await visit('#lojas');
    const ask = await page.locator('.h-constant').innerText();
    await page.locator('#tab-loja-b').click(); await settleAll();
    assert.match(await page.locator('#stop-loja-b').innerText(), /14 dias/);
    await page.locator('#tab-loja-b').focus(); await page.keyboard.press('ArrowRight'); await settleAll();
    assert.equal(await page.locator('#tab-loja-c').getAttribute('aria-selected'), 'true');
    assert.ok(await page.locator('#stop-loja-c .h-loja-line').isVisible(), 'Store C shows the decision line');
    assert.equal(await page.locator('.h-constant').innerText(), ask, 'The question and the facts stay the same');
    await shot('lojas-c-1440x900');
    await page.keyboard.press('Home'); assert.equal(await page.locator('#tab-loja-a').getAttribute('aria-selected'), 'true');
    // The object does not jump when the store changes: the rule sits at the same height in A, B and C.
    const slabTops = [];
    for (const id of ['loja-a', 'loja-b', 'loja-c']) {
      await page.locator('#tab-' + id).click(); await settleAll();
      slabTops.push(await page.locator(`#stop-${id} .h-slab`).evaluate(el => Math.round(el.getBoundingClientRect().top + scrollY)));
    }
    assert.equal(new Set(slabTops).size, 1, 'Store switch without layout jump: ' + slabTops.join('/'));
    report.checks.push('Stores: click and keyboard switch; only the rule and its consequence change; the line appears only for Store C; no layout jump between stores');

    // Dialog from the final and the quiet CTA, mocked 202.
    await visit('#comecar');
    await page.locator('.h-final-cta').click(); assert.ok(await page.locator('#lead-dialog').isVisible());
    await page.keyboard.press('Escape');
    assert.ok(await page.locator('.h-final-cta').evaluate(el => el === document.activeElement));
    await page.locator('.h-quiet-cta').click(); assert.ok(await page.locator('#lead-dialog').isVisible());
    await page.locator('#lead-name').fill('Teste Home'); await page.locator('#lead-email').fill('teste@example.com'); await page.locator('#lead-website').fill('https://example.com');
    await page.route('**/api/lead', route => route.fulfill({ status: 202, contentType: 'application/json', body: '{"accepted":true,"id":"home-qa"}' }));
    await page.locator('#lead-submit').click();
    await page.waitForFunction(() => document.querySelector('#lead-status').textContent === 'Pedido recebido.');
    await page.keyboard.press('Escape');
    report.checks.push('Lead dialog from the final and the quiet CTA; Escape returns focus; mocked 202');

    // Reduced motion: final chapters at once.
    await page.emulateMedia({ reducedMotion: 'reduce' });
    for (const [width, height] of [[1440, 900], [390, 844]]) {
      await page.setViewportSize({ width, height }); await page.goto(base); await page.waitForTimeout(200);
      const pre = await page.locator('#ensaio .h-rail-live').evaluate(el => getComputedStyle(el).transform);
      assert.equal(pre, 'none', 'Reduced motion: the line is already solid');
      await visit('#antes'); assert.equal(await running(page), 0);
      await shot('reduced-' + width + 'x' + height, true);
    }
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    report.checks.push('Reduced motion at desktop and mobile: final chapters at once, nothing running');

    // Reduced transparency and forced colours.
    for (const [width, height] of [[1440, 900], [390, 844]]) {
      const rt = await browser.newContext({ viewport: { width, height }, reducedMotion: 'reduce' }); contexts.push(rt);
      const rtPage = await rt.newPage(); watch(rtPage);
      await transparency(rtPage, 'reduce'); await rtPage.goto(base); await rtPage.waitForTimeout(200);
      const fills = await rtPage.evaluate(() => [...document.querySelectorAll('.h-slab, .h-stratum[data-material="lens"] .h-plate, .h-fact, .h-proposal')].map(el => {
        const s = getComputedStyle(el);
        return s.backgroundImage.replace(/url\((?:[^()]|\([^()]*\))*\)/g, '') + ' ' + (s.backgroundImage === 'none' ? s.backgroundColor : '');
      }));
      assert.deepEqual(fills.filter(value => /rgba\(/.test(value)), [], 'Reduced transparency: new material fills opaque');
      report.contrast['reduced-transparency-' + width] = await rtPage.evaluate(contrastAudit);
      assert.deepEqual(report.contrast['reduced-transparency-' + width].failures, []);
      await rtPage.emulateMedia({ forcedColors: 'active' }); await rtPage.waitForTimeout(100);
      await rtPage.screenshot({ path: path.join(output, `forced-colors-${width}x${height}.png`), fullPage: true });
    }
    report.checks.push('Reduced transparency (opaque new materials, AA) and forced colours at desktop and mobile');

    // No JavaScript, failed module, touch.
    const nojs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 390, height: 844 } }); contexts.push(nojs);
    const nojsPage = await nojs.newPage(); watch(nojsPage); await nojsPage.goto(base);
    const all = await nojsPage.locator('main').innerText();
    for (const expected of [/Antes de responder, reúne e verifica/, /Fonte/, /Regra proposta/, /Confirmada/, /Usada/, /Porque alterou\?/, /Loja A/, /Loja B/, /Loja C/, /Quando pára/, /Veja primeiro o que faria/, /Configure a loja no próprio produto/, /Entrada por convite ou lista de espera/]) assert.match(all, expected);
    assert.ok(!(await nojsPage.locator('#lojas .c-tabs').isVisible()), 'No dead tabs without JS');
    await nojsPage.screenshot({ path: path.join(output, 'no-javascript.png'), fullPage: true });
    const failed = await browser.newContext({ viewport: { width: 1440, height: 900 } }); contexts.push(failed);
    const failedPage = await failed.newPage(); watch(failedPage);
    await failedPage.route('**/claridade/home/main.js', route => route.abort());
    await failedPage.goto(base);
    await failedPage.waitForFunction(() => !document.documentElement.dataset.hMotion, null, { timeout: 4000 });
    assert.equal(await failedPage.locator('#ensaio .h-rail-live').evaluate(el => getComputedStyle(el).transform), 'none', 'Failed module: chapters final');
    await failedPage.screenshot({ path: path.join(output, 'module-fallback.png'), fullPage: true });
    report.errors = report.errors.filter(error => !/home\/main\.js|net::ERR_FAILED/.test(error));
    const touch = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }); contexts.push(touch);
    const touchPage = await touch.newPage(); watch(touchPage); await transparency(touchPage, 'no-preference');
    await touchPage.goto(base); await touchPage.waitForFunction(() => document.querySelector('#lojas').dataset.stops === 'ready');
    await touchPage.locator('#tab-loja-c').tap();
    assert.ok(await touchPage.locator('#stop-loja-c .h-loja-line').isVisible());
    await touchPage.locator('#stop-loja-c').evaluate(el => el.scrollIntoView({ block: 'center' })); await touchPage.waitForTimeout(900);
    await touchPage.screenshot({ path: path.join(output, 'touch-lojas-c.png') });
    report.checks.push('No-JS prerender complete, failed home module shows final chapters, touch store switch');
    assert.deepEqual(report.errors, []); assert.deepEqual(report.externalRequests, []);
    report.passed = true; console.log('Claridade home browser QA passed. Evidence: ' + output);
  } catch (error) {
    report.failure = { message: error.message };
    await shot('failure').catch(() => {});
    throw error;
  } finally {
    fs.writeFileSync(path.join(output, 'report.json'), JSON.stringify(report, null, 2));
    for (const context of contexts) await context.close();
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
