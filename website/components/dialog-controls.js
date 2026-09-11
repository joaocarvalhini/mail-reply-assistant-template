// Comportamento partilhado de todos os dialogs do site: botão de fechar
// ([data-close-dialog]) e focus trap do Tab. Vivia dentro de mountLeadForm com
// seletores globais; extraído para aqui para cada fluxo (lead, onboarding)
// montar os seus dialogs sem depender do mount do outro. É idempotente: chamar
// duas vezes sobre o mesmo dialog não duplica handlers.
export function mountDialogControls(root = document) {
  root.querySelectorAll('[data-close-dialog]').forEach(button => {
    if (button.dataset.closeBound) return;
    button.dataset.closeBound = 'true';
    button.addEventListener('click', () => button.closest('dialog').close());
  });
  root.querySelectorAll('dialog').forEach(modal => {
    if (modal.dataset.trapBound) return;
    modal.dataset.trapBound = 'true';
    modal.addEventListener('keydown', event => {
      if (event.key !== 'Tab') return;
      const controls = [...modal.querySelectorAll('button,input,textarea,select,summary,a[href],[tabindex="0"]')].filter(el => !el.disabled && el.getClientRects().length);
      const first = controls[0], last = controls.at(-1);
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    });
  });
}
