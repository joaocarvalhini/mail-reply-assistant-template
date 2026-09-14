/* Optional browser QA. Uses a caller-installed Playwright and browser; no machine paths. */
const {chromium}=require(process.env.MRA_PLAYWRIGHT_PATH||'playwright');
const assert=require('node:assert/strict');const fs=require('node:fs');const path=require('node:path');
const base=process.env.MRA_SITE_URL||'http://127.0.0.1:4173/dist/';
const output=process.env.MRA_QA_OUTPUT?path.resolve(process.env.MRA_QA_OUTPUT):path.resolve(__dirname,'../qa/art-final');fs.mkdirSync(output,{recursive:true});
const report={viewports:[],checks:[],errors:[],externalRequests:[],expectedHttpErrors:[]};
(async()=>{
 const browser=process.env.MRA_CDP_URL?await chromium.connectOverCDP(process.env.MRA_CDP_URL):await chromium.launch({headless:true,...(process.env.MRA_BROWSER_PATH?{executablePath:process.env.MRA_BROWSER_PATH}:{})});
 const context=await browser.newContext({deviceScaleFactor:1});
 const page=await context.newPage();
 const expectedFailures=new WeakSet(),httpConsoleErrors=[];
 const leadUrl=new URL('/api/lead',base).href;
 // Any API request that is not handled by an explicit page mock must fail QA.
 await context.route('**/api/**',route=>{report.errors.push('Unmocked API request: '+route.request().url());return route.abort()});
 const requests=[];page.on('request',r=>{requests.push(r.url());if(new URL(r.url()).origin!==new URL(base).origin&&!r.url().startsWith('blob:'))report.externalRequests.push(r.url())});
 page.on('pageerror',e=>report.errors.push(e.message));
 page.on('response',response=>{
  if(response.status()<400)return;
  const request=response.request();
  if(expectedFailures.has(request)&&request.method()==='POST'&&response.url()===leadUrl&&response.status()===500){
   report.expectedHttpErrors.push({url:response.url(),status:500});
  }else report.errors.push(`Unexpected HTTP ${response.status()}: ${response.url()}`);
 });
 page.on('console',m=>{
  if(m.type()!=='error')return;
  const resource=m.text().match(/^Failed to load resource: the server responded with a status of (\d+) \(.+\)$/);
  if(resource)httpConsoleErrors.push({url:m.location().url,status:Number(resource[1]),text:m.text()});
  else report.errors.push(m.text());
 });
 async function capture(name){
  await page.waitForTimeout(100);
  await page.evaluate(()=>Promise.all(document.getAnimations().filter(a=>a.playState==='running'&&a.effect?.getComputedTiming().iterations!==Infinity).map(a=>a.finished.catch(()=>{}))));
  await page.screenshot({path:path.join(output,name+'.png')});
 }
 async function noOverflow(){const dimensions=await page.evaluate(()=>({scroll:document.documentElement.scrollWidth,width:innerWidth}));assert.ok(dimensions.scroll<=dimensions.width,JSON.stringify(dimensions))}
 async function stage(n){await page.locator(`button[data-step="${n}"]`).click();await page.waitForFunction(step=>document.querySelector('#workflow-scene').dataset.step===String(step),n);await page.waitForTimeout(1100)}
 try{
  for(const [width,height] of [[320,780],[375,812],[390,844],[768,1024],[1024,900],[1366,768],[1440,1000],[1536,736],[1920,1080]]){
   const start=requests.length;await page.setViewportSize({width,height});await page.goto(base);await page.evaluate(()=>document.fonts.ready);
   if(width>=900)await page.waitForFunction(()=>document.querySelector('#hero-visual').classList.contains('webgl-ready'));
   // Wait for the finite entrance masks, without stopping ambient motion for screenshots.
   await page.waitForTimeout(1700);
   await noOverflow();await capture('hero-'+width);
   const initialHero=await page.locator('#hero-visual').evaluate(el=>({...el.dataset}));
   if(width<900)assert.ok(!requests.slice(start).some(url=>url.includes('/vendor/three')),'Mobile should not request Three');
   await page.locator('[data-hero-state="draft"]').click();assert.equal(await page.locator('[data-hero-state="draft"]').getAttribute('aria-pressed'),'true');
   await stage(2);await noOverflow();if(width<900)await page.locator('.workflow-scene').scrollIntoViewIfNeeded();await capture('context-'+width);
   await stage(5);await noOverflow();if(width<900)await page.locator('.workflow-scene').scrollIntoViewIfNeeded();assert.ok(!(await page.locator('#workflow-scene').getAttribute('class')).includes('is-approved'));await capture('review-'+width);
   const reviewSpace=await page.evaluate(()=>({paper:document.querySelector('#message-object').getBoundingClientRect().toJSON(),gate:document.querySelector('#review-gate').getBoundingClientRect().toJSON()}));
   const {paper,gate}=reviewSpace;
   assert.ok(paper.bottom+12<=gate.top||paper.right+12<=gate.left,'Draft and human controls must remain distinct, with a visible gap: '+JSON.stringify(reviewSpace));
   await page.locator('#open-review').click();assert.equal(await page.locator('#confirm-review').isDisabled(),true);
   await page.locator('#review-confirmed').check();await page.locator('#review-text').fill('Olá! Esta resposta foi revista pela equipa.');
   assert.equal(await page.locator('#confirm-review').isDisabled(),true,'Editing invalidates confirmation');
   await page.locator('#review-confirmed').check();await page.locator('#confirm-review').click();
   assert.match(await page.locator('#gate-title').innerText(),/Revisto pela equipa/);
   await page.locator('#open-review').click();assert.equal(await page.locator('#review-text').inputValue(),'Olá! Esta resposta foi revista pela equipa.');await page.keyboard.press('Escape');
   await page.locator('#missing-data').check();assert.ok(!(await page.locator('#workflow-scene').getAttribute('class')).includes('is-approved'));
   await page.locator('#open-review').click();assert.match(await page.locator('#review-text').inputValue(),/Não há dados suficientes/);assert.doesNotMatch(await page.locator('#review-text').inputValue(),/já foi expedida/);await page.keyboard.press('Escape');
   await page.locator('#roi-calculator>summary').click();
   await page.locator('#input-emails').fill('100');await page.locator('#input-days').fill('31');await page.locator('#input-minutes').fill('10');
   assert.equal(await page.locator('#roi-hours').textContent(),'516,7');await noOverflow();await page.locator('.roi').scrollIntoViewIfNeeded();await capture('roi-max-'+width);
   await page.locator('#reset-roi').click();assert.equal(await page.locator('#roi-hours').textContent(),'22');assert.match(await page.locator('#roi-total').textContent(),/descontando a revisão/);
   await page.locator('.header-cta').click();await page.locator('#lead-name').fill('Teste');await page.locator('#lead-email').fill('teste@example.com');await page.locator('#lead-website').fill('https://loja-ficticia.example.pt');
   await noOverflow();await capture('lead-'+width);
   for(let n=0;n<10;n++){await page.keyboard.press('Tab');assert.ok(await page.evaluate(()=>document.querySelector('#lead-dialog').contains(document.activeElement)),'Dialog traps keyboard focus')}
   // The lead form posts to /api/lead; the endpoint is mocked, no backend needed.
   await page.route('**/api/lead',route=>route.fulfill({status:202,contentType:'application/json',body:JSON.stringify({accepted:true,id:'pedido-teste'})}));
   await page.locator('#lead-submit').click();
   await page.waitForFunction(()=>document.querySelector('#lead-status').textContent.includes('Pedido recebido'));
   assert.equal(await page.locator('#lead-name').inputValue(),'','Accepted lead clears the form');
   // A failed submit reports the error and keeps whatever was typed.
   await page.unroute('**/api/lead');await page.route('**/api/lead',route=>{
    expectedFailures.add(route.request());
    return route.fulfill({status:500,contentType:'application/json',body:'{}'});
   });
   await page.locator('#lead-name').fill('Teste');await page.locator('#lead-email').fill('teste@example.com');await page.locator('#lead-website').fill('https://loja-ficticia.example.pt');
   await page.locator('#lead-submit').click();
   await page.waitForFunction(()=>document.querySelector('#lead-status').textContent.includes('não foi aceite'));
   assert.equal(await page.locator('#lead-name').inputValue(),'Teste','Failed submit keeps the typed data');
   assert.equal(await page.locator('#lead-email').inputValue(),'teste@example.com');
   assert.equal(await page.locator('#lead-website').inputValue(),'https://loja-ficticia.example.pt');
   await page.unroute('**/api/lead');await page.keyboard.press('Escape');
   await page.locator('.header-cta').click();assert.equal(await page.locator('#lead-name').inputValue(),'');await page.keyboard.press('Escape');
   await page.locator('.hero-actions a[href="#como-funciona"]').click();await page.waitForTimeout(1000);
   assert.equal(new URL(page.url()).hash,'#como-funciona');
   if(width>=900)for(const id of ['controlo-humano','resultados','implementacao','faq']){
    await page.locator(`.site-header nav a[href="#${id}"]`).click();await page.waitForTimeout(900);
    assert.equal(new URL(page.url()).hash,'#'+id);
    const bounds=await page.locator('#'+id).boundingBox();assert.ok(bounds.y>=0&&bounds.y<height,'Anchor target is in view: '+id);
   }
   await page.goto(base+'#onboarding');await page.locator('#onboarding-dialog').waitFor({state:'visible'});
   assert.equal(await page.locator('#onboarding-form .lead-step:visible').count(),1);
   await noOverflow();await capture('onboarding-'+width);await page.keyboard.press('Escape');
   assert.equal(await page.locator('#onboarding-dialog').evaluate(el=>el.open),false);
   report.viewports.push({width,height,hero:initialHero,overflow:false,review:true,missingData:true,roi:true,leadEndpoint:true,anchors:true,onboarding:true});
   console.log('Verified '+width+'px');
  }
  // Scroll itself must reach every stage in both directions without granting approval.
  await page.setViewportSize({width:1440,height:1000});await page.goto(base);await page.waitForTimeout(1800);
  await page.mouse.move(0,0);await page.waitForTimeout(1600);
  const before=await page.locator('#hero-visual').getAttribute('data-webgl-frames');await page.waitForTimeout(600);
  assert.ok(Number(await page.locator('#hero-visual').getAttribute('data-webgl-frames'))>Number(before),'Visible hero has subtle ambient movement');report.checks.push('Visible WebGL hero has ambient movement');
  for(const p of [.25,.6,.92,.98,1]){
   await page.evaluate(progress=>{const hero=document.querySelector('.hero-stage'),workflow=document.querySelector('.workflow'),h=parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--header-h'));const start=hero.offsetTop,end=workflow.getBoundingClientRect().top+scrollY-h;scrollTo({top:start+(end-start)*progress,behavior:'instant'})},p);
   await page.waitForTimeout(200);await noOverflow();await capture('handoff-'+p);
  }
  assert.equal(await page.locator('#hero-webgl').evaluate(el=>getComputedStyle(el).visibility),'hidden');
  assert.equal(await page.locator('#message-object').evaluate(el=>getComputedStyle(el).opacity),'1');report.checks.push('Hero paper hands over to workflow without horizontal overflow');
  for(const n of [0,1,2,3,4,5,4,3,2,1,0]){
   await page.evaluate(step=>{const r=document.querySelector('.workflow'),s=r.querySelector('.workflow-sticky'),h=parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--header-h'));window.scrollTo({top:r.getBoundingClientRect().top+scrollY+(r.offsetHeight-s.offsetHeight)*step/5-h,behavior:'instant'})},n);
   await page.waitForTimeout(100);assert.equal(await page.locator('#workflow-scene').getAttribute('data-step'),String(n));
   assert.ok(!(await page.locator('#workflow-scene').getAttribute('class')).includes('is-approved'));
  }
  report.checks.push('Six scroll stages, forwards/backwards; never auto-approves');
  const offscreen=await page.locator('#hero-visual').getAttribute('data-webgl-frames');await page.waitForTimeout(500);assert.equal(await page.locator('#hero-visual').getAttribute('data-webgl-frames'),offscreen);report.checks.push('WebGL offscreen stops rendering');
  const dust=await page.locator('[data-field="hero"]').getAttribute('data-frames');await page.waitForTimeout(400);assert.equal(await page.locator('[data-field="hero"]').getAttribute('data-frames'),dust);report.checks.push('Offscreen hero particles pause');
  await stage(5);const reviewDust=await page.locator('[data-field="workflow"]').getAttribute('data-frames');await page.waitForTimeout(400);assert.equal(await page.locator('[data-field="workflow"]').getAttribute('data-frames'),reviewDust);report.checks.push('Particle movement pauses at human review');
  await stage(1);await capture('filter-desktop');await stage(3);await capture('processing-desktop');
  for(const id of ['integracoes','implementacao','custos','faq']){await page.locator('#'+id).scrollIntoViewIfNeeded();await capture(id+'-desktop')}
  await page.emulateMedia({reducedMotion:'reduce'});await page.goto(base);await page.waitForTimeout(500);
  assert.ok((await page.locator('.workflow').getAttribute('class')).includes('is-manual'));assert.equal(await page.locator('#hero-webgl canvas').count(),0);await stage(5);await capture('reduced-motion-review');report.checks.push('Reduced motion: vector hero and manual workflow');
  await page.emulateMedia({reducedMotion:'no-preference'});
  const lost=await context.newPage();await lost.setViewportSize({width:1440,height:1000});await lost.goto(base);await lost.waitForFunction(()=>document.querySelector('#hero-visual').classList.contains('webgl-ready'));
  await lost.evaluate(()=>document.querySelector('#hero-webgl canvas').getContext('webgl2').getExtension('WEBGL_lose_context').loseContext());
  await lost.waitForFunction(()=>document.querySelector('#hero-visual').dataset.renderer==='fallback');assert.equal(await lost.locator('#hero-webgl canvas').count(),0);await lost.locator('[data-hero-state="draft"]').click();assert.equal(await lost.locator('#hero-visual').getAttribute('data-mode'),'draft');await lost.close();report.checks.push('Actual WebGL context loss disposes renderer and retains SVG');
  const fallback=await context.newPage();await fallback.setViewportSize({width:1440,height:1000});await fallback.route('**/vendor/three*',route=>route.abort());await fallback.goto(base);await fallback.waitForTimeout(600);assert.equal(await fallback.locator('#hero-visual').getAttribute('data-renderer'),'fallback');await fallback.locator('[data-hero-state="draft"]').click();assert.equal(await fallback.locator('#hero-visual').getAttribute('data-mode'),'draft');await fallback.screenshot({path:path.join(output,'fallback-desktop.png')});await fallback.close();report.checks.push('Unavailable WebGL dependency retains interactive SVG');
  const nojs=await browser.newContext({javaScriptEnabled:false});const staticPage=await nojs.newPage();await staticPage.goto(base);assert.match(await staticPage.locator('#hero-title').textContent(),/O trabalho/);assert.equal(await staticPage.locator('#faq details').count(),7);await nojs.close();report.checks.push('Build has readable prerendered HTML without JS');
  const response=await page.request.get(new URL('assets/documents/mail-reply-assistant.pdf',base).href);assert.equal(response.status(),200);assert.equal((await response.body()).subarray(0,5).toString(),'%PDF-');report.checks.push('PDF served as PDF');
  // Correlate Chromium's duplicate console messages one-for-one with the exact
  // mocked requests observed above. Unexpected HTTP errors always fail, even
  // another 500 at /api/lead; unrelated console errors are never filtered.
  const unmatchedExpected=[...report.expectedHttpErrors];
  for(const error of httpConsoleErrors){
   const index=unmatchedExpected.findIndex(expected=>expected.url===error.url&&expected.status===error.status);
   if(index<0)report.errors.push(error.text+' at '+error.url);else unmatchedExpected.splice(index,1);
  }
  assert.equal(report.expectedHttpErrors.length,report.viewports.length,'One deliberate 500 per viewport');
  assert.equal(report.errors.length,0,JSON.stringify(report.errors));assert.equal(report.externalRequests.length,0,JSON.stringify(report.externalRequests));
  report.passed=true;console.log(JSON.stringify(report));
 }finally{fs.writeFileSync(path.join(output,'report.json'),JSON.stringify(report,null,2));await context.close();await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
