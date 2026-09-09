export function normalizeLead(data){
 const result={};for(const key of ['name','email','website','commerce','mail','volume','message'])result[key]=String(data[key]??'').trim();
 if(!result.name||!result.website||!/^\S+@\S+\.\S+$/.test(result.email))throw new Error('Preencha o nome, um email válido e o website da loja.');
 if(result.name.length>100||result.email.length>254||result.website.length>200||result.message.length>2000||result.commerce.length>100||result.mail.length>100)throw new Error('Um dos campos excede o tamanho permitido.');
 if(result.volume!==''&&(!/^\d+$/.test(result.volume)||Number(result.volume)>100000))throw new Error('Indique um volume de emails válido.');
 return result;
}
// `qualification` are [question, answer] pairs already labelled with the
// contract's own wording. They are appended and never merged into the list
// below: that list is the legacy field set, removed in a later phase, and
// mixing the two now would make the removal harder to see.
export function normalizeQualification(pairs){
 return (pairs||[])
  .map(([question,answer])=>[String(question??'').trim(),String(answer??'').trim()])
  .filter(([question,answer])=>question&&answer)
  .map(([question,answer])=>{
   if(question.length>300||answer.length>2000)throw new Error('Uma das respostas excede o tamanho permitido.');
   return [question,answer];
  });
}
export function createLeadSummary(data,qualification){
 const lead=normalizeLead(data);
 const fields=[['Nome','name'],['Email','email'],['Website','website'],['Ecommerce','commerce'],['Plataforma de email','mail'],['Emails por dia','volume'],['Mensagem','message']];
 const extra=normalizeQualification(qualification);
 const base='MAIL REPLY ASSISTANT\nPedido de avaliação\n\n'+fields.filter(([,key])=>lead[key]).map(([label,key])=>label+': '+lead[key]).join('\n');
 const extras=extra.length?'\n\nQUALIFICAÇÃO\n'+extra.map(([question,answer])=>question+'\n  '+answer).join('\n'):'';
 return base+extras+'\n\nResumo guardado localmente. Este pedido não foi enviado.\n';
}
export async function submitLead(data,config,{fetchImpl=globalThis.fetch,origin=globalThis.location?.origin,qualification}={}){
 const lead=normalizeLead(data);
 const extra=normalizeQualification(qualification);
 if(config.mode==='download')return {kind:'download',text:createLeadSummary(lead,extra)};
 if(config.mode!=='endpoint'||!config.endpoint)throw new Error('O envio online ainda não está disponível.');
 const url=new URL(config.endpoint,origin);
 if(url.origin!==origin)throw new Error('O destino de envio precisa de pertencer a este website.');
 const response=await fetchImpl(url.href,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(extra.length?{...lead,qualificacao:Object.fromEntries(extra)}:lead),credentials:'same-origin',signal:AbortSignal.timeout(15000)});
 if(!response.ok)throw new Error('O pedido não foi aceite. Tente novamente mais tarde.');
 const receipt=await response.json();
 if(receipt.accepted!==true)throw new Error('Não foi possível confirmar a receção do pedido.');
 return {kind:'accepted'};
}
