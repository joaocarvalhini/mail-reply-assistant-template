import { product as p } from '../content/product.js';
import { escapeHTML as e, icon, mark } from './shared.js';

export function renderHeader() {
  return `
<header class="site-header"><div class="wrap header-inner"><a class="brand" href="#" aria-label="Mail Reply Assistant, início">${mark}<span>Mail Reply<strong>Assistant</strong></span></a><nav aria-label="Navegação principal"><a href="#como-funciona">Como funciona</a><a href="#controlo-humano">Controlo humano</a><a href="#resultados">Resultados</a><a href="#implementacao">Implementação</a><a href="#faq">FAQ</a></nav><button class="header-cta" type="button" data-lead-open>Pedir avaliação ${icon('arrow')}</button></div></header>
`;
}

export function renderFooter() {
  return `
<footer class="site-footer wrap"><a class="brand" href="#">${mark}<span>Mail Reply<strong>Assistant</strong></span></a><span>Automação de apoio ao atendimento por email.</span><a href="${e(p.pdf)}" download="Mail Reply Assistant - Funcionamento e custos.pdf">Descarregar apresentação ${icon('down')}</a></footer>
`;
}
