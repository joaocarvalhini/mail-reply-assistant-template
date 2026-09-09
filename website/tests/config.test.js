import test from 'node:test';
import assert from 'node:assert/strict';
import { commercial, commercialModels, getCommercialCopy } from '../content/commercial.js';
import { renderPricing } from '../components/pricing.js';
import { validatePricing, pricing } from '../content/pricing.js';
import { product } from '../content/product.js';
const config=()=>({enabled:true,currency:'EUR',kits:[{id:'test',name:'Exemplo de teste',setup:null,recurring:{amount:null,cadence:'mensal'},features:[],limits:[]}]});

test('publicação atual não decide o modelo nem publica preços',()=>{
 assert.equal(commercial.confirmed,false);assert.equal(commercial.model,null);assert.equal(pricing.enabled,false);
 for(const model of Object.values(commercialModels))assert.equal(getCommercialCopy({...commercial,model}),commercial.neutral);
 assert.equal(renderPricing(config(),commercial),'');
});
test('ambos os modelos confirmados usam apenas a configuração central',()=>{
 for(const model of Object.values(commercialModels))assert.equal(getCommercialCopy({...commercial,confirmed:true,model}),commercial.models[model]);
 assert.throws(()=>getCommercialCopy({...commercial,confirmed:true,model:'unknown'}));
});
test('preço por definir não equivale a zero e não surge um plano vazio',()=>{
 const html=renderPricing(config(),{confirmed:true});assert.match(html,/Sob proposta/);assert.doesNotMatch(html,/0,00/);
 const defined=config();defined.kits[0].setup=0;assert.match(renderPricing(defined,{confirmed:true}),/0,00/);
 assert.equal(renderPricing({enabled:true,currency:'EUR',kits:[]},{confirmed:true}),'');
});
test('kits rejeitam valores negativos, texto no preço e identidades repetidas',()=>{
 for(const value of [-1,NaN,Infinity,'99']){const c=config();c.kits[0].setup=value;assert.throws(()=>validatePricing(c))}
 const c=config();c.kits.push({...c.kits[0]});assert.throws(()=>validatePricing(c));
});
test('kits escapam textos configuráveis e aceitam múltiplos kits',()=>{
 const c=config();c.kits[0].name='<img src=x onerror=alert(1)>';
 c.kits.push({...c.kits[0],id:'second',name:'Segundo',features:['<script>unsafe</script>']});
 const html=renderPricing(c,{confirmed:true});assert.doesNotMatch(html,/<img|<script>/);assert.match(html,/&lt;img/);assert.equal((html.match(/class="pricing-kit"/g)||[]).length,2);
});
test('a ilustração mantém a aritmética e a ressalva factual',()=>{
 assert.equal(product.roi.emails*product.roi.days*product.roi.minutes/60,22);
 assert.match(product.roi.disclaimer,/Não é um resultado medido nem uma garantia/);
});
