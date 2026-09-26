/* Brand lab, ronda 4 (intervalo / limiar a partir da 3·2) — evidência de browser.
   Abre /brand-lab/round-4/ (MRA_BRAND_LAB_R4_URL muda o endereço). Guarda capturas e report.json em
   qa/brand-lab-r4/ (MRA_QA_OUTPUT), ignorado pelo Git. O laboratório não entra no build. */
const { chromium } = require(process.env.MRA_PLAYWRIGHT_PATH || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const base = process.env.MRA_BRAND_LAB_R4_URL || 'http://127.0.0.1:4173/brand-lab/round-4/';
const output = path.resolve(process.env.MRA_QA_OUTPUT || path.join(__dirname, '../qa/brand-lab-r4'));
const ids = ['abrigo', 'suave', 'fenda'];
for (const dir of ['', 'viewports', 'sheets', 'motion', 'a11y', 'close', ...ids.map(id => `refinements/${id}`)]) fs.mkdirSync(path.join(output, dir), { recursive: true });
const shot = name => path.join(output, name);
const report = { base, viewports: [], checks: [], contrast: {}, motion: {}, boundary: {}, errors: [], externalRequests: [] };
const viewports = [[1920, 1080], [1440, 900], [1280, 800], [1024, 768], [768, 1024], [390, 844], [375, 812], [360, 800], [320, 700]];
const sheets = ['intervalo', 'silhuetas', 'pixeis', 'monocromatico', 'objetos', 'movimento', 'vs-controlo', 'vs-original'];
const MAGENTA = ['rgb(214, 31, 105)', 'rgb(236, 77, 141)', 'rgb(168, 21, 79)', 'rgb(240, 98, 156)'];
const check = (name, ok, detail) => { report.checks.push({ name, ok: Boolean(ok), ...(detail === undefined ? {} : { detail }) }); assert.ok(ok, `${name}: ${JSON.stringify(detail)}`); };

async function open(browser, [width, height], options = {}) {
  const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: options.dpr || 1, reducedMotion: options.reducedMotion || 'no-preference' });
  const page = await context.newPage();
  page.on('console', message => { if (message.type() === 'error') report.errors.push(`${width}: ${message.text()}`); });
  page.on('pageerror', error => report.errors.push(`${width}: ${error}`));
  page.on('request', request => {
    const url = new URL(request.url());
    if (url.protocol !== 'data:' && !['127.0.0.1', 'localhost'].includes(url.hostname)) report.externalRequests.push(request.url());
  });
  // Nesta máquina o Chrome pode reportar reduced-transparency; os materiais revêem-se sem essa preferência.
  const cdp = await context.newCDPSession(page);
  await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-transparency', value: options.transparency || 'no-preference' }] });
  if (options.forcedColors) await page.emulateMedia({ forcedColors: 'active' });
  await page.goto(base);
  await page.waitForFunction(() => document.documentElement.dataset.ready === '1'
    && [...document.images].every(image => image.complete && image.naturalWidth > 0)
    && [...document.querySelectorAll('canvas[data-src]')].every(canvas => canvas.dataset.ready === '1'));
  await page.evaluate(() => document.fonts.ready);
  return { context, page };
}
const still = page => page.addStyleTag({ content: '.lab-top{position:static!important}' });
const running = page => page.evaluate(() => document.getAnimations().filter(animation => animation.playState === 'running').length);

function contrastAudit() {
  const parse = value => [...value.matchAll(/rgba?\(([^)]+)\)/g)].map(match => { const [r, g, b, a = 1] = match[1].split(/[ ,/]+/).filter(Boolean).map(Number); return [r, g, b, a]; });
  const over = (top, bottom) => top.slice(0, 3).map((c, i) => c * top[3] + bottom[i] * (1 - top[3])).concat(1);
  const lum = ([r, g, b]) => [r, g, b].map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }).reduce((s, v, i) => s + v * [.2126, .7152, .0722][i], 0);
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + .05) / (y + .05); };
  const cache = new Map();
  function backgrounds(element) {
    if (!element || element === document.documentElement) return [[241, 245, 249, 1], [230, 237, 243, 1]];
    if (cache.has(element)) return cache.get(element);
    const style = getComputedStyle(element);
    const own = [...parse(style.backgroundColor).filter(c => c[3] > 0), ...(style.backgroundImage.includes('gradient') ? parse(style.backgroundImage) : [])];
    const below = backgrounds(element.parentElement);
    let result = below;
    if (own.length) { const all = own.flatMap(c => below.map(u => over(c, u))); all.sort((a, b) => lum(a) - lum(b)); result = [all[0], all.at(-1)]; }
    cache.set(element, result);
    return result;
  }
  const failures = []; let nodes = 0, minimum = 99;
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const element = walker.currentNode.parentElement, label = walker.currentNode.textContent.trim();
    if (!label || element.closest('[aria-hidden="true"], svg, script, style, noscript, .skip') || !element.getClientRects().length) continue;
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

function magentaAudit(colors) {
  const offenders = [];
  for (const element of document.querySelectorAll('body *')) {
    const inSvg = element instanceof SVGElement;
    const style = getComputedStyle(element);
    const values = inSvg
      ? [element.getAttribute('fill'), element.getAttribute('stroke'), element.getAttribute('stop-color'), style.fill, style.stroke, style.stopColor]
      : [style.color, style.backgroundColor, style.borderTopColor, style.borderLeftColor, style.outlineColor, style.textDecorationColor, style.backgroundImage];
    const hit = values.filter(Boolean).some(value => colors.some(color => value.toLowerCase().includes(color)) || /#(d61f69|ec4d8d|a8154f|f0629c)/i.test(value));
    if (!hit) continue;
    if (!inSvg && colors.some(color => style.color === color) && ![...element.childNodes].some(node => node.nodeType === 3 && node.textContent.trim())) continue;
    if (!element.closest('[data-decisao]')) offenders.push((element.getAttribute('class') || element.tagName).toString().slice(0, 40));
  }
  return offenders;
}

(async () => {
  const browser = await chromium.launch({ headless: true, ...(process.env.MRA_BROWSER_PATH ? { executablePath: process.env.MRA_BROWSER_PATH } : {}) });

  // 1. Todas as larguras: sem overflow, três finalistas, oito folhas, estudos e portão, nada a mexer em repouso.
  for (const viewport of viewports) {
    const { context, page } = await open(browser, viewport);
    const facts = await page.evaluate(names => ({
      overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      refinements: document.querySelectorAll('section.dir').length,
      sheets: names.filter(n => document.getElementById(n)).length,
      search: Boolean(document.getElementById('estudos')), gate: Boolean(document.getElementById('portao')),
      objects: document.querySelectorAll('svg.obj3').length,
      height: document.documentElement.scrollHeight,
    }), sheets);
    await page.waitForTimeout(400);
    facts.runningAtRest = await running(page);
    report.viewports.push({ viewport: viewport.join('x'), ...facts });
    check(`${viewport.join('x')} sem overflow`, facts.overflow <= 0, facts.overflow);
    check(`${viewport.join('x')} três finalistas, oito folhas, estudos e portão`, facts.refinements === 3 && facts.sheets === 8 && facts.search && facts.gate, facts);
    check(`${viewport.join('x')} nada a mexer em repouso`, facts.runningAtRest === 0, facts.runningAtRest);
    await page.screenshot({ path: shot(`viewports/${viewport.join('x')}.png`) });
    await context.close();
  }

  // 2. Desktop: página inteira, contraste, magenta, cada entregável de cada refinamento, folhas, teclado, favicon.
  {
    const { context, page } = await open(browser, [1440, 900]);
    report.contrast['1440x900'] = await page.evaluate(contrastAudit);
    check('AA a 1440', report.contrast['1440x900'].failures.length === 0, report.contrast['1440x900'].failures);
    const magenta = await page.evaluate(magentaAudit, MAGENTA);
    check('magenta só na decisão (1440)', magenta.length === 0, magenta);
    await still(page);
    await page.screenshot({ path: shot('desktop-full.png'), fullPage: true });
    await page.locator('#inicio').screenshot({ path: shot('intro.png') });
    await page.locator('#estudos').screenshot({ path: shot('estudos.png') });
    await page.locator('#portao').screenshot({ path: shot('portao.png') });
    for (const name of sheets) await page.locator(`#${name}`).screenshot({ path: shot(`sheets/${name}.png`) });
    const wide = ['intervalo-de-perto', 'marco-de-perto', 'header', 'hero', 'estados', 'movimento', 'autocritica'];
    const panels = ['silhueta-contorno-mono', '128-32-16', 'favicon-app-icon', 'com-o-nome'];
    for (const id of ids) {
      await page.locator(`#${id} .dir-top`).screenshot({ path: shot(`refinements/${id}/objeto.png`) });
      for (const [i, name] of panels.entries()) await page.locator(`#${id} .panels > .panel`).nth(i).screenshot({ path: shot(`refinements/${id}/${name}.png`) });
      for (const [i, name] of wide.entries()) await page.locator(`#${id} > .panel-wide`).nth(i).screenshot({ path: shot(`refinements/${id}/${name}.png`) });
    }
    await page.locator('#abrigo [data-set-state="incerteza"]').focus();
    await page.keyboard.press('Enter');
    const keyboard = await page.evaluate(() => ({ pressed: document.querySelector('#abrigo [data-set-state="incerteza"]').getAttribute('aria-pressed'), state: document.querySelector('#abrigo svg[data-switch]').dataset.state }));
    check('estados por teclado', keyboard.pressed === 'true' && keyboard.state === 'incerteza', keyboard);
    await page.locator('[data-favicon="abrigo"]').click();
    const icon = await page.evaluate(() => document.querySelector('link[rel="icon"]').href.slice(0, 26));
    check('favicon no separador', icon.startsWith('data:image/svg+xml'), icon);
    await context.close();
  }

  // 3. Grandes planos a DPR 2.
  {
    const { context, page } = await open(browser, [1440, 900], { dpr: 2 });
    await still(page);
    await page.locator('.noname-all').screenshot({ path: shot('close/sem-nome-e-silhuetas.png') });
    await page.locator('.lineup').screenshot({ path: shot('close/objetos.png') });
    for (const id of ids) {
      await page.locator(`#${id} .dir-top`).screenshot({ path: shot(`close/${id}-objeto.png`) });
      await page.locator(`#${id} .panels > .panel`).nth(1).screenshot({ path: shot(`close/${id}-128-32-16.png`) });
      await page.locator(`#${id} > .panel-wide`).nth(0).screenshot({ path: shot(`close/${id}-intervalo.png`) });
      await page.locator(`#${id} > .panel-wide`).nth(1).screenshot({ path: shot(`close/${id}-marco.png`) });
    }
    await page.locator('#silhuetas .trio').screenshot({ path: shot('close/silhuetas-2x.png') });
    await page.locator('#pixeis .trio').screenshot({ path: shot('close/16-32-2x.png') });
    await page.locator('#intervalo .trio').screenshot({ path: shot('close/intervalo-2x.png') });
    await page.locator('#monocromatico .trio').screenshot({ path: shot('close/mono-2x.png') });
    await page.locator('#vs-controlo .cmp').screenshot({ path: shot('close/vs-controlo-2x.png') });
    await page.locator('#vs-original .cmp').screenshot({ path: shot('close/vs-original-2x.png') });
    await context.close();
  }

  // 4. Mobile 390.
  {
    const { context, page } = await open(browser, [390, 844]);
    report.contrast['390x844'] = await page.evaluate(contrastAudit);
    check('AA a 390', report.contrast['390x844'].failures.length === 0, report.contrast['390x844'].failures);
    const magenta = await page.evaluate(magentaAudit, MAGENTA);
    check('magenta só na decisão (390)', magenta.length === 0, magenta);
    await page.screenshot({ path: shot('mobile-full.png'), fullPage: true });
    await page.locator('.lineup').screenshot({ path: shot('close/mobile-objetos.png') });
    for (const id of ids) await page.locator(`#${id} .hero-test`).screenshot({ path: shot(`close/mobile-${id}-hero.png`) });
    await context.close();
  }

  // 5. Movimento: estados intermédios, estado final, silêncio em ≤ 2,4 s — e a lente nunca passa da paragem.
  {
    const { context, page } = await open(browser, [1440, 900]);
    await still(page);
    const frames = { claro: [60, 360, 700, 1300, 2300], incerteza: [60, 360, 900, 1500, 2300], confirmacao: [30, 400, 1200] };
    for (const id of ids) {
      const stage = page.locator(`#movimento .motion[data-dir="${id}"] .motion-stage`);
      await stage.scrollIntoViewIfNeeded();
      for (const [scenario, times] of Object.entries(frames)) {
        await page.evaluate(([dir, s]) => {
          window.__done = false; window.__edges = [];
          const sample = () => { if (window.__done) return; window.__edges.push(window.brandLab4.lensEdge(dir)); requestAnimationFrame(sample); };
          window.brandLab4.play(dir, s).then(() => { window.__done = true; });
          requestAnimationFrame(sample);
        }, [id, scenario]);
        const started = Date.now(), states = [];
        for (const [index, at] of times.entries()) {
          const wait = at - (Date.now() - started);
          if (wait > 0) await page.waitForTimeout(wait);
          states.push(await stage.evaluate(node => node.querySelector('svg').dataset.state));
          await stage.screenshot({ path: shot(`motion/${id}-${scenario}-${index + 1}.png`) });
        }
        await page.waitForFunction(() => window.__done === true);
        const expected = await page.evaluate(s => window.brandLab4.sequences[s].at(-1)[1], scenario);
        const final = await stage.evaluate(node => node.querySelector('svg').dataset.state);
        const edges = await page.evaluate(() => window.__edges);
        const rest = await stage.evaluate(node => Number(node.querySelector('svg').dataset.rear));
        const maxRear = Math.max(...edges.map(e => e.rear)), face = edges[0].face;
        report.boundary[`${id}-${scenario}`] = { samples: edges.length, maxRear: Number(maxRear.toFixed(2)), rest, face };
        check(`${id} ${scenario}: estado final`, final === expected, { final, expected });
        check(`${id} ${scenario}: silêncio depois`, await running(page) === 0);
        check(`${id} ${scenario}: a lente nunca passa da paragem (${edges.length} amostras)`, edges.length > 20 && maxRear <= rest + .01 && maxRear < face, report.boundary[`${id}-${scenario}`]);
        if (scenario === 'incerteza') {
          const reach = await stage.evaluate(node => [...node.querySelectorAll('.rays-out path')].map(p => Number(getComputedStyle(p).strokeDashoffset.replace('px', ''))));
          check(`${id} incerteza: nenhuma luz chega ao marco`, reach.length > 0 && reach.every(v => v >= .99), reach);
        }
        if (scenario === 'claro') {
          const reach = await stage.evaluate(node => [...node.querySelectorAll('.rays-out path')].map(p => Number(getComputedStyle(p).strokeDashoffset.replace('px', ''))));
          check(`${id} claro: a luz chega ao marco`, reach.length > 0 && reach.every(v => v <= .01), reach);
        }
        if (scenario !== 'confirmacao') check(`${id} ${scenario}: estados intermédios`, new Set(states).size >= 3, states);
        else check(`${id} confirmação: a lente não se mexe`, edges.every(e => Math.abs(e.rear - rest) < .01), report.boundary[`${id}-${scenario}`]);
        const again = Date.now();
        await page.evaluate(([dir, s]) => window.brandLab4.play(dir, s), [id, scenario]);
        await page.waitForTimeout(Math.max(0, 2400 - (Date.now() - again)));
        const stillAt = await running(page);
        report.motion[`${id}-${scenario}`] = { states, final, runningAt2400ms: stillAt };
        check(`${id} ${scenario}: acaba em ≤ 2,4 s`, stillAt === 0, stillAt);
        await page.waitForTimeout(300);
      }
    }
    await page.locator('#movimento').screenshot({ path: shot('sheets/movimento-final.png') });
    await context.close();
  }

  // 6. Movimento reduzido.
  {
    const { context, page } = await open(browser, [1440, 900], { reducedMotion: 'reduce' });
    await still(page);
    await page.locator('#movimento .motion[data-dir="abrigo"] [data-play="incerteza"]').click();
    await page.waitForTimeout(60);
    const state = await page.evaluate(() => document.querySelector('#movimento .motion[data-dir="abrigo"] svg').dataset.state);
    check('reduced-motion: estado final imediato', state === 'incerteza', state);
    check('reduced-motion: nada a mexer', await running(page) === 0);
    await page.locator('#movimento').screenshot({ path: shot('a11y/reduced-motion.png') });
    await context.close();
  }

  // 7. Transparência reduzida.
  {
    const { context, page } = await open(browser, [1440, 900], { transparency: 'reduce' });
    const facts = await page.evaluate(() => ({ stop: getComputedStyle(document.querySelector('svg.obj3 .gs')).stopOpacity, header: getComputedStyle(document.querySelector('.lab-top')).backdropFilter }));
    check('reduced-transparency: vidro opaco', facts.stop === '1' && facts.header === 'none', facts);
    await still(page);
    await page.locator('.lineup').screenshot({ path: shot('a11y/reduced-transparency.png') });
    await context.close();
  }

  // 8. Cores forçadas.
  {
    const { context, page } = await open(browser, [1440, 900], { forcedColors: true });
    const facts = await page.evaluate(() => ({ forced: matchMedia('(forced-colors: active)').matches, effects: getComputedStyle(document.querySelector('svg.obj3 .fx')).display }));
    check('forced-colors: efeitos desligados', facts.forced && facts.effects === 'none', facts);
    await still(page);
    await page.locator('.lineup').screenshot({ path: shot('a11y/forced-colors-objetos.png') });
    await page.locator('#silhuetas .trio').screenshot({ path: shot('a11y/forced-colors-silhuetas.png') });
    await context.close();
  }

  check('zero erros na consola', report.errors.length === 0, report.errors);
  check('zero pedidos externos', report.externalRequests.length === 0, report.externalRequests);
  report.passed = true;
  fs.writeFileSync(shot('report.json'), JSON.stringify(report, null, 2));
  await browser.close();
  console.log(JSON.stringify({ passed: true, checks: report.checks.length, output }));
})().catch(error => {
  report.passed = false;
  report.failure = String(error && error.stack || error);
  fs.writeFileSync(shot('report.json'), JSON.stringify(report, null, 2));
  console.error(error);
  process.exit(1);
});
