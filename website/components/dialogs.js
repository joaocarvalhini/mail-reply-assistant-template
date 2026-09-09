import { leadConfig } from '../content/lead.js';
import { escapeHTML as e, icon } from './shared.js';

export function renderReviewDialog() {
  return `
<dialog id="review-dialog" aria-labelledby="review-dialog-title"><div class="dialog-top"><span class="eyebrow">DEMONSTRAÇÃO · DADOS FICTÍCIOS</span><button class="icon-button" type="button" data-close-dialog aria-label="Fechar revisão">${icon('close')}</button></div><h2 id="review-dialog-title">A última palavra é sua.</h2><p id="review-intro">Confirme e edite o exemplo antes de concluir a revisão.</p><label for="review-text">Rascunho de exemplo</label><textarea id="review-text" rows="8" spellcheck="false"></textarea><label class="checkbox-label"><input type="checkbox" id="review-confirmed"><span>Confirmei os dados deste exemplo.</span></label><button class="button" id="confirm-review" type="button" disabled>Concluir revisão ${icon('check')}</button><p class="dialog-note">Esta demonstração não envia emails.</p></dialog>
`;
}

export function renderLeadDialog() {
  return `
<dialog id="lead-dialog" aria-labelledby="lead-title"><div class="dialog-top"><span class="eyebrow">AVALIAÇÃO DA SUA OPERAÇÃO</span><button class="icon-button" type="button" data-close-dialog aria-label="Fechar pedido">${icon('close')}</button></div><h2 id="lead-title">${e(leadConfig.title)}</h2><p id="lead-notice">${e(leadConfig.mode==='download'?leadConfig.downloadNotice:'Partilhe o contexto necessário para avaliar a implementação.')}</p><form id="lead-form"><div id="lead-step-contacto" class="lead-step" data-step="contacto"><div class="form-pair"><label for="lead-name">Nome<input name="name" id="lead-name" autocomplete="name" required maxlength="100"></label><label for="lead-email">Email<input name="email" id="lead-email" type="email" autocomplete="email" required maxlength="254"></label></div><label for="lead-website">Website da loja<input name="website" id="lead-website" type="url" autocomplete="url" required maxlength="200" placeholder="https://"></label><label for="lead-message" id="lead-message-label">Quer acrescentar alguma informação? (opcional)<textarea name="message" id="lead-message" rows="3" maxlength="2000"></textarea></label></div><button class="button" type="submit" id="lead-submit">${e(leadConfig.mode==='download'?leadConfig.downloadAction:leadConfig.submitAction)}${icon('arrow')}</button><p id="lead-status" role="status" class="dialog-note">${leadConfig.mode==='download'?'O pedido é guardado num ficheiro. Não é enviado.':''}</p></form></dialog>
`;
}
