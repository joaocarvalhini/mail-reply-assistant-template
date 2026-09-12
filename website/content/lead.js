// O pedido de avaliação vai para POST /api/lead, na mesma origem, que valida
// e guarda no D1 (website/functions/api/lead.js). O modo 'download' continua
// disponível para desenvolvimento sem backend.
export const leadConfig = {
  mode: 'endpoint', // 'download' | 'endpoint'
  endpoint: '/api/lead', // Mesma origem, sempre — o adaptador recusa outro destino.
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
