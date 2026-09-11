import { renderHeader, renderFooter } from './header.js';
import { renderHero } from './hero.js';
import { renderWorkflow } from './workflow.js';
import { renderProblem, renderControlNote, renderIntegrations, renderImplementation, renderCosts, renderFaq, renderClosing } from './sections.js';
import { renderReviewDialog, renderLeadDialog, renderOnboardingDialog } from './dialogs.js';
import { renderPricing } from './pricing.js';

export function renderPage() {
  return [
    renderHeader(),
    '<main id="principal" tabindex="-1">',
    renderHero(),
    renderProblem(),
    renderWorkflow(),
    renderControlNote(),
    renderIntegrations(),
    renderImplementation(),
    renderCosts(),
    renderPricing(),
    renderFaq(),
    renderClosing(),
    '</main>',
    renderFooter(),
    renderReviewDialog(),
    renderLeadDialog(),
    renderOnboardingDialog(),
  ].join('\n');
}
