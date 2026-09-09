import { escapeHTML as e } from './shared.js';

// Radios show every option at a glance, which is what the two eliminating
// questions need. Past this many they cost more vertical space than they are
// worth in a dialog, and a select reads better.
const RADIO_LIMIT = 4;

export function fieldId(chave){return 'lead-'+chave.replace(/[^a-z0-9]+/gi,'-')}

function control(field,id){
 const name=e(field.chave),described=field.ajuda?` aria-describedby="${id}-hint"`:'';
 if(field.tipo==='escolha'&&field.escolhas.length){
  if(field.escolhas.length<=RADIO_LIMIT)return `<div class="field-choices" role="radiogroup" aria-labelledby="${id}-label"${described}>`+
   field.escolhas.map((choice,index)=>`<label class="choice"><input type="radio" name="${name}" id="${id}-${index}" value="${e(choice)}"><span>${e(choice)}</span></label>`).join('')+'</div>';
  return `<select name="${name}" id="${id}"${described}><option value="">Escolha uma opção</option>`+
   field.escolhas.map(choice=>`<option value="${e(choice)}">${e(choice)}</option>`).join('')+'</select>';
 }
 if(field.tipo==='texto_longo')return `<textarea name="${name}" id="${id}" rows="3" maxlength="2000"${described}></textarea>`;
 if(field.tipo==='inteiro')return `<input name="${name}" id="${id}" type="number" min="0" max="100000" inputmode="numeric"${described}>`;
 if(field.tipo==='url')return `<input name="${name}" id="${id}" type="url" maxlength="200"${described}>`;
 if(field.tipo==='email')return `<input name="${name}" id="${id}" type="email" maxlength="254"${described}>`;
 return `<input name="${name}" id="${id}" maxlength="200"${described}>`;
}

// The contract marks most of these `obrigatorio`, but that describes the full
// admission form and not this page: here every question past step 1 is optional,
// because leaving mid-form must never cost the contact already typed.
export function renderField(field){
 const id=fieldId(field.chave);
 const hint=field.ajuda?`<p class="field-hint" id="${id}-hint">${e(field.ajuda)}</p>`:'';
 const isGroup=field.tipo==='escolha'&&field.escolhas.length&&field.escolhas.length<=RADIO_LIMIT;
 const label=isGroup
  ? `<span class="field-label" id="${id}-label">${e(field.pergunta)}</span>`
  : `<label class="field-label" for="${id}">${e(field.pergunta)}</label>`;
 return `<div class="field" data-campo="${e(field.chave)}">${label}${hint}${control(field,id)}</div>`;
}

export function renderStep(fields){return fields.map(renderField).join('')}
