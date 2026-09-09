import { workflowAtmosphere } from './scenery.js';
import { messageSurface } from './message.js';
import { product as p } from '../content/product.js';
import { escapeHTML as e, icon } from './shared.js';

export function renderWorkflow() {
  return `<section class="workflow" id="como-funciona" aria-labelledby="workflow-title">
    <div class="workflow-sticky">${workflowAtmosphere()}<div class="wrap">
      <div class="workflow-heading"><div><p class="eyebrow">DO PEDIDO À REVISÃO</p><h2 id="workflow-title">A mesma mensagem.<br>Um novo ponto de partida.</h2></div><p class="workflow-instruction">O scroll acompanha o percurso.<span>${e(p.demo.notice)}</span></p></div>
      <nav class="workflow-index" aria-label="Etapas da demonstração"><ol>${p.workflow.map((s,i)=>`<li><button type="button" data-step="${i}"${i===0?' aria-current="step"':''}><span>${String(i+1).padStart(2,'0')}</span>${e(s.name)}${i===5?icon('person'):''}</button></li>`).join('')}</ol></nav>
      <div class="workflow-layout"><div class="workflow-scene" id="workflow-scene" data-step="0">
        <div class="scene-meta"><span>CONVERSA / #1042</span><span id="workflow-state">EMAIL RECEBIDO</span></div>
        <div class="scene-track" aria-hidden="true"><span>ENTRADA</span><i></i><span>RASCUNHO</span></div>
        <div class="filter-route" aria-hidden="true"><svg viewBox="0 0 1000 440" preserveAspectRatio="none"><path d="M0 220H210Q270 220 270 140V75H435"/><path d="M0 220H210Q270 220 270 320V380H435"/><path class="retained-route" d="M0 220H620"/></svg><span>APENAS O PEDIDO CONTINUA</span></div>
        <div class="stray-mail stray-one" aria-hidden="true">${icon('mail')}<span>Newsletter</span><em>Filtrada ${icon('arrow')}</em></div>
        <div class="stray-mail stray-two" aria-hidden="true">${icon('mail')}<span>Automático</span><em>Filtrado ${icon('arrow')}</em></div>
        <svg class="context-wires" viewBox="0 0 1000 440" preserveAspectRatio="none" aria-hidden="true"><path d="M100 115H270Q330 115 330 210H500"/><path d="M900 95H760Q680 95 680 210H500"/><path d="M865 365H760Q680 365 680 270H500"/></svg>
        <div class="source-document source-history"><span>01 / HISTÓRICO</span><div class="history-lines" aria-hidden="true"><i></i><i></i><i></i></div><p>O que já foi dito.</p></div>
        <div class="source-document source-policy"><span>02 / POLÍTICAS</span><div class="policy-lines" aria-hidden="true"><i></i><i></i><i></i></div><p>As regras da loja.</p></div>
        <div class="source-document source-order"><span>03 / ENCOMENDA</span><div class="order-line">${icon('order')}<p id="order-state">Expedida.</p></div><small>Quando disponível</small></div>
        <article class="message-object" id="message-object" aria-label="Mensagem fictícia no percurso da automação">${messageSurface()}</article>
        <div class="processing-mark" aria-hidden="true"><span class="processing-lines"><i></i><i></i><i></i></span><span>CONTEXTO → SUGESTÃO</span></div>
        <div class="review-gate" id="review-gate" inert aria-hidden="true"><span class="gate-rule"></span><div><span class="gate-icon">${icon('pause')}</span><span class="review-eyebrow">A AUTOMAÇÃO PARA AQUI</span><p id="gate-title">Revisão necessária.<small>O envio continua na sua equipa.</small></p><button class="button button-review" id="open-review" type="button">Rever exemplo ${icon('arrow')}</button></div></div>
      </div></div>
      <div class="workflow-caption"><div><span class="micro" id="step-count">01 / 06</span><h3 id="step-title">${e(p.workflow[0].title)}</h3><p id="step-description">${e(p.workflow[0].text)}</p></div><div class="workflow-controls"><button class="icon-button" id="previous-step" type="button" aria-label="Etapa anterior" disabled>${icon('arrow')}</button><button class="icon-button" id="next-step" type="button" aria-label="Etapa seguinte">${icon('arrow')}</button></div></div>
      <div class="workflow-tail"><label class="scenario"><input id="missing-data" type="checkbox"><span>Experimentar sem dados da encomenda</span></label><span class="micro">UMA SIMULAÇÃO. O ENVIO É SEMPRE HUMANO.</span></div>
      <div class="workflow-progress" aria-hidden="true"><span></span></div><p class="sr-only" id="workflow-live" role="status"></p>
    </div></div></section>`;
}
