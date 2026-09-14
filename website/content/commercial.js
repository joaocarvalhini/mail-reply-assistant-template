export const commercialModels = Object.freeze({
  OPTIONAL_MAINTENANCE: 'implementation_plus_optional_maintenance',
  SUBSCRIPTION: 'implementation_plus_subscription',
});

// An internal choice, never a public A/B plan selector. Nothing is confirmed yet.
export const commercial = {
  confirmed: false,
  model: null,
  neutral: {
    title: 'Implementação,\ne depois mensalidade.',
    introduction: 'Os valores são definidos na proposta, depois da avaliação da loja. Alterações de âmbito são acordadas à parte.',
    initial: 'Avaliação, análise da caixa, regras e políticas, configuração, integrações, modo de ensaio e entrega.',
    operation: 'Operação, acompanhamento e manutenção da solução, nos termos da proposta.',
    usage: 'Poderá existir uma componente variável associada à utilização da IA, ainda não fechada. Estima-se com emails representativos e confirma-se com o consumo real.',
  },
  models: {
    [commercialModels.OPTIONAL_MAINTENANCE]: {
      title: 'Implementação e manutenção opcional.',
      introduction: 'Âmbito e condições definidos na proposta.',
      initial: 'Avaliação, análise da caixa, regras e políticas, configuração, integrações, modo de ensaio e entrega.',
      operation: 'Operação da automação, com manutenção opcional nos termos contratados.',
      usage: 'Poderá existir uma componente variável associada à utilização da IA, ainda não fechada. Estima-se com emails representativos e confirma-se com o consumo real.',
    },
    [commercialModels.SUBSCRIPTION]: {
      title: 'Implementação e subscrição.',
      introduction: 'Subscrição necessária após a implementação. Condições definidas na proposta.',
      initial: 'Avaliação, análise da caixa, regras e políticas, configuração, integrações, modo de ensaio e entrega.',
      operation: 'Serviços recorrentes conforme a subscrição contratada.',
      usage: 'Poderá existir uma componente variável associada à utilização da IA, ainda não fechada. Estima-se com emails representativos e confirma-se com o consumo real.',
    },
  },
};

export const founders = {
  eyebrow: 'CLIENTES FUNDADORES',
  title: 'Poucas lojas, de propósito, nesta fase.',
  text: 'Estamos a trabalhar com um número limitado de lojas, com implementação acompanhada e contacto direto com quem constrói o sistema. As condições de cada uma são definidas na respetiva proposta.',
};

export function getCommercialCopy(config = commercial) {
  if (!config.confirmed) return config.neutral;
  if (!Object.values(commercialModels).includes(config.model)) throw new Error('Modelo comercial confirmado inválido.');
  return config.models[config.model];
}
