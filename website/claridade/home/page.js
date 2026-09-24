// Claridade homepage: the frozen C1 (ef13b6e) plus the chapters around it.
// The C1 markup is used exactly as renderClaridade() produces it; the chapters
// are inserted around its hero and «Quando pára». Nothing in ../ is modified.
// Conceptual fixtures, never customer data. Only claims publishable today
// (docs/product/PRODUCT-VISION-WEBSITE.md §N; plan O1–O7).
import { renderClaridade, glyph } from '../page.js';
import { escapeHTML as e } from '../../components/shared.js';

// Each chapter's eyebrow carries its provenance mark: the page follows the
// grammar of certainty (● seen · § confirmed · ‖ decided).
const head = (id, mark, eyebrow, title, lede) => `<header class="h-head">
      <p class="h-eyebrow">${mark ? glyph(mark) : ''}${e(eyebrow)}</p>
      <h2 id="${id}-title">${title.split('|').map(part => `<span>${e(part)}</span>`).join(' ')}</h2>
      ${lede ? `<p class="h-lede">${e(lede)}</p>` : ''}
    </header>`;

// 1 · Antes da resposta: the draft is only the top sheet. Under it, in the order
// the work goes back to its origin: the deadline, the verified data, then the
// customer's own words. Nothing about stock or orders older than 60 days.
const sheets = [
  { key: 'Prazo', value: 'até 12 out.', note: '12 set. + 30 dias · calculado em código', material: 'calc', mark: 'calc' },
  { key: 'Entrega', value: '12 set.', note: 'data real de entrega', src: 'Shopify · só leitura', material: 'lens', mark: 'data' },
  { key: 'Encomenda', value: '#1042', note: 'paga · expedida', src: 'Shopify · só leitura', material: 'lens', mark: 'data' },
  { key: 'Identidade', value: 'exata', note: 'o email da compra é o de quem escreve', material: 'lens', mark: 'data', ladder: true },
  { key: 'Compromissos', value: 'nenhum pendente', note: 'o que a loja já prometeu nesta conversa', material: 'paper', mark: 'read' },
  { key: 'Anexos', value: 'fotografias, formulários', note: 'quando o email os traz', material: 'paper', mark: 'read' },
  { key: 'Conversa', value: 'o fio da conversa', note: 'quem disse o quê', material: 'paper', mark: 'read' },
];
// Identity: four rungs; only exata and alta let the order's data be used.
const ladder = `<span class="h-ladder" role="img" aria-label="Correspondência exata: só exata e alta deixam usar os dados">${[['exata', 1], ['alta', 1], ['média', 0], ['nenhuma', 0]].map(([level, reveals], index) =>
  `<span class="h-rung${index === 0 ? ' is-on' : ''}" data-reveals="${reveals}" aria-hidden="true">${e(level)}</span>`).join('')}</span>`;

function renderAntes() {
  return `<section class="h-chapter h-antes" id="antes" data-chapter aria-labelledby="antes-title">
    ${head('antes', 'data', 'Antes da resposta', 'Antes de responder, reúne e verifica|o contexto que o caso exige.')}
    <div class="h-antes-body">
      <div class="h-antes-side">
        <p class="h-lede">O rascunho é só a folha de cima. Por baixo dele está o trabalho que a sua equipa faria à mão: ler a conversa, provar de quem é a encomenda, ir buscar a entrega e fazer as contas.</p>
        <p class="h-note">Hoje não inclui stock nem encomendas com mais de 60 dias. Exemplo ilustrativo · dados fictícios.</p>
      </div>
      <div class="h-stack">
        <div class="h-top c-paper">
          <p class="h-top-label">Resposta preparada <span>· a folha de cima</span></p>
          <p class="h-top-body">Olá Marta, claro que sim. Pode devolver o casaco da encomenda #1042 até 12 de outubro…</p>
        </div>
        <ol class="h-sheets" aria-label="O trabalho por baixo da resposta">${sheets.map((sheet, index) => `<li class="h-sheet" data-material="${sheet.material}" style="--d:${index + 1}">
          <span class="h-key">${glyph(sheet.mark)}${e(sheet.key)}</span>
          <span class="h-val"><strong>${e(sheet.value)}</strong> <span class="h-note-inline">${e(sheet.note)}</span>${sheet.ladder ? ladder : ''}</span>
          ${sheet.src ? `<span class="h-src">${e(sheet.src)}</span>` : ''}
        </li>`).join('')}</ol>
      </div>
    </div>
  </section>`;
}

// 2 · As regras da sua loja: Fonte → Confirmada → Usada. Today this happens
// during the accompanied implementation, never as automatic discovery.
function renderRegras() {
  return `<section class="h-chapter h-regras" id="regras" data-chapter aria-labelledby="regras-title">
    ${head('regras', 'rule', 'As regras da sua loja', 'Não é o tom.|É a operação.', 'Cada regra tem origem, responsável e data. Durante a implementação, reunimos as regras da loja e respostas anteriores. Confirmamos consigo o que vale antes de essa regra entrar num caso.')}
    <ol class="h-flow" aria-label="De onde vem uma regra">
      <li class="h-station h-fonte">
        <p class="h-step"><span>1</span> Fonte</p>
        <div class="c-paper h-doc">
          <p class="h-doc-meta">Página da loja · «Trocas e devoluções»</p>
          <p class="h-doc-body">Pode devolver qualquer artigo <mark class="h-cite">até 30 dias após a entrega. Os portes de devolução são por nossa conta.</mark></p>
        </div>
        <span class="c-paper h-doc-behind" aria-hidden="true"></span>
        <p class="h-doc-more">e as respostas que a equipa já deu</p>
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
      </li>
    </ol>
    <aside class="h-example" aria-label="Exemplo de uma conversa de implementação">
      <p class="h-example-tag">Exemplo · conversa de implementação</p>
      <p class="h-example-q">«A página diz 14 dias. Três respostas da equipa dizem 30. Qual vale?»</p>
      <p class="h-example-a"><span class="c-seal-mark" data-decisao><strong>Decidido</strong> · Ana R.</span> 30 dias — a página vai ser corrigida.</p>
    </aside>
  </section>`;
}

// 3 · A mesma pergunta, três lojas: the email and the facts stay; only the
// confirmed rule changes. Store C needs a person: the line appears.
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
    <div class="h-lojas-grid">
      <div class="h-constant">
        <p class="h-column-note">Igual nas três lojas</p>
        <div class="c-paper h-ask"><p class="h-doc-meta">Cliente · Devolução</p><p class="c-body">«Posso devolver este artigo?»</p></div>
        <p class="h-fact">${glyph('data')}Entregue há 8 dias · Shopify · só leitura</p>
      </div>
      <div class="h-variable">
        <div class="c-tabs" aria-label="Escolher uma loja de exemplo">${lojas.map((loja, index) => `<button type="button" class="c-tab" id="tab-${loja.id}" data-tab="${loja.id}" aria-controls="stop-${loja.id}" aria-selected="${index === 0}" tabindex="${index ? -1 : 0}">${e(loja.name)}</button>`).join('')}</div>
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

// 5 · Começa em ensaio: the line is dashed until the team decides. The limits are
// engraved along the instrument's axis. «Acesso limitado à caixa de apoio», not «só lê»:
// Mail.ReadWrite is restricted to the support mailbox by the mandatory
// New-ApplicationAccessPolicy (README, verificar.py); there it reads, drafts and labels,
// and it has no send permission (no Mail.Send).
function renderEnsaio() {
  return `<section class="h-chapter h-ensaio" id="ensaio" data-chapter aria-labelledby="ensaio-title">
    ${head('ensaio', 'decision', 'Começa em ensaio', 'Antes de trabalhar na sua caixa, trabalha em ensaio.', 'Na primeira ativação, mostra-lhe o que faria, caso a caso, antes de fazer seja o que for. Passar a trabalhar na caixa é uma decisão da sua equipa.')}
    <div class="h-track">
      <div class="h-phase h-trial">
        <p class="h-phase-name">Ensaio</p>
        <p class="h-phase-text">Prepara cada caso e mostra-lhe o que faria. Nada chega à caixa.</p>
      </div>
      <div class="h-gate" data-decisao><span class="g g-decision" aria-hidden="true"></span><p><strong>A sua equipa decide avançar</strong></p></div>
      <div class="h-phase h-live">
        <p class="h-phase-name">Na caixa de apoio</p>
        <p class="h-phase-text">O rascunho aparece na conversa, com uma etiqueta. A equipa revê e envia.</p>
      </div>
      <span class="h-rail-trial" aria-hidden="true"></span><span class="h-rail-live" aria-hidden="true" data-decisao></span>
    </div>
    <ul class="h-limits" aria-label="Limites do sistema">
      <li>Não tem permissão para enviar email</li>
      <li>Não altera encomendas</li>
      <li>Acesso limitado à caixa de apoio</li>
      <li>Configuração, estado e acessos isolados por loja</li>
    </ul>
  </section>`;
}

// 6 · Começar: the page ends on the visitor's decision.
function renderComecar() {
  const steps = ['Avaliamos a sua operação', 'Confirmamos consigo as regras', 'Começa em ensaio', 'A sua equipa decide avançar'];
  return `<section class="h-comecar" id="comecar" data-chapter aria-labelledby="comecar-title">
    <div class="h-inner">
    ${head('comecar', 'decision', 'Começar', 'Comece pela sua caixa de apoio.', 'Por convite. Implementação acompanhada.')}
    <ol class="h-steps">${steps.map((step, index) => `<li${index === steps.length - 1 ? ' data-decisao' : ''}><span class="h-n" aria-hidden="true"></span>${e(step)}</li>`).join('')}</ol>
    </div>
    <div class="h-final" data-decisao>
      <div class="h-final-row">
        <p class="h-final-line">A primeira decisão é sua.</p>
        <button class="c-cta h-final-cta" type="button" data-lead-open data-decisao>Avaliar a minha loja</button>
      </div>
      <span class="c-bar" aria-hidden="true"></span>
    </div>
    <dl class="h-faq h-inner">
      <div><dt>Com que ferramentas funciona hoje?</dt><dd>Microsoft 365 / Outlook na caixa de apoio e Shopify só em leitura. Português de Portugal.</dd></div>
      <div><dt>Gmail, WooCommerce ou outras plataformas?</dt><dd>Hoje não. Avaliamos caso a caso.</dd></div>
      <div><dt>Envia respostas sozinho?</dt><dd>Não. Não tem permissão para enviar email: a sua equipa revê e envia.</dd></div>
    </dl>
  </section>`;
}

export function renderHome() {
  const c1 = renderClaridade();
  const stops = '<section class="c-stops" id="quando-para"';
  if (!c1.includes(stops) || !c1.includes('</main>')) throw new Error('C1 markup changed');
  return c1
    .replace(stops, `${renderAntes()}${renderRegras()}${renderLojas()}${renderRespiro()}${stops}`)
    .replace('</main>', `${renderInterlude()}${renderEnsaio()}${renderComecar()}</main>`);
}
