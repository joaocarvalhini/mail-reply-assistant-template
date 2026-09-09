// Public copy. Factual basis: Funcionamento e custos PDF and the product source.
export const product = {
  name: 'Mail Reply Assistant',
  hero: {
    label: 'ATENDIMENTO POR EMAIL · LOJAS ONLINE',
    title: ['Do email', 'ao rascunho.'],
    description: 'Lê novas mensagens, reúne o contexto e as políticas da loja. Prepara rascunhos para a equipa rever e enviar.',
    primary: 'Ver como funciona', secondary: 'Pedir avaliação',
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
    { name: 'Shopify', purpose: 'Consulta de encomendas', icon: 'order' },
  ],
  integrationNote: 'Integrações atualmente implementadas. Outras plataformas são avaliadas caso a caso e podem exigir desenvolvimento e orçamento adicionais.',
  implementation: ['Análise', 'Configuração', 'Integrações', 'Adaptação', 'Testes', 'Entrega'],
  roi: { emails: 20, days: 22, minutes: 3, disclaimer: 'Exemplo ilustrativo. Não é um resultado medido nem uma garantia.' },
  pdf: 'assets/documents/mail-reply-assistant.pdf',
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
