// Publish only after the commercial terms are confirmed. Empty means no prices.
export const pricing = {
  enabled: false,
  currency: 'EUR',
  kits: [],
};

/**
 * Future kit schema (no commercial terms are prefilled):
 * { id, name, description, setup: number|null,
 *   recurring: { amount: number|null, cadence: string }|null,
 *   features: string[], limits: string[], maintenance: string|null,
 *   api: string|null, featured: boolean, customPriceLabel: string|null }
 * Add one or several kits here; the UI handles either case.
 */
export function validatePricing(config) {
  if (!Array.isArray(config.kits)) throw new Error('kits deve ser uma lista.');
  const ids = new Set();
  for (const kit of config.kits) {
    if (!kit.id || ids.has(kit.id) || !kit.name) throw new Error('Cada kit precisa de id único e nome.');
    ids.add(kit.id);
    for (const value of [kit.setup, kit.recurring?.amount]) {
      if (value != null && (!Number.isFinite(value) || value < 0)) throw new Error('Preço inválido.');
    }
    for (const list of [kit.features, kit.limits]) {
      if (list != null && (!Array.isArray(list) || list.some(value => typeof value !== 'string'))) throw new Error('Características e limites devem ser listas de texto.');
    }
  }
  return config;
}
