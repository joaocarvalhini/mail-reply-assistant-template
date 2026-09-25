// Claridade simplificada — variantes A e B (25/09/2026). Exploração de direção para revisão humana:
// a mesma página nas duas variantes, só o material muda (A: simples.css; B: simples.css + vidro.css).
// Parte do C1 congelado tal como renderClaridade() o produz: o hero e o caso por dentro ficam iguais,
// com um subtítulo mais curto (a variante curta do Product Vision §K), e «Quando pára» passa a uma
// composição compacta. Cinco momentos: o caso → como funciona → quando pára → como começa → perguntas.
// Claims: as da homepage de Launch (docs/decisoes/2026-09-24-launch-feature-set-v1.md), em source e
// preview, nenhuma PUBLICATION READY por estar aqui (Product Vision §N). Fixtures conceptuais.
import { renderClaridade, glyph } from '../page.js';
import { hero } from '../content.js';
import { escapeHTML as e } from '../../components/shared.js';

// The only copy change to the C1 hero: a shorter subtitle that keeps its facts — it finds the order,
// proves it is the sender's, applies the rules the store confirmed; the team sends.
export const lede = 'Encontra a encomenda, confirma que é de quem escreve e aplica as regras que a sua loja confirmou. Quem envia é a sua equipa.';
const NBSP = ' ';

const head = (id, eyebrow, title, sub) => `<header class="s-head">
      <p class="s-eyebrow">${e(eyebrow)}</p>
      <h2 id="${id}-title">${e(title)}</h2>
      ${sub ? `<p class="s-sub">${e(sub)}</p>` : ''}
    </header>`;
// What only draws is never read and never focused.
const deco = className => `<span class="${className}" aria-hidden="true"></span>`;

// 1 · Como funciona — one equation, read left to right: the case (what it read and verified) +
// the rule the store confirmed = the prepared reply. Choosing another store changes only the rule,
// and the reply is rebuilt from it; Store C needs a person, so its reply stops at the line
// («A mesma pergunta. Três operações diferentes.», Creative Direction §4). The three moments are the
// columns' headings; the store switcher reuses C1's stops.js.
const momentos = [
  { n: 1, title: 'Lê o caso', say: 'Lê a conversa na caixa de apoio configurada e vai buscar à Shopify só o que o caso precisa.' },
  { n: 2, title: 'Aplica as regras da sua loja', say: 'Propõe regras a partir das páginas da sua loja. Nenhuma é usada sem a sua confirmação.' },
  { n: 3, title: 'Prepara para revisão', say: 'O rascunho aparece na conversa, com uma etiqueta. A equipa revê e envia.' },
];
const lojas = [
  { id: 'loja-a', name: 'Loja A', rule: 'Devoluções: 30 dias · portes pela loja', who: 'Ana R. · 15 ago.',
    reply: 'Pode devolver o artigo até 30 dias após a entrega. Os portes de devolução ficam por nossa conta.' },
  { id: 'loja-b', name: 'Loja B', rule: 'Devoluções: 14 dias · portes pelo cliente', who: 'Rui M. · 2 set.',
    reply: 'Pode devolver o artigo até 14 dias após a entrega. Os portes de devolução ficam a seu cargo.' },
  { id: 'loja-c', name: 'Loja C', rule: 'Artigos personalizados: a devolução é decidida pela equipa', who: 'Sofia L. · 9 ago.',
    reply: 'Recebemos o seu pedido de devolução. Como se trata de um artigo personalizado, a nossa equipa vai analisar o caso e responder-lhe.', decision: true },
];

const momento = item => `<div class="s-m s-m${item.n}">
        <p class="s-n" aria-hidden="true">${item.n}</p>
        <h3>${e(item.title)}</h3>
        <p class="s-say">${e(item.say)}</p>
      </div>`;

function renderComoFunciona() {
  const panels = lojas.map((loja, index) => `<div class="c-stop s-loja" id="stop-${loja.id}" data-stop="${loja.id}"${index ? ' data-inactive' : ''}>
        <p class="c-stop-name">${e(loja.name)}</p>
        <div class="s-slab" data-material="crystal">
          <p class="c-key">${glyph('rule')}Regra da ${e(loja.name)}</p>
          <p class="s-slab-v">${e(loja.rule)}</p>
          <p class="c-seal"><span class="c-seal-mark" data-decisao><strong>Confirmada</strong> · ${e(loja.who)}</span><span class="c-seal-origin">origem: página «Trocas e devoluções»</span></p>
        </div>
        ${deco('s-op s-op-eq')}
        <div class="c-paper s-reply">
          <p class="s-meta">Resposta preparada</p>
          <p class="c-body">${e(loja.reply)}</p>
        </div>
        ${loja.decision
          ? `<div class="s-state s-state-line" data-decisao><span class="c-bar" aria-hidden="true"></span><p class="c-decision">${glyph('decision')}<strong>A devolução é decidida pela equipa</strong></p></div>`
          : `<p class="s-state" data-decisao>${glyph('decision')}<span class="s-state-ready">Pronto para revisão</span><span class="c-sep" aria-hidden="true">·</span><strong>Enviar é da sua equipa</strong></p>`}
      </div>`).join('');
  return `<section class="s-sec s-como" id="como-funciona" aria-labelledby="como-title">
    ${head('como', 'Como funciona', 'Antes de responder, há uma operação inteira.')}
    <div class="s-how" data-stage>
      ${momentos.map(momento).join('')}
      <div class="s-case">
        <div class="c-paper s-ask"><p class="s-meta">Cliente · Devolução</p><p class="c-body">«Posso devolver este artigo?»</p></div>
        <div class="s-lens">
          <p class="s-lens-src">Shopify · só${NBSP}leitura</p>
          <div class="s-data">
            <p class="s-datum"><span class="c-key">${glyph('data')}Encomenda</span><span class="s-v">#1042</span></p>
            <p class="s-datum"><span class="c-key">${glyph('data')}Entrega</span><span class="s-v">12 set.</span></p>
          </div>
          <p class="s-id">${glyph('data')}<span><strong>Identidade exata</strong> · o email da compra é o de quem escreve</span></p>
        </div>
      </div>
      ${deco('s-op s-op-plus')}
      <div class="c-tabs" aria-label="Escolher uma loja de exemplo">${lojas.map((loja, index) => `<button type="button" class="c-tab" id="tab-${loja.id}" data-tab="${loja.id}" aria-controls="stop-${loja.id}" aria-selected="${index === 0}" tabindex="${index ? -1 : 0}">${e(loja.name)}</button>`).join('')}</div>
      ${panels}
    </div>
    <p class="s-note">Exemplo ilustrativo · regras e dados fictícios.</p>
  </section>`;
}

// 2 · Quando pára — the threshold. Three cases come to the line and stop there: the identity is
// not proven (fog: the order exists and nothing is used), the case asks for an action on the order,
// or the store decided that this kind of request always goes to a person (B1, never sending). Each
// carries the label the team sees in the mailbox (nucleo/taxonomia.py); the cause is on the team's
// side of the line. Facts as in C1 (identity-resolution.md, escalation.md).
const paragens = [
  { id: 'identidade', label: 'Identidade', mark: 'unknown', from: 'M. Santos', subject: 'Devolução', quote: 'Fiz a encomenda #1042 e queria devolver o casaco.', fog: 'Encomenda #1042',
    cause: 'A encomenda existe, mas não se provou que é de quem escreve. Nada foi revelado nem usado.' },
  { id: 'encomenda', label: 'Ação na encomenda', mark: 'decision', from: 'Marta S.', subject: 'Casaco com defeito', quote: 'Podem devolver-me o dinheiro?',
    cause: 'Reembolsar altera a encomenda. O sistema só lê a encomenda e não executa ações.' },
  { id: 'decisao', label: 'Decisão', mark: 'decision', from: 'R. Costa', subject: 'Pagamento', quote: 'Vou contestar o pagamento no banco.',
    cause: 'A loja decidiu que este tipo de pedido vai sempre para uma pessoa.' },
];

function renderQuandoPara() {
  return `<section class="s-sec s-quando" id="quando" aria-labelledby="quando-title">
    ${head('quando', 'Quando pára', 'Quando não deve responder, pára — e diz porquê.')}
    <div class="s-threshold" data-stage>
      <div class="s-stops">
      ${paragens.map((stop, index) => `<div class="s-stop" data-stop-kind="${stop.id}" style="--i:${index}">
        <div class="c-paper s-stop-paper">
          <p class="s-meta"><b>${e(stop.from)}</b> · ${e(stop.subject)}</p>
          <p class="s-quote">«${e(stop.quote)}»</p>
          ${stop.fog ? `<p class="s-fog">${glyph('unknown')}${e(stop.fog)} · nenhum dado usado</p>` : ''}
          <h3 class="s-label">${glyph(stop.mark)}<span class="c-label">${e(stop.label)}</span></h3>
        </div>
        <p class="s-cause">${e(stop.cause)}</p>
      </div>`).join('')}
      <div class="s-threshold-line" data-decisao>
        <span class="c-bar" aria-hidden="true"><span class="c-pulse"></span></span>
      </div>
      </div>
      <div class="s-threshold-foot" data-decisao>
        <p class="c-decision">${glyph('decision')}<strong>A decisão é da sua equipa</strong></p>
        <p class="s-foot-note">Chega etiquetado, com a resposta para o cliente não ficar à espera.</p>
      </div>
    </div>
  </section>`;
}

// 3 · Como começa — the six steps of the product itself (the wizard: BETA §11.1), on one rail, each
// socket in the material of what the step produces: the store's words (paper), connected data
// (lens), confirmed rules (crystal), the test (dashed), the decision (solid). Activating starts in
// the dry run; moving on is the team's decision. The limits are engraved under the rail, and the
// page ends on the visitor's decision. Entry is by invitation or waiting list; human help is the
// fallback. No pricing: it is not decided (LFS V1, F).
const passos = [
  { name: 'Loja', text: 'Diga como a loja trabalha: prazos, portes, exceções.', mat: 'paper' },
  { name: 'Email', text: 'Ligue a caixa de apoio com a sua conta Microsoft.', mat: 'lens' },
  { name: 'Shopify', text: `Instale a partir da Shopify, só${NBSP}em${NBSP}leitura.`, mat: 'lens' },
  { name: 'Conhecimento', text: 'Confirme as regras propostas.', mat: 'crystal' },
  { name: 'Testar', text: 'Veja como trataria casos da sua loja.', mat: 'trial' },
  { name: 'Ativar', text: 'Começa em ensaio. Avançar é consigo.', mat: 'decision' },
];
// LFS V1, G: the mailbox limit describes behaviour; final copy at the M3 gate.
const limites = ['Não tem permissão para enviar email', 'Não altera encomendas', 'Trabalha apenas na caixa de apoio configurada', 'Configuração, estado e acessos isolados por loja'];

function renderComoComeca() {
  return `<section class="s-sec s-comeca" id="comecar" aria-labelledby="comecar-title">
    ${head('comecar', 'Como começa', 'Configure a loja no próprio produto.', 'Começa em modo de ensaio: vê o que faria antes de fazer seja o que for.')}
    <ol class="s-rail" data-stage>${passos.map((step, index) => `<li style="--i:${index}"${step.mat === 'decision' ? ' data-decisao' : ''}><span class="s-socket" data-mat="${step.mat}" aria-hidden="true"></span><span class="s-step-name">${e(step.name)}</span><span class="s-step-text">${e(step.text)}</span></li>`).join('')}</ol>
    <ul class="s-limits" aria-label="Limites do sistema">${limites.map(item => `<li>${e(item)}</li>`).join('')}</ul>
  </section>
  <div class="s-final" data-decisao>
    <div class="s-final-row">
      <p class="s-final-line">A primeira decisão é sua.</p>
      <button class="c-cta s-final-cta" type="button" data-lead-open data-decisao>Avaliar a minha loja</button>
    </div>
    <span class="c-bar" aria-hidden="true"></span>
  </div>
  <p class="s-entry">Entrada por convite ou lista de espera. Se precisar, há apoio.</p>`;
}

// 4 · Perguntas — today's limits and the depth that left the chapters: the conflict between two
// pages (KD-4) and the correction that becomes a proposed rule (L17). No pricing.
const faq = [
  ['Com que ferramentas funciona hoje?', `Microsoft 365 / Outlook na caixa de apoio e Shopify só${NBSP}em${NBSP}leitura. Português de Portugal.`],
  ['Gmail, WooCommerce ou outras plataformas?', 'Ainda não. Nesta versão, Microsoft 365 / Outlook e Shopify.'],
  // LFS V1, G: final copy at the M3 gate, once the real Microsoft scenarios are verified.
  ['Em que caixa trabalha?', 'Só na caixa de apoio que configurar. Recomendamos ligar uma conta com acesso apenas a essa caixa.'],
  ['O que não consulta na Shopify?', 'Stock, e encomendas com mais de 60 dias. Quando o caso depende disso, chega etiquetado para uma pessoa.'],
  ['E se duas páginas da loja se contradizem?', 'Pergunta-lhe qual vale.'],
  ['E quando a equipa corrige uma resposta?', 'O sistema pergunta o motivo e propõe uma regra. Só passa a valer depois de a confirmar.'],
];

const renderPerguntas = () => `<section class="s-sec s-faq" id="perguntas" aria-labelledby="perguntas-title">
    <h2 id="perguntas-title">Perguntas frequentes</h2>
    <dl>${faq.map(([question, answer]) => `
      <div><dt>${e(question)}</dt><dd>${e(answer)}</dd></div>`).join('')}
    </dl>
  </section>`;

export function renderSimples() {
  const c1 = renderClaridade();
  const at = {
    lede: `<p class="c-lede">${e(hero.lede)}</p>`,
    link: 'href="#quando-para"',
    stops: '<section class="c-stops" id="quando-para"',
    end: '</main>',
  };
  if (Object.values(at).some(marker => !c1.includes(marker))) throw new Error('C1 markup changed');
  const start = c1.indexOf(at.stops), end = c1.indexOf(at.end);
  return (c1.slice(0, start) + renderComoFunciona() + renderQuandoPara() + renderComoComeca() + renderPerguntas() + c1.slice(end))
    .replace(at.lede, `<p class="c-lede">${e(lede)}</p>`)
    .replace(at.link, 'href="#quando"');
}
