// Contrato do onboarding pós-venda. Escrito à mão no website — ao contrário de
// content/qualificacao.json, não é gerado pelo motor Python, que esta fase não
// toca. É um contrato separado do de qualificação, com blocos próprios: cada
// entrada em `blocos` é um passo do formulário, e blocos futuros (B, C, ...)
// acrescentam-se ao array sem mexer no que já existe.
export const onboardingContract = {
  contrato: 1,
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
  // Último passo enquanto só existe o Bloco A: o formulário valida e termina
  // aqui. Nada é enviado nem guardado — não há backend nesta fase — por isso o
  // destino das respostas é um ficheiro JSON descarregado pelo próprio.
  fim: {
    titulo: 'Obrigado.',
    nota: 'A informação desta página não foi enviada nem guardada. Descarregue as respostas em JSON e envie-as à equipa para continuarmos.',
    download: 'Descarregar respostas (JSON)',
  },
};
