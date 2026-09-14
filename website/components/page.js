import { renderHeader, renderFooter } from './header.js';
import { renderHero } from './hero.js';
import { renderWorkflow } from './workflow.js';
import { renderAudience, renderProblem, renderControl, renderProof, renderIntegrations, renderImplementation, renderCommercial, renderCosts, renderSecurity, renderFaq, renderClosing } from './sections.js';
import { renderReviewDialog, renderLeadDialog, renderOnboardingDialog } from './dialogs.js';
import { renderPricing } from './pricing.js';

export function renderPage() {
  return [
    renderHeader(),
    '<main id="principal" tabindex="-1">',
    renderHero(),
    renderAudience(),
    renderProblem(),
    renderWorkflow(),
    renderControl(),
    renderProof(),
    renderImplementation(),
    renderIntegrations(),
    renderCommercial(),
    renderCosts(),
    renderPricing(),
    renderSecurity(),
    renderFaq(),
    renderClosing(),
    '</main>',
    renderFooter(),
    renderReviewDialog(),
    renderLeadDialog(),
    renderOnboardingDialog(),
  ].join('\n');
}
