// No invented address or endpoint. The initial action downloads a local summary.
export const leadConfig = {
  mode: 'download', // 'download' | 'endpoint'
  endpoint: null, // Configure a real, same-origin endpoint before switching mode.
  title: 'Vamos conhecer a sua loja.',
  downloadNotice: 'Prepare o pedido e guarde o resumo. O envio online ainda não está disponível.',
  downloadAction: 'Guardar pedido',
  submitAction: 'Enviar pedido',
};

// Copy for the progressive steps. Only used when the qualification contract
// loads; without it the form stays exactly as it is rendered in the HTML.
export const stepConfig = {
  contacto: {
    titulo: 'Como falamos consigo',
    nota: 'Três campos. O resto é opcional e pode parar quando quiser.',
  },
  operacao: {
    titulo: 'A vossa operação',
    nota: 'Duas perguntas que decidem se o assistente encaixa no vosso caso — e o que é preciso do vosso lado.',
  },
  contexto: {
    titulo: 'Contexto',
    nota: 'Opcional. Ajuda a estimar o trabalho e o custo mensal.',
  },
  avancar: 'Continuar',
  voltar: 'Voltar',
  progresso: (atual, total) => `Passo ${atual} de ${total}`,
};
