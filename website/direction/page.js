import { renderLeadDialog } from '../components/dialogs.js';
import { escapeHTML as e } from '../components/shared.js';
import { heroCase, operations } from './content.js';

const cta = (className = '') => `<button class="button ${className}" type="button" data-lead-open>Avaliar a minha loja <span aria-hidden="true">→</span></button>`;

export function renderOperation(operation) {
  return `<div class="rule-sheet">
    <span class="rule-tab" aria-hidden="true">${operation.id.toUpperCase()} / REGRA APLICÁVEL</span>
    <p class="label">A regra da <span>${e(operation.name)}</span></p>
    <p class="rule-label">${e(operation.ruleLabel)}</p>
    <p class="rule-value">${e(operation.rule)}</p>
    <dl>${operation.details.map(([label, value]) => `<div><dt>${e(label)}</dt><dd>${e(value)}</dd></div>`).join('')}</dl>
    <p class="rule-consequence">${e(operation.consequence)}</p>
  </div>
  <div class="case-preparation">
  <aside class="operation-attachment" aria-label="${e(operation.attachment[0])}"><p class="label">${e(operation.attachment[0])}</p><strong>${e(operation.attachment[1])}</strong><p>${e(operation.attachment[2])}</p><span aria-hidden="true">${operation.kind === 'decision' ? 'Ⅱ' : '↳'}</span></aside>
  <div class="prepared-sheet" data-kind="${operation.kind}">
    <div class="sheet-heading"><p class="label">O que a equipa recebe</p><span class="sheet-index" aria-hidden="true">${operation.id.toUpperCase()} / 01</span></div>
    <h3><span class="status-symbol" aria-hidden="true">${operation.kind === 'decision' ? 'Ⅱ' : '≡'}</span>${e(operation.status)}</h3>
    ${operation.kind === 'draft' ? '<p class="review-mark">Rascunho para revisão</p>' : ''}
    <p class="context-label">Contexto reunido</p>
    <p class="prepared-context">${e(operation.context)}</p>
    <div class="draft-excerpt"><p class="label">${operation.kind === 'decision' ? 'Resposta de retenção preparada' : 'Excerto do rascunho'}</p><blockquote>${e(operation.draft)}</blockquote></div>
    <p class="human-step"><span aria-hidden="true">↳</span><span>${e(operation.next)}</span></p>
  </div></div>`;
}

// The envelope survives as a small correspondence marker, not as the hero.
const envelope = '<svg class="caso-envelope" viewBox="0 0 16 12" aria-hidden="true" focusable="false"><rect x=".75" y=".75" width="14.5" height="10.5" rx="1.75"/><path d="M1.6 1.8 8 6.6l6.4-4.8"/></svg>';

// «O Caso»: the product seen in section. The customer's email and the prepared
// draft are paper (correspondence); the checks between them are the engine.
// The prerendered HTML is the complete final state; case.js only animates it.
export function renderCase(data = heroCase) {
  const { email, checks, draft, team } = data;
  const draftText = draft.parts.map(part => {
    if (!part.mark) return e(part.text);
    const mark = `<mark class="m-${part.mark}" aria-describedby="check-${part.source}">${e(part.text)}</mark>`;
    // Provenance marks: ● for found data, § for the store's rule, as in the checks.
    // A word joiner keeps the tag on the same line as the marked phrase.
    return `${mark}&#8288;<span class="m-tag m-tag-${part.mark}" aria-hidden="true">${part.mark === 'rule' ? '§' : '●'}</span>`;
  }).join('');
  return `<figure class="caso" id="caso" data-case-state="ready" aria-labelledby="caso-titulo">
    <p class="sr-only" id="caso-titulo">Exemplo ilustrativo: um email de devolução preparado com os dados da encomenda e as regras da loja.</p>
    <div class="caso-painel">
      <p class="caso-top" aria-hidden="true"><span>${e(data.mailbox)}</span><span>Exemplo ilustrativo</span></p>
      <article class="caso-email" aria-label="Email recebido">
        <header class="caso-meta"><span class="caso-from">${envelope}${e(email.from)}</span><span>${e(email.time)}</span></header>
        <p class="caso-subject">${e(email.subject)}</p>
        <p class="caso-body">${e(email.before)}<mark class="m-data">${e(email.order)}</mark>${e(email.middle)}<span class="m-read">${e(email.question)}</span></p>
      </article>
      <div class="caso-motor">
        <span class="caso-fio" aria-hidden="true"></span><span class="caso-ramo" aria-hidden="true"></span>
        <p class="caso-motor-title">O que o sistema verificou</p>
        <ol>${checks.map(check => `<li id="check-${check.id}" data-kind="${check.kind}"><span class="g" aria-hidden="true">${e(check.glyph)}</span><span class="k">${e(check.key)}</span><span class="v">${e(check.value)}${check.result ? ` <b>${e(check.result)}</b>` : ''}</span><span class="s">${e(check.source)}</span></li>`).join('')}</ol>
      </div>
      <article class="caso-rascunho" aria-label="Rascunho preparado">
        <header class="caso-meta"><span class="caso-from">${e(draft.heading)}</span><span>${e(draft.place)}</span></header>
        <p class="caso-prefixo">${e(draft.prefix)}</p>
        <p class="caso-body">${draftText}</p>
        <p class="caso-assinatura">${e(draft.signature)}</p>
      </article>
      <div class="caso-equipa">
        <p class="caso-etiqueta">${e(team.labelKey)} <span>${e(team.label)}</span></p>
        <p class="caso-estado"><span class="estado-pendente">${e(team.pending)}</span><span class="estado-final">${e(team.state)}</span></p>
        <p class="caso-enviar"><span class="tecla">${e(team.send)}</span> ${e(team.owner)}</p>
      </div>
    </div>
    <figcaption class="caso-legenda">${e(data.caption)}</figcaption>
  </figure>`;
}

export function renderDirection() {
  return `<header class="site-header">
    <a class="wordmark" href="#inicio" aria-label="Mail Reply Assistant, início">Mail Reply <span>Assistant</span></a>
    <nav aria-label="Navegação principal"><a class="nav-link" href="#operacoes">À medida da loja <span aria-hidden="true">↓</span></a>${cta('header-cta')}</nav>
  </header>
  <main id="principal" tabindex="-1">
    <section class="hero" id="inicio" aria-labelledby="hero-title">
      <div class="hero-copy">
        <p class="hero-category">Atendimento ao cliente para lojas online</p>
        <h1 id="hero-title">Respostas por email, preparadas com os <span class="legend legend-data">dados</span> e as <span class="legend legend-rule">regras</span> da sua loja.</h1>
        <p class="hero-description">O Mail Reply Assistant lê os pedidos da caixa de apoio, procura a encomenda e aplica as políticas da sua loja. Deixa cada resposta em rascunho — a sua equipa revê, decide e envia.</p>
        <div class="hero-actions">${cta()}<a class="text-link" href="#operacoes">Ver a diferença entre lojas <span aria-hidden="true">↓</span></a></div>
        <p class="hero-stack">Funciona hoje com <b>Microsoft 365 / Outlook</b> na caixa de apoio e <b>Shopify</b> só em leitura.</p>
      </div>
      ${renderCase()}
    </section>
    <section class="signature" id="operacoes" aria-labelledby="signature-title">
      <div class="signature-heading"><p class="eyebrow">A automação adapta-se à loja</p><h2 id="signature-title">A mesma pergunta.<br><em>Três operações diferentes.</em></h2><p>Mude de loja. Veja o que muda no trabalho preparado.</p></div>
      <div class="common-question"><div><p class="label">O que chegou · o mesmo email</p><blockquote>“Posso devolver este artigo?”</blockquote></div><p>Contexto do exemplo<span>Encomenda entregue há 8 dias</span></p><span class="question-arrow" aria-hidden="true">↓</span></div>
      <div class="store-tabs" role="tablist" aria-label="Escolher uma operação de exemplo">${operations.map((operation, index) => `<button type="button" role="tab" id="store-${operation.id}" aria-controls="operation-panel" aria-selected="${index === 0}" tabindex="${index === 0 ? '0' : '-1'}" data-store="${operation.id}"><span class="store-name">${operation.name}<span aria-hidden="true">${index === 0 ? '↳' : '↗'}</span></span><span class="store-short">${e(operation.short)}</span></button>`).join('')}</div>
      <div class="operation-panel" id="operation-panel" data-store="a" role="tabpanel" aria-labelledby="store-a" tabindex="0">${renderOperation(operations[0])}</div>
      <p class="sr-only" id="operation-status" role="status" aria-live="polite" aria-atomic="true"></p>
      <div class="signature-caption"><p>Exemplos conceptuais com regras fictícias.<br>Cada operação é configurada com as regras confirmadas da loja.</p><p class="signature-principle">A pergunta é a mesma.<br><strong>A preparação é da sua loja.</strong></p></div>
    </section>
  </main>${renderLeadDialog()}`;
}
