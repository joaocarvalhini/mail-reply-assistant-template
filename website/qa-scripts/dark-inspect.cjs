const {chromium}=require(process.env.MRA_PLAYWRIGHT_PATH||'playwright');
const fs=require('node:fs');const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.MRA_BROWSER_PATH,headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1000},deviceScaleFactor:1});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));page.on('console',m=>{if(m.type()==='error')errors.push(m.text())});
 await page.goto('http://127.0.0.1:4173');await page.waitForTimeout(3000);await page.screenshot({path:'website/qa/dark-hero-1440.png'});
 console.log(JSON.stringify({errors,hero:await page.locator('#hero-visual').evaluate(el=>({...el.dataset})),scrollWidth:await page.evaluate(()=>document.documentElement.scrollWidth)}));
 for(const step of [0,2,5]){
  await page.locator(`[data-step="${step}"]`).filter({has:page.locator('span')}).first().click();await page.waitForTimeout(1600);
  await page.screenshot({path:`website/qa/dark-workflow-${step}.png`});
 }
 await page.locator('#custos').scrollIntoViewIfNeeded();await page.screenshot({path:'website/qa/dark-costs.png'});
 await page.setViewportSize({width:390,height:844});await page.goto('http://127.0.0.1:4173');await page.waitForTimeout(500);
 await page.screenshot({path:'website/qa/dark-hero-390.png'});await page.screenshot({path:'website/qa/dark-full-390.png',fullPage:true});
 console.log(JSON.stringify({mobileScrollWidth:await page.evaluate(()=>document.documentElement.scrollWidth),errors}));
 await browser.close();
})().catch(e=>{console.error(e);process.exitCode=1});
