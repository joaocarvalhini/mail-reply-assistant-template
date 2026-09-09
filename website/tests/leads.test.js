import test from 'node:test';
import assert from 'node:assert/strict';
import { normalizeLead, submitLead } from '../services/leads.js';
const lead={name:' Teste ',email:'exemplo@example.com',store:'Loja fictícia',volume:'0'};
const origin='https://example.com',endpoint={mode:'endpoint',endpoint:'/pedidos'};
test('download funciona sem rede e diz explicitamente que não enviou',async()=>{
 const result=await submitLead(lead,{mode:'download'},{fetchImpl:()=>assert.fail('Não deve enviar dados')});
 assert.equal(result.kind,'download');assert.match(result.text,/Nome: Teste/);assert.match(result.text,/não foi enviado/);
});
test('valida campos antes de qualquer envio',async()=>{
 for(const data of [{...lead,email:'inválido'},{...lead,name:''},{...lead,volume:'-1'},{...lead,volume:'1.2'},{...lead,message:'x'.repeat(2001)}]){
  await assert.rejects(()=>submitLead(data,endpoint,{origin,fetchImpl:()=>assert.fail('Dados inválidos não devem sair')}));
 }
 assert.equal(normalizeLead(lead).volume,'0');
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
