// Conceptual fixtures for the Claridade prototype (C1), never customer policy or API data.
// Every case shows only work the product does today (docs/product/PRODUCT-VISION-WEBSITE.md §C, §N):
// the order is found and matched to the sender in code before its data is used, the deadline is
// delivery date + the store's configured days, the rule was confirmed by a person, and the mailbox
// only receives a draft in the thread plus a label. Nothing here is target-state.

export const hero = {
  category: 'Atendimento por email para lojas online',
  title: 'Cada email de cliente, preparado como a sua loja o trataria.',
  // Control for the human review only (?titulo=d2): the approved D2 headline of R1.
  titleD2: 'Respostas por email, preparadas com os dados e as regras da sua loja.',
  lede: 'Encontra a encomenda e confirma, em código, que é de quem escreve — só então usa os dados. Aplica as regras que a sua loja confirmou e prepara a resposta. Quem envia é a sua equipa.',
  cta: 'Avaliar a minha loja',
  secondary: 'Quando pára',
  // Factual stack line; it now lives with the object, as its supporting metadata.
  stack: 'Hoje: Microsoft 365 / Outlook na caixa de apoio; Shopify só em leitura. Português de Portugal.',
};

// Layer kinds map to the provenance marks: read ○ · data ● · rule § · calc = · decision ‖ · unknown ?
// Materials: lens (verified by the system), crystal (confirmed by a person), fog (exists, not usable).
// Inside the window they take four forms: the reading (○), one lens holding the verified data (●),
// the rule laid over it (§) and the calculation readout (=), whose tokens name their sources.
export const heroCase = {
  id: 'caso',
  email: {
    from: 'Marta S.', address: 'marta.s@exemplo.pt', time: '20 set., 09:14', subject: 'Devolução',
    parts: [
      { text: 'Olá! Recebi a encomenda ' },
      { text: '#1042', read: 'data', source: 'encomenda' },
      { text: ', mas o casaco não me serve. ' },
      { text: 'Posso devolver este casaco?', read: 'read', source: 'pedido' },
    ],
  },
  layers: [
    { id: 'pedido', kind: 'read', material: 'lens', key: 'Pedido', value: 'devolver um artigo', source: 'lido no email' },
    // exata: the order number and the purchase email match the sender (comercio/shopify.py).
    { id: 'encomenda', kind: 'data', material: 'lens', key: 'Encomenda', value: '#1042', note: 'o email da compra é o de quem escreve', source: 'Shopify · só leitura' },
    { id: 'entrega', kind: 'data', material: 'lens', key: 'Entrega', value: '12 set.', note: 'data real de entrega', source: 'Shopify · só leitura' },
    {
      id: 'regra', kind: 'rule', material: 'crystal', key: 'Regra da loja', value: 'devoluções até 30 dias · portes pela loja',
      seal: { state: 'Confirmada', who: 'Ana R.', when: '15 ago.', origin: 'página «Trocas e devoluções»' },
    },
    // The deadline is calculated in code: real delivery date + the store's days.
    {
      id: 'prazo', kind: 'calc', material: 'lens', key: 'Prazo', note: 'calculado em código', value: 'até 12 out.',
      formula: [{ text: '12 set.', kind: 'data' }, { text: '+' }, { text: '30 dias', kind: 'rule' }],
    },
  ],
  reply: {
    heading: 'Resposta preparada', place: 'na mesma conversa',
    // The real default first line of every prepared draft (nucleo/config.py).
    prefix: '--- rascunho automático · rever e apagar esta linha ---',
    parts: [
      { text: 'Olá Marta, claro que sim. Pode devolver o casaco da ' },
      { text: 'encomenda #1042', mark: 'data', source: 'encomenda', travel: '#1042' },
      { text: ' ' },
      { text: 'até 12 de outubro', mark: 'calc', source: 'prazo', travel: '12 out.' },
      { text: ', e ' },
      { text: 'os portes de devolução ficam por nossa conta', mark: 'rule', source: 'regra', travel: 'portes pela loja' },
      { text: '. Para avançar, basta responder a este email.' },
    ],
    signature: 'Equipa Loja Exemplo',
  },
  stop: {
    pending: 'A preparar o caso', state: 'Pronto para revisão',
    owner: 'Enviar é da sua equipa',
    inbox: 'Na sua caixa: o rascunho, na mesma conversa, e uma etiqueta.',
  },
  // The brand line rests on the decision line; its last word is the decision.
  line: { lead: 'Tudo até à', word: 'decisão.' },
  caption: 'Exemplo ilustrativo · dados fictícios',
};

// «Quando pára»: the same object when the system cannot go on. Facts from main:
// identity «media» reveals nothing and asks for the purchase email and phone
// (identity-resolution.md; the request text is defined by the store); an action
// on the order is labelled «Ação na encomenda» and the holding reply never
// promises the result («vamos verificar se conseguimos»).
export const stops = [
  {
    id: 'identidade', tab: 'Identidade por provar',
    email: {
      from: 'M. Santos', address: 'msantos.trabalho@exemplo.pt', time: '21 set., 18:40', subject: 'Devolução',
      parts: [
        { text: 'Boa tarde, fiz a encomenda ' },
        { text: '#1042', read: 'data', source: 's-encomenda' },
        { text: ' e ' },
        { text: 'queria devolver o casaco.', read: 'read', source: 's-pedido' },
      ],
    },
    layers: [
      { id: 's-pedido', kind: 'read', material: 'lens', key: 'Pedido', value: 'devolver um artigo', source: 'lido no email' },
      // media: the number exists, the sender is not the buyer on record and there is no other signal.
      { id: 's-encomenda', kind: 'unknown', material: 'fog', key: 'Encomenda', value: '#1042 existe', note: 'o email não é o da compra e não há outro indício', source: 'nenhum dado usado' },
      {
        id: 's-regra', kind: 'rule', material: 'crystal', key: 'Regra da loja', value: 'pedir o email e o telefone da compra',
        seal: { state: 'Confirmada', who: 'Ana R.', when: '21 ago.', origin: 'texto definido pela loja' },
      },
    ],
    reply: {
      heading: 'Resposta preparada', place: 'na mesma conversa',
      parts: [
        { text: 'Boa tarde. ' },
        { text: 'O número de encomenda que indicou está associado a outro email', mark: 'unknown', source: 's-encomenda' },
        { text: '. ' },
        { text: 'Para confirmarmos, pode indicar o email e o telefone que usou na compra?', mark: 'rule', source: 's-regra' },
      ],
      signature: 'Equipa Loja Exemplo',
    },
    stop: {
      label: 'Identidade', cause: 'A encomenda existe, mas não se provou que é de quem escreve. Nada foi revelado nem usado.',
      owner: 'Enviar é da sua equipa',
    },
  },
  {
    id: 'reembolso', tab: 'Reembolso pedido',
    email: {
      from: 'Marta S.', address: 'marta.s@exemplo.pt', time: '22 set., 10:02', subject: 'Casaco com defeito',
      parts: [
        { text: 'O casaco da ' },
        { text: '#1042', read: 'data', source: 'r-encomenda' },
        { text: ' chegou com a costura aberta. ' },
        { text: 'Podem devolver-me o dinheiro?', read: 'read', source: 'r-pedido' },
      ],
    },
    layers: [
      { id: 'r-pedido', kind: 'read', material: 'lens', key: 'Pedido', value: 'reembolso por defeito', source: 'lido no email' },
      { id: 'r-encomenda', kind: 'data', material: 'lens', key: 'Encomenda', value: '#1042', note: 'o email da compra é o de quem escreve', source: 'Shopify · só leitura' },
      { id: 'r-entrega', kind: 'data', material: 'lens', key: 'Entrega', value: '12 set.', note: 'data real de entrega', source: 'Shopify · só leitura' },
      {
        id: 'r-regra', kind: 'rule', material: 'crystal', key: 'Regra da loja', value: 'defeito: reembolso ou troca, decidido pela equipa',
        seal: { state: 'Confirmada', who: 'Ana R.', when: '15 ago.', origin: 'página «Trocas e devoluções»' },
      },
    ],
    reply: {
      heading: 'Resposta preparada', place: 'na mesma conversa',
      parts: [
        { text: 'Olá Marta, lamentamos muito. Recebemos o seu pedido sobre a ' },
        { text: 'encomenda #1042', mark: 'data', source: 'r-encomenda' },
        { text: '. ' },
        { text: 'Vamos verificar internamente se conseguimos avançar com o reembolso', mark: 'decision', source: 'r-decisao' },
        { text: ' e voltamos a falar consigo.' },
      ],
      signature: 'Equipa Loja Exemplo',
    },
    stop: {
      label: 'Ação na encomenda', cause: 'Reembolsar altera a encomenda. O sistema só lê a encomenda e não executa ações.',
      owner: 'Reembolsar e enviar são da sua equipa', decisionId: 'r-decisao',
    },
  },
];
