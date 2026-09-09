import test from 'node:test';
import assert from 'node:assert/strict';
import { normalizeLead, submitLead, createLeadSummary, CONTACT_FIELDS } from '../services/leads.js';
const lead={name:' Teste ',email:'exemplo@example.com',website:'Loja fictícia'};
const origin='https://example.com',endpoint={mode:'endpoint',endpoint:'/pedidos'};
test('download funciona sem rede e diz explicitamente que não enviou',async()=>{
 const result=await submitLead(lead,{mode:'download'},{fetchImpl:()=>assert.fail('Não deve enviar dados')});
 assert.equal(result.kind,'download');assert.match(result.text,/Nome: Teste/);assert.match(result.text,/não foi enviado/);
});
test('valida campos antes de qualquer envio',async()=>{
 for(const data of [{...lead,email:'inválido'},{...lead,name:''},{...lead,website:''},{...lead,message:'x'.repeat(2001)}]){
  await assert.rejects(()=>submitLead(data,endpoint,{origin,fetchImpl:()=>assert.fail('Dados inválidos não devem sair')}));
 }
 assert.deepEqual(Object.keys(normalizeLead(lead)),['name','email','website','message']);
});
test('destino ausente ou externo é rejeitado antes da rede',async()=>{
 for(const config of [{mode:'endpoint'}, {...endpoint,endpoint:'https://outside.example/pedidos'},{...endpoint,endpoint:'//outside.example/pedidos'},{mode:'unknown'}]){
  await assert.rejects(()=>submitLead(lead,config,{origin,fetchImpl:()=>assert.fail('Destino inválido')}));
 }
});
test('HTTP 200 só por si não confirma receção',async()=>{
 for(const response of [{ok:false},{ok:true,json:async()=>({})},{ok:true,json:async()=>({accepted:false})},{ok:true,json:async()=>{throw Error('HTML em vez de JSON')}}])await assert.rejects(()=>submitLead(lead,endpoint,{origin,fetchImpl:async()=>response}));
});
test('envio futuro requer confirmação explícita do endpoint',async()=>{
 const result=await submitLead(lead,endpoint,{origin,fetchImpl:async(url,options)=>{
  assert.equal(url,'https://example.com/pedidos');assert.equal(options.method,'POST');assert.equal(JSON.parse(options.body).name,'Teste');assert.equal(options.credentials,'same-origin');return {ok:true,json:async()=>({accepted:true})};
 }});assert.equal(result.kind,'accepted');
});

// ── Fase 2 ────────────────────────────────────────────────────────────────
// A qualificação é anexada ao resumo. A lista legada acima fica intacta: a sua
// remoção é a Fase 3, e misturar as duas agora escondia essa remoção.
test('só o passo 1 já produz um resumo válido, sem qualificação nenhuma',async()=>{
 const result=await submitLead(lead,{mode:'download'},{fetchImpl:()=>assert.fail('Não deve enviar dados')});
 assert.match(result.text,/Nome: Teste/);
 assert.doesNotMatch(result.text,/QUALIFICAÇÃO/);
 assert.match(result.text,/não foi enviado/);
});
test('as respostas de qualificação entram com a redação do contrato',async()=>{
 const pares=[['Onde está a caixa de email do apoio ao cliente?','Microsoft 365 / Outlook']];
 const result=await submitLead(lead,{mode:'download'},{qualification:pares});
 assert.match(result.text,/QUALIFICAÇÃO/);
 assert.match(result.text,/Onde está a caixa de email do apoio ao cliente\?\n {2}Microsoft 365 \/ Outlook/);
});
test('pares vazios ou incompletos não sujam o resumo',async()=>{
 const result=await submitLead(lead,{mode:'download'},{qualification:[['Pergunta',''],['','Resposta'],[null,null]]});
 assert.doesNotMatch(result.text,/QUALIFICAÇÃO/);
});
test('os limites de comprimento aplicam-se também à qualificação',async()=>{
 for(const par of [[['Pergunta','x'.repeat(2001)]],[['p'.repeat(301),'Resposta']]]){
  await assert.rejects(()=>submitLead(lead,{mode:'download'},{qualification:par}));
 }
});
test('a qualificação viaja no corpo do envio, quando houver destino',async()=>{
 const pares=[['Pergunta','Resposta']];
 await submitLead(lead,endpoint,{origin,qualification:pares,fetchImpl:async(url,options)=>{
  const body=JSON.parse(options.body);
  assert.equal(body.name,'Teste');
  assert.deepEqual(body.qualificacao,{Pergunta:'Resposta'});
  return {ok:true,json:async()=>({accepted:true})};
 }});
});

// ── Fase 3 ────────────────────────────────────────────────────────────────
// O site define os campos de contacto; o contrato define os de qualificação.
// Não há terceira categoria, e estes testes é que a impedem de aparecer.
test('os campos de contacto são quatro e nenhum é do contrato',()=>{
 assert.deepEqual(Object.keys(CONTACT_FIELDS),['name','email','website','message']);
 for(const key of Object.keys(CONTACT_FIELDS))assert.ok(!key.startsWith('qual.'),key+' parece um campo do contrato');
});
test('o normalizeLead ignora tudo o que não seja contacto',()=>{
 const sujo={...lead,'qual.plataforma':'Shopify','qual.volume_emails_dia':'45',inventado:'x',commerce:'legado',volume:'99'};
 assert.deepEqual(Object.keys(normalizeLead(sujo)),['name','email','website','message']);
});
test('o resumo de um contacto simples não menciona os campos legados',()=>{
 const texto=createLeadSummary({...lead,message:'Duas lojas na mesma conta.'});
 assert.match(texto,/Mensagem: Duas lojas na mesma conta\./);
 for(const rotulo of ['Ecommerce','Plataforma de email','Emails por dia'])assert.doesNotMatch(texto,new RegExp(rotulo));
});
