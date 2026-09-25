/* Claridade simplificada, variantes A e B — browser evidence. One harness for both: the page is
   the same, only the material changes. MRA_SIMPLES_URL picks the variant (default A); the frozen C1
   hero is regression here, the new gates apply to the new compositions. */
const { chromium } = require(process.env.MRA_PLAYWRIGHT_PATH || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const base = process.env.MRA_SIMPLES_URL || 'http://127.0.0.1:4173/dist/claridade-simples-a.html';
const variant = /simples-b\.html/.test(base) ? 'b' : 'a';
const output = path.resolve(process.env.MRA_QA_OUTPUT || path.join(__dirname, '../qa/claridade-simples', variant));
fs.mkdirSync(output, { recursive: true });
const report = { variant, base, viewports: [], checks: [], contrast: {}, budgets: {}, heights: {}, errors: [], externalRequests: [] };
const viewports = [[1920,1080],[1600,900],[1440,900],[1280,900],[1100,900],[1024,900],[900,900],
  [1920,720],[1440,650],[1024,720],[900,720],
  [899,900],[800,900],[768,1024],[620,900],[390,844],[375,812],[360,800],[320,780],[390,650]];
const MAGENTA = ['rgb(214, 31, 105)', 'rgb(168, 21, 79)', 'rgb(179, 23, 90)', 'rgb(236, 77, 141)'];
const NEW = ['#como-funciona', '#quando', '#comecar', '.s-final', '#perguntas'];
const NAME = { '#como-funciona': 'como-funciona', '#quando': 'quando', '#comecar': 'comecar', '.s-final': 'final', '#perguntas': 'perguntas' };
async function transparency(page, value) {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-transparency', value }] });
}
const running = page => page.evaluate(() => document.getAnimations().filter(animation => animation.playState === 'running').length);

// AA contrast measured in the DOM: each text colour against every colour its background can
// composite to (solid fills and gradient stops of the ancestors).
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
      if (pseudo && style.content === 'none') continue;
      const values = [style.color, style.backgroundColor, style.backgroundImage, style.borderTopColor, style.borderLeftColor, style.textDecorationColor, style.outlineColor];
      if (!values.some(value => colors.some(color => value.includes(color)))) continue;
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
    await page.locator(selector).first().evaluate(el => scrollTo({ top: el.getBoundingClientRect().top + scrollY - 80, behavior: 'instant' }));
    await page.waitForTimeout(950); await settleAll();
    await page.waitForTimeout(300);
  }
  // Every visible text of a new composition is whole, unobscured and >= 12px.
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
  // Anti-cards: no row with more than 3 shadowed boxes side by side in a new composition.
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
      await page.waitForFunction(() => document.documentElement.dataset.sMotion === 'ready' && document.documentElement.dataset.sJs === 'ready');
      await overflow();
      const cta = await page.locator('.c-actions [data-lead-open]').boundingBox();
      assert.ok(cta.y + cta.height <= height, 'Hero CTA above the fold: ' + key);
      await page.waitForTimeout(400);
      const initial = await jsBytes();
      assert.ok(initial <= 42000, 'Initial own JS <= 42 kB: ' + initial);
      assert.ok(!requests.slice(before).some(url => /simples\/page\.js|home\/page\.js|vendor\/three/.test(url)), 'Prerendered: no page.js, no Three.js');
      if (key === '1440x900' || key === '390x844') await shot('hero-' + key);
      for (const selector of NEW) {
        await visit(selector); await overflow(); await legibility(selector);
        assert.ok(await cardRows(selector) <= 3, 'Anti-cards: ' + selector + ' ' + key);
        if (width === 390 && height === 844) {
          const h = await page.locator(selector).evaluate(el => Math.round(el.getBoundingClientRect().height));
          report.heights[selector] = h;
          assert.ok(h <= 844 * 1.6, `Composition height <= 1.6 viewports: ${selector} ${h}`);
        }
        if (key === '1440x900' || key === '390x844') await shot(`${NAME[selector]}-${key}`);
      }
      await page.evaluate(() => scrollTo({ top: document.body.scrollHeight, behavior: 'instant' })); await page.waitForTimeout(600); await settleAll();
      const total = await jsBytes();
      assert.ok(total <= 55000, 'Total own JS <= 55 kB: ' + total);
      assert.equal(await running(page), 0, 'Nothing moves at rest: ' + key);
      // One solid CTA at a time at the end: the final one; the header's stays quiet.
      // «On screen» as the observer sees it: inside the viewport, above its 15% bottom margin.
      const ends = await page.evaluate(() => {
        const rect = document.querySelector('.s-final-cta').getBoundingClientRect();
        return { header: getComputedStyle(document.querySelector('.c-cta-header')).backgroundColor, final: rect.top < innerHeight * .85 && rect.bottom > 0 };
      });
      if (ends.final) assert.ok(!ends.header.includes('214, 31, 105'), 'Header CTA quiet while the final CTA is on screen: ' + key);
      if (key === '1440x900' || key === '390x844') {
        report.heights['document-' + key] = await page.evaluate(() => document.documentElement.scrollHeight);
        await page.evaluate(() => scrollTo({ top: 0, behavior: 'instant' })); await page.waitForTimeout(400);
        await shot('full-' + key, true);
        report.contrast[key] = await page.evaluate(contrastAudit);
        assert.deepEqual(report.contrast[key].failures, [], 'AA contrast ' + key);
        assert.deepEqual(await page.evaluate(magentaAudit, MAGENTA), [], 'Magenta only on human decision ' + key);
      }
      report.budgets[key] = { initial, total };
      report.viewports.push({ width, height, passed: true });
      console.log(`Claridade simplificada ${variant.toUpperCase()} viewport passed: ${key}`);
    }
    report.checks.push('20 viewports: overflow, hero CTA above the fold, new compositions legible/unobscured/>=12px, anti-cards, composition height <=1.6 vp at 390x844, nothing running at rest, header CTA quiet at the final CTA');
    report.checks.push('Budgets: initial own JS <=42 kB, total <=55 kB; page.js never requested when prerendered; AA and magenta audits at 1440x900 and 390x844');

    // The hero's «Quando pára» link reaches the threshold.
    await page.setViewportSize({ width: 1440, height: 900 }); await page.goto(base);
    await page.waitForFunction(() => document.documentElement.dataset.sJs === 'ready');
    await page.locator('.c-actions .c-textlink').click(); await page.waitForTimeout(1200);
    assert.ok(await page.locator('#quando').evaluate(el => Math.abs(el.getBoundingClientRect().top) < innerHeight / 2), 'Hero link reaches «Quando pára»');

    // Stores: tabs by click and keyboard; only the rule and its consequence change; the line only for Store C.
    await visit('#como-funciona');
    const constant = await page.locator('.s-case').innerText();
    await page.locator('#tab-loja-b').click(); await settleAll();
    assert.match(await page.locator('#stop-loja-b').innerText(), /14 dias/);
    await page.locator('#tab-loja-b').focus(); await page.keyboard.press('ArrowRight'); await settleAll();
    assert.equal(await page.locator('#tab-loja-c').getAttribute('aria-selected'), 'true');
    assert.ok(await page.locator('#stop-loja-c .s-state-line').isVisible(), 'Store C shows the decision line');
    assert.equal(await page.locator('.s-case').innerText(), constant, 'The case stays the same');
    await shot('lojas-c-1440x900');
    await page.keyboard.press('Home'); assert.equal(await page.locator('#tab-loja-a').getAttribute('aria-selected'), 'true');
    const slabTops = [];
    for (const id of ['loja-a', 'loja-b', 'loja-c']) {
      await page.locator('#tab-' + id).click(); await settleAll();
      slabTops.push(await page.locator(`#stop-${id} .s-slab`).evaluate(el => Math.round(el.getBoundingClientRect().top + scrollY)));
    }
    assert.equal(new Set(slabTops).size, 1, 'Store switch without layout jump: ' + slabTops.join('/'));
    report.checks.push('Hero link to «Quando pára»; stores by click and keyboard; only the rule and the reply change; the line only for Store C; no layout jump');

    // Dialog from the final CTA, mocked 202; Escape returns focus.
    await visit('.s-final');
    await page.locator('.s-final-cta').click(); assert.ok(await page.locator('#lead-dialog').isVisible());
    await page.keyboard.press('Escape');
    assert.ok(await page.locator('.s-final-cta').evaluate(el => el === document.activeElement));
    await page.locator('.s-final-cta').click();
    await page.locator('#lead-name').fill('Teste Simples'); await page.locator('#lead-email').fill('teste@example.com'); await page.locator('#lead-website').fill('https://example.com');
    await page.route('**/api/lead', route => route.fulfill({ status: 202, contentType: 'application/json', body: '{"accepted":true,"id":"simples-qa"}' }));
    await page.locator('#lead-submit').click();
    await page.waitForFunction(() => document.querySelector('#lead-status').textContent === 'Pedido recebido.');
    await page.keyboard.press('Escape');
    report.checks.push('Lead dialog from the final CTA; Escape returns focus; mocked 202');

    // Reduced motion: the final state at once, nothing running.
    await page.emulateMedia({ reducedMotion: 'reduce' });
    for (const [width, height] of [[1440, 900], [390, 844]]) {
      await page.setViewportSize({ width, height }); await page.goto(base); await page.waitForTimeout(300);
      const pre = await page.evaluate(() => ({ rail: getComputedStyle(document.querySelector('.s-rail li:last-child'), '::before').transform, papers: [...document.querySelectorAll('.s-stop-paper')].map(el => getComputedStyle(el).opacity) }));
      assert.equal(pre.rail, 'none', 'Reduced motion: the rail is already solid');
      assert.deepEqual(pre.papers, ['1', '1', '1'], 'Reduced motion: the cases are already at the line');
      await visit('#como-funciona'); assert.equal(await running(page), 0);
      await page.evaluate(() => scrollTo({ top: 0, behavior: 'instant' }));
      await shot('reduced-motion-' + width + 'x' + height, true);
    }
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    report.checks.push('Reduced motion at desktop and mobile: final state at once, nothing running');

    // Reduced transparency and forced colours.
    const materials = '.s-lens, .s-slab, .s-fog, .s-op, .s-how .c-tabs, .c-window, .c-plate, .c-crystal, .c-header';
    for (const [width, height] of [[1440, 900], [390, 844]]) {
      const rt = await browser.newContext({ viewport: { width, height }, reducedMotion: 'reduce' }); contexts.push(rt);
      const rtPage = await rt.newPage(); watch(rtPage);
      await transparency(rtPage, 'reduce'); await rtPage.goto(base); await rtPage.waitForTimeout(300);
      const fills = await rtPage.evaluate(selector => [...document.querySelectorAll(selector)].map(el => {
        const s = getComputedStyle(el);
        return { name: el.className, fill: s.backgroundImage.replace(/url\((?:[^()]|\([^()]*\))*\)/g, '') + ' ' + (s.backgroundImage === 'none' ? s.backgroundColor : ''), blur: s.backdropFilter };
      }), materials);
      assert.deepEqual(fills.filter(value => /rgba\(/.test(value.fill)).map(value => value.name), [], 'Reduced transparency: material fills opaque');
      assert.deepEqual(fills.filter(value => value.blur && value.blur !== 'none').map(value => value.name), [], 'Reduced transparency: no backdrop blur');
      report.contrast['reduced-transparency-' + width] = await rtPage.evaluate(contrastAudit);
      assert.deepEqual(report.contrast['reduced-transparency-' + width].failures, []);
      await rtPage.screenshot({ path: path.join(output, `reduced-transparency-${width}x${height}.png`), fullPage: true });
      await rtPage.emulateMedia({ forcedColors: 'active' }); await rtPage.waitForTimeout(150);
      await rtPage.screenshot({ path: path.join(output, `forced-colors-${width}x${height}.png`), fullPage: true });
    }
    report.checks.push('Reduced transparency (opaque material fills, no backdrop blur, AA) and forced colours at desktop and mobile');

    // No JavaScript, failed module, touch.
    const nojs = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 390, height: 844 } }); contexts.push(nojs);
    const nojsPage = await nojs.newPage(); watch(nojsPage); await nojsPage.goto(base);
    const all = await nojsPage.locator('main').innerText();
    for (const expected of [/Cada email de cliente/, /Lê o caso/, /Aplica as regras da sua loja/, /Prepara para revisão/, /Loja A/, /14 dias/, /Artigos personalizados/, /Quando não deve responder/, /Configure a loja no próprio produto/, /Entrada por convite ou lista de espera/, /Perguntas frequentes/]) assert.match(all, expected);
    assert.ok(!(await nojsPage.locator('.s-how .c-tabs').isVisible()), 'No dead tabs without JS');
    assert.deepEqual(await nojsPage.locator('.s-loja').evaluateAll(els => els.map(el => el.getBoundingClientRect().height > 0)), [true, true, true], 'Three stores without JS');
    await nojsPage.screenshot({ path: path.join(output, 'no-javascript-390x844.png'), fullPage: true });
    await nojsPage.setViewportSize({ width: 1440, height: 900 });
    await nojsPage.screenshot({ path: path.join(output, 'no-javascript-1440x900.png'), fullPage: true });
    const failed = await browser.newContext({ viewport: { width: 1440, height: 900 } }); contexts.push(failed);
    const failedPage = await failed.newPage(); watch(failedPage);
    await failedPage.route('**/claridade/simples/main.js', route => route.abort());
    await failedPage.goto(base);
    await failedPage.waitForFunction(() => !document.documentElement.dataset.sMotion && !document.documentElement.dataset.sJs, null, { timeout: 4000 });
    assert.deepEqual(await failedPage.locator('.s-loja').evaluateAll(els => els.map(el => el.getBoundingClientRect().height > 0)), [true, true, true], 'Failed module: all three stores');
    assert.equal(await failedPage.locator('.s-rail li:last-child').evaluate(el => getComputedStyle(el, '::before').transform), 'none', 'Failed module: final state');
    await failedPage.screenshot({ path: path.join(output, 'module-fallback.png'), fullPage: true });
    report.errors = report.errors.filter(error => !/simples\/main\.js|net::ERR_FAILED/.test(error));
    const touch = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }); contexts.push(touch);
    const touchPage = await touch.newPage(); watch(touchPage); await transparency(touchPage, 'no-preference');
    await touchPage.goto(base); await touchPage.waitForFunction(() => document.documentElement.dataset.sJs === 'ready');
    await touchPage.locator('#tab-loja-c').tap();
    assert.ok(await touchPage.locator('#stop-loja-c .s-state-line').isVisible());
    await touchPage.locator('#stop-loja-c').evaluate(el => el.scrollIntoView({ block: 'center' })); await touchPage.waitForTimeout(1200);
    await touchPage.screenshot({ path: path.join(output, 'touch-loja-c-390x844.png') });
    const target = await touchPage.locator('#tab-loja-c').boundingBox();
    assert.ok(target.height >= 44, 'Touch target >= 44px');
    report.checks.push('No-JS prerender complete with all three stores, failed module shows the final page, touch store switch, 44px targets');
    assert.deepEqual(report.errors, []); assert.deepEqual(report.externalRequests, []);
    report.passed = true; console.log(`Claridade simplificada ${variant.toUpperCase()} browser QA passed. Evidence: ${output}`);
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
