/* Brand lab (exploração de símbolo, 25/09/2026) — evidência de browser.
   Serve a pasta website/ e abre /brand-lab/ (MRA_BRAND_LAB_URL muda o endereço). Guarda capturas e
   report.json em qa/brand-lab/ (MRA_QA_OUTPUT), ignorado pelo Git. O laboratório não entra no build. */
const { chromium } = require(process.env.MRA_PLAYWRIGHT_PATH || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const base = process.env.MRA_BRAND_LAB_URL || 'http://127.0.0.1:4173/brand-lab/';
const output = path.resolve(process.env.MRA_QA_OUTPUT || path.join(__dirname, '../qa/brand-lab'));
for (const dir of ['', 'viewports', 'close', 'states', 'motion', 'a11y']) fs.mkdirSync(path.join(output, dir), { recursive: true });
const shot = name => path.join(output, name);
const report = { base, viewports: [], checks: [], contrast: {}, motion: {}, errors: [], externalRequests: [] };
const viewports = [[1920, 1080], [1440, 900], [1280, 800], [1024, 768], [768, 1024], [390, 844], [375, 812], [360, 800], [320, 700]];
const ids = ['a', 'b', 'c', 'd'];
const MAGENTA = ['rgb(214, 31, 105)', 'rgb(236, 77, 141)', 'rgb(168, 21, 79)', 'rgb(179, 23, 90)', 'rgb(240, 98, 156)', 'rgb(244, 120, 171)', 'rgb(161, 19, 76)'];
const check = (name, ok, detail) => { report.checks.push({ name, ok: Boolean(ok), ...(detail === undefined ? {} : { detail }) }); assert.ok(ok, `${name}: ${JSON.stringify(detail)}`); };

async function transparency(page, value) {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-transparency', value }] });
}

async function open(browser, [width, height], options = {}) {
  const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: options.dpr || 1, reducedMotion: options.reducedMotion || 'no-preference' });
  const page = await context.newPage();
  page.on('console', message => { if (message.type() === 'error') report.errors.push(`${width}: ${message.text()}`); });
  page.on('pageerror', error => report.errors.push(`${width}: ${error}`));
  page.on('request', request => {
    const url = new URL(request.url());
    if (url.protocol !== 'data:' && !['127.0.0.1', 'localhost'].includes(url.hostname)) report.externalRequests.push(request.url());
  });
  // Nesta máquina o Chrome reporta reduced-transparency; os materiais revêem-se sem essa preferência.
  await transparency(page, options.transparency || 'no-preference');
  if (options.forcedColors) await page.emulateMedia({ forcedColors: 'active' });
  await page.goto(base);
  await page.waitForFunction(() => document.documentElement.dataset.ready === '1'
    && [...document.images].every(image => image.complete && image.naturalWidth > 0)
    && [...document.querySelectorAll('canvas[data-src]')].every(canvas => canvas.dataset.ready === '1'));
  await page.evaluate(() => document.fonts.ready);
  return { context, page };
}

// Capturas de elementos sem o cabeçalho fixo por cima.
const still = page => page.addStyleTag({ content: '.lab-top{position:static!important}' });
const running = page => page.evaluate(() => document.getAnimations().filter(animation => animation.playState === 'running').length);

// AA medido no DOM: cada cor de texto contra as cores a que o fundo pode compor (preenchimentos e paragens de gradiente).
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
    if (!element || element === document.documentElement) return [[241, 245, 249, 1], [230, 237, 243, 1]];
    if (cache.has(element)) return cache.get(element);
    const style = getComputedStyle(element);
    const own = [...parse(style.backgroundColor).filter(color => color[3] > 0), ...(style.backgroundImage.includes('gradient') ? parse(style.backgroundImage) : [])];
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

// O magenta pertence à decisão humana: todo o magenta (HTML e SVG em linha) vive dentro de [data-decisao].
function magentaAudit(colors) {
  const offenders = [];
  for (const element of document.querySelectorAll('body *')) {
    const inSvg = element instanceof SVGElement;
    const style = getComputedStyle(element);
    const values = inSvg
      ? [element.getAttribute('fill'), element.getAttribute('stroke'), element.getAttribute('stop-color'), style.fill, style.stroke, style.stopColor]
      : [style.color, style.backgroundColor, style.borderTopColor, style.borderLeftColor, style.outlineColor, style.textDecorationColor, style.backgroundImage];
    const hit = values.filter(Boolean).some(value => colors.some(color => value.toLowerCase().includes(color)) || /#(d61f69|ec4d8d|a8154f|b3175a|f0629c|f478ab|a1134c)/i.test(value));
    if (!hit) continue;
    if (!inSvg && colors.some(color => style.color === color) && ![...element.childNodes].some(node => node.nodeType === 3 && node.textContent.trim())) continue;
    if (!element.closest('[data-decisao]')) offenders.push((element.getAttribute('class') || element.tagName).toString().slice(0, 40));
  }
  return offenders;
}

(async () => {
  const browser = await chromium.launch({ headless: true, ...(process.env.MRA_BROWSER_PATH ? { executablePath: process.env.MRA_BROWSER_PATH } : {}) });

  // 1. Todas as larguras: sem overflow, quatro direções, imagens e rasters prontos, nada a mexer em repouso.
  for (const viewport of viewports) {
    const { context, page } = await open(browser, viewport);
    const facts = await page.evaluate(() => ({
      overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      directions: document.querySelectorAll('section.dir').length,
      objects: document.querySelectorAll('svg.obj').length,
      images: document.images.length,
      height: document.documentElement.scrollHeight,
    }));
    await page.waitForTimeout(400);
    facts.runningAtRest = await running(page);
    report.viewports.push({ viewport: viewport.join('x'), ...facts });
    check(`${viewport.join('x')} sem overflow horizontal`, facts.overflow <= 0, facts.overflow);
    check(`${viewport.join('x')} quatro direções`, facts.directions === 4, facts.directions);
    check(`${viewport.join('x')} nada a mexer em repouso`, facts.runningAtRest === 0, facts.runningAtRest);
    await page.screenshot({ path: shot(`viewports/${viewport.join('x')}.png`) });
    await context.close();
  }

  // 2. Desktop 1440: página inteira, contraste, magenta, grandes planos.
  {
    const { context, page } = await open(browser, [1440, 900]);
    report.contrast['1440x900'] = await page.evaluate(contrastAudit);
    check('AA a 1440', report.contrast['1440x900'].failures.length === 0, report.contrast['1440x900'].failures);
    const magenta = await page.evaluate(magentaAudit, MAGENTA);
    check('magenta só na decisão (1440)', magenta.length === 0, magenta);
    await still(page);
    await page.screenshot({ path: shot('desktop-full.png'), fullPage: true });
    await page.locator('#comparar').screenshot({ path: shot('comparar.png') });
    await page.locator('#recomendacao').screenshot({ path: shot('recomendacao.png') });
    await page.locator('#eliminados').screenshot({ path: shot('eliminados.png') });
    for (const id of ids) {
      await page.locator(`#dir-${id} .hero-test`).screenshot({ path: shot(`close/${id}-hero.png`) });
      await page.locator(`#dir-${id} .hdr-tests`).screenshot({ path: shot(`close/${id}-header.png`) });
      await page.locator(`#dir-${id} .states`).screenshot({ path: shot(`states/${id}-estados.png`) });
      await page.locator(`#dir-${id} .film`).screenshot({ path: shot(`motion/${id}-passo-a-passo.png`) });
      await page.locator(`#dir-${id} .critique`).screenshot({ path: shot(`close/${id}-autocritica.png`) });
    }
    // Teclado: os estados do objeto grande mudam por Enter.
    await page.locator('#dir-b [data-set-state="incerteza"]').focus();
    await page.keyboard.press('Enter');
    const keyboard = await page.evaluate(() => ({ pressed: document.querySelector('#dir-b [data-set-state="incerteza"]').getAttribute('aria-pressed'), state: document.querySelector('#dir-b svg[data-switch]').dataset.state }));
    check('estados por teclado', keyboard.pressed === 'true' && keyboard.state === 'incerteza', keyboard);
    // O favicon deste separador passa a ser o da direção escolhida.
    await page.locator('[data-favicon="a"]').click();
    const icon = await page.evaluate(() => document.querySelector('link[rel="icon"]').href.slice(0, 26));
    check('favicon no separador', icon.startsWith('data:image/svg+xml'), icon);
    await context.close();
  }

  // 3. Grandes planos a DPR 2: os sinais, os tamanhos, os ícones, o monocromático, o nome e a comparação.
  {
    const { context, page } = await open(browser, [1440, 900], { dpr: 2 });
    await still(page);
    await page.locator('.noname-all').screenshot({ path: shot('close/sem-nome.png') });
    await page.locator('.lineup').screenshot({ path: shot('close/objetos.png') });
    for (const id of ids) {
      const panels = page.locator(`#dir-${id} .panels > .panel`);
      await page.locator(`#dir-${id} .dir-top`).screenshot({ path: shot(`close/${id}-objeto.png`) });
      await panels.nth(0).screenshot({ path: shot(`close/${id}-tamanhos-128-32-16.png`) });
      await panels.nth(1).screenshot({ path: shot(`close/${id}-app-icon-favicon.png`) });
      await panels.nth(2).screenshot({ path: shot(`close/${id}-monocromatico.png`) });
      await panels.nth(3).screenshot({ path: shot(`close/${id}-com-o-nome.png`) });
    }
    const rows = ['objeto', '128', '32', '16', '16-ampliado', 'monocromatico', 'app-icon', 'separador', 'com-o-nome', 'header'];
    const found = await page.locator('#comparar .cmp-row').count();
    check('comparação com todas as linhas', found === rows.length, found);
    for (const [index, name] of rows.entries()) await page.locator('#comparar .cmp-row').nth(index).screenshot({ path: shot(`close/comparar-${name}.png`) });
    await page.locator('#comparar .scores').screenshot({ path: shot('close/comparar-tabela.png') });
    await context.close();
  }

  // 4. Mobile 390: página inteira, contraste, magenta e os momentos principais.
  {
    const { context, page } = await open(browser, [390, 844]);
    report.contrast['390x844'] = await page.evaluate(contrastAudit);
    check('AA a 390', report.contrast['390x844'].failures.length === 0, report.contrast['390x844'].failures);
    const magenta = await page.evaluate(magentaAudit, MAGENTA);
    check('magenta só na decisão (390)', magenta.length === 0, magenta);
    await page.screenshot({ path: shot('mobile-full.png'), fullPage: true });
    await page.locator('.lineup').screenshot({ path: shot('close/mobile-objetos.png') });
    for (const id of ids) {
      await page.locator(`#dir-${id} .dir-top`).screenshot({ path: shot(`close/mobile-${id}-objeto.png`) });
      await page.locator(`#dir-${id} .hero-test`).screenshot({ path: shot(`close/mobile-${id}-hero.png`) });
      await page.locator(`#dir-${id} .hdr-tests`).screenshot({ path: shot(`close/mobile-${id}-header.png`) });
    }
    await page.locator('#comparar').screenshot({ path: shot('mobile-comparar.png') });
    await context.close();
  }

  // 5. Movimento: cada sequência corre uma vez, passa por estados intermédios e acaba em silêncio (≤ 2,4 s).
  {
    const { context, page } = await open(browser, [1440, 900]);
    await still(page);
    const frames = { claro: [60, 400, 860, 1450, 2700], incerteza: [60, 420, 900, 1500, 2600], confirmacao: [30, 260, 1200] };
    for (const id of ids) {
      const stage = page.locator(`.motion-all .motion[data-dir="${id}"] .motion-stage`);
      await stage.scrollIntoViewIfNeeded();
      for (const [scenario, times] of Object.entries(frames)) {
        const started = Date.now();
        await page.evaluate(([dir, s]) => { window.__done = false; window.brandLab.play(dir, s).then(() => { window.__done = true; }); }, [id, scenario]);
        const states = [];
        for (const [index, at] of times.entries()) {
          const wait = at - (Date.now() - started);
          if (wait > 0) await page.waitForTimeout(wait);
          states.push(await stage.evaluate(node => node.querySelector('svg').dataset.state));
          await stage.screenshot({ path: shot(`motion/${id}-${scenario}-${index + 1}.png`) });
        }
        await page.waitForFunction(() => window.__done === true);
        const last = await page.evaluate(([dir, s]) => window.brandLab.sequences[dir][s].at(-1), [id, scenario]);
        const final = await stage.evaluate(node => node.querySelector('svg').dataset.state);
        check(`${id} ${scenario}: estado final`, final === last[1], { final, expected: last[1] });
        check(`${id} ${scenario}: silêncio depois`, await running(page) === 0);
        if (scenario === 'claro') check(`${id} claro: estados intermédios`, new Set(states).size >= 3, states);
        // Uma segunda passagem, sem capturas pelo meio: 2,4 s depois do evento já nada se mexe.
        const again = Date.now();
        await page.evaluate(([dir, s]) => window.brandLab.play(dir, s), [id, scenario]);
        await page.waitForTimeout(Math.max(0, 2400 - (Date.now() - again)));
        const stillAt = await running(page);
        report.motion[`${id}-${scenario}`] = { states, final, lastStepAt: last[0], runningAt2400ms: stillAt };
        check(`${id} ${scenario}: acaba em ≤ 2,4 s`, stillAt === 0, stillAt);
        await page.waitForTimeout(300);
      }
    }
    await context.close();
  }

  // 6. Movimento reduzido: os botões mostram logo o estado final, sem animação.
  {
    const { context, page } = await open(browser, [1440, 900], { reducedMotion: 'reduce' });
    await still(page);
    await page.locator('.motion-all .motion[data-dir="a"] [data-play="incerteza"]').click();
    await page.waitForTimeout(60);
    const state = await page.evaluate(() => document.querySelector('.motion-all .motion[data-dir="a"] svg').dataset.state);
    check('reduced-motion: estado final imediato', state === 'incerteza', state);
    check('reduced-motion: nada a mexer', await running(page) === 0);
    await page.locator('#movimento').screenshot({ path: shot('a11y/reduced-motion.png') });
    await context.close();
  }

  // 7. Transparência reduzida: vidro opaco, sem blur no cabeçalho.
  {
    const { context, page } = await open(browser, [1440, 900], { transparency: 'reduce' });
    const facts = await page.evaluate(() => ({ stop: getComputedStyle(document.querySelector('svg.obj .gs')).stopOpacity, header: getComputedStyle(document.querySelector('.lab-top')).backdropFilter }));
    check('reduced-transparency: vidro opaco', facts.stop === '1' && facts.header === 'none', facts);
    await still(page);
    await page.locator('.lineup').screenshot({ path: shot('a11y/reduced-transparency.png') });
    await context.close();
  }

  // 8. Cores forçadas: contornos do sistema, a decisão em Highlight, efeitos fora.
  {
    const { context, page } = await open(browser, [1440, 900], { forcedColors: true });
    const facts = await page.evaluate(() => ({ forced: matchMedia('(forced-colors: active)').matches, effects: getComputedStyle(document.querySelector('svg.obj .fx')).display }));
    check('forced-colors: efeitos desligados', facts.forced && facts.effects === 'none', facts);
    await still(page);
    await page.locator('.lineup').screenshot({ path: shot('a11y/forced-colors-objetos.png') });
    await page.locator('#dir-a .dir-top').screenshot({ path: shot('a11y/forced-colors-a.png') });
    await page.locator('#comparar .cmp-row').nth(3).screenshot({ path: shot('a11y/forced-colors-16.png') });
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
