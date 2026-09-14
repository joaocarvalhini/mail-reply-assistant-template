// Public copy. Factual basis: Funcionamento e custos PDF and the product source.
export const product = {
  name: 'Mail Reply Assistant',
  hero: {
    label: 'ATENDIMENTO POR EMAIL · LOJAS ONLINE',
    title: ['O trabalho', 'já está feito', 'quando abre', 'a caixa.'],
    description: 'Triagem de todos os emails, com o contexto reunido. O que é seguro responder vem preparado; o que precisa de uma pessoa chega contextualizado. O envio é sempre da equipa.',
    primary: 'Pedir avaliação da minha loja', secondary: 'Ver como funciona',
  },
  audience: {
    eyebrow: 'PARA QUEM É',
    title: 'Feito para\num caso concreto.',
    intro: 'Automação de apoio ao atendimento por email para lojas e-commerce. Neste momento, o melhor encaixe comprovado é:',
    fits: [
      ['Loja online, equipa pequena', 'Atendimento por email, com a equipa a responder dentro da própria caixa.'],
      ['Microsoft 365 / Outlook', 'A caixa de apoio vive aqui; o trabalho preparado aparece onde a equipa já trabalha.'],
      ['Shopify', 'Permite consultar dados da encomenda. Sem Shopify, responde ao que as regras cobrem e encaminha mais casos para a equipa.'],
      ['Português de Portugal', 'Atendimento neste idioma, com políticas definidas — escritas ou consistentes.'],
    ],
    note: 'É a compatibilidade da implementação atual, não o limite do produto. Outras plataformas exigem avaliação técnica antes de prazo ou preço.',
  },
  problem: {
    eyebrow: 'O PROBLEMA',
    title: 'Repetitivo na forma.\nVariável no contexto.',
    intro: 'As perguntas caem sempre nos mesmos temas, mas cada uma exige ir buscar dados diferentes: a encomenda, a política aplicável, o que já foi prometido. E nem todos os erros custam o mesmo.',
    costs: [
      ['Responder algo incorreto', 'Pode criar uma obrigação com o cliente.'],
      ['Encaminhar um caso a mais', 'Custa tempo à equipa. Chato, mas seguro.'],
      ['Deixar um email por tratar', 'Pode custar um cliente e uma venda — e não deixa rasto.'],
    ],
    outro: 'É por isto que o assistente tria primeiro e prepara depois: na dúvida, o caso vai para uma pessoa.',
  },
  control: {
    eyebrow: 'CONTROLO HUMANO',
    title: 'O que não sabe, não inventa:\nprepara.',
    intro: 'Cada email tem um de três caminhos: resposta preparada, caso encaminhado para uma pessoa, ou ruído ignorado.',
    blocks: [
      ['PREPARA', 'O que prepara sozinho', 'Afasta newsletters e automáticos antes de qualquer análise. Reúne o histórico, as políticas da loja e a encomenda, e prepara a resposta ao que as regras cobrem.'],
      ['NUNCA DECIDE', 'O que fica sempre com uma pessoa', 'Reembolsos, cancelamentos, alterações de encomenda e tudo o que exija julgamento humano — mesmo quando chega em forma de pergunta.'],
      ['ENCAMINHA', 'Como chega o caso à pessoa', 'Contextualizado, com o histórico reunido e, na maioria das escalações analisadas, com uma resposta já preparada para o cliente não ficar à espera.'],
    ],
    note: 'Na implementação atual, a aplicação não tem permissão técnica para enviar email. A equipa mantém o controlo do envio — sempre.',
  },
  proof: {
    eyebrow: 'RESULTADOS INICIAIS',
    title: 'Uma loja real,\nem produção.',
    metrics: [
      ['137 de 182', 'rascunhos analisados foram enviados pela equipa sem qualquer alteração (~75%).'],
      ['94%', 'das escalações analisadas chegaram à equipa com uma resposta já preparada.'],
    ],
    context: 'Resultados iniciais de uma única loja real, em produção desde o final de agosto de 2026, com medições de 1 e 3 de setembro de 2026. São uma amostra inicial, não uma garantia de desempenho noutras lojas.',
  },
  implementation: {
    eyebrow: 'IMPLEMENTAÇÃO',
    title: 'Não é ligar um chatbot.\nÉ preparar a vossa operação.',
    intro: 'Cada implementação é específica para a operação da loja: a caixa real, as regras e as políticas confirmadas antes de qualquer entrada em produção.',
    steps: [
      ['Avaliação inicial', 'Perceber se a operação encaixa, antes de se falar de condições.'],
      ['Análise da caixa', 'Ler emails reais já resolvidos, para perceber a operação como ela é.'],
      ['Regras confirmadas', 'Políticas e regras revistas e confirmadas com a equipa.'],
      ['Configuração', 'Regras, tom, assinatura e integrações da loja.'],
      ['Modo de ensaio', 'Lê a caixa real e prepara rascunhos que ninguém envia.'],
      ['Produção', 'Só depois de a equipa validar os resultados do ensaio.'],
    ],
    trial: {
      name: 'MODO DE ENSAIO',
      title: 'Vêem o que ele teria feito, antes de ele fazer seja o que for.',
      text: 'Em modo de ensaio, o assistente lê a caixa real e prepara rascunhos que ninguém envia, durante o tempo que for preciso. A entrada em produção é uma decisão da equipa, depois de validação humana.',
    },
  },
  demo: {
    notice: 'Visualização conceptual · dados fictícios',
    subject: 'A minha encomenda', order: '#1042',
    heroEmailLines: ['Olá, podem confirmar se a', 'encomenda #1042 já foi enviada?'],
    heroDraftLines: ['Olá! A encomenda #1042', 'já foi expedida.'],
    incoming: 'Olá, podem confirmar se a encomenda #1042 já foi enviada?',
    draft: 'Olá!\n\nA encomenda #1042 já foi expedida.\n\nSe precisar de mais alguma informação, estamos disponíveis para ajudar.\n\nObrigada,\nA equipa da loja',
    missing: 'Não há dados suficientes para confirmar o estado da encomenda #1042.\n\nEste pedido precisa de verificação pela equipa. Não foi preparado um rascunho de resposta.',
  },
  workflow: [
    { name: 'Novo email', title: 'Um pedido chega.', text: 'A caixa é verificada periodicamente.', status: 'EMAIL RECEBIDO' },
    { name: 'Filtro', title: 'Cada mensagem, o seu caminho.', text: 'Newsletters e automáticos podem sair do percurso antes da IA.', status: 'MENSAGEM PARA ANÁLISE' },
    { name: 'Contexto', title: 'O contexto vem primeiro.', text: 'Email, histórico, políticas e encomenda, quando acessível.', status: 'A REUNIR CONTEXTO' },
    { name: 'IA', title: 'A informação torna-se resposta.', text: 'A IA prepara uma sugestão ou identifica a necessidade de intervenção humana.', status: 'ANÁLISE DO PEDIDO' },
    { name: 'Rascunho', title: 'A sugestão ganha forma.', text: 'Quando existe uma resposta sugerida, fica como rascunho na caixa de email.', status: 'RASCUNHO PREPARADO' },
    { name: 'Revisão humana', title: 'Aqui, a automação para.', text: 'A equipa confirma, edita e envia. O envio nunca é autónomo.', status: 'AGUARDA REVISÃO HUMANA' },
  ],
  integrations: [
    { name: 'Microsoft 365 / Outlook', purpose: 'Caixa de email', icon: 'mail' },
    { name: 'Shopify', purpose: 'Consulta de encomendas, apenas em leitura', icon: 'order' },
  ],
  integrationNote: 'Integrações atualmente implementadas. Outras plataformas são avaliadas caso a caso e podem exigir desenvolvimento e orçamento adicionais.',
  roi: { emails: 20, days: 22, minutes: 3, disclaimer: 'Exemplo ilustrativo. Não é um resultado medido nem uma garantia.' },
  pdf: 'assets/documents/mail-reply-assistant.pdf',
  security: {
    eyebrow: 'SEGURANÇA E DADOS',
    title: 'Um teto de risco,\npor desenho.',
    points: [
      'A equipa mantém o controlo do envio; na implementação atual, a aplicação não tem permissão técnica para enviar email.',
      'Shopify apenas em leitura: consulta encomendas, nunca as altera.',
      'Modo de ensaio antes de qualquer entrada em produção.',
      'Regras e políticas específicas de cada loja, confirmadas por pessoas.',
      'Configuração, estado e acessos isolados por loja.',
    ],
  },
  limits: 'Sem envio autónomo, reembolsos, cancelamentos ou alterações de encomendas. As sugestões podem conter erros e precisam de revisão.',
  dataNotice: 'O contexto necessário é processado por um fornecedor externo de IA. Acessos e tratamento dos dados são definidos na implementação.',
};

export const faq = [
  ['A automação envia emails sozinha?', 'Não. Prepara rascunhos para a equipa verificar, editar e enviar na caixa de email. Também não executa reembolsos, cancelamentos ou alterações de encomendas. As sugestões podem conter erros.'],
  ['Pode consultar encomendas? Funciona com qualquer email?', 'A consulta de encomendas Shopify e a ligação Microsoft 365 / Outlook estão implementadas. Os dados da encomenda só são usados quando a integração e as condições de acesso o permitem. Outros fornecedores de email e plataformas dependem de avaliação de compatibilidade e podem exigir desenvolvimento e orçamento adicionais.'],
  ['O que recebo na implementação?', 'A automação configurada para a loja: caixa de email acordada, políticas, assinatura, instruções de escrita, integrações previstas e testes representativos. A proposta discrimina o âmbito, as instruções de utilização e o acompanhamento. O trabalho inclui permissões, leitura de conversas, configuração e estado por loja, falhas, duplicados e situações de intervenção humana.'],
  ['Existem custos recorrentes?', 'A operação pode envolver consumo da API, infraestrutura e acompanhamento. O consumo da IA é variável. A periodicidade, a forma de cobrança e quem paga a API são definidos na proposta.'],
  ['Como funciona a manutenção?', 'Mudanças nas plataformas, integrações ou regras da loja podem exigir ajustes. Operação e acompanhamento são definidos de acordo com a solução contratada. O trabalho inicial cobre a implementação acordada; alterações de âmbito não ficam automaticamente incluídas.'],
  ['A IA aprende automaticamente com as minhas alterações?', 'Não atualiza regras automaticamente. Existem ferramentas para comparar rascunhos com respostas enviadas, agrupar alterações e preparar perguntas para o lojista. As regras precisam de confirmação e atualização humana da base de conhecimento. O acompanhamento aplicável é definido na proposta.'],
  ['Como são tratados os dados?', 'O contexto necessário à análise é processado por um fornecedor externo de IA. Os acessos e o tratamento dos dados são definidos na implementação. As interfaces e a encomenda apresentadas neste website são exemplos fictícios do processo, não uma interface adicional incluída no produto.'],
];
