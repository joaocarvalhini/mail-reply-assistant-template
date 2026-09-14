import { onboardingConfig, onboardingContract } from '../content/onboarding.js';
import { contractBlocks, matchesCondition, ONBOARDING_FILE, onboardingFileText, submitOnboarding, validateOnboardingEntries } from '../services/onboarding.js';
import { mountDialogControls } from './dialog-controls.js';

// Onboarding pós-venda. Abre por deep-link (#onboarding) — o cliente recebe o
// URL direto depois da venda — ou por um elemento com [data-onboarding-open].
// O Seguinte valida o bloco atual e avança; depois do último bloco fica o
// passo `fim`, cujo CTA principal envia as respostas para /api/onboarding e a
// descarga do JSON fica como cópia de segurança. Uma falha de rede nunca
// apaga respostas; fechar o dialog continua a apagar tudo.
export function mountOnboarding({ fetchImpl, formEntries } = {}) {
  const dialog = document.querySelector('#onboarding-dialog');
  if (!dialog) return;
  const form = dialog.querySelector('#onboarding-form');
  const sections = [...form.querySelectorAll('.lead-step')];
  const back = form.querySelector('[data-nav="back"]');
  const next = form.querySelector('[data-nav="next"]');
  const progress = form.querySelector('#onboarding-progress');
  const total = contractBlocks(onboardingContract).length;
  // As respostas leem-se do formulário; em testes, formEntries substitui o
  // FormData, que precisa de um DOM verdadeiro.
  const entries = () => (formEntries ? formEntries() : new FormData(form));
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

  // Campos condicionais (condicao no contrato): o gate lê-se do DOM — um
  // valor para escolha única, os marcados para multi-seleção. Um campo
  // inativo fica hidden, disabled (logo fora do FormData/JSON) e sem
  // required, e o valor abandonado é limpo; reativado, recupera o required
  // se o contrato o marcar obrigatório. Corre no arranque e a cada mudança.
  const gateValues = chave =>
    [...form.querySelectorAll(`[name="${chave}"]`)]
      .filter(el => (el.type === 'checkbox' || el.type === 'radio' ? el.checked : true))
      .map(el => el.value);
  function syncConditionals() {
    for (const bloco of contractBlocks(onboardingContract)) {
      for (const field of bloco.campos) {
        if (!field.condicao) continue;
        const active = matchesCondition(field.condicao, gateValues(field.condicao.campo));
        const node = form.querySelector(`.field[data-campo="${field.chave}"]`);
        if (!node) continue;
        node.hidden = !active;
        node.querySelectorAll('input,select,textarea').forEach(input => {
          input.disabled = !active;
          input.required = active && !!field.obrigatorio;
          if (!active) input.value = '';
        });
      }
    }
  }
  form.addEventListener('change', syncConditionals);
  syncConditionals();

  // Erros por campo. A validação local corre antes do POST com as mesmas
  // regras do servidor (validateOnboardingEntries) e um 400 estruturado da
  // API ancora no campo certo; nos dois casos o formulário navega para o
  // bloco do primeiro erro e foca o campo. Editar o campo limpa o erro. As
  // respostas nunca são apagadas — o reset continua a ser só o fecho do
  // dialog.
  const blockIndexOf = chave =>
    contractBlocks(onboardingContract).findIndex(bloco => bloco.campos.some(campo => campo.chave === chave));
  const fieldNode = chave => form.querySelector(`.field[data-campo="${chave}"]`);
  // O elemento que anuncia o erro: nos grupos (radio/checkbox) é o contentor
  // — é aí que o hint já vive (components/onboarding.js) —; nos restantes
  // campos é o próprio controlo, que também carrega o hint quando existe.
  const alvoDescricao = node =>
    node.querySelector('.field-choices') ?? node.querySelector('input,select,textarea');
  function clearFieldError(node) {
    node.removeAttribute('data-invalid');
    node.querySelector('input,select,textarea')?.removeAttribute('aria-invalid');
    const erro = node.querySelector('.field-error');
    if (!erro) return;
    erro.textContent = '';
    erro.hidden = true;
    // Sai só a referência ao erro; um hint já referenciado mantém-se.
    const alvo = alvoDescricao(node);
    if (alvo && erro.id) {
      const refs = (alvo.getAttribute('aria-describedby') ?? '').split(/\s+/).filter(id => id && id !== erro.id);
      if (refs.length) alvo.setAttribute('aria-describedby', refs.join(' '));
      else alvo.removeAttribute('aria-describedby');
    }
  }
  function clearFieldErrors() {
    form.querySelectorAll('.field[data-invalid]').forEach(clearFieldError);
  }
  function showFieldError(chave, mensagem) {
    const node = fieldNode(chave);
    if (!node) return;
    node.setAttribute('data-invalid', '');
    node.querySelector('input,select,textarea')?.setAttribute('aria-invalid', 'true');
    const erro = node.querySelector('.field-error');
    if (!erro) return;
    erro.textContent = mensagem;
    erro.hidden = false;
    // Associa o erro ao controlo/grupo sem pisar referências existentes.
    const alvo = alvoDescricao(node);
    if (alvo && erro.id) {
      const refs = (alvo.getAttribute('aria-describedby') ?? '').split(/\s+/).filter(Boolean);
      if (!refs.includes(erro.id)) alvo.setAttribute('aria-describedby', [...refs, erro.id].join(' '));
    }
  }
  function showFieldErrors(erros) {
    clearFieldErrors();
    for (const { chave, mensagem } of erros) showFieldError(chave, mensagem);
    const indice = blockIndexOf(erros[0].chave);
    if (indice >= 0 && indice !== current) show(indice, { focus: false });
    fieldNode(erros[0].chave)?.querySelector('input,select,textarea')?.focus();
  }
  const clearOnEdit = event => {
    const node = event.target.closest?.('.field[data-invalid]');
    if (node) clearFieldError(node);
  };
  form.addEventListener('input', clearOnEdit);
  form.addEventListener('change', clearOnEdit);

  // Envio: o destino principal das respostas. O botão fica inativo durante o
  // pedido (um clique nunca duplica o envio) e a confirmação só aparece depois
  // de o servidor confirmar a receção. O download mantém-se como cópia de
  // segurança, antes e depois do envio.
  const enviar = form.querySelector('[data-onboarding-submit]');
  const envioStatus = form.querySelector('#onboarding-submit-status');
  let recebido = false;
  enviar.addEventListener('click', async () => {
    if (enviar.disabled || recebido) return;
    // Erro local previsível: nem há POST — o campo fica marcado e focado.
    const invalidos = validateOnboardingEntries(entries(), onboardingContract);
    if (invalidos.length) {
      showFieldErrors(invalidos);
      envioStatus.textContent = onboardingConfig.fim.erroValidacao;
      return;
    }
    enviar.disabled = true;
    envioStatus.textContent = onboardingConfig.fim.enviando;
    try {
      await submitOnboarding(entries(), onboardingContract, { fetchImpl });
      recebido = true;
      enviar.hidden = true;
      envioStatus.textContent = onboardingConfig.fim.enviado;
    } catch (error) {
      // A API recusou um campo conhecido: mostra-o junto ao campo. Qualquer
      // outro erro (rede, 5xx, 400 sem campo reconhecido) fica na mensagem
      // genérica — sem internals técnicos na UI.
      if (error?.name === 'ErroCampoOnboarding' && blockIndexOf(error.campo) >= 0) {
        showFieldErrors([{ chave: error.campo, mensagem: error.message }]);
        envioStatus.textContent = onboardingConfig.fim.erroValidacao;
      } else {
        envioStatus.textContent = onboardingConfig.fim.erro;
      }
      enviar.disabled = false;
    }
  });

  // O download é a cópia de segurança e só acontece por clique explícito: o
  // ficheiro é gerado no browser a partir do estado atual do formulário.
  form.querySelector('[data-onboarding-download]').addEventListener('click', () =>
    downloadOnboarding(entries()));
  dialog.addEventListener('close', () => {
    form.reset();
    recebido = false;
    enviar.hidden = false;
    enviar.disabled = false;
    envioStatus.textContent = '';
    clearFieldErrors();
    show(0, { focus: false });
  });

  mountDialogControls(dialog.parentNode ?? document);
  document.querySelectorAll('[data-onboarding-open]').forEach(button =>
    button.addEventListener('click', () => dialog.showModal()));
  const openFromHash = () => { if (location.hash === '#onboarding' && !dialog.open) dialog.showModal(); };
  window.addEventListener('hashchange', openFromHash);
  openFromHash();

  show(0, { focus: false });
}

// O mesmo padrão do download do pedido de leads (components/lead-form.js):
// Blob + anchor temporário, sem rede e sem armazenamento. Exportado para os
// testes conseguirem provar que o ficheiro só nasce desta invocação.
export function downloadOnboarding(entries) {
  const url = URL.createObjectURL(new Blob([onboardingFileText(entries, onboardingContract)], { type: 'application/json;charset=utf-8' }));
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = ONBOARDING_FILE;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
