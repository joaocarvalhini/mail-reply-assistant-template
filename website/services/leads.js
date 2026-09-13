// The site owns exactly these four fields. They have no equivalent in the
// contract, which describes a shop and not the person asking. Everything else
// the form collects is a qualification answer whose definition lives in
// website/content/qualificacao.json -- there is no third category, and a test
// enforces it by comparing the rendered inputs against these keys plus the
// contract's.
//
// `website` and the contract's `qual.website` do describe the same thing. That
// duplication is deliberate and not an oversight: step 1 is prerendered so it
// can serve as the fallback, and the contract only exists after a fetch. The
// site never shows `qual.website`.
export const CONTACT_FIELDS={
 name:   {label:'Nome',    required:true,  max:100},
 email:  {label:'Email',   required:true,  max:254, pattern:/^\S+@\S+\.\S+$/},
 website:{label:'Website', required:true,  max:200},
 message:{label:'Mensagem',required:false, max:2000},
};
const OBRIGATORIOS='Preencha o nome, um email válido e o website da loja.';

export function normalizeLead(data){
 const result={};
 // Qualification answers arrive under their contract keys and are never read
 // here: they travel through normalizeQualification, labelled by the contract.
 for(const key of Object.keys(CONTACT_FIELDS))result[key]=String(data[key]??'').trim();
 for(const [key,rule] of Object.entries(CONTACT_FIELDS)){
  if(rule.required&&!result[key])throw new Error(OBRIGATORIOS);
  if(rule.pattern&&!rule.pattern.test(result[key]))throw new Error(OBRIGATORIOS);
  if(result[key].length>rule.max)throw new Error('Um dos campos excede o tamanho permitido.');
 }
 return result;
}

// `qualification` are [question, answer] pairs already labelled with the
// contract's own wording, so nothing here needs to know what the questions are.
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
 const extra=normalizeQualification(qualification);
 const base='MAIL REPLY ASSISTANT\nPedido de avaliação\n\n'+Object.entries(CONTACT_FIELDS)
  .filter(([key])=>lead[key]).map(([key,rule])=>rule.label+': '+lead[key]).join('\n');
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
 const body=extra.length?{...lead,qualificacao:Object.fromEntries(extra)}:{...lead};
 // Honeypot: o campo escondido chama-se `notas` no HTML — um nome neutro,
 // fora do vocabulário do autofill (`empresa` era preenchido como
 // organização). O contrato com o servidor continua a chamar-lhe `empresa` e
 // tem de ir vazio: o servidor finge o sucesso e não guarda nada quando vem
 // preenchido.
 body.empresa=String(data.notas??'');
 const response=await fetchImpl(url.href,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),credentials:'same-origin',signal:AbortSignal.timeout(15000)});
 if(!response.ok)throw new Error('O pedido não foi aceite. Tente novamente mais tarde.');
 const receipt=await response.json();
 // Sucesso exige o recibo completo — accepted:true E o `id` da linha criada:
 // o servidor responde 202 accepted:true SEM id quando o honeypot vem
 // preenchido (descarte silencioso de spam), e aceitar isso anunciava um
 // pedido que não persistiu nada.
 if(receipt.accepted!==true||typeof receipt.id!=='string'||!receipt.id)throw new Error('Não foi possível confirmar a receção do pedido.');
 return {kind:'accepted',id:receipt.id};
}
