import { renderPage } from './components/page.js';
import { mountWorkflow } from './motion/workflow.js';
import { mountLeadForm } from './components/lead-form.js';
import { mountOnboarding } from './components/onboarding-form.js';
import { product } from './content/product.js';
import { mountArtDirection } from './motion/art-direction.js';

if(!document.querySelector('#app').hasChildNodes())document.querySelector('#app').innerHTML=renderPage();
document.querySelector('main').tabIndex=-1;
mountWorkflow();
mountLeadForm();
mountOnboarding();
mountArtDirection();

const header=document.querySelector('.site-header');
function updateHeader(){header.classList.toggle('scrolled',scrollY>10)}
window.addEventListener('scroll',updateHeader,{passive:true});
window.addEventListener('pageshow',updateHeader);
updateHeader();
const figure=document.querySelector('#hero-visual'),host=document.querySelector('#hero-webgl');
const heroStage=document.querySelector('.hero-stage'),workflow=document.querySelector('.workflow');
const desktop=matchMedia('(min-width: 900px)'),reduced=matchMedia('(prefers-reduced-motion: reduce)');
let scene=null,loading=false,failed=document.documentElement.dataset.heroPresentation==='fallback',pageActive=true,loadFrame=0,generation=0;
function canLoadHero(){return pageActive&&!document.hidden&&desktop.matches&&!reduced.matches}
function inHeroJourney(){
 const headerHeight=parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--header-h'));
 // The paper remains visible after its original figure leaves the viewport.
 // Check the whole journey when scroll is restored, including after pageshow.
 return heroStage.getBoundingClientRect().top<innerHeight+100&&workflow.getBoundingClientRect().top>headerHeight+1;
}
function requestHero(){
 if(scene||loading||failed||loadFrame||!canLoadHero())return;
 loadFrame=requestAnimationFrame(()=>{loadFrame=0;loadHero()});
}
async function loadHero(){
 if(scene||loading||failed||!canLoadHero())return;
 if(!inHeroJourney()){window.mraHeroBoot?.show('vector');return}
 const pendingGeneration=generation;
 window.mraHeroBoot?.prepare();
 loading=true;
 try{
  const {mountHero}=await import('./scenes/hero.js');
  if(pendingGeneration!==generation||!canLoadHero()||!inHeroJourney())return;
  const mounted=await mountHero(host,figure,{onReady(){
   if(pendingGeneration===generation)window.mraHeroBoot?.show('webgl');
  }});
  if(pendingGeneration!==generation||!canLoadHero()||!inHeroJourney()){mounted.dispose();return}
  scene=mounted;scene.setMode(figure.dataset.mode);
 }catch(error){
  if(pendingGeneration===generation){failed=true;figure.dataset.renderer='fallback';figure.classList.remove('webgl-ready');host.replaceChildren();window.mraHeroBoot?.show('fallback');}
 }finally{
  loading=false;
  if(!scene&&!failed&&pendingGeneration===generation)window.mraHeroBoot?.show('vector');
  if(pendingGeneration!==generation)requestHero();
 }
}
function releaseHero(){generation++;cancelAnimationFrame(loadFrame);loadFrame=0;scene?.dispose();scene=null;window.mraHeroBoot?.show('vector')}
function adaptHero(){if(!desktop.matches||reduced.matches){releaseHero();figure.dataset.renderer='vector'}else requestHero()}
desktop.addEventListener('change',adaptHero);reduced.addEventListener('change',adaptHero);
window.addEventListener('scroll',requestHero,{passive:true});
window.addEventListener('resize',requestHero,{passive:true});
window.addEventListener('pagehide',()=>{pageActive=false;releaseHero()});
window.addEventListener('pageshow',()=>{pageActive=true;requestHero()});
document.addEventListener('visibilitychange',requestHero);
window.addEventListener('mra:hero-timeout',()=>{failed=true;releaseHero();figure.dataset.renderer='fallback';window.mraHeroBoot?.show('fallback')});
requestHero();
document.querySelectorAll('[data-hero-state]').forEach(button=>button.addEventListener('click',()=>{
 const mode=button.dataset.heroState;figure.dataset.mode=mode;scene?.setMode(mode);
 document.querySelectorAll('[data-hero-state]').forEach(b=>b.setAttribute('aria-pressed',String(b===button)));
 document.querySelector('#hero-state').textContent=mode==='draft'?'POR REVER PELA EQUIPA':'EMAIL RECEBIDO';
 document.querySelector('.fallback-label').textContent=mode==='draft'?'RASCUNHO · POR REVER':'EMAIL RECEBIDO';
}));

const number=new Intl.NumberFormat('pt-PT',{maximumFractionDigits:1});
function updateROI(announce=true){
 const values=Object.fromEntries(['emails','days','minutes'].map(key=>[key,Number(document.querySelector('#input-'+key).value)]));
 const total=values.emails*values.days*values.minutes;
 for(const [key,value] of Object.entries(values)){
  document.querySelector('#value-'+key).textContent=number.format(value);
  document.querySelector('#roi-'+key).textContent=number.format(value);
 }
 document.querySelector('#roi-total').textContent=number.format(total)+' minutos, já descontando a revisão.';
 document.querySelector('#roi-hours').textContent=number.format(total/60);
 document.querySelector('.roi-result').classList.toggle('long-result',number.format(total/60).length>4);
 if(announce)document.querySelector('#roi-live').textContent=`Hipótese: ${number.format(total/60)} horas por mês. ${product.roi.disclaimer}`;
}
document.querySelectorAll('.roi-inputs input').forEach(input=>input.addEventListener('input',()=>updateROI()));
document.querySelector('#reset-roi').addEventListener('click',()=>{for(const key of ['emails','days','minutes'])document.querySelector('#input-'+key).value=product.roi[key];updateROI()});
for(const key of ['emails','days','minutes'])document.querySelector('#input-'+key).value=product.roi[key];
updateROI(false);
