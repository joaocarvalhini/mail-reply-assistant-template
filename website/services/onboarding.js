// Lógica do contrato de onboarding, sem DOM. O contrato vive em
// content/onboarding.js; este módulo só valida a versão e dá acesso aos blocos,
// para que o dialog e os testes partilhem a mesma leitura.
export const CONTRACT_VERSION = 1;

// Uma versão desconhecida não rende bloco nenhum: mostrar uma forma que este
// código não foi escrito para ler é pior do que não mostrar nada.
export function contractBlocks(contract) {
  if (!contract || contract.contrato !== CONTRACT_VERSION || !Array.isArray(contract.blocos)) return [];
  return contract.blocos.filter(bloco =>
    bloco && typeof bloco.id === 'string' && typeof bloco.titulo === 'string' &&
    Array.isArray(bloco.campos) && bloco.campos.length);
}

export function blockFields(contract, id) {
  return contractBlocks(contract).find(bloco => bloco.id === id)?.campos ?? [];
}
