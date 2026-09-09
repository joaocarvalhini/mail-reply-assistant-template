import { leadConfig, stepConfig } from '../content/lead.js';
import { submitLead } from '../services/leads.js';
import { loadContract, stepFields, siteFields, visibleFields, pruneAnswers, answeredPairs } from '../services/qualificacao.js';
import { renderStep } from './qualificacao.js';
import { escapeHTML as e } from './shared.js';

// Step 1 asks for the minimum contact information. Completing it does NOT mean
// the lead was captured: in this phase there is no endpoint, no database and no
// external service. If the visitor closes the page, what they typed is gone --
// the summary only exists once they press the button and the browser writes the
// file. Persistence and delivery are later, functional work.
const STEP_ORDER=['contacto','operacao','contexto'];

export function mountLeadForm(){
 const dialog=document.querySelector('#lead-dialog'),form=document.querySelector('#lead-form'),status=document.querySelector('#lead-status'),submit=document.querySelector('#lead-submit');
 document.querySelectorAll('[data-lead-open]').forEach(button=>button.addEventListener('click',()=>dialog.showModal()));
 document.querySelectorAll('[data-close-dialog]').forEach(button=>button.addEventListener('click',()=>button.closest('dialog').close()));
 document.querySelectorAll('dialog').forEach(modal=>modal.addEventListener('keydown',event=>{
  if(event.key!=='Tab')return;
  const controls=[...modal.querySelectorAll('button,input,textarea,select,summary,a[href],[tabindex="0"]')].filter(el=>!el.disabled&&el.getClientRects().length);
  const first=controls[0],last=controls.at(-1);
  if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus()}
  else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus()}
 }));

 let steps=null; // stays null unless the contract loads
 form.addEventListener('submit',async event=>{
  event.preventDefault();if(!form.reportValidity()||submit.disabled)return;
  submit.disabled=true;status.textContent='A preparar o pedido…';
  try{
   const data=Object.fromEntries(new FormData(form));
   const result=await submitLead(data,leadConfig,{qualification:steps?steps.pairs():[]});
   if(result.kind==='download'){
    const url=URL.createObjectURL(new Blob([result.text],{type:'text/plain;charset=utf-8'}));
    const anchor=document.createElement('a');anchor.href=url;anchor.download='mail-reply-assistant-pedido.txt';document.body.append(anchor);anchor.click();anchor.remove();setTimeout(()=>URL.revokeObjectURL(url),5000);
    status.textContent='Resumo preparado para guardar. O pedido não foi enviado.';
   }else{status.textContent='Pedido recebido.';form.reset()}
  }catch(error){status.textContent=error.message||'Não foi possível preparar o pedido.'}
  finally{submit.disabled=false}
 });
 dialog.addEventListener('close',()=>{form.reset();steps?.reset();status.textContent=leadConfig.mode==='download'?'O pedido é guardado num ficheiro. Não é enviado.':''});

 // Progressive enhancement. Any failure leaves the short form exactly as it is.
 enhance(form,submit).then(controller=>{steps=controller}).catch(()=>{});
}

async function enhance(form,submit){
 const contract=await loadContract();
 if(!contract){console.warn('[lead] contrato de qualificação indisponível; fica o formulário curto.');return null}
 const fields=siteFields(contract);
 const contacto=form.querySelector('#lead-step-contacto');
 if(!fields.length||!contacto)return null;

 const host=document.createElement('div');
 host.id='lead-steps';
 host.innerHTML=STEP_ORDER.slice(1).map(id=>
  '<section class="lead-step" data-step="'+id+'" hidden aria-labelledby="lead-title-'+id+'">'+
  '<h3 class="step-title" id="lead-title-'+id+'" tabindex="-1">'+e(stepConfig[id].titulo)+'</h3>'+
  '<p class="step-note">'+e(stepConfig[id].nota)+'</p>'+
  renderStep(stepFields(contract,id))+'</section>').join('');
 contacto.after(host);

 // `message` is prerendered inside step 1 so the fallback has it, and moves to
 // the end of the last step once there are questions to ask first. One
 // definition in the markup, in the right place in both modes.
 const mensagem=form.querySelector('#lead-message-label');
 const ultimo=host.querySelector('.lead-step[data-step="contexto"]');
 if(mensagem&&ultimo)ultimo.append(mensagem);

 // Step 1 keeps its prerendered markup and only gains a heading, so the first
 // step and the fallback are literally the same fields and cannot drift apart.
 const heading=document.createElement('h3');
 heading.className='step-title';heading.id='lead-title-contacto';heading.tabIndex=-1;
 heading.textContent=stepConfig.contacto.titulo;
 contacto.prepend(heading);
 contacto.setAttribute('aria-labelledby','lead-title-contacto');

 const nav=document.createElement('div');
 nav.className='lead-nav';nav.id='lead-nav';
 nav.innerHTML='<button class="quiet-button" type="button" data-nav="back">'+e(stepConfig.voltar)+'</button>'+
  '<p class="step-progress" id="lead-progress" aria-live="polite"></p>'+
  '<button class="button" type="button" data-nav="next">'+e(stepConfig.avancar)+'</button>';
 submit.before(nav);

 const sections=STEP_ORDER.map(id=>form.querySelector('.lead-step[data-step="'+id+'"]'));
 const back=nav.querySelector('[data-nav="back"]'),next=nav.querySelector('[data-nav="next"]');
 const progress=nav.querySelector('#lead-progress');
 let current=0;

 function answers(){
  const data=Object.fromEntries(new FormData(form));
  return Object.fromEntries(fields.map(field=>[field.chave,data[field.chave]]).filter(([,value])=>value!==undefined));
 }

 function syncConditionals(){
  const kept=pruneAnswers(fields,answers());
  const shown=new Set(visibleFields(fields,kept).map(field=>field.chave));
  for(const field of fields){
   const node=form.querySelector('.field[data-campo="'+CSS.escape(field.chave)+'"]');
   if(!node)continue;
   const active=shown.has(field.chave);
   node.hidden=!active;
   // Clearing the inputs of a closed branch is what makes the pruning real in
   // the data, and not only on screen.
   if(!active)node.querySelectorAll('input,select,textarea').forEach(input=>{
    if(input.type==='radio'||input.type==='checkbox')input.checked=false;else input.value='';
   });
  }
 }

 function show(index,{focus=true}={}){
  current=Math.max(0,Math.min(index,sections.length-1));
  sections.forEach((section,i)=>{if(section)section.hidden=i!==current});
  back.hidden=current===0;
  next.hidden=current===sections.length-1;
  progress.textContent=stepConfig.progresso(current+1,sections.length);
  if(focus)sections[current]?.querySelector('.step-title')?.focus();
  const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
  form.closest('dialog')?.scrollTo({top:0,behavior:reduced?'auto':'smooth'});
 }

 next.addEventListener('click',()=>{
  // Only step 1 is required, and it is validated before leaving it. Everything
  // after is optional: stopping halfway must never cost what was already typed.
  if(current===0){
   const required=[...contacto.querySelectorAll('input,select,textarea')].filter(input=>input.required);
   if(required.some(input=>!input.reportValidity()))return;
  }
  show(current+1);
 });
 back.addEventListener('click',()=>show(current-1));
 form.addEventListener('change',syncConditionals);
 form.addEventListener('input',syncConditionals);

 syncConditionals();
 show(0,{focus:false});
 form.dataset.enhanced='true';
 return {
  pairs:()=>answeredPairs(fields,pruneAnswers(fields,answers())),
  reset(){syncConditionals();show(0,{focus:false})},
 };
}
