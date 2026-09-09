import { icon } from './shared.js';

export function heroAtmosphere() {
  return `<div class="hero-atmosphere" aria-hidden="true">
    <div class="atmosphere-light light-deep"></div><div class="atmosphere-light light-near"></div>
    <div class="atmosphere-grain"></div><canvas class="data-field" data-field="hero"></canvas>
    <svg class="atmosphere-routes" viewBox="0 0 1440 900" preserveAspectRatio="none"><path d="M1440 156H1100Q930 156 930 330V500Q930 610 755 610H670"/><path d="M1440 740H1260Q1100 740 1100 580V430Q1100 340 995 340H920"/></svg>
  </div>`;
}

export function heroContext() {
  return `<div class="hero-context" aria-hidden="true">
    <svg class="hero-routing" viewBox="0 0 700 600" preserveAspectRatio="none"><path d="M110 395H220Q255 395 255 335V260Q255 220 305 220"/><path d="M565 150H500Q460 150 460 205V230Q460 280 410 280"/></svg>
    <div class="context-slip slip-policy"><span>${icon('reply')} POLÍTICAS DA LOJA</span><i></i><i></i><b>CONTEXTO</b></div>
    <div class="context-slip slip-order"><span>${icon('order')} ENCOMENDA #1042</span><p>Expedida.</p><b>DADOS DO EXEMPLO</b></div>
  </div>`;
}

export function workflowAtmosphere() {
  return `<div class="workflow-atmosphere" aria-hidden="true"><div class="workflow-light"></div><canvas class="data-field" data-field="workflow"></canvas><svg class="workflow-routing" viewBox="0 0 1100 600" preserveAspectRatio="none"><path d="M0 290H1100"/><path d="M0 120H190Q290 120 290 220V290"/><path d="M1100 455H935Q850 455 850 375V290"/></svg></div>`;
}
