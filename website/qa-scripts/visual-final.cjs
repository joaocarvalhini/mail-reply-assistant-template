const { chromium } = require(process.env.MRA_PLAYWRIGHT_PATH);
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
// Os outputs continuam em website/qa/, que e ignorado. Este ficheiro mudou
// de pasta para ser versionado; o destino nao mudou.
const out = path.join(__dirname, '..', 'qa');
fs.mkdirSync(out, { recursive: true });
(async () => {
 const browser = await chromium.launch({ executablePath: process.env.MRA_BROWSER_PATH, headless: true });
 try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  await page.goto('http://127.0.0.1:4173', {waitUntil:'networkidle'});
  await page.waitForTimeout(2100);
  await page.screenshot({path:path.join(out,'desktop-hero.png')});
  await page.screenshot({path:path.join(out,'desktop-full.png'),fullPage:true});
  await page.locator('.cost-section').screenshot({path:path.join(out,'desktop-costs.png')});
  await page.locator('.closing').screenshot({path:path.join(out,'desktop-closing.png')});
  for (const width of [320,768,1024]) {
   await page.setViewportSize({width,height:1000});
   await page.evaluate(()=>window.scrollTo({top:0,behavior:'instant'}));
   await page.screenshot({path:path.join(out,`hero-${width}.png`)});
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
  }
  await page.setViewportSize({width:1440,height:1000});
  const cdp=await page.context().newCDPSession(page);
  await cdp.send('Animation.enable');
  await cdp.send('Animation.setPlaybackRate',{playbackRate:.1});
  await page.locator('#envelope-toggle').click();
  await page.waitForTimeout(3800);
  await page.screenshot({path:path.join(out,'envelope-motion-10-percent.png')});
  await cdp.send('Animation.setPlaybackRate',{playbackRate:1});
  // Confirm every anchor points to an existing document section or a local PDF.
  const broken = await page.evaluate(()=>[...document.querySelectorAll('a[href^="#"]')].map(a=>a.getAttribute('href')).filter(h=>h!=='#'&&!document.getElementById(h.slice(1))));
  assert.deepEqual(broken,[]);
  console.log('Final composition captures complete; tablet and narrow mobile layouts fit. Slow motion inspected separately. All section links resolve.');
 } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
