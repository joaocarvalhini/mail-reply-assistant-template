// Conceptual fixtures for the direction prototype, never customer policy or API data.

// «O Caso» shows only work the product really does (see docs/website-v3 and the
// capability check of 23/09/2026): Shopify is read-only and never supplies line
// items, the return deadline is delivery date + the store's configured days, and
// the mailbox only receives a reply draft in the thread plus a label.
export const heroCase = {
  mailbox: 'Caixa de apoio · Loja Exemplo',
  email: {
    from: 'Marta S.', time: '20 set., 09:14', subject: 'Devolução',
    before: 'Olá! Recebi a encomenda ', order: '#1042',
    middle: ', mas o casaco não serve. ', question: 'Posso devolver este artigo?',
  },
  checks: [
    { id: 'pedido', kind: 'read', glyph: '○', key: 'Pedido', value: 'devolver um artigo', source: 'email' },
    { id: 'encomenda', kind: 'data', glyph: '●', key: 'Encomenda', value: '#1042 · correspondência exata', source: 'Shopify · leitura' },
    { id: 'entrega', kind: 'data', glyph: '●', key: 'Entrega', value: 'entregue a 12 set.', source: 'Shopify' },
    { id: 'regra', kind: 'rule', glyph: '§', key: 'Regra da loja', value: 'devoluções até 30 dias · portes pela loja', source: 'operação da loja' },
    { id: 'prazo', kind: 'calc', glyph: '=', key: 'Prazo', value: 'até', result: '12 out.', source: 'entrega + regra' },
  ],
  draft: {
    heading: 'Rascunho · Re: Devolução', place: 'na mesma conversa',
    // The real default first line of every prepared draft (nucleo/config.py).
    prefix: '--- rascunho automático · rever e apagar esta linha ---',
    parts: [
      { text: 'Olá Marta, claro que sim. Pode devolver o casaco ' },
      { text: 'até 12 de outubro', mark: 'data', source: 'prazo' },
      { text: ', e ' },
      { text: 'os portes de devolução ficam por nossa conta', mark: 'rule', source: 'regra' },
      { text: '. Para avançar, basta responder a este email.' },
    ],
    signature: 'Equipa Loja Exemplo',
  },
  team: { labelKey: 'Na caixa', label: 'Rascunho preparado', pending: 'A preparar o caso', state: 'Pronto para revisão', send: 'Enviar', owner: 'é da sua equipa' },
  caption: 'Exemplo ilustrativo, com dados fictícios. Na sua caixa aparecem o rascunho, na mesma conversa, e uma etiqueta. As anotações mostram o trabalho feito antes.',
};

export const operations = [
  {
    id: 'a', name: 'Loja A', short: 'Devolução acompanhada',
    rule: '30 dias', ruleLabel: 'Prazo de devolução',
    details: [['Portes de devolução', 'Pagos pela loja'], ['Condição do exemplo', 'Artigo elegível']],
    status: 'Rascunho preparado', kind: 'draft',
    context: 'Pedido de devolução identificado. Entrega há 8 dias: dentro do prazo desta loja.',
    draft: 'Pode devolver o artigo no prazo de 30 dias. Os portes de devolução ficam a cargo da nossa loja.',
    consequence: 'O rascunho inclui o prazo e os portes assumidos pela loja.',
    next: 'A equipa revê e envia.',
    attachment: ['Portes assumidos', 'Pela loja', 'Condição incluída no rascunho.'],
  },
  {
    id: 'b', name: 'Loja B', short: 'Devolução pelo cliente',
    rule: '14 dias', ruleLabel: 'Prazo de devolução',
    details: [['Portes de devolução', 'Pagos pelo cliente'], ['Condição do exemplo', 'Artigo elegível']],
    status: 'Rascunho preparado', kind: 'draft',
    context: 'Pedido de devolução identificado. Entrega há 8 dias: dentro do prazo desta loja.',
    draft: 'Pode devolver o artigo no prazo de 14 dias. Os portes de devolução ficam a seu cargo.',
    consequence: 'O rascunho muda o prazo e explica o custo para o cliente.',
    next: 'A equipa revê e envia.',
    attachment: ['Custo a comunicar', 'Pelo cliente', 'Portes de devolução a cargo do cliente.'],
  },
  {
    id: 'c', name: 'Loja C', short: 'Artigo personalizado',
    rule: 'Caso a caso', ruleLabel: 'Regra para artigos personalizados',
    details: [['Tipo de artigo', 'Personalizado'], ['Encaminhamento', 'Decisão da equipa']],
    status: 'Decisão da equipa', kind: 'decision',
    context: 'Pedido de devolução identificado. Entrega há 8 dias. O artigo é personalizado: a regra desta loja pede análise humana.',
    draft: 'Recebemos o seu pedido de devolução. A nossa equipa vai analisar o caso e dar-lhe uma resposta.',
    consequence: 'O caso chega com contexto e uma resposta de retenção. A devolução fica por decidir.',
    next: 'A equipa decide e revê a resposta.',
    attachment: ['Devolução por decidir', 'Análise humana', 'Artigo personalizado. A equipa avalia o pedido.'],
  },
];
