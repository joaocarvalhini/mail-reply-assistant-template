// Claridade homepage: the frozen C1 (ef13b6e) plus the chapters around it.
// The C1 markup is used exactly as renderClaridade() produces it; the chapters
// are inserted around its hero and «Quando pára». Nothing in ../ is modified.
// Conceptual fixtures, never customer data. The page shows the product at Launch
// (docs/decisoes/2026-09-24-launch-feature-set-v1.md): its claims may live in source
// and previews, and reach the public site only when PUBLICATION READY (Product Vision §N).
import { renderClaridade, glyph } from '../page.js';
import { escapeHTML as e } from '../../components/shared.js';

// Each chapter's eyebrow carries its provenance mark: the page follows the
// grammar of certainty (● seen · § confirmed · ‖ decided).
const head = (id, mark, eyebrow, title, lede) => `<header class="h-head">
      <p class="h-eyebrow">${mark ? glyph(mark) : ''}${e(eyebrow)}</p>
      <h2 id="${id}-title">${title.split('|').map(part => `<span>${e(part)}</span>`).join(' ')}</h2>
      ${lede ? `<p class="h-lede">${e(lede)}</p>` : ''}
    </header>`;
// What only draws — planes behind planes, the lines a rule travels along — is never
// read and never focused. Each chapter's composition is one stage ([data-stage]):
// it plays its entry once, when it is reached.
const deco = (className, attributes = '') => `<span class="${className}" aria-hidden="true"${attributes}></span>`;
// A cable joins two objects of a stage; CSS anchors its box between them.
const cable = name => `<span class="h-cable h-cable-${name}" aria-hidden="true"><svg viewBox="0 0 100 100" preserveAspectRatio="none" focusable="false"><path d="M0 0C0 62 100 38 100 100"/></svg></span>`;

// 1 · Antes da resposta: the draft is only the top sheet. Behind it, each source in its own
// plane — the Outlook support mailbox (the customer's words: paper) and Shopify in
// read-only (verified data: lens) — and, between them, what joins them: the identity,
// proved across both, and the deadline, calculated from the delivery date and the store's
// rule (the version that «As regras» shows active). Every line ends on the case. The
// current limits (stock, orders older than 60 days) are in the FAQ, at the end.
const mail = [
  ['Conversa', 'o fio da conversa', 'quem disse o quê'],
  ['Compromissos', 'nenhum pendente', 'o que a loja já prometeu nesta conversa'],
  ['Anexos', 'fotografias, formulários', 'quando o email os traz'],
];
const shop = [
  ['Encomenda', '#1042', 'paga · expedida'],
  ['Entrega', '12 set.', 'data real de entrega'],
];
const row = mark => ([key, value, note]) => `<li class="h-row"><span class="h-key">${glyph(mark)}${e(key)}</span><span class="h-val"><strong>${e(value)}</strong> <span class="h-note-inline">${e(note)}</span></span></li>`;
// Identity: four rungs; only exata and alta let the order's data be used.
const ladder = `<span class="h-ladder" role="img" aria-label="Correspondência exata: só exata e alta deixam usar os dados">${[['exata', 1], ['alta', 1], ['média', 0], ['nenhuma', 0]].map(([level, reveals], index) =>
  `<span class="h-rung${index === 0 ? ' is-on' : ''}" data-reveals="${reveals}" aria-hidden="true">${e(level)}</span>`).join('')}</span>`;

function renderAntes() {
  return `<section class="h-chapter h-antes" id="antes" data-chapter aria-labelledby="antes-title">
    ${head('antes', 'data', 'Antes da resposta', 'Antes de responder, reúne e verifica|o contexto que o caso exige.')}
    <div class="h-antes-body" data-stage>
      <div class="h-antes-side">
        <p class="h-lede">O rascunho é só a folha de cima. Por baixo está o trabalho que a sua equipa faria à mão: ler a conversa e o que já foi prometido, provar de quem é a encomenda, ir buscar à Shopify só o que o caso precisa e fazer as contas.</p>
        <p class="h-note">Exemplo ilustrativo · dados fictícios.</p>
      </div>
      <div class="h-top c-paper">
        <p class="h-top-label">Resposta preparada <span>· a folha de cima</span></p>
        <p class="h-top-body">Olá Marta, claro que sim. Pode devolver o casaco da encomenda #1042 até 12 de outubro…</p>
      </div>
      <div class="h-plane h-mail">
        <p class="h-plane-label">${glyph('read')}Outlook · caixa de apoio</p>
        <ul class="h-rows">${mail.map(row('read')).join('')}</ul>
      </div>
      <div class="h-plane h-shop">
        <p class="h-plane-label">${glyph('data')}Shopify · só leitura</p>
        <ul class="h-rows">${shop.map(row('data')).join('')}</ul>
      </div>
      <p class="h-bridge"><span class="h-key">${glyph('data')}Identidade</span><span class="h-val"><strong>exata</strong> <span class="h-note-inline">o email da compra é o de quem escreve</span></span>${ladder}</p>
      <p class="h-cross"><span class="h-key">${glyph('calc')}Prazo</span><strong class="h-cross-v">até 12 out.</strong><span class="h-cross-f"><span class="c-token" data-kind="data">12 set.</span> + <span class="c-token" data-kind="rule">30 dias</span> · calculado em código</span><span class="h-src">${glyph('rule')}regra da loja · versão 4</span></p>
      ${['mail', 'id', 'shop', 'calc'].map(cable).join('')}
    </div>
  </section>`;
}

// 2 · As regras da sua loja, in two movements (LFS V1: L05–L07, L16, L17).
// First, a rule's life, Fonte → Confirmada → Usada, with the discovery inside it: the
// store's page, the rule it proposes (fog: it exists, it is not usable yet), the
// person's confirmation (crystal), the case that used it and the active version. Two
// pages that disagree become a question for the merchant (the KD-4 conflict; never
// «site vs the team's replies»: discovery from past emails is POST-LAUNCH).
// Beside the conflict, the other rule the merchant decides: what always stays with a
// person (B1). Second, a correction becomes a proposed rule — never an active one —
// and goes through the same confirmation.
function renderRegras() {
  return `<section class="h-chapter h-regras" id="regras" data-chapter aria-labelledby="regras-title">
    <div class="h-movement" data-movement>
    ${head('regras', 'rule', 'As regras da sua loja', 'Não é o tom. É a operação.', 'Encontra informação nas páginas relevantes da sua loja e propõe regras, cada uma com a página de onde veio. Nenhuma regra é usada sem a sua confirmação.')}
    <div class="h-disc" data-stage>
    <ol class="h-flow" aria-label="De onde vem uma regra">
      <li class="h-station h-fonte">
        <p class="h-step"><span>1</span> Fonte</p>
        <div class="c-paper h-doc">
          <p class="h-doc-meta">Página da loja · <span class="h-path">/trocas-e-devolucoes</span></p>
          ${deco('h-skel h-skel-title')}
          <p class="h-doc-body">Pode devolver qualquer artigo <mark class="h-cite">até 30 dias após a entrega. Os portes de devolução são por nossa conta.</mark></p>
          ${deco('h-skel h-skel-text')}
        </div>
        ${deco('c-paper h-doc-behind')}
        <div class="h-proposal">
          <p class="h-proposal-key">${glyph('unknown')}Regra proposta</p>
          <p class="h-proposal-v">Devoluções: 30 dias · portes pela loja</p>
          <p class="h-proposal-src">origem: a frase sublinhada</p>
        </div>
        <p class="h-doc-more">outras páginas: envios, pagamentos, perguntas frequentes</p>
      </li>
      <li class="h-station h-confirmada">
        <p class="h-step"><span>2</span> Confirmada</p>
        <div class="h-slab">
          <p class="c-key">${glyph('rule')}Regra da loja</p>
          <p class="h-slab-v">Devoluções: 30 dias · portes pela loja</p>
          <p class="c-seal"><span class="c-seal-mark" data-decisao><strong>Confirmada</strong> · Ana R. · 15 ago.</span><span class="c-seal-origin">origem: página «Trocas e devoluções»</span></p>
        </div>
      </li>
      <li class="h-station h-usada">
        <p class="h-step"><span>3</span> Usada</p>
        <div class="c-paper h-use">
          <p class="h-doc-meta">Caso · Marta S. · #1042</p>
          <p class="h-doc-body">…e <span class="h-used">os portes de devolução ficam por nossa conta${glyph('rule')}</span>.</p>
        </div>
        <p class="h-version"><span class="h-version-chip">${glyph('rule')}Versão 4, ativa.</span> As anteriores ficam registadas.</p>
      </li>
    </ol>
    ${deco('h-wire h-wire-in')}<span class="h-wire-gate" aria-hidden="true">${glyph('decision')}</span>${deco('h-wire h-wire-out')}${deco('h-cast')}
    </div>
    <div class="h-regras-foot">
      <aside class="h-example" aria-label="Quando duas páginas se contradizem">
        <p class="h-example-tag">${glyph('unknown')}Duas páginas, dois prazos</p>
        <p class="h-example-q">«“Trocas e devoluções” diz 30 dias. “Perguntas frequentes” diz 14. Qual vale?»</p>
        <p class="h-example-a"><span class="c-seal-mark" data-decisao><strong>Decidido</strong> · Ana R.</span> 30 dias — e a página de perguntas frequentes vai ser corrigida.</p>
      </aside>
      <p class="h-b1">${glyph('decision')}<span><strong>Também decide o que fica sempre com uma pessoa</strong> — contestações de pagamento, ameaças legais ou outros temas que queira deixar sempre com a equipa.</span></p>
    </div>
    </div>
    <div class="h-movement h-correcao" id="regras-correcao" data-movement data-chapter aria-labelledby="correcao-title">
      <div class="h-sub">
        <h3 id="correcao-title">Uma correção pode <span class="h-nowrap">tornar-se</span> numa nova regra.</h3>
        <p class="h-lede">Quando a equipa corrige uma resposta, o sistema pergunta o motivo e propõe uma regra. Só passa a valer depois de a confirmar.</p>
      </div>
      <ol class="h-loop" data-stage aria-label="De uma correção a uma regra">
        <li class="h-loop-edit">
          ${deco('c-paper h-edit-behind')}
          <div class="c-paper h-edit">
            <p class="h-doc-meta">Resposta preparada · corrigida por Inês P.</p>
            <p class="h-doc-body">Pode devolver as sapatilhas até 3 de novembro <del><span class="sr-only">(retirado: </span>e pedir o reembolso<span class="sr-only">)</span></del> <ins><span class="sr-only">(acrescentado: </span>para troca: em saldo, não há reembolso<span class="sr-only">)</span></ins>.</p>
          </div>
        </li>
        <li class="h-loop-ask">
          <p class="h-ask-q">${glyph('unknown')}Porque alterou?</p>
          <p class="h-ask-a">«Nos saldos, só fazemos trocas.»<span>Inês P.</span></p>
        </li>
        <li class="h-loop-prop">
          <div class="h-proposal">
            <p class="h-proposal-key">${glyph('unknown')}Regra proposta</p>
            <p class="h-proposal-v">Artigos em saldo: troca, sem reembolso</p>
            <p class="h-proposal-src">origem: correção de Inês P.</p>
          </div>
        </li>
        <li class="h-loop-end" data-decisao>
          <p class="c-decision">${glyph('decision')}<strong>Confirma, edita ou rejeita</strong></p>
          <p class="h-loop-note">Se confirmar, entra na versão seguinte.</p>
        </li>
      </ol>
      ${deco('h-wire h-wire-ask')}${deco('h-wire h-wire-prop')}${deco('h-wire h-wire-end')}
    </div>
  </section>`;
}

// 3 · A mesma pergunta, três lojas: the email and the facts stay; only the
// confirmed rule changes — it sits in a slot, and the answer is recomputed from it.
// Store C needs a person: the line appears.
const lojas = [
  { id: 'loja-a', name: 'Loja A', rule: 'Devoluções: 30 dias · portes pela loja', who: 'Ana R. · 15 ago.',
    reply: 'Pode devolver o artigo até 30 dias após a entrega. Os portes de devolução ficam por nossa conta.', state: 'Pronto para revisão' },
  { id: 'loja-b', name: 'Loja B', rule: 'Devoluções: 14 dias · portes pelo cliente', who: 'Rui M. · 2 set.',
    reply: 'Pode devolver o artigo até 14 dias após a entrega. Os portes de devolução ficam a seu cargo.', state: 'Pronto para revisão' },
  { id: 'loja-c', name: 'Loja C', rule: 'Artigos personalizados: a devolução é decidida pela equipa', who: 'Sofia L. · 9 ago.',
    reply: 'Recebemos o seu pedido de devolução. Como se trata de um artigo personalizado, a nossa equipa vai analisar o caso e responder-lhe.', decision: true },
];

function renderLojas() {
  const panels = lojas.map((loja, index) => `<div class="c-stop h-loja" id="stop-${loja.id}" data-stop="${loja.id}"${index ? ' data-inactive' : ''}>
      <p class="c-stop-name">${e(loja.name)}</p>
      <div class="h-slab c-layer" data-material="crystal">
        <p class="c-key">${glyph('rule')}Regra da ${e(loja.name)}</p>
        <p class="h-slab-v">${e(loja.rule)}</p>
        <p class="c-seal"><span class="c-seal-mark" data-decisao><strong>Confirmada</strong> · ${e(loja.who)}</span></p>
      </div>
      ${deco('h-op h-op-eq')}
      <div class="c-paper c-reply h-loja-reply">
        <p class="h-doc-meta">Resposta preparada</p>
        <p class="c-body">${e(loja.reply)}${glyph('rule')}</p>
      </div>
      ${loja.decision
        ? `<div class="h-loja-line" data-decisao><span class="c-bar" aria-hidden="true"><span class="c-pulse"></span></span><p class="c-decision">${glyph('decision')}<strong>A devolução é decidida pela equipa</strong></p><p class="h-loja-note"><span class="c-label">Decisão</span> Chega etiquetado, com a resposta para o cliente não ficar à espera.</p></div>`
        : `<p class="h-loja-ready">${glyph('data')}${e(loja.state)} · a equipa revê e envia</p>`}
    </div>`).join('');
  return `<section class="h-chapter h-lojas" id="lojas" data-chapter="lojas" aria-labelledby="lojas-title">
    ${head('lojas', 'rule', 'A mesma pergunta, três lojas', 'A mesma pergunta.|A preparação é da sua loja.', 'A cliente, a encomenda e a entrega são as mesmas. Muda a regra que cada loja confirmou — e com ela, a resposta.')}
    <div class="h-lojas-grid" data-stage>
      <div class="h-constant">
        <p class="h-column-note">Igual nas três lojas</p>
        <div class="c-paper h-ask"><p class="h-doc-meta">Cliente · Devolução</p><p class="c-body">«Posso devolver este artigo?»</p></div>
        <p class="h-fact">${glyph('data')}Entregue há 8 dias · Shopify · só leitura</p>
      </div>
      ${deco('h-op h-op-plus')}
      <div class="h-variable">
        <div class="c-tabs" aria-label="Escolher uma loja de exemplo">${lojas.map((loja, index) => `<button type="button" class="c-tab" id="tab-${loja.id}" data-tab="${loja.id}" aria-controls="stop-${loja.id}" aria-selected="${index === 0}" tabindex="${index ? -1 : 0}">${e(loja.name)}</button>`).join('')}</div>
        ${deco('h-bay')}
        ${panels}
      </div>
    </div>
    <p class="h-note">Exemplos conceptuais com regras fictícias.</p>
  </section>`;
}

// Respiro: a pause. One statement, the real labels, no object.
const renderRespiro = () => `<section class="h-respiro" aria-label="Na caixa de apoio">
    <p class="h-breath">Newsletters e automáticos ficam de fora, sem custo de IA. <span>O resto chega preparado — ou etiquetado para uma pessoa.</span></p>
    <p class="h-labels-caption">Na caixa, a etiqueta diz o que falta fazer:</p>
    <p class="h-labels">${['Ação na encomenda', 'Já prometido', 'Decisão', 'Identidade'].map(label => `<span>${e(label)}</span>`).join('')}</p>
  </section>`;

// After «Quando pára»: a quiet, textual invitation (not a second solid CTA).
const renderInterlude = () => `<p class="h-interlude"><span>Quer ver onde o sistema pararia na sua loja?</span> <button type="button" class="h-quiet-cta" data-lead-open data-decisao>Avaliar a minha loja <span aria-hidden="true">→</span></button></p>`;

// 5 · Começa em ensaio: an instrument. The system rides a track: the test on the store's
// cases (the replay gate of step «Testar», limited: never a free exploration of all past
// email), then the dry run, dashed, up to a safety margin before the gate; past the gate
// the line is solid, and passing is the team's decision. The limits are engraved along
// the instrument's axis. The mailbox limit speaks of what the product does — it works
// only in the configured support mailbox (application pinning, BETA §3.18) — not of a
// permission boundary that depends on the tenant (LFS V1, G: final copy at the M3
// gate). No send permission: Mail.Send is never requested.
function renderEnsaio() {
  return `<section class="h-chapter h-ensaio" id="ensaio" data-chapter aria-labelledby="ensaio-title">
    ${head('ensaio', 'decision', 'Começa em ensaio', 'Veja primeiro o que faria.', 'Antes de depender dele, e sem escrever nada na sua caixa.')}
    <div class="h-track" data-stage>
      <div class="h-before">
        <div class="h-phase h-test">
          <p class="h-phase-name">Testar</p>
          <p class="h-phase-text">Antes de ativar, mostra-lhe como trataria casos da sua loja.</p>
        </div>
        <div class="h-phase h-trial">
          <p class="h-phase-name">Ensaio</p>
          <p class="h-phase-text">Depois, analisa cada email novo. Ainda não cria rascunhos.</p>
        </div>
      </div>
      <div class="h-gate" data-decisao><span class="g g-decision" aria-hidden="true"></span><p><strong>A sua equipa decide avançar</strong></p></div>
      <div class="h-phase h-live">
        <p class="h-phase-name">Na caixa de apoio</p>
        <p class="h-phase-text">O rascunho aparece na conversa, com uma etiqueta. A equipa revê e envia.</p>
      </div>
      ${deco('h-rail')}${deco('h-rail-trial')}<span class="h-rail-live" aria-hidden="true" data-decisao></span>${deco('h-safety')}${deco('h-shuttle')}
    </div>
    <ul class="h-limits" aria-label="Limites do sistema">
      <li>Não tem permissão para enviar email<span class="h-limit-tokens"><span class="h-token"><code>Mail.Send</code> — não concedido</span></span></li>
      <li>Não altera encomendas<span class="h-limit-tokens"><span class="h-token">Cancelar · Reembolso — ${glyph('decision')}humano</span></span></li>
      <li>Trabalha apenas na caixa de apoio configurada</li>
      <li>Configuração, estado e acessos isolados por loja</li>
    </ul>
  </section>`;
}

// 6 · Começar: the six steps of the product itself (the wizard: BETA §11.1), docked on
// one rail, each leaving behind what it produces, in its material — the store's words
// (paper), connected data (lens), confirmed rules (crystal), the test (dashed), the
// decision (solid). The rail turns into the line where the page ends: the visitor's
// decision. The technical side is a consequence, never named. Entry is by invitation or
// waiting list; once in, the store is configured in the product, and human help is the
// fallback. The FAQ holds today's limits (no pricing: it is not decided — LFS V1, F).
const steps = [
  { name: 'Loja', text: 'Diga como a loja trabalha: prazos, portes, exceções.', mat: 'paper' },
  { name: 'Email', text: 'Ligue a caixa de apoio com a sua conta Microsoft.', mat: 'lens', result: 'Microsoft 365 · Outlook' },
  { name: 'Shopify', text: 'Instale a partir da Shopify, só em leitura.', mat: 'lens', result: 'Shopify · leitura' },
  { name: 'Conhecimento', text: 'Confirme as regras propostas.', mat: 'crystal', result: 'Versão 1 · ativa' },
  { name: 'Testar', text: 'Veja como trataria casos da sua loja.', mat: 'trial' },
  { name: 'Ativar', text: 'Começa em ensaio. Avançar é consigo.', mat: 'decision' },
];
const faq = [
  ['Com que ferramentas funciona hoje?', 'Microsoft 365 / Outlook na caixa de apoio e Shopify só em leitura. Português de Portugal.'],
  ['Gmail, WooCommerce ou outras plataformas?', 'Ainda não. Nesta versão, Microsoft 365 / Outlook e Shopify.'],
  ['O que não consulta na Shopify?', 'Stock, e encomendas com mais de 60 dias. Quando o caso depende disso, chega etiquetado para uma pessoa.'],
  ['Envia emails ou altera encomendas?', 'Não. Não tem permissão para enviar email nem para alterar encomendas: prepara, e a sua equipa revê e envia.'],
  // LFS V1, G: final copy at the M3 gate, once the real Microsoft scenarios are verified.
  ['Em que caixa trabalha?', 'Só na caixa de apoio que configurar. Recomendamos ligar uma conta com acesso apenas a essa caixa.'],
];
const step = (item, index) => `<li${item.mat === 'decision' ? ' data-decisao' : ''} style="--i:${index}"><span class="h-n" data-mat="${item.mat}" aria-hidden="true"></span><span class="h-step-name">${e(item.name)}</span><span class="h-step-text">${e(item.text)}</span>${item.result
  ? `<span class="h-step-result" data-mat="${item.mat}">${glyph(item.mat === 'crystal' ? 'rule' : 'data')}${e(item.result)}</span>`
  : deco('h-mod', ` data-mat="${item.mat}"`)}</li>`;

function renderComecar() {
  return `<section class="h-comecar" id="comecar" data-chapter aria-labelledby="comecar-title">
    <div data-movement>
    <div class="h-inner">
    ${head('comecar', 'decision', 'Começar', 'Configure a loja no próprio produto.', 'Seis passos. A loja fica preparada depois da configuração.')}
    <ol class="h-steps" data-stage>${steps.map(step).join('')}</ol>
    <p class="h-after">O estado, as regras e as versões ficam no mesmo espaço. Se precisar, há apoio.</p>
    </div>
    <div class="h-final" data-decisao>
      <div class="h-final-row">
        <p class="h-final-line">A primeira decisão é sua.</p>
        <button class="c-cta h-final-cta" type="button" data-lead-open data-decisao>Avaliar a minha loja</button>
      </div>
      <span class="c-bar" aria-hidden="true"></span>${deco('h-bend')}
    </div>
    <p class="h-entry h-inner">Entrada por convite ou lista de espera.</p>
    </div>
    <dl class="h-faq h-inner" data-movement>${faq.map(([question, answer]) => `
      <div><dt>${e(question)}</dt><dd>${e(answer)}</dd></div>`).join('')}
    </dl>
  </section>`;
}

// Between chapters, the same objects continue: the store's rule runs from the deadline it
// fixed (Antes) up to the page it came from (As regras); the dry run's track and the
// setup's rail are one track.
export function renderHome() {
  const c1 = renderClaridade();
  const stops = '<section class="c-stops" id="quando-para"';
  if (!c1.includes(stops) || !c1.includes('</main>')) throw new Error('C1 markup changed');
  return c1
    .replace(stops, `${renderAntes()}${renderRegras()}${renderLojas()}${deco('h-link h-link-v4')}${renderRespiro()}${stops}`)
    .replace('</main>', `${renderInterlude()}${renderEnsaio()}${renderComecar()}${deco('h-link h-link-rail')}</main>`);
}
