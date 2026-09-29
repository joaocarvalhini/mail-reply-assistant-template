// A leitura do onboarding e o pré-preenchimento do passo 1 do wizard
// (BETA-ARCHITECTURE.md §7.1, §3.8).
//
// As duas D1 continuam separadas e a INTAKE não é migrada: o convite carrega o
// `onboarding_id` e o control plane lê a resposta original na INTAKE, por
// binding de leitura. Nada é copiado para a APP D1 antes de o lojista submeter
// o passo 1 — o que ele submete é que vira desired config.
//
// O mapa onb.* → ficha NÃO vive aqui. Vive em `admissao/onboarding.py` e chega
// por projeção (`app/content/onboarding-mapa.json`, com teste de paridade), na
// mesma regra de `campos.json`: não se redefine o domínio em JS.
//
// Só as entradas `direto` pré-preenchem. As `transformado` dependem de funções
// Python que não se projetam e as `sem_destino` não têm para onde ir — das
// duas sai a lista do que o lojista tem de responder aqui, com a razão. É a
// regra do módulo de origem: nada é mapeado por palpite.

import mapa from '../content/onboarding-mapa.json' with { type: 'json' };
import { ErroHttp } from './http.js';

export const VERSAO_MAPA = mapa.versao;

// Estado com que uma resposta do onboarding entra: `indicado`, nunca
// `confirmado`. É o mesmo que `admissao/onboarding.aplicar()` faz — confirmar
// é ato de uma pessoa, e o passo 1 só fecha quando os críticos deixam de estar
// apenas indicados.
export const ESTADO_PRE_PREENCHIDO = 'indicado';

// O onboarding, tal como o website o guardou: { contrato, respostas }.
export async function lerOnboarding(intakeDb, onboardingId) {
  if (!onboardingId) return null;
  if (!intakeDb) throw new ErroHttp(503, 'O onboarding desta loja não está acessível.');
  const linha = await intakeDb.prepare(
    'SELECT payload FROM onboardings WHERE id = ?',
  ).bind(onboardingId).first();
  if (!linha) return null;
  try {
    const payload = JSON.parse(linha.payload);
    return payload && typeof payload === 'object' ? payload : null;
  } catch {
    return null;
  }
}

// O nome comercial da loja, que dá o nome e o slug da store (§7.2). Sem ele
// não há loja: o convite foi emitido sem onboarding utilizável, e quem
// corrige isso é quem convida.
export function nomeDaLoja(onboarding) {
  const nome = onboarding?.respostas?.['onb.nome_loja'];
  if (typeof nome !== 'string' || !nome.trim()) {
    throw new ErroHttp(409, 'Este convite não traz o nome da loja.');
  }
  return nome.trim();
}

// As respostas do onboarding, já na linguagem da ficha.
//
// Devolve:
//   campos            { <chave da ficha>: { valor, estado, fonte } }
//   por_responder     [{ chave: <onb.*>, motivo }] — o que existe no
//                     onboarding e não se mapeia sozinho, com a razão
export function preencherDeOnboarding(onboarding) {
  const respostas = onboarding?.respostas ?? {};
  const campos = {};
  const porResponder = [];

  for (const [chave, entrada] of Object.entries(mapa.entradas)) {
    // A resposta que entra na ficha pela transformação de outra nunca se
    // aplica sozinha — seria o mesmo valor escrito duas vezes.
    if (entrada.consumido_por) continue;
    const valor = respostas[chave];
    if (valor === undefined || valor === null || valor === '') continue;
    if (entrada.categoria === 'direto') {
      for (const destino of entrada.destinos) {
        campos[destino] = { valor, estado: ESTADO_PRE_PREENCHIDO, fonte: 'onboarding' };
      }
    } else {
      porResponder.push({
        chave,
        motivo: entrada.nota
          || 'a resposta precisa de tratamento que o dashboard não faz por palpite',
      });
    }
  }

  // Configuração da operação, não resposta do cliente — a proveniência diz
  // isso mesmo. Nunca sobrepõe o que veio do onboarding.
  for (const [destino, valor] of Object.entries(mapa.da_equipa)) {
    if (campos[destino]) continue;
    campos[destino] = {
      valor, estado: ESTADO_PRE_PREENCHIDO, fonte: 'configuracao da equipa',
    };
  }

  return { campos, por_responder: porResponder };
}
