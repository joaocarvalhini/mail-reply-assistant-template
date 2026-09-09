import { leadConfig } from '../content/lead.js';
import { submitLead } from '../services/leads.js';
export function mountLeadForm(){
 const dialog=document.querySelector('#lead-dialog'),form=document.querySelector('#lead-form'),status=document.querySelector('#lead-status'),submit=document.querySelector('#lead-submit');
 document.querySelectorAll('[data-lead-open]').forEach(button=>button.addEventListener('click',()=>dialog.showModal()));
 document.querySelectorAll('[data-close-dialog]').forEach(button=>button.addEventListener('click',()=>button.closest('dialog').close()));
 document.querySelectorAll('dialog').forEach(modal=>modal.addEventListener('keydown',event=>{
  if(event.key!=='Tab')return;
  const controls=[...modal.querySelectorAll('button,input,textarea,summary,a[href],[tabindex="0"]')].filter(el=>!el.disabled&&el.getClientRects().length);
  const first=controls[0],last=controls.at(-1);
  if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus()}
  else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus()}
 }));
 form.addEventListener('submit',async event=>{
  event.preventDefault();if(!form.reportValidity()||submit.disabled)return;
  submit.disabled=true;status.textContent='A preparar o pedido…';
  try{
   const result=await submitLead(Object.fromEntries(new FormData(form)),leadConfig);
   if(result.kind==='download'){
    const url=URL.createObjectURL(new Blob([result.text],{type:'text/plain;charset=utf-8'}));
    const anchor=document.createElement('a');anchor.href=url;anchor.download='mail-reply-assistant-pedido.txt';document.body.append(anchor);anchor.click();anchor.remove();setTimeout(()=>URL.revokeObjectURL(url),5000);
    status.textContent='Resumo preparado para guardar. O pedido não foi enviado.';
   }else{status.textContent='Pedido recebido.';form.reset()}
  }catch(error){status.textContent=error.message||'Não foi possível preparar o pedido.'}
  finally{submit.disabled=false}
 });
 dialog.addEventListener('close',()=>{form.reset();status.textContent=leadConfig.mode==='download'?'O pedido é guardado num ficheiro. Não é enviado.':''});
}
