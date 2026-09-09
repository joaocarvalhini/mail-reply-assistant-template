const {chromium}=require(process.env.MRA_PLAYWRIGHT_PATH||'playwright');
const fs=require('node:fs');
(async()=>{
 const out='website/qa/art-before';fs.mkdirSync(out,{recursive:true});
 const browser=await chromium.launch({headless:true,executablePath:process.env.MRA_BROWSER_PATH});
 const page=await browser.newPage();const report=[];
 for(const [width,height] of [[1440,1000],[1920,1080],[1024,900],[768,1024],[390,844],[375,812]]){
  await page.setViewportSize({width,height});await page.goto('http://127.0.0.1:4173/dist/');await page.waitForTimeout(2000);
  await page.screenshot({path:`${out}/hero-${width}.png`});
  for(const step of [2,5]){await page.locator(`button[data-step="${step}"]`).click();await page.waitForTimeout(1400);if(width<900)await page.locator('.workflow-scene').scrollIntoViewIfNeeded();await page.screenshot({path:`${out}/workflow-${step}-${width}.png`})}
  report.push({width,height,scrollWidth:await page.evaluate(()=>document.documentElement.scrollWidth)});
 }
 fs.writeFileSync(out+'/audit.json',JSON.stringify(report,null,2));await browser.close();console.log(JSON.stringify(report));
})().catch(e=>{console.error(e);process.exitCode=1});
