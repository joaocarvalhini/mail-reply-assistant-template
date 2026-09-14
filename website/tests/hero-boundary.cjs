/* Focused regression QA: real WebGL pixels, intermediate scroll and reverse.
   Same environment variables as browser.cjs. No product/backend dependencies. */
const {chromium}=require(process.env.MRA_PLAYWRIGHT_PATH||'playwright');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const base=process.env.MRA_SITE_URL||'http://127.0.0.1:4173/dist/';
const output=path.resolve(process.env.MRA_QA_OUTPUT||path.join(__dirname,'../qa/hero-boundary'));
fs.mkdirSync(output,{recursive:true});
const report={viewports:[],errors:[],step:8};
(async()=>{
 const browser=process.env.MRA_CDP_URL?await chromium.connectOverCDP(process.env.MRA_CDP_URL):await chromium.launch({headless:true,...(process.env.MRA_BROWSER_PATH?{executablePath:process.env.MRA_BROWSER_PATH}:{})});
 const context=await browser.newContext({deviceScaleFactor:1});
 await context.route('**/api/**',route=>{report.errors.push('Unexpected API request');return route.abort()});
 // Read the final framebuffer in a microtask, before the browser discards it.
 // This observes actual rendered alpha, independently of production bounds.
 await context.addInitScript(()=>{
  let queued=false;
  for(const method of ['drawElements','drawArrays']){
   const draw=WebGL2RenderingContext.prototype[method];
   WebGL2RenderingContext.prototype[method]=function(...args){
   const result=draw.apply(this,args);
   if(window.captureHeroPixels&&!queued&&this.canvas.closest('#hero-webgl')){
    queued=true;queueMicrotask(()=>{
     queued=false;window.captureHeroPixels=false;
     const width=this.drawingBufferWidth,height=this.drawingBufferHeight;
     const pixels=new Uint8Array(width*height*4);this.readPixels(0,0,width,height,this.RGBA,this.UNSIGNED_BYTE,pixels);
     let bottom=0;
     rows:for(let y=0;y<height;y++)for(let x=0;x<width;x++)if(pixels[(y*width+x)*4+3]){bottom=(height-y)/height;break rows}
     window.heroPixels={bottom,y:scrollY};
    });
   }
   return result;
   };
  }
 });
 const page=await context.newPage();page.on('pageerror',e=>report.errors.push(e.message));
 async function sample(y){
  await page.evaluate(y=>{window.captureHeroPixels=true;scrollTo({top:y,behavior:'instant'})},y);
  await page.waitForTimeout(45);
  await page.waitForFunction(()=>!window.captureHeroPixels||getComputedStyle(document.querySelector('#hero-webgl')).visibility==='hidden');
  return page.evaluate(()=>{
   const host=document.querySelector('#hero-webgl'),rect=host.getBoundingClientRect(),style=getComputedStyle(host);
   const stage=document.querySelector('.hero-stage'),boundary=Math.min(stage.getBoundingClientRect().bottom,stage.nextElementSibling.getBoundingClientRect().top);
   const bottom=Math.max(rect.top+(window.heroPixels?.bottom||0)*rect.height,document.querySelector('.hero-paper-projection').getBoundingClientRect().bottom);
   return {y:scrollY,opacity:Number(style.opacity),visible:style.visibility!=='hidden',bottom,boundary,top:rect.top,pixelsY:window.heroPixels?.y,overflow:document.documentElement.scrollWidth>innerWidth};
  });
 }
 function check(s){
  assert.equal(s.overflow,false,'Overflow at '+JSON.stringify(s));
  if(s.visible&&s.opacity>0){assert.equal(s.pixelsY,s.y,'Fresh WebGL sample');assert.ok(s.bottom+20<s.boundary,'Scene must fade out before reaching subsequent content: '+JSON.stringify(s))}
 }
 try{
  for(const [width,height] of [[1024,900],[1366,768],[1440,1000],[1536,736],[1920,1080]]){
   await page.setViewportSize({width,height});await page.goto(base);
   await page.waitForFunction(()=>document.querySelector('#hero-visual').dataset.entry==='settled');await page.waitForTimeout(800);
   const initial=await sample(0);check(initial);assert.equal(initial.opacity,1,'Preserve full hero at rest');
   const controls=await page.locator('.hero-controls').boundingBox();assert.ok(initial.bottom+(height<830?16:8)<controls.y,'Envelope must leave space above Email / Rascunho: '+JSON.stringify({initial,controls}));
   const cta=await page.locator('.hero-actions .button').boundingBox();assert.ok(cta.y+cta.height<=height,'CTA in first fold');
   assert.equal(await page.locator('#hero-title>.headline-mask').count(),4);
   const territory=await page.locator('.hero-scene-clip').evaluate(el=>({clip:getComputedStyle(el).clipPath,parent:el.parentElement.className}));
   assert.equal(territory.clip,'inset(0px)');assert.equal(territory.parent,'hero-stage');
   await page.screenshot({path:path.join(output,`hero-${width}.png`)});
   const end=Math.ceil((await page.locator('.hero-stage').evaluate(el=>el.getBoundingClientRect().bottom+scrollY))/8)*8;
   const forward=[],reverse=[];const captured=new Set();
   const result={width,height,controlsGap:controls.y-initial.bottom,end,forward,reverse};report.viewports.push(result);
   for(let y=0;y<=end;y+=8){
    const s=await sample(y);check(s);forward.push(s);
    const band=s.opacity>.8&&s.opacity<.95?'early':s.opacity>.4&&s.opacity<.6?'middle':s.opacity>0&&s.opacity<.1?'late':null;
    if(band&&!captured.has(band)){captured.add(band);await page.screenshot({path:path.join(output,`fade-${width}-${band}-${y}.png`)})}
    if(y>=448&&y<=592&&y%16===0)await page.screenshot({path:path.join(output,`critical-${width}-${y}.png`)});
   }
   assert.equal(captured.size,3,'Several intermediate fade states');
   for(let y=end;y>=0;y-=8){const s=await sample(y);check(s);reverse.push(s)}
   for(const samples of [forward,[...reverse].reverse()])for(let i=1;i<samples.length;i++){
    assert.ok(samples[i].opacity<=samples[i-1].opacity+.015,'No reappearance during downward scroll');
    assert.ok(Math.abs(samples[i].opacity-samples[i-1].opacity)<.15,'No abrupt opacity jump at 8 px');
   }
   // Ambient rotation continues between passes; allow its few pixels of motion
   // while independently requiring a gradual, monotonic fade in each pass.
   for(let i=0;i<forward.length;i++)assert.ok(Math.abs(forward[i].opacity-reverse[reverse.length-1-i].opacity)<.08,'Reversible fade at the same scroll position: '+JSON.stringify([forward[i],reverse[reverse.length-1-i]]));
   // Exact coordinates from the independent review, plus fast jumps and reload.
   for(const y of [451,523,584,0,end,0]){const s=await sample(y);check(s);if(y>=451)assert.ok(!s.visible||s.opacity===0);if(y===523)await page.screenshot({path:path.join(output,`review-${width}-523.png`)})}
   await sample(128);await page.reload();await page.waitForTimeout(1800);check(await sample(128));
   await sample(0);await page.locator('.hero-actions a[href="#como-funciona"]').click();await page.waitForTimeout(1200);
   assert.equal(new URL(page.url()).hash,'#como-funciona');assert.equal(await page.locator('#hero-webgl').evaluate(el=>getComputedStyle(el).visibility),'hidden');
   await page.locator('button[data-step="5"]').click();await page.waitForTimeout(1200);assert.equal(await page.locator('#workflow-scene').getAttribute('data-step'),'5');
   await page.screenshot({path:path.join(output,`workflow-${width}.png`)});
   await page.emulateMedia({reducedMotion:'reduce'});await page.goto(base);await page.waitForTimeout(400);
   assert.equal(await page.locator('#hero-webgl canvas').count(),0);assert.ok(await page.locator('.workflow').evaluate(el=>el.classList.contains('is-manual')));
   await page.screenshot({path:path.join(output,`reduced-${width}.png`)});await page.emulateMedia({reducedMotion:'no-preference'});
   result.firstInvisible=forward.find(s=>s.opacity===0)?.y;
   console.log(`Verified ${width}x${height}: ${forward.length+reverse.length} samples; controls gap ${(controls.y-initial.bottom).toFixed(1)} px`);
  }
  assert.deepEqual(report.errors,[]);report.passed=true;
 }finally{fs.writeFileSync(path.join(output,'report.json'),JSON.stringify(report,null,2));await context.close();await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
