/* First-paint regression: inspect the loading state and every entrance frame. */
const {chromium}=require(process.env.MRA_PLAYWRIGHT_PATH||'playwright');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const base=process.env.MRA_SITE_URL||'http://127.0.0.1:4173/dist/';
const output=path.resolve(process.env.MRA_QA_OUTPUT||path.join(__dirname,'../qa/hero-entry/final'));
fs.mkdirSync(output,{recursive:true});
const report={cases:[],errors:[],externalRequests:[]};
function observeFrames(){
 window.entryFrames=[];
 function sample(t){
  const figure=document.querySelector('#hero-visual'),fallback=document.querySelector('.hero-fallback'),host=document.querySelector('#hero-webgl'),paper=document.querySelector('.hero-paper-projection');
  if(figure&&fallback&&host){
   const svg=getComputedStyle(fallback),webgl=getComputedStyle(host),rect=paper?.getBoundingClientRect();
   window.entryFrames.push({t:performance.now(),entry:figure.dataset.entry,state:document.documentElement.dataset.heroPresentation,svgVisible:svg.visibility==='visible'&&Number(svg.opacity)>.01,opacity:webgl.visibility==='visible'?Number(webgl.opacity):0,paper:rect?{x:rect.x,y:rect.y,width:rect.width,height:rect.height}:null});
   if(figure.dataset.entry==='entering'&&window.entryStarted===undefined)window.entryStarted=t;
  }
  if(!window.stopEntryFrames)requestAnimationFrame(sample);
 }
 requestAnimationFrame(sample);
}
(async()=>{
 const browser=process.env.MRA_CDP_URL?await chromium.connectOverCDP(process.env.MRA_CDP_URL):await chromium.launch({headless:true,...(process.env.MRA_BROWSER_PATH?{executablePath:process.env.MRA_BROWSER_PATH}:{})});
 const contexts=[];
 try{
  for(const [width,height,dpr,heldModule] of [[1536,736,1.25,'vendor/three.module.min.js'],[1440,1000,1,'main.js'],[1920,1080,1,'scenes/hero.js'],[1024,900,1,'scenes/hero.js']]){
   const context=await browser.newContext({viewport:{width,height},deviceScaleFactor:dpr});contexts.push(context);await context.addInitScript(observeFrames);
   const page=await context.newPage();page.on('pageerror',e=>report.errors.push(e.message));page.on('console',m=>{if(m.type()==='error')report.errors.push(m.text())});
   page.on('request',r=>{if(new URL(r.url()).origin!==new URL(base).origin)report.externalRequests.push(r.url())});
   let release;const gate=new Promise(resolve=>{release=resolve});
   await page.route('**/'+heldModule,async route=>{await gate;await route.continue()});
   await page.goto(base,{waitUntil:'commit'});
   await page.waitForFunction(()=>document.querySelector('.hero-fallback')&&getComputedStyle(document.querySelector('.hero-fallback')).visibility==='hidden');
   await page.waitForTimeout(120);await page.screenshot({path:path.join(output,'waiting-'+width+'.png')});
   assert.equal(await page.locator('#hero-webgl canvas').count(),0,'No provisional renderer before its dependencies are ready');
   release();
   for(const elapsed of [0,150,350,650,1050]){
    await page.waitForFunction(ms=>window.entryStarted!==undefined&&performance.now()-window.entryStarted>=ms,elapsed,{timeout:10000});
    await page.screenshot({path:path.join(output,`entry-${width}-${elapsed}.png`)});
   }
   await page.waitForFunction(()=>document.querySelector('#hero-visual').dataset.entry==='settled');
   const frames=await page.evaluate(()=>{window.stopEntryFrames=true;return window.entryFrames});
   fs.writeFileSync(path.join(output,'frames-'+width+'.json'),JSON.stringify(frames,null,2));
   assert.equal(frames.some(frame=>frame.svgVisible),false,'The SVG must never flash before the desktop 3D');
   const entering=frames.filter(frame=>frame.entry==='entering'&&frame.paper&&frame.opacity>0);
   const final=frames.filter(frame=>frame.entry==='settled'&&frame.paper).at(-1);
   assert.ok(entering.length>=8,'Observe several real intermediate frames');assert.ok(final,'Entrance reaches its resting pose');
   assert.ok(entering[0].opacity<.3,'The first 3D frame is soft');assert.equal(final.opacity,1);
   assert.ok(entering[0].paper.y-final.paper.y>40,'The letter arrives from below');
   assert.ok(entering[0].paper.x-final.paper.x>20,'The letter arrives from the right');
   // The display can run at 144 Hz while WebGL paints at 60 Hz. Compare actual
   // changed poses, so repeated display samples do not shorten a draw interval.
   const drawn=entering.filter((frame,i)=>i===0||frame.paper.x!==entering[i-1].paper.x||frame.paper.y!==entering[i-1].paper.y);
   for(let i=1;i<drawn.length;i++){
    const before=drawn[i-1],after=drawn[i],dt=after.t-before.t;
    assert.ok(after.opacity+.001>=before.opacity,'Entrance opacity increases continuously');
    assert.ok(Math.hypot(after.paper.x-before.paper.x,after.paper.y-before.paper.y)<30,'No abrupt position swap between rendered poses: '+JSON.stringify({before,after,dt}));
   }
   fs.writeFileSync(path.join(output,'frames-'+width+'.json'),JSON.stringify(frames,null,2));
   report.cases.push({name:'cold-entry-'+width,width,height,dpr,heldModule,intermediateFrames:entering.length,first:entering[0],final});
   // A normal reload must use the same staged entrance from the first frame.
   await page.unroute('**/'+heldModule);await page.reload();await page.waitForFunction(()=>document.querySelector('#hero-visual').dataset.entry==='settled');
   const refreshed=await page.evaluate(()=>{window.stopEntryFrames=true;return window.entryFrames});
   assert.ok(refreshed.some(f=>f.entry==='entering'));assert.ok(!refreshed.some(f=>f.svgVisible));
   report.cases.push({name:'warm-refresh-entry-'+width});console.log('Verified first paint and entrance at '+width+'px / DPR '+dpr);
   await context.close();contexts.pop();
  }
  const context=await browser.newContext({viewport:{width:1440,height:1000}});contexts.push(context);
  // A stalled renderer must reveal a usable fallback and cannot swap in later.
  const stalled=await context.newPage();let releaseStall;const stallGate=new Promise(resolve=>{releaseStall=resolve});
  await stalled.route('**/vendor/three.module.min.js',async route=>{await stallGate;await route.continue()});
  await stalled.goto(base);await stalled.waitForFunction(()=>document.documentElement.dataset.heroPresentation==='fallback',null,{timeout:7000});
  assert.equal(await stalled.locator('.hero-fallback').evaluate(el=>getComputedStyle(el).visibility),'visible');
  releaseStall();await stalled.waitForTimeout(1300);assert.equal(await stalled.locator('#hero-webgl canvas').count(),0);assert.equal(await stalled.locator('.hero-paper-projection').count(),0);
  await stalled.locator('[data-hero-state="draft"]').click();assert.equal(await stalled.locator('#hero-visual').getAttribute('data-mode'),'draft');await stalled.screenshot({path:path.join(output,'stalled-fallback.png')});
  report.cases.push({name:'stalled-renderer-keeps-interactive-fallback'});await stalled.close();
  // The bootstrap also recovers if the application module never starts.
  const missing=await context.newPage();await missing.route('**/main.js',route=>route.abort());await missing.goto(base);await missing.waitForFunction(()=>document.documentElement.dataset.heroPresentation==='fallback',null,{timeout:7000});
  assert.equal(await missing.locator('.hero-fallback').evaluate(el=>getComputedStyle(el).visibility),'visible');assert.match(await missing.locator('#hero-title').innerText(),/O trabalho/);report.cases.push({name:'missing-main-keeps-static-content'});await missing.close();
  for(const [width,height,reducedMotion] of [[768,1024,'no-preference'],[390,844,'no-preference'],[375,812,'no-preference'],[1440,1000,'reduce']]){
   const page=await context.newPage();await page.setViewportSize({width,height});await page.emulateMedia({reducedMotion});await page.goto(base);
   assert.notEqual(await page.locator('html').getAttribute('data-hero-presentation'),'pending');assert.equal(await page.locator('.hero-fallback').evaluate(el=>getComputedStyle(el).visibility),'visible');assert.equal(await page.locator('#hero-webgl canvas').count(),0);
   report.cases.push({name:'immediate-vector-'+width,reducedMotion});await page.close();
  }
  const nojs=await browser.newContext({javaScriptEnabled:false});contexts.push(nojs);const page=await nojs.newPage();await page.goto(base);assert.equal(await page.locator('.hero-fallback').evaluate(el=>getComputedStyle(el).visibility),'visible');report.cases.push({name:'no-javascript-keeps-vector'});
  assert.deepEqual(report.errors,[]);assert.deepEqual(report.externalRequests,[]);report.passed=true;console.log('Hero entrance passed: '+report.cases.length+' cases');
 }finally{fs.writeFileSync(path.join(output,'report.json'),JSON.stringify(report,null,2));for(const context of contexts)await context.close();await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
