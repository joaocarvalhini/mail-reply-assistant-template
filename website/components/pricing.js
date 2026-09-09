import { pricing, validatePricing } from '../content/pricing.js';
import { commercial } from '../content/commercial.js';
import { escapeHTML as e } from './shared.js';

export function renderPricing(config = pricing, commercialConfig = commercial) {
  if (!config.enabled || !commercialConfig.confirmed) return '';
  validatePricing(config);
  if (!config.kits.length) return '';
  const money = value => value == null ? 'Sob proposta' : new Intl.NumberFormat('pt-PT', { style: 'currency', currency: config.currency }).format(value);
  return `<section class="pricing-section wrap section" id="planos"><p class="eyebrow">SOLUÇÕES</p><div class="pricing-kits">${config.kits.map(kit => `<article class="pricing-kit"${kit.featured ? ' data-featured="true"' : ''}>
    ${kit.featured ? '<span class="eyebrow">EM DESTAQUE</span>' : ''}<h3>${e(kit.name)}</h3><p>${e(kit.description)}</p>
    <dl><dt>Implementação</dt><dd>${e(kit.customPriceLabel || money(kit.setup))}</dd>${kit.recurring ? `<dt>Recorrente</dt><dd>${e(money(kit.recurring.amount))} ${e(kit.recurring.cadence)}</dd>` : ''}</dl>
    ${[...(kit.features || []), ...(kit.limits || []), kit.maintenance, kit.api].filter(Boolean).length ? `<ul>${[...(kit.features || []), ...(kit.limits || []), kit.maintenance, kit.api].filter(Boolean).map(x => `<li>${e(x)}</li>`).join('')}</ul>` : ''}
    <button class="button" type="button" data-lead-open>Pedir avaliação</button></article>`).join('')}</div></section>`;
}
