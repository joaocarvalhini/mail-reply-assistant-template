import { product as p, faq } from '../content/product.js';
import { getCommercialCopy, founders } from '../content/commercial.js';
import { escapeHTML as e, icon } from './shared.js';

export function renderAudience() {
  const a = p.audience;
  return `
<section class="audience wrap section" aria-label="Para quem é"><div class="section-heading"><div><p class="eyebrow">${e(a.eyebrow)}</p><h2>${a.title.split('\n').map(e).join('<br>')}</h2></div><p>${e(a.intro)}</p></div><ul class="fit-list">${a.fits.map(([name,text],i)=>`<li><span>${String(i+1).padStart(2,'0')}</span><div><h3>${e(name)}</h3><p>${e(text)}</p></div></li>`).join('')}</ul><p class="audience-note">${e(a.note)}</p></section>
`;
}

export function renderProblem() {
  const pr = p.problem;
  return `
<section class="problem wrap section" aria-label="O custo dos erros no atendimento"><p class="eyebrow">${e(pr.eyebrow)}</p><h2>${pr.title.split('\n').map(e).join('<br>')}</h2><p class="problem-intro">${e(pr.intro)}</p><ul class="error-costs">${pr.costs.map(([error,cost],i)=>`<li${i===pr.costs.length-1?' class="error-worst"':''}><span>${e(error)}</span><p>${e(cost)}</p></li>`).join('')}</ul><p class="problem-outro">${e(pr.outro)}</p></section>
`;
}

export function renderControl() {
  const c = p.control;
  return `
<section class="control section" id="controlo-humano"><div class="wrap"><div class="section-heading"><div><p class="eyebrow">${e(c.eyebrow)}</p><h2>${c.title.split('\n').map(e).join('<br>')}</h2></div><p>${e(c.intro)}</p></div><div class="control-grid">${c.blocks.map(([micro,title,text])=>`<div><span class="micro">${e(micro)}</span><h3>${e(title)}</h3><p>${e(text)}</p></div>`).join('')}</div><p class="control-final">${icon('person')}<span>${e(c.note)}</span></p></div></section>
`;
}

export function renderProof() {
  const pr = p.proof;
  return `
<section class="proof wrap section" id="resultados"><p class="eyebrow">${e(pr.eyebrow)}</p><h2>${pr.title.split('\n').map(e).join('<br>')}</h2><div class="proof-metrics">${pr.metrics.map(([value,text])=>`<div><strong>${e(value)}</strong><p>${e(text)}</p></div>`).join('')}</div><p class="proof-context">${e(pr.context)}</p></section>
`;
}

export function renderIntegrations() {
  return `
<section class="integrations wrap section" id="integracoes"><div><p class="eyebrow">LIGAÇÕES REAIS</p><h2>Onde encaixa<br>hoje.</h2></div><div class="integration-path">${p.integrations.map((x,i)=>`${i?'<span class="integration-bridge" aria-hidden="true"></span>':''}<div>${icon(x.icon)}<span>${e(x.name)}<small>${e(x.purpose)}</small></span></div>`).join('')}<p>${e(p.integrationNote)}</p></div></section>
`;
}

export function renderImplementation() {
  const im = p.implementation;
  return `
<section class="implementation section" id="implementacao"><div class="wrap"><div class="section-heading"><div><p class="eyebrow">${e(im.eyebrow)}</p><h2>${im.title.split('\n').map(e).join('<br>')}</h2></div><p>${e(im.intro)}</p></div><ol class="implementation-line">${im.steps.map(([name,text],i)=>`<li><span>${String(i+1).padStart(2,'0')}</span><h3>${e(name)}</h3><p>${e(text)}</p></li>`).join('')}</ol><div class="trial"><div><span class="micro">${e(im.trial.name)}</span><h3>${e(im.trial.title)}</h3></div><p>${e(im.trial.text)}</p></div></div></section>
`;
}

export function renderCommercial() {
  const commercial = getCommercialCopy();
  return `
<section class="commercial wrap section" id="comercial"><div class="section-heading"><div><p class="eyebrow">MODELO COMERCIAL</p><h2>${commercial.title.split('\n').map(e).join('<br>')}</h2></div><p>${e(commercial.introduction)}</p></div><div class="commercial-model"><div><span class="micro">UMA VEZ</span><h3>Implementação</h3><p>${e(commercial.initial)}</p></div><div><span class="micro">RECORRENTE</span><h3>Mensalidade</h3><p>${e(commercial.operation)}</p></div><div><span class="micro">QUANDO APLICÁVEL</span><h3>Utilização da IA</h3><p>${e(commercial.usage)}</p></div></div><div class="founders"><div><p class="eyebrow">${e(founders.eyebrow)}</p><h3>${e(founders.title)}</h3><p>${e(founders.text)}</p></div><div class="founders-actions"><button class="button" type="button" data-lead-open>Pedir avaliação da minha loja ${icon('arrow')}</button><a class="text-link" href="${e(p.pdf)}" target="_blank" rel="noopener">Funcionamento e custos <span>PDF ↗</span><span class="sr-only"> (abre numa nova janela)</span></a></div></div></section>
`;
}

export function renderCosts() {
  return `
<section class="costs wrap section" id="custos"><div class="cost-overview"><div><p class="eyebrow">UTILIZAÇÃO DA IA</p><h2>O conteúdo conta.</h2><p>O custo depende do que é processado, do modelo e das operações realizadas.</p></div><div class="token-path"><span>EMAIL + CONTEXTO<small>Tokens de entrada</small></span>${icon('arrow')}<strong>IA</strong>${icon('arrow')}<span>CONTEÚDO GERADO<small>Tokens de saída</small></span></div></div><details class="technical-detail"><summary>O que pode aumentar o consumo? ${icon('plus')}</summary><div><p>Emails longos, histórico, políticas, dados de encomenda, imagens, reavaliações e testes. Tokens são pequenas unidades de conteúdo, como partes de palavras.</p><p>Filtrar antes de consultar a IA evita esse consumo. Uma análise pode ter custo mesmo sem rascunho; operações adicionais também podem ser cobradas. A cache pode reduzir parte do custo, com regras e tarifas próprias.</p><p>Quem paga e como é faturado fica definido na proposta. Estima-se com emails representativos e confirma-se com o consumo real. Os registos permitem acompanhar a utilização; as tarifas são as do fornecedor.</p></div></details><div class="roi"><div><p class="eyebrow">UMA HIPÓTESE DE TEMPO LIBERTADO</p><div class="roi-equation"><span><b id="roi-emails">${p.roi.emails}</b><small>emails / dia</small></span><i>×</i><span><b id="roi-days">${p.roi.days}</b><small>dias úteis</small></span><i>×</i><span><b id="roi-minutes">${p.roi.minutes}</b><small>minutos poupados</small></span><i>=</i></div><p class="roi-minutes" id="roi-total">${new Intl.NumberFormat('pt-PT').format(p.roi.emails*p.roi.days*p.roi.minutes)} minutos, já descontando a revisão.</p></div><div class="roi-result"><output id="roi-hours">${p.roi.emails*p.roi.days*p.roi.minutes/60}</output><span>horas / mês</span><p>${e(p.roi.disclaimer)}</p></div></div><details class="technical-detail" id="roi-calculator"><summary>Adaptar o exemplo à sua hipótese ${icon('plus')}</summary><div><div class="roi-inputs">${[['emails','Emails por dia',0,100,p.roi.emails,1],['days','Dias úteis',1,31,p.roi.days,1],['minutes','Minutos poupados por email',0,10,p.roi.minutes,.5]].map(([id,label,min,max,value,step])=>`<label for="input-${id}">${label}<output id="value-${id}">${value}</output><input type="range" id="input-${id}" min="${min}" max="${max}" step="${step}" value="${value}"></label>`).join('')}</div><p>Compare o valor do tempo poupado com API, infraestrutura, acompanhamento e uma parcela do investimento inicial. Poucas mensagens ou muita correção podem reduzir o retorno. Só há redução direta de despesas se evitar custos efetivos.</p><button type="button" class="quiet-button" id="reset-roi">Repor exemplo ${icon('reply')}</button></div></details><p id="roi-live" class="sr-only" role="status"></p></section>
`;
}

export function renderSecurity() {
  const s = p.security;
  return `
<section class="security wrap section" id="seguranca"><div class="section-heading"><div><p class="eyebrow">${e(s.eyebrow)}</p><h2>${s.title.split('\n').map(e).join('<br>')}</h2></div><p>${e(p.dataNotice)}</p></div><ul class="security-list">${s.points.map(point=>`<li>${icon('check')}<span>${e(point)}</span></li>`).join('')}<li>${icon('check')}<span>${e(p.limits)}</span></li></ul></section>
`;
}

export function renderFaq() {
  return `
<section class="faq wrap section" id="faq"><div><p class="eyebrow">O ESSENCIAL, COM CLAREZA</p><h2>Antes de avançar.</h2><a class="text-link" href="${e(p.pdf)}" target="_blank" rel="noopener">Funcionamento e custos <span>PDF ↗</span><span class="sr-only"> (abre numa nova janela)</span></a></div><div class="faq-list">${faq.map(([q,a])=>`<details><summary>${e(q)}${icon('plus')}</summary><div><p>${e(a)}</p></div></details>`).join('')}</div></section>
`;
}

export function renderClosing() {
  return `
<section class="closing wrap"><svg class="closing-art" viewBox="0 0 500 370" aria-hidden="true"><g transform="translate(55 70) rotate(-12 200 110)"><path class="closing-fold" d="M0 0h380v240H0zM0 0l190 142L380 0M0 240l126-110m254 110L254 130"/><path class="closing-reply" d="m170 108-38 34 38 34m-38-34h88q60 0 60 62"/></g></svg><p class="eyebrow">O PRÓXIMO PASSO</p><h2>Os emails repetem-se.<br>A sua atenção faz falta na loja.</h2><button class="button" type="button" data-lead-open>Pedir avaliação da minha loja ${icon('arrow')}</button><p>Vamos perceber o seu contexto antes de propor uma solução.</p></section>
`;
}
