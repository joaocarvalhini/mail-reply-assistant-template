import { product } from '../content/product.js';
import { icon } from '../components/shared.js';
const clamp=(n,min=0,max=1)=>Math.max(min,Math.min(max,n));
export function mountWorkflow(){
 const root=document.querySelector('.workflow'),scene=document.querySelector('#workflow-scene'),sticky=root.querySelector('.workflow-sticky');
 const reduced=matchMedia('(prefers-reduced-motion: reduce)'),desktop=matchMedia('(min-width: 900px) and (min-height: 780px)');
 const steps=[...root.querySelectorAll('[data-step]')].filter(x=>x.tagName==='BUTTON');
 const gate=document.querySelector('#review-gate'),reviewButton=document.querySelector('#open-review'),missing=document.querySelector('#missing-data');
 let current=0,continuous=0,manual=!desktop.matches||reduced.matches,approved=false,reviewedText=null,raf=0,transition=0;
 const $=id=>document.getElementById(id);
 function apply(value,announce=false){
  const progress=clamp(value,0,5);
  if(progress===continuous&&!announce&&scene.dataset.initialized==='true')return;
  continuous=progress;const next=Math.min(5,Math.round(continuous));
  const filter=clamp(continuous/.7)*(1-clamp((continuous-1.25)/.45));
  const absorb=clamp((continuous-2.05)/.85);
  const context=clamp((continuous-1.3)/.5)*(1-absorb);
  const processing=clamp((continuous-2.5)/.5)*(1-clamp((continuous-3.35)/.55));
  const draft=clamp((continuous-3.35)/.65),human=clamp((continuous-4.35)/.65);
  for(const [key,val] of Object.entries({filter,context,absorb,processing,draft,human,scan:clamp((continuous-2.65)/1.2),evidence:clamp((continuous-2.2)/.65)}))scene.style.setProperty('--'+key,val.toFixed(4));
  root.style.setProperty('--progress',continuous/5);
  root.style.setProperty('--human',human.toFixed(4));
  root.style.setProperty('--processing',processing.toFixed(4));
  gate.inert=next!==5;gate.setAttribute('aria-hidden',String(next!==5));gate.classList.toggle('is-active',next===5);
  scene.querySelector('.incoming-body').setAttribute('aria-hidden',String(next>=4));scene.querySelector('.draft-body').setAttribute('aria-hidden',String(next<4));
  scene.querySelectorAll('.source-document').forEach(el=>el.setAttribute('aria-hidden',String(next!==2)));
  $('previous-step').disabled=next===0;$('next-step').disabled=next===5;
  const data=product.workflow[next];
  if(next!==current||scene.dataset.initialized!=='true'||announce){
   current=next;scene.dataset.step=String(next);scene.dataset.initialized='true';
   root.dataset.current=String(next);
   steps.forEach((button,i)=>{if(i===current)button.setAttribute('aria-current','step');else button.removeAttribute('aria-current')});
   $('step-count').textContent=String(next+1).padStart(2,'0')+' / 06';
   $('step-title').textContent=missing.checked&&next===4?'Este pedido precisa da equipa.':data.title;
   $('step-description').textContent=missing.checked&&next===4?'Sem informação suficiente neste exemplo: passa para verificação humana.':data.text;
   $('workflow-state').textContent=missing.checked&&next>=3?'VERIFICAÇÃO HUMANA':approved&&next===5?'REVISTO PELA EQUIPA':data.status;
   $('message-label').textContent=next>=4?(missing.checked?'PEDIDO POR VERIFICAR':'RASCUNHO · POR REVER'):'EMAIL RECEBIDO';
   if(announce)$('workflow-live').textContent=`Etapa ${next+1}: ${$('step-title').textContent} ${$('step-description').textContent}`;
  }
  root.dispatchEvent(new CustomEvent('mra:workflow',{detail:{progress:continuous,step:next}}));
 }
 function positionFor(step){return root.getBoundingClientRect().top+scrollY+(root.offsetHeight-sticky.offsetHeight)*step/5}
 function go(step){
  step=clamp(step,0,5);cancelAnimationFrame(transition);
  if(manual){
   if(reduced.matches){apply(step,true);return}
   const from=continuous,start=performance.now(),duration=480;
   const animate=now=>{const t=clamp((now-start)/duration),eased=t*t*(3-2*t);apply(from+(step-from)*eased,t===1);if(t<1)transition=requestAnimationFrame(animate)};
   transition=requestAnimationFrame(animate);
  }else{window.scrollTo({top:positionFor(step)-parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--header-h')),behavior:reduced.matches?'instant':'smooth'});$('workflow-live').textContent=`Etapa ${step+1}: ${product.workflow[step].title}`}
 }
 function onScroll(){if(raf||manual)return;raf=requestAnimationFrame(()=>{raf=0;const header=parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--header-h'));const value=(header-root.getBoundingClientRect().top)/Math.max(1,root.offsetHeight-sticky.offsetHeight)*5;apply(value)})}
 function mode(){cancelAnimationFrame(transition);manual=!desktop.matches||reduced.matches;root.classList.toggle('is-manual',manual);if(manual)apply(current);else onScroll()}
 steps.forEach(button=>button.addEventListener('click',()=>go(Number(button.dataset.step))));$('previous-step').addEventListener('click',()=>go(current-1));$('next-step').addEventListener('click',()=>go(current+1));
 missing.addEventListener('change',()=>{approved=false;reviewedText=null;scene.classList.remove('is-approved');scene.classList.toggle('is-missing',missing.checked);$('order-state').textContent=missing.checked?'Indisponível.':'Expedida.';$('scene-draft-copy').textContent=missing.checked?'Falta confirmar o estado. A equipa precisa de verificar o pedido.':'A encomenda #1042 já foi expedida.';$('gate-title').innerHTML='Revisão necessária.<small>O envio continua na sua equipa.</small>';reviewButton.innerHTML=(missing.checked?'Verificar pedido ':'Rever exemplo ')+icon('arrow');apply(continuous,true)});
 const dialog=$('review-dialog'),text=$('review-text'),confirmed=$('review-confirmed'),confirm=$('confirm-review');
 reviewButton.addEventListener('click',()=>{confirmed.checked=false;confirm.disabled=true;text.value=reviewedText??(missing.checked?product.demo.missing:product.demo.draft);dialog.querySelector('label[for="review-text"]').textContent=missing.checked?'Notas de verificação do pedido':'Rascunho de exemplo';$('review-intro').textContent=missing.checked?'Este pedido precisa de verificação humana. Pode acrescentar notas ao exemplo.':'Confirme e edite o exemplo antes de concluir a revisão.';dialog.showModal();text.focus()});
 confirmed.addEventListener('change',()=>{confirm.disabled=!confirmed.checked});text.addEventListener('input',()=>{confirmed.checked=false;confirm.disabled=true});
 confirm.addEventListener('click',()=>{if(!confirmed.checked)return;approved=true;reviewedText=text.value;$('scene-draft-copy').textContent=reviewedText;scene.classList.add('is-approved');$('gate-title').innerHTML='Revisto pela equipa.<small>O envio é feito na caixa de email.</small>';reviewButton.innerHTML='Rever novamente '+icon('check');dialog.close();apply(continuous,true);$('workflow-live').textContent='Revisão concluída no exemplo. Nenhuma mensagem foi enviada.'});
 window.addEventListener('scroll',onScroll,{passive:true});window.addEventListener('resize',mode,{passive:true});desktop.addEventListener('change',mode);reduced.addEventListener('change',mode);mode();apply(0);
 return {get step(){return current},go};
}
