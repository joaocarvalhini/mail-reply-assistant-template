/* Browser regression: reload with restored scroll, including delayed JavaScript. */
const {chromium}=require(process.env.MRA_PLAYWRIGHT_PATH||'playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const base=process.env.MRA_SITE_URL||'http://127.0.0.1:4173/dist/';
const output=path.resolve(process.env.MRA_QA_OUTPUT||path.join(__dirname,'../qa/refresh-fix/final'));
fs.mkdirSync(output,{recursive:true});
const report={cases:[],errors:[],externalRequests:[]};
(async()=>{
 const browser=process.env.MRA_CDP_URL?await chromium.connectOverCDP(process.env.MRA_CDP_URL):await chromium.launch({headless:true,...(process.env.MRA_BROWSER_PATH?{executablePath:process.env.MRA_BROWSER_PATH}:{})});
 const context=await browser.newContext({deviceScaleFactor:1});
 const page=await context.newPage();
 let mainDelay=0;
 const delayMain=async route=>{if(mainDelay)await new Promise(resolve=>setTimeout(resolve,mainDelay));await route.continue()};
 // Keep interception stable while dynamic imports are in flight.
 await page.route('**/main.js',delayMain);
 const requests=[];
 page.on('pageerror',error=>report.errors.push(error.message));
 page.on('console',message=>{if(message.type()==='error')report.errors.push(message.text())});
 page.on('request',request=>{const url=request.url();requests.push(url);if(new URL(url).origin!==new URL(base).origin)report.externalRequests.push(url)});
 async function snapshot(){
  return page.evaluate(()=>{
   const host=document.querySelector('#hero-webgl'),paper=document.querySelector('#message-object'),projection=document.querySelector('.hero-paper-projection');
   return {y:scrollY,headerScrolled:document.querySelector('.site-header').classList.contains('scrolled'),renderer:document.querySelector('#hero-visual').dataset.renderer,canvases:host.querySelectorAll('canvas').length,hostVisible:getComputedStyle(host).visibility,projection:projection?.getBoundingClientRect().toJSON(),paper:paper.getBoundingClientRect().toJSON(),paperOpacity:getComputedStyle(paper).opacity,step:document.querySelector('#workflow-scene').dataset.step,approved:document.querySelector('#workflow-scene').classList.contains('is-approved'),overflow:document.documentElement.scrollWidth>innerWidth};
  });
 }
 async function capture(name){await page.screenshot({path:path.join(output,name+'.png')})}
 async function readyHero(){
  await page.waitForFunction(()=>document.querySelector('#hero-visual').classList.contains('webgl-ready')&&document.querySelector('#hero-visual').dataset.entry==='settled'&&getComputedStyle(document.querySelector('#hero-webgl')).visibility==='visible',null,{timeout:10000});
  await page.waitForTimeout(150);
 }
 async function transfer(progress){
  await page.evaluate(value=>{const stage=document.querySelector('.hero-stage'),workflow=document.querySelector('.workflow'),h=parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--header-h'));scrollTo({top:value===0?0:stage.offsetTop+(workflow.getBoundingClientRect().top+scrollY-h-stage.offsetTop)*value,behavior:'instant'})},progress);
  await page.waitForTimeout(180);
 }
 async function workflowStep(step){
  await page.evaluate(value=>{const workflow=document.querySelector('.workflow'),sticky=workflow.querySelector('.workflow-sticky'),h=parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--header-h'));scrollTo({top:workflow.getBoundingClientRect().top+scrollY-h+(workflow.offsetHeight-sticky.offsetHeight)*value/5,behavior:'instant'})},step);
  await page.waitForFunction(value=>document.querySelector('#workflow-scene').dataset.step===String(value),step);
 }
 async function reload(delayed){
  const position=await page.evaluate(()=>scrollY);
  mainDelay=delayed?900:0;
  await page.reload({waitUntil:'load'});
  await page.evaluate(()=>document.fonts.ready);
  // Native restoration can finish after load, especially with smooth scrolling.
  await page.waitForFunction(expected=>Math.abs(scrollY-expected)<=1,position,{timeout:10000});
  await page.waitForFunction(()=>document.querySelector('.site-header').classList.contains('scrolled')===(scrollY>10));
 }
 function continuous(before,after,label){
  report.failure={name:label,before,after};
  assert.ok(Math.abs(before.y-after.y)<=1,label+': preserves scroll');
  assert.equal(after.headerScrolled,after.y>10,label+': header reflects restored scroll');
  assert.equal(after.canvases,1,label+': one renderer');
  assert.equal(after.hostVisible,'visible',label+': paper remains visible');
  assert.equal(after.paperOpacity,'0',label+': no duplicate workflow paper');
  assert.ok(after.projection,label+': projected paper exists');
  for(const key of ['x','y','width','height'])assert.ok(Math.abs(before.projection[key]-after.projection[key])<8,label+': same paper position/size, '+key);
  assert.equal(after.approved,false);assert.equal(after.overflow,false);
  delete report.failure;
 }
 try{
  for(const [width,height] of [[1440,1000],[1920,1080],[1024,900]]){
   await page.setViewportSize({width,height});await page.goto(base);await readyHero();await page.waitForTimeout(1700);
   // Test the original failure first: the figure is offscreen, but its paper is not.
   for(const progress of [.75,0,.3,.55,.94]){
    await transfer(progress);await readyHero();
    const label=`reload-${width}-${progress}`,before=await snapshot();await capture(label+'-before');
    await reload(true);
    try{await readyHero()}catch(error){report.failure={name:label,state:await snapshot(),lifecycle:await page.evaluate(()=>({hidden:document.hidden,readyState:document.readyState,figure:{...document.querySelector('#hero-visual').dataset},stage:document.querySelector('.hero-stage').getBoundingClientRect().toJSON(),workflow:document.querySelector('.workflow').getBoundingClientRect().toJSON(),resources:performance.getEntriesByType('resource').map(entry=>entry.name)}))};throw error}finally{await capture(label+'-after')}
    const after=await snapshot();continuous(before,after,label);
    report.cases.push({name:label,before,after});console.log('Verified '+label);
   }
   await transfer(.75);const before=await snapshot();await reload(false);await readyHero();continuous(before,await snapshot(),'fast-reload-'+width);
   report.cases.push({name:'fast-reload-'+width});
   await transfer(1);await page.waitForFunction(()=>getComputedStyle(document.querySelector('#message-object')).opacity==='1');
   await reload(true);await page.waitForTimeout(250);
   const arrived=await snapshot();assert.equal(arrived.paperOpacity,'1');assert.ok(arrived.canvases===0||arrived.hostVisible==='hidden');assert.equal(arrived.step,'0');await capture('arrival-'+width);
   await workflowStep(3);const middle=await snapshot();await reload(true);await page.waitForTimeout(250);
   const restored=await snapshot();assert.ok(Math.abs(middle.y-restored.y)<=1);assert.equal(restored.step,'3');assert.equal(restored.paperOpacity,'1');assert.ok(restored.canvases===0||restored.hostVisible==='hidden');assert.equal(restored.approved,false);await capture('workflow-'+width);
   // Returning from a reload below the hero must also initialize the transfer.
   await transfer(.75);await readyHero();assert.equal((await snapshot()).paperOpacity,'0');
   await transfer(0);await readyHero();await capture('return-to-hero-'+width);
   report.cases.push({name:'arrival-middle-and-return-'+width});console.log('Verified restored workflow and upward scroll at '+width+'px');
  }
  // Narrow and reduced-motion modes keep their lightweight, manual presentation.
  for(const [width,height,reducedMotion] of [[768,1024,'no-preference'],[390,844,'no-preference'],[375,812,'no-preference'],[1440,1000,'reduce']]){
   const start=requests.length;await page.setViewportSize({width,height});await page.emulateMedia({reducedMotion});await page.goto(base);await page.waitForTimeout(1700);
   await page.locator('[data-hero-state="draft"]').click();assert.equal(await page.locator('#hero-visual').getAttribute('data-mode'),'draft');await capture('vector-hero-'+width);
   await page.locator('#como-funciona').scrollIntoViewIfNeeded();await reload(true);await page.waitForTimeout(300);
   assert.equal(await page.locator('#hero-webgl canvas').count(),0);assert.ok(!requests.slice(start).some(url=>url.includes('/vendor/three')));
   await page.locator('button[data-step="5"]').click();await page.waitForFunction(()=>document.querySelector('#workflow-scene').dataset.step==='5');await page.waitForTimeout(500);
   assert.equal((await snapshot()).paperOpacity,'1');assert.equal((await snapshot()).approved,false);await page.locator('#review-gate').scrollIntoViewIfNeeded();await capture('vector-review-'+width);
   report.cases.push({name:'vector-refresh-'+width,reducedMotion});console.log('Verified vector refresh at '+width+'px');
  }
  await page.emulateMedia({reducedMotion:'no-preference'});await page.setViewportSize({width:1440,height:1000});await page.goto(base);await readyHero();await transfer(.75);
  // Exercise media changes while the source figure is outside the viewport.
  await page.emulateMedia({reducedMotion:'reduce'});await page.waitForFunction(()=>!document.querySelector('#hero-webgl canvas'));
  await page.emulateMedia({reducedMotion:'no-preference'});await readyHero();assert.equal((await snapshot()).canvases,1);
  await page.setViewportSize({width:768,height:1000});await page.waitForFunction(()=>!document.querySelector('#hero-webgl canvas'));
  await page.setViewportSize({width:1440,height:1000});await transfer(.75);await readyHero();assert.equal((await snapshot()).canvases,1);
  report.cases.push({name:'media-and-resize-during-transfer'});
  await page.unroute('**/main.js',delayMain);
  for(let attempt=0;attempt<2;attempt++){
   await transfer(.75);const before=await snapshot();await reload(false);await readyHero();continuous(before,await snapshot(),'cached-reload-'+attempt);
  }
  report.cases.push({name:'repeated-reload-with-browser-cache'});
  assert.deepEqual(report.errors,[]);assert.deepEqual(report.externalRequests,[]);report.passed=true;
  console.log('Refresh regression passed: '+report.cases.length+' cases');
 }finally{fs.writeFileSync(path.join(output,'report.json'),JSON.stringify(report,null,2));await context.close();await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
