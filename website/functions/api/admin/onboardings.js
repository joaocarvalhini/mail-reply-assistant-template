// GET /api/admin/onboardings — lista resumida dos onboardings.
import { consulta, resumirOnboarding } from '../../_lib/admin.js';

const handler = consulta('onboardings', resumirOnboarding);

export const onRequestGet = handler.listar;
export const onRequest = handler.outroMetodo;
