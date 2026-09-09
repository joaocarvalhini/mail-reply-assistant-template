// The qualification questions come from website/content/qualificacao.json, which
// is generated from admissao/campos.py. Nothing in this file defines a field:
// labels, types, choices and conditions all travel in the contract, so the
// Python table stays the single source of truth across the language boundary.
export const CONTRACT_VERSION = 1;

// Which questions each step shows, in display order. These are keys, not
// definitions -- a selection of what belongs on a public page, while the rest of
// the admission form is asked later by email. A test fails if any key listed
// here is missing from the contract.
//
// The Gmail branch sits right after the gate that opens it, so it appears in
// place instead of at the end of the step.
export const STEP_KEYS = {
 operacao: ['qual.fornecedor_email','qual.gmail_tipo','qual.gmail_admin',
            'qual.gmail_caixa_tipo','qual.outro_fornecedor','qual.ferramenta_equipa'],
 contexto: ['qual.plataforma','qual.volume_emails_dia','qual.integracoes'],
};

export async function loadContract(url='content/qualificacao.json',{fetchImpl=globalThis.fetch}={}){
 try{
  const response=await fetchImpl(url,{credentials:'same-origin'});
  if(!response?.ok)return null;
  const data=await response.json();
  // An unknown version is treated as absent. Reading a shape this code was not
  // written for is worse than falling back to the short form: the version number
  // exists so the two sides can be released at different times.
  if(!data||data.contrato!==CONTRACT_VERSION||!Array.isArray(data.campos)||!data.campos.length)return null;
  return data;
 }catch{return null}
}

function answered(value){return value!==undefined&&value!==null&&String(value).trim()!==''}

// Mirrors Condicao.ativa in admissao/campos.py: an unanswered gate leaves the
// question inactive, `igual` may arrive as one value or as a list, and the
// comparison ignores case.
function matches(condicao,answers){
 if(!condicao)return true;
 const current=answers[condicao.campo];
 if(!answered(current))return false;
 const text=String(current).trim().toLowerCase();
 if(condicao.igual!==null&&condicao.igual!==undefined){
  const expected=Array.isArray(condicao.igual)?condicao.igual:[condicao.igual];
  return expected.some(value=>String(value).trim().toLowerCase()===text);
 }
 if(condicao.diferente!==null&&condicao.diferente!==undefined)return text!==String(condicao.diferente).trim().toLowerCase();
 return true;
}

// A question is active only when its own condition matches AND the question it
// depends on is itself active. The Gmail branch is two levels deep -- gmail_admin
// hangs off gmail_tipo, which hangs off fornecedor_email -- so checking a single
// level would keep gmail_admin alive after its own gate had disappeared.
export function isActive(field,fields,answers,seen=new Set()){
 if(!field.condicao)return true;
 if(seen.has(field.chave))return false;
 if(!matches(field.condicao,answers))return false;
 const gate=fields.find(item=>item.chave===field.condicao.campo);
 if(!gate)return false;
 return isActive(gate,fields,answers,new Set([...seen,field.chave]));
}

export function visibleFields(fields,answers){return fields.filter(field=>isActive(field,fields,answers))}

// Answers to questions that are no longer shown are dropped, so an abandoned
// branch never travels with the summary. Repeats until stable: removing one
// answer can close the gate of another.
export function pruneAnswers(fields,answers){
 const kept={...answers};
 for(;;){
  const dead=fields.filter(field=>kept[field.chave]!==undefined&&!isActive(field,fields,kept));
  if(!dead.length)return kept;
  for(const field of dead)delete kept[field.chave];
 }
}

export function stepFields(contract,step){
 const byKey=new Map(contract.campos.map(field=>[field.chave,field]));
 return (STEP_KEYS[step]||[]).map(key=>byKey.get(key)).filter(Boolean);
}

// Every contract question this site shows, across all steps.
export function siteFields(contract){
 return Object.keys(STEP_KEYS).flatMap(step=>stepFields(contract,step));
}

// The answers, labelled with the contract's own wording, ready for the summary.
export function answeredPairs(fields,answers){
 return visibleFields(fields,answers)
  .filter(field=>answered(answers[field.chave]))
  .map(field=>[field.pergunta,String(answers[field.chave]).trim()]);
}
