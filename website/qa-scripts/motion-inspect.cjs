const {chromium}=require(process.env.MRA_PLAYWRIGHT_PATH||'playwright');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.MRA_BROWSER_PATH,headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000}});
 // QA only: slow procedural frames to approximately 10% of a 60 Hz display.
 await page.addInitScript(()=>{const request=window.requestAnimationFrame.bind(window),cancel=window.cancelAnimationFrame.bind(window),pending=new Map();let id=0;window.requestAnimationFrame=callback=>{const key=++id;pending.set(key,{timer:setTimeout(()=>{const item=pending.get(key);if(item)item.frame=request(t=>{pending.delete(key);callback(t)})},150)});return key};window.cancelAnimationFrame=key=>{const item=pending.get(key);if(item){clearTimeout(item.timer);cancel(item.frame);pending.delete(key)}}});
 const client=await page.context().newCDPSession(page);await client.send('Animation.enable');await client.send('Animation.setPlaybackRate',{playbackRate:.1});
 await page.goto('http://127.0.0.1:4173/dist/');
 for(const frames of [3,12,35,95]){await page.waitForFunction(n=>Number(document.querySelector('#hero-visual').dataset.webglFrames)>=n,frames);await page.screenshot({path:`website/qa/redesign/motion-10percent-${frames}.png`})}
 await page.locator('[data-hero-state="draft"]').click();await page.waitForTimeout(1600);await page.screenshot({path:'website/qa/redesign/hero-draft-desktop.png'});
 await browser.close();console.log('Captured 10% motion and draft state');
})().catch(e=>{console.error(e);process.exitCode=1});
