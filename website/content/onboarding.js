// Contrato do onboarding pós-venda. Escrito à mão no website — ao contrário de
// content/qualificacao.json, não é gerado pelo motor Python, que esta fase não
// toca. É um contrato separado do de qualificação, com blocos próprios: cada
// entrada em `blocos` é um passo do formulário. Campos com `condicao`
// ({ campo, igual }) seguem o padrão da qualificação: só existem quando o
// campo de que dependem tem o valor indicado — e o gate tanto pode ser
// escolha única como multi-seleção.
export const onboardingContract = {
  contrato: 2,
  blocos: [
    {
      id: 'loja',
      titulo: 'Sobre a sua loja',
      campos: [
        {
          chave: 'onb.nome_loja',
          tipo: 'texto',
          pergunta: 'Nome da loja',
          obrigatorio: true,
          escolhas: [],
          ajuda: '',
          prefill: 'loja',
        },
        {
          chave: 'onb.website',
          tipo: 'url',
          pergunta: 'Website da loja',
          obrigatorio: true,
          escolhas: [],
          ajuda: '',
          prefill: 'website',
        },
        {
          chave: 'onb.mercado',
          tipo: 'escolha',
          pergunta: 'Mercado principal',
          obrigatorio: true,
          escolhas: ['Portugal', 'Espanha', 'Portugal + UE', 'Internacional', 'Outro'],
          ajuda: '',
          prefill: null,
        },
        {
          chave: 'onb.idiomas',
          tipo: 'multipla',
          pergunta: 'Idiomas de atendimento',
          obrigatorio: true,
          escolhas: ['PT', 'EN', 'ES', 'FR', 'Outro'],
          ajuda: '',
          prefill: null,
        },
        {
          chave: 'onb.idiomas_outro',
          tipo: 'texto',
          pergunta: 'Que outros idiomas de atendimento?',
          obrigatorio: true,
          condicao: { campo: 'onb.idiomas', igual: 'Outro' },
          escolhas: [],
          ajuda: '',
          prefill: null,
        },
        {
          chave: 'onb.contacto_nome',
          tipo: 'texto',
          pergunta: 'Quem conhece melhor a forma como a equipa responde aos clientes?',
          obrigatorio: true,
          escolhas: [],
          ajuda: 'Esta pessoa será o nosso contacto caso seja necessário esclarecer alguma regra ou resposta.',
          prefill: 'contacto',
        },
        {
          chave: 'onb.contacto_email',
          tipo: 'email',
          pergunta: 'Email do contacto operacional',
          obrigatorio: true,
          escolhas: [],
          ajuda: '',
          prefill: 'email',
        },
      ],
    },
    // Bloco B — Operação e email. Sem estes dados não existe .env da loja
    // (MAILBOX/FORNECEDOR/PLATAFORMA); nenhum é inferível com segurança.
    {
      id: 'operacao',
      titulo: 'Operação e email',
      nota: 'Passwords, chaves de API e tokens nunca são pedidos neste formulário — as credenciais são configuradas depois, por canal seguro, com a equipa.',
      campos: [
        {
          chave: 'onb.caixa_apoio',
          tipo: 'email',
          pergunta: 'Endereço de email onde chegam os pedidos dos clientes',
          obrigatorio: true,
          escolhas: [],
          ajuda: '',
          prefill: null,
        },
        {
          chave: 'onb.fornecedor_email',
          tipo: 'escolha',
          pergunta: 'Fornecedor de email da loja',
          obrigatorio: true,
          escolhas: ['Microsoft 365 / Outlook', 'Gmail / Google Workspace', 'Outro'],
          ajuda: '',
          prefill: null,
        },
        {
          chave: 'onb.fornecedor_email_outro',
          tipo: 'texto',
          pergunta: 'Qual fornecedor de email?',
          obrigatorio: true,
          condicao: { campo: 'onb.fornecedor_email', igual: 'Outro' },
          escolhas: [],
          ajuda: '',
          prefill: null,
        },
        {
          chave: 'onb.plataforma',
          tipo: 'escolha',
          pergunta: 'Plataforma da loja online',
          obrigatorio: true,
          escolhas: ['Shopify', 'WooCommerce', 'Outra'],
          ajuda: '',
          prefill: null,
        },
        {
          chave: 'onb.plataforma_outra',
          tipo: 'texto',
          pergunta: 'Qual plataforma?',
          obrigatorio: true,
          condicao: { campo: 'onb.plataforma', igual: 'Outra' },
          escolhas: [],
          ajuda: '',
          prefill: null,
        },
        {
          chave: 'onb.shopify_dominio',
          tipo: 'texto',
          pergunta: 'Domínio Shopify da loja',
          obrigatorio: true,
          condicao: { campo: 'onb.plataforma', igual: 'Shopify' },
          escolhas: [],
          ajuda: 'Termina em .myshopify.com.',
          prefill: null,
        },
      ],
    },
    // Bloco C — Como responder. Assinatura, tratamento e tom saem em todos os
    // emails; errar aqui é visível e nada disto é inferível sem exemplos.
    {
      id: 'voz',
      titulo: 'Como responder',
      campos: [
        {
          chave: 'onb.voz_saudacao',
          tipo: 'texto',
          pergunta: 'Saudação com que os emails começam',
          obrigatorio: false,
          escolhas: [],
          ajuda: 'Se ficar vazio, usamos "Olá".',
          prefill: null,
        },
        {
          chave: 'onb.voz_assinatura',
          tipo: 'texto',
          pergunta: 'Assinatura dos emails',
          obrigatorio: true,
          escolhas: [],
          ajuda: 'Ex.: "Equipa Loja Exemplo".',
          prefill: null,
        },
        {
          chave: 'onb.voz_tratamento',
          tipo: 'escolha',
          pergunta: 'Como tratam o cliente',
          obrigatorio: true,
          escolhas: ['Você', 'Tu'],
          ajuda: '',
          prefill: null,
        },
        {
          chave: 'onb.voz_tom',
          tipo: 'escolha',
          pergunta: 'Tom das respostas',
          obrigatorio: true,
          escolhas: ['Direto', 'Equilibrado', 'Caloroso'],
          ajuda: '',
          prefill: null,
        },
        {
          chave: 'onb.voz_evitar',
          tipo: 'texto_longo',
          pergunta: 'Expressões ou temas a evitar nas respostas',
          obrigatorio: false,
          escolhas: [],
          ajuda: '',
          prefill: null,
        },
      ],
    },
    // Bloco D — Quando intervir uma pessoa. Tudo opcional: o limiar tem
    // omissão segura (150 €) e a ausência de resposta faz o assistente
    // escalar, que é o comportamento seguro. Aqui o cliente só afina o que é
    // específico da loja.
    {
      id: 'escalamento',
      titulo: 'Quando intervir uma pessoa',
      campos: [
        {
          chave: 'onb.esc_limiar_eur',
          tipo: 'numero',
          pergunta: 'Limiar (€) para marcar um caso como urgente',
          obrigatorio: false,
          escolhas: [],
          ajuda: 'Acima deste valor o assistente assinala o caso como urgente para a equipa rever com prioridade. Se ficar vazio, usamos 150 €.',
          prefill: null,
        },
        {
          chave: 'onb.esc_temas_extra',
          tipo: 'texto_longo',
          pergunta: 'Temas específicos da loja que devem ir sempre para uma pessoa',
          obrigatorio: false,
          escolhas: [],
          ajuda: 'A equipa recomenda que fraude, ameaças legais e pagamentos contestados sejam sempre tratados por uma pessoa — fica registado como baseline recomendado. Acrescente aqui outros temas da sua loja, se existirem.',
          prefill: null,
        },
        {
          chave: 'onb.esc_email',
          tipo: 'email',
          pergunta: 'Contacto operacional para casos que precisam de uma pessoa',
          obrigatorio: false,
          escolhas: [],
          ajuda: 'A equipa usa este contacto ao configurar o processo de escalamento. Se ficar vazio, usamos o email do contacto operacional.',
          prefill: null,
        },
        {
          chave: 'onb.esc_nunca_prometer',
          tipo: 'texto_longo',
          pergunta: 'O que o assistente nunca deve prometer ou mencionar',
          obrigatorio: false,
          escolhas: [],
          ajuda: '',
          prefill: null,
        },
      ],
    },
    // Bloco E — Políticas essenciais. Estas quatro obrigatórias são críticas:
    // uma resposta errada é o assistente a afirmar uma política falsa com
    // dinheiro ao meio. O prazo de devolução pergunta-se sempre — não se
    // confunde um eventual direito legal com a política concreta da loja.
    {
      id: 'politicas',
      titulo: 'Políticas essenciais',
      campos: [
        {
          chave: 'onb.pol_entrega',
          tipo: 'texto',
          pergunta: 'Prazo de entrega habitual',
          obrigatorio: true,
          escolhas: [],
          ajuda: 'Ex.: "2–3 dias úteis, Portugal continental".',
          prefill: null,
        },
        {
          chave: 'onb.pol_portes',
          tipo: 'texto',
          pergunta: 'Portes de envio',
          obrigatorio: true,
          escolhas: [],
          ajuda: 'Ex.: "3,50 €; grátis em compras a partir de 50 €".',
          prefill: null,
        },
        {
          chave: 'onb.pol_devolucao_dias',
          tipo: 'numero',
          pergunta: 'Prazo de devolução, em dias',
          obrigatorio: true,
          inteiro: true,
          escolhas: [],
          ajuda: 'A política concreta da sua loja — não assumimos nenhum prazo por si.',
          prefill: null,
        },
        {
          chave: 'onb.pol_devolucao_portes',
          tipo: 'escolha',
          pergunta: 'Quem paga os portes de devolução',
          obrigatorio: true,
          escolhas: ['O cliente paga', 'A loja paga', 'Depende do motivo'],
          ajuda: '',
          prefill: null,
        },
        {
          chave: 'onb.pol_reembolso',
          tipo: 'texto',
          pergunta: 'Prazo e meio de reembolso',
          obrigatorio: false,
          escolhas: [],
          ajuda: 'Ex.: "5 dias úteis, pelo mesmo método de pagamento".',
          prefill: null,
        },
        {
          chave: 'onb.pol_garantia',
          tipo: 'texto',
          pergunta: 'Garantia dos artigos',
          obrigatorio: false,
          escolhas: [],
          ajuda: 'Ex.: "3 anos; acionada por email com fatura".',
          prefill: null,
        },
      ],
    },
    // Bloco F — Fontes e materiais. Sem backend não há upload: as URLs já
    // publicadas deixam a equipa ler as políticas completas sem perguntar, e
    // o resto é descrito e recolhido depois por canal seguro.
    {
      id: 'fontes',
      titulo: 'Fontes e materiais',
      nota: 'Documentos e exemplos de emails reais são recolhidos depois pela equipa, por canal seguro — não é possível anexar ficheiros aqui.',
      campos: [
        {
          chave: 'onb.font_url_politicas',
          tipo: 'url',
          pergunta: 'Página das políticas da loja (envios, devoluções, termos)',
          obrigatorio: false,
          escolhas: [],
          ajuda: 'Se já estiver publicada, indicá-la evita perguntas à equipa.',
          prefill: null,
        },
        {
          chave: 'onb.font_url_faq',
          tipo: 'url',
          pergunta: 'Página de perguntas frequentes',
          obrigatorio: false,
          escolhas: [],
          ajuda: '',
          prefill: null,
        },
        {
          chave: 'onb.font_materiais',
          tipo: 'texto_longo',
          pergunta: 'Que documentos ou materiais podem enviar à equipa',
          obrigatorio: false,
          escolhas: [],
          ajuda: 'Ex.: políticas internas, guias de tom, exemplos de respostas.',
          prefill: null,
        },
      ],
    },
  ],
};

// Copy do fluxo. Os textos dos campos vivem no contrato; aqui fica o resto.
export const onboardingConfig = {
  eyebrow: 'ONBOARDING',
  title: 'Vamos preparar o assistente.',
  intro: 'Vamos começar pelo essencial. Parte desta informação poderá já estar preenchida com os dados que nos forneceu anteriormente.',
  voltar: 'Voltar',
  seguinte: 'Seguinte',
  progresso: (atual, total) => `Passo ${atual} de ${total}`,
  // Último passo: o formulário valida e termina aqui. Nada é enviado nem
  // guardado — não há backend nesta fase — por isso o destino das respostas é
  // um ficheiro JSON descarregado pelo próprio, que a equipa usa para preparar
  // a automação da loja.
  fim: {
    titulo: 'Obrigado.',
    nota: 'A informação desta página não foi enviada nem guardada. Descarregue as respostas em JSON: a equipa usa esse ficheiro para preparar a automação da sua loja.',
    download: 'Descarregar respostas (JSON)',
  },
};
