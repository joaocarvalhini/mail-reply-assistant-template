const {chromium}=require(process.env.MRA_PLAYWRIGHT_PATH||'playwright');
const fs=require('node:fs');const pass=process.env.MRA_ART_PASS||'1';const out=`website/qa/art-pass-${pass}`;fs.mkdirSync(out,{recursive:true});
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.MRA_BROWSER_PATH});
 const page=await browser.newPage();const report={errors:[],viewports:[]};
 page.on('pageerror',e=>report.errors.push(e.message));page.on('console',m=>{if(m.type()==='error')report.errors.push(m.text())});
 for(const [width,height] of [[1440,1000],[1920,1080],[1024,900],[768,1024],[390,844],[375,812]]){
  await page.setViewportSize({width,height});await page.goto('http://127.0.0.1:4173/dist/');await page.waitForTimeout(2300);
  await page.screenshot({path:`${out}/hero-${width}.png`});
  if(width===1440){
   for(const progress of [.3,.65,.92]){
    await page.evaluate(p=>{const h=document.querySelector('.hero-stage'),w=document.querySelector('.workflow'),header=parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--header-h'));const start=h.offsetTop+h.offsetHeight*.22,end=w.getBoundingClientRect().top+scrollY-header;scrollTo({top:start+(end-start)*p,behavior:'instant'})},progress);await page.waitForTimeout(400);await page.screenshot({path:`${out}/handoff-${progress}.png`});
   }
  }
  for(const step of [1,2,3,4,5]){await page.locator(`button[data-step="${step}"]`).click();await page.waitForTimeout(1200);if(width<900)await page.locator('.workflow-scene').scrollIntoViewIfNeeded();await page.screenshot({path:`${out}/workflow-${step}-${width}.png`})}
  report.viewports.push({width,height,scrollWidth:await page.evaluate(()=>document.documentElement.scrollWidth),hero:await page.locator('#hero-visual').evaluate(el=>({...el.dataset}))});
  if(width===1440){for(const id of ['integracoes','implementacao','custos','faq']){await page.locator('#'+id).scrollIntoViewIfNeeded();await page.waitForTimeout(1000);await page.screenshot({path:`${out}/${id}.png`})}}
  console.log('Captured '+width);
 }
 fs.writeFileSync(out+'/report.json',JSON.stringify(report,null,2));console.log(JSON.stringify(report));await browser.close();
})().catch(e=>{console.error(e);process.exitCode=1});
