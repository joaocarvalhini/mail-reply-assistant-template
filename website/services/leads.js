export function normalizeLead(data){
 const result={};for(const key of ['name','email','store','commerce','mail','volume','message'])result[key]=String(data[key]??'').trim();
 if(!result.name||!result.store||!/^\S+@\S+\.\S+$/.test(result.email))throw new Error('Preencha o nome, um email válido e a loja.');
 if(result.name.length>100||result.email.length>254||result.store.length>200||result.message.length>2000||result.commerce.length>100||result.mail.length>100)throw new Error('Um dos campos excede o tamanho permitido.');
 if(result.volume!==''&&(!/^\d+$/.test(result.volume)||Number(result.volume)>100000))throw new Error('Indique um volume de emails válido.');
 return result;
}
export function createLeadSummary(data){
 const lead=normalizeLead(data);
 const fields=[['Nome','name'],['Email','email'],['Loja','store'],['Ecommerce','commerce'],['Plataforma de email','mail'],['Emails por dia','volume'],['Mensagem','message']];
 return 'MAIL REPLY ASSISTANT\nPedido de avaliação\n\n'+fields.filter(([,key])=>lead[key]).map(([label,key])=>label+': '+lead[key]).join('\n')+'\n\nResumo guardado localmente. Este pedido não foi enviado.\n';
}
export async function submitLead(data,config,{fetchImpl=globalThis.fetch,origin=globalThis.location?.origin}={}){
 const lead=normalizeLead(data);
 if(config.mode==='download')return {kind:'download',text:createLeadSummary(lead)};
 if(config.mode!=='endpoint'||!config.endpoint)throw new Error('O envio online ainda não está disponível.');
 const url=new URL(config.endpoint,origin);
 if(url.origin!==origin)throw new Error('O destino de envio precisa de pertencer a este website.');
 const response=await fetchImpl(url.href,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(lead),credentials:'same-origin',signal:AbortSignal.timeout(15000)});
 if(!response.ok)throw new Error('O pedido não foi aceite. Tente novamente mais tarde.');
 const receipt=await response.json();
 if(receipt.accepted!==true)throw new Error('Não foi possível confirmar a receção do pedido.');
 return {kind:'accepted'};
}
