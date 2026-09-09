// No invented address or endpoint. The initial action downloads a local summary.
export const leadConfig = {
  mode: 'download', // 'download' | 'endpoint'
  endpoint: null, // Configure a real, same-origin endpoint before switching mode.
  title: 'Vamos conhecer a sua loja.',
  downloadNotice: 'Prepare o pedido e guarde o resumo. O envio online ainda não está disponível.',
  downloadAction: 'Guardar pedido',
  submitAction: 'Enviar pedido',
};
