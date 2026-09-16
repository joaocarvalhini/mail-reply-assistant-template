// Conceptual fixtures for the direction prototype, never customer policy or API data.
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
  },
];
