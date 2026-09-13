import { escapeHTML as e } from './shared.js';

// Regra do site, herdada da qualificação: poucas opções mostram-se todas em
// radios/checkboxes; acima disto um select lê-se melhor num dialog.
const RADIO_LIMIT = 4;

// A chave já começa por `onb.`, por isso o id é só a chave higienizada.
export function fieldId(chave) { return chave.replace(/[^a-z0-9]+/gi, '-'); }

function control(field, id) {
  const name = e(field.chave);
  const desc = field.ajuda ? ` aria-describedby="${id}-hint"` : '';
  // Campos condicionais começam inativos: o required só aparece quando o gate
  // os ativa (components/onboarding-form.js, syncConditionals).
  const req = field.obrigatorio && !field.condicao ? ' required' : '';
  // `data-prefill` marca os campos que admitem preenchimento prévio. A fonte
  // dos dados ainda não existe; quando existir, lê estes atributos.
  const pre = field.prefill ? ` data-prefill="${e(field.prefill)}"` : '';
  if (field.tipo === 'escolha' && field.escolhas.length) {
    if (field.escolhas.length <= RADIO_LIMIT) {
      return `<div class="field-choices" role="radiogroup" aria-labelledby="${id}-label"${desc}>` +
        field.escolhas.map((choice, index) => `<label class="choice"><input type="radio" name="${name}" id="${id}-${index}" value="${e(choice)}"${req}><span>${e(choice)}</span></label>`).join('') + '</div>';
    }
    return `<select name="${name}" id="${id}"${desc}${req}><option value="">Escolha uma opção</option>` +
      field.escolhas.map(choice => `<option value="${e(choice)}">${e(choice)}</option>`).join('') + '</select>';
  }
  if (field.tipo === 'multipla' && field.escolhas.length) {
    // Obrigatório aqui significa "pelo menos uma opção": o required nativo nos
    // checkboxes exigiria marcar todas, por isso o grupo leva uma marca própria
    // e a validação acontece no Seguinte (components/onboarding-form.js).
    const groupReq = field.obrigatorio ? ' data-required-group aria-required="true"' : '';
    return `<div class="field-choices" role="group" aria-labelledby="${id}-label"${desc}${groupReq}>` +
      field.escolhas.map((choice, index) => `<label class="choice"><input type="checkbox" name="${name}" id="${id}-${index}" value="${e(choice)}"><span>${e(choice)}</span></label>`).join('') + '</div>';
  }
  if (field.tipo === 'texto_longo') return `<textarea name="${name}" id="${id}" rows="3" maxlength="2000"${desc}${req}${pre}></textarea>`;
  // inteiros (dias) rejeitam decimais; valores monetários aceitam-nos.
  if (field.tipo === 'numero') return `<input name="${name}" id="${id}" type="number" min="0" step="${field.inteiro ? '1' : 'any'}"${desc}${req}${pre}>`;
  if (field.tipo === 'url') return `<input name="${name}" id="${id}" type="url" maxlength="200" autocomplete="url" placeholder="https://"${desc}${req}${pre}>`;
  if (field.tipo === 'email') return `<input name="${name}" id="${id}" type="email" maxlength="254" autocomplete="email"${desc}${req}${pre}>`;
  return `<input name="${name}" id="${id}" maxlength="200"${desc}${req}${pre}>`;
}

export function renderField(field) {
  const id = fieldId(field.chave);
  const hint = field.ajuda ? `<p class="field-hint" id="${id}-hint">${e(field.ajuda)}</p>` : '';
  const isGroup = (field.tipo === 'escolha' && field.escolhas.length && field.escolhas.length <= RADIO_LIMIT) || (field.tipo === 'multipla' && field.escolhas.length);
  // Os opcionais dizem-no, como no formulário de leads; os obrigatórios não
  // levam marca — é o estado normal do formulário.
  const text = e(field.pergunta) + (field.obrigatorio ? '' : ' (opcional)');
  const label = isGroup
    ? `<span class="field-label" id="${id}-label">${text}</span>`
    : `<label class="field-label" for="${id}">${text}</label>`;
  // O slot de erro é preenchido pelo formulário (components/onboarding-form.js)
  // quando a validação — local ou o 400 da API — marca este campo.
  const erro = `<p class="field-error" id="${id}-error" role="alert" hidden></p>`;
  return `<div class="field" data-campo="${e(field.chave)}"${field.condicao ? ' hidden' : ''}>${label}${hint}${control(field, id)}${erro}</div>`;
}

export function renderBlock(bloco) { return bloco.campos.map(renderField).join(''); }
