export const commercialModels = Object.freeze({
  OPTIONAL_MAINTENANCE: 'implementation_plus_optional_maintenance',
  SUBSCRIPTION: 'implementation_plus_subscription',
});

// An internal choice, never a public A/B plan selector. Nothing is confirmed yet.
export const commercial = {
  confirmed: false,
  model: null,
  neutral: {
    title: 'Uma solução preparada\npara a sua operação.',
    introduction: 'Implementação, operação e acompanhamento definidos na proposta.',
    initial: 'Configurar, integrar, adaptar e testar.',
    operation: 'API, infraestrutura e acompanhamento conforme a solução contratada.',
  },
  models: {
    [commercialModels.OPTIONAL_MAINTENANCE]: {
      title: 'Implementação e manutenção opcional.',
      introduction: 'Âmbito e condições definidos na proposta.',
      initial: 'Configurar, integrar, adaptar e testar.',
      operation: 'Operação da automação, com manutenção opcional nos termos contratados.',
    },
    [commercialModels.SUBSCRIPTION]: {
      title: 'Implementação e subscrição.',
      introduction: 'Subscrição necessária após a implementação. Condições definidas na proposta.',
      initial: 'Configurar, integrar, adaptar e testar.',
      operation: 'Serviços recorrentes conforme a subscrição contratada.',
    },
  },
};

export function getCommercialCopy(config = commercial) {
  if (!config.confirmed) return config.neutral;
  if (!Object.values(commercialModels).includes(config.model)) throw new Error('Modelo comercial confirmado inválido.');
  return config.models[config.model];
}
