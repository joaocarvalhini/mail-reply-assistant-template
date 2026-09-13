// Lógica do contrato de onboarding, sem DOM. O contrato vive em
// content/onboarding.js; este módulo só valida a versão e dá acesso aos blocos,
// para que o dialog e os testes partilhem a mesma leitura.
import { analisarRespostas, camposDoContrato } from './validar-respostas.js';

export const CONTRACT_VERSION = 2;

// Uma versão desconhecida não rende bloco nenhum: mostrar uma forma que este
// código não foi escrito para ler é pior do que não mostrar nada.
export function contractBlocks(contract) {
  if (!contract || contract.contrato !== CONTRACT_VERSION || !Array.isArray(contract.blocos)) return [];
  return contract.blocos.filter(bloco =>
    bloco && typeof bloco.id === 'string' && typeof bloco.titulo === 'string' &&
    Array.isArray(bloco.campos) && bloco.campos.length);
}

export function blockFields(contract, id) {
  return contractBlocks(contract).find(bloco => bloco.id === id)?.campos ?? [];
}

// Dois destinos para as respostas: o envio para /api/onboarding (abaixo) e a
// cópia de segurança — um ficheiro JSON gerado no browser, só por ação
// explícita do utilizador. Ambos produzem o mesmo payload canónico, e o
// serializer é genérico — lê qualquer campo do espaço onb.* a partir dos
// pares do formulário (FormData.entries() ou equivalente), por isso blocos
// futuros (B, C, ...) entram no payload sem mexer aqui.
export const ONBOARDING_FILE = 'mail-reply-assistant-onboarding.json';

export function serializeOnboarding(entries, contract) {
  // Campos declarados como multi-escolha são sempre arrays, mesmo com uma só
  // opção marcada; uma chave repetida fora do contrato também acumula, para um
  // campo múltiplo futuro não se perder antes de o contrato o declarar.
  const multiplos = new Set(
    contractBlocks(contract)
      .flatMap(bloco => bloco.campos)
      .filter(campo => campo.tipo === 'multipla')
      .map(campo => campo.chave));
  const respostas = {};
  for (const [chave, valor] of entries) {
    if (typeof chave !== 'string' || !chave.startsWith('onb.')) continue;
    if (multiplos.has(chave)) {
      (respostas[chave] ??= []).push(valor);
    } else if (chave in respostas) {
      const atual = respostas[chave];
      respostas[chave] = Array.isArray(atual) ? [...atual, valor] : [atual, valor];
    } else {
      respostas[chave] = valor;
    }
  }
  return { contrato: contract.contrato, respostas };
}

export function onboardingFileText(entries, contract) {
  return JSON.stringify(serializeOnboarding(entries, contract), null, 2) + '\n';
}

// Envio real das respostas para POST /api/onboarding (mesma origem), o espelho
// do submitLead: mesma disciplina de destino, sucesso só com 2xx e confirmação
// explícita do servidor. O payload é o canónico {contrato, respostas} — o
// mesmo do download — mais o honeypot, que tem de ir vazio: no HTML chama-se
// `notas` (um nome neutro, fora do vocabulário do autofill — `empresa` era
// preenchido como organização), mas o contrato com o servidor continua a usar
// a chave `empresa`. Nada no erro apaga o que está no formulário: quem chama
// mostra a mensagem e deixa as respostas intactas para nova tentativa.
//
// Sucesso exige o recibo completo — accepted:true E o `id` da linha criada.
// O servidor responde 202 com accepted:true e SEM id quando o honeypot vem
// preenchido (descarte silencioso de spam): sem esta verificação, a UI
// anunciava sucesso de um envio que não persistiu nada.
export const ONBOARDING_ENDPOINT = '/api/onboarding';

// Erro de campo devolvido pela API: um 400 de validação cujo corpo traz a
// chave onb.* em `campo` (functions/_lib/http.js). Só é construído quando a
// chave existe no contrato — qualquer outra resposta continua a dar o erro
// genérico.
export class ErroCampoOnboarding extends Error {
  constructor(mensagem, campo) {
    super(mensagem);
    this.name = 'ErroCampoOnboarding';
    this.campo = campo;
  }
}

// Validação local, antes do POST: as mesmas regras do servidor
// (services/validar-respostas.js, importado também pela Function), mais os
// obrigatórios — o servidor não os recusa (regista omissões, como o
// importador Python), mas o formulário sim, porque é aqui que o utilizador
// ainda os pode corrigir. Devolve a lista de erros por campo
// ({chave, regra, mensagem}); vazia = pode enviar.
export function validateOnboardingEntries(entries, contract) {
  const { respostas } = serializeOnboarding(entries, contract);
  return analisarRespostas(respostas, contract, { exigirObrigatorios: true }).erros;
}

export async function submitOnboarding(entries, contract, { fetchImpl = globalThis.fetch, origin = globalThis.location?.origin, endpoint = ONBOARDING_ENDPOINT } = {}) {
  const payload = serializeOnboarding(entries, contract);
  let empresa = '';
  for (const [chave, valor] of entries) if (chave === 'notas') empresa = String(valor ?? '');
  const url = new URL(endpoint, origin);
  if (url.origin !== origin) throw new Error('O destino de envio precisa de pertencer a este website.');
  const response = await fetchImpl(url.href, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...payload, empresa }),
    credentials: 'same-origin',
    signal: AbortSignal.timeout(15000),
  });
  if (!response.ok) {
    // Um 400 de validação pode trazer o campo em falta; só se a chave for do
    // contrato é que ancora no formulário — tudo o resto é o erro genérico.
    if (response.status === 400 && typeof response.json === 'function') {
      let corpo = null;
      try { corpo = await response.json(); } catch { corpo = null; }
      const campo = corpo && typeof corpo.campo === 'string' ? corpo.campo : '';
      if (campo && camposDoContrato(contract).some(c => c.chave === campo)) {
        const mensagem = typeof corpo.erro === 'string' && corpo.erro.trim() ? corpo.erro : 'Verifique esta resposta.';
        throw new ErroCampoOnboarding(mensagem, campo);
      }
    }
    throw new Error('O envio não foi aceite. As respostas continuam nesta página.');
  }
  const receipt = await response.json();
  if (receipt.accepted !== true || typeof receipt.id !== 'string' || !receipt.id)
    throw new Error('Não foi possível confirmar a receção das respostas.');
  return { kind: 'accepted', id: receipt.id };
}

// Condições de visibilidade, alinhadas com o padrão da qualificação
// (services/qualificacao.js): um gate por responder deixa o campo inativo, e
// a comparação ignora maiúsculas. `values` é sempre um array — um valor para
// escolhas únicas, vários para multi-seleção — por isso "idiomas inclui
// Outro" e "plataforma é Outra" usam exatamente a mesma regra.
export function matchesCondition(condicao, values) {
  if (!condicao) return true;
  if (!Array.isArray(values) || !values.length) return false;
  const expected = Array.isArray(condicao.igual) ? condicao.igual : [condicao.igual];
  return values.some(value =>
    expected.some(alvo => String(value).trim().toLowerCase() === String(alvo).trim().toLowerCase()));
}
