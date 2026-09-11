import { onboardingConfig, onboardingContract } from '../content/onboarding.js';
import { contractBlocks } from '../services/onboarding.js';
import { mountDialogControls } from './dialog-controls.js';

// Onboarding pós-venda. Abre por deep-link (#onboarding) — o cliente recebe o
// URL direto depois da venda — ou por um elemento com [data-onboarding-open].
// Nesta fase não há envio nem persistência: o Seguinte valida o bloco atual e
// avança; depois do último bloco fica o passo `fim`.
export function mountOnboarding() {
  const dialog = document.querySelector('#onboarding-dialog');
  if (!dialog) return;
  const form = dialog.querySelector('#onboarding-form');
  const sections = [...form.querySelectorAll('.lead-step')];
  const back = form.querySelector('[data-nav="back"]');
  const next = form.querySelector('[data-nav="next"]');
  const progress = form.querySelector('#onboarding-progress');
  const total = contractBlocks(onboardingContract).length;
  let current = 0;

  function show(index, { focus = true } = {}) {
    current = Math.max(0, Math.min(index, sections.length - 1));
    sections.forEach((section, i) => { section.hidden = i !== current; });
    const inBlocks = current < total;
    back.hidden = current === 0;
    next.hidden = !inBlocks;
    progress.hidden = !inBlocks;
    if (inBlocks) progress.textContent = onboardingConfig.progresso(current + 1, total);
    if (focus) sections[current]?.querySelector('.step-title')?.focus();
    const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
    dialog.scrollTo({ top: 0, behavior: reduced ? 'auto' : 'smooth' });
  }

  next.addEventListener('click', () => {
    // Grupos multi-escolha obrigatórios: "pelo menos uma opção". O required
    // nativo não serve aqui — num checkbox exige aquela opção específica.
    for (const group of sections[current].querySelectorAll('[data-required-group]')) {
      const boxes = [...group.querySelectorAll('input[type="checkbox"]')];
      boxes[0].setCustomValidity(boxes.some(box => box.checked) ? '' : 'Selecione pelo menos uma opção.');
      if (!boxes[0].reportValidity()) return;
    }
    // Só os campos obrigatórios do bloco visível contam, e só ao sair dele.
    const required = [...sections[current].querySelectorAll('input,select,textarea')].filter(input => input.required);
    if (required.some(input => !input.reportValidity())) return;
    show(current + 1);
  });
  form.addEventListener('change', event => {
    const group = event.target.closest?.('[data-required-group]');
    if (!group) return;
    const boxes = [...group.querySelectorAll('input[type="checkbox"]')];
    boxes[0].setCustomValidity(boxes.some(box => box.checked) ? '' : 'Selecione pelo menos uma opção.');
  });
  back.addEventListener('click', () => show(current - 1));
  // Não há submit: o Enter num campo não pode sair do bloco sem validar.
  form.addEventListener('submit', event => event.preventDefault());
  dialog.addEventListener('close', () => { form.reset(); show(0, { focus: false }); });

  mountDialogControls(dialog.parentNode ?? document);
  document.querySelectorAll('[data-onboarding-open]').forEach(button =>
    button.addEventListener('click', () => dialog.showModal()));
  const openFromHash = () => { if (location.hash === '#onboarding' && !dialog.open) dialog.showModal(); };
  window.addEventListener('hashchange', openFromHash);
  openFromHash();

  show(0, { focus: false });
}
