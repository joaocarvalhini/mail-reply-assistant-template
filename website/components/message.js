import { product } from '../content/product.js';
import { escapeHTML as e, icon } from './shared.js';

// One illustrative message surface, shared by the physical hero and workflow.
export function messageSurface() {
  return `<div class="message-top"><span id="message-label">EMAIL RECEBIDO</span>${icon('mail')}</div>
    <div class="message-sender"><span>Cliente · exemplo</span><time>09:41</time></div>
    <div class="message-subject"><h3>${e(product.demo.subject)}</h3><span>Conversa / #1042</span></div>
    <div class="message-body"><p class="incoming-body">${e(product.demo.incoming)}</p><div class="draft-body" aria-hidden="true"><span>Olá!</span><p id="scene-draft-copy">A encomenda #1042 já foi expedida.</p><span>A equipa da loja</span></div></div>
    <div class="message-context" aria-hidden="true"><span>Histórico</span><span>Políticas</span><span>Encomenda</span></div>
    <div class="message-footer"><span>MAIL REPLY ASSISTANT</span>${icon('reply')}</div>
    <div class="message-scan" aria-hidden="true"></div>`;
}
