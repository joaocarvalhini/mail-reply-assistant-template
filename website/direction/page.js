import { renderLeadDialog } from '../components/dialogs.js';
import { escapeHTML as e } from '../components/shared.js';
import { operations } from './content.js';

const arrow = '<span aria-hidden="true">↗</span>';
const cta = (className = '') => `<button class="button ${className}" type="button" data-lead-open>Avaliar a minha loja ${arrow}</button>`;
const heroActions = placement => `<div class="hero-actions hero-actions-${placement}">${cta()}<a class="text-link" href="#operacoes">Ver a diferença <span aria-hidden="true">↓</span></a></div>`;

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

export function renderDirection() {
  return `<header class="site-header">
    <a class="wordmark" href="#inicio" aria-label="Mail Reply Assistant, início">Mail Reply<span>Assistant</span><i aria-hidden="true"></i></a>
    <nav aria-label="Navegação principal"><a class="nav-link" href="#operacoes">À medida da loja <span aria-hidden="true">↓</span></a>${cta('header-cta')}</nav>
  </header>
  <main id="principal" tabindex="-1">
    <section class="hero" id="inicio" aria-labelledby="hero-title">
      <div class="hero-copy">
        <p class="eyebrow"><span class="small-mark" aria-hidden="true"></span>Atendimento por email para e-commerce</p>
        <h1 id="hero-title">A sua loja já tem uma<br> <em>forma própria</em> de responder.</h1>
        <p class="hero-description">O Mail Reply Assistant lê a caixa de apoio, reúne o contexto de cada pedido e aplica as regras da sua loja. Prepara o trabalho como rascunho — e é a sua equipa que revê, decide e envia.</p>
        ${heroActions('intro')}
      </div>
      <div class="hero-case" aria-label="Exemplo conceptual: do email ao rascunho preparado">
        <div class="incoming-note">
          <p class="label"><span class="step-number">01</span>O que chegou</p>
          <p class="incoming-medium">Um email de um cliente</p>
          <blockquote>“Posso devolver<br> este artigo?”</blockquote>
          <p class="incoming-detail">Uma pergunta simples.<br>A resposta depende da loja.</p>
        </div>
        <figure class="case-object" id="case-object" data-renderer="paper">
          <div class="envelope-fallback" aria-hidden="true">
            <div class="envelope-back"></div><div class="envelope-flap"></div>
            <div class="envelope-context"></div>
            <div class="envelope-letter"><span>DEVOLUÇÃO / LOJA A</span><strong>Contexto reunido.<br>Resposta preparada.</strong></div>
            <div class="envelope-front"></div><div class="envelope-fold"></div><span class="envelope-label">POR REVER</span>
          </div>
          <div id="case-webgl" aria-hidden="true"></div>
          <div class="case-rule-slip" aria-hidden="true"><span>POLÍTICA APLICÁVEL</span><strong>30 dias</strong><span>Portes pela loja</span></div>
          <figcaption><span class="state-tick" aria-hidden="true"></span>Um caso preparado à medida da loja</figcaption>
        </figure>
        <div class="delivery-note">
          <p class="label"><span class="step-number">02</span>O que a equipa recebe</p>
          <h2>Já há trabalho feito<br>antes de responder.</h2>
          <p class="hero-rule">Regra desta loja<span>30 dias · portes pagos pela loja</span></p>
          <p class="delivery-status">Rascunho preparado <span aria-hidden="true">↳</span><strong>A equipa revê e envia.</strong></p>
          ${heroActions('case')}
        </div>
        <p class="case-caption">Exemplo conceptual · dados e regras fictícios</p>
      </div>
    </section>
    <section class="transition" aria-labelledby="transition-title">
      <div class="transition-heading"><p class="eyebrow">O trabalho antes da resposta</p><h2 id="transition-title">Antes de responder,<br>há uma <em>operação inteira.</em></h2></div>
      <p class="transition-description">Perceber o pedido. Procurar a encomenda. Confirmar a política. Verificar a exceção.<br><strong>É aqui que a forma de trabalhar da sua loja faz a diferença.</strong></p>
      <ol class="context-sequence" aria-label="Da chegada do email à preparação"><li><span>01</span>Email<small>O pedido chega</small></li><li><span>02</span>Intenção<small>Perceber o pedido</small></li><li><span>03</span>Histórico<small>Reunir contexto</small></li><li><span>04</span>Encomenda<small>Localizar os dados</small></li><li><span>05</span>Política<small>Aplicar a regra</small></li><li><span>06</span>Exceções<small>Confirmar limites</small></li><li><span>07</span>Decisão<small>Respeitar o controlo</small></li><li><span>08</span>Preparação<small>A equipa continua</small></li></ol>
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
