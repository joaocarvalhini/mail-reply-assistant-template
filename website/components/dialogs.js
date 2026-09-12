import { leadConfig } from '../content/lead.js';
import { onboardingConfig, onboardingContract } from '../content/onboarding.js';
import { contractBlocks } from '../services/onboarding.js';
import { renderBlock } from './onboarding.js';
import { escapeHTML as e, icon } from './shared.js';

export function renderReviewDialog() {
  return `
<dialog id="review-dialog" aria-labelledby="review-dialog-title"><div class="dialog-top"><span class="eyebrow">DEMONSTRAÇÃO · DADOS FICTÍCIOS</span><button class="icon-button" type="button" data-close-dialog aria-label="Fechar revisão">${icon('close')}</button></div><h2 id="review-dialog-title">A última palavra é sua.</h2><p id="review-intro">Confirme e edite o exemplo antes de concluir a revisão.</p><label for="review-text">Rascunho de exemplo</label><textarea id="review-text" rows="8" spellcheck="false"></textarea><label class="checkbox-label"><input type="checkbox" id="review-confirmed"><span>Confirmei os dados deste exemplo.</span></label><button class="button" id="confirm-review" type="button" disabled>Concluir revisão ${icon('check')}</button><p class="dialog-note">Esta demonstração não envia emails.</p></dialog>
`;
}

export function renderLeadDialog() {
  return `
<dialog id="lead-dialog" aria-labelledby="lead-title"><div class="dialog-top"><span class="eyebrow">AVALIAÇÃO DA SUA OPERAÇÃO</span><button class="icon-button" type="button" data-close-dialog aria-label="Fechar pedido">${icon('close')}</button></div><h2 id="lead-title">${e(leadConfig.title)}</h2><p id="lead-notice">${e(leadConfig.mode==='download'?leadConfig.downloadNotice:'Partilhe o contexto necessário para avaliar a implementação.')}</p><form id="lead-form"><div id="lead-step-contacto" class="lead-step" data-step="contacto"><div class="form-pair"><label for="lead-name">Nome<input name="name" id="lead-name" autocomplete="name" required maxlength="100"></label><label for="lead-email">Email<input name="email" id="lead-email" type="email" autocomplete="email" required maxlength="254"></label></div><label for="lead-website">Website da loja<input name="website" id="lead-website" type="url" autocomplete="url" required maxlength="200" placeholder="https://"></label><input name="empresa" id="lead-empresa" type="text" tabindex="-1" autocomplete="off" hidden aria-hidden="true"><label for="lead-message" id="lead-message-label">Quer acrescentar alguma informação? (opcional)<textarea name="message" id="lead-message" rows="3" maxlength="2000"></textarea></label></div><button class="button" type="submit" id="lead-submit">${e(leadConfig.mode==='download'?leadConfig.downloadAction:leadConfig.submitAction)}${icon('arrow')}</button><p id="lead-status" role="status" class="dialog-note">${leadConfig.mode==='download'?'O pedido é guardado num ficheiro. Não é enviado.':''}</p></form></dialog>
`;
}

// Onboarding pós-venda. O contrato é um import estático, por isso os blocos são
// pré-renderizados todos de uma vez; mountOnboarding trata da navegação entre
// eles. O passo `fim` é o destino do Seguinte depois do último bloco: o CTA
// principal envia as respostas para /api/onboarding e a descarga do JSON fica
// como cópia de segurança — type="button", nunca submit: nada sai sem um
// clique explícito. `empresa` é o honeypot, escondido e sempre vazio.
export function renderOnboardingDialog() {
  const steps = contractBlocks(onboardingContract).map(bloco =>
    `<section class="lead-step" data-step="${e(bloco.id)}" hidden aria-labelledby="onboarding-title-${e(bloco.id)}"><h3 class="step-title" id="onboarding-title-${e(bloco.id)}" tabindex="-1">${e(bloco.titulo)}</h3>${bloco.nota ? `<p class="step-note">${e(bloco.nota)}</p>` : ''}${renderBlock(bloco)}</section>`).join('');
  return `
<dialog id="onboarding-dialog" aria-labelledby="onboarding-title"><div class="dialog-top"><span class="eyebrow">${e(onboardingConfig.eyebrow)}</span><button class="icon-button" type="button" data-close-dialog aria-label="Fechar onboarding">${icon('close')}</button></div><h2 id="onboarding-title">${e(onboardingConfig.title)}</h2><p id="onboarding-intro">${e(onboardingConfig.intro)}</p><form id="onboarding-form"><input name="empresa" type="text" tabindex="-1" autocomplete="off" hidden aria-hidden="true">${steps}<section class="lead-step" data-step="fim" hidden aria-labelledby="onboarding-title-fim"><h3 class="step-title" id="onboarding-title-fim" tabindex="-1">${e(onboardingConfig.fim.titulo)}</h3><p class="step-note">${e(onboardingConfig.fim.nota)}</p><button class="button" type="button" data-onboarding-submit>${e(onboardingConfig.fim.enviar)}${icon('arrow')}</button><p class="dialog-note" id="onboarding-submit-status" role="status"></p><button class="quiet-button" type="button" data-onboarding-download>${e(onboardingConfig.fim.download)}${icon('down')}</button></section><div class="lead-nav"><button class="quiet-button" type="button" data-nav="back" hidden>${e(onboardingConfig.voltar)}</button><p class="step-progress" id="onboarding-progress" aria-live="polite"></p><button class="button" type="button" data-nav="next">${e(onboardingConfig.seguinte)}${icon('arrow')}</button></div></form></dialog>
`;
}
